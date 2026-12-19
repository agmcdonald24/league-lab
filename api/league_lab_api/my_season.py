"""MS-1 (My Season) — ``GET /api/recap/mine?league=&team=`` and ``POST /api/recap/replay`` (docs/MY_SEASON.md).

One manager's season: the lineup replay (``league_lab.replay``), the rookie class and the lineup's depth
(``league_lab.roster_stories``), assembled into a lead story and up to three links (``league_lab.my_season``).

Built on demand from Sleeper, like the league recap (``recap.py``), but kept apart from it: the shared ``/api/recap``
object is cached per league and never carries a team's story. Here the league's inputs (the league, rosters, users,
every scored week, the directory, the season's drafts, the winners bracket) are fetched once per league and kept an
hour (``memo`` region ``my_season_inputs``); the baseline is built once per league from them and every replay reads
that one baseline — never a Sleeper call per candidate. A team's answer is computed from the kept baseline and kept
under (league, roster, revision, method version): switching teams in one league can never show the previous team's
story, and a stat correction (a new revision) is a new answer.

Read-only: nothing here writes to Sleeper. Sleeper only: a MyFantasyLeague / ESPN / Yahoo key answers
``available: false, reason: "provider"``.
"""

from __future__ import annotations

import time
from typing import Any

from fastapi import APIRouter, Response
from fastapi.responses import JSONResponse
from league_lab import anyleague as A
from league_lab import memo, platforms
from league_lab import my_season as MS
from league_lab import replay as RP
from league_lab import roster_stories as RS
from pydantic import BaseModel, Field

from . import decisions as D
from .myweek import NotFound

PATH = "/api/recap/mine"
REPLAY_PATH = "/api/recap/replay"
METHOD_VERSION = "ms1.1"
TTL_S = 3600
MAX_SWAPS = 8
router = APIRouter()
_inputs = memo.region("my_season_inputs", ttl=TTL_S, max_entries=16)
_answers = memo.region("my_season", ttl=TTL_S, max_entries=128)

PROVIDER_WORDS = "My Season is built from Sleeper leagues only for now."
NO_WEEKS_WORDS = "Sleeper has not scored a regular-season week of this league yet."
NO_TEAM_WORDS = "Pick your team to see your season."


def _key(league: str) -> str:
    return str(league).strip().lower()


def _fetch(league: str) -> dict:
    """Every Sleeper read a team's season needs, once per league (an hour)."""
    key = _key(league)
    hit = _inputs.get(key)
    if hit is not None:
        return hit
    client = A.sleeper().serving(league)
    lid = A.check_id(league)
    t0 = time.perf_counter()
    lg, rosters, users = D._sleeper_league(lid)
    last = int((lg.get("settings") or {}).get("last_scored_leg") or 0)
    weeks = D._od(client.season_matchups, lid, last) if last > 0 else {}
    players = D._od(client.players)
    drafts = [d for d in D._od(client.drafts, lid) if isinstance(d, dict)]
    picks = {str(d["draft_id"]): D._od(client.draft_picks, str(d["draft_id"])) for d in drafts if d.get("draft_id")}
    try:
        bracket = client.winners_bracket(lid)
    except Exception:  # noqa: BLE001 - no bracket: the postseason state says "unknown", never a guess
        bracket = None
    hit = {"league": lg, "rosters": rosters, "users": users, "weeks": weeks, "players": players, "drafts": drafts,
           "picks": picks, "bracket": bracket, "fetched_s": round(time.perf_counter() - t0, 3)}
    _inputs.put(key, hit)
    return hit


def _baseline(inp: dict):
    b = inp.get("_baseline")
    if b is None:
        b = RP.baseline(inp["league"], inp["rosters"], inp["users"], inp["weeks"], inp["players"])
        inp["_baseline"] = b
    return b


def _gate(league: str) -> dict | None:
    if platforms.provider_of(league) != "sleeper":
        short = platforms.provider_short(league)
        return {"league_id": str(league), "available": False, "reason": "provider",
                "words": f"{PROVIDER_WORDS} This is a {short} league."}
    return None


def _team_or_404(inp: dict, team: int) -> None:
    if int(team) not in {int(r["roster_id"]) for r in inp["rosters"] if r.get("roster_id") is not None}:
        raise NotFound(f"no team {team} in this league")


def _avatar(inp: dict, team: int) -> str | None:
    owner = next((str(r.get("owner_id") or "") for r in inp["rosters"] if int(r.get("roster_id") or -1) == int(team)), "")
    u = next((u for u in inp["users"] if str(u.get("user_id")) == owner), None) or {}
    return (u.get("metadata") or {}).get("avatar") or (f"https://sleepercdn.com/avatars/thumbs/{u['avatar']}" if u.get("avatar") else None)


def answer(league: str, team: int | None) -> dict:
    """The route's body (also the e2e recording's source)."""
    gated = _gate(league)
    if gated is not None:
        return gated
    if team is None:
        return {"league_id": str(league), "available": False, "reason": "no_team", "words": NO_TEAM_WORDS}
    inp = _fetch(league)
    _team_or_404(inp, team)
    lg = inp["league"]
    base = _baseline(inp)
    if not base.weeks:
        return {"league_id": str(league), "season": MS_int(lg.get("season")), "roster_id": int(team), "available": False,
                "reason": "no_weeks", "words": NO_WEEKS_WORDS}
    akey = f"{_key(league)}|{int(team)}|{base.revision}|{METHOD_VERSION}"
    hit = _answers.get(akey)
    if hit is not None:
        return hit
    t0 = time.perf_counter()
    rid = int(team)
    row = RP.table_row(base, rid)
    fmt = MS.league_format(lg)
    team_out = {"roster_id": rid, "team_name": row["team_name"], "avatar": _avatar(inp, rid), "wins": row["wins"],
                "losses": row["losses"], "ties": row["ties"], "points_for": row["points_for"], "standing": row["standing"],
                "seed": row.get("seed"), "made_playoffs": row.get("made_playoffs")}
    team_out["postseason"] = MS.postseason(lg, inp["bracket"], rid, row.get("made_playoffs"))
    team_out["postseason_words"] = MS.POSTSEASON_WORDS.get(team_out["postseason"])
    weeks = [RP.week_lineup(base, rid, w) for w in base.weeks]
    weeks = [w for w in weeks if w is not None]
    ls = _lineup(base, rid)
    first = not lg.get("previous_league_id")
    rs = RS.rookie_class(lg, inp["rosters"], inp["users"], inp["weeks"], inp["players"], inp["drafts"], inp["picks"], rid,
                         first_season=first)
    ds = RS.depth(lg, inp["rosters"], inp["users"], inp["weeks"], inp["players"], rid)
    lead, more = MS.assemble(team_out, fmt, ls, rs, ds, weeks)
    out = MS.jsonable({
        "league_id": str(league), "league_name": lg.get("name"), "season": MS_int(lg.get("season")), "roster_id": rid,
        "available": True, "team": team_out, "format": fmt, "baseline": RP.summary(base), "method_version": METHOD_VERSION,
        "lead": lead, "more": more, "lineup": ls, "rookies": rs, "depth": ds, "weeks": weeks,
        "pregame": {"available": False, "words": "Pregame comparison unavailable: no forecasts captured before lock for these weeks."},
        "on_demand": {"inputs_seconds": inp.get("fetched_s"), "seconds": round(time.perf_counter() - t0, 3)}})
    _answers.put(akey, out)
    return out


def MS_int(v: Any) -> int | None:  # noqa: N802 - the module's int reader
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def _lineup(base, rid: int) -> dict:
    found = RP.search(base, rid, max_changes=2)
    sols = list(found.get("solutions") or [])
    out = {"label": "Hindsight", "scope": found.get("scope"), "n_solutions": int(found.get("n_solutions") or 0),
           "alternatives": sols[1:11], "solution": sols[0] if sols else None, "replay": None}
    if not sols:
        out.update(available=False, reason="none_found", words=f"No one- or two-week swap found. {found.get('scope') or ''}".strip())
        return out
    lead = sols[0]
    out["replay"] = RP.replay(base, rid, [{"week": s["week"], "out": s["out_id"], "in": s["in_id"]} for s in lead["swaps"]])
    out["available"] = True
    if not lead.get("qualifies") and not lead.get("wins_gained"):
        out.update(available=False, reason="none_found", words=f"No one- or two-week swap found. {found.get('scope') or ''}".strip())
    return out


# ------------------------------------------------------------------------------------------------ the replay
class SwapIn(BaseModel):
    week: int
    out: str
    in_: str = Field(alias="in")


class ReplayBody(BaseModel):
    league: str
    team: int
    season: int | None = None
    revision: str
    swaps: list[SwapIn] = Field(default_factory=list, max_length=MAX_SWAPS)


def replay_answer(body: ReplayBody) -> tuple[int, dict]:
    gated = _gate(body.league)
    if gated is not None:
        return 400, gated
    inp = _fetch(body.league)
    _team_or_404(inp, body.team)
    base = _baseline(inp)
    if body.season is not None and MS_int(inp["league"].get("season")) != int(body.season):
        return 409, {"code": "stale", "words": "That season is not this league's season any more. Reload to start again."}
    if body.revision != base.revision:
        return 409, {"code": "stale", "revision": base.revision,
                     "words": "Sleeper's scores changed since this page loaded (a stat correction). Reload to replay on the new scores."}
    swaps = [{"week": s.week, "out": str(s.out), "in": str(s.in_)} for s in body.swaps]
    try:
        out = RP.replay(base, int(body.team), swaps)
    except RP.ReplayError as exc:
        return 422, {"code": "invalid", "errors": exc.errors,
                     "words": "; ".join(e.get("words", "") for e in exc.errors) or "That change cannot be replayed."}
    return 200, MS.jsonable(out)


@router.get(PATH)
def mine(league: str, response: Response, team: int | None = None):
    from .main import _json
    return _json(answer(league, team), response)


@router.post(REPLAY_PATH)
def replay(body: ReplayBody, response: Response):
    status, out = replay_answer(body)
    if status != 200:
        return JSONResponse(out, status_code=status, headers={"Cache-Control": "no-store"})
    from .main import _json
    response.headers["Cache-Control"] = "no-store"
    return _json(out, response)


def clear() -> None:
    _inputs.clear()
    _answers.clear()
