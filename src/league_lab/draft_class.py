"""One classification of a league chain's drafts, shared by every screen that reads them (draft intelligence, the
recap's rookie-draft grades, the pick inventory): ``startup | rookie | redraft | auction | unclassified``, each with
the evidence it rests on and one sentence of reason (docs/DYNASTY.md § "Draft classification"; registry row dc1.0).

Pure functions over Sleeper's shapes — the records ``draft_intel.fetch_chain`` returns (league, rosters, drafts and
every draft's picks, one record per league-season). Nothing is fetched here and nothing is guessed: a draft whose
evidence does not settle what it was is ``unclassified``, and a caller leaves it out and says so.

**A draft is never called a rookie draft because it is short.** The evidence, strongest first (the first that
settles it gives the kind; ``basis`` names it):

1. ``draft_type`` — Sleeper's draft ``type`` is ``auction``: an auction.
2. ``league_type`` — the league's ``settings.type`` is 0 (or missing): a redraft league redrafts everyone.
3. ``setting`` — the draft's ``settings.player_type`` when Sleeper sends one: 1 = rookies only, 2 = veterans only
   (0 = everyone, which settles nothing). ASSUMED from Sleeper's draft-room options; the recorded fixtures carry no
   such key, so this rule has never been seen to fire on a real payload.
4. ``picks`` — the picks themselves: the share of picks whose player was a rookie in the draft's season.
   A pick's player is a rookie when ``rookie_season_of(player_id)`` (a caller's lookup of the NFL draft year, by id —
   never a name) equals the draft's season; without a lookup answer, from the pick's ``metadata.years_exp``.
   ``years_exp`` is read both ways, because it is not established whether Sleeper freezes it at the pick or serves
   today's number: "at_draft" (a rookie reads 0) and "today" (a rookie of season S reads newest season − S); the
   reading that more picks fit is used and named in the evidence. ``ROOKIE_SHARE`` (80%) or more rookies: a rookie
   draft. ``VETERAN_SHARE`` (50%) or fewer: a draft of veterans — the startup in a dynasty league, a redraft in a
   keeper league. Between the two: unclassified (a mixed draft). The picks are evidence only when at least
   ``MIN_KNOWN_SHARE`` (25%) of them, and ``MIN_KNOWN`` (4) or all of a smaller draft, can be read.
5. ``name`` — the draft's own ``metadata.name`` says "rookie" or "startup" (what the commissioner called it; a
   draft that merely carries the league's name says nothing).
6. ``structure`` — where the draft sits in the league's life: the only draft of a dynasty league's first season
   filled empty rosters (a startup); a draft of a later season of a dynasty league drafts whoever is on no roster
   (the rookie draft) unless it is long enough to refill the starting lineup, which contradicts that and is left
   unclassified; in a first season with several drafts, the one long enough to fill the starting lineup is the
   startup and the others stay unclassified. A keeper league's draft that fills the lineup is a redraft.

"First season" is the oldest record of the chain whose league has no ``previous_league_id`` — a chain cut off at the
fetch limit has no first season here, and none is assumed.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from typing import Any

KINDS = ("startup", "rookie", "redraft", "auction", "unclassified")
LEAGUE_TYPES = {0: "redraft", 1: "keeper", 2: "dynasty"}
ROOKIE_SHARE = 0.80            # this share of readable picks are rookies of the season: a rookie draft
VETERAN_SHARE = 0.50           # this share or less: a draft of veterans
MIN_KNOWN_SHARE = 0.25         # the picks are evidence only when this share of them can be read …
MIN_KNOWN = 4                  # … and at least this many (or all of a smaller draft)
PLAYER_TYPE_ROOKIES, PLAYER_TYPE_VETERANS = 1, 2
NOT_STARTER_SLOTS = frozenset({"BN", "IR", "TAXI", "RESERVE"})
KIND_WORDS = {"startup": "startup draft", "rookie": "rookie draft", "redraft": "draft", "auction": "auction",
              "unclassified": "unclassified draft"}


def _int(v: Any) -> int | None:
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def league_type(league: Mapping) -> str:
    """redraft | keeper | dynasty from the league's ``settings.type`` (missing: redraft)."""
    return LEAGUE_TYPES.get(_int((league.get("settings") or {}).get("type")) or 0, "redraft")


def starter_slots(league: Mapping) -> int | None:
    """How many starting slots the league's lineup has (``roster_positions`` without bench / reserve / taxi); None when
    the league carries no slots."""
    slots = league.get("roster_positions")
    if not slots:
        return None
    return sum(1 for s in slots if str(s).upper() not in NOT_STARTER_SLOTS)


def pick_evidence(picks: Iterable[Mapping], season: int, newest_season: int,
                  rookie_season_of: Callable[[str], int | None] | None = None) -> dict:
    """What the picks say: ``{picks, known, rookies, rookie_share, reading, by_lookup, by_years_exp, sufficient}``.
    ``rookie_share`` is None when no pick can be read. Keeper slots are not picks and are left out."""
    drafted = [p for p in picks if isinstance(p, Mapping) and not p.get("is_keeper")]
    looked: list[bool] = []
    exps: list[int] = []
    for p in drafted:
        pid = str(p.get("player_id") or "")
        yr = rookie_season_of(pid) if (rookie_season_of is not None and pid) else None
        if yr is not None:
            looked.append(int(yr) == int(season))
            continue
        ye = _int((p.get("metadata") or {}).get("years_exp"))
        if ye is not None and ye >= 0:
            exps.append(ye)
    gap = max(0, int(newest_season) - int(season))
    at_draft = sum(1 for e in exps if e == 0)
    today = sum(1 for e in exps if e == gap)
    reading = None
    if exps:
        reading = "today" if today > at_draft else "at_draft"
    rookies = sum(looked) + (max(at_draft, today) if exps else 0)
    known = len(looked) + len(exps)
    need = min(MIN_KNOWN, len(drafted)) if drafted else MIN_KNOWN
    sufficient = bool(drafted) and known >= need and known >= MIN_KNOWN_SHARE * len(drafted)
    return {"picks": len(drafted), "known": known, "rookies": rookies,
            "rookie_share": (rookies / known) if known else None, "reading": reading,
            "by_lookup": len(looked), "by_years_exp": len(exps), "sufficient": sufficient}


def _name_says(league: Mapping, draft: Mapping) -> str | None:
    name = str((draft.get("metadata") or {}).get("name") or "").strip().lower()
    if not name or name == str(league.get("name") or "").strip().lower():
        return None                               # the league's own name on the draft says nothing about the draft
    if "rookie" in name:
        return "rookie"
    if "startup" in name or "start-up" in name or "start up" in name:
        return "startup"
    return None


def classify_draft(league: Mapping, draft: Mapping, picks: Iterable[Mapping], *, first_season: bool,
                   drafts_in_season: int, newest_season: int,
                   rookie_season_of: Callable[[str], int | None] | None = None) -> dict:
    """One draft's classification: ``{draft_id, season, kind, basis, reason, evidence}`` (the module docstring's
    order). ``first_season``: this league-season is the league's first (no ``previous_league_id``)."""
    picks = [p for p in picks if isinstance(p, Mapping)]
    season = _int(league.get("season")) or _int(draft.get("season")) or 0
    ltype = league_type(league)
    settings = draft.get("settings") or {}
    rounds = _int(settings.get("rounds")) or max((_int(p.get("round")) or 0 for p in picks), default=0) or None
    slots = starter_slots(league)
    fills = (rounds >= slots) if (rounds is not None and slots) else None
    ptype = _int(settings.get("player_type"))
    pe = pick_evidence(picks, season, newest_season, rookie_season_of)
    name = _name_says(league, draft)
    ev = {"league_type": ltype, "season": season, "first_season": bool(first_season),
          "drafts_in_season": int(drafts_in_season), "draft_type": draft.get("type"), "status": draft.get("status"),
          "start_time": draft.get("start_time"), "rounds": rounds, "teams": _int(settings.get("teams")),
          "player_type": ptype, "name_says": name, "starter_slots": slots, "fills_lineup": fills,
          "picks": pe["picks"], "picks_known": pe["known"], "rookies": pe["rookies"],
          "rookie_share": round(pe["rookie_share"], 4) if pe["rookie_share"] is not None else None,
          "years_exp_reading": pe["reading"], "picks_by_lookup": pe["by_lookup"],
          "picks_by_years_exp": pe["by_years_exp"], "picks_sufficient": pe["sufficient"]}

    def out(kind: str, basis: str, reason: str) -> dict:
        return {"draft_id": str(draft.get("draft_id") or ""), "season": season, "kind": kind, "basis": basis,
                "reason": reason, "evidence": ev}

    veteran_kind = "startup" if ltype == "dynasty" else "redraft"
    if str(draft.get("type") or "").lower() == "auction":
        return out("auction", "draft_type", "Sleeper lists this draft as an auction.")
    if ltype == "redraft":
        return out("redraft", "league_type", "A redraft league: every draft is a full redraft.")
    if ptype == PLAYER_TYPE_ROOKIES:
        return out("rookie", "setting", "The draft was set to rookies only.")
    if ptype == PLAYER_TYPE_VETERANS:
        return out(veteran_kind, "setting", "The draft was set to veterans only.")
    if pe["sufficient"]:
        share, known, rk = pe["rookie_share"], pe["known"], pe["rookies"]
        counts = f"{rk} of the {known} picks that can be read were rookies of {season}"
        if share >= ROOKIE_SHARE:
            return out("rookie", "picks", f"{counts}.")
        if share <= VETERAN_SHARE:
            return out(veteran_kind, "picks", f"{counts}: a draft of veterans.")
        return out("unclassified", "picks", f"{counts}: neither a rookie draft nor a draft of veterans.")
    if name is not None:
        return out(name if ltype == "dynasty" or name == "rookie" else "redraft", "name",
                   f"The draft is named a {name} draft on Sleeper; its picks carry no experience data.")
    no_picks = "its picks carry no experience data" if pe["picks"] else "it has no picks yet"
    if ltype == "keeper":
        if fills or (fills is None and drafts_in_season == 1):
            return out("redraft", "structure", f"A keeper league's yearly draft; {no_picks}.")
        return out("unclassified", "none", f"A keeper league's draft too short to fill a lineup, and {no_picks}.")
    if first_season:
        if drafts_in_season == 1:
            return out("startup", "structure", f"The only draft of the league's first season; {no_picks}.")
        if fills:
            return out("startup", "structure",
                       f"A first-season draft long enough to fill the starting lineup ({rounds} rounds, {slots} starters); {no_picks}.")
        return out("unclassified", "none",
                   f"One of {drafts_in_season} drafts in the league's first season, and {no_picks}: "
                   "its length alone does not say whether it was a rookie draft.")
    if fills:
        return out("unclassified", "none",
                   f"A later-season draft long enough to refill the starting lineup ({rounds} rounds, {slots} starters), and {no_picks}.")
    return out("rookie", "structure",
               f"A draft in a later season of a dynasty league, whose rosters carry over; {no_picks}.")


def classify_chain(seasons: Iterable[Mapping], *,
                   rookie_season_of: Callable[[str], int | None] | None = None) -> dict[str, dict]:
    """Every draft of the chain, by draft id → ``classify_draft``'s answer. ``seasons``: ``fetch_chain``'s records
    (any order). ``rookie_season_of``: an optional player id → NFL draft year lookup (None for a player it does not
    know), used before a pick's ``years_exp``."""
    recs = [s for s in seasons if isinstance(s, Mapping) and isinstance(s.get("league"), Mapping)]
    if not recs:
        return {}
    by_season = sorted(recs, key=lambda s: _int(s["league"].get("season")) or 0)
    newest = _int(by_season[-1]["league"].get("season")) or 0
    oldest = by_season[0]
    out: dict[str, dict] = {}
    for rec in by_season:
        lg = rec["league"]
        drafts = [d for d in rec.get("drafts") or [] if isinstance(d, Mapping)]
        first = rec is oldest and not lg.get("previous_league_id")
        for d in drafts:
            did = str(d.get("draft_id") or "")
            picks = (rec.get("picks") or {}).get(did, []) or []
            out[did] = classify_draft(lg, d, picks, first_season=first, drafts_in_season=len(drafts),
                                      newest_season=newest, rookie_season_of=rookie_season_of)
    return out


def kinds(seasons: Iterable[Mapping], *, rookie_season_of: Callable[[str], int | None] | None = None) -> dict[str, str]:
    """Draft id → kind (``classify_chain`` without the evidence)."""
    return {did: c["kind"] for did, c in classify_chain(seasons, rookie_season_of=rookie_season_of).items()}


def rookie_draft_ids(seasons: Iterable[Mapping], *,
                     rookie_season_of: Callable[[str], int | None] | None = None) -> list[str]:
    """The chain's rookie drafts, oldest first — the one list every screen counts."""
    cl = classify_chain(seasons, rookie_season_of=rookie_season_of)
    return [did for did, c in sorted(cl.items(), key=lambda x: (x[1]["season"], x[0])) if c["kind"] == "rookie"]
