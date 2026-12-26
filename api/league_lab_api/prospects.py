"""DY-7 (Iteration 39): our prospect board — the next NFL draft class, seeded from college production and ranked by
hand (docs/DYNASTY.md § 4b; the table scripts/hosted_prospects.sql; the seed scripts/prospects_seed.py and
``league_lab.prospects``).

``GET /api/prospects?class_year=<year>&position=ALL|QB|RB|WR|TE`` — the class's rows that are not hidden, in **our order**
(``our_rank`` first, ties and the unranked in seed order), each with his school, level, class year and eligibility,
his season's line, the half-PPR points, the seed rank, and our tier and notes where they exist; how many we have
ranked, when the seed was last written and when a hand column last changed, the source with its licence, and the
seed's caveats in words. No class given: the newest class in the table. No table, no database, no rows:
``available: false`` with the reason in words (never an error page, never an empty board shown as a verdict).

Nothing here is read from Sleeper or any league: the board is the same for every visitor. Cached five minutes per
class in ``memo`` region ``prospects``; an unavailable answer one minute.

**DY-8, the film library** (scripts/hosted_film.sql, scripts/film_scan.py, ``league_lab.film``): each row carries
``film``, how many approved videos play for him (``film.published_prospect``, the one film relation the app role may
read; no film schema yet → 0 and the board is unchanged). ``GET /api/prospects/{class_year}/{athlete_id}/film`` gives
the list on demand: his hand-picked tape first (the board's ``highlight_url``), then the approved film without a
repeated id, each with the uploader's title and channel, the coverage in words (the uploader's claim until the editor
verified it), whether it may be embedded, the YouTube link and the jump points. Nothing calls YouTube here.

**DY-8b** (docs/FILM_ROOM.md): every item is a FilmItem (``film_items.film_item``, shared with the Film Room; the
fields above are kept, the contract's are added). The pin's credit comes from ``film.published_pin``; before that view
exists the pin is link-only (``embed: false``, no channel, ``checked: false``), never assumed embeddable; when it exists
and the pin is not in it, the pin is not shown. A pin that is also approved film keeps that row (its game context).
The board's ``film`` counts the same items the sheet lists (``_film_counts``). ``clear()`` drops the Film Room's caches
too.
"""

from __future__ import annotations

import logging
import re
import time

import psycopg
from fastapi import APIRouter, Response
from league_lab import film as F
from league_lab import memo
from league_lab import prospect_rankings as PRK
from league_lab import prospects as P

from . import db
from . import film_items as FI
from .dynasty import _date_words
from .main import _json

log = logging.getLogger("league_lab_api.prospects")

router = APIRouter()
PATH = "/api/prospects"
_cache = memo.region("prospects", ttl=300, max_entries=16)
RETRY_S = 60.0
POSITIONS = ("ALL",) + P.POSITIONS
NO_TABLE_WORDS = "Our prospect board is not available right now."
EMPTY_WORDS = "We have no board for the {year} class."
METHOD_WORDS = ("Seeded from the {season} college season: every junior, senior and sophomore quarterback, back, receiver and "
                "tight end with at least {floor:g} half-PPR points, in production order (players with box scores first). Our "
                "ranks, tiers and notes are added by hand on top; a player without one sits below the ranked, in seed order.")

ROWS_SQL = """
select athlete_id, name, first_name, last_name, position, school, conference, level, year, year_word, eligible,
       height_in, weight_lb, headshot_url, season, games, pass_cmp, pass_att, pass_yds, pass_td, pass_int,
       rush_att, rush_yds, rush_td, rec, rec_yds, rec_td, points, ppg, seed_rank, seed_pos_rank, seeded_at,
       our_rank, tier, notes, fp_id, sleeper_id, highlight_url, updated_at, stats_source, team_games, box_games, play_line
  from prospects.board
 where class_year = %s and not hidden
 order by our_rank nulls last, seed_rank
"""
# the board as it shipped (2026-12-16, before the tapes): read when the table on Neon has no highlight_url yet — the
# nightly's hosted_prospects.sql adds it; until then the page is right without the tapes rather than "not available"
ROWS_SQL_BEFORE_BOX = ROWS_SQL.replace(", stats_source, team_games, box_games, play_line", "")   # before 2026-12-26
ROWS_SQL_BEFORE_TAPES = ROWS_SQL_BEFORE_BOX.replace(", highlight_url, updated_at", ", updated_at")
CLASS_SQL = "select max(class_year) as class_year from prospects.board"
CLASSES_SQL = "select distinct class_year from prospects.board order by class_year desc"  # the class picker
RUN_SQL = """
select season, rows, seeded_at from prospects.seed_runs where class_year = %s order by seeded_at desc limit 1
"""
# ---- DY-8: the film library (the published view only; the app role reads nothing else in `film`)
FILM_COUNT_SQL = """
select distinct athlete_id, video_id from film.published_prospect where class_year = %s
"""
PIN_SQL = """
select name, position, school, highlight_url from prospects.board where class_year = %s and athlete_id = %s and not hidden
"""
FILM_SQL = """
select video_id, season, phase, week, game_id, opponent, scope, coverage, coverage_verified, featured_priority, title,
       channel_title, channel_id, published_at, duration_s, embed, markers
  from film.published_prospect
 where class_year = %s and athlete_id = %s
 order by featured_priority nulls last, published_at desc nulls last, video_id
"""
# the view as DY-8 shipped it (no week): read until scripts/hosted_film.sql's DY-8b version is on the database
FILM_SQL_BEFORE_NFL = FILM_SQL.replace("phase, week, game_id,", "phase, null::int as week, game_id,")
# ---- DY-8b: a board pin's credit comes from film.published_pin (the scan hydrated it and it passed the same rules)
PIN_COUNT_SQL = "select athlete_id, video_id from film.published_pin where class_year = %s"
PIN_FILM_SQL = """
select video_id, title, channel_title, channel_id, published_at, duration_s, embed
  from film.published_pin
 where class_year = %s and athlete_id = %s
"""
# ---- DY-11 (docs/COLLEGE_FILM.md): the same reads with the scan's classification (clip_kind, match_reason,
# game_date) and round 3's columns, each the view's own when it has it (film_api.view_columns); before the migration
# the statements above are read unchanged
CLASS_FILM_SQL = """
select athlete_id, video_id, season, phase, week, game_id, opponent, scope, coverage, coverage_verified,
       featured_priority, title, channel_title, channel_id, published_at, duration_s, embed, markers
  from film.published_prospect
 where class_year = %s
 order by athlete_id, featured_priority nulls last, published_at desc nulls last, video_id
"""
DY11_PROSPECT_COLS = frozenset({"source_priority", "playback", "angle", "tags", "clip_kind", "match_reason", "game_date"})


def _with_dy11(sql: str) -> str:
    from . import film_api as FA
    have = FA.view_columns().get("published_prospect", set())
    if not have & DY11_PROSPECT_COLS:
        return sql
    return sql.replace("embed, markers\n", f"embed, markers, {FA.round3_cols()}, {FA.college_cols()}\n", 1)


def film_sql() -> str:
    """One athlete's published film (``FILM_SQL``) with DY-11's columns when the view has them."""
    return _with_dy11(FILM_SQL)


def class_film_sql() -> str:
    """The class's published film rows (the board's reels and filmed games) with DY-11's columns when present."""
    return _with_dy11(CLASS_FILM_SQL)


def pin_film_sql() -> str:
    """``PIN_FILM_SQL`` with the hydrated pin's ``clip_kind`` once film.published_pin carries it."""
    from . import film_api as FA
    if "clip_kind" in FA.view_columns().get("published_pin", set()):
        return PIN_FILM_SQL.replace("duration_s, embed\n", "duration_s, embed, clip_kind\n", 1)
    return PIN_FILM_SQL


def pin_count_sql() -> str:
    from . import film_api as FA
    if "clip_kind" in FA.view_columns().get("published_pin", set()):
        return PIN_COUNT_SQL.replace("video_id from", "video_id, title, channel_title, channel_id, published_at, "
                                     "duration_s, embed, clip_kind from", 1)
    return PIN_COUNT_SQL
# ---- end DY-11
_film_cache = memo.region("prospect_film", ttl=300, max_entries=256)
_ATHLETE = re.compile(r"^[A-Za-z0-9_-]{1,24}$")
NO_FILM_WORDS = "No film of him yet."
# ---- end DY-8
# ---- DY-9: the outside rookie rankings and the ISAF consensus (scripts/hosted_prospect_rankings.sql). The latest
# snapshot of the class; a provider's own ranks only where Andrew set public_ok (its terms checked)
RK_SOURCES_SQL = """
select source_id, source_name, source_url, ranking_type, formats, public_ok, is_active from prospects.ranking_sources
"""
RK_CONSENSUS_SQL = """
select player_key, ranking_format, consensus_rank, consensus_score, source_count, available_source_count,
       best_source_rank, worst_source_rank, rank_standard_deviation, snapshot_date
  from prospects.consensus_rankings
 where draft_year = %s and methodology_version = %s
   and snapshot_date = (select max(snapshot_date) from prospects.consensus_rankings
                         where draft_year = %s and methodology_version = %s)
"""
RK_SOURCE_RANKS_SQL = """
select player_key, source_id, ranking_format, overall_rank
  from prospects.source_rankings
 where draft_year = %s and snapshot_date = %s
"""
RK_IDENTITY_SQL = """
select player_key, player_name, position, school, athlete_id, status from prospects.ranking_identity where draft_year = %s
"""
RK_HIDDEN_SQL = "select athlete_id from prospects.board where class_year = %s and hidden"
# DY-12: Andrew's public switch for the consensus of a class (no row: public, as before the switch existed). Separate
# from each provider's public_ok, which governs that provider's own ranks.
RK_PUBLICATION_SQL = "select consensus_public from prospects.ranking_publication where draft_year = %s"
RK_LINKED = ("auto", "confirmed")
# ---- end DY-9
db.not_kept(RK_PUBLICATION_SQL, RK_SOURCES_SQL, RK_CONSENSUS_SQL, RK_SOURCE_RANKS_SQL, RK_IDENTITY_SQL, RK_HIDDEN_SQL,
            ROWS_SQL, ROWS_SQL_BEFORE_BOX, ROWS_SQL_BEFORE_TAPES, CLASS_SQL, CLASSES_SQL, RUN_SQL, FILM_COUNT_SQL, PIN_SQL, FILM_SQL,
            FILM_SQL_BEFORE_NFL, PIN_COUNT_SQL, PIN_FILM_SQL, CLASS_FILM_SQL)       # the memo below is the cache (five minutes); the SQL cache would double it


def _position(v: str | None) -> str:
    s = (v or "ALL").strip().upper()
    return s if s in POSITIONS else "ALL"


def _int(v) -> int | None:
    try:
        return None if v is None or v != v else int(v)
    except (TypeError, ValueError):
        return None


def _float(v) -> float | None:
    try:
        return None if v is None or v != v else round(float(v), 2)
    except (TypeError, ValueError):
        return None


def _str(v) -> str | None:
    return None if v is None or (isinstance(v, float) and v != v) else str(v)


def _ts(v) -> str | None:
    if v is None or (isinstance(v, float) and v != v):
        return None
    try:
        return v.date().isoformat()
    except AttributeError:
        return str(v)[:10]


def _line(r: dict) -> str:
    """The season in a few words, by position: what a scout would say first. A number we do not have is left out."""
    pos, g = r["position"], r["games"]
    if g is None:
        return "No stat line in the season's files"

    def words(*parts) -> str:
        return ", ".join(f"{v:,} {w}" for v, w in parts if v is not None)

    td = r["pass_td"] if pos == "QB" else r["rush_td"] if pos == "RB" else r["rec_td"]
    if pos == "QB":
        s = words((r["pass_yds"], "yds"), (td, "TD"), (r["pass_int"], "INT")) + " passing"
        if (r["rush_yds"] or 0) >= 200 or (r["rush_td"] or 0) >= 3:
            s += "; " + words((r["rush_yds"], "yds"), (r["rush_td"], "TD")) + " rushing"
    elif pos == "RB":
        s = words((r["rush_att"], "carries"), (r["rush_yds"], "yds"), (td, "TD"))
        if (r["rec"] or 0) >= 10:
            s += "; " + words((r["rec"], "catches"), (r["rec_yds"], "yds"))
    else:
        s = words((r["rec"], "catch" if r["rec"] == 1 else "catches"), (r["rec_yds"], "yds"), (td, "TD"))
        if (r["rush_yds"] or 0) >= 100:
            s += "; " + words((r["rush_yds"], "yds rushing"))
    return f"{s} in {g} game{'' if g == 1 else 's'}{coverage_words(r)}"


def coverage_words(r: dict) -> str:
    """What the line rests on, when it is not every game's box score: '' | ' (play-by-play)' | ' (box scores …)'."""
    if r.get("stats_source") == "play":
        return " (from play-by-play" + ("; touchdowns not known)" if r.get("points") is None else ")")
    n, of = r.get("box_games"), r.get("team_games")
    if r.get("stats_source") == "box" and n is not None and of is not None and n < of:
        return f" (box scores for {n} of the team's {of} games)"
    return ""


youtube_id = F.youtube_id      # the 11-character id out of a link; only the id reaches the page (moved to league_lab.film, DY-8)


def _row(d: dict, rank: int | None, pos_rank: int | None, film: int = 0, reel: dict | None = None) -> dict:
    counts = {k: _int(d.get(k)) for k in ("games", *P.COUNTS)}          # null = unknown, never 0 (AGENTS.md rule 5)
    r = {"athlete_id": _str(d["athlete_id"]), "name": _str(d["name"]), "position": _str(d["position"]),
         "school": _str(d["school"]), "conference": _str(d.get("conference")), "level": _str(d.get("level")),
         "year": _int(d.get("year")), "year_word": _str(d.get("year_word")), "eligible": _str(d.get("eligible")),
         "height_in": _int(d.get("height_in")), "height_words": P.height_words(_int(d.get("height_in"))),
         "weight_lb": _int(d.get("weight_lb")), "headshot_url": _str(d.get("headshot_url")),
         "season": _int(d.get("season")), **counts,
         "points": _float(d.get("points")), "ppg": _float(d.get("ppg")),
         "seed_rank": _int(d.get("seed_rank")), "seed_pos_rank": _int(d.get("seed_pos_rank")),
         "our_rank": _int(d.get("our_rank")), "tier": _str(d.get("tier")), "notes": _str(d.get("notes")),
         "fp_id": _str(d.get("fp_id")), "sleeper_id": _str(d.get("sleeper_id")),
         "youtube_id": youtube_id(_str(d.get("highlight_url"))),
         "film": film,
         "reel": (reel or {}).get("reel"), "film_games": (reel or {}).get("film_games", 0),
         "updated": _ts(d.get("updated_at")), "rank": rank, "pos_rank": pos_rank,
         "stats_source": _str(d.get("stats_source")), "team_games": _int(d.get("team_games")),
         "box_games": _int(d.get("box_games"))}
    r["ranked"] = r["our_rank"] is not None
    r["line"] = _line(r)
    return r


def _board_rows(class_year: int):
    """The class's rows; an older table (the sync's hosted_prospects.sql adds the columns) is read without them."""
    for sql in (ROWS_SQL, ROWS_SQL_BEFORE_BOX):
        try:
            return db.query(sql, (class_year,))
        except psycopg.errors.UndefinedColumn as exc:
            log.warning("prospects: an older board table (%s)", str(exc).splitlines()[0])
    return db.query(ROWS_SQL_BEFORE_TAPES, (class_year,))


def build(class_year: int | None) -> dict:
    try:
        if class_year is None:
            cy = db.scalar(CLASS_SQL)
            class_year = _int(cy)
            if class_year is None:
                return {"available": False, "reason": "empty", "class_year": None, "words": EMPTY_WORDS.format(year="next"),
                        "source": P.SOURCE}
        df = _board_rows(class_year)
        run = db.query(RUN_SQL, (class_year,))
        classes = [c for c in (_int(x) for x in db.query(CLASSES_SQL)["class_year"]) if c is not None]
    except (psycopg.Error, db.DataNotReady) as exc:
        log.warning("prospects: the board is not readable (%s)", str(exc).splitlines()[0] if str(exc) else type(exc).__name__)
        return {"available": False, "reason": "no_table", "class_year": class_year, "words": NO_TABLE_WORDS, "source": P.SOURCE}
    if df.empty:
        return {"available": False, "reason": "empty", "class_year": class_year, "words": EMPTY_WORDS.format(year=class_year),
                "source": P.SOURCE}
    pins = {str(d["athlete_id"]): youtube_id(_str(d.get("highlight_url"))) for d in df.to_dict("records")}
    films = _film_counts(class_year, pins)
    from . import college_log  # DY-11: the featured reel and the filmed games, one rule
    reels = college_log.board_reels(class_year, pins)
    rows: list[dict] = []
    pos_n: dict[str, int] = {}
    for i, d in enumerate(df.to_dict("records"), 1):
        placed = _int(d.get("seed_rank")) is not None or _int(d.get("our_rank")) is not None     # else no order to claim
        if placed:
            pos_n[d["position"]] = pos_n.get(d["position"], 0) + 1
        rows.append(_row(d, i if placed else None, pos_n[d["position"]] if placed else None, films.get(str(d["athlete_id"]), 0),
                         reels.get(str(d["athlete_id"]))))
    # the play file's own line per athlete, for the public profile's comparisons; never sent to the page
    play_lines = {str(d["athlete_id"]): d["play_line"] for d in df.to_dict("records") if isinstance(d.get("play_line"), dict)}
    rankings = _rankings(class_year, rows)
    seeded = _ts(run.iloc[0]["seeded_at"]) if not run.empty else _ts(df["seeded_at"].max())
    season = _int(run.iloc[0]["season"]) if not run.empty else _int(df["season"].max())
    ranked_at = _ts(df["updated_at"].dropna().max()) if df["updated_at"].notna().any() else None
    n_ranked = sum(1 for r in rows if r["ranked"])
    by_pos = {p: sum(1 for r in rows if r["position"] == p) for p in P.POSITIONS}
    by_pos_ranked = {p: sum(1 for r in rows if r["position"] == p and r["seed_pos_rank"] is not None) for p in P.POSITIONS}
    by_level = {lvl: sum(1 for r in rows if r["level"] == lvl) for lvl in ("FBS", "FCS", "other")}
    return {"available": True, "class_year": class_year, "season": season, "rows": rows, "total": len(rows),
            "classes": classes or [class_year],
            "n_ranked": n_ranked, "by_position": by_pos, "by_position_ranked": by_pos_ranked, "by_level": by_level,
            "seeded_at": seeded, "seeded_words": _date_words(seeded), "ranked_at": ranked_at,
            "ranked_words": _date_words(ranked_at),
            "method_words": METHOD_WORDS.format(season=season or "last", floor=P.MIN_POINTS),
            "scoring_words": P.SCORING_WORDS, "caveats": list(P.CAVEATS),
            "rankings": rankings, "play_lines": play_lines,
            "source": {**P.SOURCE, "season": season}}


RANKINGS_OFF = {"available": False, "words": "The outside rookie rankings are not loaded for this class."}
RANKINGS_NOT_PUBLIC = {"available": False, "reason": "not_public",
                       "words": "The ISAF consensus for this class is not published."}


def _rankings(class_year: int, rows: list[dict]) -> dict:
    """DY-9: attach ``rk`` to each board row (in place) and append the ranked players with no visible board row
    (``on_board: false``: not on the season's roster, a transfer to confirm, a freshman by the roster). The answer's
    ``rankings`` block: the snapshot, the providers (each with ``shown``: its own ranks are on the page only once its
    terms were checked, public_ok), the methodology and the disclosure. Every failure leaves the board as it was.
    DY-12: when Andrew has switched the class's consensus off (prospects.ranking_publication), the block is
    ``RANKINGS_NOT_PUBLIC`` and nothing ranked is attached; a failure to read the switch hides the rankings too."""
    for r in rows:
        r.setdefault("id", r["athlete_id"])
        r.setdefault("on_board", True)
        r.setdefault("rk", None)
    try:
        pub = db.query(RK_PUBLICATION_SQL, (class_year,))
        if not pub.empty and not bool(pub["consensus_public"].iloc[0]):
            return RANKINGS_NOT_PUBLIC                 # Andrew's switch: no consensus, no provider rank, no spread
        cons = db.query(RK_CONSENSUS_SQL, (class_year, PRK.METHODOLOGY, class_year, PRK.METHODOLOGY))
        if cons.empty:
            return RANKINGS_OFF
        snap = cons["snapshot_date"].iloc[0]
        srcs = db.query(RK_SOURCES_SQL)
        ranks = db.query(RK_SOURCE_RANKS_SQL, (class_year, snap))
        ident = db.query(RK_IDENTITY_SQL, (class_year,))
        hidden = {str(x) for x in db.query(RK_HIDDEN_SQL, (class_year,))["athlete_id"]}
    except (psycopg.Error, db.DataNotReady) as exc:
        log.info("prospects: no outside rankings (%s)", type(exc).__name__)
        return RANKINGS_OFF
    shown = {str(d["source_id"]): bool(d["public_ok"]) and bool(d["is_active"]) for d in srcs.to_dict("records")}
    src_rows = {str(d["source_id"]): d for d in srcs.to_dict("records")}
    sources = []
    for sdef in PRK.SOURCES:
        d = src_rows.get(sdef.source_id, {})
        sources.append({"source_id": sdef.source_id, "name": _str(d.get("source_name")) or sdef.name,
                        "url": _str(d.get("source_url")), "formats": list(sdef.formats),
                        "kind": "nfl_draft" if sdef.formats == (PRK.NFL,) else "fantasy_rookie",
                        "in_consensus": list(sdef.in_consensus), "shown": shown.get(sdef.source_id, False)})
    all_shown = {f: all(shown.get(x.source_id, False) for x in PRK.consensus_sources(f)) for f in PRK.FORMATS}
    per: dict[str, dict] = {}
    for d in cons.to_dict("records"):
        f = str(d["ranking_format"])
        e = {"rank": _int(d["consensus_rank"]), "score": _float(d["consensus_score"]), "n": _int(d["source_count"]),
             "of": _int(d["available_source_count"])}
        if all_shown[f]:            # the spread names individual ranks: only when every source in the format is shown
            e.update(best=_int(d["best_source_rank"]), worst=_int(d["worst_source_rank"]),
                     sd=_float(d["rank_standard_deviation"]))
        per.setdefault(str(d["player_key"]), {"1qb": None, "superflex": None, "nfl": None, "src": {}})[f] = e
    for d in ranks.to_dict("records"):
        sid = str(d["source_id"])
        if not shown.get(sid):
            continue
        k = str(d["player_key"])
        if k not in per:
            continue
        if str(d["ranking_format"]) == PRK.NFL:
            per[k]["nfl"] = _int(d["overall_rank"])
        else:
            per[k]["src"].setdefault(sid, {})[str(d["ranking_format"])] = _int(d["overall_rank"])
    by_id = {r["athlete_id"]: r for r in rows}
    extra = []
    for d in ident.to_dict("records"):
        k = str(d["player_key"])
        rk = per.get(k)
        if rk is None:
            continue
        aid = _str(d.get("athlete_id")) if str(d["status"]) in RK_LINKED else None
        if aid and aid in hidden:
            continue                                   # hidden on our board: hidden here too
        if aid and aid in by_id:
            by_id[aid]["rk"] = rk
            continue
        name = _str(d["player_name"]) or ""
        extra.append({"id": f"rk:{k}", "athlete_id": aid, "on_board": False, "rk": rk, "name": name,
                      "position": _str(d["position"]), "school": _str(d.get("school")), "conference": None, "level": None,
                      "year": None, "year_word": None, "eligible": None, "height_in": None, "height_words": None,
                      "weight_lb": None, "headshot_url": None, "season": None,
                      **dict.fromkeys(("games", *P.COUNTS, "stats_source", "team_games", "box_games")),
                      "points": None, "ppg": None, "seed_rank": None, "seed_pos_rank": None, "our_rank": None,
                      "tier": None, "notes": None, "fp_id": None, "sleeper_id": None, "youtube_id": None, "film": 0,
                      "reel": None, "film_games": 0,
                      "updated": None, "rank": None, "pos_rank": None, "ranked": False,
                      "line": "Not on our board: no college line from the season's files"})
    extra.sort(key=lambda r: (r["rk"]["superflex"] or {}).get("rank") or 999)
    rows.extend(extra)
    n = {f: sum(1 for v in per.values() if (v.get(f) or {}).get("rank")) for f in PRK.FORMATS}
    snap_s = _ts(snap)
    return {"available": True, "snapshot_date": snap_s, "snapshot_words": _date_words(snap_s),
            "methodology": PRK.METHODOLOGY, "players": len(per), "ranked": n, "off_board": len(extra),
            "sources": sources, "disclosure": PRK.disclosure(any(s["shown"] for s in sources)),
            "method_words": [
                "1QB: the mean of Draft Sharks, The Big Board and FantasyTrade Pro. Superflex: the same three and FreeGM. "
                "Each source counts the same.",
                f"A published rank counts at most {PRK.CAP}. A player a source does not rank counts as one past the end "
                f"of its board, at most {PRK.CAP} (The Big Board ranked 48, so 49 there).",
                "Ties go to the player more sources rank, then the better NFL draft rank (Ultimate Big Board), then the name. "
                "A player no source ranks in a format has no rank in it.",
                "Built to find the top 50: ranks past 50 are a low-confidence watchlist.",
                "Ultimate Big Board ranks NFL draft prospects for the real draft, not for fantasy: it is shown beside "
                "the consensus, never in it. None of this is ADP: these are projected rookie rankings, not drafts that happened.",
            ]}


def _pin_rows(class_year: int) -> dict[str, dict] | None:
    """film.published_pin's rows of the class by athlete; None when the view is not there yet (the DY-8b scan and
    scripts/hosted_film.sql have not run on this database): every pin is then unchecked."""
    try:
        df = db.query(pin_count_sql(), (class_year,))
    except (psycopg.Error, db.DataNotReady) as exc:
        log.info("prospects: no published pins (%s)", type(exc).__name__)
        return None
    return {str(r["athlete_id"]): r for r in df.to_dict("records")}


def _film_counts(class_year: int, pins: dict[str, str | None] | None = None) -> dict[str, int]:
    """How many items his film sheet shows — the board's ``film`` and the With-film filter count exactly what
    ``film_build`` lists (DY-8b: the three agree):

    * every approved, playable row of ``film.published_prospect`` (distinct video ids), plus
    * his board pin (``pins``: athlete → the id out of ``highlight_url``) when it is not one of those, and either
      ``film.published_pin`` holds that same id (the scan hydrated it and it passed the rules), or that view does not
      exist yet (the pin is then shown link-only, ``checked: false``, so it is counted too). When the view exists and
      the pin is not in it, the pin is pending or failed (private, removed, expired, suppressed): not shown, not counted.

    No film schema at all: only the pins count (link-only)."""
    have: dict[str, set[str]] = {}
    try:
        df = db.query(FILM_COUNT_SQL, (class_year,))
        for r in df.to_dict("records"):
            have.setdefault(str(r["athlete_id"]), set()).add(str(r["video_id"]))
    except (psycopg.Error, db.DataNotReady) as exc:
        log.info("prospects: no film counts (%s)", type(exc).__name__)
    if pins:
        hydrated = _pin_rows(class_year)
        for athlete, pin_id in pins.items():
            if not pin_id:
                continue
            if hydrated is None or str((hydrated.get(athlete) or {}).get("video_id")) == pin_id:
                have.setdefault(athlete, set()).add(pin_id)
    return {k: len(v) for k, v in have.items()}


def _film_item(d: dict, who: dict | None = None) -> dict | None:
    return FI.film_item(d, level="college", who=who)


def _approved(class_year: int, athlete_id: str, who: dict) -> list[dict]:
    try:
        try:
            df = db.query(film_sql(), (class_year, athlete_id))
        except psycopg.errors.UndefinedColumn:
            df = db.query(FILM_SQL_BEFORE_NFL, (class_year, athlete_id))
    except (psycopg.Error, db.DataNotReady) as exc:
        log.info("prospects: no film for %s/%s (%s)", class_year, athlete_id, type(exc).__name__)
        return []
    out = [_film_item(d, who) for d in df.to_dict("records")]
    return [x for x in out if x is not None]


def _pin_item(class_year: int, athlete_id: str, pin_id: str, who: dict) -> dict | None:
    """His pin credited from film.published_pin; link-only and unchecked when that view does not exist yet; None when
    the view exists and the pin is not in it (pending or failing the rules: never shown on the strength of the board)."""
    try:
        df = db.query(pin_film_sql(), (class_year, athlete_id))
    except (psycopg.Error, db.DataNotReady) as exc:
        log.info("prospects: pin of %s/%s unchecked (%s)", class_year, athlete_id, type(exc).__name__)
        return FI.unchecked_pin(pin_id, who)
    row = next((d for d in df.to_dict("records") if str(d.get("video_id")) == pin_id), None)
    if row is None:
        return None
    return FI.film_item(row, level="college", kind="pin", who=who)


def film_build(class_year: int, athlete_id: str) -> dict:
    base = {"class_year": class_year, "athlete_id": athlete_id}
    try:
        pin = db.query(PIN_SQL, (class_year, athlete_id))
    except psycopg.errors.UndefinedColumn:
        pin = None
    except (psycopg.Error, db.DataNotReady):
        return {**base, "available": False, "reason": "no_table", "words": NO_TABLE_WORDS, "items": []}
    if pin is not None and pin.empty:
        return {**base, "available": False, "reason": "no_player", "words": "No such prospect on our board.", "items": []}
    p0 = pin.iloc[0].to_dict() if pin is not None else {}
    who = FI.player(class_year=class_year, athlete_id=athlete_id, name=_str(p0.get("name")),
                    position=_str(p0.get("position")), school=_str(p0.get("school")))
    film = _approved(class_year, athlete_id, who)
    items: list[dict] = []
    pin_id = youtube_id(_str(p0.get("highlight_url")))
    if pin_id:
        same = next((x for x in film if x["video_id"] == pin_id), None)
        # the hand-picked tape leads; when it is also approved film, that row (its game context) is kept
        lead = {**same, "kind": "pin"} if same else _pin_item(class_year, athlete_id, pin_id, who)
        if lead is not None:
            items.append(lead)
    items += [x for x in film if x["video_id"] != pin_id]
    return {**base, "available": True, "items": items,
            "highlights": sum(1 for x in items if x["section"] == "highlights"),
            "game": sum(1 for x in items if x["section"] == "game"),
            "season": sum(1 for x in items if x["section"] == "season"),
            "condensed": sum(1 for x in items if x["section"] == "condensed"),       # DY-11
            "other": sum(1 for x in items if x["section"] == "other"),               # DY-11
            "words": None if items else NO_FILM_WORDS}


def film_answer(class_year: int, athlete_id: str) -> dict:
    if not (2020 <= class_year <= 2100) or not _ATHLETE.match(athlete_id or ""):
        return {"class_year": class_year, "athlete_id": athlete_id, "available": False, "reason": "no_player",
                "words": "No such prospect on our board.", "items": []}
    key = (class_year, athlete_id)
    out = _film_cache.get(key)
    if out is None:
        out = film_build(class_year, athlete_id)
        _film_cache.put(key, out, ttl=None if out.get("available") else RETRY_S)
    return out


def answer(class_year: int | None = None, position: str | None = None) -> dict:
    key = class_year
    out = _cache.get(key)
    if out is None:
        t0 = time.perf_counter()
        out = build(class_year)
        out["on_demand"] = {"seconds": round(time.perf_counter() - t0, 3)}
        _cache.put(key, out, ttl=None if out.get("available") else RETRY_S)
    pos = _position(position)
    if not out.get("available") or pos == "ALL":
        return {**out, "position": pos}
    rows = [r for r in out["rows"] if r["position"] == pos]
    return {**out, "position": pos, "rows": rows, "total": len(rows)}


def clear() -> None:
    """The prospect caches and (DY-8b) the Film Room's: one hook drops every film answer."""
    _cache.clear()
    _film_cache.clear()
    from . import college_log, film_api
    film_api.clear()
    college_log.clear()


@router.get(PATH)
def prospects(response: Response, class_year: int | None = None, position: str | None = None, player: str | None = None):
    """``player`` (a row's ``id``): that row alone, for a profile opened directly; ``total`` still counts the class."""
    out = {k: v for k, v in answer(class_year, position).items() if k != "play_lines"}
    if player and out.get("available"):
        out["rows"] = [r for r in out["rows"] if r["id"] == player]
    return _json(out, response)


@router.get(PATH + "/classes")
def prospect_classes(response: Response):
    """The classes we have a board for, newest first (the class menu): the board's cached answer without its rows."""
    out = answer()
    return _json({"available": bool(out.get("available")), "class_year": out.get("class_year"),
                  "classes": out.get("classes") or []}, response)


@router.get(PATH + "/{class_year}/{athlete_id}/film")
def prospect_film(response: Response, class_year: int, athlete_id: str):
    return _json(film_answer(class_year, athlete_id), response)
