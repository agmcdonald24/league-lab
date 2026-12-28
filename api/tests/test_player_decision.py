"""Player card Pass A (docs/PLAYER_CARD.md; the brief § 2, 3, 5): the typed ``decision``, ``forecast``, ``evidence``,
``game`` and ``matchup_line`` blocks, from ``league_lab_api.player_decision``'s pure functions.

The frames are ``cards.lineup_rows``' shape built by hand from the Week 15, 2026 review (Dec 19-20): Forever Unclean
Dynasty roster 12 (PPR superflex) and League of Scrubs roster 2 (half PPR). The submitted lineups are Sleeper's as the
brief describes them. No database: My Week's suggestion is ``myweek.build_actions`` on the same frames.
"""

from __future__ import annotations

import pandas as pd
import pytest

from league_lab_api import myweek as M
from league_lab_api import player_decision as PD

from .conftest import DYNASTY, SCRUBS

SUN = pd.Timestamp("2026-12-20 18:00", tz="UTC")           # Sun 1:00 PM ET
SUN_LATE = pd.Timestamp("2026-12-20 21:25", tz="UTC")      # Sun 4:25 PM ET
SAT = pd.Timestamp("2026-12-19 21:30", tz="UTC")


def _row(role, slot, key, name, pos, value, order=None, *, report=None, locked=False, bench_rank=None, slot_type=None,
         margin=None, kick=SUN, reason=None, chip=None):
    return {"role": role, "slot": slot, "slot_type": slot_type or (None if slot is None else slot.rstrip("0123456789")),
            "slot_order": order, "sleeper_player_id": key, "player_name": name, "position": pos, "value": value,
            "gsis_id": f"g-{key}", "is_empty_slot": False, "locked_now": locked, "is_locked": False, "kicked_off": locked,
            "report_status": report, "chip": chip, "reason": reason, "kickoff_at": kick, "bench_rank": bench_rank,
            "value_source": "model", "lineup_value": 120.0 if role == "starter" else None, "margin": margin}


# ------------------------------------------------------------------------------------------------ Forever Unclean
def dynasty_rows() -> pd.DataFrame:
    return pd.DataFrame([
        _row("starter", "QB", "nix", "Bo Nix", "QB", 26.42, 1, margin=16.36),
        _row("starter", "RB1", "coleman", "Jonah Coleman", "RB", 15.22, 2, margin=5.16),
        _row("starter", "RB2", "sanders", "Raheim Sanders", "RB", 10.56, 3, margin=0.5),
        _row("starter", "WR1", "stbrown", "Amon-Ra St. Brown", "WR", 19.01, 4, margin=8.95),
        _row("starter", "WR2", "pwash", "Parker Washington", "WR", 11.04, 5, margin=0.98),
        _row("starter", "TE", "kittle", "George Kittle", "TE", 13.47, 6, locked=True, kick=SAT),
        _row("starter", "FLEX", "gordon", "Ollie Gordon II", "RB", 10.46, 7, report="Questionable", margin=0.4),
        _row("starter", "SUPER_FLEX", "rattler", "Spencer Rattler", "QB", 17.47, 8, margin=7.41),
        _row("bench", None, "wallace", "Harrison Wallace III", "WR", 10.06, bench_rank=1),
        _row("bench", None, "likely", "Isaiah Likely", "TE", 9.94, bench_rank=2),
        _row("bench", None, "bryant", "Pat Bryant", "WR", 9.06, bench_rank=3),
        _row("bench", None, "mcgowan", "Seth McGowan", "RB", 5.74, bench_rank=4),
    ])


DY_SUBMITTED = {"nix": "QB", "coleman": "RB", "sanders": "RB", "stbrown": "WR", "bryant": "WR", "kittle": "TE",
                "likely": "FLEX", "rattler": "SUPER_FLEX"}
# My Week's three weakest starters all name Wallace (the cards); Gordon's is the coin flip his questionable tag breaks
DY_CARDS = [
    {"key": "gordon", "alt_key": "wallace", "margin": 0.4, "status": "close", "strength": "coin flip",
     "tiebreak": {"kind": "injury", "side": "alt", "pick": "Wallace"}, "action": None, "slot": "FLEX"},
    {"key": "sanders", "alt_key": "wallace", "margin": 0.5, "status": "close", "strength": "coin flip",
     "tiebreak": None, "action": None, "slot": "RB2"},
    {"key": "pwash", "alt_key": "wallace", "margin": 0.98, "status": "close", "strength": "coin flip",
     "tiebreak": None, "action": None, "slot": "WR2"},
]


def _decide(rows, current, cards_out, gsis, *, league=DYNASTY, locked=False, ownership="mine", **kw):
    cards_out = [dict(c) for c in cards_out]
    acts = M.build_actions(rows, cards_out, current, league)
    r = rows[rows["gsis_id"] == gsis]
    name = r.iloc[0]["player_name"] if not r.empty else kw.pop("name", None)
    pos = r.iloc[0]["position"] if not r.empty else kw.pop("position", None)
    proj = float(r.iloc[0]["value"]) if not r.empty and r.iloc[0]["value"] is not None else kw.pop("proj", None)
    return PD.decide(gsis=gsis, name=name, position=pos, week=15, locked=locked, ownership=ownership, rows=rows,
                     current=current, acts=acts, proj=proj, kickoff=SUN, my_week_href="/?league=x&team=12",
                     cards_out=cards_out, **kw), acts


def test_action_carries_its_pairs_as_data():
    acts = M.build_actions(dynasty_rows(), [dict(c) for c in DY_CARDS], DY_SUBMITTED, DYNASTY)
    a = next(a for a in acts["actions"] if "Washington" in a["action"])
    assert a["action"].startswith("Make 2 changes:")
    assert {(p["in"], p["out"], p["slot"]) for p in a["pairs"]} == {("pwash", "bryant", "WR2"), ("wallace", "likely", "FLEX")}


# 1. Parker Washington, Forever Unclean: on the Sleeper bench, My Week starts him at WR2 as one of two changes
def test_washington_dynasty_start_with_both_changes():
    d, acts = _decide(dynasty_rows(), DY_SUBMITTED, DY_CARDS, "g-pwash")
    assert d["state"] == "open" and d["ownership"] == "mine"
    assert d["sleeper"] == {"known": True, "slot": "BN", "platform": "Sleeper", "words": "Sleeper · Bench"}
    assert d["call"] == {"kind": "start", "slot": "WR2", "headline": "Start Washington at WR2",
                         "reason": "On your Sleeper bench. Start him over Pat Bryant and review the FLEX change."}
    assert {(c["slot"], c["in"]["name"], c["out"]["name"]) for c in d["changes"]} == {
        ("WR2", "Parker Washington", "Pat Bryant"), ("FLEX", "Harrison Wallace III", "Isaiah Likely")}
    assert d["gain"] == pytest.approx(11.04 + 10.06 - 9.06 - 9.94, abs=0.01)    # the whole action's, not one swap's
    assert d["action"] == {"kind": "review_changes", "label": "Review both changes", "href": "/?league=x&team=12"}
    assert d["comparison"]["kind"] == "same_slot" and d["comparison"]["other"]["name"] == "Pat Bryant"
    assert d["comparison"]["margin"] == pytest.approx(9.06 - 11.04)
    assert d["lock"]["words"] == "before Sun 1:00 PM ET"
    assert "Starts for you" not in str(d)


# 3. Jonah Coleman, Forever Unclean: keep at RB1; the projection-only chain without him, labelled hypothetical
def test_coleman_keep_with_hypothetical_chain():
    d, _ = _decide(dynasty_rows(), DY_SUBMITTED, DY_CARDS, "g-coleman")
    assert d["sleeper"]["words"] == "Sleeper · RB1"
    assert d["call"] == {"kind": "keep", "slot": "RB1", "headline": "Keep Coleman at RB1",
                         "reason": "Your highest projected lineup loses about 5.2 points without him. It takes two "
                                   "moves to replace him."}
    ch = d["chain"]
    assert ch["hypothetical"] is True and ch["loss"] == pytest.approx(5.16)
    assert [(m["name"], m["from"], m["to"]) for m in ch["moves"]] == [("Ollie Gordon II", "FLEX", "RB"),
                                                                      ("Harrison Wallace III", "BN", "FLEX")]
    assert ch["differs_from_suggestion"] is True        # the suggestion benches Gordon (questionable) for Wallace
    assert d["changes"] == [] and d["comparison"] is None
    # MR-1: the one who comes off the bench, not the one who slides over
    alt = d["alternative"]
    assert alt["status"] == "found" and alt["slot"] == "FLEX"
    assert alt["player"]["name"] == "Harrison Wallace III" and alt["player"]["proj"] is not None


def test_alternative_says_none_and_never_a_locked_player():
    """MR-1: a bench with nobody eligible is "none", said by the API; a bench player whose game has started is no option."""
    d, _ = _decide(scrubs_rows(), None, [], "g-laporta", league={})
    assert d["alternative"] == {"status": "none", "player": None, "slot": None}
    rows = scrubs_rows()
    d, _ = _decide(rows, None, [], "g-jwill", league={})
    assert d["alternative"]["player"]["name"] == "Parker Washington"
    rows.loc[rows["sleeper_player_id"] == "pwash", ["locked_now", "is_locked"]] = True
    d, _ = _decide(rows, None, [], "g-jwill", league={})
    assert d["alternative"]["player"]["name"] == "Caleb Douglas"
    # the bench side: the rival is an unlocked starter, or nobody
    d, _ = _decide(rows, None, [], "g-douglas", league={})
    assert d["alternative"]["player"]["name"] == "Jonah Coleman"
    rows.loc[rows["role"] == "starter", ["locked_now", "is_locked"]] = True
    d, _ = _decide(rows, None, [], "g-douglas", league={})
    assert d["alternative"]["status"] == "none" and d["comparison"] is None


def test_kept_player_named_by_the_platforms_slot():
    """Live, 2026-12-20: Sleeper had Sanders in the first RB spot and Coleman in the second, ISAF's projection order the
    reverse. The card said "Sleeper · RB2" beside "Keep Coleman at RB1": one spot, one label (the platform's)."""
    sub = {"nix": "QB", "sanders": "RB", "coleman": "RB", "stbrown": "WR", "bryant": "WR", "kittle": "TE",
           "likely": "FLEX", "rattler": "SUPER_FLEX"}
    d, _ = _decide(dynasty_rows(), sub, DY_CARDS, "g-coleman")
    assert d["sleeper"]["words"] == "Sleeper · RB2"
    assert d["call"]["slot"] == "RB2" and d["call"]["headline"] == "Keep Coleman at RB2"


def test_chain_matches_suggestion_when_no_swap():
    rows = dynasty_rows()
    cards_out = [dict(DY_CARDS[0], tiebreak=None)]          # no injury tiebreak: the suggestion keeps Gordon
    d, acts = _decide(rows, DY_SUBMITTED, cards_out, "g-coleman")
    assert acts["swaps"] == []
    assert d["chain"]["differs_from_suggestion"] is False


# ------------------------------------------------------------------------------------------------ League of Scrubs
def scrubs_rows(*, charbonnet_locked=True) -> pd.DataFrame:
    return pd.DataFrame([
        _row("starter", "QB", "allen", "Josh Allen", "QB", 22.0, 1, margin=8.0),
        _row("starter", "RB1", "kyren", "Kyren Williams", "RB", 16.1, 2, margin=4.0),
        _row("starter", "RB2", "charb", "Zach Charbonnet", "RB", 12.7, 3, locked=charbonnet_locked, kick=SAT,
             margin=None if charbonnet_locked else 2.0),
        _row("starter", "WR1", "jwill", "Jameson Williams", "WR", 14.8, 4, margin=5.0),
        _row("starter", "WR2", "kcc", "KC Concepcion", "WR", 14.1, 5, margin=5.0),
        _row("starter", "TE", "laporta", "Sam LaPorta", "TE", 9.5, 6, margin=3.0),
        _row("starter", "FLEX1", "sanders2", "Bucky Irving", "RB", 15.0, 7, slot_type="FLEX", margin=5.0),
        _row("starter", "FLEX2", "coleman", "Jonah Coleman", "RB", 13.36, 8, slot_type="FLEX", margin=4.74),
        _row("starter", "K", "k", "Chase McLaughlin", "K", 8.0, 9, margin=8.0),
        _row("starter", "DEF", "DEN", "Denver Broncos", "DEF", 7.0, 10, margin=7.0),
        _row("bench", None, "pwash", "Parker Washington", "WR", 8.62, bench_rank=1),
        _row("bench", None, "douglas", "Caleb Douglas", "WR", 6.0, bench_rank=2),
    ])


SC_SUBMITTED = {"allen": "QB", "kyren": "RB", "charb": "RB", "jwill": "WR", "kcc": "WR", "laporta": "TE",
                "sanders2": "FLEX", "coleman": "FLEX", "k": "K", "DEN": "DEF"}


# 2. Parker Washington, League of Scrubs: bench, and why (the WR starters, and Coleman at FLEX)
def test_washington_scrubs_keep_on_bench_compare_coleman():
    d, acts = _decide(scrubs_rows(), SC_SUBMITTED, [], "g-pwash", league=SCRUBS)
    assert acts["actions"] == []
    assert d["sleeper"]["words"] == "Sleeper · Bench"
    assert d["call"] == {"kind": "bench", "slot": None, "headline": "Keep Washington on the bench",
                         "reason": "Jameson Williams and KC Concepcion fill your WR spots. Jonah Coleman projects "
                                   "higher at FLEX."}
    c = d["comparison"]
    assert c["kind"] == "flex" and c["slot"] == "FLEX"
    assert c["me"]["name"] == "Parker Washington" and c["me"]["proj"] == 8.62
    assert c["other"]["name"] == "Jonah Coleman" and c["other"]["proj"] == 13.36
    assert c["margin"] == pytest.approx(4.74)                  # unrounded
    assert d["action"]["kind"] == "compare" and d["action"]["label"] == "Compare with Coleman"
    assert d["changes"] == [] and d["gain"] is None


# 4. Zach Charbonnet, League of Scrubs: his game started
def test_charbonnet_locked():
    d, _ = _decide(scrubs_rows(), SC_SUBMITTED, [], "g-charb", league=SCRUBS, locked=True)
    assert d["state"] == "locked"
    assert d["sleeper"]["words"] == "Sleeper · RB2 · Locked"
    assert d["call"]["kind"] == "locked" and d["call"]["headline"] == "Locked in your RB2 slot"
    assert d["action"] is None and d["changes"] == [] and d["lock"] is None


def test_forecast_pregame_and_unknown_is_not_zero():
    f = PD.forecast({"proj_points": 12.7, "p25": 7.0, "p75": 17.5}, locked=True, season_ppg=12.1, season_games=13,
                    scoring="Half PPR")
    assert f == {"proj": 12.7, "p25": 7.0, "p75": 17.5, "pregame": True, "season_ppg": 12.1, "season_games": 13,
                 "scoring": "Half PPR"}
    f = PD.forecast({"proj_points": 9.0, "p25": None, "p75": float("nan")})
    assert f["p25"] is None and f["p75"] is None and f["season_ppg"] is None
    assert PD.forecast(None)["proj"] is None
    assert PD.forecast({"proj_points": 9.0, "p25": 4.0}, sits=True)["proj"] == 0.0


# ------------------------------------------------------------------------------------------------ edges
def test_unknown_submitted_lineup():
    d, _ = _decide(dynasty_rows(), None, DY_CARDS, "g-pwash")
    assert d["sleeper"] == {"known": False, "slot": None, "platform": "Sleeper", "words": "Lineup unavailable"}
    assert d["call"]["kind"] == "start" and d["call"]["headline"] == "Start Washington at WR2"
    assert "unavailable" in d["call"]["reason"] and d["changes"] == []
    assert d["action"]["kind"] == "my_week"
    d, _ = _decide(dynasty_rows(), None, DY_CARDS, "g-wallace")       # the suggestion starts him (Gordon's tag)
    assert d["call"]["kind"] in ("start", "keep") and d["call"]["slot"] == "FLEX"


def test_bye_player_explains_the_constraint():
    rows = pd.concat([scrubs_rows(), pd.DataFrame([_row("unplayable", None, "addison", "Jordan Addison", "WR", None,
                                                        kick=None, reason="bye")])], ignore_index=True)
    d, _ = _decide(rows, SC_SUBMITTED, [], "g-addison", league=SCRUBS)
    assert d["call"]["kind"] == "bench" and d["call"]["headline"] == "Keep Addison out of your lineup"
    assert d["call"]["reason"] == "Addison is on a bye."
    assert d["action"] is None


def test_out_starter_leads_with_the_replacement():
    rows = dynasty_rows()
    rows = pd.concat([rows, pd.DataFrame([_row("unplayable", None, "willis", "Malik Willis", "QB", 0.0,
                                               reason="NFL injured reserve", chip="IR", report="IR")])], ignore_index=True)
    sub = dict(DY_SUBMITTED)
    del sub["rattler"]
    sub["willis"] = "SUPER_FLEX"
    d, _ = _decide(rows, sub, DY_CARDS, "g-willis")
    assert d["sleeper"]["words"] == "Sleeper · Superflex"
    assert d["call"]["headline"] == "Start Rattler in his Superflex spot"
    assert d["call"]["reason"] == "Willis is on injured reserve."
    assert any(c["in"]["name"] == "Spencer Rattler" and c["out"]["name"] == "Malik Willis" for c in d["changes"])
    assert d["action"]["kind"] == "review_changes"
    r, _ = _decide(rows, sub, DY_CARDS, "g-rattler")
    assert r["call"]["kind"] == "start" and r["call"]["slot"] == "Superflex"
    assert r["call"]["reason"].startswith("On your Sleeper bench. Start him in place of Malik Willis, who is on injured reserve")


def test_same_position_swap_single_change():
    rows = scrubs_rows(charbonnet_locked=False)            # the best lineup with Washington (16.0) at WR2 over KC
    rows = rows[~rows["sleeper_player_id"].isin(["kcc", "pwash"])]
    rows = pd.concat([rows, pd.DataFrame([_row("starter", "WR2", "pwash", "Parker Washington", "WR", 16.0, 5, margin=1.9),
                                          _row("bench", None, "kcc", "KC Concepcion", "WR", 14.1, bench_rank=1)])],
                     ignore_index=True)
    d, acts = _decide(rows, SC_SUBMITTED, [], "g-pwash", league=SCRUBS)
    assert d["call"]["kind"] == "start" and d["call"]["slot"].startswith("WR")
    assert d["call"]["reason"] == "On your Sleeper bench. Start him over KC Concepcion."
    assert len(d["changes"]) == 1 and d["action"]["label"] == "Review the change"
    assert d["comparison"]["kind"] == "same_slot" and d["comparison"]["margin"] == pytest.approx(14.1 - 16.0)
    o, _ = _decide(rows, SC_SUBMITTED, [], "g-kcc", league=SCRUBS)
    assert o["call"]["kind"] == "bench" and o["call"]["headline"] == "Bench Concepcion"
    assert o["call"]["reason"].startswith("Start Parker Washington at WR in his place")


def test_multi_slot_change_names_every_other_slot():
    d, acts = _decide(dynasty_rows(), DY_SUBMITTED, DY_CARDS, "g-wallace")
    assert d["call"]["kind"] == "start" and d["call"]["slot"] == "FLEX"
    assert d["call"]["reason"] == "On your Sleeper bench. Start him over Isaiah Likely and review the WR change."
    assert len(d["changes"]) == 2 and d["action"]["label"] == "Review both changes"


def test_late_lock_uses_the_action_lock():
    rows = dynasty_rows()
    rows.loc[rows["sleeper_player_id"].isin(["pwash", "bryant"]), "kickoff_at"] = SUN_LATE
    d, _ = _decide(rows, DY_SUBMITTED, DY_CARDS, "g-pwash")
    assert d["state"] == "open"
    # the action closes at its first unlocked kickoff among its players (Wallace / Likely at 1:00 PM)
    assert d["lock"]["words"] == "before Sun 1:00 PM ET"
    assert PD.kickoff_words(SUN_LATE) == "Sun 4:25 PM ET"


def test_other_team_never_start():
    d = PD.decide(gsis="g-x", name="Puka Nacua", position="WR", week=15, locked=False, ownership="other_team",
                  owner_team="Shake & Bake", kickoff=SUN)
    assert d["ownership"] == "other_team" and d["owner_team"] == "Shake & Bake"
    assert d["call"]["kind"] in ("none", "compare") and "Start" not in d["call"]["headline"]
    assert d["sleeper"]["known"] is False and d["action"] is None


def test_free_agent_add_only_when_evaluated():
    rows = scrubs_rows(charbonnet_locked=False)
    rl = {"kind": "free_agent_starts", "slot": "TE", "over": "LaPorta", "gain": 2.5}
    d, _ = _decide(rows, SC_SUBMITTED, [], "g-fa", league=SCRUBS, ownership="free_agent", roster_line=rl,
                   name="Brock Bowers", position="TE", proj=12.0)
    assert d["call"]["kind"] == "add" and d["call"]["headline"] == "Add Bowers and start him at TE"
    assert d["comparison"]["other"]["name"] == "Sam LaPorta" and d["comparison"]["margin"] == pytest.approx(9.5 - 12.0)
    d, _ = _decide(rows, SC_SUBMITTED, [], "g-fa", league=SCRUBS, ownership="free_agent",
                   roster_line={"kind": "free_agent"}, name="Brock Bowers", position="TE", proj=12.0)
    assert d["call"]["kind"] == "compare"
    d, _ = _decide(rows, SC_SUBMITTED, [], "g-fa", league=SCRUBS, ownership="free_agent",
                   roster_line={"kind": "free_agent_sits", "over": "Coleman"}, name="Tre Harris", position="WR", proj=7.0)
    assert d["call"]["kind"] == "compare" and d["call"]["headline"] == "Harris would not start for you"
    assert d["comparison"]["other"]["name"] == "Jonah Coleman"


def test_no_week_is_null():
    assert PD.decide(gsis="g", name="X", position="WR", week=None, locked=False, ownership="mine") is None


# ------------------------------------------------------------------------------------------------ evidence
def _games(rows):
    return pd.DataFrame([{"gsis_id": "g", "week": w, "played": True, "snaps_known": True, "offense_snaps": 50,
                          "offense_snap_pct": s, "targets": t, "carries": c, "red_zone_targets": rzt,
                          "red_zone_carries": rzc} for w, t, c, rzt, rzc, s in rows])


def test_evidence_washington_targets_up_with_projection():
    # 8 earlier games at ~6.9 targets, then 13 and 13 in weeks 10-11 (the brief's fixture); data through week 11
    earlier = [(w, t, 0, 1, 0, 0.74) for w, t in zip([1, 2, 3, 4, 5, 6, 8, 9], [6, 7, 8, 6, 7, 8, 6, 7], strict=True)]
    ev = PD.evidence(_games(earlier + [(10, 13, 0, 3, 0, 0.80), (11, 13, 0, 2, 0, 0.80)]), "WR", 12,
                     proj_row={"proj_targets": 6.9}, opponent_name="Houston", home=False)
    assert ev["through_week"] == 11 and ev["weeks_recent"] == [10, 11]
    assert ev["games_earlier"] == 8 and ev["games_recent"] == 2 and ev["stale"] is False
    assert [r["metric"] for r in ev["rows"]] == ["targets", "red_zone_touches", "snap_share"]
    t = ev["rows"][0]
    assert t["flag"] is True and t["recent"] == pytest.approx(13.0) and t["earlier"] == pytest.approx(6.875)
    assert sum(r["flag"] for r in ev["rows"]) == 1
    assert ev["headline"] == "More chances as a receiver"
    assert ev["takeaway"] == "ISAF projects 6.9 targets at Houston, well below his two-game average."
    assert ev["link"] == {"tab": "usage", "label": "See targets by game"}
    assert ev["rows"][2]["unit"] == "pct"


def test_evidence_coleman_targets_down():
    earlier = [(w, t, 12, 0, 2, 0.6) for w, t in zip([5, 6, 7, 8, 9, 10, 11], [4, 5, 4, 3, 5, 4, 4], strict=True)]
    ev = PD.evidence(_games(earlier + [(13, 1, 16, 0, 2, 0.6), (14, 1, 16, 0, 3, 0.6)]), "RB", 15,
                     proj_row={"proj_targets": 2.0, "proj_carries": 15.0}, opponent_name="Kansas City")
    assert [r["metric"] for r in ev["rows"]] == ["carries", "targets", "red_zone_touches"]
    flagged = [r for r in ev["rows"] if r["flag"]]
    assert len(flagged) == 1          # carries (+4 over a zero spread) leads in roles.LEAD for an RB
    assert ev["through_week"] == 14 and ev["stale"] is False


def test_evidence_rb_targets_down_template():
    earlier = [(w, t, 12, 0, 2, 0.6) for w, t in zip([5, 6, 7, 8, 9, 10, 11], [4, 5, 4, 3, 5, 4, 4], strict=True)]
    ev = PD.evidence(_games(earlier + [(13, 1, 12, 0, 2, 0.6), (14, 1, 12, 0, 2, 0.6)]), "RB", 15)
    assert ev["headline"] == "Fewer chances as a receiver"
    assert ev["takeaway"] == "Fewer targets leave him more reliant on rushing yards and touchdowns."
    assert [r["flag"] for r in ev["rows"]] == [False, True, False]


def test_evidence_names_a_change_its_table_has_no_row_for():
    """MR-1 (Skattebo, live 2026-12-28): a back's snaps fell and nothing in his table moved; the card's rows and its
    takeaway stay as they were, the change is sent apart."""
    earlier = [(w, 3, 15, 0, 2, s) for w, s in zip(range(3, 12), [.66, .68, .67, .66, .68, .67, .66, .68, .67], strict=True)]
    ev = PD.evidence(_games(earlier + [(14, 3, 15, 0, 2, 0.53), (15, 3, 15, 0, 2, 0.53)]), "RB", 16)
    assert not any(r["flag"] for r in ev["rows"]) and ev["headline"] is None and ev["takeaway"] is None
    b = ev["beyond"]
    assert (b["metric"], b["unit"], b["flag"]) == ("snap_share", "pct", True)
    assert b["recent"] == pytest.approx(0.53) and b["earlier"] == pytest.approx(0.67, abs=0.005)


def test_evidence_thin_sample_is_null_and_stale_is_labelled():
    assert PD.evidence(_games([(1, 5, 0, 0, 0, 0.7), (2, 6, 0, 0, 0, 0.7), (3, 9, 0, 0, 0, 0.7)]), "WR", 4) is None
    assert PD.evidence(pd.DataFrame(), "WR", 4) is None
    assert PD.evidence(_games([(1, 5, 0, 0, 0, 0.7)]), "K", 4) is None
    rows = [(w, 6, 0, 1, 0, 0.7) for w in range(1, 10)]
    rows[-1] = (9, 14, 0, 1, 0, 0.7)
    rows[-2] = (8, 14, 0, 1, 0, 0.7)
    ev = PD.evidence(_games(rows), "WR", 15)
    assert ev["stale"] is True and ev["through_week"] == 9 and ev["headline"] is None
    assert ev["takeaway"].startswith("Through Week 9")


def test_evidence_steady_has_no_flag():
    rows = [(w, 6 + (w % 2), 0, 1, 0, 0.7) for w in range(1, 11)]
    ev = PD.evidence(_games(rows), "WR", 11)
    assert not any(r["flag"] for r in ev["rows"]) and ev["headline"] is None
    assert ev["takeaway"] == "His role has held steady over his last two games."


# ------------------------------------------------------------------------------------------------ game, matchup
def test_game_block_states():
    g = {"opponent": "HOU", "is_home": False, "kickoff_at": SUN}
    assert PD.game_block(g, 15, has_schedule=True, now=SAT, opponent_name="Houston") == {
        "week": 15, "opponent": "HOU", "opponent_name": "Houston", "home": False,
        "kickoff": "2026-12-20T18:00:00+00:00", "kickoff_words": "Sun 1:00 PM ET", "state": "pre"}
    assert PD.game_block(g, 15, has_schedule=True, now=SUN_LATE, is_final=False)["state"] == "live"
    assert PD.game_block(g, 15, has_schedule=True, now=SUN_LATE, is_final=True)["state"] == "final"
    assert PD.game_block(None, 15, has_schedule=True, now=SAT)["state"] == "bye"
    assert PD.game_block(None, None, has_schedule=True, now=SAT) is None


def test_matchup_line():
    mev = {"opponent": "HOU", "opponent_name": "Houston",
           "history": {"rank_most": 19, "n": 32, "scoring": "League of Scrubs scoring", "through_week": 14}}
    m = PD.matchup_line(mev, "WR")
    assert m["words"] == "Houston allows the 19th-most fantasy points to WRs."
    assert m["basis"] == "League of Scrubs scoring (reference)" and m["rank"] == 19
    assert PD.matchup_line(None, "WR") is None and PD.matchup_line(mev, "K") is None


# ------------------------------------------------------------------------------------------------ the glue (stubbed reads)
def test_decision_block_glue_reads_my_week_service(monkeypatch):
    from types import SimpleNamespace

    from league_lab_api import availability as AVL
    from league_lab_api import player as P
    rows = dynasty_rows()
    monkeypatch.setattr(AVL, "roster_context", lambda *a, **k: SimpleNamespace(
        rows=rows, checked_at="2026-12-20T01:35:45Z", as_of_build="2026-12-20T09:00:00Z"))
    monkeypatch.setattr(M, "submitted_lineup", lambda *a, **k: {"starters": dict(DY_SUBMITTED), "order": list(DY_SUBMITTED),
                                                                 "source": "provider", "fetched_at": "2026-12-20T02:00:00+00:00"})
    monkeypatch.setattr(M, "cards_from_rows", lambda *a, **k: (None, [dict(c) for c in DY_CARDS]))
    card = {"week": 15, "season": 2026, "rostered_by_roster_id": 12, "player_name": "Parker Washington",
            "position": "WR", "locked": False, "proj_points": 11.04, "game": {"kickoff": SUN.isoformat()},
            "roster_line": {"kind": "starter", "slot": "WR2"}, "availability": None}
    d = P.decision_block(DYNASTY, "g-pwash", 12, card, house=True)
    assert d["call"]["headline"] == "Start Washington at WR2"
    assert d["source"] == {"at": "2026-12-20T02:00:00+00:00", "revision": "2026-12-20T09:00:00Z"}
    assert d["action"]["href"] == f"/?league={DYNASTY}&team=12"
    # another team's viewer: no roster read at all, never "start"
    o = P.decision_block(DYNASTY, "g-pwash", 3, {**card, "roster_line": {"kind": "other_team", "team": "Shake & Bake"}},
                         house=True)
    assert o["ownership"] == "other_team" and o["call"]["kind"] == "none"
    assert P.decision_block(DYNASTY, "g-pwash", 12, {**card, "week": None}, house=True) is None


def test_overview_blocks_glue(monkeypatch):
    from league_lab_api import player as P
    from league_lab_api import player_decision as PDm

    games = _games([(w, 6, 0, 1, 0, 0.74) for w in range(1, 10)] + [(10, 13, 0, 3, 0, 0.8), (11, 13, 0, 2, 0, 0.8)])

    def fake_query(sql, params=None):
        if "fct_player_game" in sql:
            return games
        if "dim_game" in sql:
            return pd.DataFrame([{"is_final": False}])
        raise AssertionError(sql)
    monkeypatch.setattr(P, "query", fake_query)
    monkeypatch.setattr(P, "league_row", lambda lid: pd.Series({"scoring_label": "PPR"}))
    monkeypatch.setattr(P.clock, "now", lambda: SAT)
    p = pd.Series({"ppg": 16.9, "league_games": 10, "team": "JAX"})
    proj = pd.DataFrame([{"proj_points": 11.04, "p25": 5.0, "p75": 16.0, "proj_targets": 6.9}])
    game = pd.DataFrame([{"week": 12, "kickoff_at": SUN, "is_home": False, "opponent": "HOU", "opp_rank": 19}])
    mev = {"opponent": "HOU", "opponent_name": "Houston", "history": {"rank_most": 19, "n": 32, "scoring": "X scoring"}}
    out = P.overview_blocks(DYNASTY, "g", p, "WR", 2026, 12, proj, game, game, mev, od=None, od_ppg=None, sits=False,
                            locked=False)
    assert out["forecast"] == PDm.forecast({"proj_points": 11.04, "p25": 5.0, "p75": 16.0}, season_ppg=16.9,
                                           season_games=10, scoring="PPR")
    assert out["game"]["opponent_name"] == "Houston" and out["game"]["state"] == "pre"
    assert out["matchup_line"]["words"] == "Houston allows the 19th-most fantasy points to WRs."
    assert out["evidence"]["takeaway"] == "ISAF projects 6.9 targets at Houston, well below his two-game average."

    def broken(sql, params=None):
        raise RuntimeError("db down")
    monkeypatch.setattr(P, "query", broken)
    out = P.overview_blocks(DYNASTY, "g", p, "WR", 2026, 12, proj, game, game, mev, od=None, od_ppg=None, sits=False,
                            locked=True)
    assert out["evidence"] is None and out["forecast"] is not None   # never fatal
    assert out["game"]["state"] == "live"                                # no final flag read: live, not guessed final
