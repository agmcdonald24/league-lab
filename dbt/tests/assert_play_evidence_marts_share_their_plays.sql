-- MX-2 (docs/PLAY_EVIDENCE.md): the marts and the coverage report count the same plays, week by week:
--   targets          mart_pass_defense_deep_game  = fct_play.is_target (with a defense)   = the coverage report's
--   dropbacks/sacks  mart_pass_rush_game          = the coverage report's
--   designed rushes  mart_run_direction_game      = the coverage report's
--   credited plays   mart_defender_pressure_game's player sums can exceed the team's plays (two players on a play) but
--                    its interception plays, one player each, equal the report's
with cov as (
    select season, season_type, week, dropbacks, sack_plays, targets, designed_rushes, interception_plays
    from {{ ref('mart_play_evidence_coverage') }}
),

rush as (
    select season, season_type, week, sum(dropbacks) as dropbacks, sum(sack_plays) as sack_plays
    from {{ ref('mart_pass_rush_game') }} group by 1, 2, 3
),

deep as (
    select season, season_type, week, sum(targets) as targets from {{ ref('mart_pass_defense_deep_game') }} group by 1, 2, 3
),

plays as (
    select season, season_type, week, count(*) filter (where is_target) as targets from {{ ref('fct_play') }} group by 1, 2, 3
),

runs as (
    select season, season_type, week, sum(attempts) as designed_rushes from {{ ref('mart_run_direction_game') }} group by 1, 2, 3
),

ints as (
    select season, season_type, week, sum(interception_plays) as interception_plays
    from {{ ref('mart_defender_pressure_game') }} group by 1, 2, 3
)

select c.season, c.season_type, c.week, c.dropbacks, r.dropbacks as rush_dropbacks, c.sack_plays, r.sack_plays as rush_sack_plays,
       c.targets, d.targets as deep_targets, p.targets as play_targets, c.designed_rushes, n.designed_rushes as direction_rushes,
       c.interception_plays, i.interception_plays as defender_interception_plays
from cov as c
left join rush as r using (season, season_type, week)
left join deep as d using (season, season_type, week)
left join plays as p using (season, season_type, week)
left join runs as n using (season, season_type, week)
left join ints as i using (season, season_type, week)
where c.dropbacks <> coalesce(r.dropbacks, 0) or c.sack_plays <> coalesce(r.sack_plays, 0)
   or c.targets <> coalesce(d.targets, 0) or c.targets <> coalesce(p.targets, 0)
   or c.designed_rushes <> coalesce(n.designed_rushes, 0)
   or c.interception_plays <> coalesce(i.interception_plays, 0)
