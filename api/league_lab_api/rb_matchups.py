"""RB-W: running back matchups to watch (docs/RB_MATCHUPS.md is the contract).

* ``feature(ctx, season, week, frame, team)`` — the board envelope's ``rb_feature`` (``matchup_board.board`` adds it for
  ``position=RB``): up to three stories for the week, chosen by deterministic rules from typed facts, and the ones on
  ``team``'s roster (``mine``).
* ``GET /api/matchups/rb/story`` — one running back's evidence, resolved lazily: what to watch, where the defense gives
  up points (rushing vs receiving, in the league's scoring), if the score changes (historical second halves), can they
  run (raw paired table and the 3-vs-3 trend; no run grade — the base brief's grade is not built), stacked boxes and
  blitzes (FTN charting), the role change, the links.

**Research only.** Nothing here moves a projection, a lineup or a My Week call: the projection's carries, targets and
points are read, never written (api/tests/test_rbw.py asserts the module writes nothing and imports no projection code
that fits). The window: the last six completed regular-season team games **before the target week** (byes skipped),
separately for the offense and the defense; counts are summed before division; the league baseline sums every team's
same window. Every rate carries its counts and a status (ready / thin / missing / stale / pending); a thin rate keeps its
counts and gets no words.

The rules' numbers are display settings (``RULES``, versioned by ``METHOD``): change one, bump the method.
"""

from __future__ import annotations

import math
import re

import numpy as np
import pandas as pd
from fastapi import APIRouter, Response
from league_lab import clock, memo
from league_lab import scoring as S

from . import refleague
from . import research as R
from .db import missing_relations, query

router = APIRouter()

METHOD = "rbw-1"
WORDS = "Research only: these stories read the projections and move no projection, lineup or recommendation."
MARTS = ("mart_rb_team_game", "mart_rb_player_game", "mart_player_week_projections", "dim_game")
RULES = {
    "window": 6, "trend_block": 3,
    "trend_min_carries": 30, "trend_min_pp": 0.08,
    "split_min_games": 4, "split_min_defenses": 24,
    "script_min_plays": 30, "script_min_games": 2, "script_gap_pp": 0.10, "underdog_by": 4.0, "lead_max_targets": 2.0,
    "ground_min_carries": 8.0, "receiving_min_targets": 3.5,
    "coverage_min": 0.80, "box_min_split": 20, "box_min_games": 3,
    "blitz_min_known": 75,
    "role_carries_pg": 3.0, "role_targets_pg": 2.0, "role_prior_min_games": 3,
    "max_stories": 3,
}
ANGLES = ("points_split", "trail_script", "crowded_box", "changing_conditions", "role_watch")
ANGLE_LABEL = {"points_split": "Where the points come from", "trail_script": "What happens if they trail?",
               "crowded_box": "Crowded box", "changing_conditions": "Changing conditions", "role_watch": "Role watch"}
STATES = (("behind", "Behind 9+", "s_trail"), ("close", "Within 8", "s_close"), ("ahead", "Ahead 9+", "s_lead"))
FTN = "FTN Data via nflverse (CC BY-SA 4.0), transformed: counts per team and game"
PBP = "nflverse play-by-play"
RUSH_KEYS = ("rushing_yards", "rushing_tds", "rushing_2pt_conversions")
REC_KEYS = ("receptions", "receiving_yards", "receiving_tds", "receiving_2pt_conversions")

_cache = memo.region("rb_matchups", ttl=600.0, max_entries=12, published=True)


def clear() -> None:
    _cache.clear()


# ------------------------------------------------------------------------------------------------------- rates
def rate(num, den, *, games: int | None = None, through: int | None = None, source: str = PBP, covered=None,
         eligible=None, min_den: int = 1, coverage_min: float | None = None) -> dict:
    """A rate with its counts. ``den`` 0 or missing -> missing (NULL, never 0); below ``min_den`` -> thin; coverage
    (covered / eligible) under ``coverage_min`` -> thin (the counts stay)."""
    n = None if num is None or (isinstance(num, float) and math.isnan(num)) else int(num)
    d = None if den is None or (isinstance(den, float) and math.isnan(den)) else int(den)
    cov = None if covered is None else int(covered)
    elig = None if eligible is None else int(eligible)
    if d is None or d == 0 or n is None:
        return {"num": n, "den": d, "rate": None, "covered": cov, "eligible": elig, "games": games,
                "through_week": through, "status": "missing", "source": source}
    status = "ready" if d >= min_den else "thin"
    if coverage_min is not None and elig:
        if cov is None or cov / elig < coverage_min:
            status = "thin"
    return {"num": n, "den": d, "rate": round(n / d, 4), "covered": cov, "eligible": elig, "games": games,
            "through_week": through, "status": status, "source": source}


def missing_rate(source: str = PBP, status: str = "missing") -> dict:
    return {"num": None, "den": None, "rate": None, "covered": None, "eligible": None, "games": None,
            "through_week": None, "status": status, "source": source}


def pct(r: dict | float | None) -> str:
    v = r.get("rate") if isinstance(r, dict) else r
    return "—" if v is None else f"{round(float(v) * 100):.0f}%"


def pp(a: float, b: float) -> int:
    return int(round((a - b) * 100))


# ------------------------------------------------------------------------------------------------------- windows
def window_games(tg: pd.DataFrame, team: str, week: int, n: int | None = None) -> pd.DataFrame:
    """The team's last ``n`` completed regular-season games before ``week`` (byes skipped), oldest first."""
    n = n or RULES["window"]
    t = tg[(tg["team"] == team) & (tg["week"] < int(week))].sort_values("week")
    return t.tail(n)


def league_window(tg: pd.DataFrame, week: int, n: int | None = None) -> pd.DataFrame:
    """Every team's own window (the like-for-like league baseline)."""
    if tg.empty:
        return tg
    t = tg[tg["week"] < int(week)].sort_values(["team", "week"])
    return t.groupby("team", group_keys=False).tail(n or RULES["window"])


def _sum(df: pd.DataFrame, col: str) -> int:
    return int(pd.to_numeric(df[col], errors="coerce").fillna(0).sum()) if col in df and not df.empty else 0


def through_of(df: pd.DataFrame) -> int | None:
    return int(df["week"].max()) if not df.empty else None


# ------------------------------------------------------------------------------------------------------- points split
def _points_parts(row: dict, scoring: dict) -> tuple[float, float, float]:
    """(rushing, receiving, other) points of one RB game in the league's scoring. Rushing = rushing stats and the
    rushing yardage bonuses; receiving = receiving stats, the RB catch premium, the receiving bonuses; other = the
    rest (fumbles, return / recovery TDs, keys the parts do not attribute)."""
    stats = {**row, "position": "RB", "fumble_recovery_tds": 0, "special_teams_tds": row.get("other_tds", 0)}
    total = S.compute_points(stats, scoring)
    rush = S.compute_points({k: row.get(k, 0) for k in RUSH_KEYS}, scoring)
    rec = S.compute_points({**{k: row.get(k, 0) for k in REC_KEYS}, "position": "RB"}, scoring)
    return rush, rec, round(total - rush - rec, 2)


def points_split_table(pg: pd.DataFrame, tg: pd.DataFrame, week: int, scoring: dict) -> pd.DataFrame:
    """defense -> games, through_week, rush_pg, rec_pg, other_pg, total_pg and the ranks (1 = gives up the most), over
    each defense's own window (its completed games before ``week``; a game its opponents' backs did not score in still
    counts, as zeroes). Defenses with fewer than ``split_min_games`` games are unranked."""
    cols = ["defense", "games", "through_week", "rush_pg", "rec_pg", "other_pg", "total_pg",
            "rank_total", "rank_rush", "rank_rec", "n_ranked"]
    if tg.empty:
        return pd.DataFrame(columns=cols)
    lw = league_window(tg, week)
    keys = set(zip(lw["game_id"], lw["team"], strict=True))   # (game, defense) in each defense's window
    rows = pg[[(g, o) in keys for g, o in zip(pg["game_id"], pg["opponent"], strict=True)]] if not pg.empty else pg
    parts = {}
    for r in rows.to_dict("records"):
        a, b, c = _points_parts(r, scoring)
        k = (r["game_id"], r["opponent"])
        x = parts.setdefault(k, [0.0, 0.0, 0.0])
        x[0] += a
        x[1] += b
        x[2] += c
    out = []
    for d, w in lw.groupby("team"):
        n = len(w)
        s = np.array([parts.get((g, d), [0.0, 0.0, 0.0]) for g in w["game_id"]]).sum(axis=0) if n else np.zeros(3)
        out.append({"defense": d, "games": n, "through_week": through_of(w),
                    "rush_pg": round(s[0] / n, 2), "rec_pg": round(s[1] / n, 2), "other_pg": round(s[2] / n, 2),
                    "total_pg": round(float(s.sum()) / n, 2)})
    df = pd.DataFrame(out)
    ok = df["games"] >= RULES["split_min_games"]
    for col, rk in (("total_pg", "rank_total"), ("rush_pg", "rank_rush"), ("rec_pg", "rank_rec")):
        df[rk] = df[col].where(ok).rank(ascending=False, method="min")
    df["n_ranked"] = int(ok.sum())
    return df[cols]


def points_split(tab: pd.DataFrame, defense: str, scoring_label: str | None) -> dict:
    if tab.empty or defense not in set(tab["defense"]):
        return {"status": "missing", "games": None, "through_week": None, "scoring": scoring_label, "defense": None,
                "league": None, "words": None}
    r = tab[tab["defense"] == defense].iloc[0].to_dict()
    ranked = tab[tab["rank_total"].notna()]
    lg = {k: round(float(ranked[k].mean()), 1) if not ranked.empty else None for k in ("rush_pg", "rec_pg", "total_pg")}
    rk = {k: (None if pd.isna(r[k]) else int(r[k])) for k in ("rank_total", "rank_rush", "rank_rec")}
    status = "ready" if rk["rank_total"] is not None and int(r["n_ranked"]) >= RULES["split_min_defenses"] else "thin"
    d = {"rush_pg": round(float(r["rush_pg"]), 1), "rec_pg": round(float(r["rec_pg"]), 1),
         "other_pg": round(float(r["other_pg"]), 1), "total_pg": round(float(r["total_pg"]), 1), **rk,
         "n_ranked": int(r["n_ranked"])}
    words = None
    if status == "ready":
        words = (f"{R._place(defense)} allows {d['total_pg']:.1f} points a game to running backs "
                 f"({ordinal(rk['rank_total'])}-most of {d['n_ranked']}): {d['rush_pg']:.1f} rushing "
                 f"({ordinal(rk['rank_rush'])}-most) and {d['rec_pg']:.1f} receiving ({ordinal(rk['rank_rec'])}-most). "
                 f"League average: {lg['rush_pg']:.1f} and {lg['rec_pg']:.1f}.")
    return {"status": status, "games": int(r["games"]), "through_week": r["through_week"], "scoring": scoring_label,
            "defense": d, "league": lg, "words": words}


def ordinal(n: int | None) -> str:
    if n is None:
        return "—"
    n = int(n)
    suf = "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suf}"


# ------------------------------------------------------------------------------------------------------- the line
def line(spread_line, implied, is_home) -> dict:
    """The pregame lean from the game's line (nflverse sign: ``spread_line`` > 0 = the home team favored). ``margin`` >
    0 = this team favored; ``total`` = 2 x implied - margin (so implied = (total + margin) / 2, both sides summing to
    the total)."""
    if spread_line is None or (isinstance(spread_line, float) and math.isnan(spread_line)) or is_home is None:
        return {"spread": None, "total": None, "implied": None, "margin": None, "lean": None,
                "words": "No line yet: historical scenarios only."}
    margin = float(spread_line) if bool(is_home) else -float(spread_line)
    imp = None if implied is None or (isinstance(implied, float) and math.isnan(implied)) else float(implied)
    total = None if imp is None else round(2 * imp - margin, 1)
    by = RULES["underdog_by"]
    lean = "favored" if margin >= by else "underdog" if margin <= -by else "close"
    pts = f"{abs(margin):g}"
    words = {"favored": f"Favored by {pts}", "underdog": f"Underdog by {pts}", "close": "Within 4"}[lean]
    if lean == "close" and margin:
        words += f" ({'favored' if margin > 0 else 'underdog'} by {pts})"
    if total is not None:
        words += f" · {total:g} total · {imp:g} implied points"
    return {"spread": round(-margin, 1), "total": total, "implied": imp, "margin": round(margin, 1), "lean": lean,
            "words": words + ". A spread is an expected margin, not how long a team leads."}


# ------------------------------------------------------------------------------------------------------- script
def script_states(tg: pd.DataFrame, pg: pd.DataFrame, team: str, gsis_id: str, week: int, name: str) -> list[dict]:
    """Behind 9+ / Within 8 / Ahead 9+ in Q3-Q4 over the team's window: team RB rushes / (RB rushes + dropbacks), his
    share of team RB carries and his targets per team dropback in the games he played for this team."""
    w = window_games(tg, team, week)
    thr = through_of(w)
    mine = pg[(pg["gsis_id"] == gsis_id) & (pg["team"] == team) & pg["game_id"].isin(set(w["game_id"]))] if not pg.empty else pg
    played = set(mine["game_id"]) if not mine.empty else set()
    wp = w[w["game_id"].isin(played)]
    out = []
    for key, label, p in STATES:
        rush, db = f"{p}_rb_rush_n", f"{p}_dropback_n"
        games = int(((w[rush] + w[db]) > 0).sum()) if not w.empty else 0
        plays = _sum(w, rush) + _sum(w, db)
        team_rate = rate(_sum(w, rush), plays, games=games, through=thr, min_den=RULES["script_min_plays"])
        if team_rate["status"] == "ready" and games < RULES["script_min_games"]:
            team_rate["status"] = "thin"
        pc = rate(_sum(mine, f"{p}_carries"), _sum(wp, rush), games=len(wp), through=thr)
        pt = rate(_sum(mine, f"{p}_targets"), _sum(wp, db), games=len(wp), through=thr)
        if team_rate["status"] == "ready":
            words = (f"{name} took {pc['num'] or 0} of {pc['den'] or 0} RB carries and drew {pt['num'] or 0} "
                     f"target{'s' if (pt['num'] or 0) != 1 else ''} on {pt['den'] or 0} dropbacks.") if wp.shape[0] else None
        else:
            words = "Too few plays in this state to read."
        out.append({"key": key, "label": label, "team": team_rate, "player_carries": pc, "player_targets": pt,
                    "words": words})
    return out


def script_words(st: dict) -> str:
    t = st["team"]
    if t["num"] is None:
        return "No plays in this state."
    return f"{pct(t)} RB runs · {t['num']} of {t['den']} plays"


# ------------------------------------------------------------------------------------------------------- run table
def _run_side(w: pd.DataFrame, prefix: str, thr) -> dict:
    n = _sum(w, f"{prefix}rb_rush_n")
    return {"success": rate(_sum(w, f"{prefix}rb_rush_success_n"), n, games=len(w), through=thr),
            "stuff": rate(_sum(w, f"{prefix}rb_rush_stuff_n"), n, games=len(w), through=thr),
            "ybc": missing_rate()}


def run_matchup(tg: pd.DataFrame, offense: str, defense: str, week: int) -> dict:
    """The raw paired table (no grade: ``grade`` stays None until the base build's grade exists) and the offense's
    3-vs-3 success trend."""
    wo, wd, lw = window_games(tg, offense, week), window_games(tg, defense, week), league_window(tg, week)
    if wo.empty and wd.empty:
        return {"grade": None, "status": "missing", "games": {"offense": [], "defense": []}, "offense": None,
                "defense": None, "league": None, "trend": None}
    games = {
        "offense": [{"week": int(r["week"]), "opponent": r["opponent"], "n": int(r["rb_rush_n"]),
                     "success_n": int(r["rb_rush_success_n"]), "stuff_n": int(r["rb_rush_stuff_n"])} for r in wo.to_dict("records")],
        "defense": [{"week": int(r["week"]), "opponent": r["opponent"], "n": int(r["def_rb_rush_n"]),
                     "success_n": int(r["def_rb_rush_success_n"]), "stuff_n": int(r["def_rb_rush_stuff_n"])} for r in wd.to_dict("records")]}
    return {"grade": None, "status": "ready", "games": games,
            "offense": _run_side(wo, "", through_of(wo)), "defense": _run_side(wd, "def_", through_of(wd)),
            "league": _run_side(lw, "", through_of(lw)), "trend": trend(wo)}


def trend(wo: pd.DataFrame) -> dict | None:
    b = RULES["trend_block"]
    if len(wo) < 2 * b:
        return {"status": "thin", "recent": None, "prior": None, "change_pp": None, "stuff_change_pp": None,
                "words": f"Needs {2 * b} games; {len(wo)} so far."}
    prior, recent = wo.iloc[:b], wo.iloc[b:]
    mk = RULES["trend_min_carries"]
    rp = rate(_sum(prior, "rb_rush_success_n"), _sum(prior, "rb_rush_n"), games=b, through=through_of(prior), min_den=mk)
    rr = rate(_sum(recent, "rb_rush_success_n"), _sum(recent, "rb_rush_n"), games=b, through=through_of(recent), min_den=mk)
    sp = rate(_sum(prior, "rb_rush_stuff_n"), _sum(prior, "rb_rush_n"), games=b)
    sr = rate(_sum(recent, "rb_rush_stuff_n"), _sum(recent, "rb_rush_n"), games=b)
    if rp["status"] != "ready" or rr["status"] != "ready":
        return {"status": "thin", "recent": rr, "prior": rp, "change_pp": None, "stuff_change_pp": None,
                "words": f"Needs {mk} carries in each three-game block."}
    ch = pp(rr["rate"], rp["rate"])
    sch = pp(sr["rate"], sp["rate"]) if sr["rate"] is not None and sp["rate"] is not None else None
    words = (f"Positive EPA on {pct(rr)} of RB carries over the latest three games ({rr['den']} carries), "
             f"{'up' if ch > 0 else 'down' if ch < 0 else 'level'} from {pct(rp)} in the prior three ({rp['den']}): "
             f"{abs(ch)} percentage point{'s' if abs(ch) != 1 else ''}.")
    return {"status": "ready", "recent": rr, "prior": rp, "change_pp": ch, "stuff_change_pp": sch, "words": words}


# ------------------------------------------------------------------------------------------------------- boxes, blitz
def boxes(tg: pd.DataFrame, pg: pd.DataFrame, offense: str, defense: str, gsis_id: str, week: int, name: str) -> dict:
    wo, wd, lw = window_games(tg, offense, week), window_games(tg, defense, week), league_window(tg, week)
    cm = RULES["coverage_min"]

    def side(w, p):
        return rate(_sum(w, f"{p}rb_box8_n"), _sum(w, f"{p}rb_box_known_n"), games=len(w), through=through_of(w),
                    source=FTN, covered=_sum(w, f"{p}rb_box_known_n"), eligible=_sum(w, f"{p}rb_rush_n"), coverage_min=cm)

    mine = pg[(pg["gsis_id"] == gsis_id) & (pg["team"] == offense) & pg["game_id"].isin(set(wo["game_id"]))] if not pg.empty else pg
    n8, n7 = _sum(mine, "box8_n"), _sum(mine, "box7_n")
    g8 = int((mine["box8_n"] > 0).sum()) if not mine.empty else 0
    g7 = int((mine["box7_n"] > 0).sum()) if not mine.empty else 0
    known, carries = _sum(mine, "box_known_n"), _sum(mine, "pbp_carries")
    enough = (n8 >= RULES["box_min_split"] and n7 >= RULES["box_min_split"] and g8 >= RULES["box_min_games"]
              and g7 >= RULES["box_min_games"] and carries and known / carries >= cm)

    def split(n, s, y, g):
        return {"n": n, "games": g, "success": rate(s, n, source=FTN) if enough else None,
                "ypc": round(y / n, 1) if enough and n else None}

    pl = {"status": "ready" if enough else ("missing" if not known else "thin"),
          "covered": known, "eligible": carries,
          "eight": split(n8, _sum(mine, "box8_success_n"), _sum(mine, "box8_yards"), g8),
          "seven": split(n7, _sum(mine, "box7_success_n"), _sum(mine, "box7_yards"), g7)}
    if enough:
        pl["words"] = (f"{name}: {pct(pl['eight']['success'])} success and {pl['eight']['ypc']} yards a carry on {n8} "
                       f"carries against eight or more; {pct(pl['seven']['success'])} and {pl['seven']['ypc']} on {n7} "
                       f"against seven or fewer. Short yardage can explain part of a gap like this.")
    elif known:
        pl["words"] = (f"{name}: {n8} of {known} charted carries faced eight or more. Too few to compare his results: "
                       f"he needs {RULES['box_min_split']} carries and {RULES['box_min_games']} games in each group.")
    else:
        pl["words"] = None
    return {"defense": side(wd, "def_"), "offense": side(wo, ""), "league": side(lw, ""), "player": pl}


def pass_blitz(tg: pd.DataFrame, defense: str, week: int) -> dict:
    wd, lw = window_games(tg, defense, week), league_window(tg, week)
    cm = RULES["coverage_min"]

    def side(w):
        r = rate(_sum(w, "def_blitz_n"), _sum(w, "def_blitz_known_n"), games=len(w), through=through_of(w), source=FTN,
                 covered=_sum(w, "def_blitz_known_n"), eligible=_sum(w, "def_dropback_n"), coverage_min=cm,
                 min_den=RULES["blitz_min_known"])
        return r

    d, lg = side(wd), side(lw)
    words = None
    if d["status"] == "ready" and lg["rate"] is not None:
        words = (f"{R._place(defense)} blitzed on {d['num']} of {d['den']} charted dropbacks ({pct(d)}). League rate: "
                 f"{pct(lg)}. Blitzing describes pass defense; a crowded box counts defenders at the snap of a run.")
    return {"defense": d, "league": lg, "words": words}


# ------------------------------------------------------------------------------------------------------- role
def role(pg: pd.DataFrame, gsis_id: str, team: str, week: int) -> dict:
    """His last two games for this team against his earlier games in the window (current team only, games played)."""
    mine = pg[(pg["gsis_id"] == gsis_id) & (pg["team"] == team) & (pg["week"] < int(week))].sort_values("week") if not pg.empty else pg
    mine = mine.tail(RULES["window"] + 2) if not mine.empty else mine
    if mine.empty or len(mine) < 2 + RULES["role_prior_min_games"]:
        return {"status": "thin" if not mine.empty else "missing", "prior": None, "last2": None, "flag": None,
                "through_week": through_of(mine) if not mine.empty else None}
    last2, prior = mine.tail(2), mine.iloc[:-2].tail(RULES["window"])

    def per(df):
        n = len(df)
        return {"games": n, "weeks": [int(x) for x in df["week"]], "carries_pg": round(_sum(df, "carries") / n, 1),
                "targets_pg": round(_sum(df, "targets") / n, 1), "rz_pg": round(_sum(df, "rz_touches") / n, 1),
                "targets": _sum(df, "targets"), "carries": _sum(df, "carries")}

    a, b = per(prior), per(last2)
    dc, dt = b["carries_pg"] - a["carries_pg"], b["targets_pg"] - a["targets_pg"]
    flag = None
    if abs(dt) >= RULES["role_targets_pg"]:
        flag = "targets_down" if dt < 0 else "targets_up"
    elif abs(dc) >= RULES["role_carries_pg"]:
        flag = "carries_down" if dc < 0 else "carries_up"
    return {"status": "ready", "prior": a, "last2": b, "flag": flag, "through_week": through_of(mine)}


# ------------------------------------------------------------------------------------------------------- the week
WEEK_PROJ_SQL = """select distinct on (gsis_id) gsis_id, player_name, team, opponent, game_id, is_home, spread_line,
                          implied_team_total, proj_carries, proj_targets, report_status
                   from analytics.mart_player_week_projections
                   where season = %s and week = %s and position = 'RB' and gsis_id is not null
                   order by gsis_id, is_reference_league desc, league_id"""
TEAM_GAME_SQL = "select * from analytics.mart_rb_team_game where season = %s and week < %s"
PLAYER_GAME_SQL = "select * from analytics.mart_rb_player_game where season = %s and week < %s"


def week_data(season: int, week: int) -> dict | None:
    """The marts for one target week (completed games before it only: no lookahead), cached 10 minutes."""
    key = ("wk", int(season), int(week))
    hit = _cache.get(key)
    if hit is not None:
        return hit
    if missing_relations(MARTS):
        return None
    tg = query(TEAM_GAME_SQL, (int(season), int(week)))
    pg = query(PLAYER_GAME_SQL, (int(season), int(week)))
    pj = query(WEEK_PROJ_SQL, (int(season), int(week)))
    for c in ("proj_carries", "proj_targets", "spread_line", "implied_team_total"):
        if c in pj:
            pj[c] = pd.to_numeric(pj[c], errors="coerce")
    latest = None
    if not tg.empty and "latest_charting_pull" in tg and tg["latest_charting_pull"].notna().any():
        latest = str(pd.Timestamp(tg["latest_charting_pull"].max()))
    out = {"tg": tg, "pg": pg, "pj": pj, "latest_charting": latest, "built_at": str(pd.Timestamp(clock.now()))}
    _cache.put(key, out)
    return out


def _split_tab(ctx: R.Ctx, wd: dict, season: int, week: int) -> pd.DataFrame:
    key = ("split", R._ctx_key(ctx), int(season), int(week))
    hit = _cache.get(key)
    if hit is None:
        hit = points_split_table(wd["pg"], wd["tg"], week, ctx.scoring or {})
        _cache.put(key, hit)
    return hit


def _num(x) -> float | None:
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(v) else round(v, 1)


def _last(name: str | None) -> str:
    s = str(name or "").strip()
    parts = [p for p in s.split() if p.rstrip(".").lower() not in ("jr", "sr", "ii", "iii", "iv", "v")]
    return parts[-1] if parts else s


# ------------------------------------------------------------------------------------------------------- the stories
def _facts(wd: dict, tab: pd.DataFrame, offense: str, defense: str, week: int, backs: list[dict]) -> dict:
    """The typed facts every angle reads (one offense-game)."""
    tg, pg = wd["tg"], wd["pg"]
    lead = backs[0]
    return {"split": points_split(tab, defense, None), "tab": tab,
            "script": {b["gsis_id"]: script_states(tg, pg, offense, b["gsis_id"], week, b["player_name"]) for b in backs},
            "run": run_matchup(tg, offense, defense, week),
            "boxes": {b["gsis_id"]: boxes(tg, pg, offense, defense, b["gsis_id"], week, b["player_name"]) for b in backs},
            "role": {b["gsis_id"]: role(pg, b["gsis_id"], offense, week) for b in backs},
            "line": line(lead.get("spread_line"), lead.get("implied_team_total"), lead.get("is_home"))}


def _third(tab: pd.DataFrame, col: str, value, top: bool) -> bool:
    ranked = tab[tab["rank_total"].notna()]
    n = len(ranked)
    if value is None or not n:
        return False
    cut = math.ceil(n / 3)
    return int(value) <= cut if top else int(value) > n - cut


def angle_for(f: dict, backs: list[dict]) -> tuple[str, dict] | None:
    """The first rule that fires (``ANGLES`` order) for this offense-game, with the backs it features."""
    lead = backs[0]
    recv = max(backs, key=lambda b: (b.get("proj_targets") or 0, b.get("proj_carries") or 0))
    ground_ok = (lead.get("proj_carries") or 0) >= RULES["ground_min_carries"]
    recv_ok = (recv.get("proj_targets") or 0) >= RULES["receiving_min_targets"]
    sp = f["split"]
    if sp["status"] == "ready" and sp["defense"]["n_ranked"] >= RULES["split_min_defenses"] and recv_ok:
        d = sp["defense"]
        if (_third(f["tab"], "rank_total", d["rank_total"], True) and _third(f["tab"], "rank_rush", d["rank_rush"], False)
                and _third(f["tab"], "rank_rec", d["rank_rec"], True)):
            return "points_split", {"lead": lead, "recv": recv}
    ln = f["line"]
    st = {s["key"]: s for s in f["script"][lead["gsis_id"]]}
    if (ln["lean"] == "underdog" and ground_ok and (lead.get("proj_targets") or 0) <= RULES["lead_max_targets"]
            and st["behind"]["team"]["status"] == "ready" and st["close"]["team"]["status"] == "ready"
            and st["close"]["team"]["rate"] - st["behind"]["team"]["rate"] >= RULES["script_gap_pp"]):
        return "trail_script", {"lead": lead, "recv": recv if recv["gsis_id"] != lead["gsis_id"] else None}
    bx = f["boxes"][lead["gsis_id"]]
    if (ground_ok and bx["defense"]["status"] == "ready" and bx["player"]["status"] == "ready"
            and _rank_top_third_box(f, bx)):
        return "crowded_box", {"lead": lead}
    tr = (f["run"] or {}).get("trend") or {}
    if (ground_ok and tr.get("status") == "ready" and abs(tr["change_pp"]) >= RULES["trend_min_pp"] * 100
            and tr.get("stuff_change_pp") is not None and tr["stuff_change_pp"] * tr["change_pp"] < 0
            and len(f["run"]["games"]["offense"]) >= RULES["window"]):
        return "changing_conditions", {"lead": lead}
    for b in backs:
        rl = f["role"][b["gsis_id"]]
        if rl["status"] != "ready" or not rl["flag"]:
            continue
        pt, pc = b.get("proj_targets"), b.get("proj_carries")
        if pt is None or pc is None:
            continue
        l2 = rl["last2"]
        # the projection sits on the other side of the change (it expects the old role back)
        odd = {"targets_down": pt > l2["targets_pg"] + 1.0, "targets_up": pt < l2["targets_pg"] - 1.0,
               "carries_down": pc > l2["carries_pg"] + 1.5, "carries_up": pc < l2["carries_pg"] - 1.5}[rl["flag"]]
        need = (pc >= RULES["ground_min_carries"]) if rl["flag"].startswith("carries") else (
            pc >= RULES["ground_min_carries"] or pt >= RULES["receiving_min_targets"])
        if odd and need:
            return "role_watch", {"lead": b}
    return None


def _rank_top_third_box(f: dict, bx: dict) -> bool:
    """The defense's 8+ rate is in the league's top third (each defense's own window, ready ones only)."""
    rates = f.get("box_rates") or []
    v = bx["defense"]["rate"]
    if v is None or len(rates) < RULES["split_min_defenses"]:
        return False
    cut = sorted(rates, reverse=True)[math.ceil(len(rates) / 3) - 1]
    return v >= cut


def box_rates(tg: pd.DataFrame, week: int) -> list[float]:
    out = []
    for d in sorted(set(tg["team"])) if not tg.empty else []:
        w = window_games(tg, d, week)
        r = rate(_sum(w, "def_rb_box8_n"), _sum(w, "def_rb_box_known_n"), covered=_sum(w, "def_rb_box_known_n"),
                 eligible=_sum(w, "def_rb_rush_n"), coverage_min=RULES["coverage_min"])
        if r["status"] == "ready":
            out.append(r["rate"])
    return out


def write(angle: str, who: dict, f: dict, offense: str, defense: str) -> dict:
    """Deterministic copy (v1 templates): headline, preview (<= 40 words), body (the expanded story), watch, risk, and
    the fact keys each sentence rests on. Starts with the football consequence."""
    lead = who["lead"]
    L, OFF, D = lead["player_name"], R._place(offense), R._place(defense)
    lt = _last(L)
    ln = f["line"]
    if angle == "points_split":
        d, lg = f["split"]["defense"], f["split"]["league"]
        rv = who["recv"]
        rl = rv["player_name"]
        other = lead if rv["gsis_id"] != lead["gsis_id"] else None
        head = f"The opening against {D} is through the air."
        prev = (f"{D} gives up {d['total_pg']:.1f} points a game to running backs, but {d['rec_pg']:.1f} come on "
                f"catches. {rl} has the receiving role, with {rv.get('proj_targets') or 0:.1f} projected targets.")
        body = (f"{D} looks inviting at {d['total_pg']:.1f} points a game to running backs ({ordinal(d['rank_total'])}"
                f"-most). Follow the points: {d['rec_pg']:.1f} come through the air ({ordinal(d['rank_rec'])}-most) and "
                f"only {d['rush_pg']:.1f} on the ground ({ordinal(d['rank_rush'])}-most; league {lg['rush_pg']:.1f}). "
                f"{rl} is projected for {rv.get('proj_targets') or 0:.1f} targets"
                + (f", {other['player_name']} for most of the {other.get('proj_carries') or 0:.0f} projected carries."
                   if other else ".")
                + " Watch who stays on the field on passing downs.")
        watch = "Who takes the passing downs and the two-minute drill."
        risk = (f"If {_last(other['player_name'])} keeps the passing downs, {_last(rl)}'s receiving opportunity shrinks."
                if other else f"A run-heavy script would lean on the ground, where {D} has been stingy.")
        keys = ["split.total_pg", "split.rec_pg", "split.rush_pg", "proj.targets"]
    elif angle == "trail_script":
        st = {s["key"]: s for s in f["script"][lead["gsis_id"]]}
        b, c = st["behind"], st["close"]
        rv = who.get("recv")
        head = f"{lt} needs {OFF} to keep it close."
        prev = (f"{OFF} is an underdog by {abs(ln['margin']):g}. Trailing by nine or more in second halves, its backs ran "
                f"on {pct(b['team'])} of plays, against {pct(c['team'])} in close games. {lt} is projected for "
                f"{lead.get('proj_targets') or 0:.1f} targets.")
        body = (f"{OFF} is a {abs(ln['margin']):g}-point underdog against {D}. Over its last six games, when it trailed by "
                f"nine or more in the second half, its backs ran on {b['team']['num']} of {b['team']['den']} plays "
                f"({pct(b['team'])}); within eight, {c['team']['num']} of {c['team']['den']} ({pct(c['team'])}). "
                f"{L} gets the early-down work and is projected for only {lead.get('proj_targets') or 0:.1f} targets. "
                + (f"{rv['player_name']} has the bigger receiving role ({rv.get('proj_targets') or 0:.1f} projected targets). "
                   if rv else "")
                + "A spread is an expected margin, not a promise that the game gets away.")
        watch = f"Whether {lt} stays on the field when {OFF} has to throw."
        risk = f"If {OFF} keeps it within a score, his early-down workload holds up."
        keys = ["line.margin", "script.behind.team", "script.close.team", "proj.targets"]
    elif angle == "crowded_box":
        bx = f["boxes"][lead["gsis_id"]]
        d, lg, pl = bx["defense"], bx["league"], bx["player"]
        head = f"{D} crowds the line."
        prev = (f"{D} put eight or more in the box on {pct(d)} of running back carries ({d['num']} of {d['den']}). "
                f"League: {pct(lg)}. {lt} has {pl['eight']['n']} charted carries against eight or more.")
        body = (f"{D} put eight or more defenders in the box on {d['num']} of {d['den']} RB carries over its last "
                f"{d['games']} games ({pct(d)}; league {pct(lg)}). {pl['words']} A box count alone is not a start or "
                f"sit call.")
        watch = f"How often {OFF} throws on early downs to pull the extra defender out."
        risk = "Eight in the box is routine in short yardage; part of a split like this is where the carries come."
        keys = ["boxes.defense", "boxes.league", "boxes.player"]
    elif angle == "changing_conditions":
        tr = f["run"]["trend"]
        up = tr["change_pp"] > 0
        opps = ", ".join(g["opponent"] for g in f["run"]["games"]["offense"][-3:])
        head = f"{OFF}'s run game is {'getting better' if up else 'slipping'}."
        prev = (f"Positive-EPA rate on {OFF}'s RB carries went from {pct(tr['prior'])} to {pct(tr['recent'])} between the "
                f"prior three games and the last three. Stops at or behind the line moved the same way.")
        body = (f"{tr['words']} Carries stopped at or behind the line moved "
                f"{abs(tr['stuff_change_pp'])} points the same way. The last three came against {opps}; check whether "
                f"{D} is a stronger front than those before reading too much into it. Results include the line, the "
                f"scheme and the runner: no individual blocking credit.")
        watch = f"{L}'s first-down carries: success early is where the change shows."
        risk = f"Three games is a short run; a stronger front in {D} can erase it."
        keys = ["run.trend.recent", "run.trend.prior", "run.trend.stuff_change_pp"]
    else:  # role_watch
        rl = f["role"][lead["gsis_id"]]
        a, b = rl["prior"], rl["last2"]
        flag = rl["flag"]
        if flag.startswith("targets"):
            head = (f"Watch the targets if {OFF} falls behind." if flag == "targets_down" else f"{lt}'s passing-down role is growing.")
            prev = (f"{lt} averaged {b['carries_pg']:.0f} carries over his last two games, but drew {b['targets']} "
                    f"target{'s' if b['targets'] != 1 else ''} in total. ISAF still projects "
                    f"{lead.get('proj_targets') or 0:.1f} targets against {D}.")
        else:
            head = f"{lt}'s carries {'dropped' if flag == 'carries_down' else 'jumped'}. Is it real?"
            prev = (f"{lt} averaged {b['carries_pg']:.1f} carries over his last two games, against {a['carries_pg']:.1f} "
                    f"before. ISAF projects {lead.get('proj_carries') or 0:.1f} carries against {D}.")
        body = (f"{L} averaged {b['carries_pg']:.1f} carries and {b['targets_pg']:.1f} targets over his last two games, "
                f"against {a['carries_pg']:.1f} and {a['targets_pg']:.1f} in the {a['games']} before. His red-zone touches "
                f"went from {a['rz_pg']:.1f} to {b['rz_pg']:.1f} a game. ISAF still projects "
                f"{lead.get('proj_carries') or 0:.1f} carries and {lead.get('proj_targets') or 0:.1f} targets against {D}. "
                f"Two games are a reason to watch, not a verdict.")
        watch = (f"{OFF}'s first hurry-up series: if {lt} stays on the field and gets a look, the receiving work his "
                 f"projection expects is there." if flag == "targets_down" else "Who gets the first two series.")
        risk = "Two games can be game script or an injury elsewhere; the projection expects the longer pattern."
        keys = ["role.last2", "role.prior", "proj.carries", "proj.targets"]
    return {"angle": angle, "angle_label": ANGLE_LABEL[angle], "headline": head, "preview": clip_words(prev, 40),
            "body": body, "watch": watch, "risk": risk, "fact_keys": keys}


def clip_words(s: str, n: int) -> str:
    """Whole sentences up to ``n`` words (the first sentence is always kept, cut at ``n`` words if it alone is longer)."""
    sents = re.split(r"(?<=[.!?])\s+", s.strip())
    out: list[str] = []
    for x in sents:
        if len(" ".join(out + [x]).split()) > n:
            break
        out.append(x)
    if not out:
        words = sents[0].split()[:n]
        return " ".join(words).rstrip(",;:") + "…"
    return " ".join(out)


def _values(b: dict) -> list[dict]:
    return [{"key": "proj_carries", "label": "Proj. carries", "value": _num(b.get("proj_carries"))},
            {"key": "proj_targets", "label": "Proj. targets", "value": _num(b.get("proj_targets"))},
            {"key": "proj_points", "label": "Proj. points", "value": _num(b.get("proj_points"))}]


def _backs(rows: list[dict]) -> list[dict]:
    """One offense's backs, the lead (most projected carries) first."""
    return sorted(rows, key=lambda b: (-(b.get("proj_carries") or 0), -(b.get("proj_targets") or 0), b["gsis_id"]))


def feature(ctx: R.Ctx, season: int, week: int, frame: pd.DataFrame, team: int | None = None) -> dict:
    """The board's ``rb_feature``. ``frame``: the board's RB rows **before** filters and paging (every RB with a game,
    still to play, nobody ruled out — ``board`` passes it after its availability gate), with proj_points and, in a
    real league, rostered_by_roster_id."""
    base = {"season": season, "week": week, "method_version": METHOD, "research_only": True, "words": WORDS,
            "stories": [], "mine": [], "fired": {}, "suppressed": {}, "through_week": None, "cutoff_utc": None}
    try:
        wd = week_data(season, week)
        if wd is None:
            return {**base, "status": "missing"}
        if frame is None or frame.empty or wd["tg"].empty:
            return {**base, "status": "empty"}
        tab = _split_tab(ctx, wd, season, week)
        pj = wd["pj"].set_index("gsis_id")
        brates = box_rates(wd["tg"], week)
        cand: list[dict] = []
        fired: dict[str, int] = {}
        supp: dict[str, int] = {}
        df = frame[frame["game_state"].isna()] if "game_state" in frame else frame
        for (off, gid), grp in df.groupby(["team", "game_id"]):
            rows = []
            for r in grp.to_dict("records"):
                p = pj.loc[r["gsis_id"]].to_dict() if r["gsis_id"] in pj.index else {}
                if r.get("proj_points") is None or (isinstance(r.get("proj_points"), float) and math.isnan(r["proj_points"])):
                    continue
                rows.append({**p, **{k: r.get(k) for k in ("gsis_id", "player_name", "headshot_url", "proj_points",
                                                           "rostered_by_roster_id", "opponent", "is_home", "kickoff_at")}})
            rows = [b for b in rows if b.get("proj_carries") is not None and not pd.isna(b.get("proj_carries"))]
            if not rows:
                supp["no_projection"] = supp.get("no_projection", 0) + 1
                continue
            backs = _backs(rows)
            dfn = backs[0]["opponent"]
            f = _facts(wd, tab, off, dfn, week, backs)
            f["box_rates"] = brates
            got = angle_for(f, backs)
            if got is None:
                supp["no_rule"] = supp.get("no_rule", 0) + 1
                continue
            angle, who = got
            fired[angle] = fired.get(angle, 0) + 1
            txt = write(angle, who, f, off, dfn)
            lead = who["lead"]
            players = [{"gsis_id": b["gsis_id"], "player_name": b["player_name"], "headshot_url": b.get("headshot_url"),
                        "proj_carries": _num(b.get("proj_carries")), "proj_targets": _num(b.get("proj_targets")),
                        "proj_points": _num(b.get("proj_points")),
                        "rostered_by_roster_id": _int(b.get("rostered_by_roster_id")),
                        "mine": team is not None and _int(b.get("rostered_by_roster_id")) == int(team)} for b in backs]
            cand.append({
                "id": f"{season}-{week}-{off}-{gid}", "angle": angle, "angle_label": txt["angle_label"],
                "game_id": gid, "offense": off, "defense": dfn, "is_home": _bool(lead.get("is_home")),
                "kickoff_at": _iso(lead.get("kickoff_at")), "lead_gsis_id": lead["gsis_id"], "players": players,
                "headline": txt["headline"], "preview": txt["preview"], "values": _values(lead),
                "fact_keys": txt["fact_keys"],
                "_rank": (ANGLES.index(angle), -((lead.get("proj_carries") or 0) + (lead.get("proj_targets") or 0)), gid, off)})
        cand.sort(key=lambda c: c["_rank"])
        stories = pick(cand)
        mine = pick([c for c in cand if any(p["mine"] for p in c["players"])]) if team is not None else []
        for c in cand:
            c.pop("_rank", None)
        thr = through_of(wd["tg"])
        return {**base, "status": "ready" if stories else "empty", "stories": stories, "mine": mine, "fired": fired,
                "suppressed": supp, "through_week": thr, "cutoff_utc": wd["latest_charting"] or wd["built_at"]}
    except Exception:  # noqa: BLE001 - editorial: the board stands without it
        return {**base, "status": "missing"}


def pick(cand: list[dict]) -> list[dict]:
    """Up to three stories from different games, favoring different angles (a second story of an angle already shown
    waits until every angle present has one)."""
    out: list[dict] = []
    games: set = set()
    seen: set = set()
    for pass_ in (0, 1):
        for c in cand:
            if len(out) >= RULES["max_stories"]:
                break
            if c["game_id"] in games or any(c is o for o in out):
                continue
            if pass_ == 0 and c["angle"] in seen:
                continue
            out.append(c)
            games.add(c["game_id"])
            seen.add(c["angle"])
    rank = {id(c): i for i, c in enumerate(cand)}
    return [{k: v for k, v in c.items() if k != "_rank"} for c in sorted(out, key=lambda c: rank[id(c)])]


def _int(x) -> int | None:
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(v) else int(v)


def _bool(x) -> bool | None:
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return None
    return bool(x)


def _iso(x) -> str | None:
    if x is None or (not isinstance(x, str) and pd.isna(x)):
        return None
    return pd.Timestamp(x).isoformat()


# ------------------------------------------------------------------------------------------------------- the evidence
class Bad(R.BadRequest):
    pass


GSIS = re.compile(r"^00-\d{7}$")


def story(league: str, gsis_id: str, *, team: int | None = None, source: str | None = None) -> dict:
    if not isinstance(gsis_id, str) or not GSIS.match(gsis_id):
        raise Bad("gsis_id is a player id like 00-0041496.")
    ctx = R.context(league, source)
    season, week = ctx.season, ctx.week
    head = {"season": season, "week": week, "method_version": METHOD, "research_only": True, "words": WORDS}
    if week is None:
        return {**head, "status": "missing", "notice": "The regular season is over."}
    wd = week_data(season, week)
    if wd is None:
        return {**head, "status": "missing", "notice": "These matchups arrive with the next data refresh."}
    pj = wd["pj"]
    me = pj[pj["gsis_id"] == gsis_id]
    if me.empty:
        return {**head, "status": "missing", "notice": "No game this week for this running back."}
    m = me.iloc[0].to_dict()
    off, dfn, gid = m["team"], m["opponent"], m["game_id"]
    mates = pj[(pj["team"] == off) & (pj["game_id"] == gid)]
    ids = sorted(set(mates["gsis_id"]))
    pts = R.projections(ctx, week, ids).set_index("gsis_id")["proj_points"].to_dict()
    rows = []
    for r in mates.to_dict("records"):
        r["proj_points"] = pts.get(r["gsis_id"])
        rows.append(r)
    backs = _backs([r for r in rows if r.get("proj_carries") is not None and not pd.isna(r.get("proj_carries"))])
    if not any(b["gsis_id"] == gsis_id for b in backs):
        backs = _backs(rows)
    me_row = next(b for b in backs if b["gsis_id"] == gsis_id)
    order = [me_row] + [b for b in backs if b["gsis_id"] != gsis_id]
    tab = _split_tab(ctx, wd, season, week)
    f = _facts(wd, tab, off, dfn, week, order)
    f["box_rates"] = box_rates(wd["tg"], week)
    scoring_label = refleague.label(league) if refleague.is_reference(league) else ctx.league_name
    # the offense-game's story (the same rule the feature runs, on the same backs), told when it features this back
    fb = _facts(wd, tab, off, dfn, week, _backs(backs))
    fb["box_rates"] = f["box_rates"]
    got = angle_for(fb, _backs(backs))
    st = None
    if got is not None and gsis_id in {w["gsis_id"] for w in got[1].values() if isinstance(w, dict)}:
        st = write(got[0], got[1], fb, off, dfn)
    rl = f["role"][gsis_id]
    lead_id = _backs(backs)[0]["gsis_id"]
    recv_id = max(backs, key=lambda b: (b.get("proj_targets") or 0, b.get("proj_carries") or 0))["gsis_id"]
    teammates = [{"gsis_id": b["gsis_id"], "player_name": b["player_name"], "proj_carries": _num(b.get("proj_carries")),
                  "proj_targets": _num(b.get("proj_targets")), "proj_points": _num(b.get("proj_points")),
                  "role": "lead" if b["gsis_id"] == lead_id else "receiving" if b["gsis_id"] == recv_id else "other"}
                 for b in _backs(backs)]
    sp = points_split(tab, dfn, scoring_label)
    sp["scoring"] = scoring_label
    run = f["run"]
    kick = query("select kickoff_at from analytics.dim_game where game_id = %s", (gid,))
    kickoff = _iso(kick["kickoff_at"].iloc[0]) if not kick.empty else None
    out = {
        **head, "status": "ready", "game_id": gid, "offense": off, "defense": dfn, "kickoff_at": kickoff,
        "is_home": _bool(m.get("is_home")), "scoring": scoring_label,
        "as_of": wd["latest_charting"] or wd["built_at"], "through_week": through_of(wd["tg"]),
        "player": {"gsis_id": gsis_id, "player_name": me_row["player_name"],
                   "headshot_url": None, "proj_carries": _num(me_row.get("proj_carries")),
                   "proj_targets": _num(me_row.get("proj_targets")), "proj_points": _num(me_row.get("proj_points"))},
        "teammates": teammates,
        "story": st,
        "watch": watch_block(me_row, f, st, off, dfn),
        "points_split": sp,
        "script": {"line": f["line"], "states": f["script"][gsis_id],
                   "note": "Historical Q3-Q4 plays by the score at the snap, last six games. Switching the score "
                           "never changes a projection."},
        "run": run,
        "boxes": f["boxes"][gsis_id],
        "pass_blitz": pass_blitz(wd["tg"], dfn, week),
        "role": rl,
        "links": {"player": f"/player/{gsis_id}", "film": f"/player/{gsis_id}?tab=film",
                  "game_log": f"/player/{gsis_id}?tab=log"},
        "personal": personal(ctx, team, gsis_id, week),
        "method": {"window": f"Last {RULES['window']} completed regular-season team games before week {week}, byes "
                             f"skipped; offense and defense counted separately; league = every team's own window.",
                   "success": "Positive EPA on an eligible RB carry (no scrambles, kneels, nullified plays or two-point tries).",
                   "sources": [PBP, FTN], "rules": RULES},
    }
    return out


def watch_block(b: dict, f: dict, st: dict | None, offense: str, defense: str) -> dict:
    """What to watch: a concise claim, two supporting facts, one reason it could fail, the three values."""
    gid = b["gsis_id"]
    facts: list[str] = []
    sp = f["split"]
    if sp["status"] == "ready":
        d = sp["defense"]
        facts.append(f"{R._place(defense)} allows {d['rush_pg']:.1f} rushing and {d['rec_pg']:.1f} receiving points a "
                     f"game to running backs.")
    rl = f["role"].get(gid) or {}
    if rl.get("status") == "ready":
        a, l2 = rl["prior"], rl["last2"]
        facts.append(f"Last two games: {l2['carries_pg']:.1f} carries and {l2['targets_pg']:.1f} targets a game "
                     f"(before: {a['carries_pg']:.1f} and {a['targets_pg']:.1f}).")
    tr = ((f.get("run") or {}).get("trend") or {})
    if len(facts) < 2 and tr.get("status") == "ready":
        facts.append(tr["words"])
    claim = st["headline"] if st else f"{_last(b['player_name'])} against {R._place(defense)}: the evidence, no story this week."
    risk = st["risk"] if st else None
    return {"claim": claim, "facts": facts[:2], "risk": risk, "values": _values(b)}


def personal(ctx: R.Ctx, team: int | None, gsis_id: str, week: int) -> dict | None:
    """With a team (a house league): whether he is on that roster and the slot ISAF's lineup gives him. Never part of a
    public story id or link."""
    if team is None or not ctx.house:
        return None
    try:
        ro = R.rostered(ctx)
        hit = ro[(ro["gsis_id"] == gsis_id)]
        if hit.empty or _int(hit.iloc[0].get("rostered_by_roster_id")) != int(team):
            return None
        lr = query("""select slot from analytics.mart_lineup_recommendation
                      where league_id = %s and season = %s and week = %s and roster_id = %s and gsis_id = %s""",
                   (ctx.league_id, ctx.season, int(week), int(team), gsis_id))
        slot = None if lr.empty else lr["slot"].iloc[0]
        words = (f"On your roster. ISAF's lineup starts him at {slot}; this story does not change that."
                 if slot else "On your roster, on the bench in ISAF's lineup; this story does not change that.")
        return {"team": int(team), "slot": slot, "words": words}
    except Exception:  # noqa: BLE001 - the personal note is optional
        return None


@router.get("/api/matchups/rb/story")
def story_route(league: str, gsis_id: str, response: Response, team: int | None = None, source: str | None = None):
    from .main import _research
    return _research(story(league, gsis_id, team=team, source=source), league, response)
