"""The last week a league plays: where every season-long number of a league stops (owner decision, 2026-12-26).

A week after the league's final counts for nobody in it, so the waiver engine, the Trade Finder's lineups and market,
the trade calculator, Team analysis and the drop reasons stop at the league's own final - the week
``mart_player_ros_projection`` ("Rest of season") already stops at. A league whose final is week 17 keeps week 17.

* a house league: ``mart_player_ros_projection.last_week``; once that mart holds no rows (the final is played) the same
  rule from ``dim_league_season`` (playoff start + rounds - 1, one week per round);
* any other league: ``anyleague.ros_window`` on the provider's settings;
* not known (no playoff start): None = no cap, the schedule's last week as before.

``mart_league_roster_horizon`` applies the same rule in SQL. Pages without a league (the free calculator, the reference
rankings) are not capped: there is no final to stop at.
"""
from __future__ import annotations

from typing import Any

NO_CAP = 99          # a week no season has: "to the end of the schedule"

# params (league_id,)
LAST_WEEK_SQL = """select coalesce(
           (select max(r.last_week) from analytics.mart_player_ros_projection as r where r.league_id = l.league_id),
           nullif(l.playoff_week_start, 0) - 1 + ceil(ln(greatest(coalesce(l.playoff_teams, 2), 2)) / ln(2))::integer
       ) as last_week
from analytics.dim_league_season as l where l.league_id = %s"""


def cap(last_week: Any) -> int:
    """The last week to count: the league's final, or NO_CAP when it is not known."""
    if last_week is None or last_week != last_week:
        return NO_CAP
    return int(last_week)


def is_over(week: Any, last_week: Any) -> bool:
    """The league has played its final: the week to decide is after it."""
    return week is not None and int(week) > cap(last_week)


def over_words(last_week: Any) -> str:
    """Why there is nothing ahead, once a league is over while the NFL still plays."""
    return f"This league's season is over: its final was week {int(last_week)}."
