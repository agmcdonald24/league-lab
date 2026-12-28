"""MX-4: the film pilot's review queue is a probability sample (scripts/film_pilot_queue.py). No database."""

from __future__ import annotations

import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("film_pilot_queue", Path(__file__).resolve().parents[1] / "scripts" / "film_pilot_queue.py")
Q = importlib.util.module_from_spec(spec)
spec.loader.exec_module(Q)


def _plays(n_sack=9, n_hit=14, n_pd=11, n_comp=90, n_other=46):
    out, i = [], 0
    for kind, n in (("sack", n_sack), ("hit", n_hit), ("pd", n_pd), ("comp", n_comp), ("other", n_other)):
        for _ in range(n):
            i += 1
            out.append({"game_id": "g1" if i % 2 else "g2", "play_id": i, "is_sack": kind == "sack", "is_qb_hit": kind in ("sack", "hit"),
                        "is_complete": kind == "comp", "is_interception": False, "n_pass_defense_credits": 1 if kind == "pd" else 0})
    return out


def test_a_sack_that_is_also_a_hit_is_one_stratum():
    assert Q.stratum({"is_sack": True, "is_qb_hit": True, "is_complete": False, "is_interception": False, "n_pass_defense_credits": 0}) == "sack"


def test_the_queue_is_100_plays_and_its_weights_rebuild_the_games():
    plays = _plays()
    q = Q.build(plays, n=100, second=20, seed=7)
    assert len(q) == 100 and len({(r["game_id"], r["play_id"]) for r in q}) == 100
    assert sum(r["second_reviewer"] for r in q) == 20
    assert round(sum(r["weight"] for r in q)) == len(plays)          # every dropback is stood for exactly once
    sacks = [r for r in q if r["stratum"] == "sack"]
    assert len(sacks) == 9 and all(r["weight"] == 1 for r in sacks)   # a small stratum is taken whole
    assert any(r["stratum"] == "other" for r in q)                   # random non-events are in


def test_the_same_seed_gives_the_same_queue():
    plays = _plays()
    a, b = Q.build(plays, seed=3), Q.build(plays, seed=3)
    assert [(r["play_id"], r["second_reviewer"]) for r in a] == [(r["play_id"], r["second_reviewer"]) for r in b]
    assert [r["play_id"] for r in a] != [r["play_id"] for r in Q.build(plays, seed=4)]


def test_two_short_games_queue_what_there_is():
    q = Q.build(_plays(2, 2, 2, 10, 4), n=100)
    assert len(q) == 20 and all(r["weight"] == 1 for r in q)
