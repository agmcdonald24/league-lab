"""DY-8 (Iteration 39), DY-8b (the NFL film) — the film library's pure rules: YouTube's answers read into rows, an upload's title matched to the
short list of players, and the uploader's own words turned into hints for the editor.

Nothing here talks to YouTube or the database (scripts/film_scan.py does; the tables are scripts/hosted_film.sql).

**A name match is a proposal, never a link.** AGENTS.md rule 3 (never join players by name) holds: a title that
contains a target's name puts one *pending* row in ``film.review``; only the editor's ``approved`` publishes it, and the
editor can correct the identity first. Two targets with the same name both get a proposal, each saying so.

**Hints are the uploader's wording, not facts.** "Every target" in a title is what the uploader claims; the hint fills
an empty ``coverage`` on approval, and ``coverage_verified`` stays false until the editor has watched it. A year in the
title is the season hint only when exactly one plausible year appears; the upload date is never used (a 2026 game can
be posted in 2027). "Week 12" / "Wk 12" is a week hint only; a week with no year in the title gives no season hint (it is
never defaulted to the current season), and a weekly NFL hint becomes a game hint only when the schedule gives exactly
one played game (``resolve_game``). No football statistic is ever derived from YouTube.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime, timedelta
from urllib.parse import parse_qs, urlparse

CACHE_DAYS = 30            # YouTube's developer policies: refresh or delete cached API data within 30 days
REFRESH_AFTER_DAYS = 20    # the scan re-checks a cached video once it is this old (featured ones every run)
WINDOW_OVERLAP = timedelta(days=3)   # a nightly re-reads the last successful window's final days

COVERAGES = ("highlights", "every_target", "every_catch", "every_carry", "every_touch", "every_dropback",
             "dropbacks_and_runs", "every_pass", "passes_and_runs", "every_snap", "other")
SCOPES = ("game", "season", "multi_game")

# ---------------------------------------------------------------------------------------------- ids and links

_YT_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")
_YT_URL = re.compile(r"^https://(?:www\.|m\.)?(?:youtube\.com|youtu\.be)/")


def youtube_id(url: str | None) -> str | None:
    """The 11-character video id out of a YouTube link (watch?v=, youtu.be/, /shorts/, /embed/, /live/) or a bare id;
    None for anything else."""
    if not url:
        return None
    url = url.strip()
    if _YT_ID.match(url):
        return url
    if not _YT_URL.match(url):
        return None
    u = urlparse(url)
    cand = parse_qs(u.query).get("v", [None])[0]
    if not cand:
        parts = [x for x in u.path.split("/") if x]
        if u.netloc.endswith("youtu.be"):
            cand = parts[0] if parts else None
        elif len(parts) >= 2 and parts[0] in ("shorts", "embed", "live", "v"):
            cand = parts[1]
    return cand if cand and _YT_ID.match(cand) else None


def source_kind(ref: str) -> str:
    """'handle' (@name), 'channel' (UC…) or 'playlist' (PL…, UU…, FL…, OL…); ValueError for anything else."""
    if re.fullmatch(r"@[A-Za-z0-9._-]{3,30}", ref):
        return "handle"
    if re.fullmatch(r"UC[A-Za-z0-9_-]{22}", ref):
        return "channel"
    if re.fullmatch(r"(PL|UU|FL|OL)[A-Za-z0-9_-]{10,64}", ref):
        return "playlist"
    raise ValueError(f"not a channel handle, channel id or playlist id: {ref!r}")


# ---------------------------------------------------------------------------------------------- YouTube's answers

_DUR = re.compile(r"^P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?$")


def duration_seconds(iso: str | None) -> int | None:
    """ISO 8601 duration as YouTube sends it (PT1H2M3S, P0D for a live stream) → seconds; None when unreadable."""
    if not iso:
        return None
    m = _DUR.match(iso)
    if not m or not any(m.groups()) and iso != "P0D":
        return None
    d, h, mi, s = (int(x) if x else 0 for x in m.groups())
    return ((d * 24 + h) * 60 + mi) * 60 + s


def _ts(v: str | None) -> datetime | None:
    if not v:
        return None
    try:
        return datetime.fromisoformat(v.replace("Z", "+00:00"))
    except ValueError:
        return None


@dataclass
class Video:
    video_id: str
    channel_id: str | None = None
    channel_title: str | None = None
    title: str | None = None
    description: str | None = None
    tags: list[str] = field(default_factory=list)
    published_at: datetime | None = None
    duration_s: int | None = None
    privacy: str | None = None
    upload_status: str | None = None
    embeddable: bool | None = None
    region_blocked: list[str] = field(default_factory=list)
    region_allowed: list[str] = field(default_factory=list)
    available: bool = True


def video_from_api(item: dict) -> Video:
    """One ``videos.list`` item (part=snippet,status,contentDetails) → the fields we keep; nothing else is stored."""
    sn = item.get("snippet") or {}
    st = item.get("status") or {}
    cd = item.get("contentDetails") or {}
    rr = cd.get("regionRestriction") or {}
    privacy = st.get("privacyStatus")
    upload = st.get("uploadStatus")
    return Video(
        video_id=item["id"], channel_id=sn.get("channelId"), channel_title=sn.get("channelTitle"),
        title=sn.get("title"), description=(sn.get("description") or "")[:5000], tags=list(sn.get("tags") or [])[:30],
        published_at=_ts(sn.get("publishedAt")), duration_s=duration_seconds(cd.get("duration")),
        privacy=privacy, upload_status=upload, embeddable=st.get("embeddable"),
        region_blocked=list(rr.get("blocked") or []), region_allowed=list(rr.get("allowed") or []),
        available=privacy in ("public", "unlisted") and upload in (None, "processed"),
    )


def gone(video_id: str) -> Video:
    """A video ``videos.list`` no longer returns (deleted, or private to its owner)."""
    return Video(video_id=video_id, available=False)


def playlist_items(page: dict) -> list[tuple[str, datetime | None]]:
    """One ``playlistItems.list`` page (part=contentDetails) → (video id, published) newest first, as YouTube sends."""
    out = []
    for it in page.get("items") or []:
        cd = it.get("contentDetails") or {}
        vid = cd.get("videoId")
        if vid and _YT_ID.match(vid):
            out.append((vid, _ts(cd.get("videoPublishedAt"))))
    return out


def expiry(checked: datetime) -> datetime:
    return checked + timedelta(days=CACHE_DAYS)


# ---------------------------------------------------------------------------------------------- matching

def norm(s: str | None) -> str:
    """Lower case, accents off, punctuation to spaces, one space between words ("Ja'Marr" → "ja marr")."""
    s = re.sub(r"[’‘'`´]", " ", str(s or ""))
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", s).split())


_SUFFIX = re.compile(r"\s+(jr|sr|ii|iii|iv|v)$")


def name_forms(name: str, aliases: list[str] | None = None) -> list[str]:
    """The normalised forms a title may carry: the name, the name without a suffix, the aliases. Two words at least —
    a surname alone matches too much."""
    forms = []
    for n in [name, *(aliases or [])]:
        f = norm(n)
        for g in (f, _SUFFIX.sub("", f)):
            if len(g.split()) >= 2 and g not in forms:
                forms.append(g)
    return forms


SKIP = re.compile(
    r"\b(reacts?|reaction|reacting|madden|ncaa ?(football )?\d\d|college football \d\d|cfb ?\d\d|preview|predictions?|"
    r"mock draft|podcast|live ?stream|rewind|top \d+ (plays|players)|fantasy (football )?(advice|start|sit)|start sit)\b"
)


def skip_reason(title: str | None) -> str | None:
    """Uploads that are not film of a player: reactions, the video games, previews, podcasts, top-N mixes."""
    m = SKIP.search(norm(title))
    return m.group(0) if m else None


@dataclass(frozen=True)
class Target:
    """A college prospect on the short list (prospects.board's key)."""
    class_year: int
    athlete_id: str
    name: str
    aliases: tuple[str, ...] = ()
    position: str | None = None
    school: str | None = None


@dataclass(frozen=True)
class NflTarget:
    """An NFL player on the short list (the gsis_id; never a name join: the name only narrows the review list)."""
    gsis_id: str
    name: str
    aliases: tuple[str, ...] = ()
    position: str | None = None
    team: str | None = None


@dataclass
class Proposal:
    video_id: str
    class_year: int | None
    athlete_id: str | None
    matched_on: str
    hint_season: int | None
    hint_scope: str | None
    hint_coverage: str | None
    gsis_id: str | None = None
    hint_week: int | None = None
    hint_round: str | None = None          # WC | DIV | CON | SB: a postseason round named in the title
    # the game the week hint resolves to (set by the scan from the schedule, only when exactly one played game fits)
    hint_game_id: str | None = None
    hint_team: str | None = None
    hint_opponent: str | None = None
    hint_phase: str | None = None
    hint_game_date: date | None = None

    @property
    def level(self) -> str:
        return "nfl" if self.gsis_id else "college"


def _contains(hay: str, form: str) -> bool:
    return re.search(rf"(?<![a-z0-9]){re.escape(form)}(?![a-z0-9])", hay) is not None


def match(video: Video, targets: list[Target | NflTarget]) -> list[Proposal]:
    """Every target (college or NFL) whose name (or alias) is in the upload's **title**. The description is not
    searched: a cutup's description lists teammates and opponents. A skipped upload proposes nothing; a missing match is
    a normal outcome. Two targets with the same name (in either list) are both proposed, each saying so."""
    if not video.available or skip_reason(video.title):
        return []
    t = norm(video.title)
    hits: list[tuple[Target | NflTarget, str]] = []
    for tg in targets:
        for f in name_forms(tg.name, list(tg.aliases)):
            if _contains(t, f):
                hits.append((tg, f))
                break
    if not hits:
        return []
    names = [h[1] for h in hits]
    season, scope, coverage = hints(video.title, video.description)
    week, rnd = week_hint(video.title)
    out = []
    for tg, f in hits:
        same = names.count(f) > 1
        words = f"title: {f}" + (" (same name as another target: check the school)" if same else "")
        if isinstance(tg, NflTarget):
            out.append(Proposal(video.video_id, None, None, words, season, scope, coverage, gsis_id=tg.gsis_id,
                                hint_week=week, hint_round=rnd))
        else:
            out.append(Proposal(video.video_id, tg.class_year, tg.athlete_id, words, season, scope, coverage,
                                hint_week=week, hint_round=rnd))
    return out


# ---------------------------------------------------------------------------------------------- the uploader's words

# the combined claims first ("every dropback and run" is not "every dropback"); norm() has turned "&" and "+" into spaces
_COVERAGE_WORDS = [
    ("dropbacks_and_runs", r"(every|all) drop ?backs? (and )?(runs?|rushe?s?|scrambles?)|drop ?backs (and )?(runs|rushes)"),
    ("passes_and_runs", r"(every|all) (pass(es)?|throws?|pass attempts?) (and )?(runs?|rushe?s?|carr(y|ies))"
                        r"|(passes|throws) (and )?(runs|rushes|carries)"),
    ("every_dropback", r"every drop ?back|all drop ?backs"),
    ("every_pass", r"every (pass attempt|pass|throw)|all (pass attempts|passes|throws)"),
    ("every_snap", r"every snap|all snaps"),
    ("every_target", r"every target|all targets"),
    ("every_catch", r"every (catch|reception)|all (catches|receptions)"),
    ("every_carry", r"every (carry|rush|run)|all (carries|rushes|runs)"),
    ("every_touch", r"every touch|all touches"),
    ("highlights", r"highlights?"),
]
_ROUNDS = [("WC", r"wild ?card"), ("DIV", r"divisional (round|playoffs?|game)"),
           ("CON", r"(afc|nfc|conference) championship"), ("SB", r"super ?bowl")]
_GAME = re.compile(r"\b(vs|v)\b|\bweek ?\d{1,2}\b|\bwk ?\d{1,2}\b|\b(wild ?card|divisional round|championship|super ?bowl)\b")
_SEASON = re.compile(r"\b(full season|season (cutup|film|highlights?|tape)|\d{4} season|all season)\b")
_MULTI = re.compile(r"\b(\d+ games|career|best of|last \d+ games)\b")
_YEAR = re.compile(r"\b(20\d\d)\b")
_WEEK = re.compile(r"\b(?:week|wk) ?(\d{1,2})\b")


def hints(title: str | None, description: str | None = None) -> tuple[int | None, str | None, str | None]:
    """(season, scope, coverage) as the title words them; each None when the title does not say. The description only
    sharpens coverage ("every target" written there when the title says "highlights"). The season is a year written in
    the title, exactly one: "Week 7" with no year gives none (never the current season)."""
    t = norm(title)
    years = sorted({int(y) for y in _YEAR.findall(t) if 2000 <= int(y) <= 2100})
    season = years[0] if len(years) == 1 else None
    coverage = None
    for key, pat in _COVERAGE_WORDS:
        if re.search(rf"\b({pat})\b", t):
            coverage = key
            break
    if coverage in (None, "highlights") and description:
        d = norm(description)[:600]
        for key, pat in _COVERAGE_WORDS[:-1]:
            if re.search(rf"\b({pat})\b", d):
                coverage = key
                break
    if _MULTI.search(t):
        scope = "multi_game"
    elif _SEASON.search(t):
        scope = "season"
    elif _GAME.search(t):
        scope = "game"
    else:
        scope = None
    return season, scope, coverage


def week_hint(title: str | None) -> tuple[int | None, str | None]:
    """(week, postseason round) as the title words them: "Week 12" / "Wk 12" / "week12" → (12, None); "Wild Card" →
    (None, 'WC'). A hint for the editor and for ``resolve_game`` only, never a fact; two different weeks → none."""
    t = norm(title)
    weeks = {int(w) for w in _WEEK.findall(t) if 1 <= int(w) <= 22}
    week = weeks.pop() if len(weeks) == 1 else None
    rnds = [k for k, pat in _ROUNDS if re.search(rf"\b({pat})\b", t)]
    return week, (rnds[0] if len(rnds) == 1 else None)


@dataclass(frozen=True)
class GameRow:
    """One game an NFL player played (analytics.fct_player_game with dim_game's game_type), read by the scan."""
    gsis_id: str
    season: int
    week: int
    season_type: str            # REG | POST
    game_type: str | None       # REG | WC | DIV | CON | SB
    game_id: str
    team: str | None
    opponent: str | None
    game_date: date | None


def resolve_game(games: list[GameRow], gsis_id: str, season: int | None, week: int | None,
                 rnd: str | None = None) -> GameRow | None:
    """The one played game a weekly title can mean, or None. Needs the season (a year in the title; never defaulted)
    and a week or a postseason round. The player's own games carry his team that day (a trade moves it; a bye has no
    row). A postseason game is played in January of the next calendar year: a title year that has no such game is read
    as the football season before it when the game's date is in that year. Two candidates → None (ambiguous)."""
    if season is None or (week is None and rnd is None):
        return None
    mine = [g for g in games if g.gsis_id == gsis_id]

    def pick(s: int) -> list[GameRow]:
        if rnd is not None:
            return [g for g in mine if g.season == s and g.game_type == rnd]
        return [g for g in mine if g.season == s and g.week == week]

    cand = pick(season)
    if not cand:
        cand = [g for g in pick(season - 1) if g.game_date is not None and g.game_date.year == season]
    return cand[0] if len(cand) == 1 else None


def with_game(p: Proposal, g: GameRow | None) -> Proposal:
    """The proposal with the resolved game's hints (the season becomes the game's football season)."""
    if g is None:
        return p
    return replace(p, hint_season=g.season, hint_scope=p.hint_scope or "game", hint_week=g.week, hint_game_id=g.game_id,
                   hint_team=g.team, hint_opponent=g.opponent,
                   hint_phase="post" if g.season_type == "POST" else "regular", hint_game_date=g.game_date)


COVERAGE_WORDS = {
    "highlights": "Highlights",
    "every_target": "Every target",
    "every_catch": "Every catch",
    "every_carry": "Every carry",
    "every_touch": "Every touch",
    "every_dropback": "Every dropback",
    "dropbacks_and_runs": "Every dropback and run",
    "every_pass": "Every pass attempt",
    "passes_and_runs": "Passes and runs",
    "every_snap": "Every snap",
    "other": "Film",
}


def now() -> datetime:
    return datetime.now(UTC)
