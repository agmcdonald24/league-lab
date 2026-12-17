"""DY-2: the season recap's pure sections on synthetic Sleeper shapes (docs/DYNASTY.md § 5)."""

from __future__ import annotations

from league_lab import recap as R

LEAGUE = {"league_id": "L1", "name": "Test", "season": "2026", "status": "in_season",
          "settings": {"type": 2, "playoff_week_start": 4, "last_scored_leg": 4},
          "roster_positions": ["QB", "RB", "WR", "FLEX", "BN", "BN"]}
USERS = [{"user_id": "u1", "display_name": "Ann", "metadata": {"team_name": "Anvils"}},
         {"user_id": "u2", "display_name": "Bob", "metadata": {}},
         {"user_id": "u3", "display_name": "Cy", "metadata": {"team_name": "Cyclones"}},
         {"user_id": "u4", "display_name": "Dee", "metadata": {"team_name": "Dunes"}}]
ROSTERS = [{"roster_id": i, "owner_id": f"u{i}", "settings": {"wins": 2, "losses": 1, "fpts": 300 + i, "fpts_decimal": 50}}
           for i in (1, 2, 3, 4)]
PLAYERS = {"q1": {"full_name": "Quin One", "position": "QB"}, "r1": {"full_name": "Rush One", "position": "RB"},
           "r2": {"full_name": "Rush Two", "position": "RB"}, "w1": {"full_name": "Wide One", "position": "WR"},
           "w2": {"full_name": "Wide Two", "position": "WR"}, "t1": {"full_name": "Tight One", "position": "TE"}}


def _m(rid, mid, points, pp, starters=None):
    return {"roster_id": rid, "matchup_id": mid, "points": points, "players_points": pp, "starters": starters or []}


# three regular weeks (1-3) and one playoff week (4); week 2 byes for teams 3 and 4 (matchup_id None)
WEEKS = {
    1: [_m(1, 1, 120.0, {"q1": 30.0, "r1": 20.0, "w1": 50.0, "r2": 20.0}, ["q1", "r1", "w1", "r2"]),
        _m(2, 1, 80.0, {"q1": 20.0, "w2": 60.0}, ["q1", "w2"]),
        _m(3, 2, 100.0, {"t1": 10.0, "w1": 40.0, "r1": 50.0}, ["t1", "w1", "r1"]),
        _m(4, 2, 99.0, {"q1": 99.0}, ["q1"])],
    2: [_m(1, 1, 90.0, {"q1": 10.0, "w1": 80.0, "r2": 30.0}, ["q1", "w1"]),      # r2 on the bench with 30
        _m(2, 1, 95.0, {"w2": 95.0}, ["w2"]),
        _m(3, None, 70.0, {"r1": 70.0}, ["r1"]),                             # byes: matchup_id None
        _m(4, None, 0.0, {}, [])],
    3: [_m(1, 1, 110.0, {"w1": 110.0}, ["w1"]), _m(3, 1, 110.5, {"r1": 110.5}, ["r1"]),
        _m(2, 2, 60.0, {"w2": 60.0}, ["w2"]), _m(4, 2, 130.0, {"q1": 130.0}, ["q1"])],
    4: [_m(1, 1, 200.0, {"w1": 200.0}, ["w1"]), _m(3, 1, 10.0, {"r1": 10.0}, ["r1"])],
}
TRANSACTIONS = [
    {"type": "waiver", "status": "complete", "leg": 1, "transaction_id": "t1", "settings": {"waiver_bid": 40},
     "adds": {"r2": 1}, "drops": {"t1": 1}, "roster_ids": [1]},
    {"type": "free_agent", "status": "complete", "leg": 2, "transaction_id": "t2", "adds": {"w2": 2}, "drops": None, "roster_ids": [2]},
    {"type": "waiver", "status": "failed", "leg": 2, "transaction_id": "t3", "settings": {"waiver_bid": 99}, "adds": {"q1": 3}, "roster_ids": [3]},
    {"type": "trade", "status": "complete", "leg": 1, "transaction_id": "t4", "created": 1700000000000, "roster_ids": [1, 3],
     "adds": {"w1": 1, "r1": 3}, "drops": {"w1": 3, "r1": 1},
     "draft_picks": [{"owner_id": 3, "previous_owner_id": 1, "roster_id": 1, "round": 1, "season": "2027"}]},
]


def _chain():
    """Two seasons: 2025 (startup + rookie) → 2026 (rookie). Only 2026 has player points in WEEKS; 2025's weeks given too."""
    prior = {"league_id": "L0", "name": "Test", "season": "2025", "status": "complete", "settings": {"type": 2, "playoff_week_start": 4},
             "metadata": None, "previous_league_id": None}
    cur = dict(LEAGUE, previous_league_id="L0", metadata={"latest_league_winner_roster_id": "3"})
    users = USERS
    rosters25 = [{"roster_id": i, "owner_id": f"u{i}", "settings": {"wins": 3 - i % 2, "losses": i % 2, "fpts": 200 + i, "fpts_decimal": 0}}
                 for i in (1, 2, 3, 4)]
    drafts26 = [{"draft_id": "D26", "type": "snake", "season": "2026", "settings": {"rounds": 2}, "metadata": {"name": "2026 rookie draft"}}]
    drafts25 = [{"draft_id": "D25s", "type": "snake", "season": "2025", "settings": {"rounds": 12}, "metadata": {"name": "startup"}},
                {"draft_id": "D25r", "type": "snake", "season": "2025", "settings": {"rounds": 2}, "metadata": {"name": "rookie"}}]

    def pick(d, no, rnd, rid, uid, sid, pos):
        return {"draft_id": d, "pick_no": no, "round": rnd, "draft_slot": no, "roster_id": rid, "picked_by": uid, "player_id": sid,
                "metadata": {"first_name": PLAYERS.get(sid, {}).get("full_name", sid).split()[0],
                             "last_name": PLAYERS.get(sid, {}).get("full_name", "x x").split()[-1], "position": pos}}
    picks26 = [pick("D26", 1, 1, 2, "u2", "w2", "WR"), pick("D26", 2, 1, 4, "u4", "t1", "TE"),
               pick("D26", 3, 2, 1, "u1", "w1", "WR"), pick("D26", 4, 2, 3, "u3", "r2", "RB")]
    picks25 = [pick("D25r", 1, 1, 1, "u1", "r1", "RB"), pick("D25r", 2, 1, 3, "u3", "q1", "QB")]
    return [
        {"league": cur, "users": users, "rosters": ROSTERS, "drafts": drafts26, "picks": {"D26": picks26}},
        {"league": prior, "users": users, "rosters": rosters25, "drafts": drafts25, "picks": {"D25s": [], "D25r": picks25}},
    ]


def test_standings_regular_season_only_with_byes_and_luck():
    st = R.standings(LEAGUE, ROSTERS, USERS, WEEKS)
    assert st["available"] and st["weeks"] == 3
    by = {r["roster_id"]: r for r in st["rows"]}
    # team 1: W (120-80), L (90-95), L (110-110.5)
    assert (by[1]["wins"], by[1]["losses"], by[1]["games"]) == (1, 2, 3)
    assert by[1]["points_for"] == 320.0 and by[1]["points_against"] == 285.5
    # team 4: week 2 is a bye → two games; playoff week 4 excluded everywhere
    assert by[4]["games"] == 2 and by[4]["points_for"] == 229.0
    # all-play: week 1 team 1 (120) beats 3 others, week 2 loses to the only other team playing, week 3 beats 1
    assert by[1]["all_play_wins"] == 3 + 0 + 1 and by[1]["luck_wins"] == round(1 - 3 * by[1]["all_play_pct"], 2)
    assert st["rows"][0]["standing"] == 1 and st["rows"][0]["roster_id"] == 3


def test_chaos_and_shame_pick_the_right_games():
    st = R.standings(LEAGUE, ROSTERS, USERS, WEEKS)
    ch = R.chaos(LEAGUE, st, WEEKS)
    assert ch["highest_week"]["points"] == 130.0 and ch["highest_week"]["team_name"] == "Dunes"
    assert ch["closest_game"]["margin"] == 0.5 and ch["closest_game"]["week"] == 3
    assert ch["biggest_blowout"]["margin"] == 70.0
    sh = R.shame(LEAGUE, st, WEEKS, ROSTERS, PLAYERS)
    assert sh["worst_week"]["points"] == 60.0 and sh["robbed"]["points"] == 110.0      # Anvils lost 110–110.5
    assert sh["luckiest_win"]["points"] == 95.0
    # bench: week 2 Anvils started q1+w1 (90) with r2 (30) on the bench; best lineup QB,RB,WR,FLEX = 120 → 30 left
    assert sh["bench"]["available"]
    b = {r["roster_id"]: r["left_on_bench"] for r in sh["bench"]["rows"]}
    assert b[1] == 30.0


def test_waivers_count_only_complete_moves_and_grade_pickups_by_points_that_counted():
    wv = R.waivers(LEAGUE, ROSTERS, USERS, WEEKS, TRANSACTIONS, PLAYERS)
    by = {r["roster_id"]: r for r in wv["rows"]}
    assert by[1]["claims"] == 1 and by[1]["faab_spent"] == 40 and by[1]["drops"] == 1
    assert by[2]["free_agent_adds"] == 1 and by[3]["claims"] == 0        # the failed claim is not a move
    assert wv["biggest_bid"]["player_name"] == "Rush Two" and wv["biggest_bid"]["bid"] == 40
    assert wv["pickups_basis"] == "starters"
    best = wv["best_pickups"][0]
    # w2 added by team 2 in week 2: started weeks 2 (95) and 3 (60), from the week of the add on
    assert best["player_name"] == "Wide Two" and best["starts_after"] == 2 and best["starter_points_after"] == 155.0
    # r2 added by team 1 in week 1: started week 1 (20), benched week 2 (30): the bench points are rostered, not counted
    r2 = wv["best_pickups"][1]
    assert r2["player_name"] == "Rush Two" and r2["starts_after"] == 1 and r2["starter_points_after"] == 20.0 and r2["rostered_points_after"] == 50.0
    # activity and return are two different things: one add each, the return is Bob's
    assert wv["most_active"]["adds"] == 1 and wv["best_return"]["team_name"] == "Bob" and wv["best_return"]["pickup_starter_points"] == 155.0
    # without who started, the return is not invented
    stripped = {w: [dict(m, starters=[]) for m in ms] for w, ms in WEEKS.items()}
    wv2 = R.waivers(LEAGUE, ROSTERS, USERS, stripped, TRANSACTIONS, PLAYERS)
    assert wv2["pickups_basis"] == "rostered" and wv2["best_pickups"][0]["starter_points_after"] is None and wv2["best_return"] is None


def test_starter_points_use_starters_when_present_and_rostered_otherwise():
    st = R.standings(LEAGUE, ROSTERS, USERS, WEEKS)
    pos = R.starter_points(LEAGUE, ROSTERS, USERS, WEEKS, PLAYERS, st)
    assert pos["available"] and pos["basis"] == "starters" and pos["unit"] == "points" and pos["metric"] == "starter_points_by_position"
    by = {r["roster_id"]: r for r in pos["rows"]}
    assert by[1]["WR"] == 50 + 80 + 110 and by[1]["RB"] == 40.0            # r2's benched 30 in week 2 does not count
    # the bars add up to the standings' points for: one window, the regular-season weeks with an opponent
    assert all(r["matches_points_for"] and r["total"] == r["points_for"] for r in pos["rows"])
    assert pos["leaders"]["QB"]["team_name"] == "Dunes"
    stripped = {w: [dict(m, starters=[]) for m in ms] for w, ms in WEEKS.items()}
    pos2 = R.starter_points(LEAGUE, ROSTERS, USERS, stripped, PLAYERS, st)
    assert pos2["basis"] == "rostered" and {r["roster_id"]: r for r in pos2["rows"]}[1]["RB"] == 70.0
    none = {w: [dict(m, starters=[], players_points={}) for m in ms] for w, ms in WEEKS.items()}
    assert R.starter_points(LEAGUE, ROSTERS, USERS, none, PLAYERS, st)["available"] is False


def test_mvp_shares_and_league_top():
    st = R.standings(LEAGUE, ROSTERS, USERS, WEEKS)
    mv = R.mvp(LEAGUE, ROSTERS, USERS, WEEKS, PLAYERS, st)
    assert mv["available"]
    top = mv["top"][0]        # q1 across three rosters: 30+20+99 + 10 + 130 = 289, most of it for the Dunes
    assert top["player_name"] == "Quin One" and top["league_points"] == 289.0 and top["team_name"] == "Dunes"
    assert [(b["team_name"], b["rostered_points"]) for b in top["by_roster"]] == [("Dunes", 229.0), ("Anvils", 40.0), ("Bob", 20.0)]
    assert mv["top"][1]["player_name"] == "Wide One" and mv["top"][1]["league_points"] == 50 + 40 + 80 + 110
    by = {r["roster_id"]: r for r in mv["rows"]}
    # numerator: his points as this team's starter; denominator: this team's points for over the same weeks
    p = by[2]["player"]
    assert p["player_name"] == "Wide Two" and p["starter_points"] == 215.0 and p["team_points_for"] == 235.0 and p["share"] == round(215 / 235, 4)
    # Wide One: 240 for the Anvils (share 240/320), 280 across the league: the two numbers are kept apart
    w1 = by[1]["player"]
    assert w1["starter_points"] == 240.0 and w1["league_points"] == 280.0 and w1["other_rosters"] == 1 and w1["share"] == 0.75


def test_rookie_drafts_graded_by_points_without_a_value_feed():
    chain = _chain()
    rd = R.rookie_drafts(chain, {"L1": WEEKS}, PLAYERS)       # no weeks for L0: 2025 is not counted; no value feed
    assert rd["available"] and rd["lens"] == "points" and rd["seasons_counted"] == [2026]
    assert rd["n_drafts"] == 2 and rd["n_graded"] == 2
    d26 = next(d for d in rd["drafts"] if d["season"] == 2026)
    rows = {r["pick_no"]: r for r in d26["rows"]}
    # points since 2026 draft (all 2026 weeks incl. playoffs): w2 215, t1 10, w1 480, r2 50 → ranks w1 1, w2 2, r2 3, t1 4
    assert rows[3]["points_since"] == 480.0 and rows[3]["points_rank"] == 1 and rows[3]["points_slots"] == 2
    assert rows[3]["rank"] == 1 and rows[3]["slots"] == 2 and rows[3]["value_rank"] is None
    assert rows[2]["rank"] == 4 and rows[2]["slots"] == -2 and rows[2]["hit"] is False
    assert rows[1]["hit"] is True and rows[3]["hit"] is True                 # two first-round slots → top two are hits
    assert d26["steals"][0]["player_name"] == "Wide One" and d26["busts"][0]["player_name"] == "Tight One"
    # the 2025 rookie draft is graded on 2026's points only (2025 weeks unknown), and says so
    d25 = next(d for d in rd["drafts"] if d["season"] == 2025)
    assert d25["available"] and d25["seasons_counted"] == [2026]
    r25 = {r["pick_no"]: r for r in d25["rows"]}
    assert r25[1]["points_since"] == 20 + 50 + 70 + 110.5 + 10 and r25[2]["points_since"] == 30 + 20 + 99 + 10 + 130
    # franchises (rosters): roster 1 picked r1 (2025 pick 1, 2nd of the class → −1) and w1 (2026, +2) → avg +0.5;
    # roster 3 picked q1 (2025 pick 2, 1st → +1) and r2 (2026 pick 4, 3rd → +1) → avg +1.0, the best drafter
    f = {x["roster_id"]: x for x in rd["franchises"]}
    assert f[1]["picks"] == 2 and f[1]["avg_slots"] == 0.5 and f[1]["avg_points_slots"] == 0.5 and f[1]["hits"] == 2 and f[1]["drafts"] == 2
    assert f[1]["avg_value_slots"] is None and f[1]["team_name"] == "Anvils" and f[1]["managers"] == [{"name": "Ann", "seasons": [2025, 2026]}]
    assert f[1]["value_per_pick"] is None and f[1]["rank_by_value_per_pick"] is None and f[1]["rank_by_hit_rate"] is not None
    assert rd["overall"] == "slots" and rd["slot_rates"] == [] and f[1]["avg_value_over_slot"] is None and f[1]["rank_by_value_over_slot"] is None
    assert all(x["rank"] == x["rank_by_slots"] for x in rd["franchises"])
    assert [x["roster_id"] for x in rd["franchises"]] == [3, 1, 2, 4]
    assert [x["grade"] for x in rd["franchises"]] == ["A", "B", "D", "F"]
    assert f[4]["avg_slots"] == -2.0 and f[4]["best_pick"]["player_name"] == "Tight One"
    assert rd["best_rookies"][0]["player_name"] == "Wide One"
    # the startup draft is not a rookie draft
    assert {d["draft_id"] for d in rd["drafts"]} == {"D26", "D25r"}


def _value_chain():
    chain = _chain()
    # roster 4 changed hands: Dee held it in 2025, Eve in 2026 (the pick stays with the franchise, both named)
    chain[0]["users"] = USERS[:3] + [{"user_id": "u5", "display_name": "Eve", "metadata": {"team_name": "Eagles"}}]
    chain[0]["rosters"] = [dict(r, owner_id="u5") if r["roster_id"] == 4 else r for r in ROSTERS]
    chain[0]["picks"]["D26"] = [dict(p, picked_by="u5") if p["roster_id"] == 4 else p for p in chain[0]["picks"]["D26"]]
    return chain


VALUES = {"w2": 1000.0, "t1": 6000.0, "w1": 100.0, "q1": 7000.0}             # r1, r2 are not on the value list: unpriced


def test_rookie_drafts_by_dynasty_value_leave_an_unpriced_pick_out_and_never_count_it_as_zero():
    chain = _value_chain()
    rd = R.rookie_drafts(chain, {"L1": WEEKS}, PLAYERS, value_of=lambda sid: VALUES.get(sid))
    assert rd["lens"] == "value" and rd["available"] and rd["metric_version"] == "rc1.2"
    d26 = next(d for d in rd["drafts"] if d["season"] == 2026)
    rows = {r["pick_no"]: r for r in d26["rows"]}
    # the priced picks of 2026, by value today: t1 6000 (pick 2, 2nd of the priced by pick → rank 1, +1),
    # w2 1000 (pick 1 → rank 2, −1), w1 100 (pick 3, 3rd of the priced → rank 3, 0). r2 (pick 4) is unpriced.
    assert rows[2]["dynasty_value"] == 6000 and rows[2]["value_rank"] == 1 and rows[2]["slots"] == 1 and rows[2]["hit"]
    assert rows[1]["slots"] == -1 and rows[1]["hit"] is True and rows[3]["hit"] is False
    assert [rows[n]["pick_order_priced"] for n in (1, 2, 3, 4)] == [1, 2, 3, None]
    u = rows[4]
    assert u["valued"] is False and u["priced"] is False and u["value_status"] == "unpriced" and u["dynasty_value"] is None
    assert u["value_rank"] is None and u["value_slots"] is None and u["slots"] is None and u["value_over_slot"] is None
    assert u["hit"] is None                                                   # neither a hit nor a miss
    assert rows[1]["priced"] is True and rows[1]["value_status"] == "priced"
    assert rows[3]["points_slots"] == 2                                       # the points lens is still carried
    assert (d26["picks"], d26["priced_picks"], d26["unpriced_picks"], d26["coverage_words"]) == (4, 3, 1, "3 of 4 picks priced")
    assert d26["steals"][0]["player_name"] == "Tight One" and d26["busts"][0]["player_name"] == "Wide Two"
    assert rows[2]["franchise"] == "Eagles" and rows[2]["manager_name"] == "Eve" and rows[2]["team_name"] == "Eagles"
    # 2025: q1 is the only priced pick, so he is 1st of 1 by pick and by value; r1 is left out, not ranked below him
    d25 = next(d for d in rd["drafts"] if d["season"] == 2025)
    assert d25["available"] and d25["coverage_words"] == "1 of 2 picks priced"
    assert {r["pick_no"]: r["slots"] for r in d25["rows"]} == {1: None, 2: 0}
    # the going rate of a slot is the mean of the priced picks made there: round 1 = (7000 + 1000 + 6000) / 3, round 2 = 100 / 1
    assert rd["slot_rates"] == [{"bucket": "r1", "label": "round 1", "picks": 4, "priced": 3, "rate": 4667.0},
                                {"bucket": "r2", "label": "round 2", "picks": 2, "priced": 1, "rate": 100.0}]
    assert rows[2]["value_over_slot"] == 1333 and rows[1]["value_over_slot"] == -3667 and rows[3]["value_over_slot"] == 0
    cov = rd["coverage"]
    assert (cov["picks"], cov["priced_picks"], cov["unpriced_picks"]) == (6, 4, 2)
    assert cov["grade_min_priced"] == R.GRADE_MIN_PRICED == 3 and "at least 3 priced picks" in cov["threshold_words"]
    assert "never counted as 0" in cov["words"] and "4 of 6 picks are priced; the rest are unpriced, not 0." in rd["words"]
    f = {x["roster_id"]: x for x in rd["franchises"]}
    assert f[4]["team_name"] == "Eagles" and f[4]["managers"] == [{"name": "Eve", "seasons": [2026]}]   # roster 4 had no 2025 pick
    hi = {r["roster_id"]: r for r in R.history(chain)["all_time"]}
    assert hi[4]["team_name"] == "Eagles" and hi[4]["seasons"] == 2 and hi[4]["managers"] == [{"name": "Dee", "seasons": [2025]}, {"name": "Eve", "seasons": [2026]}]
    # every value measure is over the priced picks: roster 3 drafted q1 (7000) and the unpriced r2 → 7000 per priced
    # pick, not 3500; roster 1 drafted the unpriced r1 and w1 (100) → 100 per priced pick, one judged pick, no hit
    assert (f[3]["picks"], f[3]["priced_picks"], f[3]["unpriced_picks"], f[3]["coverage"]) == (2, 1, 1, 0.5)
    assert f[3]["value_per_pick"] == 7000 and f[3]["avg_value_over_slot"] == 2333 and f[3]["hit_rate"] == 1.0
    assert f[1]["value_per_pick"] == 100 and f[1]["hits"] == 0 and f[1]["hit_rate"] == 0.0 and f[1]["avg_pick"] == 2.0
    assert f[4]["avg_slots"] == 1.0 and f[4]["avg_value_slots"] == 1.0 and f[4]["dynasty_value"] == 6000 and f[4]["valued"] == 1
    assert f[1]["avg_points_slots"] == 0.5                                    # points −1 and +2, both picks have points
    # nobody here has three priced picks, so nobody is graded or ranked, and the screen says why
    assert all(x["grade_status"] == "withheld" and x["grade"] is None and x["rank"] is None for x in rd["franchises"])
    assert all(x["rank_by_value_over_slot"] is None and x["rank_by_hit_rate"] is None for x in rd["franchises"])
    assert f[3]["grade_words"] == "not graded: 1 of 2 picks priced, too few to mean anything"
    assert "No franchise is graded" in rd["words"] and "Best overall" not in rd["words"]
    assert rd["best_rookies"][0]["player_name"] == "Quin One" and rd["best_rookies"][1]["player_name"] == "Tight One"
    assert all(r["valued"] for r in rd["best_rookies"]) and "Best rookie drafted: Quin One (2025, pick 2)." in rd["words"]
    by_class = {c["season"]: c for c in f[1]["by_class"]}
    assert by_class[2025]["priced_picks"] == 0 and by_class[2025]["hit_rate"] is None      # no priced pick: no rate, not 0%


def test_rookie_grades_are_partial_under_two_thirds_priced_and_ranked_among_the_graded_only(monkeypatch):
    monkeypatch.setattr(R, "GRADE_MIN_PRICED", 1)                             # the tiny league: let one priced pick be graded
    rd = R.rookie_drafts(_value_chain(), {"L1": WEEKS}, PLAYERS, value_of=lambda sid: VALUES.get(sid))
    assert rd["overall"] == "value_over_slot"
    assert [(x["roster_id"], x["avg_value_over_slot"], x["rank_by_value_over_slot"], x["grade_status"], x["grade"]) for x in rd["franchises"]] == [
        (3, 2333.0, 1, "partial", "A"), (4, 1333.0, 2, "full", "B"), (1, 0.0, 3, "partial", "D"), (2, -3667.0, 4, "full", "F")]
    f = {x["roster_id"]: x for x in rd["franchises"]}
    assert f[3]["grade_words"] == "partial: 1 of 2 picks priced; the unpriced picks are left out, not counted as 0" and f[4]["grade_words"] is None
    assert f[3]["rank_by_value_per_pick"] == 1 and f[4]["rank_by_value_per_pick"] == 2 and f[4]["rank_by_slots"] == 1
    assert rd["words"].startswith("2 rookie drafts, graded by what each pick is worth today. Best overall: Cyclones (+2,333 of value over the slot per pick). "
                                  "Best value per pick: Cyclones (7,000). Best hit rate: Eagles (100%). Best against the slot: Eagles (+1.0).")
    # a franchise under a third priced is withheld whatever the count
    monkeypatch.setattr(R, "GRADE_MIN_COVERAGE", 0.6)
    rd = R.rookie_drafts(_value_chain(), {"L1": WEEKS}, PLAYERS, value_of=lambda sid: VALUES.get(sid))
    assert [(x["roster_id"], x["grade_status"], x["grade"], x["rank"]) for x in rd["franchises"]] == [
        (4, "full", "A", 1), (2, "full", "F", 2), (3, "withheld", None, None), (1, "withheld", None, None)]


def test_rookie_drafts_without_points_or_values_say_so():
    chain = _chain()
    none = {w: [dict(m, players_points={}) for m in ms] for w, ms in WEEKS.items()}
    rd = R.rookie_drafts(chain, {"L1": none}, PLAYERS)
    assert rd["available"] is False and rd["reason"] == "no_points" and rd["n_drafts"] == 2 and rd["n_graded"] == 0
    assert R.rookie_drafts([], {}, PLAYERS)["available"] is False
    # with a value feed the drafts grade even without points
    rd2 = R.rookie_drafts(chain, {"L1": none}, PLAYERS, value_of=lambda sid: 1.0)
    assert rd2["available"] and rd2["n_graded"] == 2 and all(r["points_since"] is None for d in rd2["drafts"] for r in d["rows"])


def test_trades_read_each_side_apart_and_name_no_winner_while_open():
    tr = R.trades(LEAGUE, ROSTERS, USERS, WEEKS, TRANSACTIONS, PLAYERS, value_of=lambda sid: {"w1": 5000.0}.get(sid))
    assert tr["n"] == 1 and tr["league_type"] == "dynasty" and tr["n_open"] == 1
    t = tr["rows"][0]
    sides = {s["roster_id"]: s for s in t["sides"]}
    # w1 to team 1 in week 1, from that week on: 50 + 80 + 110 + 200 = 440 as a starter; r1 to team 3: 50 + 70 + 110.5 + 10
    assert sides[1]["immediate"]["starter_points"] == 440.0 and sides[1]["immediate"]["starts"] == 4
    assert sides[3]["immediate"]["starter_points"] == 240.5
    assert t["points_leader_roster_id"] == 1
    # the market reading is its own: one priced player; the other side's player and pick are unpriced, never 0
    assert sides[1]["market"]["players_value"] == 5000 and sides[1]["market"]["complete"] is True
    assert sides[3]["market"]["players_value"] is None and sides[3]["market"]["unpriced"] == ["Rush One", "2027 1st (Anvils's)"]
    pick = sides[3]["picks"][0]
    assert (pick["season"], pick["round"], pick["original_roster_id"], pick["previous_owner_roster_id"], pick["owner_roster_id"]) == ("2027", 1, 1, 1, 3)
    assert pick["status"] == "unspent" and pick["priced"] is False and pick["market_estimate"] is None
    # the pick is read through the pick inventory: its key, its label by the originating team, its chain
    assert (pick["key"], pick["label"], pick["counted_as"], pick["resolution"]) == ("2027-1-1", "2027 1st (Anvils's)", "pick", None)
    assert [s["kind"] for s in pick["chain"]["steps"]] == ["origin", "trade", "unspent"] and pick["chain"]["history"] == "complete"
    assert pick["chain"]["steps"][-1]["holder_confirmed"] is False             # no traded-pick rows were handed over: as of the last trade read
    # an unspent pick and an unpriced player keep the deal open: no value leader, no overall winner
    assert t["complete"] is False and t["value_leader_roster_id"] is None and t["overall_winner_roster_id"] is None
    assert {u["kind"] for u in t["unresolved"]} == {"pick_unspent", "player_unpriced"}
    assert tr["replacement_impact"]["available"] is False


def test_history_across_the_chain_with_champion_from_next_season():
    hi = R.history(_chain())
    assert hi["available"] and hi["n_seasons"] == 2 and [s["season"] for s in hi["seasons"]] == [2025, 2026]
    s25 = hi["seasons"][0]
    assert s25["champion_known"] and s25["champion_roster_id"] == 3 and s25["champion_team_name"] == "Cyclones"
    assert hi["seasons"][1]["champion_known"] is False
    at = {r["roster_id"]: r for r in hi["all_time"]}
    assert at[3]["titles"] == 1 and at[3]["seasons"] == 2 and at[3]["wins"] == 2 + 2 and at[3]["team_name"] == "Cyclones"
    assert at[1]["points_for"] == 201.0 + 301.5 and at[1]["managers"] == [{"name": "Ann", "seasons": [2025, 2026]}]


def test_build_marks_the_viewer_and_carries_every_section():
    out = R.build(LEAGUE, ROSTERS, USERS, WEEKS, TRANSACTIONS, PLAYERS, _chain(), team=2)
    assert out["you"]["team_name"] == "Bob" and out["teams"] == 4 and out["weeks_scored"] == [1, 2, 3, 4]
    assert out["regular_season_done"] is True
    for k in ("standings", "chaos", "waivers", "starter_points", "mvp", "rookie_drafts", "trades", "shame", "history"):
        assert out[k]["available"], k
    assert "positions" not in out and out["league_type"] == "dynasty" and out["draft_returns"]["available"] is False
    titles = [s["title"] for s in out["superlatives"]]
    assert "Draft Guru" in titles and "Robbed" in titles and "Most Active" in titles and "Waiver Return" in titles
    # retired: an award for volume called a shark, and the award that repeated the highest points for
    assert "Waiver Shark" not in titles and "Positional War" not in titles
    assert all(s["rows"] and s["metric"] and s["unit"] for s in out["superlatives"])
