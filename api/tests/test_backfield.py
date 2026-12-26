"""GET /api/player/{gsis}/backfield (bs1.0): the route's answers, errors and bucket on Denver's recorded frames, and —
with a database — its SQL on the published marts, reconciled with the Stats table's sums for the same weeks."""

from __future__ import annotations

import json
import re

import pandas as pd
import pytest
from league_lab import backfield as BF

from league_lab_api import backfield as B
from league_lab_api import ratelimit, ratings
from league_lab_api.settings import ROOT

from .conftest import needs_db

COLEMAN, HARVEY = "00-0041496", "00-0040730"
FRAMES = json.loads((ROOT / "tests" / "fixtures" / "backfield_den_2026.json").read_text())


@pytest.fixture
def recorded(monkeypatch):
    """The four reads answered from the recorded frames; the season is 2026."""
    seen: list[str] = []
    who = {COLEMAN: ("Jonah Coleman", "RB"), HARVEY: ("RJ Harvey", "RB"), "00-0039732": ("Bo Nix", "QB"),
           "00-0000001": ("No Team", "RB")}

    def query(sql, params=(), **_):
        seen.append(sql)
        if sql == ratings.PLAYER_SQL:
            hit = who.get(params[0])
            return pd.DataFrame([{"gsis_id": params[0], "player_name": hit[0], "position": hit[1]}] if hit else [])
        if sql == BF.TEAM_SQL:
            return pd.DataFrame([{"team": "DEN"}] if params[0] in (COLEMAN, HARVEY) else [])
        name = {BF.GAMES_SQL: "games", BF.ROWS_SQL: "rows", BF.SUMS_SQL: "sums", BF.ROSTER_SQL: "roster"}[sql]
        assert sql.count("%s") == len(params)
        return pd.DataFrame(FRAMES[name])

    monkeypatch.setattr(B, "query", query)
    monkeypatch.setattr(ratings.refleague, "_season", lambda: 2026)
    return seen


def test_the_default_answer(client, recorded):
    r = client.get(f"/api/player/{COLEMAN}/backfield")
    d = r.json()
    assert r.status_code == 200 and d["available"] and (d["team"], d["season"], d["mode"]) == ("DEN", 2026, "team_weeks")
    assert (d["sides"]["before"]["weeks"], d["sides"]["after"]["weeks"]) == ([9, 11, 12], [13, 14, 15])
    m = d["metrics"][0]
    assert [(m[s]["num"], m[s]["den"]) for s in ("before", "after")] == [(56, 87), (42, 82)]
    assert r.headers["cache-control"] == "private, max-age=120"
    assert not re.search(r"league|roster_id|owner|NaN", r.text)            # NFL-wide, and unknown is null


def test_a_return_and_a_split_week_can_be_picked(client, recorded):
    d = client.get(f"/api/player/{COLEMAN}/backfield?mode=return&back={HARVEY}&week=13").json()
    assert d["choice"] == {"week": 13, "back": HARVEY} and d["sides"]["before"]["weeks"] == [8, 9, 11, 12]
    assert {b["player_name"] for b in d["backs"]} >= {"Jonah Coleman", "RJ Harvey", "Tyler Badie"}
    d = client.get(f"/api/player/{COLEMAN}/backfield?mode=split&week=8").json()
    assert d["sides"]["after"]["weeks"][0] == 8


@pytest.mark.parametrize(("path", "status"), [
    ("not-an-id/backfield", 400), ("00-9999999/backfield", 404), (f"{COLEMAN}/backfield?mode=trend", 400),
    (f"{COLEMAN}/backfield?mode=split&week=1", 400), (f"{COLEMAN}/backfield?mode=split&week=40", 400),
    (f"{COLEMAN}/backfield?mode=return&week=9", 400), (f"{COLEMAN}/backfield?mode=return&back=x", 400),
    (f"{COLEMAN}/backfield?season=1999", 400), (f"{COLEMAN}/backfield?week=x", 422)])
def test_what_is_refused(client, recorded, path, status):
    r = client.get(f"/api/player/{path}")
    assert r.status_code == status
    if status != 422:
        assert r.json()["error"] and r.headers["cache-control"] == "no-store"


def test_not_a_back_and_no_team_are_answers_not_errors(client, recorded):
    d = client.get("/api/player/00-0039732/backfield").json()
    assert d["available"] is False and d["why"] == B.NOT_A_BACK
    d = client.get("/api/player/00-0000001/backfield").json()
    assert d["available"] is False and "2026" in d["why"]


def test_it_spends_the_read_bucket():
    assert ratelimit.bucket_for("GET", f"/api/player/{COLEMAN}/backfield", "") == "read"


@needs_db
def test_the_sql_on_the_database_agrees_with_the_marts(client):
    """The busiest back of the newest season: his counts and denominators over the default ranges are the mart's own."""
    from league_lab_api.db import query
    top = query("""select gsis_id, season from analytics.fct_player_game where position = 'RB' and season_type = 'REG'
                     and season = (select max(season) from analytics.fct_player_game)
                   group by 1, 2 order by sum(carries) desc limit 1""").iloc[0]
    d = client.get(f"/api/player/{top['gsis_id']}/backfield?season={int(top['season'])}").json()
    assert d["available"] and d["backs"] and any(b["is_him"] for b in d["backs"])
    by = {m["key"]: m for m in d["metrics"]}
    for side in ("before", "after"):
        ws = d["sides"][side]["weeks_played"]
        want = query("""select sum(p.carries) as c, sum(t.carries) as tc, sum(p.targets) as g, sum(t.targets) as tg
                        from analytics.fct_player_game p join analytics.fct_team_game t using (game_id, team)
                        where p.gsis_id = %s and p.season = %s and p.season_type = 'REG' and p.week = any(%s) and p.team = %s""",
                     (top["gsis_id"], int(top["season"]), ws, d["team"])).iloc[0]
        if ws:
            assert (by["rush_share"][side]["num"], by["rush_share"][side]["den"]) == (want["c"], want["tc"])
            assert (by["target_share"][side]["num"], by["target_share"][side]["den"]) == (want["g"], want["tg"])
        assert by["rb_rush_share"][side]["den"] is None or by["rb_rush_share"][side]["den"] <= by["rush_share"][side]["den"]
