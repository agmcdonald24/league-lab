"""One spelling of an NFL team code (pure; no database).

The warehouse, the marts and the API speak nflverse's codes (``LA`` = the Rams, ``JAX``, ``WAS``, ``LV``, ``LAC``).
Every other source is translated where its data enters: Sleeper's directory writes ``LAR``, DynastyProcess ``LAR`` and
``JAC``, the DFS sites and MFL their own. A screen or a server-rendered page shows ``team_label`` (``LAR`` reads better
than ``LA`` beside ``LAC``; web/src/lib/theme.ts ``teamLabel`` is the same rule)."""

from __future__ import annotations

ALIASES = {"JAC": "JAX", "LAR": "LA", "WSH": "WAS", "OAK": "LV", "LVR": "LV", "SD": "LAC", "STL": "LA",
           "ARZ": "ARI", "BLT": "BAL", "CLV": "CLE", "HST": "HOU", "KCC": "KC", "NOS": "NO", "NEP": "NE",
           "GBP": "GB", "TBB": "TB", "SFO": "SF", "NOR": "NO", "NWE": "NE", "GNB": "GB", "TAM": "TB", "KAN": "KC",
           "SFX": "SF"}
NFL_TEAMS = frozenset({"ARI", "ATL", "BAL", "BUF", "CAR", "CHI", "CIN", "CLE", "DAL", "DEN", "DET", "GB", "HOU", "IND",
                       "JAX", "KC", "LA", "LAC", "LV", "MIA", "MIN", "NE", "NO", "NYG", "NYJ", "PHI", "PIT", "SEA",
                       "SF", "TB", "TEN", "WAS"})
# nflverse's weekly roster status of a player the club let go: released, retired, taken off the practice squad.
# (DEV, the practice squad, and RES, a reserve list, are still on the team.)
OFF_ROSTER = frozenset({"CUT", "RET", "TRC"})


def spell(t: str | None) -> str | None:
    """A code in nflverse's spelling; one that is no NFL team (``FA``) comes back as it is, None stays None."""
    if not isinstance(t, str) or not t.strip():
        return None
    s = t.strip().upper()
    return ALIASES.get(s, s)


def team_code(t: str | None) -> str | None:
    """``spell``, or None when it is not an NFL team."""
    s = spell(t)
    return s if s in NFL_TEAMS else None


def team_label(t: str | None) -> str | None:
    """The code to show: nflverse's, but ``LAR`` for the Rams."""
    s = spell(t)
    return "LAR" if s == "LA" else s
