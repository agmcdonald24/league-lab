#!/usr/bin/env python3
"""Find film for the short list of players on the approved channels and playlists — Iteration 39, DY-8; DY-8b the NFL
film (docs/HOSTING.md § "The film library", docs/FILM_ROOM.md; the tables scripts/hosted_film.sql; the rules
``league_lab.film``).

Automated since 2026-12-18 (the owner's decision: no manual step; a wrong match is fixed afterwards). Each run:

1. adds the channels of ``config/film/sources.json`` that ``film.source`` does not have (enabled; an existing row —
   one the owner disabled, relabelled, re-levelled or re-prioritised — is never changed); then (round 3) identifies the
   candidate NFL channels of ``config/film/candidate_channels.json`` by their sample uploads (one videos.list, one
   channels.list: the uploader's channel id, never a handle) and registers each confirmed one the same way (NFL,
   priority 50, highest tier first); a missing or conflicting sample skips that candidate with the reason;
2. for every enabled ``film.source``: resolves the channel's uploads playlist once (channels.list), reads its newest
   page(s) (playlistItems.list, 50 a page) — a new source first reads back to the start of its seasons (college: the
   season before the current one too; NFL: the current season), ``BACKFILL_PAGES`` a run, resuming across runs until
   complete (``backfill_done_at``) — looks the uploads up in batches of 50 (videos.list), caches what is needed for 30
   days, records which sources each upload was found on (``film.video_source``), and proposes one ``film.review`` row
   for each upload whose title names a target of the source's level (``college``, ``nfl`` or ``both``);
3. hydrates the known-good uploads of ``config/film/pilot_samples.json`` (one videos.list per 50; a manifest key that
   checks out against the database links its video directly: ``film: verified ...``);
4. searches (search.list, 100 units) for film still missing — the consensus top-50 prospects' missing season reels
   and their targets' games of the last 8 days without film (DY-11, ``college_tasks``); the NFL games of the
   latest week and a 4-week retry window with no playable film (published with playback confirmed or untested), those
   with only restricted film after them, each game at most 3 times in 30 days and not within its cooldown; and a
   bounded share (``DISCOVERY_SHARE``, 25%) for creator discovery on the teams with the thinnest coverage — within
   ``--search-units`` (``film.search_log``; a query is not repeated while recent). The uploaders of individual NFL
   uploads that searches find are kept in ``film.candidate_channel``; one that meets the promotion rule
   (``promotion_rule``) becomes a recurring NFL source (priority 60). ``film.playback`` follows every cache write
   (metadata), and the uploads of ``config/film/playback_confirmed.json`` are marked confirmed;
5. (DY-11) classifies every college row again and resolves its game against ``prospects.game_log``
   (``reconcile_college``: no game yet, never resolved, or resolved before the schedule's newest change; a person's
   link is never changed) and logs per season the new reels, matched games, condensed games, unmatched uploads and
   restricted embeds;
6. approves every unambiguous, playable proposal as reviewer ``auto`` (``league_lab.film.auto_decision``; switch:
   ``LEAGUE_LAB_FILM_AUTO=0`` or ``--no-auto`` keeps everything pending). A decision a person made — approved,
   rejected, corrected — is never touched, and a rescan proposes nothing twice (the unique indexes on the immutable
   proposal, ``on conflict do nothing``). The owner rejects a wrong match in film.inbox; it stays rejected.

The scan never writes ``prospects.board``.

The targets. College: ``film.target``, the first 50 of our_rank, and the latest 1QB and Superflex consensus top 50s
(``prospects.consensus_rankings`` → ``prospects.ranking_identity``, unique auto/confirmed links to visible board rows
only; without the rankings tables, the first two). NFL: ``film.nfl_target`` plus the current season's QB/RB/WR/TE who
played (``analytics.fct_player_game``); the scan copies their identity into ``film.nfl_player`` (no film view reads
``analytics``). A weekly NFL title ("Week 12 2026") is resolved to the one game the player played that week from his
own game rows; none or two → no game hint.

The window. A nightly reads back to the last fully read window minus three days, at most ``--pages`` pages. A window
that runs out of pages keeps a cursor (the next page token, the window's fixed lower and upper bounds) and the next run
carries on from it; the watermark moves only once a window is read to its start, and only in the same transaction as
what was read. An invalid saved token reads the window again from the newest upload (the overlap is deduplicated).

Cost (YouTube Data API v3: channels.list, playlistItems.list and videos.list cost 1 unit a call; the default project
quota is 10,000 units a day, search.list included): per source a
channels.list once ever (the ids are kept), at most ``--pages`` playlistItems.list, one videos.list per 50 uploads; then
one videos.list per 50 of the uploads a review points at (approved ones every run, others after 20 days) and the
board's pins (every run); search.list costs 100 a call (default budget 2,000 = 20 searches). The run's own cap is
``--max-units`` (default 4,000, so the nightly and a manual film ingest fit one day's quota); the shares of the seeds,
the searches and the refresh are reserved before the sources are read. A transient failure is retried with jitter; a spent quota
stops the run (``film: FAILED ...``, exit 1).

The key is ``LEAGUE_LAB_YOUTUBE_API_KEY`` (a GitHub Actions secret on the nightly; restrict it to the YouTube Data API).
It is sent to googleapis.com only, never printed, never in an error message. Nothing about a league, a team or our
ranks is sent: only channel, playlist and video ids.

    uv run python scripts/film_scan.py --dry-run                               # read, match, print; write nothing
    uv run python scripts/film_scan.py --dry-run --source @SomeChannel --name "Jeremiah Smith"   # no database needed
    uv run python scripts/film_scan.py                                         # the nightly: scan, refresh, expire
    uv run python scripts/film_scan.py --backfill --since 2026-08-01 --pages 10   # older uploads, resumable
    uv run python scripts/film_scan.py --cleanup-only                          # expiry only: no key, no YouTube call
"""

from __future__ import annotations

import argparse
import json
import os
import random
import re
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from league_lab import film as F  # noqa: E402

API = "https://www.googleapis.com/youtube/v3/"
KEY_ENV = "LEAGUE_LAB_YOUTUBE_API_KEY"
TOP_RANKED = 50      # the first 50 of our_rank join the targets automatically
TOP_CONSENSUS = 50   # and the first 50 of the latest 1QB and Superflex consensus
METHODOLOGY = "v1"   # league_lab.prospect_rankings.METHODOLOGY (the board's active consensus methodology)
NFL_POSITIONS = ("QB", "RB", "WR", "TE")
NFL_SEASONS_BACK = 2  # the game index for weekly hints: the current season and the two before it
RETRIES = 2           # a transient failure is tried this many more times
BACKFILL_PAGES = 40   # a source still backfilling reads this many pages a run (resumable) back to its start date
AUTO_ENV = "LEAGUE_LAB_FILM_AUTO"   # 1 (default): approve the unambiguous matches; 0: everything waits in film.inbox
SEARCH_ENV = "LEAGUE_LAB_FILM_SEARCH_UNITS"   # the run's search.list budget in units (100 a search; default 2,000)
SEARCH_UNITS = 2000
SEARCH_COST = 100
SEARCH_REPEAT_DAYS = 7
SOURCES_FILE = ROOT / "config" / "film" / "sources.json"
SEEDS_FILE = ROOT / "config" / "film" / "pilot_samples.json"
CANDIDATES_FILE = ROOT / "config" / "film" / "candidate_channels.json"   # round 3: channels known only by sample uploads
CONFIRMED_FILE = ROOT / "config" / "film" / "playback_confirmed.json"   # round 3: uploads a person saw play here
CANDIDATE_PRIORITY = 50       # a candidate channel confirmed by its samples
TIERS = ("highest", "high", "medium")
# round 3: the NFL search's shape (the share of the NFL searches kept for finding new creators, the retry window of
# older unresolved games, how often one game is searched again and at most how often in all)
DISCOVERY_SHARE = 0.25
RETRY_WEEKS = 4
GAME_COOLDOWN_DAYS = 2        # the latest week's game
RETRY_COOLDOWN_DAYS = 4       # an older game in the retry window
GAME_MAX_SEARCHES = 3         # per game in 30 days, then it waits for a channel scan to find it
TEAM_COOLDOWN_DAYS = 7        # a team's creator-discovery search
PROMOTE_ENV = "LEAGUE_LAB_FILM_PROMOTE"

_QUOTA = ("quotaExceeded", "dailyLimitExceeded", "budget")
_TRANSIENT = ("HTTP 5", "HTTP 429", "rateLimitExceeded", "userRateLimitExceeded", "backendError", "Timeout",
              "ConnectError", "ReadError", "RemoteProtocolError")


class ApiError(Exception):
    """A failed call, in words that carry no key and no URL."""

    @property
    def stops(self) -> bool:
        """The quota (YouTube's or the run's budget) is spent: no further call is made."""
        return any(w in str(self) for w in _QUOTA)

    @property
    def transient(self) -> bool:
        return not self.stops and any(w in str(self) for w in _TRANSIENT)

    @property
    def bad_token(self) -> bool:
        return "invalidPageToken" in str(self) or "pageToken" in str(self)


Getter = Callable[[str, dict], dict]


class YouTube:
    """A thin GET on the Data API. ``http`` stands in for tests: ``(resource, params) -> dict``."""

    def __init__(self, key: str | None, http: Getter | None = None, max_units: int = 500,
                 sleep: Callable[[float], None] = time.sleep):
        self._key = key
        self._http = http
        self._sleep = sleep
        self.units = 0
        self.max_units = max_units
        self.reserve = 0          # units kept back for the refresh of approved film and pins

    def get(self, resource: str, params: dict, cost: int = 1) -> dict:
        for attempt in range(RETRIES + 1):
            if self.units + cost > self.max_units - self.reserve:
                raise ApiError(f"the run's budget of {self.max_units} units is spent"
                               + (f" ({self.reserve} kept for later steps)" if self.reserve else ""))
            self.units += cost
            try:
                return self._once(resource, params)
            except ApiError as exc:
                if not exc.transient or attempt == RETRIES:
                    raise
                self._sleep(2 ** attempt + random.uniform(0, 1))
        raise AssertionError("unreachable")

    def _once(self, resource: str, params: dict) -> dict:
        if self._http is not None:
            return self._http(resource, dict(params))
        try:
            r = httpx.get(API + resource, params={**params, "key": self._key}, timeout=20.0)
        except httpx.HTTPError as exc:
            raise ApiError(f"{resource}: {type(exc).__name__}") from None
        if r.status_code != 200:
            reason = ""
            try:
                errs = r.json().get("error", {}).get("errors") or []
                reason = errs[0].get("reason", "") if errs else ""
            except ValueError:
                pass
            raise ApiError(f"{resource}: HTTP {r.status_code}{' ' + reason if reason else ''}")
        return r.json()

    # -- the three calls
    def resolve(self, ref: str) -> tuple[str | None, str]:
        """(channel id, playlist id) for a source ref."""
        kind = F.source_kind(ref)
        if kind == "playlist":
            return None, ref
        params = {"part": "id,contentDetails", "maxResults": 1}
        params["forHandle" if kind == "handle" else "id"] = ref
        items = self.get("channels", params).get("items") or []
        if not items:
            raise ApiError(f"channels: no channel for {ref}")
        up = ((items[0].get("contentDetails") or {}).get("relatedPlaylists") or {}).get("uploads")
        if not up:
            raise ApiError(f"channels: {ref} has no uploads playlist")
        return items[0]["id"], up

    def page(self, playlist_id: str, token: str | None = None) -> dict:
        params = {"part": "contentDetails", "playlistId": playlist_id, "maxResults": 50}
        if token:
            params["pageToken"] = token
        return self.get("playlistItems", params)

    def search(self, query: str, published_after: datetime | None = None) -> list[str]:
        """search.list (100 units): up to 25 video ids for a query, most relevant first. Only the query (a player's
        name and school / week) is sent."""
        params = {"part": "id", "type": "video", "q": query, "maxResults": 25, "order": "relevance",
                  "regionCode": "US", "safeSearch": "none"}
        if published_after is not None:
            params["publishedAfter"] = published_after.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        items = self.get("search", params, cost=SEARCH_COST).get("items") or []
        ids = [((it.get("id") or {}).get("videoId")) for it in items]
        return list(dict.fromkeys(v for v in ids if v and F.youtube_id(v)))

    def videos(self, ids: list[str]) -> list[F.Video]:
        """Each id once, in batches of 50; an id YouTube no longer returns comes back ``available=False``."""
        out: list[F.Video] = []
        uniq = list(dict.fromkeys(ids))
        for i in range(0, len(uniq), 50):
            chunk = uniq[i:i + 50]
            got = {it["id"]: F.video_from_api(it)
                   for it in self.get("videos", {"part": "snippet,status,contentDetails", "id": ",".join(chunk),
                                                 "maxResults": 50}).get("items") or []}
            out += [got.get(v) or F.gone(v) for v in chunk]
        return out


@dataclass
class Source:
    source_id: int | None
    ref: str
    label: str | None
    channel_id: str | None
    playlist_id: str | None
    last_success_at: datetime | None
    resume_token: str | None = None
    resume_before: datetime | None = None
    level: str = "both"
    cursor_token: str | None = None
    cursor_since: datetime | None = None
    cursor_started: datetime | None = None
    backfill_done_at: datetime | None = None


@dataclass
class Read:
    ids: list[str]
    covered: bool          # the window was read to its start (a nightly may advance its watermark)
    next_token: str | None


def read_window(yt: YouTube, playlist_id: str, since: datetime | None, pages: int, start_token: str | None = None) -> Read:
    """Newest first, until an upload older than ``since`` or ``pages`` pages. ``since`` None: the first pass, one page,
    covered by definition. A failed page raises (the caller records it and advances nothing)."""
    ids: list[str] = []
    token = start_token
    for _ in range(max(1, pages)):
        pg = yt.page(playlist_id, token)
        items = F.playlist_items(pg)
        ids += [v for v, _ in items if v not in ids]
        token = pg.get("nextPageToken")
        if since is None:
            return Read(ids, True, None)
        if any(p is not None and p < since for _, p in items) or not token:
            return Read(ids, True, None)
    return Read(ids, False, token)


def targets_for(level: str, college: list[F.Target], nfl: list[F.NflTarget]) -> list[F.Target | F.NflTarget]:
    """The targets a source of this level is matched against."""
    return ([*college] if level in ("college", "both") else []) + ([*nfl] if level in ("nfl", "both") else [])


def proposals_for(videos: list[F.Video], targets: list[F.Target | F.NflTarget], games: list[F.GameRow],
                  hidden_videos: set[str] = frozenset(), hidden_channels: set[str] = frozenset(),
                  college_games: dict | None = None) -> list[F.Proposal]:
    """The matches, NFL ones with the game their week (or the opponent the title names) resolves to — a "Week N" with
    no year takes the current season only when the upload came within 14 days of that game; college ones classified
    and resolved against the athlete's schedule (``college_games``: (class_year, athlete_id) → his
    prospects.game_log rows; None when that view is not there yet); a hidden video or channel proposes nothing."""
    out: list[F.Proposal] = []
    latest = max((g.season for g in games), default=None)
    by_key = {(t.class_year, t.athlete_id): t for t in targets if isinstance(t, F.Target)}
    for v in videos:
        if v.video_id in hidden_videos or (v.channel_id and v.channel_id in hidden_channels):
            continue
        for p in F.match(v, targets):
            if p.athlete_id is not None:
                tg = by_key.get((p.class_year, p.athlete_id))
                p = college_proposal(p, v.title, v.description, v.published_at,
                                     F.name_forms(tg.name, list(tg.aliases)) if tg else [], college_games)
            if p.gsis_id:
                p = F.nfl_season(p, v.published_at, latest)
                inferred = F.infer_season(p, v.published_at, games)
                if inferred is not None:
                    p = replace(p, hint_season=inferred)
                g = F.resolve_game(games, p.gsis_id, p.hint_season, p.hint_week, p.hint_round, p.hint_phase) \
                    or F.resolve_by_opponent(games, p, v.title, v.published_at)
                p = with_conflict(F.with_game(p, g), v.title)
            out.append(p)
    return out


def college_proposal(p: F.Proposal, title: str | None, description: str | None, published_at: datetime | None,
                     names: list[str], college_games: dict | None) -> F.Proposal:
    """DY-11: a college proposal classified (season reel, part of a season, one game, a team's condensed game) and, for
    a game, resolved against the athlete's own schedule; None for ``college_games`` (no prospects.game_log yet) leaves a
    game clip unresolved for the next scan to retry."""
    clip = F.classify(title, description, published_at, tuple(names))
    res = None
    if college_games is not None and clip.kind in F.GAME_KINDS:
        res = F.resolve_college_game(college_games.get((p.class_year, p.athlete_id), []), clip, title, published_at,
                                     tuple(names))
    return F.apply_college(p, clip, res)


def with_conflict(p: F.Proposal, title: str | None) -> F.Proposal:
    """The proposal marked (in its words too: film.inbox lists it as ambiguous) when the title's opponent contradicts
    the schedule's; the opponent itself always stays the schedule's."""
    why = F.opponent_conflict(p, title)
    if why is None:
        return p
    return replace(p, conflict=why, matched_on=f"{p.matched_on} (the opponent contradicts the schedule: {why})"[:500])


def _who(p: F.Proposal) -> str:
    return f"nfl {p.gsis_id}" if p.gsis_id else f"{p.class_year}/{p.athlete_id}"


# ------------------------------------------------------------------------------------------------- the database

def _have(conn, *relations: str) -> bool:
    row = conn.execute("select " + " and ".join(["to_regclass(%s) is not null"] * len(relations)), relations).fetchone()
    return bool(row and row[0])


def load_sources(conn) -> list[Source]:
    """The enabled sources with their level (the matching honours it) and their cursors."""
    rows = conn.execute("select source_id, ref, label, channel_id, playlist_id, last_success_at, resume_token, resume_before, "
                        "level, cursor_token, cursor_since, cursor_started, backfill_done_at "
                        "from film.source where enabled order by priority, source_id").fetchall()
    return [Source(*r) for r in rows]


COLLEGE_SQL = """
with cls as (select max(class_year) as y from prospects.board),
ranked as (
  select b.class_year, b.athlete_id from prospects.board b, cls
   where b.class_year = cls.y and b.our_rank is not null and not b.hidden
   order by b.our_rank, b.seed_rank limit %(top)s)
{consensus_cte}
select b.class_year, b.athlete_id, b.name, coalesce(t.aliases, '{{}}'), b.position, b.school
  from prospects.board b
  left join film.target t using (class_year, athlete_id)
 where not b.hidden
   and (t.athlete_id is not null
        or (b.class_year, b.athlete_id) in (select class_year, athlete_id from ranked)
        {consensus_or})
 order by b.class_year desc, b.our_rank nulls last, b.seed_rank, b.athlete_id
"""
# the latest snapshot of the board's methodology (as api/league_lab_api/prospects.py reads it), the top 50 of each of
# the 1QB and Superflex consensus, through unique auto / confirmed identity links only (one ranked key per athlete)
CONSENSUS_CTE = """,
snap as (
  select max(c.snapshot_date) as d from prospects.consensus_rankings c, cls
   where c.draft_year = cls.y and c.methodology_version = %(method)s),
top as (
  select distinct c.player_key from prospects.consensus_rankings c, cls, snap
   where c.draft_year = cls.y and c.methodology_version = %(method)s and c.snapshot_date = snap.d
     and c.ranking_format in ('1qb', 'superflex') and c.consensus_rank <= %(top_c)s),
linked as (
  select i.athlete_id from prospects.ranking_identity i, cls
   where i.draft_year = cls.y and i.status in ('auto', 'confirmed') and i.athlete_id is not null
     and i.athlete_id !~ '^rk:' and i.player_key in (select player_key from top)
     and (select count(*) from prospects.ranking_identity j
           where j.draft_year = i.draft_year and j.athlete_id = i.athlete_id and j.status in ('auto', 'confirmed')) = 1)
"""
CONSENSUS_OR = "or (b.class_year = (select y from cls) and b.athlete_id in (select athlete_id from linked))"


def load_targets(conn) -> list[F.Target]:
    """film.target, the first TOP_RANKED of our_rank and the latest consensus top TOP_CONSENSUS (1QB and Superflex) on
    the newest class, each prospect once; hidden prospects are never targets. Without the rankings tables, the first
    two; without the board, none."""
    if not _have(conn, "prospects.board"):
        return []
    rankings = _have(conn, "prospects.consensus_rankings", "prospects.ranking_identity")
    sql = COLLEGE_SQL.format(consensus_cte=CONSENSUS_CTE if rankings else "", consensus_or=CONSENSUS_OR if rankings else "")
    rows = conn.execute(sql, {"top": TOP_RANKED, "top_c": TOP_CONSENSUS, "method": METHODOLOGY}).fetchall()
    seen: set[tuple[int, str]] = set()
    out = []
    for r in rows:
        if (r[0], r[1]) not in seen:
            seen.add((r[0], r[1]))
            out.append(F.Target(r[0], r[1], r[2], tuple(r[3]), r[4], r[5]))
    return out


ANALYTICS = ("analytics.fct_player_game", "analytics.dim_player", "analytics.dim_game")
NFL_PART_CTE = """
with cur as (select max(season) as s from analytics.fct_player_game),
part as (
  select distinct on (g.gsis_id) g.gsis_id, g.team
    from analytics.fct_player_game g, cur
   where g.season = cur.s and g.position = any(%(pos)s)
   order by g.gsis_id, g.game_date desc nulls last, g.week desc)
"""
NFL_PLAYER_UPSERT = NFL_PART_CTE + """,
ids as (select gsis_id from part union select gsis_id from film.nfl_target
        union select gsis_id from film.review where gsis_id is not null)
insert into film.nfl_player (gsis_id, name, position, team, updated_at)
select p.gsis_id, p.player_name, p.position, coalesce(part.team, p.latest_team), now()
  from ids join analytics.dim_player p using (gsis_id) left join part using (gsis_id)
 where p.player_name is not null and p.gsis_id ~ '^00-[0-9]{7}$'
on conflict (gsis_id) do update set name = excluded.name, position = excluded.position, team = excluded.team,
                                    updated_at = excluded.updated_at
"""
NFL_TARGETS_ANALYTICS = NFL_PART_CTE + """,
ids as (select gsis_id from part union select gsis_id from film.nfl_target)
select p.gsis_id, p.player_name, p.position, coalesce(part.team, p.latest_team), coalesce(t.aliases, '{}')
  from ids join analytics.dim_player p using (gsis_id) left join part using (gsis_id)
  left join film.nfl_target t using (gsis_id)
 where p.player_name is not null and p.gsis_id ~ '^00-[0-9]{7}$'
 order by p.gsis_id
"""
NFL_TARGETS_COPY = """
select t.gsis_id, p.name, p.position, p.team, t.aliases
  from film.nfl_target t join film.nfl_player p using (gsis_id) order by t.gsis_id
"""


def load_nfl_targets(conn, write: bool) -> list[F.NflTarget]:
    """film.nfl_target plus the current season's QB/RB/WR/TE who played, named from analytics; ``write`` refreshes the
    private copy film.nfl_player (every target and every reviewed player). Without analytics (a failed nightly, a local
    database): film.nfl_target named from the last copy."""
    if conn is None or not _have(conn, "film.nfl_target"):
        return []
    if _have(conn, *ANALYTICS):
        if write:
            conn.execute(NFL_PLAYER_UPSERT, {"pos": list(NFL_POSITIONS)})
        rows = conn.execute(NFL_TARGETS_ANALYTICS, {"pos": list(NFL_POSITIONS)}).fetchall()
    else:
        rows = conn.execute(NFL_TARGETS_COPY).fetchall()
    return [F.NflTarget(r[0], r[1], tuple(r[4] or ()), r[2], r[3]) for r in rows]


GAMES_SQL = """
select g.gsis_id, g.season, g.week, g.season_type, d.game_type, g.game_id, g.team, g.opponent_team, g.game_date
  from analytics.fct_player_game g
  left join analytics.dim_game d on d.game_id = g.game_id
 where g.gsis_id = any(%s)
   and g.season >= (select max(season) - %s from analytics.fct_player_game)
"""


def load_games(conn, gsis_ids: list[str]) -> list[F.GameRow]:
    """The games the NFL targets played (their team that day), for the weekly hints; [] without analytics."""
    if conn is None or not gsis_ids or not _have(conn, *ANALYTICS):
        return []
    return [F.GameRow(*r) for r in conn.execute(GAMES_SQL, (list(gsis_ids), NFL_SEASONS_BACK)).fetchall()]


GAME_LOG_SQL = """
select class_year, athlete_id, game_id, season, game_date, week, phase, round_words, school, opponent, opponent_id,
       completed
  from prospects.game_log
 order by class_year, athlete_id, season, game_date, game_id
"""


def load_college_games(conn) -> dict[tuple[int, str], list[F.CollegeGame]] | None:
    """DY-11: every board athlete's schedule rows (prospects.game_log, docs/COLLEGE_FILM.md § 1), by (class_year,
    athlete_id); None when the view is not there (the first run before the pipeline: resolution waits for it)."""
    if conn is None or not _have(conn, "prospects.game_log"):
        return None
    out: dict[tuple[int, str], list[F.CollegeGame]] = {}
    for r in conn.execute(GAME_LOG_SQL).fetchall():
        out.setdefault((r[0], str(r[1])), []).append(
            F.CollegeGame(str(r[2]), r[3], r[4], r[5], r[6], r[7], r[8], r[9], None if r[10] is None else str(r[10]),
                          r[11]))
    return out


def schedule_updated(conn) -> datetime | None:
    """The newest change to the college schedule (a row resolved before it is resolved again)."""
    if conn is None or not _have(conn, "prospects.college_game"):
        return None
    if "updated_at" not in _columns(conn, "prospects", "college_game"):
        return None
    return conn.execute("select max(updated_at) from prospects.college_game").fetchone()[0]


RECONCILE_SQL = """
select r.review_id, r.video_id, r.proposed_class_year, r.proposed_athlete_id, r.class_year, r.athlete_id, r.decision,
       r.reviewer, r.matched_on, r.clip_kind, r.match_reason, r.matched_at, r.game_id, r.hint_game_id,
       r.season, r.scope, r.coverage, r.week, r.team, r.opponent, r.phase, r.game_date, r.angle, r.tags,
       v.title, v.description, v.published_at, b.name, coalesce(t.aliases, '{}')
  from film.review r
  join film.video_cache v on v.video_id = r.video_id
  join prospects.board b on b.class_year = r.class_year and b.athlete_id = r.athlete_id
  left join film.target t on t.class_year = r.class_year and t.athlete_id = r.athlete_id
 where r.athlete_id is not null
 order by r.review_id
"""
HINTS_SQL = """
update film.review set clip_kind = %(kind)s, match_reason = %(why)s, matched_at = coalesce(%(at)s, matched_at),
       hint_season = %(season)s, hint_scope = %(scope)s, hint_coverage = %(coverage)s, hint_week = %(week)s,
       hint_game_id = %(game_id)s, hint_team = %(team)s, hint_opponent = %(opponent)s, hint_phase = %(phase)s,
       hint_game_date = %(game_date)s
 where review_id = %(id)s
"""
RELINK_SQL = """
update film.review set season = %(season)s, scope = %(scope)s, coverage = %(coverage)s, game_id = %(game_id)s,
       week = %(week)s, team = %(team)s, opponent = %(opponent)s, phase = %(phase)s, game_date = %(game_date)s,
       reason = %(reason)s
 where review_id = %(id)s and reviewer = 'auto' and decision = 'approved'
"""


def _human(decision: str, reviewer: str | None) -> bool:
    return reviewer is not None and not (reviewer == "auto" and decision == "approved")


def reconcile_college(conn, targets: list[F.Target], college_games: dict | None, *, auto: bool) -> dict:
    """DY-11's backfill, every scan: each college review row the scan owns (pending and nobody's, or approved by
    'auto') is classified again from its title and, when it has no game, has never been resolved, or was resolved
    before the schedule's newest change, resolved again against the athlete's schedule. A pending row takes the
    result as hints (and approves itself when it qualifies); an 'auto' row takes it as its link. A row a person decided
    keeps its link: it only gets a classification when it has none. Without prospects.game_log only unclassified rows
    are touched (a game clip stays unresolved, retried next scan). Returns {'changed', 'approved'}."""
    out = {"changed": 0, "approved": 0}
    if conn is None or not _have(conn, "prospects.board", "film.review"):
        return out
    newest = schedule_updated(conn)
    conn.execute("select set_config('film.writer', 'scan', true)")       # the trigger keeps an 'auto' row the scan's
    rows = conn.execute(RECONCILE_SQL).fetchall()
    decided = []
    with conn.pipeline():                # writes only, no answer read: one stream, not a round trip a row
        for (rid, vid, pcy, paid, _cy, _aid, decision, reviewer, matched_on, kind, _why, at, game_id, hint_game_id,
             season, scope, coverage, week, team, opponent, phase, game_date, angle, tags,
             title, desc, published, name, aliases) in rows:
            names = F.name_forms(name, list(aliases or ()))
            if _human(decision, reviewer):
                if kind is None:
                    clip = F.classify(title, desc, published, tuple(names))
                    k = ("player_game" if game_id is not None and clip.kind not in F.GAME_KINDS else
                         "unresolved" if game_id is None and clip.kind in F.GAME_KINDS else clip.kind)
                    conn.execute("update film.review set clip_kind = %s, match_reason = coalesce(match_reason, %s) "
                                 "where review_id = %s", (k, "linked by a person", rid))
                    out["changed"] += 1
                continue
            if reviewer == "auto" and decision != "approved":
                continue
            eff = game_id if decision == "approved" else hint_game_id
            if college_games is None:
                if kind is not None:
                    continue
            elif not (kind is None or eff is None or at is None or (newest is not None and at < newest)):
                continue
            h_season, h_scope, h_cov = F.hints(title, desc)
            week_h, rnd = F.week_hint(title)
            v = F.Video(video_id=vid, title=title, description=desc, published_at=published)
            hits = max(1, len(F.match(v, list(targets)))) if targets else 1
            p = F.Proposal(vid, pcy, paid, matched_on or "", h_season, h_scope, h_cov, hint_week=week_h, hint_round=rnd,
                           hits=hits, hint_angle=angle, hint_tags=tuple(tags or ()))
            p = college_proposal(p, title, desc, published, names, college_games)
            resolved = p.match_reason != F.NO_SCHEDULE
            conn.execute(HINTS_SQL, {"id": rid, "kind": p.clip_kind, "why": p.match_reason,
                                     "at": F.now() if resolved else None, "season": p.hint_season, "scope": p.hint_scope,
                                     "coverage": p.hint_coverage, "week": p.hint_week, "game_id": p.hint_game_id,
                                     "team": p.hint_team, "opponent": p.hint_opponent, "phase": p.hint_phase,
                                     "game_date": p.hint_game_date})
            changed = (p.clip_kind, p.hint_game_id) != (kind, eff)
            d = F.auto_decision(p, title)
            if decision == "approved" and d is not None:
                new = (d.season, d.scope, d.coverage, d.game_id, d.week, d.team, d.opponent, d.phase, d.game_date)
                if new != (season, scope, coverage, game_id, week, team, opponent, phase, game_date):
                    conn.execute(RELINK_SQL, {"id": rid, "season": d.season, "scope": d.scope, "coverage": d.coverage,
                                              "game_id": d.game_id, "week": d.week, "team": d.team,
                                              "opponent": d.opponent, "phase": d.phase, "game_date": d.game_date,
                                              "reason": d.reason})
                    changed = True
            elif decision == "approved" and d is None and season is not None and season != p.hint_season \
                    and season not in F.playing_years(F.norm(title)):
                # approved for a season the title does not name (a milestone read as a year): back to the scan
                conn.execute("update film.review set decision = 'pending', reviewer = null, reason = %s where review_id = %s "
                             "and reviewer = 'auto' and decision = 'approved'",
                             (f"auto approval withdrawn: {season} is not a season the title names", rid))
                changed = True
            elif decision == "pending" and d is not None and auto:
                decided.append((p, d))
            out["changed"] += int(changed)
    if decided:
        out["approved"] = auto_approve(conn, decided)
    return out


SEASON_COUNTS_SQL = """
select coalesce(r.season, r.hint_season) as season,
       count(*) filter (where r.clip_kind = 'season_reel' and r.proposed_at >= %(t)s),
       count(*) filter (where r.clip_kind = 'player_game' and r.matched_at >= %(t)s
                          and coalesce(r.game_id, r.hint_game_id) is not null),
       count(*) filter (where r.clip_kind = 'condensed_game' and r.matched_at >= %(t)s
                          and coalesce(r.game_id, r.hint_game_id) is not null),
       count(*) filter (where r.clip_kind = 'unresolved' and (r.matched_at >= %(t)s or r.proposed_at >= %(t)s)),
       count(*) filter (where pb.status = 'restricted' and (r.matched_at >= %(t)s or r.proposed_at >= %(t)s))
  from film.review r
  left join film.playback pb on pb.video_id = r.video_id
 where r.athlete_id is not null and r.decision <> 'rejected'
   and (r.matched_at >= %(t)s or r.proposed_at >= %(t)s)
 group by 1
"""


def college_season_counts(conn, since: datetime) -> dict:
    """This run's college film per season: new reels, matched player games, matched condensed games, unmatched
    uploads, restricted embeds (rows proposed or resolved since ``since``)."""
    if conn is None or not _have(conn, "film.playback"):
        return {}
    return {("unknown" if r[0] is None else r[0]): dict(zip(("new_reels", "matched_games", "condensed_games",
                                                              "unmatched", "restricted"), r[1:], strict=True))
            for r in conn.execute(SEASON_COUNTS_SQL, {"t": since}).fetchall()}


def newest_first(counts: dict) -> list[tuple]:
    """The seasons of ``college_season_counts``, newest first, "unknown" (no season in the title) last."""
    return sorted(counts.items(), key=lambda kv: kv[0] if isinstance(kv[0], int) else -1, reverse=True)


def suppressed(conn) -> tuple[set[str], set[str]]:
    if conn is None or not _have(conn, "film.suppress"):
        return set(), set()
    rows = conn.execute("select kind, ref from film.suppress").fetchall()
    return {r for k, r in rows if k == "video"}, {r for k, r in rows if k == "channel"}


CACHE_COLS = ["video_id", "source_id", "channel_id", "channel_title", "title", "description", "tags", "published_at",
              "duration_s", "privacy", "upload_status", "embeddable", "region_blocked", "region_allowed", "available",
              "checked_at", "expires_at"]


def put_cache(conn, videos: list[F.Video], source_id: int | None, checked: datetime) -> None:
    """The API fields, refreshed; the first source an upload was found on stays (the uploader is channel_id)."""
    sets = ", ".join(f"{c} = excluded.{c}" for c in CACHE_COLS if c not in ("video_id", "source_id"))
    stmt = (f"insert into film.video_cache ({', '.join(CACHE_COLS)}) values ({', '.join(['%s'] * len(CACHE_COLS))}) "
            f"on conflict (video_id) do update set {sets}, "
            f"source_id = coalesce(film.video_cache.source_id, excluded.source_id)")
    with conn.cursor() as cur:          # executemany: one batch, not a round trip a row (the hosted database is far away)
        cur.executemany(stmt, [[v.video_id, source_id, v.channel_id, v.channel_title, v.title, v.description, v.tags,
                                v.published_at, v.duration_s, v.privacy, v.upload_status, v.embeddable, v.region_blocked,
                                v.region_allowed, v.available, checked, F.expiry(checked)] for v in videos])
    put_playback(conn, videos, checked)


def playback_status(v: F.Video) -> tuple[str, str]:
    """(status, reason) from metadata alone (the same rule as film.playback_from): never 'confirmed'."""
    if not v.available or v.privacy != "public" or v.upload_status not in (None, "processed"):
        return "unavailable", ("removed or private" if not v.available else f"not public ({v.privacy})"
                               if v.privacy != "public" else f"not processed ({v.upload_status})")
    if "US" in (v.region_blocked or []) or (v.region_allowed and "US" not in v.region_allowed):
        return "unavailable", "blocked in the US"
    if v.embeddable is not True:
        return "restricted", "the owner turned embedding off: link only"
    return "untested", "from metadata"


PLAYBACK_SQL = """
insert into film.playback (video_id, status, reason, checked_at) values (%s, %s, %s, %s)
on conflict (video_id) do update set
  status = case when excluded.status = 'untested' and film.playback.status = 'confirmed' then 'confirmed'
                else excluded.status end,
  reason = case when excluded.status = 'untested' and film.playback.status = 'confirmed' then film.playback.reason
                else excluded.reason end,
  checked_at = excluded.checked_at
"""


def put_playback(conn, videos: list[F.Video], checked: datetime) -> None:
    """film.playback from each upload's metadata: unavailable / restricted override anything; otherwise untested, or
    confirmed when a trusted signal already said so. No browser report reaches this table."""
    if not _have(conn, "film.playback"):
        return
    with conn.cursor() as cur:
        cur.executemany(PLAYBACK_SQL, [(v.video_id, *playback_status(v), checked) for v in videos])


def confirmed_ids(path: Path | None = CONFIRMED_FILE) -> list[str]:
    if path is None or not Path(path).exists():
        return []
    ids = json.loads(Path(path).read_text()).get("video_ids") or []
    return [v for v in dict.fromkeys(ids) if F.youtube_id(v) == v]


def confirm_playback(conn, ids: list[str]) -> int:
    """The trusted path: uploads a person saw play here (config/film/playback_confirmed.json) become 'confirmed' while
    their metadata allows playing (an 'untested' row); restricted and unavailable stay what the metadata says."""
    if not ids or not _have(conn, "film.playback"):
        return 0
    return conn.execute("update film.playback set status = 'confirmed', reason = 'seen playing on the site "
                        "(config/film/playback_confirmed.json)', checked_at = now() "
                        "where video_id = any(%s) and status = 'untested'", (ids,)).rowcount


def put_memberships(conn, video_ids: list[str], source_id: int) -> None:
    with conn.cursor() as cur:
        cur.executemany("insert into film.video_source (video_id, source_id) values (%s, %s) on conflict do nothing",
                        [(vid, source_id) for vid in dict.fromkeys(video_ids)])


LABELS_SQL = """
update film.review r set angle = coalesce(r.angle, %(angle)s),
                         tags = case when cardinality(r.tags) = 0 then %(tags)s::text[] else r.tags end
 where r.video_id = %(video_id)s
   and r.proposed_gsis_id is not distinct from %(gsis_id)s::text
   and r.proposed_class_year is not distinct from %(class_year)s::int
   and r.proposed_athlete_id is not distinct from %(athlete_id)s::text
   and (r.reviewer is null or r.reviewer = 'auto')
   and ((r.angle is null and %(angle)s::text is not null) or (cardinality(r.tags) = 0 and cardinality(%(tags)s::text[]) > 0))
"""


def propose(conn, proposals: list[F.Proposal]) -> int:
    """Pending rows; a proposal already made (whatever was decided or corrected since) is skipped — except that the
    uploader's angle and tags fill a row the scan made before they existed (never one a person decided)."""
    if not proposals:
        return 0
    with conn.cursor() as cur:
        cur.executemany(
            "insert into film.review (video_id, proposed_class_year, proposed_athlete_id, proposed_gsis_id, matched_on, "
            "hint_season, hint_scope, hint_coverage, hint_week, hint_game_id, hint_team, hint_opponent, hint_phase, "
            "hint_game_date, class_year, athlete_id, gsis_id, angle, tags, clip_kind, match_reason, matched_at) "
            "values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, "
            "case when %s then now() end) on conflict do nothing",
            [(p.video_id, p.class_year, p.athlete_id, p.gsis_id, p.matched_on, p.hint_season, p.hint_scope,
              p.hint_coverage, p.hint_week, p.hint_game_id, p.hint_team, p.hint_opponent, p.hint_phase,
              p.hint_game_date, p.class_year, p.athlete_id, p.gsis_id, p.hint_angle, list(p.hint_tags),
              p.clip_kind, p.match_reason, p.clip_kind is not None and p.match_reason != F.NO_SCHEDULE)
             for p in proposals])
        n = cur.rowcount                # the rows added, over the whole batch
        # a row just added has its labels already, so LABELS_SQL finds only the older ones that lack them
        cur.executemany(LABELS_SQL, [{"video_id": p.video_id, "gsis_id": p.gsis_id, "class_year": p.class_year,
                                      "athlete_id": p.athlete_id, "angle": p.hint_angle, "tags": list(p.hint_tags)}
                                     for p in proposals if p.hint_angle or p.hint_tags])
    return n


def cached_videos(conn) -> list[tuple[F.Video, str]]:
    """Every cached upload still in date that an enabled source found, with the level its sources allow: a target
    added today is matched against the last 30 days' uploads, under the same source rules as a fresh read."""
    rows = conn.execute(
        """
        select v.video_id, v.title, v.description, v.available, v.channel_id, v.published_at,
               bool_or(s.level in ('college', 'both')), bool_or(s.level in ('nfl', 'both'))
          from film.video_cache v
          join film.video_source vs on vs.video_id = v.video_id
          join film.source s on s.source_id = vs.source_id and s.enabled
         where v.expires_at > now()
         group by v.video_id, v.title, v.description, v.available, v.channel_id, v.published_at
         order by v.video_id
        """).fetchall()
    out = []
    for vid, title, desc, avail, ch, pub, col, nfl in rows:
        level = "both" if col and nfl else "college" if col else "nfl"
        out.append((F.Video(video_id=vid, title=title, description=desc, available=avail, channel_id=ch,
                            published_at=pub), level))
    return out


def due_for_refresh(conn) -> list[str]:
    """Cached uploads a review points at: approved and featured ones every run (a published item is revalidated
    nightly: public → unlisted, removed, a changed channel), the others once checked more than REFRESH_AFTER_DAYS ago."""
    return [r[0] for r in conn.execute(
        """
        select distinct v.video_id from film.video_cache v join film.review r using (video_id)
         where v.checked_at < now() - make_interval(days => %s) or r.featured_priority is not null
            or r.decision = 'approved'
         order by 1
        """, (F.REFRESH_AFTER_DAYS,)).fetchall()]


def pins(conn) -> list[tuple[int, str, str, str, str]]:
    """(class_year, athlete_id, video id or '', the board's value, the board's name) of every hand-picked tape."""
    if not _have(conn, "prospects.board"):
        return []
    out = []
    for cy, aid, url, name in conn.execute("select class_year, athlete_id, highlight_url, name from prospects.board "
                                           "where highlight_url is not null order by 1, 2").fetchall():
        out.append((cy, aid, F.youtube_id(url) or "", url, name))
    return out


def pin_kind(v: F.Video | None, name: str | None) -> str | None:
    """DY-11: the hydrated pin's classification from its title (None when it was not found)."""
    if v is None or not v.available or not v.title:
        return None
    return F.classify(v.title, v.description, v.published_at, tuple(F.name_forms(name or ""))).kind


def put_pins(conn, checks: list[tuple]) -> None:
    """(class_year, athlete_id, video id, ok, words, the board's value[, clip_kind]) per pin."""
    with conn.cursor() as cur:
        cur.execute("delete from film.pin_check")
        for c in checks:
            c = (*c, None) if len(c) == 6 else c
            cur.execute("insert into film.pin_check (class_year, athlete_id, video_id, ok, words, highlight_url, "
                        "clip_kind) values (%s, %s, %s, %s, %s, %s, %s)", c)


def expire(conn) -> tuple[int, int]:
    """Delete cache rows past their 30 days, then the pending reviews whose upload is no longer cached and the
    memberships of uploads no longer cached. Approved reviews stay (the inbox lists them as broken; the app's views hide
    them), and so do rejected ones: a rejection must outlive the cache, or a later scan would approve the match again. Needs no key and makes no YouTube call: it runs when the scan is off or failing too."""
    gone = conn.execute("delete from film.video_cache where expires_at <= now()").rowcount
    stale = conn.execute("delete from film.review r where r.decision = 'pending' "
                         "and not exists (select 1 from film.video_cache v where v.video_id = r.video_id)").rowcount
    if _have(conn, "film.video_source"):
        conn.execute("delete from film.video_source s "
                     "where not exists (select 1 from film.video_cache v where v.video_id = s.video_id)")
    if _have(conn, "film.playback"):          # what we derived; a trusted confirmation is kept for a re-cache
        conn.execute("delete from film.playback p where p.status <> 'confirmed' "
                     "and not exists (select 1 from film.video_cache v where v.video_id = p.video_id)")
    if _have(conn, "film.candidate_channel"):  # the API's channel title: refreshed on each sighting or blanked at 30 days
        conn.execute("update film.candidate_channel set title = null "
                     "where title is not null and last_checked < now() - make_interval(days => %s)", (F.CACHE_DAYS,))
    return gone, stale


def pin_words(v: F.Video | None) -> tuple[bool, str | None]:
    if v is None:
        return False, "not a YouTube link"
    if not v.available:
        return False, "not found or private"
    if v.privacy == "unlisted":
        return False, "unlisted"
    if v.embeddable is False:
        return False, "the owner turned embedding off"
    return True, None


# ------------------------------------------------------------------------------------------------- automation (2026-12-18)
# The owner's decision: discovery → matching → publication with no manual step. Wrong matches are acceptable at first;
# the owner rejects them in film.inbox (they stay rejected). LEAGUE_LAB_FILM_AUTO=0 (or --no-auto) keeps all pending.

AUTO_SQL = """
update film.review r
   set decision = 'approved', season = %(season)s, scope = %(scope)s, coverage = %(coverage)s,
       game_id = %(game_id)s, week = %(week)s, team = %(team)s, opponent = %(opponent)s, phase = %(phase)s,
       game_date = %(game_date)s, reviewer = 'auto', reason = %(reason)s, reviewed_at = now()
 where r.video_id = %(video_id)s
   and r.proposed_gsis_id is not distinct from %(gsis_id)s::text
   and r.proposed_class_year is not distinct from %(class_year)s::int
   and r.proposed_athlete_id is not distinct from %(athlete_id)s::text
   -- only a proposal nobody has decided or edited: a human decision (any reviewer) is never touched
   and r.decision = 'pending' and r.reviewer is null
   and r.gsis_id is not distinct from r.proposed_gsis_id
   and r.class_year is not distinct from r.proposed_class_year
   and r.athlete_id is not distinct from r.proposed_athlete_id
   -- playable right now: public, processed, current, not region-blocked, not suppressed
   and exists (select 1 from film.playable_video v where v.video_id = r.video_id)
"""


def auto_decisions(videos: list[F.Video], props: list[F.Proposal]) -> list[tuple[F.Proposal, F.AutoDecision]]:
    """The proposals that approve themselves (league_lab.film.auto_decision), with what they write."""
    titles = {v.video_id: v.title for v in videos}
    out = []
    for p in props:
        d = F.auto_decision(p, titles.get(p.video_id))
        if d is not None:
            out.append((p, d))
    return out


def auto_approve(conn, decided: list[tuple[F.Proposal, F.AutoDecision]]) -> int:
    """Approve the unambiguous pending proposals as reviewer 'auto'. A rejected, approved or edited row is never
    touched, so a rescan flips nothing and a rejection sticks."""
    if not decided:
        return 0
    with conn.cursor() as cur:
        cur.executemany(AUTO_SQL, [{
            "video_id": p.video_id, "gsis_id": p.gsis_id, "class_year": p.class_year, "athlete_id": p.athlete_id,
            "season": d.season, "scope": d.scope, "coverage": d.coverage, "game_id": d.game_id, "week": d.week,
            "team": d.team, "opponent": d.opponent, "phase": d.phase, "game_date": d.game_date,
            "reason": d.reason} for p, d in decided])
        return cur.rowcount


def config_sources(path: Path | None = SOURCES_FILE) -> list[dict]:
    """The channels the repository names (config/film/sources.json); [] without the file."""
    if path is None or not Path(path).exists():
        return []
    out = []
    for s in json.loads(Path(path).read_text()).get("sources") or []:
        F.source_kind(s["ref"])                     # a bad ref fails loudly, before anything is written
        if s.get("level", "both") not in ("college", "nfl", "both"):
            raise ValueError(f"{path}: the level of {s['ref']} is {s.get('level')!r}")
        out.append(s)
    return out


def upsert_sources(conn, sources: list[dict]) -> int:
    """Insert each repository source film.source does not have yet (by ref, or by the channel a row resolved to),
    enabled. An existing row is never changed: a source the owner disabled stays disabled; its label and level stay."""
    n = 0
    with conn.cursor() as cur:
        for s in sources:
            ch = s["ref"] if F.source_kind(s["ref"]) == "channel" else None
            cur.execute(
                "insert into film.source (ref, label, level, verified_video, channel_id, priority) "
                "select %(ref)s, %(label)s, %(level)s, %(video)s, %(ch)s::text, %(prio)s "
                " where not exists (select 1 from film.source x where x.ref = %(ref)s "
                "                      or (%(ch)s::text is not null and x.channel_id = %(ch)s::text)) "
                "on conflict (ref) do nothing",
                {"ref": s["ref"], "label": s.get("label"), "level": s.get("level", "both"),
                 "video": s.get("verified_video"), "ch": ch, "prio": int(s.get("priority", 50))})
            n += cur.rowcount
    return n


@dataclass
class Seed:
    """A known-good upload from config/film/pilot_samples.json (never a negative control). With a key (class_year +
    athlete_id, or gsis_id) the scan links it to that key directly once the key is verified in the database; without
    one it goes through the title match like any upload."""
    video_id: str
    level: str
    player: str | None = None
    season: int | None = None
    class_year: int | None = None
    athlete_id: str | None = None
    gsis_id: str | None = None


def seed_videos(path: Path | None = SEEDS_FILE) -> list[Seed]:
    if path is None or not Path(path).exists():
        return []
    out: list[Seed] = []
    for s in json.loads(Path(path).read_text()).get("samples") or []:
        vid = F.youtube_id(s.get("video_id"))
        if not vid or s.get("negative") or vid in [x.video_id for x in out]:
            continue
        level = s.get("level") if s.get("level") in ("college", "nfl") else "both"
        out.append(Seed(vid, level, s.get("player"), s.get("season"), s.get("class_year"),
                        str(s["athlete_id"]) if s.get("athlete_id") else None, s.get("gsis_id")))
    return out


def verify_seeds(conn, seeds: list[Seed], log) -> list[Seed]:
    """Check every manifest key against the database (the board row / the NFL identity carries the manifest's name).
    A key that does not check out is dropped (the seed then goes through the title match); each key is logged once."""
    said: dict[tuple, bool] = {}
    out = []
    have_analytics = _have(conn, "analytics.dim_player")
    for s in seeds:
        if s.athlete_id and s.class_year:
            key = ("college", s.class_year, s.athlete_id)
            if key not in said:
                row = conn.execute("select name, hidden from prospects.board where class_year = %s and athlete_id = %s",
                                   (s.class_year, s.athlete_id)).fetchone() if _have(conn, "prospects.board") else None
                ok = bool(row) and F.norm(row[0]) == F.norm(s.player)
                said[key] = ok
                log(f"film: {'verified' if ok else 'MISMATCH'} {s.player} {s.class_year}/{s.athlete_id}"
                    + ("" if ok else f" (the board has {row[0]!r})" if row else " (not on the board)"))
            if not said[key]:
                s = replace(s, class_year=None, athlete_id=None)
        elif s.gsis_id:
            key = ("nfl", s.gsis_id)
            if key not in said:
                row = conn.execute("select name from film.nfl_player where gsis_id = %s", (s.gsis_id,)).fetchone()
                if row is None and have_analytics:
                    conn.execute("insert into film.nfl_player (gsis_id, name, position, team, updated_at) "
                                 "select gsis_id, player_name, position, latest_team, now() from analytics.dim_player "
                                 "where gsis_id = %s and player_name is not null on conflict do nothing", (s.gsis_id,))
                    row = conn.execute("select name from film.nfl_player where gsis_id = %s", (s.gsis_id,)).fetchone()
                ok = bool(row) and F.norm(row[0]) == F.norm(s.player)
                said[key] = ok
                log(f"film: {'verified' if ok else 'MISMATCH'} {s.player} {s.gsis_id}"
                    + ("" if ok else f" (the database has {row[0]!r})" if row else " (no such player)"))
            if not said[key]:
                s = replace(s, gsis_id=None)
        out.append(s)
    return out


def seed_proposal(s: Seed, v: F.Video, games: list[F.GameRow], college_games: dict | None = None) -> F.Proposal | None:
    """The direct link of a keyed seed: the manifest's key, the title's hints (the manifest's season when the title
    has no year), the game a weekly NFL title resolves to; a college seed classified and resolved like any college
    upload (``college_proposal``)."""
    if not v.available or not (s.athlete_id or s.gsis_id):
        return None
    season, scope, coverage = F.hints(v.title, v.description)
    week, rnd = F.week_hint(v.title)
    angle, tags = F.labels(v.title, v.description)
    p = F.Proposal(v.video_id, s.class_year if s.athlete_id else None, s.athlete_id, f"seed: {s.player}",
                   season or s.season, scope, coverage, gsis_id=s.gsis_id, hint_week=week, hint_round=rnd,
                   hint_angle=angle, hint_tags=tags, hint_phase="pre" if s.gsis_id and F.preseason(v.title) else None)
    if p.athlete_id is not None:
        q = college_proposal(p, v.title, v.description, v.published_at, F.name_forms(s.player), college_games)
        if q.season_from != "title" and q.hint_game_id is None and s.season is not None:
            q = replace(q, hint_season=s.season, season_from="title", draft_only=False)   # the manifest's: the owner's word
        return q
    if p.gsis_id:
        p = F.nfl_season(p, v.published_at, max((g.season for g in games), default=None))
        g = F.resolve_game(games, p.gsis_id, p.hint_season, p.hint_week, p.hint_round, p.hint_phase) \
            or F.resolve_by_opponent(games, p, v.title, v.published_at)
        p = with_conflict(F.with_game(p, g), v.title)
    return p


def seed_decision(p: F.Proposal, title: str | None) -> F.AutoDecision | None:
    """A keyed seed is the owner's own pick: an NFL game title whose game is not in the schedule is still published,
    as several games (the hint words stay in the inbox)."""
    d = F.auto_decision(p, title)
    if d is None and p.gsis_id and p.hint_scope == "game" and p.hint_game_id is None and p.hint_phase != "pre":
        d = F.auto_decision(replace(p, hint_scope="multi_game"), title)
    return d


REPAIR_SQL = """
update film.review r
   set decision = 'pending', reviewer = null,
       reason = left('auto approval withdrawn: season ' || coalesce(r.season::text, '?') || ' is not on the NFL calendar'
                     || coalesce(' (game ' || r.game_id || ')', ''), 500)
 where r.reviewer = 'auto' and r.decision = 'approved' and r.gsis_id is not null
   and (r.season > %(latest)s
        or (r.game_id ~ '^[0-9]{4}_' and left(r.game_id, 4)::int is distinct from r.season))
"""


def latest_season(conn) -> int:
    """The newest NFL season with games (analytics), else the current football season by the date."""
    if conn is not None and _have(conn, "analytics.fct_player_game"):
        row = conn.execute("select max(season) from analytics.fct_player_game").fetchone()
        if row and row[0] is not None:
            return int(row[0])
    return F.season_start(F.now().date()).year


COLLEGE_REPAIR_SQL = """
update film.review r
   set decision = 'pending', reviewer = null,
       reason = left('auto approval withdrawn: season ' || coalesce(r.season::text, '?') || ' has not been played', 500)
 where r.reviewer = 'auto' and r.decision = 'approved' and r.athlete_id is not null and r.season > %(current)s
"""


def repair_seasons(conn) -> int:
    """Sets back to pending (scan-owned again: reviewer null) every automatic NFL approval whose season is newer than
    the newest NFL season, or whose game id's season is not its season — the "2027 in the NFL season list" rows the
    title-year rule made. A person's decision is never touched; the next match re-approves under the fixed rules."""
    n = conn.execute(REPAIR_SQL, {"latest": latest_season(conn)}).rowcount
    # college: a reel's season is the season played, never the draft class's year
    return n + conn.execute(COLLEGE_REPAIR_SQL, {"current": F.season_start(F.now().date()).year}).rowcount


def withdraw_not_film(conn) -> int:
    """Sets back to pending (scan-owned: not published, nothing to decide) every automatic approval whose title the
    classifier no longer takes for film (``league_lab.film.skip_reason``: press conferences, recaps, statistics lists).
    A person's decision and a keyed seed are never touched."""
    rows = conn.execute("select r.review_id, v.title from film.review r join film.video_cache v using (video_id) "
                        "where r.reviewer = 'auto' and r.decision = 'approved' "
                        "and coalesce(r.matched_on, '') not like 'seed:%'").fetchall()
    out = [(f"auto approval withdrawn: not film of a player ({why})"[:500], rid)
           for rid, title in rows if (why := F.skip_reason(title))]
    with conn.cursor() as cur:
        for why, rid in out:
            cur.execute("update film.review set decision = 'pending', reviewer = null, reason = %s "
                        "where review_id = %s and reviewer = 'auto' and decision = 'approved'", (why, rid))
    return len(out)


def pending_count(conn) -> int:
    return conn.execute("select count(*) from film.review where decision = 'pending'").fetchone()[0]


def auto_from_env() -> bool:
    return os.environ.get(AUTO_ENV, "1").strip().lower() not in ("0", "false", "no", "off")


def backfill_start(level: str, today: date) -> datetime:
    """How far back a new source reads: NFL, the current season's 1 August; college (and both), the season before
    too (the draft class's reels from both its seasons)."""
    d = F.season_start(today)
    if level in ("college", "both"):
        d = date(d.year - 1, 8, 1)
    return datetime(d.year, d.month, d.day, tzinfo=UTC)


# ---- round 3: candidate channels known only by their sample uploads (config/film/candidate_channels.json)

@dataclass
class Candidate:
    label: str
    tier: str
    samples: list[dict]
    handle: str | None = None
    notes: str | None = None

    @property
    def video_ids(self) -> list[str]:
        return [x["video_id"] for x in self.samples]


def candidate_channels(path: Path | None = CANDIDATES_FILE) -> list[Candidate]:
    """The manifest's candidates, highest tier first (the order they are registered and backfilled in)."""
    if path is None or not Path(path).exists():
        return []
    out = []
    for c in json.loads(Path(path).read_text()).get("candidates") or []:
        if c.get("tier") not in TIERS:
            raise ValueError(f"{path}: the tier of {c.get('label')!r} is {c.get('tier')!r}")
        samples = [x for x in c.get("samples") or [] if F.youtube_id(x.get("video_id")) == x.get("video_id")]
        if len(samples) != len(c.get("samples") or []) or not samples:
            raise ValueError(f"{path}: {c.get('label')!r} needs 11-character sample video ids")
        if c.get("handle") is not None:
            F.source_kind(c["handle"])
        out.append(Candidate(str(c["label"]), c["tier"], samples, c.get("handle"), c.get("notes")))
    return sorted(out, key=lambda c: TIERS.index(c.tier))


def candidate_seeds(cands: list[Candidate]) -> list[Seed]:
    """The candidates' samples as NFL seeds: hydrated every run and matched by title (no key is guessed)."""
    return [Seed(x["video_id"], "nfl", x.get("player")) for c in cands for x in c.samples]


def promotion_rule(path: Path | None = CANDIDATES_FILE, env: dict | None = None) -> dict:
    """The rule that makes a search-found uploader a recurring NFL source (config, then environment overrides)."""
    env = os.environ if env is None else env
    rule = {"enabled": True, "min_uploads": 5, "min_teams": 2, "days": 30, "priority": 60}
    if path is not None and Path(path).exists():
        rule.update({k: v for k, v in (json.loads(Path(path).read_text()).get("promotion") or {}).items()
                     if k in rule})
    if env.get(PROMOTE_ENV, "").strip().lower() in ("0", "false", "no", "off"):
        rule["enabled"] = False
    for k in ("min_uploads", "min_teams", "days"):
        v = env.get(f"{PROMOTE_ENV}_{k.upper()}", "").strip()
        if v.isdigit() and int(v) > 0:
            rule[k] = int(v)
    return rule


@dataclass
class Resolved:
    """One candidate after the check: resolved to a channel id, or skipped with the reason."""
    label: str
    tier: str
    status: str                       # resolved | skipped
    channel_id: str | None = None
    uploads: str | None = None
    verified_video: str | None = None
    reason: str | None = None
    notes: list[str] | None = None
    source: str | None = None         # after registration: added | enabled | disabled

    def row(self) -> dict:
        return {k: v for k, v in self.__dict__.items()}


_UC = re.compile(r"^UC[A-Za-z0-9_-]{22}$")


def resolve_candidates(yt: YouTube, cands: list[Candidate]) -> list[Resolved]:
    """One videos.list for every sample and one channels.list for the uploaders (2 units). A candidate is resolved
    only by the uploader's channel id that videos.list reports for its samples, confirmed by channels.list with the
    uploads playlist UU+id. Skipped, with the reason: no sample returned; samples from different uploaders; no channel
    or no matching uploads playlist; a handle in the manifest that is not the channel's own; a channel another
    candidate already resolved to. A missing sample beside a found one is noted, not fatal."""
    if not cands:
        return []
    ids = list(dict.fromkeys(v for c in cands for v in c.video_ids))
    items: dict[str, dict] = {}
    for i in range(0, len(ids), 50):
        resp = yt.get("videos", {"part": "snippet", "id": ",".join(ids[i:i + 50]), "maxResults": 50})
        items.update({it.get("id"): it for it in resp.get("items") or [] if isinstance(it, dict)})
    out: list[Resolved] = []
    for c in cands:
        found = [v for v in c.video_ids if v in items]
        missing = [v for v in c.video_ids if v not in items]
        r = Resolved(c.label, c.tier, "skipped", notes=[])
        if missing and found:
            r.notes.append(f"sample(s) not returned: {', '.join(missing)}")
        if not found:
            r.reason = f"sample not returned by videos.list (deleted, private or a wrong id): {', '.join(missing)}"
        else:
            chans = {((items[v].get("snippet") or {}).get("channelId")) for v in found}
            if len(chans) != 1:
                r.reason = f"the samples have different uploaders ({', '.join(sorted(str(x) for x in chans))})"
            elif not _UC.match(str(next(iter(chans)))):
                r.reason = "no valid uploader channel id in the answer"
            else:
                r.channel_id = next(iter(chans))
                r.verified_video = found[0]
        out.append(r)
    cids = sorted({r.channel_id for r in out if r.channel_id})
    got: dict[str, dict] = {}
    if cids:
        resp = yt.get("channels", {"part": "snippet,contentDetails", "id": ",".join(cids), "maxResults": 50})
        got = {it.get("id"): it for it in resp.get("items") or [] if isinstance(it, dict)}
    seen: dict[str, str] = {}
    by_label = {c.label: c for c in cands}
    for r in out:
        if r.channel_id is None:
            continue
        it = got.get(r.channel_id)
        up = (((it or {}).get("contentDetails") or {}).get("relatedPlaylists") or {}).get("uploads")
        own = ((it or {}).get("snippet") or {}).get("customUrl")
        want = by_label[r.label].handle
        if it is None:
            r.reason = f"channels.list did not return {r.channel_id}"
        elif up != "UU" + r.channel_id[2:]:
            r.reason = f"the uploads playlist of {r.channel_id} is not verified"
        elif want and own and own.lstrip("@").lower() != want.lstrip("@").lower():
            r.reason = f"the manifest's handle {want} is not the uploader's own ({own}): identities conflict"
        elif r.channel_id in seen:
            r.reason = f"the same channel as {seen[r.channel_id]}"
        else:
            r.status, r.uploads = "resolved", up
            seen[r.channel_id] = r.label
            if want and not own:
                r.notes.append("the channel reports no handle to compare")
    return out


def register_candidates(conn, resolved: list[Resolved]) -> int:
    """Each resolved channel becomes an enabled NFL source (priority 50, its uploads playlist known, so its 2026
    backfill starts on this run) unless film.source has it already by ref or channel id — then nothing changes: a
    source the owner disabled stays disabled, a changed priority stays. Returns the rows added."""
    n = 0
    with conn.cursor() as cur:
        for r in resolved:
            if r.status != "resolved":
                continue
            cur.execute(
                "insert into film.source (ref, label, level, verified_video, channel_id, playlist_id, priority) "
                "select %(ch)s, %(label)s, 'nfl', %(video)s, %(ch)s, %(up)s, %(prio)s "
                " where not exists (select 1 from film.source x where x.ref = %(ch)s or x.channel_id = %(ch)s) "
                "on conflict (ref) do nothing",
                {"ch": r.channel_id, "label": r.label, "video": r.verified_video, "up": r.uploads,
                 "prio": CANDIDATE_PRIORITY})
            if cur.rowcount:
                n += 1
                r.source = "added"
            else:
                row = cur.execute("select enabled from film.source where ref = %s or channel_id = %s "
                                  "order by source_id limit 1", (r.channel_id, r.channel_id)).fetchone()
                r.source = "enabled" if row and row[0] else "disabled"
    return n


# ---- search (search.list: 100 units a call) for the film that is still missing

@dataclass
class SearchTask:
    kind: str                     # prospect | nfl_game
    query: str
    level: str
    published_after: datetime | None
    repeat_days: int
    class_year: int | None = None
    athlete_id: str | None = None
    gsis_id: str | None = None
    game_id: str | None = None
    team: str | None = None
    age: int = 1                  # an NFL game's week: 1 the latest, 2.. the retry window
    film: int = 0                 # 0 no eligible film, 1 only restricted (link-only) film


# round 3: the NFL games still worth a search, from the latest completed week and the RETRY_WEEKS before it (the
# retry queue once the week advances), judged by the film that plays: a game with published film whose playback is
# confirmed or untested is done; one whose only film is restricted (link only) still gets a bounded search for a
# playable alternative. Order: the latest week with no film, the latest week with restricted film only, then the
# older weeks the same way; within, the most fantasy points / snaps first.
NFL_MISSING_SQL = """
with cur as (select max(season) as s from analytics.fct_player_game),
wk as (
  select g.season_type, g.week, max(g.game_date) as d
    from analytics.fct_player_game g join cur on g.season = cur.s
   where g.season_type in ('REG', 'POST') and g.game_date <= current_date
   group by 1, 2),
ranked as (select season_type, week, row_number() over (order by d desc, week desc) as age from wk),
games as (
  select g.gsis_id, p.player_name, g.season, g.week, g.season_type, d.game_type, g.game_id, g.game_date, g.team,
         r.age, {rank} as score,
         case when exists (select 1 from film.published_nfl f where f.gsis_id = g.gsis_id and f.game_id = g.game_id
                             and f.playback in ('confirmed', 'untested')) then 2
              when exists (select 1 from film.published_nfl f where f.gsis_id = g.gsis_id and f.game_id = g.game_id)
              then 1 else 0 end as film
    from analytics.fct_player_game g
    join cur on g.season = cur.s
    join ranked r on r.season_type = g.season_type and r.week = g.week and r.age <= %(weeks)s
    join analytics.dim_player p on p.gsis_id = g.gsis_id
    left join analytics.dim_game d on d.game_id = g.game_id
   where g.position = any(%(pos)s) and p.player_name is not null and g.gsis_id ~ '^00-[0-9]{{7}}$')
select gsis_id, player_name, season, week, season_type, game_type, game_id, game_date, team, age, film
  from games
 where film < 2
 order by case when age = 1 then film else 2 + film end, age, score desc, gsis_id
 limit %(limit)s
"""
# round 3: per team this season, its QB/RB/WR/TE games and how many have playable film; and the player of the latest
# week a creator search names (the one with the most points and no playable film of that game, else the most points)
TEAM_COVERAGE_SQL = """
with cur as (select max(season) as s from analytics.fct_player_game),
latest as (
  select g.season_type, g.week, max(g.game_date) as d
    from analytics.fct_player_game g join cur on g.season = cur.s
   where g.season_type in ('REG', 'POST') and g.game_date <= current_date
   group by 1, 2 order by max(g.game_date) desc, g.week desc limit 1),
pg as (
  select g.gsis_id, g.team, g.game_id, g.week, g.season, g.season_type, g.game_date, g.position, {rank} as score,
         exists (select 1 from film.published_nfl f where f.gsis_id = g.gsis_id and f.game_id = g.game_id
                   and f.playback in ('confirmed', 'untested')) as good
    from analytics.fct_player_game g join cur on g.season = cur.s
   where g.season_type in ('REG', 'POST') and g.game_date <= current_date and g.position = any(%(pos)s)
     and g.team is not null),
pick as (
  select distinct on (pg.team) pg.team, p.player_name, pg.position, pg.week, pg.season, pg.game_date
    from pg join latest l on l.season_type = pg.season_type and l.week = pg.week
    join analytics.dim_player p on p.gsis_id = pg.gsis_id
   where p.player_name is not null
   order by pg.team, pg.good, pg.score desc, pg.gsis_id)
select t.team, t.games, t.with_film, pick.player_name, pick.position, pick.week, pick.season, pick.game_date
  from (select team, count(*) as games, count(*) filter (where good) as with_film from pg group by team) t
  left join pick using (team)
 order by t.with_film::float / greatest(t.games, 1), t.games desc, t.team
"""
_ROUND_WORDS = {"WC": "wild card", "DIV": "divisional round", "CON": "conference championship", "SB": "super bowl"}


def _columns(conn, schema: str, table: str) -> set[str]:
    return {r[0] for r in conn.execute("select column_name from information_schema.columns "
                                       "where table_schema = %s and table_name = %s", (schema, table)).fetchall()}


def search_tasks(conn, n: int) -> list[SearchTask]:
    """At most ``n`` searches, in priority order: the college searches (``college_tasks``: the consensus top 50's
    missing season reels, one a prospect a run, then their targets' games of the last 8 days without film), then the
    most recent week's NFL players with no film of that game ("<name>
    week N <season>", the most fantasy points / snaps first). Half of the searches go to each list when both have
    work; a query run recently (7 days a prospect, 2 days a game) is not repeated."""
    if n <= 0 or conn is None:
        return []
    today = F.now().date()
    college = college_tasks(conn, today)
    nfl: list[SearchTask] = []
    disc: list[SearchTask] = []
    if _have(conn, *ANALYTICS):
        nfl = nfl_game_tasks(conn)
        disc = discovery_tasks(conn)
    recent = {r[0]: r[1] for r in conn.execute(
        "select query, max(ran_at) from film.search_log where ran_at > now() - interval '7 days' group by 1").fetchall()}
    cutoff = F.now()

    def due(t: SearchTask) -> bool:
        last = recent.get(t.query)
        return last is None or last < cutoff - timedelta(days=t.repeat_days)

    college = [t for t in college if due(t)]
    seen: set = set()                     # one reel search per prospect a run (his newest season still missing first)
    college = [t for t in college if t.kind != "prospect_reel" or not ((t.class_year, t.athlete_id) in seen
                                                                       or seen.add((t.class_year, t.athlete_id)))]
    nfl = [t for t in nfl if due(t)]
    disc = [t for t in disc if due(t)]
    first = college[: (n + 1) // 2] if (nfl or disc) else college[:n]
    nfl_n = n - len(first)
    gap = nfl[: nfl_n - int(nfl_n * DISCOVERY_SHARE)] if disc else nfl[:nfl_n]   # a bounded share for new creators
    found = disc[: nfl_n - len(gap)]
    more = college[len(first): len(first) + n - len(first) - len(gap) - len(found)]
    return first + gap + found + more


# DY-11: the top 50 of the consensus board (unique auto / confirmed links to visible rows of the newest class), in
# consensus order; without the rankings tables, the first 50 of our_rank
TOP_PROSPECTS_SQL = """
with cls as (select max(class_year) as y from prospects.board),
snap as (
  select max(c.snapshot_date) as d from prospects.consensus_rankings c, cls
   where c.draft_year = cls.y and c.methodology_version = %(method)s),
top as (
  select c.player_key, min(c.consensus_rank) as r from prospects.consensus_rankings c, cls, snap
   where c.draft_year = cls.y and c.methodology_version = %(method)s and c.snapshot_date = snap.d
     and c.ranking_format in ('1qb', 'superflex') and c.consensus_rank <= %(top)s
   group by c.player_key),
linked as (
  select i.athlete_id, min(top.r) as r from prospects.ranking_identity i join top using (player_key), cls
   where i.draft_year = cls.y and i.status in ('auto', 'confirmed') and i.athlete_id is not null
     and i.athlete_id !~ '^rk:'
   group by i.athlete_id)
select b.class_year, b.athlete_id, b.name, b.school, b.season
  from prospects.board b join linked l on l.athlete_id = b.athlete_id, cls
 where b.class_year = cls.y and not b.hidden
 order by l.r, b.athlete_id
"""
TOP_PROSPECTS_FALLBACK = """
select b.class_year, b.athlete_id, b.name, b.school, b.season
  from prospects.board b
 where b.class_year = (select max(class_year) from prospects.board) and not b.hidden and b.our_rank is not null
 order by b.our_rank, b.athlete_id limit %(top)s
"""
RECENT_GAMES_SQL = """
select g.class_year, g.athlete_id, g.season, g.game_id, g.game_date, g.opponent
  from prospects.game_log g
  join prospects.board b on b.class_year = g.class_year and b.athlete_id = g.athlete_id and not b.hidden
 where g.completed and g.status = 'played' and g.opponent is not null
   and g.game_date between current_date - %(days)s and current_date
   and not exists (select 1 from film.published_prospect p
                    where p.class_year = g.class_year and p.athlete_id = g.athlete_id and p.game_id = g.game_id
                      and p.clip_kind = 'player_game')
 order by g.game_date desc, g.game_id
"""
REEL_READY = (11, 15)     # a season's highlight reels are searched for from mid-November of that season
RECENT_GAME_DAYS = 8


def college_tasks(conn, today: date) -> list[SearchTask]:
    """DY-11: the college searches in priority order. First the top 50 of the consensus board without a published
    season reel of a season they played ("<name> <school> <season> season highlights", newest season first; a season
    is searched from mid-November on), then the games their targets played in the last 8 days with no published
    player film of that game ("<name> vs <opponent> <season>", the board's order, newest game first)."""
    if not _have(conn, "prospects.board"):
        return []
    if _have(conn, "prospects.consensus_rankings", "prospects.ranking_identity"):
        top = conn.execute(TOP_PROSPECTS_SQL, {"method": METHODOLOGY, "top": TOP_CONSENSUS}).fetchall()
    else:
        top = conn.execute(TOP_PROSPECTS_FALLBACK, {"top": TOP_RANKED}).fetchall()
    cols = _columns(conn, "film", "published_prospect")
    reels = set()
    if "clip_kind" in cols:
        reels = {(cy, aid, s) for cy, aid, s in conn.execute(
            "select class_year, athlete_id, season from film.published_prospect where clip_kind = 'season_reel'")}
    log = load_college_games(conn)
    cur = F.season_start(today).year
    ready = [s for s in (cur, cur - 1) if today >= date(s, *REEL_READY)]
    out: list[SearchTask] = []
    for cy, aid, name, school, board_season in top:
        mine = (log or {}).get((cy, str(aid)), [])
        played = {g.season for g in mine} or {board_season, board_season - 1}
        for s in ready:
            if s not in played or (cy, aid, s) in reels:
                continue
            sch = next((g.school for g in mine if g.season == s and g.school), school)
            q = " ".join(str(x) for x in (name, sch, s, "season highlights") if x)
            out.append(SearchTask("prospect_reel", q, "college", datetime(s, 8, 1, tzinfo=UTC), 7, class_year=cy,
                                  athlete_id=aid))
    if log is not None and "clip_kind" in cols:
        rank = {(cy, str(aid)): i for i, (cy, aid, *_rest) in enumerate(top)}
        names = {(t.class_year, t.athlete_id): t.name for t in load_targets(conn)}
        games = []
        for cy, aid, season, gid, gdate, opp in conn.execute(RECENT_GAMES_SQL, {"days": RECENT_GAME_DAYS}).fetchall():
            name = names.get((cy, str(aid)))
            if name:
                games.append((rank.get((cy, str(aid)), len(rank)), -gdate.toordinal(), SearchTask(
                    "prospect_game", f"{name} vs {opp} {season}", "college",
                    datetime(gdate.year, gdate.month, gdate.day, tzinfo=UTC), 2, class_year=cy, athlete_id=str(aid),
                    game_id=str(gid))))
        out += [t for *_k, t in sorted(games, key=lambda x: (x[0], x[1], x[2].query))]
    return out


def _rank_expr(conn) -> str:
    cols = _columns(conn, "analytics", "fct_player_game")
    parts = [f"coalesce(g.{c}, 0)" for c in ("nflverse_fantasy_points_ppr", "offense_snaps") if c in cols]
    return "(" + " * 1000 + ".join(parts) + ")" if parts else "0"


def nfl_game_tasks(conn) -> list[SearchTask]:
    """The NFL games to search for (NFL_MISSING_SQL's order), each at most GAME_MAX_SEARCHES times in 30 days and not
    within its cooldown (the latest week GAME_COOLDOWN_DAYS, an older one RETRY_COOLDOWN_DAYS)."""
    if not _have(conn, "film.playback"):
        return []
    rows = conn.execute(NFL_MISSING_SQL.format(rank=_rank_expr(conn)),
                        {"pos": list(NFL_POSITIONS), "limit": 400, "weeks": RETRY_WEEKS + 1}).fetchall()
    past = {(g, gm): (n, last) for g, gm, n, last in conn.execute(
        "select gsis_id, game_id, count(*), max(ran_at) from film.search_log "
        "where kind = 'nfl_game' and game_id is not null and ran_at > now() - interval '30 days' group by 1, 2").fetchall()}
    now = F.now()
    out = []
    for gsis, name, season, week, stype, gtype, game_id, gdate, team, age, film in rows:
        cool = GAME_COOLDOWN_DAYS if age == 1 else RETRY_COOLDOWN_DAYS
        n, last = past.get((gsis, game_id), (0, None))
        if n >= GAME_MAX_SEARCHES or (last is not None and last > now - timedelta(days=cool)):
            continue
        when = _ROUND_WORDS.get(gtype or "") if stype == "POST" else None
        q = f"{name} {when or f'week {week}'} {season}"
        after = datetime(gdate.year, gdate.month, gdate.day, tzinfo=UTC) if gdate else None
        out.append(SearchTask("nfl_game", q, "nfl", after, cool, gsis_id=gsis, game_id=game_id, team=team, age=age,
                              film=film))
    return out


_DISCOVERY_FORMS = {
    "QB": ("{p} every throw week {w} {s}", "{t} all targets week {w} {s}", "{p} every dropback week {w} {s}"),
    "RB": ("{p} every touch week {w} {s}", "{t} all targets week {w} {s}", "{p} every carry week {w} {s}"),
    "WR": ("{p} every route week {w} {s}", "{t} all targets week {w} {s}", "{p} all targets week {w} {s}"),
    "TE": ("{p} every route week {w} {s}", "{t} all targets week {w} {s}", "{p} all targets week {w} {s}"),
}


def discovery_tasks(conn) -> list[SearchTask]:
    """Creator discovery across the 32 teams: the teams with the thinnest playable coverage first, each at most once in
    TEAM_COOLDOWN_DAYS, with a query that rotates per team ("<player> every route week N <season>", "<Team> all
    targets week N <season>", ...). Only public names, weeks and seasons are sent: never a roster or a watch list."""
    if not _have(conn, "film.playback"):
        return []
    rows = conn.execute(TEAM_COVERAGE_SQL.format(rank=_rank_expr(conn)), {"pos": list(NFL_POSITIONS)}).fetchall()
    past = {t: (n, last) for t, n, last in conn.execute(
        "select team, count(*), max(ran_at) from film.search_log where kind = 'nfl_discovery' and team is not null "
        "group by 1").fetchall()}
    now = F.now()
    out = []
    for team, _games, _with, name, pos, week, season, gdate in rows:
        n, last = past.get(team, (0, None))
        if name is None or (last is not None and last > now - timedelta(days=TEAM_COOLDOWN_DAYS)):
            continue
        nick = (F.NFL_TEAMS.get(F.team_code(team) or "") or (team,))[0].title()
        form = _DISCOVERY_FORMS.get((pos or "").upper(), _DISCOVERY_FORMS["WR"])
        q = form[n % len(form)].format(p=name, t=nick, w=week, s=season)
        after = datetime(gdate.year, gdate.month, gdate.day, tzinfo=UTC) if gdate else None
        out.append(SearchTask("nfl_discovery", q, "nfl", after, TEAM_COOLDOWN_DAYS, team=team))
    return out


def note_candidates(conn, t: SearchTask, vids: list[F.Video], props: list[F.Proposal]) -> int:
    """The uploaders an NFL search found with an individual upload (exactly one NFL player named, film words): one
    film.candidate_channel row per channel id, its covered teams, up to 10 sample uploads, the evidence in our words
    and its hits. Channels that are already a source (enabled or disabled) or hidden are not candidates."""
    if not _have(conn, "film.candidate_channel"):
        return 0
    known = {r[0] for r in conn.execute("select channel_id from film.source where channel_id is not null "
                                        "union select ref from film.suppress where kind = 'channel'").fetchall()}
    by_vid = {v.video_id: v for v in vids}
    n = 0
    for p in props:
        v = by_vid.get(p.video_id)
        if p.gsis_id is None or p.hits != 1 or v is None or not v.channel_id or v.channel_id in known:
            continue
        team = p.hint_team or t.team
        evidence = (f"{t.kind} search: {p.gsis_id}" + (f" {p.hint_game_id}" if p.hint_game_id else "")
                    + f" in {p.video_id}")[:300]
        n += conn.execute(
            """
            insert into film.candidate_channel (channel_id, title, covered_teams, sample_videos, evidence, hits)
            values (%(ch)s, %(title)s, %(teams)s, array[%(vid)s], %(ev)s, 1)
            on conflict (channel_id) do update set
              title = excluded.title, last_checked = now(), evidence = excluded.evidence,
              covered_teams = (select array(select distinct x from unnest(film.candidate_channel.covered_teams
                                                                         || excluded.covered_teams) x order by 1)),
              hits = film.candidate_channel.hits
                     + case when %(vid)s = any(film.candidate_channel.sample_videos) then 0 else 1 end,
              sample_videos = case when %(vid)s = any(film.candidate_channel.sample_videos)
                                     or cardinality(film.candidate_channel.sample_videos) >= 10
                                   then film.candidate_channel.sample_videos
                                   else film.candidate_channel.sample_videos || %(vid)s end
            """,
            {"ch": v.channel_id, "title": (v.channel_title or "")[:200] or None,
             "teams": [team] if team else [], "vid": v.video_id, "ev": evidence}).rowcount
    return n


PROMOTE_SQL = """
select c.channel_id, c.sample_videos[1], count(distinct r.video_id), count(distinct coalesce(r.team, np.team))
  from film.candidate_channel c
  join film.video_cache v on v.channel_id = c.channel_id
  join film.review r on r.video_id = v.video_id
  left join film.nfl_player np on np.gsis_id = r.gsis_id
 where c.promoted_at is null
   and r.decision = 'approved' and r.reviewer = 'auto' and r.gsis_id is not null
   and coalesce(r.reviewed_at, r.proposed_at) > now() - make_interval(days => %(days)s)
   -- an individual upload: no other approved link on the same video
   and not exists (select 1 from film.review o where o.video_id = r.video_id and o.review_id <> r.review_id
                     and o.decision = 'approved')
   and not exists (select 1 from film.suppress s where s.kind = 'channel' and s.ref = c.channel_id)
 group by c.channel_id, c.sample_videos[1]
having count(distinct r.video_id) >= %(n)s and count(distinct coalesce(r.team, np.team)) >= %(teams)s
 order by 3 desc, 1
"""


def promote_candidates(conn, rule: dict, log=print) -> list[str]:
    """The promotion rule (``promotion_rule``): a candidate with enough auto-approved individual uploads over enough
    teams in the window becomes an enabled NFL source at the rule's priority, once (promoted_at). A channel that is a
    source already — the owner may have disabled it — is left as it is."""
    if not rule.get("enabled") or not _have(conn, "film.candidate_channel"):
        return []
    out = []
    for ch, sample, uploads, teams in conn.execute(PROMOTE_SQL, {"days": rule["days"], "n": rule["min_uploads"],
                                                                 "teams": rule["min_teams"]}).fetchall():
        added = conn.execute(
            "insert into film.source (ref, label, level, verified_video, channel_id, priority) "
            "select %(ch)s, %(label)s, 'nfl', %(video)s, %(ch)s, %(prio)s "
            " where not exists (select 1 from film.source x where x.ref = %(ch)s or x.channel_id = %(ch)s) "
            "on conflict (ref) do nothing",
            {"ch": ch, "label": f"Promoted from search ({ch})", "video": sample, "prio": int(rule["priority"])}).rowcount
        conn.execute("update film.candidate_channel set promoted_at = now() where channel_id = %s", (ch,))
        log(f"film: candidate {ch}: {uploads} auto-approved individual upload(s) over {teams} team(s): "
            + ("a recurring NFL source now" if added else "already a source: left as it is"))
        if added:
            out.append(ch)
    return out


def log_search(conn, t: SearchTask, results: int, proposed: int) -> None:
    conn.execute("insert into film.search_log (query, kind, class_year, athlete_id, gsis_id, game_id, results, proposed, "
                 "team) values (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
                 (t.query, t.kind, t.class_year, t.athlete_id, t.gsis_id, t.game_id, results, proposed, t.team))


def log_scan(conn, started: datetime, units: int, stats: dict) -> None:
    if _have(conn, "film.scan_log"):
        conn.execute("insert into film.scan_log (started_at, units, stats) values (%s, %s, %s::jsonb)",
                     (started, units, json.dumps(stats, default=str)))


# ------------------------------------------------------------------------------------------------- the run

def run(conn, yt: YouTube, *, pages: int, backfill_since: datetime | None, dry_run: bool,
        sources: list[Source] | None = None, targets: list[F.Target] | None = None,
        nfl_targets: list[F.NflTarget] | None = None, log=print, auto: bool = False,
        repo_sources: list[dict] | None = None, seeds: list[Seed] | None = None, search_units: int = 0,
        candidates: list[Candidate] | None = None, confirmed: list[str] | None = None,
        promotion: dict | None = None) -> dict:
    started = F.now()
    today = started.date()
    stats = {"sources_ok": 0, "sources_failed": 0, "uploads": 0, "proposed": 0, "refreshed": 0, "pins": 0,
             "expired": 0, "stale": 0, "failed": [], "stopped": None, "auto_approved": 0, "pending": None,
             "sources_added": 0, "seeds": 0, "searches": 0, "search_results": 0, "backfilling": 0, "units": 0,
             "candidates": [], "candidates_added": 0, "searches_by_kind": {}, "candidate_channels": 0,
             "promoted": [], "playback_confirmed": 0}
    if conn is not None and not dry_run and repo_sources:
        stats["sources_added"] = upsert_sources(conn, repo_sources)
        conn.commit()
        log(f"film: {stats['sources_added']} source(s) added from config/film/sources.json "
            f"({len(repo_sources)} listed; existing rows are left as they are)")
    if conn is not None and not dry_run and candidates:
        # round 3: the candidate channels, identified by their samples' uploader (2 units), registered when confirmed
        try:
            res = resolve_candidates(yt, candidates)
            stats["candidates_added"] = register_candidates(conn, res)
            conn.commit()
            stats["candidates"] = [r.row() for r in res]
            for r in res:
                log(f"film: candidate {r.label} ({r.tier}): "
                    + (f"{r.channel_id} — source {r.source}" if r.status == "resolved" else f"SKIPPED: {r.reason}")
                    + (f" [{'; '.join(r.notes)}]" if r.notes else ""))
        except ApiError as exc:
            conn.rollback()
            stats["candidates"] = [{"label": c.label, "tier": c.tier, "status": "not checked", "reason": str(exc)}
                                   for c in candidates]
            log(f"film: the candidate channels were not checked ({exc}); the next run tries again")
            if exc.stops and "budget" not in str(exc):
                stats["stopped"] = str(exc)
    if conn is not None and not dry_run:
        stats["repaired"] = repair_seasons(conn) + withdraw_not_film(conn)
        conn.commit()
        if stats["repaired"]:
            log(f"film: {stats['repaired']} automatic NFL approval(s) off the NFL calendar set back to pending")
    sources = load_sources(conn) if sources is None else sources
    targets = load_targets(conn) if targets is None else targets
    nfl = load_nfl_targets(conn, write=not dry_run) if nfl_targets is None else nfl_targets
    games = load_games(conn, [t.gsis_id for t in nfl])
    cgames = load_college_games(conn)          # DY-11: None until prospects.game_log exists (resolution waits)
    hidden_v, hidden_c = suppressed(conn)
    log(f"film: {len(sources)} source(s), {len(targets)} college and {len(nfl)} NFL target(s)"
        f"{' (dry run: nothing is written)' if dry_run else ''}{'' if auto or dry_run else ' (auto-approval off)'}")
    seeds = [] if dry_run or conn is None else (seeds or [])
    if seeds:
        seeds = verify_seeds(conn, seeds, log)
        conn.commit()
    refresh_ids: list[str] = []
    seed_units = -(-len(seeds) // 50)
    search_units = max(0, search_units) if conn is not None and not dry_run else 0
    if conn is not None and not dry_run:
        refresh_ids = list(dict.fromkeys(due_for_refresh(conn) + [p[2] for p in pins(conn) if p[2]]))
        yt.reserve = min(-(-len(refresh_ids) // 50) + seed_units + search_units, max(0, yt.max_units - 1))
    dry_props: list[F.Proposal] = []

    def settle(vids: list[F.Video], props: list[F.Proposal], decided=None) -> int:
        """Propose, then (auto on) approve the unambiguous ones; returns the new proposals."""
        n = propose(conn, props)
        if auto:
            stats["auto_approved"] += auto_approve(conn, decided if decided is not None else auto_decisions(vids, props))
        return n

    for s in sources:
        name = s.label or s.ref
        if stats["stopped"]:
            stats["sources_failed"] += 1
            stats["failed"].append(name)
            continue
        window_end = started
        since: datetime | None = None
        backfilling = (backfill_since is None and s.source_id is not None and s.last_success_at is None
                       and s.backfill_done_at is None)
        n_pages = max(pages, BACKFILL_PAGES) if backfilling else pages
        try:
            channel_id, playlist_id = (s.channel_id, s.playlist_id) if s.playlist_id else yt.resolve(s.ref)
            if backfill_since is not None:
                token = s.resume_token if (s.resume_before == backfill_since) else None
                rd = read_window(yt, playlist_id, backfill_since, pages, token)
            else:
                token = None
                if s.cursor_token and s.cursor_since is not None and s.cursor_started is not None:
                    since, token, window_end = s.cursor_since, s.cursor_token, s.cursor_started
                elif s.last_success_at:
                    since = s.last_success_at - F.WINDOW_OVERLAP
                elif backfilling:
                    since = backfill_start(s.level, today)
                try:
                    rd = read_window(yt, playlist_id, since, n_pages, token)
                except ApiError as exc:
                    if not (token and exc.bad_token and not exc.stops):
                        raise
                    log(f"film: {name}: the saved page is no longer valid: the window is read again from the newest upload")
                    rd = read_window(yt, playlist_id, since, n_pages, None)
            vids = yt.videos(rd.ids)
        except (ApiError, ValueError) as exc:
            stats["sources_failed"] += 1
            stats["failed"].append(name)
            log(f"film: {name}: {exc} (nothing from it is written; its window does not move)")
            if isinstance(exc, ApiError) and exc.stops:
                stats["stopped"] = str(exc)
                log("film: the quota is spent: no further YouTube call in this run")
            if not dry_run and s.source_id is not None:
                conn.execute("update film.source set last_error = %s, last_error_at = now() where source_id = %s",
                             (str(exc)[:300], s.source_id))
                conn.commit()
            continue
        props = proposals_for(vids, targets_for(s.level, targets, nfl), games, hidden_v, hidden_c, cgames)
        skipped = sum(1 for v in vids if F.skip_reason(v.title))
        stats["sources_ok"] += 1
        stats["uploads"] += len(vids)
        if backfilling and not rd.covered:
            stats["backfilling"] += 1
        log(f"film: {name}: {len(vids)} upload(s) read ({skipped} skipped as not film), {len(props)} match(es)"
            + (f"; backfilling to {since.date()}" if backfilling and since else "")
            + ("" if rd.covered else f"; the window is not covered after {n_pages} page(s): the next run carries on from here"))
        for p in props:
            v = next(x for x in vids if x.video_id == p.video_id)
            log(f"    {p.video_id} {v.title!r} → {_who(p)} [{p.matched_on}; hints: season {p.hint_season}, "
                f"{p.hint_scope}, {p.hint_coverage}, week {p.hint_week}, game {p.hint_game_id}]")
        if dry_run or s.source_id is None:
            dry_props += props
            continue
        # one transaction: the cache, the memberships, the proposals, the approvals and the checkpoint move together
        put_cache(conn, vids, s.source_id, F.now())
        put_memberships(conn, [v.video_id for v in vids], s.source_id)
        stats["proposed"] += settle(vids, props)
        if backfill_since is not None:
            conn.execute("update film.source set channel_id = %s, playlist_id = %s, resume_token = %s, resume_before = %s, "
                         "last_error = null where source_id = %s",
                         (channel_id, playlist_id, rd.next_token, backfill_since if rd.next_token else None, s.source_id))
        elif rd.covered:
            conn.execute("update film.source set channel_id = %s, playlist_id = %s, last_error = null, last_success_at = %s, "
                         "cursor_token = null, cursor_since = null, cursor_started = null, "
                         "backfill_done_at = coalesce(backfill_done_at, now()) where source_id = %s",
                         (channel_id, playlist_id, window_end, s.source_id))
        else:
            conn.execute("update film.source set channel_id = %s, playlist_id = %s, last_error = null, cursor_token = %s, "
                         "cursor_since = %s, cursor_started = %s where source_id = %s",
                         (channel_id, playlist_id, rd.next_token, since, window_end, s.source_id))
        conn.commit()
    if dry_run:
        stats["proposed"] = len(dry_props)
        stats["units"] = yt.units
        log(f"film: dry run: {stats['proposed']} proposal(s) would wait in film.inbox; {yt.units} API unit(s) used")
        return stats
    # a new target is matched against the uploads cached in the last 30 days too (under their sources' levels); a
    # pending proposal from before auto-approval was on is approved here once it qualifies
    cached = cached_videos(conn)
    rematch = [p for v, level in cached
               for p in proposals_for([v], targets_for(level, targets, nfl), games, hidden_v, hidden_c, cgames)]
    stats["proposed"] += settle([v for v, _ in cached], rematch)
    conn.commit()
    youtube_quota_spent = bool(stats["stopped"]) and "budget" not in stats["stopped"]
    # the seeds: the known-good uploads, hydrated every run (one videos.list per 50) and linked like any upload; a seed
    # whose manifest key checked out is linked to that key directly
    yt.reserve = -(-len(refresh_ids) // 50) + search_units
    if seeds and not youtube_quota_spent:
        try:
            vids = [v for v in yt.videos([s.video_id for s in seeds])
                    if v.video_id not in hidden_v and not (v.channel_id and v.channel_id in hidden_c)]
            put_cache(conn, vids, None, F.now())
            by_id = {v.video_id: v for v in vids}
            keyed, decided, matched = [], [], []
            for sd in seeds:
                v = by_id.get(sd.video_id)
                if v is None:
                    continue
                p = seed_proposal(sd, v, games, cgames)
                if p is not None:
                    keyed.append(p)
                    d = seed_decision(p, v.title)
                    if d is not None:
                        decided.append((p, d))
                else:
                    matched += proposals_for([v], targets_for(sd.level, targets, nfl), games, hidden_v, hidden_c,
                                             cgames)
            stats["proposed"] += settle(vids, keyed, decided) + settle(vids, matched)
            stats["seeds"] = len(vids)
            conn.commit()
        except ApiError as exc:
            conn.rollback()
            if exc.stops and "budget" not in str(exc):
                stats["stopped"] = stats["stopped"] or str(exc)
                youtube_quota_spent = True
            log(f"film: the seeds were not read ({exc})")
    # search: the film still missing, within the run's search budget (100 units a call), after the channels
    yt.reserve = -(-len(refresh_ids) // 50)
    tasks = [] if youtube_quota_spent else search_tasks(conn, search_units // SEARCH_COST)
    for t in tasks:
        try:
            ids = yt.search(t.query, t.published_after)
            vids = [v for v in yt.videos(ids) if v.available]
        except ApiError as exc:
            conn.rollback()
            if exc.stops and "budget" not in str(exc):
                stats["stopped"] = stats["stopped"] or str(exc)
                youtube_quota_spent = True
            log(f"film: search stopped ({exc})")
            break
        put_cache(conn, vids, None, F.now())
        props = proposals_for(vids, targets_for(t.level, targets, nfl), games, hidden_v, hidden_c, cgames)
        n = settle(vids, props)
        log_search(conn, t, len(ids), n)
        if t.level == "nfl":
            stats["candidate_channels"] += note_candidates(conn, t, vids, props)
        conn.commit()
        stats["proposed"] += n
        stats["searches"] += 1
        stats["search_results"] += len(ids)
        stats["searches_by_kind"][t.kind] = stats["searches_by_kind"].get(t.kind, 0) + 1
    if tasks:
        log(f"film: {stats['searches']} search(es) for missing film ({stats['search_results']} result(s); "
            + ", ".join(f"{k} {v}" for k, v in sorted(stats["searches_by_kind"].items())) + ")")
    # round 3: a search-found uploader that keeps delivering becomes a recurring source (its backfill starts next run)
    if promotion:
        stats["promoted"] = promote_candidates(conn, promotion, log)
        conn.commit()
    # DY-11: every college row classified again and its game resolved again when it has none or the schedule changed
    # since (a person's link is never changed); then the per-season counts of this run
    rc = reconcile_college(conn, targets, cgames, auto=auto)
    stats["college_reconciled"], stats["auto_approved"] = rc["changed"], stats["auto_approved"] + rc["approved"]
    conn.commit()
    stats["college_seasons"] = college_season_counts(conn, started)
    for season, c in newest_first(stats["college_seasons"]):
        log(f"film: college {season}: {c['new_reels']} new reel(s), {c['matched_games']} matched game(s), "
            f"{c['condensed_games']} condensed game(s), {c['unmatched']} unmatched upload(s), "
            f"{c['restricted']} restricted embed(s)")
    if cgames is None:
        log("film: prospects.game_log is not there yet: college game clips stay unresolved until it is")
    # refresh what reviews point at, and every board pin (so film.published_pin credits the current uploader), apart
    # from any decision; a spent YouTube quota skips it (the cached rows keep their dates and expire on time)
    yt.reserve = 0
    if youtube_quota_spent:
        log("film: the refresh is skipped (the quota is spent); cached rows keep their dates and expire on time")
    else:
        try:
            pin_rows = pins(conn)
            fresh = yt.videos(refresh_ids)
            put_cache(conn, fresh, None, F.now())
            by_id = {v.video_id: v for v in fresh}
            put_pins(conn, [(cy, aid, vid, *pin_words(by_id.get(vid) if vid else None), url,
                             pin_kind(by_id.get(vid) if vid else None, name))
                            for cy, aid, vid, url, name in pin_rows])
            stats["refreshed"] = len(fresh)
            stats["pins"] = len(pin_rows)
            conn.commit()
        except ApiError as exc:
            conn.rollback()
            if exc.stops and not stats["stopped"]:
                stats["stopped"] = str(exc)
            log(f"film: the refresh failed ({exc}); cached rows keep their dates and expire on time")
    stats["playback_confirmed"] = confirm_playback(conn, confirmed or [])
    stats["expired"], stats["stale"] = expire(conn)
    stats["pending"] = pending_count(conn)
    stats["units"] = yt.units
    log_scan(conn, started, yt.units, stats)
    conn.commit()
    log(f"film: {stats['proposed']} new proposal(s), {stats['refreshed']} refreshed, {stats['pins']} pin(s) checked, "
        f"{stats['expired']} expired from the cache, {stats['stale']} stale proposal(s) removed; {yt.units} API unit(s) used")
    log(f"film: {stats['auto_approved']} auto-approved ({stats['pending']} pending)")
    return stats


def failed_line(stats: dict) -> str | None:
    """The one unambiguous line a failed run prints (and exits 1 on); None when every source was read."""
    if not stats["sources_failed"] and not stats["stopped"]:
        return None
    parts = []
    if stats["sources_failed"]:
        parts.append(f"{stats['sources_failed']} source(s) not read ({', '.join(stats['failed'])})")
    if stats["stopped"]:
        parts.append(f"stopped: {stats['stopped']}")
    return "film: FAILED " + "; ".join(parts)


def dsn_from_env() -> str | None:
    if os.environ.get("LEAGUE_LAB_HOSTED_ADMIN_URL"):
        return os.environ["LEAGUE_LAB_HOSTED_ADMIN_URL"]
    try:
        from league_lab.config import get_settings
        return get_settings().pipeline_dsn()
    except Exception:  # noqa: BLE001
        return None


def cleanup(dsn: str) -> int:
    import psycopg
    with psycopg.connect(dsn, connect_timeout=15, application_name="league-lab-film-cleanup") as conn:
        gone, stale = expire(conn)
        conn.commit()
    print(f"film: cleanup: {gone} expired from the cache, {stale} stale proposal(s) removed (no YouTube call)")
    return 0


def _int_env(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, "").strip() or default)
    except ValueError:
        return default


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--dsn", default=None, help="the owner's connection string (default: LEAGUE_LAB_HOSTED_ADMIN_URL, else .env)")
    ap.add_argument("--dry-run", action="store_true", help="read and match, print the proposals, write nothing")
    ap.add_argument("--cleanup-only", action="store_true", help="only delete expired cache rows and their stale proposals "
                    "(no key needed, no YouTube call)")
    ap.add_argument("--source", action="append", default=[], help="a channel handle / id / playlist id instead of film.source (dry runs)")
    ap.add_argument("--name", action="append", default=[], help="a player name to match instead of the targets (dry runs)")
    ap.add_argument("--pages", type=int, default=3, help="pages of 50 per source at most (default 3)")
    ap.add_argument("--backfill", action="store_true", help="read older uploads back to --since, resuming where the last backfill stopped")
    ap.add_argument("--since", default=None, help="the backfill's lower date bound, YYYY-MM-DD")
    ap.add_argument("--max-units", type=int, default=4000,
                    help="the run's API budget (default 4,000 of the 10,000 a day, searches included)")
    ap.add_argument("--no-auto", action="store_true", help=f"approve nothing ({AUTO_ENV}=0 does the same)")
    ap.add_argument("--search-units", type=int, default=None,
                    help=f"the run's search.list budget in units, 100 a search (default {SEARCH_ENV} or {SEARCH_UNITS}; 0: none)")
    ap.add_argument("--stats-json", default=None, help="write the run's counts here (no key, no URL in it)")
    a = ap.parse_args(argv)

    if a.cleanup_only:
        dsn = a.dsn or dsn_from_env()
        if not dsn:
            print("film: no connection string (--dsn, LEAGUE_LAB_HOSTED_ADMIN_URL or .env)", file=sys.stderr)
            return 2
        return cleanup(dsn)
    key = os.environ.get(KEY_ENV)
    if not key:
        print(f"film: no YouTube key ({KEY_ENV}): the scan is skipped; approved film keeps showing until its cache expires")
        return 0
    if (a.source or a.name) and not a.dry_run:
        print("film: --source and --name are for dry runs only", file=sys.stderr)
        return 2
    since = None
    if a.backfill:
        if not a.since:
            print("film: --backfill needs --since YYYY-MM-DD", file=sys.stderr)
            return 2
        since = datetime.fromisoformat(a.since).replace(tzinfo=UTC)
    yt = YouTube(key, max_units=a.max_units)
    t0 = time.time()
    if a.source and a.name:
        srcs = [Source(None, r, None, None, None, None) for r in a.source]
        tgts = [F.Target(0, f"name-{i}", n) for i, n in enumerate(a.name, 1)]
        st = run(None, yt, pages=a.pages, backfill_since=since, dry_run=True, sources=srcs, targets=tgts, nfl_targets=[])
    else:
        dsn = a.dsn or dsn_from_env()
        if not dsn:
            print("film: no connection string (--dsn, LEAGUE_LAB_HOSTED_ADMIN_URL or .env)", file=sys.stderr)
            return 2
        import psycopg
        with psycopg.connect(dsn, connect_timeout=15, application_name="league-lab-film-scan") as conn:
            srcs = [Source(None, r, None, None, None, None) for r in a.source] or None
            tgts = [F.Target(0, f"name-{i}", n) for i, n in enumerate(a.name, 1)] or None
            search = a.search_units if a.search_units is not None else _int_env(SEARCH_ENV, SEARCH_UNITS)
            custom = bool(srcs or tgts)
            cands = [] if custom else candidate_channels()
            st = run(conn, yt, pages=a.pages, backfill_since=since, dry_run=a.dry_run, sources=srcs, targets=tgts,
                     nfl_targets=[] if tgts else None, auto=auto_from_env() and not a.no_auto,
                     repo_sources=None if custom else config_sources(),
                     seeds=None if custom else seed_videos() + candidate_seeds(cands),
                     search_units=0 if custom or since is not None else search,
                     candidates=cands or None, confirmed=None if custom else confirmed_ids(),
                     promotion=None if custom else promotion_rule())
    print(f"film: done in {time.time() - t0:.1f} s")
    if a.stats_json:
        Path(a.stats_json).write_text(json.dumps(st, default=str, indent=1))
    bad = failed_line(st)
    if bad:
        print(bad)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
