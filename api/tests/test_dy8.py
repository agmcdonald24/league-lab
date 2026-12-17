"""The shared draft classification and the pick inventory through the API, on the Test Dynasty league (SYNTHETIC:
tests/fixtures/make_dy8_fixtures.py — a mixed startup + rookie first year, traded picks in Sleeper's documented shape,
never seen live): ``/api/draft-intel`` and ``/api/recap`` count the same rookie drafts; ``/api/draft-intel`` says its
scope separately; ``/api/dynasty`` carries ``pick_inventory`` (who holds which unspent pick, priced with the source's
pick rows or left unpriced); the Sleeper client's three new read-only calls; and the recordings the web's fixture
e2e replays."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from league_lab import anyleague as A
from league_lab import dynasty_values as DV
from league_lab import pick_inventory as PK
from league_lab import player_ids as PI

from league_lab_api import draft_intel as DIA
from league_lab_api import dynasty as DYA
from league_lab_api import recap as RA
from league_lab_api.settings import ROOT

from .conftest import SLEEPER_FIXTURES

TEST_DYNASTY = "9000000000000000031"
TEST_LEAGUE = "9000000000000000001"      # the redraft chain
REAL_DYNASTY = "1321941740235550720"     # no drafts / traded picks recorded for it
STARTUP, R24, R25, R26 = "9000000000000000052", "9000000000000000053", "9000000000000000042", "9000000000000000032"
FF = SLEEPER_FIXTURES.with_name("ff")


@pytest.fixture(autouse=True)
def _fresh(monkeypatch):
    monkeypatch.setenv(PI.CSV_ENV, str(FF / "db_playerids.csv"))
    PI.reset()
    DV.reset()
    for m in (DIA, DYA, RA):
        m.clear()
    yield
    PI.reset()
    DV.reset()
    for m in (DIA, DYA, RA):
        m.clear()


# ------------------------------------------------------------------------------------------------ the client
def test_the_client_reads_traded_picks_and_a_draft_read_only():
    cl = A.sleeper()
    rows = cl.traded_picks(TEST_DYNASTY)
    assert len(rows) == 7 and set(rows[0]) == {"season", "round", "roster_id", "previous_owner_id", "owner_id"}
    assert cl.draft_traded_picks(R26) == [{"season": "2026", "round": 1, "roster_id": 5, "previous_owner_id": 5, "owner_id": 2},
                                          {"season": "2026", "round": 2, "roster_id": 2, "previous_owner_id": 4, "owner_id": 6}]
    d = cl.draft(R26)
    assert d["slot_to_roster_id"] == {"1": 3, "2": 1, "3": 5, "4": 6, "5": 4, "6": 2} and d["status"] == "complete"
    assert "slot_to_roster_id" not in cl.drafts(TEST_DYNASTY)[0]          # the list has the order by user only
    # a league with nothing recorded: no traded picks, no such draft — never an error
    assert cl.traded_picks(REAL_DYNASTY) == [] and cl.draft_traded_picks("123") == [] and cl.draft("123") is None
    with pytest.raises(A.LeagueNotFound):
        cl.traded_picks("not-an-id")


# ------------------------------------------------------------------------------------------------ one classification
def test_draft_intel_and_the_recap_count_the_same_rookie_drafts(client):
    di = client.get("/api/draft-intel", params={"league": TEST_DYNASTY}).json()
    rc = client.get("/api/recap", params={"league": TEST_DYNASTY}).json()
    assert di["available"] and rc["available"]
    kinds = {d["draft_id"]: d["kind"] for d in di["drafts"]}
    assert kinds == {STARTUP: "startup", R24: "rookie", R25: "rookie", R26: "rookie"}      # the mixed first year, by its picks
    rd = rc["rookie_drafts"]
    assert di["rookie_drafts"] == rd["n_rookie_drafts"] == rd["n_drafts"] == rd["n_graded"] == 3
    assert [d["draft_id"] for d in rd["drafts"]] == [R24, R25, R26] and rd["unclassified"] == []
    first = next(d for d in di["drafts"] if d["draft_id"] == R24)
    assert first["kind_basis"] == "picks" and first["kind_evidence"]["rookie_share"] == 1.0
    assert first["kind_evidence"]["first_season"] is True and first["kind_evidence"]["drafts_in_season"] == 2
    assert first["kind_reason"] == "18 of the 18 picks that can be read were rookies of 2024."
    start = next(d for d in di["drafts"] if d["draft_id"] == STARTUP)
    assert start["counted"] is False and start["kind_basis"] == "picks" and "draft of veterans" in start["kind_reason"]


def test_draft_intel_says_its_scope_separately(client):
    d = client.get("/api/draft-intel", params={"league": TEST_DYNASTY, "team": 1}).json()
    assert d["basis"] == "rookie" and d["events"] == 4 and d["included_drafts"] == d["counted_drafts"] == 3
    assert d["total_picks"] == 114 and d["included_picks"] == 54 and d["excluded_picks"] == 60
    assert [(x["draft_id"], x["kind"], x["rounds"], x["picks"]) for x in d["excluded_drafts"]] == [(STARTUP, "startup", 10, 60)]
    assert d["early_rounds"] == 2 and d["early_picks"] == d["league_early_total"] == 36            # R1–2 of three 6-team drafts
    assert d["max_round"] == 3                                                      # the rookie drafts' rounds, not the startup's 10
    assert d["seasons"] == [2024, 2025, 2026] and d["unclassified_drafts"] == 0
    assert d["scope_words"].startswith("3 rookie drafts counted of 4 draft events: 54 picks counted, 60 left out; 36 early picks (rounds 1–2)")
    assert sum(m["early_total"] for m in d["managers"]) == d["early_picks"]         # the denominator is the managers' own
    assert all(r is None or r <= d["max_round"] for m in d["managers"] for r in (f["qb_round"] for f in m["firsts_by_draft"]))


def test_a_redraft_chain_keeps_its_fifteen_rounds(client):
    d = client.get("/api/draft-intel", params={"league": TEST_LEAGUE}).json()
    assert d["basis"] == "all" and d["events"] == d["included_drafts"] == 3 and d["excluded_drafts"] == []
    assert d["max_round"] == 15 and d["early_rounds"] == 5 and d["included_picks"] == d["total_picks"] == 450
    assert d["excluded_picks"] == 0 and d["early_picks"] == 150 and d["rookie_drafts"] == 0
    assert client.get("/api/recap", params={"league": TEST_LEAGUE}).json()["rookie_drafts"]["n_rookie_drafts"] == 0


def test_the_lookup_is_the_value_files_draft_year_by_id(monkeypatch, tmp_path):
    look = DIA.rookie_season_lookup()
    t = DV.table()
    p = next(x for x in t.players if x.sleeper_id and x.draft_year)
    assert look(p.sleeper_id) == p.draft_year and look("no-such-id") is None
    monkeypatch.setenv(DV.CSV_ENV, str(tmp_path / "missing.csv"))
    DV.reset()
    assert DIA.rookie_season_lookup() is None                        # no value file: the picks' own years_exp only


# ------------------------------------------------------------------------------------------------ the pick inventory
def test_dynasty_carries_who_holds_which_unspent_pick(client):
    d = client.get("/api/dynasty", params={"league": TEST_DYNASTY, "team": 1}).json()
    assert d["available"] and len(d["picks"]) == 85                  # the source's price list is untouched
    inv = d["pick_inventory"]
    assert inv["available"] is True and inv["seasons"] == [2027, 2028] and inv["rounds"] == 3
    assert inv["rounds_source"] == "league_settings" and inv["first_unspent_season"] == 2027 and inv["flavour"] == "sf"
    assert len(inv["picks"]) == 36 and len({p["key"] for p in inv["picks"]}) == 36
    assert not any(p["season"] <= 2026 for p in inv["picks"])        # the held drafts' picks are players now, not picks
    assert inv["coverage"]["exercised_read"] == 18 and inv["coverage"]["traded_rows"] == 7 and inv["coverage"]["traded_rows_spent"] == 2
    assert inv["coverage"]["slots"] == {"2027": "unresolved", "2028": "unresolved"}
    assert all(p["slot"] is None and p["slot_status"] == "unresolved" for p in inv["picks"])
    mine = [p for p in inv["picks"] if p["yours"]]
    assert [p["key"] for p in mine] == ["2027-1-1", "2027-1-3", "2027-1-4", "2027-2-1", "2027-3-1", "2028-2-1", "2028-3-1"]
    # two firsts from one trade: two picks, labelled by the team each came from
    assert [p["label"] for p in mine[:3]] == ["2027 1st (Aces's)", "2027 1st (Comets's)", "2027 1st (Dynamo's)"]
    assert mine[1]["original_team"] == "Comets" and mine[1]["owner_team"] == "Aces" and mine[1]["traded"] is True
    twice = next(p for p in inv["picks"] if p["key"] == "2027-2-6")
    assert (twice["owner_roster_id"], twice["previous_owner_roster_id"], twice["owner_team"]) == (5, 2, "Eagles")
    rosters = {r["roster_id"]: r for r in inv["rosters"]}
    assert (rosters[1]["n"], rosters[1]["own"], rosters[1]["acquired"], rosters[1]["traded_away"]) == (7, 5, 2, 1)
    assert (rosters[4]["n"], rosters[4]["traded_away"]) == (5, 1) and sum(r["n"] for r in rosters.values()) == 36


def test_a_pick_is_priced_by_the_sources_rows_or_left_unpriced_never_zero(client):
    inv = client.get("/api/dynasty", params={"league": TEST_DYNASTY}).json()["pick_inventory"]
    t = DV.table()
    by = {p["key"]: p["price"] for p in inv["picks"]}
    first = by["2027-1-3"]                                           # no slot: the round's range over Early / Mid / Late
    tiers = [t.pick(2027, 1, None, tier).value("sf") for tier in ("early", "mid", "late")]
    assert first["status"] == "range" and first["value"] is None and (first["min"], first["max"]) == (min(tiers), max(tiers))
    whole = by["2028-1-1"]
    assert whole["status"] == "round" and whole["value"] == t.pick(2028, 1).value("sf")
    statuses = {p["price"]["status"] for p in inv["picks"]}
    assert statuses <= {"range", "round", "unpriced"}
    for p in inv["picks"]:
        pr = p["price"]
        if pr["status"] == "unpriced":
            assert pr["value"] is None and pr["min"] is None and pr["max"] is None
        else:
            assert pr["min"] and pr["max"] and pr["min"] <= pr["max"]
    assert inv["coverage"]["priced"] + inv["coverage"]["unpriced"] == 36
    for r in inv["rosters"]:
        assert r["priced"] + r["unpriced"] == r["n"] and r["complete"] == (r["unpriced"] == 0)
        if r["priced"]:
            assert 0 < r["value_min"] <= r["value_max"]
        else:
            assert r["value_min"] is None and r["value_max"] is None
    one_qb = client.get("/api/dynasty", params={"league": TEST_DYNASTY, "flavour": "1qb"}).json()["pick_inventory"]
    assert one_qb["flavour"] == "1qb" and {p["key"]: p["price"] for p in one_qb["picks"]}["2028-1-1"]["value"] == t.pick(2028, 1).value("1qb")


def test_the_chain_from_a_trade_to_the_selection(client):
    """What the recap joins: this season's trades (their ``draft_picks``) → the pick → its owners → the player."""
    cl = A.sleeper()
    drafts = [{**d, **(cl.draft(d["draft_id"]) or {})} for d in cl.drafts(TEST_DYNASTY)]
    picks = {d["draft_id"]: cl.draft_picks(d["draft_id"]) for d in drafts}
    inv = PK.inventory(cl.league(TEST_DYNASTY), cl.rosters(TEST_DYNASTY), cl.traded_picks(TEST_DYNASTY), drafts, picks)
    trades = [t for leg in range(1, 8) for t in cl.transactions(TEST_DYNASTY, leg)]
    two = next(t for t in trades if len(t["draft_picks"]) == 2)
    assert [a["key"] for a in PK.trade_assets(two)] == ["2027-1-3", "2027-1-4"]
    chains = PK.pick_chains(cl.traded_picks(TEST_DYNASTY), trades, inv["exercised"])
    assert chains["2027-2-6"]["owners"] == [6, 2, 5] and chains["2027-2-6"]["history"] == "complete"
    assert len(chains["2027-2-6"]["hops"]) == 2 and chains["2027-2-6"]["status"] == "unspent"
    spent = chains["2026-2-2"]                                       # traded twice before this season, then used by roster 6
    assert spent["owners"] == [2, 4, 6] and spent["status"] == "exercised" and spent["history"] == "partial"
    sel = next(p for p in picks[R26] if p["round"] == 2 and p["roster_id"] == 6 and p["draft_slot"] == 6)
    assert spent["selection"]["player_id"] == sel["player_id"] and spent["selection"]["roster_id"] == 6
    assert "2026-2-2" not in {p["key"] for p in inv["picks"]}        # never both the pick and the player
    missing = chains["2027-3-5"]                                     # a row with no trade to read
    assert missing["owners"] == [5, 6] and missing["history"] == "partial" and missing["gaps"] == [{"after": 5, "before": 6, "direct": True}]
    # between two picks of roster 2 in the held 2026 rookie draft: the selections in order, trades resolved
    order = PK.draft_order(next(d for d in drafts if d["draft_id"] == R26), cl.rosters(TEST_DYNASTY), cl.draft_traded_picks(R26), picks[R26])
    b = PK.between(order, 2, 3)
    assert order["order"] == "confirmed" and (b["from_pick"]["pick_no"], b["to_pick"]["pick_no"]) == (3, 6)
    assert [(p["pick_no"], p["owner_roster_id"], p["made"]) for p in b["between"]] == [(4, 6, True), (5, 4, True)]


def test_ownership_that_cannot_be_read_is_said_never_guessed(client, monkeypatch):
    ref = client.get("/api/dynasty", params={"league": "ref:half.sf"}).json()
    assert ref["available"] and ref["pick_inventory"]["available"] is False and ref["pick_inventory"]["reason"] == "reference"
    mfl = client.get("/api/dynasty", params={"league": "mfl:21861"}).json()
    assert mfl["pick_inventory"]["available"] is False and mfl["pick_inventory"]["reason"] == "provider"

    def down(_self, _lid):
        raise A.SleeperUnavailable("down")
    monkeypatch.setattr(type(A.sleeper().sleeper), "traded_picks", down)
    DYA.clear()
    d = client.get("/api/dynasty", params={"league": TEST_DYNASTY}).json()
    assert d["available"] is True and len(d["rows"]) > 0             # the values still answer
    assert d["pick_inventory"] == {"available": False, "reason": "unread", "words": DYA.PICKS_UNREAD_WORDS, "picks": [], "rosters": []}


def test_the_real_dynasty_fixture_has_no_traded_picks_recorded(client):
    """No drafts or traded picks are recorded for the real league here, so every roster reads as holding its own picks:
    a statement about the fixture, not about the league (Sleeper's host was not reachable to record them)."""
    inv = client.get("/api/dynasty", params={"league": REAL_DYNASTY}).json()["pick_inventory"]
    assert inv["available"] and inv["rounds"] == 4 and inv["seasons"] == [2027] and len(inv["picks"]) == 48
    assert inv["coverage"]["traded_rows"] == 0 and not any(p["traded"] for p in inv["picks"])


# ------------------------------------------------------------------------------------------------ the recordings
def test_record_e2e_answers(client):
    """The answers web/e2e replays for the Test Dynasty league (web/fixtures/*_9000000000000000031.json)."""
    out = Path(ROOT) / "web" / "fixtures"
    di = client.get("/api/draft-intel", params={"league": TEST_DYNASTY, "team": 1})
    dy = client.get("/api/dynasty", params={"league": TEST_DYNASTY, "team": 1})
    assert di.status_code == 200 and dy.status_code == 200 and dy.json()["pick_inventory"]["available"]
    (out / f"draft-intel_{TEST_DYNASTY}.json").write_text(json.dumps(di.json(), separators=(",", ":")) + "\n")
    (out / f"dynasty_{TEST_DYNASTY}.json").write_text(json.dumps(dy.json(), indent=1) + "\n")
    rc = client.get("/api/recap", params={"league": TEST_DYNASTY, "team": 1})
    assert rc.status_code == 200 and rc.json()["rookie_drafts"]["n_graded"] == 3
    names = A.team_names(A.sleeper().rosters(TEST_DYNASTY), A.sleeper().users(TEST_DYNASTY))     # the team picker's options
    rows = [{"roster_id": rid, "team_name": n["team_name"], "manager_name": n["manager_name"]} for rid, n in sorted(names.items())]
    (out / f"rosters_{TEST_DYNASTY}.json").write_text(json.dumps(rows, indent=1) + "\n")
    (out / f"recap_{TEST_DYNASTY}.json").write_text(json.dumps(rc.json(), separators=(",", ":")) + "\n")
