"""DY-11: the College Film Room and the prospect game log (docs/COLLEGE_FILM.md § 3).

* ``featured(items, ...)`` — the one featured-reel rule, used by the board (``prospects.build``: each row's ``reel``),
  the game log below and the College Film Room landing. Without an explicit selection: the latest season that has an
  eligible ``season_reel`` (never ``partial_season``); within it a pinned reel first, then playback ``confirmed``,
  then ``untested``, then ``featured_priority``, ``source_priority``, ``video_id``. A restricted / not-embeddable reel
  leads only when no playable reel exists (in any season) and is then ``link_only``. A pinned single-game clip stays
  in its game's sources. An explicit ``v=`` always wins.
* ``GET /api/prospects/{class_year}/{athlete_id}/log?season=&v=`` — his schedule (``prospects.game_log``) season by
  season, each game's box line and the film matched to that exact game (``film.published_prospect`` by ``game_id``;
  player film apart from team broadcasts), the season's totals summed from the same box rows, and the featured reel.
  The schedule answers when the film read fails and the film answers when ``prospects.game_log`` is missing (rows are
  then the filmed games, with no status and no stats). 404 when the athlete is not on the board.
* ``GET /api/film/prospects?class_year=&position=&school=&season=&q=&page=&per_page=`` — the College Film Room's
  default browse: one result per prospect × playing season with any film, ordered (in SQL, before the page) reels
  first, then the ISAF superflex consensus, then our board order, then the name.

Season shown by the log (``season``): ``?season=`` when given (``season_explicit``; never switched); else the
featured reel's season (the profile opens on the reel and the game log of that year, and ``newer_game_log`` points to
a newer season with game film); else the latest season with schedule rows; else the latest with film.

Reads Postgres only (the app role's grants); no YouTube call; football numbers come from the box scores, never from a
video's metadata. Cached five minutes per answer in ``memo`` regions ``college_log`` / ``college_film`` (an
unavailable answer one minute); ``prospects.clear()`` drops them.
"""

from __future__ import annotations

import logging
import re
from datetime import date, datetime
from typing import Any

import psycopg
from fastapi import APIRouter, Response
from fastapi.responses import JSONResponse
from league_lab import memo

from . import db
from . import film_api as FA
from . import film_items as FI
from . import prospects as PR
from .main import _json

log = logging.getLogger("league_lab_api.college_log")

router = APIRouter()
TTL_S = 300.0
RETRY_S = 60.0
PER_PAGE = 24
MAX_PER_PAGE = 50
_log_cache = memo.region("college_log", ttl=TTL_S, max_entries=512)
_room_cache = memo.region("college_film", ttl=TTL_S, max_entries=256)
_ATHLETE = re.compile(r"^[A-Za-z0-9_-]{1,24}$")

# every-play coverage the uploader claims: leads a game's sources (docs/COLLEGE_FILM.md § 3, sources order)
FULL_COVERAGE = frozenset({"every_target", "every_touch", "every_dropback", "every_snap", "every_pass", "every_route",
                           "every_catch", "every_carry", "passes_and_runs", "dropbacks_and_runs"})
PLAYBACK_RANK = {"confirmed": 0, "untested": 1}
STAT_KEYS = ("rec", "rec_yds", "rec_td", "rec_long", "targets", "rush_att", "rush_yds", "rush_td", "rush_long",
             "pass_cmp", "pass_att", "pass_yds", "pass_td", "pass_int")
SUM_KEYS = ("rec", "rec_yds", "rec_td", "targets", "rush_att", "rush_yds", "rush_td", "pass_cmp", "pass_att",
            "pass_yds", "pass_td", "pass_int")
MAX_KEYS = ("rec_long", "rush_long")
LINES = {"QB": (["pass_cmp_att", "pass_yds", "pass_td", "pass_int"], ["rush_att", "rush_yds", "rush_td"]),
         "RB": (["rush_att", "rush_yds", "rush_td"], ["rec", "rec_yds", "rec_td"]),
         "WR": (["rec", "rec_yds", "rec_td"], ["targets", "rec_long", "rush_att", "rush_yds", "rush_td"])}
LINES["TE"] = LINES["WR"]
STATUSES = ("played", "no_stats", "upcoming", "dnp")
SOURCE = {"name": "cfbfastR-cfb-data", "url": "https://github.com/sportsdataverse/cfbfastR-cfb-data",
          "licence": "CC BY 4.0"}
SOURCE_WORDS = ("Summed from the {n} game box scores of the {season} season (ESPN, via sportsdataverse's "
                "cfbfastR-cfb-data, CC BY 4.0).")
NO_LINE_WORDS = " {k} completed {g} without a stat line: participation unknown, not counted."
NO_PLAYER_WORDS = "No such prospect on our board."

GAME_LOG_SQL = """
select season, game_id, week, phase, round_words, kickoff_at, game_date, team_id, school, opponent_id, opponent,
       home_away, team_points, opp_points, result, completed, status,
       pass_cmp, pass_att, pass_yds, pass_td, pass_int, rush_att, rush_yds, rush_td, rush_long,
       rec, rec_yds, rec_td, rec_long, targets
  from prospects.game_log
 where class_year = %s and athlete_id = %s
 order by season, kickoff_at nulls last, game_date nulls last, game_id
"""
BOARD_SQL = "select name, position, school from prospects.board where class_year = %s and athlete_id = %s and not hidden"
# the school(s) he played for in each season, for the athletes with film (the Film Room's list and its school filter)
SCHOOLS_SQL = """
select class_year, athlete_id, season, array_agg(distinct school order by school) as schools
  from prospects.game_log
 where school is not null
   and (class_year, athlete_id) in (select f.class_year, f.athlete_id from film.published_prospect f)
 group by 1, 2, 3
"""
db.not_kept(GAME_LOG_SQL, BOARD_SQL, SCHOOLS_SQL)       # the memos below keep the answers


# ------------------------------------------------------------------------------------------- small helpers
def season_of_upload(v: Any) -> int | None:
    """The college calendar: an upload Aug–Jan belongs to that season, Feb–Jul to the season before."""
    if v is None or (isinstance(v, float) and v != v):
        return None
    if not isinstance(v, (date, datetime)):
        try:
            v = datetime.fromisoformat(str(v)[:10])
        except ValueError:
            return None
    return v.year if v.month >= 8 else v.year - 1


def playable(x: dict) -> bool:
    return bool(x.get("embed")) and x.get("playback") not in FI.NOT_PLAYABLE


def is_reel(x: dict) -> bool:
    return x.get("clip_kind") == "season_reel" and x.get("season") is not None


def is_player_game(x: dict) -> bool:
    """Player-specific film of one game: ``player_game`` with a game id; before the DY-11 view (no clip_kind) any
    approved row with a game id that is not a season reel (DY-8b's rule: nothing is derived)."""
    if not x.get("game_id"):
        return False
    k = x.get("clip_kind")
    return k == "player_game" or (k is None and x.get("scope") not in FI.SEASON_SCOPES)


def is_condensed(x: dict) -> bool:
    return x.get("clip_kind") == "condensed_game" and bool(x.get("game_id"))


def _reel_key(x: dict, pinned: set[str], prio: dict[str, int | None]) -> tuple:
    fp = prio.get(x["video_id"])
    return (x["video_id"] not in pinned, PLAYBACK_RANK.get(x.get("playback"), 2), fp is None, fp or 0,
            x.get("source_priority") if x.get("source_priority") is not None else FI.DEFAULT_PRIORITY, x["video_id"])


def featured(items: list[dict], *, pinned: set[str] | frozenset[str] = frozenset(),
             priority: dict[str, int | None] | None = None, v: str | None = None,
             season: int | None = None) -> dict | None:
    """The featured reel: ``{season, item, alternates, link_only, explicit}`` or None.

    ``items``: the athlete's FilmItems (any kind). ``pinned``: his board pin's video id(s). ``priority``: video id →
    the editor's ``featured_priority``. ``v``: an explicit video (always wins, whatever its kind). ``season``: only
    this season's reels (the log's explicit season)."""
    prio = priority or {}
    if v:
        hit = next((x for x in items if x["video_id"] == v), None)
        if hit is not None:
            same = [x for x in items if is_reel(x) and x["season"] == hit["season"] and x["video_id"] != v]
            same.sort(key=lambda x: (not playable(x), _reel_key(x, set(pinned), prio)))
            return {"season": hit["season"], "item": hit, "alternates": same, "link_only": not playable(hit),
                    "explicit": True}
    reels = [x for x in items if is_reel(x) and (season is None or x["season"] == season)]
    if not reels:
        return None
    pool = [x for x in reels if playable(x)] or reels
    top = max(x["season"] for x in pool)
    lead = min((x for x in pool if x["season"] == top), key=lambda x: _reel_key(x, set(pinned), prio))
    alts = [x for x in reels if x["season"] == top and x["video_id"] != lead["video_id"]]
    alts.sort(key=lambda x: (not playable(x), _reel_key(x, set(pinned), prio)))
    return {"season": top, "item": lead, "alternates": alts, "link_only": not playable(lead), "explicit": False}


def _src_key(x: dict, prio: dict[str, int | None]) -> tuple:
    fp = prio.get(x["video_id"])
    pub = x.get("published") or ""
    return (x.get("coverage") not in FULL_COVERAGE, not playable(x),
            x.get("source_priority") if x.get("source_priority") is not None else FI.DEFAULT_PRIORITY,
            fp is None, fp or 0, tuple(-ord(c) for c in pub), x["video_id"])


def source_order(items: list[dict], prio: dict[str, int | None] | None = None) -> list[dict]:
    """A game's player sources: every-target / touch / dropback coverage first, then playable, then priority
    (the uploader's, then the editor's), then the newest upload, then the video id."""
    return sorted(items, key=lambda x: _src_key(x, prio or {}))


# ------------------------------------------------------------------------------------------- reads
def film_rows(class_year: int, athlete_id: str) -> list[dict]:
    """His published film rows with DY-11's and round 3's columns (defaults when the view lacks them). Raises."""
    try:
        return db.query(PR.film_sql(), (class_year, athlete_id)).to_dict("records")
    except psycopg.errors.UndefinedColumn:
        return db.query(PR.FILM_SQL_BEFORE_NFL, (class_year, athlete_id)).to_dict("records")


def pin_rows(class_year: int, athlete_id: str) -> list[dict] | None:
    """film.published_pin's rows of this athlete (with ``clip_kind`` when the view has it); None without the view."""
    try:
        return db.query(PR.pin_film_sql(), (class_year, athlete_id)).to_dict("records")
    except (psycopg.Error, db.DataNotReady) as exc:
        log.info("college log: no published pins (%s)", type(exc).__name__)
        return None


def athlete_items(class_year: int, athlete_id: str, who: dict, pin_id: str | None,
                  rows: list[dict], pins: list[dict] | None) -> tuple[list[dict], set[str], dict[str, int | None]]:
    """(FilmItems without a repeated video, the pinned ids, video → featured_priority). The pin is "pinned" when it is
    one of his approved rows, or ``film.published_pin`` holds it (classified ``clip_kind``; a pin-only reel's season is
    the upload's college season). A pin the view left out pins nothing."""
    items: list[dict] = []
    seen: set[str] = set()
    prio: dict[str, int | None] = {}
    for d in rows:
        x = FI.film_item(d, level="college", who=who)
        if x is None or x["video_id"] in seen:
            continue
        seen.add(x["video_id"])
        prio[x["video_id"]] = FI.i(d.get("featured_priority"))
        items.append(x)
    pinned: set[str] = set()
    if pin_id:
        if pin_id in seen:
            pinned.add(pin_id)
            for x in items:
                if x["video_id"] == pin_id:
                    x["kind"] = "pin"
        elif pins:
            row = next((p for p in pins if str(p.get("video_id")) == pin_id), None)
            if row is not None:
                x = FI.film_item({**row, "season": season_of_upload(row.get("published_at")),
                                  "scope": "season" if row.get("clip_kind") == "season_reel" else None},
                                 level="college", kind="pin", who=who)
                if x is not None:
                    pinned.add(pin_id)
                    items.append(x)
    return items, pinned, prio


# ------------------------------------------------------------------------------------------- the board's reels
def board_reels(class_year: int, pins: dict[str, str | None] | None = None) -> dict[str, dict]:
    """{athlete_id: {"reel": {season, video_id} | None, "film_games": int}} for the class — the same rule as the log
    (``featured``) over the class's published rows; {} when the film cannot be read (the board stays as it was)."""
    try:
        rows = db.query(PR.class_film_sql(), (class_year,)).to_dict("records")
    except (psycopg.Error, db.DataNotReady) as exc:
        log.info("prospects: no reels (%s)", type(exc).__name__)
        return {}
    hydrated = PR._pin_rows(class_year) if pins else None
    by: dict[str, list[dict]] = {}
    for d in rows:
        by.setdefault(str(d["athlete_id"]), []).append(d)
    out: dict[str, dict] = {}
    for aid in set(by) | {a for a, p in (pins or {}).items() if p}:
        pin_id = (pins or {}).get(aid)
        pin_list = None
        if pin_id and hydrated is not None and aid in hydrated:
            pin_list = [hydrated[aid]]
        items, pinned, prio = athlete_items(class_year, aid, FI.player(class_year=class_year, athlete_id=aid),
                                            pin_id, by.get(aid, []), pin_list)
        f = featured(items, pinned=pinned, priority=prio)
        games = {x["game_id"] for x in items if is_player_game(x)}
        out[aid] = {"reel": {"season": f["season"], "video_id": f["item"]["video_id"]} if f else None,
                    "film_games": len(games)}
    return out


# ------------------------------------------------------------------------------------------- the log
def _stats(r: dict) -> dict:
    st = {k: FI.i(r.get(k)) for k in STAT_KEYS}
    st["pass_cmp_att"] = (f"{st['pass_cmp']}/{st['pass_att']}"
                          if st["pass_cmp"] is not None and st["pass_att"] is not None else None)
    return st


def _iso(v: Any) -> str | None:
    if v is None or (isinstance(v, float) and v != v):
        return None
    try:
        return v.isoformat()
    except AttributeError:
        return str(v)


def _row(r: dict) -> dict:
    status = FI.s(r.get("status"))
    status = status if status in STATUSES else None
    tp, op = FI.i(r.get("team_points")), FI.i(r.get("opp_points"))
    outcome = FI.s(r.get("result"))
    result = ({"outcome": outcome, "team_points": tp, "opp_points": op}
              if outcome in ("W", "L", "T") and tp is not None and op is not None else None)
    ko = r.get("kickoff_at")
    words = STATUS_WORDS.get(status) if status else None
    if status == "upcoming" and _past(ko):
        words = "Result pending"           # not completed, yet kicked off: the source has no final score yet
    return {"game_id": FI.s(r.get("game_id")), "date": FI.day(r.get("game_date")), "kickoff_at": _iso(ko),
            "week": FI.i(r.get("week")), "phase": FI.s(r.get("phase")), "round": FI.s(r.get("round_words")),
            "home_away": FI.s(r.get("home_away")), "opponent": FI.s(r.get("opponent")),
            "opponent_id": FI.s(r.get("opponent_id")), "school": FI.s(r.get("school")),
            "status": status, "status_words": words, "result": result, "stats": _stats(r) if status == "played" else None,
            "season": FI.i(r.get("season"))}


STATUS_WORDS = {"played": "Final", "no_stats": "No stat line", "upcoming": "Upcoming", "dnp": "DNP"}


def _past(v: Any) -> bool:
    from league_lab import clock
    if v is None or (isinstance(v, float) and v != v):
        return False
    try:
        t = v.to_pydatetime() if hasattr(v, "to_pydatetime") else v
        if not isinstance(t, datetime):
            t = datetime.fromisoformat(str(t).replace("Z", "+00:00"))
        return t < clock.now()
    except (TypeError, ValueError):
        return False


def _film_row(x: dict) -> dict:
    """A filmed game when there is no schedule to read (``prospects.game_log`` missing): what the film row says."""
    return {"game_id": x["game_id"], "date": x.get("game_date"), "kickoff_at": None, "week": x.get("week"),
            "phase": x.get("phase"), "round": None, "home_away": None, "opponent": x.get("opponent"),
            "opponent_id": None, "school": x.get("team"), "status": None, "status_words": None, "result": None,
            "stats": None,
            "season": x.get("season")}


def _totals(season: int | None, rows: list[dict]) -> dict | None:
    played = [r for r in rows if r["status"] == "played" and r["stats"]]
    if not played:
        return None
    st: dict[str, Any] = {}
    for k in SUM_KEYS:
        # a category with no box row is null in the row and 0 in the sum; targets have no source at all (null)
        vals = [r["stats"][k] for r in played if r["stats"][k] is not None]
        st[k] = sum(vals) if vals else (None if k == "targets" else 0)
    for k in MAX_KEYS:
        vals = [r["stats"][k] for r in played if r["stats"][k] is not None]
        st[k] = max(vals) if vals else None
    st["pass_cmp_att"] = f"{st['pass_cmp']}/{st['pass_att']}" if st["pass_att"] else None   # no attempt: no line
    words = SOURCE_WORDS.format(n=len(played), season=season)
    k = sum(1 for r in rows if r["status"] == "no_stats")
    if k:
        words += NO_LINE_WORDS.format(k=k, g="game" if k == 1 else "games")
    return {"season": season, "games_with_stats": len(played), "stats": st, "source": {**SOURCE, "words": words}}


def _season_of_game(x: dict, game_season: dict[str, int | None]) -> int | None:
    gid = x.get("game_id")
    if gid and gid in game_season and game_season[gid] is not None:
        return game_season[gid]
    return x.get("season")


def _player(class_year: int, athlete_id: str, b: dict) -> dict:
    from .public.prospect_pages import profile_path
    return {"name": FI.s(b.get("name")), "position": FI.s(b.get("position")), "school": FI.s(b.get("school")),
            "class_year": class_year, "athlete_id": athlete_id,
            "path": profile_path(class_year, {"athlete_id": athlete_id, "name": FI.s(b.get("name"))})}


def _board_row(class_year: int, athlete_id: str) -> dict | None:
    """His board row (name, position, school, highlight_url) or None when he is not on it. Raises when unreadable."""
    try:
        df = db.query(PR.PIN_SQL, (class_year, athlete_id))
    except psycopg.errors.UndefinedColumn:
        df = db.query(BOARD_SQL, (class_year, athlete_id))
    return None if df.empty else df.iloc[0].to_dict()


def log_build(class_year: int, athlete_id: str, season: int | None = None, v: str | None = None) -> tuple[int, dict]:
    base = {"class_year": class_year, "athlete_id": athlete_id}
    try:
        b = _board_row(class_year, athlete_id)
    except (psycopg.Error, db.DataNotReady) as exc:
        log.warning("college log: the board is not readable (%s)", type(exc).__name__)
        return 200, {**base, "available": False, "reason": "no_table", "words": PR.NO_TABLE_WORDS}
    if b is None:
        return 404, {**base, "available": False, "reason": "no_player", "words": NO_PLAYER_WORDS,
                     "error": NO_PLAYER_WORDS, "detail": NO_PLAYER_WORDS}
    player = _player(class_year, athlete_id, b)
    who = FI.player(class_year=class_year, athlete_id=athlete_id, name=player["name"], position=player["position"],
                    school=player["school"])
    # the schedule and the film are read apart: either one failing leaves the other
    try:
        sched = [_row(r) for r in db.query(GAME_LOG_SQL, (class_year, athlete_id)).to_dict("records")]
        stats_available = True
    except (psycopg.Error, db.DataNotReady) as exc:
        log.info("college log: no game log for %s/%s (%s)", class_year, athlete_id, type(exc).__name__)
        sched, stats_available = [], False
    try:
        rows = film_rows(class_year, athlete_id)
        film_available = True
    except (psycopg.Error, db.DataNotReady) as exc:
        log.info("college log: no film for %s/%s (%s)", class_year, athlete_id, type(exc).__name__)
        rows, film_available = [], False
    pin_id = PR.youtube_id(FI.s(b.get("highlight_url")))
    pins = pin_rows(class_year, athlete_id) if (film_available and pin_id) else None
    items, pinned, prio = athlete_items(class_year, athlete_id, who, pin_id, rows, pins)

    # the games: the schedule when there is one, else the filmed games
    if not stats_available:
        by_game: dict[str, dict] = {}
        for x in items:
            if (is_player_game(x) or is_condensed(x)) and x["game_id"] not in by_game:
                by_game[x["game_id"]] = _film_row(x)
        sched = sorted(by_game.values(), key=lambda r: (r["season"] or 0, r["date"] or "", r["week"] or 0, r["game_id"]))
    game_season = {r["game_id"]: r["season"] for r in sched if r["game_id"]}
    player_film: dict[str, list[dict]] = {}
    condensed: dict[str, list[dict]] = {}
    for x in items:
        if is_player_game(x) and x["game_id"] in game_season:
            player_film.setdefault(x["game_id"], []).append(x)
        elif is_condensed(x) and x["game_id"] in game_season:
            condensed.setdefault(x["game_id"], []).append(x)

    seasons_set = {r["season"] for r in sched if r["season"] is not None}
    seasons_set |= {s for s in (_season_of_game(x, game_season) for x in items) if s is not None}
    seasons = []
    for s in sorted(seasons_set, reverse=True):
        srows = [r for r in sched if r["season"] == s]
        schools: list[str] = []
        for r in srows:
            if r["school"] and r["school"] not in schools:
                schools.append(r["school"])
        if not schools and player["school"] and s == class_year - 1:       # the board's season: his school today
            schools = [player["school"]]                                   # any other season: not known, not today's
        seasons.append({"season": s, "schools": schools,
                        "has_reel": any(is_reel(x) and x["season"] == s for x in items),
                        "games_with_film": sum(1 for r in srows if r["game_id"] in player_film),
                        "games_with_stats": sum(1 for r in srows if r["status"] == "played"),
                        "schedule_games": len(srows) if stats_available else 0})

    # the season shown, and the reel
    explicit = season is not None
    top = featured(items, pinned=pinned, priority=prio, v=v)
    if explicit:
        shown = season
        feat = top if (top and top["explicit"]) else featured(items, pinned=pinned, priority=prio, season=season)
    else:
        feat = top
        with_sched = [s["season"] for s in seasons if s["schedule_games"]]
        if feat and not feat["explicit"] and with_sched and feat["season"] not in with_sched:
            # the only reel is of a season with no game on record: his latest season with games, the reel offered as older
            feat = featured(items, pinned=pinned, priority=prio, season=with_sched[0])
        shown = (feat["season"] if feat and feat["season"] is not None
                 else (with_sched[0] if with_sched else (seasons[0]["season"] if seasons else None)))
    older = None
    if feat is None and shown is not None:
        o = featured([x for x in items if is_reel(x) and x["season"] < shown], pinned=pinned, priority=prio)
        older = {"season": o["season"], "item": o["item"], "link_only": o["link_only"]} if o else None
    newer = None
    if feat is not None and feat["season"] is not None:
        later = [s for s in seasons if s["games_with_film"] and s["season"] > feat["season"]]
        if later:
            newer = {"season": later[0]["season"], "games_with_film": later[0]["games_with_film"]}

    # the rows of the season shown
    out_rows = []
    used: set[str] = set()
    for r in (r for r in sched if r["season"] == shown):
        srcs = source_order(player_film.get(r["game_id"], []), prio)
        cond = source_order(condensed.get(r["game_id"], []), prio)
        used |= {x["video_id"] for x in srcs + cond}
        row = {k: val for k, val in r.items() if k != "season"}
        row["film"] = {"lead": srcs[0] if srcs else None, "sources": srcs, "condensed": cond,
                       "player_videos": len(srcs), "condensed_videos": len(cond)}
        out_rows.append(row)
    reel_ids = {x["video_id"] for x in items if is_reel(x)}
    other = [x for x in items
             if _season_of_game(x, game_season) == shown and x["video_id"] not in used and x["video_id"] not in reel_ids]
    other = source_order(other, prio)
    pos = (player["position"] or "").upper()
    line, extra = LINES.get(pos, LINES["WR"])
    n_stats = sum(1 for r in out_rows if r["status"] == "played")
    n_film = sum(1 for r in out_rows if r["film"]["lead"] is not None)
    counts = {"schedule_games": len(out_rows) if stats_available else 0, "games_with_stats": n_stats,
              "games_with_film": n_film,
              "player_uploads": len({x["video_id"] for r in out_rows for x in r["film"]["sources"]}),
              "condensed_uploads": len({x["video_id"] for r in out_rows for x in r["film"]["condensed"]}),
              "unresolved": sum(1 for x in other if x.get("clip_kind") != "partial_season")}
    words = _words(player["name"], shown, counts, stats_available, film_available)
    if explicit and stats_available and not out_rows and not other:
        have = ", ".join(str(s["season"]) for s in seasons) or "none"
        words = f"No {shown} games on record for {player['name'] or 'him'}. Seasons with games: {have}."
    return 200, {**base, "available": True, "player": player, "seasons": seasons, "season": shown,
                 "season_explicit": explicit,
                 "featured": ({"season": feat["season"], "item": feat["item"], "alternates": feat["alternates"],
                               "link_only": feat["link_only"]} if feat else None),
                 "older_reel": older, "newer_game_log": newer,
                 "totals": _totals(shown, out_rows) if stats_available else None,
                 "line": list(line), "extra": list(extra), "rows": out_rows, "counts": counts, "other_film": other,
                 "stats_available": stats_available, "film_available": film_available, "words": words}


def _words(name: str | None, season: int | None, c: dict, stats: bool, film: bool) -> str | None:
    if not stats and not film:
        return "His game log and film are not available right now."
    if not stats:
        return "The schedule and box scores are not available right now: the filmed games only."
    if season is None:
        return f"No games of {name or 'his'} on file yet."
    if not film:
        return "The film library is not available right now: the schedule and box scores only."
    if c["games_with_stats"]:
        return f"{c['games_with_film']} of {c['games_with_stats']} games with stats have his film."
    return None


def log_answer(class_year: int, athlete_id: str, season: int | None = None, v: str | None = None) -> tuple[int, dict]:
    if not (2000 <= class_year <= 2100) or not _ATHLETE.match(athlete_id or ""):
        return 404, {"class_year": class_year, "athlete_id": athlete_id, "available": False, "reason": "no_player",
                     "words": NO_PLAYER_WORDS, "error": NO_PLAYER_WORDS, "detail": NO_PLAYER_WORDS}
    key = (class_year, athlete_id, season, v)
    got = _log_cache.get(key)
    if got is None:
        got = log_build(class_year, athlete_id, season, v)
        _log_cache.put(key, got, ttl=None if got[1].get("available") or got[0] == 404 else RETRY_S)
    return got


# ------------------------------------------------------------------------------------------- the Film Room landing
LANDING_RK = """rk as (
  select i.draft_year as class_year, i.athlete_id, min(c.consensus_rank) as consensus_rank
    from prospects.consensus_rankings c
    join prospects.ranking_identity i on i.draft_year = c.draft_year and i.player_key = c.player_key
   where c.ranking_format = 'superflex' and c.methodology_version = %s and i.status in ('auto', 'confirmed')
     and i.athlete_id is not null
     and c.snapshot_date = (select max(c2.snapshot_date) from prospects.consensus_rankings c2
                             where c2.draft_year = c.draft_year and c2.methodology_version = c.methodology_version)
   group by 1, 2
)"""
LANDING_RK_NONE = "rk as (select null::int as class_year, null::text as athlete_id, null::int as consensus_rank where false)"


def _ps_cte() -> str:
    have = FA.view_columns().get("published_prospect", set())
    clip = "f.clip_kind" if "clip_kind" in have else "null::text"
    return (f"ps as (select f.class_year, f.athlete_id, f.season, bool_or({clip} = 'season_reel') as has_reel, "
            f"count(distinct f.game_id) filter (where nullif(f.game_id, '') is not null and "
            f"(({clip}) = 'player_game' or (({clip}) is null and coalesce(f.scope, '') not in ('season', 'multi_game')))) "
            f"as games_with_film, count(distinct f.video_id) as uploads "
            f"from film.published_prospect f where f.season is not null group by 1, 2, 3)")


def landing_sql(where: str, ranked: bool = True) -> str:
    return (f"with {_ps_cte()}, {LANDING_RK if ranked else LANDING_RK_NONE} "
            f"select ps.class_year, ps.athlete_id, ps.season, coalesce(ps.has_reel, false) as has_reel, "
            f"ps.games_with_film, ps.uploads, b.name, b.position, b.school, b.highlight_url, rk.consensus_rank, "
            f"count(*) over () as total_n "
            f"from ps join prospects.board b on b.class_year = ps.class_year and b.athlete_id = ps.athlete_id "
            f"and not b.hidden left join rk on rk.class_year = ps.class_year and rk.athlete_id = ps.athlete_id "
            f"where {where} "
            f"order by coalesce(ps.has_reel, false) desc, rk.consensus_rank nulls last, b.our_rank nulls last, "
            f"b.seed_rank nulls last, b.name, ps.season desc, ps.class_year desc, ps.athlete_id "
            f"limit %s offset %s")


def landing_count_sql(where: str) -> str:
    return (f"with {_ps_cte()} select count(*) as n from ps join prospects.board b on b.class_year = ps.class_year "
            f"and b.athlete_id = ps.athlete_id and not b.hidden where {where}")


LANDING_FACETS_SQL = """
select distinct f.class_year, f.athlete_id, b.position, b.school, f.season
  from film.published_prospect f
  join prospects.board b on b.class_year = f.class_year and b.athlete_id = f.athlete_id and not b.hidden
 where f.season is not null
"""


def reel_rows_sql() -> str:
    """The season reels of the page's athletes (one statement; only with DY-11's view)."""
    return (f"select f.class_year, f.athlete_id, f.video_id, f.season, f.phase, f.week, f.game_id, f.opponent, f.scope, "
            f"f.coverage, f.coverage_verified, f.featured_priority, f.title, f.channel_title, f.channel_id, "
            f"f.published_at, f.duration_s, f.embed, f.markers, {FA.round3_cols('f.')}, {FA.college_cols('f.')} "
            f"from film.published_prospect f where f.clip_kind = 'season_reel' and f.athlete_id = any(%s)")


def landing_filters(*, class_year: int | None = None, position: str | None = None, school: str | None = None,
                    season: int | None = None, q: str | None = None) -> tuple[str, tuple, dict]:
    where: list[str] = []
    params: list = []
    norm: dict = {}
    if class_year is not None:
        if not 2000 <= class_year <= 2100:
            raise FA.BadFilter("class_year is a year")
        where.append("ps.class_year = %s")
        params.append(class_year)
        norm["class_year"] = class_year
    if position:
        pos = position.strip().upper()
        if pos != "ALL":
            if not re.match(r"^[A-Z]{1,4}$", pos):
                raise FA.BadFilter("position is QB, RB, WR, TE …")
            where.append("b.position = %s")
            params.append(pos)
            norm["position"] = pos
    if school is not None and school.strip():
        norm["school"] = FA.norm_name(school[:80])          # landing_build: that season's school, not today's
    if season is not None:
        if not 2000 <= season <= 2100:
            raise FA.BadFilter("season is a year")
        where.append("ps.season = %s")
        params.append(season)
        norm["season"] = season
    if q and q.strip():
        qq = FA._norm_q(q)[:80]
        where.append("replace(lower(concat_ws(' ', b.name, b.school)), chr(8217), chr(39)) like %s escape '\\'")
        params.append(FA._like(qq))
        norm["q"] = qq
    return (" and ".join(where) or "true"), tuple(params), norm


def _season_schools() -> dict[tuple, list[str]]:
    """(class, athlete, season) → his school(s) that season; {} without the schedule."""
    got = _room_cache.get("schools")
    if got is None:
        try:
            rows = db.query(SCHOOLS_SQL, ()).to_dict("records")
        except (psycopg.Error, db.DataNotReady) as exc:
            log.info("college film room: no schedule to read the schools from (%s)", type(exc).__name__)
            rows = []
        got = {(FI.i(r["class_year"]), FI.s(r["athlete_id"]), FI.i(r["season"])): [str(x) for x in r["schools"]] for r in rows}
        _room_cache.put("schools", got, ttl=None if got else RETRY_S)
    return got


def _school(cy: int | None, aid: str | None, season: int | None, today: str | None) -> str | None:
    """His school in that season; the board's (today's) only for the board's own season; else not known."""
    got = _season_schools().get((cy, aid, season))
    return " / ".join(got) if got else today if cy is not None and season == cy - 1 else None


def _landing_facets() -> dict:
    got = _room_cache.get("facets")
    if got is None:
        df = db.query(LANDING_FACETS_SQL, ())
        rows = df.to_dict("records")
        by_school: dict[str, list[tuple]] = {}
        for r in rows:
            k = (FI.i(r["class_year"]), FI.s(r["athlete_id"]), FI.i(r["season"]))
            for sc in _season_schools().get(k) or [_school(*k, FI.s(r["school"]))]:
                if sc:
                    by_school.setdefault(sc, []).append(k)
        got = {"class_years": sorted({FI.i(r["class_year"]) for r in rows} - {None}, reverse=True),
               "positions": sorted({FI.s(r["position"]) for r in rows} - {None}),
               "schools": FA._distinct_names([{"school": sc, "n": len(ks)} for sc, ks in by_school.items()], "school"),
               "seasons": sorted({FI.i(r["season"]) for r in rows} - {None}, reverse=True)}
        _room_cache.put("facets", got)
        _room_cache.put("by_school", by_school)
    return got


def _school_clause(school: str) -> tuple[str, tuple]:
    """The player-seasons of a school (normalised), as a condition on ``ps``."""
    keys = [k for sc, ks in (_room_cache.get("by_school") or {}).items() if FA.norm_name(sc) == school for k in ks]
    return ("(ps.class_year, ps.athlete_id, ps.season) in (select * from unnest(%s::int[], %s::text[], %s::int[]))",
            tuple([k[i] for k in keys] for i in range(3)))


EMPTY_ROOM_FACETS = {"class_years": [], "positions": [], "schools": [], "seasons": []}


def landing_build(page: int, per_page: int, **flt) -> dict:
    where, params, norm = landing_filters(**flt)
    from league_lab import prospect_rankings as PRK
    try:
        facets = _landing_facets()
        if norm.get("school"):
            clause, more = _school_clause(norm["school"])
            where, params = f"{clause} and {where}", more + params
        try:
            df = db.query(landing_sql(where), (PRK.METHODOLOGY,) + params + (per_page, (page - 1) * per_page))
        except psycopg.errors.UndefinedTable as exc:
            if "rank" not in str(exc) and "identity" not in str(exc):
                raise
            df = db.query(landing_sql(where, ranked=False), params + (per_page, (page - 1) * per_page))
        rows = df.to_dict("records")
        if rows:
            total = int(rows[0]["total_n"])
        elif page > 1:                       # past the end: the window count has no row to ride on
            total = int(db.query(landing_count_sql(where), params).iloc[0]["n"])
        else:
            total = 0
    except (psycopg.Error, db.DataNotReady) as exc:
        log.info("college film room: not available (%s)", type(exc).__name__)
        return {"available": False, "items": [], "total": 0, "page": page, "per_page": per_page,
                "facets": {k: list(v) for k, v in EMPTY_ROOM_FACETS.items()}, "filters": norm,
                "words": FA.UNAVAILABLE_WORDS}
    reels = _page_reels(rows)
    from .public.prospect_pages import profile_path
    items = []
    for r in rows:
        cy, aid, sea = FI.i(r["class_year"]), FI.s(r["athlete_id"]), FI.i(r["season"])
        name, school = FI.s(r["name"]), _school(cy, aid, sea, FI.s(r["school"]))
        items.append({"player": {**FI.player(class_year=cy, athlete_id=aid, name=name, position=FI.s(r["position"]),
                                             school=school),
                                 "path": profile_path(cy, {"athlete_id": aid, "name": name})},
                      "school": school, "season": sea, "reel": reels.get((cy, aid, sea)),
                      "games_with_film": FI.i(r["games_with_film"]) or 0, "uploads": FI.i(r["uploads"]) or 0,
                      "consensus_rank": FI.i(r.get("consensus_rank")),
                      "log_path": f"/api/prospects/{cy}/{aid}/log?season={sea}"})
    words = None if items else (FA.EMPTY_WORDS if not facets["seasons"] else FA.NO_MATCH_WORDS)
    return {"available": True, "items": items, "total": total, "page": page, "per_page": per_page,
            "facets": facets, "filters": norm, "words": words}


def _page_reels(rows: list[dict]) -> dict[tuple, dict | None]:
    """(class, athlete, season) → the featured reel of that season (the same rule), for the page's reel rows only."""
    want = [r for r in rows if bool(r.get("has_reel"))]
    if not want:
        return {}
    try:
        got = db.query(reel_rows_sql(), (sorted({str(r["athlete_id"]) for r in want}),)).to_dict("records")
    except (psycopg.Error, db.DataNotReady) as exc:
        log.info("college film room: no reels (%s)", type(exc).__name__)
        return {}
    out: dict[tuple, dict | None] = {}
    for r in want:
        cy, aid, sea = FI.i(r["class_year"]), FI.s(r["athlete_id"]), FI.i(r["season"])
        who = FI.player(class_year=cy, athlete_id=aid, name=FI.s(r["name"]), position=FI.s(r["position"]),
                        school=FI.s(r["school"]))
        mine = [d for d in got if FI.i(d["class_year"]) == cy and FI.s(d["athlete_id"]) == aid]
        pin_id = PR.youtube_id(FI.s(r.get("highlight_url")))
        items, pinned, prio = athlete_items(cy, aid, who, pin_id, mine, None)
        f = featured(items, pinned=pinned, priority=prio, season=sea)
        out[(cy, aid, sea)] = f["item"] if f else None
    return out


def landing_answer(page: int = 1, per_page: int = PER_PAGE, **flt) -> dict:
    page = max(1, min(int(page or 1), FA.MAX_PAGE))
    per_page = max(1, min(int(per_page or PER_PAGE), MAX_PER_PAGE))
    flt = {k: v for k, v in flt.items() if v not in (None, "")}
    landing_filters(**flt)                                  # a bad filter answers 400 before any read
    key = ("landing", page, per_page, tuple(sorted(flt.items())))
    out = _room_cache.get(key)
    if out is None:
        out = landing_build(page, per_page, **flt)
        _room_cache.put(key, out, ttl=None if out.get("available") else RETRY_S)
    return out


def clear() -> None:
    _log_cache.clear()
    _room_cache.clear()


def _bad(words: str, status: int = 400) -> JSONResponse:
    return JSONResponse({"error": words, "detail": words}, status_code=status, headers={"Cache-Control": "no-store"})


@router.get(PR.PATH + "/{class_year}/{athlete_id}/log")
def prospect_log(response: Response, class_year: int, athlete_id: str, season: int | None = None,
                 v: str | None = None):
    if season is not None and not 2000 <= season <= 2100:
        return _bad("season is a year")
    if v is not None and FI.valid_video(v) is None:
        return _bad("v is a YouTube video id")
    status, body = log_answer(class_year, athlete_id, season, v)
    if status != 200:
        return _bad(body["words"], status)
    return _json(body, response)


@router.get("/api/film/prospects")
def film_prospects(response: Response, class_year: int | None = None, position: str | None = None,
                   school: str | None = None, season: int | None = None, q: str | None = None, page: int = 1,
                   per_page: int = PER_PAGE):
    try:
        out = landing_answer(page, per_page, class_year=class_year, position=position, school=school, season=season,
                             q=q)
    except FA.BadFilter as exc:
        return _bad(str(exc))
    return _json(out, response)
