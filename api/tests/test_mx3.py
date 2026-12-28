"""MX-3 (px1.0): the play log's six questions on hand-built rows of the evidence marts (no database; the routes run on a
fake ``query``). A play is one event however many defenders it credits, an uncharted sack is never "not flagged", a
rate without its sample is null and never 0, marts that are not built yet answer 200 with every section missing, and
nothing that decides reads any of it. docs/PLAY_EVIDENCE.md is the contract."""

from __future__ import annotations

import re
from datetime import date
from pathlib import Path

import pandas as pd
import pytest
from league_lab import play_evidence as P

from league_lab_api import play_evidence as API
from league_lab_api import ratelimit

ROOT = Path(__file__).resolve().parents[2]
A, B, C, QB, WR = "00-0000001", "00-0000002", "00-0000003", "00-0000010", "00-0000020"
GAME = "2026_16_DEN_KC"
EVENT = {"game_id", "play_id", "season", "week", "date", "offense", "defense", "qtr", "clock", "down", "ydstogo", "kind", "text",
         "defenders", "target", "qb", "outcome", "air_yards", "charted", "qb_fault"}
RUSH_ROW = {"key", "label", "dropbacks", "hit_or_sack_plays", "sack_plays", "rate_pct", "sack_pct"}
RUN_CELL = {"key", "attempts", "success_n", "success_pct", "stopped_n", "stopped_pct", "yards_per_carry"}
TABLE = {"status", "team", "games", "weeks", "dropbacks", "charted_dropbacks", "by_rushers", "by_blitz", "league"}
TRENCHES = {"version", "season", "week", "game_id", "offense", "defense", "research_only", "notice", "through", "charted_through",
            "pass_rush", "protection", "rushers", "run_direction", "definitions", "sources"}
COVERAGE = {"version", "season", "week", "defense", "research_only", "notice", "through", "charted_through", "deep", "receiver",
            "corners", "definitions", "sources"}
DEEP_NUMBERS = {"targets", "air_known", "deep_targets", "deep_rate_pct", "deep_completions", "deep_completion_pct", "deep_cpoe",
                "deep_cpoe_n", "explosive_completions", "explosive_per_game"}


# ------------------------------------------------------------------------------------------------------- rows
def _log(play: int, role: str, defender: str | None, slot: int = 1, **kw) -> dict:
    base = {"game_id": GAME, "play_id": play, "season": 2026, "season_type": "REG", "week": 16, "game_date": date(2026, 12, 20),
            "offense": "DEN", "defense": "KC", "qtr": 2, "clock": "08:14", "down": 3, "ydstogo": 7,
            "description": "(8:14) B.Nix sacked at DEN 31 for -8 yards.", "role": role, "slot": slot,
            "credit": 0.5 if role == "half_sack" else 1.0, "defender_id": defender,
            "defender_name": None if defender is None else f"Defender {defender[-1]}", "defender_position": "DE",
            "target_id": None, "target_name": None, "target_position": None, "qb_id": QB, "qb_name": "Bo Nix",
            "is_complete": False, "is_interception": False, "is_sack": role in ("sack", "half_sack"), "air_yards": None,
            "pass_location": None, "yards_gained": -8, "has_ftn": True, "n_pass_rushers": 4, "n_blitzers": 0,
            "qb_fault": "not_flagged" if role in ("sack", "half_sack") else "not_applicable", "is_contested_ball": None,
            "is_catchable_ball": None}
    return base | kw


def _throw(play: int, role: str, defender: str, **kw) -> dict:
    return _log(play, role, defender, is_sack=False, target_id=WR, target_name="Wes Wideout", target_position="WR", air_yards=14.0,
                pass_location="right", yards_gained=0, qb_fault="not_applicable", is_contested_ball=True,
                description="(2:01) B.Nix pass incomplete deep right to W.Wideout.", defender_position="CB", **kw)


def _rush(game: str, week: int, posteam: str, defteam: str, **kw) -> dict:
    base = {"game_id": game, "week": week, "posteam": posteam, "defteam": defteam, "dropbacks": 40, "sack_plays": 3, "qb_hit_plays": 6,
            "hit_or_sack_plays": 7, "charted_dropbacks": 38,
            "r3_dropbacks": 2, "r3_hit_or_sack_plays": 0, "r3_sack_plays": 0,
            "r4_dropbacks": 26, "r4_hit_or_sack_plays": 5, "r4_sack_plays": 2,
            "r5_dropbacks": 10, "r5_hit_or_sack_plays": 2, "r5_sack_plays": 1,
            "blitz_dropbacks": 11, "blitz_hit_or_sack_plays": 2, "blitz_sack_plays": 1,
            "no_blitz_dropbacks": 27, "no_blitz_hit_or_sack_plays": 5, "no_blitz_sack_plays": 2,
            "sacks_charted": 3, "sacks_qb_fault": 1, "sacks_uncharted": 0}
    return base | kw


def _season(n: int = 4) -> list[dict]:
    """``n`` weeks: DEN's offense against KC's defense each week (made up), and a second game for the league row."""
    rows = []
    for w in range(1, n + 1):
        rows.append(_rush(f"2026_{w:02d}_DEN_KC", w, "DEN", "KC"))
        rows.append(_rush(f"2026_{w:02d}_BUF_MIA", w, "BUF", "MIA", r4_dropbacks=30, r4_hit_or_sack_plays=3, charted_dropbacks=42,
                          dropbacks=44))
    return rows


def _run(game: str, week: int, posteam: str, defteam: str, direction: str, attempts: int, **kw) -> dict:
    base = {"game_id": game, "week": week, "posteam": posteam, "defteam": defteam, "direction": direction, "attempts": attempts,
            "epa_known": attempts, "epa_positive": attempts // 2, "yards_known": attempts, "stopped": attempts // 4,
            "yards": attempts * 4}
    return base | kw


def _pressure(g: str, week: int, **kw) -> dict:
    base = {"gsis_id": g, "game_id": f"2026_{week:02d}_DEN_KC", "week": week, "team": "KC", "opponent": "DEN",
            "player_name": f"Defender {g[-1]}", "position": "DE", "pfr_pressures": 4, "pfr_hurries": 2, "pfr_qb_hits": 1,
            "pfr_sacks": 1.0, "sack_credit": 1.0, "sack_plays": 1, "qb_hit_plays": 2, "defense_snaps": 51, "headshot_url": "https://x/h.png"}
    return base | kw


# ------------------------------------------------------------------------------------------------------- events
def test_two_half_sacks_are_one_event_and_one_sack_play():
    evs = P.events([_log(101, "half_sack", A, 1), _log(101, "half_sack", B, 2), _log(101, "qb_hit", A, 1, is_sack=True)])
    assert len(evs) == 1
    e = evs[0]
    assert set(e) == EVENT and e["kind"] == "sack" and e["outcome"] == "sack" and e["qb_fault"] == "not_flagged"
    assert [(d["gsis_id"], d["role"], d["credit"]) for d in e["defenders"]] == [(A, "half_sack", 0.5), (B, "half_sack", 0.5),
                                                                                (A, "qb_hit", 1.0)]
    assert all(set(d) == {"gsis_id", "name", "role", "credit"} for d in e["defenders"])
    assert sum(d["credit"] for d in e["defenders"] if d["role"] in ("sack", "half_sack")) == 1.0
    assert e["charted"] == {"rushers": 4, "blitzers": 0, "contested": None} and e["qb"] == {"gsis_id": QB, "name": "Bo Nix"}
    assert (e["date"], e["text"], e["target"]) == ("2026-12-20", "(8:14) B.Nix sacked at DEN 31 for -8 yards.", None)
    out = P.protection("DEN", _season(), evs)
    assert len(out["sacks"]) == 1                                       # one play, though two defenders hold credit


def test_a_defender_with_two_roles_on_a_play_is_one_event_of_kind_sack():
    evs = P.events([_log(7, "qb_hit", A, is_sack=True), _log(7, "sack", A)])
    assert len(evs) == 1 and evs[0]["kind"] == "sack"
    assert [(d["gsis_id"], d["role"]) for d in evs[0]["defenders"]] == [(A, "sack"), (A, "qb_hit")]
    hit = P.events([_log(8, "qb_hit", A, is_sack=False, qb_fault="not_applicable", target_id=WR, air_yards=6)])[0]
    assert (hit["kind"], hit["outcome"], hit["qb_fault"]) == ("qb_hit", "incomplete", None)       # the flag is for sacks only


def test_a_tipped_interception_is_one_event_with_both_players():
    rows = [_throw(55, "pass_defense", A, is_interception=True), _throw(55, "interception", B, is_interception=True)]
    evs = P.events(rows)
    assert len(evs) == 1
    e = evs[0]
    assert (e["kind"], e["outcome"], e["air_yards"], e["qb_fault"]) == ("interception", "intercepted", 14, None)
    assert [(d["gsis_id"], d["role"]) for d in e["defenders"]] == [(B, "interception"), (A, "pass_defense")]
    assert e["target"] == {"gsis_id": WR, "name": "Wes Wideout", "position": "WR"} and e["charted"]["contested"] is True
    both = P.shape_coverage(season=2026, week=17, defense="KC", receiver_id=WR, corner_ids=[A, B, C], log=rows,
                            names={A: "Al Tip", B: "Bo Pick"}, targets=88, target_games=14)
    assert (both["corners"][A]["pass_defense_plays"], both["corners"][A]["interception_plays"]) == (1, 0)
    assert (both["corners"][B]["pass_defense_plays"], both["corners"][B]["interception_plays"]) == (0, 1)
    assert both["corners"][C] == {"gsis_id": C, "name": None, "pass_defense_plays": 0, "interception_plays": 0, "events": []}
    assert both["receiver"]["disrupted"] == 1 and both["receiver"]["targets"] == 88 and both["receiver"]["status"] == "ready"
    assert set(both["receiver"]["events"][0]) == EVENT | {"vs_defense"} and both["receiver"]["events"][0]["vs_defense"] is True
    assert set(both["corners"][A]["events"][0]) == EVENT
    pd_only = P.events([_throw(56, "pass_defense", A)])[0]
    assert (pd_only["kind"], pd_only["outcome"]) == ("pass_defense", "incomplete")


def test_a_sack_nobody_was_credited_with_keeps_a_null_defender():
    e = P.events([_log(9, "sack", None)])[0]
    assert e["kind"] == "sack" and e["defenders"] == [{"gsis_id": None, "name": None, "role": "sack", "credit": 1.0}]


def test_an_uncharted_sack_is_uncharted_and_never_not_flagged():
    nan = float("nan")
    e = P.events([_log(11, "sack", A, has_ftn=False, n_pass_rushers=nan, n_blitzers=nan, qb_fault="uncharted")])[0]
    assert e["qb_fault"] == "uncharted" and e["charted"] is None
    # a mart that said otherwise without an FTN row would still read as uncharted
    assert P.events([_log(11, "sack", A, has_ftn=False, qb_fault="not_flagged")])[0]["qb_fault"] == "uncharted"
    rows = [_rush("2026_01_DEN_KC", 1, "DEN", "KC", sack_plays=4, sacks_charted=3, sacks_qb_fault=1, sacks_uncharted=1),
            _rush("2026_02_DEN_LV", 2, "DEN", "LV", sack_plays=2, sacks_charted=0, sacks_qb_fault=0, sacks_uncharted=2)]
    f = P.protection("DEN", rows, [])["qb_fault"]
    assert {k: f[k] for k in ("sacks", "charted", "qb_fault", "not_flagged", "uncharted")} == {
        "sacks": 6, "charted": 3, "qb_fault": 1, "not_flagged": 2, "uncharted": 3}
    assert f["charted"] + f["uncharted"] == f["sacks"] and f["qb_fault"] + f["not_flagged"] == f["charted"]
    assert set(f) == {"sacks", "charted", "qb_fault", "not_flagged", "uncharted", "league", "words", "limit"}
    assert set(f["league"]) == {"sacks", "charted", "qb_fault", "not_flagged", "uncharted"}


def test_events_are_newest_first_and_capped():
    rows = [_log(i, "sack", A, week=1 + i % 15, game_id=f"2026_{1 + i % 15:02d}_DEN_KC") for i in range(1, 71)]
    evs = P.events(rows)
    assert [e["week"] for e in evs] == sorted((e["week"] for e in evs), reverse=True) and len(evs) == 70
    out = P.shape_trenches(season=2026, week=17, game_id=GAME, offense="DEN", defense="KC", rush=_season(), log=rows)
    assert len(out["protection"]["sacks"]) == P.MAX_SACKS == 40 and len(out["rushers"]["events"]) == P.MAX_RUSH_EVENTS == 60
    assert out["protection"]["sacks"][0]["week"] == 15


def test_no_output_names_a_blocker_or_assigns_a_receiver_to_a_defender():
    assert set(P.EVENT_KEYS) == EVENT
    out = P.shape_trenches(season=2026, week=17, game_id=GAME, offense="DEN", defense="KC", rush=_season(),
                           log=[_log(1, "sack", A), _throw(2, "pass_defense", B)], pressure=[_pressure(A, 1)])
    def keys(x):
        if isinstance(x, dict):
            return set(x) | {k for v in x.values() for k in keys(v)}
        return {k for v in x for k in keys(v)} if isinstance(x, list) else set()

    cov = P.shape_coverage(season=2026, week=17, defense="KC", receiver_id=WR, corner_ids=[B], log=[_throw(2, "pass_defense", B)], targets=9)
    named = {k for k in keys(out) | keys(cov) if not k.startswith("00-")}
    for word in ("block", "beat", "allowed_by", "responsib", "fault_player", "lineman", "tackle_id", "cover", "assign", "shadow", "matched"):
        assert not [k for k in named if word in k and k not in ("charted_dropbacks",)], word
    assert all(set(e) == EVENT for e in (*out["protection"]["sacks"], *out["rushers"]["events"], *cov["corners"][B]["events"]))
    assert all(set(e) == EVENT | {"vs_defense"} for e in cov["receiver"]["events"]) and cov["receiver"]["events"]
    words = " ".join((*P.LIMITS.values(), *(d["words"] for d in (*P.DEFINITIONS_TRENCHES, *P.DEFINITIONS_COVERAGE)))).lower()
    assert "not shown as the man covering" in words and "it grades no lineman" in words and "not the line's" in words
    for word in ("start him", "sit him", "bench", "because of", "shadow"):
        assert word not in words


# ------------------------------------------------------------------------------------------------------- rates
def test_the_rush_table_is_sums_first_in_the_contracts_order():
    out = P.pass_rush("KC", _season())
    assert set(out) == TABLE | {"words", "limit"} and out["status"] == "ready"
    assert (out["games"], out["weeks"], out["dropbacks"], out["charted_dropbacks"]) == (4, [1, 2, 3, 4], 160, 152)
    assert [r["key"] for r in out["by_rushers"]] == ["four", "five_plus", "three_or_fewer"]
    assert [r["key"] for r in out["by_blitz"]] == ["blitz", "no_blitz"]
    four = out["by_rushers"][0]
    assert set(four) == RUSH_ROW
    assert four == {"key": "four", "label": "Four rushers", "dropbacks": 104, "hit_or_sack_plays": 20, "sack_plays": 8,
                    "rate_pct": 19.2, "sack_pct": 7.7}
    lg = out["league"]
    assert set(lg) == {"by_rushers", "by_blitz", "dropbacks", "charted_dropbacks"}
    assert lg["by_rushers"][0]["dropbacks"] == 224 and lg["by_rushers"][0]["rate_pct"] == 14.3        # 32 of 224: both teams
    assert out["words"] == ("KC hit or sacked the quarterback on 19.2% of 104 charted dropbacks with four rushers; "
                            "the league did on 14.3%.")
    assert out["limit"] == P.LIMITS["pass_rush"]


def test_zero_dropbacks_and_a_sample_under_the_minimum_are_null_never_zero():
    out = P.pass_rush("KC", _season())
    three = out["by_rushers"][2]                                        # 8 dropbacks with three or fewer: under 20
    assert (three["dropbacks"], three["hit_or_sack_plays"], three["rate_pct"], three["sack_pct"]) == (8, 0, None, None)
    zero = P.rush_row("four", "Four rushers", "r4", [_rush("g", 1, "DEN", "KC", r4_dropbacks=0, r4_hit_or_sack_plays=0, r4_sack_plays=0)])
    assert (zero["dropbacks"], zero["rate_pct"], zero["sack_pct"]) == (0, None, None)
    assert P.rush_row("four", "Four rushers", "r4", [{"r4_dropbacks": 19, "r4_hit_or_sack_plays": 19, "r4_sack_plays": 1}])["rate_pct"] is None
    assert P.rush_row("four", "Four rushers", "r4", [{"r4_dropbacks": 20, "r4_hit_or_sack_plays": 5, "r4_sack_plays": 1}])["rate_pct"] == 25.0
    unknown = P.rush_row("four", "Four rushers", "r4", [{"r4_dropbacks": None, "r4_hit_or_sack_plays": float("nan")}])
    assert (unknown["dropbacks"], unknown["hit_or_sack_plays"], unknown["rate_pct"]) == (None, None, None)
    assert P.pct(0, 0) is None and P.pct(3, 0) is None and P.pct(0, 25) == 0.0 and P.total([], "x") is None


def test_a_thin_window_shows_its_numbers_without_a_sentence_and_no_games_is_missing():
    thin = P.pass_rush("KC", _season(2))
    assert thin["status"] == "thin" and thin["words"] is None and thin["games"] == 2 and thin["by_rushers"][0]["rate_pct"] == 19.2
    none = P.pass_rush("SEA", _season())
    assert none["status"] == "missing" and none["games"] == 0 and none["weeks"] == [] and none["dropbacks"] is None
    assert none["by_rushers"][0]["rate_pct"] is None and none["league"]["dropbacks"] == 336
    prot = P.protection("DEN", _season(2), [])
    assert prot["status"] == "thin" and prot["qb_fault"]["words"] is None
    assert set(prot) == TABLE | {"qb_fault", "sacks", "limit"}


def test_the_qb_fault_sentence_states_counts_only():
    f = P.protection("DEN", _season(), [])["qb_fault"]
    assert f["words"] == ("The charting flagged 4 of DEN's 12 charted sacks as the quarterback's own. "
                          "Across the league it flagged 33.3% of charted sacks.")
    assert f["limit"] == "Only charted sacks carry the flag. A sack without it is not the line's: nobody published whose it was."


# ------------------------------------------------------------------------------------------------------- rushers
def test_rushers_keep_unknown_apart_from_zero_and_order_by_pressures_then_credits():
    nan = float("nan")
    rows = [_pressure(A, 1), _pressure(A, 2, pfr_pressures=6, pfr_sacks=0.5, sack_credit=0.5, opponent="LV", game_id="2026_02_KC_LV"),
            _pressure(B, 1, pfr_pressures=nan, pfr_hurries=nan, pfr_qb_hits=nan, pfr_sacks=nan, sack_credit=2.0, defense_snaps=nan),
            _pressure(C, 1, pfr_pressures=0, pfr_hurries=0, pfr_qb_hits=0, pfr_sacks=0, sack_credit=0, qb_hit_plays=0),
            _pressure("00-0000004", 1, team="DEN", pfr_pressures=30)]                  # another team's: never in KC's rows
    out = P.rushers("KC", _season(), rows, [])
    assert set(out) == {"status", "team", "games", "weeks", "team_sack_plays", "team_hit_or_sack_plays", "rows", "events", "limit"}
    assert (out["team_sack_plays"], out["team_hit_or_sack_plays"], out["games"]) == (12, 28, 4)     # the team's own plays
    assert [r["gsis_id"] for r in out["rows"]] == [A, B]                               # C has no figure; B's are unknown: last
    a, b = out["rows"]
    assert set(a) == {"gsis_id", "name", "headshot_url", "position", "games", "pressures", "hurries", "qb_hits", "sacks", "sack_credit",
                      "qb_hit_plays", "by_game", "pfr_games"}
    assert (a["pressures"], a["sacks"], a["sack_credit"], a["qb_hit_plays"], a["games"]) == (10, 1.5, 1.5, 4, 2)     # halves stay halves
    assert set(a["by_game"][0]) == {"week", "opponent", "pressures", "hurries", "qb_hits", "sacks", "sack_credit", "qb_hit_plays", "snaps"}
    assert [(g["week"], g["opponent"], g["sack_credit"]) for g in a["by_game"]] == [(1, "DEN", 1.0), (2, "LV", 0.5)]
    assert (b["pressures"], b["hurries"], b["sack_credit"], b["by_game"][0]["snaps"]) == (None, None, 2.0, None)
    many = [_pressure(f"00-00001{i:02d}", 1, pfr_pressures=i) for i in range(1, 20)]
    top = P.rusher_rows(many)
    assert len(top) == 12 and [r["pressures"] for r in top] == list(range(19, 7, -1))


# ------------------------------------------------------------------------------------------------------- run direction
def test_run_cells_exist_for_every_direction_and_unknown_is_only_unlocated():
    rows = [_run("g1", 1, "DEN", "KC", "left_end", 6), _run("g2", 2, "DEN", "LV", "left_end", 4, epa_positive=3),
            _run("g1", 1, "DEN", "KC", "middle", 3), _run("g1", 1, "DEN", "KC", "unknown", 2),
            _run("g3", 3, "DEN", "LAC", "right_tackle", 5, epa_known=4, epa_positive=2, yards=31),
            _run("g4", 1, "BUF", "MIA", "left_end", 10), _run("g4", 1, "BUF", "MIA", "unknown", 1)]
    backs = [{"gsis_id": A, "name": "Ray Back", "headshot_url": None, "direction": "left_end", **{k: v for k, v in _run("", 0, "", "", "", 8).items()
                                                                                              if k not in ("game_id", "week", "posteam", "defteam", "direction")}},
             {"gsis_id": A, "name": "Ray Back", "headshot_url": None, "direction": "unknown", "attempts": 2, "epa_known": 2, "epa_positive": 1,
              "yards_known": 2, "stopped": 0, "yards": 9},
             {"gsis_id": B, "name": "Full Back", "headshot_url": None, "direction": "middle", "attempts": 1, "epa_known": 1, "epa_positive": 1,
              "yards_known": 1, "stopped": 0, "yards": 2}]
    out = P.run_direction("DEN", "KC", rows, backs)
    assert set(out) == {"status", "games", "directions", "backs", "offense", "defense", "league", "unlocated", "limit"}
    keys = ["left_end", "left_tackle", "left_guard", "middle", "right_guard", "right_tackle", "right_end"]
    assert [d["key"] for d in out["directions"]] == keys and out["directions"][0] == {"key": "left_end", "label": "Left end"}
    for side in (out["offense"], out["defense"], out["league"], *out["backs"]):
        assert [c["key"] for c in side["cells"]] == keys and all(set(c) == RUN_CELL for c in side["cells"])
    off = {c["key"]: c for c in out["offense"]["cells"]}
    assert off["left_end"] == {"key": "left_end", "attempts": 10, "success_n": 6, "success_pct": 60.0, "stopped_n": 2,
                               "stopped_pct": 20.0, "yards_per_carry": 4.0}                       # sums of two games, then the ratio
    assert off["left_guard"] == {"key": "left_guard", "attempts": 0, "success_n": 0, "success_pct": None, "stopped_n": 0,
                                 "stopped_pct": None, "yards_per_carry": None}
    assert (off["middle"]["attempts"], off["middle"]["success_n"], off["middle"]["success_pct"], off["middle"]["yards_per_carry"]) == (3, 1, None, None)
    assert (off["right_tackle"]["success_pct"], off["right_tackle"]["stopped_pct"], off["right_tackle"]["yards_per_carry"]) == (None, 20.0, 6.2)
    assert out["offense"]["attempts"] == 20 and sum(c["attempts"] for c in out["offense"]["cells"]) == 18
    assert out["unlocated"] == {"offense": 2, "defense": 2} and out["games"] == {"offense": 3, "defense": 1}
    assert out["defense"]["attempts"] == 11 and out["league"]["attempts"] == 31 and out["status"] == "thin"
    assert [(b["gsis_id"], b["attempts"]) for b in out["backs"]] == [(A, 10), (B, 1)]
    assert set(out["backs"][0]) == {"gsis_id", "name", "headshot_url", "attempts", "cells"}
    assert sum(c["attempts"] for c in out["backs"][0]["cells"]) == 8
    assert out["limit"].endswith("It grades no lineman.")
    five = [{"gsis_id": f"00-000010{i}", "name": f"B{i}", "headshot_url": None, "direction": "middle", "attempts": i, "epa_known": i,
             "epa_positive": 0, "yards_known": i, "stopped": 0, "yards": i} for i in range(1, 7)]
    assert [b["attempts"] for b in P.backs(five)] == [6, 5, 4, 3]
    assert P.run_cell("middle", [{"attempts": 6, "epa_known": 0, "epa_positive": None, "yards_known": 6, "stopped": 1, "yards": 20}])[
        "success_n"] is None                                               # six runs, none with a known EPA: unknown, not 0


# ------------------------------------------------------------------------------------------------------- coverage
def _deep(game: str, week: int, defteam: str, loc: str, **kw) -> dict:
    base = {"game_id": game, "week": week, "defteam": defteam, "pass_location": loc, "targets": 12, "air_known": 12, "deep_targets": 2,
            "deep_completions": 1, "deep_cpoe_sum": 9.0, "deep_cpoe_n": 2, "completions": 8, "explosive_completions": 1}
    return base | kw


def test_the_deep_ball_is_team_sums_with_nulls_under_the_minimum():
    rows = [_deep(f"g{w}", w, "KC", loc) for w in range(1, 5) for loc in ("left", "middle", "right")]
    rows += [_deep(f"g{w}", w, "KC", "unknown", targets=1, air_known=0, deep_targets=0, deep_completions=0, deep_cpoe_sum=None,
                   deep_cpoe_n=0, explosive_completions=0) for w in range(1, 5)]
    rows += [_deep(f"h{w}", w, "MIA", "left", deep_targets=6, deep_completions=1, deep_cpoe_sum=-30.0, deep_cpoe_n=6) for w in range(1, 5)]
    out = P.deep("KC", rows)
    assert set(out) == {"status", "team", "games", "weeks", "by_direction", "league", "words", "limit"} | DEEP_NUMBERS
    assert set(out["league"]) == DEEP_NUMBERS
    assert (out["targets"], out["air_known"], out["deep_targets"], out["deep_completions"]) == (148, 144, 24, 12)
    assert (out["deep_rate_pct"], out["deep_completion_pct"], out["deep_cpoe"], out["deep_cpoe_n"]) == (16.7, 50.0, 4.5, 24)
    assert (out["explosive_completions"], out["explosive_per_game"], out["games"]) == (12, 3.0, 4)
    assert [d["key"] for d in out["by_direction"]] == ["left", "middle", "right"]
    assert out["by_direction"][0] == {"key": "left", "label": "Left", "deep_targets": 8, "deep_completions": 4, "explosive_completions": 4}
    assert out["league"]["deep_completion_pct"] == 33.3 and out["league"]["explosive_per_game"] == 2.0       # 16 over 8 team-games
    assert out["words"] == "KC allowed 12 completions on 24 throws of 20 or more air yards (50.0%); the league allowed 33.3%."
    few = P.deep("KC", rows[:3])
    assert (few["status"], few["deep_targets"], few["deep_completion_pct"], few["deep_cpoe"], few["words"]) == ("thin", 6, None, None, None)
    assert P.deep("SEA", rows)["status"] == "missing" and P.deep("SEA", rows)["explosive_per_game"] is None


def test_the_receiver_block_is_null_without_a_receiver_and_corners_are_capped():
    out = P.shape_coverage(season=2026, week=17, defense="KC")
    assert set(out) == COVERAGE and out["receiver"] is None and out["corners"] == {} and out["notice"] is None
    assert P.corner_ids("00-1, 00-2,,00-1," + ",".join(f"00-9{i}" for i in range(12))) == ["00-1", "00-2", *(f"00-9{i}" for i in range(6))]
    assert P.corner_ids(None) == [] and P.corner_ids("x" * 21) == []
    other = _throw(60, "pass_defense", C, defense="LV", game_id="2026_03_DEN_LV", week=3)
    rec = P.shape_coverage(season=2026, week=17, defense="KC", receiver_id=WR, log=[_throw(61, "pass_defense", A), other],
                           names={WR: "Wes Wideout"}, targets=40, target_games=2)["receiver"]
    assert set(rec) == {"status", "gsis_id", "name", "targets", "disrupted", "events", "limit"}
    assert (rec["status"], rec["name"], rec["targets"], rec["disrupted"]) == ("thin", "Wes Wideout", 40, 2)
    assert [(e["week"], e["vs_defense"]) for e in rec["events"]] == [(16, True), (3, False)]
    assert rec["limit"].startswith("The credited defender may have tipped the ball or arrived in help")
    unknown = P.shape_coverage(season=2026, week=17, defense="KC", receiver_id=WR, log=[], targets=None)["receiver"]
    assert (unknown["status"], unknown["targets"], unknown["disrupted"]) == ("missing", None, None)


def test_through_is_the_newest_week_with_plays_and_charted_through_the_newest_charted():
    cov = [{"season": 2026, "week": w, "dropbacks": 1100, "dropbacks_ftn": 1100 if w < 15 else 0} for w in range(1, 17)]
    cov.append({"season": 2026, "week": 17, "dropbacks": 0, "dropbacks_ftn": None})
    out = P.shape_trenches(season=2026, week=18, game_id=GAME, offense="DEN", defense="KC", coverage=cov)
    assert out["through"] == {"season": 2026, "week": 16} and out["charted_through"] == {"season": 2026, "week": 14}
    assert P.through([], 2026) == (None, None)


def test_the_limit_lines_are_the_contracts():
    doc = (ROOT / "docs" / "PLAY_EVIDENCE.md").read_text()
    table = dict(re.findall(r"^\| ([^|]+?) \| ([^|]+?) \|$", doc.split("## The limits, printed with each output")[1], flags=re.M))
    assert {"pass_rush": table["Pass rush by rushers"], "rushers": table["Rushers"], "qb_fault": table["QB fault"],
            "run_direction": table["Run direction"], "disrupted": table["Disrupted targets"], "deep": table["Deep ball"]} == P.LIMITS
    assert P.METHOD == "px1.0" and re.search(r'"version": "px1\.0"', doc)
    providers = " ".join(s["provider"] for s in P.SOURCES)
    assert "FTN Data via nflverse (CC BY-SA 4.0)" in providers and "Pro-Football-Reference via nflverse" in providers
    assert all(set(s) == {"key", "label", "provider", "note"} for s in P.SOURCES)
    assert all(set(d) == {"term", "words"} for d in (*P.DEFINITIONS_TRENCHES, *P.DEFINITIONS_COVERAGE))


# ------------------------------------------------------------------------------------------------------- the routes
class Fake:
    """``db.query`` on hand-built frames: the marts by name, and every read counted."""

    def __init__(self, built: bool = True, **frames):
        self.built, self.frames, self.calls = built, frames, []

    def __call__(self, sql, params=None, **_k):
        self.calls.append((sql, params))
        if "information_schema.tables" in sql:
            return pd.DataFrame({"table_name": list(P.MARTS) if self.built else []})
        if "analytics.dim_game where game_id" in sql:
            hit = params[0] == GAME
            return pd.DataFrame([{"season": 2026, "week": 16, "home_team": "KC", "away_team": "DEN"}] if hit else [])
        if "max(kickoff_at)" in sql:                                    # audit.decision_week: every week has kicked off
            return pd.DataFrame([{"week": w, "last": pd.Timestamp("2026-09-01", tz="UTC")} for w in range(1, 19)])
        if "from analytics.dim_game" in sql:
            return pd.DataFrame([{"season": 2026, "last_week": 18}])
        assert self.built, f"a mart was read before its first build: {sql}"
        for name, rows in self.frames.items():
            if f"analytics.{name}" in sql:
                return pd.DataFrame(rows)
        return pd.DataFrame()


@pytest.fixture
def fake(monkeypatch):
    def install(**kw) -> Fake:
        f = Fake(**kw)
        monkeypatch.setattr(API, "query", f)
        monkeypatch.setattr(API, "missing_relations", lambda names: [] if f.built else list(names))
        API.clear()
        return f
    yield install
    API.clear()


def _sections(out: dict) -> list[dict]:
    return [out[k] for k in ("pass_rush", "protection", "rushers", "run_direction") if k in out] + [out[k] for k in ("deep",) if k in out]


def test_marts_that_are_not_built_yet_answer_200_with_every_section_missing(client, fake):
    f = fake(built=False)
    r = client.get(f"/api/matchups/evidence/trenches/{GAME}", params={"offense": "DEN"})
    assert r.status_code == 200
    out = r.json()
    assert set(out) == TRENCHES and out["notice"] == P.NOTICE and (out["offense"], out["defense"]) == ("DEN", "KC")
    assert [s["status"] for s in _sections(out)] == ["missing"] * 4 and out["through"] is None and out["charted_through"] is None
    assert out["protection"]["sacks"] == [] and out["rushers"]["rows"] == [] and out["run_direction"]["backs"] == []
    assert out["pass_rush"]["dropbacks"] is None and out["protection"]["qb_fault"]["sacks"] is None
    assert [c["attempts"] for c in out["run_direction"]["offense"]["cells"]] == [0] * 7 and out["run_direction"]["offense"]["attempts"] is None
    assert out["run_direction"]["unlocated"] == {"offense": None, "defense": None}
    r = client.get("/api/matchups/evidence/coverage", params={"season": 2026, "week": 17, "defense": "KC", "receiver": WR, "corners": f"{A},{B}"})
    assert r.status_code == 200
    out = r.json()
    assert set(out) == COVERAGE and out["notice"] == P.NOTICE and out["deep"]["status"] == "missing"
    assert out["receiver"]["status"] == "missing" and out["receiver"]["targets"] is None and out["receiver"]["disrupted"] is None
    assert out["corners"] == {g: {"gsis_id": g, "name": None, "pass_defense_plays": None, "interception_plays": None, "events": []}
                              for g in (A, B)}                              # unknown, never a made-up 0
    assert not [sql for sql, _p in f.calls if any(f"analytics.{m}" in sql for m in P.MARTS)]


def test_the_trenches_route_on_built_marts_reads_each_mart_once(client, fake):
    f = fake(mart_pass_rush_game=_season(), mart_play_evidence_coverage=[{"season": 2026, "week": 4, "dropbacks": 900, "dropbacks_ftn": 0}],
             mart_defender_play_log=[_log(1, "half_sack", A, 1, week=4), _log(1, "half_sack", B, 2, week=4)],
             mart_defender_pressure_game=[_pressure(A, 4)])
    r = client.get(f"/api/matchups/evidence/trenches/{GAME}", params={"offense": "den"})
    assert r.status_code == 200
    out = r.json()
    assert set(out) == TRENCHES and out["notice"] is None and out["version"] == "px1.0" and out["research_only"] is True
    assert (out["season"], out["week"], out["offense"], out["defense"]) == (2026, 16, "DEN", "KC")
    assert out["through"] == {"season": 2026, "week": 4} and out["charted_through"] is None
    assert out["pass_rush"]["team"] == "KC" and out["protection"]["team"] == "DEN" and out["rushers"]["team"] == "KC"
    assert len(out["protection"]["sacks"]) == 1 and len(out["rushers"]["events"]) == 1 and set(out["rushers"]["events"][0]) == EVENT
    reads = [sql for sql, _p in f.calls if "analytics.mart_" in sql]
    assert len(reads) == 6 and all(p[:2] == (2026, 16) for sql, p in f.calls if "analytics.mart_" in sql)       # week < 16: no lookahead
    assert all("week < %s" in sql and "season_type = 'REG'" in sql for sql in reads)
    n = len(f.calls)
    assert client.get(f"/api/matchups/evidence/trenches/{GAME}", params={"offense": "DEN"}).json() == out
    assert not [sql for sql, _p in f.calls[n:] if "analytics.mart_" in sql]                                       # kept


def test_an_unknown_game_is_404_and_a_team_not_in_it_is_400(client, fake):
    for built in (True, False):
        fake(built=built)
        assert client.get("/api/matchups/evidence/trenches/2026_16_XX_YY", params={"offense": "DEN"}).status_code == 404
        assert client.get(f"/api/matchups/evidence/trenches/{GAME}", params={"offense": "BUF"}).status_code == 400
        assert client.get(f"/api/matchups/evidence/trenches/{GAME}").status_code == 422
        assert client.get("/api/matchups/evidence/coverage", params={"defense": "XYZ"}).status_code == 400
        assert client.get("/api/matchups/evidence/coverage").status_code == 422


def test_the_coverage_route_reads_named_players_in_one_batch_by_id(client, fake):
    f = fake(mart_defender_play_log=[_throw(5, "pass_defense", A)], dim_player=[{"gsis_id": A, "player_name": "Al Tip"}],
             fct_player_game=[{"games": 12, "targets": 96}])
    ids = ",".join([A, B, *(f"00-00009{i:02d}" for i in range(10))])
    out = client.get("/api/matchups/evidence/coverage", params={"season": 2026, "week": 17, "defense": "kc", "receiver": WR,
                                                                "corners": ids}).json()
    assert set(out) == COVERAGE and out["defense"] == "KC" and len(out["corners"]) == 8 and list(out["corners"])[:2] == [A, B]
    assert out["corners"][A]["name"] == "Al Tip" and out["corners"][A]["pass_defense_plays"] == 1 and out["corners"][B]["pass_defense_plays"] == 0
    assert (out["receiver"]["targets"], out["receiver"]["disrupted"], out["receiver"]["status"]) == (96, 1, "ready")
    logs = [(sql, p) for sql, p in f.calls if "mart_defender_play_log" in sql]
    assert len(logs) == 1 and logs[0][1][5] == list(out["corners"]) and logs[0][1][6] == WR                 # one read for all nine
    assert len([1 for sql, _p in f.calls if "analytics.mart_" in sql or "fct_player_game" in sql or "dim_player" in sql]) == 5
    bare = client.get("/api/matchups/evidence/coverage", params={"defense": "KC"}).json()
    assert bare["receiver"] is None and bare["corners"] == {} and (bare["season"], bare["week"]) == (2026, 19)    # the season is over: all of it


def test_the_routes_are_research_traffic():
    for path in (f"/api/matchups/evidence/trenches/{GAME}", "/api/matchups/evidence/coverage"):
        assert ratelimit.bucket_for("GET", path) == "research"


# ------------------------------------------------------------------------------------------------------- research only
def test_no_projection_and_no_decision_reads_it():
    """The module and its marts are named by the two files that are the feature, and by nothing else in the code."""
    words = re.compile(r"\b(" + "|".join(("play_evidence", *P.MARTS)) + r")\b")
    mine = {"play_evidence.py"}
    readers = {str(p.relative_to(ROOT)) for d in ("src/league_lab", "api/league_lab_api", "app", "scripts") for p in (ROOT / d).rglob("*.py")
               if p.name not in mine and words.search(p.read_text())}
    assert readers == {"api/league_lab_api/main.py"}                       # where the router is registered
    main = (ROOT / "api/league_lab_api/main.py").read_text()
    assert [ln.strip() for ln in main.splitlines() if "play_evidence" in ln and not ln.lstrip().startswith("#")] == [
        "from . import play_evidence as play_evidence_mod  # noqa: E402 - the block stays self-contained",
        "app.include_router(play_evidence_mod.router, dependencies=[Depends(require_auth)])"]
    for mod in (ROOT / "src/league_lab/play_evidence.py", ROOT / "api/league_lab_api/play_evidence.py"):
        text = mod.read_text()
        for name in ("projection", "lineup", "anyleague", "decisions", "myweek", "rankings", "matchup_board"):
            assert not re.search(rf"^\s*(from|import) .*\b{name}\b", text, flags=re.M), (mod.name, name)


# ---- the review's fixes (2026-12-28)
def test_pfr_totals_say_how_many_games_they_cover():
    rows = [{"gsis_id": "A", "game_id": "g1", "week": 1, "player_name": "A", "pfr_pressures": 4, "pfr_hurries": 2, "pfr_qb_hits": 1,
             "pfr_sacks": 1.0, "sack_credit": 1.0, "qb_hit_plays": 1},
            {"gsis_id": "A", "game_id": "g2", "week": 2, "player_name": "A", "pfr_pressures": None, "pfr_hurries": None, "pfr_qb_hits": None,
             "pfr_sacks": None, "sack_credit": 2.0, "qb_hit_plays": 2}]
    (r,) = P.rusher_rows(rows)
    assert (r["games"], r["pfr_games"], r["pressures"], r["sacks"], r["sack_credit"]) == (2, 1, 4, 1.0, 3.0)
    assert r["by_game"][1]["pressures"] is None            # the uncharted game stays unknown, never 0


def test_the_limit_does_not_claim_separate_splits_when_the_blitz_row_is_the_five_plus_row():
    def side(five, blitz):
        return {"league": {"by_rushers": [{"key": "four", "dropbacks": 900}, {"key": "five_plus", "dropbacks": five}],
                           "by_blitz": [{"key": "blitz", "dropbacks": blitz}, {"key": "no_blitz", "dropbacks": 900}]}}
    assert P.rush_limit(side(5204, 5197)) == P.BLITZ_IS_FIVE
    assert P.rush_limit(side(5306, 5820)) == P.LIMITS["pass_rush"]
    assert P.rush_limit({"league": {"by_rushers": [], "by_blitz": []}}) == P.LIMITS["pass_rush"]
    assert "still send four" not in P.BLITZ_IS_FIVE and "counts once" in P.BLITZ_IS_FIVE
