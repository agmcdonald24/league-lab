#!/usr/bin/env python3
"""Load the outside rookie rankings snapshots and the ISAF consensus — Iteration 39, DY-9 (docs/HOSTING.md
§ "Outside rankings"; the tables scripts/hosted_prospect_rankings.sql; the rules ``league_lab.prospect_rankings``).

For every snapshot CSV in config/prospect_rankings/ (or --csv): read it and its manifest (DY-12: the checksum must
match, and the manifest must name the sources' pages, the collection, the methodology, the permitted use and the
validation evidence; otherwise nothing from it is written), rebuild the consensus and **stop if it does
not reproduce the snapshot's own consensus columns**, match each player to the season's roster file (cfbfastR-data's,
the same file the board's seed reads), then write in one transaction: the providers, every published rank (a repeat
load inserts nothing), the consensus, the identity proposals (a hand decision is never overwritten) and a row in
``prospects.ranking_imports`` with the reconciliation report. ``prospects.board`` is never written.

    uv run python scripts/prospect_rankings_load.py --dry-run          # the report, nothing written
    uv run python scripts/prospect_rankings_load.py --report out.md    # load and keep the report
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from league_lab import prospect_rankings as R  # noqa: E402
from league_lab import prospects as P  # noqa: E402

MANUAL = ("confirmed", "rejected")


def candidates(season: int) -> list[R.Candidate]:
    """Every QB/RB/WR/TE on the season's roster file, any class year (the year is a note, not a filter)."""
    import polars as pl

    path = P.download_if_stale("rosters", season)
    if path is None:
        raise SystemExit(f"rankings: no {season} roster file (not downloaded, none cached); nothing written")
    df = pl.read_parquet(path).filter(pl.col("position").is_in(list(P.POSITIONS)))
    out = []
    for d in df.iter_rows(named=True):
        name = f"{str(d.get('first_name') or '').strip()} {str(d.get('last_name') or '').strip()}".strip()
        year = d.get("year")
        out.append(R.Candidate(str(d["athlete_id"]), name, str(d["position"]), str(d.get("team") or ""),
                               int(year) if year is not None and 1 <= int(year) <= 4 else None))
    return out


def write(conn, path: Path, rows: list[R.Row], results: dict, matches: list[R.Match], report: str,
          manifest: dict | None = None) -> dict:
    """``manifest``: the snapshot's checked manifest (``R.read_manifest``). Its URLs, analyst and statuses fill a
    provider's columns only where they are still empty or at their default: a hand edit is never overwritten, and
    public_ok is never written."""
    import json

    r0 = rows[0]
    msrc = (manifest or {}).get("sources") or {}
    with conn.cursor() as cur:
        for s in R.SOURCES:
            m = msrc.get(s.source_id) or {}
            cur.execute(
                "insert into prospects.ranking_sources (source_id, source_name, ranking_type, formats, attribution_text, "
                "source_url, url_1qb, url_superflex, methodology_url, terms_url, analyst, provenance_status, "
                "provenance_note, provenance_checked_on, permission_individual, permission_consensus, permission_note, "
                "permission_checked_on) values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, coalesce(%s, 'unverified'), "
                "%s, %s, coalesce(%s, 'unknown'), coalesce(%s, 'unknown'), %s, %s) "
                "on conflict (source_id) do update set source_name = excluded.source_name, "
                "ranking_type = excluded.ranking_type, formats = excluded.formats, "
                "attribution_text = excluded.attribution_text, "
                "source_url = coalesce(ranking_sources.source_url, excluded.source_url), "
                "url_1qb = coalesce(ranking_sources.url_1qb, excluded.url_1qb), "
                "url_superflex = coalesce(ranking_sources.url_superflex, excluded.url_superflex), "
                "methodology_url = coalesce(ranking_sources.methodology_url, excluded.methodology_url), "
                "terms_url = coalesce(ranking_sources.terms_url, excluded.terms_url), "
                "analyst = coalesce(ranking_sources.analyst, excluded.analyst), "
                "provenance_status = case when ranking_sources.provenance_status = 'unverified' "
                "  then excluded.provenance_status else ranking_sources.provenance_status end, "
                "provenance_note = coalesce(ranking_sources.provenance_note, excluded.provenance_note), "
                "provenance_checked_on = coalesce(ranking_sources.provenance_checked_on, excluded.provenance_checked_on), "
                "permission_individual = case when ranking_sources.permission_individual = 'unknown' "
                "  then excluded.permission_individual else ranking_sources.permission_individual end, "
                "permission_consensus = case when ranking_sources.permission_consensus = 'unknown' "
                "  then excluded.permission_consensus else ranking_sources.permission_consensus end, "
                "permission_note = coalesce(ranking_sources.permission_note, excluded.permission_note), "
                "permission_checked_on = coalesce(ranking_sources.permission_checked_on, excluded.permission_checked_on), "
                "updated_at = now()",
                (s.source_id, s.name, "nfl_draft" if s.formats == (R.NFL,) else "fantasy_rookie", list(s.formats),
                 f"{s.name} ({', '.join(s.formats)}), collected {r0.snapshot_date}",
                 m.get("url"), m.get("url_1qb"), m.get("url_superflex"), m.get("methodology_url"), m.get("terms_url"),
                 m.get("analyst"), m.get("provenance_status"), m.get("provenance_note"), m.get("provenance_checked_on"),
                 m.get("permission_individual"), m.get("permission_consensus"), m.get("permission_note"),
                 m.get("permission_checked_on")))
        obs = 0
        for r in rows:
            for (sid, fmt), rank in r.ranks.items():
                cur.execute(
                    "insert into prospects.source_rankings (draft_year, player_key, source_id, ranking_format, snapshot_date, "
                    "overall_rank, source_board_depth, player_name, position, school) values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
                    "on conflict do nothing",
                    (r.draft_year, r.key, sid, fmt, r.snapshot_date, rank, R.BY_ID[sid].depth.get(fmt), r.player_name,
                     r.position, r.school))
                obs += cur.rowcount
        cons = 0
        for fmt, cs in results.items():
            for c in cs:
                cur.execute(
                    "insert into prospects.consensus_rankings (draft_year, player_key, snapshot_date, ranking_format, "
                    "methodology_version, consensus_rank, consensus_score, source_count, available_source_count, "
                    "best_source_rank, worst_source_rank, rank_standard_deviation) "
                    "values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) on conflict do nothing",
                    (r0.draft_year, c.key, r0.snapshot_date, fmt, R.METHODOLOGY, c.rank, round(c.score, 4), c.source_count,
                     c.available, c.best, c.worst, c.sd))
                cons += cur.rowcount
        kept = 0
        for m in matches:
            cur.execute(
                "insert into prospects.ranking_identity (draft_year, player_key, player_name, position, school, athlete_id, "
                "status, note) values (%s, %s, %s, %s, %s, %s, %s, %s) "
                "on conflict (draft_year, player_key) do update set player_name = excluded.player_name, "
                "school = excluded.school, athlete_id = excluded.athlete_id, status = excluded.status, note = excluded.note "
                "where prospects.ranking_identity.status not in ('confirmed', 'rejected')",
                (r0.draft_year, m.key, m.player_name, m.position, m.school, m.athlete_id, m.status, m.note or None))
            kept += cur.rowcount == 0
        digest = (manifest or {}).get("sha256")
        mjson = json.dumps(manifest) if manifest else None
        if obs or cons:
            cur.execute("insert into prospects.ranking_imports (draft_year, snapshot_date, file, players, observations, "
                        "consensus, methodology, report, sha256, manifest) values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                        (r0.draft_year, r0.snapshot_date, path.name, len(rows), obs, cons, R.METHODOLOGY, report, digest,
                         mjson))
        elif manifest:              # loaded before manifests existed: record the checksum and manifest on that import
            cur.execute("update prospects.ranking_imports set sha256 = %s, manifest = %s "
                        "where file = %s and snapshot_date = %s and sha256 is null", (digest, mjson, path.name, r0.snapshot_date))
    return {"observations": obs, "consensus": cons, "manual_kept": kept}


def dsn_from_env() -> str | None:
    if os.environ.get("LEAGUE_LAB_HOSTED_ADMIN_URL"):
        return os.environ["LEAGUE_LAB_HOSTED_ADMIN_URL"]
    try:
        from league_lab.config import get_settings
        return get_settings().pipeline_dsn()
    except Exception:  # noqa: BLE001
        return None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--csv", action="append", type=Path, default=[], help="a snapshot file (default: every file in config/prospect_rankings/)")
    ap.add_argument("--dsn", default=None, help="the owner's connection string (default: LEAGUE_LAB_HOSTED_ADMIN_URL, else .env)")
    ap.add_argument("--dry-run", action="store_true", help="print the reconciliation report; write nothing")
    ap.add_argument("--report", type=Path, default=None, help="also write the report here (Markdown)")
    ap.add_argument("--apply-sql", action="store_true", help="run scripts/hosted_prospect_rankings.sql first")
    a = ap.parse_args(argv)

    files = a.csv or R.snapshot_files()
    if not files:
        print("rankings: no snapshot files; nothing to load")
        return 0
    loaded = []
    for path in files:
        rows = R.read_snapshot(path)
        try:
            manifest = R.read_manifest(path, rows)
        except ValueError as exc:
            print(f"rankings: {exc}; nothing from it is written", file=sys.stderr)
            return 3
        results = {f: R.consensus(rows, f) for f in R.FORMATS}
        bad = R.validate(rows, results)
        if bad:
            print(f"rankings: {path.name}: the rebuilt consensus does not reproduce the snapshot ({len(bad)} differences); "
                  "nothing from it is written:\n  " + "\n  ".join(bad[:10]), file=sys.stderr)
            return 3
        matches = R.reconcile(rows, candidates(rows[0].draft_year - 1))
        report = R.report(rows, matches, results)
        counts = {s: sum(1 for m in matches if m.status == s) for s in ("auto", "school_differs", "ambiguous", "unmatched")}
        print(f"rankings: {path.name}: {len(rows)} players; consensus reproduced in both formats; identity "
              + ", ".join(f"{v} {k}" for k, v in counts.items()))
        for m in matches:            # shown as a ranked player with no board row until someone decides
            if m.status != "auto":
                print(f"  not linked: {m.player_name} ({m.position}, {m.school}): {m.status}; {m.note}")
        loaded.append((path, rows, results, matches, report, manifest))
        if a.report:
            with a.report.open("a" if len(loaded) > 1 else "w", encoding="utf-8") as fh:
                fh.write(report + "\n")
    if a.dry_run:
        for _, _, _, _, report, _ in loaded:
            print(report)
        print("dry run: nothing written")
        return 0
    dsn = a.dsn or dsn_from_env()
    if not dsn:
        print("rankings: no connection string (--dsn, LEAGUE_LAB_HOSTED_ADMIN_URL or .env)", file=sys.stderr)
        return 2
    import psycopg

    with psycopg.connect(dsn, connect_timeout=15, application_name="league-lab-prospect-rankings") as conn:
        if a.apply_sql:
            conn.execute((ROOT / "scripts" / "hosted_prospect_rankings.sql").read_text())
            conn.commit()
        for path, rows, results, matches, report, manifest in loaded:
            with conn.transaction():
                w = write(conn, path, rows, results, matches, report, manifest)
            print(f"rankings: {path.name}: {w['observations']} ranks and {w['consensus']} consensus rows inserted "
                  f"(0 = already loaded); {w['manual_kept']} hand decisions kept")
    return 0


if __name__ == "__main__":
    sys.exit(main())
