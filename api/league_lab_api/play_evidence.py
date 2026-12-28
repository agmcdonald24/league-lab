"""MX-3: the play log's six questions (docs/PLAY_EVIDENCE.md is the contract; the rules live in ``league_lab.play_evidence``).

* ``GET /api/matchups/evidence/trenches/{game_id}?offense=`` — pass rush, protection, rushers and run direction for
  one direction of a game, over the season's completed games before the game's week.
* ``GET /api/matchups/evidence/coverage?season=&week=&defense=&receiver=&corners=`` — the deep ball against a defense,
  a receiver's disrupted targets, and corners' credited plays, over the season's games before the week.

Public, no league, the same for every manager. Each is its own request (the board and the trench answers stay as they
are), read from the six evidence marts in a handful of batched queries, kept two minutes and dropped at a new
publication. Before the marts' first build on a copy, both answer 200 with every section ``missing`` and a
``notice``. **Research only**: nothing here is read by a projection, a lineup call, a tone or a rank."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Response
from league_lab import memo
from league_lab import play_evidence as P
from league_lab.audit import decision_week
from league_lab.teams import spell, team_code

from .db import missing_relations, query

router = APIRouter()
_cache = memo.region("play_evidence", ttl=120.0, max_entries=64, published=True)
GAME_SQL = "select season, week, home_team, away_team from analytics.dim_game where game_id = %s"
SEASON_SQL = "select season, max(week) as last_week from analytics.dim_game where season_type = 'REG' group by season order by season desc limit 1"


def clear() -> None:
    _cache.clear()


def _ready() -> bool:
    return not missing_relations(P.MARTS)


def trenches(game_id: str, offense: str) -> dict:
    g = query(GAME_SQL, (game_id,))
    if g.empty:
        raise HTTPException(404, "No such game in this view.")
    row = g.iloc[0]
    teams = [spell(row["home_team"]), spell(row["away_team"])]
    team = spell(offense)
    if team not in teams:
        raise HTTPException(400, "That team does not play in this game.")
    defense = teams[1] if team == teams[0] else teams[0]
    season, week = int(row["season"]), int(row["week"])
    if not _ready():
        return P.shape_trenches(season=season, week=week, game_id=game_id, offense=team, defense=defense, notice=P.NOTICE)
    key = ("trenches", game_id, team)
    hit = _cache.get(key)
    if hit is None:
        hit = P.trenches(query, season=season, week=week, game_id=game_id, offense=team, defense=defense)
        _cache.put(key, hit)
    return hit


def _target(season: int | None, week: int | None) -> tuple[int | None, int | None]:
    """The (season, week) asked for; left out, the week being decided (after the last week: the whole season)."""
    if season is not None and week is not None:
        return season, week
    s = query(SEASON_SQL)
    if s.empty:
        return season, week
    newest, last = int(s.iloc[0]["season"]), int(s.iloc[0]["last_week"])
    if season is not None and season != newest:
        return season, 99                                   # a past season without a week: all of it
    return newest, week if week is not None else (decision_week(query, newest) or last + 1)


def coverage(defense: str, season: int | None = None, week: int | None = None, receiver: str | None = None,
             corners: str | None = None) -> dict:
    team = team_code(defense)
    if team is None:
        raise HTTPException(400, "That is not an NFL team.")
    receiver = receiver.strip() if isinstance(receiver, str) and receiver.strip() else None
    if receiver is not None and len(receiver) > 20:
        raise HTTPException(400, "That is not a player id.")
    ids = P.corner_ids(corners)
    season, week = _target(season, week)
    if season is None or week is None or not _ready():
        notice = P.NOTICE if season is not None and week is not None else "No regular-season schedule is loaded yet."
        return P.shape_coverage(season=season, week=week, defense=team, receiver_id=receiver, corner_ids=ids, log=None, notice=notice)
    key = ("coverage", season, week, team, receiver, tuple(ids))
    hit = _cache.get(key)
    if hit is None:
        hit = P.coverage(query, season=season, week=week, defense=team, receiver_id=receiver, corners=ids)
        _cache.put(key, hit)
    return hit


@router.get("/api/matchups/evidence/trenches/{game_id}")
def trenches_route(game_id: str, offense: str, response: Response):
    from .main import _json
    return _json(trenches(game_id, offense), response)


@router.get("/api/matchups/evidence/coverage")
def coverage_route(defense: str, response: Response, season: int | None = None, week: int | None = None,
                   receiver: str | None = None, corners: str | None = None):
    from .main import _json
    return _json(coverage(defense, season, week, receiver, corners), response)
