{{ config(post_hook="analyze {{ this }}", indexes=[{'columns': ['game_id', 'play_id'], 'unique': True}, {'columns': ['season', 'week']}]) }}
-- rm1.0 (Build B, Run matchup): every play with an identified rusher, one row per (game_id, play_id), classified.
-- `exclusion_reason` is NULL on an **eligible RB carry**: an official rush attempt (fct_play.is_rush_attempt: a real
-- play, not deleted, not a two-point try, an identified rusher) on a designed run (`play_type = 'run'`, not a kneel,
-- not a scramble, not a sack) by a player who was a running back (RB or FB, nflverse's RB position group) **on the
-- game's date**: his weekly roster row for that season and week (int_player_week_team), else his stat row's
-- position group for that game (stg_nflverse__player_stats_week). Never by name. Positive, negative and zero-yard runs
-- all stay (a zero is a real zero, never a missing value).
--
-- The excluded plays stay in the table with their reason (first that applies): no_play · two_point · kneel ·
-- scramble · sack · not_rush_attempt · unmapped_position (no roster or stat row for the rusher that week: reported,
-- never guessed) · non_rb. `team_matches_roster` says whether the rusher's weekly roster team is the offense
-- (a traded player carries for the team whose play it is; a mismatch is reported, the play's team wins).
with p as (
    select * from {{ ref('fct_play') }}
    where rusher_player_id is not null
),

roster as (
    select gsis_id, season, week, team, position from {{ ref('int_player_week_team') }}
),

stat as (
    select gsis_id, game_id, max(position_group) as position_group
    from {{ ref('stg_nflverse__player_stats_week') }}
    group by 1, 2
),

classified as (
    select
        p.game_id,
        p.play_id,
        p.season,
        p.season_type,
        p.week,
        p.game_date,
        p.posteam                                             as offense,
        p.defteam                                             as defense,
        p.rusher_player_id                                    as gsis_id,
        coalesce(case when r.position in ('RB', 'FB') then 'RB' else r.position end, s.position_group) as position_group,
        case when r.position is not null then 'roster_week'
             when s.position_group is not null then 'stat_row' end as position_source,
        r.team                                                as roster_team,
        p.down,
        p.ydstogo,
        p.yardline_100,
        p.run_location,
        p.run_gap,
        coalesce(p.rushing_yards, p.yards_gained)             as rush_yards,
        p.epa,
        p.first_down,
        p.rush_touchdown,
        case
            when p.is_no_play then 'no_play'
            when p.is_two_point then 'two_point'
            when p.is_kneel or p.play_type = 'qb_kneel' then 'kneel'
            when p.is_scramble then 'scramble'
            when p.is_sack then 'sack'
            when not p.is_rush_attempt or p.play_type <> 'run' then 'not_rush_attempt'
            when coalesce(case when r.position in ('RB', 'FB') then 'RB' else r.position end, s.position_group) is null
                then 'unmapped_position'
            when coalesce(case when r.position in ('RB', 'FB') then 'RB' else r.position end, s.position_group) <> 'RB'
                then 'non_rb'
        end                                                   as exclusion_reason
    from p
    left join roster as r on r.gsis_id = p.rusher_player_id and r.season = p.season and r.week = p.week
    left join stat as s on s.gsis_id = p.rusher_player_id and s.game_id = p.game_id
)

select
    *,
    exclusion_reason is null                                 as is_eligible,
    roster_team is null or roster_team = offense             as team_matches_roster,
    -- the rates' numerators (NULL off an eligible carry, so a sum over any rows counts eligible carries only)
    case when exclusion_reason is null then rush_yards <= 0 end                    as is_stuff,
    case when exclusion_reason is null and epa is not null then epa > 0 end        as is_success,
    case when exclusion_reason is null then ydstogo between 1 and 2 end            as is_short_yardage,
    case when exclusion_reason is null and ydstogo between 1 and 2
         then coalesce(first_down, false) or coalesce(rush_touchdown, false) end   as short_yardage_converted,
    -- descriptive only: inside = middle or a guard gap, outside = a tackle or end gap; an unknown gap is NULL
    case when exclusion_reason is not null then null
         when run_location = 'middle' or run_gap = 'guard' then 'inside'
         when run_gap in ('tackle', 'end') then 'outside' end                       as run_direction
from classified
