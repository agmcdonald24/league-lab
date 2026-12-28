"""HF-1: a game's venue by game id (league_lab_api/venues.py). No database: the reference files and a stand-in query."""

import pandas as pd
import pytest

from league_lab_api import venues as V


@pytest.mark.parametrize(("game", "recorded", "want"), [
    ("2026_16_LA_SEA", "Lumen Field", ("SEA00", "Lumen Field", "Seattle, WA")),
    ("2017_01_SF_SEA", "CenturyLink Field", ("SEA00", "CenturyLink Field", "Seattle, WA")),       # the name it had then
    ("2026_05_PHI_JAX", "Tottenham Hotspur Stadium", ("LON02", "Tottenham Hotspur Stadium", "London, United Kingdom")),
    ("2025_05_MIN_CLE", "Huntington Bank Field", ("LON02", "Tottenham Hotspur Stadium", "London, United Kingdom")),
    ("2026_01_X_LA", "Melbourne Cricket Ground", ("MEL00", "Melbourne Cricket Ground", "Melbourne, Australia")),
])
def test_the_place_is_the_games(game, recorded, want):
    v = V.venue_of(game, recorded)
    assert (v["stadium_id"], v["name"], v["place"]) == want


@pytest.mark.parametrize("recorded", [None, "", float("nan"), "A Field Nobody Lists"])
def test_an_unknown_place_is_not_guessed(recorded):
    assert V.venue_of("2026_01_AAA_BBB", recorded) is None


def test_add_copies_and_survives_a_failed_read(monkeypatch):
    games = [{"game_id": "2026_16_LA_SEA"}, {"game_id": "2026_16_NOT_READ"}]
    monkeypatch.setattr(V, "query", lambda *a, **k: pd.DataFrame([{"game_id": "2026_16_LA_SEA", "stadium": "Lumen Field"}]))
    out = V.add(games, 2026, 16)
    assert [x["venue"] and x["venue"]["stadium_id"] for x in out] == ["SEA00", None]
    assert "venue" not in games[0]

    def broken(*a, **k):
        raise RuntimeError("no database")
    monkeypatch.setattr(V, "query", broken)
    assert [x["venue"] for x in V.add(games, 2026, 16)] == [None, None]


WX = {"wx_dome": 0, "wx_source": "forecast", "roof": None, "wx_snow": 0, "wx_precip_in": 0.0, "wx_wind_mph": 12.0,
      "wx_temp_f": 41.0, "wx_code": 0}


def air(sid, **kw):
    return V._air(V._reference()[0][sid], {**WX, "stadium_id": sid, **kw})


@pytest.mark.parametrize(("wx", "sky"), [
    ({"wx_snow": 1, "wx_precip_in": .04, "wx_code": 73}, "Snow"),
    ({"wx_precip_in": .02, "wx_code": 61}, "Rain"),
    ({"wx_precip_in": .004, "wx_code": 51}, "Clouds"),                  # a trace: nothing to draw falling
    ({"wx_code": 45}, "Fog"),
    ({"wx_code": 3}, "Clouds"),
    ({"wx_code": 2}, "Clear"),
    ({"wx_code": None}, None),                                          # before the nightly that adds the code
    ({"wx_snow": float("nan"), "wx_precip_in": .02}, None),             # unknown is not "no snow"
    ({"wx_source": "nflverse_observed", "wx_snow": None, "wx_precip_in": None, "wx_code": None}, None),
])
def test_the_sky_is_what_the_source_says(wx, sky):
    assert air("PIT00", **wx).get("sky") == sky


@pytest.mark.parametrize(("sid", "roof", "want"), [
    ("DET00", None, "fixed"), ("LAX01", None, "fixed"), ("DAL00", None, "undecided"), ("DAL00", "closed", "closed"),
])
def test_no_weather_under_a_roof(sid, roof, want):
    got = air(sid, roof=roof, wx_snow=1, wx_precip_in=.3)
    assert got["roof"] == want
    assert set(got) == {"latitude", "longitude", "roof"}


def test_an_open_roof_lets_it_in_and_a_missing_number_is_left_out():
    got = air("DAL00", roof="open", wx_precip_in=.03, wx_wind_mph=float("nan"))
    assert got["sky"] == "Rain" and "wind" not in got and "roof" not in got


def test_weather_read_at_another_stadium_is_not_used():
    assert set(air("PIT00", stadium_id="LON02", wx_snow=1)) == {"latitude", "longitude"}


def reads(weather):
    def mock(sql, params):
        if sql == V.WX_SQL:
            if weather is None:
                raise RuntimeError("no weather")
            return pd.DataFrame(weather)
        return pd.DataFrame([{"game_id": "2026_16_LA_SEA", "stadium": "Lumen Field", "home_team": "SEA", "away_team": "LA"}])
    return mock


def test_no_weather_mart_still_shows_the_place(monkeypatch):
    monkeypatch.setattr(V, "query", reads(None))
    venue = V.week(2026, 16)["2026_16_LA_SEA"]
    assert venue["stadium_id"] == "SEA00" and set(venue["air"]) == {"latitude", "longitude"}


def test_a_card_has_the_place_of_his_game_home_or_away(monkeypatch):
    monkeypatch.setattr(V, "query", reads([{**WX, "game_id": "2026_16_LA_SEA", "stadium_id": "SEA00", "wx_precip_in": .1}]))
    card = {"season": 2026, "team": "LA", "game": {"week": 16, "state": "pre"}}
    v = V.on_card(card)["game"]["venue"]
    assert v["stadium_id"] == "SEA00" and v["air"]["sky"] == "Rain"
    assert "venue" not in card["game"]                                                      # a copy
    assert V.on_card({**card, "team": "NYG"})["game"]["venue"] is None
    for untouched in ({**card, "game": None}, {**card, "team": None}, {**card, "game": {"week": 16, "state": "bye"}}):
        assert V.on_card(untouched) == untouched

    def broken(*a, **k):
        raise RuntimeError("no database")
    monkeypatch.setattr(V, "query", broken)
    assert V.on_card(card)["game"]["venue"] is None
