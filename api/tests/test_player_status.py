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
