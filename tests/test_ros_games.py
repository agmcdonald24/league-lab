"""The games a rest-of-season number counts (league_lab.ros_games; docs/METRICS.md § "Rest of season", ros1.1): a game
that is over leaves the points, the games, the per-game number, the range and the ranks together, team by team; a game
in progress stays; a week he is ruled out of is a 0 and not a game; no game left is no number."""

import sys
from pathlib import Path
from types import SimpleNamespace

import pandas as pd

from league_lab import anyleague as A
from league_lab import ros_games as RG

APP = Path(__file__).resolve().parents[1] / "app"
if str(APP) not in sys.path:
    sys.path.insert(0, str(APP))
from lib import ros as ROS  # noqa: E402

THU, SUN = "2026-12-25T01:15:00Z", "2026-12-27T18:00:00Z"
GAMES = pd.DataFrame([(16, "SEA", "LA", THU, True), (16, "GB", "CHI", SUN, False), (17, "SEA", "GB", "2027-01-03T18:00:00Z", False),
                      (17, "LA", "CHI", "2027-01-03T18:00:00Z", False)],
                     columns=["week", "home_team", "away_team", "kickoff_at", "is_final"])
FRIDAY = pd.Timestamp("2026-12-25T15:00:00Z")


def _over(now=FRIDAY, games=GAMES):
    return RG.over(lambda sql, p: games, 2026, now)


def test_a_game_is_over_when_final_or_four_hours_old_and_never_before_kickoff():
    k = pd.Timestamp(THU)
    assert RG.game_over(k, True, k + pd.Timedelta(hours=3)) and not RG.game_over(k, False, k + pd.Timedelta(hours=3))
    assert RG.game_over(k, None, k + pd.Timedelta(hours=4)) and not RG.game_over(k, True, k - pd.Timedelta(minutes=1))
    assert not RG.game_over(None, True, k)


def test_over_is_per_team_and_a_finished_week_is_marked():
    assert _over() == {(16, "SEA"), (16, "LA")}
    assert _over(pd.Timestamp("2026-12-25T02:00:00Z"), GAMES.assign(is_final=False)) == frozenset()      # in progress
    assert (16, RG.ALL) in _over(pd.Timestamp("2026-12-28T12:00:00Z")) and (17, RG.ALL) not in _over()


def _stored(key, team, weeks, *, out=(), pos="RB", last=17):
    pts = sum(p for _, p in weeks)
    n = len([w for w, _ in weeks if w not in out])
    return {"player_key": key, "gsis_id": key, "player_name": key, "position": pos, "team": team, "is_ranked": True,
            "roster_status": "ACT", "from_week": 16, "last_week": last, "playoff_week_start": 16, "ros_games": n,
            "ros_points": pts, "ros_points_per_game": pts / n if n else None, "ros_p10": pts - 9.0, "ros_p90": pts + 9.0,
            "playoff_games": n, "playoff_points": pts, "ros_rank_pos": None, "ros_rank_all": None, "bye_weeks": [],
            "weeks_with_lines": 1, "weeks_json": [list(w) for w in weeks], "weeks_sd": [[w, 5.0] for w, _ in weeks],
            "weeks_out": list(out)}


def test_a_final_game_leaves_every_number_of_a_stored_row_and_moves_the_ranks():
    rows = RG.ranks(pd.DataFrame([_stored("a", "SEA", [(16, 20.0), (17, 14.0)]), _stored("b", "GB", [(16, 12.0), (17, 12.0)]),
                                  _stored("c", "CHI", [(16, 5.0), (17, 5.0)])]))
    assert list(rows["ros_rank_pos"]) == [1, 2, 3]
    d = RG.drop_over(rows, _over()).set_index("player_key")
    a = d.loc["a"]
    assert (a["ros_points"], a["ros_games"], a["ros_points_per_game"], a["from_week"]) == (14.0, 1, 14.0, 17)
    assert a["ros_p10"] == round(14 - 1.2816 * 5, 1) and a["ros_p90"] == round(14 + 1.2816 * 5, 1)
    assert a["playoff_points"] == 14.0 and a["playoff_games"] == 1 and a["weeks_json"] == [[17, 14.0]]
    assert a["weeks_with_lines"] == 0
    assert d.loc["b", "ros_points"] == 24.0 and d.loc["b", "from_week"] == 16              # his game is still to come
    assert list(d["ros_rank_pos"]) == [2, 1, 3] and list(d["ros_rank_all"]) == [2, 1, 3]
    assert ROS.window_row(d.reset_index())["from_week"] == 16
    assert "(week 17): **14 points** over 1 game" in ROS.card_line(a)
    assert list(rows["ros_points"]) == [34.0, 24.0, 10.0]                                    # the stored rows are untouched


def test_no_game_left_is_no_number():
    rows = RG.ranks(pd.DataFrame([_stored("a", "SEA", [(16, 20.0)], last=16), _stored("b", "GB", [(16, 12.0)], last=16)]))
    d = RG.drop_over(rows, _over()).set_index("player_key")
    a = d.loc["a"]
    assert a["ros_games"] == 0 and pd.isna(a["ros_points"]) and pd.isna(a["ros_points_per_game"]) and pd.isna(a["ros_rank_pos"])
    assert ROS.card_line(a) == "Rest of season: no games left." and d.loc["b", "ros_rank_pos"] == 1
    assert list(RG.with_games(d).index) == ["b"]


def test_a_week_he_is_ruled_out_of_is_not_a_game():
    r = _stored("a", "GB", [(16, 0.0), (17, 14.0)], out=(16,))
    assert "**14 points** over 1 game, out week 16" in ROS.card_line({**r, "ros_rank_pos": 1})
    assert "ruled out" in ROS.card_line(_stored("a", "GB", [(16, 0.0)], out=(16,), last=16))


def _priced(monkeypatch, rows, over):
    f = pd.DataFrame(rows, columns=["gsis_id", "team", "week", "proj_points", "availability"])
    f = f.assign(position="RB", p10=f["proj_points"] - 5, p90=f["proj_points"] + 5, roster_status="ACT",
                 player_name=f["gsis_id"], implied_team_total=None, **{c: 1.0 for c in A.STAT_LINE})
    monkeypatch.setattr(A, "load_window", lambda *a, **k: SimpleNamespace(weeks=[16, 17]))
    monkeypatch.setattr(A, "skill_window", lambda *a, **k: (f, set()))
    return A._ros_table(lambda sql, p: GAMES, "x", {}, ["RB"], 2026, 16, 17, 16, None, "auto", over).set_index("player_key")


def test_a_league_priced_on_request_counts_the_same_games(monkeypatch):
    rows = [("a", "SEA", 16, 20.0, None), ("a", "SEA", 17, 14.0, None), ("b", "GB", 16, 0.0, "{}"), ("b", "GB", 17, 13.0, None),
            ("c", "LA", 16, 9.0, None)]
    d = _priced(monkeypatch, rows, frozenset())
    assert d.loc["b", "ros_games"] == 1 and d.loc["b", "ros_points_per_game"] == 13.0 and d.loc["b", "weeks_out"] == [16]
    assert d.loc["a", "ros_points"] == 34.0 and d.loc["a", "ros_rank_pos"] == 1
    d = _priced(monkeypatch, rows, _over())
    a, c = d.loc["a"], d.loc["c"]
    assert (a["ros_points"], a["ros_games"], a["from_week"], a["ros_targets"]) == (14.0, 1, 17, 1.0)
    assert c["ros_games"] == 0 and pd.isna(c["ros_points"]) and pd.isna(c["ros_rank_pos"]) and c["weeks_json"] == []
    assert c["player_name"] == "c" and list(d["ros_rank_pos"].dropna()) == [1, 2]
