"""TR-1: the routes of In the Trenches on the warehouse's real weeks (docs/TRENCHES.md). The rules have their own tests in
tests/test_trenches.py."""

from __future__ import annotations

import pytest
from league_lab import clock
from league_lab import injury_feed as F
from league_lab import trenches as T

from league_lab_api import ratelimit
from league_lab_api import trenches as API
from league_lab_api.db import missing_relations, query

from .conftest import ANDREW, DYNASTY, SCRUBS, needs_db


@pytest.fixture(autouse=True)
def _fresh():
    if missing_relations(T.MARTS):
        pytest.skip("the trench marts are not built here")
    API.clear()
    yield
    API.clear()


pytestmark = needs_db


def _game(client, season, week, offense):
    s = client.get("/api/matchups/trenches", params={"season": season, "week": week}).json()
    r = next(x for x in s["rows"] if x["offense"] == offense)
    return s, r, client.get(f"/api/matchups/trenches/{r['game_id']}", params={"offense": offense}).json()


def test_the_slate_is_every_scheduled_game_both_ways(client):
    s = client.get("/api/matchups/trenches").json()
    assert s["status"] == "ready" and s["research_only"] and s["method"] == "tr1.0" and s["week"] == s["current_week"]
    n = query("select count(*) as n from analytics.dim_game where season = %s and week = %s and season_type = 'REG'", (s["season"], s["week"]))
    assert len(s["games"]) == int(n.iloc[0]["n"]) and len(s["rows"]) == 2 * len(s["games"])
    for r in s["rows"]:
        d = client.get(f"/api/matchups/trenches/{r['game_id']}", params={"offense": r["offense"]}).json()
        assert (d["snapshot_id"], d["defense"]) == (s["snapshot_id"], r["defense"])
        for g in d["front"]["groups"].values():
            if g["status"] == "ready":
                assert sum(g[b] for b in T.BUCKETS) == g["snaps"] > 0


def test_minnesota_2025_week_5(client):
    """The brief's example: three linemen the old measure flagged (combined shares 1.8703), each out on his own report."""
    old = query("""select distinct pn_ol_starters_out as n, pn_ol_snap_share_out as share from intermediate.int_player_week_personnel
                   where season = 2025 and week = 5 and team = 'MIN'""") if _pipeline() else None
    if old is not None:
        assert (int(old.iloc[0]["n"]), float(old.iloc[0]["share"])) == (3, 1.8703)
    _s, _r, d = _game(client, 2025, 5, "MIN")
    out = {a["slot"]: a for a in d["line"]["absent"]}
    assert set(out) == {"LG", "C", "RT"} and all(a["availability"]["code"] == "out" for a in out.values())
    assert [out[s]["is_new"] for s in ("LG", "C", "RT")] == [False, True, True]
    assert d["basis"] == "retrospective" and d["line"]["projected"][2]["change"] == "new"


def _pipeline() -> bool:
    """The intermediate schema is not the app role's to read everywhere."""
    try:
        return not query("select 1 as ok from intermediate.int_player_week_personnel limit 1").empty
    except Exception:  # noqa: BLE001
        return False


def test_a_bye_a_trade_a_late_scratch_and_a_midgame_injury(client):
    s, _r, d = _game(client, 2025, 7, "MIN")                                    # off in week 6
    assert [h["week"] for h in d["line"]["history"]] == [2, 3, 4, 5]
    assert "MIN" not in {r["offense"] for r in client.get("/api/matchups/trenches", params={"season": 2025, "week": 6}).json()["rows"]}
    _s, _r, d = _game(client, 2025, 10, "CLE")                                  # NYJ's tackle was traded before it
    q = next(x for x in d["front"]["rotation"] if x["player_name"] == "Quinnen Williams")
    assert q["availability"]["code"] == "left_team" and q["is_new"] and q["snaps"] > 100
    _s, _r, d = _game(client, 2025, 14, "TB")                                   # questionable, then on the inactive list
    lt = next(a for a in d["line"]["absent"] if a["slot"] == "LT")
    assert lt["availability"]["code"] == "inactive" and lt["is_new"]
    _s, _r, d = _game(client, 2025, 5, "MIN")                                   # week 4: a center left hurt after 42 of 76 snaps
    wk4 = d["line"]["history"][-1]
    assert min(p["offense_snaps"] for p in wk4["players"]) < 0.6 * wk4["team_snaps"] and not wk4["has_slots"]


def test_unknown_games_teams_weeks_and_seasons(client):
    _s, r, _d = _game(client, 2025, 5, "MIN")
    assert client.get("/api/matchups/trenches/2025_05_XX_YY", params={"offense": "MIN"}).status_code == 404
    assert client.get(f"/api/matchups/trenches/{r['game_id']}", params={"offense": "DEN"}).status_code == 400
    assert client.get("/api/matchups/trenches", params={"season": 2025, "week": 30}).json()["status"] == "empty"
    assert client.get("/api/matchups/trenches", params={"season": 2019}).json()["status"] == "empty"


def test_the_roster_overlay_is_apart_and_by_id(client):
    seen = {}
    for lid in (DYNASTY, SCRUBS):
        r = client.get("/api/matchups/trenches/mine", params={"league": lid, "team": ANDREW[lid]}).json()
        assert r["players"] and all(set(p) == {"gsis_id", "slot"} and p["slot"] in ("starter", "bench", "ir", "taxi") for p in r["players"])
        assert any(p["slot"] == "bench" for p in r["players"])
        seen[lid] = {p["gsis_id"] for p in r["players"]}
    assert seen[DYNASTY] != seen[SCRUBS]
    slate = client.get("/api/matchups/trenches").text
    assert "rostered" not in slate and "roster_id" not in slate
    assert client.get("/api/matchups/trenches/mine", params={"league": "ref-ppr"}).json()["players"] == []


def test_espn_moves_the_answer_before_kickoff_only(client, monkeypatch):
    """A lineman ruled out on game day: the projected five and the change follow within the feed's interval."""
    first = query("""select season, week, min(kickoff_at) as k from analytics.mart_trench_game where season = 2026 and week = 4
                     group by 1, 2""").iloc[0]
    now = first["k"].to_pydatetime() - __import__("datetime").timedelta(hours=2)
    with clock.pinned(now):
        _s, _r, d = _game(client, 2026, 4, client.get("/api/matchups/trenches", params={"season": 2026, "week": 4}).json()["rows"][0]["offense"])
        p = next(x for x in d["line"]["projected"] if x["availability"]["tone"] == "ok")
        espn = query("select espn_id from analytics.mart_trench_player_week where season = 2026 and week = 4 and gsis_id = %s", (p["gsis_id"],))
        feed = {"fetched_at": now.timestamp(), "entries": [{"espn_id": espn.iloc[0]["espn_id"], "status": "Out", "team": d["offense"],
                                                             "date": now.isoformat(), "injury": "Ankle"}]}
        monkeypatch.setattr(API.AV, "enabled", lambda: True)
        monkeypatch.setattr(F, "feed", lambda: type("Feed", (), {"snapshot": lambda self: feed})())
        API.clear()
        _s, _r, e = _game(client, 2026, 4, d["offense"])
    assert p["gsis_id"] not in {x["gsis_id"] for x in e["line"]["projected"]} and e["snapshot_id"] != d["snapshot_id"]
    a = next(x for x in e["line"]["absent"] if x["gsis_id"] == p["gsis_id"])
    assert a["availability"]["source"] == "ESPN injury feed"


def test_the_routes_are_research_traffic():
    for path in ("/api/matchups/trenches", "/api/matchups/trenches/mine", "/api/matchups/trenches/2026_16_ARI_NO"):
        assert ratelimit.bucket_for("GET", path) == "research"
