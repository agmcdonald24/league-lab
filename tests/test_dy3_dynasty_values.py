"""DY-3 (Iteration 39): DynastyProcess's dynasty values (league_lab.dynasty_values) on the fixture excerpt
(api/tests/fixtures/ff/values.csv, from api/tests/fixtures/ff/make_dy3_fixtures.py): the parse, identity through the
id table's fantasypros_id (never a name), the two flavours, the picks' labels, the download rule, the unmapped rows."""

from __future__ import annotations

import csv
from pathlib import Path

import pytest

from league_lab import dynasty_values as DV
from league_lab import player_ids as PI

ROOT = Path(__file__).resolve().parents[1]
FF = ROOT / "api" / "tests" / "fixtures" / "ff"
VALUES = FF / "values.csv"
IDS = FF / "db_playerids.csv"


@pytest.fixture(autouse=True)
def _fixture_files(monkeypatch):
    monkeypatch.setenv(PI.CSV_ENV, str(IDS))
    monkeypatch.setenv(DV.CSV_ENV, str(VALUES))
    PI.reset()
    DV.reset()
    yield
    PI.reset()
    DV.reset()


def test_the_id_table_carries_the_fantasypros_id():
    t = PI.table()
    r = t.row_by_fp("17298")                       # Josh Allen's FantasyPros id in the real table
    assert r is not None and r["name"] == "Josh Allen" and r["sleeper_id"] == "4984" and r["gsis_id"] == "00-0034857"
    assert t.row_by_fp("no-such-id") is None and t.row_by_fp(None) is None
    assert PI.duplicates(t)["fantasypros_id"] == []


def test_read_maps_every_row_by_id_and_quarantines_the_unknown():
    t = DV.read(VALUES)
    raw = list(csv.DictReader(VALUES.open(newline="", encoding="utf-8")))
    n_players = sum(1 for r in raw if r["pos"] != "PICK")
    assert t.rows == len(raw) and len(t.players) + len(t.unmapped) == n_players and len(t.picks) == 85
    assert len(t.unmapped) == 3 and all(p.sleeper_id is None for p in t.unmapped)
    assert all(p.sleeper_id or p.gsis_id for p in t.players)
    assert t.scrape_date == "2026-12-11"
    allen = t.for_sleeper("4984")
    assert allen is not None and allen.name == "Josh Allen" and allen.position == "QB"
    assert allen.value_1qb == 6846 and allen.value_sf == 10136 and allen.ecr_pos == 1 and allen.draft_year == 2018
    assert t.for_gsis("00-0034857") is allen and t.by_fp["17298"] is allen
    assert t.for_sleeper("nobody") is None and t.for_sleeper(None) is None


def test_ranked_by_flavour_and_position():
    t = DV.read(VALUES)
    one = t.ranked("1qb")
    sf = t.ranked("sf")
    assert [p.value_1qb for p in one] == sorted((p.value_1qb for p in one), reverse=True)
    assert [p.value_sf for p in sf] == sorted((p.value_sf for p in sf), reverse=True)
    assert one[0].name == "Jaxon Smith-Njigba" and sf[0].name == "Josh Allen"          # superflex moves the QBs up
    qbs = t.ranked("sf", "QB")
    assert qbs and all(p.position == "QB" for p in qbs) and qbs[0].name == "Josh Allen"
    assert t.ranked("nonsense") == one                                                   # an unknown flavour is 1QB


def test_a_season_of_picks_closes_at_kickoff():
    from datetime import UTC, date, datetime
    assert DV.kickoff_day(2025) == date(2025, 9, 4) and DV.kickoff_day(2026) == date(2026, 9, 10)
    assert DV.pick_season(datetime(2026, 9, 9, 23, tzinfo=UTC)) == 2026
    assert DV.pick_season(datetime(2026, 9, 10, tzinfo=UTC)) == 2027 == DV.pick_season(datetime(2026, 12, 25, tzinfo=UTC))
    assert DV.pick_season(datetime(2027, 1, 2, tzinfo=UTC)) == 2027


def test_pick_labels():
    assert DV.parse_pick("2026 Pick 1.01") == (2026, 1, 1, None)
    assert DV.parse_pick("2026 Pick 3.12") == (2026, 3, 12, None)
    assert DV.parse_pick("2027 Early 1st") == (2027, 1, None, "early")
    assert DV.parse_pick("2027 Mid 2nd") == (2027, 2, None, "mid")
    assert DV.parse_pick("2027 Late 3rd") == (2027, 3, None, "late")
    assert DV.parse_pick("2028 4th") == (2028, 4, None, None)
    assert DV.parse_pick("Round 1") is None and DV.parse_pick("") is None
    t = DV.read(VALUES)
    p = t.pick(2026, 1, 1)
    assert p is not None and p.value_1qb == 6336 and p.value_sf == 7724 and p.label == "2026 Pick 1.01"
    assert t.pick(2027, 1, None, "early") is not None and t.pick(2028, 4) is not None and t.pick(2030, 1) is None
    ranked = t.picks_ranked("sf", first_season=2026)
    assert ranked[0].label == "2026 Pick 1.01" and [x.value_sf for x in ranked] == sorted((x.value_sf for x in ranked), reverse=True)


def test_flavour_for_slots():
    assert DV.flavour_for(["QB", "RB", "RB", "WR", "WR", "TE", "FLEX", "BN"]) == "1qb"
    assert DV.flavour_for(["QB", "RB", "WR", "TE", "FLEX", "SUPER_FLEX"]) == "sf"
    assert DV.flavour_for(["QB", "QB", "RB", "WR"]) == "sf"
    assert DV.flavour_for(["super_flex", "qb"]) == "sf"
    assert DV.flavour_for([]) == "1qb" and DV.flavour_for(None) == "1qb"


def test_the_dicts_carry_the_flavour_asked():
    t = DV.read(VALUES)
    d = DV.player_dict(t.for_sleeper("4984"), "sf")
    assert d["value"] == 10136 and d["ecr"] == 1.5 and d["flavour"] == "sf" and d["value_1qb"] == 6846
    k = DV.pick_dict(t.pick(2026, 1, 1), "1qb")
    assert k["value"] == 6336 and k["season"] == 2026 and k["round"] == 1 and k["slot"] == 1


def test_table_reads_the_env_file_and_reloads_when_it_changes(tmp_path, monkeypatch):
    f = tmp_path / "v.csv"
    f.write_text(VALUES.read_text())
    monkeypatch.setenv(DV.CSV_ENV, str(f))
    t = DV.table()
    assert t.path == f and len(t.players) > 100 and DV.table() is t
    rows = VALUES.read_text().splitlines()
    f.write_text("\n".join(rows[:2]) + "\n")
    import os
    os.utime(f, (f.stat().st_mtime + 5, f.stat().st_mtime + 5))
    t2 = DV.table()
    assert t2 is not t and len(t2.players) == 1


def test_no_file_is_an_empty_table(monkeypatch, tmp_path):
    monkeypatch.setenv(DV.CSV_ENV, str(tmp_path / "missing.csv"))
    t = DV.table()
    assert t.players == [] and t.picks == [] and t.for_sleeper("4984") is None and t.ranked() == []


def test_download_rule_fetches_once_a_day_and_keeps_the_last_copy(tmp_path, monkeypatch):
    monkeypatch.delenv(DV.CSV_ENV)
    monkeypatch.setenv("LEAGUE_LAB_CACHE_DIR", str(tmp_path))
    calls: list[str] = []
    body = VALUES.read_bytes()

    def fetch(url, timeout):
        calls.append(url)
        return body
    clock = [1_000_000.0]
    p = DV.download_if_stale(fetch=fetch, wall=lambda: clock[0])
    assert p == tmp_path / DV.FILE and p.read_bytes() == body and calls == [DV.CSV_URL]
    import os
    os.utime(p, (clock[0], clock[0]))
    assert DV.download_if_stale(fetch=fetch, wall=lambda: clock[0] + 3600) == p and len(calls) == 1   # fresh: no call
    clock[0] += 2 * DV.MAX_AGE_S

    def broken(url, timeout):
        calls.append(url)
        raise TimeoutError("no network")
    assert DV.download_if_stale(fetch=broken, wall=lambda: clock[0]) == p and len(calls) == 2      # kept the last copy

    def wrong(url, timeout):
        return b"<html>not a csv</html>"
    assert DV.download_if_stale(fetch=wrong, wall=lambda: clock[0]) == p and p.read_bytes() == body   # not the file: kept


def test_no_copy_and_no_network_is_none(tmp_path, monkeypatch):
    monkeypatch.delenv(DV.CSV_ENV)
    monkeypatch.setenv("LEAGUE_LAB_CACHE_DIR", str(tmp_path))

    def broken(url, timeout):
        raise TimeoutError("no network")
    assert DV.download_if_stale(fetch=broken) is None
