"""WK-A (ISAF "My Week refresh", brief § A): My Week fixture variants for web/e2e/week/week.spec.ts.

The two bases are GET /api/my-week answers recorded from production on 2026-12-19 (week 15, a Saturday: one of each
lineup's players had played, the Sunday 1 PM kickoff still open):
    base_dyn_playoff.json      Forever Unclean Dynasty, team 12 (Shake & Bake): playoff quarterfinal, two linked swaps,
                               a coin flip settled by an injury tiebreak, a locked TE
    base_los_consolation.json  League of Scrubs, team 2: consolation bracket, one swap and one toss-up at QB

Every variant below is the base with a few fields changed the way the API would send them (field names and shapes from
api/league_lab_api/myweek.py); nothing is invented outside those shapes. Run from web/:  python3 fixtures/week/make_week_fixtures.py
"""

import copy
import json
from pathlib import Path

HERE = Path(__file__).parent
DYN = json.loads((HERE / "base_dyn_playoff.json").read_text())
LOS = json.loads((HERE / "base_los_consolation.json").read_text())


def clone(d):
    return copy.deepcopy(d)


def unmark(rows):
    """The recommended rows with no provider comparison (as `recommend` sends them when nothing differs)."""
    for r in rows:
        for k in ("now_in", "now_words"):
            r.pop(k, None)


def pre_kickoff(d, basis="Each side's best lineup by our projections."):
    m = d["matchup"]
    w = d["win"]
    m["state"] = "before"
    m["basis"] = basis
    m["mine"] = d["lineup_value"]
    m["theirs"] = d["opponent"]["lineup_value"]
    m["line"] = m["line"].split(":")[0] + f": you project {round(m['mine'])}, they project {round(m['theirs'])}."
    for k in ("n_played", "opp_n_played", "n_started", "opp_n_started"):
        w[k] = 0
    w["played_words"] = None
    for r in d["recommended"]["rows"] + d["lineup_full"] + d["lineup"]:
        if "locked" in (r.get("flag") or ""):
            r["flag"] = ""
    return d


variants: dict[str, dict] = {}

# --- the two recorded states, as recorded
variants["dyn_playoff"] = clone(DYN)
variants["los_consolation"] = clone(LOS)

# --- before kickoff (no game started): projections only, the chance shown
d = pre_kickoff(clone(DYN))
variants["dyn_prekickoff"] = d

# --- linked swaps with two different locks: the earliest affected lock leads (Sat 4:30 PM ET before Sun 1:00 PM ET)
d = clone(DYN)
a = d["actions"][0]
first = copy.deepcopy(a)
first.update({"action": "Start [Washington](/player/00-0038606) at WR in place of [Bryant](/player/00-0040134).",
              "reason": "The change is worth about 1.2 more projected points this week.", "gain": 1.2,
              "start": [x for x in a["start"] if x["key"] == "9487"], "sit": [x for x in a["sit"] if x["key"] == "12492"],
              "lock": {"kickoff": "2026-12-19T21:30:00+00:00", "words": "before Sat 4:30 PM ET"}, "slots": ["WR2"], "cards": [2],
              "news": [n for n in a["news"] if n["gsis_id"] == "00-0038606"], "sleeper_lean": None})
a.update({"start": [x for x in a["start"] if x["key"] != "9487"], "sit": [x for x in a["sit"] if x["key"] != "12492"],
          "gain": 1.2, "slots": ["RB2"], "slot_label": "RB2", "cards": [0, 1],
          "news": [n for n in a["news"] if n["gsis_id"] != "00-0038606"]})
d["actions"] = [first, a]
variants["dyn_two_locks"] = d

# --- the submitted lineup unknown (the provider did not answer): no provider comparison anywhere
d = clone(DYN)
rec = d["recommended"]
rec.update({"known": False, "changes": None, "words": None})
unmark(rec["rows"])
for a in d["actions"]:
    a.update({"submitted": None, "submitted_words": None})
variants["dyn_unknown_submitted"] = d

# --- no odds for this league yet: the chance hidden, the totals kept
d = clone(DYN)
d["win"].update({"p": None, "percent": None, "words": None, "side": None, "line": None, "note": "no range for this league yet"})
d["matchup"]["chance"] = None
variants["dyn_no_odds"] = d

# --- the week is final: final points, no chance, no lock, nothing to decide
d = clone(DYN)
d["matchup"].update({"state": "final", "line": "Week 15 vs **Chillen wit Mahomes**: 131.4 to 118.2.", "basis": "Points scored: every starter on both sides has played.",
                     "chance": None, "mine": 131.42, "theirs": 118.18})
d["win"].update({"p": None, "percent": None, "words": None, "mine": 131.42, "theirs": 118.18, "n_played": 8, "opp_n_played": 8,
                 "n_started": 8, "opp_n_started": 8, "played_words": "8 of your 8 have played, 8 of theirs"})
d["actions"], d["more_actions"], d["review"], d["swaps"], d["next_lock"] = [], [], [], [], None
d["set_line"] = None
unmark(d["recommended"]["rows"])
d["recommended"].update({"changes": 0, "words": "Matches your Sleeper lineup."})
variants["dyn_final"] = d

# --- a playoff bye: no opponent, no odds, no countdown
d = clone(DYN)
d["context"].update({"bye": True, "label": "Playoff bye", "bracket_round": 1})
d["opponent"], d["matchup"], d["win"] = None, None, None
d["summary"] = "**Shake & Bake** · 7-7, #5 in the league"
variants["dyn_bye"] = d

# --- no recommended moves, the submitted lineup known: one quiet "Lineup set"; a monitoring toss-up kept
d = clone(LOS)
d["actions"], d["more_actions"], d["swaps"] = [], [], []
unmark(d["recommended"]["rows"])
d["recommended"].update({"changes": 0, "words": "Matches your Sleeper lineup."})
rv = d["review"][0]
rv["start"], rv["other"] = rv["other"], rv["start"]  # the submitted lineup already starts Mahomes (ours)
rv["words"] = "[Mahomes](/player/00-0033873) or [Love](/player/00-0036264) at QB: a coin flip, 0.2 points apart; your lineup has [Mahomes](/player/00-0033873) — no clear upgrade."
d["set_line"] = "Your lineup is set — nothing to change."
variants["los_no_moves"] = d

# --- no moves and the submitted lineup unknown: never "Lineup set"
d = clone(variants["los_no_moves"])
d["recommended"].update({"known": False, "changes": None, "words": None})
d["review"] = []
variants["los_no_moves_unknown"] = d

# --- a tie: the only difference is a toss-up (0.0 points apart) and the matchup itself is level at 50%
d = clone(LOS)
d["actions"], d["more_actions"] = [], []
for r in d["recommended"]["rows"]:
    if r["slot"] == "FLEX2":
        r.pop("now_in", None)
        r.pop("now_words", None)
d["recommended"].update({"changes": 1, "words": "1 change from your Sleeper lineup."})
d["review"][0].update({"margin": 0.0, "words": "[Mahomes](/player/00-0033873) or [Love](/player/00-0036264) at QB: a coin flip, level by the projection; your lineup has [Love](/player/00-0036264) — no clear upgrade."})
d["win"].update({"p": 0.5, "percent": 50, "words": "a coin flip", "side": "even", "mine": 118.0, "theirs": 118.0})
d["matchup"].update({"mine": 118.0, "theirs": 118.0, "chance": "This week is a coin flip: 50%."})
variants["los_tie"] = d

# --- a postponed game: the affected change has no lock time (the API sends none), so no countdown is shown
d = clone(LOS)
for a in d["actions"]:
    a["lock"] = None
d["next_lock"] = None
for r in d["recommended"]["rows"]:
    if r["slot"] == "FLEX2":
        r["flag"] = "Game postponed"
variants["los_postponed"] = d

# --- the regular season (standings, not a bracket): the playoff field size, waiver help, no wrap-up
d = pre_kickoff(clone(LOS))
d["context"].update({"phase": "regular", "label": "5th of 10 · 4 playoff spots", "source": "standings", "bracket": None, "eliminated": False,
                     "bracket_round": None, "trade_deadline": {"week": 11, "state": "open", "words": "Trade deadline: week 11"}})
d["week"] = 9
variants["los_regular"] = d

# --- the offseason: no week, no odds, no countdown; the long-term tools lead
d = clone(DYN)
d.update({"week": None, "opponent": None, "matchup": None, "win": None, "actions": [], "review": [], "recommended": None, "cards": [],
          "lineup": [], "next_lock": None, "notice": "The 2026 season is over. The 2027 season's lineups open in September."})
d["context"].update({"phase": "offseason", "label": None, "source": "season", "bracket": None, "season_over": True})
variants["dyn_offseason"] = d
d = clone(LOS)
d.update({"week": None, "opponent": None, "matchup": None, "win": None, "actions": [], "review": [], "recommended": None, "cards": [],
          "lineup": [], "next_lock": None, "notice": "The 2026 season is over. The 2027 season's lineups open in September."})
d["context"].update({"phase": "offseason", "label": None, "source": "season", "bracket": None, "season_over": True})
variants["los_offseason"] = d

# --- long names: a long team name, a long opponent name (320 px must not scroll sideways)
d = clone(DYN)
d["team_name"] = "The Extraordinarily Long-Named Shake & Bake Dynasty Club"
d["opponent"]["team_name"] = "Chillen wit Mahomes and the Overtime Dynasty"
variants["dyn_long_names"] = d

# --- review fixes (week-fix) ---------------------------------------------------------------------------------------
# no proposed lineup yet (the nightly has not written one): `recommended` null, no cards, the API's notice; no edit link
# (the provider link is optional) while the "never changes your lineup" line still shows
d = clone(DYN)
d.update({"recommended": None, "cards": [], "actions": [], "more_actions": [], "review": [], "swaps": [], "lineup": [], "next_lock": None,
          "set_line": None, "edit_link": None, "league_line": "",
          "notice": "Lineup decisions unavailable: no proposed lineup for week 15 yet (the nightly refresh writes it)."})
variants["dyn_no_proposal"] = d

# nobody on the bench can play: a proposal whose submitted lineup is known and matches, no calls, the API's notice
d = clone(variants["los_no_moves"])
d.update({"cards": [], "review": [], "notice": "No lineup calls this week: nobody on your bench can play (byes, injuries)."})
variants["los_no_bench"] = d

# a locked swap row that also carries an injury: both the lock and the reason beside the player
d = clone(DYN)
for r in d["recommended"]["rows"]:
    if r["slot"] == "WR2":
        r["flag"] = "Questionable · locked (game started)"
variants["dyn_locked_injury"] = d

# no matchup and no bye: Sleeper did not answer the matchups call (`opponent_note`) — never "No opponent this week"
d = clone(DYN)
d["opponent"], d["matchup"], d["win"] = None, None, None
d["opponent_note"] = "sleeper_unavailable"
variants["dyn_nomatch"] = d

for name, body in variants.items():
    (HERE / f"{name}.json").write_text(json.dumps(body, indent=1, ensure_ascii=False) + "\n")
print(f"{len(variants)} variants: {', '.join(variants)}")
