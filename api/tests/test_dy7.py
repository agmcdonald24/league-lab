"""DY-7 (Iteration 39; the Prospect Explorer and the editorial layer: the December 2026 audit): ``GET /api/prospects``
(league_lab_api/prospects.py) on the fixture rows of ``prospects.board`` (api/tests/fixtures/ff/prospects_board.csv: a
sample of the real 2027 seed with a few hand columns) through a stand-in for ``db.query`` — no database, no network:
the evaluated first by tier and order, the production pool with its own ranks, a draft and a hidden row kept off the
page, nothing published (the explorer), the touchdown caveat following the seed's rule, the older table shapes, the
unavailable cases, the bucket, and the recordings the web's fixture e2e replays."""

from __future__ import annotations

import csv
import json
from datetime import UTC, date, datetime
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
        "pass_int", "rush_att", "rush_yds", "rush_td", "rec", "rec_yds", "rec_td", "seed_rank", "seed_pos_rank", "our_rank", "tier_order"}
EDITORIAL = ("tier_order", "reason", "risk", "reviewed_on", "review_status", "declaration")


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
                elif k == "reviewed_on":
                    d[k] = date.fromisoformat(v)
                elif k in ("seeded_at", "updated_at"):
                    d[k] = datetime.fromisoformat(v.replace("+00", "+00:00")).astimezone(UTC)
                else:
                    d[k] = v
            out.append(d)
    return out


class FakeDB:
    """``db.query`` / ``db.scalar`` on the fixture rows: the statements the module runs. ``shape``: the table's age —
    "editorial" (today's), "tapes" (before the editorial columns), "first" (before the tapes too). ``td_rule``: what the
    last seed run recorded in ``seed_runs.source`` (None: a run from before the rule was recorded)."""

    def __init__(self, rows: list[dict] | None = None, fail: Exception | None = None, shape: str = "editorial",
                 td_rule: int | None = 2):
        self.rows = _rows() if rows is None else rows
        self.fail = fail
        self.shape = shape
        self.td_rule = td_rule
        self.calls: list[str] = []

    def query(self, sql: str, params: tuple = (), *, ttl=None) -> pd.DataFrame:
        self.calls.append(sql)
        if self.fail:
            raise self.fail
        if sql in PR.ROWS_SQLS:
            supported = {"editorial": PR.ROWS_SQLS, "tapes": PR.ROWS_SQLS[1:], "first": PR.ROWS_SQLS[2:]}[self.shape]
            if sql not in supported:
                raise psycopg.errors.UndefinedColumn("column does not exist")
            drop = set() if sql == PR.ROWS_SQL else set(EDITORIAL) | ({"highlight_url"} if sql == PR.ROWS_SQL_BEFORE_TAPES else set())
            rows = [{k: v for k, v in r.items() if k not in drop} for r in self.rows
                    if r["class_year"] == params[0] and not r["hidden"]]
            rows.sort(key=lambda r: r["seed_rank"])
            return pd.DataFrame(rows)
        if sql == PR.CLASS_SQL:
            return pd.DataFrame({"class_year": [max((r["class_year"] for r in self.rows), default=None)]})
        if sql == PR.RUN_SQL:
            if not any(r["class_year"] == params[0] for r in self.rows):
                return pd.DataFrame(columns=["season", "rows", "seeded_at", "source"])
            src = {"name": "cfbfastR-data", **({"td_rule": self.td_rule} if self.td_rule else {})}
            return pd.DataFrame({"season": [2026], "rows": [1952], "seeded_at": [datetime(2026, 12, 17, 6, 10, tzinfo=UTC)],
                                 "source": [json.dumps(src)]})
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


def _use(monkeypatch, f: FakeDB) -> FakeDB:
    monkeypatch.setattr(db, "query", f.query)
    monkeypatch.setattr(db, "scalar", f.scalar)
    PR.clear()
    return f


def test_the_evaluated_first_by_tier_then_the_production_pool(client, fake):
    r = client.get(ROUTE)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["available"] is True and d["class_year"] == 2027 and d["season"] == 2026 and d["position"] == "ALL"
    rows = d["rows"]
    n = len(_rows()) - 1                                                     # one hidden
    assert d["total"] == len(rows) == n and not any(x["seed_rank"] == 2 for x in rows)
    ev = [x for x in rows if x["evaluated"]]
    assert d["n_evaluated"] == len(ev) == 5 and d["grades_published"] is True and rows[:5] == ev
    # tier 1 (its order 1, 2), tier 2 (the ordered one, then the unordered), then the word tier
    assert [(x["tier"], x["tier_order"], x["seed_rank"]) for x in ev] == [("1", 1, 5), ("1", 2, 8), ("2", 1, 4), ("2", None, 16), ("watch", None, 7)]
    assert d["tiers"] == ["1", "2", "watch"]
    top = ev[0]
    assert top["review_status"] == "published" and top["reason"].startswith("A runner at quarterback") and top["risk"]
    assert top["reviewed_on"] == "2026-12-17" and top["our_rank"] == 1 and top["notes"] == "The one we want."
    assert top["youtube_id"] == "abcdefghijk" and "highlight_url" not in top        # the id only; the link never reaches the page
    assert ev[1]["youtube_id"] == "ABCDEFGHIJ1" and ev[2]["youtube_id"] is None
    assert top["declaration"] == "declared"
    assert d["evaluated_at"] == "2026-12-17" and d["evaluated_words"] == "17 Dec 2026"
    # the pool: production order, every row keeping the class's own rank — nobody is "rank 6"
    pool = rows[5:]
    assert [x["seed_rank"] for x in pool] == sorted(x["seed_rank"] for x in pool) and pool[0]["seed_rank"] == 1
    assert all(not x["evaluated"] and x["tier"] is None and x["reason"] is None and x["risk"] is None and x["our_rank"] is None
               and x["notes"] is None and x["reviewed_on"] is None for x in pool)
    # a draft never reaches the page: his status says so, his tier, reason and notes do not travel
    draft = next(x for x in pool if x["seed_rank"] == 11)
    assert draft["review_status"] == "draft" and draft["evaluated"] is False and draft["tier"] is None and draft["reason"] is None
    # a declaration is his, not our review's
    back = next(x for x in pool if x["seed_rank"] == 3)
    assert back["declaration"] == "returning" and back["review_status"] == "unreviewed" and d["has_declarations"] is True
    assert sum(d["by_position"].values()) == n and sum(d["by_level"].values()) == n
    assert d["seeded_at"] == "2026-12-17" and d["seeded_words"] == "17 Dec 2026"
    assert d["method_words"].startswith("Seeded from the 2026 college season") and "25" in d["method_words"]
    assert d["source"]["name"] == "cfbfastR-data" and d["source"]["licence"] == "CC BY 4.0" and d["source"]["season"] == 2026
    assert d["scoring_words"].startswith("half-PPR") and "whatever your league scores" in d["basis_words"]
    assert d["capital"] == {"available": False, "reason": "pick_inventory", "words": PR.CAPITAL_WORDS}
    assert "on_demand" in d and "rank" not in top and "ranked" not in top and "n_ranked" not in d


def test_global_and_position_ranks_and_the_percentile_within_the_position(client, fake):
    rows = client.get(ROUTE).json()["rows"]
    wr = sorted((x for x in rows if x["position"] == "WR"), key=lambda x: x["seed_rank"])
    # the audit's case: a receiver far down the whole class is near the top of his position
    assert wr[0]["seed_rank"] > 20 and wr[0]["seed_pos_rank"] == 1 and wr[0]["points_pos_pctile"] == 100
    assert [x["seed_pos_rank"] for x in wr[:3]] == [1, 2, 3] and wr[0]["pos_n"] == len(wr)
    assert wr[-1]["points_pos_pctile"] == 0 and all(0 <= x["points_pos_pctile"] <= 100 for x in wr)
    pct = [x["points_pos_pctile"] for x in wr]
    assert pct == sorted(pct, reverse=True)                                  # more points, a higher percentile, within WR
    qb1 = min((x for x in rows if x["position"] == "QB"), key=lambda x: x["seed_rank"])
    assert qb1["points"] > wr[0]["points"] and qb1["points_pos_pctile"] == wr[0]["points_pos_pctile"] == 100
    assert all(x["ppg_pos_pctile"] is not None for x in rows)


def test_nothing_published_is_an_explorer_not_an_empty_board(client, monkeypatch):
    rows = [dict(r, review_status="unreviewed" if r["review_status"] == "published" else r["review_status"]) for r in _rows()]
    _use(monkeypatch, FakeDB(rows=rows))
    d = client.get(ROUTE).json()
    assert d["available"] is True and d["n_evaluated"] == 0 and d["grades_published"] is False
    assert d["evaluated_at"] is None and d["tiers"] == [] and not any(x["evaluated"] for x in d["rows"])
    assert [x["seed_rank"] for x in d["rows"]] == sorted(x["seed_rank"] for x in d["rows"])
    # a rank or a tier typed in without publishing changes nothing on the page
    assert all(x["tier"] is None and x["our_rank"] is None for x in d["rows"])
    PR.clear()


def test_the_touchdown_caveat_follows_the_seed_in_the_table(client, monkeypatch):
    # rule 2 (today's seed): both credited, the validation named; no "at least", no undercount note
    _use(monkeypatch, FakeDB(td_rule=2))
    d = client.get(ROUTE).json()
    assert d["td_rule"] == 2 and any("we credit both" in c for c in d["caveats"]) and not any("undercounted" in c for c in d["caveats"])
    assert d["stat_notes"]["rec_td"] is None and d["stat_notes"]["pass_td"] is None and d["stat_notes"]["games"]
    assert d["validation"]["against"].startswith("ESPN play-by-play") and d["validation"]["td_rule"] == 2
    wr = next(x for x in d["rows"] if x["position"] == "WR")
    assert f"{wr['rec_td']} TD" in wr["line"] and "at least" not in wr["line"]
    # a seed written before the rule (no td_rule on the run, or rule 1): undercounted, said beside the numbers
    for rule in (None, 1):
        _use(monkeypatch, FakeDB(td_rule=rule))
        d = client.get(ROUTE).json()
        assert d["td_rule"] == 1 and any("undercounted" in c for c in d["caveats"]) and d["validation"] is None
        assert "undercounted" in d["stat_notes"]["rec_td"] and "undercounted" in d["stat_notes"]["pass_td"]
        wr = next(x for x in d["rows"] if x["position"] == "WR")
        qb = next(x for x in d["rows"] if x["position"] == "QB")
        assert f"at least {wr['rec_td']} TD" in wr["line"] and f"at least {qb['pass_td']} TD" in qb["line"]
    assert PR.td_rule_of(None) == 1 and PR.td_rule_of("not json") == 1 and PR.td_rule_of('{"td_rule": 2}') == 2
    PR.clear()


def test_the_position_filter_and_the_class(client, fake):
    whole = client.get(ROUTE).json()
    d = client.get(ROUTE, params={"position": "rb"}).json()
    assert d["position"] == "RB" and d["total"] == len(d["rows"]) and all(x["position"] == "RB" for x in d["rows"])
    assert d["rows"][0]["evaluated"] and d["rows"][0]["seed_rank"] == 8       # the evaluated back first; his rank is the class's
    assert d["n_evaluated"] == 5 and d["by_position"] == whole["by_position"]  # the class's counts do not filter
    assert client.get(ROUTE, params={"position": "nope"}).json()["position"] == "ALL"
    assert client.get(ROUTE, params={"class_year": 2027}).json()["total"] == whole["total"]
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
        _use(monkeypatch, FakeDB(fail=exc))
        d = client.get(ROUTE).json()
        assert d["available"] is False and d["reason"] == "no_table" and d["words"] == PR.NO_TABLE_WORDS
        assert d["source"]["name"] == "cfbfastR-data"
    _use(monkeypatch, FakeDB(rows=[]))
    d = client.get(ROUTE).json()
    assert d["available"] is False and d["reason"] == "empty" and d["class_year"] is None
    PR.clear()


def test_record_e2e_answers(client, monkeypatch):
    """The answers web/e2e replays for the Prospects screen: ``prospects.json`` is the screen as it is live today —
    nothing published, the explorer; ``prospects_published.json`` has the fixture's five evaluations."""
    out = ROOT / "web" / "fixtures"
    _use(monkeypatch, FakeDB())
    r = client.get(ROUTE)
    assert r.status_code == 200 and r.json()["n_evaluated"] == 5
    (out / "prospects_published.json").write_text(json.dumps(r.json(), separators=(",", ":")) + "\n")
    rows = [dict(r_, review_status="unreviewed", declaration=None) for r_ in _rows()]
    _use(monkeypatch, FakeDB(rows=rows))
    r = client.get(ROUTE)
    assert r.status_code == 200 and r.json()["n_evaluated"] == 0 and r.json()["has_declarations"] is False
    (out / "prospects.json").write_text(json.dumps(r.json(), separators=(",", ":")) + "\n")
    assert Path(out / "prospects.json").stat().st_size > 10_000
    PR.clear()


@pytest.mark.parametrize("shape", ["tapes", "first"])
def test_an_older_table_still_answers(client, monkeypatch, shape):
    """Until the sync runs today's hosted_prospects.sql, the table on Neon lacks the editorial columns (and, older
    still, the tape): the API reads the shape it has and answers — nothing published, by definition — rather than
    'not available'."""
    f = _use(monkeypatch, FakeDB(shape=shape))
    d = client.get(ROUTE).json()
    assert d["available"] is True and d["total"] == len(_rows()) - 1 and d["editorial_columns"] is False
    assert d["n_evaluated"] == 0 and all(r["review_status"] == "unreviewed" and r["declaration"] is None for r in d["rows"])
    if shape == "first":
        assert all(r["youtube_id"] is None for r in d["rows"])
        assert f.calls[1:4] == list(PR.ROWS_SQLS)
    else:
        assert f.calls[1:3] == [PR.ROWS_SQL, PR.ROWS_SQL_BEFORE_EDITORIAL]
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
