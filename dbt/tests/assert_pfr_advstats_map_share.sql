-- The broken-map guard for Pro Football Reference's weekly rows (2026-11-30; replaces the `error_if='>25'` row count of
-- assert_pfr_advstats_rows_map_to_gsis, which grew with the season and stopped the nightly from 2026-11-25 at 26 rows
-- of ~4,400, 0.6%, nothing broken). A broken analytics.player_id_map leaves most rows unmapped; a few players the
-- Sleeper-side map has not picked up leave well under 1%. One row (a failure) when, in the newest season, more than
-- 25 rows AND more than 5% of the rows have no mapped gsis id: the floor keeps week 1's small sample from tripping it,
-- the share keeps a long season from tripping it. The unmapped rows themselves: assert_pfr_advstats_rows_map_to_gsis.
with pfr as (
    select pfr_player_id, season from {{ ref('stg_nflverse__pfr_advstats_rec') }}
    union all
    select pfr_player_id, season from {{ ref('stg_nflverse__pfr_advstats_rush') }}
    union all
    select pfr_player_id, season from {{ ref('stg_nflverse__pfr_advstats_pass') }}
),
newest as (
    select p.pfr_player_id, m.gsis_id
    from pfr as p
    left join {{ ref('player_id_map') }} as m on m.pfr_id = p.pfr_player_id
    where p.season = (select max(season) from pfr)
),
counts as (
    select count(*) as season_rows, count(*) filter (where gsis_id is null) as unmapped_rows
    from newest
)
select season_rows, unmapped_rows, round(100.0 * unmapped_rows / nullif(season_rows, 0), 2) as unmapped_pct
from counts
where unmapped_rows > 25 and unmapped_rows > 0.05 * season_rows
