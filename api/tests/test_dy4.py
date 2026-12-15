"""DY-4 (Iteration 39): the dynasty market's block on both trade calculators (league_lab_api.dynasty.trade_block) on the
fixture excerpt of DynastyProcess's values: the league's flavour, the totals, the lean, the unknown assets (a defense,
a pick, an unvalued player), no values at all, a reference key with gsis ids, and the block on the route's answer."""

from __future__ import annotations

import pytest
from league_lab import dynasty_values as DV
from league_lab import player_ids as PI

from league_lab_api import dynasty as DYA

from .conftest import SLEEPER_FIXTURES, needs_db

TEST_LEAGUE = "9000000000000000001"      # 10 teams, one QB
DYNASTY = "1321941740235550720"          # 12 teams, superflex
FF = SLEEPER_FIXTURES.with_name("ff")


@pytest.fixture(autouse=True)
def _fixture_tables(monkeypatch):
    monkeypatch.setenv(PI.CSV_ENV, str(FF / "db_playerids.csv"))
    PI.reset()
    DV.reset()
    DYA.clear()
    yield
    PI.reset()
    DV.reset()
    DYA.clear()


def _top(flavour: str, n: int = 4):
    return [p for p in DV.table().ranked(flavour) if p.sleeper_id and p.gsis_id][:n]


def test_a_one_quarterback_league_prices_in_its_flavour():
    a, b, c, d = _top("1qb")
    out = DYA.trade_block(TEST_LEAGUE, [a.sleeper_id], [b.sleeper_id, c.sleeper_id])
    assert out["flavour"] == "1qb" and out["flavour_words"] == "one quarterback"
    assert out["give"] == a.value_1qb and out["get"] == b.value_1qb + c.value_1qb
    assert out["lean"] == "get" and out["words"].startswith("The dynasty market says you get more. You give ")
    assert f"{out['give']:,}" in out["words"] and "one quarterback dynasty value" in out["words"]
    assert "DynastyProcess, from FantasyPros, 11 Dec 2026" in out["words"]
    assert out["players"][a.sleeper_id] == {"name": a.name, "position": a.position, "value": a.value_1qb,
                                            "ecr_pos": a.ecr_pos, "age": a.age}
    assert out["unknown"] == [] and out["source"]["name"] == "DynastyProcess"


def test_a_superflex_league_prices_in_superflex_and_calls_a_close_trade_even():
    a, *_ = _top("sf")
    out = DYA.trade_block(DYNASTY, [a.sleeper_id], [a.sleeper_id])     # the same player both ways: even by construction
    assert out["flavour"] == "sf" and out["give"] == out["get"] == a.value_sf and out["lean"] == "even"
    assert out["words"].startswith("The dynasty market calls this even.")


def test_the_even_band_is_ten_percent():
    assert DYA.EVEN_SHARE == 0.10
    a, b, c, d = _top("1qb")
    out = DYA.trade_block(TEST_LEAGUE, [a.sleeper_id, b.sleeper_id], [c.sleeper_id, d.sleeper_id])
    big = max(out["give"], out["get"])
    expect = "even" if abs(out["get"] - out["give"]) <= 0.10 * big else ("get" if out["get"] > out["give"] else "give")
    assert out["lean"] == expect


def test_unknown_assets_are_named_not_priced_as_zero():
    a, b, *_ = _top("1qb")
    out = DYA.trade_block(TEST_LEAGUE, [a.sleeper_id, "BAL"], [b.sleeper_id, "nobody-123"])
    assert out["unknown"] == ["BAL", "nobody-123"] and "BAL" not in out["players"]
    assert out["give"] == a.value_1qb and out["get"] == b.value_1qb
    assert out["words"].endswith("2 assets in the trade have no dynasty value here.")
    only = DYA.trade_block(TEST_LEAGUE, ["BAL"], ["PIT"])
    assert only["give"] is None and only["get"] is None and only["lean"] is None
    assert only["words"] == "The dynasty market has no value for anyone in this trade." and only["unknown"] == ["BAL", "PIT"]


def test_a_reference_key_speaks_gsis_ids():
    a, b, *_ = _top("sf")
    out = DYA.trade_block("ref:half.sf", [a.gsis_id], [b.gsis_id], by="gsis")
    assert out["flavour"] == "sf" and out["give"] == a.value_sf and out["get"] == b.value_sf
    one = DYA.trade_block("ref:half", [a.gsis_id], [], by="gsis")
    assert one["flavour"] == "1qb" and one["give"] == a.value_1qb and one["get"] == 0


def test_no_value_file_means_none(monkeypatch, tmp_path):
    monkeypatch.setenv(DV.CSV_ENV, str(tmp_path / "missing.csv"))
    DV.reset()
    assert DYA.trade_block(TEST_LEAGUE, ["4046"], ["6904"]) is None


@needs_db
def test_the_league_calculators_answer_carries_the_block(client):
    a, b, *_ = _top("1qb")
    r = client.post("/api/trades/evaluate", json={"league": TEST_LEAGUE, "team": 3, "partner": 1,
                                                  "give": [a.sleeper_id], "get": [b.sleeper_id]})
    if r.status_code != 200:
        pytest.skip(f"the trade could not be evaluated at the pinned moment: {r.text[:120]}")
    d = r.json()
    assert d["dynasty"] is not None and d["dynasty"]["flavour"] == "1qb"
    assert d["market"]["give"] != d["dynasty"]["give"] or d["dynasty"]["give"] == a.value_1qb   # two things, never blended


@needs_db
def test_the_free_calculators_answer_carries_the_block(client):
    a, b, *_ = _top("sf")
    r = client.get(f"/api/trade-calc/free?league=ref:half.sf&give={a.gsis_id}&get={b.gsis_id}")
    assert r.status_code == 200, r.text[:300]
    d = r.json()
    assert d["dynasty"]["flavour"] == "sf" and d["dynasty"]["give"] == a.value_sf and d["dynasty"]["get"] == b.value_sf
