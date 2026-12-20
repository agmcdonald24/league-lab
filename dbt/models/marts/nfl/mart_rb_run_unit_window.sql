{{ config(post_hook="analyze {{ this }}", indexes=[{'columns': ['season', 'target_week', 'team', 'side', 'window_key'], 'unique': True}]) }}
-- rm1.0 (Build B, Run matchup): every team's offense and defense on RB carries, as known before a target week.
-- One row per season x target week (every regular-season week on the schedule) x team x side (offense | defense)
-- x window:
--   last6   the team's last six final regular-season games this season before the target week's first kickoff
--           (byes skipped: a bye is not a game), newest first;
--   season  every such game (season to date).
-- Only games with week < target week AND kickoff before the cutoff (the target week's first kickoff) count, so a later
-- game never changes an earlier target week's row. Week 1 has no row (no game this season yet: the API says
-- "unavailable", never last season's numbers under this season's label).
--
-- Numerators and denominators are summed over the window first; the rates are formed in the API
-- (league_lab.run_matchup), which also shrinks and ranks them. The league baseline (`league_*`) is every eligible
-- league carry (and every covered PFR record) of the season before the cutoff — independent of any one team, the same
-- for both sides (each carry has one offense and one defense).
-- Freshness: `games_missing_pbp` = final games in the window with no play-by-play; `games_missing_pfr` = games with
-- plays that PFR has not published (coverage falls; nothing is imputed).
with tg as (
    select * from {{ ref('fct_rb_run_team_game') }} where season_type = 'REG'
),

targets as (
    select season, week as target_week, min(kickoff_at) as cutoff
    from {{ ref('dim_game') }}
    where season_type = 'REG'
    group by 1, 2
),

sides as (
    select season, week, game_id, kickoff_at, game_date, offense as team, defense as opponent, 'offense' as side,
           has_pbp, carries, stuffs, epa_carries, successes, short_yardage_att, short_yardage_conv, inside_carries,
           inside_stuffs, outside_carries, outside_stuffs, rush_yards, rb_targets, rb_receptions, rb_rec_yards, rb_rec_tds,
           pfr_game_published, covered_carries, pfr_carries, pfr_ybc, pfr_carry_mismatch_player_games
    from tg
    union all
    select season, week, game_id, kickoff_at, game_date, defense as team, offense as opponent, 'defense' as side,
           has_pbp, carries, stuffs, epa_carries, successes, short_yardage_att, short_yardage_conv, inside_carries,
           inside_stuffs, outside_carries, outside_stuffs, rush_yards, rb_targets, rb_receptions, rb_rec_yards, rb_rec_tds,
           pfr_game_published, covered_carries, pfr_carries, pfr_ybc, pfr_carry_mismatch_player_games
    from tg
),

ranked as (
    select t.target_week, t.cutoff, s.*,
           row_number() over (partition by s.season, t.target_week, s.team, s.side order by s.kickoff_at desc, s.game_id desc) as recency
    from targets as t
    join sides as s on s.season = t.season and s.week < t.target_week and s.kickoff_at < t.cutoff
),

windows as (
    select 'last6' as window_key, * from ranked where recency <= 6
    union all
    select 'season' as window_key, * from ranked
),

agg as (
    select
        season, target_week, team, side, window_key,
        min(cutoff)                                                        as cutoff,
        count(*)                                                           as games_final,
        count(*) filter (where has_pbp)                                    as games,
        count(*) filter (where not has_pbp)                                as games_missing_pbp,
        count(*) filter (where has_pbp and not pfr_game_published)         as games_missing_pfr,
        min(week)                                                          as first_week,
        max(week)                                                          as last_week,
        (array_agg(game_id order by kickoff_at desc))[1]                   as last_game_id,
        max(game_date)                                                     as last_game_date,
        sum(carries)                                                       as carries,
        sum(stuffs)                                                        as stuffs,
        sum(epa_carries)                                                   as epa_carries,
        sum(successes)                                                     as successes,
        sum(short_yardage_att)                                             as short_yardage_att,
        sum(short_yardage_conv)                                            as short_yardage_conv,
        sum(inside_carries)                                                as inside_carries,
        sum(inside_stuffs)                                                 as inside_stuffs,
        sum(outside_carries)                                               as outside_carries,
        sum(outside_stuffs)                                                as outside_stuffs,
        sum(rush_yards)                                                    as rush_yards,
        sum(rb_targets)                                                    as rb_targets,
        sum(rb_receptions)                                                 as rb_receptions,
        sum(rb_rec_yards)                                                  as rb_rec_yards,
        sum(rb_rec_tds)                                                    as rb_rec_tds,
        coalesce(sum(covered_carries), 0)                                  as covered_carries,
        sum(pfr_carries)                                                   as pfr_carries,
        sum(pfr_ybc)                                                       as pfr_ybc,
        sum(pfr_carry_mismatch_player_games)                               as pfr_carry_mismatch_player_games
    from windows
    group by 1, 2, 3, 4, 5
),

league as (
    select
        t.season, t.target_week,
        sum(g.carries)            as league_carries,
        sum(g.stuffs)             as league_stuffs,
        sum(g.epa_carries)        as league_epa_carries,
        sum(g.successes)          as league_successes,
        sum(g.short_yardage_att)  as league_short_yardage_att,
        sum(g.short_yardage_conv) as league_short_yardage_conv,
        sum(g.inside_carries)     as league_inside_carries,
        sum(g.inside_stuffs)      as league_inside_stuffs,
        sum(g.outside_carries)    as league_outside_carries,
        sum(g.outside_stuffs)     as league_outside_stuffs,
        sum(g.pfr_carries)        as league_pfr_carries,
        sum(g.pfr_ybc)            as league_pfr_ybc,
        sum(g.covered_carries)    as league_covered_carries,
        count(*) filter (where g.has_pbp) as league_team_games,
        sum(g.rb_receptions)      as league_rb_receptions,
        sum(g.rb_rec_yards)       as league_rb_rec_yards,
        sum(g.rb_rec_tds)         as league_rb_rec_tds
    from targets as t
    join tg as g on g.season = t.season and g.week < t.target_week and g.kickoff_at < t.cutoff
    group by 1, 2
)

select
    a.*,
    a.covered_carries::numeric / nullif(a.carries, 0)                     as pfr_coverage,
    l.league_carries, l.league_stuffs, l.league_epa_carries, l.league_successes, l.league_short_yardage_att,
    l.league_short_yardage_conv, l.league_inside_carries, l.league_inside_stuffs, l.league_outside_carries,
    l.league_outside_stuffs, l.league_pfr_carries, l.league_pfr_ybc, l.league_covered_carries,
    l.league_team_games, l.league_rb_receptions, l.league_rb_rec_yards, l.league_rb_rec_tds
from agg as a
left join league as l on l.season = a.season and l.target_week = a.target_week
