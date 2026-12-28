"""SEO-1: the dynasty family — DynastyProcess's dynasty values and FantasyPros's rookie consensus as public pages.

Canonical paths (no query ever changes them):

* ``/dynasty``                                   the hub: what is here, a top-10 preview per format, links to all
* ``/dynasty/rankings/1qb`` / ``/superflex``     player values by format (aliases ``sf``, ``2qb`` → superflex)
* ``/dynasty/draft-picks``                       rookie draft pick values, both formats side by side
* ``/dynasty/rookie-rankings/<class_year>``      FantasyPros rookie expert consensus for the class the board carries
* ``/dynasty/rookie-rankings/<class_year>/1qb`` / ``/superflex``  the same class ordered by DynastyProcess value
  (players with ``draft_year == class_year``; the page exists with at least ``MIN_CLASS_VALUES`` of them)

Aliases: ``/dynasty/rookie-rankings`` and the web app's ``/rookies`` answer the page of the class the board carries, the
one the Rookies screen shows on both paths (its canonical differs from the request path). A later class with our own
rankings has its own path, linked from there. Any other ``/dynasty/...`` path is ``PageNotFound``.

Data: ``league_lab.dynasty_values.table()`` and ``league_lab.rookie_board.table()`` only — the processes' cached
files, no query and no network per request. Every number is the source's (DynastyProcess, from FantasyPros expert
consensus; GPL-3.0 repository, docs/DYNASTY_TERMS.md): every page names it with its scrape date, offers no download,
and is indexable only while ``config.third_party_indexable()`` (the owner's kill switch). Identity goes through ids:
a name links to ``/player/<gsis_id>`` only when the id table gives a gsis id, never by matching a name.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from typing import Any

from league_lab import dynasty_values as DV
from league_lab import rookie_board as RB
from league_lab.teams import team_label

from .. import blog
from . import config
from . import markup as M
from .page import Page, PageNotFound
from .registry import Entry

FAMILY = "dynasty"
SUFFIX = f" | {blog.APP_NAME}"
MAX_ROWS = 150
PREVIEW_ROWS = 10
MIN_CLASS_VALUES = 10
SPREAD_TOP = 50                       # the "top 50 by position" comparison between formats

HUB = "/dynasty"
RANKINGS = {"1qb": "/dynasty/rankings/1qb", "sf": "/dynasty/rankings/superflex"}
PICKS = "/dynasty/draft-picks"
ROOKIES = "/dynasty/rookie-rankings"
SLUG = {"1qb": "1qb", "sf": "superflex"}
FLAVOUR_ALIASES = {"1qb": "1qb", "superflex": "sf", "sf": "sf", "2qb": "sf"}
LABEL = {"1qb": "1QB", "sf": "Superflex"}
WORDS = {"1qb": "one-quarterback (1QB)", "sf": "superflex (two-quarterback)"}
ATTRIBUTION = "DynastyProcess, from FantasyPros expert consensus"
LICENCE = "GPL-3.0 repository"
STAGE_WORDS = {"pre_draft": "before the NFL draft: the experts' pre-draft board, no NFL teams yet",
               "post_draft": "after the NFL draft: this class as it stands today"}
STAGE_SHORT = {"pre_draft": "pre-draft", "post_draft": "post-draft"}
TIER_ORDER = {"early": 0, "mid": 1, "late": 2, None: 3}
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
_YEAR = re.compile(r"^\d{4}$")
HOME = ("Home", "/home")


# ---- small helpers ------------------------------------------------------------------------------------------------
def _date_words(d: str | None) -> str:
    if not d:
        return "date unknown"
    try:
        y, m, day = (int(x) for x in d.split("-"))
        return f"{day} {MONTHS[m - 1]} {y}"
    except (ValueError, IndexError):
        return d


def _latest(*dates: str | None) -> str | None:
    ds = [d for d in dates if d]
    return max(ds) if ds else None


def _title(what: str) -> str:
    return what + SUFFIX


def _player_cell(name: str, gsis: str | None) -> str:
    return M.link(f"/player/{gsis}", name) if gsis else M.esc(name)


def _text(v: Any) -> str:
    return M.esc(v) if v not in (None, "") else M.DASH


def _plural(n: int, word: str) -> str:
    return f"{n:,} {word}" + ("" if n == 1 else "s")


def _item_list(name: str, items: Sequence[tuple[str, str | None]]) -> dict:
    """ItemList of what the table shows: position, name, and a url only where the page links the player."""
    els = []
    for i, (n, gsis) in enumerate(items, 1):
        el: dict[str, Any] = {"@type": "ListItem", "position": i, "name": n}
        if gsis:
            el["url"] = config.url(f"/player/{gsis}")
        els.append(el)
    return {"@type": "ItemList", "name": name, "numberOfItems": len(els),
            "itemListOrder": "https://schema.org/ItemListOrderAscending", "itemListElement": els}


def _values_source(t: DV.ValueTable) -> str:
    return M.source_line(ATTRIBUTION, DV.SOURCE["url"], licence=LICENCE, date=t.scrape_date,
                         note="Every value and consensus rank is the source's; isuckatfantasy only orders and links "
                              "them. No download of this data is offered.")


def _board_source(b: RB.Board) -> str:
    return M.source_line(ATTRIBUTION, RB.SOURCE["url"], licence=LICENCE, date=b.scrape_date,
                         note="The FantasyPros dynasty rookie rankings page, as DynastyProcess publishes it. Every rank "
                              "is the source's. No download of this data is offered.")


# ---- what exists now ----------------------------------------------------------------------------------------------
def _class(b: RB.Board) -> int | None:
    return b.class_year if b.rookies and b.class_year else None


def _class_values(t: DV.ValueTable, year: int, fl: str) -> list[DV.Player]:
    return [p for p in t.ranked(fl) if p.draft_year == year]


def _class_flavours(t: DV.ValueTable, year: int | None) -> list[str]:
    if year is None:
        return []
    return [fl for fl in DV.FLAVOURS if len(_class_values(t, year, fl)) >= MIN_CLASS_VALUES]


def _rookie_path(year: int, fl: str | None = None) -> str:
    return f"{ROOKIES}/{year}" + (f"/{SLUG[fl]}" if fl else "")


def _related(t: DV.ValueTable, b: RB.Board, here: str) -> str:
    """Every dynasty page that exists now (this one left out), then the site's tools and research."""
    year = _class(b)
    items: list[tuple[str, str]] = [(HUB, "Dynasty rankings hub")]
    if t.players:
        items += [(RANKINGS["1qb"], "Dynasty 1QB rankings"), (RANKINGS["sf"], "Dynasty superflex rankings")]
    if t.open_picks():
        items.append((PICKS, "Rookie draft pick values"))
    d = _isaf()                                       # SEO-1: our own rankings of the next class, when they exist
    isaf_year = _isaf_year(d)
    if isaf_year is not None:
        if isaf_year != year:
            items.append((_rookie_path(isaf_year), f"{isaf_year} rookie rankings (1QB and superflex)"))
        for fl in _isaf_flavours(d):
            items.append((_rookie_path(isaf_year, fl), f"{isaf_year} rookie rankings, {LABEL[fl]}"))
    if year is not None:
        items.append((_rookie_path(year), f"{year} rookie rankings (expert consensus)"))
        for fl in _class_flavours(t, year):
            if not (year == isaf_year and fl in _isaf_flavours(d)):
                items.append((_rookie_path(year, fl), f"{year} rookie rankings by {LABEL[fl]} value"))
    items += [("/trade-calc", "Trade calculator"), ("/prospects", "College prospects"), ("/research", "Research")]
    links = [M.link(p, text) for p, text in items if p != here]
    return M.section("More dynasty pages", M.ul(links), "related")


def _crumbs(*extra: tuple[str, str]) -> list[tuple[str, str]]:
    return [HOME, ("Dynasty", HUB), *extra]


def _unavailable(path: str, title: str, h1: str, words: str, t: DV.ValueTable, b: RB.Board,
                 crumbs: list[tuple[str, str]]) -> Page:
    """The page while its data is missing (the file could not be read): visitors see why; never indexed or listed."""
    body = M.p(words + " The page returns when the source's file is read again.") + _related(t, b, path)
    return Page(path=path, family=FAMILY, title=_title(title), description=words, h1=h1, body=body,
                breadcrumbs=crumbs, indexable=False, in_sitemap=False)


# ---- the pages ----------------------------------------------------------------------------------------------------
def _hub(t: DV.ValueTable, b: RB.Board) -> Page:
    year = _class(b)
    have = bool(t.players)
    intro = ("Dynasty rankings rank NFL players by their long-run fantasy value rather than this week's points. These "
             "pages show DynastyProcess's dynasty values, built from FantasyPros's dynasty expert consensus ranks, in "
             "two league formats: one-quarterback (1QB) leagues and superflex leagues, where a second lineup slot can "
             "hold a quarterback.")
    parts = [M.p(intro)]
    facts: list[tuple[str, str]] = []
    if have:
        facts.append(("Players with a value", M.num(len(t.players))))
    if t.open_picks():
        facts.append(("Draft picks with a value", M.num(len(t.open_picks()))))
    if year is not None:
        facts.append(("Rookie class on the board", M.esc(f"{year} ({STAGE_SHORT.get(b.stage or '', 'stage unknown')})")))
        facts.append(("Rookies ranked", M.num(len(b.rookies))))
    if facts:
        parts.append(M.dl(facts))
    pages = []
    if have:
        pages += [M.link(RANKINGS["1qb"], "Dynasty 1QB rankings") + M.esc(" — every valued player, one-quarterback leagues"),
                  M.link(RANKINGS["sf"], "Dynasty superflex rankings") + M.esc(" — the same players, superflex leagues")]
    if t.open_picks():
        pages.append(M.link(PICKS, "Rookie draft pick values") + M.esc(" — picks by season and round, both formats"))
    if year is not None:
        pages.append(M.link(_rookie_path(year), f"{year} dynasty rookie rankings")
                     + M.esc(" — the FantasyPros rookie expert consensus"))
    d = _isaf()                                       # SEO-1: our own rankings of the next class, when they exist
    isaf_year = _isaf_year(d)
    if year is not None:
        for fl in _class_flavours(t, year):
            if isaf_year == year and fl in _isaf_flavours(d):
                continue                              # ours own that path
            pages.append(M.link(_rookie_path(year, fl), f"{year} rookies by {LABEL[fl]} value"))
    if isaf_year is not None:
        if isaf_year != year:
            pages.append(M.link(_rookie_path(isaf_year), f"{isaf_year} rookie rankings")
                         + M.esc(" — our 1QB and superflex rankings of the class"))
        for fl in _isaf_flavours(d):
            pages.append(M.link(_rookie_path(isaf_year, fl), f"{isaf_year} rookie rankings, {LABEL[fl]}"))
    pages += [M.link("/trade-calc", "Trade calculator") + M.esc(" — compare a trade's sides"),
              M.link("/prospects", "College prospects") + M.esc(" — the classes still in college"),
              M.link("/research", "Research") + M.esc(" — how rookies turn out")]
    parts.append(M.section("Dynasty pages", M.ul(pages), "pages"))
    if have:
        for fl in DV.FLAVOURS:
            rows = []
            for i, p in enumerate(t.ranked(fl)[:PREVIEW_ROWS], 1):
                rows.append([M.num(i), _player_cell(p.name, p.gsis_id), M.esc(p.position), _text(team_label(p.team)),
                             M.num(p.value(fl))])
            tbl = M.table([("Rank", "num"), ("Player", "text"), ("Pos", "text"), ("Team", "text"), ("Value", "num")],
                          rows, caption=f"Top {PREVIEW_ROWS} dynasty {LABEL[fl]} values")
            parts.append(M.section(f"Top {PREVIEW_ROWS}: {LABEL[fl]}",
                                   tbl + M.p_html(M.link(RANKINGS[fl], f"All {LABEL[fl]} rankings"))))
        parts.append(_values_source(t))
    else:
        parts.append(M.p("Dynasty values are not available right now."))
    if year is not None:
        parts.append(_board_source(b))
    if have:
        desc = (f"Dynasty rankings: {len(t.players):,} player values for 1QB and superflex, draft picks"
                + (f" and the {year} rookie consensus" if year else "")
                + f" (DynastyProcess, from FantasyPros), {_date_words(t.scrape_date)}.")
    else:
        desc = "Dynasty fantasy football rankings for 1QB and superflex leagues, draft picks and rookies."
    return Page(path=HUB, family=FAMILY, title=_title("Dynasty Rankings — 1QB, Superflex, Rookies and Draft Picks"),
                description=desc, h1="Dynasty fantasy football rankings", body="".join(parts),
                breadcrumbs=[HOME, ("Dynasty", HUB)], updated=_latest(t.scrape_date, b.scrape_date if year else None),
                indexable=config.third_party_indexable() and have)


def _spread(t: DV.ValueTable) -> str:
    """How many of each position the top ``SPREAD_TOP`` holds in each format: a count, shown, nothing inferred."""
    tops = {fl: t.ranked(fl)[:SPREAD_TOP] for fl in DV.FLAVOURS}
    rows = []
    for pos in DV.POSITIONS:
        rows.append([M.esc(pos)] + [M.num(sum(1 for p in tops[fl] if p.position == pos)) for fl in DV.FLAVOURS])
    tbl = M.table([("Position", "text")] + [(f"Top {SPREAD_TOP} {LABEL[fl]}", "num") for fl in DV.FLAVOURS], rows,
                  caption=f"Players per position in each format's top {SPREAD_TOP}", row_header=0)
    return M.section(f"Top {SPREAD_TOP} by position, 1QB and superflex", tbl, "by-position")


def _rankings(t: DV.ValueTable, b: RB.Board, fl: str) -> Page:
    path = RANKINGS[fl]
    crumbs = _crumbs((f"{LABEL[fl]} rankings", path))
    title = f"Dynasty {LABEL[fl]} Rankings — Player Values"
    h1 = f"Dynasty {LABEL[fl]} rankings: player values"
    ranked = t.ranked(fl)
    if not ranked:
        return _unavailable(path, title, h1, "Dynasty values are not available right now.", t, b, crumbs)
    shown = ranked[:MAX_ROWS]
    counts: dict[str, int] = {}
    rows = []
    for i, p in enumerate(ranked, 1):
        counts[p.position] = counts.get(p.position, 0) + 1
        if i > MAX_ROWS:
            continue
        rows.append([M.num(i), _player_cell(p.name, p.gsis_id), M.esc(p.position), M.esc(f"{p.position}{counts[p.position]}"),
                     _text(team_label(p.team)), M.num(p.age, 1), M.num(p.value(fl)), M.num(p.ecr(fl), 1)])
    other = "sf" if fl == "1qb" else "1qb"
    intro = (f"Every player DynastyProcess values for {WORDS[fl]} dynasty leagues, ordered by that value. "
             f"{_plural(len(ranked), 'player')} have a value; the top {len(shown)} are shown here and the full list is "
             f"in the app.")
    tbl = M.table([("Rank", "num"), ("Player", "text"), ("Pos", "text"), ("Pos rank", "text"), ("Team", "text"),
                   ("Age", "num"), ("Value", "num"), ("ECR", "num")], rows,
                  caption=f"Dynasty {LABEL[fl]} values, top {len(shown)}")
    method = (f"Value is DynastyProcess's transform of the FantasyPros dynasty expert consensus rank onto a 0 to 10,000 "
              f"scale; it falls steeply with the rank. ECR is that consensus rank in this format. Rank and position rank "
              f"order the players by this page's value (ties by consensus rank, then name). Players reach their "
              f"profiles through the FantasyPros id in DynastyProcess's id table, never by name; "
              f"{_plural(len(t.unmapped), 'row')} the table cannot match {'is' if len(t.unmapped) == 1 else 'are'} "
              f"left out. A dash means the source has no number.")
    body = (M.p(intro) + M.p_html(M.esc("The same players in the other format: ")
                                  + M.link(RANKINGS[other], f"dynasty {LABEL[other]} rankings") + M.esc("."))
            + tbl + _spread(t) + M.section("Methodology", M.p(method), "methodology") + _values_source(t)
            + _related(t, b, path))
    top = ranked[0]
    desc = (f"Dynasty {LABEL[fl]} rankings: {len(ranked):,} players by DynastyProcess value (FantasyPros expert "
            f"consensus), {_date_words(t.scrape_date)}. No. 1: {top.name}, {top.position}.")
    return Page(path=path, family=FAMILY, title=_title(title), description=desc, h1=h1, body=body, breadcrumbs=crumbs,
                jsonld=[_item_list(h1, [(p.name, p.gsis_id) for p in shown])], updated=t.scrape_date,
                indexable=config.third_party_indexable())


def _picks(t: DV.ValueTable, b: RB.Board) -> Page:
    crumbs = _crumbs(("Draft pick values", PICKS))
    title = "Dynasty Rookie Draft Pick Values — 1QB and Superflex"
    h1 = "Dynasty rookie draft pick values, 1QB and superflex"
    if not t.open_picks():
        return _unavailable(PICKS, title, h1, "Draft pick values are not available right now.", t, b, crumbs)
    rank = {fl: {id(p): i for i, p in enumerate(t.picks_ranked(fl), 1)} for fl in DV.FLAVOURS}
    picks = sorted(t.open_picks(), key=lambda p: (p.season, p.round, p.slot or 0, TIER_ORDER.get(p.tier, 3), p.label))
    seasons = sorted({p.season for p in picks})
    sections = []
    for s in seasons:
        rows = []
        for p in (x for x in picks if x.season == s):
            rows.append([M.esc(p.label), M.num(p.value_1qb), M.num(rank["1qb"].get(id(p))), M.num(p.value_sf),
                         M.num(rank["sf"].get(id(p)))])
        tbl = M.table([("Pick", "text"), ("1QB value", "num"), ("1QB pick rank", "num"), ("Superflex value", "num"),
                       ("Superflex pick rank", "num")], rows, caption=f"{s} rookie draft picks", row_header=0)
        sections.append(M.section(f"{s} picks", tbl, f"season-{s}"))
    intro = (f"DynastyProcess's values for {_plural(len(picks), 'rookie draft pick')} across "
             f"{_plural(len(seasons), 'season')} ({seasons[0]}–{seasons[-1]}), in one-quarterback and superflex "
             f"leagues side by side. A season's picks leave this page once that season has kicked off: they are players by "
             f"then.")
    method = ("A pick is valued on the same 0 to 10,000 scale as the players. \"Pick 1.01\" is a known slot; \"Early\", "
              "\"Mid\" and \"Late\" are a third of a round; a round alone (\"1st\") is the round as a whole. The pick "
              "rank orders every pick on this page by value in that format. A dash means the source has no value.")
    body = (M.p(intro) + "".join(sections) + M.section("Methodology", M.p(method), "methodology")
            + M.p_html(M.esc("Player values: ") + M.link(RANKINGS["1qb"], "1QB rankings") + M.esc(" · ")
                       + M.link(RANKINGS["sf"], "superflex rankings") + M.esc("."))
            + _values_source(t) + _related(t, b, PICKS))
    best = t.picks_ranked("1qb")
    lead = f" Top 1QB pick: {best[0].label}." if best else ""
    desc = (f"Dynasty rookie draft pick values for {len(picks)} picks, {seasons[0]}–{seasons[-1]}, 1QB and superflex "
            f"(DynastyProcess, from FantasyPros), {_date_words(t.scrape_date)}.{lead}")
    return Page(path=PICKS, family=FAMILY, title=_title(title), description=desc, h1=h1, body=body, breadcrumbs=crumbs,
                updated=t.scrape_date, indexable=config.third_party_indexable())


def _rookie_unavailable(t: DV.ValueTable, b: RB.Board) -> Page:
    return _unavailable(ROOKIES, "Dynasty Rookie Rankings", "Dynasty rookie rankings",
                        "The rookie board is not available right now.", t, b, _crumbs(("Rookie rankings", ROOKIES)))


def _rookie_class(t: DV.ValueTable, b: RB.Board, year: int) -> Page:
    path = _rookie_path(year)
    stage = b.stage or ""
    rows = []
    shown = b.rookies[:MAX_ROWS]
    for r in shown:
        rows.append([M.num(r.rank), _player_cell(r.name, r.gsis_id), M.esc(r.position), M.esc(f"{r.position}{r.pos_rank}"),
                     _text(team_label(r.team)), M.num(r.ecr, 1), M.num(r.best), M.num(r.worst), M.num(r.sd, 1)])
    n = len(b.rookies)
    by_pos = ", ".join(f"{pos} {sum(1 for r in b.rookies if r.position == pos)}" for pos in RB.POSITIONS)
    intro = (f"The FantasyPros dynasty rookie expert consensus for the {year} class: {_plural(n, 'rookie')} ({by_pos}), "
             f"{STAGE_WORDS.get(stage, 'stage unknown')}."
             + (f" {_plural(b.n_returned, 'player')} on the source's list who stayed in college {'is' if b.n_returned == 1 else 'are'} left out."
                if b.n_returned else "")
             + (f" The top {len(shown)} are shown here; the full list is in the app." if n > len(shown) else ""))
    tbl = M.table([("Rank", "num"), ("Player", "text"), ("Pos", "text"), ("Pos rank", "text"), ("Team", "text"),
                   ("ECR", "num"), ("Best", "num"), ("Worst", "num"), ("SD", "num")], rows,
                  caption=f"{year} dynasty rookie rankings, expert consensus")
    flavours = _class_flavours(t, year)
    variants = [M.link(_rookie_path(year, fl), f"the {year} class by {LABEL[fl]} value") for fl in flavours]
    method = ("ECR is the average of the experts' ranks that FantasyPros collects; best and worst are the highest and "
              "lowest single expert rank; SD is the standard deviation of those ranks (larger: the experts agree less). "
              "Rank orders the class by ECR; position rank counts within the position. Before the NFL draft no rookie "
              "has a team, shown as a dash. A rookie links to his profile only when DynastyProcess's id table gives his "
              "NFL id (never matched by name).")
    if flavours:
        method += (" The value pages for this class order the same players by DynastyProcess's dynasty value, which "
                   "comes from the all-player dynasty consensus, not this rookie consensus, so the two orders can differ.")
    body = M.p(intro)
    if variants:
        body += M.p_html(M.esc("Also: ") + M.esc(" · ").join(variants) + M.esc("."))
    body += (tbl + M.section("Methodology", M.p(method), "methodology") + _board_source(b) + _related(t, b, path))
    top = b.rookies[0]
    h1 = f"{year} dynasty rookie rankings"
    desc = (f"{year} dynasty rookie rankings: {n} rookies by FantasyPros expert consensus "
            f"({STAGE_SHORT.get(stage, 'stage unknown')}), {_date_words(b.scrape_date)}. No. 1: {top.name}, {top.position}.")
    return Page(path=path, family=FAMILY, title=_title(f"{year} Dynasty Rookie Rankings — Expert Consensus"),
                description=desc, h1=h1, body=body, breadcrumbs=_crumbs((f"{year} rookie rankings", path)),
                jsonld=[_item_list(h1, [(r.name, r.gsis_id) for r in shown])], updated=b.scrape_date,
                indexable=config.third_party_indexable())


def _rookie_values(t: DV.ValueTable, b: RB.Board, year: int, fl: str) -> Page:
    path = _rookie_path(year, fl)
    ranked = _class_values(t, year, fl)
    if len(ranked) < MIN_CLASS_VALUES:
        raise PageNotFound(path)
    board_rank = {r.fp_id: r.rank for r in b.rookies if r.fp_id}       # FantasyPros id ↔ id, never a name
    counts: dict[str, int] = {}
    rows = []
    for i, p in enumerate(ranked, 1):
        counts[p.position] = counts.get(p.position, 0) + 1
        if i > MAX_ROWS:
            continue
        rows.append([M.num(i), _player_cell(p.name, p.gsis_id), M.esc(p.position), M.esc(f"{p.position}{counts[p.position]}"),
                     _text(team_label(p.team)), M.num(p.age, 1), M.num(p.value(fl)), M.num(board_rank.get(p.fp_id))])
    shown = ranked[:MAX_ROWS]
    other = "sf" if fl == "1qb" else "1qb"
    variants = [M.link(_rookie_path(year), f"the {year} expert consensus")]
    if other in _class_flavours(t, year):
        variants.append(M.link(_rookie_path(year, other), f"the {year} class by {LABEL[other]} value"))
    intro = (f"The {year} rookie class ordered by DynastyProcess's {WORDS[fl]} dynasty value: "
             f"{_plural(len(ranked), 'player')} drafted in {year} have a value in this format.")
    tbl = M.table([("Rank", "num"), ("Player", "text"), ("Pos", "text"), ("Pos rank", "text"), ("Team", "text"),
                   ("Age", "num"), ("Value", "num"), ("Rookie ECR rank", "num")], rows,
                  caption=f"{year} rookies by dynasty {LABEL[fl]} value")
    method = ("This page is a different ordering from the rookie consensus page: value is DynastyProcess's transform of "
              "the FantasyPros all-player dynasty consensus onto a 0 to 10,000 scale, in this format, while the "
              "consensus page orders the class by the separate rookie-only expert ranks (shown here as Rookie ECR rank, "
              "matched through the FantasyPros id; a dash when the rookie page does not rank him). The class is every "
              "valued player whose draft year is " + str(year) + ". Players without an id in DynastyProcess's id table "
              "are left out.")
    body = (M.p(intro) + M.p_html(M.esc("Compare: ") + M.esc(" · ").join(variants) + M.esc("."))
            + tbl + M.section("Methodology", M.p(method), "methodology") + _values_source(t) + _related(t, b, path))
    h1 = f"{year} dynasty rookie rankings by {LABEL[fl]} value"
    top = ranked[0]
    desc = (f"{year} dynasty rookies by {LABEL[fl]} value: {len(ranked)} players (DynastyProcess, from FantasyPros), "
            f"{_date_words(t.scrape_date)}. No. 1: {top.name}, {top.position}.")
    return Page(path=path, family=FAMILY, title=_title(f"{year} Dynasty Rookie Rankings — {LABEL[fl]} Values"),
                description=desc, h1=h1, body=body,
                breadcrumbs=_crumbs((f"{year} rookie rankings", _rookie_path(year)), (f"{LABEL[fl]} values", path)),
                jsonld=[_item_list(h1, [(p.name, p.gsis_id) for p in shown])], updated=t.scrape_date,
                indexable=config.third_party_indexable())


# ---- ISAF's own rookie rankings per format (SEO-1, 2026-12-18) -------------------------------------------------------
# The ISAF Consensus (DY-9: prospects.consensus_rankings, the mean of outside dynasty rookie rankings) for the newest
# board class, through the prospect answer's per-row ``rk`` block. Ten or more ranked players in a format →
# /dynasty/rookie-rankings/<class>/1qb or /superflex is that ranking, ahead of DynastyProcess's values for that class and
# format. It is built from outside rankings, so it follows the third-party switch (noindex when it is off). The class
# page /dynasty/rookie-rankings/<class> is FantasyPros's consensus when FantasyPros carries the class, else the overview.
RK_FORMAT = {"1qb": "1qb", "sf": "superflex"}


def _rank(r: dict, fl: str) -> int | None:
    v = ((r.get("rk") or {}).get(RK_FORMAT[fl]) or {}).get("rank")
    return v if isinstance(v, int) else None


def _isaf(year: int | None = None) -> dict | None:
    """The prospect board (prospects.answer through prospect_pages' loader) for ``year`` (None: the newest class), or
    None when it cannot be read. Never raises."""
    try:
        from . import prospect_pages as PP
        d = PP._board(year)                                            # noqa: SLF001 - the family's own cached loader
    except Exception:  # noqa: BLE001
        return None
    return d if d and d.get("available") and d.get("rows") else None


def _isaf_ranked(d: dict | None, fl: str) -> list[dict]:
    """The class's rows with a consensus rank in this format, in that order (ties: the name)."""
    if not d:
        return []
    rows = [r for r in d["rows"] if _rank(r, fl) is not None]
    return sorted(rows, key=lambda r: (_rank(r, fl), r.get("name") or ""))


def _isaf_flavours(d: dict | None) -> list[str]:
    return [fl for fl in DV.FLAVOURS if len(_isaf_ranked(d, fl)) >= MIN_CLASS_VALUES]


def _isaf_year(d: dict | None) -> int | None:
    return int(d["class_year"]) if d and d.get("class_year") and _isaf_flavours(d) else None


def _isaf_updated(d: dict) -> str | None:
    return (d.get("rankings") or {}).get("snapshot_date") or d.get("seeded_at")


def _isaf_cell(d: dict, r: dict) -> str:
    """The prospect's name, linked to his profile when it is published (the prospect family's own rule)."""
    try:
        from . import prospect_pages as PP
        if PP.published(r):
            return M.link(PP.profile_path(int(d["class_year"]), r), r.get("name") or "")
    except Exception:  # noqa: BLE001
        pass
    return M.esc(r.get("name"))


def _isaf_line(r: dict) -> str:
    try:
        from . import prospect_pages as PP
        return M.esc(PP.line(r))
    except Exception:  # noqa: BLE001
        return M.DASH


def _isaf_table(d: dict, fl: str, rows: list[dict], caption: str) -> str:
    counts: dict[str, int] = {}
    out = []
    tiers = any(r.get("tier") for r in rows)                 # our own tiers: a column only when we gave some
    for r in rows:
        pos = r.get("position") or ""
        counts[pos] = counts.get(pos, 0) + 1
        out.append([M.num(_rank(r, fl)), _isaf_cell(d, r), M.esc(pos), M.esc(f"{pos}{counts[pos]}"), _text(r.get("school")),
                    *([_text(r.get("tier"))] if tiers else []), _isaf_line(r)])
    return M.table([("Rank", "num"), ("Player", "text"), ("Pos", "text"), ("Pos rank", "text"), ("School", "text"),
                    *([("Tier", "text")] if tiers else []), ("Last college season", "text")], out, caption=caption)


def _isaf_method(d: dict, tiers: bool = False) -> str:
    season = d.get("season")
    words = " ".join((d.get("rankings") or {}).get("method_words") or [])
    return ("The ISAF Consensus combines outside dynasty rookie rankings for each league format: in a one-quarterback "
            "(1QB) league a quarterback is worth less than in a superflex league, where a second quarterback can start, "
            f"so the two orders differ. {words} Position rank counts within the position in this order. "
            + ("Tier is isuckatfantasy's own. " if tiers else "")
            + f"The last college season line is the {season or 'latest'} season from the "
            "box scores, or from play-by-play where it says so; it describes what each player did, it is not the reason for the rank and not a "
            "projection. Before the NFL draft no rookie has a team or draft capital.")


def _isaf_source(d: dict) -> str:
    from . import prospect_pages as PP
    return M.source_line("ISAF Consensus", None, date=_isaf_updated(d),
                         note=PP.CONSENSUS_NOTE + " College statistics: cfbfastR-data (sportsdataverse), CC BY 4.0.")


def _isaf_format(t: DV.ValueTable, b: RB.Board, d: dict, fl: str) -> Page:
    year = int(d["class_year"])
    path = _rookie_path(year, fl)
    ranked = _isaf_ranked(d, fl)
    shown = ranked[:MAX_ROWS]
    other = "sf" if fl == "1qb" else "1qb"
    variants = [M.link(_rookie_path(year), f"the {year} rookie rankings overview")]
    if other in _isaf_flavours(d):
        variants.append(M.link(_rookie_path(year, other), f"the {year} {LABEL[other]} rookie rankings"))
    variants.append(M.link(f"/prospects/{year}", f"the {year} Rookie Big Board"))
    by_pos = ", ".join(f"{pos} {n}" for pos in ("QB", "RB", "WR", "TE")
                       if (n := sum(1 for r in ranked if r.get("position") == pos)))
    intro = (f"The ISAF Consensus {year} dynasty rookie rankings for {WORDS[fl]} leagues: {_plural(len(ranked), 'prospect')} ranked "
             f"({by_pos}).")
    body = (M.p(intro) + M.p_html(M.esc("See also: ") + M.esc(" · ").join(variants) + M.esc("."))
            + _isaf_table(d, fl, shown, f"{year} dynasty rookie rankings, {LABEL[fl]}")
            + M.section("Methodology", M.p(_isaf_method(d, any(r.get("tier") for r in shown))), "methodology") + _isaf_source(d) + _related(t, b, path))
    h1 = f"{year} dynasty rookie rankings — {LABEL[fl]}"
    top = ranked[0]
    desc = (f"{year} {LABEL[fl]} dynasty rookie rankings (ISAF Consensus): {len(ranked)} prospects ranked for {WORDS[fl]} leagues. "
            f"No. 1: {top.get('name')}, {top.get('position')}, {top.get('school')}.")
    try:
        from . import prospect_pages as PP
        url_of = {id(r): PP.profile_path(year, r) for r in shown if PP.published(r)}
    except Exception:  # noqa: BLE001
        url_of = {}
    items = [{"@type": "ListItem", "position": i, "name": r.get("name"),
              **({"url": config.url(url_of[id(r)])} if id(r) in url_of else {})} for i, r in enumerate(shown, 1)]
    return Page(path=path, family=FAMILY, title=_title(f"{year} Dynasty Rookie Rankings — {LABEL[fl]}"),
                description=desc, h1=h1, body=body,
                breadcrumbs=_crumbs((f"{year} rookie rankings", _rookie_path(year)), (LABEL[fl], path)),
                jsonld=[{"@type": "ItemList", "name": h1, "numberOfItems": len(shown), "itemListElement": items}],
                updated=_isaf_updated(d), indexable=config.third_party_indexable())


def _isaf_class(t: DV.ValueTable, b: RB.Board, d: dict) -> Page:
    """/dynasty/rookie-rankings/<class> while FantasyPros does not carry the class: our two formats side by side."""
    year = int(d["class_year"])
    path = _rookie_path(year)
    fls = _isaf_flavours(d)
    body = M.p(f"The ISAF Consensus dynasty rookie rankings for the {year} class, in both league formats. The top {PREVIEW_ROWS} of each "
               "are below; each full list is on its own page.")
    for fl in fls:
        ranked = _isaf_ranked(d, fl)
        body += M.section(f"{LABEL[fl]} rookie rankings",
                          _isaf_table(d, fl, ranked[:PREVIEW_ROWS], f"{year} {LABEL[fl]}, top {PREVIEW_ROWS}")
                          + M.p_html(M.link(_rookie_path(year, fl), f"All {len(ranked)} {LABEL[fl]} rookie rankings")),
                          f"r-{SLUG[fl]}")
    body += (M.p_html(M.esc("Every prospect's college season: ") + M.link(f"/prospects/{year}", f"the {year} Rookie Big Board")
                      + M.esc("."))
             + M.section("Methodology", M.p(_isaf_method(d)), "methodology") + _isaf_source(d) + _related(t, b, path))
    h1 = f"{year} dynasty rookie rankings"
    tops = "; ".join(f"{LABEL[fl]} No. 1: {_isaf_ranked(d, fl)[0].get('name')}" for fl in fls)
    desc = f"{year} dynasty rookie rankings for 1QB and superflex leagues (ISAF Consensus). {tops}."
    return Page(path=path, family=FAMILY, title=_title(f"{year} Dynasty Rookie Rankings — 1QB & Superflex"),
                description=desc, h1=h1, body=body, breadcrumbs=_crumbs((f"{year} rookie rankings", path)),
                updated=_isaf_updated(d), indexable=config.third_party_indexable())


def _rookie_years(t: DV.ValueTable, b: RB.Board) -> tuple[int | None, int | None, dict | None]:
    """(FantasyPros's class, ISAF's ranked class, ISAF's board) — either may be None."""
    d = _isaf()
    return _class(b), _isaf_year(d), d


# ---- the family's interface ---------------------------------------------------------------------------------------
def _board() -> RB.Board:
    from .. import (
        main,  # noqa: F401 - league_lab_api.rookies imports from main; loading it first avoids the cycle (publish_pages)
        rookies,  # the app's own board: without the players who stayed in college
    )

    return rookies.board()


def resolve(path: str, params: Mapping[str, str]) -> Page | None:
    p = "/" + path.strip("/")
    if p != HUB and not p.startswith(HUB + "/") and p != "/rookies":
        return None
    t, b = DV.table(), _board()
    if p == HUB:
        return _hub(t, b)
    if p == "/rookies":
        year = _class(b)
        return _rookie_class(t, b, year) if year is not None else None   # no board: the web app's own screen
    parts = p.split("/")[2:]                                              # after "/dynasty"
    if parts[0] == "rankings" and len(parts) == 2 and parts[1] in FLAVOUR_ALIASES:
        return _rankings(t, b, FLAVOUR_ALIASES[parts[1]])
    if parts == ["draft-picks"]:
        return _picks(t, b)
    if parts[0] == "rookie-rankings":
        fp_year, isaf_year, d = _rookie_years(t, b)
        if len(parts) == 1:                                   # the class the web app's Rookies screen opens on: the board's
            return _rookie_unavailable(t, b) if fp_year is None else _rookie_class(t, b, fp_year)
        if not _YEAR.fullmatch(parts[1]):
            raise PageNotFound(p)
        year = int(parts[1])
        if len(parts) == 2:
            if year == fp_year:
                return _rookie_class(t, b, year)
            if year == isaf_year:
                return _isaf_class(t, b, d)
            raise PageNotFound(p)
        if len(parts) == 3 and parts[2] in FLAVOUR_ALIASES:
            fl = FLAVOUR_ALIASES[parts[2]]
            if year == isaf_year and fl in _isaf_flavours(d):          # ours first
                return _isaf_format(t, b, d, fl)
            if year == fp_year:
                return _rookie_values(t, b, year, fl)
    raise PageNotFound(p)


def entries() -> list[Entry]:
    t, b = DV.table(), _board()
    ok = config.third_party_indexable()
    out = [Entry(HUB, FAMILY, _latest(t.scrape_date, b.scrape_date if _class(b) else None), ok and bool(t.players))]
    if t.players:
        out += [Entry(RANKINGS[fl], FAMILY, t.scrape_date, ok) for fl in DV.FLAVOURS if t.ranked(fl)]
    if t.open_picks():
        out.append(Entry(PICKS, FAMILY, t.scrape_date, ok))
    fp_year, isaf_year, d = _rookie_years(t, b)
    if fp_year is not None:
        out.append(Entry(_rookie_path(fp_year), FAMILY, b.scrape_date, ok))
        out += [Entry(_rookie_path(fp_year, fl), FAMILY, t.scrape_date, ok) for fl in _class_flavours(t, fp_year)
                if not (fp_year == isaf_year and fl in _isaf_flavours(d))]
    if isaf_year is not None:                                       # the consensus: the third-party switch, like DP's
        when = _isaf_updated(d)
        if isaf_year != fp_year:
            out.append(Entry(_rookie_path(isaf_year), FAMILY, when, ok))
        out += [Entry(_rookie_path(isaf_year, fl), FAMILY, when, ok) for fl in _isaf_flavours(d)]
    return out
