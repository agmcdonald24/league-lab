"""MX-1 (cbx1.1): the corner's explanation, on made-up rows of ``mart_cb_rankings`` (no database). The block repeats the
mart's own numbers, keeps a thin sample visible without a rank, never turns an unavailable value into 0, is read in one
query for every corner, and is read by nothing that decides."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pandas as pd

from league_lab_api import corner_evidence as CE

A, B, C = "00-0000091", "00-0000092", "00-0000093"
ROOT = Path(__file__).resolve().parents[2]


def _row(g: str, window: str = "two_seasons", **kw) -> dict:
    base = {"gsis_id": g, "window_label": window, "season": 2026, "first_season": 2025, "defender_name": "Rob Right",
            "latest_team": "BUF", "games": 9, "first_game_season": 2026, "first_game_week": 1, "last_game_season": 2026,
            "last_game_week": 16, "first_game_date": date(2026, 9, 13), "last_game_date": date(2026, 12, 20),
            "coverage_snaps": 330.4, "coverage_snaps_estimated": 330.4, "coverage_snaps_method": "snap_share",
            "min_coverage_snaps": 300, "targets": 41, "completions_allowed": 27, "yards_allowed": 290, "tds_allowed": 2,
            "interceptions": 1, "targets_per_coverage_snap": 0.1241, "yards_per_target_allowed": 7.07,
            "adj_yards_per_target": 5.83, "completion_pct_allowed": 0.659, "adot_allowed": 11.2,
            "yac_per_completion_allowed": 3.4, "passer_rating_allowed": 78.2, "median_targets_per_coverage_snap": 0.1410,
            "median_adj_yards_per_target": 7.30, "median_passer_rating_allowed": 91.0, "is_ranked": True, "n_ranked": 74,
            "quality_rank": 12, "quality_label": "shutdown", "rank_targets_per_snap": 21, "rank_adj_yards_per_target": 6,
            "rank_passer_rating": 18}
    return base | kw


def test_a_ranked_corner_repeats_the_marts_numbers():
    ev = CE.shape([_row(A)], 2026)
    w = ev["corners"][A]["windows"]["two_seasons"]
    assert (w["rank"], w["of"], w["tier"], w["ranked"]) == (12, 74, "shutdown", True)
    got = {c["key"]: (c["value"], c["median"], c["rank"], c["of"]) for c in w["components"]}
    assert got == {"targets": (12.4, 14.1, 21, 74), "yards": (5.83, 7.3, 6, 74), "rating": (78.2, 91.0, 18, 74)}
    assert w["strongest"] == "yards"
    assert [(c["key"], c["label"]) for c in ev["components"]] == [
        ("targets", "Targets per 100 coverage snaps"), ("yards", "Adjusted yards per target"), ("rating", "Passer rating allowed")]
    assert ev["components"][1]["strongest_words"] == "limiting yards per target"
    assert w["throws"] == {"targets": 41, "completions": 27, "completion_rate": 0.659, "yards": 290, "yards_per_target": 7.07,
                           "tds": 2, "ints": 1, "adot": 11.2, "yac_per_catch": 3.4, "passer_rating": 78.2, "pass_defenses": None}
    assert w["coverage"]["snaps"] == 330 and w["coverage"]["method"] == "snap_share" and "estimate" in ev["snaps_words"]["snap_share"]
    assert ev["default_window"] == "two_seasons" and ev["through"] == {"season": 2026, "week": 16}
    assert ev["corners"][A]["team"] == "BUF"


def test_a_thin_sample_stays_visible_without_a_rank_or_component_ranks():
    r = _row(B, is_ranked=False, quality_rank=float("nan"), quality_label=None, rank_targets_per_snap=None,
             rank_adj_yards_per_target=None, rank_passer_rating=None, coverage_snaps=88.0, targets=9, completions_allowed=6)
    ev = CE.shape([r], 2026)
    w = ev["corners"][B]["windows"]["two_seasons"]
    assert w["ranked"] is False and w["rank"] is None and w["tier"] is None and w["strongest"] is None
    assert ev["unranked_words"] == "Too few snaps to rank"
    assert all(c["rank"] is None and c["of"] is None for c in w["components"])
    assert w["throws"]["targets"] == 9 and w["throws"]["completions"] == 6 and w["coverage"]["snaps"] == 88
    assert w["coverage"]["min_to_rank"] == 300


def test_a_window_without_a_target_has_no_rates_and_no_zeros_made_up():
    nan = float("nan")
    r = _row(C, "last_4", is_ranked=False, quality_rank=None, quality_label=None, targets=0, completions_allowed=0,
             yards_allowed=0, tds_allowed=0, interceptions=0, targets_per_coverage_snap=0.0, yards_per_target_allowed=nan,
             adj_yards_per_target=nan, completion_pct_allowed=nan, adot_allowed=None, yac_per_completion_allowed=None,
             passer_rating_allowed=nan, rank_targets_per_snap=None, rank_adj_yards_per_target=None, rank_passer_rating=None)
    w = CE.shape([r], 2026)["corners"][C]["windows"]["last_4"]
    t = w["throws"]
    assert t["targets"] == 0 and t["yards"] == 0                       # counted, and really zero
    assert [t[k] for k in ("completion_rate", "yards_per_target", "adot", "yac_per_catch", "passer_rating")] == [None] * 5
    by = {c["key"]: c["value"] for c in w["components"]}
    assert by == {"targets": 0.0, "yards": None, "rating": None}        # 0 targets per snap is a real rate; the others unknown


def test_last_four_games_across_a_season_carry_their_dates_and_a_mixed_method():
    r = _row(A, "last_4", games=4, first_game_season=2025, first_game_week=17, last_game_season=2026, last_game_week=2,
             first_game_date=pd.Timestamp("2025-12-28").date(), last_game_date="2026-09-20", coverage_snaps_method="mixed",
             coverage_snaps_estimated=70.0, coverage_snaps=150.0)
    w = CE.shape([r], 2026)["corners"][A]["windows"]["last_4"]
    assert w["crosses_seasons"] is True
    assert (w["first_game"]["date"], w["last_game"]["date"]) == ("2025-12-28", "2026-09-20")
    assert w["coverage"]["method"] == "mixed" and w["coverage"]["estimated_snaps"] == 70


def test_a_tie_for_his_best_number_names_none_and_windows_keep_one_order():
    rows = [_row(A, "last_4"), _row(A, "season", rank_targets_per_snap=6), _row(A)]
    c = CE.shape(rows, 2026)["corners"][A]
    assert list(c["windows"]) == ["two_seasons", "season", "last_4"]
    assert c["windows"]["season"]["strongest"] is None


def test_one_query_for_every_corner_and_nothing_for_nobody(monkeypatch):
    calls = []

    def query(sql, params=None, **_k):
        calls.append((sql, params))
        return pd.DataFrame([_row(A), _row(A, "season"), _row(B)])

    monkeypatch.setattr(CE, "query", query)
    monkeypatch.setattr(CE, "_old_mart_until", 0.0)
    ev = CE.load(2026, {A, B, C, None, ""})
    assert len(calls) == 1 and calls[0][1] == (2026, [A, B, C])
    assert set(ev["corners"]) == {A, B}                                  # C has no row: missing, never invented
    assert CE.load(2026, []) is None and CE.load(None, [A]) is None and len(calls) == 1


def test_an_older_mart_or_a_failing_read_is_no_block_never_an_error(monkeypatch):
    def boom(*_a, **_k):
        raise RuntimeError('column "median_adj_yards_per_target" does not exist')

    monkeypatch.setattr(CE, "query", boom)
    assert CE.load(2026, [A]) is None
    monkeypatch.setattr(CE, "query", lambda *_a, **_k: pd.DataFrame())
    assert CE.load(2026, [A]) is None


def test_pass_defenses_are_the_marts_count_and_a_mart_without_the_column_keeps_the_block(monkeypatch):
    """MX-3 (cbx1.1): 0 is a count; a copy whose mart is older than the column is read as before, the number unknown."""
    ev = CE.shape([_row(A, pass_defenses=7), _row(A, "last_4", pass_defenses=0), _row(B, pass_defenses=float("nan"))], 2026)
    assert ev["version"] == "cbx1.1"
    assert [ev["corners"][A]["windows"][w]["throws"]["pass_defenses"] for w in ("two_seasons", "last_4")] == [7, 0]
    assert ev["corners"][B]["windows"]["two_seasons"]["throws"]["pass_defenses"] is None
    calls = []

    def old_mart(sql, params=None, **_k):
        calls.append(sql)
        if "pass_defenses" in sql:
            raise RuntimeError('column "pass_defenses" does not exist')
        return pd.DataFrame([_row(A)])

    monkeypatch.setattr(CE, "query", old_mart)
    monkeypatch.setattr(CE, "_old_mart_until", 0.0)
    ev = CE.load(2026, [A])
    assert calls == [CE.SQL, CE.SQL_BEFORE_MX2] and "pass_defenses" not in CE.SQL_BEFORE_MX2
    assert CE.load(2026, [A]) is not None and calls[2:] == [CE.SQL_BEFORE_MX2]      # remembered: one read, not two
    w = ev["corners"][A]["windows"]["two_seasons"]
    assert w["rank"] == 12 and w["throws"]["targets"] == 41 and w["throws"]["pass_defenses"] is None


def test_the_ids_are_the_named_the_listed_and_the_expected_corners():
    rows = [{"cb_detail": {"named": [{"gsis_id": A}, {"gsis_id": None, "name": "No Id"}]},
             "matchup_evidence": {"changed": {"listed": [{"gsis_id": B}], "expected": [{"gsis_id": C}, {"gsis_id": A}]}}},
            {"cb_detail": None, "matchup_evidence": None}]
    assert CE.ids_of(rows) == {A, B, C}


def test_the_words_claim_no_assignment_and_no_verdict():
    text = " ".join((CE.DEFINITION, CE.SNAPS_LIMIT, CE.SOURCE, CE.LIMIT, *CE.SNAPS.values())).lower()
    assert "does not say which receiver" in text and "not independent" in text and "not an average of those ranks" in text
    for word in ("covered by", "shadow", "start him", "sit him", "bench"):
        assert word not in text


def test_no_projection_and_no_decision_reads_it():
    readers = {p.name for d in ("src/league_lab", "api/league_lab_api") for p in (ROOT / d).rglob("*.py")
               if "corner_evidence" in p.read_text() and p.name != "corner_evidence.py"}
    assert readers == {"matchup_board.py", "research.py"}                # the two answers that carry it, nothing else
    assert not [p for p in (ROOT / "dbt" / "models").rglob("*.sql")
                if p.name != "mart_cb_rankings.sql" and "median_adj_yards_per_target" in p.read_text()]
