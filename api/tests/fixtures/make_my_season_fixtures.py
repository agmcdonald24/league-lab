"""MS-1 (My Season): two SYNTHETIC Sleeper leagues for the My Season stories (docs/MY_SEASON.md) — the replay and the
rookie / depth stories — and the web's fixture e2e (web/fixtures/my_season_*.json are recorded from the API on them:
api/tests/test_ms1.py::test_record_e2e_answers).

* **Test Redraft** (9000000000000000031): 10 teams, 1QB, half PPR, K + DEF, four playoff places, 14 regular weeks
  scored (``post_season``). Team Bravo (roster 2) carries a star QB on the bench in two weeks it lost: started, he
  turns both losses into wins and puts the team in the playoffs; either one alone does not. The seed is searched so
  that this holds (``_redraft_ok``) — the generator asserts it.
* **Test Dynasty** (9000000000000000041, previous season 9000000000000000040): 12 teams, Superflex, full PPR, six
  places. A four-round 2026 rookie draft in which Team Lima (roster 12) selects five players — 1.04 and 1.10 through
  trades, its own 1.03 used by roster 4 — and starts them a scripted number of times; two of its TEs start together
  in weeks 6, 7 and 9–14 (one at TE, one at FLEX).

No real league, team or manager appears; the player ids are the fixture directory's (players_nfl.json), whose two TEs
get a birth date here so the depth story can name the older one.

    uv run python tests/fixtures/make_my_season_fixtures.py      (from api/; rewrites the fixture files in place)
"""

from __future__ import annotations

import json
import random
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent / "sleeper"
REDRAFT, DYNASTY, DYNASTY_PREV = "9000000000000000031", "9000000000000000041", "9000000000000000040"
ROOKIE_DRAFT = "9000000000000000042"
WEEKS = 14
NAMES = ["Alpha", "Bravo", "Charlie", "Delta", "Echo", "Foxtrot", "Golf", "Hotel", "India", "Juliet", "Kilo", "Lima"]
MEAN = {"QB": 18.0, "RB": 11.0, "WR": 11.0, "TE": 8.0, "K": 8.0, "DEF": 7.0}
SD = {"QB": 6.0, "RB": 6.0, "WR": 6.0, "TE": 4.5, "K": 3.0, "DEF": 4.5}
STAR_QB, WEAK_QB = "4046", "3257"                    # the fixture directory's ids (names as in players_nfl.json)
OLD_TE, YOUNG_TE = "4217", "8131"
BIRTH = {OLD_TE: ("1993-10-09", 9), YOUNG_TE: ("2000-01-30", 4)}


def _directory() -> dict:
    return json.loads((HERE / "players_nfl.json").read_text())


def _pool(directory: dict, used: set[str]) -> dict[str, list[str]]:
    out: dict[str, list[str]] = defaultdict(list)
    for sid in sorted(directory, key=lambda s: (len(s), s)):
        p = directory[sid]
        if sid in used or not p.get("team"):
            continue
        out[str(p.get("position"))].append(sid)
    return out


def _schedule(teams: int, weeks: int) -> list[list[tuple[int, int]]]:
    """Round robin (circle method), repeated: week → [(roster, roster)]."""
    ids = list(range(1, teams + 1))
    rounds = []
    for _ in range(teams - 1):
        rounds.append([(ids[i], ids[teams - 1 - i]) for i in range(teams // 2)])
        ids = [ids[0], ids[-1], *ids[1:-1]]
    return [rounds[w % len(rounds)] for w in range(weeks)]


def _pts(rng: random.Random, pos: str, scale: float = 1.0) -> float:
    return round(max(-2.0, rng.gauss(MEAN[pos] * scale, SD[pos])), 2)


def _league(lid: str, name: str, *, teams: int, slots: list[str], rec: float, dynasty: bool, playoff_teams: int,
            prev: str | None) -> dict:
    base = json.loads((HERE / "league_9000000000000000001.json").read_text())
    sc = dict(base["scoring_settings"], rec=rec)
    if dynasty:
        sc.update(pass_td=6.0, bonus_rec_yd_100=3.0, bonus_rush_yd_100=3.0)
    st = dict(base["settings"], num_teams=teams, playoff_teams=playoff_teams, playoff_week_start=15, last_scored_leg=WEEKS,
              leg=15, type=2 if dynasty else 0, league_average_match=0, divisions=0, draft_rounds=4 if dynasty else 3)
    return {**base, "league_id": lid, "name": name, "previous_league_id": prev, "roster_positions": slots,
            "scoring_settings": sc, "settings": st, "status": "post_season", "season": "2026", "total_rosters": teams,
            "draft_id": ROOKIE_DRAFT if dynasty and lid == DYNASTY else None}


def _users(lid: str, teams: int) -> list[dict]:
    return [{"user_id": f"91{lid[-2:]}0000000000{r:04d}", "display_name": f"manager_{NAMES[r - 1].lower()}", "is_owner": r == 1,
             "metadata": {"team_name": f"Team {NAMES[r - 1]}"}, "avatar": None, "league_id": lid} for r in range(1, teams + 1)]


def _rosters(lid: str, rosters: dict[int, list[str]], users: list[dict]) -> list[dict]:
    return [{"roster_id": r, "owner_id": users[r - 1]["user_id"], "league_id": lid, "players": ps, "starters": ps[:0],
             "reserve": None, "taxi": None, "settings": {"wins": 0, "losses": 0, "ties": 0, "fpts": 0}}
            for r, ps in sorted(rosters.items())]


def _seat(slots: list[str], chosen: list[tuple[str, str]]) -> list[str]:
    """The starters list in ``roster_positions`` order from [(slot, player)] (each slot label used once, in order)."""
    out, used = [], set()
    for s in [x for x in slots if x not in ("BN", "IR", "TAXI")]:
        pick = next((i for i, (sl, _p) in enumerate(chosen) if sl == s and i not in used), None)
        out.append(chosen[pick][1] if pick is not None else "0")
        if pick is not None:
            used.add(pick)
    return out


def _matchups(sched, lineups: dict[tuple[int, int], dict]) -> dict[int, list[dict]]:
    out: dict[int, list[dict]] = {}
    for w, pairs in enumerate(sched, 1):
        rows = []
        for mid, (a, b) in enumerate(pairs, 1):
            for r in (a, b):
                lu = lineups[(w, r)]
                rows.append({"roster_id": r, "matchup_id": mid, "points": round(sum(lu["starters_points"]), 2),
                             "custom_points": None, **lu})
        out[w] = sorted(rows, key=lambda m: m["roster_id"])
    return out


def _records(weeks: dict[int, list[dict]]) -> dict[int, list[float]]:
    rec: dict[int, list[float]] = defaultdict(lambda: [0, 0, 0.0])
    for ms in weeks.values():
        by = defaultdict(list)
        for m in ms:
            by[m["matchup_id"]].append(m)
        for a, b in by.values():
            for x, y in ((a, b), (b, a)):
                rec[x["roster_id"]][0 if x["points"] > y["points"] else 1] += 1 if x["points"] != y["points"] else 0
                rec[x["roster_id"]][2] += x["points"]
    return rec


def _order(rec) -> list[int]:
    return [r for r, _ in sorted(rec.items(), key=lambda kv: (-kv[1][0], -kv[1][2]))]


# ------------------------------------------------------------------------------------------------ the redraft league
R_SLOTS = ["QB", "RB", "RB", "WR", "WR", "TE", "FLEX", "FLEX", "K", "DEF", "BN", "BN", "BN", "BN", "BN"]
R_SHAPE = ["QB", "QB", "RB", "RB", "RB", "RB", "WR", "WR", "WR", "WR", "WR", "TE", "TE", "K", "DEF"]
ME = 2


def _redraft(seed: int, directory: dict):
    rng = random.Random(seed)
    pool = _pool(directory, {STAR_QB, WEAK_QB})
    rosters: dict[int, list[str]] = {}
    for r in range(1, 11):
        ps = []
        for pos in R_SHAPE:
            ps.append(pool[pos].pop(0))
        rosters[r] = ps
    rosters[ME][0], rosters[ME][1] = STAR_QB, WEAK_QB
    sched = _schedule(10, WEEKS)
    lineups = {}
    for w in range(1, WEEKS + 1):
        for r, ps in rosters.items():
            # Team Bravo's bench (but the star) is thin: the story is the star, not a random bench week
            pts = {sid: _pts(rng, R_SHAPE[i], 1.15 if sid == STAR_QB else 0.45 if r == ME and i in (1, 5, 9, 10, 12) else 1.0)
                   for i, sid in enumerate(ps)}
            chosen = [("QB", ps[0]), ("RB", ps[2]), ("RB", ps[3]), ("WR", ps[6]), ("WR", ps[7]), ("TE", ps[11]),
                      ("FLEX", ps[4]), ("FLEX", ps[8]), ("K", ps[13]), ("DEF", ps[14])]
            st = _seat(R_SLOTS, chosen)
            lineups[(w, r)] = {"starters": st, "starters_points": [pts[s] for s in st], "players": list(ps),
                               "players_points": pts}
    return sched, rosters, lineups, rng


def _bench_star(lineups, w: int, rng: random.Random) -> None:
    """Team Bravo starts the weak QB in week ``w``: he scores little, the star sits with his points."""
    lu = lineups[(w, ME)]
    i = lu["starters"].index(STAR_QB)
    lu["players_points"][STAR_QB] = round(rng.uniform(27.0, 36.0), 2)
    lu["players_points"][WEAK_QB] = round(rng.uniform(3.5, 9.0), 2)
    lu["starters"][i] = WEAK_QB
    lu["starters_points"][i] = lu["players_points"][WEAK_QB]


def _redraft_ok(sched, lineups, rng) -> tuple[int, int] | None:
    weeks = _matchups(sched, lineups)
    rec = _records(weeks)
    order = _order(rec)
    if order.index(ME) > 3 or rec[ME][0] != 9:
        return None
    opp = {w: next(b if a == ME else a for a, b in pairs if ME in (a, b)) for w, pairs in enumerate(sched, 1)}
    wins = [w for w, ms in weeks.items() if next(m for m in ms if m["roster_id"] == ME)["points"]
            > next(m for m in ms if m["roster_id"] == opp[w])["points"]]
    for i, a in enumerate(wins):
        for b in wins[i + 1:]:
            trial = {k: {**v, "starters": list(v["starters"]), "starters_points": list(v["starters_points"]),
                         "players_points": dict(v["players_points"])} for k, v in lineups.items()}
            r2 = random.Random(a * 100 + b)
            _bench_star(trial, a, r2)
            _bench_star(trial, b, r2)
            tw = _matchups(sched, trial)
            tr = _records(tw)
            if tr[ME][0] != 7 or _order(tr).index(ME) != 4:
                continue
            ok = True
            for keep in (a, b):                      # one week restored alone is not enough
                one = {k: v for k, v in trial.items()}
                lu = trial[(keep, ME)]
                back = {**lu, "starters": [STAR_QB if x == WEAK_QB else x for x in lu["starters"]]}
                back["starters_points"] = [back["players_points"][x] for x in back["starters"]]
                one[(keep, ME)] = back
                orr = _records(_matchups(sched, one))
                if _order(orr).index(ME) <= 3:
                    ok = False
            if ok:
                lineups.update(trial)
                return a, b
    return None


# ------------------------------------------------------------------------------------------------ the dynasty league
D_SLOTS = ["QB", "RB", "RB", "WR", "WR", "TE", "FLEX", "SUPER_FLEX"] + ["BN"] * 13
D_SHAPE = ["QB", "QB", "QB", "RB", "RB", "RB", "RB", "WR", "WR", "WR", "WR", "WR", "TE", "TE"]
LIMA = 12
SLOT_TO_ROSTER = {1: 7, 2: 9, 3: LIMA, 4: 4, 5: 11, 6: 1, 7: 5, 8: 2, 9: 10, 10: 6, 11: 8, 12: 3}
# Team Lima's five selections (round, slot) → (position, starts script); 1.04 from roster 4, 1.10 from roster 6
LIMA_PICKS = {(1, 4): "WR", (1, 10): "RB", (2, 3): "WR", (3, 3): "RB", (4, 3): "WR"}
TOGETHER = [6, 7, 9, 10, 11, 12, 13, 14]
ROOKIE_STARTS = {(1, 10): [3, 5, 8, 9, 11, 13], (1, 4): [4, 5], (2, 3): [1, 2, 3]}


def _dynasty(seed: int, directory: dict):
    rng = random.Random(seed)
    pool = _pool(directory, {STAR_QB, WEAK_QB, OLD_TE, YOUNG_TE})
    rosters: dict[int, list[str]] = {}
    for r in range(1, 13):
        rosters[r] = [pool[pos].pop(0) for pos in D_SHAPE]
    rosters[LIMA][12], rosters[LIMA][13] = OLD_TE, YOUNG_TE
    # the rookie draft: 4 rounds, linear; every selection a player nobody rosters yet
    picks, lima_rookies = [], {}
    for rnd in range(1, 5):
        for slot in range(1, 13):
            orig = SLOT_TO_ROSTER[slot]
            by = orig
            if (rnd, slot) in LIMA_PICKS:
                by = LIMA
            elif (rnd, slot) == (1, 3):
                by = 4                              # Team Lima's own 1.03, traded to roster 4
            pos = LIMA_PICKS.get((rnd, slot)) or rng.choice(["RB", "WR", "WR", "QB", "TE"])
            sid = pool[pos].pop(0)
            p = directory[sid]
            picks.append({"draft_id": ROOKIE_DRAFT, "pick_no": (rnd - 1) * 12 + slot, "round": rnd, "draft_slot": slot,
                          "roster_id": by, "picked_by": f"91{DYNASTY[-2:]}0000000000{by:04d}", "player_id": sid,
                          "is_keeper": None, "metadata": {"first_name": p.get("first_name"), "last_name": p.get("last_name"),
                                                          "position": pos, "team": p.get("team"), "player_id": sid}})
            rosters[by].append(sid)
            if by == LIMA:
                lima_rookies[(rnd, slot)] = sid
    sched = _schedule(12, WEEKS)
    lineups = {}
    for w in range(1, WEEKS + 1):
        for r, ps in rosters.items():
            pos_of = {sid: (D_SHAPE[i] if i < len(D_SHAPE) else next(x["metadata"]["position"] for x in picks if x["player_id"] == sid))
                      for i, sid in enumerate(ps)}
            pts = {sid: _pts(rng, pos_of[sid], 0.7 if i >= len(D_SHAPE) else 1.0) for i, sid in enumerate(ps)}
            chosen = [("QB", ps[0]), ("SUPER_FLEX", ps[1]), ("RB", ps[3]), ("RB", ps[4]), ("WR", ps[7]), ("WR", ps[8]),
                      ("TE", ps[12]), ("FLEX", ps[9])]
            if r == LIMA:
                rook = {k: lima_rookies[k] for k in lima_rookies}
                if w in ROOKIE_STARTS[(1, 10)]:
                    chosen[3] = ("RB", rook[(1, 10)])
                    pts[rook[(1, 10)]] = round(rng.uniform(14.0, 26.0), 2)
                flex = ps[9]
                if w in TOGETHER:
                    flex = YOUNG_TE
                elif w in ROOKIE_STARTS[(1, 4)]:
                    flex = rook[(1, 4)]
                elif w in ROOKIE_STARTS[(2, 3)]:
                    flex = rook[(2, 3)]
                chosen[7] = ("FLEX", flex)
            st = _seat(D_SLOTS, chosen)
            lineups[(w, r)] = {"starters": st, "starters_points": [pts[s] for s in st], "players": list(ps),
                               "players_points": pts}
    return sched, rosters, lineups, picks


def _bracket(order: list[int], places: int) -> list[dict]:
    """Round one of a winners bracket by seed (1 v 4, 2 v 3 for four; byes for the top two of six), nothing decided."""
    if places == 4:
        return [{"m": 1, "r": 1, "l": None, "w": None, "t1": order[0], "t2": order[3]},
                {"m": 2, "r": 1, "l": None, "w": None, "t1": order[1], "t2": order[2]},
                {"m": 3, "r": 2, "p": 1, "l": None, "w": None, "t1": None, "t2": None, "t1_from": {"w": 1}, "t2_from": {"w": 2}}]
    return [{"m": 1, "r": 1, "l": None, "w": None, "t1": order[2], "t2": order[5]},
            {"m": 2, "r": 1, "l": None, "w": None, "t1": order[3], "t2": order[4]},
            {"m": 3, "r": 2, "l": None, "w": None, "t1": order[0], "t2": None, "t2_from": {"w": 2}},
            {"m": 4, "r": 2, "l": None, "w": None, "t1": order[1], "t2": None, "t2_from": {"w": 1}}]


def _write(name: str, data) -> None:
    (HERE / name).write_text(json.dumps(data, indent=1, sort_keys=True) + "\n")


def main() -> None:
    directory = _directory()
    for sid, (bd, yx) in BIRTH.items():
        directory[sid] = {**directory[sid], "birth_date": bd, "years_exp": yx}
    (HERE / "players_nfl.json").write_text(json.dumps(directory, indent=0, sort_keys=True) + "\n")

    for seed in range(1, 5000):
        sched, rosters, lineups, rng = _redraft(seed, directory)
        hit = _redraft_ok(sched, lineups, rng)
        if hit:
            break
    else:
        raise SystemExit("no seed gives Team Bravo its two-week story")
    lg = _league(REDRAFT, "Test Redraft", teams=10, slots=R_SLOTS, rec=0.5, dynasty=False, playoff_teams=4, prev=None)
    users = _users(REDRAFT, 10)
    weeks = _matchups(sched, lineups)
    _write(f"league_{REDRAFT}.json", lg)
    _write(f"users_{REDRAFT}.json", users)
    _write(f"rosters_{REDRAFT}.json", _rosters(REDRAFT, rosters, users))
    for w, ms in weeks.items():
        _write(f"matchups_{REDRAFT}_{w}.json", ms)
    _write(f"winners_bracket_{REDRAFT}.json", _bracket(_order(_records(weeks)), 4))
    print(f"redraft: seed {seed}, Team Bravo benched the star in weeks {hit}")

    for dseed in range(1, 5000):                 # Team Lima makes the playoffs without a bye (seed 3–6)
        sched, rosters, lineups, picks = _dynasty(dseed, directory)
        if 2 <= _order(_records(_matchups(sched, lineups))).index(LIMA) <= 5:
            break
    else:
        raise SystemExit("no seed puts Team Lima in the playoffs")
    lg = _league(DYNASTY, "Test Dynasty", teams=12, slots=D_SLOTS, rec=1.0, dynasty=True, playoff_teams=6, prev=DYNASTY_PREV)
    prev = {**_league(DYNASTY_PREV, "Test Dynasty", teams=12, slots=D_SLOTS, rec=1.0, dynasty=True, playoff_teams=6, prev=None),
            "season": "2025", "status": "complete"}
    users = _users(DYNASTY, 12)
    weeks = _matchups(sched, lineups)
    _write(f"league_{DYNASTY}.json", lg)
    _write(f"league_{DYNASTY_PREV}.json", prev)
    _write(f"users_{DYNASTY}.json", users)
    _write(f"rosters_{DYNASTY}.json", _rosters(DYNASTY, rosters, users))
    for w, ms in weeks.items():
        _write(f"matchups_{DYNASTY}_{w}.json", ms)
    _write(f"drafts_{DYNASTY}.json", [{"draft_id": ROOKIE_DRAFT, "league_id": DYNASTY, "season": "2026", "type": "linear",
                                       "status": "complete", "sport": "nfl",
                                       "settings": {"rounds": 4, "teams": 12, "slots_super_flex": 1},
                                       "slot_to_roster_id": {str(k): v for k, v in SLOT_TO_ROSTER.items()},
                                       "draft_order": None, "metadata": {"scoring_type": "dynasty_2qb"}}])
    _write(f"draft_picks_{ROOKIE_DRAFT}.json", picks)
    order = _order(_records(weeks))
    _write(f"winners_bracket_{DYNASTY}.json", _bracket(order, 6))
    print(f"dynasty: seed {dseed}, final order {order}")


if __name__ == "__main__":
    main()
