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
"""

from __future__ import annotations

import json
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
from .dynasty import _date_words
from .main import _json

log = logging.getLogger("league_lab_api.prospects")

router = APIRouter()
PATH = "/api/prospects"
_cache = memo.region("prospects", ttl=300, max_entries=16)
RETRY_S = 60.0
POSITIONS = ("ALL",) + P.POSITIONS
NO_TABLE_WORDS = "Our prospect board is not available right now."
EMPTY_WORDS = "Our board for the {year} class has no rows yet: the seed has not been written."
METHOD_WORDS = ("Seeded from the {season} college season: every junior, senior and sophomore quarterback, back, receiver and "
                "tight end with at least {floor:g} half-PPR points, in production order. Our ranks, tiers and notes are "
                "added by hand on top; a player without one sits below the ranked, in seed order.")

ROWS_SQL = """
select athlete_id, name, first_name, last_name, position, school, conference, level, year, year_word, eligible,
       height_in, weight_lb, headshot_url, season, games, pass_cmp, pass_att, pass_yds, pass_td, pass_int,
       rush_att, rush_yds, rush_td, rec, rec_yds, rec_td, points, ppg, seed_rank, seed_pos_rank, seeded_at,
       our_rank, tier, notes, fp_id, sleeper_id, highlight_url, updated_at
  from prospects.board
 where class_year = %s and not hidden
 order by our_rank nulls last, seed_rank
"""
# the board as it shipped (2026-12-16, before the tapes): read when the table on Neon has no highlight_url yet — the
# nightly's hosted_prospects.sql adds it; until then the page is right without the tapes rather than "not available"
ROWS_SQL_BEFORE_TAPES = ROWS_SQL.replace(", highlight_url, updated_at", ", updated_at")
CLASS_SQL = "select max(class_year) as class_year from prospects.board"
CLASSES_SQL = "select distinct class_year from prospects.board order by class_year desc"  # the class picker
RUN_SQL = """
select season, rows, seeded_at from prospects.seed_runs where class_year = %s order by seeded_at desc limit 1
"""
# ---- DY-8: the film library (the published view only; the app role reads nothing else in `film`)
FILM_COUNT_SQL = """
select athlete_id, count(*) as n from film.published_prospect where class_year = %s group by athlete_id
"""
PIN_SQL = """
select name, highlight_url from prospects.board where class_year = %s and athlete_id = %s and not hidden
"""
FILM_SQL = """
select video_id, season, phase, opponent, scope, coverage, coverage_verified, featured_priority, title, channel_title,
       channel_id, published_at, duration_s, embed, markers
  from film.published_prospect
 where class_year = %s and athlete_id = %s
 order by featured_priority nulls last, published_at desc nulls last, video_id
"""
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
RK_LINKED = ("auto", "confirmed")
# ---- end DY-9
db.not_kept(RK_SOURCES_SQL, RK_CONSENSUS_SQL, RK_SOURCE_RANKS_SQL, RK_IDENTITY_SQL, RK_HIDDEN_SQL,
            ROWS_SQL, ROWS_SQL_BEFORE_TAPES, CLASS_SQL, CLASSES_SQL, RUN_SQL, FILM_COUNT_SQL, PIN_SQL, FILM_SQL)       # the memo below is the cache (five minutes); the SQL cache would double it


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
    """The season in a few words, by position: what a scout would say first."""
    pos = r["position"]
    g = r["games"]
    if pos == "QB":
        s = f"{r['pass_yds']:,} yds, {r['pass_td']} TD, {r['pass_int']} INT passing"
        if r["rush_yds"] >= 200 or r["rush_td"] >= 3:
            s += f"; {r['rush_yds']:,} yds, {r['rush_td']} TD rushing"
    elif pos == "RB":
        s = f"{r['rush_att']} carries, {r['rush_yds']:,} yds, {r['rush_td']} TD"
        if r["rec"] >= 10:
            s += f"; {r['rec']} catches, {r['rec_yds']:,} yds"
    else:
        s = f"{r['rec']} catches, {r['rec_yds']:,} yds, {r['rec_td']} TD"
        if r["rush_yds"] >= 100:
            s += f"; {r['rush_yds']:,} yds rushing"
    return f"{s} in {g} games"


youtube_id = F.youtube_id      # the 11-character id out of a link; only the id reaches the page (moved to league_lab.film, DY-8)


def _row(d: dict, rank: int, pos_rank: int, film: int = 0) -> dict:
    counts = {k: _int(d.get(k)) or 0 for k in ("games", "pass_cmp", "pass_att", "pass_yds", "pass_td", "pass_int",
                                                 "rush_att", "rush_yds", "rush_td", "rec", "rec_yds", "rec_td")}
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
         "updated": _ts(d.get("updated_at")), "rank": rank, "pos_rank": pos_rank}
    r["ranked"] = r["our_rank"] is not None
    r["line"] = _line(r)
    return r


def build(class_year: int | None) -> dict:
    try:
        if class_year is None:
            cy = db.scalar(CLASS_SQL)
            class_year = _int(cy)
            if class_year is None:
                return {"available": False, "reason": "empty", "class_year": None, "words": EMPTY_WORDS.format(year="next"),
                        "source": P.SOURCE}
        try:
            df = db.query(ROWS_SQL, (class_year,))
        except psycopg.errors.UndefinedColumn:
            log.warning("prospects: the board has no highlight_url column yet (the sync's hosted_prospects.sql adds it); read without the tapes")
            df = db.query(ROWS_SQL_BEFORE_TAPES, (class_year,))
        run = db.query(RUN_SQL, (class_year,))
        classes = [c for c in (_int(x) for x in db.query(CLASSES_SQL)["class_year"]) if c is not None]
    except (psycopg.Error, db.DataNotReady) as exc:
        log.warning("prospects: the board is not readable (%s)", str(exc).splitlines()[0] if str(exc) else type(exc).__name__)
        return {"available": False, "reason": "no_table", "class_year": class_year, "words": NO_TABLE_WORDS, "source": P.SOURCE}
    if df.empty:
        return {"available": False, "reason": "empty", "class_year": class_year, "words": EMPTY_WORDS.format(year=class_year),
                "source": P.SOURCE}
    films = _film_counts(class_year)
    rows: list[dict] = []
    pos_n: dict[str, int] = {}
    for i, d in enumerate(df.to_dict("records"), 1):
        pos_n[d["position"]] = pos_n.get(d["position"], 0) + 1
        rows.append(_row(d, i, pos_n[d["position"]], films.get(str(d["athlete_id"]), 0)))
    rankings = _rankings(class_year, rows)
    seeded = _ts(run.iloc[0]["seeded_at"]) if not run.empty else _ts(df["seeded_at"].max())
    season = _int(run.iloc[0]["season"]) if not run.empty else _int(df["season"].max())
    ranked_at = _ts(df["updated_at"].dropna().max()) if df["updated_at"].notna().any() else None
    n_ranked = sum(1 for r in rows if r["ranked"])
    by_pos = {p: sum(1 for r in rows if r["position"] == p) for p in P.POSITIONS}
    by_level = {lvl: sum(1 for r in rows if r["level"] == lvl) for lvl in ("FBS", "FCS", "other")}
    return {"available": True, "class_year": class_year, "season": season, "rows": rows, "total": len(rows),
            "classes": classes or [class_year],
            "n_ranked": n_ranked, "by_position": by_pos, "by_level": by_level,
            "seeded_at": seeded, "seeded_words": _date_words(seeded), "ranked_at": ranked_at,
            "ranked_words": _date_words(ranked_at),
            "method_words": METHOD_WORDS.format(season=season or "last", floor=P.MIN_POINTS),
            "scoring_words": P.SCORING_WORDS, "caveats": list(P.CAVEATS),
            "rankings": rankings,
            "source": {**P.SOURCE, "season": season}}


RANKINGS_OFF = {"available": False, "words": "The outside rookie rankings are not loaded for this class."}


def _rankings(class_year: int, rows: list[dict]) -> dict:
    """DY-9: attach ``rk`` to each board row (in place) and append the ranked players with no visible board row
    (``on_board: false``: not on the season's roster, a transfer to confirm, a freshman by the roster). The answer's
    ``rankings`` block: the snapshot, the providers (each with ``shown``: its own ranks are on the page only once its
    terms were checked, public_ok), the methodology and the disclosure. Every failure leaves the board as it was."""
    for r in rows:
        r.setdefault("id", r["athlete_id"])
        r.setdefault("on_board", True)
        r.setdefault("rk", None)
    try:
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
                      **{c: 0 for c in ("games", "pass_cmp", "pass_att", "pass_yds", "pass_td", "pass_int", "rush_att",
                                        "rush_yds", "rush_td", "rec", "rec_yds", "rec_td")},
                      "points": None, "ppg": None, "seed_rank": None, "seed_pos_rank": None, "our_rank": None,
                      "tier": None, "notes": None, "fp_id": None, "sleeper_id": None, "youtube_id": None, "film": 0,
                      "updated": None, "rank": None, "pos_rank": None, "ranked": False,
                      "line": "Not on our board: no college line from the season's files"})
    extra.sort(key=lambda r: (r["rk"]["superflex"] or {}).get("rank") or 999)
    rows.extend(extra)
    n = {f: sum(1 for v in per.values() if (v.get(f) or {}).get("rank")) for f in PRK.FORMATS}
    snap_s = _ts(snap)
    return {"available": True, "snapshot_date": snap_s, "snapshot_words": _date_words(snap_s),
            "methodology": PRK.METHODOLOGY, "players": len(per), "ranked": n, "off_board": len(extra),
            "sources": sources, "disclosure": PRK.DISCLOSURE,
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


def _film_counts(class_year: int) -> dict[str, int]:
    """Approved, playable videos per prospect; {} when the film schema is not there yet (the board is right without)."""
    try:
        df = db.query(FILM_COUNT_SQL, (class_year,))
    except (psycopg.Error, db.DataNotReady) as exc:
        log.info("prospects: no film counts (%s)", type(exc).__name__)
        return {}
    return {str(r["athlete_id"]): int(r["n"]) for r in df.to_dict("records")}


def _seconds_words(s: int | None) -> str | None:
    if s is None:
        return None
    h, rest = divmod(int(s), 3600)
    m, sec = divmod(rest, 60)
    return f"{h}:{m:02d}:{sec:02d}" if h else f"{m}:{sec:02d}"


def _coverage_words(coverage: str | None, verified: bool) -> str | None:
    if not coverage:
        return None
    w = F.COVERAGE_WORDS.get(coverage, "Film")
    if coverage in ("highlights", "other") or verified:
        return w
    return f"{w}, as the uploader describes it"


def _film_item(d: dict) -> dict:
    vid = str(d["video_id"])
    cov = _str(d.get("coverage"))
    verified = bool(d.get("coverage_verified"))
    markers = d.get("markers") or []
    if isinstance(markers, str):
        markers = json.loads(markers)
    channel_id = _str(d.get("channel_id"))
    return {"video_id": vid, "kind": "film", "section": "highlights" if cov == "highlights" else "game",
            "title": _str(d.get("title")), "channel": _str(d.get("channel_title")),
            "channel_url": f"https://www.youtube.com/channel/{channel_id}" if channel_id else None,
            "published": _ts(d.get("published_at")), "length": _seconds_words(_int(d.get("duration_s"))),
            "season": _int(d.get("season")), "phase": _str(d.get("phase")), "opponent": _str(d.get("opponent")),
            "scope": _str(d.get("scope")), "coverage": cov, "coverage_words": _coverage_words(cov, verified),
            "verified": verified, "embed": bool(d.get("embed")),
            "watch_url": f"https://www.youtube.com/watch?v={vid}",
            "markers": [{"start_s": int(m["start_s"]), "label": str(m["label"]), "at": _seconds_words(int(m["start_s"]))}
                        for m in markers if isinstance(m, dict) and m.get("start_s") is not None]}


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
    try:
        df = db.query(FILM_SQL, (class_year, athlete_id))
        film = [_film_item(d) for d in df.to_dict("records")]
    except (psycopg.Error, db.DataNotReady) as exc:
        log.info("prospects: no film for %s/%s (%s)", class_year, athlete_id, type(exc).__name__)
        film = []
    items: list[dict] = []
    pin_id = youtube_id(_str(pin.iloc[0]["highlight_url"])) if pin is not None and not pin.empty else None
    if pin_id:
        same = next((x for x in film if x["video_id"] == pin_id), None)
        lead = {**(same or {"video_id": pin_id, "title": None, "channel": None, "channel_url": None, "published": None,
                            "length": None, "season": None, "phase": None, "opponent": None, "scope": None,
                            "coverage": None, "coverage_words": None, "verified": False, "embed": True,
                            "watch_url": f"https://www.youtube.com/watch?v={pin_id}", "markers": []}),
                "kind": "pin", "section": "highlights"}
        items.append(lead)
    items += [x for x in film if x["video_id"] != pin_id]
    return {**base, "available": True, "items": items,
            "highlights": sum(1 for x in items if x["section"] == "highlights"),
            "game": sum(1 for x in items if x["section"] == "game"),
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
    _cache.clear()
    _film_cache.clear()


@router.get(PATH)
def prospects(response: Response, class_year: int | None = None, position: str | None = None):
    return _json(answer(class_year, position), response)


@router.get(PATH + "/{class_year}/{athlete_id}/film")
def prospect_film(response: Response, class_year: int, athlete_id: str):
    return _json(film_answer(class_year, athlete_id), response)
