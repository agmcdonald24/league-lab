"""DY-8b: the Film Room's reads (docs/FILM_ROOM.md § API). Postgres only — the public projections the app role may
SELECT (``film.published_nfl``, ``film.published_prospect``) plus ``prospects.board`` and
``analytics.player_id_map``; no YouTube call, no private ``film`` table, never a name join. Every item is a FilmItem
(``film_items.py``).

``GET /api/film?level=nfl|college&season=&week=&position=&player=&q=&type=highlights|game|season&channel=&page=&per_page=``
→ ``{available, level, items, total, page, per_page, facets {seasons, weeks, positions, channels [{channel_id,
channel}]}, latest {season, week} | null, words}``.

* ``level`` nfl (default) reads ``film.published_nfl``; college reads ``film.published_prospect`` joined to the visible
  ``prospects.board`` rows (name, position, school — ``player.team`` and ``team`` carry the school there).
* ``player``: a gsis id (nfl) or a board athlete id (college). ``q``: case-insensitive over player name, team, opponent,
  channel and title (’ is read as '). ``type``: highlights (coverage) | season (a season / multi-game reel that is not
  highlights) | game (the rest). ``channel``: a ``UC…`` channel id. A malformed filter answers 400 in words.
* ``per_page`` 1–50 (default 24, larger is clamped); ``page`` from 1.
* Facets are over the whole level, never the page: ``seasons`` (newest first), ``positions``, ``channels`` (by name),
  and ``weeks`` — the weeks of the ``season`` filter, or of ``latest.season`` without one (ascending).
* ``latest``: the newest (season, week) with film at this level (nfl: the latest NFL week with film); null when none.
* Order: nfl newest game first (season, week, game date), then the editor's featured priority, then the newest upload;
  college newest season first, then featured priority, then the newest upload.
* Two statements per answer at most: the page (its total by a window count) and the level's facets (cached apart).

``GET /api/player/{gsis_id}/film?season=`` → ``{available, gsis_id, season, seasons, items, games {game_id: [video_id]},
college {class_year, athlete_id, path} | null, words}``: a malformed gsis id is 404; ``season`` defaults to the latest
season with film; items newest game first. ``college`` only when exactly one visible board row carries the Sleeper id
``analytics.player_id_map`` gives this gsis id (and that Sleeper id maps to no other gsis id); ``path`` is the
prospect's canonical page (``/prospects/<class>/<athlete id>-<slug>``).

No film schema or view yet (a database before DY-8b) → 200 ``{available: false, words}``; the rest of the site is
unaffected. Cached five minutes per answer in ``memo`` regions ``film_list`` / ``film_facets`` / ``film_player``
(an unavailable answer one minute); ``prospects.clear()`` (the film invalidation hook) drops them with the prospect
caches.
"""

from __future__ import annotations

import logging
import re

import psycopg
from fastapi import APIRouter, Response
from fastapi.responses import JSONResponse
from league_lab import memo

from . import db
from . import film_items as FI
from .main import _json

log = logging.getLogger("league_lab_api.film_api")

router = APIRouter()
TTL_S = 300.0
RETRY_S = 60.0
PER_PAGE = 24
MAX_PER_PAGE = 50
MAX_PAGE = 1000
LEVELS = ("nfl", "college")
TYPES = ("highlights", "game", "season")
_ATHLETE = re.compile(r"^[A-Za-z0-9_-]{1,24}$")
_POSITION = re.compile(r"^[A-Z]{1,4}$")
UNAVAILABLE_WORDS = "The film room is not available right now."
EMPTY_WORDS = "No film here yet."
NO_MATCH_WORDS = "No film matches these filters."
NO_FILM_WORDS = "No film of him yet."

_list_cache = memo.region("film_list", ttl=TTL_S, max_entries=256)
_facet_cache = memo.region("film_facets", ttl=TTL_S, max_entries=4)
_player_cache = memo.region("film_player", ttl=TTL_S, max_entries=512)


class BadFilter(ValueError):
    """A malformed filter value: 400 in words."""


# ---- the two levels: the same column names out of each, so one item builder and one filter builder serve both
NFL_FROM = "film.published_nfl f"
NFL_BASE = ("f.gsis_id, null::int as class_year, null::text as athlete_id, f.name, f.position, f.team, f.season, "
            "f.phase, f.week, f.game_id, f.game_date, f.opponent, f.video_id, f.scope, f.coverage, f.coverage_verified, "
            "f.featured_priority, f.title, f.channel_title, f.channel_id, f.published_at, f.duration_s, f.embed, f.markers")
NFL_ORDER = ("f.season desc nulls last, f.week desc nulls last, f.game_date desc nulls last, "
             "f.featured_priority nulls last, f.published_at desc nulls last, f.video_id, f.gsis_id")
COLLEGE_FROM = ("film.published_prospect f join prospects.board b "
                "on b.class_year = f.class_year and b.athlete_id = f.athlete_id and not b.hidden")
COLLEGE_BASE = ("null::text as gsis_id, f.class_year, f.athlete_id, b.name, b.position, b.school as team, f.season, "
                "f.phase, f.week as week, f.game_id, null::date as game_date, f.opponent, f.video_id, f.scope, f.coverage, "
                "f.coverage_verified, f.featured_priority, f.title, f.channel_title, f.channel_id, f.published_at, "
                "f.duration_s, f.embed, f.markers")
COLLEGE_ORDER = ("f.season desc nulls last, f.featured_priority nulls last, f.published_at desc nulls last, "
                 "f.video_id, f.class_year, f.athlete_id")
VIEW = {"nfl": "published_nfl", "college": "published_prospect"}
# round 3's columns (the pipeline appends them to both views): read only when the view has them, else these defaults
EXTRA = {"source_priority": "null::int", "playback": "null::text", "angle": "null::text", "tags": "null::text[]"}
# DY-11 (docs/COLLEGE_FILM.md § 2): film.published_prospect appends the scan's classification and game match; read
# only when the view has them (before the migration: null, and every item keeps its DY-8b section)
COLLEGE_EXTRA = {"clip_kind": "null::text", "match_reason": "null::text"}
COLS_SQL = ("select table_name, column_name from information_schema.columns "
            "where table_schema = 'film' and table_name in ('published_nfl', 'published_prospect', 'published_pin')")
LEVEL = {
    "nfl": {"from": NFL_FROM, "base": NFL_BASE, "order": NFL_ORDER, "name": "f.name", "team": "f.team",
            "position": "f.position", "player": "f.gsis_id", "school": None, "class_year": None},
    "college": {"from": COLLEGE_FROM, "base": COLLEGE_BASE, "order": COLLEGE_ORDER, "name": "b.name",
                "team": "b.school", "position": "b.position", "player": "f.athlete_id", "school": "b.school",
                "class_year": "f.class_year"},
}
# the college view as DY-8 shipped it had no week: read with a null week until the DY-8b view is on the database
_NO_WEEK = ("f.week", "null::int")
_cols_cache = memo.region("film_cols", ttl=TTL_S, max_entries=2)


def view_columns() -> dict[str, set[str]]:
    """{view: its columns} of the two published views (information_schema, read once per five minutes); {} when it
    cannot be read — every round 3 column then takes its default."""
    got = _cols_cache.get("cols")
    if got is None:
        try:
            df = db.query(COLS_SQL, ())
            got = {}
            for t, c in zip(df["table_name"], df["column_name"], strict=False):
                got.setdefault(str(t), set()).add(str(c))
        except (psycopg.Error, db.DataNotReady, KeyError) as exc:
            log.info("film: no column list (%s)", type(exc).__name__)
            got = {}
        _cols_cache.put("cols", got)
    return got


def cols(level: str) -> str:
    """The level's select list: the base columns plus round 3's, each the view's own when it has it."""
    have = view_columns().get(VIEW[level], set())
    more = {**EXTRA, **COLLEGE_EXTRA} if level == "college" else EXTRA
    extra = ", ".join(f"f.{c}" if c in have else f"{d} as {c}" for c, d in more.items())
    base = LEVEL[level]["base"]
    if level == "college" and "game_date" in have:
        base = base.replace("null::date as game_date", "f.game_date")
    return f"{base}, {extra}"


def college_cols(prefix: str = "") -> str:
    """DY-11's columns of film.published_prospect as a select list (``clip_kind, match_reason, game_date``), each the
    view's own when it has it, else null: one place for every reader of the college view."""
    have = view_columns().get("published_prospect", set())
    out = [f"{prefix}{c}" if c in have else f"{d} as {c}" for c, d in COLLEGE_EXTRA.items()]
    out.append(f"{prefix}game_date" if "game_date" in have else "null::date as game_date")
    return ", ".join(out)


def round3_cols(prefix: str = "") -> str:
    """Round 3's columns of film.published_prospect (``source_priority, playback, angle, tags``), defaults when absent."""
    have = view_columns().get("published_prospect", set())
    return ", ".join(f"{prefix}{c}" if c in have else f"{d} as {c}" for c, d in EXTRA.items())


def _sql_page(level: str, where: str) -> str:
    L = LEVEL[level]
    return (f"select {cols(level)}, count(*) over () as total_n from {L['from']} where {where} "
            f"order by {L['order']} limit %s offset %s")


def _sql_count(level: str, where: str) -> str:
    return f"select count(*) as n from {LEVEL[level]['from']} where {where}"


# an NFL row's season is a real NFL season only when its game id says the same season ("2026_15_SF_LAC" → 2026): the
# season facet, the weeks and `latest` come from those rows only (a reel titled with next year's date, or a January
# title read as the next calendar year, stays listable but never invents a season option)
GAME_SEASON = ("(case when split_part(f.game_id, '_', 1) ~ '^[0-9]{4}$' "
               "then split_part(f.game_id, '_', 1)::int end) is not distinct from f.season and f.game_id is not null")


def _sql_facets(level: str) -> str:
    L = LEVEL[level]
    cy = L["class_year"] or "null::int"
    school = L["school"] or "null::text"
    has_game = GAME_SEASON if level == "nfl" else "true"
    return (f"select f.season, f.week as week, {L['position']} as position, f.channel_id, f.channel_title, f.opponent, "
            f"f.coverage, {cy} as class_year, {school} as school, ({has_game}) as has_game, count(*) as n "
            f"from {L['from']} group by 1, 2, 3, 4, 5, 6, 7, 8, 9, 10")


def _sql_players(level: str) -> str:
    """One row per (season, player) at this level: the facet's player picker (id, name, position, team or school —
    his latest team that season)."""
    L = LEVEL[level]
    pid = "f.gsis_id" if level == "nfl" else "f.class_year::text || ':' || f.athlete_id"
    when = "f.game_date desc nulls last, f.week desc nulls last" if level == "nfl" else "f.week desc nulls last"
    return (f"select distinct on (f.season, {pid}) f.season, {pid} as id, {L['name']} as name, "
            f"{L['position']} as position, {L['team']} as team_or_school from {L['from']} "
            f"where {pid} is not null order by f.season, {pid}, {when}, f.published_at desc nulls last")


_players_cache = memo.region("film_players", ttl=TTL_S, max_entries=4)


def players_facet(level: str, season: int | None) -> list[dict]:
    """[{id, name, position, team_or_school}] of ``season`` (the season filter, else the latest), by name; [] when it
    cannot be read (the rest of the answer does not depend on it)."""
    rows = _players_cache.get(level)
    if rows is None:
        try:
            rows = _query(_sql_players(level), ()).to_dict("records")
        except (psycopg.Error, db.DataNotReady) as exc:
            log.info("film: no player facet (%s)", type(exc).__name__)
            return []
        _players_cache.put(level, rows)
    by: dict[str, tuple[int, dict]] = {}          # one per player (no season: his newest season's row)
    for r in rows:
        sea = FI.i(r["season"])
        if season is not None and sea != season:
            continue
        pid = FI.s(r["id"])
        if pid and (pid not in by or (sea or 0) > by[pid][0]):
            by[pid] = (sea or 0, {"id": pid, "name": FI.s(r["name"]), "position": FI.s(r["position"]),
                                  "team_or_school": FI.s(r["team_or_school"])})
    return sorted((x for _s, x in by.values()), key=lambda x: ((x["name"] or "").lower(), x["id"]))


def player_sql() -> str:
    return f"select {cols('nfl')} from {NFL_FROM} where f.gsis_id = %s order by {NFL_ORDER}"


COLLEGE_LINK_SQL = """
select b.class_year, b.athlete_id, b.name
  from analytics.player_id_map m
  join prospects.board b on b.sleeper_id = m.sleeper_id and not b.hidden
 where m.gsis_id = %s
   and m.sleeper_id is not null
   and (select count(distinct m2.gsis_id) from analytics.player_id_map m2 where m2.sleeper_id = m.sleeper_id) = 1
"""
_CANON = re.compile(r"^([0-9]{4}):([A-Za-z0-9_-]{1,24})$")
_PHASE = re.compile(r"^[a-z]{1,12}$")
_COVERAGE = re.compile(r"^[a-z_]{1,24}$")
NORM_SQL = "lower(regexp_replace(btrim({col}), '\\s+', ' ', 'g'))"


def norm_name(v: str | None) -> str | None:
    """An opponent or school as the filter compares it: trimmed, inner spaces collapsed, lower case ("Texas" and
    "Texas State" stay two values)."""
    if v is None:
        return None
    x = " ".join(str(v).replace("\u2019", "'").split()).lower()
    return x or None


def _norm_q(q: str) -> str:
    return q.replace("\u2019", "'").replace("\u2018", "'").strip().lower()


def _like(q: str) -> str:
    esc = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{esc}%"


def filters(level: str, *, season: int | None = None, week: int | None = None, position: str | None = None,
            player: str | None = None, q: str | None = None, type: str | None = None,
            channel: str | None = None, opponent: str | None = None, school: str | None = None,
            class_year: int | None = None, phase: str | None = None, coverage: str | None = None,
            ids_in: list[str] | None = None, ids_out: list[str] | None = None) -> tuple[str, tuple, dict]:
    """The WHERE clause (parameterised: values only ever in the params), its params, and the normalised filters.
    ``ids_in`` / ``ids_out``: a league scope's gsis ids (never echoed in the filters)."""
    L = LEVEL[level]
    where: list[str] = []
    params: list = []
    norm: dict = {}
    if season is not None:
        if not 2000 <= season <= 2100:
            raise BadFilter("season is a year")
        where.append("f.season = %s")
        params.append(season)
        norm["season"] = season
    if week is not None:
        if not 0 <= week <= 30:
            raise BadFilter("week is 0 to 30")
        where.append("f.week = %s")
        params.append(week)
        norm["week"] = week
    if position:
        pos = position.strip().upper()
        if not _POSITION.match(pos):
            raise BadFilter("position is QB, RB, WR, TE …")
        where.append(f"{L['position']} = %s")
        params.append(pos)
        norm["position"] = pos
    if player:
        pid = player.strip()
        if level == "nfl":
            if not FI.GSIS_ID.match(pid):
                raise BadFilter("player is a gsis id (00-0012345)")
            where.append("f.gsis_id = %s")
            params.append(pid)
        else:
            m = _CANON.match(pid)
            if m:
                where.append("f.class_year = %s and f.athlete_id = %s")
                params.extend([int(m.group(1)), m.group(2)])
            elif _ATHLETE.match(pid):
                where.append("f.athlete_id = %s")
                params.append(pid)
            else:
                raise BadFilter("player is CLASS:ATHLETE (2027:5079720) or a board athlete id")
        norm["player"] = pid
    if q and q.strip():
        qq = _norm_q(q)[:80]
        hay = (f"concat_ws(' ', {L['name']}, {L['team']}, f.opponent, f.channel_title, f.title)")
        where.append(f"replace(replace(lower({hay}), chr(8217), chr(39)), chr(8216), chr(39)) like %s escape '\\'")
        params.append(_like(qq))
        norm["q"] = qq
    if type:
        t = type.strip().lower()
        if t not in TYPES:
            raise BadFilter("type is highlights, game or season")
        if t == "highlights":
            where.append("f.coverage = 'highlights'")
        elif t == "season":
            where.append("coalesce(f.coverage, '') <> 'highlights' and f.scope in ('season', 'multi_game')")
        else:
            where.append("coalesce(f.coverage, '') <> 'highlights' and coalesce(f.scope, '') not in ('season', 'multi_game')")
        norm["type"] = t
    if channel:
        c = FI.valid_channel(channel.strip())
        if c is None:
            raise BadFilter("channel is a YouTube channel id (UC…)")
        where.append("f.channel_id = %s")
        params.append(c)
        norm["channel"] = c
    if opponent is not None and opponent.strip():
        o = norm_name(opponent[:80])
        where.append(f"{NORM_SQL.format(col='f.opponent')} = %s")
        params.append(o)
        norm["opponent"] = o
    if school is not None and school.strip():
        if L["school"] is None:
            raise BadFilter("school is a college filter (level=college)")
        sc = norm_name(school[:80])
        where.append(f"{NORM_SQL.format(col=L['school'])} = %s")
        params.append(sc)
        norm["school"] = sc
    if class_year is not None:
        if L["class_year"] is None:
            raise BadFilter("class_year is a college filter (level=college)")
        if not 2000 <= class_year <= 2100:
            raise BadFilter("class_year is a year")
        where.append("f.class_year = %s")
        params.append(class_year)
        norm["class_year"] = class_year
    if phase:
        ph = phase.strip().lower()
        if not _PHASE.match(ph):
            raise BadFilter("phase is regular, post …")
        where.append("f.phase = %s")
        params.append(ph)
        norm["phase"] = ph
    if coverage:
        cv = coverage.strip().lower()
        if not _COVERAGE.match(cv):
            raise BadFilter("coverage is every_target, highlights …")
        where.append("f.coverage = %s")
        params.append(cv)
        norm["coverage"] = cv
    if ids_in is not None:
        where.append("f.gsis_id = any(%s)")
        params.append(sorted(set(ids_in)))
    if ids_out is not None:
        where.append("not (f.gsis_id = any(%s))")
        params.append(sorted(set(ids_out)))
    return (" and ".join(where) or "true"), tuple(params), norm


def _query(sql: str, params: tuple):
    """db.query with the college view's missing week read as null (a database before DY-8b)."""
    try:
        return db.query(sql, params)
    except psycopg.errors.UndefinedColumn as exc:
        if "week" not in str(exc) or _NO_WEEK[0] not in sql:
            raise
        return db.query(sql.replace("f.week as week", "null::int as week").replace(*_NO_WEEK), params)


def _who(d: dict, level: str) -> dict:
    team = FI.s(d.get("team"))
    return FI.player(gsis_id=FI.s(d.get("gsis_id")), class_year=FI.i(d.get("class_year")),
                     athlete_id=FI.s(d.get("athlete_id")), name=FI.s(d.get("name")), position=FI.s(d.get("position")),
                     team=team if level == "nfl" else None, school=team if level == "college" else None)


def _items(rows: list[dict], level: str) -> list[dict]:
    out = (FI.film_item(d, level=level, who=_who(d, level)) for d in rows)
    return [x for x in out if x is not None]


def _facet_rows(level: str) -> list[dict]:
    rows = _facet_cache.get(level)
    if rows is None:
        rows = _query(_sql_facets(level), ()).to_dict("records")
        _facet_cache.put(level, rows)
    return rows


def _distinct_names(rows: list[dict], col: str) -> list[str]:
    """Exact choices: one per normalised value (its most common spelling), sorted; each is a valid filter value."""
    seen: dict[str, dict[str, int]] = {}
    for r in rows:
        v = FI.s(r.get(col))
        k = norm_name(v)
        if k:
            sp = " ".join(v.split())
            seen.setdefault(k, {})[sp] = seen.get(k, {}).get(sp, 0) + (FI.i(r.get("n")) or 0)
    out = [max(sp.items(), key=lambda kv: (kv[1], kv[0]))[0] for sp in seen.values()]
    return sorted(out, key=lambda x: (x.lower(), x))


def _facets(rows: list[dict], season: int | None) -> tuple[dict, dict | None]:
    """The level's facets and its latest (season, week). Seasons, weeks and latest come from rows whose season is a
    real one (``has_game``: an NFL row whose game id names the same season; every college row)."""
    real = [r for r in rows if r.get("has_game") is None or bool(r.get("has_game"))]
    seasons = sorted({FI.i(r["season"]) for r in real} - {None}, reverse=True)
    weeks_at = [(FI.i(r["season"]), FI.i(r["week"])) for r in real]
    known = [sw for sw in weeks_at if sw[0] is not None and sw[1] is not None]
    latest = max(known) if known else None
    pick = season if season is not None else (latest[0] if latest else None)
    weeks = sorted({w for s_, w in known if s_ == pick})
    positions = sorted({FI.s(r["position"]) for r in rows} - {None})
    chans: dict[str, str | None] = {}
    for r in rows:
        c = FI.valid_channel(r.get("channel_id"))
        if c and (c not in chans or not chans[c]):
            chans[c] = FI.s(r.get("channel_title"))
    channels = sorted(({"channel_id": k, "channel": v} for k, v in chans.items()),
                      key=lambda x: ((x["channel"] or "").lower(), x["channel_id"]))
    class_years = sorted({FI.i(r.get("class_year")) for r in rows} - {None}, reverse=True)
    coverages = sorted({FI.s(r.get("coverage")) for r in rows} - {None})
    return ({"seasons": seasons, "weeks": weeks, "positions": positions, "channels": channels,
             "opponents": _distinct_names(rows, "opponent"), "schools": _distinct_names(rows, "school"),
             "class_years": class_years, "coverages": coverages},
            {"season": latest[0], "week": latest[1]} if latest else None)


EMPTY_FACETS = {"seasons": [], "weeks": [], "positions": [], "channels": [], "opponents": [], "schools": [],
                "class_years": [], "coverages": [], "players": []}


def _unavailable(level: str, page: int, per_page: int) -> dict:
    return {"available": False, "level": level, "items": [], "total": 0, "page": page, "per_page": per_page,
            "facets": {k: list(v) for k, v in EMPTY_FACETS.items()}, "latest": None, "week_was_auto": False,
            "week_widened": False,
            "empty_hint": None, "words": UNAVAILABLE_WORDS}


def auto_week(flt: dict, auto: bool) -> tuple[dict, bool]:
    """A week that was only the screen's automatic default is dropped when a player is asked for (the season stays):
    (the filters to apply, whether the week was widened)."""
    if auto and flt.get("week") is not None and flt.get("player"):
        return {k: v for k, v in flt.items() if k != "week"}, True
    return flt, False


def all_weeks_hint(level: str, flt: dict, auto: bool, count_fn) -> dict | None:
    """An explicit week with a player that matched nothing: {"all_weeks": true} when the same filters without the week
    match something (the screen offers "Show all weeks for …"), else None."""
    if auto or flt.get("week") is None or not flt.get("player"):
        return None
    try:
        n = count_fn({k: v for k, v in flt.items() if k != "week"})
    except (psycopg.Error, db.DataNotReady):
        return None
    if not n:
        return None
    return {"all_weeks": True,
            "words": f"No film of this player in week {flt['week']}. Show all weeks to see his other games."}


def _count(level: str, flt: dict) -> int:
    where, params, _norm = filters(level, **flt)
    return int(_query(_sql_count(level, where), params).iloc[0]["n"])


def list_build(level: str, page: int, per_page: int, auto: bool = False, **flt) -> dict:
    flt, widened = auto_week(flt, auto)
    where, params, norm = filters(level, **flt)
    try:
        frows = _facet_rows(level)
        df = _query(_sql_page(level, where), params + (per_page, (page - 1) * per_page))
        rows = df.to_dict("records")
        if rows:
            total = int(rows[0]["total_n"])
        elif page > 1:                       # past the end: the window count has no row to ride on
            total = int(_query(_sql_count(level, where), params).iloc[0]["n"])
        else:
            total = 0
    except (psycopg.Error, db.DataNotReady) as exc:
        log.info("film: %s list not available (%s)", level, type(exc).__name__)
        return _unavailable(level, page, per_page)
    facets, latest = _facets(frows, norm.get("season"))
    facets["players"] = players_facet(level, norm.get("season", latest["season"] if latest else None))
    items = _items(rows, level)
    hint = all_weeks_hint(level, flt, auto, lambda f: _count(level, f)) if total == 0 else None
    words = None if items else (EMPTY_WORDS if not frows else NO_MATCH_WORDS)
    return {"available": True, "level": level, "items": items, "total": total, "page": page, "per_page": per_page,
            "facets": facets, "latest": latest, "filters": norm, "week_was_auto": bool(auto),
            "week_widened": widened, "empty_hint": hint, "words": words}


def norm_level(level: str | None) -> str:
    level = (level or "nfl").strip().lower()
    if level not in LEVELS:
        raise BadFilter("level is nfl or college")
    return level


def list_answer(level: str = "nfl", page: int = 1, per_page: int = PER_PAGE, auto_week: bool = False, **flt) -> dict:
    level = norm_level(level)
    page = max(1, min(int(page or 1), MAX_PAGE))
    per_page = max(1, min(int(per_page or PER_PAGE), MAX_PER_PAGE))
    flt = {k: v for k, v in flt.items() if v not in (None, "")}
    key = (level, page, per_page, bool(auto_week), tuple(sorted(flt.items())))
    out = _list_cache.get(key)
    if out is None:
        out = list_build(level, page, per_page, bool(auto_week), **flt)
        _list_cache.put(key, out, ttl=None if out.get("available") else RETRY_S)
    return out


def _college(gsis: str) -> dict | None:
    try:
        df = db.query(COLLEGE_LINK_SQL, (gsis,))
    except (psycopg.Error, db.DataNotReady) as exc:
        log.info("film: no college link for %s (%s)", gsis, type(exc).__name__)
        return None
    if len(df) != 1:
        return None
    r = df.iloc[0].to_dict()
    from .public.prospect_pages import profile_path
    cy = FI.i(r.get("class_year"))
    aid = FI.s(r.get("athlete_id"))
    if cy is None or not aid:
        return None
    return {"class_year": cy, "athlete_id": aid, "path": profile_path(cy, {"athlete_id": aid, "name": FI.s(r.get("name"))})}


def _game_season(r: dict) -> bool:
    gid, sea = FI.s(r.get("game_id")), FI.i(r.get("season"))
    return bool(gid and sea is not None and gid[:4].isdigit() and int(gid[:4]) == sea)


def player_seasons(rows: list[dict]) -> list[int]:
    """His seasons, newest first: a season with one of his games, or any season up to his newest such season (a 2025
    reel stays an option); a later season that no game of his backs is not offered (see ``GAME_SEASON``)."""
    seasons = {FI.i(r["season"]) for r in rows} - {None}
    real = {FI.i(r["season"]) for r in rows if _game_season(r)}
    top = max(real) if real else None
    return sorted((x for x in seasons if x in real or top is None or x <= top), reverse=True)


def source_sorted(items: list[dict]) -> list[dict]:
    """Newest game first (season, week, game date, game id), and inside one game the Film Room's source order:
    playable first, then ``source_priority``, then the newest upload, then the video id."""
    def src(x: dict) -> tuple:
        playable = x["embed"] and x["playback"] not in FI.NOT_PLAYABLE
        return (not playable, x["source_priority"])
    out = sorted(items, key=lambda x: x["video_id"])
    out.sort(key=lambda x: x["published"] or "", reverse=True)
    out.sort(key=src)
    out.sort(key=lambda x: x["game_id"] or "")
    out.sort(key=lambda x: (x["season"] or 0, -1 if x["week"] is None else x["week"], x["game_date"] or ""), reverse=True)
    return out


def player_build(gsis: str, season: int | None) -> dict:
    base = {"gsis_id": gsis}
    try:
        rows = db.query(player_sql(), (gsis,)).to_dict("records")
    except (psycopg.Error, db.DataNotReady) as exc:
        log.info("film: no player film for %s (%s)", gsis, type(exc).__name__)
        return {**base, "available": False, "season": season, "seasons": [], "items": [], "games": {}, "college": None,
                "words": UNAVAILABLE_WORDS}
    seasons = player_seasons(rows)
    pick = season if season is not None else (seasons[0] if seasons else None)
    seen: set[str] = set()
    items: list[dict] = []
    for x in source_sorted(_items([r for r in rows if FI.i(r["season"]) == pick], "nfl")):
        if x["video_id"] not in seen:
            seen.add(x["video_id"])
            items.append(x)
    games: dict[str, list[str]] = {}
    for x in items:
        if x["game_id"]:
            games.setdefault(x["game_id"], []).append(x["video_id"])
        for m in x["markers"]:
            if m["game_id"] and m["game_id"] != x["game_id"] and x["video_id"] not in games.get(m["game_id"], []):
                games.setdefault(m["game_id"], []).append(x["video_id"])
    return {**base, "available": True, "season": pick, "seasons": seasons, "items": items, "games": games,
            "college": _college(gsis), "words": None if items else NO_FILM_WORDS}


def player_answer(gsis: str, season: int | None = None) -> dict:
    key = (gsis, season)
    out = _player_cache.get(key)
    if out is None:
        out = player_build(gsis, season)
        _player_cache.put(key, out, ttl=None if out.get("available") else RETRY_S)
    return out


def clear() -> None:
    from . import film_groups, film_line
    film_groups.clear()
    film_line.clear()
    _cols_cache.clear()
    _players_cache.clear()
    _list_cache.clear()
    _facet_cache.clear()
    _player_cache.clear()


def _bad(words: str, status: int = 400) -> JSONResponse:
    return JSONResponse({"error": words, "detail": words}, status_code=status, headers={"Cache-Control": "no-store"})


@router.get("/api/film")
def film(response: Response, level: str = "nfl", season: int | None = None, week: int | None = None,
         position: str | None = None, player: str | None = None, q: str | None = None, type: str | None = None,
         channel: str | None = None, opponent: str | None = None, school: str | None = None,
         class_year: int | None = None, phase: str | None = None, coverage: str | None = None, auto_week: int = 0,
         page: int = 1, per_page: int = PER_PAGE):
    try:
        out = list_answer(level, page, per_page, bool(auto_week), season=season, week=week, position=position,
                          player=player, q=q, type=type, channel=channel, opponent=opponent, school=school,
                          class_year=class_year, phase=phase, coverage=coverage)
    except BadFilter as exc:
        return _bad(str(exc))
    return _json(out, response)


@router.get("/api/player/{gsis_id}/film")
def player_film(response: Response, gsis_id: str, season: int | None = None):
    if not FI.GSIS_ID.match(gsis_id or ""):
        return _bad("no such player", 404)
    if season is not None and not 2000 <= season <= 2100:
        return _bad("season is a year")
    return _json(player_answer(gsis_id, season), response)
