"""MS-1 (My Season) — story assembly for one manager's season (docs/MY_SEASON.md).

Pure: takes what ``replay`` and ``roster_stories`` computed and turns it into the page's head (record, finish, the
league's format, the postseason state) and its stories — one lead and at most three links — with every headline,
figure and caveat generated from the computed facts (no number is written here that a calculation did not produce).

Lead order (the brief): a supported playoff change first, then a changed win, then a roster or draft finding; a team
that made the playoffs is told what got it there (its rookies, its depth) before a what-if about a game it lost.
The postseason state comes from Sleeper's winners bracket, never from the finishing place: fifth is not "eliminated"
in a six-team bracket.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

NUMBER_WORDS = {1: "one", 2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven", 8: "eight", 9: "nine",
                10: "ten", 11: "eleven", 12: "twelve"}
POSTSEASON_WORDS = {
    "alive": "Still alive in the playoffs",
    "champion": "Champion",
    "eliminated": "Out of the playoffs",
    "out": "Missed the playoffs",
    "regular_season": "Regular season still going",
    "unknown": "Playoff picture not set",
}


def words(n: int) -> str:
    return NUMBER_WORDS.get(int(n), str(n))


def ordinal(n: int | None) -> str:
    if n is None:
        return "—"
    return f"{n}{'th' if 11 <= n % 100 <= 13 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def record(line: Mapping) -> str:
    w, lo, t = int(line.get("wins") or 0), int(line.get("losses") or 0), int(line.get("ties") or 0)
    return f"{w}–{lo}" + (f"–{t}" if t else "")


def last_name(name: str | None) -> str:
    parts = str(name or "").replace(" Jr.", "").replace(" Sr.", "").replace(" III", "").replace(" II", "").split()
    return parts[-1] if parts else str(name or "")


def weeks_words(weeks: Iterable[int]) -> str:
    ws = sorted({int(w) for w in weeks})
    if not ws:
        return ""
    if len(ws) == 1:
        return f"Week {ws[0]}"
    return "Weeks " + ", ".join(str(w) for w in ws[:-1]) + f" and {ws[-1]}"


def runs(weeks: Iterable[int]) -> str:
    """6, 7, 9–14."""
    ws = sorted({int(w) for w in weeks})
    out, i = [], 0
    while i < len(ws):
        j = i
        while j + 1 < len(ws) and ws[j + 1] == ws[j] + 1:
            j += 1
        out.append(str(ws[i]) if j == i else f"{ws[i]}, {ws[j]}" if j == i + 1 else f"{ws[i]}–{ws[j]}")
        i = j + 1
    return ", ".join(out)


# ------------------------------------------------------------------------------------------------ the head
def league_format(league: Mapping) -> dict:
    """{teams, qb, ppr, bonuses, kind, playoff_teams, label} from the league's own settings."""
    st = league.get("settings") or {}
    sc = league.get("scoring_settings") or {}
    slots = [str(s) for s in league.get("roster_positions") or []]
    qb = "Superflex" if ("SUPER_FLEX" in slots or slots.count("QB") >= 2) else "1QB"
    ppr = float(sc.get("rec") or 0.0)
    bonuses = any(str(k).startswith("bonus_") and float(v or 0) for k, v in sc.items()) or float(sc.get("pass_td") or 4) > 4
    kind = {2: "dynasty", 1: "keeper"}.get(int(st.get("type") or 0), "redraft")
    teams = int(st.get("num_teams") or league.get("total_rosters") or 0)
    places = int(st.get("playoff_teams") or 0)
    ppr_word = {0.0: "standard", 0.5: "half PPR", 1.0: "full PPR"}.get(ppr, f"{ppr:g} PPR")
    label = " · ".join(x for x in (f"{teams} teams" if teams else "", qb, ppr_word + (" with bonuses" if bonuses else ""),
                                   f"{words(places).capitalize()} playoff spots" if places else "") if x)
    return {"teams": teams, "qb": qb, "ppr": ppr, "bonuses": bool(bonuses), "kind": kind, "playoff_teams": places,
            "label": label}


def postseason(league: Mapping, bracket: list[Mapping] | None, roster_id: int, made_playoffs: bool | None) -> str:
    """alive | champion | eliminated | out | regular_season | unknown, from the winners bracket."""
    status = str(league.get("status") or "")
    if status not in ("post_season", "complete"):
        return "regular_season"
    br = [m for m in (bracket or []) if isinstance(m, Mapping)]
    if not br:
        return "unknown" if made_playoffs is None else ("unknown" if made_playoffs else "out")
    teams = {m.get("t1") for m in br} | {m.get("t2") for m in br}
    rid = int(roster_id)
    if rid not in teams:
        return "out"
    final = next((m for m in br if m.get("p") == 1), None)
    if final is not None and final.get("w") == rid:
        return "champion"
    if any(m.get("l") == rid for m in br):
        return "eliminated"
    return "alive" if status == "post_season" else "eliminated"


# ------------------------------------------------------------------------------------------------ the stories
def _swap_name(baseline_weeks: Mapping[int, Mapping], swap: Mapping, key: str) -> str | None:
    wk = baseline_weeks.get(int(swap["week"])) or {}
    pid = str(swap.get(f"{key}_id") or swap.get(key) or "")
    for p in list(wk.get("starters") or []) + list(wk.get("bench") or []):
        if str(p.get("player_id")) == pid:
            return p.get("name")
    return None


def lineup_story(ls: Mapping, team: Mapping, fmt: Mapping, weeks_by_no: Mapping[int, Mapping]) -> dict | None:
    """The replay's headline from its lead solution and that solution's replay."""
    if not ls.get("available") or not ls.get("solution") or not ls.get("replay"):
        return None
    sol, rp = ls["solution"], ls["replay"]
    swaps = list(sol.get("swaps") or [])
    ins = [_swap_name(weeks_by_no, s, "in") for s in swaps]
    same = len(set(ins)) == 1 and ins[0]
    n = len(swaps)
    a, b = rp.get("actual") or {}, rp.get("replay") or {}
    wk = weeks_words(s["week"] for s in swaps)
    if sol.get("qualifies"):
        lead = (f"{words(n).capitalize()} {last_name(ins[0])} start{'s' if n > 1 else ''}" if same
                else f"{words(n).capitalize()} lineup change{'s' if n > 1 else ''}")
        headline = f"{lead} would have put you in."
    else:
        lead = f"Starting {last_name(ins[0])}" if same else f"{words(n).capitalize()} lineup change{'s' if n > 1 else ''}"
        gained = int(sol.get("wins_gained") or 0)
        headline = f"{lead} would have won {words(gained)} more game{'s' if gained != 1 else ''}."
    figures = [{"label": "Record", "value": f"{record(a)} → {record(b)}"},
               {"label": "Finish", "value": f"{ordinal(a.get('standing'))} → {ordinal(b.get('standing'))}"},
               {"label": "Points", "value": f"+{float(sol.get('points_gained') or 0):,.2f}"}]
    places = int(fmt.get("playoff_teams") or 0)
    tags = ["Hindsight", wk] + ([f"{words(places).capitalize()} playoff spots"] if places else [])
    assumed = (sol.get("availability") or "assumed") != "verified"
    caveat = None
    if assumed:
        caveat = ("Assuming both swaps were available" if n == 2 else
                  "Assuming the swap was available" if n == 1 else "Assuming every swap was available")
    action = {"label": f"Replay {'both weeks' if n == 2 else 'the week' if n == 1 else 'the weeks'}", "story": "lineup"}
    return {"key": "lineup", "headline": headline, "figures": figures, "tags": tags, "caveat": caveat, "action": action,
            "qualifies": bool(sol.get("qualifies")), "one_way_in": int(ls.get("n_solutions") or 0) > 1}


def rookies_story(rs: Mapping) -> dict | None:
    if not rs.get("available") or not rs.get("rows"):
        return None
    tot = rs.get("totals") or {}
    rows = rs["rows"]
    n = int(tot.get("selections") or len(rows))
    top = rs.get("top") or None
    starts = int(tot.get("starts") or 0)
    sp = float(tot.get("starting_points") or 0.0)
    if starts == 0:
        return {"key": "rookies", "headline": f"None of your {words(n)} rookie picks started a game for you.",
                "figures": [{"label": "Selections", "value": str(n)}, {"label": "Starts", "value": "0"}],
                "tags": [f"{rs.get('season')} rookie draft", "Starts for this team"], "caveat": None,
                "action": {"label": f"See all {words(n)} picks", "story": "rookies"}}
    best = next((r for r in rows if top and str(r.get("player_id")) == str(top.get("player_id"))), None)
    share = float((top or {}).get("share") or 0.0)
    if best is not None and n > 1 and share >= 0.5:
        headline = f"One pick scored {round(share * 100)}% of your rookie class’s starting points."
    else:
        headline = f"Your rookie class started {words(starts)} time{'s' if starts != 1 else ''} for {sp:,.1f} points."
    figures = []
    if best is not None:
        figures = [{"label": "Player", "value": best.get("name")}, {"label": "Pick", "value": f"Pick {best.get('pick')}"},
                   {"label": "Starting points", "value": f"{float(best.get('starting_points') or 0):,.1f} points in "
                                                         f"{int(best.get('starts') or 0)} start{'s' if int(best.get('starts') or 0) != 1 else ''}"}]
    return {"key": "rookies", "headline": headline, "figures": figures,
            "tags": [f"{rs.get('season')} rookie draft", "Starting points for this team"], "caveat": None,
            "action": {"label": f"See all {words(n)} picks" if n > 1 else "See the pick", "story": "rookies"}}


def depth_story(ds: Mapping) -> dict | None:
    if not ds.get("available") or not ds.get("pair"):
        return None
    older, younger = ds["pair"]["older"], ds["pair"]["younger"]
    together = list(ds.get("weeks_together") or [])
    n = len(together)
    headline = f"{last_name(older.get('name'))} and {last_name(younger.get('name'))} started together {words(n)} times."
    lost = float((ds.get("totals") or {}).get("lost") or 0.0)
    change = (f"−{lost:,.1f} points across those weeks" if lost > 0 else
              f"+{-lost:,.1f} points: the bench outscored him in those weeks" if lost < 0 else "no change across those weeks")
    figures = [{"label": "Question", "value": f"How deep is your lineup if {last_name(older.get('name'))} leaves?"},
               {"label": "Weeks together", "value": runs(together)},
               {"label": "Historical ceiling", "value": change}]
    return {"key": "depth", "headline": headline, "figures": figures, "tags": ["Historical ceiling", "Actual scores"],
            "caveat": "Re-seats the whole eligible lineup on that week's actual scores", "action": {"label": "See the replacement", "story": "depth"}}


def assemble(team: Mapping, fmt: Mapping, ls: Mapping, rs: Mapping, ds: Mapping, weeks: list[Mapping]) -> tuple[dict | None, list[dict]]:
    """(lead, more): the brief's order; at most three links after the lead."""
    by_no = {int(w["week"]): w for w in weeks}
    lineup = lineup_story(ls, team, fmt, by_no)
    rookies = rookies_story(rs)
    depth = depth_story(ds) if fmt.get("kind") == "dynasty" else None   # veteran reliance: a dynasty question
    made = bool(team.get("made_playoffs"))
    order: list[dict | None]
    if lineup is not None and lineup.get("qualifies") and not made:
        order = [lineup, rookies, depth]
    elif made:
        order = [rookies, depth, lineup]
    else:
        order = [lineup, rookies, depth]
    stories = [s for s in order if s is not None]
    return (stories[0] if stories else None), stories[1:4]


def jsonable(v: Any) -> Any:
    """Decimals and tuples out of a nested answer (the modules below already round)."""
    from decimal import Decimal
    if isinstance(v, Decimal):
        return round(float(v), 2)
    if isinstance(v, Mapping):
        return {str(k): jsonable(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [jsonable(x) for x in v]
    return v
