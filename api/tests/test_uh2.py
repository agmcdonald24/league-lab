"""Plan UH-2: the defense's absences in the matchup evidence. The acceptance: the line's count is ``ops.gx_team_week``'s for
the week, for every defense; nothing before the report; no line for a running back; names by id."""

from __future__ import annotations

import pandas as pd
import pytest
from league_lab import defense_out as DO

from league_lab_api import research

from .conftest import SCRUBS, needs_db

SQL = "select * from ops.gx_team_week where season = %s and week = %s order by team"


@pytest.fixture
def built(sql):
    if not sql("select to_regclass('ops.gx_team_week') is not null as ok")[0]["ok"]:
        pytest.skip("ops.gx_team_week is not built here (league-lab game-picture)")


def _fires(r: dict) -> bool:
    """The plan's trigger, written again from the table's columns."""
    return bool(r["report_known"]) and r["d_out"] is not None and (
        r["d_cb_out"] >= 1 or r["d_cb1_out"] == 1 or r["d_top_rusher_out"] == 1 or r["d_out"] >= 3)


@needs_db
def test_the_count_is_the_tables_for_every_defense_and_week(sql, built):
    season = sql("select max(season) as s from ops.gx_team_week")[0]["s"]
    said = 0
    for week in range(1, 19):
        for r in sql(SQL, (season, week)):
            for pos in DO.POSITIONS:
                out = research._defense_out(season, week, r["team"], pos, r["team"])
                assert (out is not None) == _fires(r), (week, r["team"], pos)
                if out is None:
                    continue
                said += 1
                assert (out["starters_out"], out["corners_out"]) == (r["d_out"], r["d_cb_out"])
                assert {p["gsis_id"] for p in out["missing"] if p["starter"]} == set(filter(None, r["d_out_ids"].split(",")))
                assert sum(p["starter"] for p in out["missing"]) == r["d_out"]
                assert all(p["name"] for p in out["missing"]), (week, r["team"])
            assert research._defense_out(season, week, r["team"], "RB", r["team"]) is None
    assert said > 0


@needs_db
def test_the_board_carries_it_for_passers_and_pass_catchers(client, sql, built):
    seen = 0
    for pos in ("QB", "WR", "TE", "RB"):
        d = client.get(f"/api/matchups/board?league={SCRUBS}&position={pos}&limit=50&show=all").json()
        table = {r["team"]: r for r in sql(SQL, (d["season"], d["week"]))}
        for row in d["rows"]:
            out, r = row["matchup_evidence"]["defense_out"], table[row["opponent"]]
            assert (out is not None) == (pos != "RB" and _fires(r)), (row["player_name"], row["opponent"])
            if out:
                seen += 1
                assert out["starters_out"] == r["d_out"]
                assert "is checked for receivers" not in " ".join(row["matchup_evidence"]["sentences"])
    assert seen > 0


def _answers(monkeypatch, row: dict | None, columns: int = 1):
    def query(q, params=(), **_kw):
        if "information_schema" in q:
            return pd.DataFrame([{"n": columns}])
        if "gx_team_week" in q:
            return pd.DataFrame([row] if row else [])
        return pd.DataFrame([{"gsis_id": g, "player_name": f"Player {g}"} for g in params[0]])
    monkeypatch.setattr(research, "query", query)


ROW = {"team": "CAR", "report_known": True, "d_out": 1.0, "d_cb_out": 1.0, "d_cb1_out": 1.0, "d_top_rusher_out": None, "d_out_ids": "A",
       "d_cb_out_ids": "A", "d_cb1_id": "A", "d_top_rusher_id": None, "built_at": pd.Timestamp("2026-10-03T12:00Z")}


def test_without_the_table_the_report_or_the_team_nothing_is_said(monkeypatch):
    _answers(monkeypatch, ROW)
    assert research._defense_out(2026, 4, "CAR", "QB", "Carolina")["who_words"] == "Carolina is without Player A (top corner)."
    assert research._defense_out(2026, 4, "ATL", "QB", "Atlanta") is None
    _answers(monkeypatch, ROW, columns=0)
    assert research._defense_out(2026, 4, "CAR", "QB", "Carolina") is None
    _answers(monkeypatch, ROW | {"report_known": False, "d_out": None})
    assert research._defense_out(2026, 4, "CAR", "QB", "Carolina") is None


def test_a_failing_read_never_costs_the_rest_of_the_evidence(monkeypatch):
    def down(*_a, **_k):
        raise RuntimeError("the database is away")
    monkeypatch.setattr(research, "query", down)
    assert research._defense_out(2026, 4, "CAR", "QB", "Carolina") is None


def test_a_depth_chart_behind_the_report_is_not_said_as_expected_to_start():
    """Green Bay, 2026 week 15: the chart started Nixon and Cisse, the report had Cisse out."""
    ev = {"history": {"words": "gives up the 9th-most points to receivers", "games": 14, "period": "2026, weeks 1–14", "scoring": "x scoring"},
          "changed": {"kind": "same", "words": "its regular corners (Nixon and Cisse) are expected to start",
                      "regulars": [{"gsis_id": "N", "name": "Keisean Nixon"}, {"gsis_id": "C", "name": "Brandon Cisse"}]},
          "opponent_name": "Green Bay", "position": "WR", "implication": {"kind": "stands", "words": "the historical rank stands: the same corners"},
          "defense_out": {"missing": [{"gsis_id": "C"}]}}
    s1, s2 = research.evidence_sentences(ev)
    assert "expected to start" not in s1 and s1.endswith("its depth chart still starts its regular corners (Nixon and Cisse).")
    assert s2.startswith("The injury report and roster have Cisse missing, so treat the rank cautiously.")
    s1, s2 = research.evidence_sentences(ev | {"defense_out": None})
    assert "expected to start" in s1 and s2.startswith("The rank stands: the same corners.")
