"""Plan UH-1: is the model trained on too much history? ("football is very short term")

The production model, same inputs and settings, scored walk-forward on each test season three ways: trained on every
season before it (production), on the newest five, on the newest three. Read-only on the database.

    uv run python scripts/uh/train_window.py --seasons 2021-2025 --out docs/evidence/uh1/train_window.csv
"""

from __future__ import annotations

import argparse
import logging

import pandas as pd
import psycopg

from league_lab import experiments as E
from league_lab import projections as P
from league_lab.config import get_settings


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seasons", default="2021-2025")
    ap.add_argument("--windows", default="3,5")
    ap.add_argument("--out", default="docs/evidence/uh1/train_window.csv")
    a = ap.parse_args()
    lo, hi = (int(x) for x in a.seasons.split("-"))
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    with psycopg.connect(get_settings().pipeline_dsn()) as conn:
        scorings = P.league_scorings(conn)
        seasons = P.available_seasons(conn)
        frame = P.load_frame(conn, [s for s in seasons if s <= hi])
    first, out = min(seasons), []
    for label, k in [("all", None), *[(f"last_{k}", int(k)) for k in a.windows.split(",")]]:
        for s in range(lo, hi + 1):
            start = first if k is None else max(first, s - k)
            res, _ = P.walk_forward(frame, [s], scorings, start, None)
            sm = E.summarize_scores(res)
            sm["train"], sm["train_from"] = label, start
            out.append(sm)
    d = pd.concat(out, ignore_index=True)
    d.to_csv(a.out, index=False)
    m = d.groupby(["train", "position", "test_season"])[["spearman", "mae", "interval_score"]].mean().reset_index()
    base = m[m["train"] == "all"].drop(columns="train")
    j = m[m["train"] != "all"].merge(base, on=["position", "test_season"], suffixes=("", "_all"))
    for c in ("spearman", "mae", "interval_score"):
        j[f"d_{c}"] = j[c] - j[f"{c}_all"]
    s = j.groupby(["train", "position"]).agg(d_spearman=("d_spearman", "mean"), d_mae=("d_mae", "mean"),
                                             d_interval_score=("d_interval_score", "mean"),
                                             seasons_better_spearman=("d_spearman", lambda x: int((x > 0).sum())),
                                             seasons_better_mae=("d_mae", lambda x: int((x < 0).sum()))).reset_index()
    s.round(4).to_csv(a.out.replace(".csv", "_summary.csv"), index=False)
    print(s.round(4).to_string())


if __name__ == "__main__":
    main()
