"""RB-W: running back matchups to watch (docs/RB_MATCHUPS.md) — the rules on synthetic frames (no database), and the
board envelope / story route on the local warehouse when it is reachable."""

from __future__ import annotations

import ast

import pandas as pd
import pytest

from league_lab_api import rb_matchups as RB
from league_lab_api.settings import ROOT

from .conftest import needs_db

HALF = {"rush_yd": 0.1, "rush_td": 6, "rec": 0.5, "rec_yd": 0.1, "rec_td": 6, "fum_lost": -2}
FULL_RB_PREMIUM = {**HALF, "rec": 1.0, "bonus_rec_rb": 0.5, "bonus_rush_yd_100": 3}


def tg_row(team, opp, week, **kw):
    base = {"season": 2026, "week": week, "game_id": f"2026_{week:02d}_{team}_{opp}", "team": team, "opponent": opp,
            "rb_rush_n": 20, "rb_rush_success_n": 8, "rb_rush_stuff_n": 4, "rb_rush_yards": 80, "rb_box_known_n": 20,
            "rb_box8_n": 5, "dropback_n": 35, "rb_target_n": 6,
            "s_trail_rb_rush_n": 2, "s_close_rb_rush_n": 8, "s_lead_rb_rush_n": 4,
            "s_trail_dropback_n": 9, "s_close_dropback_n": 12, "s_lead_dropback_n": 3,
            "s_trail_rb_target_n": 2, "s_close_rb_target_n": 1, "s_lead_rb_target_n": 0,
            "def_rb_rush_n": 20, "def_rb_rush_success_n": 8, "def_rb_rush_stuff_n": 4, "def_rb_rush_yards": 80,
            "def_rb_box_known_n": 20, "def_rb_box8_n": 5, "def_dropback_n": 35, "def_blitz_known_n": 34, "def_blitz_n": 8,
            "charted_n": 100, "play_n": 110, "latest_charting_pull": None}
    return {**base, **kw}


# ------------------------------------------------------------------------------------------------- rates
def test_a_zero_denominator_is_missing_never_zero():
    r = RB.rate(0, 0)
    assert r["status"] == "missing" and r["rate"] is None
    assert RB.rate(None, 10)["status"] == "missing"
    assert RB.pct(r) == "—"


def test_thin_keeps_its_counts():
    r = RB.rate(3, 12, min_den=30)
    assert r["status"] == "thin" and (r["num"], r["den"]) == (3, 12) and r["rate"] == 0.25


def test_low_coverage_is_thin():
    r = RB.rate(10, 40, covered=40, eligible=60, coverage_min=0.8)
    assert r["status"] == "thin"
    assert RB.rate(10, 50, covered=50, eligible=60, coverage_min=0.8)["status"] == "ready"


def test_yards_before_contact_is_unavailable():
    tg = pd.DataFrame([tg_row("DEN", f"O{w}", w) for w in range(1, 8)] + [tg_row("LV", f"P{w}", w) for w in range(1, 8)])
    run = RB.run_matchup(tg, "DEN", "LV", 15)
    for side in ("offense", "defense", "league"):
        assert run[side]["ybc"]["status"] == "missing" and run[side]["ybc"]["rate"] is None
    assert run["grade"] is None                      # no run grade: the base brief's build does not exist


# ------------------------------------------------------------------------------------------------- the line
@pytest.mark.parametrize(("spread", "home", "margin", "lean"), [
    (6.5, True, 6.5, "favored"), (6.5, False, -6.5, "underdog"), (-3.0, True, -3.0, "close"), (0.0, False, 0.0, "close"),
    (-4.0, False, 4.0, "favored"), (4.0, False, -4.0, "underdog")])
def test_the_line_sign(spread, home, margin, lean):
    ln = RB.line(spread, 20.0, home)
    assert ln["margin"] == margin and ln["lean"] == lean


def test_a_six_and_a_half_point_underdog_with_a_44_5_total_implies_19():
    # Denver (away) +6.5 at Las Vegas, total 44.5: nflverse spread_line = +6.5 (home favored); Denver implied 19
    den = RB.line(6.5, 19.0, False)
    lv = RB.line(6.5, 25.5, True)
    assert den["total"] == 44.5 and lv["total"] == 44.5
    assert den["implied"] + lv["implied"] == den["total"]
    assert den["margin"] == -lv["margin"] == -6.5
    assert den["implied"] == (den["total"] + den["margin"]) / 2


def test_no_line_leaves_historical_scenarios_only():
    ln = RB.line(None, None, True)
    assert ln["lean"] is None and "historical" in ln["words"]


# ------------------------------------------------------------------------------------------------- windows
def test_the_window_skips_byes_and_never_looks_ahead():
    rows = [tg_row("DEN", f"O{w}", w) for w in (1, 2, 3, 5, 6, 7, 8, 9, 14, 15)]     # bye in 4; 15 is the target week
    tg = pd.DataFrame(rows)
    w = RB.window_games(tg, "DEN", 15)
    assert list(w["week"]) == [5, 6, 7, 8, 9, 14]
    assert RB.window_games(tg, "DEN", 6)["week"].tolist() == [1, 2, 3, 5]


# ------------------------------------------------------------------------------------------------- points split
def test_points_parts_attribute_rushing_receiving_and_the_rest():
    row = {"rushing_yards": 110, "rushing_tds": 1, "rushing_2pt_conversions": 0, "receptions": 4, "receiving_yards": 30,
           "receiving_tds": 0, "receiving_2pt_conversions": 0, "fumbles_lost_total": 1, "fumbles_total": 1, "other_tds": 0}
    rush, rec, other = RB._points_parts(row, FULL_RB_PREMIUM)
    assert rush == pytest.approx(11 + 6 + 3)          # yards, TD, the 100-yard bonus (attributable to rushing)
    assert rec == pytest.approx(4 * 1.0 + 4 * 0.5 + 3)  # catches, the RB catch premium, yards
    assert other == pytest.approx(-2)                 # the fumble lost stays apart


def test_points_split_counts_a_game_with_no_back_scoring_as_zero_and_ranks():
    teams = [f"T{i:02d}" for i in range(30)]
    tg = pd.DataFrame([tg_row(t, teams[(i + w) % 30], w) for i, t in enumerate(teams) for w in range(1, 7)])
    pg = []
    for r in tg.to_dict("records"):                    # every defense allows one back's game: yards scale with its index
        i = teams.index(r["team"])
        pg.append({"game_id": r["game_id"], "opponent": r["team"], "gsis_id": "00-0000001", "team": r["opponent"],
                   "rushing_yards": 10 * i, "rushing_tds": 0, "rushing_2pt_conversions": 0, "receptions": 0,
                   "receiving_yards": 0, "receiving_tds": 0, "receiving_2pt_conversions": 0, "fumbles_lost_total": 0,
                   "fumbles_total": 0, "other_tds": 0, "week": r["week"]})
    pg = pd.DataFrame(pg).drop(index=[0])              # T00's first game: no back scored → zero, still a game
    tab = RB.points_split_table(pg, tg, 7, HALF).set_index("defense")
    assert tab.loc["T00", "games"] == 6 and tab.loc["T00", "total_pg"] == 0
    assert tab.loc["T29", "rank_total"] == 1 and tab.loc["T29", "rush_pg"] == pytest.approx(29.0)
    assert int(tab["n_ranked"].iloc[0]) == 30


# ------------------------------------------------------------------------------------------------- script
def test_script_states_use_team_plays_and_his_active_games():
    tg = pd.DataFrame([tg_row("DEN", f"O{w}", w) for w in range(8, 14)])
    pg = pd.DataFrame([{"gsis_id": "00-0041496", "team": "DEN", "game_id": f"2026_{w:02d}_DEN_O{w}", "week": w,
                        "s_trail_carries": 1, "s_close_carries": 5, "s_lead_carries": 3,
                        "s_trail_targets": 0, "s_close_targets": 1, "s_lead_targets": 0} for w in range(8, 13)])  # missed wk 13
    st = {s["key"]: s for s in RB.script_states(tg, pg, "DEN", "00-0041496", 15, "Jonah Coleman")}
    b = st["behind"]["team"]
    assert (b["num"], b["den"]) == (12, 66) and b["status"] == "ready"    # 6 x 2 RB rushes / (12 + 54)
    assert st["ahead"]["team"]["status"] == "ready"                        # 6 x (4 + 3) = 42 plays ≥ 30, 6 games
    assert (st["behind"]["player_carries"]["num"], st["behind"]["player_carries"]["den"]) == (5, 10)  # his 5 games only
    assert st["behind"]["player_targets"]["den"] == 45


def test_script_ahead_counts():
    tg = pd.DataFrame([tg_row("DEN", f"O{w}", w, s_lead_rb_rush_n=4, s_lead_dropback_n=3) for w in range(8, 14)])
    st = {s["key"]: s for s in RB.script_states(tg, pd.DataFrame(columns=["gsis_id", "team", "game_id"]), "DEN", "x", 15, "X")}
    assert (st["ahead"]["team"]["num"], st["ahead"]["team"]["den"]) == (24, 42)


# ------------------------------------------------------------------------------------------------- trend
def test_trend_three_vs_three_and_its_minimum():
    rows = [tg_row("HAR", f"O{w}", w, rb_rush_success_n=s, rb_rush_stuff_n=k)
            for w, s, k in zip(range(1, 7), (6, 8, 7, 9, 8, 10), (6, 5, 5, 4, 4, 3), strict=True)]
    t = RB.trend(pd.DataFrame(rows))
    assert t["status"] == "ready" and t["prior"]["rate"] == pytest.approx(21 / 60) and t["recent"]["rate"] == pytest.approx(27 / 60)
    assert t["change_pp"] == 10 and t["stuff_change_pp"] < 0
    thin = RB.trend(pd.DataFrame([tg_row("HAR", f"O{w}", w, rb_rush_n=9) for w in range(1, 7)]))
    assert thin["status"] == "thin" and thin["change_pp"] is None


# ------------------------------------------------------------------------------------------------- boxes
def test_box_split_needs_twenty_carries_and_three_games_each():
    tg = pd.DataFrame([tg_row("HAR", f"O{w}", w) for w in range(1, 7)] + [tg_row("SUM", f"P{w}", w) for w in range(1, 7)])
    pg = pd.DataFrame([{"gsis_id": "00-1", "team": "HAR", "game_id": f"2026_{w:02d}_HAR_O{w}", "week": w,
                        "box8_n": 1, "box8_success_n": 0, "box8_yards": 2, "box7_n": 9, "box7_success_n": 4,
                        "box7_yards": 40, "box_known_n": 10, "pbp_carries": 10} for w in range(1, 7)])
    b = RB.boxes(tg, pg, "HAR", "SUM", "00-1", 7, "Bell")
    assert b["player"]["status"] == "thin" and b["player"]["eight"]["success"] is None
    assert "Too few to compare" in b["player"]["words"]
    pg2 = pg.assign(box8_n=4, box8_success_n=1, box8_yards=12, box7_n=6, box_known_n=10)
    b2 = RB.boxes(tg, pg2, "HAR", "SUM", "00-1", 7, "Reed")
    assert b2["player"]["status"] == "ready" and b2["player"]["eight"]["n"] == 24
    assert b2["player"]["eight"]["success"]["rate"] == pytest.approx(6 / 24)


def test_an_uncharted_carry_is_never_a_light_box():
    tg = pd.DataFrame([tg_row("SUM", f"P{w}", w, def_rb_box_known_n=10, def_rb_box8_n=4) for w in range(1, 7)])
    d = RB.boxes(tg, pd.DataFrame(columns=["gsis_id", "team", "game_id"]), "HAR", "SUM", "x", 7, "X")["defense"]
    assert (d["num"], d["den"], d["eligible"]) == (24, 60, 120)        # 8+ over charted carries only
    assert d["status"] == "thin"                                       # 50 % charted < 80 %


def test_blitz_counts_an_explicit_zero_and_needs_75_known():
    tg = pd.DataFrame([tg_row("SUM", f"P{w}", w, def_dropback_n=30, def_blitz_known_n=30, def_blitz_n=9) for w in range(1, 7)])
    pb = RB.pass_blitz(tg, "SUM", 7)
    assert pb["defense"]["den"] == 180 and pb["defense"]["rate"] == pytest.approx(0.3) and pb["defense"]["status"] == "ready"
    small = RB.pass_blitz(tg[tg["week"] <= 2], "SUM", 7)
    assert small["defense"]["status"] == "thin"


# ------------------------------------------------------------------------------------------------- role and copy
def test_role_compares_the_last_two_games_with_the_ones_before():
    pg = pd.DataFrame([{"gsis_id": "00-0041496", "team": "DEN", "week": w, "game_id": f"g{w}",
                        "carries": c, "targets": t, "rz_touches": 2} for w, c, t in
                       [(6, 12, 4), (7, 12, 4), (8, 13, 4), (9, 12, 5), (10, 12, 4), (11, 13, 4), (13, 16, 1), (14, 16, 1)]])
    r = RB.role(pg, "00-0041496", "DEN", 15)
    assert r["status"] == "ready" and r["flag"] == "targets_down"
    assert r["last2"]["carries_pg"] == 16.0 and r["last2"]["targets"] == 2
    # a game for another team (a trade) is not his role here
    assert RB.role(pg.assign(team="LV"), "00-0041496", "DEN", 15)["status"] == "missing"


def test_preview_is_at_most_forty_words():
    s = " ".join(["word"] * 30) + ". " + " ".join(["more"] * 20) + "."
    assert len(RB.clip_words(s, 40).split()) <= 40
    assert RB.clip_words(" ".join(["w"] * 60), 40).endswith("…")


def test_pick_takes_different_games_and_favors_different_angles():
    cand = [{"game_id": g, "angle": a, "_rank": i} for i, (g, a) in
            enumerate([("g1", "points_split"), ("g2", "points_split"), ("g1", "role_watch"), ("g3", "role_watch"), ("g4", "crowded_box")])]
    got = RB.pick(cand)
    assert [c["game_id"] for c in got] == ["g1", "g3", "g4"]
    assert len({c["game_id"] for c in got}) == len(got) <= 3


def test_the_feature_never_raises(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("down")
    monkeypatch.setattr(RB, "week_data", boom)
    out = RB.feature(None, 2026, 15, pd.DataFrame({"gsis_id": ["x"]}))
    assert out["status"] == "missing" and out["stories"] == [] and out["research_only"] is True


def test_the_module_writes_nothing_and_fits_no_projection():
    """Research only: no SQL write, no import of the projection fitting or lineup code."""
    src = (ROOT / "api" / "league_lab_api" / "rb_matchups.py").read_text()
    low = src.lower()
    for word in ("insert into", "update analytics", "update ops", "delete from", "create table", "drop "):
        assert word not in low, word
    tree = ast.parse(src)
    mods = {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module} | {
        a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    assert not any("projections" in m or "lineup" in m for m in mods)


# ------------------------------------------------------------------------------------------------- on the warehouse
@needs_db
def test_board_rb_envelope_has_the_feature_and_other_positions_do_not(client):
    from .conftest import SCRUBS
    for pos in ("WR", "TE", "QB"):
        r = client.get("/api/matchups/board", params={"league": SCRUBS, "position": pos})
        assert r.status_code == 200 and "rb_feature" not in r.json()
    r = client.get("/api/matchups/board", params={"league": SCRUBS, "position": "RB", "team": 2})
    assert r.status_code == 200
    f = r.json()["rb_feature"]
    assert f["research_only"] is True and f["method_version"] == RB.METHOD
    assert f["status"] in ("ready", "empty", "missing")
    assert len(f["stories"]) <= 3 and len({s["game_id"] for s in f["stories"]}) == len(f["stories"])
    for s in f["stories"]:
        assert len(s["values"]) == 3 and len(s["preview"].split()) <= 40
        assert SCRUBS not in s["id"] and "team" not in s["id"]


@needs_db
def test_story_route_rejects_a_bad_id(client):
    from .conftest import SCRUBS
    r = client.get("/api/matchups/rb/story", params={"league": SCRUBS, "gsis_id": "x"})
    assert r.status_code == 400
