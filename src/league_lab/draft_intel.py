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
* **The archetype** is one label from the counts, in this order (the first rule that fits): early QB (his first QB
  came by round 3 in most of his drafts) · early TE (by round 4) · RB-oriented / WR-oriented (more than 60% of his early
  picks: 4 of 5, 7 of 10, 10 of 15) · late QB (never before round 9) · late TE (never before round 9) · RB/WR depth (90% or more of his early
  picks are backs and receivers) · flexible. "Most of his drafts" = more than half of the drafts he took part in.
* **Repeat picks**: a player the same manager drafted in two or more seasons.
* **Returning managers**: the owners of the newest season's rosters who drafted in every season shown.

A manager is his Sleeper user id across seasons (``picked_by``; a pick with none is the roster's owner that season),
never a team name — names change, ids do not.

**Rookie drafts** (DY-4). A dynasty or keeper league's yearly draft after the startup is a rookie draft (``kind``).
When the chain has one, the tendencies are read from the rookie drafts only (``basis = "rookie"``): the startup
draft is listed but not counted, because its 20-odd rounds would drown three or four rookie rounds. In a rookie
draft "early" is the first half of the rounds (rounds 1–2 of 4, 1–3 of 5, 1 of 1), and the archetype has no
by-round-3 or never-before-round-9 rules — a rookie quarterback in round 1 of a superflex league is the norm, not
a tell. Its labels: "Rookie QB in R1" (a QB in the first round in most of his rookie drafts) · "Rookie TE in R1" ·
RB-oriented / WR-oriented (more than 60% of his early rookie picks) · "Backs and receivers only" (90% or more) ·
flexible. A chain with no completed rookie draft yet (a first-year dynasty) reads the startup as any draft.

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

EARLY = 5                      # rounds 1–5 are "early" (the mock's R1–5)
POSITIONS = ("RB", "WR", "QB", "TE")
OTHER = "other"                # K, DEF, IDP, unknown
MAX_SEASONS = 6                # how far back the chain is walked
EARLY_QB_ROUND, EARLY_TE_ROUND, LATE_ROUND = 3, 4, 9
ORIENTED_SHARE, DEPTH_SHARE = 0.60, 0.90

ARCHETYPES: dict[str, str] = {
    "early_qb": "Early elite QB",
    "early_te": "Early elite TE",
    "rb": "RB-oriented",
    "wr": "WR-oriented",
    "late_qb": "Late-round QB",
    "late_te": "Late TE",
    "depth": "RB/WR depth",
    "flexible": "Flexible",
}
ROOKIE_ARCHETYPES: dict[str, str] = {                                     # ---- DY-4: the rookie-draft labels
    "early_qb": "Rookie QB in R1",
    "early_te": "Rookie TE in R1",
    "rb": "RB-oriented",
    "wr": "WR-oriented",
    "depth": "Backs and receivers only",
    "flexible": "Flexible",
}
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


# ------------------------------------------------------------------------------------------------ the answer
def build(seasons: list[dict], *, team: int | None = None, scoring_label: Callable[[Mapping], str] | None = None,
          rookie_season_of: Callable[[str], int | None] | None = None) -> dict:
    """The screen's answer from ``fetch_chain``'s records (newest first). ``team``: the roster id (newest season) whose
    manager is marked ``you``. ``rookie_season_of``: ``draft_class.classify_chain``'s optional lookup.

    The scope, said separately (the header, the axis and every denominator read these, never the whole chain):
    ``events`` (every draft listed) · ``included_drafts`` / ``excluded_drafts`` (each with its reason) ·
    ``total_picks`` = ``included_picks`` + ``excluded_picks`` (keepers in neither) · ``early_picks`` (the position
    mix's denominator) · ``max_round`` (the most rounds of an included draft: the timing axis) · ``early_rounds``."""
    if not seasons:
        raise ValueError("no seasons")
    newest = seasons[0]
    league = newest["league"]
    names = _names(newest.get("users") or [])
    newest_owner = _owner_by_roster(newest.get("rosters") or [])
    you = newest_owner.get(int(team)) if team is not None and int(team) in newest_owner else None

    drafts_out: list[dict] = []
    per_mgr: dict[str, dict] = defaultdict(lambda: {
        "early": Counter(), "seasons": [], "first_qb": {}, "first_te": {}, "openers": [], "players": defaultdict(set),
        "picks": 0, "kept": 0, "names": {}})
    league_early: Counter = Counter()
    total_picks = kept = 0
    timing: list[dict] = []
    ordered = sorted(seasons, key=lambda s: _int(s["league"].get("season")) or 0)              # oldest first
    # ---- DY-4: the basis — a chain with a rookie draft counts the rookie drafts only. The kinds are the one shared
    # classification (draft_class): an unclassified draft is listed with its reason and never counted.
    classes = DC.classify_chain(ordered, rookie_season_of=rookie_season_of)
    kinds = {did: c["kind"] for did, c in classes.items()}
    basis = "rookie" if "rookie" in kinds.values() else "all"
    early_rounds_used: list[int] = []
    included_picks = 0
    max_round = 0

    for rec in ordered:
        lg = rec["league"]
        season = _int(lg.get("season")) or 0
        owner = _owner_by_roster(rec.get("rosters") or [])
        snames = _names(rec.get("users") or [])
        for d in rec.get("drafts") or []:
            did = str(d.get("draft_id") or "")
            kind = kinds[did]
            counted = kind != "unclassified" and (basis == "all" or kind == "rookie")
            picks = [p for p in (rec.get("picks") or {}).get(did, []) if isinstance(p, dict)]
            rounds = _int((d.get("settings") or {}).get("rounds")) or (max((_int(p.get("round")) or 0 for p in picks), default=0))
            teams = _int((d.get("settings") or {}).get("teams")) or len(owner) or None
            early_to = rookie_early(rounds) if kind == "rookie" else (min(EARLY, rounds) if rounds else EARLY)
            drafted = [p for p in picks if not p.get("is_keeper")]
            kept += len(picks) - len(drafted)
            total_picks += len(drafted)
            by_mgr: dict[str, list[dict]] = defaultdict(list)
            for p in sorted(drafted, key=lambda p: _int(p.get("pick_no")) or 0):
                uid = str(p.get("picked_by") or "") or owner.get(_int(p.get("roster_id")) or -1, "")
                if not uid:
                    continue
                by_mgr[uid].append(p)
            if counted:
                early_rounds_used.append(early_to)
                included_picks += len(drafted)
                max_round = max(max_round, rounds, max((_int(p.get("round")) or 0 for p in drafted), default=0))
            for uid, ps in (by_mgr.items() if counted else ()):
                m = per_mgr[uid]
                m["seasons"].append(season)
                m["picks"] += len(ps)
                if uid in snames:
                    m["names"] = snames[uid]
                qb = te = None
                opener: list[str] = []
                for p in ps:
                    r, pos = _int(p.get("round")) or 0, _position(p)
                    if r and r <= early_to:
                        m["early"][pos] += 1
                        league_early[pos] += 1
                    if pos == "QB" and r and (qb is None or r < qb):
                        qb = r
                    if pos == "TE" and r and (te is None or r < te):
                        te = r
                    if r in (1, 2) and len(opener) < 2:
                        opener.append(pos if pos != OTHER else "K/DEF")
                    m["players"][(str(p.get("player_id") or ""), _player_name(p))].add(season)
                m["first_qb"][season], m["first_te"][season] = qb, te
                if len(opener) == 2:
                    m["openers"].append(tuple(opener))
                timing.append({"user_id": uid, "season": season, "first_qb_round": qb, "first_te_round": te})
            drafts_out.append({"season": season, "draft_id": did, "league_id": str(lg.get("league_id") or ""),
                               "type": d.get("type"), "status": d.get("status"), "rounds": rounds, "teams": teams,
                               "picks": len(drafted), "keepers": len(picks) - len(drafted),
                               "kind": kind, "early_rounds": early_to, "counted": counted,
                               "kind_basis": classes[did]["basis"], "kind_reason": classes[did]["reason"],
                               "kind_evidence": classes[did]["evidence"],
                               "excluded_reason": None if counted else EXCLUDED_WORDS.get(kind, "not counted")})

    season_list = sorted({d["season"] for d in drafts_out if d["counted"]}) or sorted({d["season"] for d in drafts_out})
    n_seasons = len(season_list)
    managers: list[dict] = []
    for uid, m in per_mgr.items():
        n_drafts = len(m["seasons"])
        fq = [m["first_qb"].get(s) for s in m["seasons"]]
        ft = [m["first_te"].get(s) for s in m["seasons"]]
        key = rookie_archetype(m["early"], fq, ft, n_drafts) if basis == "rookie" else archetype(m["early"], fq, ft, n_drafts)
        opener = _opener(m["openers"]) if basis == "all" else None
        nm = names.get(uid) or m["names"] or {"display_name": f"Manager {uid[-4:]}", "team_name": f"Manager {uid[-4:]}"}
        repeats = sorted(((name, sorted(ss)) for (_pid, name), ss in m["players"].items() if len(ss) >= 2),
                         key=lambda x: (-len(x[1]), x[0]))
        early_n = sum(m["early"].values())
        managers.append({
            "user_id": uid, "display_name": nm["display_name"], "team_name": nm["team_name"],
            "you": uid == you, "in_league_now": uid in newest_owner.values(),
            "seasons": sorted(m["seasons"]), "drafts": n_drafts, "returning": n_drafts == n_seasons and uid in newest_owner.values(),
            "picks": m["picks"],
            "early": {p: int(m["early"].get(p, 0)) for p in (*POSITIONS, OTHER)}, "early_total": early_n,
            "early_share": {p: (m["early"].get(p, 0) / early_n if early_n else None) for p in (*POSITIONS, OTHER)},
            "first_qb_round": {str(s): m["first_qb"].get(s) for s in sorted(m["seasons"])},
            "first_te_round": {str(s): m["first_te"].get(s) for s in sorted(m["seasons"])},
            "first_qb_median": _median_round(fq), "first_te_median": _median_round(ft),
            "opener": opener,
            "archetype": {"key": key, "label": (ROOKIE_ARCHETYPES if basis == "rookie" else ARCHETYPES)[key]},
            "tendency": (rookie_tendency_words(m["early"], fq, ft, n_drafts, key) if basis == "rookie"
                         else tendency_words(m["early"], opener, fq, ft, n_drafts, key)),
            "repeat_picks": [{"player_name": n, "seasons": ss} for n, ss in repeats[:5]],
        })
    # the newest season's managers first, in draft-slot order of their first season is noise: alphabetical by team
    managers.sort(key=lambda x: (not x["in_league_now"], x["team_name"].lower()))

    league_n = sum(league_early.values())
    league_mix = {p: (league_early.get(p, 0) / league_n if league_n else None) for p in (*POSITIONS, OTHER)}
    current_owners = set(newest_owner.values())
    returning = [m for m in managers if m["returning"]]
    out = {
        "league_id": str(league.get("league_id") or ""), "league_name": league.get("name"),
        "league_type": LEAGUE_TYPES.get(_int((league.get("settings") or {}).get("type")) or 0, "redraft"),
        "scoring_label": scoring_label(league) if scoring_label else None,
        "seasons": season_list, "drafts": sorted(drafts_out, key=lambda d: d["season"]),
        "total_picks": total_picks, "kept": kept,
        "teams": len(current_owners) or _int(league.get("total_rosters")),
        "returning": {"n": len(returning), "of": len(current_owners) or _int(league.get("total_rosters")) or 0},
        "early_rounds": max(early_rounds_used) if early_rounds_used else EARLY,
        "basis": basis, "basis_words": BASIS_WORDS[basis],                                    # ---- DY-4
        "counted_drafts": sum(1 for d in drafts_out if d["counted"]),
        # ---- the scope, said separately: what is listed, what is counted, what each denominator is
        "events": len(drafts_out),
        "included_drafts": sum(1 for d in drafts_out if d["counted"]),
        "excluded_drafts": [{"draft_id": d["draft_id"], "season": d["season"], "kind": d["kind"], "rounds": d["rounds"],
                             "picks": d["picks"], "reason": d["excluded_reason"], "kind_reason": d["kind_reason"]}
                            for d in sorted(drafts_out, key=lambda d: d["season"]) if not d["counted"]],
        "included_picks": included_picks, "excluded_picks": total_picks - included_picks,
        "early_picks": league_n, "max_round": max_round or None,
        "rookie_drafts": sum(1 for d in drafts_out if d["kind"] == "rookie"),
        "unclassified_drafts": sum(1 for d in drafts_out if d["kind"] == "unclassified"),
        "league_early": {p: int(league_early.get(p, 0)) for p in (*POSITIONS, OTHER)}, "league_early_total": league_n,
        "league_mix": league_mix,
        "scope_words": "",
        "managers": managers,
        "timing": sorted(timing, key=lambda t: (t["season"], t["user_id"])),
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
    s += f"; {d['early_picks']:,} early pick{'' if d['early_picks'] == 1 else 's'} (rounds 1–{d['early_rounds']}) in the position mix."
    by_reason: dict[str, list[str]] = defaultdict(list)
    for x in d["excluded_drafts"]:
        by_reason[x["kind"]].append(f"{x['season']} ({x['rounds']} rounds)")
    for kind, which in by_reason.items():
        s += f" Left out, {DC.KIND_WORDS.get(kind, kind)}: {', '.join(which)}."
    return s


def takeaways(d: Mapping) -> list[dict]:
    """Three or four one-line findings from the answer, each with the number it rests on."""
    out: list[dict] = []
    mgrs = [m for m in d["managers"] if m["in_league_now"]]
    n = len(mgrs)
    if not n or not d["league_early_total"]:
        return [{"key": "none", "head": "Not enough drafts", "words": "No completed draft to read yet."}]
    rookie = d.get("basis") == "rookie"                                                           # ---- DY-4
    clear = [m for m in mgrs if m["archetype"]["key"] != "flexible"]
    out.append({"key": "patterns", "head": "Predictable patterns",
                "words": f"{len(clear)} of {n} managers have a clear tendency "
                         + ("(a first-round rookie QB or TE, or a position they lean on) in rookie drafts."
                            if rookie else "(QB or TE timing, or a position they lean on).")})
    mix = d["league_mix"]
    rbwr = (mix.get("RB") or 0) + (mix.get("WR") or 0)
    lead = max(("RB", "WR", "QB", "TE"), key=lambda p: mix.get(p) or 0)
    what = f"rookie-draft rounds 1–{d['early_rounds']}" if rookie else f"rounds 1–{d['early_rounds']}"
    out.append({"key": "build", "head": "League-wide build",
                "words": f"{rbwr * 100:.0f}% of {what} picks are backs and receivers; {lead} leads at "
                         f"{(mix.get(lead) or 0) * 100:.0f}%."})
    early = [m["display_name"] for m in mgrs if m["archetype"]["key"] in ("early_qb", "early_te")]
    late = [m["display_name"] for m in mgrs if m["archetype"]["key"] in ("late_qb", "late_te")]
    if early or late:
        words = []
        if early:
            words.append(f"{_join(early)} take{'s' if len(early) == 1 else ''} a rookie QB or TE in the first round" if rookie
                         else f"{_join(early)} target{'s' if len(early) == 1 else ''} an elite QB or TE early")
        if late:
            words.append(f"{_join(late)} wait{'s' if len(late) == 1 else ''}")
        out.append({"key": "leverage", "head": "Leverage points", "words": "; ".join(words) + "."})
    repeats = [(m["display_name"], r) for m in mgrs for r in m["repeat_picks"]]
    if repeats:
        name, r = max(repeats, key=lambda x: len(x[1]["seasons"]))
        out.append({"key": "loyalty", "head": "Repeat picks",
                    "words": f"{name} drafted {r['player_name']} in {len(r['seasons'])} seasons ({', '.join(str(s) for s in r['seasons'])})."})
    return out


def _join(names: list[str]) -> str:
    if len(names) <= 2:
        return " and ".join(names)
    return ", ".join(names[:-1]) + " and " + names[-1]
