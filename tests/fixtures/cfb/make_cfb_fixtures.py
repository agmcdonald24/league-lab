"""DY-7 (Iteration 39): a small, fictional cfbfastR-shaped pair of files for the prospect seed's tests —
``rosters_2026.parquet`` (the roster columns the seed reads) and ``player_stats_2026.csv`` (play-level stat rows in the
real file's shape: the passer and the receiver on a completion row, the rusher on a rush row, the scorer in
``touchdown_player_id`` — ONE scorer per play: on a touchdown pass the real file names the passer on some rows and
the receiver on others, with both ids on the row either way). Nothing here is a real
player. Run from the repository root: ``uv run python tests/fixtures/cfb/make_cfb_fixtures.py``."""

from __future__ import annotations

import csv
from pathlib import Path

import polars as pl

HERE = Path(__file__).resolve().parent

# athlete_id, first, last, team, year, position, height, weight
ROSTER = [
    ("1005", "Ezra", "Pine", "Lakeside", 3, "TE", 77, 248),          # a transfer, listed on his old roster first
    ("1001", "Avery", "Stone", "Cedar Tech", 4, "QB", 75, 218),
    ("1002", "Beck", "Rowan", "Cedar Tech", 3, "WR", 73, 196),
    ("1003", "Cole", "Marsh", "Cedar Tech", 2, "RB", 70, 205),
    ("1004", "Dane", "Oakley", "Cedar Tech", 1, "WR", 72, 180),      # a freshman: left out
    ("1005", "Ezra", "Pine", "Harbor State", 3, "TE", 77, 248),
    ("1006", "Finn", "Hollis", "Harbor State", 4, "RB", 69, 211),
    ("1007", "Gray", "Ashby", "Harbor State", 3, "QB", 74, 210),     # a few plays: under the floor
    ("1008", "Hale", "Winter", "Harbor State", 4, "OL", 78, 310),    # a lineman: left out
    ("1009", "Ivo", "Quill", "Lakeside", 2026, "WR", 71, 185),       # the bad year value: left out
    ("1010", "Jude", "Reyes", "Lakeside", 4, "WR", 72, 190),         # on the roster, no stat row: left out
    ("1006", "Finn", "Hollis", "Harbor State", 4, "RB", 69, 211),    # a duplicate roster row: kept once
]
CONF = {"Cedar Tech": "Big Ten", "Harbor State": "Big Sky", "Lakeside": "Gulf South"}


def rows() -> list[dict]:
    out: list[dict] = []
    pid = 0

    def play(game, team, **kw):
        nonlocal pid
        pid += 1
        base = {"game_id": game, "season": "2026", "week": str(game), "team": team, "conference": CONF[team],
                "opponent": "Someone", "play_id": str(pid)}
        base.update(kw)
        out.append(base)

    for g in (1, 2, 3):
        # Cedar Tech: Stone throws to Rowan (and once to Oakley), Marsh runs
        for yds in (12, 8, 25, 40, 35):
            play(g, "Cedar Tech", completion_player_id="1001", completion_yds=str(yds), reception_player_id="1002",
                 reception_yds=str(yds))
        play(g, "Cedar Tech", completion_player_id="1001", completion_yds="15", reception_player_id="1004",
             reception_yds="15")
        play(g, "Cedar Tech", incompletion_player_id="1001", incompletion_stat="1")
        play(g, "Cedar Tech", incompletion_player_id="1001", incompletion_stat="1")
        # a touchdown pass whose named scorer is the passer: the receiver is on the row all the same
        play(g, "Cedar Tech", completion_player_id="1001", completion_yds="9", reception_player_id="1002",
             reception_yds="9", touchdown_player_id="1001", touchdown_stat="1")
        for yds in (6, 4, 31, -2):
            play(g, "Cedar Tech", rush_player_id="1003", rush_yds=str(yds))
        play(g, "Cedar Tech", rush_player_id="1003", rush_yds="3", touchdown_player_id="1003", touchdown_stat="1")
        # Harbor State: Ashby throws a little, Hollis runs a lot, Pine catches
        play(g, "Harbor State", completion_player_id="1007", completion_yds="7", reception_player_id="1005",
             reception_yds="7")
        for yds in (10, 12, 5, 20, 7, 3):
            play(g, "Harbor State", rush_player_id="1006", rush_yds=str(yds))
        play(g, "Harbor State", rush_player_id="1006", rush_yds="1", touchdown_player_id="1006", touchdown_stat="1")
        play(g, "Harbor State", completion_player_id="1007", completion_yds="22", reception_player_id="1005",
             reception_yds="22", touchdown_player_id="1005", touchdown_stat="1")   # a receiving TD credited to the receiver
    # a catch lateraled to a back who scores: a touchdown for neither the passer nor the receiver
    play(3, "Cedar Tech", completion_player_id="1001", completion_yds="5", reception_player_id="1004",
         reception_yds="5", touchdown_player_id="1003", touchdown_stat="1")
    play(1, "Cedar Tech", interception_thrown_player_id="1001", interception_thrown_stat="1")
    play(2, "Cedar Tech", interception_thrown_player_id="1001", interception_thrown_stat="1")
    return out


def main() -> None:
    pl.DataFrame({
        "athlete_id": [r[0] for r in ROSTER], "first_name": [r[1] for r in ROSTER], "last_name": [r[2] for r in ROSTER],
        "team": [r[3] for r in ROSTER], "weight": [r[7] for r in ROSTER], "height": [r[6] for r in ROSTER],
        "jersey": ["1"] * len(ROSTER), "year": [r[4] for r in ROSTER], "position": [r[5] for r in ROSTER],
        "headshot_url": [f"https://example.invalid/{r[0]}.png" for r in ROSTER], "season": [2026] * len(ROSTER),
    }).with_columns(pl.col("year").cast(pl.Int32), pl.col("weight").cast(pl.Int32), pl.col("height").cast(pl.Int32)) \
        .write_parquet(HERE / "rosters_2026.parquet")
    cols = ["game_id", "season", "week", "team", "conference", "opponent", "play_id", "reception_player_id",
            "reception_yds", "completion_player_id", "completion_yds", "incompletion_player_id", "incompletion_stat",
            "interception_thrown_player_id", "interception_thrown_stat", "rush_player_id", "rush_yds",
            "touchdown_player_id", "touchdown_stat"]
    with (HERE / "player_stats_2026.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, lineterminator="\n", restval="NA")
        w.writeheader()
        w.writerows(rows())


if __name__ == "__main__":
    main()
