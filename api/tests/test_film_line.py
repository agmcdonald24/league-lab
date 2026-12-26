"""Round 3: the box score beside the film — ``GET /api/player/{gsis}/film/line`` (league_lab_api/film_line.py) on the
marts' rows: the position's metrics, a real zero against a null, per-appearance averages with missing observations left
out metric by metric, target share as summed targets over summed independent team targets, snap share as METRICS.md's
mean of per-game shares, the sample size, the league's scoring. The SQL runs on the disposable Postgres of
``test_film_groups`` (skipped without it); the arithmetic is also checked without a database."""

from __future__ import annotations

from datetime import date

import pandas as pd
import pytest
from league_lab import clock

from league_lab_api import db, research
from league_lab_api import film_line as FL
from league_lab_api import prospects as PR

from .test_film_groups import COOK, DSN, STAR, _game, _run, build, needs_pg

LINE_KEYS = {"available", "gsis_id", "game_id", "position", "scoring", "season", "phase", "week", "sample_n",
             "sample_words", "metrics", "words"}
METRIC_KEYS = {"key", "label", "unit", "game", "season_avg", "n"}

GAMES = [
    _game(COOK, "2026_09_BUF_NE", 9, "RB", date(2026, 11, 2), played=False, carries=0, rushing_yards=0, targets=0,
          receptions=0, receiving_yards=0, team_targets=35, points_current_scoring=0.0),            # no appearance
    _game(COOK, "2026_10_BUF_MIA", 10, "RB", date(2026, 11, 9), carries=20, rushing_yards=100, targets=4, receptions=4,
          receiving_yards=40, team_targets=30, points_current_scoring=20.0),
    _game(COOK, "2026_11_BUF_NYJ", 11, "RB", date(2026, 11, 16), carries=10, rushing_yards=30, targets=0, receptions=0,
          receiving_yards=0, team_targets=28, points_current_scoring=3.0),                          # a real zero
    _game(COOK, "2026_12_BUF_KC", 12, "RB", date(2026, 11, 23), carries=14, rushing_yards=88, targets=None,
          receptions=None, receiving_yards=None, team_targets=31, points_current_scoring=None),     # unknown
    _game(COOK, "2026_17_BUF_NE", 17, "RB", date(2026, 12, 27), carries=1, rushing_yards=1),       # not played yet
    _game(COOK, "2025_12_BUF_KC", 12, "RB", date(2025, 11, 23), season=2025, carries=30, rushing_yards=300),
    _game(COOK, "2027_01_BUF_KC", 19, "RB", date(2027, 1, 10), season_type="POST", carries=9, rushing_yards=90),
    # the METRICS.md example: 10 of 20 then 2 of 40 targets is 12 / 60 = 20%, not 27.5%
    _game(STAR, "2026_01_DET_GB", 1, "WR", date(2026, 9, 7), targets=10, receptions=7, receiving_yards=90,
          team_targets=20, offense_snap_pct=0.9, points_current_scoring=16.0),
    _game(STAR, "2026_02_DET_CHI", 2, "WR", date(2026, 9, 14), targets=2, receptions=1, receiving_yards=8,
          team_targets=40, snaps_known=False, offense_snap_pct=None, points_current_scoring=1.8),
    _game(STAR, "2026_03_DET_MIN", 3, "WR", date(2026, 9, 21), targets=5, receptions=3, receiving_yards=30,
          team_targets=None, offense_snap_pct=0.7, points_current_scoring=6.0),
]
EXPECTED = [{"gsis_id": COOK, "game_id": "2026_10_BUF_MIA", "points_expected": 15.5},
            {"gsis_id": COOK, "game_id": "2026_11_BUF_NYJ", "points_expected": 9.5}]


@pytest.fixture
def pg(monkeypatch):
    build(games=GAMES, expected=EXPECTED)
    monkeypatch.setattr(db, "query", _run)
    monkeypatch.setattr(research, "reference_name", lambda: "Reference League")    # research reads its own pool
    PR.clear()
    clock.pin("2026-12-20T12:00:00Z")
    yield
    PR.clear()


def _m(d: dict) -> dict[str, dict]:
    return {m["key"]: m for m in d["metrics"]}


@needs_pg
def test_an_rb_line_real_zero_null_and_the_sample(client, pg):
    r = client.get(f"/api/player/{COOK}/film/line?game_id=2026_11_BUF_NYJ")
    assert r.status_code == 200, r.text
    d = r.json()
    assert set(d) == LINE_KEYS and d["available"] is True and d["position"] == "RB" and d["phase"] == "regular"
    assert d["season"] == 2026 and d["week"] == 11
    assert d["sample_n"] == 3 and "3 games" in d["sample_words"] and "weeks 10–12" in d["sample_words"]
    assert d["scoring"] == {"league": None, "name": "Half PPR", "reference": True}
    m = _m(d)
    assert list(m) == ["carries", "rushing_yards", "targets", "receptions", "receiving_yards", "fantasy_points",
                       "expected_points"]
    assert all(set(x) == METRIC_KEYS for x in d["metrics"])
    assert m["receptions"]["game"] == 0 and m["targets"]["game"] == 0                 # a real zero
    assert m["receptions"]["season_avg"] == 2.0 and m["receptions"]["n"] == 2        # week 12 unknown: left out
    assert m["carries"]["season_avg"] == round(44 / 3, 1) and m["carries"]["n"] == 3 # week 9 (no snap) and 17 (later) out
    assert m["fantasy_points"]["game"] == 3.0 and m["fantasy_points"]["season_avg"] == 11.5
    assert m["expected_points"]["game"] == 9.5 and m["expected_points"]["season_avg"] == 12.5
    e = client.get(f"/api/player/{COOK}/film/line?game_id=2026_12_BUF_KC").json()
    assert _m(e)["receptions"]["game"] is None and _m(e)["fantasy_points"]["game"] is None   # unknown stays null
    assert _m(e)["expected_points"]["game"] is None


@needs_pg
def test_a_wr_line_shares_over_independent_denominators(client, pg):
    d = client.get(f"/api/player/{STAR}/film/line?game_id=2026_02_DET_CHI").json()
    m = _m(d)
    assert list(m)[:5] == ["targets", "receptions", "receiving_yards", "target_share", "snap_share"]
    assert m["target_share"]["game"] == 0.05 and m["target_share"]["season_avg"] == 0.2 and m["target_share"]["n"] == 2
    assert m["snap_share"]["game"] is None and m["snap_share"]["season_avg"] == 0.8 and m["snap_share"]["n"] == 2
    assert m["targets"]["season_avg"] == round(17 / 3, 1) and d["sample_n"] == 3
    assert "expected_points" in m and m["expected_points"]["season_avg"] is None     # the mart, no row for him


@needs_pg
def test_postseason_and_missing_games(client, pg):
    d = client.get(f"/api/player/{COOK}/film/line?game_id=2027_01_BUF_KC").json()
    assert d["phase"] == "post" and d["sample_n"] == 1 and "postseason" in d["sample_words"]
    n = client.get(f"/api/player/{COOK}/film/line?game_id=2026_05_BUF_LV").json()
    assert n["available"] is True and n["metrics"] == [] and n["words"] == FL.NO_GAME_WORDS
    assert client.get(f"/api/player/{COOK}/film/line?game_id=bad").status_code == 400
    assert client.get(f"/api/player/{COOK}/film/line").status_code == 400
    assert client.get("/api/player/bob/film/line?game_id=2026_11_BUF_NYJ").status_code == 404


@needs_pg
def test_the_league_scoring(client, pg, monkeypatch):
    class Ctx:
        league_id, league_name = "111", "League of Scrubs"
    monkeypatch.setattr(research, "context", lambda lg, source=None: Ctx())
    monkeypatch.setattr(research, "league_games", lambda ctx, season, gsis: pd.DataFrame(
        [{"game_id": "2026_10_BUF_MIA", "points": 24.0, "points_expected": 18.0, "expected_known": True},
         {"game_id": "2026_11_BUF_NYJ", "points": 3.5, "points_expected": 7.0, "expected_known": False}]))
    d = client.get(f"/api/player/{COOK}/film/line?game_id=2026_11_BUF_NYJ&league=111").json()
    assert d["scoring"] == {"league": "111", "name": "League of Scrubs", "reference": False}
    m = _m(d)
    assert m["fantasy_points"]["game"] == 3.5 and m["fantasy_points"]["season_avg"] == round(27.5 / 2, 2)
    assert m["expected_points"]["game"] is None
    # known for one of the two games with points: no average beside theirs, and the words say so
    assert m["expected_points"]["season_avg"] is None and m["expected_points"]["n"] == 1
    assert d["sample_words"].endswith("Expected points are known for 1 of the 2, so their average is left out")


@needs_pg
def test_a_reference_key_is_named_by_its_scoring(client, pg, monkeypatch):
    """Browsing without a league never names a real one."""
    class Ctx:
        league_id, league_name = "ref:ppr", "League of Scrubs"
    monkeypatch.setattr(research, "context", lambda lg, source=None: Ctx())
    monkeypatch.setattr(research, "league_games", lambda ctx, season, gsis: pd.DataFrame(
        [{"game_id": "2026_11_BUF_NYJ", "points": 3.5, "points_expected": 7.0, "expected_known": True}]))
    d = client.get(f"/api/player/{COOK}/film/line?game_id=2026_11_BUF_NYJ&league=ref:ppr").json()
    assert d["scoring"] == {"league": "ref:ppr", "name": "PPR", "reference": True}


@needs_pg
def test_no_expected_mart_omits_the_metric(client, pg):
    import psycopg
    with psycopg.connect(DSN, autocommit=True) as c:
        c.execute("drop table analytics.mart_player_expected_points")
    PR.clear()
    d = client.get(f"/api/player/{COOK}/film/line?game_id=2026_11_BUF_NYJ").json()
    assert "expected_points" not in _m(d) and _m(d)["fantasy_points"]["game"] == 3.0


def test_the_arithmetic_without_a_database():
    sel = {"targets": 0, "receptions": 0, "receiving_yards": 0, "team_targets": 0, "snaps_known": True,
           "offense_snap_pct": 0.0, "points": 0.0}
    m = {x["key"]: x for x in FL.metrics_for("TE", sel, [sel], False)}
    assert m["targets"]["game"] == 0 and m["targets"]["season_avg"] == 0.0
    assert m["target_share"]["game"] is None and m["target_share"]["season_avg"] is None   # zero denominator → null
    assert m["snap_share"]["game"] == 0.0 and "expected_points" not in m
    q = {x["key"] for x in FL.metrics_for("QB", {}, [], True)}
    assert q == {"attempts", "passing_yards", "passing_tds", "passing_interceptions", "rushing_yards",
                 "fantasy_points", "expected_points"}
    assert [x["key"] for x in FL.metrics_for("K", {}, [], False)] == ["fantasy_points"]
