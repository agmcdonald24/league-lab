{{ config(post_hook="analyze {{ this }}", indexes=[{'columns': ['season', 'target_week', 'gsis_id', 'team', 'window_key'], 'unique': True}, {'columns': ['season', 'target_week', 'team']}]) }}
-- rm1.0 (Build B, Run matchup): "Player role" — a running back's recent share of his team's eligible RB carries, kept
-- apart from the team's Run matchup (attached per player by the API; the team units are never repeated per player).
-- One row per season x target week x team x player with an eligible carry in the team's window games x window
-- (last6 | season, the same games as mart_rb_run_unit_window's offense rows: the team's final regular-season games
-- before the target week's first kickoff, newest six or all).
-- The denominator is independent: the team's eligible RB carries in those games (fct_rb_run_team_game), never the sum
-- of the player rows. A traded player's carries count only in the games of the team the row names (his old team's
-- games are that team's rows). Targets are his targets in the same games (fct_play.is_target, receiver = him, his team
-- on offense); short yardage = his eligible carries with 1-2 to go over the team's.
with tg as (
    select * from {{ ref('fct_rb_run_team_game') }} where season_type = 'REG' and has_pbp
),

targets as (
    select season, week as target_week, min(kickoff_at) as cutoff
    from {{ ref('dim_game') }} where season_type = 'REG' group by 1, 2
),

ranked as (
    select t.target_week, g.*,
           row_number() over (partition by g.season, t.target_week, g.offense order by g.kickoff_at desc, g.game_id desc) as recency
    from targets as t
    join tg as g on g.season = t.season and g.week < t.target_week and g.kickoff_at < t.cutoff
),

windows as materialized (
    select 'last6' as window_key, * from ranked where recency <= 6
    union all
    select 'season', * from ranked
),

team_tot as (
    select season, target_week, offense as team, window_key, count(*) as team_games, sum(carries) as team_carries,
           sum(short_yardage_att) as team_short_yardage_att
    from windows group by 1, 2, 3, 4
),

carry_pg as (
    select game_id, offense, gsis_id, count(*) as carries, count(*) filter (where is_short_yardage) as short_yardage_carries,
           count(*) filter (where is_stuff) as stuffs
    from {{ ref('int_rb_eligible_carry') }} where is_eligible
    group by 1, 2, 3
),

target_pg as (
    select game_id, posteam as offense, receiver_player_id as gsis_id, count(*) as targets
    from {{ ref('fct_play') }} where is_target and season_type = 'REG'
    group by 1, 2, 3
),

backs as (               -- who carried for a team this season (the rows: a back with a carry in the window)
    select distinct offense, gsis_id from carry_pg
),

pg as (                  -- one row per player-game: his eligible carries and his targets in that game
    select game_id, offense, gsis_id, sum(carries) as carries, sum(short_yardage_carries) as short_yardage_carries,
           sum(stuffs) as stuffs, sum(targets) as targets
    from (
        select game_id, offense, gsis_id, carries, short_yardage_carries, stuffs, 0 as targets from carry_pg
        union all
        select t.game_id, t.offense, t.gsis_id, 0, 0, 0, t.targets
        from target_pg as t join backs as b on b.offense = t.offense and b.gsis_id = t.gsis_id
    ) as x
    group by 1, 2, 3
),

player as (
    select w.season, w.target_week, w.offense as team, w.window_key, c.gsis_id,
           count(*) filter (where c.carries > 0)                as games_with_carry,
           sum(c.carries)                                      as carries,
           sum(c.short_yardage_carries)                        as short_yardage_carries,
           sum(c.stuffs)                                       as stuffs,
           sum(c.targets)                                      as targets,
           max(w.week) filter (where c.carries > 0)            as last_week_with_carry
    from windows as w
    join pg as c on c.game_id = w.game_id and c.offense = w.offense
    group by 1, 2, 3, 4, 5
    having sum(c.carries) > 0
)

select
    p.season, p.target_week, p.team, p.window_key, p.gsis_id,
    p.games_with_carry, p.carries, p.short_yardage_carries, p.stuffs, p.last_week_with_carry,
    p.targets,
    tt.team_games, tt.team_carries, tt.team_short_yardage_att,
    p.carries::numeric / nullif(tt.team_carries, 0)                         as carry_share,
    p.short_yardage_carries::numeric / nullif(tt.team_short_yardage_att, 0) as short_yardage_share
from player as p
join team_tot as tt on tt.season = p.season and tt.target_week = p.target_week and tt.team = p.team
                   and tt.window_key = p.window_key
