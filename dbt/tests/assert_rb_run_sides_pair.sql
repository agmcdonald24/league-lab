-- rm1.0 (Build B): the offense's eligible RB carry count in a game equals its opponent's defense count for the same
-- game. Counted twice, independently, from the play table — grouped by the offense, and grouped by the defense (then
-- matched to the team-game row whose defense it is) — and both compared with fct_rb_run_team_game. A row is a failure.
with by_offense as (
    select game_id, offense, count(*) as n from {{ ref('int_rb_eligible_carry') }} where is_eligible group by 1, 2
),

by_defense as (
    select game_id, defense, count(*) as n from {{ ref('int_rb_eligible_carry') }} where is_eligible group by 1, 2
)

select t.game_id, t.offense, t.defense, t.carries, o.n as offense_count, d.n as defense_count
from {{ ref('fct_rb_run_team_game') }} as t
left join by_offense as o on o.game_id = t.game_id and o.offense = t.offense
left join by_defense as d on d.game_id = t.game_id and d.defense = t.defense
where t.has_pbp and (coalesce(o.n, 0) <> t.carries or coalesce(d.n, 0) <> t.carries)
