"""DY-5 (Iteration 39) — the dynasty rookie board: FantasyPros's rookie expert-consensus ranks as DynastyProcess
publishes them (``files/db_fpecr_latest.csv``, the rows with ``ecr_type = drk``, the /nfl/rankings/rookies.php page),
read like the values file (``dynasty_values``): downloaded once a day into the cache directory, identity through the
FantasyPros id in the id table, never a name. The terms in docs/DYNASTY_TERMS.md; the source's GPL-3.0 licence.

**Which class.** The page carries no year. It flips to the next class between late January and early February
(2023–2026 in the history file: the last January scrape of 2025 was already the 2025 class, the others flipped in the
first week of February). Before the NFL draft every prospect is a free agent on the page (``team = FA``); after it
they have teams. So: more than half the rows FA → a **pre-draft** board for the scrape year's class; otherwise a
**post-draft** board — the scrape year's class from May on, the year before in January–April (a January board with
teams is last year's rookies, still shown until FantasyPros flips).

Nothing here is a projection of ours: every rank is the source's, named with its date on every answer. A rookie the
id table does not know (a prospect before the draft, usually) is shown by name with no link and no owner.
"""

from __future__ import annotations

import csv
import logging
import os
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Iterable, Mapping
from dataclasses import asdict, dataclass, field
from pathlib import Path

from . import player_ids as PI
from .player_ids import cache_dir

log = logging.getLogger(__name__)

CSV_URL = "https://raw.githubusercontent.com/dynastyprocess/data/master/files/db_fpecr_latest.csv"
CSV_ENV = "LEAGUE_LAB_ROOKIE_BOARD_CSV"
FILE = "dp_fpecr_latest.csv"
MAX_AGE_S = 24 * 3600
RETRY_S = 600
ECR_TYPE = "drk"
POSITIONS = ("QB", "RB", "WR", "TE")
PRE_DRAFT_FA_SHARE = 0.5
SOURCE = {"name": "DynastyProcess", "url": "https://github.com/DynastyProcess/data",
          "file": "files/db_fpecr_latest.csv", "page": "FantasyPros dynasty rookie rankings (/nfl/rankings/rookies.php)",
          "derived_from": "FantasyPros rookie expert consensus ranks", "licence": "GPL-3.0"}
_NA = {"", "NA", "None", "none", "nan", "NaN", "NULL", "null"}


def _num(v: str | None) -> float | None:
    if v is None or str(v).strip() in _NA:
        return None
    try:
        return float(v)
    except ValueError:
        return None


def _int(v: str | None) -> int | None:
    f = _num(v)
    return int(round(f)) if f is not None else None


def _str(v: str | None) -> str | None:
    s = (v or "").strip()
    return None if s in _NA else s


@dataclass
class Rookie:
    fp_id: str
    name: str
    position: str
    team: str | None                  # None before the draft (the page says FA)
    ecr: float | None                 # the consensus rank (the average of the experts' ranks)
    sd: float | None
    best: int | None
    worst: int | None
    rank_delta: float | None          # the move since the last scrape, as the source gives it
    owned_avg: float | None           # per cent rostered across the hosts the page reports
    scrape_date: str | None
    sleeper_id: str | None = None
    gsis_id: str | None = None
    mfl_id: str | None = None
    espn_id: str | None = None
    yahoo_id: str | None = None
    mapped: bool = False
    rank: int = 0                      # 1-based, by ecr
    pos_rank: int = 0


@dataclass
class Board:
    path: Path | None = None
    loaded_at: float = 0.0
    mtime: float = 0.0
    rows: int = 0                      # rows of the file (every ranking type)
    scrape_date: str | None = None
    class_year: int | None = None
    stage: str | None = None           # pre_draft | post_draft
    fa_share: float | None = None
    rookies: list[Rookie] = field(default_factory=list)
    by_sleeper: dict[str, Rookie] = field(default_factory=dict)
    by_gsis: dict[str, Rookie] = field(default_factory=dict)

    def ranked(self, position: str | None = None) -> list[Rookie]:
        return [r for r in self.rookies if position is None or r.position == position]

    @property
    def unmapped(self) -> int:
        return sum(1 for r in self.rookies if not r.mapped)


# ---- availability in a league (the December 2026 audit, P0): ONE predicate, used by the route's counts and by the
# screen's filter alike. A rookie is **free** only when his Sleeper id is known and no roster holds it; a rookie whose
# Sleeper id is not known (not in the id table, or in it without one) is **identity_unresolved** — nobody checked a
# roster for him, so he is never "available"; when the league's rosters could not be read, or hold nobody yet, every
# row is **data_unavailable**. The four counts always sum to the class.
AVAILABILITY = ("free", "rostered", "identity_unresolved", "data_unavailable")
AVAILABILITY_WORDS = {
    "free": "free agent",
    "rostered": "rostered",
    "identity_unresolved": "not matched to a Sleeper player: ownership not checked",
    "data_unavailable": "this league's rosters are not readable",
}
UNRESOLVED_WORDS = {"not_in_id_table": "not in the id table yet", "no_sleeper_id": "in the id table without a Sleeper id"}
NO_ROSTERS_WORDS = {"no_rosters": "this league has no rosters to read",
                    "rosters_empty": "no roster in this league holds a player yet"}


def owner_map(rosters: Iterable[Mapping] | None) -> tuple[dict[str, int] | None, str | None]:
    """(Sleeper id → roster id, None) from a league's rosters; (None, why) when ownership cannot be known."""
    rosters = list(rosters or [])
    if not rosters:
        return None, "no_rosters"
    owner: dict[str, int] = {}
    for r in rosters:
        for p in r.get("players") or []:
            owner.setdefault(str(p), int(r["roster_id"]))
    if not owner:
        return None, "rosters_empty"
    return owner, None


def availability(r: Rookie, owner: Mapping[str, int] | None) -> tuple[str, str | None]:
    """(label, reason) — the one predicate. ``owner`` None: the league's rosters could not be read."""
    if owner is None:
        return "data_unavailable", None
    if not r.sleeper_id:
        return "identity_unresolved", ("no_sleeper_id" if r.mapped else "not_in_id_table")
    return ("rostered" if r.sleeper_id in owner else "free"), None


def availability_counts(labels: Iterable[str]) -> dict[str, int]:
    out = {k: 0 for k in AVAILABILITY}
    n = 0
    for lab in labels:
        out[lab] += 1
        n += 1
    out["total"] = n
    return out


# ---- a rookie in a league beyond "who has him" (the December 2026 audit, § 3): where he was drafted here, where he
# sits on the roster that has him, and how much his teams have actually started him. All of it is read from the
# league's own records (draft picks, rosters, weekly lineups) by Sleeper id; nothing is estimated.
def original_selections(drafts: Iterable[Mapping], picks: Mapping[str, Iterable[Mapping]], class_year: int | None) -> dict[str, dict]:
    """Sleeper id → his selection in this league's draft(s) of the class's season: {season, draft_id, round, pick_no,
    pick_in_round, label ("1.03"), roster_id}. Only completed drafts of ``class_year``; the first selection wins (a
    player is drafted once per league season). Keepers are selections too (``is_keeper`` kept)."""
    out: dict[str, dict] = {}
    for d in drafts:
        if not isinstance(d, Mapping) or str(d.get("status") or "") != "complete":
            continue
        try:
            season = int(d.get("season"))
        except (TypeError, ValueError):
            continue
        if class_year is None or season != class_year:
            continue
        did = str(d.get("draft_id") or "")
        teams = int((d.get("settings") or {}).get("teams") or 0)
        for p in picks.get(did, []) or []:
            sid = str(p.get("player_id") or "")
            try:
                rnd, no = int(p.get("round")), int(p.get("pick_no"))
            except (TypeError, ValueError):
                continue
            if not sid or sid in out:
                continue
            in_round = ((no - 1) % teams + 1) if teams else None
            rid = p.get("roster_id")
            out[sid] = {"season": season, "draft_id": did, "round": rnd, "pick_no": no, "pick_in_round": in_round,
                        "label": f"{rnd}.{in_round:02d}" if in_round else f"round {rnd}",
                        "roster_id": int(rid) if rid is not None else None, "is_keeper": bool(p.get("is_keeper"))}
    return out


ROSTER_SLOT_WORDS = {"starter": "in the starting lineup", "bench": "on the bench", "taxi": "on the taxi squad",
                     "reserve": "on injured reserve"}


def roster_slots(rosters: Iterable[Mapping]) -> dict[str, str]:
    """Sleeper id → where he sits on the roster that has him today: starter | taxi | reserve | bench."""
    out: dict[str, str] = {}
    for r in rosters or []:
        taxi, res = set(map(str, r.get("taxi") or [])), set(map(str, r.get("reserve") or []))
        starters = set(map(str, r.get("starters") or []))
        for p in map(str, r.get("players") or []):
            out.setdefault(p, "taxi" if p in taxi else "reserve" if p in res else "starter" if p in starters else "bench")
    return out


def lineup_usage(weeks: Mapping[int, Iterable[Mapping]], ids: Iterable[str]) -> tuple[dict[str, dict], int]:
    """(Sleeper id → {starts, started_points, weeks_rostered}, weeks with lineups) over the scored weeks' matchups.
    A week where no roster has a starter recorded is not a week with lineups (unknown, not "nobody started")."""
    want = set(ids)
    out = {i: {"starts": 0, "started_points": 0.0, "weeks_rostered": 0} for i in want}
    n = 0
    for _, entries in sorted(weeks.items()):
        entries = [e for e in entries or [] if isinstance(e, Mapping)]
        if not any(e.get("starters") for e in entries):
            continue
        n += 1
        for e in entries:
            starters = set(map(str, e.get("starters") or []))
            pts = e.get("players_points") or {}
            for p in set(map(str, e.get("players") or [])) & want:
                out[p]["weeks_rostered"] += 1
                if p in starters:
                    out[p]["starts"] += 1
                    out[p]["started_points"] = round(out[p]["started_points"] + float(pts.get(p) or 0.0), 2)
    return out, n


MIN_WEEKS_FOR_STAGE = 4
STAGE_RULE_WORDS = (f"From this league's own lineups: a contributor started in at least half of the scored weeks "
                    f"(with at least {MIN_WEEKS_FOR_STAGE} weeks of lineups), a spot starter in fewer, a development "
                    f"player in none.")


def development_stage(usage: Mapping | None, weeks: int) -> str | None:
    """contributor | spot_starter | development — or None when the lineups cannot support a label."""
    if usage is None or weeks < MIN_WEEKS_FOR_STAGE:
        return None
    if usage["starts"] * 2 >= weeks:
        return "contributor"
    return "spot_starter" if usage["starts"] else "development"


# ---- the class stays put when the feed rolls over: each read of the feed leaves the rookie rows of the class it
# carries in the cache directory (``rookie_board/<class>.csv``, the feed's own columns), so ``?class_year=`` can still
# answer for a class the feed has moved on from — labelled with the date it was last seen, never re-ranked.
ARCHIVE_DIR = "rookie_board"


def archive_path(class_year: int) -> Path:
    return cache_dir() / ARCHIVE_DIR / f"{int(class_year)}.csv"


def archived_classes() -> list[int]:
    d = cache_dir() / ARCHIVE_DIR
    return sorted(int(f.stem) for f in d.glob("*.csv") if f.stem.isdigit()) if d.is_dir() else []


def archive(b: Board) -> Path | None:
    """Keep the feed's rookie rows for the class ``b`` carries. Returns the file, or None (no class, no file, no disk)."""
    if b.path is None or b.class_year is None or not b.rookies:
        return None
    try:
        with b.path.open(newline="", encoding="utf-8") as fh:
            rd = csv.DictReader(fh)
            rows = [r for r in rd if (_str(r.get("ecr_type")) or "") == ECR_TYPE]
            cols = rd.fieldnames or []
        out = archive_path(b.class_year)
        out.parent.mkdir(parents=True, exist_ok=True)
        tmp = out.with_suffix(".tmp")
        with tmp.open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=cols, lineterminator="\n")
            w.writeheader()
            w.writerows(rows)
        tmp.replace(out)
        return out
    except OSError:
        return None


def board_for(class_year: int | None) -> tuple[Board, bool]:
    """(the board for the class asked, archived?) — the feed's when it carries that class (or none was asked); else the
    kept copy of that class; else an empty board (the caller says the class is not available)."""
    feed = table()
    if class_year is None or feed.class_year == class_year:
        return feed, False
    f = archive_path(class_year)
    if f.exists():
        try:
            b = read(f)
            if b.class_year != class_year:              # the kept rows say another class: never shown under this one
                b = Board(loaded_at=time.time())
            return b, True
        except (OSError, ValueError):
            pass
    return Board(loaded_at=time.time()), True


def class_of(scrape_date: str | None, fa_share: float | None) -> tuple[int | None, str | None]:
    """(class year, stage) from the module docstring's rule."""
    if not scrape_date or fa_share is None:
        return None, None
    try:
        year, month = int(scrape_date[:4]), int(scrape_date[5:7])
    except ValueError:
        return None, None
    if fa_share > PRE_DRAFT_FA_SHARE:
        return year, "pre_draft"
    return (year if month >= 5 else year - 1), "post_draft"


def read(path: str | Path, ids: PI.IdTable | None = None) -> Board:
    p = Path(path)
    ids = ids if ids is not None else PI.table()
    b = Board(path=p, loaded_at=time.time(), mtime=p.stat().st_mtime)
    with p.open(newline="", encoding="utf-8") as fh:
        for raw in csv.DictReader(fh):
            b.rows += 1
            if (_str(raw.get("ecr_type")) or "") != ECR_TYPE:
                continue
            pos = (_str(raw.get("pos")) or "").upper()
            if pos not in POSITIONS:
                continue
            date = _str(raw.get("scrape_date"))
            if date and (b.scrape_date is None or date > b.scrape_date):
                b.scrape_date = date
            team = _str(raw.get("team"))
            r = Rookie(_str(raw.get("id")) or "", _str(raw.get("player")) or "", pos, None if team in (None, "FA") else team,
                       _num(raw.get("ecr")), _num(raw.get("sd")), _int(raw.get("best")), _int(raw.get("worst")),
                       _num(raw.get("rank_delta")), _num(raw.get("player_owned_avg")), date)
            row = ids.row_by_fp(r.fp_id) if r.fp_id else None
            if row is not None:
                r.sleeper_id, r.gsis_id = row.get("sleeper_id"), row.get("gsis_id")
                r.mfl_id, r.espn_id, r.yahoo_id = row.get("mfl_id"), row.get("espn_id"), row.get("yahoo_id")
                r.mapped = bool(r.sleeper_id or r.gsis_id)
            b.rookies.append(r)
    b.rookies.sort(key=lambda r: (r.ecr if r.ecr is not None else 1e9, r.name))
    counts: dict[str, int] = {}
    for i, r in enumerate(b.rookies, 1):
        r.rank = i
        counts[r.position] = counts.get(r.position, 0) + 1
        r.pos_rank = counts[r.position]
        if r.mapped:
            if r.sleeper_id:
                b.by_sleeper.setdefault(r.sleeper_id, r)
            if r.gsis_id:
                b.by_gsis.setdefault(r.gsis_id, r)
    if b.rookies:
        b.fa_share = sum(1 for r in b.rookies if r.team is None) / len(b.rookies)
        b.class_year, b.stage = class_of(b.scrape_date, b.fa_share)
    if b.unmapped:
        log.info("rookie board: %d of %d rookies have no id in the table (shown by name, no link)", b.unmapped, len(b.rookies))
    return b


def path() -> Path:
    env = os.environ.get(CSV_ENV)
    return Path(env) if env else cache_dir() / FILE


def _download(url: str, timeout: float) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "league-lab/api (rookie board, once a day)"})
    with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 - fixed https host
        return r.read()


def download_if_stale(*, max_age_s: float = MAX_AGE_S, fetch: Callable[[str, float], bytes] | None = None,
                      wall: Callable[[], float] = time.time, timeout: float = 30.0) -> Path | None:
    """The local copy's path, downloading it first when missing or ``max_age_s`` old (the values file's rule)."""
    if os.environ.get(CSV_ENV):
        p = Path(os.environ[CSV_ENV])
        return p if p.exists() else None
    f = cache_dir() / FILE
    if f.exists() and wall() - f.stat().st_mtime < max_age_s:
        return f
    try:
        body = (fetch or _download)(CSV_URL, timeout)
        if not body or b"ecr_type" not in body[:2000]:
            raise ValueError("not the consensus file")
        f.parent.mkdir(parents=True, exist_ok=True)
        tmp = f.with_suffix(".tmp")
        tmp.write_bytes(body)
        tmp.replace(f)
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        pass
    return f if f.exists() else None


_lock = threading.Lock()
_board: Board | None = None


def table(*, refresh: bool = False) -> Board:
    """The process-wide board: loaded on first use, reloaded when the file changed or a day passed; no file → empty."""
    global _board
    with _lock:
        held = _board
        age = MAX_AGE_S if held is not None and held.path is not None else RETRY_S
        stale = held is None or refresh or (held.path is not None and held.path != path()) \
            or time.time() - held.loaded_at >= age              # an empty table is held RETRY_S, whatever path() says
        if not stale and held is not None and held.path is None:
            return held
        if not stale and held is not None and held.path is not None and held.path.exists() \
                and held.path.stat().st_mtime == held.mtime:
            return held
        p = download_if_stale()
        if p is None:
            _board = Board(loaded_at=time.time())
            return _board
        if held is not None and held.path == p and p.stat().st_mtime == held.mtime and not refresh:
            held.loaded_at = time.time()
            return held
        _board = read(p)
        archive(_board)
        return _board


def reset() -> None:
    global _board
    with _lock:
        _board = None


def rookie_dict(r: Rookie) -> dict:
    return asdict(r)
