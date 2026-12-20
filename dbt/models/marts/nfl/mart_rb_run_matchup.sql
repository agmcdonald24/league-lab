{{ config(post_hook="analyze {{ this }}", indexes=[{'columns': ['season', 'target_week', 'game_id', 'offense', 'window_key'], 'unique': True}, {'columns': ['season', 'target_week']}]) }}
-- rm1.0 (Build B, Run matchup): the two perspectives of every scheduled regular-season game, as known before its week.
-- One row per season x target week x game x offensive team x window (last6 | season): the offense's RB carries
-- (`off_*`, mart_rb_run_unit_window side offense) beside what the opposing defense allowed on RB carries (`def_*`, side
-- defense), the league baseline (`league_*`), the cutoff (the target week's first kickoff) and the source dates
-- (when each feed was last loaded). Team units are joined by team and game; player usage is attached apart (the API),
-- so one team observation is never repeated per player. Week 1 (no game yet) and any unit with no game before the
-- cutoff keep the row with `off_games` / `def_games` 0 and NULL sums: unavailable, never 0.
with games as (
    select g.season, g.week as target_week, g.game_id, g.kickoff_at, g.home_team, g.away_team
    from {{ ref('dim_game') }} as g
    where g.season_type = 'REG'
),

perspectives as (
    select season, target_week, game_id, kickoff_at, home_team as offense, away_team as defense, true as offense_is_home from games
    union all
    select season, target_week, game_id, kickoff_at, away_team as offense, home_team as defense, false from games
),

windows as (
    select 'last6' as window_key union all select 'season'
),

cutoffs as (
    select season, week as target_week, min(kickoff_at) as cutoff
    from {{ ref('dim_game') }} where season_type = 'REG' group by 1, 2
),

u as (
    select * from {{ ref('mart_rb_run_unit_window') }}
),

src as (       -- when each feed was last loaded (the raw tables' fetch stamps), per season
    select season, max(_fetched_at) as pbp_loaded_at from {{ source('raw', 'nfl_pbp') }} group by 1
),

src_pfr as (
    select season, max(_fetched_at) as pfr_loaded_at, max(week) as pfr_last_week
    from {{ source('raw', 'nfl_pfr_advstats_rush') }} group by 1
)

select
    p.season, p.target_week, p.game_id, p.offense, p.defense, w.window_key,
    p.offense_is_home, p.kickoff_at, c.cutoff,
    s.pbp_loaded_at, sp.pfr_loaded_at, sp.pfr_last_week,
    -- the offense's RB carries
    coalesce(o.games, 0) as off_games, o.games_missing_pbp as off_games_missing_pbp, o.games_missing_pfr as off_games_missing_pfr,
    o.first_week as off_first_week, o.last_week as off_last_week, o.last_game_id as off_last_game_id,
    o.last_game_date as off_last_game_date,
    o.carries as off_carries, o.stuffs as off_stuffs, o.epa_carries as off_epa_carries, o.successes as off_successes,
    o.short_yardage_att as off_short_yardage_att, o.short_yardage_conv as off_short_yardage_conv,
    o.inside_carries as off_inside_carries, o.inside_stuffs as off_inside_stuffs,
    o.outside_carries as off_outside_carries, o.outside_stuffs as off_outside_stuffs,
    o.covered_carries as off_covered_carries, o.pfr_carries as off_pfr_carries, o.pfr_ybc as off_pfr_ybc,
    o.pfr_coverage as off_pfr_coverage, o.pfr_carry_mismatch_player_games as off_pfr_carry_mismatch_player_games,
    -- what the opposing defense allowed on RB carries
    coalesce(d.games, 0) as def_games, d.games_missing_pbp as def_games_missing_pbp, d.games_missing_pfr as def_games_missing_pfr,
    d.first_week as def_first_week, d.last_week as def_last_week, d.last_game_id as def_last_game_id,
    d.last_game_date as def_last_game_date,
    d.carries as def_carries, d.stuffs as def_stuffs, d.epa_carries as def_epa_carries, d.successes as def_successes,
    d.short_yardage_att as def_short_yardage_att, d.short_yardage_conv as def_short_yardage_conv,
    d.inside_carries as def_inside_carries, d.inside_stuffs as def_inside_stuffs,
    d.outside_carries as def_outside_carries, d.outside_stuffs as def_outside_stuffs,
    d.covered_carries as def_covered_carries, d.pfr_carries as def_pfr_carries, d.pfr_ybc as def_pfr_ybc,
    d.pfr_coverage as def_pfr_coverage, d.pfr_carry_mismatch_player_games as def_pfr_carry_mismatch_player_games,
    -- RB receiving the defense allowed (descriptive: the "receiving points allowed" explanation, never the call)
    d.rb_targets as def_rb_targets, d.rb_receptions as def_rb_receptions, d.rb_rec_yards as def_rb_rec_yards,
    d.rb_rec_tds as def_rb_rec_tds,
    -- the league before the cutoff
    coalesce(o.league_carries, d.league_carries) as league_carries,
    coalesce(o.league_stuffs, d.league_stuffs) as league_stuffs,
    coalesce(o.league_epa_carries, d.league_epa_carries) as league_epa_carries,
    coalesce(o.league_successes, d.league_successes) as league_successes,
    coalesce(o.league_short_yardage_att, d.league_short_yardage_att) as league_short_yardage_att,
    coalesce(o.league_short_yardage_conv, d.league_short_yardage_conv) as league_short_yardage_conv,
    coalesce(o.league_inside_carries, d.league_inside_carries) as league_inside_carries,
    coalesce(o.league_inside_stuffs, d.league_inside_stuffs) as league_inside_stuffs,
    coalesce(o.league_outside_carries, d.league_outside_carries) as league_outside_carries,
    coalesce(o.league_outside_stuffs, d.league_outside_stuffs) as league_outside_stuffs,
    coalesce(o.league_pfr_carries, d.league_pfr_carries) as league_pfr_carries,
    coalesce(o.league_pfr_ybc, d.league_pfr_ybc) as league_pfr_ybc,
    coalesce(o.league_team_games, d.league_team_games) as league_team_games,
    coalesce(o.league_rb_receptions, d.league_rb_receptions) as league_rb_receptions,
    coalesce(o.league_rb_rec_yards, d.league_rb_rec_yards) as league_rb_rec_yards,
    coalesce(o.league_rb_rec_tds, d.league_rb_rec_tds) as league_rb_rec_tds
from perspectives as p
cross join windows as w
left join cutoffs as c on c.season = p.season and c.target_week = p.target_week
left join u as o on o.season = p.season and o.target_week = p.target_week and o.team = p.offense
                and o.side = 'offense' and o.window_key = w.window_key
left join u as d on d.season = p.season and d.target_week = p.target_week and d.team = p.defense
                and d.side = 'defense' and d.window_key = w.window_key
left join src as s on s.season = p.season
left join src_pfr as sp on sp.season = p.season
