{{ config(indexes=[{'columns': ['gsis_id', 'game_id'], 'unique': True}, {'columns': ['season', 'season_type']}]) }}
-- SCT-2: a receiver's game split by the defense's man / zone label, one row per WR / TE / RB / FB x game with
-- participation. Numerators and their own denominators only; the rates are divided in the API over the window.
--
-- * The label (nflverse participation, defense_man_zone_type) is the whole defense's call on the play. It does not say
--   who covered him. A dropback without a label is counted in unlabelled_routes and in neither side.
-- * routes = dropbacks he was on the field for: the same proxy as fct_player_game.routes_proxy, so man + zone +
--   unlabelled equals it (assert_coverage_routes_sum_to_the_proxy). Presence is not a route.
-- * targets / yards: his targets on labelled dropbacks (two-point tries and no-plays excluded).
-- * Participation is published after the season: the season in play has no rows here.
with plays as (
    select f.game_id, f.play_id, f.receiver_player_id, f.is_target, f.receiving_yards,
           case p.defense_man_zone_type when 'MAN_COVERAGE' then 'man' when 'ZONE_COVERAGE' then 'zone' end as coverage
    from {{ ref('fct_play') }} as f
    join {{ ref('stg_nflverse__pbp_participation') }} as p using (game_id, play_id)
    where not f.is_no_play and f.is_dropback
),

games as (
    select gsis_id, game_id, season, season_type, week, team, position
    from {{ ref('fct_player_game') }}
    where routes_proxy is not null
),

on_field as (
    select b.gsis_id, b.game_id,
           count(*) filter (where p.coverage = 'man')   as man_routes,
           count(*) filter (where p.coverage = 'zone')  as zone_routes,
           count(*) filter (where p.coverage is null)   as unlabelled_routes
    from {{ ref('bridge_play_participation') }} as b
    join plays as p using (game_id, play_id)
    group by 1, 2
),

thrown as (
    select receiver_player_id as gsis_id, game_id,
           count(*) filter (where coverage = 'man')                                            as man_targets,
           coalesce(sum(receiving_yards) filter (where coverage = 'man'), 0)                    as man_yards,
           count(*) filter (where coverage = 'zone')                                           as zone_targets,
           coalesce(sum(receiving_yards) filter (where coverage = 'zone'), 0)                   as zone_yards
    from plays
    where is_target
    group by 1, 2
)

select
    g.gsis_id, g.game_id, g.season, g.season_type, g.week, g.team, g.position,
    coalesce(o.man_routes, 0)::smallint          as man_routes,
    coalesce(t.man_targets, 0)::smallint         as man_targets,
    coalesce(t.man_yards, 0)::smallint           as man_yards,
    coalesce(o.zone_routes, 0)::smallint         as zone_routes,
    coalesce(t.zone_targets, 0)::smallint        as zone_targets,
    coalesce(t.zone_yards, 0)::smallint          as zone_yards,
    coalesce(o.unlabelled_routes, 0)::smallint   as unlabelled_routes
from games as g
left join on_field as o using (gsis_id, game_id)
left join thrown as t using (gsis_id, game_id)
