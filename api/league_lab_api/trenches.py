"""TR-1: In the Trenches (docs/TRENCHES.md is the contract; the rules live in ``league_lab.trenches``).

* ``GET /api/matchups/trenches`` — the week's slate: every game, both directions, one short change each.
* ``GET /api/matchups/trenches/{game_id}?offense=`` — one direction's evidence.
* ``GET /api/matchups/trenches/mine?league=&team=`` — a roster's running backs by id (bench, IR and taxi named). Its own
  request, so the two answers above are the same for everyone.

The slate and the details come from one build, kept two minutes and dropped at a new publication; ESPN's feed is
laid over it at request time. **Research only**: nothing here is read by a projection, a lineup call or a rank."""

from __future__ import annotations

import pandas as pd
from fastapi import APIRouter, HTTPException, Response
from league_lab import clock, memo
from league_lab import injury_feed as F
from league_lab import trenches as T
from league_lab.audit import decision_week
from league_lab.teams import spell

from . import availability as AV
from . import refleague, venues
from . import research as R
from .db import missing_relations, query

router = APIRouter()
_cache = memo.region("trenches", ttl=120.0, max_entries=4, published=True)
WEEKS_SQL = """select season, week, bool_or(is_final) as any_final from analytics.mart_trench_game
               group by season, week order by season, week"""


def clear() -> None:
    _cache.clear()


def _feed() -> dict | None:
    try:
        return F.feed().snapshot() if AV.enabled() else None
    except Exception:  # noqa: BLE001 - ESPN is an overlay: the official report still answers without it
        return None


def _saved(season: int, week: int) -> dict:
    there = query("select to_regclass('ops.trench_snapshots') is not null as ok")
    if there.empty or not bool(there.iloc[0]["ok"]):
        return {}                                       # the deploy lands before the first run that writes it
    return T.saved(query(T.SAVED_SQL, (season, week), ttl=120))


def _weeks() -> tuple[int | None, list[int], int | None]:
    """(season, its weeks, the week being decided)."""
    w = query(WEEKS_SQL)
    if w.empty:
        return None, [], None
    season = int(w["season"].max())
    weeks = [int(x) for x in w.loc[w["season"] == season, "week"]]
    now = decision_week(query, season)
    return season, weeks, now if now in weeks else (weeks[-1] if weeks else None)


def build(season: int, week: int) -> dict:
    feed = _feed()
    key = (season, week, clock.now_floored(5), (feed or {}).get("fetched_at"))
    hit = _cache.get(key)
    if hit is None:
        hit = T.build(query, season, week, now=clock.now(), feed=feed, saved=_saved(season, week))
        _cache.put(key, hit)
    return hit


def slate(season: int | None = None, week: int | None = None) -> dict:
    base = {"notice": None, "season": season, "week": week, "weeks": [], "current_week": None, "snapshot_id": None,
            "method": T.METHOD, "updated_at": None, "research_only": True, "words": T.WORDS, "games": [], "rows": []}
    if missing_relations(T.MARTS):
        return {**base, "status": "missing", "notice": "In the Trenches is being built and appears after the next data refresh."}
    newest, weeks, current = _weeks()
    if newest is None:
        return {**base, "status": "empty", "notice": "No regular-season schedule is loaded yet."}
    if season is not None and season != newest:
        old = query("select distinct week from analytics.mart_trench_game where season = %s order by week", (season,))
        weeks, current = [int(w) for w in old["week"]], None
        if not weeks:
            return {**base, "status": "empty", "notice": f"No dated depth charts for {season}: this view starts with {T.SEASON_START}."}
    season = season or newest
    week = week or current or weeks[-1]
    if week not in weeks:
        return {**base, "season": season, "week": week, "weeks": weeks, "current_week": current, "status": "empty",
                "notice": f"No regular-season games in Week {week}."}
    b = build(season, week)
    return {**base, "status": "ready" if b["rows"] else "empty", "season": season, "week": week, "weeks": weeks,
            "current_week": current, "snapshot_id": b["snapshot_id"], "updated_at": b["updated_at"], "games": venues.add(b["games"], season, week),
            "rows": b["rows"], "notice": None if b["rows"] else f"No regular-season games in Week {week}."}


def detail(game_id: str, offense: str) -> dict:
    if missing_relations(T.MARTS):
        raise HTTPException(503, "In the Trenches is being built and appears after the next data refresh.")
    g = query("select season, week, team from analytics.mart_trench_game where game_id = %s", (game_id,))
    if g.empty:
        raise HTTPException(404, "No such game in this view.")
    team = spell(offense)
    if team not in set(g["team"]):
        raise HTTPException(400, "That team does not play in this game.")
    d = build(int(g.iloc[0]["season"]), int(g.iloc[0]["week"]))["details"].get((game_id, team))
    if d is None:
        raise HTTPException(404, "No such game in this view.")
    return d


def roster_slots(ctx: R.Ctx, team: int, positions: tuple[str, ...]) -> dict[str, str]:
    """gsis_id -> "starter" | "bench" | "ir" | "taxi": where one roster's players at ``positions`` sit."""
    if ctx.house:
        df = query("""select r.gsis_id, r.is_current_starter as starter, r.is_on_ir as ir, r.is_on_taxi as taxi
                      from analytics.mart_league_roster_membership as r
                      join analytics.dim_player as p on p.gsis_id = r.gsis_id
                      where r.league_id = %s and r.roster_id = %s and r.gsis_id is not null and p.position = any(%s)""",
                   (ctx.league_id, team, list(positions)))
        rows = [(r["gsis_id"], bool(r["starter"]), bool(r["ir"]), bool(r["taxi"])) for r in df.to_dict("records")]
    else:
        me = next((r for r in ctx.rosters if int(r["roster_id"]) == team), None) or {}
        sids = [str(p) for p in dict.fromkeys([*(me.get("players") or []), *(me.get("reserve") or []), *(me.get("taxi") or [])])]
        ids = query("""select m.sleeper_id, m.gsis_id from analytics.player_id_map as m
                       join analytics.dim_player as p on p.gsis_id = m.gsis_id
                       where m.sleeper_id = any(%s) and p.position = any(%s)""", (sids, list(positions))) if sids else pd.DataFrame()
        s, i, t = ({str(p) for p in me.get(k) or []} for k in ("starters", "reserve", "taxi"))
        rows = [(r["gsis_id"], r["sleeper_id"] in s, r["sleeper_id"] in i, r["sleeper_id"] in t) for r in ids.to_dict("records")]
    return {g: "ir" if ir else "taxi" if taxi else "starter" if starter else "bench" for g, starter, ir, taxi in rows}


def mine(league: str, team: int | None, source: str | None = None) -> dict:
    """The roster's running backs by gsis id, each with where he sits. By id only."""
    if refleague.is_reference(league) or team is None:
        return {"league": league, "team": team, "players": []}
    slot = roster_slots(R.context(league, source), team, ("RB", "FB"))
    return {"league": league, "team": team, "players": [{"gsis_id": g, "slot": s} for g, s in sorted(slot.items())]}


@router.get("/api/matchups/trenches")
def slate_route(response: Response, season: int | None = None, week: int | None = None):
    from .main import _json
    return _json(slate(season, week), response)


@router.get("/api/matchups/trenches/mine")            # before /{game_id}: a path of its own, never a game
def mine_route(league: str, response: Response, team: int | None = None, source: str | None = None):
    from .main import _json
    return _json(mine(league, team, source), response)


@router.get("/api/matchups/trenches/{game_id}")
def detail_route(game_id: str, offense: str, response: Response):
    from .main import _json
    return _json(detail(game_id, offense), response)
