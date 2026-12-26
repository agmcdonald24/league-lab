"""The league-connected screens: a locked starter's value, the calls' slot words, a rostered player with no gsis id, the
started mark on the free agents, a playoff week's game labels, and the league's own final as the last week that counts
(owner decision, 2026-12-26). Synthetic rosters; no database."""

from __future__ import annotations

from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
from league_lab import anyleague as A
from league_lab import league_window as LWIN
from league_lab import lineup as LU
from league_lab import trades as T
from league_lab import waivers as W
from league_lab.roster_value import RosterBoard

from league_lab_api import decisions as D
from league_lab_api import league_gate as LG
from league_lab_api import myweek, ondemand, recap, week_context

SLOTS = ("RB", "WR", "FLEX", "BN", "BN")


def _row(sid, pos, value, *, role="bench", slot=None, locked=False, week=16, roster=1, gsis="same"):
    return {"roster_id": roster, "week": week, "sleeper_player_id": sid, "gsis_id": f"g-{sid}" if gsis == "same" else gsis,
            "player_name": f"Player {sid}", "position": pos, "fantasy_positions": [pos], "role": role, "slot": slot,
            "slot_type": slot, "is_locked": locked, "player_value": value, "value_source": "proj_points",
            "lineup_margin": None, "reason": None}


# ------------------------------------------------------------------ value to my lineup: a starter whose game has started
def _values(monkeypatch, rows, free=None):
    board = RosterBoard(rows, SLOTS)
    monkeypatch.setattr(ondemand.RG, "over", lambda q, season: frozenset())      # no game is over
    ctx = SimpleNamespace(board=board, horizon=pd.DataFrame(rows), league_id="L", season=2026, is_house=True, name=lambda s: s)
    weeks = {f"g-{r['sleeper_player_id']}": {16: r["player_value"]} for r in rows}
    frame = pd.DataFrame([{"player_key": r["gsis_id"], "gsis_id": r["gsis_id"], "position": r["position"]} for r in rows])
    if free:
        weeks["g-free"] = {16: free[1]}
        frame.loc[len(frame)] = {"player_key": "g-free", "gsis_id": "g-free", "position": free[0]}
    monkeypatch.setattr(D, "trade_context", lambda *a, **k: ctx)
    monkeypatch.setattr(D, "window_board", lambda c, w: (board, (16,), "week 16"))
    monkeypatch.setattr(D, "ros_weeks", lambda c: {"weeks": weeks, "points": {}, "first": 16, "last": 16})
    monkeypatch.setattr(D, "_ros_frame", lambda *a: frame)
    monkeypatch.setattr(LG, "blocks", lambda *a, **k: {})
    return ondemand.lineup_values("L", 1, frame, house=True)[0]


def test_a_locked_starter_is_worth_what_the_lineup_loses_without_him(monkeypatch):
    rows = [_row("rb1", "RB", 18.0, role="starter", slot="RB", locked=True), _row("wr1", "WR", 14.0, role="starter", slot="WR"),
            _row("wr2", "WR", 9.0, role="starter", slot="FLEX"), _row("rb2", "RB", 6.0)]
    v = _values(monkeypatch, rows, free=("RB", 7.0))["g-rb1"]
    assert v["lineup_points"] == pytest.approx(11.0)                         # the free agent's 7 fills the slot he leaves
    assert v["lineup_weeks"] == 1 and "adds nothing" not in v["lineup_why"]


def test_a_starter_his_own_bench_matches_is_not_blamed_on_a_free_agent(monkeypatch):
    rows = [_row("rb1", "RB", 10.0, role="starter", slot="RB", locked=True), _row("wr1", "WR", 14.0, role="starter", slot="WR"),
            _row("wr2", "WR", 10.0, role="starter", slot="FLEX"), _row("rb2", "RB", 10.0)]
    v = _values(monkeypatch, rows, free=("RB", 3.0))["g-rb1"]
    assert v["lineup_points"] == 0 and "free agent" not in v["lineup_why"]
    assert "your next-best option projects as much" in v["lineup_why"]


# ------------------------------------------------------------------ the calls' words
def test_who_is_there_now_is_the_recommendations_own_row_by_plain_name():
    a = {"slot_label": "FLEX", "start": [{"key": "a"}], "sit": [{"key": "b", "link": "[Bench](/player/b)"}]}
    rows = [{"key": "a", "slot": "FLEX", "now_in": {"name": "Parker Washington"}}]
    assert myweek._there_now(a, rows, "Sleeper") == "Your Sleeper lineup has Parker Washington there now."
    assert myweek._there_now(a, [], "Sleeper") == "Not in your Sleeper lineup yet."
    assert myweek._there_now(a, [{**rows[0], "now_in": {"name": None}}], "Sleeper") == "That spot is open in your Sleeper lineup now."


def test_the_calls_and_the_news_name_the_slot_the_table_shows():
    """The table seats the call's players in the submitted slots (WR and FLEX the other way round from the solver's
    rows): the news line and the call's card name the same slot, and nobody is said to slide who does not."""
    rows = pd.DataFrame([{"slot": s, "sleeper_player_id": k, "player_name": n, "position": p, "role": ro, "gsis_id": f"g-{k}",
                          "is_empty_slot": False, "locked_now": False, "value": 8.0}
                         for s, k, n, p, ro in (("WR", "w1", "Ann Able", "WR", "starter"), ("FLEX", "w2", "Bo Bell", "WR", "starter"),
                                                (None, "w3", "Cy Cole", "WR", "bench"))])
    out = {"recommended": {"rows": [{"key": "w2", "player_name": "Bo Bell"}, {"key": "w1", "player_name": "Ann Able"}]},
           "changed": {"lines": [{"gsis_id": "g-w1", "why_here": f"Starts at WR {myweek.BEST_LINEUP_WORDS}"},
                                 {"gsis_id": "g-w2", "why_here": "On your bench"}]},
           "cards": [{"key": "w1", "alt_key": "w3", "slot": "WR", "slot_label": "WR", "alt_slot": "FLEX", "chain_words": "old"}]}
    myweek._seat_words(out, rows)
    assert out["changed"]["lines"][0]["why_here"] == f"Starts at FLEX {myweek.BEST_LINEUP_WORDS}"
    assert out["changed"]["lines"][1]["why_here"] == "On your bench"
    c = out["cards"][0]
    assert (c["slot"], c["slot_label"], c["alt_slot"], c["chain_words"]) == ("FLEX", "FLEX", "FLEX", None)


def test_a_playoff_weeks_games_say_what_they_are():
    ms = [{"bracket_type": "winners", "round": 1, "match_no": 1, "roster_id_1": 1, "roster_id_2": 4,
           "winner_roster_id": 1, "loser_roster_id": 4, "place_decided": None},
          {"bracket_type": "winners", "round": 2, "match_no": 3, "roster_id_1": 1, "roster_id_2": 2,
           "winner_roster_id": None, "loser_roster_id": None, "place_decided": 1},
          {"bracket_type": "losers", "round": 1, "match_no": 1, "roster_id_1": 5, "roster_id_2": 6,
           "winner_roster_id": None, "loser_roster_id": None, "place_decided": None}]
    got = week_context.game_labels(ms)
    assert got[frozenset((1, 2))] == "Playoff final" and got[frozenset((1, 4))] == "Playoff semifinal"
    assert got[frozenset((5, 6))] == "Consolation"


# ------------------------------------------------------------------ a rostered player with no gsis id
def test_a_player_with_no_gsis_id_keeps_sleepers_team():
    row = {"sleeper_player_id": "13545", "gsis_id": None, "player_name": "Rookie Kicker", "position": "K", "role": "starter",
           "slot": "K", "slot_type": "K", "slot_order": 1, "value": None, "value_source": None, "margin": None,
           "is_locked": False, "report_status": None, "reason": None, "bench_rank": None}
    team = _cards_team(row, {"13545": {"team": "LAR", "position": "K"}})
    assert team == "LA"
    assert _cards_team(row, {}) is None


def _cards_team(row, players):
    board = SimpleNamespace(status=pd.DataFrame(columns=["team"]))
    dp = pd.DataFrame(columns=["latest_team", "player_name"])
    ranges = pd.DataFrame(columns=list(A.QUANTILES))
    games = pd.DataFrame(columns=["home_team", "away_team", "kickoff_at"])
    return A._cards_frame(lambda *a: pd.DataFrame(), [row], {}, ranges, board, dp, games, None, players=players)["team"].iloc[0]


def test_the_outlook_names_your_players_with_no_projection(monkeypatch):
    rows = [_row("a", "RB", 10.0), _row("k", "K", None, gsis=None), _row("DAL", "DEF", 7.0, gsis=None),
            _row("other", "K", None, gsis=None, roster=2)]
    monkeypatch.setattr(D, "trade_context", lambda *a, **k: SimpleNamespace(horizon=pd.DataFrame(rows)))
    got = ondemand.no_projection_rows("L", 1, {"a", "DAL"}, "ALL", house=True)
    assert got == [{"sleeper_id": "k", "player_name": "Player k", "position": "K"}]
    assert ondemand.no_projection_rows("L", 1, {"a", "DAL"}, "WR", house=True) == []


def test_a_name_is_the_one_his_card_has_and_the_directory_is_not_touched(monkeypatch):
    d = {"1": {"full_name": "James Cook III", "position": "RB"}, "2": {"full_name": "Kept"}}
    monkeypatch.setattr(recap, "query", lambda *a: pd.DataFrame({"sleeper_id": ["1", "9"], "player_name": ["James Cook", "X"]}))
    got = recap._card_names(d)
    assert got["1"] == {"full_name": "James Cook", "position": "RB"} and got["2"] == {"full_name": "Kept"}
    assert d["1"]["full_name"] == "James Cook III"


def test_teams_whose_game_has_started(monkeypatch):
    monkeypatch.setattr(D, "query", lambda *a: pd.DataFrame({"home_team": ["LA"], "away_team": ["DEN"]}))
    assert D._teams_started(2026, 16) == {"LA", "DEN"}


# ------------------------------------------------------------------ the league's final is the last week that counts
def _league(pws=15, teams=4, **st):
    return {"league_id": "L", "season": "2026", "settings": {"playoff_week_start": pws, "playoff_teams": teams, **st}}


def _schedule(sql, params=()):
    assert "max(week)" in sql
    return pd.DataFrame({"w": [18]})


@pytest.mark.parametrize(("league", "last"), [(_league(), 16), (_league(teams=6), 17), (_league(playoff_round_type=1), 17),
                                              (_league(pws=0), None), ({"season": "2026"}, None)])
def test_the_leagues_last_week(league, last):
    assert A.league_last_week(_schedule, league) == last


def test_over_only_after_the_final_and_never_when_unknown():
    assert not LWIN.is_over(16, 16) and LWIN.is_over(17, 16)
    assert not LWIN.is_over(18, None) and not LWIN.is_over(18, np.nan) and not LWIN.is_over(None, 16)
    assert LWIN.over_words(16) == "This league's season is over: its final was week 16."


def _solve(monkeypatch, league, week):
    A.clear_league_weeks()
    sl = SimpleNamespace(calls=0, league=lambda i: league, rosters=lambda i: [], users=lambda i: [], players=lambda: {})
    monkeypatch.setattr(A, "check_id", lambda i: i)
    monkeypatch.setattr(A, "league_scoring", lambda lg: ({}, ["RB"]))
    monkeypatch.setattr(A, "price_week", lambda q, lid, sc, sl, s, w, **k: w)
    monkeypatch.setattr(A, "league_inputs", lambda *a, **k: (None, {}, pd.DataFrame()))
    monkeypatch.setattr(A.LU, "build", lambda inp, as_of=None: ([], [], None))
    return A.league_weeks(_schedule, "L", week, client=sl, rest=True, cache=False)


@pytest.mark.parametrize(("league", "week", "weeks", "rest"), [
    (_league(), 14, [14, 15, 16], [14, 15, 16]), (_league(), 16, [16], [16]),
    (_league(teams=6), 16, [16, 17], [16, 17]),
    (_league(), 9, [9, 10, 11, 12], list(range(9, 17))), (_league(pws=0), 16, [16, 17, 18], [16, 17, 18])])
def test_the_on_demand_horizon_and_market_stop_at_the_final(monkeypatch, league, week, weeks, rest):
    lw = _solve(monkeypatch, league, week)
    assert (lw.weeks, lw.rest_weeks, sorted(lw.priced)) == (weeks, rest, sorted(set(weeks) | set(rest)))


def test_after_the_final_there_is_no_horizon_and_the_reason_is_said(monkeypatch):
    with pytest.raises(A.LeagueNotFound, match="its final was week 16"):
        _solve(monkeypatch, _league(), 17)


def test_the_house_market_is_asked_for_the_leagues_weeks_only(monkeypatch):
    seen = []
    monkeypatch.setattr(W, "_frame", lambda cur, q, params: seen.append((q, params)) or [])
    monkeypatch.setattr("league_lab.live_week.active_on", lambda conn: frozenset())
    monkeypatch.setattr(T.clock, "now_floored", lambda: "now")
    cur = SimpleNamespace(connection=None, execute=lambda *a: None, fetchone=lambda: (False,))
    W.value_inputs(cur, "L", 2026, 16, 16, 16)
    assert seen == [(T.MARKET_SQL, T.market_params("L", 2026, 16, 16)), (T.REPLACEMENT_SQL, T.replacement_params("L", 2026, 16, 16))]
    assert "p.week between %s and %s" in T.MARKET_SQL and "p.week between %s and %s" in T.REPLACEMENT_SQL


def test_waivers_trades_and_team_say_the_leagues_season_is_over(monkeypatch):
    monkeypatch.setattr(D, "house", lambda *a: True)
    monkeypatch.setattr(D, "_members", lambda lid: {1: {"team_name": "One"}})
    monkeypatch.setattr(D.cards, "league_season", lambda lid: 2026)
    monkeypatch.setattr(D.cards, "decision_week", lambda s: 17)
    monkeypatch.setattr(D, "query", lambda sql, params=(): pd.DataFrame({"last_week": [16]}) if sql == LWIN.LAST_WEEK_SQL
                        else pd.DataFrame())
    assert D._season_week("L") == (2026, None)
    out = D._waivers("L", 1) if hasattr(D, "_waivers") else D.waivers("L", 1)
    assert out["week"] is None and out["moves"] == []
    assert out["notice"] == "This league's season is over: its final was week 16. No waiver claims left."
    with pytest.raises(myweek.SeasonOver, match="its final was week 16"):
        D.TradeContext("L")
    t = D.team("L", 1)
    assert t["week"] is None and t["notice"] == "This league's season is over: its final was week 16. No lineups ahead."


def test_the_unknown_final_keeps_the_schedules_weeks(monkeypatch):
    monkeypatch.setattr(D.cards, "league_season", lambda lid: 2026)
    monkeypatch.setattr(D.cards, "decision_week", lambda s: 18)
    monkeypatch.setattr(D, "query", lambda *a: pd.DataFrame({"last_week": [None]}))
    assert D._season_week("L") == (2026, 18)


def test_lineup_rows_use_the_nflverse_code():
    assert LU._team("LAR") == "LA"


def test_every_reader_of_the_horizon_stops_at_the_final(monkeypatch):
    """One reader for the mart's rows: the trade lists, the waiver answer and the trade context pass the same final."""
    seen = []

    def fake(sql, params=None):
        assert sql.count("%s") == len(params), sql
        seen.append((sql, params))
        return pd.DataFrame([{"last_week": 16}]) if sql is LWIN.LAST_WEEK_SQL else pd.DataFrame()

    monkeypatch.setattr(D, "query", fake)
    monkeypatch.setattr(D, "_over", lambda lid, lg=None: LWIN.over_words(16))
    assert D._trade_lists("L", 2, True, {})["why"] == LWIN.over_words(16)
    D._horizon_rows("L", 2, True, {})
    D.house_horizon("L", None)
    assert [p for q, p in seen if q is not LWIN.LAST_WEEK_SQL] == [(16, "L", 16), (16, "L", 16, 2), (99, "L", 99)]


def test_a_game_that_is_over_adds_nothing_to_the_market(monkeypatch):
    """The owner's "drop finished games": on Saturday the Thursday team's week is not part of a player's market price, nor
    of a team unit's; a player with no game left has no price (unknown), never 0."""
    def rows(pr, w):
        return [pd.DataFrame({"player_key": ["thu", "sun"], "team": ["PHI", "CHI"], "proj_points": [10.0 + w, 8.0]})]
    monkeypatch.setattr(A, "week_rows", rows)
    lw = SimpleNamespace(rest_weeks=[16, 17], priced={16: None, 17: None})
    assert D.market_points(lw) == {"thu": 53.0, "sun": 16.0}
    assert D.market_points(lw, frozenset({(16, "PHI")})) == {"thu": 27.0, "sun": 16.0}
    lw.rest_weeks = [16]
    assert D.market_points(lw, frozenset({(16, "PHI")})) == {"sun": 8.0}
    assert "not is_over" in T.MARKET_SQL and "not is_over" in T.REPLACEMENT_SQL


def test_the_market_statements_take_their_own_parameters():
    assert T.MARKET_SQL.count("%s") == len(T.market_params("L", 2026, 16, 17)) == 5
    assert T.REPLACEMENT_SQL.count("%s") == len(T.replacement_params("L", 2026, 16, 17)) == 6
