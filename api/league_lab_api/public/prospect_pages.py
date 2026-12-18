"""SEO-1: the prospect pages — ISAF's own board for the next NFL draft class, server-rendered (docs/DYNASTY.md § 4b).

* ``/prospects`` (any query)                       → the newest class's board (canonical ``/prospects/<class>``);
  ``?class=<year>`` picks that class, ``?player=<athlete id>`` that prospect's profile when he is published.
* ``/prospects/<class_year>``                      → the class board: our ranks first (if any), then the published
  college production leaders; the method, the board's own caveats, the source, the CSV.
* ``/prospects/<class_year>/<athlete_id>-<slug>``  → one prospect: facts, the season's line, the points, his college
  production rank at his position (never called a projection), our rank/tier/notes when the owner wrote them.

Data: ``league_lab_api.prospects.answer(class_year)`` only (one cached bulk read, five minutes). The seed order is
college production, not talent (docs/ROOKIE_MODEL.md): only ``our_rank`` — the owner's hand column — is a ranking,
and the pages say so.

**Publication** (``published``): not hidden (hidden rows never reach ``answer``), eligible == "yes" (a sophomore
"if redshirted" is unknown, so not published), at least ``MIN_GAMES`` games, and either ranked by us or an FBS player
inside ``POS_CAP`` of his position by college production. Every other row still has a page for visitors who open it,
``noindex`` and out of the sitemap. The data (cfbfastR-data, CC BY 4.0, plus ISAF's own ranks) is ISAF's to publish
with attribution, so these pages are indexable whatever ``third_party_indexable`` says, and the published rows are
downloadable as CSV (``csv_text``; route ``/data/prospects-<class>.csv``; no headshot: those are ESPN's images).
"""

from __future__ import annotations

import csv
import io
import logging
import re
from collections.abc import Mapping
from typing import Any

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
    return d


def published(r: Mapping[str, Any]) -> bool:
    if r.get("eligible") != "yes" or (r.get("games") or 0) < MIN_GAMES:
        return False
    if r.get("our_rank") is not None:
        return True
    cap = POS_CAP.get(r.get("position") or "")
    spr = r.get("seed_pos_rank")
    return r.get("level") == "FBS" and cap is not None and spr is not None and spr <= cap


def _pub(d: dict) -> list[dict]:
    return [r for r in d.get("rows") or [] if published(r)]


def _order(rows: list[dict]) -> tuple[list[dict], list[dict]]:
    ranked = sorted((r for r in rows if r.get("our_rank") is not None),
                    key=lambda r: (r["our_rank"], r.get("seed_rank") or 10**9))
    rest = sorted((r for r in rows if r.get("our_rank") is None), key=lambda r: r.get("seed_rank") or 10**9)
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
    """The position-relevant season line (plain text, no games)."""
    pos = r.get("position")
    if pos == "QB":
        s = f"{_int_words(r.get('pass_yds'))} pass yds, {r.get('pass_td')} TD, {r.get('pass_int')} INT"
        if (r.get("rush_yds") or 0) >= 200 or (r.get("rush_td") or 0) >= 3:
            s += f"; {_int_words(r.get('rush_yds'))} rush yds, {r.get('rush_td')} TD"
    elif pos == "RB":
        s = f"{r.get('rush_att')} car, {_int_words(r.get('rush_yds'))} rush yds, {r.get('rush_td')} TD"
        if (r.get("rec") or 0) >= 10:
            s += f"; {r.get('rec')} rec, {_int_words(r.get('rec_yds'))} yds"
    else:
        s = f"{r.get('rec')} rec, {_int_words(r.get('rec_yds'))} yds, {r.get('rec_td')} TD"
        if (r.get("rush_yds") or 0) >= 100:
            s += f"; {_int_words(r.get('rush_yds'))} rush yds"
    return s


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
                         note=P.SOURCE["attribution"] + ". Ranks, tiers and notes are isuckatfantasy's own.")


def _method(d: dict) -> str:
    caps = ", ".join(f"{k} {v}" for k, v in POS_CAP.items())
    pub = (f"Published here: prospects marked eligible (juniors and seniors), with at least {MIN_GAMES} games, who are "
           f"either ranked by us or among the top FBS producers at their position ({caps}). Every other prospect is in "
           "the app's full board.")
    return (M.p(d.get("method_words") or "") + M.p(f"Points are {d.get('scoring_words') or P.SCORING_WORDS}.")
            + M.p(pub)
            + M.p("College production order is not a prediction of NFL success. Only our hand ranks are a ranking."))


def _caveats(d: dict) -> str:
    return M.section("Caveats", M.ul(M.esc(c) for c in (d.get("caveats") or P.CAVEATS)), "caveats")


def _crumbs(cy: int, *more: tuple[str, str]) -> list[tuple[str, str]]:
    return [("Home", "/home"), ("Research", "/research"), (f"{cy} draft prospects", board_path(cy)), *more]


# ---------------------------------------------------------------------------------------------------- board

BOARD_COLS = [("Our rank", "num"), ("Player", "text"), ("Pos", "text"), ("School", "text"), ("Level", "text"),
              ("Class", "text"), ("Games", "num"), ("Season line", "text"), ("Half-PPR pts", "num"), ("PPG", "num")]


def _board_row(cy: int, r: dict) -> list[str]:
    return [M.num(r.get("our_rank")), M.link(profile_path(cy, r), r.get("name") or ""), M.esc(r.get("position")),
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
    by_pos = {p: sum(1 for r in pub if r.get("position") == p) for p in POS_CAP}
    counts = ", ".join(f"{n} {p}" for p, n in by_pos.items() if n)

    parts = [M.breadcrumbs(_crumbs(cy)), f"<h1>{M.esc(f'{cy} NFL draft prospects')}</h1>"]
    if ranked:
        intro = (f"isuckatfantasy's board for the {cy} NFL draft class: {len(ranked)} prospects ranked by us, then the "
                 f"college production leaders from the {season} season.")
    else:
        intro = (f"isuckatfantasy has not ranked the {cy} class yet. This table is ordered by {season} college "
                 "production (half-PPR points), which is not a ranking or a projection of NFL success.")
    parts.append(M.p(intro))
    parts.append(M.p(f"{len(pub)} prospects published here ({counts}) of {d.get('total', len(d.get('rows') or []))} "
                     f"on the full board."))
    csv_url = CSV_PATH.format(year=cy)
    if ranked:
        parts.append(M.section("Our rankings", M.table(BOARD_COLS, (_board_row(cy, r) for r in shown_ranked),
                                                         caption=f"{cy} class: ranked by isuckatfantasy"), "ranked"))
    if shown_rest:
        cap = f"{cy} class: college production leaders, {season} season (not a ranking)"
        parts.append(M.section("College production leaders", M.table(BOARD_COLS, (_board_row(cy, r) for r in shown_rest),
                                                                        caption=cap), "production"))
    if len(shown_ranked) + len(shown_rest) < len(pub):
        parts.append(M.p(f"Top {len(shown_ranked) + len(shown_rest)} shown; the full list is in the app."))
    parts.append(M.section("Method", _method(d), "method"))
    parts.append(_caveats(d))
    parts.append(M.section("Download", M.p_html(
        f"{M.link(csv_url, f'The published {cy} prospects as CSV')} (college stats, school, ids; "
        f"{M.ext_link(LICENSE_URL, 'CC BY 4.0')}, attribute cfbfastR-data and isuckatfantasy)."), "download"))
    parts.append(M.section("More", M.ul([M.link("/dynasty/rookie-rankings", "Rookie rankings"),
                                         M.link("/research", "Research"),
                                         M.link("/dynasty", "Dynasty hub")]), "more"))
    parts.append(_source(d))

    if ranked:
        desc = (f"The {cy} NFL draft class: {len(ranked)} prospects ranked by isuckatfantasy plus the {season} "
                f"college production leaders ({counts}), with half-PPR points and stats.")
        title = _title(f"{cy} NFL Draft Prospect Rankings and College Production")
    else:
        desc = (f"{len(pub)} {cy} NFL draft prospects ({counts}) ordered by {season} college production: half-PPR "
                "points, per-game lines and stats. Not yet ranked by us.")
        title = _title(f"{cy} NFL Draft Prospects: {season} College Production Board")

    jsonld: list[dict[str, Any]] = [{
        "@type": "Dataset", "name": f"{cy} NFL draft prospects: {season} college production (isuckatfantasy)",
        "description": desc, "url": config.url(path), "license": LICENSE_URL,
        "creator": {"@type": "Organization", "name": blog.APP_NAME, "url": config.url("/")},
        "isBasedOn": P.SOURCE["url"], "temporalCoverage": str(season) if season else None,
        "dateModified": updated,
        "distribution": [{"@type": "DataDownload", "encodingFormat": "text/csv", "contentUrl": config.url(csv_url)}],
    }]
    jsonld[0] = {k: v for k, v in jsonld[0].items() if v is not None}
    if ranked:
        jsonld.append({"@type": "ItemList", "name": f"{cy} NFL draft prospects ranked by isuckatfantasy",
                       "itemListOrder": "https://schema.org/ItemListOrderAscending",
                       "itemListElement": [{"@type": "ListItem", "position": i, "name": r.get("name"),
                                            "url": config.url(profile_path(cy, r))}
                                           for i, r in enumerate(shown_ranked, 1)]})
    return Page(path=path, family=FAMILY, title=title, description=desc, h1=f"{cy} NFL draft prospects",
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
    n_pos = (d.get("by_position") or {}).get(pos)

    facts = [("Position", M.esc(POS_WORDS.get(pos, pos) + (f" ({pos})" if pos in POS_WORDS else ""))),
             ("School", M.esc(school or "—")), ("Conference", M.esc(r.get("conference") or "—")),
             ("Level", M.esc(r.get("level") or "—")), ("Class", M.esc(_class_words(r))),
             ("Draft eligibility", M.esc(r.get("eligible") or "—")), ("Height", _height(r)), ("Weight", _weight(r))]
    parts = [M.breadcrumbs(crumbs), f"<h1>{M.esc(h1)}</h1>",
             M.p(f"{name} is a {cy} NFL draft prospect on isuckatfantasy's board. {season} college season: "
                 f"{line(r)} in {r.get('games')} games."),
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
        "points; it is not a talent grade."), "production"))
    if r.get("our_rank") is not None or r.get("tier") or r.get("notes"):
        ours = []
        if r.get("our_rank") is not None:
            ours.append(("Our rank", M.num(r.get("our_rank"))))
        if r.get("tier"):
            ours.append(("Tier", M.esc(r["tier"])))
        inner = M.dl(ours) if ours else ""
        if r.get("notes"):
            inner += M.p(r["notes"])
        parts.append(M.section("isuckatfantasy's take", inner, "ours"))
    near = _nearest(r, pub)
    if near:
        parts.append(M.section(f"Other {cy} {pos} producers", M.ul(
            M.link(profile_path(cy, x), x.get("name") or "") + M.esc(
                f" — {x.get('school')}, production rank {x.get('seed_pos_rank')} at {pos}") for x in near), "nearby"))
    parts.append(M.section("More", M.ul([M.link(board_path(cy), f"The {cy} prospect board"),
                                         M.link("/dynasty/rookie-rankings", "Rookie rankings"),
                                         M.link("/research", "Research")]), "more"))
    parts.append(_caveats(d))
    parts.append(_source(d))

    desc = (f"{name}, {pos}, {school}" + (f" ({r.get('level')})" if r.get("level") else "")
            + f", {cy} NFL draft prospect. {season} season: {line(r)} in {r.get('games')} games, "
            + f"{_pts(r.get('points'))} half-PPR points.")
    person: dict[str, Any] = {"@type": "Person", "name": name, "url": config.url(path)}
    if school:
        person["affiliation"] = {"@type": "CollegeOrUniversity", "name": school}
    jsonld = [{"@type": "ProfilePage", "url": config.url(path), "dateModified": updated, "mainEntity": person}]
    if not updated:
        jsonld[0].pop("dateModified")
    return Page(path=path, family=FAMILY, title=_title(f"{name}, {pos}, {school}: {cy} NFL Draft Prospect"),
                description=desc, h1=h1, body="".join(parts), breadcrumbs=crumbs, jsonld=jsonld, updated=updated,
                indexable=is_pub, og_type="profile", in_sitemap=is_pub)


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
