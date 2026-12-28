{{ config(indexes=[
    {'columns': ['game_id', 'defteam', 'pass_location'], 'unique': True},
    {'columns': ['season', 'defteam', 'week']},
    {'columns': ['season', 'week']},
]) }}
-- MX-2 (docs/PLAY_EVIDENCE.md, px1.0): the targets a defense faced, by recorded pass location, with the deep ones apart.
-- Grain (game_id, defteam, pass_location); pass_location 'left' | 'middle' | 'right', 'unknown' when not recorded.
--   deep target            air_yards >= 20, over targets whose air yards are known (air_known)
--   deep_cpoe_sum / _n     completion % over expected (nflfastR) summed over the deep targets that carry it, and how many
--   explosive_completions  completions gaining 20 or more, whatever the depth of the throw
-- Team numbers, not any one defender's; an incompletion says nothing about why the throw missed.
select
    game_id, defteam,
    coalesce(pass_location, 'unknown')                                     as pass_location,
    posteam, season, season_type, week,
    count(*)::int                                                          as targets,
    count(air_yards)::int                                                  as air_known,
    (count(*) filter (where is_deep))::int                                 as deep_targets,
    (count(*) filter (where is_deep and is_complete))::int                 as deep_completions,
    sum(cpoe) filter (where is_deep)                                       as deep_cpoe_sum,
    (count(cpoe) filter (where is_deep))::int                              as deep_cpoe_n,
    (count(*) filter (where is_complete))::int                             as completions,
    (count(*) filter (where is_explosive))::int                            as explosive_completions
from {{ ref('fct_pass_play_evidence') }}
where is_target and defteam is not null
group by 1, 2, 3, 4, 5, 6, 7
