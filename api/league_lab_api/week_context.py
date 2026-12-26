"""MW-2 (ISAF mobile navigation, PR 2 · "Give Week the right context"): the one short line above the matchup on My Week
— where this team stands in the season — and the facts the page lays itself out by.

The order of evidence (the brief: "never infer elimination, seeding or bracket assignment from rank alone"):

1. **The bracket** (Sleeper's winners and losers brackets, `analytics.mart_league_playoff_bracket`), once the league is
   in its playoff weeks (`playoff_week_start` known and reached): the round the team actually plays ("Playoff
   semifinal", "Consolation", "Playoff bye"), and `eliminated` — True only when the bracket says so (the team lost a
   title-bracket game, or a complete title bracket does not hold it).
2. **The standings** (`mart_league_standings`): rank and field size, "5th of 10 · 4 playoff spots" — a fact about the
   table, never a seed or an elimination. Needs the league's `playoff_teams`.
3. Neither (the settings unknown, no standings): no label. A guess is not shown.

`context(...)` is pure (synthetic data in api/tests/test_mw2.py); `load(...)` reads the three tables and never fails
My Week (a table missing on the hosted copy, e.g. before the sync that adds the bracket mart: the bracket is "missing").
"""

from __future__ import annotations

import logging
from collections.abc import Iterable, Mapping
from typing import Any

import pandas as pd

from .db import query

log = logging.getLogger(__name__)

# Sleeper: a trade deadline past the last week (99) is "no deadline"
NO_DEADLINE_FROM = 19

SETTINGS_SQL = """select to_jsonb(d) ->> 'league_type' as league_type, to_jsonb(d) ->> 'status' as status,
                         (to_jsonb(d) ->> 'num_teams')::integer as num_teams,
                         (to_jsonb(d) ->> 'playoff_teams')::integer as playoff_teams,
                         (to_jsonb(d) ->> 'playoff_week_start')::integer as playoff_week_start,
                         (to_jsonb(d) ->> 'trade_deadline_week')::integer as trade_deadline_week
                  from analytics.dim_league_season as d where league_id = %s"""
STANDINGS_SQL = "select roster_id, standing from analytics.mart_league_standings where league_id = %s"
BRACKET_SQL = """select bracket_type, match_no, round, roster_id_1, roster_id_2, winner_roster_id, loser_roster_id,
                        place_decided
                 from analytics.mart_league_playoff_bracket where league_id = %s order by bracket_type, round, match_no"""


def ordinal(n: int) -> str:
    n = int(n)
    suffix = "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def _int(v: Any) -> int | None:
    if v is None:
        return None
    try:
        if pd.isna(v):
            return None
    except (TypeError, ValueError):
        pass
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def _match(m: Mapping[str, Any]) -> dict:
    return {"bracket_type": str(m.get("bracket_type") or ""), "match_no": _int(m.get("match_no")),
            "round": _int(m.get("round")), "t1": _int(m.get("roster_id_1")), "t2": _int(m.get("roster_id_2")),
            "w": _int(m.get("winner_roster_id")), "l": _int(m.get("loser_roster_id")), "p": _int(m.get("place_decided"))}


def _in(m: dict, rid: int) -> bool:
    return rid in (m["t1"], m["t2"], m["w"], m["l"])


def _round_words(m: dict, n_rounds: int) -> str:
    """A title-bracket game's name: by its place when it decides one, else by how far it is from the last round."""
    p, r = m["p"], m["round"]
    if p == 1 or (p is None and r == n_rounds):
        return "Playoff final"
    if p is not None:
        return f"{ordinal(p)}-place game"
    if r == n_rounds - 1:
        return "Playoff semifinal"
    if r == n_rounds - 2:
        return "Playoff quarterfinal"
    return f"Playoff round {r}"


def game_labels(matches: Iterable[Mapping[str, Any]]) -> dict[frozenset, str]:
    """{the two rosters: what their bracket game is} for the games the brackets hold ("Playoff final", "3rd-place
    game", "Consolation"). Two teams that met twice: the game still to be decided, else the later round."""
    ms = [m for m in map(_match, matches) if m["round"] is not None and m["t1"] is not None and m["t2"] is not None]
    n_rounds = max((m["round"] for m in ms if m["bracket_type"] == "winners"), default=0)
    out: dict[frozenset, str] = {}
    for m in sorted(ms, key=lambda m: (m["w"] is None, m["round"])):
        out[frozenset((m["t1"], m["t2"]))] = (_round_words(m, n_rounds) if m["bracket_type"] == "winners"
                                              else "Consolation")
    return out


def playoff_labels(league_id: str, week: int | None) -> dict[frozenset, str]:
    """`game_labels` of a league the nightly loads, in its playoff weeks only; {} otherwise or when unreadable."""
    s = (_rows(SETTINGS_SQL, league_id) or [{}])[0]
    pws = _int(s.get("playoff_week_start"))
    if week is None or not pws or week < pws:
        return {}
    return game_labels(_rows(BRACKET_SQL, league_id) or [])


def _trade_deadline(week: int | None, deadline: int | None) -> dict | None:
    if deadline is None or deadline <= 0:
        return None
    if deadline >= NO_DEADLINE_FROM:
        return {"week": None, "state": "none", "words": "No trade deadline"}
    if week is None or week > deadline:
        return {"week": deadline, "state": "closed", "words": f"Trade deadline passed (week {deadline})"}
    if week == deadline:
        return {"week": deadline, "state": "this_week", "words": f"Trade deadline this week (week {deadline})"}
    return {"week": deadline, "state": "open", "words": f"Trade deadline: week {deadline}"}


def _bracket_state(rid: int, matches: list[dict], playoff_teams: int | None) -> dict | None:
    """The team's place in the brackets as the brackets hold it; None when the brackets say nothing about it."""
    by_type: dict[str, list[dict]] = {}
    for m in matches:
        if m["round"] is not None:
            by_type.setdefault(m["bracket_type"], []).append(m)
    winners = by_type.get("winners", [])
    if not winners:
        return None
    for btype in ("winners", "losers"):
        ms = by_type.get(btype, [])
        mine = [m for m in ms if _in(m, rid)]
        if not mine:
            continue
        n_rounds = max(m["round"] for m in ms)
        pending = sorted((m for m in mine if m["w"] is None), key=lambda m: m["round"])
        open_rounds = [m["round"] for m in ms if m["w"] is None]
        current = min(open_rounds) if open_rounds else None
        if btype == "winners":
            lost_title = any(m["l"] == rid and (m["p"] is None or m["p"] == 1) for m in mine)
            won_final = any(m["w"] == rid and m["p"] == 1 for m in mine)
            if pending:
                m = pending[0]
                played_before = any(x["round"] < m["round"] for x in mine)
                if current is not None and m["round"] > current and not played_before:
                    return {"bracket": "winners", "label": "Playoff bye", "bye": True, "eliminated": False,
                            "season_over": False, "round": current}
                return {"bracket": "winners", "label": _round_words(m, n_rounds), "bye": False,
                        "eliminated": lost_title, "season_over": False, "round": m["round"]}
            if won_final:
                return {"bracket": "winners", "label": "Champion", "bye": False, "eliminated": False,
                        "season_over": True, "round": None}
            last = max(mine, key=lambda m: m["round"])
            if last["p"] == 1:                                   # lost the final
                label = "Runner-up"
            elif last["p"] is not None:                          # a placement game, decided
                label = f"Finished {ordinal(last['p'] if last['w'] == rid else last['p'] + 1)}"
            else:
                label = "Out of the playoffs"
            return {"bracket": "winners", "label": label, "bye": False, "eliminated": True, "season_over": True,
                    "round": None}
        # the losers bracket: membership is the fact (a team in it is not playing for the title)
        if pending:
            m = pending[0]
            played_before = any(x["round"] < m["round"] for x in mine)
            bye = current is not None and m["round"] > current and not played_before
            return {"bracket": "losers", "label": "Consolation bye" if bye else "Consolation", "bye": bye,
                    "eliminated": True, "season_over": False, "round": current if bye else m["round"]}
        return {"bracket": "losers", "label": "Season over", "bye": False, "eliminated": True, "season_over": True,
                "round": None}
    # in neither bracket: out of the title race only when the title bracket is complete (every playoff team in it)
    title_teams = {t for m in winners for t in (m["t1"], m["t2"], m["w"], m["l"]) if t is not None}
    if playoff_teams and len(title_teams) >= playoff_teams:
        return {"bracket": None, "label": "Missed the playoffs", "bye": False, "eliminated": True, "season_over": True,
                "round": None}
    return None


def context(*, roster_id: int, week: int | None, settings: Mapping[str, Any] | None,
            standings: Iterable[Mapping[str, Any]] | None, bracket: Iterable[Mapping[str, Any]] | None) -> dict:
    """{phase, label, source, bracket, bye, eliminated, season_over, league_type, rank, of, playoff_teams,
    trade_deadline, why_no_label}. `bracket` None = the bracket table was not readable (missing); [] = no rows."""
    s = dict(settings or {})
    league_type = s.get("league_type") if s.get("league_type") in ("redraft", "keeper", "dynasty") else None
    pws, pteams = _int(s.get("playoff_week_start")), _int(s.get("playoff_teams"))
    pws = pws if pws and pws > 0 else None
    pteams = pteams if pteams and pteams > 0 else None
    status = s.get("status")
    out: dict[str, Any] = {"phase": None, "label": None, "source": None, "bracket": None, "bye": False,
                           "eliminated": False, "season_over": False, "league_type": league_type, "rank": None,
                           "of": None, "tied": False, "playoff_teams": pteams, "playoff_week_start": pws,
                           "bracket_round": None, "bracket_missing": False, "trade_deadline": None,
                           "why_no_label": None}
    if week is None or status in ("pre_draft", "drafting"):
        out.update(phase="offseason", label="Offseason", source="season")
        return out
    out["trade_deadline"] = _trade_deadline(week, _int(s.get("trade_deadline_week")))
    out["phase"] = None if pws is None else ("playoffs" if week >= pws else "regular")
    # 1. the bracket (only in the playoff weeks: a bracket read before them is not the season's)
    if out["phase"] == "playoffs" and bracket:
        st = _bracket_state(int(roster_id), [_match(m) for m in bracket], pteams)
        if st is not None:
            out.update(label=st["label"], source="bracket", bracket=st["bracket"], bye=st["bye"],
                       eliminated=st["eliminated"], season_over=st["season_over"], bracket_round=st["round"])
    # 2. the standings: rank and field size, the facts of the table (never a seed, never "out")
    rows = [dict(r) for r in standings or []]
    me = next((r for r in rows if _int(r.get("roster_id")) == int(roster_id)), None)
    rank = _int(me.get("standing")) if me else None
    if rank is not None:
        n = _int(s.get("num_teams")) or len(rows)
        out.update(rank=rank, of=n, tied=sum(1 for r in rows if _int(r.get("standing")) == rank) > 1)
    if out["label"] is None:
        if rank is not None and pteams is not None:
            spots = f"{pteams} playoff {'spot' if pteams == 1 else 'spots'}"
            out.update(label=f"{'T-' if out['tied'] else ''}{ordinal(rank)} of {out['of']} · {spots}", source="standings")
        else:
            out["why_no_label"] = ("the league's playoff settings are not known" if pteams is None
                                   else "no standings yet")
    if out["phase"] == "playoffs" and out["source"] != "bracket":
        out["bracket_missing"] = True                   # the playoff weeks without a bracket that names this team
    return out


def _rows(sql: str, league_id: str) -> list[dict] | None:
    try:
        df = query(sql, (league_id,))
    except Exception:  # noqa: BLE001 - My Week never fails for its context line (a table not on this copy yet)
        log.warning("week context: %s unreadable for %s", sql.split("from", 1)[1].split()[0], league_id, exc_info=True)
        return None
    return df.to_dict("records")


def load(league_id: str, roster_id: int, week: int | None) -> dict:
    settings = _rows(SETTINGS_SQL, league_id)
    return context(roster_id=int(roster_id), week=week, settings=settings[0] if settings else None,
                   standings=_rows(STANDINGS_SQL, league_id), bracket=_rows(BRACKET_SQL, league_id))


SLEEPER_TYPE = {0: "redraft", 1: "keeper", 2: "dynasty"}


def from_payload(roster_id: int, week: int | None, league: Mapping[str, Any] | None, rosters: list[dict] | None) -> dict:
    """The on-demand path (a league the nightly does not load): the league payload's settings (Sleeper's shape; a
    provider whose adapter does not carry them gets no label) and the roster payloads' standing. No bracket is read
    here: in the playoff weeks the line falls back to rank and field size and says the bracket is missing."""
    lg = dict(league or {})
    st = lg.get("settings") or {}
    settings = {"league_type": SLEEPER_TYPE.get(_int(st.get("type"))) if "type" in st else None,
                "status": lg.get("status"), "num_teams": st.get("num_teams"), "playoff_teams": st.get("playoff_teams"),
                "playoff_week_start": st.get("playoff_week_start"), "trade_deadline_week": st.get("trade_deadline")}
    standings = None
    if rosters:
        from league_lab import anyleague as A
        try:
            standings = [{"roster_id": rid, "standing": r["standing"]} for rid, r in A.records(rosters).items()]
        except (KeyError, TypeError, ValueError):
            standings = None
    return context(roster_id=int(roster_id), week=week, settings=settings, standings=standings, bracket=None)
