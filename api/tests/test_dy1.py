"""DY-1 (Iteration 39): ``GET /api/draft-intel`` (league_lab_api/draft_intel.py) on the Test League's three synthetic
drafts (tests/fixtures/make_dy1_fixtures.py; fixture mode, no database, no Sleeper): the answer's shape and the scripted
verdicts, the viewer's team, the cache (one chain read per league), a reference key (needs_league), a MyFantasyLeague
key (said, never a 500), a league without a draft, the bucket, and the recording the web's fixture e2e replays."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from league_lab_api import draft_intel as DIA
from league_lab_api import ratelimit
from league_lab_api.settings import ROOT

from .conftest import SLEEPER_FIXTURES

ROUTE = "/api/draft-intel"
TEST_LEAGUE = "9000000000000000001"


@pytest.fixture(autouse=True)
def _no_kept_answer():
    DIA.clear()
    yield
    DIA.clear()


def test_the_bucket_is_research():
    assert ratelimit.bucket_for("GET", ROUTE, f"league={TEST_LEAGUE}") == "research"


def test_the_answer_on_the_test_league(client):
    r = client.get(ROUTE, params={"league": TEST_LEAGUE, "team": 1})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["available"] is True and d["league_name"] == "Test League" and d["seasons"] == [2024, 2025, 2026]
    assert d["total_picks"] == 450 and d["kept"] == 0 and d["returning"] == {"n": 9, "of": 10}
    assert [x["kind"] for x in d["drafts"]] == ["redraft"] * 3 and all(x["picks"] == 150 for x in d["drafts"])
    assert d["scoring_label"]
    by = {m["display_name"]: m for m in d["managers"]}
    assert by["Manager 1"]["you"] and d["you"]["display_name"] == "Manager 1" and d["roster_id"] == 1
    want = {"Manager 1": "rb", "Manager 2": "early_qb", "Manager 3": "early_te", "Manager 4": "wr", "Manager 5": "late_qb",
            "Manager 6": "late_te", "Manager 7": "depth", "Manager 8": "mix", "Manager 9": "early_te", "Manager 10": "late_qb"}
    assert {k: by[k]["archetype"]["key"] for k in want} == want
    assert by["Manager 1"]["opener"] == "RB-RB" and by["Manager 1"]["early"]["RB"] == 12
    assert by["Manager 9"]["repeat_picks"][0]["seasons"] == [2024, 2025, 2026]
    assert not by["Manager 10"]["returning"] and by["Manager 10"]["seasons"] == [2025, 2026]
    assert by["Old Manager"]["in_league_now"] is False
    assert by["Manager 2"]["headline"]["words"] == "QB by Round 3 in 3 of 3 drafts"
    assert len(d["franchises"]) == 10 and d["between"]["order"] == "unsettled"
    assert len(d["timing"]) == 30 and {t["season"] for t in d["timing"]} == {2024, 2025, 2026}
    assert [t["key"] for t in d["takeaways"]] == ["patterns", "build", "leverage", "loyalty"]
    assert abs(sum(d["league_mix"][p] for p in ("RB", "WR", "QB", "TE", "other")) - 1) < 1e-9
    assert d["on_demand"]["seasons_fetched"] == 3


def test_without_a_team_nobody_is_you_and_the_chain_is_read_once(client):
    from league_lab import anyleague as A
    r = client.get(ROUTE, params={"league": TEST_LEAGUE})
    assert r.status_code == 200 and r.json()["you"] is None and r.json()["roster_id"] is None
    calls = A.sleeper().calls
    r2 = client.get(ROUTE, params={"league": TEST_LEAGUE, "team": 2})
    assert r2.status_code == 200 and r2.json()["you"]["display_name"] == "Manager 2"
    assert A.sleeper().calls - calls <= 1                 # the rosters for the team at most; no second chain read
    assert client.get(ROUTE, params={"league": TEST_LEAGUE, "team": 99}).status_code == 404


def test_a_reference_key_needs_a_league(client):
    r = client.get(ROUTE, params={"league": "ref:half"})
    assert r.status_code == 404 and r.json()["code"] == "needs_league"


def test_a_mfl_key_is_said_not_served(client):
    r = client.get(ROUTE, params={"league": "mfl:70587"})
    assert r.status_code == 200
    d = r.json()
    assert d["available"] is False and d["reason"] == "provider" and "MFL" in d["words"] and "Sleeper" in d["words"]


def test_a_league_without_a_draft_says_so(client, tmp_path, monkeypatch):
    """The house dynasty fixture has no drafts file: fixture mode answers [] for it (what Sleeper answers for a league
    whose draft has not been created)."""
    from league_lab import anyleague as A
    r = client.get(ROUTE, params={"league": "1321941740235550720"})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["available"] is False and d["reason"] == "no_draft" and d["words"] == DIA.NO_DRAFT_WORDS
    assert A.sleeper().calls >= 1


def test_an_unknown_league_is_a_404(client):
    assert client.get(ROUTE, params={"league": "9000000000000000099"}).status_code == 404


def test_record_e2e_answer(client):
    """The answer web/e2e replays for the Draft screen (web/fixtures/draft-intel_<league>.json)."""
    r = client.get(ROUTE, params={"league": TEST_LEAGUE, "team": 3})        # the Test League's e2e roster
    assert r.status_code == 200
    f = ROOT / "web" / "fixtures" / f"draft-intel_{TEST_LEAGUE}.json"
    f.parent.mkdir(parents=True, exist_ok=True)
    body = r.json()
    body["on_demand"]["seconds"] = 0.0                    # a recording does not change with the machine's speed
    f.write_text(json.dumps(body, separators=(",", ":")) + "\n")
    assert Path(SLEEPER_FIXTURES / f"drafts_{TEST_LEAGUE}.json").exists()
