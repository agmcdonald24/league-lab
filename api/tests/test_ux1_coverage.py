"""UX-1, WR vs CB (docs/UX_OVERHAUL.md): the board row's located targets, the corners' ids and pictures, and one player
asked for by id — on made-up rows, no database. The SQL itself runs in test_in3.py (needs a database)."""

from __future__ import annotations

import pandas as pd
import pytest

from league_lab_api import matchup_board as MB

LIKELY, EVEN, FEW, SCRATCHED, OUT, BYE, TE, TRADED = (f"00-000000{i}" for i in range(1, 9))
RCB, LCB = "00-0000091", "00-0000092"


def _mart(g: str, team: str, opp: str, tgt: tuple[int, int, int], **kw) -> dict:
    left, middle, right = tgt
    base = {"gsis_id": g, "player_name": f"Player {g[-1]}", "position": "WR", "team": team, "season": 2026, "week": 16,
            "opponent": opp, "located_targets": sum(tgt), "tgt_left": float(left), "tgt_middle": float(middle), "tgt_right": float(right),
            "call_status": "called", "call_strength": "clear", "likely_cover_gsis_id": RCB, "likely_cover_name": "Rob Right",
            "likely_cover_slot": "RCB", "cover_rank": 12, "cover_label": "shutdown", "other_cover_gsis_id": None,
            "other_cover_name": None, "other_cover_slot": None, "side_share": 0.6, "other_side_share": 0.2, "cb_n_ranked": 74,
            "lcb_rank": None, "lcb_label": None, "rcb_rank": 12, "rcb_label": "shutdown", "games_vs_opp": 0, "games_vs_cover": 0}
    return base | kw


@pytest.fixture
def week(monkeypatch):
    """Week 16: DEN at BUF and JAX at DAL; KC has no game."""
    MB.clear()
    mart = [
        _mart(LIKELY, "DEN", "BUF", (15, 5, 0)),
        _mart(EVEN, "JAX", "DAL", (9, 8, 10), call_strength="even", other_cover_gsis_id=LCB, other_cover_name="Lou Left", other_cover_slot="LCB"),
        _mart(FEW, "DEN", "BUF", (0, 0, 0), call_status="too few targets", call_strength=None, likely_cover_gsis_id=None,
              likely_cover_name=None, likely_cover_slot=None, cover_rank=None),
        _mart(SCRATCHED, "BUF", "DEN", (20, 4, 6), likely_cover_gsis_id="00-0000093", likely_cover_name="Gone Guy"),
        _mart(TRADED, "BUF", "NYJ", (12, 4, 6)),            # the mart still has his old game
    ]
    team_of = {LIKELY: "DEN", EVEN: "JAX", FEW: "DEN", SCRATCHED: "BUF", OUT: "DAL", TRADED: "DAL"}
    dim = pd.DataFrame([{"gsis_id": g, "dim_player_name": f"Player {g[-1]}", "dim_position": "TE" if g == TE else "WR",
                         "dim_team": {**team_of, BYE: "KC", TE: "DEN"}[g], "headshot_url": None} for g in (*team_of, BYE, TE)]
                       + [{"gsis_id": RCB, "dim_player_name": "Rob Right", "dim_position": "CB", "dim_team": "BUF", "headshot_url": "https://x/rcb"}])

    def query(sql, params=None, **_k):
        if sql == MB.WEEK_SQL:
            return pd.DataFrame([{"gsis_id": g, "position": "WR", "team": t, "player_name": f"Player {g[-1]}", "report_status": None}
                                 for g, t in team_of.items()])
        if sql == MB.GAMES_SQL:
            return pd.DataFrame([{"game_id": f"2026_16_{a}_{h}", "home_team": h, "away_team": a,
                                  "kickoff_at": pd.Timestamp("2026-12-27T18:00:00Z"), "is_final": False} for a, h in (("DEN", "BUF"), ("JAX", "DAL"))])
        if sql == MB.CB_SQL:
            return pd.DataFrame(mart)
        if sql == MB.R.DIM_SQL:
            return dim[dim["gsis_id"].isin(params[0])].reset_index(drop=True)
        return pd.DataFrame()

    monkeypatch.setattr(MB, "query", query)
    monkeypatch.setattr(MB, "missing_relations", lambda names: [])
    monkeypatch.setattr(MB, "_personnel", lambda s, w, ds: {"DEN": {"kind": "changed", "expected": [], "listed": [{"gsis_id": "00-0000093", "name": "Gone Guy"}]}})
    monkeypatch.setattr(MB, "_record_words", lambda: None)
    monkeypatch.setattr(MB, "_evidence", lambda ctx, rows, *a, **k: {})
    monkeypatch.setattr(MB.R, "projections", lambda ctx, w, ids: pd.DataFrame(
        [{"gsis_id": g, "proj_points": 20.0 - i, "p10": 5.0, "p25": 8.0, "p75": 20.0, "p90": 25.0} for i, g in enumerate(ids)]))

    def gate(df, season, w):
        return df[df["gsis_id"] != OUT], [{"gsis_id": OUT, "player_name": "Player 5", "team": "DAL", "why": "Out (knee) · ESPN"}]

    monkeypatch.setattr(MB, "gate_week", gate)

    class Ctx:
        season, week, league_name, league_id = 2026, 16, "Half PPR", "ref:half"

        def meta(self):
            return {"league_id": self.league_id}

    monkeypatch.setattr(MB.R, "context", lambda *a: Ctx())
    monkeypatch.setattr(MB.R, "_ctx_key", lambda ctx: "k")
    yield
    MB.clear()


def _rows(**kw) -> dict[str, dict]:
    return {r["gsis_id"]: r for r in MB.board("ref:half", position="WR", show="all", **kw)["rows"]}


def test_located_targets_are_counts_with_their_period_and_survive_no_call(week):
    rows = _rows()
    assert rows[LIKELY]["target_locations"] == {"located": 20, "left": 15, "middle": 5, "right": 0,     # a real zero
                                                "first_season": 2025, "season": 2026, "through_week": 15}
    # too few targets, a corner who is out, a mart row for his old game: no call, and where his targets went still stands
    for g, located in ((FEW, 0), (SCRATCHED, 30), (TRADED, 22)):
        assert rows[g]["context"]["cb"]["certainty"] == "no call", g
        assert rows[g]["cb_detail"] is None or rows[g]["cb_detail"]["named"] == [], g
        assert rows[g]["target_locations"]["located"] == located, g
    assert "Gone Guy" in rows[SCRATCHED]["context"]["cb"]["words"]
    assert MB._locations(None, 2026, 16) is None and MB._locations({"located_targets": None}, 2026, 16) is None
    assert MB._locations({"located_targets": 3, "tgt_left": 1, "tgt_middle": 1, "tgt_right": 1}, 2026, 1)["through_week"] is None


def test_every_named_corner_has_his_id_and_a_missing_picture_is_null(week):
    named = _rows()[EVEN]["cb_detail"]["named"]
    assert [(c["gsis_id"], c["headshot_url"], c["side"]) for c in named] == [
        (RCB, "https://x/rcb", "right corner"), (LCB, None, "left corner")]
    assert named[1]["rank"] is None                                       # unranked is not a number


def test_a_receiver_is_found_by_id_on_any_page_and_an_absence_has_its_reason(week):
    one = MB.board("ref:half", position="WR", gsis=TRADED, limit=1)
    assert [r["gsis_id"] for r in one["rows"]] == [TRADED] and one["gsis"] == [TRADED] and one["absent"] == []
    assert one["show"] == "all"                                           # asked by id: his game may have started
    few = MB.board("ref:half", position="WR", gsis=f"{LIKELY},{BYE},{TE},{OUT},00-0999999")
    assert few["total"] == 1
    assert {a["gsis_id"]: a["why"] for a in few["absent"]} == {BYE: "bye", TE: "position", OUT: "not playing", "00-0999999": "unknown"}
    assert next(a for a in few["absent"] if a["gsis_id"] == OUT)["words"] == "Out (knee) · ESPN"
    # another filter hides him, he is still on the board: never called absent
    other = MB.board("ref:half", position="WR", gsis=LIKELY, game="2026_16_JAX_DAL")
    assert other["rows"] == [] and other["absent"] == []
    assert "gsis" not in MB.board("ref:half", position="WR")


@pytest.mark.parametrize("bad", ["Pat Bryant", "00-1", "%", ",".join(f"00-{i:07d}" for i in range(41))])
def test_ids_only(week, bad):
    with pytest.raises(MB.Bad):
        MB.board("ref:half", position="WR", gsis=bad)
