"""The public tools' bodies (/players, /matchups, /trade-calc, /dfs, /about) for crawlers and readers without JavaScript,
as ``home.py`` does for "/".

The head (title, preview, canonical) stays ``blog.PAGES``'s; this fills the shell's empty ``<div id="app">``. Before it
these pages carried a title and no words at all, which a search engine reads as an empty page. The words are fixed and say
only what each screen does; ``/players`` also lists every player with a published profile (``nfl_pages.directory``: the
pages' own held data), so no profile in the sitemap is without a link. The web app clears ``#app`` when it mounts.
"""

from __future__ import annotations

from collections.abc import Sequence

from .. import blog
from . import markup as M
from . import nfl_pages
from .page import Page

# path → (what the screen has, where to go next)
TOOLS: dict[str, tuple[Sequence[str], Sequence[tuple[str, str]]]] = {
    "/players": ((
        "Stats are shown for the season or a recent window of weeks, in PPR, Half PPR or Standard scoring.",
        "Open a player for his season-by-season line, his usage and, in the season, this week's projection with its range.",
    ), (("/nfl", "Season leaderboards by position"), ("/rankings", "Weekly rankings"), ("/matchups", "This week's matchups"))),
    "/matchups": ((
        "The defense: how it has done against each position, compared with the rest of the league.",
        "The cornerback: who a receiver is likely to face, and how certain that is. Teams do not announce coverage, so it is "
        "an estimate.",
        "In the Trenches: a running back's offensive line against the defensive front he faces.",
    ), (("/rankings", "Weekly rankings"), ("/players", "Every player's numbers"), ("/dfs", "Daily fantasy values"))),
    "/trade-calc": ((
        "Pick the players on each side. No league is needed; open yours to use its own scoring and rosters.",
        "The answer gives each side's value and the difference in words, with how sure the numbers are.",
        "Dynasty values are a separate question: long-run player and rookie pick values have pages of their own.",
    ), (("/dynasty/rankings/superflex", "Superflex dynasty values"), ("/dynasty/rankings/1qb", "1QB dynasty values"),
        ("/dynasty/draft-picks", "Rookie draft pick values"), ("/players", "Every player's numbers"))),
    "/dfs": ((
        "Projections stand on their own, without a salary file.",
        "With the salary file you download from a contest, each salary is priced against the player's projection.",
        "Lineups can be built from those values, with stacks: a quarterback with his own receivers or tight end.",
        "A player who cannot be matched for certain is listed and left out, never guessed.",
    ), (("/matchups", "This week's matchups"), ("/rankings", "Weekly rankings"), ("/players", "Every player's numbers"))),
    "/about": ((
        "Player statistics come from nflverse. Every page with numbers names its source and the date of its data.",
        "A projection is shown with a range, because one number hides how much a week can vary.",
        "A number that is not available is shown as a dash, never as zero.",
    ), (("/blog/how-to-read-this-sites-numbers", "How to read this site's numbers"), ("/research", "Research"),
        ("/nfl", "NFL player stats"), ("/dynasty", "Dynasty rankings"))),
}


def page(path: str) -> Page | None:
    got = TOOLS.get(path)
    if got is None:
        return None
    points, more = got
    title, description = blog.PAGES[path]
    h1 = title.rsplit(" · ", 1)[0]
    more = [(p, t) for p, t in more if not p.startswith("/blog/") or blog.find(p.removeprefix("/blog/")) is not None]
    body = M.p(description) + M.section("What is here", M.ul(M.esc(x) for x in points), "what")
    if path == "/players":
        body += nfl_pages.directory()
    body += M.section("Related", M.ul(M.link(p, t) for p, t in more), "related")
    return Page(path=path, family="tools", title="", description="", h1=h1, body=body,
                breadcrumbs=[("Home", "/home"), (h1, path)])
