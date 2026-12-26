{{ config(indexes=[{'columns': ['league_id', 'position']}, {'columns': ['gsis_id']}, {'columns': ['player_key']}]) }}
-- Plan E2 (Wave E): rest of season, per league x player. One row per league x player (gsis_id; a team defense
-- is keyed by its Sleeper id in `player_key`, gsis_id NULL), from the current board (mart_player_week_projections,
-- whatever it holds per week: a frozen kickoff board, refit values or the live board).
--
-- * Window: from `from_week` = the first regular-season week whose LAST game has not kicked off (lib.ui.current_week,
--   the rule every page uses, here at build time) to `last_week` = the league's championship week (the playoff start +
--   the winners-bracket rounds x weeks per round - 1; Sleeper's `playoff_round_type` 1 adds a week to the final, 2 plays
--   every round over two weeks), never past the board's last week. Weeks after the final count for nobody in the league.
-- * Byes are excluded: a week with no regular-season dim_game row for his team is 0 games and 0 points, not a projection.
-- * A game that is over is not the rest of his season (the owner's decision, 2026-12-26; league_lab.ros_games holds the
--   rule): final, or kicked off four hours ago, asked per team. A game in progress counts whole. This table knows what
--   the nightly knew; the readers drop the games that ended since (`weeks_sd` lets them recompute the range). A player
--   with no game left keeps his row: 0 games, NULL points.
-- * A week the gate set to 0 (he is ruled out: `availability`) is a 0 in the sum and not a game he plays: it is in
--   `weeks_out`, not in ros_games, so points and games come from the same weeks.
-- * ros_points = sum of proj_points over the window (each week as the board rounds it, to the cent); ros_games = the
--   weeks he plays; playoff_points / playoff_games = the same from the league's playoff start (dim_league_season).
-- * Range: each week's 80% range read as a normal, sd_week = (p90 - p10) / 2.563, weeks independent:
--   sd_ros = sqrt(sum sd_week^2), ros_p10 / ros_p90 = ros_points -/+ 1.2816 sd_ros (centred on the projection, floored
--   at 0). Independence understates the spread (a role change or an injury moves every later week together): see
--   docs/METRICS.md § Rest of season. NULL when any week in the window has no range (unknown is not zero).
-- * Ranks within the league (rostered or free agent alike): by position and overall, by ros_points, among players on
--   an active NFL roster now (`is_ranked`: not on injured reserve or otherwise inactive at the first week of his window;
--   a team defense is always ranked). An unranked player keeps his total and has NULL ranks.
-- * Betting lines: only the weeks the board has a Vegas implied total for (`weeks_with_lines`, the current week) know
--   them; later weeks lean on usage and schedule.
with league as (
    select l.league_id, l.league_name, l.season, l.playoff_week_start, l.playoff_teams,
           coalesce((r.payload -> 'settings' ->> 'playoff_round_type')::integer, 0) as playoff_round_type,
           b.bracket_rounds
    from {{ ref('dim_league_season') }} as l
    left join {{ source('raw', 'sleeper_league') }} as r on r.league_id = l.league_id
    left join (select league_id, max(round) as bracket_rounds
               from {{ ref('stg_sleeper__brackets') }} where bracket_type = 'winners' group by league_id) as b
           on b.league_id = l.league_id
    where l.is_current_season
),

-- the one week rule (lib.ui.current_week): the first regular-season week whose last game has not kicked off
week_end as (
    select season, week, max(kickoff_at) as last_kickoff
    from {{ ref('dim_game') }}
    where season_type = 'REG'
    group by season, week
),

open_week as (
    select season, min(week) as from_week, max(week) as season_last_week
    from week_end
    where last_kickoff > now()
    group by season
),

window_ as (
    select l.*, o.from_week,
           least(
               coalesce(o.season_last_week, 18),
               l.playoff_week_start - 1
                 + coalesce(l.bracket_rounds, ceil(ln(greatest(l.playoff_teams, 2)) / ln(2))::integer)
                   * case when l.playoff_round_type = 2 then 2 else 1 end
                 + case when l.playoff_round_type = 1 then 1 else 0 end
           ) as last_week
    from league as l
    join open_week as o on o.season = l.season
),

-- the board, one row per league x player x week (a week held twice, e.g. a frozen board next to a refit, keeps the
-- frozen row, then the newest fit)
board as (
    select distinct on (p.league_id, player_key, p.week)
           p.league_id, p.season, p.week, p.gsis_id,
           coalesce(p.gsis_id, case p.team when 'LA' then 'LAR' else p.team end) as player_key,
           p.position, p.player_name, p.team, p.roster_status,
           p.proj_points, p.p10, p.p90, p.implied_team_total, p.model_version, p.availability
    from {{ ref('mart_player_week_projections') }} as p
    join window_ as w on w.league_id = p.league_id and w.season = p.season
    where p.week between w.from_week and w.last_week
      and p.proj_points is not null
    order by p.league_id, player_key, p.week, (p.frozen_source is not null) desc, p.fitted_at desc nulls last
),

-- a bye (no game for his team that week) is not a projection
scheduled as (
    select b.*, b.availability is not null as is_out,
           coalesce(g.kickoff_at <= now() and (g.is_final or g.kickoff_at <= now() - interval '4 hours'), false) as is_over
    from board as b
    join {{ ref('dim_game') }} as g
      on g.season = b.season and g.week = b.week and g.season_type = 'REG' and b.team in (g.home_team, g.away_team)
),

weeks as (select * from scheduled where not is_over),

latest as (    -- name, team and NFL status as of the first week of his window
    select distinct on (league_id, player_key) league_id, player_key, gsis_id, position, player_name, team, roster_status,
           -- IS-1 (Wave I-S): out indefinitely by the gate's record on his first window week (`project` keeps that week at
           -- 0 with the reason and writes no later week): no rest-of-season number, unknown — never 0.0 over 1 game
           coalesce((availability::jsonb ->> 'out_indefinitely')::boolean, false) as out_indefinitely
    from scheduled
    order by league_id, player_key, is_over, week
),

totals as (
    select w.league_id, w.player_key,
           count(*) filter (where not w.is_out)                                         as ros_games,
           sum(w.proj_points)                                                           as ros_points,
           count(*) filter (where w.week >= l.playoff_week_start and not w.is_out)      as playoff_games,
           coalesce(sum(w.proj_points) filter (where w.week >= l.playoff_week_start), 0) as playoff_points,
           case when count(w.p10) = count(*) and count(w.p90) = count(*)
                then sqrt(sum(power((w.p90 - w.p10) / 2.563, 2))) end                   as ros_sd,
           count(w.implied_team_total)                                                  as weeks_with_lines,
           string_agg(distinct w.model_version, '+' order by w.model_version)          as model_versions,
           jsonb_agg(jsonb_build_array(w.week, w.proj_points) order by w.week)         as weeks_json,
           jsonb_agg(jsonb_build_array(w.week, round(((w.p90 - w.p10) / 2.563)::numeric, 4)) order by w.week) as weeks_sd,
           coalesce(array_agg(w.week order by w.week) filter (where w.is_out), '{}')    as weeks_out
    from weeks as w
    join window_ as l on l.league_id = w.league_id
    group by w.league_id, w.player_key
),

joined as (
    select l.league_id, l.league_name, l.season, x.player_key, x.gsis_id, x.position, x.player_name, x.team,
           x.roster_status,
           (x.position = 'DEF' or coalesce(x.roster_status, 'ACT') = 'ACT') and not x.out_indefinitely   as is_ranked,
           x.out_indefinitely,
           l.from_week, l.last_week, l.playoff_week_start,
           coalesce(t.ros_games, 0) as ros_games, case when not x.out_indefinitely then round(t.ros_points, 2) end as ros_points,
           case when not x.out_indefinitely then round(t.ros_points / nullif(t.ros_games, 0), 2) end as ros_points_per_game,
           coalesce(t.playoff_games, 0) as playoff_games, case when not x.out_indefinitely then round(t.playoff_points, 2) end as playoff_points,
           round(t.ros_sd::numeric, 2)                                                   as ros_sd,
           -- greatest() ignores a NULL: no range must stay NULL, not 0
           case when not x.out_indefinitely and t.ros_sd is not null
                then round(greatest(0, t.ros_points - 1.2816 * t.ros_sd)::numeric, 1) end as ros_p10,
           case when not x.out_indefinitely then round((t.ros_points + 1.2816 * t.ros_sd)::numeric, 1) end as ros_p90,
           -- his team's bye(s) inside the window (no game that week); the weeks he is not counted for
           array(select gs from generate_series(l.from_week, l.last_week) as gs
                 where not exists (select 1 from {{ ref('dim_game') }} as g
                                   where g.season = l.season and g.week = gs and g.season_type = 'REG'
                                     and x.team in (g.home_team, g.away_team))
                 order by gs)                                                            as bye_weeks,
           coalesce(t.weeks_with_lines, 0) as weeks_with_lines, t.model_versions,
           coalesce(t.weeks_json, '[]'::jsonb) as weeks_json, coalesce(t.weeks_sd, '[]'::jsonb) as weeks_sd,
           coalesce(t.weeks_out, '{}') as weeks_out
    from latest as x
    join window_ as l on l.league_id = x.league_id
    left join totals as t on t.league_id = x.league_id and t.player_key = x.player_key
)

select
    league_id, league_name, season, player_key, gsis_id, position, player_name, team, roster_status, is_ranked, out_indefinitely,
    from_week, last_week, playoff_week_start,
    ros_games, ros_points, ros_points_per_game, ros_p10, ros_p90, ros_sd, playoff_games, playoff_points,
    case when is_ranked and ros_points is not null then rank() over (partition by league_id, position, is_ranked, ros_points is null order by ros_points desc, player_key) end
        as ros_rank_pos,
    case when is_ranked and ros_points is not null then rank() over (partition by league_id, is_ranked, ros_points is null order by ros_points desc, player_key) end
        as ros_rank_all,
    bye_weeks, weeks_with_lines, model_versions, weeks_json, weeks_sd, weeks_out,
    now() as built_at
from joined
