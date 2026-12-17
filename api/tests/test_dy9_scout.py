"""Manager scouting through the API (``GET /api/draft-intel``; league_lab.manager_scout) on SYNTHETIC leagues, one
set per format: the redraft Test League (…001, and its pre-draft 2027 season …071) and the Test Dynasty (…031, and
its pre-draft 2027 season …061 — tests/fixtures/make_dy9_fixtures.py; the traded-pick payloads were never seen live).

The profile's lead and its picks, manager and franchise scopes, the first round by opportunity, "between my picks"
(a confirmed order with traded and back-to-back picks; an unsettled order and the two scenarios; needs known in
dynasty and unknown in redraft before the draft), the manager comparison (``view=compare``), and the recordings the
web's fixture e2e replays."""

from __future__ import annotations

import json

import pytest
from league_lab import anyleague as A
from league_lab import dynasty_values as DV
from league_lab import player_ids as PI

from league_lab_api import draft_intel as DIA
from league_lab_api.settings import ROOT

from .conftest import SLEEPER_FIXTURES

ROUTE = "/api/draft-intel"
REDRAFT, REDRAFT_27 = "9000000000000000001", "9000000000000000071"
DYNASTY, DYNASTY_27 = "9000000000000000031", "9000000000000000061"
FF = SLEEPER_FIXTURES.with_name("ff")
WEB = ROOT / "web" / "fixtures"


@pytest.fixture(autouse=True)
def _fresh(monkeypatch):
    monkeypatch.setenv(PI.CSV_ENV, str(FF / "db_playerids.csv"))
    PI.reset()
    DV.reset()
    DIA.clear()
    yield
    PI.reset()
    DV.reset()
    DIA.clear()


def _get(client, league: str, team: int | None = None, **params) -> dict:
    r = client.get(ROUTE, params={"league": league, **({"team": team} if team is not None else {}), **params})
    assert r.status_code == 200, r.text
    return r.json()


def _record(name: str, body: dict) -> None:
    body = json.loads(json.dumps(body))
    if "on_demand" in body:
        body["on_demand"]["seconds"] = 0.0                # a recording does not change with the machine's speed
    (WEB / name).write_text(json.dumps(body, separators=(",", ":")) + "\n")


# ------------------------------------------------------------------------------------------------ the profile
def test_redraft_profile_leads_with_the_action_its_league_rate_and_the_picks(client):
    d = _get(client, REDRAFT, 3)
    by = {m["display_name"]: m for m in d["managers"]}
    h = by["Manager 2"]["headline"]
    assert h["words"] == "QB by Round 3 in 3 of 3 drafts" and h["league"]["words"] == "League: QB by Round 3 in 4 of 30 manager-drafts"
    assert by["Manager 2"]["archetype"] == {"key": "early_qb", "label": "QB by R3 · 3 of 3"}
    assert [e["season"] for e in h["evidence"]] == [2024, 2025, 2026]
    p = h["evidence"][0]["pick"]
    assert set(p) >= {"player_name", "pick_no", "draft_slot", "round", "season", "next_at_position"} and p["round"] <= 3
    assert len(p["next_at_position"]) == 3 and all(x["pick_no"] > p["pick_no"] for x in p["next_at_position"])
    # nobody is "Flexible": an observed action with its sample, or limited history
    labels = [m["archetype"]["label"] for m in d["managers"]]
    assert not any("lexible" in x for x in labels) and by["Manager 8"]["archetype"] == {"key": "mix", "label": "RB · 6 of 15 early"}
    assert by["Old Manager"]["archetype"] == {"key": "limited", "label": "Limited history"} and by["Old Manager"]["drafts"] == 1
    assert by["Manager 9"]["repeat_picks"][0]["seasons"] == [2024, 2025, 2026]          # redraft keeps repeat players
    assert d["early_rounds_words"] == "rounds 1–5" and d["missing"] == []


def test_dynasty_counts_the_first_round_by_opportunity(client):
    d = _get(client, DYNASTY, 1)
    by = {m["team_name"]: m for m in d["managers"]}
    aces, comets, eagles = by["Aces"]["opportunity"], by["Comets"]["opportunity"], by["Eagles"]["opportunity"]
    # Aces made Comets' 2025 first as well as their own: four firsts in three years; Comets had none that year
    assert (aces["picks_used"], aces["years_with_pick"], aces["years_without_pick"], aces["drafts_in_scope"]) == (4, 3, 0, 3)
    assert (comets["picks_used"], comets["years_with_pick"], comets["years_without_pick"]) == (2, 2, 1) and comets["seasons_without_pick"] == [2025]
    assert (eagles["picks_used"], eagles["years_without_pick"]) == (2, 1) and eagles["seasons_without_pick"] == [2026]
    assert comets["by_position"]["QB"]["words"].startswith("QB selected with ") and " of 2 firsts, in " in comets["by_position"]["QB"]["words"]
    assert sum(m["opportunity"]["picks_used"] for m in d["managers"]) == 18 == aces["league"]["picks_used"]      # 6 firsts × 3 drafts
    # repeat players are replaced by the firsts used, the positions and the verified pick moves
    assert all(m["repeat_picks"] is None for m in d["managers"]) and len(by["Aces"]["first_round"]) == 4
    assert sum(aces["positions"].values()) == 4
    moves = {(m["team_name"], x["direction"], x["season"], x["round"]): x for m in d["managers"] for x in m["pick_moves"]}
    assert set(moves) == {("Aces", "acquired", 2025, 1), ("Comets", "sent", 2025, 1), ("Badgers", "acquired", 2026, 1),
                          ("Eagles", "sent", 2026, 1), ("Falcons", "acquired", 2026, 2), ("Badgers", "sent", 2026, 2)}
    assert all(x["verified"] and x["status"] == "confirmed" for x in moves.values())
    assert moves[("Aces", "acquired", 2025, 1)]["original_team"] == "Comets"
    assert "Flexible" not in json.dumps(d)


def test_manager_and_franchise_scopes_and_tenure(client):
    for league, n in ((REDRAFT, 10), (DYNASTY, 6)):
        d = _get(client, league, 1)
        assert d["scopes"]["default"] == "manager" and d["scopes"]["records_default"] == "franchise"
        assert len(d["franchises"]) == n and all(f["scope"] == "franchise" and f["key"] == f"r:{f['roster_id']}" for f in d["franchises"])
        assert sum(f["picks"] for f in d["franchises"]) == sum(m["picks"] for m in d["managers"]) == d["included_picks"]
        assert [f["roster_id"] for f in d["franchises"] if f["you"]] == [1] and d["you"]["roster_id"] == 1
        assert all(m["tenure"]["dates"] is None and m["tenure"]["seasons"] for m in d["managers"])
    d = _get(client, REDRAFT, 10)
    f10 = next(f for f in d["franchises"] if f["roster_id"] == 10)
    # roster 10 changed hands after 2024: the franchise has both managers with their seasons; the manager only his own
    assert [(m["display_name"], m["seasons"], m["current"]) for m in f10["tenure"]["managers"]] == \
        [("Old Manager", [2024], False), ("Manager 10", [2025, 2026], True)]
    assert f10["drafts"] == 3 and d["you"]["drafts"] == 2 and d["you"]["seasons"] == [2025, 2026]
    assert d["you"]["tenure"]["words"] == "2025–2026 (2 seasons)" and f10["picks"] == d["you"]["picks"] + 15


# ------------------------------------------------------------------------------------------------ between my picks
def test_between_dynasty_confirmed_order_with_traded_and_back_to_back_picks(client):
    d = _get(client, DYNASTY_27, 1)
    assert d["included_drafts"] == 3 and d["events"] == 5 and "Not held yet: 2027 (3 rounds)." in d["scope_words"]
    b = d["between"]
    assert b["order"] == "confirmed" and b["scenario"] is None and b["draft"]["season"] == 2027 and b["draft"]["status"] == "pre_draft"
    assert [p["label"] for p in b["my_picks"]] == ["1.03", "1.04", "1.06", "2.03", "3.03"]
    assert [(p["traded"], p["original_team"]) for p in b["my_picks"]][:3] == [(False, None), (True, "Comets"), (True, "Dynamo")]
    g0, g1, g2, g3 = b["gaps"]
    assert g0["consecutive"] and g0["n"] == 0 and g0["words"] == "Back-to-back picks: nobody drafts between them."
    assert [(p["label"], p["owner"]["team_name"]) for p in g1["picks"]] == [("1.05", "Eagles")]
    # 2.02 is Falcons' pick, held by Eagles after two trades: listed under its holder, the original team named
    assert [(p["label"], p["owner"]["team_name"], p["traded"], p["original_team"], p["status"]) for p in g2["picks"]] == \
        [("2.01", "Badgers", False, None, "confirmed"), ("2.02", "Eagles", True, "Falcons", "confirmed")]
    assert g3["n"] == 5 and g3["managers"] == 5 and [p["owner"]["team_name"] for p in g3["picks"]].count("Eagles") == 1
    h = g2["picks"][0]["history"]
    assert h["rounds"] == [1, 3] and h["drafts"] == 3 and h["picks"] == 9 and h["seasons"] == [2024, 2025, 2026]
    assert b["needs_status"] == "known" and all(p["need"]["status"] == "known" for g in b["gaps"] for p in g["picks"])
    c = g3["competition"][0]
    assert c["of_managers"] == 5 and c["qualifying_drafts"] == 15 and c["words"].startswith(f"{c['managers']} of 5 intervening managers took a {c['position']} at comparable cost")
    assert b["evidence_words"].startswith("Counts, not probabilities") and b["default_gap"] == 0 and b["unread"] == []
    _record(f"draft-intel_{DYNASTY_27}.json", d)


def test_between_dynasty_in_season_is_unsettled_until_a_scenario(client):
    b = _get(client, DYNASTY, 1)["between"]
    assert b["order"] == "unsettled" and b["reason"] == "no_draft" and b["gaps"] == [] and b["draft"]["exists"] is False
    r1 = b["holdings"][0]["owners"][0]
    assert (r1["team_name"], r1["picks"], r1["from"], r1["you"]) == ("Aces", 3, ["Comets", "Dynamo"], True)      # two firsts in one trade
    sc = {s["key"]: s for s in b["scenarios"]}
    assert sc["last"]["available"] and (sc["slot"]["available"], sc["slot"]["reason"]) == (False, "traded_picks")
    assert _get(client, DYNASTY, 1, slot=2)["between"]["order"] == "unsettled"           # an unavailable scenario invents nothing
    sim = _get(client, DYNASTY, 1, order="last")
    s = sim["between"]
    assert s["order"] == "simulated" and s["scenario"]["kind"] == "last" and s["scenario"]["source_season"] == 2026
    assert all(p["status"] == "simulated" for g in s["gaps"] for p in g["picks"]) and len(s["my_picks"]) == 5
    assert s["gaps"][0]["consecutive"] and s["needs_status"] == "known"
    _record(f"draft-intel_{DYNASTY}_order-last.json", sim)


def test_between_redraft_confirmed_order_and_unknown_needs(client):
    d = _get(client, REDRAFT_27, 3)
    b = d["between"]
    assert b["order"] == "confirmed" and len(b["my_picks"]) == 15 and b["my_picks"][0]["label"] == "1.08"
    assert b["needs_status"] == "unknown" and b["needs_words"].startswith("Roster needs are unknown before a redraft draft")
    g = b["gaps"][0]
    assert [(p["label"], p["owner"]["roster_id"]) for p in g["picks"]] == [("1.09", 2), ("1.10", 1), ("2.10", 1), ("2.09", 2)]   # repeated managers, in order
    assert g["managers"] == 2 and all(p["need"]["status"] == "unknown" for p in g["picks"])
    assert g["picks"][0]["history"]["words"] == "6 picks in rounds 1–2 of 3 prior drafts"
    assert d["included_drafts"] == 3 and d["total_picks"] == 450
    _record(f"draft-intel_{REDRAFT_27}.json", d)


def test_between_redraft_in_season_offers_only_labelled_scenarios(client):
    b = _get(client, REDRAFT, 3)["between"]
    assert b["order"] == "unsettled" and b["gaps"] == [] and b["my_picks"] == [] and b["holdings"] == [] or len(b["holdings"]) == 15
    assert [s["available"] for s in b["scenarios"]] == [True, True] and b["scenarios"][1]["slots"] == list(range(1, 11))
    slot = _get(client, REDRAFT, 3, slot=4)
    s = slot["between"]
    assert s["order"] == "simulated" and s["scenario"]["kind"] == "slot" and s["my_picks"][0]["label"] == "1.04"
    assert s["gaps"][0]["unset"] == 12 and s["gaps"][0]["competition_basis"] == "all_other_managers" and s["gaps"][0]["competition"][0]["of_managers"] == 9
    assert s["needs_status"] == "unknown"
    last = _get(client, REDRAFT, 3, order="last")
    assert last["between"]["order"] == "simulated" and last["between"]["gaps"][0]["managers"] == 7
    assert _get(client, REDRAFT, 3, slot=99)["between"]["order"] == "unsettled"
    assert _get(client, REDRAFT)["between"]["available"] is False                     # no team picked
    _record(f"draft-intel_{REDRAFT}_slot-4.json", slot)
    _record(f"draft-intel_{REDRAFT}_order-last.json", last)


def test_the_scenario_and_the_team_are_per_request_and_the_chain_is_read_once(client):
    _get(client, REDRAFT, 3)
    calls = A.sleeper().calls
    for params in ({"slot": 4}, {"order": "last"}, {}):
        _get(client, REDRAFT, 2, **params)
    assert A.sleeper().calls - calls <= 3                 # the rosters for the team at most; never a second chain read


# ------------------------------------------------------------------------------------------------ the comparison
def test_compare_dynasty(client):
    c = _get(client, DYNASTY, 1, view="compare")
    assert c["available"] and c["view"] == "compare" and c["basis"] == "rookie" and c["you"]["team_name"] == "Aces"
    dr = c["draft_return"]
    assert dr["measure"] == "value_over_slot" and dr["seasons_counted"] == [2024, 2025, 2026] and dr["managers_ranked"] == 6
    assert sum(b["picks"] for b in dr["baseline"]) == 54
    m = {x["team_name"]: x for x in c["managers"]}
    assert sum(x["draft"]["picks"] for x in c["managers"]) == 54 and sorted(x["draft"]["rank"] for x in c["managers"]) == [1, 2, 3, 4, 5, 6]
    # activity: only the newest season's transactions are on file — the others are named, never counted as zero
    assert c["activity"]["seasons_counted"] == [2026]
    assert c["activity"]["seasons_unavailable"] == [{"season": 2024, "reason": "not_served"}, {"season": 2025, "reason": "not_served"}]
    assert list(m["Aces"]["activity"]) == ["2026"] and c["trades"]["n"] == 4
    assert sum(x["activity"]["2026"]["trades"] for x in c["managers"]) == 9          # three two-team trades and one of three teams
    # the deals themselves: the two firsts in one trade are two picks, named by the team each came from
    deal = next(d for p in m["Aces"]["partners"] for d in p["deals"] if sum(len(s["picks"]) for s in d["sides"]) == 2)
    aces = next(s for s in deal["sides"] if s["team"] == "Aces")
    assert sorted(x["key"] for x in aces["picks"]) == ["2027-1-3", "2027-1-4"] and deal["date"] and deal["season"] == 2026
    assert all("label" in x for x in aces["picks"])
    assert c["fits"]["available"] and c["fits"]["as_of"] and "estimates whether anyone would make the trade" in c["fits"]["words"]
    assert all(f["evidence"] and f["as_of"] == c["fits"]["as_of"] for x in c["managers"] for f in x["fits"])
    _record(f"draft-intel_{DYNASTY}_compare.json", c)


def test_compare_redraft(client):
    c = _get(client, REDRAFT, 3, view="compare")
    dr = c["draft_return"]
    assert dr["measure"] == "points_over_round" and dr["seasons_counted"] == [2026]
    assert dr["seasons_unavailable"] == [{"season": 2024, "reason": "no_points"}, {"season": 2025, "reason": "no_points"}]
    assert len(dr["baseline"]) == 15 and all(b["picks"] == 10 for b in dr["baseline"])
    by = {m["display_name"]: m for m in c["managers"]}
    assert by["Manager 3"]["you"] and by["Manager 3"]["draft"]["picks"] == 15 and by["Manager 3"]["draft"]["seasons"] == [2026]
    assert by["Old Manager"]["draft"]["available"] is False and by["Old Manager"]["in_league_now"] is False
    assert c["activity"]["seasons_counted"] == [2026] and c["trades"]["n"] == 1
    total = sum(m["activity"]["2026"]["total"] for m in c["managers"] if "2026" in m["activity"])
    assert total > 0 and by["Old Manager"]["activity"] == {}
    pair = [m for m in c["managers"] if m["partners"]]
    assert len(pair) == 2 and pair[0]["partners"][0]["recurring"] is False and pair[0]["partners"][0]["deals"][0]["sides"]
    _record(f"draft-intel_{REDRAFT}_compare.json", c)


def test_compare_is_cached_apart_and_keeps_the_viewer_per_request(client):
    a = _get(client, DYNASTY, 1, view="compare")
    calls = A.sleeper().calls
    b = _get(client, DYNASTY, 2, view="compare")
    assert A.sleeper().calls - calls <= 1 and a["you"]["team_name"] == "Aces" and b["you"]["team_name"] == "Badgers"
    assert client.get(ROUTE, params={"league": DYNASTY, "team": 99, "view": "compare"}).status_code == 404
    assert client.get(ROUTE, params={"league": "mfl:70587", "view": "compare"}).json()["reason"] == "provider"
