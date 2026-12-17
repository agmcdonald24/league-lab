"""The season recap by league format (the December 2026 audit's corrections; the rules in league_lab.recap), on the two
synthetic leagues of tests/fixtures/make_recap_fixtures.py — a redraft league and a dynasty league, each with a full
regular season of starters and player points. Every expectation here is worked out again from the fixture files, not
copied from the answer: the windows of the MVP share, the trades' open items, the pickups' return, the draft's
returns, the rookie grades by manager and by class.
"""

from __future__ import annotations

import json
from collections import defaultdict

import pytest

from league_lab_api import recap as RA
from league_lab_api.settings import ROOT

ROUTE = "/api/recap"
REDRAFT, DYNASTY = "9000000000000000101", "9000000000000000201"
TEST_LEAGUE, HOUSE_DYNASTY = "9000000000000000001", "1321941740235550720"
FX = ROOT / "api" / "tests" / "fixtures" / "sleeper"


@pytest.fixture(autouse=True)
def _no_kept_answer():
    RA.clear()
    yield
    RA.clear()


def _weeks(league: str) -> dict[int, list]:
    return {w: json.loads((FX / f"matchups_{league}_{w}.json").read_text()) for w in range(1, 15)}


def _picks(draft: str) -> list[dict]:
    return json.loads((FX / f"draft_picks_{draft}.json").read_text())


def _transactions(league: str) -> list[dict]:
    out = []
    for leg in range(1, 16):
        f = FX / f"transactions_{league}_{leg}.json"
        if f.exists():
            out += json.loads(f.read_text())
    return out


def _started(weeks: dict[int, list], roster: int, player: str, since: int = 1) -> tuple[int, float, float]:
    """(starts, starter points, bench points) of a player for a roster from ``since`` on, straight from the matchups."""
    starts, sp, bp = 0, 0.0, 0.0
    for w, ms in weeks.items():
        if w < since:
            continue
        for m in ms:
            if m["roster_id"] != roster or player not in m["players_points"]:
                continue
            if player in m["starters"]:
                starts, sp = starts + 1, sp + m["players_points"][player]
            else:
                bp += m["players_points"][player]
    return starts, round(sp, 2), round(bp, 2)


def _get(client, league: str, team: int | None = None) -> dict:
    r = client.get(ROUTE, params={"league": league, **({"team": team} if team else {})})
    assert r.status_code == 200, r.text
    return r.json()


# ------------------------------------------------------------------------------------------------ labels (both formats)
@pytest.mark.parametrize("league", [REDRAFT, DYNASTY])
def test_starter_points_are_called_starter_points_and_no_award_repeats_points_for(client, league):
    d = _get(client, league)
    assert "positions" not in d                                       # the old key is gone, not aliased
    sp = d["starter_points"]
    assert sp["available"] and sp["basis"] == "starters" and sp["unit"] == "points" and sp["metric"] == "starter_points_by_position"
    pf = {r["roster_id"]: r["points_for"] for r in d["standings"]["rows"]}
    for r in sp["rows"]:                                              # the starters' points ARE the team's points for: one number, one name
        assert r["total"] == pytest.approx(pf[r["roster_id"]], abs=0.02) and r["matches_points_for"] is True
    titles = [s["title"] for s in d["superlatives"]]
    assert "Positional War" not in titles and "Waiver Shark" not in titles and "Most Active" in titles
    assert sum(1 for s in d["superlatives"] if s["metric"].startswith("points for")) == 1          # the Juggernaut alone
    assert "war" not in json.dumps(d["superlatives"]).lower().replace("award", "").replace("ward ", "")
    for s in d["superlatives"]:                                       # every award shows what it was decided on
        assert s["key"] and s["unit"] and s["metric"] and s["rows"] and s["rows"][0]["roster_id"] == s["roster_id"]


# ------------------------------------------------------------------------------------------------ the MVP's share
@pytest.mark.parametrize("league", [REDRAFT, DYNASTY])
def test_the_mvp_share_is_starter_points_over_the_teams_points_for_in_the_same_weeks(client, league):
    d = _get(client, league)
    weeks = _weeks(league)
    mv = d["mvp"]
    assert mv["available"] and mv["basis"] == "starters"
    assert "starting lineup" in mv["numerator_words"] and "same weeks" in mv["denominator_words"]
    standings = {r["roster_id"]: r for r in d["standings"]["rows"]}
    for row in mv["rows"]:
        rid, p = row["roster_id"], row["player"]
        assert row["weeks"] == list(range(1, 15)) and standings[rid]["games"] == 14       # the window: the weeks the standings count
        starts, sp, bp = _started(weeks, rid, p["sleeper_player_id"])
        team_pf = round(sum(m["points"] for ms in weeks.values() for m in ms if m["roster_id"] == rid), 2)
        assert team_pf == pytest.approx(standings[rid]["points_for"], abs=0.01) == pytest.approx(p["team_points_for"], abs=0.01)
        assert (p["starts"], p["starter_points"], p["bench_points"]) == (starts, pytest.approx(sp, abs=0.01), pytest.approx(bp, abs=0.01))
        assert p["share"] == pytest.approx(sp / team_pf, abs=1e-4)
        assert p["rostered_points"] == pytest.approx(sp + bp, abs=0.02)
        # no other roster's starters outscored him for this team: he is the top STARTER, not the top rostered player
        best = max(_started(weeks, rid, s)[1] for m in weeks[1] if m["roster_id"] == rid for s in m["players_points"])
        assert sp >= best - 0.01


def test_a_benched_week_is_not_in_the_mvp_share(client):
    """Lock In's first-round back sat in week 6 and scored on the bench: those points are his, not the team's."""
    d = _get(client, REDRAFT, 10)
    star = next(p["player_id"] for p in _picks("9000000000000000102") if p["roster_id"] == 10 and p["round"] == 1)
    row = next(r for r in d["mvp"]["rows"] if r["roster_id"] == 10)
    p = row["player"]
    assert p["sleeper_player_id"] == star and p["starts"] == 13 and p["bench_weeks"] == 1 and p["bench_points"] > 0
    assert p["weeks_rostered"] == 14 and p["league_points"] == pytest.approx(p["rostered_points"], abs=0.01) and p["other_rosters"] == 0
    assert p["share"] == pytest.approx(p["starter_points"] / p["team_points_for"], abs=1e-4)
    # the audit's defect, reproduced on this fixture: every rostered point over every rostered point understates him
    w6 = next(m for m in _weeks(REDRAFT)[6] if m["roster_id"] == 10)
    assert star not in w6["starters"] and w6["players_points"][star] == pytest.approx(p["bench_points"], abs=0.01)
    all_rostered = sum(v for ms in _weeks(REDRAFT).values() for m in ms if m["roster_id"] == 10 for v in m["players_points"].values())
    old_share = p["rostered_points"] / all_rostered
    assert old_share < p["share"] - 0.02
    assert d["story"]["mvp"]["sleeper_player_id"] == star


def test_a_traded_player_is_split_by_the_roster_that_had_him(client):
    """The week-2 quarterback swap: his points are counted for each manager apart, and the league total is labelled."""
    d = _get(client, REDRAFT)
    t = next(x for x in d["trades"]["rows"] if x["week"] == 2)
    qb = t["sides"][0]["players"][0]["sleeper_player_id"]
    top = next((x for x in d["mvp"]["top"] if x["sleeper_player_id"] == qb), None)
    assert top is not None and len(top["by_roster"]) == 2
    assert top["league_points"] == pytest.approx(sum(x["rostered_points"] for x in top["by_roster"]), abs=0.02)
    assert "not the player's NFL season total" in d["mvp"]["top_words"]
    row = next(r for r in d["mvp"]["rows"] if (r["player"] or {}).get("sleeper_player_id") == qb)
    assert row["player"]["first_week"] == 2 and row["player"]["other_rosters"] == 1
    assert row["player"]["starter_points"] < top["league_points"]


def test_without_starters_the_share_is_not_said(client):
    d = _get(client, TEST_LEAGUE)                                     # player points in two weeks, no starters
    mv = d["mvp"]
    assert mv["available"] and mv["basis"] == "rostered" and "cannot be said" in mv["denominator_words"]
    for r in mv["rows"]:
        if r["player"]:
            assert r["player"]["share"] is None and r["player"]["starter_points"] is None and r["player"]["rostered_points"] > 0
    assert d["starter_points"]["basis"] == "rostered" and d["starter_points"]["metric"] == "rostered_points_by_position"
    assert d["waivers"]["pickups_basis"] == "rostered" and all(p["starter_points_after"] is None for p in d["waivers"]["pickups"])
    assert not any(s["key"] in ("waiver_return", "best_pickup") for s in d["superlatives"])       # no performance award without the lineup
    dr = d["draft_returns"]
    assert dr["available"] and dr["basis"] == "rostered" and dr["late_round_starters"] is None
    assert all(r["team_starter_points"] is None for r in dr["rows"]) and "not known" in dr["used_words"]


def test_without_player_points_the_house_dynasty_says_so(client):
    d = _get(client, HOUSE_DYNASTY)
    assert d["league_type"] == "dynasty" and d["starter_points"]["available"] is False and d["mvp"]["available"] is False
    assert d["waivers"]["pickups_basis"] == "none"
    for t in d["trades"]["rows"]:
        assert t["overall_winner_roster_id"] is None and t["points_leader_roster_id"] is None
        for s in t["sides"]:
            assert s["immediate"]["available"] is False and s["immediate"]["starter_points"] is None
            for pk in s["picks"]:                                     # what Sleeper's transaction carries, kept for the pick chains
                assert {"season", "round", "original_roster_id", "previous_owner_roster_id", "owner_roster_id", "status"} <= set(pk)


# ------------------------------------------------------------------------------------------------ redraft: trades, adds, the draft
def test_redraft_trades_are_read_on_points_and_carry_no_dynasty_price(client):
    d = _get(client, REDRAFT)
    tr = d["trades"]
    assert tr["league_type"] == "redraft" and tr["priced"] is False and tr["values_as_of"] is None and tr["n"] == 3
    assert "dynasty_value" not in json.dumps(tr) and tr["replacement_impact"]["available"] is False
    weeks = _weeks(REDRAFT)
    for t in tr["rows"]:
        for s in t["sides"]:
            assert s["market"] == {"available": False, "reason": "redraft", "words": s["market"]["words"]} and not s["picks"]
            for p in s["players"]:
                if t["week"] <= 14:
                    starts, sp, bp = _started(weeks, s["roster_id"], p["sleeper_player_id"], since=t["week"])
                    assert (p["starts_since"], p["starter_points_since"]) == (starts, pytest.approx(sp, abs=0.01))
                    assert p["rostered_points_since"] == pytest.approx(sp + bp, abs=0.02)
    w2, w9, w15 = (next(x for x in tr["rows"] if x["week"] == w) for w in (2, 9, 15))
    lead = max(w2["sides"], key=lambda s: s["immediate"]["starter_points"])
    assert w2["complete"] and w2["overall_winner_roster_id"] == lead["roster_id"] == w2["points_leader_roster_id"] and "through week 14" in w2["verdict_words"]
    # a piece that never started for its new team: a real zero in the lineup, his points on the bench apart
    sat = [p for s in w9["sides"] for p in s["players"] if p["starts_since"] == 0]
    assert len(sat) == 1 and sat[0]["starter_points_since"] == 0 and sat[0]["rostered_points_since"] > 0
    # a deal in the week not scored yet: nothing to compare, not 0–0
    assert w15["overall_winner_roster_id"] is None and w15["points_leader_roster_id"] is None
    assert all(s["immediate"] == {**s["immediate"], "available": False, "starter_points": None, "reason": "no_weeks_since"} for s in w15["sides"])
    assert "nothing to compare" in w15["verdict_words"]


def test_most_active_is_volume_and_the_waiver_awards_are_lineup_return(client):
    d = _get(client, REDRAFT, 2)
    wv, weeks = d["waivers"], _weeks(REDRAFT)
    adds = defaultdict(list)
    for t in _transactions(REDRAFT):
        if t["type"] in ("waiver", "free_agent"):
            for sid, rid in t["adds"].items():
                adds[rid].append((sid, t["leg"]))
    busiest = max(adds, key=lambda r: len(adds[r]))
    award = {s["key"]: s for s in d["superlatives"]}
    assert award["most_active"]["roster_id"] == busiest == 2 and award["most_active"]["unit"] == "adds" and "not return" in award["most_active"]["why"]
    ret = {rid: round(sum(_started(weeks, rid, sid, since=leg)[1] for sid, leg in rows), 2) for rid, rows in adds.items()}
    best = max(ret, key=lambda r: ret[r])
    assert award["waiver_return"]["roster_id"] == best != busiest and award["waiver_return"]["unit"] == "points"
    assert award["waiver_return"]["rows"][0]["value"] == pytest.approx(ret[best], abs=0.02)
    for row in wv["rows"]:
        assert row["adds"] == len(adds.get(row["roster_id"], [])) and row["pickup_starter_points"] == pytest.approx(ret.get(row["roster_id"], 0), abs=0.02)
    # the selected team's story: the adds, which of them started, and what those starts counted for
    st = d["story"]
    mine = adds[2]
    started = [(sid, _started(weeks, 2, sid, since=leg)) for sid, leg in mine]
    assert st["league_type"] == "redraft" and st["adds"]["adds"] == len(mine) == 33 and f"{len(mine)} adds" in st["words"]
    assert st["adds"]["pickups_started"] == sum(1 for _s, x in started if x[0]) and st["adds"]["pickup_starts"] == sum(x[0] for _s, x in started)
    assert st["adds"]["pickup_starter_points"] == pytest.approx(sum(x[1] for _s, x in started), abs=0.02)
    assert len(st["adds"]["rows"]) == len(mine) and st["adds"]["replacement_impact"]["available"] is False
    row = next(r for r in d["standings"]["rows"] if r["roster_id"] == 2)
    assert (st["finish"], st["wins"], st["all_play_wins"]) == (row["standing"], row["wins"], row["all_play_wins"])


def test_the_redraft_draft_in_hindsight_separates_production_from_what_the_team_used(client):
    d = _get(client, REDRAFT)
    assert d["rookie_drafts"]["available"] is False and d["rookie_drafts"]["applies"] is False and d["rookie_drafts"]["reason"] == "redraft"
    dr, weeks, picks = d["draft_returns"], _weeks(REDRAFT), _picks("9000000000000000102")
    assert dr["available"] and dr["applies"] and dr["picks"] == 140 and dr["rounds"] == 14 and dr["basis"] == "starters"
    assert dr["adp"]["available"] is False and "same round of this draft" in dr["baseline_words"]
    total = defaultdict(float)
    for ms in weeks.values():
        for m in ms:
            for sid, v in m["players_points"].items():
                total[sid] += v
    by_no = {r["pick_no"]: r for r in dr["rows"]}
    for p in picks:
        r = by_no[p["pick_no"]]
        starts, sp, _bp = _started(weeks, p["roster_id"], p["player_id"])
        assert r["player_points"] == pytest.approx(total[p["player_id"]], abs=0.02)
        assert (r["team_starts"], r["team_starter_points"]) == (starts, pytest.approx(sp, abs=0.02))
    for b in dr["by_round"]:
        rs = [r for r in dr["rows"] if r["round"] == b["round"]]
        assert b["picks"] == len(rs) == 10 and b["avg_player_points"] == pytest.approx(sum(r["player_points"] for r in rs) / 10, abs=0.02)
        assert all(r["round_sample"] == 10 and r["over_round"] == pytest.approx(r["player_points"] - b["avg_player_points"], abs=0.03) for r in rs)
    # the scripted stories: the round-11 steal who started every week; the first-round bust; the pick dropped in
    # week 3 who produced for someone else (production is his, the drafting team used almost none of it)
    steal = dr["steals"][0]
    assert (steal["round"], steal["roster_id"], steal["team_starts"]) == (11, 3, 14) and dr["late_round_starters"][0]["pick_no"] == steal["pick_no"]
    assert dr["disappointments"][0]["round"] == 1 and dr["disappointments"][0]["roster_id"] == 6
    dropped = next(r for r in dr["rows"] if r["roster_id"] == 1 and r["round"] == 9)
    assert dropped["player_points"] > 100 and dropped["team_starter_points"] < 30 and dropped["last_week_on_team"] <= 2
    assert all(r["position"] not in ("K", "DEF") for r in dr["late_round_starters"] + dr["steals"] + dr["disappointments"])
    assert all(r["round"] >= dr["late_round_from"] and r["team_starts"] >= dr["regular_starter_weeks"] for r in dr["late_round_starters"])
    assert [m["rank"] for m in dr["by_manager"]] == list(range(1, 11)) and dr["by_manager"][0]["roster_id"] == 3
    for m in dr["by_manager"]:
        rs = [r for r in dr["rows"] if r["roster_id"] == m["roster_id"]]
        assert m["picks"] == 14 and m["over_round"] == pytest.approx(sum(r["over_round"] for r in rs), abs=0.1)
        assert m["team_starter_points"] == pytest.approx(sum(r["team_starter_points"] for r in rs), abs=0.1)


# ------------------------------------------------------------------------------------------------ dynasty: trades, picks, the rookie drafts
def test_dynasty_trades_separate_the_return_the_market_the_picks_and_what_is_open(client):
    d = _get(client, DYNASTY, 12)
    tr = d["trades"]
    assert tr["league_type"] == "dynasty" and tr["priced"] and tr["n"] == 8
    assert tr["values_as_of"]["flavour"] == "sf" and tr["values_as_of"]["scrape_date"] and tr["values_as_of"]["name"] == "DynastyProcess"
    raw = {t["transaction_id"]: t for t in _transactions(DYNASTY) if t["type"] == "trade"}
    for t in tr["rows"]:
        src = raw[t["transaction_id"]]
        got = sorted((p["season"], p["round"], p["original_roster_id"], p["previous_owner_roster_id"], p["owner_roster_id"]) for s in t["sides"] for p in s["picks"])
        assert got == sorted((p["season"], p["round"], p["roster_id"], p["previous_owner_id"], p["owner_id"]) for p in src["draft_picks"])
        # the rule: nothing unresolved on either side, or no overall winner — and an open deal says what is open
        if t["unresolved"]:
            assert not t["complete"] and t["overall_winner_roster_id"] is None and t["verdict_words"].startswith("No overall winner")
        for s in t["sides"]:
            for pk in s["picks"]:
                assert pk["status"] == ("unspent" if int(pk["season"]) > 2026 else "exercised")
                assert (pk["resolution"] is not None) == (pk["status"] == "exercised")       # every 2026 pick here is linked to its selection
                assert pk["market_estimate"] is None or 0 < pk["market_estimate"]["low"] <= pk["market_estimate"]["high"]
                assert pk["priced"] == (pk["market_estimate"] is not None) and (pk["status"] == "unspent" or not pk["priced"])
            if not s["players"]:                                      # a side of picks alone has no points to its name: not known, never 0
                assert s["immediate"]["available"] is False and s["immediate"]["starter_points"] is None and s["immediate"]["reason"] == "no_players"
            assert "value" not in s                                   # no single number that adds picks and players
    two_firsts, pick_for_pick, both, _moved, unpriced, split, _twice, future_third = sorted(tr["rows"], key=lambda t: (t["week"], t["created"]))
    firsts = [p for s in two_firsts["sides"] for p in s["picks"] if p["season"] == "2026"]
    assert sorted(p["original_roster_id"] for p in firsts) == [7, 11] and len({p["original_team_name"] for p in firsts}) == 2
    assert all(p["status"] == "exercised" for p in firsts)
    assert not any(s["players"] for s in pick_for_pick["sides"]) and pick_for_pick["points_leader_roster_id"] is None
    assert pick_for_pick["value_leader_roster_id"] is None and len(pick_for_pick["unresolved"]) == 2
    assert both["complete"] and both["overall_winner_roster_id"] == both["points_leader_roster_id"] == both["value_leader_roster_id"] is not None
    assert any(u["kind"] == "player_unpriced" for u in unpriced["unresolved"]) and unpriced["overall_winner_roster_id"] is None
    assert split["complete"] and split["points_leader_roster_id"] != split["value_leader_roster_id"] and split["overall_winner_roster_id"] is None
    assert "Split" in split["verdict_words"]
    pick_side = next(s for s in future_third["sides"] if s["picks"])
    assert pick_side["picks"][0]["status"] == "unspent" and pick_side["immediate"]["starter_points"] is None
    assert future_third["points_leader_roster_id"] is None and future_third["overall_winner_roster_id"] is None
    assert pick_side["unspent_picks"] == pick_side["picks"] and tr["n_open"] == 6 and tr["n_complete"] == 2
    # the selected team's story: its share of the league's trades and the picks that moved
    st = d["story"]
    assert st["league_type"] == "dynasty" and (st["trades"]["involved"], st["trades"]["league"]) == (2, 8) and "in 2 of the league's 8 trades" in st["words"]
    assert sorted((p["season"], p["round"], p["original_roster_id"]) for p in st["trades"]["picks_acquired"]) == [("2026", 1, 7), ("2026", 1, 11), ("2027", 3, 9)]
    assert [(p["season"], p["round"], p["original_roster_id"], p["owner_roster_id"]) for p in st["trades"]["picks_sent"]] == [("2027", 3, 12, 8)]
    assert st["points_used"]["available"] and st["points_used"]["total"] == pytest.approx(st["points_for"], abs=0.02)
    assert d["draft_returns"]["available"] is False and d["draft_returns"]["applies"] is False


# ------------------------------------------------------------------------------------------------ dynasty: the pick chains
def _trades_by_week(d: dict) -> list[dict]:
    return sorted(d["trades"]["rows"], key=lambda t: (t["week"], t["created"]))


def _pick(t: dict, season: str, rnd: int, orig: int) -> dict:
    return next(p for s in t["sides"] for p in s["picks"] if (p["season"], p["round"], p["original_roster_id"]) == (season, rnd, orig))


def _kinds(pk: dict) -> list[str]:
    return [s["kind"] for s in pk["chain"]["steps"]]


def test_two_firsts_in_one_trade_are_two_picks_each_with_its_own_chain(client):
    d = _get(client, DYNASTY)
    t1 = _trades_by_week(d)[0]
    a, b = _pick(t1, "2026", 1, 11), _pick(t1, "2026", 1, 7)
    assert (a["key"], b["key"]) == ("2026-1-11", "2026-1-7") and a["label"] != b["label"]
    assert (a["label"], b["label"]) == ("2026 1st (Moon Love's)", "2026 1st (Chillen's)")            # labelled by the originating team
    assert a["resolution"]["sleeper_player_id"] != b["resolution"]["sleeper_player_id"]
    picks = {p["draft_slot"]: p for p in _picks("9000000000000000202") if p["round"] == 1}
    for pk, slot in ((a, 11), (b, 7)):                                                                 # the selection is the draft's own row
        assert (pk["resolution"]["sleeper_player_id"], pk["resolution"]["pick_no"], pk["resolution"]["roster_id"]) == (picks[slot]["player_id"], picks[slot]["pick_no"], 12)
        assert pk["chain"]["steps"][0] == {"kind": "origin", "roster_id": slot, "team_name": pk["original_team_name"], "words": pk["chain"]["steps"][0]["words"]}
        assert sum(1 for s in pk["chain"]["steps"] if s["kind"] == "trade" and s["this_trade"]) == 1
    # Moon Love's first reached Taco Corp in a 2025 trade that was read from the season before: the chain is whole
    assert a["chain"]["history"] == "complete" and _kinds(a)[:4] == ["origin", "trade", "trade", "selection"]
    old = a["chain"]["steps"][1]
    assert (old["season"], old["week"], old["from_roster_id"], old["to_roster_id"], old["this_trade"]) == (2025, 9, 11, 8, False) and "of 2025" in old["words"]
    assert [o["roster_id"] for o in a["chain"]["owners"]] == [11, 8, 12]
    assert d["on_demand"]["pick_chains"]["read"] and 2025 in d["on_demand"]["pick_chains"]["prior_transaction_seasons"]


def test_a_pick_with_unread_history_is_partial_and_nothing_is_filled_in(client):
    d = _get(client, DYNASTY)
    rows = _trades_by_week(d)
    chillen, griddy = _pick(rows[0], "2026", 1, 7), _pick(rows[-1], "2027", 3, 9)
    for pk, (orig, mid, holder) in ((chillen, (7, 8, 12)), (griddy, (9, 3, 12))):
        ch = pk["chain"]
        assert ch["history"] == "partial" and "partial" in ch["history_words"] and [o["roster_id"] for o in ch["owners"]] == [orig, mid, holder]
        gap = ch["steps"][1]
        assert gap["kind"] == "unread" and (gap["from_roster_id"], gap["to_roster_id"]) == (orig, mid) and "no transaction that was read" in gap["words"]
        assert "transaction_id" not in gap and ch["steps"][2]["kind"] == "trade" and ch["steps"][2]["this_trade"]
    assert sorted(d["trades"]["picks"]["partial"]) == ["2026-1-7", "2027-3-9"]
    # the search went back through the chain's earlier seasons, bounded, and says how far
    assert d["trades"]["picks"]["prior_seasons_read"] == [2024, 2025] and RA.PRIOR_TX_SEASONS == 3
    assert "not been checked against a live league" in d["trades"]["picks"]["source_words"]


def test_one_pick_traded_twice_is_one_pick_with_each_owner_in_order(client):
    d = _get(client, DYNASTY)
    rows = _trades_by_week(d)
    first, second = _pick(rows[1], "2027", 2, 1), _pick(rows[6], "2027", 2, 1)
    assert first["key"] == second["key"] == "2027-2-1" and (first["owner_roster_id"], second["owner_roster_id"]) == (8, 4)
    assert d["trades"]["picks"]["n"] == 7 and d["trades"]["picks"]["distinct"] == 6                    # seven moves of six picks
    for pk, this_week in ((first, 1), (second, 10)):
        ch = pk["chain"]
        assert ch["history"] == "complete" and [o["roster_id"] for o in ch["owners"]] == [1, 8, 4] and _kinds(pk) == ["origin", "trade", "trade", "unspent"]
        assert [(s["week"], s["from_roster_id"], s["to_roster_id"], s["this_trade"]) for s in ch["steps"][1:3]] == [(1, 1, 8, this_week == 1), (10, 8, 4, this_week == 10)]
        assert ch["steps"][-1]["roster_id"] == 4 and ch["holder_team_name"] == "Mason Jar" and ch["end"] == "unspent" and pk["counted_as"] == "pick"
    # Taco Corp no longer holds it: the chain says who does, the price is the pick's (a range: no slot yet)
    assert first["status"] == "unspent" and first["price"]["status"] == "range" and first["price"]["value"] is None
    assert first["slot"] is None and first["slot_status"] == "unresolved" and first["chain"]["steps"][-1]["slot_status"] == "unresolved"


def test_an_exercised_pick_links_to_the_player_and_his_lineup_contribution_for_the_team_that_selected_him(client):
    d = _get(client, DYNASTY)
    rows, weeks = _trades_by_week(d), _weeks(DYNASTY)
    pk = _pick(rows[0], "2026", 1, 11)
    sid = pk["resolution"]["sleeper_player_id"]
    starts, sp, bp = _started(weeks, 12, sid)
    c = pk["chain"]["contribution"]
    assert starts == 14 and c["available"] and (c["roster_id"], c["starts"], c["basis"], c["through_week"]) == (12, 14, "starters", 14)
    assert c["starter_points"] == pytest.approx(sp, abs=0.02) and c["bench_points"] == pytest.approx(bp, abs=0.02) and not c["moved_on"]
    assert [(p["roster_id"], p["via"], p["first_week"], p["last_week"], p["selecting_team"]) for p in pk["chain"]["periods"]] == [(12, "drafted", 1, 14, True)]
    # the same window as the MVP's numbers: the regular season's starter points for that roster
    mvp = next((r["player"] for r in d["mvp"]["rows"] if r["roster_id"] == 12 and r["player"]["sleeper_player_id"] == sid), None)
    assert mvp is None or mvp["starter_points"] == c["starter_points"]
    # the other first never started for the team: a real zero in the lineup, his points on the bench
    other = _pick(rows[0], "2026", 1, 7)["chain"]["contribution"]
    assert other["available"] and other["starts"] == 0 and other["starter_points"] == 0 and other["bench_points"] > 0
    # moved again: each period of ownership apart, the selecting team's contribution only its own weeks
    moved = _pick(rows[1], "2026", 1, 8)
    msid = moved["resolution"]["sleeper_player_id"]
    per = moved["chain"]["periods"]
    assert [(p["roster_id"], p["via"], p["first_week"], p["last_week"], p["selecting_team"]) for p in per] == [(1, "drafted", 1, 5, True), (3, "trade", 6, 14, False)]
    for p in per:
        st, pts, _b = _started({w: ms for w, ms in weeks.items() if p["first_week"] <= w <= p["last_week"]}, p["roster_id"], msid)
        assert (p["starts"], p["starter_points"]) == (st, pytest.approx(pts, abs=0.02)) and st > 0
    mc = moved["chain"]["contribution"]
    assert mc["moved_on"] and (mc["roster_id"], mc["starts"], mc["starter_points"]) == (1, per[0]["starts"], per[0]["starter_points"])
    assert [s["kind"] for s in moved["chain"]["steps"]] == ["origin", "trade", "selection", "ownership", "ownership"]


def test_an_exercised_pick_and_the_player_it_became_are_never_both_in_a_total(client):
    d = _get(client, DYNASTY)
    for t in d["trades"]["rows"]:
        for s in t["sides"]:
            traded = {p["sleeper_player_id"] for p in s["players"]}
            vals = [p["dynasty_value"] for p in s["players"] if p.get("priced")]
            assert s["market"]["players_value"] == (sum(vals) if vals else None)                         # the players traded, nobody else
            est = [p["market_estimate"] for p in s["picks"] if p["status"] == "unspent" and p["priced"]]
            assert s["market"]["pick_estimate_low"] == (sum(e["low"] for e in est) if est else None)     # unspent picks only
            pts = [p["starter_points_since"] for p in s["players"]]
            if s["immediate"]["starter_points"] is not None:
                assert s["immediate"]["starter_points"] == pytest.approx(sum(pts), abs=0.02)
            for pk in s["picks"]:
                if pk["status"] == "exercised":
                    assert pk["counted_as"] == "player" and pk["price"] is None and pk["market_estimate"] is None and not pk["priced"]
                    assert pk["resolution"]["sleeper_player_id"] not in traded and pk not in s["unspent_picks"]
                else:
                    assert pk["counted_as"] == "pick" and pk["resolution"] is None and pk["chain"]["selection"] is None and pk["chain"]["periods"] == []
            pr = s["picks_return"]
            assert pr["in_totals"] is False and pr["exercised"] == sum(1 for p in s["picks"] if p["status"] == "exercised")
        if any(p["status"] == "exercised" for s in t["sides"] for p in s["picks"]):                        # its return is apart: no winner on partial totals
            assert not t["complete"] and t["overall_winner_roster_id"] is None
    t1 = _trades_by_week(d)[0]
    side = next(s for s in t1["sides"] if s["roster_id"] == 12)
    cs = [p["chain"]["contribution"] for p in side["picks"]]
    assert side["picks_return"]["starter_points"] == pytest.approx(sum(c["starter_points"] for c in cs), abs=0.02) and side["picks_return"]["selected_by_this_side"] == 2


def test_the_pick_rules_without_sleepers_pick_records(client):
    """``recap.pick_context`` on this season's trades alone (no traded-pick rows, no earlier season): the statuses still
    come from the inventory, the holder of an unspent pick is only as of the last trade read, and a pick whose first
    hop is in an unread season is partial."""
    from league_lab import recap as RC

    from league_lab_api import decisions as D
    from league_lab_api.draft_intel import rookie_season_lookup
    lg, rosters, _users = D._sleeper_league(DYNASTY)
    chain = D._od(RC.DI.fetch_chain, RA.A.sleeper(), DYNASTY)
    ctx = RC.pick_context(lg, rosters, chain, _transactions(DYNASTY), rookie_season_of=rookie_season_lookup())
    assert not ctx["traded_picks_read"] and ctx["prior_seasons_read"] == [] and ctx["inventory"]["first_unspent_season"] == 2027
    assert sorted(ctx["partial"]) == ["2026-1-11", "2026-1-7", "2027-3-9"]                               # 2025's trade was not handed over
    assert ctx["chains"]["2027-2-1"]["owners"] == [1, 8, 4] and ctx["chains"]["2027-2-1"]["status"] == "unspent"
    assert ctx["chains"]["2026-1-8"]["status"] == "exercised" and ctx["chains"]["2026-1-8"]["selection"]["roster_id"] == 1
    # a redraft league: no pick in any trade, nothing read for chains
    assert _get(client, REDRAFT)["on_demand"]["pick_chains"] == {"read": False} and _get(client, REDRAFT)["trades"]["picks"]["n"] == 0


def test_rookie_grades_are_per_class_and_a_predecessors_picks_are_not_the_current_managers(client):
    d = _get(client, DYNASTY)
    rd = d["rookie_drafts"]
    assert rd["available"] and rd["applies"] and rd["n_graded"] == 2 and [c["season"] for c in rd["classes"]] == [2025, 2026]
    assert [c["class_age_years"] for c in rd["classes"]] == [1, 0] and all(c["hit_top_n"] == 12 for c in rd["classes"])
    assert "top N of his own class" in rd["hit_words"] and "predecessor" in rd["scope_words"]
    for dr in rd["drafts"]:                                           # a hit: top 12 of the class today, the class ranked against itself
        priced = [r for r in dr["rows"] if r["priced"]]
        assert sum(1 for r in dr["rows"] if r["hit"]) == dr["hit_top_n"] == 12 and all(r["hit"] == (r["rank"] <= 12) for r in priced)
        # a rookie the value list does not carry is unpriced: no rank, no value over the slot, neither a hit nor a miss
        unpriced = [r for r in dr["rows"] if not r["priced"]]
        assert unpriced and len(priced) + len(unpriced) == dr["picks"] == 48 and (dr["priced_picks"], dr["unpriced_picks"]) == (len(priced), len(unpriced))
        assert all(r["dynasty_value"] is None and r["value_rank"] is None and r["rank"] is None and r["slots"] is None
                   and r["value_over_slot"] is None and r["hit"] is None and r["value_status"] == "unpriced" for r in unpriced)
        assert sorted(r["value_rank"] for r in priced) == list(range(1, len(priced) + 1)) and dr["coverage_words"] == f"{len(priced)} of 48 picks priced"
    picks = {2025: _picks("9000000000000000212"), 2026: _picks("9000000000000000202")}
    for f in rd["franchises"]:
        rid = f["roster_id"]
        assert [c["season"] for c in f["by_class"]] == sorted({s for s, ps in picks.items() if any(p["roster_id"] == rid for p in ps)})
        for c in f["by_class"]:
            assert c["picks"] == sum(1 for p in picks[c["season"]] if p["roster_id"] == rid)
            assert c["hits"] == c["r1_hits"] + c["later_hits"] and c["picks"] == c["r1_picks"] + c["later_picks"]
        assert sum(c["hits"] for c in f["by_class"]) == f["hits"] and sum(m["picks"] for m in f["by_manager"]) == f["picks"]
        assert f["changed_hands"] == (rid == 12)
        mine = [r for dr in rd["drafts"] for r in dr["rows"] if r["roster_id"] == rid]
        n_priced = sum(1 for r in mine if r["priced"])
        assert (f["picks"], f["priced_picks"], f["unpriced_picks"]) == (len(mine), n_priced, len(mine) - n_priced)
        assert f["coverage_words"] == f"{n_priced} of {len(mine)} picks priced"
        assert f["grade_status"] == ("withheld" if n_priced < 3 or n_priced / len(mine) < 1 / 3 else "partial" if n_priced / len(mine) < 2 / 3 else "full")
        assert (f["grade"] is None) == (f["rank"] is None) == (f["grade_status"] == "withheld")
        if n_priced:                                                      # every value measure is over the priced picks only
            assert f["value_per_pick"] == round(sum(r["dynasty_value"] for r in mine if r["priced"]) / n_priced)
            assert f["hit_rate"] == round(f["hits"] / n_priced, 3)
    cov = rd["coverage"]
    assert cov["picks"] == 96 and cov["priced_picks"] + cov["unpriced_picks"] == 96 and rd["metric_version"] == "rc1.2"
    assert (cov["grade_min_priced"], round(cov["grade_min_coverage"], 3), round(cov["grade_full_coverage"], 3)) == (3, 0.333, 0.667)
    assert "counts as 0" not in json.dumps(rd) and "counted as 0, " not in rd["lens_words"]
    graded = [f for f in rd["franchises"] if f["grade_status"] != "withheld"]
    assert graded and [f["rank"] for f in graded] == list(range(1, len(graded) + 1)) and rd["franchises"][:len(graded)] == graded
    f12 = next(f for f in rd["franchises"] if f["roster_id"] == 12)
    old, new = f12["by_manager"]
    assert (old["name"], old["seasons"], old["current"], old["classes"]) == ("old", [2024, 2025], False, [2025])
    assert (new["name"], new["seasons"], new["current"], new["classes"]) == ("lee", [2026], True, [2026]) and f12["current_manager"] == new
    made = {u: [p for ps in picks.values() for p in ps if p["roster_id"] == 12 and p["picked_by"].endswith(u)] for u in ("13", "12")}
    assert (old["picks"], new["picks"]) == (len(made["13"]), len(made["12"])) == (4, 6)       # 2026: its own first and the two it traded for
    assert old["hits"] + new["hits"] == f12["hits"] and new["r1_picks"] == 3
    rows12 = [r for dr in rd["drafts"] for r in dr["rows"] if r["roster_id"] == 12]
    assert all(r["by_current_manager"] == (r["season"] == 2026) for r in rows12) and all(r["manager_name"] == ("lee" if r["season"] == 2026 else "old") for r in rows12)
    guru = next(s for s in d["superlatives"] if s["key"] == "draft_guru")
    assert guru["roster_id"] == rd["franchises"][0]["roster_id"] and guru["unit"] == "value"


def test_the_league_view_carries_nothing_personal(client):
    d = _get(client, DYNASTY)
    assert d["you"] is None and d["roster_id"] is None and d["story"] is None
    mine = _get(client, DYNASTY, 12)
    assert mine["you"]["roster_id"] == 12 and mine["story"]["roster_id"] == 12
    for k in ("standings", "trades", "waivers", "mvp", "rookie_drafts", "superlatives"):     # the league's sections do not move with the viewer
        assert mine[k] == d[k]


def test_record_e2e_answers(client):
    """The answers web/e2e replays for the Recap screen on the two format leagues (web/fixtures/recap_<league>.json;
    the selected team is in the file — the spec drops it for the league view, as the API does without ``team``)."""
    for league, team in ((REDRAFT, 2), (DYNASTY, 12)):
        d = _get(client, league, team)
        d["on_demand"]["seconds"] = 0.0
        (ROOT / "web" / "fixtures" / f"recap_{league}.json").write_text(json.dumps(d, separators=(",", ":")) + "\n")
