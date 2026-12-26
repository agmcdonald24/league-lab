#!/usr/bin/env python3
"""Rookie-model research (Iteration 39 side mission, 2026-12-16): the dataset — college production, draft capital,
age, combine, and NFL fantasy outcomes for every drafted QB / RB / WR / TE, joined by **ESPN athlete id** (the same id
in cfbfastR-data's college rosters and nflverse's `players.csv`; never a name). docs/ROOKIE_MODEL.md explains.

Inputs (``ROOKIE_DATA_DIR``, default ``data/rookie_model``; nothing here is committed):
  cfb/rosters_<season>.parquet, cfb/player_stats_<season>.csv   sportsdataverse/cfbfastR-data (CC BY 4.0), 2014–2026
  nfl/players.csv, nfl/draft_picks.csv, nfl/combine.csv         nflverse-data releases
  nfl/player_stats_season_<season>.csv (2014–2024), nfl/stats_player_reg_2025.csv

Outputs (``analysis/rookie_model/out/``): ``college_seasons.parquet`` (one row per athlete-season with team shares),
``dataset.csv`` (one row per drafted player: features at the draft, outcomes after it).

    uv run python analysis/rookie_model/build_dataset.py
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import polars as pl

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from league_lab import prospects as P  # noqa: E402

DATA = Path(os.environ.get("ROOKIE_DATA_DIR") or ROOT / "data" / "rookie_model")
OUT = Path(__file__).resolve().parent / "out"
COLLEGE_SEASONS = range(2014, 2027)
NFL_SEASONS = range(2014, 2026)
POSITIONS = ("QB", "RB", "WR", "TE")


def num(c: str):
    return pl.col(c).cast(pl.Float64, strict=False).fill_null(0.0)


def college_season(season: int) -> pl.DataFrame:
    """Per athlete: the season's counting stats (league_lab.prospects.aggregate) plus the team's totals and shares."""
    stats_path = DATA / "cfb" / f"player_stats_{season}.csv"
    players, confs = P.aggregate(stats_path)
    s = pl.read_csv(stats_path, infer_schema_length=0, null_values=["NA", ""])
    # team totals under the same crediting rules (P.pass_td_expr: a touchdown pass names the passer or the
    # receiver). The committed out/ files predate that rule: their pass_td, td_rate and rec_td count only the named scorer.
    team = (s.group_by("team").agg(
        rec_yds=num("reception_yds").sum(), rush_yds=num("rush_yds").sum(),
        pass_yds=num("completion_yds").sum(), receptions=pl.col("reception_player_id").is_not_null().sum(),
        pass_td=(pl.col("completion_player_id").is_not_null() & P.pass_td_expr()).sum(),
        rush_td=(pl.col("touchdown_player_id").is_not_null() & (pl.col("touchdown_player_id") == pl.col("rush_player_id"))).sum(),
        games=pl.col("game_id").n_unique())
        .rename({c: f"team_{c}" for c in ("rec_yds", "rush_yds", "pass_yds", "receptions", "pass_td", "rush_td", "games")}))
    r = (pl.read_parquet(DATA / "cfb" / f"rosters_{season}.parquet")
         .select(pl.col("athlete_id").cast(pl.Utf8), "team", "year", "position", "height", "weight")
         .unique(subset=["athlete_id"], keep="first"))
    df = (players.join(r, on="athlete_id", how="inner")       # a stat row needs a roster row for the team
          .join(team, on="team", how="left").join(confs, on="team", how="left")
          .with_columns(pl.lit(season).alias("season")))
    df = df.with_columns(
        (pl.col("rec_yds") / pl.col("team_rec_yds")).alias("rec_yds_share"),
        (pl.col("rush_yds") / pl.col("team_rush_yds")).alias("rush_yds_share"),
        ((pl.col("rec_yds") + pl.col("rush_yds")) / (pl.col("team_rec_yds") + pl.col("team_rush_yds"))).alias("yds_share"),
        (pl.col("rec") / pl.col("team_receptions")).alias("rec_share"),
        (pl.col("pass_yds") / pl.col("team_pass_yds")).alias("pass_yds_share"),
        pl.col("conference").map_elements(P.level_of, return_dtype=pl.Utf8).alias("level"),
    )
    return df


def nfl_outcomes() -> pl.DataFrame:
    frames = []
    for y in NFL_SEASONS:
        f = DATA / "nfl" / (f"player_stats_season_{y}.csv" if y < 2025 else "stats_player_reg_2025.csv")
        d = pl.read_csv(f, infer_schema_length=0, null_values=["NA", ""])
        if "season_type" in d.columns:
            d = d.filter(pl.col("season_type") == "REG")
        frames.append(d.select(pl.col("player_id").alias("gsis_id"), pl.col("season").cast(pl.Int32), "position",
                               num("games").alias("games"), num("fantasy_points_ppr").alias("ppr"),
                               num("fantasy_points").alias("std")))
    o = pl.concat(frames).filter(pl.col("position").is_in(POSITIONS))
    # positional finish each season by PPR total among that position
    o = o.with_columns(pl.col("ppr").rank(method="min", descending=True).over("season", "position").alias("pos_finish"))
    return o


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    cs = pl.concat([college_season(y) for y in COLLEGE_SEASONS], how="diagonal")
    cs.write_parquet(OUT / "college_seasons.parquet")
    print(f"college seasons: {cs.height} athlete-seasons, {cs['athlete_id'].n_unique()} athletes, {cs['season'].min()}–{cs['season'].max()}")

    p = (pl.read_csv(DATA / "nfl" / "players.csv", infer_schema_length=0, null_values=["NA", ""])
         .filter(pl.col("position").is_in(POSITIONS) & pl.col("draft_year").is_not_null() & pl.col("espn_id").is_not_null())
         .select("gsis_id", "display_name", "espn_id", "pfr_id", "position", "birth_date", "college_name",
                 pl.col("draft_year").cast(pl.Int32), pl.col("draft_round").cast(pl.Int32), pl.col("draft_pick").cast(pl.Int32),
                 pl.col("height").cast(pl.Float64, strict=False).alias("nfl_height"), pl.col("weight").cast(pl.Float64, strict=False).alias("nfl_weight"),
                 pl.col("rookie_season").cast(pl.Int32)))
    p = p.filter(pl.col("draft_year") >= 2015).unique(subset=["gsis_id"])
    dp = (pl.read_csv(DATA / "nfl" / "draft_picks.csv", infer_schema_length=0, null_values=["NA", ""])
          .select("gsis_id", pl.col("age").cast(pl.Float64, strict=False).alias("draft_age_pfr")).unique(subset=["gsis_id"]))
    cb = (pl.read_csv(DATA / "nfl" / "combine.csv", infer_schema_length=0, null_values=["NA", ""])
          .filter(pl.col("pfr_id").is_not_null())
          .select("pfr_id", pl.col("forty").cast(pl.Float64, strict=False), pl.col("vertical").cast(pl.Float64, strict=False),
                  pl.col("broad_jump").cast(pl.Float64, strict=False), pl.col("cone").cast(pl.Float64, strict=False),
                  pl.col("shuttle").cast(pl.Float64, strict=False), pl.col("bench").cast(pl.Float64, strict=False))
          .unique(subset=["pfr_id"]))
    p = p.join(dp, on="gsis_id", how="left").join(cb, on="pfr_id", how="left")

    # outcomes: the first three NFL seasons from the draft year
    o = nfl_outcomes()
    oj = o.join(p.select("gsis_id", "draft_year"), on="gsis_id", how="inner").with_columns((pl.col("season") - pl.col("draft_year") + 1).alias("nfl_year"))
    first3 = oj.filter(pl.col("nfl_year").is_between(1, 3))
    agg = first3.group_by("gsis_id").agg(
        pl.col("ppr").filter(pl.col("nfl_year") == 1).sum().alias("ppr_y1"),
        pl.col("ppr").filter(pl.col("nfl_year") == 2).sum().alias("ppr_y2"),
        pl.col("ppr").filter(pl.col("nfl_year") == 3).sum().alias("ppr_y3"),
        pl.col("ppr").max().alias("best_ppr_3"),
        (pl.col("ppr") / pl.col("games")).filter(pl.col("games") >= 6).max().alias("best_ppg_3"),
        pl.col("pos_finish").min().alias("best_finish_3"),
        pl.col("games").sum().alias("games_3"),
        pl.col("nfl_year").max().alias("seasons_seen"),
    )
    p = p.join(agg, on="gsis_id", how="left")
    # a player with no stat row in his first three seasons scored nothing (he is in players.csv, so he existed)
    p = p.with_columns([pl.col(c).fill_null(0.0) for c in ("ppr_y1", "ppr_y2", "ppr_y3", "best_ppr_3", "games_3")])
    # seasons the outcome window could see (through 2025): classes ≤ 2023 have all three
    p = p.with_columns((2025 - pl.col("draft_year") + 1).clip(0, 3).alias("window_seasons"))
    top = pl.when(pl.col("position").is_in(["QB", "TE"])).then(12).otherwise(24)
    p = p.with_columns(
        (pl.col("best_finish_3") <= top).fill_null(False).alias("hit_top"),
        (pl.col("best_finish_3") <= 12).fill_null(False).alias("hit_top12"),
    )

    # college features at the draft: the final season (the last college season before the draft year)
    cs = cs.with_columns(pl.col("athlete_id").alias("espn_id"))
    final = (cs.join(p.select("espn_id", "draft_year", "birth_date"), on="espn_id", how="inner")
             .filter(pl.col("season") < pl.col("draft_year")))
    final = final.with_columns(
        pl.col("birth_date").str.strptime(pl.Date, "%Y-%m-%d", strict=False).alias("born"),
    ).with_columns(
        ((pl.date(pl.col("season"), 9, 1) - pl.col("born")).dt.total_days() / 365.25).alias("age_season"),
        (pl.col("yds_share") >= 0.20).alias("breakout_20"),
        (pl.col("yds_share") >= 0.30).alias("breakout_30"),
    )
    last = final.sort("season").group_by("espn_id").last()
    career = final.group_by("espn_id").agg(
        pl.len().alias("college_seasons"),
        pl.col("games").sum().alias("career_games"),
        pl.col("rec_yds").sum().alias("career_rec_yds"), pl.col("rush_yds").sum().alias("career_rush_yds"),
        pl.col("pass_yds").sum().alias("career_pass_yds"), pl.col("rec").sum().alias("career_rec"),
        pl.col("yds_share").max().alias("best_yds_share"), pl.col("rec_yds_share").max().alias("best_rec_yds_share"),
        pl.col("rush_yds_share").max().alias("best_rush_yds_share"),
        pl.col("age_season").filter(pl.col("breakout_20")).min().alias("breakout_age_20"),
        pl.col("age_season").filter(pl.col("breakout_30")).min().alias("breakout_age_30"),
        pl.col("season").filter(pl.col("breakout_20")).min().alias("breakout_season_20"),
        pl.col("level").filter(pl.col("season") == pl.col("season").max()).first().alias("final_level"),
    )
    feats = last.select(
        "espn_id", pl.col("season").alias("final_season"), pl.col("team").alias("final_school"), pl.col("conference").alias("final_conference"),
        pl.col("year").alias("final_year"), pl.col("position").alias("college_position"),
        pl.col("height").alias("college_height"), pl.col("weight").alias("college_weight"),
        pl.col("games").alias("final_games"), "pass_cmp", "pass_att", "pass_yds", "pass_td", "pass_int",
        "rush_att", "rush_yds", "rush_td", "rec", "rec_yds", "rec_td",
        "rec_yds_share", "rush_yds_share", "yds_share", "rec_share", "pass_yds_share",
        pl.col("age_season").alias("final_age"),
        (pl.col("rec_yds") / pl.col("games")).alias("rec_ypg"), (pl.col("rush_yds") / pl.col("games")).alias("rush_ypg"),
        (pl.col("pass_yds") / pl.col("games")).alias("pass_ypg"), (pl.col("rec") / pl.col("games")).alias("rec_pg"),
        ((pl.col("rec_yds") + pl.col("rush_yds")) / pl.col("games")).alias("scrim_ypg"),
        (pl.col("rec_yds") / pl.col("rec")).alias("ypr"), (pl.col("rush_yds") / pl.col("rush_att")).alias("ypc"),
        (pl.col("pass_cmp") / pl.col("pass_att")).alias("cmp_pct"), (pl.col("pass_yds") / pl.col("pass_att")).alias("ypa"),
        (pl.col("pass_td") / pl.col("pass_att")).alias("td_rate"), (pl.col("pass_int") / pl.col("pass_att")).alias("int_rate"),
    ).join(career, on="espn_id", how="left")
    ds = p.join(feats, on="espn_id", how="left")
    ds = ds.with_columns(
        pl.col("final_season").is_not_null().alias("college_matched"),
        ((pl.date(pl.col("draft_year"), 9, 1) - pl.col("birth_date").str.strptime(pl.Date, "%Y-%m-%d", strict=False)).dt.total_days() / 365.25).alias("draft_age"),
        (pl.col("final_year") < 4).alias("early_declare"),
        (pl.col("draft_year") - pl.col("final_season")).alias("gap_years"),
    )
    ds = ds.sort("draft_year", "draft_pick")
    ds.write_csv(OUT / "dataset.csv")
    m = ds.filter(pl.col("college_matched"))
    print(f"drafted QB/RB/WR/TE 2015–{ds['draft_year'].max()}: {ds.height}; with a college final season matched by ESPN id: {m.height}")
    print(m.group_by("draft_year").agg(pl.len().alias("matched")).join(ds.group_by("draft_year").agg(pl.len().alias("drafted")), on="draft_year").sort("draft_year"))
    print(m.group_by("position").len().sort("position"))
    print("gap between final college season and draft year:", m.group_by("gap_years").len().sort("gap_years").to_dicts())


if __name__ == "__main__":
    main()
