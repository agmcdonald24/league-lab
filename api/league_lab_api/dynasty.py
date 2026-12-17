"""DY-3 (Iteration 39): dynasty values from DynastyProcess on a league's roster (docs/DYNASTY.md § 3; the terms in
docs/DYNASTY_TERMS.md; the loader ``league_lab.dynasty_values``).

``GET /api/dynasty?league=<key>&flavour=1qb|sf&position=ALL|QB|RB|WR|TE&team=<roster_id>`` — every player with a
value in the flavour asked for (the league's own by default: two quarterback-capable slots → superflex), best first,
with who has him in this league (any provider: the adapters hand rosters back in Sleeper ids, the value file reaches
a Sleeper id through FantasyPros's id in the id table — never a name), the rosters' value totals (a sum of the
source's numbers, not ours), the draft picks' values, and the source with its scrape date. A reference key
(``ref:half.sf``) answers the list in its shape with no owners. No value file: ``available: false``.

The franchise dashboard (docs/DYNASTY.md § 9–10) rides on the same answer, all of it in the ONE format and on the ONE
date the answer names: ``league_type`` (a redraft league's answer is a ``market_reference``), ``flavour_override``
(the reader asked for another format than the league's), ``scale`` (the source's value, no ceiling assumed),
``pick_inventory`` (who holds which unspent pick; ``next_draft``), ``sheet`` (every roster's balance sheet:
``league_lab.franchise_value``; the viewer's whole row with its assets on ``you.sheet``) and ``history`` (the
snapshots recorded so far). ``GET /api/dynasty/changes?league=&team=&from=&to=`` compares two recorded snapshots for
one roster; ``GET /api/dynasty/capital?league=&team=`` is the viewer's unspent picks alone (the Prospects screen).
The wire keeps the word ``flavour`` (the trade calculators, the recap and the rookie board read it); the screens say
"valuation format".

The card (``/api/player/{gsis}``) carries ``dynasty``: both flavours' numbers and one sentence, or None.

Nothing here is a projection of ours: every number is the source's, named on every answer. Cached ten minutes per
(league, flavour, position) in ``memo`` region ``dynasty`` (rosters move; the file moves once a day).
"""

from __future__ import annotations

import copy
import json
import logging
import time

from fastapi import APIRouter, Query, Response
from league_lab import anyleague as A
from league_lab import dynasty_values as DV
from league_lab import franchise_value as FV
from league_lab import memo, platforms
from league_lab import value_snapshots as VS

from . import db, refleague
from . import decisions as D
from .main import _json
from .myweek import NotFound

router = APIRouter()
log = logging.getLogger("league_lab_api.dynasty")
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
PRICE_WORDS = FV.PRICE_WORDS
OWNERSHIP_WORDS = ("Ownership follows Sleeper's traded-pick records: a pick is with its original team unless Sleeper lists "
                   "a trade. A slot is shown only when the draft's order is set on Sleeper; until then the pick is priced "
                   "as the range the source gives its round.")
LEAGUE_TYPES = {0: "redraft", 1: "keeper", 2: "dynasty"}
REFERENCE_WORDS = ("{name} is a {kind} league, so this is a market reference: what the dynasty market pays for each "
                   "player, not advice for this league.")


def league_type(lg: dict | None) -> str | None:
    """redraft | keeper | dynasty from the league's own ``settings.type`` (Sleeper's 0 / 1 / 2); None when not known
    (a reference key, a provider that does not say)."""
    if not lg:
        return None
    try:
        return LEAGUE_TYPES.get(int((lg.get("settings") or {}).get("type")))
    except (TypeError, ValueError):
        return None


def pick_inventory(league: str, lg: dict, rosters: list[dict], names: dict[int, dict], fl: str, t: DV.ValueTable,
                   *, raw: dict | None = None) -> dict:
    """``{available, reason, words, seasons, rounds, rounds_source, first_unspent_season, next_draft, flavour, picks,
    rosters, coverage, price_words, ownership_words}``. A pick: ``pick_inventory.inventory``'s row plus ``label``,
    ``original_team``, ``owner_team``, ``price`` (``pick_inventory.price``: exact | tier | range | round | unpriced —
    never 0) and ``yours`` (False here; ``answer`` marks the viewer's). A roster: what it holds, with the priced
    subtotal as a ``value_min``–``value_max`` range over the picks the source prices and the count it does not
    (``complete``: none unpriced). ``next_draft``: the first season with an unspent pick — the next open draft."""
    if platforms.provider_of(league) != "sleeper":
        return {"available": False, "reason": "provider", "words": PICKS_PROVIDER_WORDS, "picks": [], "rosters": []}
    try:
        inv = raw if raw is not None else FV.raw_inventory(A.sleeper().serving(league), A.check_id(league), lg, rosters)
    except (A.SleeperUnavailable, A.SleeperBusy, A.LeagueNotFound, AttributeError, ValueError):
        return {"available": False, "reason": "unread", "words": PICKS_UNREAD_WORDS, "picks": [], "rosters": []}
    if not inv["available"]:
        return {"available": False, "reason": inv["reason"], "words": inv["words"], "picks": [], "rosters": [],
                "coverage": inv["coverage"]}
    team = {rid: (n.get("team_name") or f"Team {rid}") for rid, n in names.items()}
    priced = FV.priced_inventory(inv, t.picks, fl, team, [int(r["roster_id"]) for r in rosters])
    seasons = sorted({p["season"] for p in priced["picks"]})
    nxt = seasons[0] if seasons else None
    return {"available": True, "reason": None, "words": inv["words"], "seasons": inv["seasons"], "rounds": inv["rounds"],
            "rounds_source": inv["rounds_source"], "first_unspent_season": inv["first_unspent_season"],
            "next_draft": ({"season": nxt, "order": inv["coverage"]["slots"].get(str(nxt), "unresolved"),
                            "prospects_class": nxt} if nxt is not None else None),
            "flavour": fl, "picks": priced["picks"], "rosters": priced["rosters"], "coverage": priced["coverage"],
            "price_words": PRICE_WORDS, "ownership_words": OWNERSHIP_WORDS}
# ---- end the pick inventory


# ---- the franchise balance sheet (league_lab.franchise_value; docs/DYNASTY.md § 9): players + unspent picks at one
# date and format. ``sheet`` on the answer carries every roster without its asset list; ``you`` carries the viewer's
# row whole (``you.sheet``).
def _slim(row: dict) -> dict:
    return {**{k: v for k, v in row.items() if k != "assets"},
            "players": {k: v for k, v in row["players"].items() if k != "unpriced_ids"}}


def assemble(league: str, lg: dict | None, rosters: list[dict], names: dict[int, dict], league_flavour: str, name: str,
             reason: str, flavour: str | None, position: str | None, t: DV.ValueTable, *, raw_inv: dict | None = None) -> dict:
    """The whole answer from what was read (``build`` reads for the API; the nightly recorder hands in its own reads).
    ``_full``: the sheet with every roster's assets and the inventory's selections — kept off the wire."""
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
    raw = None
    if lg is not None and raw_inv is None and platforms.provider_of(league) == "sleeper":
        try:
            raw = FV.raw_inventory(A.sleeper().serving(league), A.check_id(league), lg, rosters)
        except (A.SleeperUnavailable, A.SleeperBusy, A.LeagueNotFound, AttributeError, ValueError):
            raw = None
    else:
        raw = raw_inv
    if lg is None:
        inv = {"available": False, "reason": "reference", "words": PICKS_REFERENCE_WORDS, "picks": [], "rosters": []}
    elif raw is None and platforms.provider_of(league) == "sleeper":
        inv = {"available": False, "reason": "unread", "words": PICKS_UNREAD_WORDS, "picks": [], "rosters": []}
    else:
        inv = pick_inventory(league, lg, rosters, names, fl, t, raw=raw)
    team = {rid: n.get("team_name") for rid, n in names.items()}
    full = FV.sheet(lg, rosters, team, t.for_sleeper, fl, inv, valuation_date=t.scrape_date) if rosters else None
    # the roster totals the screen has always shown: the player subtotal of the sheet (each player once)
    ranked_rosters = [{"roster_id": x["roster_id"], "team_name": x["team_name"], "total": x["players"]["value"],
                       "n_valued": x["players"]["n_valued"], "n_players": x["players"]["n_players"],
                       "top": x["players"]["top"], "rank": x["players"]["rank"]} for x in (full or {}).get("rosters", [])]
    picks = [dict(DV.pick_dict(p, fl), rank=i) for i, p in enumerate(t.picks_ranked(fl), 1)]
    kind = league_type(lg)
    values = [r["value"] for r in rows if r["value"] is not None]
    return {"available": True, "league_id": league, "league_name": name, "league_type": kind,
            "market_reference": kind == "redraft",
            "reference_words": REFERENCE_WORDS.format(name=name, kind=kind) if kind == "redraft" else None,
            "flavour": fl, "flavour_words": DV.FLAVOUR_WORDS[fl], "league_flavour": league_flavour, "flavour_reason": reason,
            "flavour_override": fl != league_flavour,
            "scale": {"name": f"{DV.SOURCE['name']} value", "max_shown": max(values, default=None),
                      "min_shown": min(values, default=None), "upper_bound": None,
                      "words": f"{DV.SOURCE['name']} value: the source's own number, shown as published. No upper bound is assumed."},
            "position": pos, "rows": rows, "total": len(rows), "rosters": ranked_rosters, "ownership": bool(rosters),
            "picks": picks, "unmapped": len(t.unmapped), "source": _source(t), "you": None,
            "pick_inventory": inv,
            "sheet": ({**full, "rosters": [_slim(x) for x in full["rosters"]]} if full else
                      {"available": False, "reason": "reference", "rosters": []}),
            "_full": {"sheet": full, "exercised": (raw or {}).get("exercised") or [],
                      "season": int(lg["season"]) if lg and str(lg.get("season") or "").isdigit() else None}}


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
    out = assemble(league, lg, rosters, names, league_flavour, name, reason, flavour, position, t)
    out["history"] = history(league, out["flavour"]) if lg is not None else \
        {"available": False, "reason": "reference", "state": "none", "snapshots": [], "words": "A reference league has no teams to record."}
    return out


_full: dict[tuple, dict] = {}


def _unpriced(league: str, ids: list[str]) -> list[dict]:
    """The viewer's unpriced players with a label from the provider's directory (a label, never a key): ``{sleeper_id,
    name, position}`` — name and position None when the directory does not answer."""
    try:
        directory = A.sleeper().players() or {}
    except Exception:  # noqa: BLE001 - a label only: the ids and the count stand without it
        directory = {}
    out = []
    for pid in ids:
        row = directory.get(str(pid)) or {}
        name = row.get("full_name") or " ".join(x for x in (row.get("first_name"), row.get("last_name")) if x) or None
        out.append({"sleeper_id": str(pid), "name": name, "position": row.get("position")})
    return out


def _get(league: str, flavour: str | None, position: str | None) -> tuple[dict, dict | None]:
    key = (league.strip().lower(), _flavour(flavour, "league"), _position(position))
    out = _cache.get(key)
    if out is None:
        t0 = time.perf_counter()
        out = build(league, flavour, position)
        if len(_full) > 256:
            _full.clear()
        _full[key] = out.pop("_full", None)
        out["on_demand"] = {"seconds": round(time.perf_counter() - t0, 3)}
        _cache.put(key, out)
    return out, _full.get(key)


def answer(league: str, flavour: str | None = None, position: str | None = None, team: int | None = None) -> dict:
    out, full = _get(league, flavour, position)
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
    whole = next((x for x in ((full or {}).get("sheet") or {}).get("rosters", []) if x["roster_id"] == int(team)), None)
    whole = copy.deepcopy(whole)
    if whole is not None:
        whole["unpriced"] = _unpriced(league, whole["players"].get("unpriced_ids") or [])
    out["you"] = {**rs[0], "of": len(out["rosters"]), "players": mine[:12], "sheet": whole}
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


# ---- dated changes (league_lab.value_snapshots; docs/DYNASTY.md § 10): the snapshots the nightly recorder wrote
# (scripts/franchise_snapshot.py into franchise.snapshots, scripts/hosted_franchise.sql — the API only reads, with the
# read-only role). No table, no database: the history says so and every other number still answers. A past price is
# never rebuilt from today's file: a comparison reads two stored snapshots and nothing else.
DATES_SQL = """
select taken_on::text as taken_on, last_seen_on::text as last_seen_on, flavour, scale, scrape_date::text as scrape_date
  from franchise.snapshots
 where league_key = %s
 order by taken_on
"""
SNAP_SQL = "select snapshot::text as snapshot from franchise.snapshots where league_key = %s and flavour = %s and taken_on = %s::date"
STORE_RETRY_S = 600.0
_store = {"until": 0.0}                 # a failed read is not tried again for ten minutes (no table yet: quiet, quick)
NO_STORE_WORDS = "Value history is not being recorded here yet, so there is nothing to compare."


def _read(sql: str, params: tuple):
    if time.monotonic() < _store["until"]:
        return None
    try:
        return db.query(sql, params, ttl=300)
    except Exception as exc:  # noqa: BLE001 - no table, no database, a pool timeout: the history is simply not there
        _store["until"] = time.monotonic() + STORE_RETRY_S
        log.info("dynasty: franchise.snapshots is not readable (%s)", str(exc).splitlines()[0] if str(exc) else type(exc).__name__)
        return None


def history(league: str, fl: str) -> dict:
    """``{available, reason, state: "none" | "first" | "ready", recording_started, snapshots: [{date, last_seen,
    flavour, scale, scrape_date, comparable}], dates, words, never_words}`` — ``dates``: the snapshot days that can be
    compared with each other in the format on screen (same format, the current scale)."""
    df = _read(DATES_SQL, (league.strip().lower(),))
    if df is None:
        return {"available": False, "reason": "no_store", "state": "none", "recording_started": None, "snapshots": [],
                "dates": [], "words": NO_STORE_WORDS, "never_words": VS.NEVER_WORDS}
    snaps = [{"date": str(r["taken_on"]), "last_seen": str(r["last_seen_on"]) if r.get("last_seen_on") else None,
              "flavour": r["flavour"], "scale": r["scale"], "scrape_date": str(r["scrape_date"]) if r.get("scrape_date") else None,
              "comparable": r["flavour"] == fl and r["scale"] == VS.SCALE} for r in df.to_dict("records")]
    dates = [x["date"] for x in snaps if x["comparable"]]
    state = "ready" if len(dates) >= 2 else "first" if dates else "none"
    words = {"ready": f"{len(dates)} snapshots in this format, the first on {_date_words(dates[0])}." if dates else "",
             "first": VS.FIRST_WORDS.format(date=_date_words(dates[0])) if dates else "",
             "none": VS.NONE_WORDS}[state]
    return {"available": True, "reason": None, "state": state, "recording_started": dates[0] if dates else None,
            "snapshots": snaps, "dates": dates, "words": words, "never_words": VS.NEVER_WORDS}


def _snapshot(league: str, fl: str, day: str) -> dict | None:
    df = _read(SNAP_SQL, (league.strip().lower(), fl, day))
    if df is None or df.empty:
        return None
    return json.loads(df.iloc[0]["snapshot"])


def changes(league: str, team: int, date_from: str | None = None, date_to: str | None = None, flavour: str | None = None) -> dict:
    """The two-date comparison for one roster (``value_snapshots.compare``) between two recorded snapshots in the
    format on screen: the earliest and the latest by default. Fewer than two: ``available: False`` with the words."""
    out, _ = _get(league, flavour, None)
    if not out.get("available"):
        return {"available": False, "reason": "no_values", "words": out.get("words")}
    h, fl = out.get("history") or {}, out["flavour"]
    base = {"league_id": league, "flavour": fl, "flavour_words": out["flavour_words"], "dates": h.get("dates") or [],
            "state": h.get("state", "none"), "recording_started": h.get("recording_started"), "never_words": VS.NEVER_WORDS}
    if h.get("state") != "ready":
        return {**base, "available": False, "reason": h.get("reason") or ("one_snapshot" if h.get("state") == "first" else "no_snapshot"),
                "words": h.get("words")}
    dates = base["dates"]
    a_day = date_from if date_from in dates else dates[0]
    b_day = date_to if date_to in dates else dates[-1]
    if a_day >= b_day:
        return {**base, "available": False, "reason": "order", "words": VS.NOT_COMPARABLE["order"], "from": a_day, "to": b_day}
    a, b = _snapshot(league, fl, a_day), _snapshot(league, fl, b_day)
    if a is None or b is None:
        return {**base, "available": False, "reason": "no_store", "words": NO_STORE_WORDS}
    return {**base, **VS.compare(a, b, int(team))}


def movement(league: str, flavour: str | None = None) -> dict:
    """Each owned player's price change since the last snapshot taken on an earlier value file, in the league's format
    (the Rookies screen's ``market.movement``): ``{available, reason, since, by_sleeper}``. Never a rebuilt price."""
    out, _ = _get(league, flavour, None)
    h = (out.get("history") or {}) if out.get("available") else {}
    if not h.get("available"):
        return {"available": False, "reason": "no_snapshot", "since": None, "by_sleeper": {}}
    today = (out.get("source") or {}).get("scrape_date") or ""
    older = [x for x in h["snapshots"] if x["comparable"] and (x["scrape_date"] or "") < today]
    snap = _snapshot(league, out["flavour"], older[-1]["date"]) if older else None
    if snap is None:
        return {"available": False, "reason": "no_snapshot", "since": None, "by_sleeper": {}}
    now = {r["sleeper_id"]: r["value"] for r in out["rows"] if r.get("sleeper_id")}
    return {"available": True, "reason": None, "since": snap["taken_on"], "by_sleeper": VS.movement(snap, now)}


# ---- the capital a team holds, for the Prospects screen: the viewer's unspent picks, the next open draft first
def capital(league: str, team: int | None) -> dict:
    """``{available, reason, words, next_draft, picks: [owned pick], ownership_words}`` from the kept answer."""
    if refleague.is_reference(league) or team is None:
        return {"available": False, "reason": "no_team", "words": "Open your league and pick your team to see the picks you own.", "picks": []}
    out = answer(league, None, None, team)
    inv = out.get("pick_inventory") or {} if out.get("available") else {}
    if not inv.get("available"):
        return {"available": False, "reason": inv.get("reason") or "no_values",
                "words": inv.get("words") or out.get("words") or PICKS_UNREAD_WORDS, "picks": []}
    mine = [p for p in inv["picks"] if p["yours"]]
    return {"available": True, "reason": None, "words": None, "league_type": out.get("league_type"),
            "next_draft": inv.get("next_draft"), "picks": mine, "ownership_words": inv.get("ownership_words"),
            "flavour": out["flavour"], "flavour_words": out["flavour_words"], "source": out["source"]}


def clear() -> None:
    _cache.clear()
    _full.clear()


@router.get(PATH)
def dynasty(league: str, response: Response, flavour: str | None = None, position: str | None = None,
            team: int | None = None):
    return _json(answer(league, flavour, position, team), response)


@router.get(PATH + "/changes")
def dynasty_changes(league: str, team: int, response: Response, date_from: str | None = Query(None, alias="from"),
                    date_to: str | None = Query(None, alias="to"), flavour: str | None = None):
    return _json(changes(league, team, date_from, date_to, flavour), response)


@router.get(PATH + "/capital")
def dynasty_capital(league: str, response: Response, team: int | None = None):
    return _json(capital(league, team), response)
