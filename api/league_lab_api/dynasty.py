"""DY-3 (Iteration 39): dynasty values from DynastyProcess on a league's roster (docs/DYNASTY.md § 3; the terms in
docs/DYNASTY_TERMS.md; the loader ``league_lab.dynasty_values``).

``GET /api/dynasty?league=<key>&flavour=1qb|sf&position=ALL|QB|RB|WR|TE&team=<roster_id>`` — every player with a
value in the flavour asked for (the league's own by default: two quarterback-capable slots → superflex), best first,
with who has him in this league (any provider: the adapters hand rosters back in Sleeper ids, the value file reaches
a Sleeper id through FantasyPros's id in the id table — never a name), the rosters' value totals (a sum of the
source's numbers, not ours), the draft picks' values, and the source with its scrape date. A reference key
(``ref:half.sf``) answers the list in its shape with no owners. No value file: ``available: false``.

The card (``/api/player/{gsis}``) carries ``dynasty``: both flavours' numbers and one sentence, or None.

Nothing here is a projection of ours: every number is the source's, named on every answer. Cached ten minutes per
(league, flavour, position) in ``memo`` region ``dynasty`` (rosters move; the file moves once a day).
"""

from __future__ import annotations

import copy
import time

from fastapi import APIRouter, Response
from league_lab import anyleague as A
from league_lab import dynasty_values as DV
from league_lab import memo
from league_lab import pick_ownership as PO

from . import decisions as D
from . import refleague
from .main import _json
from .myweek import NotFound

router = APIRouter()
PATH = "/api/dynasty"
_cache = memo.region("dynasty", ttl=600, max_entries=256)
POSITIONS = ("ALL",) + DV.POSITIONS
NO_VALUES_WORDS = "Dynasty values are not available right now."
FLAVOUR_REASON = {"sf": "this league starts two quarterback slots", "1qb": "this league starts one quarterback"}


def _flavour(v: str | None, fallback: str) -> str:
    s = (v or "").strip().lower()
    if s in ("2qb", "superflex"):
        s = "sf"
    return s if s in DV.FLAVOURS else fallback


def _position(v: str | None) -> str:
    s = (v or "ALL").strip().upper()
    return s if s in POSITIONS else "ALL"


def _date_words(d: str | None) -> str | None:
    if not d:
        return None
    try:
        y, m, day = (int(x) for x in d.split("-"))
        return f"{day} {('Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec')[m - 1]} {y}"
    except (ValueError, IndexError):
        return d


def _league(league: str) -> tuple[dict, list[dict], dict[int, dict], str]:
    """(the league payload, its rosters, roster_id -> names, the league's flavour) for a real league of any provider."""
    cl = A.sleeper()
    lg = D._od(cl.league, league)
    rosters = D._od(cl.rosters, league)
    users = D._od(cl.users, league)
    return lg, rosters, A.team_names(rosters, users), DV.flavour_for(lg.get("roster_positions") or [])


def _taxi_slots(lg: dict) -> int | None:
    """MW-2: the league's taxi squad size (Sleeper's settings.taxi_slots); None when the payload does not carry it."""
    v = (lg.get("settings") or {}).get("taxi_slots")
    try:
        return int(v) if v is not None else None
    except (TypeError, ValueError):
        return None


def _pick_season(lg: dict | None) -> int:
    """The first season whose picks this answer prices: the calendar's (``DV.pick_season``), or the league's own season
    while the league itself still has its draft to hold."""
    first = DV.pick_season()
    if lg is not None and str(lg.get("status") or "") in ("pre_draft", "drafting"):
        first = min(first, PO.first_open_season(lg) or first)
    return first


def _source(t: DV.ValueTable) -> dict:
    return {**DV.SOURCE, "scrape_date": t.scrape_date, "date_words": _date_words(t.scrape_date)}


def build(league: str, flavour: str | None, position: str | None) -> dict:
    """The answer without the viewer (``team`` marks ``yours`` on a copy)."""
    t = DV.table()
    if not t.players:
        return {"available": False, "reason": "no_values", "words": NO_VALUES_WORDS, "league_id": league,
                "source": _source(t)}
    if refleague.is_reference(league):
        sh, lg = refleague.shape(league), None
        league_flavour, name, rosters, names = ("sf" if sh.sf else "1qb"), refleague.label(league), [], {}
        taxi_slots = None                                                                               # ---- MW-2
        reason = "a superflex reference league" if sh.sf else "a one-quarterback reference league"
    else:
        lg, rosters, names, league_flavour = _league(league)
        name = str(lg.get("name") or f"League {league}")
        taxi_slots = _taxi_slots(lg)                                                                    # ---- MW-2
        reason = FLAVOUR_REASON[league_flavour]
    fl = _flavour(flavour, league_flavour)
    pos = _position(position)
    owner: dict[str, int] = {}
    for r in rosters:
        for p in r.get("players") or []:
            owner.setdefault(str(p), int(r["roster_id"]))
    rows = []
    places = t.pos_ranks(fl)
    for i, p in enumerate(t.ranked(fl, None if pos == "ALL" else pos), 1):
        rid = owner.get(p.sleeper_id or "")
        d = DV.player_dict(p, fl)
        d.update(rank=i, pos_rank=places.get(p.fp_id), rostered_by_roster_id=rid, rostered_by_team=names.get(rid, {}).get("team_name") if rid else None,
                 yours=False)
        rows.append(d)
    totals: dict[int, dict] = {int(r["roster_id"]): {"roster_id": int(r["roster_id"]),
                                                      "team_name": names.get(int(r["roster_id"]), {}).get("team_name"),
                                                      "total": 0, "n_valued": 0, "n_players": len(r.get("players") or []),
                                                      "top": None,
                                                      # ---- MW-2: the taxi squad's size; None = the league has none (or
                                                      # its settings do not say): unknown is not zero
                                                      "n_taxi": len(r.get("taxi") or []) if taxi_slots else None,
                                                      "taxi_slots": taxi_slots} for r in rosters}
    for p in t.ranked(fl):                                  # every position counts toward a roster's total
        rid = owner.get(p.sleeper_id or "")
        if rid in totals:
            tt = totals[rid]
            tt["total"] += int(p.value(fl) or 0)
            tt["n_valued"] += 1
            if tt["top"] is None:
                tt["top"] = {"name": p.name, "position": p.position, "value": p.value(fl)}
    ranked_rosters = sorted(totals.values(), key=lambda x: (-x["total"], x["roster_id"]))
    for i, x in enumerate(ranked_rosters, 1):
        x["rank"] = i
    picks = [dict(DV.pick_dict(p, fl), rank=i) for i, p in enumerate(t.picks_ranked(fl, _pick_season(lg)), 1)]
    return {"available": True, "league_id": league, "league_name": name, "flavour": fl,
            "flavour_words": DV.FLAVOUR_WORDS[fl], "league_flavour": league_flavour, "flavour_reason": reason,
            "position": pos, "rows": rows, "total": len(rows), "rosters": ranked_rosters, "ownership": bool(rosters),
            "picks": picks, "unmapped": len(t.unmapped), "source": _source(t), "you": None}


def answer(league: str, flavour: str | None = None, position: str | None = None, team: int | None = None) -> dict:
    key = (league.strip().lower(), _flavour(flavour, "league"), _position(position))
    out = _cache.get(key)
    if out is None:
        t0 = time.perf_counter()
        out = build(league, flavour, position)
        out["on_demand"] = {"seconds": round(time.perf_counter() - t0, 3)}
        _cache.put(key, out)
    if team is None or not out.get("available") or not out.get("ownership"):
        if team is not None and out.get("available") and not out.get("ownership"):
            raise NotFound("a reference league has no teams")
        return out
    out = copy.deepcopy(out)
    rs = [x for x in out["rosters"] if x["roster_id"] == int(team)]
    if not rs:
        raise NotFound(f"no roster {team} in this league")
    for r in out["rows"]:
        r["yours"] = r.get("rostered_by_roster_id") == int(team)
    mine = [r for r in out["rows"] if r["yours"]]
    out["you"] = {**rs[0], "of": len(out["rosters"]), "players": mine[:12]}
    return out


def card(league: str, gsis: str | None) -> dict | None:
    """The card's ``dynasty`` field: both flavours, the league's own first, one sentence; None without a value."""
    if not gsis:
        return None
    t = DV.table()
    p = t.for_gsis(gsis)
    if p is None:
        return None
    if refleague.is_reference(league):
        fl = "sf" if refleague.shape(league).sf else "1qb"
    else:
        try:
            fl = DV.flavour_for((A.sleeper().league(league) or {}).get("roster_positions") or [])
        except Exception:  # noqa: BLE001 - the league's shape is context: the numbers stand without it
            fl = "1qb"
    other = "1qb" if fl == "sf" else "sf"
    v, o = p.value(fl), p.value(other)
    place = t.pos_ranks(fl).get(p.fp_id)
    rank = f"{p.position}{place}" if place is not None else p.position
    words = (f"Dynasty value {v:,} in {DV.FLAVOUR_WORDS[fl]} ({rank} by the experts' consensus"
             + (f"; {o:,} in {DV.FLAVOUR_WORDS[other]}" if o is not None else "") + ")."
             + f" {DV.SOURCE['name']}, from FantasyPros, {_date_words(p.scrape_date) or 'date unknown'}.")
    return {**DV.player_dict(p, fl), "league_flavour": fl, "words": words, "source": _source(t)}


# ---- DY-4 (Iteration 39): the trade calculators' dynasty block — each side's DynastyProcess total in the league's
# flavour, beside our verdict and never blended into it (our verdict is lineup points and season value; this is the
# market's long-run price, the source's number). ``by``: the ids the calculator speaks — Sleeper ids in a league's
# calculator, gsis ids in the free one.
TRADE_WORDS = {"even": "The dynasty market calls this even.", "give": "The dynasty market says you give more.",
               "get": "The dynasty market says you get more."}
EVEN_SHARE = 0.10                # within 10% of the bigger side: even


def trade_block(league: str, give: list[str], get: list[str], *, by: str = "sleeper") -> dict | None:
    """``{flavour, flavour_words, give, get, lean, words, players, unknown, source}`` or None when no value file."""
    t = DV.table()
    if not t.players:
        return None
    if refleague.is_reference(league):
        fl = "sf" if refleague.shape(league).sf else "1qb"
    else:
        try:
            fl = DV.flavour_for((A.sleeper().league(league) or {}).get("roster_positions") or [])
        except Exception:  # noqa: BLE001 - the league's shape is context: the numbers stand without it
            fl = "1qb"
    look = t.for_gsis if by == "gsis" else t.for_sleeper
    players: dict[str, dict] = {}
    unknown: list[str] = []
    totals = {"give": 0, "get": 0}
    valued = {"give": 0, "get": 0}
    for side, ids in (("give", give), ("get", get)):
        for pid in ids:
            p = look(pid)
            v = p.value(fl) if p is not None else None
            if p is None or v is None:
                unknown.append(str(pid))                 # a pick, a defense, a player the source has no value for
                continue
            players[str(pid)] = {"name": p.name, "position": p.position, "value": v, "ecr_pos": p.ecr_pos, "age": p.age}
            totals[side] += int(v)
            valued[side] += 1
    if not valued["give"] and not valued["get"]:
        return {"flavour": fl, "flavour_words": DV.FLAVOUR_WORDS[fl], "give": None, "get": None, "lean": None,
                "words": "The dynasty market has no value for anyone in this trade.", "players": {}, "unknown": unknown,
                "source": _source(t)}
    big = max(totals["give"], totals["get"])
    gap = totals["get"] - totals["give"]
    lean = "even" if big == 0 or abs(gap) <= EVEN_SHARE * big else ("get" if gap > 0 else "give")
    words = (f"{TRADE_WORDS[lean]} You give {totals['give']:,}, you get {totals['get']:,} in {DV.FLAVOUR_WORDS[fl]} dynasty "
             f"value ({DV.SOURCE['name']}, from FantasyPros, {_date_words(t.scrape_date) or 'date unknown'}).")
    if unknown:
        words += f" {len(unknown)} asset{'s' if len(unknown) > 1 else ''} in the trade {'have' if len(unknown) > 1 else 'has'} no dynasty value here."
    return {"flavour": fl, "flavour_words": DV.FLAVOUR_WORDS[fl], "give": totals["give"], "get": totals["get"],
            "lean": lean, "words": words, "players": players, "unknown": unknown, "source": _source(t)}


def clear() -> None:
    _cache.clear()


@router.get(PATH)
def dynasty(league: str, response: Response, flavour: str | None = None, position: str | None = None,
            team: int | None = None):
    return _json(answer(league, flavour, position, team), response)
