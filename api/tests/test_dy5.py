"""DY-5 (Iteration 39): ``GET /api/rookies`` (league_lab_api/rookies.py) on the fixture excerpt of DynastyProcess's
FantasyPros consensus file (fixture mode, no database, no network): the class and stage, the consensus order,
ownership through Sleeper ids, the position filter, the viewer's team, a reference key, no file, the bucket, and the
recordings the web's fixture e2e replays."""

from __future__ import annotations

import json

import pytest
from league_lab import player_ids as PI
from league_lab import rookie_board as RB

from league_lab_api import ratelimit
from league_lab_api import rookies as RK
from league_lab_api.settings import ROOT

from .conftest import SLEEPER_FIXTURES

ROUTE = "/api/rookies"
TEST_LEAGUE = "9000000000000000001"
DYNASTY = "1321941740235550720"
SCRUBS = "1389709692405551104"
FF = SLEEPER_FIXTURES.with_name("ff")


@pytest.fixture(autouse=True)
def _fixture_tables(monkeypatch):
    monkeypatch.setenv(PI.CSV_ENV, str(FF / "db_playerids.csv"))
    PI.reset()
    RB.reset()
    RK.clear()
    yield
    PI.reset()
    RB.reset()
    RK.clear()


def test_the_bucket_is_research():
    assert ratelimit.bucket_for("GET", ROUTE, f"league={TEST_LEAGUE}") == "research"


def test_the_board_on_a_league(client):
    r = client.get(ROUTE, params={"league": TEST_LEAGUE})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["available"] is True and d["league_name"] == "Test League" and d["position"] == "ALL"
    assert d["class_year"] == 2026 and d["stage"] == "post_draft" and d["class_words"] == "the 2026 class"
    assert d["stage_words"].startswith("after the NFL draft")
    assert d["source"]["name"] == "DynastyProcess" and d["source"]["scrape_date"] == "2026-12-11"
    assert d["source"]["date_words"] == "11 Dec 2026" and "FantasyPros" in d["source"]["derived_from"]
    rows = d["rows"]
    assert d["total"] == d["n_rookies"] == len(rows) == 146 and [x["rank"] for x in rows] == list(range(1, 147))
    assert rows[0]["name"] == "Jeremiyah Love" and rows[0]["position"] == "RB" and rows[0]["team"] == "ARI"
    assert rows[0]["mapped"] is True and rows[0]["sleeper_id"] and rows[0]["best"] == 1 and rows[0]["worst"] == 1
    assert d["by_position"] == {"QB": 24, "RB": 35, "WR": 57, "TE": 30} and d["unmapped"] == 33
    assert d["ownership"] is True and isinstance(d["rostered"], int) and d["you"] is None
    owned = [x for x in rows if x["rostered_by_roster_id"] is not None]
    assert len(owned) == d["rostered"] and all(x["rostered_by_team"] for x in owned)
    assert all(x["rostered_by_roster_id"] is None for x in rows if not x["mapped"])    # no id: no owner, ever
    assert not any(x["yours"] for x in rows)


def test_the_position_filter(client):
    d = client.get(ROUTE, params={"league": TEST_LEAGUE, "position": "te"}).json()
    assert d["position"] == "TE" and d["total"] == 30 and all(x["position"] == "TE" for x in d["rows"])
    assert [x["pos_rank"] for x in d["rows"]] == list(range(1, 31))
    assert d["n_rookies"] == 146                                               # the class size does not filter
    assert client.get(ROUTE, params={"league": TEST_LEAGUE, "position": "nope"}).json()["position"] == "ALL"


def test_the_viewers_team(client):
    d = client.get(ROUTE, params={"league": DYNASTY, "team": 12}).json()
    assert d["you"]["roster_id"] == 12 and d["you"]["n"] == len(d["you"]["rookies"])
    assert all(x["yours"] and x["rostered_by_roster_id"] == 12 for x in d["you"]["rookies"])
    assert sum(1 for x in d["rows"] if x["yours"]) == d["you"]["n"]
    assert client.get(ROUTE, params={"league": DYNASTY, "team": 99}).json()["you"]["n"] == 0


def test_a_reference_key_answers_with_no_owners(client):
    d = client.get(ROUTE, params={"league": "ref:half.sf"}).json()
    assert d["available"] and d["ownership"] is False and d["rostered"] is None and d["total"] == 146
    assert all(x["rostered_by_roster_id"] is None for x in d["rows"])
    assert client.get(ROUTE, params={"league": "ref:half.sf", "team": 1}).status_code == 404


def test_unknown_league_is_404(client):
    assert client.get(ROUTE, params={"league": "123456789012345678"}).status_code == 404


def test_no_file_says_so(client, monkeypatch, tmp_path):
    monkeypatch.setenv(RB.CSV_ENV, str(tmp_path / "missing.csv"))
    RB.reset()
    d = client.get(ROUTE, params={"league": TEST_LEAGUE}).json()
    assert d["available"] is False and d["reason"] == "no_board" and d["words"] == RK.NO_BOARD_WORDS


# ---- the December 2026 audit, P0 (availability): one predicate, labelled on every row; the counts reconcile
def _by_label(rows: list[dict]) -> dict[str, int]:
    out = {k: 0 for k in RB.AVAILABILITY}
    for x in rows:
        out[x["availability"]] += 1
    return out


@pytest.mark.parametrize(("league", "team", "fmt"), [(SCRUBS, 2, "redraft"), (DYNASTY, 12, "dynasty"), (TEST_LEAGUE, 3, "redraft")])
def test_availability_is_one_predicate_and_the_counts_reconcile(client, league, team, fmt):
    d = client.get(ROUTE, params={"league": league, "team": team}).json()
    c, rows = d["counts"], d["rows"]
    assert d["ownership_league"] == {"league_id": league, "league_name": d["league_name"]}
    assert {x["availability"] for x in rows} <= set(RB.AVAILABILITY)
    # the summary and the filter are the same thing: the counts ARE the labels counted
    assert {k: c[k] for k in RB.AVAILABILITY} == _by_label(rows)
    assert c["free"] + c["rostered"] + c["identity_unresolved"] + c["data_unavailable"] == c["total"] == d["n_rookies"] == 146
    # free = a known Sleeper id on no roster; nobody without a Sleeper id is ever free
    for x in rows:
        if x["availability"] == "free":
            assert x["sleeper_id"] and x["rostered_by_roster_id"] is None and x["availability_words"] == "free agent"
        elif x["availability"] == "rostered":
            assert x["sleeper_id"] and x["rostered_by_roster_id"] is not None and x["rostered_by_team"]
        elif x["availability"] == "identity_unresolved":
            assert not x["sleeper_id"] and x["rostered_by_roster_id"] is None
            assert x["availability_reason"] in ("not_in_id_table", "no_sleeper_id") and "not checked" in x["availability_words"]
    # yours ⊂ rostered
    mine = [x for x in rows if x["yours"]]
    assert c["mine"] == d["you"]["n"] == len(mine) <= c["rostered"] and all(x["availability"] == "rostered" for x in mine)
    # the per-position counts reconcile to the class
    for k in (*RB.AVAILABILITY, "total", "mine"):
        assert sum(p[k] for p in d["counts_by_position"].values()) == c[k]
    assert d["rostered"] == c["rostered"] and c["data_unavailable"] == 0


def test_the_audits_snapshot_shape_on_both_leagues(client):
    """The fixtures' own numbers (the audit's 104/63 free were the screen's, a day earlier, with the four rookies the id
    table knows without a Sleeper id still counted free): 33 not in the id table + 4 without a Sleeper id = 37 unresolved
    in both leagues — identity is the board's, not the league's."""
    los = client.get(ROUTE, params={"league": SCRUBS}).json()["counts"]
    dyn = client.get(ROUTE, params={"league": DYNASTY}).json()["counts"]
    assert los["identity_unresolved"] == dyn["identity_unresolved"] == 37
    assert (los["free"], los["rostered"]) == (103, 6) and (dyn["free"], dyn["rostered"]) == (61, 48)
    assert los["mine"] is None                                  # no team asked: nobody's "yours"
    rows = client.get(ROUTE, params={"league": DYNASTY}).json()["rows"]
    reasons = [x["availability_reason"] for x in rows if x["availability"] == "identity_unresolved"]
    assert reasons.count("not_in_id_table") == 33 and reasons.count("no_sleeper_id") == 4


def test_the_position_filter_keeps_the_class_counts_and_yours(client):
    whole = client.get(ROUTE, params={"league": DYNASTY, "team": 12}).json()
    te = client.get(ROUTE, params={"league": DYNASTY, "team": 12, "position": "TE"}).json()
    assert te["counts"] == whole["counts"] and te["you"] == whole["you"]
    assert _by_label(te["rows"]) == {k: te["counts_by_position"]["TE"][k] for k in RB.AVAILABILITY}


def test_unreadable_rosters_make_every_row_data_unavailable(client, monkeypatch):
    from league_lab import anyleague as A
    cl = A.sleeper()
    real = cl.rosters
    monkeypatch.setattr(type(cl), "rosters", lambda self, lid: [dict(r, players=None) for r in real(lid)])
    RK.clear()
    d = client.get(ROUTE, params={"league": SCRUBS, "team": 2}).json()
    c = d["counts"]
    assert c["data_unavailable"] == c["total"] == 146 and c["free"] == c["rostered"] == c["mine"] == 0
    assert d["ownership_readable"] is False and d["ownership_unreadable_words"] == RB.NO_ROSTERS_WORDS["rosters_empty"]
    assert d["rostered"] is None and all(x["availability_words"] == RB.NO_ROSTERS_WORDS["rosters_empty"] for x in d["rows"])


def test_a_reference_key_has_no_availability(client):
    d = client.get(ROUTE, params={"league": "ref:half.sf"}).json()
    assert d["counts"] is None and d["ownership_league"] is None and all(x["availability"] is None for x in d["rows"])


def test_the_pure_predicate():
    r = RB.Rookie("1", "A", "WR", None, 1.0, None, None, None, None, None, None)
    assert RB.availability(r, {"9": 1}) == ("identity_unresolved", "not_in_id_table")
    r.gsis_id, r.mapped = "00-1", True
    assert RB.availability(r, {"9": 1}) == ("identity_unresolved", "no_sleeper_id")
    r.sleeper_id = "9"
    assert RB.availability(r, {"9": 1}) == ("rostered", None) and RB.availability(r, {"8": 1}) == ("free", None)
    assert RB.availability(r, None) == ("data_unavailable", None)
    assert RB.owner_map([]) == (None, "no_rosters") and RB.owner_map([{"roster_id": 1, "players": None}]) == (None, "rosters_empty")
    assert RB.owner_map([{"roster_id": 2, "players": ["9"]}]) == ({"9": 2}, None)


def test_record_e2e_answers(client):
    """The answers web/e2e replays for the Rookies screen (web/fixtures/rookies_<league>.json)."""
    for league, team in ((TEST_LEAGUE, 3), (DYNASTY, 12), (SCRUBS, 2)):
        r = client.get(ROUTE, params={"league": league, "team": team})
        assert r.status_code == 200
        f = ROOT / "web" / "fixtures" / f"rookies_{league}.json"
        f.write_text(json.dumps(r.json(), separators=(",", ":")) + "\n")
