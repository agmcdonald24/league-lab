"""Plan UH-1: is the defensive-absence effect an artifact of how "out" is read?

``game_picture.unavailable`` counts a starter as missing when he is Out / Doubtful on the week's report, on a reserve
list, or off the roster. The injury report is published before the game; a roster file is dated by its week. This
re-reads the headline comparisons with the strictest definition - only starters named Out / Doubtful on the week's
injury report - and with the roster-only ones apart.

    uv run python scripts/uh/robustness.py --oof data/uh/oof.parquet --out docs/evidence/uh1/robustness.csv
"""

from __future__ import annotations

import argparse
import importlib.util
from pathlib import Path

import pandas as pd
import psycopg

from league_lab import game_picture as G
from league_lab.config import get_settings

spec = importlib.util.spec_from_file_location("uh_describe", Path(__file__).with_name("describe.py"))
D = importlib.util.module_from_spec(spec)
spec.loader.exec_module(D)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--oof", default="data/uh/oof.parquet")
    ap.add_argument("--out", default="docs/evidence/uh1/robustness.csv")
    a = ap.parse_args()
    with psycopg.connect(get_settings().pipeline_dsn()) as conn:
        d = D.add_model_residuals(conn, D.team_games(conn), a.oof)
        tw = G._read(conn, f"select season, week, team, d_out_ids from {G.TEAM_TABLE} where d_out_ids <> ''")
        rep = G._read(conn, G.SQL_REPORT)
        pos = G._read(conn, """select distinct on (m.gsis_id, s.season) m.gsis_id, s.season, s.position as pos
                               from staging.stg_nflverse__snap_counts s join intermediate.int_pfr_gsis_map m on m.pfr_id = s.pfr_player_id
                               where s.game_type = 'REG' and s.defense_snaps > 0 order by m.gsis_id, s.season, s.defense_snaps desc""")
    ids = tw.assign(gsis_id=tw["d_out_ids"].str.split(",")).explode("gsis_id")
    ids = ids.merge(rep[["gsis_id", "season", "week", "report_status"]], on=["gsis_id", "season", "week"], how="left")
    ids = ids.merge(pos, on=["gsis_id", "season"], how="left")
    ids["on_report"] = ids["report_status"].isin(G.OUT_STATUSES)
    ids["cb"] = ids["pos"] == "CB"
    agg = ids.groupby(["season", "week", "team"]).agg(
        rep_out=("on_report", "sum"), roster_out=("on_report", lambda s: int((~s).sum())),
        cb_rep_out=("cb", lambda s: int((s & ids.loc[s.index, "on_report"]).sum())),
        cb_roster_out=("cb", lambda s: int((s & ~ids.loc[s.index, "on_report"]).sum()))).reset_index()
    agg = agg.rename(columns={"team": "opponent"})
    d = d[d["season"] >= 2017].merge(agg, on=["season", "week", "opponent"], how="left")
    for c in ("rep_out", "roster_out", "cb_rep_out", "cb_roster_out"):
        d[c] = d[c].fillna(0)
    outcomes = ["pts_vs_implied", "pts_qb_d", "pts_wr_d", "resid_QB", "resid_WR", "resid_RB", "resid_TE"]
    for o in outcomes:
        d[o] = d[o] - d.groupby("season")[o].transform("mean")
    whole_cb, whole = d["opp_d_cb_out"] == 0, d["opp_d_out"] == 0
    cases = [
        ("a starting corner out: any reason", d["opp_d_cb_out"] >= 1, whole_cb),
        ("a starting corner out: named Out / Doubtful on the report", d["cb_rep_out"] >= 1, whole_cb),
        ("a starting corner out: reserve list or off the roster only", (d["cb_roster_out"] >= 1) & (d["cb_rep_out"] == 0), whole_cb),
        ("3+ defensive starters out: any reason", d["opp_d_out"] >= 3, whole),
        ("2+ defensive starters named Out / Doubtful on the report", d["rep_out"] >= 2, whole),
        ("2+ defensive starters on reserve / off the roster, none on the report", (d["roster_out"] >= 2) & (d["rep_out"] == 0), whole),
    ]
    rows = []
    for name, treat, ref in cases:
        for o in outcomes:
            r = D.compare(d, treat, ref, o)
            if r:
                rows.append({"situation": name, "outcome": o, **r})
    res = pd.DataFrame(rows).round(3)
    res.to_csv(a.out, index=False)
    pd.set_option("display.width", 220)
    print(res[res["outcome"].isin(["pts_vs_implied", "resid_QB", "resid_WR"])].drop(columns=["mean", "mean_ref"]).to_string())


if __name__ == "__main__":
    main()
