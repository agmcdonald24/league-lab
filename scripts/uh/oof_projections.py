"""Plan UH-1: per-row out-of-fold projections of the production model, for the descriptive study.

For each season S in the range: every position's production model (``projections.fit_position``, the shipped inputs)
fitted on the seasons before S and applied to S, priced in the reference scoring. One row per player-week with the
projection and the actual. Read-only on the database; writes a parquet file.

    uv run python scripts/uh/oof_projections.py --seasons 2019-2026 --out data/uh/oof.parquet
"""

from __future__ import annotations

import argparse
import logging
from pathlib import Path

import pandas as pd
import psycopg

from league_lab import projections as P
from league_lab.config import get_settings

log = logging.getLogger("uh.oof")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seasons", default="2019-2026")
    ap.add_argument("--out", default="data/uh/oof.parquet")
    a = ap.parse_args()
    lo, hi = (int(x) for x in a.seasons.split("-"))
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    with psycopg.connect(get_settings().pipeline_dsn()) as conn:
        scorings = P.league_scorings(conn)
        ref = next(iter(scorings))
        scorings = {ref: scorings[ref]}
        seasons = P.available_seasons(conn)
        frame = P.load_frame(conn, [s for s in seasons if s <= hi])
    first, out = min(seasons), []
    for s in range(lo, hi + 1):
        train, test = frame[(frame["season"] >= first) & (frame["season"] < s)], frame[frame["season"] == s]
        for pos in P.POSITIONS:
            rows = test[test["position"] == pos]
            pred = P.predict_position(P.fit_position(train, pos, scorings), rows, scorings)
            keep = pred[["gsis_id", "season", "week", "position", "proj_points"]].copy()
            ok = rows[[f"out_{c}" for c in P.ALL_COMPONENTS]].notna().all(axis=1) & rows["played"].astype(bool)
            act = rows.loc[ok, ["gsis_id", "season", "week"]].copy()
            act["actual"] = P.price(rows[ok], scorings[ref][1], "out_").to_numpy()
            out.append(keep.merge(act, on=["gsis_id", "season", "week"], how="left"))
            log.info("%s %s: %s rows", s, pos, len(keep))
    res = pd.concat(out, ignore_index=True)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    res.to_parquet(a.out, index=False)
    log.info("wrote %s (%s rows)", a.out, len(res))


if __name__ == "__main__":
    main()
