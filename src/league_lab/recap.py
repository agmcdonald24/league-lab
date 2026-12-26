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
* **waivers** — claims and free-agent adds per team, FAAB spent, the biggest bid, and the best pickups: a player's
  points for the roster that added him in the weeks after the add (needs ``players_points``).
* **positions** — points by position per team: from the starters when Sleeper carries them (``basis`` "starters"),
  else from every rostered player's points ("rostered"); the league's leader at each position.
* **mvp** — each team's top scorer and his share of the team's points; the league's top players.
* **rookie_drafts** — the chain's rookie drafts graded in hindsight, by dynasty value today when a value feed is
  loaded (Andrew, 2026-12-16: "go off dynasty value for best drafters") and by points in this league since the
  draft beside it: each pick's place in its class by the lens against its pick number (slots: positive is a steal),
  the steals and the busts, the best rookies, and each franchise's record across the drafts (the roster across
  managers: a team that changed hands keeps its draft history). Says which seasons' points were counted.
* **trades** — every trade: the sides, each side's points since the trade (the hindsight winner) and, when a value
  lookup is given, each side's dynasty value today.
* **shame** — the worst week, the heaviest loss, the most points scored in a loss, the fewest in a win, and the
  points left on the bench against the best legal lineup (``lineup.solve``, starters needed).
* **history** — the chain's seasons: each roster's record and points from Sleeper's roster settings, the champion
  from the season's own winners bracket (or its league once complete), and the all-time table by franchise (a roster that changed hands is one
  line, every manager named).
* **superlatives** — one-line awards drawn from the sections above.

Identity: Sleeper ids everywhere; names from the directory, the id when the directory does not know him.
"""

from __future__ import annotations

import statistics
from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping
from typing import Any

from . import draft_intel as DI
from . import lineup as LU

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
    names = team_names(rosters, users)
    per: dict[int, dict] = {rid: {"roster_id": rid, **n, "claims": 0, "free_agent_adds": 0, "drops": 0, "faab_spent": 0,
                                  "biggest_bid": None} for rid, n in names.items()}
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
            p = per.setdefault(rid, {"roster_id": rid, "team_name": f"Team {rid}", "manager_name": f"Team {rid}", "user_id": None,
                                     "claims": 0, "free_agent_adds": 0, "drops": 0, "faab_spent": 0, "biggest_bid": None})
            p["claims" if kind == "waiver" else "free_agent_adds"] += 1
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
    # the best pickups: the player's points for that roster in the weeks after the add
    best: list[dict] = []
    any_points = False
    for a in adds:
        per_roster, _pp, has = points_by_player(weeks, since_week=a["week"] + 1)
        any_points = any_points or has
        pts = per_roster.get((a["roster_id"], a["sleeper_player_id"]))
        a["points_after"] = _round(pts) if has else None
        if has and pts:
            best.append(a)
    best.sort(key=lambda a: -(a["points_after"] or 0))
    seen: set[tuple[int, str]] = set()
    uniq = []
    for a in best:
        k = (a["roster_id"], a["sleeper_player_id"])
        if k not in seen:
            seen.add(k)
            uniq.append(a)
    rows = sorted(per.values(), key=lambda p: (-(p["claims"] + p["free_agent_adds"]), p["roster_id"]))
    bids = [p["biggest_bid"] | {"roster_id": p["roster_id"], "team_name": p["team_name"]} for p in per.values() if p["biggest_bid"]]
    out = {"available": bool(adds), "rows": rows, "moves": len(adds),
           "biggest_bid": max(bids, key=lambda b: b["bid"]) if bids else None,
           "best_pickups": uniq[:TOP_N], "pickups_basis": "players_points" if any_points else "none",
           "most_active": rows[0] if rows and (rows[0]["claims"] + rows[0]["free_agent_adds"]) else None}
    if not adds:
        out["words"] = "No waiver claim or free-agent add this season."
    else:
        ma = out["most_active"]
        out["words"] = f"{len(adds)} adds this season; the most active: {ma['team_name']} with {ma['claims'] + ma['free_agent_adds']}."
        if out["biggest_bid"]:
            b = out["biggest_bid"]
            out["words"] += f" Biggest bid: {b['team_name']}, {b['bid']} on {b['player_name']} in week {b['week']}."
        if uniq:
            out["words"] += f" Best pickup: {uniq[0]['player_name']} for {uniq[0]['team_name']}, {uniq[0]['points_after']:.1f} points after the add."
        elif not any_points:
            out["words"] += " What the pickups scored is not known: Sleeper carried no player points for these weeks."
    return out


def positions(league: Mapping, rosters: list, users: list, weeks: Mapping[int, list], players: Mapping) -> dict:
    names = team_names(rosters, users)
    reg = regular_weeks(league, weeks)
    has_starters = any(m.get("starters") for ms in reg.values() for m in ms)
    has_points = any(m.get("players_points") for ms in reg.values() for m in ms)
    if not has_points:
        return {**UNAVAILABLE, "reason": "no_player_points", "basis": "none", "basis_words": BASIS_WORDS["none"], "rows": []}
    basis = "starters" if has_starters else "rostered"
    per: dict[int, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    for _w, ms in reg.items():
        for m in ms:
            rid = _int(m.get("roster_id"))
            pp = m.get("players_points") or {}
            ids = [str(s) for s in (m.get("starters") or []) if s and str(s) != "0"] if basis == "starters" else list(pp)
            for sid in ids:
                per[rid][player_position(players, sid)] += _f(pp.get(sid))
    rows = []
    for rid, n in names.items():
        d = per.get(rid, {})
        tot = sum(d.values())
        rows.append({"roster_id": rid, **n, "total": _round(tot), **{p: _round(d.get(p, 0.0)) for p in POSITIONS + (OTHER,)},
                     "shares": {p: _round(d.get(p, 0.0) / tot, 4) if tot else None for p in POSITIONS}})
    rows.sort(key=lambda r: -(r["total"] or 0))
    leaders = {p: max(rows, key=lambda r: r[p] or 0) for p in POSITIONS if any((r[p] or 0) > 0 for r in rows)}
    out = {"available": True, "basis": basis, "basis_words": BASIS_WORDS[basis], "rows": rows,
           "leaders": {p: {"roster_id": r["roster_id"], "team_name": r["team_name"], "points": r[p]} for p, r in leaders.items()}}
    parts = [f"{p}: {r['team_name']} ({r[p]:.0f})" for p, r in leaders.items() if p in ("QB", "RB", "WR", "TE")]
    out["words"] = ("Who won each position, by " + out["basis_words"] + " — " + "; ".join(parts) + ".") if parts else "No position totals."
    return out


def mvp(league: Mapping, rosters: list, users: list, weeks: Mapping[int, list], players: Mapping) -> dict:
    names = team_names(rosters, users)
    reg = regular_weeks(league, weeks)
    per_roster, per_player, has = points_by_player(reg)
    if not has:
        return {**UNAVAILABLE, "reason": "no_player_points", "basis_words": BASIS_WORDS["none"], "rows": [], "top": []}
    team_tot: dict[int, float] = defaultdict(float)
    for (rid, _sid), v in per_roster.items():
        team_tot[rid] += v
    rows = []
    for rid, n in names.items():
        mine = [(sid, v) for (r, sid), v in per_roster.items() if r == rid]
        if not mine:
            rows.append({"roster_id": rid, **n, "player": None})
            continue
        sid, v = max(mine, key=lambda x: x[1])
        rows.append({"roster_id": rid, **n, "player": {"sleeper_player_id": sid, "player_name": player_name(players, sid),
                                                      "position": player_position(players, sid), "points": _round(v),
                                                      "share": _round(v / team_tot[rid], 4) if team_tot[rid] else None}})
    rows.sort(key=lambda r: -((r["player"] or {}).get("points") or 0))
    # the league's top players: his total, and the team he scored it for; a player who moved carries every team's share
    # (`split`, the biggest first), so his season is never credited to one team
    where: dict[str, list[tuple[int, float]]] = defaultdict(list)
    for (rid, sid), v in per_roster.items():
        where[sid].append((rid, v))
    for sid, w in where.items():
        w.sort(key=lambda x: (-x[1], x[0]))
        where[sid] = w[:1] + [x for x in w[1:] if x[1]]          # a team he never scored for is not a share

    def team_of(rid: int) -> str | None:
        return names.get(rid, {}).get("team_name")
    top = [{"sleeper_player_id": sid, "player_name": player_name(players, sid), "position": player_position(players, sid),
            "points": _round(v), "roster_id": where[sid][0][0], "team_name": team_of(where[sid][0][0]),
            "split": [{"roster_id": r, "team_name": team_of(r), "points": _round(p)} for r, p in where[sid]]
            if len(where[sid]) > 1 else None}
           for sid, v in sorted(per_player.items(), key=lambda x: -x[1])[:TOP_N]]
    out = {"available": True, "rows": rows, "top": top, "basis_words": "every rostered player's points, regular season"}
    if top:
        t = top[0]
        out["words"] = (f"The league's MVP by points: {t['player_name']} ({t['position']}, "
                        f"{' and '.join(str(x['team_name']) for x in t['split'] or [t])}), {t['points']:.1f}.")
        lead = rows[0]
        if lead.get("player") and lead["player"]["share"]:
            out["words"] += f" The most carried team: {lead['team_name']}, {lead['player']['share'] * 100:.0f}% of its points from {lead['player']['player_name']}."
    return out


def rookie_drafts(chain: list[dict], weeks_by_league: Mapping[str, Mapping[int, list]], players: Mapping,
                  value_of: Callable[[str], float | None] | None = None) -> dict:
    """The chain's rookie drafts graded in hindsight, two lenses on every pick:

    * **value** (the main lens when a value feed is loaded): the player's dynasty value today (``value_of``: the
      league's flavour); his place in his class by that value (``value_rank``; a player the market does not list
      counts as 0, which is what the market says of him); ``value_slots`` = pick number − value rank.
    * **points**: his points in this league from the draft's season through the newest season with player points
      (``points_since``, ``points_rank``, ``points_slots``).

    A hit is a top-N finish in the main lens, N the first round's size. Franchises (the roster, which Sleeper keeps
    across seasons; the newest season's team name) are graded, not Sleeper users: a team that changed hands keeps
    its draft history, and the managers who picked for it are named. ``weeks_by_league``: league id → its scored
    weeks (a season Sleeper no longer serves is simply not counted, and said)."""
    if not chain:
        return {**UNAVAILABLE, "reason": "no_chain", "drafts": [], "franchises": [], "best_rookies": []}
    ordered = sorted(chain, key=lambda s: _int(s["league"].get("season")) or 0)
    oldest = _int(ordered[0]["league"].get("season")) or 0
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
        most = max((_int((d.get("settings") or {}).get("rounds")) or 0 for d in drafts), default=0)
        for d in drafts:
            # the first season's startup is its biggest draft; a short second draft that season is the rookie draft
            rounds = _int((d.get("settings") or {}).get("rounds")) or 0
            first = season == oldest and (len(drafts) == 1 or rounds == most)
            if DI.draft_kind(lg, d, first_season=first) != "rookie":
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
                             "dynasty_value": _round(dv, 0) if dv is not None else None, "valued": dv is not None})
            if has_points:
                for i, r in enumerate(sorted(rows, key=lambda r: (-(r["points_since"] or 0), r["pick_no"] or 0)), 1):
                    r["points_rank"], r["points_slots"] = i, (r["pick_no"] or 0) - i
            else:
                for r in rows:
                    r["points_rank"] = r["points_slots"] = None
            if lens == "value":
                for i, r in enumerate(sorted(rows, key=lambda r: (-(r["dynasty_value"] or 0), r["pick_no"] or 0)), 1):
                    r["value_rank"], r["value_slots"] = i, (r["pick_no"] or 0) - i
            else:
                for r in rows:
                    r["value_rank"] = r["value_slots"] = None
            rk, sl = (("value_rank", "value_slots") if lens == "value" else ("points_rank", "points_slots"))
            r1 = max(1, sum(1 for r in rows if r["round"] == 1))
            for r in rows:
                r["rank"], r["slots"] = r[rk], r[sl]
                r["hit"] = r["rank"] <= r1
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
                f["hits"] += int(r["hit"])
                f["valued"] += int(r["valued"])
                f["dynasty_value"] += r["dynasty_value"] or 0
                f["drafts"].add(season)
                f["pick_sum"] = f.get("pick_sum", 0) + (r["pick_no"] or 0)
                if r["manager_name"]:
                    f["managers"].setdefault(r["manager_name"], set()).add(season)
                if r["round"] == 1:
                    f["r1_picks"] += 1
                    f["r1_hits"] += int(r["hit"])
                if f["best"] is None or r["slots"] > f["best"]["slots"]:
                    f["best"] = r
                if f["worst"] is None or r["slots"] < f["worst"]["slots"]:
                    f["worst"] = r
            order = sorted(rows, key=lambda r: r["rank"])
            steals = sorted(rows, key=lambda r: -r["slots"])[:5]
            busts = sorted((r for r in rows if r["round"] == 1), key=lambda r: r["slots"])[:5]
            basis = ("dynasty value today" if lens == "value" else f"points in this league, {_seasons_words(later)}")
            drafts_out.append({"draft_id": str(d.get("draft_id")), "season": season, "rounds": rounds, "picks": len(rows),
                               "available": True, "seasons_counted": later, "has_points": has_points, "rows": rows, "steals": steals,
                               "busts": busts, "best": order[:5],
                               "words": (f"The {season} rookie draft, graded on {basis}: the steal was {steals[0]['player_name']} "
                                         f"(pick {steals[0]['pick_no']}, {_ordinal(steals[0]['rank'])} of the class) for {steals[0]['franchise']}; "
                                         + (f"the bust {busts[0]['player_name']} (pick {busts[0]['pick_no']}, {_ordinal(busts[0]['rank'])}) for {busts[0]['franchise']}."
                                            if busts and busts[0]["slots"] < 0 else "no first-round pick sits below its slot."))
                               if rows else f"The {season} rookie draft has no picks to grade."})
    # the overall grade (value lens): what each pick is worth today against the going rate of its slot in this
    # league — the average value today of every rookie pick ever made from that part of the draft (top half of
    # round 1, rest of round 1, round 2, 3, ...). A player the market does not list counts as 0. Per pick, so
    # fewer picks is not a penalty, and a late pick that became something counts for more than an early one.
    slot_rates: list[dict] = []
    if lens == "value" and all_picks:
        by_bucket: dict[str, list[float]] = defaultdict(list)
        for r in all_picks:
            by_bucket[r["slot_bucket"]].append(float(r["dynasty_value"] or 0))
        rate = {b: sum(v) / len(v) for b, v in by_bucket.items()}
        for r in all_picks:
            r["value_over_slot"] = _round((r["dynasty_value"] or 0) - rate[r["slot_bucket"]], 0)
            if r["roster_id"] is not None:
                f = fr[r["roster_id"]]
                f["value_over_slot"] = f.get("value_over_slot", 0.0) + r["value_over_slot"]
        slot_rates = [{"bucket": b, "label": _slot_bucket_label(b), "picks": len(v), "rate": _round(sum(v) / len(v), 0)}
                      for b, v in sorted(by_bucket.items(), key=lambda x: _slot_bucket_order(x[0]))]
    franchises = []
    for rid, f in fr.items():
        n = f["picks"]
        franchises.append({"roster_id": rid, "team_name": now_names.get(rid, {}).get("team_name", f"Team {rid}"),
                           "manager_name": now_names.get(rid, {}).get("manager_name"),
                           "managers": [{"name": m, "seasons": sorted(ss)} for m, ss in sorted(f["managers"].items(), key=lambda x: min(x[1]))],
                           "drafts": len(f["drafts"]), "picks": n,
                           "avg_value_slots": _round(f["value_slots"] / n) if n and lens == "value" else None,
                           "avg_points_slots": _round(f["points_slots"] / f["n_points"]) if f["n_points"] else None,
                           "dynasty_value": _round(f["dynasty_value"], 0) if lens == "value" else None, "valued": f["valued"],
                           "value_per_pick": _round(f["dynasty_value"] / n, 0) if n and lens == "value" else None,
                           "avg_pick": _round(f.get("pick_sum", 0) / n) if n else None,
                           "avg_value_over_slot": _round(f.get("value_over_slot", 0.0) / n, 0) if n and lens == "value" else None,
                           "hits": f["hits"], "hit_rate": _round(f["hits"] / n, 3) if n else None, "r1_picks": f["r1_picks"],
                           "r1_hits": f["r1_hits"], "best_pick": f["best"], "worst_pick": f["worst"]})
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
        order = sorted((x for x in franchises if x[key] is not None), key=lambda x: (-x[key], x["rank_by_slots"]))
        for i, x in enumerate(order, 1):
            x[rank_key] = i
        for x in franchises:
            x.setdefault(rank_key, None)
    overall = "rank_by_value_over_slot" if lens == "value" else "rank_by_slots"
    franchises.sort(key=lambda x: (x[overall] if x[overall] is not None else 1e9, x["rank_by_slots"]))
    for i, x in enumerate(franchises, 1):
        x["rank"] = i
        x["grade"] = _grade(i, len(franchises))
    graded = [d for d in drafts_out if d.get("available")]
    if lens == "value":
        best_rookies = sorted(all_picks, key=lambda r: (-(r["dynasty_value"] or 0), -(r["points_since"] or 0)))[:TOP_N]
    else:
        best_rookies = sorted(all_picks, key=lambda r: -(r["points_since"] or 0))[:TOP_N]
    out = {"available": bool(graded), "lens": lens, "drafts": drafts_out, "franchises": franchises, "best_rookies": best_rookies,
           "seasons_counted": seasons_counted, "n_drafts": len(drafts_out), "n_graded": len(graded), "slot_rates": slot_rates,
           "overall": "value_over_slot" if lens == "value" else "slots",
           "lens_words": ("each pick's dynasty value today (DynastyProcess, the league's flavour): his place in his class by that value "
                          "against his pick number; a player the market does not list counts as 0. Points in this league since the draft "
                          "are shown beside it." if lens == "value" else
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
        top = franchises[0]
        br = best_rookies[0]
        haul = next((x for x in franchises if x.get("rank_by_value_per_pick") == 1), None)
        hits = next((x for x in franchises if x.get("rank_by_hit_rate") == 1), None)
        n = len(graded)
        out["words"] = (f"{n} rookie draft{'s' if n != 1 else ''}, graded by what each pick is worth today. " if lens == "value" else
                        f"{n} rookie draft{'s' if n != 1 else ''}, graded by points in this league, {_seasons_words(seasons_counted)}. ")
        if lens == "value" and top.get("avg_value_over_slot") is not None:
            out["words"] += f"Best overall: {top['team_name']} ({top['avg_value_over_slot']:+,.0f} of value over the slot per pick). "
        out["words"] += (f"Best value per pick: {haul['team_name']} ({haul['value_per_pick']:,.0f}). " if haul else "")
        out["words"] += (f"Best hit rate: {hits['team_name']} ({hits['hit_rate'] * 100:.0f}%). " if hits else "")
        slot_top = next((x for x in franchises if x.get("rank_by_slots") == 1), top)
        out["words"] += f"Best against the slot: {slot_top['team_name']} ({slot_top['avg_slots']:+.1f}). "
        out["words"] += f"Best rookie drafted: {br['player_name']} ({br['season']}, pick {br['pick_no']})."
    return out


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


def trades(league: Mapping, rosters: list, users: list, weeks: Mapping[int, list], transactions: list, players: Mapping,
           value_of: Callable[[str], float | None] | None = None) -> dict:
    names = team_names(rosters, users)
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
        for sid, rid in (t.get("adds") or {}).items():
            rid = _int(rid)
            if rid in sides:
                sides[rid]["players"].append({"sleeper_player_id": str(sid), "player_name": player_name(players, sid),
                                              "position": player_position(players, sid)})
        for pk in t.get("draft_picks") or []:
            rid = _int(pk.get("owner_id"))
            if rid in sides:
                sides[rid]["picks"].append({"season": str(pk.get("season") or ""), "round": _int(pk.get("round")),
                                            "original_roster_id": _int(pk.get("roster_id"))})
        per_roster, _pp, has = points_by_player(weeks, since_week=leg + 1)
        for s in sides.values():
            got = sum(per_roster.get((s["roster_id"], p["sleeper_player_id"]), 0.0) for p in s["players"])
            s["points_since"] = _round(got) if has else None
            if value_of is not None:
                vals = [value_of(p["sleeper_player_id"]) for p in s["players"]]
                s["dynasty_value"] = _round(sum(v for v in vals if v is not None), 0) if any(v is not None for v in vals) else None
                s["unvalued"] = sum(1 for v in vals if v is None) + len(s["picks"])
            per_team[s["roster_id"]] += 1
        rows = list(sides.values())
        winner = None
        if has and len(rows) >= 2:
            best = max(rows, key=lambda s: s["points_since"] or 0)
            if sum(1 for s in rows if (s["points_since"] or 0) == (best["points_since"] or 0)) == 1:
                winner = best["roster_id"]
        out_rows.append({"transaction_id": str(t.get("transaction_id") or ""), "week": leg, "created": t.get("created"),
                         "sides": rows, "hindsight_winner_roster_id": winner,
                         "hindsight_winner_team_name": names.get(winner, {}).get("team_name") if winner is not None else None})
    counts = sorted(({"roster_id": rid, "team_name": names.get(rid, {}).get("team_name"), "trades": n} for rid, n in per_team.items()),
                    key=lambda r: (-r["trades"], r["roster_id"]))
    out = {"available": bool(out_rows), "rows": out_rows, "n": len(out_rows), "by_team": counts,
           "basis_words": "each side's players' points for their new roster in the weeks after the trade; dynasty value is today's market price"}
    if not out_rows:
        out["words"] = "No trade this season."
    else:
        out["words"] = f"{len(out_rows)} trade{'s' if len(out_rows) != 1 else ''} this season" + (f"; the most active: {counts[0]['team_name']} ({counts[0]['trades']})." if counts else ".")
        wins: dict[int, int] = defaultdict(int)
        for r in out_rows:
            if r["hindsight_winner_roster_id"] is not None:
                wins[r["hindsight_winner_roster_id"]] += 1
        if wins:
            rid, n = max(wins.items(), key=lambda x: x[1])
            out["words"] += f" By points since, {names.get(rid, {}).get('team_name')} won the most trades ({n})."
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
           "luckiest_win": row(min(wins, key=lambda x: x["points"])) if wins else None}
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


def champion_of(rec: Mapping) -> int | None:
    """The champion of the season ``rec`` holds: its winners bracket's final (``p == 1``, the winner ``w``) when the
    record carries the bracket, else the season's own ``latest_league_winner_roster_id`` once the season is complete.
    A season's league names its own champion; an unfinished season's carries last season's, so it is not read."""
    for m in rec.get("winners_bracket") or []:
        if _int(m.get("p")) == 1 and _int(m.get("w")) is not None:
            return _int(m.get("w"))
    lg = rec.get("league") or {}
    if str(lg.get("status") or "") != "complete":
        return None
    return _int((lg.get("metadata") or {}).get("latest_league_winner_roster_id"))


def history(chain: list[dict]) -> dict:
    """The chain's seasons from Sleeper's roster settings, and the all-time table by franchise (the roster, which
    Sleeper keeps across seasons; named by the team today, with every manager who held it)."""
    if not chain:
        return {**UNAVAILABLE, "reason": "no_chain", "seasons": [], "all_time": []}
    ordered = sorted(chain, key=lambda s: _int(s["league"].get("season")) or 0)
    now_names = team_names(ordered[-1].get("rosters") or [], ordered[-1].get("users") or [])
    champ = {_int(rec["league"].get("season")) or 0: champion_of(rec) for rec in ordered}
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
                          "the champion from the season's own playoff bracket, or its league once the season is complete"}
    if table:
        t = table[0]
        out["words"] = (f"{len(seasons)} season{'s' if len(seasons) != 1 else ''} in this league's history. The best all-time record: "
                        f"{t['team_name']}, {t['wins']}–{t['losses']}" + (f"–{t['ties']}" if t["ties"] else "")
                        + (f", {t['titles']} title{'s' if t['titles'] != 1 else ''}." if any(s["champion_known"] for s in seasons) else "; champions are not known."))
    return out


def superlatives(st: Mapping, ch: Mapping, wv: Mapping, tr: Mapping, rd: Mapping, sh: Mapping, pos: Mapping) -> list[dict]:
    out: list[dict] = []

    def add(title: str, who: Mapping | None, why: str) -> None:
        if who:
            out.append({"title": title, "roster_id": who.get("roster_id"), "team_name": who.get("team_name"), "why": why})
    if st.get("available"):
        rows = st["rows"]
        add("The Juggernaut", max(rows, key=lambda r: r["points_for"] or 0), f"most points scored: {max(rows, key=lambda r: r['points_for'] or 0)['points_for']:.0f}")
        if ch.get("luckiest"):
            add("Horseshoe", ch["luckiest"], f"{ch['luckiest']['luck_wins']:+.1f} wins over what the points deserved")
        if ch.get("unluckiest"):
            add("Snakebit", ch["unluckiest"], f"{ch['unluckiest']['luck_wins']:+.1f} wins against what the points deserved")
        if ch.get("steadiest"):
            add("Metronome", ch["steadiest"], f"the steadiest week to week (±{ch['steadiest']['stddev_points']:.1f})")
        if ch.get("wildest"):
            add("Rollercoaster", ch["wildest"], f"the wildest week to week (±{ch['wildest']['stddev_points']:.1f})")
    if wv.get("available") and wv.get("most_active"):
        m = wv["most_active"]
        n = m["claims"] + m["free_agent_adds"]
        add("Waiver Shark", m, f"{n} add{'s' if n != 1 else ''}")
    if wv.get("best_pickups"):
        b = wv["best_pickups"][0]
        add("Best Pickup", b, f"{b['player_name']}: {b['points_after']:.1f} points after the add")
    if tr.get("available") and tr.get("by_team"):
        n = tr["by_team"][0]["trades"]
        add("Dealmaker", tr["by_team"][0], f"{n} trade{'s' if n != 1 else ''}")
    if rd.get("available") and rd.get("franchises"):
        m = rd["franchises"][0]
        if rd.get("lens") == "value" and m.get("avg_value_over_slot") is not None:
            add("Draft Guru", m, f"{m['avg_value_over_slot']:+,.0f} of dynasty value over the slot per rookie pick")
        elif rd.get("lens") != "value":
            add("Draft Guru", m, f"{m['avg_slots']:+.1f} places above the slot per rookie pick")
    if pos.get("available") and pos.get("rows"):
        p = pos["rows"][0]
        add("Positional War", p, f"the most points from the lineup: {p['total']:.0f}")
    if sh.get("available") and sh.get("robbed"):
        add("Robbed", sh["robbed"], f"lost with {sh['robbed']['points']:.1f} in week {sh['robbed']['week']}")
    return out


def build(league: Mapping, rosters: list, users: list, weeks: Mapping[int, list], transactions: list, players: Mapping,
          chain: list[dict], weeks_by_league: Mapping[str, Mapping[int, list]] | None = None,
          value_of: Callable[[str], float | None] | None = None, team: int | None = None) -> dict:
    """Every section, plus the viewer's roster marked when ``team`` is given."""
    wbl = dict(weeks_by_league or {})
    wbl.setdefault(str(league.get("league_id") or ""), weeks)
    st = standings(league, rosters, users, weeks)
    ch = chaos(league, st, weeks)
    wv = waivers(league, rosters, users, weeks, transactions, players)
    pos = positions(league, rosters, users, weeks, players)
    mv = mvp(league, rosters, users, weeks, players)
    rd = rookie_drafts(chain, wbl, players, value_of)
    tr = trades(league, rosters, users, weeks, transactions, players, value_of)
    sh = shame(league, st, weeks, rosters, players)
    hi = history(chain)
    names = team_names(rosters, users)
    me = names.get(int(team)) if team is not None and int(team) in names else None
    settings = league.get("settings") or {}
    scored = sorted(int(w) for w, ms in weeks.items() if ms)
    pws = _int(settings.get("playoff_week_start")) or None
    return {"league_id": str(league.get("league_id") or ""), "league_name": league.get("name"), "season": _int(league.get("season")),
            "status": league.get("status"), "weeks_scored": scored, "playoff_week_start": pws,
            "regular_season_done": bool(pws and scored and max(scored) >= pws - 1),
            "teams": len(names), "roster_id": team, "you": me,
            "standings": st, "chaos": ch, "waivers": wv, "positions": pos, "mvp": mv, "rookie_drafts": rd, "trades": tr,
            "shame": sh, "history": hi, "superlatives": superlatives(st, ch, wv, tr, rd, sh, pos)}
