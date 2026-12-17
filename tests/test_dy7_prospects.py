"""DY-7 (Iteration 39): the prospect seed (league_lab.prospects) on the fictional cfbfastR-shaped fixtures in
tests/fixtures/cfb: who is eligible, the play file's crediting rules, the points and the ranks, the download rule."""

from __future__ import annotations

from pathlib import Path

import pytest

from league_lab import prospects as P

CFB = Path(__file__).resolve().parent / "fixtures" / "cfb"
ROSTERS, STATS = CFB / "rosters_2026.parquet", CFB / "player_stats_2026.csv"


@pytest.fixture
def seed() -> list[P.Prospect]:
    return P.build(ROSTERS, STATS, season=2026)


def test_who_is_on_the_seed(seed):
    names = [p.name for p in seed]
    # the freshman (Oakley), the lineman (Winter), the bad year value (Quill), the roster row with no stats (Reyes) and
    # the quarterback with a few plays (Ashby, under the floor) are out; the duplicate roster row counts once
    assert names == ["Beck Rowan", "Finn Hollis", "Cole Marsh", "Ezra Pine", "Avery Stone"]
    assert [p.seed_rank for p in seed] == [1, 2, 3, 4, 5]
    assert [(p.position, p.seed_pos_rank) for p in seed] == [("WR", 1), ("RB", 1), ("RB", 2), ("TE", 1), ("QB", 1)]
    assert all(p.season == 2026 for p in seed) and P.class_year_for(2026) == 2027


def test_eligibility_and_level_words(seed):
    by = {p.name: p for p in seed}
    assert (by["Finn Hollis"].year, by["Finn Hollis"].year_word, by["Finn Hollis"].eligible) == (4, "SR", "yes")
    assert (by["Cole Marsh"].year_word, by["Cole Marsh"].eligible) == ("SO", "if redshirted")
    assert (by["Avery Stone"].conference, by["Avery Stone"].level) == ("Big Ten", "FBS")
    assert (by["Ezra Pine"].conference, by["Ezra Pine"].level) == ("Big Sky", "FCS")
    assert P.level_of("Gulf South") == "other" and P.level_of(None) is None
    assert by["Avery Stone"].height_in == 75 and by["Avery Stone"].weight_lb == 218 and P.height_words(75) == "6'3\""
    assert by["Avery Stone"].headshot_url == "https://example.invalid/1001.png"


def test_the_play_files_crediting_rules(seed):
    by = {p.name: p for p in seed}
    qb = by["Avery Stone"]
    # 7 completions + 2 incompletions per game over 3 games (+ the lateral play), 2 interceptions, a touchdown pass per game
    assert (qb.pass_cmp, qb.pass_att, qb.pass_yds, qb.pass_td, qb.pass_int, qb.games) == (22, 28, 437, 3, 2, 3)
    assert qb.points == pytest.approx(437 * 0.04 + 3 * 4 - 2 * 2) and qb.ppg == pytest.approx(qb.points / 3, abs=0.01)
    rb = by["Finn Hollis"]
    assert (rb.rush_att, rb.rush_yds, rb.rush_td, rb.rec) == (21, 174, 3, 0)
    assert rb.points == pytest.approx(174 * 0.1 + 3 * 6)
    # a touchdown pass is one for the passer AND the receiver, whichever of the two the row names as the scorer
    te = by["Ezra Pine"]
    assert (te.rec, te.rec_yds, te.rec_td) == (6, 87, 3)                      # the row names him
    rowan = by["Beck Rowan"]
    assert (rowan.rec, rowan.rec_yds, rowan.rec_td) == (18, 387, 3)           # the row names his passer
    everyone = {p.name: p for p in P.build(ROSTERS, STATS, season=2026, min_points=0)}
    assert everyone["Gray Ashby"].pass_td == 3                                # ... and Pine's passer has his three
    # the lateral: a touchdown for the back who scored, for neither the passer nor the receiver (and not a rushing one)
    assert by["Cole Marsh"].rush_td == 3 and qb.pass_td == 3
    assert any("we credit both" in c for c in P.CAVEATS) and P.SOURCE["td_rule"] == P.TD_RULE == 2
    assert any("undercounted" in c for c in P.caveats_for(1)) and P.caveats_for(None) == P.caveats_for(1)
    assert P.caveats_for(2) == P.CAVEATS and not any("undercounted" in c for c in P.CAVEATS)


def test_a_transfer_is_one_row_at_the_school_his_stats_are_for(seed):
    # Pine is on two rosters (Lakeside first in the file); every stat row of his is Harbor State's
    pine = [p for p in seed if p.athlete_id == "1005"]
    assert len(pine) == 1 and pine[0].school == "Harbor State" and pine[0].level == "FCS"
    assert len({p.athlete_id for p in seed}) == len(seed)


def test_the_floor_and_the_order():
    everyone = P.build(ROSTERS, STATS, season=2026, min_points=0)
    assert [p.name for p in everyone][:4] == ["Beck Rowan", "Finn Hollis", "Cole Marsh", "Ezra Pine"]
    assert [p.seed_rank for p in everyone] == list(range(1, len(everyone) + 1))
    pts = [p.points for p in everyone]
    assert pts == sorted(pts, reverse=True)
    assert all(p.points >= P.MIN_POINTS for p in P.build(ROSTERS, STATS, season=2026))
    assert P.season_for(1_765_000_000) == 2025          # 2025-12-06: the 2025 season's file is the newest
    assert P.season_for(1_785_000_000) == 2025          # 2026-07-25: still 2025 (the new season's file starts in August)
    assert P.season_for(1_787_000_000) == 2026          # 2026-08-17: the new season's file


def test_download_if_stale(monkeypatch, tmp_path):
    monkeypatch.delenv(P.ROSTERS_ENV, raising=False)
    monkeypatch.delenv(P.STATS_ENV, raising=False)
    from league_lab import sleeper_client as SC
    monkeypatch.setenv(SC.CACHE_DIR_ENV, str(tmp_path))
    calls: list[str] = []
    body = ROSTERS.read_bytes()

    def fetch(url, timeout):
        calls.append(url)
        return body
    p = P.download_if_stale("rosters", 2026, fetch=fetch)
    assert p == tmp_path / "cfb" / "rosters_2026.parquet" and p.read_bytes() == body
    assert calls == [P.ROSTERS_URL.format(season=2026)]
    assert P.download_if_stale("rosters", 2026, fetch=fetch) == p and len(calls) == 1
    assert P.download_if_stale("rosters", 2026, fetch=fetch, wall=lambda: p.stat().st_mtime + P.MAX_AGE_S + 1) == p
    assert len(calls) == 2

    def bad(url, timeout):
        return b"<html>nope</html>"
    assert P.download_if_stale("rosters", 2026, fetch=bad, wall=lambda: p.stat().st_mtime + P.MAX_AGE_S + 1) == p
    assert p.read_bytes() == body
    assert P.download_if_stale("stats", 2026, fetch=bad) is None                 # nothing kept, nothing downloaded
    monkeypatch.setenv(P.STATS_ENV, str(STATS))
    assert P.download_if_stale("stats", 2026, fetch=bad) == STATS                # the environment's file as is
