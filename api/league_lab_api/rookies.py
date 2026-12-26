"""DY-5 (Iteration 39): the dynasty rookie board — FantasyPros's rookie expert consensus as DynastyProcess publishes
it, on a league (docs/DYNASTY.md § "Rookie rankings"; the loader ``league_lab.rookie_board``; the terms in
docs/DYNASTY_TERMS.md).

``GET /api/rookies?league=<key>&position=ALL|QB|RB|WR|TE&team=<roster_id>`` — the class the page carries today (the
2026 rookies until FantasyPros flips to the 2027 prospects, between late January and early February), every rookie
in consensus order with his rank spread (best / worst / sd), his NFL team (none before the draft), who has him in
this league (through the id table's FantasyPros id → Sleeper id; a rookie the table does not know is shown by name,
with no owner and no link), the position filter, the viewer's rookies, and the source with its scrape date. A
reference key answers the list with no owners. No file: ``available: false``.

Nothing here is a projection of ours: every rank is the source's. Cached ten minutes per (league, position) in
``memo`` region ``rookies``.
"""

from __future__ import annotations

import copy
import time

from fastapi import APIRouter, Response
from league_lab import anyleague as A
from league_lab import memo
from league_lab import rookie_board as RB
from league_lab.prospect_rankings import player_key

from . import decisions as D
from . import refleague
from .dynasty import _date_words
from .main import _json
from .myweek import NotFound

router = APIRouter()
PATH = "/api/rookies"
_cache = memo.region("rookies", ttl=600, max_entries=128)
POSITIONS = ("ALL",) + RB.POSITIONS
NO_BOARD_WORDS = "The rookie board is not available right now."
STAGE_WORDS = {
    "pre_draft": "before the NFL draft: the experts' pre-draft board, no NFL teams yet",
    "post_draft": "after the NFL draft: this class as it stands today",
}


def _position(v: str | None) -> str:
    s = (v or "ALL").strip().upper()
    return s if s in POSITIONS else "ALL"


def _source(b: RB.Board) -> dict:
    return {**RB.SOURCE, "scrape_date": b.scrape_date, "date_words": _date_words(b.scrape_date)}


def board() -> RB.Board:
    """The class without the players who are back in college: those of the next class's board and rankings."""
    b = RB.table()
    if b.stage != "post_draft" or b.class_year is None:
        return b
    from . import prospects
    d = prospects.answer(b.class_year + 1)
    return RB.declared(b, {player_key(r["name"], r["position"]) for r in d.get("rows") or []} if d.get("available") else ())


def build(league: str, position: str | None) -> dict:
    b = board()
    if not b.rookies:
        return {"available": False, "reason": "no_board", "words": NO_BOARD_WORDS, "league_id": league, "source": _source(b)}
    if refleague.is_reference(league):
        name, rosters, names = refleague.label(league), [], {}
    else:
        cl = A.sleeper()
        lg = D._od(cl.league, league)
        rosters = D._od(cl.rosters, league)
        users = D._od(cl.users, league)
        names = A.team_names(rosters, users)
        name = str(lg.get("name") or f"League {league}")
    pos = _position(position)
    owner: dict[str, int] = {}
    for r in rosters:
        for p in r.get("players") or []:
            owner.setdefault(str(p), int(r["roster_id"]))
    rows = []
    for r in b.ranked(None if pos == "ALL" else pos):
        rid = owner.get(r.sleeper_id or "")
        d = RB.rookie_dict(r)
        d.update(rostered_by_roster_id=rid, rostered_by_team=names.get(rid, {}).get("team_name") if rid else None,
                 yours=False)
        rows.append(d)
    by_pos = {p: sum(1 for r in b.rookies if r.position == p) for p in RB.POSITIONS}
    rostered = sum(1 for r in b.rookies if owner.get(r.sleeper_id or "")) if rosters else None
    class_words = (f"the {b.class_year} class" if b.class_year else "the class on the page")
    return {"available": True, "league_id": league, "league_name": name, "position": pos,
            "class_year": b.class_year, "stage": b.stage, "stage_words": STAGE_WORDS.get(b.stage or "", ""),
            "class_words": class_words, "fa_share": b.fa_share,
            "rows": rows, "total": len(rows), "n_rookies": len(b.rookies), "by_position": by_pos,
            "unmapped": b.unmapped, "returned": b.n_returned, "rostered": rostered, "ownership": bool(rosters),
            "source": _source(b), "you": None}


def answer(league: str, position: str | None = None, team: int | None = None) -> dict:
    key = (league.strip().lower(), _position(position))
    out = _cache.get(key)
    if out is None:
        t0 = time.perf_counter()
        out = build(league, position)
        out["on_demand"] = {"seconds": round(time.perf_counter() - t0, 3)}
        _cache.put(key, out)
    if team is None or not out.get("available"):
        return out
    if not out.get("ownership"):
        raise NotFound("a reference league has no teams")
    out = copy.deepcopy(out)
    for r in out["rows"]:
        r["yours"] = r.get("rostered_by_roster_id") == int(team)
    mine = [r for r in out["rows"] if r["yours"]]
    out["you"] = {"roster_id": int(team), "rookies": mine, "n": len(mine)}
    return out


def clear() -> None:
    _cache.clear()


@router.get(PATH)
def rookies(league: str, response: Response, position: str | None = None, team: int | None = None):
    return _json(answer(league, position, team), response)
