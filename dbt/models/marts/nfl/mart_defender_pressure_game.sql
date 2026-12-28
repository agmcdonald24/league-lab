{{ config(indexes=[
    {'columns': ['gsis_id', 'game_id'], 'unique': True},
    {'columns': ['season', 'team', 'week']},
    {'columns': ['gsis_id', 'season']},
    {'columns': ['season', 'week']},
]) }}
-- MX-2 (docs/PLAY_EVIDENCE.md, px1.0): one row per defender x game with either a PFR advanced-defense row or a
-- play-by-play credit. Grain (gsis_id, game_id). Two sources kept apart, never blended:
--   pfr_*          Pro-Football-Reference's charted pressures / hurries / QB hits / sacks / times blitzed. NULL where PFR
--                  has no row for him in the game (has_pfr false): unknown, not zero. PFR ids go through int_pfr_gsis_map
--                  (a PFR row whose id maps to no single player cannot be keyed and is not here)
--   sack_credit    the play-by-play's sack credit (a half sack is 0.5); sack_plays / qb_hit_plays / pass_defense_plays /
--                  interception_plays = distinct plays he was credited on (0 when he has none: the play-by-play of a
--                  loaded game is complete)
--   defense_snaps  PFR snap counts; NULL when he has no snap row
-- Pressures can be credited to more than one player on a play, so they do not add up to the team's. There is no
-- pressure RATE: nobody publishes pass-rush snaps.
with credits as (
    select b.gsis_id, b.game_id,
           max(b.season)                                                               as season,
           max(b.season_type)                                                          as season_type,
           max(b.week)                                                                 as week,
           max(b.team)                                                                 as team,
           sum(b.credit) filter (where b.role in ('sack', 'half_sack'))                as sack_credit,
           count(distinct b.play_id) filter (where b.role in ('sack', 'half_sack'))    as sack_plays,
           count(distinct b.play_id) filter (where b.role = 'qb_hit')                  as qb_hit_plays,
           count(distinct b.play_id) filter (where b.role = 'pass_defense')            as pass_defense_plays,
           count(distinct b.play_id) filter (where b.role = 'interception')            as interception_plays
    from {{ ref('bridge_play_defender') }} as b
    where b.gsis_id is not null and not b.is_no_play
    group by 1, 2
),

pfr as (
    select m.gsis_id, d.game_id, d.season, d.season_type, d.week, d.team, d.opponent,
           d.def_pressures, d.def_times_hurried, d.def_times_hitqb, d.def_sacks, d.def_times_blitzed
    from {{ ref('stg_nflverse__pfr_advstats_def') }} as d
    join {{ ref('int_pfr_gsis_map') }} as m on m.pfr_id = d.pfr_player_id
),

snaps as (
    select m.gsis_id, s.game_id, sum(s.defense_snaps)::int as defense_snaps
    from {{ ref('stg_nflverse__snap_counts') }} as s
    join {{ ref('int_pfr_gsis_map') }} as m on m.pfr_id = s.pfr_player_id
    group by 1, 2
),

keys as (
    select gsis_id, game_id from credits
    union
    select gsis_id, game_id from pfr
)

select
    k.gsis_id, k.game_id,
    g.season, g.season_type, g.week,
    coalesce(c.team, f.team)                                               as team,
    case coalesce(c.team, f.team) when g.home_team then g.away_team
                                  when g.away_team then g.home_team end    as opponent,
    p.player_name,
    p.position,
    f.def_pressures                                                        as pfr_pressures,
    f.def_times_hurried                                                    as pfr_hurries,
    f.def_times_hitqb                                                      as pfr_qb_hits,
    f.def_sacks                                                            as pfr_sacks,
    f.def_times_blitzed                                                    as pfr_times_blitzed,
    coalesce(c.sack_credit, 0)::numeric(4, 1)                              as sack_credit,
    coalesce(c.sack_plays, 0)::int                                         as sack_plays,
    coalesce(c.qb_hit_plays, 0)::int                                       as qb_hit_plays,
    coalesce(c.pass_defense_plays, 0)::int                                 as pass_defense_plays,
    coalesce(c.interception_plays, 0)::int                                 as interception_plays,
    s.defense_snaps,
    f.gsis_id is not null                                                  as has_pfr
from keys as k
join {{ ref('dim_game') }} as g on g.game_id = k.game_id
left join credits as c on c.gsis_id = k.gsis_id and c.game_id = k.game_id
left join pfr as f on f.gsis_id = k.gsis_id and f.game_id = k.game_id
left join snaps as s on s.gsis_id = k.gsis_id and s.game_id = k.game_id
left join {{ ref('dim_player') }} as p on p.gsis_id = k.gsis_id
