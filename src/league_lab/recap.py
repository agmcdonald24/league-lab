"""DY-2 (Iteration 39) — the season recap, built on demand from Sleeper's shapes (docs/DYNASTY.md § 5).

Pure functions: nothing here reads the network or a database. ``build`` takes the league, its rosters and users,
the scored weeks (``{week: [matchup, ...]}``), the season's transactions, Sleeper's player directory, the league's
chain (``draft_intel.fetch_chain`` records, newest first) with any prior seasons' weeks, and an optional dynasty
value lookup, and returns the sections the Recap screen draws — each one a plain dict with its own ``basis`` and
``available`` so that a thing the data cannot support is said, never shown as 0 (AGENTS.md rule 5):

* **standings** — the regular season (weeks before ``playoff_week_start``; a bye has no ``matchup_id``): wins,
  losses, points for and against, the all-play record and luck (wins − games × all-play rate: the League screen's rule).
* **chaos** — the highest and lowest weeks, the closest game, the biggest blowout, the luckiest and unluckiest, the
  steadiest and the wildest (standard deviation of weekly points).
* **waivers** — claims and free-agent adds per team (activity), FAAB spent, the biggest bid, and what the pickups
  returned: a pickup's starts and the points that counted in the lineup of the roster that added him, from the add's
  week on (needs ``starters``; else his points while rostered, said).
* **starter_points** — starter points by position per team, in fantasy points (not wins above replacement): from the
  starters when Sleeper carries them (``basis`` "starters"), else every rostered player's points ("rostered", said).
* **mvp** — each team's top starter and his share of the team's points for over the same weeks; the league's top
  players by points while rostered in this league, split by the roster that had them.
* **rookie_drafts** (dynasty and keeper leagues) — the chain's rookie drafts graded in hindsight, by dynasty value
  today when a value feed is loaded and by points in this league since the draft beside it: each pick's place in its
  class by the lens against its pick number (slots: positive is a steal; by value, among the priced picks only — a
  player the feed does not list is unpriced, never 0, and coverage is said), the steals and the busts, the best
  rookies, and each franchise's record across the drafts, by class year and by the manager who made the picks (a
  roster that changed hands keeps its history; the predecessor's picks are not the current manager's).
* **draft_returns** (redraft and keeper leagues) — this season's draft by round: production against the same round,
  the steals and the disappointments, each manager's return, the later-round picks who became regular starters;
  player production apart from the points the drafting team actually started.
* **trades** — every trade: each side's immediate return (starts and points that counted since), its market value
  today in a dynasty league (dated; never in redraft), its picks (unspent / exercised / unpriced, never 0) and what
  is unresolved; no overall winner while anything is. Every pick a trade moved carries its **chain**
  (``pick_inventory``; ``pick_context``): the team it began with, each change of owner (the trades that were read,
  and the changes no trade read explains), and its end — still unspent with its holder, or the selection it became
  with that player's lineup contribution for the team that drafted him, each later period of ownership apart. A
  pick and the player it became are never both counted in any total.
* **shame** — the worst week, the heaviest loss, the most points scored in a loss, the fewest in a win, and the
  points left on the bench against the best legal lineup (``lineup.solve``, starters needed).
* **history** — the chain's seasons: each roster's record and points from Sleeper's roster settings, the champion
  when the next season's league names him, and the all-time table by franchise (a roster that changed hands is one
  line, every manager named).
* **superlatives** — the awards, each with its measure, unit and the rows it was decided on.
* **story** — the selected team's season, drawn from the sections above (``team_story``).

Identity: Sleeper ids everywhere; names from the directory, the id when the directory does not know him.
"""

from __future__ import annotations

import statistics
from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping
from typing import Any

from . import draft_class as DC
from . import draft_intel as DI
from . import lineup as LU
from . import pick_inventory as PI

POSITIONS = ("QB", "RB", "WR", "TE", "K", "DEF")
OTHER = "other"
TOP_N = 10
BASIS_WORDS = {
    "starters": "the starters' points each week",
    "rostered": "every rostered player's points each week (Sleeper did not carry who started)",
    "none": "no player points: Sleeper did not carry them for these weeks",
}
UNAVAILABLE = {"available": False}


# ------------------------------------------------------------------------------------------------ helpers
def _f(v: Any) -> float:
    try:
        return float(v or 0.0)
    except (TypeError, ValueError):
        return 0.0


def _int(v: Any) -> int | None:
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def _round(v: float | None, nd: int = 2) -> float | None:
    return None if v is None else round(float(v), nd)


def team_names(rosters: Iterable[Mapping], users: Iterable[Mapping]) -> dict[int, dict]:
    """roster_id → {team_name, manager_name, user_id} (the League screen's rule: the user's team name, else his
    display name, else "Team <roster>")."""
    by_user = {str(u.get("user_id")): u for u in users if u.get("user_id") is not None}
    out: dict[int, dict] = {}
    for r in rosters:
        rid = _int(r.get("roster_id"))
        if rid is None:
            continue
        u = by_user.get(str(r.get("owner_id") or ""), {})
        team = ((u.get("metadata") or {}).get("team_name") or "").strip()
        disp = (u.get("display_name") or "").strip()
        out[rid] = {"team_name": team or disp or f"Team {rid}", "manager_name": disp or team or f"Team {rid}",
                    "user_id": str(r.get("owner_id") or "") or None}
    return out


def player_name(players: Mapping, sid: Any) -> str:
    p = players.get(str(sid)) or {}
    return (p.get("full_name") or " ".join(str(p.get(k) or "") for k in ("first_name", "last_name")).strip()
            or str(sid))


def player_position(players: Mapping, sid: Any) -> str:
    p = players.get(str(sid)) or {}
    pos = str(p.get("position") or "").upper()
    if pos in POSITIONS:
        return pos
    if str(sid).isalpha() and 2 <= len(str(sid)) <= 3:
        return "DEF"                                            # Sleeper's defenses are team codes
    return OTHER


def regular_weeks(league: Mapping, weeks: Mapping[int, list]) -> dict[int, list]:
    pws = _int((league.get("settings") or {}).get("playoff_week_start")) or 99
    return {int(w): ms for w, ms in weeks.items() if int(w) < pws and ms}


def games(league: Mapping, weeks: Mapping[int, list]) -> list[dict]:
    """One row per roster per regular-season week with an opponent: points, opponent, result, margin."""
    out = []
    for w, ms in sorted(regular_weeks(league, weeks).items()):
        by_mid: dict = defaultdict(list)
        for m in ms:
            if m.get("matchup_id") is not None:
                by_mid[m["matchup_id"]].append(m)
        for m in ms:
            if m.get("matchup_id") is None:
                continue
            opp = next((o for o in by_mid[m["matchup_id"]] if o.get("roster_id") != m.get("roster_id")), None)
            if opp is None:
                continue
            pts, op = _round(_f(m.get("points"))), _round(_f(opp.get("points")))
            out.append({"week": w, "roster_id": int(m["roster_id"]), "points": pts, "opponent_roster_id": int(opp["roster_id"]),
                        "opponent_points": op, "result": "W" if pts > op else "L" if pts < op else "T",
                        "margin": _round(pts - op)})
    return out


def points_by_player(weeks: Mapping[int, list], *, since_week: int = 0, through: Mapping[int, list] | None = None
                     ) -> tuple[dict[tuple[int, str], float], dict[str, float], bool]:
    """(per (roster, player) points, per player points, any_points) from ``players_points`` over the weeks given
    (every scored week, playoffs included: a player's season is his whole season) at or after ``since_week``."""
    per_roster: dict[tuple[int, str], float] = defaultdict(float)
    per_player: dict[str, float] = defaultdict(float)
    any_points = False
    for w, ms in weeks.items():
        if int(w) < since_week:
            continue
        for m in ms:
            pp = m.get("players_points") or {}
            if pp:
                any_points = True
            rid = _int(m.get("roster_id"))
            for sid, v in pp.items():
                per_roster[(rid, str(sid))] += _f(v)
                per_player[str(sid)] += _f(v)
    return per_roster, per_player, any_points


def league_type(league: Mapping) -> str:
    """redraft | keeper | dynasty, from Sleeper's league settings (``settings.type``); redraft when it is not said."""
    return DI.LEAGUE_TYPES.get(_int((league.get("settings") or {}).get("type")) or 0, "redraft")


class Ledger:
    """Who had whom, week by week, and whether he started: ``(roster, player) → [(week, points, started)]`` from the
    matchups' ``players_points`` and ``starters``. ``started`` is None for a week whose matchup carried no starters
    (Sleeper did not say), so a starter number over such a week is not known rather than 0."""

    def __init__(self, weeks: Mapping[int, list]):
        self.rows: dict[tuple[int, str], list[tuple[int, float, bool | None]]] = defaultdict(list)
        self.any_points = False
        self.any_starters = False
        for w, ms in sorted(weeks.items()):
            for m in ms or []:
                pp = m.get("players_points") or {}
                rid = _int(m.get("roster_id"))
                if not pp or rid is None:
                    continue
                self.any_points = True
                st = [str(s) for s in (m.get("starters") or []) if s and str(s) != "0"]
                known = bool(st)
                self.any_starters = self.any_starters or known
                sts = set(st)
                for sid, v in pp.items():
                    self.rows[(rid, str(sid))].append((int(w), _f(v), (str(sid) in sts) if known else None))

    def tally(self, rid: int | None, sid: str, *, since: int = 0, weeks: Iterable[int] | None = None) -> dict:
        """One player's time on one roster over a window (``since`` inclusive, or the ``weeks`` given): the weeks
        rostered, the points scored while rostered, and — when every such week said who started — the starts and the
        points that counted for the team (``starter_points``) and those left on the bench."""
        only = None if weeks is None else set(weeks)
        got = [(w, p, s) for (w, p, s) in self.rows.get((rid, str(sid)), []) if w >= since and (only is None or w in only)]
        known = bool(got) and all(s is not None for (_w, _p, s) in got)
        empty_known = not got and self.any_starters
        out = {"weeks_rostered": len(got), "rostered_points": _round(sum(p for (_w, p, _s) in got)) if self.any_points else None,
               "first_week": min((w for (w, _p, _s) in got), default=None), "last_week": max((w for (w, _p, _s) in got), default=None),
               "starts": None, "starter_points": None, "bench_weeks": None, "bench_points": None}
        if known or empty_known:
            out.update(starts=sum(1 for (_w, _p, s) in got if s), starter_points=_round(sum(p for (_w, p, s) in got if s)),
                       bench_weeks=sum(1 for (_w, _p, s) in got if not s), bench_points=_round(sum(p for (_w, p, s) in got if not s)))
        return out

    def rosters_of(self, sid: str) -> list[int]:
        return sorted({rid for (rid, s) in self.rows if s == str(sid)})


# ------------------------------------------------------------------------------------------------ sections
def standings(league: Mapping, rosters: list, users: list, weeks: Mapping[int, list]) -> dict:
    names = team_names(rosters, users)
    g = games(league, weeks)
    if not g:
        return {**UNAVAILABLE, "reason": "no_weeks", "words": "No regular-season week has been scored yet.", "rows": []}
    by_r: dict[int, list] = defaultdict(list)
    for x in g:
        by_r[x["roster_id"]].append(x)
    # all-play: each week every roster's score against every other's
    by_w: dict[int, dict[int, float]] = defaultdict(dict)
    for x in g:
        by_w[x["week"]][x["roster_id"]] = x["points"]
    ap: dict[int, list[int]] = defaultdict(lambda: [0, 0, 0])
    for _w, pts in by_w.items():
        for rid, p in pts.items():
            for o, q in pts.items():
                if o == rid:
                    continue
                ap[rid][0 if p > q else 1 if p < q else 2] += 1
    rows = []
    for rid in sorted(set(by_r) | set(names)):
        gs = by_r.get(rid, [])
        pf = sum(x["points"] for x in gs)
        pa = sum(x["opponent_points"] for x in gs)
        wins = sum(1 for x in gs if x["result"] == "W")
        a = ap.get(rid, [0, 0, 0])
        tot = sum(a)
        rate = (a[0] + 0.5 * a[2]) / tot if tot else None
        pts = [x["points"] for x in gs]
        rows.append({"roster_id": rid, **names.get(rid, {"team_name": f"Team {rid}", "manager_name": f"Team {rid}", "user_id": None}),
                     "wins": wins, "losses": sum(1 for x in gs if x["result"] == "L"), "ties": sum(1 for x in gs if x["result"] == "T"),
                     "games": len(gs), "points_for": _round(pf), "points_against": _round(pa),
                     "avg_points": _round(pf / len(gs)) if gs else None,
                     "stddev_points": _round(statistics.stdev(pts)) if len(pts) > 1 else None,
                     "best_week": max(pts) if pts else None, "worst_week": min(pts) if pts else None,
                     "all_play_wins": a[0], "all_play_losses": a[1], "all_play_ties": a[2],
                     "all_play_pct": _round(rate, 4), "expected_wins": _round(len(gs) * rate) if rate is not None else None,
                     "luck_wins": _round(wins - len(gs) * rate) if rate is not None else None})
    rows.sort(key=lambda r: (-r["wins"], -(r["points_for"] or 0), r["roster_id"]))
    for i, r in enumerate(rows, 1):
        r["standing"] = i
    n_weeks = len(by_w)
    return {"available": True, "rows": rows, "weeks": n_weeks, "words": f"{n_weeks} regular-season week{'s' if n_weeks != 1 else ''} scored."}


def chaos(league: Mapping, st: Mapping, weeks: Mapping[int, list]) -> dict:
    if not st.get("available"):
        return {**UNAVAILABLE, "reason": "no_weeks"}
    g = games(league, weeks)
    name = {r["roster_id"]: r["team_name"] for r in st["rows"]}

    def row(x: Mapping) -> dict:
        return {"roster_id": x["roster_id"], "team_name": name.get(x["roster_id"]), "week": x["week"], "points": x["points"],
                "opponent_roster_id": x["opponent_roster_id"], "opponent_team_name": name.get(x["opponent_roster_id"]),
                "opponent_points": x["opponent_points"], "margin": x["margin"]}
    hi, lo = max(g, key=lambda x: x["points"]), min(g, key=lambda x: x["points"])
    decided = [x for x in g if x["result"] == "W"]
    closest = min(decided, key=lambda x: x["margin"]) if decided else None
    blowout = max(decided, key=lambda x: x["margin"]) if decided else None
    luck = [r for r in st["rows"] if r.get("luck_wins") is not None]
    steady = [r for r in st["rows"] if r.get("stddev_points") is not None]
    out = {"available": True, "highest_week": row(hi), "lowest_week": row(lo),
           "closest_game": row(closest) if closest else None, "biggest_blowout": row(blowout) if blowout else None,
           "luckiest": max(luck, key=lambda r: r["luck_wins"]) if luck else None,
           "unluckiest": min(luck, key=lambda r: r["luck_wins"]) if luck else None,
           "steadiest": min(steady, key=lambda r: r["stddev_points"]) if steady else None,
           "wildest": max(steady, key=lambda r: r["stddev_points"]) if steady else None,
           "all_scores": sorted((x["points"] for x in g), reverse=True)}
    out["words"] = (f"The week of the season: {out['highest_week']['team_name']} with {hi['points']:.2f} in week {hi['week']}. "
                    f"The floor: {out['lowest_week']['team_name']} with {lo['points']:.2f} in week {lo['week']}.")
    if closest:
        out["words"] += f" Closest game: {name.get(closest['roster_id'])} over {name.get(closest['opponent_roster_id'])} by {closest['margin']:.2f} in week {closest['week']}."
    return out


def waivers(league: Mapping, rosters: list, users: list, weeks: Mapping[int, list], transactions: list, players: Mapping) -> dict:
    """The season's adds. Volume (claims, free agents, FAAB) is one thing; what the adds returned is another: for every
    pickup, the weeks he started for the roster that added him and the points that counted for it, from the add's
    week on (``starts_after`` / ``starter_points_after``; None when Sleeper did not carry who started), beside every
    point he scored while on that roster, the bench included (``rostered_points_after``)."""
    names = team_names(rosters, users)
    blank = {"claims": 0, "free_agent_adds": 0, "adds": 0, "drops": 0, "faab_spent": 0, "biggest_bid": None,
             "pickups": 0, "pickups_started": None, "pickup_starts": None, "pickup_starter_points": None}
    per: dict[int, dict] = {rid: {"roster_id": rid, **n, **blank} for rid, n in names.items()}
    adds: list[dict] = []
    for t in transactions:
        kind = str(t.get("type") or "")
        if kind not in ("waiver", "free_agent") or str(t.get("status") or "complete") != "complete":
            continue
        bid = _int((t.get("settings") or {}).get("waiver_bid")) or 0
        leg = _int(t.get("leg")) or 0
        for sid, rid in (t.get("adds") or {}).items():
            rid = _int(rid)
            if rid is None:
                continue
            p = per.setdefault(rid, {"roster_id": rid, "team_name": f"Team {rid}", "manager_name": f"Team {rid}", "user_id": None, **blank})
            p["claims" if kind == "waiver" else "free_agent_adds"] += 1
            p["adds"] += 1
            if kind == "waiver":
                p["faab_spent"] += bid
                if bid and (p["biggest_bid"] is None or bid > p["biggest_bid"]["bid"]):
                    p["biggest_bid"] = {"bid": bid, "sleeper_player_id": str(sid), "player_name": player_name(players, sid), "week": leg}
            adds.append({"roster_id": rid, "team_name": p["team_name"], "sleeper_player_id": str(sid),
                         "player_name": player_name(players, sid), "position": player_position(players, sid),
                         "kind": kind, "bid": bid if kind == "waiver" else None, "week": leg})
        for _sid, rid in (t.get("drops") or {}).items():
            rid = _int(rid)
            if rid in per:
                per[rid]["drops"] += 1
    # one line per (roster, player): a player added twice by the same roster is one pickup, counted from his first add
    led = Ledger(weeks)
    basis = "starters" if led.any_starters else "rostered" if led.any_points else "none"
    first: dict[tuple[int, str], dict] = {}
    for a in sorted(adds, key=lambda a: a["week"]):
        k = (a["roster_id"], a["sleeper_player_id"])
        if k in first:
            first[k]["times_added"] += 1
            continue
        first[k] = {**a, "times_added": 1}
    pickups = []
    for (rid, sid), a in first.items():
        tl = led.tally(rid, sid, since=a["week"])
        a.update(rostered_points_after=tl["rostered_points"], weeks_rostered_after=tl["weeks_rostered"] if led.any_points else None,
                 starts_after=tl["starts"], starter_points_after=tl["starter_points"])
        pickups.append(a)
        per[rid]["pickups"] += 1
        if basis == "starters":
            row = per[rid]
            row["pickups_started"] = (row["pickups_started"] or 0) + int(bool(a["starts_after"]))
            row["pickup_starts"] = (row["pickup_starts"] or 0) + (a["starts_after"] or 0)
            row["pickup_starter_points"] = _round((row["pickup_starter_points"] or 0.0) + (a["starter_points_after"] or 0.0))
    if basis == "starters":
        for row in per.values():            # a team with no pickup, or none that started: a real zero
            for k in ("pickups_started", "pickup_starts", "pickup_starter_points"):
                row[k] = row[k] or 0
    key = "starter_points_after" if basis == "starters" else "rostered_points_after"
    pickups.sort(key=lambda a: (-(a[key] or 0), -(a["starts_after"] or 0), a["week"], a["sleeper_player_id"]))
    best = [a for a in pickups if a[key]] if basis != "none" else []
    rows = sorted(per.values(), key=lambda p: (-p["adds"], p["roster_id"]))
    bids = [p["biggest_bid"] | {"roster_id": p["roster_id"], "team_name": p["team_name"]} for p in per.values() if p["biggest_bid"]]
    returns = sorted((p for p in per.values() if p["pickup_starter_points"]), key=lambda p: (-p["pickup_starter_points"], p["roster_id"]))
    out = {"available": bool(adds), "rows": rows, "moves": len(adds),
           "biggest_bid": max(bids, key=lambda b: b["bid"]) if bids else None,
           "pickups": pickups, "best_pickups": best[:TOP_N], "pickups_basis": basis,
           "most_active": rows[0] if rows and rows[0]["adds"] else None,
           "best_return": returns[0] if returns else None,
           "basis_words": {"starters": "a pickup's return is the points he scored in the starting lineup of the team that added him, from the week of the add on; "
                                       "his points on that team's bench are shown apart and did not count",
                           "rostered": "Sleeper did not carry who started, so a pickup's points are every point he scored while on the roster that added him, "
                                       "bench included: what he returned in a lineup is not known",
                           "none": "Sleeper carried no player points for these weeks, so what the pickups scored is not known"}[basis]}
    if not adds:
        out["words"] = "No waiver claim or free-agent add this season."
    else:
        ma = out["most_active"]
        out["words"] = f"{len(adds)} adds this season; the most active: {ma['team_name']} with {ma['adds']}."
        if out["biggest_bid"]:
            b = out["biggest_bid"]
            out["words"] += f" Biggest bid: {b['team_name']}, {b['bid']} on {b['player_name']} in week {b['week']}."
        if best and basis == "starters":
            b = best[0]
            out["words"] += (f" Best pickup: {b['player_name']} for {b['team_name']}, {b['starter_points_after']:.1f} points in "
                             f"{b['starts_after']} start{'s' if b['starts_after'] != 1 else ''}.")
        elif best:
            b = best[0]
            out["words"] += f" Most points after an add: {b['player_name']} for {b['team_name']}, {b['rostered_points_after']:.1f} while rostered (who started is not known)."
        elif basis == "none":
            out["words"] += " What the pickups scored is not known: Sleeper carried no player points for these weeks."
    return out


def starter_points(league: Mapping, rosters: list, users: list, weeks: Mapping[int, list], players: Mapping,
                   st: Mapping | None = None) -> dict:
    """Starter points by position, regular season: the points each roster's starters scored, by the starter's position
    (``basis`` "starters"). The unit is fantasy points — this is not wins above replacement. When Sleeper did not carry
    who started the same table is every rostered player's points (``basis`` "rostered") and is labelled so. Beside
    each total: the team's points for from the standings, and whether the two agree (a commissioner's adjustment or a
    bye week can part them)."""
    names = team_names(rosters, users)
    reg = regular_weeks(league, weeks)
    has_starters = any(m.get("starters") for ms in reg.values() for m in ms)
    has_points = any(m.get("players_points") for ms in reg.values() for m in ms)
    if not has_points:
        return {**UNAVAILABLE, "reason": "no_player_points", "basis": "none", "basis_words": BASIS_WORDS["none"], "rows": [],
                "metric": "starter_points_by_position", "unit": "points"}
    basis = "starters" if has_starters else "rostered"
    pf = {r["roster_id"]: r["points_for"] for r in (st or {}).get("rows", [])}
    game_weeks: dict[int, set[int]] = defaultdict(set)
    for g in games(league, weeks):
        game_weeks[g["roster_id"]].add(g["week"])
    per: dict[int, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    for w, ms in reg.items():
        for m in ms:
            rid = _int(m.get("roster_id"))
            if w not in game_weeks.get(rid, ()):         # the standings' window: a week with an opponent
                continue
            pp = m.get("players_points") or {}
            ids = [str(s) for s in (m.get("starters") or []) if s and str(s) != "0"] if basis == "starters" else list(pp)
            for sid in ids:
                per[rid][player_position(players, sid)] += _f(pp.get(sid))
    rows = []
    for rid, n in names.items():
        d = per.get(rid, {})
        tot = sum(d.values())
        team_pf = pf.get(rid)
        rows.append({"roster_id": rid, **n, "total": _round(tot), **{p: _round(d.get(p, 0.0)) for p in POSITIONS + (OTHER,)},
                     "shares": {p: _round(d.get(p, 0.0) / tot, 4) if tot else None for p in POSITIONS},
                     "points_for": team_pf,
                     "matches_points_for": (abs(tot - team_pf) < 0.05) if (basis == "starters" and team_pf is not None) else None})
    rows.sort(key=lambda r: -(r["total"] or 0))
    leaders = {p: max(rows, key=lambda r: r[p] or 0) for p in POSITIONS if any((r[p] or 0) > 0 for r in rows)}
    out = {"available": True, "basis": basis, "basis_words": BASIS_WORDS[basis], "rows": rows,
           "metric": "starter_points_by_position" if basis == "starters" else "rostered_points_by_position", "unit": "points",
           "window_words": "regular-season weeks with an opponent: the weeks the standings count",
           "leaders": {p: {"roster_id": r["roster_id"], "team_name": r["team_name"], "points": r[p]} for p, r in leaders.items()}}
    parts = [f"{p}: {r['team_name']} ({r[p]:.0f})" for p, r in leaders.items() if p in ("QB", "RB", "WR", "TE")]
    lead = "Most starter points at each position" if basis == "starters" else "Most points at each position, every rostered player counted (who started is not known)"
    out["words"] = (lead + " — " + "; ".join(parts) + ".") if parts else "No position totals."
    return out


def mvp(league: Mapping, rosters: list, users: list, weeks: Mapping[int, list], players: Mapping,
        st: Mapping | None = None) -> dict:
    """Each team's most valuable player and the league's top scorers, with the window said.

    * A team's MVP is the player who scored the most **in its starting lineup** over the regular-season weeks the
      standings count (the weeks with an opponent). ``share`` = those starter points ÷ the team's points for over the
      same weeks (the standings' PF): numerator and denominator share the window. Beside it: his starts, the points he
      scored on that team's bench (which did not count), and his total while rostered anywhere in this league.
    * When Sleeper did not carry who started, a share of the team's points for cannot be said: the row carries his
      points while on the roster (``rostered_points``, bench included) and ``share`` is None.
    * ``top``: the league's top players by points while rostered in this league (every roster he was on; a week he
      spent as a free agent is not in Sleeper's matchups), split by roster with the points each team actually started.
    """
    names = team_names(rosters, users)
    reg = regular_weeks(league, weeks)
    led = Ledger(reg)
    if not led.any_points:
        return {**UNAVAILABLE, "reason": "no_player_points", "basis": "none", "basis_words": BASIS_WORDS["none"], "rows": [], "top": []}
    basis = "starters" if led.any_starters else "rostered"
    pf = {r["roster_id"]: r["points_for"] for r in (st or {}).get("rows", [])}
    game_weeks: dict[int, set[int]] = defaultdict(set)
    for g in games(league, weeks):
        game_weeks[g["roster_id"]].add(g["week"])
    by_roster: dict[int, list[str]] = defaultdict(list)
    for (rid, sid) in led.rows:
        by_roster[rid].append(sid)
    league_total: dict[str, float] = defaultdict(float)
    for (_rid, sid), got in led.rows.items():
        league_total[sid] += sum(p for (_w, p, _s) in got)

    def line(rid: int, sid: str, tl: Mapping) -> dict:
        team_pf = pf.get(rid)
        sp = tl["starter_points"]
        return {"sleeper_player_id": sid, "player_name": player_name(players, sid), "position": player_position(players, sid),
                "starter_points": sp, "starts": tl["starts"], "bench_points": tl["bench_points"], "bench_weeks": tl["bench_weeks"],
                "rostered_points": tl["rostered_points"], "weeks_rostered": tl["weeks_rostered"],
                "first_week": tl["first_week"], "last_week": tl["last_week"],
                "league_points": _round(league_total.get(sid, 0.0)), "other_rosters": len(led.rosters_of(sid)) - 1,
                "team_points_for": team_pf,
                "share": _round(sp / team_pf, 4) if (sp is not None and team_pf) else None}
    rows = []
    for rid, n in names.items():
        wk = sorted(game_weeks.get(rid, ()))
        tallies = [(sid, led.tally(rid, sid, weeks=wk)) for sid in by_roster.get(rid, [])]
        tallies = [(sid, tl) for sid, tl in tallies if tl["weeks_rostered"]]
        if not tallies:
            rows.append({"roster_id": rid, **n, "player": None, "weeks": wk})
            continue
        key = "starter_points" if basis == "starters" else "rostered_points"
        sid, tl = max(tallies, key=lambda x: (x[1][key] or 0, x[0]))
        rows.append({"roster_id": rid, **n, "player": line(rid, sid, tl), "weeks": wk})
    mkey = "starter_points" if basis == "starters" else "rostered_points"
    rows.sort(key=lambda r: -((r["player"] or {}).get(mkey) or 0))
    top = []
    for sid, v in sorted(league_total.items(), key=lambda x: (-x[1], x[0]))[:TOP_N]:
        parts = []
        for rid in led.rosters_of(sid):
            tl = led.tally(rid, sid)
            parts.append({"roster_id": rid, "team_name": names.get(rid, {}).get("team_name"), "rostered_points": tl["rostered_points"],
                          "starter_points": tl["starter_points"], "starts": tl["starts"], "weeks_rostered": tl["weeks_rostered"]})
        parts.sort(key=lambda x: -(x["rostered_points"] or 0))
        top.append({"sleeper_player_id": sid, "player_name": player_name(players, sid), "position": player_position(players, sid),
                    "league_points": _round(v), "roster_id": parts[0]["roster_id"], "team_name": parts[0]["team_name"], "by_roster": parts})
    out = {"available": True, "rows": rows, "top": top, "basis": basis,
           "numerator_words": ("points the player scored in this team's starting lineup" if basis == "starters" else
                               "points the player scored while on this roster, bench included (Sleeper did not carry who started)"),
           "denominator_words": ("this team's points for over the same weeks (the standings' PF)" if basis == "starters" else
                                 "none: without the starters a share of the team's points for cannot be said"),
           "window_words": "regular-season weeks with an opponent: the weeks the standings count",
           "top_words": "points while on any roster in this league, regular season, in this league's scoring; a week as a free agent is not counted, "
                        "so this is not the player's NFL season total",
           "basis_words": ("starter points over the team's points for, same weeks" if basis == "starters" else BASIS_WORDS["rostered"])}
    if top:
        t = top[0]
        out["words"] = f"Most points while rostered in this league: {t['player_name']} ({t['position']}, {t['team_name']}), {t['league_points']:.1f}."
        lead = max((r for r in rows if (r.get("player") or {}).get("share")), key=lambda r: r["player"]["share"], default=None)
        if lead:
            out["words"] += (f" The most carried team: {lead['team_name']}, {lead['player']['share'] * 100:.1f}% of its points for from "
                             f"{lead['player']['player_name']}'s starts.")
    return out


def rookie_drafts(chain: list[dict], weeks_by_league: Mapping[str, Mapping[int, list]], players: Mapping,
                  value_of: Callable[[str], float | None] | None = None,
                  rookie_season_of: Callable[[str], int | None] | None = None) -> dict:
    """The chain's rookie drafts graded in hindsight, two lenses on every pick:

    * **value** (the main lens when a value feed is loaded): the player's dynasty value today (``value_of``: the
      league's flavour). A player the feed does not list is **unpriced**, never 0 (``valued`` / ``priced`` False,
      ``value_status`` "unpriced"): he has no ``value_rank``, no ``value_slots``, no ``value_over_slot`` and no
      ``hit``, and he is in no value sum, no going rate of a slot and no hit-rate denominator. ``value_rank`` is a
      priced pick's place among the class's priced picks by value; ``value_slots`` = his place among the class's
      priced picks by pick number (``pick_order_priced``) − that rank, so both sides of the comparison leave the
      unpriced out. Coverage is said everywhere a number is: ``priced_picks`` of ``picks`` per draft, class,
      franchise and manager. A franchise's grade is ``withheld`` (``grade`` None) under ``GRADE_MIN_PRICED`` priced
      picks or under ``GRADE_MIN_COVERAGE`` of its picks priced, and ``partial`` under ``GRADE_FULL_COVERAGE``.
    * **points**: his points in this league from the draft's season through the newest season with player points
      (``points_since``, ``points_rank``, ``points_slots``).

    A hit is a top-N finish in the main lens, N the first round's size. Franchises (the roster, which Sleeper keeps
    across seasons; the newest season's team name) are graded, not Sleeper users: a team that changed hands keeps
    its draft history, and the managers who picked for it are named. ``weeks_by_league``: league id → its scored
    weeks (a season Sleeper no longer serves is simply not counted, and said).

    Which drafts are rookie drafts is ``draft_class.classify_chain``'s answer (``rookie_season_of``: its optional
    lookup) — the classification draft intelligence reads too. A draft it cannot classify is not graded and is
    listed in ``unclassified`` with the reason."""
    if not chain:
        return {**UNAVAILABLE, "reason": "no_chain", "drafts": [], "franchises": [], "best_rookies": [], "unclassified": []}
    ordered = sorted(chain, key=lambda s: _int(s["league"].get("season")) or 0)
    kinds_by_draft = DC.classify_chain(ordered, rookie_season_of=rookie_season_of)
    unclassified = [{"draft_id": did, "season": c["season"], "rounds": c["evidence"]["rounds"], "reason": c["reason"]}
                    for did, c in sorted(kinds_by_draft.items(), key=lambda x: (x[1]["season"], x[0])) if c["kind"] == "unclassified"]
    newest = ordered[-1]
    now_names = team_names(newest.get("rosters") or [], newest.get("users") or [])
    lens = "value" if value_of is not None else "points"
    season_pts: dict[int, dict[str, float]] = {}
    for rec in ordered:
        lid = str(rec["league"].get("league_id") or "")
        _pr, pp, has = points_by_player(weeks_by_league.get(lid) or {})
        if has:
            season_pts[_int(rec["league"].get("season")) or 0] = dict(pp)
    seasons_counted = sorted(season_pts)
    drafts_out: list[dict] = []
    fr: dict[int, dict] = defaultdict(lambda: {"picks": 0, "value_slots": 0.0, "points_slots": 0.0, "n_points": 0, "hits": 0,
                                               "r1_picks": 0, "r1_hits": 0, "best": None, "worst": None, "drafts": set(),
                                               "managers": {}, "valued": 0, "dynasty_value": 0.0})
    all_picks: list[dict] = []
    for rec in ordered:
        lg = rec["league"]
        season = _int(lg.get("season")) or 0
        names = DI._names(rec.get("users") or [])
        owner = DI._owner_by_roster(rec.get("rosters") or [])
        drafts = rec.get("drafts") or []
        for d in drafts:
            rounds = _int((d.get("settings") or {}).get("rounds")) or 0
            if kinds_by_draft[str(d.get("draft_id") or "")]["kind"] != "rookie":       # the one shared classification
                continue
            picks = rec["picks"].get(str(d.get("draft_id")), []) or []
            if not picks:
                continue
            later = [s for s in seasons_counted if s >= season]
            has_points = bool(later)
            if lens == "points" and not has_points:
                drafts_out.append({"draft_id": str(d.get("draft_id")), "season": season, "rounds": rounds, "picks": len(picks),
                                   "available": False, "reason": "no_points", "seasons_counted": [], "rows": [],
                                   "words": f"The {season} rookie draft cannot be graded: no player points for {season} or later and no value feed."})
                continue
            rows = []
            for p in sorted(picks, key=lambda p: _int(p.get("pick_no")) or 0):
                sid = str(p.get("player_id") or "")
                uid = str(p.get("picked_by") or "") or owner.get(_int(p.get("roster_id")) or -1, "")
                rid = _int(p.get("roster_id"))
                dv = value_of(sid) if value_of is not None else None
                rows.append({"pick_no": _int(p.get("pick_no")), "round": _int(p.get("round")), "roster_id": rid,
                             "franchise": now_names.get(rid, {}).get("team_name") if rid is not None else None,
                             "user_id": uid or None, "manager_name": names.get(uid, {}).get("display_name"),
                             "team_name": names.get(uid, {}).get("team_name"), "sleeper_player_id": sid,
                             "player_name": DI._player_name(p) if p.get("metadata") else player_name(players, sid),
                             "position": DI._position(p) if p.get("metadata") else player_position(players, sid),
                             "points_since": _round(sum(season_pts[s].get(sid, 0.0) for s in later)) if has_points else None,
                             "dynasty_value": _round(dv, 0) if dv is not None else None, "valued": dv is not None,
                             "priced": (dv is not None) if lens == "value" else None,
                             "value_status": ("priced" if dv is not None else "unpriced") if lens == "value" else None})
            if has_points:
                for i, r in enumerate(sorted(rows, key=lambda r: (-(r["points_since"] or 0), r["pick_no"] or 0)), 1):
                    r["points_rank"], r["points_slots"] = i, (r["pick_no"] or 0) - i
            else:
                for r in rows:
                    r["points_rank"] = r["points_slots"] = None
            for r in rows:
                r["value_rank"] = r["value_slots"] = r["pick_order_priced"] = None
            if lens == "value":
                # the priced picks only, on both sides: place by value against place by pick number among them
                priced_rows = [r for r in rows if r["valued"]]
                for i, r in enumerate(sorted(priced_rows, key=lambda r: r["pick_no"] or 0), 1):
                    r["pick_order_priced"] = i
                for i, r in enumerate(sorted(priced_rows, key=lambda r: (-r["dynasty_value"], r["pick_no"] or 0)), 1):
                    r["value_rank"], r["value_slots"] = i, r["pick_order_priced"] - i
            rk, sl = (("value_rank", "value_slots") if lens == "value" else ("points_rank", "points_slots"))
            r1 = max(1, sum(1 for r in rows if r["round"] == 1))
            for r in rows:
                r["rank"], r["slots"] = r[rk], r[sl]
                r["hit"] = (r["rank"] <= r1) if r["rank"] is not None else None       # an unpriced pick is neither a hit nor a miss
                r["season"] = season
                r["slot_bucket"] = _slot_bucket(r["round"], r["pick_no"], r1)
                r["value_over_slot"] = None
                all_picks.append(r)
                if r["roster_id"] is None:
                    continue
                f = fr[r["roster_id"]]
                f["picks"] += 1
                f["value_slots"] += r["value_slots"] or 0
                if r["points_slots"] is not None:
                    f["points_slots"] += r["points_slots"]
                    f["n_points"] += 1
                f["hits"] += int(bool(r["hit"]))
                f["valued"] += int(r["valued"])
                f["n_value"] = f.get("n_value", 0) + int(r["value_slots"] is not None)
                f["dynasty_value"] += r["dynasty_value"] or 0
                f["drafts"].add(season)
                f["pick_sum"] = f.get("pick_sum", 0) + (r["pick_no"] or 0)
                if r["manager_name"]:
                    f["managers"].setdefault(r["manager_name"], set()).add(season)
                if r["round"] == 1:
                    f["r1_picks"] += 1
                    f["r1_hits"] += int(bool(r["hit"]))
                if r["slots"] is None:
                    continue                                   # unpriced: not the best pick, not the worst
                if f["best"] is None or r["slots"] > f["best"]["slots"]:
                    f["best"] = r
                if f["worst"] is None or r["slots"] < f["worst"]["slots"]:
                    f["worst"] = r
            ranked = [r for r in rows if r["rank"] is not None]
            n_priced = sum(1 for r in rows if r["valued"]) if lens == "value" else None
            if not ranked:                                     # a value lens and a class the feed lists nobody of
                drafts_out.append({"draft_id": str(d.get("draft_id")), "season": season, "rounds": rounds, "picks": len(rows),
                                   "available": False, "reason": "no_priced_pick", "seasons_counted": later, "has_points": has_points,
                                   "rows": rows, "steals": [], "busts": [], "best": [], "priced_picks": 0, "unpriced_picks": len(rows),
                                   "coverage_words": f"0 of {len(rows)} picks priced",
                                   "words": f"The {season} rookie draft cannot be graded on value: the value feed lists none of its {len(rows)} picks."})
                continue
            order = sorted(ranked, key=lambda r: r["rank"])
            steals = sorted(ranked, key=lambda r: -r["slots"])[:5]
            busts = sorted((r for r in ranked if r["round"] == 1), key=lambda r: r["slots"])[:5]
            basis = ("dynasty value today" if lens == "value" else f"points in this league, {_seasons_words(later)}")
            drafts_out.append({"draft_id": str(d.get("draft_id")), "season": season, "rounds": rounds, "picks": len(rows),
                               "available": True, "seasons_counted": later, "has_points": has_points, "rows": rows, "steals": steals,
                               "busts": busts, "best": order[:5],
                               "priced_picks": n_priced, "unpriced_picks": (len(rows) - n_priced) if n_priced is not None else None,
                               "coverage_words": f"{n_priced} of {len(rows)} picks priced" if n_priced is not None else None,
                               "words": (f"The {season} rookie draft, graded on {basis}: the steal was {steals[0]['player_name']} "
                                         f"(pick {steals[0]['pick_no']}, {_ordinal(steals[0]['rank'])} of the {'priced picks of the ' if lens == 'value' else ''}class) for {steals[0]['franchise']}; "
                                         + (f"the bust {busts[0]['player_name']} (pick {busts[0]['pick_no']}, {_ordinal(busts[0]['rank'])}) for {busts[0]['franchise']}."
                                            if busts and busts[0]["slots"] < 0 else "no first-round pick sits below its slot.")
                                         + (f" {n_priced} of {len(rows)} picks are priced; the rest are unpriced and left out, not counted as 0." if lens == "value" and n_priced < len(rows) else ""))
                               if rows else f"The {season} rookie draft has no picks to grade."})
    # the overall grade (value lens): what each pick is worth today against the going rate of its slot in this
    # league — the average value today of the PRICED rookie picks made from that part of the draft (top half of
    # round 1, rest of round 1, round 2, 3, ...). A player the feed does not list is unpriced: he is in no rate and
    # has no value over the slot (a part of the draft with no priced pick has no rate). Per priced pick, so fewer
    # picks is not a penalty, and a late pick that became something counts for more than an early one.
    slot_rates: list[dict] = []
    if lens == "value" and all_picks:
        by_bucket: dict[str, list[float]] = defaultdict(list)
        made: dict[str, int] = defaultdict(int)
        for r in all_picks:
            made[r["slot_bucket"]] += 1
            if r["valued"]:
                by_bucket[r["slot_bucket"]].append(float(r["dynasty_value"]))
        rate = {b: sum(v) / len(v) for b, v in by_bucket.items()}
        for r in all_picks:
            if not r["valued"]:
                continue
            r["value_over_slot"] = _round(r["dynasty_value"] - rate[r["slot_bucket"]], 0)
            if r["roster_id"] is not None:
                f = fr[r["roster_id"]]
                f["value_over_slot"] = f.get("value_over_slot", 0.0) + r["value_over_slot"]
        slot_rates = [{"bucket": b, "label": _slot_bucket_label(b), "picks": made[b], "priced": len(by_bucket.get(b, [])),
                       "rate": _round(sum(by_bucket[b]) / len(by_bucket[b]), 0) if by_bucket.get(b) else None}
                      for b in sorted(made, key=_slot_bucket_order)]
    # who managed each roster, season by season (the chain's rosters): a pick is the manager's who made it, and a
    # franchise that changed hands shows each manager's own record — a predecessor's picks are not the current manager's
    newest_season = _int(newest["league"].get("season")) or 0
    tenures = _tenures(ordered)
    current_uid = {rid: (t[-1]["user_id"] if t else None) for rid, t in tenures.items()}
    for r in all_picks:
        cur = current_uid.get(r["roster_id"])
        r["by_current_manager"] = (r["user_id"] == cur) if (cur and r["user_id"]) else None
    for d in drafts_out:
        d["hit_top_n"] = max(1, sum(1 for r in d["rows"] if r["round"] == 1)) if d.get("rows") else None
        d["class_age_years"] = newest_season - d["season"]
    classes = [{"season": d["season"], "draft_id": d["draft_id"], "class_age_years": d["class_age_years"], "picks": d["picks"],
                "priced_picks": d.get("priced_picks"), "unpriced_picks": d.get("unpriced_picks"),
                "hit_top_n": d["hit_top_n"], "graded": bool(d.get("available"))} for d in drafts_out]
    franchises = []
    for rid, f in fr.items():
        n = f["picks"]
        nv = f["valued"] if lens == "value" else n               # the picks a value measure can be taken over: the priced ones
        cov = (nv / n) if n else None
        status = ("full" if lens != "value" else
                  "withheld" if (nv < GRADE_MIN_PRICED or cov < GRADE_MIN_COVERAGE) else
                  "partial" if cov < GRADE_FULL_COVERAGE else "full")
        franchises.append({"roster_id": rid, "team_name": now_names.get(rid, {}).get("team_name", f"Team {rid}"),
                           "manager_name": now_names.get(rid, {}).get("manager_name"),
                           "managers": [{"name": m, "seasons": sorted(ss)} for m, ss in sorted(f["managers"].items(), key=lambda x: min(x[1]))],
                           "drafts": len(f["drafts"]), "picks": n,
                           "priced_picks": nv if lens == "value" else None, "unpriced_picks": (n - nv) if lens == "value" else None,
                           "coverage": _round(cov, 3) if (lens == "value" and cov is not None) else None,
                           "coverage_words": f"{nv} of {n} picks priced" if lens == "value" else None,
                           "grade_status": status,
                           "avg_value_slots": _round(f["value_slots"] / nv) if nv and lens == "value" else None,
                           "avg_points_slots": _round(f["points_slots"] / f["n_points"]) if f["n_points"] else None,
                           "dynasty_value": _round(f["dynasty_value"], 0) if lens == "value" else None, "valued": f["valued"],
                           "value_per_pick": _round(f["dynasty_value"] / nv, 0) if nv and lens == "value" else None,
                           "avg_pick": _round(f.get("pick_sum", 0) / n) if n else None,
                           "avg_value_over_slot": _round(f.get("value_over_slot", 0.0) / nv, 0) if nv and lens == "value" else None,
                           "hits": f["hits"], "hit_rate": _round(f["hits"] / nv, 3) if nv else None, "r1_picks": f["r1_picks"],
                           "r1_hits": f["r1_hits"], "best_pick": f["best"], "worst_pick": f["worst"],
                           **_franchise_breakdown(rid, [r for r in all_picks if r["roster_id"] == rid], tenures.get(rid, []), newest_season)})
    key = "avg_value_slots" if lens == "value" else "avg_points_slots"
    for x in franchises:
        x["avg_slots"] = x[key]
    franchises.sort(key=lambda x: (-(x["avg_slots"] if x["avg_slots"] is not None else -1e9), -(x["hit_rate"] or 0), x["team_name"] or ""))
    for i, x in enumerate(franchises, 1):
        x["rank_by_slots"] = i
    # the other per-pick measures, each with its own league rank: the haul per pick (rewards early picks), the hit
    # rate (a top-N place, N the first round's size) and value over the slot (the overall grade when values are loaded)
    for key, rank_key in (("value_per_pick", "rank_by_value_per_pick"), ("hit_rate", "rank_by_hit_rate"),
                          ("avg_value_over_slot", "rank_by_value_over_slot")):
        # ranked among the franchises with enough priced picks to grade: one priced pick is not a rate to rank
        order = sorted((x for x in franchises if x[key] is not None and x["grade_status"] != "withheld"), key=lambda x: (-x[key], x["rank_by_slots"]))
        for i, x in enumerate(order, 1):
            x[rank_key] = i
        for x in franchises:
            x.setdefault(rank_key, None)
    overall = "rank_by_value_over_slot" if lens == "value" else "rank_by_slots"
    # the graded franchises first, in order; one whose grade is withheld keeps its numbers and its coverage, below them
    franchises.sort(key=lambda x: (x["grade_status"] == "withheld", x[overall] if x[overall] is not None else 1e9, x["rank_by_slots"]))
    n_graded_fr = sum(1 for x in franchises if x["grade_status"] != "withheld")
    for i, x in enumerate(franchises, 1):
        x["rank"] = i if x["grade_status"] != "withheld" else None
        x["grade"] = _grade(i, n_graded_fr) if x["grade_status"] != "withheld" else None
        x["grade_words"] = {"full": None,
                            "partial": f"partial: {x['coverage_words']}; the unpriced picks are left out, not counted as 0",
                            "withheld": f"not graded: {x['coverage_words']}, too few to mean anything"}[x["grade_status"]]
    graded = [d for d in drafts_out if d.get("available")]
    if lens == "value":
        best_rookies = sorted((r for r in all_picks if r["valued"]), key=lambda r: (-r["dynasty_value"], -(r["points_since"] or 0)))[:TOP_N]
    else:
        best_rookies = sorted(all_picks, key=lambda r: -(r["points_since"] or 0))[:TOP_N]
    out = {"available": bool(graded), "lens": lens, "drafts": drafts_out, "franchises": franchises, "best_rookies": best_rookies,
           "seasons_counted": seasons_counted, "n_drafts": len(drafts_out), "n_graded": len(graded), "slot_rates": slot_rates,
           "n_rookie_drafts": sum(1 for c in kinds_by_draft.values() if c["kind"] == "rookie"), "unclassified": unclassified,
           "overall": "value_over_slot" if lens == "value" else "slots", "classes": classes,
           "metric_version": "rc1.2",
           "coverage": ({"picks": len(all_picks), "priced_picks": sum(1 for r in all_picks if r["valued"]),
                         "unpriced_picks": sum(1 for r in all_picks if not r["valued"]),
                         "words": f"{sum(1 for r in all_picks if r['valued'])} of {len(all_picks)} rookie picks are priced by the value feed; "
                                  "an unpriced pick is left out of every value measure and every hit rate, never counted as 0",
                         "grade_min_priced": GRADE_MIN_PRICED, "grade_min_coverage": GRADE_MIN_COVERAGE, "grade_full_coverage": GRADE_FULL_COVERAGE,
                         "threshold_words": (f"a franchise is graded with at least {GRADE_MIN_PRICED} priced picks and at least "
                                             f"{GRADE_MIN_COVERAGE:.0%} of its picks priced; under {GRADE_FULL_COVERAGE:.0%} priced the grade is marked partial")}
                        if lens == "value" else None),
           "hit_words": ("a hit is a pick who is in the top N of his own class today by " + ("dynasty value" if lens == "value" else "points in this league")
                         + ", N the size of that draft's first round (12 in a 12-team league)"
                         + ("; the hit rate is hits over the picks the value feed prices (an unpriced pick is neither a hit nor a miss)" if lens == "value" else "")
                         + ". A class is only ever ranked against itself: "
                           "a one-year-old class and a six-year-old one are shown side by side, never pooled without saying so. "
                           "A first-round hit kept its value; a later-round hit beat its cost — the two are counted apart."),
           "scope_words": "records are per franchise (the roster); where a roster changed hands each manager's own picks are shown, "
                          "and a predecessor's picks are not counted as the current manager's",
           "lens_words": ("each pick's dynasty value today (DynastyProcess, the league's flavour): his place among his class's priced picks by "
                          "that value against his place among them by pick number; a player the feed does not list is unpriced and left out, "
                          "never counted as 0. Points in this league since the draft are shown beside it." if lens == "value" else
                          "each pick's points in this league from the draft's season through the newest season with player points: "
                          "his place in his class by those points against his pick number (no value feed loaded)"),
           "basis_words": "slots = pick number − place in the class by the lens; positive is a steal; a hit is a top-N place with N the first round's size; "
                          "franchises are graded (the roster, across managers), named by their team today. Every measure is per pick, so a franchise "
                          "that traded picks away is not punished for having fewer; the grade is by slots (drafting against the slot held), and the "
                          "haul per pick and the hit rate, which reward early picks, are ranked beside it"}
    if not drafts_out:
        out["reason"] = "no_rookie_draft"
        out["words"] = "This league's chain has no rookie draft to grade."
    elif not graded:
        out["reason"] = "no_points"
        out["words"] = "The rookie drafts cannot be graded: Sleeper carried no player points for their seasons and no value feed is loaded."
    else:
        top = franchises[0] if n_graded_fr else None
        br = best_rookies[0] if best_rookies else None
        haul = next((x for x in franchises if x.get("rank_by_value_per_pick") == 1), None)
        hits = next((x for x in franchises if x.get("rank_by_hit_rate") == 1), None)
        n = len(graded)
        out["words"] = (f"{n} rookie draft{'s' if n != 1 else ''}, graded by what each pick is worth today. " if lens == "value" else
                        f"{n} rookie draft{'s' if n != 1 else ''}, graded by points in this league, {_seasons_words(seasons_counted)}. ")
        if top is None:
            out["words"] += (f"No franchise is graded: none has {GRADE_MIN_PRICED} priced picks and {GRADE_MIN_COVERAGE:.0%} of its picks priced. ")
        elif lens == "value" and top.get("avg_value_over_slot") is not None:
            out["words"] += f"Best overall: {top['team_name']} ({top['avg_value_over_slot']:+,.0f} of value over the slot per pick). "
        out["words"] += (f"Best value per pick: {haul['team_name']} ({haul['value_per_pick']:,.0f}). " if haul else "")
        out["words"] += (f"Best hit rate: {hits['team_name']} ({hits['hit_rate'] * 100:.0f}%). " if hits else "")
        slot_top = min((x for x in franchises if x["grade_status"] != "withheld"), key=lambda x: x["rank_by_slots"], default=None)
        if slot_top and slot_top.get("avg_slots") is not None:
            out["words"] += f"Best against the slot: {slot_top['team_name']} ({slot_top['avg_slots']:+.1f}). "
        if br:
            out["words"] += f"Best rookie drafted: {br['player_name']} ({br['season']}, pick {br['pick_no']})."
        if lens == "value" and out["coverage"]["unpriced_picks"]:
            out["words"] += f" {out['coverage']['priced_picks']} of {out['coverage']['picks']} picks are priced; the rest are unpriced, not 0."
    return out


def _tenures(ordered: list[dict]) -> dict[int, list[dict]]:
    """roster_id → who managed it, oldest first: ``[{user_id, name, seasons: [..]}]`` from each season's rosters in
    the chain (a season whose roster has no owner is skipped; a manager who left and came back has two entries)."""
    out: dict[int, list[dict]] = defaultdict(list)
    for rec in ordered:
        season = _int(rec["league"].get("season")) or 0
        names = DI._names(rec.get("users") or [])
        for r in rec.get("rosters") or []:
            rid = _int(r.get("roster_id"))
            uid = str(r.get("owner_id") or "")
            if rid is None or not uid:
                continue
            t = out[rid]
            if t and t[-1]["user_id"] == uid:
                t[-1]["seasons"].append(season)
            else:
                t.append({"user_id": uid, "name": names.get(uid, {}).get("display_name") or f"Manager {uid[-4:]}", "seasons": [season]})
    return dict(out)


def _hit_tally(rows: list[dict]) -> dict:
    """Picks and hits, the first round apart from the later rounds (a first-round hit kept its value; a later one
    beat its cost)."""
    r1 = [r for r in rows if r["round"] == 1]
    later = [r for r in rows if r["round"] != 1]
    n = len(rows)
    hits = sum(1 for r in rows if r["hit"])
    judged = [r for r in rows if r["hit"] is not None]            # value lens: the priced picks; points lens: every pick
    value_lens = any(r.get("value_status") for r in rows)
    return {"picks": n, "hits": hits, "hit_rate": _round(hits / len(judged), 3) if judged else None,
            "priced_picks": len(judged) if value_lens else None, "unpriced_picks": (n - len(judged)) if value_lens else None,
            "r1_priced": sum(1 for r in r1 if r["hit"] is not None) if value_lens else None,
            "later_priced": sum(1 for r in later if r["hit"] is not None) if value_lens else None,
            "r1_picks": len(r1), "r1_hits": sum(1 for r in r1 if r["hit"]),
            "later_picks": len(later), "later_hits": sum(1 for r in later if r["hit"])}


def _franchise_breakdown(rid: int, rows: list[dict], tenure: list[dict], newest_season: int) -> dict:
    """A franchise's rookie picks by class year and by the manager who made them."""
    by_class = []
    for season in sorted({r["season"] for r in rows}):
        mine = [r for r in rows if r["season"] == season]
        by_class.append({"season": season, "class_age_years": newest_season - season, **_hit_tally(mine),
                         "managers": sorted({r["manager_name"] for r in mine if r["manager_name"]}),
                         "hit_players": [{"player_name": r["player_name"], "round": r["round"], "pick_no": r["pick_no"], "rank": r["rank"]}
                                         for r in mine if r["hit"]]})
    current = tenure[-1] if tenure else None
    by_manager = []
    seen: set[str] = set()
    for t in tenure:
        if t["user_id"] in seen:
            continue
        seen.add(t["user_id"])
        seasons = sorted(s for x in tenure if x["user_id"] == t["user_id"] for s in x["seasons"])
        mine = [r for r in rows if r["user_id"] == t["user_id"]]
        by_manager.append({"user_id": t["user_id"], "name": t["name"], "seasons": seasons, "current": bool(current and current["user_id"] == t["user_id"]),
                           **_hit_tally(mine), "classes": sorted({r["season"] for r in mine})})
    others = [r for r in rows if r["user_id"] not in seen]          # a pick made by someone who never held the roster (a co-owner, the commissioner)
    if others:
        by_manager.append({"user_id": None, "name": "another account", "seasons": [], "current": False, **_hit_tally(others),
                           "classes": sorted({r["season"] for r in others})})
    cur = next((m for m in by_manager if m["current"]), None)
    return {"by_class": by_class, "by_manager": by_manager, "changed_hands": len({t["user_id"] for t in tenure}) > 1,
            "tenures": [{"name": t["name"], "user_id": t["user_id"], "seasons": t["seasons"]} for t in tenure],
            "current_manager": cur, "later_picks": len([r for r in rows if r["round"] != 1]),
            "later_hits": sum(1 for r in rows if r["round"] != 1 and r["hit"])}


def _seasons_words(seasons: list[int]) -> str:
    if not seasons:
        return "no season"
    return str(seasons[0]) if len(seasons) == 1 else f"{seasons[0]}–{seasons[-1]}"


def _ordinal(n: int) -> str:
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def _slot_bucket(rnd: int | None, pick_no: int | None, r1_size: int) -> str:
    """Which part of the draft a pick came from: the top half of round 1 (``r1a``), the rest of round 1 (``r1b``),
    then ``r2``, ``r3``, ... — the going rate of a slot is the average value today of the picks from its bucket.
    Round 1 is split only when it has 8 or more picks."""
    rnd = rnd or ((((pick_no or 1) - 1) // max(1, r1_size)) + 1)
    if rnd == 1 and r1_size >= 8:    # a first round worth splitting; a small league's round 1 is one bucket
        return "r1a" if (pick_no or 1) <= r1_size / 2 else "r1b"
    return f"r{rnd}"


def _slot_bucket_label(b: str) -> str:
    return {"r1a": "top half of round 1", "r1b": "rest of round 1"}.get(b, f"round {b[1:]}")


def _slot_bucket_order(b: str) -> tuple:
    return (1, 0) if b == "r1a" else (1, 1) if b == "r1b" else (_int(b[1:]) or 99, 0)


def _grade(rank: int, n: int) -> str:
    """A letter by rank among the league's drafters (quintiles; the top always A, the bottom always D or lower)."""
    if n <= 1:
        return "A"
    q = (rank - 1) / (n - 1)
    return "A" if q < 0.2 else "B" if q < 0.4 else "C" if q < 0.6 else "D" if q < 0.8 else "F"


# ------------------------------------------------------------------------------------------------ the pick chains
PRICE_WORDS = {"exact": "the source's value for this slot", "tier": "the source's value for this third of the round",
               "range": "the lowest and highest value the source gives this round: the slot is not confirmed",
               "round": "the source's value for the round as a whole", "unpriced": "the source lists no value for this pick"}
PICK_SOURCE_WORDS = ("Pick ownership is read from Sleeper's trades, traded-pick rows and draft picks, in the shapes its "
                     "documentation gives; it has not been checked against a live league's records from here.")


def pick_context(league: Mapping, rosters: list, chain: list[dict], transactions: list, *,
                 traded_picks: list | None = None, traded_picks_read: bool = False, season_drafts: list | None = None,
                 prior_transactions: Mapping[str, list] | None = None,
                 rookie_season_of: Callable[[str], int | None] | None = None) -> dict:
    """What the trades' picks are read against, through ``pick_inventory`` (nothing fetched here):

    ``{chains: {key: pick_chains' entry}, inventory, tx: {transaction_id: {season, week, league_id}}, keys,
    traded_picks_read, prior_seasons_read, ambiguous_seasons, partial}``

    * ``chain``: ``draft_intel.fetch_chain``'s records (any order) — their drafts and picks give the selections
      (``pick_inventory.exercised``, each season against that season's rosters). ``season_drafts``: this season's
      draft objects from the single-draft call (they add the order by roster), by ``draft_id``. A season with several
      drafts is read from its one rookie draft (``draft_class``); when that does not single one out the season's
      selections are not linked (``ambiguous_seasons``) rather than matched to the wrong draft.
    * ``transactions``: this season's; ``prior_transactions``: league id → an earlier season's, for the picks whose
      history began before this season. A change of owner no trade here explains leaves the chain ``partial``.
    * ``traded_picks``: Sleeper's rows (None / ``traded_picks_read`` False: not read — the holder of an unspent pick
      is then only as of the last trade read)."""
    season = _int(league.get("season")) or 0
    ordered = sorted((c for c in chain or [] if isinstance(c.get("league"), Mapping)), key=lambda c: _int(c["league"].get("season")) or 0)
    kinds = DC.classify_chain(ordered, rookie_season_of=rookie_season_of) if ordered else {}
    better = {str(d.get("draft_id") or ""): d for d in season_drafts or [] if isinstance(d, Mapping)}
    done: list[dict] = []
    ambiguous: list[int] = []
    cur_drafts: list[dict] = []
    cur_picks: dict[str, list] = {}
    rookie_rounds = 0
    for rec in ordered:
        rseason = _int(rec["league"].get("season")) or 0
        picks_by = rec.get("picks") or {}
        ds = [{**d, **better.get(str(d.get("draft_id") or ""), {})} for d in rec.get("drafts") or [] if isinstance(d, Mapping)]
        for d in ds:
            if kinds.get(str(d.get("draft_id") or ""), {}).get("kind") == "rookie":
                rookie_rounds = max(rookie_rounds, _int((d.get("settings") or {}).get("rounds")) or 0)
        if rseason == season:
            cur_drafts, cur_picks = ds, dict(picks_by)
        held = [d for d in ds if picks_by.get(str(d.get("draft_id") or ""))]
        if len(held) > 1:
            rk = [d for d in held if kinds.get(str(d.get("draft_id") or ""), {}).get("kind") == "rookie"]
            if len(rk) != 1:
                ambiguous.append(rseason)
                continue
            held = rk
        done += PI.exercised(held, picks_by, rec.get("rosters") or rosters, traded_picks)
    prior = {str(k): list(v or []) for k, v in (prior_transactions or {}).items()}
    season_of = {str(c["league"].get("league_id") or ""): _int(c["league"].get("season")) for c in ordered}
    tx: dict[str, dict] = {}
    all_tx: list[dict] = []
    for lid, rows in [*prior.items(), (str(league.get("league_id") or ""), list(transactions or []))]:
        for t in rows:
            if not isinstance(t, Mapping):
                continue
            all_tx.append(t)
            tx[str(t.get("transaction_id") or "")] = {"season": season_of.get(lid, season if lid == str(league.get("league_id") or "") else None),
                                                      "week": _int(t.get("leg")), "league_id": lid}
    assets = [a for t in transactions or [] if isinstance(t, Mapping) for a in PI.trade_assets(t)]
    keys = sorted({a["key"] for a in assets})
    rounds = max([_int((league.get("settings") or {}).get("draft_rounds")) or 0, rookie_rounds]
                 + [a["round"] for a in assets] + [_int(t.get("round")) or 0 for t in traded_picks or [] if isinstance(t, Mapping)])
    inv = PI.inventory(league, rosters, traded_picks or [], cur_drafts, cur_picks, rounds=rounds or None)
    chains = PI.pick_chains(traded_picks or [], all_tx, done, keys=keys)
    chains = {k: chains[k] for k in keys}
    return {"chains": chains, "inventory": inv, "tx": tx, "keys": keys, "season": season,
            "traded_picks_read": bool(traded_picks_read),
            "prior_seasons_read": sorted(s for lid in prior if (s := season_of.get(lid)) is not None),
            "ambiguous_seasons": sorted(ambiguous),
            "partial": [k for k in keys if chains[k]["history"] == "partial"]}


def _ownership_periods(led: Ledger, sid: str) -> list[tuple[int, list[tuple[int, float, bool | None]]]]:
    """A player's stays in this league's matchups, oldest first: (roster, its consecutive weeks). A roster he left and
    came back to has two stays."""
    all_weeks = sorted({w for rows in led.rows.values() for (w, _p, _s) in rows})
    at = {w: i for i, w in enumerate(all_weeks)}
    spans = []
    for rid in led.rosters_of(sid):
        run: list = []
        for row in sorted(led.rows[(rid, str(sid))]):
            if run and at[row[0]] != at[run[-1][0]] + 1:
                spans.append((rid, run))
                run = []
            run.append(row)
        if run:
            spans.append((rid, run))
    return sorted(spans, key=lambda x: (x[1][0][0], x[0]))


def _arrival(transactions: list, sid: str, rid: int, week: int) -> str | None:
    """How a player came to a roster by ``week``: the latest move that added him there — trade | waiver | free_agent."""
    best = None
    for t in transactions or []:
        if str(t.get("status") or "complete") != "complete":
            continue
        if _int((t.get("adds") or {}).get(str(sid))) == rid and (_int(t.get("leg")) or 0) <= week:
            if best is None or (_int(t.get("leg")) or 0) >= (_int(best.get("leg")) or 0):
                best = t
    return str(best.get("type") or "") or None if best is not None else None


def _pick_chain_view(asset: Mapping, ctx: Mapping, names: Mapping[int, dict], led: Ledger, players: Mapping, transactions: list,
                     value_of: Callable[[str], float | None] | None, price: Mapping | None, inv_pick: Mapping | None,
                     status: str, through: int | None) -> dict:
    """One traded pick's chain for the screen, in order: where it began, every change of owner (a trade that was
    read, or a change nothing read explains), and its end — the selection with the player's stays, or its holder."""
    def team(rid: int | None) -> str | None:
        return None if rid is None else names.get(rid, {}).get("team_name") or f"Team {rid}"

    key = asset["key"]
    ch = ctx["chains"][key]
    season, rnd, orig = ch["season"], ch["round"], ch["original_roster_id"]
    word = f"{season} {PI.round_word(rnd)}"
    steps: list[dict] = [{"kind": "origin", "roster_id": orig, "team_name": team(orig), "words": f"{team(orig)}'s own {word}"}]
    hops = list(ch["hops"])
    gaps = {(g["after"], g["before"]): g for g in ch["gaps"]}
    for a, b in zip(ch["owners"], ch["owners"][1:], strict=False):
        hop = next((h for h in hops if (h["from_roster_id"], h["to_roster_id"]) == (a, b)), None)
        if hop is not None:
            hops.remove(hop)
            when = ctx["tx"].get(str(hop["transaction_id"] or ""), {})
            this = hop["transaction_id"] == asset["transaction_id"] and (a, b) == (asset["from_roster_id"], asset["to_roster_id"])
            wk = f"week {when.get('week')}" if when.get("week") is not None else "an undated week"
            at = f"{wk} of {when['season']}" if (when.get("season") is not None and when["season"] != ctx["season"]) else wk
            steps.append({"kind": "trade", "transaction_id": hop["transaction_id"], "season": when.get("season"), "week": when.get("week"),
                          "from_roster_id": a, "from_team_name": team(a), "to_roster_id": b, "to_team_name": team(b), "this_trade": this,
                          "words": f"{'This trade' if this else 'Traded'}, {at}: {team(a)} to {team(b)}"})
        else:
            g = gaps.get((a, b), {"direct": False})
            steps.append({"kind": "unread", "from_roster_id": a, "from_team_name": team(a), "to_roster_id": b, "to_team_name": team(b),
                          "direct": bool(g.get("direct")),
                          "words": (f"{team(a)} to {team(b)}: Sleeper's pick record says so, but the trade itself is in no transaction that was read"
                                    if g.get("direct") else
                                    f"{team(a)} to {team(b)}: how it got there is in no transaction that was read (other owners may sit between them)")})
    holder = ch["owner_roster_id"]
    sel = ch["selection"]
    out: dict = {"key": key, "history": ch["history"], "owners": [{"roster_id": r, "team_name": team(r)} for r in ch["owners"]],
                 "holder_roster_id": holder, "holder_team_name": team(holder), "selection": None, "periods": [], "contribution": None,
                 "prior_seasons_read": list(ctx["prior_seasons_read"]), "traded_picks_read": bool(ctx["traded_picks_read"])}
    out["history_words"] = {
        "untraded": "It has not changed hands.",
        "complete": "Every change of owner is a trade that was read.",
        "partial": ("Part of its history was not read: a change of owner is in no transaction of "
                    + (f"this season or {_seasons_words(ctx['prior_seasons_read'])}" if ctx["prior_seasons_read"] else "this season")
                    + ", so the chain is partial and nothing is filled in.")}[ch["history"]]
    if sel is not None:
        sid = str(sel["player_id"])
        by = _int(sel.get("roster_id"))
        v = value_of(sid) if value_of is not None else None
        out["selection"] = {"sleeper_player_id": sid, "player_name": player_name(players, sid), "position": player_position(players, sid),
                            "season": season, "round": rnd, "pick_no": sel.get("pick_no"), "slot": sel.get("slot"),
                            "roster_id": by, "team_name": team(by),
                            "dynasty_value": _round(v, 0) if v is not None else None, "priced": (v is not None) if value_of is not None else None}
        steps.append({"kind": "selection", "roster_id": by, "team_name": team(by), "sleeper_player_id": sid,
                      "words": f"Exercised: {team(by)} selected {player_name(players, sid)} ({player_position(players, sid)}) "
                               f"with pick {sel.get('pick_no')} of the {season} draft"})
        this_season = season == ctx["season"]
        if not this_season:
            out["contribution"] = {"available": False, "reason": "other_season",
                                   "words": f"Selected in {season}: this recap reads {ctx['season']}'s weeks only."}
        elif not led.any_points:
            out["contribution"] = {"available": False, "reason": "no_player_points", "words": "Sleeper carried no player points for these weeks."}
        else:
            first = True
            for rid, run in _ownership_periods(led, sid):
                known = all(s is not None for (_w, _p, s) in run)
                w0, w1 = run[0][0], run[-1][0]
                via = "drafted" if (first and rid == by) else (_arrival(transactions, sid, rid, w0) or "unknown")
                row = {"roster_id": rid, "team_name": team(rid), "selecting_team": rid == by, "via": via, "first_week": w0, "last_week": w1,
                       "weeks_rostered": len(run), "rostered_points": _round(sum(p for (_w, p, _s) in run)),
                       "starts": sum(1 for (_w, _p, s) in run if s) if known else None,
                       "starter_points": _round(sum(p for (_w, p, s) in run if s)) if known else None,
                       "bench_points": _round(sum(p for (_w, p, s) in run if not s)) if known else None,
                       "still_there": through is not None and w1 == through}
                span = f"week {w0}" if w0 == w1 else f"weeks {w0}–{w1}"
                row["words"] = (f"{team(rid)}, {span} ({ {'drafted': 'drafted him', 'trade': 'by trade', 'waiver': 'by waiver claim', 'free_agent': 'as a free agent'}.get(via, 'arrival not recorded')}): "
                                + (f"{row['starts']} start{'s' if row['starts'] != 1 else ''}, {row['starter_points']} points in the lineup, {row['bench_points']} on the bench"
                                   if known else f"{row['rostered_points']} points while rostered; who started was not carried"))
                out["periods"].append(row)
                steps.append({"kind": "ownership", **row})
                first = False
            mine = [r for r in out["periods"] if r["selecting_team"]]
            known = all(r["starts"] is not None for r in mine) and led.any_starters
            n_starts = sum(r["starts"] for r in mine) if known else None
            sp = _round(sum(r["starter_points"] for r in mine)) if known else None
            bp = _round(sum(r["bench_points"] for r in mine)) if known else None
            rp = _round(sum(r["rostered_points"] for r in mine))
            n_weeks = sum(r["weeks_rostered"] for r in mine)
            head = f"For {team(by)}, who selected him: "
            if not mine:
                words = f"He was never on {team(by)}'s roster in a scored week."
            elif not known:
                words = head + f"{rp} points while rostered; who started was not carried."
            elif n_starts:
                words = head + f"{n_starts} start{'s' if n_starts != 1 else ''} and {sp} points in its lineup, regular season through week {through}."
            else:
                words = head + (f"no start in {n_weeks} week{'s' if n_weeks != 1 else ''} on its roster ({bp} points on its bench, which did not count), "
                                f"regular season through week {through}.")
            out["contribution"] = {
                "available": True, "roster_id": by, "team_name": team(by), "basis": "starters" if known else "rostered",
                "weeks_rostered": n_weeks, "starts": n_starts, "starter_points": sp, "bench_points": bp, "rostered_points": rp,
                "through_week": through, "moved_on": any(not r["selecting_team"] for r in out["periods"]), "words": words}
        out["end"] = "selection"
        out["counted_as"] = "player"
    elif status == "unspent":
        slot = inv_pick.get("slot") if inv_pick else None
        steps.append({"kind": "unspent", "roster_id": holder, "team_name": team(holder), "slot": slot,
                      "slot_status": (inv_pick or {}).get("slot_status", "unresolved"),
                      "holder_confirmed": bool(ctx["traded_picks_read"]),
                      "words": (f"Unspent: held by {team(holder)}" + ("" if ctx["traded_picks_read"] else " as of the last trade read (Sleeper's pick records were not read)")
                                + (f", slot {slot}" if slot is not None else "; its slot is not set yet") + ".")})
        out["end"] = "unspent"
        out["counted_as"] = "pick"
    else:
        why = ("several_drafts" if season in ctx["ambiguous_seasons"] else "selection_not_matched") if status == "exercised" else "status_unknown"
        steps.append({"kind": "selection_unknown", "reason": why, "roster_id": holder, "team_name": team(holder),
                      "words": {"several_drafts": f"Exercised, but {season} had several drafts and it is not established which one this pick belonged to: no selection is linked.",
                                "selection_not_matched": "Its draft has been held, but no selection could be matched to this pick (the draft's picks or its order by roster were not available): what it became is not linked.",
                                "status_unknown": "Whether its draft has been held could not be read."}[why]})
        out["end"] = "unknown"
        out["counted_as"] = None
    out["price"] = dict(price) if price else None
    out["steps"] = steps
    return out



GRADE_MIN_PRICED = 3            # a franchise's rookie-draft grade needs at least this many priced picks …
GRADE_MIN_COVERAGE = 1 / 3      # … and this share of its picks priced; under either the grade is withheld
GRADE_FULL_COVERAGE = 2 / 3     # under this share priced the grade is given and marked partial


REPLACEMENT_UNAVAILABLE = {"available": False, "reason": "displaced_starter_unknown",
                           "words": "Replacement impact is not available: the weekly matchups say who started, not who would have started "
                                    "in his place, so the points an acquired player added over the starter he displaced cannot be supported."}


def trades(league: Mapping, rosters: list, users: list, weeks: Mapping[int, list], transactions: list, players: Mapping,
           value_of: Callable[[str], float | None] | None = None,
           pick_price_of: Callable[[Mapping], Mapping] | None = None,
           values_as_of: Mapping | None = None, picks: Mapping | None = None) -> dict:
    """Every trade, each side read four ways that are never added together:

    * **immediate return** — what the players a side received did for it from the trade's week on: starts, the
      points that counted in its lineup (``starter_points``), and every point while on its roster, bench included
      (``rostered_points``). None where Sleeper carried no player points / no starters, never 0.
    * **market value** (dynasty and keeper leagues only, with a value feed): today's price of the players received,
      dated, with its source and format. A player the feed does not list is *unpriced*. A redraft league's trades
      carry no dynasty price at all.
    * **picks** — as Sleeper's transaction carries them (``pick_inventory.trade_assets``): season, round, the roster
      the pick originally belonged to (two firsts in one deal are told apart by it, and labelled with its team), its
      previous owner and its new one. The status is the pick inventory's: *unspent* while its draft is ahead (priced
      by ``pick_price_of`` — ``pick_inventory.price``: exact / tier / range / round, else unpriced, never 0);
      *exercised* once a selection exists. ``chain`` (``_pick_chain_view``) carries the rest: every owner, the
      selection, the player's stays. ``resolution`` is the selection's summary (None while unspent or not linked).
    * **picks_return** — per side, apart from everything else: what the exercised picks it received and used itself
      became (the selections' starts and lineup points for that side). It is in no other total: the immediate
      return counts the players traded, the market value the players traded and the unspent picks' estimates; the
      player a pick became is counted once, as that player, here.
    * **unresolved** — everything on a side that keeps the deal open: unspent picks, exercised picks (their return
      is shown in the chain, apart from the totals the verdict compares), unpriced players.

    ``picks``: ``pick_context``'s answer (built from this season's trades alone when not given).

    No overall winner is named while anything on either side is unresolved. The points lead is a fact about the
    weeks played and is reported as that (``points_leader``); in a redraft league, where a deal holds only players,
    it is the verdict so far."""
    names = team_names(rosters, users)
    ltype = league_type(league)
    priced = ltype != "redraft" and value_of is not None
    _int(league.get("season")) or 0
    led = Ledger(weeks)
    scored = sorted(int(w) for w, ms in weeks.items() if ms)
    through = max(scored) if scored else None
    ctx = picks if picks is not None else pick_context(league, rosters, [], transactions)
    inv = ctx["inventory"]
    inv_by_key = {p["key"]: p for p in inv.get("picks", [])}
    reg = regular_weeks(league, weeks)                      # the chain's lineup contribution: the MVP's window
    led_reg = Ledger(reg)
    reg_through = max(reg) if reg else None
    pick_names = {rid: n.get("team_name") or f"Team {rid}" for rid, n in names.items()}
    out_rows = []
    per_team: dict[int, int] = defaultdict(int)
    for t in transactions:
        if str(t.get("type") or "") != "trade" or str(t.get("status") or "complete") != "complete":
            continue
        leg = _int(t.get("leg")) or 0
        sides: dict[int, dict] = {}
        for rid in t.get("roster_ids") or []:
            rid = _int(rid)
            if rid is not None:
                sides[rid] = {"roster_id": rid, "team_name": names.get(rid, {}).get("team_name", f"Team {rid}"), "players": [], "picks": []}
        drops = {str(sid): _int(rid) for sid, rid in (t.get("drops") or {}).items()}
        for sid, rid in (t.get("adds") or {}).items():
            rid = _int(rid)
            if rid not in sides:
                continue
            tl = led.tally(rid, str(sid), since=leg)
            row = {"sleeper_player_id": str(sid), "player_name": player_name(players, sid), "position": player_position(players, sid),
                   "from_roster_id": drops.get(str(sid)),
                   "starts_since": tl["starts"], "starter_points_since": tl["starter_points"],
                   "rostered_points_since": tl["rostered_points"], "weeks_rostered_since": tl["weeks_rostered"] if led.any_points else None,
                   "last_week_on_roster": tl["last_week"],
                   "still_on_roster": (tl["last_week"] == through) if (led.any_points and through is not None and through >= leg) else None}
            if priced:
                v = value_of(str(sid))
                row["dynasty_value"] = _round(v, 0) if v is not None else None
                row["priced"] = v is not None
            sides[rid]["players"].append(row)
        for a in PI.trade_assets(t):
            rid = a["to_roster_id"]
            if rid not in sides:
                continue
            key, pseason, orig = a["key"], a["season"], a["original_roster_id"]
            ch = ctx["chains"].get(key)
            inv_pick = inv_by_key.get(key)
            if ch is not None and ch["status"] == "exercised":
                status = "exercised"
            elif inv_pick is not None:
                status = "unspent"
            elif inv.get("available") and inv.get("first_unspent_season") is not None:
                status = "exercised" if pseason < inv["first_unspent_season"] else "unspent"
            else:
                status = "unknown"
            shape = {"season": pseason, "round": a["round"], "original_roster_id": orig,
                     "slot": (inv_pick or {}).get("slot"), "slot_status": (inv_pick or {}).get("slot_status", "unresolved")}
            pr = dict(pick_price_of(shape)) if (priced and pick_price_of is not None and status == "unspent") else None
            est = None
            if pr is not None and pr.get("status") != "unpriced" and pr.get("min") is not None:
                est = {"low": pr["min"], "high": pr["max"], "status": pr["status"], "labels": list(pr.get("labels") or []),
                       "basis": PRICE_WORDS.get(pr["status"], "")}
            view = _pick_chain_view(a, ctx, names, led_reg, players, transactions, value_of if priced else None, pr, inv_pick,
                                    status, reg_through) if ch is not None else None
            sel = view["selection"] if view else None
            sides[rid]["picks"].append({
                "key": key, "season": str(pseason), "round": a["round"], "original_roster_id": orig,
                "original_team_name": names.get(orig, {}).get("team_name"),
                "previous_owner_roster_id": a["from_roster_id"], "owner_roster_id": rid,
                "label": PI.label(shape, pick_names), "status": status,
                "slot": shape["slot"], "slot_status": shape["slot_status"],
                "priced": bool(est), "market_estimate": est, "price": pr,
                "counted_as": view["counted_as"] if view else None,          # the pick, or the player it became: never both
                "resolution": ({"sleeper_player_id": sel["sleeper_player_id"], "player_name": sel["player_name"], "position": sel["position"],
                                "pick_no": sel["pick_no"], "roster_id": sel["roster_id"], "team_name": sel["team_name"]} if sel else None),
                "chain": view,
                "status_words": {"unspent": "unspent: its draft is still ahead",
                                 "exercised": (f"exercised: became {sel['player_name']} ({sel['team_name']}'s selection)" if sel
                                               else "exercised: the selection it became could not be linked"),
                                 "unknown": "whether its draft has been held could not be read"}[status]})
        for s in sides.values():
            ps = s["players"]
            known_pts = bool(ps) and led.any_points and (through is None or through >= leg)
            starts = [p["starts_since"] for p in ps]
            s["immediate"] = {
                "available": bool(known_pts), "players": len(ps),
                "starts": sum(x or 0 for x in starts) if (known_pts and all(x is not None for x in starts)) else None,
                "starter_points": _round(sum(p["starter_points_since"] or 0 for p in ps)) if (known_pts and all(p["starter_points_since"] is not None for p in ps)) else None,
                "rostered_points": _round(sum(p["rostered_points_since"] or 0 for p in ps)) if known_pts else None,
                "reason": None if known_pts else ("no_players" if not ps else "no_weeks_since" if led.any_points else "no_player_points")}
            unresolved = [{"kind": f"pick_{p['status']}", "label": p["label"], "verb": "used" if p["resolution"] else "holds",
                           "words": f"{p['label']} ({p['status_words']}" + ("; his return is shown apart, not in the totals compared)" if p["resolution"] else ")")}
                          for p in s["picks"]]
            if priced:
                vals = [p["dynasty_value"] for p in ps if p.get("priced")]
                unpriced = [p["player_name"] for p in ps if not p.get("priced")] + [p["label"] for p in s["picks"] if not p["priced"]]
                est = [p["market_estimate"] for p in s["picks"] if p["priced"]]
                s["market"] = {"available": True, "players_value": _round(sum(vals), 0) if vals else None, "priced_players": len(vals),
                               "pick_estimate_low": _round(sum(e["low"] for e in est), 0) if est else None,
                               "pick_estimate_high": _round(sum(e["high"] for e in est), 0) if est else None,
                               "unpriced": unpriced, "complete": not unpriced and not est}
                unresolved += [{"kind": "player_unpriced", "label": p["player_name"], "words": f"{p['player_name']} (unpriced: the value feed does not list him)"}
                               for p in ps if not p.get("priced")]
            else:
                s["market"] = {"available": False,
                               "reason": "redraft" if ltype == "redraft" else "no_value_feed",
                               "words": ("A redraft league's trades are read on points only: dynasty prices do not apply." if ltype == "redraft"
                                         else "No value feed is loaded, so nothing here is priced.")}
            s["unspent_picks"] = [p for p in s["picks"] if p["status"] == "unspent"]
            # what the exercised picks became, for this side when it made the selection itself — apart from every
            # total above (the pick is not priced once exercised, the player is not among the players traded)
            ex = [p for p in s["picks"] if p["status"] == "exercised"]
            own = [p["chain"]["contribution"] for p in ex if p["resolution"] and p["resolution"]["roster_id"] == s["roster_id"]
                   and (p["chain"]["contribution"] or {}).get("available")]
            full = bool(own) and all(c["starts"] is not None for c in own)
            s["picks_return"] = {"exercised": len(ex), "linked": sum(1 for p in ex if p["resolution"]),
                                 "selected_by_this_side": len(own),
                                 "starts": sum(c["starts"] for c in own) if full else None,
                                 "starter_points": _round(sum(c["starter_points"] for c in own)) if full else None,
                                 "in_totals": False,
                                 "words": "What these picks became is shown in each pick's chain; it is not added to the points or the value above."}
            s["unresolved"] = unresolved
            per_team[s["roster_id"]] += 1
        rows = list(sides.values())
        open_items = [u | {"roster_id": s["roster_id"], "team_name": s["team_name"]} for s in rows for u in s["unresolved"]]
        # the points lead: starter points when Sleeper said who started, and only between sides that all have a number
        lead_key = "starter_points" if led.any_starters else "rostered_points"
        nums = [s["immediate"][lead_key] for s in rows]
        points_leader = None
        if len(rows) >= 2 and all(n is not None for n in nums):
            best = max(nums)
            if sum(1 for n in nums if n == best) == 1:
                points_leader = rows[nums.index(best)]["roster_id"]
        value_leader = None
        if priced and len(rows) >= 2 and all(s["market"]["complete"] and s["market"]["players_value"] is not None for s in rows):
            vals = [s["market"]["players_value"] for s in rows]
            if sum(1 for v in vals if v == max(vals)) == 1:
                value_leader = rows[vals.index(max(vals))]["roster_id"]
        complete = not open_items
        winner, verdict = None, None
        if not complete:
            verdict = "No overall winner: " + "; ".join(f"{u['team_name']} {u.get('verb', 'holds')} {u['words']}" for u in open_items[:4]) + ("; …" if len(open_items) > 4 else "") + "."
        elif ltype == "redraft":
            if points_leader is not None and led.any_starters:
                winner = points_leader
                verdict = f"{names.get(winner, {}).get('team_name')} is ahead on points that counted, through week {through}."
            elif points_leader is not None:
                verdict = "Who started is not known, so the lead is by points while rostered and no winner is named."
            else:
                verdict = "No points have been scored since this deal, so there is nothing to compare yet." if not all(n is not None for n in nums) else "Level on points."
        else:
            if points_leader is not None and value_leader is not None and points_leader == value_leader and led.any_starters:
                winner = points_leader
                verdict = f"{names.get(winner, {}).get('team_name')} is ahead on both counts: points that counted since, and market value today."
            elif points_leader is not None and value_leader is not None:
                verdict = (f"Split: {names.get(points_leader, {}).get('team_name')} leads on points since, "
                           f"{names.get(value_leader, {}).get('team_name')} on market value today. No overall winner.")
            else:
                verdict = "No overall winner: the two readings are not both available."
        out_rows.append({"transaction_id": str(t.get("transaction_id") or ""), "week": leg, "created": t.get("created"),
                         "sides": rows, "complete": complete, "unresolved": open_items,
                         "points_basis": lead_key if led.any_points else None,
                         "points_leader_roster_id": points_leader,
                         "points_leader_team_name": names.get(points_leader, {}).get("team_name") if points_leader is not None else None,
                         "value_leader_roster_id": value_leader,
                         "value_leader_team_name": names.get(value_leader, {}).get("team_name") if value_leader is not None else None,
                         "overall_winner_roster_id": winner,
                         "overall_winner_team_name": names.get(winner, {}).get("team_name") if winner is not None else None,
                         "verdict_words": verdict, "through_week": through})
    counts = sorted(({"roster_id": rid, "team_name": names.get(rid, {}).get("team_name"), "trades": n} for rid, n in per_team.items()),
                    key=lambda r: (-r["trades"], r["roster_id"]))
    out = {"available": bool(out_rows), "rows": out_rows, "n": len(out_rows), "by_team": counts, "league_type": ltype,
           "priced": priced, "values_as_of": dict(values_as_of) if (priced and values_as_of) else None,
           "replacement_impact": dict(REPLACEMENT_UNAVAILABLE),
           "picks": {"n": sum(len(s["picks"]) for r in out_rows for s in r["sides"]),
                     "distinct": len({p["key"] for r in out_rows for s in r["sides"] for p in s["picks"]}),
                     "partial": sorted({p["key"] for r in out_rows for s in r["sides"] for p in s["picks"] if p["chain"] and p["chain"]["history"] == "partial"}),
                     "traded_picks_read": bool(ctx["traded_picks_read"]), "prior_seasons_read": list(ctx["prior_seasons_read"]),
                     "ambiguous_seasons": list(ctx["ambiguous_seasons"]), "source_words": PICK_SOURCE_WORDS},
           "n_complete": sum(1 for r in out_rows if r["complete"]), "n_open": sum(1 for r in out_rows if not r["complete"]),
           "basis_words": ("immediate return: the points each side's new players scored in its starting lineup from the trade's week on "
                           "(bench points shown apart)"
                           + ("; market value: today's price of the players received, dated; a pick is unspent, exercised or unpriced, never 0, "
                              "and a pick and the player it became are never both counted; "
                              "no overall winner while anything is unresolved" if ltype != "redraft" else
                              "; a redraft league's trades carry no dynasty price"))}
    if not out_rows:
        out["words"] = "No trade this season."
    else:
        out["words"] = f"{len(out_rows)} trade{'s' if len(out_rows) != 1 else ''} this season" + (f"; the most active: {counts[0]['team_name']} ({counts[0]['trades']})." if counts else ".")
        if out["n_open"]:
            out["words"] += f" {out['n_open']} still open: a pick or an unpriced player keeps it from being settled."
    return out


def _pick_position(pick: Mapping, players: Mapping) -> str:
    """A drafted player's position from the pick's own metadata, kickers and defenses included (the directory when
    the pick carries none)."""
    pos = str((pick.get("metadata") or {}).get("position") or "").upper()
    return pos if pos in POSITIONS else player_position(players, pick.get("player_id"))


def draft_returns(league: Mapping, chain: list[dict], weeks: Mapping[int, list], rosters: list, users: list, players: Mapping) -> dict:
    """A redraft (or keeper) league's draft this season, in hindsight — the rookie-draft grades' counterpart.

    For every pick two numbers that are never mixed: **player production** (``player_points``: his points while on
    any roster in this league, regular season, in this league's scoring) and **what the selecting team used**
    (``team_starter_points`` / ``team_starts``: the points he scored in the starting lineup of the roster that
    drafted him — after a drop or a trade his points are someone else's). The comparison basis is stated and its
    sample shown: a pick is set against the average production of the picks of **the same round of this draft**
    (``over_round``; n = the round's picks). No archived average draft position dated to the draft is held, so none
    is used (``adp.available`` false)."""
    ltype = league_type(league)
    if ltype == "dynasty":
        return {**UNAVAILABLE, "reason": "dynasty", "applies": False}
    lid = str(league.get("league_id") or "")
    rec = next((r for r in chain if str(r["league"].get("league_id") or "") == lid), None)
    adp = {"available": False, "reason": "no_dated_adp",
           "words": "No average draft position dated to this draft is archived, so picks are compared with the same round of this draft instead."}
    base = {"applies": True, "adp": adp, "league_type": ltype}
    drafts = [(d, (rec or {}).get("picks", {}).get(str(d.get("draft_id")), []) or []) for d in ((rec or {}).get("drafts") or [])]
    drafts = [(d, pk) for d, pk in drafts if pk]
    if not drafts:
        return {**UNAVAILABLE, **base, "reason": "no_draft", "words": "Sleeper holds no draft with picks for this season of the league.", "rows": []}
    d, picks = max(drafts, key=lambda x: len(x[1]))
    if str(d.get("type") or "").lower() == "auction":
        return {**UNAVAILABLE, **base, "reason": "auction", "words": "This season's draft was an auction: a pick has a price, not a round, and the by-round comparison does not apply.", "rows": []}
    reg = regular_weeks(league, weeks)
    led = Ledger(reg)
    if not led.any_points:
        return {**UNAVAILABLE, **base, "reason": "no_player_points", "words": "The draft cannot be read in hindsight: Sleeper carried no player points for these weeks.", "rows": []}
    names = team_names(rosters, users)
    n_weeks = len(reg)
    league_total: dict[str, float] = defaultdict(float)
    for (_rid, sid), got in led.rows.items():
        league_total[sid] += sum(p for (_w, p, _s) in got)
    rows = []
    for p in sorted(picks, key=lambda p: _int(p.get("pick_no")) or 0):
        sid = str(p.get("player_id") or "")
        rid = _int(p.get("roster_id"))
        tl = led.tally(rid, sid)
        rows.append({"pick_no": _int(p.get("pick_no")), "round": _int(p.get("round")), "roster_id": rid,
                     "team_name": names.get(rid, {}).get("team_name") if rid is not None else None,
                     "sleeper_player_id": sid, "player_name": DI._player_name(p) if p.get("metadata") else player_name(players, sid),
                     "position": _pick_position(p, players),
                     "player_points": _round(league_total.get(sid, 0.0)), "rostered_anywhere": sid in league_total,
                     "team_starter_points": tl["starter_points"], "team_starts": tl["starts"],
                     "team_rostered_points": tl["rostered_points"], "team_weeks_rostered": tl["weeks_rostered"],
                     "last_week_on_team": tl["last_week"]})
    by_round_rows: dict[int, list[dict]] = defaultdict(list)
    for r in rows:
        if r["round"] is not None:
            by_round_rows[r["round"]].append(r)
    by_round = []
    for rnd, rs in sorted(by_round_rows.items()):
        n = len(rs)
        avg = sum(r["player_points"] or 0 for r in rs) / n
        sp = [r["team_starter_points"] for r in rs]
        for r in rs:
            r["round_avg_player_points"], r["round_sample"] = _round(avg), n
            r["over_round"] = _round((r["player_points"] or 0) - avg)
        by_round.append({"round": rnd, "picks": n, "avg_player_points": _round(avg),
                         "avg_team_starter_points": _round(sum(x or 0 for x in sp) / n) if all(x is not None for x in sp) else None,
                         "avg_team_starts": _round(sum(r["team_starts"] or 0 for r in rs) / n, 1) if all(r["team_starts"] is not None for r in rs) else None,
                         "best": max(rs, key=lambda r: r["player_points"] or 0)["player_name"]})
    n_rounds = max(by_round_rows, default=0)
    skill = [r for r in rows if r["position"] not in ("K", "DEF") and r.get("over_round") is not None]
    steals = sorted(skill, key=lambda r: (-r["over_round"], r["pick_no"] or 0))[:5]
    half = max(1, n_rounds // 2)
    disappointments = sorted((r for r in skill if (r["round"] or 99) <= half), key=lambda r: (r["over_round"], r["pick_no"] or 0))[:5]
    regular = max(1, -(-n_weeks // 2))                # half the scored regular-season weeks, rounded up
    late = None
    if led.any_starters:
        late = sorted((r for r in rows if (r["round"] or 0) > half and (r["team_starts"] or 0) >= regular and r["position"] not in ("K", "DEF")),
                      key=lambda r: (-(r["team_starts"] or 0), -(r["team_starter_points"] or 0)))[:TOP_N]
    by_manager = []
    for rid, n in names.items():
        mine = [r for r in rows if r["roster_id"] == rid]
        if not mine:
            continue
        sp = [r["team_starter_points"] for r in mine]
        by_manager.append({"roster_id": rid, **n, "picks": len(mine),
                           "player_points": _round(sum(r["player_points"] or 0 for r in mine)),
                           "team_starter_points": _round(sum(x or 0 for x in sp)) if all(x is not None for x in sp) else None,
                           "team_starts": sum(r["team_starts"] or 0 for r in mine) if all(r["team_starts"] is not None for r in mine) else None,
                           "over_round": _round(sum(r["over_round"] or 0 for r in mine)),
                           "avg_over_round": _round(sum(r["over_round"] or 0 for r in mine) / len(mine)),
                           "best_pick": max(mine, key=lambda r: r["over_round"] or 0), "worst_pick": min(mine, key=lambda r: r["over_round"] or 0)})
    by_manager.sort(key=lambda m: (-(m["over_round"] or 0), m["roster_id"]))
    for i, m in enumerate(by_manager, 1):
        m["rank"] = i
    out = {"available": True, **base, "draft_id": str(d.get("draft_id") or ""), "season": _int(league.get("season")),
           "rounds": n_rounds, "picks": len(rows), "weeks": n_weeks, "basis": "starters" if led.any_starters else "rostered",
           "rows": rows, "by_round": by_round, "steals": steals, "disappointments": disappointments,
           "late_round_starters": late, "late_round_from": half + 1, "regular_starter_weeks": regular, "by_manager": by_manager,
           "baseline_words": (f"Compared with the same round of this draft: a pick's production minus the average of the picks made in his round "
                              f"(sample: the round's {len(by_round_rows.get(1, [])) or 'n'} picks, one season). Kickers and defenses are left out of the steals and the disappointments."),
           "production_words": "Production: the player's points while on any roster in this league, regular season, this league's scoring "
                               "(a week as a free agent is not in Sleeper's matchups).",
           "used_words": ("Used: the points he scored in the starting lineup of the team that drafted him." if led.any_starters else
                          "Used: not known — Sleeper did not carry who started; his points while on the drafting roster, bench included, are shown instead."),
           "late_words": (f"A later-round pick (round {half + 1} on; kickers and defenses left out) who started for the team that drafted him in at least {regular} of the {n_weeks} weeks scored."
                          if led.any_starters else "Who became a regular starter is not known: Sleeper did not carry who started.")}
    if steals:
        s0 = steals[0]
        out["words"] = (f"The {out['season']} draft in hindsight, {n_weeks} week{'s' if n_weeks != 1 else ''} in: the steal is {s0['player_name']} "
                        f"(round {s0['round']}, {s0['team_name']}), {s0['over_round']:+.1f} points on the average pick of his round.")
        if by_manager:
            out["words"] += f" Best draft against its rounds: {by_manager[0]['team_name']} ({by_manager[0]['over_round']:+.1f})."
    else:
        out["words"] = f"The {out['season']} draft in hindsight."
    return out


def shame(league: Mapping, st: Mapping, weeks: Mapping[int, list], rosters: list, players: Mapping) -> dict:
    if not st.get("available"):
        return {**UNAVAILABLE, "reason": "no_weeks"}
    g = games(league, weeks)
    name = {r["roster_id"]: r["team_name"] for r in st["rows"]}

    def row(x: Mapping) -> dict:
        return {"roster_id": x["roster_id"], "team_name": name.get(x["roster_id"]), "week": x["week"], "points": x["points"],
                "opponent_team_name": name.get(x["opponent_roster_id"]), "opponent_points": x["opponent_points"], "margin": x["margin"]}
    losses = [x for x in g if x["result"] == "L"]
    wins = [x for x in g if x["result"] == "W"]
    out = {"available": True, "worst_week": row(min(g, key=lambda x: x["points"])),
           "heaviest_loss": row(min(losses, key=lambda x: x["margin"])) if losses else None,
           "robbed": row(max(losses, key=lambda x: x["points"])) if losses else None,
           "luckiest_win": row(min(wins, key=lambda x: x["points"])) if wins else None,
           "robbed_rows": [row(x) for x in sorted(losses, key=lambda x: -x["points"])[:5]]}
    # points left on the bench: the best legal lineup from the players' points against the starters' total
    reg = regular_weeks(league, weeks)
    slots = [str(s) for s in league.get("roster_positions") or []]
    bench: dict[int, float] = defaultdict(float)
    counted = False
    for _w, ms in reg.items():
        for m in ms:
            pp = m.get("players_points") or {}
            starters = [str(s) for s in (m.get("starters") or []) if s and str(s) != "0"]
            if not pp or not starters or not slots:
                continue
            counted = True
            actual = sum(_f(pp.get(s)) for s in starters)
            ps = [LU.Player(id=str(sid), position=player_position(players, sid) if player_position(players, sid) != OTHER else None,
                            value=_f(v)) for sid, v in pp.items()]
            try:
                best = LU.solve(ps, slots, margins=False).total
            except Exception:  # noqa: BLE001 - a slot set the solver cannot model: no bench number for this league
                counted = False
                break
            bench[_int(m.get("roster_id"))] += max(0.0, best - actual)
        if not counted:
            break
    if counted and bench:
        rows = sorted(({"roster_id": rid, "team_name": name.get(rid), "left_on_bench": _round(v)} for rid, v in bench.items()),
                      key=lambda r: -r["left_on_bench"])
        out["bench"] = {"available": True, "rows": rows, "basis_words": "the best legal lineup from each week's player points, against what was started"}
    else:
        out["bench"] = {**UNAVAILABLE, "reason": "no_starters", "basis_words": "Sleeper did not carry who started, so the bench cannot be judged"}
    w = out["worst_week"]
    out["words"] = f"The worst week: {w['team_name']}, {w['points']:.2f} in week {w['week']}."
    if out["robbed"]:
        r = out["robbed"]
        out["words"] += f" Robbed: {r['team_name']} lost with {r['points']:.2f} in week {r['week']}."
    if out["bench"].get("available"):
        b = out["bench"]["rows"][0]
        out["words"] += f" Most left on the bench: {b['team_name']}, {b['left_on_bench']:.1f} points."
    return out


def history(chain: list[dict]) -> dict:
    """The chain's seasons from Sleeper's roster settings, and the all-time table by franchise (the roster, which
    Sleeper keeps across seasons; named by the team today, with every manager who held it)."""
    if not chain:
        return {**UNAVAILABLE, "reason": "no_chain", "seasons": [], "all_time": []}
    ordered = sorted(chain, key=lambda s: _int(s["league"].get("season")) or 0)
    now_names = team_names(ordered[-1].get("rosters") or [], ordered[-1].get("users") or [])
    # the champion of season S: the next season's league says `latest_league_winner_roster_id`
    champ: dict[int, int | None] = {}
    for i, rec in enumerate(ordered):
        nxt = ordered[i + 1]["league"] if i + 1 < len(ordered) else None
        md = (nxt or {}).get("metadata") or {}
        champ[_int(rec["league"].get("season")) or 0] = _int(md.get("latest_league_winner_roster_id"))
    seasons = []
    all_time: dict[int, dict] = defaultdict(lambda: {"wins": 0, "losses": 0, "ties": 0, "points_for": 0.0, "seasons": 0, "titles": 0,
                                                     "best_finish": None, "managers": {}})
    for rec in ordered:
        lg = rec["league"]
        season = _int(lg.get("season")) or 0
        names = DI._names(rec.get("users") or [])
        rows = []
        for r in rec.get("rosters") or []:
            s = r.get("settings") or {}
            rid = _int(r.get("roster_id"))
            uid = str(r.get("owner_id") or "") or None
            pf = _f(s.get("fpts")) + _f(s.get("fpts_decimal")) / 100
            rows.append({"roster_id": rid, "user_id": uid, "manager_name": names.get(uid, {}).get("display_name"),
                         "team_name": names.get(uid, {}).get("team_name"), "wins": _int(s.get("wins")) or 0,
                         "losses": _int(s.get("losses")) or 0, "ties": _int(s.get("ties")) or 0, "points_for": _round(pf),
                         "points_against": _round(_f(s.get("fpts_against")) + _f(s.get("fpts_against_decimal")) / 100) if s.get("fpts_against") is not None else None,
                         "champion": champ.get(season) == rid})
        rows.sort(key=lambda r: (-r["wins"], -(r["points_for"] or 0)))
        for i, r in enumerate(rows, 1):
            r["finish"] = i
            if r["roster_id"] is None:
                continue
            a = all_time[r["roster_id"]]
            a["wins"] += r["wins"]
            a["losses"] += r["losses"]
            a["ties"] += r["ties"]
            a["points_for"] += r["points_for"] or 0
            a["seasons"] += 1
            a["titles"] += int(r["champion"])
            a["best_finish"] = i if a["best_finish"] is None else min(a["best_finish"], i)
            if r["manager_name"]:
                a["managers"].setdefault(r["manager_name"], set()).add(season)
        seasons.append({"season": season, "league_id": str(lg.get("league_id") or ""), "name": lg.get("name"), "status": lg.get("status"),
                        "champion_roster_id": champ.get(season), "champion_known": champ.get(season) is not None,
                        "champion_team_name": next((r["team_name"] for r in rows if r["champion"]), None), "rows": rows})
    table = [{"roster_id": rid, "team_name": now_names.get(rid, {}).get("team_name", f"Team {rid}"),
              "manager_name": now_names.get(rid, {}).get("manager_name"),
              "managers": [{"name": m, "seasons": sorted(ss)} for m, ss in sorted(a["managers"].items(), key=lambda x: min(x[1]))],
              **{k: a[k] for k in ("wins", "losses", "ties", "seasons", "titles", "best_finish")},
              "points_for": _round(a["points_for"]),
              "win_pct": _round(a["wins"] / (a["wins"] + a["losses"] + a["ties"]), 3) if (a["wins"] + a["losses"] + a["ties"]) else None}
             for rid, a in all_time.items()]
    table.sort(key=lambda r: (-(r["win_pct"] or 0), -(r["points_for"] or 0)))
    out = {"available": True, "seasons": seasons, "all_time": table, "n_seasons": len(seasons),
           "basis_words": "Sleeper's roster records per season (the standings it keeps), by franchise — the roster across every manager who held it; "
                          "the champion only when the next season's league names him"}
    if table:
        t = table[0]
        out["words"] = (f"{len(seasons)} season{'s' if len(seasons) != 1 else ''} in this league's history. The best all-time record: "
                        f"{t['team_name']}, {t['wins']}–{t['losses']}" + (f"–{t['ties']}" if t["ties"] else "")
                        + (f", {t['titles']} title{'s' if t['titles'] != 1 else ''}." if any(s["champion_known"] for s in seasons) else "; champions are not known."))
    return out


def superlatives(st: Mapping, ch: Mapping, wv: Mapping, tr: Mapping, rd: Mapping, sh: Mapping, dr: Mapping | None = None) -> list[dict]:
    """The awards, each with the rows it was decided on (``rows``: the leaders of the same measure, the winner first)
    and its unit. An award for activity says activity; the performance awards need the lineup's points and are simply
    not given when Sleeper did not carry who started. No award repeats another's measure."""
    out: list[dict] = []
    dr = dr or {}

    def add(key: str, title: str, who: Mapping | None, why: str, metric: str, unit: str, rows: list[dict]) -> None:
        if who:
            out.append({"key": key, "title": title, "roster_id": who.get("roster_id"), "team_name": who.get("team_name"), "why": why,
                        "metric": metric, "unit": unit, "rows": rows[:5]})

    def ranked(rows: Iterable[Mapping], field: str, *, reverse: bool = True, label: Callable[[Mapping], str] | None = None) -> list[dict]:
        rs = sorted((r for r in rows if r.get(field) is not None), key=lambda r: r[field], reverse=reverse)
        return [{"roster_id": r.get("roster_id"), "team_name": r.get("team_name"), "value": r[field], "label": label(r) if label else None} for r in rs]
    if st.get("available"):
        rows = st["rows"]
        top = max(rows, key=lambda r: r["points_for"] or 0)
        add("juggernaut", "The Juggernaut", top, f"most points scored: {top['points_for']:.0f}", "points for, regular season", "points",
            ranked(rows, "points_for", label=lambda r: f"{r['wins']}–{r['losses']}"))
        def luck(r: Mapping) -> str:
            return f"{r['wins']} wins against {r['expected_wins']:.1f} expected"
        if ch.get("luckiest"):
            add("horseshoe", "Horseshoe", ch["luckiest"], f"{ch['luckiest']['luck_wins']:+.1f} wins over what the points deserved",
                "wins minus all-play expected wins", "wins", ranked(rows, "luck_wins", label=luck))
        if ch.get("unluckiest"):
            add("snakebit", "Snakebit", ch["unluckiest"], f"{ch['unluckiest']['luck_wins']:+.1f} wins against what the points deserved",
                "wins minus all-play expected wins", "wins", ranked(rows, "luck_wins", reverse=False, label=luck))
        if ch.get("steadiest"):
            add("metronome", "Metronome", ch["steadiest"], f"the steadiest week to week (±{ch['steadiest']['stddev_points']:.1f})",
                "standard deviation of weekly points", "points", ranked(rows, "stddev_points", reverse=False))
        if ch.get("wildest"):
            add("rollercoaster", "Rollercoaster", ch["wildest"], f"the wildest week to week (±{ch['wildest']['stddev_points']:.1f})",
                "standard deviation of weekly points", "points", ranked(rows, "stddev_points"))
    if wv.get("available") and wv.get("most_active"):
        m = wv["most_active"]
        add("most_active", "Most Active", m, f"{m['adds']} add{'s' if m['adds'] != 1 else ''}: activity, not return",
            "waiver claims and free-agent adds", "adds",
            ranked(wv["rows"], "adds", label=lambda r: f"{r['claims']} claims, {r['free_agent_adds']} free agents"))
    if wv.get("pickups_basis") == "starters":
        if wv.get("best_return"):
            b = wv["best_return"]
            add("waiver_return", "Waiver Return", b,
                f"{b['pickup_starter_points']:.1f} points from pickups in the starting lineup ({b['pickup_starts']} start{'s' if b['pickup_starts'] != 1 else ''} by {b['pickups_started']} pickup{'s' if b['pickups_started'] != 1 else ''})",
                "points pickups scored in the adding team's starting lineup", "points",
                ranked(wv["rows"], "pickup_starter_points", label=lambda r: f"{r['pickup_starts']} starts, {r['adds']} adds"))
        if wv.get("best_pickups"):
            b = wv["best_pickups"][0]
            add("best_pickup", "Best Pickup", b, f"{b['player_name']}: {b['starter_points_after']:.1f} points in {b['starts_after']} start{'s' if b['starts_after'] != 1 else ''} after the add",
                "points one pickup scored in the adding team's starting lineup", "points",
                [{"roster_id": p["roster_id"], "team_name": p["team_name"], "value": p["starter_points_after"],
                  "label": f"{p['player_name']}, added week {p['week']}, {p['starts_after']} starts"} for p in wv["best_pickups"]])
    if tr.get("available") and tr.get("by_team"):
        n = tr["by_team"][0]["trades"]
        add("dealmaker", "Dealmaker", tr["by_team"][0], f"{n} trade{'s' if n != 1 else ''}", "trades made", "trades", ranked(tr["by_team"], "trades"))
    rd_graded = [x for x in rd.get("franchises") or [] if x.get("grade_status") != "withheld"]     # no guru on too few priced picks
    if rd.get("available") and rd_graded:
        m = rd_graded[0]
        scope = " (franchise record: more than one manager picked for it)" if m.get("changed_hands") else ""
        if rd.get("lens") == "value" and m.get("avg_value_over_slot") is not None:
            add("draft_guru", "Draft Guru", m, f"{m['avg_value_over_slot']:+,.0f} of dynasty value over the slot per rookie pick{scope}",
                "dynasty value today over the slot's going rate, per rookie pick", "value",
                ranked(rd_graded, "avg_value_over_slot", label=lambda r: f"{r['priced_picks']} of {r['picks']} picks priced, {r['hits']} hits"))
        elif rd.get("lens") != "value":
            add("draft_guru", "Draft Guru", m, f"{m['avg_slots']:+.1f} places above the slot per rookie pick{scope}",
                "places above the pick's slot, per rookie pick", "places",
                ranked(rd_graded, "avg_slots", label=lambda r: f"{r['picks']} picks"))
    if dr.get("available") and dr.get("by_manager"):
        m = dr["by_manager"][0]
        add("draft_return", "Draft Day", m, f"{m['over_round']:+.1f} points over the average pick of each round",
            "drafted players' production minus the same-round average", "points",
            ranked(dr["by_manager"], "over_round", label=lambda r: f"{r['picks']} picks"))
    if sh.get("available") and sh.get("robbed"):
        add("robbed", "Robbed", sh["robbed"], f"lost with {sh['robbed']['points']:.1f} in week {sh['robbed']['week']}",
            "most points scored in a loss", "points",
            [{"roster_id": x["roster_id"], "team_name": x["team_name"], "value": x["points"], "label": f"week {x['week']}, lost to {x['opponent_team_name']}"}
             for x in sh.get("robbed_rows") or [sh["robbed"]]])
    return out


def team_story(recap: Mapping, roster_id: int) -> dict | None:
    """The selected team's season, drawn from the league's sections (nothing new is computed): where it finished, how
    it got there, and — by format — what its moves returned. Redraft: the adds, which of them started, and the points
    those starts counted for. Dynasty: its share of the league's trades, the picks it took in and sent out, and where
    its lineup's points came from. A number a section could not support stays None with the section's reason."""
    st = recap.get("standings") or {}
    row = next((r for r in st.get("rows", []) if r["roster_id"] == roster_id), None)
    if row is None:
        return None
    ltype = recap.get("league_type")
    out: dict = {"roster_id": roster_id, "team_name": row["team_name"], "manager_name": row.get("manager_name"), "league_type": ltype,
                 "finish": row["standing"], "teams": len(st.get("rows", [])), "wins": row["wins"], "losses": row["losses"], "ties": row["ties"],
                 "points_for": row["points_for"], "all_play_wins": row["all_play_wins"], "all_play_losses": row["all_play_losses"],
                 "all_play_ties": row["all_play_ties"], "luck_wins": row["luck_wins"]}
    wv = recap.get("waivers") or {}
    w = next((r for r in wv.get("rows", []) if r["roster_id"] == roster_id), None)
    mine = [p for p in wv.get("pickups", []) if p["roster_id"] == roster_id]
    out["adds"] = {"adds": w["adds"] if w else 0, "claims": w["claims"] if w else 0, "free_agent_adds": w["free_agent_adds"] if w else 0,
                   "faab_spent": w["faab_spent"] if w else 0, "basis": wv.get("pickups_basis", "none"),
                   "pickups": len(mine), "pickups_started": w["pickups_started"] if w else None,
                   "pickup_starts": w["pickup_starts"] if w else None, "pickup_starter_points": w["pickup_starter_points"] if w else None,
                   "rows": mine, "replacement_impact": dict(REPLACEMENT_UNAVAILABLE)}
    tr = recap.get("trades") or {}
    theirs = [t for t in tr.get("rows", []) if any(s["roster_id"] == roster_id for s in t["sides"])]
    picks_in = [p | {"week": t["week"], "transaction_id": t["transaction_id"]} for t in theirs for s in t["sides"] if s["roster_id"] == roster_id for p in s["picks"]]
    picks_out = [p | {"week": t["week"], "transaction_id": t["transaction_id"], "to_team_name": s["team_name"]}
                 for t in theirs for s in t["sides"] if s["roster_id"] != roster_id for p in s["picks"] if p["previous_owner_roster_id"] == roster_id]
    out["trades"] = {"involved": len(theirs), "league": tr.get("n", 0), "transaction_ids": [t["transaction_id"] for t in theirs],
                     "picks_acquired": picks_in, "picks_sent": picks_out,
                     "players_acquired": sum(len(s["players"]) for t in theirs for s in t["sides"] if s["roster_id"] == roster_id)}
    sp = recap.get("starter_points") or {}
    prow = next((r for r in sp.get("rows", []) if r["roster_id"] == roster_id), None)
    out["points_used"] = ({"available": True, "basis": sp.get("basis"), "total": prow["total"], "points_for": prow["points_for"],
                           **{p: prow[p] for p in POSITIONS}} if (sp.get("available") and prow) else
                          {"available": False, "reason": sp.get("reason", "no_player_points")})
    mv = recap.get("mvp") or {}
    out["mvp"] = next((r["player"] for r in mv.get("rows", []) if r["roster_id"] == roster_id), None) if mv.get("available") else None
    dr = recap.get("draft_returns") or {}
    out["draft"] = None
    if dr.get("available"):
        m = next((x for x in dr.get("by_manager", []) if x["roster_id"] == roster_id), None)
        if m:
            out["draft"] = {"kind": "redraft", "rank": m["rank"], "of": len(dr["by_manager"]), "picks": m["picks"], "over_round": m["over_round"],
                            "team_starter_points": m["team_starter_points"], "best_pick": m["best_pick"], "worst_pick": m["worst_pick"]}
    rd = recap.get("rookie_drafts") or {}
    if out["draft"] is None and rd.get("available"):
        f = next((x for x in rd.get("franchises", []) if x["roster_id"] == roster_id), None)
        if f:
            out["draft"] = {"kind": "rookie", "rank": f["rank"], "of": sum(1 for x in rd["franchises"] if x.get("grade_status") != "withheld"),
                            "grade": f["grade"], "grade_status": f.get("grade_status"), "grade_words": f.get("grade_words"),
                            "priced_picks": f.get("priced_picks"), "coverage_words": f.get("coverage_words"), "picks": f["picks"], "hits": f["hits"],
                            "changed_hands": f.get("changed_hands"), "current_manager": f.get("current_manager"), "by_class": f.get("by_class")}
    rec = f"{row['wins']}–{row['losses']}" + (f"–{row['ties']}" if row["ties"] else "")
    ap = f"{row['all_play_wins']}–{row['all_play_losses']}"
    words = f"{_ordinal(row['standing'])} of {out['teams']}, {rec}, {ap} all-play"
    if ltype == "dynasty":
        words += (f", in {len(theirs)} of the league's {tr.get('n', 0)} trade{'s' if tr.get('n', 0) != 1 else ''}" if tr.get("n") else ", no trade in the league this season")
    else:
        words += f", {out['adds']['adds']} add{'s' if out['adds']['adds'] != 1 else ''}"
    out["words"] = words + "."
    return out


def build(league: Mapping, rosters: list, users: list, weeks: Mapping[int, list], transactions: list, players: Mapping,
          chain: list[dict], weeks_by_league: Mapping[str, Mapping[int, list]] | None = None,
          value_of: Callable[[str], float | None] | None = None, team: int | None = None,
          pick_price_of: Callable[[Mapping], Mapping] | None = None, values_as_of: Mapping | None = None, *,
          rookie_season_of: Callable[[str], int | None] | None = None, picks: Mapping | None = None) -> dict:
    """Every section, plus the viewer's roster marked and its story told when ``team`` is given."""
    wbl = dict(weeks_by_league or {})
    wbl.setdefault(str(league.get("league_id") or ""), weeks)
    ltype = league_type(league)
    st = standings(league, rosters, users, weeks)
    ch = chaos(league, st, weeks)
    wv = waivers(league, rosters, users, weeks, transactions, players)
    pos = starter_points(league, rosters, users, weeks, players, st)
    mv = mvp(league, rosters, users, weeks, players, st)
    rd = rookie_drafts(chain, wbl, players, value_of, rookie_season_of) if ltype != "redraft" else {
        **UNAVAILABLE, "reason": "redraft", "applies": False, "drafts": [], "franchises": [], "best_rookies": [],
        "n_rookie_drafts": 0, "unclassified": []}
    rd.setdefault("applies", True)
    dr = draft_returns(league, chain, weeks, rosters, users, players)
    if picks is None:                                      # the caller read nothing more: this season's trades and the chain's drafts
        picks = pick_context(league, rosters, chain, transactions, rookie_season_of=rookie_season_of)
    tr = trades(league, rosters, users, weeks, transactions, players, value_of, pick_price_of, values_as_of, picks)
    sh = shame(league, st, weeks, rosters, players)
    hi = history(chain)
    names = team_names(rosters, users)
    me = names.get(int(team)) if team is not None and int(team) in names else None
    settings = league.get("settings") or {}
    scored = sorted(int(w) for w, ms in weeks.items() if ms)
    pws = _int(settings.get("playoff_week_start")) or None
    out = {"league_id": str(league.get("league_id") or ""), "league_name": league.get("name"), "season": _int(league.get("season")),
           "league_type": ltype, "status": league.get("status"), "weeks_scored": scored, "playoff_week_start": pws,
           "regular_season_done": bool(pws and scored and max(scored) >= pws - 1),
           "teams": len(names), "roster_id": team, "you": me,
           "standings": st, "chaos": ch, "waivers": wv, "starter_points": pos, "mvp": mv, "rookie_drafts": rd, "draft_returns": dr,
           "trades": tr, "shame": sh, "history": hi, "superlatives": superlatives(st, ch, wv, tr, rd, sh, dr)}
    out["story"] = team_story(out, int(team)) if me is not None else None
    return out
