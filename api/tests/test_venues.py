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
