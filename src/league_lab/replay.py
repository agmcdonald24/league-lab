"""Lineup replay (MS-1, Release 1; contract: ``docs/MY_SEASON.md``). Pure: no network, no database.

"What if I had started X instead of Y in week N?" — replayed on actual scores (**Hindsight**), both sides of every
affected matchup, the whole regular-season table, the seeds and the playoff cut.

Public API (stable)
-------------------
``baseline(league, rosters, users, weeks, players) -> Baseline``
    The immutable regular-season baseline (frozen dataclass; its mappings are read-only proxies and a replay never
    mutates it). Inputs are Sleeper's shapes: ``weeks = {int week: [matchup]}``; ``players`` is Sleeper's player
    directory (only the players who appear in ``weeks`` are kept). Weeks ``< playoff_week_start`` and final only
    (``week <= last_scored_leg``, and ``leg`` past it or the league in ``post_season`` / ``complete``). Team score =
    ``custom_points`` when not None, else ``points``; byes (no ``matchup_id``), ties, negative and zero scores kept.
    Additive adjustment per team-week = official score − Σ ``starters_points`` (``adjusted`` when nonzero), kept on
    every replay. Median game when ``settings.league_average_match == 1``. Seeds: wins (a tie counts ½), then points
    for; an exact tie on both keys that straddles the cut → ``seed None``, ``made_playoffs None``,
    ``reason "tie_at_cut"`` (never broken by roster id). ``Baseline.revision`` = sha256 (16 hex) over every
    (week, roster, score, starters, starters_points, players_points) used plus the settings that decide the table.
    ``Baseline.to_json()`` → ``{revision, weeks, through_week, tiebreak, assumptions, coverage, cut, median, table}``.

``table_json(bl) -> list[Line-row]``: the actual table, standing order. ``table_row(bl, roster_id)`` → one row
``{roster_id, team_name, wins, losses, ties, points_for, points_against, standing, seed, made_playoffs, reason}``.
``summary(bl)`` → the contract's ``baseline`` block ``{revision, weeks, through_week, tiebreak, assumptions,
coverage}``.

``week_lineup(bl, roster_id, week) -> WeekLineup | None`` (None for a bye or a week not in the baseline)
    ``{week, opponent: {roster_id, team_name}, points, opponent_points, result ("W"|"L"|"T"),
    median_result, adjusted, adjustment, has_lineup, starters: [Slotted], bench: [Slotted]}`` with ``Slotted =
    {player_id, name, position, nfl_team, slot | None, points | None, eligible_slots: [slot label], reserve}``.

``weeks_json(bl, roster_id) -> [WeekLineup]``: every regular-season game week of the roster (byes left out).

``legal_swaps(bl, roster_id, week) -> {"swaps": [Swap], "gaps": [{player_id, name, words}]}``
    Every single swap (one starter out, one non-reserve bench player in) whose new starter set can be seated in the
    league's slots (bipartite matching via ``lineup._reseat``; other starters may move, the moves come back in
    ``reseat``). ``Swap = {week, out_id, in_id, out_name, in_name, out_slot, in_slot, out_points, in_points,
    reseat: [{player_id, from_slot, to_slot}], delta, availability: "assumed"}``; ``delta`` is exact
    (``Decimal``-computed, a float rounded to 2 in the dict). A player with missing points is skipped and named in
    ``gaps``.

``replay(bl, roster_id, swaps) -> ReplayResult``
    ``swaps``: ``[{week, out | out_id, in | in_id}]`` (≤ 8, one per week). Raises ``ReplayError`` (``.errors =
    [{index, code, words}]``; codes: ``unknown_roster``, ``too_many``, ``bad_swap``, ``duplicate_week``,
    ``week_not_in_baseline``, ``no_lineup``, ``not_starter``, ``not_on_roster``, ``reserve``, ``already_starting``,
    ``missing_points``, ``unseatable``). Replayed score = official + incoming − outgoing (the adjustment is kept).
    The result (JSON-ready) is the contract's ``ReplayResult``: ``{revision, label: "Hindsight", availability,
    assumptions, roster_id, actual: Line, replay: Line, cut, changed_roster_ids, standings: [{roster_id, team_name,
    is_you, actual, replay, moved}], weeks: [{week, opponent, actual: {points, opponent_points, result,
    median_result}, replay: {...}, changed, changes: [{out: Slotted, in: Slotted, reseat: [{player_id, name,
    from_slot, to_slot}]}]}], summary: {words, wins_gained, points_gained, made_playoffs_changed}}`` with
    ``Line = {wins, losses, ties, points_for, points_against, standing, seed, made_playoffs, reason}``.
    An empty list reproduces the baseline exactly.

``search(bl, roster_id, max_changes=2) -> {solutions, n_solutions, n_considered, scope, words, truncated}``
    For each regular-season loss (head-to-head) of the roster, every legal single swap that turns it into a win or
    a tie; then pairs of those in distinct weeks. Rank: qualifies (made the playoffs when the actual team did not) →
    wins gained → fewer changes → points gained → earliest weeks → player ids. ``solutions`` holds every qualifying
    one up to ``MAX_SOLUTIONS`` plus the best non-qualifying ones to fill it; ``n_solutions`` counts the qualifying.
    ``Solution = {swaps: [{week, out_id, in_id}], qualifies, wins_gained, points_gained, availability: "assumed",
    line: Line}``.

Rules worth knowing
-------------------
* Standing = 1 + teams strictly ahead on (wins + ½ ties, points for): exact ties share a standing. Seed = standing
  inside the cut; a shared standing inside the cut is kept (both in) with ``reason "tied"``.
* Median game: every team with a matchup that week also plays the week's median score (even count: the mean of
  the two middle scores); above it W, below L, equal T.
* Points for / against count head-to-head games only (a bye week's points are not in the table).
* Reserve/taxi is read from the week's matchup (``reserve`` / ``taxi`` lists) when Sleeper carries it; Sleeper keeps
  no per-week IR history otherwise, so a player is excluded only when the week says so.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from itertools import combinations
from types import MappingProxyType
from typing import Any

from . import lineup as LU
from . import recap as RC

LABEL = "Hindsight"
AVAILABILITY_WORDS = "Assuming the swap was available"
TIEBREAK = "wins, then points for"
MAX_SWAPS = 8
MAX_SOLUTIONS = 50
MAX_PER_WEEK = 40           # flipping candidates kept per loss for the pair search (by points gained)
ZERO = Decimal("0")
CENT = Decimal("0.01")
FINAL_STATUSES = frozenset({"post_season", "complete"})


# ------------------------------------------------------------------------------------------------ helpers
def _d(v: Any) -> Decimal | None:
    if v is None or isinstance(v, bool):
        return None
    try:
        d = Decimal(str(v))
    except (ArithmeticError, ValueError, TypeError):
        return None
    return d if d.is_finite() else None


def _f(d: Decimal | None) -> float | None:
    return None if d is None else float(d.quantize(CENT, rounding=ROUND_HALF_UP))


def _int(v: Any) -> int | None:
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def _ordinal(n: int | None) -> str:
    if n is None:
        return "?"
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


class ReplayError(ValueError):
    """A swap list that cannot be replayed. ``errors = [{index, code, words}]`` (``index`` = the swap's position,
    None for the whole request)."""

    def __init__(self, errors: list[dict]):
        self.errors = errors
        super().__init__("; ".join(f"[{e.get('index')}] {e.get('code')}: {e.get('words')}" for e in errors))


# ------------------------------------------------------------------------------------------------ data
@dataclass(frozen=True, slots=True)
class Person:
    id: str
    name: str
    position: str                    # recap.player_position: QB/RB/WR/TE/K/DEF/other
    positions: frozenset[str]        # eligibility (fantasy_positions, else position)
    team: str | None


@dataclass(frozen=True, slots=True)
class TeamWeek:
    week: int
    roster_id: int
    matchup_id: Any                  # None = bye
    score: Decimal                   # official: custom_points if present, else points
    adjustment: Decimal              # score − Σ starters_points (ZERO without a lineup)
    adjusted: bool
    has_lineup: bool
    starters: tuple[str, ...]        # Sleeper's array ("0" = empty slot), slot order
    starters_points: tuple[Decimal | None, ...]
    players: tuple[str, ...]
    players_points: Mapping[str, Decimal | None]
    reserve: frozenset[str]

    @property
    def bench(self) -> tuple[str, ...]:
        st = set(self.starters)
        return tuple(p for p in self.players if p not in st)

    def starter_points(self, pid: str) -> Decimal | None:
        for i, s in enumerate(self.starters):
            if s == pid:
                v = self.starters_points[i] if i < len(self.starters_points) else None
                return v if v is not None else self.players_points.get(pid)
        return None


@dataclass(frozen=True, slots=True)
class Row:
    """One team's line in a table (Decimals; ``Line`` in JSON via ``_line``)."""
    roster_id: int
    wins: int
    losses: int
    ties: int
    points_for: Decimal
    points_against: Decimal
    standing: int
    seed: int | None
    made_playoffs: bool | None
    reason: str | None


@dataclass(frozen=True)
class Baseline:
    league_id: str | None
    season: int | None
    roster_ids: tuple[int, ...]
    names: Mapping[int, str]
    slot_index: tuple[tuple[str | None, str], ...]   # per starters-array index: (slot label or None if unmodelled, type)
    slot_list: tuple[LU.Slot, ...]
    team_weeks: Mapping[tuple[int, int], TeamWeek]
    weeks: tuple[int, ...]
    through_week: int | None
    games: Mapping[int, tuple[tuple[int, int], ...]]   # week -> head-to-head pairs
    median: bool
    cut: int
    tiebreak: str
    assumptions: tuple[str, ...]
    coverage: Mapping[str, Any]
    people: Mapping[str, Person]
    revision: str
    table: tuple[Row, ...]                            # actual, standing order

    def row(self, roster_id: int) -> Row | None:
        return next((r for r in self.table if r.roster_id == roster_id), None)

    def to_json(self) -> dict:
        return {"revision": self.revision, "weeks": list(self.weeks), "through_week": self.through_week,
                "tiebreak": self.tiebreak, "assumptions": list(self.assumptions), "coverage": _thaw(self.coverage),
                "cut": self.cut, "median": self.median, "table": table_json(self)}


def _freeze(v: Any) -> Any:
    if isinstance(v, Mapping):
        return MappingProxyType({k: _freeze(x) for k, x in v.items()})
    if isinstance(v, list):
        return tuple(_freeze(x) for x in v)
    return v


def _thaw(v: Any) -> Any:
    if isinstance(v, Mapping):
        return {k: _thaw(x) for k, x in v.items()}
    if isinstance(v, tuple):
        return [_thaw(x) for x in v]
    return v


# ------------------------------------------------------------------------------------------------ baseline
def _final_through(league: Mapping, weeks: Mapping[int, list]) -> int | None:
    st = league.get("settings") or {}
    lsl, leg = _int(st.get("last_scored_leg")), _int(st.get("leg"))
    status = str(league.get("status") or "")
    if lsl is None:
        if status in FINAL_STATUSES:
            return max((int(w) for w in weeks), default=None)
        return (leg - 1) if leg else None
    if status in FINAL_STATUSES or (leg is not None and leg > lsl):
        return lsl
    return lsl - 1


def _person(players: Mapping, sid: str) -> Person:
    p = players.get(sid) or {}
    pos = RC.player_position(players, sid)
    fp = p.get("fantasy_positions") or []
    elig = {str(x).upper() for x in fp if x} or ({pos} if pos != RC.OTHER else set())
    if pos == "DEF":
        elig |= {"DEF"}
    team = p.get("team") or (sid if pos == "DEF" and sid.isalpha() else None)
    return Person(sid, RC.player_name(players, sid), pos, frozenset(elig), team)


def _team_week(week: int, m: Mapping) -> TeamWeek | None:
    rid = _int(m.get("roster_id"))
    if rid is None:
        return None
    score = _d(m.get("custom_points"))
    if score is None:
        score = _d(m.get("points"))
    if score is None:
        return None
    starters = tuple(str(s) if s not in (None, "") else "0" for s in (m.get("starters") or []))
    sp_raw = m.get("starters_points")
    sp = tuple(_d(v) for v in (sp_raw or []))
    pp = {str(k): _d(v) for k, v in (m.get("players_points") or {}).items()}
    players = tuple(str(p) for p in (m.get("players") or []))
    has_lineup = bool(starters) and sp_raw is not None and len(sp) == len(starters)
    if has_lineup:
        total = sum((v for s, v in zip(starters, sp, strict=True) if s != "0" and v is not None), ZERO)
        adjustment = score - total
    else:
        adjustment = ZERO
    reserve = frozenset(str(x) for x in list(m.get("reserve") or []) + list(m.get("taxi") or []))
    return TeamWeek(week, rid, m.get("matchup_id"), score, adjustment, adjustment != ZERO, has_lineup, starters, sp,
                    players, MappingProxyType(pp), reserve)


def _slot_index(roster_positions: Iterable[str]) -> tuple[tuple[tuple[str | None, str], ...], tuple[LU.Slot, ...]]:
    rp = [str(x).strip().upper() for x in roster_positions]
    slot_list, _ = LU.parse_slots(rp)
    it = iter(slot_list)
    idx = []
    for t in rp:
        if t in LU.NOT_SLOTS:
            continue
        idx.append((next(it).label, t) if LU.slot_eligibility(t) is not None else (None, t))
    return tuple(idx), tuple(slot_list)


def _revision(team_weeks: Mapping[tuple[int, int], TeamWeek], extra: Mapping) -> str:
    h = hashlib.sha256()
    h.update(json.dumps(extra, sort_keys=True, default=str).encode())
    for (w, r) in sorted(team_weeks):
        tw = team_weeks[(w, r)]
        rec = [w, r, str(tw.score), tw.matchup_id, list(tw.starters), [None if v is None else str(v) for v in tw.starters_points],
               sorted((k, None if v is None else str(v)) for k, v in tw.players_points.items()), sorted(tw.reserve)]
        h.update(json.dumps(rec, default=str).encode())
    return h.hexdigest()[:16]


def baseline(league: Mapping, rosters: Sequence[Mapping], users: Sequence[Mapping], weeks: Mapping[int, list],
             players: Mapping) -> Baseline:
    st = league.get("settings") or {}
    through = _final_through(league, weeks)
    reg = RC.regular_weeks(league, weeks)
    tws: dict[tuple[int, int], TeamWeek] = {}
    games: dict[int, tuple[tuple[int, int], ...]] = {}
    gaps: list[dict] = []
    for w in sorted(reg):
        if through is None or w > through:
            continue
        by_mid: dict[Any, list[TeamWeek]] = {}
        for m in reg[w]:
            tw = _team_week(w, m)
            if tw is None:
                if _int(m.get("roster_id")) is not None:
                    gaps.append({"week": w, "roster_id": _int(m.get("roster_id")), "code": "no_score"})
                continue
            tws[(w, tw.roster_id)] = tw
            if tw.matchup_id is not None:
                by_mid.setdefault(tw.matchup_id, []).append(tw)
        pairs = []
        for mid in sorted(by_mid, key=str):
            g = by_mid[mid]
            if len(g) == 2:
                pairs.append((g[0].roster_id, g[1].roster_id))
            else:
                gaps.extend({"week": w, "roster_id": t.roster_id, "code": "unpaired_matchup"} for t in g)
        if pairs:
            games[w] = tuple(pairs)
    names_full = RC.team_names(rosters, users)
    rids = sorted({_int(r.get("roster_id")) for r in rosters if _int(r.get("roster_id")) is not None}
                  | {r for (_, r) in tws})
    names = {r: (names_full.get(r) or {}).get("team_name") or f"Team {r}" for r in rids}
    median = _int(st.get("league_average_match")) == 1
    cut = _int(st.get("playoff_teams")) or 0
    assumptions = []
    if (_int(st.get("divisions")) or 0) > 0:
        assumptions.append(f"Seeds by {TIEBREAK}: division winners are not modelled")
    ids = {p for tw in tws.values() for p in (*tw.players, *tw.starters) if p and p != "0"}
    people = {sid: _person(players, sid) for sid in sorted(ids)}
    slot_index, slot_list = _slot_index(league.get("roster_positions") or [])
    played = sorted(games)
    missing = sorted({w for (w, _r), tw in tws.items() if not tw.has_lineup and w in games})
    coverage = {"weeks_with_lineups": len([w for w in played if w not in missing]), "weeks_missing": missing,
                "missing_lineups": [[w, r] for (w, r), tw in sorted(tws.items()) if not tw.has_lineup and w in games],
                "gaps": gaps}
    extra = {"median": median, "cut": cut, "slots": [t for _, t in slot_index], "games": {str(w): games[w] for w in played}}
    revision = _revision(tws, extra)
    sw = MappingProxyType(dict(tws))
    ev = _Evaluator(sw, games, median, rids, cut)
    return Baseline(league_id=str(league.get("league_id")) if league.get("league_id") is not None else None,
                    season=_int(league.get("season")), roster_ids=tuple(rids), names=MappingProxyType(names),
                    slot_index=slot_index, slot_list=slot_list, team_weeks=sw, weeks=tuple(played),
                    through_week=max(played) if played else None, games=MappingProxyType(games), median=median,
                    cut=cut, tiebreak=TIEBREAK, assumptions=tuple(assumptions), coverage=_freeze(coverage),
                    people=MappingProxyType(people), revision=revision, table=ev.table({}))


# ------------------------------------------------------------------------------------------------ the table
def _cmp(a: Decimal, b: Decimal) -> str:
    return "W" if a > b else "L" if a < b else "T"


_TALLY = {"W": (1, 0, 0), "L": (0, 1, 0), "T": (0, 0, 1)}


class _Evaluator:
    """The whole regular-season table from a set of score overrides {(week, roster): score}; only the overridden
    weeks are recomputed (each week's head-to-head and median results are additive)."""

    def __init__(self, tws: Mapping[tuple[int, int], TeamWeek], games: Mapping[int, tuple], median: bool,
                 rids: Sequence[int], cut: int):
        self.tws, self.games, self.median, self.rids, self.cut = tws, games, median, list(rids), cut
        self.base_contrib = {w: self._week(w, {}) for w in games}
        self.base_tot = self._sum(self.base_contrib)

    def scores(self, w: int, over: Mapping[tuple[int, int], Decimal]) -> dict[int, Decimal]:
        out = {}
        for a, b in self.games[w]:
            for r in (a, b):
                out[r] = over.get((w, r), self.tws[(w, r)].score)
        return out

    def _week(self, w: int, over: Mapping) -> dict[int, tuple]:
        """roster -> (wins, losses, ties, pf, pa, h2h result, median result) for week w."""
        sc = self.scores(w, over)
        out: dict[int, list] = {}
        for a, b in self.games[w]:
            for me, op in ((a, b), (b, a)):
                res = _cmp(sc[me], sc[op])
                out[me] = [*_TALLY[res], sc[me], sc[op], res, None]
        if self.median and len(sc) >= 2:
            vals = sorted(sc.values())
            n = len(vals)
            med = vals[n // 2] if n % 2 else (vals[n // 2 - 1] + vals[n // 2]) / 2
            for r, v in sc.items():
                res = _cmp(v, med)
                t = _TALLY[res]
                o = out[r]
                o[0] += t[0]
                o[1] += t[1]
                o[2] += t[2]
                o[6] = res
        return {r: tuple(v) for r, v in out.items()}

    def _sum(self, contrib: Mapping[int, Mapping[int, tuple]]) -> dict[int, list]:
        tot = {r: [0, 0, 0, ZERO, ZERO] for r in self.rids}
        for c in contrib.values():
            for r, v in c.items():
                t = tot.setdefault(r, [0, 0, 0, ZERO, ZERO])
                for i in range(5):
                    t[i] += v[i]
        return tot

    def totals(self, over: Mapping[tuple[int, int], Decimal]) -> dict[int, list]:
        if not over:
            return {r: list(v) for r, v in self.base_tot.items()}
        tot = {r: list(v) for r, v in self.base_tot.items()}
        for w in sorted({w for (w, _r) in over if w in self.games}):
            old, new = self.base_contrib[w], self._week(w, over)
            for r in new:
                for i in range(5):
                    tot[r][i] += new[r][i] - old[r][i]
        return tot

    def table(self, over: Mapping[tuple[int, int], Decimal]) -> tuple[Row, ...]:
        return _rank(self.totals(over), self.cut)


def _rank(tot: Mapping[int, list], cut: int) -> tuple[Row, ...]:
    key = {r: (2 * v[0] + v[2], v[3]) for r, v in tot.items()}
    order = sorted(tot, key=lambda r: (-key[r][0], -key[r][1], r))      # roster id: display order only, never a berth
    rows = []
    for r in order:
        k = key[r]
        standing = 1 + sum(1 for o in tot if key[o] > k)
        tied = sum(1 for o in tot if key[o] == k)
        seed: int | None
        if cut <= 0 or standing > cut:
            seed, made, reason = None, False, None
        elif standing + tied - 1 > cut:
            seed, made, reason = None, None, "tie_at_cut"
        else:
            seed, made, reason = standing, True, ("tied" if tied > 1 else None)
        v = tot[r]
        rows.append(Row(r, v[0], v[1], v[2], v[3], v[4], standing, seed, made, reason))
    return tuple(rows)


def _line(row: Row | None) -> dict | None:
    if row is None:
        return None
    return {"wins": row.wins, "losses": row.losses, "ties": row.ties, "points_for": _f(row.points_for),
            "points_against": _f(row.points_against), "standing": row.standing, "seed": row.seed,
            "made_playoffs": row.made_playoffs, "reason": row.reason}


def _evaluator(bl: Baseline) -> _Evaluator:
    return _Evaluator(bl.team_weeks, bl.games, bl.median, bl.roster_ids, bl.cut)


def table_row(bl: Baseline, roster_id: int) -> dict | None:
    """The roster's actual line: {roster_id, team_name, wins, losses, ties, points_for, points_against, standing, seed,
    made_playoffs, reason}; None for a roster not in the table."""
    r = bl.row(int(roster_id))
    return None if r is None else {"roster_id": r.roster_id, "team_name": bl.names.get(r.roster_id), **_line(r)}


def summary(bl: Baseline) -> dict:
    """The contract's ``baseline`` block: {revision, weeks, through_week, tiebreak, assumptions, coverage}."""
    return {"revision": bl.revision, "weeks": list(bl.weeks), "through_week": bl.through_week, "tiebreak": bl.tiebreak,
            "assumptions": list(bl.assumptions), "coverage": _thaw(bl.coverage)}


def table_json(bl: Baseline) -> list[dict]:
    return [{"roster_id": r.roster_id, "team_name": bl.names.get(r.roster_id), **_line(r)} for r in bl.table]


# ------------------------------------------------------------------------------------------------ lineups
def _current_seating(bl: Baseline, tw: TeamWeek) -> dict[str, str]:
    """{player id: slot label (or the raw type of an unmodelled slot)} from the starters array (slot order)."""
    out = {}
    for (label, t), sid in zip(bl.slot_index, tw.starters, strict=False):
        if sid and sid != "0":
            out[sid] = label or t
    return out


def _eligible_slots(bl: Baseline, pid: str) -> list[str]:
    p = bl.people.get(pid)
    pos = p.positions if p else frozenset()
    return [s.label for s in bl.slot_list if s.elig & pos]


def _slotted(bl: Baseline, tw: TeamWeek, pid: str, slot: str | None, points: Decimal | None) -> dict:
    p = bl.people.get(pid) or Person(pid, pid, RC.OTHER, frozenset(), None)
    return {"player_id": pid, "name": p.name, "position": p.position, "nfl_team": p.team, "slot": slot,
            "points": _f(points), "eligible_slots": _eligible_slots(bl, pid), "reserve": pid in tw.reserve}


def _opponent(bl: Baseline, week: int, rid: int) -> int | None:
    for a, b in bl.games.get(week, ()):
        if a == rid:
            return b
        if b == rid:
            return a
    return None


def week_lineup(bl: Baseline, roster_id: int, week: int) -> dict | None:
    tw = bl.team_weeks.get((int(week), int(roster_id)))
    if tw is None:
        return None
    opp = _opponent(bl, tw.week, tw.roster_id)
    if opp is None:
        return None                                     # a bye (or an unpaired matchup): no game to show
    opp_tw = bl.team_weeks.get((tw.week, opp)) if opp is not None else None
    med = None
    if bl.median and tw.week in bl.games:
        med = _evaluator_week(bl, tw.week, {}).get(tw.roster_id, (None,) * 7)[6]
    seat = _current_seating(bl, tw)
    starters = [_slotted(bl, tw, sid, seat.get(sid), tw.starter_points(sid)) for sid in tw.starters if sid != "0"]
    bench = [_slotted(bl, tw, sid, None, tw.players_points.get(sid)) for sid in tw.bench]
    return {"week": tw.week, "opponent": {"roster_id": opp, "team_name": bl.names.get(opp)},
            "points": _f(tw.score), "opponent_points": _f(opp_tw.score) if opp_tw else None,
            "result": _cmp(tw.score, opp_tw.score) if opp_tw else None, "median_result": med,
            "adjusted": tw.adjusted, "adjustment": _f(tw.adjustment), "has_lineup": tw.has_lineup,
            "starters": starters, "bench": bench}


def _evaluator_week(bl: Baseline, week: int, over: Mapping) -> dict[int, tuple]:
    return _Evaluator._week(_EvalView(bl), week, over)


class _EvalView:
    """The bits of ``_Evaluator`` that ``_week`` reads, without building the whole table."""

    def __init__(self, bl: Baseline):
        self.tws, self.games, self.median = bl.team_weeks, bl.games, bl.median

    scores = _Evaluator.scores


def weeks_json(bl: Baseline, roster_id: int) -> list[dict]:
    return [x for w in sorted({w for (w, r) in bl.team_weeks if r == int(roster_id)})
            if (x := week_lineup(bl, roster_id, w)) is not None]


# ------------------------------------------------------------------------------------------------ swaps
def _seat_after(bl: Baseline, tw: TeamWeek, out_id: str, in_id: str) -> dict | None:
    """The re-seat when ``out_id`` leaves the lineup and ``in_id`` enters, or None when the new starter set cannot
    be seated. Returns {in_slot, reseat: [{player_id, from_slot, to_slot}]} with the fewest moves."""
    before = _current_seating(bl, tw)
    labels = {s.label for s in bl.slot_list}
    by_label = {s.label: s for s in bl.slot_list}
    out_slot = before.get(out_id)
    fixed: dict[str, str] = {}
    movers: list[LU.Player] = []
    for pid, lab in before.items():
        if pid == out_id or lab not in labels:          # an unmodelled (IDP) slot keeps its player, outside the match
            continue
        p = bl.people.get(pid)
        pos = p.positions if p else frozenset()
        if not (pos & by_label[lab].elig):
            fixed[pid] = lab                            # seated by Sleeper where our directory says he cannot be
        movers.append(LU.Player(pid, p.position if p else None, 0.0, fantasy_positions=tuple(sorted(pos)) or None))
    pin = bl.people.get(in_id)
    pin_pos = pin.positions if pin else frozenset()
    if not pin_pos:
        return None
    movers.append(LU.Player(in_id, pin.position, 0.0, fantasy_positions=tuple(sorted(pin_pos))))
    hint = dict(before)
    hint.pop(out_id, None)
    if out_slot in labels:
        hint[in_id] = out_slot
    seat = LU._reseat(movers, list(bl.slot_list), fixed, hint)
    if any(p.id not in seat for p in movers):
        return None
    reseat = [{"player_id": pid, "from_slot": before[pid], "to_slot": seat[pid]}
              for pid in sorted(seat, key=lambda x: by_label[seat[x]].order) if pid != in_id and before.get(pid) != seat[pid]]
    return {"in_slot": seat[in_id], "reseat": reseat}


def _check_swap(bl: Baseline, rid: int, week: int, out_id: str, in_id: str) -> tuple[dict | None, str | None, str | None]:
    """(swap facts, error code, words)."""
    tw = bl.team_weeks.get((week, rid))
    if tw is None or week not in bl.games or _opponent(bl, week, rid) is None:
        return None, "week_not_in_baseline", f"Week {week} is not a final regular-season game for this team."
    if not tw.has_lineup:
        return None, "no_lineup", f"Sleeper did not carry a lineup for week {week}."
    if out_id not in tw.starters or out_id == "0":
        return None, "not_starter", f"{_name(bl, out_id)} did not start in week {week}."
    if in_id in tw.starters:
        return None, "already_starting", f"{_name(bl, in_id)} already started in week {week}."
    if in_id not in tw.players:
        return None, "not_on_roster", f"{_name(bl, in_id)} was not on this roster in week {week}."
    if in_id in tw.reserve:
        return None, "reserve", f"{_name(bl, in_id)} was on IR or the taxi squad in week {week}."
    out_pts, in_pts = tw.starter_points(out_id), tw.players_points.get(in_id)
    if out_pts is None or in_pts is None:
        who = out_id if out_pts is None else in_id
        return None, "missing_points", f"Sleeper has no points for {_name(bl, who)} in week {week}."
    seat = _seat_after(bl, tw, out_id, in_id)
    if seat is None:
        return None, "unseatable", f"{_name(bl, in_id)} has no legal slot for {_name(bl, out_id)}'s place in week {week}."
    out_slot = _current_seating(bl, tw).get(out_id)
    return {"week": week, "out_id": out_id, "in_id": in_id, "out_slot": out_slot, "in_slot": seat["in_slot"],
            "reseat": seat["reseat"], "out_points": out_pts, "in_points": in_pts, "delta": in_pts - out_pts}, None, None


def _name(bl: Baseline, pid: str) -> str:
    p = bl.people.get(pid)
    return p.name if p else str(pid)


def _swap_json(bl: Baseline, s: Mapping) -> dict:
    return {"week": s["week"], "out_id": s["out_id"], "in_id": s["in_id"], "out_name": _name(bl, s["out_id"]),
            "in_name": _name(bl, s["in_id"]), "out_slot": s["out_slot"], "in_slot": s["in_slot"],
            "out_points": _f(s["out_points"]), "in_points": _f(s["in_points"]), "reseat": [dict(m) for m in s["reseat"]],
            "delta": _f(s["delta"]), "availability": "assumed"}


def _legal(bl: Baseline, rid: int, week: int) -> tuple[list[dict], list[dict]]:
    tw = bl.team_weeks.get((week, rid))
    if tw is None or not tw.has_lineup or week not in bl.games or _opponent(bl, week, rid) is None:
        return [], []
    out, gaps, named = [], [], set()
    starters = [s for s in tw.starters if s != "0"]
    bench = [b for b in tw.bench if b not in tw.reserve]
    for pid in starters + bench:
        pts = tw.starter_points(pid) if pid in starters else tw.players_points.get(pid)
        if pts is None and pid not in named:
            named.add(pid)
            gaps.append({"player_id": pid, "name": _name(bl, pid), "words": f"Sleeper has no week {week} points for {_name(bl, pid)}."})
    for o in starters:
        for i in bench:
            if o in named or i in named:
                continue
            s, _code, _w = _check_swap(bl, rid, week, o, i)
            if s is not None:
                out.append(s)
    return out, gaps


def legal_swaps(bl: Baseline, roster_id: int, week: int) -> dict:
    swaps, gaps = _legal(bl, int(roster_id), int(week))
    return {"swaps": [_swap_json(bl, s) for s in swaps], "gaps": gaps}


# ------------------------------------------------------------------------------------------------ replay
def _parse(bl: Baseline, rid: int, swaps: Sequence[Mapping]) -> list[dict]:
    errors: list[dict] = []
    if rid not in bl.roster_ids:
        raise ReplayError([{"index": None, "code": "unknown_roster", "words": f"Roster {rid} is not in this league."}])
    if len(swaps) > MAX_SWAPS:
        raise ReplayError([{"index": None, "code": "too_many", "words": f"At most {MAX_SWAPS} swaps can be replayed."}])
    seen_weeks: set[int] = set()
    ok = []
    for i, s in enumerate(swaps):
        week = _int(s.get("week")) if isinstance(s, Mapping) else None
        o = s.get("out", s.get("out_id")) if isinstance(s, Mapping) else None
        n = s.get("in", s.get("in_id")) if isinstance(s, Mapping) else None
        if week is None or o in (None, "") or n in (None, ""):
            errors.append({"index": i, "code": "bad_swap", "words": "A swap needs a week, an outgoing and an incoming player."})
            continue
        if week in seen_weeks:
            errors.append({"index": i, "code": "duplicate_week", "words": f"Week {week} already has a swap."})
            continue
        seen_weeks.add(week)
        fact, code, words = _check_swap(bl, rid, week, str(o), str(n))
        if fact is None:
            errors.append({"index": i, "code": code, "words": words})
        else:
            ok.append(fact)
    if errors:
        raise ReplayError(errors)
    return ok


def _summary_words(line: Mapping, was: Mapping) -> str:
    def rec(x):
        return f"{x['wins']}–{x['losses']}" + (f"–{x['ties']}" if x["ties"] else "")

    def inout(x):
        return "in the playoffs" if x["made_playoffs"] else ("tied at the cut" if x["made_playoffs"] is None else "out")

    return (f"{rec(line)}, {_ordinal(line['standing'])}, {inout(line)} "
            f"(actual {rec(was)}, {_ordinal(was['standing'])}, {inout(was)}).")


def replay(bl: Baseline, roster_id: int, swaps: Sequence[Mapping]) -> dict:
    rid = int(roster_id)
    facts = _parse(bl, rid, list(swaps or []))
    over = {(f["week"], rid): bl.team_weeks[(f["week"], rid)].score + f["delta"] for f in facts}
    ev = _evaluator(bl)
    new = ev.table(over)
    act_by = {r.roster_id: r for r in bl.table}
    new_by = {r.roster_id: r for r in new}
    changed = sorted(r for r in act_by if _line(act_by[r]) != _line(new_by.get(r)))
    standings = [{"roster_id": r.roster_id, "team_name": bl.names.get(r.roster_id), "is_you": r.roster_id == rid,
                  "actual": _line(act_by[r.roster_id]), "replay": _line(r),
                  "moved": act_by[r.roster_id].standing - r.standing} for r in new]
    by_week = {f["week"]: f for f in facts}
    weeks_out = []
    for w in sorted(x for x in bl.games if (x, rid) in bl.team_weeks and _opponent(bl, x, rid) is not None):
        opp = _opponent(bl, w, rid)
        a = ev.base_contrib[w][rid]
        b = ev._week(w, over)[rid] if w in by_week else a
        f = by_week.get(w)
        tw = bl.team_weeks[(w, rid)]
        changes = []
        if f:
            changes.append({"out": _slotted(bl, tw, f["out_id"], f["out_slot"], f["out_points"]),
                            "in": _slotted(bl, tw, f["in_id"], f["in_slot"], f["in_points"]),
                            "reseat": [{**m, "name": _name(bl, m["player_id"])} for m in f["reseat"]]})
        weeks_out.append({"week": w, "opponent": {"roster_id": opp, "team_name": bl.names.get(opp)},
                          "actual": {"points": _f(a[3]), "opponent_points": _f(a[4]), "result": a[5], "median_result": a[6]},
                          "replay": {"points": _f(b[3]), "opponent_points": _f(b[4]), "result": b[5], "median_result": b[6]},
                          "changed": bool(f), "changes": changes})
    act_line, new_line = _line(act_by[rid]), _line(new_by[rid])
    wins_gained = (new_by[rid].wins + Decimal(new_by[rid].ties) / 2) - (act_by[rid].wins + Decimal(act_by[rid].ties) / 2)
    points_gained = sum((f["delta"] for f in facts), ZERO)
    n_swaps = len(facts) if facts else 0
    avail = (AVAILABILITY_WORDS if n_swaps == 1 else "Assuming both swaps were available" if n_swaps == 2
             else "Assuming every swap was available")
    assumptions = list(bl.assumptions) + ([avail] if facts else [])
    return {"revision": bl.revision, "label": LABEL, "availability": "assumed" if facts else "verified",
            "assumptions": assumptions, "roster_id": rid, "actual": act_line, "replay": new_line, "cut": bl.cut,
            "changed_roster_ids": changed, "standings": standings, "weeks": weeks_out,
            "swaps": [_swap_json(bl, f) for f in facts],
            "summary": {"words": _summary_words(new_line, act_line), "wins_gained": float(wins_gained),
                        "points_gained": _f(points_gained),
                        "made_playoffs_changed": act_line["made_playoffs"] != new_line["made_playoffs"]}}


# ------------------------------------------------------------------------------------------------ search
def _rank_key(sol: Mapping) -> tuple:
    return (not sol["_q"], -sol["_wins"], len(sol["_facts"]), -sol["_pts"],
            tuple(f["week"] for f in sol["_facts"]), tuple((f["out_id"], f["in_id"]) for f in sol["_facts"]))


def search(bl: Baseline, roster_id: int, max_changes: int = 2) -> dict:
    rid = int(roster_id)
    if rid not in bl.roster_ids:
        raise ReplayError([{"index": None, "code": "unknown_roster", "words": f"Roster {rid} is not in this league."}])
    ev = _evaluator(bl)
    me = bl.row(rid)
    was_in = bool(me and me.made_playoffs)
    me_key = (me.wins + Decimal(me.ties) / 2) if me else ZERO
    losses = [w for w in sorted(bl.games) if (w, rid) in bl.team_weeks and ev.base_contrib[w].get(rid, (None,) * 6)[5] == "L"]
    per_week: dict[int, list[dict]] = {}
    gaps: list[dict] = []
    truncated = False
    for w in losses:
        cands, g = _legal(bl, rid, w)
        gaps.extend({"week": w, **x} for x in g)
        flips = []
        for f in cands:
            if f["delta"] <= 0:
                continue
            new = bl.team_weeks[(w, rid)].score + f["delta"]
            if ev._week(w, {(w, rid): new})[rid][5] != "L":
                flips.append(f)
        flips.sort(key=lambda f: (-f["delta"], f["out_id"], f["in_id"]))
        if len(flips) > MAX_PER_WEEK:
            flips, truncated = flips[:MAX_PER_WEEK], True
        if flips:
            per_week[w] = flips

    def evaluate(facts: Sequence[dict]) -> dict:
        over = {(f["week"], rid): bl.team_weeks[(f["week"], rid)].score + f["delta"] for f in facts}
        row = next(r for r in ev.table(over) if r.roster_id == rid)
        wins = (row.wins + Decimal(row.ties) / 2) - me_key
        return {"_facts": list(facts), "_q": (not was_in) and row.made_playoffs is True, "_wins": wins,
                "_pts": sum((f["delta"] for f in facts), ZERO), "_row": row}

    sols = [evaluate([f]) for w in per_week for f in per_week[w]]
    n_considered = len(sols)
    if max_changes >= 2:
        for w1, w2 in combinations(sorted(per_week), 2):
            for f1 in per_week[w1]:
                for f2 in per_week[w2]:
                    sols.append(evaluate([f1, f2]))
                    n_considered += 1
    sols.sort(key=_rank_key)
    qualifying = [s for s in sols if s["_q"]]
    keep = qualifying[:MAX_SOLUTIONS]
    if len(keep) < MAX_SOLUTIONS:
        keep += [s for s in sols if not s["_q"]][:MAX_SOLUTIONS - len(keep)]
    n_loss = len(losses)
    scope = (f"every bench player in each of {n_loss} loss{'es' if n_loss != 1 else ''}, "
             f"{'one or two weeks' if max_changes >= 2 else 'one week'}")
    if truncated:
        scope += f" (the {MAX_PER_WEEK} biggest gains per week)"
    words = None
    if not qualifying and not was_in:
        words = "No one- or two-week swap found" if max_changes >= 2 else "No one-week swap found"
    return {"label": LABEL, "solutions": [_solution(bl, s) for s in keep], "n_solutions": len(qualifying),
            "n_considered": n_considered, "scope": scope, "words": words, "truncated": truncated,
            "made_playoffs": was_in, "gaps": gaps}


def _solution(bl: Baseline, s: Mapping) -> dict:
    return {"swaps": [{"week": f["week"], "out_id": f["out_id"], "in_id": f["in_id"]} for f in s["_facts"]],
            "qualifies": s["_q"], "wins_gained": float(s["_wins"]), "points_gained": _f(s["_pts"]),
            "availability": "assumed", "line": _line(s["_row"]),
            "details": [_swap_json(bl, f) for f in s["_facts"]]}
