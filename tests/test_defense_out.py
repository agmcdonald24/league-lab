"""Plan UH-2: the defense's absences as matchup evidence (no database): the line's rules, its words, and that every size it
can quote is the row of UH-1's evidence file."""

from __future__ import annotations

import csv
from pathlib import Path

import pytest

from league_lab import defense_out as D

EVIDENCE = Path(__file__).resolve().parents[1] / "docs" / "evidence" / "uh1" / "effects.csv"
NAMES = {"C1": "Jaycee Horn", "C2": "Mike Jackson", "R1": "Derrick Brown", "L1": "Josey Jewell", "S1": "Xavier Woods"}


def _row(**over) -> dict:
    return {"team": "CAR", "report_known": True, "d_out": 0.0, "d_cb_out": 0.0, "d_cb1_out": 0.0, "d_top_rusher_out": 0.0,
            "d_out_ids": "", "d_cb_out_ids": "", "d_cb1_id": "C1", "d_top_rusher_id": "R1", "built_at": None} | over


CORNERS = _row(d_out=2.0, d_cb_out=2.0, d_cb1_out=1.0, d_out_ids="C1,C2", d_cb_out_ids="C1,C2")


def test_every_size_is_the_evidence_files_row():
    with EVIDENCE.open() as f:
        rows = {(r["situation"], r["outcome"]): r for r in csv.DictReader(f)}
    assert set(D.EFFECTS) == {(s, p) for s in D.SITUATIONS for p in D.POSITIONS}
    for (key, pos), e in D.EFFECTS.items():
        r = rows[(D.SITUATIONS[key][0], f"resid_{pos}")]
        assert (e.n, e.diff, e.lo, e.hi, e.clear) == (int(r["n"]), float(r["diff"]), float(r["lo"]), float(r["hi"]), r["clear"] == "True")


def test_two_corners_out_for_a_quarterback():
    out = D.line(CORNERS, "QB", "Carolina", NAMES)
    assert out["who_words"] == "Carolina is without Jaycee Horn (top corner) and Mike Jackson (corner)."
    assert out["history_words"] == ("Against a defense missing at least one starting corner, quarterbacks have finished 1.6 points "
                                    "better against our projection than in other games (872 team-games, 2017–2026).")
    assert out["treatment_words"] == "History, not a change to his projection."
    assert (out["starters_out"], out["corners_out"], out["situations"]) == (2, 2, ["corner", "top_corner"])
    assert "0.8" in out["detail"] and "2.5" in out["detail"]


@pytest.mark.parametrize("row", [None, _row(report_known=False, d_out=None), _row(d_out=None, d_cb_out=float("nan")),
                                 CORNERS | {"report_known": False}])
def test_unknown_says_nothing(row):
    """Before the week's report, and in a team's first game: no line, never "nobody is missing"."""
    assert D.line(row, "QB", "Carolina", NAMES) is None


def test_no_line_without_a_situation_or_for_another_position():
    assert D.line(_row(), "QB", "Carolina", NAMES) is None
    assert D.line(_row(d_out=2.0, d_out_ids="L1,S1"), "QB", "Carolina", NAMES) is None      # two out, neither of them listed
    for pos in ("RB", "K", "DEF", None):
        assert D.line(CORNERS, pos, "Carolina", NAMES) is None


def test_the_offensive_line_is_never_read():
    assert "ol_" not in D.WEEK_SQL
    assert D.line(_row(ol_out=3.0, ol_out_ids="X,Y,Z"), "QB", "Carolina", NAMES) is None


def test_an_effect_not_clear_of_zero_is_said_as_unclear_without_a_size():
    out = D.line(_row(d_top_rusher_out=1.0), "WR", "Carolina", NAMES)
    assert out["who_words"] == "Carolina is without Derrick Brown (top pass rusher)."
    assert "no clear difference" in out["history_words"] and "212 team-games" in out["history_words"] and "0.5" not in out["history_words"]
    assert out["starters_out"] == 0 and out["missing"] == [{"gsis_id": "R1", "role": "top pass rusher", "starter": False, "name": "Derrick Brown"}]


def test_the_quoted_situation_is_the_most_seen_clear_one_never_the_largest():
    row = _row(d_out=3.0, d_cb_out=1.0, d_top_rusher_out=1.0, d_out_ids="C2,L1,R1", d_cb_out_ids="C2")
    qb = D.line(row, "QB", "Carolina", NAMES)
    assert qb["situations"] == ["corner", "top_rusher", "many"]
    assert qb["effect"]["situation"] == "corner" and D.EFFECTS[("many", "QB")].diff > D.EFFECTS[("corner", "QB")].diff
    assert qb["who_words"] == "Carolina is without Mike Jackson (corner), Derrick Brown (top pass rusher) and Josey Jewell."


def test_a_missing_name_is_counted_not_guessed():
    assert D.line(CORNERS, "TE", "Carolina", {"C1": "Jaycee Horn"})["who_words"] == "Carolina is without Jaycee Horn (top corner) and 1 other."
    assert D.line(CORNERS, "TE", "Carolina", {})["who_words"] == "Carolina is without 2 defenders."


def test_no_projection_reads_it():
    src = Path(D.__file__).parent
    readers = {p.name for p in src.rglob("*.py") if "defense_out" in p.read_text() and p.name != "defense_out.py"}
    assert readers == set()
