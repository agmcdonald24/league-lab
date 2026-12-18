"""SEO-1: the publication record (Neon ``publish.pages``), read side. The nightly writes it
(``scripts/publish_pages.py``); the server reads each page's ``last_modified`` for the sitemap's ``lastmod``.

``lastmods()`` is cached ten minutes and answers ``{}`` on any failure (no table yet, no database): the sitemap then
carries the data's own dates (``Entry.updated``) or none — never the time of a request.
"""

from __future__ import annotations

import logging
import threading
import time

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
