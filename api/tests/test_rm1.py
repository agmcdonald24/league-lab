"""rm1.0 (Build B, Run matchup): the API side — api/league_lab_api/run_matchup.py and the RB rows of the board — on a
synthetic week (api/tests/fixtures/rm1_data.py: 32 made-up teams), no database. The SQL and the real-data numbers are
tested in dbt (run_matchup.yml) and recorded in docs/STATUS.md § "Build B"."""

from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path

import pandas as pd
import pytest
from league_lab import run_matchup as RM

from league_lab_api import matchup_board as MB
from league_lab_api import ratelimit
from league_lab_api import research as R
from league_lab_api import run_matchup as RMA

HERE = Path(__file__).parent
_spec = importlib.util.spec_from_file_location("rm1_data", HERE / "fixtures" / "rm1_data.py")
D = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(D)  # type: ignore[union-attr]
FIXTURE = HERE.parents[1] / "web" / "fixtures" / "rm1" / "api_rm1.json"


@pytest.fixture
def week(monkeypatch):
    """The run matchup reads the synthetic marts; the league context is a house league at week 10."""
    RMA.clear()
    monkeypatch.setattr(RMA, "query", D.fake_query)
    monkeypatch.setattr(RMA, "missing_relations", lambda names: [])
    monkeypatch.setattr(R, "_place", lambda t: f"Team {t[1:]}" if isinstance(t, str) else "the defense")
    ctx = R.Ctx("L1", D.SEASON, "Test League", True, {}, ["RB", "RB", "FLEX"], D.WEEK)
    monkeypatch.setattr(R, "context", lambda league, source=None: ctx)
    monkeypatch.setattr(RMA, "_fpa", lambda season, week, gsis: None)    # the board's own read: tested by test_in3
    yield ctx
    RMA.clear()


# ------------------------------------------------------------------------------------------- the frame
def test_the_frame_ranks_each_unit_once_and_builds_one_object_per_offense(week):
    wk = RMA.week_frame(D.SEASON, D.WEEK)
    assert set(wk["matchups"]) == {"last6", "season"}
    assert len(wk["matchups"]["last6"]) == 2 * len(D.GAMES)
    room, tough = wk["matchups"]["last6"]["T31"], wk["matchups"]["last6"]["T00"]
    assert room["call"] == "room_to_run" and tough["call"] == "tough_on_the_ground"
    assert wk["matchups"]["last6"]["T29"]["call"] == "mixed" and wk["matchups"]["last6"]["T29"]["conflicts"]
    assert room["offense_unit"]["comparable_teams"] == 32 and room["in_projection"] is False
    assert room["words"] == ("Team 31's backs average 2.84 yards before contact. Team 30 allows 2.80. "
                             "League average is 2.03.")


def test_two_backs_in_one_game_get_identical_team_conditions_and_their_own_roles(week):
    a = RMA.player_matchup("L1", "00-0099001")
    b = RMA.player_matchup("L1", "00-0099002")
    assert json.dumps(a["run_matchup"], sort_keys=True) == json.dumps(b["run_matchup"], sort_keys=True)
    assert a["player_role"]["carry_share"] == 92 / 150 and b["player_role"]["carry_share"] == 31 / 150
    assert a["player_role"]["projected_carries"] == 16.4 and b["player_role"]["targets"] == 27
    assert a["player_role"]["words"] != b["player_role"]["words"]
    assert a["fpa_label"] == "Fantasy points allowed to RBs" and a["role_label"] == "Player role"
    assert a["label"] == "Run matchup" and a["in_projection"] is False


def test_the_season_toggle_reads_the_other_window(week):
    a = RMA.player_matchup("L1", "00-0099001", window="season")
    assert a["window"] == "season" and a["run_matchup"]["window"] == "season"
    assert a["run_matchup"]["offense_unit"]["games"] == 9 and a["player_role"]["team_carries"] == 225
    with pytest.raises(R.BadRequest):
        RMA.player_matchup("L1", "00-0099001", window="last3")


def test_thin_usage_is_said(week):
    r = RMA.player_matchup("L1", "00-0099004")
    assert r["player_role"]["thin"] and "too thin" in r["player_role"]["words"]
    assert r["run_matchup"]["call"] == "mixed"           # the team's matchup still stands for him


def test_a_missing_mart_answers_a_notice_and_the_cached_copy_is_never_changed(week, monkeypatch):
    m = RMA.for_team(D.SEASON, D.WEEK, "T31")
    m["call"] = "tampered"
    assert RMA.for_team(D.SEASON, D.WEEK, "T31")["call"] == "room_to_run"
    RMA.clear()
    monkeypatch.setattr(RMA, "missing_relations", lambda names: list(names))
    assert RMA.week_frame(D.SEASON, D.WEEK) is None and RMA.for_team(D.SEASON, D.WEEK, "T31") is None
    r = RMA.player_matchup("L1", "00-0099001")
    assert r["run_matchup"] is None and "next data refresh" in r["notice"]


def test_a_feed_that_fails_never_raises_into_the_board(week, monkeypatch):
    def boom(sql, params=()):
        raise RuntimeError("the database went away")
    RMA.clear()
    monkeypatch.setattr(RMA, "query", boom)
    assert RMA.for_team(D.SEASON, D.WEEK, "T31") is None
    assert RMA.role_for(D.SEASON, D.WEEK, "00-0099001", "T31")["thin"] is True


def test_stale_play_by_play_suppresses_the_call_but_keeps_the_numbers(week, monkeypatch):
    def stale(sql, params=()):
        if "mart_rb_run_unit_window" in sql:
            u = D.units()
            u.loc[(u["team"] == "T31") & (u["side"] == "offense"), "games_missing_pbp"] = 1
            return u
        if "mart_rb_run_matchup" in sql:
            m = D.matchups()
            m.loc[m["offense"] == "T31", "off_games_missing_pbp"] = 1
            return m
        return D.fake_query(sql, params)
    RMA.clear()
    monkeypatch.setattr(RMA, "query", stale)
    m = RMA.for_team(D.SEASON, D.WEEK, "T31")
    assert m["call"] is None and m["status"] == "insufficient" and not m["featured"]
    assert any("play-by-play not published yet" in r for r in m["reasons"])
    assert m["offense_unit"]["metrics"]["ybc"]["value"] == 426.0 / 150


def test_receiving_points_allowed_explains_a_disagreement_with_defense_vs_position(week):
    tough = RMA.for_team(D.SEASON, D.WEEK, "T00")
    note = RMA.receiving_note(tough, {"tone": "favorable", "tough_rank": 30, "n_ranked": 32})
    assert note and note.startswith("Why the two reads differ: T01 gives up fantasy points to running backs, yet stops")
    assert RMA.receiving_note(tough, {"tone": "difficult"}) is None
    assert RMA.receiving_note(tough, None) is None


# ------------------------------------------------------------------------------------------- the sorts
def test_sort_keys_put_room_to_run_first_and_the_toughest_defense_first(week):
    wk = RMA.week_frame(D.SEASON, D.WEEK)["matchups"]["last6"]
    keys = {t: RMA.sort_keys(m) for t, m in wk.items()}
    assert min(keys, key=lambda t: keys[t][0]) in ("T31", "T30")
    assert min(keys, key=lambda t: keys[t][1]) == "T01"            # T01's backs face T00's defense: the toughest here
    assert RMA.sort_keys(None) == (9.0, 9.0)


# ------------------------------------------------------------------------------------------- My Week's watch
@pytest.fixture
def roster(week, monkeypatch):
    ro = pd.DataFrame([{"gsis_id": b["gsis_id"], "rostered_by_roster_id": 3, "rostered_by_team": "Mine",
                        "is_free_agent": False} for b in D.BACKS])
    monkeypatch.setattr(R, "rostered", lambda ctx: ro)
    monkeypatch.setattr(MB, "gate_week", lambda df, s, w: (df, []))
    monkeypatch.setattr(RMA, "_starters", lambda ctx, team: set())
    return ro


def test_watch_picks_the_qualified_back_with_the_most_projected_carries(roster):
    from league_lab import clock
    with clock.pinned("2026-11-14T12:00:00Z"):
        w = RMA.watch("L1", 3)
    c = w["card"]
    assert c["gsis_id"] == "00-0099001" and c["call"] == "room_to_run" and c["projected_carries"] == 16.4
    assert w["research_only"] is True and w["in_projection"] is False and c["player_name"] == "Lead Back"
    assert c["words"].startswith("Team 31's backs average")


def test_watch_prefers_a_starter(roster, monkeypatch):
    from league_lab import clock
    monkeypatch.setattr(RMA, "_starters", lambda ctx, team: {"00-0099003"})
    with clock.pinned("2026-11-14T12:00:00Z"):
        assert RMA.watch("L1", 3)["card"]["gsis_id"] == "00-0099003"


def test_watch_skips_locked_unplayable_and_unqualified_backs(roster, monkeypatch):
    from league_lab import clock
    with clock.pinned("2026-11-15T19:00:00Z"):                        # every game has kicked off: all locked
        assert RMA.watch("L1", 3)["card"] is None
    monkeypatch.setattr(MB, "gate_week", lambda df, s, w: (df[~df["gsis_id"].isin(["00-0099001", "00-0099003"])], []))
    with clock.pinned("2026-11-14T12:00:00Z"):
        w = RMA.watch("L1", 3)
    assert w["card"] is None    # Lead Back and Grinder Back cannot play; Pass Back has 5.2 (< 8); New Back's game is Mixed
    monkeypatch.setattr(MB, "gate_week", lambda df, s, w: (df[df["gsis_id"] == "00-0099002"], []))
    with clock.pinned("2026-11-14T12:00:00Z"):
        assert RMA.watch("L1", 3)["card"] is None     # nobody with a meaningful rushing role: no card
    assert RMA.watch("L1", None)["card"] is None


def test_the_routes_are_research_reads():
    assert ratelimit.bucket_for("GET", "/api/matchups/run", "league=ref:half&gsis_id=x") == "research"
    assert ratelimit.bucket_for("GET", "/api/matchups/run-watch", "league=1&team=2") == "research"


# ------------------------------------------------------------------------------------------- the web fixture
SCRUBS = "1389709692405551104"
DEFENSE_READ = {"T30": ("neutral", 16), "T01": ("favorable", 29), "T02": ("neutral", 12), "T28": ("difficult", 3),
                "T31": ("neutral", 20), "T00": ("difficult", 2), "T29": ("neutral", 15), "T03": ("favorable", 25)}


def _board(window: str) -> dict:
    """The RB board in the API's shape (meta + rows) for the e2e: the synthetic backs, each row's context with the
    defense-vs-position read (made up) and the team's run_matchup, the Player role apart."""
    rows = []
    for i, b in enumerate(D.BACKS):
        m = RMA.for_team(D.SEASON, D.WEEK, b["team"], window)
        opp = m["defense"]
        tone, rank = DEFENSE_READ[opp]
        defense = {"tone": tone, "tough_rank": rank, "n_ranked": 32, "words": f"Team {opp[1:]} gives up points to backs (made up)"}
        rows.append({
            "gsis_id": b["gsis_id"], "player_name": b["player_name"], "position": "RB", "team": b["team"],
            "headshot_url": None, "report_status": None, "opponent": opp, "is_home": m["offense"] in {h for h, _ in D.GAMES},
            "kickoff_at": "2026-11-15T18:00:00+00:00", "game_id": m["game_id"], "proj_points": 15.0 - 2 * i,
            "p10": 6.0 - i, "p25": 9.0 - i, "p75": 19.0 - i, "p90": 23.0 - i, "game_state": None,
            "rostered_by_roster_id": 2 if i != 2 else 5, "rostered_by_team": "Mine" if i != 2 else "Someone else",
            "context": {"opponent": opp, "home": m["offense"] in {h for h, _ in D.GAMES}, "defense": defense, "cb": None, "tone": tone,
                        "words": defense["words"] + ".", "run_matchup": m},
            "cb_detail": None, "matchup_evidence": None,
            "player_role": RMA.role_for(D.SEASON, D.WEEK, b["gsis_id"], b["team"], window),
            "run_receiving_note": RMA.receiving_note(m, defense)})
    return {"league_id": SCRUBS, "league_name": "League of Scrubs", "season": D.SEASON, "league_season": D.SEASON,
            "week": D.WEEK, "source": "database", "position": "RB", "q": None, "game": None, "tone": None,
            "sort": "projection", "limit": 25, "offset": 0, "scoring": "League of Scrubs",
            "projection_words": MB.PROJECTION_WORDS, "tone_words": MB.TONE_WORDS, "position_note": MB.POSITION_NOTE["RB"],
            "rank_note": "#1 = the defense that gives up the most points to the position.", "show": "all",
            "started_games": 0, "started_players": 0, "defense_source": "league", "run_window": window,
            "roster": "all", "run_label": RM.LABEL, "fpa_label": RM.FPA_LABEL, "role_label": RM.ROLE_LABEL,
            "run_version": RM.VERSION, "run_windows": RM.WINDOWS, "run_in_projection": False, "run_available": True,
            "rows": rows, "total": len(rows), "counts": {"favorable": 1, "neutral": 2, "difficult": 1, "none": 0},
            "games": [{"game_id": f"2026_{D.WEEK:02d}_{a}_{h}", "home": h, "away": a,
                       "kickoff_at": "2026-11-15T18:00:00+00:00", "state": None} for h, a in D.GAMES],
            "not_playing": []}


def _fixture_body(roster) -> dict:
    from league_lab import clock
    out = {"board_last6": _board("last6"), "board_season": _board("season")}
    for b in D.BACKS:
        for w in RM.WINDOWS:
            out[f"run:{b['gsis_id']}:{w}"] = RMA.player_matchup(SCRUBS, b["gsis_id"], window=w)
    with clock.pinned("2026-11-14T12:00:00Z"):
        out["watch"] = RMA.watch(SCRUBS, 3)
    return out


def test_the_web_fixture_is_the_api_shape(roster):
    """web/fixtures/rm1/api_rm1.json (the e2e's answers) is regenerated from this synthetic week with RM1_RECORD=1;
    otherwise it must equal what the code makes now (a change to the API shape re-records it)."""
    body = json.loads(json.dumps(_fixture_body(roster), default=str, sort_keys=True))
    if os.environ.get("RM1_RECORD"):
        FIXTURE.parent.mkdir(parents=True, exist_ok=True)
        FIXTURE.write_text(json.dumps(body, indent=1, sort_keys=True) + "\n")
    rec = json.loads(FIXTURE.read_text())
    assert rec == body, "web/fixtures/rm1/api_rm1.json is stale: RM1_RECORD=1 uv run pytest tests/test_rm1.py"
    assert rec["watch"]["card"]["gsis_id"] == "00-0099001"
    a, b = rec["board_last6"]["rows"][0], rec["board_last6"]["rows"][1]
    assert a["context"]["run_matchup"] == b["context"]["run_matchup"]          # one team observation, two backs
    blob = json.dumps(rec)
    for invented in ("2.4 yards", "2.2.", "1.7.", "14%", "13%", "19%"):          # the design study's sample figures
        assert invented not in blob
