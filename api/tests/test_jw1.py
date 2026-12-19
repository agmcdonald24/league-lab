"""JW-1: a decision card never seats a receiver at RB2.

Andrew's dynasty roster, week 15 (2026-12-19): My Week's card for RB2 named Harrison Wallace III (a WR) as the other
player. Legally he comes in at FLEX after the FLEX running back slides into RB2; the card now says so: its chip reads
"RB2 · FLEX" and it carries the slide in words. No database: a hand-built roster through the real solver and cards.
"""

from __future__ import annotations

import pandas as pd
from league_lab import lineup as lu

from league_lab_api import myweek as M
from league_lab_api.applib import cards

SLOTS = ["QB", "RB", "RB", "WR", "WR", "TE", "FLEX", "BN", "BN", "BN"]
NAMES = {"qb": "Bo Nix", "rb1": "Ollie Gordon II", "rb2": "Jonah Coleman", "rb3": "Raheim Sanders",
         "wr1": "Amon-Ra St. Brown", "wr2": "Pat Bryant", "te": "George Kittle", "hw": "Harrison Wallace III",
         "rb4": "Seth McGowan"}


def _roster() -> list[lu.Player]:
    v = {"qb": 18.0, "rb1": 12.0, "rb2": 9.0, "rb3": 8.9, "wr1": 16.0, "wr2": 10.0, "te": 11.0, "hw": 8.8, "rb4": 3.0}
    pos = {"qb": "QB", "wr1": "WR", "wr2": "WR", "te": "TE", "hw": "WR"}
    return [lu.Player(id=k, position=pos.get(k, "RB"), value=x, value_source="proj_points") for k, x in v.items()]


def _frame(lineup: lu.Lineup) -> pd.DataFrame:
    out = []
    for s in lineup.starts:
        p = s.player
        out.append({"role": "starter", "slot": s.slot.label, "slot_type": s.slot.type, "slot_order": s.slot.order,
                    "bench_rank": None, "gsis_id": p.id, "sleeper_player_id": p.id, "player_name": NAMES[p.id],
                    "position": p.position, "value": p.value, "value_source": "proj_points", "margin": s.margin,
                    "is_locked": False, "is_empty_slot": False, "kicked_off": False})
    for i, p in enumerate(lineup.bench, 1):
        out.append({"role": "bench", "slot": None, "slot_type": None, "slot_order": None, "bench_rank": i,
                    "gsis_id": p.id, "sleeper_player_id": p.id, "player_name": NAMES[p.id], "position": p.position,
                    "value": p.value, "value_source": "proj_points", "margin": None, "is_locked": False,
                    "is_empty_slot": False, "kicked_off": False})
    df = pd.DataFrame(out)
    for c in ("report_status", "reason", "opponent", "opp_rank", "team"):
        df[c] = None
    df["is_weakest_slot"] = False
    df["locked_now"] = False
    return df


def test_a_receiver_who_enters_at_flex_is_never_shown_at_rb2():
    rows = _frame(lu.solve(_roster(), SLOTS))
    dec = cards.decisions(rows, n=10)
    rb = dec[dec["sleeper_player_id"] == "rb2"]
    rb = rb.iloc[0] if not rb.empty else dec[dec["sleeper_player_id"] == "rb3"].iloc[0]
    seat = M._alt_seat(rb)
    assert rb["alt_name"] == "Harrison Wallace III"
    assert seat["alt_slot"] == "FLEX" and seat["alt_slot_label"] == "FLEX"
    assert "fills the open FLEX" in seat["chain_words"] and "moves from FLEX to RB" in seat["chain_words"]


def test_a_direct_swap_keeps_the_cards_own_slot():
    seat = M._alt_seat({"slot": "RB2", "alt_name": "Raheim Sanders", "chain": [
        {"kind": "enters", "player_id": "rb3", "position": "RB", "from_slot": None, "to_slot": "RB2"}]})
    assert seat == {"alt_slot": "RB2", "alt_slot_label": None, "chain_words": None}
    # the fallback path (no solver chain): the mover's slot is where the other player goes
    seat = M._alt_seat({"slot": "RB2", "alt_name": "Harrison Wallace III", "mover_name": "Raheim Sanders",
                        "mover_slot": "FLEX", "chain": None, "chain_words": None})
    assert seat["alt_slot"] == "FLEX" and seat["chain_words"] == ("Raheim Sanders moves to RB2; "
                                                                 "Harrison Wallace III comes in at FLEX")
