"""The defense's absences as matchup evidence (plan UH-2, ``do1.0``): who is missing from the defense a quarterback or
a pass catcher faces, and what happened in games like it. **Display only**: no projection, lineup call or rank reads it.

The counts are ``ops.gx_team_week``'s own (UH-1, ``league_lab.game_picture``), never recounted here. The sizes are UH-1's
descriptive table, ``docs/evidence/uh1/effects.csv`` (the evidence files are not in the server's image, so the rows the
line can quote are kept here; ``tests/test_defense_out.py`` holds them equal to the file). docs/METRICS.md § "The
defense's absences".

Pure functions: the API reads the table and the names (by id), ``line`` says it.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Any, NamedTuple

METHOD = "do1.0"
SEASONS = "2017–2026"
POSITIONS = {"QB": "quarterbacks", "WR": "wide receivers", "TE": "tight ends"}   # no running backs: UH-1 found nothing
MANY = 3                                 # this many defensive starters missing is a situation of its own


class Effect(NamedTuple):
    """One row of effects.csv, outcome ``resid_<position>``: actual minus projected points of the players projected as
    starters, in games with the situation minus games without it. ``n`` = team-games with it; ``clear`` = the 95%
    interval leaves zero out."""

    n: int
    diff: float
    lo: float
    hi: float
    clear: bool


SITUATIONS = {   # key -> (effects.csv's situation, the defense in words)
    "corner": ("a starting corner out", "missing at least one starting corner"),
    "top_corner": ("the top corner out", "missing its top corner"),
    "top_rusher": ("the top pass rusher out", "missing its top pass rusher"),
    "many": ("3+ defensive starters out", "missing three or more starters"),
}
EFFECTS: dict[tuple[str, str], Effect] = {
    ("corner", "QB"): Effect(872, 1.6223, 0.7767, 2.4679, True),
    ("corner", "WR"): Effect(868, 0.8520, 0.3049, 1.3991, True),
    ("corner", "TE"): Effect(668, 0.6380, 0.0536, 1.2223, True),
    ("top_corner", "QB"): Effect(169, 1.5186, -0.1455, 3.1827, False),
    ("top_corner", "WR"): Effect(171, 0.6533, -0.4705, 1.7772, False),
    ("top_corner", "TE"): Effect(125, 0.0858, -1.0484, 1.2200, False),
    ("top_rusher", "QB"): Effect(218, 1.5243, 0.0544, 2.9942, True),
    ("top_rusher", "WR"): Effect(212, 0.4753, -0.5081, 1.4588, False),
    ("top_rusher", "TE"): Effect(162, -0.1521, -1.0852, 0.7810, False),
    ("many", "QB"): Effect(182, 2.3676, 0.5773, 4.1579, True),
    ("many", "WR"): Effect(185, 1.0199, -0.0832, 2.1229, False),
    ("many", "TE"): Effect(131, 0.8527, -0.3082, 2.0135, False),
}

TREATMENT = "History, not a change to his projection."
RULE = ("Starters are the eleven defenders with the most snaps in the team's last four games; missing means ruled out or "
        "doubtful, on a reserve list, or off the roster, as of the last data refresh.")
WEEK_SQL = """select team, report_known, d_out, d_cb_out, d_cb1_out, d_top_rusher_out, d_out_ids, d_cb_out_ids, d_cb1_id,
                     d_top_rusher_id, built_at
              from ops.gx_team_week where season = %s and week = %s"""


def _count(v: Any) -> int | None:
    """A count from the table; None for unknown (NULL / NaN), never 0."""
    return None if v is None or (isinstance(v, float) and math.isnan(v)) else int(v)


def _ids(v: Any) -> list[str]:
    return [x for x in v.split(",") if x] if isinstance(v, str) else []


def situations(row: Mapping[str, Any] | None) -> list[str]:
    """The situations a defense's week is in; [] when nothing is known (no report yet, its first game) or none applies."""
    if not row or not bool(row.get("report_known")) or _count(row.get("d_out")) is None:
        return []
    out = {"corner": (_count(row.get("d_cb_out")) or 0) >= 1, "top_corner": _count(row.get("d_cb1_out")) == 1,
           "top_rusher": _count(row.get("d_top_rusher_out")) == 1, "many": (_count(row.get("d_out")) or 0) >= MANY}
    return [k for k in SITUATIONS if out[k]]


def missing(row: Mapping[str, Any]) -> list[dict]:
    """[{gsis_id, role, starter}]: every missing starter, plus the top corner / top pass rusher when he is missing and
    not one of the eleven. The roled ones first."""
    starters, corners = _ids(row.get("d_out_ids")), set(_ids(row.get("d_cb_out_ids")))
    cb1 = row.get("d_cb1_id") if _count(row.get("d_cb1_out")) == 1 else None
    rusher = row.get("d_top_rusher_id") if _count(row.get("d_top_rusher_out")) == 1 else None
    role = {**dict.fromkeys(corners, "corner"), **({rusher: "top pass rusher"} if rusher else {}),
            **({cb1: "top corner"} if cb1 else {})}
    order = {"top corner": 0, "corner": 1, "top pass rusher": 2, None: 3}
    ids = dict.fromkeys([*starters, *(x for x in (cb1, rusher) if x)])
    return sorted(({"gsis_id": g, "role": role.get(g), "starter": g in starters} for g in ids),
                  key=lambda p: (order[p["role"]], p["gsis_id"]))


def pick(active: list[str], position: str) -> tuple[str, Effect] | None:
    """The one situation whose history is quoted: of those clear of zero for his position, the one seen in the most
    games (never the largest effect: with several to choose from, that would be the luckiest). None clear: the one seen
    in the most games, said as unclear. The sizes overlap and are never added up."""
    rows = [(k, EFFECTS[(k, position)]) for k in active if (k, position) in EFFECTS]
    return max(rows, key=lambda x: (x[1].clear, x[1].n)) if rows else None


def _signed(v: float) -> str:
    return f"{v:+.1f}".replace("-", "−")


def _join(xs: list[str]) -> str:
    return xs[0] if len(xs) == 1 else f"{', '.join(xs[:-1])} and {xs[-1]}"


def _who(people: list[dict], names: Mapping[str, str]) -> str:
    said = [names[p["gsis_id"]] + (f" ({p['role']})" if p["role"] else "") for p in people if names.get(p["gsis_id"])]
    rest = len(people) - len(said)              # an id without a name is counted, never guessed
    if rest:
        said.append(f"{rest} other{'s' if rest > 1 else ''}" if said else f"{rest} defender{'s' if rest > 1 else ''}")
    return _join(said)


def line(row: Mapping[str, Any] | None, position: str | None, opponent_name: str, names: Mapping[str, str]) -> dict | None:
    """The line for one player's matchup, or None: not a quarterback or pass catcher, no report yet, the defense's first
    game, or none of the four situations. ``row``: the opponent's ``ops.gx_team_week`` row for the week."""
    if position not in POSITIONS:
        return None
    active = situations(row)
    chosen = pick(active, position)
    if chosen is None:
        return None
    key, e = chosen
    people = missing(row)
    group, state = POSITIONS[position], SITUATIONS[key][1]
    sample = f"{e.n:,} team-games, {SEASONS}"
    if e.clear:
        history = (f"Against a defense {state}, {group} have finished {abs(e.diff):.1f} points "
                   f"{'better' if e.diff > 0 else 'worse'} against our projection than in other games ({sample}).")
    else:
        history = f"Against a defense {state}, {group} have shown no clear difference from our projection ({sample})."
    built = row.get("built_at")
    return {
        "method": METHOD,
        "starters_out": _count(row.get("d_out")), "corners_out": _count(row.get("d_cb_out")),
        "situations": active,
        "missing": [{**p, "name": names.get(p["gsis_id"])} for p in people],
        "effect": {"situation": key, "n": e.n, "points": round(e.diff, 1), "lo": round(e.lo, 1), "hi": round(e.hi, 1),
                   "clear": e.clear, "seasons": SEASONS},
        "who_words": f"{opponent_name} is without {_who(people, names)}.",
        "history_words": history, "treatment_words": TREATMENT,
        "detail": f"95% interval {_signed(e.lo)} to {_signed(e.hi)} points in reference scoring, players projected as starters. {RULE}",
        "built_at": built.isoformat() if hasattr(built, "isoformat") else None,
    }
