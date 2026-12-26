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


def test_a_player_back_in_college_is_not_a_rookie_of_this_class(client, monkeypatch):
    from league_lab_api import prospects
    before = client.get(ROUTE, params={"league": TEST_LEAGUE}).json()
    gone = next(x for x in before["rows"] if not x["mapped"] and not x["team"])
    asked = []
    monkeypatch.setattr(prospects, "answer", lambda y: asked.append(y) or {
        "available": True, "rows": [{"name": gone["name"], "position": gone["position"]}]})
    RK.clear()
    d = client.get(ROUTE, params={"league": TEST_LEAGUE}).json()
    assert asked and set(asked) == {2027}
    assert d["returned"] == 1 and d["n_rookies"] == 145 and d["unmapped"] == 32
    assert gone["name"] not in {x["name"] for x in d["rows"]} and [x["rank"] for x in d["rows"]] == list(range(1, 146))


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


def test_record_e2e_answers(client):
    """The answers web/e2e replays for the Rookies screen (web/fixtures/rookies_<league>.json)."""
    for league, team in ((TEST_LEAGUE, 3), (DYNASTY, 12)):
        r = client.get(ROUTE, params={"league": league, "team": team})
        assert r.status_code == 200
        f = ROOT / "web" / "fixtures" / f"rookies_{league}.json"
        f.write_text(json.dumps(r.json(), separators=(",", ":")) + "\n")
