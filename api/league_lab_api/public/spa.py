"""SEO-1: the web app's own paths (web/src/lib/router.svelte.ts). A path that is none of these, and no public page,
answers 404 with the shell (the web app still starts and says what it says) instead of a soft 200.

``api/tests/test_seo_core.py`` reads the router's ``NAMED`` table and fails when a path is added there but not here.
"""

from __future__ import annotations

import re

NAMED = frozenset({
    "/", "/leagues", "/ros", "/about", "/record", "/trends", "/matchups", "/trenches", "/players", "/receivers", "/compare",
    "/waivers", "/trades", "/team", "/league", "/trade-calc", "/account", "/watchlist", "/dfs", "/home", "/blog",
    "/rankings", "/draft", "/dynasty", "/rookies", "/prospects", "/recap", "/film",
})
PATTERNS = (
    re.compile(r"^/player/[^/]+$"),
    re.compile(r"^/blog/[a-z0-9-]{1,80}$"),
    re.compile(r"^/blog/edit/[0-9a-f-]{36}$"),
)
# The public families' path shapes (their own resolve decides 200 or 404; these only keep the shell at 200 when a
# family cannot answer right now, e.g. the database is waking)
PUBLIC_PREFIXES = ("/dynasty/", "/prospects/", "/nfl", "/research")
# Private screens: never indexed, whatever the host (they hold a manager's own data once signed in)
PRIVATE = frozenset({"/account", "/watchlist", "/leagues", "/waivers", "/trades", "/team", "/league", "/ros",
                     "/recap", "/draft", "/blog/new"})
PRIVATE_PREFIXES = ("/blog/edit/",)


def known(path: str) -> bool:
    p = "/" + path.strip("/") if path.strip("/") else "/"
    return p in NAMED or any(r.fullmatch(p) for r in PATTERNS) or p.startswith(PUBLIC_PREFIXES)


def private(path: str) -> bool:
    p = "/" + path.strip("/") if path.strip("/") else "/"
    return p in PRIVATE or p.startswith(PRIVATE_PREFIXES)
