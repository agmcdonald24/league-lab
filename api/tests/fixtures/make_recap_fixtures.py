"""The Recap screen's two SYNTHETIC leagues, one per format — a full regular season each, with who started and what
every rostered player scored, which the trimmed house fixtures do not carry (their matchups have no ``starters`` and
no ``players_points``). The recap's rules are tested on these (api/tests/test_recap_formats.py), and the web's fixture
e2e replays the API's answers on them (web/fixtures/recap_<league>.json).

* ``9000000000000000101`` **Recap Redraft League** — 10 teams, one quarterback, half PPR, a 14-round snake draft, 14
  scored weeks; trades hold players only.
* ``9000000000000000201`` **Recap Dynasty League** — 12 teams, superflex, full PPR; a three-season chain (2024
  ``…221``: a 20-round startup; 2025 ``…211`` and 2026: four-round rookie drafts); roster 12 changed hands before 2026;
  trades carry future and exercised picks, two firsts from different original rosters in one deal, a pick for a pick,
  a pick traded twice, an exercised pick whose player started (and one whose player was moved again), a pick whose
  earlier history is in the season before (read) and one whose history is in no transaction (unread).

Nothing here is a real league: the names come from the fixture directory (players_nfl.json) by position, the points
from a seeded generator, the stories below from a script so that the rules' verdicts are known in advance.

    uv run python tests/fixtures/make_recap_fixtures.py      (from api/; rewrites the fixture files in place)
"""

from __future__ import annotations

import json
import os
import random
from pathlib import Path

HERE = Path(__file__).resolve().parent / "sleeper"
REDRAFT, DYNASTY = "9000000000000000101", "9000000000000000201"
DYN_2025, DYN_2024 = "9000000000000000211", "9000000000000000221"
WEEKS = 14
BASE = {"QB": 19.0, "RB": 13.0, "WR": 12.5, "TE": 9.0, "K": 8.0, "DEF": 7.5}


def _dump(name: str, obj) -> None:
    (HERE / name).write_text(json.dumps(obj, separators=(",", ":")) + "\n")


def _pools() -> dict[str, list[str]]:
    d = json.loads((HERE / "players_nfl.json").read_text())
    out: dict[str, list[str]] = {p: [] for p in BASE}
    for sid, p in d.items():
        pos = "DEF" if sid.isalpha() else str(p.get("position") or "")
        if pos in out and (p.get("full_name") or pos == "DEF"):
            out[pos].append(sid)
    for pos in out:
        out[pos].sort(key=lambda s: (len(s), s))
    return out


def _directory() -> dict:
    return json.loads((HERE / "players_nfl.json").read_text())


def _meta(directory: dict, sid: str, *, years_exp: int | None = None) -> dict:
    """A pick's metadata. ``years_exp`` is written as at the pick (0: a rookie) only where the script knows it — the
    rookie drafts' picks; elsewhere the key is absent, as in the trimmed house fixtures."""
    p = directory.get(sid) or {}
    pos = "DEF" if sid.isalpha() else p.get("position")
    out = {"first_name": p.get("first_name") or sid, "last_name": p.get("last_name") or "", "position": pos,
           "team": p.get("team") or (sid if sid.isalpha() else ""), "player_id": sid, "sport": "nfl"}
    if years_exp is not None:
        out["years_exp"] = str(years_exp)
    return out


def _priced() -> tuple[dict[str, float], dict[str, int | None]]:
    """Sleeper id → the fixture value file's superflex value (the players the dynasty league's hits are drawn from),
    and Sleeper id → the file's ``draft_year`` (the NFL class the shared draft classification reads by id)."""
    import sys
    sys.path.insert(0, str(HERE.parents[3] / "src"))
    from league_lab import dynasty_values as DV
    os.environ[DV.CSV_ENV] = str(HERE.with_name("ff") / "values.csv")
    DV.reset()
    t = DV.table()
    out, year = {}, {}
    for sid in _directory():
        p = t.for_sleeper(sid)
        if p is not None and p.value("sf") is not None:
            out[sid] = float(p.value("sf"))
            year[sid] = p.draft_year
    return out, year


class Season:
    """Rosters week by week: the transactions of leg w apply before week w's games; a lineup is set by each player's
    expected rate (not by what he then scores, so a bench can outscore a starter); the team's points are its
    starters' points."""

    def __init__(self, league_id: str, slots: list[str], rosters: dict[int, list[str]], rate: dict[str, float], pos: dict[str, str], seed: int):
        self.lid, self.slots, self.rosters, self.rate, self.pos = league_id, slots, {r: list(p) for r, p in rosters.items()}, dict(rate), pos
        self.rng = random.Random(seed)
        self.tx: list[dict] = []
        self.rate_from: dict[tuple[str, int], float] = {}      # (player, week) → his rate from that week on
        self.sit: set[tuple[int, str, int]] = set()            # (roster, player, week): benched whatever his rate
        self.n = 0

    def _tid(self) -> str:
        self.n += 1
        return f"{self.lid[:-4]}{9000 + self.n}"

    def add(self, leg: int, rid: int, sid: str, *, drop: str | None = None, bid: int | None = None) -> None:
        self.tx.append({"transaction_id": self._tid(), "type": "waiver" if bid is not None else "free_agent", "status": "complete", "leg": leg,
                        "roster_ids": [rid], "adds": {sid: rid}, "drops": {drop: rid} if drop else None, "draft_picks": [],
                        "settings": {"waiver_bid": bid} if bid is not None else None, "created": 1790000000000 + leg * 604800000 + self.n})

    def trade(self, leg: int, moves: dict[str, tuple[int, int]], picks: list[dict] | None = None, rosters: list[int] | None = None) -> None:
        """``moves``: player → (from roster, to roster)."""
        ids = rosters or sorted({r for pair in moves.values() for r in pair})
        self.tx.append({"transaction_id": self._tid(), "type": "trade", "status": "complete", "leg": leg, "roster_ids": ids,
                        "adds": {sid: to for sid, (_f, to) in moves.items()} or None, "drops": {sid: fr for sid, (fr, _t) in moves.items()} or None,
                        "draft_picks": picks or [], "settings": None, "created": 1790000000000 + leg * 604800000 + self.n})

    def _apply(self, week: int) -> None:
        for t in self.tx:
            if t["leg"] != week:
                continue
            for sid, rid in (t.get("drops") or {}).items():
                if sid in self.rosters[rid]:
                    self.rosters[rid].remove(sid)
            for sid, rid in (t.get("adds") or {}).items():
                self.rosters[rid].append(sid)

    def _lineup(self, rid: int, week: int) -> list[str]:
        left = sorted((s for s in self.rosters[rid] if (rid, s, week) not in self.sit), key=lambda s: (-self._rate(s, week), s))
        out = []
        for slot in self.slots:
            if slot == "BN":
                continue
            ok = {"FLEX": ("RB", "WR", "TE"), "SUPER_FLEX": ("QB", "RB", "WR", "TE")}.get(slot, (slot,))
            pick = next((s for s in left if self.pos[s] in ok), None)
            if pick:
                left.remove(pick)
                out.append(pick)
            else:
                out.append("0")
        return out

    def _rate(self, sid: str, week: int) -> float:
        r = self.rate.get(sid, 3.0)
        for (s, w), v in sorted(self.rate_from.items(), key=lambda x: x[0][1]):
            if s == sid and week >= w:
                r = v
        return r

    def play(self, pairs: list[list[tuple[int, int]]]) -> None:
        self.records: dict[int, tuple[int, int, float]] = {}
        for week in range(1, WEEKS + 1):
            self._apply(week)
            ms = []
            mid = {}
            for i, (a, b) in enumerate(pairs[(week - 1) % len(pairs)], 1):
                mid[a] = mid[b] = i
            for rid in sorted(self.rosters):
                pp = {s: round(max(0.0, self._rate(s, week) * self.rng.uniform(0.45, 1.55)), 2) for s in self.rosters[rid]}
                starters = self._lineup(rid, week)
                pts = round(sum(pp[s] for s in starters if s != "0"), 2)
                ms.append({"custom_points": None, "matchup_id": mid[rid], "players": list(self.rosters[rid]), "points": pts, "roster_id": rid,
                           "starters": starters, "starters_points": [pp.get(s, 0.0) for s in starters], "players_points": pp})
            _dump(f"matchups_{self.lid}_{week}.json", ms)
            # the season's record, as Sleeper keeps it on the roster
            score = {m["roster_id"]: m["points"] for m in ms}
            for x, y in pairs[(week - 1) % len(pairs)]:
                for me, them in ((x, y), (y, x)):
                    w, lo, pf = self.records.get(me, (0, 0, 0.0))
                    self.records[me] = (w + (score[me] > score[them]), lo + (score[me] < score[them]), round(pf + score[me], 2))
        for leg in range(1, WEEKS + 2):
            rows = [t for t in self.tx if t["leg"] == leg]
            if rows:
                _dump(f"transactions_{self.lid}_{leg}.json", rows)


def _round_robin(n: int) -> list[list[tuple[int, int]]]:
    teams = list(range(1, n + 1))
    out = []
    for _ in range(n - 1):
        out.append([(teams[i], teams[n - 1 - i]) for i in range(n // 2)])
        teams = [teams[0]] + [teams[-1]] + teams[1:-1]
    return out


def _league(lid: str, name: str, season: int, ltype: int, teams: int, slots: list[str], prev: str | None, *, scored: int, rec: float,
            winner: int | None = None) -> dict:
    src = json.loads((HERE / "league_9000000000000000001.json").read_text())
    lg = {**src, "league_id": lid, "name": name, "season": str(season), "previous_league_id": prev, "total_rosters": teams, "roster_positions": slots,
          "status": "in_season" if scored else "complete"}
    lg["settings"] = {**(src.get("settings") or {}), "type": ltype, "num_teams": teams, "last_scored_leg": scored, "leg": scored + 1 if scored else 0,
                      "playoff_week_start": 15}
    lg["scoring_settings"] = {**(src.get("scoring_settings") or {}), "rec": rec}
    lg["metadata"] = {**(src.get("metadata") or {}), **({"latest_league_winner_roster_id": str(winner)} if winner else {})}
    return lg


def _users(prefix: str, names: dict[int, tuple[str, str]]) -> list[dict]:
    return [{"user_id": f"{prefix}{i:02d}", "display_name": disp, "metadata": {"team_name": team}} for i, (disp, team) in names.items()]


def _rosters(lid: str, prefix: str, players: dict[int, list[str]], owner: dict[int, int] | None = None, records: dict[int, tuple[int, int, float]] | None = None) -> list[dict]:
    out = []
    for rid, ps in sorted(players.items()):
        w, lo, pf = (records or {}).get(rid, (0, 0, 0.0))
        out.append({"co_owners": None, "league_id": lid, "owner_id": f"{prefix}{(owner or {}).get(rid, rid):02d}", "players": list(ps), "reserve": [],
                    "roster_id": rid, "settings": {"wins": w, "losses": lo, "ties": 0, "fpts": int(pf), "fpts_decimal": int(round((pf % 1) * 100))},
                    "starters": [], "taxi": []})
    return out


def _snake(teams: int, rounds: int) -> list[tuple[int, int, int]]:
    """(pick_no, round, slot)"""
    out = []
    for r in range(1, rounds + 1):
        order = range(1, teams + 1) if r % 2 else range(teams, 0, -1)
        for i, slot in enumerate(order, 1):
            out.append(((r - 1) * teams + i, r, slot))
    return out


def _draft(did: str, lid: str, season: int, teams: int, rounds: int, prefix: str) -> dict:
    return {"draft_id": did, "league_id": lid, "season": str(season), "sport": "nfl", "type": "snake", "status": "complete",
            "start_time": 1756572000000, "settings": {"rounds": rounds, "teams": teams, "pick_timer": 90},
            "draft_order": {f"{prefix}{i:02d}": i for i in range(1, teams + 1)}, "metadata": {"scoring_type": "ppr", "name": f"{season} draft"}}


# ------------------------------------------------------------------------------------------------ the redraft league
REDRAFT_NAMES = {1: ("ada", "Blue Tent"), 2: ("ben", "Wire Hawks"), 3: ("cam", "Run First"), 4: ("dee", "Scrote Patrol"), 5: ("eli", "Victory Lap"),
                 6: ("fay", "Good Game"), 7: ("gus", "Silverbacks With A Very Long Team Name Indeed"), 8: ("hal", "Daddy Issues"),
                 9: ("ivy", "Nostradamus"), 10: ("jon", "Lock In")}
REDRAFT_SLOTS = ["QB", "RB", "RB", "WR", "WR", "TE", "FLEX", "K", "DEF"] + ["BN"] * 5
REDRAFT_ROUNDS = ["RB", "WR", "RB", "WR", "QB", "TE", "WR", "RB", "WR", "RB", "WR", "QB", "K", "DEF"]


def redraft() -> None:
    lid, did, prefix = REDRAFT, "9000000000000000102", "91000000000001"
    pools, directory = _pools(), _directory()
    rng = random.Random(101)
    take = {p: list(v) for p, v in pools.items()}
    rosters: dict[int, list[str]] = {r: [] for r in range(1, 11)}
    rate: dict[str, float] = {}
    pos = {s: p for p, v in pools.items() for s in v}
    picks = []
    for pick_no, rnd, slot in _snake(10, len(REDRAFT_ROUNDS)):
        p = REDRAFT_ROUNDS[rnd - 1]
        sid = take[p].pop(0)
        rosters[slot].append(sid)
        rate[sid] = BASE[p] * max(0.35, 1.3 - 0.07 * rnd) * rng.uniform(0.9, 1.1)
        picks.append({"draft_id": did, "pick_no": pick_no, "round": rnd, "draft_slot": slot, "roster_id": slot, "picked_by": f"{prefix}{slot:02d}",
                      "player_id": sid, "is_keeper": None, "metadata": _meta(directory, sid)})
    s = Season(lid, REDRAFT_SLOTS, rosters, rate, pos, seed=7)
    by = {(p["roster_id"], p["round"]): p["player_id"] for p in picks}
    # the scripted stories
    steal = by[(3, 11)]                        # a round-11 receiver who becomes a weekly starter for the team that drafted him
    s.rate[steal] = 21.0
    bust = by[(6, 1)]                          # a first-round back who is done after week 2
    s.rate_from[(bust, 3)] = 0.0
    star = by[(10, 1)]                         # Lock In's first-round back: its MVP; sat in week 6 (and scored on the bench)
    s.rate[star] = 23.0
    s.sit.add((10, star, 6))
    dropped = by[(1, 9)]                       # drafted by Blue Tent, dropped in week 3, added by Good Game and started there
    s.rate_from[(dropped, 4)] = 18.0
    free = {p: [x for x in take[p]] for p in take}
    gem = free["RB"].pop(0)                    # the pickup of the season: Scrote Patrol adds him in week 3 for 31 of FAAB
    s.rate[gem] = 19.5
    s.add(3, 4, gem, drop=by[(4, 10)], bid=31)
    s.add(3, 1, free["WR"].pop(0), drop=dropped)
    s.add(4, 6, dropped, drop=by[(6, 12)], bid=12)
    # the most active team: Wire Hawks churns its bench every week; almost none of the adds ever starts
    last = by[(2, 11)]
    for week in range(1, 15):
        for _ in range(2 if week % 3 else 3):
            new = free["WR" if week % 2 else "RB"].pop(0)
            s.rate[new] = 2.5
            s.add(week, 2, new, drop=last, bid=1 if week % 2 else None)
            last = new
    spot = free["TE"].pop(0)                   # ... except a tight end who starts from week 8 on
    s.rate[spot] = 11.5
    s.add(8, 2, spot, drop=by[(2, 6)])
    for rid in (5, 7, 8, 9):                   # a few quiet adds
        new = free["WR"].pop(0)
        s.rate[new] = 4.0
        s.add(5 + rid % 3, rid, new, drop=by[(rid, 9)], bid=3)
    # trades (players only): week 2 a quarterback swap; week 9 a two-for-one where one piece never starts for its
    # new team (a real zero in the lineup, points on the bench); week 15 a deal with no week scored since
    s.trade(2, {by[(1, 5)]: (1, 5), by[(5, 5)]: (5, 1)})
    s.rate[by[(5, 5)]] = 24.0
    s.trade(9, {by[(2, 2)]: (2, 8), by[(8, 3)]: (8, 2), by[(8, 11)]: (8, 2)})
    s.rate[by[(8, 11)]] = 1.0
    s.trade(15, {by[(9, 4)]: (9, 6), by[(6, 4)]: (6, 9)})
    s.play(_round_robin(10))
    _dump(f"league_{lid}.json", _league(lid, "Recap Redraft League", 2026, 0, 10, REDRAFT_SLOTS, None, scored=WEEKS, rec=0.5))
    _dump(f"users_{lid}.json", _users(prefix, REDRAFT_NAMES))
    _dump(f"rosters_{lid}.json", _rosters(lid, prefix, s.rosters, records=s.records))
    _dump(f"drafts_{lid}.json", [_draft(did, lid, 2026, 10, len(REDRAFT_ROUNDS), prefix)])
    _dump(f"draft_picks_{did}.json", picks)


# ------------------------------------------------------------------------------------------------ the dynasty league
DYNASTY_NAMES = {1: ("ann", "Pitts Stop"), 2: ("bob", "Hakuna"), 3: ("cal", "Kuch Crew"), 4: ("dot", "Mason Jar"), 5: ("eve", "Repeat 72"),
                 6: ("fox", "Consent Form"), 7: ("gil", "Chillen"), 8: ("hue", "Taco Corp"), 9: ("ike", "Griddy"), 10: ("joy", "Ward Rings"),
                 11: ("kim", "Moon Love"), 12: ("lee", "Shake N Bake"), 13: ("old", "Left Town")}
DYNASTY_SLOTS = ["QB", "RB", "RB", "WR", "WR", "TE", "FLEX", "SUPER_FLEX"] + ["BN"] * 16
STARTUP_ROUNDS = ["QB", "RB", "WR", "WR", "RB", "QB", "TE", "WR", "RB", "WR", "RB", "WR", "QB", "TE", "WR", "RB", "WR", "RB", "WR", "TE"]


def dynasty() -> None:
    lid, prefix = DYNASTY, "91000000000002"
    pools, directory, (priced, draft_year) = _pools(), _directory(), _priced()
    rng = random.Random(202)
    pos = {s: p for p, v in pools.items() for s in v}
    # the rookie classes are drawn first. A rookie draft's picks are players OF THAT CLASS: every player the value
    # file prices with that draft_year (the hits are among them — the shared draft classification reads the class by
    # id from the same file), filled to 48 with players the file does not list (the market dropped them), whose pick
    # metadata says years_exp 0 as at the pick. No priced player of another class is in a rookie draft. The startup
    # takes the rest (its picks carry no years_exp: the priced veterans classify it).
    skill = [s for p in ("QB", "RB", "WR", "TE") for s in pools[p]]
    rng.shuffle(skill)
    without = [s for s in skill if s not in priced]
    classes = {}
    for i, season in enumerate((2025, 2026)):
        own = sorted((s for s in skill if s in priced and draft_year.get(s) == season), key=lambda s: -priced[s])[:36]
        assert len(own) >= 12, f"the value file prices only {len(own)} players of {season}: no 12 hits"
        classes[season] = own + without[i * 40:i * 40 + 48 - len(own)]
        assert len(classes[season]) == 48
    used = set(classes[2025]) | set(classes[2026])
    take = {p: [s for s in pools[p] if s not in used] for p in ("QB", "RB", "WR", "TE")}
    rosters: dict[int, list[str]] = {r: [] for r in range(1, 13)}
    rate: dict[str, float] = {}
    startup = []
    for pick_no, rnd, slot in _snake(12, len(STARTUP_ROUNDS)):
        p = STARTUP_ROUNDS[rnd - 1]
        sid = take[p].pop(0)
        rosters[slot].append(sid)
        rate[sid] = BASE[p] * max(0.3, 1.3 - 0.05 * rnd) * rng.uniform(0.9, 1.1)
        startup.append({"draft_id": "9000000000000000222", "pick_no": pick_no, "round": rnd, "draft_slot": slot, "roster_id": slot,
                        "picked_by": f"{prefix}{13 if slot == 12 else slot:02d}", "player_id": sid, "is_keeper": None, "metadata": _meta(directory, sid)})
    # the rookie drafts: four rounds, a fixed order 1..12 each round (worst team first is not modelled). Roster 12 was
    # managed by "old" through 2025 and by "lee" from 2026. In 2026 roster 12 holds two extra firsts (the picks that
    # were rosters 11's and 7's: the trade below) and rosters 11 and 7 have none; roster 1 holds roster 8's first.
    rookie_picks: dict[int, list[dict]] = {}
    moved_2026 = {(1, 11): 12, (1, 7): 12, (1, 8): 1}             # (round, original roster) → the roster that made the pick
    for season, did in ((2025, "9000000000000000212"), (2026, "9000000000000000202")):
        order = sorted(classes[season], key=lambda s: (-priced.get(s, 0.0), s))
        rng2 = random.Random(season)
        # the draft is roughly, not exactly, in today's value order: a few late picks became hits and a few firsts did not
        keyed = sorted(order, key=lambda s: order.index(s) + rng2.uniform(-9, 9))
        rows = []
        for pick_no, (rnd, slot) in enumerate(((r, s) for r in range(1, 5) for s in range(1, 13)), 1):
            sid = keyed[pick_no - 1]
            rid = moved_2026.get((rnd, slot), slot) if season == 2026 else slot
            owner = 13 if (rid == 12 and season == 2025) else rid
            rosters[rid].append(sid)
            rate[sid] = BASE[pos[sid]] * rng.uniform(0.3, 0.9)
            rows.append({"draft_id": did, "pick_no": pick_no, "round": rnd, "draft_slot": slot, "roster_id": rid, "picked_by": f"{prefix}{owner:02d}",
                         "player_id": sid, "is_keeper": None, "metadata": _meta(directory, sid, years_exp=0)})
        rookie_picks[season] = rows
    s = Season(lid, DYNASTY_SLOTS, rosters, rate, pos, seed=11)
    r = s.rosters
    pk = lambda season, rnd, orig, prev, owner: {"season": str(season), "round": rnd, "roster_id": orig, "previous_owner_id": prev,   # noqa: E731
                                                 "owner_id": owner, "league_id": None}
    valued = lambda rid: [x for x in r[rid] if x in priced]        # noqa: E731
    unvalued = lambda rid: [x for x in r[rid] if x not in priced]  # noqa: E731
    # T1 (off-season, leg 1): Taco Corp gets a quarterback and a 2027 third; Shake N Bake gets a player and two 2026
    #     firsts that began with rosters 11 and 7 — exercised since: what they became is not linked here
    s.trade(1, {r[12][0]: (12, 8), r[8][15]: (8, 12)},
            [pk(2026, 1, 11, 8, 12), pk(2026, 1, 7, 8, 12), pk(2027, 3, 12, 12, 8)])
    # T2 (leg 1): a pick for a pick, no player on either side
    s.trade(1, {}, [pk(2026, 1, 8, 8, 1), pk(2027, 2, 1, 1, 8)], rosters=[1, 8])
    # T3 (leg 5): players only, every one priced; the same side leads on points and on value
    a, b = valued(2)[0], sorted(valued(5), key=lambda x: priced[x])[0]
    s.rate[a], s.rate[b] = 24.0, 5.0
    s.trade(5, {a: (2, 5), b: (5, 2)})
    # T4 (leg 7): players only, one of them not listed by the value file — unpriced, so the deal stays open
    s.trade(7, {valued(4)[1]: (4, 6), unvalued(6)[0]: (6, 4)})
    # T5 (leg 9): players only, both priced, a split: the cheap veteran scores, the dear prospect sits
    hi, lo = sorted(valued(9), key=lambda x: -priced[x])[0], sorted(valued(10), key=lambda x: priced[x])[0]
    s.rate[hi], s.rate[lo] = 1.0, 22.0
    s.trade(9, {hi: (9, 10), lo: (10, 9)})
    # T6 (leg 13): a player for a future third — the pick has scored nothing and that is not a 0–0. The third began
    #     with roster 9 and came to roster 3 in a deal nobody recorded here: its history stays partly unread
    s.trade(13, {r[12][3]: (12, 3)}, [pk(2027, 3, 9, 3, 12)])
    # the pick chains' stories (pick_inventory): what the 2026 firsts of T1 and T2 became, and a pick traded twice
    sel = {p["draft_slot"]: p["player_id"] for p in rookie_picks[2026] if p["round"] == 1}
    s.rate[sel[11]] = 22.0                      # Moon Love's first, exercised by Shake N Bake: its player starts every week
    s.rate[sel[8]] = 18.0                       # Taco Corp's first, exercised by Pitts Stop: starts there, then is moved
    # T8 (leg 6): Pitts Stop trades that selection to Kuch Crew, where he goes on starting — two periods of ownership
    s.trade(6, {sel[8]: (1, 3), valued(3)[2]: (3, 1)})
    # T7 (leg 10): Taco Corp passes on the 2027 second it got from Pitts Stop in T2 — one pick, traded twice
    s.trade(10, {[x for x in r[4] if x != valued(4)[1]][5]: (4, 8)}, [pk(2027, 2, 1, 8, 4)])
    # waivers: Repeat 72 is the most active; Griddy's one claim starts every week from week 4
    fa = [x for p in ("RB", "WR", "TE", "QB") for x in take[p][:30]]
    for week in range(1, 13):
        new = fa.pop(0)
        s.rate[new] = 2.0
        s.add(week, 5, new, bid=week % 4)
    gem = fa.pop(0)
    s.rate[gem] = 20.0
    s.add(4, 9, gem, bid=40)
    s.add(6, 12, fa.pop(0))
    s.play(_round_robin(12))
    # the chain: 2024 (startup) ← 2025 ← 2026; no weeks kept for the old seasons (Sleeper still serves their records)
    rec24 = {i: (rng.randint(3, 11), 0, round(rng.uniform(1300, 2100), 2)) for i in range(1, 13)}
    rec25 = {i: (rng.randint(3, 11), 0, round(rng.uniform(1300, 2100), 2)) for i in range(1, 13)}
    for d in (rec24, rec25):
        for i, (w, _l, pf) in d.items():
            d[i] = (w, 14 - w, pf)
    names_now = {i: v for i, v in DYNASTY_NAMES.items() if i != 13}
    names_old = {**{i: v for i, v in DYNASTY_NAMES.items() if i != 12}}
    _dump(f"league_{lid}.json", _league(lid, "Recap Dynasty League", 2026, 2, 12, DYNASTY_SLOTS, DYN_2025, scored=WEEKS, rec=1.0, winner=6))
    _dump(f"users_{lid}.json", _users(prefix, names_now))
    _dump(f"rosters_{lid}.json", _rosters(lid, prefix, s.rosters, records=s.records))
    _dump(f"drafts_{lid}.json", [{**_draft("9000000000000000202", lid, 2026, 12, 4, prefix), "type": "linear"}])
    _dump("draft_picks_9000000000000000202.json", rookie_picks[2026])
    # the picks away from home, as the league and the 2026 draft list them (Sleeper's traded-pick rows; the league's
    # rows are written with the season already drafted too — whether the live call keeps those is not established)
    drafted = [pk(2026, 1, 11, 8, 12), pk(2026, 1, 7, 8, 12), pk(2026, 1, 8, 8, 1)]
    _dump(f"traded_picks_{lid}.json", drafted + [pk(2027, 3, 12, 12, 8), pk(2027, 2, 1, 8, 4), pk(2027, 3, 9, 3, 12)])
    _dump("draft_traded_picks_9000000000000000202.json", drafted)
    # the season before: Moon Love's 2026 first went to Taco Corp in a 2025 deal that Sleeper still serves; how Taco
    # Corp came by Chillen's 2026 first (roster 7) is in no transaction here — that chain stays partial
    _dump(f"transactions_{DYN_2025}_9.json", [{
        "transaction_id": f"{DYN_2025[:-4]}8001", "type": "trade", "status": "complete", "leg": 9, "roster_ids": [8, 11], "adds": None, "drops": None,
        "draft_picks": [pk(2026, 1, 11, 11, 8)], "settings": None, "created": 1760000000000}])
    for old_lid, season, prev, did, picks, rec, winner in ((DYN_2025, 2025, DYN_2024, "9000000000000000212", rookie_picks[2025], rec25, 2),
                                                           (DYN_2024, 2024, None, "9000000000000000222", startup, rec24, None)):
        _dump(f"league_{old_lid}.json", _league(old_lid, "Recap Dynasty League", season, 2, 12, DYNASTY_SLOTS, prev, scored=0, rec=1.0, winner=winner))
        _dump(f"users_{old_lid}.json", _users(prefix, names_old))
        _dump(f"rosters_{old_lid}.json", _rosters(old_lid, prefix, {i: [] for i in range(1, 13)}, owner={12: 13}, records=rec))
        rounds = 20 if season == 2024 else 4
        _dump(f"drafts_{old_lid}.json", [{**_draft(did, old_lid, season, 12, rounds, prefix), "type": "snake" if season == 2024 else "linear"}])
        _dump(f"draft_picks_{did}.json", picks)


if __name__ == "__main__":
    redraft()
    dynasty()
    print("recap fixtures written to", HERE)
