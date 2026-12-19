"""PR 3 (ISAF Mobile Navigation): dynasty draft-pick ownership — who holds each future rookie pick of a Sleeper league.

The grid is built from the league's own settings, never guessed: every season Sleeper lets a pick be traded in
(``SEASONS_AHEAD``, from the next draft not yet held) × every configured round (``settings.draft_rounds``) × every
roster as the pick's original owner. Each cell starts with its original roster and moves only on a row of Sleeper's
``/league/<id>/traded_picks`` — one row per pick that has changed hands: ``season``, ``round``, ``roster_id`` = the
original owner, ``owner_id`` = the current owner, ``previous_owner_id`` = the owner before the last move.

Honest states:

* a pick's number (``3.05``) only from a confirmed order — the season's draft object with ``slot_to_roster_id`` (or
  ``draft_order``) set; otherwise the round alone (``2027 3rd``);
* a traded row that cannot be placed (an original or current roster the league does not have, a round beyond the
  configured rounds, two rows for one pick) makes that pick ``certain: False`` with the reason, never a silent guess;
* no traded-picks read at all: every pick ``certain: False`` (``ownership_known: False``), the original owners shown
  as unconfirmed;
* no configured rounds (neither the league's ``draft_rounds`` nor a draft's ``rounds``): no grid (``rounds: None``).

Pure functions over Sleeper-shaped dicts: the API (``league_lab_api.team_picks``) and the tests feed them; the dbt
mart ``mart_league_pick_ownership`` applies the same rule to the ingested tables.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Mapping
from typing import Any

SEASONS_AHEAD = 3          # Sleeper lets a dynasty league trade picks this many drafts ahead


def ordinal(n: int) -> str:
    if 10 <= n % 100 <= 20:
        return f"{n}th"
    return f"{n}{ {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th') }"


def _int(v: Any) -> int | None:
    try:
        return int(v) if v is not None and v != "" else None
    except (TypeError, ValueError):
        return None


def is_dynasty(league: Mapping) -> bool:
    return _int((league.get("settings") or {}).get("type")) == 2


def configured_rounds(league: Mapping, drafts: Iterable[Mapping] = ()) -> tuple[int | None, str | None]:
    """(rounds, where it came from): the league's ``settings.draft_rounds``, else the newest draft's ``rounds``."""
    r = _int((league.get("settings") or {}).get("draft_rounds"))
    if r and r > 0:
        return r, "league"
    newest = sorted(drafts, key=lambda d: (_int(d.get("season")) or 0), reverse=True)
    for d in newest:
        r = _int((d.get("settings") or {}).get("rounds"))
        if r and r > 0:
            return r, "draft"
    return None, None


def first_open_season(league: Mapping, drafts: Iterable[Mapping] = ()) -> int | None:
    """The first season whose rookie draft has not been held: the league's own season while its draft is still to come
    (a draft of that season not ``complete``, or the league ``pre_draft`` / ``drafting``), else the next one."""
    season = _int(league.get("season"))
    if season is None:
        return None
    own = [d for d in drafts if _int(d.get("season")) == season]
    if any(str(d.get("status") or "") != "complete" for d in own):
        return season
    if not own and str(league.get("status") or "") in ("pre_draft", "drafting"):
        return season
    return season + 1


def _slot_order(draft: Mapping, owner_of_user: Mapping[str, int]) -> dict[int, int]:
    """roster_id -> slot, from a confirmed order only (``slot_to_roster_id``, else ``draft_order`` user -> slot)."""
    out: dict[int, int] = {}
    s2r = draft.get("slot_to_roster_id")
    if isinstance(s2r, Mapping):
        for slot, rid in s2r.items():
            s, r = _int(slot), _int(rid)
            if s and r:
                out[r] = s
    if out:
        return out
    order = draft.get("draft_order")
    if isinstance(order, Mapping):
        for uid, slot in order.items():
            r, s = owner_of_user.get(str(uid)), _int(slot)
            if r and s:
                out[r] = s
    return out


def _pick_in_round(draft: Mapping, rnd: int, slot: int, teams: int) -> int | None:
    """The pick's place in its round: a linear draft keeps the slot; a snake draft reverses the even rounds; any other
    order (a third-round reversal, an auction) has no number we can state."""
    kind = str(draft.get("type") or "")
    rev = _int((draft.get("settings") or {}).get("reversal_round")) or 0
    if kind == "linear":
        return slot
    if kind == "snake" and rev == 0:
        return slot if rnd % 2 == 1 else teams + 1 - slot
    return None


def build(league: Mapping, rosters: list[Mapping], names: Mapping[int, Mapping], traded: list[Mapping] | None,
          drafts: list[Mapping] | None = None, *, seasons_ahead: int = SEASONS_AHEAD) -> dict:
    """Every pick of the open seasons with its original and current owner.

    ``names``: roster_id -> {team_name, manager_name} (anyleague.team_names). ``traded``: Sleeper's traded_picks
    rows, or None when they could not be read (ownership unconfirmed). Returns ``{seasons, rounds, rounds_from,
    ownership_known, picks: [...], issues: [...]}``; each pick: season, round, round_label, original_roster_id,
    owner_roster_id, previous_owner_roster_id, traded, slot, pick_in_round, pick_label, order_confirmed, certain,
    uncertain_reason, and the three teams' names.
    """
    drafts = list(drafts or [])
    rounds, rounds_from = configured_rounds(league, drafts)
    first = first_open_season(league, drafts)
    roster_ids = sorted(int(r["roster_id"]) for r in rosters if _int(r.get("roster_id")) is not None)
    known = set(roster_ids)
    owner_of_user = {str(r.get("owner_id")): int(r["roster_id"]) for r in rosters if r.get("owner_id")}
    teams = _int((league.get("settings") or {}).get("num_teams")) or _int(league.get("total_rosters")) or len(roster_ids)
    issues: list[str] = []
    if rounds is None or first is None:
        return {"seasons": [], "rounds": None, "rounds_from": None, "ownership_known": traded is not None,
                "picks": [], "issues": ["The league's settings do not say how many rounds its rookie draft has."]}
    seasons = list(range(first, first + seasons_ahead))
    rows = [t for t in (traded or []) if (_int(t.get("season")) or 0) >= first]
    for t in rows:                                  # a season Sleeper tracks past our window is shown, not dropped
        s = _int(t.get("season"))
        if s is not None and s not in seasons:
            seasons.append(s)
    seasons.sort()

    # the grid: every season × round × original roster, its own owner until a traded row moves it
    cell: dict[tuple[int, int, int], dict] = {}
    for s in seasons:
        for rnd in range(1, rounds + 1):
            for rid in roster_ids:
                cell[(s, rnd, rid)] = {"season": s, "round": rnd, "original_roster_id": rid, "owner_roster_id": rid,
                                       "previous_owner_roster_id": None, "traded": False, "certain": traded is not None,
                                       "uncertain_reason": None if traded is not None else "unread"}
    seen: dict[tuple[int, int, int], int] = defaultdict(int)
    for t in rows:
        s, rnd, orig, own, prev = (_int(t.get("season")), _int(t.get("round")), _int(t.get("roster_id")),
                                   _int(t.get("owner_id")), _int(t.get("previous_owner_id")))
        if s is None or rnd is None or orig is None:
            issues.append("A traded-pick row from Sleeper has no season, round or original team.")
            continue
        key = (s, rnd, orig)
        seen[key] += 1
        c = cell.get(key)
        if c is None:                                # a round past the configured ones, or a roster the league lacks
            c = cell[key] = {"season": s, "round": rnd, "original_roster_id": orig, "owner_roster_id": own,
                             "previous_owner_roster_id": prev, "traded": own != orig, "certain": False,
                             "uncertain_reason": "outside_settings"}
            issues.append(f"{s} round {rnd} of roster {orig} is in Sleeper's traded picks but not in the league's "
                          f"settings ({rounds} rounds, rosters {roster_ids[0] if roster_ids else '?'}–"
                          f"{roster_ids[-1] if roster_ids else '?'}).")
            continue
        c.update(owner_roster_id=own, previous_owner_roster_id=prev, traded=own is not None and own != orig)
        if own is None or own not in known:
            c.update(certain=False, uncertain_reason="unknown_owner")
            issues.append(f"{s} round {rnd} of roster {orig}: Sleeper names an owner the league does not have.")
    for key, n in seen.items():
        if n > 1 and key in cell:
            cell[key].update(certain=False, uncertain_reason="conflict")
            issues.append(f"{key[0]} round {key[1]} of roster {key[2]} has {n} traded-pick rows in Sleeper.")

    # a confirmed order: the season's own draft object with its slots set
    order_by_season: dict[int, tuple[Mapping, dict[int, int]]] = {}
    for d in drafts:
        s = _int(d.get("season"))
        if s is None or s not in seasons:
            continue
        o = _slot_order(d, owner_of_user)
        if o:
            order_by_season[s] = (d, o)

    def name(rid: int | None, key: str = "team_name") -> str | None:
        if rid is None:
            return None
        return (names.get(rid) or {}).get(key) or (f"Roster {rid}" if key == "team_name" else None)

    picks = []
    for (s, rnd, orig), c in sorted(cell.items()):
        slot = pick_in_round = None
        if s in order_by_season:
            d, o = order_by_season[s]
            slot = o.get(orig)
            if slot is not None:
                pick_in_round = _pick_in_round(d, rnd, slot, teams)
        label = f"{s} {rnd}.{pick_in_round:02d}" if pick_in_round else f"{s} {ordinal(rnd)}"
        picks.append({**c, "round_label": ordinal(rnd), "slot": slot, "pick_in_round": pick_in_round,
                      "pick_label": label, "order_confirmed": pick_in_round is not None,
                      "original_team": name(orig), "owner_team": name(c["owner_roster_id"]),
                      "previous_owner_team": name(c["previous_owner_roster_id"])})
    return {"seasons": seasons, "rounds": rounds, "rounds_from": rounds_from, "ownership_known": traded is not None,
            "picks": picks, "issues": issues}


def for_team(grid: Mapping, team: int) -> dict:
    """The team's view of the grid: the picks it holds (its own and acquired, each with its origin), the picks it
    traded away (with who holds them), and per season the counts — so a swap of one 3rd for another still shows."""
    team = int(team)
    owned = [p for p in grid["picks"] if p["owner_roster_id"] == team]
    away = [p for p in grid["picks"] if p["original_roster_id"] == team and p["owner_roster_id"] != team]
    owned_rows = [dict(p, origin="own" if p["original_roster_id"] == team else "acquired") for p in owned]
    away_rows = [dict(p, origin="traded_away") for p in away]
    by_season = []
    for s in grid["seasons"]:
        o = [p for p in owned_rows if p["season"] == s]
        a = [p for p in away_rows if p["season"] == s]
        by_season.append({"season": s, "owned": len(o), "own": sum(1 for p in o if p["origin"] == "own"),
                          "acquired": sum(1 for p in o if p["origin"] == "acquired"), "traded_away": len(a),
                          "default": grid["rounds"] or 0, "net": len(o) - (grid["rounds"] or 0)})
    return {"owned": owned_rows, "traded_away": away_rows, "by_season": by_season}
