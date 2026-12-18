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
"""

from __future__ import annotations

import logging
import re
import time
from urllib.parse import parse_qs, urlparse

import psycopg
from fastapi import APIRouter, Response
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
       our_rank, tier, notes, fp_id, sleeper_id, highlight_url, rank_1qb, rank_sf, updated_at
  from prospects.board
 where class_year = %s and not hidden
 order by our_rank nulls last, seed_rank
"""
# the board as it shipped (2026-12-16, before the tapes): read when the table on Neon has no highlight_url yet — the
# nightly's hosted_prospects.sql adds it; until then the page is right without the tapes rather than "not available"
# SEO-1: the format ranks (rank_1qb, rank_sf), added by the nightly's hosted_prospects.sql — read without them until then
ROWS_SQL_BEFORE_FORMATS = ROWS_SQL.replace(", rank_1qb, rank_sf, updated_at", ", updated_at")
ROWS_SQL_BEFORE_TAPES = ROWS_SQL_BEFORE_FORMATS.replace(", highlight_url, updated_at", ", updated_at")
CLASS_SQL = "select max(class_year) as class_year from prospects.board"
RUN_SQL = """
select season, rows, seeded_at from prospects.seed_runs where class_year = %s order by seeded_at desc limit 1
"""
db.not_kept(ROWS_SQL, ROWS_SQL_BEFORE_FORMATS, ROWS_SQL_BEFORE_TAPES, CLASS_SQL, RUN_SQL)       # the memo below is the cache (five minutes); the SQL cache would double it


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


_YT_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")
_YT_URL = re.compile(r"^https://(?:www\.|m\.)?(?:youtube\.com|youtu\.be)/")


def youtube_id(url: str | None) -> str | None:
    """The 11-character video id out of a YouTube link (watch?v=, youtu.be/, /shorts/, /embed/, /live/) or a bare id;
    None for anything else. Only the id reaches the page: the embed is built there, on youtube-nocookie.com."""
    if not url:
        return None
    url = url.strip()
    if _YT_ID.match(url):
        return url
    if not _YT_URL.match(url):
        return None
    u = urlparse(url)
    cand = parse_qs(u.query).get("v", [None])[0]
    if not cand:
        parts = [x for x in u.path.split("/") if x]
        if u.netloc.endswith("youtu.be"):
            cand = parts[0] if parts else None
        elif len(parts) >= 2 and parts[0] in ("shorts", "embed", "live", "v"):
            cand = parts[1]
    return cand if cand and _YT_ID.match(cand) else None


def _row(d: dict, rank: int, pos_rank: int) -> dict:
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
         "rank_1qb": _int(d.get("rank_1qb")), "rank_sf": _int(d.get("rank_sf")),        # SEO-1: our format ranks
         "fp_id": _str(d.get("fp_id")), "sleeper_id": _str(d.get("sleeper_id")),
         "youtube_id": youtube_id(_str(d.get("highlight_url"))),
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
        # the newest table first; an older one (the nightly's hosted_prospects.sql not run yet) without its new columns
        try:
            df = db.query(ROWS_SQL, (class_year,))
        except psycopg.errors.UndefinedColumn:
            log.warning("prospects: the board has no rank_1qb / rank_sf yet (the sync's hosted_prospects.sql adds them)")
            try:
                df = db.query(ROWS_SQL_BEFORE_FORMATS, (class_year,))
            except psycopg.errors.UndefinedColumn:
                log.warning("prospects: the board has no highlight_url column yet; read without the tapes")
                df = db.query(ROWS_SQL_BEFORE_TAPES, (class_year,))
        run = db.query(RUN_SQL, (class_year,))
    except (psycopg.Error, db.DataNotReady) as exc:
        log.warning("prospects: the board is not readable (%s)", str(exc).splitlines()[0] if str(exc) else type(exc).__name__)
        return {"available": False, "reason": "no_table", "class_year": class_year, "words": NO_TABLE_WORDS, "source": P.SOURCE}
    if df.empty:
        return {"available": False, "reason": "empty", "class_year": class_year, "words": EMPTY_WORDS.format(year=class_year),
                "source": P.SOURCE}
    rows: list[dict] = []
    pos_n: dict[str, int] = {}
    for i, d in enumerate(df.to_dict("records"), 1):
        pos_n[d["position"]] = pos_n.get(d["position"], 0) + 1
        rows.append(_row(d, i, pos_n[d["position"]]))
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


@router.get(PATH)
def prospects(response: Response, class_year: int | None = None, position: str | None = None):
    return _json(answer(class_year, position), response)
