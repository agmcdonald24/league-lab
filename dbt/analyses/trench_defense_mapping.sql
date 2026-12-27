-- TR-1: defensive snaps mapped to one gsis id, per completed team-game, from the schedule (a game with no snap file at
-- all is a row with NULLs, not a missing row). Read-only; `dbt compile --select trench_defense_mapping`, then run it.
with ids as (
    select pfr_id, count(distinct gsis_id) as matches from {{ ref('int_pfr_gsis_map') }} group by pfr_id
),

mapped as (
    select s.game_id, s.team,
           sum(s.defense_snaps)                                                     as defender_player_snaps,
           sum(case when ids.matches = 1 then s.defense_snaps else 0 end)           as mapped_player_snaps,
           max(s.source_fetched_at)                                                 as last_fetch
    from {{ ref('stg_nflverse__snap_counts') }} as s
    left join ids on ids.pfr_id = s.pfr_player_id
    where s.season >= {{ var('trench_seasons_start', 2025) }} and s.game_type = 'REG' and s.defense_snaps > 0
    group by 1, 2
)

select g.season, g.week, g.game_id, g.team, m.defender_player_snaps, m.mapped_player_snaps,
       round(100.0 * m.mapped_player_snaps / nullif(m.defender_player_snaps, 0), 1) as mapped_pct, m.last_fetch
from {{ ref('mart_trench_game') }} as g
left join mapped as m on m.game_id = g.game_id and m.team = g.team
where g.is_final
order by g.season desc, g.week desc, mapped_pct nulls first
