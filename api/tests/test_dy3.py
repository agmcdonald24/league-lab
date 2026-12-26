"""DY-3 (Iteration 39): ``GET /api/dynasty`` (league_lab_api/dynasty.py) and the card's ``dynasty`` field on the fixture
excerpt of DynastyProcess's values (tests/fixtures/ff/values.csv; fixture mode, no database, no network): the league's
flavour, the override, ownership through Sleeper ids for a Sleeper and an MFL league, the roster totals, the picks, a
reference key, the viewer's team, no value file, the bucket, and the recordings the web's fixture e2e replays."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from league_lab import dynasty_values as DV
from league_lab import player_ids as PI

from league_lab_api import dynasty as DYA
from league_lab_api import ratelimit
from league_lab_api.settings import ROOT

from .conftest import SLEEPER_FIXTURES

ROUTE = "/api/dynasty"
TEST_LEAGUE = "9000000000000000001"      # 10 teams, one QB
DYNASTY = "1321941740235550720"          # 12 teams, superflex
ALLEN = "00-0034857"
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


def test_the_bucket_is_research():
    assert ratelimit.bucket_for("GET", ROUTE, f"league={TEST_LEAGUE}") == "research"


def test_a_one_quarterback_league_answers_in_its_flavour_with_owners(client):
    r = client.get(ROUTE, params={"league": TEST_LEAGUE})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["available"] is True and d["league_name"] == "Test League"
    assert d["flavour"] == "1qb" and d["league_flavour"] == "1qb" and d["flavour_words"] == "one quarterback"
    assert d["flavour_reason"] == "this league starts one quarterback"
    assert d["source"]["name"] == "DynastyProcess" and d["source"]["scrape_date"] == "2026-12-11"
    assert d["source"]["date_words"] == "11 Dec 2026" and "FantasyPros" in d["source"]["derived_from"]
    rows = d["rows"]
    assert d["total"] == len(rows) == 155 and [x["rank"] for x in rows] == list(range(1, 156))
    assert [x["value"] for x in rows] == sorted((x["value"] for x in rows), reverse=True)
    assert rows[0]["name"] == "Jaxon Smith-Njigba" and rows[0]["value"] == rows[0]["value_1qb"] == 10256
    owned = [x for x in rows if x["rostered_by_roster_id"] is not None]
    assert len(owned) == 136 and all(x["rostered_by_team"] for x in owned) and not any(x["yours"] for x in rows)
    assert d["ownership"] is True and d["you"] is None and d["unmapped"] == 3
    rs = d["rosters"]
    assert len(rs) == 10 and [x["rank"] for x in rs] == list(range(1, 11))
    assert [x["total"] for x in rs] == sorted((x["total"] for x in rs), reverse=True)
    assert all(x["n_valued"] > 0 and x["top"]["value"] >= 0 and x["team_name"] for x in rs)
    assert sum(x["n_valued"] for x in rs) == 136
    picks = d["picks"]
    # the source keeps the 60 slots of the 2026 class all season; the pinned day (3 October 2026) is after its drafts
    assert len(picks) == 25 and picks[0]["label"] == "2027 Early 1st" and {x["season"] for x in picks} == {2027, 2028}
    assert [x["value"] for x in picks] == sorted((x["value"] for x in picks), reverse=True)


def test_the_superflex_override_moves_the_quarterbacks_up(client):
    one = client.get(ROUTE, params={"league": TEST_LEAGUE}).json()
    sf = client.get(ROUTE, params={"league": TEST_LEAGUE, "flavour": "sf"}).json()
    assert sf["flavour"] == "sf" and sf["league_flavour"] == "1qb" and sf["flavour_words"] == "superflex"
    assert sf["rows"][0]["name"] == "Josh Allen" and sf["rows"][0]["value"] == 10136
    assert one["rows"][0]["name"] != "Josh Allen"
    assert sf["picks"][0]["label"] == "2027 Early 1st" and sf["picks"][0]["value"] != one["picks"][0]["value"]
    assert client.get(ROUTE, params={"league": TEST_LEAGUE, "flavour": "2QB"}).json()["flavour"] == "sf"
    assert client.get(ROUTE, params={"league": TEST_LEAGUE, "flavour": "nonsense"}).json()["flavour"] == "1qb"


def test_a_superflex_league_answers_superflex_by_default(client):
    d = client.get(ROUTE, params={"league": DYNASTY}).json()
    assert d["league_flavour"] == "sf" and d["flavour"] == "sf"
    assert d["flavour_reason"] == "this league starts two quarterback slots" and len(d["rosters"]) == 12


def test_a_position_rank_is_a_place_one_player_each(client):
    for fl in ("1qb", "sf"):
        rows = client.get(ROUTE, params={"league": TEST_LEAGUE, "flavour": fl}).json()["rows"]
        for pos in ("QB", "RB", "WR", "TE"):
            mine = [x for x in rows if x["position"] == pos]
            assert [x["pos_rank"] for x in mine] == list(range(1, len(mine) + 1))      # not the rounded average rank
        only = client.get(ROUTE, params={"league": TEST_LEAGUE, "flavour": fl, "position": "WR"}).json()["rows"]
        assert [x["pos_rank"] for x in only] == list(range(1, len(only) + 1))


def test_team_codes_are_the_warehouses(client):
    teams = {x["team"] for x in client.get(ROUTE, params={"league": TEST_LEAGUE}).json()["rows"]}
    assert "LA" in teams and "JAX" in teams and not teams & {"LAR", "JAC"}


def test_a_seasons_picks_are_priced_until_its_drafts_are_over(client):
    from league_lab import clock
    with clock.pinned("2026-08-20T12:00:00Z"):
        DYA.clear()
        assert client.get(ROUTE, params={"league": "ref:half"}).json()["picks"][0]["label"] == "2026 Pick 1.01"
    assert DYA._pick_season({"season": "2026", "status": "in_season"}) == 2027
    assert DYA._pick_season({"season": "2026", "status": "pre_draft"}) == 2026      # its own draft is still to come
    assert DYA._pick_season(None) == 2027


def test_the_position_filter(client):
    d = client.get(ROUTE, params={"league": TEST_LEAGUE, "position": "qb"}).json()
    assert d["position"] == "QB" and d["rows"] and all(x["position"] == "QB" for x in d["rows"])
    assert [x["rank"] for x in d["rows"]] == list(range(1, len(d["rows"]) + 1))
    assert client.get(ROUTE, params={"league": TEST_LEAGUE, "position": "K"}).json()["position"] == "ALL"


def test_the_viewers_team(client):
    d = client.get(ROUTE, params={"league": TEST_LEAGUE, "team": 3}).json()
    you = d["you"]
    assert you["roster_id"] == 3 and you["of"] == 10 and 1 <= you["rank"] <= 10 and you["players"]
    assert all(x["yours"] for x in you["players"]) and all(x["rostered_by_roster_id"] == 3 for x in you["players"])
    assert sum(1 for x in d["rows"] if x["yours"]) == you["n_valued"]
    assert client.get(ROUTE, params={"league": TEST_LEAGUE, "team": 99}).status_code == 404
    plain = client.get(ROUTE, params={"league": TEST_LEAGUE}).json()          # the kept answer is not marked
    assert not any(x["yours"] for x in plain["rows"]) and plain["you"] is None


def test_a_reference_key_answers_the_list_with_no_owners(client):
    d = client.get(ROUTE, params={"league": "ref:half.sf"}).json()
    assert d["available"] is True and d["league_flavour"] == "sf" and d["ownership"] is False
    assert d["rosters"] == [] and all(x["rostered_by_roster_id"] is None for x in d["rows"])
    assert d["flavour_reason"] == "a superflex reference league"
    assert client.get(ROUTE, params={"league": "ref:half"}).json()["league_flavour"] == "1qb"
    assert client.get(ROUTE, params={"league": "ref:half.sf", "team": 1}).status_code == 404


def test_an_mfl_league_owns_through_sleeper_ids(client):
    d = client.get(ROUTE, params={"league": "mfl:70587"}).json()
    assert d["available"] is True and d["ownership"] is True and d["rosters"]
    assert any(x["rostered_by_roster_id"] is not None for x in d["rows"])


def test_unknown_league_is_404(client):
    assert client.get(ROUTE, params={"league": "9999999999999999999"}).status_code == 404


def test_no_value_file_says_so(client, monkeypatch, tmp_path):
    monkeypatch.setenv(DV.CSV_ENV, str(tmp_path / "missing.csv"))
    DV.reset()
    d = client.get(ROUTE, params={"league": TEST_LEAGUE}).json()
    assert d == {**d, "available": False, "reason": "no_values", "words": DYA.NO_VALUES_WORDS}
    assert client.get(ROUTE, params={"league": TEST_LEAGUE, "team": 3}).json()["available"] is False


def test_the_card_line(client):
    c = DYA.card(TEST_LEAGUE, ALLEN)
    assert c["league_flavour"] == "1qb" and c["value"] == 6846 and c["value_sf"] == 10136
    assert c["words"] == ("Dynasty value 6,846 in one quarterback (QB1 by the experts' consensus; 10,136 in superflex). "
                          "DynastyProcess, from FantasyPros, 11 Dec 2026.")
    assert DYA.card(DYNASTY, ALLEN)["words"].startswith("Dynasty value 10,136 in superflex (QB1 by the experts' consensus; 6,846 in one quarterback).")
    assert DYA.card("ref:half.sf", ALLEN)["league_flavour"] == "sf"
    assert DYA.card(TEST_LEAGUE, "00-0000000") is None and DYA.card(TEST_LEAGUE, None) is None
    r = client.get(f"/api/player/{ALLEN}", params={"league": TEST_LEAGUE, "source": "sleeper"})
    if r.status_code == 200:                                   # the card itself needs no database on this path
        assert r.json()["dynasty"]["value"] == 6846


def test_record_e2e_answers(client):
    """The answers web/e2e replays for the Dynasty screen (web/fixtures/dynasty_<league>.json)."""
    out = Path(ROOT) / "web" / "fixtures"
    for league, team in ((TEST_LEAGUE, 3), (DYNASTY, 12)):
        d = client.get(ROUTE, params={"league": league, "team": team}).json()
        assert d["available"] is True and d["you"]["roster_id"] == team
        (out / f"dynasty_{league}.json").write_text(json.dumps(d, indent=1) + "\n")
