"""Lineup replay (MS-1): synthetic leagues only."""

from __future__ import annotations

import copy
import dataclasses

import pytest

from league_lab import replay as R

POS = {"q": "QB", "qb": "QB", "r": "RB", "rb": "RB", "r2": "RB", "w": "WR", "w2": "WR", "te": "TE"}


def pid(rid: int, tag: str) -> str:
    return f"t{rid}_{tag}"


def directory(rids=range(1, 7)) -> dict:
    out = {}
    for rid in rids:
        for tag, pos in POS.items():
            out[pid(rid, tag)] = {"position": pos, "fantasy_positions": [pos], "full_name": f"Player {rid}{tag}",
                                  "team": "AAA"}
    return out


def mm(rid, mid, starters, bench=(), custom=None, missing=(), reserve=None):
    """A Sleeper matchup: ``starters`` / ``bench`` = [(tag, pts)] (tag "0" = empty slot)."""
    st = [pid(rid, t) if t != "0" else "0" for t, _ in starters]
    sp = [p for _, p in starters]
    players = [s for s in st if s != "0"] + [pid(rid, t) for t, _ in bench]
    pp = {pid(rid, t): p for t, p in [*starters, *bench] if t != "0" and t not in missing}
    m = {"roster_id": rid, "matchup_id": mid, "points": round(sum(sp), 2), "custom_points": custom, "starters": st,
         "starters_points": sp, "players": players, "players_points": pp}
    if reserve:
        m["reserve"] = [pid(rid, t) for t in reserve]
    return m


def league(slots=("QB", "RB", "WR", "FLEX", "BN", "BN", "BN"), playoff_teams=2, median=0, divisions=0, pws=4):
    return {"league_id": "1", "season": "2026", "status": "post_season", "roster_positions": list(slots),
            "settings": {"playoff_week_start": pws, "last_scored_leg": pws - 1, "leg": pws, "playoff_teams": playoff_teams,
                         "league_average_match": median, "divisions": divisions}}


def rosters(n=4):
    return [{"roster_id": r, "owner_id": f"u{r}"} for r in range(1, n + 1)]


def users(n=4):
    return [{"user_id": f"u{r}", "display_name": f"Manager {r}", "metadata": {"team_name": f"Team {r}"}} for r in range(1, n + 1)]


def S(q, r, w, f):
    return [("q", q), ("r", r), ("w", w), ("w2", f)]


def base_weeks():
    """T1 loses w1 (50–60) and w2 (55–58), wins w3 (custom 85 over a starters' sum of 80).
    w1 bench: RB 25 (for the RB 10 → 65 W), QB 30 (for the QB 20 → 60 T). w2 bench: TE 20 (only fits FLEX)."""
    return {
        1: [mm(1, 1, S(20, 10, 10, 10), [("qb", 30), ("rb", 25), ("te", 1)]), mm(2, 1, S(15, 15, 15, 15)),
            mm(3, 2, S(20, 20, 15, 15)), mm(4, 2, S(10, 10, 10, 10))],
        2: [mm(1, 1, S(20, 15, 5, 15), [("qb", 5), ("rb", 3), ("te", 20)]), mm(3, 1, S(20, 13, 10, 15)),
            mm(2, 2, S(15, 10, 10, 10)), mm(4, 2, S(11, 11, 11, 11))],
        3: [mm(1, 1, S(20, 10, 30, 20), [("qb", 5), ("rb", 12), ("te", 2)], custom=85), mm(4, 1, S(-10, -5, -5, -10)),
            mm(2, 2, S(20, 10, 10, 10)), mm(3, 2, S(13, 13, 13, 13))],
        # a playoff week: never in the baseline
        4: [mm(1, 1, S(99, 99, 99, 99)), mm(2, 1, S(1, 1, 1, 1))],
    }


def make(weeks=None, lg=None, n=4):
    return R.baseline(lg or league(), rosters(n), users(n), weeks or base_weeks(), directory())


def line(bl, rid):
    return R._line(bl.row(rid))


def swap(week, rid, out, inn):
    return {"week": week, "out": pid(rid, out), "in": pid(rid, inn)}


# ------------------------------------------------------------------------------------------------ baseline
def test_baseline_table_and_adjustment():
    bl = make()
    assert list(bl.weeks) == [1, 2, 3]
    assert line(bl, 1) == {"wins": 1, "losses": 2, "ties": 0, "points_for": 190.0, "points_against": 88.0,
                           "standing": 3, "seed": None, "made_playoffs": False, "reason": None}
    assert line(bl, 3)["wins"] == 3 and line(bl, 3)["seed"] == 1
    assert line(bl, 2)["seed"] == 2
    assert line(bl, 4)["points_for"] == 54.0          # a negative week counts: 40 + 44 − 30
    tw = bl.team_weeks[(3, 1)]
    assert tw.adjusted and tw.adjustment == R.Decimal("5")
    assert not bl.team_weeks[(1, 1)].adjusted
    assert len(bl.revision) == 16


def test_summary_and_table_row():
    bl = make()
    s = R.summary(bl)
    assert s == {"revision": bl.revision, "weeks": [1, 2, 3], "through_week": 3, "tiebreak": "wins, then points for",
                 "assumptions": [], "coverage": s["coverage"]}
    assert s["coverage"]["weeks_with_lineups"] == 3 and s["coverage"]["weeks_missing"] == []
    row = R.table_row(bl, 1)
    assert row["team_name"] == "Team 1" and row["wins"] == 1 and row["made_playoffs"] is False
    assert R.table_row(bl, 42) is None


def test_missing_lineup_in_coverage():
    w = base_weeks()
    del w[2][0]["starters_points"]
    s = R.summary(make(w))
    assert s["coverage"]["weeks_missing"] == [2] and s["coverage"]["weeks_with_lineups"] == 2


def test_revision_moves_with_scores():
    w = base_weeks()
    w[2][0]["players_points"][pid(1, "te")] = 21
    assert make().revision == make().revision
    assert make(w).revision != make().revision


def test_unfinished_week_left_out():
    lg = league()
    lg["status"] = "in_season"
    lg["settings"].update(last_scored_leg=3, leg=3)
    assert list(make(lg=lg).weeks) == [1, 2]


def test_week_lineup_slots_and_bench():
    bl = make()
    wl = R.week_lineup(bl, 1, 2)
    assert wl["opponent"] == {"roster_id": 3, "team_name": "Team 3"} and wl["result"] == "L"
    assert [s["slot"] for s in wl["starters"]] == ["QB", "RB", "WR", "FLEX"]
    te = next(b for b in wl["bench"] if b["player_id"] == pid(1, "te"))
    assert te["eligible_slots"] == ["FLEX"] and te["points"] == 20.0 and te["slot"] is None
    assert R.week_lineup(bl, 1, 3)["adjusted"] is True
    assert R.week_lineup(bl, 1, 4) is None            # playoffs: not in the baseline
    assert len(R.weeks_json(bl, 1)) == 3


# ------------------------------------------------------------------------------------------------ swaps
def test_legal_swaps_flex_reseat():
    bl = make()
    swaps = R.legal_swaps(bl, 1, 2)["swaps"]
    te_for_wr = next(s for s in swaps if s["out_id"] == pid(1, "w") and s["in_id"] == pid(1, "te"))
    assert te_for_wr["in_slot"] == "FLEX"
    assert te_for_wr["reseat"] == [{"player_id": pid(1, "w2"), "from_slot": "FLEX", "to_slot": "WR"}]
    assert te_for_wr["delta"] == 15.0 and te_for_wr["availability"] == "assumed"
    # a TE can never replace the RB (the RB slot would have nobody): not offered
    assert not any(s["out_id"] == pid(1, "r") and s["in_id"] == pid(1, "te") for s in swaps)
    # the QB-for-QB swap keeps everyone else seated
    qb = next(s for s in swaps if s["out_id"] == pid(1, "q") and s["in_id"] == pid(1, "qb"))
    assert qb["in_slot"] == "QB" and qb["reseat"] == []


def test_superflex_alternative():
    lg = league(slots=("QB", "RB", "WR", "SUPER_FLEX", "BN", "BN"))
    weeks = {1: [mm(1, 1, [("q", 10), ("r", 10), ("w", 10), ("r2", 5)], [("qb", 30)]),
                 mm(2, 1, [("q", 20), ("r", 20), ("w", 20), ("r2", 20)])]}
    bl = make(weeks, lg, n=2)
    swaps = R.legal_swaps(bl, 1, 1)["swaps"]
    into_sf = next(s for s in swaps if s["out_id"] == pid(1, "r2"))
    assert into_sf["in_slot"] == "SUPER_FLEX" and into_sf["reseat"] == []
    for_rb = next(s for s in swaps if s["out_id"] == pid(1, "r"))
    assert for_rb["in_slot"] == "SUPER_FLEX"
    assert for_rb["reseat"] == [{"player_id": pid(1, "r2"), "from_slot": "SUPER_FLEX", "to_slot": "RB"}]
    assert not any(s["out_id"] == pid(1, "w") for s in swaps)     # nobody can cover WR
    with pytest.raises(R.ReplayError) as e:
        R.replay(bl, 1, [swap(1, 1, "w", "qb")])
    assert e.value.errors[0]["code"] == "unseatable"


def test_missing_points_skipped_and_named():
    w = base_weeks()
    w[1][0] = mm(1, 1, S(20, 10, 10, 10), [("qb", 30), ("rb", 25)], missing=("rb",))
    bl = make(w)
    res = R.legal_swaps(bl, 1, 1)
    assert not any(s["in_id"] == pid(1, "rb") for s in res["swaps"])
    assert [g["player_id"] for g in res["gaps"]] == [pid(1, "rb")]
    with pytest.raises(R.ReplayError) as e:
        R.replay(bl, 1, [swap(1, 1, "r", "rb")])
    assert e.value.errors[0]["code"] == "missing_points"


def test_reserve_excluded():
    w = base_weeks()
    w[1][0] = mm(1, 1, S(20, 10, 10, 10), [("qb", 30), ("rb", 25)], reserve=["rb"])
    bl = make(w)
    assert not any(s["in_id"] == pid(1, "rb") for s in R.legal_swaps(bl, 1, 1)["swaps"])
    with pytest.raises(R.ReplayError) as e:
        R.replay(bl, 1, [swap(1, 1, "r", "rb")])
    assert e.value.errors[0]["code"] == "reserve"


# ------------------------------------------------------------------------------------------------ replay
def test_empty_replay_is_baseline():
    bl = make()
    res = R.replay(bl, 1, [])
    assert res["changed_roster_ids"] == [] and res["actual"] == res["replay"]
    assert all(s["actual"] == s["replay"] and s["moved"] == 0 for s in res["standings"])
    assert all(not w["changed"] and w["actual"] == w["replay"] for w in res["weeks"])
    assert res["label"] == "Hindsight" and res["availability"] == "verified" and res["revision"] == bl.revision


def test_single_swap_flips_both_sides_and_table():
    bl = make()
    res = R.replay(bl, 1, [swap(1, 1, "r", "rb")])
    assert res["replay"]["wins"] == 2 and res["replay"]["points_for"] == 205.0
    assert res["replay"]["seed"] == 2 and res["replay"]["made_playoffs"] is True
    w1 = next(w for w in res["weeks"] if w["week"] == 1)
    assert w1["actual"]["result"] == "L" and w1["replay"] == {"points": 65.0, "opponent_points": 60.0, "result": "W",
                                                             "median_result": None}
    assert w1["changes"][0]["out"]["player_id"] == pid(1, "r") and w1["changes"][0]["in"]["slot"] == "RB"
    t2 = next(s for s in res["standings"] if s["roster_id"] == 2)
    assert (t2["actual"]["wins"], t2["replay"]["wins"]) == (2, 1)
    assert t2["replay"]["made_playoffs"] is False
    assert set(res["changed_roster_ids"]) == {1, 2}
    assert res["availability"] == "assumed" and R.AVAILABILITY_WORDS in res["assumptions"]
    assert res["summary"]["made_playoffs_changed"] is True


def test_pair_swap_recomputes_whole_table():
    bl = make()
    res = R.replay(bl, 1, [swap(1, 1, "r", "rb"), swap(2, 1, "w", "te")])
    assert (res["replay"]["wins"], res["replay"]["losses"]) == (3, 0)
    assert res["replay"]["standing"] == 1
    by = {s["roster_id"]: s for s in res["standings"]}
    assert by[3]["replay"]["wins"] == 2 and by[3]["actual"]["wins"] == 3        # week 2's opponent
    assert by[2]["replay"]["wins"] == 1                                         # week 1's opponent
    assert by[3]["replay"]["points_against"] == by[3]["actual"]["points_against"] + 15
    w2 = next(w for w in res["weeks"] if w["week"] == 2)
    assert w2["changes"][0]["reseat"] == [{"player_id": pid(1, "w2"), "name": "Player 1w2", "from_slot": "FLEX", "to_slot": "WR"}]
    assert res["summary"]["wins_gained"] == 2.0 and res["summary"]["points_gained"] == 30.0


def test_tie_game():
    bl = make()
    res = R.replay(bl, 1, [swap(1, 1, "q", "qb")])
    w1 = next(w for w in res["weeks"] if w["week"] == 1)
    assert w1["replay"]["result"] == "T" and w1["replay"]["points"] == 60.0
    assert res["replay"]["ties"] == 1 and res["summary"]["wins_gained"] == 0.5
    t2 = next(s for s in res["standings"] if s["roster_id"] == 2)
    assert (t2["replay"]["wins"], t2["replay"]["ties"]) == (1, 1)


def test_custom_points_adjustment_preserved():
    bl = make()
    res = R.replay(bl, 1, [swap(3, 1, "r", "rb")])
    w3 = next(w for w in res["weeks"] if w["week"] == 3)
    assert w3["actual"]["points"] == 85.0 and w3["replay"]["points"] == 87.0   # 85 + 12 − 10, not 82


def test_decimal_exact_scores():
    weeks = {1: [mm(1, 1, S(0.1, 0.2, 10, 10), [("rb", 0.3)]), mm(2, 1, S(0.1, 0.3, 10, 10))]}
    bl = make(weeks, n=2)
    res = R.replay(bl, 1, [swap(1, 1, "r", "rb")])
    assert res["weeks"][0]["replay"]["result"] == "T"          # 20.3 − 0.2 + 0.3 == 20.4 exactly


def test_negative_scores_kept():
    wl = R.week_lineup(make(), 4, 3)
    assert wl["points"] == -30.0 and wl["result"] == "L"


def test_byes():
    w = base_weeks()
    for wk in (1, 2, 3):
        w[wk].append(mm(5, None, S(50, 50, 50, 50), [("rb", 60)]))
    bl = make(w, n=5)
    assert line(bl, 5)["wins"] == 0 and line(bl, 5)["losses"] == 0 and line(bl, 5)["points_for"] == 0.0
    assert R.week_lineup(bl, 5, 1) is None
    assert R.weeks_json(bl, 5) == []
    assert R.legal_swaps(bl, 5, 1)["swaps"] == []
    with pytest.raises(R.ReplayError) as e:
        R.replay(bl, 5, [swap(1, 5, "r", "rb")])
    assert e.value.errors[0]["code"] == "week_not_in_baseline"
    assert line(bl, 1) == line(make(), 1)          # a bye changes nobody else's record


def test_median_game():
    bl = make(lg=league(median=1))
    # w1 scores 50, 60, 70, 40 → median 55: T1 loses both games that week
    assert R.week_lineup(bl, 1, 1)["median_result"] == "L"
    assert line(bl, 2)["wins"] == 2 + 1        # two head-to-head wins + the w1 median (w2 45 < 49.5, w3 50 < 51)
    res = R.replay(bl, 1, [swap(1, 1, "r", "rb")])
    w1 = next(w for w in res["weeks"] if w["week"] == 1)
    assert w1["replay"]["median_result"] == "W"           # 65 vs median 62.5
    t2 = next(s for s in res["standings"] if s["roster_id"] == 2)
    assert t2["actual"]["wins"] - t2["replay"]["wins"] == 2   # loses the game and the median (60 < 62.5)
    assert res["summary"]["wins_gained"] == 2.0


def test_tie_at_cut_never_broken_by_roster_id():
    weeks = {1: [mm(1, 1, S(25, 25, 25, 25)), mm(2, 1, S(10, 10, 10, 10)),
                 mm(3, 2, S(25, 25, 25, 25)), mm(4, 2, S(10, 10, 10, 10))]}
    bl = make(weeks, league(playoff_teams=1))
    for rid in (1, 3):
        assert line(bl, rid)["standing"] == 1 and line(bl, rid)["seed"] is None
        assert line(bl, rid)["made_playoffs"] is None and line(bl, rid)["reason"] == "tie_at_cut"
    both_in = make(weeks, league(playoff_teams=2))
    assert line(both_in, 1)["made_playoffs"] is True and line(both_in, 3)["made_playoffs"] is True


def test_divisions_assumption():
    bl = make(lg=league(divisions=2))
    assert any(R.TIEBREAK in a for a in bl.assumptions)
    assert make().assumptions == ()


# ------------------------------------------------------------------------------------------------ validation
@pytest.mark.parametrize("swaps, code", [
    ([swap(1, 1, "r", "rb"), swap(1, 1, "q", "qb")], "duplicate_week"),
    ([swap(1, 1, "rb", "qb")], "not_starter"),
    ([{"week": 1, "out": pid(1, "r"), "in": pid(2, "r")}], "not_on_roster"),
    ([swap(1, 1, "r", "w")], "already_starting"),
    ([swap(2, 1, "r", "te")], "unseatable"),
    ([swap(4, 1, "r", "rb")], "week_not_in_baseline"),
    ([swap(9, 1, "r", "rb")], "week_not_in_baseline"),
    ([{"week": 1, "out": pid(1, "r")}], "bad_swap"),
])
def test_validation_errors(swaps, code):
    with pytest.raises(R.ReplayError) as e:
        R.replay(make(), 1, swaps)
    assert code in [x["code"] for x in e.value.errors]
    assert all({"index", "code", "words"} <= set(x) for x in e.value.errors)


def test_too_many_and_unknown_roster():
    with pytest.raises(R.ReplayError) as e:
        R.replay(make(), 1, [swap(1, 1, "r", "rb")] * 9)
    assert e.value.errors[0]["code"] == "too_many"
    with pytest.raises(R.ReplayError) as e:
        R.replay(make(), 42, [])
    assert e.value.errors[0]["code"] == "unknown_roster"


def test_errors_carry_index():
    with pytest.raises(R.ReplayError) as e:
        R.replay(make(), 1, [swap(1, 1, "r", "rb"), swap(2, 1, "rb", "te")])
    assert [(x["index"], x["code"]) for x in e.value.errors] == [(1, "not_starter")]


# ------------------------------------------------------------------------------------------------ immutability
def test_baseline_immutable_after_replay_and_search():
    bl = make()

    def snap():
        return (copy.deepcopy(bl.to_json()),
                {k: (v.score, v.starters, dict(v.players_points)) for k, v in bl.team_weeks.items()})

    before = snap()
    R.replay(bl, 1, [swap(1, 1, "r", "rb"), swap(2, 1, "w", "te")])
    R.search(bl, 1)
    assert snap() == before
    with pytest.raises(dataclasses.FrozenInstanceError):
        bl.revision = "x"
    with pytest.raises(TypeError):
        bl.team_weeks[(1, 1)] = None
    with pytest.raises(TypeError):
        bl.team_weeks[(1, 1)].players_points["x"] = 1


# ------------------------------------------------------------------------------------------------ search
def test_search_ranking():
    bl = make()
    res = R.search(bl, 1)
    sols = res["solutions"]
    keys = [[(s["week"], s["out_id"], s["in_id"]) for s in x["swaps"]] for x in sols]
    assert keys[0] == [(1, pid(1, "r"), pid(1, "rb")), (2, pid(1, "w"), pid(1, "te"))]      # 2 wins
    # w1 flips: the bench RB for the RB, or for either WR (FLEX re-seat), +15 each; the QB for the QB, +10 → a tie.
    # w2 flips: the TE for the WR (+15, re-seat) or for the FLEX WR (+5): 6 singles + 4 × 2 pairs, all qualifying
    assert res["n_solutions"] == 14 and len(sols) == 14 and all(x["qualifies"] for x in sols)
    ranks = [(-x["wins_gained"], len(x["swaps"]), -x["points_gained"]) for x in sols]
    assert ranks == sorted(ranks)
    assert [x["wins_gained"] for x in sols][:7] == [2.0] * 6 + [1.5]
    singles = [k for k in keys if len(k) == 1]
    assert singles[:3] == [[(1, pid(1, "r"), pid(1, "rb"))], [(1, pid(1, "w"), pid(1, "rb"))],
                           [(1, pid(1, "w2"), pid(1, "rb"))]]      # equal points: ids decide, never the roster
    assert singles[3] == [(2, pid(1, "w"), pid(1, "te"))]          # same points, later week
    assert sols[-1]["swaps"] == [{"week": 1, "out_id": pid(1, "q"), "in_id": pid(1, "qb")}]   # ½ win, last
    assert sols[0]["availability"] == "assumed" and sols[0]["line"]["wins"] == 3
    assert "2 losses" in res["scope"] and res["words"] is None
    # the lead solution replays to the same line
    lead = R.replay(bl, 1, [{"week": s["week"], "out": s["out_id"], "in": s["in_id"]} for s in sols[0]["swaps"]])
    assert lead["replay"] == sols[0]["line"]


def test_search_singles_only_and_team_already_in():
    bl = make()
    assert all(len(x["swaps"]) == 1 for x in R.search(bl, 1, max_changes=1)["solutions"])
    res = R.search(bl, 2)                    # T2 made the playoffs: nothing "qualifies", flips still listed
    assert res["n_solutions"] == 0 and res["made_playoffs"] is True and res["words"] is None
    assert all(not x["qualifies"] for x in res["solutions"])


def test_search_nothing_found():
    weeks = {1: [mm(1, 1, S(10, 10, 10, 10), [("rb", 1)]), mm(2, 1, S(30, 30, 30, 30))]}
    res = R.search(make(weeks, league(playoff_teams=1), n=2), 1)
    assert res["solutions"] == [] and res["n_solutions"] == 0
    assert res["words"] == "No one- or two-week swap found"
