"""DY-2 (Iteration 39): ``GET /api/recap`` (league_lab_api/recap.py; the rules in league_lab.recap) in fixture mode:
the Test League (player points in weeks 1–2 only, no starters, a 15-round redraft chain: no rookie draft to grade),
the house dynasty league (no player points at all: every player-level section says so), the cache, the viewer's team,
a reference key, a MyFantasyLeague key, the bucket, and the recordings the web's fixture e2e replays."""

from __future__ import annotations

import json

import pytest

from league_lab_api import ratelimit
from league_lab_api import recap as RA
from league_lab_api.settings import ROOT

ROUTE = "/api/recap"
TEST_LEAGUE = "9000000000000000001"
DYNASTY = "1321941740235550720"


@pytest.fixture(autouse=True)
def _no_kept_answer():
    RA.clear()
    yield
    RA.clear()


def test_the_bucket_is_research():
    assert ratelimit.bucket_for("GET", ROUTE, f"league={TEST_LEAGUE}") == "research"


def test_the_test_league_recap(client):
    r = client.get(ROUTE, params={"league": TEST_LEAGUE, "team": 3})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["available"] is True and d["league_name"] == "Test League" and d["season"] == 2026 and d["teams"] == 10
    assert d["you"]["roster_id"] == 3 and d["roster_id"] == 3
    st = d["standings"]
    assert st["available"] and st["weeks"] == 2 and len(st["rows"]) == 10        # last_scored_leg 2 in the fixture
    assert all(r["games"] == 2 for r in st["rows"]) and st["rows"][0]["standing"] == 1
    assert all(k in st["rows"][0] for k in ("all_play_pct", "luck_wins", "expected_wins", "stddev_points"))
    assert d["chaos"]["available"] and d["chaos"]["highest_week"]["points"] > 0 and d["chaos"]["closest_game"]
    assert d["shame"]["available"] and d["shame"]["worst_week"]["points"] is not None
    assert d["shame"]["bench"]["available"] is False and d["shame"]["bench"]["reason"] == "no_starters"
    # the two scored weeks carry player points but no starters: the sections built on them answer, with their basis said
    assert d["starter_points"]["available"] and d["starter_points"]["basis"] == "rostered"
    assert d["mvp"]["available"] and d["mvp"]["top"][0]["league_points"] > 0
    assert d["waivers"]["available"] and d["waivers"]["moves"] > 0 and d["waivers"]["pickups_basis"] == "rostered"
    assert d["trades"]["available"] and d["trades"]["n"] >= 1 and d["trades"]["rows"][0]["sides"]
    # a redraft league: rookie-draft grades do not apply (the section is left out, not shown empty); this season's
    # draft is read in hindsight instead
    assert d["league_type"] == "redraft" and d["rookie_drafts"]["available"] is False and d["rookie_drafts"]["applies"] is False
    assert d["draft_returns"]["available"] and d["draft_returns"]["picks"] == 150
    assert d["story"]["roster_id"] == 3 and d["story"]["league_type"] == "redraft"
    assert d["history"]["available"] and d["history"]["n_seasons"] == 3 and [s["season"] for s in d["history"]["seasons"]] == [2024, 2025, 2026]
    assert len(d["history"]["all_time"]) == 10 and all(a["roster_id"] for a in d["history"]["all_time"])      # franchises, not users
    assert any(len(a["managers"]) == 2 for a in d["history"]["all_time"])                                   # the roster that changed hands names both
    assert d["superlatives"] and all({"title", "team_name", "why"} <= set(s) for s in d["superlatives"])
    assert d["on_demand"]["seasons_in_chain"] == 3 and d["on_demand"]["transaction_rounds"] == 3


def test_the_dynasty_league_says_what_it_cannot_grade(client):
    r = client.get(ROUTE, params={"league": DYNASTY})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["available"] is True and d["teams"] == 12 and d["standings"]["available"]
    assert d["starter_points"]["available"] is False and d["starter_points"]["reason"] == "no_player_points"
    assert d["mvp"]["available"] is False and d["waivers"]["pickups_basis"] == "none"
    assert d["waivers"]["available"] and d["trades"]["available"]
    assert all(s["immediate"]["starter_points"] is None and s["immediate"]["rostered_points"] is None for t in d["trades"]["rows"] for s in t["sides"])
    assert d["rookie_drafts"]["available"] is False          # no drafts fixture for this league
    assert d["you"] is None and d["roster_id"] is None


def test_the_answer_is_kept_an_hour_and_the_team_is_checked(client):
    from league_lab import anyleague as A
    client.get(ROUTE, params={"league": TEST_LEAGUE})
    calls = A.sleeper().calls
    r2 = client.get(ROUTE, params={"league": TEST_LEAGUE, "team": 2})
    assert r2.status_code == 200 and r2.json()["you"]["roster_id"] == 2
    assert A.sleeper().calls == calls                       # the standings know the team: no second Sleeper read
    assert client.get(ROUTE, params={"league": TEST_LEAGUE, "team": 99}).status_code == 404


def test_a_reference_key_needs_a_league(client):
    r = client.get(ROUTE, params={"league": "ref:half"})
    assert r.status_code == 404 and r.json()["code"] == "needs_league"


def test_a_mfl_key_is_said_not_served(client):
    r = client.get(ROUTE, params={"league": "mfl:70587"})
    assert r.status_code == 200
    d = r.json()
    assert d["available"] is False and d["reason"] == "provider" and "MFL" in d["words"]


def test_an_unknown_league_is_a_404(client):
    assert client.get(ROUTE, params={"league": "9000000000000000099"}).status_code == 404


def test_record_e2e_answers(client):
    """The answers web/e2e replays for the Recap screen (web/fixtures/recap_<league>.json)."""
    for league, team in ((TEST_LEAGUE, 3), (DYNASTY, None)):
        r = client.get(ROUTE, params={"league": league, **({"team": team} if team else {})})
        assert r.status_code == 200
        f = ROOT / "web" / "fixtures" / f"recap_{league}.json"
        f.parent.mkdir(parents=True, exist_ok=True)
        d = r.json()
        d["on_demand"]["seconds"] = 0.0                     # the one field that moves between runs
        f.write_text(json.dumps(d, separators=(",", ":")) + "\n")
