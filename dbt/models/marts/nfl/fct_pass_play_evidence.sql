{{ config(indexes=[
    {'columns': ['game_id', 'play_id'], 'unique': True},
    {'columns': ['season', 'posteam', 'week']},
    {'columns': ['season', 'defteam', 'week']},
    {'columns': ['receiver_player_id', 'season']},
    {'columns': ['season', 'week']},
]) }}
-- MX-2 (docs/PLAY_EVIDENCE.md, px1.0): one row per dropback (fct_play.is_dropback: pass attempt, sack or scramble on a
-- real play; regular season and postseason; no two-point tries, no nullified plays), with the defense's credits counted
-- and FTN's charting beside it. Grain (game_id, play_id).
--   is_hit_or_sack  sack or recorded QB hit: ONE play however many defenders were credited (a sack is nearly always a
--                   recorded hit too, so the two are never added)
--   is_deep         target with air_yards >= 20; NULL when the target's air yards are unknown; false off a target
--   is_explosive    completion gaining 20 or more
--   rush_bucket     'three_or_fewer' | 'four' | 'five_plus'; NULL with no FTN row or no rusher count
--   is_blitz        n_blitzers > 0; NULL when uncharted. Independent of rush_bucket (a blitz can still send four)
--   qb_fault        on a sack: 'qb_fault' | 'not_flagged' | 'uncharted' (no FTN row, or the row carries no flag);
--                   'not_applicable' on anything else. Three states, never a boolean
-- FTN lags the play-by-play inside a season: every FTN column is NULL when has_ftn is false (unknown is not false).
-- Nothing here charges a blocker or assigns a receiver to a defender.
with p as (
    select * from {{ ref('fct_play') }} where is_dropback
),

credits as (
    select game_id, play_id,
           count(*) filter (where role in ('sack', 'half_sack') and gsis_id is not null) as n_sack_credits,
           count(*) filter (where role = 'qb_hit')                                       as n_qb_hit_credits,
           count(*) filter (where role = 'pass_defense')                                 as n_pass_defense_credits
    from {{ ref('bridge_play_defender') }}
    where not is_no_play
    group by 1, 2
),

c as (
    select * from {{ ref('stg_nflverse__ftn_charting') }}
)

select
    p.game_id, p.play_id, p.season, p.season_type, p.week, p.game_date, p.posteam, p.defteam,
    p.qtr, p.clock, p.down, p.ydstogo, p.description,
    p.qb_player_id, p.receiver_player_id,
    p.is_sack,
    p.is_qb_hit,
    p.is_sack or p.is_qb_hit                                               as is_hit_or_sack,
    p.is_scramble,
    p.is_target,
    coalesce(p.is_complete, false)                                         as is_complete,
    coalesce(p.is_interception, false)                                     as is_interception,
    p.air_yards, p.yards_gained, p.pass_location, p.cpoe, p.epa,
    case when not p.is_target then false
         when p.air_yards is null then null
         else p.air_yards >= 20 end                                        as is_deep,
    coalesce(p.is_complete and p.yards_gained >= 20, false)                as is_explosive,
    coalesce(k.n_sack_credits, 0)::int                                     as n_sack_credits,
    coalesce(k.n_qb_hit_credits, 0)::int                                   as n_qb_hit_credits,
    coalesce(k.n_pass_defense_credits, 0)::int                             as n_pass_defense_credits,
    c.game_id is not null                                                  as has_ftn,
    c.n_pass_rushers,
    c.n_blitzers,
    case when c.n_pass_rushers is null or c.n_pass_rushers = 0 then null   -- FTN's 0 is "not counted": some are sacks
         when c.n_pass_rushers <= 3 then 'three_or_fewer'
         when c.n_pass_rushers = 4 then 'four'
         else 'five_plus' end                                              as rush_bucket,
    c.n_blitzers > 0                                                       as is_blitz,
    case when not p.is_sack then 'not_applicable'
         when c.game_id is null or c.is_qb_fault_sack is null then 'uncharted'
         when c.is_qb_fault_sack then 'qb_fault'
         else 'not_flagged' end                                            as qb_fault,
    c.is_play_action, c.is_screen_pass, c.is_qb_out_of_pocket, c.is_throw_away, c.is_catchable_ball,
    c.is_contested_ball, c.is_drop, c.is_motion, c.read_thrown,
    c.charted_at,
    p.source_fetched_at
from p
left join credits as k on k.game_id = p.game_id and k.play_id = p.play_id
left join c on c.game_id = p.game_id and c.play_id = p.play_id
