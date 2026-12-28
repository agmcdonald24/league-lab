"""HF-1: where a game is played (docs/HOME_FIELD.md § "The matchup's venue"), one lookup for both matchup views.

``dim_game.stadium`` is the schedule's recorded name. nflverse records some international games at the home team's
stadium, so the name goes through the same reference the weather uses (``league_lab.stadiums.resolve_venue``:
a per-game correction first, then the stadium that owns the name, today's or an older one). A name nobody knows is
``None``: the caller shows no place, and never guesses one from the teams."""

from __future__ import annotations

from functools import cache
from math import isfinite

from league_lab import stadiums as S

from .db import query

SQL = "select game_id, stadium, home_team, away_team from analytics.dim_game where season = %s and week = %s and season_type = 'REG'"


# HF-3: the game's weather (docs/HOME_FIELD.md § "The game's weather and light"). ``select *``: ``wx_code`` arrives with
# the first nightly after the deploy, and until then the rest of the row still answers.
WX_SQL = "select * from analytics.mart_game_weather where season = %s and week = %s"
SOURCES = ("forecast", "archive", "nflverse_observed")
MEASURABLE_IN = 0.01        # less than this over the game's three hours is a trace: no rain is drawn
OVERCAST, FOG = 3, (45, 48)  # WMO weather codes; above these only precipitation codes


def _number(value: object) -> float | None:
    try:
        n = float(value)
    except (ValueError, TypeError):
        return None
    return n if isfinite(n) else None


def _sky(weather: dict) -> str | None:
    """What the sky does over the game's first three hours; None when the source does not say."""
    snow, precip, code = (_number(weather.get(k)) for k in ("wx_snow", "wx_precip_in", "wx_code"))
    if snow == 1:
        return "Snow"
    if snow is None or precip is None:
        return None
    if precip >= MEASURABLE_IN:
        return "Rain"
    if code is None:
        return None
    return "Fog" if code in FOG else "Clouds" if code >= OVERCAST else "Clear"


def _roof(s: S.Stadium, weather: dict) -> str | None:
    """None: open air. "fixed", "closed", or "undecided" (a retractable roof nobody has announced)."""
    if s.roof_type == "dome":
        return "fixed"
    if s.roof_type == "retractable":
        roof = str(weather.get("roof") or "").lower()
        return None if roof in ("open", "outdoors") else "closed" if roof in ("closed", "dome") else "undecided"
    return None


def _air(s: S.Stadium, weather: dict) -> dict:
    """Coordinates always (the light at kickoff is worked out from them); the roof; and the weather only when it reaches
    the field and was read at this very stadium. A missing number is left out, never 0."""
    air: dict = {"latitude": s.latitude, "longitude": s.longitude}
    here = s.stadium_id == weather.get("stadium_id")
    roof = _roof(s, weather if here else {})
    if roof:
        return {**air, "roof": roof}
    source = weather.get("wx_source")
    if not here or source not in SOURCES or _number(weather.get("wx_dome")) != 0:
        return air
    air["source"] = source
    values = {"sky": _sky(weather), "temp_f": _number(weather.get("wx_temp_f")), "wind": _number(weather.get("wx_wind_mph")),
              "precip_in": _number(weather.get("wx_precip_in"))}
    air.update({k: v for k, v in values.items() if v is not None})
    stamp = weather.get("forecast_at")
    if source == "forecast" and hasattr(stamp, "isoformat") and str(stamp) != "NaT":
        air["forecast_at"] = stamp.isoformat()
    return air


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


def _week(season: int, week: int) -> list[dict]:
    """[{game_id, home_team, away_team, venue}] of one regular-season week, each venue with its ``air``."""
    rows = query(SQL, (int(season), int(week))).to_dict("records")
    try:
        weather = {r["game_id"]: r for r in query(WX_SQL, (int(season), int(week))).to_dict("records")}
    except Exception:  # noqa: BLE001 - no weather: the place and the light at kickoff stay
        weather = {}
    stadiums, _ = _reference()
    for r in rows:
        r["venue"] = v = venue_of(r["game_id"], r["stadium"])
        if v is not None:
            v["air"] = _air(stadiums[v["stadium_id"]], weather.get(r["game_id"], {}))
    return rows


def week(season: int, week: int) -> dict[str, dict | None]:
    """{game_id: {stadium_id, name, place, air} | None} for one regular-season week."""
    return {r["game_id"]: r["venue"] for r in _week(season, week)}


def on_card(card: dict) -> dict:
    """The player card with ``game.venue``: where his NFL team plays that week. A bye, no team, or a failed read: none."""
    g, team, season = card.get("game"), card.get("team"), card.get("season")
    if not g or g.get("state") == "bye" or not team or season is None or g.get("week") is None:
        return card
    try:
        venue = next((r["venue"] for r in _week(season, g["week"]) if team in (r["home_team"], r["away_team"])), None)
    except Exception:  # noqa: BLE001 - a place never costs the card
        venue = None
    return {**card, "game": {**g, "venue": venue}}


def add(games: list[dict], season: int, wk: int) -> list[dict]:
    """The same games, each with its ``venue``. Copies: the lists come from caches. A failed read leaves ``None``."""
    try:
        at = week(season, wk)
    except Exception:  # noqa: BLE001 - a place name never takes a matchup down
        at = {}
    return [{**g, "venue": at.get(g["game_id"])} for g in games]
