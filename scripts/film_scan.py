#!/usr/bin/env python3
"""Find film for the short list of players on the approved channels and playlists — Iteration 39, DY-8
(docs/HOSTING.md § "The film library"; the tables scripts/hosted_film.sql; the rules ``league_lab.film``).

For every enabled ``film.source``: resolve the channel's uploads playlist once (channels.list), read its newest page(s)
(playlistItems.list, 50 a page), look the uploads up in batches of 50 (videos.list: snippet, status, contentDetails),
cache what is needed for 30 days, and put one **pending** ``film.review`` row for each upload whose title names a
target. The editor decides in DataGrip (film.inbox). The scan never writes ``prospects.board`` and never changes a
decision; a rescan proposes nothing twice (the unique indexes, ``on conflict do nothing``).

Cost (YouTube Data API v3 default quota, 10,000 units a day): one unit per channels.list, playlistItems.list and
videos.list call. A nightly over four channels is about a dozen units. No search.list (100 units) is used.

The key is ``LEAGUE_LAB_YOUTUBE_API_KEY`` (a GitHub Actions secret on the nightly; restrict it to the YouTube Data API).
It is sent to googleapis.com only, never printed, never in an error message. Nothing about a league, a team or our
ranks is sent: only channel, playlist and video ids.

    uv run python scripts/film_scan.py --dry-run                               # read, match, print; write nothing
    uv run python scripts/film_scan.py --dry-run --source @SomeChannel --name "Jeremiah Smith"   # no database needed
    uv run python scripts/film_scan.py                                         # the nightly: scan, refresh, expire
    uv run python scripts/film_scan.py --backfill --since 2026-08-01 --pages 10   # older uploads, resumable
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime

import httpx

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1] / "src"))

from league_lab import film as F  # noqa: E402

API = "https://www.googleapis.com/youtube/v3/"
KEY_ENV = "LEAGUE_LAB_YOUTUBE_API_KEY"
TOP_RANKED = 50      # the first 50 of our_rank join the targets automatically


class ApiError(Exception):
    """A failed call, in words that carry no key and no URL."""


Getter = Callable[[str, dict], dict]


class YouTube:
    """A thin GET on the Data API. ``http`` stands in for tests: ``(resource, params) -> dict``."""

    def __init__(self, key: str | None, http: Getter | None = None, max_units: int = 500):
        self._key = key
        self._http = http
        self.units = 0
        self.max_units = max_units

    def get(self, resource: str, params: dict) -> dict:
        if self.units >= self.max_units:
            raise ApiError(f"the run's budget of {self.max_units} units is spent")
        self.units += 1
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
        ids += [v for v, _ in items]
        token = pg.get("nextPageToken")
        if since is None:
            return Read(ids, True, None)
        if any(p is not None and p < since for _, p in items) or not token:
            return Read(ids, True, None)
    return Read(ids, False, token)


# ------------------------------------------------------------------------------------------------- the database

def load_sources(conn) -> list[Source]:
    rows = conn.execute("select source_id, ref, label, channel_id, playlist_id, last_success_at, resume_token, resume_before "
                        "from film.source where enabled order by source_id").fetchall()
    return [Source(*r) for r in rows]


def load_targets(conn) -> list[F.Target]:
    """film.target plus the first TOP_RANKED of our_rank on the newest class; hidden prospects are never targets."""
    rows = conn.execute(
        """
        with cls as (select max(class_year) as y from prospects.board),
        ranked as (
          select b.class_year, b.athlete_id from prospects.board b, cls
           where b.class_year = cls.y and b.our_rank is not null and not b.hidden
           order by b.our_rank, b.seed_rank limit %s)
        select b.class_year, b.athlete_id, b.name, coalesce(t.aliases, '{}'), b.position, b.school
          from prospects.board b
          left join film.target t using (class_year, athlete_id)
         where not b.hidden
           and (t.athlete_id is not null or (b.class_year, b.athlete_id) in (select class_year, athlete_id from ranked))
        """, (TOP_RANKED,)).fetchall()
    return [F.Target(r[0], r[1], r[2], tuple(r[3]), r[4], r[5]) for r in rows]


CACHE_COLS = ["video_id", "source_id", "channel_id", "channel_title", "title", "description", "tags", "published_at",
              "duration_s", "privacy", "upload_status", "embeddable", "region_blocked", "region_allowed", "available",
              "checked_at", "expires_at"]


def put_cache(conn, videos: list[F.Video], source_id: int | None, checked: datetime) -> None:
    sets = ", ".join(f"{c} = excluded.{c}" for c in CACHE_COLS if c not in ("video_id", "source_id"))
    stmt = (f"insert into film.video_cache ({', '.join(CACHE_COLS)}) values ({', '.join(['%s'] * len(CACHE_COLS))}) "
            f"on conflict (video_id) do update set {sets}, source_id = coalesce(excluded.source_id, film.video_cache.source_id)")
    with conn.cursor() as cur:
        for v in videos:
            cur.execute(stmt, [v.video_id, source_id, v.channel_id, v.channel_title, v.title, v.description, v.tags,
                               v.published_at, v.duration_s, v.privacy, v.upload_status, v.embeddable, v.region_blocked,
                               v.region_allowed, v.available, checked, F.expiry(checked)])


def propose(conn, proposals: list[F.Proposal]) -> int:
    n = 0
    with conn.cursor() as cur:
        for p in proposals:
            cur.execute(
                "insert into film.review (video_id, proposed_class_year, proposed_athlete_id, matched_on, hint_season, "
                "hint_scope, hint_coverage, class_year, athlete_id) values (%s, %s, %s, %s, %s, %s, %s, %s, %s) "
                "on conflict do nothing",
                (p.video_id, p.class_year, p.athlete_id, p.matched_on, p.hint_season, p.hint_scope, p.hint_coverage,
                 p.class_year, p.athlete_id))
            n += cur.rowcount
    return n


def cached_videos(conn) -> list[F.Video]:
    """Every cached upload still in date: a target added today is matched against the last 30 days' uploads."""
    rows = conn.execute("select video_id, title, description, available from film.video_cache where expires_at > now()").fetchall()
    return [F.Video(video_id=r[0], title=r[1], description=r[2], available=r[3]) for r in rows]


def due_for_refresh(conn) -> list[str]:
    """Cached uploads a review points at, checked more than REFRESH_AFTER_DAYS ago; featured ones every run."""
    return [r[0] for r in conn.execute(
        """
        select distinct v.video_id from film.video_cache v join film.review r using (video_id)
         where v.checked_at < now() - make_interval(days => %s) or r.featured_priority is not null
        """, (F.REFRESH_AFTER_DAYS,)).fetchall()]


def pins(conn) -> list[tuple[int, str, str]]:
    """(class_year, athlete_id, video id) of the board's hand-picked tapes that read as a video id."""
    out = []
    for cy, aid, url in conn.execute("select class_year, athlete_id, highlight_url from prospects.board "
                                     "where highlight_url is not null").fetchall():
        vid = F.youtube_id(url)
        out.append((cy, aid, vid or ""))
    return out


def put_pins(conn, checks: list[tuple[int, str, str, bool, str | None]]) -> None:
    with conn.cursor() as cur:
        cur.execute("delete from film.pin_check")
        for c in checks:
            cur.execute("insert into film.pin_check (class_year, athlete_id, video_id, ok, words) values (%s, %s, %s, %s, %s)", c)


def expire(conn) -> tuple[int, int]:
    """Delete cache rows past their 30 days, then the pending and rejected reviews whose upload is no longer cached.
    Approved reviews stay (the inbox lists them as broken; the app's view hides them)."""
    gone = conn.execute("delete from film.video_cache where expires_at <= now()").rowcount
    stale = conn.execute("delete from film.review r where r.decision in ('pending', 'rejected') "
                         "and not exists (select 1 from film.video_cache v where v.video_id = r.video_id)").rowcount
    return gone, stale


def pin_words(v: F.Video | None) -> tuple[bool, str | None]:
    if v is None:
        return False, "not a YouTube link"
    if not v.available:
        return False, "not found or private"
    if v.embeddable is False:
        return False, "the owner turned embedding off"
    return True, None


# ------------------------------------------------------------------------------------------------- the run

def run(conn, yt: YouTube, *, pages: int, backfill_since: datetime | None, dry_run: bool,
        sources: list[Source] | None = None, targets: list[F.Target] | None = None, log=print) -> dict:
    started = F.now()
    sources = load_sources(conn) if sources is None else sources
    targets = load_targets(conn) if targets is None else targets
    log(f"film: {len(sources)} source(s), {len(targets)} target(s){' (dry run: nothing is written)' if dry_run else ''}")
    stats = {"sources_ok": 0, "sources_failed": 0, "uploads": 0, "proposed": 0, "refreshed": 0, "expired": 0, "stale": 0}
    all_proposals: list[F.Proposal] = []
    for s in sources:
        name = s.label or s.ref
        try:
            channel_id, playlist_id = (s.channel_id, s.playlist_id) if s.playlist_id else yt.resolve(s.ref)
            if backfill_since is not None:
                token = s.resume_token if (s.resume_before == backfill_since) else None
                rd = read_window(yt, playlist_id, backfill_since, pages, token)
            else:
                since = (s.last_success_at - F.WINDOW_OVERLAP) if s.last_success_at else None
                rd = read_window(yt, playlist_id, since, pages)
            vids = yt.videos(rd.ids)
        except (ApiError, ValueError) as exc:
            stats["sources_failed"] += 1
            log(f"film: {name}: {exc} (nothing from it is written; its window does not move)")
            if not dry_run and s.source_id is not None:
                conn.execute("update film.source set last_error = %s, last_error_at = now() where source_id = %s",
                             (str(exc)[:300], s.source_id))
            continue
        props = [p for v in vids for p in F.match(v, targets)]
        skipped = sum(1 for v in vids if F.skip_reason(v.title))
        stats["sources_ok"] += 1
        stats["uploads"] += len(vids)
        all_proposals += props
        log(f"film: {name}: {len(vids)} upload(s) read ({skipped} skipped as not film), {len(props)} match(es)"
            + ("" if rd.covered else f"; the window is not covered after {pages} page(s): it will be read again"))
        for p in props:
            v = next(x for x in vids if x.video_id == p.video_id)
            log(f"    {p.video_id} {v.title!r} → {p.class_year}/{p.athlete_id} [{p.matched_on}; "
                f"hints: season {p.hint_season}, {p.hint_scope}, {p.hint_coverage}]")
        if dry_run or s.source_id is None:
            continue
        put_cache(conn, vids, s.source_id, F.now())
        if backfill_since is not None:
            conn.execute("update film.source set channel_id = %s, playlist_id = %s, resume_token = %s, resume_before = %s, "
                         "last_error = null where source_id = %s",
                         (channel_id, playlist_id, rd.next_token, backfill_since if rd.next_token else None, s.source_id))
        else:
            conn.execute("update film.source set channel_id = %s, playlist_id = %s, last_error = null, "
                         "last_success_at = case when %s then %s else last_success_at end where source_id = %s",
                         (channel_id, playlist_id, rd.covered, started, s.source_id))
        conn.commit()
    if dry_run:
        stats["proposed"] = len(all_proposals)
        log(f"film: dry run: {stats['proposed']} proposal(s) would wait in film.inbox; {yt.units} API unit(s) used")
        return stats
    # a new target is matched against the uploads cached in the last 30 days too
    stats["proposed"] = propose(conn, all_proposals + [p for v in cached_videos(conn) for p in F.match(v, targets)])
    conn.commit()
    # refresh what reviews point at, and the board's pins, apart from any decision
    try:
        due = due_for_refresh(conn)
        pin_rows = pins(conn)
        fresh = yt.videos(due + [v for _, _, v in pin_rows if v])
        put_cache(conn, [v for v in fresh if v.video_id in set(due)], None, F.now())
        by_id = {v.video_id: v for v in fresh}
        put_pins(conn, [(cy, aid, vid, *pin_words(by_id.get(vid) if vid else None)) for cy, aid, vid in pin_rows])
        stats["refreshed"] = len(due)
        conn.commit()
    except ApiError as exc:
        conn.rollback()
        log(f"film: the refresh failed ({exc}); cached rows keep their dates and expire on time")
    stats["expired"], stats["stale"] = expire(conn)
    conn.commit()
    log(f"film: {stats['proposed']} new proposal(s), {stats['refreshed']} refreshed, {stats['expired']} expired from the "
        f"cache, {stats['stale']} stale proposal(s) removed; {yt.units} API unit(s) used")
    return stats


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
    ap.add_argument("--dsn", default=None, help="the owner's connection string (default: LEAGUE_LAB_HOSTED_ADMIN_URL, else .env)")
    ap.add_argument("--dry-run", action="store_true", help="read and match, print the proposals, write nothing")
    ap.add_argument("--source", action="append", default=[], help="a channel handle / id / playlist id instead of film.source (dry runs)")
    ap.add_argument("--name", action="append", default=[], help="a player name to match instead of the targets (dry runs)")
    ap.add_argument("--pages", type=int, default=3, help="pages of 50 per source at most (default 3)")
    ap.add_argument("--backfill", action="store_true", help="read older uploads back to --since, resuming where the last backfill stopped")
    ap.add_argument("--since", default=None, help="the backfill's lower date bound, YYYY-MM-DD")
    ap.add_argument("--max-units", type=int, default=500, help="the run's API budget (default 500 of the 10,000 a day)")
    a = ap.parse_args(argv)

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
        run(None, yt, pages=a.pages, backfill_since=since, dry_run=True, sources=srcs, targets=tgts)
        return 0
    dsn = a.dsn or dsn_from_env()
    if not dsn:
        print("film: no connection string (--dsn, LEAGUE_LAB_HOSTED_ADMIN_URL or .env)", file=sys.stderr)
        return 2
    import psycopg
    with psycopg.connect(dsn, connect_timeout=15, application_name="league-lab-film-scan") as conn:
        srcs = [Source(None, r, None, None, None, None) for r in a.source] or None
        tgts = [F.Target(0, f"name-{i}", n) for i, n in enumerate(a.name, 1)] or None
        st = run(conn, yt, pages=a.pages, backfill_since=since, dry_run=a.dry_run, sources=srcs, targets=tgts)
    print(f"film: done in {time.time() - t0:.1f} s")
    return 1 if st["sources_failed"] and not st["sources_ok"] else 0


if __name__ == "__main__":
    sys.exit(main())
