"""The automated film library (2026-12-18, the owner's decision: no manual step; docs/HOSTING.md § "DY-8b"): the
repository's sources, the seeds, the season backfill, search for missing film, auto-approval as reviewer 'auto', the
kill switch, and the read-only production report. The pure rules and the stand-in for YouTube need nothing; the Postgres
tests run when ``LEAGUE_LAB_FILM_TEST_DSN`` names a disposable scratch database (they drop and recreate the schemas
film, prospects and analytics in it — never point it at a real database)."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest

from league_lab import film as F
from tests.test_dy8b_film import ALLEN, CHASE, COOK, DSN, GAMES, SMITH, SMITH_NFL, _q, _reset, _scan

ROOT = Path(__file__).resolve().parents[1]
pg = pytest.mark.skipif(not DSN, reason="LEAGUE_LAB_FILM_TEST_DSN names no scratch database")
NOW = datetime.now(UTC)


# ------------------------------------------------------------------------------------------------ the pure rules

def _p(title: str, targets, games=(), published: datetime | None = None) -> F.Proposal:
    v = F.Video(video_id="abcdefghijk", title=title, published_at=published)
    (p,) = _scan().proposals_for([v], list(targets), list(games))
    return p


def test_a_college_reel_approves_itself_with_its_season():
    p = _p("Jeremiah Smith 2025 Season Highlights", [SMITH])
    d = F.auto_decision(p, "Jeremiah Smith 2025 Season Highlights")
    assert d is not None and (d.season, d.scope, d.coverage) == (2025, "season", "highlights")
    assert d.reason == "auto: title: jeremiah smith"
    # no scope words: a college reel titled "highlights" is a season reel; anything else several games
    p = _p("Jeremiah Smith 2026 Highlights", [SMITH])
    assert (F.auto_decision(p, p and "Jeremiah Smith 2026 Highlights").scope) == "season"
    p = _p("Jeremiah Smith 2026 | Ohio State WR", [SMITH])
    d = F.auto_decision(p, "Jeremiah Smith 2026 | Ohio State WR")
    assert (d.scope, d.coverage) == ("multi_game", "other")
    # no year: no season, stays pending
    assert F.auto_decision(_p("Jeremiah Smith highlights", [SMITH]), "Jeremiah Smith highlights") is None


def test_an_nfl_game_needs_its_game():
    t = "James Cook: Every Touch of 2026 Week 12"
    p = _p(t, [COOK], GAMES)
    d = F.auto_decision(p, t)
    assert d is not None and (d.season, d.scope, d.coverage, d.game_id, d.week, d.team, d.opponent, d.phase) == \
        (2026, "game", "every_touch", "2026_12_BUF_KC", 12, "BUF", "KC", "regular")
    t = "James Cook Week 7 2026 highlights"                                    # no game that week
    assert F.auto_decision(_p(t, [COOK], GAMES), t) is None


def test_a_week_without_a_year_takes_the_season_only_right_after_the_game():
    t = "Josh Allen Every Throw & Run | Week 14"
    p = _p(t, [ALLEN], GAMES, datetime(2026, 12, 8, 15, tzinfo=UTC))           # two days after the game
    d = F.auto_decision(p, t)
    assert d is not None and (d.season, d.game_id, d.coverage) == (2026, "2026_14_BUF_CIN", "passes_and_runs")
    late = _p(t, [ALLEN], GAMES, datetime(2026, 12, 6, tzinfo=UTC) + timedelta(days=15))
    assert late.hint_season is None and F.auto_decision(late, t) is None
    t = "Ja'Marr Chase vs Steelers Week 7 | Every Target"                    # an archive: no game this season
    assert F.auto_decision(_p(t, [CHASE], GAMES, NOW), t) is None
    t = "James Cook Week 11"                                                  # a month after the game
    assert F.auto_decision(_p(t, [COOK], GAMES, datetime(2026, 12, 17, tzinfo=UTC)), t) is None


def test_an_opponent_names_the_game_when_no_week_does():
    t = "Josh Allen highlights vs Bengals"
    p = _p(t, [ALLEN], GAMES, datetime(2026, 12, 7, tzinfo=UTC))
    assert (p.hint_game_id, p.hint_season) == ("2026_14_BUF_CIN", 2026)
    assert F.auto_decision(p, t).game_id == "2026_14_BUF_CIN"
    assert _p(t, [ALLEN], GAMES, datetime(2027, 3, 1, tzinfo=UTC)).hint_game_id is None   # long after: no game


def test_same_name_stays_pending_unless_the_title_tells_them_apart():
    v = F.Video(video_id="abcdefghijk", title="Jeremiah Smith 2026 highlights")
    props = F.match(v, [SMITH, SMITH_NFL])
    assert len(props) == 2 and all(F.auto_decision(p, v.title) is None for p in props)
    other = F.Target(2027, "1111111", "Jeremiah Smith", (), "RB", "Alabama")
    v = F.Video(video_id="abcdefghijk", title="Jeremiah Smith Ohio State 2026 highlights")
    (p,) = F.match(v, [SMITH, other])
    assert p.athlete_id == SMITH.athlete_id and "told apart" in p.matched_on
    assert F.auto_decision(p, v.title) is not None
    # the uploader's channel can tell two NFL players apart (a team channel posts its own player)
    a = F.NflTarget("00-0000001", "Josh Allen", (), "QB", "BUF")
    b = F.NflTarget("00-0000002", "Josh Allen", (), "OLB", "JAX")
    v = F.Video(video_id="abcdefghijk", title="Josh Allen 2026 highlights", channel_title="Jacksonville Jaguars")
    (p,) = F.match(v, [a, b])
    assert p.gsis_id == "00-0000002"
    # two different players named in one title: neither approves itself
    v = F.Video(video_id="abcdefghijk", title="Josh Allen to James Cook 2026 Week 12 highlights")
    assert all(F.auto_decision(p, v.title) is None for p in F.match(v, [ALLEN, COOK]))


def test_season_starts_and_backfill_windows():
    S = _scan()
    assert F.season_start(date(2026, 12, 18)) == date(2026, 8, 1)
    assert F.season_start(date(2027, 1, 20)) == date(2026, 8, 1)
    assert S.backfill_start("nfl", date(2026, 12, 18)) == datetime(2026, 8, 1, tzinfo=UTC)
    assert S.backfill_start("college", date(2026, 12, 18)) == datetime(2025, 8, 1, tzinfo=UTC)
    assert S.backfill_start("both", date(2027, 2, 1)) == datetime(2025, 8, 1, tzinfo=UTC)


def test_the_repository_config():
    S = _scan()
    src = S.config_sources()
    assert len(src) == 9 and len({s["ref"] for s in src}) == 9
    assert all(F.source_kind(s["ref"]) == "channel" and F.youtube_id(s["verified_video"]) for s in src)
    assert {s["label"]: s["level"] for s in src}["San Francisco 49ers"] == "nfl"
    seeds = S.seed_videos()
    assert len(seeds) == 14 and "VXcRodg7YOE" not in {s.video_id for s in seeds}          # the negative control
    assert {(s.class_year, s.athlete_id) for s in seeds if s.player == "Jeremiah Smith"} == {(2027, "5079720")}
    assert next(s for s in seeds if s.video_id == "SUT1M56jxsc").gsis_id == "00-0037248"


def test_the_kill_switch(monkeypatch):
    S = _scan()
    monkeypatch.delenv(S.AUTO_ENV, raising=False)
    assert S.auto_from_env() is True                                          # on by default
    for off in ("0", "false", "off"):
        monkeypatch.setenv(S.AUTO_ENV, off)
        assert S.auto_from_env() is False


def test_the_ingest_workflow():
    wf = (ROOT / ".github" / "workflows" / "film_ingest.yml").read_text()
    assert "workflow_dispatch" in wf and "github.ref == 'refs/heads/main'" in wf and "contents: read" in wf
    assert "group: nightly" in wf                                              # one writer with the nightly
    assert "secrets.LEAGUE_LAB_YOUTUBE_API_KEY" in wf and "secrets.LEAGUE_LAB_HOSTED_ADMIN_URL" in wf
    assert "continue-on-error: true" in wf and "film_report.py" in wf
    nightly = (ROOT / ".github" / "workflows" / "nightly.yml").read_text()
    assert "LEAGUE_LAB_FILM_AUTO: ${{ vars.LEAGUE_LAB_FILM_AUTO || '1' }}" in nightly


# ------------------------------------------------------------------------------------------------ the stand-in for YouTube

CH = {"df": "UCKZMmV3XjZqcPuxi1Kh3ILA", "st": "UCgaRVS9c1T-4rK0bZMs1WUQ", "sf": "UCeIOarQkwmGhimim9cDUTng",
      "other": "UC" + "o" * 22}
UP = {k: "UU" + v[2:] for k, v in CH.items()}


def _it(vid: str, title: str, published: datetime, ch: str, channel_title: str | None = None, **status) -> dict:
    return {"id": vid,
            "snippet": {"publishedAt": published.isoformat().replace("+00:00", "Z"), "channelId": CH[ch],
                        "title": title, "description": "", "channelTitle": channel_title or ch.upper()},
            "status": {"privacyStatus": "public", "uploadStatus": "processed", "embeddable": True, **status},
            "contentDetails": {"duration": "PT8M"}}


class AutoTube:
    """channels by id → uploads playlists; playlistItems ``size`` a page (token = offset); videos → the catalogue;
    search → ``found[query]``."""

    def __init__(self, catalogue: list[dict], playlists: dict[str, list[str]], size: int = 50,
                 found: dict[str, list[str]] | None = None):
        self.catalogue = {c["id"]: c for c in catalogue}
        self.playlists = playlists
        self.size = size
        self.found = found or {}
        self.calls: list[tuple[str, dict]] = []

    def __call__(self, resource: str, params: dict) -> dict:
        self.calls.append((resource, params))
        assert "key" not in params
        if resource == "channels":
            ch = params.get("id")
            key = next((k for k, v in CH.items() if v == ch), None)
            if key is None:
                return {"items": []}
            return {"items": [{"id": ch, "contentDetails": {"relatedPlaylists": {"uploads": UP[key]}}}]}
        if resource == "playlistItems":
            ids = self.playlists.get(params["playlistId"], [])
            start = int(params.get("pageToken") or 0)
            out = {"items": [{"contentDetails": {"videoId": v,
                                                 "videoPublishedAt": self.catalogue[v]["snippet"]["publishedAt"]}}
                             for v in ids[start:start + self.size]]}
            if start + self.size < len(ids):
                out["nextPageToken"] = str(start + self.size)
            return out
        if resource == "videos":
            ids = params["id"].split(",")
            return {"items": [self.catalogue[v] for v in ids if v in self.catalogue]}
        if resource == "search":
            return {"items": [{"id": {"kind": "youtube#video", "videoId": v}} for v in self.found.get(params["q"], [])]}
        raise AssertionError(resource)


D = lambda days: NOW - timedelta(days=days)  # noqa: E731
CAT = [
    _it("smithseason", "Jeremiah Smith 2025 Season Highlights", D(2), "df"),
    _it("smithnoyear", "Jeremiah Smith Highlights", D(3), "df"),
    _it("cookweek12x", "James Cook: Every Touch of 2026 Week 12", D(1), "st"),
    _it("allenwk14xx", "Josh Allen Every Throw & Run | Week 14", datetime(2026, 12, 8, 14, tzinfo=UTC), "st"),
    _it("chasewk7xxx", "Ja'Marr Chase Week 7", D(1), "st"),
    _it("cookarchive", "James Cook Week 11", datetime(2026, 12, 17, tzinfo=UTC), "st"),
    _it("privatexxxx", "James Cook 2026 Week 11 highlights", D(1), "st", privacyStatus="unlisted"),
    # the seeds (not on any channel's first page)
    _it("_PMMwjYph0I", "Jeremiah Smith vs Texas 2026 | Every Target", D(30), "df"),
    _it("SUT1M56jxsc", "James Cook Highlights | STACKED", D(20), "st"),
    _it("Mw3qclzGEZ0", "Arch Manning 2026 vs Ohio State | Every Pass & Run", D(25), "other"),
    # found by search only
    _it("searchhit01", "Arch Manning 2026 Highlights | Texas QB", D(5), "other", "Some Channel"),
]
LISTS = {UP["df"]: ["smithseason", "smithnoyear"],
         UP["st"]: ["cookweek12x", "allenwk14xx", "chasewk7xxx", "cookarchive", "privatexxxx"]}
REPO = [{"ref": CH["df"], "label": "DF Cutups", "level": "college", "verified_video": "_PMMwjYph0I"},
        {"ref": CH["st"], "label": "STACKED", "level": "nfl", "verified_video": "SUT1M56jxsc"}]
SEEDS = None   # set in the tests: _scan().Seed objects


def _seeds():
    S = _scan()
    return [S.Seed("_PMMwjYph0I", "college", "Jeremiah Smith", 2026, 2027, "5079720"),
            S.Seed("SUT1M56jxsc", "nfl", "James Cook", 2026, gsis_id="00-0037248"),
            S.Seed("Mw3qclzGEZ0", "college", "Arch Manning", 2026)]


def _fresh():
    """_reset's schemas, then no sources: the scan adds them from the repository list."""
    _reset()
    _q("delete from film.source")
    _q("delete from film.nfl_target")
    _q("insert into film.nfl_target (gsis_id) values ('00-0036900')")      # Chase, kept by hand


def _go(tube: AutoTube, *, auto: bool = True, search_units: int = 0, lines: list | None = None, **kw) -> dict:
    import psycopg
    S = _scan()
    with psycopg.connect(DSN) as conn:
        return S.run(conn, S.YouTube("unused", http=tube), pages=kw.pop("pages", 3), backfill_since=None, dry_run=False,
                     log=(lines.append if lines is not None else lambda *_: None), auto=auto, repo_sources=REPO,
                     seeds=kw.pop("seeds", _seeds()), search_units=search_units, **kw)


def _decisions() -> dict:
    return {(v, k): (d, r, s, sc, cov, g) for v, k, d, r, s, sc, cov, g in _q(
        "select video_id, coalesce(athlete_id, gsis_id), decision, reviewer, season, scope, coverage, game_id "
        "from film.review")}


# ------------------------------------------------------------------------------------------------ against Postgres

@pg
def test_pg_sources_from_the_repository_are_added_once_and_never_overridden():
    import psycopg
    S = _scan()
    _fresh()
    extra = REPO + [{"ref": "UC" + "h" * 22, "label": "Resolved Before", "level": "nfl"}]
    _q("insert into film.source (ref, label, level, channel_id) values ('@HandleRow', 'Typed by hand', 'both', %s)",
       "UC" + "h" * 22)                                                       # the same channel, typed as a handle
    with psycopg.connect(DSN) as conn:
        assert S.upsert_sources(conn, extra) == 2
        assert S.upsert_sources(conn, extra) == 0                             # idempotent
        conn.commit()
    _q("update film.source set enabled = false, label = 'Owner label', level = 'both' where ref = %s", CH["df"])
    with psycopg.connect(DSN) as conn:
        assert S.upsert_sources(conn, extra) == 0
        conn.commit()
    assert _q("select ref, label, level, enabled, verified_video, channel_id from film.source order by source_id") == [
        ("@HandleRow", "Typed by hand", "both", True, None, "UC" + "h" * 22),
        (CH["df"], "Owner label", "both", False, "_PMMwjYph0I", CH["df"]),
        (CH["st"], "STACKED", "nfl", True, "SUT1M56jxsc", CH["st"])]


@pg
def test_pg_the_automated_run_publishes_and_a_person_can_undo_it():
    import psycopg
    _fresh()
    lines: list[str] = []
    tube = AutoTube(CAT, LISTS)
    st = _go(tube, lines=lines)
    assert _scan().failed_line(st) is None
    assert st["sources_added"] == 2
    assert "film: verified Jeremiah Smith 2027/5079720" in lines and "film: verified James Cook 00-0037248" in lines
    assert any(x.startswith("film: ") and "auto-approved (" in x for x in lines)
    d = _decisions()
    # the college season reel, Cook's week, Allen's yearless week two days after the game: approved by 'auto'
    assert d[("smithseason", "5079720")] == ("approved", "auto", 2025, "season", "highlights", None)
    assert d[("cookweek12x", "00-0037248")] == ("approved", "auto", 2026, "game", "every_touch", "2026_12_BUF_KC")
    assert d[("allenwk14xx", "00-0034857")] == ("approved", "auto", 2026, "game", "passes_and_runs", "2026_14_BUF_CIN")
    # no year, an archive, a stale week, not public: pending
    assert d[("smithnoyear", "5079720")][:2] == ("pending", None)
    assert d[("chasewk7xxx", "00-0036900")][:2] == ("pending", None)
    assert d[("cookarchive", "00-0037248")][:2] == ("pending", None)
    assert d[("privatexxxx", "00-0037248")][:2] == ("pending", None)          # unlisted: not playable, never auto
    # the seeds: hydrated, the keyed ones linked directly (Cook's seed title has no week: several games)
    assert d[("_PMMwjYph0I", "5079720")] == ("approved", "auto", 2026, "game", "every_target", None)
    assert d[("SUT1M56jxsc", "00-0037248")][:4] == ("approved", "auto", 2026, "multi_game")
    assert d[("Mw3qclzGEZ0", "1234567")][:2] == ("approved", "auto")         # unkeyed: matched by title
    assert _q("select count(*) from film.video_cache where video_id in ('_PMMwjYph0I', 'SUT1M56jxsc', 'Mw3qclzGEZ0')") \
        == [(3,)]
    # the inbox shows them as reviewed by 'auto'; the published views carry them with the uploader's credit
    assert _q("select state, reviewer from film.inbox where video_id = 'cookweek12x'") == [("reviewed", "auto")]
    assert _q("select video_id, channel_id from film.published_nfl where gsis_id = '00-0037248' order by 1") == [
        ("SUT1M56jxsc", CH["st"]), ("cookweek12x", CH["st"])]
    assert {v for (v,) in _q("select video_id from film.published_prospect")} == \
        {"smithseason", "_PMMwjYph0I", "Mw3qclzGEZ0"}
    # the scan's log row
    assert _q("select units > 0, stats->>'auto_approved' from film.scan_log") == [(True, str(st["auto_approved"]))]

    # the owner rejects one auto approval in the inbox and hides another upload: both stick across rescans and an
    # expired cache row
    with psycopg.connect(DSN, autocommit=True) as c:
        c.execute("update film.inbox set decision = 'rejected', reason = 'wrong player' where video_id = 'allenwk14xx'")
        c.execute("update film.inbox set hidden = true where video_id = 'smithseason'")
        c.execute("update film.review set decision = 'rejected' where video_id = 'smithnoyear'")
    assert _q("select decision, reviewer <> 'auto' from film.review where video_id = 'allenwk14xx'") == [("rejected", True)]
    before = _decisions()
    for _ in range(2):
        _go(tube)
    assert _decisions() == before                                              # nothing flipped, nothing new
    _q("update film.video_cache set expires_at = now() - interval '1 day' where video_id = 'allenwk14xx'")
    _go(tube)
    assert _decisions()[("allenwk14xx", "00-0034857")][0] == "rejected"        # outlives the cache
    assert _q("select count(*) from film.published_prospect where video_id = 'smithseason'") == [(0,)]
    # a pending row the owner later approves by hand stays theirs
    _q("update film.inbox set decision = 'approved', season = 2025, scope = 'season', coverage = 'other' where video_id = 'chasewk7xxx'")
    _go(tube)
    assert _q("select decision, reviewer <> 'auto' from film.review where video_id = 'chasewk7xxx'") == [("approved", True)]


@pg
def test_pg_the_kill_switch_keeps_everything_pending_and_a_later_run_approves():
    _fresh()
    tube = AutoTube(CAT, LISTS)
    st = _go(tube, auto=False)
    assert st["auto_approved"] == 0
    assert _q("select distinct decision from film.review") == [("pending",)]
    assert _q("select count(*) from film.published_nfl") == [(0,)]
    st = _go(tube)                                                             # switched on: the old proposals qualify
    assert st["auto_approved"] > 0
    assert _q("select decision from film.review where video_id = 'cookweek12x'") == [("approved",)]


@pg
def test_pg_a_seed_key_that_does_not_check_out_is_not_linked():
    _fresh()
    _q("update prospects.board set name = 'Someone Else' where athlete_id = '5079720'")
    lines: list[str] = []
    _go(AutoTube(CAT, LISTS), lines=lines)
    assert any(x.startswith("film: MISMATCH Jeremiah Smith 2027/5079720") for x in lines)
    assert not _q("select 1 from film.review where video_id = '_PMMwjYph0I' and athlete_id = '5079720'")


@pg
def test_pg_a_new_source_backfills_its_seasons_across_runs(monkeypatch):
    S = _scan()
    _fresh()
    monkeypatch.setattr(S, "BACKFILL_PAGES", 2)
    # college source: 7 uploads back to Sep 2025, then one from before the window (July 2025)
    old = [_it(f"df{i:09d}", f"Prospect Nobody {i}", NOW - timedelta(days=60 * i), "df") for i in range(1, 8)]
    old.append(_it("dfbefore001", "Before the window", datetime(2025, 7, 1, tzinfo=UTC), "df"))
    lists = {UP["df"]: [o["id"] for o in old], UP["st"]: []}
    tube = AutoTube(old, lists, size=2)
    _go(tube, seeds=[], pages=1)                                                # 2 pages of 2: 4 of 8
    (tok, since, done, ls), = _q("select cursor_token, cursor_since, backfill_done_at, last_success_at "
                                 "from film.source where ref = %s", CH["df"])
    assert tok == "4" and since == S.backfill_start("college", NOW.date()) and done is None and ls is None
    _go(tube, seeds=[], pages=1)                                                # carries on: reaches July 2025
    (tok, done, ls), = _q("select cursor_token, backfill_done_at, last_success_at from film.source where ref = %s",
                          CH["df"])
    assert tok is None and done is not None and ls is not None
    assert _q("select count(*) from film.video_source vs join film.source s using (source_id) where s.ref = %s",
              CH["df"]) == [(8,)]
    df = lambda: len([c for c in tube.calls if c[0] == "playlistItems" and c[1]["playlistId"] == UP["df"]])  # noqa: E731
    n = df()
    _go(tube, seeds=[], pages=1)                                                # incremental now: one page
    assert df() - n == 1


@pg
def test_pg_search_finds_missing_film_within_its_budget_and_does_not_repeat():
    S = _scan()
    _fresh()
    _q("update prospects.board set school = 'Texas' where athlete_id = '1234567'")
    today = date.today()                                        # DY-11: his newest finished season's reel
    cur = F.season_start(today).year
    season = cur if today >= date(cur, *S.REEL_READY) else cur - 1
    q = f"Arch Manning Texas {season} season highlights"
    tube = AutoTube(CAT, {UP["df"]: [], UP["st"]: []}, found={q: ["searchhit01"]})
    st = _go(tube, seeds=[], search_units=200)
    searches = [c[1] for c in tube.calls if c[0] == "search"]
    assert st["searches"] == len(searches) == 2
    assert _q("select decision, reviewer from film.review where video_id = 'searchhit01'") == [("approved", "auto")]
    assert _q("select channel_title from film.published_prospect where video_id = 'searchhit01'") == [("Some Channel",)]
    assert _q("select query, kind, results from film.search_log where query = %s", q) == [(q, "prospect_reel", 1)]
    # the NFL list: the latest week's players with no film of that game, by name and week
    assert [x["q"] for x in searches] == [q, "Josh Allen week 14 2026"]        # half each when both lists have work
    assert searches[1]["publishedAfter"] == "2026-12-06T00:00:00Z" and searches[0]["publishedAfter"].startswith(f"{season}-08-01")
    assert _q("select kind, gsis_id, game_id from film.search_log where kind = 'nfl_game'") == [
        ("nfl_game", "00-0034857", "2026_14_BUF_CIN")]
    n = len(tube.calls)
    _go(tube, seeds=[], search_units=200)                                       # recent queries are not repeated
    again = [c[1]["q"] for c in tube.calls[n:] if c[0] == "search"]
    assert q not in again
    st = _go(tube, seeds=[], search_units=0)
    assert st["searches"] == 0
    assert S.SEARCH_COST == 100


@pg
def test_pg_the_report_reads_production_counts(capsys, monkeypatch, tmp_path):
    import importlib.util
    import sys
    _fresh()
    st = _go(AutoTube(CAT, LISTS))
    (tmp_path / "scan.json").write_text(json.dumps(st, default=str))
    spec = importlib.util.spec_from_file_location("film_report", ROOT / "scripts" / "film_report.py")
    R = importlib.util.module_from_spec(spec)
    sys.modules["film_report"] = R
    spec.loader.exec_module(R)
    summary = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    before = _q("select count(*) from film.review")
    assert R.main(["--dsn", DSN, "--scan-stats", str(tmp_path / "scan.json"), "--json", str(tmp_path / "r.json")]) == 0
    out = capsys.readouterr().out
    assert DSN not in out and "Enabled sources | 2" in out and "Unique NFL players with film" in out
    assert "Consensus top 50 (1qb) with film | 1 of 1 (100.0%)" in out
    assert "| 12 | 1 |" in out                                                # week 12: Cook
    r = json.loads((tmp_path / "r.json").read_text())["report"]
    assert r["auto_approved"] == st["auto_approved"] and r["checks"]["James Cook 00-0037248"] == 2
    assert r["checks"]["Jeremiah Smith 2027/5079720"] >= 1
    assert summary.read_text().startswith("## Film library")
    assert _q("select count(*) from film.review") == before                  # read-only
