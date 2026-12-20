"""DY-11: the college game log's pipeline data (docs/COLLEGE_FILM.md § 1) on a committed excerpt of the real
cfbfastR-cfb-data files (tests/fixtures/cfb/make_dy11_fixtures.py: Ohio State's 2025 and 2026 games, Jeremiah Smith's
and Julian Sayin's box and roster rows). Every number below is read from the fixture through
``league_lab.college_games``; none is in the module.

The last test loads the fixture into a real Postgres with scripts/college_games_load.py when
``LEAGUE_LAB_COLLEGE_TEST_DSN`` names a scratch database the test may fill (it drops and recreates the ``prospects``
schema): the view's rows, the app role's grants, a rerun that changes nothing, a failed file that keeps the last rows,
and the prune of an unplayed game that left the schedule."""

from __future__ import annotations

import datetime as dt
import importlib.util
import os
import sys
from pathlib import Path

import polars as pl
import pytest

from league_lab import college_games as C

ROOT = Path(__file__).resolve().parents[1]
CFB = ROOT / "tests" / "fixtures" / "cfb"
SMITH, SAYIN, DOWNS = "5079720", "5079712", "4870706"
RUTGERS_2025, MIAMI_2025, INDIANA_2025 = "401752912", "401769070", "401777353"


def _files(season: int) -> tuple[Path, Path, Path]:
    return (CFB / f"cfb_schedules_{season}.parquet", CFB / f"player_box_{season}.parquet",
            CFB / f"game_rosters_{season}.parquet")


def _log(season: int, athletes=(SMITH,)) -> pl.DataFrame:
    s, b, r = _files(season)
    games = C.build_games(s, season=season)
    pg = C.build_player_games(b, season=season)
    rg = C.build_roster_games(r, athletes=athletes, season=season)
    return C.game_log(games, pg, rg, athletes)


def _row(log: pl.DataFrame, game_id: str) -> dict:
    rows = log.filter(pl.col("game_id") == game_id).to_dicts()
    assert len(rows) == 1
    return rows[0]


# ------------------------------------------------------------------------------------------------ Smith 2025

def test_smith_2025_schedule_and_totals():
    log = _log(2025).filter(pl.col("athlete_id") == SMITH)
    assert log.height == 14                                          # 14 Ohio State dates
    assert log["game_date"].n_unique() == 14 and set(log["school"]) == {"Ohio State"}
    played = log.filter(pl.col("status") == "played")
    assert played.height == 13
    assert (played["rec"].sum(), played["rec_yds"].sum(), played["rec_td"].sum()) == (87, 1243, 12)
    assert log.filter(pl.col("status") == "upcoming").height == 0
    assert log["targets"].null_count() == log.height                 # not in the source


def test_rutgers_has_no_stat_line_not_a_zero():
    r = _row(_log(2025), RUTGERS_2025)
    assert r["status"] == "no_stats" and r["completed"] and r["result"] == "W"
    assert all(r[c] is None for c in C.STAT_COLS)                     # unknown, never 0
    assert r["opponent"] == "Rutgers" and r["game_date"] == dt.date(2025, 11, 22)


def test_single_games():
    log = _log(2025)
    by_opp = {r["opponent"]: r for r in log.to_dicts()}
    w, m = by_opp["Washington"], by_opp["Minnesota"]
    assert (w["rec"], w["rec_yds"], w["rec_td"], w["home_away"]) == (8, 81, 1, "away")
    assert (m["rec"], m["rec_yds"], m["rec_td"], m["home_away"]) == (7, 67, 2, "home")
    assert w["rush_att"] is None                                     # no rushing row that game: null, not 0
    first3 = by_opp["Ohio"]
    assert (first3["rush_att"], first3["rush_yds"], first3["rush_td"]) == (1, 17, 1)   # categories combined once


def test_dates_neutral_sites_and_rounds():
    log = _log(2025)
    miami = _row(log, MIAMI_2025)
    assert miami["game_date"] == dt.date(2025, 12, 31)               # 2026-01-01T00:30Z is Dec 31 in New York
    assert miami["kickoff_at"] == dt.datetime(2026, 1, 1, 0, 30, tzinfo=dt.UTC)
    assert (miami["phase"], miami["home_away"], miami["round_words"]) == ("post", "neutral", "CFP Quarterfinal · Cotton Bowl")
    assert (miami["result"], miami["team_points"], miami["opp_points"]) == ("L", 14, 24)
    ind = _row(log, INDIANA_2025)
    assert (ind["home_away"], ind["opponent"], ind["round_words"], ind["phase"]) == ("neutral", "Indiana", "Big Ten Championship", "regular")
    assert ind["game_date"] == dt.date(2025, 12, 6)
    assert _row(log, "401752900")["game_date"] == dt.date(2025, 11, 15)   # UCLA: a 00:30Z kickoff on the 16th
    games = C.build_games(_files(2025)[0], season=2025)
    final = games.filter(pl.col("game_id") == "401769076").to_dicts()[0]
    assert final["round_words"] == "CFP National Championship" and final["status"] == "final"


def test_smith_2026():
    log = _log(2026).filter(pl.col("athlete_id") == SMITH)
    assert log.height == 12 and (log["status"] == "played").all()
    assert (log["rec"].sum(), log["rec_yds"].sum(), log["rec_td"].sum()) == (94, 1572, 20)


# ------------------------------------------------------------------------------------------------ the box rules

def test_passing_line_and_interceptions_only_from_passing():
    pg = C.build_player_games(_files(2025)[1], season=2025)
    sayin = pg.filter(pl.col("athlete_id") == SAYIN).sort("game_id").to_dicts()
    assert [(r["pass_cmp"], r["pass_att"], r["pass_int"]) for r in sayin] == [(13, 20, 0), (18, 19, 1), (25, 32, 2)]
    assert all(r["rec"] is None for r in sayin)
    # a defensive interception is the 'interceptions' category: not a box line, never a thrown interception
    assert pg.filter(pl.col("athlete_id") == DOWNS).height == 0
    assert pg.select("game_id", "athlete_id").is_duplicated().sum() == 0
    assert pg.filter(pl.col("athlete_id") == SMITH).height == 13


def test_upcoming_and_status_rules():
    s, b, r = _files(2026)
    games = C.build_games(s, season=2026)
    up = games.filter(pl.col("game_id") == "401874296").to_dicts()[0]
    assert (up["completed"], up["status"], up["round_words"], up["home_points"]) == (False, "scheduled", "CFP First Round", None)
    # the same log with Smith's last game not completed yet: upcoming, no result, his box row ignored for the status
    last = "401858540"
    g2 = games.with_columns(pl.when(pl.col("game_id") == last).then(False).otherwise(pl.col("completed")).alias("completed"))
    log = C.game_log(g2, C.build_player_games(b), C.build_roster_games(r, athletes=[SMITH]), [SMITH])
    row = _row(log, last)
    assert (row["status"], row["result"]) == ("upcoming", None)
    assert set(log["status"]) <= {"played", "no_stats", "upcoming"}      # never dnp: no source says so


def test_roster_rows_are_the_board_athletes_and_a_stray_team_is_ignored(tmp_path):
    r = C.build_roster_games(_files(2025)[2], athletes=[SMITH], season=2025)
    assert r.height == 14 and set(r["team_id"]) == {"194"}
    assert C.build_roster_games(_files(2025)[2], athletes=[], season=2025).height == 0
    # an athlete listed for a second team in one game (the real file has a few): the box row's team wins that game,
    # and that team's schedule never enters his log
    raw = pl.read_parquet(_files(2025)[2])
    stray = raw.filter((pl.col("athlete_id") == int(SMITH)) & (pl.col("game_id") == int(RUTGERS_2025))).with_columns(
        pl.lit(164, dtype=raw["team_id"].dtype).alias("team_id"))
    first = raw.filter((pl.col("athlete_id") == int(SMITH)) & (pl.col("game_id") == 401752677)).with_columns(
        pl.lit(164, dtype=raw["team_id"].dtype).alias("team_id"))
    f = tmp_path / "gr.parquet"
    pl.concat([first, raw, stray]).write_parquet(f)
    pg = C.build_player_games(_files(2025)[1], season=2025)
    pref = {(g, a): t for g, a, t in pg.select("game_id", "athlete_id", "team_id").iter_rows()}
    rr = C.build_roster_games(f, athletes=[SMITH], season=2025, prefer_team=pref)
    assert _row(rr, "401752677")["team_id"] == "194"
    games = C.build_games(_files(2025)[0], season=2025)
    rr_raw = C.build_roster_games(f, athletes=[SMITH], season=2025)
    log = C.game_log(games, pg, rr_raw, [SMITH])
    assert log.height == 14 and set(log["school"]) == {"Ohio State"}


# ------------------------------------------------------------------------------------------------ words and keys

def test_round_words():
    assert C.round_words("Quarterfinal", "Rose Bowl", "College Football Playoff Quarterfinal at the Rose Bowl Presented by Prudential") == "CFP Quarterfinal · Rose Bowl"
    assert C.round_words("First Round", "College Football Playoff First Round Game", "College Football Playoff First Round Game") == "CFP First Round"
    assert C.round_words(None, None, "College Football Playoff Quarterfinal at the Chick-fil-A Peach Bowl") == "CFP Quarterfinal · Peach Bowl"
    assert C.round_words(None, None, "College Football Playoff Semifinal at the Capital One Orange Bowl") == "CFP Semifinal · Orange Bowl"
    assert C.round_words(None, None, "Big Ten Championship") == "Big Ten Championship"
    assert C.round_words(None, None, "Cheez-It Citrus Bowl") == "Cheez-It Citrus Bowl"
    assert C.round_words(None, None, "Allstate Red River Rivalry") is None
    assert C.round_words(None, None, "Aflac Kickoff") is None
    assert C.round_words(None, None, None) is None and C.round_words("", "", "") is None


def test_normalize_school():
    n = C.normalize_school
    assert n("Ohio State") == "ohio state" and n("OHIO ST.") == "ohio state" and n("Michigan St") == "michigan state"
    assert n("Texas A&M") == "texas a and m"
    assert n("Miami (OH)") == "miami (oh)" and n("Miami (FL)") == "miami (fl)" and n("Miami") == "miami"
    assert n("St. John's") == "saint johns" and n("Hawaiʻi") == "hawaii" and n("San José State") == "san jose state"
    assert n("") == "" and n(None) == ""
    schools = ["Ohio State", "Ohio", "Miami", "Miami (OH)", "Penn State"]
    assert n("Ohio State Buckeyes", schools) == "ohio state"
    assert n("Ohio Bobcats", schools) == "ohio"
    assert n("Miami (OH) RedHawks", schools) == "miami (oh)"
    assert n("Miami Hurricanes", schools) == "miami"
    assert n("Penn St. Nittany Lions", schools) == "penn state"
    assert n("Oregon Ducks", schools) == "oregon ducks"                  # an unknown school: nothing stripped


# ------------------------------------------------------------------------------------------------ the files

def test_download_if_stale(monkeypatch, tmp_path):
    from league_lab import sleeper_client as SC

    for e in C.ENVS.values():
        monkeypatch.delenv(e, raising=False)
    monkeypatch.setenv(SC.CACHE_DIR_ENV, str(tmp_path))
    body = _files(2025)[0].read_bytes()
    calls: list[str] = []

    def fetch(url, timeout):
        calls.append(url)
        return body
    p = C.download_if_stale("schedule", 2025, fetch=fetch)
    assert p == tmp_path / "cfb" / "cfb_schedules_2025.parquet" and p.read_bytes() == body
    assert calls == [C.URLS["schedule"].format(season=2025)]
    assert calls[0] == "https://raw.githubusercontent.com/sportsdataverse/cfbfastR-cfb-data/main/cfb/cfb_schedules/parquet/cfb_schedules_2025.parquet"
    assert C.download_if_stale("schedule", 2025, fetch=fetch, max_age_s=3600) == p and len(calls) == 1
    later = p.stat().st_mtime + 2 * 24 * 3600
    assert C.download_if_stale("schedule", 2025, fetch=fetch, wall=lambda: later, max_age_s=24 * 3600) == p
    assert len(calls) == 2

    def bad(url, timeout):
        return b"<html>rate limited</html>"
    assert C.download_if_stale("schedule", 2025, fetch=bad, wall=lambda: later + 10 ** 6) == p   # the kept copy
    assert p.read_bytes() == body
    assert C.download_if_stale("box", 2025, fetch=bad) is None
    monkeypatch.setenv(C.ENVS["box"], str(CFB / "player_box_{season}.parquet"))
    assert C.download_if_stale("box", 2026, fetch=bad) == CFB / "player_box_2026.parquet"
    assert C.source_name("box", 2026) == str(CFB / "player_box_2026.parquet")


def test_missing_columns_fail_loudly(tmp_path):
    f = tmp_path / "x.parquet"
    pl.DataFrame({"game_id": [1]}).write_parquet(f)
    with pytest.raises(ValueError, match="lacks columns"):
        C.build_games(f)
    with pytest.raises(ValueError, match="lacks columns"):
        C.build_player_games(f)
    with pytest.raises(ValueError, match="lacks columns"):
        C.build_roster_games(f)


# ------------------------------------------------------------------------------------------------ Postgres

DSN = os.environ.get("LEAGUE_LAB_COLLEGE_TEST_DSN")


def _loader():
    spec = importlib.util.spec_from_file_location("college_games_load", ROOT / "scripts" / "college_games_load.py")
    m = importlib.util.module_from_spec(spec)
    sys.modules["college_games_load"] = m
    spec.loader.exec_module(m)
    return m


@pytest.mark.skipif(not DSN, reason="LEAGUE_LAB_COLLEGE_TEST_DSN names no scratch database")
def test_against_postgres(monkeypatch, tmp_path, capsys):
    import psycopg

    L = _loader()
    for kind, name in (("schedule", "cfb_schedules"), ("box", "player_box"), ("rosters", "game_rosters")):
        monkeypatch.setenv(C.ENVS[kind], str(CFB / f"{name}_{{season}}.parquet"))
    with psycopg.connect(DSN, autocommit=True) as c:
        c.execute("do $$ begin if not exists (select 1 from pg_roles where rolname = 'league_lab_app') then "
                  "create role league_lab_app; end if; end $$")
        c.execute("drop schema if exists prospects cascade")
        c.execute((ROOT / "scripts" / "hosted_prospects.sql").read_text())
        c.execute((ROOT / "scripts" / "hosted_prospects.sql").read_text())          # replayable
        for aid, first, last, pos in ((SMITH, "Jeremiah", "Smith", "WR"), (SAYIN, "Julian", "Sayin", "QB")):
            c.execute("insert into prospects.board (class_year, athlete_id, first_name, last_name, name, position, school, "
                      "year, year_word, eligible, season, seed_rank, seed_pos_rank) values "
                      "(2027, %s, %s, %s, %s, %s, 'Ohio State', 3, 'JR', 'yes', 2026, 1, 1)",
                      (aid, first, last, f"{first} {last}", pos))

    assert L.main(["--dsn", DSN]) == 0
    out = capsys.readouterr().out
    assert "2026: 13 games" in out and "2025: 15 games" in out
    with psycopg.connect(DSN, autocommit=True) as c:
        q = ("select count(*), count(*) filter (where status = 'played'), sum(rec), sum(rec_yds), sum(rec_td) "
             "from prospects.game_log where athlete_id = %s and season = %s")
        assert c.execute(q, (SMITH, 2025)).fetchone() == (14, 13, 87, 1243, 12)
        assert c.execute(q, (SMITH, 2026)).fetchone() == (12, 12, 94, 1572, 20)
        r = c.execute("select status, rec, result, class_year, school, opponent from prospects.game_log "
                      "where athlete_id = %s and game_id = %s", (SMITH, RUTGERS_2025)).fetchone()
        assert r == ("no_stats", None, "W", 2027, "Ohio State", "Rutgers")
        r = c.execute("select game_date, home_away, round_words, phase from prospects.game_log where athlete_id = %s "
                      "and game_id = %s", (SMITH, MIAMI_2025)).fetchone()
        assert r == (dt.date(2025, 12, 31), "neutral", "CFP Quarterfinal · Cotton Bowl", "post")
        assert c.execute("select home_away from prospects.game_log where athlete_id = %s and game_id = %s",
                         (SMITH, INDIANA_2025)).fetchone() == ("neutral",)
        cols = [d.name for d in c.execute("select * from prospects.game_log limit 0").description]
        assert cols == ["class_year", "athlete_id", "season", "game_id", "week", "phase", "round_words", "kickoff_at",
                        "game_date", "team_id", "school", "opponent_id", "opponent", "home_away", "team_points",
                        "opp_points", "result", "completed", "status", *C.STAT_COLS]
        # the Python mirror and the view agree row for row
        view = c.execute("select game_id, status, rec_yds, pass_att from prospects.game_log where athlete_id in (%s, %s) "
                         "and season = 2025 order by athlete_id, game_id", (SMITH, SAYIN)).fetchall()
        py = _log(2025, athletes=(SMITH, SAYIN)).sort("athlete_id", "game_id").select(
            "game_id", "status", "rec_yds", "pass_att").rows()
        assert view == py
        # the app role reads the view and the run log, nothing else, and cannot write
        c.execute("set role league_lab_app")
        assert c.execute("select count(*) from prospects.game_log").fetchone()[0] > 0
        assert c.execute("select count(*) from prospects.college_ingest").fetchone()[0] == 6
        for stmt in ("select 1 from prospects.college_game limit 1", "select 1 from prospects.college_player_game limit 1",
                     "delete from prospects.college_ingest"):
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                c.execute(stmt)
        c.execute("reset role")
        stamp = c.execute("select max(updated_at) from prospects.college_game").fetchone()[0]

    # a rerun changes nothing (updated_at stays: the film scan does not retry everything)
    assert L.main(["--dsn", DSN]) == 0
    capsys.readouterr()
    with psycopg.connect(DSN, autocommit=True) as c:
        assert c.execute("select max(updated_at) from prospects.college_game").fetchone()[0] == stamp
        assert c.execute("select count(*) from prospects.college_ingest where words like '%%, 0 new or changed'").fetchone()[0] == 6

    # a failed file keeps the last valid rows and says so
    monkeypatch.setenv(C.ENVS["schedule"], str(tmp_path / "missing_{season}.parquet"))
    assert L.main(["--dsn", DSN, "--season", "2025"]) == 1
    assert "schedule 2025 FAILED" in capsys.readouterr().err
    with psycopg.connect(DSN, autocommit=True) as c:
        assert c.execute("select count(*) from prospects.college_game where season = 2025").fetchone()[0] == 15
        assert c.execute("select ok from prospects.college_ingest where season = 2025 and file like %s "
                         "order by id desc limit 1", ("%missing_2025%",)).fetchone() == (False,)

    # an unplayed game gone from a whole schedule file is pruned; a completed one never is
    s = pl.read_parquet(CFB / "cfb_schedules_2026.parquet")
    s.filter(pl.col("game_id") != 401874296).write_parquet(tmp_path / "s_2026.parquet")
    monkeypatch.setenv(C.ENVS["schedule"], str(tmp_path / "s_{season}.parquet"))
    assert L.main(["--dsn", DSN, "--season", "2026"]) == 0
    s.filter(~pl.col("game_id").is_in([401874296, 401858540])).write_parquet(tmp_path / "s_2026.parquet")
    assert L.main(["--dsn", DSN, "--season", "2026"]) == 0
    with psycopg.connect(DSN, autocommit=True) as c:
        ids = {r[0] for r in c.execute("select game_id from prospects.college_game where season = 2026")}
        assert "401874296" not in ids and "401858540" in ids
