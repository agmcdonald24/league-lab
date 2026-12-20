"""ISAF Week & Team (2026-12-20): ONE lineup recommendation for My Week and Team.

The live Week 15 review found My Week starting Wallace at FLEX (Gordon questionable: the injury tiebreak) while Team's
"Recommended" view, the roster's projected best lineup (`role == "starter"`), started Gordon. The two answered different
questions under one word. Now:

* **Submitted** — the provider's lineup (`/api/team` `submitted`, `/api/my-week` `recommended.rows[].now_in`).
* **Recommended** — My Week's recommendation (`myweek.recommend`: the best lineup with the calls applied, placed
  legally), computed once per (league, team) by the My Week answer and read here by Team. Never rebuilt in a browser.
* **Highest projection** — the mathematical maximum over playable players (the roster's `role == "starter"`, the
  forecast's lineup), kept apart in a disclosure.

`week_answer` is the whole GET /api/my-week answer (moved here from main.py so Team can read the same one); it is held
for ``TTL_S`` seconds, so a manager going from Week to Team sees the same recommendation under the same `as_of`.
"""
from __future__ import annotations

import logging
import os

from league_lab import memo

TTL_S = float(os.environ.get("LEAGUE_LAB_WEEK_SHARE_TTL_S", "90"))
_answers = memo.region("week_answers", ttl=TTL_S, max_entries=256, published=True)
log = logging.getLogger(__name__)


def clear() -> None:
    _answers.clear()


def week_answer(league: str, team: int, source: str | None = None) -> dict:
    """GET /api/my-week's answer (both paths), held ``TTL_S`` seconds per (league, team, path)."""
    from . import league_gate as LG
    from . import main, myweek, ondemand
    from . import sleeper_lean as SL
    on_demand = source == "sleeper" or not myweek.known_league(league)
    key = (str(league), int(team), on_demand)
    hit = _answers.get(key) if TTL_S > 0 else None
    if hit is not None:
        return hit
    if on_demand:
        ans = SL.apply(LG.with_lineup(main.why_market_rows(ondemand.my_week(league, team), league, house=False)), league,
                       house=False)
    else:
        ans = SL.apply(LG.with_lineup(main.why_market_rows(myweek.my_week(league, team), league, house=True)), league,
                       house=True)
    if TTL_S > 0:
        _answers.put(key, ans)
    return ans


def summary(ans: dict | None) -> dict:
    """The shared recommendation as Team reads it: {available, as_of, week, rows: [{key, gsis_id, slot}], totals,
    counts, words}. `available` False (with `why`) when My Week has no recommendation for this team."""
    rec = (ans or {}).get("recommended") if isinstance(ans, dict) else None
    if not rec or not rec.get("rows"):
        return {"available": False, "why": (ans or {}).get("notice") or "No recommended lineup for this week yet.",
                "as_of": None, "rows": [], "totals": None, "counts": None}
    rows = [{"key": r.get("key"), "gsis_id": r.get("gsis_id"), "slot": r.get("slot"),
             "check_first": bool(r.get("check_first"))} for r in rec["rows"] if r.get("key") and r.get("player_name")]
    return {"available": True, "as_of": rec.get("as_of"), "week": ans.get("week"), "rows": rows,
            "totals": rec.get("totals"), "counts": rec.get("counts"), "words": rec.get("words")}


def for_team(league: str, team: int, source: str | None = None) -> dict:
    """The recommendation for Team, never its failure: unavailable (Team then labels its lineup Highest projection)."""
    try:
        return summary(week_answer(league, team, source))
    except Exception as exc:  # noqa: BLE001 - Team never fails for the shared recommendation
        log.warning("lineup_share.for_team failed: %s", exc, exc_info=True)
        return {"available": False, "why": "The recommended lineup is not available right now.", "as_of": None,
                "rows": [], "totals": None, "counts": None}


def mark_roster(roster: list[dict], share: dict) -> None:
    """Each Team roster row: `recommended` (True / False; None when unavailable), `recommended_slot`, `highest` (the
    roster's own projected best lineup: role starter)."""
    by = {str(r["key"]): r for r in share.get("rows") or []}
    for x in roster:
        x["highest"] = x.get("role") == "starter"
        if not share.get("available"):
            x["recommended"], x["recommended_slot"] = None, None
            continue
        k = x.get("sleeper_id")
        hit = by.get(str(k)) if k is not None else None
        x["recommended"] = hit is not None
        x["recommended_slot"] = hit.get("slot") if hit else None
