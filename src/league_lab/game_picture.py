"""The game picture (plan UH-1): who is on the field on BOTH sides of a player's game, and how each unit has played lately.

Andrew (2026-12-27): "an O-line could be banged up, but the defense's cornerback could be injured ... their O-line
might be banged up, but their defense might be really good. And so the whole nature of the game could be changed."
D5 / E4 tested the player's own offensive line in isolation and dropped it. This module builds the rest of the game:

* ``ops.gx_team_week``   one row per team x regular-season week (every scheduled game, played or not): the health of
  the offensive line by slot, of the defense by unit, of the offense's skill group and quarterback, and each side's
  recent form in the trenches. Everything is as of the week: history from the team's played games before it, this
  week's availability from the week's injury report and the reserve lists (D5's rule, extended to defenders).
* ``ops.gx_player_week`` one row per ``int_player_week_universe`` row: his offense, the defense he faces, his own
  defense and the opposing offense (they set the game's script), and the two sides put against each other.

"Football is short term" is built in: a starter is who played the team's last four games, a pass rusher is who got
the pressures in its last eight, form is the last five games. No career, draft or last-season quality inputs (E4's
were the long-history version, and dropped).

The functions are pure (DataFrames in, DataFrames out) so the rules are pinned on fixtures
(``tests/test_game_picture.py``); ``build`` reads the warehouse and writes the two tables.
"""

from __future__ import annotations

import logging
import math
import time
from collections import Counter
from datetime import UTC, datetime

import numpy as np
import pandas as pd

log = logging.getLogger(__name__)

TEAM_TABLE = "ops.gx_team_week"
TABLE = "ops.gx_player_week"
VERSION = "gx1.0"

# ------------------------------------------------------------------------------ the rules
STARTER_GAMES = 4        # a unit's starters: the most snaps over the team's newest four played games of the season
ROLE_GAMES = 8           # roles (pass-rush, coverage, tackle shares): the newest eight played games of the season
FORM_GAMES = 5           # recent form: the newest five played games (may reach into last season early in the year)
SCRIPT_GAMES = 16        # the offense's run rate when ahead / behind: the newest sixteen played games
OL_STARTERS = 5
DEF_STARTERS = 11
ROOKIE_STARTS = 8        # an inexperienced quarterback: fewer than 8 career starts (since 2016), D5's rule
TOP_RUSHER_MIN_PRESSURES = 4   # the top pass rusher needs at least this many pressures over the role window
SPREAD_SD = 13.5         # P(win) from the spread: a normal with this sd (the usual NFL figure)
OUT_STATUSES = ("Out", "Doubtful")
RESERVE_STATUSES = ("RES", "PUP", "SUS", "EXE", "NON")
ON_TEAM_STATUSES = ("ACT", "INA")
TEAM_ALIASES = {"OAK": "LV", "SD": "LAC", "STL": "LA"}

OL_POSITIONS = ("T", "G", "C", "OL", "OT", "OG")   # the snap file's codes; OL = a lineman it did not place
OL_KIND = {"T": "T", "OT": "T", "G": "G", "OG": "G", "C": "C"}
DEF_UNITS = {"DE": "dl", "DT": "dl", "NT": "dl", "LB": "lb", "CB": "cb", "FS": "s", "SS": "s", "DB": "s"}
OL_SLOTS = ("LT", "LG", "C", "RG", "RT")


def team_code(t):
    return TEAM_ALIASES.get(t, t)


def win_prob(team_spread: float | None) -> float | None:
    """P(the team wins) from its spread (positive = favored): Phi(spread / 13.5)."""
    if team_spread is None or (isinstance(team_spread, float) and math.isnan(team_spread)):
        return None
    return 0.5 * (1.0 + math.erf(team_spread / SPREAD_SD / math.sqrt(2.0)))


def unavailable(report_status, roster_status, roster_team, team) -> tuple[bool, bool]:
    """(out_injured, gone) for week W. Out / Doubtful on the week's report or on a reserve list with this team =
    out_injured; otherwise not on this team's roster as ACT / INA = gone (released, traded, practice squad).
    ACT vs INA is never told apart: INA is the game-day inactive list."""
    out = report_status in OUT_STATUSES or (roster_team == team and roster_status in RESERVE_STATUSES)
    gone = (not out) and not (roster_team == team and roster_status in ON_TEAM_STATUSES)
    return bool(out), bool(gone)


def _rate(num, den):
    return float(num) / float(den) if den and den > 0 and num is not None and not pd.isna(num) else np.nan


# ------------------------------------------------------------------------------ unit health
def unit_health(window: pd.DataFrame, roles: pd.DataFrame, status: dict, team: str, last_game: str | None,
                slots: dict[str, str] | None = None) -> dict:
    """The health of one team's units for one week.

    ``window``: the player-game rows (gsis_id, game_id, pos, offense_snaps, defense_snaps) of the team's newest
    STARTER_GAMES played games before the week. ``roles``: the same over ROLE_GAMES with def_pressures,
    def_targets, def_tackles (NaN where PFR has no row). ``status``: gsis_id -> (report_status, roster_status,
    roster_team). ``last_game``: the game_id of the newest window game ("newly out" = he played it). ``slots``:
    gsis_id -> LT / LG / C / RG / RT from the depth chart before the week (missing: only T / G / C is known).
    """
    slots = slots or {}
    out: dict = {}

    def is_out(pid):
        rep, ros, rteam = status.get(pid, (None, None, None))
        o, g = unavailable(rep, ros, rteam, team)
        return o or g

    played_last = set(window.loc[window["game_id"] == last_game, "gsis_id"]) if last_game is not None else set()

    # ---- the offensive line: the five linemen with the most snaps over the window
    ol = window[window["pos"].isin(OL_POSITIONS)]
    team_off = window.groupby("game_id")["offense_snaps"].max().sum()
    tot = ol.groupby("gsis_id").agg(snaps=("offense_snaps", "sum"), pos=("pos", "last")).reset_index()
    tot = tot.reindex(columns=["gsis_id", "snaps", "pos"])
    tot = tot.sort_values(["snaps", "gsis_id"], ascending=[False, True]).head(OL_STARTERS)
    tot["slot"] = [slots.get(p) for p in tot["gsis_id"]]
    # tackle / guard / center: the depth chart's slot first, else the snap file's code
    tot["pos"] = [{"LT": "T", "RT": "T", "LG": "G", "RG": "G", "C": "C"}.get(sl) or OL_KIND.get(ps) for sl, ps in zip(tot["slot"], tot["pos"], strict=True)]
    tot["out"] = np.array([is_out(p) for p in tot["gsis_id"]], dtype=bool)
    o = tot.loc[tot["out"]]
    out["ol_starters"] = len(tot)
    out["ol_out"] = len(o)
    out["ol_t_out"] = int((o["pos"] == "T").sum())
    out["ol_g_out"] = int((o["pos"] == "G").sum())
    out["ol_c_out"] = int((o["pos"] == "C").sum())
    out["ol_lt_out"] = int((o["slot"] == "LT").sum())
    out["ol_rt_out"] = int((o["slot"] == "RT").sum())
    out["ol_left_out"] = int(o["slot"].isin(["LT", "LG"]).sum())
    out["ol_right_out"] = int(o["slot"].isin(["RT", "RG"]).sum())
    out["ol_slot_known"] = int(tot["slot"].notna().sum())
    out["ol_new_out"] = int(o["gsis_id"].isin(played_last).sum())
    out["ol_share_out"] = round(_rate(o["snaps"].sum(), team_off), 4) if team_off else np.nan
    # continuity: how many different starting fives the window's games had (1 = the same five every game)
    fives = Counter()
    for _, g in ol.groupby("game_id"):
        fives[frozenset(g.sort_values(["offense_snaps", "gsis_id"], ascending=[False, True]).head(OL_STARTERS)["gsis_id"])] += 1
    out["ol_lineups"] = len(fives)
    out["ol_out_ids"] = ",".join(sorted(o["gsis_id"]))

    # ---- the defense: the eleven defenders with the most snaps over the window
    d = window[window["pos"].isin(DEF_UNITS) & (window["defense_snaps"] > 0)]
    team_def = d.groupby("game_id")["defense_snaps"].max().sum()
    dt = d.groupby("gsis_id").agg(snaps=("defense_snaps", "sum"), pos=("pos", "last")).reset_index()
    dt = dt.reindex(columns=["gsis_id", "snaps", "pos"])
    dt = dt.sort_values(["snaps", "gsis_id"], ascending=[False, True])
    dt["unit"] = dt["pos"].map(DEF_UNITS)
    starters = dt.head(DEF_STARTERS).copy()
    starters["out"] = np.array([is_out(p) for p in starters["gsis_id"]], dtype=bool)
    so = starters.loc[starters["out"]]
    out["d_starters"] = len(starters)
    out["d_out"] = len(so)
    for u in ("dl", "lb", "cb", "s"):
        out[f"d_{u}_out"] = int((so["unit"] == u).sum())
    out["d_cb_out_ids"] = ",".join(sorted(so.loc[so["unit"] == "cb", "gsis_id"]))      # UH-2: who they are
    out["d_new_out"] = int(so["gsis_id"].isin(played_last).sum())
    out["d_share_out"] = round(_rate(so["snaps"].sum(), team_def * DEF_STARTERS), 4) if team_def else np.nan
    cbs = dt[dt["unit"] == "cb"]
    out["d_cb1_out"] = int(is_out(cbs.iloc[0]["gsis_id"])) if len(cbs) else np.nan
    out["d_cb1_id"] = cbs.iloc[0]["gsis_id"] if len(cbs) else None
    out["d_out_ids"] = ",".join(sorted(so["gsis_id"]))

    # ---- roles over the longer window: whose pressures, coverage targets and tackles are missing this week
    r = roles[roles["pos"].isin(DEF_UNITS)]
    rt = r.groupby("gsis_id")[["def_pressures", "def_targets", "def_tackles"]].sum(min_count=1).reset_index()
    rt["out"] = np.array([is_out(p) for p in rt["gsis_id"]], dtype=bool)
    for col, name in (("def_pressures", "d_press_share_out"), ("def_targets", "d_cov_share_out"), ("def_tackles", "d_tackle_share_out")):
        total = rt[col].sum(min_count=1)
        out[name] = round(_rate(rt.loc[rt["out"], col].sum(), total), 4) if pd.notna(total) and total > 0 else np.nan
    top = rt.dropna(subset=["def_pressures"]).sort_values(["def_pressures", "gsis_id"], ascending=[False, True])
    if len(top) and top.iloc[0]["def_pressures"] >= TOP_RUSHER_MIN_PRESSURES:
        out["d_top_rusher_out"], out["d_top_rusher_id"] = int(bool(top.iloc[0]["out"])), top.iloc[0]["gsis_id"]
    else:
        out["d_top_rusher_out"], out["d_top_rusher_id"] = np.nan, None
    return out


# ------------------------------------------------------------------------------ recent form
FORM_SUMS = {   # the form rates: numerator, denominator (columns of the team-game facts; the d_ twins are "allowed")
    "pressure_rate": ("pressured", "pfr_dropbacks"),
    "sack_rate": ("sacks", "dropbacks"),
    "rb_success": ("rb_rush_success_n", "rb_rush_n"),
    "rb_stuff": ("rb_rush_stuff_n", "rb_rush_n"),
    "rb_ypc": ("rb_rush_yards", "rb_rush_n"),
    "ybc": ("ybc", "ybc_carries"),
    "pass_epa": ("pass_epa", "dropbacks"),
    "rush_epa": ("rush_epa", "rushes"),
    "explosive_pass": ("explosive_pass_n", "dropbacks"),
    "ppg": ("points", "games"),
}


def rolling_form(games: pd.DataFrame, side: str, n: int = FORM_GAMES) -> dict:
    """Sum the newest ``n`` played games (rows already filtered to before the week, newest last) and divide.
    ``side``: 'o' reads the offense's columns, 'd' the ``def_`` twins (what the defense allowed)."""
    g = games.tail(n)
    pre = "" if side == "o" else "def_"
    out = {f"f_{side}_games": len(g)}
    for name, (num, den) in FORM_SUMS.items():
        if den == "games":
            out[f"f_{side}_{name}"] = _rate(g[pre + num].sum(), len(g)) if len(g) else np.nan
            continue
        d = g[pre + den].sum(min_count=1)
        nn = g.loc[g[pre + den].notna(), pre + num].sum(min_count=1)
        out[f"f_{side}_{name}"] = _rate(nn, d) if pd.notna(d) and pd.notna(nn) else np.nan
    return out


def script_lean(games: pd.DataFrame, n: int = SCRIPT_GAMES) -> dict:
    """The offense's RB run rate in the second half when ahead by 9+ and when behind by 9+ over the newest ``n``
    played games (RB rushes / (RB rushes + dropbacks)); NaN under 30 plays in a state."""
    g = games.tail(n)
    out = {}
    for st in ("lead", "trail", "close"):
        r, p = g[f"s_{st}_rb_rush_n"].sum(), g[f"s_{st}_dropback_n"].sum()
        out[f"sc_run_rate_{st}"] = _rate(r, r + p) if (r + p) >= 30 else np.nan
    return out


# ------------------------------------------------------------------------------ team-week
def team_week(spine: pd.DataFrame, pg: pd.DataFrame, facts: pd.DataFrame, status: pd.DataFrame, reports: set,
              slots: pd.DataFrame, season_only: int | None = None) -> pd.DataFrame:
    """One team's rows of ``ops.gx_team_week`` (``team_week_by_team`` calls it per team and adds the league-wide
    inputs). ``spine``: every team x scheduled REG game (season, week, team, opponent, game_id,
    is_played, starting_qb_id, kickoff_at). ``pg``: player-games. ``facts``: team-game facts of played games.
    ``status``: (gsis_id, season, week) -> report_status, roster_status, roster_team. ``reports``: the (season, week,
    team) whose injury report is out. ``slots``: (gsis_id, season, week) -> slot, as of before the week.
    ``skill``: (season, week, team) -> target_share_out, carry_share_out (D5's window). ``season_only``: that season's rows only (the
    earlier seasons are still read, for the form that reaches back)."""
    spine = spine.sort_values(["team", "season", "week"]).reset_index(drop=True)
    pg_by = {k: v for k, v in pg.groupby(["season", "team"], sort=False)}
    st_by = {k: v for k, v in status.groupby(["season", "week"], sort=False)}
    slot_by = {k: dict(zip(v["gsis_id"], v["slot"], strict=True)) for k, v in slots.groupby(["season", "week"], sort=False)} if len(slots) else {}
    facts = facts.sort_values(["team", "season", "week"])
    facts_by = {k: v for k, v in facts.groupby("team", sort=False)}
    rows = []
    for (team, season), sp in spine.groupby(["team", "season"], sort=False):
        if season_only is not None and season != season_only:
            continue
        tpg = pg_by.get((season, team))
        played_games = sp[sp["is_played"]]
        for r in sp.itertuples(index=False):
            row = {"season": season, "week": r.week, "team": team, "opponent": r.opponent, "game_id": r.game_id}
            before = played_games[played_games["week"] < r.week]
            row["n_before"] = len(before)
            row["asof_week"] = int(before["week"].max()) if len(before) else None
            known = (season, r.week, team) in reports
            row["report_known"] = known
            # ---- health (this season's window, this week's report): NULL in week 1 and before the report is out
            if len(before) and known and tpg is not None:
                wg = list(before["game_id"].tail(STARTER_GAMES))
                rg = list(before["game_id"].tail(ROLE_GAMES))
                stw = st_by.get((season, r.week))
                smap = {} if stw is None else {
                    a: (b, c, d) for a, b, c, d in zip(stw["gsis_id"], stw["report_status"], stw["roster_status"], stw["roster_team"], strict=True)}
                row.update(unit_health(tpg[tpg["game_id"].isin(wg)], tpg[tpg["game_id"].isin(rg)], smap, team, wg[-1],
                                       slot_by.get((season, r.week))))
            # ---- the quarterback: this week's projected starter vs the one who started most of the last four games
            hist = facts_by.get(team)
            prior = spine[(spine["team"] == team) & spine["is_played"]
                          & ((spine["season"] < season) | ((spine["season"] == season) & (spine["week"] < r.week)))]
            last4 = [q for q in prior["starting_qb_id"].tail(STARTER_GAMES) if isinstance(q, str)]
            usual = None
            if last4:
                c = Counter(last4)
                usual = min(c, key=lambda q: (-c[q], len(last4) - 1 - max(i for i, x in enumerate(last4) if x == q)))
            proj = r.starting_qb_id if isinstance(r.starting_qb_id, str) else None
            row["o_qb_changed"] = int(proj != usual) if proj and usual else np.nan
            # ---- form and script lean (played games before the week; may reach into last season)
            if hist is not None:
                h = hist[(hist["season"] < season) | ((hist["season"] == season) & (hist["week"] < r.week))]
                h = h[h["season"] >= season - 1]
                row.update(rolling_form(h, "o"))
                row.update(rolling_form(h, "d"))
                row.update(script_lean(h))
            rows.append(row)
    return pd.DataFrame(rows)


# ------------------------------------------------------------------------------ player-week
OWN_LINE = ["gx_ol_out", "gx_ol_t_out", "gx_ol_g_out", "gx_ol_c_out", "gx_ol_lt_out", "gx_ol_left_out", "gx_ol_right_out",
            "gx_ol_new_out", "gx_ol_share_out", "gx_ol_lineups"]
OPP_DEFENSE = ["gx_opp_d_out", "gx_opp_d_dl_out", "gx_opp_d_lb_out", "gx_opp_d_cb_out", "gx_opp_d_s_out", "gx_opp_d_new_out",
               "gx_opp_d_share_out", "gx_opp_d_cb1_out", "gx_opp_d_top_rusher_out", "gx_opp_d_press_share_out",
               "gx_opp_d_cov_share_out", "gx_opp_d_tackle_share_out"]
OTHER_SIDE = ["gx_own_d_out", "gx_own_d_share_out", "gx_own_d_press_share_out", "gx_opp_ol_out", "gx_opp_o_qb_changed",
              "gx_opp_o_qb_inexp", "gx_opp_o_target_share_out", "gx_opp_o_carry_share_out"]
FORM = ["gx_f_o_pressure_rate", "gx_f_o_sack_rate", "gx_f_o_rb_success", "gx_f_o_rb_stuff", "gx_f_o_rb_ypc", "gx_f_o_ybc",
        "gx_f_o_pass_epa", "gx_f_o_rush_epa",
        "gx_f_opp_d_pressure_rate", "gx_f_opp_d_sack_rate", "gx_f_opp_d_rb_success", "gx_f_opp_d_rb_stuff", "gx_f_opp_d_rb_ypc",
        "gx_f_opp_d_pass_epa", "gx_f_opp_d_rush_epa", "gx_f_opp_d_explosive_pass"]
MATCHUP = ["gx_mx_pressure", "gx_mx_sack", "gx_mx_rb_success", "gx_mx_rb_stuff", "gx_mx_net_health", "gx_mx_ol_out_x_pressure",
           "gx_mx_ol_out_x_dl_out", "gx_mx_both_hobbled", "gx_mx_pass_d_holes"]
SCRIPT = ["gx_sc_team_spread", "gx_sc_win_prob", "gx_sc_run_rate_lead", "gx_sc_run_rate_trail", "gx_sc_run_lean",
          "gx_sc_exp_run_rate", "gx_f_own_d_ppg", "gx_f_own_d_pass_epa", "gx_f_opp_o_ppg", "gx_f_opp_o_pass_epa"]
ALL = [*OWN_LINE, *OPP_DEFENSE, *OTHER_SIDE, *FORM, *MATCHUP, *SCRIPT]
# built from this season's games and this week's report: NULL in week 1 (the harness's no-peek check 4)
IN_SEASON = [*OWN_LINE, *OPP_DEFENSE, "gx_own_d_out", "gx_own_d_share_out", "gx_own_d_press_share_out", "gx_opp_ol_out",
             "gx_opp_o_target_share_out", "gx_opp_o_carry_share_out", "gx_mx_net_health", "gx_mx_ol_out_x_pressure",
             "gx_mx_ol_out_x_dl_out", "gx_mx_both_hobbled", "gx_mx_pass_d_holes"]


def player_week(universe: pd.DataFrame, tw: pd.DataFrame) -> pd.DataFrame:
    """``ops.gx_player_week``: the universe row's own team-week and its opponent's, side by side, and the composites.
    ``universe``: gsis_id, season, week, team, opponent, is_home, spread_line (home team's, nflverse: positive =
    home favored)."""
    u = universe.copy()
    u["team"], u["opponent"] = u["team"].map(team_code), u["opponent"].map(team_code)
    own = tw.add_prefix("own__").rename(columns={"own__season": "season", "own__week": "week", "own__team": "team"})
    opp = tw.add_prefix("opp__").rename(columns={"opp__season": "season", "opp__week": "week", "opp__team": "opponent"})
    d = u.merge(own, on=["season", "week", "team"], how="left").merge(opp, on=["season", "week", "opponent"], how="left")
    o = d[["gsis_id", "season", "week"]].copy()

    def own_(c):
        return d[f"own__{c}"] if f"own__{c}" in d else pd.Series(np.nan, index=d.index)

    def opp_(c):
        return d[f"opp__{c}"] if f"opp__{c}" in d else pd.Series(np.nan, index=d.index)

    for c in ("ol_out", "ol_t_out", "ol_g_out", "ol_c_out", "ol_lt_out", "ol_left_out", "ol_right_out", "ol_new_out",
              "ol_share_out", "ol_lineups"):
        o[f"gx_{c}"] = own_(c)
    for c in ("d_out", "d_dl_out", "d_lb_out", "d_cb_out", "d_s_out", "d_new_out", "d_share_out", "d_cb1_out",
              "d_top_rusher_out", "d_press_share_out", "d_cov_share_out", "d_tackle_share_out"):
        o[f"gx_opp_{c}"] = opp_(c)
    o["gx_own_d_out"], o["gx_own_d_share_out"] = own_("d_out"), own_("d_share_out")
    o["gx_own_d_press_share_out"] = own_("d_press_share_out")
    o["gx_opp_ol_out"] = opp_("ol_out")
    for c in ("o_qb_changed", "o_qb_inexp", "o_target_share_out", "o_carry_share_out"):
        o[f"gx_opp_{c}"] = opp_(c)
    for c in ("pressure_rate", "sack_rate", "rb_success", "rb_stuff", "rb_ypc", "ybc", "pass_epa", "rush_epa"):
        o[f"gx_f_o_{c}"] = own_(f"f_o_{c}")
    for c in ("pressure_rate", "sack_rate", "rb_success", "rb_stuff", "rb_ypc", "pass_epa", "rush_epa", "explosive_pass"):
        o[f"gx_f_opp_d_{c}"] = opp_(f"f_d_{c}")
    # ---- the two sides against each other
    o["gx_mx_pressure"] = (o["gx_f_o_pressure_rate"] + o["gx_f_opp_d_pressure_rate"]) / 2
    o["gx_mx_sack"] = (o["gx_f_o_sack_rate"] + o["gx_f_opp_d_sack_rate"]) / 2
    o["gx_mx_rb_success"] = (o["gx_f_o_rb_success"] + o["gx_f_opp_d_rb_success"]) / 2
    o["gx_mx_rb_stuff"] = (o["gx_f_o_rb_stuff"] + o["gx_f_opp_d_rb_stuff"]) / 2
    o["gx_mx_net_health"] = o["gx_opp_d_share_out"] - o["gx_ol_share_out"] / OL_STARTERS
    o["gx_mx_ol_out_x_pressure"] = o["gx_ol_out"] * o["gx_f_opp_d_pressure_rate"]
    o["gx_mx_ol_out_x_dl_out"] = o["gx_ol_out"] * o["gx_opp_d_dl_out"]
    o["gx_mx_both_hobbled"] = ((o["gx_ol_out"] > 0) & (o["gx_opp_d_out"] > 0)).astype(float).where(o["gx_ol_out"].notna() & o["gx_opp_d_out"].notna())
    o["gx_mx_pass_d_holes"] = o["gx_opp_d_cb_out"] + o["gx_opp_d_s_out"]
    # ---- script: the team's own spread, what it does when ahead and behind, and the two units that decide who leads
    spread = pd.to_numeric(d["spread_line"], errors="coerce").astype(float)
    o["gx_sc_team_spread"] = np.where(d["is_home"].astype(bool), spread, -spread)
    o["gx_sc_win_prob"] = [win_prob(x) for x in o["gx_sc_team_spread"]]
    o["gx_sc_run_rate_lead"], o["gx_sc_run_rate_trail"] = own_("sc_run_rate_lead"), own_("sc_run_rate_trail")
    o["gx_sc_run_lean"] = o["gx_sc_run_rate_lead"] - o["gx_sc_run_rate_trail"]
    o["gx_sc_exp_run_rate"] = o["gx_sc_win_prob"] * o["gx_sc_run_rate_lead"] + (1 - o["gx_sc_win_prob"]) * o["gx_sc_run_rate_trail"]
    o["gx_f_own_d_ppg"], o["gx_f_own_d_pass_epa"] = own_("f_d_ppg"), own_("f_d_pass_epa")
    o["gx_f_opp_o_ppg"], o["gx_f_opp_o_pass_epa"] = opp_("f_o_ppg"), opp_("f_o_pass_epa")
    o["gx_asof_week"] = own_("asof_week")
    for c in ALL:
        o[c] = pd.to_numeric(o[c], errors="coerce").astype(float)
    return o[["gsis_id", "season", "week", "gx_asof_week", *ALL]]


# ------------------------------------------------------------------------------ the warehouse
SQL_SPINE = """
    select season, week, team, opponent, game_id, is_played, starting_qb_id, kickoff_at
    from intermediate.int_pn_team_game"""

SQL_PLAYER_GAMES = """
    select m.gsis_id, s.game_id, s.season, s.week, s.team, s.position as pos,
           coalesce(s.offense_snaps, 0) as offense_snaps, coalesce(s.defense_snaps, 0) as defense_snaps,
           d.def_pressures::float8 as def_pressures, d.def_targets::float8 as def_targets,
           d.def_tackles_combined::float8 as def_tackles
    from staging.stg_nflverse__snap_counts as s
    join intermediate.int_pfr_gsis_map as m on m.pfr_id = s.pfr_player_id
    left join staging.stg_nflverse__pfr_advstats_def as d on d.pfr_player_id = s.pfr_player_id and d.game_id = s.game_id
    where s.game_type = 'REG' and coalesce(s.offense_snaps, 0) + coalesce(s.defense_snaps, 0) > 0"""

SQL_FACTS = """
    with plays as (
        select p.game_id, p.posteam as team, p.defteam as opp,
               count(*) filter (where p.is_dropback and not p.is_spike) as dropbacks,
               count(*) filter (where p.is_sack) as sacks,
               sum(p.epa) filter (where p.is_dropback and not p.is_spike) as pass_epa,
               count(*) filter (where p.is_rush_attempt and not p.is_scramble and not p.is_kneel) as rushes,
               sum(p.epa) filter (where p.is_rush_attempt and not p.is_scramble and not p.is_kneel) as rush_epa,
               count(*) filter (where p.is_dropback and not p.is_spike and p.yards_gained >= 20) as explosive_pass_n
        from analytics.fct_play as p
        where p.season_type = 'REG' and not p.is_no_play and not p.is_two_point and p.posteam is not null
        group by 1, 2, 3),
    dirs as (
        select p.game_id, p.posteam as team,
               count(*) filter (where p.run_location = 'left') as run_left_n,
               count(*) filter (where p.run_location = 'left' and p.epa > 0) as run_left_success_n,
               count(*) filter (where p.run_location = 'middle') as run_mid_n,
               count(*) filter (where p.run_location = 'middle' and p.epa > 0) as run_mid_success_n,
               count(*) filter (where p.run_location = 'right') as run_right_n,
               count(*) filter (where p.run_location = 'right' and p.epa > 0) as run_right_success_n
        from analytics.fct_play as p
        join analytics.dim_player as dp on dp.gsis_id = p.rusher_player_id and dp.position = 'RB'
        where p.season_type = 'REG' and p.is_rush_attempt and not p.is_scramble and not p.is_kneel and not p.is_no_play
          and not p.is_two_point
        group by 1, 2),
    pfr_pass as (
        select game_id, team, sum(times_pressured)::float8 as pressured,
               sum(case when times_pressured_pct > 0 then times_pressured / times_pressured_pct end)::float8 as pfr_dropbacks
        from staging.stg_nflverse__pfr_advstats_pass where game_type = 'REG' group by 1, 2),
    pfr_rush as (
        select game_id, team, sum(rushing_yards_before_contact)::float8 as ybc, sum(carries)::float8 as ybc_carries
        from staging.stg_nflverse__pfr_advstats_rush where game_type = 'REG' group by 1, 2),
    pos_pts as (
        select game_id, team,
               sum(points_current_scoring) filter (where position = 'QB') as pts_qb,
               sum(points_current_scoring) filter (where position = 'RB') as pts_rb,
               sum(points_current_scoring) filter (where position = 'WR') as pts_wr,
               sum(points_current_scoring) filter (where position = 'TE') as pts_te
        from analytics.fct_player_game where season_type = 'REG' group by 1, 2)
    select r.season, r.week, r.game_id, r.team, r.opponent,
           r.rb_rush_n, r.rb_rush_success_n, r.rb_rush_stuff_n, r.rb_rush_yards, r.dropback_n,
           r.s_lead_rb_rush_n, r.s_trail_rb_rush_n, r.s_close_rb_rush_n, r.s_lead_dropback_n, r.s_trail_dropback_n,
           r.s_close_dropback_n, r.s_lead_rb_target_n, r.s_trail_rb_target_n, r.s_close_rb_target_n, r.rb_target_n,
           pl.dropbacks, pl.sacks, pl.pass_epa, pl.rushes, pl.rush_epa, pl.explosive_pass_n,
           d.run_left_n, d.run_left_success_n, d.run_mid_n, d.run_mid_success_n, d.run_right_n, d.run_right_success_n,
           pp.pressured, pp.pfr_dropbacks, pr.ybc, pr.ybc_carries,
           case when g.home_team = r.team then g.home_score else g.away_score end::float8 as points,
           case when g.home_team = r.team then g.away_score else g.home_score end::float8 as points_allowed,
           g.spread_line::float8 as spread_line, g.total_line::float8 as total_line, g.home_team = r.team as is_home,
           pts.pts_qb::float8 as pts_qb, pts.pts_rb::float8 as pts_rb, pts.pts_wr::float8 as pts_wr, pts.pts_te::float8 as pts_te
    from analytics.mart_rb_team_game as r
    join analytics.dim_game as g using (game_id)
    left join plays as pl on pl.game_id = r.game_id and pl.team = r.team
    left join dirs as d on d.game_id = r.game_id and d.team = r.team
    left join pfr_pass as pp on pp.game_id = r.game_id and pp.team = r.team
    left join pfr_rush as pr on pr.game_id = r.game_id and pr.team = r.team
    left join pos_pts as pts on pts.game_id = r.game_id and pts.team = r.team"""

SQL_REPORT = """
    select gsis_id, season, week, team as report_team,
           case when report_status in ('Out', 'Doubtful', 'Questionable') then report_status end as report_status
    from staging.stg_nflverse__injuries where game_type = 'REG'"""

SQL_ROSTER = """
    select gsis_id, season, week, team as roster_team, roster_status
    from intermediate.int_player_week_team where season_type = 'REG'"""

SQL_SLOTS_LEGACY = """
    select gsis_id, season, week, depth_position as slot, depth_team
    from raw.nfl_depth_charts_legacy
    where game_type = 'REG' and formation = 'Offense' and depth_position in ('LT', 'LG', 'C', 'RG', 'RT') and gsis_id is not null"""

SQL_SLOTS_NEW = """
    select distinct gsis_id, season, team, pos_abb as slot, pos_rank::int as pos_rank, (dt::timestamptz) as dt
    from raw.nfl_depth_charts
    where pos_abb in ('LT', 'LG', 'C', 'RG', 'RT') and gsis_id is not null"""

SQL_SKILL = """
    select season, week, team,
           sum(target_share) filter (where pos_group <> 'OL' and (out_injured or gone)) as o_target_share_out,
           sum(carry_share) filter (where pos_group <> 'OL' and (out_injured or gone)) as o_carry_share_out
    from intermediate.int_pn_window_player group by 1, 2, 3"""

SQL_UNIVERSE = """
    select gsis_id, season, week, team, opponent, is_home, spread_line::float8 as spread_line
    from intermediate.int_player_week_universe"""


def _read(conn, q: str) -> pd.DataFrame:
    with conn.cursor() as cur:
        cur.execute(q)
        cols = [c.name for c in cur.description]
        return pd.DataFrame(cur.fetchall(), columns=cols)


def week_status(spine: pd.DataFrame, pg: pd.DataFrame, report: pd.DataFrame, roster: pd.DataFrame) -> pd.DataFrame:
    """(gsis_id, season, week) -> report_status, roster_status, roster_team for every lineman / defender who played
    for a team that season, for each of the team's scheduled weeks. The roster row is the one in the newest weekly
    file on or before the week that lists his team that season (a bye week's file leaves the team out; an upcoming
    week reads the latest file): no row there = not on the roster."""
    roster = roster.assign(roster_team=roster["roster_team"].map(team_code))
    files = roster[["season", "week", "roster_team"]].drop_duplicates().rename(columns={"roster_team": "team", "week": "roster_week"})
    sw = spine[["season", "week", "team"]].drop_duplicates().merge(files, on=["season", "team"], how="left")
    sw = sw[sw["roster_week"] <= sw["week"]].groupby(["season", "week", "team"], as_index=False)["roster_week"].max()
    players = pg[pg["pos"].isin(OL_POSITIONS) | pg["pos"].isin(DEF_UNITS)][["gsis_id", "season", "team"]].drop_duplicates()
    k = players.merge(sw, on=["season", "team"], how="inner")
    k = k.merge(roster.rename(columns={"week": "roster_week"}), on=["gsis_id", "season", "roster_week"], how="left")
    k = k.merge(report[["gsis_id", "season", "week", "report_status"]], on=["gsis_id", "season", "week"], how="left")
    k = k.sort_values(["gsis_id", "season", "week", "team"])
    # a player who was with two teams that season has two rows a week (one per team): keep both, keyed by team
    return k[["gsis_id", "season", "week", "team", "report_status", "roster_status", "roster_team"]]


def slots_asof(spine: pd.DataFrame, legacy: pd.DataFrame, new: pd.DataFrame) -> pd.DataFrame:
    """(gsis_id, season, week) -> the line slot on the newest depth chart BEFORE the week (legacy weekly charts:
    chart week < W; 2025 on: the newest snapshot at least a day before the team's kickoff). First string wins."""
    out = []
    if len(legacy):
        lg = legacy.sort_values(["gsis_id", "season", "week", "depth_team"]).drop_duplicates(["gsis_id", "season", "week"])
        weeks = spine[["season", "week"]].drop_duplicates()
        m = lg.rename(columns={"week": "chart_week"}).merge(weeks, on="season")
        m = m[m["chart_week"] < m["week"]].sort_values(["gsis_id", "season", "week", "chart_week"])
        out.append(m.drop_duplicates(["gsis_id", "season", "week"], keep="last")[["gsis_id", "season", "week", "slot"]])
    if len(new):
        nw = new.assign(team=new["team"].map(team_code)).sort_values(["dt", "pos_rank"])
        ko = spine[["season", "week", "team", "kickoff_at"]].dropna().copy()
        ko["cut"] = pd.to_datetime(ko["kickoff_at"], utc=True) - pd.Timedelta(days=1)
        nw["dt"] = pd.to_datetime(nw["dt"], utc=True)
        m = pd.merge_asof(ko.sort_values("cut"), nw.sort_values("dt")[["season", "team", "dt"]].drop_duplicates(),
                          left_on="cut", right_on="dt", by=["season", "team"], direction="backward").dropna(subset=["dt"])
        m = m.merge(nw, on=["season", "team", "dt"]).sort_values(["gsis_id", "season", "week", "pos_rank"])
        out.append(m.drop_duplicates(["gsis_id", "season", "week"])[["gsis_id", "season", "week", "slot"]])
    return pd.concat(out, ignore_index=True) if out else pd.DataFrame(columns=["gsis_id", "season", "week", "slot"])


def load_facts(conn) -> pd.DataFrame:
    """One row per team x played regular-season game: what its offense did, and (``def_`` twins) what its defense
    allowed = what the opponent's offense did in the same game."""
    facts = _read(conn, SQL_FACTS)
    facts["team"], facts["opponent"] = facts["team"].map(team_code), facts["opponent"].map(team_code)
    facts["games"] = 1
    for c in facts.columns:      # Postgres numerics arrive as Decimal: one float type for every measure
        if c not in ("season", "week", "game_id", "team", "opponent", "is_home", "games"):
            facts[c] = pd.to_numeric(facts[c], errors="coerce").astype(float)
    twin = facts.drop(columns=["season", "week", "opponent", "is_home", "spread_line", "total_line", "games"]).rename(columns={"team": "opponent"})
    twin = twin.rename(columns={c: f"def_{c}" for c in twin.columns if c not in ("game_id", "opponent")})
    return facts.merge(twin, on=["game_id", "opponent"], how="left")


def build_frames(conn, season: int | None = None) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """(team-weeks, player-weeks, team-game facts); ``season``: that season's rows only, the same numbers a full build
    gives them."""
    spine = _read(conn, SQL_SPINE)
    pg = _read(conn, SQL_PLAYER_GAMES)
    pg["team"] = pg["team"].map(team_code)
    # a player's position is the one on his newest game in the window ("last"): fix the order, or a player the snap
    # file lists at two positions (a corner one week, a safety the next) lands in either unit from run to run
    pg = pg.sort_values(["season", "week", "team", "gsis_id", "pos"], kind="stable").reset_index(drop=True)
    facts = load_facts(conn)
    report = _read(conn, SQL_REPORT)
    report["report_team"] = report["report_team"].map(team_code)
    roster = _read(conn, SQL_ROSTER)
    status = week_status(spine, pg, report, roster)
    reports = set(zip(report["season"], report["week"], report["report_team"], strict=True))
    with conn.cursor() as cur:             # only a database with 2016-2024 loaded has it; no later season reads it
        cur.execute("select to_regclass('raw.nfl_depth_charts_legacy') is not null")
        has_legacy = cur.fetchone()[0]
    slots = slots_asof(spine, _read(conn, SQL_SLOTS_LEGACY) if has_legacy else pd.DataFrame(), _read(conn, SQL_SLOTS_NEW))
    skill = _read(conn, SQL_SKILL)
    for c in ("o_target_share_out", "o_carry_share_out"):
        skill[c] = pd.to_numeric(skill[c], errors="coerce").astype(float).fillna(0.0)
    tw = team_week_by_team(spine, pg, facts, status, reports, slots, skill, season)
    universe = _read(conn, SQL_UNIVERSE)
    if season is not None:
        universe = universe[universe["season"] == season]
    return tw, player_week(universe, tw), facts


def team_week_by_team(spine, pg, facts, status, reports, slots, skill, season_only: int | None = None) -> pd.DataFrame:
    """``ops.gx_team_week``: ``team_week`` per team (a traded player has a status row per team in a week), then the
    quarterback's career starts (league-wide: he may have started elsewhere) and D5's skill-group shares
    (``skill``: season, week, team -> o_target_share_out, o_carry_share_out)."""
    parts = []
    st_by_team = {k: v for k, v in status.groupby("team", sort=False)}
    empty = status.iloc[0:0]
    for team, sp in spine.groupby("team", sort=False):
        parts.append(team_week(sp, pg[pg["team"] == team], facts[facts["team"] == team], st_by_team.get(team, empty),
                               reports, slots, season_only))
    out = pd.concat(parts, ignore_index=True)
    # career starts are league-wide: recompute the inexperience flag over the whole spine
    starts: Counter = Counter()
    inexp = {}
    sp_all = spine.sort_values(["season", "week"])
    for (season, week), g in sp_all.groupby(["season", "week"], sort=True):
        for r in g.itertuples(index=False):
            q = r.starting_qb_id if isinstance(r.starting_qb_id, str) else None
            inexp[(season, week, r.team)] = int(starts.get(q, 0) < ROOKIE_STARTS) if q else np.nan
        for q in g.loc[g["is_played"], "starting_qb_id"].dropna():
            starts[q] += 1
    out["o_qb_inexp"] = [inexp.get((s, w, t), np.nan) for s, w, t in zip(out["season"], out["week"], out["team"], strict=True)]
    if skill is not None and len(skill):
        out = out.merge(skill, on=["season", "week", "team"], how="left")
        for c in ("o_target_share_out", "o_carry_share_out"):
            out.loc[~out["report_known"] | (out["n_before"] == 0), c] = np.nan
    return out


def _columns(conn, table: str) -> set[str]:
    schema, name = table.split(".")
    with conn.cursor() as cur:
        cur.execute("select column_name from information_schema.columns where table_schema = %s and table_name = %s", (schema, name))
        return {r[0] for r in cur.fetchall()}


def _replace_season(conn, table: str, df: pd.DataFrame, season: int) -> None:
    """Swap one season's rows, in one transaction with the caller's commit: a reader never sees the season missing."""
    from psycopg import sql

    from .feature_groups.player_prior import _py
    ident = sql.Identifier(*table.split("."))
    with conn.cursor() as cur:
        cur.execute(sql.SQL("delete from {} where season = %s").format(ident), (season,))
        with cur.copy(sql.SQL("copy {} ({}) from stdin").format(ident, sql.SQL(", ").join(sql.Identifier(c) for c in df.columns))) as cp:
            for r in df.itertuples(index=False, name=None):
                cp.write_row(tuple(_py(v) for v in r))


def build(conn, season: int | None = None) -> bool:
    """(Re)build ``ops.gx_team_week`` and ``ops.gx_player_week`` from the warehouse (about four minutes for 2016 on).
    ``season`` (UH-2, the nightly's): that season's rows only; the other seasons' rows stay as they are. A database
    whose tables predate a column is rebuilt whole; one without the tables gets them with that season only."""
    from .feature_groups.player_prior import _write

    t0 = time.monotonic()
    tw, pw, _ = build_frames(conn, season)
    tw["built_at"], pw["built_at"] = datetime.now(UTC), datetime.now(UTC)
    tw["version"], pw["version"] = VERSION, VERSION

    def ddl(df, keys, text=()):
        parts = []
        for c in df.columns:
            if c in keys or c in text:
                t = "integer" if c in ("season", "week") else "text"
                parts.append(f'"{c}" {t}' + (" not null" if c in keys else ""))
            elif c == "built_at":
                parts.append(f'"{c}" timestamptz')
            elif c in ("report_known",):
                parts.append(f'"{c}" boolean')
            else:
                parts.append(f'"{c}" double precision')
        return ", ".join(parts)

    if season is not None:
        if tw.empty:
            raise RuntimeError(f"game picture: no {season} games in the schedule; the tables are unchanged")
        have = {t: _columns(conn, t) for t in (TEAM_TABLE, TABLE)}
        if all(have.values()):
            if have[TEAM_TABLE] != set(tw.columns) or have[TABLE] != set(pw.columns):
                log.warning("game picture: the tables predate a column; rebuilding every season")
                return build(conn)
            _replace_season(conn, TEAM_TABLE, tw, season)
            _replace_season(conn, TABLE, pw, season)
            conn.commit()
            log.info("game picture %s: %s team-weeks, %s player-weeks in %.0f s", season, len(tw), len(pw), time.monotonic() - t0)
            return True
    tw_text = ("opponent", "game_id", "ol_out_ids", "d_out_ids", "d_cb_out_ids", "d_cb1_id", "d_top_rusher_id", "version")
    _write(conn, TEAM_TABLE, tw, ddl(tw, ("season", "week", "team"), tw_text), ["season", "week", "team"])
    _write(conn, TABLE, pw, ddl(pw, ("gsis_id", "season", "week"), ("version",)), ["gsis_id", "season", "week"])
    log.info("game picture: %s (%s rows), %s (%s rows) in %.0f s", TEAM_TABLE, len(tw), TABLE, len(pw), time.monotonic() - t0)
    return True
