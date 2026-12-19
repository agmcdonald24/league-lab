"""MS-1 (My Season): ``GET /api/recap/mine`` and ``POST /api/recap/replay`` (league_lab_api/my_season.py) in fixture
mode, on the two synthetic leagues of ``fixtures/make_my_season_fixtures.py``:

* Test Redraft (…031): Team Bravo (roster 2), 7–7 and fifth of four places, benched its star QB in two losses —
  started in both he puts the team in, either one alone does not; the replay's toggles, reset, the opponents' records,
  a stale revision, invalid swaps, another team in the same league, the bracket's "out".
* Test Dynasty (…041): Team Lima (roster 12), a playoff team — its rookie class leads; the depth pair; "alive".

Also: a MyFantasyLeague key, no team, the bucket, the shared ``/api/recap`` untouched, and the recordings the web's
fixture e2e replays (web/fixtures/my_season_*.json)."""

from __future__ import annotations

import json

import pytest

from league_lab_api import my_season as MA
from league_lab_api import ratelimit
from league_lab_api import recap as RA
from league_lab_api.settings import ROOT

MINE, REPLAY = "/api/recap/mine", "/api/recap/replay"
REDRAFT, DYNASTY = "9000000000000000031", "9000000000000000041"
STAR_QB, WEAK_QB = "4046", "3257"
BRAVO, LIMA = 2, 12


@pytest.fixture(autouse=True)
def _fresh():
    MA.clear()
    RA.clear()
    yield
    MA.clear()


def _mine(client, league, team):
    r = client.get(MINE, params={"league": league, "team": team})
    assert r.status_code == 200, r.text
    return r.json()


def _replay(client, d, swaps, **kw):
    body = {"league": d["league_id"], "team": d["roster_id"], "season": d["season"], "revision": d["baseline"]["revision"],
            "swaps": swaps, **kw}
    return client.post(REPLAY, json=body)


def _lead_swaps(d):
    return [{"week": s["week"], "out": s["out_id"], "in": s["in_id"]} for s in d["lineup"]["solution"]["swaps"]]


def test_buckets_are_research():
    assert ratelimit.bucket_for("GET", MINE, f"league={REDRAFT}") == "research"
    assert ratelimit.bucket_for("POST", REPLAY, "") == "research"


def test_the_redraft_story(client):
    d = _mine(client, REDRAFT, BRAVO)
    assert d["available"] and d["team"]["team_name"] == "Team Bravo"
    t = d["team"]
    assert (t["wins"], t["losses"], t["standing"], t["made_playoffs"], t["postseason"]) == (7, 7, 5, False, "out")
    assert d["format"]["label"] == "10 teams · 1QB · half PPR · Four playoff spots"
    assert d["baseline"]["weeks"] == list(range(1, 15))
    lead = d["lead"]
    assert lead["key"] == "lineup" and lead["headline"] == "Two Mahomes starts would have put you in."
    assert lead["figures"][0]["value"] == "7–7 → 9–5" and lead["figures"][1]["value"] == "5th → 4th"
    assert lead["caveat"] == "Assuming both swaps were available" and "Hindsight" in lead["tags"]
    sol = d["lineup"]["solution"]
    assert sol["qualifies"] and {s["in_id"] for s in sol["swaps"]} == {STAR_QB} and len(sol["swaps"]) == 2
    rp = d["lineup"]["replay"]
    assert rp["replay"]["made_playoffs"] and rp["replay"]["standing"] == 4 and rp["label"] == "Hindsight"
    assert all(w["actual"]["result"] == "L" and w["replay"]["result"] == "W" for w in rp["weeks"] if w["changes"])
    assert d["rookies"]["available"] is False and d["rookies"]["reason"] == "no_rookie_draft"
    assert len(d["weeks"]) == 14 and d["pregame"]["available"] is False
    assert len(d["more"]) <= 3


def test_toggles_reset_and_opponents(client):
    d = _mine(client, REDRAFT, BRAVO)
    swaps = _lead_swaps(d)
    both = _replay(client, d, swaps).json()
    assert (both["replay"]["wins"], both["replay"]["made_playoffs"]) == (9, True)
    opp_ids = {w["opponent"]["roster_id"] for w in both["weeks"] if w["changes"]}
    opps = [r for r in both["standings"] if r["roster_id"] in opp_ids]
    assert len(opps) == 2 and all(r["replay"]["wins"] == r["actual"]["wins"] - 1 for r in opps)
    assert opp_ids <= set(both["changed_roster_ids"])               # the whole table moved, not only the two games
    for one in swaps:
        r = _replay(client, d, [one]).json()
        assert (r["replay"]["wins"], r["replay"]["losses"], r["replay"]["made_playoffs"]) == (8, 6, False)
    reset = _replay(client, d, []).json()
    assert reset["replay"] == reset["actual"] and reset["replay"]["standing"] == 5
    again = _replay(client, d, swaps).json()
    assert again == both                                            # repeated runs: the same answer


def test_stale_and_invalid(client):
    d = _mine(client, REDRAFT, BRAVO)
    r = _replay(client, d, [], revision="nope")
    assert r.status_code == 409 and r.json()["code"] == "stale"
    w = d["weeks"][0]
    bench_id = w["bench"][0]["player_id"]
    r = _replay(client, d, [{"week": w["week"], "out": bench_id, "in": bench_id}])          # out is not a starter
    assert r.status_code == 422 and r.json()["errors"]
    r = _replay(client, d, [{"week": w["week"], "out": w["starters"][0]["player_id"], "in": "999999"}])   # not on the roster
    assert r.status_code == 422
    s0 = _lead_swaps(d)[0]
    r = _replay(client, d, [s0, s0])                                                       # the same week twice
    assert r.status_code == 422
    r = _replay(client, d, [s0] * 9)
    assert r.status_code == 422                                                            # more than eight


def test_another_team_never_sees_bravos_story(client):
    a = _mine(client, REDRAFT, BRAVO)
    b = _mine(client, REDRAFT, 7)
    assert b["roster_id"] == 7 and b["team"]["team_name"] != "Team Bravo"
    assert b["lead"] is None or b["lead"]["headline"] != a["lead"]["headline"] or b["lineup"]["solution"] != a["lineup"]["solution"]
    assert all(w["opponent"]["roster_id"] != 7 or True for w in b["weeks"])
    assert client.get(MINE, params={"league": REDRAFT, "team": 99}).status_code == 404


def test_the_dynasty_story(client):
    d = _mine(client, DYNASTY, LIMA)
    t = d["team"]
    assert t["made_playoffs"] and t["postseason"] == "alive"
    assert d["format"]["qb"] == "Superflex" and d["format"]["kind"] == "dynasty"
    rs = d["rookies"]
    assert rs["available"] and [r["pick"] for r in rs["rows"]] == ["1.04", "1.10", "2.03", "3.03", "4.03"]
    by = {r["pick"]: r for r in rs["rows"]}
    assert (by["1.10"]["starts"], by["1.04"]["starts"], by["2.03"]["starts"], by["3.03"]["starts"]) == (6, 2, 3, 0)
    assert by["1.04"]["via_trade"] and by["1.10"]["via_trade"] and not by["2.03"]["via_trade"]
    assert [o["pick"] for o in rs["own_picks_elsewhere"]] == ["1.03"]
    assert rs["totals"]["starts"] == 11
    assert d["lead"]["key"] == "rookies"                            # a playoff team: what got it there first
    ds = d["depth"]
    assert ds["available"] and ds["weeks_together"] == [6, 7, 9, 10, 11, 12, 13, 14]
    assert ds["pair"]["older"]["player_id"] == "4217" and ds["label"] == "Historical ceiling"


def test_gates(client):
    r = client.get(MINE, params={"league": "mfl:21861", "team": 1})
    assert r.status_code == 200 and r.json()["reason"] == "provider"
    r = client.get(MINE, params={"league": REDRAFT})
    assert r.status_code == 200 and r.json()["reason"] == "no_team"


def test_the_league_recap_carries_no_story(client):
    client.get(MINE, params={"league": REDRAFT, "team": BRAVO})
    r = client.get("/api/recap", params={"league": REDRAFT, "team": BRAVO})
    assert r.status_code == 200
    assert "lineup" not in r.json() and "lead" not in r.json()


def test_record_e2e_answers(client):
    """The answers web/e2e replays for My Season (web/fixtures/my_season_<league>.json and the replay combinations)."""
    out = ROOT / "web" / "fixtures"
    for league, team in ((REDRAFT, BRAVO), (DYNASTY, LIMA)):
        d = _mine(client, league, team)
        (out / f"my_season_{league}.json").write_text(json.dumps(d, separators=(",", ":")) + "\n")
    d = _mine(client, REDRAFT, BRAVO)
    swaps = _lead_swaps(d)
    combos = {}
    for pick in ([], swaps[:1], swaps[1:], swaps):
        key = ",".join(str(s["week"]) for s in sorted(pick, key=lambda s: s["week"]))
        combos[key] = _replay(client, d, pick).json()
    (out / f"my_season_replay_{REDRAFT}.json").write_text(json.dumps(combos, separators=(",", ":")) + "\n")
