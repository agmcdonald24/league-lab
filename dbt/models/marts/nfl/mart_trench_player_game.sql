{{ config(indexes=[{'columns': ['season', 'week']}, {'columns': ['game_id', 'team']}]) }}
-- TR-1 (docs/TRENCHES.md): who played on the line, on defense and in the backfield, per completed regular-season game.
-- Grain (game_id, team, gsis_id). Team is the team he played that game for (a traded player keeps his old games there).
--   offense_snaps / defense_snaps   nflverse snap counts through the PFR id map (int_pfr_gsis_map: one player per id);
--                                   special-teams snaps are not here. NULL = no snap row, never 0
--   rushes / rz_rushes              his designed rushes (mart_trench_game's definition) and those snapped inside the 20
-- Offensive line = the snap file's position (T, G, C, OL) or the week's roster position OL. The unmapped snaps of a game
-- are counted on mart_trench_game, not dropped in silence.
with snaps as (
    select s.game_id, s.season, s.week, s.team, m.gsis_id, s.player_name, s.position as snap_position,
           s.offense_snaps, s.defense_snaps
    from {{ ref('stg_nflverse__snap_counts') }} as s
    join {{ ref('int_pfr_gsis_map') }} as m on m.pfr_id = s.pfr_player_id
    where s.game_type = 'REG' and s.season >= {{ var('trench_seasons_start', 2025) }}
),

rushes as (
    select p.game_id, p.posteam as team, p.rusher_player_id as gsis_id, p.season, p.week,
           count(*) as rushes, count(*) filter (where p.yardline_100 <= 20) as rz_rushes
    from {{ ref('fct_play') }} as p
    where p.season_type = 'REG' and p.season >= {{ var('trench_seasons_start', 2025) }}
      and p.is_rush_attempt and not p.is_scramble and not p.is_kneel and not p.is_no_play and not p.is_two_point
      and p.rusher_player_id is not null and p.posteam is not null
    group by 1, 2, 3, 4, 5
),

joined as (
    select coalesce(s.season, r.season) as season, coalesce(s.week, r.week) as week, coalesce(s.game_id, r.game_id) as game_id,
           coalesce(s.team, r.team) as team, coalesce(s.gsis_id, r.gsis_id) as gsis_id, s.player_name, s.snap_position,
           s.offense_snaps, s.defense_snaps, r.rushes, r.rz_rushes
    from snaps as s
    full join rushes as r on r.game_id = s.game_id and r.gsis_id = s.gsis_id and r.team = s.team
)

select
    j.season, j.week, j.game_id, j.team, j.gsis_id,
    coalesce(p.display_name, j.player_name)      as player_name,
    j.snap_position,
    w.position                                   as roster_position,
    w.depth_chart_position,
    case when coalesce(j.offense_snaps, 0) > 0 and (j.snap_position in ('T', 'G', 'C', 'OL') or w.position = 'OL') then 'OL'
         when coalesce(j.defense_snaps, 0) > 0 then 'DEF'
         else 'RB' end                           as unit,
    j.offense_snaps, j.defense_snaps,
    coalesce(j.rushes, 0)                        as rushes,
    coalesce(j.rz_rushes, 0)                     as rz_rushes
from joined as j
left join {{ ref('stg_nflverse__players') }} as p on p.gsis_id = j.gsis_id
left join {{ ref('int_player_week_team') }} as w on w.gsis_id = j.gsis_id and w.season = j.season and w.week = j.week
where (coalesce(j.offense_snaps, 0) > 0 and (j.snap_position in ('T', 'G', 'C', 'OL') or w.position = 'OL'))
   or coalesce(j.defense_snaps, 0) > 0
   or coalesce(w.position, j.snap_position, p.position) in ('RB', 'HB', 'FB')
