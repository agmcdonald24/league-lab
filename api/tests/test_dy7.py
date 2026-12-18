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


class FakeDB:
    """``db.query`` / ``db.scalar`` on the fixture rows: the three statements the module runs."""

    def __init__(self, rows: list[dict] | None = None, fail: Exception | None = None, no_tapes: bool = False,
                 no_formats: bool = False):
        self.rows = _rows() if rows is None else rows
        self.fail = fail
        self.no_tapes = no_tapes       # the table as it shipped: no highlight_url column yet
        self.no_formats = no_formats   # SEO-1: before rank_1qb / rank_sf
        self.calls: list[str] = []

    def query(self, sql: str, params: tuple = (), *, ttl=None) -> pd.DataFrame:
        self.calls.append(sql)
        if self.fail:
            raise self.fail
        if sql in (PR.ROWS_SQL, PR.ROWS_SQL_BEFORE_FORMATS) and self.no_tapes:
            raise psycopg.errors.UndefinedColumn('column "highlight_url" does not exist')
        if sql == PR.ROWS_SQL and self.no_formats:                      # SEO-1: before the format ranks
            raise psycopg.errors.UndefinedColumn('column "rank_1qb" does not exist')
        if sql in (PR.ROWS_SQL, PR.ROWS_SQL_BEFORE_FORMATS, PR.ROWS_SQL_BEFORE_TAPES):
            rows = [r for r in self.rows if r["class_year"] == params[0] and not r["hidden"]]
            if sql != PR.ROWS_SQL:
                rows = [{k: v for k, v in r.items() if k not in ("rank_1qb", "rank_sf")} for r in rows]
            if sql == PR.ROWS_SQL_BEFORE_TAPES:
                rows = [{k: v for k, v in r.items() if k != "highlight_url"} for r in rows]
            rows.sort(key=lambda r: (r["our_rank"] is None, r["our_rank"] or 0, r["seed_rank"]))
            return pd.DataFrame(rows)
        if sql == PR.CLASS_SQL:
            return pd.DataFrame({"class_year": [max((r["class_year"] for r in self.rows), default=None)]})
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


def test_a_board_without_the_format_ranks_yet_still_answers(client, monkeypatch):
    """SEO-1: until the sync adds rank_1qb / rank_sf, the board is read without them (tapes kept), each null."""
    f = FakeDB(no_formats=True)
    monkeypatch.setattr(db, "query", f.query)
    monkeypatch.setattr(db, "scalar", f.scalar)
    PR.clear()
    d = client.get(ROUTE).json()
    assert d["available"] is True and d["total"] == 79
    assert all(r["rank_1qb"] is None and r["rank_sf"] is None for r in d["rows"])
    assert PR.ROWS_SQL_BEFORE_FORMATS in f.calls and PR.ROWS_SQL_BEFORE_TAPES not in f.calls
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
