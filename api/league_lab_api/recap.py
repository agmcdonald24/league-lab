"""DY-2 (Iteration 39) — the season recap: ``GET /api/recap?league=&team=`` (docs/DYNASTY.md § 5; the rules in
``league_lab.recap``).

Built on demand from Sleeper, never from the database: the league, its rosters and users, every scored week's matchups
(``last_scored_leg``), the season's transactions round by round, the player directory, the league's chain with its
drafts (``draft_intel.fetch_chain``) and — for the rookie-draft hindsight — each prior season's matchups when Sleeper
still serves them (a season it does not is simply not counted, and the answer says which seasons were). Dynasty values
(DynastyProcess, the league's flavour) price the players of a dynasty or keeper league's trades when the value file is
loaded, dated; a redraft league's trades carry no dynasty price. ``team`` marks the viewer's roster and adds its
``story`` (``recap.team_story``); without it the answer is the league view, with nothing personal in it.

Cached per league for an hour (``memo`` region ``recap``): a scored week never changes, and the recap is read a few
times at the end of a season, not every minute. The viewer's team is marked on a copy.

Honest states: a Sleeper league with at least one scored week answers in full (sections the data cannot support carry
``available: false`` with a reason); a league with no scored week: ``available: false, reason: "no_weeks"``; a
MyFantasyLeague / ESPN / Yahoo key: ``available: false, reason: "provider"``; a reference key: ``needs_league``.

Bucket ``research`` (ratelimit.RESEARCH_EXACT).
"""

from __future__ import annotations

import time

from fastapi import APIRouter, Response
from league_lab import anyleague as A
from league_lab import draft_intel as DI
from league_lab import dynasty_values as DV
from league_lab import memo, platforms
from league_lab import recap as RC

from . import decisions as D
from .draft_intel import rookie_season_lookup
from .myweek import NotFound

PATH = "/api/recap"
TTL_S = 3600
router = APIRouter()
_cache = memo.region("recap", ttl=TTL_S, max_entries=64)

PROVIDER_WORDS = "The season recap is built from Sleeper leagues only for now."
NO_WEEKS_WORDS = "Sleeper has not scored a week of this league yet, so there is nothing to recap."


def _key(league: str) -> str:
    return str(league).strip().lower()


def _prior_weeks(client, chain: list[dict]) -> dict[str, dict[int, list]]:
    """Each prior season's scored weeks, when Sleeper still serves them (an old season it does not is skipped)."""
    out: dict[str, dict[int, list]] = {}
    for rec in chain[1:]:
        lg = rec["league"]
        lid = str(lg.get("league_id") or "")
        last = int((lg.get("settings") or {}).get("last_scored_leg") or 0)
        if not lid or last <= 0:
            continue
        try:
            wk = client.season_matchups(lid, last)
        except Exception:  # noqa: BLE001 - a season Sleeper no longer serves is not counted, and said
            continue
        if any(wk.values()):
            out[lid] = wk
    return out


def _value_of(league: dict):
    """(a Sleeper id → today's dynasty value in the league's flavour, a (season, round) → the market's range for an
    unspent pick of that round, the feed's source and date) — all None without the value file."""
    t = DV.table()
    if not t.players:
        return None, None, None
    fl = DV.flavour_for(league.get("roster_positions") or [])

    def value_of(sid: str) -> float | None:
        p = t.for_sleeper(sid)
        return None if p is None else p.value(fl)

    def pick_estimate_of(season: int, round_: int) -> dict | None:
        """The feed's prices for that season's round when the slot is not known (early / mid / late, or the round's
        one price): the lowest to the highest. None when the feed does not price the round: the pick is unpriced."""
        vals = [(p.value(fl), p.tier) for p in t.picks if p.season == season and p.round == round_ and p.slot is None]
        vals = [(v, tier) for v, tier in vals if v is not None]
        if not vals:
            return None
        lo, hi = min(v for v, _t in vals), max(v for v, _t in vals)
        return {"low": lo, "high": hi, "basis": "the feed's late-to-early range for the round: the slot is not known yet" if lo != hi
                else "the feed's one price for the round: the slot is not known yet"}
    return value_of, pick_estimate_of, {**DV.SOURCE, "scrape_date": t.scrape_date, "flavour": fl}


def _build(league: str) -> dict:
    client = A.sleeper().serving(league)
    lid = A.check_id(league)
    t0 = time.perf_counter()
    lg, rosters, users = D._sleeper_league(lid)
    last = int((lg.get("settings") or {}).get("last_scored_leg") or 0)
    weeks = D._od(client.season_matchups, lid, last) if last > 0 else {}
    if not any(weeks.values()):
        return {"league_id": str(league), "league_name": lg.get("name"), "season": lg.get("season"), "available": False,
                "reason": "no_weeks", "words": NO_WEEKS_WORDS}
    # the season's moves through the current week (``leg``): a trade made this week is this season's, scored or not
    rounds = max(last, int((lg.get("settings") or {}).get("leg") or 0))
    transactions: list[dict] = []
    for rnd in range(1, rounds + 1):
        transactions.extend(D._od(client.transactions, lid, rnd))
    players = D._od(client.players)
    chain = D._od(DI.fetch_chain, client, lid)
    prior = _prior_weeks(client, chain)
    value_of, pick_estimate_of, values_source = _value_of(lg)
    out = RC.build(lg, rosters, users, weeks, transactions, players, chain, {**prior, lid: weeks}, value_of,
                   pick_estimate_of=pick_estimate_of, values_as_of=values_source,
                   rookie_season_of=rookie_season_lookup())   # the one draft classification (draft_class)
    out["available"] = True
    out["values_source"] = values_source
    out["on_demand"] = {"weeks_fetched": sorted(int(w) for w, ms in weeks.items() if ms), "transaction_rounds": rounds,
                        "seasons_in_chain": len(chain), "prior_seasons_with_weeks": len(prior),
                        "seconds": round(time.perf_counter() - t0, 3)}
    return out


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
        hit = _build(league)
        _cache.put(key, hit)
    out = dict(hit)
    if not hit.get("available"):
        return out
    if team is not None:
        names = {r["roster_id"]: r for r in hit["standings"].get("rows", [])} if hit["standings"].get("available") else {}
        if int(team) not in names:
            rosters = D._od(A.sleeper().rosters, A.check_id(league))
            if int(team) not in {int(r["roster_id"]) for r in rosters if r.get("roster_id") is not None}:
                raise NotFound(f"no team {team} in this league")
        me = names.get(int(team))
        out["you"] = {k: me[k] for k in ("roster_id", "team_name", "manager_name", "user_id")} if me else {"roster_id": int(team)}
        out["story"] = RC.team_story(hit, int(team)) if me else None      # the selected team's season, from the kept sections
    out["roster_id"] = team
    return out


def clear() -> None:
    _cache.clear()


@router.get(PATH)
def recap(league: str, response: Response, team: int | None = None):
    from .main import _json
    return _json(answer(league, team), response)
