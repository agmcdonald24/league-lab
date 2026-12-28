"""MX-1: why a cornerback ranks where he does (cbx1.1; docs/METRICS.md § "The corner's explanation").

One shared, nullable block, carried by ``GET /api/matchups/board`` and ``GET /api/matchups/cb`` as ``corner_evidence``:
every corner those answers name, by gsis id, in the three windows of ``mart_cb_rankings`` (two seasons, this season,
his last 4 games), read in **one** query. Nothing here is computed again: the rank, the three numbers, their ranks and
the pool's medians are the mart's own columns, the ratios are the mart's (sums first). ``shape`` is pure (no database).

What it never says: who covered whom. PFR charges a target to a primary defender; it does not say which receiver the
throw went to, and a coverage snap is a pass play he was on the field for (he may have rushed). No verdict on a
receiver is built from any of it, and no projection reads it (``tests/test_mx1.py`` greps the projection modules).
"""

from __future__ import annotations

import math
import time
from datetime import date

from .db import query

WINDOWS = ("two_seasons", "season", "last_4")           # the first is the board's own (what the row's rank quotes)
DEFAULT_WINDOW = "two_seasons"
WINDOW_LABEL = {"two_seasons": "Two seasons", "season": "This season", "last_4": "Last 4 games"}
MAX_IDS = 400

COLS = ("gsis_id, window_label, season, first_season, defender_name, latest_team, games, "
        "first_game_season, first_game_week, last_game_season, last_game_week, first_game_date, last_game_date, "
        "coverage_snaps, coverage_snaps_estimated, coverage_snaps_method, min_coverage_snaps, "
        "targets, completions_allowed, yards_allowed, tds_allowed, interceptions, "
        "targets_per_coverage_snap, yards_per_target_allowed, adj_yards_per_target, completion_pct_allowed, adot_allowed, "
        "yac_per_completion_allowed, passer_rating_allowed, "
        "median_targets_per_coverage_snap, median_adj_yards_per_target, median_passer_rating_allowed, "
        "is_ranked, n_ranked, quality_rank, quality_label, rank_targets_per_snap, rank_adj_yards_per_target, rank_passer_rating")
SQL_BEFORE_MX2 = f"select {COLS} from analytics.mart_cb_rankings where season = %s and gsis_id = any(%s)"
# MX-3 (cbx1.1): the play-by-play's credited pass defenses in the window's own games. A copy whose mart is older than
# the column is read with the list above (``load``), and the number stays unavailable there.
OLD_MART_FOR_S = 600.0                                  # after a refusal of the new column, ask the old way this long
_old_mart_until = 0.0
SQL = f"select {COLS}, pass_defenses from analytics.mart_cb_rankings where season = %s and gsis_id = any(%s)"

# the three numbers of the rank, in the mart's order; every one is "lower = harder to throw on"
COMPONENTS = (
    ("targets", "Targets per 100 coverage snaps", "targets_per_coverage_snap", "median_targets_per_coverage_snap",
     "rank_targets_per_snap", 100.0, 1, "being thrown at rarely"),
    ("yards", "Adjusted yards per target", "adj_yards_per_target", "median_adj_yards_per_target",
     "rank_adj_yards_per_target", 1.0, 2, "limiting yards per target"),
    ("rating", "Passer rating allowed", "passer_rating_allowed", "median_passer_rating_allowed",
     "rank_passer_rating", 1.0, 1, "the passer rating on throws at him"),
)

DEFINITION = (
    "The rank is one score: the average of three standardized numbers among the corners who qualify, turned round so "
    "that allowing less ranks higher. The three are how often he is thrown at per coverage snap, yards per target, and "
    "the passer rating on throws at him. Yards per target is adjusted for the offenses he faced and pulled toward the "
    "group's average when he has few targets. The three are not independent: yards count in the passer rating too. "
    "Their own ranks are shown to explain the score; the score is not an average of those ranks.")
SNAPS = {
    "participation": "Coverage snaps are the opponent's pass plays he was on the field for, from the play-by-play's on-field lists.",
    "snap_share": "Coverage snaps are an estimate: his share of his defense's snaps times the opponent's pass plays in each game.",
    "mixed": ("Coverage snaps are counted from on-field lists in completed seasons and estimated in this one "
              "(his share of his defense's snaps times the opponent's pass plays)."),
}
UNRANKED = "Too few snaps to rank"
SNAPS_LIMIT = "He is not always in coverage on a pass play he is on the field for: he may rush the passer."
SOURCE = "Pro-Football-Reference charting through nflverse; a target is charged to one primary defender."
LIMIT = ("These are throws charged to him, whoever the receiver was. Public data does not say which receiver a corner "
         "covered on a play.")


def _n(v) -> float | None:
    """A number, or None for NULL / NaN / a blank: an unavailable value is never 0."""
    if v is None:
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(f) else f


def _i(v) -> int | None:
    f = _n(v)
    return None if f is None else int(round(f))


def _day(v) -> str | None:
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return None
    if isinstance(v, date):
        return v.isoformat()
    s = str(v)[:10]
    return s if len(s) == 10 and s[4] == "-" else None


def _window(r: dict) -> dict:
    ranked = bool(r.get("is_ranked")) and _i(r.get("quality_rank")) is not None
    n = _i(r.get("n_ranked")) or None
    targets = _i(r.get("targets"))
    comps = []
    for key, _label, col, med, rk, scale, digits, _ in COMPONENTS:
        v, m = _n(r.get(col)), _n(r.get(med))
        comps.append({"key": key,
                      "value": None if v is None else round(v * scale, digits),
                      "median": None if m is None else round(m * scale, digits),
                      "rank": _i(r.get(rk)) if ranked else None, "of": n if ranked else None})
    best = None
    if ranked:
        have = [(c["rank"], i) for i, c in enumerate(comps) if c["rank"] is not None]
        if have:
            top = min(have)
            if sum(1 for x in have if x[0] == top[0]) == 1:        # a tie names nothing
                best = comps[top[1]]["key"]
    snaps, est = _n(r.get("coverage_snaps")), _n(r.get("coverage_snaps_estimated"))
    method = r.get("coverage_snaps_method") if r.get("coverage_snaps_method") in SNAPS else None
    fs, ls = _i(r.get("first_game_season")), _i(r.get("last_game_season"))
    comp = _i(r.get("completions_allowed"))
    return {
        "key": r.get("window_label"),
        "games": _i(r.get("games")),
        "first_game": {"season": fs, "week": _i(r.get("first_game_week")), "date": _day(r.get("first_game_date"))},
        "last_game": {"season": ls, "week": _i(r.get("last_game_week")), "date": _day(r.get("last_game_date"))},
        "crosses_seasons": fs is not None and ls is not None and fs != ls,
        "ranked": ranked, "rank": _i(r.get("quality_rank")) if ranked else None, "of": n,
        "tier": r.get("quality_label") if ranked and r.get("quality_label") in ("shutdown", "solid", "target") else None,
        "coverage": {"snaps": None if snaps is None else round(snaps), "estimated_snaps": None if est is None else round(est),
                     "method": method,
                     "min_to_rank": _i(r.get("min_coverage_snaps"))},
        "components": comps, "strongest": best,
        "throws": {
            "targets": targets, "completions": comp,
            "completion_rate": _n(r.get("completion_pct_allowed")) if targets else None,
            "yards": _i(r.get("yards_allowed")),
            "yards_per_target": _n(r.get("yards_per_target_allowed")) if targets else None,
            "tds": _i(r.get("tds_allowed")), "ints": _i(r.get("interceptions")),
            "adot": _n(r.get("adot_allowed")),
            "yac_per_catch": _n(r.get("yac_per_completion_allowed")),
            "passer_rating": _n(r.get("passer_rating_allowed")) if targets else None,
            # plays with a pass-defense credit (0 is a real count); None on a copy whose mart has no such column yet
            "pass_defenses": _i(r.get("pass_defenses")),
        },
    }


def shape(rows: list[dict], season: int | None = None) -> dict | None:
    """The block from ``mart_cb_rankings`` rows (any number of corners, any of the three windows)."""
    corners: dict[str, dict] = {}
    last = None
    for r in rows:
        g, w = r.get("gsis_id"), r.get("window_label")
        if not isinstance(g, str) or w not in WINDOWS:
            continue
        c = corners.setdefault(g, {"gsis_id": g, "name": r.get("defender_name") if isinstance(r.get("defender_name"), str) else None,
                                   "team": r.get("latest_team") if isinstance(r.get("latest_team"), str) else None, "windows": {}})
        c["windows"][w] = _window(r)
        k = (_i(r.get("last_game_season")), _i(r.get("last_game_week")))
        if None not in k and (last is None or k > last):
            last = k
    if not corners:
        return None
    for c in corners.values():
        c["windows"] = {w: c["windows"][w] for w in WINDOWS if w in c["windows"]}
    return {"version": "cbx1.1", "season": season, "default_window": DEFAULT_WINDOW,
            "windows": [{"key": w, "label": WINDOW_LABEL[w]} for w in WINDOWS],
            "components": [{"key": k, "label": lab, "strongest_words": words} for k, lab, *_x, words in COMPONENTS],
            "unranked_words": UNRANKED, "snaps_words": SNAPS,
            "corners": corners, "definition": DEFINITION, "snaps_limit": SNAPS_LIMIT, "source": SOURCE, "limit": LIMIT,
            "through": None if last is None else {"season": last[0], "week": last[1]}}


def load(season: int | None, ids) -> dict | None:
    """One query for every corner asked for. None when there is nobody, or the mart on this copy is older than the
    block (the columns arrive with the next data refresh): the screens then show the rank alone, as before. A mart
    that only lacks ``pass_defenses`` (MX-3's column) keeps the block; that one number is then unavailable."""
    want = sorted({x for x in ids if isinstance(x, str) and x})[:MAX_IDS]
    if season is None or not want:
        return None
    global _old_mart_until
    df = None
    # the newest columns first; then the mart as it was before MX-2 (remembered, so a board is not two reads each time)
    order = (SQL_BEFORE_MX2,) if time.monotonic() < _old_mart_until else (SQL, SQL_BEFORE_MX2)
    for sql in order:
        try:
            df = query(sql, (int(season), want))
        except Exception:  # noqa: BLE001 - nullable by contract: never the reason a board fails
            continue
        if sql is SQL_BEFORE_MX2 and len(order) == 2:
            _old_mart_until = time.monotonic() + OLD_MART_FOR_S
        break
    if df is None:
        return None
    return shape(df.to_dict("records"), int(season)) if not df.empty else None


def ids_of(rows: list[dict]) -> set[str]:
    """Every corner a page of board rows names: the call's, and the ones the report lists or expects."""
    out: set[str] = set()
    for r in rows:
        for c in ((r.get("cb_detail") or {}).get("named") or []):
            if isinstance(c.get("gsis_id"), str):
                out.add(c["gsis_id"])
        ch = (r.get("matchup_evidence") or {}).get("changed") or {}
        for k in ("listed", "expected"):
            for c in ch.get(k) or []:
                if isinstance(c, dict) and isinstance(c.get("gsis_id"), str):
                    out.add(c["gsis_id"])
    return out
