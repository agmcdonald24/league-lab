"""DY-8b: the one FilmItem (docs/FILM_ROOM.md § API) — the same shape on every surface: the prospect sheet
(``prospects.film_build``), the Film Room (``GET /api/film``) and the NFL player's film
(``GET /api/player/{gsis}/film``), both in ``film_api.py``.

This module only shapes rows the public projections (``film.published_nfl``, ``film.published_prospect``,
``film.published_pin``) already passed; it never reads anything itself and never calls YouTube. Ids are validated here
(a video id that is not 11 YouTube characters drops the item; a channel id that is not ``UC`` + 22 characters gives no
channel link); text is left as the uploader wrote it — the web escapes it.

Round 3 (docs/FILM_ROOM.md § "Round 3 contract") adds ``source_priority`` (lower leads; 50 when the view has no
column yet), ``playback`` (``confirmed | untested | restricted | unavailable``; without the column: a checked row that
does not embed is ``restricted``, any other ``untested``), ``angle``, ``tags`` and ``group_key`` (``group_key()``: the
same key ``film_groups`` builds in SQL). A ``restricted`` / ``unavailable`` row is never embedded (the credit and the
YouTube link stay).

DY-11 (docs/COLLEGE_FILM.md § 3) adds ``clip_kind`` (``season_reel | partial_season | player_game | condensed_game |
unresolved``; null when the view has no column yet) and ``match_reason`` (the scan's words for a game match). A
college item with a ``clip_kind`` takes its ``section`` from it (``COLLEGE_SECTION``: season / game / condensed /
other); without one the section is derived as before (highlights / season / game).

Fields beyond the contract: ``checked`` (true for a row a projection passed; false only for a board pin read before
``film.published_pin`` exists — link-only, never embedded) and, in ``player``, both ``team`` and ``school`` (one of
them null: NFL rows carry the team at game time, college rows the school).
"""

from __future__ import annotations

import json
import re
from typing import Any

from league_lab import film as F

VIDEO_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")
CHANNEL_ID = re.compile(r"^UC[A-Za-z0-9_-]{22}$")
GSIS_ID = re.compile(r"^00-[0-9]{7}$")
WATCH = "https://www.youtube.com/watch?v={id}"
EMBED = "https://www.youtube-nocookie.com/embed/{id}"
CHANNEL = "https://www.youtube.com/channel/{id}"
SEASON_SCOPES = ("season", "multi_game")
PLAYBACK = ("confirmed", "untested", "restricted", "unavailable")
NOT_PLAYABLE = ("restricted", "unavailable")
DEFAULT_PRIORITY = 50
# ---- DY-11: the scan's classification of a college clip, and the section each one is shown in
CLIP_KINDS = ("season_reel", "partial_season", "player_game", "condensed_game", "unresolved")
COLLEGE_SECTION = {"season_reel": "season", "partial_season": "season", "player_game": "game",
                   "condensed_game": "condensed", "unresolved": "other"}


def _missing(v: Any) -> bool:
    if v is None:
        return True
    try:
        return bool(v != v)        # NaN / NaT
    except (TypeError, ValueError):
        return False


def s(v: Any) -> str | None:
    return None if _missing(v) else str(v)


def i(v: Any) -> int | None:
    if _missing(v):
        return None
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def day(v: Any) -> str | None:
    if _missing(v):
        return None
    try:
        return v.date().isoformat()
    except AttributeError:
        try:
            return v.isoformat()[:10]
        except AttributeError:
            return str(v)[:10]


def seconds_words(n: int | None) -> str | None:
    if n is None:
        return None
    h, rest = divmod(int(n), 3600)
    m, sec = divmod(rest, 60)
    return f"{h}:{m:02d}:{sec:02d}" if h else f"{m}:{sec:02d}"


def coverage_words(coverage: str | None, verified: bool) -> str | None:
    w = F.COVERAGE_WORDS.get(coverage or "")          # 'other': the uploader claims nothing, so there is nothing to say
    if w is None:
        return None
    if coverage == "highlights" or verified:
        return w
    return f"{w}, as the uploader describes it"


def section(scope: str | None, coverage: str | None) -> str:
    """highlights (coverage says so) | season (a season or multi-game reel) | game (everything else)."""
    if coverage == "highlights":
        return "highlights"
    if scope in SEASON_SCOPES:
        return "season"
    return "game"


def valid_video(v: Any) -> str | None:
    x = s(v)
    return x if x and VIDEO_ID.match(x) else None


def valid_channel(v: Any) -> str | None:
    x = s(v)
    return x if x and CHANNEL_ID.match(x) else None


def watch_url(video_id: str, start_s: int | None = None) -> str:
    u = WATCH.format(id=video_id)
    return f"{u}&t={int(start_s)}s" if start_s else u


def markers(raw: Any, video_id: str) -> list[dict]:
    if isinstance(raw, (bytes, str)):
        try:
            raw = json.loads(raw)
        except ValueError:
            raw = []
    out = []
    for m in raw if isinstance(raw, list) else []:
        if not isinstance(m, dict):
            continue
        start = i(m.get("start_s"))
        if start is None or start < 0:
            continue
        out.append({"start_s": start, "label": str(m.get("label") or ""), "at": seconds_words(start),
                    "game_id": s(m.get("game_id")), "watch_url": watch_url(video_id, start)})
    return out


def player(*, gsis_id: str | None = None, class_year: int | None = None, athlete_id: str | None = None,
           name: str | None = None, position: str | None = None, team: str | None = None,
           school: str | None = None) -> dict:
    return {"gsis_id": gsis_id, "class_year": class_year, "athlete_id": athlete_id, "name": name,
            "position": position, "team": team, "school": school}


def tags(raw: Any) -> list[str]:
    if isinstance(raw, str):
        raw = raw.strip("{}").split(",") if raw.startswith("{") else [raw]
    try:
        return [str(t).strip('" ') for t in raw if t is not None and str(t).strip('" ')] if raw is not None else []
    except TypeError:
        return []


def playback(d: dict, embed: bool, checked: bool) -> str:
    """The row's playback status; without one (a view before round 3): metadata only — restricted when a checked row
    does not embed, else untested (a metadata flag never confirms playback)."""
    p = s(d.get("playback"))
    if p in PLAYBACK:
        return p
    return "restricted" if checked and not embed else "untested"


def player_ref(level: str, *, gsis_id: str | None, class_year: int | None, athlete_id: str | None) -> str:
    """The canonical player id: a gsis id (NFL) or ``CLASS:ATHLETE`` (college)."""
    return (gsis_id or "") if level == "nfl" else f"{'' if class_year is None else class_year}:{athlete_id or ''}"


def group_key(level: str, *, gsis_id: str | None, class_year: int | None, athlete_id: str | None, season: int | None,
              phase: str | None, game_id: str | None, scope: str | None, video_id: str,
              clip_kind: str | None = None) -> str:
    """The Film Room's stable group key (docs/FILM_ROOM.md § Round 3): NFL game ``n:{gsis}:{season}:{phase}:{game}``,
    college game ``c:{class}:{athlete}:{season}:{game}``, season / multi-game ``s:{player}:{level}:{season}:{scope}``,
    anything else (an unresolved game, a pin) ``v:{player}:{video}``. DY-11: a college team broadcast of a game
    (``clip_kind = condensed_game``) is ``t:{class}:{athlete}:{season}:{game}``, kind ``condensed``: never one of his
    individual games. ``film_groups.GKEY`` is the same rule in SQL."""
    pid = player_ref(level, gsis_id=gsis_id, class_year=class_year, athlete_id=athlete_id)
    sea = "" if season is None else str(season)
    if scope in SEASON_SCOPES:
        return f"s:{pid}:{level}:{sea}:{scope}"
    if game_id:
        if level == "nfl":
            return f"n:{gsis_id or ''}:{sea}:{phase or ''}:{game_id}"
        if clip_kind == "condensed_game":
            return f"t:{pid}:{sea}:{game_id}"
        return f"c:{pid}:{sea}:{game_id}"
    return f"v:{pid}:{video_id}"


def group_kind(key: str) -> str:
    if key.startswith(("n:", "c:")):
        return "game"
    if key.startswith("t:"):
        return "condensed"
    if key.startswith("s:"):
        return "multi_game" if key.endswith(":multi_game") else "season"
    return "video"


def film_item(d: dict, *, level: str, kind: str = "film", who: dict | None = None, checked: bool = True) -> dict | None:
    """A FilmItem from one projection row (``published_nfl`` / ``published_prospect`` / ``published_pin`` columns);
    None when its video id is not a YouTube id. ``embed`` is the row's (the projection decides it) and only true with
    an id; an unchecked row is never embedded."""
    vid = valid_video(d.get("video_id"))
    if vid is None:
        return None
    cov = s(d.get("coverage"))
    scope = s(d.get("scope"))
    verified = bool(d.get("coverage_verified")) if not _missing(d.get("coverage_verified")) else False
    channel_id = valid_channel(d.get("channel_id"))
    embed = bool(checked and not _missing(d.get("embed")) and d.get("embed"))
    pb = playback(d, embed, checked)
    embed = embed and pb not in NOT_PLAYABLE
    prio = i(d.get("source_priority"))
    duration = i(d.get("duration_s"))
    clip = s(d.get("clip_kind"))
    clip = clip if clip in CLIP_KINDS else None
    if level == "college" and clip is not None:
        sec = COLLEGE_SECTION[clip]
    else:
        sec = "highlights" if kind == "pin" and cov is None else section(scope, cov)
    if who is None:
        who = player()
    return {"video_id": vid, "kind": kind, "section": sec,
            "title": s(d.get("title")), "channel": s(d.get("channel_title")), "channel_id": channel_id,
            "channel_url": CHANNEL.format(id=channel_id) if channel_id else None,
            "published": day(d.get("published_at")), "length": seconds_words(duration), "duration_s": duration,
            "level": level, "player": who,
            "season": i(d.get("season")), "phase": s(d.get("phase")), "week": i(d.get("week")),
            "game_id": s(d.get("game_id")), "game_date": day(d.get("game_date")), "opponent": s(d.get("opponent")),
            "team": who.get("team") if level == "nfl" else who.get("school"),
            "scope": scope, "coverage": cov, "coverage_words": coverage_words(cov, verified), "verified": verified,
            "embed": embed, "embed_url": EMBED.format(id=vid) if embed else None,
            "watch_url": watch_url(vid), "checked": bool(checked),
            "markers": markers(d.get("markers"), vid),
            "source_priority": DEFAULT_PRIORITY if prio is None else prio, "playback": pb, "angle": s(d.get("angle")),
            "tags": tags(d.get("tags")), "clip_kind": clip, "match_reason": s(d.get("match_reason")),
            "group_key": s(d.get("gkey")) or group_key(
                level, gsis_id=who.get("gsis_id"), class_year=who.get("class_year"), athlete_id=who.get("athlete_id"),
                season=i(d.get("season")), phase=s(d.get("phase")), game_id=s(d.get("game_id")), scope=scope,
                video_id=vid, clip_kind=clip)}


def unchecked_pin(video_id: str, who: dict | None = None) -> dict | None:
    """A board pin read before ``film.published_pin`` exists: link-only (no embed, no channel credit known yet)."""
    return film_item({"video_id": video_id}, level="college", kind="pin", who=who, checked=False)
