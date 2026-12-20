"""ISAF Week & Team (2026-12-20): one recommendation for My Week and Team, one count of player changes, the forecast's
lineup named.

Built on test_isaf_lineup's week 15 Shake & Bake frame (cards.lineup_rows' shape, no database)."""

from __future__ import annotations

import pytest

from league_lab_api import lineup_share as LS
from league_lab_api import myweek as M

from .test_isaf_lineup import GORDON_FLIP, SUBMITTED, _run, shake_and_bake


def test_counts_three_player_changes_and_the_submitted_total():
    rows = shake_and_bake()
    _, rec = _run(rows, [GORDON_FLIP], SUBMITTED)
    assert rec["counts"] == {"players": 3, "reseats": 0, "locked": 0, "differences": 3}
    kinds = {r["key"]: r.get("change_kind") for r in rec["rows"] if r.get("now_in")}
    assert kinds == {"sanders": "swap", "pwash": "swap", "wallace": "swap"}
    # the base of every gain: what the submitted lineup projects (Gordon, Bryant, Likely in)
    assert rec["totals"]["submitted"] == pytest.approx(22 + 14 + 10 + 18 + 8 + 9 + 7.5 + 18)
    assert rec["totals"]["recommended"] == rec["total"]
    assert rec["totals"]["highest"] == 120.0
    assert rec["totals"]["recommended"] - rec["totals"]["submitted"] == pytest.approx(4.9)


def test_a_reseat_is_not_counted_as_a_player_change():
    # Sleeper had Sanders at FLEX and Likely nowhere: the best lineup moves Sanders to RB for Gordon and Wallace fills
    # FLEX — one player change (Wallace), one reseat (Sanders), Washington for Bryant a second change
    rows = shake_and_bake()
    sub = {**SUBMITTED, "sanders": "FLEX"}
    sub.pop("likely")
    _, rec = _run(rows, [GORDON_FLIP], sub)
    by = {r["key"]: r for r in rec["rows"] if r.get("now_in")}
    assert by["sanders"]["change_kind"] == "reseat"
    assert "Already starting at FLEX" in by["sanders"]["change_words"]
    assert rec["counts"]["players"] == 2 and rec["counts"]["reseats"] == 1
    assert rec["counts"]["differences"] == 3


def test_a_locked_submitted_player_suppresses_the_action_on_his_slot():
    rows = shake_and_bake()
    rows.loc[rows["sleeper_player_id"] == "bryant", "locked_now"] = True      # Bryant kicked off in the WR slot
    _, rec = _run(rows, [GORDON_FLIP], SUBMITTED)
    assert not any(r.get("change_kind") == "swap" and (r.get("now_in") or {}).get("key") == "bryant" for r in rec["rows"])
    assert rec["counts"]["players"] == sum(1 for r in rec["rows"] if r.get("change_kind") == "swap")


def test_the_forecast_names_its_lineup_and_a_final_does_not():
    out = {"week": 15, "opponent": {"team_name": "Opponent A", "lineup_value": 130.0}, "lineup_value": 123.5,
           "win": {"p": 0.43, "percent": 43, "words": "an underdog", "mine": 123.9, "theirs": 133.4, "n_played": 1,
                   "n_starters": 8, "opp_n_played": 0, "opp_n_starters": 8}}
    m = M.matchup_summary(out)
    assert m["state"] == "live"
    assert m["lineup_basis"]["label"] == "Highest projection"
    assert "not the lineup you submitted" in m["lineup_basis"]["words"]
    out["win"].update({"n_played": 8, "opp_n_played": 8})
    assert "lineup_basis" not in M.matchup_summary(out)


def test_as_of_is_the_latest_clock_in_utc():
    out = {"clocks": {"data_built": "2026-12-19T12:00:00Z", "injuries_checked": "2026-12-19T15:30:00+00:00"},
           "availability": {"checked_at": "2026-12-19T10:00:00-05:00"}}
    assert M.as_of(out) == "2026-12-19T15:30:00+00:00"
    assert M.as_of({}) is None


def test_team_reads_the_same_recommended_ids_as_week():
    rows = shake_and_bake()
    res, rec = _run(rows, [GORDON_FLIP], SUBMITTED)
    ans = {"week": 15, "recommended": rec}
    share = LS.summary(ans)
    assert share["available"] and share["as_of"] == rec["as_of"]
    roster = [{"sleeper_id": k, "role": role} for k, role in zip(rows["sleeper_player_id"], rows["role"], strict=True)]
    LS.mark_roster(roster, share)
    week_ids = {r["key"] for r in rec["rows"] if r.get("player_name")}
    team_ids = {x["sleeper_id"] for x in roster if x["recommended"]}
    assert team_ids == week_ids
    # the injury tiebreak: Recommended starts Wallace, the Highest projection still has Gordon — kept apart
    assert "wallace" in team_ids and "gordon" not in team_ids
    assert {x["sleeper_id"] for x in roster if x["highest"]} >= {"gordon"}


def test_team_without_a_recommendation_says_unavailable(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("no week")
    monkeypatch.setattr(LS, "week_answer", boom)
    share = LS.for_team("1", 1)
    assert share["available"] is False and share["rows"] == []
    roster = [{"sleeper_id": "a", "role": "starter"}]
    LS.mark_roster(roster, share)
    assert roster[0]["recommended"] is None and roster[0]["highest"] is True


def test_week_answer_is_held_for_team(monkeypatch):
    calls = []

    def fake(league, team):
        calls.append((league, team))
        return {"week": 15, "recommended": {"rows": [{"key": "x", "player_name": "X", "slot": "QB"}], "as_of": "t"},
                "lineup_full": [], "cards": []}
    from league_lab_api import ondemand
    monkeypatch.setattr(ondemand, "my_week", fake)
    monkeypatch.setattr(M, "known_league", lambda league: False)
    monkeypatch.setattr(LS, "TTL_S", 60.0)
    from league_lab_api import main
    monkeypatch.setattr(main, "why_market_rows", lambda out, league, house: out)
    from league_lab_api import league_gate, sleeper_lean
    monkeypatch.setattr(league_gate, "with_lineup", lambda ans: ans)           # the database's gate: not under test
    monkeypatch.setattr(sleeper_lean, "apply", lambda ans, league, house: ans)
    a = LS.week_answer("L", 3)
    b = LS.week_answer("L", 3)
    assert a is b and calls == [("L", 3)]
    assert LS.for_team("L", 3)["rows"] == [{"key": "x", "gsis_id": None, "slot": "QB", "check_first": False}]
