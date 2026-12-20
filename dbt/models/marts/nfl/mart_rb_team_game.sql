{{ config(indexes=[{'columns': ['season', 'week']}, {'columns': ['team', 'season']}, {'columns': ['game_id']}]) }}
-- RB-W (docs/RB_MATCHUPS.md): one row per team x regular-season game. Offense columns: this team's running backs and
-- dropbacks; def_* columns: what this team's defense allowed to the other side's running backs, and its pass-rush
-- charting. Grain (game_id, team). A running back = fct_player_game.position 'RB' for that game (mart_rb_player_game).
--
-- Eligible carry: rush attempt, not a scramble / kneel / nullified play / two-point try. Eligible dropback: is_dropback,
-- not a spike / nullified play / two-point try (sacks and scrambles count). Success = EPA > 0; stuffed = gained <= 0.
-- FTN charting (fct_play_charting, both keys): a box count is valid 1-11, a blitzer count 0-11 (an explicit 0 is a
-- known no-blitz play). A play with no charting row is in neither numerator nor the "known" denominator.
with games as (
    select game_id, season, week, home_team, away_team, kickoff_at
    from {{ ref('dim_game') }}
    where season_type = 'REG' and is_final
),

rbs as (
    select game_id, gsis_id from {{ ref('mart_rb_player_game') }}
),

plays as (
    select p.game_id, p.posteam, p.defteam, p.qtr, p.score_differential_pre as margin, p.yards_gained, p.epa,
           p.is_rush_attempt and not p.is_scramble and not p.is_kneel and not p.is_no_play and not p.is_two_point as is_carry,
           p.is_dropback and not p.is_spike and not p.is_no_play and not p.is_two_point                         as is_db,
           p.is_target and not p.is_no_play and not p.is_two_point                                              as is_tgt,
           r.gsis_id is not null                                                                                as rb_rush,
           t.gsis_id is not null                                                                                as rb_target,
           c.game_id is not null                                                                                as charted,
           case when c.n_defense_box between 1 and 11 then c.n_defense_box end                                   as box,
           case when c.n_blitzers between 0 and 11 then c.n_blitzers end                                         as blitzers,
           c.charted_at
    from {{ ref('fct_play') }} as p
    join games as g on g.game_id = p.game_id
    left join rbs as r on r.game_id = p.game_id and r.gsis_id = p.rusher_player_id
    left join rbs as t on t.game_id = p.game_id and t.gsis_id = p.receiver_player_id
    left join {{ ref('fct_play_charting') }} as c on c.game_id = p.game_id and c.play_id = p.play_id
    where p.posteam is not null and p.defteam is not null
),

side as (
    -- one row per (game, offense): what that offense did; the defense side is the same row read from the other team
    select game_id, posteam as offense, defteam as defense,
           count(*) filter (where is_carry and rb_rush)                                     as rb_rush_n,
           count(*) filter (where is_carry and rb_rush and epa > 0)                         as rb_rush_success_n,
           count(*) filter (where is_carry and rb_rush and yards_gained <= 0)               as rb_rush_stuff_n,
           coalesce(sum(yards_gained) filter (where is_carry and rb_rush), 0)               as rb_rush_yards,
           count(*) filter (where is_carry and rb_rush and box is not null)                 as rb_box_known_n,
           count(*) filter (where is_carry and rb_rush and box >= 8)                        as rb_box8_n,
           count(*) filter (where is_db)                                                    as dropback_n,
           count(*) filter (where is_db and blitzers is not null)                           as blitz_known_n,
           count(*) filter (where is_db and blitzers >= 1)                                  as blitz_n,
           count(*) filter (where is_tgt and rb_target)                                     as rb_target_n,
           count(*) filter (where is_carry and rb_rush and qtr in (3, 4) and margin <= -9)            as s_trail_rb_rush_n,
           count(*) filter (where is_carry and rb_rush and qtr in (3, 4) and margin between -8 and 8) as s_close_rb_rush_n,
           count(*) filter (where is_carry and rb_rush and qtr in (3, 4) and margin >= 9)             as s_lead_rb_rush_n,
           count(*) filter (where is_db and qtr in (3, 4) and margin <= -9)                           as s_trail_dropback_n,
           count(*) filter (where is_db and qtr in (3, 4) and margin between -8 and 8)                as s_close_dropback_n,
           count(*) filter (where is_db and qtr in (3, 4) and margin >= 9)                            as s_lead_dropback_n,
           count(*) filter (where is_tgt and rb_target and qtr in (3, 4) and margin <= -9)            as s_trail_rb_target_n,
           count(*) filter (where is_tgt and rb_target and qtr in (3, 4) and margin between -8 and 8) as s_close_rb_target_n,
           count(*) filter (where is_tgt and rb_target and qtr in (3, 4) and margin >= 9)             as s_lead_rb_target_n,
           count(*) filter (where charted and (is_carry or is_db))                          as charted_n,
           count(*) filter (where is_carry or is_db)                                        as play_n,
           max(charted_at)                                                                  as latest_charting_pull
    from plays
    group by 1, 2, 3
)

select
    g.season, g.week, g.game_id, o.offense as team, o.defense as opponent, g.kickoff_at,
    o.offense = g.home_team                     as is_home,
    o.rb_rush_n, o.rb_rush_success_n, o.rb_rush_stuff_n, o.rb_rush_yards, o.rb_box_known_n, o.rb_box8_n,
    o.dropback_n, o.rb_target_n,
    o.s_trail_rb_rush_n, o.s_close_rb_rush_n, o.s_lead_rb_rush_n,
    o.s_trail_dropback_n, o.s_close_dropback_n, o.s_lead_dropback_n,
    o.s_trail_rb_target_n, o.s_close_rb_target_n, o.s_lead_rb_target_n,
    d.rb_rush_n                                 as def_rb_rush_n,
    d.rb_rush_success_n                         as def_rb_rush_success_n,
    d.rb_rush_stuff_n                           as def_rb_rush_stuff_n,
    d.rb_rush_yards                             as def_rb_rush_yards,
    d.rb_box_known_n                            as def_rb_box_known_n,
    d.rb_box8_n                                 as def_rb_box8_n,
    d.dropback_n                                as def_dropback_n,
    d.blitz_known_n                             as def_blitz_known_n,
    d.blitz_n                                   as def_blitz_n,
    o.charted_n + d.charted_n                   as charted_n,
    o.play_n + d.play_n                         as play_n,
    greatest(o.latest_charting_pull, d.latest_charting_pull) as latest_charting_pull
from side as o
join side as d on d.game_id = o.game_id and d.offense = o.defense
join games as g on g.game_id = o.game_id
