"""SEO-1: a ``Page`` into the web app's shell.

The head's block between ``<!-- ll:seo -->`` and ``<!-- /ll:seo -->`` becomes the page's own (``blog.seo_tags``: title,
description, canonical, Open Graph, Twitter), plus the robots meta, the verification tokens and the JSON-LD. The body's
``<div id="app"></div>`` gets the page's HTML inside it — what a crawler, a reader without JavaScript and the first
paint all see. The web app clears ``#app`` when it mounts (``web/src/main.ts``) and shows the same numbers in its own
screens, so visitors and crawlers get the same content. The inline script in the head is untouched, so the CSP's hash
still matches; JSON-LD is a data block, which no browser executes (the CSP does not apply to it).
"""

from __future__ import annotations

import json
from pathlib import Path

from .. import blog
from . import config
from .markup import attr, breadcrumbs, esc, link
from .page import Page

APP_OPEN = '<div id="app"></div>'
ROBOTS_NOINDEX = '<meta name="robots" content="noindex, follow" />'

# The site-wide links every public page carries: the crawlable map of the public site (no page is an orphan).
NAV: tuple[tuple[str, str], ...] = (
    ("/home", "Home"),
    ("/rankings", "Weekly rankings"),
    ("/dynasty", "Dynasty"),
    ("/dynasty/rankings/superflex", "Superflex rankings"),
    ("/dynasty/rankings/1qb", "1QB rankings"),
    ("/dynasty/rookie-rankings", "Rookie rankings"),
    ("/prospects", "Prospects"),
    ("/nfl", "NFL player stats"),
    ("/players", "All players"),
    ("/matchups", "Matchups"),
    ("/research", "Research"),
    ("/trade-calc", "Trade calculator"),
    ("/blog", "Blog"),
)

# Scoped to .ssr, on the app's own tokens (web/src/app.css), so the first paint wears the brand; unsafe-inline styles
# are already allowed by the CSP (security.py).
STYLE = """<style>
.ssr{font-family:var(--font-sans,system-ui,sans-serif);color:var(--ll-ink,#111);background:var(--ll-page,#fff);max-width:1100px;margin:0 auto;padding:16px 16px 48px;line-height:1.5}
.ssr a{color:var(--ll-accent,#1d4ed8)}
.ssr .top{display:flex;flex-wrap:wrap;gap:4px 14px;font-size:.875rem;padding-bottom:10px;border-bottom:1px solid var(--ll-line,#ddd);margin-bottom:12px}
.ssr .top strong{margin-right:8px}
.ssr h1{font-family:var(--font-display,inherit);font-size:1.75rem;line-height:1.2;margin:.4em 0}
.ssr h2{font-size:1.2rem;margin:1.4em 0 .4em}
.ssr .crumbs ol{list-style:none;display:flex;flex-wrap:wrap;gap:6px;padding:0;margin:0;font-size:.8rem;color:var(--ll-ink-2,#555)}
.ssr .crumbs li+li:before{content:"›";margin-right:6px}
.ssr .meta,.ssr .src{font-size:.85rem;color:var(--ll-ink-2,#555)}
.ssr .tw{overflow-x:auto;-webkit-overflow-scrolling:touch;background:linear-gradient(to left,var(--ll-page,#fff) 30%,transparent) right/2.5rem 100% no-repeat local,linear-gradient(to left,rgba(100,116,139,.45),transparent) right/.75rem 100% no-repeat scroll}
.ssr table{border-collapse:collapse;width:100%;font-size:.875rem;margin:.5em 0 1em}
.ssr caption{text-align:left;font-weight:600;padding:4px 0}
.ssr caption span{display:inline-block;position:sticky;left:0;max-width:calc(100vw - 2.5rem)}
.ssr th,.ssr td{padding:5px 8px;border-bottom:1px solid var(--ll-line,#e5e5e5);text-align:left;white-space:nowrap}
.ssr tbody th,.ssr .rh{position:sticky;left:0;z-index:1;background:var(--ll-page,#fff)}
.ssr thead th{font-size:.75rem;text-transform:uppercase;letter-spacing:.04em;color:var(--ll-ink-2,#555);white-space:normal;vertical-align:bottom}
@media (max-width:640px){.ssr tbody th,.ssr .rh{max-width:9rem;white-space:normal}}
.ssr main ul{list-style:disc;padding-left:1.4em;margin:.4em 0}
.ssr main ol{list-style:decimal;padding-left:1.4em}
.ssr main li{margin:.2em 0}
.ssr p{margin:.5em 0}
.ssr .num{text-align:right;font-variant-numeric:tabular-nums}
.ssr .na{color:var(--ll-ink-3,#999)}
.ssr dl.facts{display:grid;grid-template-columns:fit-content(55%) 1fr;gap:4px 16px}
.ssr dt{color:var(--ll-ink-2,#555)}
.ssr dd{margin:0}
.ssr footer{margin-top:32px;padding-top:12px;border-top:1px solid var(--ll-line,#ddd);font-size:.8rem;color:var(--ll-ink-2,#555)}
</style>"""


def _jsonld(obj: dict) -> str:
    """One JSON-LD block, safe inside <script>: '<' is escaped so no '</script>' or '<!--' can appear."""
    text = json.dumps(obj, ensure_ascii=False, separators=(",", ":"), default=str).replace("<", "\\u003c")
    return f'<script type="application/ld+json">{text}</script>'


def head_tags(page: Page, *, indexable: bool) -> str:
    pv = {"title": page.title, "description": page.description, "url": page.url,
          "image": page.image or blog.DEFAULT_IMAGE, "type": page.og_type, "status": 200}
    tags = [blog.seo_tags(pv)]
    if not indexable:
        tags.append(ROBOTS_NOINDEX)
    for name, token in config.verification_tokens().items():
        tags.append(f'<meta name="{attr(name)}" content="{attr(token)}" />')
    tags += [_jsonld(d) for d in page.structured()]
    return "\n    ".join(tags)


def fragment(page: Page) -> str:
    """The page's server-rendered body: the site links, the breadcrumb, the heading, the freshness line, the content."""
    nav = ('<nav class="top" aria-label="Site"><strong>' + link("/home", config_app_name()) + "</strong>"
           + "".join(link(p, t) for p, t in NAV) + "</nav>")
    updated = (f'<p class="meta">Data as of <time datetime="{attr(page.updated)}">{esc(page.updated)}</time>.</p>'
               if page.updated else "")
    foot = ("<footer>" + esc(config_app_name()) + " — fantasy football research. "
            + link("/about", "How the numbers are made") + " · " + link("/research", "Research")
            + " · " + link("/blog", "Blog") + "</footer>")
    return (f'<div class="ssr" data-ssr="{attr(page.family)}">{STYLE}{nav}{breadcrumbs(page.breadcrumbs)}'
            f"<main><h1>{esc(page.h1)}</h1>{updated}{page.body}</main>{foot}</div>")


def config_app_name() -> str:
    return blog.APP_NAME


def document(index_text: str, page: Page, *, indexable: bool) -> str | None:
    """The shell with the page in it; None when the shell has no ``ll:seo`` markers or no app mount point."""
    i, j = index_text.find(blog.SEO_START), index_text.find(blog.SEO_END)
    k = index_text.find(APP_OPEN)
    if i < 0 or j < i or k < 0:
        return None
    text = index_text[: i + len(blog.SEO_START)] + "\n    " + head_tags(page, indexable=indexable) + "\n    " + index_text[j:]
    return text.replace(APP_OPEN, '<div id="app">' + fragment(page) + "</div>", 1)


def shell_text(index_html: Path) -> str:
    from ..player_share import _index_text
    return _index_text(index_html)
