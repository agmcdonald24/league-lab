{{ config(post_hook="analyze {{ this }}", indexes=[{'columns': ['season', 'week', 'team'], 'unique': True}]) }}
-- rm1.0 (Build B, Run matchup): the coverage log by source, week and team — what the Run matchup could read, and the
-- reconciliation of its eligible carries to the official RB totals. One row per final game x offense (regular season
-- and postseason; a bye is no row).
--
--   official_rb_carries   nflverse weekly `carries` of the team's players who were RBs on the game's date (the same
--                         position rule as int_rb_eligible_carry); NULL when the weekly stats have no row for the team
--   eligible_carries      int_rb_eligible_carry, eligible
--   rb_kneels, rb_scrambles, rb_other_excluded   official rush attempts by RBs that are not eligible carries
--   reconciliation_gap    official_rb_carries - (eligible + rb_kneels + rb_scrambles + rb_other_excluded); 0 expected
--   unmapped_plays        rush attempts whose rusher has no game-date position (reported, never guessed)
--   pfr_*                 the PFR feed: published for the game, RB player-games covered, carries covered, coverage
with tg as (
    select * from {{ ref('fct_rb_run_team_game') }}
),

roster as (
    select gsis_id, season, week, position from {{ ref('int_player_week_team') }}
),

official as (
    select s.game_id, s.team,
           sum(s.carries) filter (where coalesce(case when r.position in ('RB', 'FB') then 'RB' else r.position end,
                                                 s.position_group) = 'RB') as official_rb_carries
    from {{ ref('stg_nflverse__player_stats_week') }} as s
    left join roster as r on r.gsis_id = s.gsis_id and r.season = s.season and r.week = s.week
    group by 1, 2
),

plays as (
    select game_id, offense,
           count(*) filter (where exclusion_reason = 'kneel' and position_group = 'RB')            as rb_kneels,
           count(*) filter (where exclusion_reason = 'scramble' and position_group = 'RB')         as rb_scrambles,
           count(*) filter (where exclusion_reason = 'not_rush_attempt' and position_group = 'RB') as rb_not_rush_attempt,
           count(*) filter (where exclusion_reason = 'unmapped_position')                          as unmapped_plays,
           count(*) filter (where exclusion_reason = 'non_rb')                                     as non_rb_rushes,
           count(*) filter (where exclusion_reason = 'no_play')                                    as no_plays,
           count(*) filter (where exclusion_reason = 'two_point')                                  as two_point_rushes
    from {{ ref('int_rb_eligible_carry') }}
    group by 1, 2
)

select
    t.season,
    t.season_type,
    t.week,
    t.game_id,
    t.offense                                                               as team,
    t.defense                                                               as opponent,
    t.has_pbp,
    t.carries                                                               as eligible_carries,
    o.official_rb_carries,
    coalesce(p.rb_kneels, 0)                                                as rb_kneels,
    coalesce(p.rb_scrambles, 0)                                             as rb_scrambles,
    coalesce(p.rb_not_rush_attempt, 0)                                      as rb_not_rush_attempt,
    o.official_rb_carries - (t.carries + coalesce(p.rb_kneels, 0) + coalesce(p.rb_scrambles, 0))
                                                                            as reconciliation_gap,
    coalesce(p.unmapped_plays, 0)                                           as unmapped_plays,
    coalesce(p.non_rb_rushes, 0)                                            as non_rb_rushes,
    coalesce(p.no_plays, 0)                                                 as no_plays,
    coalesce(p.two_point_rushes, 0)                                         as two_point_rushes,
    t.roster_team_mismatch_carries,
    t.pfr_game_published,
    t.rb_player_games,
    t.pfr_player_games,
    t.covered_carries,
    t.covered_carries::numeric / nullif(t.carries, 0)                       as pfr_coverage,
    t.pfr_carry_mismatch_player_games,
    t.pfr_carry_mismatch_carries,
    t.pfr_opponent_unverified,
    t.pfr_unmapped_rows_in_game
from tg as t
left join official as o on o.game_id = t.game_id and o.team = t.offense
left join plays as p on p.game_id = t.game_id and p.offense = t.offense
