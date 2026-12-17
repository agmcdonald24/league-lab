"""DY-7 (Iteration 39), reworked for the December 2026 audit: the **Prospect Explorer** — the next NFL draft class's
college production, with our editorial layer on top once anything is published (docs/DYNASTY.md § 4b; the table
scripts/hosted_prospects.sql; the seed scripts/prospects_seed.py and ``league_lab.prospects``).

``GET /api/prospects?class_year=<year>&position=ALL|QB|RB|WR|TE`` — the class's rows that are not hidden. Three datasets
with three dates, never mixed: **production** (the seed: the season's line, the standardized half-PPR points, the
production ranks overall and within the position, the percentile within the position), **our evaluation** (the hand
columns: tier, order within the tier, reason, risk, the day reviewed — shown only for rows whose ``review_status`` is
``published``) and, when a row has one, his **declaration** (a hand column too, separate from the review). The
evaluated come first, by tier; everyone else is the production-sorted pool and keeps his production rank — an
unreviewed player is never "rank N+1". With nothing published the answer says so (``grades_published: false``) and the
screen is an explorer, not a board. No class given: the newest class in the table. No table, no database, no rows:
``available: false`` with the reason in words.

The touchdown caveat follows the seed actually in the table: ``seed_runs.source`` records the attribution rule the run
used (``td_rule``); a seed written before rule 2 still says its touchdown passes are undercounted.

Nothing here is read from Sleeper or any league: the answer is the same for every visitor (``capital`` is the marked
hook for "the picks I own", unavailable until a pick inventory exists). Cached five minutes per class in ``memo``
region ``prospects``; an unavailable answer one minute.
"""

from __future__ import annotations

import json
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
NO_TABLE_WORDS = "The prospect explorer is not available right now."
EMPTY_WORDS = "The {year} class has no rows yet: the seed has not been written."
METHOD_WORDS = ("Seeded from the {season} college season: every junior, senior and sophomore quarterback, back, receiver and "
                "tight end with at least {floor:g} half-PPR points. The order is production. An evaluation of ours (a tier, "
                "a reason, a risk) is added by hand and shown only once it is published.")
BASIS_WORDS = ("Standardized half-PPR college points: one basis for every visitor, whatever your league scores "
               "(a full-PPR or superflex league included). It ranks production, not fantasy value in your league.")
CAPITAL_WORDS = ("Linking prospects to the rookie picks you own needs a pick inventory for your league, which is not "
                 "connected to this screen yet.")
REVIEW_STATUSES = ("unreviewed", "draft", "published")
DECLARATIONS = ("declared", "returning")

_BASE_COLS = """athlete_id, name, first_name, last_name, position, school, conference, level, year, year_word, eligible,
       height_in, weight_lb, headshot_url, season, games, pass_cmp, pass_att, pass_yds, pass_td, pass_int,
       rush_att, rush_yds, rush_td, rec, rec_yds, rec_td, points, ppg, seed_rank, seed_pos_rank, seeded_at,
       our_rank, tier, notes, fp_id, sleeper_id"""
_TAIL = """
  from prospects.board
 where class_year = %s and not hidden
 order by seed_rank
"""
ROWS_SQL = f"""
select {_BASE_COLS}, highlight_url, updated_at,
       tier_order, reason, risk, reviewed_on, review_status, declaration{_TAIL}"""
# the board before the editorial columns (the December 2026 audit): read when the table on Neon does not have them yet
# — the nightly's hosted_prospects.sql adds them. Nothing is published on such a table, by definition.
ROWS_SQL_BEFORE_EDITORIAL = f"""
select {_BASE_COLS}, highlight_url, updated_at{_TAIL}"""
# the board as it first shipped (2026-12-16, before the tapes)
ROWS_SQL_BEFORE_TAPES = f"""
select {_BASE_COLS}, updated_at{_TAIL}"""
ROWS_SQLS = (ROWS_SQL, ROWS_SQL_BEFORE_EDITORIAL, ROWS_SQL_BEFORE_TAPES)
CLASS_SQL = "select max(class_year) as class_year from prospects.board"
RUN_SQL = """
select season, rows, seeded_at, source from prospects.seed_runs where class_year = %s order by seeded_at desc limit 1
"""
db.not_kept(*ROWS_SQLS, CLASS_SQL, RUN_SQL)       # the memo below is the cache (five minutes); the SQL cache would double it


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


def _line(r: dict, *, td_floor: bool = False) -> str:
    """The season in a few words, by position: what a scout would say first. ``td_floor``: the seed undercounts
    touchdown passes (rule 1), so a passing or receiving touchdown count is "at least"."""
    pos = r["position"]
    g = r["games"]
    lo = "at least " if td_floor else ""
    if pos == "QB":
        s = f"{r['pass_yds']:,} yds, {lo}{r['pass_td']} TD, {r['pass_int']} INT passing"
        if r["rush_yds"] >= 200 or r["rush_td"] >= 3:
            s += f"; {r['rush_yds']:,} yds, {r['rush_td']} TD rushing"
    elif pos == "RB":
        s = f"{r['rush_att']} carries, {r['rush_yds']:,} yds, {r['rush_td']} TD"
        if r["rec"] >= 10:
            s += f"; {r['rec']} catches, {r['rec_yds']:,} yds"
    else:
        s = f"{r['rec']} catches, {r['rec_yds']:,} yds, {lo}{r['rec_td']} TD"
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


def _tier_key(tier: str | None) -> tuple:
    """Tiers in reading order: numbers first by value ('1' < '2' < '10'), then words by letter; none last."""
    if tier is None or not str(tier).strip():
        return (2, 0, "")
    t = str(tier).strip()
    return (0, int(t), "") if t.isdigit() else (1, 0, t.lower())


def td_rule_of(source) -> int:
    """The touchdown attribution rule a seed run recorded in ``seed_runs.source`` (JSON); 1 when it recorded none."""
    try:
        d = json.loads(source) if isinstance(source, str) else (source or {})
        return int(d.get("td_rule") or 1)
    except (TypeError, ValueError, AttributeError):
        return 1


def _row(d: dict, *, td_floor: bool) -> dict:
    counts = {k: _int(d.get(k)) or 0 for k in ("games", "pass_cmp", "pass_att", "pass_yds", "pass_td", "pass_int",
                                                 "rush_att", "rush_yds", "rush_td", "rec", "rec_yds", "rec_td")}
    status = _str(d.get("review_status")) or "unreviewed"
    decl = _str(d.get("declaration"))
    r = {"athlete_id": _str(d["athlete_id"]), "name": _str(d["name"]), "position": _str(d["position"]),
         "school": _str(d["school"]), "conference": _str(d.get("conference")), "level": _str(d.get("level")),
         "year": _int(d.get("year")), "year_word": _str(d.get("year_word")), "eligible": _str(d.get("eligible")),
         "height_in": _int(d.get("height_in")), "height_words": P.height_words(_int(d.get("height_in"))),
         "weight_lb": _int(d.get("weight_lb")), "headshot_url": _str(d.get("headshot_url")),
         "season": _int(d.get("season")), **counts,
         "points": _float(d.get("points")), "ppg": _float(d.get("ppg")),
         # production: the seed's place in the whole class and within the position (by the season's points)
         "seed_rank": _int(d.get("seed_rank")), "seed_pos_rank": _int(d.get("seed_pos_rank")),
         # our evaluation: on the page only when published (a draft's tier, reason and risk never leave the table)
         "review_status": status if status in REVIEW_STATUSES else "unreviewed",
         "our_rank": None, "tier": None, "tier_order": None, "reason": None, "risk": None, "reviewed_on": None,
         "notes": None,
         # his declaration is a fact about him, not about our review: kept apart
         "declaration": decl if decl in DECLARATIONS else None,
         "fp_id": _str(d.get("fp_id")), "sleeper_id": _str(d.get("sleeper_id")),
         "youtube_id": youtube_id(_str(d.get("highlight_url"))),
         "updated": _ts(d.get("updated_at"))}
    r["evaluated"] = r["review_status"] == "published"
    if r["evaluated"]:
        r.update(our_rank=_int(d.get("our_rank")), tier=_str(d.get("tier")), tier_order=_int(d.get("tier_order")),
                 notes=_str(d.get("notes")),
                 reason=_str(d.get("reason")), risk=_str(d.get("risk")), reviewed_on=_ts(d.get("reviewed_on")))
    r["line"] = _line(r, td_floor=td_floor)
    return r


def _percentiles(rows: list[dict]) -> None:
    """Within the position, among the rows on the page: the share of the others he out-produced (0–100), by the
    season's points and by points per game. A position with one row has none."""
    for key, out in (("points", "points_pos_pctile"), ("ppg", "ppg_pos_pctile")):
        by_pos: dict[str, list[float]] = {}
        for r in rows:
            if r[key] is not None:
                by_pos.setdefault(r["position"], []).append(r[key])
        for r in rows:
            vals = by_pos.get(r["position"], [])
            if r[key] is None or len(vals) < 2:
                r[out] = None
            else:
                r[out] = round(100 * sum(1 for v in vals if v < r[key]) / (len(vals) - 1))
    n = {}
    for r in rows:
        n[r["position"]] = n.get(r["position"], 0) + 1
    for r in rows:
        r["pos_n"] = n[r["position"]]


def _read_rows(class_year: int):
    """(the rows, has_editorial) through the newest statement the table supports."""
    last: Exception | None = None
    for i, stmt in enumerate(ROWS_SQLS):
        try:
            return db.query(stmt, (class_year,)), i == 0
        except psycopg.errors.UndefinedColumn as exc:
            last = exc
            log.warning("prospects: the board lacks a column of the %s shape (the sync's hosted_prospects.sql adds it); reading an older shape",
                        ("editorial", "tapes", "first")[i])
    raise last  # type: ignore[misc]


def build(class_year: int | None) -> dict:
    try:
        if class_year is None:
            cy = db.scalar(CLASS_SQL)
            class_year = _int(cy)
            if class_year is None:
                return {"available": False, "reason": "empty", "class_year": None, "words": EMPTY_WORDS.format(year="next"),
                        "source": P.SOURCE}
        df, has_editorial = _read_rows(class_year)
        run = db.query(RUN_SQL, (class_year,))
    except (psycopg.Error, db.DataNotReady) as exc:
        log.warning("prospects: the board is not readable (%s)", str(exc).splitlines()[0] if str(exc) else type(exc).__name__)
        return {"available": False, "reason": "no_table", "class_year": class_year, "words": NO_TABLE_WORDS, "source": P.SOURCE}
    if df.empty:
        return {"available": False, "reason": "empty", "class_year": class_year, "words": EMPTY_WORDS.format(year=class_year),
                "source": P.SOURCE}
    # the rule the seed in the table was written with: no run on record, or a run that recorded none, is rule 1
    td_rule = td_rule_of(run.iloc[0]["source"]) if not run.empty and "source" in run.columns else 1
    td_floor = td_rule < P.TD_RULE
    rows = [_row(d, td_floor=td_floor) for d in df.to_dict("records")]
    _percentiles(rows)
    # the evaluated first, by tier then the order within it (then our overall rank, then production); the pool after,
    # in production order — two lists in one answer, told apart by `evaluated`
    rows.sort(key=lambda r: (0, _tier_key(r["tier"]), r["tier_order"] if r["tier_order"] is not None else 10**6,
                             r["our_rank"] if r["our_rank"] is not None else 10**6, r["seed_rank"] or 10**6)
              if r["evaluated"] else (1, (0, 0, ""), 0, 0, r["seed_rank"] or 10**6))
    seeded = _ts(run.iloc[0]["seeded_at"]) if not run.empty else _ts(df["seeded_at"].max())
    season = _int(run.iloc[0]["season"]) if not run.empty else _int(df["season"].max())
    evaluated = [r for r in rows if r["evaluated"]]
    reviewed = sorted(x for x in (r["reviewed_on"] or r["updated"] for r in evaluated) if x)
    evaluated_at = reviewed[-1] if reviewed else None
    by_pos = {p: sum(1 for r in rows if r["position"] == p) for p in P.POSITIONS}
    by_level = {lvl: sum(1 for r in rows if r["level"] == lvl) for lvl in ("FBS", "FCS", "other")}
    by_level["unknown"] = sum(1 for r in rows if r["level"] is None)
    td_note = ("undercounted on this seed: the source names one scorer per touchdown pass and only he was credited"
               if td_floor else None)
    return {"available": True, "class_year": class_year, "season": season, "rows": rows, "total": len(rows),
            "n_evaluated": len(evaluated), "grades_published": bool(evaluated),
            "evaluated_at": evaluated_at, "evaluated_words": _date_words(evaluated_at),
            "editorial_columns": has_editorial,
            "by_position": by_pos, "by_level": by_level,
            "tiers": sorted({r["tier"] for r in evaluated if r["tier"]}, key=_tier_key),
            "has_declarations": any(r["declaration"] for r in rows),
            "seeded_at": seeded, "seeded_words": _date_words(seeded),
            "method_words": METHOD_WORDS.format(season=season or "last", floor=P.MIN_POINTS),
            "scoring_words": P.SCORING_WORDS, "basis_words": BASIS_WORDS,
            "td_rule": td_rule, "caveats": P.caveats_for(td_rule),
            # a known limitation beside the number it limits: the stat keys the screen marks, each with its reason
            "stat_notes": {"rec_td": td_note, "pass_td": td_note,
                           "games": "games with a carry, a catch or a pass of his: a floor"},
            "validation": dict(P.VALIDATION) if not td_floor else None,
            "capital": {"available": False, "reason": "pick_inventory", "words": CAPITAL_WORDS},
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
