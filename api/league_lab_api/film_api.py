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
NFL_COLS = ("f.gsis_id, null::int as class_year, null::text as athlete_id, f.name, f.position, f.team, f.season, "
            "f.phase, f.week, f.game_id, f.game_date, f.opponent, f.video_id, f.scope, f.coverage, f.coverage_verified, "
            "f.featured_priority, f.title, f.channel_title, f.channel_id, f.published_at, f.duration_s, f.embed, f.markers")
NFL_ORDER = ("f.season desc nulls last, f.week desc nulls last, f.game_date desc nulls last, "
             "f.featured_priority nulls last, f.published_at desc nulls last, f.video_id, f.gsis_id")
COLLEGE_FROM = ("film.published_prospect f join prospects.board b "
                "on b.class_year = f.class_year and b.athlete_id = f.athlete_id and not b.hidden")
COLLEGE_COLS = ("null::text as gsis_id, f.class_year, f.athlete_id, b.name, b.position, b.school as team, f.season, "
                "f.phase, f.week as week, f.game_id, null::date as game_date, f.opponent, f.video_id, f.scope, f.coverage, "
                "f.coverage_verified, f.featured_priority, f.title, f.channel_title, f.channel_id, f.published_at, "
                "f.duration_s, f.embed, f.markers")
COLLEGE_ORDER = ("f.season desc nulls last, f.featured_priority nulls last, f.published_at desc nulls last, "
                 "f.video_id, f.class_year, f.athlete_id")
LEVEL = {
    "nfl": {"from": NFL_FROM, "cols": NFL_COLS, "order": NFL_ORDER, "name": "f.name", "team": "f.team",
            "position": "f.position", "player": "f.gsis_id"},
    "college": {"from": COLLEGE_FROM, "cols": COLLEGE_COLS, "order": COLLEGE_ORDER, "name": "b.name",
                "team": "b.school", "position": "b.position", "player": "f.athlete_id"},
}
# the college view as DY-8 shipped it had no week: read with a null week until the DY-8b view is on the database
_NO_WEEK = ("f.week", "null::int")


def _sql_page(level: str, where: str) -> str:
    L = LEVEL[level]
    return (f"select {L['cols']}, count(*) over () as total_n from {L['from']} where {where} "
            f"order by {L['order']} limit %s offset %s")


def _sql_count(level: str, where: str) -> str:
    return f"select count(*) as n from {LEVEL[level]['from']} where {where}"


def _sql_facets(level: str) -> str:
    L = LEVEL[level]
    return (f"select f.season, f.week as week, {L['position']} as position, f.channel_id, f.channel_title, count(*) as n "
            f"from {L['from']} group by 1, 2, 3, 4, 5")


PLAYER_SQL = f"select {NFL_COLS} from {NFL_FROM} where f.gsis_id = %s order by {NFL_ORDER}"
COLLEGE_LINK_SQL = """
select b.class_year, b.athlete_id, b.name
  from analytics.player_id_map m
  join prospects.board b on b.sleeper_id = m.sleeper_id and not b.hidden
 where m.gsis_id = %s
   and m.sleeper_id is not null
   and (select count(distinct m2.gsis_id) from analytics.player_id_map m2 where m2.sleeper_id = m.sleeper_id) = 1
"""


def _norm_q(q: str) -> str:
    return q.replace("\u2019", "'").replace("\u2018", "'").strip().lower()


def _like(q: str) -> str:
    esc = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{esc}%"


def filters(level: str, *, season: int | None = None, week: int | None = None, position: str | None = None,
            player: str | None = None, q: str | None = None, type: str | None = None,
            channel: str | None = None) -> tuple[str, tuple, dict]:
    """The WHERE clause (parameterised: values only ever in the params), its params, and the normalised filters."""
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
        ok = FI.GSIS_ID.match(pid) if level == "nfl" else _ATHLETE.match(pid)
        if not ok:
            raise BadFilter("player is a gsis id (00-0012345)" if level == "nfl" else "player is a board athlete id")
        where.append(f"{L['player']} = %s")
        params.append(pid)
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


def _facets(rows: list[dict], season: int | None) -> tuple[dict, dict | None]:
    seasons = sorted({FI.i(r["season"]) for r in rows} - {None}, reverse=True)
    weeks_at = [(FI.i(r["season"]), FI.i(r["week"])) for r in rows]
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
    return ({"seasons": seasons, "weeks": weeks, "positions": positions, "channels": channels},
            {"season": latest[0], "week": latest[1]} if latest else None)


def _unavailable(level: str, page: int, per_page: int) -> dict:
    return {"available": False, "level": level, "items": [], "total": 0, "page": page, "per_page": per_page,
            "facets": {"seasons": [], "weeks": [], "positions": [], "channels": []}, "latest": None,
            "words": UNAVAILABLE_WORDS}


def list_build(level: str, page: int, per_page: int, **flt) -> dict:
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
    items = _items(rows, level)
    words = None if items else (EMPTY_WORDS if not frows else NO_MATCH_WORDS)
    return {"available": True, "level": level, "items": items, "total": total, "page": page, "per_page": per_page,
            "facets": facets, "latest": latest, "filters": norm, "words": words}


def list_answer(level: str = "nfl", page: int = 1, per_page: int = PER_PAGE, **flt) -> dict:
    level = (level or "nfl").strip().lower()
    if level not in LEVELS:
        raise BadFilter("level is nfl or college")
    page = max(1, min(int(page or 1), MAX_PAGE))
    per_page = max(1, min(int(per_page or PER_PAGE), MAX_PER_PAGE))
    flt = {k: v for k, v in flt.items() if v not in (None, "")}
    key = (level, page, per_page, tuple(sorted(flt.items())))
    out = _list_cache.get(key)
    if out is None:
        out = list_build(level, page, per_page, **flt)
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


def player_build(gsis: str, season: int | None) -> dict:
    base = {"gsis_id": gsis}
    try:
        rows = db.query(PLAYER_SQL, (gsis,)).to_dict("records")
    except (psycopg.Error, db.DataNotReady) as exc:
        log.info("film: no player film for %s (%s)", gsis, type(exc).__name__)
        return {**base, "available": False, "season": season, "seasons": [], "items": [], "games": {}, "college": None,
                "words": UNAVAILABLE_WORDS}
    seasons = sorted({FI.i(r["season"]) for r in rows} - {None}, reverse=True)
    pick = season if season is not None else (seasons[0] if seasons else None)
    seen: set[str] = set()
    items: list[dict] = []
    for x in _items([r for r in rows if FI.i(r["season"]) == pick], "nfl"):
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
    _list_cache.clear()
    _facet_cache.clear()
    _player_cache.clear()


def _bad(words: str, status: int = 400) -> JSONResponse:
    return JSONResponse({"error": words, "detail": words}, status_code=status, headers={"Cache-Control": "no-store"})


@router.get("/api/film")
def film(response: Response, level: str = "nfl", season: int | None = None, week: int | None = None,
         position: str | None = None, player: str | None = None, q: str | None = None, type: str | None = None,
         channel: str | None = None, page: int = 1, per_page: int = PER_PAGE):
    try:
        out = list_answer(level, page, per_page, season=season, week=week, position=position, player=player, q=q,
                          type=type, channel=channel)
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
