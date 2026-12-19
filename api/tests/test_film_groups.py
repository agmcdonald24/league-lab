"""Round 3 (docs/FILM_ROOM.md § "Round 3 contract"): ``GET /api/film/groups`` (league_lab_api/film_groups.py), the
filters shared with ``GET /api/film``, the league scopes and the facets' 2027 fix — the grouping runs in SQL, so most of
these run the real statements on a disposable Postgres database (``LEAGUE_LAB_FILM_TEST_DB``, default the local
``r3_api``; skipped when it cannot be reached). The schemas ``film``, ``prospects`` and ``analytics`` there are dropped
and rebuilt for every test with a handful of rows shaped like the published views. No network."""

from __future__ import annotations

import os
from datetime import UTC, date, datetime, timedelta

import pandas as pd
import psycopg
import pytest

from league_lab_api import db, ratelimit, research
from league_lab_api import film_api as FA
from league_lab_api import film_groups as FG
from league_lab_api import film_items as FI
from league_lab_api import prospects as PR

DSN = os.environ.get("LEAGUE_LAB_FILM_TEST_DB", "postgresql://postgres@127.0.0.1:55432/r3_api")


def _reachable() -> bool:
    try:
        with psycopg.connect(DSN, connect_timeout=3) as c:
            c.execute("select 1")
        return True
    except Exception:  # noqa: BLE001
        return False


REAL = _reachable()
needs_pg = pytest.mark.skipif(not REAL, reason=f"no disposable Postgres at {DSN}")

CC = "UC_hzY5r_WT4C5gi0Tl2u0yg"                 # Curtain Call Replays (priority 10)
NBC = "UC" + "n" * 22
STK = "UC" + "s" * 22
OTH = "UC" + "o" * 22
PURDY, COOK, STAR, OTHER_QB = "00-0037834", "00-0037248", "00-0036963", "00-0031111"
P15 = "2026_15_SF_LAC"

SCHEMA = """
drop schema if exists film cascade; drop schema if exists prospects cascade; drop schema if exists analytics cascade;
create schema film; create schema prospects; create schema analytics;
create table film.published_nfl (gsis_id text, name text, position text, team text, season int, phase text, week int,
  game_id text, game_date date, opponent text, review_id bigint, video_id text, scope text, coverage text,
  coverage_verified boolean, featured_priority int, title text, channel_title text, channel_id text,
  published_at timestamptz, duration_s int, embed boolean, markers jsonb default '[]'::jsonb);
create table film.published_prospect (class_year int, athlete_id text, review_id bigint, video_id text, season int,
  phase text, opponent text, game_id text, scope text, coverage text, coverage_verified boolean, featured_priority int,
  title text, channel_title text, channel_id text, published_at timestamptz, duration_s int, embed boolean,
  markers jsonb default '[]'::jsonb, week int);
create table prospects.board (class_year int, athlete_id text, name text, position text, school text,
  hidden boolean default false, sleeper_id text);
create table analytics.fct_player_game (gsis_id text, game_id text, season int, season_type text, week int,
  game_date date, position text, played boolean, snaps_known boolean, offense_snap_pct float8, completions int,
  attempts int, passing_yards int, passing_tds int, passing_interceptions int, carries int, rushing_yards int,
  rushing_tds int, targets int, receptions int, receiving_yards int, receiving_tds int, team_targets int,
  points_current_scoring float8);
create table analytics.mart_player_expected_points (gsis_id text, game_id text, points_expected float8);
create table analytics.player_id_map (gsis_id text, sleeper_id text);
"""
ROUND3 = """
alter table film.published_nfl add column source_priority int, add column playback text, add column angle text,
  add column tags text[];
alter table film.published_prospect add column source_priority int, add column playback text, add column angle text,
  add column tags text[];
"""
T0 = datetime(2026, 12, 16, 12, tzinfo=UTC)


def _nfl(vid, gsis, name, pos, team, week, game_id, chan, chan_id, *, season=2026, scope="game", coverage="highlights",
         opp="LAC", prio=50, playback="untested", embed=True, age_h=0, angle=None, tags=None, phase="regular"):
    return dict(gsis_id=gsis, name=name, position=pos, team=team, season=season, phase=phase, week=week,
                game_id=game_id, game_date=date(2026, 12, 14) if game_id else None, opponent=opp, review_id=None,
                video_id=vid, scope=scope, coverage=coverage, coverage_verified=False, featured_priority=None,
                title=f"{name} {vid}", channel_title=chan, channel_id=chan_id, published_at=T0 - timedelta(hours=age_h),
                duration_s=600, embed=embed, source_priority=prio, playback=playback, angle=angle, tags=tags)


NFL_ROWS = [
    # Purdy, week 15 at the Chargers: four uploads of the one game (NBC's WjMnL5Cl3Wc among them)
    _nfl("WjMnL5Cl3Wc", PURDY, "Brock Purdy", "QB", "SF", 15, P15, "NBC Sports", NBC, coverage="every_pass", age_h=1),
    _nfl("ccPurdy1500", PURDY, "Brock Purdy", "QB", "SF", 15, P15, "Curtain Call Replays", CC, prio=10, age_h=5),
    _nfl("stkPurdy150", PURDY, "Brock Purdy", "QB", "SF", 15, P15, "STACKED", STK, playback="restricted", embed=False),
    _nfl("othPurdy150", PURDY, "Brock Purdy", "QB", "SF", 15, P15, "Other", OTH, age_h=2),
    # a second QB in week 15 whose name sorts first: Purdy is the second group on the page
    _nfl("aaQb1500000", OTHER_QB, "Aaron Arm", "QB", "NYJ", 15, "2026_15_NYJ_MIA", "Other", OTH, opp="MIA"),
    # a restricted Curtain Call upload: the playable one leads
    _nfl("ccStar14000", STAR, "Star Receiver", "WR", "DET", 14, "2026_14_DET_CHI", "Curtain Call Replays", CC, prio=10,
         playback="restricted", embed=False, opp="CHI"),
    _nfl("stkStar1400", STAR, "Star Receiver", "WR", "DET", 14, "2026_14_DET_CHI", "STACKED", STK, opp="CHI",
         coverage="every_target", angle="all22", tags=["qb_concepts"]),
    # Cook: weeks 12 and 10, an unresolved weekly upload (no game) and his 2026 season reel
    _nfl("SUT1M56jxsc", COOK, "James Cook", "RB", "BUF", 12, "2026_12_BUF_KC", "Curtain Call Replays", CC, prio=10, opp="KC"),
    _nfl("cookWk10000", COOK, "James Cook", "RB", "BUF", 10, "2026_10_BUF_MIA", "Other", OTH, opp="MIA"),
    _nfl("cookNoGame0", COOK, "James Cook", "RB", "BUF", None, None, "Other", OTH, opp=None),
    _nfl("cookReel026", COOK, "James Cook", "RB", "BUF", None, None, "Other", OTH, scope="season", opp=None),
    # the 2027 rows: a reel titled with next year, and a January title read as 2027 on a 2026 game
    _nfl("next2027rel", COOK, "James Cook", "RB", "BUF", None, None, "Other", OTH, season=2027, scope="multi_game",
         opp=None),
    _nfl("jan2027wk18", STAR, "Star Receiver", "WR", "DET", 18, "2026_18_DET_GB", "Other", OTH, season=2027, opp="GB"),
]

BOARD = [dict(class_year=2027, athlete_id="5079720", name="Jeremiah Smith", position="WR", school="Ohio State"),
         dict(class_year=2027, athlete_id="5220473", name="Jackson Gutierrez", position="QB", school="Texas Tech")]
BOARD += [dict(class_year=2027, athlete_id=f"90000{i:02d}", name=f"Filler {i:02d}", position="RB", school="Georgia")
          for i in range(30)]


def _col(vid, cy, aid, season, opp, game_id, scope="game", age_h=0, prio=50):
    return dict(class_year=cy, athlete_id=aid, review_id=None, video_id=vid, season=season, phase="regular",
                opponent=opp, game_id=game_id, scope=scope, coverage="highlights", coverage_verified=False,
                featured_priority=None, title=f"tape {vid}", channel_title="College Tape", channel_id=OTH,
                published_at=T0 - timedelta(hours=age_h), duration_s=300, embed=True, week=None,
                source_priority=prio, playback="untested", angle=None, tags=None)


COLLEGE_ROWS = [_col(f"fill{i:07d}", 2027, f"90000{i:02d}", 2026, "Michigan", f"cfb_2026_{i:02d}", age_h=i)
                for i in range(30)]
COLLEGE_ROWS += [
    _col("smithTexas1", 2027, "5079720", 2025, "Texas", "cfb_2025_osu_tex", age_h=900),
    _col("smithTxSt01", 2027, "5079720", 2025, "Texas State", "cfb_2025_osu_txst", age_h=1000),
    _col("smithReel25", 2027, "5079720", 2025, None, None, scope="season", age_h=1100),
]


def _insert(c, table: str, rows: list[dict], cols: list[str]):
    sql = f"insert into {table} ({', '.join(cols)}) values ({', '.join(['%s'] * len(cols))})"
    for r in rows:
        c.execute(sql, [psycopg.types.json.Jsonb(r[k]) if k == "markers" else r.get(k) for k in cols])


NFL_BASE_COLS = ["gsis_id", "name", "position", "team", "season", "phase", "week", "game_id", "game_date", "opponent",
                 "review_id", "video_id", "scope", "coverage", "coverage_verified", "featured_priority", "title",
                 "channel_title", "channel_id", "published_at", "duration_s", "embed"]
COL_BASE_COLS = ["class_year", "athlete_id", "review_id", "video_id", "season", "phase", "opponent", "game_id", "scope",
                 "coverage", "coverage_verified", "featured_priority", "title", "channel_title", "channel_id",
                 "published_at", "duration_s", "embed", "week"]
R3 = ["source_priority", "playback", "angle", "tags"]


def build(round3: bool = True, games: list[dict] | None = None, expected: list[dict] | None = None):
    with psycopg.connect(DSN, autocommit=True) as c:
        c.execute(SCHEMA)
        if round3:
            c.execute(ROUND3)
        _insert(c, "film.published_nfl", NFL_ROWS, NFL_BASE_COLS + (R3 if round3 else []))
        _insert(c, "film.published_prospect", COLLEGE_ROWS, COL_BASE_COLS + (R3 if round3 else []))
        _insert(c, "prospects.board", BOARD, ["class_year", "athlete_id", "name", "position", "school"])
        gcols = ["gsis_id", "game_id", "season", "season_type", "week", "game_date", "position", "played", "snaps_known",
                 "offense_snap_pct", "completions", "attempts", "passing_yards", "passing_tds", "passing_interceptions",
                 "carries", "rushing_yards", "rushing_tds", "targets", "receptions", "receiving_yards", "receiving_tds",
                 "team_targets", "points_current_scoring"]
        _insert(c, "analytics.fct_player_game", games or GAMES, gcols)
        _insert(c, "analytics.mart_player_expected_points", expected or [], ["gsis_id", "game_id", "points_expected"])


def _game(gsis, game_id, week, pos, d, **kw):
    r = dict(gsis_id=gsis, game_id=game_id, season=2026, season_type="REG", week=week, game_date=d, position=pos,
             played=True, snaps_known=True, offense_snap_pct=0.5, completions=None, attempts=None, passing_yards=None,
             passing_tds=None, passing_interceptions=None, carries=None, rushing_yards=None, rushing_tds=None,
             targets=None, receptions=None, receiving_yards=None, receiving_tds=None, team_targets=None,
             points_current_scoring=None)
    r.update(kw)
    return r


GAMES = [
    _game(PURDY, P15, 15, "QB", date(2026, 12, 14), completions=18, attempts=27, passing_yards=241, passing_tds=2,
          passing_interceptions=0, carries=3, rushing_yards=12, rushing_tds=0, points_current_scoring=19.8),
    _game(COOK, "2026_12_BUF_KC", 12, "RB", date(2026, 11, 23), carries=14, rushing_yards=88, rushing_tds=0, targets=4,
          receptions=3, receiving_yards=31, receiving_tds=0, team_targets=30, points_current_scoring=14.4),
]


def _run(sql: str, params: tuple = (), *, ttl=None) -> pd.DataFrame:
    with psycopg.connect(DSN) as c:
        cur = c.execute(sql, params)
        cols = [d.name for d in cur.description]
        return pd.DataFrame(cur.fetchall(), columns=cols)


@pytest.fixture
def pg(monkeypatch):
    build()
    monkeypatch.setattr(db, "query", _run)
    PR.clear()
    yield
    PR.clear()


def _keys(d: dict) -> list[str]:
    return [g["key"] for g in d["groups"]]


GROUP_KEYS = {"key", "kind", "player", "season", "phase", "week", "game_id", "game_date", "team", "opponent",
              "stat_line", "videos", "lead", "sources"}
ANSWER_KEYS = {"available", "level", "groups", "total_groups", "total_videos", "total_games", "total_reels", "page",
               "per_page", "facets", "latest", "week_was_auto", "week_widened", "empty_hint", "all_weeks", "filters",
               "scope", "scope_week", "scope_words", "words"}


# ------------------------------------------------------------------------------------------- grouping
@needs_pg
def test_four_uploads_of_one_game_are_one_group_across_a_page_boundary(client, pg):
    raw = client.get("/api/film?week=15&per_page=2").json()                        # the flat list splits the game
    assert raw["total"] == 5 and len({x["video_id"] for x in raw["items"]}) == 2
    d = client.get("/api/film/groups?week=15&per_page=1").json()
    assert set(d) == ANSWER_KEYS and d["total_groups"] == 2 and d["total_videos"] == 5
    assert _keys(d) == ["n:00-0031111:2026:regular:2026_15_NYJ_MIA"]              # Aaron Arm sorts first
    e = client.get("/api/film/groups?week=15&per_page=1&page=2").json()
    g = e["groups"][0]
    assert set(g) == GROUP_KEYS and g["key"] == f"n:{PURDY}:2026:regular:{P15}" and g["kind"] == "game"
    assert g["videos"] == 4 and len(g["sources"]) == 4
    assert len({s["video_id"] for s in g["sources"]}) == 4 and "WjMnL5Cl3Wc" in {s["video_id"] for s in g["sources"]}
    assert all(s["group_key"] == g["key"] for s in g["sources"])
    assert g["lead"] == g["sources"][0] and sum(1 for s in g["sources"] if s is g["lead"]) <= 1
    assert g["stat_line"] == "18-27, 241 yds, 2 TD · 3 car 12 yds"
    assert g["team"] == "SF" and g["opponent"] == "LAC" and g["week"] == 15 and g["game_id"] == P15


@needs_pg
def test_curtain_call_leads_among_playable_sources_and_restricted_falls_behind(client, pg):
    g = next(x for x in client.get("/api/film/groups?week=15").json()["groups"] if x["player"]["gsis_id"] == PURDY)
    order = [s["video_id"] for s in g["sources"]]
    assert order[0] == "ccPurdy1500" and g["lead"]["channel_id"] == CC and g["lead"]["source_priority"] == 10
    assert order[-1] == "stkPurdy150"                                              # restricted: last, link only
    stk = g["sources"][-1]
    assert stk["playback"] == "restricted" and stk["embed"] is False and stk["embed_url"] is None and stk["watch_url"]
    assert order[1:3] == ["WjMnL5Cl3Wc", "othPurdy150"]                            # same priority: the newest first
    star = next(x for x in client.get("/api/film/groups?week=14").json()["groups"] if x["player"]["gsis_id"] == STAR)
    assert star["lead"]["video_id"] == "stkStar1400" and star["sources"][1]["video_id"] == "ccStar14000"
    assert star["lead"]["angle"] == "all22" and star["lead"]["tags"] == ["qb_concepts"]


@needs_pg
def test_a_requested_coverage_changes_the_lead(client, pg):
    g = client.get(f"/api/film/groups?week=15&player={PURDY}&coverage=every_pass").json()["groups"]
    assert len(g) == 1 and g[0]["lead"]["video_id"] == "WjMnL5Cl3Wc" and g[0]["videos"] == 1
    assert client.get(f"/api/film/groups?week=15&player={PURDY}").json()["groups"][0]["lead"]["video_id"] == "ccPurdy1500"


@needs_pg
def test_unresolved_and_season_footage_stay_apart(client, pg):
    d = client.get(f"/api/film/groups?player={COOK}&season=2026").json()
    kinds = {g["key"]: g["kind"] for g in d["groups"]}
    assert kinds == {f"n:{COOK}:2026:regular:2026_12_BUF_KC": "game", f"n:{COOK}:2026:regular:2026_10_BUF_MIA": "game",
                     f"v:{COOK}:cookNoGame0": "video", f"s:{COOK}:nfl:2026:season": "season"}
    assert [g["week"] for g in d["groups"]][:2] == [12, 10]                       # newest game first
    assert all(g["stat_line"] is None for g in d["groups"] if g["kind"] != "game")
    cook12 = d["groups"][0]
    assert cook12["stat_line"] == "14 car 88 yds · 3-31"
    assert next(g for g in d["groups"] if g["game_id"] == "2026_10_BUF_MIA")["stat_line"] is None   # no mart row


@needs_pg
def test_round3_columns_missing_are_tolerated(client, monkeypatch):
    build(round3=False)
    monkeypatch.setattr(db, "query", _run)
    PR.clear()
    d = client.get("/api/film/groups?week=15").json()
    g = next(x for x in d["groups"] if x["player"]["gsis_id"] == PURDY)
    assert d["available"] is True and g["videos"] == 4
    assert all(s["source_priority"] == 50 and s["angle"] is None and s["tags"] == [] for s in g["sources"])
    assert {s["playback"] for s in g["sources"]} == {"untested", "restricted"}       # from the embed flag only
    assert g["sources"][-1]["video_id"] == "stkPurdy150" and g["lead"]["video_id"] == "WjMnL5Cl3Wc"   # newest playable
    assert client.get("/api/film?week=15").json()["available"] is True
    PR.clear()


# ------------------------------------------------------------------------------------------- filters
@needs_pg
def test_a_college_opponent_beyond_the_first_raw_page_is_found_with_its_total(client, pg):
    raw = client.get("/api/film?level=college&per_page=24").json()
    assert "smithTexas1" not in {x["video_id"] for x in raw["items"]} and raw["total"] == 33
    d = client.get("/api/film/groups?level=college&opponent=Texas").json()
    assert d["total_groups"] == 1 and d["total_videos"] == 1 and d["groups"][0]["lead"]["video_id"] == "smithTexas1"
    assert d["groups"][0]["key"] == "c:2027:5079720:2025:cfb_2025_osu_tex"
    e = client.get("/api/film/groups?level=college&opponent=texas%20%20state").json()
    assert [g["lead"]["video_id"] for g in e["groups"]] == ["smithTxSt01"]          # Texas State is not Texas
    assert {"Texas", "Texas State", "Michigan"} <= set(d["facets"]["opponents"])
    f = client.get("/api/film?level=college&opponent=Texas").json()                 # the flat list filters in SQL too
    assert f["total"] == 1 and f["items"][0]["video_id"] == "smithTexas1"


@needs_pg
def test_college_player_class_and_school_filters(client, pg):
    d = client.get("/api/film/groups?level=college&player=2027:5079720").json()
    assert d["total_groups"] == 3 and {g["kind"] for g in d["groups"]} == {"game", "season"}
    assert d["groups"][0]["player"]["school"] == "Ohio State"
    assert client.get("/api/film/groups?level=college&school=ohio%20state&class_year=2027").json()["total_groups"] == 3
    assert client.get("/api/film/groups?level=college&class_year=2026").json()["total_groups"] == 0
    f = d["facets"]
    assert f["class_years"] == [2027] and "Ohio State" in f["schools"] and f["seasons"] == [2026, 2025]
    smith = next(p for p in f["players"] if p["id"] == "2027:5079720")      # the latest season unless one is asked
    assert smith == {"id": "2027:5079720", "name": "Jeremiah Smith", "position": "WR", "team_or_school": "Ohio State"}


@needs_pg
def test_an_automatic_week_widens_for_a_player_and_an_explicit_week_offers_all_weeks(client, pg):
    d = client.get(f"/api/film/groups?season=2026&week=15&player={COOK}&auto_week=1").json()
    assert d["week_was_auto"] is True and d["week_widened"] is True and "week" not in d["filters"]
    assert d["filters"]["season"] == 2026 and d["total_groups"] == 4 and d["empty_hint"] is None
    e = client.get(f"/api/film/groups?season=2026&week=15&player={COOK}").json()
    assert e["total_groups"] == 0 and e["filters"]["week"] == 15 and e["empty_hint"]["all_weeks"] is True
    assert "week 15" in e["empty_hint"]["words"]
    assert e["week_was_auto"] is False and e["week_widened"] is False
    f = client.get(f"/api/film?season=2026&week=15&player={COOK}").json()          # the flat list says the same
    assert f["total"] == 0 and f["empty_hint"]["all_weeks"] is True
    g = client.get("/api/film/groups?season=2026&week=15&auto_week=1").json()       # no player: the week stays
    assert g["filters"]["week"] == 15 and g["week_widened"] is False


@needs_pg
def test_the_2027_season_option_is_gone(client, pg):
    d = client.get("/api/film/groups").json()
    assert d["facets"]["seasons"] == [2026] and d["latest"] == {"season": 2026, "week": 15}
    assert {p["id"] for p in d["facets"]["players"]} == {PURDY, COOK, STAR, OTHER_QB}       # 2026's players
    assert d["filters"] == {} and {g["week"] for g in d["groups"]} >= {15, 14, 12, 10}   # no week picked by the API
    assert 18 not in d["facets"]["weeks"]
    assert client.get("/api/film").json()["facets"]["seasons"] == [2026]
    # the rows stay readable (nothing hidden), only the option is not invented
    assert client.get("/api/film/groups?season=2027").json()["total_groups"] == 2


# ------------------------------------------------------------------------------------------- scopes
class _Ctx:
    def __init__(self, league_id, rosters: dict[int, list[str]], week=15, house=True):
        self.league_id, self.league_name, self.week, self.house, self.season = league_id, f"League {league_id}", week, house, 2026
        self.rosters, self.names = rosters, {}


def _scoped(monkeypatch, leagues: dict[str, _Ctx], opp: dict[tuple[str, int], int] | None = None):
    monkeypatch.setattr(research, "context", lambda lg, source=None: leagues[lg])

    def rostered(ctx):
        return pd.DataFrame([{"gsis_id": g, "rostered_by_roster_id": rid, "rostered_by_team": f"T{rid}",
                              "is_free_agent": False} for rid, gs in ctx.rosters.items() for g in gs])
    monkeypatch.setattr(research, "rostered", rostered)
    from league_lab_api import ondemand
    monkeypatch.setattr(ondemand, "opponent_safe", lambda lg, team, week, **kw:
                        ({"roster_id": (opp or {})[(lg, team)]} if (lg, team) in (opp or {}) else None, None))


@needs_pg
def test_league_scopes_apply_before_pagination_and_never_cross(client, pg, monkeypatch):
    a = _Ctx("111", {1: [PURDY], 2: [COOK]})
    b = _Ctx("222", {1: [COOK, STAR], 3: [PURDY]})
    _scoped(monkeypatch, {"111": a, "222": b}, {("111", 1): 2})
    d = client.get("/api/film/groups?scope=my_team&league=111&team=1&per_page=1").json()
    assert d["scope"] == "my_team" and d["total_groups"] == 1 and d["groups"][0]["player"]["gsis_id"] == PURDY
    e = client.get("/api/film/groups?scope=my_team&league=222&team=1").json()
    assert {g["player"]["gsis_id"] for g in e["groups"]} == {COOK, STAR}            # the other league's roster
    r = client.get("/api/film/groups?scope=my_team&league=111&team=1")
    assert r.headers["cache-control"] == "no-store" and len(FG._group_cache) == 0   # nothing private in the memo
    o = client.get("/api/film/groups?scope=opponent&league=111&team=1").json()
    assert o["scope_week"] == 15 and {g["player"]["gsis_id"] for g in o["groups"]} == {COOK} and "week 15" in o["scope_words"]
    fa = client.get("/api/film/groups?scope=free_agents&league=111").json()
    assert {g["player"]["gsis_id"] for g in fa["groups"]} == {OTHER_QB, STAR}
    assert client.get("/api/film/groups?scope=opponent&league=222&team=1").status_code == 400   # no matchup
    assert client.get("/api/film/groups").json()["total_groups"] >= 6                          # all, anonymous


@needs_pg
def test_film_only_in_an_older_week_counts_on_the_all_weeks_action(client, pg, monkeypatch):
    """PR 1 (Team Film): a roster whose film is all in older weeks — the selected week is empty, the answer still
    carries the season's count for "All weeks", games apart from reels apart from uploads; no week, no count."""
    _scoped(monkeypatch, {"333": _Ctx("333", {4: [COOK]})})
    d = client.get("/api/film/groups?scope=my_team&league=333&team=4&season=2026&week=15").json()
    assert d["total_groups"] == 0 and d["groups"] == [] and d["filters"]["week"] == 15
    assert d["all_weeks"] == {"groups": 4, "videos": 4, "games": 2, "reels": 1}     # two games, one reel, one upload
    e = client.get("/api/film/groups?scope=my_team&league=333&team=4&season=2026").json()
    assert e["all_weeks"] is None and e["total_groups"] == 4 and e["total_videos"] == 4
    assert e["total_games"] == 2 and e["total_reels"] == 1
    f = client.get("/api/film/groups?season=2026&week=15").json()                    # scope=all, the week has film
    assert f["total_groups"] == 2 and f["total_games"] == 2 and f["total_reels"] == 0
    assert f["all_weeks"]["groups"] >= 6 and f["all_weeks"]["videos"] > f["total_videos"]
    assert client.get("/api/film/groups?level=college").json()["all_weeks"] is None


def test_private_scopes_without_context_are_400_in_words(client, monkeypatch):
    for qs, code in (("scope=my_team", "needs_league"), ("scope=my_team&league=111", "needs_team"),
                     ("scope=opponent&league=ref:half&team=1", "needs_league"), ("scope=watchlist", "signed_out"),
                     ("scope=free_agents", "needs_league"), ("scope=nope", "bad_filter"),
                     ("scope=my_team&level=college&league=1&team=1", "bad_filter")):
        r = client.get(f"/api/film/groups?{qs}")
        assert r.status_code == 400 and r.json()["error"] and r.json()["code"] == code, qs


def test_scope_ids_reach_the_sql_as_parameters():
    where, params, norm = FA.filters("nfl", season=2026, ids_in=[COOK, PURDY, COOK])
    assert "f.gsis_id = any(%s)" in where and params == (2026, [COOK, PURDY]) and norm == {"season": 2026}
    where, params, _ = FA.filters("nfl", ids_out=[STAR])
    assert where == "not (f.gsis_id = any(%s))" and params == ([STAR],)
    w, p, n = FA.filters("nfl", opponent="  Texas   State ")
    assert p == ("texas state",) and n == {"opponent": "texas state"} and "texas" not in w.lower().replace("btrim", "")
    for bad in ({"school": "Texas"}, {"class_year": 2027}, {"phase": "Reg ular"}, {"coverage": "every target!"}):
        with pytest.raises(FA.BadFilter):
            FA.filters("nfl", **bad)
    assert FA.filters("college", player="2027:5079720")[1] == (2027, "5079720")


def test_the_buckets():
    assert ratelimit.bucket_for("GET", "/api/film/groups", "level=nfl") == "read"
    assert ratelimit.bucket_for("GET", "/api/film/groups", "scope=my_team&league=1&team=1") == "research"
    assert ratelimit.bucket_for("GET", f"/api/player/{COOK}/film", "") == "read"
    assert ratelimit.bucket_for("GET", f"/api/player/{COOK}/film/line", "game_id=x") == "research"


# ------------------------------------------------------------------------------------------- pure pieces
def test_the_python_group_key_matches_the_contract():
    k = FI.group_key("nfl", gsis_id=PURDY, class_year=None, athlete_id=None, season=2026, phase="regular",
                     game_id=P15, scope="game", video_id="WjMnL5Cl3Wc")
    assert k == f"n:{PURDY}:2026:regular:{P15}" and FI.group_kind(k) == "game"
    assert FI.group_key("college", gsis_id=None, class_year=2027, athlete_id="5079720", season=2026, phase=None,
                        game_id="g1", scope="game", video_id="x" * 11) == "c:2027:5079720:2026:g1"
    k = FI.group_key("college", gsis_id=None, class_year=2027, athlete_id="5079720", season=2026, phase=None,
                     game_id="g1", scope="game", video_id="x" * 11, clip_kind="condensed_game")
    assert k == "t:2027:5079720:2026:g1" and FI.group_kind(k) == "condensed"     # DY-11: a team broadcast, apart
    k = FI.group_key("nfl", gsis_id=COOK, class_year=None, athlete_id=None, season=2026, phase=None, game_id=None,
                     scope="multi_game", video_id="x" * 11)
    assert k == f"s:{COOK}:nfl:2026:multi_game" and FI.group_kind(k) == "multi_game"
    assert FI.group_key("nfl", gsis_id=COOK, class_year=None, athlete_id=None, season=2026, phase=None, game_id=None,
                        scope="game", video_id="abcdefghijk") == f"v:{COOK}:abcdefghijk"


def test_stat_lines_by_position_never_show_unknown_as_zero():
    assert FG.stat_line({"position": "QB", "completions": 18, "attempts": 27, "passing_yards": 241, "passing_tds": 2,
                         "passing_interceptions": 1, "carries": 0}) == "18-27, 241 yds, 2 TD, 1 INT"
    assert FG.stat_line({"position": "RB", "carries": 14, "rushing_yards": 88, "rushing_tds": 1, "targets": 4,
                         "receptions": 3, "receiving_yards": 31}) == "14 car 88 yds, 1 TD · 3-31"
    assert FG.stat_line({"position": "WR", "targets": 9, "receptions": 6, "receiving_yards": 88,
                         "receiving_tds": 1}) == "6-88, 1 TD (9 tgt)"
    assert FG.stat_line({"position": "WR", "targets": 3, "receptions": 0, "receiving_yards": 0}) == "0-0 (3 tgt)"
    assert FG.stat_line({"position": "WR", "targets": None, "receptions": None, "receiving_yards": None}) is None
    assert FG.stat_line({"position": "K"}) is None


@needs_pg
def test_the_player_film_uses_the_same_source_order_and_no_2027(client, pg):
    d = client.get(f"/api/player/{PURDY}/film").json()
    assert d["games"][P15] == ["ccPurdy1500", "WjMnL5Cl3Wc", "othPurdy150", "stkPurdy150"]
    assert d["items"][0]["video_id"] == "ccPurdy1500"
    c = client.get(f"/api/player/{COOK}/film").json()
    assert c["seasons"] == [2026] and c["season"] == 2026                      # the 2027 reel is no season option
    assert c["games"]["2026_12_BUF_KC"] == ["SUT1M56jxsc"]
    assert [x["video_id"] for x in c["items"]][:2] == ["SUT1M56jxsc", "cookWk10000"]
