{{ config(indexes=[{'columns': ['season', 'season_type', 'week'], 'unique': True}]) }}
-- MX-2 (docs/PLAY_EVIDENCE.md, px1.0): the coverage report by source and week. Grain (season, season_type, week).
--   plays / no_plays                 every play-by-play row / the nullified ones (kept, in no other count here)
--   dropbacks_ftn / _rushers_known   dropbacks with an FTN row / with FTN's rusher count: what the charted rates stand on
--   sack_plays_uncredited            sack plays on which the play-by-play credits nobody
--   designed_rushes_located          designed rushes (TR-1's definition) with a recorded direction
--   pfr_defender_rows                PFR advanced-defense rows loaded for the week (mapped to a player or not)
--   pbp_fetched_at / ftn_charted_at  when the play-by-play was fetched / the newest FTN pull among the week's plays
with plays as (
    select p.season, p.season_type, p.week,
           count(distinct p.game_id)                                               as games,
           count(*)                                                                as plays,
           count(*) filter (where p.is_no_play)                                    as no_plays,
           count(*) filter (where p.is_no_play and p.has_penalty)                  as no_plays_with_penalty,
           count(*) filter (where p.is_qb_hit)                                     as qb_hit_plays,
           count(*) filter (where not p.is_no_play and (p.pass_defense_1_player_id is not null
                                                        or p.pass_defense_2_player_id is not null)) as pass_defense_plays,
           count(*) filter (where not p.is_no_play and p.interception_player_id is not null)        as interception_plays,
           count(*) filter (where p.is_rush_attempt and not p.is_scramble and not p.is_kneel
                                  and not p.is_no_play and not p.is_two_point and p.posteam is not null) as designed_rushes,
           count(*) filter (where p.is_rush_attempt and not p.is_scramble and not p.is_kneel
                                  and not p.is_no_play and not p.is_two_point and p.posteam is not null
                                  and (p.run_location = 'middle'
                                       or (p.run_location in ('left', 'right') and p.run_gap in ('end', 'tackle', 'guard')))) as designed_rushes_located,
           max(p.source_fetched_at)                                                as pbp_fetched_at
    from {{ ref('fct_play') }} as p
    group by 1, 2, 3
),

dropbacks as (
    select season, season_type, week,
           count(*)                                              as dropbacks,
           count(*) filter (where has_ftn)                       as dropbacks_ftn,
           count(*) filter (where rush_bucket is not null)       as dropbacks_rushers_known,
           count(*) filter (where is_sack)                       as sack_plays,
           count(*) filter (where is_sack and n_sack_credits = 0) as sack_plays_uncredited,
           count(*) filter (where is_sack and has_ftn)           as sack_plays_ftn,
           count(*) filter (where is_target)                     as targets,
           count(*) filter (where is_target and air_yards is not null) as targets_air_known,
           max(charted_at)                                       as ftn_charted_at
    from {{ ref('fct_pass_play_evidence') }}
    group by 1, 2, 3
),

pfr as (
    select season, season_type, week, count(*) as pfr_defender_rows
    from {{ ref('stg_nflverse__pfr_advstats_def') }}
    group by 1, 2, 3
)

select
    p.season, p.season_type, p.week,
    p.games::int                                   as games,
    p.plays::int                                   as plays,
    p.no_plays::int                                as no_plays,
    p.no_plays_with_penalty::int                   as no_plays_with_penalty,
    coalesce(d.dropbacks, 0)::int                  as dropbacks,
    coalesce(d.dropbacks_ftn, 0)::int              as dropbacks_ftn,
    coalesce(d.dropbacks_rushers_known, 0)::int    as dropbacks_rushers_known,
    coalesce(d.sack_plays, 0)::int                 as sack_plays,
    coalesce(d.sack_plays_uncredited, 0)::int      as sack_plays_uncredited,
    coalesce(d.sack_plays_ftn, 0)::int             as sack_plays_ftn,
    p.qb_hit_plays::int                            as qb_hit_plays,
    p.pass_defense_plays::int                      as pass_defense_plays,
    p.interception_plays::int                      as interception_plays,
    coalesce(d.targets, 0)::int                    as targets,
    coalesce(d.targets_air_known, 0)::int          as targets_air_known,
    p.designed_rushes::int                         as designed_rushes,
    p.designed_rushes_located::int                 as designed_rushes_located,
    coalesce(f.pfr_defender_rows, 0)::int          as pfr_defender_rows,
    p.pbp_fetched_at,
    d.ftn_charted_at
from plays as p
left join dropbacks as d on d.season = p.season and d.season_type = p.season_type and d.week = p.week
left join pfr as f on f.season = p.season and f.season_type = p.season_type and f.week = p.week
