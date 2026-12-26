"""DY-11: the prospect game log (``GET /api/prospects/{class}/{athlete}/log``), the featured-reel rule shared with the
board (``reel``, ``film_games`` on ``GET /api/prospects``) and the College Film Room landing
(``GET /api/film/prospects``) — league_lab_api/college_log.py, through test_dy7's FakeDB plus ``prospects.game_log``
and DY-11's view columns. No database, no network.

The case reproduces production for Jeremiah Smith (class 2027, athlete 5079720, WR, Ohio State): his 2025 schedule
and box lines as cfbfastR-cfb-data has them (14 dates; Rutgers without a box row; 87 / 1,243 / 12 over 13 games),
the 2025 CFB ON FOX season reel and two Football Junkies single-game cuts (Washington, Minnesota); 2026 has twelve
games and only game cuts. The schedule rows are what the pipeline's view gives on its committed excerpt
(tests/fixtures/cfb, DY-11 pipeline commit 4d457f3; its 2026 lines sum to the source's 94 / 1,572 / 20). Also records web/fixtures/college_log*.json and
web/fixtures/film_prospects.json for the web's e2e."""

from __future__ import annotations

import inspect
import json
from datetime import UTC, date, datetime

import pandas as pd
import psycopg
import pytest

from league_lab_api import college_log as CL
from league_lab_api import db, ratelimit
from league_lab_api import film_api as FA
from league_lab_api import film_items as FI
from league_lab_api import prospects as PR
from league_lab_api.settings import ROOT

from .test_dy7 import FILM, FakeDB

SMITH = "5079720"
GILLMAN = "5087687"            # RB, Montana: game film, no reel
LOG = f"/api/prospects/2027/{SMITH}/log"
FOX = "UCpwix-O6ceqMgdxhqIynzFA"            # CFB ON FOX
JUNKIES = "UCuWgxnaS2jY0Tr0z5PzvQlw"        # Football Junkies
CUTS = "UC" + "c" * 22                      # fixture channels
OSU = "UC" + "o" * 22
REEL25, WASH, MINN = "MhacadRYgpQ", "uhhIivA-4wE", "qokZfHPgVa4"
DY11 = {"published_prospect": {"source_priority", "playback", "angle", "tags", "clip_kind", "match_reason",
                               "game_date", "team"},
        "published_pin": {"clip_kind"}}

# ---- the schedule (prospects.game_log's columns): (game_id, kickoff UTC, local date, week, phase, round, home_away,
# opponent, opponent_id, team_points, opp_points, status, (rec, rec_yds, rec_td) | None)
S25 = [
    ("401752677", "2025-08-30T16:00Z", "2025-08-30", 1, "regular", None, "home", "Texas", "251", 14, 7, (6, 43, 0)),
    ("401752815", "2025-09-06T19:30Z", "2025-09-06", 2, "regular", None, "home", "Grambling", "2755", 70, 0, (5, 119, 2)),
    ("401752827", "2025-09-13T23:00Z", "2025-09-13", 3, "regular", None, "home", "Ohio", "195", 37, 9, (9, 153, 1)),
    ("401752852", "2025-09-27T19:30Z", "2025-09-27", 5, "regular", None, "away", "Washington", "264", 24, 6, (8, 81, 1)),
    ("401752859", "2025-10-04T23:30Z", "2025-10-04", 6, "regular", None, "home", "Minnesota", "135", 42, 3, (7, 67, 2)),
    ("401752865", "2025-10-11T16:00Z", "2025-10-11", 7, "regular", None, "away", "Illinois", "356", 34, 16, (5, 42, 1)),
    ("401752877", "2025-10-18T19:30Z", "2025-10-18", 8, "regular", None, "away", "Wisconsin", "275", 34, 0, (9, 97, 0)),
    ("401752889", "2025-11-01T16:00Z", "2025-11-01", 10, "regular", None, "home", "Penn State", "213", 38, 14, (6, 123, 2)),
    ("401752897", "2025-11-08T18:00Z", "2025-11-08", 11, "regular", None, "away", "Purdue", "2509", 34, 10, (10, 137, 1)),
    ("401752900", "2025-11-16T00:30Z", "2025-11-15", 12, "regular", None, "home", "UCLA", "26", 48, 10, (4, 40, 0)),
    ("401752912", "2025-11-22T17:00Z", "2025-11-22", 13, "regular", None, "home", "Rutgers", "164", 42, 9, None),
    ("401752921", "2025-11-29T17:00Z", "2025-11-29", 14, "regular", None, "away", "Michigan", "130", 27, 9, (3, 40, 1)),
    ("401777353", "2025-12-07T01:00Z", "2025-12-06", 15, "regular", "Big Ten Championship", "neutral",
     "Indiana", "84", 10, 13, (8, 144, 0)),
    ("401769070", "2026-01-01T00:30Z", "2025-12-31", 1, "post", "CFP Quarterfinal · Cotton Bowl", "neutral",
     "Miami", "2390", 14, 24, (7, 157, 1)),
]
S26 = [
    ("401858432", "2026-09-05T16:30Z", "2026-09-05", 1, "regular", None, "home", "Ball State", "2050", 56, 3, (8, 151, 2)),
    ("401856682", "2026-09-12T23:30Z", "2026-09-12", 2, "regular", None, "away", "Texas", "251", 23, 24, (8, 164, 1)),
    ("401858454", "2026-09-19T16:00Z", "2026-09-19", 3, "regular", None, "home", "Kent State", "2309", 59, 3, (5, 85, 0)),
    ("401858465", "2026-09-26T16:00Z", "2026-09-26", 4, "regular", None, "home", "Illinois", "356", 42, 19, (12, 217, 4)),
    ("401858473", "2026-10-03T19:30Z", "2026-10-03", 5, "regular", None, "away", "Iowa", "2294", 31, 14, (11, 206, 2)),
    ("401858483", "2026-10-10T20:15Z", "2026-10-10", 6, "regular", None, "home", "Maryland", "120", 45, 16, (4, 93, 2)),
    ("401858488", "2026-10-17T16:00Z", "2026-10-17", 7, "regular", None, "away", "Indiana", "84", 19, 15, (4, 68, 1)),
    ("401858509", "2026-10-31T23:30Z", "2026-10-31", 9, "regular", None, "away", "USC", "30", 18, 30, (10, 83, 1)),
    ("401858514", "2026-11-07T20:30Z", "2026-11-07", 10, "regular", None, "home", "Oregon", "2483", 28, 41, (7, 133, 1)),
    ("401858522", "2026-11-14T17:00Z", "2026-11-14", 11, "regular", None, "home", "Northwestern", "77", 28, 19, (11, 117, 1)),
    ("401858531", "2026-11-21T17:00Z", "2026-11-21", 12, "regular", None, "away", "Nebraska", "158", 28, 31, (6, 165, 2)),
    ("401858540", "2026-11-28T17:00Z", "2026-11-28", 13, "regular", None, "home", "Michigan", "130", 45, 0, (8, 90, 3)),
]
GAMES = {g[0]: g for g in S25 + S26}
RUSH = {"401752827": (1, 17, 1), "401752865": (1, 3, 0), "401769070": (1, 1, 0), "401858432": (1, 5, 0),
        "401858488": (1, 2, 0)}


def _log_rows(athlete: str, season: int, games: list[tuple]) -> list[dict]:
    out = []
    for gid, ko, day, wk, ph, rnd, ha, opp, oid, tp, op, line in games:
        played = line is not None
        r = {"class_year": 2027, "athlete_id": athlete, "season": season, "game_id": gid, "week": wk, "phase": ph,
             "round_words": rnd, "kickoff_at": datetime.fromisoformat(ko.replace("Z", "+00:00")),
             "game_date": date.fromisoformat(day), "team_id": "194", "school": "Ohio State", "opponent_id": oid,
             "opponent": opp, "home_away": ha, "team_points": tp, "opp_points": op,
             "result": "W" if tp > op else "L" if tp < op else "T", "completed": True,
             "status": "played" if played else "no_stats"}
        for k in ("pass_cmp", "pass_att", "pass_yds", "pass_td", "pass_int", "rush_att", "rush_yds", "rush_td",
                  "rush_long", "rec_long", "targets"):
            r[k] = None
        r["rec"], r["rec_yds"], r["rec_td"] = line if played else (None, None, None)
        if played:                         # no rushing box row: null (the pipeline's rule), never 0
            r.update(rec_long=max(10, line[1] // max(line[0], 1) + 9))
        if gid in RUSH:
            r["rush_att"], r["rush_yds"], r["rush_td"] = RUSH[gid]
        out.append(r)
    return out


GAME_LOG = _log_rows(SMITH, 2025, S25) + _log_rows(SMITH, 2026, S26)


def _film(vid: str, *, athlete: str = SMITH, season: int, clip: str | None, game: str | None = None,
          channel: tuple[str, str] = ("Football Junkies", JUNKIES), title: str = "", coverage: str = "highlights",
          published: datetime | None = None, playback: str = "untested", embed: bool = True, prio: int | None = None,
          source_priority: int = 50, **kw) -> dict:
    g = GAMES.get(game) if game else None
    d = {"class_year": 2027, "athlete_id": athlete, "video_id": vid, "season": season,
         "phase": g[4] if g else None, "week": g[3] if g else None, "game_id": game, "opponent": g[7] if g else None,
         "scope": "season" if clip in ("season_reel", "partial_season") else ("game" if game else None),
         "coverage": coverage, "coverage_verified": False, "featured_priority": prio, "title": title or vid,
         "channel_title": channel[0], "channel_id": channel[1],
         "published_at": published or datetime(season + 1 if clip == "season_reel" else season, 1 if clip == "season_reel" else 11, 1, tzinfo=UTC),
         "duration_s": 600, "embed": embed, "markers": "[]", "source_priority": source_priority, "playback": playback,
         "angle": None, "tags": None, "clip_kind": clip,
         "match_reason": f"unique: opponent {g[7].lower()}, season {season}, school ohio state" if g else None,
         "game_date": date.fromisoformat(g[2]) if g else None, "team": "Ohio State"}
    d.update(kw)
    return d


SMITH_FILM = [
    _film(REEL25, season=2025, clip="season_reel", channel=("CFB ON FOX", FOX),
          title="Jeremiah Smith 2025 Season Highlights | Ohio State Buckeyes",
          published=datetime(2026, 1, 20, tzinfo=UTC)),
    _film(WASH, season=2025, clip="player_game", game="401752852",
          title="Jeremiah Smith vs Washington | 2025 Highlights", published=datetime(2025, 9, 28, tzinfo=UTC)),
    _film(MINN, season=2025, clip="player_game", game="401752859",
          title="Jeremiah Smith vs Minnesota | 2025 Highlights", published=datetime(2025, 10, 5, tzinfo=UTC)),
    # 2026: game cuts only — Michigan (two sources: an every-target cut leads the uploader's highlights), Northwestern
    # (a team broadcast: condensed, never his film), Indiana (every target), one upload no game resolved
    _film("smith26mich", season=2026, clip="player_game", game="401858540", channel=("Fixture Cuts", CUTS),
          title="Jeremiah Smith vs Michigan 2026 | Every Target", coverage="every_target",
          published=datetime(2026, 11, 29, tzinfo=UTC)),
    _film("smith26mic2", season=2026, clip="player_game", game="401858540",
          title="Jeremiah Smith vs Michigan | 2026 Highlights", published=datetime(2026, 11, 30, tzinfo=UTC)),
    _film("osu26nwcond", season=2026, clip="condensed_game", game="401858522", channel=("Ohio State Football", OSU),
          title="Ohio State vs Northwestern | Condensed Game", published=datetime(2026, 10, 4, tzinfo=UTC)),
    _film("smith26indy", season=2026, clip="player_game", game="401858488", channel=("Fixture Cuts", CUTS),
          title="Jeremiah Smith vs Indiana 2026 | Every Target", coverage="every_target",
          published=datetime(2026, 10, 12, tzinfo=UTC)),
    _film("smith26what", season=2026, clip="unresolved", title="Jeremiah Smith is a cheat code",
          published=datetime(2026, 10, 20, tzinfo=UTC)),
    # no reel: one game cut of a Montana back
    _film("gillman2025", athlete=GILLMAN, season=2025, clip="player_game", game=None, channel=("Fixture Cuts", CUTS),
          title="Eli Gillman vs Montana State | every touch", coverage="every_touch",
          published=datetime(2025, 11, 23, tzinfo=UTC), game_id="401760001", opponent="Montana State",
          phase="regular", week=13, game_date=date(2025, 11, 22)),
]
GILLMAN_LOG = [{**r, "athlete_id": GILLMAN, "school": "Montana", "team_id": "149", "game_id": gid, "opponent": opp,
                "status": "played", "rec": 2, "rec_yds": 15, "rec_td": 0, "rush_att": att, "rush_yds": yds,
                "rush_td": td, "rush_long": 20, "season": 2025, "game_date": date(2025, 11, d),
                "kickoff_at": datetime(2025, 11, d, 20, tzinfo=UTC)}
               for r in [_log_rows(GILLMAN, 2025, S25[:1])[0]]
               for gid, opp, d, att, yds, td in (("401760000", "Idaho", 15, 18, 120, 1),
                                                 ("401760001", "Montana State", 22, 25, 160, 2))]


class LogFake(FakeDB):
    """FakeDB + prospects.game_log, DY-11's columns and the landing's statements."""

    def __init__(self, *, game_log: list[dict] | None = GAME_LOG + GILLMAN_LOG, cols: dict | None = None,
                 film: list[dict] | None = None, pins: list[dict] | None = None, film_fail: bool = False,
                 consensus: dict[str, int] | None = None, **kw):
        super().__init__(film=FILM + SMITH_FILM if film is None else film, pins=pins, **kw)
        self.cols = DY11 if cols is None else cols
        self.game_log = game_log
        self.film_fail = film_fail
        self.consensus = consensus

    def query(self, sql: str, params: tuple = (), *, ttl=None) -> pd.DataFrame:
        if sql == CL.GAME_LOG_SQL:
            self.calls.append(sql)
            if self.game_log is None:
                raise psycopg.errors.UndefinedTable('relation "prospects.game_log" does not exist')
            rows = [r for r in self.game_log if r["class_year"] == params[0] and r["athlete_id"] == params[1]]
            rows.sort(key=lambda r: (r["season"], r["kickoff_at"], r["game_id"]))
            return pd.DataFrame(rows)
        if self.film_fail and "film." in sql:
            self.calls.append(sql)
            raise psycopg.errors.UndefinedTable('relation "film.published_prospect" does not exist')
        if "from film.published_pin" in sql and sql not in (PR.PIN_COUNT_SQL, PR.PIN_FILM_SQL):
            self.calls.append(sql)
            if self.pins is None:
                raise psycopg.errors.UndefinedTable('relation "film.published_pin" does not exist')
            pins = [p for p in self.pins if p["class_year"] == params[0] and (len(params) < 2 or p["athlete_id"] == params[1])]
            return pd.DataFrame(pins, columns=["athlete_id", "video_id", "title", "channel_title", "channel_id",
                                               "published_at", "duration_s", "embed", "clip_kind"])
        if sql.startswith("with ps as"):
            return self._landing(sql, params)
        if sql == CL.LANDING_FACETS_SQL:
            self.calls.append(sql)
            board = {(r["class_year"], r["athlete_id"]): r for r in self.rows if not r["hidden"]}
            out = {(f["class_year"], board[(f["class_year"], f["athlete_id"])]["position"],
                    board[(f["class_year"], f["athlete_id"])]["school"], f["season"], f["athlete_id"])
                   for f in self.film if (f["class_year"], f["athlete_id"]) in board and f["season"] is not None}
            return pd.DataFrame(sorted(out), columns=["class_year", "position", "school", "season", "athlete_id"])
        if sql == CL.SCHOOLS_SQL:
            self.calls.append(sql)
            if self.game_log is None:
                raise psycopg.errors.UndefinedTable('relation "prospects.game_log" does not exist')
            got: dict = {}
            for r in self.game_log:
                got.setdefault((r["class_year"], r["athlete_id"], r["season"]), set()).add(r["school"])
            return pd.DataFrame([{"class_year": k[0], "athlete_id": k[1], "season": k[2], "schools": sorted(v)}
                                 for k, v in got.items()], columns=["class_year", "athlete_id", "season", "schools"])
        if "f.clip_kind = 'season_reel' and f.athlete_id = any(%s)" in sql:
            self.calls.append(sql)
            return pd.DataFrame([f for f in self.film if f.get("clip_kind") == "season_reel" and f["athlete_id"] in params[0]])
        return super().query(sql, params, ttl=ttl)

    def _landing(self, sql: str, params: tuple) -> pd.DataFrame:
        self.calls.append(sql)
        ranked = "prospects.consensus_rankings" in sql
        if ranked and self.consensus is None:
            raise psycopg.errors.UndefinedTable('relation "prospects.consensus_rankings" does not exist')
        board = {(r["class_year"], r["athlete_id"]): r for r in self.rows if not r["hidden"]}
        clip = "f.clip_kind" in sql
        ps: dict = {}
        for f in self.film:
            k = (f["class_year"], f["athlete_id"], f["season"])
            if k[2] is None or k[:2] not in board:
                continue
            e = ps.setdefault(k, {"has_reel": False, "games": set(), "videos": set()})
            ck = f.get("clip_kind") if clip else None
            e["has_reel"] |= ck == "season_reel"
            if f.get("game_id") and (ck == "player_game" or (ck is None and f.get("scope") not in ("season", "multi_game"))):
                e["games"].add(f["game_id"])
            e["videos"].add(f["video_id"])
        p = list(params[1:] if ranked else params)
        where = sql.rsplit(" where ", 1)[1].split(" order by ")[0]
        rows = []
        for (cy, aid, sea), e in ps.items():
            b = board[(cy, aid)]
            rows.append({"class_year": cy, "athlete_id": aid, "season": sea, "has_reel": e["has_reel"],
                         "games_with_film": len(e["games"]), "uploads": len(e["videos"]), "name": b["name"],
                         "position": b["position"], "school": b["school"], "highlight_url": b.get("highlight_url"),
                         "consensus_rank": (self.consensus or {}).get(aid), "our_rank": b["our_rank"],
                         "seed_rank": b["seed_rank"]})
        if "unnest(%s::int[]" in where:
            keys = set(zip(p.pop(0), p.pop(0), p.pop(0), strict=True))
            rows = [r for r in rows if (r["class_year"], r["athlete_id"], r["season"]) in keys]
        for frag, key in (("ps.class_year = %s", "class_year"), ("b.position = %s", "position"),
                          ("ps.season = %s", "season"),
                          ("concat_ws(' ', b.name, b.school)", "q")):
            if frag in where:
                val = p.pop(0)
                if key == "q":
                    rows = [r for r in rows if val.strip("%") in f"{r['name']} {r['school']}".lower()]
                else:
                    rows = [r for r in rows if r[key] == val]
        if sql.startswith("with ps as") and "select count(*) as n" in sql:
            return pd.DataFrame({"n": [len(rows)]})
        rows.sort(key=lambda r: (r["season"] is None, -(r["season"] or 0)))
        rows.sort(key=lambda r: r["name"])
        rows.sort(key=lambda r: (r["consensus_rank"] is None, r["consensus_rank"] or 0, r["our_rank"] is None,
                                 r["our_rank"] or 0, r["seed_rank"] or 0))
        rows.sort(key=lambda r: not r["has_reel"])
        limit, offset = p[-2:]
        return pd.DataFrame([{**r, "total_n": len(rows)} for r in rows[offset:offset + limit]])


def _use(monkeypatch, f: FakeDB) -> FakeDB:
    monkeypatch.setattr(db, "query", f.query)
    monkeypatch.setattr(db, "scalar", f.scalar)
    PR.clear()
    return f


@pytest.fixture
def fake(monkeypatch):
    f = _use(monkeypatch, LogFake())
    yield f
    PR.clear()


def _row(d: dict, opponent: str) -> dict:
    return next(r for r in d["rows"] if r["opponent"] == opponent)


LOG_KEYS = {"available", "class_year", "athlete_id", "player", "seasons", "season", "season_explicit", "featured",
            "older_reel", "newer_game_log", "totals", "line", "extra", "rows", "counts", "other_film",
            "stats_available", "film_available", "words"}
ROW_KEYS = {"game_id", "date", "kickoff_at", "week", "phase", "round", "home_away", "opponent", "opponent_id", "school",
            "status", "status_words", "result", "stats", "film"}


# ------------------------------------------------------------------------------------------- the default answer
def test_the_featured_reel_is_2025_with_the_2026_game_log_apart(client, fake):
    r = client.get(LOG)
    assert r.status_code == 200, r.text
    d = r.json()
    assert set(d) == LOG_KEYS and d["available"] is True
    assert d["player"] == {"name": "Jeremiah Smith", "position": "WR", "school": "Ohio State", "class_year": 2027,
                           "athlete_id": SMITH, "path": f"/prospects/2027/{SMITH}-jeremiah-smith"}
    assert d["season"] == 2025 and d["season_explicit"] is False
    f = d["featured"]
    assert f["season"] == 2025 and f["item"]["video_id"] == REEL25 and f["link_only"] is False
    assert f["item"]["channel"] == "CFB ON FOX" and f["item"]["channel_url"] == f"https://www.youtube.com/channel/{FOX}"
    assert f["item"]["clip_kind"] == "season_reel" and f["item"]["section"] == "season" and f["alternates"] == []
    assert d["newer_game_log"] == {"season": 2026, "games_with_film": 2}          # Michigan, Indiana; not Northwestern
    assert d["older_reel"] is None
    assert d["line"] == ["rec", "rec_yds", "rec_td"]
    assert d["extra"] == ["targets", "rec_long", "rush_att", "rush_yds", "rush_td"]
    assert d["stats_available"] is True and d["film_available"] is True
    assert d["seasons"] == [
        {"season": 2026, "schools": ["Ohio State"], "has_reel": False, "games_with_film": 2, "games_with_stats": 12,
         "schedule_games": 12},
        {"season": 2025, "schools": ["Ohio State"], "has_reel": True, "games_with_film": 2, "games_with_stats": 13,
         "schedule_games": 14}]


def test_the_2025_rows_are_the_schedule_in_order(client, fake):
    d = client.get(LOG).json()
    rows = d["rows"]
    assert all(set(r) == ROW_KEYS for r in rows)
    assert [r["opponent"] for r in rows] == [g[7] for g in S25]
    assert [r["date"] for r in rows][-3:] == ["2025-11-29", "2025-12-06", "2025-12-31"]   # New York dates
    assert _row(d, "UCLA")["date"] == "2025-11-15"
    w = _row(d, "Washington")
    assert w["home_away"] == "away" and w["status"] == "played"
    assert w["result"] == {"outcome": "W", "team_points": 24, "opp_points": 6}
    assert (w["stats"]["rec"], w["stats"]["rec_yds"], w["stats"]["rec_td"]) == (8, 81, 1)
    assert w["film"]["lead"]["video_id"] == WASH and w["film"]["lead"]["section"] == "game"
    assert w["film"]["lead"]["channel_id"] == JUNKIES and w["film"]["lead"]["game_date"] == "2025-09-27"
    assert w["film"]["lead"]["match_reason"].startswith("unique: opponent washington")
    assert w["film"]["player_videos"] == 1 and w["film"]["condensed"] == [] and w["film"]["condensed_videos"] == 0
    assert _row(d, "Minnesota")["film"]["lead"]["video_id"] == MINN
    ru = _row(d, "Rutgers")
    assert ru["status"] == "no_stats" and ru["stats"] is None and ru["result"]["outcome"] == "W"
    assert ru["status_words"] == "No stat line" and w["status_words"] == "Final"
    assert ru["film"] == {"lead": None, "sources": [], "condensed": [], "player_videos": 0, "condensed_videos": 0}
    ind = _row(d, "Indiana")
    assert ind["round"] == "Big Ten Championship" and ind["home_away"] == "neutral"
    assert ind["result"] == {"outcome": "L", "team_points": 10, "opp_points": 13}
    mia = _row(d, "Miami")
    assert mia["phase"] == "post" and mia["round"] == "CFP Quarterfinal · Cotton Bowl" and mia["stats"]["rec_yds"] == 157
    assert mia["kickoff_at"].startswith("2026-01-01T00:30")


def test_the_totals_are_the_box_rows_summed(client, fake):
    d = client.get(LOG).json()
    t = d["totals"]
    assert t["season"] == 2025 and t["games_with_stats"] == 13
    assert (t["stats"]["rec"], t["stats"]["rec_yds"], t["stats"]["rec_td"]) == (87, 1243, 12)
    assert t["stats"]["targets"] is None                                             # no source: unknown, not zero
    assert t["stats"]["pass_yds"] == 0                                               # no box row: 0 in the sum
    assert t["source"]["name"] == "cfbfastR-cfb-data" and t["source"]["licence"] == "CC BY 4.0"
    assert "13 game box scores" in t["source"]["words"] and "1 completed game without a stat line" in t["source"]["words"]
    assert d["counts"] == {"schedule_games": 14, "games_with_stats": 13, "games_with_film": 2, "player_uploads": 2,
                           "condensed_uploads": 0, "unresolved": 0}
    assert d["other_film"] == [] and d["words"] == "2 of 13 games with stats have his film."


# ------------------------------------------------------------------------------------------- an explicit season
def test_season_2026_without_a_reel_keeps_its_year(client, fake):
    d = client.get(LOG + "?season=2026").json()
    assert d["season"] == 2026 and d["season_explicit"] is True
    assert d["featured"] is None and d["newer_game_log"] is None
    assert d["older_reel"]["season"] == 2025 and d["older_reel"]["item"]["video_id"] == REEL25
    assert len(d["rows"]) == 12 and all(r["date"].startswith("2026") for r in d["rows"])
    m = _row(d, "Michigan")
    assert m["game_id"] == "401858540" and m["film"]["player_videos"] == 2
    assert [x["video_id"] for x in m["film"]["sources"]] == ["smith26mich", "smith26mic2"]   # every target leads
    assert m["film"]["lead"]["coverage"] == "every_target"
    nw = _row(d, "Northwestern")
    assert nw["film"]["lead"] is None and nw["film"]["sources"] == []
    assert [x["video_id"] for x in nw["film"]["condensed"]] == ["osu26nwcond"] and nw["film"]["condensed_videos"] == 1
    assert nw["film"]["condensed"][0]["section"] == "condensed"
    assert _row(d, "Indiana")["film"]["lead"]["video_id"] == "smith26indy"
    assert d["counts"]["games_with_film"] == 2 and d["counts"]["condensed_uploads"] == 1          # condensed never counts
    assert d["counts"]["player_uploads"] == 3 and d["counts"]["unresolved"] == 1
    assert [x["video_id"] for x in d["other_film"]] == ["smith26what"] and d["other_film"][0]["section"] == "other"
    t = d["totals"]
    assert (t["stats"]["rec"], t["stats"]["rec_yds"], t["stats"]["rec_td"]) == (94, 1572, 20) and t["games_with_stats"] == 12
    e = client.get(LOG + "?season=2025").json()
    assert e["season_explicit"] is True and e["featured"]["item"]["video_id"] == REEL25
    assert e["newer_game_log"] == {"season": 2026, "games_with_film": 2}


def test_an_eligible_2026_reel_takes_over(client, monkeypatch):
    reel26 = _film("smith26reel", season=2026, clip="season_reel", channel=("CFB ON FOX", FOX),
                   title="Jeremiah Smith 2026 Season Highlights", published=datetime(2026, 12, 10, tzinfo=UTC))
    part = _film("smith26half", season=2026, clip="partial_season", title="Jeremiah Smith 2026 season so far",
                 published=datetime(2026, 10, 25, tzinfo=UTC), playback="confirmed")
    _use(monkeypatch, LogFake(film=FILM + SMITH_FILM + [reel26, part]))
    d = client.get(LOG).json()
    assert d["season"] == 2026 and d["featured"]["season"] == 2026 and d["featured"]["item"]["video_id"] == "smith26reel"
    assert d["newer_game_log"] is None and d["older_reel"] is None
    assert "smith26half" in [x["video_id"] for x in d["other_film"]]                    # partial season: never featured
    row = next(r for r in client.get("/api/prospects").json()["rows"] if r["athlete_id"] == SMITH)
    assert row["reel"] == {"season": 2026, "video_id": "smith26reel"}
    PR.clear()


def test_a_restricted_reel_never_leads_a_playable_one(client, monkeypatch):
    bad26 = _film("smith26lock", season=2026, clip="season_reel", playback="restricted", embed=False,
                  title="Jeremiah Smith 2026 Season Highlights (embedding off)")
    _use(monkeypatch, LogFake(film=FILM + SMITH_FILM + [bad26]))
    d = client.get(LOG).json()
    assert d["featured"]["item"]["video_id"] == REEL25 and d["featured"]["season"] == 2025
    # nothing playable at all: the restricted reel leads, link-only
    only = [f for f in SMITH_FILM if f["video_id"] != REEL25] + [bad26]
    _use(monkeypatch, LogFake(film=FILM + only))
    d = client.get(LOG).json()
    f = d["featured"]
    assert f["item"]["video_id"] == "smith26lock" and f["link_only"] is True and f["item"]["embed"] is False
    assert f["item"]["embed_url"] is None and f["item"]["watch_url"].endswith("smith26lock")
    PR.clear()


def test_an_explicit_video_always_wins(client, fake):
    d = client.get(LOG + f"?v={WASH}").json()
    assert d["featured"]["item"]["video_id"] == WASH and d["featured"]["season"] == 2025 and d["season"] == 2025
    assert client.get(LOG + "?v=not-a-video-id-at-all").status_code == 400


def test_the_rule_pinned_then_confirmed_then_priority():
    who = FI.player(class_year=2027, athlete_id="1")
    mk = lambda vid, **kw: FI.film_item(_film(vid, season=2025, clip="season_reel", **kw), level="college", who=who)  # noqa: E731
    a, b, c = mk("reelaaaaaaa"), mk("reelbbbbbbb", playback="confirmed"), mk("reelccccccc", source_priority=10)
    assert CL.featured([a, c, b])["item"]["video_id"] == "reelbbbbbbb"                 # confirmed before untested
    assert CL.featured([a, c])["item"]["video_id"] == "reelccccccc"                    # then the uploader's priority
    assert CL.featured([a, c], priority={"reelaaaaaaa": 1})["item"]["video_id"] == "reelaaaaaaa"
    assert CL.featured([a, b, c], pinned={"reelaaaaaaa"})["item"]["video_id"] == "reelaaaaaaa"   # a pinned reel first
    g = FI.film_item(_film("gamepinned1", season=2026, clip="player_game", game="401858540"), level="college", who=who)
    assert CL.featured([a, g], pinned={"gamepinned1"})["item"]["video_id"] == "reelaaaaaaa"  # a pinned game clip: no
    assert CL.featured([g]) is None
    old = FI.film_item(_film("oldviewreel", season=2025, clip=None), level="college", who=who)
    assert old["clip_kind"] is None and CL.featured([old]) is None                     # nothing derived before DY-11


def test_a_pinned_reel_from_published_pin(client, monkeypatch):
    rows = [dict(r) for r in FakeDB().rows]
    for r in rows:
        if r["athlete_id"] == SMITH:
            r["highlight_url"] = "https://youtu.be/pinnedreel1"
    pins = [{"class_year": 2027, "athlete_id": SMITH, "video_id": "pinnedreel1", "title": "Smith 2025 film",
             "channel_title": "Pin Guy", "channel_id": CUTS, "published_at": datetime(2026, 2, 3, tzinfo=UTC),
             "duration_s": 300, "embed": True, "clip_kind": "season_reel"}]
    _use(monkeypatch, LogFake(rows=rows, pins=pins))
    d = client.get(LOG).json()
    assert d["featured"]["item"]["video_id"] == "pinnedreel1" and d["featured"]["item"]["kind"] == "pin"
    assert d["featured"]["season"] == 2025                                     # a February upload: the season before
    assert [x["video_id"] for x in d["featured"]["alternates"]] == [REEL25]
    row = next(r for r in client.get("/api/prospects").json()["rows"] if r["athlete_id"] == SMITH)
    assert row["reel"] == {"season": 2025, "video_id": "pinnedreel1"}
    PR.clear()


# ------------------------------------------------------------------------------------------- one side missing
def test_a_player_with_no_reel(client, fake):
    d = client.get(f"/api/prospects/2027/{GILLMAN}/log").json()
    assert d["featured"] is None and d["older_reel"] is None and d["newer_game_log"] is None
    assert d["season"] == 2025 and d["line"] == ["rush_att", "rush_yds", "rush_td"]
    assert d["extra"] == ["rec", "rec_yds", "rec_td"]
    ms = _row(d, "Montana State")
    assert ms["film"]["lead"]["video_id"] == "gillman2025" and ms["stats"]["rush_yds"] == 160
    assert _row(d, "Idaho")["film"]["lead"] is None
    assert d["counts"]["games_with_film"] == 1 and d["totals"]["stats"]["rush_yds"] == 280


def test_film_without_the_game_log(client, monkeypatch):
    _use(monkeypatch, LogFake(game_log=None))
    d = client.get(LOG).json()
    assert d["available"] is True and d["stats_available"] is False and d["film_available"] is True
    assert d["featured"]["item"]["video_id"] == REEL25 and d["season"] == 2025 and d["totals"] is None
    assert [r["opponent"] for r in d["rows"]] == ["Washington", "Minnesota"]          # the filmed games
    assert d["rows"][0]["film"]["lead"]["video_id"] == WASH and d["rows"][0]["stats"] is None
    assert d["rows"][0]["status"] is None and d["rows"][0]["date"] == "2025-09-27"
    assert d["words"].startswith("The schedule and box scores are not available")
    PR.clear()


def test_the_schedule_without_the_film(client, monkeypatch):
    _use(monkeypatch, LogFake(film_fail=True))
    d = client.get(LOG).json()
    assert d["available"] is True and d["film_available"] is False and d["stats_available"] is True
    assert d["featured"] is None and d["season"] == 2026 and len(d["rows"]) == 12    # the latest season with games
    assert all(r["film"]["lead"] is None for r in d["rows"]) and d["totals"]["stats"]["rec"] == 94
    PR.clear()


def test_before_the_dy11_view_nothing_is_derived(client, monkeypatch):
    _use(monkeypatch, LogFake(cols={}))
    d = client.get(LOG).json()
    assert d["featured"] is None and d["season"] == 2026                             # no clip_kind: no reel
    e = client.get(LOG + "?season=2025").json()
    assert _row(e, "Washington")["film"]["lead"]["video_id"] == WASH                 # game ids still match
    assert _row(e, "Washington")["film"]["lead"]["clip_kind"] is None
    sheet = client.get(f"/api/prospects/2027/{SMITH}/film").json()
    assert {x["section"] for x in sheet["items"]} <= {"highlights", "game", "season"}   # DY-8b's sections
    PR.clear()


def test_not_on_the_board_is_404(client, fake):
    for path in ("/api/prospects/2027/9999999/log", "/api/prospects/2027/bad%20id/log", "/api/prospects/1800/1/log"):
        r = client.get(path)
        assert r.status_code == 404 and r.json()["error"], path
    assert client.get(LOG + "?season=1800").status_code == 400


def test_the_board_unreadable_is_unavailable(client, monkeypatch):
    _use(monkeypatch, LogFake(fail=psycopg.OperationalError("down")))
    r = client.get(LOG)
    assert r.status_code == 200 and r.json()["available"] is False
    PR.clear()


def test_cached_per_answer(client, fake):
    client.get(LOG)
    n = len(fake.calls)
    client.get(LOG)
    assert len(fake.calls) == n
    client.get(LOG + "?season=2026")
    assert len(fake.calls) > n


def test_a_null_category_is_a_dash_in_the_row_and_zero_in_the_sum(client, fake):
    d = client.get(LOG).json()
    w = _row(d, "Washington")
    assert w["stats"]["rush_att"] is None and d["totals"]["stats"]["rush_att"] == 3     # 3 games with a rushing row
    assert w["stats"]["pass_att"] is None and d["totals"]["stats"]["pass_att"] == 0


def test_an_upcoming_game_past_its_kickoff_is_result_pending(client, monkeypatch):
    late = [dict(r) for r in GAME_LOG + GILLMAN_LOG]
    nxt = {**GAME_LOG[-1], "game_id": "401858599", "kickoff_at": datetime(2026, 12, 5, 17, tzinfo=UTC),
           "game_date": date(2026, 12, 5), "opponent": "Indiana", "status": "upcoming", "completed": False,
           "result": None, "team_points": None, "opp_points": None, "rec": None, "rec_yds": None, "rec_td": None}
    fut = {**nxt, "game_id": "401858600", "kickoff_at": datetime(2027, 1, 1, 17, tzinfo=UTC),
           "game_date": date(2027, 1, 1), "opponent": "Notre Dame"}
    _use(monkeypatch, LogFake(game_log=late + [nxt, fut]))
    from league_lab import clock
    with clock.pinned("2026-12-19T12:00:00Z"):
        d = client.get(LOG + "?season=2026").json()
    ind = [r for r in d["rows"] if r["game_id"] == "401858599"][0]
    assert ind["status"] == "upcoming" and ind["status_words"] == "Result pending" and ind["result"] is None
    assert _row(d, "Notre Dame")["status_words"] == "Upcoming" and _row(d, "Notre Dame")["stats"] is None
    PR.clear()


# ------------------------------------------------------------------------------------------- the board and the sheet
def test_the_board_carries_the_reel_and_the_filmed_games(client, fake):
    rows = {r["athlete_id"]: r for r in client.get("/api/prospects").json()["rows"]}
    assert rows[SMITH]["reel"] == {"season": 2025, "video_id": REEL25}
    assert rows[SMITH]["film_games"] == 4                       # 2 in 2025, 2 in 2026; condensed and unresolved never
    assert rows[GILLMAN]["reel"] is None and rows[GILLMAN]["film_games"] == 1
    assert rows["5220473"]["reel"] is None                      # DY-8b rows without a clip_kind: nothing derived
    assert all("reel" in r and "film_games" in r for r in rows.values())


def test_the_sheet_sections_follow_the_clip_kind(client, fake):
    d = client.get(f"/api/prospects/2027/{SMITH}/film").json()
    by = {x["video_id"]: x["section"] for x in d["items"]}
    assert by[REEL25] == "season" and by[WASH] == "game" and by["osu26nwcond"] == "condensed"
    assert by["smith26what"] == "other" and d["condensed"] == 1 and d["other"] == 1


# ------------------------------------------------------------------------------------------- the Film Room landing
def test_the_landing_one_result_per_player_season(client, fake):
    r = client.get("/api/film/prospects")
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["available"] is True and d["page"] == 1 and d["per_page"] == 24
    keys = [(x["player"]["athlete_id"], x["season"]) for x in d["items"]]
    assert keys[0] == (SMITH, 2025)                                                  # the reel first
    assert set(keys) == {(SMITH, 2025), (SMITH, 2026), (GILLMAN, 2025), ("5220473", 2026)} and d["total"] == 4
    top = d["items"][0]
    assert top["reel"]["video_id"] == REEL25 and top["games_with_film"] == 2 and top["uploads"] == 3
    assert top["log_path"] == f"/api/prospects/2027/{SMITH}/log?season=2025"
    assert top["player"]["path"] == f"/prospects/2027/{SMITH}-jeremiah-smith" and top["school"] == "Ohio State"
    s26 = next(x for x in d["items"] if x["season"] == 2026 and x["player"]["athlete_id"] == SMITH)
    assert s26["reel"] is None and s26["games_with_film"] == 2 and s26["uploads"] == 5
    assert d["facets"]["class_years"] == [2027] and d["facets"]["seasons"] == [2026, 2025]
    assert set(d["facets"]["positions"]) == {x["player"]["position"] for x in d["items"]}
    assert set(d["facets"]["schools"]) == {x["school"] for x in d["items"]} >= {"Ohio State", "Montana"}


def test_the_landing_orders_by_the_consensus_and_filters(client, monkeypatch):
    _use(monkeypatch, LogFake(consensus={GILLMAN: 1, SMITH: 2, "5220473": 3}))
    d = client.get("/api/film/prospects").json()
    keys = [(x["player"]["athlete_id"], x["season"]) for x in d["items"]]
    assert keys == [(SMITH, 2025), (GILLMAN, 2025), (SMITH, 2026), ("5220473", 2026)]
    assert d["items"][1]["consensus_rank"] == 1
    d = client.get("/api/film/prospects?position=WR&season=2026").json()
    assert [(x["player"]["athlete_id"], x["season"]) for x in d["items"]] == [(SMITH, 2026)]
    d = client.get("/api/film/prospects?school=ohio%20state&q=smith&class_year=2027").json()
    assert d["total"] == 2 and d["filters"] == {"class_year": 2027, "school": "ohio state", "q": "smith"}
    d = client.get("/api/film/prospects?per_page=1&page=2").json()
    assert d["total"] == 4 and len(d["items"]) == 1 and d["items"][0]["player"]["athlete_id"] == GILLMAN
    d = client.get("/api/film/prospects?per_page=2&page=9").json()
    assert d["items"] == [] and d["total"] == 4
    for bad in ("season=1800", "position=W%20R", "class_year=1"):
        assert client.get(f"/api/film/prospects?{bad}").status_code == 400, bad
    PR.clear()


def _transfer() -> LogFake:
    """Smith was at Miami in 2025 (his log says so) and has a reel of 2024, a season with no game on record."""
    log = [{**r, "school": "Miami"} if r["season"] == 2025 and r["athlete_id"] == SMITH else r for r in GAME_LOG + GILLMAN_LOG]
    reel = next(f for f in SMITH_FILM if f["video_id"] == REEL25)
    return LogFake(game_log=log, film=FILM + [f for f in SMITH_FILM if f["video_id"] != REEL25]
                   + [{**reel, "video_id": "oldreel2024", "season": 2024, "published_at": reel["published_at"].replace(year=2025)}])


def test_a_past_season_has_that_seasons_school(client, monkeypatch):
    _use(monkeypatch, _transfer())
    d = client.get("/api/film/prospects").json()
    got = {x["season"]: x["school"] for x in d["items"] if x["player"]["athlete_id"] == SMITH}
    assert got == {2026: "Ohio State", 2025: "Miami", 2024: None}                   # 2024: not known, never today's
    assert "Miami" in d["facets"]["schools"]
    m = client.get("/api/film/prospects?school=miami").json()
    assert [(x["player"]["athlete_id"], x["season"]) for x in m["items"]] == [(SMITH, 2025)]
    o = client.get("/api/film/prospects?school=Ohio%20State").json()
    assert [(x["player"]["athlete_id"], x["season"]) for x in o["items"]] == [(SMITH, 2026)]
    assert client.get("/api/film/prospects?school=nowhere").json()["total"] == 0
    s = {x["season"]: x["schools"] for x in client.get(LOG).json()["seasons"]}
    assert s == {2026: ["Ohio State"], 2025: ["Miami"], 2024: []}
    PR.clear()


def test_a_reel_of_a_season_without_games_opens_the_latest_season_with_games(client, monkeypatch):
    _use(monkeypatch, _transfer())
    d = client.get(LOG).json()
    assert d["season"] == 2026 and d["season_explicit"] is False and len(d["rows"]) == 12
    assert d["featured"] is None and d["older_reel"]["season"] == 2024
    assert d["older_reel"]["item"]["video_id"] == "oldreel2024"
    assert client.get(LOG + "?v=oldreel2024").json()["season"] == 2024              # a link to the reel itself
    PR.clear()


def test_the_landing_sql_ranks_before_the_page(fake):
    where, params, _n = CL.landing_filters(position="wr", season=2025, q="O’Neil'; drop")
    sql = CL.landing_sql(where)
    assert sql.index("order by coalesce(ps.has_reel, false) desc, rk.consensus_rank") < sql.index("limit %s offset %s")
    assert "drop" not in sql and params == ("WR", 2025, "%o'neil'; drop%")


def test_the_landing_without_film_is_unavailable(client, monkeypatch):
    _use(monkeypatch, LogFake(film_fail=True))
    d = client.get("/api/film/prospects").json()
    assert d["available"] is False and d["items"] == [] and d["words"] == FA.UNAVAILABLE_WORDS
    PR.clear()


def test_the_buckets_and_no_hardcoded_player():
    assert ratelimit.bucket_for("GET", LOG, "") == "read"
    assert ratelimit.bucket_for("GET", "/api/film/prospects", "") == "read"
    src = inspect.getsource(CL)
    assert SMITH not in src and "Smith" not in src and "Ohio State" not in src


# ------------------------------------------------------------------------------------------- the web's fixtures
def test_record_e2e_answers(client, fake):
    """web/fixtures/college_log_2027_5079720.json (Smith, the default answer: 2025 with its reel), college_log_2027_5079720_2026.json
    (?season=2026: no reel, the older 2025 reel offered) and film_prospects.json (the College Film Room landing)."""
    out = {"college_log_2027_5079720.json": LOG, "college_log_2027_5079720_2026.json": LOG + "?season=2026",
           "film_prospects.json": "/api/film/prospects"}
    for name, path in out.items():
        r = client.get(path)
        assert r.status_code == 200 and r.json()["available"] is True, path
        (ROOT / "web" / "fixtures" / name).write_text(json.dumps(r.json(), separators=(",", ":")) + "\n")


def test_an_explicit_season_with_no_games_says_so_in_words(client, fake):
    d = client.get(LOG + "?season=2019").json()
    assert d["season"] == 2019 and d["season_explicit"] and d["rows"] == [] and d["featured"] is None
    assert d["older_reel"] is None                    # the 2025 reel is not older than 2019: never offered as such
    assert d["words"].startswith("No 2019 games on record for Jeremiah Smith. Seasons with games: ")
