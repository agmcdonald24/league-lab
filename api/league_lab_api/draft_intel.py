"""DY-1 (Iteration 39) — draft intelligence: ``GET /api/draft-intel?league=&team=`` (docs/DYNASTY.md § "Draft
intelligence"; the rules in ``league_lab.draft_intel``).

The league's draft history across its seasons (Sleeper's ``previous_league_id`` chain, up to six seasons), read on
demand from Sleeper through the same client as every other screen (fixture mode in the tests) and cached per league
for an hour (``league_lab.memo`` region ``draft_intel``: a finished draft never changes). House leagues take the same
path — the chain is the same on Sleeper, and the screen never needs the database.

Honest states, never an empty table:

* a Sleeper league with at least one draft: ``available: true`` and the answer (``build``);
* a Sleeper league whose drafts Sleeper has not run yet (a new league before its draft): ``available: false``,
  ``reason: "no_draft"`` and the sentence;
* a MyFantasyLeague / ESPN / Yahoo league: ``available: false``, ``reason: "provider"`` — draft history is read from
  Sleeper only for now (the other providers' draft calls are not built: only the Sleeper client has ``drafts``);
* a reference key (``ref:*``): the route is a decision route — ``needs_league`` (main.py's dependency).

Bucket ``research`` (ratelimit.RESEARCH_EXACT): a few cached Sleeper reads and counting.
"""

from __future__ import annotations

import time

from fastapi import APIRouter, Response
from league_lab import anyleague as A
from league_lab import draft_intel as DI
from league_lab import dynasty_values as DV
from league_lab import memo, platforms

from . import decisions as D
from .myweek import NotFound

PATH = "/api/draft-intel"
TTL_S = 3600
router = APIRouter()
_cache = memo.region("draft_intel", ttl=TTL_S, max_entries=128)

PROVIDER_WORDS = "Draft history is read from Sleeper leagues only for now."
NO_DRAFT_WORDS = "Sleeper has no completed draft for this league yet."


def _key(league: str) -> str:
    return str(league).strip().lower()


def rookie_season_lookup():
    """A Sleeper id → the player's NFL draft year (DynastyProcess's ``draft_year``, reached by id), or None without the
    value file: ``draft_class``'s lookup, the same one for this route and the recap so both classify alike. It knows
    only the players the market still lists; a pick it does not know falls back to the pick's own ``years_exp``."""
    t = DV.table()
    if not t.players:
        return None

    def rookie_season_of(sid: str) -> int | None:
        p = t.for_sleeper(sid)
        return None if p is None else p.draft_year
    return rookie_season_of


def answer(league: str, team: int | None = None) -> dict:
    """The route's body (also the e2e recording's source)."""
    provider = platforms.provider_of(league)
    if provider != "sleeper":
        short = platforms.provider_short(league)
        return {"league_id": str(league), "available": False, "reason": "provider",
                "words": f"{PROVIDER_WORDS} This is a {short} league."}
    key = _key(league)
    hit = _cache.get(key)
    if hit is None:
        t0 = time.perf_counter()
        seasons = D._od(DI.fetch_chain, A.sleeper().serving(league), A.check_id(league))
        if not any(rec["drafts"] and any(rec["picks"].get(str(d.get("draft_id")), []) for d in rec["drafts"]) for rec in seasons):
            hit = {"league_id": str(league), "league_name": seasons[0]["league"].get("name"), "available": False,
                   "reason": "no_draft", "words": NO_DRAFT_WORDS}
        else:
            hit = {"available": True, **DI.build(seasons, scoring_label=A.scoring_label, rookie_season_of=rookie_season_lookup())}
            hit["on_demand"] = {"seasons_fetched": len(seasons), "seconds": round(time.perf_counter() - t0, 3)}
        _cache.put(key, hit)
    if not hit.get("available"):
        return dict(hit)
    # the viewer's team is the only per-request part: marked on a copy, the cached answer untouched
    out = dict(hit)
    you = None
    if team is not None:
        owners = {int(r["roster_id"]): str(r.get("owner_id") or "") for r in D._od(A.sleeper().rosters, A.check_id(league))
                  if r.get("roster_id") is not None}
        if int(team) not in owners:
            raise NotFound(f"no team {team} in this league")
        you = owners[int(team)]
    out["managers"] = [dict(m, you=(m["user_id"] == you)) for m in hit["managers"]]
    out["you"] = next((m for m in out["managers"] if m["you"]), None)
    out["roster_id"] = team
    return out


def clear() -> None:
    _cache.clear()


@router.get(PATH)
def draft_intel(league: str, response: Response, team: int | None = None):
    from .main import _json
    return _json(answer(league, team), response)
