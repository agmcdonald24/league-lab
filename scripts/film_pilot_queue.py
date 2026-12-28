"""MX-4: the review queue for the film pilot (read-only; docs/MATCHUP_EVIDENCE.md § "MX-4").

The brief's pilot: two games, 100 dropbacks, stratified across sacks, hits, breakups, ordinary completions and clean
plays, with random non-events, timed, and 20 plays labelled independently by a second reviewer. This writes that queue
from the warehouse's own plays: nothing is charted here, no video is fetched, and nothing is published.

    uv run python scripts/film_pilot_queue.py 2026_15_KC_DEN 2026_16_PHI_DAL            # reports/film_pilot/queue.csv
    uv run python scripts/film_pilot_queue.py GAME_A GAME_B --n 100 --second 20 --seed 7 --out reports/film_pilot

Every dropback of the two games is put in one stratum; each stratum is sampled at random, the event strata more
heavily. ``weight`` is the number of dropbacks a sampled play stands for (stratum size / sampled), so a rate estimated
from the reviewed plays must be the weighted one. The event strata alone (a highlight reel) estimate no rate. The blank
columns are the fields the brief asks a reviewer to fill, visible facts first.
"""

from __future__ import annotations

import argparse
import csv
import random
from collections import defaultdict
from pathlib import Path

# stratum, in the order a play is assigned (first match wins), with its share of the queue
STRATA = (("sack", 0.20), ("qb_hit", 0.20), ("breakup_or_interception", 0.20), ("completion", 0.20), ("other", 0.20))
REVIEW_FIELDS = ("reviewer", "seconds_spent", "rushers_seen", "first_pressure_jersey", "first_pressure_blocker_jersey",
                 "pressure_kind",        # one-on-one loss | stunt | chip | slide | free rusher | qb movement | shared | none | unknown
                 "target_jersey", "primary_defender_jersey", "coverage_role",   # primary | help | exchange | free | uncertain | out of frame
                 "confidence", "notes")
SQL = """select game_id, play_id, week, posteam, defteam, qtr, clock, down, ydstogo, description,
                is_sack, is_qb_hit, is_complete, is_interception, n_pass_defense_credits, has_ftn, n_pass_rushers
         from analytics.fct_pass_play_evidence where game_id = any(%s) order by game_id, play_id"""


def stratum(p: dict) -> str:
    if p["is_sack"]:
        return "sack"
    if p["is_qb_hit"]:
        return "qb_hit"
    if p["is_interception"] or (p["n_pass_defense_credits"] or 0) > 0:
        return "breakup_or_interception"
    if p["is_complete"]:
        return "completion"
    return "other"                              # incompletions with nobody credited, scrambles, throwaways


def allocate(sizes: dict[str, int], n: int) -> dict[str, int]:
    """How many to draw per stratum: the planned share, capped at what the stratum holds, the rest handed to the
    strata that still have plays (largest first), so the queue has ``n`` plays whenever the games have that many."""
    want = {k: min(sizes.get(k, 0), round(n * share)) for k, share in STRATA}
    spare = min(n, sum(sizes.values())) - sum(want.values())
    while spare > 0:
        room = sorted((k for k, _ in STRATA if sizes.get(k, 0) > want[k]), key=lambda k: sizes[k] - want[k], reverse=True)
        if not room:
            break
        for k in room:
            if spare <= 0:
                break
            want[k] += 1
            spare -= 1
    return want


def build(plays: list[dict], n: int = 100, second: int = 20, seed: int = 7) -> list[dict]:
    rng = random.Random(seed)
    by: dict[str, list[dict]] = defaultdict(list)
    for p in plays:
        by[stratum(p)].append(p)
    want = allocate({k: len(v) for k, v in by.items()}, n)
    out: list[dict] = []
    for k, _ in STRATA:
        take = rng.sample(by[k], want[k]) if want[k] else []
        for p in take:
            out.append({**p, "stratum": k, "stratum_size": len(by[k]), "sampled": want[k],
                        "weight": round(len(by[k]) / want[k], 4)})
    rng.shuffle(out)                            # a reviewer should not know the stratum from the order
    twice = set(rng.sample(range(len(out)), min(second, len(out))))
    for i, r in enumerate(out):
        r["queue_no"] = i + 1
        r["second_reviewer"] = i in twice
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("games", nargs=2, help="two nflverse game ids, e.g. 2026_15_KC_DEN")
    ap.add_argument("--n", type=int, default=100)
    ap.add_argument("--second", type=int, default=20)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--out", default="reports/film_pilot")
    a = ap.parse_args()

    from league_lab.db import connect
    with connect() as conn, conn.cursor() as c:
        c.execute(SQL, (list(a.games),))
        cols = [d.name for d in c.description]
        plays = [dict(zip(cols, row, strict=True)) for row in c.fetchall()]
    found = {p["game_id"] for p in plays}
    if found != set(a.games):
        raise SystemExit(f"no dropbacks for: {sorted(set(a.games) - found)}")
    queue = build(plays, a.n, a.second, a.seed)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    head = ["queue_no", "game_id", "play_id", "week", "posteam", "defteam", "qtr", "clock", "down", "ydstogo", "description",
            "second_reviewer", *REVIEW_FIELDS]
    key = ["queue_no", "game_id", "play_id", "stratum", "stratum_size", "sampled", "weight", "has_ftn", "n_pass_rushers"]
    with (out / "queue.csv").open("w", newline="") as f:            # what a reviewer sees: no stratum, no charted facts
        w = csv.DictWriter(f, fieldnames=head, extrasaction="ignore")
        w.writeheader()
        w.writerows(queue)
    with (out / "queue_key.csv").open("w", newline="") as f:        # kept apart until the review is done
        w = csv.DictWriter(f, fieldnames=key, extrasaction="ignore")
        w.writeheader()
        w.writerows(queue)
    sizes = defaultdict(int)
    for p in plays:
        sizes[stratum(p)] += 1
    print(f"{len(plays)} dropbacks in {', '.join(a.games)}; {len(queue)} queued, {sum(r['second_reviewer'] for r in queue)} for a second reviewer")
    for k, _ in STRATA:
        got = sum(1 for r in queue if r["stratum"] == k)
        print(f"  {k:26s} {sizes[k]:4d} in the games, {got:3d} queued")
    print(f"wrote {out / 'queue.csv'} and {out / 'queue_key.csv'}")


if __name__ == "__main__":
    main()
