"""DY-7 (Iteration 39): the prospect seed (league_lab.prospects) on the fictional cfbfastR-shaped fixtures in
tests/fixtures/cfb: who is eligible, the one source per season line, the points and the ranks, the download rule."""

from __future__ import annotations

from pathlib import Path

import pytest

from league_lab import prospects as P

CFB = Path(__file__).resolve().parent / "fixtures" / "cfb"
ROSTERS, STATS = CFB / "rosters_2026.parquet", CFB / "player_stats_2026.csv"


SCHEDULE, BOX = CFB / "seed_schedule_2026.parquet", CFB / "seed_box_2026.parquet"


def build(**kw) -> list[P.Prospect]:
    return P.build(ROSTERS, kw.pop("stats", STATS), **{"schedule_path": SCHEDULE, "box_path": BOX, "season": 2026, **kw})


@pytest.fixture
def seed() -> list[P.Prospect]:
    return build()


def _line(p: P.Prospect) -> dict:
    return {k: getattr(p, k) for k in ("games", *P.COUNTS)}


def test_who_is_on_the_seed(seed):
    # the freshman (Oakley), the lineman (Winter), the bad year value (Quill), the roster row with no stats (Reyes) and
    # the quarterback with a few plays (Ashby, under the floor) are out; the duplicate roster row counts once. The rows
    # with a box-score season first (Cedar Tech), in points order; the play-by-play rows after them, with no rank
    assert [p.name for p in seed] == ["Beck Rowan", "Cole Marsh", "Avery Stone", "Finn Hollis", "Ezra Pine"]
    assert [p.stats_source for p in seed] == ["box", "box", "box", "play", "play"]
    assert [p.seed_rank for p in seed] == [1, 2, 3, None, None]
    assert [(p.position, p.seed_pos_rank) for p in seed] == [("WR", 1), ("RB", 1), ("QB", 1), ("RB", None), ("TE", None)]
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


def test_a_touchdown_pass_counts_for_the_passer_and_the_receiver():
    """The play file names one scorer on a touchdown pass, sometimes the passer, sometimes the receiver."""
    stats, _ = P.aggregate(STATS)
    by = {d["athlete_id"]: d for d in stats.iter_rows(named=True)}
    assert (by["1001"]["pass_td"], by["1002"]["rec_td"]) == (3, 3)         # two rows name Stone, one names Rowan
    assert (by["1007"]["pass_td"], by["1005"]["rec_td"]) == (3, 3)         # every row names the receiver
    assert (by["1002"]["rec"], by["1002"]["rec_yds"]) == (18, 387) and by["1006"]["rush_td"] == 3


def test_a_covered_team_reads_the_box_scores_whole(seed):
    """Every number of the row, and its games, from the box scores: none of the play file's beside them."""
    by = {p.name: p for p in seed}
    qb = by["Avery Stone"]
    assert _line(qb) == {"games": 3, "pass_cmp": 24, "pass_att": 30, "pass_yds": 510, "pass_td": 3, "pass_int": 2,
                         "rush_att": 9, "rush_yds": -15, "rush_td": 0, "rec": 0, "rec_yds": 0, "rec_td": 0}
    assert qb.points == pytest.approx(510 * 0.04 + 3 * 4 - 2 * 2 - 15 * 0.1) and qb.ppg == pytest.approx(qb.points / 3, abs=0.01)
    wr = by["Beck Rowan"]
    assert (wr.rec, wr.rec_yds, wr.rec_td) == (18, 375, 3) and wr.points == pytest.approx(9 + 37.5 + 18)
    assert (wr.team_games, wr.box_games) == (3, 3)
    assert wr.play_line == {"games": 3, "pass_yds": 0, "pass_int": 0, "rush_yds": 0, "rush_td": 0, "rec": 18, "rec_yds": 387}


def test_an_uncovered_team_reads_the_play_file_whole(seed):
    by = {p.name: p for p in seed}
    te = by["Ezra Pine"]                                       # one of three games has a box score
    assert (te.stats_source, te.team_games, te.box_games) == ("play", 3, 1)
    assert (te.games, te.rec, te.rec_yds, te.rec_td) == (3, 6, 87, 3) and te.points == pytest.approx(3 + 8.7 + 18)


def _plays(tmp_path, change):
    import polars as pl
    s = change(P.read_plays(STATS))
    f = tmp_path / "plays.csv"
    s.with_columns(pl.all().fill_null("NA")).write_csv(f)
    return f


def test_a_play_file_that_misses_touchdowns_gives_none(tmp_path):
    """Its touchdowns fall short of the box scores' in the games with both: unknown (null), with the points; not 0."""
    import polars as pl
    f = _plays(tmp_path, lambda s: s.with_columns(
        pl.when(pl.col("game_id") == "2").then(None).otherwise(pl.col("touchdown_player_id")).alias("touchdown_player_id")))
    by = {p.name: p for p in build(stats=f, keep={"1005"})}
    te = by["Ezra Pine"]
    assert (te.rec, te.rec_yds, te.rec_td, te.points, te.ppg) == (6, 87, None, None, None)
    assert by["Beck Rowan"].rec_td == 3                          # the box scores do not depend on it


def test_a_line_the_play_file_misses_is_unknown(tmp_path):
    """Hollis's carries are absent from the one game that has a box score: his line is not trusted, and not zero."""
    import polars as pl
    f = _plays(tmp_path, lambda s: s.filter(~((pl.col("game_id") == "101") & (pl.col("rush_player_id") == "1006")).fill_null(False)))
    rb = {p.name: p for p in build(stats=f, keep={"1006"})}["Finn Hollis"]
    assert rb.stats_source is None and set(_line(rb).values()) == {None} and rb.points is None and rb.seed_rank is None


def test_a_missing_box_score_of_the_last_days_is_said_not_a_switch(tmp_path):
    """The newest game's box score is not up yet: his line stays the box scores', two games of the team's three."""
    import polars as pl
    b = tmp_path / "box.parquet"
    pl.read_parquet(BOX).filter(pl.col("game_id") != 3).write_parquet(b)
    wr = {p.name: p for p in build(box_path=b)}["Beck Rowan"]
    assert (wr.stats_source, wr.games, wr.rec, wr.team_games, wr.box_games) == ("box", 2, 12, 3, 2)
    pl.read_parquet(BOX).filter(pl.col("game_id") != 1).write_parquet(b)          # an old gap: not covered
    assert {p.name: p for p in build(box_path=b)}["Beck Rowan"].stats_source == "play"


def test_a_kept_athlete_with_no_line_has_nulls():
    p = {p.name: p for p in build(keep={"1010"})}["Jude Reyes"]
    assert set(_line(p).values()) == {None} and (p.points, p.ppg, p.seed_rank, p.stats_source) == (None,) * 4


def test_the_floor_and_the_order():
    everyone = build(min_points=0)
    ranked = [p for p in everyone if p.seed_rank is not None]
    assert everyone[:len(ranked)] == ranked and [p.seed_rank for p in ranked] == list(range(1, len(ranked) + 1))
    pts = [p.points for p in ranked]
    assert pts == sorted(pts, reverse=True)
    assert all(p.points >= P.MIN_POINTS for p in build())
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
