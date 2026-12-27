"""Plan UH-1: would the secondary adjustment have changed start / sit calls, and for the better?

Walk-forward and deliberately simple: for each season S, the points a starter gains over the production model's
out-of-fold projection per starting corner the defense is missing is estimated on the seasons before S only (a
least-squares slope), then added to season S's projections. Scored among the week's starters at the position: the
error, and the close calls - pairs projected within 2 points of each other - where the adjustment changes who is
ahead: how often the new order was right.

    uv run python scripts/uh/decision_check.py --oof data/uh/oof.parquet --out docs/evidence/uh1/decision_check.csv
"""

from __future__ import annotations

import argparse
import itertools

import numpy as np
import pandas as pd
import psycopg

from league_lab import game_picture as G
from league_lab.config import get_settings

STARTER_PROJ = {"QB": 12.0, "RB": 8.0, "WR": 8.0, "TE": 6.0}
CLOSE = 2.0


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--oof", default="data/uh/oof.parquet")
    ap.add_argument("--out", default="docs/evidence/uh1/decision_check.csv")
    ap.add_argument("--input", default="gx_opp_d_cb_out")
    a = ap.parse_args()
    with psycopg.connect(get_settings().pipeline_dsn()) as conn:
        gx = G._read(conn, f"select gsis_id, season, week, {a.input} as x from {G.TABLE}")
    d = pd.read_parquet(a.oof).dropna(subset=["actual", "proj_points"]).merge(gx, on=["gsis_id", "season", "week"])
    d = d[d["proj_points"] >= d["position"].map(STARTER_PROJ)].dropna(subset=["x"]).copy()
    d["x"] = d["x"].astype(float)
    d["resid"] = d["actual"] - d["proj_points"]
    rows = []
    for pos in ("QB", "RB", "WR", "TE"):
        p = d[d["position"] == pos]
        for s in range(2021, int(p["season"].max()) + 1):
            tr, te = p[p["season"] < s], p[p["season"] == s].copy()
            k = np.polyfit(tr["x"], tr["resid"], 1)[0]
            te["adj"] = te["proj_points"] + k * (te["x"] - tr["x"].mean())
            pairs = flipped = right_new = right_old = 0
            for _, w in te.groupby("week"):
                for i, j in itertools.combinations(range(len(w)), 2):
                    a_, b_ = w.iloc[i], w.iloc[j]
                    if abs(a_["proj_points"] - b_["proj_points"]) > CLOSE or a_["actual"] == b_["actual"]:
                        continue
                    pairs += 1
                    old = a_["proj_points"] > b_["proj_points"]
                    new = a_["adj"] > b_["adj"]
                    truth = a_["actual"] > b_["actual"]
                    if old != new:
                        flipped += 1
                        right_new += int(new == truth)
                    right_old += int(old == truth)
            rows.append({"position": pos, "season": s, "slope_per_unit": k, "starters": len(te),
                         "share_with_input": float((te["x"] > 0).mean()),
                         "mae": float((te["actual"] - te["proj_points"]).abs().mean()),
                         "mae_adjusted": float((te["actual"] - te["adj"]).abs().mean()),
                         "close_pairs": pairs, "old_right": right_old, "flipped": flipped, "flipped_right": right_new})
    r = pd.DataFrame(rows)
    r.round(4).to_csv(a.out, index=False)
    t = r.groupby("position").agg(slope=("slope_per_unit", "mean"), starters=("starters", "sum"), mae=("mae", "mean"),
                                  mae_adjusted=("mae_adjusted", "mean"), close_pairs=("close_pairs", "sum"),
                                  old_right=("old_right", "sum"), flipped=("flipped", "sum"), flipped_right=("flipped_right", "sum"))
    t["seasons_mae_better"] = r.assign(b=r["mae_adjusted"] < r["mae"]).groupby("position")["b"].sum()
    t["close_call_accuracy"] = t["old_right"] / t["close_pairs"]
    t["flipped_share"] = t["flipped"] / t["close_pairs"]
    t["flipped_accuracy"] = t["flipped_right"] / t["flipped"]
    pd.set_option("display.width", 220)
    print(r[r["position"] == "QB"].round(3).to_string())
    print(t.round(3).to_string())


if __name__ == "__main__":
    main()
