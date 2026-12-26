"""SCT-2: first downs per route, route rates against man and zone, points from touchdowns (no database)."""

from __future__ import annotations

import pandas as pd
import pytest

from league_lab_api import stats as ST

PPR = {"rec": 1.0, "rec_yd": 0.1, "rec_td": 6.0, "rush_yd": 0.1, "rush_td": 6.0, "pass_yd": 0.04, "pass_td": 4.0}
COVERAGE = ["yprr_man", "yprr_zone", "tprr_man", "tprr_zone"]


def _games(*rows: dict) -> pd.DataFrame:
    base = {c: 0 for c in {*ST.SUMS, *ST.TEAM_SUMS, *ST.TD_LINE, "team_dropbacks_with_participation"}}
    fixed = {"gsis_id": "w", "season": 2025, "team": "LA", "position": "WR", "player_name": "W", "played": True,
             "snaps_known": True, "offense_snap_pct": 0.9, "passing_cpoe": None, "offense_snaps": 60}
    return pd.DataFrame([{**base, **fixed, "game_id": f"g{i}", "week": i + 1, **r} for i, r in enumerate(rows)])


def test_route_rates_divide_the_sums_and_a_game_without_participation_is_in_neither_part():
    g = _games(
        dict(targets=10, receiving_yards=100, receiving_first_downs=5, routes_proxy=40, man_routes=10, man_targets=4,
             man_yards=60, zone_routes=29, zone_targets=6, zone_yards=40),
        dict(targets=2, receiving_yards=8, receiving_first_downs=0, routes_proxy=20, man_routes=20, man_targets=2,
             man_yards=8, zone_routes=0, zone_targets=0, zone_yards=0),
        dict(targets=9, receiving_yards=150, receiving_first_downs=7, routes_proxy=None, man_routes=None, man_targets=None,
             man_yards=None, zone_routes=None, zone_targets=None, zone_yards=None))
    a = ST.aggregate(g).iloc[0]
    assert a["fdprr_proxy"] == pytest.approx(round(5 / 60, 4))             # not 12 / 60
    assert a["yprr_proxy"] == pytest.approx(1.8) and a["tprr_proxy"] == pytest.approx(0.2)
    assert a["yprr_man"] == pytest.approx(round(68 / 30, 2)) and a["tprr_man"] == pytest.approx(0.2)
    assert a["yprr_zone"] == pytest.approx(round(40 / 29, 2)) and a["tprr_zone"] == pytest.approx(round(6 / 29, 4))


def test_unknown_is_not_zero():
    """The season in play: no participation, so every route rate is null; no zone play is null too, not 0."""
    a = ST.aggregate(_games({k: None for k in ("routes_proxy", *ST.COV_COLS)})).iloc[0]
    assert all(pd.isna(a[c]) for c in ("fdprr_proxy", *COVERAGE))
    b = ST.aggregate(_games(dict(routes_proxy=5, man_routes=5, zone_routes=0))).iloc[0]
    assert b["yprr_man"] == 0 and pd.isna(b["yprr_zone"])


def _points(g: pd.DataFrame, pts: list[float | None], scoring: dict | None):
    lg = pd.DataFrame({"gsis_id": g["gsis_id"], "game_id": g["game_id"], "points": pts, "points_expected": None,
                       "expected_known": False})
    return ST.points(lg, g, scoring).iloc[0]


def test_touchdown_points_are_the_leagues_price_of_his_touchdowns_alone():
    g = _games(dict(receiving_tds=2, rushing_tds=1, receiving_yards=120), dict(receiving_yards=80), dict(receiving_tds=1))
    out = _points(g, [40.0, 10.0, None], PPR)                             # the third game has no points row: out of both
    assert out["touchdown_points"] == pytest.approx(18.0) and out["touchdown_points_per_game"] == pytest.approx(9.0)
    assert out["touchdown_points_share"] == pytest.approx(0.36)
    qb = _games(dict(position="QB", passing_tds=3, pass_tds_40p=1, passing_yards=350))
    assert _points(qb, [30.0], {**PPR, "pass_td_40p": 2.0, "bonus_pass_yd_300": 5.0})["touchdown_points"] == pytest.approx(14.0)
    picked = _points(qb, [9.0], PPR)                                      # interceptions: 12 from touchdowns, 9 in all
    assert picked["touchdown_points"] == 12 and pd.isna(picked["touchdown_points_share"])
    # none scored is a real 0; a scoring nobody can read, or none given, is unknown
    assert _points(_games({}), [5.0], PPR)["touchdown_points"] == 0
    assert pd.isna(_points(g, [40.0, 10.0, None], None)["touchdown_points"])
    assert pd.isna(_points(g, [40.0, 10.0, None], {"rec_td": "x"})["touchdown_points"])
    assert pd.isna(_points(_games(dict(receiving_tds=0)), [0.0], PPR)["touchdown_points_share"])


def test_the_catalogue_says_why_each_is_missing():
    now = _games({k: None for k in ("routes_proxy", *ST.COV_COLS)})
    cat = {c["id"]: c for c in ST.catalogue(2026, now)}
    for cid in ("fdprr_proxy", *COVERAGE):
        assert cat[cid]["available"] is False and "after the season" in cat[cid]["reason"]
    past = _games(dict(routes_proxy=5, man_routes=5, zone_routes=1))
    assert all({c["id"]: c for c in ST.catalogue(2025, past)}[cid]["available"] for cid in ("fdprr_proxy", *COVERAGE))
    old = _games(dict(routes_proxy=5, **{c: None for c in ST.COV_COLS}))      # the code is live before the mart is built
    old.attrs["cov"] = "missing"
    cat = {c["id"]: c for c in ST.catalogue(2025, old)}
    assert cat["fdprr_proxy"]["available"] and all(cat[c]["reason"] == ST.COV_NOT_BUILT for c in COVERAGE)
    sep = cat["separation_man"]
    assert sep["available"] is False and "one separation number a week" in sep["reason"]
    assert "separation_man" not in ST.fields(["WR"]) and {"man_routes", "routes_proxy", "touchdown_points_per_game"} <= set(ST.fields(["WR"]))


def test_a_copy_without_the_mart_answers_with_the_reason(monkeypatch):
    monkeypatch.setattr(ST, "missing_relations", lambda rels: list(rels))
    out = ST.with_coverage(_games({}).drop(columns=ST.COV_COLS), 2025, "REG")
    assert out.attrs["cov"] == "missing" and out[ST.COV_COLS].isna().all().all()
