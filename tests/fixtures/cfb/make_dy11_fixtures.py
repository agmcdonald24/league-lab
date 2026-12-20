"""DY-11: a small excerpt of the real cfbfastR-cfb-data files (CC BY 4.0, sportsdataverse) for the college game log's
tests — Ohio State's 2025 and 2026 schedules, and only the rows the tests need:

* ``cfb_schedules_{2025,2026}.parquet`` — every Ohio State game (all schedule columns), plus 2026's CFP first round
  game Tennessee–Iowa (401874296) and the 2025 CFP national championship (round words);
* ``player_box_{2025,2026}.parquet`` — Jeremiah Smith (5079720) on every category, Julian Sayin (5079712) on every
  category in three 2025 games (passing "C/ATT" and interceptions thrown), Caleb Downs (4870706) in 401752815 (the
  defensive ``interceptions`` category: never a passing interception, no box line);
* ``game_rosters_{2025,2026}.parquet`` — Smith's and Sayin's rows, the columns the module reads plus ``did_not_play``.

Run from the repository root with the full files' directory:
``uv run python tests/fixtures/cfb/make_dy11_fixtures.py <dir with cfb_schedules_*, player_box_*, game_rosters_*>``."""

from __future__ import annotations

import sys
from pathlib import Path

import polars as pl

HERE = Path(__file__).resolve().parent
OSU = 194
SMITH, SAYIN, DOWNS = 5079720, 5079712, 4870706
SAYIN_GAMES = [401752677, 401752815, 401752827]
EXTRA_GAMES = {2025: [401769076], 2026: [401874296]}
BOX_COLS = ["completions/passingAttempts", "passingYards", "passingTouchdowns", "interceptions", "category",
            "athlete_id", "athlete_name", "team_id", "rushingAttempts", "rushingYards", "rushingTouchdowns",
            "longRushing", "receptions", "receivingYards", "receivingTouchdowns", "longReception", "fumbles",
            "game_id", "season"]
ROSTER_COLS = ["athlete_id", "full_name", "team_id", "game_id", "season", "week", "did_not_play"]


def main(src: Path) -> None:
    for season in (2025, 2026):
        s = pl.read_parquet(src / f"cfb_schedules_{season}.parquet")
        s = s.filter((pl.col("home_id") == OSU) | (pl.col("away_id") == OSU) | pl.col("game_id").is_in(EXTRA_GAMES[season]))
        s.write_parquet(HERE / f"cfb_schedules_{season}.parquet")
        b = pl.read_parquet(src / f"player_box_{season}.parquet", columns=BOX_COLS)
        b = b.filter((pl.col("athlete_id") == SMITH)
                     | ((pl.col("athlete_id") == SAYIN) & pl.col("game_id").is_in(SAYIN_GAMES))
                     | ((pl.col("athlete_id") == DOWNS) & (pl.col("game_id") == 401752815)))
        b.write_parquet(HERE / f"player_box_{season}.parquet")
        r = pl.read_parquet(src / f"game_rosters_{season}.parquet", columns=ROSTER_COLS)
        r = r.filter(pl.col("athlete_id").is_in([SMITH, SAYIN]))
        r.write_parquet(HERE / f"game_rosters_{season}.parquet")
        print(season, s.height, "games,", b.height, "box rows,", r.height, "roster rows")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
