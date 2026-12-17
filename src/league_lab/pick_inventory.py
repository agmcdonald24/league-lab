"""Who owns which draft pick (DY-4's open half; docs/DYNASTY.md § "Pick inventory"; registry row pi1.0).

Pure functions over Sleeper's shapes: nothing is fetched here (``sleeper_client.Sleeper.traded_picks`` /
``draft_traded_picks`` / ``draft`` read them) and nothing is priced by a rule of ours (``price`` looks a pick up in
the DynastyProcess pick rows it is handed; a pick they do not list is ``unpriced``, never 0).

**The payloads this is written against** — Sleeper's public documentation (https://docs.sleeper.com/#drafts, "Get
traded picks": ``GET /league/<league_id>/traded_picks`` and ``GET /draft/<draft_id>/traded_picks``; "Get a specific
draft"; "Get all picks in a draft"; https://docs.sleeper.com/#get-transactions). **None of it has been seen against
live Sleeper data from this code**: Sleeper's host was not reachable where this was written, so the tests run on
synthetic fixtures (``api/tests/fixtures/make_dy8_fixtures.py``) shaped after the documentation:

* a traded pick: ``{"season": "2027", "round": 1, "roster_id": 3, "previous_owner_id": 3, "owner_id": 7}`` —
  ``roster_id`` is the ORIGINAL owner (whose pick it is), ``owner_id`` the roster that holds it now and
  ``previous_owner_id`` the roster it last came from. One row per pick that is not with its original owner (a pick
  traded back home may or may not be listed: both read the same here). Sleeper's convention: every roster owns its
  own pick in every round of every future season unless a row says otherwise.
* a draft: ``{"draft_id", "season", "type": "snake" | "linear" | "auction", "status": "pre_draft" | "drafting" |
  "paused" | "complete", "settings": {"rounds", "teams", "reversal_round"?}, "slot_to_roster_id": {"1": 4, …},
  "draft_order": {"<user_id>": 1, …}}`` — ``slot_to_roster_id`` (the single-draft call) or, without it,
  ``draft_order`` joined to the rosters' ``owner_id`` gives each slot's roster; neither: the order is not set.
* a pick made: ``{"pick_no", "round", "draft_slot", "roster_id", "picked_by", "player_id", "is_keeper"}`` —
  ``draft_slot`` is the column of the board (the ORIGINAL owner's slot in every round, snake or not) and
  ``roster_id`` the roster that made the pick (the owner after trades).
* a trade: a transaction of ``type: "trade"`` whose ``draft_picks`` rows have the traded pick's shape.

**Identity.** A pick is ``(season, round, original roster)`` — ``pick_key`` — so two first-rounders in one trade are
two picks (labelled by the team each came from), and a pick traded twice is one pick with a chain of owners.

**Spent or not.** An exercised pick (a selection exists in the draft's picks) is never returned as unspent: the pick
and the player it became are never both counted. A season's picks are unspent while its draft has not been held —
the draft object's status when there is one, else the league's (``pre_draft`` / ``drafting``: not yet).

**Slots.** A pick's slot is given only when its draft object exists and carries an order (``slot_status:
"confirmed"``, with the draft's status beside it — an order set before the draft can still be changed by the
commissioner); otherwise ``slot`` is None and ``slot_status`` is ``"unresolved"``. No slot is ever inferred from
standings: Sleeper's own lottery / reverse-standings order is not known until the draft object says it.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Mapping
from typing import Any

PROVIDER = "sleeper"
HELD = ("complete",)                         # a draft that has been held: every pick of it is exercised
NOT_HELD_LEAGUE = ("pre_draft", "drafting")  # no draft object: the league's status says whether its draft was held
ROUND_WORDS = {1: "1st", 2: "2nd", 3: "3rd"}
TIERS = ("early", "mid", "late")


def _int(v: Any) -> int | None:
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def pick_key(season: Any, round_: Any, original_roster_id: Any) -> str:
    """``"2027-1-3"``: season, round, the roster whose pick it originally is."""
    return f"{int(season)}-{int(round_)}-{int(original_roster_id)}"


def parse_key(key: str) -> tuple[int, int, int]:
    s, r, o = str(key).split("-")
    return int(s), int(r), int(o)


def round_word(round_: int) -> str:
    return ROUND_WORDS.get(int(round_), f"{int(round_)}th")


def label(pick: Mapping, names: Mapping[int, str] | None = None, *, my_roster: int | None = None) -> str:
    """"2027 1st (Team C's)" — the originating team always named when the pick is not with its original owner or when
    ``names`` is given, so two same-round picks read apart. With a confirmed slot: "2027 1.03 (Team C's)"."""
    season, rnd, orig = int(pick["season"]), int(pick["round"]), _int(pick.get("original_roster_id"))
    slot = pick.get("slot")
    head = f"{season} {rnd}.{int(slot):02d}" if slot is not None else f"{season} {round_word(rnd)}"
    if orig is None:
        return f"{head} (original team unresolved)"
    if my_roster is not None and orig == int(my_roster):
        return f"{head} (own)"
    who = (names or {}).get(orig) or f"roster {orig}"
    return f"{head} ({who}'s)"


# ------------------------------------------------------------------------------------------------ the draft's order
def slot_map(draft: Mapping | None, rosters: Iterable[Mapping] | None = None) -> dict[int, int]:
    """Slot → roster id for a draft whose order is set: ``slot_to_roster_id``, else ``draft_order`` (user id → slot)
    joined to the rosters' owners. ``{}`` when the draft carries no order, or one that does not cover every team (an
    order with holes is not an order)."""
    if not draft:
        return {}
    teams = _int((draft.get("settings") or {}).get("teams"))
    out: dict[int, int] = {}
    s2r = draft.get("slot_to_roster_id")
    if isinstance(s2r, Mapping):
        for k, v in s2r.items():
            slot, rid = _int(k), _int(v)
            if slot is not None and rid is not None:
                out[slot] = rid
    if not out and isinstance(draft.get("draft_order"), Mapping) and rosters is not None:
        by_owner = {str(r.get("owner_id")): _int(r.get("roster_id")) for r in rosters if r.get("owner_id")}
        for uid, slot in draft["draft_order"].items():
            rid, s = by_owner.get(str(uid)), _int(slot)
            if rid is not None and s is not None:
                out[s] = rid
    n = teams or len(out)
    if not out or len(out) < n or len(set(out.values())) != len(out):
        return {}
    return out


def _round_slots(rnd: int, teams: int, dtype: str, reversal_round: int | None) -> list[int]:
    """The slots in the order they pick in round ``rnd``: linear 1..n every round; snake back and forth, turning once
    more at ``reversal_round`` (third-round reversal) when the draft has one."""
    fwd = list(range(1, teams + 1))
    if dtype != "snake":
        return fwd
    flips = rnd - 1
    if reversal_round and rnd >= reversal_round:
        flips += 1
    return fwd if flips % 2 == 0 else fwd[::-1]


def _traded_index(traded_picks: Iterable[Mapping] | None) -> dict[tuple[int, int, int], Mapping]:
    out: dict[tuple[int, int, int], Mapping] = {}
    for t in traded_picks or []:
        if not isinstance(t, Mapping):
            continue
        s, r, o = _int(t.get("season")), _int(t.get("round")), _int(t.get("roster_id"))
        if s is None or r is None or o is None:
            continue
        out[(s, r, o)] = t
    return out


def draft_order(draft: Mapping | None, rosters: Iterable[Mapping] | None = None,
                traded_picks: Iterable[Mapping] | None = None, picks: Iterable[Mapping] | None = None, *,
                assumed_slots: Mapping[int, int] | None = None, rounds: int | None = None) -> dict:
    """Every pick of a draft in the order it is made, with the roster that owns each (trades resolved):

    ``{order, reason, draft_id, season, type, status, rounds, teams, picks: [{pick_no, round, slot,
    original_roster_id, owner_roster_id, traded, key, status, made, player_id, picked_by}]}``

    * ``order: "confirmed"`` — the draft object carries an order; every pick is ``status: "confirmed"``.
    * ``order: "simulated"`` — it carries none and the caller passed ``assumed_slots`` (slot → roster id, a
      hypothetical): the same list, every pick ``status: "simulated"``. Nothing here invents a slot.
    * ``order: "unsettled"`` — neither (or no draft, or an auction, which has no order): ``picks`` is empty and
      ``reason`` says why (``no_draft`` | ``auction`` | ``no_order`` | ``no_rounds``).

    A pick already made (``picks``: the draft's pick rows) carries its ``player_id`` and the roster that made it."""
    base = {"order": "unsettled", "reason": None, "draft_id": None, "season": None, "type": None, "status": None,
            "rounds": None, "teams": None, "picks": []}
    if not draft:
        return {**base, "reason": "no_draft"}
    settings = draft.get("settings") or {}
    dtype = str(draft.get("type") or "snake").lower()
    season = _int(draft.get("season"))
    base.update(draft_id=str(draft.get("draft_id") or "") or None, season=season, type=dtype, status=draft.get("status"))
    if dtype == "auction":
        return {**base, "reason": "auction"}
    slots = slot_map(draft, rosters)
    status = "confirmed"
    if not slots:
        if not assumed_slots:
            return {**base, "reason": "no_order"}
        slots = {int(k): int(v) for k, v in assumed_slots.items()}
        status = "simulated"
    teams = len(slots)
    n_rounds = _int(rounds) or _int(settings.get("rounds"))
    if not n_rounds:
        return {**base, "reason": "no_rounds", "teams": teams}
    traded = _traded_index(traded_picks)
    made = {_int(p.get("pick_no")): p for p in picks or [] if isinstance(p, Mapping) and p.get("player_id")}
    reversal = _int(settings.get("reversal_round")) or None
    out: list[dict] = []
    for rnd in range(1, n_rounds + 1):
        for i, slot in enumerate(_round_slots(rnd, teams, dtype, reversal)):
            pick_no = (rnd - 1) * teams + i + 1
            orig = slots[slot]
            row = traded.get((season, rnd, orig)) if season is not None else None
            owner = _int(row.get("owner_id")) if row else orig
            m = made.get(pick_no)
            if m is not None and _int(m.get("roster_id")) is not None:
                owner = _int(m.get("roster_id"))                    # the roster that made the pick is the fact
            out.append({"pick_no": pick_no, "round": rnd, "slot": slot, "original_roster_id": orig,
                        "owner_roster_id": owner, "traded": owner != orig,
                        "key": pick_key(season, rnd, orig) if season is not None else None, "status": status,
                        "made": m is not None, "player_id": str(m.get("player_id")) if m is not None else None,
                        "picked_by": (str(m.get("picked_by")) or None) if m is not None and m.get("picked_by") else None})
    return {**base, "order": status, "rounds": n_rounds, "teams": teams, "picks": out}


def between(picks_in_order: Iterable[Mapping] | Mapping | None, my_roster: int, from_pick: int | None = None) -> dict:
    """The selections between two consecutive picks of one roster, in order, a roster that picks twice listed twice:

    ``{order, reason, from_pick, to_pick, between: [pick, …], n, rosters: [{roster_id, picks, pick_nos}],
    confirmed, simulated}``

    ``picks_in_order``: ``draft_order``'s answer (or its ``picks`` list). ``from_pick``: the pick number of one of
    ``my_roster``'s picks (default: its next pick not yet made, else its first); ``to_pick`` is its next pick after
    that one (None when ``from_pick`` is its last: ``between`` is then empty and ``reason`` is ``last_pick``).
    Back-to-back picks give an empty list. An unsettled order gives ``order: "unsettled"`` and nothing else — no slot
    is invented. Each pick keeps its ``status`` (``confirmed`` | ``simulated``)."""
    reason = None
    if isinstance(picks_in_order, Mapping):
        reason = picks_in_order.get("reason")
        seq = list(picks_in_order.get("picks") or [])
    else:
        seq = list(picks_in_order or [])
    seq.sort(key=lambda p: _int(p.get("pick_no")) or 0)
    empty = {"order": "unsettled", "reason": reason or "no_order", "from_pick": None, "to_pick": None, "between": [],
             "n": 0, "rosters": [], "confirmed": 0, "simulated": 0}
    if not seq:
        return empty
    order = "simulated" if any(p.get("status") == "simulated" for p in seq) else "confirmed"
    mine = [p for p in seq if _int(p.get("owner_roster_id")) == int(my_roster)]
    if not mine:
        return {**empty, "order": order, "reason": "no_pick"}
    if from_pick is None:
        start = next((p for p in mine if not p.get("made")), mine[0])
    else:
        start = next((p for p in mine if _int(p.get("pick_no")) == int(from_pick)), None)
        if start is None:
            return {**empty, "order": order, "reason": "not_your_pick"}
    nxt = next((p for p in mine if (_int(p.get("pick_no")) or 0) > (_int(start.get("pick_no")) or 0)), None)
    if nxt is None:
        return {**empty, "order": order, "reason": "last_pick", "from_pick": start}
    lo, hi = _int(start.get("pick_no")) or 0, _int(nxt.get("pick_no")) or 0
    gap = [p for p in seq if lo < (_int(p.get("pick_no")) or 0) < hi]
    per: dict[int, dict] = {}
    for p in gap:
        rid = _int(p.get("owner_roster_id"))
        if rid is None:
            continue
        x = per.setdefault(rid, {"roster_id": rid, "picks": 0, "pick_nos": []})
        x["picks"] += 1
        x["pick_nos"].append(_int(p.get("pick_no")))
    return {"order": order, "reason": None, "from_pick": start, "to_pick": nxt, "between": gap, "n": len(gap),
            "rosters": list(per.values()), "confirmed": sum(1 for p in gap if p.get("status") == "confirmed"),
            "simulated": sum(1 for p in gap if p.get("status") == "simulated")}


# ------------------------------------------------------------------------------------------------ exercised picks
def exercised(drafts: Iterable[Mapping] | None, picks_by_draft: Mapping[str, Iterable[Mapping]] | None,
              rosters: Iterable[Mapping] | None = None, traded_picks: Iterable[Mapping] | None = None) -> list[dict]:
    """Every pick that became a selection: ``{key, season, round, slot, pick_no, original_roster_id,
    original_status, owner_roster_id, player_id, picked_by, is_keeper, draft_id, status: "exercised", provider}``.

    The original roster is the board column's (``draft_slot`` through the draft's order: ``original_status:
    "confirmed"``); without an order it is inferred only when it can be no other pick — the roster made exactly as
    many picks in the round as it held (its own unless traded away, plus those traded to it): ``"inferred"``;
    otherwise None and ``"unresolved"`` (``key`` None: an unresolved pick is never matched to a trade by guess)."""
    out: list[dict] = []
    rosters = list(rosters or [])
    traded = _traded_index(traded_picks)
    for d in drafts or []:
        if not isinstance(d, Mapping):
            continue
        did = str(d.get("draft_id") or "")
        season = _int(d.get("season"))
        rows = [p for p in (picks_by_draft or {}).get(did, []) or [] if isinstance(p, Mapping) and p.get("player_id")]
        if season is None or not rows:
            continue
        slots = slot_map(d, rosters)
        held: dict[tuple[int, int], list[int]] = defaultdict(list)       # (round, owner) → the originals it holds
        if not slots:
            ids = sorted({_int(r.get("roster_id")) for r in rosters if _int(r.get("roster_id")) is not None}
                         | {_int(p.get("roster_id")) for p in rows if _int(p.get("roster_id")) is not None})
            rounds = sorted({_int(p.get("round")) for p in rows if _int(p.get("round"))})
            for rnd in rounds:
                for orig in ids:
                    row = traded.get((season, rnd, orig))
                    held[(rnd, _int(row.get("owner_id")) if row else orig)].append(orig)
        made_by: dict[tuple[int, int], int] = defaultdict(int)
        for p in rows:
            made_by[(_int(p.get("round")) or 0, _int(p.get("roster_id")) or 0)] += 1
        for p in sorted(rows, key=lambda p: _int(p.get("pick_no")) or 0):
            rnd, owner, slot = _int(p.get("round")), _int(p.get("roster_id")), _int(p.get("draft_slot"))
            orig, ostatus = None, "unresolved"
            if slots and slot in slots:
                orig, ostatus = slots[slot], "confirmed"
            elif not slots and rnd is not None and owner is not None:
                cands = held.get((rnd, owner), [])
                if len(cands) == 1 and made_by[(rnd, owner)] == 1:
                    orig, ostatus = cands[0], "inferred"
            out.append({"key": pick_key(season, rnd, orig) if (orig is not None and rnd is not None) else None,
                        "season": season, "round": rnd, "slot": slot, "pick_no": _int(p.get("pick_no")),
                        "original_roster_id": orig, "original_status": ostatus, "owner_roster_id": owner,
                        "player_id": str(p.get("player_id")), "picked_by": str(p.get("picked_by") or "") or None,
                        "is_keeper": bool(p.get("is_keeper")), "draft_id": did, "status": "exercised",
                        "provider": {"provider": PROVIDER, "draft_id": did, "league_id": str(d.get("league_id") or "") or None}})
    return out


# ------------------------------------------------------------------------------------------------ the inventory
def _season_draft(league: Mapping, drafts: Iterable[Mapping], season: int) -> Mapping | None:
    ds = [d for d in drafts if isinstance(d, Mapping) and _int(d.get("season")) == season]
    if not ds:
        return None
    lid = str(league.get("draft_id") or "")
    return next((d for d in ds if str(d.get("draft_id") or "") == lid), None) or (ds[0] if len(ds) == 1 else None) \
        or max(ds, key=lambda d: _int(d.get("start_time")) or 0)


def inventory(league: Mapping, rosters: Iterable[Mapping], traded_picks: Iterable[Mapping] | None,
              drafts: Iterable[Mapping] | None = None, picks_by_draft: Mapping[str, Iterable[Mapping]] | None = None, *,
              seasons_ahead: int | None = None, rounds: int | None = None, rookie_rounds: int | None = None) -> dict:
    """Every unspent pick of the league, by who holds it:

    ``{available, reason, words, league_id, season, league_type, first_unspent_season, seasons, rounds,
    rounds_source, picks: [pick], by_roster: {roster_id: [key]}, traded_away: {roster_id: [key]}, exercised,
    coverage}``

    a pick: ``{key, season, round, original_roster_id, owner_roster_id, previous_owner_roster_id, traded, slot,
    slot_status ("confirmed" | "unresolved"), pick_no, draft_id, draft_status, status: "unspent", provider}``.

    * **Seasons**: from the first season whose draft has not been held through the last season a traded pick names,
      and at least next season in a dynasty or keeper league (``seasons_ahead``: exactly that many seasons instead).
      A redraft league has no future picks of its own: only its unheld draft and any season a traded pick names.
    * **Rounds**: ``rounds`` when given, else the league's ``settings.draft_rounds``, else ``rookie_rounds`` (the
      caller's last rookie draft); none of them: ``available: False``, ``reason: "rounds_unknown"`` — a number of
      rounds is not assumed.
    * ``exercised``: the selections already made in the drafts given (``exercised()``), so a caller can show what a
      spent pick became; none of them is in ``picks``.
    * ``coverage``: what was read — the traded rows, the rows that name a spent or out-of-range pick, each season's
      slot status. Sleeper lists only picks away from home, so "no rows" reads as "nobody has traded a pick" and
      cannot be told apart from a league whose traded picks were not read: the caller says which it asked for."""
    rosters = [r for r in rosters or [] if isinstance(r, Mapping)]
    drafts = [d for d in drafts or [] if isinstance(d, Mapping)]
    settings = league.get("settings") or {}
    ltype = {0: "redraft", 1: "keeper", 2: "dynasty"}.get(_int(settings.get("type")) or 0, "redraft")
    season = _int(league.get("season"))
    ids = sorted({_int(r.get("roster_id")) for r in rosters if _int(r.get("roster_id")) is not None})
    base = {"available": False, "reason": None, "words": None, "league_id": str(league.get("league_id") or ""),
            "season": season, "league_type": ltype, "first_unspent_season": None, "seasons": [], "rounds": None,
            "rounds_source": None, "picks": [], "by_roster": {}, "traded_away": {}, "exercised": [],
            "coverage": {"traded_rows": 0, "traded_rows_spent": 0, "traded_rows_unknown_roster": 0, "slots": {}}}
    if season is None or not ids:
        return {**base, "reason": "no_league", "words": "The league's season or rosters could not be read."}
    n_rounds, source = None, None
    for v, src in ((rounds, "given"), (settings.get("draft_rounds"), "league_settings"), (rookie_rounds, "last_rookie_draft")):
        if _int(v):
            n_rounds, source = int(v), src
            break
    done = exercised(drafts, picks_by_draft, rosters, traded_picks)
    if n_rounds is None:
        return {**base, "reason": "rounds_unknown", "exercised": done,
                "words": "The number of rounds of this league's future drafts is not known: no draft_rounds setting and no rookie draft to read."}
    cur = _season_draft(league, drafts, season)
    if cur is not None:
        held = str(cur.get("status") or "") in HELD
    else:
        held = str(league.get("status") or "") not in NOT_HELD_LEAGUE
    first = season + 1 if held else season
    traded = _traded_index(traded_picks)
    spent_rows = sum(1 for (s, _r, _o) in traded if s < first)
    unknown_rows = sum(1 for (_s, _r, o), t in traded.items() if o not in ids or _int(t.get("owner_id")) not in ids)
    future = sorted({s for (s, _r, _o) in traded if s >= first})
    if seasons_ahead:
        seasons = list(range(first, first + int(seasons_ahead)))
    else:
        last = max([first if not held else 0] + future + ([season + 1] if ltype != "redraft" else []))
        seasons = list(range(first, last + 1)) if last >= first else []
    made_keys = {x["key"] for x in done if x["key"]}
    made_nos = {(x["draft_id"], x["pick_no"]) for x in done}
    picks: list[dict] = []
    slots_cov: dict[str, str] = {}
    for s in seasons:
        d = _season_draft(league, drafts, s)
        smap = slot_map(d, rosters) if d is not None else {}
        by_roster_slot = {rid: slot for slot, rid in smap.items()}
        slots_cov[str(s)] = "confirmed" if smap else "unresolved"
        dtype = str((d or {}).get("type") or "snake").lower()
        reversal = _int(((d or {}).get("settings") or {}).get("reversal_round")) or None
        did = (str(d.get("draft_id") or "") or None) if d is not None else None
        for rnd in range(1, n_rounds + 1):
            order = _round_slots(rnd, len(smap), dtype, reversal) if smap and dtype != "auction" else []
            for orig in ids:
                key = pick_key(s, rnd, orig)
                slot = by_roster_slot.get(orig)
                pick_no = ((rnd - 1) * len(smap) + order.index(slot) + 1) if (slot is not None and slot in order) else None
                if key in made_keys or (did is not None and pick_no is not None and (did, pick_no) in made_nos):
                    continue                                   # exercised: the player it became is the asset now
                row = traded.get((s, rnd, orig))
                owner = _int(row.get("owner_id")) if row else orig
                prev = _int(row.get("previous_owner_id")) if row else None
                picks.append({"key": key, "season": s, "round": rnd, "original_roster_id": orig,
                              "owner_roster_id": owner, "previous_owner_roster_id": prev if owner != orig else None,
                              "traded": owner != orig, "slot": slot, "slot_status": "confirmed" if slot is not None else "unresolved",
                              "pick_no": pick_no, "draft_id": did, "draft_status": d.get("status") if d is not None else None,
                              "status": "unspent",
                              "provider": {"provider": PROVIDER, "league_id": base["league_id"], "draft_id": did}})
    picks.sort(key=lambda p: (p["season"], p["round"], p["slot"] if p["slot"] is not None else 10_000, p["original_roster_id"]))
    by_roster: dict[int, list[str]] = {rid: [] for rid in ids}
    away: dict[int, list[str]] = {rid: [] for rid in ids}
    for p in picks:
        by_roster.setdefault(p["owner_roster_id"], []).append(p["key"])
        if p["traded"]:
            away.setdefault(p["original_roster_id"], []).append(p["key"])
    return {**base, "available": True, "first_unspent_season": first, "seasons": seasons, "rounds": n_rounds,
            "rounds_source": source, "picks": picks, "by_roster": by_roster, "traded_away": away, "exercised": done,
            "words": (f"{len(picks)} unspent picks, {seasons[0]}–{seasons[-1]}" if len(seasons) > 1 else
                      f"{len(picks)} unspent picks, {seasons[0]}" if seasons else "No unspent picks to list.")
                     + (f": {sum(1 for p in picks if p['traded'])} held by another team than the original." if seasons else ""),
            "coverage": {"traded_rows": len(traded), "traded_rows_spent": spent_rows,
                         "traded_rows_unknown_roster": unknown_rows, "slots": slots_cov}}


# ------------------------------------------------------------------------------------------------ the chain
def trade_assets(transaction: Mapping) -> list[dict]:
    """The picks one trade moved: ``[{key, season, round, original_roster_id, from_roster_id, to_roster_id,
    transaction_id, created}]`` — the join from a recap's trade to ``pick_chain`` (two firsts in one trade are two
    rows, told apart by ``original_roster_id``). ``[]`` for anything but a completed trade."""
    if str(transaction.get("type") or "") != "trade" or str(transaction.get("status") or "complete") != "complete":
        return []
    out = []
    when = _int(transaction.get("status_updated")) or _int(transaction.get("created"))
    for dp in transaction.get("draft_picks") or []:
        s, r, o = _int(dp.get("season")), _int(dp.get("round")), _int(dp.get("roster_id"))
        if s is None or r is None or o is None:
            continue
        out.append({"key": pick_key(s, r, o), "season": s, "round": r, "original_roster_id": o,
                    "from_roster_id": _int(dp.get("previous_owner_id")), "to_roster_id": _int(dp.get("owner_id")),
                    "transaction_id": str(transaction.get("transaction_id") or "") or None, "created": when,
                    "leg": _int(transaction.get("leg"))})
    return out


def pick_chains(traded_picks: Iterable[Mapping] | None = None, transactions: Iterable[Mapping] | None = None,
                exercised_picks: Iterable[Mapping] | None = None, *, keys: Iterable[str] | None = None) -> dict[str, dict]:
    """Key → the pick's chain, for every pick a trade, a traded row or a selection names (``keys``: also these):

    ``{key, season, round, original_roster_id, owners: [roster_id, …], owner_roster_id, hops: [{transaction_id,
    created, leg, from_roster_id, to_roster_id}], history ("untraded" | "complete" | "partial"), gaps:
    [{after, before, direct}], status ("exercised" | "unspent"), selection: {player_id, pick_no, slot, draft_id,
    picked_by, roster_id} | None}``

    ``owners`` runs from the original roster to the holder (or the roster that made the pick), one entry per owner
    in order — a pick traded twice has three. ``hops`` are the trades read, oldest first. ``history: "complete"``:
    every change of owner has its trade. ``"partial"``: some change has none (a deal made in a season whose
    transactions were not passed): ``gaps`` names each — ``direct: True`` when Sleeper's traded row itself says the
    pick went straight from ``after`` to ``before``, False when other owners may sit between them. The owners are
    in the right order as far as they are known; nothing is filled in.
    ``status`` is "exercised" only when a selection is given: its player is then the asset, never the pick too."""
    hops: dict[str, list[dict]] = defaultdict(list)
    for t in transactions or []:
        if isinstance(t, Mapping):
            for a in trade_assets(t):
                hops[a["key"]].append({k: a[k] for k in ("transaction_id", "created", "leg", "from_roster_id", "to_roster_id")})
    traded = {pick_key(*k): v for k, v in _traded_index(traded_picks).items()}
    sel = {x["key"]: x for x in exercised_picks or [] if x.get("key")}
    out: dict[str, dict] = {}
    for key in sorted({*hops, *traded, *sel, *(str(k) for k in keys or [])}):
        season, rnd, orig = parse_key(key)
        owners = [orig]
        hs = sorted(hops.get(key, []), key=lambda h: (h["created"] or 0, h["leg"] or 0))
        for h in hs:
            f, t = h["from_roster_id"], h["to_roster_id"]
            if f is not None and f != owners[-1]:
                owners.append(f)                                # an owner no trade read brought it to
            if t is not None:
                owners.append(t)
        s = sel.get(key)
        row = traded.get(key)
        row_pair = (_int(row.get("previous_owner_id")), _int(row.get("owner_id"))) if row else None
        final = _int(s.get("owner_roster_id")) if s else (row_pair[1] if row_pair else None)
        if final is not None and final != owners[-1]:
            prev = row_pair[0] if row_pair else None
            if prev is not None and prev not in (owners[-1], final):
                owners.append(prev)
            owners.append(final)
        read = {(h["from_roster_id"], h["to_roster_id"]) for h in hs}
        gaps = [{"after": a, "before": b, "direct": (a, b) == row_pair}
                for a, b in zip(owners, owners[1:], strict=False) if (a, b) not in read]
        out[key] = {"key": key, "season": season, "round": rnd, "original_roster_id": orig, "owners": owners,
                    "owner_roster_id": owners[-1], "hops": hs,
                    "history": "untraded" if len(owners) == 1 else ("partial" if gaps else "complete"), "gaps": gaps,
                    "status": "exercised" if s else "unspent",
                    "selection": ({"player_id": s["player_id"], "pick_no": s.get("pick_no"), "slot": s.get("slot"),
                                   "draft_id": s.get("draft_id"), "picked_by": s.get("picked_by"),
                                   "roster_id": s.get("owner_roster_id")} if s else None)}
    return out


def pick_chain(key: str, traded_picks: Iterable[Mapping] | None = None, transactions: Iterable[Mapping] | None = None,
               exercised_picks: Iterable[Mapping] | None = None) -> dict:
    """One pick's chain (``pick_chains``'s entry): trade → pick → next owner(s) → the selection it became."""
    return pick_chains(traded_picks, transactions, exercised_picks, keys=[key])[key]


# ------------------------------------------------------------------------------------------------ the market's price
def tier_of(slot: int, teams: int) -> str | None:
    """early | mid | late: the third of the round a slot falls in (DynastyProcess's own split); None without both."""
    if not slot or not teams or slot > teams:
        return None
    return TIERS[min(2, (int(slot) - 1) * 3 // int(teams))]


def price(pick: Mapping, value_picks: Iterable[Any], flavour: str, *, teams: int | None = None) -> dict:
    """What the value file says a pick is worth — ``{status, value, min, max, labels, flavour}``, the first that the
    file supports:

    * ``exact`` — the pick's slot is confirmed and the file lists that season, round and slot (``value``);
    * ``tier`` — the slot is confirmed and the file lists its third of the round ("2027 Early 1st") (``value``);
    * ``range`` — the slot is not confirmed: the lowest and highest value the file gives that season's round, from
      its slot rows or its Early / Mid / Late rows (``min``–``max``; ``value`` None — a midpoint would be invented);
    * ``round`` — the file lists the round as a whole ("2028 1st") (``value``);
    * ``unpriced`` — the file has nothing for that season and round: every number None. Never 0.

    ``value_picks``: ``dynasty_values.ValueTable.picks`` (anything with ``season, round, slot, tier, label`` and
    ``value(flavour)``)."""
    season, rnd = int(pick["season"]), int(pick["round"])
    rows = [p for p in value_picks if p.season == season and p.round == rnd and p.value(flavour) is not None]
    out = {"status": "unpriced", "value": None, "min": None, "max": None, "labels": [], "flavour": flavour}
    if not rows:
        return out
    slot = pick.get("slot") if pick.get("slot_status", "confirmed") == "confirmed" else None
    if slot is not None:
        hit = next((p for p in rows if p.slot == int(slot)), None)
        if hit is not None:
            v = int(hit.value(flavour))
            return {**out, "status": "exact", "value": v, "min": v, "max": v, "labels": [hit.label]}
        tier = tier_of(int(slot), int(teams or 0))
        hit = next((p for p in rows if p.slot is None and p.tier == tier), None) if tier else None
        if hit is not None:
            v = int(hit.value(flavour))
            return {**out, "status": "tier", "value": v, "min": v, "max": v, "labels": [hit.label]}
    spread = [p for p in rows if p.slot is not None] or [p for p in rows if p.tier is not None]
    if slot is None and spread:
        vals = [int(p.value(flavour)) for p in spread]
        lo = min(spread, key=lambda p: p.value(flavour))
        hi = max(spread, key=lambda p: p.value(flavour))
        return {**out, "status": "range", "min": min(vals), "max": max(vals), "labels": [lo.label, hi.label]}
    whole = next((p for p in rows if p.slot is None and p.tier is None), None)
    if whole is not None:
        v = int(whole.value(flavour))
        return {**out, "status": "round", "value": v, "min": v, "max": v, "labels": [whole.label]}
    if spread:                                    # a confirmed slot the file has no row or tier for: the round's range
        vals = [int(p.value(flavour)) for p in spread]
        return {**out, "status": "range", "min": min(vals), "max": max(vals),
                "labels": [min(spread, key=lambda p: p.value(flavour)).label, max(spread, key=lambda p: p.value(flavour)).label]}
    return out
