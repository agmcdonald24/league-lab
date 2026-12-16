#!/usr/bin/env python3
"""Rookie-model research (2026-12-16): what, in a prospect's college record, says anything about his first three NFL
seasons — once draft capital is accounted for. Reads ``out/dataset.csv`` (build_dataset.py), writes ``out/report.md``,
``out/correlations.csv`` and ``out/models.csv``. docs/ROOKIE_MODEL.md carries the reading.

Design: drafted QB / RB / WR / TE, classes 2018–2023 (every one has three NFL seasons through 2025 and a matched
college record). Outcome = the best PPR season of the first three (``best_ppr_3``) and a hit flag (a top-24 PPR
finish at WR / RB, top-12 at QB / TE, in any of the three). Three things per position:
  1. base rates by draft round — what the draft alone buys;
  2. Spearman correlation of each college feature with the outcome, raw and partial (after log draft pick);
  3. leave-one-class-out models: draft pick only → college only → both; held-out Spearman and AUC.

    uv run python analysis/rookie_model/analyze.py
"""

from __future__ import annotations

import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.metrics import roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

OUT = Path(__file__).resolve().parent / "out"
CLASSES = list(range(2018, 2024))
COMMON = ["final_age", "draft_age", "early_declare", "college_seasons", "nfl_height", "nfl_weight", "forty", "level_fbs",
          "breakout_age_20", "best_yds_share"]
FEATURES = {
    "WR": COMMON + ["rec_ypg", "rec_pg", "ypr", "rec_yds_share", "rec_share", "yds_share", "best_rec_yds_share", "rec_td", "career_rec_yds", "rush_ypg"],
    "TE": COMMON + ["rec_ypg", "rec_pg", "ypr", "rec_yds_share", "rec_share", "yds_share", "best_rec_yds_share", "rec_td", "career_rec_yds"],
    "RB": COMMON + ["rush_ypg", "scrim_ypg", "ypc", "rush_att", "rush_td", "rec_pg", "rec_ypg", "rush_yds_share", "yds_share", "best_rush_yds_share", "career_rush_yds"],
    "QB": COMMON + ["pass_ypg", "ypa", "cmp_pct", "td_rate", "int_rate", "pass_att", "rush_ypg", "rush_td", "pass_yds_share", "career_pass_yds"],
}
# a few features per position, chosen from the partial correlations above (so this is in-sample selection: read it
# as the best case for a small adjustment, not an honest out-of-sample estimate)
FEW = {"WR": ["early_declare", "final_age", "career_rec_yds"], "TE": ["career_rec_yds", "final_age"],
       "RB": ["rec_ypg", "rush_td", "scrim_ypg"], "QB": ["draft_age", "cmp_pct", "ypa"]}
LABELS = {
    "final_age": "age in the final college season", "draft_age": "age at the draft", "early_declare": "left before his senior year",
    "college_seasons": "college seasons with stats", "nfl_height": "height", "nfl_weight": "weight", "forty": "40-yard dash",
    "level_fbs": "final school in the FBS", "breakout_age_20": "age of first 20% yards-share season (missing = never)",
    "best_yds_share": "best share of the team's yards from scrimmage", "rec_ypg": "receiving yards per game",
    "rec_pg": "catches per game", "ypr": "yards per catch", "rec_yds_share": "share of the team's receiving yards",
    "rec_share": "share of the team's catches", "yds_share": "share of the team's yards from scrimmage",
    "best_rec_yds_share": "best share of the team's receiving yards", "rec_td": "receiving touchdowns credited (undercounted)",
    "career_rec_yds": "career receiving yards", "rush_ypg": "rushing yards per game", "scrim_ypg": "yards from scrimmage per game",
    "ypc": "yards per carry", "rush_att": "carries", "rush_td": "rushing touchdowns", "rush_yds_share": "share of the team's rushing yards",
    "best_rush_yds_share": "best share of the team's rushing yards", "career_rush_yds": "career rushing yards",
    "pass_ypg": "passing yards per game", "ypa": "yards per attempt", "cmp_pct": "completion rate", "td_rate": "touchdown rate",
    "int_rate": "interception rate", "pass_att": "pass attempts", "pass_yds_share": "share of the team's passing yards",
    "career_pass_yds": "career passing yards",
}


def load() -> pd.DataFrame:
    d = pd.read_csv(OUT / "dataset.csv")
    d = d[d["college_matched"] & d["draft_year"].isin(CLASSES)].copy()
    d["log_pick"] = np.log(d["draft_pick"].clip(lower=1))
    d["level_fbs"] = (d["final_level"] == "FBS").astype(float)
    d["early_declare"] = d["early_declare"].astype(float)
    d["hit_top"] = d["hit_top"].astype(int)
    d["round_group"] = pd.cut(d["draft_round"], [0, 1, 2, 3, 7], labels=["R1", "R2", "R3", "R4–7"])
    return d


def partial_spearman(x: pd.Series, y: pd.Series, z: pd.Series) -> float:
    """Spearman of x and y after each is regressed on z (ranks)."""
    m = x.notna() & y.notna() & z.notna()
    if m.sum() < 12:
        return np.nan
    rx, ry, rz = x[m].rank(), y[m].rank(), z[m].rank()
    def resid(a, b):
        A = np.vstack([b, np.ones(len(b))]).T
        coef, *_ = np.linalg.lstsq(A, a, rcond=None)
        return a - A @ coef
    return stats.pearsonr(resid(rx.values, rz.values), resid(ry.values, rz.values))[0]


def base_rates(d: pd.DataFrame) -> pd.DataFrame:
    g = d.groupby(["position", "round_group"], observed=True).agg(n=("gsis_id", "size"), hit_rate=("hit_top", "mean"),
                                                                 top12_rate=("hit_top12", "mean"), best_ppr=("best_ppr_3", "median"))
    return g.reset_index()


def correlations(d: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for pos, feats in FEATURES.items():
        s = d[d["position"] == pos]
        for f in ["log_pick"] + feats:
            x, y = s[f], s["best_ppr_3"]
            m = x.notna() & y.notna()
            n = int(m.sum())
            if n < 12:
                continue
            rho = stats.spearmanr(x[m], y[m])[0]
            with_pick = stats.spearmanr(x[m], s.loc[m, "log_pick"])[0] if f != "log_pick" else np.nan
            part = partial_spearman(x, y, s["log_pick"]) if f != "log_pick" else np.nan
            hit = stats.spearmanr(x[m], s.loc[m, "hit_top"])[0]
            rows.append({"position": pos, "feature": f, "label": LABELS.get(f, f), "n": n, "rho_outcome": rho,
                         "rho_hit": hit, "rho_with_pick": with_pick, "partial_after_pick": part})
    return pd.DataFrame(rows)


def cv_models(d: pd.DataFrame) -> pd.DataFrame:
    rows = []
    warnings.filterwarnings("ignore")
    for pos, feats in FEATURES.items():
        s = d[d["position"] == pos].reset_index(drop=True)
        sets = {"draft pick only": ["log_pick"], "college only": feats, "pick + college": ["log_pick"] + feats,
                "pick + a few (chosen in-sample)": ["log_pick"] + FEW[pos]}
        for name, cols in sets.items():
            pred_r = np.full(len(s), np.nan)
            pred_h = np.full(len(s), np.nan)
            for yr in CLASSES:
                tr, te = s["draft_year"] != yr, s["draft_year"] == yr
                if te.sum() == 0:
                    continue
                X_tr, X_te = s.loc[tr, cols], s.loc[te, cols]
                ridge = make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), Ridge(alpha=5.0 if len(cols) > 1 else 1e-6))
                ridge.fit(X_tr, s.loc[tr, "best_ppr_3"])
                pred_r[te.values] = ridge.predict(X_te)
                if s.loc[tr, "hit_top"].nunique() == 2:
                    logit = make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), LogisticRegression(C=0.3 if len(cols) > 1 else 1e6, max_iter=2000))
                    logit.fit(X_tr, s.loc[tr, "hit_top"])
                    pred_h[te.values] = logit.predict_proba(X_te)[:, 1]
            m = ~np.isnan(pred_r)
            rho = stats.spearmanr(pred_r[m], s.loc[m, "best_ppr_3"])[0]
            auc = roc_auc_score(s.loc[m, "hit_top"], pred_h[m]) if s["hit_top"].nunique() == 2 and not np.isnan(pred_h[m]).any() else np.nan
            # the top five of each class by the model's score: how many hit
            s2 = s.assign(score=pred_r)
            top5 = s2.sort_values(["draft_year", "score"], ascending=[True, False]).groupby("draft_year").head(5)
            rows.append({"position": pos, "model": name, "n": int(m.sum()), "spearman_heldout": rho, "auc_hit_heldout": auc,
                         "top5_hit_rate": top5["hit_top"].mean(), "top5_median_best_ppr": top5["best_ppr_3"].median()})
    return pd.DataFrame(rows)


def md_table(df: pd.DataFrame, cols: list[str], fmt: dict[str, str] | None = None) -> str:
    fmt = fmt or {}
    head = "| " + " | ".join(cols) + " |\n|" + "---|" * len(cols) + "\n"
    body = ""
    for _, r in df.iterrows():
        cells = []
        for c in cols:
            v = r[c]
            if isinstance(v, float):
                cells.append("—" if np.isnan(v) else format(v, fmt.get(c, ".2f")))
            else:
                cells.append(str(v))
        body += "| " + " | ".join(cells) + " |\n"
    return head + body


def main() -> None:
    d = load()
    br = base_rates(d)
    co = correlations(d)
    mo = cv_models(d)
    co.to_csv(OUT / "correlations.csv", index=False)
    mo.to_csv(OUT / "models.csv", index=False)
    lines = [f"# Rookie-model research — classes {CLASSES[0]}–{CLASSES[-1]}, {len(d)} drafted QB/RB/WR/TE with a matched college record\n",
             "Outcome: best PPR season of the first three NFL seasons; hit = a top-24 finish (WR, RB) or top-12 (QB, TE) in any of them.\n",
             "## 1. What the draft alone buys (base rates by round)\n",
             md_table(br, ["position", "round_group", "n", "hit_rate", "top12_rate", "best_ppr"], {"best_ppr": ".0f"}), ""]
    for pos in FEATURES:
        c = co[co["position"] == pos].sort_values("partial_after_pick", key=lambda s: s.abs(), ascending=False)
        lines += [f"## 2. {pos}: each college feature against the outcome (Spearman; partial = after log draft pick)\n",
                  md_table(c, ["label", "n", "rho_outcome", "rho_hit", "rho_with_pick", "partial_after_pick"]), ""]
    lines += ["## 3. Leave-one-class-out models (held out: each class predicted from the other five)\n",
              md_table(mo, ["position", "model", "n", "spearman_heldout", "auc_hit_heldout", "top5_hit_rate", "top5_median_best_ppr"], {"top5_median_best_ppr": ".0f"}), ""]
    (OUT / "report.md").write_text("\n".join(lines))
    print("\n".join(lines))


if __name__ == "__main__":
    main()
