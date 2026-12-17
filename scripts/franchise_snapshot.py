"""Record tonight's franchise snapshots (docs/DYNASTY.md § 10; ``league_lab.value_snapshots``).

For each league given: read the league, its rosters, traded picks and drafts from Sleeper (read-only), price every
owned player and unspent pick with today's DynastyProcess value file in the league's own valuation format, and write
the balance sheet and every asset's price into ``franchise.snapshots`` (``scripts/hosted_franchise.sql``). One writer:
this script, as the database owner — the API only reads.

* A night on which nothing moved (same value file, same owners — the same ``content_key`` as the league's newest
  row) writes no second copy: that row's ``last_seen_on`` moves to today.
* A second run on the same day replaces the day's row.
* A redraft league is skipped unless ``--any-type`` (it has no franchise to track across seasons).
* Nothing is ever backfilled: there is no ``--date`` in the past. A price that was not written down on the day is
  not rebuilt from a later file.

    uv run python scripts/franchise_snapshot.py --league 1321941740235550720
    LEAGUE_LAB_FRANCHISE_LEAGUES=1321941740235550720,… uv run python scripts/franchise_snapshot.py
    uv run python scripts/franchise_snapshot.py --dry-run        # build and print, write nothing
    uv run python scripts/franchise_snapshot.py --apply-sql      # run scripts/hosted_franchise.sql first

Leagues: ``--league`` (repeatable), else ``LEAGUE_LAB_FRANCHISE_LEAGUES`` (comma-separated), else the pipeline's own
leagues (``LEAGUE_LAB_SLEEPER_LEAGUE_ID``). The connection: ``--dsn``, else ``LEAGUE_LAB_HOSTED_ADMIN_URL``, else the
local pipeline role from ``.env``.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import date
from pathlib import Path

import psycopg

from league_lab import anyleague as A
from league_lab import dynasty_values as DV
from league_lab import franchise_value as FV
from league_lab import value_snapshots as VS

ROOT = Path(__file__).resolve().parents[1]
LEAGUES_ENV = "LEAGUE_LAB_FRANCHISE_LEAGUES"
NEWEST_SQL = ("select taken_on, content_key from franchise.snapshots where league_key = %s and flavour = %s "
              "order by taken_on desc limit 1")
SEEN_SQL = "update franchise.snapshots set last_seen_on = %s where league_key = %s and flavour = %s and taken_on = %s"
UPSERT_SQL = """
insert into franchise.snapshots (league_key, flavour, taken_on, last_seen_on, scale, scrape_date, content_key, teams, snapshot)
values (%s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb)
on conflict (league_key, flavour, taken_on) do update
   set last_seen_on = excluded.last_seen_on, scale = excluded.scale, scrape_date = excluded.scrape_date,
       content_key = excluded.content_key, teams = excluded.teams, snapshot = excluded.snapshot, recorded_at = now()
"""


def dsn_from_env() -> str | None:
    if os.environ.get("LEAGUE_LAB_HOSTED_ADMIN_URL"):
        return os.environ["LEAGUE_LAB_HOSTED_ADMIN_URL"]
    try:
        from league_lab.config import get_settings
        return get_settings().pipeline_dsn()
    except Exception:  # noqa: BLE001
        return None


def leagues_from_env() -> list[str]:
    raw = os.environ.get(LEAGUES_ENV)
    if not raw:
        try:
            from league_lab.config import get_settings
            raw = get_settings().sleeper_league_id
        except Exception:  # noqa: BLE001
            raw = ""
    return [x.strip() for x in (raw or "").split(",") if x.strip()]


def build(league_id: str, taken_on: str, *, cl=None, table: DV.ValueTable | None = None, any_type: bool = False) -> dict | None:
    """Tonight's snapshot of one Sleeper league in its own valuation format; None for a redraft league (unless
    ``any_type``). Raises what the Sleeper client raises: the caller says which league was not read."""
    cl = cl or A.sleeper()
    t = table or DV.table()
    if not t.players:
        raise RuntimeError("no dynasty value file (not downloaded, none kept)")
    lid = A.check_id(league_id)
    lg = cl.league(lid)
    if not any_type and int((lg.get("settings") or {}).get("type") or 0) == 0:
        return None
    rosters = cl.rosters(lid)
    names = {rid: (n.get("team_name") or f"Team {rid}") for rid, n in A.team_names(rosters, cl.users(lid)).items()}
    fl = DV.flavour_for(lg.get("roster_positions") or [])
    raw = FV.raw_inventory(cl, lid, lg, rosters)
    inv = {"available": bool(raw.get("available")),
           **(FV.priced_inventory(raw, t.picks, fl, names, [int(r["roster_id"]) for r in rosters]) if raw.get("available")
              else {"picks": [], "rosters": []})}
    sheet = FV.sheet(lg, rosters, names, t.for_sleeper, fl, inv, valuation_date=t.scrape_date)
    season = int(lg["season"]) if str(lg.get("season") or "").isdigit() else None
    return VS.snapshot(sheet, inv, league_key=lid, taken_on=taken_on, source={**DV.SOURCE, "scrape_date": t.scrape_date},
                       season=season, exercised=raw.get("exercised") or [])


def record(conn: psycopg.Connection, snap: dict) -> str:
    """Write one snapshot: ``"unchanged"`` (the newest row has the same content: its ``last_seen_on`` moves),
    ``"replaced"`` (a row for today exists) or ``"inserted"``."""
    key, fl, day = snap["league_key"], snap["flavour"], snap["taken_on"]
    newest = conn.execute(NEWEST_SQL, (key, fl)).fetchone()
    if newest is not None and str(newest[0]) != day and newest[1] == snap["content_key"]:
        conn.execute(SEEN_SQL, (day, key, fl, newest[0]))
        return "unchanged"
    conn.execute(UPSERT_SQL, (key, fl, day, day, snap["scale"], snap["scrape_date"], snap["content_key"], snap["teams"],
                              json.dumps(snap, separators=(",", ":"))))
    return "replaced" if newest is not None and str(newest[0]) == day else "inserted"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--league", action="append", default=[], help="a Sleeper league id (repeatable)")
    ap.add_argument("--dsn", default=None, help="the owner's connection string (default: LEAGUE_LAB_HOSTED_ADMIN_URL, else .env)")
    ap.add_argument("--any-type", action="store_true", help="record a redraft league too")
    ap.add_argument("--apply-sql", action="store_true", help="run scripts/hosted_franchise.sql first")
    ap.add_argument("--dry-run", action="store_true", help="build and print, write nothing")
    a = ap.parse_args(argv)
    leagues = a.league or leagues_from_env()
    if not leagues:
        print(f"franchise: no league to record (--league or {LEAGUES_ENV})", file=sys.stderr)
        return 2
    today = date.today().isoformat()
    snaps, failed = [], 0
    for lid in leagues:
        try:
            s = build(lid, today, any_type=a.any_type)
        except Exception as exc:  # noqa: BLE001 - one league not read never stops the others
            failed += 1
            print(f"franchise: league {lid} not recorded: {type(exc).__name__}: {str(exc).splitlines()[0] if str(exc) else ''}", file=sys.stderr)
            continue
        if s is None:
            print(f"franchise: league {lid} is a redraft league: skipped")
            continue
        top = min(s["rosters"], key=lambda r: r["rank"]) if s["rosters"] else None
        print(f"franchise: league {lid} {s['flavour']} on {today} (values of {s['scrape_date']}): {s['teams']} rosters, "
              f"{len(s['assets']['players'])} players, {len(s['assets']['picks'])} unspent picks"
              + (f"; first by player value {top['team_name']} {top['player_value']:,}" if top else "")
              + f"; {len(json.dumps(s, separators=(',', ':'))) // 1024} KB")
        snaps.append(s)
    if a.dry_run:
        print("dry run: nothing written")
        return 1 if failed and not snaps else 0
    dsn = a.dsn or dsn_from_env()
    if not dsn:
        print("franchise: no connection string (--dsn, LEAGUE_LAB_HOSTED_ADMIN_URL or .env)", file=sys.stderr)
        return 2
    with psycopg.connect(dsn, connect_timeout=15, application_name="league-lab-franchise-snapshot") as conn:
        if a.apply_sql:
            conn.execute((ROOT / "scripts" / "hosted_franchise.sql").read_text())
            conn.commit()
        for s in snaps:
            with conn.transaction():
                print(f"franchise: league {s['league_key']} {record(conn, s)}")
    return 1 if failed and not snaps else 0


if __name__ == "__main__":
    sys.exit(main())
