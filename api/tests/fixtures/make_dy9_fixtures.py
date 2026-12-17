"""Two SYNTHETIC pre-draft league-seasons for "between my picks" (league_lab.manager_scout.between_view;
api/tests/test_dy9_scout.py): the next season of the two synthetic chains already here, each with a draft that has
not been held and whose order is set — the case the in-season leagues cannot show (their next draft has no object).

    9000000000000000061  2027  pre_draft  Test Dynasty, after …031: a 3-round linear rookie draft (…062) with an order,
                                          and the 2027+ traded picks of …031 — roster 1 holds three firsts (its own,
                                          roster 3's and roster 4's: two of them back to back), roster 5 holds
                                          roster 6's second, roster 6 holds roster 5's third
    9000000000000000071  2027  pre_draft  Test League (redraft), after …001: a 15-round snake (…072) with an order;
                                          the rosters are empty, as a redraft league's are before its draft

NONE OF THIS IS A REAL LEAGUE. The shapes follow the files beside them (see make_dy8_fixtures.py's note on which of
those were ever seen live: the draft object's ``slot_to_roster_id`` and the traded-pick rows were not).

    uv run python tests/fixtures/make_dy9_fixtures.py      (from api/; rewrites the fixture files in place)
"""

from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent / "sleeper"
DYN_PREV, DYN, DYN_DRAFT = "9000000000000000031", "9000000000000000061", "9000000000000000062"
RED_PREV, RED, RED_DRAFT = "9000000000000000001", "9000000000000000071", "9000000000000000072"
DYN_ORDER = {1: 2, 2: 6, 3: 1, 4: 3, 5: 5, 6: 4}                 # slot → roster id (linear: the same every round)
START = 1_803_900_000_000                                         # the spring of 2027, in ms


def _read(name: str):
    return json.loads((HERE / name).read_text())


def _write(name: str, data) -> None:
    (HERE / name).write_text(json.dumps(data, indent=1) + "\n")


def _next_season(prev: str, lid: str, did: str, *, empty_rosters: bool) -> tuple[dict, list[dict], list[dict]]:
    league = _read(f"league_{prev}.json")
    league.update(league_id=lid, season="2027", status="pre_draft", previous_league_id=prev, draft_id=did)
    league["settings"] = {**league["settings"], "leg": 0, "last_scored_leg": 0}
    rosters = _read(f"rosters_{prev}.json")
    for r in rosters:
        r["league_id"] = lid
        if empty_rosters:
            r.update(players=[], starters=[], reserve=[], taxi=[])
    users = _read(f"users_{prev}.json")
    _write(f"league_{lid}.json", league)
    _write(f"rosters_{lid}.json", rosters)
    _write(f"users_{lid}.json", users)
    return league, rosters, users


def _draft(lid: str, did: str, dtype: str, rounds: int, order: dict[int, int], rosters: list[dict], *, full: bool) -> dict:
    owner = {int(r["roster_id"]): str(r["owner_id"]) for r in rosters}
    d = {"draft_id": did, "league_id": lid, "season": "2027", "sport": "nfl", "type": dtype, "status": "pre_draft",
         "start_time": START, "settings": {"rounds": rounds, "teams": len(order), "pick_timer": 3600},
         "draft_order": {owner[rid]: slot for slot, rid in order.items()}, "metadata": {"name": "2027 draft"}}
    if full:                                   # the single-draft call adds the order by roster
        d["slot_to_roster_id"] = {str(slot): rid for slot, rid in order.items()}
    return d


def main() -> None:
    _lg, rosters, _users = _next_season(DYN_PREV, DYN, DYN_DRAFT, empty_rosters=False)
    _write(f"drafts_{DYN}.json", [_draft(DYN, DYN_DRAFT, "linear", 3, DYN_ORDER, rosters, full=False)])
    _write(f"draft_{DYN_DRAFT}.json", _draft(DYN, DYN_DRAFT, "linear", 3, DYN_ORDER, rosters, full=True))
    _write(f"traded_picks_{DYN}.json", [t for t in _read(f"traded_picks_{DYN_PREV}.json") if int(t["season"]) >= 2027])
    _lg, rosters, _users = _next_season(RED_PREV, RED, RED_DRAFT, empty_rosters=True)
    order = {slot: int(r["roster_id"]) for slot, r in enumerate(sorted(rosters, key=lambda r: -int(r["roster_id"])), 1)}   # 10 … 1
    _write(f"drafts_{RED}.json", [_draft(RED, RED_DRAFT, "snake", 15, order, rosters, full=False)])
    _write(f"draft_{RED_DRAFT}.json", _draft(RED, RED_DRAFT, "snake", 15, order, rosters, full=True))


if __name__ == "__main__":
    main()
