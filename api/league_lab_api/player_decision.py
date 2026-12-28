"""The player card's Overview, typed (docs/PLAYER_CARD.md, the brief § 2, 3, 5 "Pass A").

Four blocks the card route adds to `GET /api/player/{gsis}`: ``decision`` (where he is in the SUBMITTED lineup and what
My Week's availability-aware suggestion does with him), ``forecast`` (projected, middle 50 %, season points per game),
``evidence`` (one usage comparison from ``league_lab.roles.role_change`` and one takeaway) and ``game`` (+
``matchup_line``). Every function here is pure: plain frames and dicts in, plain dicts out, no database (the glue in
``player.py`` reads the inputs and calls these). Display copy is built from the typed facts by fixed templates; nothing
here parses display copy for logic.

The call is My Week's (``myweek.build_actions`` on the same roster context + ``myweek.final_lineup`` with its swaps),
never ``myweek.lineup``'s projection-only order: the projection-only lineup appears only as the hypothetical
replacement ``chain`` (``cards.replacement_chain_rows``), labelled so.
"""

from __future__ import annotations

import math
import re

import pandas as pd

from . import myweek as MW
from .applib import cards

PLATFORM = "Sleeper"
CANT_WORDS = {"OUT": "is out", "IR": "is on injured reserve", "PUP": "is on the PUP list", "SUS": "is suspended",
              "DOUBTFUL": "is doubtful", "BYE": "is on a bye", "TAXI": "is on your taxi squad"}
REASON_WORDS = {"bye": "is on a bye", "out": "is out", "doubtful": "is doubtful", "ir slot": "is in your IR slot",
                "taxi squad": "is on your taxi squad", "nfl injured reserve": "is on injured reserve",
                "no nfl team": "has no NFL team", "game started (bench)": "is locked on your bench"}
SLEEPER_SPOT = {"ir slot": "IR", "taxi squad": "Taxi"}
NUMBER_WORDS = {1: "one", 2: "two", 3: "three", 4: "four", 5: "five"}


# ---------------------------------------------------------------------------------------------------- small helpers
def _num(v) -> float | None:
    if v is None or isinstance(v, bool):
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(f) or math.isinf(f) else f


def _str(v) -> str | None:
    return v.strip() if isinstance(v, str) and v.strip() else None


def _strip_num(label: str | None) -> str | None:
    """'FLEX2' -> 'FLEX', 'RB1' -> 'RB' (prose); 'Superflex' stays."""
    return re.sub(r"\s*\d+$", "", label) if isinstance(label, str) and label else label


def _label(slot) -> str | None:
    """A lineup slot label as My Week prints it ('WR2', 'FLEX', 'Superflex') from a row's / a placement's label."""
    s = MW._slot_name(_str(slot))
    return cards.slot_label(s) if s else None


def _and(xs: list[str]) -> str:
    xs = [x for x in xs if x]
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " and " + xs[-1] if xs else ""


def _ordinal(n: int) -> str:
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def kickoff_words(ts) -> str | None:
    """'Sun 1:00 PM ET' for a kickoff timestamp (UTC or aware)."""
    if ts is None or (not isinstance(ts, str) and pd.isna(ts)):
        return None
    t = pd.Timestamp(ts)
    t = (t.tz_localize("UTC") if t.tzinfo is None else t).tz_convert("America/New_York")
    return f"{t:%a} {t.hour % 12 or 12}:{t:%M} {'AM' if t.hour < 12 else 'PM'} ET"


def _iso(ts) -> str | None:
    if ts is None or (not isinstance(ts, str) and pd.isna(ts)):
        return None
    t = pd.Timestamp(ts)
    return (t.tz_localize("UTC") if t.tzinfo is None else t.tz_convert("UTC")).isoformat()


class Roster:
    """The roster frame (``cards.lineup_rows``' shape, a roster context's rows) indexed by the action keys (Sleeper id /
    MFL key) and gsis ids."""

    def __init__(self, rows: pd.DataFrame | None) -> None:
        self.rows = rows if rows is not None else pd.DataFrame()
        self.by_key: dict[str, dict] = {}
        self.key_of_gsis: dict[str, str] = {}
        if not self.rows.empty:
            for r in self.rows.to_dict("records"):
                k = _str(r.get("sleeper_player_id"))
                if not k or r.get("is_empty_slot"):
                    continue
                self.by_key[k] = r
                g = _str(r.get("gsis_id"))
                if g:
                    self.key_of_gsis[g] = k
        self.names = [n for n in self.rows["player_name"] if isinstance(n, str)] if "player_name" in self.rows else []

    def row(self, k) -> dict:
        return self.by_key.get(k) or {}

    def full(self, k) -> str:
        return _str(self.row(k).get("player_name")) or "a player"

    def short(self, k) -> str:
        r = self.row(k)
        return MW.short_name(_str(r.get("player_name")) or "a player", r.get("position"), self.names) or "him"

    def value(self, k) -> float | None:
        r = self.row(k)
        return None if MW.unvalued(r) else _num(r.get("value"))

    def pos(self, k) -> str | None:
        return _str(self.row(k).get("position"))

    def locked(self, k) -> bool:
        return bool(self.row(k).get("locked_now"))

    def who(self, k) -> dict:
        return {"gsis_id": _str(self.row(k).get("gsis_id")), "name": self.full(k)} if k else None

    def cant_words(self, k) -> str:
        r = self.row(k)
        s = (_str(r.get("chip")) or _str(r.get("report_status")) or "").upper()
        why = str(r.get("reason") or "").strip().lower()
        if why in REASON_WORDS and s not in CANT_WORDS:
            return REASON_WORDS[why]
        return CANT_WORDS.get("BYE" if why == "bye" else s, REASON_WORDS.get(why, "cannot play this week"))


def sleeper_slot(key: str | None, current: dict[str, str] | None) -> str | None:
    """His slot in the submitted lineup as a manager reads it: the provider's code, numbered in the provider's own
    order when the lineup has more than one of that code ('RB2', 'FLEX', 'Superflex'); None when not in it or when the
    code is unknown (the nightly's copy says who starts, not where)."""
    if not key or not current or key not in current:
        return None
    code = str(current.get(key) or "").upper()
    if not code:
        return None
    same = [k for k, c in current.items() if str(c or "").upper() == code]
    label = f"{code}{same.index(key) + 1}" if len(same) > 1 else code
    return cards.slot_label(label)


def final_placement(R: Roster, acts: dict | None, current: dict[str, str] | None) -> dict[str, str]:
    """{key: slot label} of My Week's suggested lineup (the best lineup with its injury-tiebreak swaps, placed legally:
    ``myweek.final_lineup``); the best lineup's own slots when no legal placement exists."""
    rows = R.rows
    if rows.empty:
        return {}
    swaps = [(s.get("in"), s.get("out")) for s in (acts or {}).get("swaps") or []]
    final_at, _applied, _slots = MW.final_lineup(rows, swaps, current)
    if final_at is not None:
        return {k: str(v) for k, v in final_at.items()}
    return {k: str(r.get("slot")) for k, r in R.by_key.items() if r.get("role") == "starter" and _str(r.get("slot"))}


def _slot_code_of(R: Roster, label: str | None) -> str:
    """A placement label's type code ('WR2' -> 'WR', 'FLEX' -> 'FLEX', 'SUPER_FLEX' -> 'SUPER_FLEX')."""
    lab = MW._slot_name(label) or ""
    rows = R.rows
    if "slot_type" in rows and "slot" in rows:
        hit = rows[(rows["role"] == "starter") & (rows["slot"].astype(str) == lab)]
        if not hit.empty and _str(hit.iloc[0].get("slot_type")):
            return str(hit.iloc[0]["slot_type"]).upper()
    return MW._slot_code(lab, None)


def comparison_kind(code: str, position: str | None) -> str:
    c = (code or "").upper()
    if c == "SUPER_FLEX":
        return "superflex"
    if position and c == position.upper():
        return "same_slot"
    return "flex"


def rival(R: Roster, me: str | None, final_at: dict[str, str], position: str | None = None) -> dict | None:
    """The one comparison for a player outside the lineup: the lowest-projected unlocked starter of the suggested lineup
    in a slot his position may fill ({kind, slot, other_key, code}); ``me`` None = a player not on the roster frame
    (a free agent: ``position`` says what he plays)."""
    pos = position or (R.pos(me) if me else None)
    best = None
    for k, lab in final_at.items():
        if k == me or R.locked(k) or R.value(k) is None:
            continue
        code = _slot_code_of(R, lab)
        el = MW._slot_elig(code)
        if el is not None and pos not in el:
            continue
        if best is None or R.value(k) < R.value(best[0]):
            best = (k, lab, code)
    if best is None:
        return None
    k, lab, code = best
    return {"other_key": k, "slot": _strip_num(_label(lab)), "code": code, "kind": comparison_kind(code, pos)}


def comparison_block(R: Roster, me: str, other: str, kind: str, slot: str | None, me_value: float | None = None) -> dict | None:
    mv = R.value(me) if me_value is None else me_value
    ov = R.value(other)
    if mv is None or ov is None:
        return None
    return {"kind": kind, "slot": slot,
            "me": {**R.who(me), "proj": mv} if me in R.by_key else {"gsis_id": None, "name": None, "proj": mv},
            "other": {**R.who(other), "proj": ov}, "margin": ov - mv}


def chain_block(R: Roster, me: str, acts: dict | None) -> dict | None:
    """The projection-only lineup without him (``cards.replacement_chain_rows``: the re-solve, locks kept), as moves;
    None when the chain cannot be read or names a move we cannot show."""
    rows = R.rows
    hit = rows[rows["sleeper_player_id"] == me] if "sleeper_player_id" in rows else pd.DataFrame()
    if hit.empty:
        return None
    starter = hit.iloc[0]
    try:
        ch = cards.replacement_chain_rows(starter, rows)
    except Exception:  # noqa: BLE001 - a chain we cannot read is not shown
        return None
    if ch is None:
        return None
    loss = _num(cards.chain_cost(starter, {"chain": ch}, rows))
    if loss is None:
        loss = _num(ch.get("cost"))
    id_to_key: dict[str, str] = {}
    for k, r in R.by_key.items():
        for c in ("gsis_id", "sleeper_player_id"):
            v = _str(r.get(c))
            if v:
                id_to_key.setdefault(v, k)
    moves, empty = [], False
    for c in ch.get("chain") or []:
        kind = c.get("kind")
        if kind == "empty":
            empty = True
            continue
        k = id_to_key.get(str(c.get("player_id")))
        if k is None:
            return None
        frm = _strip_num(_label(c.get("from_slot"))) if c.get("from_slot") else "BN"
        to = _strip_num(_label(c.get("to_slot"))) if c.get("to_slot") else "BN"
        moves.append({**R.who(k), "from": frm, "to": to})
    if not moves and not empty:
        return None
    swapped = {x for s in (acts or {}).get("swaps") or [] for x in (s.get("in"), s.get("out")) if x}
    movers = {id_to_key.get(str(c.get("player_id"))) for c in ch.get("chain") or [] if c.get("player_id")}
    return {"hypothetical": True, "loss": loss, "moves": moves, "empty": empty,
            "differs_from_suggestion": bool(movers & swapped)}


def alternative_block(R: Roster, key: str | None, slot: str | None) -> dict:
    """MR-1: the eligible player to compare him with, or that there is none. ``slot``: the spot he would fill."""
    if key is None:
        return {"status": "none", "player": None, "slot": None}
    return {"status": "found", "player": {**R.who(key), "proj": R.value(key)}, "slot": slot}


def find_action(acts: dict | None, me: str) -> tuple[int | None, dict | None]:
    """(index, action) of the one My Week action he belongs to (shown actions first, then the 'more' ones)."""
    seq = list((acts or {}).get("actions") or []) + list((acts or {}).get("more_actions") or [])
    for n, a in enumerate(seq):
        keys = {p.get("key") for side in ("start", "sit") for p in a.get(side) or []}
        keys |= {x for p in a.get("pairs") or [] for x in (p.get("in"), p.get("out")) if x}
        keys |= set((a.get("open_slot") or {}).get("players") or [])
        if me in keys:
            return n, a
    return None, None


def changes_of(R: Roster, a: dict | None) -> list[dict]:
    out = []
    for p in (a or {}).get("pairs") or []:
        out.append({"slot": p.get("slot"), "in": R.who(p.get("in")) if p.get("in") else None,
                    "out": R.who(p.get("out")) if p.get("out") else None})
    return out


def review_label(n: int) -> str:
    return {1: "Review the change", 2: "Review both changes"}.get(n, f"Review all {n} changes")


def _plain(md: str | None) -> str:
    return re.sub(r"\*\*|\[|\]\([^)]*\)", "", md or "").strip()


# ---------------------------------------------------------------------------------------------------- decision
def decide(*, gsis: str, name: str | None, position: str | None, week: int | None, locked: bool,
           ownership: str, owner_team: str | None = None, rows: pd.DataFrame | None = None,
           current: dict[str, str] | None = None, acts: dict | None = None, roster_line: dict | None = None,
           proj: float | None = None, kickoff=None, platform: str = PLATFORM, my_week_href: str | None = None,
           compare_href=None, source: dict | None = None, sits: bool = False,
           cards_out: list[dict] | None = None) -> dict | None:
    """The ``decision`` block (docs/PLAYER_CARD.md). ``ownership``: mine | other_team | free_agent | none. ``rows``: the
    viewer's roster context rows; ``current``: the submitted lineup {key: provider slot code} (None = unknown);
    ``acts``: ``myweek.build_actions``' answer on those rows (``cards_out``: the cards it marked); ``roster_line``:
    ``player.roster_line``'s answer (a free agent's evaluation). None when there is no week to decide."""
    if week is None:
        return None
    last = cards.last_name(name, position) or (name or "He")
    state = "locked" if locked else "open"
    lock = None if locked or kickoff is None else {"kickoff": _iso(kickoff), "words": MW.lock_words(kickoff)}
    base = {"state": state, "ownership": ownership, "owner_team": owner_team if ownership == "other_team" else None,
            "sleeper": None, "call": None, "changes": [], "gain": None, "comparison": None, "chain": None,
            "alternative": None, "action": None, "lock": lock, "source": source or {"at": None, "revision": None}}
    cmp_href = compare_href or (lambda a, b: None)

    if ownership == "other_team":
        base["sleeper"] = {"known": False, "slot": None, "platform": platform,
                           "words": f"On {owner_team}" if owner_team else "On another team"}
        base["call"] = {"kind": "none", "slot": None, "headline": f"Rostered by {owner_team}" if owner_team else
                        "On another team in this league", "reason": "He is not on your roster."}
        return base

    R = Roster(rows)
    if ownership in ("free_agent", "none"):
        base["sleeper"] = {"known": False, "slot": None, "platform": platform,
                           "words": "Free agent" if ownership == "free_agent" else "Not in this league"}
        return _free_agent(base, R, gsis, name, last, position, roster_line, proj, ownership, cmp_href)

    # ---- mine
    me = R.key_of_gsis.get(str(gsis))
    known = current is not None
    sslot = sleeper_slot(me, current)
    in_sub = known and me is not None and me in current
    row = R.row(me) if me else {}
    reason_l = str(row.get("reason") or "").strip().lower()
    if not known:
        words, sl = "Lineup unavailable", None
    elif in_sub:
        sl = sslot or None
        words = f"{platform} · {sslot}" if sslot else f"{platform} · In your lineup"
    else:
        spot = SLEEPER_SPOT.get(reason_l)
        sl = spot or "BN"
        words = f"{platform} · {spot or 'Bench'}"
    if locked and known:
        words += " · Locked"
    base["sleeper"] = {"known": known, "slot": sl, "platform": platform, "words": words}
    if me is None or R.rows.empty:
        base["call"] = {"kind": "none", "slot": None, "headline": f"{last} is not in this week's lineup data",
                        "reason": "Your roster changed since the last refresh."}
        return base

    final_at = final_placement(R, acts, current)
    my_slot = _label(final_at.get(me)) if me in final_at else None
    # one label for one spot: a player ISAF keeps in the same kind of spot he holds in the submitted lineup is named by
    # the platform's own label ("Sleeper · RB2" and "Keep Coleman at RB2", never RB1 beside RB2: the two numberings
    # order equal slots differently — Sleeper by its slot order, ISAF by projection)
    if in_sub and sslot and my_slot and _strip_num(sslot) == _strip_num(my_slot):
        my_slot = sslot
    _idx, act = find_action(acts, me)
    team_href = my_week_href

    # ---- locked: no swaps, no actions
    if locked:
        where = sslot if in_sub else (_label(row.get("slot")) if row.get("role") == "starter" and not known else None)
        base["call"] = {"kind": "locked", "slot": where,
                        "headline": f"Locked in your {where} slot" if where else
                        ("Locked in your lineup" if in_sub else "Locked on your bench"),
                        "reason": "His game has started."}
        base["lock"] = None
        return base

    # ---- he cannot play (bye, out, IR, taxi): the constraint, and the replacement first when he is in the lineup
    if row.get("role") == "unplayable" or sits:
        cant = R.cant_words(me)
        pair = next((p for p in (act or {}).get("pairs") or [] if p.get("out") == me), None)
        if in_sub and pair and pair.get("in"):
            repl = pair["in"]
            spot = _strip_num(pair.get("slot")) or sslot
            base["call"] = {"kind": "bench", "slot": None,
                            "headline": f"Start {R.short(repl)} in his {spot} spot" if spot else f"Start {R.short(repl)} in his place",
                            "reason": f"{last} {cant}."}
        elif in_sub:
            base["call"] = {"kind": "bench", "slot": None, "headline": f"Take {last} out of your lineup",
                            "reason": f"{last} {cant}; nobody on your bench can fill his spot."}
        else:
            base["call"] = {"kind": "bench", "slot": None, "headline": f"Keep {last} out of your lineup",
                            "reason": f"{last} {cant}."}
        if act is not None and (pair is not None or me in {p.get("key") for p in act.get("sit") or []}):
            _attach_action(base, R, act, team_href)
        return base

    # ---- in a change My Week suggests
    pairs = (act or {}).get("pairs") or []
    if act is not None and act.get("kind") == "change" and pairs:
        mine_in = next((p for p in pairs if p.get("in") == me), None)
        mine_out = next((p for p in pairs if p.get("out") == me), None)
        others = [p for p in pairs if p is not mine_in and p is not mine_out]
        tail = ""
        if others:
            spots = list(dict.fromkeys(_strip_num(p.get("slot")) or "other" for p in others))
            tail = f" and review the {_and(spots)} change{'s' if len(others) > 1 else ''}"
        if mine_in is not None:
            slot = mine_in.get("slot") or my_slot
            o = mine_in.get("out")
            if o is None:
                why = f"an open {_strip_num(slot)} spot" if slot else "an open spot"
                reason = f"On your {platform} bench. Start him in {why}{tail}."
            elif R.row(o).get("role") == "unplayable":
                reason = f"On your {platform} bench. Start him in place of {R.full(o)}, who {R.cant_words(o)}{tail}."
            else:
                reason = f"On your {platform} bench. Start him over {R.full(o)}{tail}."
            if in_sub:          # he moves within the lineup (a slide): not on the bench
                reason = f"Move him to {slot}{tail}." if slot else reason
            base["call"] = {"kind": "start", "slot": slot, "headline": f"Start {last} at {slot}" if slot else f"Start {last}",
                            "reason": reason}
            if o is not None:
                code = _slot_code_of(R, final_at.get(me)) if me in final_at else ""
                base["comparison"] = comparison_block(R, me, o, comparison_kind(code, position), _strip_num(slot))
        elif mine_out is not None:
            i = mine_out.get("in")
            spot = _strip_num(mine_out.get("slot")) or _strip_num(sslot)
            base["call"] = {"kind": "bench", "slot": None, "headline": f"Bench {last}",
                            "reason": (f"Start {R.full(i)} at {spot} in his place{tail}." if i and spot else
                                       f"Start {R.full(i)} in his place{tail}." if i else f"Take him out of your lineup{tail}.")}
            if i:
                code = _slot_code_of(R, final_at.get(i)) if i in final_at else ""
                base["comparison"] = comparison_block(R, me, i, comparison_kind(code, position), spot)
        else:
            act = None              # named in the action (a coin-flip alternative), not one of its changes
        if act is not None:
            _attach_action(base, R, act, team_href)
            return base

    # ---- a close call My Week shows (a coin flip a status breaks): his only when he is one of its two players
    if act is not None and act.get("kind") == "close":
        flip = {x for s in (acts or {}).get("swaps") or [] for x in (s.get("in"), s.get("out")) if x}
        for i in act.get("cards") or []:
            c = (cards_out or [])[i] if isinstance(i, int) and i < len(cards_out or []) else {}
            pair = {c.get("key"), c.get("alt_key")} - {None}
            hurt = any(_str(R.row(k).get("chip")) or _str(R.row(k).get("report_status")) for k in pair)
            if (c.get("status") == "close" or c.get("strength") == "coin flip") and hurt:
                flip |= pair
        if me not in flip:
            act = None
    if act is not None and act.get("kind") == "close":
        starts = {p.get("key") for p in act.get("start") or []}
        if me in starts:
            verb = "Keep" if in_sub else "Start"
            base["call"] = {"kind": "keep" if in_sub else "start", "slot": my_slot,
                            "headline": f"{verb} {last} at {my_slot} for now" if my_slot else f"{verb} {last} for now",
                            "reason": _plain(act.get("reason")) or None}
        else:
            base["call"] = {"kind": "bench", "slot": None, "headline": f"Keep {last} on the bench for now" if not in_sub
                            else f"Bench {last} for now", "reason": _plain(act.get("reason")) or None}
        _attach_action(base, R, act, team_href)
        return base

    # ---- no change for him: in the suggested lineup, or not
    if me in final_at:
        verb = "Keep" if in_sub else "Start"
        if known and not in_sub:      # a difference My Week calls too small to act on (under half a point)
            base["call"] = {"kind": "compare", "slot": my_slot, "headline": f"Close call at {_strip_num(my_slot)}",
                            "reason": "ISAF's lineup starts him, but by less than half a projected point."}
            rv = rival_in_sub(R, me, current, final_at)
            if rv is not None:
                base["comparison"] = comparison_block(R, me, rv["other_key"], rv["kind"], rv["slot"])
                base["action"] = {"kind": "compare", "label": f"Compare with {R.short(rv['other_key'])}",
                                  "href": cmp_href(R.row(rv["other_key"]).get("gsis_id"), gsis)}
            return base
        ch = chain_block(R, me, acts)
        loss = ch["loss"] if ch else _num(row.get("margin"))
        if ch and ch["moves"] and not ch["empty"]:
            n = len(ch["moves"])
            moves = f"It takes {NUMBER_WORDS.get(n, str(n))} move{'s' if n != 1 else ''} to replace him."
        elif ch and ch["empty"] or (loss is not None and proj is not None and abs(loss - proj) < 0.011):
            moves = "Nobody on your bench can take his place."
        else:
            moves = ""
        lose = f"Your highest projected lineup loses about {loss:.1f} points without him." if loss is not None else ""
        if not known:
            lose = f"Your {platform} lineup is unavailable; ISAF's lineup starts him. " + lose
        base["call"] = {"kind": "keep" if verb == "Keep" else "start", "slot": my_slot,
                        "headline": f"{verb} {last} at {my_slot}" if my_slot else f"{verb} {last}",
                        "reason": " ".join(x for x in (lose, moves) if x) or None}
        if ch:          # MR-1: who comes off the bench in the legal re-solve (locks kept); the chain unread = unknown (null)
            m = next((m for m in ch["moves"] if m["from"] == "BN"), None)
            key = R.key_of_gsis.get(str(m["gsis_id"])) if m else None
            if m is None or key is not None:
                base["alternative"] = alternative_block(R, key, m["to"] if m else None)
        if ch and ch["moves"]:
            base["chain"] = {k: v for k, v in ch.items() if k != "empty"}
        if not known and team_href:
            base["action"] = {"kind": "my_week", "label": "Open My Week", "href": team_href}
        return base

    # ---- on the bench in the suggestion
    my_v = R.value(me)
    rv = rival(R, me, final_at)
    if known and in_sub:              # the suggestion benches him but no action carries it (under half a point)
        head, verb = f"Close call at {_strip_num(sslot) or 'his spot'}", "compare"
        reason = "ISAF's lineup benches him, but by less than half a projected point."
    else:
        head, verb = f"Keep {last} on the bench", "bench"
        own = [k for k, lab in final_at.items() if position and _slot_code_of(R, lab) == position.upper()]
        own.sort(key=lambda k: str(final_at[k]))
        bits = []
        if own:
            ps = position.upper()
            bits.append(f"{_and([R.full(k) for k in own])} fill{'s' if len(own) == 1 else ''} your {ps} "
                        f"spot{'s' if len(own) > 1 else ''}.")
        if rv is not None and rv["kind"] != "same_slot":
            ov = R.value(rv["other_key"])
            higher = my_v is None or (ov is not None and ov > my_v)
            bits.append(f"{R.full(rv['other_key'])} projects higher at {rv['slot']}." if higher else
                        f"{R.full(rv['other_key'])} gets the {rv['slot']} spot: a coin flip by the projection.")
        if my_v is None:
            bits.append("He has no projection this week.")
        reason = " ".join(bits) or None
    base["call"] = {"kind": verb, "slot": None, "headline": head, "reason": reason}
    base["alternative"] = alternative_block(R, rv["other_key"] if rv else None, rv["slot"] if rv else None)      # MR-1
    if rv is not None:
        base["comparison"] = comparison_block(R, me, rv["other_key"], rv["kind"], rv["slot"])
        base["action"] = {"kind": "compare", "label": f"Compare with {R.short(rv['other_key'])}",
                          "href": cmp_href(R.row(rv["other_key"]).get("gsis_id"), gsis)}
    return base


def rival_in_sub(R: Roster, me: str, current: dict[str, str] | None, final_at: dict[str, str]) -> dict | None:
    """For a player ISAF starts and the submitted lineup does not (by under half a point): the submitted starter he would
    replace — one ISAF benches whose slot code admits him."""
    pos = R.pos(me)
    for k, code in (current or {}).items():
        if k == me or k in final_at or k not in R.by_key:
            continue
        el = MW._slot_elig(code)
        if el is None or pos in el:
            c = str(code or "").upper()
            return {"other_key": k, "slot": _strip_num(cards.slot_label(c)) if c else None,
                    "kind": comparison_kind(c, pos)}
    return None


def _attach_action(base: dict, R: Roster, act: dict, href: str | None) -> None:
    ch = changes_of(R, act)
    base["changes"] = ch
    base["gain"] = _num(act.get("gain"))
    if act.get("lock"):
        base["lock"] = {"kickoff": act["lock"].get("kickoff"), "words": act["lock"].get("words")}
    n = len(ch)
    base["action"] = ({"kind": "review_changes", "label": review_label(n), "href": href} if n else
                      {"kind": "my_week", "label": "Open My Week", "href": href})


def _free_agent(base: dict, R: Roster, gsis: str, name: str | None, last: str, position: str | None, rl: dict | None,
                proj: float | None, ownership: str, cmp_href) -> dict:
    kind = (rl or {}).get("kind")
    if ownership == "none":
        base["call"] = {"kind": "none", "slot": None, "headline": "Not in this league's player pool", "reason": None}
        return base
    if R.rows.empty:
        base["call"] = {"kind": "compare", "slot": None, "headline": f"{last} is a free agent",
                        "reason": "Pick your team to see where he would fit."}
        return base
    final_at = final_placement(R, None, None)
    if kind == "free_agent_starts":
        slot = _label(rl.get("slot"))
        over = rl.get("over")
        gain = _num(rl.get("gain"))
        base["call"] = {"kind": "add", "slot": slot, "headline": f"Add {last} and start him at {_strip_num(slot)}" if slot
                        else f"Add {last}",
                        "reason": (f"He projects {gain:.1f} more than {over} this week." if over and gain is not None else
                                   f"He would fill an open {_strip_num(slot)} spot." if slot else None)}
        base["gain"] = gain
    else:
        base["call"] = {"kind": "compare", "slot": None,
                        "headline": f"{last} would not start for you" if kind == "free_agent_sits" else f"{last} is a free agent",
                        "reason": None}
    rv = rival(R, None, final_at, position) if position else None      # he is not on the roster frame
    if rv is not None and proj is not None:
        other = rv["other_key"]
        ov = R.value(other)
        if ov is not None:
            base["comparison"] = {"kind": rv["kind"], "slot": rv["slot"], "me": {"gsis_id": gsis, "name": name, "proj": proj},
                                  "other": {**R.who(other), "proj": ov}, "margin": ov - proj}
            if base["call"]["reason"] is None:
                base["call"]["reason"] = (f"{R.full(other)} projects higher at {rv['slot']}." if ov > proj else
                                          f"He projects higher than {R.full(other)} at {rv['slot']}; no add was evaluated.")
            base["action"] = {"kind": "compare", "label": f"Compare with {R.short(other)}",
                              "href": cmp_href(R.row(other).get("gsis_id"), gsis)}
    return base


# ---------------------------------------------------------------------------------------------------- forecast
def forecast(proj_row: dict | None, *, sits: bool = False, locked: bool = False, season_ppg=None, season_games=None,
             scoring: str | None = None) -> dict:
    """The three numbers under the call: this week's projection and its 25th / 75th percentiles (None when the row or
    the percentile is missing — never 0), the season's points per game in this league's scoring."""
    r = proj_row or {}
    proj = 0.0 if sits else _num(r.get("proj_points"))
    return {"proj": proj, "p25": None if sits else _num(r.get("p25")), "p75": None if sits else _num(r.get("p75")),
            "pregame": bool(locked), "season_ppg": _num(season_ppg),
            "season_games": int(season_games) if _num(season_games) is not None else None, "scoring": scoring}


# ---------------------------------------------------------------------------------------------------- game
def game_block(sched_row: dict | None, week: int | None, *, has_schedule: bool, now, is_final: bool | None = None,
               opponent_name: str | None = None, started: bool | None = None) -> dict | None:
    """The identity header's kickoff line: opponent, home / away, kickoff and its words, state (pre | live | final |
    bye). ``started``: the card's own lock (the same clock), else kickoff ≤ ``now``. None when there is no week or
    no schedule."""
    if week is None:
        return None
    if not sched_row:
        if not has_schedule:
            return None
        return {"week": int(week), "opponent": None, "opponent_name": None, "home": None, "kickoff": None,
                "kickoff_words": None, "state": "bye"}
    k = sched_row.get("kickoff_at")
    kick = None if k is None or (not isinstance(k, str) and pd.isna(k)) else pd.Timestamp(k)
    if kick is not None and kick.tzinfo is None:
        kick = kick.tz_localize("UTC")
    n = pd.Timestamp(now)
    n = n.tz_localize("UTC") if n.tzinfo is None else n
    if not (started if started is not None else (kick is not None and kick <= n)):
        state = "pre"
    else:
        state = "final" if is_final else "live"
    opp = _str(sched_row.get("opponent"))
    return {"week": int(week), "opponent": opp, "opponent_name": opponent_name or opp,
            "home": bool(sched_row.get("is_home")) if sched_row.get("is_home") is not None else None,
            "kickoff": _iso(kick), "kickoff_words": kickoff_words(kick), "state": state}


POS_PLURAL = {"QB": "QBs", "RB": "RBs", "WR": "WRs", "TE": "TEs"}


def matchup_line(matchup_evidence: dict | None, position: str | None) -> dict | None:
    """'Houston allows the 19th-most fantasy points to WRs.' from the card's matchup evidence (the defense-vs-position
    history, ranked in the reference league's scoring), with its basis."""
    me = matchup_evidence or {}
    h = me.get("history") or {}
    rank = h.get("rank_most")
    if not isinstance(rank, int | float) or position not in POS_PLURAL:
        return None
    name = _str(me.get("opponent_name")) or _str(me.get("opponent")) or _str(h.get("defense"))
    if not name:
        return None
    basis = _str(h.get("scoring"))
    return {"words": f"{name} allows the {_ordinal(int(rank))}-most fantasy points to {POS_PLURAL[position]}.",
            "rank": int(rank), "of": int(h["n"]) if isinstance(h.get("n"), int | float) else None,
            "opponent": _str(me.get("opponent")), "position": position, "through_week": h.get("through_week"),
            "basis": f"{basis} (reference)" if basis else None}


# ---------------------------------------------------------------------------------------------------- evidence
ROWS_BY_POS = {"RB": ["carries", "targets", "red_zone_touches"], "WR": ["targets", "red_zone_touches", "snap_share"],
               "TE": ["targets", "red_zone_touches", "snap_share"], "QB": ["carries", "red_zone_touches", "snap_share"]}
LABELS = {"carries": "Carries", "targets": "Targets", "red_zone_touches": "Red-zone touches", "snap_share": "Snap share"}
QB_LABELS = {"carries": "Rushing attempts"}
HEADLINES = {("targets", "up"): "More chances as a receiver", ("targets", "down"): "Fewer chances as a receiver",
             ("carries", "up"): "More carries", ("carries", "down"): "Fewer carries",
             ("red_zone_touches", "up"): "More red-zone work", ("red_zone_touches", "down"): "Less red-zone work",
             ("snap_share", "up"): "On the field more", ("snap_share", "down"): "On the field less"}
QB_HEADLINES = {("carries", "up"): "Running more", ("carries", "down"): "Running less"}
CONSEQUENCE = {
    ("RB", "targets", "down"): "Fewer targets leave him more reliant on rushing yards and touchdowns.",
    ("RB", "targets", "up"): "More targets add value beyond rushing yards and touchdowns.",
    ("QB", "carries", "up"): "More runs add rushing points to his passing.",
    ("QB", "carries", "down"): "Fewer runs leave him more reliant on passing.",
    ("*", "carries", "up"): "More carries mean more chances to gain yards and score.",
    ("*", "carries", "down"): "Fewer carries mean fewer chances to gain yards and score.",
    ("*", "targets", "up"): "More targets mean more chances to catch passes.",
    ("*", "targets", "down"): "Fewer targets mean fewer chances to catch passes.",
    ("*", "red_zone_touches", "up"): "More red-zone touches mean more touchdown chances.",
    ("*", "red_zone_touches", "down"): "Fewer red-zone touches mean fewer touchdown chances.",
    ("*", "snap_share", "up"): "More time on the field means more chances.",
    ("*", "snap_share", "down"): "Less time on the field means fewer chances.",
}
LINK_WORDS = {"carries": "carries", "targets": "targets", "red_zone_touches": "red-zone touches", "snap_share": "snaps"}
PROJ_STAT = {"targets": "proj_targets", "carries": "proj_carries"}


def _compare_words(proj: float, recent: float) -> str:
    if recent <= 0:
        return "above"
    r = proj / recent
    return "well below" if r < 0.8 else "below" if r < 0.95 else "near" if r <= 1.05 else "above"


def evidence(games: pd.DataFrame | None, position: str | None, week: int | None, *, proj_row: dict | None = None,
             opponent_name: str | None = None, home: bool | None = None) -> dict | None:
    """One usage comparison and one takeaway from ``league_lab.roles.role_change`` on his games through the decision
    week (its thresholds decide the one ``flag``: the lead named metric in ``roles.LEAD`` order). None when nothing is
    supported (no position we read, too early to compare)."""
    from league_lab import roles
    if position not in ROWS_BY_POS or games is None or games.empty:
        return None
    rc = roles.role_change(games, position)
    if rc.get("status") == "too_early":
        return None
    g = games[roles._with_snap(games)].sort_values("week")
    recent = g.tail(roles.RECENT_GAMES)
    weeks_recent = [int(w) for w in recent["week"]] if "week" in recent else []
    through = weeks_recent[-1] if weeks_recent else None
    by = {m["metric"]: m for m in rc.get("metrics") or []}
    named = [m for m in rc.get("metrics") or [] if m.get("named")]
    order = roles.LEAD.get(position, list(roles.METRIC_WORDS))
    lead = sorted(named, key=lambda x: order.index(x["metric"]) if x["metric"] in order else 9)[0] if named else None
    rows = []
    for metric in ROWS_BY_POS[position]:
        m = by.get(metric)
        if m is None or _num(m.get("recent")) is None or _num(m.get("earlier")) is None:
            continue                                 # unavailable: omitted, never 0
        rows.append({"metric": metric, "label": (QB_LABELS if position == "QB" else {}).get(metric, LABELS[metric]),
                     "unit": "pct" if metric == "snap_share" else "per_game",
                     "earlier": _num(m["earlier"]), "recent": _num(m["recent"]),
                     "flag": lead is not None and metric == lead["metric"]})
    beyond = None
    if lead is not None and not any(r["flag"] for r in rows):
        # MR-1: the change is real but its metric has no row on the card (a back's snaps): sent apart, the rows unchanged
        if _num(lead.get("recent")) is not None and _num(lead.get("earlier")) is not None and lead["metric"] in LABELS:
            beyond = {"metric": lead["metric"], "label": LABELS[lead["metric"]],
                      "unit": "pct" if lead["metric"] == "snap_share" else "per_game",
                      "earlier": _num(lead["earlier"]), "recent": _num(lead["recent"]), "flag": True}
        lead = None                                  # the named change is not one of the rows we show
    if not rows:
        return None
    stale = week is not None and through is not None and through < int(week) - 2
    headline, takeaway = None, None
    if lead is not None:
        metric, d = lead["metric"], lead["direction"]
        headline = (QB_HEADLINES if position == "QB" else {}).get((metric, d)) or HEADLINES.get((metric, d))
        pv = _num((proj_row or {}).get(PROJ_STAT.get(metric, ""))) if metric in PROJ_STAT else None
        specific = CONSEQUENCE.get((position, metric, d))
        if specific is None and pv is not None and position in ("WR", "TE", "RB") and _num(lead.get("recent")) is not None:
            where = f" {'against' if home else 'at'} {opponent_name}" if opponent_name else ""
            takeaway = (f"ISAF projects {pv:.1f} {LINK_WORDS[metric]}{where}, "
                        f"{_compare_words(pv, float(lead['recent']))} his two-game average.")
        else:
            takeaway = specific or CONSEQUENCE.get(("*", metric, d))
    elif rc.get("status") == "steady":
        takeaway = "His role has held steady over his last two games."
    if stale:
        headline = None
        takeaway = f"Through Week {through}: no later games of his in the feed."
    link_metric = lead["metric"] if lead else rows[0]["metric"]
    return {"through_week": through, "games_earlier": int(rc.get("games_earlier") or 0),
            "games_recent": int(rc.get("games_recent") or 0), "weeks_recent": weeks_recent, "rows": rows,
            "beyond": beyond,
            "headline": headline, "takeaway": takeaway, "stale": bool(stale),
            "link": {"tab": "usage", "label": f"See {LINK_WORDS[link_metric]} by game"}}
