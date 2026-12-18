#!/usr/bin/env python3
"""Find film for the short list of players on the approved channels and playlists — Iteration 39, DY-8; DY-8b the NFL
film (docs/HOSTING.md § "The film library", docs/FILM_ROOM.md; the tables scripts/hosted_film.sql; the rules
``league_lab.film``).

Automated since 2026-12-18 (the owner's decision: no manual step; a wrong match is fixed afterwards). Each run:

1. adds the channels of ``config/film/sources.json`` that ``film.source`` does not have (enabled; an existing row —
   one the owner disabled, relabelled or re-levelled — is never changed);
2. for every enabled ``film.source``: resolves the channel's uploads playlist once (channels.list), reads its newest
   page(s) (playlistItems.list, 50 a page) — a new source first reads back to the start of its seasons (college: the
   season before the current one too; NFL: the current season), ``BACKFILL_PAGES`` a run, resuming across runs until
   complete (``backfill_done_at``) — looks the uploads up in batches of 50 (videos.list), caches what is needed for 30
   days, records which sources each upload was found on (``film.video_source``), and proposes one ``film.review`` row
   for each upload whose title names a target of the source's level (``college``, ``nfl`` or ``both``);
3. hydrates the known-good uploads of ``config/film/pilot_samples.json`` (one videos.list per 50; a manifest key that
   checks out against the database links its video directly: ``film: verified ...``);
4. searches (search.list, 100 units) for film still missing — the consensus top-50 prospects, then the latest week's
   NFL players — within ``--search-units`` (``film.search_log``; a query is not repeated while recent);
5. approves every unambiguous, playable proposal as reviewer ``auto`` (``league_lab.film.auto_decision``; switch:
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
                  hidden_videos: set[str] = frozenset(), hidden_channels: set[str] = frozenset()) -> list[F.Proposal]:
    """The matches, NFL ones with the game their week (or the opponent the title names) resolves to — a "Week N" with
    no year takes the current season only when the upload came within 14 days of that game; a hidden video or channel
    proposes nothing."""
    out: list[F.Proposal] = []
    for v in videos:
        if v.video_id in hidden_videos or (v.channel_id and v.channel_id in hidden_channels):
            continue
        for p in F.match(v, targets):
            if p.gsis_id:
                inferred = F.infer_season(p, v.published_at, games)
                if inferred is not None:
                    p = replace(p, hint_season=inferred)
                g = F.resolve_game(games, p.gsis_id, p.hint_season, p.hint_week, p.hint_round) \
                    or F.resolve_by_opponent(games, p, v.title, v.published_at)
                p = F.with_game(p, g)
            out.append(p)
    return out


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
                        "from film.source where enabled order by source_id").fetchall()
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
    with conn.cursor() as cur:
        for v in videos:
            cur.execute(stmt, [v.video_id, source_id, v.channel_id, v.channel_title, v.title, v.description, v.tags,
                               v.published_at, v.duration_s, v.privacy, v.upload_status, v.embeddable, v.region_blocked,
                               v.region_allowed, v.available, checked, F.expiry(checked)])


def put_memberships(conn, video_ids: list[str], source_id: int) -> None:
    with conn.cursor() as cur:
        for vid in dict.fromkeys(video_ids):
            cur.execute("insert into film.video_source (video_id, source_id) values (%s, %s) on conflict do nothing",
                        (vid, source_id))


def propose(conn, proposals: list[F.Proposal]) -> int:
    """Pending rows; a proposal already made (whatever was decided or corrected since) is skipped."""
    n = 0
    with conn.cursor() as cur:
        for p in proposals:
            cur.execute(
                "insert into film.review (video_id, proposed_class_year, proposed_athlete_id, proposed_gsis_id, matched_on, "
                "hint_season, hint_scope, hint_coverage, hint_week, hint_game_id, hint_team, hint_opponent, hint_phase, "
                "hint_game_date, class_year, athlete_id, gsis_id) "
                "values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) on conflict do nothing",
                (p.video_id, p.class_year, p.athlete_id, p.gsis_id, p.matched_on, p.hint_season, p.hint_scope,
                 p.hint_coverage, p.hint_week, p.hint_game_id, p.hint_team, p.hint_opponent, p.hint_phase,
                 p.hint_game_date, p.class_year, p.athlete_id, p.gsis_id))
            n += cur.rowcount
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


def pins(conn) -> list[tuple[int, str, str, str]]:
    """(class_year, athlete_id, video id or '', the board's value) of every hand-picked tape on the board."""
    if not _have(conn, "prospects.board"):
        return []
    out = []
    for cy, aid, url in conn.execute("select class_year, athlete_id, highlight_url from prospects.board "
                                     "where highlight_url is not null order by 1, 2").fetchall():
        out.append((cy, aid, F.youtube_id(url) or "", url))
    return out


def put_pins(conn, checks: list[tuple[int, str, str, bool, str | None, str]]) -> None:
    with conn.cursor() as cur:
        cur.execute("delete from film.pin_check")
        for c in checks:
            cur.execute("insert into film.pin_check (class_year, athlete_id, video_id, ok, words, highlight_url) "
                        "values (%s, %s, %s, %s, %s, %s)", c)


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
    n = 0
    with conn.cursor() as cur:
        for p, d in decided:
            cur.execute(AUTO_SQL, {
                "video_id": p.video_id, "gsis_id": p.gsis_id, "class_year": p.class_year, "athlete_id": p.athlete_id,
                "season": d.season, "scope": d.scope, "coverage": d.coverage, "game_id": d.game_id, "week": d.week,
                "team": d.team, "opponent": d.opponent, "phase": d.phase, "game_date": d.game_date,
                "reason": d.reason})
            n += cur.rowcount
    return n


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
                "insert into film.source (ref, label, level, verified_video, channel_id) "
                "select %(ref)s, %(label)s, %(level)s, %(video)s, %(ch)s::text "
                " where not exists (select 1 from film.source x where x.ref = %(ref)s "
                "                      or (%(ch)s::text is not null and x.channel_id = %(ch)s::text)) "
                "on conflict (ref) do nothing",
                {"ref": s["ref"], "label": s.get("label"), "level": s.get("level", "both"),
                 "video": s.get("verified_video"), "ch": ch})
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


def seed_proposal(s: Seed, v: F.Video, games: list[F.GameRow]) -> F.Proposal | None:
    """The direct link of a keyed seed: the manifest's key, the title's hints (the manifest's season when the title
    has no year), the game a weekly NFL title resolves to."""
    if not v.available or not (s.athlete_id or s.gsis_id):
        return None
    season, scope, coverage = F.hints(v.title, v.description)
    week, rnd = F.week_hint(v.title)
    p = F.Proposal(v.video_id, s.class_year if s.athlete_id else None, s.athlete_id, f"seed: {s.player}",
                   season or s.season, scope, coverage, gsis_id=s.gsis_id, hint_week=week, hint_round=rnd)
    if p.gsis_id:
        g = F.resolve_game(games, p.gsis_id, p.hint_season, p.hint_week, p.hint_round) \
            or F.resolve_by_opponent(games, p, v.title, v.published_at)
        p = F.with_game(p, g)
    return p


def seed_decision(p: F.Proposal, title: str | None) -> F.AutoDecision | None:
    """A keyed seed is the owner's own pick: an NFL game title whose game is not in the schedule is still published,
    as several games (the hint words stay in the inbox)."""
    d = F.auto_decision(p, title)
    if d is None and p.gsis_id and p.hint_scope == "game" and p.hint_game_id is None:
        d = F.auto_decision(replace(p, hint_scope="multi_game"), title)
    return d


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


PROSPECT_MISSING_SQL = """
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
select b.class_year, b.athlete_id, b.name, b.school
  from prospects.board b join linked l on l.athlete_id = b.athlete_id, cls
 where b.class_year = cls.y and not b.hidden
   and not exists (select 1 from film.published_prospect p where p.class_year = b.class_year and p.athlete_id = b.athlete_id)
   and not exists (select 1 from film.published_pin p where p.class_year = b.class_year and p.athlete_id = b.athlete_id)
 order by l.r, b.athlete_id
"""
PROSPECT_MISSING_FALLBACK = """
select b.class_year, b.athlete_id, b.name, b.school
  from prospects.board b
 where b.class_year = (select max(class_year) from prospects.board) and not b.hidden and b.our_rank is not null
   and not exists (select 1 from film.published_prospect p where p.class_year = b.class_year and p.athlete_id = b.athlete_id)
   and not exists (select 1 from film.published_pin p where p.class_year = b.class_year and p.athlete_id = b.athlete_id)
 order by b.our_rank, b.athlete_id limit %(top)s
"""
NFL_MISSING_SQL = """
with cur as (select max(season) as s from analytics.fct_player_game),
last_week as (
  select g.season, g.season_type, g.week from analytics.fct_player_game g, cur
   where g.season = cur.s and g.game_date <= current_date
   order by g.game_date desc nulls last, g.week desc limit 1)
select g.gsis_id, p.player_name, g.season, g.week, g.season_type, d.game_type, g.game_id, g.game_date
  from analytics.fct_player_game g
  join last_week w on w.season = g.season and w.season_type = g.season_type and w.week = g.week
  join analytics.dim_player p using (gsis_id)
  left join analytics.dim_game d on d.game_id = g.game_id
 where g.position = any(%(pos)s) and p.player_name is not null and g.gsis_id ~ '^00-[0-9]{{7}}$'
   and not exists (select 1 from film.review r where r.gsis_id = g.gsis_id and r.game_id = g.game_id
                    and r.decision = 'approved')
 order by {order} g.gsis_id
 limit %(limit)s
"""
_ROUND_WORDS = {"WC": "wild card", "DIV": "divisional round", "CON": "conference championship", "SB": "super bowl"}


def _columns(conn, schema: str, table: str) -> set[str]:
    return {r[0] for r in conn.execute("select column_name from information_schema.columns "
                                       "where table_schema = %s and table_name = %s", (schema, table)).fetchall()}


def search_tasks(conn, n: int) -> list[SearchTask]:
    """At most ``n`` searches, in priority order: the consensus top-50 prospects with no film ("<name> <school>
    highlights", since the season before), then the most recent week's NFL players with no film of that game ("<name>
    week N <season>", the most fantasy points / snaps first). Half of the searches go to each list when both have
    work; a query run recently (7 days a prospect, 2 days a game) is not repeated."""
    if n <= 0 or conn is None:
        return []
    today = F.now().date()
    college: list[SearchTask] = []
    if _have(conn, "prospects.board"):
        if _have(conn, "prospects.consensus_rankings", "prospects.ranking_identity"):
            rows = conn.execute(PROSPECT_MISSING_SQL, {"method": METHODOLOGY, "top": TOP_CONSENSUS}).fetchall()
        else:
            rows = conn.execute(PROSPECT_MISSING_FALLBACK, {"top": TOP_RANKED}).fetchall()
        since = backfill_start("college", today)
        for cy, aid, name, school in rows:
            q = " ".join(x for x in (name, school, "highlights") if x)
            college.append(SearchTask("prospect", q, "college", since, 7, class_year=cy, athlete_id=aid))
    nfl: list[SearchTask] = []
    if _have(conn, *ANALYTICS):
        cols = _columns(conn, "analytics", "fct_player_game")
        order = "".join(f"coalesce(g.{c}, 0) desc, " for c in ("nflverse_fantasy_points_ppr", "offense_snaps")
                        if c in cols)
        for gsis, name, season, week, stype, gtype, game_id, gdate in conn.execute(
                NFL_MISSING_SQL.format(order=order), {"pos": list(NFL_POSITIONS), "limit": 200}).fetchall():
            when = _ROUND_WORDS.get(gtype or "") if stype == "POST" else None
            q = f"{name} {when or f'week {week}'} {season}"
            after = datetime(gdate.year, gdate.month, gdate.day, tzinfo=UTC) if gdate else None
            nfl.append(SearchTask("nfl_game", q, "nfl", after, 2, gsis_id=gsis, game_id=game_id))
    recent = {r[0]: r[1] for r in conn.execute(
        "select query, max(ran_at) from film.search_log where ran_at > now() - interval '7 days' group by 1").fetchall()}
    cutoff = F.now()

    def due(t: SearchTask) -> bool:
        last = recent.get(t.query)
        return last is None or last < cutoff - timedelta(days=t.repeat_days)

    college = [t for t in college if due(t)]
    nfl = [t for t in nfl if due(t)]
    first = college[: (n + 1) // 2] if nfl else college[:n]
    rest = nfl[: n - len(first)]
    more = college[len(first): len(first) + n - len(first) - len(rest)]
    return first + rest + more


def log_search(conn, t: SearchTask, results: int, proposed: int) -> None:
    conn.execute("insert into film.search_log (query, kind, class_year, athlete_id, gsis_id, game_id, results, proposed) "
                 "values (%s, %s, %s, %s, %s, %s, %s, %s)",
                 (t.query, t.kind, t.class_year, t.athlete_id, t.gsis_id, t.game_id, results, proposed))


def log_scan(conn, started: datetime, units: int, stats: dict) -> None:
    if _have(conn, "film.scan_log"):
        conn.execute("insert into film.scan_log (started_at, units, stats) values (%s, %s, %s::jsonb)",
                     (started, units, json.dumps(stats, default=str)))


# ------------------------------------------------------------------------------------------------- the run

def run(conn, yt: YouTube, *, pages: int, backfill_since: datetime | None, dry_run: bool,
        sources: list[Source] | None = None, targets: list[F.Target] | None = None,
        nfl_targets: list[F.NflTarget] | None = None, log=print, auto: bool = False,
        repo_sources: list[dict] | None = None, seeds: list[Seed] | None = None, search_units: int = 0) -> dict:
    started = F.now()
    today = started.date()
    stats = {"sources_ok": 0, "sources_failed": 0, "uploads": 0, "proposed": 0, "refreshed": 0, "pins": 0,
             "expired": 0, "stale": 0, "failed": [], "stopped": None, "auto_approved": 0, "pending": None,
             "sources_added": 0, "seeds": 0, "searches": 0, "search_results": 0, "backfilling": 0, "units": 0}
    if conn is not None and not dry_run and repo_sources:
        stats["sources_added"] = upsert_sources(conn, repo_sources)
        conn.commit()
        log(f"film: {stats['sources_added']} source(s) added from config/film/sources.json "
            f"({len(repo_sources)} listed; existing rows are left as they are)")
    sources = load_sources(conn) if sources is None else sources
    targets = load_targets(conn) if targets is None else targets
    nfl = load_nfl_targets(conn, write=not dry_run) if nfl_targets is None else nfl_targets
    games = load_games(conn, [t.gsis_id for t in nfl])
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
        refresh_ids = list(dict.fromkeys(due_for_refresh(conn) + [v for _, _, v, _ in pins(conn) if v]))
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
        props = proposals_for(vids, targets_for(s.level, targets, nfl), games, hidden_v, hidden_c)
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
               for p in proposals_for([v], targets_for(level, targets, nfl), games, hidden_v, hidden_c)]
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
                p = seed_proposal(sd, v, games)
                if p is not None:
                    keyed.append(p)
                    d = seed_decision(p, v.title)
                    if d is not None:
                        decided.append((p, d))
                else:
                    matched += proposals_for([v], targets_for(sd.level, targets, nfl), games, hidden_v, hidden_c)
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
        props = proposals_for(vids, targets_for(t.level, targets, nfl), games, hidden_v, hidden_c)
        n = settle(vids, props)
        log_search(conn, t, len(ids), n)
        conn.commit()
        stats["proposed"] += n
        stats["searches"] += 1
        stats["search_results"] += len(ids)
    if tasks:
        log(f"film: {stats['searches']} search(es) for missing film ({stats['search_results']} result(s))")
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
            put_pins(conn, [(cy, aid, vid, *pin_words(by_id.get(vid) if vid else None), url)
                            for cy, aid, vid, url in pin_rows])
            stats["refreshed"] = len(fresh)
            stats["pins"] = len(pin_rows)
            conn.commit()
        except ApiError as exc:
            conn.rollback()
            if exc.stops and not stats["stopped"]:
                stats["stopped"] = str(exc)
            log(f"film: the refresh failed ({exc}); cached rows keep their dates and expire on time")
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
            st = run(conn, yt, pages=a.pages, backfill_since=since, dry_run=a.dry_run, sources=srcs, targets=tgts,
                     nfl_targets=[] if tgts else None, auto=auto_from_env() and not a.no_auto,
                     repo_sources=None if custom else config_sources(), seeds=None if custom else seed_videos(),
                     search_units=0 if custom or since is not None else search)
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
