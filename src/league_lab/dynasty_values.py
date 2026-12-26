"""Dynasty values from DynastyProcess (DY-3, Iteration 39; docs/DYNASTY.md § 3, the terms in docs/DYNASTY_TERMS.md).

Source: ``values.csv`` in the DynastyProcess data repository on GitHub raw (``CSV_URL``), rebuilt weekly from
FantasyPros' dynasty expert consensus ranks: one row per player (609 in December 2026) and one per draft pick (85),
columns ``player, pos, team, age, draft_year, ecr_1qb, ecr_2qb, ecr_pos, value_1qb, value_2qb, scrape_date, fp_id``.
A value is a number on a 0 … 10,000 scale that falls off steeply with the consensus rank (the site's own calculator);
``ecr`` is the consensus rank itself. ``_1qb`` is the one-quarterback flavour, ``_2qb`` the superflex / two-QB one.

* **Identity never goes through a name** (AGENTS.md rule 3): a player row carries FantasyPros's ``fp_id``, and the id
  table (``player_ids``, the same repository's ``db_playerids.csv``) carries ``fantasypros_id`` next to the Sleeper,
  gsis, MFL, ESPN and Yahoo ids — a value reaches a player through that pair of ids. A row whose ``fp_id`` the table
  does not know (3 of 609 in December 2026) is kept in ``unmapped`` and shown nowhere: unknown is not zero.
* **Where it is read from**: ``LEAGUE_LAB_DYNASTY_VALUES_CSV=<file>`` when set (tests: ``api/tests/fixtures/ff/``), else
  ``LEAGUE_LAB_CACHE_DIR/dp_values.csv``, downloaded at most once a day (``download_if_stale``, the id table's rule:
  a failed download keeps the last copy). ``table()`` loads on first use and reloads when the file changes.
* **Flavours**: ``"1qb"`` and ``"sf"``. ``flavour_for(slots)`` picks a league's: two or more quarterback-capable
  slots (QB, SUPER_FLEX) → superflex. A screen says which one it shows and lets the reader switch.
* **Picks**: ``"2026 Pick 1.01"`` (season, round, slot), ``"2027 Early 1st"`` / ``Mid`` / ``Late`` (a third of a round)
  and ``"2028 1st"`` (the round as a whole); ``parse_pick`` reads the label, nothing else is inferred.
  The source keeps a class's slot prices all season, after every rookie draft is over: a pick stops being a pick when
  its season kicks off (``pick_season``, ``open_picks``), and no screen offers it as one after that.
* **Position rank** (``pos_ranks``): his place in the flavour's own order at his position, 1 … N. ``ecr_pos`` is the
  experts' AVERAGE rank ("2.2"), so two players round to the same place and nobody to the first: never a label.

Nothing here is League Lab's own number: every value and rank is the source's, and the answer names the source and
the day it was scraped (``SOURCE``, ``scrape_date``).
"""

from __future__ import annotations

import csv
import logging
import os
import re
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from . import clock
from . import player_ids as PI
from .sleeper_client import cache_dir
from .teams import spell

CSV_URL = "https://raw.githubusercontent.com/dynastyprocess/data/master/files/values.csv"
CSV_ENV = "LEAGUE_LAB_DYNASTY_VALUES_CSV"
FILE = "dp_values.csv"
MAX_AGE_S = 24 * 3600
RETRY_S = 600                 # no file (no copy, no network): try again in ten minutes, not on every request
FLAVOURS = ("1qb", "sf")
FLAVOUR_WORDS = {"1qb": "one quarterback", "sf": "superflex"}
POSITIONS = ("QB", "RB", "WR", "TE")
SOURCE = {"name": "DynastyProcess", "url": "https://github.com/DynastyProcess/data",
          "derived_from": "FantasyPros dynasty expert consensus ranks", "licence": "GPL-3.0 (the repository's LICENSE)"}
_NA = {"", "NA", "None", "none", "nan", "NaN", "NULL", "null"}
log = logging.getLogger("league_lab.dynasty_values")
_PICK = re.compile(r"^(?P<season>\d{4}) (?:Pick (?P<round>\d+)\.(?P<slot>\d+)|(?:(?P<tier>Early|Mid|Late) )?(?P<rnd>\d+)(?:st|nd|rd|th))$")


def _num(v: str | None) -> float | None:
    s = (v or "").strip()
    if s in _NA:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def _int(v: str | None) -> int | None:
    f = _num(v)
    return None if f is None else int(round(f))


def _str(v: str | None) -> str | None:
    s = (v or "").strip()
    return None if s in _NA else s


@dataclass
class Player:
    fp_id: str
    name: str
    position: str
    team: str | None
    age: float | None
    draft_year: int | None
    ecr_1qb: float | None
    ecr_sf: float | None
    ecr_pos: float | None
    value_1qb: int | None
    value_sf: int | None
    scrape_date: str | None
    sleeper_id: str | None = None
    gsis_id: str | None = None
    mfl_id: str | None = None
    espn_id: str | None = None
    yahoo_id: str | None = None

    def value(self, flavour: str) -> int | None:
        return self.value_sf if flavour == "sf" else self.value_1qb

    def ecr(self, flavour: str) -> float | None:
        return self.ecr_sf if flavour == "sf" else self.ecr_1qb


@dataclass
class Pick:
    label: str
    season: int
    round: int
    slot: int | None            # 1 … teams for "Pick 1.01"; None for a round or a third of one
    tier: str | None            # early / mid / late, else None
    ecr_1qb: float | None
    ecr_sf: float | None
    value_1qb: int | None
    value_sf: int | None
    scrape_date: str | None

    def value(self, flavour: str) -> int | None:
        return self.value_sf if flavour == "sf" else self.value_1qb

    def ecr(self, flavour: str) -> float | None:
        return self.ecr_sf if flavour == "sf" else self.ecr_1qb


def parse_pick(label: str) -> tuple[int, int, int | None, str | None] | None:
    """"2026 Pick 1.01" → (2026, 1, 1, None); "2027 Early 1st" → (2027, 1, None, "early"); "2028 1st" → (2028, 1, None,
    None); anything else None."""
    m = _PICK.match((label or "").strip())
    if not m:
        return None
    season = int(m.group("season"))
    if m.group("round"):
        return season, int(m.group("round")), int(m.group("slot")), None
    return season, int(m.group("rnd")), None, (m.group("tier") or "").lower() or None


def flavour_for(slots: list[str] | tuple[str, ...] | None) -> str:
    """A league's flavour from its slots: two or more quarterback-capable slots (QB, SUPER_FLEX) → superflex."""
    n = sum(1 for s in (slots or []) if str(s).upper() in ("QB", "SUPER_FLEX"))
    return "sf" if n >= 2 else "1qb"


def kickoff_day(season: int) -> date:
    """The season's first game day as the league schedules it: the Thursday after Labor Day (September's first Monday)."""
    first = date(season, 9, 1)
    return first + timedelta(days=(7 - first.weekday()) % 7 + 3)


def pick_season(now: datetime | None = None) -> int:
    """The first season whose picks are still picks. A rookie draft is held between the NFL draft in April and the
    season's kickoff, so until kickoff day the year's own picks are open (a league that has not drafted yet needs their
    prices); from that day they are players."""
    d = (now or clock.now()).astimezone(UTC).date()
    return d.year if d < kickoff_day(d.year) else d.year + 1


@dataclass
class ValueTable:
    """The file in memory: players mapped to ids, the unmapped rows, the picks, the scrape date."""
    path: Path | None = None
    loaded_at: float = 0.0
    mtime: float = 0.0
    rows: int = 0
    scrape_date: str | None = None
    players: list[Player] = field(default_factory=list)       # mapped to at least one id, by value_1qb desc
    unmapped: list[Player] = field(default_factory=list)      # fp_id the id table does not know (shown nowhere)
    picks: list[Pick] = field(default_factory=list)
    by_sleeper: dict[str, Player] = field(default_factory=dict)
    by_gsis: dict[str, Player] = field(default_factory=dict)
    by_fp: dict[str, Player] = field(default_factory=dict)

    def ranked(self, flavour: str = "1qb", position: str | None = None) -> list[Player]:
        """The mapped players with a value in that flavour, best first (ties by consensus rank, then name)."""
        fl = flavour if flavour in FLAVOURS else "1qb"
        rows = [p for p in self.players if p.value(fl) is not None and (position is None or p.position == position)]
        rows.sort(key=lambda p: (-(p.value(fl) or 0), p.ecr(fl) if p.ecr(fl) is not None else 1e9, p.name))
        return rows

    def for_sleeper(self, sleeper_id: str | int | None) -> Player | None:
        return self.by_sleeper.get(str(sleeper_id or "").strip())

    def for_gsis(self, gsis_id: str | None) -> Player | None:
        return self.by_gsis.get(str(gsis_id or "").strip())

    def pos_ranks(self, flavour: str = "1qb") -> dict[str, int]:
        """``fp_id`` -> his place at his position in ``ranked(flavour)``: 1 … N, one player a place."""
        counts: dict[str, int] = {}
        out: dict[str, int] = {}
        for p in self.ranked(flavour):
            counts[p.position] = counts.get(p.position, 0) + 1
            out[p.fp_id] = counts[p.position]
        return out

    def open_picks(self, first_season: int | None = None) -> list[Pick]:
        """The picks not yet drafted: of ``first_season`` or later (``pick_season()`` when not given)."""
        first = pick_season() if first_season is None else first_season
        return [p for p in self.picks if p.season >= first]

    def picks_ranked(self, flavour: str = "1qb", first_season: int | None = None) -> list[Pick]:
        """The open picks with a value in that flavour, best first."""
        fl = flavour if flavour in FLAVOURS else "1qb"
        rows = [p for p in self.open_picks(first_season) if p.value(fl) is not None]
        rows.sort(key=lambda p: (-(p.value(fl) or 0), p.season, p.round, p.slot or 0))
        return rows

    def pick(self, season: int, round_: int, slot: int | None = None, tier: str | None = None) -> Pick | None:
        for p in self.picks:
            if p.season == season and p.round == round_ and p.slot == slot and p.tier == tier:
                return p
        return None


def read(path: str | Path, ids: PI.IdTable | None = None) -> ValueTable:
    """Parse the file; map each player row through the id table's ``fantasypros_id`` (``ids`` or the process table)."""
    p = Path(path)
    ids = ids if ids is not None else PI.table()
    t = ValueTable(path=p, loaded_at=time.time(), mtime=p.stat().st_mtime)
    with p.open(newline="", encoding="utf-8") as fh:
        for raw in csv.DictReader(fh):
            t.rows += 1
            pos = (_str(raw.get("pos")) or "").upper()
            label = _str(raw.get("player")) or ""
            date = _str(raw.get("scrape_date"))
            if date and (t.scrape_date is None or date > t.scrape_date):
                t.scrape_date = date
            if pos == "PICK":
                parsed = parse_pick(label)
                if parsed is None:
                    log.warning("dynasty values: pick label not understood, left out: %r", label)
                    continue
                season, rnd, slot, tier = parsed
                t.picks.append(Pick(label, season, rnd, slot, tier, _num(raw.get("ecr_1qb")), _num(raw.get("ecr_2qb")),
                                    _int(raw.get("value_1qb")), _int(raw.get("value_2qb")), date))
                continue
            if pos not in POSITIONS:
                continue
            fp = _str(raw.get("fp_id"))
            pl = Player(fp or "", label, pos, spell(_str(raw.get("team"))), _num(raw.get("age")), _int(raw.get("draft_year")),
                        _num(raw.get("ecr_1qb")), _num(raw.get("ecr_2qb")), _num(raw.get("ecr_pos")),
                        _int(raw.get("value_1qb")), _int(raw.get("value_2qb")), date)
            row = ids.row_by_fp(fp) if fp else None
            if row is None:
                t.unmapped.append(pl)
                continue
            pl.sleeper_id, pl.gsis_id = row.get("sleeper_id"), row.get("gsis_id")
            pl.mfl_id, pl.espn_id, pl.yahoo_id = row.get("mfl_id"), row.get("espn_id"), row.get("yahoo_id")
            if not (pl.sleeper_id or pl.gsis_id):
                t.unmapped.append(pl)               # a row in the table with neither id reaches no player of ours
                continue
            t.players.append(pl)
            t.by_fp[pl.fp_id] = pl
            if pl.sleeper_id:
                t.by_sleeper.setdefault(pl.sleeper_id, pl)
            if pl.gsis_id:
                t.by_gsis.setdefault(pl.gsis_id, pl)
    t.players.sort(key=lambda x: (-(x.value_1qb or 0), x.name))
    if t.unmapped:
        log.info("dynasty values: %d of %d player rows have no id in the table (shown nowhere): %s", len(t.unmapped),
                 len(t.unmapped) + len(t.players), ", ".join(x.name for x in t.unmapped[:10]))
    return t


def path() -> Path:
    env = os.environ.get(CSV_ENV)
    return Path(env) if env else cache_dir() / FILE


def _download(url: str, timeout: float) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "league-lab/api (dynasty values, once a day)"})
    with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 - fixed https host
        return r.read()


def download_if_stale(*, max_age_s: float = MAX_AGE_S, fetch: Callable[[str, float], bytes] | None = None,
                      wall: Callable[[], float] = time.time, timeout: float = 20.0) -> Path | None:
    """The local copy's path, downloading it first when missing or ``max_age_s`` old (the id table's rule). With
    ``LEAGUE_LAB_DYNASTY_VALUES_CSV`` set, that file is the table, never downloaded over. A failed download keeps the
    last copy (None when there is none)."""
    if os.environ.get(CSV_ENV):
        p = Path(os.environ[CSV_ENV])
        return p if p.exists() else None
    f = cache_dir() / FILE
    if f.exists() and wall() - f.stat().st_mtime < max_age_s:
        return f
    try:
        body = (fetch or _download)(CSV_URL, timeout)
        if not body or b"value_1qb" not in body[:2000]:
            raise ValueError("not the values file")
        f.parent.mkdir(parents=True, exist_ok=True)
        tmp = f.with_suffix(".tmp")
        tmp.write_bytes(body)
        tmp.replace(f)
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        pass                                            # keep the last copy
    return f if f.exists() else None


_lock = threading.Lock()
_table: ValueTable | None = None


def table(*, refresh: bool = False) -> ValueTable:
    """The process-wide table: loaded on first use, reloaded when the file changed or a day passed (the id table it
    maps through refreshes on the same clock). No file: an empty table (every lookup None; a screen says so)."""
    global _table
    with _lock:
        held = _table
        age = MAX_AGE_S if held is not None and held.path is not None else RETRY_S
        stale = held is None or refresh or (held.path is not None and held.path != path()) \
            or time.time() - held.loaded_at >= age              # an empty table is held RETRY_S, whatever path() says
        if not stale and held is not None and held.path is None:
            return held                                  # the empty table, held until RETRY_S passes
        if not stale and held is not None and held.path is not None and held.path.exists() \
                and held.path.stat().st_mtime == held.mtime:
            return held
        p = download_if_stale()
        if p is None:
            _table = ValueTable(loaded_at=time.time())
            return _table
        if held is not None and held.path == p and p.stat().st_mtime == held.mtime and not refresh:
            held.loaded_at = time.time()
            return held
        _table = read(p)
        return _table


def reset() -> None:
    """Forget the table (tests)."""
    global _table
    with _lock:
        _table = None


def player_dict(p: Player, flavour: str) -> dict:
    """A player's row for an answer: the ids, both flavours' numbers and the one asked for as ``value`` / ``ecr``."""
    d = asdict(p)
    d["value"], d["ecr"], d["flavour"] = p.value(flavour), p.ecr(flavour), flavour
    return d


def pick_dict(p: Pick, flavour: str) -> dict:
    d = asdict(p)
    d["value"], d["ecr"], d["flavour"] = p.value(flavour), p.ecr(flavour), flavour
    return d
