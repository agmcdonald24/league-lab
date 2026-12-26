"""DY-8 (Iteration 39): the film library — the pure rules (``league_lab.film``) and the scan (scripts/film_scan.py)
against a stand-in for YouTube. No network, no key.

The last test runs the scan against a real Postgres when ``LEAGUE_LAB_FILM_TEST_DSN`` names one the test may fill
(an empty scratch database: it applies scripts/hosted_prospects.sql and scripts/hosted_film.sql and writes rows): two
scans propose once, an approval through film.inbox publishes, the app role reads the published view and nothing else,
a hidden prospect's film disappears, the board's hand columns and timestamp never move."""

from __future__ import annotations

import functools
import importlib.util
import os
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from league_lab import film as F

ROOT = Path(__file__).resolve().parents[1]


@functools.cache
def _scan():
    spec = importlib.util.spec_from_file_location("film_scan", ROOT / "scripts" / "film_scan.py")
    m = importlib.util.module_from_spec(spec)
    sys.modules["film_scan"] = m          # dataclasses look their module up by name
    spec.loader.exec_module(m)
    return m


# ------------------------------------------------------------------------------------------------ the pure rules

def test_durations():
    assert F.duration_seconds("PT3M51S") == 231
    assert F.duration_seconds("PT1H2M7S") == 3727
    assert F.duration_seconds("PT50M27S") == 3027
    assert F.duration_seconds("P1DT1S") == 86401
    assert F.duration_seconds("P0D") == 0
    assert F.duration_seconds("") is None and F.duration_seconds("3:51") is None and F.duration_seconds("P") is None


def test_source_refs():
    assert F.source_kind("@DFCutups") == "handle"
    assert F.source_kind("UC" + "x" * 22) == "channel"
    assert F.source_kind("PLabcdefghij12345") == "playlist"
    for bad in ("DFCutups", "https://www.youtube.com/@DFCutups", "UCshort", "@a"):
        with pytest.raises(ValueError):
            F.source_kind(bad)


SMITH = F.Target(2027, "5079720", "Jeremiah Smith", (), "WR", "Ohio State")
SMITH_OTHER = F.Target(2027, "9999999", "Jeremiah Smith", (), "RB", "Somewhere State")
MENDOZA = F.Target(2026, "4837248", "Fernando Mendoza", ("Nando Mendoza",), "QB", "Indiana")
CHASE = F.Target(2027, "1111111", "Ja'Marr Chase", (), "WR", "LSU")


def _v(title: str, description: str = "", **kw) -> F.Video:
    return F.Video(video_id=kw.pop("video_id", "_PMMwjYph0I"), title=title, description=description, **kw)


def test_a_title_proposes_never_links():
    p = F.match(_v("Jeremiah Smith vs Texas 2026 | Every Target"), [SMITH, MENDOZA])
    assert len(p) == 1 and p[0].athlete_id == "5079720" and p[0].matched_on == "title: jeremiah smith"
    assert (p[0].hint_season, p[0].hint_scope, p[0].hint_coverage) == (2026, "game", "every_target")


def test_the_description_sharpens_coverage_not_identity():
    p = F.match(_v("Jeremiah Smith vs Texas", "Every target from the game. Also featuring Fernando Mendoza."), [SMITH, MENDOZA])
    assert [x.athlete_id for x in p] == ["5079720"]                       # the description names nobody into a proposal
    assert p[0].hint_coverage == "every_target" and p[0].hint_season is None   # no year in the title: no season hint


def test_same_name_both_proposed_and_said():
    p = F.match(_v("Jeremiah Smith Highlights"), [SMITH, SMITH_OTHER])
    assert {x.athlete_id for x in p} == {"5079720", "9999999"}
    assert all("same name as another target" in x.matched_on for x in p)


def test_suffix_apostrophe_accent_and_alias():
    assert F.match(_v("Jeremiah Smith Jr. 2026 Highlights"), [SMITH])
    assert F.match(_v("JA'MARR CHASE every target"), [CHASE])
    assert F.match(_v("Ja’Marr Chase every target"), [CHASE])
    assert F.match(_v("Nando Mendoza dropbacks"), [MENDOZA])
    assert not F.match(_v("Smith highlights"), [SMITH])                    # a surname alone is not a name
    assert not F.match(_v("Jeremiah Smithson highlights"), [SMITH])        # a word, not a prefix


def test_not_film_is_skipped():
    for t in ("Jeremiah Smith REACTION", "Jeremiah Smith in College Football 26", "Madden 27 Jeremiah Smith",
              "Ohio State vs Texas preview: Jeremiah Smith", "Jeremiah Smith podcast", "Top 10 plays: Jeremiah Smith"):
        assert F.skip_reason(t), t
        assert F.match(_v(t), [SMITH]) == [], t
    assert not F.match(F.Video(video_id="x" * 11, title="Jeremiah Smith highlights", available=False), [SMITH])


def test_talk_and_statistics_lists_are_not_film():
    """Real titles (2026) that were published as a player's game film."""
    for t in ("Jordan Love on Green Bay's Week 16 Loss vs. Bears | I Thought We Could Have Played A Lot Better",
              "Jordan Love on Green Bay's Week 6 Win vs. Cowboys | I Want To Make Every Throw",       # the quote claims nothing
              "Jordan Love, Week 9 Win | We Trust The Game Plan", "Jordan Love press conference",
              "Packers vs Dolphins Recap: Jordan Love Runs Wild! Green Bay Ground Game Rolls 28-7",
              "Week 10 Passing Yard Leaders: Another week at No. 1 for Jordan Love",
              "NFL's MOST DROPPED PASSES Through Week 12! Jordan Love Leads with 25 Drops",
              "Most Passes Dropped by Target in 2026! (Jordan Love #1 With 33 Drops)",
              "NFL 2026 QB Rankings: Jordan Love Leads the League in Total Offensive Yards!"):
        assert F.skip_reason(t), t
    for t in ("Jordan Love: Every Dropback of 2026 Week 15 | Full Film Compilation", "Jordan Love's best plays from Week 9 win vs. Patriots",
              "Jordan Love's best plays from 3-TD, 262-yard game vs. Dolphins | Week 15", "Jordan Love 3 TDs in Week 9 win",
              "Jordan Love Week 9 Win vs. Patriots Highlights", "53-Yard Dime by Jordan Love, No Cap! | Panthers vs Packers Week 8",
              "Jeremiah Smith 2025 season recap", "The most targets in the NFL | Ja'Marr Chase every target"):
        assert F.skip_reason(t) is None, t


def test_a_milestone_or_an_impossible_year_is_not_a_season():
    up = datetime(2026, 9, 26, tzinfo=UTC)
    c = F.classify("Antwan Raymond | 2000 Career Rushing YDs | Rutgers Football", None, up)
    assert (c.season, c.season_from) == (2026, "upload")
    assert F.hints("Antwan Raymond | 2000 Career Rushing YDs | Rutgers Football")[0] is None
    assert F.classify("Jeremiah Smith 2006 throwback highlights", None, up).season == 2026      # not one of his years
    assert F.classify("Jeremiah Smith 2024 highlights", None, up).season == 2024
    assert F.hints("Derrick Henry 2020 rushing highlights")[0] == 2020


def test_hints_are_words_not_facts():
    assert F.hints("Fernando Mendoza 2025 Regular Season | Every Dropback and Rush") == (2025, None, "dropbacks_and_runs")
    assert F.hints("Fernando Mendoza 2025 | Every Dropback") == (2025, None, "every_dropback")
    assert F.hints("James Cook Week 12 2026 Every Touch") == (2026, "game", "every_touch")
    assert F.hints("Ja'Marr Chase vs Steelers 2025 Week 7 | Every Target + Highlights") == (2025, "game", "every_target")
    assert F.hints("Jeremiah Smith full season highlights") == (None, "season", "highlights")
    assert F.hints("Best of 2025 and 2026") == (None, "multi_game", None)  # two years: no season hint
    assert F.hints("something") == (None, None, None)


def test_video_from_the_api():
    item = {"id": "_PMMwjYph0I",
            "snippet": {"publishedAt": "2027-01-03T15:00:00Z", "channelId": "UC" + "c" * 22, "title": "T",
                        "description": "D" * 6000, "channelTitle": "DF Cutups", "tags": ["a"]},
            "status": {"privacyStatus": "public", "uploadStatus": "processed", "embeddable": False},
            "contentDetails": {"duration": "PT12M5S", "regionRestriction": {"blocked": ["DE"]}}}
    v = F.video_from_api(item)
    assert v.available and v.embeddable is False and v.duration_s == 725 and v.region_blocked == ["DE"]
    assert len(v.description) == 5000 and v.published_at == datetime(2027, 1, 3, 15, tzinfo=UTC)
    item["status"]["privacyStatus"] = "private"
    assert not F.video_from_api(item).available
    item["status"] = {"privacyStatus": "unlisted", "uploadStatus": "uploaded"}
    assert not F.video_from_api(item).available                            # still processing


# ------------------------------------------------------------------------------------------------ the scan

UPLOADS = "UU" + "c" * 22
NOW = datetime.now(UTC)


def _item(vid: str, title: str, days_ago: float, **status) -> dict:
    return {"id": vid,
            "snippet": {"publishedAt": (NOW - timedelta(days=days_ago)).isoformat().replace("+00:00", "Z"),
                        "channelId": "UC" + "c" * 22, "title": title, "description": "", "channelTitle": "DF Cutups"},
            "status": {"privacyStatus": "public", "uploadStatus": "processed", "embeddable": True, **status},
            "contentDetails": {"duration": "PT10M"}}


class FakeYouTube:
    """channels → the uploads playlist; playlistItems → pages of two; videos → the catalogue (a missing id is gone)."""

    def __init__(self, catalogue: list[dict], fail_on: str | None = None):
        self.catalogue = {c["id"]: c for c in catalogue}
        self.order = [c["id"] for c in catalogue]
        self.fail_on = fail_on
        self.calls: list[tuple[str, dict]] = []

    def __call__(self, resource: str, params: dict) -> dict:
        self.calls.append((resource, params))
        assert "key" not in params                                         # the transport adds the key, never the caller
        if resource == self.fail_on:
            raise _scan().ApiError(f"{resource}: HTTP 403 quotaExceeded")
        if resource == "channels":
            return {"items": [{"id": "UC" + "c" * 22, "contentDetails": {"relatedPlaylists": {"uploads": UPLOADS}}}]}
        if resource == "playlistItems":
            start = int(params.get("pageToken") or 0)
            ids = self.order[start:start + 2]
            out = {"items": [{"contentDetails": {"videoId": v, "videoPublishedAt": self.catalogue[v]["snippet"]["publishedAt"]}}
                             for v in ids]}
            if start + 2 < len(self.order):
                out["nextPageToken"] = str(start + 2)
            return out
        if resource == "videos":
            ids = params["id"].split(",")
            assert len(ids) <= 50
            return {"items": [self.catalogue[v] for v in ids if v in self.catalogue]}
        raise AssertionError(resource)


CATALOGUE = [
    _item("_PMMwjYph0I", "Jeremiah Smith vs Texas 2026 | Every Target", 1),
    _item("reaction001", "Jeremiah Smith REACTION", 2),
    _item("someoneelse", "Arch Manning vs Georgia 2026", 3),
    _item("oldupload01", "Jeremiah Smith 2025 Highlights", 40),
]


def test_a_dry_run_reads_and_proposes_without_a_database():
    S = _scan()
    yt = S.YouTube("unused", http=FakeYouTube(CATALOGUE))
    lines: list[str] = []
    st = S.run(None, yt, pages=1, backfill_since=None, dry_run=True,
               sources=[S.Source(None, "@DFCutups", None, None, None, None)], targets=[SMITH], log=lines.append)
    assert st["sources_ok"] == 1 and st["uploads"] == 2 and st["proposed"] == 1     # the first pass: one page
    assert any("_PMMwjYph0I" in x and "5079720" in x for x in lines)
    assert yt.units == 3                                                     # channels, one page, one videos batch


def test_the_window_and_a_failed_page():
    S = _scan()
    yt = S.YouTube("unused", http=FakeYouTube(CATALOGUE))
    rd = S.read_window(yt, UPLOADS, NOW - timedelta(days=10), pages=5)
    assert rd.covered and rd.ids == ["_PMMwjYph0I", "reaction001", "someoneelse", "oldupload01"]
    rd = S.read_window(yt, UPLOADS, NOW - timedelta(days=100), pages=1)
    assert not rd.covered and rd.next_token == "2"                          # not read to its start: nothing advances
    bad = S.YouTube("unused", http=FakeYouTube(CATALOGUE, fail_on="playlistItems"))
    lines: list[str] = []
    st = S.run(None, bad, pages=1, backfill_since=None, dry_run=True,
               sources=[S.Source(None, "@DFCutups", None, None, None, None)], targets=[SMITH], log=lines.append)
    assert st["sources_failed"] == 1 and st["proposed"] == 0
    assert any("quotaExceeded" in x and "does not move" in x for x in lines)


def test_the_budget_stops_the_run():
    S = _scan()
    yt = S.YouTube("unused", http=FakeYouTube(CATALOGUE), max_units=1)
    with pytest.raises(S.ApiError, match="budget"):
        yt.page(UPLOADS)
        yt.page(UPLOADS)


def test_no_key_skips_quietly(monkeypatch, capsys):
    S = _scan()
    monkeypatch.delenv(S.KEY_ENV, raising=False)
    assert S.main([]) == 0
    assert "the scan is skipped" in capsys.readouterr().out


def test_an_error_never_carries_the_key(monkeypatch):
    S = _scan()
    import httpx

    class R:
        status_code = 400

        def json(self):
            return {"error": {"errors": [{"reason": "keyInvalid"}], "message": "key=SECRET123 is bad"}}

    monkeypatch.setattr(httpx, "get", lambda *a, **k: R())
    with pytest.raises(S.ApiError) as e:
        S.YouTube("SECRET123").get("videos", {"id": "x"})
    assert "SECRET123" not in str(e.value) and "keyInvalid" in str(e.value)

    def boom(*a, **k):
        raise httpx.ConnectError("failed for https://www.googleapis.com/youtube/v3/videos?key=SECRET123")

    monkeypatch.setattr(httpx, "get", boom)
    with pytest.raises(S.ApiError) as e:
        S.YouTube("SECRET123").get("videos", {"id": "x"})
    assert "SECRET123" not in str(e.value) and e.value.__cause__ is None


# ------------------------------------------------------------------------------------------------ against Postgres

DSN = os.environ.get("LEAGUE_LAB_FILM_TEST_DSN")


@pytest.mark.skipif(not DSN, reason="LEAGUE_LAB_FILM_TEST_DSN names no scratch database")
def test_against_postgres():
    import psycopg

    S = _scan()
    with psycopg.connect(DSN, autocommit=True) as c:
        c.execute("do $$ begin if not exists (select 1 from pg_roles where rolname = 'league_lab_app') then "
                  "create role league_lab_app; end if; end $$")
        c.execute("drop schema if exists film cascade; drop schema if exists prospects cascade")
        c.execute((ROOT / "scripts" / "hosted_prospects.sql").read_text())
        c.execute((ROOT / "scripts" / "hosted_film.sql").read_text())
        c.execute((ROOT / "scripts" / "hosted_film.sql").read_text())       # idempotent
        for aid, name, pos, rank, hidden in (("5079720", "Jeremiah Smith", "WR", None, False),
                                             ("9999999", "Jeremiah Smith", "RB", None, False),
                                             ("1234567", "Arch Manning", "QB", 1, False)):
            c.execute("insert into prospects.board (class_year, athlete_id, first_name, last_name, name, position, school, "
                      "year, year_word, eligible, season, seed_rank, seed_pos_rank, our_rank, hidden, highlight_url) "
                      "values (2027, %s, 'x', 'y', %s, %s, 'S', 3, 'JR', 'yes', 2026, 1, 1, %s, %s, %s)",
                      (aid, name, pos, rank, hidden, "https://youtu.be/deadpin0001" if aid == "1234567" else None))
        c.execute("update prospects.board set updated_at = '2026-12-01', updated_by = 'andrew'")
        c.execute("insert into film.target (class_year, athlete_id) values (2027, '5079720'), (2027, '9999999')")
        c.execute("insert into film.source (ref, label) values ('@DFCutups', 'DF Cutups')")
        before = c.execute("select athlete_id, updated_at, our_rank, highlight_url from prospects.board order by 1").fetchall()

    fake = FakeYouTube(CATALOGUE)
    for _ in range(2):                                                       # a second scan proposes nothing new
        with psycopg.connect(DSN) as conn:
            S.run(conn, S.YouTube("unused", http=fake), pages=3, backfill_since=None, dry_run=False, log=lambda *_: None)

    with psycopg.connect(DSN, autocommit=True) as c:
        q = lambda s, *p: c.execute(s, p).fetchall()  # noqa: E731
        # Smith's cutup for both Smiths (same name, both said), Manning (top 50 of our_rank) for his game, the
        # old Smith highlights too; the reaction never
        props = q("select video_id, athlete_id, matched_on from film.review order by 1, 2")
        assert [(v, a) for v, a, _ in props] == [("_PMMwjYph0I", "5079720"), ("_PMMwjYph0I", "9999999"),
                                                 ("oldupload01", "5079720"), ("oldupload01", "9999999"),
                                                 ("someoneelse", "1234567")]
        assert "same name" in props[0][2]
        assert q("select last_success_at is not null, channel_id is not null, playlist_id from film.source") == [(True, True, UPLOADS)]
        assert q("select count(*) from film.video_cache")[0][0] == 5             # the four uploads and the pin (gone)
        # the board was never touched
        assert q("select athlete_id, updated_at, our_rank, highlight_url from prospects.board order by 1") == before
        # the pin is checked privately: deadpin0001 is not in the catalogue
        assert q("select athlete_id, video_id, words from film.broken_pins") == [("1234567", "deadpin0001", "not found or private")]
        # approve through the inbox with the hints; reject the other Smith; nothing published yet
        assert q("select count(*) from film.published_prospect")[0][0] == 0
        c.execute("update film.inbox set decision = 'approved' where video_id = '_PMMwjYph0I' and athlete_id = '5079720'")
        c.execute("update film.inbox set decision = 'rejected', reason = 'the RB' where athlete_id = '9999999'")
        r = q("select decision, season, scope, coverage, coverage_verified, reviewer is not null, reviewed_at is not null "
              "from film.review where video_id = '_PMMwjYph0I' and athlete_id = '5079720'")
        assert r == [("approved", 2026, "game", "every_target", False, True, True)]
        # an approval without a season fails (the old highlights have one; a hint-less one would not)
        c.execute("update film.review set hint_season = null where video_id = 'someoneelse'")
        with pytest.raises(psycopg.errors.CheckViolation):
            c.execute("update film.inbox set decision = 'approved' where video_id = 'someoneelse'")
        c.execute("insert into film.marker (review_id, start_s, label) select review_id, 231, 'TD catch' from film.review "
                  "where video_id = '_PMMwjYph0I' and athlete_id = '5079720'")
        pub = q("select athlete_id, video_id, embed, markers from film.published_prospect")
        assert pub == [("5079720", "_PMMwjYph0I", True, [{"start_s": 231, "label": "TD catch", "game_id": None}])]
        # the app role reads the published view and nothing else in film
        c.execute("set role league_lab_app")
        assert len(q("select * from film.published_prospect")) == 1
        for rel in ("film.review", "film.video_cache", "film.inbox", "film.source"):
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                c.execute(f"select 1 from {rel}")
        c.execute("reset role")
        # decisions survive a rescan; a hidden prospect's film disappears; an expired cache row unpublishes
        with psycopg.connect(DSN) as conn:
            S.run(conn, S.YouTube("unused", http=fake), pages=3, backfill_since=None, dry_run=False, log=lambda *_: None)
        assert q("select decision from film.review where athlete_id = '9999999' and video_id = '_PMMwjYph0I'") == [("rejected",)]
        c.execute("update prospects.board set hidden = true where athlete_id = '5079720'")
        assert q("select count(*) from film.published_prospect")[0][0] == 0
        c.execute("update prospects.board set hidden = false where athlete_id = '5079720'")
        c.execute("update film.video_cache set expires_at = now() - interval '1 second' where video_id = '_PMMwjYph0I'")
        assert q("select count(*) from film.published_prospect")[0][0] == 0
        # the scan's expiry: past 30 days the cache row goes, pending proposals with it; the approved stays (broken) and
        # so do the rejected (a rejection outlives the cache, or a later automatic scan would approve the match again)
        c.execute("update film.video_cache set checked_at = now() - interval '40 days', expires_at = now() - interval '10 days'")
        with psycopg.connect(DSN) as conn:
            gone, stale = S.expire(conn)
            conn.commit()
        assert gone == 5 and stale == 2
        assert q("select video_id, athlete_id, decision from film.review order by 1, 2") == [
            ("_PMMwjYph0I", "5079720", "approved"), ("_PMMwjYph0I", "9999999", "rejected"),
            ("oldupload01", "9999999", "rejected")]
        assert q("select distinct playback from film.inbox") == [("not checked",)]
