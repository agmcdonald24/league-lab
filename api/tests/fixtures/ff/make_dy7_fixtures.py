"""DY-7 (Iteration 39; the editorial columns: the December 2026 audit): the prospect-board fixture — a sample of
the real 2027 seed (the top of the class, plus the best of each position and level) (cfbfastR-data's 2026 rosters and play-level stats, CC BY 4.0: public college statistics, attributed
in docs/SOURCES.md) as the ``prospects.board`` table would hold them, with a few hand columns filled in so the API's
two lists are tested: the published evaluations by tier and order, a draft that must not show, a hidden row, a
declaration on an unreviewed player. Run from the repository root with the two files downloaded (never committed):

    curl -sSo /tmp/cfb/rosters_2026.parquet https://raw.githubusercontent.com/sportsdataverse/cfbfastR-data/main/rosters/parquet/rosters_2026.parquet
    curl -sSo /tmp/cfb/player_stats_2026.csv https://raw.githubusercontent.com/sportsdataverse/cfbfastR-data/main/player_stats/csv/player_stats_2026.csv
    uv run python api/tests/fixtures/ff/make_dy7_fixtures.py /tmp/cfb/rosters_2026.parquet /tmp/cfb/player_stats_2026.csv
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "src"))
from league_lab import prospects as P  # noqa: E402

HERE = Path(__file__).resolve().parent
TOP = 120                                    # the top of the class, plus the best of each position and level below it
PER_POSITION, PER_LEVEL = 40, 15
SEEDED_AT = "2026-12-17 06:10:00+00"
T = "2026-12-17 15:0{}:00+00"
# hand columns by seed rank. Published: tier, order within it, reason, risk, the day reviewed (+ an overall rank, notes,
# a tape on some). The rest: a draft (never on the page), a hidden row, a declaration on an unreviewed player.
HAND = {
    5: dict(review_status="published", tier="1", tier_order=1, our_rank=1, reviewed_on="2026-12-17", updated_at=T.format(0),
            reason="A runner at quarterback who also throws; superflex gold if he declares.",
            risk="The passing volume came against a soft schedule.", notes="The one we want.",
            highlight_url="https://www.youtube.com/watch?v=abcdefghijk", declaration="declared"),
    8: dict(review_status="published", tier="1", tier_order=2, our_rank=2, reviewed_on="2026-12-17", updated_at=T.format(1),
            reason="Three-down work at a big school; the pass-catching is real.", risk="Heavy usage for two seasons.",
            highlight_url="ABCDEFGHIJ1"),
    16: dict(review_status="published", tier="2", tier_order=None, our_rank=None, reviewed_on="2026-12-16", updated_at=T.format(2),
             reason="Production without the size.", risk=None),
    4: dict(review_status="published", tier="2", tier_order=1, our_rank=None, reviewed_on="2026-12-17", updated_at=T.format(3),
            reason="Ordered inside the tier on purpose.", risk="Age: a fifth-year senior."),
    7: dict(review_status="published", tier="watch", tier_order=None, our_rank=None, reviewed_on="2026-12-15", updated_at=T.format(4),
            reason="Not graded into a numbered tier yet: one to keep an eye on.", risk=None),
    2: dict(hidden=True, updated_at=T.format(5)),                                  # hidden: not on the page
    11: dict(review_status="draft", tier="1", tier_order=3, reason="A draft: must not reach the page.", risk="Unfinished.",
             notes="draft note", updated_at=T.format(6)),
    3: dict(declaration="returning", updated_at=T.format(7)),                      # a declaration, no review
}
HAND_COLS = ["our_rank", "tier", "notes", "hidden", "fp_id", "sleeper_id", "highlight_url", "updated_at", "updated_by",
             "tier_order", "reason", "risk", "reviewed_on", "review_status", "declaration"]


def main(rosters: str, stats: str) -> None:
    seed = P.build(Path(rosters), Path(stats), season=2026)
    keep = {p.athlete_id for p in seed[:TOP]}
    for pos in P.POSITIONS:
        keep |= {p.athlete_id for p in [q for q in seed if q.position == pos][:PER_POSITION]}
    for lvl in ("FCS", "other", None):
        keep |= {p.athlete_id for p in [q for q in seed if q.level == lvl][:PER_LEVEL]}
    rows = [p for p in seed if p.athlete_id in keep]                # the class's own ranks stay on every row
    cols = ["class_year", "athlete_id", *[f.name for f in P.Prospect.__dataclass_fields__.values()
                                          if f.name not in ("athlete_id",)], "seeded_at", *HAND_COLS]
    with (HERE / "prospects_board.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, lineterminator="\n")
        w.writeheader()
        for p in rows:
            d = P.prospect_dict(p)
            hand = HAND.get(p.seed_rank, {})
            d.update(class_year=2027, seeded_at=SEEDED_AT, hidden=False, review_status="unreviewed",
                     **{c: None for c in HAND_COLS if c not in ("hidden", "review_status")})
            d.update(hand)
            d["updated_by"] = "league_lab_pipeline" if d["updated_at"] else None
            w.writerow({c: ("" if d.get(c) is None else d[c]) for c in cols})
    print(f"wrote {HERE / 'prospects_board.csv'}: {len(rows)} rows")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
