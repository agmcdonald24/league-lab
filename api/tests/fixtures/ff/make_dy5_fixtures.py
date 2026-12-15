"""DY-5 (Iteration 39): the rookie-board fixture — the ``drk`` (FantasyPros rookie ECR) rows of DynastyProcess's
``db_fpecr_latest.csv`` plus a few rows of other ranking types (so the reader's filter is tested), and the rookies'
rows added to the id-table fixture when the real id table knows them (ids only; three rookies are left out of the id
table on purpose so the unmapped case is tested too).

Run from the repository root with the two real files downloaded beside each other (never committed):

    curl -sSo /tmp/dp/db_fpecr_latest.csv https://raw.githubusercontent.com/dynastyprocess/data/master/files/db_fpecr_latest.csv
    curl -sSo /tmp/dp/db_playerids.csv https://raw.githubusercontent.com/dynastyprocess/data/master/files/db_playerids.csv
    uv run python api/tests/fixtures/ff/make_dy5_fixtures.py /tmp/dp/db_fpecr_latest.csv /tmp/dp/db_playerids.csv
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
NA = {"", "NA"}
LEAVE_UNMAPPED = 3            # the last three rookies by rank stay out of the id table
OTHER_ROWS = 6                # non-rookie rows kept so the filter is exercised


def main(fpecr_csv: str, ids_csv: str) -> None:
    with open(fpecr_csv, newline="", encoding="utf-8") as fh:
        rd = csv.DictReader(fh)
        cols = list(rd.fieldnames or [])
        rows = list(rd)
    rookies = sorted((r for r in rows if r["ecr_type"] == "drk"), key=lambda r: float(r["ecr"] or 1e9))
    others = [r for r in rows if r["ecr_type"] != "drk"][:OTHER_ROWS]
    with (HERE / "fpecr_latest.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, lineterminator="\n")
        w.writeheader()
        w.writerows(others + rookies)
    # the id table: add the rookies the real table knows by FantasyPros id, except the last few
    fx_path = HERE / "db_playerids.csv"
    with fx_path.open(newline="", encoding="utf-8") as fh:
        rd = csv.DictReader(fh)
        icols = list(rd.fieldnames or [])
        irows = list(rd)
    have_fp = {r["fantasypros_id"] for r in irows if r.get("fantasypros_id") not in NA}
    have_gsis = {r["gsis_id"] for r in irows if r.get("gsis_id") not in NA}
    have_sleeper = {r["sleeper_id"] for r in irows if r.get("sleeper_id") not in NA}
    real_by_fp = {r["fantasypros_id"]: r for r in csv.DictReader(open(ids_csv, newline="", encoding="utf-8"))
                  if r.get("fantasypros_id") not in NA}
    added = 0
    for r in rookies[:-LEAVE_UNMAPPED]:
        fp = r["id"]
        if fp in have_fp or fp not in real_by_fp:
            continue
        real = real_by_fp[fp]
        if real.get("gsis_id") in have_gsis or real.get("sleeper_id") in have_sleeper:
            continue
        if real.get("sleeper_id") in NA and real.get("gsis_id") in NA:
            continue
        irows.append({c: (real.get(c) if real.get(c) not in NA else "NA") for c in icols})
        have_fp.add(fp)
        added += 1
    with fx_path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=icols, lineterminator="\r\n")
        w.writeheader()
        w.writerows(irows)
    mapped = sum(1 for r in rookies if r["id"] in have_fp)
    print(f"rookie board: {len(rookies)} rookies ({mapped} with an id in the fixture table), {len(others)} other rows; "
          f"id table: {len(irows)} rows ({added} added)")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
