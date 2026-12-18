#!/usr/bin/env python3
"""The provider check and the pilot import — DY-8b (docs/FILM_ROOM.md; the owner's brief § 1).

Four commands, each opt-in (the scan does the fourth's work by itself on every run):

* ``check`` — read-only, no database. One ``videos.list`` batch (part=snippet,status,contentDetails) for every sample
  in ``config/film/pilot_samples.json``, then one ``channels.list`` (part=snippet,contentDetails) for the distinct
  uploaders. Prints a markdown report (also to ``$GITHUB_STEP_SUMMARY`` when set): each upload's current title, its
  actual uploader keyed by channel id (a display name alone is never trusted), privacy, processing, embedding, region
  limits and flags; then the proposed ``film.source`` rows (disabled) and the exact idempotent SQL. ``--json PATH``
  writes the same result for ``import-sources``. About 2 API units.
* ``import-sources --from RESULT.json`` — inserts the proposed sources **disabled**. Never duplicates a source already
  stored under its UC id or as a handle that resolved to it, never changes an existing row (label, level, enabled),
  never re-enables a disabled one. Dry run by default; ``--apply`` writes.
* ``import-pilot`` — the pilot ids (or ``--video ID``): hydrated through ``videos.list`` into ``film.video_cache``
  (30 days, as the scan does) and proposed as **pending** ``film.review`` rows only — college by the board key the
  manifest (or ``--athlete CLASS:ID``) gives, NFL by ``gsis_id`` (or ``--gsis``). Never ``approved``; a rerun proposes
  nothing twice (``on conflict do nothing`` on the unique indexes). Dry run by default; ``--apply`` writes.
* ``resolve-candidates`` — round 3: the candidate NFL channels of ``config/film/candidate_channels.json``, known only by
  sample uploads. One ``videos.list`` for every sample gives each one's uploader (a stable channel id; a handle is never
  used to find a channel), one ``channels.list`` confirms the channel and its uploads playlist. A missing sample,
  disagreeing uploaders or a contradicting handle skip that candidate with the reason; the rest continue. Prints the
  table (and to ``$GITHUB_STEP_SUMMARY``); ``--json`` writes the resolved rows; ``--dsn ... --apply`` registers the
  confirmed ones as enabled NFL sources, exactly as ``film_scan.py`` does each run (idempotent; an existing source —
  disabled or re-prioritised — is never changed). About 2 API units.

The key is ``LEAGUE_LAB_YOUTUBE_API_KEY``; without it every command says "skipped" and exits 2. It is sent to
googleapis.com only, never printed, never in an error. Only video and channel ids are sent to Google.

    uv run python scripts/film_check.py check --json film_check.json
    uv run python scripts/film_check.py import-sources --from film_check.json --dsn "$DSN"            # dry run
    uv run python scripts/film_check.py import-sources --from film_check.json --dsn "$DSN" --apply
    uv run python scripts/film_check.py import-pilot --dsn "$DSN" --athlete 2027:<athlete id>          # dry run
    uv run python scripts/film_check.py import-pilot --dsn "$DSN" --athlete 2027:<athlete id> --apply
    uv run python scripts/film_check.py resolve-candidates --json film_candidates.json
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))

import film_scan as S  # noqa: E402  (the scan's YouTube client, its unit budget and its key handling)

from league_lab import film as F  # noqa: E402

MANIFEST = ROOT / "config" / "film" / "pilot_samples.json"
KEY_ENV = S.KEY_ENV
VIDEO_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")
CHANNEL_ID = re.compile(r"^UC[A-Za-z0-9_-]{22}$")
GSIS_ID = re.compile(r"^00-[0-9]{7}$")
LEVELS = ("college", "nfl")
SKIPPED = f"film check: skipped — no {KEY_ENV}"


# ------------------------------------------------------------------------------------------------- untrusted text

_CTRL = {"Cc", "Cf", "Co", "Cs", "Zl", "Zp"}


def clean(s: object, cap: int = 120) -> str:
    """API text made inert: control and format characters (bidi overrides, zero-width) dropped, whitespace collapsed,
    length capped. Not escaped: see ``md`` and ``sql_str``."""
    t = "".join(ch if unicodedata.category(ch) not in _CTRL else " " for ch in str(s if s is not None else ""))
    t = " ".join(t.split())
    return t if len(t) <= cap else t[: cap - 1].rstrip() + "…"


_MD = re.compile(r"([\\`*_\[\]#!|~])")


def md(s: object, cap: int = 120) -> str:
    """Safe inside a markdown table cell and in GitHub's HTML summary: no pipes, links, emphasis, tags or entities."""
    t = clean(s, cap).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    t = _MD.sub(r"\\\1", t).replace("@", "&#64;")
    return re.sub(r"(?i)www\.", "www&#46;", t.replace("://", "&#58;//"))   # no autolinks, no mentions


def sql_str(s: object, cap: int = 80) -> str:
    """A SQL literal that also cannot end the report's code fence."""
    return "'" + clean(s, cap).replace("`", "'").replace("'", "''") + "'"


def norm_name(s: str | None) -> str:
    """For comparing an expected uploader with the reported one: case, accents, punctuation and spaces ignored."""
    return re.sub(r"[^a-z0-9]", "", F.norm(s))


class Redactor:
    """Every message that leaves this script passes here: the key is blanked wherever it appears."""

    def __init__(self, key: str | None):
        self.key = key

    def __call__(self, s: object) -> str:
        t = str(s)
        if self.key:
            t = t.replace(self.key, "REDACTED")
        return re.sub(r"key=[^&\s]+", "key=REDACTED", t)


# ------------------------------------------------------------------------------------------------- the manifest

@dataclass
class Sample:
    video_id: str
    level: str
    expected_uploader: str | None = None
    player: str | None = None
    season: int | None = None
    label: str | None = None
    material: str | None = None
    pilot: bool = False
    negative: bool = False
    class_year: int | None = None
    athlete_id: str | None = None
    gsis_id: str | None = None


def load_manifest(path: Path = MANIFEST) -> list[Sample]:
    doc = json.loads(Path(path).read_text())
    out: list[Sample] = []
    seen: set[str] = set()
    for i, r in enumerate(doc.get("samples") or []):
        vid = r.get("video_id")
        if not isinstance(vid, str) or not VIDEO_ID.match(vid):
            raise ValueError(f"sample {i}: not an 11-character video id: {clean(vid, 40)!r}")
        if vid in seen:
            raise ValueError(f"sample {i}: {vid} is listed twice")
        seen.add(vid)
        if r.get("level") not in LEVELS:
            raise ValueError(f"sample {i}: level must be college or nfl")
        gsis = r.get("gsis_id")
        if gsis is not None and not GSIS_ID.match(str(gsis)):
            raise ValueError(f"sample {i}: gsis_id is not 00-nnnnnnn")
        out.append(Sample(video_id=vid, level=r["level"], expected_uploader=r.get("expected_uploader"),
                          player=r.get("player"), season=r.get("season"), label=r.get("label"),
                          material=r.get("material"), pilot=bool(r.get("pilot")), negative=bool(r.get("negative")),
                          class_year=r.get("class_year"), athlete_id=(str(r["athlete_id"]) if r.get("athlete_id") else None),
                          gsis_id=gsis))
    if len(out) > 50:
        raise ValueError("more than 50 samples: the check is one videos.list batch")
    return out


# ------------------------------------------------------------------------------------------------- the check

@dataclass
class VideoRow:
    sample: Sample
    found: bool
    title: str | None = None
    channel_id: str | None = None
    channel_title: str | None = None
    privacy: str | None = None
    upload_status: str | None = None
    embeddable: bool | None = None
    region_blocked: list[str] = field(default_factory=list)
    region_allowed: list[str] = field(default_factory=list)
    duration_s: int | None = None
    published_at: str | None = None
    flags: list[str] = field(default_factory=list)

    @property
    def watch(self) -> str:
        return f"https://www.youtube.com/watch?v={self.sample.video_id}"


@dataclass
class ChannelRow:
    channel_id: str
    found: bool
    title: str | None = None
    handle: str | None = None
    uploads: str | None = None
    uploads_ok: bool = False
    flags: list[str] = field(default_factory=list)

    @property
    def url(self) -> str:
        return f"https://www.youtube.com/channel/{self.channel_id}"


def _codes(xs) -> list[str]:
    return sorted({str(x) for x in (xs or []) if re.fullmatch(r"[A-Z]{2}", str(x))})


def check(yt: S.YouTube, samples: list[Sample]) -> tuple[list[VideoRow], dict[str, ChannelRow]]:
    ids = [s.video_id for s in samples]
    resp = yt.get("videos", {"part": "snippet,status,contentDetails", "id": ",".join(ids), "maxResults": 50})
    items = {it.get("id"): it for it in resp.get("items") or [] if isinstance(it, dict)}
    rows: list[VideoRow] = []
    for s in samples:
        it = items.get(s.video_id)
        if it is None:
            rows.append(VideoRow(s, False, flags=["missing: videos.list omitted it (deleted, private or wrong id)"]))
            continue
        v = F.video_from_api(it)
        r = VideoRow(s, True, title=v.title, channel_id=v.channel_id, channel_title=v.channel_title,
                     privacy=v.privacy, upload_status=v.upload_status, embeddable=v.embeddable,
                     region_blocked=_codes(v.region_blocked), region_allowed=_codes(v.region_allowed),
                     duration_s=v.duration_s, published_at=v.published_at.isoformat() if v.published_at else None)
        if not (v.channel_id and CHANNEL_ID.match(v.channel_id)):
            r.flags.append("no valid channel id in the answer")
            r.channel_id = None
        if v.privacy != "public":
            r.flags.append(f"not public ({clean(v.privacy, 20) or 'unknown'})")
        if v.upload_status not in (None, "processed"):
            r.flags.append(f"not processed ({clean(v.upload_status, 20)})")
        if v.embeddable is not True:
            r.flags.append("not embeddable: link only")
        if r.region_blocked or r.region_allowed:
            r.flags.append("region-limited")
        if s.expected_uploader and norm_name(s.expected_uploader) != norm_name(v.channel_title):
            r.flags.append("uploader differs from the expected one: check the channel id, not the name")
        if s.negative:
            r.flags.append("negative control: never individual film")
        rows.append(r)

    chans: dict[str, ChannelRow] = {}
    cids = sorted({r.channel_id for r in rows if r.channel_id})
    if cids:
        resp = yt.get("channels", {"part": "snippet,contentDetails", "id": ",".join(cids), "maxResults": 50})
        got = {it.get("id"): it for it in resp.get("items") or [] if isinstance(it, dict)}
        for cid in cids:
            it = got.get(cid)
            if it is None:
                chans[cid] = ChannelRow(cid, False, flags=["channels.list did not return it"])
                continue
            sn = it.get("snippet") or {}
            up = ((it.get("contentDetails") or {}).get("relatedPlaylists") or {}).get("uploads")
            c = ChannelRow(cid, True, title=sn.get("title"), handle=sn.get("customUrl"), uploads=up)
            c.uploads_ok = up == "UU" + cid[2:]
            if not up:
                c.flags.append("no uploads playlist")
            elif not c.uploads_ok:
                c.flags.append("uploads playlist is not UU+id")
            chans[cid] = c
    for r in rows:
        c = chans.get(r.channel_id or "")
        if c and c.found and c.title and r.channel_title and norm_name(c.title) != norm_name(r.channel_title):
            r.flags.append("the video's channel title and the channel's own differ")
    return rows, chans


@dataclass
class SourceProposal:
    ref: str
    label: str
    level: str
    verified_video: str
    enabled: bool = False
    notes: list[str] = field(default_factory=list)


def propose_sources(rows: list[VideoRow], chans: dict[str, ChannelRow]) -> list[SourceProposal]:
    """One disabled source per distinct uploader that a positive, returned sample belongs to."""
    out: list[SourceProposal] = []
    for cid, c in sorted(chans.items(), key=lambda kv: (clean(kv[1].title).lower(), kv[0])):
        mine = [r for r in rows if r.channel_id == cid and r.found and not r.sample.negative]
        if not mine or not c.found or not CHANNEL_ID.match(cid):
            continue
        levels = {r.sample.level for r in mine}
        level = levels.pop() if len(levels) == 1 else "both"
        ok = [r for r in mine if r.privacy == "public" and r.upload_status in (None, "processed")]
        ver = (ok or mine)[0].sample.video_id
        notes = []
        if any("uploader differs" in f for r in mine for f in r.flags):
            notes.append("expected uploader differs: check before enabling")
        if not c.uploads_ok:
            notes.append("uploads playlist not verified")
        out.append(SourceProposal(cid, clean(c.title, 80) or cid, level, ver, False, notes))
    return out


def sql_preview(props: list[SourceProposal]) -> str:
    """Re-runnable: a row already stored under the UC id, or a handle that resolved to it, is left alone."""
    if not props:
        return "-- nothing to propose"
    lines = ["-- film.source candidates, all disabled; re-running changes nothing",
             "begin;"]
    for p in props:
        assert CHANNEL_ID.match(p.ref) and VIDEO_ID.match(p.verified_video) and p.level in ("college", "nfl", "both")
        lines.append(
            "insert into film.source (ref, label, level, verified_video, enabled)\n"
            f"select '{p.ref}', {sql_str(p.label)}, '{p.level}', '{p.verified_video}', false\n"
            f" where not exists (select 1 from film.source where ref = '{p.ref}' or channel_id = '{p.ref}')\n"
            "on conflict (ref) do nothing;")
    lines.append("commit;")
    return "\n".join(lines)


def _yes(b: bool | None) -> str:
    return "yes" if b is True else ("no" if b is False else "unknown")


def report(rows: list[VideoRow], chans: dict[str, ChannelRow], props: list[SourceProposal], units: int) -> str:
    out = ["# Film provider check", "",
           f"{len(rows)} sample(s), {sum(r.found for r in rows)} returned, {len(chans)} channel(s); "
           f"{units} API unit(s). Labels are the uploaders' claims, not facts. Grouped by channel id.", ""]
    groups: dict[str | None, list[VideoRow]] = {}
    for r in rows:
        groups.setdefault(r.channel_id, []).append(r)
    for cid in sorted(groups, key=lambda k: (k is None, k or "")):
        rs = groups[cid]
        if cid is None:
            out += ["## Not returned or no channel", ""]
        else:
            c = chans.get(cid) or ChannelRow(cid, False)
            out += [f"## {md(c.title or rs[0].channel_title or cid)} · `{cid}`", "",
                    f"Channel: {c.url} · handle: {md(c.handle, 40) or '—'} · uploads playlist: "
                    f"{md(c.uploads, 40) or '—'} ({'verified' if c.uploads_ok else 'NOT verified'})"
                    + (" · flags: " + "; ".join(md(f) for f in c.flags) if c.flags else ""), ""]
        out += ["| video | expected uploader | level | sample | current title | uploader (reported) | privacy | "
                "processed | embeddable | regions | flags |",
                "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
        for r in rs:
            s = r.sample
            regions = ("blocked " + ",".join(r.region_blocked) if r.region_blocked else "") + \
                      (" allowed " + ",".join(r.region_allowed) if r.region_allowed else "")
            out.append("| " + " | ".join([
                f"[`{s.video_id}`]({r.watch})" + (" pilot" if s.pilot else "") + (" negative" if s.negative else ""),
                md(s.expected_uploader, 60) or "—", s.level, md(s.label, 80) or "—",
                md(r.title, 100) if r.found else "—", md(r.channel_title, 60) if r.found else "—",
                md(r.privacy, 20) or "—", md(r.upload_status, 20) or "—",
                _yes(r.embeddable) if r.found else "—", md(regions.strip(), 60) or "none",
                "; ".join(md(f) for f in r.flags) or "ok"]) + " |")
        out.append("")
    out += ["## Proposed film.source rows (disabled)", ""]
    if props:
        out += ["| ref (channel id) | label | level | verified_video | enabled | notes |",
                "| --- | --- | --- | --- | --- | --- |"]
        out += [f"| `{p.ref}` | {md(p.label, 80)} | {p.level} | `{p.verified_video}` | false | "
                f"{'; '.join(md(n) for n in p.notes) or '—'} |" for p in props]
    else:
        out.append("None.")
    out += ["", "Nothing is written by this check. To import (the owner, opt-in): "
            "`uv run python scripts/film_check.py import-sources --from film_check.json --dsn ... --apply`, "
            "or the SQL below.", "", "```sql", sql_preview(props), "```", ""]
    return "\n".join(out)


def result_json(rows: list[VideoRow], chans: dict[str, ChannelRow], props: list[SourceProposal], units: int) -> dict:
    return {
        "checked_at": F.now().isoformat(), "api_units": units,
        "videos": [{"video_id": r.sample.video_id, "level": r.sample.level, "pilot": r.sample.pilot,
                    "negative": r.sample.negative, "expected_uploader": r.sample.expected_uploader,
                    "label": r.sample.label, "found": r.found, "title": clean(r.title, 200) if r.found else None,
                    "channel_id": r.channel_id, "channel_title": clean(r.channel_title, 100) if r.found else None,
                    "privacy": r.privacy, "upload_status": r.upload_status, "embeddable": r.embeddable,
                    "region_blocked": r.region_blocked, "region_allowed": r.region_allowed,
                    "watch_url": r.watch, "flags": r.flags} for r in rows],
        "channels": [{"channel_id": c.channel_id, "found": c.found, "title": clean(c.title, 100) or None,
                      "handle": clean(c.handle, 40) or None, "uploads_playlist": c.uploads,
                      "uploads_verified": c.uploads_ok, "url": c.url, "flags": c.flags} for c in chans.values()],
        "proposed_sources": [{"ref": p.ref, "label": p.label, "level": p.level, "verified_video": p.verified_video,
                              "enabled": False, "notes": p.notes} for p in props],
    }


def cmd_check(a, key: str, red: Redactor, http=None, out=None) -> int:
    out = out or sys.stdout
    samples = load_manifest(Path(a.manifest))
    yt = S.YouTube(key, http=http, max_units=4)
    try:
        rows, chans = check(yt, samples)
    except S.ApiError as exc:
        print(f"film check: the API call failed: {red(exc)}", file=out)
        return 1
    props = propose_sources(rows, chans)
    text = red(report(rows, chans, props, yt.units))
    print(text, file=out)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as fh:
            fh.write(text + "\n")
    if a.json:
        Path(a.json).write_text(red(json.dumps(result_json(rows, chans, props, yt.units), indent=2)) + "\n")
    return 0


# ------------------------------------------------------------------------------------------------- import-sources

def _load_proposals(path: Path) -> list[SourceProposal]:
    """The check's JSON, re-validated: it is a file a person may have edited."""
    doc = json.loads(Path(path).read_text())
    out = []
    for p in doc.get("proposed_sources") or []:
        ref, lvl, ver = p.get("ref"), p.get("level"), p.get("verified_video")
        if not (isinstance(ref, str) and CHANNEL_ID.match(ref)):
            raise ValueError(f"proposed source: not a UC channel id: {clean(ref, 40)!r}")
        if lvl not in ("college", "nfl", "both"):
            raise ValueError(f"proposed source {ref}: bad level")
        if not (isinstance(ver, str) and VIDEO_ID.match(ver)):
            raise ValueError(f"proposed source {ref}: bad verified_video")
        out.append(SourceProposal(ref, clean(p.get("label"), 80) or ref, lvl, ver, False))
    return out


def import_sources(conn, props: list[SourceProposal], *, apply: bool, yt: S.YouTube | None = None,
                   log=print) -> dict:
    """Insert each proposal disabled unless the channel is already a source (its UC id as ref, or a resolved handle
    or playlist row whose channel_id is it). Existing rows are never updated."""
    stats = {"inserted": 0, "exists": 0, "would_insert": 0}
    unresolved = [r[0] for r in conn.execute(
        "select ref from film.source where channel_id is null and ref like '@%' order by ref").fetchall()]
    resolved: dict[str, str] = {}
    if unresolved and yt is not None:
        for ref in unresolved:
            try:
                cid, _ = yt.resolve(ref)
                if cid:
                    resolved[cid] = ref
            except S.ApiError as exc:
                log(f"film sources: could not resolve {ref}: {exc}")
    left = [r for r in unresolved if r not in resolved.values()]
    if left:
        log(f"film sources: {len(left)} handle source(s) not resolved to a channel id ({', '.join(left)}): a proposal "
            "may be one of them, so nothing is added until they are (set the key, or let the scan resolve them)")
        apply = False
    for p in props:
        row = conn.execute("select source_id, ref, enabled from film.source where ref = %s or channel_id = %s "
                           "order by source_id limit 1", (p.ref, p.ref)).fetchone()
        if row is None and p.ref in resolved:
            row = conn.execute("select source_id, ref, enabled from film.source where ref = %s",
                               (resolved[p.ref],)).fetchone()
        if row is not None:
            stats["exists"] += 1
            log(f"film sources: {p.ref} ({p.label}) is already source {row[0]} ({row[1]}, "
                f"{'enabled' if row[2] else 'disabled'}): left as it is")
            continue
        if not apply:
            stats["would_insert"] += 1
            log(f"film sources: would add {p.ref} ({p.label}, {p.level}, verified by {p.verified_video}) disabled")
            continue
        n = conn.execute("insert into film.source (ref, label, level, verified_video, enabled) "
                         "values (%s, %s, %s, %s, false) on conflict (ref) do nothing",
                         (p.ref, p.label, p.level, p.verified_video)).rowcount
        stats["inserted"] += n
        log(f"film sources: added {p.ref} ({p.label}, {p.level}) disabled" if n else
            f"film sources: {p.ref} appeared meanwhile: left as it is")
    if apply:
        conn.commit()
    else:
        conn.rollback()
    log(f"film sources: {stats['inserted']} added, {stats['would_insert']} would be added, {stats['exists']} "
        f"already there{'' if apply else ' (dry run: nothing written; --apply writes)'}")
    return stats


# ------------------------------------------------------------------------------------------------- import-pilot

CACHE_COLS = ["video_id", "source_id", "channel_id", "channel_title", "title", "description", "tags", "published_at",
              "duration_s", "privacy", "upload_status", "embeddable", "region_blocked", "region_allowed", "available",
              "checked_at", "expires_at"]


def put_cache(conn, videos: list[F.Video], checked) -> None:
    """film_scan's rule: one row per id, refreshed in place, expiring 30 days after the check; a source it was found on
    is kept (the pilot was found on none)."""
    sets = ", ".join(f"{c} = excluded.{c}" for c in CACHE_COLS if c not in ("video_id", "source_id"))
    stmt = (f"insert into film.video_cache ({', '.join(CACHE_COLS)}) values ({', '.join(['%s'] * len(CACHE_COLS))}) "
            f"on conflict (video_id) do update set {sets}")
    for v in videos:
        conn.execute(stmt, [v.video_id, None, v.channel_id, v.channel_title, v.title, v.description, v.tags,
                            v.published_at, v.duration_s, v.privacy, v.upload_status, v.embeddable, v.region_blocked,
                            v.region_allowed, v.available, checked, F.expiry(checked)])


def _has_column(conn, table: str, column: str) -> bool:
    return conn.execute("select 1 from information_schema.columns where table_schema = 'film' and table_name = %s "
                        "and column_name = %s", (table, column)).fetchone() is not None


@dataclass
class PilotPlan:
    sample: Sample
    video: F.Video
    key: tuple | None          # ('college', class_year, athlete_id) | ('nfl', gsis_id) | None
    why_not: str | None = None


def plan_pilot(conn, samples: list[Sample], videos: dict[str, F.Video]) -> list[PilotPlan]:
    out = []
    for s in samples:
        v = videos[s.video_id]
        plan = PilotPlan(s, v, None)
        if s.negative:
            plan.why_not = "negative control: never proposed"
        elif not v.available:
            plan.why_not = "not available on YouTube (deleted, private or not processed)"
        elif s.level == "college":
            if not s.athlete_id:
                plan.why_not = "no athlete id (manifest athlete_id or --athlete CLASS:ID)"
            else:
                q = "select class_year, athlete_id, hidden from prospects.board where athlete_id = %s"
                args: list = [s.athlete_id]
                if s.class_year is not None:
                    q += " and class_year = %s"
                    args.append(int(s.class_year))
                hits = conn.execute(q, args).fetchall()
                if len(hits) != 1:
                    plan.why_not = (f"athlete {s.athlete_id} is {'not on' if not hits else 'in more than one class of'} "
                                    "prospects.board" + ("" if not hits else ": give the class (CLASS:ID)"))
                elif hits[0][2]:
                    plan.why_not = f"athlete {s.athlete_id} is hidden on the board"
                else:
                    plan.key = ("college", hits[0][0], hits[0][1])
        else:
            if not s.gsis_id:
                plan.why_not = "no gsis_id (manifest gsis_id or --gsis)"
            else:
                plan.key = ("nfl", s.gsis_id)
        out.append(plan)
    return out


def write_proposals(conn, plans: list[PilotPlan]) -> int:
    n = 0
    for p in plans:
        if p.key is None:
            continue
        season, scope, coverage = F.hints(p.video.title)
        matched = clean(f"pilot manifest: {p.sample.label or p.sample.video_id}", 200)
        if p.key[0] == "college":
            _, cy, aid = p.key
            n += conn.execute(
                "insert into film.review (video_id, proposed_class_year, proposed_athlete_id, matched_on, hint_season, "
                "hint_scope, hint_coverage, class_year, athlete_id) values (%s, %s, %s, %s, %s, %s, %s, %s, %s) "
                "on conflict do nothing",
                (p.video.video_id, cy, aid, matched, season, scope, coverage, cy, aid)).rowcount
        else:
            n += conn.execute(
                "insert into film.review (video_id, proposed_gsis_id, matched_on, hint_season, hint_scope, "
                "hint_coverage, gsis_id) values (%s, %s, %s, %s, %s, %s, %s) on conflict do nothing",
                (p.video.video_id, p.key[1], matched, season, scope, coverage, p.key[1])).rowcount
    return n


def import_pilot(conn, yt: S.YouTube, samples: list[Sample], *, apply: bool, log=print) -> dict:
    if not samples:
        log("film pilot: nothing selected")
        return {"cached": 0, "proposed": 0, "skipped": 0}
    if any(s.level == "nfl" and s.gsis_id and not s.negative for s in samples) and \
            not _has_column(conn, "review", "proposed_gsis_id"):
        raise RuntimeError("film.review has no proposed_gsis_id column: apply the DY-8b scripts/hosted_film.sql first")
    vids = {v.video_id: v for v in yt.videos([s.video_id for s in samples])}
    plans = plan_pilot(conn, samples, vids)
    for p in plans:
        who = (f"{p.key[1]}/{p.key[2]}" if p.key and p.key[0] == "college" else (p.key[1] if p.key else ""))
        log(f"film pilot: {p.sample.video_id} {clean(p.video.title, 80)!r} → "
            + (f"pending proposal for {who} (hints: {F.hints(p.video.title)})" if p.key else f"skipped: {p.why_not}"))
    checked = F.now()
    put_cache(conn, [p.video for p in plans if not p.sample.negative], checked)
    n = write_proposals(conn, plans)
    stats = {"cached": sum(1 for p in plans if not p.sample.negative), "proposed": n,
             "skipped": sum(1 for p in plans if p.key is None)}
    if apply:
        conn.commit()
        log(f"film pilot: {stats['cached']} cached, {n} new pending proposal(s), {stats['skipped']} skipped; "
            f"{yt.units} API unit(s). Decide in film.inbox.")
    else:
        conn.rollback()
        log(f"film pilot: dry run: {stats['cached']} would be cached, {n} new pending proposal(s), "
            f"{stats['skipped']} skipped; nothing written (--apply writes)")
    return stats


def select_pilot(samples: list[Sample], videos: list[str], athlete: str | None, gsis: str | None,
                 level: str | None) -> list[Sample]:
    by_id = {s.video_id: s for s in samples}
    if videos:
        chosen = []
        for vid in videos:
            if not VIDEO_ID.match(vid):
                raise ValueError(f"not an 11-character video id: {clean(vid, 40)!r}")
            if vid in by_id:
                chosen.append(by_id[vid])
            elif level in LEVELS:
                chosen.append(Sample(video_id=vid, level=level, label=vid))
            else:
                raise ValueError(f"{vid} is not in the manifest: give --level college|nfl")
    else:
        chosen = [s for s in samples if s.pilot]
    out = []
    for s in chosen:
        s = Sample(**{**s.__dict__})
        if athlete and s.level == "college":
            m = re.fullmatch(r"(\d{4}):([A-Za-z0-9_-]{1,40})", athlete)
            if not m:
                raise ValueError("--athlete is CLASS:ID, e.g. 2027:1234567")
            s.class_year, s.athlete_id = int(m.group(1)), m.group(2)
        if gsis and s.level == "nfl":
            if not GSIS_ID.match(gsis):
                raise ValueError("--gsis is 00-nnnnnnn")
            s.gsis_id = gsis
        out.append(s)
    return out


# ------------------------------------------------------------------------------------------------- resolve-candidates

def candidates_report(res: list[S.Resolved], units: int) -> str:
    out = ["# Candidate NFL channels", "",
           f"{len(res)} candidate(s), {sum(r.status == 'resolved' for r in res)} resolved; {units} API unit(s). "
           "Identified by the uploader of each sample (channel id), never by a handle.", "",
           "| candidate | tier | channel id | uploads playlist | sample | status | notes |",
           "| --- | --- | --- | --- | --- | --- | --- |"]
    for r in res:
        status = ("resolved" + (f", source {r.source}" if r.source else "")) if r.status == "resolved" \
            else f"SKIPPED: {md(r.reason, 200)}"
        out.append(f"| {md(r.label, 60)} | {r.tier} | {f'`{r.channel_id}`' if r.channel_id else '—'} | "
                   f"{f'`{r.uploads}`' if r.uploads else '—'} | {f'`{r.verified_video}`' if r.verified_video else '—'} | "
                   f"{status} | {'; '.join(md(n) for n in r.notes or []) or '—'} |")
    return "\n".join(out) + "\n"


def cmd_resolve(a, key: str, red: Redactor, http=None, out=None) -> int:
    out = out or sys.stdout
    cands = S.candidate_channels(Path(a.manifest))
    yt = S.YouTube(key, http=http, max_units=4)
    try:
        res = S.resolve_candidates(yt, cands)
    except S.ApiError as exc:
        print(f"film check: the API call failed: {red(exc)}", file=out)
        return 1
    if a.apply:
        dsn = a.dsn or S.dsn_from_env()
        if not dsn:
            print("film check: --apply needs --dsn or LEAGUE_LAB_HOSTED_ADMIN_URL", file=sys.stderr)
            return 2
        import psycopg
        with psycopg.connect(dsn, connect_timeout=15, application_name="league-lab-film-check") as conn:
            n = S.register_candidates(conn, res)
            conn.commit()
        print(f"film check: {n} candidate source(s) added (enabled, priority {S.CANDIDATE_PRIORITY})", file=out)
    text = red(candidates_report(res, yt.units))
    print(text, file=out)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as fh:
            fh.write(text + "\n")
    if a.json:
        Path(a.json).write_text(red(json.dumps({"checked_at": F.now().isoformat(), "api_units": yt.units,
                                                 "candidates": [r.row() for r in res]}, indent=2)) + "\n")
    return 0


# ------------------------------------------------------------------------------------------------- main

def main(argv: list[str] | None = None, http=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check", help="read-only provider check (no database)")
    c.add_argument("--manifest", default=str(MANIFEST))
    c.add_argument("--json", default=None, help="also write the machine-readable result here")
    i = sub.add_parser("import-sources", help="add the proposed sources, disabled (owner, opt-in)")
    i.add_argument("--from", dest="src", required=True, help="the check's --json result")
    i.add_argument("--dsn", default=None)
    i.add_argument("--apply", action="store_true", help="write (default: dry run)")
    p = sub.add_parser("import-pilot", help="cache the pilot uploads and propose them, pending (owner, opt-in)")
    p.add_argument("--manifest", default=str(MANIFEST))
    p.add_argument("--dsn", default=None)
    p.add_argument("--video", action="append", default=[], help="a video id instead of the manifest's pilot ids")
    p.add_argument("--level", choices=LEVELS, default=None, help="the level of a --video not in the manifest")
    p.add_argument("--athlete", default=None, help="CLASS:ID on prospects.board for the college videos")
    p.add_argument("--gsis", default=None, help="the gsis_id for the NFL videos")
    p.add_argument("--apply", action="store_true", help="write (default: dry run)")
    r = sub.add_parser("resolve-candidates", help="identify the candidate NFL channels by their sample uploads")
    r.add_argument("--manifest", default=str(S.CANDIDATES_FILE))
    r.add_argument("--json", default=None, help="also write the resolved rows here")
    r.add_argument("--dsn", default=None)
    r.add_argument("--apply", action="store_true", help="register the confirmed channels (default: report only)")
    a = ap.parse_args(argv)

    key = os.environ.get(KEY_ENV) or None
    red = Redactor(key)
    if a.cmd in ("check", "resolve-candidates"):
        if not key:
            print(SKIPPED)
            return 2
        try:
            return (cmd_check if a.cmd == "check" else cmd_resolve)(a, key, red, http=http)
        except (ValueError, OSError) as exc:
            print(f"film check: {red(exc)}", file=sys.stderr)
            return 1

    dsn = a.dsn or S.dsn_from_env()
    if not dsn:
        print("film check: no connection string (--dsn or LEAGUE_LAB_HOSTED_ADMIN_URL)", file=sys.stderr)
        return 2
    import psycopg
    try:
        if a.cmd == "import-sources":
            props = _load_proposals(Path(a.src))
            yt = S.YouTube(key, http=http, max_units=20) if key else None
            with psycopg.connect(dsn, connect_timeout=15, application_name="league-lab-film-check") as conn:
                import_sources(conn, props, apply=a.apply, yt=yt, log=lambda m: print(red(m)))
            return 0
        if not key:
            print(SKIPPED)
            return 2
        chosen = select_pilot(load_manifest(Path(a.manifest)), a.video, a.athlete, a.gsis, a.level)
        yt = S.YouTube(key, http=http, max_units=4)
        with psycopg.connect(dsn, connect_timeout=15, application_name="league-lab-film-check") as conn:
            import_pilot(conn, yt, chosen, apply=a.apply, log=lambda m: print(red(m)))
        return 0
    except S.ApiError as exc:
        print(f"film check: the API call failed: {red(exc)}", file=sys.stderr)
        return 1
    except (ValueError, RuntimeError, OSError, psycopg.Error) as exc:
        print(f"film check: {red(type(exc).__name__)}: {red(clean(exc, 300))}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
