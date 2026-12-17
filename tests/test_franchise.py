"""The franchise balance sheet, the age view and the dated snapshots (docs/DYNASTY.md § 9–10).

On the recorded fixtures (``api/tests/fixtures``: the synthetic Test Dynasty league with traded picks, the house dynasty
league with a taxi squad and injured reserve, the redraft Test League) and small hand-made cases: the splits
reconcile to the total, the positional subtotals sum to the player subtotal, a player is counted once, an unpriced
asset is never a 0, a range is never a midpoint, a comparison reads two snapshots and reconciles. With a scratch
Postgres (``LEAGUE_LAB_TEST_PG_DSN``, an owner's connection string): the SQL file is idempotent, the recorder inserts,
leaves an unchanged night as one row and replaces a same-day row, and the app role can read and cannot write.
"""

from __future__ import annotations

import copy
import importlib.util
import json
import os
from pathlib import Path

import pytest

from league_lab import anyleague as A
from league_lab import dynasty_values as DV
from league_lab import franchise_value as FV
from league_lab import lineup as L
from league_lab import player_ids as PI
from league_lab import value_snapshots as VS

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "api" / "tests" / "fixtures"
SQL_FILE = ROOT / "scripts" / "hosted_franchise.sql"
DSN = os.environ.get("LEAGUE_LAB_TEST_PG_DSN")
TEST_DYNASTY, REAL_DYNASTY, REDRAFT = "9000000000000000031", "1321941740235550720", "9000000000000000001"


def _script():
    spec = importlib.util.spec_from_file_location("franchise_snapshot", ROOT / "scripts" / "franchise_snapshot.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


S = _script()


@pytest.fixture(autouse=True)
def _fixtures(monkeypatch):
    monkeypatch.setenv(A.FIXTURES_ENV, str(FIX / "sleeper"))
    monkeypatch.setenv(PI.CSV_ENV, str(FIX / "ff" / "db_playerids.csv"))
    monkeypatch.setenv(DV.CSV_ENV, str(FIX / "ff" / "values.csv"))
    PI.reset()
    DV.reset()
    yield
    PI.reset()
    DV.reset()


def _read(league: str, flavour: str | None = None):
    cl, t = A.sleeper(), DV.table()
    lg, rosters = cl.league(league), cl.rosters(league)
    names = {rid: n["team_name"] for rid, n in A.team_names(rosters, cl.users(league)).items()}
    fl = flavour or DV.flavour_for(lg["roster_positions"])
    raw = FV.raw_inventory(cl, league, lg, rosters)
    inv = {"available": raw["available"], **FV.priced_inventory(raw, t.picks, fl, names, [r["roster_id"] for r in rosters])}
    return lg, rosters, names, t, fl, raw, inv, FV.sheet(lg, rosters, names, t.for_sleeper, fl, inv, valuation_date=t.scrape_date)


# ------------------------------------------------------------------------------------------------ the balance sheet
@pytest.mark.parametrize("league", [TEST_DYNASTY, REAL_DYNASTY, REDRAFT])
def test_the_splits_reconcile_to_the_total(league):
    lg, rosters, _names, t, fl, _raw, inv, sh = _read(league)
    assert sh["available"] and sh["flavour"] == fl and sh["valuation_date"] == t.scrape_date == "2026-12-11"
    assert len(sh["rosters"]) == len(rosters)
    for x in sh["rosters"]:
        pl, pk, tot = x["players"], x["picks"], x["total"]
        assert pl["starters"]["value"] + pl["bench"]["value"] + pl["taxi"]["value"] == pl["value"]
        assert pl["starters"]["n"] + pl["bench"]["n"] + pl["taxi"]["n"] == pl["n_valued"] == len(x["assets"])
        assert sum(b["value"] for b in pl["by_position"]) == pl["value"] and sum(b["n"] for b in pl["by_position"]) == pl["n_valued"]
        assert sum(a["value"] for a in x["assets"]) == pl["value"]
        assert pl["n_valued"] + pl["n_unpriced"] == pl["n_players"] and len(pl["unpriced_ids"]) == pl["n_unpriced"]
        assert pk["available"] and tot["includes_picks"]
        assert tot["value_min"] == pl["value"] + (pk["value_min"] or 0) and tot["value_max"] == pl["value"] + (pk["value_max"] or 0)
        assert tot["exact"] == (tot["value_min"] == tot["value_max"])
        own = [p for p in inv["picks"] if p["owner_roster_id"] == x["roster_id"]]
        assert pk["n"] == len(own) and pk["priced"] + pk["unpriced"] == pk["n"]
        assert (pk["value_min"] or 0) == sum(p["price"]["min"] or 0 for p in own)
        assert (pk["value_max"] or 0) == sum(p["price"]["max"] or 0 for p in own)
    assert sorted(x["players"]["rank"] for x in sh["rosters"]) == list(range(1, len(rosters) + 1))
    by_rank = sorted(sh["rosters"], key=lambda x: x["players"]["rank"])
    assert [x["players"]["value"] for x in by_rank] == sorted((x["players"]["value"] for x in by_rank), reverse=True)


def test_the_fixture_numbers_of_one_team():
    """Test Dynasty, roster 1 (Aces), superflex, values of 11 Dec 2026: the reconciliation the docs quote."""
    *_x, sh = _read(TEST_DYNASTY)
    x = next(r for r in sh["rosters"] if r["roster_id"] == 1)
    assert (x["players"]["value"], x["players"]["n_valued"], x["players"]["n_players"]) == (55682, 18, 19)
    assert (x["picks"]["value_min"], x["picks"]["value_max"], x["picks"]["n"]) == (4172, 17324, 7)
    assert (x["total"]["value_min"], x["total"]["value_max"]) == (55682 + 4172, 55682 + 17324) == (59854, 73006)
    assert (x["players"]["starters"]["value"], x["players"]["bench"]["value"], x["players"]["taxi"]["value"]) == (44557, 11125, 0)
    assert x["players"]["rank"] == 2 and x["combined_rank"] == {"min": 1, "max": 2}       # a range of totals, a range of ranks


def test_starters_are_a_legal_lineup_and_taxi_never_starts():
    lg, rosters, *_x, sh = _read(REAL_DYNASTY)
    slots, _ignored = L.parse_slots(lg["roster_positions"])
    elig = {s.label: s.elig for s in slots}
    assert any(x["players"]["taxi"]["n"] for x in sh["rosters"])              # the house league has taxi squads
    for x, r in zip(sorted(sh["rosters"], key=lambda x: x["roster_id"]), sorted(rosters, key=lambda r: r["roster_id"]), strict=True):
        seats = x["players"]["starters"]["slots"]
        assert len({s["sleeper_id"] for s in seats}) == len(seats) <= len(slots)
        assert all(s["position"] in elig[s["slot"]] for s in seats)
        taxi = set(r.get("taxi") or [])
        assert not taxi & {s["sleeper_id"] for s in seats}
        assert {a["sleeper_id"] for a in x["assets"] if a["group"] == "taxi"} == taxi & {a["sleeper_id"] for a in x["assets"]}
        # the best legal lineup: nobody on the bench is worth more than a starter in a slot he could take
        for b in (a for a in x["assets"] if a["group"] == "bench"):
            assert all(s["value"] >= b["value"] for s in seats if b["position"] in elig[s["slot"]])
        if len(seats) == len(slots):                                             # superflex: the slot took the best left
            assert x["players"]["starters"]["empty_slots"] == []
    redraft = _read(REDRAFT)[-1]
    assert all(x["players"]["starters"]["empty_slots"] == ["K", "DEF"] for x in redraft["rosters"])   # the market prices no K / DEF


class _P:
    def __init__(self, fp, name, pos, v, age=None):
        self.fp_id, self.name, self.position, self.team, self.age, self.gsis_id, self._v = fp, name, pos, None, age, None, v

    def value(self, _fl):
        return self._v


def _mini(rosters, table, slots=("QB", "RB", "WR", "FLEX", "SUPER_FLEX", "BN"), picks=None):
    return FV.sheet({"roster_positions": list(slots)}, rosters, {r["roster_id"]: f"T{r['roster_id']}" for r in rosters},
                    lambda pid: table.get(str(pid)), "sf", picks, valuation_date="2026-12-11")


def test_a_player_counts_once():
    hill = _P("9", "Two Way", "TE", 700, 30.0)                    # listed at two positions upstream: one row reaches him
    table = {"1": _P("1", "A Qb", "QB", 5000, 25.0), "2": hill, "2b": hill, "3": _P("3", "A Wr", "WR", 3000, 22.0)}
    sh = _mini([{"roster_id": 1, "players": ["1", "2", "2", "2b", "3", "77"]}], table)
    pl = sh["rosters"][0]["players"]
    assert pl["value"] == 8700 and pl["n_valued"] == 3 and pl["n_unpriced"] == 1 and pl["unpriced_ids"] == ["77"]
    assert sum(b["value"] for b in pl["by_position"]) == 8700 and [b["n"] for b in pl["by_position"]] == [1, 0, 1, 1]
    assert pl["starters"]["value"] + pl["bench"]["value"] + pl["taxi"]["value"] == 8700
    # the tight end starts in the flex or the superflex slot (legal), never twice
    assert sorted(s["name"] for s in pl["starters"]["slots"]) == ["A Qb", "A Wr", "Two Way"]


def test_unpriced_is_never_zero_and_a_range_is_never_a_midpoint():
    table = {"1": _P("1", "A", "QB", 5000, 25.0), "2": _P("2", "B", "RB", 4000, 24.0)}
    rosters = [{"roster_id": 1, "players": ["1", "K1"]}, {"roster_id": 2, "players": ["2"]}]
    picks = {"available": True, "rosters": [
        {"roster_id": 1, "n": 3, "priced": 2, "unpriced": 1, "value_min": 900, "value_max": 2500, "complete": False},
        {"roster_id": 2, "n": 1, "priced": 1, "unpriced": 0, "value_min": 700, "value_max": 700, "complete": True}]}
    sh = _mini(rosters, table, picks=picks)
    one = next(x for x in sh["rosters"] if x["roster_id"] == 1)
    assert (one["total"]["value_min"], one["total"]["value_max"], one["total"]["exact"]) == (5900, 7500, False)
    assert one["total"]["unpriced_picks"] == 1 and one["total"]["unpriced_players"] == 1
    assert "value" not in one["total"]                                          # no single invented number
    assert sh["combined_rank"]["available"] is False and sh["combined_rank"]["reason"] == "picks_unpriced"
    assert sh["combined_rank"]["unpriced_picks"] == 1 and all(x["combined_rank"] is None for x in sh["rosters"])
    assert [x["players"]["rank"] for x in sorted(sh["rosters"], key=lambda x: x["roster_id"])] == [1, 2]   # player-only stands
    picks["rosters"][0].update(unpriced=0, priced=3, complete=True)
    sh = _mini(rosters, table, picks=picks)
    assert sh["combined_rank"]["available"] and sh["combined_rank"]["exact"] is False
    ranks = {x["roster_id"]: x["combined_rank"] for x in sh["rosters"]}
    assert ranks == {1: {"min": 1, "max": 1}, 2: {"min": 2, "max": 2}}           # 5,900–7,500 is above 4,700 at both ends
    none = _mini(rosters, table, picks=None)
    assert none["combined_rank"]["reason"] == "no_pick_inventory"
    assert all(not x["total"]["includes_picks"] and x["picks"]["value_min"] is None for x in none["rosters"])


def test_overlapping_ranges_give_a_rank_range():
    table = {"1": _P("1", "A", "QB", 5000), "2": _P("2", "B", "RB", 5200)}
    rosters = [{"roster_id": 1, "players": ["1"]}, {"roster_id": 2, "players": ["2"]}]
    picks = {"available": True, "rosters": [
        {"roster_id": 1, "n": 1, "priced": 1, "unpriced": 0, "value_min": 100, "value_max": 900, "complete": True},
        {"roster_id": 2, "n": 1, "priced": 1, "unpriced": 0, "value_min": 100, "value_max": 100, "complete": True}]}
    sh = _mini(rosters, table, picks=picks)
    assert {x["roster_id"]: x["combined_rank"] for x in sh["rosters"]} == {1: {"min": 1, "max": 2}, 2: {"min": 1, "max": 2}}


# ------------------------------------------------------------------------------------------------ the age view
def test_the_age_view_weights_by_value_and_says_its_coverage():
    table = {"1": _P("1", "Old Qb", "QB", 6000, 31.0), "2": _P("2", "Young Qb", "QB", 2000, 23.0),
             "3": _P("3", "Wr", "WR", 4000, 25.5), "4": _P("4", "No Age", "WR", 1000, None)}
    age = _mini([{"roster_id": 1, "players": ["1", "2", "3", "4"]}], table)["rosters"][0]["age"]
    qb = next(g for g in age["by_position"] if g["position"] == "QB")
    assert qb["weighted_age"] == round((6000 * 31.0 + 2000 * 23.0) / 8000, 1) == 29.0     # not the plain mean, 27.0
    assert (qb["n_used"], qb["n_priced"]) == (2, 2)
    assert {b["key"]: b["share"] for b in qb["bands"]} == {"u24": 0.25, "24_26": 0.0, "27_29": 0.0, "30p": 0.75}
    wr = next(g for g in age["by_position"] if g["position"] == "WR")
    assert (wr["n_used"], wr["n_priced"], wr["value_used"], wr["value_priced"]) == (1, 2, 4000, 5000)   # one has no age
    assert wr["weighted_age"] == 25.5 and {b["key"]: b["share"] for b in wr["bands"]}["24_26"] == 1.0
    te = next(g for g in age["by_position"] if g["position"] == "TE")
    assert te["weighted_age"] is None and all(b["share"] is None for b in te["bands"])           # nobody: unknown, not 0
    o = age["overall"]
    assert (o["n_used"], o["n_priced"]) == (3, 4) and o["weighted_age"] == round((6000 * 31 + 2000 * 23 + 4000 * 25.5) / 12000, 1)
    assert abs(sum(b["share"] for b in o["bands"]) - 1.0) < 1e-9
    assert FV.band_of(23.9) == "u24" and FV.band_of(24.0) == "24_26" and FV.band_of(30.0) == "30p" and FV.band_of(None) is None


def test_the_age_view_on_the_fixtures_covers_every_priced_player():
    for league in (TEST_DYNASTY, REAL_DYNASTY):
        sh = _read(league)[-1]
        for x in sh["rosters"]:
            o = x["age"]["overall"]
            assert o["n_priced"] == x["players"]["n_valued"] and o["value_priced"] == x["players"]["value"]
            assert sum(g["n_priced"] for g in x["age"]["by_position"]) == o["n_priced"]
            assert sum(b["value"] for b in o["bands"]) == o["value_used"] <= o["value_priced"]


# ------------------------------------------------------------------------------------------------ the snapshots
def test_a_snapshot_carries_the_sheet_and_every_asset():
    lg, rosters, _n, t, fl, raw, inv, sh = _read(TEST_DYNASTY)
    s = VS.snapshot(sh, inv, league_key=TEST_DYNASTY, taken_on="2026-12-17", source={**DV.SOURCE, "scrape_date": t.scrape_date},
                    season=int(lg["season"]), exercised=raw["exercised"])
    assert (s["flavour"], s["scale"], s["scrape_date"], s["teams"], s["taken_on"]) == ("sf", VS.SCALE, "2026-12-11", 6, "2026-12-17")
    one = next(r for r in s["rosters"] if r["roster_id"] == 1)
    assert (one["player_value"], one["capital_min"], one["capital_max"], one["total_min"], one["total_max"]) == (55682, 4172, 17324, 59854, 73006)
    assert len(s["assets"]["players"]) == sum(len(dict.fromkeys(r["players"])) for r in rosters)
    assert sum(a["v"] or 0 for a in s["assets"]["players"] if a["r"] == 1) == 55682
    assert len(s["assets"]["picks"]) == 36 and all(e["k"] and e["id"] for e in s["assets"]["exercised"])
    assert {e["k"][:4] for e in s["assets"]["exercised"]} <= {"2025", "2026"}          # the last two drafts only
    same = S.build(TEST_DYNASTY, "2026-12-18")
    assert same["content_key"] == s["content_key"] and same["taken_on"] == "2026-12-18"   # the day is not content
    assert S.build(REDRAFT, "2026-12-17") is None and S.build(REDRAFT, "2026-12-17", any_type=True)["flavour"] == "1qb"
    assert len(json.dumps(s, separators=(",", ":"))) < 262144


def _snap(day, players, picks=(), exercised=(), flavour="sf", scale=VS.SCALE, league="L"):
    rosters = {}
    for p in players:
        r = rosters.setdefault(p["r"], {"roster_id": p["r"], "team_name": f"T{p['r']}", "player_value": 0, "n_valued": 0,
                                        "n_players": 0, "capital_min": 0, "capital_max": 0, "rank": 1,
                                        "combined_rank_min": None, "combined_rank_max": None})
        r["n_players"] += 1
        if p["v"] is not None:
            r["player_value"] += p["v"]
            r["n_valued"] += 1
    for k in picks:
        r = rosters.setdefault(k["r"], {"roster_id": k["r"], "team_name": f"T{k['r']}", "player_value": 0, "n_valued": 0,
                                        "n_players": 0, "capital_min": 0, "capital_max": 0, "rank": 1,
                                        "combined_rank_min": None, "combined_rank_max": None})
        r["capital_min"] += k["lo"] or 0
        r["capital_max"] += k["hi"] or 0
    return {"version": 1, "league_key": league, "taken_on": day, "flavour": flavour, "scale": scale, "scrape_date": day,
            "rosters": list(rosters.values()),
            "assets": {"players": list(players), "picks": list(picks), "exercised": list(exercised)}}


def _pl(pid, r, v, name=None, pos="WR"):
    return {"id": pid, "r": r, "v": v, "n": name or f"P{pid}", "p": pos}


def _pk(key, r, lo, hi, st="range"):
    return {"k": key, "r": r, "lo": lo, "hi": hi, "st": st, "l": key}


def test_the_comparison_separates_every_kind_of_change_and_reconciles():
    a = _snap("2026-12-10", [_pl("1", 1, 5000), _pl("2", 1, 3000), _pl("3", 1, 800), _pl("4", 1, None), _pl("5", 1, 400),
                             _pl("9", 2, 2500)],
              picks=[_pk("2027-1-1", 1, 3000, 6000), _pk("2027-1-2", 1, 3000, 6000), _pk("2027-2-1", 1, 900, 900, "round"),
                     _pk("2027-3-1", 1, None, None, "unpriced"), _pk("2027-2-5", 1, 800, 1500)])
    b = _snap("2027-05-20", [_pl("1", 1, 5600), _pl("2", 2, 3100), _pl("4", 1, 150), _pl("5", 1, None), _pl("9", 1, 2700),
                             _pl("50", 1, 4100, "Rookie One"), _pl("51", 2, 3900, "Rookie Two")],
              picks=[_pk("2027-2-1", 1, 1000, 1000, "round"), _pk("2027-3-1", 1, 200, 200, "round"), _pk("2028-1-4", 1, 2000, 5000)],
              exercised=[{"k": "2027-1-1", "id": "50", "r": 1}, {"k": "2027-1-2", "id": "51", "r": 1}])
    c = VS.compare(a, b, 1)
    assert c["available"] and (c["from"], c["to"]) == ("2026-12-10", "2027-05-20")
    assert [(r["id"], r["change"]) for r in c["retained"]["rows"]] == [("1", 600)] and c["retained"]["change"] == 600
    assert [r["id"] for r in c["incoming"]["rows"]] == ["9"] and c["incoming"]["value"] == 2700
    assert [(r["id"], r["value"], r["now_roster_id"]) for r in c["outgoing"]["rows"]] == [("2", 3000, 2), ("3", 800, None)]
    # the pick he used on a player still here is a conversion: the pick's range then, the player's price now
    assert [(x["key"], x["pick"], x["id"], x["value"]) for x in c["conversions"]["rows"]] == [("2027-1-1", {"min": 3000, "max": 6000}, "50", 4100)]
    # the pick whose player has left, and the pick that is simply gone, are outgoing picks — never a conversion
    assert {(x["key"], x["exercised"]) for x in c["picks_outgoing"]["rows"]} == {("2027-1-2", True), ("2027-2-5", False)}
    assert [x["key"] for x in c["picks_incoming"]["rows"]] == ["2028-1-4"]
    assert [(x["key"], x["change"]) for x in c["picks_retained"]["rows"]] == [("2027-2-1", 100)]
    # priced at one date only: a change in coverage, not a gain or a loss
    assert {(g["kind"], g.get("id") or g.get("key")) for g in c["coverage"]["gained"]} == {("player", "4"), ("pick", "2027-3-1")}
    assert [(g["id"], g["value"]) for g in c["coverage"]["lost"]] == [("5", 400)]
    pv = c["player_value"]
    assert (pv["from"], pv["to"], pv["change"]) == (9200, 12550, 3350)
    assert pv["change"] == 600 + 2700 - 3800 + 4100 + 150 - 400 and c["reconciles"] is True
    assert "50" not in {r["id"] for r in c["incoming"]["rows"]}                   # the pick and the player: never both


def test_only_like_is_compared_with_like():
    a, b = _snap("2026-12-10", [_pl("1", 1, 5000)]), _snap("2026-12-17", [_pl("1", 1, 5100)])
    assert VS.comparable(a, b) == (True, None)
    for change, reason in (({"flavour": "1qb"}, "flavour"), ({"scale": "other-2"}, "scale"), ({"league_key": "M"}, "league"),
                           ({"taken_on": "2026-12-10"}, "order")):
        out = VS.compare(a, {**b, **change}, 1)
        assert out["available"] is False and out["reason"] == reason and "retained" not in out
    assert VS.compare(a, b, 7)["reason"] == "roster"
    assert VS.movement(a, {"1": 5300, "2": 10}) == {"1": {"from": 5000, "to": 5300, "change": 300, "since": "2026-12-10"}}
    assert VS.movement(_snap("2026-12-10", [_pl("1", 1, None)]), {"1": 5300}) == {}        # unpriced then: no movement invented


def test_a_comparison_on_the_fixture_league_reconciles_for_every_roster():
    """Two snapshots of Test Dynasty: the recorded league, and the same league after a trade and a price move."""
    lg, rosters, names, t, fl, raw, inv, sh = _read(TEST_DYNASTY)
    src = {**DV.SOURCE, "scrape_date": t.scrape_date}
    a = VS.snapshot(sh, inv, league_key=TEST_DYNASTY, taken_on="2026-12-17", source=src, season=2026, exercised=raw["exercised"])
    moved = copy.deepcopy(rosters)
    r1, r2 = (next(r for r in moved if r["roster_id"] == i) for i in (1, 2))
    gone = r1["players"].pop(0)
    r2["players"].append(gone)

    class Later:
        def __init__(self, p):
            self.__dict__.update(p.__dict__)

        def value(self, fl):
            v = self.value_sf if fl == "sf" else self.value_1qb
            return None if v is None else v + 100
    sh2 = FV.sheet(lg, moved, names, lambda pid: (lambda p: Later(p) if p else None)(t.for_sleeper(pid)), fl, inv, valuation_date="2026-12-18")
    b = VS.snapshot(sh2, inv, league_key=TEST_DYNASTY, taken_on="2026-12-24", source={**src, "scrape_date": "2026-12-18"},
                    season=2026, exercised=raw["exercised"])
    assert a["content_key"] != b["content_key"]
    for r in rosters:
        c = VS.compare(a, b, r["roster_id"])
        assert c["available"] and c["reconciles"], r["roster_id"]
    c1, c2 = VS.compare(a, b, 1), VS.compare(a, b, 2)
    assert [x["id"] for x in c1["outgoing"]["rows"]] == [str(gone)] and c1["outgoing"]["rows"][0]["now_roster_id"] == 2
    assert [x["id"] for x in c2["incoming"]["rows"]] == [str(gone)] and c1["incoming"]["n"] == 0
    assert all(x["change"] == 100 for x in c1["retained"]["rows"]) and c1["picks_retained"]["n"] == 7


# ------------------------------------------------------------------------------------------------ the store
def test_the_sql_file_keeps_the_app_role_read_only():
    text = SQL_FILE.read_text()
    assert "create schema if not exists franchise" in text and "create table if not exists franchise.snapshots" in text
    assert "grant select on franchise.snapshots to league_lab_app" in text
    assert "grant insert" not in text.lower() and "drop " not in text.lower()
    sync = (ROOT / "scripts" / "sync_to_hosted.sh").read_text()
    assert "scripts/hosted_franchise.sql" in sync and "scripts/franchise_snapshot.py" in sync
    assert "drop schema if exists franchise" not in sync.lower()


@pytest.mark.skipif(not DSN, reason="LEAGUE_LAB_TEST_PG_DSN not set (a scratch Postgres, as its owner)")
def test_the_recorder_on_a_real_postgres():
    import psycopg
    with psycopg.connect(DSN, autocommit=True) as conn:
        conn.execute("drop schema if exists franchise cascade")
        for _ in range(2):                                                       # idempotent
            conn.execute(SQL_FILE.read_text())
        first = S.build(TEST_DYNASTY, "2026-12-17")
        assert S.record(conn, first) == "inserted"
        assert S.record(conn, S.build(TEST_DYNASTY, "2026-12-17")) == "replaced"
        assert S.record(conn, S.build(TEST_DYNASTY, "2026-12-18")) == "unchanged"     # nothing moved: one row, seen again
        rows = conn.execute("select taken_on::text, last_seen_on::text, flavour, scale, scrape_date::text, teams from franchise.snapshots").fetchall()
        assert rows == [("2026-12-17", "2026-12-18", "sf", VS.SCALE, "2026-12-11", 6)]
        later = {**first, "taken_on": "2026-12-24", "scrape_date": "2026-12-18"}
        later["content_key"] = VS.content_key(later)
        assert S.record(conn, later) == "inserted"
        stored = conn.execute("select snapshot from franchise.snapshots where taken_on = '2026-12-17'").fetchone()[0]
        assert VS.compare(stored, later, 1)["reconciles"] is True
        assert conn.execute("select count(*) from franchise.snapshots").fetchone()[0] == 2
        if conn.execute("select 1 from pg_roles where rolname = 'league_lab_app'").fetchone():
            conn.execute("set role league_lab_app")
            assert conn.execute("select count(*) from franchise.snapshots").fetchone()[0] == 2
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                conn.execute("delete from franchise.snapshots")
            conn.execute("reset role")
