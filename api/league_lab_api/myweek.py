"""My Week (Home's "My week" block) as JSON.

Same numbers and words as `app/Home.py`:
* the week: `cards.decision_week(season)` (= `ui.current_week`, the one week rule);
* the lineup: ONE call to `cards.lineup_rows` (LINEUP_SQL: `mart_lineup_recommendation` + `ops.lineups`);
* the cards: `cards.decisions(rows)` for the numbers and `cards.decision_cards(...)` run through the Streamlit
  stand-in for the text (so a wording change in cards.py shows up here unchanged);
* `cards.league_line`, `cards.lineup_frame` (the four-column table) and `cards.howto_cards` (captured);
* the record / opponent line and the movers query are inline in Home.py, so they are copied here verbatim
  (marked below) — the parity test in tests/test_parity.py compares them with the rendered page.
"""

from __future__ import annotations

import functools
import math
import re

import pandas as pd

from . import availability
from .applib import blocks, capture, cards, links, ui
from .db import query
from .settings import APP_NAME


class NotFound(LookupError):
    pass


class SeasonOver(NotFound):
    """The league has no week left to decide (its final is played): the sentence is the answer, not a missing league."""


def _num(v) -> float | None:
    if v is None:
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(f) else f


def _str(v) -> str | None:
    return v if isinstance(v, str) and v else None


def leagues() -> list[dict]:
    df = ui.current_leagues()
    return [{"league_id": r.league_id, "league_name": r.league_name, "season": int(r.season),
             "scoring_label": _str(r.scoring_label), "is_reference_league": bool(r.is_reference_league)}
            for r in df.itertuples()]


def league_row(league_id: str) -> pd.Series:
    df = ui.current_leagues()
    row = df[df["league_id"] == league_id]
    if row.empty:
        raise NotFound(f"no current-season league {league_id}")
    return row.iloc[0]


def rosters(league_id: str) -> list[dict]:
    league_row(league_id)
    # copied from lib/ui.py perspective() (the team picker's options)
    members = query(
        """select roster_id, team_name, manager_name from analytics.dim_league_member
               where league_id = %s order by team_name""",
        (league_id,),
    )
    return [{"roster_id": int(r.roster_id), "team_name": r.team_name, "manager_name": _str(r.manager_name)}
            for r in members.itertuples()]


def _lineup_row(r: pd.Series) -> dict:
    out = {"role": r["role"], "slot": r["slot"], "player_name": _str(r.get("player_name")),
           "gsis_id": _str(r.get("gsis_id")), "position": _str(r.get("position")),
           "value": _num(r.get("value")), "margin": _num(r.get("margin")), "flag": _str(r.get("flag")) or "",
           "key": _str(r.get("sleeper_player_id"))}        # PO (I-E): the roster key the actions use (IX-4: recommend)
    # ---- I0-A: the availability overlay's chip (OUT / DOUBTFUL / IR) and its reason ("Out (ankle) · ESPN, Oct 2 2:35 PM ET")
    if _str(r.get("chip")):
        out["flag"], out["reason"] = r["chip"], _str(r.get("why"))
    # ---- end I0-A
    out.update(no_projection_fields(r))                                                             # ---- IG-1
    return out


# ---- IG-1 (Wave I-G, AGENTS.md rule 5 "unknown is not zero"): a player with no projection row (the solver's
# `value_source = 'unvalued'`: no projection this week, a K / DEF with no value yet) is carried at 0 by the solver and was
# sent as `value: 0.0` ("0.00" on the screen: Jacobs on GoodGameBuddy's bench). The API sends `null` and says why; the
# lineup total says how many starters it counts at 0 (`n_unvalued`). INTERFACES.md § IG-1.
UNVALUED = "unvalued"
NO_PROJECTION = "no projection"


def unvalued(r) -> bool:
    """A lineup row with no projection (the solver's source `unvalued`)."""
    return _str(r.get("value_source")) == UNVALUED


def no_projection_fields(r) -> dict:
    """`value` / `margin` null and `no_projection` true for a row with no projection; `no_projection` false otherwise."""
    if not unvalued(r):
        return {"no_projection": False}
    return {"value": None, "margin": None, "no_projection": True}


def n_unvalued(rows: pd.DataFrame | None) -> int:
    """Starters with no projection (counted as 0 in the lineup total) — ops.lineup_totals.n_unvalued's rule on the rows
    the screen shows (the overlay may have re-solved them)."""
    if rows is None or rows.empty or "value_source" not in rows:
        return 0
    st = rows[(rows["role"] == "starter") & ~rows.get("is_empty_slot", pd.Series(False, index=rows.index)).fillna(False).astype(bool)]
    return int((st["value_source"] == UNVALUED).sum())


def unvalued_words(n: int) -> str | None:
    """The lineup total's caveat when it counts a starter with no projection as 0."""
    if not n:
        return None
    return (f"{n} starter{'s have' if n > 1 else ' has'} no projection and {'count' if n > 1 else 'counts'} as 0 in "
            f"this total.")
# ---- end IG-1


HEADSHOT_SQL = "select gsis_id, headshot_url from analytics.dim_player where gsis_id = any(%s)"    # IA-1


def lineup(rows: pd.DataFrame) -> tuple[list[dict], list[dict]]:
    """(the four-column table: cards.lineup_frame, the full list: + bench and can't-play rows, as
    cards.lineup_table(full=True) builds them — that function draws the table itself, so its six lines are mirrored)."""
    if rows is None or rows.empty:
        return [], []
    lu = cards.lineup_frame(rows)
    short = [_lineup_row(r) for _, r in lu.iterrows()]
    # ---- IF-4 (the decision-quality review's table: '"Margin" repeats an entire projection when no eligible reserve
    # exists'): each starter's margin names its comparator — the bench player who would come in (cards.alternative, the
    # cards' own rule) or "no eligible reserve" (the slot would be empty: the margin is his whole projection)
    for x, i in zip(short, lu.index, strict=True):
        x.update(margin_comparator(rows.loc[i], rows))               # the row as the rows hold it (its own slot code)
        if x.get("no_projection"):                                    # ---- IG-1: no projection, no margin to name
            x.update({"margin": None, "margin_vs": None, "margin_words": ""})
    # ---- end IF-4
    # ---- IA-1: the headshot and the NFL team on every row (the player card unit's small size in the slot list)
    ids = sorted({str(g) for g in rows["gsis_id"].dropna()})
    heads = query(HEADSHOT_SQL, (ids,)) if ids else pd.DataFrame()
    face = dict(zip(heads["gsis_id"], heads["headshot_url"], strict=False)) if not heads.empty else {}
    # ---- end IA-1
    rest = rows[rows["role"] != "starter"].copy()
    if not rest.empty:
        rest["slot"] = rest.apply(lambda r: f"Bench {int(r['bench_rank'])}" if r["role"] == "bench" and pd.notna(r["bench_rank"])
                                  else cards.no_slot_or_cant(r.get("reason")), axis=1)     # ---- IC-2: "No slot"
        rest["flag"] = rest.apply(lambda r: r["reason"] if r["role"] == "unplayable" else ("locked (game started)" if r["locked_now"]
                                  else cards._flag(r["report_status"])), axis=1)
    full = short + [_lineup_row(r) for _, r in rest.iterrows()]
    for x in full:                                  # ---- IG-1: the console's flag (cards.no_projection_blank), mirrored
        if x.get("no_projection"):
            x["flag"] = NO_PROJECTION if not x["flag"] or x["flag"] == NO_PROJECTION else f"{x['flag']} · {NO_PROJECTION}"
    # ---- IA-1
    team_of = {str(r["gsis_id"]): _str(r.get("team")) for _, r in rows.iterrows() if _str(r.get("gsis_id"))}
    for x in full:
        x["headshot_url"] = _str(face.get(x["gsis_id"])) if x["gsis_id"] else None
        x["team"] = team_of.get(x["gsis_id"]) if x["gsis_id"] else None
    # ---- end IA-1
    # ---- IC-2: a team unit (MFL's team QB / kicker) or a defense has no gsis id: its team from its own row
    team_no_id = {_str(r.get("player_name")): _str(r.get("team")) for _, r in rows.iterrows()
                  if not _str(r.get("gsis_id")) and _str(r.get("player_name"))}
    for x in full:
        if not x["gsis_id"] and x["player_name"]:
            x["team"] = team_no_id.get(x["player_name"])
    # ---- end IC-2
    # ---- IS-2 (Wave I-S): the reason beside the zero — a player the one definition leaves out this week (the stored
    # board already carries his 0) shows his status, its source and date ("IR (knee - acl) · Sleeper, Sep 28"),
    # never a bare 0; the overlay's own chip and reason, when it set one, stay
    from . import league_gate as LG
    gate = LG.blocks([x["gsis_id"] for x in full if x.get("gsis_id")])
    for x in full:
        n = LG.note(gate.get(x["gsis_id"])) if x.get("gsis_id") else None
        x["sits"] = bool(n and n["sits"])
        if n and n["sits"]:
            x["reason"] = x.get("reason") or n["why"]
            x["flag"] = x["flag"] or (n["status"] or "")
    # ---- end IS-2
    return short, full


def my_week(league_id: str, roster_id: int) -> dict:
    lrow = league_row(league_id)
    season = int(lrow["season"])
    members = query("""select roster_id, team_name, manager_name from analytics.dim_league_member
               where league_id = %s order by team_name""", (league_id,))
    me = members[members["roster_id"] == int(roster_id)]
    if me.empty:
        raise NotFound(f"no team {roster_id} in league {league_id}")
    me = me.iloc[0]
    week = cards.decision_week(season)
    out: dict = {"league_id": league_id, "league_name": lrow["league_name"], "season": season,
                 "scoring_label": _str(lrow["scoring_label"]), "roster_id": int(roster_id),
                 "team_name": me["team_name"], "manager_name": _str(me["manager_name"]), "week": week,
                 "record": None, "opponent": None, "source": "database", "summary": f"**{me['team_name']}**", "league_line": "",
                 "cards": [], "notice": None, "lineup": [], "lineup_full": [], "howto": None, "movers": []}
    # ---- MW-2: where the team stands (the bracket's round, else rank and field size, else nothing) and the league kind
    from . import week_context
    out["context"] = week_context.load(league_id, int(roster_id), week)
    out["league_type"] = out["context"]["league_type"]
    # ---- end MW-2
    if week is None:
        out["notice"] = "The regular season is over: no lineup decisions left."
        return out
    # ---- copied from app/Home.py (the record and the opponent)
    prof = query(
        """select wins, losses, standing from analytics.mart_league_manager_profile where league_id = %s and roster_id = %s""",
        (league_id, roster_id),
    )
    opp = query(
        """select o.team_name as opponent from analytics.fct_league_matchup m
               left join analytics.dim_league_member o on o.league_id = m.league_id and o.roster_id = m.opponent_roster_id
               where m.league_id = %s and m.roster_id = %s and m.week = %s""",
        (league_id, roster_id, week),
    )
    # ---- I0-A + IB-0: the roster's context (the nightly's rows + the availability overlay, re-solved when a status
    # changed since the build) - the same rows Waivers, Team, the player card and the trade board read
    ctx = availability.roster_context(league_id, int(roster_id), week, house=True)
    rows, out["availability"] = ctx.rows, ctx.meta
    # ---- end I0-A + IB-0
    bits = [f"**{me['team_name']}**"]
    if not prof.empty and pd.notna(prof.iloc[0]["wins"]):
        r = prof.iloc[0]
        out["record"] = {"wins": int(r["wins"]), "losses": int(r["losses"]), "standing": int(r["standing"])}
        bits.append(f"{int(r['wins'])}-{int(r['losses'])}, #{int(r['standing'])} in the league")
    if not opp.empty and isinstance(opp.iloc[0]["opponent"], str):
        bits.append(f"week {week} vs **{opp.iloc[0]['opponent']}**")
    out["summary"] = " · ".join(bits)
    # ---- end of the copy
    out["opponent"] = opponent(league_id, int(roster_id), season, week)
    if not rows.empty:
        out["league_line"] = cards.league_line(league_id, roster_id, week, rows)
        lv = rows.loc[rows["role"] == "starter", "lineup_value"].dropna()
        out["lineup_value"] = None if lv.empty else float(lv.iloc[0])
    out["n_unvalued"] = n_unvalued(rows)                                                                   # ---- IG-1
    out["unvalued_words"] = unvalued_words(out["n_unvalued"])                                              # ---- IG-1
    # the cards: numbers from decisions(), text from decision_cards() as drawn
    cur = current_starters(league_id, int(roster_id), house=True)                                         # IB-0
    out["notice"], out["cards"] = cards_from_rows(league_id, roster_id, week, season, rows, current=cur)
    out.update(build_actions(rows, out["cards"], cur, league_id))                                          # ---- IE-1
    out.update({"edit_link": edit_link(league_id), "nothing_submitted": NOTHING_SUBMITTED})               # ---- IE-1
    out["changed"] = what_changed(ctx.meta, rows, cur)                                                     # ---- IF-4
    out["clocks"] = clocks(ctx.meta, out["changed"])                                                      # ---- II-4
    out["lineup"], out["lineup_full"] = lineup(rows)
    # ---- IX-4: the swaps go into the recommended lineup (`finish`), no "the call above keeps …" flag on the rows
    out["howto"] = howto()
    # ---- copied from app/Home.py (Movers on your roster)
    mv = query(
        """select t.gsis_id, t.player_name, t.position, t.tags, t.momentum
                   from analytics.mart_player_trend_tags t
                   join analytics.mart_player_availability a on a.gsis_id = t.gsis_id and a.league_id = %s
                   where t.season = %s and a.rostered_by_roster_id = %s and t.opportunity_trend in ('rising', 'falling')
                   order by abs(t.momentum) desc limit 9""",
        (league_id, season, roster_id),
    )
    out["movers"] = [{"gsis_id": _str(r.gsis_id), "player_name": r.player_name, "position": r.position,
                      "tags": _str(r.tags), "momentum": _num(r.momentum)} for r in mv.itertuples()]
    out["win"] = win(league_id, int(roster_id), season, week, rows, out["opponent"], house=True)          # ---- IH-3
    return finish(out, rows, cur)                                                                          # ---- IX-4


LINEUP_TOTAL_SQL = """select lineup_value from ops.lineup_totals
                       where league_id = %s and season = %s and week = %s and roster_id = %s and not is_realised
                       order by run_at desc limit 1"""
MATCHUP_DB_SQL = """select m.opponent_roster_id as roster_id, o.team_name, o.manager_name, m.matchup_id
                    from analytics.fct_league_matchup m
                    left join analytics.dim_league_member o on o.league_id = m.league_id and o.roster_id = m.opponent_roster_id
                    where m.league_id = %s and m.roster_id = %s and m.week = %s and m.opponent_roster_id is not null"""


def opponent(league_id: str, roster_id: int, season: int, week: int) -> dict | None:
    """Plan F3: the week's opponent {roster_id, team_name, manager, lineup_value} for a house league. Who: Sleeper's
    matchups call (cached 5 minutes), else the nightly's fct_league_matchup (Sleeper down / our budget spent);
    names from dim_league_member; lineup_value = the opponent's best lineup the nightly solved (ops.lineup_totals,
    the number mart_lineup_recommendation shows him). None when the week has no matchup."""
    from .ondemand import opponent_safe
    opp, _ = opponent_safe(league_id, roster_id, week, solve=False)
    if opp is None:
        m = query(MATCHUP_DB_SQL, (league_id, roster_id, week))
        if m.empty:
            return None
        opp = {"roster_id": int(m.iloc[0]["roster_id"]), "matchup_id": int(m.iloc[0]["matchup_id"])}
    mem = query("select team_name, manager_name from analytics.dim_league_member where league_id = %s and roster_id = %s",
                (league_id, int(opp["roster_id"])))
    lv = query(LINEUP_TOTAL_SQL, (league_id, int(season), int(week), int(opp["roster_id"])))
    # ---- IB-0: the opponent's total through the same overlay (his context), the nightly's total when he has no rows
    octx = availability.roster_context(league_id, int(opp["roster_id"]), week, house=True)
    total = octx.lineup_value if octx is not None and octx.lineup_value is not None else (
        None if lv.empty else _num(lv.iloc[0]["lineup_value"]))
    # ---- end IB-0
    return {"roster_id": int(opp["roster_id"]),
            "team_name": _str(mem.iloc[0]["team_name"]) if not mem.empty else opp.get("team_name"),
            "manager": _str(mem.iloc[0]["manager_name"]) if not mem.empty else opp.get("manager"),
            "matchup_id": opp.get("matchup_id"),
            "lineup_value": total,
            "changes": octx.changes if octx is not None else []}                                   # IB-0


# ---- JW-1: the slot the card's other player would actually take. A card is keyed by the starter's slot (RB2), but when
# that starter sits the lineup can reshuffle: an RB slides from FLEX into RB2 and a receiver comes off the bench into
# FLEX. The card said "RB2 · Coleman or Wallace" (Andrew, 2026-12-19: "a WR in my RB2 slot"); it now carries where the
# other player goes (`alt_slot`) and the slide in words (`chain_words`), so the page never seats a WR at RB2.
def _alt_seat(d) -> dict:
    slot = _str(d.get("slot"))
    chain = d.get("chain")
    chain = chain if isinstance(chain, list) else []
    enters = next((c for c in chain if isinstance(c, dict) and c.get("kind") == "enters"), None)
    alt_slot = _str(enters.get("to_slot")) if enters else _str(d.get("mover_slot"))
    if not alt_slot or alt_slot == slot:
        return {"alt_slot": slot if _str(d.get("alt_name")) else None, "alt_slot_label": None, "chain_words": None}
    words = _str(d.get("chain_words"))
    if not words and _str(d.get("mover_name")):
        words = (f"{d['mover_name']} moves to {cards.slot_label(slot)}; "
                 f"{d.get('alt_name')} comes in at {cards.slot_label(alt_slot)}")
    return {"alt_slot": alt_slot, "alt_slot_label": cards.slot_label(alt_slot), "chain_words": words}
# ---- end JW-1


def cards_from_rows(league_id: str, roster_id: int, week: int, season: int, rows: pd.DataFrame,
                    current: dict[str, str] | None = None) -> tuple[str | None, list[dict]]:
    """(the notice line, the cards) for a lineup frame in `cards.lineup_rows`' shape: the numbers from
    `cards.decisions(rows)`, the text from `cards.decision_cards(..., rows=rows)` as drawn. Shared by the database
    path (`my_week`) and the on-demand path (`ondemand.my_week`), which builds the same frame without the marts.
    IB-0: ``current`` = the roster's lineup in Sleeper now ({Sleeper id: slot}): each card's ``status`` (change / set /
    close) and ``strength`` come from `cards.decisions` (the column `cards.SLEEPER_STARTER` on a copy of the rows)."""
    if current is not None and not rows.empty:                                                   # ---- IB-0
        rows = rows.assign(**{cards.SLEEPER_STARTER: rows["sleeper_player_id"].map(lambda s: isinstance(s, str) and s in current)})
    dec = cards.decisions(rows, 3) if not rows.empty else pd.DataFrame()
    drawn_dec, calls = capture(cards.decision_cards, league_id, roster_id, week, season, rows=rows)
    # ---- IA-1: the card's reason sentence, as its own field too (the same words as its second block)
    whys = list(drawn_dec["why"]) if isinstance(drawn_dec, pd.DataFrame) and "why" in drawn_dec else []
    # ---- end IA-1
    drawn: list[list[tuple]] = []
    loose: list[tuple] = []
    cur: list[tuple] | None = None
    for c in calls:
        if c[0] == "container":
            cur = []
        elif c[0] == "end" and cur is not None:
            drawn.append(cur)
            cur = None
        elif cur is not None:
            cur.append(c)
        else:
            loose.append(c)
    notices = [b["text"] for b in blocks(loose) if b["kind"] in ("info", "warning", "markdown", "caption")]
    ties = list(drawn_dec["tiebreak"]) if isinstance(drawn_dec, pd.DataFrame) and "tiebreak" in drawn_dec else []  # IE-1
    # ---- IF-4: IF-3's flag (cards.decision_cards' column `matchup_uncertain`; absent = False)
    mus = list(drawn_dec["matchup_uncertain"]) if isinstance(drawn_dec, pd.DataFrame) and "matchup_uncertain" in drawn_dec else []
    # ---- end IF-4
    out = []
    for i, (_, d) in enumerate(dec.iterrows()):
        out.append({
            "slot": d["slot"], "slot_label": cards.slot_label(d["slot"]),
            "gsis_id": _str(d["gsis_id"]), "player_name": d["player_name"], "value": _num(d["value"]),
            "alt_gsis_id": _str(d["alt_gsis_id"]), "alt_name": _str(d["alt_name"]),
            "alt_value": None if _str(d.get("alt_value_source")) == UNVALUED else _num(d["alt_value"]),   # ---- IG-1
            "margin": _num(d["margin"]), "verdict": d["verdict"], "how": d["how"],
            "p_win": _num(d.get("p_win")),
            "why": links(whys[i]) if i < len(whys) and whys[i] else None,     # ---- IA-1
            # ---- IB-0: the call's status (change / set / close; None when Sleeper's lineup is unknown), its strength
            # (clear / lean / coin flip) and who of the two Sleeper starts now
            "status": _str(d.get("status")), "strength": _str(d.get("strength")),
            "in_sleeper_lineup": None if current is None else {"player": bool(d.get("sleeper_starter")),
                                                               "alt": bool(d.get("alt_sleeper_starter"))},
            "blocks": blocks(drawn[i]) if i < len(drawn) else [],
        })
        # ---- IE-1: the two players' roster keys (Sleeper id / MFL key) and the coin flip's tiebreaker as data
        tb = ties[i] if i < len(ties) and isinstance(ties[i], dict) else None
        out[-1].update({"key": _str(d.get("sleeper_player_id")), "alt_key": _str(d.get("alt_sleeper_player_id")),
                        "tiebreak": None if tb is None else {"kind": tb["kind"], "pick": tb["pick"], "side": tb["side"]},
                        "action": None})
        # ---- end IE-1
        out[-1]["matchup_uncertain"] = i < len(mus) and _num(mus[i]) is not None and bool(mus[i])              # IF-4
        out[-1].update(_alt_seat(d))                                                                           # JW-1
    return (notices[0] if notices else None), out


# ---- IE-1 (Wave I-E, the casual-user review § "make the default experience a weekly action list"): My Week's first
# layer. At most three actions, the most urgent first: a change the submitted lineup needs before the next kickoff, then
# a close call (a status breaks the tie), then (the web adds it from /api/waivers' `home_action`) a claim that changes
# this week's starters. Cards that share a player are ONE action ("Keep Addison and Nabers ahead of McConkey for now");
# a clear / lean call the submitted lineup already follows is not an action (the `set_line` says so); a difference
# under ACTION_MIN_GAIN projected points with nobody hurt is not one either. No number moves: the projections, the
# lineup and the cards are the ones below; an action only names who starts and what the submitted lineup still needs.
ACTION_MIN_GAIN = 0.5
MAX_ACTIONS = 3
NOTHING_SUBMITTED = f"{APP_NAME} never changes your lineup or claims; it tells you what to do in your league's app."
SET_ALL = "Your lineup is set — nothing to change."
# ---- IF-4 (the decision-quality review § Priority 4: "No clear upgrade" is more accurate than "nothing to change" when a
# close call exists): the rest is "set" (no tail), and "No clear upgrade elsewhere" when the review lines are shown
SET_REST = "The rest of your lineup is set."
SET_ELSEWHERE = "No clear upgrade elsewhere."
MAX_REVIEW = 3
# ---- end IF-4
CANT_WORDS = {"OUT": "is out", "IR": "is on injured reserve", "PUP": "is on the PUP list", "SUS": "is suspended",
              "DOUBTFUL": "is doubtful", "BYE": "is on a bye"}
# ---- IN-5: the lineup build's own reasons (lineup.py: who cannot play) in a manager's words, not "can't play (IR slot)"
REASON_WORDS = {"ir slot": "is in your IR slot", "taxi squad": "is on your taxi squad", "nfl injured reserve":
                "is on injured reserve", "no nfl team": "has no NFL team", "game started (bench)":
                "is locked on your bench (his game has started)", "out": "is out", "doubtful": "is doubtful"}


def platform_name(league_id: str) -> str:
    from league_lab import platforms
    return platforms.provider_short(league_id)       # ---- IK-3: "ESPN" / "Yahoo" too (was MFL | Sleeper)


def edit_link(league_id: str, league: dict | None = None) -> dict:
    """Where the manager changes his lineup: MFL's lineup page on the league's own host (`league["mfl"]["url"]` =
    `<host>/<year>/home/<id>` → `<host>/<year>/options?L=<id>&O=02`, MFL's "Submit lineup"), Sleeper's league."""
    name = platform_name(league_id)
    if name == "MFL":
        lid = str(league_id).split(":", 1)[-1]
        home = str(((league or {}).get("mfl") or {}).get("url") or "")
        base = home.rsplit("/home/", 1)[0] if "/home/" in home else ""
        url = f"{base}/options?L={lid}&O=02" if base else f"https://www.myfantasyleague.com/{ui.current_season()}/home/{lid}"
    elif name in ("ESPN", "Yahoo"):                  # ---- IK-3: the league's own page (the adapter's `url`)
        from league_lab import platforms
        p = platforms.provider_of(league_id)
        url = str(((league or {}).get(p) or {}).get("url") or "") or (
            f"https://fantasy.espn.com/football/league?leagueId={platforms.espn_id(league_id)}" if p == "espn"
            else f"https://football.fantasysports.yahoo.com/f1/{platforms.yahoo_key(league_id).rsplit('.', 1)[-1]}")
    else:
        url = f"https://sleeper.com/leagues/{league_id}"
    return {"label": f"Open {name} to edit your lineup", "url": url, "platform": name}


def lock_words(ts) -> str | None:
    """'before Sun 1:00 PM ET' for a kickoff (UTC)."""
    if ts is None or (not isinstance(ts, str) and pd.isna(ts)):
        return None
    t = pd.Timestamp(ts)
    t = (t.tz_localize("UTC") if t.tzinfo is None else t).tz_convert("America/New_York")
    return f"before {t:%a} {t.hour % 12 or 12}:{t:%M} {'AM' if t.hour < 12 else 'PM'} ET"


def _and(xs: list[str]) -> str:
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " and " + xs[-1] if xs else ""


# ---- IN-5 (Wave I-N, Andrew's morning of 2026-10-06: "Start Kelce out of your lineup" — what does that mean?): the
# slot chain for the pairing, and a starting spot nobody on the roster can fill as an action of its own
POSITION_WORDS = {"QB": "quarterback", "RB": "running back", "WR": "wide receiver", "TE": "tight end", "K": "kicker",
                  "DEF": "defense", "TMQB": "team quarterback", "TMPK": "team kicker"}
WAIVER_POSITIONS = ("QB", "RB", "WR", "TE", "K", "DEF")     # the positions Waivers reads from ?position=
OPEN_WORDS_MAX = 4                                          # players named in an open spot's sentence


def _or(xs: list[str]) -> str:
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " or " + xs[-1] if xs else ""


def _slot_elig(code) -> frozenset[str] | None:
    """The positions a submitted slot code admits; None when the code says nothing (any position: the house path's
    fallback sends "")."""
    if not isinstance(code, str) or not code.strip():
        return None
    return _elig_of(code.strip().upper())


@functools.lru_cache(maxsize=256)
def _elig_of(c: str) -> frozenset[str] | None:
    e = cards.slot_elig(cards._PART.get(c) or c)
    return e or None


# ---- IN-5 fix (reviewer L3): the slot-chain search is bounded. A lineup with more starting slots than this pairs by
# direct eligibility only (the out's own slot admits the incoming player); real leagues start 8-20 players
MAX_CHAIN_SLOTS = 24
MAX_HALL_CLASSES = 10            # position kinds in one check (QB RB WR TE K DEF TMQB TMPK + "any"); more: the matching


def fits_positions(positions: list[str], slots: list, memo: dict | None = None) -> bool:
    """Players of these positions ("*" = unknown, any slot) each take a different slot of ``slots`` (slot codes).
    Players of one position are interchangeable, so Hall's condition over the position kinds decides it exactly: every
    set of kinds has at least as many slots open to it as players. Memoised per (positions, slots) multiset."""
    if len(positions) > len(slots):
        return False
    key = (tuple(sorted(positions)), tuple(sorted(str(x or "") for x in slots)))
    if memo is not None and key in memo:
        return memo[key]
    need: dict[str, int] = {}
    for p in positions:
        need[p] = need.get(p, 0) + 1
    eligs = [_slot_elig(x) for x in slots]
    kinds = list(need)
    if len(kinds) > MAX_HALL_CLASSES:
        ok = _match(positions, eligs)
    else:
        ok = True
        for mask in range(1, 1 << len(kinds)):
            sel = [kinds[b] for b in range(len(kinds)) if mask >> b & 1]
            demand = sum(need[k] for k in sel)
            supply = sum(1 for e in eligs if e is None or "*" in sel or any(k in e for k in sel))
            if demand > supply:
                ok = False
                break
    if memo is not None:
        memo[key] = ok
    return ok


def _match(positions: list[str], eligs: list) -> bool:
    """The plain bipartite matching (augmenting paths): every position its own slot."""
    match: dict[int, int] = {}

    def place(n: int, seen: set[int]) -> bool:
        p = positions[n]
        for j, e in enumerate(eligs):
            if j in seen or (e is not None and p != "*" and p not in e):
                continue
            seen.add(j)
            if j not in match or place(match[j], seen):
                match[j] = n
                return True
        return False
    return all(place(n, set()) for n in range(len(positions)))


def fits(keys: list[str], slots: list, pos_of, memo: dict | None = None) -> bool:
    """Every player of ``keys`` takes a different slot of ``slots`` (slot codes; a code that says nothing takes anyone;
    a player of unknown position goes anywhere): the lineup is legal by positions, whatever slides where."""
    return fits_positions([pos_of(k) or "*" for k in keys], slots, memo)
def pair_moves(ins: list[str], outs: list[str], current: dict[str, str], pos_of) -> list[tuple[str | None, str | None]]:
    """(incoming, outgoing) pairs, in the outs' order: each out takes the first incoming player his own slot admits,
    else (up to MAX_CHAIN_SLOTS starting slots) the first the slot chain admits — the submitted lineup with the swap made
    still fits its slots, one memoised check per position — else nobody; the incoming players left over pair with
    nobody (an open spot in the submitted lineup)."""
    ins = list(ins)
    now_in = list(current or {})
    slot_list = [current[k] for k in now_in]
    chain, memo = len(slot_list) <= MAX_CHAIN_SLOTS, {}

    def by_chain(o: str) -> str | None:
        # ---- IT-3: a starter whose position is unknown (he left the roster but is still in the submitted lineup —
        # IO-4's case; or the stale fixture lineup on a later week's board) keeps HIS slot: he is not a wildcard the
        # chain may slide into the out's slot. As a wildcard he "filled" the quarterback spot, so a receiver came out
        # paired "in place of" Mahomes at WR2 while Mahomes was on a bye (the PO's QA, Wave I-S).
        keep = [k for k in now_in if k != o]
        rest = [pos_of(k) for k in keep if pos_of(k)]
        slots = list(slot_list)
        for k in keep:
            if not pos_of(k) and (current or {}).get(k, "") in slots:
                slots.remove((current or {}).get(k, ""))
        # ---- end IT-3
        tried: dict[str, bool] = {}
        for i in ins:
            p = pos_of(i) or "*"
            if p not in tried:
                tried[p] = fits_positions([*rest, p], slots, memo)
            if tried[p]:
                return i
        return None
    pairs: list[tuple[str | None, str | None]] = []
    for o in outs:
        ok = _slot_elig((current or {}).get(o))
        pick = next((i for i in ins if ok is None or pos_of(i) is None or pos_of(i) in ok), None) or (
            by_chain(o) if chain else None)
        if pick is not None:
            ins.remove(pick)
            now_in = [pick if k == o else k for k in now_in]
        pairs.append((pick, o))
    return pairs + [(i, None) for i in ins]
# ---- end IN-5 fix


# ---- ISAF build review 2026-12-19 §1 (illegal lineup slot assignments): the recommended lineup is the best lineup with
# the injury tiebreaks applied, and a tiebreak may swap across positions (a WR for an RB through the slot chain). The
# incoming player used to inherit the outgoing player's slot (Harrison Wallace III, a WR, at RB2 on Forever Unclean
# Dynasty's week 15). Now the FINAL player set is placed on the lineup's slots by a matching (`assign_lineup`): locks fixed,
# each player in a slot his position may fill, the submitted / best slot kept where it can be; a swap no legal placement
# admits is dropped. The submitted lineup is compared slot type by slot type (`slot_diff`: RB1/RB2 or FLEX1/FLEX2 are
# one pool), and the actions, the table's "In Sleeper now" marks and the change count all read that one result.
def _slot_name(label: str | None) -> str | None:
    """A slot label as the rows carry it (`lineup_slots` makes a repeated label unique with "#n")."""
    return label.split("#", 1)[0] if isinstance(label, str) else label


def _slot_code(slot, slot_type) -> str:
    """A starting slot's type code: the row's slot_type, else its label without the trailing number ("RB2" -> "RB")."""
    t = _str(slot_type)
    if t:
        return t.upper()
    return re.sub(r"\d+$", "", str(slot or "")).upper()


def lineup_slots(rows: pd.DataFrame | None) -> list[tuple[str, str, str | None]]:
    """(label, type code, the best lineup's key there | None for an open slot) per starting slot, in the rows' order
    (`cards.lineup_frame`'s, so `out["lineup"]`'s)."""
    if rows is None or rows.empty:
        return []
    out, seen = [], set()
    for n, r in enumerate(rows[rows["role"] == "starter"].to_dict("records")):
        label = _str(r.get("slot")) or f"SLOT{n + 1}"
        if label in seen:                                  # labels are the matching's slot ids: never two alike
            label = f"{label}#{n + 1}"
        seen.add(label)
        key = None if bool(r.get("is_empty_slot")) else _str(r.get("sleeper_player_id"))
        out.append((label, _slot_code(r.get("slot"), r.get("slot_type")), key))
    return out


def _fits_slot(pos: str | None, code: str) -> bool:
    e = _slot_elig(code)
    return e is None or pos is None or pos in e


def assign_lineup(slots: list[tuple[str, str, str | None]], keys: list[str], pos_of, *, fixed: dict[str, str],
                  prefer_code: dict[str, str] | None = None, prefer_label: dict[str, str] | None = None) -> dict[str, str] | None:
    """{key: slot label} placing every one of ``keys`` on a different slot his position may fill, ``fixed`` players
    (locked: their game has started) on their own slot; None when no placement exists. Placement keeps, in order: the
    player's best-lineup slot when it is of his submitted type, a slot of his submitted type (``prefer_code``: the
    provider's slot codes), his best-lineup slot (``prefer_label``), then the shortest chain of moves (a breadth-first
    augmenting path: the fewest teammates slide)."""
    if len(set(keys)) != len(keys) or len(keys) > len(slots):
        return None
    code = {lab: c for lab, c, _ in slots}
    order = [lab for lab, _, _ in slots]
    prefer_code, prefer_label = prefer_code or {}, prefer_label or {}
    at: dict[str, str] = {}
    taken: dict[str, str] = {}

    def put(k: str, lab: str) -> None:
        at[k], taken[lab] = lab, k
    for k, lab in fixed.items():
        if k in keys:
            if lab not in code or lab in taken:
                return None
            put(k, lab)
    todo = [k for k in keys if k not in at]

    def ok(k: str, lab: str) -> bool:
        return _fits_slot(pos_of(k), code[lab])
    for k in todo:                                          # his best slot, when it is of his submitted type
        lab = prefer_label.get(k)
        if lab in code and lab not in taken and prefer_code.get(k) and code[lab] == prefer_code[k] and ok(k, lab):
            put(k, lab)
    for k in todo:                                          # a slot of his submitted type
        c = prefer_code.get(k)
        if k in at or not c:
            continue
        lab = next((x for x in order if x not in taken and code[x] == c and ok(k, x)), None)
        if lab is not None:
            put(k, lab)
    for k in todo:                                          # his best-lineup slot
        lab = prefer_label.get(k)
        if k not in at and lab in code and lab not in taken and ok(k, lab):
            put(k, lab)
    for k in todo:                                          # the shortest chain
        if k in at:
            continue
        prev: dict[str, str] = {}
        queue, seen_k, done = [k], {k}, None
        while queue and done is None:
            x = queue.pop(0)
            for lab in order:
                if lab in prev or not ok(x, lab):
                    continue
                occ = taken.get(lab)
                if occ is not None and occ in fixed:
                    continue
                prev[lab] = x
                if occ is None:
                    done = lab
                    break
                if occ not in seen_k:
                    seen_k.add(occ)
                    queue.append(occ)
        if done is None:
            return None
        lab = done
        while True:
            px = prev[lab]
            old = at.get(px)
            put(px, lab)
            if px == k:
                break
            lab = old
    return at


def legal_lineup(assign: dict[str, str], slots: list[tuple[str, str, str | None]], pos_of, fixed: dict[str, str]) -> bool:
    """Every placed player on a real slot his position may fill (a locked one on his own slot), no slot used twice."""
    code = {lab: c for lab, c, _ in slots}
    if len(set(assign.values())) != len(assign):
        return False
    for k, lab in assign.items():
        if lab not in code:
            return False
        if k in fixed:
            if fixed[k] != lab:
                return False
        elif not _fits_slot(pos_of(k), code[lab]):
            return False
    return all(assign.get(k) == lab for k, lab in fixed.items() if k in assign)


def final_lineup(rows: pd.DataFrame | None, swaps: list[tuple[str, str]], current: dict[str, str] | None
                 ) -> tuple[dict[str, str] | None, list[tuple[str, str]], list[tuple[str, str, str | None]]]:
    """(the final lineup {key: slot label}, the swaps applied (incoming, outgoing), the slots). The best lineup's
    players, then each swap in turn when a legal placement admits it (else dropped: the last legal lineup stands).
    None for the lineup when even the best lineup has no legal placement (its own slots are then kept)."""
    slots = lineup_slots(rows)
    if not slots:
        return None, [], slots
    recs = {_str(r.get("sleeper_player_id")): r for r in rows.to_dict("records") if _str(r.get("sleeper_player_id"))}

    def pos_of(k):
        return _str((recs.get(k) or {}).get("position"))

    def locked(k) -> bool:
        return bool((recs.get(k) or {}).get("locked_now"))
    best = {k: lab for lab, _, k in slots if k}
    fixed = {k: lab for k, lab in best.items() if locked(k)}
    prefer = {k: str(c).upper() for k, c in (current or {}).items() if _str(c)}
    keys = list(best)
    assign = assign_lineup(slots, keys, pos_of, fixed=fixed, prefer_code=prefer, prefer_label=best)
    if assign is None or not legal_lineup(assign, slots, pos_of, fixed):
        return None, [], slots
    applied: list[tuple[str, str]] = []
    for i, o in swaps:
        if not i or not o or o not in keys or i in keys or i not in recs or locked(o) or locked(i):
            continue
        trial = [i if k == o else k for k in keys]
        a = assign_lineup(slots, trial, pos_of, fixed=fixed, prefer_code=prefer, prefer_label=best)
        if a is None or not legal_lineup(a, slots, pos_of, fixed):
            continue                                        # no legal placement: the suggestion is dropped
        keys, assign = trial, a
        applied.append((i, o))
    return assign, applied, slots


def slot_diff(assign: dict[str, str], slots: list[tuple[str, str, str | None]], current: dict[str, str] | None,
              val=None) -> list[tuple[str | None, str | None]] | None:
    """The final lineup against the submitted one, slot type by slot type (the slots of one type are one pool: RB1 and
    RB2 interchangeable): one (in the final lineup, in the submitted lineup) pair per slot that differs. None when the
    submitted lineup's slots are not known (a code that says nothing: the house path's fallback) or name a type the
    lineup does not have."""
    if current is None:
        return None
    codes = [c for _, c, _ in slots]
    cur = {k: str(c or "").upper() for k, c in current.items()}
    if any(not c or c not in codes for c in cur.values()):
        return None
    val = val or (lambda k: 0.0)
    pos = {lab: n for n, (lab, _, _) in enumerate(slots)}
    code_of = {lab: c for lab, c, _ in slots}
    final = set(assign)
    pairs: list[tuple[str | None, str | None]] = []
    for c in dict.fromkeys(codes):
        f = [k for k in assign if code_of[assign[k]] == c]
        s = [k for k, cc in cur.items() if cc == c]
        ins = sorted((k for k in f if k not in s), key=lambda k: (k in cur, pos[assign[k]]))
        outs = sorted((k for k in s if k not in f), key=lambda k: (k in final, -val(k), k))
        n = max(len(ins), len(outs))
        pairs += [(ins[j] if j < len(ins) else None, outs[j] if j < len(outs) else None) for j in range(n)]
    return pairs


def move_pairs(ins: list[str], outs: list[str], current: dict[str, str] | None, final_at: dict[str, str] | None,
               slots: list[tuple[str, str, str | None]], info: dict[str, dict], val) -> list[tuple[str | None, str | None]]:
    """The actions' (incoming, outgoing) pairs: first an incoming player and an outgoing one in a slot of the same type
    (the slot-by-slot comparison: Sanders for Gordon at RB, Wallace for Likely at FLEX), then IN-5's pairing
    (`pair_moves`: direct eligibility, else the slot chain) for the rest, on the submitted lineup with those swaps made."""
    ins, outs = list(ins), list(outs)
    direct: list[tuple[str | None, str | None]] = []
    sd = slot_diff(final_at, slots, current, val) if final_at else None
    for i, o in sd or []:
        if i in ins and o in outs:
            direct.append((i, o))
            ins.remove(i)
            outs.remove(o)
    cur = dict(current or {})
    for i, o in direct:
        cur[i] = cur.pop(o)
    rest = pair_moves(ins, outs, cur, lambda k: _str((info.get(k) or {}).get("position"))) if ins or outs else []
    return direct + rest
# ---- end ISAF §1


def open_deadline(rows: pd.DataFrame) -> pd.Timestamp | None:
    """When to fill an open spot by: the kickoff most of the roster's games still to start share (the main slate —
    Sunday 1:00 PM ET in a normal week; the earliest of them on a tie). None when no game of the roster is left."""
    if rows is None or rows.empty or "kickoff_at" not in rows:
        return None
    count: dict[pd.Timestamp, int] = {}
    for r in rows.to_dict("records"):
        k = r.get("kickoff_at")
        if k is None or (not isinstance(k, str) and pd.isna(k)) or bool(r.get("locked_now")) or bool(r.get("kicked_off")):
            continue
        t = pd.Timestamp(k)
        t = t.tz_localize("UTC") if t.tzinfo is None else t.tz_convert("UTC")
        count[t] = count.get(t, 0) + 1
    if not count:
        return None
    return min(count, key=lambda t: (-count[t], t))


def _are(words: str, n: int) -> str:
    """'is on a bye' for one player, 'are on a bye' for two."""
    return ("are " + words[3:]) if n > 1 and words.startswith("is ") else words


def _spot_words(slot_type: str, elig: frozenset[str] | None) -> tuple[str, str, str | None]:
    """(the spot's name, what to add, the Waivers position) for an open slot type: ("quarterback", "a quarterback",
    "QB"); a flex: ("FLEX", "a running back, wide receiver or tight end", None)."""
    if elig and len(elig) == 1:
        p = next(iter(elig))
        w = POSITION_WORDS.get(p, p)
        return w, f"a {w}", p if p in WAIVER_POSITIONS else None
    label = re.sub(r"\s*\d+$", "", cards.slot_label(slot_type)) or slot_type
    order = list(POSITION_WORDS)
    what = _or([POSITION_WORDS.get(p, p) for p in sorted(elig or [], key=lambda p: (order.index(p) if p in order else 99, p))])
    return label, (f"a {what}" if what else "a player for it"), None


def open_spots(rows: pd.DataFrame, info: dict[str, dict], pairs: list[tuple[str | None, str | None]],
               sub: set[str] | None, pname: str, *, name, plain, cant_words, val, plays) -> list[dict]:
    """One action per open starting spot type (the best lineup leaves the slot empty: nobody on the roster can fill it),
    in the IE-1 action shape plus ``open_slot`` {slot_type, slots, position, words, players (the outs of the submitted
    lineup it takes over), named}; ``href`` = Waivers at that position. Counted with the roster alerts (kind
    ``change``), never phrased as "Start"."""
    if rows is None or rows.empty or "is_empty_slot" not in rows:
        return []
    empty = rows[(rows["role"] == "starter") & rows["is_empty_slot"].fillna(False).astype(bool)]
    if empty.empty:
        return []
    by_type: dict[str, list[str]] = {}
    for r in empty.to_dict("records"):
        label = _str(r.get("slot")) or ""
        t = _str(r.get("slot_type")) or re.sub(r"\d+$", "", label)
        if t:
            by_type.setdefault(t.upper(), []).append(label or t)
    unpaired = [o for i, o in pairs if i is None and o is not None and not plays(o)]
    deadline = open_deadline(rows)
    lock = None if deadline is None else {"kickoff": deadline.isoformat(), "words": lock_words(deadline)}
    used: set[str] = set()
    out = []
    for t, labels in by_type.items():
        elig = _slot_elig(t)
        word, what, pos = _spot_words(t, elig)
        n = len(labels)
        cant = sorted((k for k in info if not plays(k) and k not in used                  # who the lineup has first
                       and (elig is None or _str((info.get(k) or {}).get("position")) in elig)),
                      key=lambda k: (k not in (sub or ()), -val(k), plain(k)))
        used.update(cant)
        mine = [o for o in unpaired if o in cant]
        groups: dict[str, list[str]] = {}
        for k in cant[:OPEN_WORDS_MAX]:
            groups.setdefault(cant_words(k), []).append(k)
        why = _and([f"{_and([name(k) for k in ks])} {_are(w, len(ks))}" for w, ks in groups.items()])
        if len(cant) > OPEN_WORDS_MAX:
            why += f"; {len(cant) - OPEN_WORDS_MAX} more can't play"
        spot = f"Your {word} spot is open" if n == 1 else f"Your {n} {word} spots are open"
        add = (f"Add {what}" if n == 1 else f"Add {n} {word}s" if pos else f"Add {n} players for them")
        when = lock["words"] if lock else "before his game kicks off"
        action = f"{spot}: {why or 'nobody on your roster can play there this week'}. {add} {when}."
        reason = f"Nobody else on your roster can play {word} this week." if cant else ""
        if mine:
            still = _and([plain(k) for k in mine])
            reason += (f" {still} {'is' if len(mine) == 1 else 'are'} still in your {pname} lineup: start the player you add "
                       f"in {'his' if len(mine) == 1 else 'their'} place.")
        out.append({"kind": "change", "urgency": 1, "action": action, "reason": reason.strip(),
                    "start": [], "sit": [{"key": k, "name": plain(k), "link": name(k)} for k in mine],
                    "submitted": None if sub is None else False,
                    "submitted_words": f"Nothing is claimed from here: add {what if n == 1 else 'them'} in {pname}.",
                    "lock": lock, "cards": [], "gain": None,
                    "href": f"/waivers?position={pos}" if pos else "/waivers",
                    "href_label": f"Find {what} on Waivers" if n == 1 else "Find them on Waivers",
                    "slots": labels, "slot_label": " · ".join(cards.slot_label(s) for s in labels),
                    "open_slot": {"slot_type": t, "slots": labels, "position": pos, "words": word, "players": mine,
                                  "named": cant},
                    "_lock_players": [],               # an open spot is worth a whole starter: first among same-time actions
                    "_order": (1, deadline if deadline is not None else pd.Timestamp.max.tz_localize("UTC"), -1e9)})
    return out


def _order_key(o: tuple) -> tuple:
    """An action's order (urgency, the first kickoff, -gain) with the kickoff as one comparable type: the rows may carry
    it as a timestamp, a datetime or ISO text, an open spot's deadline is a timestamp."""
    t = pd.Timestamp(o[1])
    return (o[0], t.tz_localize("UTC") if t.tzinfo is None else t.tz_convert("UTC"), o[2])


def more_words(more: list[dict]) -> str:
    """The set line when more actions wait than the three shown: "1 more roster alert: the lineup below shows every
    slot." / "2 more roster alerts and 1 close call: …"."""
    a = sum(1 for x in more if x.get("kind") == "change")
    c = len(more) - a
    bits = ([f"{a} more roster alert{'s' if a != 1 else ''}"] if a else []) + (
        [f"{c} {'more ' if not a else ''}close call{'s' if c != 1 else ''}"] if c else [])
    return f"{_and(bits)}: the lineup below shows every slot."
# ---- end IN-5


# ---- IO-4 (Wave I-O): two players, one last name. My Week names a player by his last name; when another player on
# the roster shares it (Andrew's Malik and Parker Washington) the sentence says "M. Washington" — the collision is
# ``cards.display_name``'s (the one roster-aware rule), the form is the first initial; a first initial both share
# keeps the full name. Every name in an action comes from the roster's rows, so a collision "in that sentence" is a
# collision on the roster. And a submitted lineup can hold a player who has left the roster: never "Take player no
# longer on your roster out of your lineup" — one roster alert per such spot, in words a manager can act on.
TEAM_UNITS = ("DEF", "TMQB", "TMPK", "TMDEF")
GONE_NAME = "a player no longer on your roster"
GONE_WORDS = "A player in your {pname} lineup is no longer on your roster — set that spot again."


def short_name(full: str | None, position: str | None, roster) -> str:
    """'Washington' alone on the roster; 'M. Washington' when Parker Washington is on it too (``cards.display_name``
    decides); 'Malik Washington' if a second Washington shares the initial; a defense or team unit keeps its name."""
    if not isinstance(full, str) or not full.strip():
        return ""
    full = full.strip()
    if position in TEAM_UNITS:
        return full
    short = cards.last_name(full, position)
    if short == full or cards.display_name(full, roster, position) == short:
        return short
    first = full.split()[0]
    twins = [o.strip() for o in (list(roster) if roster is not None else []) if isinstance(o, str) and o.strip()
             and o.strip() != full and cards.last_name(o.strip()).lower() == short.lower()]
    if any(o.split()[0][:1].lower() == first[:1].lower() for o in twins):
        return full
    return f"{first[0]}. {short}"


def gone_actions(gone: list[str], pairs: list[tuple[str | None, str | None]], current: dict[str, str] | None,
                 info: dict[str, dict], pname: str, *, name, plain, locked) -> tuple[list[dict], list]:
    """One roster alert per submitted spot whose player has left the roster (a key of the submitted lineup with no
    roster row). An incoming player of the best lineup left without a spot (paired with nobody) and allowed in that
    slot is named as the one to put there; he is taken out of ``pairs``. Returns (actions, pairs)."""
    pairs = list(pairs)
    out = []
    for o in gone:
        slot = _str((current or {}).get(o)) or ""
        ok = _slot_elig(slot) if slot else None
        fill = next((p for p in pairs if p[1] is None and p[0] is not None
                     and (ok is None or _str((info.get(p[0]) or {}).get("position")) in ok)), None)
        if fill is not None:
            pairs.remove(fill)
        i = fill[0] if fill else None
        kick = (info.get(i) or {}).get("kickoff_at") if i else None
        kick = None if kick is None or (not isinstance(kick, str) and pd.isna(kick)) or (i and locked(i)) else kick
        label = re.sub(r"\s*\d+$", "", cards.slot_label(slot)) if slot else ""
        reason = (f"Our lineup starts {name(i)} there{f' (your {label} spot)' if label else ''}." if i else
                  f"Start someone from your bench there{f' (your {label} spot)' if label else ''}, or add a player.")
        out.append({"kind": "change", "urgency": 1, "action": GONE_WORDS.format(pname=pname), "reason": reason,
                    "start": [{"key": i, "name": plain(i), "link": name(i)}] if i else [], "sit": [],
                    "submitted": False, "submitted_words": f"Not in your {pname} lineup yet: set that spot in {pname}.",
                    "lock": None if kick is None else {"kickoff": pd.Timestamp(kick).isoformat(), "words": lock_words(kick)},
                    "cards": [], "gain": None, "href": None, "gone": True,
                    "slots": [slot] if slot else [], "slot_label": cards.slot_label(slot) if slot else "",
                    "_lock_players": [plain(i)] if i else [],
                    "_order": (1, pd.Timestamp(kick) if kick is not None else pd.Timestamp.max.tz_localize("UTC"), -1e8)})
    return out, pairs
# ---- end IO-4


def build_actions(rows: pd.DataFrame, cards_out: list[dict], current: dict[str, str] | None, league_id: str) -> dict:
    """{actions, set_line, next_lock, platform_name} from the lineup rows, the cards (`cards_from_rows`, with their
    IE-1 `key` / `alt_key` / `tiebreak`) and the submitted lineup ({key: slot}; None = unknown). Marks each card's
    `action` (the index of the action it explains)."""
    pname = platform_name(league_id)
    res: dict = {"actions": [], "set_line": None, "next_lock": None, "platform_name": pname,
                 "review": []}                                                              # ---- IF-4
    if rows is None or rows.empty:
        return res
    info: dict[str, dict] = {}
    for r in rows.to_dict("records"):
        k = _str(r.get("sleeper_player_id"))
        if k and r.get("role") in ("starter", "bench", "unplayable") and not r.get("is_empty_slot"):
            info[k] = r
    best = [k for k, r in info.items() if r["role"] == "starter"]

    def val(k) -> float:
        return _num((info.get(k) or {}).get("value")) or 0.0

    def plays(k) -> bool:
        return k in info and info[k]["role"] != "unplayable"

    def locked(k) -> bool:
        return bool((info.get(k) or {}).get("locked_now"))

    def status(k) -> str | None:
        r = info.get(k) or {}
        s = _str(r.get("chip")) or cards._flag(r.get("report_status"))
        return s or None

    roster = [n for n in rows["player_name"] if isinstance(n, str)] if "player_name" in rows else []   # ---- IO-4

    def name(k, short=True) -> str:
        r = info.get(k)
        if r is None:                                                   # ---- IO-4: never "player no longer on …"
            return GONE_NAME
        full = _str(r.get("player_name")) or "a player"
        n = short_name(full, r.get("position"), roster) if short else full          # ---- IO-4: "M. Washington"
        g = _str(r.get("gsis_id"))
        return f"[{n}](/player/{g})" if g else n

    def plain(k) -> str:
        r = info.get(k)
        if r is None:                                                   # ---- IO-4
            return GONE_NAME
        return short_name(_str(r.get("player_name")) or "a player", r.get("position"), roster)   # ---- IO-4

    def cant_words(k) -> str:
        r = info.get(k) or {}
        s = (_str(r.get("chip")) or _str(r.get("report_status")) or "").upper()
        why = str(r.get("reason") or "").lower()
        if s not in CANT_WORDS and why in REASON_WORDS:                 # ---- IN-5: the build's reason in words
            return REASON_WORDS[why]
        # ---- JA-4: the fallback as a sentence (was "can't play (<reason>)")
        from .decisions import BECAUSE, because_words
        raw = str(r.get("reason") or s.lower() or "")
        tail = f"because {because_words(raw)}" if raw.lower() in BECAUSE else (f": {raw}" if raw else "")
        return CANT_WORDS.get("BYE" if why == "bye" else s, f"cannot play this week{(" " + tail) if tail.startswith("because") else tail}")

    # the groups: cards that share a player (union-find over the keys); the submitted lineup's differences join them
    parent: dict[str, str] = {}

    def find(x: str) -> str:
        while parent.setdefault(x, x) != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: str | None, b: str | None) -> None:
        if a and b:
            parent[find(a)] = find(b)
        elif a or b:
            find(a or b)
    for c in cards_out:
        union(c.get("key"), c.get("alt_key"))
    # the suggested lineup: the best lineup, except where a coin flip's tiebreaker is an injury (the healthy one starts:
    # "McConkey's questionable status breaks the tie") - the card already says "Go with Addison"
    suggested, swapped = set(best), set()
    res["swaps"] = []           # PO (I-E): the lineup table says the same as the call (IX-4: recommend)
    want: list[tuple[str, str]] = []
    for c in cards_out:
        tb = c.get("tiebreak") or {}
        if tb.get("kind") == "injury" and tb.get("side") == "alt" and c.get("alt_key") and c.get("key") in suggested \
                and c["alt_key"] not in suggested and plays(c["alt_key"]) and not locked(c["key"]) \
                and not locked(c["alt_key"]) and (c["alt_key"], c["key"]) not in want \
                and c["key"] not in {o for _, o in want} and c["alt_key"] not in {i for i, _ in want}:
            want.append((c["alt_key"], c["key"]))
    # ---- ISAF §1: a swap goes in only when the final player set has a legal placement (locks kept); the final lineup's
    # slots name where each player starts in the actions ("Wallace at FLEX"), as the table shows him
    final_at, applied, slots = final_lineup(rows, want, current)
    for i, o in applied:
        suggested.discard(o)
        suggested.add(i)
        swapped.add(i)
        res["swaps"].append({"in": i, "in_name": plain(i), "out": o, "out_name": plain(o), "status": status(o)})
    slot_at = final_at or {k: _str(info[k].get("slot")) for k in best}
    # ---- end ISAF §1
    known = current is not None
    sub = set(current or {})
    if known and best and not (sub & set(info)):
        # nothing of this roster is in the submitted lineup (a new week MFL has no lineup for yet): ONE action, not eight
        kicks = [info[k].get("kickoff_at") for k in best if not locked(k) and info[k].get("kickoff_at") is not None
                 and not pd.isna(info[k].get("kickoff_at"))]
        first = min(kicks) if kicks else None
        lock = None if first is None else {"kickoff": pd.Timestamp(first).isoformat(), "words": lock_words(first)}
        res["actions"] = [{"kind": "change", "urgency": 1, "slots": [], "slot_label": "",
                           "action": f"Set your {pname} lineup: nothing is in it for this week yet.",
                           "reason": "Start the lineup below (the best one by our projection) before the first kickoff.",
                           "start": [{"key": k, "name": plain(k), "link": name(k)} for k in best], "sit": [],
                           "submitted": False, "submitted_words": f"Not in your {pname} lineup yet: set it in {pname}.",
                           "lock": lock, "cards": list(range(len(cards_out))), "gain": None, "href": None}]
        for c in cards_out:
            c["action"] = 0
        res["next_lock"] = None if lock is None else {**lock, "players": []}
        return res
    pairs: list[tuple[str | None, str | None]] = []
    gone: list[str] = []                                                # ---- IO-4
    if known:
        ins = sorted((k for k in suggested if k not in sub and not locked(k)), key=lambda k: (-val(k), k))
        outs = sorted((k for k in sub if k not in suggested and not locked(k)), key=lambda k: (plays(k), val(k), k))
        gone = [k for k in outs if k not in info]                       # ---- IO-4: left the roster, still in the lineup
        outs = [k for k in outs if k in info]                           # ---- IO-4
        # ---- IN-5 (Wave I-N): an incoming player replaces only an outgoing one he can legally replace — at once (the
        # out's own slot admits him) or through the slot chain the solver uses (the submitted lineup with the swap made
        # still fits its slots: an RB slides from FLEX to RB, the WR takes FLEX). Never a receiver "in place of" a
        # quarterback (Andrew's morning, 2026-10-06): an out nobody can replace stays unpaired (an open spot, below).
        pairs = move_pairs(ins, outs, current, final_at, slots, info, val)                       # ---- IN-5, ISAF §1
    # ---- IN-5: a starting spot nobody on the roster can fill (the best lineup leaves it empty) is ONE action of its own,
    # never "Start …": "Your quarterback spot is open: Mahomes and Young are on a bye. Add a quarterback before Sun
    # 1:00 PM ET." An out of the submitted lineup who cannot play and whose position that spot takes belongs to it
    opens = open_spots(rows, info, pairs if known else [], sub if known else None, pname,
                       name=name, plain=plain, cant_words=cant_words, val=val, plays=plays)
    taken = {k for a in opens for k in a["open_slot"]["players"]}
    pairs = [p for p in pairs if not (p[0] is None and p[1] in taken)]
    if known and gone:                                                  # ---- IO-4: once per spot
        gone_acts, pairs = gone_actions(gone, pairs, current, info, pname, name=name, plain=plain, locked=locked)
        opens = opens + gone_acts
        taken |= {p["key"] for a in gone_acts for p in a["start"]}
    # ---- end IN-5
    for i, o in pairs:
        union(i, o)
    groups: dict[str, set[str]] = {}
    for k in list(parent):
        if k not in taken:                                                              # ---- IN-5
            groups.setdefault(find(k), set()).add(k)
    acts, tiny = [], False
    review: list[dict] = []                                                                # ---- IF-4
    acts += opens                                                                          # ---- IN-5
    for members in groups.values():
        g_cards = [i for i, c in enumerate(cards_out) if c.get("key") in members or c.get("alt_key") in members]
        g_pairs = [p for p in pairs if p[0] in members or p[1] in members]
        start = sorted((k for k in members if k in suggested), key=lambda k: (k not in swapped, -val(k)))
        sit = sorted((k for k in members if k not in suggested), key=lambda k: -val(k))
        submitted = None if not known else (all(k in sub or locked(k) for k in start) and not any(k in sub for k in sit))
        cant = [k for k in sit if k in sub and not plays(k)]
        gain = None if submitted is not False else round(sum(val(k) for k in start if k not in sub)
                                                         - sum(val(k) for k in sit if k in sub and plays(k)), 2)
        coin = [cards_out[i] for i in g_cards if cards_out[i].get("status") == "close" or cards_out[i].get("strength") == "coin flip"]
        hurt = [k for k in members if status(k) and plays(k)]
        if submitted is False and (cant or (gain or 0.0) >= ACTION_MIN_GAIN):
            kind = "change"
        elif coin and hurt:
            kind = "close"
        else:
            tiny = tiny or submitted is False
            review += _review_items(coin, cards_out, sub if known else None, info, name=name, plain=plain)   # ---- IF-4
            continue
        a = _action(kind, start, sit, submitted, gain, cant, coin, hurt, g_pairs, swapped, pname,
                    name=name, plain=plain, status=status, cant_words=cant_words, val=val,
                    slot_of=lambda k: re.sub(r"\s*\d+$", "", cards.slot_label(_slot_name(slot_at.get(k)))))  # ISAF §1
        # who the action's time hangs on: the swapped pairs, and the close calls (those with the hurt player first: the
        # call between McConkey and Addison is open until Addison's kickoff, whatever time Nabers plays)
        hot = [c for c in coin if c.get("key") in hurt or c.get("alt_key") in hurt] if kind == "close" else coin
        involved = {k for p in g_pairs for k in p if k} | {k for c in (hot or coin) for k in (c.get("key"), c.get("alt_key")) if k}
        kicks = [info[k].get("kickoff_at") for k in involved if k in info and not locked(k)
                 and info[k].get("kickoff_at") is not None and not pd.isna(info[k].get("kickoff_at"))]
        first = min(kicks) if kicks else None
        a["lock"] = None if first is None else {"kickoff": pd.Timestamp(first).isoformat(), "words": lock_words(first)}
        a["_lock_players"] = [plain(k) for k in sorted(involved, key=lambda k: -val(k))]
        named = ({k for p in g_pairs for k in p if k} if kind == "change" and g_pairs else
                 {k for c in coin for k in (c.get("key"), c.get("alt_key")) if k})
        a["slots"] = sorted({_slot_name(slot_at[k]) for k in (named or members) if k in suggested     # ---- ISAF §1: the
                             and isinstance(slot_at.get(k), str)}, key=str)                             # final lineup's slots
        a["slot_label"] = " · ".join(cards.slot_label(s) for s in a["slots"])
        # ---- player card Pass A (docs/PLAYER_CARD.md `decision.changes`): the action's slot changes as data — one
        # {in, out, slot} per pair its sentence names (keys; slot = where the incoming player starts in the final
        # lineup, else the outgoing player's submitted slot). Typed, so the card never parses the sentence.
        a["pairs"] = [{"in": i, "out": o,
                       "slot": (cards.slot_label(_slot_name(slot_at[i])) if i and isinstance(slot_at.get(i), str) else
                                cards.slot_label(str((current or {}).get(o) or "").upper()) or None if o else None)}
                      for i, o in g_pairs] if kind == "change" else []
        a["cards"] = g_cards
        # ---- IX-4: a starter who cannot play first, then a change for points, then a call to re-check before a kickoff
        a["_order"] = (a["urgency"] if cant or kind != "change" else 1.5,
                       first if first is not None else pd.Timestamp.max.tz_localize("UTC"), -(gain or 0.0))
        acts.append(a)
    acts.sort(key=lambda a: _order_key(a.pop("_order")))           # ---- IN-5: one time type (an open spot's deadline)
    more = acts[MAX_ACTIONS:]
    acts = acts[:MAX_ACTIONS]
    res["more_actions"] = more                                     # ---- IX-4: behind "More" on the screen
    for n, a in enumerate(acts):
        for i in a["cards"]:
            cards_out[i]["action"] = n
    res["actions"] = acts
    # ---- IF-4: the close calls the lineup already follows, kept in view (the most uncertain first)
    review.sort(key=lambda r: (r["margin"] if r["margin"] is not None else 99.0, r["slot"] or ""))
    res["review"] = review[:MAX_REVIEW]
    # ---- end IF-4
    if known:
        if more:
            res["set_line"] = more_words(more)                       # ---- IN-5: "1 more roster alert: …"
        else:
            res["set_line"] = (SET_ELSEWHERE if review else SET_REST if acts else SET_ALL) + (     # IF-4: SET_ELSEWHERE
                " (Where your lineup differs from ours, it is by less than half a point.)" if tiny else "")
    locks = [(a["lock"]["kickoff"], a) for a in acts if a.get("lock")]
    if locks:
        k, a = min(locks, key=lambda x: x[0])
        res["next_lock"] = {"kickoff": k, "words": a["lock"]["words"], "players": a.pop("_lock_players", [])}
    for a in acts + more:                                          # ---- IX-4: + more
        a.pop("_lock_players", None)
    return res


# ---- IX-4: `annotate_swaps` (PO, Wave I-E: the two rows' "the call above keeps … here for now" flags on the best lineup
# on paper) is gone: the recommended lineup (`recommend`) puts the call's player in the slot instead.


def _action(kind, start, sit, submitted, gain, cant, coin, hurt, pairs, swapped, pname, *, name, plain, status,
            cant_words, val, slot_of) -> dict:
    """One action's words: layer 1 (`action`, one sentence naming the players) and layer 2 (`reason`: why, who moves,
    what could change it), `submitted_words`."""
    def who(ks):
        return [{"key": k, "name": plain(k), "link": name(k)} for k in ks]
    coin_alt = {}                    # a starter in a coin flip -> the bench player he is level with
    for c in coin:
        for a, b in ((c.get("key"), c.get("alt_key")), (c.get("alt_key"), c.get("key"))):
            if a in start and b in sit and b not in cant:
                coin_alt.setdefault(a, b)
    if kind == "change":
        bits, flips = [], []
        outs_here, named_alt = {o for _, o in pairs if o}, set()          # ---- IN-5: the coin-flip clause, once
        for i, o in pairs:
            alt = coin_alt.get(i) if coin_alt.get(i) not in (None, o) else None
            if alt in outs_here or alt in named_alt:                     # ---- IN-5: never "(or X …)" and "X out"
                alt = None
            named_alt.add(alt)
            at = f" at {slot_of(i)}" if i and slot_of(i) else ""
            if i and o:
                bits.append(f"{name(i)}{at}" + (f" (or {name(alt)}: a coin flip)" if alt else "") + f" in place of {name(o)}")
            elif i:
                bits.append(f"{name(i)}{at} (an open spot in your {pname} lineup)")
            elif o:
                bits.append(f"{name(o)} out of your lineup")
            # the close call behind the swap: the starter and his bench double, or the two players swapped
            flips += [c for c in coin if i in (c.get("key"), c.get("alt_key"))
                      and ({c.get("key"), c.get("alt_key")} - {i}) & {alt, o} - {None}]
        if not bits:
            bits = [f"{_and([name(k) for k in start])} ahead of {_and([name(k) for k in sit])}"]
        only_out = len(pairs) == 1 and pairs[0][0] is None and pairs[0][1] is not None   # no one to put in his place
        action = (f"Take {bits[0]}." if only_out else f"Start {bits[0]}." if len(bits) == 1
                  else f"Make {len(bits)} changes: " + "; ".join(bits) + ".")
        why = [f"{plain(k)} {cant_words(k)}" for k in cant]
        if gain is not None and gain >= ACTION_MIN_GAIN:
            k = int(round(gain))
            why.append(f"the change is worth about {k} more projected point{'s' if k != 1 else ''} this week" if gain >= 1
                       else "the change is worth about half a point this week")
        reason = (why[0][0].upper() + why[0][1:] + ("; " + "; ".join(why[1:]) if why[1:] else "") + ".") if why else ""
        if flips:
            c = flips[0]
            tb = c.get("tiebreak") or {}
            a, b = plain(c["key"]), plain(c["alt_key"])
            lean = {"matchup": "the matchup", "role": "the role", "line": "the betting line"}.get(tb.get("kind"))
            reason += f" {a} and {b} are level by the projection" + (f"; {lean} leans {tb['pick']}." if lean else ".")
            reason += " Check the news again before kickoff."
        done = f"Not in your {pname} lineup yet: make the change in {pname}."
    else:
        keep = [k for k in start if k in swapped or any(k in (c.get("key"), c.get("alt_key")) for c in coin)]
        verb = "Keep" if submitted else "Start"
        action = f"{verb} {_and([name(k) for k in keep])} ahead of {_and([name(k) for k in sit])} for now."
        margins = sorted(_num(c.get("margin")) or 0.0 for c in coin)
        st_ = [k for k in hurt]
        hurt_words = "; ".join(f"{plain(k)}'s {status(k).lower()} status breaks the tie" for k in st_[:2])
        reason = (f"Their projections are close (within {max(margins):.1f} points); {hurt_words}. "
                  f"Check {'his' if len(st_) == 1 else 'their'} status again before kickoff.")
        done = (f"Already in your {pname} lineup — nothing to change." if submitted else
                f"Not in your {pname} lineup yet: make the change in {pname}." if submitted is False else None)
    return {"kind": kind, "urgency": 1 if kind == "change" else 2, "action": action, "reason": reason.strip(),
            "start": who(start), "sit": who(sit), "submitted": submitted, "submitted_words": done,
            "gain": gain if kind == "change" else None, "href": None}
# ---- end IE-1


# ---- IF-4 (Wave I-F, the decision-quality review § Priority 4 "use clarity to expose the difficult decisions"): a close
# call the submitted lineup already follows stays in view as a "No clear upgrade" line — not an action (nothing to do),
# not "nothing to change" (a correct optimizer output does not remove the uncertainty). One line per coin-flip card with
# nobody hurt in it, naming whom the submitted lineup starts ("our lineup" when it is unknown); IF-3's
# `matchup_uncertain` on the card adds "the matchup rank does not settle it". No number moves: the margin is the card's.
def _review_items(coin: list[dict], cards_out: list[dict], sub: set[str] | None, info: dict[str, dict], *,
                  name, plain) -> list[dict]:
    out = []
    for c in coin:
        k, alt = c.get("key"), c.get("alt_key")
        if not k or not alt or k not in info or alt not in info:
            continue
        if sub is None:
            start, other, whose = k, alt, "our lineup has"
        elif (k in sub) == (alt in sub):
            continue                     # both start (other slots) or neither does: not a choice between the two here
        else:
            start, other = (k, alt) if k in sub else (alt, k)
            whose = "your lineup has"
        slot = _str(c.get("slot")) or _str((info.get(k) or {}).get("slot"))
        label = re.sub(r"\s*\d+$", "", cards.slot_label(slot)) if slot else ""
        margin = _num(c.get("margin"))
        mu = bool(c.get("matchup_uncertain") or (c.get("tiebreak") or {}).get("matchup_uncertain"))
        gap = "level by the projection" if margin is None or margin < 0.05 else f"{margin:.1f} points apart"
        words = (f"{name(other)} or {name(start)}{f' at {label}' if label else ''}: a coin flip, {gap}; {whose} {name(start)}"
                 + ("; the matchup rank does not settle it" if mu else "") + " — no clear upgrade.")

        def who(x: str) -> dict:
            r = info.get(x) or {}
            return {"key": x, "name": plain(x), "link": name(x), "gsis_id": _str(r.get("gsis_id")), "value": _num(r.get("value"))}
        g_a, g_b = (info.get(other) or {}).get("gsis_id"), (info.get(start) or {}).get("gsis_id")
        out.append({"kind": "no_clear_upgrade", "slot": slot, "slot_label": label, "start": who(start), "other": who(other),
                    "margin": margin, "strength": _str(c.get("strength")) or "coin flip", "matchup_uncertain": mu,
                    "words": words, "submitted": None if sub is None else True,
                    "compare": {"a": _str(g_a), "b": _str(g_b)} if _str(g_a) and _str(g_b) else None,
                    "cards": [i for i, x in enumerate(cards_out) if x is c]})
    return out


def margin_comparator(r: pd.Series, rows: pd.DataFrame) -> dict:
    """{margin_vs: the bench player who would replace him (short name) | None, margin_words}: '' words when the row
    has no margin (locked, an empty slot, no value)."""
    if _num(r.get("margin")) is None or bool(r.get("is_empty_slot")) or bool(r.get("locked_now")):
        return {"margin_vs": None, "margin_words": ""}
    try:
        a = cards.alternative(r, rows)
    except (KeyError, TypeError, ValueError):
        return {"margin_vs": None, "margin_words": ""}
    alt = a.get("alt")
    # ---- II-0: a lock since the solve (a game kicked off) moves the margin to the re-solve's (the chain's), so the
    # number and its words are one answer; the full name on a surname collision; a cascade says who slides where
    mover, ch = a.get("mover"), a.get("chain")
    # the table's margin stays the build's (the mart's, the console's); a lock since the build that changes what sitting
    # him costs is said beside it: `margin_now` and the words
    now = cards.chain_cost(r, a, rows) if ch is not None and _num(r.get("margin")) is not None else None
    fix = ({"margin_now": now} if now is not None and abs(now - float(r["margin"])) > 0.005 else {})
    if alt is None:
        words = "no eligible reserve: the slot would be empty"
        if fix:
            words = f"no eligible reserve now (games kicked off since the build): sitting him costs {now:.2f}"
        return {"margin_vs": None, "margin_words": words, **fix}
    nm = cards.display_name(_str(alt.get("player_name")) or "", rows["player_name"], alt.get("position"))
    if mover is not None and ch is not None:
        mv = cards.display_name(_str(mover.get("player_name")) or "", rows["player_name"], mover.get("position"))
        return {"margin_vs": nm, "margin_words": f"over {nm} ({alt.get('position')}) after {mv} moves to "
                                                 f"{cards.slot_label(r.get('slot'))}", "margin_chain": ch["named_words"], **fix}
    return {"margin_vs": nm, "margin_words": f"over {nm}", **fix}   # (a teammate may slide over: the card says how)
    # ---- end II-0


# What changed: the overlay's changes since the morning build (with the feed and the time it was checked) and the news
# of this week's starters from the last 24 hours (the item about him first: news.recent), at most five lines.
MAX_CHANGED = 5
NOTHING_CHANGED = "Nothing has changed since the morning build."


def what_changed(meta: dict | None, rows: pd.DataFrame | None, current: dict[str, str] | None = None) -> dict:
    """{lines: [{kind: status | news, gsis_id, text, source, at, url}], empty}: the week's players = the best lineup's
    starters and whoever the submitted lineup starts (``current``)."""
    lines: list[dict] = []
    at = (meta or {}).get("checked_at")
    cites = (meta or {}).get("cites") or []                                                              # ---- IG-2
    stored = _status_events(cites)                                                                       # ---- IG-2
    for k, text in enumerate((meta or {}).get("changes") or []):
        line = {"kind": "status", "gsis_id": None, "text": str(text), "source": "Injury report (ESPN)", "at": at,
                "url": None}
        line.update(_status_cite(cites[k] if k < len(cites) else {}, stored, at))                       # ---- IG-2
        lines.append(line)
    lines += questionable_lines(meta, rows, current, lines, at)[:max(0, MAX_CHANGED - len(lines))]       # ---- IH-2
    if rows is not None and not rows.empty and len(lines) < MAX_CHANGED:
        sub = set(current or {})
        st_ = rows[((rows["role"] == "starter") | rows["sleeper_player_id"].map(lambda k: isinstance(k, str) and k in sub))
                   & rows["gsis_id"].map(lambda g: isinstance(g, str) and bool(g))]
        names = dict(zip(st_["gsis_id"], st_["player_name"], strict=False))
        from . import news
        items = news.recent(list(names), names=names)
        items = _with_events(items, names)                                                               # ---- IG-2
        for g, it in items:
            if len(lines) >= MAX_CHANGED:
                break
            line = {"kind": "news", "gsis_id": g, "player_name": _str(names.get(g)), "text": it["headline"],
                    "source": it.get("source"), "at": it.get("date"), "url": it.get("url"), "about": it.get("about")}
            if "event_id" in it:                                                                         # ---- IG-2
                line.update({"event_id": it["event_id"], "origin": "playerwire" if it.get("kind") == "playerwire" else "espn",
                             "verification": it.get("verification")})
            lines.append(line)
    return {"lines": decision_feed(lines[:MAX_CHANGED], meta, rows, current), "empty": NOTHING_CHANGED}  # ---- II-4
# ---- end IF-4


# ---- II-4 (Wave I-I; the product and analytics review § 7): "What changed" as a decision-impact feed. Every line keeps
# IF-4 / IG-2 / IH-2's keys and gains five parts (INTERFACES.md § II-4; docs/WORDS.md § "News as a decision feed"):
#   what_changed   — the sourced fact with its times: {text, source, event_at, published_at, checked_at}
#   why_here       — where he is in this roster's week (starts at a slot / in the lineup you submitted / on your bench)
#   decision_status — "changed" (the overlay re-solved the lineup around him), "watch" (a Questionable tag, an injury
#                    item the report has not settled), "none" (no action currently indicated)
#   forecast_status — "included" ONLY with a recorded update: the overlay's recorded status change (availability
#                    `changes`, applied to this week's numbers); "contextual" for news, briefs, recaps and a Questionable
#                    tag (the projection reads no news: IF-3's `forecast_treatment` model — the forecast's inputs are
#                    listed, nothing in them is a headline); "pending" for an injury item published after the last
#                    injury check (the next check may move him)
#   next_step      — inspect the player / compare alternatives (a changed lineup)
# plus `item_kind` ("development" | "recap": a game recap is ranked after every development) and `priority` (1 = most
# urgent); the lines come sorted by it — changed, then watch, then none; developments before recaps; IF-4's order kept
# within (a stable sort). The same event reported twice (one player, one fingerprint or the same headline) shows once.
DECISION_WORDS = {"changed": "Recommendation changed", "watch": "Watch for confirmation",
                  "none": "No action currently indicated"}
FORECAST_WORDS = {"included": "Included in the current projection",
                  "contextual": "Context only: not in the projection",
                  "pending": "Update pending: the next injury check may move his projection"}
INJURY_WORDS = re.compile(r"\b(injur\w*|questionable|doubtful|ruled out|out for|inactive|limited|did not practice|"
                          r"DNP|sidelined|hamstring|ankle|knee|hip|groin|calf|concussion|shoulder|back|foot|toe|"
                          r"illness|IR|injured reserve|game-time decision|week-to-week|day-to-day)\b", re.IGNORECASE)
RECAP_WORDS = re.compile(r"\b(caught|hauled in|rushed|carried|completed|threw for|finished with|totaled|recorded|"
                         r"\d+ (catches|receptions|carries|rushes|yards|touchdowns?))\b.*\b(win|loss|victory|defeat|"
                         r"Sunday|Monday|Thursday|Saturday|game|week \d+)\b", re.IGNORECASE)


BEST_LINEUP_WORDS = "in your best lineup this week"


def _why_here(g: str | None, rows: pd.DataFrame | None, current: dict[str, str] | None) -> str:
    if not g or rows is None or rows.empty or "gsis_id" not in rows:
        return "Your lineup this week"
    r = rows[rows["gsis_id"] == g]
    if r.empty:
        return "Your lineup this week"
    r = r.iloc[0]
    sid = r.get("sleeper_player_id")
    if r.get("role") == "starter":
        return f"Starts at {cards.slot_label(r.get('slot'))} {BEST_LINEUP_WORDS}"
    if isinstance(sid, str) and sid in (current or {}):
        if r.get("role") == "unplayable":
            return "In the lineup you submitted, and he cannot play this week"
        return "In the lineup you submitted (not your best lineup)"
    if r.get("role") == "unplayable":
        return "On your roster, unable to play this week"
    return "On your bench this week"


def _item_kind(line: dict) -> str:
    if line.get("kind") != "news":
        return "development"
    return "recap" if RECAP_WORDS.search(str(line.get("text") or "")) and not INJURY_WORDS.search(
        str(line.get("text") or "")) else "development"


def decision_parts(line: dict, meta: dict | None, rows: pd.DataFrame | None, current: dict[str, str] | None,
                   recorded: set | None = None) -> dict:
    """The five parts of one "What changed" line (see the block's head)."""
    from .events import iso
    g = line.get("gsis_id")
    checked = (meta or {}).get("checked_at")
    text = str(line.get("text") or "")
    kind = _item_kind(line)
    status = None
    if g and rows is not None and not rows.empty and "report_status" in rows:
        st = rows.loc[rows["gsis_id"] == g, "report_status"]
        status = st.iloc[0] if not st.empty and isinstance(st.iloc[0], str) else None
    if line.get("kind") == "status" and line.get("flag") == "questionable":
        dec, fc = "watch", "contextual"
        fc_words = "Context only: a Questionable tag does not change the projection"
    elif line.get("kind") == "status":
        # the overlay's own recorded change (availability `changes`): applied to this week's rows and re-solved
        dec = "none" if "the lineup does not change" in text else "changed"
        fc, fc_words = "included", "Included in the current projection: the injury report's status is applied to this week"
    elif kind == "recap":
        dec, fc, fc_words = "none", "contextual", "Context only: a game already played is in his stats, not news"
    else:
        injury = bool(INJURY_WORDS.search(text))
        role = None
        if g and rows is not None and not rows.empty and "role" in rows:
            rl = rows.loc[rows["gsis_id"] == g, "role"]
            role = rl.iloc[0] if not rl.empty else None
        at, chk = iso(line.get("at")), iso(checked)
        if injury and (g in (recorded or set()) or role == "unplayable"):
            # the injury report's status for him is already applied to this week's rows (the overlay's recorded change,
            # or the build's own report): the item is reflected, never counted twice
            dec, fc = "none", "included"
            fc_words = "Included in the current projection: his injury-report status is applied to this week"
        elif injury and at and chk and at > chk:
            dec, fc, fc_words = "watch", "pending", FORECAST_WORDS["pending"]
        else:
            dec = "watch" if injury or status in ("Questionable", "Doubtful") else "none"
            fc, fc_words = "contextual", FORECAST_WORDS["contextual"]
    name = line.get("player_name")
    if not name and g and rows is not None and not rows.empty:
        nm = rows.loc[rows["gsis_id"] == g, "player_name"]
        name = nm.iloc[0] if not nm.empty and isinstance(nm.iloc[0], str) else None
    who = (short_name(name, None, rows["player_name"] if rows is not None and "player_name" in rows else [])   # IO-4
           if name else None)
    if dec == "changed":
        nxt = {"kind": "compare", "label": "Compare your options for the slot", "gsis_id": g}
    elif g:
        nxt = {"kind": "player", "label": f"Inspect {who}" if who else "Inspect the player", "gsis_id": g}
    else:
        nxt = {"kind": "player", "label": "See your lineup", "gsis_id": None}
    status_line = line.get("kind") == "status"
    return {"what_changed": {"text": text, "source": line.get("source"),
                             "event_at": iso(line.get("at")) if status_line else None,
                             "published_at": None if status_line else iso(line.get("at")),
                             "checked_at": iso(checked)},
            "why_here": _why_here(g, rows, current),
            "decision_status": dec, "decision_words": DECISION_WORDS[dec],
            "forecast_status": fc, "forecast_words": fc_words,
            "next_step": nxt, "item_kind": kind}


def decision_feed(lines: list[dict], meta: dict | None, rows: pd.DataFrame | None,
                  current: dict[str, str] | None) -> list[dict]:
    """The lines with their five parts, deduplicated (one event once) and ranked by decision relevance and urgency."""
    seen: set = set()
    out: list[dict] = []
    recorded = {ln.get("gsis_id") for ln in lines if ln.get("kind") == "status" and ln.get("flag") != "questionable"
                and ln.get("gsis_id")}
    for ln in lines:
        k = ln.get("event_id") or (ln.get("gsis_id"), re.sub(r"\W+", " ", str(ln.get("text") or "")).strip().lower())
        if k in seen:
            continue
        seen.add(k)
        try:
            out.append({**ln, **decision_parts(ln, meta, rows, current, recorded)})
        except Exception:  # noqa: BLE001 - the feed never fails My Week: the line as IF-4 had it
            out.append(ln)
    rank = {"changed": 0, "watch": 1, "none": 2}
    out.sort(key=lambda x: (rank.get(x.get("decision_status"), 2), 1 if x.get("item_kind") == "recap" else 0))
    for i, x in enumerate(out, start=1):
        x["priority"] = i
    return out


def clocks(meta: dict | None, changed: dict | None) -> dict:
    """The home's three stamps, apart (never a stale warning — PO 2026-10-04): the morning build's newest data load, the
    injury report's last check, the newest news item's publication time among the lines."""
    from .events import iso
    news = [iso(x.get("at")) for x in (changed or {}).get("lines") or [] if x.get("kind") == "news" and x.get("at")]
    news = [t for t in news if t]
    return {"data_built": updated_at(), "injuries_checked": iso((meta or {}).get("checked_at")),
            "news": max(news) if news else None}
# ---- end II-4


# ---- IG-2 (Wave I-G): "What changed" reads the event store. A status line cites its own source and the report's time
# (the stored availability event when there is one — with the player's ESPN page — else the overlay entry), not the
# time the feed was checked. The news lines: ESPN's items (news.recent, IF-4's order) and PlayerWire's briefs of the
# last 24 hours (playerwire.recent), each written as an event, merged with the store's live news / brief events of the
# week's players (an item the live read missed this time — ESPN's one-second budget — still shows); one line per player:
# his own brief first, then a brief naming him (N2's order), else ESPN's item; about-him first, newest first. Store off /
# unreachable: IF-4's lines.
def _status_events(cites: list[dict]) -> dict[str, dict]:
    from . import events
    gs = [c.get("gsis_id") for c in cites if c.get("gsis_id")]
    if not gs or not events.enabled():
        return {}
    out: dict[str, dict] = {}
    for ev in events.recent(gs, hours=24 * 60, kinds=("availability",)):      # the report may be weeks old (IR)
        out.setdefault(ev["gsis_id"], ev)
    return out


def _status_cite(c: dict, stored: dict[str, dict], checked_at) -> dict:
    from . import events
    g = c.get("gsis_id")
    ev = stored.get(g) if g else None
    if ev is not None and ev.get("status") == c.get("code"):
        return {"gsis_id": g, "source": f"Injury report ({ev['source']})", "at": ev.get("at"), "url": ev.get("source_url"),
                "event_id": ev.get("id")}
    if not c.get("source"):
        return {"gsis_id": g} if g else {}
    return {"gsis_id": g, "source": f"Injury report ({c['source']})", "at": events.iso(c.get("as_of")) or checked_at}


def _event_item(ev: dict) -> dict:
    brief = ev.get("kind") == "brief"
    return {"headline": ev.get("headline") or "", "date": ev.get("published_at") or ev.get("at"), "source": ev.get("source"),
            "url": ev.get("source_url"), "about": "player" if brief else (ev.get("status") or "player"),
            "kind": "playerwire" if brief else "espn", "verification": ev.get("status") if brief else None,
            "summary": ev.get("summary"), "event_id": ev.get("id")}


def _with_events(items: list[tuple[str, dict]], names: dict[str, str]) -> list[tuple[str, dict]]:
    from . import events, news
    from . import playerwire as PW
    if not events.enabled() or not names:
        return items
    try:
        briefs = PW.recent(list(names), hours=news.RECENT_HOURS) if news.playerwire_enabled() else []
        live = [(g, {**it, "kind": it.get("kind") or "espn"}) for g, it in items] + \
               [(g, {**it, "about": "player"}) for g, it in briefs]                     # N2: a brief is his by id
        for g, it in live:
            events.observe_items(g, [it])
        fp: dict[str, tuple[str, dict]] = {}
        for g, it in live:
            r = events.item_row(g, it)
            if r is not None:
                fp.setdefault(r["fingerprint"], (g, {**it, "event_id": None}))
        for ev in events.recent(list(names), hours=news.RECENT_HOURS, kinds=("news", "brief"), live_only=False):
            if ev.get("fingerprint") in fp:                           # an item shown now: its stored event's id
                fp[ev["fingerprint"]][1]["event_id"] = ev["id"]
            elif ev.get("live") and ev.get("gsis_id") in names:       # the store's own: live events only
                fp[ev["fingerprint"]] = (ev["gsis_id"], _event_item(ev))
        cands = sorted(fp.values(), key=lambda x: x[1].get("date") or "", reverse=True)          # newest first, then
        cands.sort(key=lambda x: (0 if not x[1].get("related") else 1) if x[1].get("kind") == "playerwire"
                   else 2 if x[1].get("about") == "player" else 3)
        best: dict[str, dict] = {}
        for g, it in cands:              # his brief, else a brief naming him, else the item about him, else league news
            best.setdefault(g, it)
        got = list(best.items())
        mine = sorted((x for x in got if x[1].get("about") == "player"), key=lambda x: x[1].get("date") or "", reverse=True)
        rest = sorted((x for x in got if x[1].get("about") != "player"), key=lambda x: x[1].get("date") or "", reverse=True)
        return mine + rest
    except Exception:  # noqa: BLE001 - the store never fails My Week: IF-4's lines
        return items
# ---- end IG-2


# ---- IH-2 (Wave I-H): a Questionable tag that changes no lineup, shown once in "What changed" (IG-2 stored it, IF-4's
# rule showed nothing: the lines were the lineup's moves and the news). A week's player (the best lineup's starters and
# whoever the submitted lineup starts) tagged Questionable gets one line — "Questionable: Jefferson (ankle) — your lineup
# is unchanged" — when the tag is news since the morning build: a live QUESTIONABLE availability event of the last 24
# hours (the store; cited by it), else the overlay's own flag (a copy newer than the build moved him to Questionable;
# cited by the overlay entry). A tag the build already knew (Questionable since last week) is not a change: no line.
# Never a second line for a player who already has one (a "can play again" move); a Questionable never moves a lineup
# (only Out / Doubtful / IR do), so the words can say so.
QUESTIONABLE_TAIL = "your lineup is unchanged"
_NOTE = re.compile(r"\(([^()]{1,60})\)\s*$")


def questionable_lines(meta: dict | None, rows: pd.DataFrame | None, current: dict[str, str] | None,
                       have: list[dict], checked_at) -> list[dict]:
    if rows is None or rows.empty or "report_status" not in rows.columns:
        return []
    sub = set(current or {})
    wk = rows[((rows["role"] == "starter") | rows["sleeper_player_id"].map(lambda k: isinstance(k, str) and k in sub))
              & rows["gsis_id"].map(lambda g: isinstance(g, str) and bool(g))
              & (rows["report_status"] == "Questionable")].drop_duplicates("gsis_id")
    if wk.empty:
        return []
    from . import events, news
    done = {x.get("gsis_id") for x in have if x.get("gsis_id")}
    flags = [str(f) for f in ((meta or {}).get("flags") or [])]
    stored: dict[str, dict] = {}
    if events.enabled():
        for ev in events.recent(list(wk["gsis_id"]), hours=news.RECENT_HOURS, kinds=("availability",)):
            if ev.get("status") == "QUESTIONABLE":
                stored.setdefault(ev["gsis_id"], ev)
    try:
        live = availability.now(list(wk["gsis_id"]))
    except Exception:  # noqa: BLE001 - the note is a nicety
        live = {}
    out: list[dict] = []
    for _, r in wk.iterrows():
        g, name = r["gsis_id"], _str(r.get("player_name")) or "A player"
        if g in done:
            continue
        ev = stored.get(g)
        flagged = any(f.startswith(f"{name} is questionable") for f in flags)
        if ev is None and not flagged:
            continue
        a = live.get(g) or {}
        note = a.get("note")
        if not note and ev is not None:
            m = _NOTE.search(str(ev.get("headline") or ""))
            note = m.group(1) if m else None
        last = short_name(name, _str(r.get("position")), rows["player_name"]) or name     # ---- IO-4
        line = {"kind": "status", "flag": "questionable", "gsis_id": g, "player_name": name,
                "text": f"Questionable: {last}" + (f" ({note})" if note else "") + f" — {QUESTIONABLE_TAIL}",
                "source": f"Injury report ({a.get('source') or 'ESPN'})", "at": checked_at, "url": None}
        if ev is not None:
            line.update({"source": f"Injury report ({ev['source']})", "at": ev.get("at"), "url": ev.get("source_url"),
                         "event_id": ev.get("id")})
        elif a.get("as_of"):
            from .events import iso
            line["at"] = iso(a.get("as_of")) or checked_at
        out.append(line)
        done.add(g)
    return out
# ---- end IH-2


# ---- IB-0: the roster's lineup in Sleeper right now (the card's status): Sleeper's roster `starters`, each paired with
# the league's starting slot (`roster_positions` without the bench); a house league whose Sleeper call fails falls
# back on the nightly's `mart_player_availability.is_current_starter` (the slot unknown: "").
CURRENT_STARTERS_SQL = """select sleeper_id from analytics.mart_player_availability
                          where league_id = %s and rostered_by_roster_id = %s and is_current_starter"""


def current_starters(league_id: str, roster_id: int, *, house: bool) -> dict[str, str] | None:
    """The submitted lineup {key: provider slot code} (Sleeper's live answer; a code "" when only the nightly's flag says
    who starts); None when unknown."""
    sub = submitted_lineup(league_id, roster_id, house=house)
    return None if sub is None else sub["starters"]


def submitted_lineup(league_id: str, roster_id: int, *, house: bool) -> dict | None:
    """ISAF §1 (the Team page defaults to it): {starters: {key: slot code}, order: [keys in the provider's slot order],
    source: "provider" (read live now) | "nightly" (the morning build's copy: who starts, not where), fetched_at: ISO
    time it was read (None for the nightly's copy)}; None when unknown. Read-only: nothing is written to the provider."""
    from datetime import UTC, datetime

    from league_lab import anyleague as A
    try:
        sl = A.sleeper()
        lid = A.check_id(league_id)
        slots = [s for s in (sl.league(lid).get("roster_positions") or []) if s not in ("BN", "IR", "TAXI")]
        r = next((x for x in sl.rosters(lid) if int(x.get("roster_id", -1)) == int(roster_id)), None)
        if r is not None:
            st = {str(p): (slots[i] if i < len(slots) else "") for i, p in enumerate(r.get("starters") or [])
                  if p not in (None, "", "0")}
            return {"starters": st, "order": list(st), "source": "provider",
                    "fetched_at": datetime.now(UTC).isoformat(timespec="seconds")}
    except Exception:  # noqa: BLE001 - Sleeper busy / down / no such league: the nightly's flag, else unknown
        pass
    if not house:
        return None
    try:
        df = query(CURRENT_STARTERS_SQL, (league_id, int(roster_id)))
    except Exception:  # noqa: BLE001
        return None
    if df.empty:
        return None
    st = {str(s): "" for s in df["sleeper_id"].dropna()}
    return {"starters": st, "order": list(st), "source": "nightly", "fetched_at": None}
# ---- end IB-0


def howto() -> str | None:
    _, how = capture(cards.howto_cards)
    return next((links(c[1][0]) for c in how if c[0] == "markdown" and c[1]), None)


def known_league(league_id: str) -> bool:
    """Is this a current-season league of the database (else /api/my-week serves it on demand from Sleeper)?"""
    if str(league_id or "").strip().lower().startswith(("mfl:", "espn:", "yahoo:")):  # I0-B; IK-3: ESPN / Yahoo too
        return False
    df = ui.current_leagues()
    return bool((df["league_id"] == str(league_id)).any())


def status() -> dict:
    """The freshness line and the stale-injury warning every page shows (ui.freshness_banner, captured)."""
    _, calls = capture(ui.freshness_banner)
    caption = next((c[1][0] for c in calls if c[0] == "caption" and c[1]), "")
    warning = next((c[1][0] for c in calls if c[0] == "warning" and c[1]), None)
    return {"freshness": caption, "warning": warning, "updated_at": updated_at()}      # ---- IF-4: updated_at


# ---- IF-4 (the I-E review's leftover: "Updated 2:51 PM ET", the exact time on tap, the feed names in the details): the
# newest load of the data the screens read (the morning build's sources), ISO UTC; None when nothing was recorded
UPDATED_SQL = "select max(last_loaded_at) as t from analytics.mart_data_status"


def updated_at() -> str | None:
    try:
        df = query(UPDATED_SQL)
    except Exception:  # noqa: BLE001 - a status line, never a failure
        return None
    if df.empty or df["t"].iloc[0] is None or pd.isna(df["t"].iloc[0]):
        return None
    return pd.Timestamp(df["t"].iloc[0]).tz_convert("UTC").isoformat() if pd.Timestamp(df["t"].iloc[0]).tzinfo else \
        pd.Timestamp(df["t"].iloc[0]).tz_localize("UTC").isoformat()
# ---- end IF-4


# ---- IH-3 (Wave I-H; the decision-quality review § "The analytics worth building next" item 5, the game objective as
# information): `win` on My Week — how often my starters outscore the opponent's this week, from both lineups' ranges
# (`league_lab.decisions.lineup_win_probability`), the expected totals and one line of words. It describes the week;
# it never chooses a player (the cards decide on expected points, and "underdog" is not an instruction to chase
# ceilings). A starter's game is "in" once the nightly has scored it (his NFL team has rows in fct_player_game_league
# for the week): his points are then Sleeper's own (`league_player_week.points_observed`, the league's scoring; a
# starter who did not play scores 0); a game in progress still counts as his range.
WIN_NO_RANGE = "no range for this league yet"
WIN_NO_LIVE = "the week has started and this league's live scores are not read yet"
WIN_EARLY = False            # True: the line says "early: N weeks graded" instead of a percentage (see METRICS § Win probability)
WIN_GRADED_WEEKS = 2         # the 2026 weeks the calibration graded (METRICS § Win probability — the week): 1-2
MIN_RANGED_SHARE = 0.5       # fewer of a side's expected points carried by ranges than this: no probability
SCORED_TEAMS_SQL = """select distinct team from analytics.fct_player_game_league
                      where season = %s and week = %s and season_type = 'REG' and team is not null"""
OBSERVED_SQL = """select sleeper_player_id, points_observed as points from analytics.league_player_week
                  where league_id = %s and season = %s and week = %s and roster_id = any(%s) and sleeper_player_id is not null"""


def win_starters(rows: pd.DataFrame | None) -> list[dict]:
    """The starters of a lineup frame (`cards.lineup_rows`' shape) as `lineup_win_probability` reads them; empty slots
    are left out (they score nothing)."""
    if rows is None or rows.empty:
        return []
    st = rows[(rows["role"] == "starter") & ~rows["is_empty_slot"].fillna(False).astype(bool)]
    out = []
    for _, r in st.iterrows():
        key = _str(r.get("gsis_id")) or _str(r.get("sleeper_player_id")) or _str(r.get("player_name"))
        out.append({"key": key, "sleeper_player_id": _str(r.get("sleeper_player_id")), "position": _str(r.get("position")),
                    "team": _str(r.get("team")), "opponent": _str(r.get("opponent")), "value": _num(r.get("value")),
                    **{q: _num(r.get(q)) for q in ("p10", "p25", "p50", "p75", "p90")}, "actual": None,
                    "started": kicked_off(r)})                                              # ---- IX-4
    return out


def kicked_off(r) -> bool:
    """IX-4: his game has kicked off at the request's clock (`league_lab.clock.now()`; the stored `locked_now` when the
    row has no kickoff time)."""
    k = r.get("kickoff_at")
    if k is None or (not isinstance(k, str) and pd.isna(k)):
        return bool(r.get("locked_now")) if "locked_now" in r else False
    from league_lab import clock
    t, now = pd.Timestamp(k), pd.Timestamp(clock.now())
    t = t.tz_localize("UTC") if t.tzinfo is None else t
    now = now.tz_localize("UTC") if now.tzinfo is None else now
    return bool(t <= now)


def scored_teams(season: int, week: int) -> set[str]:
    try:
        df = query(SCORED_TEAMS_SQL, (int(season), int(week)))
    except Exception:  # noqa: BLE001 - a missing table on a fresh copy: nobody has played
        return set()
    return {str(t) for t in df["team"]} if not df.empty else set()


def _team_code(t: str | None) -> str | None:
    return {"LAR": "LA", "JAC": "JAX", "WSH": "WAS"}.get(t, t) if t else t


def with_actuals(starters: list[dict], scored: set[str], points: dict[str, float] | None) -> bool:
    """Set ``actual`` on every starter whose team's game is in (``points``: Sleeper id -> his points this week; a
    starter missing from it scored 0). Returns False when a game is in but the league's points are unknown (None)."""
    if not scored:
        return True
    for s in starters:
        if _team_code(s.get("team")) not in scored:
            continue
        if points is None:
            return False
        s["actual"] = float(points.get(s.get("sleeper_player_id") or "", 0.0) or 0.0)
    return True


def week_line(w: dict) -> str | None:
    """"You're a slight favorite this week: 58%, 121 to 117 expected." (+ "2 of your 9 have played, 3 of theirs.")"""
    if w.get("p") is None:
        return None
    mine, theirs = f"{w['mine']:.0f}", f"{w['theirs']:.0f}"
    if w.get("early"):
        head = f"Early: {WIN_GRADED_WEEKS} weeks graded — {mine} to {theirs} expected."
    elif w["words"] == "a coin flip":
        head = f"This week is a coin flip: {w['percent']}%, {mine} to {theirs} expected."
    else:
        head = f"You're {w['words']} this week: {w['percent']}%, {mine} to {theirs} expected."
    return f"{head} {w['played_words']}." if w.get("played_words") else head


def played_words(r: dict) -> str | None:
    if not r.get("n_played") and not r.get("opp_n_played"):
        return None
    return f"{r['n_played']} of your {r['n_starters']} have played, {r['opp_n_played']} of theirs"


def win_answer(mine: list[dict], theirs: list[dict], opponent_roster_id: int | None) -> dict:
    """The `win` object for one opponent (INTERFACES.md § IH-3)."""
    from league_lab import decisions as D

    base = {"opponent_roster_id": opponent_roster_id, "p": None, "percent": None, "words": None, "side": None,
            "line": None, "note": None, "assumptions": D.WEEK_ASSUMPTIONS, "early": WIN_EARLY, "played_words": None}

    def ranged_share(side: list[dict]) -> float:
        tot = sum(abs(s["value"] or 0.0) for s in side if s["actual"] is None)
        rng = sum(abs(s["value"] or 0.0) for s in side if s["actual"] is None and s.get("p10") is not None and s.get("p90") is not None)
        return 1.0 if tot == 0 else rng / tot

    if not mine or not theirs or min(ranged_share(mine), ranged_share(theirs)) < MIN_RANGED_SHARE:
        return {**base, "note": WIN_NO_RANGE}
    r = D.lineup_win_probability(mine, theirs)
    out = {**base, **{k: r[k] for k in ("mine", "theirs", "n_played", "n_starters", "opp_n_played", "opp_n_starters",
                                         "n_no_range", "opp_n_no_range")}}
    if r["p"] is None:
        return {**out, "note": WIN_NO_RANGE}
    p = float(r["p"])
    pct = D.percent(p)
    words = D.week_words(pct / 100)        # the words of the percent printed beside them (64.96% is "65%": clear)
    out.update({"p": round(p, 4), "percent": pct, "words": words,
                "side": "even" if words == "a coin flip" else ("favorite" if p > 0.5 else "underdog"),
                "played_words": played_words(r)})
    out["line"] = week_line(out)
    return out


def win(league_id: str, roster_id: int, season: int, week: int, rows: pd.DataFrame | None, opp: dict | None, *,
        house: bool, points_fn=None, context_fn=None) -> dict | None:
    """`win` on My Week: None without an opponent; one object per opponent (a double header's second in ``also``).
    ``points_fn(roster_ids) -> {Sleeper id: points} | None`` reads the week's points for the on-demand path (None: not
    known, e.g. the platform did not answer — IL-2: MFL's live scoring is read now); the database path reads `league_player_week`. ``context_fn(roster_id)`` = the
    opponent's roster context (default `availability.roster_context`, the same rows his total on the page comes from)."""
    if opp is None:
        return None
    opps = [opp, *(opp.get("also") or [])]
    context_fn = context_fn or (lambda rid: availability.roster_context(league_id, int(rid), week, house=house))
    try:
        ctxs = {int(o["roster_id"]): context_fn(int(o["roster_id"])) for o in opps}
    except Exception:  # noqa: BLE001 - the opponent is a nicety: his rows not readable leaves the line out
        return None
    scored = scored_teams(season, week)
    scored = live_scored(league_id, week, scored, house)                                   # ---- IL-2: MFL's live scoring
    rids = [int(roster_id), *ctxs]
    points: dict[str, float] | None = {}
    if scored:
        if house:
            df = query(OBSERVED_SQL, (league_id, int(season), int(week), rids))
            points = {str(r.sleeper_player_id): float(r.points) for r in df.itertuples() if r.points is not None and not pd.isna(r.points)}
        else:
            points = points_fn(rids) if points_fn is not None else None
        points = points or None            # no points at all for the week (the league's load failed): unknown, not 0
    mine = win_starters(rows)
    live_ok = with_actuals(mine, scored, points)
    answers = []
    for o in opps:
        oc = ctxs.get(int(o["roster_id"]))
        theirs = win_starters(oc.rows if oc is not None else None)
        ok = live_ok and with_actuals(theirs, scored, points)
        if not ok:
            answers.append({"opponent_roster_id": int(o["roster_id"]), "p": None, "line": None, "note": WIN_NO_LIVE,
                            "early": WIN_EARLY, **started_counts(mine, theirs)})               # ---- IX-4: the counts
            continue
        answers.append(win_answer(mine, theirs, int(o["roster_id"])))
        answers[-1].update(started_counts(mine, theirs))                                   # ---- IX-4
    head = answers[0]
    if len(answers) > 1:
        head["also"] = answers[1:]
    if live_ok:                                                                            # ---- UX-1
        head["points_in"] = points_in(mine, rows, scored, points)
    return head


# ---- UX-1: each player's own points once his game is in (Sleeper id -> points), so the Team screen shows what he scored
# instead of his projection. A starter without a score has 0 (`with_actuals`' rule); a bench player without one is left
# out: not known, never 0.
def points_in(mine: list[dict], rows: pd.DataFrame | None, scored: set[str], points: dict[str, float] | None) -> dict[str, float]:
    out = {s["sleeper_player_id"]: round(s["actual"], 2) for s in mine if s.get("actual") is not None and s.get("sleeper_player_id")}
    for _, r in (rows if rows is not None else pd.DataFrame()).iterrows():
        k = _str(r.get("sleeper_player_id"))
        if k and k not in out and points and k in points and _team_code(_str(r.get("team"))) in scored:
            out[k] = round(float(points[k]), 2)
    return out


MATCHUPS_DB_SQL = """select matchup_id, roster_id from analytics.fct_league_matchup
                     where league_id = %s and season = %s and week = %s and matchup_id is not null"""


def week_odds(league_id: str, *, house: bool | None = None) -> dict:
    """The League screen: this week's games, each with both teams' chance (a's p, b's 1 - p) and expected totals —
    every roster's context read side by side (the house path: one query each; on demand: one solve each, ~1-3 s cold,
    so the screen asks for it after it shows). Games from Sleeper's matchups call (MFL's schedule), else the nightly's
    fct_league_matchup; a double header's games each once."""
    from league_lab import anyleague as A
    from league_lab import decisions as D

    from .ondemand import week_points

    league_id = str(league_id)
    house = known_league(league_id) if house is None else bool(house)
    client = A.sleeper()
    season = int(cards.league_season(league_id)) if house else int(client.league(A.check_id(league_id))["season"])
    week = cards.decision_week(season)
    out: dict = {"league_id": league_id, "season": season, "week": week, "games": [], "assumptions": D.WEEK_ASSUMPTIONS,
                 "note": None}
    if week is None:
        return out
    try:
        ms = client.matchups(league_id, int(week))
    except A.SleeperBusy:
        if not house:               # ---- IP-5 fix round (review L1): no database to fall back on — busy, never "no games"
            raise
        ms = []
    except A.SleeperUnavailable as exc:
        if not house:               # ---- IP-5 fix round: the provider down (502), never "no games"
            from .ondemand import SleeperDown
            raise SleeperDown(str(exc)) from exc
        ms = []
    if not ms and house:
        ms = query(MATCHUPS_DB_SQL, (league_id, int(season), int(week))).to_dict("records")
    by: dict = {}
    for m in ms or []:
        if m.get("matchup_id") is not None and m.get("roster_id") is not None:
            by.setdefault(int(m["matchup_id"]), []).append(int(m["roster_id"]))
    pairs = [(mid, sorted(set(r))) for mid, r in sorted(by.items()) if len(set(r)) == 2]
    if not pairs:
        return out
    rids = sorted({r for _, pr in pairs for r in pr})
    if house:
        ctxs = availability.contexts(league_id, rids, week, house=True)
    else:
        ctxs = {r: availability.roster_context(league_id, r, week, house=False, client=client) for r in rids}
    scored = scored_teams(season, week)
    scored = live_scored(league_id, week, scored, house)                                   # ---- IL-2: MFL's live scoring
    points: dict[str, float] | None = {}
    if scored:
        if house:
            df = query(OBSERVED_SQL, (league_id, int(season), int(week), rids))
            points = {str(r.sleeper_player_id): float(r.points) for r in df.itertuples() if r.points is not None and not pd.isna(r.points)}
        else:
            points = week_points(client, league_id, week, rids)
        points = points or None            # no points at all for the week: unknown, not 0
    names = {int(r["roster_id"]): r["team_name"] for r in rosters(league_id)} if house else {
        int(k): v.get("team_name") for k, v in A.team_names(client.rosters(league_id), client.users(league_id)).items()}
    starters = {}
    live_ok = True
    for r in rids:
        c = ctxs.get(r)
        starters[r] = win_starters(c.rows if c is not None else None)
        live_ok = with_actuals(starters[r], scored, points) and live_ok
    from .week_context import playoff_labels
    labels = playoff_labels(league_id, week) if house else {}
    for mid, (a, b) in pairs:
        side = {"a": {"roster_id": a, "team_name": names.get(a)}, "b": {"roster_id": b, "team_name": names.get(b)}}
        g = {"matchup_id": mid, **side, "p": None, "words": None, "note": None, "label": labels.get(frozenset((a, b)))}
        if not live_ok:
            g["note"] = WIN_NO_LIVE
        else:
            w = win_answer(starters[a], starters[b], b)
            g["note"] = w.get("note")
            if w.get("p") is not None:
                p = float(w["p"])
                g["p"] = round(p, 4)
                g["a"].update({"percent": D.percent(p), "expected": w["mine"], "n_played": w["n_played"]})
                g["b"].update({"percent": 100 - D.percent(p), "expected": w["theirs"], "n_played": w["opp_n_played"]})
                g["words"] = w["words"].replace("underdog", "favorite")          # read from the favourite's side
                g["favorite"] = None if w["words"] == "a coin flip" else (a if p > 0.5 else b)
        out["games"].append(g)
    if out["games"] and all(g["p"] is None for g in out["games"]):
        out["note"] = out["games"][0]["note"]
    return out
# ---- end IH-3


# ---- IL-2 (Wave I-L): MFL's live points in the week's odds. A starter's game is "in" when the nightly scored his team
# (IH-3) **or**, on an MFL league, when MFL's live scoring lists a player of his NFL team with 0 game seconds left; his
# points are then MFL's own (`ondemand.mfl_week_points`). A game in progress is still his full range.
def live_scored(league_id: str, week: int, scored: set[str], house: bool) -> set[str]:
    from league_lab import anyleague as A

    if house or not A.platforms.is_mfl(league_id):
        return scored
    from .ondemand import mfl_teams_done

    return set(scored) | {t for t in (_team_code(x) for x in mfl_teams_done(None, league_id, week)) if t}
# ---- end IL-2


# ---- IX-4 (Wave I-X; the review of 10 October § 1, § 4's Big Mac Attack paragraph, § 5's news sentence): My Week says
# ONE matchup number with what it is, the lineup table is the recommendation (with how it differs from the provider's
# lineup where that is known), and an unclear starter sits on the call it affects. Both paths call `finish` (the house
# path `my_week`, the on-demand path `ondemand.my_week`); `rule_calls` runs where the caveats are put on the answer
# (`league_gate.with_lineup`). No number moves: every figure below is one the answer already carried.
def started_counts(mine: list[dict], theirs: list[dict]) -> dict:
    """Starters whose game has kicked off (or is in), each side: the matchup summary's switch to the live line."""
    def n(side):
        return sum(1 for s in side or [] if s.get("started") or s.get("actual") is not None)
    return {"n_started": n(mine), "opp_n_started": n(theirs),
            "n_starters": len(mine or []), "opp_n_starters": len(theirs or [])}


MATCHUP_BEFORE_BASIS = "Each side's best lineup by our projections."
MATCHUP_LIVE_BASIS = "Points scored so far plus projections for players still to play"
MATCHUP_NO_POINTS = "a game has kicked off; no points are in yet"
MATCHUP_NO_LIVE = "Each side's best lineup by our projections; this league's live scores are not read yet."
MATCHUP_FINAL_BASIS = "Points scored: every starter on both sides has played."


def _pts(a: float, b: float) -> tuple[str, str]:
    """Whole points; one decimal when whole points would hide a real difference (110.69 vs 111.15)."""
    fine = round(a) == round(b) and abs(a - b) >= 0.05
    return (f"{a:.1f}", f"{b:.1f}") if fine else (f"{a:.0f}", f"{b:.0f}")


def chance_words(w: dict | None) -> str | None:
    """'You're a clear underdog this week: 31%.' — the win chance without the totals (the summary says them)."""
    if not w or w.get("p") is None or w.get("percent") is None or not w.get("words"):
        return None
    if w["words"] == "a coin flip":
        return f"This week is a coin flip: {w['percent']}%."
    return f"You're {w['words']} this week: {w['percent']}%."


def _one_game(week: int, team: str, mine: float | None, theirs: float | None, w: dict | None) -> dict:
    """One opponent's summary {state, line, basis, chance, mine, theirs}."""
    w = w or {}
    head = f"Week {week} vs **{team}**"
    started = (w.get("n_started") or 0) + (w.get("opp_n_started") or 0) > 0 or bool(w.get("n_played") or w.get("opp_n_played"))
    if started and w.get("mine") is not None and w.get("theirs") is not None:
        a, b = _pts(float(w["mine"]), float(w["theirs"]))
        if w.get("n_starters") and w.get("n_played") == w.get("n_starters") and w.get("opp_n_played") == w.get("opp_n_starters"):
            return {"state": "final", "line": f"{head}: {a} to {b}.", "basis": MATCHUP_FINAL_BASIS, "chance": None,
                    "mine": w["mine"], "theirs": w["theirs"]}
        played = played_words(w) or MATCHUP_NO_POINTS
        return {"state": "live", "line": f"{head}: {a} to {b} expected.", "basis": f"{MATCHUP_LIVE_BASIS} ({played}).",
                "chance": chance_words(w), "mine": w["mine"], "theirs": w["theirs"]}
    if mine is None or theirs is None:
        return {"state": "before", "line": f"{head}.", "basis": None, "chance": None, "mine": mine, "theirs": theirs}
    a, b = _pts(float(mine), float(theirs))
    return {"state": "live" if started else "before", "line": f"{head}: you project {a}, they project {b}.",
            "basis": MATCHUP_NO_LIVE if started else MATCHUP_BEFORE_BASIS,
            "chance": None if started else chance_words(w), "mine": mine, "theirs": theirs}


def matchup_summary(out: dict) -> dict | None:
    """The one matchup summary (WORDS.md § IX-4). Before either side's first kickoff: each side's best lineup by our
    projections (`lineup_value`, `opponent.lineup_value`) and the win chance without a second total; once a game of
    either side has kicked off: the live line (`win.mine` / `win.theirs`: points in plus projections still to play,
    how many have played) with the chance; when every starter has played: the score. A double header: one per game
    (``also``). None without an opponent (a bye week, no matchup)."""
    o = out.get("opponent") if isinstance(out.get("opponent"), dict) else None
    if not o or not o.get("team_name") or out.get("week") is None:
        return None
    w = out.get("win") if isinstance(out.get("win"), dict) else None
    games = [(o, w)] + [(x, next((y for y in ((w or {}).get("also") or []) if y.get("opponent_roster_id") == x.get("roster_id")), None))
                        for x in (o.get("also") or []) if x and x.get("team_name")]
    res = [_one_game(int(out["week"]), g["team_name"], _num(out.get("lineup_value")), _num(g.get("lineup_value")), gw)
           for g, gw in games]
    head = dict(res[0])
    if len(res) > 1:
        head["also"] = res[1:]
    head["assumptions"] = (w or {}).get("assumptions")
    return head


def recommend(out: dict, rows: pd.DataFrame | None, current: dict[str, str] | None) -> dict | None:
    """The lineup table as the recommendation: the best lineup with the calls above applied (a close call whose injury
    tiebreak keeps the bench player starts him), placed legally on the slots (`final_lineup`: ISAF §1 — never a receiver
    in an RB slot), its own total, and — where the provider's submitted lineup is known (``current``) — each row that
    differs from the submitted lineup slot type by slot type (`slot_diff`) marked with who is in that slot there now,
    plus one line ("Matches your Sleeper lineup" / "3 changes from your Sleeper lineup"). None without a lineup."""
    if rows is None or rows.empty or not out.get("lineup"):
        return None
    pname = out.get("platform_name") or "Sleeper"
    lu_rows = [dict(r) for r in out["lineup"]]
    bench = [dict(r) for r in out.get("lineup_full") or [] if r.get("role") != "starter"]
    info = {_str(r.get("sleeper_player_id")): r for r in rows.to_dict("records") if _str(r.get("sleeper_player_id"))}

    def locked(k) -> bool:
        return bool((info.get(k) or {}).get("locked_now"))

    def pos(k) -> str | None:
        return _str((info.get(k) or {}).get("position"))

    def val(k) -> float:
        return _num((info.get(k) or {}).get("value")) or 0.0
    roster = [n for n in rows["player_name"] if isinstance(n, str)] if "player_name" in rows else []

    def nm(k) -> str:
        r = info.get(k)
        return GONE_NAME if r is None else short_name(_str(r.get("player_name")) or "a player", r.get("position"), roster)
    on_bench = {r.get("key") for r in bench if r.get("key") and r.get("role") == "bench"}
    in_lineup = {r.get("key") for r in lu_rows if r.get("key") and r.get("player_name")}
    want = [(sw.get("in"), sw.get("out")) for sw in out.get("swaps") or []
            if sw.get("in") in on_bench and sw.get("out") in in_lineup]
    final_at, applied, slots = final_lineup(rows, want, current)
    best_at = {k: lab for lab, _, k in slots if k}
    fixed = {k: lab for k, lab in best_at.items() if locked(k)}
    starters = lu_rows
    if final_at is not None and len(slots) == len(lu_rows):
        placed, new_bench = _place(lu_rows, bench, final_at, applied, slots, rows)
        if _rows_legal(placed, slots, pos, fixed):           # checked again as displayed: else the best lineup stands
            starters, bench = placed, new_bench
        else:
            final_at, applied = None, []
    else:
        final_at, applied = None, []
    vals = [r.get("value") for r in starters if r.get("player_name") and r.get("value") is not None]
    total = round(sum(vals), 2) if vals else None
    rec = {"rows": starters, "bench": bench, "total": total, "best_total": _num(out.get("lineup_value")),
           "known": current is not None, "changes": None, "words": None, "platform_name": pname}
    if current is None:
        return rec
    assign = final_at if final_at is not None else {
        r.get("key"): slots[n][0] for n, r in enumerate(starters) if r.get("key") and r.get("player_name") and n < len(slots)}
    sd = slot_diff(assign, slots, current, val) if len(slots) == len(starters) else None
    if sd is not None:
        # ---- ISAF §1: by the provider's own slots, one pool per slot type (RB1 / RB2 alike)
        pairs = sd
        code_at = [c for _, c, _ in slots]
        for i, o in pairs:
            n = next((j for j, r in enumerate(starters) if i and r.get("key") == i), None)
            if n is None and o:                       # nobody of ours there: an open slot of that type in the recommendation
                c = str(current.get(o) or "").upper()
                n = next((j for j, r in enumerate(starters) if not r.get("player_name") and not r.get("now_in")
                          and code_at[j] == c), None)
            if n is None:
                continue
            starters[n]["now_in"] = {"name": nm(o) if o else None, "key": o}
            starters[n]["now_words"] = f"In {pname} now: {nm(o)}" if o else f"Open in {pname} now"
    else:
        # the submitted slots are not known (the house path's fallback): the actions' pairing (build_actions) — the
        # roster's outs first, then a player who left the roster takes an incoming player left without a spot whom his
        # slot admits (gone_actions' rule)
        keys = [r.get("key") for r in starters if r.get("key") and r.get("player_name")]
        sub = set(current)
        ins = sorted((k for k in keys if k not in sub and not locked(k)), key=lambda k: (-val(k), k))
        outs = sorted((k for k in sub if k not in keys and not locked(k)), key=lambda k: (k in info, k))
        pairs = pair_moves(ins, [o for o in outs if o in info], current, pos) if ins or outs else []
        for o in (o for o in outs if o not in info):
            ok = _slot_elig(current.get(o))
            fill = next((p for p in pairs if p[1] is None and p[0] is not None and (ok is None or pos(p[0]) in ok)), None)
            if fill is not None:
                pairs.remove(fill)
            pairs.append((fill[0] if fill else None, o))
        code_at = [c for _, c, _ in slots] if len(slots) == len(starters) else [""] * len(starters)
        for i, o in pairs:
            row = next((r for r in starters if i and r.get("key") == i), None)
            if row is None and o:                     # nobody of ours comes in: the slot is empty in the recommendation
                cand = [r for j, r in enumerate(starters) if not r.get("player_name") and not r.get("now_in")
                        and (_slot_elig(code_at[j]) is None or pos(o) in (_slot_elig(code_at[j]) or ()))]
                row = cand[0] if cand else None
            if row is None:
                continue
            row["now_in"] = {"name": nm(o) if o else None, "key": o}
            row["now_words"] = f"In {pname} now: {nm(o)}" if o else f"Open in {pname} now"
    changes = len(pairs)                          # a submitted player with no row to mark still differs (the actions say who)
    rec["changes"] = changes
    rec["words"] = (f"Matches your {pname} lineup." if changes == 0 else
                    f"{changes} change{'s' if changes != 1 else ''} from your {pname} lineup.")
    return rec


STALE_MARGIN = {"margin": None, "margin_vs": None, "margin_words": ""}


def _place(lu_rows: list[dict], bench: list[dict], final_at: dict[str, str], applied: list[tuple[str, str]],
           slots: list[tuple[str, str, str | None]], rows: pd.DataFrame) -> tuple[list[dict], list[dict]]:
    """(the starter rows, the bench rows) of the final lineup: each slot's row is its final player's, labelled with the
    slot; a player new to the lineup or moved to a slot of another type, and a starter whose margin names a player who
    now starts, lose the margin (it compared him with a bench that is no longer the bench)."""
    by_key = {r.get("key"): r for r in lu_rows if r.get("key") and r.get("player_name")}
    bench_by_key = {r.get("key"): r for r in bench if r.get("key") and r.get("role") == "bench"}
    inv = {lab: k for k, lab in final_at.items()}
    best_at = {k: lab for lab, _, k in slots if k}
    code_of = {lab: c for lab, c, _ in slots}
    ins = {i for i, _ in applied}
    names = rows["player_name"] if "player_name" in rows else pd.Series(dtype=object)
    entrants = {cards.display_name(_str(r.get("player_name")) or "", names, r.get("position"))
                for k, r in bench_by_key.items() if k in final_at}
    placed = []
    for n, (lab, code, bk) in enumerate(slots):
        k = inv.get(lab)
        label = cards.slot_label(_slot_name(lab))
        if k is None:
            base = lu_rows[n] if bk is None else {"role": "starter", "player_name": None, "gsis_id": None, "position": None,
                                                  "value": None, "flag": "EMPTY: nobody can play", "key": None,
                                                  "no_projection": False, **STALE_MARGIN}
            placed.append({**base, "slot": label})
            continue
        src = by_key.get(k) or bench_by_key.get(k) or {}
        row = {**src, "role": "starter", "slot": label}
        moved = k not in best_at or code_of.get(best_at[k]) != code
        if moved or (row.get("margin_vs") and row.get("margin_vs") in entrants):
            row.update(STALE_MARGIN)
            row.pop("margin_now", None)
            row.pop("margin_chain", None)
        if k in ins:
            row["by_call"] = True
        placed.append(row)
    new_bench = list(bench)
    for i, o in applied:
        j = next((n for n, r in enumerate(new_bench) if r.get("key") == i and r.get("role") == "bench"), None)
        if j is None or o not in by_key:
            continue
        new_bench[j] = {**by_key[o], "role": "bench", "slot": new_bench[j].get("slot"), **STALE_MARGIN}
        new_bench[j].pop("margin_now", None)
        new_bench[j].pop("margin_chain", None)
    return placed, new_bench


def _rows_legal(starters: list[dict], slots: list[tuple[str, str, str | None]], pos_of, fixed: dict[str, str]) -> bool:
    """The displayed starters: one per slot, no player twice, each in a slot his position may fill, a locked one where
    his lock holds him."""
    if len(starters) != len(slots):
        return False
    seen = set()
    for r, (lab, code, _) in zip(starters, slots, strict=True):
        k = r.get("key")
        if not k or not r.get("player_name"):
            continue
        if k in seen:
            return False
        seen.add(k)
        if k in fixed:
            if fixed[k] != lab:
                return False
        elif not _fits_slot(pos_of(k) or _str(r.get("position")), code):
            return False
    return all(k in seen for k in fixed)


def _seat_words(out: dict, rows: pd.DataFrame | None) -> None:
    """One slot per player on the screen: the calls and the news lines name the slot the suggested-starters table shows
    him in. The best lineup and the table can seat the same players differently (a WR at WR1 or FLEX1 is worth the
    same), so a call's slot is the table's, and who comes in for him is seated again from there (`assign_lineup`:
    everyone else stays where he is shown, else the shortest legal slide, said in words). No number moves."""
    slots = lineup_slots(rows)
    starters = (out.get("recommended") or {}).get("rows") or []
    if not slots or len(slots) != len(starters):
        return
    from league_lab import lineup as LU
    info = {_str(r.get("sleeper_player_id")): r for r in rows.to_dict("records") if _str(r.get("sleeper_player_id"))}
    at = {r["key"]: lab for r, (lab, _, _) in zip(starters, slots, strict=True) if r.get("key") and r.get("player_name")}
    code = {lab: c for lab, c, _ in slots}

    def pos(k) -> str | None:
        return _str((info.get(k) or {}).get("position"))

    for line in (out.get("changed") or {}).get("lines") or []:
        k = next((k for k in at if line.get("gsis_id") and _str((info.get(k) or {}).get("gsis_id")) == line["gsis_id"]), None)
        if k and str(line.get("why_here") or "").endswith(BEST_LINEUP_WORDS):
            line["why_here"] = f"Starts at {cards.slot_label(_slot_name(at[k]))} {BEST_LINEUP_WORDS}"
    for c in out.get("cards") or []:
        k, alt = c.get("key"), c.get("alt_key")
        if k not in at or alt in at or _slot_name(at[k]) == c.get("slot"):
            continue
        slot = _slot_name(at[k])
        if not alt:
            c.update({"slot": slot, "slot_label": cards.slot_label(slot)})
            continue
        fixed = {x: lab for x, lab in at.items() if x != k and bool((info.get(x) or {}).get("locked_now"))}
        new = assign_lineup(slots, [x for x in at if x != k] + [alt], pos, fixed=fixed,
                            prefer_code={x: code[lab] for x, lab in at.items()}, prefer_label=at)
        if new is None:
            continue                                         # no legal seat for him from here: the call as it was
        chain, lab, seen = [], at[k], set()
        while lab not in seen:                               # from the slot he leaves to the bench player's
            seen.add(lab)
            who = next((x for x, y in new.items() if y == lab), None)
            if who is None:                                  # he takes an open slot elsewhere: nobody slides
                chain = [{"kind": "enters", "player_id": alt, "position": pos(alt), "to_slot": _slot_name(new[alt])}]
                break
            chain.append({"kind": "enters" if who == alt else "slides", "player_id": who, "position": pos(who),
                          "from_slot": _slot_name(at.get(who)), "to_slot": _slot_name(lab)})
            if who == alt:
                break
            lab = at[who]
        alt_slot = _slot_name(new[alt])
        moved = alt_slot != slot
        c.update({"slot": slot, "slot_label": cards.slot_label(slot), "alt_slot": alt_slot,
                  "alt_slot_label": cards.slot_label(alt_slot) if moved else None,
                  "chain_words": LU.chain_words(chain, {x: _str((info.get(x) or {}).get("player_name")) or "a player"
                                                        for x in new}) if moved else None})


def finish(out: dict, rows: pd.DataFrame | None, current: dict[str, str] | None) -> dict:
    """IX-4's fields on a My Week answer (both paths): `recommended`, `matchup`."""
    out["recommended"] = recommend(out, rows, current)
    _seat_words(out, rows)
    out["matchup"] = matchup_summary(out)
    from . import decision_news  # ---- IZ-4: a news line sits on the decision it touches
    return decision_news.attach(out, rows)


CHECK_FIRST = "check who starts first"
BACKUP_GAP = 10.0          # docs/METRICS.md § "Starter uncertainty in a decision": a starter's week against his backup's


def _caveat_of(keys, by_key: dict, cvs: list[dict]) -> dict | None:
    """The strongest caveat a call depends on: one of its players is a quarterback or a team-QB unit of a flagged team."""
    from .provenance import WITHHOLD, _team
    hit = []
    for k in keys:
        r = by_key.get(k) or {}
        if str(r.get("position") or "").upper() not in ("QB", "TMQB"):
            continue
        hit += [c for c in cvs if _team(c.get("team")) == _team(r.get("team"))]
    if not hit:
        return None
    return next((c for c in hit if c.get("effect") == WITHHOLD), hit[0])


def rule_calls(ans: dict) -> dict:
    """The starter rule (docs/METRICS.md § "Starter uncertainty in a decision"; `provenance.effect`, as start/sit uses
    it) on My Week's calls: a call that depends on a quarterback or a team-QB slot whose starter is unclear is withheld —
    "check who starts first", both players named, no "Start"; one whose starter the sources disagree on is a lean that
    says whom it assumes, and a close one (not a clear call: under 3 points, or under 70%) is worded "check who starts
    first" too. The caveat's sentence goes into the call itself. Never raises."""
    try:
        from .provenance import SOFTEN, WITHHOLD
        cvs = [c for c in ans.get("caveats") or [] if c.get("effect") in (WITHHOLD, SOFTEN)]
        if not cvs:
            return ans
        by_key = {r.get("key"): r for r in ans.get("lineup_full") or [] if r.get("key")}
        cards_ = ans.get("cards") or []
        for c in cards_:
            cv = _caveat_of([c.get("key"), c.get("alt_key")], by_key, cvs)
            if cv:
                close = cv["effect"] == WITHHOLD or c.get("strength") != "clear"
                c["caveat"] = {"effect": cv["effect"], "words": cv.get("words"), "check_first": close}
        pname = ans.get("platform_name") or "Sleeper"
        rec_rows = (ans.get("recommended") or {}).get("rows") or []
        for a in (ans.get("actions") or []) + (ans.get("more_actions") or []):
            keys = [p.get("key") for p in (a.get("start") or []) + (a.get("sit") or [])]
            cv = _caveat_of(keys, by_key, cvs)
            if not cv:
                continue
            mine = [cards_[i] for i in a.get("cards") or [] if i < len(cards_) and cards_[i].get("caveat")]
            clear = all(x.get("strength") == "clear" for x in mine) if mine else (a.get("gain") or 0.0) >= cards.LEAN
            a["caveat"] = {"effect": cv["effect"], "words": cv.get("words"),
                           "check_first": cv["effect"] == WITHHOLD or not clear}
            a["action_unqualified"], a["reason_unqualified"] = a.get("action"), a.get("reason")
            if a["caveat"]["check_first"]:
                ins = [p.get("link") or p.get("name") for p in a.get("start") or []]
                outs = [p.get("link") or p.get("name") for p in a.get("sit") or []]
                both = _or(ins + outs) if len(ins + outs) > 1 else (ins + outs)[0] if ins + outs else "Your quarterback"
                where = f" at {a['slot_label']}" if a.get("slot_label") else ""
                a["action"] = f"{both}{where}: {CHECK_FIRST}."
                gap = a.get("gain")
                ahead = (f" By our projections {_and(ins)} {'is' if len(ins) == 1 else 'are'} about {gap:.1f} points "
                         f"ahead: less than a starter's week against his backup's (about 10 points)."
                         if gap is not None and gap < BACKUP_GAP and ins and outs else "")
                a["reason"] = f"{cv.get('words') or ''}{ahead}".strip()
                a["kind"], a["urgency"] = "close", 2
                if a.get("submitted") is False:
                    a["submitted_words"] = _there_now(a, rec_rows, pname)
            else:
                a["reason"] = f"{a.get('reason') or ''} Read it as a lean. {cv.get('words') or ''}".strip()
        for r in ans.get("review") or []:
            cv = _caveat_of([(r.get("start") or {}).get("key"), (r.get("other") or {}).get("key")], by_key, cvs)
            if cv:
                r["caveat"] = {"effect": cv["effect"], "words": cv.get("words"), "check_first": True}
                r["words"] = f"{r['words']} {cv.get('words') or ''} So {CHECK_FIRST}.".strip()
        for r in ((ans.get("recommended") or {}).get("rows") or []):
            cv = _caveat_of([r.get("key")], by_key, cvs)
            if cv:
                r["check_first"] = True
                r["check_words"] = f"Check who starts for {_team_words(cv)} before kickoff"
    except Exception:  # noqa: BLE001 - a caveat must never cost the screen
        import logging
        logging.getLogger(__name__).warning("myweek.rule_calls failed", exc_info=True)
    return ans


def _there_now(a: dict, rec_rows: list[dict], pname: str) -> str:
    """Who is in the call's slot in the submitted lineup, from the recommendation's own comparison (`now_in`): a plain
    name, never the call's bench player (he can sit on the bench, or start at another slot)."""
    starts = {p.get("key") for p in a.get("start") or [] if p.get("key")}
    rows = [r for r in rec_rows if r.get("key") in starts and r.get("now_in")]
    here = set(str(a.get("slot_label") or "").split(" · ")) - {""}
    rows = [r for r in rows if not here or r.get("slot") in here]
    if not rows:
        return f"Not in your {pname} lineup yet."
    names = [r["now_in"]["name"] for r in rows if r["now_in"].get("name")]
    return f"Your {pname} lineup has {_and(names)} there now." if names else f"That spot is open in your {pname} lineup now."


def _team_words(cv: dict) -> str:
    from . import starters
    return starters.team_name(str(cv.get("team")))
# ---- end IX-4
