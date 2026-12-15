"""DY-1 (Iteration 39): the Test League's draft history — three seasons of SYNTHETIC drafts for the draft intelligence
tests and the web's fixture e2e (web/fixtures/draft-intel_9000000000000000001.json is recorded from the API's answer on
them: api/tests/test_dy1.py::test_record_e2e_answer).

The Test League (9000000000000000001, 2026) gets a chain: 2025 is 9000000000000000011, 2024 is 9000000000000000021.
Each season: the league object (a copy of 2026's with the ids and season changed), its users and rosters (the same ten
owners, except 2024's roster 10, held by a manager who left), one 15-round snake draft and its 150 picks. Every
manager's picks follow a script (below) so the rules' verdicts are known in advance; the player names come from the
fixture directory (players_nfl.json), by position, so the screen reads like a draft — none of it is a real draft.

    uv run python tests/fixtures/make_dy1_fixtures.py      (from api/; rewrites the fixture files in place)
"""

from __future__ import annotations

import json
import random
from pathlib import Path

HERE = Path(__file__).resolve().parent / "sleeper"
HEAD, PREV, OLD = "9000000000000000001", "9000000000000000011", "9000000000000000021"
DRAFTS = {HEAD: "9000000000000000002", PREV: "9000000000000000012", OLD: "9000000000000000022"}
SEASONS = {HEAD: 2026, PREV: 2025, OLD: 2024}
CHAIN = {HEAD: PREV, PREV: OLD, OLD: None}
TEAMS, ROUNDS = 10, 15
LEFT_OWNER = "9100000000000000020"          # held roster 10 in 2024, gone since

# the script per manager: the position of each round's pick (15 rounds). Designed verdicts (draft_intel.archetype):
#   1 RB-oriented (opens RB-RB, 12 of 15 early picks RB; QB in R8)         6 Late TE (RB / WR balanced early; QB R6; TE R11+)
#   2 Early elite QB (QB in R2 every year)                                  7 RB/WR depth (8 RB / 7 WR early; QB R7, TE R8)
#   3 Early elite TE (TE in R3 every year; QB R6)                           8 Flexible (varies by year)
#   4 WR-oriented (12 of 15 early picks WR; QB R9)                          9 Early elite TE + the same TE three years
#   5 Late-round QB (QB in R10 / R11 / R12; TE R7–8)                       10 Late-round QB (QB R11); a different owner in 2024
SCRIPTS: dict[int, dict[int, list[str]]] = {
    1: {y: ["RB", "RB", "WR", "RB", "RB", "WR", "TE", "QB", "WR", "RB", "WR", "TE", "QB", "K", "DEF"] for y in (2024, 2025, 2026)},
    2: {y: ["RB", "QB", "WR", "WR", "RB", "TE", "RB", "WR", "WR", "RB", "TE", "QB", "RB", "K", "DEF"] for y in (2024, 2025, 2026)},
    3: {y: ["WR", "RB", "TE", "RB", "WR", "QB", "WR", "RB", "WR", "RB", "TE", "QB", "WR", "K", "DEF"] for y in (2024, 2025, 2026)},
    4: {y: ["WR", "WR", "RB", "WR", "WR", "RB", "TE", "RB", "QB", "WR", "RB", "TE", "QB", "K", "DEF"] for y in (2024, 2025, 2026)},
    5: {2024: ["RB", "WR", "RB", "WR", "RB", "WR", "RB", "TE", "WR", "QB", "RB", "TE", "QB", "K", "DEF"],
        2025: ["WR", "RB", "RB", "WR", "WR", "RB", "TE", "RB", "WR", "RB", "QB", "TE", "QB", "K", "DEF"],
        2026: ["RB", "WR", "WR", "RB", "RB", "WR", "RB", "TE", "WR", "RB", "WR", "QB", "QB", "K", "DEF"]},
    6: {2024: ["WR", "RB", "WR", "RB", "WR", "QB", "RB", "WR", "RB", "WR", "TE", "QB", "RB", "K", "DEF"],
        2025: ["RB", "WR", "RB", "WR", "RB", "QB", "WR", "RB", "WR", "RB", "TE", "QB", "WR", "K", "DEF"],
        2026: ["WR", "RB", "WR", "RB", "RB", "QB", "WR", "RB", "WR", "RB", "WR", "QB", "TE", "K", "DEF"]},
    7: {2024: ["RB", "WR", "RB", "WR", "RB", "WR", "QB", "TE", "WR", "RB", "WR", "QB", "TE", "K", "DEF"],
        2025: ["WR", "RB", "WR", "RB", "WR", "RB", "QB", "TE", "WR", "RB", "WR", "QB", "TE", "K", "DEF"],
        2026: ["RB", "WR", "RB", "WR", "RB", "WR", "QB", "TE", "WR", "RB", "WR", "QB", "TE", "K", "DEF"]},
    8: {2024: ["WR", "RB", "QB", "RB", "WR", "TE", "WR", "RB", "WR", "RB", "TE", "QB", "RB", "K", "DEF"],
        2025: ["RB", "WR", "WR", "RB", "TE", "RB", "WR", "WR", "QB", "RB", "WR", "QB", "TE", "K", "DEF"],
        2026: ["RB", "TE", "WR", "RB", "WR", "RB", "WR", "QB", "WR", "RB", "WR", "QB", "TE", "K", "DEF"]},
    9: {y: ["RB", "WR", "TE", "RB", "WR", "QB", "RB", "WR", "WR", "RB", "TE", "QB", "RB", "K", "DEF"] for y in (2024, 2025, 2026)},
    10: {2024: ["WR", "RB", "WR", "RB", "WR", "RB", "WR", "TE", "RB", "WR", "QB", "TE", "QB", "K", "DEF"],
         2025: ["RB", "WR", "RB", "WR", "RB", "WR", "RB", "TE", "WR", "RB", "QB", "TE", "QB", "K", "DEF"],
         2026: ["WR", "RB", "WR", "RB", "WR", "RB", "WR", "TE", "RB", "WR", "QB", "TE", "QB", "K", "DEF"]},
}
REPEAT_TE_SLOT = 9          # manager 9's round-3 tight end is the same player every season


def _pools() -> dict[str, list[dict]]:
    d = json.loads((HERE / "players_nfl.json").read_text())
    pools: dict[str, list[dict]] = {}
    for p in sorted(d.values(), key=lambda p: (p.get("position") or "", p.get("last_name") or "", p["player_id"])):
        if p.get("team") and p.get("position") in ("QB", "RB", "WR", "TE", "K", "DEF") and p.get("first_name") and p.get("last_name"):
            pools.setdefault(p["position"], []).append(p)
    return pools


def _league(base: dict, lid: str) -> dict:
    lg = dict(base)
    lg.update({"league_id": lid, "season": str(SEASONS[lid]), "previous_league_id": CHAIN[lid], "draft_id": DRAFTS[lid],
               "status": "complete" if lid != HEAD else base.get("status", "in_season")})
    return lg


_ROSTERS = json.loads((HERE / f"rosters_{HEAD}.json").read_text())


def _owners(lid: str) -> dict[int, str]:
    out = {int(r["roster_id"]): str(r["owner_id"]) for r in _ROSTERS}
    if lid == OLD:
        out[10] = LEFT_OWNER
    return out


def _draft(lid: str) -> dict:
    return {"draft_id": DRAFTS[lid], "league_id": lid, "season": str(SEASONS[lid]), "sport": "nfl", "type": "snake",
            "status": "complete", "start_time": 1693500000000 + (SEASONS[lid] - 2024) * 31536000000,
            "settings": {"rounds": ROUNDS, "teams": TEAMS, "pick_timer": 90, "slots_qb": 1, "slots_rb": 2, "slots_wr": 2,
                         "slots_te": 1, "slots_flex": 1, "slots_k": 1, "slots_def": 1, "slots_bn": 6},
            "draft_order": {uid: slot for slot, uid in _owners(lid).items()},
            "metadata": {"scoring_type": "half_ppr", "name": f"{SEASONS[lid]} draft"}}


def _picks(lid: str, pools: dict[str, list[dict]]) -> list[dict]:
    season, owners = SEASONS[lid], _owners(lid)
    used: set[str] = set()
    cursor = {pos: 0 for pos in pools}
    repeat_te = pools["TE"][0]                    # the one player manager 9 takes every year
    rng = random.Random(season)                   # a different board each season: only the scripted repeat repeats
    pools = {pos: rng.sample(ps, len(ps)) for pos, ps in pools.items()}
    used.add(repeat_te["player_id"])

    def take(pos: str) -> dict:
        pool = pools[pos]
        while pool[cursor[pos] % len(pool)]["player_id"] in used:
            cursor[pos] += 1
        p = pool[cursor[pos] % len(pool)]
        cursor[pos] += 1
        used.add(p["player_id"])
        return p

    picks: list[dict] = []
    pick_no = 0
    for rnd in range(1, ROUNDS + 1):
        order = list(range(1, TEAMS + 1)) if rnd % 2 == 1 else list(range(TEAMS, 0, -1))
        for slot in order:
            pick_no += 1
            pos = SCRIPTS[slot][season][rnd - 1]
            p = repeat_te if (slot == REPEAT_TE_SLOT and rnd == 3) else take(pos)
            picks.append({"draft_id": DRAFTS[lid], "pick_no": pick_no, "round": rnd, "draft_slot": slot, "roster_id": slot,
                          "picked_by": owners[slot], "player_id": p["player_id"], "is_keeper": None,
                          "metadata": {"first_name": p["first_name"], "last_name": p["last_name"], "position": p["position"],
                                       "team": p["team"], "player_id": p["player_id"], "sport": "nfl", "status": "Active",
                                       "years_exp": "3", "injury_status": "", "number": "1", "news_updated": "0"}})
    return picks


def main() -> None:
    pools = _pools()
    base = json.loads((HERE / f"league_{HEAD}.json").read_text())
    users = json.loads((HERE / f"users_{HEAD}.json").read_text())
    rosters = json.loads((HERE / f"rosters_{HEAD}.json").read_text())
    base["previous_league_id"] = PREV
    (HERE / f"league_{HEAD}.json").write_text(json.dumps(base, indent=1) + "\n")
    for lid in (HEAD, PREV, OLD):
        if lid != HEAD:
            lg = _league(base, lid)
            (HERE / f"league_{lid}.json").write_text(json.dumps(lg, indent=1) + "\n")
            us = [dict(u, league_id=lid) for u in users]
            rs = [dict(r, league_id=lid) for r in rosters]
            if lid == OLD:
                us = [u for u in us if u["user_id"] != "9100000000000000010"]
                us.append({"display_name": "Old Manager", "is_owner": False, "league_id": lid,
                           "metadata": {"team_name": "Gone Fishing"}, "user_id": LEFT_OWNER})
                for r in rs:
                    if r["roster_id"] == 10:
                        r["owner_id"] = LEFT_OWNER
            (HERE / f"users_{lid}.json").write_text(json.dumps(us, indent=1) + "\n")
            (HERE / f"rosters_{lid}.json").write_text(json.dumps(rs, indent=1) + "\n")
        (HERE / f"drafts_{lid}.json").write_text(json.dumps([_draft(lid)], indent=1) + "\n")
        (HERE / f"draft_picks_{DRAFTS[lid]}.json").write_text(json.dumps(_picks(lid, pools), separators=(",", ":")) + "\n")
    print("wrote the Test League's three drafts")


if __name__ == "__main__":
    main()
