"""A franchise's balance sheet at one valuation date and format (docs/DYNASTY.md § 7; registry rows fv1.0, fa1.0).

Pure functions over what the callers already hold: Sleeper's league and rosters, the DynastyProcess value table
(``dynasty_values.ValueTable``) and the pick inventory (``pick_inventory.inventory``). Nothing is fetched here and no
number is ours: every value is the source's, summed.

**The total.** Franchise value = the unique players a roster owns + the unique unspent picks it holds, in ONE format
(``flavour``) on ONE date (the value file's scrape date).

* A player is counted once, whatever positions he is eligible at and however many rows the file gives him: the
  roster's ids are made unique, each reaches at most one row of the file (``ValueTable.for_sleeper``), and a row is
  counted once (``fp_id``).
* A pick is counted while it is unspent (``pick_inventory``): an exercised pick is the player it became, never both.
* **Priced and unpriced are kept apart.** A player the file does not list (a kicker, a defense, an unranked player)
  and a pick it has no row for are *unpriced*: listed and counted, never added as 0.
* **A range stays a range.** A pick whose slot is not confirmed is priced as the lowest–highest value the file gives
  its round, so draft capital and the total are ``value_min``–``value_max``; no midpoint is invented. ``exact`` says
  when the two ends are the same number.

**Starters and reserves** (``STARTER_WORDS``). "Starter value" is the value of the best legal lineup by market value:
the league's own starting slots (``roster_positions``; FLEX and SUPER_FLEX admit what they admit — ``lineup.solve``)
filled from the roster's priced players who are not on the taxi squad, so that the sum of the starters' values is the
largest a legal lineup allows. It is not this week's lineup: an injured-reserve player keeps his market value and can
be a "starter" here. Everyone else priced is reserve: **bench** (not on the taxi squad, not in that lineup) and
**taxi** (Sleeper's ``taxi`` array). starters + bench + taxi = the player subtotal, always. A slot the market prices
nobody for (K, DEF) stays empty and is said so.

**Ranks.** The player-only rank always exists. The combined rank exists only when every roster's picks are all
priced; with ranges it is itself a range (``min``–``max``: the best and worst place the overlapping ranges allow).

**Age** (``age_view``). The value-weighted age of a group is Σ(value × age) / Σ(value) over its priced players whose
age the file gives; the share of value in each age band uses the same players. ``n_used`` of ``n_priced`` says how
many that is. Consensus prices already include age: nothing here discounts a price for age again, and no future
price is modelled.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from typing import Any

from . import draft_class as DC
from . import lineup as L
from . import pick_inventory as PKI

POSITIONS = ("QB", "RB", "WR", "TE")
AGE_BANDS = (("u24", "23 and under", None, 24.0), ("24_26", "24 to 26", 24.0, 27.0),
             ("27_29", "27 to 29", 27.0, 30.0), ("30p", "30 and over", 30.0, None))
STARTER_WORDS = ("Starter value is the best legal lineup by market value: this league's starting slots (a flex or "
                 "superflex slot takes anyone it admits) filled from the priced players who are not on the taxi squad. "
                 "It is not this week's lineup.")
AGE_WORDS = ("Value-weighted age: each priced player's age counts in proportion to his market value, so the age of "
             "the players who hold the value shows, not the roster's plain average. Only priced players whose age the "
             "source gives are used.")
AGE_NOTE = ("Consensus prices already include age. Nothing here discounts a price for age a second time, and no "
            "future price is modelled.")
PRICE_WORDS = {"exact": "the source's value for this slot", "tier": "the source's value for this third of the round",
               "range": "the lowest and highest value the source gives this round: the slot is not confirmed",
               "round": "the source's value for the round as a whole", "unpriced": "the source lists no value for this pick"}
RANK_INCOMPLETE = ("{n} unspent pick{s} across {k} roster{ks} {have} no market price, so a combined rank would compare "
                   "incomplete totals. The player-only rank stands.")
RANK_NO_PICKS = "Pick ownership was not read for this league, so only the player-only rank is given."


def _int(v: Any) -> int | None:
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def _ids(v: Any) -> list[str]:
    """Unique ids in the order given (a roster listing a player twice still owns him once)."""
    return list(dict.fromkeys(str(x) for x in (v or []) if x not in (None, "", "0", 0)))


def priced_inventory(inv: Mapping, value_picks: Iterable[Any], flavour: str, names: Mapping[int, str], roster_ids: Iterable[int]) -> dict:
    """``pick_inventory.inventory``'s answer priced with the source's pick rows: ``{picks, rosters, coverage}``. A pick
    carries ``label``, ``original_team``, ``owner_team``, ``price`` and ``yours`` (False). A roster: what it holds, the
    priced subtotal as ``value_min``–``value_max`` over the picks the source prices (None when none is) and the count
    it does not price (``complete``: none unpriced)."""
    ids = [int(r) for r in roster_ids]
    value_picks = list(value_picks)
    per: dict[int, dict] = {rid: {"roster_id": rid, "team_name": names.get(rid), "n": 0, "own": 0, "acquired": 0,
                                  "traded_away": 0, "priced": 0, "unpriced": 0, "value_min": None, "value_max": None,
                                  "keys": []} for rid in ids}
    out = []
    for p in inv.get("picks") or []:
        pr = PKI.price(p, value_picks, flavour, teams=len(ids))
        out.append({**p, "label": PKI.label(p, names), "original_team": names.get(p["original_roster_id"]),
                    "owner_team": names.get(p["owner_roster_id"]), "price": pr, "yours": False})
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
    for rid, keys in (inv.get("traded_away") or {}).items():
        if rid in per:
            per[rid]["traded_away"] = len(keys)
    for x in per.values():
        x["complete"] = x["unpriced"] == 0
    return {"picks": out, "rosters": sorted(per.values(), key=lambda x: x["roster_id"]),
            "coverage": {**(inv.get("coverage") or {}),
                         "priced": sum(1 for p in out if p["price"]["status"] != "unpriced"),
                         "unpriced": sum(1 for p in out if p["price"]["status"] == "unpriced"),
                         "exercised_read": len(inv.get("exercised") or [])}}


def read_drafts(cl: Any, league_id: str) -> tuple[list[dict], dict[str, list[dict]]]:
    """(the league's drafts with their order, each draft's picks) through a Sleeper client — the reads the inventory
    needs (the API and the nightly recorder both call this)."""
    drafts, picks_by = [], {}
    for d in cl.drafts(league_id):
        did = str(d.get("draft_id") or "")
        if not did:
            continue
        drafts.append({**d, **(cl.draft(did) or {})})          # the single-draft call adds the order by roster
        picks_by[did] = cl.draft_picks(did)
    return drafts, picks_by


def raw_inventory(cl: Any, league_id: str, league: Mapping, rosters: list[Mapping]) -> dict:
    """``pick_inventory.inventory`` for a Sleeper league read through client ``cl``."""
    traded = cl.traded_picks(league_id)
    drafts, picks_by = read_drafts(cl, league_id)
    classes = DC.classify_chain([{"league": league, "drafts": drafts, "picks": picks_by}])
    rookie = [d for d in drafts if classes.get(str(d.get("draft_id")), {}).get("kind") == "rookie"]
    rookie_rounds = max((int((d.get("settings") or {}).get("rounds") or 0) for d in rookie), default=0) or None
    return PKI.inventory(league, rosters, traded, drafts, picks_by, rookie_rounds=rookie_rounds)


def band_of(age: float | None) -> str | None:
    if age is None:
        return None
    for key, _label, lo, hi in AGE_BANDS:
        if (lo is None or age >= lo) and (hi is None or age < hi):
            return key
    return None


def _age_group(players: list[dict]) -> dict:
    """One group's age figures. ``players``: priced rows ``{value, age}``."""
    used = [p for p in players if p.get("age") is not None and p["value"] > 0]
    with_age = [p for p in players if p.get("age") is not None]
    value_all = sum(p["value"] for p in players)
    value_used = sum(p["value"] for p in used)
    bands = []
    for key, label, _lo, _hi in AGE_BANDS:
        rows = [p for p in with_age if band_of(p["age"]) == key]
        v = sum(p["value"] for p in rows)
        bands.append({"key": key, "label": label, "n": len(rows), "value": v,
                      "share": round(v / value_used, 4) if value_used else None})
    return {"weighted_age": round(sum(p["value"] * p["age"] for p in used) / value_used, 1) if value_used else None,
            "n_used": len(with_age), "n_priced": len(players), "value_used": sum(p["value"] for p in with_age),
            "value_priced": value_all, "bands": bands}


def age_view(valued: list[dict]) -> dict:
    """The age view of one roster's priced players: overall and by position (see the module docstring)."""
    return {"overall": _age_group(valued),
            "by_position": [{"position": pos, **_age_group([p for p in valued if p["position"] == pos])} for pos in POSITIONS]}


def roster_players(roster: Mapping, lookup: Callable[[str], Any], flavour: str) -> tuple[list[dict], list[str]]:
    """(the roster's priced players, the ids the source does not price). Each player once: unique ids, and one row of
    the file is counted once even when two ids reach it."""
    taxi, reserve = set(_ids(roster.get("taxi"))), set(_ids(roster.get("reserve")))
    valued, unpriced, seen = [], [], set()
    for pid in _ids(roster.get("players")):
        p = lookup(pid)
        v = p.value(flavour) if p is not None else None
        if p is None or v is None:
            unpriced.append(pid)
            continue
        if p.fp_id in seen:
            continue                                         # a second id for a row already counted
        seen.add(p.fp_id)
        valued.append({"sleeper_id": pid, "gsis_id": p.gsis_id, "name": p.name, "position": p.position, "team": p.team,
                       "age": p.age, "value": int(v), "taxi": pid in taxi, "ir": pid in reserve, "group": None, "slot": None})
    valued.sort(key=lambda x: (-x["value"], x["name"]))
    return valued, unpriced


def _split(valued: list[dict], slots: Iterable[str]) -> dict:
    """Starters (the best legal lineup by value from the non-taxi players), bench and taxi; marks each row's group."""
    pool = [p for p in valued if not p["taxi"]]
    lu = L.solve([L.Player(id=p["sleeper_id"], position=p["position"], value=float(p["value"])) for p in pool], list(slots),
                 margins=False)
    by_id = {p["sleeper_id"]: p for p in valued}
    seats, empty = [], []
    for s in lu.starts:
        if s.player is None:
            empty.append(s.slot.label)
            continue
        row = by_id[s.player.id]
        row["group"], row["slot"] = "starter", s.slot.label
        seats.append({"slot": s.slot.label, "sleeper_id": row["sleeper_id"], "name": row["name"],
                      "position": row["position"], "value": row["value"]})
    for p in valued:
        if p["group"] is None:
            p["group"] = "taxi" if p["taxi"] else "bench"

    def part(g: str) -> dict:
        rows = [p for p in valued if p["group"] == g]
        return {"value": sum(p["value"] for p in rows), "n": len(rows)}
    bench = part("bench")
    bench["n_ir"] = sum(1 for p in valued if p["group"] == "bench" and p["ir"])
    return {"starters": {**part("starter"), "slots": seats, "empty_slots": empty, "unmodelled_slots": list(lu.ignored_slots)},
            "bench": bench, "taxi": part("taxi")}


def sheet(league: Mapping | None, rosters: Iterable[Mapping], names: Mapping[int, str], lookup: Callable[[str], Any],
          flavour: str, picks: Mapping | None = None, *, valuation_date: str | None = None) -> dict:
    """Every roster's balance sheet: ``{available, flavour, valuation_date, starter_words, age_words, age_note,
    combined_rank, rosters: [row]}``.

    a row: ``{roster_id, team_name, players: {value, n_valued, n_players, n_unpriced, unpriced_ids, coverage,
    by_position, starters, bench, taxi, rank, of, top}, picks: {available, n, priced, unpriced, value_min, value_max,
    complete, exact}, total: {value_min, value_max, exact, includes_picks, unpriced_players, unpriced_picks},
    combined_rank: {min, max} | None, age, assets: [player]}``.

    ``picks``: the priced inventory block (``priced_inventory`` with ``available``), or None / unavailable — then the
    total is the player subtotal alone and says so (``includes_picks: False``)."""
    rosters = [r for r in rosters or [] if isinstance(r, Mapping) and _int(r.get("roster_id")) is not None]
    slots = list((league or {}).get("roster_positions") or [])
    have_picks = bool(picks and picks.get("available"))
    pick_rows = {int(x["roster_id"]): x for x in (picks or {}).get("rosters") or []} if have_picks else {}
    rows = []
    for r in rosters:
        rid = int(r["roster_id"])
        valued, unpriced = roster_players(r, lookup, flavour)
        split = _split(valued, slots)
        value = sum(p["value"] for p in valued)
        n_players = len(_ids(r.get("players")))
        by_pos = []
        for pos in POSITIONS:
            ps = [p for p in valued if p["position"] == pos]
            v = sum(p["value"] for p in ps)
            by_pos.append({"position": pos, "value": v, "n": len(ps), "share": round(v / value, 4) if value else None})
        pk = pick_rows.get(rid)
        if pk is not None:
            pblock = {"available": True, "n": pk["n"], "priced": pk["priced"], "unpriced": pk["unpriced"],
                      "value_min": pk["value_min"], "value_max": pk["value_max"], "complete": pk["complete"],
                      "exact": pk["value_min"] == pk["value_max"]}
        else:
            pblock = {"available": False, "n": None, "priced": None, "unpriced": None, "value_min": None,
                      "value_max": None, "complete": False, "exact": False}
        lo, hi = value + (pblock["value_min"] or 0), value + (pblock["value_max"] or 0)
        rows.append({"roster_id": rid, "team_name": names.get(rid),
                     "players": {"value": value, "n_valued": len(valued), "n_players": n_players,
                                 "n_unpriced": len(unpriced), "unpriced_ids": unpriced,
                                 "coverage": round(len(valued) / n_players, 4) if n_players else None,
                                 "by_position": by_pos, **split, "rank": None, "of": len(rosters),
                                 "top": ({"name": valued[0]["name"], "position": valued[0]["position"], "value": valued[0]["value"]}
                                         if valued else None)},
                     "picks": pblock,
                     "total": {"value_min": lo, "value_max": hi, "exact": lo == hi, "includes_picks": pk is not None,
                               "unpriced_players": len(unpriced), "unpriced_picks": pblock["unpriced"]},
                     "combined_rank": None, "age": age_view(valued), "assets": valued})
    for i, x in enumerate(sorted(rows, key=lambda x: (-x["players"]["value"], x["roster_id"])), 1):
        x["players"]["rank"] = i
    missing = [x for x in rows if x["picks"]["available"] and not x["picks"]["complete"]]
    if not have_picks or any(not x["picks"]["available"] for x in rows):
        combined = {"available": False, "reason": "no_pick_inventory", "words": RANK_NO_PICKS}
    elif missing:
        n = sum(x["picks"]["unpriced"] for x in missing)
        combined = {"available": False, "reason": "picks_unpriced", "unpriced_picks": n, "rosters": len(missing),
                    "words": RANK_INCOMPLETE.format(n=n, s="" if n == 1 else "s", k=len(missing),
                                                    ks="" if len(missing) == 1 else "s", have="has" if n == 1 else "have")}
    else:
        for x in rows:
            lo, hi = x["total"]["value_min"], x["total"]["value_max"]
            x["combined_rank"] = {"min": 1 + sum(1 for y in rows if y is not x and y["total"]["value_min"] > hi),
                                  "max": 1 + sum(1 for y in rows if y is not x and y["total"]["value_max"] > lo)}
        combined = {"available": True, "reason": None, "exact": all(x["total"]["exact"] for x in rows),
                    "words": ("Ranked on players plus picks." if all(x["total"]["exact"] for x in rows) else
                              "Ranked on players plus picks. Picks without a confirmed slot are a range, so a rank can be a "
                              "range too: the best and worst place the overlapping totals allow.")}
    rows.sort(key=lambda x: (x["players"]["rank"], x["roster_id"]))
    return {"available": True, "flavour": flavour, "valuation_date": valuation_date, "starter_words": STARTER_WORDS,
            "age_words": AGE_WORDS, "age_note": AGE_NOTE, "age_bands": [{"key": k, "label": lab} for k, lab, _lo, _hi in AGE_BANDS],
            "positions": list(POSITIONS), "combined_rank": combined, "rosters": rows}
