"""The backfield split on a running back's card (bs1.0; docs/METRICS.md § "The backfield split").

``GET /api/player/{gsis}/backfield?season=&mode=&week=&back=`` — his share of his team's rushes, running-back rushes,
targets, pass attempts, red-zone rushes and snaps over two stated sets of games, every back on the team over the same
games, and his game-by-game line with what is known about the games he missed (``league_lab.backfield`` has every rule).

* ``mode``: ``team_weeks`` (default: the last three completed team games against the three before), ``appearances``
  (his last three for this team against the three before), ``return`` (the games a back missed against the games since
  his return; ``back`` + ``week`` pick one of ``returns``, default the team's latest), ``split``
  (``week``: the season before it against from it on).
* NFL-wide: no league, no roster, no scoring in it. Read only; four reads of published marts, cached 10 minutes.
* A player who is not a running back, or one with no team or no completed game this season: ``available`` false and why.
"""

from __future__ import annotations

from fastapi import APIRouter
from league_lab import backfield as BF

from .db import query
from .ratings import PLAYER_SQL, Bad, _answer, _season, check_id

router = APIRouter()

NOT_A_BACK = "The backfield split covers running backs."


def player_backfield(gsis: str, season: int | None = None, mode: str = "team_weeks", week: int | None = None,
                     back: str | None = None) -> dict:
    gsis = check_id(gsis)
    season = _season(season)
    if mode not in BF.MODES:
        raise Bad(f"mode is one of {', '.join(BF.MODES)}")
    if week is not None and not 1 <= week <= 18:
        raise Bad("week is 1–18")
    if back is not None:
        check_id(back)
    who = query(PLAYER_SQL, (gsis,))
    if who.empty:
        raise LookupError(f"No player with id {gsis}.")
    pos = str(who.iloc[0]["position"] or "")
    base = {"gsis_id": gsis, "player_name": who.iloc[0]["player_name"], "position": pos, "season": season}
    if pos not in BF.BACKFIELD:
        return {**base, "available": False, "why": NOT_A_BACK}
    team = query(BF.TEAM_SQL, (gsis, season, gsis, season))
    if team.empty:
        return {**base, "available": False, "why": f"No team or game on record for him in {season}."}
    t, backs = str(team.iloc[0]["team"]), list(BF.BACKFIELD)
    games = query(BF.GAMES_SQL, (t, t, season, t))
    if games.empty or not games["has_stats"].any():
        return {**base, "available": False, "why": f"His team has no completed game with numbers in {season} yet."}
    try:
        out = BF.backfield(gsis, t, games, query(BF.ROWS_SQL, (season, backs, t, gsis)),
                           query(BF.SUMS_SQL, (backs, season, t)), query(BF.ROSTER_SQL, (season, gsis, t, backs)),
                           mode=mode, week=week, back=back)
    except BF.BadSplit as exc:
        raise Bad(str(exc)) from exc
    return {**base, "available": True, **out}


@router.get("/api/player/{gsis}/backfield")
def backfield_route(gsis: str, season: int | None = None, mode: str = "team_weeks", week: int | None = None,
                    back: str | None = None):
    return _answer(player_backfield, gsis, season, mode, week, back)
