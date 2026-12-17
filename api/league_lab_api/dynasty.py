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
from league_lab import draft_class as DC
from league_lab import dynasty_values as DV
from league_lab import memo, platforms
from league_lab import pick_inventory as PKI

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


def _source(t: DV.ValueTable) -> dict:
    return {**DV.SOURCE, "scrape_date": t.scrape_date, "date_words": _date_words(t.scrape_date)}


# ---- the pick inventory (league_lab.pick_inventory; docs/DYNASTY.md § "Pick inventory"): who holds which unspent
# pick, priced with the source's own pick rows where it has them. ``pick_inventory`` on the answer, beside ``picks``
# (the source's price list, unchanged): ``available`` says whether ownership could be read at all.
PICKS_PROVIDER_WORDS = "Pick ownership is read from Sleeper leagues only for now."
PICKS_REFERENCE_WORDS = "A reference league has no teams, so no picks to own."
PICKS_UNREAD_WORDS = "Sleeper did not answer for this league's traded picks, so pick ownership is not shown."
PRICE_WORDS = {"exact": "the source's value for this slot", "tier": "the source's value for this third of the round",
               "range": "the lowest and highest value the source gives this round: the slot is not confirmed",
               "round": "the source's value for the round as a whole", "unpriced": "the source lists no value for this pick"}


def pick_inventory(league: str, lg: dict, rosters: list[dict], names: dict[int, dict], fl: str, t: DV.ValueTable) -> dict:
    """``{available, reason, words, seasons, rounds, rounds_source, first_unspent_season, flavour, picks, rosters,
    coverage, price_words}``. A pick: ``pick_inventory.inventory``'s row plus ``label``, ``original_team``,
    ``owner_team``, ``price`` (``pick_inventory.price``: exact | tier | range | round | unpriced — never 0) and
    ``yours`` (False here; ``answer`` marks the viewer's). A roster: what it holds, with the priced subtotal as a
    ``value_min``–``value_max`` range over the picks the source prices and the count it does not (``complete``:
    none unpriced)."""
    if platforms.provider_of(league) != "sleeper":
        return {"available": False, "reason": "provider", "words": PICKS_PROVIDER_WORDS, "picks": [], "rosters": []}
    try:
        cl = A.sleeper().serving(league)
        lid = A.check_id(league)
        traded = cl.traded_picks(lid)
        drafts, picks_by = [], {}
        for d in cl.drafts(lid):
            did = str(d.get("draft_id") or "")
            if not did:
                continue
            drafts.append({**d, **(cl.draft(did) or {})})          # the single-draft call adds the order by roster
            picks_by[did] = cl.draft_picks(did)
    except (A.SleeperUnavailable, A.SleeperBusy, A.LeagueNotFound, AttributeError, ValueError):
        return {"available": False, "reason": "unread", "words": PICKS_UNREAD_WORDS, "picks": [], "rosters": []}
    classes = DC.classify_chain([{"league": lg, "drafts": drafts, "picks": picks_by}])
    rookie = [d for d in drafts if classes.get(str(d.get("draft_id")), {}).get("kind") == "rookie"]
    rookie_rounds = max((int((d.get("settings") or {}).get("rounds") or 0) for d in rookie), default=0) or None
    inv = PKI.inventory(lg, rosters, traded, drafts, picks_by, rookie_rounds=rookie_rounds)
    if not inv["available"]:
        return {"available": False, "reason": inv["reason"], "words": inv["words"], "picks": [], "rosters": [],
                "coverage": inv["coverage"]}
    team = {rid: (n.get("team_name") or f"Team {rid}") for rid, n in names.items()}
    out_picks = []
    per: dict[int, dict] = {int(r["roster_id"]): {"roster_id": int(r["roster_id"]), "team_name": team.get(int(r["roster_id"])),
                                                   "n": 0, "own": 0, "acquired": 0, "traded_away": 0, "priced": 0,
                                                   "unpriced": 0, "value_min": None, "value_max": None, "keys": []}
                            for r in rosters}
    for p in inv["picks"]:
        pr = PKI.price(p, t.picks, fl, teams=len(rosters))
        out_picks.append({**p, "label": PKI.label(p, team), "original_team": team.get(p["original_roster_id"]),
                          "owner_team": team.get(p["owner_roster_id"]), "price": pr, "yours": False})
        x = per.get(p["owner_roster_id"])
        if x is None:
            continue
        x["n"] += 1
        x["keys"].append(p["key"])
        x["acquired" if p["traded"] else "own"] += 1
        if pr["status"] == "unpriced":
            x["unpriced"] += 1
        else:
            x["priced"] += 1
            x["value_min"] = (x["value_min"] or 0) + pr["min"]
            x["value_max"] = (x["value_max"] or 0) + pr["max"]
    for rid, keys in inv["traded_away"].items():
        if rid in per:
            per[rid]["traded_away"] = len(keys)
    for x in per.values():
        x["complete"] = x["unpriced"] == 0
    return {"available": True, "reason": None, "words": inv["words"], "seasons": inv["seasons"], "rounds": inv["rounds"],
            "rounds_source": inv["rounds_source"], "first_unspent_season": inv["first_unspent_season"], "flavour": fl,
            "picks": out_picks, "rosters": sorted(per.values(), key=lambda x: x["roster_id"]),
            "coverage": {**inv["coverage"], "priced": sum(1 for p in out_picks if p["price"]["status"] != "unpriced"),
                         "unpriced": sum(1 for p in out_picks if p["price"]["status"] == "unpriced"),
                         "exercised_read": len(inv["exercised"])},
            "price_words": PRICE_WORDS}
# ---- end the pick inventory


def build(league: str, flavour: str | None, position: str | None) -> dict:
    """The answer without the viewer (``team`` marks ``yours`` on a copy)."""
    t = DV.table()
    if not t.players:
        return {"available": False, "reason": "no_values", "words": NO_VALUES_WORDS, "league_id": league,
                "source": _source(t)}
    if refleague.is_reference(league):
        sh = refleague.shape(league)
        league_flavour, name, rosters, names = ("sf" if sh.sf else "1qb"), refleague.label(league), [], {}
        reason = "a superflex reference league" if sh.sf else "a one-quarterback reference league"
        lg = None
    else:
        lg, rosters, names, league_flavour = _league(league)
        name = str(lg.get("name") or f"League {league}")
        reason = FLAVOUR_REASON[league_flavour]
    fl = _flavour(flavour, league_flavour)
    pos = _position(position)
    owner: dict[str, int] = {}
    for r in rosters:
        for p in r.get("players") or []:
            owner.setdefault(str(p), int(r["roster_id"]))
    rows = []
    for i, p in enumerate(t.ranked(fl, None if pos == "ALL" else pos), 1):
        rid = owner.get(p.sleeper_id or "")
        d = DV.player_dict(p, fl)
        d.update(rank=i, rostered_by_roster_id=rid, rostered_by_team=names.get(rid, {}).get("team_name") if rid else None,
                 yours=False)
        rows.append(d)
    totals: dict[int, dict] = {int(r["roster_id"]): {"roster_id": int(r["roster_id"]),
                                                      "team_name": names.get(int(r["roster_id"]), {}).get("team_name"),
                                                      "total": 0, "n_valued": 0, "n_players": len(r.get("players") or []),
                                                      "top": None} for r in rosters}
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
    picks = [dict(DV.pick_dict(p, fl), rank=i) for i, p in enumerate(t.picks_ranked(fl), 1)]
    return {"available": True, "league_id": league, "league_name": name, "flavour": fl,
            "flavour_words": DV.FLAVOUR_WORDS[fl], "league_flavour": league_flavour, "flavour_reason": reason,
            "position": pos, "rows": rows, "total": len(rows), "rosters": ranked_rosters, "ownership": bool(rosters),
            "picks": picks, "unmapped": len(t.unmapped), "source": _source(t), "you": None,
            "pick_inventory": (pick_inventory(league, lg, rosters, names, fl, t) if lg is not None else
                               {"available": False, "reason": "reference", "words": PICKS_REFERENCE_WORDS, "picks": [], "rosters": []})}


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
    for p in (out.get("pick_inventory") or {}).get("picks") or []:
        p["yours"] = p.get("owner_roster_id") == int(team)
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
    rank = f"{p.position}{int(p.ecr_pos)}" if p.ecr_pos is not None else p.position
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
