"""DY-1 (Iteration 39) — draft intelligence: a league's draft history across its seasons and what each manager tends
to do (docs/DYNASTY.md § "Draft intelligence"; the registry rows di1.0).

Pure functions over Sleeper's shapes: ``build(seasons, ...)`` takes one record per league-season of the chain (the
league object, its users, its rosters, its drafts and every draft's picks — ``fetch_chain`` reads them through the
client) and returns the screen's answer. Nothing here prices a player or reads the database: a draft is judged by
what was picked when, and the numbers are counts.

The rules (each a plain count, so a manager can check them on Sleeper):

* **Early rounds** are rounds 1–``EARLY`` (5) of each draft, or every round of a draft shorter than that. A manager's
  position mix is the count of his early picks by position over every season he drafted; the league's mix is the
  same count over everyone. A keeper slot (``is_keeper``) is a roster decision, not a pick: it is left out of every
  count and said so in ``kept``.
* **First QB / first TE** is the round of his first pick at the position in each draft (null when he never took one).
* **The lead of a profile is an observed action with its sample** (``headline``), never a personality label: the
  first rule that fits, in this order — a QB by round 3 in most of his drafts · a TE by round 4 · RB / WR with more
  than 60% of his early picks (4 of 5, 7 of 10, 10 of 15) · no QB before round 9 in any draft · no TE before round 9 ·
  RB or WR with 90% or more of his early picks · else the position he took most early ("WR with 6 of 15 picks in
  rounds 1–5": ``mix``). "Most of his drafts" = more than half of the drafts he took part in. Each headline carries
  the league's rate **for the same action** (over every manager-draft, or the same share of the league's early
  picks) and the picks behind it (player, overall pick, round, board slot, year, and the next players taken at the
  position in that draft — the ones still on the board). Fewer than ``MIN_DRAFTS`` (2) drafts: "Limited history" —
  the counts are shown, no tendency is claimed.
* **Repeat picks**: a player the same manager drafted in two or more seasons.
* **Returning managers**: the owners of the newest season's rosters who drafted in every season shown.

A manager is his Sleeper user id across seasons (``picked_by``; a pick with none is the roster's owner that season),
never a team name — names change, ids do not. A franchise is the roster id, which Sleeper keeps across seasons and
owners. Scouting defaults to the manager (``managers``); records to the franchise (``franchises``: every manager who
held the roster is named with his seasons). A predecessor's picks are never counted for the current manager. Tenure
is in seasons: Sleeper serves who owns a roster, not the date he took it over.

Two drafts counted in one season (a startup and a rookie draft, say) are two drafts: everything is keyed by draft
(``firsts_by_draft``), never by season.

**Rookie drafts** (DY-4). A dynasty or keeper league's yearly draft after the startup is a rookie draft (``kind``).
When the chain has one, the tendencies are read from the rookie drafts only (``basis = "rookie"``): the startup
draft is listed but not counted, because its 20-odd rounds would drown three or four rookie rounds. In a rookie
draft "early" is the first half of the rounds (rounds 1–2 of 4, 1–3 of 5, round 1 of 1), and there are no
by-round-3 or never-before-round-9 rules — a rookie quarterback in round 1 of a superflex league is the norm, not
a tell. The first round is counted **by opportunity** (``opportunity``): the rookie drafts held while he was in the
league, the years he made a first-round pick, the firsts he used, the years he had none, and the seasons whose data
is missing — a manager with no first did not pass on a first-round QB. "QB selected with X of Y firsts, in X of Y
years with a first"; the QB / TE rule reads the years with a first only. ``pick_moves`` lists the picks that changed
hands before they were used, as the drafts' own rows show it (verified only when the draft's order names the
original team). A chain with no completed rookie draft yet (a first-year dynasty) reads the startup as any draft.

**What a draft was** is ``draft_class.classify_chain``'s answer — the one classification the recap's rookie-draft
grades read too, so both screens count the same rookie drafts. A draft it cannot classify is listed with the reason
and counted nowhere.
"""

from __future__ import annotations

import statistics
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Mapping
from typing import Any

from . import draft_class as DC
from . import pick_inventory as PI

EARLY = 5                      # rounds 1–5 are "early" (the mock's R1–5)
POSITIONS = ("RB", "WR", "QB", "TE")
OTHER = "other"                # K, DEF, IDP, unknown
MAX_SEASONS = 6                # how far back the chain is walked
EARLY_QB_ROUND, EARLY_TE_ROUND, LATE_ROUND = 3, 4, 9
OPEN_STATUSES = ("pre_draft", "drafting", "paused")   # a draft not held yet: listed, never counted
ORIENTED_SHARE, DEPTH_SHARE = 0.60, 0.90

MIN_DRAFTS = 2                 # fewer drafts than this is "Limited history": the counts are shown, no tendency claimed
# the rules' keys (the label is the observed action with its sample: ``headline``); "mix" = no rule fits, "limited" =
# fewer than MIN_DRAFTS drafts
ARCHETYPE_KEYS = ("early_qb", "early_te", "rb", "wr", "late_qb", "late_te", "depth", "mix", "limited")
ROOKIE_ARCHETYPE_KEYS = ("early_qb", "early_te", "rb", "wr", "depth", "mix", "limited")
LEAGUE_TYPES = DC.LEAGUE_TYPES
BASIS_WORDS = {"all": "every draft shown", "rookie": "the rookie drafts only (the startup draft is listed, not counted)"}
EXCLUDED_WORDS = {"startup": "a startup draft: listed, not counted beside the rookie drafts",
                  "redraft": "a full draft of veterans: listed, not counted beside the rookie drafts",
                  "auction": "an auction: listed, not counted beside the rookie drafts",
                  "unclassified": "unclassified: the evidence does not say what kind of draft this was"}


def rookie_early(rounds: int) -> int:
    """The early rounds of a rookie draft: the first half (rounds 1–2 of 4, 1–3 of 5, 1 of 1)."""
    return max(1, (rounds + 1) // 2) if rounds else 1


# ------------------------------------------------------------------------------------------------ reading Sleeper
def fetch_chain(client: Any, league_id: str, *, max_seasons: int = MAX_SEASONS) -> list[dict]:
    """The league and its previous seasons (``previous_league_id``), newest first, each with its users, rosters, drafts
    and picks — through ``client`` (``anyleague.sleeper()``: a Router or a Sleeper; fixture mode in tests). A previous
    season Sleeper no longer serves ends the chain quietly (the seasons before it are not shown)."""
    out: list[dict] = []
    lid: str | None = str(league_id)
    seen: set[str] = set()
    while lid and lid not in seen and len(out) < max_seasons:
        seen.add(lid)
        if out:                                    # the newest league is the caller's: a missing one is their 404
            try:
                league = client.league(lid)
            except LookupError:
                break
        else:
            league = client.league(lid)
        drafts = [d for d in client.drafts(lid) if isinstance(d, dict)]
        picks = {str(d["draft_id"]): client.draft_picks(str(d["draft_id"])) for d in drafts if d.get("draft_id")}
        out.append({"league": league, "users": client.users(lid), "rosters": client.rosters(lid), "drafts": drafts,
                    "picks": picks})
        prev = league.get("previous_league_id")
        lid = str(prev) if prev else None
    return out


# ------------------------------------------------------------------------------------------------ small helpers
def _int(v: Any) -> int | None:
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def _position(pick: Mapping) -> str:
    md = pick.get("metadata") or {}
    pos = str(md.get("position") or "").upper()
    return pos if pos in POSITIONS else OTHER


def _player_name(pick: Mapping) -> str:
    md = pick.get("metadata") or {}
    name = " ".join(str(md.get(k) or "").strip() for k in ("first_name", "last_name")).strip()
    return name or str(pick.get("player_id") or "?")


def _owner_by_roster(rosters: Iterable[Mapping]) -> dict[int, str]:
    return {int(r["roster_id"]): str(r.get("owner_id") or "") for r in rosters if r.get("roster_id") is not None}


def _names(users: Iterable[Mapping]) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for u in users:
        uid = str(u.get("user_id") or "")
        if not uid:
            continue
        team = ((u.get("metadata") or {}).get("team_name") or "").strip() or None
        out[uid] = {"display_name": (u.get("display_name") or "").strip() or team or f"Manager {uid[-4:]}",
                    "team_name": team or (u.get("display_name") or "").strip() or f"Manager {uid[-4:]}"}
    return out


def _median_round(rounds: list[int | None]) -> float | None:
    vals = [r for r in rounds if r is not None]
    return float(statistics.median(vals)) if vals else None


def archetype(early: Mapping[str, int], first_qb: list[int | None], first_te: list[int | None], n_drafts: int) -> str:
    """The label's key from the counts (the module docstring's order)."""
    def most(rounds: list[int | None], by: int) -> bool:
        hits = sum(1 for r in rounds if r is not None and r <= by)
        return n_drafts > 0 and hits * 2 > n_drafts
    def never_before(rounds: list[int | None], r0: int) -> bool:
        taken = [r for r in rounds if r is not None]
        return n_drafts > 0 and all(r >= r0 for r in taken)
    n = sum(early.values())
    if most(first_qb, EARLY_QB_ROUND):
        return "early_qb"
    if most(first_te, EARLY_TE_ROUND):
        return "early_te"
    if n and early.get("RB", 0) / n > ORIENTED_SHARE:
        return "rb"
    if n and early.get("WR", 0) / n > ORIENTED_SHARE:
        return "wr"
    if never_before(first_qb, LATE_ROUND):
        return "late_qb"
    if never_before(first_te, LATE_ROUND):
        return "late_te"
    if n and (early.get("RB", 0) + early.get("WR", 0)) / n >= DEPTH_SHARE:
        return "depth"
    return "flexible"


def rookie_archetype(early: Mapping[str, int], first_qb: list[int | None], first_te: list[int | None], n_drafts: int) -> str:
    """DY-4: the rookie-draft label's key — first-round QB / TE in most drafts, then the mix; no late rules."""
    def most_r1(rounds: list[int | None]) -> bool:
        return n_drafts > 0 and sum(1 for r in rounds if r == 1) * 2 > n_drafts
    n = sum(early.values())
    if most_r1(first_qb):
        return "early_qb"
    if most_r1(first_te):
        return "early_te"
    if n and early.get("RB", 0) / n > ORIENTED_SHARE:
        return "rb"
    if n and early.get("WR", 0) / n > ORIENTED_SHARE:
        return "wr"
    if n and (early.get("RB", 0) + early.get("WR", 0)) / n >= DEPTH_SHARE:
        return "depth"
    return "flexible"


def _opener(openers: list[tuple[str, ...]]) -> str | None:
    """"RB-RB" when the same two-position start happened in more than half of his drafts, else None."""
    if not openers:
        return None
    (pat, n), = Counter(openers).most_common(1)
    return "-".join(pat) if n * 2 > len(openers) and len(pat) == 2 else None


def _timing_words(label: str, rounds: list[int | None], n_drafts: int) -> str:
    taken = sorted({r for r in rounds if r is not None})
    if not taken:
        return f"Never drafts a {label}."
    never = n_drafts - sum(1 for r in rounds if r is not None)
    if len(taken) == 1:
        s = f"{label} in R{taken[0]} every year." if n_drafts > 1 and never == 0 else f"{label} in R{taken[0]}."
    elif max(taken) - min(taken) <= 2:
        s = f"{label} in R{min(taken)}–{max(taken)} every year." if never == 0 else f"{label} in R{min(taken)}–{max(taken)}."
    else:
        s = f"{label} timing varies (R{', R'.join(str(r) for r in taken)})."
    if never and taken:
        s += f" Skipped the {label} in {never} draft{'s' if never > 1 else ''}."
    return s


def tendency_words(early: Mapping[str, int], opener: str | None, first_qb: list[int | None], first_te: list[int | None],
                   n_drafts: int, key: str) -> str:
    """One sentence a manager can check: the opener, where his early picks go, his QB and TE timing."""
    n = sum(early.values())
    parts: list[str] = []
    if opener:
        parts.append(f"Opens {opener}.")
    if n:
        top = max((*POSITIONS, OTHER), key=lambda p: early.get(p, 0))      # a tie: RB before WR before QB before TE
        cnt = early.get(top, 0)
        if top != OTHER:
            parts.append(f"{cnt} of {n} early picks are {top}s." if cnt < n else f"Every early pick is a {top}.")
    if key in ("early_qb", "late_qb") or key == "flexible":
        parts.append(_timing_words("QB", first_qb, n_drafts))
    if key in ("early_te", "late_te") or key == "flexible":
        parts.append(_timing_words("TE", first_te, n_drafts))
    if key in ("rb", "wr", "depth"):
        q = _median_round(first_qb)
        parts.append(f"First QB around R{q:.0f}." if q is not None else "No QB drafted.")
    return " ".join(parts)


def rookie_tendency_words(early: Mapping[str, int], first_qb: list[int | None], first_te: list[int | None],
                          n_drafts: int, key: str) -> str:
    """DY-4: the rookie-draft sentence — where his early rookie picks go, and his first-round QB / TE habit."""
    n = sum(early.values())
    parts: list[str] = []
    if n:
        top = max((*POSITIONS, OTHER), key=lambda p: early.get(p, 0))
        cnt = early.get(top, 0)
        if top != OTHER:
            parts.append(f"{cnt} of {n} early rookie picks are {top}s." if cnt < n else f"Every early rookie pick is a {top}.")
    for label, rounds in (("QB", first_qb), ("TE", first_te)):
        r1 = sum(1 for r in rounds if r == 1)
        taken = sum(1 for r in rounds if r is not None)
        if key == ("early_qb" if label == "QB" else "early_te"):
            parts.append(f"A rookie {label} in R1 in {r1} of {n_drafts} drafts.")
        elif key == "flexible" and taken:
            parts.append(f"Rookie {label} in R1 in {r1} of {n_drafts} drafts." if r1 else f"Never a rookie {label} in R1.")
    if not parts:
        parts.append("No rookie picks read.")
    return " ".join(parts)


# ------------------------------------------------------------------------------------------------ the picks, once
def rounds_words(n: int, *, cap: bool = False) -> str:
    """"round 1" for one round, "rounds 1–N" for more (never "rounds 1–1")."""
    s = "round 1" if int(n) <= 1 else f"rounds 1–{int(n)}"
    return s.capitalize() if cap else s


def events(seasons: list[dict], *, rookie_season_of: Callable[[str], int | None] | None = None) -> dict:
    """Every draft of the chain and every pick as one flat row — what ``build``, the "between my picks" view and the
    manager comparison all count from (``manager_scout``), so they cannot disagree on which draft or pick counts.

    ``{basis, drafts, rows, kept, total_picks, tenure, roster_users, missing, names}`` — a row: ``{season, draft_id, kind,
    counted, early, round, pick_no, draft_slot, roster_id, user_id, position, player_id, player_name,
    original_roster_id, original_status}``. ``user_id`` is ``picked_by`` (else the roster's owner that season):
    the manager who made the pick. ``original_roster_id`` is the roster whose pick it was (``pick_inventory.exercised``:
    ``confirmed`` from the draft's order, ``inferred``, or ``unresolved`` → None).
    ``tenure``: user id → the seasons he held a roster, with the roster (from each season's rosters: who owns it when
    Sleeper is read — a change of owner inside a season is not visible, and no dates are served).
    ``missing``: the chain's seasons with no readable draft, or a draft that could not be classified."""
    ordered = sorted(seasons, key=lambda s: _int(s["league"].get("season")) or 0)              # oldest first
    classes = DC.classify_chain(ordered, rookie_season_of=rookie_season_of)
    kinds = {did: c["kind"] for did, c in classes.items()}
    open_ids = {str(d.get("draft_id") or "") for rec in ordered for d in rec.get("drafts") or []
                if isinstance(d, dict) and str(d.get("status") or "") in OPEN_STATUSES}
    basis = "rookie" if any(k == "rookie" and did not in open_ids for did, k in kinds.items()) else "all"
    rows: list[dict] = []
    drafts_out: list[dict] = []
    tenure: dict[str, list[dict]] = defaultdict(list)
    roster_users: dict[int, list[dict]] = defaultdict(list)
    missing: list[dict] = []
    all_names: dict[str, dict] = {}
    kept = total = 0
    for rec in ordered:
        lg = rec["league"]
        season = _int(lg.get("season")) or 0
        owner = _owner_by_roster(rec.get("rosters") or [])
        snames = _names(rec.get("users") or [])
        all_names.update(snames)                                    # the newest season's name wins
        for rid, uid in sorted(owner.items()):
            if uid:
                tenure[uid].append({"season": season, "roster_id": rid, "team_name": snames.get(uid, {}).get("team_name")})
                roster_users[rid].append({"season": season, "user_id": uid,
                                          "display_name": snames.get(uid, {}).get("display_name")})
        drafts = [d for d in rec.get("drafts") or [] if isinstance(d, dict)]
        origin = {(x["draft_id"], x["pick_no"]): x for x in PI.exercised(drafts, rec.get("picks") or {}, rec.get("rosters") or [])}
        readable = False
        for d in drafts:
            did = str(d.get("draft_id") or "")
            kind = kinds[did]
            is_open = str(d.get("status") or "") in OPEN_STATUSES       # not held yet: listed, never counted
            counted = kind != "unclassified" and (basis == "all" or kind == "rookie") and not is_open
            picks = [p for p in (rec.get("picks") or {}).get(did, []) if isinstance(p, dict)]
            n_rounds = _int((d.get("settings") or {}).get("rounds")) or (max((_int(p.get("round")) or 0 for p in picks), default=0))
            teams = _int((d.get("settings") or {}).get("teams")) or len(owner) or None
            early_to = rookie_early(n_rounds) if kind == "rookie" else (min(EARLY, n_rounds) if n_rounds else EARLY)
            drafted = [p for p in picks if not p.get("is_keeper")]
            kept += len(picks) - len(drafted)
            total += len(drafted)
            readable = True
            unserved = not drafted and not is_open                      # a held draft with no picks: missing data
            if unserved:
                counted = False
                missing.append({"season": season, "draft_id": did, "reason": "no_picks",
                                "words": f"{season}: Sleeper served no picks for this draft"})
            elif kind == "unclassified" and not is_open:
                missing.append({"season": season, "draft_id": did, "reason": "unclassified",
                                "words": f"{season}: a draft that could not be classified ({classes[did]['reason']})"})
            for p in sorted(drafted, key=lambda p: _int(p.get("pick_no")) or 0):
                rid = _int(p.get("roster_id"))
                uid = str(p.get("picked_by") or "") or owner.get(rid if rid is not None else -1, "")
                if not uid:
                    continue
                rnd = _int(p.get("round")) or 0
                o = origin.get((did, _int(p.get("pick_no")))) or {}
                rows.append({"season": season, "draft_id": did, "kind": kind, "counted": counted,
                             "early": bool(counted and rnd and rnd <= early_to), "round": rnd,
                             "pick_no": _int(p.get("pick_no")), "draft_slot": _int(p.get("draft_slot")),
                             "roster_id": rid, "user_id": uid, "position": _position(p),
                             "player_id": str(p.get("player_id") or ""), "player_name": _player_name(p),
                             "original_roster_id": o.get("original_roster_id"),
                             "original_status": o.get("original_status") or "unresolved"})
            drafts_out.append({"season": season, "draft_id": did, "league_id": str(lg.get("league_id") or ""),
                               "type": d.get("type"), "status": d.get("status"), "rounds": n_rounds, "teams": teams,
                               "picks": len(drafted), "keepers": len(picks) - len(drafted),
                               "kind": kind, "early_rounds": early_to, "counted": counted,
                               "kind_basis": classes[did]["basis"], "kind_reason": classes[did]["reason"],
                               "kind_evidence": classes[did]["evidence"],
                               "excluded_why": None if counted else ("open" if is_open else "no_picks" if unserved else kind),
                               "excluded_reason": None if counted else
                               ("not held yet: counted once it is complete" if is_open else
                                "no picks served for this draft: missing data, not counted" if unserved else
                                EXCLUDED_WORDS.get(kind, "not counted"))})
        if not readable:
            missing.append({"season": season, "draft_id": None, "reason": "no_draft",
                            "words": f"{season}: Sleeper lists no draft for this season"})
    return {"basis": basis, "drafts": drafts_out, "rows": rows, "kept": kept, "total_picks": total,
            "tenure": dict(tenure), "roster_users": dict(roster_users), "missing": missing, "names": all_names}


# ------------------------------------------------------------------------------------------------ one profile
SCOPES = ("manager", "franchise")
SCOPE_WORDS = {
    "manager": "By manager: the picks one Sleeper user made, whichever team he held; a predecessor's picks are never his.",
    "franchise": "By franchise: every pick the roster made, across the managers who held it (each named with his seasons).",
}
NEXT_AT_POSITION = 3           # how many of the next players at the position are listed beside a pick


def _pick_row(r: Mapping, by_draft: Mapping[str, list[dict]], *, hit: bool | None = None) -> dict:
    """A pick as the profile shows it: the player, the overall pick, the round, the board's slot, the year, and the
    next players taken at his position in the same draft (they were still on the board at his pick)."""
    later = [x for x in by_draft.get(r["draft_id"], []) if x["position"] == r["position"]
             and (x["pick_no"] or 0) > (r["pick_no"] or 0)][:NEXT_AT_POSITION]
    return {"season": r["season"], "draft_id": r["draft_id"], "round": r["round"], "pick_no": r["pick_no"],
            "draft_slot": r["draft_slot"], "player_id": r["player_id"], "player_name": r["player_name"],
            "position": r["position"], "hit": hit,
            "next_at_position": [{"player_name": x["player_name"], "pick_no": x["pick_no"], "round": x["round"]} for x in later]}


def _first_at(picks: list[dict], pos: str) -> dict | None:
    at = [p for p in picks if p["position"] == pos and p["round"]]
    return min(at, key=lambda p: (p["round"], p["pick_no"] or 0)) if at else None


def _timing_headline(pos: str, by: int, late: bool, per_draft: list[dict], league_per_draft: list[dict],
                     by_draft: Mapping[str, list[dict]], unit: str) -> dict:
    """"QB by Round 3 in 3 of 3 drafts" / "No QB before Round 9 in 3 of 3 drafts", the league's rate for the same
    action over every ``unit`` (manager-draft or franchise-draft), and the first pick at the position in each draft."""
    def did(x: dict) -> bool:
        f = x["first"].get(pos)
        return (f is None or f["round"] >= by) if late else (f is not None and f["round"] <= by)
    n, of = sum(1 for x in per_draft if did(x)), len(per_draft)
    ln, lof = sum(1 for x in league_per_draft if did(x)), len(league_per_draft)
    action = f"No {pos} before Round {by}" if late else f"{pos} by Round {by}"
    evidence = []
    for x in per_draft:
        f = x["first"].get(pos)
        evidence.append({"season": x["season"], "draft_id": x["draft_id"], "hit": did(x),
                         "pick": _pick_row(f, by_draft) if f else None,
                         "note": None if f else f"no {pos} drafted"})
    return {"action": action, "label": f"{'No ' + pos + ' before R' + str(by) if late else pos + ' by R' + str(by)} · {n} of {of}",
            "words": f"{action} in {n} of {of} draft{'' if of == 1 else 's'}", "n": n, "of": of, "unit": "drafts",
            "league": {"n": ln, "of": lof, "share": ln / lof if lof else None,
                       "words": f"League: {action} in {ln} of {lof} {unit}s"},
            "evidence": evidence}


def _mix_headline(positions: tuple[str, ...], early: Mapping[str, int], league_early: Mapping[str, int], early_rows: list[dict],
                  by_draft: Mapping[str, list[dict]], scope_rounds: str) -> dict:
    """"RB with 12 of 15 picks in rounds 1–5", the league's share of the same position(s), and those picks."""
    n, of = sum(early.get(p, 0) for p in positions), sum(early.values())
    ln, lof = sum(league_early.get(p, 0) for p in positions), sum(league_early.values())
    name = " or ".join(positions)
    return {"action": f"{name} in {scope_rounds}", "label": f"{'/'.join(positions)} · {n} of {of} early",
            "words": f"{name} with {n} of {of} pick{'' if of == 1 else 's'} in {scope_rounds}", "n": n, "of": of, "unit": "early picks",
            "league": {"n": ln, "of": lof, "share": ln / lof if lof else None,
                       "words": f"League: {name} with {ln:,} of {lof:,} picks in {scope_rounds}"},
            "evidence": [{"season": r["season"], "draft_id": r["draft_id"], "hit": True, "pick": _pick_row(r, by_draft), "note": None}
                         for r in early_rows if r["position"] in positions]}


def _opportunity(in_scope: list[dict], mine: list[dict], missing: list[dict], league_firsts: list[dict]) -> dict:
    """The first round of the rookie drafts, by opportunity: a manager with no first did not pass on a first-round
    QB. ``in_scope``: the counted drafts held while he was in the league (or the roster existed)."""
    firsts = [r for r in mine if r["round"] == 1]
    years_with = sorted({(r["season"], r["draft_id"]) for r in firsts})
    without = [d for d in in_scope if (d["season"], d["draft_id"]) not in set(years_with)]
    pos = Counter(r["position"] for r in firsts)
    lpos = Counter(r["position"] for r in league_firsts)
    by_pos = {}
    for p in POSITIONS:
        yrs = len({(r["season"], r["draft_id"]) for r in firsts if r["position"] == p})
        by_pos[p] = {"picks": pos.get(p, 0), "years": yrs,
                     "words": f"{p} selected with {pos.get(p, 0)} of {len(firsts)} first{'' if len(firsts) == 1 else 's'}, "
                              f"in {yrs} of {len(years_with)} year{'' if len(years_with) == 1 else 's'} with a first"
                              if firsts else f"No first-round pick: {p} not counted"}
    return {"round": 1, "drafts_in_scope": len(in_scope), "years_with_pick": len(years_with),
            "years_without_pick": len(without), "seasons_without_pick": sorted({d["season"] for d in without}),
            "picks_used": len(firsts), "missing": missing,
            "positions": {p: int(pos.get(p, 0)) for p in (*POSITIONS, OTHER)}, "by_position": by_pos,
            "league": {"picks_used": len(league_firsts), "positions": {p: int(lpos.get(p, 0)) for p in (*POSITIONS, OTHER)}},
            "words": (f"{len(firsts)} first{'' if len(firsts) == 1 else 's'} used in {len(years_with)} of {len(in_scope)} "
                      f"rookie draft{'' if len(in_scope) == 1 else 's'}; no first in {len(without)}"
                      + (f"; {len(missing)} season{'' if len(missing) == 1 else 's'} with missing data" if missing else "") + ".")}


def _pick_moves(entity_rosters: Mapping[int, set[int]], rows: list[dict], mine: list[dict], team_of: Callable[[int | None], str | None]) -> list[dict]:
    """Picks that changed hands before they were used, as the drafts' own rows show it: a pick this manager made with
    another team's pick (``acquired``), and his team's own pick made by another roster (``sent``). ``verified`` only
    when the board's column (the draft's order) names the original team; an inferred origin is marked, an unresolved
    one is not listed. ``entity_rosters``: season → the roster(s) he held that season."""
    out = []
    for r in mine:
        o = r["original_roster_id"]
        if o is not None and r["roster_id"] is not None and o != r["roster_id"] and r["original_status"] in ("confirmed", "inferred"):
            out.append({"direction": "acquired", "season": r["season"], "round": r["round"], "pick_no": r["pick_no"],
                        "original_roster_id": o, "original_team": team_of(o), "by_roster_id": r["roster_id"],
                        "by_team": team_of(r["roster_id"]), "player_name": r["player_name"], "position": r["position"],
                        "verified": r["original_status"] == "confirmed", "status": r["original_status"]})
    for r in rows:
        o = r["original_roster_id"]
        if (r["counted"] and o is not None and o in entity_rosters.get(r["season"], ()) and r["roster_id"] != o
                and r["original_status"] in ("confirmed", "inferred")):
            out.append({"direction": "sent", "season": r["season"], "round": r["round"], "pick_no": r["pick_no"],
                        "original_roster_id": o, "original_team": team_of(o), "by_roster_id": r["roster_id"],
                        "by_team": team_of(r["roster_id"]), "player_name": r["player_name"], "position": r["position"],
                        "verified": r["original_status"] == "confirmed", "status": r["original_status"]})
    return sorted(out, key=lambda x: (x["season"], x["pick_no"] or 0))


def profiles(ev: Mapping, scope: str, *, names: Mapping[str, dict], newest_owner: Mapping[int, str], you: str | None,
             you_roster: int | None) -> tuple[list[dict], dict]:
    """One profile per manager (``scope="manager"``: the Sleeper user) or per franchise (``"franchise"``: the roster),
    and the league's counts in that scope. The lead of a profile is ``headline``: the observed action with its sample
    and the league's rate for the same action, then the picks behind it."""
    basis = ev["basis"]
    counted = [r for r in ev["rows"] if r["counted"]]
    by_draft: dict[str, list[dict]] = defaultdict(list)
    for r in sorted(counted, key=lambda r: r["pick_no"] or 0):
        by_draft[r["draft_id"]].append(r)
    cdrafts = [d for d in ev["drafts"] if d["counted"]]
    order = {d["draft_id"]: i for i, d in enumerate(sorted(cdrafts, key=lambda d: (d["season"], d["draft_id"])))}
    early_rounds = max((d["early_rounds"] for d in cdrafts), default=EARLY)
    scope_rounds = ("rookie-draft " if basis == "rookie" else "") + rounds_words(early_rounds)
    key_of = (lambda r: r["user_id"]) if scope == "manager" else (lambda r: r["roster_id"])
    groups: dict[Any, list[dict]] = defaultdict(list)
    for r in counted:
        if key_of(r) is not None:
            groups[key_of(r)].append(r)
    newest_names = {rid: names.get(uid, {}) for rid, uid in newest_owner.items()}

    def team_of(rid: int | None) -> str | None:
        return (newest_names.get(rid, {}).get("team_name") or f"Team {rid}") if rid is not None else None

    # ---- each entity's drafts: the picks, the first QB / TE, the opener
    per: dict[Any, list[dict]] = {}
    for k, rs in groups.items():
        ds: dict[str, list[dict]] = defaultdict(list)
        for r in rs:
            ds[r["draft_id"]].append(r)
        per[k] = [{"draft_id": did, "season": ps[0]["season"], "picks": sorted(ps, key=lambda p: p["pick_no"] or 0),
                   "first": {"QB": _first_at(ps, "QB"), "TE": _first_at(ps, "TE")}}
                  for did, ps in sorted(ds.items(), key=lambda x: order.get(x[0], 0))]
    league_per_draft = [x for xs in per.values() for x in xs]
    league_early: Counter = Counter(r["position"] for r in counted if r["early"])
    league_firsts = [r for r in counted if r["round"] == 1]
    unit = "manager-draft" if scope == "manager" else "franchise-draft"
    n_seasons = len({d["season"] for d in cdrafts})

    out: list[dict] = []
    for k, xs in per.items():
        mine = [r for x in xs for r in x["picks"]]
        early = Counter(r["position"] for r in mine if r["early"])
        early_rows = [r for r in mine if r["early"]]
        n_drafts = len(xs)
        fq = [(x["first"]["QB"] or {}).get("round") for x in xs]
        ft = [(x["first"]["TE"] or {}).get("round") for x in xs]
        if scope == "manager":
            uid = str(k)
            held = ev["tenure"].get(uid, [])
            now_roster = next((rid for rid, u in newest_owner.items() if u == uid), None)
            in_now = now_roster is not None
            nm = names.get(uid) or ev["names"].get(uid) or {"display_name": f"Manager {uid[-4:]}", "team_name": f"Manager {uid[-4:]}"}
            is_you = uid == you
            held_seasons = {t["season"] for t in held} | {x["season"] for x in xs}
            entity_rosters: dict[int, set[int]] = defaultdict(set)
            for t in held:
                entity_rosters[t["season"]].add(t["roster_id"])
            tenure = {"seasons": sorted({t["season"] for t in held}), "rosters": held, "dates": None,
                      "words": _tenure_words(sorted({t["season"] for t in held}))}
            ident = {"key": f"u:{uid}", "user_id": uid, "roster_id": now_roster}
        else:
            rid = int(k)
            users = ev["roster_users"].get(rid, [])
            in_now = rid in newest_owner
            cur = newest_owner.get(rid, "")
            nm = {"display_name": (names.get(cur) or {}).get("display_name") or (users[-1]["display_name"] if users else None) or f"Team {rid}",
                  "team_name": (names.get(cur) or {}).get("team_name") or f"Team {rid}"}
            is_you = you_roster is not None and rid == you_roster
            held_seasons = {u["season"] for u in users} | {x["season"] for x in xs}
            entity_rosters = defaultdict(set)
            for s in held_seasons:
                entity_rosters[s].add(rid)
            mgrs: dict[str, dict] = {}
            for u in users:
                m = mgrs.setdefault(u["user_id"], {"user_id": u["user_id"], "display_name": u["display_name"] or f"Manager {u['user_id'][-4:]}",
                                                   "seasons": [], "current": u["user_id"] == cur})
                m["seasons"].append(u["season"])
            for m in mgrs.values():
                m["picks"] = sum(1 for r in mine if r["user_id"] == m["user_id"])
                m["words"] = _tenure_words(m["seasons"])
            tenure = {"seasons": sorted({u["season"] for u in users}), "managers": sorted(mgrs.values(), key=lambda m: m["seasons"][0]),
                      "dates": None, "words": _tenure_words(sorted({u["season"] for u in users}))}
            ident = {"key": f"r:{rid}", "user_id": cur or None, "roster_id": rid}
        in_scope = [d for d in cdrafts if d["season"] in held_seasons]
        missing = [m for m in ev["missing"] if m["season"] in held_seasons]
        opp = _opportunity(in_scope, mine, missing, league_firsts) if basis == "rookie" else None

        # ---- the rule that fits (the docstring's order), then the observed action it names
        if basis == "rookie":
            with_first = [x for x in xs if any(r["round"] == 1 for r in x["picks"])]
            rule = rookie_archetype(early, [1 if any(r["round"] == 1 and r["position"] == "QB" for r in x["picks"]) else None for x in with_first],
                                    [1 if any(r["round"] == 1 and r["position"] == "TE" for r in x["picks"]) else None for x in with_first],
                                    len(with_first))
        else:
            rule = archetype(early, fq, ft, n_drafts)
        if basis == "rookie" and rule in ("early_qb", "early_te"):
            pos = "QB" if rule == "early_qb" else "TE"
            bp = opp["by_position"][pos]
            lp, lu = opp["league"]["positions"][pos], opp["league"]["picks_used"]
            head = {"action": f"{pos} with a first-round rookie pick", "label": f"{pos} · {bp['picks']} of {opp['picks_used']} firsts",
                    "words": bp["words"], "n": bp["picks"], "of": opp["picks_used"], "unit": "firsts",
                    "league": {"n": lp, "of": lu, "share": lp / lu if lu else None,
                               "words": f"League: {pos} selected with {lp} of {lu} firsts"},
                    "evidence": [{"season": r["season"], "draft_id": r["draft_id"], "hit": r["position"] == pos,
                                  "pick": _pick_row(r, by_draft), "note": None} for r in mine if r["round"] == 1]}
        elif rule in ("early_qb", "early_te"):
            head = _timing_headline("QB" if rule == "early_qb" else "TE", EARLY_QB_ROUND if rule == "early_qb" else EARLY_TE_ROUND,
                                    False, xs, league_per_draft, by_draft, unit)
        elif rule in ("late_qb", "late_te"):
            head = _timing_headline("QB" if rule == "late_qb" else "TE", LATE_ROUND, True, xs, league_per_draft, by_draft, unit)
        elif rule in ("rb", "wr"):
            head = _mix_headline((rule.upper(),), early, league_early, early_rows, by_draft, scope_rounds)
        elif rule == "depth":
            head = _mix_headline(("RB", "WR"), early, league_early, early_rows, by_draft, scope_rounds)
        else:
            rule = "mix"
            top = max(POSITIONS, key=lambda p: early.get(p, 0))            # a tie: RB before WR before QB before TE
            head = _mix_headline((top,), early, league_early, early_rows, by_draft, scope_rounds)
            if not early_rows:
                head.update(label="No early picks", words=f"No pick in {scope_rounds}")
        limited = n_drafts < MIN_DRAFTS
        head["key"], head["limited"] = rule, limited
        head["sample_words"] = (f"{n_drafts} draft{'' if n_drafts == 1 else 's'} read"
                                + (": one draft is not a tendency" if limited else ""))
        key = "limited" if limited else rule
        opener = _opener([tuple((p["position"] if p["position"] != OTHER else "K/DEF") for p in x["picks"] if p["round"] in (1, 2))[:2]
                          for x in xs if sum(1 for p in x["picks"] if p["round"] in (1, 2)) >= 2]) if basis == "all" else None
        early_n = sum(early.values())
        players: dict[tuple[str, str], set[int]] = defaultdict(set)
        for r in mine:
            players[(r["player_id"], r["player_name"])].add(r["season"])
        repeats = sorted(((n, sorted(ss)) for (_pid, n), ss in players.items() if len(ss) >= 2), key=lambda x: (-len(x[1]), x[0]))
        tend_key = "flexible" if rule == "mix" else rule
        out.append({
            **ident, "scope": scope, "display_name": nm["display_name"], "team_name": nm["team_name"] or nm["display_name"],
            "you": bool(is_you), "in_league_now": in_now,
            "seasons": sorted({x["season"] for x in xs}), "drafts": n_drafts,
            "returning": in_now and {x["season"] for x in xs} >= {d["season"] for d in cdrafts} and n_seasons > 0,
            "picks": len(mine),
            "early": {p: int(early.get(p, 0)) for p in (*POSITIONS, OTHER)}, "early_total": early_n,
            "early_share": {p: (early.get(p, 0) / early_n if early_n else None) for p in (*POSITIONS, OTHER)},
            "firsts_by_draft": [{"draft_id": x["draft_id"], "season": x["season"], "qb_round": q, "te_round": t}
                                for x, q, t in zip(xs, fq, ft, strict=True)],
            "first_qb_median": _median_round(fq), "first_te_median": _median_round(ft),
            "opener": opener,
            "archetype": {"key": key, "label": "Limited history" if limited else head["label"]},
            "headline": head,
            "tendency": (rookie_tendency_words(early, fq, ft, n_drafts, tend_key) if basis == "rookie"
                         else tendency_words(early, opener, fq, ft, n_drafts, tend_key)),
            "tenure": tenure, "opportunity": opp,
            "first_round": ([_pick_row(r, by_draft) for r in mine if r["round"] == 1] if basis == "rookie" else None),
            "pick_moves": _pick_moves(entity_rosters, ev["rows"], mine, team_of),
            "repeat_picks": None if basis == "rookie" else [{"player_name": n, "seasons": ss} for n, ss in repeats[:5]],
        })
    out.sort(key=lambda x: (not x["in_league_now"], x["team_name"].lower()))
    league = {"early": {p: int(league_early.get(p, 0)) for p in (*POSITIONS, OTHER)}, "early_total": sum(league_early.values()),
              "early_rounds": early_rounds, "per_draft": league_per_draft}
    return out, league


def _tenure_words(seasons: list[int]) -> str:
    """"2024–2026 (3 seasons)" — seasons, not dates: Sleeper serves who owns a roster, not when he took it over."""
    ss = sorted(set(seasons))
    if not ss:
        return "not on a roster in the seasons read"
    runs: list[list[int]] = []
    for s in ss:
        if runs and s == runs[-1][-1] + 1:
            runs[-1].append(s)
        else:
            runs.append([s])
    return ", ".join(str(r[0]) if len(r) == 1 else f"{r[0]}–{r[-1]}" for r in runs) + f" ({len(ss)} season{'' if len(ss) == 1 else 's'})"


# ------------------------------------------------------------------------------------------------ the answer
def build(seasons: list[dict], *, team: int | None = None, scoring_label: Callable[[Mapping], str] | None = None,
          rookie_season_of: Callable[[str], int | None] | None = None, ev: Mapping | None = None) -> dict:
    """The screen's answer from ``fetch_chain``'s records (newest first). ``team``: the roster id (newest season) whose
    manager is marked ``you``. ``rookie_season_of``: ``draft_class.classify_chain``'s optional lookup. ``ev``:
    ``events``'s answer when the caller already has it.

    The scope, said separately (the header, the axis and every denominator read these, never the whole chain):
    ``events`` (every draft listed) · ``included_drafts`` / ``excluded_drafts`` (each with its reason) ·
    ``total_picks`` = ``included_picks`` + ``excluded_picks`` (keepers in neither) · ``early_picks`` (the position
    mix's denominator) · ``max_round`` (the most rounds of an included draft: the timing axis) · ``early_rounds``.

    Two scopes of the same counts: ``managers`` (the Sleeper user: the default for scouting) and ``franchises`` (the
    roster, across the managers who held it: the default for records)."""
    if not seasons:
        raise ValueError("no seasons")
    newest = seasons[0]
    league = newest["league"]
    names = _names(newest.get("users") or [])
    newest_owner = _owner_by_roster(newest.get("rosters") or [])
    you_roster = int(team) if team is not None and int(team) in newest_owner else None
    you = newest_owner.get(you_roster) if you_roster is not None else None
    ev = ev or events(seasons, rookie_season_of=rookie_season_of)
    basis = ev["basis"]
    drafts_out = ev["drafts"]
    total_picks, kept = ev["total_picks"], ev["kept"]
    cdrafts = [d for d in drafts_out if d["counted"]]
    included_picks = sum(d["picks"] for d in cdrafts)
    counted_rows = [r for r in ev["rows"] if r["counted"]]
    max_round = max([d["rounds"] for d in cdrafts] + [r["round"] for r in counted_rows], default=0)
    managers, lg_m = profiles(ev, "manager", names=names, newest_owner=newest_owner, you=you, you_roster=you_roster)
    franchises, _lg_f = profiles(ev, "franchise", names=names, newest_owner=newest_owner, you=you, you_roster=you_roster)
    timing = [{"user_id": m["user_id"], "season": f["season"], "draft_id": f["draft_id"],
               "first_qb_round": f["qb_round"], "first_te_round": f["te_round"]}
              for m in managers for f in m["firsts_by_draft"]]
    season_list = sorted({d["season"] for d in cdrafts}) or sorted({d["season"] for d in drafts_out})
    league_n = lg_m["early_total"]
    league_early = lg_m["early"]
    league_mix = {p: (league_early.get(p, 0) / league_n if league_n else None) for p in (*POSITIONS, OTHER)}
    current_owners = {u for u in newest_owner.values() if u}
    returning = [m for m in managers if m["returning"]]
    out = {
        "league_id": str(league.get("league_id") or ""), "league_name": league.get("name"),
        "league_type": LEAGUE_TYPES.get(_int((league.get("settings") or {}).get("type")) or 0, "redraft"),
        "scoring_label": scoring_label(league) if scoring_label else None,
        "seasons": season_list, "drafts": sorted(drafts_out, key=lambda d: d["season"]),
        "total_picks": total_picks, "kept": kept,
        "teams": len(current_owners) or _int(league.get("total_rosters")),
        "returning": {"n": len(returning), "of": len(current_owners) or _int(league.get("total_rosters")) or 0},
        "early_rounds": lg_m["early_rounds"], "early_rounds_words": rounds_words(lg_m["early_rounds"]),
        "basis": basis, "basis_words": BASIS_WORDS[basis],                                    # ---- DY-4
        "counted_drafts": len(cdrafts),
        # ---- the scope, said separately: what is listed, what is counted, what each denominator is
        "events": len(drafts_out),
        "included_drafts": len(cdrafts),
        "excluded_drafts": [{"draft_id": d["draft_id"], "season": d["season"], "kind": d["kind"], "rounds": d["rounds"],
                             "picks": d["picks"], "reason": d["excluded_reason"], "kind_reason": d["kind_reason"],
                             "why": d["excluded_why"], "status": d["status"]}
                            for d in sorted(drafts_out, key=lambda d: d["season"]) if not d["counted"]],
        "included_picks": included_picks, "excluded_picks": total_picks - included_picks,
        "early_picks": league_n, "max_round": max_round or None,
        "rookie_drafts": sum(1 for d in drafts_out if d["kind"] == "rookie"),
        "unclassified_drafts": sum(1 for d in drafts_out if d["kind"] == "unclassified"),
        "missing": ev["missing"],
        "league_early": league_early, "league_early_total": league_n,
        "league_mix": league_mix,
        "scope_words": "",
        "scopes": {"default": "manager", "records_default": "franchise", "words": SCOPE_WORDS,
                   "tenure_words": "Tenure is counted in seasons: Sleeper serves who holds a roster, not the date he took it over."},
        "managers": managers, "franchises": franchises,
        "timing": sorted(timing, key=lambda t: (t["season"], t["draft_id"], t["user_id"])),
        "you": next((m for m in managers if m["you"]), None),
    }
    out["scope_words"] = scope_words(out)
    out["takeaways"] = takeaways(out)
    return out


def scope_words(d: Mapping) -> str:
    """One sentence a header can print as it is: what was read, what was left out and why, the two denominators."""
    n, ev = d["included_drafts"], d["events"]
    what = "rookie draft" if d["basis"] == "rookie" else "draft"
    s = f"{n} {what}{'' if n == 1 else 's'} counted of {ev} draft event{'' if ev == 1 else 's'}: " \
        f"{d['included_picks']:,} picks counted"
    if d["excluded_picks"]:
        s += f", {d['excluded_picks']:,} left out"
    s += f"; {d['early_picks']:,} early pick{'' if d['early_picks'] == 1 else 's'} ({rounds_words(d['early_rounds'])}) in the position mix."
    by_reason: dict[str, list[str]] = defaultdict(list)
    for x in d["excluded_drafts"]:
        by_reason[x.get("why") or x["kind"]].append(f"{x['season']} ({x['rounds']} rounds)")
    for kind, which in by_reason.items():
        if kind == "open":
            s += f" Not held yet: {', '.join(which)}."
        elif kind == "no_picks":
            s += f" No picks served (missing data): {', '.join(which)}."
        else:
            s += f" Left out, {DC.KIND_WORDS.get(kind, kind)}: {', '.join(which)}."
    return s


CLEAR_KEYS = ("early_qb", "early_te", "rb", "wr", "late_qb", "late_te", "depth")   # a rule fits, on two drafts or more


def takeaways(d: Mapping) -> list[dict]:
    """Three or four one-line findings from the answer, each with the number it rests on."""
    out: list[dict] = []
    mgrs = [m for m in d["managers"] if m["in_league_now"]]
    n = len(mgrs)
    if not n or not d["league_early_total"]:
        return [{"key": "none", "head": "Not enough drafts", "words": "No completed draft to read yet."}]
    rookie = d.get("basis") == "rookie"                                                           # ---- DY-4
    clear = [m for m in mgrs if m["archetype"]["key"] in CLEAR_KEYS]
    limited = sum(1 for m in mgrs if m["archetype"]["key"] == "limited")
    out.append({"key": "patterns", "head": "Repeated actions",
                "words": f"{len(clear)} of {n} managers repeat one action in most of their drafts "
                         + ("(a QB or TE with their firsts, or a position they lean on) in rookie drafts"
                            if rookie else "(QB or TE timing, or a position they lean on)")
                         + (f"; {limited} {'has' if limited == 1 else 'have'} limited history." if limited else ".")})
    mix = d["league_mix"]
    rbwr = (mix.get("RB") or 0) + (mix.get("WR") or 0)
    lead = max(("RB", "WR", "QB", "TE"), key=lambda p: mix.get(p) or 0)
    what = ("rookie-draft " if rookie else "") + rounds_words(d["early_rounds"])
    out.append({"key": "build", "head": "League-wide build",
                "words": f"{rbwr * 100:.0f}% of {what} picks are backs and receivers; {lead} leads at "
                         f"{(mix.get(lead) or 0) * 100:.0f}%."})
    early = [m["display_name"] for m in mgrs if m["archetype"]["key"] in ("early_qb", "early_te")]
    late = [m["display_name"] for m in mgrs if m["archetype"]["key"] in ("late_qb", "late_te")]
    if early or late:
        words = []
        if early:
            words.append(f"{_join(early)} use{'s' if len(early) == 1 else ''} most firsts on a rookie QB or TE" if rookie
                         else f"{_join(early)} take{'s' if len(early) == 1 else ''} a QB by Round {EARLY_QB_ROUND} or a TE by Round {EARLY_TE_ROUND} in most drafts")
        if late:
            words.append(f"{_join(late)} wait{'s' if len(late) == 1 else ''} until Round {LATE_ROUND} or later")
        out.append({"key": "leverage", "head": "Leverage points", "words": "; ".join(words) + "."})
    repeats = [(m["display_name"], r) for m in mgrs for r in (m["repeat_picks"] or [])]
    if repeats:
        name, r = max(repeats, key=lambda x: len(x[1]["seasons"]))
        out.append({"key": "loyalty", "head": "Repeat picks",
                    "words": f"{name} drafted {r['player_name']} in {len(r['seasons'])} seasons ({', '.join(str(s) for s in r['seasons'])})."})
    return out


def _join(names: list[str]) -> str:
    if len(names) <= 2:
        return " and ".join(names)
    return ", ".join(names[:-1]) + " and " + names[-1]
