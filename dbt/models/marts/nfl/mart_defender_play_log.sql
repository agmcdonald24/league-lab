{{ config(indexes=[
    {'columns': ['game_id', 'play_id', 'role', 'slot'], 'unique': True},
    {'columns': ['defender_id', 'season']},
    {'columns': ['target_id', 'season']},
    {'columns': ['season', 'defense', 'week']},
    {'columns': ['season', 'offense', 'week']},
    {'columns': ['season', 'week']},
]) }}
-- MX-2 / MX-3 (docs/PLAY_EVIDENCE.md, px1.0): the readable log of the defense's credited plays. One row per credit on a
-- play that is not nullified; grain (game_id, play_id, role, slot), as bridge_play_defender. A sack play with nobody
-- credited keeps its row (defender_id NULL). Names and positions come from dim_player by gsis id, never by name.
--   target_id   the receiver the pass was thrown to (NULL on a sack or a throw with no named target). The credited
--               defender may have tipped the ball or arrived in help: he is NOT shown as the man covering
--   qb_fault    on a sack: 'qb_fault' | 'not_flagged' | 'uncharted'; 'not_applicable' on anything else
--   has_ftn     false = FTN has not charted the play yet: n_pass_rushers / n_blitzers / is_contested_ball /
--               is_catchable_ball are NULL (unknown), never false
-- No column charges a blocker or assigns a receiver to a defender.
with b as (
    select * from {{ ref('bridge_play_defender') }} where not is_no_play
),

c as (
    select game_id, play_id, n_pass_rushers, n_blitzers, is_qb_fault_sack, is_contested_ball, is_catchable_ball
    from {{ ref('stg_nflverse__ftn_charting') }}
)

select
    b.game_id, b.play_id,
    p.season, p.season_type, p.week, p.game_date,
    p.posteam                                                              as offense,
    p.defteam                                                              as defense,
    p.qtr, p.clock, p.down, p.ydstogo, p.description,
    b.role, b.slot, b.credit,
    b.gsis_id                                                              as defender_id,
    dd.player_name                                                         as defender_name,
    dd.position                                                            as defender_position,
    p.receiver_player_id                                                   as target_id,
    dt.player_name                                                         as target_name,
    dt.position                                                            as target_position,
    p.qb_player_id                                                         as qb_id,
    dq.player_name                                                         as qb_name,
    coalesce(p.is_complete, false)                                         as is_complete,
    coalesce(p.is_interception, false)                                     as is_interception,
    p.is_sack,
    p.air_yards, p.pass_location, p.yards_gained,
    c.game_id is not null                                                  as has_ftn,
    c.n_pass_rushers,
    c.n_blitzers,
    case when not p.is_sack then 'not_applicable'
         when c.game_id is null or c.is_qb_fault_sack is null then 'uncharted'
         when c.is_qb_fault_sack then 'qb_fault'
         else 'not_flagged' end                                            as qb_fault,
    c.is_contested_ball,
    c.is_catchable_ball,
    p.source_fetched_at
from b
join {{ ref('fct_play') }} as p on p.game_id = b.game_id and p.play_id = b.play_id
left join c on c.game_id = b.game_id and c.play_id = b.play_id
left join {{ ref('dim_player') }} as dd on dd.gsis_id = b.gsis_id
left join {{ ref('dim_player') }} as dt on dt.gsis_id = p.receiver_player_id
left join {{ ref('dim_player') }} as dq on dq.gsis_id = p.qb_player_id
