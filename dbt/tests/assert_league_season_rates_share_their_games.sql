-- AGENTS.md rule 4 on mart_league_player_season: ppg is the points of the games he played over those games, and expected +
-- difference is his own average over the same games (played, with an expected value) that both are taken over.
with games as (
    select league_id, gsis_id, season,
           round(sum(points) filter (where played) / nullif(count(*) filter (where played), 0), 2) as ppg,
           avg(points) filter (where played and expected_known and position in ('QB', 'RB', 'WR', 'TE')) as actual_same_games,
           count(*) filter (where played and expected_known and position in ('QB', 'RB', 'WR', 'TE')) as n
    from {{ ref('fct_player_game_league') }}
    where season_type = 'REG'
    group by 1, 2, 3
)

select s.league_id, s.gsis_id, s.season, s.ppg, g.ppg as ppg_expected, s.expected_per_game, s.diff_per_game, g.actual_same_games
from {{ ref('mart_league_player_season') }} as s
join games as g using (league_id, gsis_id, season)
where s.ppg is distinct from g.ppg
   or (g.n > 0 and coalesce(abs(s.expected_per_game + s.diff_per_game - g.actual_same_games) > 0.011, true))
