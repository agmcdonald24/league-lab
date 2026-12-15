"""DY-3 (Iteration 39): the dynasty-value fixtures, an excerpt of DynastyProcess's ``values.csv`` (GPL-3.0; the terms in
docs/DYNASTY_TERMS.md) for the tests and the web's fixture e2e, and ``fantasypros_id`` added to the id-table fixture.

Run from the repository root with the two real files downloaded beside each other (never committed):

    curl -sSo /tmp/dp/values.csv https://raw.githubusercontent.com/dynastyprocess/data/master/files/values.csv
    curl -sSo /tmp/dp/db_playerids.csv https://raw.githubusercontent.com/dynastyprocess/data/master/files/db_playerids.csv
    uv run python api/tests/fixtures/ff/make_dy3_fixtures.py /tmp/dp/values.csv /tmp/dp/db_playerids.csv

What it writes:
* ``api/tests/fixtures/ff/db_playerids.csv``: the same rows and columns as before plus ``fantasypros_id`` (joined by
  gsis_id from the real table; NA where the real table has none);
* ``api/tests/fixtures/ff/values.csv``: every pick row, the top 120 valued players (1QB) whose id the fixture table
  knows, every valued player on a Test League roster, and the real rows whose ``fp_id`` the id table does not know
  (the quarantine case) — the source's own numbers, unchanged, with its scrape date.
"""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SLEEPER = HERE.parent / "sleeper"
TEST_LEAGUE = "9000000000000000001"
TOP = 120
NA = {"", "NA"}


def main(values_csv: str, ids_csv: str) -> None:
    real = {r["gsis_id"]: r for r in csv.DictReader(open(ids_csv, newline="", encoding="utf-8")) if r.get("gsis_id") not in NA}
    fp_of_gsis = {g: r["fantasypros_id"] for g, r in real.items() if r.get("fantasypros_id") not in NA}
    # 1. the id-table fixture + fantasypros_id (one id per player; an id on two rows would be quarantined by IL-5)
    fx_path = HERE / "db_playerids.csv"
    with fx_path.open(newline="", encoding="utf-8") as fh:
        rd = csv.DictReader(fh)
        cols = list(rd.fieldnames or [])
        rows = list(rd)
    if "fantasypros_id" not in cols:
        cols.append("fantasypros_id")
    seen: set[str] = set()
    for r in rows:
        fp = fp_of_gsis.get(r.get("gsis_id") or "", "NA")
        if fp in seen:
            fp = "NA"
        seen.add(fp)
        r["fantasypros_id"] = fp
    with fx_path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, lineterminator="\r\n")   # the fixture's own line ends
        w.writeheader()
        w.writerows(rows)
    known_fp = {r["fantasypros_id"] for r in rows if r["fantasypros_id"] != "NA"}
    sleeper_of_fp = {r["fantasypros_id"]: r["sleeper_id"] for r in rows if r["fantasypros_id"] != "NA"}
    # 2. the values excerpt
    with open(values_csv, newline="", encoding="utf-8") as fh:
        rd = csv.DictReader(fh)
        vcols = list(rd.fieldnames or [])
        vals = list(rd)
    rostered: set[str] = set()
    for r in json.loads((SLEEPER / f"rosters_{TEST_LEAGUE}.json").read_text()):
        rostered.update(str(p) for p in (r.get("players") or []))
    players = [v for v in vals if v["pos"] != "PICK"]
    picks = [v for v in vals if v["pos"] == "PICK"]
    mapped = [v for v in players if v["fp_id"] in known_fp]
    mapped.sort(key=lambda v: -float(v["value_1qb"] or 0))
    keep = {v["fp_id"]: v for v in mapped[:TOP]}
    for v in mapped:
        if sleeper_of_fp.get(v["fp_id"]) in rostered:
            keep[v["fp_id"]] = v
    unmapped = [v for v in players if v["fp_id"] not in known_fp and v["fp_id"] not in NA][:3]
    out = sorted(keep.values(), key=lambda v: -float(v["value_1qb"] or 0)) + unmapped + picks
    with (HERE / "values.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=vcols, lineterminator="\n", quoting=csv.QUOTE_NONNUMERIC)
        w.writeheader()
        for v in out:
            w.writerow({k: (v[k] if v[k] not in NA else "NA") for k in vcols})
    print(f"id table: {len(rows)} rows, {len(known_fp)} with a FantasyPros id; values: {len(keep)} players "
          f"({sum(1 for v in keep.values() if sleeper_of_fp.get(v['fp_id']) in rostered)} on Test League rosters), "
          f"{len(unmapped)} unmapped, {len(picks)} picks; scrape {vals[0]['scrape_date']}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
