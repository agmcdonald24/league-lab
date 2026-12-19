"""MW-2 (ISAF mobile navigation, PR 2 · "Give Week the right context"): the line above the matchup on My Week
(league_lab_api/week_context.py) on synthetic brackets, standings and settings — no database, no network.

Covered: the regular season's rank-and-field line; the playoff bracket (bye, quarterfinal, semifinal, final, placement
games, consolation, champion, runner-up, missed the playoffs); a missing or partial bracket (rank fallback, never
"eliminated"); a bracket read before the playoff weeks (ignored); unknown settings (no label); the offseason; the
trade deadline open, this week, closed and none; the on-demand payload path; a bracket table missing on the copy."""

from __future__ import annotations

import pandas as pd
import pytest

from league_lab_api import dynasty as DYA
from league_lab_api import week_context as WC

SETTINGS = {"league_type": "redraft", "status": "in_season", "num_teams": 10, "playoff_teams": 4,
            "playoff_week_start": 15, "trade_deadline_week": 11}
SIX = {**SETTINGS, "league_type": "dynasty", "num_teams": 12, "playoff_teams": 6, "trade_deadline_week": 14}


def standings(n: int, ties: dict[int, int] | None = None) -> list[dict]:
    """roster k is k-th; `ties` overrides a roster's standing."""
    ties = ties or {}
    return [{"roster_id": k, "standing": ties.get(k, k)} for k in range(1, n + 1)]


def m(bt, no, r, t1, t2, w=None, l=None, p=None):  # noqa: E741 - Sleeper's own letter
    return {"bracket_type": bt, "match_no": no, "round": r, "roster_id_1": t1, "roster_id_2": t2,
            "winner_roster_id": w, "loser_roster_id": l, "place_decided": p}


# a 6-team title bracket in round 1: seeds 1 and 2 on a bye; seeds 3-6 play; a 6-team consolation bracket
SIX_R1 = [m("winners", 1, 1, 3, 6), m("winners", 2, 1, 4, 5), m("winners", 3, 2, 1, None), m("winners", 4, 2, 2, None),
          m("winners", 5, 3, None, None, p=1), m("winners", 6, 3, None, None, p=3), m("winners", 7, 2, None, None, p=5),
          m("losers", 1, 1, 9, 12), m("losers", 2, 1, 10, 11), m("losers", 3, 2, 7, None), m("losers", 4, 2, 8, None)]
# a 4-team title bracket after round 1: 1 beat 4, 3 beat 2; the final and the 3rd-place game to play
FOUR_R2 = [m("winners", 1, 1, 1, 4, w=1, l=4), m("winners", 2, 1, 2, 3, w=3, l=2),
           m("winners", 3, 2, 1, 3, p=1), m("winners", 4, 2, 4, 2, p=3),
           m("losers", 1, 1, 5, 8, w=5, l=8), m("losers", 2, 1, 6, 7, w=7, l=6), m("losers", 3, 2, 5, 7, p=1)]
FOUR_DONE = [m("winners", 1, 1, 1, 4, w=1, l=4), m("winners", 2, 1, 2, 3, w=3, l=2),
             m("winners", 3, 2, 1, 3, w=3, l=1, p=1), m("winners", 4, 2, 4, 2, w=2, l=4, p=3)]


def ctx(rid, week=15, settings=SETTINGS, st=None, bracket=None):
    return WC.context(roster_id=rid, week=week, settings=settings, standings=st if st is not None else standings(10),
                      bracket=bracket)


# ------------------------------------------------------------------ the regular season: rank and field size
def test_regular_season_says_rank_and_field_size_and_nothing_more():
    c = ctx(5, week=12)
    assert c["phase"] == "regular" and c["source"] == "standings"
    assert c["label"] == "5th of 10 · 4 playoff spots"
    assert c["eliminated"] is False and c["bracket"] is None and c["bye"] is False


def test_a_shared_rank_says_so_and_one_spot_is_singular():
    c = ctx(5, week=12, settings={**SETTINGS, "playoff_teams": 1}, st=standings(10, {5: 4, 4: 4}))
    assert c["label"] == "T-4th of 10 · 1 playoff spot"


@pytest.mark.parametrize("k,word", [(1, "1st"), (2, "2nd"), (3, "3rd"), (11, "11th"), (12, "12th"), (13, "13th"),
                                    (21, "21st"), (22, "22nd")])
def test_ordinals(k, word):
    assert WC.ordinal(k) == word


@pytest.mark.parametrize("bad", [{**SETTINGS, "playoff_teams": None}, {**SETTINGS, "playoff_teams": 0}, None])
def test_unknown_playoff_settings_give_no_label_not_a_guess(bad):
    c = WC.context(roster_id=5, week=12, settings=bad, standings=standings(10), bracket=None)
    assert c["label"] is None and c["source"] is None and c["eliminated"] is False
    assert c["why_no_label"] == "the league's playoff settings are not known"


def test_no_standings_gives_no_label():
    c = WC.context(roster_id=5, week=1, settings=SETTINGS, standings=[], bracket=None)
    assert c["label"] is None and c["why_no_label"] == "no standings yet"


def test_a_bracket_read_before_the_playoff_weeks_is_ignored():
    c = ctx(7, week=14, settings=SIX, st=standings(12), bracket=SIX_R1)
    assert c["source"] == "standings" and c["label"] == "7th of 12 · 6 playoff spots" and c["eliminated"] is False


# ------------------------------------------------------------------ the playoffs: the bracket's own words
def test_a_top_seed_with_a_bye():
    c = ctx(1, settings=SIX, st=standings(12), bracket=SIX_R1)
    assert c["phase"] == "playoffs" and c["source"] == "bracket"
    assert c["label"] == "Playoff bye" and c["bye"] is True and c["eliminated"] is False and c["bracket"] == "winners"


def test_round_one_of_three_is_a_quarterfinal():
    c = ctx(3, settings=SIX, st=standings(12), bracket=SIX_R1)
    assert c["label"] == "Playoff quarterfinal" and c["bye"] is False and c["eliminated"] is False


def test_the_consolation_bracket_is_consolation_and_out_of_the_title():
    c = ctx(9, settings=SIX, st=standings(12), bracket=SIX_R1)
    assert c["label"] == "Consolation" and c["bracket"] == "losers" and c["eliminated"] is True
    bye = ctx(7, settings=SIX, st=standings(12), bracket=SIX_R1)
    assert bye["label"] == "Consolation bye" and bye["bye"] is True and bye["eliminated"] is True


def test_four_team_bracket_semifinal_then_final_and_third_place():
    four_r1 = [m("winners", 1, 1, 1, 4), m("winners", 2, 1, 2, 3), m("winners", 3, 2, None, None, p=1),
               m("winners", 4, 2, None, None, p=3)]
    assert ctx(2, bracket=four_r1)["label"] == "Playoff semifinal"
    fin = ctx(3, week=16, bracket=FOUR_R2)
    assert fin["label"] == "Playoff final" and fin["eliminated"] is False
    third = ctx(2, week=16, bracket=FOUR_R2)
    assert third["label"] == "3rd-place game" and third["eliminated"] is True and third["season_over"] is False


def test_champion_runner_up_and_placements():
    assert ctx(3, week=17, bracket=FOUR_DONE)["label"] == "Champion"
    ru = ctx(1, week=17, bracket=FOUR_DONE)
    assert ru["label"] == "Runner-up" and ru["eliminated"] is True and ru["season_over"] is True
    assert ctx(2, week=17, bracket=FOUR_DONE)["label"] == "Finished 3rd"
    assert ctx(4, week=17, bracket=FOUR_DONE)["label"] == "Finished 4th"


def test_out_of_a_complete_title_bracket_is_confirmed_by_membership():
    c = ctx(9, week=16, bracket=FOUR_DONE)               # 4 playoff teams, all 4 in the title bracket; 9 in neither
    assert c["label"] == "Missed the playoffs" and c["eliminated"] is True and c["source"] == "bracket"


def test_a_partial_title_bracket_never_eliminates_a_team_it_does_not_hold():
    partial = [m("winners", 1, 1, 1, 4)]                 # 2 of 4 playoff teams known
    c = ctx(3, bracket=partial)
    assert c["source"] == "standings" and c["label"] == "3rd of 10 · 4 playoff spots"
    assert c["eliminated"] is False and c["bracket_missing"] is True


@pytest.mark.parametrize("missing", [None, []])
def test_missing_bracket_data_falls_back_to_rank_and_never_says_eliminated(missing):
    c = ctx(5, bracket=missing)
    assert c["phase"] == "playoffs" and c["source"] == "standings"
    assert c["label"] == "5th of 10 · 4 playoff spots"
    assert c["eliminated"] is False and c["bracket_missing"] is True


# ------------------------------------------------------------------ the offseason, the trade deadline
@pytest.mark.parametrize("week,status", [(None, "in_season"), (None, "complete"), (1, "pre_draft"), (1, "drafting")])
def test_offseason(week, status):
    c = ctx(5, week=week, settings={**SETTINGS, "status": status}, bracket=FOUR_DONE)
    assert c["phase"] == "offseason" and c["label"] == "Offseason" and c["eliminated"] is False


@pytest.mark.parametrize("week,deadline,state,words", [
    (9, 11, "open", "Trade deadline: week 11"),
    (11, 11, "this_week", "Trade deadline this week (week 11)"),
    (12, 11, "closed", "Trade deadline passed (week 11)"),
    (12, 99, "none", "No trade deadline"),
])
def test_trade_deadline_open_and_closed(week, deadline, state, words):
    td = ctx(5, week=week, settings={**SETTINGS, "trade_deadline_week": deadline})["trade_deadline"]
    assert td["state"] == state and td["words"] == words


def test_no_deadline_setting_is_none():
    assert ctx(5, week=9, settings={**SETTINGS, "trade_deadline_week": None})["trade_deadline"] is None


def test_league_type_passes_through_and_an_odd_value_is_unknown():
    assert ctx(5, settings=SIX)["league_type"] == "dynasty"
    assert ctx(5, settings={**SETTINGS, "league_type": "best ball"})["league_type"] is None


# ------------------------------------------------------------------ the on-demand payload and the loader
def test_from_payload_reads_sleeper_settings_and_roster_records():
    league = {"status": "in_season", "settings": {"type": 2, "num_teams": 3, "playoff_teams": 2, "playoff_week_start": 15,
                                                  "trade_deadline": 11}}
    rosters = [{"roster_id": 1, "settings": {"wins": 3, "losses": 9, "fpts": 1000}},
               {"roster_id": 2, "settings": {"wins": 9, "losses": 3, "fpts": 1500}},
               {"roster_id": 3, "settings": {"wins": 6, "losses": 6, "fpts": 1200}}]
    c = WC.from_payload(1, 12, league, rosters)
    assert c["league_type"] == "dynasty" and c["label"] == "3rd of 3 · 2 playoff spots" and c["eliminated"] is False
    c = WC.from_payload(1, 15, league, rosters)              # the playoffs, no bracket read on this path
    assert c["bracket_missing"] is True and c["eliminated"] is False
    assert WC.from_payload(1, None, league, None)["phase"] == "offseason"
    assert WC.from_payload(1, 12, {"settings": {}}, rosters)["label"] is None      # a provider without the settings


def test_load_survives_a_missing_bracket_table(monkeypatch):
    def fake(sql, params):
        if "mart_league_playoff_bracket" in sql:
            raise RuntimeError('relation "analytics.mart_league_playoff_bracket" does not exist')
        if "dim_league_season" in sql:
            return pd.DataFrame([SETTINGS])
        return pd.DataFrame(standings(10))
    monkeypatch.setattr(WC, "query", fake)
    c = WC.load("L", 5, 15)
    assert c["label"] == "5th of 10 · 4 playoff spots" and c["bracket_missing"] is True and c["eliminated"] is False


def test_load_reads_the_bracket(monkeypatch):
    def fake(sql, params):
        if "mart_league_playoff_bracket" in sql:
            return pd.DataFrame(FOUR_R2)
        if "dim_league_season" in sql:
            return pd.DataFrame([SETTINGS])
        return pd.DataFrame(standings(10))
    monkeypatch.setattr(WC, "query", fake)
    c = WC.load("L", 2, 16)
    assert c["label"] == "3rd-place game" and c["source"] == "bracket" and c["eliminated"] is True


# ------------------------------------------------------------------ the dynasty row's taxi squad
@pytest.mark.parametrize("settings,want", [({"taxi_slots": 3}, 3), ({"taxi_slots": 0}, 0), ({}, None),
                                           ({"taxi_slots": "x"}, None)])
def test_taxi_slots(settings, want):
    assert DYA._taxi_slots({"settings": settings}) == want


# ------------------------------------------------------------------ the contexts the web's fixture e2e replays
TEN_R1 = [m("winners", 1, 1, 1, 4), m("winners", 2, 1, 2, 3), m("winners", 3, 2, None, None, p=1),
          m("winners", 4, 2, None, None, p=3),
          m("losers", 1, 1, 5, 10), m("losers", 2, 1, 6, 9), m("losers", 3, 1, 7, 8), m("losers", 4, 2, None, None, p=1)]


def test_record_e2e_contexts():
    """web/fixtures/mw2/contexts.json: one `context` per case, merged into a My Week answer by web/e2e/mw2."""
    import json
    from pathlib import Path

    from league_lab_api.settings import ROOT
    out = {
        "regular": ctx(5, week=12),
        "unknown": ctx(5, week=12, settings={**SETTINGS, "playoff_teams": None}),
        "consolation": ctx(5, bracket=TEN_R1),
        "missing": ctx(5, bracket=None),
        "semifinal": ctx(2, bracket=TEN_R1),
        "quarterfinal_dynasty": ctx(3, settings=SIX, st=standings(12), bracket=SIX_R1),
        "bye_dynasty": ctx(1, settings=SIX, st=standings(12), bracket=SIX_R1),
        "offseason_dynasty": ctx(5, week=None, settings=SIX, st=standings(12)),
        "offseason_redraft": ctx(5, week=None),
    }
    assert out["consolation"]["label"] == "Consolation" and out["consolation"]["eliminated"] is True
    assert out["semifinal"]["label"] == "Playoff semifinal"
    p = Path(ROOT) / "web" / "fixtures" / "mw2" / "contexts.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(out, indent=1, sort_keys=True) + "\n")
