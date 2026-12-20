"""DY-8b: the Film Room's API (docs/FILM_ROOM.md § API) — ``GET /api/film``, ``GET /api/player/{gsis}/film``
(league_lab_api/film_api.py) and the prospect sheet's FilmItems and pin credit (prospects.py), through a stand-in for
``db.query`` (test_dy7's FakeDB plus the film projections): the contract's shapes, the pin rules, the board counts
agreeing with the sheet, pagination, parameterised filters, a missing view, the SPA path. No database, no network."""

from __future__ import annotations

import inspect
from datetime import UTC, date, datetime

import pandas as pd
import psycopg
import pytest

from league_lab_api import db, ratelimit, research
from league_lab_api import film_api as FA
from league_lab_api import film_items as FI
from league_lab_api import prospects as PR
from league_lab_api.public import spa

from .test_dy7 import FakeDB

CH = "UC" + "b" * 22
ITEM_KEYS = {"video_id", "kind", "section", "title", "channel", "channel_id", "channel_url", "published", "length",
             "duration_s", "level", "player", "season", "phase", "week", "game_id", "game_date", "opponent", "team",
             "scope", "coverage", "coverage_words", "verified", "embed", "embed_url", "watch_url", "markers", "checked",
             "source_priority", "playback", "angle", "tags", "group_key",                      # + round 3
             "clip_kind", "match_reason"}                                                         # + DY-11
PLAYER_KEYS = {"gsis_id", "class_year", "athlete_id", "name", "position", "team", "school"}
MARKER_KEYS = {"start_s", "label", "at", "game_id", "watch_url"}
LIST_KEYS = {"available", "level", "items", "total", "page", "per_page", "facets", "latest", "words", "filters",
             "week_was_auto", "week_widened", "empty_hint"}
PLAYER_FILM_KEYS = {"available", "gsis_id", "season", "seasons", "items", "games", "college", "words"}
STAR = "00-0036963"


def _nfl(vid: str, gsis: str = STAR, season: int = 2026, week: int | None = 14, **kw) -> dict:
    d = {"gsis_id": gsis, "class_year": None, "athlete_id": None, "name": "Star Receiver", "position": "WR",
         "team": "DET", "season": season, "phase": "regular", "week": week,
         "game_id": f"{season}_{week:02d}_DET_CHI" if week else None,
         "game_date": date(season, 12, 7) if week else None, "opponent": "CHI", "video_id": vid, "scope": "game",
         "coverage": "every_target", "coverage_verified": False, "featured_priority": None,
         "title": f"Star Receiver every target {vid}", "channel_title": "Film Guy", "channel_id": CH,
         "published_at": datetime(season, 12, 8, tzinfo=UTC), "duration_s": 640, "embed": True,
         "markers": '[{"start_s": 95, "label": "Catch", "game_id": "%s"}]' % (f"{season}_{week:02d}_DET_CHI" if week else "")}
    d.update(kw)
    return d


NFL = [
    _nfl("nflgame0014"),
    _nfl("nflgame0013", week=13, embed=False, channel_id=None),
    _nfl("nflhigh2025", season=2025, week=None, scope="season", coverage="highlights", game_id=None),
    _nfl("otherguy014", gsis="00-0031111", name="Other Back", position="RB", team="CHI", opponent="DET"),
    _nfl("bad-id", gsis="00-0031111"),                                           # not a YouTube id: dropped
]


class FilmFake(FakeDB):
    """FakeDB + film.published_nfl / published_prospect for film_api (rows as given; limit/offset applied)."""

    def __init__(self, nfl: list[dict] | None = None, missing: bool = False, links: list[dict] | None = None,
                 cols: dict[str, set[str]] | None = None, **kw):
        super().__init__(**kw)
        self.cols = cols or {}                 # information_schema: the round 3 columns each view has (none: tolerated)
        self.nfl = NFL if nfl is None else nfl
        self.missing = missing
        self.links = links or []
        self.seen: list[tuple[str, tuple]] = []

    def _college(self) -> list[dict]:
        board = {(r["class_year"], r["athlete_id"]): r for r in self.rows if not r["hidden"]}
        out = []
        for f in self.film:
            b = board.get((f["class_year"], f["athlete_id"]))
            if b:
                out.append({**f, "gsis_id": None, "name": b["name"], "position": b["position"], "team": b["school"],
                            "week": None, "game_id": None, "game_date": None})
        return out

    def query(self, sql: str, params: tuple = (), *, ttl=None) -> pd.DataFrame:
        if sql == FA.COLS_SQL:
            self.seen.append((sql, params))
            return pd.DataFrame([(t, c) for t, cs in self.cols.items() for c in cs], columns=["table_name", "column_name"])
        if "film.published_nfl" not in sql and "film.published_prospect f join" not in sql and sql != FA.COLLEGE_LINK_SQL:
            return super().query(sql, params, ttl=ttl)
        self.seen.append((sql, params))
        self.calls.append(sql)
        if self.missing:
            raise psycopg.errors.UndefinedTable('relation "film.published_nfl" does not exist')
        if sql == FA.COLLEGE_LINK_SQL:
            return pd.DataFrame([x for x in self.links if x["gsis_id"] == params[0]],
                                columns=["class_year", "athlete_id", "name"])
        rows = self.nfl if "film.published_nfl" in sql else self._college()
        if "where f.gsis_id = %s order by" in sql:
            rows = [r for r in rows if r["gsis_id"] == params[0]]
            rows.sort(key=lambda r: (-(r["season"] or 0), -(r["week"] or 0)))
            return pd.DataFrame(rows)
        if "select distinct on (f.season" in sql:                     # round 3: the player facet
            nfl = "film.published_nfl" in sql
            got: dict = {}
            for r in rows:
                pid = r["gsis_id"] if nfl else f"{r['class_year']}:{r['athlete_id']}"
                got.setdefault((r["season"], pid), {"season": r["season"], "id": pid, "name": r["name"],
                                                    "position": r["position"], "team_or_school": r["team"]})
            return pd.DataFrame(list(got.values()), columns=["season", "id", "name", "position", "team_or_school"])
        if "group by 1, 2, 3, 4, 5, 6, 7, 8, 9, 10" in sql:
            g: dict = {}
            nfl = "film.published_nfl" in sql
            for r in rows:
                gid = r.get("game_id")
                has = (bool(gid) and gid[:4] == str(r["season"])) if nfl else True
                k = (r["season"], r["week"], r["position"], r["channel_id"], r["channel_title"], r.get("opponent"),
                     r.get("coverage"), r.get("class_year"), None if nfl else r.get("team"), has)
                g[k] = g.get(k, 0) + 1
            return pd.DataFrame([(*k, n) for k, n in g.items()],
                                columns=["season", "week", "position", "channel_id", "channel_title", "opponent",
                                         "coverage", "class_year", "school", "has_game", "n"])
        if sql.startswith("select count(*) as n"):
            return pd.DataFrame({"n": [len(rows)]})
        limit, offset = params[-2:]
        page = [{**r, "total_n": len(rows)} for r in rows[offset:offset + limit]]
        return pd.DataFrame(page)


def _use(monkeypatch, f: FakeDB) -> FakeDB:
    monkeypatch.setattr(db, "query", f.query)
    monkeypatch.setattr(db, "scalar", f.scalar)
    PR.clear()
    return f


@pytest.fixture
def fake(monkeypatch):
    f = _use(monkeypatch, FilmFake())
    yield f
    PR.clear()


# ------------------------------------------------------------------------------------------- the item builder
def test_the_item_validates_ids_and_builds_the_links():
    assert FI.film_item({"video_id": "short"}, level="nfl") is None
    assert FI.film_item({"video_id": "abc<script>"}, level="nfl") is None
    x = FI.film_item({"video_id": "abcdefghijk", "embed": True, "channel_id": "UCnot-valid",
                      "markers": [{"start_s": 231, "label": "TD"}, {"start_s": -1, "label": "x"}, "junk"]}, level="nfl")
    assert x["embed_url"] == "https://www.youtube-nocookie.com/embed/abcdefghijk"
    assert x["channel_id"] is None and x["channel_url"] is None
    assert x["markers"] == [{"start_s": 231, "label": "TD", "at": "3:51", "game_id": None,
                             "watch_url": "https://www.youtube.com/watch?v=abcdefghijk&t=231s"}]
    y = FI.film_item({"video_id": "abcdefghijk", "embed": False, "channel_id": CH}, level="nfl")
    assert y["embed_url"] is None and y["channel_url"] == f"https://www.youtube.com/channel/{CH}"
    assert FI.unchecked_pin("abcdefghijk")["embed"] is False
    assert FI.film_item({"video_id": "abcdefghijk", "embed": True}, level="college", checked=False)["embed"] is False
    assert FI.section("season", "every_target") == "season" and FI.section("game", "highlights") == "highlights"
    assert FI.section("game", "every_target") == "game" and FI.section(None, None) == "game"


# ------------------------------------------------------------------------------------------- GET /api/film
def test_the_nfl_list_speaks_the_contract(client, fake):
    r = client.get("/api/film")
    assert r.status_code == 200, r.text
    d = r.json()
    assert set(d) == LIST_KEYS and d["available"] is True and d["level"] == "nfl"
    assert d["page"] == 1 and d["per_page"] == 24 and d["total"] == len(NFL)
    assert [x["video_id"] for x in d["items"]] == ["nflgame0014", "nflgame0013", "nflhigh2025", "otherguy014"]
    for x in d["items"]:
        assert set(x) == ITEM_KEYS and set(x["player"]) == PLAYER_KEYS and x["level"] == "nfl"
        assert all(set(m) == MARKER_KEYS for m in x["markers"])
    g = d["items"][0]
    assert g["player"] == {"gsis_id": STAR, "class_year": None, "athlete_id": None, "name": "Star Receiver",
                           "position": "WR", "team": "DET", "school": None}
    assert g["team"] == "DET" and g["week"] == 14 and g["game_id"] == "2026_14_DET_CHI" and g["game_date"] == "2026-12-07"
    assert g["section"] == "game" and g["coverage_words"] == "Every target, as the uploader describes it"
    assert g["markers"][0]["game_id"] == "2026_14_DET_CHI"
    assert g["markers"][0]["watch_url"] == "https://www.youtube.com/watch?v=nflgame0014&t=95s"
    assert d["items"][1]["embed"] is False and d["items"][1]["embed_url"] is None and d["items"][1]["channel_url"] is None
    assert d["items"][2]["section"] == "highlights"
    assert d["facets"] == {"seasons": [2026], "weeks": [13, 14], "positions": ["RB", "WR"],     # 2025: a reel, no game
                           "channels": [{"channel_id": CH, "channel": "Film Guy"}], "opponents": ["CHI", "DET"],
                           "schools": [], "class_years": [], "coverages": ["every_target", "highlights"],
                           "players": [{"id": "00-0031111", "name": "Other Back", "position": "RB", "team_or_school": "CHI"},
                                       {"id": STAR, "name": "Star Receiver", "position": "WR", "team_or_school": "DET"}]}
    assert g["source_priority"] == 50 and g["playback"] == "untested" and g["angle"] is None and g["tags"] == []
    assert g["group_key"] == f"n:{STAR}:2026:regular:2026_14_DET_CHI"
    assert d["items"][1]["playback"] == "restricted"                   # a checked row that does not embed
    assert d["items"][2]["group_key"] == f"s:{STAR}:nfl:2025:season"
    assert d["latest"] == {"season": 2026, "week": 14}


def test_the_college_list_carries_the_school(client, fake):
    d = client.get("/api/film?level=college").json()
    assert d["available"] is True and d["level"] == "college" and d["total"] == 3
    x = d["items"][0]
    assert set(x) == ITEM_KEYS and x["level"] == "college"
    assert x["player"]["class_year"] == 2027 and x["player"]["athlete_id"] == "5220473" and x["player"]["gsis_id"] is None
    assert x["player"]["school"] and x["player"]["team"] is None and x["team"] == x["player"]["school"]
    assert d["latest"] is None and d["facets"]["weeks"] == []


def test_pagination_is_bounded(client, fake):
    d = client.get("/api/film?per_page=500").json()
    assert d["per_page"] == 50
    d = client.get("/api/film?per_page=2&page=2").json()
    assert d["page"] == 2 and [x["video_id"] for x in d["items"]] == ["nflhigh2025", "otherguy014"] and d["total"] == 5
    assert client.get("/api/film?page=0").json()["page"] == 1
    d = client.get("/api/film?per_page=2&page=9").json()       # past the end: the count query says the total
    assert d["items"] == [] and d["total"] == 5 and d["words"] == FA.NO_MATCH_WORDS
    assert ("film.published_nfl f" in fake.seen[-1][0] and fake.seen[-1][0].startswith("select count(*) as n"))


def test_one_page_query_and_the_facets_once(client, fake):
    client.get("/api/film")
    n = len(fake.seen)
    assert n == 4                                             # columns + facets + the page (its total) + players
    client.get("/api/film?per_page=2")
    assert len(fake.seen) == n + 1                            # the facets are cached per level
    client.get("/api/film?per_page=2")
    assert len(fake.seen) == n + 1                            # the answer is cached
    PR.clear()                                                # the film invalidation hook drops the Film Room too
    client.get("/api/film?per_page=2")
    assert len(fake.seen) == n + 5


def test_the_filters_are_parameterised():
    where, params, norm = FA.filters("nfl", season=2026, week=14, position="wr", player=STAR,
                                     q="O’Neil'; drop table film.review; --%_", type="game", channel=CH)
    assert params[:4] == (2026, 14, "WR", STAR) and params[5] == CH
    assert params[4] == "%o'neil'; drop table film.review; --\\%\\_%"
    assert "drop" not in where and "O’Neil" not in where and STAR not in where and CH not in where
    assert where.count("%s") == len(params) == 6
    assert norm == {"season": 2026, "week": 14, "position": "WR", "player": STAR, "q": "o'neil'; drop table film.review; --%_",
                    "type": "game", "channel": CH}
    assert "f.coverage = 'highlights'" in FA.filters("nfl", type="highlights")[0]
    assert "('season', 'multi_game')" in FA.filters("college", type="season")[0]
    assert FA.filters("college", player="5220473")[0] == "f.athlete_id = %s"
    assert FA.filters("nfl")[0] == "true"
    for bad in ({"player": "Star Receiver"}, {"channel": "UCshort"}, {"type": "reels"}, {"position": "W R"},
                {"season": 1899}, {"week": 40}):
        with pytest.raises(FA.BadFilter):
            FA.filters("nfl", **bad)


def test_filters_reach_the_query(client, fake):
    client.get(f"/api/film?season=2026&week=14&q=Detroit&player={STAR}")
    sql, params = next(x for x in fake.seen if "limit %s offset %s" in x[0])
    assert "f.season = %s and f.week = %s and f.gsis_id = %s" in sql and params == (2026, 14, STAR, "%detroit%", 24, 0)


def test_bad_filters_answer_400_in_words(client, fake):
    for qs in ("level=pro", "player=bob", "channel=nope", "type=reels"):
        r = client.get(f"/api/film?{qs}")
        assert r.status_code == 400 and r.json()["error"], qs


def test_no_film_schema_is_unavailable_not_an_error(client, monkeypatch):
    _use(monkeypatch, FilmFake(missing=True, no_film=True))
    r = client.get("/api/film")
    assert r.status_code == 200
    d = r.json()
    assert d["available"] is False and d["items"] == [] and d["words"] == FA.UNAVAILABLE_WORDS and set(d) >= LIST_KEYS - {"filters"}
    r = client.get(f"/api/player/{STAR}/film")
    assert r.status_code == 200 and r.json()["available"] is False and r.json()["words"]
    assert client.get("/api/prospects").json()["available"] is True             # the rest of the site is unaffected
    PR.clear()


def test_the_buckets():
    assert ratelimit.bucket_for("GET", "/api/film", "level=nfl") == "read"


# ------------------------------------------------------------------------------------------- GET /api/player/{gsis}/film
def test_player_film_speaks_the_contract(client, fake):
    r = client.get(f"/api/player/{STAR}/film")
    assert r.status_code == 200, r.text
    d = r.json()
    assert set(d) == PLAYER_FILM_KEYS and d["available"] is True and d["gsis_id"] == STAR
    assert d["season"] == 2026 and d["seasons"] == [2026, 2025]                 # the latest season with film
    assert [x["video_id"] for x in d["items"]] == ["nflgame0014", "nflgame0013"]  # newest game first
    assert d["games"] == {"2026_14_DET_CHI": ["nflgame0014"], "2026_13_DET_CHI": ["nflgame0013"]}
    assert d["college"] is None and d["words"] is None
    e = client.get(f"/api/player/{STAR}/film?season=2025").json()
    assert e["season"] == 2025 and [x["video_id"] for x in e["items"]] == ["nflhigh2025"] and e["games"] == {}
    n = client.get("/api/player/00-0099999/film").json()
    assert n["available"] is True and n["items"] == [] and n["seasons"] == [] and n["words"] == FA.NO_FILM_WORDS


def test_a_bad_gsis_is_404(client, fake):
    for bad in ("bob", "00-123", "00-00369630", "0036963"):
        r = client.get(f"/api/player/{bad}/film")
        assert r.status_code == 404 and r.json()["error"] == "no such player", bad
    assert client.get(f"/api/player/{STAR}/film?season=1800").status_code == 400


def test_the_college_link_only_when_unambiguous(client, monkeypatch):
    one = [{"gsis_id": STAR, "class_year": 2027, "athlete_id": "5220473", "name": "Jackson Gutierrez"}]
    _use(monkeypatch, FilmFake(links=one))
    d = client.get(f"/api/player/{STAR}/film").json()
    assert d["college"] == {"class_year": 2027, "athlete_id": "5220473", "path": "/prospects/2027/5220473-jackson-gutierrez"}
    two = one + [{"gsis_id": STAR, "class_year": 2026, "athlete_id": "1111111", "name": "Jackson Gutierrez"}]
    _use(monkeypatch, FilmFake(links=two))
    assert client.get(f"/api/player/{STAR}/film").json()["college"] is None
    PR.clear()


def test_the_college_link_sql_never_joins_by_name():
    sql = FA.COLLEGE_LINK_SQL
    assert "b.sleeper_id = m.sleeper_id" in sql and "m.gsis_id = %s" in sql and "not b.hidden" in sql
    assert "name =" not in sql and "count(distinct m2.gsis_id)" in sql


# ------------------------------------------------------------------------------------------- the prospect sheet
GUTIERREZ = "/api/prospects/2027/5220473/film"
PIN2 = "/api/prospects/2027/5164332/film"             # pinned ABCDEFGHIJ1, no approved film


def _pin(athlete_id: str, vid: str, **kw) -> dict:
    d = {"class_year": 2027, "athlete_id": athlete_id, "video_id": vid, "title": "Tape", "channel_title": "Tape Guy",
         "channel_id": CH, "published_at": datetime(2026, 11, 1, tzinfo=UTC), "duration_s": 300, "embed": True}
    d.update(kw)
    return d


def test_a_pin_in_published_pin_is_credited(client, monkeypatch):
    _use(monkeypatch, FilmFake(pins=[_pin("5164332", "ABCDEFGHIJ1")]))
    d = client.get(PIN2).json()
    p = d["items"][0]
    assert set(p) == ITEM_KEYS and p["kind"] == "pin" and p["checked"] is True and p["section"] == "highlights"
    assert p["title"] == "Tape" and p["channel"] == "Tape Guy" and p["channel_url"] == f"https://www.youtube.com/channel/{CH}"
    assert p["embed"] is True and p["embed_url"] == "https://www.youtube-nocookie.com/embed/ABCDEFGHIJ1"
    assert p["player"]["athlete_id"] == "5164332" and p["player"]["school"]
    PR.clear()


def test_a_pin_the_view_left_out_is_not_shown(client, monkeypatch):
    _use(monkeypatch, FilmFake(pins=[]))                  # the view exists; the pin is pending or failed the rules
    d = client.get(PIN2).json()
    assert d["items"] == [] and d["words"] == PR.NO_FILM_WORDS
    PR.clear()


def test_an_unchecked_pin_is_link_only(client, fake):
    p = client.get(PIN2).json()["items"][0]
    assert p["checked"] is False and p["embed"] is False and p["embed_url"] is None and p["channel"] is None
    assert p["watch_url"] == "https://www.youtube.com/watch?v=ABCDEFGHIJ1"


def test_a_pin_that_is_approved_film_keeps_its_row(client, fake):
    d = client.get(GUTIERREZ).json()
    lead = d["items"][0]
    assert lead["kind"] == "pin" and lead["checked"] is True and lead["scope"] == "season" and lead["season"] == 2026
    assert [x["video_id"] for x in d["items"]].count("abcdefghijk") == 1
    assert all(set(x) == ITEM_KEYS for x in d["items"]) and d["season"] == 0


@pytest.mark.parametrize("pins", [None, [], [_pin("5164332", "ABCDEFGHIJ1"), _pin("5220473", "abcdefghijk")],
                                  [_pin("5164332", "zzzzzzzzzzz")]])
def test_the_board_counts_what_the_sheet_shows(client, monkeypatch, pins):
    _use(monkeypatch, FilmFake(pins=pins))
    rows = client.get("/api/prospects").json()["rows"]
    with_film = {r["athlete_id"]: r["film"] for r in rows if r["film"]}
    for r in rows:
        if r["film"] or r["youtube_id"]:
            items = client.get(f"/api/prospects/2027/{r['athlete_id']}/film").json()["items"]
            assert r["film"] == len(items), (r["athlete_id"], pins)
    assert with_film.get("5220473") == 3
    PR.clear()


# ------------------------------------------------------------------------------------------- the rest
def test_film_is_a_web_path():
    assert "/film" in spa.NAMED and spa.known("/film") and not spa.private("/film")


def test_the_game_log_rows_carry_the_game_id():
    """GameLog's rows (/api/player/{gsis}/games) already carry fct_player_game.game_id: kept, only gsis_id dropped."""
    src = inspect.getsource(research.player_games)
    assert "p.game_id" in src and '.drop(columns=["gsis_id"])' in src
