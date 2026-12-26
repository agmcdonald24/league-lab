"""DY-8 (Iteration 39), DY-8b (the NFL film) — the film library's pure rules: YouTube's answers read into rows, an upload's title matched to the
short list of players, and the uploader's own words turned into hints for the editor.

Nothing here talks to YouTube or the database (scripts/film_scan.py does; the tables are scripts/hosted_film.sql).

**A name match resolves only to a target's own key.** AGENTS.md rule 3 (never join players by name) holds for
identity: a title that contains a target's name proposes that target's canonical key (prospects.board's key or the
gsis_id), never a new identity. Since 2026-12-18 (the owner's decision) an unambiguous proposal approves itself
(``auto_decision``: reviewer 'auto'); anything ambiguous stays pending, and a wrong auto match is rejected in film.inbox
and stays rejected. Two targets with the same name both get a pending proposal, each saying so, unless the school / team
/ position beside the name tells them apart.

**Hints are the uploader's wording, not facts.** "Every target" in a title is what the uploader claims; the hint fills
an empty ``coverage`` on approval, and ``coverage_verified`` stays false until the editor has watched it. A year in the
title is the season hint only when exactly one plausible year appears; the upload date alone never gives one (a 2026 game can
be posted in 2027). "Week 12" / "Wk 12" is a week hint only; a week with no year in the title gives a season only when
the upload came within 14 days after the player's game that week this season (``infer_season``), and a weekly NFL hint becomes a game hint only when the schedule gives exactly
one played game (``resolve_game``). No football statistic is ever derived from YouTube.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime, timedelta
from functools import lru_cache
from urllib.parse import parse_qs, urlparse

CACHE_DAYS = 30            # YouTube's developer policies: refresh or delete cached API data within 30 days
REFRESH_AFTER_DAYS = 20    # the scan re-checks a cached video once it is this old (featured ones every run)
WINDOW_OVERLAP = timedelta(days=3)   # a nightly re-reads the last successful window's final days

COVERAGES = ("highlights", "every_target", "every_catch", "every_carry", "every_touch", "every_dropback",
             "dropbacks_and_runs", "every_pass", "passes_and_runs", "every_snap", "every_route", "other")
# round 3 (2026-12-18): the camera angle and the analysis tags are separate from the coverage (a route cut can be
# every_route AND all22); all three are the uploader's claim (coverage_verified stays false)
ANGLES = ("all22", "broadcast", "endzone")
TAGS = ("qb_concepts", "routes", "breakdown")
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


@lru_cache(maxsize=8192)
def _forms(name: str, aliases: tuple[str, ...]) -> tuple[str, ...]:
    return tuple(name_forms(name, list(aliases)))


SKIP = re.compile(
    r"\b(reacts?|reaction|reacting|madden|ncaa ?(football )?\d\d|college football \d\d|cfb ?\d\d|preview|predictions?|"
    r"mock draft|podcast|live ?stream|rewind|top \d+ (plays|players)|fantasy (football )?(advice|start|sit)|start sit)\b"
)


# Talk and lists of statistics: neither shows him playing. A title that also claims film of the player anywhere ("... the
# most targets in the NFL | every target") still passes.
TALK = re.compile(
    r"\b(press ?conference|presser|interviews?|post ?game (comments|speech|remarks|media)|speaks|talks (about|with|to)|"
    r"locker room|(?<!season )recap|"
    r"(yards?|yardage|td|touchdown|passing|rushing|receiving|sacks?|interceptions?|league) leaders?|"
    r"leads the (pack|league|nfl)|(qb|rb|wr|te|quarterback|running back|receiver|tight end|player|power) rankings?|"
    r"most (dropped |deep )?(passes|interceptions|yards|touchdowns|tds|drops|targets|catches|receptions|carries)"
    r"[a-z ]* (in (the nfl|20\d\d)|(through|thru|after) week ?\d{1,2}))\b"
)
# A player on a result: "Jordan Love on Green Bay's Week 6 Win vs. Cowboys | I Want To Make Every Throw", "Jordan Love,
# Week 9 Loss | ...". The words after the bar are a quote and may hold anything, so only the part that names the result
# counts, and only when it names no play of his ("best plays from his Week 9 win", "3 TDs in Week 9 win" are film).
_ON_RESULT = re.compile(r"\b(week|wk) ?\d{1,2} (win|loss|victory|defeat)\b")
_PLAYS = re.compile(r"\b(plays?|throws?|pass(es)?|catch(es)?|runs?|carries|targets?|snaps?|drives?|moments?|yards?|yds?|"
                    r"tds?|touchdowns?|film|tape|cut ?ups?|all 22|full game)\b")


def _claims_film(t: str) -> bool:
    return any(re.search(rf"\b({pat})\b", t) for _, pat in _COVERAGE_WORDS)


def skip_reason(title: str | None) -> str | None:
    """Uploads that are not film of a player: reactions, the video games, previews, podcasts, top-N mixes, press
    conferences and other talk (``TALK``, ``_ON_RESULT``), statistics lists."""
    t = norm(title)
    m = SKIP.search(t) or (None if _claims_film(t) else TALK.search(t))
    if m:
        return m.group(0)
    for part in (norm(x) for x in (title or "").split("|")):
        m = _ON_RESULT.search(part)
        if m and not _claims_film(part) and not _PLAYS.search(part):
            return m.group(0)
    return None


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
    hits: int = 1                          # how many targets the title named (auto-approval needs exactly one)
    hint_angle: str | None = None          # all22 | broadcast | endzone (the uploader's words)
    hint_tags: tuple[str, ...] = ()        # qb_concepts, routes, breakdown (the uploader's words)
    conflict: str | None = None            # why the title contradicts the schedule (never auto-approved)
    nfl_latest: int | None = None          # the newest NFL season with games (the scan's game index), for the calendar
    # DY-11 (college): the clip's classification (``classify``) and the game it resolved to (``resolve_college_game``)
    clip_kind: str | None = None           # season_reel | partial_season | player_game | condensed_game | unresolved
    match_reason: str | None = None        # why the game is the one, or why none is
    season_from: str | None = None         # 'title' (a year written) | 'upload' (the college calendar) | None
    draft_only: bool = False               # the title's only year is a draft class's: never approved automatically

    @property
    def level(self) -> str:
        return "nfl" if self.gsis_id else "college"


def _contains(hay: str, form: str) -> bool:
    if form not in hay:                  # the cheap test first: a scan matches thousands of titles to hundreds of names
        return False
    return re.search(rf"(?<![a-z0-9]){re.escape(form)}(?![a-z0-9])", hay) is not None


# NFL team nicknames (nflverse codes; the Rams are LA there). Nicknames only: a two-letter code in a title ("NO", "SF")
# is too often an ordinary word.
NFL_TEAMS = {
    "ARI": ("cardinals",), "ATL": ("falcons",), "BAL": ("ravens",), "BUF": ("bills",), "CAR": ("panthers",),
    "CHI": ("bears",), "CIN": ("bengals",), "CLE": ("browns",), "DAL": ("cowboys",), "DEN": ("broncos",),
    "DET": ("lions",), "GB": ("packers",), "HOU": ("texans",), "IND": ("colts",), "JAX": ("jaguars", "jags"),
    "KC": ("chiefs",), "LA": ("rams",), "LAC": ("chargers",), "LV": ("raiders",), "MIA": ("dolphins",),
    "MIN": ("vikings",), "NE": ("patriots",), "NO": ("saints",), "NYG": ("giants",), "NYJ": ("jets",),
    "PHI": ("eagles",), "PIT": ("steelers",), "SEA": ("seahawks",), "SF": ("49ers", "niners"),
    "TB": ("buccaneers", "bucs"), "TEN": ("titans",), "WAS": ("commanders",),
}
_TEAM_ALIASES = {"LAR": "LA", "WSH": "WAS", "JAC": "JAX", "OAK": "LV", "SD": "LAC", "STL": "LA"}
_POSITIONS = {"QB": ("qb", "quarterback"), "RB": ("rb", "running back"), "WR": ("wr", "wide receiver"),
              "TE": ("te", "tight end")}


def team_code(team: str | None) -> str | None:
    if not team:
        return None
    t = team.upper()
    return _TEAM_ALIASES.get(t, t)


def team_mentions(text: str | None) -> set[str]:
    """The NFL teams a title or channel name names by nickname ("San Francisco 49ers" → {'SF'})."""
    t = norm(text)
    return {code for code, nicks in NFL_TEAMS.items() if any(_contains(t, n) for n in nicks)}


def _tiebreak(tg: Target | NflTarget, title: str, channel: str) -> int:
    """How strongly the title (or the uploader's channel) points at this one of several same-named targets: the school
    or the team (2), the position (1). Words beside the name only: the identity stays the target's key."""
    score = 0
    if isinstance(tg, Target):
        sch = norm(tg.school)
        if sch and (_contains(title, sch) or _contains(channel, sch)):
            score += 2
    else:
        code = team_code(tg.team)
        if code and (code in team_mentions(title) or code in team_mentions(channel)):
            score += 2
    pos = _POSITIONS.get((tg.position or "").upper())
    if pos and any(_contains(title, w) for w in pos):
        score += 1
    return score


def match(video: Video, targets: list[Target | NflTarget]) -> list[Proposal]:
    """Every target (college or NFL) whose name (or alias) is in the upload's **title**. The description is not
    searched: a cutup's description lists teammates and opponents. A skipped upload proposes nothing; a missing match is
    a normal outcome. Two targets with the same name (in either list) are both proposed, each saying so — unless the
    title or the uploader's channel names the school / team (or the position) of exactly one of them: then only that
    one is proposed ("same name: told apart by ...")."""
    if not video.available or skip_reason(video.title):
        return []
    t = norm(video.title)
    hits: list[tuple[Target | NflTarget, str]] = []
    for tg in targets:
        for f in _forms(tg.name, tuple(tg.aliases)):
            if _contains(t, f):
                hits.append((tg, f))
                break
    if not hits:
        return []
    chan = norm(video.channel_title)
    told_apart: set[str] = set()
    for f in {h[1] for h in hits}:
        group = [h for h in hits if h[1] == f]
        if len(group) < 2:
            continue
        scores = [_tiebreak(tg, t, chan) for tg, _ in group]
        best = max(scores)
        if best > 0 and scores.count(best) == 1:
            keep = group[scores.index(best)]
            hits = [h for h in hits if h[1] != f or h is keep]
            told_apart.add(f)
    names = [h[1] for h in hits]
    season, scope, coverage = hints(video.title, video.description)
    week, rnd = week_hint(video.title)
    angle, tags = labels(video.title, video.description)
    pre = "pre" if preseason(video.title) else None
    out = []
    for tg, f in hits:
        same = names.count(f) > 1
        words = f"title: {f}" + (" (same name as another target: check the school)" if same else
                                 " (same name: told apart by school / team / position)" if f in told_apart else "")
        if isinstance(tg, NflTarget):
            out.append(Proposal(video.video_id, None, None, words, season, scope, coverage, gsis_id=tg.gsis_id,
                                hint_week=week, hint_round=rnd, hits=len(hits), hint_angle=angle, hint_tags=tags,
                                hint_phase=pre))
        else:
            out.append(Proposal(video.video_id, tg.class_year, tg.athlete_id, words, season, scope, coverage,
                                hint_week=week, hint_round=rnd, hits=len(hits), hint_angle=angle, hint_tags=tags))
    return out


# ---------------------------------------------------------------------------------------------- the uploader's words

# the combined claims first ("every dropback and run" is not "every dropback"); norm() has turned "&" and "+" into spaces
_COVERAGE_WORDS = [
    ("dropbacks_and_runs", r"(every|all) drop ?backs? (and )?(runs?|rushe?s?|scrambles?)|drop ?backs (and )?(runs|rushes)"),
    ("passes_and_runs", r"(every|all) (pass(es)?|throws?|pass attempts?) (and )?(runs?|rushe?s?|carr(y|ies))"
                        r"|(passes|throws) (and )?(runs|rushes|carries)"),
    ("every_dropback", r"every drop ?back|all drop ?backs"),
    ("every_pass", r"every (pass attempt|pass|throw)|all (pass attempts|passes|throws)"),
    ("every_snap", r"every (snap|play)|all (snaps|plays)"),
    ("every_route", r"every route|all routes|routes"),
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
# DY-11: a draft class's year ("2027 NFL Draft", "2027 draft prospect", "class of 2027") is never a season played
_DRAFT_YEAR = re.compile(r"\b(20\d\d) (nfl )?(draft|mock)\b|\b(20\d\d) (nfl )?(draft )?prospects?\b"
                         r"|\bclass of (20\d\d)\b|\b(nfl )?draft (class )?(of )?(20\d\d)\b")
# a milestone is not a season either: "2000 career rushing yds", "2000 yards"
_MILESTONE = re.compile(r"\b20\d\d ((career|total|all purpose|scrimmage|rushing|receiving|passing) ){0,3}(yards?|yds?|yarder)\b")
_SPAN = re.compile(r"\b(20\d\d) (20\d\d)\b")


def draft_years(t: str) -> set[int]:
    """The years a normalised title names as a draft class."""
    return {int(y) for m in _DRAFT_YEAR.finditer(t) for y in m.groups() if y and y.isdigit() and len(y) == 4}


def playing_years(t: str) -> list[int]:
    """The years a normalised title may mean as a season: every 20xx except a draft class's year; "2025-26" / "2025-2026"
    is the season 2025; a milestone in yards is not a year."""
    t = _MILESTONE.sub(" ", _DRAFT_YEAR.sub(" ", t))
    for a, b in _SPAN.findall(t):
        if int(b) == int(a) + 1:
            t = t.replace(f"{a} {b}", a)
    return sorted({int(y) for y in _YEAR.findall(t) if 2000 <= int(y) <= 2100})
_WEEK = re.compile(r"\b(?:week|wk) ?(\d{1,2})\b")


def hints(title: str | None, description: str | None = None) -> tuple[int | None, str | None, str | None]:
    """(season, scope, coverage) as the title words them; each None when the title does not say. The description only
    sharpens coverage ("every target" written there when the title says "highlights"). The season is a year written in
    the title, exactly one: "Week 7" with no year gives none (never the current season)."""
    t = norm(title)
    years = playing_years(t)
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


_ANGLE_WORDS = [
    ("all22", r"all ?22|coach(es| s)? (film|tape|cam)"),
    ("endzone", r"end ?zone (angle|view|cam|camera)"),
    ("broadcast", r"broadcast (angle|view|feed|camera)"),
]
_TAG_WORDS = [
    ("qb_concepts", r"(passing|pass|qb) concepts?"),
    ("routes", r"routes?( running| runner| tree)?"),
    ("breakdown", r"breakdown|film (study|review|room)|analysis"),
]


def labels(title: str | None, description: str | None = None) -> tuple[str | None, tuple[str, ...]]:
    """(camera angle, analysis tags) as the uploader words them: "All-22" / "all 22" / "coaches film" → all22;
    "passing concepts" → qb_concepts; "routes" → routes. The title first; the start of the description may add an
    angle the title does not give. The uploader's claim, never verified and never a statistic."""
    t = norm(title)
    d = norm(description)[:300]
    angle = None
    for text in (t, d):
        for key, pat in _ANGLE_WORDS:
            if re.search(rf"\b({pat})\b", text):
                angle = key
                break
        if angle:
            break
    tags = tuple(k for k, pat in _TAG_WORDS if re.search(rf"\b({pat})\b", t))
    return angle, tags


_PRE = re.compile(r"\b(pre ?season|ps (week|wk) ?\d{1,2}|hall of fame game)\b")


def preseason(title: str | None) -> bool:
    """A preseason title ("Preseason Week 2", "PS Week 1", "preseason vs Packers"): never a regular-season week."""
    return _PRE.search(norm(title)) is not None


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
    season_type: str            # REG | POST (PRE when the schedule carries the preseason)
    game_type: str | None       # REG | WC | DIV | CON | SB
    game_id: str
    team: str | None
    opponent: str | None
    game_date: date | None


def _phase_ok(g: GameRow, phase: str | None) -> bool:
    """A preseason title only ever means a preseason game; any other title never does."""
    return (g.season_type == "PRE") == (phase == "pre")


def resolve_game(games: list[GameRow], gsis_id: str, season: int | None, week: int | None,
                 rnd: str | None = None, phase: str | None = None) -> GameRow | None:
    """The one played game a weekly title can mean, or None. Needs the season (a year in the title; never defaulted)
    and a week or a postseason round. The player's own games carry his team that day (a trade moves it; a bye has no
    row). A postseason game is played in January of the next calendar year: a title year that has no such game is read
    as the football season before it when the game's date is in that year. Two candidates → None (ambiguous). A
    preseason title (``phase`` 'pre') resolves only to a preseason game, never to the regular season's week 1."""
    if season is None or (week is None and rnd is None):
        return None
    mine = [g for g in games if g.gsis_id == gsis_id and _phase_ok(g, phase)]

    def pick(s: int) -> list[GameRow]:
        if rnd is not None:
            return [g for g in mine if g.season == s and g.game_type == rnd]
        return [g for g in mine if g.season == s and g.week == week]

    cand = pick(season)
    if not cand:
        cand = [g for g in pick(season - 1) if g.game_date is not None and g.game_date.year == season]
    return cand[0] if len(cand) == 1 else None


def resolve_by_opponent(games: list[GameRow], p: Proposal, title: str | None,
                        published_at: datetime | None) -> GameRow | None:
    """The game a title with no week means ("Josh Allen highlights vs Bengals"), or None: the current season's one game
    the player played against a team the title names by nickname, 0–14 days before the upload. Used only when the title
    gives neither a week nor a postseason round."""
    if (p.gsis_id is None or p.hint_week is not None or p.hint_round is not None or published_at is None
            or not games or p.hint_scope not in (None, "game")):
        return None
    named = team_mentions(title)
    if not named:
        return None
    cur = max(g.season for g in games)
    if p.hint_season is not None and p.hint_season != cur:
        return None
    up = published_at.astimezone(UTC).date()
    cand = [g for g in games if g.gsis_id == p.gsis_id and g.season == cur and team_code(g.opponent) in named
            and _phase_ok(g, p.hint_phase) and g.game_date is not None and g.game_date <= up <= g.game_date + timedelta(days=INFER_DAYS)]
    return cand[0] if len(cand) == 1 else None


def nfl_season(p: Proposal, published_at: datetime | None, latest: int | None) -> Proposal:
    """An NFL title's year read on the football calendar: a year with no NFL games yet (newer than ``latest``, the
    newest season in the schedule) on an upload dated January to July is the season before it ("Week 18 2027",
    "2027 Pro Bowl", posted in January 2027, are the 2026 season). Also records ``latest`` on the proposal, so
    ``auto_decision`` never approves a season the schedule does not have."""
    if p.gsis_id is None:
        return p
    p = replace(p, nfl_latest=latest)
    if (latest is not None and p.hint_season is not None and p.hint_season > latest and published_at is not None
            and published_at.astimezone(UTC).month <= 7 and p.hint_season - 1 <= latest):
        p = replace(p, hint_season=p.hint_season - 1)
    return p


def latest_nfl_season(p: Proposal) -> int:
    """The newest NFL season an approval may name: the schedule's, else the current football season by the date."""
    return p.nfl_latest if p.nfl_latest is not None else season_start(now().date()).year


def with_game(p: Proposal, g: GameRow | None) -> Proposal:
    """The proposal with the resolved game's hints (the season becomes the game's football season)."""
    if g is None:
        return p
    phase = {"POST": "post", "PRE": "pre"}.get(g.season_type, "regular")
    return replace(p, hint_season=g.season, hint_scope=p.hint_scope or "game", hint_week=g.week, hint_game_id=g.game_id,
                   hint_team=g.team, hint_opponent=g.opponent, hint_phase=phase, hint_game_date=g.game_date)


def opponent_conflict(p: Proposal, title: str | None) -> str | None:
    """Why the title's opponent contradicts the resolved game, or None. The opponent of a published game always comes
    from the schedule (the player's team that week), never from the title or the description; but a title that names
    another team (not the player's own that day) than the schedule's opponent is a wrong week or a wrong player, so the
    proposal is not approved automatically."""
    if p.hint_game_id is None:
        return None
    named = team_mentions(title) - {team_code(p.hint_team)}
    if not named or team_code(p.hint_opponent) in named:
        return None
    return (f"the title names {', '.join(sorted(named))}, the schedule says {team_code(p.hint_opponent)} "
            f"(game {p.hint_game_id})")


INFER_DAYS = 14   # a "Week N" title with no year names the current season only when uploaded this soon after that game


def infer_season(p: Proposal, published_at: datetime | None, games: list[GameRow]) -> int | None:
    """The season of an NFL "Week N" title that writes no year, or None. Only the current season (the newest one in the
    game index), only when the player played exactly one game that week and the upload came 0–14 days after it: a
    weekly cutup posted the same week. An archive re-uploaded years later ("Ja'Marr Chase Week 7") gets none."""
    if p.gsis_id is None or p.hint_season is not None or p.hint_week is None or published_at is None or not games:
        return None
    cur = max(g.season for g in games)
    up = published_at.astimezone(UTC).date()
    cand = [g for g in games if g.gsis_id == p.gsis_id and g.season == cur and g.week == p.hint_week
            and _phase_ok(g, p.hint_phase) and g.game_date is not None and g.game_date <= up <= g.game_date + timedelta(days=INFER_DAYS)]
    return cur if len(cand) == 1 else None


# ---------------------------------------------------------------------------------------------- auto-approval

@dataclass(frozen=True)
class AutoDecision:
    """What an automatic approval writes (the owner's default since 2026-12-18: no editor in the loop; a wrong match is
    rejected in film.inbox afterwards and stays rejected)."""
    season: int
    scope: str
    coverage: str
    reason: str
    game_id: str | None = None
    week: int | None = None
    team: str | None = None
    opponent: str | None = None
    phase: str | None = None
    game_date: date | None = None
    angle: str | None = None
    tags: tuple[str, ...] = ()


_REEL = re.compile(r"\b(season|highlights?)\b")


def auto_decision(p: Proposal, title: str | None) -> AutoDecision | None:
    """The approval a proposal gets without an editor, or None (it stays pending). Needs exactly one target named in
    the title (no same-name), film words (no skip), a season; the scope is the title's, else 'season' for a college
    reel titled "season"/"highlights", else 'multi_game'; the coverage is the title's, else 'other'. An NFL game title
    needs the one played game the week resolved to. Playability and the decision's owner are checked by the scan.
    Never: a title whose opponent contradicts the schedule; preseason footage with no preseason game in the schedule."""
    if p.hits != 1 or "same name as another" in (p.matched_on or "") or skip_reason(title) or p.hint_season is None:
        return None
    if p.conflict or (p.hint_phase == "pre" and p.hint_game_id is None):
        return None
    if p.gsis_id is not None and p.hint_game_id is None and p.hint_season > latest_nfl_season(p):
        return None                       # a season with no NFL games yet (a draft class's year, a typo): pending
    if p.gsis_id is None and p.hint_season > season_start(now().date()).year:
        return None                       # college: a draft class's year ("2027 NFL Draft prospect") is not a season played
    if p.gsis_id is None and (p.draft_only or (p.season_from == "upload" and p.clip_kind in (None, "unresolved"))):
        return None                       # college: no season played in the title and nothing on the schedule says one
    t = norm(title)
    scope = p.hint_scope or ("season" if p.gsis_id is None and _REEL.search(t) else "multi_game")
    coverage = p.hint_coverage or ("highlights" if re.search(r"\bhighlights?\b", t) else "other")
    reason = f"auto: {p.matched_on}"[:500]
    if p.gsis_id is None and p.hint_game_id is not None:      # DY-11: a college clip the schedule resolved
        return AutoDecision(p.hint_season, "game", coverage, reason, p.hint_game_id, p.hint_week, p.hint_team,
                            p.hint_opponent, p.hint_phase, p.hint_game_date, p.hint_angle, p.hint_tags)
    if p.gsis_id is not None and scope == "game":
        if p.hint_game_id is None or p.hint_week is None:
            return None
        return AutoDecision(p.hint_season, scope, coverage, reason, p.hint_game_id, p.hint_week, p.hint_team,
                            p.hint_opponent, p.hint_phase, p.hint_game_date, p.hint_angle, p.hint_tags)
    return AutoDecision(p.hint_season, scope, coverage, reason, phase=p.hint_phase if p.hint_phase == "pre" else None,
                        angle=p.hint_angle, tags=p.hint_tags)


def season_start(today: date) -> date:
    """1 August of the current football season (January to July belong to the season before)."""
    return date(today.year if today.month >= 8 else today.year - 1, 8, 1)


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
    "every_route": "Every route",
}                                      # 'other': the uploader claims nothing about the coverage, so no words
ANGLE_WORDS = {"all22": "All-22", "broadcast": "Broadcast", "endzone": "End zone"}
TAG_WORDS = {"qb_concepts": "QB passing concepts", "routes": "Routes", "breakdown": "Breakdown"}


def now() -> datetime:
    return datetime.now(UTC)


# ---------------------------------------------------------------------------------------------- DY-11: college clips
# docs/COLLEGE_FILM.md § 2. What a college upload is (the uploader's words, never a fact), which season it is from, and
# the one game of the athlete's schedule (prospects.game_log) it shows — or why none. Pure: the scan reads the schedule
# and writes the rows. Never by the player's name alone: the athlete comes from the proposal (his board key), the game
# from his own schedule rows and the opponent the title names.

CLIP_KINDS = ("season_reel", "partial_season", "player_game", "condensed_game", "unresolved")
GAME_KINDS = ("player_game", "condensed_game")
REMATCH_DAYS = 3          # a rematch is told apart by an upload this soon after one of the games
ET = "America/New_York"   # game dates are the local date in the East (prospects.college_game.game_date)
NO_SCHEDULE = "no schedule (prospects.game_log) yet"

_SEP = re.compile(r"[|•·–—:!?\[\]]+|\s-\s|\s/\s")
_VS = re.compile(r"\b(vs|v|versus|against)\b")
_AT = re.compile(r"\bat\b")
_CONDENSED = re.compile(r"\b(condensed( game)?|full game( replay| highlights| broadcast)?|full replay|game replay|"
                        r"full broadcast|entire game)\b")
_PARTIAL = re.compile(r"\b(season so far|so far this season|mid ?season|first half of (the )?((20\d\d|this) )?season|"
                      r"(through|thru) week ?\d{1,2}|first \d{1,2} games)\b")
_SEASON_REEL = re.compile(r"\b(season highlights?|full season|all season|season (cutup|film|tape|recap|reel)|"
                          r"((redshirt |true )?(freshman|sophomore|junior|senior)) (season|year)( highlights?)?)\b")
_HL = re.compile(r"\bhighlights?\b")
_ROUND_WORDS = re.compile(
    r"\b((big ten|big 10|b1g|sec|acc|big 12|pac 12|mac|mountain west|sun belt|aac|american|conference) championship|"
    r"national (title|championship)|championship game|title game|"
    r"(rose|sugar|orange|cotton|fiesta|peach|citrus|gator|alamo|holiday|music city|liberty|las vegas|pop tarts|"
    r"reliaquest|texas|sun|independence|armed forces|birmingham|duke s mayo|military|pinstripe|first responder|"
    r"cure|boca raton|new mexico|frisco|hawaii|camellia|gasparilla|guaranteed rate|famous idaho potato|"
    r"myrtle beach|new orleans|bahamas|salute to veterans|go bowling|68 ventures|lending tree) bowl|bowl game|bowl|"
    r"college football playoff|playoffs?|cfp|quarter ?finals?|semi ?finals?|first round)\b")


COLLEGE_YEARS = 7         # the longest a prospect's own seasons reach back (a redshirt, the 2020 year, an injury year)


def college_season(published_at: datetime | None) -> int | None:
    """The college season an upload date falls in: August to January that season, February to July the one before
    (the date in the East)."""
    if published_at is None:
        return None
    d = local_date(published_at)
    return d.year if d.month >= 8 else d.year - 1


def local_date(ts: datetime) -> date:
    from zoneinfo import ZoneInfo
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=UTC)
    return ts.astimezone(ZoneInfo(ET)).date()


@dataclass(frozen=True)
class Clip:
    """A college upload as its title words it."""
    kind: str                              # one of CLIP_KINDS (game kinds before resolution)
    season: int | None                     # the season played (never a draft class's year)
    season_from: str | None                # 'title' | 'upload' | None
    coverage: str | None                   # the uploader's claim ('highlights' for a reel), else None
    matchup: str | None                    # the title's "A vs B" words (normalised), where the opponent is named
    week: int | None = None
    rounds: tuple[str, ...] = ()           # postseason words: 'big ten championship', 'rose bowl', 'playoff', ...
    draft_year: int | None = None          # a draft class's year in the title (never the season)
    words: str = ""


def _segments(title: str) -> list[str]:
    raw = (title or "").replace("@", " at ")
    return [norm(x) for x in _SEP.split(raw) if norm(x)]


def _has(t: str, forms) -> bool:
    return any(_contains(t, f) for f in forms)


def classify(title: str | None, description: str | None = None, published_at: datetime | None = None,
             names: tuple[str, ...] | list[str] = ()) -> Clip:
    """What a college upload is, from its title (the description only sharpens the coverage claim). ``names`` are the
    player's normalised name forms (``name_forms``): they tell a player's cut ("Jeremiah Smith vs Michigan") from a
    team's ("Northwestern vs Ohio State ... | Jeremiah Smith BREAKS Big Ten Record").

    * condensed / full game / full replay → ``condensed_game``, whoever the title names;
    * season so far, midseason, first half of the season, through week N → ``partial_season``;
    * season highlights, full season, "<class> season", "<year> highlights" without an opponent → ``season_reel``;
    * an opponent (vs / v / @ / at) → ``player_game``, or ``condensed_game`` when the matchup is team against team (the
      player is not on either side), the title says highlights and claims no player coverage;
    * anything else → ``unresolved``.

    The season: the one year the title writes (a draft class's year never counts, nor one his college years cannot
    reach: more than ``COLLEGE_YEARS`` before the upload, or after it; two years → none), else the upload date on the
    college calendar (``college_season``)."""
    t = norm(title)
    years = playing_years(t)
    up = college_season(published_at)
    if up is not None:
        years = [y for y in years if up - COLLEGE_YEARS <= y <= up + 1]
    drafts = draft_years(t)
    if len(years) == 1:
        season, src = years[0], "title"
    elif not years and published_at is not None:
        season, src = college_season(published_at), "upload"
    else:
        season, src = None, None
    _, _, coverage = hints(title, description)
    claim = coverage not in (None, "highlights")
    week, _ = week_hint(title)
    rounds = tuple(dict.fromkeys(m.group(0) for m in _ROUND_WORDS.finditer(t)))
    matchup, left, right = None, "", ""
    for seg in _segments(title or ""):
        m = _VS.search(seg) or _AT.search(seg)
        if m and seg[m.end():].strip():
            matchup, left, right = seg, seg[:m.start()], seg[m.end():]
            break
    words: list[str] = []
    if _CONDENSED.search(t):
        kind = "condensed_game"
        words.append("condensed / full game words")
    elif _PARTIAL.search(t):
        kind = "partial_season"
        words.append("part of a season")
    elif _SEASON_REEL.search(t):
        kind = "season_reel"
        words.append("season words")
    elif matchup is not None:
        team_side = bool(names) and not _has(left, names) and not _has(right, names)
        if team_side and _HL.search(t) and not claim:
            kind = "condensed_game"
            words.append("a team's matchup with highlights")
        else:
            kind = "player_game"
            words.append("one matchup")
    elif years and _HL.search(t):
        kind = "season_reel"
        words.append("a year's highlights")
    else:
        kind = "unresolved"
        words.append("no season, game or opponent words")
    if kind == "season_reel":
        coverage = "highlights"
    elif kind == "condensed_game":
        coverage = "highlights" if _HL.search(t) else "other"
    if drafts:
        words.append(f"draft class {min(drafts)} is not the season")
    if len(years) > 1:
        words.append("several years")
    return Clip(kind, season, src, coverage, matchup, week, rounds, min(drafts) if drafts else None, "; ".join(words))


# ---- schools: the key and the forms a title writes them in

def normalize_school(name: str | None) -> str:
    """A school's key: lower case ASCII, apostrophes off, '&' → 'and', a leading 'St.' → 'saint', any other 'St' →
    'state', a qualifier in parentheses kept ('Miami (OH)' → 'miami (oh)', 'Hawai'i' → 'hawaii'). The one copy:
    ``league_lab.college_games.normalize_school`` uses it (and adds mascot stripping by the schedule's schools)."""
    s = unicodedata.normalize("NFKD", str(name or "")).encode("ascii", "ignore").decode().lower().replace("&", " and ")
    s = re.sub(r"[’‘'ʻ`]", "", s)
    s = re.sub(r"^st\.?\s+", "saint ", s)
    s = re.sub(r"\bst\b\.?", "state", s)
    s = re.sub(r"[^a-z0-9()]+", " ", s)
    s = re.sub(r"\(\s*", "(", re.sub(r"\s*\)", ")", s))
    s = re.sub(r"\s*\(", " (", s)
    return re.sub(r"\s+", " ", s).strip()


def _flat(text: str | None) -> str:
    """Title words for school matching: like ``norm`` but apostrophes are dropped (Hawai'i → hawaii) and '&' is 'and'."""
    s = unicodedata.normalize("NFKD", str(text or "")).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"[’‘'`´.]", "", s).replace("&", " and ")
    return " ".join(re.sub(r"[^a-z0-9]+", " ", s).split())


# other ways a title writes a school (keys are normalize_school's); a nickname only when it names one school
SCHOOL_ALIASES: dict[str, tuple[str, ...]] = {
    "miami": ("miami fl", "miami florida", "miami hurricanes", "hurricanes", "the u"),
    "miami (oh)": ("miami", "miami ohio", "miami of ohio", "miami redhawks", "redhawks"),
    "ole miss": ("mississippi", "ole miss rebels"),
    "mississippi state": ("miss state", "miss st"),
    "usc": ("southern california", "southern cal", "usc trojans"),
    "ucf": ("central florida", "ucf knights"),
    "lsu": ("louisiana state", "lsu tigers"),
    "tcu": ("texas christian", "horned frogs"),
    "smu": ("southern methodist", "smu mustangs"),
    "byu": ("brigham young",),
    "unlv": ("nevada las vegas",),
    "uconn": ("connecticut",),
    "umass": ("massachusetts",),
    "pittsburgh": ("pitt", "pitt panthers"),
    "nc state": ("north carolina state", "wolfpack"),
    "north carolina": ("unc", "tar heels"),
    "texas a and m": ("texas am", "tamu"),
    "app state": ("appalachian state", "appalachian st"),
    "florida international": ("fiu",),
    "florida atlantic": ("fau",),
    "utsa": ("ut san antonio", "texas san antonio"),
    "utep": ("ut el paso", "texas el paso"),
    "ul monroe": ("louisiana monroe", "ulm"),
    "louisiana": ("louisiana lafayette", "ul lafayette", "ragin cajuns"),
    "southern miss": ("southern mississippi",),
    "san jose state": ("san jose st",),
    "hawaii": ("hawaii rainbow warriors",),
    "penn state": ("psu", "nittany lions"),
    "ohio state": ("buckeyes",),
    "michigan": ("wolverines",),
    "michigan state": ("msu spartans",),
    "indiana": ("hoosiers",),
    "iowa": ("hawkeyes",),
    "iowa state": ("cyclones",),
    "wisconsin": ("badgers",),
    "minnesota": ("golden gophers", "gophers"),
    "illinois": ("fighting illini", "illini"),
    "purdue": ("boilermakers",),
    "nebraska": ("cornhuskers", "huskers"),
    "maryland": ("terrapins", "terps"),
    "rutgers": ("scarlet knights",),
    "oregon": ("oregon ducks",),
    "ucla": ("bruins",),
    "washington": ("uw huskies",),
    "washington state": ("wazzu", "wsu cougars"),
    "texas": ("longhorns",),
    "texas tech": ("red raiders",),
    "oklahoma": ("sooners",),
    "alabama": ("crimson tide", "bama"),
    "auburn": ("auburn tigers",),
    "georgia": ("uga",),
    "florida": ("florida gators", "gators"),
    "florida state": ("fsu", "seminoles"),
    "tennessee": ("volunteers", "vols"),
    "arkansas": ("razorbacks",),
    "south carolina": ("gamecocks",),
    "vanderbilt": ("commodores", "vandy"),
    "kansas": ("jayhawks",),
    "notre dame": ("fighting irish",),
    "georgia tech": ("yellow jackets",),
    "duke": ("blue devils",),
    "wake forest": ("demon deacons",),
    "virginia": ("cavaliers",),
    "virginia tech": ("hokies",),
    "arizona state": ("sun devils",),
    "utah": ("utes",),
    "clemson": ("clemson tigers",),
    "boston college": ("bc eagles",),
}
# words that make another school of the one before them ("Washington State", "Texas A&M", "Miami (OH)") or after them
# ("Central Michigan", "South Florida")
_AFTER = ("state", "st", "tech", "a and m", "am", "christian", "southern", "international", "atlantic", "oh", "ohio",
          "monroe", "lafayette", "el paso", "san antonio", "of ohio", "and jefferson", "baptist", "wesleyan")
_BEFORE = ("north", "south", "east", "west", "central", "northern", "southern", "eastern", "western", "new", "middle",
           "george", "kansas", "upper", "little")


def school_forms(school: str | None) -> tuple[str, ...]:
    """The words a title may write a school in, longest first: its name, 'State' ↔ 'St', its aliases."""
    key = normalize_school(school)
    if not key:
        return ()
    base = _flat(key)                       # parentheses off: 'miami (oh)' → 'miami oh'
    forms = {base, _flat(school)}
    for f in list(forms):
        if f.endswith(" state"):
            forms.add(f[: -len("state")] + "st")
    forms.update(_flat(a) for a in SCHOOL_ALIASES.get(key, ()))
    return tuple(sorted((f for f in forms if f), key=lambda f: (-len(f), f)))


def _spans(text: str, form: str) -> list[tuple[int, int]]:
    """Where a form stands in the text as whole words, not as part of another school's name."""
    out = []
    for m in re.finditer(rf"(?<![a-z0-9]){re.escape(form)}(?![a-z0-9])", text):
        after = text[m.end():].lstrip()
        before = text[:m.start()].rstrip()
        if any(after == w or after.startswith(w + " ") for w in _AFTER if not form.endswith(" " + w)):
            continue
        if any(before == w or before.endswith(" " + w) for w in _BEFORE if not form.startswith(w + " ")):
            continue
        out.append((m.start(), m.end()))
    return out


def schools_named(text: str, schools: list[str]) -> list[str]:
    """The schools of ``schools`` the (``_flat``) text names. A school written inside a longer school's name the text
    also names ('Miami' inside 'Miami OH') does not count."""
    found: dict[str, list[tuple[int, int]]] = {}
    for sc in dict.fromkeys(schools):
        sp = [x for f in school_forms(sc) for x in _spans(text, f)]
        if sp:
            found[sc] = sp
    out = []
    for sc, sp in found.items():
        inside = all(any(o != sc and a <= s and e <= b and (b - a) > (e - s) for o, osp in found.items() for a, b in osp)
                     for s, e in sp)
        if not inside:
            out.append(sc)
    return out


def _strip(text: str, forms) -> str:
    for f in sorted(set(forms), key=len, reverse=True):
        text = re.sub(rf"(?<![a-z0-9]){re.escape(f)}(?![a-z0-9])", " | ", text)
    return text


# ---- the athlete's schedule and the one game a clip shows

@dataclass(frozen=True)
class CollegeGame:
    """One row of prospects.game_log for the athlete: a game of a team he was on that season."""
    game_id: str
    season: int
    game_date: date | None
    week: int | None = None
    phase: str | None = None               # regular | post
    round_words: str | None = None         # 'Big Ten Championship', 'CFP Quarterfinal ... Cotton Bowl', ...
    school: str | None = None              # his school that day
    opponent: str | None = None            # the schedule's school
    opponent_id: str | None = None
    completed: bool | None = None


@dataclass(frozen=True)
class Resolution:
    game: CollegeGame | None
    reason: str


def _round_fits(g: CollegeGame, rounds: tuple[str, ...]) -> bool:
    rw = norm(g.round_words)
    for r in rounds:
        if r.endswith("championship") and "national" not in r and r != "championship game":
            if "championship" in rw and "national" not in rw:
                return True
        elif r.startswith("national") or r in ("title game", "championship game"):
            if "championship" in rw:
                return True
        elif r.endswith(" bowl") and r != "bowl game":
            if r in rw:
                return True
        elif r in ("bowl", "bowl game"):
            if "bowl" in rw or g.phase == "post":
                return True
        elif g.phase == "post" or any(w in rw for w in ("playoff", "cfp", "final", "round")):
            return True
    return False


def resolve_college_game(games: list[CollegeGame], clip: Clip, title: str | None, published_at: datetime | None,
                         names: tuple[str, ...] | list[str] = ()) -> Resolution:
    """The one game of the athlete's schedule a game clip shows, or none with the reason.

    The opponent: the schedule's opponents that season the title names (his own schools and his name taken out first;
    'Miami' is either Miami only when the schedule has one of them; 'Washington' never means 'Washington State').
    Exactly one opponent, one game → that game, if it was played by the upload date. The same opponent twice (a
    conference championship, a playoff rematch) → the one the title's round words (Big Ten Championship, Rose Bowl,
    playoff), its week, or the upload date (the only one played before it, or the only one at most
    ``REMATCH_DAYS`` before it) point at; nothing → unresolved. A title year with no such game is tried as the season
    before for its postseason (the "2026 Cotton Bowl" of the 2025 season)."""
    if clip.kind not in GAME_KINDS:
        return Resolution(None, f"not a game clip ({clip.kind})")
    if clip.season is None:
        return Resolution(None, "no season: " + (clip.words or "the title writes several years"))
    if not games:
        return Resolution(None, "no schedule rows for the athlete")
    text = _flat(title)
    own = {g.school for g in games if g.school}
    text = _strip(text, [f for sc in own for f in school_forms(sc)] + [_flat(n) for n in names])
    up = local_date(published_at) if published_at is not None else None

    def pool(season: int, post_only: bool) -> list[CollegeGame]:
        return [g for g in games if g.season == season
                and (not post_only or g.phase == "post" or (g.game_date is not None and g.game_date.year == season + 1))]

    tries = [(clip.season, False)]
    if clip.season_from == "title":
        tries.append((clip.season - 1, True))
    for season, post_only in tries:
        sched = pool(season, post_only)
        named = schools_named(text, [g.opponent for g in sched if g.opponent])
        if len(named) > 1:
            return Resolution(None, f"several opponents named: {', '.join(normalize_school(n) for n in named)} "
                                    f"(season {season})")
        if not named:
            continue
        opp = named[0]
        key = normalize_school(opp)
        cand = [g for g in sched if g.opponent == opp]
        school = normalize_school(cand[0].school)
        played = [g for g in cand if up is None or g.game_date is None or g.game_date <= up]
        if not played:
            return Resolution(None, f"uploaded {up} before the {key} game of {cand[0].game_date} (season {season})")
        if len(cand) == 1:
            g = cand[0]
            if clip.rounds and not _round_fits(g, clip.rounds) and g.phase != "post" and not g.round_words:
                return Resolution(None, f"the title says {clip.rounds[0]}, the {key} game of {g.game_date} is a "
                                        f"regular-season game")
            via = "" if season == clip.season else f" (the {clip.season} title year is the {season} postseason)"
            return Resolution(g, f"unique: opponent {key}, season {season}, school {school}{via}")
        # a rematch: corroboration
        if len(played) == 1:
            g = played[0]
            return Resolution(g, f"rematch: {key}, the only one played by the upload ({g.game_date})")
        checks = []
        if clip.rounds:
            checks.append(("round " + clip.rounds[0], [g for g in played if _round_fits(g, clip.rounds)]))
        if clip.week is not None:
            checks.append((f"week {clip.week}", [g for g in played if g.week == clip.week and g.phase != "post"]))
        if up is not None:
            checks.append(("date", [g for g in played if g.game_date is not None
                                    and 0 <= (up - g.game_date).days <= REMATCH_DAYS]))
        for what, fit in checks:
            if len(fit) == 1:
                g = fit[0]
                return Resolution(g, f"rematch: {what} {g.game_date}" if what == "date" else
                                  f"rematch: {key}, {what} ({g.game_date})")
        return Resolution(None, f"rematch: {len(played)} {key} games in {season}, nothing in the title or the upload "
                                f"date tells them apart")
    shown = clip.matchup or "the title"
    return Resolution(None, f"no {clip.season} opponent of {', '.join(sorted({normalize_school(s) for s in own}))} "
                            f"in '{shown}'"[:300])


def apply_college(p: Proposal, clip: Clip, res: Resolution | None) -> Proposal:
    """The proposal with its classification and, when one game fits, that game's hints (the season becomes the game's;
    the opponent, week, phase, date and school are the schedule's, never the title's). ``res`` None: no schedule to
    resolve against yet (a game clip stays unresolved and is retried by the next scan)."""
    kind = clip.kind
    scope = {"season_reel": "season", "partial_season": "multi_game"}.get(kind, p.hint_scope)
    coverage = clip.coverage if kind in ("season_reel", "condensed_game") else (p.hint_coverage or clip.coverage)
    reason = None
    g = res.game if res is not None else None
    if kind in GAME_KINDS:
        reason = res.reason if res is not None else NO_SCHEDULE
        if g is None:
            kind = "unresolved"
    q = replace(p, clip_kind=kind, match_reason=(reason or clip.words)[:500], hint_season=clip.season,
                season_from=clip.season_from, hint_scope=scope, hint_coverage=coverage,
                draft_only=clip.draft_year is not None and clip.season_from != "title")
    if g is not None:
        q = replace(q, hint_season=g.season, hint_scope="game", hint_week=g.week, hint_game_id=g.game_id,
                    hint_team=g.school, hint_opponent=g.opponent, hint_phase=g.phase if g.phase in ("regular", "post")
                    else None, hint_game_date=g.game_date, season_from="schedule", draft_only=False)
    return q
