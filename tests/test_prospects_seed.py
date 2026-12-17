"""The prospect board's editorial layer (the December 2026 audit): a stats refresh never overwrites a hand column.

Two layers. Without a database: every column of ``prospects.board`` is either the key, a seed column or a hand column,
the two lists do not meet, and the seed's one statement names seed columns only. With one (``LEAGUE_LAB_TEST_PG_DSN``:
an owner's connection string to a scratch Postgres — the SQL file is run in it): the file is idempotent, a table from
before the editorial columns gains them with its ranked rows published, and a re-seed with different numbers replaces
the numbers and leaves every hand column, ``updated_at`` included, as it was.
"""

from __future__ import annotations

import importlib.util
import os
import re
from pathlib import Path

import pytest

from league_lab import prospects as P

ROOT = Path(__file__).resolve().parents[1]
SQL_FILE = ROOT / "scripts" / "hosted_prospects.sql"
CFB = Path(__file__).resolve().parent / "fixtures" / "cfb"
DSN = os.environ.get("LEAGUE_LAB_TEST_PG_DSN")


def _seed_module():
    spec = importlib.util.spec_from_file_location("prospects_seed", ROOT / "scripts" / "prospects_seed.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


S = _seed_module()


def _table_columns() -> set[str]:
    text = SQL_FILE.read_text()
    body = text[text.index("create table if not exists prospects.board ("):]
    body = body[:body.index("\n);")]
    cols = {m.group(1) for line in body.splitlines()[1:]
            if (m := re.match(r"\s{2}([a-z_]+)\s+(?:int|text|numeric|boolean|timestamptz|date)\b", line))}
    cols |= set(re.findall(r"alter table prospects\.board add column(?: if not exists)? ([a-z_]+) ", text))
    return cols


def test_every_column_is_the_key_a_seed_column_or_a_hand_column():
    cols = _table_columns()
    assert {"tier_order", "reason", "risk", "reviewed_on", "review_status", "declaration"} <= cols
    assert not set(S.SEED_COLS) & set(S.HAND_COLS)
    assert cols == {"class_year", "athlete_id", "seeded_at", *S.SEED_COLS, *S.HAND_COLS}
    # the seed writes exactly what the Prospect dataclass carries (less its key)
    assert set(S.SEED_COLS) == set(P.Prospect.__dataclass_fields__) - {"athlete_id"}


def test_the_seeds_statement_names_no_hand_column():
    stmt = S.upsert_statement().as_string(None)
    named = set(re.findall(r'"([a-z_]+)"', stmt))
    assert named == {"class_year", "athlete_id", *S.SEED_COLS}
    assert not named & set(S.HAND_COLS)
    sets = stmt[stmt.index("do update set"):]
    assert all(f'"{c}" = excluded."{c}"' in sets for c in S.SEED_COLS) and "seeded_at = now()" in sets
    for c in S.HAND_COLS:
        assert c not in stmt.replace("seeded_at", "")


def test_the_touch_trigger_watches_every_hand_column():
    text = SQL_FILE.read_text()
    fn = text[text.index("create or replace function prospects.board_touch()"):text.index("drop trigger if exists board_touch")]
    for c in set(S.HAND_COLS) - {"updated_at", "updated_by"}:
        assert f"new.{c} is distinct from old.{c}" in fn, c
    for c in S.SEED_COLS:
        assert f"new.{c} " not in fn


# ---- on a real Postgres ------------------------------------------------------------------------------------
pg = pytest.mark.skipif(not DSN, reason="LEAGUE_LAB_TEST_PG_DSN is not set (an owner's DSN to a scratch Postgres)")
OLD_TABLE = """
create schema prospects;
create table prospects.board (
  class_year int not null, athlete_id text not null, first_name text not null, last_name text not null, name text not null,
  position text not null, school text not null, conference text, level text, year int not null, year_word text not null,
  eligible text not null, height_in int, weight_lb int, headshot_url text, season int not null,
  games int not null default 0, pass_cmp int not null default 0, pass_att int not null default 0, pass_yds int not null default 0,
  pass_td int not null default 0, pass_int int not null default 0, rush_att int not null default 0, rush_yds int not null default 0,
  rush_td int not null default 0, rec int not null default 0, rec_yds int not null default 0, rec_td int not null default 0,
  points numeric(8, 2) not null default 0, ppg numeric(6, 2), seed_rank int not null, seed_pos_rank int not null,
  seeded_at timestamptz not null default now(), our_rank int, tier text, notes text, hidden boolean not null default false,
  fp_id text, sleeper_id text, highlight_url text, updated_at timestamptz, updated_by text,
  primary key (class_year, athlete_id));
"""


@pytest.fixture
def conn():
    import psycopg
    with psycopg.connect(DSN, autocommit=True) as c:
        c.execute("drop schema if exists prospects cascade")
        if not c.execute("select 1 from pg_roles where rolname = 'league_lab_app'").fetchone():
            c.execute("create role league_lab_app")
        yield c
        c.execute("drop schema if exists prospects cascade")


def _hand(c, athlete: str) -> tuple:
    return c.execute(f"select {', '.join(S.HAND_COLS)} from prospects.board where class_year = 2027 and athlete_id = %s",
                     (athlete,)).fetchone()


@pg
def test_a_reseed_replaces_the_numbers_and_keeps_every_hand_column(conn):
    sql_text = SQL_FILE.read_text()
    conn.execute(sql_text)
    conn.execute(sql_text)                                                    # idempotent
    rows = P.build(CFB / "rosters_2026.parquet", CFB / "player_stats_2026.csv", season=2026)
    with conn.transaction():
        r = S.upsert(conn, 2027, rows, source_files={})
    assert r == {"rows": len(rows), "inserted": len(rows), "updated": 0}
    assert conn.execute("select count(*), count(*) filter (where review_status = 'unreviewed') from prospects.board").fetchone() == (len(rows), len(rows))
    assert conn.execute("select source::json->>'td_rule' from prospects.seed_runs").fetchone()[0] == str(P.TD_RULE)
    a = rows[0].athlete_id
    conn.execute("""update prospects.board set review_status = 'published', tier = '1', tier_order = 2, reason = 'Wins outside.',
                           risk = 'One year of production.', reviewed_on = date '2026-12-17', our_rank = 3, notes = 'Long note.',
                           declaration = 'declared', fp_id = '123', sleeper_id = '456', highlight_url = 'abcdefghijk'
                     where class_year = 2027 and athlete_id = %s""", (a,))
    conn.execute("update prospects.board set hidden = true where class_year = 2027 and athlete_id = %s", (rows[1].athlete_id,))
    before, hidden_before = _hand(conn, a), _hand(conn, rows[1].athlete_id)
    assert before[S.HAND_COLS.index("updated_at")] is not None                # the trigger stamped the hand edit
    # the same players with different numbers and ranks (a later week's file): the refresh
    for i, p in enumerate(rows):
        p.points, p.rec_td, p.games, p.seed_rank, p.school = p.points + 10, p.rec_td + 1, p.games + 1, len(rows) - i, p.school + " U"
    with conn.transaction():
        r = S.upsert(conn, 2027, rows, source_files={})
    assert r == {"rows": len(rows), "inserted": 0, "updated": len(rows)}
    assert _hand(conn, a) == before and _hand(conn, rows[1].athlete_id) == hidden_before
    got = conn.execute("select points, rec_td, games, seed_rank, school from prospects.board where athlete_id = %s", (a,)).fetchone()
    assert (float(got[0]), got[1], got[2], got[3], got[4]) == (rows[0].points, rows[0].rec_td, rows[0].games, rows[0].seed_rank, rows[0].school)
    # a player who left the source keeps his row and his hand columns
    with conn.transaction():
        S.upsert(conn, 2027, rows[1:], source_files={})
    assert _hand(conn, a) == before
    # the constraints: a status outside the three, a declaration outside the two, a reason too long
    import psycopg
    for bad in ("review_status = 'done'", "declaration = 'maybe'", "tier_order = 0", "reason = repeat('x', 401)"):
        with pytest.raises(psycopg.errors.CheckViolation):
            conn.execute(f"update prospects.board set {bad} where athlete_id = %s", (a,))


@pg
def test_a_table_from_before_the_editorial_columns_gains_them(conn):
    conn.execute(OLD_TABLE)
    conn.execute("""insert into prospects.board (class_year, athlete_id, first_name, last_name, name, position, school, year,
                        year_word, eligible, season, seed_rank, seed_pos_rank, our_rank, notes)
                    values (2027, '1', 'A', 'B', 'A B', 'WR', 'X', 3, 'JR', 'yes', 2026, 1, 1, 1, 'kept'),
                           (2027, '2', 'C', 'D', 'C D', 'RB', 'X', 3, 'JR', 'yes', 2026, 2, 1, null, null)""")
    conn.execute(SQL_FILE.read_text())
    got = conn.execute("select athlete_id, review_status, our_rank, notes, tier_order, declaration from prospects.board order by 1").fetchall()
    assert got == [("1", "published", 1, "kept", None, None), ("2", "unreviewed", None, None, None, None)]
    conn.execute("update prospects.board set review_status = 'draft' where athlete_id = '1'")
    conn.execute(SQL_FILE.read_text())                                        # a second run never re-publishes
    assert conn.execute("select review_status from prospects.board where athlete_id = '1'").fetchone()[0] == "draft"
