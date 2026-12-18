#!/usr/bin/env python3
"""The film library in numbers (read-only) — what the automated film ingest (`.github/workflows/film_ingest.yml`,
`scripts/film_scan.py`) has put in production: sources, uploads, matches, what plays, coverage of the consensus top 50
and of each NFL week, what is left unmatched or ambiguous, and the YouTube units the scans used.

Read-only: the session is opened read-only and only SELECTs are sent. The connection string is never printed. Prints
markdown to stdout and, under GitHub Actions, appends it to the run summary ($GITHUB_STEP_SUMMARY).

    uv run python scripts/film_report.py                       # LEAGUE_LAB_HOSTED_ADMIN_URL, else .env
    uv run python scripts/film_report.py --dsn "$DSN" --json film_report.json
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

METHODOLOGY = "v1"
TOP = 50


def _have(conn, *rel: str) -> bool:
    row = conn.execute("select " + " and ".join(["to_regclass(%s) is not null"] * len(rel)), rel).fetchone()
    return bool(row and row[0])


def _one(conn, sql: str, *params):
    row = conn.execute(sql, params or None).fetchone()
    return row[0] if row else None


CONSENSUS_SQL = """
with cls as (select max(class_year) as y from prospects.board),
snap as (select max(c.snapshot_date) as d from prospects.consensus_rankings c, cls
          where c.draft_year = cls.y and c.methodology_version = %(m)s),
top as (select distinct c.player_key from prospects.consensus_rankings c, cls, snap
         where c.draft_year = cls.y and c.methodology_version = %(m)s and c.snapshot_date = snap.d
           and c.ranking_format = %(fmt)s and c.consensus_rank <= %(top)s)
select count(*),
       count(*) filter (where exists (
         select 1 from prospects.ranking_identity i, cls
          where i.draft_year = cls.y and i.player_key = t.player_key and i.status in ('auto', 'confirmed')
            and i.athlete_id is not null
            and (exists (select 1 from film.published_prospect p where p.class_year = cls.y and p.athlete_id = i.athlete_id)
                 or exists (select 1 from film.published_pin p where p.class_year = cls.y and p.athlete_id = i.athlete_id))))
  from top t
"""

WEEKS_SQL = """
with cur as (select max(season) as s from analytics.fct_player_game),
played as (select g.week, g.season_type, count(distinct g.gsis_id) as n
             from analytics.fct_player_game g, cur
            where g.season = cur.s and g.position in ('QB', 'RB', 'WR', 'TE')
            group by 1, 2),
film as (select r.week, count(distinct r.gsis_id) as n
           from film.published_nfl r, cur
          where r.season = cur.s and r.week is not null and r.scope = 'game'
          group by 1)
select (select s from cur), p.season_type, p.week, coalesce(f.n, 0), p.n
  from played p left join film f using (week)
 order by p.season_type desc, p.week
"""


def collect(conn) -> dict:
    """Every count the report shows (SELECTs only)."""
    r: dict = {}
    if not _have(conn, "film.review"):
        return {"error": "the film schema is not there (scripts/hosted_film.sql has not run)"}
    q = lambda sql, *p: _one(conn, sql, *p)  # noqa: E731
    r["sources_enabled"] = q("select count(*) from film.source where enabled")
    r["sources_disabled"] = q("select count(*) from film.source where not enabled")
    r["sources_backfill_done"] = q("select count(*) from film.source where enabled and "
                                   "(backfill_done_at is not null or last_success_at is not null)")
    r["sources_failing"] = q("select count(*) from film.source where enabled and last_error is not null")
    r["videos_cached"] = q("select count(*) from film.video_cache")
    r["videos_from_channels"] = q("select count(distinct video_id) from film.video_source")
    r["videos_playable"] = q("select count(*) from film.playable_video")
    r["videos_matched"] = q("select count(distinct video_id) from film.review")
    r["videos_unmatched"] = q("select count(*) from film.video_cache v where not exists "
                              "(select 1 from film.review r where r.video_id = v.video_id)")
    r["reviews"] = q("select count(*) from film.review")
    r["auto_approved"] = q("select count(*) from film.review where decision = 'approved' and reviewer = 'auto'")
    r["approved_by_people"] = q("select count(*) from film.review where decision = 'approved' "
                                "and reviewer is distinct from 'auto'")
    r["pending"] = q("select count(*) from film.review where decision = 'pending'")
    r["rejected"] = q("select count(*) from film.review where decision = 'rejected'")
    r["ambiguous"] = q("select count(*) from film.inbox where state = 'ambiguous'")
    r["broken"] = q("select count(*) from film.inbox where state = 'broken'")
    r["hidden"] = q("select count(*) from film.suppress")
    r["published_prospect_rows"] = q("select count(*) from film.published_prospect")
    r["published_nfl_rows"] = q("select count(*) from film.published_nfl")
    r["published_pins"] = q("select count(*) from film.published_pin")
    r["published_videos"] = q("select count(distinct video_id) from (select video_id from film.published_prospect "
                              "union select video_id from film.published_nfl) x")
    r["nfl_players_with_film"] = q("select count(distinct gsis_id) from film.published_nfl")
    r["prospects_with_film"] = q("select count(*) from (select class_year, athlete_id from film.published_prospect "
                                 "union select class_year, athlete_id from film.published_pin) x")
    r["uploaders_credited"] = q("select count(distinct channel_id) from (select channel_id from film.published_prospect "
                                "union select channel_id from film.published_nfl) x")
    r["checks"] = {
        "Jeremiah Smith 2027/5079720": q("select count(*) from film.published_prospect "
                                         "where class_year = 2027 and athlete_id = '5079720'"),
        "James Cook 00-0037248": q("select count(*) from film.published_nfl where gsis_id = '00-0037248'"),
    }
    r["consensus_top50"] = {}
    if _have(conn, "prospects.board", "prospects.consensus_rankings", "prospects.ranking_identity"):
        for fmt in ("1qb", "superflex"):
            total, with_film = conn.execute(CONSENSUS_SQL, {"m": METHODOLOGY, "fmt": fmt, "top": TOP}).fetchone()
            r["consensus_top50"][fmt] = {"ranked": total, "with_film": with_film,
                                         "pct": round(100.0 * with_film / total, 1) if total else None}
    r["nfl_weeks"] = []
    if _have(conn, "analytics.fct_player_game"):
        for season, stype, week, with_film, played in conn.execute(WEEKS_SQL).fetchall():
            r["nfl_weeks"].append({"season": season, "type": stype, "week": week, "players_with_game_film": with_film,
                                   "players_played": played})
    if _have(conn, "film.search_log"):
        r["searches_24h"] = q("select count(*) from film.search_log where ran_at > now() - interval '24 hours'")
    if _have(conn, "film.scan_log"):
        last = conn.execute("select started_at, finished_at, units, stats from film.scan_log "
                            "order by run_id desc limit 1").fetchone()
        r["last_scan"] = None if last is None else {
            "started_at": str(last[0]), "finished_at": str(last[1]), "units": last[2],
            "auto_approved": (last[3] or {}).get("auto_approved"), "proposed": (last[3] or {}).get("proposed"),
            "failed": (last[3] or {}).get("failed"), "stopped": (last[3] or {}).get("stopped")}
        r["units_24h"] = q("select coalesce(sum(units), 0) from film.scan_log where finished_at > now() - interval '24 hours'")
        r["scans_24h"] = q("select count(*) from film.scan_log where finished_at > now() - interval '24 hours'")
    return r


def markdown(r: dict, scan: dict | None = None) -> str:
    if "error" in r:
        return f"## Film library\n\n{r['error']}\n"
    lines = ["## Film library (production)", ""]
    if scan is not None:
        state = "ok" if not scan.get("sources_failed") and not scan.get("stopped") else \
            f"FAILED ({scan.get('sources_failed')} source(s) not read: {', '.join(scan.get('failed') or [])}" \
            + (f"; stopped: {scan.get('stopped')}" if scan.get("stopped") else "") + ")"
        lines += [f"**This run's scan:** {state}; {scan.get('units', '?')} API units; {scan.get('proposed', 0)} new "
                  f"proposal(s), {scan.get('auto_approved', 0)} auto-approved, {scan.get('searches', 0)} search(es), "
                  f"{scan.get('sources_added', 0)} source(s) added", ""]
    rows = [
        ("Enabled sources", f"{r['sources_enabled']} ({r['sources_backfill_done']} past their first backfill, "
                            f"{r['sources_failing']} with an error, {r['sources_disabled']} disabled)"),
        ("Videos discovered (cached)", f"{r['videos_cached']} ({r['videos_from_channels']} from the channels, "
                                       f"{r['videos_playable']} playable)"),
        ("Videos matched to a player", r["videos_matched"]),
        ("Reviews", f"{r['reviews']}: {r['auto_approved']} auto-approved, {r['approved_by_people']} approved by a person, "
                    f"{r['pending']} pending, {r['rejected']} rejected"),
        ("Videos published", f"{r['published_videos']} ({r['published_prospect_rows']} prospect rows, "
                              f"{r['published_nfl_rows']} NFL rows, {r['published_pins']} board pins credited)"),
        ("Unique NFL players with film", r["nfl_players_with_film"]),
        ("Unique prospects with film", r["prospects_with_film"]),
        ("Uploaders credited", r["uploaders_credited"]),
        ("Unmatched videos (cached, no player)", r["videos_unmatched"]),
        ("Ambiguous (held for optional review)", r["ambiguous"]),
        ("Broken (approved, not playable now)", r["broken"]),
        ("Hidden (film.suppress)", r["hidden"]),
    ]
    for fmt, c in (r.get("consensus_top50") or {}).items():
        rows.append((f"Consensus top 50 ({fmt}) with film",
                     f"{c['with_film']} of {c['ranked']} ({c['pct'] if c['pct'] is not None else '—'}%)"))
    for k, n in r["checks"].items():
        rows.append((f"Check: {k}", f"{n} published row(s)"))
    if "units_24h" in r:
        rows.append(("YouTube API units, last 24 h", f"{r['units_24h']} over {r['scans_24h']} scan(s); "
                                                     f"{r.get('searches_24h', 0)} search(es)"))
    lines += ["| | |", "| --- | --- |"] + [f"| {a} | {b} |" for a, b in rows] + [""]
    if r["nfl_weeks"]:
        lines += [f"**NFL weekly coverage, {r['nfl_weeks'][0]['season']}** (QB/RB/WR/TE who played that week with film "
                  "of that game)", "", "| week | with film | played |", "| --- | --- | --- |"]
        lines += [f"| {'P' if w['type'] == 'POST' else ''}{w['week']} | {w['players_with_game_film']} | "
                  f"{w['players_played']} |" for w in r["nfl_weeks"]]
        lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--dsn", default=None)
    ap.add_argument("--scan-stats", default=None, help="the scan's --stats-json file (this run's units and outcome)")
    ap.add_argument("--json", default=None, help="also write the counts here")
    a = ap.parse_args(argv)
    dsn = a.dsn or os.environ.get("LEAGUE_LAB_HOSTED_ADMIN_URL")
    if not dsn:
        try:
            from league_lab.config import get_settings
            dsn = get_settings().pipeline_dsn()
        except Exception:  # noqa: BLE001
            dsn = None
    if not dsn:
        print("film report: no connection string (--dsn or LEAGUE_LAB_HOSTED_ADMIN_URL)", file=sys.stderr)
        return 2
    scan = None
    if a.scan_stats and Path(a.scan_stats).exists():
        try:
            scan = json.loads(Path(a.scan_stats).read_text())
        except ValueError:
            scan = None
    import psycopg
    try:
        with psycopg.connect(dsn, connect_timeout=15, application_name="league-lab-film-report") as conn:
            conn.read_only = True
            r = collect(conn)
            conn.rollback()
    except psycopg.Error as exc:
        print(f"film report: the database could not be read ({type(exc).__name__})", file=sys.stderr)
        return 1
    md = markdown(r, scan)
    print(md)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as fh:
            fh.write(md + "\n")
    if a.json:
        Path(a.json).write_text(json.dumps({"report": r, "scan": scan}, default=str, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
