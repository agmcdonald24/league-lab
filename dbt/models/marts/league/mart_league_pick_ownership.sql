-- PR 3 (ISAF Mobile Navigation): who holds each future rookie pick of a dynasty league — the same rule as
-- src/league_lab/pick_ownership.py (the API reads Sleeper on demand; this mart is the database's copy).
-- Grain: league_id x season x round x original_roster_id, for the newest league-season of each dynasty chain.
-- The grid is the league's own settings: the next 3 drafts not yet held (from the league's season while its own draft
-- is still to come, else the next) x draft_rounds x every roster; a cell moves only on a Sleeper traded-pick row.
-- A traded row the grid cannot place (a round past draft_rounds, a roster the league lacks, an unknown owner, two
-- rows for one pick) is kept with is_certain = false and its reason — never guessed. A pick's number in its round comes
-- only from a confirmed order (the season's draft with slot_to_roster_id / draft_order set); otherwise NULL.
with lg as (
    select l.league_id, l.season, l.status, l.draft_rounds
    from {{ ref('stg_sleeper__leagues') }} as l
    join {{ ref('dim_league_season') }} as d using (league_id)
    where l.league_type = 'dynasty' and d.chain_id = l.league_id          -- the newest season of each chain
),

drafts as (
    select * from {{ ref('stg_sleeper__drafts') }}
),

-- rounds: the league's setting, else its newest draft's
rounds as (
    select
        lg.league_id,
        coalesce(lg.draft_rounds, (select d.rounds from drafts as d where d.league_id = lg.league_id
                                   order by d.season desc limit 1)) as rounds
    from lg
),

first_open as (
    select
        lg.league_id,
        case
            when exists (select 1 from drafts as d where d.league_id = lg.league_id and d.season = lg.season and d.status <> 'complete')
                then lg.season
            when not exists (select 1 from drafts as d where d.league_id = lg.league_id and d.season = lg.season)
                 and lg.status in ('pre_draft', 'drafting')
                then lg.season
            else lg.season + 1
        end as first_season
    from lg
),

rosters as (
    select r.league_id, r.roster_id, r.owner_id
    from {{ ref('stg_sleeper__rosters') }} as r
    join lg using (league_id)
),

traded as (
    select t.*, count(*) over (partition by t.league_id, t.season, t.round, t.original_roster_id) as n_rows
    from {{ ref('stg_sleeper__traded_picks') }} as t
    join first_open as f using (league_id)
    where t.season >= f.first_season
),

seasons as (
    select f.league_id, s.season
    from first_open as f
    cross join lateral generate_series(f.first_season, f.first_season + 2) as s(season)
    union
    select league_id, season from traded
),

grid as (
    select s.league_id, s.season, rd.round, r.roster_id as original_roster_id
    from seasons as s
    join rounds as ro on ro.league_id = s.league_id and ro.rounds is not null
    cross join lateral generate_series(1, ro.rounds) as rd(round)
    join rosters as r on r.league_id = s.league_id
),

cells as (
    select
        coalesce(g.league_id, t.league_id)                     as league_id,
        coalesce(g.season, t.season)                           as season,
        coalesce(g.round, t.round)                             as round,
        coalesce(g.original_roster_id, t.original_roster_id)   as original_roster_id,
        g.league_id is not null                                as in_settings,
        t.owner_roster_id, t.previous_owner_roster_id, t.n_rows, t.fetched_at as traded_fetched_at
    from grid as g
    full outer join (select distinct on (league_id, season, round, original_roster_id) * from traded
                     order by league_id, season, round, original_roster_id, fetched_at desc) as t
      on t.league_id = g.league_id and t.season = g.season and t.round = g.round
     and t.original_roster_id = g.original_roster_id
),

-- a confirmed order: slot_to_roster_id, else draft_order (user -> slot) through the rosters' owners
slots as (
    select d.league_id, d.season, d.draft_type, (e.value)::integer as roster_id, (e.key)::integer as slot, d.teams,
           d.reversal_round
    from drafts as d
    cross join lateral jsonb_each_text(case when jsonb_typeof(d.slot_to_roster_id) = 'object' then d.slot_to_roster_id else '{}'::jsonb end) as e
    where e.value ~ '^\d+$'
    union all
    select d.league_id, d.season, d.draft_type, r.roster_id, (e.value)::integer, d.teams, d.reversal_round
    from drafts as d
    cross join lateral jsonb_each_text(case when jsonb_typeof(d.draft_order) = 'object' then d.draft_order else '{}'::jsonb end) as e
    join rosters as r on r.league_id = d.league_id and r.owner_id = e.key
    where e.value ~ '^\d+$'
      and coalesce(jsonb_typeof(d.slot_to_roster_id) = 'object' and d.slot_to_roster_id <> '{}'::jsonb, false) = false
),

members as (
    select league_id, roster_id, team_name from {{ ref('dim_league_member') }}
)

select
    c.league_id,
    c.season,
    c.round,
    c.original_roster_id,
    coalesce(c.owner_roster_id, c.original_roster_id)                          as owner_roster_id,
    c.previous_owner_roster_id,
    coalesce(c.owner_roster_id, c.original_roster_id) <> c.original_roster_id  as is_traded,
    s.slot,
    case
        when s.slot is null then null
        when s.draft_type = 'linear' then s.slot
        when s.draft_type = 'snake' and s.reversal_round = 0
            then case when c.round % 2 = 1 then s.slot else s.teams + 1 - s.slot end
    end                                                                        as pick_in_round,
    case
        when not c.in_settings then false
        when c.owner_roster_id is not null and c.owner_roster_id not in (select roster_id from rosters as r where r.league_id = c.league_id) then false
        when coalesce(c.n_rows, 1) > 1 then false
        else true
    end                                                                        as is_certain,
    case
        when not c.in_settings then 'outside_settings'
        when c.owner_roster_id is not null and c.owner_roster_id not in (select roster_id from rosters as r where r.league_id = c.league_id) then 'unknown_owner'
        when coalesce(c.n_rows, 1) > 1 then 'conflict'
    end                                                                        as uncertain_reason,
    mo.team_name                                                               as original_team_name,
    mc.team_name                                                               as owner_team_name,
    c.traded_fetched_at
from cells as c
left join slots as s on s.league_id = c.league_id and s.season = c.season and s.roster_id = c.original_roster_id
left join members as mo on mo.league_id = c.league_id and mo.roster_id = c.original_roster_id
left join members as mc on mc.league_id = c.league_id and mc.roster_id = coalesce(c.owner_roster_id, c.original_roster_id)
