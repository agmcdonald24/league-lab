"""DY-8b (the NFL film, docs/FILM_ROOM.md): the film library's NFL rules, the scanner's source rules and the public
projections. The pure rules and the scan against a stand-in for YouTube need nothing; the Postgres tests run when
``LEAGUE_LAB_FILM_TEST_DSN`` names a disposable scratch database (they drop and recreate the schemas film, prospects
and analytics in it — never point it at a real database)."""

from __future__ import annotations

import functools
import importlib.util
import os
import sys
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest

from league_lab import film as F

ROOT = Path(__file__).resolve().parents[1]


@functools.cache
def _scan():
    spec = importlib.util.spec_from_file_location("film_scan", ROOT / "scripts" / "film_scan.py")
    m = importlib.util.module_from_spec(spec)
    sys.modules["film_scan"] = m
    spec.loader.exec_module(m)
    return m


# ------------------------------------------------------------------------------------------------ coverage words

@pytest.mark.parametrize("title, coverage", [
    ("Jeremiah Smith vs Texas | Every Target", "every_target"),
    ("Jeremiah Smith every catch", "every_catch"),
    ("Jeremiah Smith all receptions", "every_catch"),
    ("Jeremiyah Love every carry", "every_carry"),
    ("James Cook Week 12 every touch", "every_touch"),
    ("Jayden Daniels every dropback", "every_dropback"),
    ("Fernando Mendoza every dropback and rush", "dropbacks_and_runs"),
    ("Arch Manning 2026 vs Ohio State | Every Pass & Run", "passes_and_runs"),
    ("Josh Allen Week 14 Throws & Runs", "passes_and_runs"),
    ("Arch Manning every pass attempt", "every_pass"),     # not every dropback (no sacks, no scrambles)
    ("Brock Bowers every snap", "every_snap"),             # not every dropback, not every target
    ("Josh Allen highlights", "highlights"),
])
def test_coverage_words_are_distinct(title, coverage):
    assert F.hints(title)[2] == coverage
    assert coverage in F.COVERAGES and coverage in F.COVERAGE_WORDS


def test_the_coverage_list_matches_the_sql_checks():
    sql = (ROOT / "scripts" / "hosted_film.sql").read_text()
    for c in F.COVERAGES:
        assert sql.count(f"'{c}'") >= 2, c                  # in review_coverage and review_hint_coverage


# ------------------------------------------------------------------------------------------------ weeks and seasons

def test_week_hints():
    assert F.week_hint("James Cook Week 12 2026 Every Touch") == (12, None)
    assert F.week_hint("James Cook Wk 12") == (12, None)
    assert F.week_hint("James Cook wk12 | every touch") == (12, None)
    assert F.week_hint("Josh Allen Wild Card 2026") == (None, "WC")
    assert F.week_hint("Bills vs Broncos Divisional Round") == (None, "DIV")
    assert F.week_hint("AFC Championship: Josh Allen") == (None, "CON")
    assert F.week_hint("Super Bowl LXI highlights") == (None, "SB")
    assert F.week_hint("Weeks 1-4: week 1 and week 4") == (None, None)  # two weeks: no hint
    assert F.week_hint("Josh Allen 2026 season") == (None, None)


def test_a_week_without_a_year_has_no_season():
    season, scope, _ = F.hints("Ja'Marr Chase vs Steelers Week 7 | Every Target")
    assert season is None and scope == "game"               # never the current season
    assert F.hints("Ja'Marr Chase Wk 7")[0] is None


COOK = F.NflTarget("00-0037248", "James Cook", (), "RB", "BUF")
ALLEN = F.NflTarget("00-0034857", "Josh Allen", (), "QB", "BUF")
CHASE = F.NflTarget("00-0036900", "Ja'Marr Chase", ("JaMarr Chase",), "WR", "CIN")
SMITH = F.Target(2027, "5079720", "Jeremiah Smith", (), "WR", "Ohio State")
SMITH_NFL = F.NflTarget("00-0099999", "Jeremiah Smith", (), "WR", "XYZ")


def _v(title: str, vid: str = "SUT1M56jxsc", **kw) -> F.Video:
    return F.Video(video_id=vid, title=title, **kw)


def test_an_nfl_title_proposes_the_gsis_id_never_links():
    p = F.match(_v("James Cook Week 12 2026 | Every Touch"), [SMITH, COOK, ALLEN])
    assert len(p) == 1 and p[0].gsis_id == COOK.gsis_id and p[0].class_year is None and p[0].athlete_id is None
    assert (p[0].hint_season, p[0].hint_scope, p[0].hint_coverage, p[0].hint_week) == (2026, "game", "every_touch", 12)
    assert p[0].level == "nfl" and p[0].hint_game_id is None   # the game comes from the schedule, not the title
    assert F.match(_v("JaMarr Chase every target"), [CHASE])[0].gsis_id == CHASE.gsis_id
    assert F.match(_v("Texans vs Commanders Highlights | Week 13", "VXcRodg7YOE"), [COOK, ALLEN, CHASE]) == []


def test_the_same_name_across_college_and_nfl_is_said():
    p = F.match(_v("Jeremiah Smith highlights"), [SMITH, SMITH_NFL])
    assert {x.level for x in p} == {"college", "nfl"}
    assert all("same name" in x.matched_on for x in p)


GAMES = [
    F.GameRow(COOK.gsis_id, 2026, 11, "REG", "REG", "2026_11_BUF_MIA", "BUF", "MIA", date(2026, 11, 15)),
    F.GameRow(COOK.gsis_id, 2026, 12, "REG", "REG", "2026_12_BUF_KC", "BUF", "KC", date(2026, 11, 22)),
    F.GameRow(ALLEN.gsis_id, 2026, 14, "REG", "REG", "2026_14_BUF_CIN", "BUF", "CIN", date(2026, 12, 6)),
    F.GameRow(ALLEN.gsis_id, 2025, 18, "REG", "REG", "2025_18_BUF_NYJ", "BUF", "NYJ", date(2026, 1, 4)),
    F.GameRow(ALLEN.gsis_id, 2025, 19, "POST", "WC", "2025_19_DEN_BUF", "BUF", "DEN", date(2026, 1, 11)),
    F.GameRow("00-0037240", 2026, 13, "REG", "REG", "2026_13_DET_GB", "DET", "GB", date(2026, 11, 26)),
    F.GameRow("00-0037240", 2026, 14, "REG", "REG", "2026_14_PHI_DAL", "PHI", "DAL", date(2026, 12, 6)),   # traded
]


def test_a_week_resolves_to_one_played_game():
    g = F.resolve_game(GAMES, COOK.gsis_id, 2026, 12)
    assert g is not None and g.game_id == "2026_12_BUF_KC" and g.opponent == "KC"
    assert F.resolve_game(GAMES, COOK.gsis_id, 2026, 7) is None             # a bye (or he did not play): no game
    assert F.resolve_game(GAMES, COOK.gsis_id, None, 12) is None            # no year in the title: no game
    assert F.resolve_game(GAMES, COOK.gsis_id, 2024, 12) is None            # the wrong season
    assert F.resolve_game(GAMES, "00-0037240", 2026, 14).team == "PHI"      # the team that day, after a trade
    assert F.resolve_game(GAMES, "00-0037240", 2026, 13).team == "DET"
    # January: "Wild Card 2026" is the 2025 season's game; "Week 18 2026" is too (played 4 Jan 2026)
    wc = F.resolve_game(GAMES, ALLEN.gsis_id, 2026, None, "WC")
    assert wc is not None and wc.season == 2025 and wc.game_id == "2025_19_DEN_BUF"
    assert F.resolve_game(GAMES, ALLEN.gsis_id, 2026, 18).game_id == "2025_18_BUF_NYJ"
    assert F.resolve_game(GAMES, ALLEN.gsis_id, 2025, None, "WC").game_id == "2025_19_DEN_BUF"
    twice = GAMES + [F.GameRow(COOK.gsis_id, 2026, 12, "REG", "REG", "2026_12_BUF_XX", "BUF", "XX", date(2026, 11, 23))]
    assert F.resolve_game(twice, COOK.gsis_id, 2026, 12) is None            # ambiguous: no game hint


def test_the_game_fills_the_hints():
    p = F.match(_v("Josh Allen Wild Card 2026 highlights", "wildcard001"), [ALLEN])[0]
    q = F.with_game(p, F.resolve_game(GAMES, ALLEN.gsis_id, p.hint_season, p.hint_week, p.hint_round))
    assert (q.hint_season, q.hint_week, q.hint_game_id, q.hint_team, q.hint_opponent, q.hint_phase, q.hint_game_date) == \
        (2025, 19, "2025_19_DEN_BUF", "BUF", "DEN", "post", date(2026, 1, 11))
    assert F.with_game(p, None) is p


# ------------------------------------------------------------------------------------------------ the scan, no database

NOW = datetime.now(UTC)
UC = {"df": "UC" + "a" * 22, "st": "UC" + "b" * 22, "off": "UC" + "c" * 22, "busy": "UC" + "d" * 22}
UU = {k: "UU" + v[2:] for k, v in UC.items()}
PL = "PL" + "p" * 20


def _item(vid: str, title: str, days_ago: float, channel: str, **status) -> dict:
    return {"id": vid,
            "snippet": {"publishedAt": (NOW - timedelta(days=days_ago)).isoformat().replace("+00:00", "Z"),
                        "channelId": UC[channel], "title": title, "description": "", "channelTitle": channel.upper()},
            "status": {"privacyStatus": "public", "uploadStatus": "processed", "embeddable": True, **status},
            "contentDetails": {"duration": "PT10M"}}


class Tube:
    """channels → uploads playlists by handle; playlistItems → ``size`` a page, the token is the offset; videos → the
    catalogue. ``fail`` maps a resource to the error it raises (``times`` times, then it answers)."""

    def __init__(self, catalogue: list[dict], playlists: dict[str, list[str]], size: int = 50,
                 fail: dict[str, str] | None = None, times: int = 10**6):
        self.catalogue = {c["id"]: c for c in catalogue}
        self.playlists = playlists
        self.size = size
        self.fail = fail or {}
        self.times = times
        self.calls: list[tuple[str, dict]] = []

    def __call__(self, resource: str, params: dict) -> dict:
        self.calls.append((resource, params))
        assert "key" not in params
        for r, msg in self.fail.items():
            if (r == resource or (r == "pageToken" and "pageToken" in params)) and self.times > 0:
                self.times -= 1
                raise _scan().ApiError(msg)
        if resource == "channels":
            h = params.get("forHandle") or params.get("id")
            key = {"@DFCutups": "df", "@Stacked": "st", "@Disabled": "off", "@Busy": "busy"}.get(h)
            if key is None:
                return {"items": []}
            return {"items": [{"id": UC[key], "contentDetails": {"relatedPlaylists": {"uploads": UU[key]}}}]}
        if resource == "playlistItems":
            ids = self.playlists[params["playlistId"]]
            start = int(params.get("pageToken") or 0)
            out = {"items": [{"contentDetails": {"videoId": v, "videoPublishedAt": self.catalogue[v]["snippet"]["publishedAt"]}}
                             for v in ids[start:start + self.size]]}
            if start + self.size < len(ids):
                out["nextPageToken"] = str(start + self.size)
            return out
        if resource == "videos":
            ids = params["id"].split(",")
            assert len(ids) <= 50
            return {"items": [self.catalogue[v] for v in ids if v in self.catalogue]}
        raise AssertionError(resource)


CATALOGUE = [
    _item("_PMMwjYph0I", "Jeremiah Smith vs Texas 2026 | Every Target", 1, "df"),
    _item("MhacadRYgpQ", "Arch Manning 2026 Season Highlights", 2, "df"),
    _item("SUT1M56jxsc", "James Cook Week 12 2026 | Every Touch", 1, "st"),
    _item("o0asGzaUTO8", "Josh Allen Week 14 2026 Throws & Runs", 1, "st"),
    _item("-dcfUqQi-D4", "Ja'Marr Chase vs Steelers Week 7 | Every Target", 2, "st"),
    _item("VXcRodg7YOE", "Texans vs Commanders Highlights | Week 13", 2, "st"),
    _item("wildcard001", "Josh Allen Wild Card 2026 Highlights", 3, "st"),
    _item("cookweek7xx", "James Cook Week 7 2026 Highlights", 3, "st"),
    _item("smithnfl001", "Jeremiah Smith vs Texas 2026 breakdown", 3, "st"),
    _item("9wAEawnMg_c", "Jameson Williams Week 14 2026 Every Touch", 1, "st"),
    _item("disabled001", "James Cook Week 11 2026", 1, "off"),
    _item("unlistedpin", "Arch Manning highlights (unlisted)", 9, "df", privacyStatus="unlisted"),
]
PLAYLISTS = {
    UU["df"]: ["_PMMwjYph0I", "MhacadRYgpQ"],
    UU["st"]: ["SUT1M56jxsc", "o0asGzaUTO8", "-dcfUqQi-D4", "VXcRodg7YOE", "wildcard001", "cookweek7xx", "smithnfl001",
               "9wAEawnMg_c"],
    UU["off"]: ["disabled001"],
    PL: ["_PMMwjYph0I", "SUT1M56jxsc"],
}


def test_the_level_decides_which_targets_a_source_is_matched_against():
    S = _scan()
    vids = [F.video_from_api(c) for c in CATALOGUE]
    college = S.proposals_for(vids, S.targets_for("college", [SMITH], [COOK]), [])
    nfl = S.proposals_for(vids, S.targets_for("nfl", [SMITH], [COOK]), [])
    both = S.proposals_for(vids, S.targets_for("both", [SMITH], [COOK]), [])
    assert {p.level for p in college} == {"college"} and {p.level for p in nfl} == {"nfl"}
    assert len(both) == len(college) + len(nfl)
    # a hidden video or channel proposes nothing
    hid = S.proposals_for(vids, [SMITH, COOK], [], hidden_videos={"disabled001"}, hidden_channels={UC["st"]})
    assert {p.video_id for p in hid} == {"_PMMwjYph0I"}


def _src(ref: str, **kw):
    return _scan().Source(None, ref, None, None, None, None, **kw)


def test_a_transient_failure_is_retried_and_a_quota_stops_the_run():
    S = _scan()
    slept: list[float] = []
    yt = S.YouTube("unused", http=Tube(CATALOGUE, PLAYLISTS, fail={"videos": "videos: HTTP 503"}, times=1), sleep=slept.append)
    st = S.run(None, yt, pages=1, backfill_since=None, dry_run=True, sources=[_src("@Stacked")], targets=[],
               nfl_targets=[COOK], log=lambda *_: None)
    assert st["sources_ok"] == 1 and len(slept) == 1 and S.failed_line(st) is None
    tube = Tube(CATALOGUE, PLAYLISTS, fail={"playlistItems": "playlistItems: HTTP 403 quotaExceeded"})
    lines: list[str] = []
    st = S.run(None, S.YouTube("unused", http=tube), pages=1, backfill_since=None, dry_run=True,
               sources=[_src("@DFCutups"), _src("@Stacked")], targets=[SMITH], nfl_targets=[], log=lines.append)
    assert st["sources_failed"] == 2 and st["stopped"] and st["sources_ok"] == 0
    assert [c[0] for c in tube.calls] == ["channels", "playlistItems"]      # nothing after the quota error
    assert S.failed_line(st).startswith("film: FAILED 2 source(s) not read")


def test_an_invalid_saved_page_reads_the_window_again():
    S = _scan()
    tube = Tube(CATALOGUE, PLAYLISTS, fail={"pageToken": "playlistItems: HTTP 400 invalidPageToken"}, times=1)
    lines: list[str] = []
    src = _src("@Stacked", cursor_token="6", cursor_since=NOW - timedelta(days=30),
               cursor_started=NOW - timedelta(days=1))
    src.playlist_id = UU["st"]
    st = S.run(None, S.YouTube("unused", http=tube), pages=1, backfill_since=None, dry_run=True, sources=[src],
               targets=[], nfl_targets=[COOK], log=lines.append)
    assert st["sources_ok"] == 1 and any("no longer valid" in x for x in lines)


def test_a_failed_dry_run_exits_nonzero_with_a_failed_line(monkeypatch, capsys):
    S = _scan()
    import httpx

    class R:
        status_code = 404

        def json(self):
            return {"error": {"errors": [{"reason": "playlistNotFound"}]}}

    monkeypatch.setenv(S.KEY_ENV, "SECRET123")
    monkeypatch.setattr(httpx, "get", lambda *a, **k: R())
    assert S.main(["--dry-run", "--source", PL, "--name", "Jeremiah Smith"]) == 1
    out = capsys.readouterr().out
    assert "film: FAILED 1 source(s) not read" in out and "SECRET123" not in out


def test_cleanup_only_needs_no_key(monkeypatch, capsys):
    S = _scan()
    monkeypatch.delenv(S.KEY_ENV, raising=False)
    monkeypatch.delenv("LEAGUE_LAB_HOSTED_ADMIN_URL", raising=False)
    monkeypatch.setattr(S, "dsn_from_env", lambda: None)
    assert S.main(["--cleanup-only"]) == 2                                    # no database named: says so
    assert "no connection string" in capsys.readouterr().err


def test_the_sync_runs_the_cleanup_when_the_scan_is_off():
    sh = (ROOT / "scripts" / "sync_to_hosted.sh").read_text()
    film = sh[sh.index("# ---- DY-8 (Iteration 39)"):sh.index("# ---- end DY-8\n")]
    assert "film_scan.py --cleanup-only" in film and "film_cleanup=1" in film


# ------------------------------------------------------------------------------------------------ against Postgres

DSN = os.environ.get("LEAGUE_LAB_FILM_TEST_DSN")
pg = pytest.mark.skipif(not DSN, reason="LEAGUE_LAB_FILM_TEST_DSN names no scratch database")

ANALYTICS_SQL = """
create schema analytics;
create table analytics.dim_player (gsis_id text primary key, player_name text, position text, latest_team text);
create table analytics.dim_game (game_id text primary key, season int, week int, season_type text, game_type text,
                                 game_date date, home_team text, away_team text);
create table analytics.fct_player_game (gsis_id text, game_id text, season int, season_type text, week int, team text,
                                        opponent_team text, game_date date, player_name text, position text);
insert into analytics.dim_player values
  ('00-0037248', 'James Cook', 'RB', 'BUF'), ('00-0034857', 'Josh Allen', 'QB', 'BUF'),
  ('00-0036900', 'Ja''Marr Chase', 'WR', 'CIN'), ('00-0037240', 'Jameson Williams', 'WR', 'PHI'),
  ('00-0035000', 'Josh Allen', 'OLB', 'JAX');
"""
PLAYER_GAMES = [  # gsis, game, season, type, game_type, week, team, opp, date, pos
    ("00-0037248", "2026_11_BUF_MIA", 2026, "REG", "REG", 11, "BUF", "MIA", "2026-11-15", "RB"),
    ("00-0037248", "2026_12_BUF_KC", 2026, "REG", "REG", 12, "BUF", "KC", "2026-11-22", "RB"),
    ("00-0034857", "2026_14_BUF_CIN", 2026, "REG", "REG", 14, "BUF", "CIN", "2026-12-06", "QB"),
    ("00-0034857", "2025_19_DEN_BUF", 2025, "POST", "WC", 19, "BUF", "DEN", "2026-01-11", "QB"),
    ("00-0036900", "2025_07_CIN_PIT", 2025, "REG", "REG", 7, "CIN", "PIT", "2025-10-16", "WR"),
    ("00-0037240", "2026_13_DET_GB", 2026, "REG", "REG", 13, "DET", "GB", "2026-11-26", "WR"),
    ("00-0037240", "2026_14_PHI_DAL", 2026, "REG", "REG", 14, "PHI", "DAL", "2026-12-06", "WR"),
    ("00-0035000", "2026_14_JAX_TEN", 2026, "REG", "REG", 14, "JAX", "TEN", "2026-12-06", "OLB"),
]


@pytest.fixture(autouse=True, scope="module")
def _drop_the_stand_ins():
    """The analytics stand-ins go when the module is done (other tests share the scratch database)."""
    yield
    if DSN:
        import psycopg
        with psycopg.connect(DSN, autocommit=True) as c:
            c.execute("drop schema if exists analytics cascade")


def _board(c, cy: int, aid: str, name: str, *, rank: int | None = None, hidden: bool = False, pin: str | None = None):
    c.execute("insert into prospects.board (class_year, athlete_id, first_name, last_name, name, position, school, year, "
              "year_word, eligible, season, seed_rank, seed_pos_rank, our_rank, hidden, highlight_url) "
              "values (%s, %s, 'x', 'y', %s, 'WR', 'S', 3, 'JR', 'yes', %s, 1, 1, %s, %s, %s)",
              (cy, aid, name, cy - 1, rank, hidden, pin))


def _consensus(c, key: str, fmt: str, rank: int, aid: str | None, status: str = "auto", snap: str = "2026-12-15"):
    c.execute("insert into prospects.consensus_rankings (draft_year, player_key, snapshot_date, ranking_format, "
              "methodology_version, consensus_rank, consensus_score, source_count, available_source_count) "
              "values (2027, %s, %s, %s, 'v1', %s, %s, 3, 3)", (key, snap, fmt, rank, rank))
    c.execute("insert into prospects.ranking_identity (draft_year, player_key, player_name, position, athlete_id, status) "
              "values (2027, %s, %s, 'WR', %s, %s) on conflict do nothing", (key, key, aid, status))


def _reset():
    """Fresh schemas: the board, the rankings, the film SQL applied twice, analytics stand-ins, the sources."""
    import psycopg
    with psycopg.connect(DSN, autocommit=True) as c:
        c.execute("do $$ begin if not exists (select 1 from pg_roles where rolname = 'league_lab_app') then "
                  "create role league_lab_app; end if; end $$")
        c.execute("drop schema if exists film cascade; drop schema if exists prospects cascade; "
                  "drop schema if exists analytics cascade")
        c.execute((ROOT / "scripts" / "hosted_prospects.sql").read_text())
        c.execute((ROOT / "scripts" / "hosted_prospect_rankings.sql").read_text())
        for _ in range(2):                                                   # replayable
            c.execute((ROOT / "scripts" / "hosted_film.sql").read_text())
        c.execute(ANALYTICS_SQL)
        for g in PLAYER_GAMES:
            c.execute("insert into analytics.fct_player_game values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                      (g[0], g[1], g[2], g[3], g[5], g[6], g[7], g[8], None, g[9]))
            c.execute("insert into analytics.dim_game values (%s, %s, %s, %s, %s, %s, %s, %s) on conflict do nothing",
                      (g[1], g[2], g[5], g[3], g[4], g[8], g[6], g[7]))
        _board(c, 2027, "5079720", "Jeremiah Smith")
        _board(c, 2027, "1234567", "Arch Manning", pin="https://www.youtube.com/watch?v=MhacadRYgpQ")
        _board(c, 2027, "7654321", "Pin Unlisted", pin="https://youtu.be/unlistedpin")
        _consensus(c, "archmanning|QB", "1qb", 3, "1234567")
        c.execute("insert into film.target (class_year, athlete_id) values (2027, '5079720')")
        c.execute("insert into film.nfl_target (gsis_id) values ('00-0036900')")   # Chase: no 2026 game, kept by hand
        c.execute("insert into film.source (ref, label, level) values ('@DFCutups', 'DF Cutups', 'college'), "
                  "('@Stacked', 'STACKED', 'nfl'), (%s, 'Curated', 'both')", (PL,))
        c.execute("insert into film.source (ref, label, level, enabled) values ('@Disabled', 'Off', 'both', false)")


def _run(tube: Tube, **kw) -> dict:
    import psycopg
    S = _scan()
    with psycopg.connect(DSN) as conn:
        return S.run(conn, S.YouTube("unused", http=tube), pages=kw.pop("pages", 3), backfill_since=None,
                     dry_run=False, log=lambda *_: None, **kw)


def _q(sql: str, *params):
    import psycopg
    with psycopg.connect(DSN, autocommit=True) as c:
        cur = c.execute(sql, params or None)
        return cur.fetchall() if cur.description is not None else []


@pg
def test_pg_college_targets_union_the_consensus_with_a_fallback():
    import psycopg
    S = _scan()
    _reset()
    with psycopg.connect(DSN, autocommit=True) as c:
        _board(c, 2027, "2222222", "Superflex Only")
        _board(c, 2027, "3333333", "Twice Linked")
        _board(c, 2027, "4444444", "Hidden Ranked", hidden=True)
        _board(c, 2027, "5555555", "Hand Ranked", rank=1)
        _board(c, 2027, "6666666", "Unresolved")
        _board(c, 2027, "7777777", "Old Snapshot")
        _board(c, 2027, "8888888", "Rank Sixty")
        _board(c, 2026, "9999990", "Last Class Target")
        c.execute("insert into film.target (class_year, athlete_id) values (2026, '9999990')")
        _consensus(c, "sfonly|WR", "superflex", 10, "2222222", "confirmed")
        _consensus(c, "dupa|WR", "1qb", 4, "3333333")
        _consensus(c, "dupb|WR", "superflex", 5, "3333333")
        _consensus(c, "hidden|WR", "1qb", 5, "4444444")
        _consensus(c, "unres|WR", "1qb", 6, "6666666", "ambiguous")
        _consensus(c, "old|WR", "1qb", 1, "7777777", snap="2026-11-01")
        _consensus(c, "sixty|WR", "1qb", 60, "8888888")
        with psycopg.connect(DSN) as conn:
            got = {(t.class_year, t.athlete_id) for t in S.load_targets(conn)}
        assert got == {(2027, "5079720"), (2027, "1234567"), (2027, "2222222"), (2027, "5555555"), (2026, "9999990")}
        c.execute("drop table prospects.consensus_rankings cascade; drop table prospects.ranking_identity cascade")
        with psycopg.connect(DSN) as conn:
            got = {(t.class_year, t.athlete_id) for t in S.load_targets(conn)}
        assert got == {(2027, "5079720"), (2027, "5555555"), (2026, "9999990")}   # without the rankings tables


@pg
def test_pg_scan_levels_games_decisions_and_projections():
    import psycopg
    S = _scan()
    _reset()
    tube = Tube(CATALOGUE, PLAYLISTS)
    for _ in range(2):                                                       # replayed: nothing proposed twice
        st = _run(tube)
        assert S.failed_line(st) is None
    rows = _q("select video_id, coalesce(athlete_id, gsis_id), hint_season, hint_week, hint_game_id, hint_team, "
              "hint_opponent, hint_phase from film.review order by 1, 2")
    assert rows == [
        ("-dcfUqQi-D4", "00-0036900", None, 7, None, None, None, None),       # Week 7, no year: no season, no game
        ("9wAEawnMg_c", "00-0037240", 2026, 14, "2026_14_PHI_DAL", "PHI", "DAL", "regular"),   # traded: PHI that week
        ("MhacadRYgpQ", "1234567", 2026, None, None, None, None, None),       # a consensus target
        ("SUT1M56jxsc", "00-0037248", 2026, 12, "2026_12_BUF_KC", "BUF", "KC", "regular"),
        ("_PMMwjYph0I", "5079720", 2026, None, None, None, None, None),
        ("cookweek7xx", "00-0037248", 2026, 7, None, None, None, None),       # no game that week
        ("o0asGzaUTO8", "00-0034857", 2026, 14, "2026_14_BUF_CIN", "BUF", "CIN", "regular"),
        ("wildcard001", "00-0034857", 2025, 19, "2025_19_DEN_BUF", "BUF", "DEN", "post"),      # January: 2025 season
    ]
    # levels: the NFL channel's college title and the generic recap propose nothing; the disabled source is never read
    assert not _q("select 1 from film.review where video_id in ('smithnfl001', 'VXcRodg7YOE', 'disabled001')")
    assert not [c for c in tube.calls if c[0] == "playlistItems" and c[1]["playlistId"] == UU["off"]]
    # memberships: the playlist adds a source, never the uploader
    assert _q("select video_id, count(*) from film.video_source where video_id in ('_PMMwjYph0I', 'SUT1M56jxsc') "
              "group by 1 order by 1") == [("SUT1M56jxsc", 2), ("_PMMwjYph0I", 2)]
    assert _q("select channel_id from film.video_cache where video_id = 'SUT1M56jxsc'") == [(UC["st"],)]
    assert _q("select name, team from film.nfl_player where gsis_id = '00-0037240'") == [("Jameson Williams", "PHI")]
    assert not _q("select 1 from film.nfl_player where gsis_id = '00-0035000'")   # the linebacker is no target
    states = dict(_q("select video_id, state from film.inbox where level = 'nfl'"))
    assert states["-dcfUqQi-D4"] == "ambiguous" and states["SUT1M56jxsc"] == "pending"
    assert states["cookweek7xx"] == "ambiguous"

    with psycopg.connect(DSN, autocommit=True) as c:
        q = lambda s, *p: c.execute(s, p).fetchall()  # noqa: E731
        pub = "select count(*) from film.published_nfl"
        assert q(pub)[0][0] == 0 and q("select count(*) from film.published_prospect")[0][0] == 0   # pending: never
        # one decision approves Cook's week 12 with the scan's game
        c.execute("update film.inbox set decision = 'approved' where video_id = 'SUT1M56jxsc'")
        assert q("select gsis_id, name, team, season, phase, week, game_id, game_date, opponent, scope, coverage, "
                 "coverage_verified, embed, channel_id from film.published_nfl") == [
            ("00-0037248", "James Cook", "BUF", 2026, "regular", 12, "2026_12_BUF_KC", date(2026, 11, 22), "KC", "game",
             "every_touch", False, True, UC["st"])]
        assert q("select reviewer is not null, reviewed_at is not null from film.review where video_id = 'SUT1M56jxsc'") \
            == [(True, True)]
        # a game row with no game cannot be approved
        with pytest.raises(psycopg.errors.CheckViolation):
            c.execute("update film.inbox set decision = 'approved', coverage = 'highlights' where video_id = 'cookweek7xx'")
        # verified, then the coverage changes: the flag goes back to false
        c.execute("update film.inbox set coverage_verified = true where video_id = 'SUT1M56jxsc'")
        assert q("select coverage_verified from film.review where video_id = 'SUT1M56jxsc'") == [(True,)]
        c.execute("update film.inbox set coverage = 'highlights' where video_id = 'SUT1M56jxsc'")
        assert q("select coverage, coverage_verified from film.review where video_id = 'SUT1M56jxsc'") == [("highlights", False)]
        # markers carry the game; a marker past the end is not published
        rid = q("select review_id from film.review where video_id = 'SUT1M56jxsc'")[0][0]
        c.execute("insert into film.marker (review_id, start_s, label, game_id) values (%s, 218, 'TD run', '2026_12_BUF_KC'), "
                  "(%s, 9999, 'past the end', null)", (rid, rid))
        assert q("select markers from film.published_nfl") == [([{"start_s": 218, "label": "TD run", "game_id": "2026_12_BUF_KC"}],)]
        # the editor corrects Chase's proposal to Allen; reject the bye week; the proposal itself never changes
        c.execute("update film.inbox set gsis_id = '00-0034857' where video_id = '-dcfUqQi-D4'")
        c.execute("update film.inbox set decision = 'rejected' where video_id = 'cookweek7xx'")
        with pytest.raises(psycopg.errors.RaiseException):
            c.execute("update film.review set proposed_gsis_id = '00-0034857' where video_id = '-dcfUqQi-D4'")
    _run(tube)                                                                # a rescan loses no decision
    assert _q("select proposed_gsis_id, gsis_id from film.review where video_id = '-dcfUqQi-D4'") == \
        [("00-0036900", "00-0034857")]                                       # the corrected proposal does not come back
    assert _q("select decision from film.review where video_id = 'cookweek7xx'") == [("rejected",)]
    assert _q("select decision, coverage from film.review where video_id = 'SUT1M56jxsc'") == [("approved", "highlights")]
    assert _q("select count(*) from film.review")[0][0] == 8

    with psycopg.connect(DSN, autocommit=True) as c:
        q = lambda s, *p: c.execute(s, p).fetchall()  # noqa: E731
        # hide the channel from the inbox: every view drops it at once, the inbox says blocked; then show it again
        c.execute("update film.inbox set channel_hidden = true, reason = 'asked to' where video_id = 'SUT1M56jxsc'")
        assert q("select kind, ref from film.suppress where reviewer is distinct from 'owner'") == [("channel", UC["st"])]
        assert q("select count(*) from film.published_nfl")[0][0] == 0
        assert {s for (s,) in q("select distinct state from film.inbox where channel_id = %s", UC["st"])} == {"blocked"}
        c.execute("update film.inbox set channel_hidden = false where video_id = 'SUT1M56jxsc'")
        assert q("select count(*) from film.published_nfl")[0][0] == 1
        c.execute("insert into film.suppress (kind, ref) values ('video', 'SUT1M56jxsc')")
        assert q("select count(*) from film.published_nfl")[0][0] == 0
        c.execute("delete from film.suppress")
        # unlisted or expired: off the public views, broken in the inbox
        c.execute("update film.video_cache set privacy = 'unlisted' where video_id = 'SUT1M56jxsc'")
        assert q("select count(*) from film.published_nfl")[0][0] == 0
        assert q("select state, playback from film.inbox where video_id = 'SUT1M56jxsc'") == [("broken", "link only")]
        c.execute("update film.video_cache set privacy = 'public' where video_id = 'SUT1M56jxsc'")
        # the pins: hydrated every run with the uploader; an unlisted pin is not credited; an edited pin waits
        assert q("select athlete_id, video_id, channel_id, title, embed from film.published_pin") == [
            ("1234567", "MhacadRYgpQ", UC["df"], "Arch Manning 2026 Season Highlights", True)]
        assert q("select athlete_id, ok, words from film.pin_check order by 1") == [
            ("1234567", True, None), ("7654321", False, "unlisted")]
        c.execute("update prospects.board set highlight_url = 'https://youtu.be/_PMMwjYph0I' where athlete_id = '1234567'")
        assert q("select count(*) from film.published_pin")[0][0] == 0
        # the app role reads the three published views and nothing else in film
        c.execute("set role league_lab_app")
        for rel in ("film.published_prospect", "film.published_nfl", "film.published_pin"):
            q(f"select * from {rel}")
        for rel in ("film.inbox", "film.review", "film.video_cache", "film.suppress", "film.nfl_player", "film.source",
                    "film.playable_video", "film.video_source", "film.nfl_target"):
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                c.execute(f"select 1 from {rel}")
        c.execute("reset role")


@pg
def test_pg_capped_window_cursor_failures_and_the_nightly_without_analytics(monkeypatch, capsys):
    import psycopg
    S = _scan()
    _reset()
    busy = [_item(f"busy{i:07d}", f"James Cook Week {i} 2026", 0.1 * i, "busy") for i in range(1, 8)]
    lists = {**PLAYLISTS, UU["busy"]: [b["id"] for b in busy]}
    old = NOW - timedelta(days=20)
    _q("update film.source set enabled = false")
    _q("insert into film.source (ref, level, last_success_at) values ('@Busy', 'nfl', %s), ('@Nobody', 'both', null)", old)
    tube = Tube(CATALOGUE + busy, lists, size=2)
    st = _run(tube)                                                           # 3 pages of 2: 6 of 7, not covered
    assert st["sources_failed"] == 1 and "Nobody" in S.failed_line(st)        # a failed source says so
    assert _q("select last_error is not null from film.source where ref = '@Nobody'") == [(True,)]
    (ls, tok, since, started), = _q("select last_success_at, cursor_token, cursor_since, cursor_started "
                                    "from film.source where ref = '@Busy'")
    assert ls == old and tok == "6" and since == old - F.WINDOW_OVERLAP and started is not None   # nothing advanced
    assert _q("select count(*) from film.video_cache where video_id like 'busy%'")[0][0] == 6
    st = _run(tube)                                                           # carries on from the cursor
    assert _q("select last_success_at = %s, cursor_token from film.source where ref = '@Busy'", started) == [(True, None)]
    assert _q("select count(*) from film.video_cache where video_id like 'busy%'")[0][0] == 7
    assert _q("select count(*) from film.review where video_id like 'busy%'")[0][0] == 7   # once each

    # the nightly dropped analytics (and a restore is pending): the views keep working, the scan names NFL targets
    # from its own copy, and the published film stays
    _q("update film.inbox set decision = 'approved', scope = 'season', coverage = 'highlights' "
       "where video_id = 'busy0000001'")
    _q("drop schema analytics cascade")
    assert _q("select count(*) from film.published_nfl")[0][0] == 1
    with psycopg.connect(DSN) as conn:
        assert [t.gsis_id for t in S.load_nfl_targets(conn, write=True)] == ["00-0036900"]
    _q("delete from film.source where ref = '@Nobody'")
    assert S.failed_line(_run(tube)) is None

    # the cleanup runs with no key: an expired upload goes with its pending rows; the approved stays as broken
    _q("update film.video_cache set expires_at = now() - interval '1 day' where video_id like 'busy%'")
    monkeypatch.delenv(S.KEY_ENV, raising=False)
    assert S.main(["--cleanup-only", "--dsn", DSN]) == 0
    assert "film: cleanup: 7 expired" in capsys.readouterr().out
    assert _q("select video_id, decision from film.review where video_id like 'busy%'") == [("busy0000001", "approved")]
    assert _q("select state from film.inbox where video_id = 'busy0000001'") == [("broken",)]
    assert not _q("select 1 from film.video_source where video_id like 'busy%'")
    assert _q("select count(*) from film.published_nfl")[0][0] == 0


BLOCKED = ("UC79C8nkueqM5vUmjnQdKhmQ", "UCYVj7kCSQ5iogXUGoVV5uqA", "UCTUY0FxJ_mKN_qyl_c-Bvlg")


@pg
def test_the_owners_blocked_channels_are_hidden_and_never_scanned():
    """scripts/hosted_film.sql's list: a published clip of a blocked channel goes, its source stops, others stay."""
    import psycopg
    _reset()
    with psycopg.connect(DSN, autocommit=True) as c:
        c.execute("delete from film.suppress")                               # as production stood before the list
        for i, ch in enumerate((*BLOCKED, UC["st"])):
            c.execute("insert into film.video_cache (video_id, channel_id, title, privacy, available, checked_at, "
                      "expires_at) values (%s, %s, 'a clip', 'public', true, now(), now() + interval '30 days')",
                      (f"blockedvid{i}", ch))
        c.execute("insert into film.source (ref, level, channel_id) values (%s, 'nfl', null), ('@blockedone', 'nfl', %s)",
                  BLOCKED[:2])
        playable = "select channel_id from film.playable_video where video_id like 'blockedvid%'"
        assert len(c.execute(playable).fetchall()) == 4
        others = c.execute("select count(*) from film.source where enabled").fetchone()[0] - 2
        for _ in range(2):
            c.execute((ROOT / "scripts" / "hosted_film.sql").read_text())
        assert c.execute(playable).fetchall() == [(UC["st"],)]
        assert c.execute("select count(*) from film.source where not enabled and (ref = any(%s) or channel_id = any(%s))",
                         (list(BLOCKED), list(BLOCKED))).fetchone()[0] == 2
        assert c.execute("select count(*) from film.source where enabled").fetchone()[0] == others
        hidden = {r for (r,) in c.execute("select ref from film.suppress where kind = 'channel'").fetchall()}
        assert hidden == set(BLOCKED)
