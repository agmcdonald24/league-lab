"""Plan UH-1: the descriptive table - what happened to offenses and to fantasy players when a unit was short-handed.

Andrew's questions (2026-12-27): does production drop when the line is hurt, rise when the defense is banged up, wash
when both are; which lineman; against whom; and how much of it is game script. Each row compares one situation with
its reference situation on one outcome, with a 95% interval (difference of means over team-games; the player-level
outcomes are averaged per team-game first, so a game counts once).

Outcomes
  market      pts_vs_implied   the team's points minus its implied total from the closing line
  trench      rb_success_d, rb_ypc_d, rb_stuff_d, sack_rate_d, pressure_d
              the game's rate minus what the two units' last five games said to expect (their average)
  volume      pass_rate_d      dropback share of plays minus the team's own last-five share
  fantasy     pts_qb_d ... pts_te_d   the position group's reference-scoring points minus the team's own last-five
  model       resid_QB ... resid_TE   starters' actual minus the production model's out-of-fold projection (the model
              already saw the line, the opponent's points allowed, the quarterback and the top teammate)

    uv run python scripts/uh/describe.py --oof data/uh/oof.parquet --out docs/evidence/uh1
"""

from __future__ import annotations

import argparse
import math
from pathlib import Path

import numpy as np
import pandas as pd
import psycopg

from league_lab import game_picture as G
from league_lab.config import get_settings

STARTER_PROJ = {"QB": 12.0, "RB": 8.0, "WR": 8.0, "TE": 6.0}   # "a player you would start": projected at least this
TEAM_OUTCOMES = ["pts_vs_implied", "rb_success_d", "rb_ypc_d", "rb_stuff_d", "sack_rate_d", "pressure_d", "pass_rate_d",
                 "pts_qb_d", "pts_rb_d", "pts_wr_d", "pts_te_d"]
MODEL_OUTCOMES = ["resid_QB", "resid_RB", "resid_WR", "resid_TE"]


def team_games(conn) -> pd.DataFrame:
    tw = G._read(conn, f"select * from {G.TEAM_TABLE}")
    facts = G.load_facts(conn)
    own = tw.drop(columns=["opponent", "game_id", "built_at", "version"])
    opp = own.add_prefix("opp_").rename(columns={"opp_season": "season", "opp_week": "week", "opp_team": "opponent"})
    d = facts.merge(own, on=["season", "week", "team"], how="left").merge(opp, on=["season", "week", "opponent"], how="left")
    d = d.sort_values(["team", "season", "week"]).reset_index(drop=True)
    d["team_spread"] = np.where(d["is_home"], d["spread_line"], -d["spread_line"])
    d["implied"] = (d["total_line"] + d["team_spread"]) / 2
    d["pts_vs_implied"] = d["points"] - d["implied"]
    plays = d["dropbacks"] + d["rushes"]
    d["rb_success"], d["rb_ypc"] = d["rb_rush_success_n"] / d["rb_rush_n"], d["rb_rush_yards"] / d["rb_rush_n"]
    d["rb_stuff"], d["sack_rate"] = d["rb_rush_stuff_n"] / d["rb_rush_n"], d["sacks"] / d["dropbacks"]
    d["pressure"], d["pass_rate"] = d["pressured"] / d["pfr_dropbacks"], d["dropbacks"] / plays
    for o, f in (("rb_success", "rb_success"), ("rb_ypc", "rb_ypc"), ("rb_stuff", "rb_stuff"), ("sack_rate", "sack_rate"),
                 ("pressure", "pressure_rate")):
        d[f"{o}_d"] = d[o] - (d[f"f_o_{f}"] + d[f"opp_f_d_{f}"]) / 2
    g = d.groupby("team", sort=False)
    for c in ("pass_rate", "pts_qb", "pts_rb", "pts_wr", "pts_te"):
        # the team's own newest five games before this one (may reach into last season): shift, then the rolling mean
        d[f"{c}_d"] = d[c] - g[c].transform(lambda s: s.shift(1).rolling(G.FORM_GAMES, min_periods=3).mean())
    d["run_left_success"] = d["run_left_success_n"] / d["run_left_n"].where(d["run_left_n"] >= 4)
    d["run_right_success"] = d["run_right_success_n"] / d["run_right_n"].where(d["run_right_n"] >= 4)
    d["left_minus_right"] = d["run_left_success"] - d["run_right_success"]
    d["script"] = np.select([d["team_spread"] >= 3.5, d["team_spread"] <= -3.5], ["favored 3.5+", "underdog 3.5+"], "close")
    d["opp_front_out"] = d["opp_d_dl_out"] + d["opp_d_lb_out"]
    d["opp_back_out"] = d["opp_d_cb_out"] + d["opp_d_s_out"]
    d = d.copy()
    third = d.groupby("season")["opp_f_d_pressure_rate"].transform(lambda s: s.rank(pct=True))
    d["opp_rush_tier"] = np.select([third >= 2 / 3, third <= 1 / 3], ["top third", "bottom third"], "middle")
    d.loc[third.isna(), "opp_rush_tier"] = None
    return d[d["report_known"].fillna(False) & d["ol_out"].notna() & d["opp_d_out"].notna()].reset_index(drop=True)


def add_model_residuals(conn, d: pd.DataFrame, oof_path: str) -> pd.DataFrame:
    oof = pd.read_parquet(oof_path)
    uni = G._read(conn, "select gsis_id, season, week, team from intermediate.int_player_week_universe")
    uni["team"] = uni["team"].map(G.team_code)
    r = oof.dropna(subset=["actual", "proj_points"]).merge(uni, on=["gsis_id", "season", "week"])
    r = r[r["proj_points"] >= r["position"].map(STARTER_PROJ)]
    r["resid"] = r["actual"] - r["proj_points"]
    w = r.pivot_table(index=["season", "week", "team"], columns="position", values="resid", aggfunc="mean")
    w.columns = [f"resid_{c}" for c in w.columns]
    n = r.pivot_table(index=["season", "week", "team"], columns="position", values="resid", aggfunc="count")
    n.columns = [f"n_{c}" for c in n.columns]
    return d.merge(w.reset_index(), on=["season", "week", "team"], how="left").merge(n.reset_index(), on=["season", "week", "team"], how="left")


def compare(d: pd.DataFrame, treat: pd.Series, ref: pd.Series, outcome: str) -> dict | None:
    a, b = d.loc[treat, outcome].dropna(), d.loc[ref, outcome].dropna()
    if len(a) < 30 or len(b) < 30:
        return None
    diff = a.mean() - b.mean()
    se = math.sqrt(a.var(ddof=1) / len(a) + b.var(ddof=1) / len(b))
    return {"n": len(a), "n_ref": len(b), "mean": a.mean(), "mean_ref": b.mean(), "diff": diff, "lo": diff - 1.96 * se,
            "hi": diff + 1.96 * se, "clear": abs(diff) > 1.96 * se}


def situations(d: pd.DataFrame) -> list[tuple[str, str, pd.Series, pd.Series, str]]:
    """(table, situation, treated rows, reference rows, the reference in words)."""
    none = d["ol_out"] == 0
    dn = d["opp_d_out"] == 0
    one = d["ol_out"] == 1
    out = [
        ("1 his line", "1 line starter out", one, none, "no line starter out"),
        ("1 his line", "2+ line starters out", d["ol_out"] >= 2, none, "no line starter out"),
        ("1 his line", "a starter newly out (played last game)", d["ol_new_out"] >= 1, none, "no line starter out"),
        ("1 his line", "starters out, none of them new", (d["ol_out"] >= 1) & (d["ol_new_out"] == 0), none, "no line starter out"),
        ("2 which lineman", "only a tackle out", one & (d["ol_t_out"] == 1), none, "no line starter out"),
        ("2 which lineman", "only a guard out", one & (d["ol_g_out"] == 1), none, "no line starter out"),
        ("2 which lineman", "only the center out", one & (d["ol_c_out"] == 1), none, "no line starter out"),
        ("2 which lineman", "only the left tackle out", one & (d["ol_lt_out"] == 1), none, "no line starter out"),
        ("2 which lineman", "only the right tackle out", one & (d["ol_rt_out"] == 1), none, "no line starter out"),
        ("3 the defense he faces", "1 defensive starter out", d["opp_d_out"] == 1, dn, "no defensive starter out"),
        ("3 the defense he faces", "2 defensive starters out", d["opp_d_out"] == 2, dn, "no defensive starter out"),
        ("3 the defense he faces", "3+ defensive starters out", d["opp_d_out"] >= 3, dn, "no defensive starter out"),
        ("3 the defense he faces", "a defensive lineman out", d["opp_d_dl_out"] >= 1, d["opp_d_dl_out"] == 0, "no defensive lineman out"),
        ("3 the defense he faces", "a linebacker out", d["opp_d_lb_out"] >= 1, d["opp_d_lb_out"] == 0, "no linebacker out"),
        ("3 the defense he faces", "a starting corner out", d["opp_d_cb_out"] >= 1, d["opp_d_cb_out"] == 0, "no starting corner out"),
        ("3 the defense he faces", "the top corner out", d["opp_d_cb1_out"] == 1, d["opp_d_cb1_out"] == 0, "the top corner plays"),
        ("3 the defense he faces", "a starting safety out", d["opp_d_s_out"] >= 1, d["opp_d_s_out"] == 0, "no starting safety out"),
        ("3 the defense he faces", "2+ of the secondary out", d["opp_back_out"] >= 2, d["opp_back_out"] == 0, "the secondary whole"),
        ("3 the defense he faces", "the top pass rusher out", d["opp_d_top_rusher_out"] == 1, d["opp_d_top_rusher_out"] == 0, "the top pass rusher plays"),
        ("3 the defense he faces", "20%+ of its pressures out", d["opp_d_press_share_out"] >= 0.2, d["opp_d_press_share_out"] == 0, "none of its pressures out"),
    ]
    whole = none & (d["opp_front_out"] == 0)
    out += [
        ("4 both lines", "his line short, their front whole", (d["ol_out"] >= 1) & (d["opp_front_out"] == 0), whole, "both whole"),
        ("4 both lines", "his line whole, their front short", none & (d["opp_front_out"] >= 1), whole, "both whole"),
        ("4 both lines", "both short", (d["ol_out"] >= 1) & (d["opp_front_out"] >= 1), whole, "both whole"),
    ]
    for tier in ("top third", "middle", "bottom third"):
        t = d["opp_rush_tier"] == tier
        out.append(("5 who he plays", f"line short vs a {tier} pass rush", t & (d["ol_out"] >= 1), t & none,
                    f"line whole vs a {tier} pass rush"))
    for sc in ("favored 3.5+", "close", "underdog 3.5+"):
        s = d["script"] == sc
        out.append(("6 script", f"line short, {sc}", s & (d["ol_out"] >= 1), s & none, f"line whole, {sc}"))
        out.append(("6 script", f"their defense 2+ short, {sc}", s & (d["opp_d_out"] >= 2), s & dn, f"their defense whole, {sc}"))
    out += [
        ("6 script", "favored 3.5+ (any health)", d["script"] == "favored 3.5+", d["script"] == "close", "a close line"),
        ("6 script", "underdog 3.5+ (any health)", d["script"] == "underdog 3.5+", d["script"] == "close", "a close line"),
        ("7 the other half", "his own defense 2+ short", d["d_out"] >= 2, d["d_out"] == 0, "his own defense whole"),
        ("7 the other half", "their quarterback changed", d["opp_o_qb_changed"] == 1, d["opp_o_qb_changed"] == 0, "their usual quarterback"),
        ("7 the other half", "their line 1+ short", d["opp_ol_out"] >= 1, d["opp_ol_out"] == 0, "their line whole"),
    ]
    good = none & (d["opp_d_out"] >= 2) & (d["team_spread"] > 0)
    bad = (d["ol_out"] >= 1) & dn & (d["team_spread"] < 0)
    mid = ~(good | bad)
    out += [
        ("8 everything at once", "line whole + their defense 2+ short + favored", good, mid, "every other game"),
        ("8 everything at once", "line short + their defense whole + underdog", bad, mid, "every other game"),
        ("8 everything at once", "the best case vs the worst case", good, bad, "line short + their defense whole + underdog"),
    ]
    return out


def run(d: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for table, name, treat, ref, ref_words in situations(d):
        for o in [*TEAM_OUTCOMES, *MODEL_OUTCOMES]:
            r = compare(d, treat.fillna(False), ref.fillna(False), o)
            if r:
                rows.append({"table": table, "situation": name, "reference": ref_words, "outcome": o, **r})
    # run direction: with one side of the line short, do runs to that side do worse than runs to the other?
    for name, treat in (("left side short (LT or LG), right whole", (d["ol_left_out"] >= 1) & (d["ol_right_out"] == 0)),
                        ("right side short (RT or RG), left whole", (d["ol_right_out"] >= 1) & (d["ol_left_out"] == 0))):
        r = compare(d, treat.fillna(False), (d["ol_out"] == 0), "left_minus_right")
        if r:
            rows.append({"table": "2 which lineman", "situation": name, "reference": "no line starter out", "outcome": "left_minus_right", **r})
    return pd.DataFrame(rows)


JOINT_TERMS = {
    "ol_out": "his line: each starter out",
    "opp_d_dl_out": "their defensive line: each starter out",
    "opp_d_lb_out": "their linebackers: each starter out",
    "opp_d_cb_out": "their corners: each starter out",
    "opp_d_s_out": "their safeties: each starter out",
    "d_out": "his own defense: each starter out",
    "opp_ol_out": "their offensive line: each starter out",
    "opp_o_qb_changed": "their quarterback changed",
    "spread7": "each 7 points he is favored by",
    "ol_x_front": "his line short AND their front short (on top of the two)",
    "ol_x_rush": "his line short x their pass rush (per 5 points of pressure rate above average)",
    "cb_x_spread": "their corners short x each 7 points favored",
}


def joint(d: pd.DataFrame) -> pd.DataFrame:
    """Everything at once: one least-squares fit per outcome on all the unit counts of both teams, the spread and three
    interactions, so each line is read with the rest of the game held where it was. Team-games; every column and outcome
    is already read against its season's average; robust (HC1) standard errors."""
    x = d[["ol_out", "opp_d_dl_out", "opp_d_lb_out", "opp_d_cb_out", "opp_d_s_out", "d_out", "opp_ol_out", "opp_o_qb_changed"]].astype(float).copy()
    x["spread7"] = d["team_spread"] / 7.0
    x["ol_x_front"] = ((d["ol_out"] >= 1) & (d["opp_front_out"] >= 1)).astype(float)
    rush = d["opp_f_d_pressure_rate"] - d.groupby("season")["opp_f_d_pressure_rate"].transform("mean")
    x["ol_x_rush"] = (d["ol_out"] >= 1).astype(float) * rush.fillna(0.0) / 0.05
    x["cb_x_spread"] = d["opp_d_cb_out"] * x["spread7"]
    rows = []
    for o in ["pts_vs_implied", *MODEL_OUTCOMES, "pts_qb_d", "pts_rb_d", "pts_wr_d", "pts_te_d", "rb_success_d", "sack_rate_d"]:
        m = x.notna().all(axis=1) & d[o].notna()
        xa = np.column_stack([np.ones(m.sum()), x[m].to_numpy()])
        y = d.loc[m, o].to_numpy(dtype=float)
        xtx_inv = np.linalg.inv(xa.T @ xa)
        beta = xtx_inv @ xa.T @ y
        e = y - xa @ beta
        cov = xtx_inv @ (xa.T * (e ** 2)) @ xa @ xtx_inv * (len(y) / (len(y) - xa.shape[1]))
        se = np.sqrt(np.diag(cov))
        for i, c in enumerate(x.columns, start=1):
            rows.append({"outcome": o, "term": c, "meaning": JOINT_TERMS[c], "n": int(m.sum()), "coef": beta[i],
                         "lo": beta[i] - 1.96 * se[i], "hi": beta[i] + 1.96 * se[i], "clear": abs(beta[i]) > 1.96 * se[i]})
    return pd.DataFrame(rows)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--oof", default="data/uh/oof.parquet")
    ap.add_argument("--out", default="docs/evidence/uh1")
    ap.add_argument("--from-season", type=int, default=2017)
    a = ap.parse_args()
    with psycopg.connect(get_settings().pipeline_dsn()) as conn:
        d = team_games(conn)
        d = add_model_residuals(conn, d, a.oof)
    d = d[d["season"] >= a.from_season].copy()
    for o in [*TEAM_OUTCOMES, *MODEL_OUTCOMES, "left_minus_right"]:
        # every outcome is read against its own season's average: a high-scoring or injury-heavy year (2020) cannot
        # pose as an effect
        d[o] = d[o] - d.groupby("season")[o].transform("mean")
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    res = run(d)
    res.round(4).to_csv(out / "effects.csv", index=False)
    jt = joint(d)
    jt.round(4).to_csv(out / "joint.csv", index=False)
    by_season = []
    for (lo, hi) in ((2017, 2020), (2021, 2023), (2024, 2026)):     # does anything hold from one era to the next?
        r = run(d[d["season"].between(lo, hi)])
        r["seasons"] = f"{lo}-{hi}"
        by_season.append(r)
    pd.concat(by_season).round(4).to_csv(out / "effects_by_era.csv", index=False)
    base = pd.DataFrame({"team_games": [len(d)], "seasons": [f"{d['season'].min()}-{d['season'].max()}"],
                         "line_short_share": [(d["ol_out"] >= 1).mean()], "defense_short_share": [(d["opp_d_out"] >= 1).mean()],
                         **{f"sd_{o}": [d[o].std()] for o in [*TEAM_OUTCOMES, *MODEL_OUTCOMES]}})
    base.round(4).to_csv(out / "base_rates.csv", index=False)
    print(base.T.to_string())
    pd.set_option("display.width", 250)
    pd.set_option("display.max_rows", 500)
    print(res[res["clear"]].drop(columns=["reference", "clear"]).round(3).to_string())
    print(jt[jt["clear"]].drop(columns=["meaning", "clear"]).round(3).to_string())
    print(len(res), "comparisons;", int(res["clear"].sum()), "clear of zero at 95% (expect about", round(len(res) * 0.05), "by chance)")


if __name__ == "__main__":
    main()
