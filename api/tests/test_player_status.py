"""Who has a team, which team is meant, one rank on a card (no database: the reads are replaced)."""

from types import SimpleNamespace

import pandas as pd
import pytest

from league_lab_api import availability as AV
from league_lab_api import player, rankings_api, refleague
from league_lab_api import research as R


@pytest.fixture
def directory(monkeypatch):
    def put(entry):
        monkeypatch.setattr(AV, "snapshot", lambda: SimpleNamespace(_players={"1": entry} if entry else {}))
        monkeypatch.setattr(AV, "query", lambda *a, **k: pd.DataFrame({"sleeper_id": ["1"]}))
    return put


@pytest.mark.parametrize("entry, status, team", [
    ({"team": None}, "CUT", None),           # let go by both
    ({"team": None}, "ACT", None),           # let go since the last roster file
    ({"team": "LAR"}, "CUT", "LA"),          # signed since, in our spelling
    ({"team": "PIT"}, "ACT", "PIT"),
    (None, "CUT", None),                     # the directory does not know him: the roster file decides
    (None, "RES", "PIT"),
    (None, None, "PIT"),                     # nobody says anything: what is stored
])
def test_the_team_he_is_on_now(directory, entry, status, team):
    directory(entry)
    assert AV.current_team("00-0000001", "PIT", status) == team


def test_two_teams_of_one_place_are_told_apart(monkeypatch):
    t = pd.DataFrame([("NYG", "New York Giants", "Giants"), ("NYJ", "New York Jets", "Jets"), ("CAR", "Carolina Panthers", "Panthers")],
                     columns=["team_abbr", "team_name", "team_nick"])
    monkeypatch.setattr(R, "_PLACES", {})
    monkeypatch.setattr(R, "query", lambda *a, **k: t)
    assert [R._place(x) for x in ("NYG", "NYJ", "CAR")] == ["New York (Giants)", "New York (Jets)", "Carolina"]


def test_a_reference_card_has_one_position_rank_and_names_both_windows(monkeypatch):
    vb = {"value": 40.0, "ros_points": 60.0, "replacement": 20.0, "replacement_name": "Free Back", "position": "RB",
          "value_rank_pos": 3, "pos_rank": 2, "from_week": 16, "last_week": 18, "assumes": "Value in Half PPR",
          "pricing": {"reference": "x"}}
    monkeypatch.setattr(refleague, "value_block", lambda *a: vb)
    ros = "Rest of season (weeks 16–17): **41 points** over 2 games, **RB2** in this league"
    out = refleague.card({"gsis_id": "g", "sections": {"value": {"title": "", "blocks": []}, "projection": {
        "title": "", "blocks": [{"kind": "markdown", "text": ros}]}}}, "ref:half")
    said = str(out["sections"])
    assert "RB2" in said and "RB3" not in said and "by value" not in said
    assert "weeks 16–17" in said and "weeks 16–18 (to the end of the regular season)" in said


def test_a_player_ruled_out_this_week_is_flagged_on_the_season_list():
    from league_lab import availability_gate as AG
    s = AG.classify(AG.entry("OUT", "Sleeper", note="ankle"))
    f = rankings_api._flag(s, "RB")
    assert f["status"] == "Out" and "ankle" in f["why"]
    assert rankings_api._flag(None) is None


def test_the_search_sql_gives_a_released_player_no_team():
    assert "roster_status" in player.SEARCH_SQL


def test_the_stored_season_rows_drop_a_game_that_ended_since_the_nightly():
    """Thursday's two teams are done with week 16; the card, the rankings and /ros all read these rows (lib.ros.board)."""
    from league_lab import clock
    ROS = rankings_api.ROS
    now = pd.Timestamp(clock.now())
    row = {"position": "RB", "is_ranked": True, "from_week": 16, "last_week": 17, "playoff_week_start": 15, "ros_games": 2,
           "ros_points": 30.0, "ros_points_per_game": 15.0, "ros_p10": 20.0, "ros_p90": 40.0, "playoff_games": 2,
           "playoff_points": 30.0, "ros_rank_pos": 1, "ros_rank_all": 1, "weeks_with_lines": 1, "season": 2026,
           "weeks_json": [[16, 20.0], [17, 10.0]], "weeks_sd": [[16, 3.0], [17, 4.0]], "weeks_out": []}
    rows = pd.DataFrame([row | {"player_key": "done", "gsis_id": "done", "team": "KC"},
                         row | {"player_key": "next", "gsis_id": "next", "team": "GB", "ros_points": 25.0, "ros_rank_pos": 2, "ros_rank_all": 2,
                                "weeks_json": [[16, 13.0], [17, 12.0]]}])
    games = pd.DataFrame([(16, "KC", "DEN", now - pd.Timedelta(days=1), None), (16, "GB", "CHI", now + pd.Timedelta(days=1), None),
                          (17, "KC", "GB", now + pd.Timedelta(days=8), None)], columns=["week", "home_team", "away_team", "kickoff_at", "is_final"])
    out = ROS.board(lambda sql, params: rows if "mart_player_ros_projection" in sql else games, "L").set_index("gsis_id")
    assert (out.loc["done", "ros_points"], out.loc["done", "ros_games"], out.loc["done", "ros_points_per_game"]) == (10.0, 1, 10.0)
    assert (out.loc["next", "ros_points"], out.loc["next", "ros_games"]) == (25.0, 2)
    assert (out.loc["next", "ros_rank_pos"], out.loc["done", "ros_rank_pos"]) == (1, 2)      # the ranks follow the points
    assert ROS.card_line(out.loc["done"]).startswith("Rest of season (week 17): **10 points** over 1 game ")
