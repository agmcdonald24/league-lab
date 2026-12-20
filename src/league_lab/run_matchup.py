"""Run matchup (rm1.0, Build B): "Can my back find room on the ground this week, and how much of his role depends on it?"

Pure functions over the rows of ``analytics.mart_rb_run_unit_window`` (every team's offense and defense on RB carries
before a target week), ``analytics.mart_rb_run_matchup`` (the two sides of each scheduled game) and
``analytics.mart_rb_run_player_window`` (a back's share of his team's eligible carries). No database, no clock: the API
(``api/league_lab_api/run_matchup.py``) reads the marts and calls these. docs/METRICS.md § "Run matchup (rm1.0)".

Three labels stay apart on every screen: **Fantasy points allowed to RBs** (defense vs position, the matchup tone, in
the projection), **Run matchup** (this module: how the offense and the defense did on RB carries; research only) and
**Player role** (his share of the carries). The call is a *provisional display rule*, versioned, with its supporting
numbers — not a validated prediction weight:

* a unit qualifies with >= 3 games, >= 50 eligible carries and >= 80% PFR contact coverage, and no final game in its
  window missing play-by-play; a unit below that keeps its raw numbers and has no call;
* each qualified unit's yards before contact per covered PFR carry and stuffed rate (gain <= 0 per eligible carry)
  are shrunk toward the league rate with 50 equivalent carries, then ranked among the qualified units of the same
  side (>= 24 comparable teams, else no call); the orientation is the runner's in both columns: more yards before
  contact (created or allowed) and fewer stuffs (suffered or forced) favour the back;
* a unit favours rushing only when both indicators are in the runner-friendly top third; both units must favour it
  for "Room to run"; the mirror (both in the bottom third, both units) is "Tough on the ground"; anything else is
  "Mixed", with the facts that disagree. Unrounded values throughout; thresholds are never relaxed to fill a list.
"""

from __future__ import annotations

import math
from typing import Any

VERSION = "rm1.0"
LABEL = "Run matchup"
FPA_LABEL = "Fantasy points allowed to RBs"
ROLE_LABEL = "Player role"
IN_PROJECTION = False            # nothing in the projection reads these marts (asserted by tests/test_run_matchup.py)

MIN_GAMES = 3
MIN_CARRIES = 50
MIN_COVERAGE = 0.80
MIN_TEAMS = 24
PRIOR_CARRIES = 50.0
TOP_THIRD = 2.0 / 3.0
BOTTOM_THIRD = 1.0 / 3.0
MIN_PROJECTED_CARRIES = 8.0      # My Week's "Matchup to watch": a meaningful rushing role
THIN_TOUCHES = 10                # a back with fewer carries + targets in the window: "too thin to say"

WINDOWS = {"last6": "Last six games", "season": "Season to date"}
DEFAULT_WINDOW = "last6"
CALLS = {"room_to_run": "Room to run", "tough_on_the_ground": "Tough on the ground", "mixed": "Mixed"}
SIDES = ("offense", "defense")
METRIC_WORDS = {
    "ybc": "space before contact",
    "stuff": "stopped at or behind the line",
    "success": "rushing success",
    "short_yardage": "short yardage (1-2 to go)",
    "inside_stuff": "stuffed inside",
    "outside_stuff": "stuffed outside",
}
RULES = {"min_games": MIN_GAMES, "min_carries": MIN_CARRIES, "min_coverage": MIN_COVERAGE, "min_teams": MIN_TEAMS,
         "prior_carries": PRIOR_CARRIES, "top_third": TOP_THIRD, "bottom_third": BOTTOM_THIRD,
         "words": ("Provisional display rule rm1.0, not a validated prediction weight: each side needs 3 games, 50 "
                   "eligible RB carries and 80% yards-before-contact coverage; rates shrunk toward the league with 50 "
                   "carries, ranked among at least 24 comparable teams; both indicators in the runner-friendly top "
                   "third for both units = Room to run, both in the bottom third for both = Tough on the ground, "
                   "else Mixed.")}
NOT_OL_WORDS = ("Yards before contact measure where the back was first hit: blocking, the back, the scheme, the box and "
                "the game situation together. They do not grade a lineman.")


# ------------------------------------------------------------------------------------------------- numbers
def num(x: Any) -> float | None:
    """A finite float, or None (NULL, NaN, text) — unknown is never 0."""
    if x is None or isinstance(x, bool):
        return None
    try:
        f = float(x)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def ratio(n: Any, d: Any) -> float | None:
    """n / d, summed first by the caller; None with an unknown side or a zero denominator."""
    a, b = num(n), num(d)
    if a is None or b is None or b == 0:
        return None
    return a / b


def shrink(n: Any, d: Any, league_rate: float | None, prior: float = PRIOR_CARRIES) -> float | None:
    """(n + prior x league) / (d + prior): the rate pulled toward the league with ``prior`` equivalent carries."""
    a, b = num(n), num(d)
    if a is None or b is None or league_rate is None:
        return None
    return (a + prior * league_rate) / (b + prior)


def percentile(value: float, values: list[float]) -> float | None:
    """Mid-rank percentile in [0, 1] of ``value`` among ``values`` (which contain it): (below + (ties - 1) / 2) / (n - 1).
    Equal values get the same percentile (ties are never broken by order)."""
    n = len(values)
    if n < 2:
        return None
    below = sum(1 for v in values if v < value)
    equal = sum(1 for v in values if v == value)
    return (below + (equal - 1) / 2.0) / (n - 1)


def third(pct: float | None) -> str | None:
    """'friendly' (runner-friendly top third) · 'tough' (bottom third) · 'middle' · None."""
    if pct is None:
        return None
    if pct >= TOP_THIRD:
        return "friendly"
    if pct <= BOTTOM_THIRD:
        return "tough"
    return "middle"


# ------------------------------------------------------------------------------------------------- one unit
def league_rates(r: dict) -> dict[str, dict]:
    """The league baseline of a row (``league_*``): every eligible carry / covered PFR record before the cutoff."""
    return {
        "ybc": {"value": ratio(r.get("league_pfr_ybc"), r.get("league_pfr_carries")),
                "num": num(r.get("league_pfr_ybc")), "den": num(r.get("league_pfr_carries"))},
        "stuff": {"value": ratio(r.get("league_stuffs"), r.get("league_carries")),
                  "num": num(r.get("league_stuffs")), "den": num(r.get("league_carries"))},
        "success": {"value": ratio(r.get("league_successes"), r.get("league_epa_carries")),
                    "num": num(r.get("league_successes")), "den": num(r.get("league_epa_carries"))},
        "short_yardage": {"value": ratio(r.get("league_short_yardage_conv"), r.get("league_short_yardage_att")),
                          "num": num(r.get("league_short_yardage_conv")), "den": num(r.get("league_short_yardage_att"))},
        "inside_stuff": {"value": ratio(r.get("league_inside_stuffs"), r.get("league_inside_carries")),
                         "num": num(r.get("league_inside_stuffs")), "den": num(r.get("league_inside_carries"))},
        "outside_stuff": {"value": ratio(r.get("league_outside_stuffs"), r.get("league_outside_carries")),
                          "num": num(r.get("league_outside_stuffs")), "den": num(r.get("league_outside_carries"))},
    }


def unit_metrics(r: dict, prefix: str = "") -> dict[str, dict]:
    """A unit's rates from its summed numerators and denominators (``prefix`` 'off_' / 'def_' on a matchup row)."""
    g = lambda k: r.get(prefix + k)  # noqa: E731
    return {
        "ybc": {"value": ratio(g("pfr_ybc"), g("pfr_carries")), "num": num(g("pfr_ybc")), "den": num(g("pfr_carries"))},
        "stuff": {"value": ratio(g("stuffs"), g("carries")), "num": num(g("stuffs")), "den": num(g("carries"))},
        "success": {"value": ratio(g("successes"), g("epa_carries")), "num": num(g("successes")),
                    "den": num(g("epa_carries"))},
        "short_yardage": {"value": ratio(g("short_yardage_conv"), g("short_yardage_att")),
                          "num": num(g("short_yardage_conv")), "den": num(g("short_yardage_att"))},
        "inside_stuff": {"value": ratio(g("inside_stuffs"), g("inside_carries")), "num": num(g("inside_stuffs")),
                         "den": num(g("inside_carries"))},
        "outside_stuff": {"value": ratio(g("outside_stuffs"), g("outside_carries")), "num": num(g("outside_stuffs")),
                          "den": num(g("outside_carries"))},
    }


def unit_reasons(r: dict, prefix: str = "") -> list[str]:
    """Why a unit cannot carry a call (empty: it qualifies). Every reason a screen can print as it is."""
    g = lambda k: r.get(prefix + k)  # noqa: E731
    out: list[str] = []
    games = int(num(g("games")) or 0)
    carries = num(g("carries"))
    cov = num(g("pfr_coverage"))
    missing = int(num(g("games_missing_pbp")) or 0)
    if games == 0:
        out.append("no game this season before the cutoff")
        return out
    if games < MIN_GAMES:
        out.append(f"{games} game{'s' if games != 1 else ''} before the cutoff (needs {MIN_GAMES})")
    if carries is None or carries < MIN_CARRIES:
        out.append(f"{int(carries or 0)} eligible RB carries (needs {MIN_CARRIES})")
    if cov is None or num(g("pfr_carries")) in (None, 0.0):
        out.append("no yards-before-contact data (PFR) for these games yet")
    elif cov < MIN_COVERAGE:
        out.append(f"yards-before-contact data covers {cov:.0%} of the carries (needs {MIN_COVERAGE:.0%})")
    if missing:
        out.append(f"play-by-play not published yet for {missing} final game{'s' if missing != 1 else ''}")
    return out


def rank_units(units: list[dict]) -> dict[tuple[str, str], dict]:
    """(team, side) -> {"qualified", "reasons", "ybc_shrunk", "stuff_shrunk", "ybc_pct", "stuff_pct", "lean", "n"} for
    one season x target week x window (rows of mart_rb_run_unit_window). Percentiles are runner-friendly (1 = most yards
    before contact; 1 = fewest stuffs) among the qualified units of the same side, and only with >= MIN_TEAMS of them.
    One row per team and side: a team observation is ranked once, never once per player."""
    out: dict[tuple[str, str], dict] = {}
    for side in SIDES:
        rows = [u for u in units if u.get("side") == side]
        seen: set[str] = set()
        for u in rows:
            if u.get("team") in seen:
                raise ValueError(f"duplicate unit {u.get('team')} {side}: rank one row per team and side")
            seen.add(u.get("team"))
        for u in rows:
            lg = league_rates(u)
            reasons = unit_reasons(u)
            out[(u["team"], side)] = {
                "qualified": not reasons, "reasons": reasons,
                "ybc_shrunk": shrink(u.get("pfr_ybc"), u.get("pfr_carries"), lg["ybc"]["value"]),
                "stuff_shrunk": shrink(u.get("stuffs"), u.get("carries"), lg["stuff"]["value"]),
                "ybc_pct": None, "stuff_pct": None, "lean": None, "n": 0}
        q = [k for k in out if k[1] == side and out[k]["qualified"]
             and out[k]["ybc_shrunk"] is not None and out[k]["stuff_shrunk"] is not None]
        for k in (k for k in out if k[1] == side):
            out[k]["n"] = len(q)
        if len(q) < MIN_TEAMS:
            for k in (k for k in out if k[1] == side):
                if out[k]["qualified"]:
                    out[k]["reasons"] = [f"only {len(q)} teams have enough {side} data to compare (needs {MIN_TEAMS})"]
                    out[k]["qualified"] = False
            continue
        ybc = [out[k]["ybc_shrunk"] for k in q]
        friendly_stuff = [-out[k]["stuff_shrunk"] for k in q]          # fewer stuffs = friendlier
        for k in q:
            out[k]["ybc_pct"] = percentile(out[k]["ybc_shrunk"], ybc)
            out[k]["stuff_pct"] = percentile(-out[k]["stuff_shrunk"], friendly_stuff)
            out[k]["lean"] = unit_lean(out[k]["ybc_pct"], out[k]["stuff_pct"])
    return out


def unit_lean(ybc_pct: float | None, stuff_pct: float | None) -> str | None:
    """'friendly' only when both indicators are in the runner-friendly top third; 'tough' when both are in the bottom
    third; else 'split' (one each way) or 'middle'."""
    a, b = third(ybc_pct), third(stuff_pct)
    if a is None or b is None:
        return None
    if a == b == "friendly":
        return "friendly"
    if a == b == "tough":
        return "tough"
    if {a, b} == {"friendly", "tough"}:
        return "split"
    return "middle"


def combine(off_lean: str | None, def_lean: str | None) -> str | None:
    """The call: both units friendly = room_to_run; both tough = tough_on_the_ground; anything else mixed; None
    without both leans (a unit that does not qualify)."""
    if off_lean is None or def_lean is None:
        return None
    if off_lean == def_lean == "friendly":
        return "room_to_run"
    if off_lean == def_lean == "tough":
        return "tough_on_the_ground"
    return "mixed"


# ------------------------------------------------------------------------------------------------- the matchup
def _f2(x: float | None) -> str:
    return "—" if x is None else f"{x:.2f}"


def _pct(x: float | None) -> str:
    return "—" if x is None else f"{x:.0%}"


THIRD_WORDS = {"friendly": "runner-friendly top third", "tough": "bottom third for runners", "middle": "middle third"}


def _facts(off: dict, de: dict, off_team: str, def_team: str) -> list[str]:
    """Each indicator of each unit with its third: the conflicting facts a Mixed call shows (never averaged)."""
    facts = []
    for who, u, verb_ybc, verb_stuff in ((f"{off_team}'s backs", off, "get", "are stopped at or behind the line on"),
                                         (def_team, de, "allows", "stops backs at or behind the line on")):
        if u.get("ybc_pct") is not None:
            facts.append(f"{who} {verb_ybc} {_f2(u['ybc_value'])} yards before contact per carry "
                         f"({THIRD_WORDS[third(u['ybc_pct'])]})")
        if u.get("stuff_pct") is not None:
            facts.append(f"{who} {verb_stuff} {_pct(u['stuff_value'])} of RB carries "
                         f"({THIRD_WORDS[third(u['stuff_pct'])]})")
    return facts


def build(row: dict, ranks: dict[tuple[str, str], dict], *, team_names: dict[str, str] | None = None) -> dict:
    """The ``run_matchup`` object of one scheduled game's offense (a row of mart_rb_run_matchup) — the same object for
    every back of that offense in that game. ``ranks`` from ``rank_units`` on the same season x target week x window."""
    names = team_names or {}
    off_t, def_t = str(row["offense"]), str(row["defense"])
    window = str(row.get("window_key") or DEFAULT_WINDOW)
    lg = league_rates(row)
    units = {}
    for side, prefix, team in (("offense", "off_", off_t), ("defense", "def_", def_t)):
        m = unit_metrics(row, prefix)
        rk = ranks.get((team, side)) or {}
        reasons = list(rk.get("reasons") or unit_reasons(row, prefix))
        m["ybc"].update(shrunk=rk.get("ybc_shrunk"), pct=rk.get("ybc_pct"))
        m["stuff"].update(shrunk=rk.get("stuff_shrunk"), pct=rk.get("stuff_pct"))
        g = lambda k, p=prefix: row.get(p + k)  # noqa: E731
        units[side] = {
            "team": team, "side": side, "games": int(num(g("games")) or 0),
            "first_week": _int(g("first_week")), "last_week": _int(g("last_week")),
            "last_game_id": g("last_game_id"), "last_game_date": _iso(g("last_game_date")),
            "carries": _int(g("carries")), "covered_carries": _int(g("covered_carries")),
            "pfr_carries": _int(g("pfr_carries")), "coverage": num(g("pfr_coverage")),
            "games_missing_pbp": _int(g("games_missing_pbp")) or 0, "games_missing_pfr": _int(g("games_missing_pfr")) or 0,
            "pfr_carry_mismatch_player_games": _int(g("pfr_carry_mismatch_player_games")) or 0,
            "qualified": bool(rk.get("qualified")) if rk else not reasons, "reasons": reasons,
            "lean": rk.get("lean"), "comparable_teams": rk.get("n", 0), "metrics": m}
        if side == "defense":
            units[side]["receiving_allowed"] = {
                "targets": _int(g("rb_targets")), "receptions": _int(g("rb_receptions")),
                "yards": _int(g("rb_rec_yards")), "tds": _int(g("rb_rec_tds")),
                "receptions_per_game": ratio(g("rb_receptions"), g("games")),
                "yards_per_game": ratio(g("rb_rec_yards"), g("games")),
                "league_receptions_per_game": ratio(row.get("league_rb_receptions"), row.get("league_team_games")),
                "league_yards_per_game": ratio(row.get("league_rb_rec_yards"), row.get("league_team_games"))}
    o, d = units["offense"], units["defense"]
    call = combine(o["lean"], d["lean"]) if o["qualified"] and d["qualified"] else None
    reasons = [f"{n} {'offense' if s == 'offense' else 'defense'}: {r}"
               for s, n in (("offense", names.get(off_t, off_t)), ("defense", names.get(def_t, def_t)))
               for r in units[s]["reasons"]]
    status = "qualified" if call else ("unavailable" if o["games"] == 0 and d["games"] == 0 else "insufficient")
    if status == "unavailable" and not reasons:
        reasons = ["no game this season before the cutoff"]
    view = {"ybc_value": o["metrics"]["ybc"]["value"], "ybc_pct": o["metrics"]["ybc"]["pct"],
            "stuff_value": o["metrics"]["stuff"]["value"], "stuff_pct": o["metrics"]["stuff"]["pct"]}
    dview = {"ybc_value": d["metrics"]["ybc"]["value"], "ybc_pct": d["metrics"]["ybc"]["pct"],
             "stuff_value": d["metrics"]["stuff"]["value"], "stuff_pct": d["metrics"]["stuff"]["pct"]}
    facts = _facts(view, dview, names.get(off_t, off_t), names.get(def_t, def_t)) if call else []
    conflicts = [] if call in ("room_to_run", "tough_on_the_ground") else facts
    return {
        "label": LABEL, "version": VERSION, "call": call, "call_words": CALLS.get(call) if call else None,
        "featured": call is not None, "status": status, "reasons": reasons,
        "season": _int(row.get("season")), "target_week": _int(row.get("target_week")), "game_id": row.get("game_id"),
        "offense": off_t, "defense": def_t, "window": window, "window_words": WINDOWS.get(window, window),
        "cutoff": _iso(row.get("cutoff")),
        "offense_unit": o, "defense_unit": d, "league": lg,
        "facts": facts, "conflicts": conflicts,
        "words": evidence_words(row, o, d, lg, names) if (o["metrics"]["ybc"]["value"] is not None
                                                          or o["metrics"]["stuff"]["value"] is not None) else None,
        "source_dates": {"pbp_loaded_at": _iso(row.get("pbp_loaded_at")), "pfr_loaded_at": _iso(row.get("pfr_loaded_at")),
                         "pfr_last_week": _int(row.get("pfr_last_week"))},
        "rules": RULES, "not_ol_words": NOT_OL_WORDS, "in_projection": IN_PROJECTION}


def evidence_words(row: dict, o: dict, d: dict, lg: dict, names: dict[str, str]) -> str:
    """One line of evidence: the offense's backs, this week's opponent, the league — the real numbers of the window."""
    on, dn = names.get(o["team"], o["team"]), names.get(d["team"], d["team"])
    oy, dy, ly = o["metrics"]["ybc"]["value"], d["metrics"]["ybc"]["value"], lg["ybc"]["value"]
    if oy is not None and dy is not None and ly is not None:
        return (f"{on}'s backs average {oy:.2f} yards before contact. {dn} allows {dy:.2f}. "
                f"League average is {ly:.2f}.")
    os_, ds, ls = o["metrics"]["stuff"]["value"], d["metrics"]["stuff"]["value"], lg["stuff"]["value"]
    return (f"{on}'s backs are stopped at or behind the line on {_pct(os_)} of carries. {dn} does it on {_pct(ds)}. "
            f"League average is {_pct(ls)}.")


# ------------------------------------------------------------------------------------------------- player role
def player_role(usage: dict | None, projected_carries: float | None, projected_targets: float | None = None) -> dict:
    """A back's role, apart from the team matchup: his projected carries (the projection's own line, unchanged), his
    share of the team's eligible RB carries in the window (the team's count as the denominator, never the sum of the
    players), his targets in the same games and his share of the team's 1-2-to-go carries. ``thin`` when he has fewer
    than THIN_TOUCHES carries + targets in the window (or no row)."""
    u = usage or {}
    carries, team_carries = _int(u.get("carries")), _int(u.get("team_carries"))
    targets = _int(u.get("targets"))
    touches = (carries or 0) + (targets or 0)
    thin = not u or touches < THIN_TOUCHES
    share = ratio(u.get("carries"), u.get("team_carries")) if u else None
    out = {"label": ROLE_LABEL, "projected_carries": num(projected_carries), "projected_targets": num(projected_targets),
           "carries": carries, "team_carries": team_carries, "carry_share": share,
           "games_with_carry": _int(u.get("games_with_carry")), "team_games": _int(u.get("team_games")),
           "targets": targets, "short_yardage_carries": _int(u.get("short_yardage_carries")),
           "team_short_yardage_att": _int(u.get("team_short_yardage_att")),
           "short_yardage_share": ratio(u.get("short_yardage_carries"), u.get("team_short_yardage_att")) if u else None,
           "window": u.get("window_key"), "thin": thin}
    if thin:
        out["words"] = "Recent usage is too thin to say how much of his role rides on the run game."
    else:
        bits = [f"{share:.0%} of his team's RB carries ({carries} of {team_carries})" if share is not None else None,
                f"{targets} target{'s' if targets != 1 else ''}" if targets is not None else None]
        sy = out["short_yardage_share"]
        if sy is not None and out["team_short_yardage_att"]:
            bits.append(f"{out['short_yardage_carries']} of {out['team_short_yardage_att']} short-yardage carries")
        out["words"] = "Recent role: " + ", ".join(b for b in bits if b) + "."
    return out


WATCH_CALLS = frozenset({"room_to_run", "tough_on_the_ground"})   # "Mixed" is a call, but no matchup worth watching


def watch_pick(candidates: list[dict]) -> dict | None:
    """My Week's one "Matchup to watch": among the backs given (already the selected roster's, playable and not locked —
    the caller's filter), those with a featured run matchup (a call) and >= MIN_PROJECTED_CARRIES projected carries;
    a starter or a close lineup call first, then the most projected carries (gsis_id breaks a tie). None otherwise:
    an unqualified or stale matchup is never shown, and nothing here moves a lineup."""
    ok = [c for c in candidates
          if (c.get("run_matchup") or {}).get("featured") and (c.get("run_matchup") or {}).get("call") in WATCH_CALLS
          and (num(c.get("projected_carries")) or 0) >= MIN_PROJECTED_CARRIES]
    if not ok:
        return None
    ok.sort(key=lambda c: (0 if c.get("starter") or c.get("close_call") else 1, -(num(c.get("projected_carries")) or 0),
                           str(c.get("gsis_id"))))
    return ok[0]


# ------------------------------------------------------------------------------------------------- helpers
def _int(x: Any) -> int | None:
    f = num(x)
    return None if f is None else int(round(f))


def _iso(x: Any) -> str | None:
    if x is None:
        return None
    if isinstance(x, float) and math.isnan(x):
        return None
    iso = getattr(x, "isoformat", None)
    if callable(iso):
        try:
            return iso()
        except ValueError:          # NaT
            return None
    s = str(x)
    return None if s in ("NaT", "nan", "None") else s
