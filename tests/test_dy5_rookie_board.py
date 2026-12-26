"""DY-5 (Iteration 39): the rookie board loader (league_lab.rookie_board) on the fixture excerpt of DynastyProcess's
``db_fpecr_latest.csv``: only the rookie rows, ranked by consensus, identity by FantasyPros id, the class rule, the
download rule and the held empty board."""

from __future__ import annotations

from pathlib import Path

import pytest

from league_lab import player_ids as PI
from league_lab import rookie_board as RB

FF = Path(__file__).resolve().parents[1] / "api" / "tests" / "fixtures" / "ff"


@pytest.fixture(autouse=True)
def _tables(monkeypatch):
    monkeypatch.setenv(PI.CSV_ENV, str(FF / "db_playerids.csv"))
    monkeypatch.setenv(RB.CSV_ENV, str(FF / "fpecr_latest.csv"))
    PI.reset()
    RB.reset()
    yield
    PI.reset()
    RB.reset()


def test_only_the_rookie_rows_ranked_by_consensus():
    b = RB.read(FF / "fpecr_latest.csv")
    assert b.rows == 152 and len(b.rookies) == 146                      # six rows of other ranking types left out
    assert b.scrape_date == "2026-12-11"
    assert [r.rank for r in b.rookies] == list(range(1, 147))
    ecrs = [r.ecr for r in b.rookies]
    assert ecrs == sorted(ecrs)
    top = b.rookies[0]
    assert top.name == "Jeremiyah Love" and top.position == "RB" and top.team == "ARI" and top.pos_rank == 1
    assert top.best == 1 and top.worst == 1 and top.owned_avg == 80.9 and top.rank_delta is None
    assert top.fp_id == "25403" and top.mapped and top.sleeper_id and top.gsis_id
    assert {r.position for r in b.rookies} == {"QB", "RB", "WR", "TE"}
    rbs = b.ranked("RB")
    assert [r.pos_rank for r in rbs] == list(range(1, len(rbs) + 1)) and all(r.position == "RB" for r in rbs)


def test_identity_is_the_fantasypros_id_and_the_unknown_are_kept_by_name():
    b = RB.read(FF / "fpecr_latest.csv")
    assert b.unmapped == 146 - 113
    last = b.rookies[-1]
    assert not last.mapped and last.sleeper_id is None and last.name           # shown, not linked
    love = b.by_sleeper[b.rookies[0].sleeper_id]
    assert love is b.rookies[0] and b.by_gsis[love.gsis_id] is love


def test_the_class_rule():
    assert RB.class_of("2026-12-11", 37 / 146) == (2026, "post_draft")     # December: this year's rookies, with teams
    assert RB.class_of("2026-01-30", 0.15) == (2025, "post_draft")         # January with teams: last year's class
    assert RB.class_of("2026-02-06", 1.0) == (2026, "pre_draft")           # the flip: every prospect FA
    assert RB.class_of("2027-03-05", 0.98) == (2027, "pre_draft")          # next spring: the 2027 class before the draft
    assert RB.class_of("2027-05-07", 0.08) == (2027, "post_draft")
    assert RB.class_of(None, 0.5) == (None, None) and RB.class_of("2026-12-11", None) == (None, None)
    b = RB.read(FF / "fpecr_latest.csv")
    assert (b.class_year, b.stage) == (2026, "post_draft") and 0.2 < b.fa_share < 0.3


def test_table_reads_the_env_file_and_holds_an_empty_board(monkeypatch, tmp_path):
    b = RB.table()
    assert b.path == FF / "fpecr_latest.csv" and len(b.rookies) == 146
    assert RB.table() is b                                                   # held
    monkeypatch.setenv(RB.CSV_ENV, str(tmp_path / "missing.csv"))
    RB.reset()
    e = RB.table()
    assert e.path is None and e.rookies == [] and e.class_year is None and RB.table() is e


def test_download_if_stale(monkeypatch, tmp_path):
    monkeypatch.delenv(RB.CSV_ENV)
    from league_lab import sleeper_client as SC
    monkeypatch.setenv(SC.CACHE_DIR_ENV, str(tmp_path))
    calls: list[str] = []
    body = (FF / "fpecr_latest.csv").read_bytes()

    def fetch(url, timeout):
        calls.append(url)
        return body
    p = RB.download_if_stale(fetch=fetch)
    assert p == tmp_path / RB.FILE and p.read_bytes() == body and calls == [RB.CSV_URL]
    assert RB.download_if_stale(fetch=fetch) == p and len(calls) == 1          # fresh: not fetched again
    assert RB.download_if_stale(fetch=fetch, wall=lambda: p.stat().st_mtime + RB.MAX_AGE_S + 1) == p and len(calls) == 2

    def bad(url, timeout):
        return b"<html>nope</html>"
    assert RB.download_if_stale(fetch=bad, wall=lambda: p.stat().st_mtime + RB.MAX_AGE_S + 1) == p   # the last copy kept
    assert p.read_bytes() == body


def test_a_player_back_in_college_leaves_the_board_after_the_draft_and_the_ranks_close_up():
    from dataclasses import replace

    from league_lab.prospect_rankings import player_key
    b = RB.read(FF / "fpecr_latest.csv")
    gone = next(r for r in b.rookies if not r.mapped and r.team is None)
    drafted = b.rookies[0]
    known = next(r for r in b.rookies if r.mapped and r.team is None)       # in the id table: his identity is not a name's to undo
    names = {player_key(r.name, r.position) for r in (gone, drafted, known)}
    d = RB.declared(b, names)
    assert d.n_returned == 1 and len(d.rookies) == 145 and gone.name not in {r.name for r in d.rookies}
    assert {drafted.name, known.name} <= {r.name for r in d.rookies}
    assert [r.rank for r in d.rookies] == list(range(1, 146))
    assert len(b.rookies) == 146 and [r.rank for r in b.rookies] == list(range(1, 147))   # the held board is untouched
    assert RB.declared(b, ()) is b
    pre = replace(b, stage="pre_draft")
    assert RB.declared(pre, names) is pre                                    # before the draft nobody has a team
