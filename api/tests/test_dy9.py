"""The franchise dashboard on ``GET /api/dynasty`` (docs/DYNASTY.md § 9–10; ``league_lab.franchise_value``,
``league_lab.value_snapshots``): the labels (no assumed scale ceiling, the league's type, a marked format override), the
balance sheet at one date and format, the next open draft, the age view, the value history read from
``franchise.snapshots`` (a fake of ``db.query`` here; the recorder itself is tested against a real Postgres in
``tests/test_franchise.py``), the two-date comparison, the picks a team owns for the Prospects screen, and the
recordings the web's fixture e2e replays. Three leagues: the synthetic Test Dynasty (traded picks), the house dynasty
league, and the redraft Test League."""

from __future__ import annotations

import copy
import importlib.util
import json
from pathlib import Path

import pandas as pd
import psycopg
import pytest
from league_lab import dynasty_values as DV
from league_lab import player_ids as PI
from league_lab import value_snapshots as VS

from league_lab_api import db, ratelimit
from league_lab_api import dynasty as DYA
from league_lab_api.settings import ROOT

from .conftest import SLEEPER_FIXTURES

ROUTE = "/api/dynasty"
REDRAFT, TEST_DYNASTY, REAL_DYNASTY = "9000000000000000001", "9000000000000000031", "1321941740235550720"
SCRUBS = "1389709692405551104"            # the redraft house league (League of Scrubs)
FF = SLEEPER_FIXTURES.with_name("ff")
OUT = Path(ROOT) / "web" / "fixtures"


def _recorder():
    spec = importlib.util.spec_from_file_location("franchise_snapshot", Path(ROOT) / "scripts" / "franchise_snapshot.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class FakeStore:
    """``db.query`` for the two statements the history runs, over snapshots held in memory."""

    def __init__(self, snaps: list[dict] | None = None, fail: Exception | None = None):
        self.snaps, self.fail, self.calls = snaps or [], fail, 0

    def query(self, sql: str, params: tuple = (), *, ttl=None) -> pd.DataFrame:
        self.calls += 1
        if self.fail:
            raise self.fail
        if sql == DYA.DATES_SQL:
            rows = [{"taken_on": s["taken_on"], "last_seen_on": s.get("last_seen_on", s["taken_on"]), "flavour": s["flavour"],
                     "scale": s["scale"], "scrape_date": s["scrape_date"]} for s in self.snaps if s["league_key"] == params[0]]
            return pd.DataFrame(sorted(rows, key=lambda r: r["taken_on"]), columns=["taken_on", "last_seen_on", "flavour", "scale", "scrape_date"])
        if sql == DYA.SNAP_SQL:
            hit = [s for s in self.snaps if (s["league_key"], s["flavour"], s["taken_on"]) == tuple(params)]
            return pd.DataFrame({"snapshot": [json.dumps(s) for s in hit]})
        raise AssertionError(sql)


@pytest.fixture(autouse=True)
def _fixture_tables(monkeypatch):
    monkeypatch.setenv(PI.CSV_ENV, str(FF / "db_playerids.csv"))
    PI.reset()
    DV.reset()
    DYA.clear()
    store = FakeStore(fail=psycopg.OperationalError("no database"))      # by default: no store, as before the nightly
    monkeypatch.setattr(db, "query", store.query)
    DYA._store.update(until=0.0)
    yield store
    PI.reset()
    DV.reset()
    DYA.clear()
    DYA._store.update(until=0.0)


def _use(monkeypatch, snaps: list[dict]) -> FakeStore:
    store = FakeStore(snaps)
    monkeypatch.setattr(db, "query", store.query)
    DYA._store.update(until=0.0)
    DYA.clear()
    return store


def _two_snapshots() -> tuple[dict, dict]:
    """Test Dynasty as recorded, and a later snapshot of it: one player traded from roster 1 to 2, one price moved."""
    a = _recorder().build(TEST_DYNASTY, "2026-12-10")
    b = copy.deepcopy(a)
    b["taken_on"], b["scrape_date"] = "2026-12-17", "2026-12-18"
    mine = [p for p in b["assets"]["players"] if p["r"] == 1 and p["v"]]
    mine[0]["r"] = 2
    mine[1]["v"] += 250
    for r in b["rosters"]:
        if r["roster_id"] == 1:
            r["player_value"] += 250 - mine[0]["v"]
            r["n_valued"] -= 1
            r["n_players"] -= 1
            r["rank"] = 3
        if r["roster_id"] == 2:
            r["player_value"] += mine[0]["v"]
            r["n_valued"] += 1
            r["n_players"] += 1
    b["content_key"] = VS.content_key(b)
    return a, b


# ------------------------------------------------------------------------------------------------ the labels
def test_the_buckets_are_research():
    for path in (ROUTE, ROUTE + "/changes", ROUTE + "/capital"):
        assert ratelimit.bucket_for("GET", path, f"league={REDRAFT}") == "research"


def test_the_scale_has_no_assumed_ceiling(client):
    """The audit's finding: the page said 0–10,000 while the list showed 10,136 and 10,256."""
    one = client.get(ROUTE, params={"league": REDRAFT}).json()
    sf = client.get(ROUTE, params={"league": REAL_DYNASTY}).json()
    assert one["rows"][0]["value"] == 10256 and sf["rows"][0]["value"] == 10136              # raw figures, untouched
    for d in (one, sf):
        assert d["scale"]["name"] == "DynastyProcess value" and d["scale"]["upper_bound"] is None
        assert d["scale"]["max_shown"] == max(r["value"] for r in d["rows"]) > 10000
        assert "10,000" not in json.dumps(d["scale"]) and "No upper bound" in d["scale"]["words"]


def test_the_league_type_and_the_market_reference(client):
    red = client.get(ROUTE, params={"league": REDRAFT}).json()
    assert red["league_type"] == "redraft" and red["market_reference"] is True
    assert red["reference_words"].startswith("Test League is a redraft league, so this is a market reference")
    for league in (TEST_DYNASTY, REAL_DYNASTY):
        d = client.get(ROUTE, params={"league": league}).json()
        assert d["league_type"] == "dynasty" and d["market_reference"] is False and d["reference_words"] is None
    ref = client.get(ROUTE, params={"league": "ref:half.sf"}).json()
    assert ref["league_type"] is None and ref["market_reference"] is False and ref["sheet"]["available"] is False


def test_a_format_override_is_marked_and_changes_every_block_together(client):
    own = client.get(ROUTE, params={"league": TEST_DYNASTY, "team": 1}).json()
    over = client.get(ROUTE, params={"league": TEST_DYNASTY, "team": 1, "flavour": "1qb"}).json()
    assert own["flavour_override"] is False and over["flavour_override"] is True and over["league_flavour"] == "sf"
    for d, fl in ((own, "sf"), (over, "1qb")):
        assert d["flavour"] == d["sheet"]["flavour"] == d["pick_inventory"]["flavour"] == fl
        assert d["sheet"]["valuation_date"] == d["source"]["scrape_date"] == "2026-12-11"
        assert {p["price"]["flavour"] for p in d["pick_inventory"]["picks"]} == {fl}
    assert own["you"]["sheet"]["players"]["value"] != over["you"]["sheet"]["players"]["value"]


# ------------------------------------------------------------------------------------------------ the balance sheet
@pytest.mark.parametrize(("league", "team"), [(TEST_DYNASTY, 1), (REAL_DYNASTY, 12), (REDRAFT, 3)])
def test_the_viewers_balance_sheet_reconciles(client, league, team):
    d = client.get(ROUTE, params={"league": league, "team": team}).json()
    y = d["you"]["sheet"]
    pl, pk, tot = y["players"], y["picks"], y["total"]
    assert pl["value"] == d["you"]["total"] and pl["rank"] == d["you"]["rank"]                # the old tile's number, same
    assert pl["starters"]["value"] + pl["bench"]["value"] + pl["taxi"]["value"] == pl["value"]
    assert sum(b["value"] for b in pl["by_position"]) == pl["value"] == sum(a["value"] for a in y["assets"])
    assert len({a["sleeper_id"] for a in y["assets"]}) == len(y["assets"]) == pl["n_valued"]
    assert tot["value_min"] == pl["value"] + (pk["value_min"] or 0) and tot["value_max"] == pl["value"] + (pk["value_max"] or 0)
    assert len(y["unpriced"]) == pl["n_unpriced"] == pl["n_players"] - pl["n_valued"]
    assert all(set(u) == {"sleeper_id", "name", "position"} for u in y["unpriced"])
    # every roster on the wire without its asset list; the legacy totals are the sheet's player subtotals
    assert all("assets" not in x and "unpriced_ids" not in x["players"] for x in d["sheet"]["rosters"])
    assert {x["roster_id"]: x["players"]["value"] for x in d["sheet"]["rosters"]} == {r["roster_id"]: r["total"] for r in d["rosters"]}
    assert d["sheet"]["starter_words"].startswith("Starter value is the best legal lineup by market value")
    plain = client.get(ROUTE, params={"league": league}).json()
    assert plain["you"] is None and all("assets" not in x for x in plain["sheet"]["rosters"])


def test_the_reconciliation_numbers_of_the_three_fixtures(client):
    td = client.get(ROUTE, params={"league": TEST_DYNASTY, "team": 1}).json()["you"]["sheet"]
    assert (td["players"]["value"], td["picks"]["value_min"], td["picks"]["value_max"]) == (55682, 4172, 17324)
    assert (td["total"]["value_min"], td["total"]["value_max"], td["combined_rank"]) == (59854, 73006, {"min": 1, "max": 2})
    real = client.get(ROUTE, params={"league": REAL_DYNASTY, "team": 12}).json()["you"]["sheet"]
    assert (real["players"]["value"], real["players"]["n_valued"], real["players"]["n_players"]) == (26617, 13, 25)
    assert (real["players"]["starters"]["value"], real["players"]["bench"]["value"], real["players"]["taxi"]["value"]) == (23186, 949, 2482)
    assert (real["picks"]["value_min"], real["picks"]["value_max"]) == (1447, 6177)
    assert (real["total"]["value_min"], real["total"]["value_max"]) == (28064, 32794)
    red = client.get(ROUTE, params={"league": REDRAFT, "team": 3}).json()["you"]["sheet"]
    assert red["picks"]["n"] == 0 and red["picks"]["value_min"] is None and red["total"]["exact"] is True
    assert red["total"]["value_min"] == red["total"]["value_max"] == red["players"]["value"] == 41241


def test_the_next_open_draft_and_the_ownership_words(client):
    inv = client.get(ROUTE, params={"league": TEST_DYNASTY, "team": 1}).json()["pick_inventory"]
    assert inv["next_draft"] == {"season": 2027, "order": "unresolved", "prospects_class": 2027}
    assert "Sleeper's traded-pick records" in inv["ownership_words"]
    nxt = [p for p in inv["picks"] if p["season"] == 2027]
    assert len(nxt) == 18 and all(p["slot"] is None and p["slot_status"] == "unresolved" for p in nxt)
    assert all(p["price"]["status"] in ("range", "unpriced") for p in nxt)       # no slot: a range, never a midpoint
    red = client.get(ROUTE, params={"league": REDRAFT}).json()["pick_inventory"]
    assert red["available"] and red["picks"] == [] and red["next_draft"] is None


def test_pick_ownership_unread_leaves_a_player_only_total(client, monkeypatch):
    from league_lab import anyleague as A

    def down(_self, _lid):
        raise A.SleeperUnavailable("down")
    monkeypatch.setattr(type(A.sleeper().sleeper), "traded_picks", down)
    DYA.clear()
    d = client.get(ROUTE, params={"league": TEST_DYNASTY, "team": 1}).json()
    y = d["you"]["sheet"]
    assert d["pick_inventory"]["reason"] == "unread" and y["picks"]["available"] is False
    assert y["total"]["includes_picks"] is False and y["total"]["value_min"] == y["players"]["value"]
    assert d["sheet"]["combined_rank"]["available"] is False and d["sheet"]["combined_rank"]["reason"] == "no_pick_inventory"
    assert y["combined_rank"] is None and y["players"]["rank"] == 2


def test_the_age_view_is_on_the_viewers_sheet(client):
    d = client.get(ROUTE, params={"league": REAL_DYNASTY, "team": 12}).json()
    age = d["you"]["sheet"]["age"]
    assert [g["position"] for g in age["by_position"]] == ["QB", "RB", "WR", "TE"]
    assert age["overall"]["n_used"] <= age["overall"]["n_priced"] == d["you"]["sheet"]["players"]["n_valued"]
    assert "in proportion to his market value" in d["sheet"]["age_words"] and "already include age" in d["sheet"]["age_note"]
    assert [b["key"] for b in d["sheet"]["age_bands"]] == ["u24", "24_26", "27_29", "30p"]


# ------------------------------------------------------------------------------------------------ the history
def test_no_store_says_so_and_everything_else_answers(client, _fixture_tables):
    d = client.get(ROUTE, params={"league": TEST_DYNASTY, "team": 1}).json()
    assert d["available"] and d["history"] == {**d["history"], "available": False, "reason": "no_store", "state": "none", "snapshots": [], "dates": []}
    calls = _fixture_tables.calls
    DYA.clear()
    client.get(ROUTE, params={"league": TEST_DYNASTY})
    assert _fixture_tables.calls == calls                                  # a failed read is not tried again at once
    c = client.get(ROUTE + "/changes", params={"league": TEST_DYNASTY, "team": 1}).json()
    assert c["available"] is False and c["reason"] == "no_store" and c["words"] == DYA.NO_STORE_WORDS
    assert DYA.movement(TEST_DYNASTY) == {"available": False, "reason": "no_snapshot", "since": None, "by_sleeper": {}}
    assert client.get(ROUTE, params={"league": "ref:half"}).json()["history"]["reason"] == "reference"


def test_one_snapshot_says_when_recording_started(client, monkeypatch):
    a, _b = _two_snapshots()
    _use(monkeypatch, [a])
    h = client.get(ROUTE, params={"league": TEST_DYNASTY}).json()["history"]
    assert h["available"] and h["state"] == "first" and h["recording_started"] == "2026-12-10" and h["dates"] == ["2026-12-10"]
    assert h["words"] == "Recording started 10 Dec 2026; a comparison is available after the next snapshot."
    c = client.get(ROUTE + "/changes", params={"league": TEST_DYNASTY, "team": 1}).json()
    assert c["available"] is False and c["reason"] == "one_snapshot" and c["words"] == h["words"] and "retained" not in c
    empty = _use(monkeypatch, [])
    h = client.get(ROUTE, params={"league": TEST_DYNASTY}).json()["history"]
    assert h["available"] and h["state"] == "none" and h["words"] == VS.NONE_WORDS and empty.calls == 1


def test_two_snapshots_compare_and_reconcile(client, monkeypatch):
    a, b = _two_snapshots()
    _use(monkeypatch, [a, b])
    h = client.get(ROUTE, params={"league": TEST_DYNASTY}).json()["history"]
    assert h["state"] == "ready" and h["dates"] == ["2026-12-10", "2026-12-17"] and all(s["comparable"] for s in h["snapshots"])
    c = client.get(ROUTE + "/changes", params={"league": TEST_DYNASTY, "team": 1}).json()
    assert c["available"] and (c["from"], c["to"], c["flavour"]) == ("2026-12-10", "2026-12-17", "sf")
    assert c["outgoing"]["n"] == 1 and c["incoming"]["n"] == 0 and c["conversions"]["n"] == 0
    assert c["retained"]["change"] == 250 and c["retained"]["rows"][0]["change"] == 250
    assert c["player_value"]["change"] == 250 - c["outgoing"]["value"] and c["reconciles"] is True
    assert c["rank"] == {"from": 2, "to": 3} and c["picks_retained"]["n"] == 7 and c["never_words"] == VS.NEVER_WORDS
    other = client.get(ROUTE + "/changes", params={"league": TEST_DYNASTY, "team": 2}).json()
    assert other["incoming"]["n"] == 1 and other["incoming"]["value"] == c["outgoing"]["value"] and other["reconciles"]
    bad = client.get(ROUTE + "/changes", params={"league": TEST_DYNASTY, "team": 1, "from": "2026-12-17", "to": "2026-12-10"}).json()
    assert bad["available"] is False and bad["reason"] == "order"
    assert client.get(ROUTE + "/changes", params={"league": TEST_DYNASTY, "team": 99}).json()["reason"] == "roster"
    # today's price against the last snapshot taken on an EARLIER value file (the same file would be a change of 0 by
    # construction, so it is not offered as movement)
    assert DYA.movement(TEST_DYNASTY)["available"] is False
    _use(monkeypatch, [{**a, "scrape_date": "2026-12-04"}, b])
    mv = DYA.movement(TEST_DYNASTY)
    assert mv["available"] and mv["since"] == "2026-12-10" and len(mv["by_sleeper"]) > 100
    assert all(v["change"] == v["to"] - v["from"] for v in mv["by_sleeper"].values())


def test_another_format_or_scale_is_never_compared(client, monkeypatch):
    a, b = _two_snapshots()
    _use(monkeypatch, [a, {**b, "scale": "rescaled-2"}])
    h = client.get(ROUTE, params={"league": TEST_DYNASTY}).json()["history"]
    assert h["state"] == "first" and [s["comparable"] for s in h["snapshots"]] == [True, False]
    assert client.get(ROUTE + "/changes", params={"league": TEST_DYNASTY, "team": 1}).json()["reason"] == "one_snapshot"
    # the override format has no snapshot at all: nothing is borrowed from the league's own format
    over = client.get(ROUTE, params={"league": TEST_DYNASTY, "flavour": "1qb"}).json()["history"]
    assert over["state"] == "none" and over["dates"] == [] and len(over["snapshots"]) == 2
    c = client.get(ROUTE + "/changes", params={"league": TEST_DYNASTY, "team": 1, "flavour": "1qb"}).json()
    assert c["available"] is False and c["flavour"] == "1qb" and c["reason"] == "no_snapshot"


# ------------------------------------------------------------------------------------------------ the capital
def test_the_picks_a_team_owns_for_the_prospects_screen(client):
    c = client.get(ROUTE + "/capital", params={"league": TEST_DYNASTY, "team": 1}).json()
    assert c["available"] and c["next_draft"]["season"] == 2027 and c["league_type"] == "dynasty"
    assert [p["key"] for p in c["picks"]] == ["2027-1-1", "2027-1-3", "2027-1-4", "2027-2-1", "2027-3-1", "2028-2-1", "2028-3-1"]
    assert all(p["yours"] and p["owner_roster_id"] == 1 for p in c["picks"])
    assert client.get(ROUTE + "/capital", params={"league": TEST_DYNASTY}).json()["reason"] == "no_team"
    assert client.get(ROUTE + "/capital", params={"league": "ref:half", "team": 1}).json()["available"] is False
    assert client.get(ROUTE + "/capital", params={"league": "mfl:21861", "team": 1}).json()["reason"] == "provider"
    red = client.get(ROUTE + "/capital", params={"league": REDRAFT, "team": 3}).json()
    assert red["available"] and red["picks"] == [] and red["league_type"] == "redraft"


# ------------------------------------------------------------------------------------------------ the recordings
def test_record_e2e_answers(client, monkeypatch):
    """What web/e2e replays beside the recorded dynasty answers: Test Dynasty's value history (two snapshots), its
    comparison for team 1 and the picks team 1 owns."""
    a, b = _two_snapshots()
    _use(monkeypatch, [a, b])
    d = client.get(ROUTE, params={"league": TEST_DYNASTY, "team": 1}).json()
    c = client.get(ROUTE + "/changes", params={"league": TEST_DYNASTY, "team": 1}).json()
    cap = client.get(ROUTE + "/capital", params={"league": TEST_DYNASTY, "team": 1}).json()
    assert d["history"]["state"] == "ready" and c["available"] and cap["available"]
    (OUT / f"dynasty_history_{TEST_DYNASTY}.json").write_text(json.dumps(d["history"], indent=1) + "\n")
    (OUT / f"dynasty_changes_{TEST_DYNASTY}.json").write_text(json.dumps(c, indent=1) + "\n")
    (OUT / f"dynasty_capital_{TEST_DYNASTY}.json").write_text(json.dumps(cap, indent=1) + "\n")
    # the redraft house league (a market reference) and one manual format override each way, for the league switch
    for league, team, flavour in ((SCRUBS, 2, None), (SCRUBS, 2, "sf"), (REAL_DYNASTY, 12, "1qb"), (TEST_DYNASTY, 1, "1qb")):
        params = {"league": league, "team": team, **({"flavour": flavour} if flavour else {})}
        ans = client.get(ROUTE, params=params).json()
        assert ans["available"] and ans["flavour_override"] is bool(flavour) and ans["you"]["roster_id"] == team
        name = f"dynasty_{league}_{flavour}.json" if flavour else f"dynasty_{league}.json"
        (OUT / name).write_text(json.dumps(ans, separators=(",", ":")) + "\n")
