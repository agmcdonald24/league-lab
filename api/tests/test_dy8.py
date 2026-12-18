"""DY-8 (Iteration 39): the film library on the prospect board — ``film`` on each row of ``GET /api/prospects`` and
``GET /api/prospects/{class_year}/{athlete_id}/film`` (league_lab_api/prospects.py), through test_dy7's stand-in for
``db.query``: the pin leads, no repeated id, the coverage words, link-only film, the hidden prospect, a missing film
schema, and the recording the web's fixture e2e replays."""

from __future__ import annotations

import json

import psycopg
import pytest

from league_lab_api import db, ratelimit
from league_lab_api import prospects as PR
from league_lab_api.settings import ROOT

from .test_dy7 import FakeDB, _rows

GUTIERREZ = "/api/prospects/2027/5220473/film"


@pytest.fixture
def fake(monkeypatch):
    f = FakeDB()
    monkeypatch.setattr(db, "query", f.query)
    monkeypatch.setattr(db, "scalar", f.scalar)
    PR.clear()
    yield f
    PR.clear()


def _use(monkeypatch, f: FakeDB) -> FakeDB:
    monkeypatch.setattr(db, "query", f.query)
    monkeypatch.setattr(db, "scalar", f.scalar)
    PR.clear()
    return f


def test_the_board_says_who_has_film(client, fake):
    rows = client.get("/api/prospects").json()["rows"]
    top = rows[0]
    assert top["athlete_id"] == "5220473" and top["film"] == 3
    # DY-8b: the count is what the sheet lists — 5164332's pin is unchecked (no film.published_pin here): link-only, 1
    assert {r["athlete_id"]: r["film"] for r in rows if r["film"]} == {"5220473": 3, "5164332": 1}
    assert not any("video_id" in r or "title" in r for r in rows)          # the list carries a count, never the film


def test_the_pin_leads_then_the_approved_without_a_repeat(client, fake):
    r = client.get(GUTIERREZ)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["available"] is True and d["words"] is None
    ids = [x["video_id"] for x in d["items"]]
    assert ids == ["abcdefghijk", "gamefilm001", "linkonly001"]             # the pin, then featured, then newest
    pin = d["items"][0]
    assert pin["kind"] == "pin" and pin["section"] == "highlights"
    assert pin["title"] == "Jackson Gutierrez 2026 Highlights"             # the pin is approved too: its title is known
    assert d["highlights"] == 1 and d["game"] == 2


def test_coverage_is_the_uploaders_until_verified(client, fake):
    items = {x["video_id"]: x for x in client.get(GUTIERREZ).json()["items"]}
    g = items["gamefilm001"]
    assert g["coverage_words"] == "Every dropback, as the uploader describes it" and g["verified"] is False
    assert g["opponent"] == "Army" and g["season"] == 2026 and g["length"] == "1:02:07"
    assert g["markers"] == [
        {"start_s": 0, "label": "First drive", "at": "0:00", "game_id": None,
         "watch_url": "https://www.youtube.com/watch?v=gamefilm001"},
        {"start_s": 231, "label": "Rushing TD", "at": "3:51", "game_id": None,
         "watch_url": "https://www.youtube.com/watch?v=gamefilm001&t=231s"}]
    assert g["watch_url"] == "https://www.youtube.com/watch?v=gamefilm001" and g["embed"] is True
    assert g["channel_url"] == "https://www.youtube.com/channel/UC" + "a" * 22
    v = items["linkonly001"]
    assert v["coverage_words"] == "Every touch" and v["verified"] is True
    assert v["embed"] is False and v["channel_url"] is None                 # a link, never an iframe


def test_a_pin_without_approved_film_is_alone(client, monkeypatch):
    _use(monkeypatch, FakeDB(film=[]))
    d = client.get(GUTIERREZ).json()
    assert [x["video_id"] for x in d["items"]] == ["abcdefghijk"]
    p = d["items"][0]
    assert p["kind"] == "pin" and p["title"] is None
    # DY-8b: no film.published_pin yet → the pin is unchecked: link-only, never assumed embeddable
    assert p["embed"] is False and p["embed_url"] is None and p["checked"] is False and p["channel_url"] is None
    assert p["watch_url"] == "https://www.youtube.com/watch?v=abcdefghijk"
    PR.clear()


def test_no_film_says_so(client, fake):
    no_pin = next(r for r in _rows() if not r["hidden"] and not r.get("highlight_url"))
    d = client.get(f"/api/prospects/2027/{no_pin['athlete_id']}/film").json()
    assert d["available"] is True and d["items"] == [] and d["words"] == PR.NO_FILM_WORDS


def test_a_hidden_or_unknown_prospect_has_none(client, monkeypatch):
    rows = _rows()
    hidden = next(r for r in rows if r["hidden"])
    film = [{**FakeDB().film[1], "athlete_id": hidden["athlete_id"]}]
    _use(monkeypatch, FakeDB(film=film))
    d = client.get(f"/api/prospects/2027/{hidden['athlete_id']}/film").json()
    assert d["available"] is False and d["reason"] == "no_player" and d["items"] == []
    assert client.get("/api/prospects/2027/999999999/film").json()["reason"] == "no_player"
    assert client.get("/api/prospects/1999/5220473/film").json()["reason"] == "no_player"
    assert client.get("/api/prospects/2027/a.b/film").json()["reason"] == "no_player"
    PR.clear()


def test_no_film_schema_leaves_the_board_and_the_pin(client, monkeypatch):
    f = _use(monkeypatch, FakeDB(no_film=True))
    d = client.get("/api/prospects").json()
    assert d["available"] is True and d["total"] == 79
    # DY-8b: the unchecked pins still show (link-only) on the sheet, so they count; nothing else does
    assert {r["athlete_id"]: r["film"] for r in d["rows"] if r["film"]} == {"5220473": 1, "5164332": 1}
    assert d["rows"][0]["youtube_id"] == "abcdefghijk"
    e = client.get(GUTIERREZ).json()
    assert e["available"] is True and [x["video_id"] for x in e["items"]] == ["abcdefghijk"]
    assert PR.FILM_COUNT_SQL in f.calls
    PR.clear()


def test_no_database_says_so(client, monkeypatch):
    _use(monkeypatch, FakeDB(fail=psycopg.OperationalError("connection refused")))
    d = client.get(GUTIERREZ).json()
    assert d["available"] is False and d["reason"] == "no_table"
    PR.clear()


def test_one_read_then_the_memo(client, fake):
    client.get(GUTIERREZ)
    n = len(fake.calls)
    client.get(GUTIERREZ)
    assert len(fake.calls) == n


def test_the_bucket_is_a_read():
    assert ratelimit.bucket_for("GET", GUTIERREZ, "") == "read"


def test_record_e2e_answer(client, fake):
    """The answer web/e2e replays for the prospect sheet's film (web/fixtures/prospect_film.json)."""
    d = client.get(GUTIERREZ).json()
    f = ROOT / "web" / "fixtures" / "prospect_film.json"
    f.write_text(json.dumps(d, separators=(",", ":")) + "\n")
    assert d["items"]
