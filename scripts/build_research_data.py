#!/usr/bin/env python3
"""SEO-1 research pages: build ``api/league_lab_api/public/research_data/rookie_research.json`` from the rookie-model
outputs (``analysis/rookie_model/out/dataset.csv``, ``models.csv``, ``correlations.csv``; docs/ROOKIE_MODEL.md).

The API image does not contain ``analysis/`` (.dockerignore), so the public research pages read this committed,
generated file. It is deterministic: sorted keys, rounded numbers, no build timestamp. ``built_from`` carries each
input's sha256 and row count, ``analysis_date`` is the date the analysis outputs were last committed (git), and
``vintage`` the data's own coverage (draft classes, the last NFL season observed). ``api/tests/test_seo_research.py``
fails when the committed JSON differs from a fresh build of the committed CSVs — regenerate with:

    uv run python scripts/build_research_data.py            # write
    uv run python scripts/build_research_data.py --check    # exit 1 when the committed file is stale

Standard library only, so the API's test environment can run it.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import statistics
import subprocess
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "analysis" / "rookie_model" / "out"
OUT = ROOT / "api" / "league_lab_api" / "public" / "research_data" / "rookie_research.json"
INPUTS = ("dataset.csv", "models.csv", "correlations.csv")
POSITIONS = ("QB", "RB", "WR", "TE")
# the outcome window is three NFL seasons; RM-1 (analyze.py CLASSES) used 2018–2023 with a matched college record
RM1_CLASSES = (2018, 2023)
SMALL_SAMPLE = 10
BUCKETS = ("Round 1, picks 1–12", "Round 1, picks 13 and later", "Round 2", "Round 3", "Rounds 4–5", "Rounds 6–7",
           "Undrafted")


def _r(x: float | None, digits: int = 4) -> float | None:
    return None if x is None else round(float(x), digits)


def _f(v: str) -> float | None:
    try:
        return float(v) if v not in ("", "NA") else None
    except ValueError:
        return None


def _rows(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def bucket(draft_round: str, draft_pick: str) -> str:
    """Draft capital bucket. Round 1 is split at pick 12 by the round itself (a forfeited pick moves pick 32 into
    round 2); a player with no draft round is undrafted (none in the current dataset, which has drafted players only)."""
    rnd, pick = _f(draft_round), _f(draft_pick)
    if rnd is None:
        return "Undrafted"
    rnd = int(rnd)
    if rnd == 1:
        return BUCKETS[0] if pick is not None and pick <= 12 else BUCKETS[1]
    if rnd in (2, 3):
        return BUCKETS[rnd]
    return BUCKETS[4] if rnd in (4, 5) else BUCKETS[5]


def _hit_row(position: str, b: str, group: list[dict[str, str]]) -> dict:
    n = len(group)
    top12 = sum(r["hit_top12"] == "true" for r in group)
    top = sum(r["hit_top"] == "true" for r in group)
    ppg = sorted(v for v in (_f(r["best_ppg_3"]) for r in group) if v is not None)
    return {"position": position, "bucket": b, "n": n,
            "top12_hits": top12, "top12_rate": _r(top12 / n) if n else None,
            "top_hits": top, "top_rate": _r(top / n) if n else None,
            "ppg_n": len(ppg), "median_best_ppg": _r(statistics.median(ppg), 2) if ppg else None,
            "small_sample": n < SMALL_SAMPLE}


def hit_rates(dataset: list[dict[str, str]]) -> dict:
    full = [r for r in dataset if r["window_seasons"] == "3"]
    years = sorted({int(r["draft_year"]) for r in full})
    rows = []
    for pos in (*POSITIONS, "ALL"):
        for b in BUCKETS:
            g = [r for r in full if (pos == "ALL" or r["position"] == pos)
                 and bucket(r["draft_round"], r["draft_pick"]) == b]
            if g:
                rows.append(_hit_row(pos, b, g))
    return {"classes": [years[0], years[-1]], "n_players": len(full),
            "undrafted_in_data": any(r["bucket"] == "Undrafted" for r in rows),
            "small_sample_below": SMALL_SAMPLE, "rows": rows}


def rm1(dataset: list[dict[str, str]], models: list[dict[str, str]], correlations: list[dict[str, str]]) -> dict:
    lo, hi = RM1_CLASSES
    analysed = [r for r in dataset if r["college_matched"] == "true" and lo <= int(r["draft_year"]) <= hi]
    by_pos = {p: sum(r["position"] == p for r in analysed) for p in POSITIONS}
    m = [{"position": r["position"], "model": r["model"], "n": int(r["n"]),
          "spearman_heldout": _r(_f(r["spearman_heldout"])), "auc_hit_heldout": _r(_f(r["auc_hit_heldout"])),
          "top5_hit_rate": _r(_f(r["top5_hit_rate"])), "top5_median_best_ppr": _r(_f(r["top5_median_best_ppr"]), 2)}
         for r in models]
    c = [{"position": r["position"], "feature": r["feature"], "label": r["label"], "n": int(r["n"]),
          "rho_outcome": _r(_f(r["rho_outcome"])), "rho_hit": _r(_f(r["rho_hit"])),
          "rho_with_pick": _r(_f(r["rho_with_pick"])), "partial_after_pick": _r(_f(r["partial_after_pick"]))}
         for r in correlations]
    return {"classes": [lo, hi], "n_players": len(analysed), "n_by_position": by_pos, "models": m, "correlations": c}


def build(src: Path = SRC, analysis_date: str | None = None) -> dict:
    data = {name: _rows(src / name) for name in INPUTS}
    ds = data["dataset.csv"]
    observed = [int(r["draft_year"]) + int(r["window_seasons"]) - 1 for r in ds if int(r["window_seasons"] or 0) > 0]
    years = sorted({int(r["draft_year"]) for r in ds})
    return {
        "analysis_date": analysis_date or committed_date(src),
        "built_from": {f"analysis/rookie_model/out/{n}": {"rows": len(data[n]), "sha256": _sha256(src / n)}
                       for n in INPUTS},
        "vintage": {"draft_classes": [years[0], years[-1]], "last_nfl_season": max(observed)},
        "hit_rates": hit_rates(ds),
        "rm1": rm1(ds, data["models.csv"], data["correlations.csv"]),
    }


def committed_date(src: Path = SRC) -> str:
    """The date the analysis outputs were last committed; today when they have uncommitted changes (the commit that
    carries them and the regenerated JSON is then today's)."""
    try:
        dirty = subprocess.run(["git", "status", "--porcelain", "--", str(src)], cwd=ROOT, capture_output=True,
                               text=True, check=True).stdout.strip()
        if not dirty:
            got = subprocess.run(["git", "log", "-1", "--format=%cs", "--", str(src)], cwd=ROOT, capture_output=True,
                                 text=True, check=True).stdout.strip()
            if got:
                return got
    except (OSError, subprocess.CalledProcessError):
        pass
    return date.today().isoformat()


def dumps(d: dict) -> str:
    return json.dumps(d, sort_keys=True, indent=1, ensure_ascii=False) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--check", action="store_true", help="exit 1 if the committed JSON is stale")
    a = ap.parse_args(argv)
    text = dumps(build())
    if a.check:
        ok = OUT.exists() and OUT.read_text(encoding="utf-8") == text
        print("research data up to date" if ok else f"stale: regenerate {OUT.relative_to(ROOT)}")
        return 0 if ok else 1
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(text, encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
