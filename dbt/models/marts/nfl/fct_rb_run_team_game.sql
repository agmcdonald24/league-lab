{{ config(post_hook="analyze {{ this }}", indexes=[{'columns': ['game_id', 'offense'], 'unique': True}, {'columns': ['season', 'week']}]) }}
-- rm1.0 (Build B, Run matchup): one row per played game x offense — the RB carries the offense ran and, read from the
-- other side, the RB carries the defense faced. The same eligible plays (int_rb_eligible_carry) feed both sides, so
-- the defense's count in a game equals its opponent's offense count by construction (assert_rb_run_sides_pair).
--
-- Two summaries, each aggregated on its own before they meet (a player-game total is never repeated per play):
-- * plays (int_rb_eligible_carry, eligible only): carries, stuffs (gain <= 0), runs with a valid EPA and the
--   successful ones (EPA > 0), short yardage (1-2 to go) attempts and conversions, inside / outside runs on a known gap;
-- * PFR (nflverse pfr_advstats rush, weekly): one row per RB player-game with an eligible carry, joined ONCE through
--   analytics.player_id_map (pfr_id -> gsis_id; never a name) on the game and the verified team / opponent. A covered
--   player-game adds its PFR carries and yards before contact; its eligible carries count as covered carries.
--   Coverage = covered carries / eligible carries. A player-game whose PFR carries differ from his eligible carries is
--   counted (`pfr_carry_mismatch_*`), never imputed.
-- A final game with no play-by-play has `has_pbp` false and NULL counts (unknown is not zero); a game PFR has not
-- published has `pfr_game_published` false and NULL PFR sums.
with games as (
    select game_id, season, season_type, week, game_date, kickoff_at, home_team, away_team
    from {{ ref('dim_game') }}
    where is_final
),

team_games as (
    select game_id, season, season_type, week, game_date, kickoff_at, home_team as offense, away_team as defense from games
    union all
    select game_id, season, season_type, week, game_date, kickoff_at, away_team as offense, home_team as defense from games
),

pbp_games as (
    select distinct game_id from {{ ref('fct_play') }}
),

carries as (
    select * from {{ ref('int_rb_eligible_carry') }} where is_eligible
),

plays as (
    select
        game_id, offense,
        count(*)                                                            as carries,
        count(*) filter (where is_stuff)                                    as stuffs,
        count(*) filter (where is_success is not null)                      as epa_carries,
        count(*) filter (where is_success)                                  as successes,
        count(*) filter (where is_short_yardage)                            as short_yardage_att,
        count(*) filter (where short_yardage_converted)                     as short_yardage_conv,
        count(*) filter (where run_direction = 'inside')                    as inside_carries,
        count(*) filter (where run_direction = 'inside' and is_stuff)       as inside_stuffs,
        count(*) filter (where run_direction = 'outside')                   as outside_carries,
        count(*) filter (where run_direction = 'outside' and is_stuff)      as outside_stuffs,
        sum(rush_yards)                                                     as rush_yards,
        count(*) filter (where not team_matches_roster)                     as roster_team_mismatch_carries
    from carries
    group by 1, 2
),

-- RB receiving against the defense (descriptive: the "receiving points allowed" explanation beside the Run matchup;
-- never part of the call). Receiver's game-date position as for carries: his weekly roster row, else his stat row.
rb_rec as (
    select f.game_id, f.posteam as offense,
           count(*)                                                   as rb_targets,
           count(*) filter (where f.is_complete)                      as rb_receptions,
           coalesce(sum(f.receiving_yards) filter (where f.is_complete), 0) as rb_rec_yards,
           count(*) filter (where f.is_complete and f.pass_touchdown) as rb_rec_tds
    from {{ ref('fct_play') }} as f
    left join {{ ref('int_player_week_team') }} as r
        on r.gsis_id = f.receiver_player_id and r.season = f.season and r.week = f.week
    left join (select gsis_id, game_id, max(position_group) as position_group
               from {{ ref('stg_nflverse__player_stats_week') }} group by 1, 2) as s
        on s.gsis_id = f.receiver_player_id and s.game_id = f.game_id
    where f.is_target
      and coalesce(case when r.position in ('RB', 'FB') then 'RB' else r.position end, s.position_group) = 'RB'
    group by 1, 2
),

player_game as (
    select game_id, offense, defense, gsis_id, count(*) as carries
    from carries
    group by 1, 2, 3, 4
),

ids as (       -- a PFR id that maps to exactly one gsis_id (an ambiguous one is unmapped, never guessed)
    select pfr_id, min(gsis_id) as gsis_id from {{ ref('player_id_map') }}
    where pfr_id is not null group by 1 having count(distinct gsis_id) = 1
),

pfr as (
    select r.game_id, r.team, r.opponent, r.pfr_player_id, i.gsis_id, r.carries as pfr_carries,
           r.rushing_yards_before_contact as pfr_ybc
    from {{ ref('stg_nflverse__pfr_advstats_rush') }} as r
    left join ids as i on i.pfr_id = r.pfr_player_id
),

pfr_games as (
    select game_id, count(*) filter (where gsis_id is null and coalesce(pfr_carries, 0) > 0) as pfr_unmapped_rows
    from pfr
    group by 1
),

pg as (
    select
        c.game_id, c.offense, c.gsis_id, c.carries,
        f.pfr_carries, f.pfr_ybc,
        f.gsis_id is not null and f.pfr_ybc is not null and f.pfr_carries is not null as covered,
        f.gsis_id is not null and f.opponent is distinct from c.defense               as opponent_unverified
    from player_game as c
    left join pfr as f on f.gsis_id = c.gsis_id and f.game_id = c.game_id and f.team = c.offense
),

pfr_sum as (
    select
        game_id, offense,
        count(*)                                                              as rb_player_games,
        count(*) filter (where covered and not opponent_unverified)           as pfr_player_games,
        coalesce(sum(carries) filter (where covered and not opponent_unverified), 0) as covered_carries,
        sum(pfr_carries) filter (where covered and not opponent_unverified)   as pfr_carries,
        sum(pfr_ybc) filter (where covered and not opponent_unverified)       as pfr_ybc,
        count(*) filter (where covered and not opponent_unverified and pfr_carries <> carries) as pfr_carry_mismatch_player_games,
        coalesce(sum(abs(pfr_carries - carries)) filter (where covered and not opponent_unverified), 0) as pfr_carry_mismatch_carries,
        count(*) filter (where opponent_unverified)                           as pfr_opponent_unverified
    from pg
    group by 1, 2
)

select
    t.game_id,
    t.season,
    t.season_type,
    t.week,
    t.game_date,
    t.kickoff_at,
    t.offense,
    t.defense,
    pb.game_id is not null                                                    as has_pbp,
    -- plays (NULL without play-by-play; 0 when the game was played and no RB carried)
    case when pb.game_id is not null then coalesce(pl.carries, 0) end         as carries,
    case when pb.game_id is not null then coalesce(pl.stuffs, 0) end          as stuffs,
    case when pb.game_id is not null then coalesce(pl.epa_carries, 0) end     as epa_carries,
    case when pb.game_id is not null then coalesce(pl.successes, 0) end       as successes,
    case when pb.game_id is not null then coalesce(pl.short_yardage_att, 0) end  as short_yardage_att,
    case when pb.game_id is not null then coalesce(pl.short_yardage_conv, 0) end as short_yardage_conv,
    case when pb.game_id is not null then coalesce(pl.inside_carries, 0) end  as inside_carries,
    case when pb.game_id is not null then coalesce(pl.inside_stuffs, 0) end   as inside_stuffs,
    case when pb.game_id is not null then coalesce(pl.outside_carries, 0) end as outside_carries,
    case when pb.game_id is not null then coalesce(pl.outside_stuffs, 0) end  as outside_stuffs,
    case when pb.game_id is not null then coalesce(pl.rush_yards, 0) end      as rush_yards,
    coalesce(pl.roster_team_mismatch_carries, 0)                              as roster_team_mismatch_carries,
    -- RB receiving (descriptive)
    case when pb.game_id is not null then coalesce(rr.rb_targets, 0) end      as rb_targets,
    case when pb.game_id is not null then coalesce(rr.rb_receptions, 0) end   as rb_receptions,
    case when pb.game_id is not null then coalesce(rr.rb_rec_yards, 0) end    as rb_rec_yards,
    case when pb.game_id is not null then coalesce(rr.rb_rec_tds, 0) end      as rb_rec_tds,
    -- PFR (NULL sums when PFR has not published the game; coverage counts its RB player-games)
    pg2.game_id is not null                                                   as pfr_game_published,
    coalesce(ps.rb_player_games, 0)                                           as rb_player_games,
    case when pg2.game_id is not null then coalesce(ps.pfr_player_games, 0) end as pfr_player_games,
    case when pg2.game_id is not null then coalesce(ps.covered_carries, 0) end  as covered_carries,
    case when pg2.game_id is not null then ps.pfr_carries end                 as pfr_carries,
    case when pg2.game_id is not null then ps.pfr_ybc end                     as pfr_ybc,
    coalesce(ps.pfr_carry_mismatch_player_games, 0)                           as pfr_carry_mismatch_player_games,
    coalesce(ps.pfr_carry_mismatch_carries, 0)                                as pfr_carry_mismatch_carries,
    coalesce(ps.pfr_opponent_unverified, 0)                                   as pfr_opponent_unverified,
    coalesce(pg2.pfr_unmapped_rows, 0)                                        as pfr_unmapped_rows_in_game
from team_games as t
left join pbp_games as pb on pb.game_id = t.game_id
left join plays as pl on pl.game_id = t.game_id and pl.offense = t.offense
left join rb_rec as rr on rr.game_id = t.game_id and rr.offense = t.offense
left join pfr_sum as ps on ps.game_id = t.game_id and ps.offense = t.offense
left join pfr_games as pg2 on pg2.game_id = t.game_id
