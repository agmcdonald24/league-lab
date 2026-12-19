"""MS-1 (Release 1) — roster stories for My Season (docs/MY_SEASON.md § "Rookie class", § "Depth").

Pure functions over Sleeper's shapes: nothing here reads the network or a database.

* ``rookie_class`` — the season's rookie draft as one roster made it: every selection belongs to the roster that made
  it (``pick.roster_id``), whatever slot it used; the slot's original owner comes from ``draft.slot_to_roster_id``
  (or, when Sleeper's drafts list omits it, ``draft.draft_order`` {user id: slot} through the rosters' owners). Per
  player and per regular-season final week: on this roster, started (any slot, FLEX and Superflex included), the slot,
  the points. Starts and starting points (``starters_points`` at his index), rostered points (``players_points`` while
  on this roster). A player who never started has 0 starts — provable from complete lineup records; ``coverage``
  says how many weeks had a lineup.
* ``depth`` — the same-position pair this roster started together most often (≥ 3 weeks), counting a week only when
  at least one of the two sat in a flex-type slot (FLEX, Superflex, ...: a slot that is not their own position's) —
  two receivers in the two WR slots is the lineup, not a depth decision; a second TE at FLEX is. For each week together the
  older player is removed and the lineup re-seated on that week's actual scores: the other starters stay (as a set;
  they may slide between slots), the best-scoring bench player that fits enters, and ``lineup.replacement_chain``
  against the actual seating tells who moved where. This is a **historical ceiling**: actual bench scores, only the
  chain moves, nobody else is re-optimised (a manager's other benching mistakes are not "fixed" by the removal).
  ceiling_points = actual − removed player's points + the entering bench player's points (0 when nobody fits).

Older = the earlier ``birth_date``; without one, more ``years_exp``; without either, unknown (then player ids). The
API's player directory carries no ``age``, so it is never read.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Mapping
from datetime import date
from itertools import combinations
from typing import Any

from . import draft_intel as DI
from . import lineup as LU
from .recap import player_name, player_position, regular_weeks, team_names

MIN_PAIR_WEEKS = 3
HISTORICAL_CEILING = "Historical ceiling"
SEAT = 1000.0
PAIR_POSITIONS = ("QB", "RB", "WR", "TE", "K", "DEF")


# ------------------------------------------------------------------------------------------------ helpers
def _int(v: Any) -> int | None:
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def _num(v: Any) -> float | None:
    try:
        return None if v is None else float(v)
    except (TypeError, ValueError):
        return None


def _r2(v: float | None) -> float | None:
    return None if v is None else round(float(v) + 0.0, 2) + 0.0


def _settings(league: Mapping) -> Mapping:
    return league.get("settings") or {}


def final_weeks(league: Mapping, weeks: Mapping[int, list]) -> dict[int, list]:
    """Regular-season weeks (< ``playoff_week_start``) that are final (≤ ``last_scored_leg`` when Sleeper says)."""
    last = _int(_settings(league).get("last_scored_leg"))
    reg = regular_weeks(league, weeks)
    return {w: ms for w, ms in sorted(reg.items()) if last is None or w <= last}


def _mine(ms: Iterable[Mapping], roster_id: int) -> Mapping | None:
    return next((m for m in ms if _int(m.get("roster_id")) == roster_id), None)


def _has_lineup(m: Mapping | None) -> bool:
    return bool(m) and isinstance(m.get("starters"), list) and len(m["starters"]) > 0


def _starting_positions(league: Mapping) -> list[str]:
    """``roster_positions`` without BN / IR / TAXI: the slot label at each index of Sleeper's ``starters``."""
    return [str(x).upper() for x in league.get("roster_positions") or [] if str(x).upper() not in LU.NOT_SLOTS]


def _weeks_words(ws: list[int]) -> str:
    if not ws:
        return "no weeks"
    lo, hi = min(ws), max(ws)
    return f"week {lo}" if lo == hi else f"weeks {lo}–{hi}"


def _pick_name(pick: Mapping, players: Mapping) -> str:
    sid = str(pick.get("player_id") or "")
    if sid and sid in players:
        return player_name(players, sid)
    return DI._player_name(pick)


def _pick_position(pick: Mapping, players: Mapping) -> str:
    sid = str(pick.get("player_id") or "")
    if sid and sid in players:
        return player_position(players, sid)
    return str((pick.get("metadata") or {}).get("position") or "").upper() or "other"


def slot_owners(draft: Mapping, rosters: Iterable[Mapping]) -> dict[int, int]:
    """{draft slot: original roster id}: ``slot_to_roster_id`` when Sleeper carries it, else ``draft_order``
    ({user id: slot}) through the rosters' owners and co-owners (Sleeper's drafts list often omits the former)."""
    s2r = draft.get("slot_to_roster_id") or {}
    out = {int(k): int(v) for k, v in s2r.items() if _int(k) is not None and _int(v) is not None}
    if out:
        return out
    by_user: dict[str, int] = {}
    for r in rosters:
        rid = _int(r.get("roster_id"))
        if rid is None:
            continue
        for u in [r.get("owner_id"), *(r.get("co_owners") or [])]:
            if u:
                by_user.setdefault(str(u), rid)
    for uid, slot in (draft.get("draft_order") or {}).items():
        if _int(slot) is not None and str(uid) in by_user:
            out[int(slot)] = by_user[str(uid)]
    return out


def season_rookie_draft(league: Mapping, drafts: Iterable[Mapping], *, first_season: bool | None = None) -> Mapping | None:
    """The season's rookie draft (``draft_intel.draft_kind == "rookie"``), or None. ``first_season`` defaults to
    "the league has no ``previous_league_id``"; in a first season the biggest draft is the startup and a shorter
    second draft that season is the rookie draft (recap.rookie_drafts' rule)."""
    season = str(league.get("season") or "")
    ds = [d for d in drafts if isinstance(d, Mapping) and (not season or str(d.get("season") or season) == season)]
    if first_season is None:
        first_season = not league.get("previous_league_id")
    most = max((_int(_settings(d).get("rounds")) or 0 for d in ds), default=0)
    rookies = []
    for d in ds:
        rounds = _int(_settings(d).get("rounds")) or 0
        first = bool(first_season) and (len(ds) == 1 or rounds == most)
        if DI.draft_kind(league, d, first_season=first) == "rookie":
            rookies.append(d)
    done = [d for d in rookies if str(d.get("status") or "complete") == "complete"]
    pool = done or rookies
    return max(pool, key=lambda d: _int(d.get("start_time")) or 0) if pool else None


# ------------------------------------------------------------------------------------------------ rookie class
def rookie_class(league: Mapping, rosters: list, users: list, weeks: Mapping[int, list], players: Mapping,
                 drafts: list, picks_by_draft: Mapping[str, list], roster_id: int, *,
                 first_season: bool | None = None) -> dict:
    """RookieStory (docs/MY_SEASON.md): the season's rookie class as ``roster_id`` drafted it."""
    roster_id = int(roster_id)
    season = _int(league.get("season"))
    names = team_names(rosters, users)
    fw = final_weeks(league, weeks)
    wk = list(fw)
    basis = (f"Starts and starting points for this team, regular season {_weeks_words(wk)}; a FLEX or Superflex start "
             "counts. Rostered points are his points in any of those weeks he was on this roster, started or not.")
    empty = {"season": season, "draft_id": None, "basis": basis, "rows": [],
             "totals": {"selections": 0, "starts": 0, "starting_points": 0.0}, "top": None, "own_picks_elsewhere": [],
             "coverage": {"weeks": wk, "weeks_with_lineups": 0, "weeks_missing": wk}}
    draft = season_rookie_draft(league, drafts, first_season=first_season)
    if draft is None:
        return {**empty, "available": False, "reason": "no_rookie_draft",
                "words": "No rookie draft this season (a redraft league, or the season's only draft was the startup)."}
    did = str(draft.get("draft_id") or "")
    picks = [p for p in picks_by_draft.get(did) or [] if isinstance(p, Mapping) and not p.get("is_keeper")]
    owners = slot_owners(draft, rosters)
    starting = _starting_positions(league)
    mine_by_week = {w: _mine(ms, roster_id) for w, ms in fw.items()}
    have = [w for w, m in mine_by_week.items() if _has_lineup(m)]
    coverage = {"weeks": wk, "weeks_with_lineups": len(have), "weeks_missing": [w for w in wk if w not in have]}

    def label(p: Mapping) -> str:
        return f"{_int(p.get('round')) or 0}.{(_int(p.get('draft_slot')) or 0):02d}"

    rows: list[dict] = []
    for p in sorted(picks, key=lambda p: _int(p.get("pick_no")) or 0):
        if _int(p.get("roster_id")) != roster_id:
            continue
        sid = str(p.get("player_id") or "")
        slot = _int(p.get("draft_slot"))
        orig = owners.get(slot) if slot is not None else None
        per: list[dict] = []
        starts, s_pts, r_pts = 0, 0.0, 0.0
        for w in wk:
            m = mine_by_week[w]
            if not _has_lineup(m):
                per.append({"week": w, "on_roster": None, "started": None, "slot": None, "points": None})
                continue
            sts = [str(x) for x in m.get("starters") or []]
            on = sid in {str(x) for x in m.get("players") or []} or sid in sts
            pp = (m.get("players_points") or {}).get(sid)
            if sid in sts:
                i = sts.index(sid)
                spts = m.get("starters_points") or []
                pts = _num(spts[i]) if i < len(spts) else _num(pp)
                starts += 1
                s_pts += pts or 0.0
                r_pts += _num(pp) if pp is not None else (pts or 0.0)
                per.append({"week": w, "on_roster": True, "started": True,
                            "slot": starting[i] if i < len(starting) else None, "points": _r2(pts)})
            elif on:
                r_pts += _num(pp) or 0.0
                per.append({"week": w, "on_roster": True, "started": False, "slot": None, "points": _r2(_num(pp))})
            else:
                per.append({"week": w, "on_roster": False, "started": False, "slot": None, "points": None})
        rows.append({"pick": label(p), "round": _int(p.get("round")), "slot": slot, "pick_no": _int(p.get("pick_no")),
                     "player_id": sid, "name": _pick_name(p, players), "position": _pick_position(p, players),
                     "original_roster_id": orig,
                     "original_team_name": (names.get(orig) or {}).get("team_name") if orig is not None else None,
                     "via_trade": orig is not None and orig != roster_id,
                     "starts": starts, "starting_points": _r2(s_pts), "rostered_points": _r2(r_pts), "weeks": per})
    total_pts = sum(r["starting_points"] or 0.0 for r in rows)
    top = None
    if rows:
        best = max(rows, key=lambda r: (r["starting_points"] or 0.0, -(r["pick_no"] or 0)))
        top = {"player_id": best["player_id"], "name": best["name"], "starting_points": best["starting_points"],
               "share": round(best["starting_points"] / total_pts, 3) if total_pts else None}
    elsewhere = []
    for p in sorted(picks, key=lambda p: _int(p.get("pick_no")) or 0):
        by = _int(p.get("roster_id"))
        if owners.get(_int(p.get("draft_slot")) or -1) == roster_id and by is not None and by != roster_id:
            elsewhere.append({"pick": label(p), "selected_by_roster_id": by,
                              "team_name": (names.get(by) or {}).get("team_name"),
                              "player_id": str(p.get("player_id") or ""), "name": _pick_name(p, players)})
    out = {**empty, "available": True, "draft_id": did, "rows": rows, "coverage": coverage,
           "totals": {"selections": len(rows), "starts": sum(r["starts"] for r in rows),
                      "starting_points": _r2(total_pts)},
           "top": top, "own_picks_elsewhere": elsewhere}
    if not rows:
        out["reason"] = "no_selections"
        out["words"] = f"This team made no selections in the {season} rookie draft."
    return out


# ------------------------------------------------------------------------------------------------ age
def _birth(players: Mapping, sid: str) -> date | None:
    bd = (players.get(sid) or {}).get("birth_date")
    try:
        return date.fromisoformat(str(bd)[:10]) if bd else None
    except ValueError:
        return None


def age_at(players: Mapping, sid: str, as_of: date) -> int | None:
    """Whole years on ``as_of``; None without a birth date (``age`` is never read)."""
    b = _birth(players, sid)
    if b is None:
        return None
    return as_of.year - b.year - ((as_of.month, as_of.day) < (b.month, b.day))


def _older_key(players: Mapping, sid: str) -> tuple:
    """Smaller = older: an earlier birth date, else more years in the league, else unknown (then the id)."""
    b = _birth(players, sid)
    if b is not None:
        return (0, b.toordinal(), sid)
    ye = _int((players.get(sid) or {}).get("years_exp"))
    if ye is not None:
        return (1, -ye, sid)
    return (2, 0, sid)


def older_of(players: Mapping, a: str, b: str) -> tuple[str, str, str]:
    """(older, younger, basis): both birth dates → the earlier ("birth_date"); else both ``years_exp`` → more years
    ("years_exp"); else unknown ("unknown": the one with a known birth date or experience first, then the lower id)."""
    ba, bb = _birth(players, a), _birth(players, b)
    if ba is not None and bb is not None and ba != bb:
        return (a, b, "birth_date") if ba < bb else (b, a, "birth_date")
    ya, yb = _int((players.get(a) or {}).get("years_exp")), _int((players.get(b) or {}).get("years_exp"))
    if ya is not None and yb is not None and ya != yb:
        return (a, b, "years_exp") if ya > yb else (b, a, "years_exp")
    x, y = sorted((a, b), key=lambda s: _older_key(players, s))
    return x, y, "unknown"


# ------------------------------------------------------------------------------------------------ depth
def _week_players(m: Mapping, players: Mapping) -> list[LU.Player]:
    """The week's roster as the solver sees it: value = the week's ``players_points`` (no points = unvalued). IR /
    taxi players (``reserve`` / ``taxi`` on the week's record, when Sleeper carries them) cannot enter."""
    pp = m.get("players_points") or {}
    out_of_play = {str(x) for x in (m.get("reserve") or []) + (m.get("taxi") or [])}
    ids = list(dict.fromkeys([str(x) for x in m.get("starters") or [] if x and str(x) != "0"]
                             + [str(x) for x in m.get("players") or []]))
    out = []
    for sid in ids:
        d = players.get(sid) or {}
        fp = tuple(str(x).upper() for x in d.get("fantasy_positions") or []) or None
        out.append(LU.Player(id=sid, position=player_position(players, sid), value=_num(pp.get(sid)),
                             playable=sid not in out_of_play, fantasy_positions=fp))
    return out


def _seating(league: Mapping, starters: list[str]) -> dict[str, str]:
    """{player id: slot label} of the actual lineup (``parse_slots`` labels: RB1, RB2, FLEX, SUPER_FLEX)."""
    slot_list, _ = LU.parse_slots(league.get("roster_positions") or [])
    by_index: dict[int, str] = {}
    k = 0
    for i, t in enumerate(_starting_positions(league)):   # parse_slots drops unmodelled (IDP) slots: keep alignment
        if LU.slot_eligibility(t) is not None:
            by_index[i] = slot_list[k].label
            k += 1
    return {sid: by_index[i] for i, sid in enumerate(starters) if i in by_index and sid and sid != "0"}


def _fits(league: Mapping, ps: list[LU.Player]) -> bool:
    """Every one of ``ps`` can be seated at once in the league's starting slots."""
    lu = LU.solve([LU.Player(id=p.id, position=p.position, value=1.0, fantasy_positions=p.fantasy_positions)
                   for p in ps], league.get("roster_positions") or [], margins=False)
    return len(lu.starter_ids) == len(ps)


def remove_and_reseat(league: Mapping, m: Mapping, players: Mapping, out_id: str) -> dict:
    """One roster-week: remove ``out_id``; the other starters stay (as a set); the best-scoring bench player who fits
    enters (nobody if none fits or every candidate scores below 0); the chain against the actual seating."""
    roster = _week_players(m, players)
    by_id = {p.id: p for p in roster}
    starters = [str(x) for x in m.get("starters") or []]
    spts = m.get("starters_points") or []
    pts = {sid: _num(spts[i]) if i < len(spts) else _num((m.get("players_points") or {}).get(sid))
           for i, sid in enumerate(starters) if sid and sid != "0"}
    actual = sum(v or 0.0 for v in pts.values())
    current = _seating(league, starters)
    stay = [by_id[s] for s in current if s != out_id and s in by_id]
    bench = sorted((p for p in roster if p.id not in pts and p.playable and p.value is not None),
                   key=lambda p: (-p.value, p.id))
    enter = next((b for b in bench if b.value >= 0 and _fits(league, [*stay, b])), None)
    # the pool is exactly the lineup that results (stayers + the removed one + the entrant): the re-solve inside
    # replacement_chain can only re-seat, never re-pick, so the chain is "only the chain moves"
    # (values are lifted by SEAT so a negative score still sits: the chain's own totals are not used)
    def at(p: LU.Player, v: float | None) -> LU.Player:
        return LU.Player(id=p.id, position=p.position, value=(v or 0.0) + SEAT, fantasy_positions=p.fantasy_positions)
    pool = [*(at(p, pts.get(p.id)) for p in stay), at(by_id[out_id], pts.get(out_id))]
    if enter is not None:
        pool.append(at(enter, enter.value))
    ch = LU.replacement_chain(pool, league.get("roster_positions") or [], out_id, current=current) or {}
    removed = pts.get(out_id) or 0.0
    ceiling = actual - removed + (enter.value if enter is not None else 0.0)
    names: dict[str, str] = {}
    chain = []
    for c in ch.get("chain") or []:
        pid = c.get("player_id")
        if pid:
            names[pid] = player_name(players, pid)
        chain.append({"player_id": pid, "name": names.get(pid) if pid else None, "kind": c["kind"],
                      "from_slot": c["from_slot"], "to_slot": c["to_slot"]})
    return {"actual_points": _r2(actual), "ceiling_points": _r2(ceiling), "lost": _r2(actual - ceiling),
            "removed_points": _r2(removed), "enters": enter.id if enter is not None else None,
            "chain": chain, "chain_words": LU.chain_words(ch.get("chain") or [], names)}


def _person(players: Mapping, sid: str, as_of: date) -> dict:
    d = players.get(sid) or {}
    return {"player_id": sid, "name": player_name(players, sid), "position": player_position(players, sid),
            "nfl_team": d.get("team"), "birth_date": d.get("birth_date") or None,
            "years_exp": _int(d.get("years_exp")), "age_at": age_at(players, sid, as_of)}


def depth(league: Mapping, rosters: list, users: list, weeks: Mapping[int, list], players: Mapping, roster_id: int, *,
          as_of: date | None = None) -> dict:
    """DepthStory (docs/MY_SEASON.md): the same-position pair ``roster_id`` started together most often (≥ 3 weeks;
    tie → the pair holding the oldest player, then ids) and, for each week together, the older one removed: the
    historical ceiling of the lineup without him. ``as_of`` (default 1 January after the season) dates ``age_at``."""
    roster_id = int(roster_id)
    season = _int(league.get("season"))
    if as_of is None:
        as_of = date((season or date.today().year) + 1, 1, 1)
    fw = final_weeks(league, weeks)
    starting = _starting_positions(league)
    together: dict[tuple[str, str], list[int]] = {}
    for w, ms in fw.items():
        m = _mine(ms, roster_id)
        if not _has_lineup(m):
            continue
        slot_of = {str(x): (starting[i] if i < len(starting) else None)
                   for i, x in enumerate(m["starters"]) if x and str(x) != "0"}
        for a, b in combinations(sorted(slot_of), 2):
            pa = player_position(players, a)
            if pa not in PAIR_POSITIONS or pa != player_position(players, b):
                continue
            homes = {pa, "SUPER_FLEX"} if pa == "QB" else {pa}     # a QB's Superflex is his own slot
            if slot_of[a] in homes and slot_of[b] in homes:      # both in their own position's slots: not a depth call
                continue
            together.setdefault((a, b), []).append(w)
    counts = Counter({k: len(v) for k, v in together.items()})
    best_n = max(counts.values(), default=0)
    base = {"label": HISTORICAL_CEILING, "season": season, "pair": None, "weeks_together": [], "removed_id": None,
            "weeks": [], "totals": {"weeks": 0, "lost": None}}
    if best_n < MIN_PAIR_WEEKS:
        return {**base, "available": False, "reason": "no_pair",
                "words": (f"No two players at the same position started together, one of them in a flex slot, in "
                          f"{MIN_PAIR_WEEKS} or more weeks.")}

    def pair_key(k: tuple[str, str]) -> tuple:
        return tuple(sorted((_older_key(players, k[0]), _older_key(players, k[1]))))

    pair = min((k for k, n in counts.items() if n == best_n), key=pair_key)
    older, younger, older_basis = older_of(players, *pair)
    wt = sorted(together[pair])
    rows = []
    for w in wt:
        r = remove_and_reseat(league, _mine(fw[w], roster_id), players, older)
        rows.append({"week": w, **{k: r[k] for k in ("actual_points", "ceiling_points", "lost", "removed_points",
                                                     "enters", "chain")},
                     "words": f"Week {w} without {player_name(players, older)}: "
                              f"{r['chain_words'] or 'nobody replaces him'} — {r['ceiling_points']:.2f} instead of "
                              f"{r['actual_points']:.2f}."})
    return {**base, "available": True,
            "pair": {"older": _person(players, older, as_of), "younger": _person(players, younger, as_of),
                     "older_basis": older_basis},
            "weeks_together": wt, "removed_id": older, "weeks": rows,
            "totals": {"weeks": len(rows), "lost": _r2(sum(r["lost"] or 0.0 for r in rows))},
            "basis": ("Each week the pair started together, the older player is removed; the other starters stay "
                      "(they may slide between slots) and the best-scoring bench player who fits enters, all on that "
                      "week's actual scores. Only the chain moves: a historical ceiling, not a forecast.")}
