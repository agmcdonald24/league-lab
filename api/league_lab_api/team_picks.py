"""PR 3 (ISAF Mobile Navigation): a dynasty team's draft picks — ``GET /api/team/picks?league=&team=``.

The rule is ``league_lab.pick_ownership`` (the grid: open seasons × configured rounds × original rosters, moved only by
Sleeper's traded-pick rows); this route reads the league, its rosters and users, its traded picks and its drafts from
Sleeper on demand (the same client as every screen; fixture mode in the tests) and answers the team's view:

* ``owned``: every pick the team holds, its own and acquired, each with its origin (``2027 3rd · from Them GriDDy
  Njigba's``) and a link to the class board in the league's format (``/prospects?class=2027&format=superflex``) and that
  class's film (``/film?level=college&class_year=2027``);
* ``traded_away``: the team's own picks someone else holds, with who (``Own 2027 3rd → Taco Corp.``);
* ``by_season``: held / own / acquired / traded away / net — a swap leaves the net at 0 and the rows still say so.

Honest states, never an empty list that reads as "no picks":

* not a dynasty league (Sleeper ``settings.type`` ≠ 2): ``available: false, reason: "not_dynasty"`` — the screen draws
  nothing on a redraft or keeper roster;
* a MyFantasyLeague / ESPN / Yahoo league: ``available: false, reason: "provider"`` (traded picks are read from Sleeper);
* traded picks unreadable (Sleeper failed and nothing is kept): ``ownership_known: false`` and every pick
  ``certain: false`` with the sentence; a traded row that cannot be placed marks only its pick, with ``issues``;
* the league's rounds unknown: ``available: false, reason: "no_rounds"``.

Bucket ``research`` (ratelimit.RESEARCH_EXACT): a few cached Sleeper reads. The answer is cached five minutes per league (not
while the traded picks are unread).
"""

from __future__ import annotations

import time
from urllib.parse import urlencode

from fastapi import APIRouter, Response
from league_lab import anyleague as A
from league_lab import dynasty_values as DV
from league_lab import memo, platforms
from league_lab import pick_ownership as PO

from . import decisions as D
from .myweek import NotFound

PATH = "/api/team/picks"
router = APIRouter()
_cache = memo.region("team_picks", ttl=300, max_entries=128)

PROVIDER_WORDS = "Draft-pick ownership is read from Sleeper leagues only for now."
NOT_DYNASTY_WORDS = "This is not a dynasty league: its picks are not kept from year to year."
NO_ROUNDS_WORDS = "The league's settings do not say how many rounds its rookie draft has."
UNREAD_WORDS = ("Sleeper did not answer for the traded picks, so who holds each pick is not confirmed: "
                "the picks below are listed with their original teams.")
FORMAT = {"sf": "superflex", "1qb": "1qb"}


def _key(league: str) -> str:
    return str(league).strip().lower()


def _links(season: int, fmt: str) -> dict:
    return {"board_href": "/prospects?" + urlencode({"class": season, "format": fmt}),
            "film_href": "/film?" + urlencode({"level": "college", "class_year": season})}


def _league_grid(league: str) -> dict:
    lid = A.check_id(league)
    sl = A.sleeper().serving(league)
    lg = D._od(sl.league, lid)
    if not PO.is_dynasty(lg):
        return {"league_id": str(league), "league_name": lg.get("name"), "available": False, "reason": "not_dynasty",
                "words": NOT_DYNASTY_WORDS}
    rosters = D._od(sl.rosters, lid)
    users = D._od(sl.users, lid)
    names = A.team_names(rosters, users)
    try:
        drafts = sl.drafts(lid)
    except (A.SleeperUnavailable, A.SleeperBusy):
        drafts = []                       # no order known: picks show their round only
    try:
        traded: list[dict] | None = sl.traded_picks(lid)
    except (A.SleeperUnavailable, A.SleeperBusy):
        traded = None                     # said, never guessed: every pick unconfirmed
    grid = PO.build(lg, rosters, names, traded, drafts)
    if grid["rounds"] is None:
        return {"league_id": str(league), "league_name": lg.get("name"), "available": False, "reason": "no_rounds",
                "words": NO_ROUNDS_WORDS}
    flavour = DV.flavour_for(lg.get("roster_positions") or [])
    fmt = FORMAT[flavour]
    for p in grid["picks"]:
        p.update(_links(p["season"], fmt))
    return {"league_id": str(league), "league_name": lg.get("name"), "available": True, "format": fmt,
            "format_words": "Superflex" if fmt == "superflex" else "1QB", "grid": grid, "names": names,
            "words": None if grid["ownership_known"] else UNREAD_WORDS}


def answer(league: str, team: int) -> dict:
    if platforms.provider_of(league) != "sleeper":
        return {"league_id": str(league), "available": False, "reason": "provider",
                "words": f"{PROVIDER_WORDS} This is a {platforms.provider_short(league)} league."}
    key = _key(league)
    hit = _cache.get(key)
    if hit is None:
        t0 = time.perf_counter()
        hit = _league_grid(league)
        hit["on_demand"] = {"seconds": round(time.perf_counter() - t0, 3)}
        if not hit.get("available") or hit["grid"]["ownership_known"]:     # an unread answer is asked again next time
            _cache.put(key, hit)
    if not hit.get("available"):
        return {k: v for k, v in hit.items() if k not in ("grid", "names")}
    team = int(team)
    if team not in hit["names"]:
        raise NotFound(f"no team {team} in this league")
    grid = hit["grid"]
    mine = PO.for_team(grid, team)
    return {"league_id": hit["league_id"], "league_name": hit["league_name"], "available": True, "team": team,
            "team_name": hit["names"][team]["team_name"], "format": hit["format"], "format_words": hit["format_words"],
            "seasons": grid["seasons"], "rounds": grid["rounds"], "rounds_from": grid["rounds_from"],
            "ownership_known": grid["ownership_known"], "words": hit["words"],
            "owned": mine["owned"], "traded_away": mine["traded_away"], "by_season": mine["by_season"],
            "issues": grid["issues"], "on_demand": hit["on_demand"]}


def clear() -> None:
    _cache.clear()


@router.get(PATH)
def team_picks(league: str, team: int, response: Response):
    from .main import _json
    return _json(answer(league, team), response)
