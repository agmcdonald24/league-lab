{{ config(indexes=[{'columns': ['season', 'week']}, {'columns': ['team', 'season']}]) }}
-- TR-1 (docs/TRENCHES.md): one row per team x scheduled regular-season game, played or not. Grain (game_id, team).
-- The run counts are both sides of one definition; def_* is what this team's defense allowed (the other side's row):
--   designed rush   rush attempt, not a scramble / kneel / nullified play / two-point try, any ball carrier
--   success         EPA > 0, over rushes whose EPA is known;  stuffed = gained <= 0, over rushes with known yards
-- NULL counts = the game is not final or its plays are not loaded (never 0). offense_snaps / defense_snaps: the team's
-- total, from the busiest player's snaps over his share. report_*: the week's official injury report for this team; no
-- row at all (report_rows 0) means it is not published yet, which is not "nobody hurt".
with games as (
    select game_id, season, week, kickoff_at, is_final, home_team as team, away_team as opponent, true as is_home
    from {{ ref('dim_game') }} where season_type = 'REG' and season >= {{ var('trench_seasons_start', 2025) }}
    union all
    select game_id, season, week, kickoff_at, is_final, away_team, home_team, false
    from {{ ref('dim_game') }} where season_type = 'REG' and season >= {{ var('trench_seasons_start', 2025) }}
),

runs as (
    select p.game_id, p.posteam as team,
           count(*)                                             as rush_n,
           count(p.epa)                                         as rush_epa_n,
           count(*) filter (where p.epa > 0)                    as rush_success_n,
           count(p.yards_gained)                                as rush_yards_n,
           count(*) filter (where p.yards_gained <= 0)          as rush_stuff_n,
           count(*) filter (where p.yardline_100 <= 20)         as rz_rush_n
    from {{ ref('fct_play') }} as p
    where p.season_type = 'REG' and p.season >= {{ var('trench_seasons_start', 2025) }}
      and p.is_rush_attempt and not p.is_scramble and not p.is_kneel and not p.is_no_play and not p.is_two_point
      and p.posteam is not null
    group by 1, 2
),

snap_rows as (
    select s.game_id, s.team, s.offense_snaps, s.offense_snap_pct, s.defense_snaps, s.source_fetched_at,
           m.gsis_id is not null as mapped
    from {{ ref('stg_nflverse__snap_counts') }} as s
    left join {{ ref('int_pfr_gsis_map') }} as m on m.pfr_id = s.pfr_player_id
    where s.game_type = 'REG' and s.season >= {{ var('trench_seasons_start', 2025) }}
),

snaps as (
    select game_id, team,
           (array_agg(round(offense_snaps / nullif(offense_snap_pct, 0)) order by offense_snap_pct desc nulls last))[1]::int as offense_snaps,
           sum(defense_snaps)                              as def_player_snaps,
           sum(defense_snaps) filter (where not mapped)    as def_player_snaps_unmapped,
           max(source_fetched_at)                          as snaps_fetched_at
    from snap_rows
    group by 1, 2
),

reports as (
    select season, week, {{ kd_team('team') }} as team, count(*) as report_rows,
           count(*) filter (where report_status in ('Out', 'Doubtful', 'Questionable')) as report_designations,
           max(_fetched_at) as report_fetched_at
    from {{ source('raw', 'nfl_injuries') }}
    where game_type = 'REG' and season >= {{ var('trench_seasons_start', 2025) }}
    group by 1, 2, 3
),

charts as (
    select game_id, team, max(chart_at) as chart_at from {{ ref('mart_trench_chart') }} group by 1, 2
),

rosters as (
    select season, max(source_fetched_at) as roster_fetched_at from {{ ref('stg_nflverse__rosters_weekly') }} group by 1
)

select
    g.season, g.week, g.game_id, g.team, g.opponent, g.is_home, g.kickoff_at, g.is_final,
    o.rush_n, o.rush_epa_n, o.rush_success_n, o.rush_yards_n, o.rush_stuff_n, o.rz_rush_n,
    d.rush_n                     as def_rush_n,
    d.rush_epa_n                 as def_rush_epa_n,
    d.rush_success_n             as def_rush_success_n,
    d.rush_yards_n               as def_rush_yards_n,
    d.rush_stuff_n               as def_rush_stuff_n,
    s.offense_snaps,
    s.def_player_snaps,
    case when s.game_id is not null then coalesce(s.def_player_snaps_unmapped, 0) end as def_player_snaps_unmapped,
    s.snaps_fetched_at,
    c.chart_at,
    coalesce(r.report_rows, 0)          as report_rows,
    coalesce(r.report_designations, 0)  as report_designations,
    r.report_fetched_at,
    ro.roster_fetched_at
from games as g
left join runs as o on g.is_final and o.game_id = g.game_id and o.team = g.team
left join runs as d on g.is_final and d.game_id = g.game_id and d.team = g.opponent
left join snaps as s on s.game_id = g.game_id and s.team = g.team
left join charts as c on c.game_id = g.game_id and c.team = g.team
left join reports as r on r.season = g.season and r.week = g.week and r.team = g.team
left join rosters as ro on ro.season = g.season
