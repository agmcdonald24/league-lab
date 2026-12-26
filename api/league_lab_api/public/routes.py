"""SEO-1: the public layer's routes and the shell's ``respond``.

* ``GET /robots.txt``         host-aware: the canonical host gets the crawler policy (docs/SEO.md § "Crawler policy");
                              any other host (league-lab.onrender.com, a preview, localhost) ``Disallow: /``.
* ``GET /llms.txt``           a plain-text directory of the public pages (optional, supplemental; not an index signal).
* ``GET /<indexnow key>.txt`` the IndexNow key file (the key, nothing else).
* ``GET /api/public/page?path=``  the page's title, heading and body for the web app's in-app navigation to a page it
                              has no screen of its own for (research); 404 when no public page is there.
* ``GET /api/public/status``  the layer's own health: pages per family, sitemap size, switches; crawler counts for an operator (operators.py).

``respond(index, path, params, host, user_agent)`` is called by ``main.web`` for every non-file path.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Mapping
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse, PlainTextResponse, Response

from .. import operators
from . import config, crawlers, registry, render, spa
from .page import Page, PageNotFound

log = logging.getLogger("league_lab_api.public")

router = APIRouter()
SHELL_CACHE = "no-cache"
TEXT_CACHE = "public, max-age=3600"

# Search engines and user-directed fetchers: allowed. Model-training crawlers: disallowed unless the owner allows
# them (LEAGUE_LAB_AI_TRAINING=allow). Sources and dates: docs/SEO.md § "Crawler policy".
TRAINING_AGENTS = ("GPTBot", "ClaudeBot", "Google-Extended", "Applebot-Extended", "CCBot", "Bytespider",
                   "meta-externalagent")
PRIVATE_DISALLOW = ("/api/", "/account", "/watchlist", "/leagues", "/waivers", "/trades", "/team", "/league", "/ros",
                    "/recap", "/draft", "/blog/new", "/blog/edit/")


def robots_text(host: str | None) -> str:
    if not config.host_indexable(host):
        return ("# Not the canonical host of isuckatfantasy: nothing here is for search engines.\n"
                f"# The site lives at {config.origin()}/\nUser-agent: *\nDisallow: /\n")
    lines = ["# isuckatfantasy - crawler policy (docs/SEO.md, \"Crawler policy\").",
             "# Search engines and user-requested fetches may read every public page. Private screens and the API are",
             "# not pages; they are protected on the server, not by this file.",
             "User-agent: *", "Allow: /"]
    lines += [f"Disallow: {p}" for p in PRIVATE_DISALLOW]
    if not config.ai_training_allowed():
        lines += ["", "# Model-training crawlers: not permitted (the owner may change this: docs/OWNER_SETUP.md)."]
        for agent in TRAINING_AGENTS:
            lines += [f"User-agent: {agent}", "Disallow: /", ""]
    lines += ["", f"Sitemap: {config.url('/sitemap.xml')}", ""]
    return "\n".join(lines)


@router.get("/robots.txt", include_in_schema=False)
def robots(request: Request) -> PlainTextResponse:
    return PlainTextResponse(robots_text(request.headers.get("host")), headers={"Cache-Control": TEXT_CACHE})


@router.get("/llms.txt", include_in_schema=False)
def llms(request: Request) -> PlainTextResponse:
    lines = ["# isuckatfantasy", "",
             "> Fantasy football research: dynasty and rookie rankings, college prospects, NFL player statistics and "
             "original research on how rookies turn out. Every page names its source and the date of its data.", "",
             "## Sections", ""]
    for p, t in render.NAV:
        lines.append(f"- [{t}]({config.url(p)})")
    lines += ["", "## Pages", ""]
    for e in registry.entries():
        if e.indexable:
            lines.append(f"- {config.url(e.path)}")
    if not config.host_indexable(request.headers.get("host")):
        lines.insert(0, f"# This host is not canonical; see {config.url('/llms.txt')}")
    return PlainTextResponse("\n".join(lines) + "\n", headers={"Cache-Control": TEXT_CACHE})


CSV_NAME = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


@router.get("/data/{name}.csv", include_in_schema=False)
def data_csv(name: str) -> Response:
    """ISAF's own downloadable datasets (never a third party's numbers): ``prospects-<year>`` (prospect_pages) and the
    research aggregates (research_pages). 404 for anything else."""
    if not CSV_NAME.fullmatch(name or ""):
        raise HTTPException(status_code=404)
    text = None
    try:
        m = re.fullmatch(r"prospects-(\d{4})", name)
        if m:
            from . import prospect_pages
            text = prospect_pages.csv_text(int(m.group(1)))
        else:
            from . import research_pages
            text = research_pages.csv_text(name)
    except ImportError:
        text = None
    except Exception:  # noqa: BLE001
        log.exception("public: /data/%s.csv", name)
        text = None
    if not text:
        raise HTTPException(status_code=404)
    return Response(text, media_type="text/csv; charset=utf-8",
                    headers={"Cache-Control": "public, max-age=3600",
                             "Content-Disposition": f'inline; filename="{name}.csv"'})


def key_file(key: str) -> Response:
    if key != config.indexnow_key():
        raise HTTPException(status_code=404)
    return PlainTextResponse(config.indexnow_key(), headers={"Cache-Control": TEXT_CACHE})


def install(app) -> None:
    """The key file's route carries the key in its path, so it is added once the key is known (at startup)."""
    k = config.indexnow_key()
    app.add_api_route(f"/{k}.txt", lambda: key_file(k), methods=["GET"], include_in_schema=False)


def _page_json(page: Page, *, indexable: bool) -> dict:
    return {"path": page.path, "url": page.url, "title": page.title, "description": page.description, "h1": page.h1,
            "body": page.body, "updated": page.updated, "breadcrumbs": [{"name": n, "path": p} for n, p in page.breadcrumbs],
            "family": page.family, "indexable": indexable}


@router.get("/api/public/page", include_in_schema=False)
def public_page(path: str, request: Request) -> JSONResponse:
    try:
        page = registry.resolve(path, {})
    except PageNotFound:
        page = None
    if page is None:
        raise HTTPException(status_code=404, detail="no public page at that path")
    return JSONResponse(_page_json(page, indexable=page.indexable), headers={"Cache-Control": "public, max-age=300"})


@router.get("/api/public/status", include_in_schema=False)
def public_status(request: Request) -> JSONResponse:
    es = registry.entries()
    by_family: dict[str, dict[str, int]] = {}
    for e in es:
        f = by_family.setdefault(e.family, {"pages": 0, "indexable": 0})
        f["pages"] += 1
        f["indexable"] += int(e.indexable)
    from . import publish
    crawled = {"crawlers": crawlers.snapshot()} if operators.is_operator(request) else {}
    return JSONResponse({"origin": config.origin(), "indexing": config.indexing_on(),
                         "host_indexable": config.host_indexable(request.headers.get("host")),
                         "third_party": "index" if config.third_party_indexable() else "noindex",
                         "ai_training": "allow" if config.ai_training_allowed() else "disallow",
                         "families": by_family, "pages": len(es), "indexable": sum(e.indexable for e in es),
                         "published_records": len(publish.lastmods()), **crawled},
                        headers={"Cache-Control": "no-store"})


def respond(index: Path, path: str, params: Mapping[str, str], host: str | None,
            user_agent: str | None) -> tuple[str, int, dict[str, str]] | None:
    """The shell for ``path`` when a public page answers it (or 404s it); None = not a public page (the caller goes on
    with its own shells). Never raises."""
    crawlers.note(user_agent)
    try:
        page = registry.resolve(path, params)
        status = 200
    except PageNotFound:
        page, status = None, 404
    except Exception:  # noqa: BLE001
        log.exception("public: resolve(%s)", path)
        return None
    if page is None and status == 200:
        return None
    try:
        text = render.shell_text(index)
    except OSError:
        return None
    if page is None:                                    # the family's path, nothing there: 404 with the plain shell
        return noindex_shell(text), 404, {"Cache-Control": SHELL_CACHE, "X-Robots-Tag": "noindex"}
    league = bool(params.get("league"))
    indexable = page.indexable and config.host_indexable(host) and not league
    doc = render.document(text, page, indexable=indexable)
    if doc is None:
        return None
    headers = {"Cache-Control": SHELL_CACHE}
    if not indexable:
        headers["X-Robots-Tag"] = "noindex"
    return doc, 200, headers


CANONICAL_TAG = re.compile(r'\s*<link rel="canonical" href="[^"]*" />')
OG_URL_TAG = re.compile(r'(<meta property="og:url" content=")[^"]*(" />)')


def noindex_shell(text: str) -> str:
    """The shell for a page that is not for search engines (404, a league, a private screen): the robots meta, and no
    canonical (the default block's canonical is the home page, which a 404 must not claim)."""
    text = CANONICAL_TAG.sub("", text, count=1)
    if render.ROBOTS_NOINDEX in text or "</head>" not in text:
        return text
    return text.replace("</head>", f"  {render.ROBOTS_NOINDEX}\n  </head>", 1)


def default_shell(text: str, path: str) -> tuple[str, dict[str, str]]:
    """The plain shell for one of the web app's own screens that has no preview of its own. Before SEO-1 every such
    path carried the default block's canonical (the home page), telling search engines /trends or /about was a copy of
    the home page. Now: a public screen's canonical and og:url are its own path; a private screen is noindex, and so
    is a player with neither a public page nor a card (docs/SEO.md § 6: the screen opens, its HTML has nothing of his)."""
    from . import nfl_pages
    p = registry.normalize(path)
    if spa.private(p) or nfl_pages.unpublished_player(p):
        return noindex_shell(text), {"X-Robots-Tag": "noindex"}
    if p == "/":
        return text, {}
    u = config.url(p)
    text = CANONICAL_TAG.sub(f'\n    <link rel="canonical" href="{u}" />', text, count=1)
    text = OG_URL_TAG.sub(rf"\g<1>{u}\g<2>", text, count=1)
    return text, {}


def unknown(path: str) -> bool:
    """A path neither the web app nor a public family knows: the caller answers 404 (no soft 404s)."""
    return not spa.known(path)
