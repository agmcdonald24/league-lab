#!/usr/bin/env python3
"""SEO-1 research pages: build ``api/league_lab_api/public/research_data/rookie_research.json`` from the rookie-model
outputs (``analysis/rookie_model/out/dataset.csv``, ``models.csv``, ``correlations.csv``; docs/ROOKIE_MODEL.md), and
``research_data/prospect_comps.json`` (the historical pool for the prospect profiles' college production comparisons:
``comps()`` below; read by ``league_lab_api/public/prospect_pages.py``).

The API image does not contain ``analysis/`` (.dockerignore), so the public research pages read this committed,
generated files. They are deterministic: sorted keys, rounded numbers, no build timestamp. ``built_from`` carries each
input's sha256 and row count, ``analysis_date`` is the date the analysis outputs were last committed (git), and
``vintage`` the data's own coverage (draft classes, the last NFL season observed). ``api/tests/test_seo_research.py``
(and ``test_seo_prospects.py`` for the comparisons) fail when a committed JSON differs from a fresh build of the
committed CSVs — regenerate with:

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
COMPS_OUT = OUT.with_name("prospect_comps.json")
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


# ---- prospect comparisons ------------------------------------------------------------------------------------------
# Per position, the per-game features of the final college season that the similarity uses: (key, label, numerator).
# Passing and receiving touchdowns are left out on purpose: dataset.csv was built when a touchdown pass counted only for
# the one scorer the play file names (half of them for the passer, half for the receiver), and that file also misses
# touchdowns outright by a share that changes with the season. The prospect's side is the same file's line
# (prospects.board.play_line), never his box score.
COMP_FEATURES: dict[str, tuple[tuple[str, str, str], ...]] = {
    "QB": (("pass_ypg", "Pass yds/g", "pass_yds"), ("int_pg", "INT/g", "pass_int"),
           ("rush_ypg", "Rush yds/g", "rush_yds")),
    "RB": (("rush_ypg", "Rush yds/g", "rush_yds"), ("rush_tdpg", "Rush TD/g", "rush_td"),
           ("rec_pg", "Rec/g", "rec"), ("rec_ypg", "Rec yds/g", "rec_yds")),
    "WR": (("rec_pg", "Rec/g", "rec"), ("rec_ypg", "Rec yds/g", "rec_yds")),
    "TE": (("rec_pg", "Rec/g", "rec"), ("rec_ypg", "Rec yds/g", "rec_yds")),
}
COMP_CLASSES = (2015, 2023)          # three full NFL seasons observed (through 2025)
COMP_MIN_GAMES = 6
COMP_COLLEGE_POSITIONS = {"QB", "RB", "WR", "TE", "FB"}   # a final season at an offensive skill position


def _comp_player(r: dict[str, str], feats: tuple[tuple[str, str, str], ...]) -> dict | None:
    games = _f(r["final_games"])
    if r["college_matched"] != "true" or games is None or games < COMP_MIN_GAMES:
        return None
    if r["college_position"] not in COMP_COLLEGE_POSITIONS:
        return None
    pg = {}
    for key, _label, src in feats:
        v = _f(r[src])
        if v is None:
            return None
        pg[key] = _r(v / games, 3)
    rnd, pick, fin = _f(r["draft_round"]), _f(r["draft_pick"]), _f(r["best_finish_3"])
    return {"gsis_id": r["gsis_id"], "name": r["display_name"], "school": r["final_school"] or None,
            "final_season": int(r["final_season"]), "games": int(games), "draft_year": int(r["draft_year"]),
            "draft_round": int(rnd) if rnd is not None else None, "draft_pick": int(pick) if pick is not None else None,
            "pg": pg, "best_ppg_3": _r(_f(r["best_ppg_3"]), 2), "hit_top12": r["hit_top12"] == "true",
            "best_finish_3": int(fin) if fin is not None else None}


def comps(src: Path = SRC) -> dict:
    """The historical pool: drafted players of ``COMP_CLASSES`` with a matched final college season of at least
    ``COMP_MIN_GAMES`` games, per (NFL) position, with the per-game features and the pool's mean and (population)
    standard deviation of each, so a page can z-score a prospect against the same pool."""
    path = src / "dataset.csv"
    ds = _rows(path)
    lo, hi = COMP_CLASSES
    out: dict = {}
    for pos, feats in COMP_FEATURES.items():
        players = []
        for r in ds:
            if r["position"] == pos and lo <= int(r["draft_year"]) <= hi and r["window_seasons"] == "3":
                p = _comp_player(r, feats)
                if p is not None:
                    players.append(p)
        players.sort(key=lambda p: (p["draft_year"], p["draft_pick"] or 10**4, p["gsis_id"]))
        mean = {k: _r(statistics.fmean(p["pg"][k] for p in players)) for k, _l, _s in feats}
        sd = {k: _r(statistics.pstdev(p["pg"][k] for p in players)) for k, _l, _s in feats}
        out[pos] = {"features": [[k, label, s] for k, label, s in feats], "mean": mean, "sd": sd, "n": len(players),
                    "players": players}
    return {"built_from": {"analysis/rookie_model/out/dataset.csv": {"rows": len(ds), "sha256": _sha256(path)}},
            "classes": list(COMP_CLASSES), "min_games": COMP_MIN_GAMES, "last_nfl_season": max(int(r["draft_year"]) + int(r["window_seasons"]) - 1 for r in ds
                                   if int(r["window_seasons"] or 0) > 0),
            "positions": out}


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
    files = ((OUT, dumps(build())), (COMPS_OUT, dumps(comps())))
    if a.check:
        stale = [p for p, text in files if not p.exists() or p.read_text(encoding="utf-8") != text]
        for p in stale:
            print(f"stale: regenerate {p.relative_to(ROOT)}")
        if not stale:
            print("research data up to date")
        return 1 if stale else 0
    for p, text in files:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
        print(f"wrote {p.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
