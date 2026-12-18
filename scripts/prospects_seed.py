#!/usr/bin/env python3
"""Seed (or re-seed) our prospect board from college production — Iteration 39, DY-7 (docs/DYNASTY.md § 4b).

Reads cfbfastR-data's rosters and play-level stats for a college season (downloaded into the cache directory once a
week, or the files named by LEAGUE_LAB_CFB_ROSTERS / LEAGUE_LAB_CFB_STATS), builds the seed with
``league_lab.prospects.build`` and upserts it into ``prospects.board`` (scripts/hosted_prospects.sql) for the class the
season feeds (2026 → 2027). **Only the seed columns are written**: a row's hand columns (our_rank, tier, notes, hidden,
fp_id, sleeper_id) are never touched, and a player who left the source keeps his row. One transaction; a row in
``prospects.seed_runs`` records the run.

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

from league_lab import prospects as P  # noqa: E402

SEED_COLS = ["first_name", "last_name", "name", "position", "school", "conference", "level", "year", "year_word",
             "eligible", "height_in", "weight_lb", "headshot_url", "season", "games", "pass_cmp", "pass_att", "pass_yds",
             "pass_td", "pass_int", "rush_att", "rush_yds", "rush_td", "rec", "rec_yds", "rec_td", "points", "ppg",
             "seed_rank", "seed_pos_rank"]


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
            cur.execute(stmt, [class_year, p.athlete_id, *[d[c] for c in SEED_COLS]])
            if cur.fetchone()[0]:
                inserted += 1
            else:
                updated += 1
        cur.execute(
            "insert into prospects.seed_runs (class_year, season, rows, inserted, updated, source, rosters_file, stats_file) "
            "values (%s, %s, %s, %s, %s, %s, %s, %s)",
            (class_year, rows[0].season if rows else class_year - 1, len(rows), inserted, updated,
             json.dumps(P.SOURCE, separators=(",", ":")), source_files.get("rosters"), source_files.get("stats")))
    return {"rows": len(rows), "inserted": inserted, "updated": updated}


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
    if rosters is None or stats is None:
        print(f"prospects: no {'rosters' if rosters is None else 'play'} file for {season} (not downloaded, none kept); nothing written",
              file=sys.stderr)
        return 2
    keep = ranked_ids(a.dsn or dsn_from_env(), class_year)
    rows = P.build(rosters, stats, season=season, min_points=a.min_points, keep=keep)
    print(f"prospects: {len(rows)} on the {class_year} seed from the {season} season "
          f"({sum(1 for r in rows if r.level == 'FBS')} FBS; "
          + ", ".join(f"{sum(1 for r in rows if r.position == q)} {q}" for q in P.POSITIONS) + f"; read in {time.time() - t0:.1f} s)")
    for p in rows[:5]:
        print(f"  {p.seed_rank:>4} {p.name} ({p.position}, {p.school}, {p.year_word}) {p.points} pts in {p.games} games")
    files = {"rosters": P.ROSTERS_URL.format(season=season) if not os.environ.get(P.ROSTERS_ENV) else str(rosters),
             "stats": P.STATS_URL.format(season=season) if not os.environ.get(P.STATS_ENV) else str(stats)}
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
    print(f"prospects: {r['inserted']} inserted, {r['updated']} updated; the {class_year} board holds {kept[0]} rows, "
          f"{kept[1]} ranked by hand, {kept[2]} hidden")
    return 0


if __name__ == "__main__":
    sys.exit(main())
