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
CANDIDATES_FILE = ROOT / "config" / "film" / "candidate_channels.json"
THIN_TEAMS = 10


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


SOURCES_SQL = """
select s.label, s.ref, s.channel_id, s.priority, s.enabled,
       case when not s.enabled then 'disabled'
            when s.backfill_done_at is not null or s.last_success_at is not null then 'done'
            when s.cursor_token is not null then 'backfilling'
            when s.last_error is not null then 'error'
            else 'not started' end,
       (select count(*) from film.video_source vs where vs.source_id = s.source_id),
       (select count(distinct r.video_id) from film.video_source vs join film.review r using (video_id)
         where vs.source_id = s.source_id and r.decision = 'approved' and r.reviewer = 'auto')
  from film.source s
 order by s.priority, s.source_id
"""
# one uploader's NFL film: player-games only it covers, its uploads on player-games another uploader covers too, and
# the playback of its published uploads
CHANNEL_SQL = """
with pub as (select gsis_id, game_id, video_id, channel_id, playback from film.published_nfl),
pg as (select gsis_id, game_id, count(distinct channel_id) as chans from pub
        where game_id is not null group by 1, 2)
select count(distinct (p.gsis_id, p.game_id)) filter (where pg.chans = 1),
       count(distinct p.video_id) filter (where pg.chans > 1),
       count(distinct p.video_id) filter (where p.playback = 'restricted'),
       count(distinct p.video_id) filter (where p.playback = 'untested'),
       count(distinct p.video_id) filter (where p.playback = 'confirmed'),
       count(distinct p.video_id)
  from pub p left join pg on pg.gsis_id = p.gsis_id and pg.game_id = p.game_id
 where p.channel_id = %s
"""
THIN_SQL = """
with cur as (select max(season) as s from analytics.fct_player_game),
pg as (
  select g.team, exists (select 1 from film.published_nfl f where f.gsis_id = g.gsis_id and f.game_id = g.game_id
                           and f.playback in ('confirmed', 'untested')) as good
    from analytics.fct_player_game g join cur on g.season = cur.s
   where g.season_type in ('REG', 'POST') and g.game_date <= current_date and g.team is not null
     and g.position in ('QB', 'RB', 'WR', 'TE'))
select team, count(*), count(*) filter (where good) from pg group by team
 order by count(*) filter (where good)::float / greatest(count(*), 1), count(*) desc, team
"""
MULTI_WEEK_SQL = """
with pub as (select season, phase, week, gsis_id, game_id, video_id, channel_id from film.published_nfl
              where scope = 'game' and game_id is not null and week is not null),
pg as (select season, phase, week, gsis_id, game_id, count(distinct channel_id) as chans from pub group by 1, 2, 3, 4, 5),
best as (select season, phase, week, count(*) filter (where chans > 1) as multi from pg group by 1, 2, 3
          order by 4 desc, 1 desc, 3 desc limit 1)
select b.season, b.phase, b.week, b.multi,
       (select count(*) from pub where pub.season = b.season and pub.phase = b.phase and pub.week = b.week),
       (select count(distinct video_id) from pub where pub.season = b.season and pub.phase = b.phase and pub.week = b.week),
       (select count(*) from pg where pg.season = b.season and pg.phase = b.phase and pg.week = b.week)
  from best b
"""


def candidates_config(path: Path = CANDIDATES_FILE) -> list[dict]:
    if not Path(path).exists():
        return []
    return list(json.loads(Path(path).read_text()).get("candidates") or [])


def collect_round3(conn, r: dict) -> None:
    """Round 3: per-source rows, the candidate channels one by one, the searches, the thin teams, playback and the
    week with the most multi-source player-games (flat uploads before grouping, distinct player-games after)."""
    q = lambda sql, *p: _one(conn, sql, *p)  # noqa: E731
    has_prio = q("select count(*) from information_schema.columns where table_schema = 'film' "
                 "and table_name = 'source' and column_name = 'priority'")
    if not has_prio:
        return
    r["sources"] = [{"label": a, "ref": b, "channel_id": c, "priority": d, "enabled": e, "backfill": f,
                     "uploads_cached": g, "auto_approved": h}
                    for a, b, c, d, e, f, g, h in conn.execute(SOURCES_SQL).fetchall()]
    by_channel = {x["channel_id"]: x for x in r["sources"] if x["channel_id"]}
    last = None
    if _have(conn, "film.scan_log"):
        row = conn.execute("select stats -> 'candidates' from film.scan_log where jsonb_typeof(stats -> 'candidates') "
                           "= 'array' and jsonb_array_length(stats -> 'candidates') > 0 "
                           "order by run_id desc limit 1").fetchone()
        last = {c.get("label"): c for c in (row[0] if row else []) or []}
    r["candidates"] = []
    for c in candidates_config():
        seen = (last or {}).get(c["label"]) or {}
        ch = seen.get("channel_id") if seen.get("status") == "resolved" else None
        row = {"label": c["label"], "tier": c.get("tier"), "samples": [x["video_id"] for x in c.get("samples") or []],
               "status": seen.get("status") or "not checked yet", "channel_id": ch,
               "reason": seen.get("reason"), "notes": seen.get("notes") or []}
        if ch:
            src = by_channel.get(ch) or {}
            row["source"] = {"backfill": src.get("backfill"), "priority": src.get("priority"),
                             "uploads_cached": src.get("uploads_cached"), "auto_approved": src.get("auto_approved")}
            if _have(conn, "film.playback"):
                new, alt, restricted, untested, confirmed, published = conn.execute(CHANNEL_SQL, (ch,)).fetchone()
                row.update({"new_player_games": new, "alternate_uploads": alt, "restricted": restricted,
                            "untested": untested, "confirmed": confirmed, "published": published})
        r["candidates"].append(row)
    if _have(conn, "film.search_log"):
        r["searches_by_kind"] = {k: {"24h": a, "7d": b} for k, a, b in conn.execute(
            "select kind, count(*) filter (where ran_at > now() - interval '24 hours'), "
            "count(*) filter (where ran_at > now() - interval '7 days') from film.search_log group by 1 order by 1")}
    if _have(conn, "film.candidate_channel"):
        r["candidate_channels"] = q("select count(*) from film.candidate_channel")
        r["candidate_channels_promoted"] = q("select count(*) from film.candidate_channel where promoted_at is not null")
    if _have(conn, "film.playback"):
        r["playback_published"] = dict(conn.execute(
            "select playback, count(distinct video_id) from (select video_id, playback from film.published_nfl "
            "union all select video_id, playback from film.published_prospect) x group by 1 order by 1").fetchall())
        if _have(conn, "analytics.fct_player_game"):
            r["teams"] = [{"team": t, "games": n, "with_playable_film": g} for t, n, g in conn.execute(THIN_SQL)]
    row = conn.execute(MULTI_WEEK_SQL).fetchone()
    r["multi_source_week"] = None if row is None else {
        "season": row[0], "phase": row[1], "week": row[2], "multi_source_player_games": row[3],
        "rows_before_grouping": row[4], "distinct_videos": row[5], "player_games_after_grouping": row[6]}


# DY-11 (docs/COLLEGE_FILM.md § 2): the college film per scope — the consensus top 50 (the scan's search order) and the
# whole visible board of the newest class. Rows of film.review are the scan's, published ones what the app shows.
COLLEGE_SCOPE_SQL = """
with cls as (select max(class_year) as y from prospects.board),
{scope_cte}
pub as (select p.* from film.published_prospect p join scope s using (class_year, athlete_id)),
rev as (select r.*, coalesce(r.game_id, r.hint_game_id) as gid from film.review r join scope s using (class_year, athlete_id)
         where r.decision <> 'rejected')
select (select count(*) from scope),
       (select count(distinct (class_year, athlete_id)) from pub where clip_kind = 'season_reel'),
       (select count(distinct (class_year, athlete_id)) from pub where clip_kind = 'player_game' and game_id is not null),
       (select count(distinct (class_year, athlete_id, game_id)) from pub
         where clip_kind in ('player_game', 'condensed_game') and game_id is not null),
       (select count(*) from rev where clip_kind = 'unresolved'),
       (select count(distinct (class_year, athlete_id, gid)) from rev where clip_kind = 'condensed_game' and gid is not null),
       (select count(distinct video_id) from rev),
       (select count(distinct r.video_id) from rev r join film.playback pb using (video_id) where pb.status = 'confirmed')
"""
TOP50_CTE = """
snap as (select max(c.snapshot_date) as d from prospects.consensus_rankings c, cls
          where c.draft_year = cls.y and c.methodology_version = %(m)s),
top as (select distinct c.player_key from prospects.consensus_rankings c, cls, snap
         where c.draft_year = cls.y and c.methodology_version = %(m)s and c.snapshot_date = snap.d
           and c.ranking_format in ('1qb', 'superflex') and c.consensus_rank <= %(top)s),
scope as (select distinct b.class_year, b.athlete_id from prospects.board b
            join prospects.ranking_identity i on i.athlete_id = b.athlete_id and i.draft_year = b.class_year
             and i.status in ('auto', 'confirmed') and i.player_key in (select player_key from top), cls
           where b.class_year = cls.y and not b.hidden),
"""
BOARD_CTE = """
scope as (select b.class_year, b.athlete_id from prospects.board b, cls where b.class_year = cls.y and not b.hidden),
"""
# the board's season totals against the sum of his box lines that season (a stat discrepancy: any counted column off)
DISCREPANCY_SQL = """
with cls as (select max(class_year) as y from prospects.board),
{scope_cte}
box as (select g.athlete_id, g.season, sum(g.rec) rec, sum(g.rec_yds) rec_yds, sum(g.rec_td) rec_td,
               sum(g.rush_att) rush_att, sum(g.rush_yds) rush_yds, sum(g.rush_td) rush_td,
               sum(g.pass_yds) pass_yds, sum(g.pass_td) pass_td
          from prospects.college_player_game g group by 1, 2)
select count(*) filter (where x.athlete_id is not null),
       count(*) filter (where x.athlete_id is not null and (
         (b.rec, b.rec_yds, b.rec_td, b.rush_att, b.rush_yds, b.rush_td, b.pass_yds, b.pass_td)
         is distinct from (coalesce(x.rec, 0), coalesce(x.rec_yds, 0), coalesce(x.rec_td, 0), coalesce(x.rush_att, 0),
                           coalesce(x.rush_yds, 0), coalesce(x.rush_td, 0), coalesce(x.pass_yds, 0),
                           coalesce(x.pass_td, 0))))
  from prospects.board b join scope s using (class_year, athlete_id)
  -- a line counted from the play file is another source, not a discrepancy
  left join box x on x.athlete_id = b.athlete_id and x.season = b.season and b.stats_source = 'box'
"""
COLLEGE_KEYS = ("prospects", "with_season_reel", "with_game_film", "exact_game_matches", "unresolved_clips",
                "condensed_games", "videos_indexed", "videos_playback_confirmed")


def collect_college(conn) -> dict:
    """DY-11: college coverage for the consensus top 50 and the full board, separately."""
    cols = {r[0] for r in conn.execute("select column_name from information_schema.columns where table_schema = 'film' "
                                       "and table_name = 'review'").fetchall()}
    if "clip_kind" not in cols or not _have(conn, "prospects.board", "film.playback"):
        return {}
    scopes = {"board": BOARD_CTE}
    if _have(conn, "prospects.consensus_rankings", "prospects.ranking_identity"):
        scopes = {"top50": TOP50_CTE, **scopes}
    out: dict = {}
    for name, cte in scopes.items():
        row = conn.execute(COLLEGE_SCOPE_SQL.format(scope_cte=cte), {"m": METHODOLOGY, "top": TOP}).fetchone()
        out[name] = dict(zip(COLLEGE_KEYS, row, strict=True))
        if _have(conn, "prospects.college_player_game"):
            n, off = conn.execute(DISCREPANCY_SQL.format(scope_cte=cte), {"m": METHODOLOGY, "top": TOP}).fetchone()
            out[name]["with_box_lines"], out[name]["stat_discrepancies"] = n, off
    return out


def markdown_college(r: dict) -> list[str]:
    c = r.get("college") or {}
    if not c:
        return []
    labels = {"top50": "Consensus top 50", "board": "Full board"}
    rows = [("Prospects", "prospects"), ("With a season reel (published)", "with_season_reel"),
            ("With individual game film (published)", "with_game_film"),
            ("Exact game matches (published, player + condensed)", "exact_game_matches"),
            ("Unresolved clips", "unresolved_clips"), ("Condensed games", "condensed_games"),
            ("Stat discrepancies (board totals vs box lines)", "stat_discrepancies"),
            ("Videos indexed", "videos_indexed"), ("Videos playback-tested (confirmed)", "videos_playback_confirmed")]
    head = [labels[k] for k in c]
    out = ["**College film (DY-11)**", "", "| | " + " | ".join(head) + " |", "| --- |" + " --- |" * len(head)]
    for label, key in rows:
        out.append(f"| {label} | " + " | ".join(str(c[k].get(key, "—")) for k in c) + " |")
    return out + [""]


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
    collect_round3(conn, r)
    r["college"] = collect_college(conn)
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
    lines += markdown_round3(r)
    lines += markdown_college(r)
    return "\n".join(lines)


def markdown_round3(r: dict) -> list[str]:
    out: list[str] = []
    if r.get("sources"):
        out += ["**Sources** (lower priority leads; uploaders found only by search count as 90)", "",
                "| source | channel id | priority | backfill | uploads cached | auto-approved |",
                "| --- | --- | --- | --- | --- | --- |"]
        out += [f"| {x['label'] or x['ref']} | `{x['channel_id'] or x['ref']}` | {x['priority']} | {x['backfill']} | "
                f"{x['uploads_cached']} | {x['auto_approved']} |" for x in r["sources"]]
        out.append("")
    if r.get("candidates"):
        out += ["**Candidate NFL channels** (identified by their sample uploads; playback here is the API's eligibility, "
                "not observed playback unless confirmed)", "",
                "| candidate | tier | resolved channel / skip reason | backfill | new player-games | alternate uploads | "
                "restricted | untested | confirmed |", "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
        for c in r["candidates"]:
            who = f"`{c['channel_id']}`" if c.get("channel_id") else f"{c['status']}: {c.get('reason') or '—'}"
            src = c.get("source") or {}
            out.append(f"| {c['label']} | {c['tier']} | {who} | {src.get('backfill') or '—'} | "
                       f"{c.get('new_player_games', '—')} | {c.get('alternate_uploads', '—')} | {c.get('restricted', '—')} | "
                       f"{c.get('untested', '—')} | {c.get('confirmed', '—')} |")
        out.append("")
    if r.get("searches_by_kind") is not None:
        out.append("**Searches** (100 units each): " + (", ".join(
            f"{k} {v['24h']} in 24 h / {v['7d']} in 7 days" for k, v in r["searches_by_kind"].items()) or "none")
            + (f"; candidate uploaders found {r.get('candidate_channels', 0)}, promoted "
               f"{r.get('candidate_channels_promoted', 0)}" if "candidate_channels" in r else ""))
        out.append("")
    if r.get("playback_published"):
        out += ["**Published uploads by playback:** " + ", ".join(f"{k} {v}" for k, v in r["playback_published"].items()),
                ""]
    if r.get("teams"):
        thin = r["teams"][:THIN_TEAMS]
        out += [f"**Thinnest team coverage** (QB/RB/WR/TE games this season with playable film; {THIN_TEAMS} lowest of "
                f"{len(r['teams'])})", "", "| team | with film | games |", "| --- | --- | --- |"]
        out += [f"| {t['team']} | {t['with_playable_film']} | {t['games']} |" for t in thin]
        out.append("")
    w = r.get("multi_source_week")
    if w:
        out += [f"**Grouping, {w['season']} {w['phase']} week {w['week']}** (the week with the most multi-source "
                f"player-games): before {w['rows_before_grouping']} published rows ({w['distinct_videos']} distinct "
                f"videos) → after {w['player_games_after_grouping']} player-games, {w['multi_source_player_games']} of "
                "them with more than one uploader", ""]
    return out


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
