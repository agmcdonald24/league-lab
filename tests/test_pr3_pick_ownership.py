"""PR 3 (ISAF Mobile Navigation): dynasty pick ownership (league_lab.pick_ownership).

The regression case is the production dynasty league (1321941740235550720, "Forever Unclean Dynasty"), team 12 "Shake &
Bake": its own 2027 3rd went to Taco Corp. (roster 8); it holds the 2027 3rd originally belonging to Them GriDDy
Njigba's (roster 9). The net count of 2027 picks is unchanged (four), and both moves must still show."""

from __future__ import annotations

from league_lab import pick_ownership as PO

NAMES = {1: "Pitts n’ Titts", 2: "Hakuna Nacua", 3: "Owner Of @kuch4120", 4: "masonbrandonn", 5: "The72Repeat",
         6: "Watsconsent", 7: "Chillen wit Mahomes", 8: "Taco Corp.", 9: "Them GriDDy Njigba’s", 10: "Ward of the Rings",
         11: "2 da Moon wit Love", 12: "Shake & Bake"}
ROSTERS = [{"roster_id": r, "owner_id": f"u{r}"} for r in NAMES]
NAMEMAP = {r: {"team_name": n, "manager_name": f"m{r}"} for r, n in NAMES.items()}
LEAGUE = {"league_id": "1321941740235550720", "season": "2026", "status": "in_season", "total_rosters": 12,
          "settings": {"type": 2, "draft_rounds": 4, "num_teams": 12}}
DRAFTS_2026 = [{"draft_id": "d26", "season": "2026", "status": "complete", "type": "linear",
                "slot_to_roster_id": {str(i): i for i in range(1, 13)}, "settings": {"rounds": 4}}]
TRADED = [
    {"season": "2027", "round": 3, "roster_id": 12, "owner_id": 8, "previous_owner_id": 12},   # own 3rd → Taco Corp.
    {"season": "2027", "round": 3, "roster_id": 9, "owner_id": 12, "previous_owner_id": 9},    # Njigba's 3rd → us
]


def _team(traded=TRADED, drafts=DRAFTS_2026, league=LEAGUE):
    g = PO.build(league, ROSTERS, NAMEMAP, traded, drafts)
    return g, PO.for_team(g, 12)


def test_shake_and_bake_2027_third():
    g, t = _team()
    assert g["seasons"] == [2027, 2028, 2029] and g["rounds"] == 4 and g["rounds_from"] == "league"
    assert len(g["picks"]) == 3 * 4 * 12 and g["issues"] == []
    thirds = [p for p in t["owned"] if p["season"] == 2027 and p["round"] == 3]
    assert len(thirds) == 1
    p = thirds[0]
    assert p["origin"] == "acquired" and p["original_team"] == "Them GriDDy Njigba’s" and p["owner_team"] == "Shake & Bake"
    assert p["pick_label"] == "2027 3rd" and p["slot"] is None and not p["order_confirmed"] and p["certain"]
    away = t["traded_away"]
    assert [(a["season"], a["round"], a["owner_team"]) for a in away] == [(2027, 3, "Taco Corp.")]
    s27 = t["by_season"][0]
    assert s27 == {"season": 2027, "owned": 4, "own": 3, "acquired": 1, "traded_away": 1, "default": 4, "net": 0}
    # Taco Corp. holds two 2027 3rds; Njigba's has none
    taco = PO.for_team(g, 8)
    assert sorted(p["original_team"] for p in taco["owned"] if p["season"] == 2027 and p["round"] == 3) == ["Shake & Bake", "Taco Corp."]
    assert not [p for p in PO.for_team(g, 9)["owned"] if p["season"] == 2027 and p["round"] == 3]


def test_a_number_only_from_a_confirmed_order():
    # after the rollover: the 2027 league's draft with its order set (linear) → 3.05 for Njigba's slot 5
    league = {**LEAGUE, "season": "2027", "status": "pre_draft"}
    drafts = [{"draft_id": "d27", "season": "2027", "status": "pre_draft", "type": "linear",
               "slot_to_roster_id": {str(s): r for s, r in zip(range(1, 13), [3, 1, 2, 4, 9, 5, 6, 7, 10, 11, 8, 12], strict=True)},
               "settings": {"rounds": 4}}]
    g, t = _team(drafts=drafts, league=league)
    assert g["seasons"] == [2027, 2028, 2029]
    p = next(p for p in t["owned"] if p["season"] == 2027 and p["round"] == 3)
    assert p["pick_label"] == "2027 3.05" and p["order_confirmed"] and p["slot"] == 5
    # 2028 has no draft object: round only
    assert all(not x["order_confirmed"] and x["pick_label"].endswith(("st", "nd", "rd", "th")) for x in t["owned"] if x["season"] == 2028)
    # no order set yet: round only
    g2, t2 = _team(drafts=[{**drafts[0], "slot_to_roster_id": None, "draft_order": None}], league=league)
    assert all(not x["order_confirmed"] for x in t2["owned"])


def test_snake_and_reversal_orders():
    league = {**LEAGUE, "season": "2027", "status": "pre_draft"}
    snake = {"draft_id": "d", "season": "2027", "status": "pre_draft", "type": "snake",
             "draft_order": {f"u{r}": r for r in range(1, 13)}, "settings": {"rounds": 4}}
    g = PO.build(league, ROSTERS, NAMEMAP, [], [snake])
    p = {(x["round"], x["original_roster_id"]): x for x in g["picks"] if x["season"] == 2027}
    assert p[(1, 3)]["pick_label"] == "2027 1.03" and p[(2, 3)]["pick_label"] == "2027 2.10"
    third = PO.build(league, ROSTERS, NAMEMAP, [], [{**snake, "settings": {"rounds": 4, "reversal_round": 3}}])
    assert all(not x["order_confirmed"] for x in third["picks"])


def test_uncertain_ownership_is_said():
    g, t = _team(traded=None)
    assert not g["ownership_known"] and all(not p["certain"] and p["uncertain_reason"] == "unread" for p in g["picks"])
    bad = TRADED + [{"season": "2027", "round": 2, "roster_id": 12, "owner_id": 99, "previous_owner_id": 12},
                    {"season": "2027", "round": 6, "roster_id": 12, "owner_id": 4, "previous_owner_id": 12},
                    {"season": "2028", "round": 1, "roster_id": 12, "owner_id": 4, "previous_owner_id": 12},
                    {"season": "2028", "round": 1, "roster_id": 12, "owner_id": 5, "previous_owner_id": 4}]
    g, t = _team(traded=bad)
    by = {(p["season"], p["round"], p["original_roster_id"]): p for p in g["picks"]}
    assert by[(2027, 2, 12)]["uncertain_reason"] == "unknown_owner" and not by[(2027, 2, 12)]["certain"]
    assert by[(2027, 6, 12)]["uncertain_reason"] == "outside_settings"
    assert by[(2028, 1, 12)]["uncertain_reason"] == "conflict"
    assert len(g["issues"]) == 3
    assert by[(2027, 3, 9)]["certain"]                                  # the good rows stay certain


def test_window_rounds_and_past_seasons():
    # a traded row from a draft already held is not shown; one past the window extends it
    rows = [{"season": "2026", "round": 1, "roster_id": 12, "owner_id": 1, "previous_owner_id": 12},
            {"season": "2030", "round": 1, "roster_id": 12, "owner_id": 1, "previous_owner_id": 12}]
    g, t = _team(traded=rows)
    assert g["seasons"] == [2027, 2028, 2029, 2030] and 2026 not in {p["season"] for p in g["picks"]}
    # rounds from the newest draft when the league's setting is missing; none at all: no grid
    league = {**LEAGUE, "settings": {"type": 2}}
    g, _ = _team(league=league)
    assert g["rounds"] == 4 and g["rounds_from"] == "draft"
    g = PO.build(league, ROSTERS, NAMEMAP, [], [])
    assert g["rounds"] is None and g["picks"] == [] and g["issues"]
    assert PO.ordinal(1) == "1st" and PO.ordinal(2) == "2nd" and PO.ordinal(3) == "3rd" and PO.ordinal(11) == "11th"
    assert PO.is_dynasty(LEAGUE) and not PO.is_dynasty({"settings": {"type": 0}})
