-- MW-2: Sleeper's playoff brackets, one row per match (winners = the title bracket, losers = the consolation bracket),
-- with the bracket's number of rounds. My Week names a team's round from these rows ("Playoff semifinal",
-- "Consolation", "Playoff bye") and calls a team eliminated only from them — never from its rank.
-- roster_id_1 / roster_id_2 are null while a slot waits on an earlier match (Sleeper's t1_from / t2_from);
-- place_decided is the place the match settles (1 = the final, 3 = third place), null for an elimination game.
with b as (select * from {{ ref('stg_sleeper__brackets') }}),

l as (select league_id, season from {{ ref('stg_sleeper__leagues') }})

select
    b.league_id,
    l.season,
    b.bracket_type,
    b.match_no,
    b.round,
    max(b.round) over (partition by b.league_id, b.bracket_type) as n_rounds,
    b.roster_id_1,
    b.roster_id_2,
    b.winner_roster_id,
    b.loser_roster_id,
    b.place_decided,
    b.winner_roster_id is not null                               as is_decided,
    b.fetched_at
from b
left join l using (league_id)
