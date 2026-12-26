"""DY-7 (Iteration 39): the prospect-board fixture — the top rows of the real 2027 seed (cfbfastR-data's 2026 rosters
and play-level stats, CC BY 4.0: public college statistics, attributed in docs/SOURCES.md) as the ``prospects.board``
table would hold them, with a few hand columns filled in so the API's ordering (our ranks first, ties, the unranked in
seed order, a hidden row) is tested. The committed CSV is the seed of 2026-12-16, from before a line had a source
(``stats_source``): it stands for a table the seed has not rewritten yet. Run from the repository root with the four
files downloaded (never committed):

    curl -sSo /tmp/cfb/rosters_2026.parquet https://raw.githubusercontent.com/sportsdataverse/cfbfastR-data/main/rosters/parquet/rosters_2026.parquet
    curl -sSo /tmp/cfb/player_stats_2026.csv https://raw.githubusercontent.com/sportsdataverse/cfbfastR-data/main/player_stats/csv/player_stats_2026.csv
    (cfb_schedules_2026.parquet and player_box_2026.parquet: league_lab.college_games.URLS)
    uv run python api/tests/fixtures/ff/make_dy7_fixtures.py /tmp/cfb/{rosters_2026.parquet,player_stats_2026.csv,cfb_schedules_2026.parquet,player_box_2026.parquet}
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "src"))
from league_lab import prospects as P  # noqa: E402

HERE = Path(__file__).resolve().parent
TOP = 80
SEEDED_AT = "2026-12-16 06:10:00+00"
# hand columns by seed rank: (our_rank, tier, notes, hidden, updated_at, highlight_url)
HAND = {
    5: (1, "1", "The one we want: a runner at quarterback who also throws; superflex gold if he declares.", False, "2026-12-16 15:00:00+00",
        "https://www.youtube.com/watch?v=abcdefghijk"),      # a tape as a watch link
    8: (2, "1", "Three-down back at a big school; the pass-catching is real.", False, "2026-12-16 15:02:00+00", "ABCDEFGHIJ1"),   # a bare id
    16: (3, "2", None, False, "2026-12-16 15:03:00+00"),
    4: (3, "2", "A tie on purpose: same tier as the one above, the seed breaks it.", False, "2026-12-16 15:04:00+00"),
    7: (5, "2", None, False, "2026-12-16 15:05:00+00"),
    2: (None, None, None, True, "2026-12-16 15:06:00+00"),          # hidden: not on the page
    11: (None, "watch", "No rank yet; a tier and a note only.", False, "2026-12-16 15:07:00+00"),
}


def main(rosters: str, stats: str, schedule: str, box: str) -> None:
    rows = P.build(Path(rosters), Path(stats), schedule_path=Path(schedule), box_path=Path(box), season=2026)[:TOP]
    cols = ["class_year", "athlete_id", *[f.name for f in P.Prospect.__dataclass_fields__.values()
                                          if f.name not in ("athlete_id", "play_line")],
            "seeded_at", "our_rank", "tier", "notes", "hidden", "fp_id", "sleeper_id", "highlight_url", "updated_at", "updated_by"]
    with (HERE / "prospects_board.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, lineterminator="\n")
        w.writeheader()
        for p in rows:
            d = P.prospect_dict(p)
            hand = HAND.get(p.seed_rank, (None, None, None, False, None, None))
            d.update(class_year=2027, seeded_at=SEEDED_AT, our_rank=hand[0], tier=hand[1], notes=hand[2],
                     hidden=hand[3], fp_id=None, sleeper_id=None, highlight_url=hand[5] if len(hand) > 5 else None, updated_at=hand[4],
                     updated_by="league_lab_pipeline" if hand[4] else None)
            w.writerow({c: ("" if d.get(c) is None else d[c]) for c in cols})
    print(f"wrote {HERE / 'prospects_board.csv'}: {len(rows)} rows")


if __name__ == "__main__":
    main(*sys.argv[1:5])
