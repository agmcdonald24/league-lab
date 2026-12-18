"""DY-8b: the provider check and the pilot import (scripts/film_check.py) against recorded-shape YouTube answers
(tests/fixtures/film_check/). No network, no key.

The import tests run against a real Postgres when ``LEAGUE_LAB_FILM_TEST_DSN`` names a disposable scratch database
(they drop and recreate the ``film`` and ``prospects`` schemas there)."""

from __future__ import annotations

import functools
import importlib.util
import io
import json
import os
import sys
from pathlib import Path

import httpx
import pytest

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "tests" / "fixtures" / "film_check"
KEY = "AIzaFAKEKEY-not-a-real-key-0123456789"


@functools.cache
def _fc():
    spec = importlib.util.spec_from_file_location("film_check", ROOT / "scripts" / "film_check.py")
    m = importlib.util.module_from_spec(spec)
    sys.modules["film_check"] = m
    spec.loader.exec_module(m)
    return m


def _fixture(name: str) -> dict:
    return json.loads((FIX / name).read_text())


class FakeYouTube:
    """Answers videos.list and channels.list from the fixtures, only for the ids asked."""

    def __init__(self):
        self.videos = {it["id"]: it for it in _fixture("videos_list.json")["items"]}
        self.channels = {it["id"]: it for it in _fixture("channels_list.json")["items"]}
        self.calls: list[tuple[str, dict]] = []

    def __call__(self, resource: str, params: dict) -> dict:
        self.calls.append((resource, params))
        assert "key" not in params
        pool = {"videos": self.videos, "channels": self.channels}[resource]
        return {"items": [pool[i] for i in params["id"].split(",") if i in pool]}


def _run_check(monkeypatch, tmp_path, http=None, key=KEY):
    fc = _fc()
    if key:
        monkeypatch.setenv(fc.KEY_ENV, key)
    else:
        monkeypatch.delenv(fc.KEY_ENV, raising=False)
    summary = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    out = io.StringIO()
    monkeypatch.setattr(sys, "stdout", out)
    err = io.StringIO()
    monkeypatch.setattr(sys, "stderr", err)
    code = fc.main(["check", "--json", str(tmp_path / "r.json")], http=http)
    js = (tmp_path / "r.json").read_text() if (tmp_path / "r.json").exists() else ""
    return code, out.getvalue() + err.getvalue(), (summary.read_text() if summary.exists() else ""), js


# ------------------------------------------------------------------------------------------------ the manifest

def test_manifest():
    fc = _fc()
    s = fc.load_manifest()
    assert len(s) == 15
    assert {x.video_id for x in s if x.pilot} == {"MhacadRYgpQ", "_PMMwjYph0I", "SUT1M56jxsc"}
    assert [x.video_id for x in s if x.negative] == ["VXcRodg7YOE"]
    cook = next(x for x in s if x.video_id == "SUT1M56jxsc")
    assert cook.level == "nfl" and cook.gsis_id == "00-0037248"
    # the owner's keys (the scan verifies them against the database every run); every other college row has none
    assert {(x.class_year, x.athlete_id) for x in s if x.player == "Jeremiah Smith"} == {(2027, "5079720")}
    assert all(x.athlete_id is None for x in s if x.level == "college" and x.player != "Jeremiah Smith")


@pytest.mark.parametrize("bad", ["short", "MhacadRYgpQx", "Mhacad/YgpQ", "https://youtu.be/MhacadRYgpQ", None])
def test_manifest_rejects_bad_ids(tmp_path, bad):
    p = tmp_path / "m.json"
    p.write_text(json.dumps({"samples": [{"video_id": bad, "level": "college"}]}))
    with pytest.raises(ValueError):
        _fc().load_manifest(p)


# ------------------------------------------------------------------------------------------------ the check

def test_missing_key_is_skipped(monkeypatch, tmp_path):
    def boom(*a, **k):
        raise AssertionError("no call without a key")
    monkeypatch.setattr(httpx, "get", boom)
    code, out, summary, js = _run_check(monkeypatch, tmp_path, key=None)
    assert code == 2
    assert "film check: skipped — no LEAGUE_LAB_YOUTUBE_API_KEY" in out
    assert not js


def test_report(monkeypatch, tmp_path):
    fake = FakeYouTube()
    code, out, summary, js = _run_check(monkeypatch, tmp_path, http=fake)
    assert code == 0
    assert [c[0] for c in fake.calls] == ["videos", "channels"]          # one batch each: 2 units
    assert fake.calls[0][1]["part"] == "snippet,status,contentDetails"
    assert len(fake.calls[0][1]["id"].split(",")) == 15
    assert fake.calls[1][1]["part"] == "snippet,contentDetails"
    assert summary.strip() == out.strip()
    assert "https://www.youtube.com/channel/UCdfcutups000xxxxxxxxxxx" in out
    assert "https://www.youtube.com/watch?v=_PMMwjYph0I" in out
    # grouped by channel id: DF Cutups' two samples sit under one heading
    head = out.index("## DF Cutups · `UCdfcutups000xxxxxxxxxxx`")
    nxt = out.index("\n## ", head + 1)
    assert "_PMMwjYph0I" in out[head:nxt] and "ymCbbz-H3Do" in out[head:nxt]
    r = json.loads(js)
    v = {x["video_id"]: x for x in r["videos"]}
    assert v["_PMMwjYph0I"]["flags"] == []
    assert v["9Le1mpISXmQ"]["embeddable"] is False and any("not embeddable" in f for f in v["9Le1mpISXmQ"]["flags"])
    assert v["o0asGzaUTO8"]["region_blocked"] == ["CA", "GB"] and "region-limited" in v["o0asGzaUTO8"]["flags"]
    assert any("not public (unlisted)" in f for f in v["-dcfUqQi-D4"]["flags"])
    assert any("negative control" in f for f in v["VXcRodg7YOE"]["flags"])
    ch = {c["channel_id"]: c for c in r["channels"]}
    assert ch["UCdfcutups000xxxxxxxxxxx"]["uploads_verified"] is True
    assert ch["UCfbjunkies00xxxxxxxxxxx"]["uploads_verified"] is False
    assert "NOT verified" in out


def test_mismatch_flag(monkeypatch, tmp_path):
    code, out, _, js = _run_check(monkeypatch, tmp_path, http=FakeYouTube())
    v = {x["video_id"]: x for x in json.loads(js)["videos"]}
    smith = v["MhacadRYgpQ"]       # expected CFB ON FOX, uploaded by another channel
    assert smith["channel_id"] == "UCfoxcfb00000xxxxxxxxxxx"
    assert any("uploader differs" in f for f in smith["flags"])
    # punctuation and case do not count as a difference
    assert not any("uploader differs" in f for f in v["SUT1M56jxsc"]["flags"])
    props = {p["ref"]: p for p in json.loads(js)["proposed_sources"]}
    assert any("expected uploader differs" in n for n in props["UCfoxcfb00000xxxxxxxxxxx"]["notes"])


def test_missing_video_flag(monkeypatch, tmp_path):
    code, out, _, js = _run_check(monkeypatch, tmp_path, http=FakeYouTube())
    v = {x["video_id"]: x for x in json.loads(js)["videos"]}
    assert v["ZarO7uyPdwQ"]["found"] is False and v["ZarO7uyPdwQ"]["channel_id"] is None
    assert any(f.startswith("missing") for f in v["ZarO7uyPdwQ"]["flags"])
    assert "## Not returned or no channel" in out


def test_hostile_title_is_escaped(monkeypatch, tmp_path):
    code, out, _, js = _run_check(monkeypatch, tmp_path, http=FakeYouTube())
    row = next(line for line in out.splitlines() if "cfZ45d55o7I" in line and line.startswith("|"))
    assert "<script>" not in out and "&lt;script&gt;" in row
    assert "](https://evil" not in out and "evil.example" in row
    assert "https://evil" not in out                              # no autolink either
    assert "@everyone" not in out
    assert "\u202e" not in out and "\x07" not in out
    assert row.count("|") - row.count("\\|") == 12                   # 11 cells: no pipe leaks
    assert "A" * 120 not in row                                   # capped
    assert "key=leak" not in out and "key=REDACTED" in row        # anything shaped like a key parameter is blanked
    t = json.loads(js)
    title = next(x for x in t["videos"] if x["video_id"] == "cfZ45d55o7I")["title"]
    assert "\u202e" not in title and len(title) <= 210        # capped (redaction may lengthen it a little)


def test_md_escape_unit():
    fc = _fc()
    s = fc.md("a|b [x](y) *z* `c` <i> @u www.e.com http://h")
    assert "|" not in s.replace("\\|", "") and "\\[x\\]" in s and "&lt;i&gt;" in s
    assert "@" not in s and "www." not in s and "://" not in s
    assert fc.clean("x\u200by\u202ez\n\tw") == "x y z w"


def test_key_never_in_output(monkeypatch, tmp_path):
    """A real-path failure whose body and exception both carry the key: neither reaches the output."""
    class R:
        status_code = 403

        def json(self):
            return {"error": {"code": 403, "message": f"API key {KEY} not valid: https://x/?key={KEY}",
                              "errors": [{"reason": "keyInvalid", "message": KEY}]}}

    monkeypatch.setattr(httpx, "get", lambda *a, **k: R())
    code, out, summary, js = _run_check(monkeypatch, tmp_path)
    assert code == 1 and "keyInvalid" in out and KEY not in out + summary + js

    def raise_with_key(url, params=None, **k):
        raise httpx.ConnectError(f"failed {url}?key={params['key']}")
    monkeypatch.setattr(httpx, "get", raise_with_key)
    code, out, summary, js = _run_check(monkeypatch, tmp_path)
    assert code == 1 and KEY not in out + summary + js and "ConnectError" in out


def test_redactor():
    red = _fc().Redactor(KEY)
    assert KEY not in red(f"x {KEY} https://h/?a=1&key={KEY}&b=2")
    assert "key=REDACTED" in _fc().Redactor(None)("https://h/?key=whatever")


def test_sql_preview(monkeypatch, tmp_path):
    code, out, _, js = _run_check(monkeypatch, tmp_path, http=FakeYouTube())
    props = json.loads(js)["proposed_sources"]
    refs = [p["ref"] for p in props]
    assert len(refs) == len(set(refs)) == 9                                  # one per distinct uploader
    assert all(p["enabled"] is False for p in props)
    lv = {p["ref"]: p["level"] for p in props}
    assert lv["UCdfcutups000xxxxxxxxxxx"] == "college" and lv["UCstacked0000xxxxxxxxxxx"] == "nfl"
    assert "UCaccdn000000xxxxxxxxxxx" in lv                                  # two of its three samples returned
    sql = out[out.index("```sql"):]
    for ref in refs:
        assert f"where not exists (select 1 from film.source where ref = '{ref}' or channel_id = '{ref}')" in sql
    assert sql.count("on conflict (ref) do nothing;") == 9
    assert ", false\n" in sql and "true" not in sql.split("```")[1]
    # a quote in a label is doubled, never closes the string
    fc = _fc()
    p = fc.SourceProposal("UCdfcutups000xxxxxxxxxxx", "O'Brien'); drop table film.source; --", "college", "_PMMwjYph0I")
    assert "'O''Brien''); drop table film.source; --'" in fc.sql_preview([p])


def test_negative_control_is_never_a_source():
    fc = _fc()
    yt = fc.S.YouTube("unused", http=FakeYouTube(), max_units=4)
    samples = [s for s in fc.load_manifest() if s.video_id in ("VXcRodg7YOE",)]
    rows, chans = fc.check(yt, samples)
    assert chans and fc.propose_sources(rows, chans) == []


# ------------------------------------------------------------------------------------------------ against Postgres

DSN = os.environ.get("LEAGUE_LAB_FILM_TEST_DSN")
needs_db = pytest.mark.skipif(not DSN, reason="LEAGUE_LAB_FILM_TEST_DSN names no scratch database")


def _fresh_db():
    import psycopg
    with psycopg.connect(DSN, autocommit=True) as c:
        c.execute("do $$ begin if not exists (select 1 from pg_roles where rolname = 'league_lab_app') then "
                  "create role league_lab_app; end if; end $$")
        c.execute("drop schema if exists film cascade; drop schema if exists prospects cascade")
        c.execute((ROOT / "scripts" / "hosted_prospects.sql").read_text())
        c.execute((ROOT / "scripts" / "hosted_film.sql").read_text())
        # the DY-8b NFL proposal key (docs/FILM_ROOM.md); a no-op once hosted_film.sql carries it
        c.execute("alter table film.review add column if not exists proposed_gsis_id text")
        c.execute("create unique index if not exists review_proposed_nfl on film.review (video_id, proposed_gsis_id) "
                  "where proposed_gsis_id is not null")
        for aid, hidden in (("5079720", False), ("7777777", True)):
            c.execute("insert into prospects.board (class_year, athlete_id, first_name, last_name, name, position, school, "
                      "year, year_word, eligible, season, seed_rank, seed_pos_rank, hidden) "
                      "values (2027, %s, 'x', 'y', 'P', 'WR', 'S', 3, 'JR', 'yes', 2026, 1, 1, %s)", (aid, hidden))


@needs_db
def test_import_sources(tmp_path, monkeypatch):
    import psycopg
    fc = _fc()
    _fresh_db()
    code, out, _, js = _run_check(monkeypatch, tmp_path, http=FakeYouTube())
    props = fc._load_proposals(tmp_path / "r.json")
    with psycopg.connect(DSN, autocommit=True) as c:
        # DF Cutups is already there as a resolved handle (an alias), and disabled; the 49ers' UC id is a disabled row
        c.execute("insert into film.source (ref, label, level, enabled, channel_id) values "
                  "('@DFCutups', 'DF Cutups (mine)', 'college', false, 'UCdfcutups000xxxxxxxxxxx'), "
                  "('UC49ers000000xxxxxxxxxxx', 'Niners', 'nfl', false, null)")
    logs: list[str] = []
    with psycopg.connect(DSN) as conn:                                       # dry run: nothing written
        st = fc.import_sources(conn, props, apply=False, log=logs.append)
    assert st == {"inserted": 0, "exists": 2, "would_insert": 7}
    with psycopg.connect(DSN) as conn:
        assert conn.execute("select count(*) from film.source").fetchone()[0] == 2
    for _ in range(2):
        with psycopg.connect(DSN) as conn:
            st = fc.import_sources(conn, props, apply=True, log=logs.append)
    assert st == {"inserted": 0, "exists": 9, "would_insert": 0}             # the second run adds nothing
    with psycopg.connect(DSN) as conn:
        rows = conn.execute("select ref, label, level, enabled from film.source order by ref").fetchall()
    assert len(rows) == 9 and not any(r[3] for r in rows)                    # 7 new + 2 old, all disabled
    by = {r[0]: r for r in rows}
    assert by["@DFCutups"][1:] == ("DF Cutups (mine)", "college", False)    # never overwritten, never re-enabled
    assert by["UC49ers000000xxxxxxxxxxx"][1] == "Niners"
    assert "UCdfcutups000xxxxxxxxxxx" not in by                              # no duplicate of the alias


@needs_db
def test_import_sources_waits_for_unresolved_handles(tmp_path, monkeypatch):
    import psycopg
    fc = _fc()
    _fresh_db()
    _run_check(monkeypatch, tmp_path, http=FakeYouTube())
    props = fc._load_proposals(tmp_path / "r.json")
    with psycopg.connect(DSN, autocommit=True) as c:
        c.execute("insert into film.source (ref, label) values ('@SomeChannel', 'x')")
    with psycopg.connect(DSN) as conn:
        st = fc.import_sources(conn, props, apply=True, log=lambda *_: None)
    assert st["inserted"] == 0
    with psycopg.connect(DSN) as conn:
        assert conn.execute("select count(*) from film.source").fetchone()[0] == 1


@needs_db
def test_import_pilot(monkeypatch):
    import psycopg
    fc = _fc()
    _fresh_db()
    fake = FakeYouTube()
    chosen = fc.select_pilot(fc.load_manifest(), [], "2027:5079720", None, None)
    assert {s.video_id for s in chosen} == {"MhacadRYgpQ", "_PMMwjYph0I", "SUT1M56jxsc"}
    with psycopg.connect(DSN) as conn:                                       # dry run
        st = fc.import_pilot(conn, fc.S.YouTube("unused", http=fake), chosen, apply=False, log=lambda *_: None)
    assert st["proposed"] == 3
    with psycopg.connect(DSN) as conn:
        assert conn.execute("select count(*) from film.review").fetchone()[0] == 0
        assert conn.execute("select count(*) from film.video_cache").fetchone()[0] == 0
    for _ in range(2):
        with psycopg.connect(DSN) as conn:
            st = fc.import_pilot(conn, fc.S.YouTube("unused", http=fake), chosen, apply=True, log=lambda *_: None)
    assert st["proposed"] == 0                                               # the rerun proposes nothing twice
    with psycopg.connect(DSN) as conn:
        rows = conn.execute("select video_id, decision, class_year, athlete_id, proposed_athlete_id, gsis_id, "
                            "proposed_gsis_id, hint_season, hint_scope, hint_coverage from film.review "
                            "order by video_id").fetchall()
        cache = conn.execute("select video_id, available, expires_at - checked_at, channel_id from film.video_cache "
                             "order by video_id").fetchall()
    assert len(rows) == 3 and {r[1] for r in rows} == {"pending"}
    by = {r[0]: r for r in rows}
    assert by["SUT1M56jxsc"][5:7] == ("00-0037248", "00-0037248") and by["SUT1M56jxsc"][2] is None
    assert by["_PMMwjYph0I"][2:5] == (2027, "5079720", "5079720")
    assert by["_PMMwjYph0I"][7:] == (2026, "game", "every_target")
    assert len(cache) == 3 and all(c[1] for c in cache) and all(c[2].days == 30 for c in cache)

    # an editor's rejection survives a rerun, and nothing is ever approved by the import
    with psycopg.connect(DSN, autocommit=True) as c:
        c.execute("update film.review set decision = 'rejected' where video_id = 'MhacadRYgpQ'")
    with psycopg.connect(DSN) as conn:
        fc.import_pilot(conn, fc.S.YouTube("unused", http=fake), chosen, apply=True, log=lambda *_: None)
        assert conn.execute("select decision from film.review where video_id = 'MhacadRYgpQ'").fetchone()[0] == "rejected"
        assert conn.execute("select count(*) from film.review where decision = 'approved'").fetchone()[0] == 0
        assert conn.execute("select count(*) from film.review").fetchone()[0] == 3


@needs_db
def test_import_pilot_refuses(monkeypatch):
    import psycopg
    fc = _fc()
    _fresh_db()
    fake = FakeYouTube()
    log: list[str] = []
    cases = [
        fc.select_pilot(fc.load_manifest(), ["_PMMwjYph0I"], "2027:7777777", None, None),   # hidden on the board
        fc.select_pilot(fc.load_manifest(), ["_PMMwjYph0I"], "2027:0000001", None, None),   # not on the board
        fc.select_pilot(fc.load_manifest(), ["Mw3qclzGEZ0"], None, None, None),             # no athlete id
        fc.select_pilot(fc.load_manifest(), ["VXcRodg7YOE"], None, "00-0037248", None),     # negative control
        fc.select_pilot(fc.load_manifest(), ["ZarO7uyPdwQ"], "2027:5079720", None, None),   # gone from YouTube
    ]
    for chosen in cases:
        with psycopg.connect(DSN) as conn:
            st = fc.import_pilot(conn, fc.S.YouTube("unused", http=fake), chosen, apply=True, log=log.append)
        assert st["proposed"] == 0 and st["skipped"] == 1
    with psycopg.connect(DSN) as conn:
        assert conn.execute("select count(*) from film.review").fetchone()[0] == 0
    assert any("hidden" in m for m in log) and any("negative control" in m for m in log)


def test_select_pilot_validation():
    fc = _fc()
    m = fc.load_manifest()
    with pytest.raises(ValueError):
        fc.select_pilot(m, ["not-an-id"], None, None, None)
    with pytest.raises(ValueError):
        fc.select_pilot(m, ["aaaaaaaaaaa"], None, None, None)            # not in the manifest, no --level
    with pytest.raises(ValueError):
        fc.select_pilot(m, [], "2027-5079720", None, None)
    with pytest.raises(ValueError):
        fc.select_pilot(m, [], None, "37248", None)
    assert fc.select_pilot(m, ["aaaaaaaaaaa"], None, None, "nfl")[0].level == "nfl"
