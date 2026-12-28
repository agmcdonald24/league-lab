"""HF-1: where a game is played (docs/HOME_FIELD.md § "The matchup's venue"), one lookup for both matchup views.

``dim_game.stadium`` is the schedule's recorded name. nflverse records some international games at the home team's
stadium, so the name goes through the same reference the weather uses (``league_lab.stadiums.resolve_venue``:
a per-game correction first, then the stadium that owns the name, today's or an older one). A name nobody knows is
``None``: the caller shows no place, and never guesses one from the teams."""

from __future__ import annotations

from functools import cache

from league_lab import stadiums as S

from .db import query

SQL = "select game_id, stadium from analytics.dim_game where season = %s and week = %s and season_type = 'REG'"


@cache
def _reference() -> tuple[dict, dict]:
    return S.load_stadiums(), S.load_game_venues()


def place(city: str, country: str) -> str:
    """"Seattle, WA" at home, "Munich, Germany" abroad (the reference writes US cities as "Seattle WA")."""
    head, _, state = city.rpartition(" ")
    return f"{head}, {state}" if country == "USA" and head else f"{city}, {country}"


def venue_of(game_id: str, recorded: str | None) -> dict | None:
    stadiums, corrections = _reference()
    recorded = recorded if isinstance(recorded, str) and recorded.strip() else None
    sid, how = S.resolve_venue(game_id, None, recorded, stadiums, corrections)
    s = stadiums.get(sid) if sid else None
    if s is None:
        return None
    # the name the building had that day, unless the schedule named another building
    return {"stadium_id": sid, "name": s.name if how == "game_override" else recorded, "place": place(s.city, s.country)}


def week(season: int, week: int) -> dict[str, dict | None]:
    """{game_id: {stadium_id, name, place} | None} for one regular-season week."""
    g = query(SQL, (int(season), int(week)))
    return {r["game_id"]: venue_of(r["game_id"], r["stadium"]) for r in g.to_dict("records")}


def add(games: list[dict], season: int, wk: int) -> list[dict]:
    """The same games, each with its ``venue``. Copies: the lists come from caches. A failed read leaves ``None``."""
    try:
        at = week(season, wk)
    except Exception:  # noqa: BLE001 - a place name never takes a matchup down
        at = {}
    return [{**g, "venue": at.get(g["game_id"])} for g in games]
