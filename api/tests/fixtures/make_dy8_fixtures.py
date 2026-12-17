"""The Test Dynasty league — a SYNTHETIC three-season dynasty chain for the shared draft classification
(league_lab.draft_class) and the pick inventory (league_lab.pick_inventory): api/tests/test_dy8.py and the web's
fixture e2e (web/fixtures/draft-intel_9000000000000000031.json and dynasty_9000000000000000031*.json are recorded
from the API's answers on it).

NONE OF THIS IS A REAL LEAGUE, AND THE TRADED-PICK PAYLOADS WERE NEVER SEEN LIVE: Sleeper's host was not reachable
where this was written. ``traded_picks_<league>.json``, ``draft_traded_picks_<draft>.json`` and ``draft_<draft>.json``
are shaped after Sleeper's documentation (https://docs.sleeper.com/#drafts — "Get traded picks", "Get a specific
draft"); the trades' ``draft_picks`` rows follow the recorded transactions of the real dynasty league already in
this directory (transactions_1321941740235550720_1.json), which is the one traded-pick shape seen on real data.

Six teams, superflex, three rookie rounds a year. The chain (newest first):

    9000000000000000031  2026  in season   one rookie draft (…032), held; two scored weeks and four trades
    9000000000000000041  2025  complete    one rookie draft (…042), held
    9000000000000000051  2024  complete    A MIXED FIRST YEAR: a 10-round startup of veterans (…052) and, three
                                           weeks later, a 3-round rookie draft (…053)

Every pick's ``metadata.years_exp`` is written as at the pick: "0" for a rookie, 3–9 for a veteran. A rookie draft of
season S takes the players the value fixture (ff/values.csv) says the NFL drafted in S first (then players it does not
list), so the classification's lookup by id and the picks' own ``years_exp`` agree; the startup takes veterans.

The pick trades (roster ids; ``roster_id`` on a row is the ORIGINAL owner):

    2025 round 1, roster 3's   → roster 1   (exercised: roster 1 picks twice in round 1, roster 3 not at all)
    2026 round 1, roster 5's   → roster 2   (exercised)
    2026 round 2, roster 2's   → roster 4 → roster 6   (traded twice, then exercised by roster 6)
    2027 round 1, roster 3's   → roster 1 ┐ two firsts in ONE trade (week 3): told apart by the team they came from
    2027 round 1, roster 4's   → roster 1 ┘
    2027 round 2, roster 6's   → roster 2 (week 2) → roster 5 (week 5)   (traded twice, unspent)
    2028 round 1, roster 1's   → roster 3   (week 6)
    2027 round 3, roster 5's   → roster 6   (a deal made before this season: the row is there, no trade to read —
                                             the "missing history" case)

    uv run python tests/fixtures/make_dy8_fixtures.py      (from api/; rewrites the fixture files in place)
"""

from __future__ import annotations

import csv
import json
import random
from pathlib import Path

HERE = Path(__file__).resolve().parent / "sleeper"
HEAD, PREV, OLD = "9000000000000000031", "9000000000000000041", "9000000000000000051"
SEASONS = {HEAD: 2026, PREV: 2025, OLD: 2024}
CHAIN = {HEAD: PREV, PREV: OLD, OLD: None}
ROOKIE = {HEAD: "9000000000000000032", PREV: "9000000000000000042", OLD: "9000000000000000053"}
STARTUP = "9000000000000000052"
TEAMS, ROOKIE_ROUNDS, STARTUP_ROUNDS = 6, 3, 10
USERS = {i: f"92000000000000000{i:02d}" for i in range(1, TEAMS + 1)}
TEAM_NAMES = {1: "Aces", 2: "Badgers", 3: "Comets", 4: "Dynamo", 5: "Eagles", 6: "Falcons"}
REAL_DYNASTY = "1321941740235550720"        # its scoring and (trimmed) lineup are borrowed: a superflex full-PPR league
SLOTS = ["QB", "RB", "RB", "WR", "WR", "TE", "FLEX", "SUPER_FLEX"] + ["BN"] * 8
# the rookie draft's order by slot (slot → roster id), a different one each year (linear: the same every round)
ORDER = {OLD: {1: 6, 2: 5, 3: 4, 4: 3, 5: 2, 6: 1}, PREV: {1: 4, 2: 6, 3: 2, 4: 5, 5: 1, 6: 3},
         HEAD: {1: 3, 2: 1, 3: 5, 4: 6, 5: 4, 6: 2}}
# (season, round, original roster) → the roster that made the pick
EXERCISED_BY = {(2025, 1, 3): 1, (2026, 1, 5): 2, (2026, 2, 2): 6}
TRADED_ROWS = [                                                   # /league/<HEAD>/traded_picks
    {"season": "2026", "round": 1, "roster_id": 5, "previous_owner_id": 5, "owner_id": 2},
    {"season": "2026", "round": 2, "roster_id": 2, "previous_owner_id": 4, "owner_id": 6},
    {"season": "2027", "round": 1, "roster_id": 3, "previous_owner_id": 3, "owner_id": 1},
    {"season": "2027", "round": 1, "roster_id": 4, "previous_owner_id": 4, "owner_id": 1},
    {"season": "2027", "round": 2, "roster_id": 6, "previous_owner_id": 2, "owner_id": 5},
    {"season": "2028", "round": 1, "roster_id": 1, "previous_owner_id": 1, "owner_id": 3},
    {"season": "2027", "round": 3, "roster_id": 5, "previous_owner_id": 5, "owner_id": 6},
]
T0 = 1_788_000_000_000                                            # September 2026, in ms
WEEKS = 2                                                         # the newest season's scored weeks (matchups below)
PAIRS = {1: [(1, 2), (3, 4), (5, 6)], 2: [(1, 3), (2, 5), (4, 6)]}


def _dp(season: int, rnd: int, orig: int, prev: int, owner: int) -> dict:
    return {"league_id": None, "season": str(season), "round": rnd, "roster_id": orig, "previous_owner_id": prev, "owner_id": owner}


def _trade(tid: str, leg: int, rosters: list[int], picks: list[dict], moves: dict[str, tuple[int, int]] | None = None) -> dict:
    """``moves``: player id → (from roster, to roster)."""
    when = T0 + leg * 7 * 86_400_000
    moves = moves or {}
    return {"transaction_id": tid, "type": "trade", "status": "complete", "leg": leg, "created": when - 3_600_000,
            "status_updated": when, "roster_ids": rosters, "consenter_ids": rosters, "creator": USERS[rosters[0]],
            "adds": {p: to for p, (_frm, to) in moves.items()} or None,
            "drops": {p: frm for p, (frm, _to) in moves.items()} or None,
            "draft_picks": picks, "waiver_budget": [], "settings": None, "metadata": None}


def _pools() -> tuple[dict[int, list[dict]], list[dict], list[dict]]:
    """(the players the value fixture gives an NFL draft year, by that year; the veterans it lists; everyone else) —
    a rookie draft of season S takes the class of S first, so the fixture agrees with the lookup the API passes to the
    classification (``draft_intel.rookie_season_lookup``: DynastyProcess's ``draft_year`` by id) and the recap has real
    values to grade; the startup takes veterans only."""
    d = json.loads((HERE / "players_nfl.json").read_text())
    ff = HERE.with_name("ff")
    sleeper_of = {r["fantasypros_id"]: r["sleeper_id"] for r in csv.DictReader((ff / "db_playerids.csv").open())}
    year_of: dict[str, int] = {}
    for r in csv.DictReader((ff / "values.csv").open()):
        sid = sleeper_of.get(r.get("fp_id") or "")
        if r["pos"] != "PICK" and sid and (r.get("draft_year") or "").isdigit():
            year_of[sid] = int(r["draft_year"])
    ok = [p for p in sorted(d.values(), key=lambda p: (p.get("last_name") or "", p["player_id"]))
          if p.get("team") and p.get("position") in ("QB", "RB", "WR", "TE") and p.get("first_name") and p.get("last_name")]
    classes: dict[int, list[dict]] = {}
    for p in ok:
        if year_of.get(p["player_id"], 0) >= min(SEASONS.values()):
            classes.setdefault(year_of[p["player_id"]], []).append(p)
    veterans = [p for p in ok if 0 < year_of.get(p["player_id"], 0) < min(SEASONS.values())]
    others = [p for p in ok if p["player_id"] not in year_of]
    return classes, veterans, others


def _league(lid: str) -> dict:
    real = json.loads((HERE / f"league_{REAL_DYNASTY}.json").read_text())
    settings = dict(real["settings"])
    settings.update({"num_teams": TEAMS, "draft_rounds": ROOKIE_ROUNDS, "type": 2, "last_scored_leg": WEEKS if lid == HEAD else 0, "leg": 6 if lid == HEAD else 18,
                     "playoff_teams": 4})
    return {"league_id": lid, "name": "Test Dynasty", "season": str(SEASONS[lid]), "season_type": "regular", "sport": "nfl",
            "status": "in_season" if lid == HEAD else "complete", "total_rosters": TEAMS, "previous_league_id": CHAIN[lid],
            "draft_id": ROOKIE[lid], "settings": settings, "scoring_settings": real["scoring_settings"], "roster_positions": SLOTS}


def _draft(lid: str, did: str, rounds: int, dtype: str, order: dict[int, int], start: int, name: str, *, full: bool) -> dict:
    d = {"draft_id": did, "league_id": lid, "season": str(SEASONS[lid]), "sport": "nfl", "type": dtype, "status": "complete",
         "start_time": start, "settings": {"rounds": rounds, "teams": TEAMS, "pick_timer": 3600},
         "draft_order": {USERS[rid]: slot for slot, rid in order.items()},
         "metadata": {"scoring_type": "dynasty_2qb", "name": name}}
    if full:                                   # the single-draft call adds the order by roster
        d["slot_to_roster_id"] = {str(slot): rid for slot, rid in order.items()}
    return d


def _picks(did: str, season: int, rounds: int, dtype: str, order: dict[int, int], take, *, rookie: bool) -> list[dict]:
    out: list[dict] = []
    n = 0
    for rnd in range(1, rounds + 1):
        slots = list(range(1, TEAMS + 1))
        if dtype == "snake" and rnd % 2 == 0:
            slots.reverse()
        for slot in slots:
            n += 1
            orig = order[slot]
            owner = EXERCISED_BY.get((season, rnd, orig), orig) if rookie else orig
            p = take()
            out.append({"draft_id": did, "pick_no": n, "round": rnd, "draft_slot": slot, "roster_id": owner,
                        "picked_by": USERS[owner], "player_id": p["player_id"], "is_keeper": None,
                        "metadata": {"first_name": p["first_name"], "last_name": p["last_name"], "position": p["position"],
                                     "team": p["team"], "player_id": p["player_id"], "sport": "nfl", "status": "Active",
                                     "years_exp": "0" if rookie else str(3 + (n * 7) % 7), "injury_status": "",
                                     "number": "1", "news_updated": "0"}})
    return out


def main() -> None:
    classes, veterans, others = _pools()
    rng = random.Random(8)
    others = rng.sample(others, len(others))
    veterans = rng.sample(veterans, len(veterans))

    def taker(first: list[dict]):
        """The next player of ``first`` (best-known first), then one nobody's lookup knows."""
        queue = list(first)

        def take() -> dict:
            return queue.pop(0) if queue else others.pop(0)
        return take

    def write(name: str, data) -> None:
        (HERE / name).write_text(json.dumps(data, indent=1) + "\n")

    owned: dict[int, list[str]] = {rid: [] for rid in range(1, TEAMS + 1)}
    for lid in (OLD, PREV, HEAD):                                   # oldest first: the rosters accumulate
        season = SEASONS[lid]
        events: list[tuple[str, int, str, dict[int, int], int, str, bool]] = []
        start = 1_693_500_000_000 + (season - 2023) * 31_536_000_000
        if lid == OLD:
            events.append((STARTUP, STARTUP_ROUNDS, "snake", {s: s for s in range(1, TEAMS + 1)}, start, "Test Dynasty", False))
            events.append((ROOKIE[lid], ROOKIE_ROUNDS, "linear", ORDER[lid], start + 21 * 86_400_000, "Test Dynasty", True))
        else:
            events.append((ROOKIE[lid], ROOKIE_ROUNDS, "linear", ORDER[lid], start, "Test Dynasty", True))
        listed = []
        for did, rounds, dtype, order, when, name, rookie in events:
            take = taker(rng.sample(classes.get(season, []), len(classes.get(season, []))) if rookie else veterans)
            picks = _picks(did, season, rounds, dtype, order, take, rookie=rookie)
            for p in picks:
                owned[p["roster_id"]].append(p["player_id"])
            write(f"draft_picks_{did}.json", picks)
            write(f"draft_{did}.json", _draft(lid, did, rounds, dtype, order, when, name, full=True))
            write(f"draft_traded_picks_{did}.json",
                  [{"season": str(s), "round": r, "roster_id": o, "previous_owner_id": 4 if (s, r, o) == (2026, 2, 2) else o, "owner_id": to}
                   for (s, r, o), to in EXERCISED_BY.items() if s == season and rookie])
            listed.append(_draft(lid, did, rounds, dtype, order, when, name, full=False))
        write(f"drafts_{lid}.json", listed)
        write(f"traded_picks_{lid}.json", TRADED_ROWS if lid == HEAD else
              [{"season": str(sn), "round": r, "roster_id": o, "previous_owner_id": o, "owner_id": to}
               for (sn, r, o), to in EXERCISED_BY.items() if sn == season])
        if lid == HEAD:                # two scored weeks: before the trades below (weeks 2–6): every rostered player a made-up score, the top 8 "started"
            for wk in range(1, WEEKS + 1):
                rows = []
                for mid, pair in enumerate(PAIRS[wk], 1):
                    for rid in pair:
                        pts = {pid: round(4 + ((int(pid) * 7 + wk * 13 + rid) % 190) / 10, 2) for pid in owned[rid]}
                        top = sorted(pts, key=lambda q: -pts[q])[:8]
                        rows.append({"matchup_id": mid, "roster_id": rid, "points": round(sum(pts[q] for q in top), 2),
                                     "custom_points": None, "players": list(owned[rid]), "starters": top, "players_points": pts})
                write(f"matchups_{HEAD}_{wk}.json", rows)
        moves3 = {owned[1][0]: (1, 3), owned[1][1]: (1, 4)}
        moves6 = {owned[3][1]: (3, 1)}
        if lid == HEAD:                                             # this season's trades, then the rosters after them
            trades = {
                2: [_trade("9300000000000000002", 2, [6, 2], [_dp(2027, 2, 6, 6, 2)])],
                3: [_trade("9300000000000000003", 3, [1, 3, 4], [_dp(2027, 1, 3, 3, 1), _dp(2027, 1, 4, 4, 1)], moves3)],
                5: [_trade("9300000000000000005", 5, [2, 5], [_dp(2027, 2, 6, 2, 5)])],
                6: [_trade("9300000000000000006", 6, [1, 3], [_dp(2028, 1, 1, 1, 3)], moves6)],
            }
            for leg, ts in trades.items():
                write(f"transactions_{HEAD}_{leg}.json", ts)
            for pid, (frm, to) in {**moves3, **moves6}.items():
                owned[frm].remove(pid)
                owned[to].append(pid)
        write(f"league_{lid}.json", _league(lid))
        write(f"users_{lid}.json", [{"user_id": USERS[i], "display_name": f"Owner {i}", "is_owner": i == 1, "league_id": lid,
                                      "metadata": {"team_name": TEAM_NAMES[i]}} for i in range(1, TEAMS + 1)])
        write(f"rosters_{lid}.json", [{"roster_id": i, "owner_id": USERS[i], "league_id": lid, "co_owners": None,
                                        "players": list(owned[i]), "starters": [], "reserve": [], "taxi": [],
                                        "settings": {"wins": 0, "losses": 0, "fpts": 0, "fpts_decimal": 0}}
                                       for i in range(1, TEAMS + 1)])
    print(f"Test Dynasty: {sum(len(v) for v in owned.values())} rostered players over {TEAMS} teams; "
          f"{len(TRADED_ROWS)} traded-pick rows on the newest season; 4 trades")


if __name__ == "__main__":
    main()
