{{ config(indexes=[
    {'columns': ['game_id', 'play_id', 'role', 'slot'], 'unique': True},
    {'columns': ['gsis_id', 'season']},
    {'columns': ['season', 'team']},
]) }}
-- MX-2 (docs/PLAY_EVIDENCE.md, px1.0): the defense's credited roles on a play. One row per (game_id, play_id, role, slot).
-- Offense actors stay in bridge_play_actor.
--   role    'sack' (one player, full credit) | 'half_sack' | 'qb_hit' | 'pass_defense' | 'interception'
--   slot    1 or 2: the play-by-play's own order
--   gsis_id the credited player; NULL only on a sack play with nobody credited (one 'sack' row, slot 1: the play is
--           kept, nobody is named)
--   credit  1.0, or 0.5 for 'half_sack': the credit over a sack play's sack / half_sack rows sums to 1.0
-- A player can hold two roles on a play (a sack and its QB hit; a pass defense and its interception): two rows.
-- A nullified play's rows are kept with is_no_play and are in no count. This is who was CREDITED with the event: it
-- never says which blocker was beaten or which defender was covering, and no column here does.
with p as (
    select game_id, play_id, season, season_type, week, defteam, is_no_play, is_sack,
           sack_player_id, half_sack_1_player_id, half_sack_2_player_id, qb_hit_1_player_id, qb_hit_2_player_id,
           pass_defense_1_player_id, pass_defense_2_player_id, interception_player_id
    from {{ ref('fct_play') }}
),

roles as (
    select game_id, play_id, season, season_type, week, defteam, is_no_play,
           'sack' as role, 1 as slot, sack_player_id as gsis_id, 1.0::numeric(3, 1) as credit
    from p
    -- a credited sack, or a sack play on which the play-by-play credits nobody (team sack, QB ran out of bounds)
    where sack_player_id is not null
       or (is_sack and half_sack_1_player_id is null and half_sack_2_player_id is null)
    union all
    select game_id, play_id, season, season_type, week, defteam, is_no_play, 'half_sack', 1, half_sack_1_player_id, 0.5
    from p where half_sack_1_player_id is not null
    union all
    select game_id, play_id, season, season_type, week, defteam, is_no_play, 'half_sack', 2, half_sack_2_player_id, 0.5
    from p where half_sack_2_player_id is not null
    union all
    select game_id, play_id, season, season_type, week, defteam, is_no_play, 'qb_hit', 1, qb_hit_1_player_id, 1.0
    from p where qb_hit_1_player_id is not null
    union all
    select game_id, play_id, season, season_type, week, defteam, is_no_play, 'qb_hit', 2, qb_hit_2_player_id, 1.0
    from p where qb_hit_2_player_id is not null
    union all
    select game_id, play_id, season, season_type, week, defteam, is_no_play, 'pass_defense', 1, pass_defense_1_player_id, 1.0
    from p where pass_defense_1_player_id is not null
    union all
    select game_id, play_id, season, season_type, week, defteam, is_no_play, 'pass_defense', 2, pass_defense_2_player_id, 1.0
    from p where pass_defense_2_player_id is not null
    union all
    select game_id, play_id, season, season_type, week, defteam, is_no_play, 'interception', 1, interception_player_id, 1.0
    from p where interception_player_id is not null
)

select game_id, play_id, season, season_type, week, defteam as team, role, slot, gsis_id, credit, is_no_play
from roles
