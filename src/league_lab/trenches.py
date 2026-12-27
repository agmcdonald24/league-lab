"""In the Trenches (TR-1, method ``tr1.0``): who will block and who will defend each run game, against who has been doing
it. docs/TRENCHES.md is the contract (definitions, status precedence, the JSON).

``build(query, season, week, now, feed)`` computes a whole week in memory: one slate row and one detail per game and
offense, from the same frames, so the two answers can never disagree. ``query(sql, params) -> DataFrame`` is the API's
cached reader or the CLI's connection. ``record`` keeps each game's last build before its kickoff
(``ops.trench_snapshots``) and the availability revisions behind it (``ops.trench_status_log``).

Everything a game reads is from before its kickoff: games of earlier weeks only, the newest depth chart published before
it (mart_trench_chart), the week's own report and roster rows. **Research only**: this module writes no projection, no
start / sit call and no rank, and nothing that does reads it.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from itertools import permutations
from typing import Any

import pandas as pd

from . import clock
from .ros_games import game_over
from .teams import OFF_ROSTER, spell, team_label

METHOD = "tr1.0"
SEASON_START = 2025          # dbt var trench_seasons_start: the first season with dated depth charts
SLOTS = ("LT", "LG", "C", "RG", "RT")
LINE_GAMES = 4
RUN_GAMES = 6
FRONT_COVERAGE_MIN = 0.90
SPLIT_MIN_GAMES = 2
REPORT_WINDOW = timedelta(hours=48)     # designations are due about two days out; before that a report is practice only
STALE_AFTER = timedelta(hours=30)       # the nightly runs once a day; older than that, a run was missed
FEED_WINDOW = timedelta(days=6)         # an ESPN entry belongs to this game week when dated at most this long before kickoff
FEED_QUESTION_WINDOW = timedelta(hours=60)
NOTABLE_SHARE = 0.10                    # a lineman's share of his group's snaps from which his absence is a listed change
WORDS = ("Research only: this view reads depth charts, snap counts and reports, and moves no projection, "
         "start or sit call, or rank.")
MARTS = ("mart_trench_game", "mart_trench_player_game", "mart_trench_chart", "mart_trench_player_week")

GAMES_SQL = "select * from analytics.mart_trench_game where season = %s and week <= %s"
PLAYERS_SQL = """select season, week, game_id, team, gsis_id, player_name, snap_position, roster_position,
                        depth_chart_position, unit, offense_snaps, defense_snaps, rushes, rz_rushes
                 from analytics.mart_trench_player_game where season = %s and week < %s"""
CHART_SQL = """select week, game_id, team, player_key, player_name, espn_id, chart_at, slots, base
               from analytics.mart_trench_chart where season = %s and week <= %s"""
WEEK_SQL = """select gsis_id, player_name, espn_id, headshot_url, position, depth_chart_position, roster_team, roster_week,
                     roster_status, roster_status_detail, on_newest_file, on_report, report_team, report_status,
                     practice_status, injury
              from analytics.mart_trench_player_week where season = %s and week = %s"""


# ------------------------------------------------------------------------------------------------------- small helpers
def _none(v: Any) -> Any:
    try:
        return None if v is None or pd.isna(v) else v
    except (TypeError, ValueError):
        return v


def _int(v: Any) -> int | None:
    v = _none(v)
    return None if v is None else int(v)


def _utc(v: Any) -> pd.Timestamp | None:
    v = _none(v)
    if v is None:
        return None
    t = pd.Timestamp(v)
    return t.tz_localize("UTC") if t.tzinfo is None else t.tz_convert("UTC")


def _iso(v: Any) -> str | None:
    t = _utc(v)
    return None if t is None else t.isoformat()


def pct(num: Any, den: Any) -> float | None:
    """0-100, one decimal; None without a denominator (never a synthetic zero)."""
    n, d = _int(num), _int(den)
    return None if n is None or not d else round(100 * n / d, 1)


def _names(xs: Iterable[str]) -> str:
    xs = list(xs)
    return xs[0] if len(xs) == 1 else f"{', '.join(xs[:-1])} and {xs[-1]}" if xs else ""


def _s(n: int, one: str, many: str | None = None) -> str:
    return f"{n} {one if n == 1 else many or one + 's'}"


def listings(slots: Any) -> dict[str, int]:
    """``"LT:1|RT:2"`` -> {"LT": 1, "RT": 2}."""
    out: dict[str, int] = {}
    for part in str(slots or "").split("|"):
        pos, _, rank = part.partition(":")
        if pos and rank.isdigit():
            out[pos] = min(int(rank), out.get(pos, 99))
    return out


# ------------------------------------------------------------------------------------------------------- the line
def assign_slots(players: list[str], listed: Mapping[str, Mapping[str, int]]) -> dict[str, str] | None:
    """Five players onto the five slots each is listed at, by the lowest sum of listed ranks. None unless all five fit
    in exactly one best way: a slot is never guessed."""
    if len(players) != 5 or len(set(players)) != 5:
        return None
    best: list[tuple[int, tuple[str, ...]]] = []
    for order in permutations(players):
        ranks = [listed.get(p, {}).get(s) for p, s in zip(order, SLOTS, strict=True)]
        if any(r is None for r in ranks):
            continue
        best.append((sum(ranks), order))        # type: ignore[arg-type]
    if not best:
        return None
    low = min(b[0] for b in best)
    top = [b[1] for b in best if b[0] == low]
    return dict(zip(SLOTS, top[0], strict=True)) if len(top) == 1 else None


def project_five(listed: Mapping[str, Mapping[str, int]], out: set[str]) -> dict[str, str | None]:
    """Per slot the first listed player who is not confirmed out, nobody twice. Lower listed ranks are seated first, so
    a man listed first at one spot is not taken from it to back up another."""
    picks: dict[str, str | None] = dict.fromkeys(SLOTS)
    cands = sorted((rank, SLOTS.index(s), s, p) for p, sl in listed.items() if p not in out
                   for s, rank in sl.items() if s in SLOTS)
    used: set[str] = set()
    for _rank, _i, s, p in cands:
        if picks[s] is None and p not in used:
            picks[s] = p
            used.add(p)
    return picks


def continuity(fives: list[list[str]], slots: list[dict[str, str] | None]) -> dict | None:
    """Consecutive games, newest first, led by the newest game's five. ``fives`` / ``slots`` are oldest first and cover
    the season; a game without snaps (an empty five) stops the count."""
    if not fives or len(fives[-1]) != 5:
        return None
    cur, n = set(fives[-1]), 0
    for f in reversed(fives):
        if set(f) != cur or len(f) != 5:
            break
        n += 1
    same = None
    if slots[-1]:
        same = 0
        for s in reversed(slots):
            if s != slots[-1]:
                break
            same += 1
    whole = n == len(fives)
    words = ("The last game's five linemen had not led the snaps together in the game before." if n == 1 and not whole
             else "One game so far this season." if n == 1
             else f"The same five led the line's snaps in {'all' if whole else 'the last'} {n} games"
                  f"{' this season' if whole else ''}.")
    return {"same_five_games": n, "at_least": whole, "same_slots_games": same, "words": words}


# ------------------------------------------------------------------------------------------------------- the front
def front_group(slots: Any, base: str | None) -> tuple[str | None, str | None]:
    """(group, listed position) of a listed defender: ``interior`` / ``edge_or_lb`` / ``edge`` / ``off``; (None, None)
    when he is listed at no front spot."""
    m = {k: v for k, v in listings(slots).items()}
    if not m:
        return None, None
    three = base == "3-4"
    kind = {"LDT": "interior", "RDT": "interior", "NT": "interior",
            "LDE": "interior" if three else "edge", "RDE": "interior" if three else "edge",
            "SLB": "edge_or_lb" if three else "off", "WLB": "edge_or_lb" if three else "off",
            "MLB": "off", "LILB": "off", "RILB": "off", "LCB": "off", "RCB": "off", "NB": "off", "FS": "off", "SS": "off"}
    pos = min((p for p in m if p in kind), key=lambda p: (m[p], p), default=None)
    return (None, None) if pos is None else (kind[pos], pos)


def classify(slots: Any, base: str | None, position: str | None, depth_position: str | None) -> tuple[str, str | None]:
    """One group per defender: ``interior`` / ``edge`` / ``off`` (off the ball or a defensive back) / ``unknown`` (a
    lineman or outside linebacker whose group the lists do not settle), and the position he is listed at."""
    g, pos = front_group(slots, base)
    if g == "edge_or_lb":
        return ("edge" if depth_position in ("OLB", "DE") else "off"), pos
    if g:
        return g, pos
    if depth_position in ("DT", "NT"):
        return "interior", depth_position
    if position == "DL" or depth_position in ("DE", "OLB"):
        return "unknown", depth_position or position
    return "off", depth_position or position


BUCKETS = ("out", "doubtful", "questionable", "unresolved", "available")


def bucket(av: Mapping) -> str:
    if av["confirmed_out"]:
        return "out"
    if av["code"] in ("doubtful", "questionable"):
        return av["code"]
    return "unresolved" if av["code"] in ("practice_squad", "pending") else "available"


def exposure(rows: list[dict], games: int, weeks: list[int]) -> dict:
    """``rows`` = [{snaps, availability}]: the group's snaps split into five disjoint counts over one denominator."""
    counts = dict.fromkeys(BUCKETS, 0)
    for r in rows:
        counts[bucket(r["availability"])] += int(r["snaps"])
    total = sum(counts.values())
    if not total:
        return {**empty_group("missing", "No snaps by players listed here in the window."), "games": games, "weeks": weeks}
    parts = [f"{counts[b]} of {total} snaps ({round(100 * counts[b] / total)}%) by players {w}"
             for b, w in (("out", "confirmed unavailable"), ("doubtful", "doubtful"), ("questionable", "questionable"),
                          ("unresolved", "not resolved yet")) if counts[b]]
    return {"status": "ready", "reason": None, "games": games, "weeks": weeks, "snaps": total, **counts,
            **{f"{b}_pct": pct(counts[b], total) for b in BUCKETS},
            "words": "; ".join(parts) + "." if parts else f"Nobody behind these {total} snaps is listed as out or in question."}


def empty_group(status: str, reason: str | None) -> dict:
    return {"status": status, "reason": reason, "games": None, "weeks": [], "snaps": None, **dict.fromkeys(BUCKETS),
            **{f"{b}_pct": None for b in BUCKETS}, "words": None}


# ------------------------------------------------------------------------------------------------------- availability
RESERVE_WORDS = {"R01": "Injured reserve", "R48": "Injured reserve", "R04": "PUP list", "R05": "Non-football injury list"}
CODES = {"out": ("Out", "out", True), "reserve": ("Reserve list", "out", True), "suspended": ("Suspended", "out", True),
         "inactive": ("Inactive", "out", True), "left_team": ("No longer with the team", "out", True),
         "doubtful": ("Doubtful", "q", False), "questionable": ("Questionable", "q", False),
         "practice_squad": ("Practice squad", "unknown", False), "active": ("Active", "ok", False),
         "not_listed": ("Not on the report", "ok", False), "pending": ("Report pending", "unknown", False)}
SEVERITY = {"out": 3, "reserve": 3, "suspended": 3, "inactive": 3, "left_team": 3, "doubtful": 2, "questionable": 1}
FEED_CODE = {"OUT": "out", "IR": "reserve", "PUP": "reserve", "NFI": "reserve", "SUS": "suspended", "DOUBTFUL": "doubtful",
             "QUESTIONABLE": "questionable", "ACTIVE": "active"}
FEED_LABEL = {"IR": "Injured reserve", "PUP": "PUP list", "NFI": "Non-football injury list"}


def availability(code: str, *, label: str | None = None, practice: str | None = None, injury: str | None = None,
                 source: str | None = None, as_of: Any = None) -> dict:
    lab, tone, gone = CODES[code]
    lab = label or lab
    inj = str(injury).strip().rstrip(".") if _none(injury) and str(injury).strip() else None
    if inj and inj.lower().startswith("not injury related"):
        inj = None                                          # rest or a personal matter: no injury to name
    words = lab + (f" ({inj.lower()})" if inj and code not in ("left_team", "practice_squad") else "")
    if practice and code in ("pending", "not_listed"):
        words += f" · practice: {'did not take part' if practice == 'DNP' else practice.lower()}"
    if source:
        words += f" · {source[0].lower() + source[1:] if not source.startswith('ESPN') else source}"
    return {"code": code, "label": lab, "tone": tone, "confirmed_out": gone, "practice": practice, "injury": inj,
            "source": source, "as_of": _iso(as_of), "words": words}


def feed_code(e: Mapping) -> str | None:
    """ESPN's entry as one of availability.espn_code's codes (the same reading of the feed)."""
    s, f = str(e.get("status") or "").strip().lower(), str(e.get("fantasy") or "").strip().upper()
    for k in ("PUP", "NFI", "SUS", "IR"):
        if f.startswith(k):
            return k
    if s.startswith("susp"):
        return "SUS"
    return {"injured reserve": "IR", "out": "OUT", "doubtful": "DOUBTFUL", "questionable": "QUESTIONABLE",
            "active": "ACTIVE", "day-to-day": "QUESTIONABLE"}.get(s)


def resolve_status(row: Mapping | None, team: str, week: int, report: Mapping, *, listed: bool = False, played: bool = False,
                   feed: Mapping | None = None, kickoff: Any = None, roster_at: Any = None) -> dict:
    """One player's availability for one game, in the contract's order: the inactive list (games played only), reserve
    lists and team membership, the official report, ESPN's dated entry, else what silence means.

    ``listed``: he is on this team's depth chart for the game (a chart newer than the roster file wins over it).
    ``report``: the team's report (``report_state``). A missed practice alone never is "Out"."""
    r = row or {}
    status, rteam = _none(r.get("roster_status")), _none(r.get("roster_team"))
    practice = injury = None
    mine = bool(_none(r.get("on_report"))) and _none(r.get("report_team")) in (None, team)
    if mine:
        practice, injury = _none(r.get("practice_status")), _none(r.get("injury"))
    official = str(r["report_status"]).lower() if mine and _none(r.get("report_status")) else None
    kw = {"practice": practice, "injury": injury}
    if rteam == team and status == "INA" and played and _int(r.get("roster_week")) == week and official not in ("out", "doubtful"):
        return availability("inactive", source="Game-day inactive list", as_of=roster_at, **kw)
    if rteam:
        gone = (rteam != team or status in OFF_ROSTER or status in ("TRD", "TRT") or _none(r.get("on_newest_file")) is False)
        if gone and not (listed and (rteam != team or status not in OFF_ROSTER)):
            to = f"Now with {team_label(rteam)}" if rteam != team and status not in OFF_ROSTER else None
            return availability("left_team", label=to, source="Weekly roster", as_of=roster_at)
        if rteam == team and status in ("RES", "PUP", "NFI", "NON", "EXE", "SUS"):
            detail = str(_none(r.get("roster_status_detail")) or "")
            code = "suspended" if status == "SUS" else "reserve"
            lab = {"PUP": "PUP list", "NFI": "Non-football injury list", "EXE": "Exempt list"}.get(status) or RESERVE_WORDS.get(detail)
            return availability(code, label=lab, source="Weekly roster", as_of=roster_at, **kw)
    base = availability(official, source="Official report", as_of=report.get("fetched_at"), **kw) if official else None

    live = None
    if feed and kickoff is not None:
        at, code = _utc(feed.get("date")), feed_code(feed)
        k = _utc(kickoff)
        fteam = spell(feed.get("team"))
        if code and at is not None and k - FEED_WINDOW <= at <= k and fteam in (None, team):
            c = FEED_CODE[code]
            have, new = SEVERITY.get(official or "", 0), SEVERITY.get(c, 0)
            fetched = _utc(report.get("fetched_at"))
            newer = fetched is None or at > fetched
            settled = report["status"] == "in" and not newer and at < k - FEED_QUESTION_WINDOW
            if (new > have and (new == 3 or not settled)) or (new < have and newer):
                live = availability(c, label=FEED_LABEL.get(code), practice=practice, injury=_none(feed.get("injury")) or injury,
                                    source="ESPN injury feed", as_of=at)
    if live:
        return live
    if base:
        return base
    if rteam == team and status == "DEV":
        return availability("practice_squad", source="Weekly roster", as_of=roster_at, **kw)
    if report["status"] in ("in", "stale"):
        return availability("not_listed", source="Official report", as_of=report.get("fetched_at"), **kw)
    return availability("pending", **kw)


def report_state(game: Mapping, now: pd.Timestamp) -> dict:
    """The team's official report for the game: in, practice only, pending or stale."""
    rows, des = _int(game.get("report_rows")) or 0, _int(game.get("report_designations")) or 0
    at, k = _utc(game.get("report_fetched_at")), _utc(game.get("kickoff_at"))
    upcoming = k is not None and now < k
    if not rows:
        return {"status": "pending", "fetched_at": None,
                "words": "The official report is not published yet." if upcoming else "No official report was loaded for this game."}
    if upcoming and at is not None and now - at > STALE_AFTER:
        return {"status": "stale", "fetched_at": _iso(at), "words": "The official report was last read more than a day ago."}
    if upcoming and not des and at is not None and at < k - REPORT_WINDOW:
        return {"status": "practice_only", "fetched_at": _iso(at),
                "words": "Practice reports only: the game designations are not out yet."}
    return {"status": "in", "fetched_at": _iso(at),
            "words": f"Official report in: {_s(des, 'player')} with a game designation." if des
            else "Official report in: no game designations."}


REPORT_ORDER = {"in": 0, "practice_only": 1, "stale": 2, "pending": 3}


# ------------------------------------------------------------------------------------------------------- the week
@dataclass
class Season:
    """One season's frames as plain Python, keyed for the build."""
    season: int
    week: int
    games: dict[str, list[dict]]                      # team -> its games, by week (weeks <= the target week)
    players: dict[tuple[str, str], list[dict]]        # (game_id, team) -> player rows (weeks before the target only)
    chart: dict[tuple[str, str], dict[str, dict]]     # (game_id, team) -> player_key -> chart row
    now_rows: dict[str, dict]                         # gsis_id -> his row of the target week
    feed: dict[str, dict] = field(default_factory=dict)   # espn_id -> ESPN's entry


def _records(df: pd.DataFrame) -> list[dict]:
    """Plain rows: missing is None, and a count that pandas widened to float is an integer again."""
    def one(v: Any) -> Any:
        v = _none(v)
        return int(v) if isinstance(v, float) and v.is_integer() else v
    return [{k: one(v) for k, v in r.items()} for r in df.to_dict("records")]


def load(query: Callable[..., pd.DataFrame], season: int, week: int, feed: Mapping | None = None) -> Season:
    games: dict[str, list[dict]] = defaultdict(list)
    for g in sorted(_records(query(GAMES_SQL, (season, week))), key=lambda r: r["week"]):
        games[g["team"]].append(g)
    players: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for p in _records(query(PLAYERS_SQL, (season, week))):
        players[(p["game_id"], p["team"])].append(p)
    chart: dict[tuple[str, str], dict[str, dict]] = defaultdict(dict)
    for c in _records(query(CHART_SQL, (season, week))):
        chart[(c["game_id"], c["team"])][c["player_key"]] = c
    rows = {r["gsis_id"]: r for r in _records(query(WEEK_SQL, (season, week)))}
    entries = {str(e["espn_id"]): e for e in ((feed or {}).get("entries") or []) if e.get("espn_id")}
    return Season(season, week, games, players, chart, rows, entries)


class Team:
    """One team going into one game: what it has done (completed games of earlier weeks) and who it has now."""

    def __init__(self, s: Season, game: dict, now: pd.Timestamp) -> None:
        self.s, self.game, self.team, self.now = s, game, game["team"], now
        self.kickoff = _utc(game["kickoff_at"])
        self.past = [g for g in s.games[self.team] if g["week"] < game["week"] and g["is_final"]
                     and (self.kickoff is None or _utc(g["kickoff_at"]) < self.kickoff)]
        self.window = self.past[-LINE_GAMES:]
        self.chart = s.chart.get((game["game_id"], self.team), {})
        self.chart_at = next((c["chart_at"] for c in self.chart.values()), None)
        self.report = report_state(game, now)
        self._av: dict[str, dict] = {}

    # who is who
    def rows(self, g: dict) -> list[dict]:
        return self.s.players.get((g["game_id"], self.team), [])

    def name(self, key: str) -> str:
        r = self.s.now_rows.get(key) or {}
        if r.get("player_name"):
            return r["player_name"]
        for g in reversed(self.past):
            for p in self.rows(g):
                if p["gsis_id"] == key and p["player_name"]:
                    return p["player_name"]
        return (self.chart.get(key) or {}).get("player_name") or "Unknown player"

    def headshot(self, key: str) -> str | None:
        return (self.s.now_rows.get(key) or {}).get("headshot_url")

    def available(self, key: str) -> dict:
        if key not in self._av:
            row, c = self.s.now_rows.get(key), self.chart.get(key)
            espn = (row or {}).get("espn_id") or (c or {}).get("espn_id")
            self._av[key] = resolve_status(
                row, self.team, self.game["week"], self.report, listed=c is not None,
                played=self.kickoff is not None and self.now >= self.kickoff,
                feed=self.s.feed.get(str(espn)) if espn else None, kickoff=self.kickoff,
                roster_at=self.game.get("roster_fetched_at"))
        return self._av[key]

    def played_last(self, key: str) -> bool:
        if not self.past:
            return False
        return any(p["gsis_id"] == key and ((p["offense_snaps"] or 0) + (p["defense_snaps"] or 0) > 0 or p["rushes"] > 0)
                   for p in self.rows(self.past[-1]))

    # the line
    def five(self, g: dict) -> list[dict]:
        ol = [p for p in self.rows(g) if p["unit"] == "OL" and p["offense_snaps"]]
        return sorted(ol, key=lambda p: (-p["offense_snaps"], p["gsis_id"]))[:5]

    def line_listing(self, game_id: str) -> dict[str, dict[str, int]]:
        out = {}
        for k, c in self.s.chart.get((game_id, self.team), {}).items():
            m = {p: r for p, r in listings(c["slots"]).items() if p in SLOTS}
            if m:
                out[k] = m
        return out

    def line(self) -> dict:
        listing = self.line_listing(self.game["game_id"])
        out = {k for k in listing if self.available(k)["confirmed_out"]}
        picks = project_five(listing, out) if listing else {}
        chosen = {s: p for s, p in picks.items() if p}
        fives = [[p["gsis_id"] for p in self.five(g)] for g in self.past]
        seats = [assign_slots(f, self.line_listing(g["game_id"])) for f, g in zip(fives, self.past, strict=True)]
        last = fives[-1] if fives else []
        last_slot = {p: s for s, p in ((seats[-1] or {}) if seats else {}).items()}

        status, reason, words = "slots", None, "Projected from the newest depth chart, skipping anyone confirmed out."
        if len(chosen) == 5:
            projected = [(s, chosen[s]) for s in SLOTS]
        elif chosen:
            holes = _names(s for s in SLOTS if s not in chosen)
            status, reason = "names", f"The depth chart lists no available player at {holes}, so these are names without spots."
            projected = [(None, p) for p in chosen.values()]
        else:
            projected = [(None, p) for p in last if not self.available(p)["confirmed_out"]]
            status = "names" if projected else "missing"
            reason = ("No depth chart was published before this game; these are the last game's linemen still available."
                      if projected else "No depth chart and no snap counts before this game.")
            words = "From the last game's snap leaders."
        ids = {p for _, p in projected}

        def change(slot: str | None, p: str) -> tuple[str | None, str | None]:
            if not last:
                return None, None
            if p not in last:
                led = [g["week"] for g, f in zip(self.past, fives, strict=True) if p in f]
                if led:
                    return "returning", f"Not in the last game's five; last in it in Week {led[-1]}."
                return "new", "Not in the line's five in any game this season."
            if slot and last_slot.get(p) and last_slot[p] != slot:
                return "moved", f"Listed at {last_slot[p]} last game."
            return None, None

        proj = []
        for slot, p in projected:
            ch, cw = change(slot, p)
            proj.append({"slot": slot, "gsis_id": p, "player_name": self.name(p), "headshot_url": self.headshot(p),
                         "availability": self.available(p), "change": ch, "change_words": cw})

        history = []
        for g, seat in list(zip(self.past, seats, strict=True))[-LINE_GAMES:]:
            lead = self.five(g)
            by = {p: s for s, p in (seat or {}).items()}
            lead = sorted(lead, key=lambda p: SLOTS.index(by[p["gsis_id"]])) if seat else lead
            ch = self.s.chart.get((g["game_id"], self.team), {})
            history.append({"week": g["week"], "game_id": g["game_id"], "opponent": g["opponent"], "has_slots": seat is not None,
                            "chart_at": _iso(next((c["chart_at"] for c in ch.values()), None)), "team_snaps": g["offense_snaps"],
                            "players": [{"slot": by.get(p["gsis_id"]), "gsis_id": p["gsis_id"], "player_name": p["player_name"],
                                         "offense_snaps": p["offense_snaps"], "projected": p["gsis_id"] in ids} for p in lead]})

        opening = None
        if fives and len(fives[0]) == 5 and len(ids) == 5:
            kept = len(ids & set(fives[0]))
            w = self.past[0]["week"]
            opening = {"week": w, "retained": kept, "players": [self.name(p) for p in fives[0]],
                       "words": f"{kept} of the 5 Week {w} snap leaders are in the projected five."}

        totals: dict[str, int] = defaultdict(int)
        for g in self.window:
            for p in self.rows(g):
                if p["unit"] == "OL" and p["offense_snaps"]:
                    totals[p["gsis_id"]] += p["offense_snaps"]
        regulars = sorted(totals, key=lambda p: (-totals[p], p))[:5]
        window_slot = {}
        for _g, seat in list(zip(self.past, seats, strict=True))[-LINE_GAMES:]:
            window_slot.update({p: s for s, p in (seat or {}).items()})
        absent = []
        for p in dict.fromkeys([*last, *regulars]):
            av = self.available(p)
            if p in ids and av["tone"] != "q":
                continue
            flagged = av["confirmed_out"] or av["tone"] == "q"
            absent.append({"gsis_id": p, "player_name": self.name(p), "slot": last_slot.get(p) or window_slot.get(p),
                           "availability": av, "is_new": flagged and self.played_last(p), "in_last_five": p in last,
                           "words": av["words"] if flagged or av["code"] == "practice_squad"
                           else "Not first on the newest depth chart; nothing reported about him."})
        return {"status": status, "reason": reason, "projected": proj, "projected_words": words, "history": history,
                "continuity": continuity(fives, seats), "opening": opening, "absent": absent}

    # the front
    def group_of(self, key: str) -> tuple[str, str | None]:
        r = self.s.now_rows.get(key) or {}
        last = next((p for g in reversed(self.past) for p in self.rows(g) if p["gsis_id"] == key), {})
        position = r.get("position") or last.get("roster_position")
        depth = r.get("depth_chart_position") or last.get("depth_chart_position")
        for gid in [self.game["game_id"], *(g["game_id"] for g in reversed(self.past))]:
            c = self.s.chart.get((gid, self.team), {}).get(key)
            if c and front_group(c["slots"], c["base"])[0]:
                return classify(c["slots"], c["base"], position, depth)
        return classify(None, None, position or last.get("snap_position"), depth or last.get("snap_position"))

    def front(self) -> dict:
        weeks = [g["week"] for g in self.window if g["def_player_snaps"]]
        snaps: dict[str, int] = defaultdict(int)
        games: dict[str, int] = defaultdict(int)
        for g in self.window:
            for p in self.rows(g):
                if p["defense_snaps"]:
                    snaps[p["gsis_id"]] += p["defense_snaps"]
                    games[p["gsis_id"]] += 1
        if not weeks:
            why = "No completed game with defensive snaps this season yet."
            return {"status": "missing", "reason": why, "spots": [], "rotation": [], "coverage": None,
                    "groups": {g: empty_group("missing", why) for g in ("interior", "edge")}}
        group = {p: self.group_of(p) for p in snaps}
        known = sum(n for p, n in snaps.items() if group[p][0] in ("interior", "edge"))
        unknown = sum(n for p, n in snaps.items() if group[p][0] == "unknown")
        unknown += sum(g["def_player_snaps_unmapped"] or 0 for g in self.window)
        cover = pct(known, known + unknown)
        coverage = {"classified_snaps": known, "unclassified_snaps": unknown,
                    "words": f"{known} of {known + unknown} front snaps are by players a depth chart places on the line or edge."}
        ok = cover is not None and cover >= 100 * FRONT_COVERAGE_MIN
        why = None if ok else "Too many of this front's snaps belong to players no depth chart places, so no shares are shown."
        rotation, groups = [], {}
        for name in ("interior", "edge"):
            ids = sorted((p for p in snaps if group[p][0] == name), key=lambda p: (-snaps[p], p))
            total = sum(snaps[p] for p in ids)
            rows = [{"gsis_id": p, "player_name": self.name(p), "headshot_url": self.headshot(p), "group": name,
                     "listed": group[p][1], "snaps": snaps[p], "group_snaps": total, "share_pct": pct(snaps[p], total) if ok else None,
                     "games": games[p], "availability": self.available(p),
                     "is_new": self.available(p)["tone"] in ("out", "q") and self.played_last(p)} for p in ids]
            rotation += rows
            groups[name] = exposure(rows, len(weeks), weeks) if ok else {**empty_group("suppressed", why), "games": len(weeks), "weeks": weeks}
        return {"status": "ready" if ok else "suppressed", "reason": why, "spots": self.spots(rotation), "rotation": rotation,
                "groups": groups, "coverage": coverage}

    def spots(self, rotation: list[dict]) -> list[dict]:
        """The field row: each group's busiest (the listed front's count), plus anyone else with a fifth of his group's
        snaps who is out or in question, six at most."""
        base = next((c["base"] for c in self.chart.values() if c["base"]), None)
        need = {"interior": 3 if base == "3-4" else 2, "edge": 2}
        by = {g: [r for r in rotation if r["group"] == g] for g in need}
        pick = [r for g, n in need.items() for r in by[g][:n]]
        extra = [r for r in rotation if r not in pick and r["availability"]["tone"] in ("out", "q")
                 and r["snaps"] >= 0.2 * r["group_snaps"]]
        pick += sorted(extra, key=lambda r: -r["snaps"])[: 6 - len(pick)]
        return [r for r in rotation if r in pick]

    # the backs
    def backs(self) -> list[dict]:
        rushes = sum(g["rush_n"] or 0 for g in self.window) if self.window else None
        rz = sum(g["rz_rush_n"] or 0 for g in self.window) if self.window else None
        tsnaps = sum(g["offense_snaps"] or 0 for g in self.window) or None
        agg: dict[str, dict] = {}
        for g in self.window:
            for p in self.rows(g):
                if p["roster_position"] not in (None, "RB", "FB", "HB") or p["unit"] != "RB":
                    continue
                a = agg.setdefault(p["gsis_id"], {"carries": 0, "rz": 0, "snaps": None, "games": 0})
                a["carries"] += p["rushes"]
                a["rz"] += p["rz_rushes"]
                if p["offense_snaps"] is not None:
                    a["snaps"] = (a["snaps"] or 0) + p["offense_snaps"]
                a["games"] += int((p["offense_snaps"] or 0) > 0 or p["rushes"] > 0)
        rows = []
        season: dict[str, tuple[int, int]] = {}
        for g in self.past:
            for p in self.rows(g):
                if p["unit"] == "RB" and p["roster_position"] in (None, "RB", "FB", "HB") and p["rushes"]:
                    n, _ = season.get(p["gsis_id"], (0, 0))
                    season[p["gsis_id"]] = (n + p["rushes"], g["week"])
        listed = {k: listings(c["slots"]).get("RB") for k, c in self.chart.items() if "RB" in listings(c["slots"])}
        for p in {*agg, *season, *(k for k, rank in listed.items() if rank and rank <= 2)}:
            av = self.available(p)
            if av["code"] == "left_team":
                continue
            a = agg.get(p, {"carries": 0, "rz": 0, "snaps": None, "games": 0})
            back = a["carries"] == 0 and p in season and not av["confirmed_out"]
            fresh = p in listed and p not in season
            if not a["carries"] and not back and not fresh:
                continue
            note = (f"No carry in the last {len(self.window)} games; last had one in Week {season[p][1]}." if back
                    else "On the depth chart; no carry for this team this season." if fresh else None)
            rows.append({"gsis_id": p, "player_name": self.name(p), "headshot_url": self.headshot(p), "carries": a["carries"] if self.window else None,
                         "team_rushes": rushes, "carry_pct": pct(a["carries"], rushes), "rz_carries": a["rz"] if self.window else None,
                         "team_rz_rushes": rz, "offense_snaps": a["snaps"], "team_snaps": tsnaps, "snap_pct": pct(a["snaps"], tsnaps),
                         "games": a["games"], "team_games": len(self.window), "availability": av, "returning": back, "note": note})
        return sorted(rows, key=lambda r: (-(r["carries"] or 0), -(r["offense_snaps"] or 0), r["gsis_id"]))

    def back_ids(self) -> list[str]:
        """Every back on this team's depth chart or roster, work or not: what "My backs" is matched against."""
        chart = {k for k, c in self.chart.items() if {"RB", "FB"} & set(listings(c["slots"]))}
        roster = {k for k, r in self.s.now_rows.items() if r["roster_team"] == self.team and r["position"] == "RB"}
        return sorted(p for p in chart | roster if self.available(p)["code"] != "left_team")

    def splits(self, backs: list[dict]) -> dict | None:
        top = [b for b in backs if b["carries"]][:2]
        if len(top) < 2:
            return None
        ids = [b["gsis_id"] for b in top]
        side: dict[str, list[tuple[dict, dict[str, int]]]] = {"together": [], "apart": []}
        for g in self.past:
            here = {p["gsis_id"]: p["rushes"] for p in self.rows(g)
                    if p["gsis_id"] in ids and ((p["offense_snaps"] or 0) > 0 or p["rushes"] > 0)}
            if here and g["rush_n"] is not None:
                side["together" if len(here) == 2 else "apart"].append((g, here))

        def half(gs: list) -> dict:
            total = sum(g["rush_n"] for g, _ in gs) if gs else None
            return {"games": len(gs), "weeks": [g["week"] for g, _ in gs],
                    "rows": [{"gsis_id": b["gsis_id"], "player_name": b["player_name"],
                              "carries": sum(h.get(b["gsis_id"], 0) for _, h in gs) if gs else None, "team_rushes": total} for b in top]}
        a, b = len(side["together"]), len(side["apart"])
        ready = min(a, b) >= SPLIT_MIN_GAMES
        who = _names(x["player_name"] for x in top)
        words = (f"{who}: {_s(a, 'game')} together, {_s(b, 'game')} with only one of them, this season." if ready
                 else f"{who}: {_s(a, 'game')} together and {_s(b, 'game')} with only one of them. Too few on one side to compare.")
        return {"status": "ready" if ready else "thin", "words": words, "together": half(side["together"]), "apart": half(side["apart"])}

    # the run context
    def run(self, side: str) -> dict:
        return run_side(self.team, self.past[-RUN_GAMES:], side)


def run_side(team: str | None, games: list[dict], side: str) -> dict:
    pre = "" if side == "offense" else "def_"
    gs = [g for g in games if g[f"{pre}rush_n"] is not None]
    n = {k: sum(g[f"{pre}{k}"] or 0 for g in gs) if gs else None
         for k in ("rush_n", "rush_epa_n", "rush_success_n", "rush_yards_n", "rush_stuff_n")}
    return {"team": team, "games": len(gs), "weeks": sorted({g["week"] for g in gs}) if team else [], "attempts": n["rush_n"],
            "epa_known": n["rush_epa_n"], "success_n": n["rush_success_n"], "success_pct": pct(n["rush_success_n"], n["rush_epa_n"]),
            "yards_known": n["rush_yards_n"], "stuff_n": n["rush_stuff_n"], "stuff_pct": pct(n["rush_stuff_n"], n["rush_yards_n"])}


# ------------------------------------------------------------------------------------------------------- words
def _verb(av: Mapping) -> str:
    """"out (ankle)", "questionable (knee)", "on injured reserve", "now with NYJ"."""
    inj = f" ({av['injury'].lower()})" if av["injury"] else ""
    lab = av["label"]
    if av["code"] == "left_team":
        return lab[0].lower() + lab[1:]
    if av["code"] == "reserve":
        art = "" if lab == "Injured reserve" else "the "
        return f"on {art}{lab if lab[:3] == 'PUP' else lab.lower()}{inj}"
    return lab.lower() + inj


def changes(offense: str, defense: str, line: dict, front: dict) -> list[dict]:
    """Everything "Changes only" reads, the most telling first. ``is_new`` = since the team's last game."""
    out = []
    named = set()
    for a in line["absent"]:
        av = a["availability"]
        if av["tone"] not in ("out", "q"):
            continue
        named.add(a["gsis_id"])
        slot = f"{a['slot']} " if a["slot"] else ""
        since = "" if a["is_new"] else ", missed the last game too"
        out.append({"key": f"line:{a['gsis_id']}", "tone": av["tone"], "is_new": a["is_new"],
                    "words": f"{team_label(offense)} {slot}{a['player_name']} {_verb(av)}{since}"})
    for p in line["projected"]:
        if p["change"] in ("new", "returning"):
            slot = f" at {p['slot']}" if p["slot"] else ""
            how = "back in the projected five" if p["change"] == "returning" else "new to the projected five"
            out.append({"key": f"five:{p['gsis_id']}", "tone": "new", "is_new": True,
                        "words": f"{p['player_name']} {how}{slot} for {team_label(offense)}"})
        elif p["change"] == "moved":
            out.append({"key": f"moved:{p['gsis_id']}", "tone": "new", "is_new": True,
                        "words": f"{p['player_name']} moves to {p['slot']} on {team_label(offense)}'s depth chart"})
    for d in front["rotation"]:
        av = d["availability"]
        if av["tone"] not in ("out", "q") or d["snaps"] < NOTABLE_SHARE * d["group_snaps"]:
            continue
        share = f", {round(d['share_pct'])}% of the {d['group']} snaps" if d["share_pct"] is not None else ""
        since = "" if d["is_new"] else ", missed the last game too"
        out.append({"key": f"front:{d['gsis_id']}", "tone": av["tone"], "is_new": d["is_new"],
                    "words": f"{team_label(defense)} {d['listed'] or ''} {d['player_name']} {_verb(av)}{share}{since}".replace("  ", " ")})
    rank = {"out": 0, "new": 1, "q": 2}
    return sorted(out, key=lambda c: (not c["is_new"], rank[c["tone"]]))


def fact(ch: list[dict], line: dict, report: dict) -> dict:
    if ch and ch[0]["is_new"]:
        return {k: ch[0][k] for k in ("key", "words", "tone")}
    if line["status"] == "missing":
        return {"key": "missing", "words": line["reason"], "tone": "unknown"}
    c = line["continuity"]
    same = c and len(line["projected"]) == 5 and not any(p["change"] for p in line["projected"])
    if ch and not same:
        return {k: ch[0][k] for k in ("key", "words", "tone")}
    tail = "" if report["status"] == "in" else "; report pending" if report["status"] == "pending" else \
        "; practice reports only" if report["status"] == "practice_only" else "; report out of date"
    if same:
        n = c["same_five_games"]
        return {"key": "same", "tone": "same" if not tail else "unknown",
                "words": (f"Same projected five as the last {n} games" if n > 1 else "Same projected five as the last game") + tail}
    return {"key": "none", "words": "No earlier game to compare with" + tail, "tone": "unknown"}


def takeaway(offense: str, defense: str, line: dict, front: dict, reports: dict) -> list[dict]:
    """One to three short factual sentences: the line, the front, what is still open."""
    out = []
    o, d = team_label(offense), team_label(defense)
    proj, c = line["projected"], line["continuity"]
    new = [p for p in proj if p["change"] in ("new", "returning")]
    if line["status"] == "missing":
        out.append({"words": f"{o}: {line['reason'][0].lower() + line['reason'][1:]}", "tone": "unknown"})
    elif not c:
        out.append({"words": f"{o} has no completed game this season to compare its line with.", "tone": "unknown"})
    elif new:
        kept = len(proj) - len(new)
        gone = [a for a in line["absent"] if a["in_last_five"] and a["gsis_id"] not in {p["gsis_id"] for p in proj}]
        why = _names(a["player_name"] + (f" ({_verb(a['availability']).replace(' (', ', ').rstrip(')')})" if a["availability"]["tone"] == "out" else "") for a in gone)
        out.append({"words": f"{o}'s projected line keeps {kept} of the five who led the snaps last game. "
                             f"In: {_names(p['player_name'] for p in new)}." + (f" Out of it: {why}." if gone else ""), "tone": "new"})
    elif len(proj) < 5:
        out.append({"words": f"{o}: only {len(proj)} of the last game's five linemen are known to be available.", "tone": "unknown"})
    else:
        n = c["same_five_games"]
        out.append({"words": f"{o} projects the same five linemen who led the snaps in "
                             f"{f'each of its last {n} games' if n > 1 else 'its last game'}.", "tone": "same"})
    hit = [(g, x) for g, x in front["groups"].items() if x["status"] == "ready" and (x["out"] or x["doubtful"] or x["questionable"])]
    if front["status"] != "ready":
        out.append({"words": f"{d}: {front['reason'][0].lower() + front['reason'][1:]}", "tone": "unknown"})
    elif hit:
        g, x = max(hit, key=lambda t: (t[1]["out"], t[1]["doubtful"] + t[1]["questionable"]))
        q = x["doubtful"] + x["questionable"]
        more = f", and another {round(100 * q / x['snaps'])}% by players in question" if q and x["out"] else ""
        lead = (f"{round(x['out_pct'])}% of {d}'s recent {g} snaps were by players confirmed unavailable" if x["out"]
                else f"{round(100 * q / x['snaps'])}% of {d}'s recent {g} snaps were by players in question")
        out.append({"words": lead + more + ".", "tone": "out" if x["out"] else "q"})
    elif reports["defense"]["status"] == "in":
        out.append({"words": f"Nobody in {d}'s recent front rotation is listed as out or in question.", "tone": "same"})
    late = [team_label(t) for t, k in ((offense, "offense"), (defense, "defense")) if reports[k]["status"] != "in"]
    if late:
        out.append({"words": f"{_names(late)}: the game report is not complete, so this can still change.", "tone": "unknown"})
    return out[:3]


DEFINITIONS = [
    {"term": "Snap leaders", "words": "The five offensive linemen with the most offensive snaps in a game. Snap counts do not say who started."},
    {"term": "Projected five", "words": "The newest depth chart before kickoff: at each spot the first listed player who is not confirmed out. "
                                        "It is a projection, not an announced lineup."},
    {"term": "Spots", "words": "Left tackle to right tackle, from the last depth chart before that game. When the chart does not settle all five, only names are shown."},
    {"term": "Interior and edge", "words": "Snaps by players the depth chart lists at the position, not where they lined up on a play."},
    {"term": "Share unavailable", "words": "Defensive snaps in the last four games by the group's players who are confirmed unavailable, divided by all "
                                           "of the group's snaps. Players in question are counted apart."},
    {"term": "Confirmed unavailable", "words": "Out on the official report or in ESPN's feed, on a reserve list, suspended, on the game-day inactive list, or no longer with the "
                                               "team. A missed practice alone is not."},
    {"term": "Successful run", "words": "A designed run (no scrambles or kneels) with expected points added above zero."},
    {"term": "Stopped run", "words": "A designed run that gained nothing or lost yards."},
]
RUN_WORDS = "Designed runs in each team's last six completed games. Successful: expected points added above zero. Stopped: no gain or a loss."


def _sources(o: Team, d: Team, now: pd.Timestamp, feed: Mapping | None) -> list[dict]:
    upcoming = o.kickoff is not None and now < o.kickoff

    def src(key: str, label: str, provider: str, at: Any, note: str | None = None, hours: float | None = 30) -> dict:
        t = _utc(at)
        stale = bool(upcoming and hours and (t is None or now - t > timedelta(hours=hours)))
        return {"key": key, "label": label, "provider": provider, "fetched_at": _iso(t), "note": note, "stale": stale}
    fa = (feed or {}).get("fetched_at")
    out = []
    for t in (o, d):
        lab = team_label(t.team)
        out.append(src(f"chart:{t.team}", f"{lab} depth chart", "nflverse", t.chart_at, "The newest published before kickoff.", 48))
        out.append(src(f"report:{t.team}", f"{lab} official report", "nflverse", t.game.get("report_fetched_at"), t.report["words"]))
    out.append(src("roster", "Weekly rosters", "nflverse", o.game.get("roster_fetched_at"), "Reserve lists, practice squads, team changes."))
    last = [g["snaps_fetched_at"] for t in (o, d) for g in t.past[-1:] if g["snaps_fetched_at"] is not None]
    out.append(src("snaps", "Snap counts", "Pro Football Reference via nflverse", max(last) if last else None, "Offensive and defensive snaps; special teams left out.", None))
    if upcoming:
        out.append(src("espn", "Injury feed", "ESPN", None if fa is None else pd.Timestamp(float(fa), unit="s", tz="UTC"),
                       "Read through game day." if fa else "Not available right now; the official report stands.", 6))
    return out


VOLATILE = {"fetched_at", "updated_at", "as_of", "chart_at", "sources", "snapshot_id", "stale", "state", "kickoff_at"}


def content(x: Any) -> Any:
    if isinstance(x, Mapping):
        return {k: content(v) for k, v in x.items() if k not in VOLATILE}
    return [content(v) for v in x] if isinstance(x, list | tuple) else x


def snapshot_hash(x: Any) -> str:
    return hashlib.sha256(json.dumps(content(x), sort_keys=True, default=str).encode()).hexdigest()[:12]


def state(game: Mapping, now: pd.Timestamp) -> str | None:
    k = _utc(game["kickoff_at"])
    if k is None or now < k:
        return None
    return "final" if game_over(k, game["is_final"], now) else "started"


def _entry(s: Season, g: dict, opp: dict, now: pd.Timestamp, league: dict, feed: Mapping | None) -> tuple[dict, dict]:
    """(slate row, detail) for one offense."""
    o, d = Team(s, g, now), Team(s, opp, now)
    line, front, backs = o.line(), d.front(), o.backs()
    reports = {"offense": o.report, "defense": d.report}
    worse = max(o.report, d.report, key=lambda r: REPORT_ORDER[r["status"]])
    ch = changes(o.team, d.team, line, front)
    st = state(g, now)
    srcs = _sources(o, d, now, feed)
    updated = max((x["fetched_at"] for x in srcs if x["fetched_at"]), default=None)
    ids = {"game_id": g["game_id"], "offense": o.team, "defense": d.team, "is_home": bool(g["is_home"]),
           "kickoff_at": _iso(g["kickoff_at"]), "state": st}
    row = {**ids, "backs": [{k: b[k] for k in ("gsis_id", "player_name", "headshot_url", "carries", "team_rushes")} for b in backs],
           "back_ids": o.back_ids(),
           "fact": fact(ch, line, worse), "changes": ch, "has_change": any(c["is_new"] for c in ch), "report": worse,
           "coverage": {"line": line["status"], "front": front["status"]}}
    run = {"offense": o.run("offense"), "defense": d.run("defense"), "league": league, "definition": RUN_WORDS}
    detail = {"season": s.season, "week": s.week, **ids, "method": METHOD, "updated_at": updated,
              "basis": "live" if st is None else "retrospective",
              "basis_words": None if st is None else "Rebuilt from what was published for this week: no copy was saved before kickoff.",
              "reports": reports, "takeaway": takeaway(o.team, d.team, line, front, reports), "line": line, "front": front,
              "backs": backs, "splits": o.splits(backs),
              "run": {"status": "ready" if run["offense"]["attempts"] and run["defense"]["attempts"] else "missing", **run},
              "sources": srcs, "definitions": DEFINITIONS}
    return row, detail


def build(query: Callable[..., pd.DataFrame], season: int, week: int, *, now: datetime | None = None,
          feed: Mapping | None = None, saved: Mapping[tuple[str, str], Mapping] | None = None) -> dict:
    """The week: {"rows": [...], "details": {(game_id, offense): ...}, "games": [...], "snapshot_id", "updated_at"}.
    ``saved`` = the builds kept from before kickoff: a game that has started shows its own."""
    t = _utc(now or clock.now())
    s = load(query, season, week, feed)
    target = {(g["game_id"], g["team"]): g for gs in s.games.values() for g in gs if g["week"] == week}
    windows = [[g for g in gs if g["week"] < week and g["is_final"]][-RUN_GAMES:] for gs in s.games.values()]
    league = run_side(None, [g for w in windows for g in w], "offense")
    rows, details = [], {}
    for (gid, team), g in sorted(target.items(), key=lambda kv: (str(_iso(kv[1]["kickoff_at"])), kv[0][0], not kv[1]["is_home"])):
        opp = target.get((gid, g["opponent"]))
        if opp is None:
            continue
        kept = (saved or {}).get((gid, team))
        if kept and state(g, t) is not None:
            row, detail = dict(kept["row"]), dict(kept["detail"])
            row["state"] = detail["state"] = state(g, t)
            detail["basis"] = "pregame_snapshot"
            detail["saved_at"] = _iso(kept["snapshot_at"])
            detail["basis_words"] = "As it stood before kickoff. Nothing learned after it is in here."
        else:
            row, detail = _entry(s, g, opp, t, league, feed)
        rows.append(row)
        details[(gid, team)] = detail
    sid = snapshot_hash([rows, [details[k] for k in sorted(details)]]) if rows else None
    for x in details.values():
        x["snapshot_id"] = sid
    games = [{"game_id": g["game_id"], "home": g["team"], "away": g["opponent"], "kickoff_at": _iso(g["kickoff_at"]), "state": state(g, t)}
             for g in target.values() if g["is_home"]]
    return {"season": season, "week": week, "rows": rows, "details": details, "snapshot_id": sid,
            "games": sorted(games, key=lambda g: (str(g["kickoff_at"]), g["game_id"])),
            "updated_at": max((x["updated_at"] for x in details.values() if x["updated_at"]), default=None)}


# ------------------------------------------------------------------------------------------------------- the record
DDL = """
create table if not exists ops.trench_snapshots (
    season        int         not null,
    week          int         not null,
    game_id       text        not null,
    offense       text        not null,
    kickoff_at    timestamptz not null,
    snapshot_at   timestamptz not null,
    snapshot_id   text        not null,
    method        text        not null,
    payload       jsonb       not null,
    primary key (season, week, game_id, offense)
)
"""
LOG_DDL = """
create table if not exists ops.trench_status_log (
    season        int         not null,
    week          int         not null,
    game_id       text        not null,
    team          text        not null,
    gsis_id       text        not null,
    recorded_at   timestamptz not null,
    code          text        not null,
    source        text,
    source_at     timestamptz,
    injury        text,
    practice      text,
    primary key (season, week, game_id, team, gsis_id, recorded_at)
)
"""
SAVED_SQL = "select game_id, offense, snapshot_at, payload from ops.trench_snapshots where season = %s and week = %s"
UPSERT = """
insert into ops.trench_snapshots as t (season, week, game_id, offense, kickoff_at, snapshot_at, snapshot_id, method, payload)
values (%s, %s, %s, %s, %s, %s, %s, %s, %s)
on conflict (season, week, game_id, offense) do update
   set kickoff_at = excluded.kickoff_at, snapshot_at = excluded.snapshot_at, snapshot_id = excluded.snapshot_id,
       method = excluded.method, payload = excluded.payload
 where t.kickoff_at > excluded.snapshot_at
"""


def saved(df: pd.DataFrame) -> dict[tuple[str, str], dict]:
    out = {}
    for r in _records(df) if not df.empty else []:
        p = r["payload"] if isinstance(r["payload"], dict) else json.loads(r["payload"])
        out[(r["game_id"], r["offense"])] = {**p, "snapshot_at": r["snapshot_at"]}
    return out


def _statuses(detail: Mapping) -> Iterable[tuple[str, str, Mapping]]:
    for p in [*detail["line"]["projected"], *detail["line"]["absent"], *detail["backs"]]:
        yield detail["offense"], p["gsis_id"], p["availability"]
    for p in detail["front"]["rotation"]:
        yield detail["defense"], p["gsis_id"], p["availability"]


def record(conn, *, now: datetime | None = None, feed: Mapping | None = None) -> dict:
    """Keep every unplayed game's current build (rewritten until its kickoff, never after) and log each availability that
    changed since the last run. Idempotent."""
    t = _utc(now or clock.now())

    def query(sql: str, params: tuple = ()) -> pd.DataFrame:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            return pd.DataFrame(cur.fetchall(), columns=[c.name for c in cur.description])
    with conn.cursor() as cur:
        cur.execute(DDL)
        cur.execute(LOG_DDL)
    weeks = query("""select season, week from analytics.mart_trench_game where kickoff_at > %s
                     group by season, week order by min(kickoff_at) limit 1""", (t,))
    if weeks.empty:
        conn.commit()
        return {"season": None, "week": None, "written": 0, "revisions": 0}
    season, week = int(weeks.iloc[0]["season"]), int(weeks.iloc[0]["week"])
    b = build(query, season, week, now=t, feed=feed)
    rows = {(r["game_id"], r["offense"]): r for r in b["rows"]}
    last = {(r["game_id"], r["team"], r["gsis_id"]): (r["code"], r["source"]) for r in _records(query(
        """select distinct on (game_id, team, gsis_id) game_id, team, gsis_id, code, source from ops.trench_status_log
           where season = %s and week = %s order by game_id, team, gsis_id, recorded_at desc""", (season, week)))}
    written = 0
    revisions: dict[tuple, tuple] = {}
    with conn.cursor() as cur:
        for (gid, off), d in b["details"].items():
            if d["state"] is not None or d["kickoff_at"] is None:
                continue
            payload = json.dumps(jsonable({"row": rows[(gid, off)], "detail": d}))
            cur.execute(UPSERT, (season, week, gid, off, d["kickoff_at"], t, b["snapshot_id"], METHOD, payload))
            written += cur.rowcount
            for team, pid, av in _statuses(d):
                k = (gid, team, pid)
                if last.get(k) != (av["code"], av["source"]):
                    revisions[k] = (season, week, *k, t, av["code"], av["source"], av["as_of"], av["injury"], av["practice"])
        for r in revisions.values():
            cur.execute("insert into ops.trench_status_log values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) on conflict do nothing", r)
    conn.commit()
    return {"season": season, "week": week, "written": written, "revisions": len(revisions)}


def jsonable(v: Any) -> Any:
    if isinstance(v, Mapping):
        return {k: jsonable(x) for k, x in v.items()}
    if isinstance(v, list | tuple):
        return [jsonable(x) for x in v]
    if v is None or isinstance(v, str | bool | int):
        return v
    if isinstance(v, float):
        return None if math.isnan(v) else v
    if hasattr(v, "item"):
        return jsonable(v.item())
    return v.isoformat() if hasattr(v, "isoformat") else str(v)
