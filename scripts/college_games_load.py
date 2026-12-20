#!/usr/bin/env python3
"""Load college schedules, box lines and game-time rosters for the prospect game log — DY-11 (docs/COLLEGE_FILM.md § 1).

For every season a board athlete could have played (each ``prospects.board`` season and the one before; at least the
newest season and the one before when the board is empty), reads cfbfastR-cfb-data's three files (downloaded into the
cache, a copy younger than 24 h reused during the season; or the local files named by LEAGUE_LAB_CFB_SCHEDULE /
LEAGUE_LAB_CFB_PLAYER_BOX / LEAGUE_LAB_CFB_GAME_ROSTERS, ``{season}`` replaced), builds the rows with
``league_lab.college_games`` and upserts them by ESPN id into ``prospects.college_game``, ``college_player_game`` and
``college_roster_game`` (roster rows for board athletes only). ``updated_at`` moves only when a row changes.

**A failure keeps the last valid rows**: each file is its own transaction; a download or parse failure writes nothing
for that file and logs ``ok = false`` in ``prospects.college_ingest``. The only delete: a game that is still not
completed and has gone from a schedule file that parsed whole (a rescheduled game gets a new id) — never a completed
game, never a box line. Exit 1 when any file failed (the sync prints a warning; the publish is fine).

The writer is the database owner (LEAGUE_LAB_HOSTED_ADMIN_URL); by hand, ``--dsn`` or the pipeline DSN from .env.

    uv run python scripts/college_games_load.py                       # the board's seasons and the one before each
    uv run python scripts/college_games_load.py --season 2025 --season 2026 --dry-run   # build and count, write nothing
    uv run python scripts/college_games_load.py --apply-sql           # run scripts/hosted_prospects.sql first
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

import psycopg
from psycopg import sql

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from league_lab import college_games as C  # noqa: E402
from league_lab import prospects as P  # noqa: E402

SAFE_SHRINK = 0.9          # a schedule file with fewer than 90% of the season's stored games is not trusted to prune


def dsn_from_env() -> str | None:
    if os.environ.get("LEAGUE_LAB_HOSTED_ADMIN_URL"):
        return os.environ["LEAGUE_LAB_HOSTED_ADMIN_URL"]
    try:
        from league_lab.config import get_settings
        return get_settings().pipeline_dsn()
    except Exception:  # noqa: BLE001
        return None


def board_seasons(conn: psycopg.Connection | None) -> tuple[list[int], set[str]]:
    """The seasons to load (each board season and the one before, newest first) and the board's athlete ids."""
    seasons: set[int] = set()
    athletes: set[str] = set()
    if conn is not None:
        try:
            for season, in conn.execute("select distinct season from prospects.board"):
                seasons |= {int(season), int(season) - 1}
            athletes = {r[0] for r in conn.execute("select distinct athlete_id from prospects.board")}
        except psycopg.Error as exc:
            conn.rollback()
            print(f"college games: no board to read ({type(exc).__name__}); the newest season and the one before",
                  file=sys.stderr)
    if not seasons:
        s = P.season_for()
        seasons = {s, s - 1}
    return sorted(seasons, reverse=True), athletes


def _upsert(cur: psycopg.Cursor, table: str, cols: list[str], keys: list[str], df, *, touch: bool) -> int:
    """COPY ``df`` into a temporary table, upsert it into ``table``; returns the rows inserted or changed."""
    tmp = sql.Identifier(f"_in_{table}")
    target = sql.SQL("prospects.{}").format(sql.Identifier(table))
    cur.execute(sql.SQL("create temporary table {tmp} (like {t} including defaults) on commit drop").format(tmp=tmp, t=target))
    with cur.copy(sql.SQL("copy {tmp} ({cols}) from stdin").format(
            tmp=tmp, cols=sql.SQL(", ").join(map(sql.Identifier, cols)))) as cp:
        for row in df.select(cols).iter_rows():
            cp.write_row(row)
    vals = [c for c in cols if c not in keys]
    sets = [sql.SQL("{c} = excluded.{c}").format(c=sql.Identifier(c)) for c in vals]
    if touch:
        sets.append(sql.SQL("updated_at = now()"))
    cur.execute(sql.SQL(
        "insert into {t} ({cols}) select {cols} from {tmp} on conflict ({keys}) do update set {sets} "
        "where ({old}) is distinct from ({new})").format(
        t=target, tmp=tmp, cols=sql.SQL(", ").join(map(sql.Identifier, cols)),
        keys=sql.SQL(", ").join(map(sql.Identifier, keys)), sets=sql.SQL(", ").join(sets),
        old=sql.SQL(", ").join(sql.SQL("{t}.{c}").format(t=target, c=sql.Identifier(c)) for c in vals),
        new=sql.SQL(", ").join(sql.SQL("excluded.{c}").format(c=sql.Identifier(c)) for c in vals)))
    return cur.rowcount


def _log(conn: psycopg.Connection, season: int, file: str, rows: int, ok: bool, words: str) -> None:
    conn.execute("insert into prospects.college_ingest (season, file, rows, ok, words) values (%s, %s, %s, %s, %s)",
                 (season, file, rows, ok, words[:500]))
    conn.commit()


def load_season(conn: psycopg.Connection | None, season: int, athletes: set[str], *, timeout: float) -> dict:
    """Download, parse and upsert one season's three files; each file its own transaction. Returns what happened."""
    out: dict = {"season": season, "failed": []}
    box_team: dict[tuple[str, str], str] = {}
    for kind in ("schedule", "box", "rosters"):
        name = C.source_name(kind, season)
        try:
            path = C.download_if_stale(kind, season, timeout=timeout)
            if path is None:
                raise FileNotFoundError(f"no {kind} file for {season} (not downloaded, none kept)")
            if kind == "schedule":
                df = C.build_games(path, season=season)
                table, cols, keys = "college_game", C.GAME_COLS, ["game_id"]
            elif kind == "box":
                df = C.build_player_games(path, season=season)
                table, cols, keys = "college_player_game", C.PLAYER_GAME_COLS, ["game_id", "athlete_id"]
                box_team = {(g, a): t for g, a, t in df.select("game_id", "athlete_id", "team_id").iter_rows()
                            if a in athletes and t is not None}
            else:
                df = C.build_roster_games(path, athletes=athletes, season=season, prefer_team=box_team)
                table, cols, keys = "college_roster_game", C.ROSTER_COLS, ["game_id", "athlete_id"]
            if df.height == 0 and kind != "rosters":
                raise ValueError(f"{kind} file for {season} has no rows")
            out[kind] = df.height
            if conn is None:
                continue
            pruned = 0
            with conn.transaction(), conn.cursor() as cur:
                changed = _upsert(cur, table, cols, keys, df, touch=kind != "rosters")
                if kind == "schedule":
                    stored = cur.execute("select count(*) from prospects.college_game where season = %s",
                                         (season,)).fetchone()[0]
                    if df.height >= SAFE_SHRINK * stored:
                        cur.execute("delete from prospects.college_game g where g.season = %s and not g.completed "
                                    "and not exists (select 1 from _in_college_game i where i.game_id = g.game_id)",
                                    (season,))
                        pruned = cur.rowcount
            words = f"{df.height} rows, {changed} new or changed" + (f", {pruned} unplayed games gone from the file" if pruned else "")
            out[f"{kind}_changed"] = changed
            _log(conn, season, name, df.height, True, words)
        except Exception as exc:  # noqa: BLE001 - any failure keeps the last valid rows
            if conn is not None:
                conn.rollback()
            words = f"{type(exc).__name__}: {exc}"
            print(f"college games: {kind} {season} FAILED ({words}); the last valid rows stay", file=sys.stderr)
            out["failed"].append(kind)
            if conn is not None:
                try:
                    _log(conn, season, name, 0, False, words)
                except psycopg.Error:
                    conn.rollback()
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--season", type=int, action="append", help="a college season to load (repeatable; default: the board's)")
    ap.add_argument("--dsn", default=None, help="the owner's connection string (default: LEAGUE_LAB_HOSTED_ADMIN_URL, else .env)")
    ap.add_argument("--apply-sql", action="store_true", help="run scripts/hosted_prospects.sql first")
    ap.add_argument("--dry-run", action="store_true", help="download and build, write nothing")
    ap.add_argument("--timeout", type=float, default=300.0, help="download timeout in seconds")
    a = ap.parse_args(argv)

    t0 = time.time()
    dsn = a.dsn or dsn_from_env()
    if not dsn and not a.dry_run:
        print("college games: no connection string (--dsn, LEAGUE_LAB_HOSTED_ADMIN_URL or .env)", file=sys.stderr)
        return 2
    conn = None
    if dsn:
        try:
            conn = psycopg.connect(dsn, connect_timeout=15, application_name="league-lab-college-games")
        except psycopg.Error as exc:
            if not a.dry_run:
                raise
            print(f"college games: dry run without the board ({type(exc).__name__})", file=sys.stderr)
    try:
        if conn is not None and a.apply_sql:
            conn.execute((ROOT / "scripts" / "hosted_prospects.sql").read_text())
            conn.commit()
        seasons, athletes = board_seasons(conn)
        if a.season:
            seasons = sorted(set(a.season), reverse=True)
        results = [load_season(None if a.dry_run else conn, s, athletes, timeout=a.timeout) for s in seasons]
        parts = []
        for r in results:
            s = r["season"]
            if conn is not None and not a.dry_run:
                g, pg, rg = conn.execute(
                    "select (select count(*) from prospects.college_game where season = %(s)s), "
                    "(select count(*) from prospects.college_player_game where season = %(s)s), "
                    "(select count(*) from prospects.college_roster_game where season = %(s)s)", {"s": s}).fetchone()
            else:
                g, pg, rg = r.get("schedule", 0), r.get("box", 0), r.get("rosters", 0)
            parts.append(f"{s}: {g} games, {pg} player-games, {rg} roster rows"
                         + (f" ({', '.join(r['failed'])} FAILED, last rows kept)" if r["failed"] else ""))
    finally:
        if conn is not None:
            conn.close()
    failed = any(r["failed"] for r in results)
    print(f"college games{' (dry run)' if a.dry_run else ''}: " + "; ".join(parts)
          + f"; {len(athletes)} board athletes; {time.time() - t0:.1f} s")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
