"""MX-3 (px1.0): the play log's six questions (docs/PLAY_EVIDENCE.md is the contract).

The rules, the words, the limits and the pure shaping: mart rows in, the contract's JSON out. ``trenches`` and
``coverage`` take a ``query`` callable (as ``league_lab.trenches.build`` does) and read each mart once; everything
they call is pure and tested on hand-built rows (``api/tests/test_mx3.py``).

* Windows: completed regular-season games of the target season before the target week. The league row is every team
  over the same weeks. Nothing is compared across seasons (FTN's coding moved between 2025 and 2026).
* Ratios are sums first (never an average of per-game rates); a rate without its minimum sample is ``None``, and so is
  anything the source did not publish. An unavailable number is never 0.
* A play is one event however many defenders were credited on it (two half sacks are one sack play).

**Research only.** What it never produces: a sack charged to a blocker, or a receiver assigned to a cornerback. The
play-by-play names who was *credited* with an event; it does not say who was beaten or who was covering. No
projection, lineup call, tone or rank reads this module or its marts (the test greps for it).
"""

from __future__ import annotations

import math
from collections.abc import Callable, Iterable
from datetime import date, datetime
from typing import Any

METHOD = "px1.0"
MARTS = ("mart_pass_rush_game", "mart_run_direction_game", "mart_pass_defense_deep_game", "mart_defender_pressure_game",
         "mart_defender_play_log", "mart_play_evidence_coverage")
NOTICE = "The play evidence is being built and appears after the next data refresh."

# ---- thresholds
MIN_DROPBACKS = 20        # a RushRow's rate_pct / sack_pct is None under this many dropbacks
MIN_RUNS_KNOWN = 5        # a RunCell's percentages and yards per carry are None under this many known rushes
MIN_GAMES = 3             # a section with fewer completed games than this is "thin" (numbers shown, no sentence)
MIN_DEEP_TARGETS = 10     # deep completion % and deep CPOE are None under this many deep targets / CPOE values
MIN_AIR_KNOWN = 20        # the deep rate is None under this many targets with known air yards
MIN_CHARTED_SACKS = 5     # the QB-fault sentence needs this many charted sacks
MAX_SACKS, MAX_RUSH_EVENTS, MAX_RUSHERS, MAX_BACKS, MAX_PLAYER_EVENTS, MAX_CORNERS = 40, 60, 12, 4, 30, 8

# ---- the keys, in the contract's order: (key, label, the mart's column prefix)
RUSHERS = (("four", "Four rushers", "r4"), ("five_plus", "Five or more", "r5"), ("three_or_fewer", "Three or fewer", "r3"))
BLITZ = (("blitz", "Blitz", "blitz"), ("no_blitz", "No blitz", "no_blitz"))
DIRECTIONS = (("left_end", "Left end"), ("left_tackle", "Left tackle"), ("left_guard", "Left guard"), ("middle", "Middle"),
              ("right_guard", "Right guard"), ("right_tackle", "Right tackle"), ("right_end", "Right end"))
DIRECTION_KEYS = tuple(k for k, _ in DIRECTIONS)
PASS_DIRECTIONS = (("left", "Left"), ("middle", "Middle"), ("right", "Right"))
BACK_POSITIONS = ("RB", "FB")

ROLES = ("sack", "half_sack", "interception", "pass_defense", "qb_hit")          # how an event lists its defenders
RUSH_ROLES = ("sack", "half_sack", "qb_hit")
BALL_ROLES = ("pass_defense", "interception")
QB_FAULT_STATES = ("qb_fault", "not_flagged", "uncharted")

# ---- the limits, printed with each output (docs/PLAY_EVIDENCE.md § "The limits, printed with each output": verbatim)
LIMITS = {
    "pass_rush": ("A blitz can still send four, so the two splits are separate. A recorded hit is only one kind of pressure. "
                  "A play with a hit and a sack counts once."),
    "rushers": ("Pressures can be credited to more than one player on a play, so they do not add up to the team's. "
                "No rate per rush: pass-rush snaps are not published."),
    "qb_fault": "Only charted sacks carry the flag. A sack without it is not the line's: nobody published whose it was.",
    "run_direction": ("The recorded direction is where the run went, which can differ from where it was designed to go. "
                      "It grades no lineman."),
    "disrupted": ("The credited defender may have tipped the ball or arrived in help; he is not shown as the man covering. "
                  "These are his credited plays, not a count of every throw his way."),
    "deep": "Team numbers, not any one defender's. An incompletion says nothing about why the throw missed.",
}

DEFINITIONS_TRENCHES = [
    {"term": "Dropback", "words": "A pass attempt, a sack or a scramble. Plays wiped out by a penalty are not counted."},
    {"term": "Hit or sack", "words": "A dropback with a sack or a recorded quarterback hit. One play counts once, however many defenders were credited."},
    {"term": "Charted dropback", "words": "A dropback FTN has charted with a count of pass rushers. Charting arrives after the play-by-play, so the newest games can be missing."},
    {"term": "Rushers and blitz", "words": "FTN's counts of pass rushers and of blitzers on the play. A blitz is any play with a blitzer; it can still send four."},
    {"term": "Pressures, hurries", "words": "Pro-Football-Reference's charting, by player and game. Empty where it has no row for him."},
    {"term": "Sack credit", "words": "The play-by-play's own credit: 1 for a sack, 0.5 for each half of a shared one."},
    {"term": "QB-fault sack", "words": "A sack FTN's charters flagged as the quarterback's own. Not flagged is not the same as charged to a blocker."},
    {"term": "Designed run", "words": "A rushing attempt that is not a scramble, a kneel or a two-point try."},
    {"term": "Successful run", "words": "A designed run with expected points added above zero, among runs where it is known."},
    {"term": "Stopped run", "words": "A designed run that gained nothing or lost yards."},
    {"term": "Direction", "words": "The play-by-play's recorded location and gap of the run. Runs up the middle have no gap."},
]
DEFINITIONS_COVERAGE = [
    {"term": "Deep throw", "words": "A target thrown 20 or more yards past the line of scrimmage. Throws with no recorded air yards are left out."},
    {"term": "Explosive completion", "words": "A completion that gained 20 or more yards, however far it was thrown."},
    {"term": "Completion over expected", "words": "Completion percentage minus the percentage expected from the throw's depth and situation (nflverse's model), in points."},
    {"term": "Credited pass defense", "words": "The play-by-play credits a defender who got a hand on the ball. An interception carries a credit too."},
    {"term": "Disrupted target", "words": "A target of his with a credited pass defense or interception. It names the credited defender, not who was covering."},
]
SOURCES = [
    {"key": "pbp", "label": "Play-by-play", "provider": "nflverse",
     "note": "Sacks, quarterback hits, pass defenses, interceptions and run directions as the league's play-by-play credits them."},
    {"key": "ftn", "label": "Charting", "provider": "FTN Data via nflverse (CC BY-SA 4.0)",
     "note": "Pass rushers, blitzers, contested throws and the quarterback-fault flag. Published after the play-by-play."},
    {"key": "pfr", "label": "Pressures and snaps", "provider": "Pro-Football-Reference via nflverse",
     "note": "Pressures, hurries, hits and sacks by defender and game; defensive snap counts."},
]

def _where(alias: str = "") -> str:
    a = f"{alias}." if alias else ""
    return f"{a}season = %s and {a}season_type = 'REG' and {a}week < %s"     # the window: this season, before the week


WHERE = _where()
COVERAGE_SQL = f"select season, week, dropbacks, dropbacks_ftn from analytics.mart_play_evidence_coverage where {WHERE}"
_RUSH_COLS = ", ".join(f"{p}_{c}" for _k, _l, p in (*RUSHERS, *BLITZ) for c in ("dropbacks", "hit_or_sack_plays", "sack_plays"))
PASS_RUSH_SQL = f"""select game_id, week, posteam, defteam, dropbacks, sack_plays, qb_hit_plays, hit_or_sack_plays, charted_dropbacks,
                           {_RUSH_COLS}, sacks_charted, sacks_qb_fault, sacks_uncharted
                    from analytics.mart_pass_rush_game where {WHERE}"""
RUN_SQL = f"""select game_id, week, posteam, defteam, direction, sum(attempts) as attempts, sum(epa_known) as epa_known,
                     sum(epa_positive) as epa_positive, sum(yards_known) as yards_known, sum(stopped) as stopped, sum(yards) as yards
              from analytics.mart_run_direction_game where {WHERE} group by game_id, week, posteam, defteam, direction"""
BACKS_SQL = f"""select r.rusher_player_id as gsis_id, max(p.player_name) as name, max(p.headshot_url) as headshot_url, r.direction,
                       sum(r.attempts) as attempts, sum(r.epa_known) as epa_known, sum(r.epa_positive) as epa_positive,
                       sum(r.yards_known) as yards_known, sum(r.stopped) as stopped, sum(r.yards) as yards
                from analytics.mart_run_direction_game as r
                left join analytics.dim_player as p on p.gsis_id = r.rusher_player_id
                where {_where("r")} and r.posteam = %s and r.rusher_position = any(%s) and r.rusher_player_id is not null
                group by r.rusher_player_id, r.direction"""
PRESSURE_SQL = f"""select d.gsis_id, d.game_id, d.week, d.team, d.opponent, d.player_name, d.position, d.pfr_pressures, d.pfr_hurries,
                          d.pfr_qb_hits, d.pfr_sacks, d.sack_credit, d.sack_plays, d.qb_hit_plays, d.defense_snaps, p.headshot_url
                   from analytics.mart_defender_pressure_game as d
                   left join analytics.dim_player as p on p.gsis_id = d.gsis_id
                   where {_where("d")} and d.team = %s"""


def _log_sql(pick: str) -> str:
    """Every credited role of the plays picked (a tipped interception shows both players), never a part of a play."""
    return f"""select l.* from analytics.mart_defender_play_log as l
               where {_where("l")} and (l.game_id, l.play_id) in (
                   select k.game_id, k.play_id from analytics.mart_defender_play_log as k where {_where("k")} and {pick})"""


RUSH_LOG_SQL = _log_sql("k.role = any(%s) and (k.defense = %s or k.offense = %s)")
BALL_LOG_SQL = _log_sql("k.role = any(%s) and (k.defender_id = any(%s) or k.target_id = %s)")
DEEP_SQL = f"""select game_id, week, defteam, pass_location, targets, air_known, deep_targets, deep_completions, deep_cpoe_sum,
                      deep_cpoe_n, completions, explosive_completions
               from analytics.mart_pass_defense_deep_game where {WHERE}"""
NAMES_SQL = "select gsis_id, player_name from analytics.dim_player where gsis_id = any(%s)"
# a receiver's own targets: the one read outside the six marts (none of them counts a target nobody was credited on)
TARGETS_SQL = f"""select count(*) filter (where targets is not null) as games, sum(targets) as targets
                  from analytics.fct_player_game where {WHERE} and gsis_id = %s"""


# ------------------------------------------------------------------------------------------------------- small helpers
def _n(v: Any) -> float | None:
    """A number, or None for NULL / NaN / a blank: an unavailable value is never 0."""
    if v is None:
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(f) or math.isinf(f) else f


def _i(v: Any) -> int | None:
    f = _n(v)
    return None if f is None else int(round(f))


def _b(v: Any) -> bool | None:
    """True / False, or None when unknown (NULL, NaN): unknown is not false."""
    if v is None or isinstance(v, bool):
        return v
    f = _n(v)
    return None if f is None else bool(f)


def _s(v: Any) -> str | None:
    return v if isinstance(v, str) and v else None


def _day(v: Any) -> str | None:
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return None
    if isinstance(v, datetime | date):
        return v.isoformat()[:10]
    s = str(v)[:10]
    return s if len(s) == 10 and s[4] == "-" else None


def total(rows: Iterable[dict], col: str) -> int | None:
    """The sum of a column over rows where it is known; None when no row knows it (never a made-up 0)."""
    have = [x for x in (_n(r.get(col)) for r in rows) if x is not None]
    return int(round(sum(have))) if have else None


def pct(num: Any, den: Any, minimum: int = 1) -> float | None:
    """0-100, one decimal, from sums; None without the minimum denominator."""
    a, b = _n(num), _n(den)
    return None if a is None or b is None or b <= 0 or b < minimum else round(100 * a / b, 1)


def status(games: int | None, enough: bool = True) -> str:
    if not games:
        return "missing"
    return "ready" if games >= MIN_GAMES and enough else "thin"


def _games(rows: Iterable[dict]) -> tuple[int, list[int]]:
    rows = list(rows)
    return len({r.get("game_id") for r in rows}), sorted({w for w in (_i(r.get("week")) for r in rows) if w is not None})


def records(df: Any) -> list[dict]:
    return [] if df is None or getattr(df, "empty", True) else df.to_dict("records")


def through(rows: list[dict], season: int | None) -> tuple[dict | None, dict | None]:
    """(``through``, ``charted_through``): the newest week of the window with dropbacks / with FTN-charted dropbacks."""
    def newest(col: str) -> dict | None:
        ws = [w for w in (_i(r.get("week")) for r in rows if (_n(r.get(col)) or 0) > 0) if w is not None]
        return {"season": season, "week": max(ws)} if ws and season is not None else None
    return newest("dropbacks"), newest("dropbacks_ftn")


# ------------------------------------------------------------------------------------------------------- Q1, Q3: rush rows
def rush_row(key: str, label: str, prefix: str, rows: list[dict]) -> dict:
    d, h, s = (total(rows, f"{prefix}_{c}") for c in ("dropbacks", "hit_or_sack_plays", "sack_plays"))
    return {"key": key, "label": label, "dropbacks": d, "hit_or_sack_plays": h, "sack_plays": s,
            "rate_pct": pct(h, d, MIN_DROPBACKS), "sack_pct": pct(s, d, MIN_DROPBACKS)}


def rush_table(rows: list[dict]) -> dict:
    return {"by_rushers": [rush_row(k, lab, p, rows) for k, lab, p in RUSHERS],
            "by_blitz": [rush_row(k, lab, p, rows) for k, lab, p in BLITZ],
            "dropbacks": total(rows, "dropbacks"), "charted_dropbacks": total(rows, "charted_dropbacks")}


def _rush_side(team: str | None, mine: list[dict], league: list[dict]) -> dict:
    games, weeks = _games(mine)
    t = rush_table(mine)
    return {"status": status(games, (t["charted_dropbacks"] or 0) >= MIN_DROPBACKS), "team": team, "games": games, "weeks": weeks,
            "dropbacks": t["dropbacks"], "charted_dropbacks": t["charted_dropbacks"],
            "by_rushers": t["by_rushers"], "by_blitz": t["by_blitz"], "league": rush_table(league)}


BLITZ_IS_FIVE = ("In this season's charting a blitz is marked on nearly every play with five or more rushers and almost no other, "
                 "so the two splits are nearly the same. A recorded hit is only one kind of pressure. "
                 "A play with a hit and a sack counts once.")


def rush_limit(side: dict) -> str:
    """The contract's line, unless the league's blitz row is its five-or-more row (FTN's 2026 coding): then say that."""
    lg = side.get("league") or {}
    five = next((r["dropbacks"] for r in lg.get("by_rushers") or [] if r["key"] == "five_plus"), None)
    blitz = next((r["dropbacks"] for r in lg.get("by_blitz") or [] if r["key"] == "blitz"), None)
    if five and blitz and abs(five - blitz) <= 0.01 * max(five, blitz):
        return BLITZ_IS_FIVE
    return LIMITS["pass_rush"]


def _one(v: float) -> str:
    return f"{v:.1f}"


def pass_rush_words(team: str, side: dict) -> str | None:
    """One factual sentence on the four-rusher row, or None (thin, or under the minimum)."""
    four = side["by_rushers"][0]
    if side["status"] != "ready" or four["rate_pct"] is None:
        return None
    lg = side["league"]["by_rushers"][0]["rate_pct"]
    s = f"{team} hit or sacked the quarterback on {_one(four['rate_pct'])}% of {four['dropbacks']:,} charted dropbacks with four rushers"
    return f"{s}; the league did on {_one(lg)}%." if lg is not None else f"{s}."


def pass_rush(defense: str | None, rows: list[dict]) -> dict:
    """Q1: the defense's dropbacks faced, by rushers sent and by blitz, beside the league's over the same weeks."""
    side = _rush_side(defense, [r for r in rows if defense and r.get("defteam") == defense], rows)
    return {**side, "words": pass_rush_words(defense, side) if defense else None, "limit": rush_limit(side)}


def fault_counts(rows: list[dict]) -> dict:
    """Three states, never two: a sack FTN has not charted is ``uncharted``, and never ``not_flagged``."""
    sacks, charted, fault, unch = (total(rows, c) for c in ("sack_plays", "sacks_charted", "sacks_qb_fault", "sacks_uncharted"))
    if unch is None and sacks is not None and charted is not None:
        unch = sacks - charted
    return {"sacks": sacks, "charted": charted, "qb_fault": fault,
            "not_flagged": None if charted is None or fault is None else charted - fault, "uncharted": unch}


def fault_words(team: str, mine: dict, league: dict) -> str | None:
    if not mine["charted"] or mine["charted"] < MIN_CHARTED_SACKS or mine["qb_fault"] is None:
        return None
    s = f"The charting flagged {mine['qb_fault']} of {team}'s {mine['charted']} charted sacks as the quarterback's own"
    if mine["uncharted"]:
        s += f"; {mine['uncharted']} more {'is' if mine['uncharted'] == 1 else 'are'} not charted yet"
    lg = pct(league["qb_fault"], league["charted"], MIN_CHARTED_SACKS)
    return f"{s}. Across the league it flagged {_one(lg)}% of charted sacks." if lg is not None else f"{s}."


def protection(offense: str | None, rows: list[dict], sacks: list[dict]) -> dict:
    """The same table for the offense's own dropbacks, and Q3: whose sacks were they, as far as anyone published."""
    mine = [r for r in rows if offense and r.get("posteam") == offense]
    side = _rush_side(offense, mine, rows)
    f, lg = fault_counts(mine), fault_counts(rows)
    words = fault_words(offense, f, lg) if offense and side["status"] == "ready" else None
    return {**side, "qb_fault": {**f, "league": lg, "words": words, "limit": LIMITS["qb_fault"]},
            "sacks": sacks[:MAX_SACKS], "limit": rush_limit(side)}


# ------------------------------------------------------------------------------------------------------- Q2: rushers
_PFR = (("pressures", "pfr_pressures"), ("hurries", "pfr_hurries"), ("qb_hits", "pfr_qb_hits"))


def _halves(rows: Iterable[dict], col: str) -> float | None:
    """A sum of sacks (a shared one is 0.5 each), to one decimal; None when no row knows it."""
    have = [x for x in (_n(r.get(col)) for r in rows) if x is not None]
    return round(sum(have), 1) if have else None


def rusher_rows(rows: list[dict]) -> list[dict]:
    """One row per defender from his games for this team: PFR's charting (None where it has no row for him) beside
    the play-by-play's credits. Only players with a pressure, hit or sack figure; most pressures first (unknown last)."""
    by: dict[str, list[dict]] = {}
    for r in rows:
        if isinstance(r.get("gsis_id"), str):
            by.setdefault(r["gsis_id"], []).append(r)
    out = []
    for g, rs in by.items():
        rs = sorted(rs, key=lambda r: (_i(r.get("week")) or 0))
        row = {"gsis_id": g, "name": next((_s(r.get("player_name")) for r in rs if _s(r.get("player_name"))), None),
               "headshot_url": next((_s(r.get("headshot_url")) for r in rs if _s(r.get("headshot_url"))), None),
               "position": next((_s(r.get("position")) for r in reversed(rs) if _s(r.get("position"))), None),
               "games": len({r.get("game_id") for r in rs}),
               # the games PFR has charted for him: its totals below are sums over these only (PFR lags the play-by-play)
               "pfr_games": len({r.get("game_id") for r in rs if any(_n(r.get(c)) is not None for _, c in (*_PFR, ("sacks", "pfr_sacks")))}),
               **{k: total(rs, c) for k, c in _PFR}, "sacks": _halves(rs, "pfr_sacks"),
               "sack_credit": _halves(rs, "sack_credit"), "qb_hit_plays": total(rs, "qb_hit_plays"),
               "by_game": [{"week": _i(r.get("week")), "opponent": _s(r.get("opponent")),
                            **{k: _i(r.get(c)) for k, c in _PFR}, "sacks": _n(r.get("pfr_sacks")),
                            "sack_credit": _n(r.get("sack_credit")), "qb_hit_plays": _i(r.get("qb_hit_plays")),
                            "snaps": _i(r.get("defense_snaps"))} for r in rs]}
        if any(row[k] for k in ("pressures", "hurries", "qb_hits", "sacks", "sack_credit", "qb_hit_plays")):
            out.append(row)

    def order(r: dict):
        p = r["pressures"]
        return (p is None, -(p or 0), -(r["sack_credit"] or 0), -(r["qb_hit_plays"] or 0), r["name"] or "", r["gsis_id"])
    return sorted(out, key=order)[:MAX_RUSHERS]


def rushers(defense: str | None, rush_rows: list[dict], pressure_rows: list[dict], events: list[dict]) -> dict:
    """Q2: is one rusher driving it? The team's totals are plays of its own games, never a sum of the players' rows."""
    mine = [r for r in rush_rows if defense and r.get("defteam") == defense]
    games, weeks = _games(mine)
    rows = rusher_rows([r for r in pressure_rows if defense and r.get("team") == defense])
    return {"status": status(games, bool(rows)), "team": defense, "games": games, "weeks": weeks,
            "team_sack_plays": total(mine, "sack_plays"), "team_hit_or_sack_plays": total(mine, "hit_or_sack_plays"),
            "rows": rows, "events": events[:MAX_RUSH_EVENTS], "limit": LIMITS["rushers"]}


# ------------------------------------------------------------------------------------------------------- Q4: run direction
def run_cell(key: str, rows: list[dict]) -> dict:
    a = total(rows, "attempts") or 0
    ek, yk = total(rows, "epa_known") or 0, total(rows, "yards_known") or 0
    yards = total(rows, "yards")
    return {"key": key, "attempts": a,
            "success_n": 0 if not a else total(rows, "epa_positive") if ek else None, "success_pct": pct(total(rows, "epa_positive"), ek, MIN_RUNS_KNOWN),
            "stopped_n": 0 if not a else total(rows, "stopped") if yk else None, "stopped_pct": pct(total(rows, "stopped"), yk, MIN_RUNS_KNOWN),
            "yards_per_carry": None if yards is None or yk < MIN_RUNS_KNOWN else round(yards / yk, 1)}


def run_cells(rows: list[dict]) -> list[dict]:
    """A cell for every direction, in the fixed order, even with no attempt. ``unknown`` has no cell."""
    return [run_cell(k, [r for r in rows if r.get("direction") == k]) for k in DIRECTION_KEYS]


def _attempts(rows: list[dict]) -> int | None:
    return total(rows, "attempts")


def unlocated(rows: list[dict]) -> int | None:
    """Designed rushes with no recorded direction; None when the team has no rushes at all (not a 0)."""
    return None if not rows else total([r for r in rows if r.get("direction") not in DIRECTION_KEYS], "attempts") or 0


def backs(rows: list[dict]) -> list[dict]:
    by: dict[str, list[dict]] = {}
    for r in rows:
        if isinstance(r.get("gsis_id"), str):
            by.setdefault(r["gsis_id"], []).append(r)
    out = [{"gsis_id": g, "name": next((_s(r.get("name")) for r in rs if _s(r.get("name"))), None),
            "headshot_url": next((_s(r.get("headshot_url")) for r in rs if _s(r.get("headshot_url"))), None),
            "attempts": _attempts(rs) or 0, "cells": run_cells(rs)} for g, rs in by.items()]
    out = [b for b in out if b["attempts"] > 0]
    return sorted(out, key=lambda b: (-b["attempts"], b["name"] or "", b["gsis_id"]))[:MAX_BACKS]


def run_direction(offense: str | None, defense: str | None, rows: list[dict], back_rows: list[dict]) -> dict:
    """Q4: where the offense ran and what the defense allowed there, beside the league. It grades no lineman."""
    off = [r for r in rows if offense and r.get("posteam") == offense]
    dfn = [r for r in rows if defense and r.get("defteam") == defense]
    go, gd = _games(off)[0], _games(dfn)[0]
    st = "missing" if not go and not gd else "ready" if min(go, gd) >= MIN_GAMES else "thin"
    return {"status": st, "games": {"offense": go, "defense": gd},
            "directions": [{"key": k, "label": lab} for k, lab in DIRECTIONS],
            "backs": backs(back_rows),
            "offense": {"team": offense, "attempts": _attempts(off), "cells": run_cells(off)},
            "defense": {"team": defense, "attempts": _attempts(dfn), "cells": run_cells(dfn)},
            "league": {"attempts": _attempts(rows), "cells": run_cells(rows)},
            "unlocated": {"offense": unlocated(off), "defense": unlocated(dfn)},
            "limit": LIMITS["run_direction"]}


# ------------------------------------------------------------------------------------------------------- events
EVENT_KEYS = ("game_id", "play_id", "season", "week", "date", "offense", "defense", "qtr", "clock", "down", "ydstogo", "kind",
              "text", "defenders", "target", "qb", "outcome", "air_yards", "charted", "qb_fault")


def _kind(roles: set[str]) -> str:
    """The play's strongest event: sack > interception > pass_defense > qb_hit."""
    if roles & {"sack", "half_sack"}:
        return "sack"
    return "interception" if "interception" in roles else "pass_defense" if "pass_defense" in roles else "qb_hit"


def _outcome(r: dict, sack: bool) -> str | None:
    if sack:
        return "sack"
    if _b(r.get("is_interception")):
        return "intercepted"
    if _b(r.get("is_complete")):
        return "complete"
    if _b(r.get("is_scramble")):
        return "scramble"
    # a throw that fell incomplete names a target or an air distance; a hit with neither is left unknown
    if _b(r.get("is_complete")) is False and (_s(r.get("target_id")) or _n(r.get("air_yards")) is not None):
        return "incomplete"
    return None


def events(rows: list[dict]) -> list[dict]:
    """One event per play from the play log's role rows (grain game, play, role, slot), newest first. Every credited
    defender of the play is in ``defenders``; a sack nobody was credited with keeps one defender with a null id."""
    by: dict[tuple, list[dict]] = {}
    for r in rows:
        if r.get("role") in ROLES and r.get("game_id") is not None and r.get("play_id") is not None:
            by.setdefault((r["game_id"], _i(r["play_id"])), []).append(r)
    out = []
    for (game, play), rs in by.items():
        rs = sorted(rs, key=lambda r: (ROLES.index(r["role"]), _i(r.get("slot")) or 0))
        r = rs[0]
        roles = {x["role"] for x in rs}
        kind = _kind(roles)
        sack = kind == "sack" or bool(_b(r.get("is_sack")))
        ftn = bool(_b(r.get("has_ftn")))
        seen, defenders = set(), []
        for x in rs:
            k = (x["role"], _s(x.get("defender_id")), _i(x.get("slot")))
            if k in seen:
                continue
            seen.add(k)
            c = _n(x.get("credit"))
            defenders.append({"gsis_id": _s(x.get("defender_id")), "name": _s(x.get("defender_name")) if _s(x.get("defender_id")) else None,
                              "role": x["role"], "credit": c if c is not None else (0.5 if x["role"] == "half_sack" else 1.0)})
        fault = None
        if sack:
            fault = r.get("qb_fault") if ftn and r.get("qb_fault") in QB_FAULT_STATES else "uncharted"
        out.append({
            "game_id": game, "play_id": play, "season": _i(r.get("season")), "week": _i(r.get("week")), "date": _day(r.get("game_date")),
            "offense": _s(r.get("offense")), "defense": _s(r.get("defense")), "qtr": _i(r.get("qtr")), "clock": _s(r.get("clock")),
            "down": _i(r.get("down")), "ydstogo": _i(r.get("ydstogo")), "kind": kind, "text": _s(r.get("description")),
            "defenders": defenders,
            "target": ({"gsis_id": r["target_id"], "name": _s(r.get("target_name")), "position": _s(r.get("target_position"))}
                       if _s(r.get("target_id")) else None),
            "qb": {"gsis_id": r["qb_id"], "name": _s(r.get("qb_name"))} if _s(r.get("qb_id")) else None,
            "outcome": _outcome(r, sack), "air_yards": _i(r.get("air_yards")),
            "charted": ({"rushers": _i(r.get("n_pass_rushers")), "blitzers": _i(r.get("n_blitzers")),
                         "contested": _b(r.get("is_contested_ball"))} if ftn else None),
            "qb_fault": fault})
    return sorted(out, key=lambda e: (e["season"] or 0, e["week"] or 0, e["date"] or "", e["game_id"], e["play_id"] or 0), reverse=True)


def _has(e: dict, roles: Iterable[str], gsis: str | None = None) -> bool:
    roles = set(roles)
    return any(d["role"] in roles and (gsis is None or d["gsis_id"] == gsis) for d in e["defenders"])


# ------------------------------------------------------------------------------------------------------- Q6: deep ball
def _deep_numbers(rows: list[dict], team_games: int) -> dict:
    air, deep, dc = total(rows, "air_known"), total(rows, "deep_targets"), total(rows, "deep_completions")
    n = total(rows, "deep_cpoe_n")
    cs = [x for x in (_n(r.get("deep_cpoe_sum")) for r in rows) if x is not None]
    ex = total(rows, "explosive_completions")
    return {"targets": total(rows, "targets"), "air_known": air, "deep_targets": deep, "deep_rate_pct": pct(deep, air, MIN_AIR_KNOWN),
            "deep_completions": dc, "deep_completion_pct": pct(dc, deep, MIN_DEEP_TARGETS),
            "deep_cpoe": round(sum(cs) / n, 1) + 0.0 if cs and n and n >= MIN_DEEP_TARGETS else None, "deep_cpoe_n": n,
            "explosive_completions": ex, "explosive_per_game": round(ex / team_games, 1) if ex is not None and team_games else None}


def deep_words(team: str, mine: dict, league: dict) -> str | None:
    if mine["deep_completion_pct"] is None:
        return None
    s = (f"{team} allowed {mine['deep_completions']} completions on {mine['deep_targets']} throws of 20 or more air yards "
         f"({_one(mine['deep_completion_pct'])}%)")
    lg = league["deep_completion_pct"]
    return f"{s}; the league allowed {_one(lg)}%." if lg is not None else f"{s}."


def deep(defense: str | None, rows: list[dict]) -> dict:
    """Q6: what the defense allowed on throws of 20 or more air yards, and explosive completions, beside the league."""
    mine = [r for r in rows if defense and r.get("defteam") == defense]
    games, weeks = _games(mine)
    nums = _deep_numbers(mine, games)
    league = _deep_numbers(rows, len({(r.get("game_id"), r.get("defteam")) for r in rows}))
    st = status(games)
    return {"status": st, "team": defense, "games": games, "weeks": weeks, **nums,
            "by_direction": [{"key": k, "label": lab,
                              **{c: total([r for r in mine if r.get("pass_location") == k], c)
                                 for c in ("deep_targets", "deep_completions", "explosive_completions")}} for k, lab in PASS_DIRECTIONS],
            "league": league, "words": deep_words(defense, nums, league) if defense and st == "ready" else None, "limit": LIMITS["deep"]}


# ------------------------------------------------------------------------------------------------------- Q5: disrupted targets
def receiver(gsis_id: str, name: str | None, targets: int | None, games: int | None, evs: list[dict], defense: str | None) -> dict:
    """Q5: his targets a defender was credited on (a pass defense or an interception). ``evs`` are the events of the
    ball-role plays in the window; ``targets`` and ``games`` his own, or None when unknown."""
    mine = [e for e in evs if (e["target"] or {}).get("gsis_id") == gsis_id and _has(e, BALL_ROLES)]
    return {"status": "missing" if targets is None else status(games),
            "gsis_id": gsis_id, "name": name, "targets": targets, "disrupted": None if targets is None else len(mine),
            "events": [{**e, "vs_defense": bool(defense) and e["defense"] == defense} for e in mine[:MAX_PLAYER_EVENTS]],
            "limit": LIMITS["disrupted"]}


def corner(gsis_id: str, name: str | None, evs: list[dict] | None) -> dict:
    """A defender's credited plays on the ball. ``evs`` None: not loaded on this copy (counts unknown, never 0)."""
    if evs is None:
        return {"gsis_id": gsis_id, "name": name, "pass_defense_plays": None, "interception_plays": None, "events": []}
    mine = [e for e in evs if _has(e, BALL_ROLES, gsis_id)]
    return {"gsis_id": gsis_id, "name": name,
            "pass_defense_plays": sum(1 for e in mine if _has(e, ("pass_defense",), gsis_id)),
            "interception_plays": sum(1 for e in mine if _has(e, ("interception",), gsis_id)),
            "events": mine[:MAX_PLAYER_EVENTS]}


# ------------------------------------------------------------------------------------------------------- the two answers
def shape_trenches(*, season: int | None, week: int | None, game_id: str, offense: str | None, defense: str | None,
                   coverage: list[dict] = (), rush: list[dict] = (), runs: list[dict] = (), back_rows: list[dict] = (),
                   pressure: list[dict] = (), log: list[dict] = (), notice: str | None = None) -> dict:
    """The trenches answer from rows. No rows at all (the marts are not on this copy): every section ``missing``."""
    rush, runs, log = list(rush), list(runs), list(log)
    evs = events(log)
    thr, charted = through(list(coverage), season)
    return {"version": METHOD, "season": season, "week": week, "game_id": game_id, "offense": offense, "defense": defense,
            "research_only": True, "notice": notice, "through": thr, "charted_through": charted,
            "pass_rush": pass_rush(defense, rush),
            "protection": protection(offense, rush, [e for e in evs if e["kind"] == "sack" and e["offense"] == offense]),
            "rushers": rushers(defense, rush, list(pressure), [e for e in evs if e["defense"] == defense and _has(e, RUSH_ROLES)]),
            "run_direction": run_direction(offense, defense, runs, list(back_rows)),
            "definitions": DEFINITIONS_TRENCHES, "sources": SOURCES}


def shape_coverage(*, season: int | None, week: int | None, defense: str | None, receiver_id: str | None = None,
                   corner_ids: Iterable[str] = (), coverage: list[dict] = (), deep_rows: list[dict] = (),
                   log: list[dict] | None = (), names: dict[str, str] | None = None, targets: int | None = None,
                   target_games: int | None = None, notice: str | None = None) -> dict:
    """The coverage answer from rows. ``log`` None: the play log is not on this copy (counts unknown, not 0)."""
    names = names or {}
    evs = None if log is None else events(list(log))
    thr, charted = through(list(coverage), season)
    rec = None
    if receiver_id:
        rec = receiver(receiver_id, names.get(receiver_id), targets if evs is not None else None, target_games, evs or [], defense)
    return {"version": METHOD, "season": season, "week": week, "defense": defense, "research_only": True, "notice": notice,
            "through": thr, "charted_through": charted,
            "deep": deep(defense, list(deep_rows)),
            "receiver": rec,
            "corners": {g: corner(g, names.get(g), evs) for g in corner_ids},
            "definitions": DEFINITIONS_COVERAGE, "sources": SOURCES}


def corner_ids(raw: str | Iterable[str] | None) -> list[str]:
    """The ``corners`` parameter: gsis ids as strings, in the order given, no repeats, at most ``MAX_CORNERS``."""
    parts = raw.split(",") if isinstance(raw, str) else list(raw or [])
    out: list[str] = []
    for p in parts:
        p = p.strip() if isinstance(p, str) else ""
        if p and len(p) <= 20 and p not in out:
            out.append(p)
    return out[:MAX_CORNERS]


Query = Callable[..., Any]


def trenches(query: Query, *, season: int, week: int, game_id: str, offense: str, defense: str) -> dict:
    """Six reads, each batched (the league's rows carry both teams'), none per row."""
    w = (int(season), int(week))
    return shape_trenches(
        season=int(season), week=int(week), game_id=game_id, offense=offense, defense=defense,
        coverage=records(query(COVERAGE_SQL, w)), rush=records(query(PASS_RUSH_SQL, w)), runs=records(query(RUN_SQL, w)),
        back_rows=records(query(BACKS_SQL, (*w, offense, list(BACK_POSITIONS)))),
        pressure=records(query(PRESSURE_SQL, (*w, defense))),
        log=records(query(RUSH_LOG_SQL, (*w, *w, list(RUSH_ROLES), defense, offense))))


def coverage(query: Query, *, season: int, week: int, defense: str, receiver_id: str | None = None,
             corners: Iterable[str] = ()) -> dict:
    """At most five reads: the coverage report, the league's deep rows, and (when players are named) one read of the
    play log for all of them, one of their names, one of the receiver's own targets."""
    w = (int(season), int(week))
    ids = corner_ids(corners)
    who = [*ids, *([receiver_id] if receiver_id and receiver_id not in ids else [])]
    log, names, targets, games = [], {}, None, None
    if who:
        log = records(query(BALL_LOG_SQL, (*w, *w, list(BALL_ROLES), ids, receiver_id or "")))
        names = {r["gsis_id"]: r["player_name"] for r in records(query(NAMES_SQL, (who,))) if _s(r.get("player_name"))}
    if receiver_id:
        t = records(query(TARGETS_SQL, (*w, receiver_id)))
        games = _i(t[0].get("games")) if t else None
        targets = (_i(t[0].get("targets")) if games else None) if t else None
    return shape_coverage(season=int(season), week=int(week), defense=defense, receiver_id=receiver_id, corner_ids=ids,
                          coverage=records(query(COVERAGE_SQL, w)), deep_rows=records(query(DEEP_SQL, w)), log=log, names=names,
                          targets=targets, target_games=games)
