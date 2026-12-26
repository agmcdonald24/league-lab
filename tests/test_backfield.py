"""The backfield split (bs1.0; docs/METRICS.md § "The backfield split"): league_lab.backfield on hand-built frames and
on Denver's 2026 weeks as the live site served them (tests/fixtures/backfield_den_2026.json; its ``_about`` says what in
it is recorded, derived and assumed). No database."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest

from league_lab import backfield as BF

FRAMES = ("games", "rows", "sums", "roster")
A, B, C = "00-0000001", "00-0000002", "00-0000003"


def game(week: int, *, carries=20, targets=30, attempts=33, rz=5, stats=True, final=True) -> dict:
    return {"week": week, "game_id": f"g{week}", "is_final": final, "is_home": True, "home_team": "AAA", "away_team": "BBB",
            "has_stats": stats, "team_carries": carries if stats else None, "team_targets": targets if stats else None,
            "team_attempts": attempts if stats else None, "team_rz_carries": rz if stats else None}


def row(gid: str, week: int, carries=10, targets=3, snaps=30, *, team="AAA", rz=1, **kw) -> dict:
    return {"gsis_id": gid, "player_name": f"Back {gid[-1]}", "position": "RB", "team": team, "week": week,
            "game_id": f"g{week}", "played": True, "snaps_known": snaps is not None, "offense_snaps": snaps,
            "offense_snap_pct": None if snaps is None else snaps / 60, "carries": carries, "targets": targets,
            "rz_carries": rz, **kw}


def sums(week: int, credited=20, credited_t=30, rb=16, snaps=60) -> dict:
    return {"game_id": f"g{week}", "credited_carries": credited, "credited_targets": credited_t, "rb_carries": rb,
            "team_snaps": snaps}


def roster(gid: str, week: int, status="ACT", team="AAA") -> dict:
    return {"gsis_id": gid, "full_name": f"Back {gid[-1]}", "week": week, "team": team, "position": "RB",
            "roster_status": status}


def run(games, rows, tot, ros, gsis=A, **kw) -> dict:
    return BF.backfield(gsis, "AAA", *(pd.DataFrame(x) for x in (games, rows, tot, ros)), **kw)


def metric(out: dict, key: str) -> dict:
    return next(m for m in out["metrics"] if m["key"] == key)


def pair(m: dict) -> list[tuple]:
    return [(m[s]["num"], m[s]["den"]) for s in ("before", "after")]


def season(weeks=(1, 2, 3, 5, 6, 7), **kw):
    """Six team games around a Week 4 bye; back A plays them all."""
    return ([game(w, **kw) for w in weeks], [row(A, w) for w in weeks], [sums(w) for w in weeks],
            [roster(A, w) for w in range(1, 8)])


# ------------------------------------------------------------------------------------------------- the ranges
def test_the_default_is_three_team_games_against_three_and_a_bye_is_not_one():
    out = run(*season())
    assert out["sides"]["before"]["weeks"] == [1, 2, 3] and out["sides"]["after"]["weeks"] == [5, 6, 7]
    assert [g["week"] for g in out["games"] if g["status"] == "bye"] == [4]
    assert out["through_week"] == 7 and not out["small"] and out["notes"] == []


def test_a_share_is_summed_counts_never_a_mean_of_weekly_percentages():
    g, r, s, ro = season()
    g[3]["team_carries"], r[3]["carries"] = 40, 0             # weekly: 0 %, 50 %, 50 % (mean 33 %); summed 20 of 80
    m = metric(run(g, r, s, ro), "rush_share")
    assert pair(m) == [(30, 60), (20, 80)]
    assert m["after"]["share"] == pytest.approx(0.25) and m["delta_pp"] == pytest.approx(-25)
    assert m["delta_words"] == "−25.0 pp"


def test_the_four_denominators_are_kept_apart():
    out = run(*season())
    assert [metric(out, k)["after"]["den"] for k in ("rush_share", "rb_rush_share", "target_share", "target_attempt_share")] \
        == [60, 48, 90, 99]
    assert len({m["of"] for m in out["metrics"]}) == len(BF.METRICS)


def test_a_missed_team_game_stays_in_the_range_and_out_of_his_denominator():
    g, r, s, ro = season()
    r = [x for x in r if x["week"] != 6]
    ro = [{**x, "roster_status": "INA"} if x["week"] == 6 else x for x in ro]
    out = run(g, r, s, ro)
    after = out["sides"]["after"]
    assert after["weeks"] == [5, 6, 7] and after["played"] == 2 and after["not_played"] == [
        {"week": 6, "status": "inactive", "words": "Inactive"}]
    assert pair(metric(out, "rush_share")) == [(30, 60), (20, 40)]                         # the games he played
    him = out["backs"][0]
    assert pair(him["metrics"][0]) == [(30, 60), (20, 60)]                                 # every team game
    assert out["small"] and metric(out, "rush_share")["small"] and "2 of 3" in out["small_words"]


def test_appearances_say_their_weeks_and_what_was_skipped():
    g, r, s, ro = season()
    r = [x for x in r if x["week"] not in (5, 6)]
    out = run(g, r, s, ro, mode="appearances")
    assert out["sides"]["after"]["weeks"] == [2, 3, 7] and out["sides"]["before"]["weeks"] == [1]
    assert any("run from Week 2 to Week 7" in n and "Weeks 5, 6" in n for n in out["notes"])
    assert any("range is short" in n for n in out["notes"])


def test_appearances_that_end_before_the_teams_latest_game_say_so():
    g, r, s, ro = season()
    out = run(g, [x for x in r if x["week"] < 6], s, ro, mode="appearances")
    assert any("played since, in Weeks 6, 7" in n for n in out["notes"])


def test_a_game_under_way_or_without_numbers_is_not_a_completed_team_week():
    g, r, s, ro = season()
    g += [game(8, stats=False), game(9, final=False), game(10, stats=False, final=False)]
    out = run(g, r, s, ro)
    assert out["through_week"] == 7 and out["sides"]["after"]["weeks"] == [5, 6, 7]
    assert out["notes"] == ["Week 8: final, and its numbers are not in yet."]


def test_too_few_games_leaves_the_earlier_range_empty_and_unknown():
    g, r, s, ro = season((1, 2))
    out = run(g, r, s, ro)
    m = metric(out, "rush_share")
    assert out["sides"]["before"]["weeks"] == [] and m["before"]["share"] is None and m["before"]["num"] is None
    assert m["delta_pp"] is None and m["delta_words"] == "—" and out["summary"] == []


# ------------------------------------------------------------------------------------- what a game says about him
@pytest.mark.parametrize(("r", "ro", "known", "want"), [
    (row(A, 1), None, True, "played"),
    (row(A, 1, 0, 0, 0, played=False), None, True, "dnp"),
    (row(A, 1, 0, 0, None, played=False), None, True, "unavailable"),
    (row(A, 1, team="BBB"), None, True, "other_team"),
    (None, roster(A, 1, "INA"), True, "inactive"),
    (None, roster(A, 1, "RES"), True, "reserve"),
    (None, roster(A, 1, "DEV"), True, "off_roster"),
    (None, roster(A, 1, "ACT"), True, "unavailable"),
    (None, roster(A, 1, "RES", team="BBB"), True, "other_team"),
    (None, None, True, "not_on_team"),
    (None, None, False, "unavailable"),
])
def test_the_statuses_the_feeds_can_tell_apart(r, ro, known, want):
    assert BF.game_status(r, ro, known, "AAA") == want


def test_a_real_zero_is_a_zero_and_a_missing_count_is_unknown():
    g, r, s, ro = season()
    r[5].update(carries=0, targets=0, rz_carries=None)        # played, no rush: the play-by-play has no row for him
    r[4].update(rz_carries=None)                              # rushes, and no red-zone count: unknown
    out = run(g, r, s, ro)
    last = next(x for x in out["games"] if x["week"] == 7)
    assert last["zero"] and last["carries"] == 0 and last["rz_carries"] == 0 and last["words"] == "Played, no rush or target"
    rz = metric(out, "rz_rush_share")["after"]
    assert (rz["num"], rz["den"], rz["games"], rz["unknown_weeks"]) == (1, 10, 2, [6])


def test_missing_snaps_are_unknown_and_never_zero():
    g, r, s, ro = season()
    for x in r[3:]:
        x.update(snaps_known=False, offense_snaps=None, offense_snap_pct=None)
    out = run(g, r, s, ro)
    m = metric(out, "snap_share")
    assert m["after"] == {"num": None, "den": None, "share": None, "games": 0, "weeks": [], "unknown_weeks": [5, 6, 7]}
    assert out["games"][-1]["snaps"] is None


def test_snaps_that_disagree_with_the_published_share_are_not_summed():
    g, r, s, ro = season()
    s[5]["team_snaps"] = 90
    assert metric(run(g, r, s, ro), "snap_share")["after"]["unknown_weeks"] == [7]


def test_a_zero_denominator_has_no_share():
    m = metric(run(*season(rz=0)), "rz_rush_share")
    assert m["after"]["den"] == 0 and m["after"]["share"] is None


# ------------------------------------------------------------------------------------- the backs, return to play
def with_return(missed="RES"):
    """B starts, is out Weeks 2, 3 and 5, and is back in Week 6; A plays throughout; C is active with no line."""
    g, r, s, ro = season()
    r += [row(B, w, 6, 2, 20) for w in (1, 6, 7)] + [row(C, 6, 1, 0, 5)]
    ro += [roster(B, w, missed if w in (2, 3, 4, 5) else "ACT") for w in range(1, 8)] + [roster(C, w) for w in range(1, 8)]
    return g, r, s, ro


def test_a_return_to_play_splits_every_back_over_the_same_games():
    out = run(*with_return(), mode="return")
    assert out["returns"] == [{"gsis_id": B, "player_name": "Back 2", "week": 6, "previous_week": 1, "missed": 3,
                               "before": [2, 3, 5], "after": [6, 7]}]
    assert out["choice"] == {"week": 6, "back": B}
    assert {tuple(b[s]["weeks"]) for b in out["backs"] for s in ("before",)} == {(2, 3, 5)}
    b = next(x for x in out["backs"] if x["gsis_id"] == B)
    assert b["before"]["played"] == 0 and {x["words"] for x in b["before"]["not_played"]} == {"On a reserve list"}
    assert pair(b["metrics"][0]) == [(0, 60), (12, 40)]
    dens = {tuple(d for _, d in pair(x["metrics"][0])) for x in out["backs"]}
    assert dens == {(60, 40)}                                                              # one denominator a side


def test_unknown_participation_is_a_zero_only_when_every_team_rush_is_credited():
    g, r, s, ro = with_return()
    c = next(x for x in run(g, r, s, ro, mode="return")["backs"] if x["gsis_id"] == C)
    assert c["before"]["not_played"][0]["words"] == "Participation unavailable"
    assert c["metrics"][0]["before"]["num"] == 0                                           # all 20 rushes are others'
    assert next(m for m in c["metrics"] if m["key"] == "snap_share")["before"]["num"] is None
    s[1]["credited_carries"] = 19                                                          # one rush without a name
    c = next(x for x in run(g, r, s, ro, mode="return")["backs"] if x["gsis_id"] == C)
    assert c["metrics"][0]["before"]["num"] is None and c["metrics"][0]["before"]["share"] is None


@pytest.mark.parametrize("status", ["ACT", "DEV"])
def test_no_return_is_named_from_games_the_feed_does_not_call_missed(status):
    out = run(*with_return(status))
    assert out["returns"] == []


def test_one_missed_game_is_not_a_return():
    g, r, s, ro = season()
    r = [x for x in r if x["week"] != 3]
    assert run(g, r, s, [{**x, "roster_status": "INA"} if x["week"] == 3 else x for x in ro])["returns"] == []


def test_a_manual_split_and_the_choices_that_are_not_ones():
    d = season()
    out = run(*d, mode="split", week=5)
    assert out["sides"]["before"]["weeks"] == [1, 2, 3] and out["sides"]["after"]["weeks"] == [5, 6, 7]
    assert out["split_weeks"] == [2, 3, 5, 6, 7]
    for kw in ({"mode": "split", "week": 1}, {"mode": "split", "week": 9}, {"mode": "return"}, {"mode": "trend"}):
        with pytest.raises(BF.BadSplit):
            run(*d, **kw)


def test_the_words_carry_no_cause_and_no_verdict():
    text = json.dumps(run(*with_return(), mode="return")).lower()
    for w in ("injur", "because", "due to", "caused", "expect", "will ", "should", "buy", "sell", "breakout", "lost his"):
        assert w not in text


def test_week_words():
    assert BF.weeks_words([8, 9, 11, 12]) == "Weeks 8, 9, 11, 12"
    assert BF.weeks_words([13, 14, 15]) == "Weeks 13–15" and BF.weeks_words([7]) == "Week 7"
    assert [BF.pp_words(x) for x in (4.24, -8.46, 0.01, None)] == ["+4.2 pp", "−8.5 pp", "0.0 pp", "—"]


# --------------------------------------------------------------------------- Denver 2026, as the live site served it
@pytest.fixture(scope="module")
def denver() -> dict:
    d = json.loads((Path(__file__).parent / "fixtures" / "backfield_den_2026.json").read_text())
    return {k: pd.DataFrame(d[k]) for k in FRAMES}


COLEMAN, HARVEY = "00-0041496", "00-0040730"


def test_denver_before_and_after_the_return_week(denver):
    """The spec's checkpoint, and the Stats table's own sums for the same weeks (live, 2026-12-26: Weeks 8–12 carries 67
    of 110, RB carries 90, targets 24 of 135, red-zone 14 of 20; Weeks 13–14 32 of 61, 47, 2 of 60, 5 of 9)."""
    out = BF.backfield(COLEMAN, "DEN", **denver, mode="return", through=14)
    assert out["choice"] == {"week": 13, "back": HARVEY}
    assert out["sides"]["before"]["weeks"] == [8, 9, 11, 12] and out["sides"]["after"]["weeks"] == [13, 14]
    assert pair(metric(out, "rush_share")) == [(67, 110), (32, 61)]
    assert pair(metric(out, "rb_rush_share")) == [(67, 90), (32, 47)]
    assert pair(metric(out, "target_share")) == [(24, 135), (2, 60)]
    assert pair(metric(out, "rz_rush_share")) == [(14, 20), (5, 9)]
    assert metric(out, "rush_share")["delta_words"] == "−8.5 pp" and out["small"]
    log = {g["week"]: g for g in out["games"]}
    assert [round(100 * log[w]["snap_pct"]) for w in (8, 9, 11, 12, 13, 14)] == [66, 77, 85, 66, 55, 46]


def test_a_back_whose_third_last_appearance_is_months_old(denver):
    out = BF.backfield(HARVEY, "DEN", **denver, mode="appearances", through=14)
    assert out["sides"]["after"]["weeks"] == [7, 13, 14]
    assert any("Weeks 8, 9, 11, 12" in n for n in out["notes"])
    team = BF.backfield(HARVEY, "DEN", **denver, through=14)
    assert team["sides"]["after"]["weeks"] == [12, 13, 14] and team["sides"]["after"]["played"] == 2 and team["small"]


def test_a_back_who_changed_teams_counts_only_this_teams_games(denver):
    out = BF.backfield(COLEMAN, "DEN", **denver)
    d = next(b for b in out["backs"] if b["player_name"] == "J.K. Dobbins")
    assert d["after"]["played"] == 0 and {x["status"] for x in d["after"]["not_played"]} == {"not_on_team", "other_team"}
