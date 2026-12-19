"""PR 3 (ISAF Mobile Navigation): ``GET /api/team/picks`` (league_lab_api/team_picks.py) on the house dynasty fixture
(fixture mode, no database, no Sleeper). The fixture's traded picks are the production regression case: roster 12
(Shake & Bake in production; "Team 11" in the anonymised fixture) sent its own 2027 3rd to roster 8 (Taco Corp.) and
holds roster 9's (Them GriDDy Njigba's). Also: a redraft league answers not_dynasty, a MFL key is said, a reference key
needs a league, an unknown team is a 404, unread traded picks are said, and the recording web/e2e replays."""

from __future__ import annotations

import json
import shutil

import pytest

from league_lab_api import ratelimit
from league_lab_api import team_picks as TP
from league_lab_api.settings import ROOT

from .conftest import DYNASTY, SCRUBS, SLEEPER_FIXTURES

ROUTE = "/api/team/picks"


@pytest.fixture(autouse=True)
def _no_kept_answer():
    TP.clear()
    yield
    TP.clear()


def test_the_bucket_is_research():
    assert ratelimit.bucket_for("GET", ROUTE, f"league={DYNASTY}&team=12") == "research"


def test_the_regression_case(client):
    r = client.get(ROUTE, params={"league": DYNASTY, "team": 12})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["available"] is True and d["team"] == 12 and d["format"] == "superflex"
    assert d["seasons"] == [2027, 2028, 2029] and d["rounds"] == 4 and d["ownership_known"] is True and d["issues"] == []
    thirds = [p for p in d["owned"] if p["season"] == 2027 and p["round"] == 3]
    assert len(thirds) == 1 and thirds[0]["origin"] == "acquired" and thirds[0]["original_roster_id"] == 9
    assert thirds[0]["pick_label"] == "2027 3rd" and thirds[0]["order_confirmed"] is False
    assert thirds[0]["board_href"] == "/prospects?class=2027&format=superflex"
    assert thirds[0]["film_href"] == "/film?level=college&class_year=2027"
    assert [(p["season"], p["round"], p["owner_roster_id"]) for p in d["traded_away"]] == [(2027, 3, 8)]
    assert d["by_season"][0] == {"season": 2027, "owned": 4, "own": 3, "acquired": 1, "traded_away": 1, "default": 4, "net": 0}
    assert len(d["owned"]) == 12 and all(p["certain"] for p in d["owned"])
    # the other side of each move
    taco = client.get(ROUTE, params={"league": DYNASTY, "team": 8}).json()
    assert sorted(p["original_roster_id"] for p in taco["owned"] if p["season"] == 2027 and p["round"] == 3) == [8, 12]
    nj = client.get(ROUTE, params={"league": DYNASTY, "team": 9}).json()
    assert [(p["round"], p["owner_roster_id"]) for p in nj["traded_away"]] == [(3, 12)]


def test_redraft_mfl_reference_and_unknown_team(client):
    d = client.get(ROUTE, params={"league": SCRUBS, "team": 2}).json()
    assert d["available"] is False and d["reason"] == "not_dynasty" and "owned" not in d
    d = client.get(ROUTE, params={"league": "mfl:70587", "team": 1}).json()
    assert d["available"] is False and d["reason"] == "provider" and "Sleeper" in d["words"]
    r = client.get(ROUTE, params={"league": "ref:half", "team": 1})
    assert r.status_code == 404 and r.json()["code"] == "needs_league"
    assert client.get(ROUTE, params={"league": DYNASTY, "team": 99}).status_code == 404
    assert client.get(ROUTE, params={"league": "9000000000000000099", "team": 1}).status_code == 404


def test_unread_traded_picks_are_said_not_guessed(client, monkeypatch):
    from league_lab import anyleague as A
    from league_lab.sleeper_client import Sleeper

    def boom(self, league_id):
        raise A.SleeperUnavailable("down")
    with monkeypatch.context() as m:
        m.setattr(Sleeper, "traded_picks", boom)
        d = client.get(ROUTE, params={"league": DYNASTY, "team": 12}).json()
    assert d["available"] is True and d["ownership_known"] is False and d["words"] == TP.UNREAD_WORDS
    assert all(not p["certain"] and p["uncertain_reason"] == "unread" for p in d["owned"])
    assert d["traded_away"] == [] and len(d["owned"]) == 12
    assert client.get(ROUTE, params={"league": DYNASTY, "team": 12}).json()["ownership_known"] is True   # not kept


def test_record_e2e_answer(client, tmp_path, monkeypatch):
    """The answer web/e2e replays (web/fixtures/team-picks_<league>_12.json), with production's team names (the web
    fixtures' rosters file) in place of the anonymised ones, so the e2e reads the regression case as the owner does."""
    from league_lab import anyleague as A
    fx = tmp_path / "sleeper"
    shutil.copytree(SLEEPER_FIXTURES, fx)
    names = {r["roster_id"]: r["team_name"] for r in json.loads((ROOT / "web" / "fixtures" / f"rosters_{DYNASTY}.json").read_text())}
    rosters = json.loads((fx / f"rosters_{DYNASTY}.json").read_text())
    users = json.loads((fx / f"users_{DYNASTY}.json").read_text())
    owner = {r["owner_id"]: r["roster_id"] for r in rosters}
    for u in users:
        if u["user_id"] in owner:
            u.setdefault("metadata", {})["team_name"] = names[owner[u["user_id"]]]
    (fx / f"users_{DYNASTY}.json").write_text(json.dumps(users))
    monkeypatch.setenv(A.FIXTURES_ENV, str(fx))
    A._default = None
    r = client.get(ROUTE, params={"league": DYNASTY, "team": 12})
    assert r.status_code == 200
    d = r.json()
    got = next(p for p in d["owned"] if p["season"] == 2027 and p["round"] == 3)
    assert d["team_name"] == "Shake & Bake" and got["original_team"] == "Them GriDDy Njigba’s"
    assert d["traded_away"][0]["owner_team"] == "Taco Corp."
    out = ROOT / "web" / "fixtures" / f"team-picks_{DYNASTY}_12.json"
    out.write_text(json.dumps(d, separators=(",", ":"), ensure_ascii=False) + "\n")
    # ISAF build review §2: the other side of the swap — roster 8 (Taco Corp.) holds Shake & Bake's 2027 3rd; Team's
    # "another manager's roster" view replays it
    r = client.get(ROUTE, params={"league": DYNASTY, "team": 8})
    assert r.status_code == 200
    d8 = r.json()
    assert d8["team_name"] == "Taco Corp."
    assert any(p["season"] == 2027 and p["round"] == 3 and p["original_team"] == "Shake & Bake" for p in d8["owned"])
    (ROOT / "web" / "fixtures" / f"team-picks_{DYNASTY}_8.json").write_text(
        json.dumps(d8, separators=(",", ":"), ensure_ascii=False) + "\n")
    # the Test League is a redraft league: the component must draw nothing there
    r = client.get(ROUTE, params={"league": "9000000000000000001", "team": 3})
    assert r.status_code == 200 and r.json()["reason"] == "not_dynasty"
    (ROOT / "web" / "fixtures" / "team-picks_9000000000000000001_3.json").write_text(
        json.dumps(r.json(), separators=(",", ":"), ensure_ascii=False) + "\n")
