"""Manager scouting (league_lab.draft_intel's profiles and league_lab.manager_scout) on hand-built records — no
database, no Sleeper: the lead is an observed action with its sample and the league's rate for the same action; the
picks behind it; the first round counted by opportunity; manager and franchise scopes with tenure; two drafts in one
season; "round 1" wording; between my picks (a traded pick, back-to-back picks, missing history, an unsettled order,
a scenario, a first-year league, needs); the manager comparison (draft return against the round, activity, the deals,
potential partners, a season not served)."""

from __future__ import annotations

from league_lab import draft_intel as DI
from league_lab import manager_scout as MS

from .test_dy1_draft_intel import (
    BALANCED_LATE_TE,
    EARLY_QB,
    LATE_QB,
    RB_HEAVY,
    U,
    _pick,
    _season,
    by_uid,
)

SCRIPTS = {U[1]: RB_HEAVY, U[2]: EARLY_QB, U[3]: LATE_QB, U[4]: BALANCED_LATE_TE}


def _redraft_chain(n: int = 3, **kw) -> list[dict]:
    out, prev = [], None
    for y in range(2027 - n, 2027):
        out.append(_season(y, SCRIPTS, prev=prev, **kw))
        prev = f"L{y}"
    return list(reversed(out))


# ------------------------------------------------------------------------------------------- the lead of a profile
def test_the_lead_is_the_observed_action_with_the_league_rate_for_the_same_action():
    out = DI.build(_redraft_chain(), team=1)
    m = by_uid(out)
    h = m[U[2]]["headline"]
    assert h["words"] == "QB by Round 3 in 3 of 3 drafts" and (h["n"], h["of"], h["unit"]) == (3, 3, "drafts")
    # the league's rate is for the SAME action (a QB by round 3), over every manager-draft — not the position mix
    assert h["league"] == {"n": 3, "of": 12, "share": 0.25, "words": "League: QB by Round 3 in 3 of 12 manager-drafts"}
    assert m[U[2]]["archetype"] == {"key": "early_qb", "label": "QB by R3 · 3 of 3"}
    # the picks behind it: one per draft — the player, the overall pick, the round, the board slot, the year
    ev = h["evidence"]
    assert [e["season"] for e in ev] == [2024, 2025, 2026] and all(e["hit"] for e in ev)
    p = ev[0]["pick"]
    assert (p["round"], p["pick_no"], p["draft_slot"], p["position"], p["season"]) == (2, 7, 2, "QB", 2024)
    assert p["player_name"].startswith("QB ")
    # the next quarterbacks taken after his in that draft were still on the board at his pick
    assert [x["round"] for x in p["next_at_position"]] == [5, 6, 9] and all(x["pick_no"] > 7 for x in p["next_at_position"])
    late = m[U[3]]["headline"]
    assert late["words"] == "No QB before Round 9 in 3 of 3 drafts"
    assert late["league"]["words"] == "League: No QB before Round 9 in 3 of 12 manager-drafts"
    rb = m[U[1]]["headline"]
    assert rb["words"] == "RB with 12 of 15 picks in rounds 1–5" and rb["league"]["n"] == sum(x["early"]["RB"] for x in out["managers"])
    assert len(rb["evidence"]) == 12 and {e["pick"]["position"] for e in rb["evidence"]} == {"RB"}


def test_no_rule_fits_is_the_position_taken_most_and_one_draft_is_limited_history():
    mixed = ["WR", "RB", "QB", "TE", "WR", "RB", "WR", "RB", "WR", "RB"]             # 2 WR / 1 RB / QB R3 / TE R4 …
    late_mix = ["WR", "RB", "WR", "RB", "TE", "QB", "RB", "WR", "RB", "WR"]           # QB R6, TE R5: no rule fits
    chain = [_season(2026, {**SCRIPTS, U[4]: late_mix}, prev="L2025"), _season(2025, {**SCRIPTS, U[4]: late_mix})]
    m = by_uid(DI.build(chain))[U[4]]
    assert m["archetype"] == {"key": "mix", "label": "RB · 4 of 10 early"}             # a tie: RB before WR
    assert m["headline"]["words"] == "RB with 4 of 10 picks in rounds 1–5" and m["headline"]["limited"] is False
    one = by_uid(DI.build([_season(2026, {**SCRIPTS, U[4]: mixed})]))
    assert all(x["archetype"] == {"key": "limited", "label": "Limited history"} for x in one.values())
    assert one[U[4]]["headline"]["key"] == "early_qb" and one[U[4]]["headline"]["words"] == "QB by Round 3 in 1 of 1 draft"
    assert one[U[4]]["headline"]["sample_words"] == "1 draft read: one draft is not a tendency"
    assert "Flexible" not in str(one) and "flexible" not in str(one)


def test_round_one_is_never_rounds_1_to_1():
    assert DI.rounds_words(1) == "round 1" and DI.rounds_words(1, cap=True) == "Round 1" and DI.rounds_words(5) == "rounds 1–5"
    two_rounds = {u: ["RB", "WR"] for u in U.values()}
    chain = [_season(2026, two_rounds, league_type=2, prev="L2025"), _season(2025, two_rounds, league_type=2, prev="L2024"),
             _season(2024, {u: ["RB"] * 12 for u in U.values()}, league_type=2)]
    out = DI.build(chain)
    assert out["basis"] == "rookie" and out["early_rounds"] == 1 and out["early_rounds_words"] == "round 1"
    assert "(round 1) in the position mix" in out["scope_words"] and "1–1" not in str(out)
    assert "rookie-draft round 1 picks" in out["takeaways"][1]["words"]


def test_two_counted_drafts_in_one_season_are_two_drafts():
    s = _season(2026, SCRIPTS)
    second = [dict(p, draft_id="D2026b") for p in _season(2026, {U[1]: LATE_QB, U[2]: LATE_QB, U[3]: LATE_QB, U[4]: LATE_QB})["picks"]["D2026"]]
    s["drafts"].append({"draft_id": "D2026b", "type": "snake", "status": "complete", "settings": {"rounds": 10, "teams": 4}})
    s["picks"]["D2026b"] = second
    out = DI.build([s])
    m = by_uid(out)[U[2]]
    assert out["included_drafts"] == 2 and m["drafts"] == 2 and m["seasons"] == [2026]
    # keyed by draft: the second draft of the season does not overwrite the first
    assert [(f["draft_id"], f["qb_round"]) for f in m["firsts_by_draft"]] == [("D2026", 2), ("D2026b", 9)]
    assert m["headline"]["key"] == "depth" or m["headline"]["of"] in (2, m["early_total"])
    assert len([t for t in out["timing"] if t["user_id"] == U[2]]) == 2


# ------------------------------------------------------------------------------------------- dynasty: opportunity
def _dynasty(traded: dict[tuple[int, int, int], int] | None = None, years=(2025, 2026), owners_by_year: dict | None = None) -> list[dict]:
    """A 4-team dynasty: a 12-round startup, then 3-round LINEAR rookie drafts whose order is set (slot s = roster s),
    so the original team of every pick is confirmed. ``traded``: (season, round, original roster) → the roster that
    made the pick. Roster r's rookie script: 1 QB-first, 2 RB/RB/WR, 3 WR/RB/WR, 4 TE/QB/RB."""
    scripts = {1: ["QB", "RB", "WR"], 2: ["RB", "RB", "WR"], 3: ["WR", "RB", "WR"], 4: ["TE", "QB", "RB"]}
    seasons = [_season(2024, {u: ["RB"] * 12 for u in U.values()}, league_type=2)]
    prev = "L2024"
    for y in years:
        owners = (owners_by_year or {}).get(y) or {i: U[i] for i in range(1, 5)}
        picks, n = [], 0
        for rnd in range(1, 4):
            for slot in range(1, 5):
                n += 1
                by = (traded or {}).get((y, rnd, slot), slot)
                pos = scripts[by][rnd - 1]
                p = _pick(n, rnd, slot, owners[by], pos, f"{pos}{y}x{n}")
                p["roster_id"] = by
                picks.append(p)
        seasons.append({"league": {"league_id": f"L{y}", "name": "Dyn", "season": str(y), "previous_league_id": prev,
                                   "settings": {"type": 2}, "total_rosters": 4,
                                   "roster_positions": ["QB", "RB", "RB", "WR", "WR", "TE", "FLEX", "SUPER_FLEX", "BN", "BN"]},
                        "users": [{"user_id": u, "display_name": f"Name {u}", "metadata": {"team_name": f"Team {u}"}} for u in owners.values()],
                        "rosters": [{"roster_id": r, "owner_id": u} for r, u in owners.items()],
                        "drafts": [{"draft_id": f"D{y}", "season": str(y), "type": "linear", "status": "complete",
                                    "settings": {"rounds": 3, "teams": 4},
                                    "slot_to_roster_id": {str(s): s for s in range(1, 5)}}],
                        "picks": {f"D{y}": picks}})
        prev = f"L{y}"
    return list(reversed(seasons))


def test_a_manager_with_no_first_did_not_pass_on_a_first_round_quarterback():
    # roster 1 (the QB-first manager) holds roster 3's 2025 first as well; roster 3 has no first that year
    out = DI.build(_dynasty({(2025, 1, 3): 1}), team=1)
    m = by_uid(out)
    o1, o3 = m[U[1]]["opportunity"], m[U[3]]["opportunity"]
    assert (o1["drafts_in_scope"], o1["years_with_pick"], o1["picks_used"], o1["years_without_pick"]) == (2, 2, 3, 0)
    assert o1["by_position"]["QB"]["words"] == "QB selected with 3 of 3 firsts, in 2 of 2 years with a first"
    assert (o3["drafts_in_scope"], o3["years_with_pick"], o3["picks_used"], o3["years_without_pick"]) == (2, 1, 1, 1)
    assert o3["seasons_without_pick"] == [2025] and o3["missing"] == []
    assert o3["by_position"]["QB"]["words"] == "QB selected with 0 of 1 first, in 0 of 1 year with a first"
    assert o3["words"] == "1 first used in 1 of 2 rookie drafts; no first in 1."
    # the QB rule reads the years WITH a first only, and the headline says both counts
    assert m[U[1]]["headline"]["words"] == "QB selected with 3 of 3 firsts, in 2 of 2 years with a first"
    assert m[U[1]]["headline"]["league"]["words"] == "League: QB selected with 3 of 8 firsts"
    # dynasty replaces repeat players with the firsts used, the positions and the verified pick moves
    assert m[U[1]]["repeat_picks"] is None and o1["positions"]["QB"] == 3
    assert [(p["season"], p["round"], p["pick_no"], p["position"]) for p in m[U[1]]["first_round"]] == \
        [(2025, 1, 1, "QB"), (2025, 1, 3, "QB"), (2026, 1, 1, "QB")]
    assert m[U[1]]["pick_moves"] == [{"direction": "acquired", "season": 2025, "round": 1, "pick_no": 3, "original_roster_id": 3,
                                      "original_team": "Team u3", "by_roster_id": 1, "by_team": "Team u1",
                                      "player_name": "QB QB2025x3", "position": "QB", "verified": True, "status": "confirmed"}]
    sent = m[U[3]]["pick_moves"]
    assert len(sent) == 1 and sent[0]["direction"] == "sent" and sent[0]["by_team"] == "Team u1" and sent[0]["verified"] is True


def test_a_pick_move_without_an_order_is_not_called_verified():
    chain = _dynasty({(2025, 1, 3): 1})
    for s in chain:
        for d in s["drafts"]:
            d.pop("slot_to_roster_id", None)                      # no order on the draft: the original team is not confirmed
    m = by_uid(DI.build(chain))
    assert m[U[1]]["pick_moves"] == [] and m[U[3]]["pick_moves"] == []      # two firsts by one roster: not inferable, not listed
    assert m[U[3]]["opportunity"]["years_without_pick"] == 1               # the opportunity count does not need the order


def test_missing_data_is_counted_apart_from_a_year_without_a_pick():
    chain = _dynasty(years=(2025, 2026, 2027))
    chain[1]["picks"]["D2026"] = []                               # Sleeper served no picks for the 2026 draft
    out = DI.build(chain)
    o = by_uid(out)[U[2]]["opportunity"]
    assert (o["drafts_in_scope"], o["years_with_pick"], o["years_without_pick"]) == (2, 2, 0)
    assert [x["season"] for x in o["missing"]] == [2026] and o["missing"][0]["reason"] == "no_picks"
    assert o["words"].endswith("; 1 season with missing data.")


# ------------------------------------------------------------------------------------------- manager vs franchise
def test_a_predecessors_picks_are_the_franchises_never_the_new_managers():
    owners25 = {1: U[1], 2: U[2], 3: U[3], 4: "gone"}                              # roster 4 was someone else's in 2025
    out = DI.build(_dynasty(owners_by_year={2025: owners25}), team=4)
    mgr = by_uid(out)
    assert mgr[U[4]]["seasons"] == [2026] and mgr[U[4]]["picks"] == 3 and mgr[U[4]]["you"]
    assert mgr[U[4]]["tenure"]["seasons"] == [2024, 2026] and mgr[U[4]]["tenure"]["dates"] is None      # seasons, never dates
    assert mgr[U[4]]["tenure"]["words"] == "2024, 2026 (2 seasons)"
    assert mgr[U[4]]["opportunity"]["drafts_in_scope"] == 1                         # the 2025 draft was not his to make
    assert mgr["gone"]["in_league_now"] is False and mgr["gone"]["picks"] == 3
    assert out["scopes"]["default"] == "manager" and out["scopes"]["records_default"] == "franchise"
    fr = {f["roster_id"]: f for f in out["franchises"]}
    f4 = fr[4]
    assert f4["scope"] == "franchise" and f4["picks"] == 6 and f4["seasons"] == [2025, 2026] and f4["you"]
    assert [(m["user_id"], m["seasons"], m["current"], m["picks"]) for m in f4["tenure"]["managers"]] == \
        [(U[4], [2024, 2026], True, 3), ("gone", [2025], False, 3)]
    assert f4["opportunity"]["drafts_in_scope"] == 2 and f4["key"] == "r:4" and mgr[U[4]]["key"] == f"u:{U[4]}"
    assert sum(f["picks"] for f in out["franchises"]) == sum(m["picks"] for m in out["managers"]) == out["included_picks"]


# ------------------------------------------------------------------------------------------- needs
def test_needs_from_the_legal_starting_slots():
    slots = ["QB", "RB", "RB", "WR", "WR", "TE", "FLEX", "SUPER_FLEX", "BN", "BN"]
    assert MS.lineup_slots(slots) == {"own": {"QB": 1, "RB": 2, "WR": 2, "TE": 1}, "flex": {"QB": 1, "RB": 2, "WR": 2, "TE": 2}}
    n = MS.roster_needs(slots, ["QB", "RB", "WR", "WR", "WR", "WR", "WR", "K"])
    assert n["status"] == "known" and n["short"] == ["RB", "TE"] and n["thin"] == ["QB"] and n["positions"]["WR"]["status"] == "covered"
    assert n["words"] == "Short at RB (1 for 2 slots), TE (0 for 1 slot)."
    after = MS.roster_needs(slots, ["QB", "RB", "WR", "WR", "WR", "WR", "WR"], ["TE", "RB"])        # two picks made in this draft
    assert after["short"] == [] and after["positions"]["TE"] == {"starters": 1, "flex": 2, "have": 1, "drafted_now": 1, "status": "thin"}
    unknown = MS.roster_needs(slots, None)
    assert unknown["status"] == "unknown" and unknown["positions"] is None and "unknown" in unknown["words"].lower()
    assert MS.roster_needs(slots, None, ["QB"])["status"] == "known"                               # a selection exists


# ------------------------------------------------------------------------------------------- between my picks
def _with_open_draft(chain: list[dict], *, order: dict[int, int] | None, rounds: int = 3, dtype: str = "linear",
                     season: int = 2027, made: list[dict] | None = None, players: dict[int, list[str]] | None = None) -> list[dict]:
    """The chain with a newest season whose draft is not held yet (``order``: slot → roster, or None for none set)."""
    newest = chain[0]
    owners = {r["roster_id"]: r["owner_id"] for r in newest["rosters"]}
    d = {"draft_id": f"D{season}", "season": str(season), "type": dtype, "status": "pre_draft" if not made else "drafting",
         "settings": {"rounds": rounds, "teams": len(owners)}}
    if order:
        d["slot_to_roster_id"] = {str(s): r for s, r in order.items()}
    rec = {"league": {**newest["league"], "league_id": f"L{season}", "season": str(season), "previous_league_id": newest["league"]["league_id"]},
           "users": newest["users"], "rosters": [{"roster_id": r, "owner_id": u, "players": (players or {}).get(r)} for r, u in owners.items()],
           "drafts": [d], "picks": {f"D{season}": made or []}}
    return [rec, *chain]


def test_between_my_picks_dynasty_resolves_the_owners_including_a_traded_pick():
    chain = _with_open_draft(_dynasty(), order={1: 1, 2: 2, 3: 3, 4: 4},
                             players={1: ["q1", "r1"], 2: ["q2", "q3", "r2", "r3", "r4", "r5", "w1", "w2", "w3", "w4", "t1", "t2", "t3"],
                                      3: ["r6"], 4: ["w5"]})
    ev = DI.events(chain)
    pos = {"q": "QB", "r": "RB", "w": "WR", "t": "TE"}
    traded = [{"season": "2027", "round": 1, "roster_id": 3, "previous_owner_id": 3, "owner_id": 2}]      # roster 2 holds 3's first
    b = MS.between_view(chain, ev, team=1, draft=chain[0]["drafts"][0], traded_picks=traded, position_of=lambda sid: pos[sid[0]])
    assert b["order"] == "confirmed" and b["scenario"] is None and b["draft"]["season"] == 2027 and b["draft"]["exists"]
    assert [p["label"] for p in b["my_picks"]] == ["1.01", "2.01", "3.01"] and len(b["gaps"]) == 2 and b["default_gap"] == 0
    g = b["gaps"][0]
    # in order, a manager who picks twice listed twice; the traded pick under its holder, with the team it came from
    assert [(p["label"], p["owner"]["roster_id"], p["traded"], p["original_team"], p["status"]) for p in g["picks"]] == \
        [("1.02", 2, False, None, "confirmed"), ("1.03", 2, True, "Team u3", "confirmed"), ("1.04", 4, False, None, "confirmed")]
    assert g["n"] == 3 and g["managers"] == 2 and g["confirmed"] == 3 and g["simulated"] == 0 and not g["consecutive"]
    # past picks at comparable cost: the same round ± 1 in the prior rookie drafts, with the sample
    h = g["picks"][0]["history"]
    assert h["rounds"] == [1, 2] and (h["picks"], h["drafts"], h["seasons"]) == (4, 2, [2025, 2026])
    assert h["positions"]["RB"] == 4 and h["words"] == "4 picks in rounds 1–2 of 2 prior drafts"
    # needs: the legal slots against the roster now
    assert g["picks"][0]["need"]["status"] == "known" and g["picks"][0]["need"]["short"] == []
    assert g["picks"][2]["need"]["short"] == ["QB", "RB", "WR", "TE"] and b["needs_status"] == "known"
    # the competition before my next turn: counts of managers and qualifying prior drafts, never a probability
    comp = {c["position"]: c for c in g["competition"]}
    assert (comp["RB"]["managers"], comp["RB"]["of_managers"], comp["RB"]["qualifying_drafts"], comp["RB"]["picks"]) == (1, 2, 4, 4)
    assert comp["TE"]["words"] == "1 of 2 intervening managers took a TE at comparable cost (2 picks in 4 qualifying prior drafts); 1 short at TE now."
    assert comp["QB"]["names"] == ["Name u4"] and comp["QB"]["short"] == ["Name u4"]
    assert not any(k in str(b) for k in ("probab", "likel", "%")) or b["evidence_words"].startswith("Counts, not probabilities")


def test_back_to_back_picks_have_nobody_between_them():
    chain = _with_open_draft(_dynasty(), order={1: 1, 2: 2, 3: 3, 4: 4})
    traded = [{"season": "2027", "round": 1, "roster_id": 2, "previous_owner_id": 2, "owner_id": 1}]      # I hold 1.01 and 1.02
    b = MS.between_view(chain, DI.events(chain), team=1, draft=chain[0]["drafts"][0], traded_picks=traded)
    assert [p["label"] for p in b["my_picks"]] == ["1.01", "1.02", "2.01", "3.01"]
    g = b["gaps"][0]
    assert g["consecutive"] and g["n"] == 0 and g["picks"] == [] and g["competition"] == []
    assert g["words"] == "Back-to-back picks: nobody drafts between them."


def test_a_manager_with_no_history_says_so():
    newcomer = {1: U[1], 2: U[2], 3: U[3], 4: "new"}
    chain = _with_open_draft(_dynasty(), order={1: 1, 2: 2, 3: 3, 4: 4})
    chain[0]["rosters"][3]["owner_id"] = "new"
    chain[0]["users"] = [*chain[0]["users"], {"user_id": "new", "display_name": "Newcomer"}]
    assert newcomer[4] == "new"
    b = MS.between_view(chain, DI.events(chain), team=1, draft=chain[0]["drafts"][0])
    g = b["gaps"][0]
    last = g["picks"][-1]
    assert last["owner"]["display_name"] == "Newcomer" and last["history"]["picks"] == 0
    assert last["history"]["words"] == "No prior pick at this cost: missing history" and g["missing_history"] == ["Newcomer"]
    comp = {c["position"]: c for c in g["competition"]}
    assert comp["RB"]["of_managers"] == 3 and comp["RB"]["with_history"] == 2      # he is among them, with nothing to count


def test_an_unsettled_order_lists_nothing_until_a_scenario_is_chosen():
    chain = _with_open_draft(_dynasty(), order=None)
    ev = DI.events(chain)
    traded = [{"season": "2027", "round": 1, "roster_id": 3, "previous_owner_id": 3, "owner_id": 2}]
    b = MS.between_view(chain, ev, team=1, draft=chain[0]["drafts"][0], traded_picks=traded)
    assert b["order"] == "unsettled" and b["reason"] == "no_order" and b["gaps"] == [] and b["my_picks"] == []
    assert b["words"].startswith("The order is unsettled: the draft's order is not set yet.")
    # who holds what is known without an order: roster 2 holds two firsts, one of them roster 3's
    r1 = b["holdings"][0]
    assert [(o["roster_id"], o["picks"], o["from"]) for o in r1["owners"]] == [(2, 2, ["Team u3"]), (1, 1, []), (4, 1, [])]
    sc = {s["key"]: s for s in b["scenarios"]}
    assert sc["last"]["available"] and sc["last"]["label"] == "Repeat the 2026 order"
    assert not sc["slot"]["available"] and sc["slot"]["reason"] == "traded_picks"     # a traded pick cannot be placed by my slot alone
    sim = MS.between_view(chain, ev, team=1, draft=chain[0]["drafts"][0], traded_picks=traded, order="last")
    assert sim["order"] == "simulated" and sim["scenario"]["kind"] == "last" and "A scenario, not the real order" in sim["scenario"]["words"]
    g = sim["gaps"][0]
    assert {p["status"] for p in g["picks"]} == {"simulated"} and g["simulated"] == 3 and g["confirmed"] == 0
    assert [p["owner"]["roster_id"] for p in g["picks"]] == [2, 2, 4]                 # the trade still applies in the scenario


def test_redraft_needs_are_unknown_before_the_draft_and_a_slot_is_only_ever_chosen():
    chain = _redraft_chain()                                       # every draft complete: the 2027 draft has no object yet
    ev = DI.events(chain)
    b = MS.between_view(chain, ev, team=2)
    assert b["order"] == "unsettled" and b["reason"] == "no_draft" and b["draft"] == {
        "draft_id": None, "season": 2027, "exists": False, "status": None, "type": None, "rounds": None, "kind_words": "draft",
        "words": "The 2027 draft: Sleeper has no draft object for it yet"}
    assert b["needs_status"] == "unknown" and b["needs_words"].startswith("Roster needs are unknown before a redraft draft")
    assert b["gaps"] == [] and b["scenario"] is None
    s = MS.between_view(chain, ev, team=2, slot=3)
    assert s["order"] == "simulated" and s["scenario"]["kind"] == "slot" and s["scenario"]["slot"] == 3
    assert s["scenario"]["words"].startswith("A scenario, not the real order: you in slot 3; nobody else's slot is set")
    assert [p["label"] for p in s["my_picks"]][:3] == ["1.03", "2.03", "3.03"]            # a snake: 4 teams
    g = s["gaps"][0]
    assert g["n"] == 2 and g["unset"] == 2 and g["managers"] == 0 and all(p["owner"] is None and p["status"] == "simulated" for p in g["picks"])
    assert g["competition_basis"] == "all_other_managers" and g["competition"][0]["of_managers"] == 3
    assert g["picks"][0]["need"] is None
    # the 2026 order repeated: every manager placed, each selection still marked simulated; needs still unknown
    assert {x["key"]: x["reason"] for x in b["scenarios"]}["last"] == "no_prior_order"      # the 2026 draft carries no order here
    chain[0]["drafts"][0]["draft_order"] = {U[i]: i for i in range(1, 5)}
    last = MS.between_view(chain, ev, team=2, order="last")
    assert last["order"] == "simulated" and [p["owner"]["roster_id"] for p in last["gaps"][0]["picks"]] == [3, 4, 4, 3]
    assert last["gaps"][0]["picks"][0]["need"]["status"] == "unknown"
    assert MS.between_view(chain, ev, team=None)["available"] is False


def test_a_draft_under_way_reads_needs_from_the_selections_made():
    made = [dict(_pick(1, 1, 1, U[1], "QB"), roster_id=1), dict(_pick(2, 1, 2, U[2], "TE"), roster_id=2)]
    chain = _with_open_draft(_redraft_chain(), order={1: 1, 2: 2, 3: 3, 4: 4}, dtype="snake", rounds=10, made=made)
    chain[0]["league"]["roster_positions"] = ["QB", "RB", "RB", "WR", "WR", "TE", "FLEX", "BN"]
    b = MS.between_view(chain, DI.events(chain), team=1, draft=chain[0]["drafts"][0])
    assert b["order"] == "confirmed" and b["my_picks"][0]["made"] and b["my_picks"][0]["player_name"].startswith("QB ")
    assert b["default_gap"] == 1                                   # my next pick not yet made is 2.04
    g = b["gaps"][0]
    assert [p["label"] for p in g["picks"]] == ["1.02", "1.03", "1.04", "2.04", "2.03", "2.02"]
    two = g["picks"][0]
    assert two["made"] and two["position"] == "TE" and two["need"]["status"] == "known" and "TE" not in two["need"]["short"]
    assert g["picks"][1]["need"]["status"] == "unknown" and b["needs_status"] == "partial"      # nothing selected yet: unknown, not zero


def test_a_first_year_league_has_no_history_and_no_order_to_repeat():
    first = _season(2026, SCRIPTS)
    first["drafts"][0]["status"] = "pre_draft"
    first["picks"]["D2026"] = []
    ev = DI.events([first])
    assert ev["drafts"][0]["counted"] is False and ev["drafts"][0]["excluded_reason"].startswith("not held yet")
    b = MS.between_view([first], ev, team=1, draft=first["drafts"][0])
    assert b["order"] == "unsettled" and b["history"]["drafts"] == 0 and "first-year league" in b["history"]["words"]
    sc = {s["key"]: s for s in b["scenarios"]}
    assert not sc["last"]["available"] and sc["last"]["reason"] == "no_prior_draft" and sc["slot"]["available"]
    s = MS.between_view([first], ev, team=1, draft=first["drafts"][0], slot=4)
    assert s["order"] == "simulated" and s["gaps"][0]["consecutive"]            # slot 4 of a 4-team snake: 1.04 then 2.01
    assert s["gaps"][1]["competition"][0]["words"] == "No prior draft to compare for the 3 other managers."


def test_an_auction_has_no_order_and_no_scenario():
    chain = _with_open_draft(_redraft_chain(), order=None, dtype="auction")
    b = MS.between_view(chain, DI.events(chain), team=1, draft=chain[0]["drafts"][0], slot=2)
    assert b["order"] == "unsettled" and b["reason"] == "auction" and b["gaps"] == [] and b["scenario"] is None


# ------------------------------------------------------------------------------------------- the comparison
def _matchups(points: dict[str, float]) -> dict[int, list]:
    return {1: [{"roster_id": 1, "matchup_id": 1, "points": 1.0, "players_points": points}]}


def test_draft_return_in_redraft_is_points_against_the_same_round():
    chain = _redraft_chain(2)
    picks = chain[0]["picks"]["D2026"]
    pts = {p["player_id"]: float(20 - p["round"]) + (5.0 if p["picked_by"] == U[1] else 0.0) for p in picks}
    c = MS.compare(chain, DI.events(chain), team=1, weeks_by_league={"L2026": _matchups(pts)}, transactions_by_league={"L2026": [], "L2025": None})
    dr = c["draft_return"]
    assert dr["available"] and dr["measure"] == "points_over_round" and dr["seasons_counted"] == [2026]
    assert dr["seasons_unavailable"] == [{"season": 2025, "reason": "no_points"}]            # not served: named, never a zero
    assert dr["baseline"][0] == {"label": "round 1", "picks": 4, "rate": 20.2} and "same round" in dr["words"]
    m = {x["user_id"]: x for x in c["managers"]}
    assert m[U[1]]["draft"]["avg_over"] == 3.8 and m[U[1]]["draft"]["rank"] == 1 and m[U[1]]["draft"]["picks"] == 10
    assert m[U[2]]["draft"]["avg_over"] == -1.2 and m[U[1]]["you"] and c["you"]["user_id"] == U[1]
    best = m[U[1]]["draft"]["best"][0]
    assert set(best) >= {"season", "round", "pick_no", "player_name", "position", "value", "over"} and best["over"] == 3.75
    assert c["activity"]["seasons_counted"] == [2026] and c["activity"]["seasons_unavailable"] == [{"season": 2025, "reason": "not_served"}]
    assert m[U[1]]["activity"] == {"2026": {"trades": 0, "waivers": 0, "free_agents": 0, "total": 0}}      # a valid zero for a season read


def test_no_points_anywhere_is_unavailable():
    chain = _redraft_chain(2)
    c = MS.compare(chain, DI.events(chain), transactions_by_league={})
    assert c["draft_return"]["available"] is False and c["draft_return"]["reason"] == "no_points"
    assert all(m["draft"]["available"] is False and m["activity"] == {} and m["activity_total"] is None for m in c["managers"])
    assert c["fits"]["available"] is False


def _trade(tid: str, leg: int, a: int, b: int, adds: dict[str, int], picks: list[dict] | None = None) -> dict:
    return {"transaction_id": tid, "type": "trade", "status": "complete", "leg": leg, "status_updated": 1_790_000_000_000 + leg * 604_800_000,
            "roster_ids": [a, b], "adds": adds, "drops": {}, "draft_picks": picks or [], "waiver_budget": []}


def test_activity_recurring_partners_and_the_deals_themselves():
    chain = _dynasty()
    players = {"p1": {"full_name": "Alpha One", "position": "RB"}, "p2": {"full_name": "Beta Two", "position": "WR"}}
    t26 = [_trade("t1", 3, 1, 2, {"p1": 1, "p2": 2}),
           _trade("t2", 5, 1, 2, {"p2": 1}, [{"season": "2027", "round": 1, "roster_id": 1, "previous_owner_id": 1, "owner_id": 2}]),
           {"transaction_id": "w1", "type": "waiver", "status": "complete", "leg": 2, "roster_ids": [3], "creator": U[3], "adds": {"p9": 3}},
           {"transaction_id": "w2", "type": "waiver", "status": "failed", "leg": 2, "roster_ids": [3], "creator": U[3]},
           {"transaction_id": "f1", "type": "free_agent", "status": "complete", "leg": 2, "roster_ids": [3], "creator": None}]
    c = MS.compare(chain, DI.events(chain), team=1, transactions_by_league={"L2026": t26, "L2025": [], "L2024": None}, players=players)
    m = {x["user_id"]: x for x in c["managers"]}
    assert m[U[1]]["activity"]["2026"] == {"trades": 2, "waivers": 0, "free_agents": 0, "total": 2}
    assert m[U[3]]["activity"]["2026"] == {"trades": 0, "waivers": 1, "free_agents": 1, "total": 2}       # the failed claim is not a move
    assert m[U[3]]["activity"]["2025"]["total"] == 0 and "2024" not in m[U[3]]["activity"]              # 2024 was not served
    assert c["activity"]["seasons_unavailable"] == [{"season": 2024, "reason": "not_served"}] and c["trades"]["n"] == 2
    p = m[U[1]]["partners"]
    assert len(p) == 1 and p[0]["user_id"] == U[2] and p[0]["trades"] == 2 and p[0]["recurring"] is True and p[0]["seasons"] == [2026]
    deal = p[0]["deals"][0]                                         # newest first: the actual deal, with its date and assets
    assert deal["transaction_id"] == "t2" and deal["week"] == 5 and deal["date"] == "2026-10-26"
    sides = {s["roster_id"]: s for s in deal["sides"]}
    assert [x["name"] for x in sides[1]["players"]] == ["Beta Two"] and sides[1]["picks"] == []
    assert sides[2]["picks"][0]["key"] == "2027-1-1" and sides[2]["picks"][0]["label"].startswith("2027 1st")
    assert m[U[3]]["partners"] == [] and "willing" not in str(c).lower().replace("willingness to trade", "").replace("would make the trade", "")


def test_potential_partners_are_complementary_roster_needs_with_the_date_and_the_evidence():
    chain = _dynasty()
    pos = {"q": "QB", "r": "RB", "w": "WR", "t": "TE"}
    players = {f"{k}{i}": {"full_name": f"{k}{i}", "position": v} for k, v in pos.items() for i in range(1, 30)}
    rosters = {1: ["q1", "q2", "q3", "r1", "r2", "r3", "r4", "r5", "w1", "w2", "w3", "w4", "w5"],            # no TE; 3 QB (more than 2 slots)
               2: ["q4", "r6", "r7", "r8", "r9", "r10", "w6", "w7", "w8", "w9", "w10", "t1", "t2", "t3", "t4"],    # 4 TE (more than 3); thin at QB
               3: ["q5", "q6", "r11", "r12", "r13", "r14", "w11", "w12", "w13", "w14", "t5", "t6", "t7"],          # covered everywhere
               4: []}
    for r in chain[0]["rosters"]:
        r["players"] = rosters[r["roster_id"]]
    c = MS.compare(chain, DI.events(chain), team=1, transactions_by_league={}, players=players, as_of="2026-12-17")
    m = {x["user_id"]: x for x in c["managers"]}
    f = m[U[1]]["fits"]
    assert c["fits"]["available"] and c["fits"]["as_of"] == "2026-12-17" and "estimates whether anyone would make the trade" in c["fits"]["words"]
    assert [(x["user_id"], x["mutual"], x["get"], x["give"]) for x in f] == [(U[2], True, ["TE"], ["QB"])]
    assert f[0]["as_of"] == "2026-12-17"
    assert f[0]["evidence"] == ["TE: Name u1 has 0 for 1 slot (+2 flex), Name u2 has 4", "QB: Name u2 has 1 for 1 slot (+1 flex), Name u1 has 3"]
    assert m[U[3]]["fits"] == [] and m[U[4]]["fits"] == [] and m[U[4]]["need"] is None       # an empty roster: unknown, not "needs everything"


def test_draft_return_in_dynasty_is_the_recaps_grade_by_manager():
    owners25 = {1: U[1], 2: U[2], 3: U[3], 4: "gone"}
    chain = _dynasty(owners_by_year={2025: owners25})
    value = {p["player_id"]: float(1000 - 10 * p["pick_no"] + (500 if p["picked_by"] == "gone" else 0))
             for s in chain for ps in s["picks"].values() for p in ps}
    c = MS.compare(chain, DI.events(chain), team=4, transactions_by_league={}, value_of=value.get)
    dr = c["draft_return"]
    assert dr["measure"] == "value_over_slot" and dr["seasons_counted"] == [2025, 2026] and "value over the slot" in dr["words"]
    assert [b["label"] for b in dr["baseline"]] == ["round 1", "round 2", "round 3"] and dr["baseline"][0]["picks"] == 8
    m = {x["user_id"]: x for x in c["managers"]}
    # by manager: the predecessor's three picks (and their surplus) are his, not the current manager's
    assert m["gone"]["draft"]["picks"] == 3 and m["gone"]["draft"]["avg_over"] > 300 and m["gone"]["in_league_now"] is False
    assert m[U[4]]["draft"]["picks"] == 3 and m[U[4]]["draft"]["seasons"] == [2026] and m[U[4]]["draft"]["avg_over"] < 0
    assert m[U[4]]["tenure"]["seasons"] == [2024, 2026]
