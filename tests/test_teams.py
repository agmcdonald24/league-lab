"""One spelling of a team code (league_lab.teams)."""

from league_lab import teams as T


def test_every_source_spells_a_team_one_way():
    assert T.team_code("LAR") == T.team_code("la") == T.team_code("STL") == "LA" and T.team_code("JAC") == "JAX"
    assert T.team_code("FA") is None and T.spell("FA") == "FA" and T.spell(None) is None and T.team_code("") is None
    assert all(T.team_code(t) == t for t in T.NFL_TEAMS) and set(T.ALIASES.values()) <= T.NFL_TEAMS
    assert T.team_label("LA") == T.team_label("LAR") == "LAR" and T.team_label("LAC") == "LAC" and T.team_label(None) is None
