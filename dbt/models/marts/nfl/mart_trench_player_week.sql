{{ config(indexes=[{'columns': ['season', 'week']}, {'columns': ['gsis_id', 'season']}]) }}
-- TR-1 (docs/TRENCHES.md): where each lineman, linebacker and running back stands for each regular-season week, the raw
-- words kept apart: the roster file's status and code, the report's designation, practice participation. Grain
-- (season, week, gsis_id). The API resolves them in one order (league_lab.trenches.resolve_status).
--   roster_*        his newest weekly roster row at or before this week. on_newest_file = false: his team has published
--                   a newer file without him (he is no longer there); a team on its bye keeps its last file
--   INA             the game-day inactive list: nflverse fills it once the game is played
--   on_report       he has a row on this week's official report; its absence says nothing until the team has one
--                   (mart_trench_game.report_rows)
with weeks as (
    select distinct season, week from {{ ref('dim_game') }}
    where season_type = 'REG' and season >= {{ var('trench_seasons_start', 2025) }}
),

files as (
    select distinct season, team, week from {{ ref('int_player_week_team') }}
    where season_type = 'REG' and season >= {{ var('trench_seasons_start', 2025) }}
),

roster as (
    select distinct on (w.season, w.week, r.gsis_id)
           w.season, w.week, r.gsis_id, r.week as roster_week, r.team as roster_team, r.position, r.depth_chart_position,
           r.roster_status, r.roster_status_detail
    from weeks as w
    join {{ ref('int_player_week_team') }} as r on r.season = w.season and r.week <= w.week and r.season_type = 'REG'
    where r.position in ('OL', 'DL', 'LB', 'RB')
    order by w.season, w.week, r.gsis_id, r.week desc
),

newest as (
    select w.season, w.week, f.team, max(f.week) as file_week
    from weeks as w join files as f on f.season = w.season and f.week <= w.week
    group by 1, 2, 3
),

inj as (
    select gsis_id, season, week, {{ kd_team('team') }} as report_team, position,
           case when report_status in ('Out', 'Doubtful', 'Questionable') then report_status end as report_status,
           case when practice_status ilike 'Did Not%' then 'DNP' when practice_status ilike 'Limited%' then 'Limited'
                when practice_status ilike 'Full%' then 'Full' end as practice_status,
           coalesce(report_primary_injury, practice_primary_injury) as injury
    from {{ ref('stg_nflverse__injuries') }}
    where game_type = 'REG' and season >= {{ var('trench_seasons_start', 2025) }}
)

select
    r.season, r.week, r.gsis_id, p.display_name as player_name, p.espn_id::text as espn_id, d.headshot_url,
    r.position, r.depth_chart_position, r.roster_team, r.roster_week, r.roster_status, r.roster_status_detail,
    r.roster_week = n.file_week                as on_newest_file,
    i.gsis_id is not null                      as on_report,
    i.report_team, i.report_status, i.practice_status, i.injury
from roster as r
left join newest as n on n.season = r.season and n.week = r.week and n.team = r.roster_team
left join inj as i on i.gsis_id = r.gsis_id and i.season = r.season and i.week = r.week
left join {{ ref('stg_nflverse__players') }} as p on p.gsis_id = r.gsis_id
left join {{ ref('dim_player') }} as d on d.gsis_id = r.gsis_id
