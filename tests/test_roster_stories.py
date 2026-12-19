"""MS-1: roster_stories — the rookie class by selecting roster and the depth pair's historical ceiling. Synthetic."""

from __future__ import annotations

from datetime import date

from league_lab import roster_stories as RS

SLOTS = ["QB", "RB", "WR", "TE", "FLEX", "SUPER_FLEX", "BN", "BN", "BN", "BN"]

PLAYERS = {
    "q1": {"position": "QB", "fantasy_positions": ["QB"], "full_name": "Quinn One", "birth_date": "1996-01-01"},
    "r1": {"position": "RB", "fantasy_positions": ["RB"], "full_name": "Rex One", "birth_date": "1999-01-01"},
    "r2": {"position": "RB", "fantasy_positions": ["RB"], "full_name": "Rex Two", "birth_date": "2001-01-01"},
    "w1": {"position": "WR", "fantasy_positions": ["WR"], "full_name": "Walt One", "birth_date": "1998-01-01"},
    "w2": {"position": "WR", "fantasy_positions": ["WR"], "full_name": "Walt Two", "birth_date": "2000-06-01"},
    "t1": {"position": "TE", "fantasy_positions": ["TE"], "full_name": "Ted Old", "birth_date": "1993-05-05"},
    "t2": {"position": "TE", "fantasy_positions": ["TE"], "full_name": "Ted Young", "birth_date": "2000-04-04"},
    "k1": {"position": "RB", "fantasy_positions": ["RB"], "full_name": "Rookie Back", "birth_date": "2004-02-02"},
    "k2": {"position": "WR", "fantasy_positions": ["WR"], "full_name": "Rookie Wideout", "birth_date": "2004-03-03"},
    "k3": {"position": "QB", "fantasy_positions": ["QB"], "full_name": "Rookie Passer", "birth_date": "2003-09-09"},
    "k4": {"position": "TE", "fantasy_positions": ["TE"], "full_name": "Rookie Tight", "birth_date": "2004-07-07"},
    "x1": {"position": "WR", "fantasy_positions": ["WR"], "full_name": "Other Rookie"},
}

ROSTERS = [{"roster_id": 1, "owner_id": "u1"}, {"roster_id": 2, "owner_id": "u2"}, {"roster_id": 3, "owner_id": "u3"}]
USERS = [{"user_id": "u1", "display_name": "alpha", "metadata": {"team_name": "Team Alpha"}},
         {"user_id": "u2", "display_name": "beta"},
         {"user_id": "u3", "display_name": "gamma"}]


def league(**kw):
    lg = {"league_id": "L", "season": "2026", "previous_league_id": "L0", "roster_positions": SLOTS,
          "settings": {"type": 2, "playoff_week_start": 4, "last_scored_leg": 5}}
    lg.update(kw)
    return lg


def mu(rid, starters, sp, players_points, mid=1):
    return {"roster_id": rid, "matchup_id": mid, "starters": starters, "starters_points": sp,
            "players": list(players_points), "players_points": players_points, "points": sum(sp)}


# roster 1 starts: QB, RB, WR, TE, FLEX, SUPER_FLEX
def rookie_weeks():
    return {
        # week 1: k1 at FLEX, k3 at SUPER_FLEX; k2 on the bench
        1: [mu(1, ["q1", "r1", "w1", "t1", "k1", "k3"], [20, 10, 12, 8, 7.5, 15.25],
               {"q1": 20, "r1": 10, "w1": 12, "t1": 8, "k1": 7.5, "k3": 15.25, "k2": 3.1}),
            mu(2, ["x1"], [5], {"x1": 5})],
        # week 2: k1 at RB, k2 bench, k3 bench
        2: [mu(1, ["q1", "k1", "w1", "t1", "r1", "w2"], [18, 11, 9, 6, 4, 5],
               {"q1": 18, "k1": 11, "w1": 9, "t1": 6, "r1": 4, "w2": 5, "k2": 0, "k3": 2.0}),
            mu(2, ["x1"], [6], {"x1": 6})],
        # week 3: k2 traded away (on roster 2), k1 bench
        3: [mu(1, ["q1", "r1", "w1", "t1", "r2", "w2"], [10, 10, 10, 10, 10, 10],
               {"q1": 10, "r1": 10, "w1": 10, "t1": 10, "r2": 10, "w2": 10, "k1": 1.0, "k3": 0.0}),
            mu(2, ["x1", "k2"], [6, 9], {"x1": 6, "k2": 9})],
        # playoff week: not counted
        4: [mu(1, ["q1", "k1", "w1", "t1", "r1", "w2"], [1, 50, 1, 1, 1, 1],
               {"q1": 1, "k1": 50, "w1": 1, "t1": 1, "r1": 1, "w2": 1})],
    }


DRAFT = {"draft_id": "D1", "season": "2026", "type": "linear", "status": "complete", "settings": {"rounds": 2},
         "slot_to_roster_id": {"1": 2, "2": 1, "3": 3}}
PICKS = {"D1": [
    {"round": 1, "draft_slot": 1, "pick_no": 1, "roster_id": 1, "player_id": "k1"},   # roster 2's slot, used by 1
    {"round": 1, "draft_slot": 2, "pick_no": 2, "roster_id": 3, "player_id": "x1"},   # roster 1's slot, used by 3
    {"round": 1, "draft_slot": 3, "pick_no": 3, "roster_id": 1, "player_id": "k3"},   # roster 3's slot, used by 1
    {"round": 2, "draft_slot": 1, "pick_no": 4, "roster_id": 2, "player_id": "k4"},
    {"round": 2, "draft_slot": 2, "pick_no": 5, "roster_id": 1, "player_id": "k2",
     "metadata": {"first_name": "Rookie", "last_name": "Wideout", "position": "WR"}},
    {"round": 2, "draft_slot": 3, "pick_no": 6, "roster_id": 3, "player_id": "zz"},
]}


def rc(rid=1, **kw):
    return RS.rookie_class(kw.pop("lg", league()), ROSTERS, USERS, rookie_weeks(), PLAYERS, kw.pop("drafts", [DRAFT]),
                           kw.pop("picks", PICKS), rid, **kw)


def test_selection_credited_to_selecting_roster_and_via_trade():
    r = rc()
    assert r["available"] is True and r["draft_id"] == "D1"
    assert [x["pick"] for x in r["rows"]] == ["1.01", "1.03", "2.02"]
    k1, k3, k2 = r["rows"]
    assert k1["player_id"] == "k1" and k1["original_roster_id"] == 2 and k1["via_trade"] is True
    assert k3["original_roster_id"] == 3 and k3["via_trade"] is True
    assert k2["original_roster_id"] == 1 and k2["via_trade"] is False
    assert k1["original_team_name"] == "beta"
    # roster 2 does not get credit for k1 even though slot 1 was originally theirs
    assert [x["player_id"] for x in rc(2)["rows"]] == ["k4"]


def test_own_picks_elsewhere():
    r = rc()
    assert r["own_picks_elsewhere"] == [{"pick": "1.02", "selected_by_roster_id": 3, "team_name": "gamma",
                                         "player_id": "x1", "name": "Other Rookie"}]


def test_flex_and_superflex_starts_counted_and_weeks():
    k1, k3, k2 = rc()["rows"]
    assert k1["starts"] == 2 and k1["starting_points"] == 18.5
    assert [(w["week"], w["started"], w["slot"], w["points"]) for w in k1["weeks"]] == [
        (1, True, "FLEX", 7.5), (2, True, "RB", 11.0), (3, False, None, 1.0)]
    assert k1["rostered_points"] == 19.5            # 7.5 + 11 + 1 (bench); the playoff week's 50 is not counted
    assert k3["starts"] == 1 and k3["weeks"][0]["slot"] == "SUPER_FLEX" and k3["starting_points"] == 15.25
    assert k3["rostered_points"] == 17.25


def test_zero_starts_and_off_roster_week():
    k2 = rc()["rows"][2]
    assert k2["starts"] == 0 and k2["starting_points"] == 0.0
    assert [(w["on_roster"], w["points"]) for w in k2["weeks"]] == [(True, 3.1), (True, 0.0), (False, None)]
    assert k2["rostered_points"] == 3.1             # his 9 for roster 2 in week 3 is not this roster's


def test_totals_top_share_coverage_basis():
    r = rc()
    assert r["totals"] == {"selections": 3, "starts": 3, "starting_points": 33.75}
    assert r["top"]["player_id"] == "k1" and r["top"]["share"] == round(18.5 / 33.75, 3)
    assert r["coverage"] == {"weeks": [1, 2, 3], "weeks_with_lineups": 3, "weeks_missing": []}
    assert "weeks 1–3" in r["basis"] and "FLEX or Superflex" in r["basis"]


def test_share_none_when_class_scored_nothing():
    picks = {"D1": [{"round": 2, "draft_slot": 2, "pick_no": 5, "roster_id": 1, "player_id": "k2"}]}
    r = rc(picks=picks)
    assert r["totals"]["starting_points"] == 0.0 and r["top"]["share"] is None


def test_roster_with_no_selections():
    picks = {"D1": [p for p in PICKS["D1"] if p["roster_id"] != 1]}
    r = rc(picks=picks)
    assert r["available"] is True and r["rows"] == [] and r["reason"] == "no_selections"
    assert r["top"] is None and "no selections" in r["words"]


def test_redraft_and_startup_only():
    r = rc(lg=league(settings={"type": 0, "playoff_week_start": 4, "last_scored_leg": 5}))
    assert r["available"] is False and r["reason"] == "no_rookie_draft"
    startup = {**DRAFT, "settings": {"rounds": 25}}
    assert rc(drafts=[startup])["reason"] == "no_rookie_draft"
    # first season, one short draft: it is the startup
    assert rc(lg=league(previous_league_id=None))["reason"] == "no_rookie_draft"
    assert rc(lg=league(previous_league_id=None), first_season=False)["available"] is True


def test_slot_owner_from_draft_order_when_slot_map_missing():
    d = {**DRAFT, "slot_to_roster_id": None, "draft_order": {"u2": 1, "u1": 2, "u3": 3}}
    r = rc(drafts=[d])
    assert [x["original_roster_id"] for x in r["rows"]] == [2, 3, 1]
    assert r["own_picks_elsewhere"][0]["pick"] == "1.02"


# ------------------------------------------------------------------------------------------------ depth
def depth_weeks():
    def wk(starters, sp, extra):
        return [mu(1, starters, sp, {**dict(zip(starters, sp, strict=True)), **extra})]
    return {
        # t1 at TE, t2 at FLEX in weeks 1–3; bench w2 / r2
        1: wk(["q1", "r1", "w1", "t1", "t2", "q1b"], [20, 10, 12, 8, 6, 9], {"w2": 7.0, "r2": 3.0}),
        2: wk(["q1", "r1", "w1", "t1", "t2", "q1b"], [20, 10, 12, 5, 9, 9], {"w2": 2.0, "r2": 4.5}),
        3: wk(["q1", "r1", "w1", "t2", "t1", "q1b"], [20, 10, 12, 9, 15, 9], {"w2": -1.0, "r2": 0.0}),
        # week 4 is the playoffs: ignored
        4: wk(["q1", "r1", "w1", "t1", "t2", "q1b"], [1, 1, 1, 1, 1, 1], {"w2": 1.0}),
    }


DPLAYERS = {**PLAYERS, "q1b": {"position": "QB", "fantasy_positions": ["QB"], "full_name": "Quinn Backup",
                               "years_exp": 12}}


def test_depth_pair_and_chain_flex_to_te():
    d = RS.depth(league(), ROSTERS, USERS, depth_weeks(), DPLAYERS, 1)
    assert d["available"] is True and d["label"] == "Historical ceiling"
    assert d["pair"]["older"]["player_id"] == "t1" and d["pair"]["younger"]["player_id"] == "t2"
    assert d["pair"]["older_basis"] == "birth_date" and d["pair"]["older"]["age_at"] == 33
    assert d["weeks_together"] == [1, 2, 3] and d["removed_id"] == "t1"
    w1 = d["weeks"][0]
    assert w1["actual_points"] == 65.0 and w1["enters"] == "w2"
    assert w1["ceiling_points"] == 64.0 and w1["lost"] == 1.0
    assert [(c["player_id"], c["from_slot"], c["to_slot"]) for c in w1["chain"]] == [("t2", "FLEX", "TE"),
                                                                                     ("w2", "BN", "FLEX")]
    assert "Ted Young (TE) moves from FLEX to TE" in w1["words"] and "Walt Two (WR) fills the open FLEX" in w1["words"]
    # week 2: the best bench player is the RB
    assert d["weeks"][1]["enters"] == "r2" and d["weeks"][1]["ceiling_points"] == 64.5
    # week 3: t1 at FLEX; the bench's best that fits (0.0 beats -1.0) enters FLEX, nobody slides
    w3 = d["weeks"][2]
    assert w3["enters"] == "r2" and [(c["from_slot"], c["to_slot"]) for c in w3["chain"]] == [("BN", "FLEX")]
    assert w3["lost"] == 15.0
    assert d["totals"] == {"weeks": 3, "lost": round(1.0 + 0.5 + 15.0, 2)}


def test_depth_needs_three_weeks_and_a_flex_seat():
    ws = depth_weeks()
    del ws[3]
    assert RS.depth(league(), ROSTERS, USERS, ws, DPLAYERS, 1)["reason"] == "no_pair"
    # two QBs in QB and SUPER_FLEX count (Superflex is a flex seat): q1 + q1b in all three weeks — a tie with the TEs
    # broken by the pair holding the oldest player (t1, born 1993; q1b has only years_exp so ranks after birth dates)
    d = RS.depth(league(), ROSTERS, USERS, depth_weeks(), DPLAYERS, 1)
    assert d["pair"]["older"]["player_id"] == "t1"


def test_depth_tie_goes_to_pair_with_older_player():
    # a WR at Superflex beside the WR starter, weeks 1–3: ties the TE pair (3 weeks); the older member decides
    weeks = {w: [{**ms[0], "starters": [("w2" if x == "q1b" else x) for x in ms[0]["starters"]]}] for w, ms in depth_weeks().items()}
    players = {**DPLAYERS, "t1": {**DPLAYERS["t1"], "birth_date": "2002-01-01"},
               "t2": {**DPLAYERS["t2"], "birth_date": "2003-01-01"},
               "w1": {**DPLAYERS["w1"], "birth_date": "1990-01-01"}}
    d = RS.depth(league(), ROSTERS, USERS, weeks, players, 1)
    assert d["pair"]["older"]["player_id"] == "w1" and d["pair"]["younger"]["player_id"] == "w2"


def test_two_qbs_in_qb_and_superflex_are_not_a_depth_pair():
    # q1 at QB and q1b at SUPER_FLEX every week is how a Superflex lineup is meant to look: the TE pair is the story
    players = {**DPLAYERS, "q1b": {**DPLAYERS["q1b"], "birth_date": "1985-01-01"}}
    d = RS.depth(league(), ROSTERS, USERS, depth_weeks(), players, 1)
    assert {d["pair"]["older"]["player_id"], d["pair"]["younger"]["player_id"]} == {"t1", "t2"}


def test_older_by_years_exp_then_unknown():
    p = {"a": {"years_exp": 2}, "b": {"years_exp": 7}, "c": {}, "d": {}}
    assert RS.older_of(p, "a", "b") == ("b", "a", "years_exp")
    assert RS.older_of(p, "d", "c")[2] == "unknown"
    assert RS.age_at({"a": {"birth_date": "2000-01-02"}}, "a", date(2027, 1, 1)) == 26
    assert RS.age_at(p, "a", date(2027, 1, 1)) is None
