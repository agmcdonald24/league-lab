"""operators.py: who reads the server's own numbers. Everyone gets what the screens and the after-publish check read;
an operator (the token's header, or a signed-in editor) gets the rest; nothing configured = nobody. No database."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from league_lab_api import accounts, availability, blog_store, main, operators

TOKEN = "an-operator-token-of-some-length"
ROOT = Path(__file__).resolve().parents[2]
PUBLIC = {"freshness", "warning", "updated_at", "availability", "nightly", "warm"}
OPERATIONS = {"news", "events", "sleeper", "board_source", "board_source_in_use", "pool", "slots", "memory",
              "odds_grades", "ratelimit", "gate"}
ALONE = ("/api/usage/summary", "/api/events?league=1389709692405551104&team=2")


@pytest.fixture
def api(monkeypatch):
    for k in ("LEAGUE_LAB_APP_PASSWORD", "LEAGUE_LAB_OPERATOR_TOKEN", "LEAGUE_LAB_EDITORS"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(main.myweek, "status", lambda: {"freshness": "loaded", "warning": None, "updated_at": None})
    def nowhere(*_a, **_k):
        raise main.DataNotReady("no database")
    monkeypatch.setattr(main.ui, "current_season", nowhere)                  # each would wait for a connection
    monkeypatch.setattr(main, "query", nowhere)
    monkeypatch.setattr(main, "_status_nightly", lambda: None)
    monkeypatch.setattr(main.A, "load_board", lambda *_a, **_k: (_ for _ in ()).throw(RuntimeError("no database")))
    with TestClient(main.app) as c:
        yield c


def test_everyone_gets_the_readers_part(api, monkeypatch):
    monkeypatch.setattr(availability, "info", lambda: {"enabled": True, "checked_at": None, "source_ages": {}, "n_out": 3,
                                                       "n_questionable": 1, "espn": {"calls": 9}, "unmapped_espn": 4})
    r = api.get("/api/status")
    body = r.json()
    assert r.status_code == 200 and set(body) == PUBLIC
    assert set(body["availability"]) == {"enabled", "checked_at", "source_ages", "n_out", "n_questionable"}


def test_what_the_tools_read_is_in_the_readers_part():
    """web/src's Status, and the block scripts/post_deploy_check.py waits on without a token."""
    ts = (ROOT / "web/src/lib/api.ts").read_text()
    fields = {f for block in re.findall(r"export interface Status \{(.*?)\n\}", ts, re.S)
              for f in re.findall(r"^  (\w+)\??:", block, re.M)}
    assert fields and fields <= PUBLIC
    assert 'st.get("warm")' in (ROOT / "scripts/post_deploy_check.py").read_text() and "warm" in PUBLIC


@pytest.mark.parametrize("path", ALONE)
def test_closed_when_nothing_is_configured(api, path):
    for h in ({}, {operators.HEADER: ""}, {operators.HEADER: TOKEN}):
        r = api.get(path, headers=h)
        assert r.status_code == 403 and r.json()["code"] == "operator_only"
        assert set(api.get("/api/status", headers=h).json()) == PUBLIC


def test_the_token_opens_it_and_a_wrong_or_short_one_does_not(api, monkeypatch):
    monkeypatch.setenv("LEAGUE_LAB_OPERATOR_TOKEN", TOKEN)
    monkeypatch.setattr(main.usage_mod, "summary", lambda days: {"days": days})
    assert api.get("/api/usage/summary", headers={operators.HEADER: TOKEN}).json() == {"days": 7}
    r = api.get("/api/status", headers={operators.HEADER: TOKEN})
    assert set(r.json()) == PUBLIC | OPERATIONS and r.headers["cache-control"] == "no-store"
    for bad in (TOKEN[:-1], TOKEN + "x", "é"):
        assert not operators.token_ok(bad)
        assert api.get(ALONE[0], headers={operators.HEADER: bad.encode("utf-8")}).status_code == 403
    assert api.get(ALONE[0], headers={"Authorization": f"Bearer {TOKEN}"}).status_code == 403       # its own header only
    monkeypatch.setenv("LEAGUE_LAB_OPERATOR_TOKEN", "short")
    assert not operators.token_ok("short")


def test_a_signed_in_editor_is_an_operator_and_nobody_else(api, monkeypatch):
    me = "11111111-2222-3333-4444-555555555555"
    monkeypatch.setattr(main.usage_mod, "summary", lambda days: {"days": days})
    monkeypatch.setattr(accounts, "state", lambda: (True, None))
    monkeypatch.setattr(accounts, "current_user", lambda _r: (me, None, "s"))
    api.cookies.set(accounts.COOKIE, "x")
    assert api.get(ALONE[0]).status_code == 403                                        # no editors listed
    monkeypatch.setenv(blog_store.EDITORS_ENV, "99999999-2222-3333-4444-555555555555")
    assert api.get(ALONE[0]).status_code == 403                                        # signed in, not an editor
    monkeypatch.setenv(blog_store.EDITORS_ENV, me.upper())
    assert api.get(ALONE[0]).status_code == 200
    monkeypatch.setattr(accounts, "current_user", lambda _r: None)
    assert api.get(ALONE[0]).status_code == 403                                        # signed out
    monkeypatch.setattr(accounts, "current_user", lambda _r: (_ for _ in ()).throw(RuntimeError("down")))
    assert api.get(ALONE[0]).status_code == 403                                        # unreadable: closed


def test_an_operators_answer_has_counts_and_class_names_only(api, monkeypatch):
    monkeypatch.setenv("LEAGUE_LAB_OPERATOR_TOKEN", TOKEN)
    sl = main.A.sleeper()
    monkeypatch.setitem(sl.mfl.client.hosts, "99999", "https://www49.myfantasyleague.com")
    monkeypatch.setattr(main.news, "enabled", lambda: True)
    monkeypatch.setattr(main.news.PW, "enabled", lambda: True)
    monkeypatch.setattr(main.news.PW, "fixtures_path", lambda: None)
    monkeypatch.setattr(main.news.PW, "query", lambda *_a, **_k: (_ for _ in ()).throw(
        main.DataNotReady('relation "some.table" does not exist')))
    body = api.get("/api/status", headers={operators.HEADER: TOKEN}).json()
    assert isinstance(body["sleeper"]["mfl"]["hosts"], int) and body["sleeper"]["mfl"]["hosts"] >= 1
    assert body["news"]["playerwire"] == {"enabled": True, "available": False, "error": "DataNotReady"}
    text = json.dumps(body)
    assert "99999" not in text and "myfantasyleague.com" not in text and "some.table" not in text


def test_a_missing_table_is_not_named_in_a_503(api, monkeypatch):
    def away(*_a, **_k):
        raise main.DataNotReady('relation "some.table" does not exist')
    monkeypatch.setattr(main.ondemand, "record", away)
    r = api.get("/api/record?league=1")
    assert r.status_code == 503 and "some.table" not in r.text
