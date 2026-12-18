"""SEO-1: the publication record (Neon ``publish.pages``, ``scripts/hosted_publish.sql``).

Read side (the server): ``lastmods()`` — each live page's ``last_modified`` for the sitemap's ``lastmod``, cached ten
minutes, ``{}`` on any failure (no table yet, no database): the sitemap then carries the data's own dates
(``Entry.updated``) or none — never the time of a request.

Write side (the nightly, ``scripts/publish_pages.py``, as the database owner — the one writer): ``run(conn, mode, now)``
renders every page every family publishes (``registry.entries(fresh=True)`` + ``registry.resolve``), hashes it
(``Page.content_hash``) and compares with the record (``diff``, pure):

* a new path → inserted (first_published = last_modified = now); a retired path that is back → live again, modified now
* a changed hash → last_modified = now;  the same hash → last_seen only
* a live path no family publishes any more → retired_at = now — **held** (not retired) when its family produced no
  page at all this run (its loader failed), when it failed to render, or when more than half of a family's live pages
  (and more than ``MASS_RETIRE_MIN``) would go at once (``allow_mass_retire`` overrides)

The page records are written in one transaction. Then, after the commit, the added, changed and retired URLs go to
IndexNow (``public/indexnow.py``; never fatal). A page that is not eligible (noindex, or out of the sitemap) is
recorded but never submitted as new; one that turns noindex, or leaves, is submitted so engines recrawl it. URLs a run
could not hand over (mode off/dry, the preflight found the key file or the pages not deployed yet, or IndexNow failed) are kept as the run's ``notes.pending`` and the next run sends
them. Run twice on the same data: the second run changes no record but ``last_seen`` and submits nothing.
"""

from __future__ import annotations

import json
import logging
import threading
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

log = logging.getLogger("league_lab_api.public.publish")

LASTMOD_SQL = "select path, last_modified from publish.pages where retired_at is null"
TTL = 600.0
_lock = threading.Lock()
_held: tuple[float, dict[str, str]] | None = None


def lastmods() -> dict[str, str]:
    global _held
    now = time.monotonic()
    with _lock:
        if _held is not None and now - _held[0] < TTL:
            return _held[1]
    out: dict[str, str] = {}
    try:
        from .. import db
        df = db.query(LASTMOD_SQL)
        for r in df.to_dict("records"):
            v = r.get("last_modified")
            if v is not None:
                out[str(r["path"])] = v.date().isoformat() if hasattr(v, "date") else str(v)[:10]
    except Exception as exc:  # noqa: BLE001 - no record: the data's own dates
        log.info("publish: no publication record (%s)", type(exc).__name__)
    with _lock:
        _held = (now, out)
    return out


def reset() -> None:
    global _held
    with _lock:
        _held = None


# ---- write side ------------------------------------------------------------------------------------------------------

MASS_RETIRE_MIN = 25          # a family may lose up to this many pages in one run whatever its size
MASS_RETIRE_SHARE = 0.5       # ... and more only while that is at most half its live pages
PENDING_CAP = 10_000          # paths kept for the next run when a run could not hand them to IndexNow


@dataclass
class Plan:
    """What one run does to the record (paths), and which paths it tells IndexNow about."""
    now: datetime | None = None
    added: list[str] = field(default_factory=list)       # never seen
    returned: list[str] = field(default_factory=list)    # retired before, published again
    changed: list[str] = field(default_factory=list)
    unchanged: list[str] = field(default_factory=list)
    retired: list[str] = field(default_factory=list)     # live before, gone now (newly retired)
    held: list[str] = field(default_factory=list)        # live before, gone now, kept live on purpose (``keep``)
    submit: list[str] = field(default_factory=list)      # paths for IndexNow, sorted

    def counts(self) -> dict[str, int]:
        return {"added": len(self.added) + len(self.returned), "changed": len(self.changed),
                "retired": len(self.retired), "unchanged": len(self.unchanged), "held": len(self.held),
                "submit": len(self.submit)}


def _prev(v) -> tuple[str, bool, bool]:
    """previous value: (hash, retired) or (hash, retired, indexable) → (hash, retired, indexable)."""
    h, retired, *rest = v
    return str(h), bool(retired), bool(rest[0]) if rest else True


def diff(previous: Mapping[str, tuple], current: Mapping[str, tuple[str, bool]], now: datetime | None = None, *,
         keep: set[str] | frozenset[str] = frozenset()) -> Plan:
    """Pure. ``previous``: path → (hash, retired[, indexable]) from the record; ``current``: path → (hash, eligible)
    from this run's pages; ``keep``: live paths absent from ``current`` that must not be retired this run.

    Submitted: added/returned paths that are eligible; changed paths eligible now or before (a page that turns noindex
    is recrawled and dropped); newly retired paths that were eligible."""
    plan = Plan(now=now)
    submit: set[str] = set()
    for path in sorted(current):
        h, ok = current[path][0], bool(current[path][1])
        if path not in previous:
            plan.added.append(path)
            if ok:
                submit.add(path)
            continue
        ph, retired, pok = _prev(previous[path])
        if retired:
            plan.returned.append(path)
            if ok:
                submit.add(path)
        elif ph != h:
            plan.changed.append(path)
            if ok or pok:
                submit.add(path)
        else:
            plan.unchanged.append(path)
    for path in sorted(previous):
        if path in current:
            continue
        _, retired, pok = _prev(previous[path])
        if retired:
            continue
        if path in keep:
            plan.held.append(path)
            continue
        plan.retired.append(path)
        if pok:
            submit.add(path)
    plan.submit = sorted(submit)
    return plan


def retire_guard(previous: Mapping[str, tuple[str, bool]], current_families: Mapping[str, str], *,
                 failed: set[str] | frozenset[str] = frozenset(), allow_mass_retire: bool = False,
                 ) -> tuple[set[str], list[str]]:
    """Pure. ``previous``: path → (family, retired); ``current_families``: path → family for this run's pages;
    ``failed``: paths a family listed but that did not render. → (live paths to keep, reasons)."""
    keep: set[str] = set(p for p in failed if p in previous and not previous[p][1])
    reasons: list[str] = []
    live: dict[str, list[str]] = {}
    for path, (fam, retired) in previous.items():
        if not retired:
            live.setdefault(fam, []).append(path)
    present = set(current_families.values())
    for fam, paths in sorted(live.items()):
        gone = [p for p in paths if p not in current_families and p not in keep]
        if not gone:
            continue
        if fam not in present:
            keep.update(gone)
            reasons.append(f"{fam}: no page this run (its data did not load?) - {len(gone)} kept live")
        elif not allow_mass_retire and len(gone) > max(MASS_RETIRE_MIN, MASS_RETIRE_SHARE * len(paths)):
            keep.update(gone)
            reasons.append(f"{fam}: {len(gone)} of {len(paths)} live pages would retire at once - kept live "
                           "(--allow-mass-retire to let them go)")
    if failed:
        reasons.append(f"{len(failed)} listed page(s) did not render - kept as they were")
    return keep, reasons


@dataclass
class Built:
    path: str
    family: str
    hash: str
    title: str
    eligible: bool                  # indexable, in the sitemap: may be submitted as new


def build_pages(*, log_every: int = 500) -> tuple[dict[str, Built], set[str], list[str]]:
    """Render every published page. → (canonical path → Built, paths that failed to render, notes)."""
    from . import registry
    from .page import PageNotFound
    registry.reset()
    out: dict[str, Built] = {}
    failed: set[str] = set()
    notes: list[str] = []
    es = registry.entries(fresh=True)
    t0 = time.monotonic()
    for i, e in enumerate(es, 1):
        try:
            page = registry.resolve(e.path, {})
        except PageNotFound:
            page = None
        except Exception:  # noqa: BLE001 - registry.resolve already logs a family's own error
            page = None
        if page is None:
            failed.add(e.path)
            continue
        path = registry.normalize(page.path)
        if path != e.path and len(notes) < 20:
            notes.append(f"{e.path} resolves to canonical {path}")
        if path in out:
            continue
        out[path] = Built(path=path, family=e.family or page.family, hash=page.content_hash(),
                          title=page.title, eligible=bool(e.indexable and page.indexable and page.in_sitemap))
        if log_every and i % log_every == 0:
            log.info("publish: rendered %d of %d pages (%.0f s)", i, len(es), time.monotonic() - t0)
    return out, failed, notes


PREV_SQL = "select path, family, content_hash, retired_at is not null as retired, indexable from publish.pages"
PENDING_SQL = ("select notes -> 'pending' from publish.runs where notes ? 'pending' "
               "order by started_at desc, id desc limit 1")


@dataclass
class RunResult:
    run_id: int | None
    mode: str
    pages_seen: int
    counts: dict[str, int]
    indexnow: dict[str, Any]
    notes: dict[str, Any]
    seconds: float

    def summary(self) -> str:
        c = self.counts
        return (f"publish: run {self.run_id}, {self.pages_seen} pages seen - {c.get('added', 0)} added, "
                f"{c.get('changed', 0)} changed, {c.get('retired', 0)} retired, {c.get('unchanged', 0)} unchanged, "
                f"{c.get('held', 0)} held; IndexNow {self.mode}: {self.indexnow.get('status')} "
                f"({self.indexnow.get('submitted', 0)} of {self.indexnow.get('urls', 0)} URLs accepted); "
                f"{self.seconds:.1f} s")


def run(conn, *, mode: str | None = None, now: datetime | None = None, post=None,
        sleep: Callable[[float], None] = time.sleep, allow_mass_retire: bool = False, resubmit_all: bool = False,
        preflight: bool = True, get=None, pages: tuple[dict[str, Built], set[str], list[str]] | None = None) -> RunResult:
    """One publication run on ``conn`` (a psycopg connection as the owner of schema ``publish``). The page records in
    one transaction; IndexNow after the commit (never fatal); the run's outcome in a second short transaction.
    ``pages`` (tests) replaces ``build_pages()``. ``preflight``: before sending, the key file and a few of the live URLs
    must answer from the site (``indexnow.preflight``; ``get`` injectable) — else the URLs wait for the next run."""
    from . import config, indexnow
    t0 = time.monotonic()
    now = now or datetime.now(UTC)
    mode = (mode or config.indexnow_mode()).lower()
    if mode not in ("off", "dry", "on"):
        mode = "off"
    effective = mode if config.indexing_on() else "off"
    built, failed, build_notes = pages if pages is not None else build_pages()

    with conn.cursor() as cur:
        cur.execute(PREV_SQL)
        rows = cur.fetchall()
        cur.execute(PENDING_SQL)
        got = cur.fetchone()
    conn.rollback()                                       # end the read; the write below is its own transaction
    prev = {r[0]: (r[2], bool(r[3]), bool(r[4])) for r in rows}
    prev_fam = {r[0]: (r[1], bool(r[3])) for r in rows}
    carried = [p for p in (got[0] if got and isinstance(got[0], list) else []) if isinstance(p, str)]

    keep, guard_notes = retire_guard(prev_fam, {p: b.family for p, b in built.items()}, failed=failed,
                                     allow_mass_retire=allow_mass_retire)
    plan = diff(prev, {p: (b.hash, b.eligible) for p, b in built.items()}, now, keep=keep)
    submit_paths = set(plan.submit) | set(carried)
    if resubmit_all:
        submit_paths |= {p for p, b in built.items() if b.eligible}
    submit_paths = sorted(submit_paths)

    notes: dict[str, Any] = {"guard": guard_notes, "build": build_notes, "failed": sorted(failed)[:50],
                             "carried": len(carried), "indexing": config.indexing_on(),
                             "origin": config.origin(), "held": plan.held[:50]}
    if effective != mode:
        notes["indexnow_off_because"] = "LEAGUE_LAB_INDEXING=off"

    with conn.transaction():
        with conn.cursor() as cur:
            cur.execute("insert into publish.runs (started_at, mode, pages_seen) values (%s, %s, %s) returning id",
                        (now, effective, len(built)))
            run_id = cur.fetchone()[0]
            if plan.added:
                cur.executemany(
                    "insert into publish.pages (path, family, content_hash, title, indexable, first_published, "
                    "last_modified, last_seen) values (%s, %s, %s, %s, %s, %s, %s, %s)",
                    [(p, built[p].family, built[p].hash, built[p].title, built[p].eligible, now, now, now)
                     for p in plan.added])
            mod = plan.returned + plan.changed
            if mod:
                cur.executemany(
                    "update publish.pages set family = %s, content_hash = %s, title = %s, indexable = %s, "
                    "last_modified = %s, last_seen = %s, retired_at = null where path = %s",
                    [(built[p].family, built[p].hash, built[p].title, built[p].eligible, now, now, p) for p in mod])
            if plan.unchanged:
                cur.execute("update publish.pages set last_seen = %s where path = any(%s)", (now, plan.unchanged))
            if plan.retired:
                cur.execute("update publish.pages set retired_at = %s where path = any(%s) and retired_at is null",
                            (now, plan.retired))

    live_urls = [config.url(p) for p in submit_paths if p in built]          # retired paths answer 404 by design
    key = config.indexnow_key()

    def check(_urls: list[str]) -> tuple[bool, str]:
        return indexnow.preflight(key, config.url(f"/{key}.txt"), live_urls, get=get)

    res = indexnow.submit([config.url(p) for p in submit_paths], mode=effective, post=post, sleep=sleep,
                          check=check if preflight else None)
    # what was not handed over waits for the next run (off / dry / a failed batch)
    if effective == "on" and res.urls:
        sent_ok = set()
        for a in res.attempts:
            if a.status in indexnow.OK:
                lo = a.batch * indexnow.MAX_URLS
                sent_ok.update(res.urls[lo:lo + a.url_count])
        pending = [p for p in submit_paths if config.url(p) not in sent_ok]
    elif effective == "on":
        pending = []
    else:
        pending = submit_paths
    if len(pending) > PENDING_CAP:
        notes["pending_overflow"] = len(pending) - PENDING_CAP
        pending = pending[:PENDING_CAP]
    info = res.as_dict()
    notes["indexnow"] = {k: v for k, v in info.items() if k != "attempts"}

    with conn.transaction():
        with conn.cursor() as cur:
            if res.attempts:
                cur.executemany(
                    "insert into publish.indexnow_log (run_id, url_count, http_status, attempt, response_excerpt) "
                    "values (%s, %s, %s, %s, %s)",
                    [(run_id, a.url_count, a.status, a.attempt, a.excerpt[:500]) for a in res.attempts])
            cur.execute("update publish.runs set notes = notes - 'pending' where id <> %s and notes ? 'pending'",
                        (run_id,))
            c = plan.counts()
            cur.execute(
                "update publish.runs set finished_at = %s, added = %s, changed = %s, retired = %s, unchanged = %s, "
                "indexnow_status = %s, notes = %s::jsonb where id = %s",
                (datetime.now(UTC), c["added"], c["changed"], c["retired"], c["unchanged"], res.status,
                 json.dumps({**notes, **({"pending": pending} if pending else {})}, default=str), run_id))
    reset()
    return RunResult(run_id=run_id, mode=effective, pages_seen=len(built), counts=plan.counts(), indexnow=info,
                     notes={**notes, "pending": len(pending)}, seconds=time.monotonic() - t0)
