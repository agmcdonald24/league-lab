"""SEO-1: the prospect pages — the "<class> Rookie Big Board", server-rendered (docs/DYNASTY.md § 4b).

* ``/prospects`` (any query)                       → the newest class's board (canonical ``/prospects/<class>``);
  ``?class=<year>`` picks that class, ``?player=<athlete id>`` that prospect's profile when he is published.
* ``/prospects/<class_year>``                      → the "<class> Rookie Big Board": the prospects ranked by the ISAF
  Consensus (Superflex order, the 1QB rank beside it; then any ranked only on the ISAF Scouting Board), then the
  published college production leaders in college production order (never called a rank); the method, the board's
  own caveats, the source, the CSV.
* ``/prospects/<class_year>/<athlete_id>-<slug>``  → one prospect: facts, his ISAF Consensus Superflex / 1QB rookie
  ranks ("Unranked" when the class has consensus ranks but he has none), the season's line, the points, his college
  production rank at his position (never called a projection), the ISAF Scouting Board rank/tier/notes, and
  (published profiles) his college production comparisons.

Terms (the app's Prospects screen uses the same): the **ISAF Consensus** is the equal-weight mean of outside dynasty
rookie rankings (not ADP, not our opinion); the **ISAF Scouting Board** is the owner's hand ranks (``our_rank``), a
column only when a row of the class has one. Individual providers' ranks are never shown here.

**Format ranks**: ``rank_1qb`` / ``rank_sf`` are the ISAF Consensus (DY-9: ``prospects.consensus_rankings``), copied
by ``_board`` from each row's ``rk`` block. The board shows the two columns only when a row of the class has one; the
board and profiles link to
``/dynasty/rookie-rankings/<class>/1qb`` / ``/superflex`` only when ``format_counts`` says the class has at least
``FORMAT_MIN`` rows with that rank (the dynasty pages import the same helper).

**College production comparisons** (published profiles): the ``COMPS`` drafted players of the same position from the
2015–2023 classes whose final college season, per game, is nearest the prospect's season. Pool and features come from
``research_data/prospect_comps.json`` (scripts/build_research_data.py ``comps()`` over
analysis/rookie_model/out/dataset.csv; both sides are cfbfastR-data's play file, games = distinct games with a stat
row: the prospect's side is the answer's ``play_lines``, **not** the box-score line the page shows above). Each feature is z-scored with the pool's mean and population standard
deviation; the distance is Euclidean over those z-scores, ties broken by gsis_id. Passing and receiving touchdowns are
left out (the play file misses a share of them that changes with the season). Statistical neighbours, never a
projection, and the page says draft capital explains NFL outcomes far better (ISAF's own research).

Data: ``league_lab_api.prospects.answer(class_year)`` only (one cached bulk read, five minutes). The seed order is
college production, not talent (docs/ROOKIE_MODEL.md): only the ISAF Consensus and ``our_rank`` are rankings, and the
pages say so.

**Publication** (``published``): not hidden (hidden rows never reach ``answer``), eligible == "yes" (a sophomore
"if redshirted" is unknown, so not published), at least ``MIN_GAMES`` games, and either ranked or an FBS player
inside ``POS_CAP`` of his position by college production. Every other row still has a page for visitors who open it,
``noindex`` and out of the sitemap. The data (cfbfastR-data, CC BY 4.0, plus ISAF's own ranks) is ISAF's to publish
with attribution, so these pages are indexable whatever ``third_party_indexable`` says, and the published rows are
downloadable as CSV (``csv_text``; route ``/data/prospects-<class>.csv``; no headshot: those are ESPN's images).
"""

from __future__ import annotations

import csv
import io
import json
import logging
import math
import re
from collections.abc import Mapping
from functools import lru_cache
from pathlib import Path
from typing import Any

from league_lab import prospect_rankings as PRK
from league_lab import prospects as P

from .. import blog
from . import config
from . import markup as M
from .page import Page, PageNotFound
from .registry import Entry

log = logging.getLogger("league_lab_api.public")

FAMILY = "prospects"
MIN_GAMES = 6
POS_CAP: dict[str, int] = {"QB": 15, "RB": 30, "WR": 40, "TE": 15}   # FBS production leaders per position published
MAX_ROWS = 150                                                       # HTML weight: rows on the board page
NEAREST = 5
CLASS_MIN, CLASS_MAX = 2000, 2100
CSV_PATH = "/data/prospects-{year}.csv"
LICENSE_URL = "https://creativecommons.org/licenses/by/4.0/"
POS_WORDS = {"QB": "quarterback", "RB": "running back", "WR": "wide receiver", "TE": "tight end"}
CSV_COLUMNS = ("class_year", "espn_athlete_id", "name", "position", "school", "conference", "level", "class", "eligible",
               "height_in", "weight_lb", "season", "games", "pass_cmp", "pass_att", "pass_yds", "pass_td", "pass_int",
               "rush_att", "rush_yds", "rush_td", "rec", "rec_yds", "rec_td", "half_ppr_points", "ppg",
               "production_rank", "production_pos_rank", "our_rank", "tier", "sleeper_id", "fp_id", "profile_url")
FORMAT_MIN = 10                                                      # rows with a format rank before we link its page
FORMATS = (("1qb", "rank_1qb", "1QB"), ("sf", "rank_sf", "Superflex"))
ROOKIES = "/dynasty/rookie-rankings"
FORMAT_SLUG = {"1qb": "1qb", "sf": "superflex"}
COMPS = 3
COMPS_DATA = Path(__file__).with_name("research_data") / "prospect_comps.json"
RM1_PATH = "/research/college-production-vs-draft-capital"
NFLVERSE = "https://github.com/nflverse/nflverse-data"
_SEG = re.compile(r"^(\d{1,12})(?:-([a-z0-9-]*))?$")
_YEAR = re.compile(r"^\d{4}$")


# ---------------------------------------------------------------------------------------------------- data


def _board(class_year: int | None) -> dict | None:
    """The cached answer when it has rows; None when the board is not readable (the plain shell, never a 404)."""
    try:
        from .. import (
            main,  # noqa: F401 - league_lab_api.prospects imports from main; loading it first avoids the cycle
        )
        from .. import prospects as PR

        d = PR.answer(class_year)
    except Exception:  # noqa: BLE001 - a broken read is the plain shell, not an error page
        log.exception("prospect pages: answer(%s)", class_year)
        return None
    shown = config.third_party_indexable()             # the consensus is built from outside rankings: the same switch
    for r in (d or {}).get("rows") or []:              # DY-9's consensus, per format, as the pages' two rank fields
        rk = (r.get("rk") or {}) if shown else {}
        r["rank_1qb"] = (rk.get("1qb") or {}).get("rank")
        r["rank_sf"] = (rk.get("superflex") or {}).get("rank")
    return d


def published(r: Mapping[str, Any]) -> bool:
    if r.get("eligible") != "yes" or (r.get("games") or 0) < MIN_GAMES:
        return False
    if _ranked(r):
        return True
    cap = POS_CAP.get(r.get("position") or "")
    spr = r.get("seed_pos_rank")
    return r.get("level") == "FBS" and cap is not None and spr is not None and spr <= cap


def _ranked(r: Mapping[str, Any]) -> bool:
    """Ranked: our board rank, or an ISAF Consensus format (1QB / Superflex) rank."""
    return any(r.get(k) is not None for k in ("our_rank", "rank_1qb", "rank_sf"))


def format_counts(class_year: int | None) -> dict[str, int]:
    """{"1qb": n, "sf": n}: the rows of the class (hidden ones never reach the answer) with that format rank, from the
    cached answer; zeros when the board is not readable."""
    d = _board(class_year)
    rows = (d.get("rows") or []) if d and d.get("available") else []
    return {f: sum(1 for r in rows if r.get(k) is not None) for f, k, _w in FORMATS}


def format_path(class_year: int, fmt: str) -> str:
    return f"{ROOKIES}/{class_year}/{FORMAT_SLUG[fmt]}"


def _format_link_map(cy: int, d: dict) -> dict[str, str]:
    """{fmt: label} for the class's 1QB / Superflex rookie ranking pages, each only when FORMAT_MIN rows carry that
    rank (the dynasty family publishes the page at the same threshold)."""
    rows = d.get("rows") or []
    return {f: f"{cy} {w} rookie rankings (ISAF Consensus)" for f, k, w in FORMATS
            if sum(1 for r in rows if r.get(k) is not None) >= FORMAT_MIN}


def _format_links(cy: int, d: dict) -> list[str]:
    """Links to the class's 1QB / Superflex rookie rankings, each only when FORMAT_MIN rows carry that rank."""
    return [M.link(format_path(cy, f), w) for f, w in _format_link_map(cy, d).items()]


def _pub(d: dict) -> list[dict]:
    return [r for r in d.get("rows") or [] if published(r)]


def _order(rows: list[dict]) -> tuple[list[dict], list[dict]]:
    """(ranked, rest): the ranked in ISAF Consensus Superflex order, then 1QB, then the Scouting Board rank; the rest
    in college production order (the seed)."""
    def k(r: dict, key: str) -> int:
        return r[key] if r.get(key) is not None else 10**9

    ranked = sorted((r for r in rows if _ranked(r)),
                    key=lambda r: (k(r, "rank_sf"), k(r, "rank_1qb"), k(r, "our_rank"), k(r, "seed_rank")))
    rest = sorted((r for r in rows if not _ranked(r)), key=lambda r: k(r, "seed_rank"))
    return ranked, rest


def _max_date(*ds: str | None) -> str | None:
    got = [d for d in ds if d]
    return max(got) if got else None


def board_path(class_year: int) -> str:
    return f"/prospects/{class_year}"


def profile_path(class_year: int, r: Mapping[str, Any]) -> str:
    s = M.slug(r.get("name") or "")
    return f"/prospects/{class_year}/{r['athlete_id']}" + (f"-{s}" if s else "")


# ---------------------------------------------------------------------------------------------------- words


def _int_words(v: Any) -> str:
    return f"{v:,}" if isinstance(v, int) else "—"


def line(r: Mapping[str, Any]) -> str:
    """The position-relevant season line (plain text, no games). A number we do not have is left out, never a 0."""
    pos = r.get("position")

    def words(*parts: tuple[str, str]) -> str:
        return ", ".join(f"{r[k]:,} {w}" for k, w in parts if isinstance(r.get(k), int))

    if r.get("games") is None:
        return "no stat line on file"
    if pos == "QB":
        s = words(("pass_yds", "pass yds"), ("pass_td", "TD"), ("pass_int", "INT"))
        if (r.get("rush_yds") or 0) >= 200 or (r.get("rush_td") or 0) >= 3:
            s += "; " + words(("rush_yds", "rush yds"), ("rush_td", "TD"))
    elif pos == "RB":
        s = words(("rush_att", "car"), ("rush_yds", "rush yds"), ("rush_td", "TD"))
        if (r.get("rec") or 0) >= 10:
            s += "; " + words(("rec", "rec"), ("rec_yds", "yds"))
    else:
        s = words(("rec", "rec"), ("rec_yds", "yds"), ("rec_td", "TD"))
        if (r.get("rush_yds") or 0) >= 100:
            s += "; " + words(("rush_yds", "rush yds"))
    return s


def _in_games(r: Mapping[str, Any]) -> str:
    """' in 12 games', with what the line rests on when it is not every game's box score; '' with no line."""
    from .. import prospects as PR
    g = r.get("games")
    return "" if g is None else f" in {g} game{'' if g == 1 else 's'}{PR.coverage_words(dict(r))}"


def _class_words(r: Mapping[str, Any]) -> str:
    return r.get("year_word") or "—"


def _pts(v: Any) -> str:
    return "—" if v is None else f"{float(v):,.1f}"


def _title(text: str) -> str:
    return f"{text} | {blog.APP_NAME}"


def _source(d: dict) -> str:
    s = d.get("source") or P.SOURCE
    return M.source_line(s.get("name", P.SOURCE["name"]), s.get("url", P.SOURCE["url"]),
                         licence=s.get("licence", P.SOURCE["licence"]), date=d.get("seeded_at"),
                         note=P.SOURCE["attribution"] + ". ISAF Scouting Board ranks, tiers and notes are isuckatfantasy's own."
                         + (" " + CONSENSUS_NOTE if any(r.get("rank_1qb") is not None or r.get("rank_sf") is not None
                                                        for r in d.get("rows") or []) else ""))


def _method(d: dict) -> str:
    caps = ", ".join(f"{k} {v}" for k, v in POS_CAP.items())
    pub = (f"Listed here: prospects marked eligible (juniors and seniors), with at least {MIN_GAMES} games, who are "
           f"either ranked (ISAF Consensus or ISAF Scouting Board) or among the top FBS producers at their position "
           f"({caps}). Every other college player the app tracks is in its full candidate pool, unranked.")
    return (M.p("The ISAF Consensus is the equal-weight mean of outside dynasty rookie rankings, kept separately for "
                "1QB and Superflex leagues: it is not ADP and not isuckatfantasy's opinion. The board is in Superflex "
                "order; the 1QB rank is beside it, and each format has its own page."
                + (" The ISAF Scouting Board column is isuckatfantasy's own hand ranking."
                   if _scouting(d) else ""))
            + (M.p(" ".join((d.get("rankings") or {}).get("method_words") or [])) if _consensus(d) else "")
            + M.p(f"The candidate pool is every junior, senior and sophomore quarterback, running back, wide receiver "
                  f"and tight end with at least {P.MIN_POINTS:g} half-PPR points in the {d.get('season') or 'last'} "
                  "college season; being in it is not a ranking.")
            + M.p(f"Points are {d.get('scoring_words') or P.SCORING_WORDS}.")
            + M.p(pub)
            + M.p("College production order is not a ranking and not a prediction of NFL success. Only the ISAF "
                  "Consensus and the ISAF Scouting Board are rankings."))


def _caveats(d: dict) -> str:
    return M.section("Caveats", M.ul(M.esc(c) for c in (d.get("caveats") or P.CAVEATS)), "caveats")


def _crumbs(cy: int, *more: tuple[str, str]) -> list[tuple[str, str]]:
    return [("Home", "/home"), ("Research", "/research"), (board_title(cy), board_path(cy)), *more]


def board_title(cy: int) -> str:
    return f"{cy} Rookie Big Board"


def _scouting(d: dict) -> bool:
    """The ISAF Scouting Board column: only when a row of the class has an owner hand rank."""
    return any(r.get("our_rank") is not None for r in d.get("rows") or [])


def _consensus(d: dict) -> bool:
    """The ISAF Consensus columns: only when a row of the class has a 1QB or Superflex rank."""
    return any(r.get("rank_1qb") is not None or r.get("rank_sf") is not None for r in d.get("rows") or [])


# ---------------------------------------------------------------------------------------------------- board

BOARD_COLS = [("Player", "text"), ("Pos", "text"), ("School", "text"), ("Level", "text"), ("Class", "text"),
              ("Games", "num"), ("Season line", "text"), ("Half-PPR pts", "num"), ("PPG", "num")]
SCOUTING_COL = ("ISAF Scouting Board", "num")


def _consensus_names(fmt: str) -> str:
    names = [x.name for x in PRK.consensus_sources(fmt)]
    return ", ".join(names[:-1]) + " and " + names[-1] if len(names) > 1 else "".join(names)


CONSENSUS_NOTE = (f"The 1QB and Superflex ranks are the ISAF Consensus, the equal-weight mean of outside dynasty rookie "
                  f"rankings (1QB: {_consensus_names('1qb')}; Superflex: {_consensus_names('superflex')}). "
                  f"{PRK.disclosure(False)}")
FORMAT_COLS = [("Superflex rank", "num"), ("1QB rank", "num")]


def _cols(fmt: bool, ours: bool = False) -> list[tuple[str, str]]:
    return (FORMAT_COLS if fmt else []) + ([SCOUTING_COL] if ours else []) + BOARD_COLS


def _player_col(fmt: bool, ours: bool = False) -> int:
    return (len(FORMAT_COLS) if fmt else 0) + (1 if ours else 0)


def _board_row(cy: int, r: dict, fmt: bool = False, ours: bool = False) -> list[str]:
    ranks = [M.num(r.get("rank_sf")), M.num(r.get("rank_1qb"))] if fmt else []
    if ours:
        ranks.append(M.num(r.get("our_rank")))
    return [*ranks, M.link(profile_path(cy, r), r.get("name") or ""), M.esc(r.get("position")),
            M.esc(r.get("school")), M.esc(r.get("level") or "—"), M.esc(_class_words(r)), M.num(r.get("games")),
            M.esc(line(r)), M.num(r.get("points"), 1), M.num(r.get("ppg"), 1)]


def board_page(d: dict) -> Page:
    cy = d["class_year"]
    season = d.get("season")
    pub = _pub(d)
    ranked, rest = _order(pub)
    path = board_path(cy)
    updated = _max_date(d.get("seeded_at"), d.get("ranked_at"))
    shown_ranked = ranked[:MAX_ROWS]
    shown_rest = rest[:max(0, MAX_ROWS - len(shown_ranked))]
    fmt, ours = _consensus(d), _scouting(d)
    cols, ph = _cols(fmt, ours), _player_col(fmt, ours)
    by_pos = {p: sum(1 for r in pub if r.get("position") == p) for p in POS_CAP}
    counts = ", ".join(f"{n} {p}" for p, n in by_pos.items() if n)
    n_cons = sum(1 for r in pub if r.get("rank_1qb") is not None or r.get("rank_sf") is not None)
    total = d.get("total", len(d.get("rows") or []))
    h1 = board_title(cy)

    parts = [M.p("Dynasty rookie rankings, college production and prospect comparisons for the "
                 f"{cy} NFL draft class.")]
    if ranked:
        how = []
        if n_cons:
            how.append(f"{n_cons} by the ISAF Consensus (the equal-weight mean of outside dynasty rookie rankings), "
                       "in Superflex order with the 1QB rank beside it")
        n_ours = sum(1 for r in ranked if r.get("our_rank") is not None)
        if n_ours:
            how.append(f"{n_ours} on the ISAF Scouting Board, isuckatfantasy's own ranking")
        lead = (f"{len(ranked)} prospects are ranked: " + "; ".join(how) if len(how) > 1
                else f"{len(ranked)} prospects are ranked " + how[0].split(" ", 1)[1])
        intro = (lead + ". Below them are the leading "
                 f"producers of the {season} college season who are not ranked yet, in college production order.")
    else:
        intro = (f"No {cy} prospect is ranked yet. This list is in college production order ({season} half-PPR "
                 "points), which is not a ranking or a projection of NFL success.")
    parts.append(M.p(intro))
    parts.append(M.p(f"{len(pub)} prospects listed here ({counts}), out of {total:,} college players in the app's "
                     "candidate pool; most of that pool is unranked and will not be drafted."
                     if isinstance(total, int) else f"{len(pub)} prospects listed here ({counts})."))
    csv_url = CSV_PATH.format(year=cy)
    if ranked:
        what = ("ISAF Consensus, Superflex order" if n_cons else "ISAF Scouting Board order")
        parts.append(M.section("Rankings", M.table(cols, (_board_row(cy, r, fmt, ours) for r in shown_ranked),
                                                   caption=f"{h1}: ranked prospects ({what})", row_header=ph),
                               "ranked"))
    if shown_rest:
        cap = f"{cy} class: college production leaders, {season} season, in college production order (not a ranking)"
        parts.append(M.section("College production leaders",
                               M.table(cols, (_board_row(cy, r, fmt, ours) for r in shown_rest), caption=cap,
                                       row_header=ph), "production"))
    if len(shown_ranked) + len(shown_rest) < len(pub):
        parts.append(M.p(f"Top {len(shown_ranked) + len(shown_rest)} shown; the full list is in the app."))
    parts.append(M.section("More", M.ul([*_format_links(cy, d), M.link(ROOKIES, "Dynasty rookie rankings"),
                                         M.link("/research", "Research"),
                                         M.link("/dynasty", "Dynasty hub")]), "more"))
    parts.append(M.section("Method", _method(d), "method"))
    parts.append(_caveats(d))
    parts.append(M.section("Download", M.p_html(
        f"{M.link(csv_url, f'The listed {cy} prospects as CSV')} (college stats, school, ids; "
        f"{M.ext_link(LICENSE_URL, 'CC BY 4.0')}, attribute cfbfastR-data and isuckatfantasy)."), "download"))
    parts.append(_source(d))

    if n_cons:
        desc = (f"The {h1}: {n_cons} dynasty rookie prospects ranked by the ISAF Consensus for Superflex and 1QB "
                f"leagues, with {season} college stats and half-PPR production ({counts} listed).")
        title = _title(f"{h1}: Dynasty Rookie Rankings, 1QB and Superflex")
    elif ranked:
        desc = (f"The {h1}: {len(ranked)} prospects on the ISAF Scouting Board plus the {season} college production "
                f"leaders ({counts}), with half-PPR points and stats.")
        title = _title(f"{h1}: Dynasty Rookie Rankings and College Production")
    else:
        desc = (f"The {h1}: {len(pub)} prospects ({counts}) in {season} college production order, with half-PPR "
                "points, per-game lines and stats. Not yet ranked.")
        title = _title(f"{h1}: {season} College Production")

    jsonld: list[dict[str, Any]] = [{
        "@type": "Dataset", "name": f"{cy} NFL draft prospects: {season} college production (isuckatfantasy)",
        "description": desc, "url": config.url(path), "license": LICENSE_URL,
        "creator": {"@type": "Organization", "name": blog.APP_NAME, "url": config.url("/")},
        "isBasedOn": P.SOURCE["url"], "temporalCoverage": str(season) if season else None,
        "dateModified": updated,
        "distribution": [{"@type": "DataDownload", "encodingFormat": "text/csv", "contentUrl": config.url(csv_url)}],
    }]
    jsonld[0] = {k: v for k, v in jsonld[0].items() if v is not None}
    listed = [x for x in shown_ranked if x.get("rank_sf") is not None]
    list_name = f"{h1}: ISAF Consensus, Superflex"
    if not listed:
        listed = sorted((x for x in shown_ranked if x.get("our_rank") is not None), key=lambda x: x["our_rank"])
        list_name = f"{h1}: ISAF Scouting Board"
    if listed:
        jsonld.append({"@type": "ItemList", "name": list_name, "numberOfItems": len(listed),
                       "itemListOrder": "https://schema.org/ItemListOrderAscending",
                       "itemListElement": [{"@type": "ListItem", "position": i, "name": r.get("name"),
                                            "url": config.url(profile_path(cy, r))}
                                           for i, r in enumerate(listed, 1)]})
    return Page(path=path, family=FAMILY, title=title, description=desc, h1=h1,
                body="".join(parts), breadcrumbs=_crumbs(cy), jsonld=jsonld, updated=updated, indexable=True)


# ---------------------------------------------------------------------------------------------------- profile


def _stat_table(r: dict) -> str:
    pas = [("Cmp", "pass_cmp"), ("Att", "pass_att"), ("Pass yds", "pass_yds"), ("Pass TD", "pass_td"), ("INT", "pass_int")]
    rush = [("Car", "rush_att"), ("Rush yds", "rush_yds"), ("Rush TD", "rush_td")]
    rec = [("Rec", "rec"), ("Rec yds", "rec_yds"), ("Rec TD", "rec_td")]
    pos = r.get("position")
    groups = [pas, rush] if pos == "QB" else [rush, rec] if pos == "RB" else [rec, rush]
    cols = [("Season", "text"), ("Games", "num")] + [(h, "num") for g in groups for h, _ in g]
    cells = [M.esc(r.get("season") or "—"), M.num(r.get("games"))] + [M.num(r.get(k)) for g in groups for _, k in g]
    return M.table(cols, [cells], caption=f"{r.get('season') or ''} college season".strip(), row_header=0)


def _height(r: dict) -> str:
    return M.esc(r["height_words"]) if r.get("height_words") else M.DASH


def _weight(r: dict) -> str:
    return M.esc(f"{r['weight_lb']} lb") if r.get("weight_lb") else M.DASH


def _nearest(r: dict, pub: list[dict]) -> list[dict]:
    me, spr = r.get("athlete_id"), r.get("seed_pos_rank") or 10**6
    same = [x for x in pub if x.get("position") == r.get("position") and x.get("athlete_id") != me]
    return sorted(same, key=lambda x: (abs((x.get("seed_pos_rank") or 10**6) - spr), x.get("seed_pos_rank") or 10**6))[:NEAREST]


def profile_page(d: dict, r: dict) -> Page:
    cy = d["class_year"]
    pub = _pub(d)
    is_pub = published(r)
    name, pos, school = r.get("name") or "", r.get("position") or "", r.get("school") or ""
    h1 = f"{name} — {pos}, {school}"
    path = profile_path(cy, r)
    crumbs = _crumbs(cy, (name, path))
    updated = _max_date(d.get("seeded_at"), r.get("updated"))
    season = r.get("season") or d.get("season")
    n_pos = (d.get("by_position_ranked") or d.get("by_position") or {}).get(pos)   # those with a production rank

    facts = [("Position", M.esc(POS_WORDS.get(pos, pos) + (f" ({pos})" if pos in POS_WORDS else ""))),
             ("School", M.esc(school or "—")), ("Conference", M.esc(r.get("conference") or "—")),
             ("Level", M.esc(r.get("level") or "—")), ("Class", M.esc(_class_words(r))),
             ("Draft eligibility", M.esc(r.get("eligible") or "—")), ("Height", _height(r)), ("Weight", _weight(r))]
    fmt = _consensus(d)
    linked = _format_link_map(cy, d)
    if fmt:                                             # the class has consensus ranks: his, or "Unranked"
        for f, k, w in sorted(FORMATS, key=lambda t: t[0] != "sf"):
            v = M.num(r.get(k)) if r.get(k) is not None else M.esc("Unranked")
            if f in linked:
                v += M.esc(" · ") + M.link(format_path(cy, f), f"{cy} {w} rookie rankings")
            facts.append((f"{w} rank (ISAF Consensus)", v))
    ranks = ""
    if fmt:
        got = [f"No. {r[k]} in Superflex" if f == "sf" else f"No. {r[k]} in 1QB"
               for f, k, _w in sorted(FORMATS, key=lambda t: t[0] != "sf") if r.get(k) is not None]
        ranks = (f" The ISAF Consensus ranks him {' and '.join(got)} among {cy} dynasty rookies." if got
                 else " He is not ranked by the ISAF Consensus.")
    parts = [M.p(f"{name} is a {cy} NFL draft prospect.{ranks} {season} college season: "
                 f"{line(r)}{_in_games(r)}."),
             M.dl(facts)]
    parts.append(M.section("Season stats", _stat_table(r), "stats"))
    spr = r.get("seed_pos_rank")
    rank_txt = M.num(spr)
    if spr is not None and n_pos and spr <= n_pos:
        rank_txt += M.esc(f" of {n_pos}")
    prod = [("Half-PPR points", M.num(r.get("points"), 1)), ("Points per game", M.num(r.get("ppg"), 1)),
            (f"College production rank at {pos} in this class (not a projection)", rank_txt),
            ("College production rank, all positions", M.num(r.get("seed_rank")))]
    parts.append(M.section("Production", M.dl(prod) + M.p(
        f"Points are {d.get('scoring_words') or P.SCORING_WORDS}. The production rank orders the {cy} class by these "
        "points, players with box scores only; it is not a talent grade."), "production"))
    if r.get("our_rank") is not None or r.get("tier") or r.get("notes"):
        ours = []
        if r.get("our_rank") is not None:
            ours.append(("ISAF Scouting Board rank", M.num(r.get("our_rank"))))
        if r.get("tier"):
            ours.append(("Tier", M.esc(r["tier"])))
        inner = M.dl(ours) if ours else ""
        if r.get("notes"):
            inner += M.p(r["notes"])
        parts.append(M.section("ISAF Scouting Board", inner, "ours"))
    near = _nearest(r, pub)
    if near:
        parts.append(M.section(f"Other {cy} {pos} producers", M.ul(
            M.link(profile_path(cy, x), x.get("name") or "") + M.esc(
                f" — {x.get('school')}, production rank {x.get('seed_pos_rank')} at {pos}") for x in near), "nearby"))
    if is_pub:
        comp = comps_section(r, play=(d.get("play_lines") or {}).get(str(r.get("athlete_id"))))
        if comp:
            parts.append(comp)
    parts.append(M.section("More", M.ul([M.link(board_path(cy), f"The {board_title(cy)}"), *_format_links(cy, d),
                                         M.link(ROOKIES, "Rookie rankings"),
                                         M.link("/research", "Research")]), "more"))
    parts.append(_caveats(d))
    parts.append(_source(d))

    desc = (f"{name}, {pos}, {school}" + (f" ({r.get('level')})" if r.get("level") else "")
            + f", {cy} NFL draft prospect. {season} season: {line(r)}{_in_games(r)}"
            + (f", {_pts(r.get('points'))} half-PPR points." if r.get("points") is not None else ".")
            + (" ISAF Consensus: " + ", ".join(f"{w} No. {r[k]}" for _f, k, w in sorted(FORMATS, key=lambda t: t[0] != "sf")
                                              if r.get(k) is not None) + "."
               if r.get("rank_sf") is not None or r.get("rank_1qb") is not None else ""))
    person: dict[str, Any] = {"@type": "Person", "name": name, "url": config.url(path)}
    if school:
        person["affiliation"] = {"@type": "CollegeOrUniversity", "name": school}
    jsonld = [{"@type": "ProfilePage", "url": config.url(path), "dateModified": updated, "mainEntity": person}]
    if not updated:
        jsonld[0].pop("dateModified")
    return Page(path=path, family=FAMILY, title=_title(f"{name}, {pos}, {school}: {cy} NFL Draft Prospect"),
                description=desc, h1=h1, body="".join(parts), breadcrumbs=crumbs, jsonld=jsonld, updated=updated,
                indexable=is_pub, og_type="profile", in_sitemap=is_pub)


# ---------------------------------------------------------------------------------------------------- comparisons


@lru_cache(maxsize=1)
def _comps_cached(path: str, mtime: float) -> dict | None:  # noqa: ARG001 - mtime keys the cache
    try:
        with open(path, encoding="utf-8") as fh:
            d = json.load(fh)
        return d if isinstance(d, dict) and isinstance(d.get("positions"), dict) else None
    except (OSError, ValueError):
        log.exception("prospect pages: cannot read %s", path)
        return None


def comps_data() -> dict | None:
    """The historical pool (research_data/prospect_comps.json), or None when it is not readable."""
    try:
        mtime = COMPS_DATA.stat().st_mtime
    except OSError:
        return None
    return _comps_cached(str(COMPS_DATA), mtime)


def prospect_features(r: Mapping[str, Any], features: list) -> dict[str, float] | None:
    """The prospect's per-game values of ``features`` ([key, label, count column]); None when any is unknown."""
    g = r.get("games")
    if not isinstance(g, int | float) or isinstance(g, bool) or g <= 0:
        return None
    out = {}
    for key, _label, col in features:
        v = r.get(col)
        if not isinstance(v, int | float) or isinstance(v, bool) or v != v:
            return None
        out[key] = v / g
    return out


def nearest_comps(r: Mapping[str, Any], data: dict | None = None, n: int = COMPS) -> tuple[dict, dict, list] | None:
    """(the position's pool block, the prospect's per-game values, [(distance, player)] nearest first), or None when
    the position has no pool or the prospect has no comparable line. Distance: Euclidean over z-scores with the pool's
    mean and population standard deviation (a feature with no spread is skipped); ties by gsis_id."""
    data = comps_data() if data is None else data
    block = ((data or {}).get("positions") or {}).get(r.get("position") or "")
    if not block or not block.get("players"):
        return None
    feats = block["features"]
    me = prospect_features(r, feats)
    if me is None:
        return None
    keys = [k for k, _l, _c in feats if (block["sd"].get(k) or 0) > 0]
    if not keys:
        return None

    def dist(p: dict) -> float:
        return math.sqrt(sum(((me[k] - p["pg"][k]) / block["sd"][k]) ** 2 for k in keys))

    ranked = sorted(((dist(p), p) for p in block["players"]), key=lambda t: (t[0], t[1]["gsis_id"]))
    return block, me, ranked[:n]


def _pg(v: Any, key: str) -> str:
    return M.num(v, 0 if key.endswith("ypg") else 2)


def _slot(p: dict) -> str:
    pick = f", pick {p['draft_pick']}" if p.get("draft_pick") is not None else ""
    return f"{p['draft_year']} round {p['draft_round']}{pick}"


def comps_section(r: Mapping[str, Any], data: dict | None = None, play: Mapping[str, Any] | None = None) -> str:
    """The "College production comparisons" section, or "" when there is nothing comparable (never an empty table).
    ``play``: the play file's line of his season, the pool's own definition. A row with a source (``stats_source``) and
    no such line has no comparison; a row from before the sources is the play file's line itself."""
    data = comps_data() if data is None else data
    if play:
        r = {**r, **play}
    elif r.get("stats_source"):
        return ""
    got = nearest_comps(r, data)
    if got is None:
        return ""
    block, me, near = got
    pos, name, season = r.get("position") or "", r.get("name") or "", r.get("season")
    feats = block["features"]
    lo, hi = data.get("classes") or [2015, 2023]
    min_g = data.get("min_games") or MIN_GAMES
    labels = ", ".join(label for _k, label, _c in feats)
    cols = ([("Player", "text"), ("Final college season", "text"), ("Games", "num")]
            + [(label, "num") for _k, label, _c in feats]
            + [("Drafted", "text"), ("Best PPR/game, first 3 NFL seasons", "num"),
               ("Top-12 PPR season, first 3 NFL seasons", "text"), ("Distance", "num")])
    rows = [[M.esc(f"{name} (prospect)"), M.esc(f"{season or '—'}, {r.get('school') or '—'}"), M.num(r.get("games"))]
            + [_pg(me[k], k) for k, _l, _c in feats] + [M.DASH, M.DASH, M.DASH, M.DASH]]
    for dd, p in near:
        rows.append([M.link(f"/player/{p['gsis_id']}", p.get("name") or ""),
                     M.esc(f"{p.get('final_season')}, {p.get('school') or '—'}"), M.num(p.get("games"))]
                    + [_pg(p["pg"].get(k), k) for k, _l, _c in feats]
                    + [M.esc(_slot(p)) if p.get("draft_round") is not None else M.DASH, M.num(p.get("best_ppg_3"), 1), M.esc("yes" if p.get("hit_top12") else "no"),
                       M.num(dd, 2)])
    pos_word = POS_WORDS.get(pos, pos)
    intro = M.p(f"The {len(near)} drafted {pos_word}s from the {lo}–{hi} draft classes whose final college season, per "
                f"game, was closest to {name}'s {season} season ({labels}).")
    warn = M.p_html(M.esc("These are statistical neighbours in one college season, not projections. isuckatfantasy's "
                          "own research found that draft capital explains NFL outcomes far better than college "
                          "production: ") + M.link(RM1_PATH, "college production vs draft capital") + ".")
    tds = (" Both sides come from play-by-play, which charges no sack to the runner and misses some plays, so these "
           "numbers can differ from his box-score line above. "
           + ("Passing" if pos == "QB" else "Receiving") + " touchdowns are left out: that file does not have all of them.")
    method = M.p(f"Method: each per-game stat is turned into a z-score with the mean and standard deviation of the "
                 f"{block.get('n', len(block['players']))} drafted {pos_word}s in the pool ({lo}–{hi} classes, at least "
                 f"{min_g} games in the final college season); the distance is the Euclidean distance across those "
                 f"z-scores, smaller is closer. Per game = the season's total divided by games with a stat row, the "
                 f"same count on both sides.{tds} Best PPR/game is his best season of at least 6 games in his first "
                 f"three NFL seasons; a top-12 PPR season is a top-12 finish at his position in any of them.")
    cap = f"{name}'s {season} season and his nearest college production comparisons (not projections)"
    src = M.source_line("nflverse", NFLVERSE, note="College seasons: cfbfastR-data (sportsdataverse, CC BY 4.0). "
                        f"NFL seasons through {data.get('last_nfl_season') or '—'}. Comparison: isuckatfantasy.")
    return M.section("College production comparisons",
                     intro + warn + M.table(cols, rows, caption=cap, row_header=0) + method + src, "comps")


# ---------------------------------------------------------------------------------------------------- family


def _find(d: dict, athlete_id: str) -> dict | None:
    return next((r for r in d.get("rows") or [] if str(r.get("athlete_id")) == athlete_id), None)


def _alias(params: Mapping[str, str]) -> Page | None:
    cy = None
    c = (params.get("class") or params.get("class_year") or "").strip()
    if _YEAR.match(c) and CLASS_MIN <= int(c) <= CLASS_MAX:
        cy = int(c)
    d = _board(cy)
    if (d is None or not d.get("available")) and cy is not None:
        cy, d = None, _board(None)
    if d is None or not d.get("available"):
        return None                                     # no board: the app's own screen says so
    pid = (params.get("player") or "").strip()
    if pid:
        r = _find(d, pid)
        if r is not None and published(r):
            return profile_page(d, r)
    return board_page(d)


def resolve(path: str, params: Mapping[str, str]) -> Page | None:
    if path == "/prospects":
        return _alias(params)
    if not path.startswith("/prospects/"):
        return None
    segs = path[len("/prospects/"):].split("/")
    if len(segs) > 2 or not _YEAR.match(segs[0]) or not CLASS_MIN <= int(segs[0]) <= CLASS_MAX:
        raise PageNotFound(path)
    d = _board(int(segs[0]))
    if d is None or (not d.get("available") and d.get("reason") == "no_table"):
        return None                                     # not readable now: the plain shell, not a 404
    if not d.get("available"):
        raise PageNotFound(path)
    if len(segs) == 1:
        return board_page(d)
    m = _SEG.match(segs[1])
    r = _find(d, m.group(1)) if m else None
    if r is None:
        raise PageNotFound(path)
    return profile_page(d, r)                           # a stale slug still answers; the canonical names the right one


def entries() -> list[Entry]:
    """The newest class: its board and every published profile (older classes resolve but are not listed)."""
    try:
        d = _board(None)
        if d is None or not d.get("available"):
            return []
        cy = d["class_year"]
        out = [Entry(board_path(cy), FAMILY, _max_date(d.get("seeded_at"), d.get("ranked_at")), True)]
        out += [Entry(profile_path(cy, r), FAMILY, _max_date(d.get("seeded_at"), r.get("updated")), True)
                for r in _pub(d)]
        return out
    except Exception:  # noqa: BLE001
        log.exception("prospect pages: entries")
        return []


def _csv_cell(v: Any) -> Any:
    if isinstance(v, str) and v[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + v                                  # a spreadsheet never runs a cell as a formula
    return "" if v is None else v


def csv_text(class_year: int) -> str | None:
    """The published prospects of ``class_year`` as CSV (no headshot), or None when there is nothing to serve."""
    try:
        d = _board(int(class_year))
    except (TypeError, ValueError):
        return None
    if d is None or not d.get("available"):
        return None
    ranked, rest = _order(_pub(d))
    if not ranked and not rest:
        return None
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(CSV_COLUMNS)
    cy = d["class_year"]
    for r in ranked + rest:
        vals = [cy, r.get("athlete_id"), r.get("name"), r.get("position"), r.get("school"), r.get("conference"),
                r.get("level"), r.get("year_word"), r.get("eligible"), r.get("height_in"), r.get("weight_lb"),
                r.get("season"), r.get("games")] + [r.get(k) for k in (
                    "pass_cmp", "pass_att", "pass_yds", "pass_td", "pass_int", "rush_att", "rush_yds", "rush_td", "rec",
                    "rec_yds", "rec_td", "points", "ppg", "seed_rank", "seed_pos_rank", "our_rank", "tier",
                    "sleeper_id", "fp_id")] + [config.url(profile_path(cy, r))]
        w.writerow([_csv_cell(v) for v in vals])
    return buf.getvalue()
