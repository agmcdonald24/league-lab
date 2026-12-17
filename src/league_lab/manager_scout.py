"""Manager scouting beyond the profile (docs/DYNASTY.md § "Between my picks" and § "Manager comparison"; registry
rows bp1.0 and mc1.0): who picks between two of my picks and what they did at that cost before, and the managers
compared across seasons.

Pure functions over ``draft_intel.events``'s rows and Sleeper's shapes: nothing is fetched here and nothing is a
probability. Three annual drafts cannot support one, so every finding is a count with its sample ("3 of 5
intervening managers took a QB at comparable cost in 9 qualifying prior drafts").

**Between my picks** (``between_view``). The draft is the league's next open draft: the newest season's draft that
is not complete, else the draft of the first season whose picks are unspent (``pick_inventory.inventory``), which
has no draft object yet.

* The order is ``pick_inventory.draft_order``'s: ``confirmed`` when the draft object carries an order (trades
  resolved, a roster that picks twice listed twice), else ``unsettled`` — and then nothing is listed unless the
  caller chose a **scenario**, which is labelled ``simulated`` on every pick it places:
  ``order="last"`` repeats the order of the last counted draft (by roster); ``slot=N`` puts my roster in slot N and
  leaves every other slot's manager unset (only where no traded pick has to be placed). No slot is ever invented.
* **Comparable cost** (``COST_ROUNDS``): a manager's picks in the same round ± 1 of the prior counted drafts (the
  rookie drafts in a chain that has them). The sample is said: picks and drafts.
* **Needs** (``roster_needs``): the league's legal starting slots (``roster_positions``) against the roster's depth
  now plus the picks already made in this draft. ``short``: fewer players than the position's own starting slots;
  ``thin``: fewer than its own slots plus the flex slots it may fill; ``covered`` otherwise. In a redraft league
  before the draft there is no roster to read: needs are ``unknown`` until a selection exists.
* **Competition** before my next turn, by position: how many of the intervening managers took the position at
  comparable cost, in how many qualifying prior drafts, and how many are short at it.

**Manager comparison** (``compare``): per manager, the draft return against comparable pick cost, the picks behind
it, activity (transactions per season), trade partners with the deals themselves, and potential partners whose
roster needs complement each other today. No estimate of anyone's willingness to trade. A season Sleeper does not
serve is ``unavailable`` and named; the seasons counted are always listed.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Mapping
from typing import Any

from . import draft_class as DC
from . import draft_intel as DI
from . import pick_inventory as PI

POSITIONS = ("QB", "RB", "WR", "TE")
FLEX_SLOTS: dict[str, tuple[str, ...]] = {"FLEX": ("RB", "WR", "TE"), "SUPER_FLEX": ("QB", "RB", "WR", "TE"),
                                         "REC_FLEX": ("WR", "TE"), "WRRB_FLEX": ("RB", "WR")}
COST_ROUNDS = 1                # comparable cost: the same round ± this many
OPEN_STATUSES = DI.OPEN_STATUSES
COST_WORDS = "Comparable cost: his picks in the same round, one round earlier or one round later, in the prior drafts counted."
NEED_WORDS = ("Needs: the league's starting slots against the roster's players now and the picks already made in this draft. "
              "Short = fewer players than the position's own starting slots; thin = fewer than those plus the flex slots it may fill.")
NO_PROBABILITY_WORDS = "Counts, not probabilities: a few drafts a year cannot support a percentage."


def _int(v: Any) -> int | None:
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


# ------------------------------------------------------------------------------------------------ needs
def lineup_slots(roster_positions: Iterable[str] | None) -> dict:
    """``{own: {QB: 1, …}, flex: {QB: 1, …}}`` — a position's own starting slots, and the flex slots it may fill."""
    own: Counter = Counter()
    flex: Counter = Counter()
    for s in roster_positions or []:
        s = str(s).upper()
        if s in POSITIONS:
            own[s] += 1
        elif s in FLEX_SLOTS:
            for p in FLEX_SLOTS[s]:
                flex[p] += 1
    return {"own": {p: int(own.get(p, 0)) for p in POSITIONS}, "flex": {p: int(flex.get(p, 0)) for p in POSITIONS}}


def roster_needs(roster_positions: Iterable[str] | None, held: Iterable[str] | None, drafted: Iterable[str] = ()) -> dict:
    """A roster's need by position from the legal starting slots, its depth and the picks already made in this draft.

    ``held``: the position of every player on the roster now (None: no roster to read → ``status: "unknown"``).
    ``drafted``: the positions it has already taken in this draft and that are not on ``held`` yet."""
    slots = lineup_slots(roster_positions)
    drafted = [str(p).upper() for p in drafted]
    if held is None and not drafted:
        return {"status": "unknown", "reason": "no_roster",
                "words": "Needs unknown: no roster or selection to read before the draft.", "positions": None, "short": [], "thin": []}
    have = Counter(str(p).upper() for p in (held or []))
    got = Counter(drafted)
    out: dict[str, dict] = {}
    for p in POSITIONS:
        n = have.get(p, 0) + got.get(p, 0)
        own, fx = slots["own"][p], slots["flex"][p]
        out[p] = {"starters": own, "flex": fx, "have": n, "drafted_now": int(got.get(p, 0)),
                  "status": "short" if n < own else "thin" if n < own + fx else "covered"}
    short = [p for p in POSITIONS if out[p]["status"] == "short"]
    thin = [p for p in POSITIONS if out[p]["status"] == "thin"]
    words = ("Short at " + ", ".join(f"{p} ({out[p]['have']} for {out[p]['starters']} slot{'' if out[p]['starters'] == 1 else 's'})" for p in short)
             if short else "Thin at " + ", ".join(f"{p} ({out[p]['have']} for {out[p]['starters'] + out[p]['flex']} with flex)" for p in thin)
             if thin else "Every starting slot covered")
    return {"status": "known", "reason": None, "words": words + ".", "positions": out, "short": short, "thin": thin}


# ------------------------------------------------------------------------------------------------ the open draft
def open_draft(newest: Mapping) -> Mapping | None:
    """The newest season's draft that has not been held (``pre_draft`` / ``drafting`` / ``paused``), or None."""
    ds = [d for d in newest.get("drafts") or [] if isinstance(d, Mapping) and str(d.get("status") or "") in OPEN_STATUSES]
    if not ds:
        return None
    lid = str((newest.get("league") or {}).get("draft_id") or "")
    return next((d for d in ds if str(d.get("draft_id") or "") == lid), None) or max(ds, key=lambda d: _int(d.get("start_time")) or 0)


def _history(rows: list[dict], uid: str | None, rnd: int, skip_draft: str | None) -> dict:
    """His picks at comparable cost (round ``rnd`` ± COST_ROUNDS) in the prior counted drafts, with the sample."""
    lo, hi = max(1, rnd - COST_ROUNDS), rnd + COST_ROUNDS
    mine = [r for r in rows if uid and r["counted"] and r["user_id"] == uid and r["draft_id"] != skip_draft and lo <= r["round"] <= hi]
    drafts = sorted({(r["season"], r["draft_id"]) for r in mine})
    pos = Counter(r["position"] for r in mine)
    by_pos_drafts = {p: len({r["draft_id"] for r in mine if r["position"] == p}) for p in POSITIONS}
    return {"rounds": [lo, hi], "picks": len(mine), "drafts": len(drafts), "seasons": sorted({s for s, _ in drafts}),
            "positions": {p: int(pos.get(p, 0)) for p in (*POSITIONS, DI.OTHER)}, "drafts_with": by_pos_drafts,
            "rows": [{"season": r["season"], "round": r["round"], "pick_no": r["pick_no"], "player_name": r["player_name"],
                      "position": r["position"]} for r in sorted(mine, key=lambda r: (-r["season"], r["pick_no"] or 0))],
            "words": (f"{len(mine)} pick{'' if len(mine) == 1 else 's'} in rounds {lo}–{hi} of {len(drafts)} prior draft{'' if len(drafts) == 1 else 's'}"
                      if mine else "No prior pick at this cost: missing history")}


def between_view(seasons: list[dict], ev: Mapping, *, team: int | None, draft: Mapping | None = None,
                 traded_picks: Iterable[Mapping] | None = None, position_of: Callable[[str], str | None] | None = None,
                 order: str | None = None, slot: int | None = None) -> dict:
    """"Between my picks" for roster ``team`` in the league's next open draft (the module docstring's rules).

    ``draft``: the open draft's own object (the single-draft call, which carries ``slot_to_roster_id``) when the
    caller read it; ``traded_picks``: the league's; ``position_of``: Sleeper id → position (for the rosters' depth);
    ``order`` / ``slot``: the scenario the user chose (never a default)."""
    newest = seasons[0]
    league = newest["league"]
    rosters = [r for r in newest.get("rosters") or [] if isinstance(r, Mapping)]
    names = DI._names(newest.get("users") or [])
    owner = DI._owner_by_roster(rosters)
    ltype = DC.league_type(league)
    basis = ev["basis"]
    season_now = _int(league.get("season")) or 0
    listed = open_draft(newest)
    od = draft if (draft and listed and str(draft.get("draft_id")) == str(listed.get("draft_id"))) else listed
    cdrafts = sorted((d for d in ev["drafts"] if d["counted"] and d["status"] == "complete"), key=lambda d: (d["season"], d["draft_id"]))
    ref = cdrafts[-1] if cdrafts else None
    ref_rec = next((s for s in seasons if any(str(d.get("draft_id")) == (ref or {}).get("draft_id") for d in s.get("drafts") or [])), None)
    ref_obj = next((d for d in (ref_rec or {}).get("drafts") or [] if str(d.get("draft_id")) == (ref or {}).get("draft_id")), None)
    traded = [t for t in traded_picks or [] if isinstance(t, Mapping)]

    def team_of(rid: int | None) -> dict | None:
        if rid is None or rid not in owner:
            return None
        nm = names.get(owner[rid]) or {}
        return {"roster_id": rid, "user_id": owner[rid] or None, "team_name": nm.get("team_name") or f"Team {rid}",
                "display_name": nm.get("display_name") or f"Team {rid}"}

    if od is not None:
        target_season = _int(od.get("season")) or season_now
        made = [p for p in (newest.get("picks") or {}).get(str(od.get("draft_id")), []) if isinstance(p, Mapping)]
    else:
        inv = PI.inventory(league, rosters, traded, newest.get("drafts") or [], newest.get("picks") or {},
                           rookie_rounds=(ref or {}).get("rounds") if basis == "rookie" else None, rounds=None if basis == "rookie" else (ref or {}).get("rounds"))
        target_season = inv.get("first_unspent_season") or season_now + 1
        made = []
    kind_words = "rookie draft" if basis == "rookie" else "draft"
    base = {"available": True, "league_type": ltype, "basis": basis,
            "draft": {"draft_id": str(od.get("draft_id")) if od else None, "season": target_season, "exists": od is not None,
                      "status": od.get("status") if od else None, "type": str(od.get("type") or "").lower() or None if od else None,
                      "rounds": _int((od.get("settings") or {}).get("rounds")) if od else None, "kind_words": kind_words,
                      "words": (f"The {target_season} {kind_words} ({str(od.get('status')).replace('_', ' ')})" if od
                                else f"The {target_season} {kind_words}: Sleeper has no draft object for it yet")},
            "order": "unsettled", "reason": None, "words": "", "scenario": None, "scenarios": [],
            "my_roster": team, "my_picks": [], "gaps": [], "default_gap": None, "holdings": [],
            "needs_status": "unknown", "needs_words": "", "cost_words": COST_WORDS, "need_rule_words": NEED_WORDS,
            "evidence_words": NO_PROBABILITY_WORDS,
            "history": {"drafts": len(cdrafts), "seasons": sorted({d["season"] for d in cdrafts}),
                        "words": (f"Past picks are read from {len(cdrafts)} prior {kind_words}{'' if len(cdrafts) == 1 else 's'} "
                                  f"({', '.join(str(s) for s in sorted({d['season'] for d in cdrafts}))})." if cdrafts
                                  else f"No prior {kind_words} to read: a first-year league has no history to compare.")}}
    if team is None or int(team) not in owner:
        return {**base, "available": False, "reason": "no_team", "words": "Pick your team to see who drafts between your picks."}
    team = int(team)

    # ---- the order: confirmed from the draft object, else the scenario the user chose, else unsettled
    template = od or ({"draft_id": None, "season": str(target_season), "type": (ref_obj or {}).get("type") or "snake", "status": None,
                       "settings": {"rounds": (ref or {}).get("rounds"), "teams": len(owner)}} if ref else None)
    season_traded = [t for t in traded if _int(t.get("season")) == target_season]
    res = PI.draft_order(od, rosters, traded, made) if od is not None else {"order": "unsettled", "reason": "no_draft", "picks": []}
    scenario = None
    last_map = PI.slot_map(ref_obj, (ref_rec or {}).get("rosters") or []) if ref_obj else {}
    last_ok = bool(last_map) and set(last_map.values()) == set(owner)
    scenarios = [
        {"key": "last", "label": f"Repeat the {ref['season']} order" if ref else "Repeat the last order", "available": last_ok,
         "reason": None if last_ok else ("no_prior_draft" if not ref else "no_prior_order" if not last_map else "rosters_changed")},
        {"key": "slot", "label": "Choose my slot", "available": template is not None and not season_traded and (od is None or res["order"] == "unsettled"),
         "slots": list(range(1, len(owner) + 1)),
         "reason": None if (template is not None and not season_traded) else ("no_rounds" if template is None else "traded_picks")},
    ]
    if res["order"] == "unsettled" and res.get("reason") != "auction" and template is not None:
        assumed = None
        if order == "last" and last_ok:
            assumed = dict(last_map)
            scenario = {"kind": "last", "slot": next((s for s, r in last_map.items() if r == team), None), "source_season": ref["season"],
                        "words": f"A scenario, not the real order: the {ref['season']} order repeated"
                                 + ("" if od else f", with the {ref['season']} draft's rounds and type") + ". Every pick below is simulated."}
        elif slot is not None and scenarios[1]["available"] and 1 <= int(slot) <= len(owner):
            assumed = {s: -s for s in range(1, len(owner) + 1)}                     # a negative id: nobody is set in that slot
            assumed[int(slot)] = team
            scenario = {"kind": "slot", "slot": int(slot), "source_season": ref["season"] if (ref and not od) else None,
                        "words": f"A scenario, not the real order: you in slot {int(slot)}; nobody else's slot is set"
                                 + ("" if od or not ref else f"; rounds and type copied from the {ref['season']} draft") + ". Every pick below is simulated."}
        if assumed is not None:
            res = PI.draft_order(template, rosters, traded, made, assumed_slots=assumed)
    base["scenarios"] = scenarios
    base["scenario"] = scenario
    base["order"] = res["order"]
    base["draft"]["rounds"] = res.get("rounds") or base["draft"]["rounds"]
    base["draft"]["type"] = res.get("type") or base["draft"]["type"]

    # ---- needs: known from the rosters (dynasty / keeper, or a draft under way); unknown in redraft before the draft
    made_by: dict[int, list[str]] = defaultdict(list)
    for p in made:
        rid = _int(p.get("roster_id"))
        if rid is not None and p.get("player_id"):
            made_by[rid].append(DI._position(p))
    carry = ltype != "redraft"                      # a redraft roster does not carry into the next draft
    needs: dict[int, dict] = {}
    for r in rosters:
        rid = _int(r.get("roster_id"))
        if rid is None:
            continue
        if carry and position_of is not None and r.get("players"):
            on = {str(x) for x in r.get("players") or []}
            extra = [DI._position(p) for p in made if _int(p.get("roster_id")) == rid and str(p.get("player_id")) not in on]
            needs[rid] = roster_needs(league.get("roster_positions"), [position_of(sid) or DI.OTHER for sid in on], extra)
        else:
            needs[rid] = roster_needs(league.get("roster_positions"), None, made_by.get(rid, ()))
    known = [n for n in needs.values() if n["status"] == "known"]
    base["needs_status"] = "known" if known and len(known) == len(needs) else "partial" if known else "unknown"
    base["needs_words"] = (NEED_WORDS if known else
                           ("Roster needs are unknown before a redraft draft: last season's rosters do not carry over. "
                            "They are read once a selection exists." if not carry else
                            "Roster needs are unknown: the rosters' players could not be read."))

    # ---- the holdings by round (an unsettled order still knows who owns what)
    if res["order"] == "unsettled":
        n_rounds = _int(((od or {}).get("settings") or {}).get("rounds")) or (ref or {}).get("rounds") or 0
        idx = PI._traded_index(traded)
        for rnd in range(1, n_rounds + 1):
            held_by: dict[int, list[int]] = defaultdict(list)
            for orig in sorted(owner):
                row = idx.get((target_season, rnd, orig))
                held_by[_int(row.get("owner_id")) if row else orig].append(orig)
            base["holdings"].append({"round": rnd, "owners": [
                {**(team_of(rid) or {"roster_id": rid, "team_name": f"Team {rid}", "display_name": f"Team {rid}", "user_id": None}),
                 "picks": len(origs), "you": rid == team,
                 "from": [(team_of(o) or {}).get("team_name") for o in origs if o != rid]}
                for rid, origs in sorted(held_by.items(), key=lambda x: (-len(x[1]), x[0]))]})
        why = {"no_draft": f"Sleeper has no {target_season} draft object yet, so no order exists", "no_order": "the draft's order is not set yet",
               "auction": "an auction has no pick order", "no_rounds": "the draft's rounds are not set"}.get(res.get("reason") or "no_order", "the order is not set")
        base["reason"] = res.get("reason") or "no_order"
        base["words"] = (f"The order is unsettled: {why}. Nothing is listed between your picks until it is"
                         + (" — or choose a scenario below, which is labelled as one." if any(s["available"] for s in scenarios) and res.get("reason") != "auction" else "."))
        return base

    # ---- every pick, with its owner, need and history; then the gaps between my picks
    hist_cache: dict[tuple[str | None, int], dict] = {}
    skip = str(od.get("draft_id")) if od else None

    def hist(uid: str | None, rnd: int) -> dict:
        if (uid, rnd) not in hist_cache:
            hist_cache[(uid, rnd)] = _history(ev["rows"], uid, rnd, skip)
        return hist_cache[(uid, rnd)]

    made_name = {_int(p.get("pick_no")): (DI._player_name(p), DI._position(p)) for p in made if p.get("player_id")}

    def show(p: Mapping) -> dict:
        rid = _int(p.get("owner_roster_id"))
        t = team_of(rid)
        orig = _int(p.get("original_roster_id"))
        nm = made_name.get(_int(p.get("pick_no")))
        return {"pick_no": p["pick_no"], "round": p["round"], "slot": p["slot"], "status": p["status"],
                "label": f"{p['round']}.{int(p['slot']):02d}", "made": bool(p.get("made")),
                "player_name": nm[0] if nm else None, "position": nm[1] if nm else None,
                "owner": t, "owner_set": t is not None, "you": rid == team, "traded": bool(p.get("traded")) and t is not None,
                "original_team": (team_of(orig) or {}).get("team_name") if (p.get("traded") and orig is not None) else None,
                "need": needs.get(rid) if t else None,
                "history": hist(t["user_id"], p["round"]) if t else None}

    seq = sorted(res["picks"], key=lambda p: p["pick_no"])
    mine = [p for p in seq if _int(p.get("owner_roster_id")) == team]
    base["my_picks"] = [show(p) for p in mine]
    others_now = [team_of(rid) for rid in sorted(owner) if rid != team]
    for a, b in zip(mine, mine[1:], strict=False):
        g = PI.between(res, team, a["pick_no"])
        shown = [show(p) for p in g["between"]]
        gap_rounds = sorted({p["round"] for p in g["between"]})
        setm: dict[str, dict] = {}
        for p in shown:
            if p["owner"] and p["owner"]["user_id"]:
                m = setm.setdefault(p["owner"]["user_id"], {"owner": p["owner"], "rounds": set(), "need": p["need"]})
                m["rounds"].add(p["round"])
        unset = sum(1 for p in shown if not p["owner_set"])
        if unset and not setm:                                # a "my slot" scenario: nobody is placed — every other manager
            basis_c = "all_other_managers"
            pool = {t["user_id"]: {"owner": t, "rounds": set(gap_rounds), "need": needs.get(t["roster_id"])} for t in others_now if t and t["user_id"]}
        else:
            basis_c, pool = "intervening_managers", setm
        comp = []
        for pos in POSITIONS:
            took, picks_n, q_drafts, with_hist, short = [], 0, 0, 0, []
            for uid, m in pool.items():
                rows = [r for r in ev["rows"] if r["counted"] and r["user_id"] == uid and r["draft_id"] != skip
                        and any(abs(r["round"] - rnd) <= COST_ROUNDS for rnd in m["rounds"])]
                dn = len({r["draft_id"] for r in rows})
                if dn:
                    with_hist += 1
                    q_drafts += dn
                n = sum(1 for r in rows if r["position"] == pos)
                if n:
                    took.append(m["owner"]["display_name"])
                    picks_n += n
                if m["need"] and m["need"]["status"] == "known" and pos in m["need"]["short"]:
                    short.append(m["owner"]["display_name"])
            who = "intervening manager" if basis_c == "intervening_managers" else "other manager"
            comp.append({"position": pos, "managers": len(took), "of_managers": len(pool), "with_history": with_hist,
                         "picks": picks_n, "qualifying_drafts": q_drafts, "names": took, "short": short,
                         "short_known": any(m["need"] and m["need"]["status"] == "known" for m in pool.values()),
                         "words": (f"{len(took)} of {len(pool)} {who}{'' if len(pool) == 1 else 's'} took a {pos} at comparable cost "
                                   f"({picks_n} pick{'' if picks_n == 1 else 's'} in {q_drafts} qualifying prior draft{'' if q_drafts == 1 else 's'})"
                                   if with_hist else f"No prior draft to compare for the {len(pool)} {who}{'' if len(pool) == 1 else 's'}")
                                  + (f"; {len(short)} short at {pos} now" if short else "") + "."})
        comp.sort(key=lambda c: (-c["managers"], -len(c["short"]), -c["picks"], POSITIONS.index(c["position"])))
        base["gaps"].append({"from_pick": show(a), "to_pick": show(b), "n": len(shown), "consecutive": not shown,
                             "confirmed": g["confirmed"], "simulated": g["simulated"], "picks": shown,
                             "managers": len(setm), "unset": unset, "competition_basis": basis_c,
                             "missing_history": sorted({p["owner"]["display_name"] for p in shown if p["owner"] and not p["history"]["picks"]}),
                             "competition": comp if (pool and shown) else [],
                             "words": ("Back-to-back picks: nobody drafts between them." if not shown else
                                       f"{len(shown)} pick{'' if len(shown) == 1 else 's'} between {show(a)['label']} and {show(b)['label']}"
                                       + (f" by {len(setm)} manager{'' if len(setm) == 1 else 's'}" if setm else "")
                                       + (f"; {unset} in slots nobody is set in" if unset else "") + ".")})
    nxt = next((i for i, g in enumerate(base["gaps"]) if not g["from_pick"]["made"]), None)
    base["default_gap"] = nxt if nxt is not None else (0 if base["gaps"] else None)
    n_mine = len(mine)
    if not mine:
        base["reason"] = "no_pick"
        base["words"] = f"You hold no pick in the {target_season} {kind_words}."
    elif not base["gaps"]:
        base["reason"] = "one_pick"
        base["words"] = f"You hold one pick in the {target_season} {kind_words} ({base['my_picks'][0]['label']}): there is no next turn to wait for."
    else:
        base["words"] = (f"{'Confirmed order' if res['order'] == 'confirmed' else 'Simulated order'}: you hold {n_mine} picks in the "
                         f"{target_season} {kind_words}." + (" " + scenario["words"] if scenario else ""))
    return base


# ------------------------------------------------------------------------------------------------ the comparison
RECURRING = 2                  # two trades or more between the same two managers: a recurring partner
SURPLUS_WORDS = ("A potential partner: one roster is short or thin at a position where the other holds more players than every "
                 "starting slot the position can fill, and the reverse at another position. Roster counts only: nothing here "
                 "estimates whether anyone would make the trade.")


def _iso(ms: Any) -> str | None:
    import datetime as dt
    v = _int(ms)
    return dt.datetime.fromtimestamp(v / 1000, tz=dt.UTC).date().isoformat() if v else None


def _draft_return(seasons: list[dict], ev: Mapping, weeks_by_league: Mapping[str, Mapping[int, list]], players: Mapping,
                  value_of: Callable[[str], float | None] | None, rookie_season_of: Callable[[str], int | None] | None) -> dict:
    """Each counted pick against comparable pick cost, per manager.

    A chain with rookie drafts: the recap's own grade (``recap.rookie_drafts``, called as it is) — a pick's dynasty
    value today against the average of the picks from the same part of the draft; without a value feed, its place in
    the class by points against the pick number. A redraft chain: the player's points in this league in the draft's
    season against the average of the picks of the same round in the drafts counted (the baseline and its sample are
    returned). A season whose points Sleeper does not serve is not counted, and named."""
    from . import recap as RC
    basis = ev["basis"]
    rows: list[dict] = []
    unavailable: list[dict] = []
    baseline: list[dict] = []
    if basis == "rookie":
        rd = RC.rookie_drafts(seasons, weeks_by_league, players, value_of, rookie_season_of)
        if not rd.get("available"):
            return {"available": False, "reason": rd.get("reason") or "not_graded", "words": rd.get("words") or "The rookie drafts cannot be graded.",
                    "measure": None, "seasons_counted": [], "seasons_unavailable": [], "baseline": [], "rows": []}
        measure = "value_over_slot" if rd["lens"] == "value" else "points_slots"
        for d in rd["drafts"]:
            if not d.get("available"):
                unavailable.append({"season": d["season"], "reason": d.get("reason") or "not_graded"})
                continue
            for r in d["rows"]:
                rows.append({"user_id": r["user_id"], "season": r["season"], "round": r["round"], "pick_no": r["pick_no"],
                             "player_name": r["player_name"], "position": r["position"],
                             "value": r["dynasty_value"] if measure == "value_over_slot" else r["points_since"],
                             "over": r[measure], "bucket": r.get("slot_bucket")})
        baseline = [{"label": x["label"], "picks": x["picks"], "rate": x["rate"]} for x in rd.get("slot_rates") or []]
        words = ("Each rookie pick's dynasty value today against the average value of the picks from the same part of the draft "
                 "(the recap's value over the slot)." if measure == "value_over_slot" else
                 "Each rookie pick's place in his class by points in this league against his pick number (no value feed loaded).")
        unit = "value over the slot" if measure == "value_over_slot" else "slots gained"
    else:
        measure, unit = "points_over_round", "points over the round"
        by_season: dict[int, dict[str, float]] = {}
        for rec in seasons:
            lid = str(rec["league"].get("league_id") or "")
            season = _int(rec["league"].get("season")) or 0
            _pr, pp, has = RC.points_by_player(weeks_by_league.get(lid) or {})
            if has:
                by_season[season] = dict(pp)
            elif any(d["counted"] and d["season"] == season for d in ev["drafts"]):
                unavailable.append({"season": season, "reason": "no_points"})
        got = [r for r in ev["rows"] if r["counted"] and r["season"] in by_season]
        by_round: dict[int, list[float]] = defaultdict(list)
        for r in got:
            by_round[r["round"]].append(by_season[r["season"]].get(r["player_id"], 0.0))
        rate = {rnd: sum(v) / len(v) for rnd, v in by_round.items()}
        for r in got:
            pts = by_season[r["season"]].get(r["player_id"], 0.0)
            rows.append({"user_id": r["user_id"], "season": r["season"], "round": r["round"], "pick_no": r["pick_no"],
                         "player_name": r["player_name"], "position": r["position"], "value": round(pts, 2),
                         "over": round(pts - rate[r["round"]], 2), "bucket": f"r{r['round']}"})
        baseline = [{"label": f"round {rnd}", "picks": len(v), "rate": round(sum(v) / len(v), 1)} for rnd, v in sorted(by_round.items())]
        words = ("Each pick's points in this league in the season he was drafted (every scored week, whoever started him) against "
                 "the average of the picks of the same round in the drafts counted.")
        if not rows:
            return {"available": False, "reason": "no_points", "measure": measure, "unit": unit, "seasons_counted": [],
                    "seasons_unavailable": unavailable, "baseline": [], "rows": [],
                    "words": "Draft return is unavailable: Sleeper served no player points for the seasons of the drafts counted."}
    return {"available": bool(rows), "reason": None, "measure": measure, "unit": unit, "words": words,
            "seasons_counted": sorted({r["season"] for r in rows}), "seasons_unavailable": sorted(unavailable, key=lambda x: x["season"]),
            "baseline": baseline, "rows": rows}


def compare(seasons: list[dict], ev: Mapping, *, team: int | None = None,
            weeks_by_league: Mapping[str, Mapping[int, list]] | None = None,
            transactions_by_league: Mapping[str, list | None] | None = None, players: Mapping | None = None,
            value_of: Callable[[str], float | None] | None = None,
            rookie_season_of: Callable[[str], int | None] | None = None, as_of: str | None = None) -> dict:
    """The managers compared across the chain's seasons (the module docstring). ``transactions_by_league``: league id
    → that season's transactions, or None for a season that could not be read (it is then named unavailable, never
    counted as no activity). ``players``: Sleeper's directory (names and positions). ``as_of``: the date the rosters
    were read (the potential partners' evidence is dated with it)."""
    from . import recap as RC
    players = players or {}
    newest = seasons[0]
    league = newest["league"]
    rosters = [r for r in newest.get("rosters") or [] if isinstance(r, Mapping)]
    names = DI._names(newest.get("users") or [])
    owner = DI._owner_by_roster(rosters)
    you = owner.get(int(team)) if team is not None and int(team) in owner else None
    uids: dict[str, dict] = {}
    for uid in {r["user_id"] for r in ev["rows"]} | set(ev["tenure"]):
        nm = names.get(uid) or ev["names"].get(uid) or {"display_name": f"Manager {uid[-4:]}", "team_name": f"Manager {uid[-4:]}"}
        uids[uid] = {"user_id": uid, "display_name": nm["display_name"], "team_name": nm["team_name"],
                     "roster_id": next((rid for rid, u in owner.items() if u == uid), None)}

    def name(uid: str | None) -> str:
        return uids.get(uid or "", {}).get("display_name") or (f"Manager {uid[-4:]}" if uid else "a team with no manager")

    # ---- 1. the draft return
    dr = _draft_return(seasons, ev, weeks_by_league or {}, players, value_of, rookie_season_of)
    per_draft: dict[str, list[dict]] = defaultdict(list)
    for r in dr["rows"]:
        if r["user_id"]:
            per_draft[r["user_id"]].append(r)

    # ---- 2. activity and the trades, season by season
    activity: dict[str, dict[int, Counter]] = defaultdict(lambda: defaultdict(Counter))
    act_counted: list[int] = []
    act_missing: list[dict] = []
    deals: list[dict] = []
    for rec in seasons:
        lid = str(rec["league"].get("league_id") or "")
        season = _int(rec["league"].get("season")) or 0
        txs = (transactions_by_league or {}).get(lid)
        if txs is None:
            st = rec["league"].get("settings") or {}
            started = max(_int(st.get("last_scored_leg")) or 0, _int(st.get("leg")) or 0) > 0 or str(rec["league"].get("status") or "") != "pre_draft"
            act_missing.append({"season": season, "reason": "not_served" if started else "not_started"})
            continue
        act_counted.append(season)
        sowner = DI._owner_by_roster(rec.get("rosters") or [])
        snames = {rid: (ev["names"].get(u) or names.get(u) or {}).get("team_name") or f"Team {rid}" for rid, u in sowner.items()}
        users_here = {u for u in sowner.values() if u}
        for t in txs:
            if not isinstance(t, Mapping) or str(t.get("status") or "complete") != "complete":
                continue
            kind = str(t.get("type") or "")
            rids = [x for x in (_int(r) for r in t.get("roster_ids") or []) if x is not None]
            if kind == "trade":
                sides = []
                for rid in rids:
                    uid = sowner.get(rid) or None
                    if uid:
                        activity[uid][season]["trades"] += 1
                    got_players = [{"player_id": str(pid), "name": RC.player_name(players, pid), "position": RC.player_position(players, pid)}
                                   for pid, to in (t.get("adds") or {}).items() if _int(to) == rid]
                    got_picks = [{"key": a["key"], "label": PI.label({"season": a["season"], "round": a["round"],
                                                                      "original_roster_id": a["original_roster_id"]}, snames)}
                                 for a in PI.trade_assets(t) if a["to_roster_id"] == rid]
                    faab = sum(_int(w.get("amount")) or 0 for w in t.get("waiver_budget") or [] if _int(w.get("receiver")) == rid)
                    sides.append({"roster_id": rid, "user_id": uid, "manager": name(uid), "team": snames.get(rid),
                                  "players": got_players, "picks": got_picks, "faab": faab or None})
                deals.append({"transaction_id": str(t.get("transaction_id") or ""), "season": season, "week": _int(t.get("leg")),
                              "date": _iso(t.get("status_updated") or t.get("created")), "sides": sides})
            elif kind in ("waiver", "free_agent"):
                creator = str(t.get("creator") or "")
                uid = creator if creator in users_here else (sowner.get(rids[0]) if rids else None)
                if uid:
                    activity[uid][season]["waivers" if kind == "waiver" else "free_agents"] += 1
    deals.sort(key=lambda d: (d["date"] or "", d["transaction_id"]), reverse=True)
    pair_deals: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for d in deals:
        us = sorted({s["user_id"] for s in d["sides"] if s["user_id"]})
        for i, a in enumerate(us):
            for b in us[i + 1:]:
                pair_deals[(a, b)].append(d)

    # ---- 3. potential partners: complementary roster needs today
    ltype = DC.league_type(league)
    slots = lineup_slots(league.get("roster_positions"))
    needs: dict[int, dict] = {}
    for r in rosters:
        rid = _int(r.get("roster_id"))
        if rid is not None and r.get("players"):
            needs[rid] = roster_needs(league.get("roster_positions"), [RC.player_position(players, sid) for sid in r["players"]])
    fits_ok = bool(needs) and bool(players)

    def surplus(rid: int) -> list[str]:
        ps = needs[rid]["positions"]
        return [p for p in POSITIONS if ps[p]["have"] > slots["own"][p] + slots["flex"][p]]

    def wants(rid: int) -> list[str]:
        return [*needs[rid]["short"], *needs[rid]["thin"]]

    def fits_for(rid: int) -> list[dict]:
        out = []
        for other in sorted(needs):
            if other == rid or not owner.get(other):
                continue
            get = [p for p in wants(rid) if p in surplus(other)]
            give = [p for p in wants(other) if p in surplus(rid)]
            if not get and not give:
                continue
            def ev_words(a: int, b: int, pos: list[str]) -> list[str]:
                return [f"{p}: {name(owner.get(a))} has {needs[a]['positions'][p]['have']} for "
                        f"{slots['own'][p]} slot{'' if slots['own'][p] == 1 else 's'}"
                        + (f" (+{slots['flex'][p]} flex)" if slots["flex"][p] else "")
                        + f", {name(owner.get(b))} has {needs[b]['positions'][p]['have']}" for p in pos]
            out.append({"user_id": owner[other], "roster_id": other, "display_name": name(owner[other]),
                        "mutual": bool(get and give), "get": get, "give": give, "as_of": as_of,
                        "evidence": [*ev_words(rid, other, get), *ev_words(other, rid, give)]})
        return sorted(out, key=lambda x: (not x["mutual"], -(len(x["get"]) + len(x["give"])), x["display_name"].lower()))

    managers = []
    for uid, u in uids.items():
        mine = per_draft.get(uid, [])
        # a pick with no measure (a rookie the value feed does not list) is unmeasured: left out, never counted as 0
        measured = [r for r in mine if r["over"] is not None]
        ranked = sorted(measured, key=lambda r: -r["over"])
        d_out = ({"available": True, "picks": len(mine), "measured": len(measured), "unmeasured": len(mine) - len(measured),
                  "seasons": sorted({r["season"] for r in mine}),
                  "avg_over": round(sum(r["over"] for r in measured) / len(measured), 1) if measured else None,
                  "total_over": round(sum(r["over"] for r in measured), 1) if measured else None,
                  "above": sum(1 for r in measured if r["over"] > 0), "best": ranked[:3], "worst": ranked[::-1][:3] if len(ranked) > 3 else []}
                 if mine else {"available": False, "reason": dr.get("reason") or "no_picks_counted", "picks": 0, "seasons": []})
        act = {str(s): {"trades": int(c["trades"]), "waivers": int(c["waivers"]), "free_agents": int(c["free_agents"]),
                        "total": int(sum(c.values()))} for s, c in sorted(activity.get(uid, {}).items())}
        held = {t["season"] for t in ev["tenure"].get(uid, [])}
        for s in act_counted:                        # a season he held a roster and made no move is a valid zero
            if s in held and str(s) not in act:
                act[str(s)] = {"trades": 0, "waivers": 0, "free_agents": 0, "total": 0}
        partners = []
        for (a, b), ds in pair_deals.items():
            if uid in (a, b):
                o = b if uid == a else a
                partners.append({"user_id": o, "display_name": name(o), "trades": len(ds), "recurring": len(ds) >= RECURRING,
                                 "seasons": sorted({d["season"] for d in ds}), "deals": ds})
        partners.sort(key=lambda x: (-x["trades"], x["display_name"].lower()))
        rid = u["roster_id"]
        managers.append({**u, "you": uid == you, "in_league_now": rid is not None,
                         "tenure": {"seasons": sorted(held), "words": DI._tenure_words(sorted(held))},
                         "draft": d_out, "activity": dict(sorted(act.items())),
                         "activity_total": sum(v["total"] for v in act.values()) if act else None,
                         "partners": partners, "need": needs.get(rid) if rid is not None else None,
                         "fits": fits_for(rid) if (fits_ok and rid in needs) else []})
    ranked_m = sorted((m for m in managers if m["draft"]["available"] and m["draft"]["avg_over"] is not None),
                      key=lambda m: -m["draft"]["avg_over"])
    for i, m in enumerate(ranked_m, 1):
        m["draft"]["rank"] = i
    managers.sort(key=lambda m: (not m["in_league_now"], not m["you"], m["draft"].get("rank", 10_000), m["display_name"].lower()))
    dr_out = {k: v for k, v in dr.items() if k != "rows"}
    return {"view": "compare", "league_id": str(league.get("league_id") or ""), "league_name": league.get("name"),
            "league_type": ltype, "basis": ev["basis"], "scope": "manager",
            "scope_words": "By manager (the Sleeper user): a predecessor's picks and trades are never counted for the current manager.",
            "seasons_in_chain": sorted(_int(s["league"].get("season")) or 0 for s in seasons),
            "draft_return": {**dr_out, "managers_ranked": len(ranked_m)},
            "activity": {"seasons_counted": sorted(act_counted), "seasons_unavailable": sorted(act_missing, key=lambda x: x["season"]),
                         "words": ("Completed trades, waiver claims and free-agent adds per season, by the manager who made them."
                                   + "".join(f" {label}: {', '.join(str(x['season']) for x in sorted(act_missing, key=lambda x: x['season']) if x['reason'] == r)}."
                                             for r, label in (("not_served", "Not served by Sleeper"), ("not_started", "Not started yet"))
                                             if any(x["reason"] == r for x in act_missing)))},
            "trades": {"n": len(deals), "seasons_counted": sorted(act_counted), "recurring_words": f"Recurring: {RECURRING} trades or more between the same two managers."},
            "fits": {"available": fits_ok, "as_of": as_of, "words": SURPLUS_WORDS,
                     "reason": None if fits_ok else "no_rosters"},
            "managers": managers, "you": next((m for m in managers if m["you"]), None)}
