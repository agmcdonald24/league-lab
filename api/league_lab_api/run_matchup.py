"""Run matchup (rm1.0, Build B): the RB carries an offense ran and its opponent's defense faced, served three ways from
one computation (``week_frame``):

* the RB rows of ``GET /api/matchups/board`` carry ``context.run_matchup`` (the team-level object, identical for every
  back of that offense in that game) and, apart, ``player_role`` (his share of the carries); the board sorts RBs by
  runner-friendly conditions, defensive resistance or workload and filters to the selected roster (matchup_board.py);
* ``GET /api/matchups/run?league=&gsis_id=&window=`` — one back's matchup for the player card (one expandable row);
* ``GET /api/matchups/run-watch?league=&team=`` — My Week's one "Matchup to watch" (or none).

The marts (dbt/models/marts/nfl/run_matchup.yml) hold summed numerators and denominators per team unit, game and
window; the provisional call (shrinkage, percentiles among comparable units, thirds) is ``league_lab.run_matchup``.
Research only: ``in_projection`` is always false; the projection, its range, the matchup tone, the optimizer and the
rankings read none of this. A missing mart, week or feed never raises and never empties the board: the board's rows
stand without ``run_matchup``; the other two routes answer with a notice.

Cache: one memo region ``run_matchup`` (published data: a new publication drops it), keyed (season, week); ~64 team
units x 2 windows + the week's backs, ~200 KB. No provider is called per request: everything is read from the marts.
"""

from __future__ import annotations

import copy

import pandas as pd
from fastapi import Response
from league_lab import clock, memo
from league_lab import run_matchup as RM

from . import research as R
from .db import missing_relations, query

RELATIONS = ("mart_rb_run_unit_window", "mart_rb_run_matchup", "mart_rb_run_player_window")
UNITS_SQL = """select * from analytics.mart_rb_run_unit_window where season = %s and target_week = %s"""
GAMES_SQL = """select * from analytics.mart_rb_run_matchup where season = %s and target_week = %s"""
USAGE_SQL = """select * from analytics.mart_rb_run_player_window where season = %s and target_week = %s"""
PROJ_SQL = """select distinct on (p.gsis_id) p.gsis_id, p.team, p.proj_carries, p.proj_targets
              from analytics.mart_player_week_projections p
              where p.season = %s and p.week = %s and p.position = 'RB' and p.gsis_id is not null
              order by p.gsis_id, p.is_reference_league desc, p.league_id"""
KICKOFF_SQL = """select game_id, home_team, away_team, kickoff_at from analytics.dim_game
                 where season = %s and week = %s and season_type = 'REG'"""
_cache = memo.region("run_matchup", ttl=600.0, max_entries=6, published=True)
CALL_ORDER = {"room_to_run": 0, "mixed": 1, "tough_on_the_ground": 2}


def clear() -> None:
    _cache.clear()


def _records(df: pd.DataFrame) -> list[dict]:
    return [] if df is None or df.empty else df.astype(object).where(df.notna(), None).to_dict("records")


def week_frame(season: int, week: int) -> dict | None:
    """{"matchups": {window: {offense: run_matchup}}, "usage": {window: {(gsis_id, team): row}}, "proj": {gsis_id: row}}
    for a target week, or None (a mart not built, no row for the week). Cached per (season, week)."""
    key = (int(season), int(week))
    hit = _cache.get(key)
    if hit is not None:
        return hit
    if missing_relations(RELATIONS):
        return None
    units = query(UNITS_SQL, key)
    games = query(GAMES_SQL, key)
    if games.empty:
        return None
    usage = query(USAGE_SQL, key)
    try:
        proj = query(PROJ_SQL, key) if not missing_relations(("mart_player_week_projections",)) else pd.DataFrame()
    except Exception:  # noqa: BLE001 - the role's projected carries are optional (shown as unknown)
        proj = pd.DataFrame()
    names = {}
    try:
        for t in set(games["offense"]) | set(games["defense"]):
            names[t] = R._place(t)
    except Exception:  # noqa: BLE001 - names are words only: abbreviations stand
        names = {}
    out: dict = {"matchups": {}, "usage": {}, "proj": {}, "names": names}
    urec = _records(units)
    for w in RM.WINDOWS:
        ranks = RM.rank_units([u for u in urec if u.get("window_key") == w])
        out["matchups"][w] = {str(r["offense"]): RM.build(r, ranks, team_names=names)
                              for r in _records(games) if r.get("window_key") == w}
        out["usage"][w] = {(str(r["gsis_id"]), str(r["team"])): r for r in _records(usage) if r.get("window_key") == w}
    out["proj"] = {str(r["gsis_id"]): r for r in _records(proj)}
    _cache.put(key, out)
    return out


def window_param(window: str | None) -> str:
    w = (window or "").strip().lower() or RM.DEFAULT_WINDOW
    if w not in RM.WINDOWS:
        raise R.BadRequest("window is last6 or season.")
    return w


def for_team(season: int | None, week: int | None, team: str | None, window: str = RM.DEFAULT_WINDOW) -> dict | None:
    """The offense's run_matchup this week (a fresh copy: the cached object is never handed out), or None."""
    if season is None or week is None or not team:
        return None
    try:
        wk = week_frame(int(season), int(week))
    except Exception:  # noqa: BLE001 - research context: never load-bearing
        return None
    if wk is None:
        return None
    m = wk["matchups"].get(window, {}).get(str(team))
    return copy.deepcopy(m) if m is not None else None


def role_for(season: int | None, week: int | None, gsis_id: str, team: str | None,
             window: str = RM.DEFAULT_WINDOW) -> dict:
    """His Player role (league_lab.run_matchup.player_role) on this week's team; thin when nothing is known."""
    wk = None
    if season is not None and week is not None:
        try:
            wk = week_frame(int(season), int(week))
        except Exception:  # noqa: BLE001
            wk = None
    if wk is None:
        return RM.player_role(None, None)
    u = wk["usage"].get(window, {}).get((str(gsis_id), str(team)))
    p = wk["proj"].get(str(gsis_id)) or {}
    return RM.player_role(u, p.get("proj_carries"), p.get("proj_targets"))


def sort_keys(m: dict | None) -> tuple[float, float]:
    """(runner-friendly key, defensive-resistance key), both ascending = first: the call (Room to run first), then the
    two units' percentiles summed (higher = friendlier); the defense's percentiles alone (lower = tougher). No call or
    no rank sorts last."""
    if not m or not m.get("call"):
        return (9.0, 9.0)
    o, d = m["offense_unit"]["metrics"], m["defense_unit"]["metrics"]
    pcts = [o["ybc"]["pct"], o["stuff"]["pct"], d["ybc"]["pct"], d["stuff"]["pct"]]
    friendly = CALL_ORDER.get(m["call"], 3) - sum(p for p in pcts if p is not None) / 10.0
    resist = sum(p for p in (d["ybc"]["pct"], d["stuff"]["pct"]) if p is not None)
    return (friendly, resist)


def _fpa(season: int, week: int, gsis_id: str) -> dict | None:
    """The defense vs position read the board already gives him (Fantasy points allowed to RBs; reference scoring)."""
    try:
        from . import matchup_board as MB
        return (MB.matchup_context(season, week, [gsis_id]).get(gsis_id) or {}).get("defense")
    except Exception:  # noqa: BLE001
        return None


def receiving_note(m: dict | None, fpa: dict | None) -> str | None:
    """"Receiving points allowed" as its own explanation when the two reads disagree: the defense gives up fantasy points
    to backs (the tone, reference scoring) while the Run matchup says the ground is tough, or the reverse."""
    if not m or not fpa or not m.get("call"):
        return None
    tone, call = fpa.get("tone"), m["call"]
    rec = m["defense_unit"].get("receiving_allowed") or {}
    rpg, lpg = rec.get("receptions_per_game"), rec.get("league_receptions_per_game")
    ypg = rec.get("yards_per_game")
    if rpg is None or lpg is None:
        return None
    d = m["defense"]
    catches = f"{rpg:.1f} catches and {ypg:.1f} receiving yards per game to backs (league: {lpg:.1f} catches)"
    if tone == "favorable" and call == "tough_on_the_ground":
        return (f"Why the two reads differ: {d} gives up fantasy points to running backs, yet stops their carries. "
                f"Receiving allowed: {catches}.")
    if tone == "difficult" and call == "room_to_run":
        return (f"Why the two reads differ: {d} gives up few fantasy points to running backs, yet their carries find "
                f"room. Receiving allowed: {catches}.")
    return None


def player_matchup(league: str, gsis_id: str, window: str | None = None, source: str | None = None) -> dict:
    """GET /api/matchups/run: his Run matchup this week, his Player role, the Fantasy points allowed read beside them."""
    w = window_param(window)
    gid = (gsis_id or "").strip()
    if not gid or len(gid) > 20:
        raise R.BadRequest("gsis_id is a player id.")
    ctx = R.context(league, source)
    season, week = ctx.season, ctx.week
    base = {"label": RM.LABEL, "fpa_label": RM.FPA_LABEL, "role_label": RM.ROLE_LABEL, "version": RM.VERSION,
            "season": season, "week": week, "window": w, "windows": RM.WINDOWS, "gsis_id": gid,
            "run_matchup": None, "player_role": None, "fpa": None, "receiving_note": None, "in_projection": False}
    if week is None:
        return {**base, "notice": "The regular season is over."}
    wk = None
    try:
        wk = week_frame(season, week)
    except Exception:  # noqa: BLE001
        wk = None
    if wk is None:
        return {**base, "notice": "Run matchups arrive with the next data refresh."}
    p = wk["proj"].get(gid)
    team = (p or {}).get("team")
    if not team:
        team = next((t for (g, t) in wk["usage"].get(w, {}) if g == gid), None)
    if not team:
        return {**base, "notice": "No run matchup for him this week (not a running back with a game, or no data)."}
    m = for_team(season, week, team, w)
    if m is None:
        return {**base, "team": team, "notice": "His team has no game this week."}
    fpa = _fpa(season, week, gid)
    return {**base, "team": team, "run_matchup": m, "player_role": role_for(season, week, gid, team, w), "fpa": fpa,
            "receiving_note": receiving_note(m, fpa)}


def _starters(ctx: R.Ctx, team: int) -> set[str]:
    """The selected roster's starters this week (Sleeper's set lineup; a house league: the lineup the nightly recommends)."""
    try:
        if not ctx.house:
            r = next((x for x in ctx.rosters if int(x.get("roster_id") or -1) == int(team)), None)
            sids = [str(s) for s in (r or {}).get("starters") or [] if s and s != "0"]
            if not sids:
                return set()
            m = query("select sleeper_id, gsis_id from analytics.player_id_map where sleeper_id = any(%s)", (sids,))
            return set(m["gsis_id"].dropna().astype(str)) if not m.empty else set()
        s = query("""select gsis_id from analytics.mart_lineup_recommendation where league_id = %s and season = %s and week = %s
                     and roster_id = %s and gsis_id is not null""", (ctx.league_id, ctx.season, int(ctx.week), int(team)))
        return set(s["gsis_id"].astype(str)) if not s.empty else set()
    except Exception:  # noqa: BLE001 - without the lineup every back is a bench back: the volume rule still picks
        return set()


def watch(league: str, team: int | None, source: str | None = None) -> dict:
    """GET /api/matchups/run-watch: at most one "Matchup to watch" for the selected roster (league_lab.run_matchup.
    watch_pick) — a qualified Run matchup, the back playable (no Out / Doubtful / IR) and his game not started, >= 8
    projected carries, a starter first. ``card`` None otherwise (stale, unqualified, nobody). Research only: no swap."""
    base = {"label": "Matchup to watch", "version": RM.VERSION, "research_only": True, "in_projection": False, "card": None}
    if team is None:
        return {**base, "notice": "Pick a team to see its backs."}
    ctx = R.context(league, source)
    season, week = ctx.season, ctx.week
    if week is None:
        return base
    try:
        wk = week_frame(season, week)
    except Exception:  # noqa: BLE001
        wk = None
    if wk is None:
        return base
    ro = R.rostered(ctx)
    mine = set(ro.loc[ro["rostered_by_roster_id"] == int(team), "gsis_id"].astype(str)) if not ro.empty else set()
    backs = [g for g in mine if g in wk["proj"]]
    if not backs:
        return base
    from . import matchup_board as MB
    frame = pd.DataFrame([{"gsis_id": g, "team": wk["proj"][g].get("team")} for g in backs])
    playable, _gone = MB.gate_week(frame, season, week)
    now = pd.Timestamp(clock.now())
    now = now.tz_localize("UTC") if now.tzinfo is None else now.tz_convert("UTC")
    kick = {}
    for r in _records(query(KICKOFF_SQL, (int(season), int(week)))):
        kick[r["home_team"]] = kick[r["away_team"]] = (r["kickoff_at"], r["game_id"])
    starters = _starters(ctx, int(team))
    cands = []
    for g in [str(x) for x in playable["gsis_id"]]:
        t = wk["proj"][g].get("team")
        k = kick.get(t)
        if k is None or MB.game_state(k[0], False, now) is not None:       # a bye, or his game has kicked off: locked
            continue
        m = wk["matchups"][RM.DEFAULT_WINDOW].get(str(t))
        cands.append({"gsis_id": g, "team": t, "run_matchup": m, "starter": g in starters,
                      "projected_carries": wk["proj"][g].get("proj_carries")})
    pick = RM.watch_pick(cands)
    if pick is None:
        return base
    g = pick["gsis_id"]
    name = None
    try:
        d = query("select player_name from analytics.dim_player where gsis_id = %s", (g,))
        name = None if d.empty else str(d.iloc[0]["player_name"])
    except Exception:  # noqa: BLE001
        name = None
    m = copy.deepcopy(pick["run_matchup"])
    return {**base, "card": {"gsis_id": g, "player_name": name, "team": pick["team"], "starter": pick["starter"],
                             "projected_carries": RM.num(pick["projected_carries"]), "call": m["call"],
                             "call_words": m["call_words"], "words": m["words"], "window_words": m["window_words"],
                             "cutoff": m["cutoff"], "game_id": m["game_id"], "opponent": m["defense"],
                             "run_matchup": m, "player_role": role_for(season, week, g, pick["team"])}}


# routes: registered on matchup_board.router (GET /api/matchups/run, /api/matchups/run-watch)
def run_route(league: str, gsis_id: str, response: Response, window: str | None = None, source: str | None = None):
    from .main import _research
    return _research(player_matchup(league, gsis_id, window, source), league, response)


def watch_route(league: str, response: Response, team: int | None = None, source: str | None = None):
    from .main import _research
    return _research(watch(league, team, source), league, response)
