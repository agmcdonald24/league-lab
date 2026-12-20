"""Round 3: the Film Room grouped by player and game (docs/FILM_ROOM.md § "Round 3 contract").

``GET /api/film/groups`` — the filters of ``GET /api/film`` (``film_api.filters``: season, week, position, player
(gsis id, or ``CLASS:ATHLETE`` at the college level), q, type, channel, opponent, school, class_year, phase,
coverage) plus ``scope`` (``all | my_team | watchlist | free_agents | opponent``, with ``league`` / ``team``) and
``auto_week`` → ``{available, level, groups, total_groups, total_videos, total_games, total_reels, page, per_page,
facets, latest, week_was_auto, week_widened, empty_hint, all_weeks, filters, scope, scope_week, scope_words, words}``.
``all_weeks`` (NFL, an answer with a week): ``{groups, videos, games, reels}`` for the same filters and scope without
the week — the count on the screen's "All weeks" action, a zero-result week included; null otherwise.

The order of work is the contract's, all in one SQL statement: filters (and the scope's gsis ids) → the published
view's eligibility (the view itself) → one row per (group, video) → groups → their count → the page. A group's key is
``film_items.group_key`` (``GKEY`` here is the same rule in SQL): one NFL game per player (gsis, season, phase, game
id), one college game (class, athlete, season, game id), one season / multi-game reel set per player and season, and
an upload with no resolved game on its own (``v:``) — a weekly assignment is never invented. A group's ``sources``
(≤ ``MAX_SOURCES``) are ordered playable first (embeddable and not ``restricted`` / ``unavailable``), then
``source_priority`` (lower leads: Curtain Call Replays is seeded 10), then the newest upload, then the video id;
``lead`` is the first. ``videos`` counts the group's distinct uploads (all of them, not only the sources shown).
Groups are ordered season desc, week desc, then the player's name, then the key (a stable tie-breaker). The API never
picks a week itself: ``auto_week=1`` only marks a week the client sent as its automatic default (dropped for a player).
A non-game group's ``key`` is what the drawer receives as ``vs``.

``stat_line``: a short position line from ``analytics.fct_player_game`` for the page's NFL game groups (one batched
query; null when the mart has no row or cannot be read). Football numbers never come from YouTube.

Scopes (NFL only) reuse the app's own league reads (``research.context`` / ``research.rostered``: the house marts or
the provider's rosters; ``ondemand.opponent_safe`` + ``myweek.MATCHUP_DB_SQL`` for the week's opponent;
``watchlist.saved`` for the signed-in viewer). The ids go into the SQL as a parameter, before pagination; a private
answer is never kept in the shared cache and is sent ``no-store``. Nothing here calls YouTube.
"""

from __future__ import annotations

import logging

import pandas as pd
import psycopg
from fastapi import APIRouter, Request, Response
from fastapi.responses import JSONResponse
from league_lab import memo

from . import db
from . import film_api as FA
from . import film_items as FI
from .main import _json

log = logging.getLogger("league_lab_api.film_groups")

router = APIRouter()
MAX_SOURCES = 12
PER_PAGE = 20
SCOPES = ("all", "my_team", "watchlist", "free_agents", "opponent")
PRIVATE_SCOPES = ("my_team", "watchlist", "free_agents", "opponent")
_group_cache = memo.region("film_groups", ttl=FA.TTL_S, max_entries=256)

NFL_PID = "coalesce(gsis_id, '')"
COLLEGE_PID = "coalesce(class_year::text, '') || ':' || coalesce(athlete_id, '')"
_SEA = "coalesce(season::text, '')"
GKEY = {
    "nfl": (f"case when scope in ('season', 'multi_game') then 's:' || {NFL_PID} || ':nfl:' || {_SEA} || ':' || scope "
            f"when nullif(game_id, '') is not null then 'n:' || {NFL_PID} || ':' || {_SEA} || ':' || coalesce(phase, '') "
            f"|| ':' || game_id else 'v:' || {NFL_PID} || ':' || video_id end"),
    "college": (f"case when scope in ('season', 'multi_game') then 's:' || {COLLEGE_PID} || ':college:' || {_SEA} || ':' "
                f"|| scope when nullif(game_id, '') is not null and clip_kind = 'condensed_game' then 't:' "
                f"|| {COLLEGE_PID} || ':' || {_SEA} || ':' || game_id "
                f"when nullif(game_id, '') is not null then 'c:' || {COLLEGE_PID} || ':' || {_SEA} || ':' "
                f"|| game_id else 'v:' || {COLLEGE_PID} || ':' || video_id end"),
}
PLAYABLE = "(coalesce(embed, false) and coalesce(playback, 'untested') not in ('restricted', 'unavailable'))"
SOURCE_ORDER = "playable desc, coalesce(source_priority, 50), published_at desc nulls last, video_id"
GROUP_ORDER = "season desc nulls last, week desc nulls last, name nulls last, gkey"
# PR 1 (Team Film): the heading counts distinct games apart from reels (a season / multi-game cut), and both apart from
# the uploads; an upload with no resolved game (``v:``) is neither
GAME_KEY = "left(gkey, 2) in ('n:', 'c:')"
REEL_KEY = "left(gkey, 2) = 's:'"


def _base(level: str, where: str) -> str:
    L = FA.LEVEL[level]
    return (f"b0 as (select {FA.cols(level)} from {L['from']} where {where}), "
            f"base as (select b0.*, {GKEY[level]} as gkey, {PLAYABLE} as playable from b0)")


def groups_sql(level: str, where: str) -> str:
    """One statement: the page of groups (limit, offset), each group's first ``MAX_SOURCES`` sources, the totals."""
    return (f"with {_base(level, where)}, "
            f"d as (select distinct on (gkey, video_id) * from base order by gkey, video_id, {SOURCE_ORDER}), "
            f"r as (select d.*, row_number() over (partition by gkey order by {SOURCE_ORDER}) as rn, "
            f"count(*) over (partition by gkey) as n_videos from d), "
            f"g as (select gkey, row_number() over (order by {GROUP_ORDER}) as ord from r where rn = 1), "
            f"p as (select gkey, ord, count(*) over () as total_groups from g order by ord limit %s offset %s) "
            f"select r.*, p.ord, p.total_groups, (select count(distinct video_id) from base) as total_videos, "
            f"(select count(distinct gkey) from base where {GAME_KEY}) as total_games, "
            f"(select count(distinct gkey) from base where {REEL_KEY}) as total_reels "
            f"from r join p on p.gkey = r.gkey where r.rn <= {MAX_SOURCES} order by p.ord, r.rn")


def count_sql(level: str, where: str) -> str:
    return (f"with {_base(level, where)} "
            f"select count(distinct gkey) as n, count(distinct video_id) as v, "
            f"count(distinct gkey) filter (where {GAME_KEY}) as games, "
            f"count(distinct gkey) filter (where {REEL_KEY}) as reels from base")


# ------------------------------------------------------------------------------------------- the stat line
STAT_SQL = """select gsis_id, game_id, position, completions, attempts, passing_yards, passing_tds, passing_interceptions,
       carries, rushing_yards, rushing_tds, targets, receptions, receiving_yards, receiving_tds
  from analytics.fct_player_game
 where gsis_id = any(%s) and game_id = any(%s)"""


def stat_line(r: dict) -> str | None:
    """A short, position-appropriate line ("18-27, 241 yds, 2 TD" · "14 car 88 yds · 3-31" · "6-88, 1 TD (9 tgt)");
    a missing number leaves its part out (never shown as 0), nothing known → None."""
    pos = (FI.s(r.get("position")) or "").upper()
    g = {k: FI.i(r.get(k)) for k in ("completions", "attempts", "passing_yards", "passing_tds", "passing_interceptions",
                                   "carries", "rushing_yards", "rushing_tds", "targets", "receptions",
                                   "receiving_yards", "receiving_tds")}

    def rush() -> str | None:
        if g["carries"] is None or g["rushing_yards"] is None:
            return None
        td = f", {g['rushing_tds']} TD" if g["rushing_tds"] else ""
        return f"{g['carries']} car {g['rushing_yards']} yds{td}"

    def rec(with_targets: bool) -> str | None:
        if g["receptions"] is None or g["receiving_yards"] is None:
            return None
        td = f", {g['receiving_tds']} TD" if g["receiving_tds"] else ""
        tgt = f" ({g['targets']} tgt)" if with_targets and g["targets"] is not None else ""
        return f"{g['receptions']}-{g['receiving_yards']}{td}{tgt}"

    parts: list[str] = []
    if pos == "QB":
        if None not in (g["completions"], g["attempts"], g["passing_yards"]):
            p = f"{g['completions']}-{g['attempts']}, {g['passing_yards']} yds"
            if g["passing_tds"] is not None:
                p += f", {g['passing_tds']} TD"
            if g["passing_interceptions"]:
                p += f", {g['passing_interceptions']} INT"
            parts.append(p)
        if g["carries"]:
            parts.append(rush() or "")
    elif pos in ("RB", "FB"):
        parts.append(rush() or "")
        if g["targets"] or g["receptions"]:
            parts.append(rec(False) or "")
    elif pos in ("WR", "TE"):
        parts.append(rec(True) or "")
        if g["carries"]:
            parts.append(rush() or "")
    parts = [p for p in parts if p]
    return " · ".join(parts) or None


def stat_lines(pairs: list[tuple[str, str]]) -> dict[tuple[str, str], str | None]:
    if not pairs:
        return {}
    try:
        df = db.query(STAT_SQL, (sorted({g for g, _ in pairs}), sorted({x for _, x in pairs})))
    except (psycopg.Error, db.DataNotReady) as exc:
        log.info("film: no stat lines (%s)", type(exc).__name__)
        return {}
    want = set(pairs)
    out: dict[tuple[str, str], str | None] = {}
    for r in df.to_dict("records"):
        k = (str(r["gsis_id"]), str(r["game_id"]))
        if k in want:
            out[k] = stat_line(r)
    return out


# ------------------------------------------------------------------------------------------- league scopes
class ScopeProblem(Exception):
    """A private scope that cannot be answered for this request: 400 (or the given status) in words."""

    def __init__(self, words: str, code: str = "bad_scope", status: int = 400) -> None:
        super().__init__(words)
        self.words, self.code, self.status = words, code, status


ID_MAP_SQL = """select sleeper_id, min(gsis_id) as gsis_id from analytics.player_id_map
 where sleeper_id = any(%s) and gsis_id is not null group by sleeper_id having count(distinct gsis_id) = 1"""


def _league_ctx(league: str | None):
    from . import refleague, research
    lg = (league or "").strip()
    if not lg:
        raise ScopeProblem("Pick a league to see its film.", "needs_league")
    if refleague.is_reference(lg):
        raise ScopeProblem("Open your league to see this.", "needs_league")
    return research.context(lg)


def _roster_ids(ctx, roster_id: int | None = None) -> list[str]:
    from . import research
    ro = research.rostered(ctx)
    if ro.empty:
        return []
    if roster_id is not None:
        ro = ro[pd.to_numeric(ro["rostered_by_roster_id"], errors="coerce") == int(roster_id)]
    return sorted({str(g) for g in ro["gsis_id"].dropna()})


def _opponent_of(ctx, team: int) -> int | None:
    from . import myweek, ondemand
    opp, _note = ondemand.opponent_safe(ctx.league_id, int(team), int(ctx.week), solve=False)
    if opp is not None and opp.get("roster_id") is not None:
        return int(opp["roster_id"])
    if ctx.house:                       # Sleeper could not say: the nightly's matchup row (myweek.opponent's fallback)
        try:
            m = db.query(myweek.MATCHUP_DB_SQL, (ctx.league_id, int(team), int(ctx.week)))
        except (psycopg.Error, db.DataNotReady):
            return None
        if not m.empty:
            return int(m.iloc[0]["roster_id"])
    return None


def _watchlist_ids(request: Request) -> list[str]:
    from . import accounts, watchlist
    try:
        on = accounts.state()[0]
    except Exception:  # noqa: BLE001 - accounts not set up on this server: no watchlist to read
        on = False
    who = accounts.current_user(request) if on else None
    if who is None:
        raise ScopeProblem("Sign in to see the film of your watchlist.", "signed_out")
    keys = [k for k, _lg in watchlist.saved(who[0])]
    ids = {k for k in keys if FI.GSIS_ID.match(k)}
    other = sorted({k for k in keys if not FI.GSIS_ID.match(k)})
    if other:
        df = db.query(ID_MAP_SQL, (other,))
        ids |= {str(g) for g in df["gsis_id"].dropna()}
    return sorted(ids)


def resolve_scope(request: Request, scope: str, league: str | None, team: int | None) -> dict:
    """{ids_in | ids_out: [gsis], week, words} for a private scope (NFL)."""
    if scope == "watchlist":
        return {"ids_in": _watchlist_ids(request), "week": None, "words": "Your watchlist"}
    if scope != "free_agents" and (league or "").strip() and team is None:
        raise ScopeProblem("Pick your team to see its film.", "needs_team")
    ctx = _league_ctx(league)
    if scope == "free_agents":
        return {"ids_out": _roster_ids(ctx), "week": None, "words": f"Free agents in {ctx.league_name}"}
    if scope == "my_team":
        return {"ids_in": _roster_ids(ctx, team), "week": None, "words": f"Your team in {ctx.league_name}"}
    if ctx.week is None:
        raise ScopeProblem("No matchup this week: the regular season is over.", "no_opponent")
    opp = _opponent_of(ctx, team)
    if opp is None:
        raise ScopeProblem(f"No opponent in week {ctx.week}.", "no_opponent")
    name = (ctx.names.get(opp, {}) or {}).get("team_name") if not ctx.house else None
    if ctx.house and name is None:
        try:
            m = db.query("select team_name from analytics.dim_league_member where league_id = %s and roster_id = %s",
                         (ctx.league_id, opp))
            name = None if m.empty else FI.s(m.iloc[0]["team_name"])
        except (psycopg.Error, db.DataNotReady):
            name = None
    return {"ids_in": _roster_ids(ctx, opp), "week": int(ctx.week),
            "words": f"Your week {ctx.week} opponent" + (f", {name}" if name else "")}


# ------------------------------------------------------------------------------------------- the answer
def _unavailable(level: str, page: int, per_page: int) -> dict:
    return {"available": False, "level": level, "groups": [], "total_groups": 0, "total_videos": 0, "total_games": 0,
            "total_reels": 0, "page": page, "per_page": per_page,
            "facets": {k: list(v) for k, v in FA.EMPTY_FACETS.items()}, "latest": None,
            "week_was_auto": False, "week_widened": False, "empty_hint": None, "all_weeks": None, "filters": {},
            "words": FA.UNAVAILABLE_WORDS}


def _groups(rows: list[dict], level: str) -> list[dict]:
    order: list[str] = []
    by: dict[str, list[dict]] = {}
    for d in rows:
        k = str(d["gkey"])
        if k not in by:
            order.append(k)
            by[k] = []
        by[k].append(d)
    out = []
    for k in order:
        rs = by[k]
        items = FA._items(rs, level)
        if not items:
            continue
        lead, d = items[0], rs[0]
        out.append({"key": k, "kind": FI.group_kind(k), "player": lead["player"], "season": lead["season"],
                    "phase": lead["phase"], "week": lead["week"], "game_id": lead["game_id"],
                    "game_date": lead["game_date"], "team": lead["team"], "opponent": lead["opponent"],
                    "stat_line": None, "videos": FI.i(d.get("n_videos")) or len(items), "lead": lead,
                    "sources": items})
    return out


def _count(level: str, flt: dict) -> tuple[int, int, int, int]:
    """(groups, videos, games, reels) for these filters."""
    where, params, _norm = FA.filters(level, **flt)
    r = FA._query(count_sql(level, where), params).iloc[0]
    return int(r["n"]), int(r["v"]), int(r["games"]), int(r["reels"])


def _all_weeks(level: str, flt: dict, ids: dict) -> dict | None:
    """PR 1: the same filters without the week — the "All weeks" action's count, on every answer that has a week
    (a zero-result week included). None without a week, or when the count cannot be read."""
    if level != "nfl" or flt.get("week") is None:
        return None
    try:
        n, v, games, reels = _count(level, {**{k: x for k, x in flt.items() if k != "week"}, **ids})
    except (psycopg.Error, db.DataNotReady):
        return None
    return {"groups": n, "videos": v, "games": games, "reels": reels}


def groups_build(level: str, page: int, per_page: int, auto: bool = False, scope: dict | None = None, **flt) -> dict:
    flt, widened = FA.auto_week(flt, auto)
    ids = {k: scope[k] for k in ("ids_in", "ids_out") if scope and k in scope}
    where, params, norm = FA.filters(level, **flt, **ids)
    try:
        frows = FA._facet_rows(level)
        rows = FA._query(groups_sql(level, where), params + (per_page, (page - 1) * per_page)).to_dict("records")
        if rows:
            total_groups, total_videos = int(rows[0]["total_groups"]), int(rows[0]["total_videos"])
            total_games, total_reels = int(rows[0].get("total_games") or 0), int(rows[0].get("total_reels") or 0)
        elif page > 1:
            total_groups, total_videos, total_games, total_reels = _count(level, {**flt, **ids})
        else:
            total_groups = total_videos = total_games = total_reels = 0
    except (psycopg.Error, db.DataNotReady) as exc:
        log.info("film: %s groups not available (%s)", level, type(exc).__name__)
        return _unavailable(level, page, per_page)
    facets, latest = FA._facets(frows, norm.get("season"))
    facets["players"] = FA.players_facet(level, norm.get("season", latest["season"] if latest else None))
    groups = _groups(rows, level)
    if level == "nfl":
        pairs = [(g["player"]["gsis_id"], g["game_id"]) for g in groups
                 if g["kind"] == "game" and g["player"]["gsis_id"] and g["game_id"]]
        lines = stat_lines(pairs)
        for g in groups:
            if g["kind"] == "game":
                g["stat_line"] = lines.get((g["player"]["gsis_id"], g["game_id"]))
    all_weeks = _all_weeks(level, flt, ids)
    hint = (FA.all_weeks_hint(level, flt, auto,
                              lambda f: all_weeks["groups"] if all_weeks else _count(level, {**f, **ids})[0])
            if total_groups == 0 else None)
    words = None if groups else (FA.EMPTY_WORDS if not frows else FA.NO_MATCH_WORDS)
    return {"available": True, "level": level, "groups": groups, "total_groups": total_groups,
            "total_videos": total_videos, "total_games": total_games, "total_reels": total_reels, "page": page,
            "per_page": per_page, "facets": facets, "latest": latest, "week_was_auto": bool(auto),
            "week_widened": widened, "empty_hint": hint, "all_weeks": all_weeks, "filters": norm, "words": words}


def groups_answer(level: str = "nfl", page: int = 1, per_page: int = PER_PAGE, auto_week: bool = False,
                  scope: dict | None = None, **flt) -> dict:
    """The grouped answer; the shared cache holds scope=all answers only (a private scope is built per request)."""
    level = FA.norm_level(level)
    page = max(1, min(int(page or 1), FA.MAX_PAGE))
    per_page = max(1, min(int(per_page or PER_PAGE), FA.MAX_PER_PAGE))
    flt = {k: v for k, v in flt.items() if v not in (None, "")}
    if scope is not None:
        return groups_build(level, page, per_page, bool(auto_week), scope, **flt)
    key = (level, page, per_page, bool(auto_week), tuple(sorted(flt.items())))
    out = _group_cache.get(key)
    if out is None:
        out = groups_build(level, page, per_page, bool(auto_week), **flt)
        _group_cache.put(key, out, ttl=None if out.get("available") else FA.RETRY_S)
    return out


def clear() -> None:
    _group_cache.clear()


def _bad(words: str, code: str = "bad_filter", status: int = 400) -> JSONResponse:
    return JSONResponse({"error": words, "detail": words, "code": code}, status_code=status,
                        headers={"Cache-Control": "no-store"})


@router.get("/api/film/groups")
def film_groups(request: Request, response: Response, level: str = "nfl", season: int | None = None,
                week: int | None = None, position: str | None = None, player: str | None = None, q: str | None = None,
                type: str | None = None, channel: str | None = None, opponent: str | None = None,
                school: str | None = None, class_year: int | None = None, phase: str | None = None,
                coverage: str | None = None, scope: str = "all", league: str | None = None, team: int | None = None,
                auto_week: int = 0, page: int = 1, per_page: int = PER_PAGE):
    sc = (scope or "all").strip().lower()
    flt = {"season": season, "week": week, "position": position, "player": player, "q": q, "type": type,
           "channel": channel, "opponent": opponent, "school": school, "class_year": class_year, "phase": phase,
           "coverage": coverage}
    try:
        if sc not in SCOPES:
            raise FA.BadFilter("scope is all, my_team, watchlist, free_agents or opponent")
        if sc == "all":
            out = groups_answer(level, page, per_page, bool(auto_week), **flt)
            return _json({**out, "scope": "all", "scope_week": None, "scope_words": None}, response)
        if FA.norm_level(level) != "nfl":
            raise FA.BadFilter("league scopes are for NFL film (level=nfl)")
        FA.filters("nfl", **{k: v for k, v in flt.items() if v not in (None, "")})   # a bad filter before any league read
        res = resolve_scope(request, sc, league, team)
    except FA.BadFilter as exc:
        return _bad(str(exc))
    except ScopeProblem as exc:
        return _bad(exc.words, exc.code, exc.status)
    out = groups_answer("nfl", page, per_page, bool(auto_week), scope=res, **flt)
    body = {**out, "scope": sc, "scope_week": res.get("week"), "scope_words": res.get("words")}
    from .main import clean
    return JSONResponse(clean(body), headers={"Cache-Control": "no-store"})
