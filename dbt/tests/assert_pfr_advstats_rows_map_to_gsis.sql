-- IM-1 (Wave I-M): Pro Football Reference's weekly rows reach mart_player_game_advanced only through
-- analytics.player_id_map (PFR id -> gsis id; never by name). The rows of the newest season whose PFR id has no mapped
-- gsis id are listed here (they are not in the mart). On the IM-1 clone, 2026 weeks 1-4: 7 rows, 3 players.
-- Warn only (2026-11-30): this counts player-games, so a few unmapped players add a row every week they play
-- (22 rows in week 11, 26 in week 12) and the old `error_if='>25'` stopped the nightly from 2026-11-25 with nothing
-- broken. The broken-map guard is assert_pfr_advstats_map_share (a share of the season's rows, not a count).
{{ config(severity='warn') }}
with pfr as (
    select 'rec' as file, pfr_player_id, pfr_player_name, game_id, season from {{ ref('stg_nflverse__pfr_advstats_rec') }}
    union all
    select 'rush', pfr_player_id, pfr_player_name, game_id, season from {{ ref('stg_nflverse__pfr_advstats_rush') }}
    union all
    select 'pass', pfr_player_id, pfr_player_name, game_id, season from {{ ref('stg_nflverse__pfr_advstats_pass') }}
)
select p.file, p.pfr_player_id, p.pfr_player_name, p.game_id
from pfr as p
left join {{ ref('player_id_map') }} as m on m.pfr_id = p.pfr_player_id
where m.gsis_id is null and p.season = (select max(season) from pfr)
