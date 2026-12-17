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
db.not_kept(ROWS_SQL, ROWS_SQL_BEFORE_TAPES, CLASS_SQL, RUN_SQL, FILM_COUNT_SQL, PIN_SQL, FILM_SQL)       # the memo below is the cache (five minutes); the SQL cache would double it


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
    seeded = _ts(run.iloc[0]["seeded_at"]) if not run.empty else _ts(df["seeded_at"].max())
    season = _int(run.iloc[0]["season"]) if not run.empty else _int(df["season"].max())
    ranked_at = _ts(df["updated_at"].dropna().max()) if df["updated_at"].notna().any() else None
    n_ranked = sum(1 for r in rows if r["ranked"])
    by_pos = {p: sum(1 for r in rows if r["position"] == p) for p in P.POSITIONS}
    by_level = {lvl: sum(1 for r in rows if r["level"] == lvl) for lvl in ("FBS", "FCS", "other")}
    return {"available": True, "class_year": class_year, "season": season, "rows": rows, "total": len(rows),
            "n_ranked": n_ranked, "by_position": by_pos, "by_level": by_level,
            "seeded_at": seeded, "seeded_words": _date_words(seeded), "ranked_at": ranked_at,
            "ranked_words": _date_words(ranked_at),
            "method_words": METHOD_WORDS.format(season=season or "last", floor=P.MIN_POINTS),
            "scoring_words": P.SCORING_WORDS, "caveats": list(P.CAVEATS),
            "source": {**P.SOURCE, "season": season}}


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
