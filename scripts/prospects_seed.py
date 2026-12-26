#!/usr/bin/env python3
"""Seed (or re-seed) our prospect board from college production — Iteration 39, DY-7 (docs/DYNASTY.md § 4b).

Reads cfbfastR-data's rosters and play-level stats for a college season (downloaded into the cache directory once a
week, or the files named by LEAGUE_LAB_CFB_ROSTERS / LEAGUE_LAB_CFB_STATS) and cfbfastR-cfb-data's schedule and box
scores (``league_lab.college_games``: the cached copies the game log's loader reads next in the nightly; **from the
files, not the database**, so this step needs no table that step writes), builds the seed with
``league_lab.prospects.build`` (one source per player-season) and upserts it into ``prospects.board`` (scripts/hosted_prospects.sql) for the class the
season feeds (2026 → 2027). **Only the seed columns are written**: a row's hand columns (our_rank, tier, notes, hidden,
fp_id, sleeper_id) are never touched. Every athlete already on the class's board is re-seeded whatever his production;
one who left the roster file keeps his row, and a line of the old play-file definition on it is cleared to null. A missing
file writes nothing: the board keeps its last seed. One transaction; a row in ``prospects.seed_runs`` records the run.

The writer is the database owner (the one writer rule, HOSTING.md § 5): the sync runs this once a night after the
SQL file with LEAGUE_LAB_HOSTED_ADMIN_URL; by hand, ``--dsn`` or the pipeline DSN from .env for a local database.

    uv run python scripts/prospects_seed.py                     # the newest season → its class, the hosted or local DSN
    uv run python scripts/prospects_seed.py --season 2026 --dry-run   # count, show the top, write data/prospects_2027.csv
    uv run python scripts/prospects_seed.py --apply-sql         # run scripts/hosted_prospects.sql first (idempotent)
"""

from __future__ import annotations

import argparse
import csv
import json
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

SEED_COLS = ["first_name", "last_name", "name", "position", "school", "conference", "level", "year", "year_word",
             "eligible", "height_in", "weight_lb", "headshot_url", "season", "games", "pass_cmp", "pass_att", "pass_yds",
             "pass_td", "pass_int", "rush_att", "rush_yds", "rush_td", "rec", "rec_yds", "rec_td", "points", "ppg",
             "seed_rank", "seed_pos_rank", "stats_source", "team_games", "box_games", "play_line"]
LINE_COLS = ["games", *P.COUNTS, "points", "ppg", "seed_rank", "seed_pos_rank"]


def dsn_from_env() -> str | None:
    if os.environ.get("LEAGUE_LAB_HOSTED_ADMIN_URL"):
        return os.environ["LEAGUE_LAB_HOSTED_ADMIN_URL"]
    try:
        from league_lab.config import get_settings
        return get_settings().pipeline_dsn()
    except Exception:  # noqa: BLE001
        return None


def ranked_ids(dsn: str | None, class_year: int) -> set[str]:
    """DY-9: the athletes an outside ranking names (prospects.ranking_identity, matched or confirmed): seeded whatever
    their production. No table, no database: none (the seed is as before)."""
    if not dsn:
        return set()
    try:
        with psycopg.connect(dsn, connect_timeout=15, application_name="league-lab-prospects-seed") as conn:
            rows = conn.execute("select distinct athlete_id from prospects.ranking_identity where draft_year = %s "
                                "and athlete_id is not null and status in ('auto', 'confirmed')", (class_year,)).fetchall()
    except psycopg.Error as exc:
        print(f"prospects: no ranked ids to keep ({type(exc).__name__}); the seed is production only", file=sys.stderr)
        return set()
    if rows:
        print(f"prospects: {len(rows)} athletes an outside ranking names are kept whatever their production")
    return {r[0] for r in rows}


def board_ids(dsn: str | None, class_year: int) -> set[str]:
    """The athletes already on the class's board: re-seeded whatever their production, so no row keeps an old line."""
    if not dsn:
        return set()
    try:
        with psycopg.connect(dsn, connect_timeout=15, application_name="league-lab-prospects-seed") as conn:
            return {r[0] for r in conn.execute("select athlete_id from prospects.board where class_year = %s", (class_year,))}
    except psycopg.Error as exc:
        print(f"prospects: no board to keep ({type(exc).__name__})", file=sys.stderr)
        return set()


def upsert(conn: psycopg.Connection, class_year: int, rows: list[P.Prospect], *, source_files: dict) -> dict:
    """Insert new rows, replace the seed columns of known ones; the hand columns are not named anywhere here."""
    cols = ["class_year", "athlete_id", *SEED_COLS]
    stmt = sql.SQL(
        "insert into prospects.board ({cols}) values ({vals}) "
        "on conflict (class_year, athlete_id) do update set {sets}, seeded_at = now() "
        "returning (xmax = 0) as inserted"
    ).format(
        cols=sql.SQL(", ").join(map(sql.Identifier, cols)),
        vals=sql.SQL(", ").join(sql.Placeholder() * len(cols)),
        sets=sql.SQL(", ").join(sql.SQL("{c} = excluded.{c}").format(c=sql.Identifier(c)) for c in SEED_COLS),
    )
    inserted = updated = 0
    with conn.cursor() as cur:
        for p in rows:
            d = P.prospect_dict(p)
            d["play_line"] = json.dumps(d["play_line"]) if d["play_line"] else None
            cur.execute(stmt, [class_year, p.athlete_id, *[d[c] for c in SEED_COLS]])
            if cur.fetchone()[0]:
                inserted += 1
            else:
                updated += 1
        # a row this seed did not write (he left the roster file) and that no seed with a source has written: its line is
        # the old play-file definition, and its rank an old order — unknown, not a number beside the new ones
        cur.execute(sql.SQL("update prospects.board set {sets} where class_year = %s and stats_source is null "
                            "and games is not null and athlete_id <> all(%s)").format(
            sets=sql.SQL(", ").join(sql.SQL("{c} = null").format(c=sql.Identifier(c)) for c in LINE_COLS)),
            (class_year, [p.athlete_id for p in rows]))
        cleared = cur.rowcount
        cur.execute(
            "insert into prospects.seed_runs (class_year, season, rows, inserted, updated, source, rosters_file, stats_file) "
            "values (%s, %s, %s, %s, %s, %s, %s, %s)",
            (class_year, rows[0].season if rows else class_year - 1, len(rows), inserted, updated,
             json.dumps(P.SOURCE, separators=(",", ":")), source_files.get("rosters"), source_files.get("stats")))
    return {"rows": len(rows), "inserted": inserted, "updated": updated, "cleared": cleared}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--season", type=int, default=None, help="the college season (default: the newest file's)")
    ap.add_argument("--class-year", type=int, default=None, help="the draft class (default: season + 1)")
    ap.add_argument("--dsn", default=None, help="the owner's connection string (default: LEAGUE_LAB_HOSTED_ADMIN_URL, else .env)")
    ap.add_argument("--min-points", type=float, default=P.MIN_POINTS)
    ap.add_argument("--apply-sql", action="store_true", help="run scripts/hosted_prospects.sql first")
    ap.add_argument("--dry-run", action="store_true", help="build the seed, write data/prospects_<class>.csv, write nothing to the database")
    ap.add_argument("--timeout", type=float, default=300.0, help="download timeout in seconds")
    a = ap.parse_args(argv)

    season = a.season or P.season_for()
    class_year = a.class_year or P.class_year_for(season)
    t0 = time.time()
    rosters = P.download_if_stale("rosters", season, timeout=a.timeout)
    stats = P.download_if_stale("stats", season, timeout=a.timeout)
    schedule = C.download_if_stale("schedule", season, timeout=a.timeout)
    box = C.download_if_stale("box", season, timeout=a.timeout)
    missing = [w for w, f in (("rosters", rosters), ("play", stats), ("schedule", schedule), ("box score", box)) if f is None]
    if missing:
        print(f"prospects: no {', '.join(missing)} file for {season} (not downloaded, none kept); nothing written",
              file=sys.stderr)
        return 2
    keep = ranked_ids(a.dsn or dsn_from_env(), class_year) | board_ids(a.dsn or dsn_from_env(), class_year)
    rows = P.build(rosters, stats, schedule_path=schedule, box_path=box, season=season, min_points=a.min_points, keep=keep)
    print(f"prospects: {len(rows)} on the {class_year} seed from the {season} season "
          f"({sum(1 for r in rows if r.level == 'FBS')} FBS; "
          + ", ".join(f"{sum(1 for r in rows if r.position == q)} {q}" for q in P.POSITIONS) + f"; read in {time.time() - t0:.1f} s)")
    src = {k: sum(1 for r in rows if r.stats_source == k) for k in ("box", "play", None)}
    print(f"prospects: season lines: {src['box']} from box scores, {src['play']} from play-by-play "
          f"({sum(1 for r in rows if r.stats_source == 'play' and r.points is None)} without touchdowns), {src[None]} with none")
    for p in rows[:5]:
        print(f"  {p.seed_rank or '-':>4} {p.name} ({p.position}, {p.school}, {p.year_word}) {p.points} pts in {p.games} games")
    files = {"rosters": P.ROSTERS_URL.format(season=season) if not os.environ.get(P.ROSTERS_ENV) else str(rosters),
             "stats": P.STATS_URL.format(season=season) if not os.environ.get(P.STATS_ENV) else str(stats)}
    files["stats"] += " + " + C.source_name("box", season)
    if a.dry_run:
        out = ROOT / "data" / f"prospects_{class_year}.csv"
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=["class_year", "athlete_id", *SEED_COLS], lineterminator="\n")
            w.writeheader()
            for p in rows:
                d = P.prospect_dict(p)
                w.writerow({"class_year": class_year, "athlete_id": p.athlete_id, **{c: d[c] for c in SEED_COLS}})
        print(f"dry run: wrote {out} and nothing to the database")
        return 0
    dsn = a.dsn or dsn_from_env()
    if not dsn:
        print("prospects: no connection string (--dsn, LEAGUE_LAB_HOSTED_ADMIN_URL or .env)", file=sys.stderr)
        return 2
    with psycopg.connect(dsn, connect_timeout=15, application_name="league-lab-prospects-seed") as conn:
        if a.apply_sql:
            conn.execute((ROOT / "scripts" / "hosted_prospects.sql").read_text())
            conn.commit()
        with conn.transaction():
            r = upsert(conn, class_year, rows, source_files=files)
        kept = conn.execute("select count(*), count(our_rank), count(*) filter (where hidden) from prospects.board where class_year = %s",
                            (class_year,)).fetchone()
    print(f"prospects: {r['inserted']} inserted, {r['updated']} updated, {r['cleared']} old lines cleared; the {class_year} board holds {kept[0]} rows, "
          f"{kept[1]} ranked by hand, {kept[2]} hidden")
    return 0


if __name__ == "__main__":
    sys.exit(main())
