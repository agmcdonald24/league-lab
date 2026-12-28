"""SEO-1: the NFL player pages — server-rendered season stats a crawler (or a reader without JavaScript) can read.

* ``/player/<gsis_id>``          the NFL player profile (the web app's own URL; the IP-5 share card answers for every
                                  player this family does not publish: ``resolve`` returns None for those). An id that
                                  is no player's (not in ``analytics.dim_player``) is a 404.
* ``/nfl``                       the hub: every season × position leaderboard and what the columns mean.
* ``/nfl/<season>/<qb|rb|wr|te>`` a season's regular-season leaderboard by full-PPR points (top ``TOP_N``).

Data: ONE bulk read of ``analytics.mart_player_season`` (regular season, the newest ``SEASONS`` seasons, QB/RB/WR/TE)
with ``analytics.dim_player`` (bio) and ``analytics.dim_game`` (the date of the last game played), kept ``TTL`` seconds
in the memo region ``seo_nfl`` (dropped at a new publication). Every rate is the mart's own (docs/METRICS.md): shares
are of the team's totals in the games the player appeared in, never re-derived here. A missing number is "—", never 0.
The database not readable: no pages (``resolve`` → None, ``entries`` → []), and another try after ``FAIL_TTL``.

Eligibility of a profile: position QB/RB/WR/TE and at least ``MIN_GAMES`` games played in the newest season or the one
before it. Data date: the date of the newest final regular-season game within the newest season's played weeks
("through week N of <season>") — never the clock, so the same data renders (and hashes) the same.
"""

from __future__ import annotations

import logging
import math
import re
import threading
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date
from typing import Any

import numpy as np
import pandas as pd
from league_lab import memo
from league_lab.teams import OFF_ROSTER, team_label

from .. import blog, db, unitcard
from . import config
from . import markup as M
from .page import Page, PageNotFound
from .registry import Entry

log = logging.getLogger("league_lab_api.public")

FAMILY = "nfl"
SEASONS = 3
MIN_GAMES = 4
TOP_N = 100
TTL = 6 * 3600.0
FAIL_TTL = 60.0
POSITIONS = ("QB", "RB", "WR", "TE")
POSITION_WORDS = {"QB": "Quarterback", "RB": "Running Back", "WR": "Wide Receiver", "TE": "Tight End"}
POSITION_PLURAL = {"QB": "quarterbacks", "RB": "running backs", "WR": "wide receivers", "TE": "tight ends"}
GSIS = re.compile(r"^/player/(00-\d{7})$")
PLAYER = re.compile(r"^/player/([^/]+)$")
MFL_UNIT = re.compile(r"^mfl:(?:\d+|[A-Z]+-[A-Z]{2,3})$")  # a team unit in an MFL league ("mfl:0656", "mfl:TMQB-KC")
BOARD = re.compile(r"^/nfl/([^/]+)/([^/]+)$")

SOURCE_NAME = "nflverse (play-by-play and player stats via nflverse-data)"
SOURCE_URL = "https://github.com/nflverse/nflverse-data"
SOURCE_LICENCE = "attribution: nflverse; nflverse-data release terms"

BULK_SQL = """
with cur as (
    select max(season) as s from analytics.mart_player_season where season_type = 'REG'
),
m as (
    select m.gsis_id, m.season, m.position, m.player_name, m.teams, m.games_played, m.last_week,
           m.attempts, m.completions, m.completion_rate, m.passing_yards, m.passing_tds, m.passing_interceptions,
           m.yards_per_attempt, m.carries, m.rushing_yards, m.rushing_tds, m.yards_per_carry, m.carry_share,
           m.targets, m.receptions, m.receiving_yards, m.receiving_tds, m.target_share, m.adot,
           m.yards_per_route_run, m.nflverse_fantasy_points_ppr, m.nflverse_ppr_per_game
    from analytics.mart_player_season as m, cur
    where m.season_type = 'REG' and m.season > cur.s - %s and m.position in ('QB', 'RB', 'WR', 'TE')
),
wk as (
    select season, max(last_week) as through_week from m group by season
),
gd as (
    select g.season, max(g.game_date) as through_date
    from analytics.dim_game as g join wk on wk.season = g.season and g.week <= wk.through_week
    where g.season_type = 'REG' and g.is_final
    group by g.season
)
select m.*, wk.through_week, gd.through_date,
       d.player_name as bio_name, d.position as bio_position, d.latest_team,
       coalesce(nm.roster_status, d.status) as roster_status, d.birth_date, d.height, d.weight,
       d.college_name, d.draft_year, d.draft_round, d.draft_pick, d.draft_team
from m join wk using (season) left join gd using (season) left join analytics.dim_player as d using (gsis_id)
     left join analytics.mart_player_next_matchup as nm using (gsis_id)
order by m.season, m.gsis_id
"""
db.not_kept(BULK_SQL)       # the memo below keeps what is built from it (six hours); the SQL cache would hold it twice

KNOWN_SQL = "select gsis_id from analytics.dim_player where gsis_id is not null"
db.not_kept(KNOWN_SQL)

_cache = memo.region("seo_nfl", ttl=TTL, max_entries=2, published=True)
_load_lock = threading.Lock()
_KEY = "data"


# ------------------------------------------------------------------ values
def _f(v: Any) -> float | None:
    if v is None or v is pd.NA or v is pd.NaT:
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(f) or math.isinf(f) else f


def _i(v: Any) -> int | None:
    f = _f(v)
    return None if f is None else int(round(f))


def _s(v: Any) -> str | None:
    if v is None or v is pd.NA or v is pd.NaT:
        return None
    if isinstance(v, float) and math.isnan(v):
        return None
    s = str(v).strip()
    return s or None


def _d(v: Any) -> date | None:
    if v is None or v is pd.NA or v is pd.NaT:
        return None
    try:
        t = pd.to_datetime(v, errors="coerce")
    except (TypeError, ValueError):
        return None
    return None if t is None or pd.isna(t) else t.date()


# ------------------------------------------------------------------ the data
@dataclass
class Data:
    seasons: list[int]                                         # ascending
    through: dict[int, tuple[int | None, str | None]]          # season -> (through week, ISO date of the last game)
    rows: dict[str, list[dict]] = field(default_factory=dict)  # gsis -> season rows, ascending
    bio: dict[str, dict] = field(default_factory=dict)
    eligible: set[str] = field(default_factory=set)
    boards: dict[tuple[int, str], list[dict]] = field(default_factory=dict)
    known: np.ndarray | None = None                            # every player's id, the digits, sorted; None = not read

    @property
    def current(self) -> int:
        return self.seasons[-1]


def build(df: pd.DataFrame) -> Data | None:
    """The pages' data from the bulk read's rows; None when there is nothing to publish."""
    if df is None or df.empty:
        return None
    recs = df.to_dict("records")
    seasons = sorted({s for s in (_i(r.get("season")) for r in recs) if s is not None})
    if not seasons:
        return None
    through: dict[int, tuple[int | None, str | None]] = {}
    out = Data(seasons=seasons, through=through)
    for r in recs:
        g, season = _s(r.get("gsis_id")), _i(r.get("season"))
        pos = (_s(r.get("position")) or "").upper()
        if g is None or season is None or pos not in POSITIONS:
            continue
        row = {**r, "gsis_id": g, "season": season, "position": pos}
        out.rows.setdefault(g, []).append(row)
        if season not in through:
            d = _d(r.get("through_date"))
            through[season] = (_i(r.get("through_week")), d.isoformat() if d else None)
        if g not in out.bio or season >= out.bio[g]["_season"]:
            bpos = (_s(r.get("bio_position")) or "").upper()
            out.bio[g] = {"_season": season, "name": _s(r.get("bio_name")) or _s(r.get("player_name")) or g,
                          "position": bpos if bpos in POSITIONS else pos, "team": _s(r.get("latest_team")),
                          # the bio's team is the last one he was on: a player let go since is on none
                          "on_team": _s(r.get("roster_status")) not in OFF_ROSTER,
                          "birth_date": _d(r.get("birth_date")), "height": _f(r.get("height")),
                          "weight": _f(r.get("weight")), "college": _s(r.get("college_name")),
                          "draft_year": _i(r.get("draft_year")), "draft_round": _i(r.get("draft_round")),
                          "draft_pick": _i(r.get("draft_pick")), "draft_team": _s(r.get("draft_team"))}
    for g, rs in out.rows.items():
        rs.sort(key=lambda x: x["season"])
        recent = [x for x in rs if x["season"] >= out.current - 1]
        if out.bio[g]["position"] in POSITIONS and any((_i(x.get("games_played")) or 0) >= MIN_GAMES for x in recent):
            out.eligible.add(g)
    for season in seasons:
        for pos in POSITIONS:
            pool = [x for rs in out.rows.values() for x in rs
                    if x["season"] == season and x["position"] == pos and (_i(x.get("games_played")) or 0) >= MIN_GAMES]
            pool.sort(key=lambda x: (-(_f(x.get("nflverse_fantasy_points_ppr")) or 0.0), x["gsis_id"]))
            out.boards[(season, pos)] = pool[:TOP_N]
    return out


def _fetch() -> pd.DataFrame:
    return db.query(BULK_SQL, (SEASONS,))


def _fetch_known() -> pd.DataFrame:
    return db.query(KNOWN_SQL, ())


def _known() -> np.ndarray | None:
    """Every player's gsis id as a sorted array of its digits (small: read with the pages' data, never per request);
    None when it cannot be read, and then no player is called unknown."""
    try:
        ids = _fetch_known()["gsis_id"]
    except Exception as exc:  # noqa: BLE001 - the pages stand without it
        log.warning("public nfl: the player ids are not readable (%s)", type(exc).__name__)
        return None
    out = np.array(sorted({int(g[3:]) for g in ids if isinstance(g, str) and GSIS.fullmatch(f"/player/{g}")}), dtype=np.int32)
    return out if out.size else None


def data() -> Data | None:
    """The cached pages' data; None while the database cannot be read (tried again after ``FAIL_TTL``)."""
    hit = _cache.get(_KEY)
    if hit is not None:
        return hit[1]
    with _load_lock:
        hit = _cache.get(_KEY)
        if hit is not None:
            return hit[1]
        try:
            got = build(_fetch())
        except Exception as exc:  # noqa: BLE001 - DataNotReady, psycopg errors, a pool timeout: no pages, retried later
            log.warning("public nfl: the season stats are not readable (%s)",
                        str(exc).splitlines()[0] if str(exc) else type(exc).__name__)
            _cache.put(_KEY, ("fail", None), ttl=FAIL_TTL)
            return None
        if got is not None:
            got.known = _known()
        _cache.put(_KEY, ("ok", got), ttl=TTL if got is not None else FAIL_TTL)
        return got


def reset() -> None:
    _cache.clear()


# ------------------------------------------------------------------ words
def _through_words(d: Data, season: int) -> str:
    wk = d.through.get(season, (None, None))[0]
    return f"through week {wk} of the {season} regular season" if wk else f"the {season} regular season"


def _in_words(d: Data, season: int) -> str:
    """The same after a count: "points through week 16 of …" while it is played, "points in the 2025 …" once it is over."""
    words = _through_words(d, season)
    return words if words.startswith("through") else f"in {words}"


def _height(inches: float | None) -> str:
    if inches is None or inches <= 0:
        return M.DASH
    n = int(round(inches))
    return M.esc(f"{n // 12} ft {n % 12} in")


def _age(born: date | None, on: str | None) -> str:
    if born is None or on is None:
        return M.DASH
    t = date.fromisoformat(on)
    years = t.year - born.year - ((t.month, t.day) < (born.month, born.day))
    return M.esc(f"{years} (on {on})")


def _draft(b: dict) -> str:
    y, r, p = b["draft_year"], b["draft_round"], b["draft_pick"]
    if y is None or r is None or p is None:
        return M.DASH
    by = f" by {b['draft_team']}" if b["draft_team"] else ""
    return M.esc(f"{y} round {r}, pick {p}{by}")


def _n(v: Any, digits: int = 0) -> str:
    return M.num(_f(v), digits)


def _pct(v: Any) -> str:
    return M.num(_f(v), 1, pct=True)


def _team_text(v: Any) -> str:
    t = _s(v)
    return M.esc(", ".join(team_label(x) or x for x in t.split(","))) if t else M.DASH


def _plain_pct(v: Any) -> str | None:
    f = _f(v)
    return None if f is None else f"{f * 100:.1f}%"


def _plain(v: Any, digits: int = 0) -> str | None:
    f = _f(v)
    return None if f is None else f"{f:,.{digits}f}"


# ------------------------------------------------------------------ columns per position
# (heading, kind, cell(row) -> escaped HTML)
POINTS = [("PPR pts", "num", lambda r: _n(r.get("nflverse_fantasy_points_ppr"), 1)),
          ("PPR/G", "num", lambda r: _n(r.get("nflverse_ppr_per_game"), 1))]
STAT_COLUMNS: dict[str, list] = {
    "QB": [("G", "num", lambda r: _n(r.get("games_played"))),
           ("Att", "num", lambda r: _n(r.get("attempts"))),
           ("Cmp%", "num", lambda r: _pct(r.get("completion_rate"))),
           ("Pass yds", "num", lambda r: _n(r.get("passing_yards"))),
           ("Pass TD", "num", lambda r: _n(r.get("passing_tds"))),
           ("INT", "num", lambda r: _n(r.get("passing_interceptions"))),
           ("Y/A", "num", lambda r: _n(r.get("yards_per_attempt"), 2)),
           ("Carries", "num", lambda r: _n(r.get("carries"))),
           ("Rush yds", "num", lambda r: _n(r.get("rushing_yards"))),
           ("Rush TD", "num", lambda r: _n(r.get("rushing_tds")))],
    "RB": [("G", "num", lambda r: _n(r.get("games_played"))),
           ("Carries", "num", lambda r: _n(r.get("carries"))),
           ("Rush yds", "num", lambda r: _n(r.get("rushing_yards"))),
           ("YPC", "num", lambda r: _n(r.get("yards_per_carry"), 2)),
           ("Rush TD", "num", lambda r: _n(r.get("rushing_tds"))),
           ("Carry share", "num", lambda r: _pct(r.get("carry_share"))),
           ("Targets", "num", lambda r: _n(r.get("targets"))),
           ("Rec", "num", lambda r: _n(r.get("receptions"))),
           ("Rec yds", "num", lambda r: _n(r.get("receiving_yards"))),
           ("Target share", "num", lambda r: _pct(r.get("target_share")))],
}
STAT_COLUMNS["WR"] = STAT_COLUMNS["TE"] = [
    ("G", "num", lambda r: _n(r.get("games_played"))),
    ("Targets", "num", lambda r: _n(r.get("targets"))),
    ("Rec", "num", lambda r: _n(r.get("receptions"))),
    ("Rec yds", "num", lambda r: _n(r.get("receiving_yards"))),
    ("Rec TD", "num", lambda r: _n(r.get("receiving_tds"))),
    ("Target share", "num", lambda r: _pct(r.get("target_share"))),
    ("aDOT", "num", lambda r: _n(r.get("adot"), 1)),
    ("YPRR", "num", lambda r: _n(r.get("yards_per_route_run"), 2))]


def _cols(pos: str) -> list:
    """Games, then the fantasy points the board is ordered by (on a phone they are on the first screen), then the rest."""
    return STAT_COLUMNS[pos][:1] + POINTS + STAT_COLUMNS[pos][1:]


def _line_words(pos: str, r: dict) -> str:
    """A season line in words, only from the numbers shown (a missing number is left out, never written as 0)."""
    bits = [f"{_i(r.get('games_played')) or 0} games"]
    if pos == "QB":
        pairs = [(_plain(r.get("passing_yards")), "passing yards"), (_plain(r.get("passing_tds")), "passing TD"),
                 (_plain(r.get("passing_interceptions")), "INT"), (_plain(r.get("rushing_yards")), "rushing yards")]
    elif pos == "RB":
        pairs = [(_plain(r.get("carries")), "carries"), (_plain(r.get("rushing_yards")), "rushing yards"),
                 (_plain_pct(r.get("carry_share")), "carry share"), (_plain(r.get("targets")), "targets")]
    else:
        pairs = [(_plain(r.get("targets")), "targets"), (_plain_pct(r.get("target_share")), "target share"),
                 (_plain(r.get("receiving_yards")), "receiving yards"), (_plain(r.get("receiving_tds")), "TD")]
    bits += [f"{v} {w}" for v, w in pairs if v is not None]
    ppr, pg = _plain(r.get("nflverse_fantasy_points_ppr"), 1), _plain(r.get("nflverse_ppr_per_game"), 1)
    if ppr is not None:
        bits.append(f"{ppr} PPR points" + (f" ({pg} per game)" if pg is not None else ""))
    return ", ".join(bits)


def _methodology(d: Data) -> str:
    return M.section("How these numbers are made", "".join([
        M.p("PPR points are nflverse's full-PPR fantasy points (one point per reception on nflverse's standard "
            "scoring; kicking is not included). PPR/G divides them by games played (games in which the player "
            "recorded a snap, a pass, a carry or a target)."),
        M.p("Target share is targets divided by the team's targets, and carry share is carries divided by the team's "
            "carries, both counted over the games the player appeared in. aDOT is receiving air "
            "yards divided by targets. YPRR is receiving yards per route run, shown only where a licensed route feed "
            "has been imported; a dash means the number is not available, not zero."),
        M.p(f"Regular season only. Seasons shown: {', '.join(str(s) for s in d.seasons)}; the newest is "
            f"{_through_words(d, d.current)}."),
    ]), "method")


def _source(d: Data, season: int) -> str:
    return M.source_line(SOURCE_NAME, SOURCE_URL, licence=SOURCE_LICENCE, date=d.through.get(season, (None, None))[1],
                         note=f"Statistics {_through_words(d, season)}.")


def _board_path(season: int, pos: str) -> str:
    return f"/nfl/{season}/{pos.lower()}"


# ------------------------------------------------------------------ pages
def _hub(d: Data) -> Page:
    items = []
    for season in reversed(d.seasons):
        links = [M.link(_board_path(season, pos), f"{season} {POSITION_PLURAL[pos]}") for pos in POSITIONS]
        items.append(M.esc(f"{season} ({_through_words(d, season)}): ") + " · ".join(links))
    n_profiles = len(d.eligible)
    body = "".join([
        M.p(f"Regular-season statistics and full-PPR fantasy points for NFL quarterbacks, running backs, wide "
            f"receivers and tight ends, {d.seasons[0]}–{d.current}. Each leaderboard lists the top {TOP_N} players at "
            f"the position with at least {MIN_GAMES} games, by PPR points; {n_profiles:,} players have a profile page."),
        M.section("Season leaderboards", M.ul(items), "leaderboards"),
        M.section("Columns", M.dl([
            ("PPR pts", M.esc("nflverse full-PPR fantasy points")),
            ("Target share", M.esc("targets ÷ team targets in the games he played")),
            ("Carry share", M.esc("carries ÷ team carries in the games he played")),
            ("aDOT", M.esc("average depth of target: receiving air yards ÷ targets")),
            ("YPRR", M.esc("receiving yards per route run (only with a licensed route feed; otherwise —)")),
            ("Y/A, YPC", M.esc("passing yards per attempt; rushing yards per carry")),
        ]), "columns"),
        _methodology(d),
        M.p_html("More: " + " · ".join([M.link("/rankings", "weekly rankings"),
                                        M.link("/dynasty/rankings/superflex", "Superflex dynasty rankings"),
                                        M.link("/research", "research")])),
        _source(d, d.current),
    ])
    return Page(path="/nfl", family=FAMILY,
                title=f"NFL Player Stats & Fantasy Leaders by Season and Position | {blog.APP_NAME}",
                description=(f"NFL regular-season stats and full-PPR fantasy points for QB, RB, WR and TE, "
                             f"{d.seasons[0]}–{d.current}, {_through_words(d, d.current)}."),
                h1="NFL player stats and fantasy leaders", body=body,
                breadcrumbs=[("Home", "/home"), ("NFL player stats", "/nfl")],
                updated=d.through.get(d.current, (None, None))[1])


def _board(d: Data, season: int, pos: str) -> Page:
    rows = d.boards.get((season, pos), [])
    word = POSITION_WORDS[pos]
    cols = [("Rank", "num"), ("Player", "text"), ("Team", "text")] + [(h, k) for h, k, _ in _cols(pos)]
    cells, items = [], []
    for i, r in enumerate(rows, 1):
        g = r["gsis_id"]
        name = d.bio[g]["name"]
        who = M.link(f"/player/{g}", name) if g in d.eligible else M.esc(name)
        cells.append([M.esc(i), who, _team_text(r.get("teams"))] + [f(r) for _, _, f in _cols(pos)])
        li = {"@type": "ListItem", "position": i, "name": name}
        if g in d.eligible:
            li["url"] = config.url(f"/player/{g}")
        items.append(li)
    others = [M.link(_board_path(s, pos), f"{s} {POSITION_PLURAL[pos]}") for s in reversed(d.seasons) if s != season]
    others += [M.link(_board_path(season, p), f"{season} {POSITION_PLURAL[p]}") for p in POSITIONS if p != pos]
    if rows:
        lead = rows[0]
        intro = (f"The {len(rows)} {POSITION_PLURAL[pos]} with the most full-PPR fantasy points "
                 f"{_in_words(d, season)} (at least {MIN_GAMES} games). Leader: {d.bio[lead['gsis_id']]['name']}, "
                 f"{_line_words(pos, lead)}.")
        table = M.table(cols, cells, caption=f"{season} {word} leaders by PPR points (top {len(rows)} shown; the full "
                                                f"list is in the app)", row_header=1)
    else:
        intro = f"No {word.lower()} has played {MIN_GAMES} games yet {_in_words(d, season)}."
        table = ""
    body = "".join([
        M.p(intro), table,
        M.section("Other leaderboards", M.ul(others + [M.link("/nfl", "all NFL leaderboards")]), "more"),
        M.p_html("Rankings: " + " · ".join([M.link("/rankings", "weekly rankings"),
                                            M.link("/dynasty/rankings/superflex", "Superflex dynasty rankings"),
                                            M.link("/research", "research")])),
        _methodology(d), _source(d, season),
    ])
    if rows:
        lead = rows[0]
        desc = (f"{season} {word} stats and fantasy leaders, {_through_words(d, season)}: top {len(rows)} by PPR "
                f"points. Leader {d.bio[lead['gsis_id']]['name']}, "
                f"{_plain(lead.get('nflverse_fantasy_points_ppr'), 1) or '—'} points.")
    else:
        desc = f"{season} {word} stats and fantasy leaders, {_through_words(d, season)}."
    return Page(path=_board_path(season, pos), family=FAMILY,
                title=f"{season} {word} Stats & Fantasy Leaders | {blog.APP_NAME}",
                description=desc, h1=f"{season} {word.lower()} stats and fantasy leaders", body=body,
                breadcrumbs=[("Home", "/home"), ("NFL player stats", "/nfl"),
                             (f"{season} {POSITION_PLURAL[pos]}", _board_path(season, pos))],
                jsonld=[{"@type": "ItemList", "name": f"{season} {word} leaders by PPR points",
                         "numberOfItems": len(items), "itemListElement": items}] if items else [],
                updated=d.through.get(season, (None, None))[1], indexable=bool(rows), in_sitemap=bool(rows))


def _by_name(d: Data, g: str) -> tuple[str, str]:
    return M.slug(d.bio[g]["name"]), g


def _team_of(d: Data, g: str) -> str | None:
    b = d.bio[g]
    return team_label(b["team"]) if b["on_team"] else None


def directory() -> str:
    """Every published profile as a link, by position and name: /players's list, so none is without a link (a leaderboard
    holds the top ``TOP_N`` only). Empty while the data cannot be read."""
    d = data()
    if d is None:
        return ""
    out = []
    for pos in POSITIONS:
        ids = sorted((g for g in d.eligible if d.bio[g]["position"] == pos), key=lambda g: _by_name(d, g))
        if ids:
            items = [M.link(f"/player/{g}", d.bio[g]["name"]) + (M.esc(f", {t}") if (t := _team_of(d, g)) else "") for g in ids]
            out.append(M.section(f"All {POSITION_PLURAL[pos]} ({len(ids)})", M.ul(items), pos.lower()))
    return "".join(out)


def _teammates(d: Data, g: str) -> str:
    """The other published players of his team now, as links; nothing for a player on no team."""
    team = _team_of(d, g)
    if not team:
        return ""
    ids = sorted((x for x in d.eligible if x != g and _team_of(d, x) == team),
                 key=lambda x: (POSITIONS.index(d.bio[x]["position"]), *_by_name(d, x)))
    links = [M.link(f"/player/{x}", d.bio[x]["name"]) + M.esc(f" ({d.bio[x]['position']})") for x in ids]
    return M.section(f"More {team} players", M.p_html(" · ".join(links)), "team") if links else ""


def _profile(d: Data, g: str) -> Page:
    b = d.bio[g]
    rows = d.rows[g]
    pos, name, last = b["position"], b["name"], team_label(b["team"])
    team = last if b["on_team"] else None
    latest = rows[-1]
    upd = d.through.get(latest["season"], (None, None))[1]
    facts = [("Position", M.esc(pos)), ("Team", M.esc(team)) if team or not last else ("Last team", M.esc(last)),
             ("Age", _age(b["birth_date"], upd)),
             ("Height / weight", _height(b["height"]) + M.esc(" / ")
              + (M.esc(f"{int(round(b['weight']))} lb") if b["weight"] else M.DASH)),
             ("College", M.esc(b["college"]) if b["college"] else M.DASH), ("Draft", _draft(b))]
    cols = [("Season", "text"), ("Team", "text")] + [(h, k) for h, k, _ in _cols(pos)]
    cells = [[M.esc(r["season"]), _team_text(r.get("teams"))] + [f(r) for _, _, f in _cols(pos)] for r in rows]
    boards = [M.link(_board_path(s, pos), f"{s} {POSITION_PLURAL[pos]} leaderboard") for s in reversed(d.seasons)]
    latest_words = f"{latest['season']} ({_through_words(d, latest['season'])}): {_line_words(pos, latest)}."
    body = "".join([
        M.dl(facts),
        M.p(f"Latest season, {latest_words}"),
        M.section("Season by season (regular season)",
                  M.table(cols, cells, caption=f"{name}: regular-season statistics", row_header=0), "seasons"),
        _teammates(d, g),
        M.section("Related", M.ul(boards + [M.link("/rankings", "Weekly rankings"),
                                            M.link("/dynasty/rankings/superflex", "Superflex dynasty rankings"),
                                            M.link("/research", "Research"),
                                            M.link("/nfl", "All NFL leaderboards"),
                                            M.link("/players", "All players")]), "related"),
        _methodology(d), _source(d, latest["season"]),
    ])
    person: dict[str, Any] = {"@type": "Person", "name": name}
    if team:
        person["affiliation"] = {"@type": "SportsTeam", "name": team}
    h1 = f"{name} — {pos}, {team}" if team else f"{name} — {pos}"
    wk = d.through.get(latest["season"], (None, None))[0]
    desc = (f"{name} ({pos}{', ' + team if team else ''}) {latest['season']}"
            f"{f' through week {wk}' if wk else ''}: {_line_words(pos, latest)}.")
    if len(desc) > 200:
        desc = desc[:197].rsplit(",", 1)[0] + "…"
    return Page(path=f"/player/{g}", family=FAMILY,
                title=f"{name} Stats & Fantasy Profile ({pos}{', ' + team if team else ''}) | {blog.APP_NAME}",
                description=desc, h1=h1, body=body, og_type="profile",
                breadcrumbs=[("Home", "/home"), ("NFL player stats", "/nfl"),
                             (f"{latest['season']} {POSITION_PLURAL[pos]}", _board_path(latest["season"], pos)),
                             (name, f"/player/{g}")],
                jsonld=[{"@type": "ProfilePage", "mainEntity": person}], updated=upd)


# ------------------------------------------------------------------ the family interface
def _is_player(d: Data, g: str) -> bool:
    if g in d.rows or d.known is None:
        return True
    n = int(g[3:])
    i = int(np.searchsorted(d.known, n))
    return i < d.known.size and int(d.known[i]) == n


def unpublished_player(path: str) -> bool:
    """A player's path with no page of its own while the pages can be read (the bare shell: nothing for an index)."""
    m = PLAYER.fullmatch(path)
    d = data() if m is not None else None
    return d is not None and m.group(1) not in d.eligible


def resolve(path: str, params: Mapping[str, str]) -> Page | None:
    m = GSIS.fullmatch(path)
    if m is not None:
        d = data()
        if d is None or m.group(1) not in d.eligible:
            if d is not None and not _is_player(d, m.group(1)):
                raise PageNotFound(path)
            return None                                 # the IP-5 share shell answers (the web app shows him)
        return _profile(d, m.group(1))
    m = PLAYER.fullmatch(path)
    if m is not None:                                   # a team defense's card or an MFL team unit; else no player's id
        if unitcard.unit_code(m.group(1)) is None and MFL_UNIT.fullmatch(m.group(1)) is None:
            raise PageNotFound(path)
        return None
    if path != "/nfl" and not path.startswith("/nfl/"):
        return None
    d = data()
    if d is None:
        return None                                     # the database is not readable now: the plain shell, 200
    if path == "/nfl":
        return _hub(d)
    b = BOARD.fullmatch(path)
    if b is None or not b.group(1).isdigit() or b.group(2).upper() not in POSITIONS:
        raise PageNotFound(path)
    season, pos = int(b.group(1)), b.group(2).upper()
    if season not in d.seasons:
        raise PageNotFound(path)
    return _board(d, season, pos)


def entries() -> list[Entry]:
    d = data()
    if d is None:
        return []
    out = [Entry("/nfl", FAMILY, d.through.get(d.current, (None, None))[1], True)]
    for season in d.seasons:
        for pos in POSITIONS:
            if d.boards.get((season, pos)):
                out.append(Entry(_board_path(season, pos), FAMILY, d.through.get(season, (None, None))[1], True))
    for g in sorted(d.eligible):
        out.append(Entry(f"/player/{g}", FAMILY, d.through.get(d.rows[g][-1]["season"], (None, None))[1], True))
    return out
