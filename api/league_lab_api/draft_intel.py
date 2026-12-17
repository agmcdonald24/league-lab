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

``view=compare``: the manager comparison (``league_lab.manager_scout.compare``) — each season's scored weeks and
transactions are read then, and only then, and kept an hour. ``order=last`` / ``slot=N``: the scenario the user chose
for "between my picks" when the draft's order is unsettled (``manager_scout.between_view``); without one, an unsettled
order lists nothing.

Bucket ``research`` (ratelimit.RESEARCH_EXACT): a few cached Sleeper reads and counting.
"""

from __future__ import annotations

import time
from datetime import UTC, datetime

from fastapi import APIRouter, Response
from league_lab import anyleague as A
from league_lab import draft_intel as DI
from league_lab import dynasty_values as DV
from league_lab import manager_scout as MS
from league_lab import memo, platforms
from league_lab import recap as RC

from . import decisions as D
from .myweek import NotFound

PATH = "/api/draft-intel"
TTL_S = 3600
router = APIRouter()
_cache = memo.region("draft_intel", ttl=TTL_S, max_entries=128)
_compare_cache = memo.region("draft_intel_compare", ttl=TTL_S, max_entries=64)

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


def _context(client, lid: str, seasons: list[dict]) -> dict:
    """What "between my picks" reads beside the chain: the league's traded picks, the open draft's own object (the
    single-draft call: the order by roster) and the position of every rostered player. Each is optional: a read that
    fails leaves its part unknown (said on the answer), never the screen."""
    ctx: dict = {"traded_picks": None, "draft": None, "positions": None, "unread": []}
    try:
        ctx["traded_picks"] = client.traded_picks(lid)
    except (A.SleeperUnavailable, A.SleeperBusy, AttributeError):
        ctx["unread"].append("traded_picks")
    od = MS.open_draft(seasons[0])
    if od is not None and od.get("draft_id"):
        try:
            ctx["draft"] = {**od, **(client.draft(str(od["draft_id"])) or {})}
        except (A.SleeperUnavailable, A.SleeperBusy, AttributeError):
            ctx["unread"].append("draft")
    on = {str(x) for r in seasons[0].get("rosters") or [] for x in (r.get("players") or [])}
    if on:
        try:
            directory = client.players()
            ctx["positions"] = {sid: RC.player_position(directory, sid) for sid in on}
        except (A.SleeperUnavailable, A.SleeperBusy, AttributeError):
            ctx["unread"].append("players")
    return ctx


def _chain(league: str) -> dict:
    """The league's chain, read once and kept an hour: the answer, the flat pick rows and the between-picks context."""
    key = _key(league)
    hit = _cache.get(key)
    if hit is None:
        t0 = time.perf_counter()
        client = A.sleeper().serving(league)
        lid = A.check_id(league)
        seasons = D._od(DI.fetch_chain, client, lid)
        if not any(rec["drafts"] and any(rec["picks"].get(str(d.get("draft_id")), []) for d in rec["drafts"]) for rec in seasons):
            hit = {"answer": {"league_id": str(league), "league_name": seasons[0]["league"].get("name"), "available": False,
                              "reason": "no_draft", "words": NO_DRAFT_WORDS}}
        else:
            look = rookie_season_lookup()
            ev = DI.events(seasons, rookie_season_of=look)
            ans = {"available": True, **DI.build(seasons, scoring_label=A.scoring_label, rookie_season_of=look, ev=ev)}
            ctx = _context(client, lid, seasons)
            ans["on_demand"] = {"seasons_fetched": len(seasons), "seconds": round(time.perf_counter() - t0, 3)}
            hit = {"answer": ans, "seasons": seasons, "ev": ev, "ctx": ctx}
        _cache.put(key, hit)
    return hit


def _owners(league: str) -> dict[int, str]:
    return {int(r["roster_id"]): str(r.get("owner_id") or "") for r in D._od(A.sleeper().rosters, A.check_id(league))
            if r.get("roster_id") is not None}


def _compare(league: str, hit: dict) -> dict:
    """The manager comparison's reads, kept an hour: each season's scored weeks (the draft return of a redraft chain)
    and transactions (activity, the deals). A season Sleeper does not serve is left out and named — never a zero."""
    key = _key(league)
    got = _compare_cache.get(key)
    if got is None:
        t0 = time.perf_counter()
        client = A.sleeper().serving(league)
        seasons = hit["seasons"]
        weeks: dict[str, dict[int, list]] = {}
        txs: dict[str, list | None] = {}
        for rec in seasons:
            lg = rec["league"]
            lid = str(lg.get("league_id") or "")
            st = lg.get("settings") or {}
            last = int(st.get("last_scored_leg") or 0)
            if lid and last > 0:
                try:
                    wk = client.season_matchups(lid, last)
                    if any(wk.values()):
                        weeks[lid] = wk
                except Exception:  # noqa: BLE001 - a season Sleeper no longer serves is not counted, and said
                    pass
            rounds = max(last, int(st.get("leg") or 0))
            try:
                rows: list[dict] = []
                for rnd in range(1, rounds + 1):
                    rows.extend(client.transactions(lid, rnd))
                # a whole season without one transaction is a season Sleeper did not serve, not a league that made no move
                txs[lid] = rows or None
            except Exception:  # noqa: BLE001 - the season's moves could not be read: unavailable, not zero
                txs[lid] = None
        try:
            players = client.players()
        except Exception:  # noqa: BLE001 - names and positions unknown: the deals keep their ids, the fits are unavailable
            players = {}
        value_of, source = RA_value_of(seasons[0]["league"])
        got = MS.compare(seasons, hit["ev"], weeks_by_league=weeks, transactions_by_league=txs, players=players,
                         value_of=value_of, rookie_season_of=rookie_season_lookup(),
                         as_of=datetime.now(tz=UTC).date().isoformat())
        got["available"] = True
        got["values_source"] = source
        got["on_demand"] = {"seasons_in_chain": len(seasons), "seasons_with_weeks": len(weeks),
                            "seasons_with_transactions": sum(1 for v in txs.values() if v is not None),
                            "seconds": round(time.perf_counter() - t0, 3)}
        _compare_cache.put(key, got)
    return got


def RA_value_of(league: dict):
    """A Sleeper id → today's dynasty value in the league's flavour (the recap's rule, kept here so this route does not
    import the recap route: ``league_lab_api.recap._value_of`` is the same four lines)."""
    t = DV.table()
    if not t.players:
        return None, None
    fl = DV.flavour_for(league.get("roster_positions") or [])

    def value_of(sid: str) -> float | None:
        p = t.for_sleeper(sid)
        return None if p is None else p.value(fl)
    return value_of, {**DV.SOURCE, "scrape_date": t.scrape_date, "flavour": fl}


def answer(league: str, team: int | None = None, *, view: str | None = None, order: str | None = None,
           slot: int | None = None) -> dict:
    """The route's body (also the e2e recording's source). ``view="compare"``: the manager comparison instead.
    ``order="last"`` / ``slot=N``: the "between my picks" scenario the user chose (never a default)."""
    provider = platforms.provider_of(league)
    if provider != "sleeper":
        short = platforms.provider_short(league)
        return {"league_id": str(league), "available": False, "reason": "provider",
                "words": f"{PROVIDER_WORDS} This is a {short} league."}
    hit = _chain(league)
    base = hit["answer"]
    if not base.get("available"):
        return dict(base)
    # the viewer's team is the only per-request part: marked on a copy, the cached answer untouched
    you = None
    if team is not None:
        owners = _owners(league)
        if int(team) not in owners:
            raise NotFound(f"no team {team} in this league")
        you = owners[int(team)]
    if view == "compare":
        got = dict(_compare(league, hit))
        got["managers"] = [dict(m, you=(m["user_id"] == you)) for m in got["managers"]]
        got["you"] = next((m for m in got["managers"] if m["you"]), None)
        got["roster_id"] = team
        return got
    out = dict(base)
    out["managers"] = [dict(m, you=(m["user_id"] == you)) for m in base["managers"]]
    out["franchises"] = [dict(f, you=(team is not None and f["roster_id"] == int(team))) for f in base["franchises"]]
    out["you"] = next((m for m in out["managers"] if m["you"]), None)
    out["roster_id"] = team
    ctx = hit["ctx"]
    pos = ctx["positions"]
    out["between"] = MS.between_view(hit["seasons"], hit["ev"], team=team, draft=ctx["draft"], traded_picks=ctx["traded_picks"],
                                     position_of=(pos.get if pos is not None else None), order=order, slot=slot)
    out["between"]["unread"] = ctx["unread"]
    if "traded_picks" in ctx["unread"]:
        out["between"]["words"] += " Traded picks could not be read: a pick that changed hands is shown with its original team."
    return out


def clear() -> None:
    _cache.clear()
    _compare_cache.clear()


@router.get(PATH)
def draft_intel(league: str, response: Response, team: int | None = None, view: str | None = None,
                order: str | None = None, slot: int | None = None):
    from .main import _json
    return _json(answer(league, team, view=view, order=order, slot=slot), response)
