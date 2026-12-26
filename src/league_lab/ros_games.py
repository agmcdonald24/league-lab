"""Which games a rest-of-season number still counts (docs/METRICS.md § "Rest of season", ros1.1).

**The rule** (the owner's decision, 2026-12-26): a player's game that is over is not part of the rest of his season. It
is asked per team, never per week: on a Friday the two Thursday teams are a week further on than everyone else.
Points, games, the per-game number, the range and the ranks all come from the same games.

* **Over** (``game_over``): kicked off by the league's clock, and either the schedule says final or the kickoff is
  ``GAME_LENGTH`` ago (the schedule's own flag arrives with the nightly update). The one rule the rankings' "final"
  state reads too (``matchup_board.game_state``).
* **In progress**: not over. The game counts whole, at its pregame projection, until it ends.
* **No games left**: a player whose last game is over has no number (``ros_points`` NULL, ``ros_games`` 0), never 0.
* **Ruled out** of a game he has not played (the nightly's gate set the week to 0 with the reason): the week stays in
  the window as a 0 but is not a game he plays (``weeks_out``): it is in neither ``ros_games`` nor the per-game number.

``over(query, season)`` reads the schedule; ``drop_over(rows, over)`` applies it to stored rows
(``mart_player_ros_projection`` is only as fresh as the nightly); ``anyleague._ros_table`` leaves the same games out
before it adds anything up. Nothing here writes: the stored projections and their grades are untouched.
"""

from __future__ import annotations

import json
import math
from collections.abc import Callable, Mapping
from datetime import timedelta
from typing import Any

import numpy as np
import pandas as pd

from . import clock

GAME_LENGTH = timedelta(hours=4)        # a game kicked off this long ago is over even before the data says final
Z80 = 1.2816                            # an 80% range's half width in standard deviations
SCHEDULE_SQL = """select week, home_team, away_team, kickoff_at, is_final from analytics.dim_game
                  where season = %s and season_type = 'REG'"""
ALL = "*"                               # (week, ALL): every game of the week is over (a team on its bye moves on too)
Over = frozenset[tuple[int, str]]


def game_over(kickoff: Any, is_final: Any, now: Any) -> bool:
    """The game has ended (the module's rule). A game not kicked off by ``now`` never has, whatever the flag says."""
    if kickoff is None or (not isinstance(kickoff, str) and pd.isna(kickoff)):
        return False
    k, n = pd.Timestamp(kickoff), pd.Timestamp(now)
    k = k.tz_localize("UTC") if k.tzinfo is None else k.tz_convert("UTC")
    n = n.tz_localize("UTC") if n.tzinfo is None else n.tz_convert("UTC")
    if k > n:
        return False
    final = is_final is not None and not pd.isna(is_final) and bool(is_final)
    return final or n >= k + GAME_LENGTH


def over(query: Callable[..., pd.DataFrame], season: int, now: Any = None) -> Over:
    """Every (week, team) of the season whose game is over by the league's clock, and (week, ALL) once the whole week is."""
    n = clock.now() if now is None else now
    g = query(SCHEDULE_SQL, (int(season),))
    if g is None or g.empty:
        return frozenset()
    out: set[tuple[int, str]] = set()
    still: set[int] = set()
    for r in g.itertuples():
        if game_over(r.kickoff_at, r.is_final, n):
            out |= {(int(r.week), r.home_team), (int(r.week), r.away_team)}
        else:
            still.add(int(r.week))
    return frozenset(out | {(w, ALL) for w in {int(w) for w in g["week"]} - still})


def pairs(v: Any) -> list[tuple[int, float | None]]:
    """``[[week, number], ...]`` from a JSON column (text or already read)."""
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return []
    data = json.loads(v) if isinstance(v, str) else v
    return [(int(w), None if x is None else float(x)) for w, x in data]


def _weeks(v: Any) -> set[int]:
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return set()
    return {int(w) for w in (json.loads(v) if isinstance(v, str) else v)}


def ranks(d: pd.DataFrame) -> pd.DataFrame:
    """``ros_rank_pos`` / ``ros_rank_all`` over the rows given (a whole league): the ranked players with a number, by
    points, ties by ``player_key``; NULL for everyone else."""
    pts = pd.to_numeric(d["ros_points"], errors="coerce")
    r = d.assign(_p=pts)[d["is_ranked"].fillna(False).astype(bool) & pts.notna()]
    r = r.sort_values(["_p", "player_key"], ascending=[False, True])
    d["ros_rank_pos"] = r.groupby("position").cumcount() + 1
    d["ros_rank_all"] = pd.Series(np.arange(1, len(r) + 1), index=r.index, dtype=float)
    return d


def _first(first: int, last: int, done: set[int]) -> int:
    while first < last and first in done:
        first += 1
    return first


def first_week(first: int, last: int, team: Any, gone: Over) -> int:
    """The first week of ``first`` … ``last`` that is not over for the team (``last`` when all are)."""
    return _first(first, last, {w for w, t in gone if t in (team, ALL)})


def _row(r: Mapping, done: set[int]) -> dict:
    """The columns that change when the weeks ``done`` leave a row's window."""
    first, last = int(r["from_week"]), int(r["last_week"])
    begin = _first(first, last, done)
    out: dict = {"from_week": begin}
    weeks = pairs(r.get("weeks_json"))
    left = [(w, p) for w, p in weeks if w not in done]
    if len(left) == len(weeks):
        return out
    known = r.get("ros_points") is not None and not pd.isna(r["ros_points"])      # withheld (out indefinitely): stays so
    sitting = _weeks(r.get("weeks_out"))
    games = [w for w, _ in left if w not in sitting]
    start = r.get("playoff_week_start")
    po = lambda w: start is not None and not pd.isna(start) and w >= int(start)   # noqa: E731
    pts = sum(p or 0.0 for _, p in left)
    val = known and bool(left)
    sd_of = dict(pairs(r.get("weeks_sd")))
    sds = [sd_of.get(w) for w, _ in left]
    sd = math.sqrt(sum(s * s for s in sds)) if val and all(s is not None for s in sds) else None
    out.update({
        "weeks_json": [[w, p] for w, p in left], "weeks_out": sorted(sitting - done), "ros_games": len(games),
        "ros_points": round(pts, 2) if val else None,
        "ros_points_per_game": round(pts / len(games), 2) if val and games else None,
        "ros_p10": None if sd is None else round(max(0.0, pts - Z80 * sd), 1),
        "ros_p90": None if sd is None else round(pts + Z80 * sd, 1),
        "playoff_games": sum(1 for w in games if po(w)),
        "playoff_points": round(sum(p or 0.0 for w, p in left if po(w)), 2) if val else None,
        "weeks_with_lines": max(0, int(r.get("weeks_with_lines") or 0) - (len(weeks) - len(left)))})
    return out


def with_games(rows: pd.DataFrame) -> pd.DataFrame:
    """The rows of players with a game left (a list has no line for the others: they have no number)."""
    return rows if rows.empty else rows[[bool(pairs(v)) for v in rows["weeks_json"]]]


def drop_over(rows: pd.DataFrame, gone: Over) -> pd.DataFrame:
    """Stored rest-of-season rows of ONE whole league with the games that are over left out: points, games, per game,
    range, playoffs, the window's first week, and the ranks among the rows given. ``weeks_sd`` ([[week, sd], ...]) and
    ``weeks_out`` are read when there; without ``weeks_sd`` a changed row has no range (unknown)."""
    if rows is None or rows.empty or not gone:
        return rows
    by_team: dict[str, set[int]] = {}
    for w, t in gone:
        by_team.setdefault(t, set()).add(w)
    changes = {}
    for i, r in zip(rows.index, rows.to_dict("records"), strict=True):
        done = by_team.get(r.get("team"), set()) | by_team.get(ALL, set())
        if done and int(r["from_week"]) <= max(done):
            changes[i] = _row(r, done)
    if not any(len(c) > 1 or c["from_week"] != rows.at[i, "from_week"] for i, c in changes.items()):
        return rows
    d = rows.copy()
    for c in {k for ch in changes.values() for k in ch} & (set(d.columns) | {"weeks_out"}):
        old = d[c] if c in d else pd.Series([None] * len(d), index=d.index, dtype=object)
        d[c] = pd.Series([changes[i][c] if c in changes.get(i, {}) else v for i, v in old.items()], index=d.index,
                         dtype=object if c in ("weeks_json", "weeks_out") else None)
    return ranks(d)
