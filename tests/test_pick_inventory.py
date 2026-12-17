"""The pick inventory (league_lab.pick_inventory): who holds which unspent pick, the chain from a trade to the
selection a pick became, and the selections between two picks of one roster — on hand-built payloads in Sleeper's
documented shapes (never seen live: the module docstring). The handoff's cases: a traded pick, two firsts in one
trade, one pick traded twice, back-to-back picks, an unsettled order, missing history, an exercised pick not
counted twice."""

from __future__ import annotations

from dataclasses import dataclass

from league_lab import pick_inventory as PK

TEAMS = 4
ROSTERS = [{"roster_id": i, "owner_id": f"u{i}"} for i in range(1, TEAMS + 1)]


def league(status: str = "in_season", *, ltype: int = 2, draft_rounds: int | None = 3, season: int = 2026) -> dict:
    settings = {"type": ltype}
    if draft_rounds is not None:
        settings["draft_rounds"] = draft_rounds
    return {"league_id": "L26", "season": str(season), "status": status, "draft_id": "D26", "settings": settings}


def row(season: int, rnd: int, orig: int, prev: int, owner: int) -> dict:
    return {"season": str(season), "round": rnd, "roster_id": orig, "previous_owner_id": prev, "owner_id": owner}


def draft(did: str = "D26", *, season: int = 2026, status: str = "complete", dtype: str = "linear", rounds: int = 3,
          order: dict[int, int] | None = None, by: str = "slot_to_roster_id") -> dict:
    d = {"draft_id": did, "season": str(season), "type": dtype, "status": status, "settings": {"rounds": rounds, "teams": TEAMS}}
    if order is not None and by == "slot_to_roster_id":
        d["slot_to_roster_id"] = {str(s): r for s, r in order.items()}
    elif order is not None:
        d["draft_order"] = {f"u{r}": s for s, r in order.items()}
    return d


def made(order: dict[int, int], rounds: int, traded: dict[tuple[int, int], int] | None = None, *, upto: int | None = None) -> list[dict]:
    """A linear draft's pick rows: ``traded[(round, original)]`` = the roster that made the pick instead."""
    out, n = [], 0
    for rnd in range(1, rounds + 1):
        for slot in range(1, TEAMS + 1):
            n += 1
            if upto is not None and n > upto:
                return out
            orig = order[slot]
            owner = (traded or {}).get((rnd, orig), orig)
            out.append({"pick_no": n, "round": rnd, "draft_slot": slot, "roster_id": owner, "picked_by": f"u{owner}",
                        "player_id": f"p{n}", "is_keeper": None})
    return out


def trade(tid: str, when: int, picks: list[dict], *, status: str = "complete") -> dict:
    return {"transaction_id": tid, "type": "trade", "status": status, "created": when, "status_updated": when, "leg": when,
            "draft_picks": picks}


ORDER = {1: 3, 2: 1, 3: 4, 4: 2}


# ------------------------------------------------------------------------------------------------ keys and labels
def test_a_pick_is_its_season_round_and_original_roster():
    assert PK.pick_key("2027", 1, 3) == "2027-1-3" and PK.parse_key("2027-1-3") == (2027, 1, 3)
    names = {3: "Comets", 4: "Dynamo"}
    a = {"season": 2027, "round": 1, "original_roster_id": 3, "slot": None}
    b = {"season": 2027, "round": 1, "original_roster_id": 4, "slot": None}
    assert PK.label(a, names) == "2027 1st (Comets's)" and PK.label(b, names) == "2027 1st (Dynamo's)"      # told apart
    assert PK.label(a, names, my_roster=3) == "2027 1st (own)" and PK.label(a) == "2027 1st (roster 3's)"
    assert PK.label({**a, "round": 4, "slot": 2}, names) == "2027 4.02 (Comets's)"
    assert PK.label({"season": 2026, "round": 2, "original_roster_id": None}) == "2026 2nd (original team unresolved)"


# ------------------------------------------------------------------------------------------------ the inventory
def test_every_roster_owns_its_own_pick_unless_a_row_says_otherwise():
    inv = PK.inventory(league(), ROSTERS, [])
    assert inv["available"] and inv["first_unspent_season"] == 2027 and inv["seasons"] == [2027]       # at least next season
    assert inv["rounds"] == 3 and inv["rounds_source"] == "league_settings" and len(inv["picks"]) == 12
    assert all(p["owner_roster_id"] == p["original_roster_id"] and not p["traded"] for p in inv["picks"])
    assert all(p["slot"] is None and p["slot_status"] == "unresolved" and p["status"] == "unspent" for p in inv["picks"])
    assert inv["by_roster"][2] == ["2027-1-2", "2027-2-2", "2027-3-2"] and inv["coverage"]["slots"] == {"2027": "unresolved"}


def test_a_traded_pick():
    inv = PK.inventory(league(), ROSTERS, [row(2027, 2, 3, 3, 1)])
    p = next(x for x in inv["picks"] if x["key"] == "2027-2-3")
    assert (p["owner_roster_id"], p["previous_owner_roster_id"], p["traded"]) == (1, 3, True)
    assert inv["by_roster"][1] == ["2027-1-1", "2027-2-1", "2027-2-3", "2027-3-1"] and "2027-2-3" not in inv["by_roster"][3]
    assert inv["traded_away"][3] == ["2027-2-3"] and len(inv["picks"]) == 12
    assert inv["words"] == "12 unspent picks, 2027: 1 held by another team than the original."


def test_two_firsts_in_one_trade_stay_two_picks_labelled_by_their_team():
    rows = [row(2027, 1, 3, 3, 1), row(2027, 1, 4, 4, 1)]
    inv = PK.inventory(league(), ROSTERS, rows)
    firsts = [p for p in inv["picks"] if p["round"] == 1 and p["owner_roster_id"] == 1]
    assert [p["key"] for p in firsts] == ["2027-1-1", "2027-1-3", "2027-1-4"]
    names = {1: "Aces", 3: "Comets", 4: "Dynamo"}
    assert [PK.label(p, names, my_roster=1) for p in firsts] == ["2027 1st (own)", "2027 1st (Comets's)", "2027 1st (Dynamo's)"]
    t = trade("t1", 3, [{**rows[0], "league_id": None}, {**rows[1], "league_id": None}])
    assets = PK.trade_assets(t)
    assert [(a["key"], a["from_roster_id"], a["to_roster_id"]) for a in assets] == [("2027-1-3", 3, 1), ("2027-1-4", 4, 1)]
    chains = PK.pick_chains(rows, [t])
    assert chains["2027-1-3"]["owners"] == [3, 1] and chains["2027-1-4"]["owners"] == [4, 1]
    assert chains["2027-1-3"]["hops"][0]["transaction_id"] == "t1" and chains["2027-1-3"]["history"] == "complete"


def test_one_pick_traded_twice_keeps_its_chain_of_owners():
    rows = [row(2027, 2, 4, 2, 3)]                               # roster 4's second: now with 3, last from 2
    ts = [trade("late", 5, [row(2027, 2, 4, 2, 3)]), trade("early", 2, [row(2027, 2, 4, 4, 2)])]        # given out of order
    c = PK.pick_chain("2027-2-4", rows, ts)
    assert c["owners"] == [4, 2, 3] and c["owner_roster_id"] == 3 and c["history"] == "complete" and c["gaps"] == []
    assert [h["transaction_id"] for h in c["hops"]] == ["early", "late"] and c["status"] == "unspent" and c["selection"] is None
    inv = PK.inventory(league(), ROSTERS, rows)
    assert sum(1 for p in inv["picks"] if p["key"] == "2027-2-4") == 1                # one pick, however often traded
    assert next(p for p in inv["picks"] if p["key"] == "2027-2-4")["previous_owner_roster_id"] == 2
    assert PK.trade_assets(trade("x", 1, [row(2027, 2, 4, 4, 2)], status="failed")) == []


def test_missing_history_is_said_not_filled_in():
    """Sleeper's row says who holds the pick and where it last came from; the trades that moved it were made in a
    season whose transactions were not read."""
    direct = PK.pick_chain("2027-3-1", [row(2027, 3, 1, 1, 4)], [])
    assert direct["owners"] == [1, 4] and direct["history"] == "partial" and direct["hops"] == []
    assert direct["gaps"] == [{"after": 1, "before": 4, "direct": True}]             # the row itself says 1 → 4
    twice = PK.pick_chain("2027-3-1", [row(2027, 3, 1, 2, 4)], [])
    assert twice["owners"] == [1, 2, 4] and twice["history"] == "partial"
    assert twice["gaps"] == [{"after": 1, "before": 2, "direct": False}, {"after": 2, "before": 4, "direct": True}]
    half = PK.pick_chain("2027-3-1", [row(2027, 3, 1, 2, 4)], [trade("t", 4, [row(2027, 3, 1, 2, 4)])])
    assert half["owners"] == [1, 2, 4] and half["gaps"] == [{"after": 1, "before": 2, "direct": False}]
    assert PK.pick_chain("2027-1-2")["history"] == "untraded" and PK.pick_chain("2027-1-2")["owners"] == [2]


def test_rounds_are_never_assumed():
    inv = PK.inventory(league(draft_rounds=None), ROSTERS, [row(2027, 1, 3, 3, 1)])
    assert inv["available"] is False and inv["reason"] == "rounds_unknown" and inv["picks"] == []
    by_draft = PK.inventory(league(draft_rounds=None), ROSTERS, [], rookie_rounds=4)
    assert by_draft["available"] and by_draft["rounds"] == 4 and by_draft["rounds_source"] == "last_rookie_draft"
    given = PK.inventory(league(), ROSTERS, [], rounds=2, seasons_ahead=3)
    assert given["rounds_source"] == "given" and given["seasons"] == [2027, 2028, 2029] and len(given["picks"]) == 24
    assert PK.inventory({"league_id": "x"}, [], [])["reason"] == "no_league"


def test_the_horizon_is_the_traded_seasons_and_at_least_next_season():
    inv = PK.inventory(league(), ROSTERS, [row(2029, 1, 2, 2, 4), row(2025, 1, 1, 1, 2)])
    assert inv["seasons"] == [2027, 2028, 2029] and inv["coverage"]["traded_rows_spent"] == 1         # 2025 is spent
    redraft = PK.inventory(league(ltype=0, draft_rounds=15), ROSTERS, [])
    assert redraft["available"] and redraft["seasons"] == [] and redraft["picks"] == []               # no future picks of its own
    before = PK.inventory(league("pre_draft", ltype=0, draft_rounds=2), ROSTERS, [row(2026, 1, 1, 1, 2)])
    assert before["seasons"] == [2026] and before["by_roster"][2] == ["2026-1-1", "2026-1-2", "2026-2-2"]
    unknown = PK.inventory(league(), ROSTERS, [row(2027, 1, 9, 9, 1)])
    assert unknown["coverage"]["traded_rows_unknown_roster"] == 1


def test_an_exercised_pick_is_never_counted_as_unspent_too():
    """The 2026 draft is held: roster 3's first was traded to roster 1, who used it. The player it became is the
    asset; the pick is in ``exercised`` and nowhere in ``picks``."""
    d = draft(order=ORDER)
    rows = [row(2026, 1, 3, 3, 1), row(2027, 1, 3, 3, 1)]
    picks = {"D26": made(ORDER, 3, {(1, 3): 1})}
    inv = PK.inventory(league(), ROSTERS, rows, [d], picks)
    keys = [p["key"] for p in inv["picks"]]
    assert all(k.startswith("2027-") for k in keys) and len(keys) == len(set(keys)) == 12
    ex = {x["key"]: x for x in inv["exercised"]}
    assert len(ex) == 12 and not (set(ex) & set(keys))
    x = ex["2026-1-3"]
    assert (x["owner_roster_id"], x["original_roster_id"], x["player_id"], x["pick_no"], x["original_status"]) == (1, 3, "p1", 1, "confirmed")
    c = PK.pick_chain("2026-1-3", rows, [trade("t", 2, [row(2026, 1, 3, 3, 1)])], inv["exercised"])
    assert c["status"] == "exercised" and c["owners"] == [3, 1] and c["history"] == "complete"
    assert c["selection"] == {"player_id": "p1", "pick_no": 1, "slot": 1, "draft_id": "D26", "picked_by": "u1", "roster_id": 1}
    # a draft under way: the picks made are exercised, the rest of this season's are still picks
    live = PK.inventory(league("drafting"), ROSTERS, rows, [draft(order=ORDER, status="drafting")], {"D26": made(ORDER, 3, {(1, 3): 1}, upto=5)})
    assert live["first_unspent_season"] == 2026 and len(live["exercised"]) == 5
    assert sum(1 for p in live["picks"] if p["season"] == 2026) == 7 and not ({p["key"] for p in live["picks"]} & {x["key"] for x in live["exercised"]})
    nxt = next(p for p in live["picks"] if p["season"] == 2026)
    assert (nxt["pick_no"], nxt["slot"], nxt["slot_status"], nxt["draft_status"]) == (6, 2, "confirmed", "drafting")


def test_exercised_originals_without_an_order_are_inferred_only_when_certain():
    d = draft()                                                   # no order on the draft object
    rows = [row(2026, 1, 3, 3, 1)]
    ex = PK.exercised([d], {"D26": made(ORDER, 1, {(1, 3): 1})}, ROSTERS, rows)
    by_pick = {x["pick_no"]: x for x in ex}
    assert (by_pick[3]["original_roster_id"], by_pick[3]["original_status"]) == (4, "inferred")       # its only pick: its own
    assert by_pick[1]["original_roster_id"] is None and by_pick[1]["original_status"] == "unresolved" and by_pick[1]["key"] is None
    assert by_pick[2]["original_status"] == "unresolved"                                             # roster 1 made two: which is which?


# ------------------------------------------------------------------------------------------------ the order, between
def test_slot_map_reads_either_shape_and_refuses_an_order_with_holes():
    assert PK.slot_map(draft(order=ORDER)) == ORDER
    assert PK.slot_map(draft(order=ORDER, by="draft_order"), ROSTERS) == ORDER
    assert PK.slot_map(draft(order=ORDER, by="draft_order")) == {}                    # no rosters to join the users to
    assert PK.slot_map(draft(order={1: 3, 2: 1})) == {} and PK.slot_map(draft()) == {} and PK.slot_map(None) == {}


def test_draft_order_resolves_owners_through_trades():
    d = draft("D27", season=2027, status="pre_draft", order=ORDER)
    o = PK.draft_order(d, ROSTERS, [row(2027, 1, 3, 3, 1), row(2027, 2, 2, 2, 4)])
    assert o["order"] == "confirmed" and o["rounds"] == 3 and o["teams"] == 4 and len(o["picks"]) == 12
    assert [p["owner_roster_id"] for p in o["picks"][:4]] == [1, 1, 4, 2]             # roster 1 holds roster 3's first
    assert o["picks"][0] == {"pick_no": 1, "round": 1, "slot": 1, "original_roster_id": 3, "owner_roster_id": 1, "traded": True,
                             "key": "2027-1-3", "status": "confirmed", "made": False, "player_id": None, "picked_by": None}
    assert o["picks"][7]["owner_roster_id"] == 4 and o["picks"][7]["original_roster_id"] == 2
    snake = PK.draft_order(draft(dtype="snake", order={s: s for s in range(1, 5)}), ROSTERS)
    assert [p["slot"] for p in snake["picks"][:8]] == [1, 2, 3, 4, 4, 3, 2, 1]
    third = draft(dtype="snake", order={s: s for s in range(1, 5)})
    third["settings"]["reversal_round"] = 3
    assert [p["slot"] for p in PK.draft_order(third, ROSTERS)["picks"][8:12]] == [4, 3, 2, 1]        # round 3 turns again


def test_between_lists_the_selections_between_two_of_my_picks_repeats_included():
    d = draft("D27", season=2027, status="pre_draft", order=ORDER)
    o = PK.draft_order(d, ROSTERS, [row(2027, 1, 4, 4, 1), row(2027, 2, 3, 3, 1)])
    # round 1: 3, 1, [4→1], 2 · round 2: [3→1], 1, 4, 2 · round 3: 3, 1, 4, 2
    b = PK.between(o, 2)
    assert (b["from_pick"]["pick_no"], b["to_pick"]["pick_no"]) == (4, 8) and b["order"] == "confirmed" and b["n"] == 3
    assert [(p["pick_no"], p["owner_roster_id"]) for p in b["between"]] == [(5, 1), (6, 1), (7, 4)]
    assert b["rosters"] == [{"roster_id": 1, "picks": 2, "pick_nos": [5, 6]}, {"roster_id": 4, "picks": 1, "pick_nos": [7]}]
    assert b["confirmed"] == 3 and b["simulated"] == 0 and all(p["status"] == "confirmed" for p in b["between"])
    assert b["between"][0]["key"] == "2027-2-3" and b["between"][0]["original_roster_id"] == 3      # whose pick it was
    assert PK.between(o["picks"], 2, 8)["to_pick"]["pick_no"] == 12                                  # the list is taken too


def test_consecutive_picks_have_nobody_between_them():
    d = draft("D27", season=2027, status="pre_draft", order=ORDER)
    o = PK.draft_order(d, ROSTERS, [row(2027, 1, 4, 4, 1)])                      # roster 1 picks 2nd and 3rd
    b = PK.between(o, 1)
    assert (b["from_pick"]["pick_no"], b["to_pick"]["pick_no"]) == (2, 3)
    assert b["between"] == [] and b["n"] == 0 and b["rosters"] == [] and b["reason"] is None and b["order"] == "confirmed"
    last = PK.between(o, 1, 10)
    assert last["reason"] == "last_pick" and last["to_pick"] is None and last["from_pick"]["pick_no"] == 10
    assert PK.between(o, 1, 1)["reason"] == "not_your_pick" and PK.between(o, 9)["reason"] == "no_pick"


def test_an_unsettled_order_invents_no_slot_and_a_hypothetical_one_is_marked():
    d = draft("D27", season=2027, status="pre_draft")                      # no order yet
    o = PK.draft_order(d, ROSTERS)
    assert o["order"] == "unsettled" and o["reason"] == "no_order" and o["picks"] == []
    b = PK.between(o, 2)
    assert b["order"] == "unsettled" and b["reason"] == "no_order" and b["between"] == [] and b["from_pick"] is None
    assert PK.draft_order(None)["reason"] == "no_draft" and PK.between(PK.draft_order(None), 1)["reason"] == "no_draft"
    assert PK.draft_order(draft(dtype="auction", order=ORDER))["reason"] == "auction"
    assert PK.between([], 1)["order"] == "unsettled"
    sim = PK.draft_order(d, ROSTERS, [row(2027, 1, 3, 3, 1)], assumed_slots=ORDER)
    assert sim["order"] == "simulated" and all(p["status"] == "simulated" for p in sim["picks"])
    sb = PK.between(sim, 2)
    assert sb["order"] == "simulated" and sb["simulated"] == sb["n"] == 3 and sb["confirmed"] == 0
    inv = PK.inventory(league("pre_draft"), ROSTERS, [], [draft(status="pre_draft")])
    assert all(p["slot"] is None and p["slot_status"] == "unresolved" for p in inv["picks"]) and inv["seasons"] == [2026, 2027]


def test_picks_already_made_carry_their_player():
    d = draft(order=ORDER, status="drafting")
    o = PK.draft_order(d, ROSTERS, [row(2026, 1, 3, 3, 1)], made(ORDER, 3, {(1, 3): 1}, upto=2))
    assert [(p["made"], p["player_id"], p["owner_roster_id"]) for p in o["picks"][:3]] == [(True, "p1", 1), (True, "p2", 1), (False, None, 4)]
    b = PK.between(o, 1)                                          # roster 1's next pick not yet made
    assert b["from_pick"]["pick_no"] == 6 and b["to_pick"]["pick_no"] == 10


# ------------------------------------------------------------------------------------------------ the price
@dataclass
class VP:
    label: str
    season: int
    round: int
    slot: int | None
    tier: str | None
    v: int | None

    def value(self, _flavour: str) -> int | None:
        return self.v


FILE = [VP("2026 Pick 1.01", 2026, 1, 1, None, 7000), VP("2026 Pick 1.02", 2026, 1, 2, None, 6000), VP("2026 Pick 1.04", 2026, 1, 4, None, 4000),
        VP("2027 Early 1st", 2027, 1, None, "early", 5400), VP("2027 Mid 1st", 2027, 1, None, "mid", 4200), VP("2027 Late 1st", 2027, 1, None, "late", 3300),
        VP("2028 1st", 2028, 1, None, None, 4000), VP("2028 2nd", 2028, 2, None, None, None)]


def test_price_is_exact_a_tier_a_range_the_round_or_unpriced_never_zero():
    def p(season, rnd, slot=None):
        return {"season": season, "round": rnd, "slot": slot, "slot_status": "confirmed" if slot else "unresolved"}
    assert PK.price(p(2026, 1, 2), FILE, "sf") == {"status": "exact", "value": 6000, "min": 6000, "max": 6000, "labels": ["2026 Pick 1.02"], "flavour": "sf"}
    r = PK.price(p(2026, 1), FILE, "sf")
    assert (r["status"], r["value"], r["min"], r["max"], r["labels"]) == ("range", None, 4000, 7000, ["2026 Pick 1.04", "2026 Pick 1.01"])
    r = PK.price(p(2027, 1), FILE, "sf")
    assert (r["status"], r["value"], r["min"], r["max"]) == ("range", None, 3300, 5400)
    t = PK.price(p(2027, 1, 11), FILE, "sf", teams=12)
    assert (t["status"], t["value"], t["labels"]) == ("tier", 3300, ["2027 Late 1st"])
    assert [PK.tier_of(s, 12) for s in (1, 4, 5, 8, 9, 12)] == ["early", "early", "mid", "mid", "late", "late"] and PK.tier_of(13, 12) is None
    assert PK.price(p(2028, 1), FILE, "sf")["status"] == "round" and PK.price(p(2028, 1), FILE, "sf")["value"] == 4000
    for none in (p(2028, 2), p(2029, 1), p(2026, 4)):
        assert PK.price(none, FILE, "sf") == {"status": "unpriced", "value": None, "min": None, "max": None, "labels": [], "flavour": "sf"}
    odd = PK.price(p(2026, 1, 3), FILE, "sf", teams=4)              # a confirmed slot the file has no row for
    assert (odd["status"], odd["value"], odd["min"], odd["max"]) == ("range", None, 4000, 7000)
