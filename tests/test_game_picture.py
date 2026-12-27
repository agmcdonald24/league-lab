"""Plan UH-1: the game picture's rules on fixtures (no database)."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from league_lab import experiments as E
from league_lab import game_picture as G
from league_lab.feature_groups import game_picture as FG


def _pg(rows):
    cols = ["gsis_id", "game_id", "pos", "offense_snaps", "defense_snaps", "def_pressures", "def_targets", "def_tackles"]
    return pd.DataFrame(rows, columns=cols)


def _line(game, snaps=60):
    return [("LT1", game, "T", snaps, 0, np.nan, np.nan, np.nan), ("LG1", game, "G", snaps, 0, np.nan, np.nan, np.nan),
            ("C1", game, "C", snaps, 0, np.nan, np.nan, np.nan), ("RG1", game, "OL", snaps, 0, np.nan, np.nan, np.nan),
            ("RT1", game, "T", snaps, 0, np.nan, np.nan, np.nan), ("SWING", game, "T", 5, 0, np.nan, np.nan, np.nan)]


def _defense(game):
    d = [(f"DL{i}", game, "DE" if i < 2 else "DT", 0, 50, 4.0 if i == 0 else 1.0, 0.0, 3.0) for i in range(4)]
    d += [(f"LB{i}", game, "LB", 0, 55, 1.0, 2.0, 8.0) for i in range(3)]
    d += [("CB0", game, "CB", 0, 60, 0.0, 8.0, 4.0), ("CB1", game, "CB", 0, 58, 0.0, 6.0, 4.0)]
    d += [("S0", game, "FS", 0, 60, 0.0, 3.0, 6.0), ("S1", game, "SS", 0, 60, 0.0, 3.0, 6.0)]
    d += [("CB9", game, "CB", 0, 10, 0.0, 1.0, 1.0)]
    return d


WINDOW = _pg([r for g in ("g1", "g2", "g3", "g4") for r in (*_line(g), *_defense(g))])
SLOTS = {"LT1": "LT", "LG1": "LG", "C1": "C", "RG1": "RG", "RT1": "RT"}
ON = (None, "ACT", "AAA")


def _status(**over):
    s = {p: ON for p in WINDOW["gsis_id"].unique()}
    s.update(over)
    return s


def test_unavailable_rule():
    assert G.unavailable("Out", "ACT", "AAA", "AAA") == (True, False)
    assert G.unavailable("Doubtful", "INA", "AAA", "AAA") == (True, False)
    assert G.unavailable("Questionable", "ACT", "AAA", "AAA") == (False, False)
    assert G.unavailable(None, "INA", "AAA", "AAA") == (False, False)       # the game-day inactive list is never read
    assert G.unavailable(None, "RES", "AAA", "AAA") == (True, False)        # injured reserve
    assert G.unavailable(None, "ACT", "BBB", "AAA") == (False, True)        # traded
    assert G.unavailable(None, "DEV", "AAA", "AAA") == (False, True)        # practice squad
    assert G.unavailable(None, None, None, "AAA") == (False, True)          # off the roster file


def test_everyone_available_is_all_zero():
    h = G.unit_health(WINDOW, WINDOW, _status(), "AAA", "g4", SLOTS)
    assert (h["ol_starters"], h["ol_out"], h["d_starters"], h["d_out"]) == (5, 0, 11, 0)
    assert h["ol_share_out"] == 0 and h["d_share_out"] == 0 and h["ol_lineups"] == 1
    assert h["d_cb1_out"] == 0 and h["d_top_rusher_out"] == 0 and h["d_press_share_out"] == 0


def test_line_slots_and_sides():
    h = G.unit_health(WINDOW, WINDOW, _status(LT1=("Out", "ACT", "AAA"), RG1=(None, "RES", "AAA")), "AAA", "g4", SLOTS)
    assert h["ol_out"] == 2 and h["ol_new_out"] == 2
    assert (h["ol_t_out"], h["ol_g_out"], h["ol_c_out"]) == (1, 1, 0)       # RG1's snap code is the generic "OL": the slot says guard
    assert (h["ol_lt_out"], h["ol_rt_out"], h["ol_left_out"], h["ol_right_out"]) == (1, 0, 1, 1)
    assert h["ol_share_out"] == pytest.approx(2.0)                           # two full-time starters' snap shares
    assert h["ol_out_ids"] == "LT1,RG1"


def test_backup_out_is_not_a_starter_out():
    h = G.unit_health(WINDOW, WINDOW, _status(SWING=("Out", "ACT", "AAA"), CB9=("Out", "ACT", "AAA")), "AAA", "g4", SLOTS)
    assert h["ol_out"] == 0 and h["d_out"] == 0
    assert h["d_cov_share_out"] > 0                                          # but his coverage targets are still missing


def test_newly_out_needs_the_last_game():
    w = WINDOW[~((WINDOW["gsis_id"] == "C1") & (WINDOW["game_id"] == "g4"))]  # the center missed the last game already
    h = G.unit_health(w, w, _status(C1=("Out", "ACT", "AAA")), "AAA", "g4", SLOTS)
    assert h["ol_out"] == 1 and h["ol_c_out"] == 1 and h["ol_new_out"] == 0


def test_defense_units_top_corner_and_top_rusher():
    h = G.unit_health(WINDOW, WINDOW, _status(DL0=("Out", "ACT", "AAA"), CB0=(None, "ACT", "BBB"), S1=("Doubtful", "ACT", "AAA")),
                      "AAA", "g4", SLOTS)
    assert (h["d_out"], h["d_dl_out"], h["d_lb_out"], h["d_cb_out"], h["d_s_out"]) == (3, 1, 0, 1, 1)
    assert h["d_cb1_out"] == 1 and h["d_top_rusher_out"] == 1
    assert h["d_press_share_out"] == pytest.approx(16 / (16 + 12 + 12), abs=1e-4)    # DL0's 4 a game of the unit's 10
    assert h["d_share_out"] == pytest.approx((50 + 60 + 60) * 4 / (60 * 4 * 11), abs=1e-4)


def test_top_rusher_needs_a_sample():
    thin = WINDOW.copy()
    thin["def_pressures"] = thin["def_pressures"] / 8                        # nobody reaches 4 pressures
    h = G.unit_health(WINDOW, thin, _status(DL0=("Out", "ACT", "AAA")), "AAA", "g4", SLOTS)
    assert np.isnan(h["d_top_rusher_out"])


def test_win_prob():
    assert G.win_prob(0.0) == pytest.approx(0.5)
    assert G.win_prob(7.0) == pytest.approx(0.698, abs=0.002)
    assert G.win_prob(-7.0) == pytest.approx(1 - G.win_prob(7.0))
    assert G.win_prob(None) is None and G.win_prob(float("nan")) is None


def _facts(n):
    base = {"pressured": 10.0, "pfr_dropbacks": 40.0, "sacks": 2, "dropbacks": 40, "rb_rush_success_n": 8, "rb_rush_n": 20,
            "rb_rush_stuff_n": 4, "rb_rush_yards": 80, "ybc": 50.0, "ybc_carries": 25.0, "pass_epa": 4.0, "rushes": 25,
            "rush_epa": -1.0, "explosive_pass_n": 4, "points": 24.0}
    rows = []
    for i in range(n):
        r = {"season": 2024, "week": i + 1, **base, **{f"def_{k}": v for k, v in base.items()}}
        r.update({f"s_{st}_rb_rush_n": 6 if st == "lead" else 2 for st in ("lead", "trail", "close")})
        r.update({f"s_{st}_dropback_n": 6 if st == "lead" else 8 for st in ("lead", "trail", "close")})
        rows.append(r)
    return pd.DataFrame(rows)


def test_rolling_form_sums_then_divides_and_keeps_unknown_unknown():
    f = _facts(7)
    f.loc[6, ["rb_rush_n", "rb_rush_success_n"]] = [40, 24]                  # a heavier last game moves the rate by its carries
    o = G.rolling_form(f, "o")
    assert o["f_o_games"] == G.FORM_GAMES
    assert o["f_o_rb_success"] == pytest.approx((8 * 4 + 24) / (20 * 4 + 40))
    assert o["f_o_pressure_rate"] == pytest.approx(0.25) and o["f_o_ppg"] == pytest.approx(24.0)
    f[["pressured", "pfr_dropbacks"]] = np.nan                               # before 2018: no pressure data
    assert np.isnan(G.rolling_form(f, "o")["f_o_pressure_rate"])
    assert G.rolling_form(f, "d")["f_d_pressure_rate"] == pytest.approx(0.25)


def test_script_lean_needs_thirty_plays():
    assert np.isnan(G.script_lean(_facts(2))["sc_run_rate_lead"])
    s = G.script_lean(_facts(8))
    assert s["sc_run_rate_lead"] == pytest.approx(0.5) and s["sc_run_rate_trail"] == pytest.approx(0.2)


def test_slots_come_from_a_chart_before_the_week():
    spine = pd.DataFrame({"season": [2023] * 3, "week": [1, 2, 3], "team": ["AAA"] * 3, "kickoff_at": pd.NaT})
    legacy = pd.DataFrame({"gsis_id": ["P", "P"], "season": [2023, 2023], "week": [1, 3], "slot": ["LG", "LT"], "depth_team": ["1", "1"]})
    s = G.slots_asof(spine, legacy, pd.DataFrame())
    got = {(r.week): r.slot for r in s.itertuples()}
    assert got == {2: "LG", 3: "LG"}                                         # week 3's own chart is not read for week 3; week 1 has none


def test_player_week_puts_the_two_sides_together():
    tw = pd.DataFrame([
        {"season": 2024, "week": 5, "team": "AAA", "asof_week": 4, "ol_out": 2, "ol_share_out": 2.0, "d_out": 0, "d_share_out": 0.0,
         "f_o_pressure_rate": 0.30, "f_d_pressure_rate": 0.20, "sc_run_rate_lead": 0.5, "sc_run_rate_trail": 0.2},
        {"season": 2024, "week": 5, "team": "LV", "asof_week": 4, "ol_out": 0, "ol_share_out": 0.0, "d_out": 3, "d_dl_out": 2, "d_cb_out": 1,
         "d_s_out": 0, "d_share_out": 0.25, "f_o_pressure_rate": 0.22, "f_d_pressure_rate": 0.40, "sc_run_rate_lead": 0.6, "sc_run_rate_trail": 0.3},
    ])
    uni = pd.DataFrame([{"gsis_id": "X", "season": 2024, "week": 5, "team": "AAA", "opponent": "OAK", "is_home": False, "spread_line": 3.0}])
    r = G.player_week(uni, tw).iloc[0]                                       # OAK is read as LV, one code per franchise
    assert r["gx_ol_out"] == 2 and r["gx_opp_d_out"] == 3 and r["gx_opp_d_dl_out"] == 2 and r["gx_own_d_out"] == 0
    assert r["gx_mx_pressure"] == pytest.approx(0.35) and r["gx_mx_ol_out_x_pressure"] == pytest.approx(0.8)
    assert r["gx_mx_ol_out_x_dl_out"] == 4 and r["gx_mx_both_hobbled"] == 1 and r["gx_mx_pass_d_holes"] == 1
    assert r["gx_mx_net_health"] == pytest.approx(0.25 - 2.0 / 5)
    assert r["gx_sc_team_spread"] == -3.0                                    # the away team is a 3-point underdog
    assert r["gx_sc_exp_run_rate"] == pytest.approx(G.win_prob(-3.0) * 0.5 + (1 - G.win_prob(-3.0)) * 0.2)
    assert r["gx_asof_week"] == 4 and list(r.index[4:]) == G.ALL


def test_groups_validate_and_cover_every_column_once():
    cols = {c: "double precision" for c in G.ALL} | {"gsis_id": "text", "season": "integer", "week": "integer"}
    for name, spec in FG.GROUPS.items():
        g = E.check_spec(name, spec, cols)
        assert set(g.in_season) <= set(g.columns)
    assert len(set(G.ALL)) == len(G.ALL) and all(c.startswith("gx_") for c in G.ALL)
    assert set(FG.GROUPS["gx_all"]["columns"]) == set(FG.HEALTH) | set(FG.TRENCH) | set(G.SCRIPT)
    assert set(FG.PASS_DEFENSE) <= set(G.OPP_DEFENSE)


# ------------------------------------------------------------------------------ UH-2: who they are
def test_the_missing_corners_and_the_two_roles_are_named_by_id():
    h = G.unit_health(WINDOW, WINDOW, _status(DL0=("Out", "ACT", "AAA"), CB0=(None, "RES", "AAA"), CB1=("Out", "ACT", "AAA")), "AAA", "g4", SLOTS)
    assert h["d_cb_out_ids"] == "CB0,CB1" and h["d_cb_out"] == 2
    assert (h["d_cb1_id"], h["d_top_rusher_id"]) == ("CB0", "DL0")
    whole = G.unit_health(WINDOW, WINDOW, _status(), "AAA", "g4", SLOTS)
    assert whole["d_cb_out_ids"] == "" and (whole["d_cb1_id"], whole["d_cb1_out"]) == ("CB0", 0)     # named, and playing


def test_the_nightly_rebuilds_the_tables_under_its_lock_before_the_sync():
    from pathlib import Path
    sh = (Path(__file__).resolve().parents[1] / "scripts" / "nightly.sh").read_text()
    step = sh.index("league-lab game-picture --season current")
    assert sh.index("hard dbt-build") < step < sh.index("hard sync-hosted")
    assert "mkdir" in sh[:sh.index("hard migrate")] or "flock" in sh[:sh.index("hard migrate")]
