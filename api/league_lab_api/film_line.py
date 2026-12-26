"""Round 3: the box score beside the film (docs/FILM_ROOM.md § "Round 3 contract", "Box score").

``GET /api/player/{gsis}/film/line?game_id=&league=`` → ``{available, gsis_id, position, scoring {league, name,
reference}, game_id, season, phase, week, sample_n, sample_words, metrics [{key, label, unit, game, season_avg, n}],
words}``.

Football numbers come from the existing marts only — ``analytics.fct_player_game`` (the game row and the season
baseline), ``analytics.mart_player_expected_points`` (expected points, when that mart answers) and the league's points
(``research.league_games``: the league mart for a house league, priced on request otherwise; without ``league`` the
reference scoring ``points_current_scoring``). Nothing is derived from YouTube.

* The baseline: his games of the selected game's season and season type that he played (``played``, METRICS.md
  "Appearance") through the latest completed game (dated on or before today), the selected game always included;
  ``sample_n`` counts them and ``sample_words`` says so.
* Counting stats: the mean per appearance over the baseline games that have the number (a missing observation is
  left out metric by metric; ``n`` says how many). A real 0 stays 0; unknown is null.
* Target share: summed targets ÷ summed team targets (``fct_player_game.team_targets``, the independent team total of
  ``fct_team_game``) over the matched games; a zero denominator → null (METRICS.md rule 4).
* Snap share: ``offense_snap_pct`` of the game; the season value is the mean of the per-game shares over the games
  with snap counts — METRICS.md's documented exception (nflverse publishes no team snap total).
* Positions: QB attempts, pass yds, pass TD, INT, rush yds; RB carries, rush yds, targets, catches, rec yds; WR / TE
  targets, catches, rec yds, target share, snap share; everyone fantasy points (and expected points when the mart is
  there).
"""

from __future__ import annotations

import logging
import re

import pandas as pd
import psycopg
from fastapi import APIRouter, Response
from fastapi.responses import JSONResponse
from league_lab import clock, memo

from . import db
from . import film_items as FI
from .main import _json

log = logging.getLogger("league_lab_api.film_line")

router = APIRouter()
GAME_ID = re.compile(r"^[0-9]{4}_[0-9]{2}_[A-Z]{2,3}_[A-Z]{2,3}$")
_line_cache = memo.region("film_line", ttl=300.0, max_entries=512)
UNAVAILABLE_WORDS = "The box score is not available right now."
NO_GAME_WORDS = "No box score for this game."

_COLS = ("p.game_id, p.season, p.season_type, p.week, p.game_date, p.position, p.played, p.snaps_known, "
         "p.offense_snap_pct, p.attempts, p.passing_yards, p.passing_tds, p.passing_interceptions, p.carries, "
         "p.rushing_yards, p.targets, p.receptions, p.receiving_yards, p.team_targets, "
         "p.points_current_scoring as points_ref")
_FROM = ("with sel as (select season, season_type from analytics.fct_player_game where gsis_id = %s and game_id = %s) "
         "select {cols} from analytics.fct_player_game p "
         "join sel on sel.season = p.season and sel.season_type = p.season_type {join} "
         "where p.gsis_id = %s order by p.week, p.game_id")
LINE_SQL = _FROM.format(cols=_COLS + ", e.points_expected as expected_ref",
                        join="left join analytics.mart_player_expected_points e "
                             "on e.gsis_id = p.gsis_id and e.game_id = p.game_id")
LINE_SQL_NO_EXPECTED = _FROM.format(cols=_COLS, join="")

COUNTS = {
    "QB": [("attempts", "Attempts", "count"), ("passing_yards", "Pass yds", "yards"), ("passing_tds", "Pass TD", "count"),
           ("passing_interceptions", "INT", "count"), ("rushing_yards", "Rush yds", "yards")],
    "RB": [("carries", "Carries", "count"), ("rushing_yards", "Rush yds", "yards"), ("targets", "Targets", "count"),
           ("receptions", "Catches", "count"), ("receiving_yards", "Rec yds", "yards")],
    "WR": [("targets", "Targets", "count"), ("receptions", "Catches", "count"), ("receiving_yards", "Rec yds", "yards")],
}
COUNTS["FB"] = COUNTS["RB"]
COUNTS["TE"] = COUNTS["WR"]
SHARES = ("WR", "TE")


def _num(v) -> float | None:
    if FI._missing(v):
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _game_val(v, unit: str):
    x = _num(v)
    if x is None:
        return None
    if unit in ("count", "yards"):
        return int(round(x))
    return round(x, 4 if unit == "share" else 2)


def _mean(vals: list[float | None]) -> tuple[float | None, int]:
    xs = [v for v in vals if v is not None]
    return (sum(xs) / len(xs) if xs else None), len(xs)


def metrics_for(position: str | None, sel: dict, base: list[dict], has_expected: bool) -> list[dict]:
    """The comparison rows: ``game`` from the selected game's row, ``season_avg`` over the baseline (see the module)."""
    pos = (position or "").upper()
    out: list[dict] = []
    for key, label, unit in COUNTS.get(pos, []):
        avg, n = _mean([_num(r.get(key)) for r in base])
        out.append({"key": key, "label": label, "unit": unit, "game": _game_val(sel.get(key), unit),
                    "season_avg": None if avg is None else round(avg, 1), "n": n})
    if pos in SHARES:
        # target share: summed numerator over the summed independent team denominator, games with both known
        tg = _num(sel.get("targets"))
        tt = _num(sel.get("team_targets"))
        game_ts = round(tg / tt, 4) if tg is not None and tt else None
        pairs = [(_num(r.get("targets")), _num(r.get("team_targets"))) for r in base]
        pairs = [(a, b) for a, b in pairs if a is not None and b is not None]
        den = sum(b for _a, b in pairs)
        season_ts = round(sum(a for a, _b in pairs) / den, 4) if pairs and den > 0 else None
        out.append({"key": "target_share", "label": "Target share", "unit": "share", "game": game_ts,
                    "season_avg": season_ts, "n": len(pairs)})
        # snap share: the game's share; the season's = the mean of per-game shares over games with snap counts
        def snap(r: dict) -> float | None:
            return _num(r.get("offense_snap_pct")) if bool(r.get("snaps_known")) else None
        avg, n = _mean([snap(r) for r in base])
        g = snap(sel)
        out.append({"key": "snap_share", "label": "Snap share", "unit": "share",
                    "game": None if g is None else round(g, 4), "season_avg": None if avg is None else round(avg, 4),
                    "n": n})
    avg, n = _mean([_num(r.get("points")) for r in base])
    out.append({"key": "fantasy_points", "label": "Fantasy points", "unit": "points",
                "game": _game_val(sel.get("points"), "points"), "season_avg": None if avg is None else round(avg, 2),
                "n": n})
    if has_expected:
        avg, n = _mean([_num(r.get("expected")) for r in base])
        out.append({"key": "expected_points", "label": "Expected points", "unit": "points",
                    "game": _game_val(sel.get("expected"), "points"),
                    "season_avg": None if avg is None else round(avg, 2), "n": n})
    return out


def _rows(gsis: str, game_id: str) -> tuple[pd.DataFrame, bool]:
    try:
        return db.query(LINE_SQL, (gsis, game_id, gsis)), True
    except psycopg.errors.UndefinedTable as exc:
        if "mart_player_expected_points" not in str(exc):
            raise
        return db.query(LINE_SQL_NO_EXPECTED, (gsis, game_id, gsis)), False


def _scoring(league: str | None, season: int, gsis: str) -> tuple[dict, dict[str, tuple]]:
    """(the scoring label, {game_id: (points, expected)}) in the league's scoring; {} without a league (the reference
    scoring's points ride on the rows)."""
    from . import refleague, research
    if not league:
        return {"league": None, "name": refleague.label(refleague.DEFAULT), "reference": True}, {}
    ctx = research.context(league)
    lg = research.league_games(ctx, int(season), [gsis])
    pts: dict[str, tuple] = {}
    for r in lg.to_dict("records"):
        exp = _num(r.get("points_expected"))
        if not bool(r.get("expected_known")) and not FI._missing(r.get("expected_known")):
            exp = None
        pts[str(r["game_id"])] = (_num(r.get("points")), exp)
    ref = refleague.is_reference(league)
    return {"league": ctx.league_id, "name": refleague.label(league) if ref else ctx.league_name, "reference": ref}, pts


def line_build(gsis: str, game_id: str, league: str | None) -> dict:
    base = {"gsis_id": gsis, "game_id": game_id}
    try:
        df, has_expected = _rows(gsis, game_id)
    except (psycopg.Error, db.DataNotReady) as exc:
        log.info("film: no box score for %s %s (%s)", gsis, game_id, type(exc).__name__)
        return {**base, "available": False, "position": None, "scoring": None, "season": None, "phase": None,
                "week": None, "sample_n": 0, "sample_words": None, "metrics": [], "words": UNAVAILABLE_WORDS}
    rows = df.to_dict("records")
    sel = next((r for r in rows if str(r["game_id"]) == game_id), None)
    if sel is None:
        return {**base, "available": True, "position": None, "scoring": None, "season": None, "phase": None,
                "week": None, "sample_n": 0, "sample_words": None, "metrics": [], "words": NO_GAME_WORDS}
    season = int(sel["season"])
    scoring, pts = _scoring(league, season, gsis)
    for r in rows:
        if league:
            p, e = pts.get(str(r["game_id"]), (None, None))
            r["points"], r["expected"] = p, e
        else:
            r["points"], r["expected"] = _num(r.get("points_ref")), _num(r.get("expected_ref"))
    today = clock.now().date()

    def done(r: dict) -> bool:
        d = r.get("game_date")
        if FI._missing(d):
            return True
        try:
            return pd.Timestamp(d).date() <= today
        except (TypeError, ValueError):
            return True
    sample = [r for r in rows if str(r["game_id"]) == game_id or (bool(r.get("played")) and done(r))]
    weeks = sorted({FI.i(r.get("week")) for r in sample} - {None})
    phase = "post" if str(sel.get("season_type")) == "POST" else "regular"
    n = len(sample)
    span = (f"week {weeks[0]}" if len(weeks) == 1 else f"weeks {weeks[0]}–{weeks[-1]}") if weeks else ""
    words = (f"Season average: {n} game{'s' if n != 1 else ''} played"
             f"{' in the postseason' if phase == 'post' else ''}{f' ({span})' if span else ''}, this game included")
    metrics = metrics_for(FI.s(sel.get("position")), sel, sample, has_expected)
    by_key = {m["key"]: m for m in metrics}
    exp, points = by_key.get("expected_points"), by_key["fantasy_points"]
    if exp is not None and exp["n"] < points["n"]:      # Compare's rule: never beside an average over other games
        exp["season_avg"] = None
        words += f". Expected points are known for {exp['n']} of the {points['n']}, so their average is left out"
    return {**base, "available": True, "position": FI.s(sel.get("position")), "scoring": scoring, "season": season,
            "phase": phase, "week": FI.i(sel.get("week")), "sample_n": n, "sample_words": words,
            "metrics": metrics, "words": None}


def line_answer(gsis: str, game_id: str, league: str | None = None) -> dict:
    key = (gsis, game_id, league or "")
    out = _line_cache.get(key)
    if out is None:
        out = line_build(gsis, game_id, league)
        _line_cache.put(key, out, ttl=None if out.get("available") else 60.0)
    return out


def clear() -> None:
    _line_cache.clear()


def _bad(words: str, status: int = 400) -> JSONResponse:
    return JSONResponse({"error": words, "detail": words}, status_code=status, headers={"Cache-Control": "no-store"})


@router.get("/api/player/{gsis_id}/film/line")
def film_line(response: Response, gsis_id: str, game_id: str | None = None, league: str | None = None):
    if not FI.GSIS_ID.match(gsis_id or ""):
        return _bad("no such player", 404)
    gid = (game_id or "").strip()
    if not GAME_ID.match(gid):
        return _bad("game_id is a game id (2026_12_BUF_KC)")
    lg = (league or "").strip() or None
    return _json(line_answer(gsis_id, gid, lg), response)
