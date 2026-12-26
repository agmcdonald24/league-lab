"""A league that is not there is a 404 in words; a platform that did not answer stays a 502; an unknown scoring key is a
404, not a 500. No database, no network: the reads of Sleeper are stood in for."""

from __future__ import annotations

import io
import urllib.error

import pytest
from fastapi.testclient import TestClient
from league_lab import anyleague as A
from league_lab import sleeper_client as SC

from league_lab_api import myweek
from league_lab_api.main import app

GONE = "999999999999999999"


def _sleeper(monkeypatch, code: int | None, body: bytes = b"null") -> SC.Sleeper:
    def urlopen(req, timeout=None):
        if code is None:
            raise TimeoutError("timed out")
        if code != 200:
            raise urllib.error.HTTPError(req.full_url, code, "x", {}, io.BytesIO(body))
        return io.BytesIO(body)
    monkeypatch.setattr(SC.urllib.request, "urlopen", urlopen)
    monkeypatch.delenv(SC.FIXTURES_ENV, raising=False)
    return SC.Sleeper(cache_path="/nonexistent")


@pytest.mark.parametrize(("code", "body"), [(404, b"null"), (200, b"null"), (200, b"")])
def test_a_league_or_user_sleeper_does_not_have_is_not_found(monkeypatch, code, body):
    sl = _sleeper(monkeypatch, code, body)
    with pytest.raises(SC.LeagueNotFound):
        sl.league(GONE)
    with pytest.raises(SC.LeagueNotFound):
        sl.user("nobody_here")


@pytest.mark.parametrize("code", [None, 429, 500, 503])
def test_an_outage_is_never_not_found(monkeypatch, code):
    sl = _sleeper(monkeypatch, code)
    with pytest.raises(SC.SleeperUnavailable):
        sl.league(GONE)


def test_a_404_on_a_leagues_rosters_is_a_failed_read(monkeypatch):
    sl = _sleeper(monkeypatch, 404)
    with pytest.raises(SC.SleeperUnavailable):
        sl.rosters(GONE)


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(myweek, "known_league", lambda _l: False)
    return TestClient(app, raise_server_exceptions=False)


@pytest.mark.parametrize(("code", "status", "word"), [(404, 404, "sleeper_league_unknown"), (503, 502, "provider_down")])
def test_the_routes_say_which(monkeypatch, client, code, status, word):
    sl = _sleeper(monkeypatch, code)
    monkeypatch.setattr(A, "sleeper", lambda: sl)
    for path in (f"/api/leagues?sleeper={GONE}", f"/api/leagues/{GONE}/rosters"):
        r = client.get(path)
        assert (r.status_code, r.json().get("code")) == (status, word), path
    assert ("did not answer" in r.json()["error"]) is (status == 502)


@pytest.mark.parametrize("path", ["/api/dynasty", "/api/rookies"])
def test_an_unknown_scoring_key_is_a_404_in_words(client, path):
    r = client.get(path, params={"league": "ref:nope"})
    assert r.status_code == 404 and r.json()["error"] == "Not a scoring we know."
