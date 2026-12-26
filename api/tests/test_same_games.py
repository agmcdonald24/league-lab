"""A per-game number, its expected value and the difference are over one set of games (AGENTS.md rule 4), on every path
that prints them; and the small answers around them (an empty season, a limit, a defense's card). No database."""
import io
import types
import urllib.error

import pandas as pd
import pytest
from league_lab import research as R
from league_lab.sleeper_client import Sleeper, SleeperUnavailable

from league_lab_api import player as PL
from league_lab_api import research, unitcard
from league_lab_api import stats as ST

# eleven games' worth of shape in three: two with an expected value, the newest without one yet, and a game he only
# played on special teams (points, but no game played)
LEAGUE_ROWS = pd.DataFrame([
    {"gsis_id": "a", "game_id": "g1", "week": 1, "position": "WR", "played": True, "points": 10.0, "points_expected": 12.0, "expected_known": True},
    {"gsis_id": "a", "game_id": "g2", "week": 2, "position": "WR", "played": True, "points": 6.0, "points_expected": 9.0, "expected_known": True},
    {"gsis_id": "a", "game_id": "g3", "week": 3, "position": "WR", "played": True, "points": 32.0, "points_expected": None, "expected_known": False},
    {"gsis_id": "a", "game_id": "g4", "week": 4, "position": "WR", "played": False, "points": 6.0, "points_expected": None, "expected_known": False},
])


def test_points_per_game_divides_the_points_of_the_games_it_counts():
    s = R.season_table(LEAGUE_ROWS).iloc[0]
    assert s["points"] == 54.0 and s["games_played"] == 3
    assert s["ppg"] == 16.0                                      # 48 / 3, not 54 / 3 = 18
    p = ST.points(LEAGUE_ROWS, LEAGUE_ROWS[["gsis_id", "game_id", "played", "position"]]).iloc[0]
    assert p["points"] == 54.0 and p["points_per_game"] == 16.0


def test_expected_plus_difference_is_the_actual_beside_them():
    s = R.season_table(LEAGUE_ROWS).rename(columns={"expected_per_game": "xppg", "diff_per_game": "gap"})
    assert s.iloc[0]["games_with_expected"] == 2 and s.iloc[0]["xppg"] == 10.5 and s.iloc[0]["gap"] == -2.5
    assert research.same_games_actual(s).iloc[0] == 8.0          # (10 + 6) / 2: the season's 16.0 is over other games
    r = {"position": "WR", "ppg": 16.0, "actual_per_game": 8.0, "xppg": 10.5, "gap": -2.5}
    assert research.trend_why(r) == "Getting the targets of a 10.5-point player, scoring 8.0."
    assert research.same_games_actual(pd.DataFrame({"xppg": [None], "gap": [None]})).isna().all()


def _receiver_games() -> pd.DataFrame:
    base = {"gsis_id": "a", "offense_snap_pct": 0.8, "snaps_known": True, "targets": 10, "team_targets": 40, "receptions": 5,
            "receiving_yards": 60, "receiving_air_yards": 100, "team_air_yards": 200, "receiving_yards_after_catch": 10,
            "receiving_tds": 0, "points": 11.0, "points_current_scoring": 11.0, "charted_targets": 0, "first_read_targets": 0,
            "designed_targets": 0, "checkdown_targets": 0, "team_first_read_targets": 0, "routes_proxy": 30,
            "team_dropbacks_with_participation": 40, "played": True}
    dnp = {**base, "played": False, "offense_snap_pct": 0.0, "targets": 0, "receptions": 0, "receiving_yards": 0,
           "receiving_air_yards": 0, "receiving_yards_after_catch": 0, "points": 6.0, "points_current_scoring": 6.0, "routes_proxy": 0}
    return pd.DataFrame([base, dnp])


def test_a_game_he_was_active_for_but_did_not_play_is_not_in_his_shares():
    s = research.summarize(_receiver_games()).iloc[0]
    assert s["games"] == 1 and s["team_targets"] == 40
    assert s["target_share"] == 0.25 and s["air_yards_share"] == 0.5 and s["route_participation"] == 0.75
    assert s["points"] == 17.0 and s["points_per_game"] == 11.0 and s["points_per_game_ref"] == 11.0


@pytest.mark.parametrize(("points", "share"), [(25.0, 0.24), (4.0, None), (-1.0, None)])
def test_the_rushing_share_is_a_part_of_his_points_or_unknown(points, share):
    g = pd.DataFrame([{"gsis_id": "q", "game_id": "g1", "played": True, "position": "QB", "rushing_yards": 60, "rushing_tds": 0,
                       "rushing_2pt_conversions": 0, "rush_tds_40p": 0, "rush_tds_50p": 0}])
    lg = pd.DataFrame([{"gsis_id": "q", "game_id": "g1", "points": points, "points_expected": None, "expected_known": False}])
    out = ST.points(lg, g, {"rush_yd": 0.1}).iloc[0]
    assert out["rushing_points"] == 6.0
    assert (None if pd.isna(out["rushing_points_share"]) else out["rushing_points_share"]) == share


def test_the_card_says_when_the_expected_value_misses_a_game():
    assert PL.same_games_words({"games_with_expected": 2, "league_games": 3}) == \
        ". Both over his 2 games with an expected value, not all 3"
    assert PL.same_games_words({"games_with_expected": 3, "league_games": 3}) == ""
    assert PL.same_games_words({"games_with_expected": None, "league_games": 3}) == ""


def test_an_empty_season_is_an_empty_list_and_a_limit_is_a_number_from_1():
    assert research._sort(pd.DataFrame(), "points", "desc", "points").empty
    with pytest.raises(research.BadRequest):
        research._sort(pd.DataFrame({"points": [1.0]}), "bogus", "desc", "points")
    for bad in (0, -5):
        with pytest.raises(research.BadRequest):
            research._limit(bad)
    assert research._limit(None) == 50 and research._limit(10**6) == research.MAX_LIMIT


def test_the_catalogue_names_a_reference_scoring():
    cat = [{"id": "points", "definition": "Fantasy points in this league's scoring.", "per_game": True}]
    ref = types.SimpleNamespace(league_id="ref:half", league_name="Half PPR")
    assert research._scored_in(cat, ref)[0] == {"id": "points", "definition": "Fantasy points in Half PPR scoring.", "per_game": True}
    assert research._scored_in(cat, types.SimpleNamespace(league_id="1", league_name="L")) is cat


@pytest.mark.parametrize(("path", "kind", "code", "none"), [
    ("/league/999", "league", 404, True), ("/user/nobody", "user", 404, True),
    ("/league/999/rosters", "rosters", 404, False), ("/league/999", "league", 503, False)])
def test_a_league_sleeper_does_not_have_is_an_answer_not_an_outage(monkeypatch, path, kind, code, none):
    def refuse(req, timeout):
        raise urllib.error.HTTPError(req.full_url, code, "no", {}, io.BytesIO(b"null"))
    monkeypatch.setattr("urllib.request.urlopen", refuse)
    c = Sleeper(cache_path="/nonexistent")
    c.fixtures = None
    if none:
        assert c._read(path, "x.json", kind) is None
    else:
        with pytest.raises(SleeperUnavailable):
            c._read(path, "x.json", kind)


SCHED = pd.DataFrame([{"week": 15, "opponent": "LA", "is_home": True, "kickoff_at": pd.Timestamp("2026-12-20T18:00:00Z")}])


@pytest.mark.parametrize(("locked", "final", "state"), [(True, True, "final"), (True, False, "live"), (False, None, "pre")])
def test_a_defenses_card_says_the_state_of_its_game(monkeypatch, locked, final, state):
    monkeypatch.setattr(unitcard, "query", lambda *_a: pd.DataFrame({"is_final": [final]}))
    g = unitcard.game_state(SCHED, "BUF", 2026, 15, locked=locked)
    assert g["state"] == state and g["home"] is True and g["opponent_name"] == "Los Angeles"
    assert unitcard.game_state(SCHED, "BUF", 2026, 16, locked=False)["state"] == "bye"


def test_a_defenses_card_has_its_points_per_game():
    f = unitcard.season_forecast([{"points": 8.0}, {"points": 5.0}, {"points": None}], {"proj_points": 6.4}, locked=False)
    assert f["season_ppg"] == 6.5 and f["season_games"] == 2 and f["proj"] == 6.4
    assert unitcard.season_forecast([], None, locked=False)["season_ppg"] is None
