"""rm1.0 (Build B, Run matchup): the provisional call over team units — no database (league_lab.run_matchup).

The SQL side (eligible carries, the paired game summaries, the as-of windows) is tested by dbt unit tests in
dbt/models/marts/nfl/run_matchup.yml and the singular tests assert_rb_run_*; the real-data reconciliation is in
docs/STATUS.md § "Build B".
"""

from __future__ import annotations

import ast
import copy
import json
from pathlib import Path

import pytest

from league_lab import run_matchup as RM

ROOT = Path(__file__).resolve().parents[1]


# ------------------------------------------------------------------------------------------------ synthetic units
def unit(team: str, side: str, *, games=6, carries=150, stuffs=27, ybc=330.0, pfr_carries=None, coverage=1.0,
         missing_pbp=0, window="last6", league=(6000, 1050, 12000.0, 5900)) -> dict:
    """One row shaped like analytics.mart_rb_run_unit_window (made-up numbers)."""
    pc = carries if pfr_carries is None else pfr_carries
    lc, ls, lybc, lpc = league
    return {"season": 2026, "target_week": 10, "team": team, "side": side, "window_key": window, "games": games,
            "games_missing_pbp": missing_pbp, "games_missing_pfr": 0, "first_week": 3, "last_week": 9,
            "last_game_id": f"2026_09_{team}_X", "last_game_date": "2026-11-02", "carries": carries, "stuffs": stuffs,
            "epa_carries": carries, "successes": carries // 3, "short_yardage_att": 12, "short_yardage_conv": 8,
            "inside_carries": carries // 2, "inside_stuffs": stuffs // 2, "outside_carries": carries // 3,
            "outside_stuffs": stuffs // 3, "covered_carries": int(carries * coverage) if coverage is not None else 0,
            "pfr_carries": pc if coverage else None, "pfr_ybc": ybc if coverage else None,
            "pfr_coverage": coverage, "pfr_carry_mismatch_player_games": 0,
            "league_carries": lc, "league_stuffs": ls, "league_epa_carries": lc, "league_successes": lc // 3,
            "league_short_yardage_att": 400, "league_short_yardage_conv": 260, "league_pfr_carries": lpc,
            "league_pfr_ybc": lybc}


TEAMS = [f"T{i:02d}" for i in range(32)]


def league_units(n=32, **kw) -> list[dict]:
    """n teams per side, spread evenly: team i gets ybc rising with i and stuffs falling with i (team 31 friendliest)."""
    out = []
    for i, t in enumerate(TEAMS[:n]):
        for side in RM.SIDES:
            out.append(unit(t, side, ybc=240.0 + 6.0 * i, stuffs=40 - i, **kw))
    return out


def matchup_row(off: dict, de: dict) -> dict:
    """A row shaped like analytics.mart_rb_run_matchup from two unit rows."""
    row = {"season": 2026, "target_week": 10, "game_id": f"2026_10_{de['team']}_{off['team']}", "offense": off["team"],
           "defense": de["team"], "window_key": off["window_key"], "cutoff": "2026-11-06T01:15:00+00:00",
           "pbp_loaded_at": "2026-11-04T06:00:00+00:00", "pfr_loaded_at": "2026-11-04T06:00:00+00:00",
           "pfr_last_week": 9}
    for k, v in off.items():
        if not k.startswith("league_") and k not in ("team", "side", "season", "target_week", "window_key"):
            row["off_" + k] = v
    for k, v in de.items():
        if not k.startswith("league_") and k not in ("team", "side", "season", "target_week", "window_key"):
            row["def_" + k] = v
    row.update({k: v for k, v in off.items() if k.startswith("league_")})
    return row


def by(units, team, side):
    return next(u for u in units if u["team"] == team and u["side"] == side)


# ------------------------------------------------------------------------------------------------ numbers
def test_ratio_keeps_unknown_apart_from_zero():
    assert RM.ratio(0, 10) == 0.0                  # a real zero
    assert RM.ratio(3, 0) is None                  # zero denominator -> unknown
    assert RM.ratio(None, 10) is None and RM.ratio(3, None) is None and RM.ratio(float("nan"), 4) is None


def test_shrink_pulls_toward_the_league_with_50_carries():
    assert RM.shrink(30, 10, 2.0) == pytest.approx((30 + 50 * 2.0) / 60)
    assert RM.shrink(0, 0, 0.17) == pytest.approx(0.17)          # no carries: the league rate
    assert RM.shrink(None, 10, 2.0) is None and RM.shrink(3, 10, None) is None


def test_tied_values_share_one_percentile():
    vals = [1.0, 2.0, 2.0, 3.0]
    assert RM.percentile(2.0, vals) == RM.percentile(2.0, vals) == pytest.approx((1 + 0.5) / 3)
    assert RM.percentile(1.0, vals) == 0.0 and RM.percentile(3.0, vals) == 1.0
    assert RM.percentile(5.0, [5.0]) is None


def test_thirds_use_unrounded_values():
    assert RM.third(2 / 3) == "friendly" and RM.third(2 / 3 - 1e-12) == "middle"
    assert RM.third(1 / 3) == "tough" and RM.third(1 / 3 + 1e-12) == "middle"


@pytest.mark.parametrize(("a", "b", "lean"), [(0.9, 0.7, "friendly"), (0.1, 0.2, "tough"), (0.9, 0.1, "split"),
                                              (0.5, 0.9, "middle"), (None, 0.9, None)])
def test_a_unit_leans_only_when_both_indicators_agree(a, b, lean):
    assert RM.unit_lean(a, b) == lean


@pytest.mark.parametrize(("o", "d", "call"), [
    ("friendly", "friendly", "room_to_run"), ("tough", "tough", "tough_on_the_ground"),
    ("friendly", "tough", "mixed"), ("friendly", "middle", "mixed"), ("middle", "middle", "mixed"),
    ("split", "friendly", "mixed"), (None, "friendly", None), ("tough", None, None)])
def test_both_units_must_agree(o, d, call):
    assert RM.combine(o, d) == call


# ------------------------------------------------------------------------------------------------ qualification
def test_insufficient_samples_keep_numbers_and_lose_the_call():
    u = unit("T00", "offense", games=2, carries=40, coverage=0.5)
    reasons = RM.unit_reasons(u)
    assert any("2 games" in r for r in reasons)
    assert any("40 eligible RB carries" in r for r in reasons)
    assert any("50%" in r for r in reasons)
    assert RM.unit_metrics(u)["stuff"]["value"] == pytest.approx(27 / 40)       # the raw number stays


def test_missing_contact_feed_and_stale_play_by_play_are_reasons():
    assert any("no yards-before-contact" in r for r in RM.unit_reasons(unit("T00", "offense", coverage=None)))
    assert any("not published yet for 1 final game" in r for r in RM.unit_reasons(unit("T00", "offense", missing_pbp=1)))
    assert RM.unit_reasons(unit("T00", "offense", games=0, carries=0)) == ["no game this season before the cutoff"]
    assert RM.unit_reasons(unit("T00", "offense")) == []


def test_week_one_is_unavailable_not_zero():
    off, de = unit("T00", "offense", games=0, coverage=None), unit("T01", "defense", games=0, coverage=None)
    for u in (off, de):                    # the mart's week-1 row: no game, NULL sums
        for k in ("carries", "stuffs", "epa_carries", "successes", "short_yardage_att", "short_yardage_conv",
                  "inside_carries", "inside_stuffs", "outside_carries", "outside_stuffs", "covered_carries"):
            u[k] = None
    m = RM.build(matchup_row(off, de), {})
    assert m["status"] == "unavailable" and m["call"] is None and not m["featured"]
    assert m["offense_unit"]["metrics"]["stuff"]["value"] is None          # unknown, never 0
    assert m["words"] is None


def test_fewer_than_24_comparable_teams_suppress_every_call():
    units = league_units(23)
    ranks = RM.rank_units(units)
    assert not any(v["qualified"] for v in ranks.values())
    assert all("only 23 teams" in v["reasons"][0] for v in ranks.values())


def test_thresholds_are_not_relaxed_when_few_qualify():
    """Nine of 32 units below 50 carries: they get no call, and the 23 that qualify are still fewer than 24."""
    units = league_units()
    for u in units[:18]:
        u["carries"] = 40
    ranks = RM.rank_units(units)
    assert sum(v["qualified"] for v in ranks.values()) == 0


def test_one_row_per_team_and_side_or_it_refuses():
    units = league_units()
    with pytest.raises(ValueError, match="duplicate unit"):
        RM.rank_units(units + [copy.deepcopy(units[0])])


# ------------------------------------------------------------------------------------------------ the call
def test_room_to_run_tough_and_mixed_on_a_32_team_league():
    units = league_units()
    ranks = RM.rank_units(units)
    assert all(v["qualified"] for v in ranks.values()) and ranks[("T31", "offense")]["n"] == 32
    # T31 friendliest offense vs T30's friendly defense -> Room to run; T00 vs T01 -> Tough; T31 vs T00 -> Mixed
    room = RM.build(matchup_row(by(units, "T31", "offense"), by(units, "T30", "defense")), ranks)
    tough = RM.build(matchup_row(by(units, "T00", "offense"), by(units, "T01", "defense")), ranks)
    mixed = RM.build(matchup_row(by(units, "T31", "offense"), by(units, "T00", "defense")), ranks)
    assert room["call"] == "room_to_run" and room["call_words"] == "Room to run" and room["featured"]
    assert tough["call"] == "tough_on_the_ground" and tough["call_words"] == "Tough on the ground"
    assert mixed["call"] == "mixed" and mixed["conflicts"], "Mixed shows the facts that disagree"
    assert any("runner-friendly top third" in f for f in mixed["conflicts"])
    assert any("bottom third for runners" in f for f in mixed["conflicts"])
    for m in (room, tough, mixed):
        assert m["in_projection"] is False and m["version"] == "rm1.0" and m["label"] == "Run matchup"
        assert m["rules"]["min_teams"] == 24 and m["rules"]["prior_carries"] == 50.0


def test_same_orientation_in_both_columns():
    """More yards before contact (created or allowed) and fewer stuffs (suffered or forced) favour the back on both
    sides: the friendliest defense is the one that allows the most space and forces the fewest stuffs."""
    ranks = RM.rank_units(league_units())
    assert ranks[("T31", "defense")]["ybc_pct"] == 1.0 and ranks[("T31", "defense")]["stuff_pct"] == 1.0
    assert ranks[("T00", "defense")]["ybc_pct"] == 0.0 and ranks[("T00", "defense")]["stuff_pct"] == 0.0


def test_tied_units_get_the_same_rank_and_lean():
    units = league_units()
    for t in ("T20", "T21"):
        for side in RM.SIDES:
            u = by(units, t, side)
            u["pfr_ybc"], u["stuffs"] = 360.0, 19
    ranks = RM.rank_units(units)
    for side in RM.SIDES:
        a, b = ranks[("T20", side)], ranks[("T21", side)]
        assert a["ybc_pct"] == b["ybc_pct"] and a["stuff_pct"] == b["stuff_pct"] and a["lean"] == b["lean"]


def test_supporting_numbers_are_unrounded_and_summed_first():
    units = league_units()
    ranks = RM.rank_units(units)
    m = RM.build(matchup_row(by(units, "T31", "offense"), by(units, "T30", "defense")), ranks)
    y = m["offense_unit"]["metrics"]["ybc"]
    assert y["value"] == 426.0 / 150 and y["num"] == 426.0 and y["den"] == 150.0
    assert y["shrunk"] == pytest.approx((426.0 + 50 * 12000.0 / 5900) / 200)
    assert m["league"]["ybc"]["value"] == 12000.0 / 5900
    assert m["words"].startswith("T31's backs average 2.84 yards before contact. T30 allows")


def test_the_design_studys_invented_numbers_never_appear():
    """2.4 / 2.2 / 1.7, 14%, 13%, 19% were fictitious copy: nothing here prints them as a constant."""
    src = (ROOT / "src" / "league_lab" / "run_matchup.py").read_text()
    for s in ("2.4 ", "2.2 ", "1.7 ", "14%", "13%", "19%"):
        assert s not in src


# ------------------------------------------------------------------------------------------------ player role
def test_two_backs_of_one_game_share_the_team_conditions_and_differ_in_role():
    units = league_units()
    ranks = RM.rank_units(units)
    row = matchup_row(by(units, "T31", "offense"), by(units, "T30", "defense"))
    m = RM.build(row, ranks)
    lead = RM.player_role({"carries": 90, "team_carries": 150, "targets": 6, "games_with_carry": 6, "team_games": 6,
                           "short_yardage_carries": 9, "team_short_yardage_att": 12, "window_key": "last6"}, 16.2, 1.5)
    third_down = RM.player_role({"carries": 20, "team_carries": 150, "targets": 31, "games_with_carry": 6,
                                 "team_games": 6, "short_yardage_carries": 0, "team_short_yardage_att": 12,
                                 "window_key": "last6"}, 4.1, 5.0)
    assert json.dumps(RM.build(row, ranks), sort_keys=True) == json.dumps(m, sort_keys=True)    # one team observation
    assert lead["carry_share"] == 90 / 150 and third_down["carry_share"] == 20 / 150
    assert lead["words"] != third_down["words"] and "60% of his team's RB carries (90 of 150)" in lead["words"]
    assert "31 targets" in third_down["words"]
    assert lead["label"] == "Player role" and m["label"] == "Run matchup"


def test_thin_usage_says_so():
    assert RM.player_role(None, None)["thin"] is True
    r = RM.player_role({"carries": 3, "team_carries": 140, "targets": 2}, 2.0)
    assert r["thin"] and "too thin" in r["words"]


def test_a_traded_back_is_measured_against_his_current_team_only():
    """His usage row is per (player, team): the new team's games over the new team's carries — his old team's carries
    are the old team's row and never inflate the share."""
    new_team = {"carries": 30, "team_carries": 120, "targets": 4, "team_games": 4, "games_with_carry": 2}
    assert RM.player_role(new_team, 9.0)["carry_share"] == 0.25


# ------------------------------------------------------------------------------------------------ My Week's pick
def _cand(g, carries, featured=True, starter=False, call="room_to_run"):
    return {"gsis_id": g, "projected_carries": carries, "starter": starter,
            "run_matchup": {"featured": featured, "call": call if featured else None}}


def test_watch_picks_a_starter_then_the_most_carries_and_never_an_unqualified_one():
    assert RM.watch_pick([_cand("a", 14.0), _cand("b", 11.0, starter=True)])["gsis_id"] == "b"
    assert RM.watch_pick([_cand("a", 14.0), _cand("b", 11.0)])["gsis_id"] == "a"
    assert RM.watch_pick([_cand("a", 7.9), _cand("b", 20.0, featured=False)]) is None      # < 8 carries; no call
    assert RM.watch_pick([_cand("b", 12.0), _cand("a", 12.0)])["gsis_id"] == "a"          # a tie: the id
    assert RM.watch_pick([]) is None
    # a Mixed call is a call, but never the matchup to watch
    assert RM.watch_pick([_cand("a", 20.0, call="mixed"), _cand("b", 9.0, call="tough_on_the_ground")])["gsis_id"] == "b"
    assert RM.watch_pick([_cand("a", 20.0, call="mixed")]) is None


# ------------------------------------------------------------------------------------------------ not in the projection
def test_nothing_in_the_projection_reads_the_run_matchup():
    assert RM.IN_PROJECTION is False
    tree = ast.parse((ROOT / "src" / "league_lab" / "projections.py").read_text())
    feats = []
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "BASE_FEATURES" for t in node.targets):
            feats = list(ast.literal_eval(node.value))
    assert feats and not [f for f in feats if any(w in f for w in ("ybc", "stuff", "run_matchup", "rm_"))]
    for p in [*(ROOT / "src" / "league_lab").rglob("*.py"), *(ROOT / "dbt" / "models").rglob("*.sql")]:
        if p.name in ("run_matchup.py",) or "rb_run" in p.name or p.name == "int_rb_eligible_carry.sql":
            continue
        text = p.read_text()
        assert "mart_rb_run" not in text and "fct_rb_run" not in text and "int_rb_eligible_carry" not in text, p


def test_the_experiment_is_preregistered_not_run():
    reg = json.loads((ROOT / "config" / "experiments" / "rm1_run_matchup.json").read_text())
    assert reg["status"] == "pre-registered, not run"
    assert reg["baseline"]["model_version"] and reg["families"] and reg["pass_criteria"]
    assert reg["leakage_guards"]


def test_metric_registry_names_the_run_matchup_metrics():
    text = (ROOT / "dbt" / "seeds" / "metric_registry.csv").read_text()
    for name in ("rb_space_before_contact", "rb_stuff_rate", "rb_rushing_success", "rb_short_yardage_conversion",
                 "rb_pfr_contact_coverage", "rb_run_matchup_call", "rb_carry_share_eligible"):
        assert f"\n{name},rm1.0," in text, name
