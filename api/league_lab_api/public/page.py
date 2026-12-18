"""SEO-1: one public page — what the server renders, the sitemap lists and the nightly hashes.

``Page.body`` is trusted HTML: a family builds it only through ``markup`` (every value escaped there). The content hash
covers what a reader sees (head, body, structured data, indexability) and nothing about the request or the clock, so
the same data always hashes the same: the nightly's change detection and the sitemap's ``lastmod`` rest on it.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Any

from . import config

# The app's links say "/home" (on "/" a remembered league opens its week instead); search engines get the canonical.
CANONICAL_ALIAS = {"/home": "/"}


class PageNotFound(Exception):  # noqa: N818 - the family owns the path, and there is nothing at it: 404
    """A family's path with nothing behind it (an unknown player, a class with no board): the server answers 404."""


@dataclass
class Page:
    path: str                                   # the canonical path ("/dynasty/rankings/superflex"), never a query
    family: str                                 # "dynasty", "prospects", "nfl", "research", "core"
    title: str                                  # "<what> | isuckatfantasy" — unique per page
    description: str                            # one or two sentences from the page's own numbers
    h1: str
    body: str                                   # trusted HTML, from ``markup`` only
    breadcrumbs: list[tuple[str, str]] = field(default_factory=list)    # [(name, path)], home first, this page last
    jsonld: list[dict[str, Any]] = field(default_factory=list)          # schema.org objects (``@context`` added here)
    updated: str | None = None                  # ISO date the data itself last changed (the source's own date)
    indexable: bool = True                      # False: rendered for visitors, ``noindex`` and kept out of the sitemap
    og_type: str = "website"
    in_sitemap: bool = True                     # an alias or a thin hub can be indexable and still stay out
    image: str | None = None

    @property
    def url(self) -> str:
        return config.url(self.path)

    def structured(self) -> list[dict[str, Any]]:
        """The JSON-LD blocks with ``@context``, plus the breadcrumb list when there is more than one crumb."""
        out = [{"@context": "https://schema.org", **d} for d in self.jsonld]
        if len(self.breadcrumbs) > 1:
            out.append({"@context": "https://schema.org", "@type": "BreadcrumbList",
                        "itemListElement": [{"@type": "ListItem", "position": i, "name": n, "item": config.url(CANONICAL_ALIAS.get(p, p))}
                                            for i, (n, p) in enumerate(self.breadcrumbs, 1)]})
        return out

    def content_hash(self) -> str:
        blob = json.dumps({"t": self.title, "d": self.description, "h": self.h1, "b": self.body,
                           "j": self.jsonld, "c": self.breadcrumbs, "i": self.indexable, "p": self.path},
                          sort_keys=True, ensure_ascii=False, default=str)
        return hashlib.sha256(blob.encode("utf-8")).hexdigest()
