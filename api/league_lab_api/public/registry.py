"""SEO-1: the families of public pages, one interface.

A family is a module with two functions:

* ``resolve(path: str, params: Mapping[str, str]) -> Page | None`` — the page at this request path (an alias such as
  ``/rookies`` may resolve to a page whose canonical path differs), ``None`` when the path is not the family's, or
  ``raise PageNotFound`` when the path is the family's and nothing is there (the server answers 404).
* ``entries() -> list[Entry]`` — every page the family publishes now (eligibility applied), cheap: from the family's
  cached loader, no rendering.

Both read only the family's own cached data. ``registry`` catches anything a family raises (logs it and falls back to
the plain shell): a broken page never breaks the site.
"""

from __future__ import annotations

import importlib
import logging
import threading
import time
from collections.abc import Mapping
from dataclasses import dataclass

from .page import Page, PageNotFound

log = logging.getLogger("league_lab_api.public")

FAMILIES: tuple[str, ...] = ("research_pages", "dynasty_pages", "prospect_pages", "nfl_pages")
ENTRIES_TTL = 600.0


@dataclass(frozen=True)
class Entry:
    path: str                   # canonical path
    family: str
    updated: str | None = None  # ISO date the data last changed, if the family knows it
    indexable: bool = True


def _module(name: str):
    try:
        return importlib.import_module(f"{__package__}.{name}")
    except ModuleNotFoundError as exc:          # a family not written yet: absent, not an error
        if exc.name and exc.name.endswith(name):
            return None
        raise


def families() -> list:
    return [m for m in (_module(n) for n in FAMILIES) if m is not None]


def normalize(path: str) -> str:
    p = "/" + (path or "").strip("/")
    return p if p != "/" else "/"


def resolve(path: str, params: Mapping[str, str] | None = None) -> Page | None:
    """The page at ``path``, None (no family's), or raise ``PageNotFound``. A family's own error is logged → None."""
    p = normalize(path)
    for fam in families():
        try:
            got = fam.resolve(p, params or {})
        except PageNotFound:
            raise
        except Exception:  # noqa: BLE001 - a family's bug never breaks the page: the plain shell
            log.exception("public: %s.resolve(%s) failed", fam.__name__, p)
            continue
        if got is not None:
            return got
    return None


_lock = threading.Lock()
_entries: tuple[float, list[Entry]] | None = None


def entries(*, fresh: bool = False) -> list[Entry]:
    """Every published page of every family (deduplicated by path), cached ``ENTRIES_TTL`` seconds."""
    global _entries
    now = time.monotonic()
    with _lock:
        if not fresh and _entries is not None and now - _entries[0] < ENTRIES_TTL:
            return list(_entries[1])
    out: dict[str, Entry] = {}
    for fam in families():
        try:
            for e in fam.entries():
                out.setdefault(e.path, e)
        except Exception:  # noqa: BLE001
            log.exception("public: %s.entries() failed", fam.__name__)
    got = sorted(out.values(), key=lambda e: e.path)
    with _lock:
        _entries = (now, got)
    return list(got)


def reset() -> None:
    global _entries
    with _lock:
        _entries = None
