"""DY-8b: the one FilmItem (docs/FILM_ROOM.md § API) — the same shape on every surface: the prospect sheet
(``prospects.film_build``), the Film Room (``GET /api/film``) and the NFL player's film
(``GET /api/player/{gsis}/film``), both in ``film_api.py``.

This module only shapes rows the public projections (``film.published_nfl``, ``film.published_prospect``,
``film.published_pin``) already passed; it never reads anything itself and never calls YouTube. Ids are validated here
(a video id that is not 11 YouTube characters drops the item; a channel id that is not ``UC`` + 22 characters gives no
channel link); text is left as the uploader wrote it — the web escapes it.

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
    if not coverage:
        return None
    w = F.COVERAGE_WORDS.get(coverage, "Film")
    if coverage in ("highlights", "other") or verified:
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
    duration = i(d.get("duration_s"))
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
            "markers": markers(d.get("markers"), vid)}


def unchecked_pin(video_id: str, who: dict | None = None) -> dict | None:
    """A board pin read before ``film.published_pin`` exists: link-only (no embed, no channel credit known yet)."""
    return film_item({"video_id": video_id}, level="college", kind="pin", who=who, checked=False)
