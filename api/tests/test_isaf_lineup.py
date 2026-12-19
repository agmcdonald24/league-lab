"""ISAF build review 2026-12-19 §1 — illegal lineup slot assignments in the My Week recommendation.

The regression fixture: Forever Unclean Dynasty (league 1321941740235550720), roster 12 "Shake & Bake", week 15. Slots
QB, RB, RB, WR, WR, TE, FLEX, SUPER_FLEX. The best lineup started Coleman and Gordon at RB, St. Brown and Washington at
WR, Sanders at FLEX; Gordon (questionable) and Harrison Wallace III (a WR on the bench) were a coin flip whose injury
tiebreak starts Wallace. The live table put Wallace in Gordon's RB2 slot (a WR at RB), and marked "In Sleeper now"
against paired moves rather than Sleeper's slots. Sleeper had Gordon and Coleman at RB, St. Brown and Bryant at WR,
Likely at FLEX. The legal placement of the same players: Coleman and Sanders at RB, Wallace at FLEX — three changes.

The frames are `cards.lineup_rows`' shape built by hand (the database is not needed); the both-paths tests run the
house (`myweek.my_week`) and on-demand (`ondemand.my_week`) answers with their data sources stubbed.
"""

from __future__ import annotations

import re
from types import SimpleNamespace

import pandas as pd
import pytest

from league_lab_api import myweek as M
from league_lab_api import ondemand as OD
from league_lab_api.applib import cards

from .conftest import DYNASTY, SCRUBS

SUN = pd.Timestamp("2026-12-20 18:00", tz="UTC")


def _row(role, slot, key, name, pos, value, *, report=None, locked=False, empty=False, bench_rank=None, slot_type=None):
    return {"role": role, "slot": slot, "slot_type": slot_type or (None if slot is None else slot.rstrip("0123456789")),
            "sleeper_player_id": key, "player_name": name, "position": pos, "value": value, "gsis_id": None,
            "is_empty_slot": empty, "locked_now": locked, "kicked_off": locked, "report_status": report, "chip": None,
            "reason": None, "kickoff_at": SUN, "bench_rank": bench_rank, "value_source": "model",
            "lineup_value": 120.0 if role == "starter" else None, "margin": 1.0 if role == "starter" else None}


def shake_and_bake() -> pd.DataFrame:
    return pd.DataFrame([
        _row("starter", "QB", "hurts", "Jalen Hurts", "QB", 22.0),
        _row("starter", "RB1", "coleman", "Jonah Coleman", "RB", 14.0),
        _row("starter", "RB2", "gordon", "Ollie Gordon II", "RB", 10.0, report="Questionable"),
        _row("starter", "WR1", "stbrown", "Amon-Ra St. Brown", "WR", 18.0),
        _row("starter", "WR2", "pwash", "Parker Washington", "WR", 10.2),
        _row("starter", "TE", "kraft", "Tucker Kraft", "TE", 9.0),
        _row("starter", "FLEX", "sanders", "Raheim Sanders", "RB", 10.4),
        _row("starter", "SUPER_FLEX", "nix", "Bo Nix", "QB", 18.0),
        _row("bench", None, "wallace", "Harrison Wallace III", "WR", 9.8, bench_rank=1),
        _row("bench", None, "bryant", "Pat Bryant", "WR", 8.0, bench_rank=2),
        _row("bench", None, "likely", "Isaiah Likely", "TE", 7.5, bench_rank=3),
    ])


SUBMITTED = {"hurts": "QB", "gordon": "RB", "coleman": "RB", "stbrown": "WR", "bryant": "WR", "kraft": "TE",
             "likely": "FLEX", "nix": "SUPER_FLEX"}
GORDON_FLIP = {"key": "gordon", "alt_key": "wallace", "margin": 0.2, "status": "close", "strength": "coin flip",
               "tiebreak": {"kind": "injury", "side": "alt", "pick": "Wallace"}, "action": None, "slot": "RB2"}


def _out(rows: pd.DataFrame, res: dict) -> dict:
    """The answer as both paths hand it to `finish`: the actions' fields and `lineup` / `lineup_full` (`myweek.lineup`'s
    rows without the database's headshots)."""
    st = [M._lineup_row(r) for _, r in rows[rows["role"] == "starter"].iterrows()]
    for x in st:
        x.update({"margin_vs": None, "margin_words": "over someone"})
    rest = rows[rows["role"] != "starter"].copy()
    rest["slot"] = [f"Bench {int(b)}" if pd.notna(b) else "Can't play" for b in rest["bench_rank"]]
    return {**res, "lineup": st, "lineup_full": st + [M._lineup_row(r) for _, r in rest.iterrows()],
            "lineup_value": 120.0, "platform_name": res.get("platform_name") or "Sleeper"}


def _run(rows, cards_out, current, league=DYNASTY) -> tuple[dict, dict]:
    res = M.build_actions(rows, [dict(c) for c in cards_out], current, league)
    rec = M.recommend(_out(rows, res), rows, current)
    return res, rec


ELIG = {"QB": {"QB"}, "RB": {"RB"}, "WR": {"WR"}, "TE": {"TE"}, "K": {"K"}, "DEF": {"DEF"}, "FLEX": {"RB", "WR", "TE"},
        "SUPER_FLEX": {"QB", "RB", "WR", "TE"}}
LABEL_CODE = {"Superflex": "SUPER_FLEX"}


def assert_legal(rec: dict, rows: pd.DataFrame) -> None:
    """Every displayed starter is eligible for his slot, nobody twice, every locked starter where he was."""
    pos = dict(zip(rows["sleeper_player_id"], rows["position"], strict=False))
    keys = [r["key"] for r in rec["rows"] if r.get("key")]
    assert len(keys) == len(set(keys)), keys
    for r in rec["rows"]:
        if not r.get("key"):
            continue
        code = LABEL_CODE.get(re.sub(r"\d+$", "", r["slot"]), re.sub(r"\d+$", "", r["slot"]))
        assert pos[r["key"]] in ELIG[code], (r["player_name"], r["slot"])
    for _, x in rows[rows["locked_now"] & (rows["role"] == "starter")].iterrows():
        row = next(r for r in rec["rows"] if r.get("key") == x["sleeper_player_id"])
        assert row["slot"] == cards.slot_label(x["slot"])
    bench = {r["key"] for r in rec["bench"] if r.get("key")}
    assert not bench & set(keys)


def _by_slot(rec: dict) -> dict[str, str]:
    return {r["slot"]: r["key"] for r in rec["rows"]}


def _n_moves(actions: list[dict]) -> int:
    n = 0
    for a in actions:
        m = re.match(r"Make (\d+) changes", a["action"])
        n += int(m.group(1)) if m else 1
    return n


# ------------------------------------------------------------------------------------------- the week 15 fixture
def test_week_15_shake_and_bake_is_placed_legally():
    rows = shake_and_bake()
    res, rec = _run(rows, [GORDON_FLIP], SUBMITTED)
    assert res["swaps"] == [{"in": "wallace", "in_name": "Wallace", "out": "gordon", "out_name": "Gordon",
                             "status": "Questionable"}]
    assert_legal(rec, rows)
    s = _by_slot(rec)
    assert {s["RB1"], s["RB2"]} == {"coleman", "sanders"}            # never Wallace (a WR) at RB
    assert {s["WR1"], s["WR2"]} == {"stbrown", "pwash"}
    assert s["FLEX"] == "wallace"
    assert [r["key"] for r in rec["bench"] if r["role"] == "bench"] == ["gordon", "bryant", "likely"]
    assert rec["total"] == pytest.approx(22 + 14 + 10.4 + 18 + 10.2 + 9 + 9.8 + 18)
    # the marks by Sleeper's own slots: Gordon was at RB (not FLEX), Bryant at WR, Likely at FLEX (not RB2)
    now = {r["key"]: r.get("now_words") for r in rec["rows"]}
    assert now["sanders"] == "In Sleeper now: Gordon"
    assert now["pwash"] == "In Sleeper now: Bryant"
    assert now["wallace"] == "In Sleeper now: Likely"
    assert all(now[k] is None for k in ("hurts", "coleman", "stbrown", "kraft", "nix"))
    assert rec["changes"] == 3 and rec["words"] == "3 changes from your Sleeper lineup."
    # the actions say the same three changes, each at the slot the table shows
    acts = res["actions"]
    text = " ".join(a["action"] for a in acts)
    assert "Sanders at RB in place of Gordon" in text
    assert "Wallace at FLEX in place of Likely" in text
    assert "Washington at WR in place of Bryant" in text
    assert "Wallace at RB" not in text and "Sanders at FLEX" not in text
    assert _n_moves(acts) == rec["changes"] == 3
    # a margin that compared a starter with a bench that changed is not shown
    for r in rec["rows"]:
        if r["key"] in ("wallace", "sanders"):
            assert r["margin"] is None and r["margin_words"] == ""


def test_the_same_lineup_submitted_is_no_change():
    rows = shake_and_bake()
    done = {"hurts": "QB", "sanders": "RB", "coleman": "RB", "stbrown": "WR", "pwash": "WR", "kraft": "TE",
            "wallace": "FLEX", "nix": "SUPER_FLEX"}
    res, rec = _run(rows, [GORDON_FLIP], done)
    assert_legal(rec, rows)
    assert rec["changes"] == 0 and rec["words"] == "Matches your Sleeper lineup."
    assert not any(r.get("now_words") for r in rec["rows"])
    assert not [a for a in res["actions"] if a["kind"] == "change"]


def test_interchangeable_slots_are_not_changes():
    # Sleeper has Coleman in its first RB slot and Gordon in the second: the best lineup's RB1/RB2 the other way round
    rows = shake_and_bake()
    sub = {"hurts": "QB", "gordon": "RB", "coleman": "RB", "pwash": "WR", "stbrown": "WR", "kraft": "TE",
           "sanders": "FLEX", "nix": "SUPER_FLEX"}
    _, rec = _run(rows, [], sub)
    assert_legal(rec, rows)
    assert rec["changes"] == 0 and rec["words"] == "Matches your Sleeper lineup."


# ------------------------------------------------------------------------------------------- two FLEX slots
def scrubs_two_flex(*, lock_flex2: bool = False) -> pd.DataFrame:
    """League of Scrubs (1389709692405551104) roster 2's shape: QB, RB, RB, WR, WR, TE, FLEX, FLEX, K, DEF."""
    return pd.DataFrame([
        _row("starter", "QB", "q", "Josh Allen", "QB", 21.0),
        _row("starter", "RB1", "r1", "Kyren Williams", "RB", 13.1),
        _row("starter", "RB2", "r2", "Omarion Hampton", "RB", 9.3, report="Questionable"),
        _row("starter", "WR1", "w1", "Justin Jefferson", "WR", 12.7),
        _row("starter", "WR2", "w2", "Michael Wilson", "WR", 9.4),
        _row("starter", "TE", "t", "Trey McBride", "TE", 10.0),
        _row("starter", "FLEX1", "f1", "Bhayshul Tuten", "RB", 9.7),
        _row("starter", "FLEX2", "f2", "Parker Washington", "WR", 9.25, locked=lock_flex2),
        _row("starter", "K", "k", "Chase McLaughlin", "K", 8.0),
        _row("starter", "DEF", "d", "Denver Broncos", "DEF", 7.0),
        _row("bench", None, "b1", "Jalen Coker", "WR", 9.2, bench_rank=1),
        _row("bench", None, "b2", "Jacory Croskey-Merritt", "RB", 6.0, bench_rank=2),
    ])


SCRUBS_SUB = {"q": "QB", "r1": "RB", "r2": "RB", "w1": "WR", "w2": "WR", "t": "TE", "f2": "FLEX", "f1": "FLEX",
              "k": "K", "d": "DEF"}
HAMPTON_FLIP = {"key": "r2", "alt_key": "b1", "margin": 0.1, "status": "close", "strength": "coin flip",
                "tiebreak": {"kind": "injury", "side": "alt", "pick": "Coker"}, "action": None, "slot": "RB2"}


def test_two_flex_slots_a_receiver_for_a_running_back():
    rows = scrubs_two_flex()
    res, rec = _run(rows, [HAMPTON_FLIP], SCRUBS_SUB, league=SCRUBS)
    assert [s["in"] for s in res["swaps"]] == ["b1"]
    assert_legal(rec, rows)
    s = _by_slot(rec)
    assert {s["RB1"], s["RB2"]} == {"r1", "f1"}                       # Tuten slides from a FLEX to RB
    assert {s["FLEX1"], s["FLEX2"]} == {"b1", "f2"}                   # Coker takes the FLEX Tuten left
    assert rec["changes"] == 2                                        # RB: Tuten for Hampton; FLEX: Coker for Tuten
    now = {r["key"]: r.get("now_words") for r in rec["rows"]}
    assert now["f1"] == "In Sleeper now: Hampton" and now["b1"] == "In Sleeper now: Tuten"
    assert now["f2"] is None                                          # FLEX1 / FLEX2 are one pool
    acts = [a for a in res["actions"] if "b1" in [p["key"] for p in a["start"]]]
    print([(a["kind"], a["action"], a["slot_label"]) for a in res["actions"]])
    assert acts and acts[0]["slot_label"].startswith("FLEX")          # where the table starts him, never "RB2"


def test_a_locked_flex_stays_and_the_swap_still_fits_through_the_other():
    rows = scrubs_two_flex(lock_flex2=True)
    res, rec = _run(rows, [HAMPTON_FLIP], SCRUBS_SUB, league=SCRUBS)
    assert_legal(rec, rows)
    s = _by_slot(rec)
    assert s["FLEX2"] == "f2"                                         # locked: never moved
    assert {s["RB1"], s["RB2"]} == {"r1", "f1"} and s["FLEX1"] == "b1"


def test_a_locked_flex_that_blocks_the_only_chain_drops_the_swap():
    # one FLEX, held by a locked running back: a receiver can reach the RB slot only through it — no legal placement
    rows = pd.DataFrame([
        _row("starter", "RB", "r1", "Kyren Williams", "RB", 10.0, report="Questionable"),
        _row("starter", "WR", "w1", "Justin Jefferson", "WR", 12.7),
        _row("starter", "FLEX", "f1", "Bhayshul Tuten", "RB", 9.7, locked=True),
        _row("bench", None, "b1", "Jalen Coker", "WR", 9.9, bench_rank=1),
    ])
    card = {"key": "r1", "alt_key": "b1", "margin": 0.1, "status": "close", "strength": "coin flip",
            "tiebreak": {"kind": "injury", "side": "alt", "pick": "Coker"}, "action": None}
    cur = {"r1": "RB", "w1": "WR", "f1": "FLEX"}
    res, rec = _run(rows, [card], cur, league=SCRUBS)
    assert res["swaps"] == []                                          # suppressed, not placed illegally
    assert_legal(rec, rows)
    assert _by_slot(rec) == {"RB": "r1", "WR": "w1", "FLEX": "f1"}
    assert rec["changes"] == 0
    assert not any("Coker" in a["action"] and a["kind"] == "change" for a in res["actions"])


# ------------------------------------------------------------------------------------------- the edges
def test_duplicate_positions_and_one_player_never_twice():
    # two coin flips name the same bench receiver for two running backs: he starts once, the second swap is dropped
    rows = shake_and_bake()
    second = dict(GORDON_FLIP, key="coleman", slot="RB1")
    res, rec = _run(rows, [GORDON_FLIP, second], SUBMITTED)
    assert [s["out"] for s in res["swaps"]] == ["gordon"]
    assert_legal(rec, rows)
    assert [r["key"] for r in rec["rows"]].count("wallace") == 1
    # and the matching refuses a player twice outright
    slots = M.lineup_slots(rows)
    assert M.assign_lineup(slots, ["hurts", "hurts"], lambda k: "QB", fixed={}) is None


def test_missing_provider_slots_still_place_legally():
    # the house path's fallback: who starts, not where (every code "") — the marks pair as the actions do
    rows = shake_and_bake()
    res, rec = _run(rows, [GORDON_FLIP], {k: "" for k in SUBMITTED})
    assert_legal(rec, rows)
    s = _by_slot(rec)
    assert s["FLEX"] == "wallace" and {s["RB1"], s["RB2"]} == {"coleman", "sanders"}
    assert rec["changes"] == 3 and rec["words"] == "3 changes from your Sleeper lineup."
    marked = {r["key"] for r in rec["rows"] if r.get("now_words")}
    assert marked == {"wallace", "sanders", "pwash"}
    assert _n_moves(res["actions"]) == 3


def test_an_impossible_swap_is_dropped():
    # a receiver for the only quarterback (no superflex): no slot takes him — the suggestion is suppressed
    rows = pd.DataFrame([
        _row("starter", "QB", "q", "Josh Allen", "QB", 21.0, report="Questionable"),
        _row("starter", "WR", "w1", "Justin Jefferson", "WR", 12.7),
        _row("bench", None, "b1", "Jalen Coker", "WR", 20.9, bench_rank=1),
    ])
    card = {"key": "q", "alt_key": "b1", "margin": 0.1, "status": "close", "strength": "coin flip",
            "tiebreak": {"kind": "injury", "side": "alt", "pick": "Coker"}, "action": None}
    res, rec = _run(rows, [card], {"q": "QB", "w1": "WR"}, league=SCRUBS)
    assert res["swaps"] == []
    assert_legal(rec, rows)
    assert _by_slot(rec) == {"QB": "q", "WR": "w1"} and rec["changes"] == 0
    assert not any("b1" in [p["key"] for p in a["start"]] for a in res["actions"])    # nobody tells you to start him


def test_no_submitted_lineup_no_marks_but_legal():
    rows = shake_and_bake()
    res, rec = _run(rows, [GORDON_FLIP], None)
    assert_legal(rec, rows)
    assert rec["changes"] is None and rec["words"] is None
    assert _by_slot(rec)["FLEX"] == "wallace"


def test_assign_lineup_keeps_locks_and_prefers_the_submitted_slot():
    slots = [("RB1", "RB", "a"), ("RB2", "RB", "b"), ("FLEX", "FLEX", "c")]
    pos = {"a": "RB", "b": "RB", "c": "RB", "w": "WR"}.get
    # c is submitted at RB, b at FLEX: they swap labels rather than imply two changes
    got = M.assign_lineup(slots, ["a", "b", "c"], pos, fixed={}, prefer_code={"a": "RB", "b": "FLEX", "c": "RB"},
                          prefer_label={"a": "RB1", "b": "RB2", "c": "FLEX"})
    assert got == {"a": "RB1", "c": "RB2", "b": "FLEX"}
    # a locked FLEX never moves: a receiver for an RB has nowhere to go
    assert M.assign_lineup(slots, ["a", "w", "c"], pos, fixed={"c": "FLEX"}) is None
    assert M.legal_lineup({"a": "RB1", "w": "RB2", "c": "FLEX"}, slots, pos, {}) is False


# ------------------------------------------------------------------------------------------- both API paths
def _stub_common(monkeypatch, rows):
    """What both answers read besides the rows: nothing from the database or the network."""
    empty = pd.DataFrame()
    monkeypatch.setattr(M, "query", lambda *a, **k: empty)
    monkeypatch.setattr(M, "cards_from_rows", lambda *a, **k: (None, [dict(GORDON_FLIP)]))
    monkeypatch.setattr(M, "what_changed", lambda *a, **k: {"lines": [], "empty": True})
    monkeypatch.setattr(M, "howto", lambda: None)
    from league_lab_api import league_gate as LG
    monkeypatch.setattr(LG, "blocks", lambda ids: {})
    monkeypatch.setattr(cards, "league_line", lambda *a, **k: "")
    monkeypatch.setattr(cards, "decision_week", lambda season: 15)


def _check_answer(d: dict, rows: pd.DataFrame) -> None:
    rec = d["recommended"]
    assert_legal(rec, rows)
    s = _by_slot(rec)
    assert {s["RB1"], s["RB2"]} == {"coleman", "sanders"} and s["FLEX"] == "wallace"
    assert rec["changes"] == 3 and rec["words"] == "3 changes from your Sleeper lineup."
    assert _n_moves(d["actions"] + d.get("more_actions", [])) == 3


def test_both_paths_house(monkeypatch):
    rows = shake_and_bake()
    _stub_common(monkeypatch, rows)
    monkeypatch.setattr(M, "league_row", lambda lid: pd.Series({"season": 2026, "league_name": "Forever Unclean Dynasty",
                                                                "scoring_label": "PPR"}))
    calls = {"n": 0}

    def fake_query(sql, params=None):
        calls["n"] += 1
        if "dim_league_member" in sql and "fct_league_matchup" not in sql:
            return pd.DataFrame([{"roster_id": 12, "team_name": "Shake & Bake", "manager_name": "x"}])
        return pd.DataFrame()
    monkeypatch.setattr(M, "query", fake_query)
    monkeypatch.setattr(M.availability, "roster_context", lambda *a, **k: SimpleNamespace(rows=rows, meta=None))
    monkeypatch.setattr(M, "opponent", lambda *a, **k: None)
    monkeypatch.setattr(M, "current_starters", lambda *a, **k: dict(SUBMITTED))
    monkeypatch.setattr(M, "win", lambda *a, **k: None)
    from league_lab_api import week_context
    monkeypatch.setattr(week_context, "load", lambda *a, **k: {"league_type": "dynasty"})   # MW-2: no database
    d = M.my_week(DYNASTY, 12)
    _check_answer(d, rows)


def test_both_paths_on_demand(monkeypatch):
    rows = shake_and_bake()
    _stub_common(monkeypatch, rows)
    from league_lab import anyleague as A

    class Client:
        def league(self, lid):
            return {"league_id": lid, "season": "2026", "name": "Forever Unclean Dynasty"}

        def rosters(self, lid):
            return [{"roster_id": 12, "owner_id": "u", "settings": {"wins": 9, "losses": 5}}]

        def users(self, lid):
            return [{"user_id": "u", "display_name": "x", "metadata": {"team_name": "Shake & Bake"}}]
    od = SimpleNamespace(timings_ms={}, reference_league=None, unmapped_players=[], scoring={}, kd_sources={},
                         mismatched_lines=[], sleeper_calls=0, board_source="test")
    monkeypatch.setattr(A, "check_id", lambda lid: lid)
    monkeypatch.setattr(A, "sleeper", lambda: Client())
    monkeypatch.setattr(OD.availability, "roster_context", lambda *a, **k: SimpleNamespace(rows=rows, meta=None, od=od))
    monkeypatch.setattr(OD, "opponent_safe", lambda *a, **k: (None, None))
    monkeypatch.setattr(OD, "current_starters", lambda *a, **k: dict(SUBMITTED))
    monkeypatch.setattr(OD, "cards_from_rows", lambda *a, **k: (None, [dict(GORDON_FLIP)]))
    monkeypatch.setattr(OD, "what_changed", lambda *a, **k: {"lines": [], "empty": True})
    monkeypatch.setattr(OD, "howto", lambda: None)
    monkeypatch.setattr(OD, "query", lambda *a, **k: pd.DataFrame())
    monkeypatch.setattr(OD, "win_on_demand", lambda *a, **k: None)
    monkeypatch.setattr(OD, "edit_link", lambda *a, **k: None)
    d = OD.my_week("999000111", 12)
    _check_answer(d, rows)


# ------------------------------------------------------------------------------------------- the Team page
def test_team_roster_defaults_to_the_submitted_lineup():
    from league_lab_api import decisions as D
    # our projected lineup starts Washington and Sanders; Sleeper had both on the bench (the review's Team finding)
    roster = [{"sleeper_id": k, "role": role} for k, role in (
        ("hurts", "starter"), ("coleman", "starter"), ("gordon", "starter"), ("stbrown", "starter"), ("pwash", "starter"),
        ("kraft", "starter"), ("sanders", "starter"), ("nix", "starter"), ("wallace", "bench"), ("bryant", "bench"),
        ("likely", "bench"))]
    sub = {"starters": dict(SUBMITTED), "order": list(SUBMITTED), "source": "provider",
           "fetched_at": "2026-12-20T16:05:00+00:00"}
    v = D.submitted_view(roster, sub, "Sleeper")
    assert v["known"] and v["default_view"] == "submitted" and v["fetched_at"] == "2026-12-20T16:05:00+00:00"
    assert v["words"] == "Your Sleeper lineup as submitted."
    by = {x["sleeper_id"]: x for x in roster}
    assert by["pwash"]["submitted"] is False and by["sanders"]["submitted"] is False      # never "starter" by projection
    assert by["bryant"]["submitted"] is True and by["bryant"]["submitted_slot"] == "WR"
    assert by["likely"]["submitted_slot"] == "FLEX" and by["likely"]["submitted_index"] == list(SUBMITTED).index("likely")
    assert v["n_differ"] == 2                                                              # Bryant and Likely
    # unknown: the recommended lineup, labelled as ours
    roster2 = [{"sleeper_id": "a", "role": "starter"}]
    v2 = D.submitted_view(roster2, None, "Sleeper")
    assert v2["known"] is False and v2["default_view"] == "recommended" and roster2[0]["submitted"] is None
    assert "recommended lineup" in v2["words"]
    # the nightly's copy: who starts, not where
    v3 = D.submitted_view([{"sleeper_id": "a", "role": "bench"}], {"starters": {"a": ""}, "source": "nightly",
                                                                   "fetched_at": None}, "Sleeper")
    assert v3["known"] and v3["fetched_at"] is None and "morning build" in v3["words"]


def test_the_submitted_lineup_is_read_with_its_time(monkeypatch):
    from league_lab import anyleague as A

    class Client:
        def league(self, lid):
            return {"roster_positions": ["QB", "RB", "FLEX", "BN", "BN"]}

        def rosters(self, lid):
            return [{"roster_id": 12, "starters": ["q", "0", "f"]}]          # an empty RB slot ("0") keeps the order
    monkeypatch.setattr(A, "sleeper", lambda: Client())
    monkeypatch.setattr(A, "check_id", lambda lid: lid)
    s = M.submitted_lineup(DYNASTY, 12, house=False)
    assert s["starters"] == {"q": "QB", "f": "FLEX"} and s["source"] == "provider" and s["fetched_at"]
    assert M.current_starters(DYNASTY, 12, house=False) == {"q": "QB", "f": "FLEX"}
