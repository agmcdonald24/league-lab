-- MX-2 (docs/PLAY_EVIDENCE.md): "designed rush" is ONE definition. mart_run_direction_game's attempts, summed over ball
-- carriers and directions, equal mart_trench_game's rush_n (TR-1) for every team x completed regular-season game both
-- marts hold, with the same known-EPA, EPA > 0, known-yards and stopped counts.
with d as (
    select game_id, posteam as team,
           sum(attempts) as rush_n, sum(epa_known) as rush_epa_n, sum(epa_positive) as rush_success_n,
           sum(yards_known) as rush_yards_n, sum(stopped) as rush_stuff_n
    from {{ ref('mart_run_direction_game') }}
    group by 1, 2
)

select t.game_id, t.team, t.rush_n, d.rush_n as direction_rush_n, t.rush_success_n, d.rush_success_n as direction_success_n,
       t.rush_stuff_n, d.rush_stuff_n as direction_stuff_n
from {{ ref('mart_trench_game') }} as t
left join d on d.game_id = t.game_id and d.team = t.team
where t.rush_n is not null
  and (t.rush_n <> coalesce(d.rush_n, 0) or t.rush_epa_n <> coalesce(d.rush_epa_n, 0)
       or t.rush_success_n <> coalesce(d.rush_success_n, 0) or t.rush_yards_n <> coalesce(d.rush_yards_n, 0)
       or t.rush_stuff_n <> coalesce(d.rush_stuff_n, 0))
