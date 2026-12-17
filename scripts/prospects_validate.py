#!/usr/bin/env python3
"""Check the prospect seed's counting stats against an independent retrieval path (the December 2026 audit, P1).

The seed (``league_lab.prospects``) is built from cfbfastR-data's play-level ``player_stats_<season>.csv``
(CollegeFootballData's play stats). This script compares it, **game by game and athlete by athlete**, with ESPN's
play-by-play as sportsdataverse publishes it (the ``espn_cfb_pbp`` release of sportsdataverse-data:
``play_by_play_<season>.parquet``), joined on the ESPN game id and the ESPN athlete id — never a name. It reports, for
the games both files hold:

* receiving and passing touchdowns under the seed's rule (``prospects.td_flags``) and under the rule the seed first
  shipped with (the named scorer only), against ESPN's ``pass_td`` plays;
* receptions, receiving yards and rushing touchdowns;
* the same by level (FBS / FCS / other) and by roster position, and how many games of each level could be checked;
* roster rows repeated per athlete id, athletes with stat rows for more than one team, and the game-count range.

It writes nothing to a database. ``--json`` prints the numbers for a record (docs/DYNASTY.md § 4b "Validation").

    uv run python scripts/prospects_validate.py --season 2026 --espn-pbp /path/play_by_play_2026.parquet
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from league_lab import prospects as P  # noqa: E402

ESPN_URL = "https://github.com/sportsdataverse/sportsdataverse-data/releases/download/espn_cfb_pbp/play_by_play_{season}.parquet"


def compare(stats_path: Path, rosters_path: Path, espn_path: Path) -> dict:
    import polars as pl

    s = pl.read_csv(stats_path, infer_schema_length=0, null_values=["NA", ""])
    e = pl.read_parquet(espn_path, columns=["game_id", "pass_td", "rush_td", "completion", "receiver_player_id",
                                            "passer_player_id", "rusher_player_id", "yds_receiving"])
    ids = ("receiver_player_id", "passer_player_id", "rusher_player_id")
    e = e.with_columns(pl.col("game_id").cast(pl.Utf8), *[pl.col(c).cast(pl.Utf8) for c in ids])
    td, rec, cmp_ = pl.col("touchdown_player_id"), pl.col("reception_player_id"), pl.col("completion_player_id")
    rush_td, rec_td, pass_td = P.td_flags()
    s = s.with_columns(rush_td.alias("_rush_td"), rec_td.alias("_rec_td"), pass_td.alias("_pass_td"),
                       (td.is_not_null() & (td == rec).fill_null(False)).alias("_rec_td_rule1"),
                       (td.is_not_null() & (td == cmp_).fill_null(False)).alias("_pass_td_rule1"),
                       pl.col("conference").map_elements(P.level_of, return_dtype=pl.Utf8).alias("_level"))
    both = s.filter(td.is_not_null() & rec.is_not_null() & cmp_.is_not_null())
    scorer = {"rows": both.height, "receiver": both.filter(td == rec).height, "passer": both.filter(td == cmp_).height}
    scorer["other"] = scorer["rows"] - scorer["receiver"] - scorer["passer"]
    common = sorted(set(e["game_id"].unique()) & set(s["game_id"].unique()))
    sc, ec = s.filter(pl.col("game_id").is_in(common)), e.filter(pl.col("game_id").is_in(common))
    level_of_game = s.group_by("game_id").agg(pl.col("_level").drop_nulls().mode().first().alias("level"))
    game_levels = {}
    for lvl in ("FBS", "FCS", "other"):
        all_g = set(s.filter(pl.col("_level") == lvl)["game_id"].unique())
        game_levels[lvl] = {"games_in_seed_file": len(all_g), "games_checked": len(all_g & set(common))}
    r = (pl.read_parquet(rosters_path).with_columns(pl.col("athlete_id").cast(pl.Utf8)))
    pos = r.unique(subset=["athlete_id"], keep="first").select("athlete_id", "position")

    def side(id_col: str, e_col: str, e_filter, ours: dict, theirs: dict) -> pl.DataFrame:
        a = (sc.filter(pl.col(id_col).is_not_null()).group_by("game_id", id_col)
             .agg(pl.col("_level").first().alias("level"), **ours).rename({id_col: "id"}))
        b = ec.filter(pl.col(e_col).is_not_null() & e_filter).group_by("game_id", e_col).agg(**theirs).rename({e_col: "id"})
        j = a.join(b, on=["game_id", "id"], how="full", coalesce=True)
        j = j.join(level_of_game, on="game_id", how="left").with_columns(pl.col("level").fill_null(pl.col("level_right")))
        return j.drop("level_right").fill_null(0).join(pos, left_on="id", right_on="athlete_id", how="left")

    recv = side("reception_player_id", "receiver_player_id", pl.col("completion") == True,  # noqa: E712
                {"rec": pl.len(), "yds": pl.col("reception_yds").cast(pl.Float64, strict=False).sum(),
                 "td": pl.col("_rec_td").sum(), "td_rule1": pl.col("_rec_td_rule1").sum()},
                {"e_rec": pl.len(), "e_yds": pl.col("yds_receiving").cast(pl.Float64).sum(), "e_td": (pl.col("pass_td") == True).sum()})  # noqa: E712
    pas = side("completion_player_id", "passer_player_id", pl.col("completion") == True,  # noqa: E712
               {"cmp": pl.len(), "td": pl.col("_pass_td").sum(), "td_rule1": pl.col("_pass_td_rule1").sum()},
               {"e_cmp": pl.len(), "e_td": (pl.col("pass_td") == True).sum()})  # noqa: E712
    rus = side("rush_player_id", "rusher_player_id", pl.lit(True), {"att": pl.len(), "td": pl.col("_rush_td").sum()},
               {"e_td": (pl.col("rush_td") == True).sum()})  # noqa: E712

    def tot(df: pl.DataFrame, cols: list[str]) -> dict:
        d = {c: float(df[c].sum()) for c in cols}
        d["player_games"] = df.height
        d["player_games_td_equal"] = df.filter(pl.col("td") == pl.col("e_td")).height
        if "td_rule1" in df.columns:
            d["player_games_td_rule1_equal"] = df.filter(pl.col("td_rule1") == pl.col("e_td")).height
        return d

    def cut(df: pl.DataFrame, cols: list[str], by: str, keys: tuple[str, ...]) -> dict:
        return {k: tot(df.filter(pl.col(by) == k), cols) for k in keys}

    rc, pc, uc = ["rec", "e_rec", "yds", "e_yds", "td", "td_rule1", "e_td"], ["cmp", "e_cmp", "td", "td_rule1", "e_td"], ["td", "e_td"]
    dup_roster = r.group_by("athlete_id").len().filter(pl.col("len") > 1).height
    stat_ids = pl.concat([s.select(pl.col(c).alias("id"), "team", "game_id").filter(pl.col("id").is_not_null())
                          for c in ("rush_player_id", "reception_player_id", "completion_player_id")])
    two_teams = stat_ids.group_by("id").agg(pl.col("team").n_unique().alias("n")).filter(pl.col("n") > 1).height
    games = stat_ids.group_by("id").agg(pl.col("game_id").n_unique().alias("g"))
    # a sample of named totals: players whose every game is in both files, the top receivers by level and position
    whole = (stat_ids.group_by("id").agg(pl.col("game_id").n_unique().alias("g"),
                                         pl.col("game_id").is_in(common).all().alias("all_checked")).filter(pl.col("all_checked")))
    season = (recv.group_by("id").agg(pl.col("position").first(), pl.col("level").first(), *[pl.col(c).sum() for c in rc])
              .join(whole, on="id").filter(pl.col("position").is_in(["WR", "TE", "RB"])))
    sample = []
    for lvl in ("FBS", "FCS", "other"):
        for p_ in ("WR", "TE", "RB"):
            sample += (season.filter((pl.col("level") == lvl) & (pl.col("position") == p_)).sort("e_td", descending=True)
                       .head(2).select("id", "position", "level", "g", *rc).to_dicts())
    return {"games": {"seed_file": s["game_id"].n_unique(), "espn_file": e["game_id"].n_unique(), "both": len(common)},
            "games_by_level": game_levels, "td_pass_rows_scorer": scorer,
            "receiving": {"all": tot(recv, rc), "by_level": cut(recv, rc, "level", ("FBS", "FCS", "other")),
                          "by_position": cut(recv, rc, "position", ("WR", "TE", "RB"))},
            "passing": {"all": tot(pas, pc), "by_level": cut(pas, pc, "level", ("FBS", "FCS", "other"))},
            "rushing": {"all": tot(rus, uc), "by_level": cut(rus, uc, "level", ("FBS", "FCS", "other"))},
            "identity": {"roster_athletes_repeated": dup_roster, "athletes_with_stats_for_two_teams": two_teams,
                         "max_games": int(games["g"].max()), "athletes": games.height},
            "sample": sample}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--season", type=int, default=None)
    ap.add_argument("--espn-pbp", type=Path, required=True, help=f"ESPN play-by-play parquet ({ESPN_URL})")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    season = a.season or P.season_for()
    stats, rosters = P.download_if_stale("stats", season), P.download_if_stale("rosters", season)
    if stats is None or rosters is None or not a.espn_pbp.exists():
        print("prospects_validate: a file is missing (stats, rosters or the ESPN play-by-play)", file=sys.stderr)
        return 2
    out = compare(stats, rosters, a.espn_pbp)
    if a.json:
        print(json.dumps(out, indent=1))
        return 0
    g = out["games"]
    print(f"games: {g['both']} in both files ({g['seed_file']} in the seed's, {g['espn_file']} in ESPN's)")
    for lvl, v in out["games_by_level"].items():
        print(f"  {lvl}: {v['games_checked']} of {v['games_in_seed_file']} games checked")
    sc = out["td_pass_rows_scorer"]
    print(f"touchdown rows with a completion and a reception: {sc['rows']}; scorer = receiver {sc['receiver']}, passer {sc['passer']}, other {sc['other']}")

    def line(name: str, d: dict, extra: str = "") -> None:
        r1 = f", rule 1 {d['td_rule1']:.0f}" if "td_rule1" in d else ""
        eq1 = f" (rule 1: {d['player_games_td_rule1_equal']})" if "player_games_td_rule1_equal" in d else ""
        print(f"  {name}: TD ours {d['td']:.0f}{r1}, ESPN {d['e_td']:.0f}; player-games equal {d['player_games_td_equal']}{eq1} of {d['player_games']}{extra}")

    for kind in ("receiving", "passing", "rushing"):
        print(kind)
        a_ = out[kind]["all"]
        line("all", a_, f"; catches {a_['rec']:.0f} vs {a_['e_rec']:.0f}, yards {a_['yds']:.0f} vs {a_['e_yds']:.0f}" if kind == "receiving" else "")
        for k, d in out[kind]["by_level"].items():
            line(k, d)
        for k, d in out[kind].get("by_position", {}).items():
            line(k, d)
    print("identity:", out["identity"])
    print("sample (athlete id, position, level, games; ours vs ESPN):")
    for r_ in out["sample"]:
        print(f"  {r_['id']} {r_['position']} {r_['level']} {r_['g']} g: catches {r_['rec']:.0f}/{r_['e_rec']:.0f}, yards {r_['yds']:.0f}/{r_['e_yds']:.0f}, "
              f"TD {r_['td']:.0f}/{r_['e_td']:.0f} (rule 1: {r_['td_rule1']:.0f})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
