"""DY-7 (Iteration 39): ``GET /api/prospects`` (league_lab_api/prospects.py) on the fixture rows of ``prospects.board``
(api/tests/fixtures/ff/prospects_board.csv: the real 2027 seed's top 80 with a few hand columns) through a stand-in for
``db.query`` — no database, no network: our order, the hidden row, the position filter, the words, the unavailable
cases, the bucket, and the recording the web's fixture e2e replays."""

from __future__ import annotations

import csv
import json
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd
import psycopg
import pytest

from league_lab_api import db, ratelimit
from league_lab_api import film_api as FA
from league_lab_api import prospects as PR
from league_lab_api.settings import ROOT

from .conftest import SLEEPER_FIXTURES

ROUTE = "/api/prospects"
FF = SLEEPER_FIXTURES.with_name("ff")
INTS = {"class_year", "year", "height_in", "weight_lb", "season", "games", "pass_cmp", "pass_att", "pass_yds", "pass_td",
        "pass_int", "rush_att", "rush_yds", "rush_td", "rec", "rec_yds", "rec_td", "seed_rank", "seed_pos_rank", "our_rank"}


def _rows() -> list[dict]:
    out = []
    with (FF / "prospects_board.csv").open(newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            d: dict = {}
            for k, v in r.items():
                if v == "":
                    d[k] = None
                elif k in INTS:
                    d[k] = int(v)
                elif k in ("points", "ppg"):
                    d[k] = float(v)
                elif k == "hidden":
                    d[k] = v == "True"
                elif k in ("seeded_at", "updated_at"):
                    d[k] = datetime.fromisoformat(v.replace("+00", "+00:00")).astimezone(UTC)
                else:
                    d[k] = v
            out.append(d)
    return out


# DY-8: approved film of the board's top row (Jackson Gutierrez, 5220473): one repeats his hand-picked tape, one is a
# game cutup with jump points whose coverage nobody verified, one is link-only (the owner turned embedding off)
FILM = [
    {"class_year": 2027, "athlete_id": "5220473", "video_id": "abcdefghijk", "season": 2026, "phase": "regular",
     "opponent": None, "scope": "season", "coverage": "highlights", "coverage_verified": False, "featured_priority": None,
     "title": "Jackson Gutierrez 2026 Highlights", "channel_title": "Some Cutups", "channel_id": "UC" + "a" * 22,
     "published_at": datetime(2026, 12, 1, tzinfo=UTC), "duration_s": 512, "embed": True, "markers": "[]"},
    {"class_year": 2027, "athlete_id": "5220473", "video_id": "gamefilm001", "season": 2026, "phase": "regular",
     "opponent": "Army", "scope": "game", "coverage": "every_dropback", "coverage_verified": False, "featured_priority": 1,
     "title": "Jackson Gutierrez vs Army 2026 | Every Dropback", "channel_title": "Some Cutups", "channel_id": "UC" + "a" * 22,
     "published_at": datetime(2026, 12, 14, tzinfo=UTC), "duration_s": 3727, "embed": True,
     "markers": '[{"start_s": 0, "label": "First drive"}, {"start_s": 231, "label": "Rushing TD"}]'},
    {"class_year": 2027, "athlete_id": "5220473", "video_id": "linkonly001", "season": 2026, "phase": "post",
     "opponent": "Memphis", "scope": "game", "coverage": "every_touch", "coverage_verified": True, "featured_priority": None,
     "title": "Jackson Gutierrez bowl game: every touch", "channel_title": "Other Tape", "channel_id": None,
     "published_at": datetime(2026, 12, 10, tzinfo=UTC), "duration_s": 900, "embed": False, "markers": []},
]


class FakeDB:
    """``db.query`` / ``db.scalar`` on the fixture rows: the three statements the module runs."""

    def __init__(self, rows: list[dict] | None = None, fail: Exception | None = None, no_tapes: bool = False,
                 film: list[dict] | None = None, no_film: bool = False, pins: list[dict] | None = None):
        self.rows = _rows() if rows is None else rows
        self.fail = fail
        self.no_tapes = no_tapes       # the table as it shipped: no highlight_url column yet
        self.film = FILM if film is None else film   # DY-8: film.published_prospect's rows
        self.no_film = no_film         # DY-8: the film schema is not there yet
        self.pins = pins               # DY-8b: film.published_pin's rows; None = the view is not there yet
        self.calls: list[str] = []

    def query(self, sql: str, params: tuple = (), *, ttl=None) -> pd.DataFrame:
        self.calls.append(sql)
        if self.fail:
            raise self.fail
        if sql in (PR.ROWS_SQL, PR.ROWS_SQL_BEFORE_BOX) and self.no_tapes:
            raise psycopg.errors.UndefinedColumn('column "highlight_url" does not exist')
        if sql in (PR.ROWS_SQL, PR.ROWS_SQL_BEFORE_BOX, PR.ROWS_SQL_BEFORE_TAPES):
            rows = [r for r in self.rows if r["class_year"] == params[0] and not r["hidden"]]
            if sql == PR.ROWS_SQL_BEFORE_TAPES:
                rows = [{k: v for k, v in r.items() if k != "highlight_url"} for r in rows]
            rows.sort(key=lambda r: (r["our_rank"] is None, r["our_rank"] or 0, r["seed_rank"] is None,
                                     r["seed_rank"] or 0))
            return pd.DataFrame(rows)
        if sql == PR.RK_PUBLICATION_SQL:                       # ---- DY-12: no switch row (the consensus is public)
            return pd.DataFrame(columns=["consensus_public"])
        if sql == PR.RK_CONSENSUS_SQL:                         # ---- DY-9: no rankings loaded (test_dy9 loads them)
            return pd.DataFrame(columns=["player_key", "ranking_format", "consensus_rank", "snapshot_date"])
        if sql == FA.COLS_SQL:                                  # ---- DY-8b round 3 / DY-11: no optional column
            return pd.DataFrame([(t, c) for t, cs in getattr(self, "cols", {}).items() for c in cs],
                                columns=["table_name", "column_name"])
        class_film = "from film.published_prospect\n where class_year = %s\n order by athlete_id" in sql   # DY-11
        one_film = "from film.published_prospect\n where class_year = %s and athlete_id = %s" in sql
        if sql in (PR.FILM_COUNT_SQL, PR.FILM_SQL) or class_film or one_film:          # ---- DY-8
            if self.no_film:
                raise psycopg.errors.UndefinedTable('relation "film.published_prospect" does not exist')
            hidden = {(r["class_year"], r["athlete_id"]) for r in self.rows if r["hidden"]}
            film = [f for f in self.film if f["class_year"] == params[0] and (f["class_year"], f["athlete_id"]) not in hidden]
            if sql == PR.FILM_COUNT_SQL:
                pairs = sorted({(f["athlete_id"], f["video_id"]) for f in film})
                return pd.DataFrame(pairs, columns=["athlete_id", "video_id"])
            cols = ["video_id", "season", "phase", "week", "game_id", "opponent", "scope", "coverage",
                    "coverage_verified", "featured_priority", "title", "channel_title", "channel_id", "published_at",
                    "duration_s", "embed", "markers"]
            if sql != PR.FILM_SQL and not class_film:     # DY-11's extended read: every extra column the rows carry
                cols += sorted({k for f in film for k in f} - set(cols) - {"class_year", "athlete_id"})
            if class_film:
                return pd.DataFrame(film, columns=["athlete_id"] + cols + sorted(
                    {k for f in film for k in f} - set(cols) - {"class_year", "athlete_id"}))
            film = [f for f in film if f["athlete_id"] == params[1]]
            film.sort(key=lambda f: (f["featured_priority"] is None, f["featured_priority"] or 0, -f["published_at"].timestamp()))
            return pd.DataFrame(film, columns=cols)
        if sql in (PR.PIN_COUNT_SQL, PR.PIN_FILM_SQL):         # ---- DY-8b
            if self.no_film or self.pins is None:
                raise psycopg.errors.UndefinedTable('relation "film.published_pin" does not exist')
            pins = [p for p in self.pins if p["class_year"] == params[0]]
            if sql == PR.PIN_COUNT_SQL:
                return pd.DataFrame(pins, columns=["athlete_id", "video_id"])
            return pd.DataFrame([p for p in pins if p["athlete_id"] == params[1]],
                                columns=["video_id", "title", "channel_title", "channel_id", "published_at",
                                         "duration_s", "embed"])
        if sql == PR.PIN_SQL:
            rows = [r for r in self.rows if r["class_year"] == params[0] and r["athlete_id"] == params[1] and not r["hidden"]]
            return pd.DataFrame([{"name": r["name"], "position": r["position"], "school": r["school"],
                                  "highlight_url": r.get("highlight_url")} for r in rows],
                                columns=["name", "position", "school", "highlight_url"])
        if sql == PR.CLASS_SQL:
            return pd.DataFrame({"class_year": [max((r["class_year"] for r in self.rows), default=None)]})
        if sql == PR.CLASSES_SQL:
            return pd.DataFrame({"class_year": sorted({r["class_year"] for r in self.rows}, reverse=True)})
        if sql == PR.RUN_SQL:
            if not any(r["class_year"] == params[0] for r in self.rows):
                return pd.DataFrame(columns=["season", "rows", "seeded_at"])
            return pd.DataFrame({"season": [2026], "rows": [1952],
                                 "seeded_at": [datetime(2026, 12, 16, 6, 10, tzinfo=UTC)]})
        raise AssertionError(sql)

    def scalar(self, sql: str, params: tuple = ()):
        df = self.query(sql, params)
        return None if df.empty else df.iloc[0, 0]


@pytest.fixture
def fake(monkeypatch):
    f = FakeDB()
    monkeypatch.setattr(db, "query", f.query)
    monkeypatch.setattr(db, "scalar", f.scalar)
    PR.clear()
    yield f
    PR.clear()


def test_the_bucket_is_research():
    assert ratelimit.bucket_for("GET", ROUTE, "") == "research"
    assert ratelimit.bucket_for("GET", ROUTE, "class_year=2027&position=QB") == "research"


def test_our_order_first_then_the_seed(client, fake):
    r = client.get(ROUTE)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["available"] is True and d["class_year"] == 2027 and d["season"] == 2026 and d["position"] == "ALL"
    rows = d["rows"]
    assert d["total"] == len(rows) == 79                                     # 80 in the table, one hidden
    assert [x["rank"] for x in rows] == list(range(1, 80))
    assert [x["our_rank"] for x in rows[:5]] == [1, 2, 3, 3, 5]              # our ranks first, the tie kept
    assert [x["seed_rank"] for x in rows[:5]] == [5, 8, 4, 16, 7]            # the tie broken by the seed
    assert all(x["ranked"] for x in rows[:5]) and not any(x["ranked"] for x in rows[5:])
    assert [x["seed_rank"] for x in rows[5:9]] == [1, 3, 6, 9]               # then the seed order, the hidden (2) gone
    assert d["n_ranked"] == 5 and not any(x["seed_rank"] == 2 for x in rows)
    top = rows[0]
    assert top["name"] == "Jackson Gutierrez" and top["position"] == "QB" and top["school"] == "Navy"
    assert top["level"] == "FBS" and top["year_word"] == "JR" and top["eligible"] == "yes"
    assert top["tier"] == "1" and top["notes"].startswith("The one we want") and top["updated"] == "2026-12-16"
    assert top["youtube_id"] == "abcdefghijk" and "highlight_url" not in top        # the id only; the link never reaches the page
    assert rows[1]["youtube_id"] == "ABCDEFGHIJ1"                                    # a bare id in the column
    assert rows[2]["youtube_id"] is None
    assert top["height_words"] and top["weight_lb"] and top["headshot_url"].startswith("https://")
    assert top["line"].endswith("in 12 games") and "passing" in top["line"] and "rushing" in top["line"]
    assert top["pos_rank"] == 1 and rows[1]["pos_rank"] == 1 and rows[1]["position"] == "RB"
    unranked = rows[5]
    assert unranked["our_rank"] is None and unranked["tier"] is None and unranked["notes"] is None
    tiered = next(x for x in rows if x["seed_rank"] == 11)
    assert tiered["our_rank"] is None and tiered["tier"] == "watch" and tiered["notes"]
    assert d["by_position"]["QB"] + d["by_position"]["RB"] + d["by_position"]["WR"] + d["by_position"]["TE"] == 79
    assert d["by_level"]["FBS"] + d["by_level"]["FCS"] + d["by_level"]["other"] == 79
    assert d["seeded_at"] == "2026-12-16" and d["seeded_words"] == "16 Dec 2026"
    assert d["ranked_at"] == "2026-12-16" and d["ranked_words"] == "16 Dec 2026"
    assert d["method_words"].startswith("Seeded from the 2026 college season") and "25" in d["method_words"]
    assert d["source"]["name"] == "cfbfastR-data" and d["source"]["licence"] == "CC BY 4.0" and d["source"]["season"] == 2026
    assert len(d["caveats"]) == 4 and d["scoring_words"].startswith("half-PPR")
    assert "on_demand" in d


def test_the_position_filter_and_the_class(client, fake):
    d = client.get(ROUTE, params={"position": "rb"}).json()
    assert d["position"] == "RB" and d["total"] == len(d["rows"]) and all(x["position"] == "RB" for x in d["rows"])
    assert [x["pos_rank"] for x in d["rows"]] == list(range(1, d["total"] + 1))
    assert d["rows"][0]["our_rank"] == 2 and d["rows"][0]["rank"] == 2        # the rank is the whole board's
    assert d["n_ranked"] == 5                                                # the board's count does not filter
    assert client.get(ROUTE, params={"position": "nope"}).json()["position"] == "ALL"
    assert client.get(ROUTE, params={"class_year": 2027}).json()["total"] == 79
    e = client.get(ROUTE, params={"class_year": 2031}).json()
    assert e["available"] is False and e["reason"] == "empty" and e["class_year"] == 2031 and "2031" in e["words"]
    assert len(fake.calls) >= 3                                              # the class was not read again for the filter


def test_one_read_then_the_memo(client, fake):
    client.get(ROUTE)
    n = len(fake.calls)
    client.get(ROUTE, params={"position": "WR"})
    client.get(ROUTE)
    assert len(fake.calls) == n


def test_no_table_and_no_database_say_so(client, monkeypatch):
    for exc in (psycopg.errors.UndefinedTable("relation prospects.board does not exist"),
                psycopg.OperationalError("connection refused"), db.DataNotReady("publishing")):
        f = FakeDB(fail=exc)
        monkeypatch.setattr(db, "query", f.query)
        monkeypatch.setattr(db, "scalar", f.scalar)
        PR.clear()
        d = client.get(ROUTE).json()
        assert d["available"] is False and d["reason"] == "no_table" and d["words"] == PR.NO_TABLE_WORDS
        assert d["source"]["name"] == "cfbfastR-data"
    f = FakeDB(rows=[])
    monkeypatch.setattr(db, "query", f.query)
    monkeypatch.setattr(db, "scalar", f.scalar)
    PR.clear()
    d = client.get(ROUTE).json()
    assert d["available"] is False and d["reason"] == "empty" and d["class_year"] is None
    PR.clear()


def test_record_e2e_answer(client, fake):
    """The answer web/e2e replays for the Prospects screen (web/fixtures/prospects.json)."""
    r = client.get(ROUTE)
    assert r.status_code == 200
    f = ROOT / "web" / "fixtures" / "prospects.json"
    f.write_text(json.dumps(r.json(), separators=(",", ":")) + "\n")
    assert Path(f).stat().st_size > 10_000


def _sourced(rows: list[dict]) -> dict[str, dict]:
    """Three rows as the seed writes them since a line has a source: a box-score season (the play file's line beside
    it), a play-by-play line whose touchdowns are unknown, and a player with no line at all."""
    by = {r["name"]: r for r in rows}
    none = dict.fromkeys(("games", "pass_cmp", "pass_att", "pass_yds", "pass_td", "pass_int", "rush_att", "rush_yds",
                          "rush_td", "rec", "rec_yds", "rec_td", "points", "ppg", "seed_rank", "seed_pos_rank"))
    qb = next(r for r in rows if r["position"] == "QB" and r["our_rank"] is None and r["level"] == "FBS" and not r["hidden"])
    wr = next(r for r in rows if r["position"] == "WR" and r["our_rank"] is None and not r["hidden"])
    rb = next(r for r in rows if r["position"] == "RB" and r["our_rank"] is None and not r["hidden"])
    qb.update(games=11, pass_yds=3926, pass_td=34, pass_int=11, rush_yds=181, rush_td=5, points=326.14, ppg=29.65,
              stats_source="box", team_games=12, box_games=11,
              play_line={"games": 12, "pass_yds": 3960, "pass_int": 11, "rush_yds": 277, "rush_td": 5, "rec": 1, "rec_yds": 5})
    wr.update(rec=60, rec_yds=900, rec_td=None, pass_td=None, rush_td=None, rush_yds=0, points=None, ppg=None, games=12,
              stats_source="play", team_games=12, box_games=1, play_line=None, seed_rank=None, seed_pos_rank=None)
    rb.update(**none, stats_source=None, team_games=13, box_games=13, play_line=None)
    return {"qb": qb, "wr": wr, "rb": rb} if by else {}


def test_a_line_says_its_source_and_unknown_is_null(client, monkeypatch):
    rows = _rows()
    s = _sourced(rows)
    f = FakeDB(rows=rows)
    monkeypatch.setattr(db, "query", f.query)
    monkeypatch.setattr(db, "scalar", f.scalar)
    PR.clear()
    d = client.get(ROUTE).json()
    got = {k: next(r for r in d["rows"] if r["athlete_id"] == v["athlete_id"]) for k, v in s.items()}
    assert got["qb"]["line"] == ("3,926 yds, 34 TD, 11 INT passing; 181 yds, 5 TD rushing in 11 games "
                                 "(box scores for 11 of the team's 12 games)")
    assert got["wr"]["line"] == "60 catches, 900 yds in 12 games (from play-by-play; touchdowns not known)"
    assert (got["wr"]["rec_td"], got["wr"]["points"], got["wr"]["rank"]) == (None, None, None)
    assert got["rb"]["line"] == "No stat line in the season's files"
    assert {got["rb"][k] for k in ("games", "rush_yds", "rush_td", "rec", "points", "rank", "pos_rank")} == {None}
    placed = [r["rank"] for r in d["rows"] if r["rank"] is not None]
    assert placed == list(range(1, len(placed) + 1)) and len(placed) == d["total"] - 2
    assert d["by_position_ranked"]["RB"] == d["by_position"]["RB"] - 1
    assert "play_lines" not in d and not any("play_line" in r for r in d["rows"])        # the server's own, not the page's
    PR.clear()


def test_one_player_and_the_class_list_are_small_answers(client, monkeypatch):
    f = FakeDB()
    monkeypatch.setattr(db, "query", f.query)
    monkeypatch.setattr(db, "scalar", f.scalar)
    PR.clear()
    full = client.get(ROUTE).json()
    one = client.get(ROUTE, params={"player": "5220473"}).json()
    assert one["rows"] == [r for r in full["rows"] if r["id"] == "5220473"] and len(one["rows"]) == 1
    assert one["total"] == full["total"] and one["classes"] == full["classes"]
    assert client.get(ROUTE, params={"player": "nobody"}).json()["rows"] == []
    assert client.get(ROUTE + "/classes").json() == {"available": True, "class_year": 2027, "classes": full["classes"]}
    PR.clear()


def test_a_board_without_the_tape_column_yet_still_answers(client, monkeypatch):
    """Until the sync runs today's hosted_prospects.sql, the table on Neon has no highlight_url: the API reads the
    older shape and answers without tapes rather than 'not available'."""
    f = FakeDB(no_tapes=True)
    monkeypatch.setattr(db, "query", f.query)
    monkeypatch.setattr(db, "scalar", f.scalar)
    PR.clear()
    d = client.get(ROUTE).json()
    assert d["available"] is True and d["total"] == 79
    assert all(r["youtube_id"] is None for r in d["rows"])
    assert PR.ROWS_SQL in f.calls and PR.ROWS_SQL_BEFORE_TAPES in f.calls
    PR.clear()


def test_youtube_id_reads_every_link_shape_and_nothing_else():
    yid = PR.youtube_id
    assert yid("https://www.youtube.com/watch?v=abcdefghijk") == "abcdefghijk"
    assert yid("https://youtube.com/watch?v=abcdefghijk&t=30s") == "abcdefghijk"
    assert yid("https://m.youtube.com/watch?v=abcdefghijk") == "abcdefghijk"
    assert yid("https://youtu.be/abcdefghijk?si=xyz") == "abcdefghijk"
    assert yid("https://www.youtube.com/shorts/abcdefghijk") == "abcdefghijk"
    assert yid("https://www.youtube.com/embed/abcdefghijk") == "abcdefghijk"
    assert yid("https://www.youtube.com/live/abcdefghijk") == "abcdefghijk"
    assert yid(" abcdefghijk ") == "abcdefghijk"
    assert yid(None) is None and yid("") is None
    assert yid("https://example.com/watch?v=abcdefghijk") is None                  # not YouTube
    assert yid("https://www.youtube.com/watch?v=short") is None                     # not an id
    assert yid("javascript:alert(1)") is None
    assert yid("https://www.youtube.com/@channel") is None
