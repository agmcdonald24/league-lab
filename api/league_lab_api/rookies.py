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


def _availability_words(label: str | None, reason: str | None) -> str | None:
    if label is None:
        return None
    if label == "identity_unresolved":
        return f"{RB.UNRESOLVED_WORDS.get(reason or '', 'not matched')}: ownership not checked"
    if label == "data_unavailable":
        return RB.NO_ROSTERS_WORDS.get(reason or "", RB.AVAILABILITY_WORDS[label])
    return RB.AVAILABILITY_WORDS[label]


def _source(b: RB.Board) -> dict:
    return {**RB.SOURCE, "scrape_date": b.scrape_date, "date_words": _date_words(b.scrape_date)}


def build(league: str, position: str | None) -> dict:
    b = RB.table()
    if not b.rookies:
        return {"available": False, "reason": "no_board", "words": NO_BOARD_WORDS, "league_id": league, "source": _source(b)}
    real = not refleague.is_reference(league)
    if not real:
        name, rosters, names = refleague.label(league), [], {}
    else:
        cl = A.sleeper()
        lg = D._od(cl.league, league)
        rosters = D._od(cl.rosters, league)
        users = D._od(cl.users, league)
        names = A.team_names(rosters, users)
        name = str(lg.get("name") or f"League {league}")
    pos = _position(position)
    owner, why = (None, None) if not real else RB.owner_map(rosters)
    labels: dict[str, tuple[str, str | None]] = {}
    rows = []
    for r in b.rookies:
        lab, reason = RB.availability(r, owner) if real else (None, None)
        labels[r.fp_id or r.name] = (lab, reason)
        if pos != "ALL" and r.position != pos:
            continue
        rid = owner.get(r.sleeper_id or "") if owner else None
        d = RB.rookie_dict(r)
        d.update(rostered_by_roster_id=rid, rostered_by_team=names.get(rid, {}).get("team_name") if rid else None,
                 yours=False, availability=lab, availability_reason=reason if lab != "data_unavailable" else why,
                 availability_words=_availability_words(lab, reason if lab != "data_unavailable" else why))
        rows.append(d)
    by_pos = {p: sum(1 for r in b.rookies if r.position == p) for p in RB.POSITIONS}
    counts = counts_by_pos = None
    if real:
        counts = RB.availability_counts(lab for lab, _ in labels.values())
        counts["mine"] = None                                  # the viewer's, a subset of rostered: set per request
        counts_by_pos = {p: RB.availability_counts(labels[r.fp_id or r.name][0] for r in b.rookies if r.position == p)
                         for p in RB.POSITIONS}
    class_words = (f"the {b.class_year} class" if b.class_year else "the class on the page")
    return {"available": True, "league_id": league, "league_name": name, "position": pos,
            "class_year": b.class_year, "stage": b.stage, "stage_words": STAGE_WORDS.get(b.stage or "", ""),
            "class_words": class_words, "fa_share": b.fa_share,
            "rows": rows, "total": len(rows), "n_rookies": len(b.rookies), "by_position": by_pos,
            "unmapped": b.unmapped, "rostered": counts["rostered"] if counts and owner is not None else None,
            "ownership": real,
            # ownership is this league's and says so: the screen shows it only for the league it asked about
            "ownership_league": {"league_id": league, "league_name": name} if real else None,
            "ownership_readable": owner is not None if real else None,
            "ownership_unreadable_words": RB.NO_ROSTERS_WORDS.get(why or "") if real and owner is None else None,
            "counts": counts, "counts_by_position": counts_by_pos,
            "availability_words": dict(RB.AVAILABILITY_WORDS),
            "source": _source(b), "you": None}


def answer(league: str, position: str | None = None, team: int | None = None) -> dict:
    """One build per league holds the whole class; the position and the viewer's team are applied to a copy."""
    key = league.strip().lower()
    out = _cache.get(key)
    if out is None:
        t0 = time.perf_counter()
        out = build(league, None)
        out["on_demand"] = {"seconds": round(time.perf_counter() - t0, 3)}
        _cache.put(key, out)
    if not out.get("available"):
        return out
    pos = _position(position)
    if team is not None and not out.get("ownership"):
        raise NotFound("a reference league has no teams")
    if team is None and pos == "ALL":
        return out
    out = copy.deepcopy(out)
    if team is not None:
        for r in out["rows"]:
            r["yours"] = r.get("rostered_by_roster_id") == int(team)
        mine = [r for r in out["rows"] if r["yours"]]              # the whole class: "yours" never depends on a filter
        out["you"] = {"roster_id": int(team), "rookies": mine, "n": len(mine)}
        if out.get("counts"):
            out["counts"]["mine"] = len(mine)                      # ⊂ rostered: a row is yours only through its owner
            for p, c in (out.get("counts_by_position") or {}).items():
                c["mine"] = sum(1 for r in mine if r["position"] == p)
    if pos != "ALL":
        out["rows"] = [r for r in out["rows"] if r["position"] == pos]
        out["position"], out["total"] = pos, len(out["rows"])
    return out


def clear() -> None:
    _cache.clear()


@router.get(PATH)
def rookies(league: str, response: Response, position: str | None = None, team: int | None = None):
    return _json(answer(league, position, team), response)
