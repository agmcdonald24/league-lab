"""SEO-1: the home page's body for crawlers and readers without JavaScript.

``/`` keeps IN-1's head (title "isuckatfantasy", the link preview); this fills its empty ``<div id="app">`` with the site
links, one heading and a list of the public sections, so a crawler that starts at the home page reaches every family.
The text is fixed and says only what each section is (no numbers, so nothing goes stale). The web app clears ``#app``
when it mounts (``web/src/lib/ssr.ts``), as on every server-rendered page.
"""

from __future__ import annotations

from . import markup as M
from . import render
from .page import Page

SECTIONS: tuple[tuple[str, str, str], ...] = (
    ("/dynasty", "Dynasty rankings", "long-run player values for 1QB and superflex leagues, rookie draft picks"),
    ("/dynasty/rookie-rankings", "Dynasty rookie rankings", "the NFL rookie class, in the experts' consensus order"),
    ("/prospects", "College prospects", "the classes still in college, from their college production"),
    ("/nfl", "NFL player stats", "season leaderboards and player profiles, from nflverse"),
    ("/players", "All players", "every player with a profile page, by position"),
    ("/research", "Research", "how rookies turn out by draft capital and college production"),
    ("/rankings", "Weekly rankings", "this week's projections by position"),
    ("/matchups", "Matchups", "the defense and the cornerback each receiver faces this week"),
    ("/dfs", "Daily fantasy values", "projections in DraftKings and FanDuel scoring"),
    ("/trade-calc", "Trade calculator", "compare the two sides of a dynasty trade"),
    ("/blog", "Blog", "articles"),
)


def page() -> Page:
    items = [M.link(p, name) + M.esc(" — " + what) for p, name, what in SECTIONS]
    body = (M.p("isuckatfantasy is a fantasy football research site: dynasty and rookie rankings, college prospects, "
                "NFL player stats and studies, each with its source and method.")
            + M.section("Sections", M.ul(items), "sections"))
    return Page(path="/", family="home", title="isuckatfantasy", description="", h1="isuckatfantasy — fantasy football research",
                body=body, breadcrumbs=[], updated=None, indexable=True, in_sitemap=False)


def inject(text: str) -> str:
    """The home shell with the body inside ``#app``; the text as it is when the shell has no empty mount point."""
    if render.APP_OPEN not in text:
        return text
    return text.replace(render.APP_OPEN, '<div id="app">' + render.fragment(page()) + "</div>", 1)
