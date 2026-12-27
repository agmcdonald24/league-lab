{{ config(indexes=[{'columns': ['season', 'week']}, {'columns': ['game_id', 'team']}]) }}
-- TR-1 (docs/TRENCHES.md): the depth chart each team had before each of its regular-season games: linemen, the front
-- seven and running backs. Grain (game_id, team, player_key).
--
-- As of the kickoff, never later: a game reads its team's newest snapshot published BEFORE its kickoff (a game to come:
-- the newest there is). int_depth_chart_current is not used: it is one chart per team, and a past game would read
-- today's. `slots` keeps every listing he has ("LT:1|RT:2", the listed order after the colon); `base` is the defense's
-- listed front. A listed player without a gsis id takes the one player with his ESPN id, else stays as `espn:<id>`
-- (shown by name, never joined to snaps), so a missing id cannot promote his backup.
with games as (
    select game_id, season, week, kickoff_at, home_team as team from {{ ref('dim_game') }}
    where season_type = 'REG' and season >= {{ var('trench_seasons_start', 2025) }} and kickoff_at is not null
    union all
    select game_id, season, week, kickoff_at, away_team from {{ ref('dim_game') }}
    where season_type = 'REG' and season >= {{ var('trench_seasons_start', 2025) }} and kickoff_at is not null
),

snapshots as materialized (
    select distinct season, team, dt, dt::timestamptz as snapshot_at
    from {{ source('raw', 'nfl_depth_charts') }}
),

asof as materialized (
    select g.game_id, g.season, g.week, g.team, s.dt, s.snapshot_at
    from games as g
    cross join lateral (
        select x.dt, x.snapshot_at from snapshots as x
        where x.season = g.season and x.team = g.team and x.snapshot_at < g.kickoff_at
        order by x.snapshot_at desc limit 1
    ) as s
),

by_espn as (
    select espn_id::text as espn_id, min(gsis_id) as gsis_id
    from {{ ref('stg_nflverse__players') }}
    where espn_id is not null
    group by 1 having count(distinct gsis_id) = 1
),

listed as (
    select a.game_id, a.season, a.week, a.team, a.snapshot_at,
           coalesce(d.gsis_id, e.gsis_id, 'espn:' || d.espn_id) as player_key,
           d.player_name, d.espn_id::text as espn_id, d.pos_abb, d.pos_rank, d.pos_grp
    from asof as a
    join {{ source('raw', 'nfl_depth_charts') }} as d on d.season = a.season and d.team = a.team and d.dt = a.dt
    left join by_espn as e on d.gsis_id is null and e.espn_id = d.espn_id::text
    where d.pos_abb in ('LT', 'LG', 'C', 'RG', 'RT', 'LDE', 'RDE', 'LDT', 'RDT', 'NT', 'SLB', 'WLB', 'MLB', 'LILB', 'RILB',
                        'LCB', 'RCB', 'NB', 'FS', 'SS', 'RB', 'FB')
      and coalesce(d.pos_grp, '') <> 'Special Teams'
      and coalesce(d.gsis_id, d.espn_id::text) is not null
)

select
    season, week, game_id, team, player_key, max(player_name) as player_name, max(espn_id) as espn_id,
    max(snapshot_at)                                                                     as chart_at,
    string_agg(distinct pos_abb || ':' || pos_rank, '|' order by pos_abb || ':' || pos_rank) as slots,
    max(case when pos_grp ilike '%4-3%' then '4-3' when pos_grp ilike '%3-4%' then '3-4' end) as base
from listed
group by season, week, game_id, team, player_key
