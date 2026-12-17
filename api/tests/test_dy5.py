"""DY-5 (Iteration 39): ``GET /api/rookies`` (league_lab_api/rookies.py) on the fixture excerpt of DynastyProcess's
FantasyPros consensus file (fixture mode, no database, no network): the class and stage, the consensus order,
ownership through Sleeper ids, the position filter, the viewer's team, a reference key, no file, the bucket, and the
recordings the web's fixture e2e replays."""

from __future__ import annotations

import json

import pytest
from league_lab import dynasty_values as DV
from league_lab import player_ids as PI
from league_lab import rookie_board as RB
from league_lab import sleeper_client as SC

from league_lab_api import ratelimit
from league_lab_api import rookies as RK
from league_lab_api.settings import ROOT

from .conftest import SLEEPER_FIXTURES

ROUTE = "/api/rookies"
TEST_LEAGUE = "9000000000000000001"
DYNASTY = "1321941740235550720"
SCRUBS = "1389709692405551104"
FF = SLEEPER_FIXTURES.with_name("ff")


@pytest.fixture(autouse=True)
def _fixture_tables(monkeypatch, tmp_path):
    monkeypatch.setenv(PI.CSV_ENV, str(FF / "db_playerids.csv"))
    monkeypatch.setenv(SC.CACHE_DIR_ENV, str(tmp_path / "cache"))       # the class archive is written there, per test
    PI.reset()
    RB.reset()
    DV.reset()
    RK.clear()
    yield
    PI.reset()
    RB.reset()
    DV.reset()
    RK.clear()


def test_the_bucket_is_research():
    assert ratelimit.bucket_for("GET", ROUTE, f"league={TEST_LEAGUE}") == "research"


def test_the_board_on_a_league(client):
    r = client.get(ROUTE, params={"league": TEST_LEAGUE})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["available"] is True and d["league_name"] == "Test League" and d["position"] == "ALL"
    assert d["class_year"] == 2026 and d["stage"] == "post_draft" and d["class_words"] == "the 2026 class"
    assert d["stage_words"].startswith("after the NFL draft")
    assert d["source"]["name"] == "DynastyProcess" and d["source"]["scrape_date"] == "2026-12-11"
    assert d["source"]["date_words"] == "11 Dec 2026" and "FantasyPros" in d["source"]["derived_from"]
    rows = d["rows"]
    assert d["total"] == d["n_rookies"] == len(rows) == 146 and [x["rank"] for x in rows] == list(range(1, 147))
    assert rows[0]["name"] == "Jeremiyah Love" and rows[0]["position"] == "RB" and rows[0]["team"] == "ARI"
    assert rows[0]["mapped"] is True and rows[0]["sleeper_id"] and rows[0]["best"] == 1 and rows[0]["worst"] == 1
    assert d["by_position"] == {"QB": 24, "RB": 35, "WR": 57, "TE": 30} and d["unmapped"] == 33
    assert d["ownership"] is True and isinstance(d["rostered"], int) and d["you"] is None
    owned = [x for x in rows if x["rostered_by_roster_id"] is not None]
    assert len(owned) == d["rostered"] and all(x["rostered_by_team"] for x in owned)
    assert all(x["rostered_by_roster_id"] is None for x in rows if not x["mapped"])    # no id: no owner, ever
    assert not any(x["yours"] for x in rows)


def test_the_position_filter(client):
    d = client.get(ROUTE, params={"league": TEST_LEAGUE, "position": "te"}).json()
    assert d["position"] == "TE" and d["total"] == 30 and all(x["position"] == "TE" for x in d["rows"])
    assert [x["pos_rank"] for x in d["rows"]] == list(range(1, 31))
    assert d["n_rookies"] == 146                                               # the class size does not filter
    assert client.get(ROUTE, params={"league": TEST_LEAGUE, "position": "nope"}).json()["position"] == "ALL"


def test_the_viewers_team(client):
    d = client.get(ROUTE, params={"league": DYNASTY, "team": 12}).json()
    assert d["you"]["roster_id"] == 12 and d["you"]["n"] == len(d["you"]["rookies"])
    assert all(x["yours"] and x["rostered_by_roster_id"] == 12 for x in d["you"]["rookies"])
    assert sum(1 for x in d["rows"] if x["yours"]) == d["you"]["n"]
    assert client.get(ROUTE, params={"league": DYNASTY, "team": 99}).json()["you"]["n"] == 0


def test_a_reference_key_answers_with_no_owners(client):
    d = client.get(ROUTE, params={"league": "ref:half.sf"}).json()
    assert d["available"] and d["ownership"] is False and d["rostered"] is None and d["total"] == 146
    assert all(x["rostered_by_roster_id"] is None for x in d["rows"])
    assert client.get(ROUTE, params={"league": "ref:half.sf", "team": 1}).status_code == 404


def test_unknown_league_is_404(client):
    assert client.get(ROUTE, params={"league": "123456789012345678"}).status_code == 404


def test_no_file_says_so(client, monkeypatch, tmp_path):
    monkeypatch.setenv(RB.CSV_ENV, str(tmp_path / "missing.csv"))
    RB.reset()
    d = client.get(ROUTE, params={"league": TEST_LEAGUE}).json()
    assert d["available"] is False and d["reason"] == "no_board" and d["words"] == RK.NO_BOARD_WORDS


# ---- the December 2026 audit, P0 (availability): one predicate, labelled on every row; the counts reconcile
def _by_label(rows: list[dict]) -> dict[str, int]:
    out = {k: 0 for k in RB.AVAILABILITY}
    for x in rows:
        out[x["availability"]] += 1
    return out


@pytest.mark.parametrize(("league", "team", "fmt"), [(SCRUBS, 2, "redraft"), (DYNASTY, 12, "dynasty"), (TEST_LEAGUE, 3, "redraft")])
def test_availability_is_one_predicate_and_the_counts_reconcile(client, league, team, fmt):
    d = client.get(ROUTE, params={"league": league, "team": team}).json()
    c, rows = d["counts"], d["rows"]
    assert d["ownership_league"] == {"league_id": league, "league_name": d["league_name"]}
    assert {x["availability"] for x in rows} <= set(RB.AVAILABILITY)
    # the summary and the filter are the same thing: the counts ARE the labels counted
    assert {k: c[k] for k in RB.AVAILABILITY} == _by_label(rows)
    assert c["free"] + c["rostered"] + c["identity_unresolved"] + c["data_unavailable"] == c["total"] == d["n_rookies"] == 146
    # free = a known Sleeper id on no roster; nobody without a Sleeper id is ever free
    for x in rows:
        if x["availability"] == "free":
            assert x["sleeper_id"] and x["rostered_by_roster_id"] is None and x["availability_words"] == "free agent"
        elif x["availability"] == "rostered":
            assert x["sleeper_id"] and x["rostered_by_roster_id"] is not None and x["rostered_by_team"]
        elif x["availability"] == "identity_unresolved":
            assert not x["sleeper_id"] and x["rostered_by_roster_id"] is None
            assert x["availability_reason"] in ("not_in_id_table", "no_sleeper_id") and "not checked" in x["availability_words"]
    # yours ⊂ rostered
    mine = [x for x in rows if x["yours"]]
    assert c["mine"] == d["you"]["n"] == len(mine) <= c["rostered"] and all(x["availability"] == "rostered" for x in mine)
    # the per-position counts reconcile to the class
    for k in (*RB.AVAILABILITY, "total", "mine"):
        assert sum(p[k] for p in d["counts_by_position"].values()) == c[k]
    assert d["rostered"] == c["rostered"] and c["data_unavailable"] == 0


def test_the_audits_snapshot_shape_on_both_leagues(client):
    """The fixtures' own numbers (the audit's 104/63 free were the screen's, a day earlier, with the four rookies the id
    table knows without a Sleeper id still counted free): 33 not in the id table + 4 without a Sleeper id = 37 unresolved
    in both leagues — identity is the board's, not the league's."""
    los = client.get(ROUTE, params={"league": SCRUBS}).json()["counts"]
    dyn = client.get(ROUTE, params={"league": DYNASTY}).json()["counts"]
    assert los["identity_unresolved"] == dyn["identity_unresolved"] == 37
    assert (los["free"], los["rostered"]) == (103, 6) and (dyn["free"], dyn["rostered"]) == (61, 48)
    assert los["mine"] is None                                  # no team asked: nobody's "yours"
    rows = client.get(ROUTE, params={"league": DYNASTY}).json()["rows"]
    reasons = [x["availability_reason"] for x in rows if x["availability"] == "identity_unresolved"]
    assert reasons.count("not_in_id_table") == 33 and reasons.count("no_sleeper_id") == 4


def test_the_position_filter_keeps_the_class_counts_and_yours(client):
    whole = client.get(ROUTE, params={"league": DYNASTY, "team": 12}).json()
    te = client.get(ROUTE, params={"league": DYNASTY, "team": 12, "position": "TE"}).json()
    assert te["counts"] == whole["counts"] and te["you"] == whole["you"]
    assert _by_label(te["rows"]) == {k: te["counts_by_position"]["TE"][k] for k in RB.AVAILABILITY}


def test_unreadable_rosters_make_every_row_data_unavailable(client, monkeypatch):
    from league_lab import anyleague as A
    cl = A.sleeper()
    real = cl.rosters
    monkeypatch.setattr(type(cl), "rosters", lambda self, lid: [dict(r, players=None) for r in real(lid)])
    RK.clear()
    d = client.get(ROUTE, params={"league": SCRUBS, "team": 2}).json()
    c = d["counts"]
    assert c["data_unavailable"] == c["total"] == 146 and c["free"] == c["rostered"] == c["mine"] == 0
    assert d["ownership_readable"] is False and d["ownership_unreadable_words"] == RB.NO_ROSTERS_WORDS["rosters_empty"]
    assert d["rostered"] is None and all(x["availability_words"] == RB.NO_ROSTERS_WORDS["rosters_empty"] for x in d["rows"])


def test_a_reference_key_has_no_availability(client):
    d = client.get(ROUTE, params={"league": "ref:half.sf"}).json()
    assert d["counts"] is None and d["ownership_league"] is None and all(x["availability"] is None for x in d["rows"])


def test_the_pure_predicate():
    r = RB.Rookie("1", "A", "WR", None, 1.0, None, None, None, None, None, None)
    assert RB.availability(r, {"9": 1}) == ("identity_unresolved", "not_in_id_table")
    r.gsis_id, r.mapped = "00-1", True
    assert RB.availability(r, {"9": 1}) == ("identity_unresolved", "no_sleeper_id")
    r.sleeper_id = "9"
    assert RB.availability(r, {"9": 1}) == ("rostered", None) and RB.availability(r, {"8": 1}) == ("free", None)
    assert RB.availability(r, None) == ("data_unavailable", None)
    assert RB.owner_map([]) == (None, "no_rosters") and RB.owner_map([{"roster_id": 1, "players": None}]) == (None, "rosters_empty")
    assert RB.owner_map([{"roster_id": 2, "players": ["9"]}]) == ({"9": 2}, None)


# ---- the December 2026 audit, § 3: the class is explicit, the board is one common source, the league's own records
def test_the_class_is_explicit_and_survives_the_feed_rolling_over(client, monkeypatch, tmp_path):
    d = client.get(ROUTE, params={"league": DYNASTY}).json()
    assert d["class_year"] == 2026 and d["class_title"] == "2026 NFL rookies" and d["archived"] is False
    assert d["classes"] == {"requested": None, "on_feed": 2026, "feed_stage": "post_draft", "archived": [2026]}
    assert client.get(ROUTE, params={"league": DYNASTY, "class_year": 2026}).json()["rows"] == d["rows"]
    # a class the feed does not carry and nobody kept: said, never another class under its name
    e = client.get(ROUTE, params={"league": DYNASTY, "class_year": 2027}).json()
    assert e["available"] is False and e["reason"] == "class_not_available" and e["class_year"] == 2027
    assert "2026 class" in e["words"] and "2027 class" in e["words"] and e["classes"]["on_feed"] == 2026
    # the feed rolls over to the next class's pre-draft board (every team FA, a February scrape): the 2026 class asked
    # for by year is still the 2026 class, from the kept copy, with its own date
    rolled = tmp_path / "rolled.csv"
    lines = (FF / "fpecr_latest.csv").read_text().splitlines()
    head = lines[0].split(",")
    import csv as _csv
    import io
    rows = list(_csv.DictReader(io.StringIO("\n".join(lines))))
    for r in rows:
        if r["ecr_type"] == "drk":
            r["team"], r["scrape_date"], r["player"] = "FA", "2027-02-05", "Next " + r["player"]
    buf = io.StringIO()
    w = _csv.DictWriter(buf, fieldnames=head, lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    rolled.write_text(buf.getvalue())
    monkeypatch.setenv(RB.CSV_ENV, str(rolled))
    RB.reset()
    RK.clear()
    now = client.get(ROUTE, params={"league": DYNASTY}).json()
    assert now["class_year"] == 2027 and now["stage"] == "pre_draft" and now["class_title"].startswith("2027 college prospects")
    assert now["rows"][0]["name"].startswith("Next ")
    kept = client.get(ROUTE, params={"league": DYNASTY, "class_year": 2026}).json()
    assert kept["available"] and kept["class_year"] == 2026 and kept["archived"] is True and kept["class_title"] == "2026 NFL rookies"
    assert kept["source"]["scrape_date"] == "2026-12-11" and kept["classes"]["on_feed"] == 2027
    assert [x["name"] for x in kept["rows"]] == [x["name"] for x in d["rows"]] and kept["counts"] == d["counts"]
    assert sorted(kept["classes"]["archived"]) == [2026, 2027]


def test_the_board_is_one_common_source_with_the_leagues_scoring_named_beside_it(client):
    los = client.get(ROUTE, params={"league": SCRUBS}).json()
    dyn = client.get(ROUTE, params={"league": DYNASTY}).json()
    assert los["league_format"] == "redraft" and dyn["league_format"] == "dynasty"
    for d in (los, dyn):
        assert d["board"]["common_source"] is True and d["board"]["format_specific"] is False
        assert "One common list for every league" in d["board"]["words"] and set(d["board"]["rank_words"]) == {"row", "avg", "range"}
    assert "half PPR" in los["board"]["league_scoring_label"] and "superflex" in dyn["board"]["league_scoring_label"]
    # the same order in both: it is the same list, and the answer says so rather than dressing it per league
    assert [x["fp_id"] for x in los["rows"]] == [x["fp_id"] for x in dyn["rows"]]
    assert client.get(ROUTE, params={"league": "ref:half.sf"}).json()["league_format"] is None
    # eligibility is the league's own starting slots: superflex takes a quarterback only where the league has one
    assert los["eligible_slots"]["QB"] == ["QB"] and "FLEX" in los["eligible_slots"]["RB"]
    assert "SUPER_FLEX" in dyn["eligible_slots"]["QB"] and "SUPER_FLEX" in dyn["eligible_slots"]["WR"]
    assert all("BN" not in v for v in dyn["eligible_slots"].values())


def test_the_original_selection_is_the_leagues_own_draft_pick(client):
    d = client.get(ROUTE, params={"league": TEST_LEAGUE, "team": 3}).json()
    assert d["selections"] == {"available": True, "season": 2026, "drafts": 1, "n": 13}
    picked = [x for x in d["rows"] if x["original_selection"]]
    assert len(picked) == 13
    hurst = next(x for x in picked if x["original_selection"]["pick_no"] == 17)
    assert hurst["original_selection"] == {"season": 2026, "draft_id": "9000000000000000002", "round": 2, "pick_no": 17,
                                           "pick_in_round": 7, "label": "2.07", "roster_id": hurst["original_selection"]["roster_id"],
                                           "is_keeper": False, "team": hurst["original_selection"]["team"]}
    assert hurst["original_selection"]["team"]
    assert all(x["original_selection"] is None for x in d["rows"] if not x["sleeper_id"])
    # the dynasty league's drafts are not in the fixtures: unknown, said — not "undrafted"
    dyn = client.get(ROUTE, params={"league": DYNASTY}).json()
    assert dyn["selections"]["available"] is False and dyn["selections"]["reason"] == "no_draft"
    assert "2026 draft" in dyn["selections"]["words"] and all(x["original_selection"] is None for x in dyn["rows"])


def test_roster_slot_usage_and_stage_come_from_the_leagues_records(client):
    d = client.get(ROUTE, params={"league": DYNASTY, "team": 12}).json()
    rostered = [x for x in d["rows"] if x["availability"] == "rostered"]
    assert all(x["roster_slot"] in ("starter", "bench", "taxi", "reserve") for x in rostered)
    assert any(x["roster_slot"] == "taxi" for x in rostered)                 # the fixture's taxi squads hold rookies
    assert all(x["roster_slot"] is None and x["stage"] is None for x in d["rows"] if x["availability"] != "rostered")
    lu = d["lineups"]
    if lu["available"]:
        assert lu["weeks"] <= lu["through_week"] == 2 and lu["stage_supported"] is False
        assert all(x["usage"] is not None for x in rostered) and all(x["stage"] is None for x in d["rows"])   # two weeks: no label
    else:
        assert lu["reason"] == "no_lineups" and all(x["usage"] is None for x in d["rows"])
    # Hold / Watch / Explore trade are not shipped: no evidence to carry them
    assert d["action_labels"]["available"] is False and d["action_labels"]["reason"] == "insufficient_evidence"
    assert not any("action" in x for x in d["rows"])


def test_the_market_is_todays_value_and_no_movement_is_made_up(client, monkeypatch):
    monkeypatch.setenv(DV.CSV_ENV, str(FF / "values.csv"))
    DV.reset()
    RK.clear()
    d = client.get(ROUTE, params={"league": DYNASTY}).json()
    m = d["market"]
    assert m["available"] is True and m["flavour"] == "sf" and m["unit"] == "DynastyProcess value" and m["scrape_date"]
    assert m["movement"] == {"available": False, "reason": "no_snapshot", "words": RK.NO_SNAPSHOT_WORDS}
    valued = [x for x in d["rows"] if x["value"] is not None]
    assert valued and all(isinstance(x["value"], int) and x["value"] > 0 for x in valued)
    assert client.get(ROUTE, params={"league": SCRUBS}).json()["market"]["flavour"] == "1qb"
    assert not any("value_change" in x or "movement" in x for x in d["rows"])


def test_the_pure_league_rules():
    drafts = [{"draft_id": "d1", "season": "2026", "status": "complete", "settings": {"teams": 12}},
              {"draft_id": "d0", "season": "2025", "status": "complete", "settings": {"teams": 12}},
              {"draft_id": "d2", "season": "2026", "status": "pre_draft", "settings": {"teams": 12}}]
    picks = {"d1": [{"player_id": "9", "round": 1, "pick_no": 3, "roster_id": 4}, {"player_id": "8", "round": 2, "pick_no": 24, "roster_id": 1},
                    {"player_id": "9", "round": 4, "pick_no": 40, "roster_id": 2}],
             "d0": [{"player_id": "7", "round": 1, "pick_no": 1, "roster_id": 1}], "d2": [{"player_id": "6", "round": 1, "pick_no": 1, "roster_id": 1}]}
    sel = RB.original_selections(drafts, picks, 2026)
    assert set(sel) == {"9", "8"} and sel["9"]["label"] == "1.03" and sel["8"]["label"] == "2.12" and sel["9"]["roster_id"] == 4
    assert RB.original_selections(drafts, picks, None) == {}
    slots = RB.roster_slots([{"roster_id": 1, "players": ["1", "2", "3", "4"], "starters": ["1"], "taxi": ["2"], "reserve": ["3"]}])
    assert slots == {"1": "starter", "2": "taxi", "3": "reserve", "4": "bench"}
    weeks = {w: [{"roster_id": 1, "players": ["1", "2"], "starters": ["1"] if w < 4 else ["1", "2"], "players_points": {"1": 10.0, "2": 5.0}}]
             for w in range(1, 6)}
    weeks[6] = [{"roster_id": 1, "players": ["1", "2"], "starters": [], "players_points": {}}]     # no lineups recorded: not a week
    usage, n = RB.lineup_usage(weeks, ["1", "2", "3"])
    assert n == 5 and usage["1"] == {"starts": 5, "started_points": 50.0, "weeks_rostered": 5}
    assert usage["2"] == {"starts": 2, "started_points": 10.0, "weeks_rostered": 5} and usage["3"]["starts"] == 0
    assert RB.development_stage(usage["1"], n) == "contributor" and RB.development_stage(usage["2"], n) == "spot_starter"
    assert RB.development_stage(usage["3"], n) == "development"
    assert RB.development_stage(usage["1"], 3) is None and RB.development_stage(None, 9) is None


def test_record_e2e_answers(client, monkeypatch):
    """The answers web/e2e replays for the Rookies screen (web/fixtures/rookies_<league>.json)."""
    monkeypatch.setenv(DV.CSV_ENV, str(FF / "values.csv"))
    DV.reset()
    RK.clear()
    for league, team in ((TEST_LEAGUE, 3), (DYNASTY, 12), (SCRUBS, 2)):
        r = client.get(ROUTE, params={"league": league, "team": team})
        assert r.status_code == 200 and r.json()["market"]["available"]
        f = ROOT / "web" / "fixtures" / f"rookies_{league}.json"
        f.write_text(json.dumps(r.json(), separators=(",", ":")) + "\n")
    # no league open (a reference key): the list alone; web/e2e serves it for any `ref:` key
    r = client.get(ROUTE, params={"league": "ref:half"})
    assert r.status_code == 200 and r.json()["ownership"] is False and r.json()["league_format"] is None
    (ROOT / "web" / "fixtures" / "rookies_ref_half.json").write_text(json.dumps(r.json(), separators=(",", ":")) + "\n")
