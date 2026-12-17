"""Dated franchise snapshots and the two-date comparison (docs/DYNASTY.md § 10; registry row fs1.0).

There is no value history upstream that we may use as ours: the value file is rebuilt in place, and rosters move.
What is not written down on the day cannot be compared later, and **a past price is never reconstructed from a
current one**. So a snapshot is recorded (``snapshot``; the writer is ``scripts/franchise_snapshot.py``, the table
``franchise.snapshots`` in ``scripts/hosted_franchise.sql``) and a comparison (``compare``) reads two recorded
snapshots and nothing else.

**A snapshot** — one league, one day, one valuation format:

``{version, league_key, taken_on, flavour, scale, scrape_date, source, teams, rosters: [roster], assets: {players,
picks, exercised}, content_key}``

* a roster: ``{roster_id, team_name, player_value, n_valued, n_players, starters, bench, taxi, capital_min,
  capital_max, picks, picks_unpriced, total_min, total_max, rank, combined_rank_min, combined_rank_max}`` (the
  balance sheet's numbers, ``franchise_value.sheet``; capital None when pick ownership was not read);
* ``assets.players``: every owned player, priced or not — ``{id (Sleeper id), r (roster), v (value | None: unpriced),
  n (name), p (position)}`` (a name is a label here, never a key);
* ``assets.picks``: every unspent pick — ``{k (season-round-original roster), r (holder), lo, hi (None: unpriced),
  st (price status), l (label)}``;
* ``assets.exercised``: the selections of the league's last two drafts — ``{k, id (player), r (the roster that
  picked)}`` — so a pick that was held at one snapshot and is a player at the next reads as a conversion.

``content_key`` is a hash of everything but the day: a night on which nothing moved (same value file, same owners)
does not write a second copy — the stored row's ``last_seen_on`` moves instead.

**Comparable** (``comparable``): two snapshots are compared only when they are the same league, the same valuation
format and the same ``scale`` (``SCALE``: the source's value scale as this code reads it; bump it if the source ever
rescales, and old snapshots stop being compared with new ones).

**The comparison** (``compare(a, b, roster_id)``, a the earlier): for one roster, each asset falls in exactly one line —

* ``retained``: a player on the roster at both dates and priced at both → the change in his price;
* ``incoming`` / ``outgoing``: a player on the roster at one date only (not a conversion) → his price at the date he
  was there;
* ``conversions``: a pick held at a that the later snapshot's ``exercised`` says this roster used on a player who is
  on the roster at b → the pick's price then (a range when it was one), the player's price now;
* ``picks_retained`` / ``picks_incoming`` / ``picks_outgoing``: picks, the same way (a pick that is neither held at b
  nor a recorded conversion of this roster's is outgoing: traded, or used on a player who has since left);
* ``coverage``: an asset held at both dates and priced at one only — a change in what the source covers, never a
  gain or a loss.

The player lines reconcile: ``b.player_value − a.player_value = retained + incoming − outgoing + converted +
coverage gained − coverage lost`` (``reconciles``; the tests hold it).
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from typing import Any

VERSION = 1
SCALE = "dynastyprocess-values-1"       # the source's value scale as read here; a rescale upstream is a new scale
NOT_COMPARABLE = {"league": "The two snapshots are of different leagues.",
                  "flavour": "The two snapshots use different valuation formats.",
                  "scale": "The two snapshots use different valuation scales.",
                  "order": "The first date must be earlier than the second.",
                  "roster": "That roster is not in both snapshots."}
FIRST_WORDS = "Recording started {date}; a comparison is available after the next snapshot."
NONE_WORDS = "No snapshot has been recorded for this league yet, so there is nothing to compare."
NEVER_WORDS = "Past prices are never rebuilt from today's values: only recorded snapshots are compared."


def content_key(snap: Mapping) -> str:
    body = {k: snap.get(k) for k in ("version", "league_key", "flavour", "scale", "scrape_date", "rosters", "assets")}
    return hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":")).encode()).hexdigest()[:32]


def snapshot(sheet: Mapping, pick_inventory: Mapping | None, *, league_key: str, taken_on: str, source: Mapping,
             season: int | None = None, exercised: list[Mapping] | None = None) -> dict:
    """The snapshot of a balance sheet (``franchise_value.sheet``) and its priced pick inventory on ``taken_on``
    (YYYY-MM-DD). ``exercised``: ``pick_inventory.inventory``'s selections; those of the last two drafts are kept."""
    rosters, players = [], []
    for x in sheet.get("rosters") or []:
        pl, pk, tot, cr = x["players"], x["picks"], x["total"], x.get("combined_rank") or {}
        rosters.append({"roster_id": x["roster_id"], "team_name": x.get("team_name"), "player_value": pl["value"],
                        "n_valued": pl["n_valued"], "n_players": pl["n_players"], "starters": pl["starters"]["value"],
                        "bench": pl["bench"]["value"], "taxi": pl["taxi"]["value"],
                        "capital_min": pk["value_min"] if pk["available"] else None,
                        "capital_max": pk["value_max"] if pk["available"] else None,
                        "picks": pk["n"], "picks_unpriced": pk["unpriced"],
                        "total_min": tot["value_min"] if tot["includes_picks"] else None,
                        "total_max": tot["value_max"] if tot["includes_picks"] else None,
                        "rank": pl["rank"], "combined_rank_min": cr.get("min"), "combined_rank_max": cr.get("max")})
        for a in x.get("assets") or []:
            players.append({"id": a["sleeper_id"], "r": x["roster_id"], "v": a["value"], "n": a["name"], "p": a["position"]})
        for pid in pl.get("unpriced_ids") or []:
            players.append({"id": str(pid), "r": x["roster_id"], "v": None, "n": None, "p": None})
    picks = []
    have_picks = bool(pick_inventory and pick_inventory.get("available"))
    for p in (pick_inventory or {}).get("picks") or []:
        pr = p.get("price") or {}
        picks.append({"k": p["key"], "r": p["owner_roster_id"], "lo": pr.get("min"), "hi": pr.get("max"),
                      "st": pr.get("status"), "l": p.get("label")})
    floor = (int(season) - 1) if season is not None else None
    done = [{"k": e["key"], "id": str(e["player_id"]), "r": e.get("owner_roster_id")} for e in exercised or []
            if e.get("key") and e.get("player_id") and (floor is None or int(e.get("season") or 0) >= floor)]
    snap = {"version": VERSION, "league_key": str(league_key), "taken_on": taken_on, "flavour": sheet.get("flavour"),
            "scale": SCALE, "scrape_date": source.get("scrape_date"), "source": source.get("name"),
            "teams": len(rosters), "picks_read": have_picks,
            "rosters": sorted(rosters, key=lambda r: r["roster_id"]),
            "assets": {"players": sorted(players, key=lambda a: (a["r"], a["id"])),
                       "picks": sorted(picks, key=lambda a: a["k"]), "exercised": sorted(done, key=lambda a: a["k"])}}
    snap["content_key"] = content_key(snap)
    return snap


def comparable(a: Mapping, b: Mapping) -> tuple[bool, str | None]:
    """(ok, the reason it is not): the same league, format and scale, a before b."""
    if a.get("league_key") != b.get("league_key"):
        return False, "league"
    if a.get("flavour") != b.get("flavour"):
        return False, "flavour"
    if a.get("scale") != b.get("scale"):
        return False, "scale"
    if str(a.get("taken_on")) >= str(b.get("taken_on")):
        return False, "order"
    return True, None


def _line(rows: list[dict], key: str = "value") -> dict:
    return {"n": len(rows), key: sum(r[key] for r in rows if r.get(key) is not None), "rows": rows}


def _range(lo: Any, hi: Any) -> dict:
    return {"min": lo, "max": hi}


def compare(a: Mapping, b: Mapping, roster_id: int) -> dict:
    """The change in one roster between two snapshots (see the module docstring). ``available: False`` with the
    reason when they cannot be compared."""
    ok, why = comparable(a, b)
    rid = int(roster_id)
    ra = next((r for r in a.get("rosters") or [] if r["roster_id"] == rid), None)
    rb = next((r for r in b.get("rosters") or [] if r["roster_id"] == rid), None)
    if ok and (ra is None or rb is None):
        ok, why = False, "roster"
    if not ok:
        return {"available": False, "reason": why, "words": NOT_COMPARABLE[why], "from": a.get("taken_on"), "to": b.get("taken_on")}
    pa = {x["id"]: x for x in a["assets"]["players"] if x["r"] == rid}
    pb = {x["id"]: x for x in b["assets"]["players"] if x["r"] == rid}
    name_b = {x["id"]: x for x in b["assets"]["players"]}
    ka = {x["k"]: x for x in a["assets"]["picks"] if x["r"] == rid}
    kb = {x["k"]: x for x in b["assets"]["picks"] if x["r"] == rid}
    became = {e["k"]: e["id"] for e in b["assets"].get("exercised") or [] if e.get("r") == rid}
    conversions, converted_ids = [], set()
    for k, pk in ka.items():
        pid = became.get(k)
        if k in kb or pid is None or pid not in pb or pid in pa:
            continue
        pl = pb[pid]
        converted_ids.add(pid)
        conversions.append({"key": k, "label": pk.get("l"), "pick": _range(pk["lo"], pk["hi"]), "pick_status": pk.get("st"),
                            "id": pid, "name": pl.get("n"), "position": pl.get("p"), "value": pl["v"]})
    retained, incoming, outgoing, gained, lost = [], [], [], [], []
    for pid, y in pb.items():
        x = pa.get(pid)
        if x is None:
            if pid not in converted_ids:
                incoming.append({"id": pid, "name": y.get("n"), "position": y.get("p"), "value": y["v"]})
        elif x["v"] is not None and y["v"] is not None:
            retained.append({"id": pid, "name": y.get("n") or x.get("n"), "position": y.get("p") or x.get("p"),
                             "from": x["v"], "to": y["v"], "change": y["v"] - x["v"]})
        elif x["v"] is None and y["v"] is not None:
            gained.append({"id": pid, "name": y.get("n"), "position": y.get("p"), "value": y["v"], "kind": "player"})
        elif x["v"] is not None and y["v"] is None:
            lost.append({"id": pid, "name": x.get("n"), "position": x.get("p"), "value": x["v"], "kind": "player"})
    for pid, x in pa.items():
        if pid not in pb:
            now = name_b.get(pid)
            outgoing.append({"id": pid, "name": x.get("n"), "position": x.get("p"), "value": x["v"],
                             "now_roster_id": now["r"] if now else None})
    converted_keys = {c["key"] for c in conversions}
    kept, pin, pout = [], [], []
    for k, y in kb.items():
        x = ka.get(k)
        if x is None:
            pin.append({"key": k, "label": y.get("l"), "price": _range(y["lo"], y["hi"]), "status": y.get("st")})
        elif (x["lo"] is None) != (y["lo"] is None):
            (gained if x["lo"] is None else lost).append({"key": k, "label": y.get("l"), "kind": "pick",
                                                          "price": _range(*((y["lo"], y["hi"]) if x["lo"] is None else (x["lo"], x["hi"])))})
        else:
            single = x["lo"] is not None and x["lo"] == x["hi"] and y["lo"] == y["hi"]
            kept.append({"key": k, "label": y.get("l"), "from": _range(x["lo"], x["hi"]), "to": _range(y["lo"], y["hi"]),
                         "change": (y["lo"] - x["lo"]) if single else None})
    for k, x in ka.items():
        if k not in kb and k not in converted_keys:
            pout.append({"key": k, "label": x.get("l"), "price": _range(x["lo"], x["hi"]), "status": x.get("st"),
                         "exercised": k in became})
    retained.sort(key=lambda r: -abs(r["change"]))
    for rows in (incoming, outgoing):
        rows.sort(key=lambda r: -(r["value"] or 0))
    v_ret = sum(r["change"] for r in retained)
    v_in = sum(r["value"] or 0 for r in incoming)
    v_out = sum(r["value"] or 0 for r in outgoing)
    v_conv = sum(c["value"] or 0 for c in conversions)
    v_gain = sum(g["value"] for g in gained if g["kind"] == "player")
    v_lost = sum(g["value"] for g in lost if g["kind"] == "player")
    change = rb["player_value"] - ra["player_value"]
    cap = (ra["capital_min"] is not None and rb["capital_min"] is not None)
    return {"available": True, "reason": None, "roster_id": rid, "team_name": rb.get("team_name"),
            "from": a["taken_on"], "to": b["taken_on"], "flavour": b["flavour"], "scale": b["scale"],
            "scrape_from": a.get("scrape_date"), "scrape_to": b.get("scrape_date"),
            "player_value": {"from": ra["player_value"], "to": rb["player_value"], "change": change},
            "capital": {"from": _range(ra["capital_min"], ra["capital_max"]), "to": _range(rb["capital_min"], rb["capital_max"])} if cap else None,
            "rank": {"from": ra.get("rank"), "to": rb.get("rank")},
            "combined_rank": {"from": _range(ra.get("combined_rank_min"), ra.get("combined_rank_max")),
                              "to": _range(rb.get("combined_rank_min"), rb.get("combined_rank_max"))},
            "retained": {"n": len(retained), "change": v_ret, "rows": retained},
            "incoming": {"n": len(incoming), "value": v_in, "unpriced": sum(1 for r in incoming if r["value"] is None), "rows": incoming},
            "outgoing": {"n": len(outgoing), "value": v_out, "unpriced": sum(1 for r in outgoing if r["value"] is None), "rows": outgoing},
            "conversions": {"n": len(conversions), "value": v_conv, "rows": conversions},
            "picks_retained": {"n": len(kept), "rows": kept}, "picks_incoming": {"n": len(pin), "rows": pin},
            "picks_outgoing": {"n": len(pout), "rows": pout},
            "coverage": {"gained": gained, "lost": lost, "player_value_gained": v_gain, "player_value_lost": v_lost,
                         "valued_from": ra["n_valued"], "valued_to": rb["n_valued"],
                         "players_from": ra["n_players"], "players_to": rb["n_players"]},
            "reconciles": change == v_ret + v_in - v_out + v_conv + v_gain - v_lost,
            "words": NEVER_WORDS}


def movement(a: Mapping, current: Mapping[str, int | None]) -> dict[str, dict]:
    """Per player: his price in snapshot ``a`` and now (``current``: Sleeper id → today's value in the same format) —
    ``{id: {from, to, change, since}}`` for players priced at both. The caller checks format and scale first."""
    out: dict[str, dict] = {}
    for x in a.get("assets", {}).get("players") or []:
        now = current.get(x["id"])
        if x["v"] is None or now is None:
            continue
        out[x["id"]] = {"from": x["v"], "to": int(now), "change": int(now) - x["v"], "since": a.get("taken_on")}
    return out
