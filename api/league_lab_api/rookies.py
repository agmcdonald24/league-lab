"""DY-5 (Iteration 39), reworked for the December 2026 audit: the rookie board — FantasyPros's rookie expert consensus
as DynastyProcess publishes it, on a league (docs/DYNASTY.md § "Rookie rankings"; the loader
``league_lab.rookie_board``; the terms in docs/DYNASTY_TERMS.md).

``GET /api/rookies?league=<key>&class_year=<year>&position=ALL|QB|RB|WR|TE&team=<roster_id>``

* **The class is explicit.** ``class_year`` names it; without one, the class the feed carries today. When the feed has
  moved on to another class, the kept copy of the class asked for answers (``archived: true``, its own date), or
  ``available: false, reason: "class_not_available"`` — never the other class under this one's name.
* **Availability** is one predicate (``rookie_board.availability``): free | rostered | identity_unresolved |
  data_unavailable on every row, with counts that sum to the class; "yours" is a subset of rostered. Ownership is the
  league's named in ``ownership_league``.
* **The board is one common source**: the file has a single rookie list (the rookies.php page). ``board`` says so, with
  the league's own scoring beside it; it is never presented as a list made for this league's format.
* **In this league** (``league_format``: redraft | keeper | dynasty): where each rookie was drafted here
  (``original_selection``, from the league's draft of the class's season), where he sits on the roster that has him
  (``roster_slot``), how often his teams have started him (``usage``, ``stage``), and today's DynastyProcess value in the
  league's own format (``value``). ``market.movement`` is unavailable until a dated earlier snapshot exists: a past
  price is never rebuilt from today's. A part that cannot be read is ``available: false`` with its reason.

Nothing here is a projection of ours: every rank is the source's. A reference key answers the list with no league
parts. No file: ``available: false``. Cached ten minutes per (league, class) in ``memo`` region ``rookies``.
"""

from __future__ import annotations

import copy
import time

from fastapi import APIRouter, Response
from league_lab import anyleague as A
from league_lab import dynasty_values as DV
from league_lab import lineup as LU
from league_lab import memo
from league_lab import rookie_board as RB
from league_lab.draft_intel import LEAGUE_TYPES

from . import decisions as D
from . import refleague
from .dynasty import _date_words
from .main import _json
from .myweek import NotFound

router = APIRouter()
PATH = "/api/rookies"
_cache = memo.region("rookies", ttl=600, max_entries=128)
POSITIONS = ("ALL",) + RB.POSITIONS
NO_BOARD_WORDS = "The rookie board is not available right now."
NO_CLASS_WORDS = ("The consensus feed now carries the {feed} class, and no copy of the {year} class was kept here. "
                  "The {year} class is not shown under another class's ranks.")
STAGE_WORDS = {
    "pre_draft": "before the NFL draft: the experts' pre-draft board, no NFL teams yet",
    "post_draft": "after the NFL draft: this class as it stands today",
}
KIND_WORDS = {"post_draft": "NFL rookies", "pre_draft": "college prospects (the consensus before the NFL draft)"}
BOARD_WORDS = ("One common list for every league: the source publishes a single rookie ranking (FantasyPros's rookies "
               "page). It is not re-ranked for a league's scoring or for superflex.")
RANK_WORDS = {
    "row": "# is the row's place in this list, by average rank.",
    "avg": "Avg rank is the mean of the experts' ranks, so it is rarely a whole number and two rookies can be close.",
    "range": "Range is the best and the worst rank any one expert gave him.",
}
NO_SNAPSHOT_WORDS = ("No earlier snapshot yet: values were not recorded before today, and a past price is never "
                     "rebuilt from today's.")
NO_DRAFT_WORDS = "Sleeper has no completed {year} draft for this league."
NO_LINEUPS_WORDS = "Sleeper has no lineups for this league's scored weeks."
STAGE_LABELS = {"contributor": "Current contributor", "spot_starter": "Spot starter", "development": "Development"}
# Hold / Watch / Explore trade: not offered. A label needs a dated value history and a tested rule; neither exists.
ACTION_LABELS = {"available": False, "reason": "insufficient_evidence",
                 "words": "No Hold, Watch or Explore-trade label is given: there is no dated value history to support one."}


def _position(v: str | None) -> str:
    s = (v or "ALL").strip().upper()
    return s if s in POSITIONS else "ALL"


def _availability_words(label: str | None, reason: str | None) -> str | None:
    if label is None:
        return None
    if label == "identity_unresolved":
        return f"{RB.UNRESOLVED_WORDS.get(reason or '', 'not matched')}: ownership not checked"
    if label == "data_unavailable":
        return RB.NO_ROSTERS_WORDS.get(reason or "", RB.AVAILABILITY_WORDS[label])
    return RB.AVAILABILITY_WORDS[label]


def _source(b: RB.Board) -> dict:
    return {**RB.SOURCE, "scrape_date": b.scrape_date, "date_words": _date_words(b.scrape_date)}


def _class_year(v: int | None) -> int | None:
    return int(v) if v is not None and 2000 <= int(v) <= 2100 else None


def _league_parts(league: str, b: RB.Board, rosters: list[dict], names: dict, lg: dict) -> dict:
    """What the league's own records say about the class: the draft of its season, the roster slots, the lineups, the
    market. Each part stands alone: one that cannot be read is unavailable with its reason, the rest still answer."""
    cl = A.sleeper()
    ids = [r.sleeper_id for r in b.rookies if r.sleeper_id]
    # 1. the selections in this league's draft of the class's season
    sel: dict[str, dict] = {}
    try:
        drafts = [d for d in cl.drafts(league) if isinstance(d, dict)]
        done = [d for d in drafts if str(d.get("status") or "") == "complete" and str(d.get("season") or "") == str(b.class_year)]
        picks = {str(d["draft_id"]): cl.draft_picks(str(d["draft_id"])) for d in done if d.get("draft_id")}
        sel = RB.original_selections(done, picks, b.class_year)
        selections = ({"available": True, "season": b.class_year, "drafts": len(done), "n": sum(1 for i in ids if i in sel)}
                      if done else {"available": False, "reason": "no_draft", "words": NO_DRAFT_WORDS.format(year=b.class_year)})
    except (A.SleeperUnavailable, A.LeagueNotFound, LookupError) as exc:
        selections = {"available": False, "reason": "unreadable", "words": f"This league's drafts could not be read ({type(exc).__name__})."}
    for v in sel.values():
        v["team"] = names.get(v["roster_id"], {}).get("team_name") if v["roster_id"] is not None else None
    # 2. the lineups of the scored weeks
    usage: dict[str, dict] = {}
    weeks = 0
    through = int((lg.get("settings") or {}).get("last_scored_leg") or 0)
    try:
        if through > 0:
            usage, weeks = RB.lineup_usage(cl.season_matchups(league, through), ids)
        lineups = ({"available": True, "weeks": weeks, "through_week": through, "rule_words": RB.STAGE_RULE_WORDS,
                    "stage_supported": weeks >= RB.MIN_WEEKS_FOR_STAGE}
                   if weeks else {"available": False, "reason": "no_lineups", "words": NO_LINEUPS_WORDS})
    except (A.SleeperUnavailable, A.LeagueNotFound, LookupError) as exc:
        usage, weeks = {}, 0
        lineups = {"available": False, "reason": "unreadable", "words": f"This league's lineups could not be read ({type(exc).__name__})."}
    # 3. today's market value, in the league's own format; no history, so no movement
    t = DV.table()
    fl = DV.flavour_for(lg.get("roster_positions") or [])
    market = {"available": bool(t.players), "flavour": fl,
              "flavour_words": DV.FLAVOUR_WORDS[fl], "source": DV.SOURCE["name"], "scrape_date": t.scrape_date,
              "date_words": _date_words(t.scrape_date), "unit": "DynastyProcess value",
              "movement": {"available": False, "reason": "no_snapshot", "words": NO_SNAPSHOT_WORDS}}
    return {"selections": selections, "lineups": lineups, "market": market, "_sel": sel, "_usage": usage, "_weeks": weeks,
            "_slots": RB.roster_slots(rosters), "_values": t, "_flavour": fl}


def build(league: str, class_year: int | None = None) -> dict:
    feed = RB.table()
    b, archived = RB.board_for(class_year)
    classes = {"requested": class_year, "on_feed": feed.class_year, "feed_stage": feed.stage,
               "archived": RB.archived_classes()}
    if not feed.rookies and not b.rookies:
        return {"available": False, "reason": "no_board", "words": NO_BOARD_WORDS, "league_id": league, "classes": classes,
                "source": _source(feed)}
    if not b.rookies:
        return {"available": False, "reason": "class_not_available", "league_id": league, "class_year": class_year,
                "classes": classes, "words": NO_CLASS_WORDS.format(feed=feed.class_year, year=class_year), "source": _source(feed)}
    real = not refleague.is_reference(league)
    lg: dict = {}
    if not real:
        name, rosters, names = refleague.label(league), [], {}
    else:
        cl = A.sleeper()
        lg = D._od(cl.league, league)
        rosters = D._od(cl.rosters, league)
        users = D._od(cl.users, league)
        names = A.team_names(rosters, users)
        name = str(lg.get("name") or f"League {league}")
    owner, why = (None, None) if not real else RB.owner_map(rosters)
    parts = _league_parts(league, b, rosters, names, lg) if real else None
    rows = []
    for r in b.rookies:
        lab, reason = RB.availability(r, owner) if real else (None, None)
        if lab == "data_unavailable":
            reason = why
        rid = owner.get(r.sleeper_id or "") if owner else None
        d = RB.rookie_dict(r)
        d.update(rostered_by_roster_id=rid, rostered_by_team=names.get(rid, {}).get("team_name") if rid else None,
                 yours=False, availability=lab, availability_reason=reason,
                 availability_words=_availability_words(lab, reason),
                 original_selection=None, roster_slot=None, usage=None, stage=None, stage_label=None, value=None)
        if parts is not None:
            sid = r.sleeper_id or ""
            d["original_selection"] = parts["_sel"].get(sid)
            d["roster_slot"] = parts["_slots"].get(sid) if lab == "rostered" else None
            u = parts["_usage"].get(sid) if parts["lineups"]["available"] else None
            d["usage"] = u
            # a stage only for a rostered rookie, and only when the lineups can carry it
            d["stage"] = RB.development_stage(u, parts["_weeks"]) if lab == "rostered" else None
            d["stage_label"] = STAGE_LABELS.get(d["stage"] or "")
            p = parts["_values"].by_fp.get(r.fp_id) if r.fp_id else None
            d["value"] = p.value(parts["_flavour"]) if p is not None else None
        rows.append(d)
    by_pos = {p: sum(1 for r in b.rookies if r.position == p) for p in RB.POSITIONS}
    # eligibility: the league's own starting slots each position can fill (its roster settings, in their order)
    starting = list(dict.fromkeys(lg.get("roster_positions") or [])) if real else []
    slots_by_pos = ({p: [s_ for s_ in starting if p in (LU.slot_eligibility(s_) or ())] for p in RB.POSITIONS}
                    if starting else None)
    counts = counts_by_pos = None
    if real:
        counts = RB.availability_counts(x["availability"] for x in rows)
        counts["mine"] = None                                  # the viewer's, a subset of rostered: set per request
        counts_by_pos = {p: RB.availability_counts(x["availability"] for x in rows if x["position"] == p) for p in RB.POSITIONS}
        for c in counts_by_pos.values():
            c["mine"] = None
    class_words = (f"the {b.class_year} class" if b.class_year else "the class on the page")
    kind = KIND_WORDS.get(b.stage or "", "rookies")
    return {"available": True, "league_id": league, "league_name": name, "position": "ALL",
            "league_format": LEAGUE_TYPES.get(int((lg.get("settings") or {}).get("type") or 0)) if real else None,
            "class_year": b.class_year, "stage": b.stage, "stage_words": STAGE_WORDS.get(b.stage or "", ""),
            "class_words": class_words, "class_title": f"{b.class_year} {kind}" if b.class_year else "Rookies",
            "archived": archived, "classes": classes, "fa_share": b.fa_share,
            # the list is the source's one rookie list; the league's scoring is named beside it, not applied to it
            "board": {"common_source": True, "format_specific": False, "page": RB.SOURCE["page"], "ecr_type": RB.ECR_TYPE,
                      "words": BOARD_WORDS, "league_scoring_label": A.scoring_label(lg) if real else refleague.label(league),
                      "rank_words": dict(RANK_WORDS)},
            "rows": rows, "total": len(rows), "n_rookies": len(b.rookies), "by_position": by_pos,
            "unmapped": b.unmapped, "rostered": counts["rostered"] if counts and owner is not None else None,
            "ownership": real,
            # ownership is this league's and says so: the screen shows it only for the league it asked about
            "ownership_league": {"league_id": league, "league_name": name} if real else None,
            "ownership_readable": owner is not None if real else None,
            "ownership_unreadable_words": RB.NO_ROSTERS_WORDS.get(why or "") if real and owner is None else None,
            "counts": counts, "counts_by_position": counts_by_pos,
            "eligible_slots": slots_by_pos,
            "availability_words": dict(RB.AVAILABILITY_WORDS),
            "selections": parts["selections"] if parts else None, "lineups": parts["lineups"] if parts else None,
            "market": parts["market"] if parts else None, "action_labels": dict(ACTION_LABELS) if real else None,
            "source": _source(b), "you": None}


def answer(league: str, position: str | None = None, team: int | None = None, class_year: int | None = None) -> dict:
    """One build per (league, class) holds the whole class; the position and the viewer's team are applied to a copy."""
    cy = _class_year(class_year)
    key = (league.strip().lower(), cy)
    out = _cache.get(key)
    if out is None:
        t0 = time.perf_counter()
        out = build(league, cy)
        out["on_demand"] = {"seconds": round(time.perf_counter() - t0, 3)}
        _cache.put(key, out)
    if not out.get("available"):
        return out
    pos = _position(position)
    if team is not None and not out.get("ownership"):
        raise NotFound("a reference league has no teams")
    if team is None and pos == "ALL":
        return out
    out = copy.deepcopy(out)
    if team is not None:
        for r in out["rows"]:
            r["yours"] = r.get("rostered_by_roster_id") == int(team)
        mine = [r for r in out["rows"] if r["yours"]]              # the whole class: "yours" never depends on a filter
        out["you"] = {"roster_id": int(team), "rookies": mine, "n": len(mine)}
        if out.get("counts"):
            out["counts"]["mine"] = len(mine)                      # ⊂ rostered: a row is yours only through its owner
            for p, c in (out.get("counts_by_position") or {}).items():
                c["mine"] = sum(1 for r in mine if r["position"] == p)
    if pos != "ALL":
        out["rows"] = [r for r in out["rows"] if r["position"] == pos]
        out["position"], out["total"] = pos, len(out["rows"])
    return out


def clear() -> None:
    _cache.clear()


@router.get(PATH)
def rookies(league: str, response: Response, position: str | None = None, team: int | None = None,
            class_year: int | None = None):
    return _json(answer(league, position, team, class_year), response)
