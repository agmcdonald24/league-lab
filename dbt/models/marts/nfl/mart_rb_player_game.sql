{{ config(indexes=[{'columns': ['season', 'week']}, {'columns': ['gsis_id', 'season']}, {'columns': ['game_id']}]) }}
-- RB-W (docs/RB_MATCHUPS.md): every running back's regular-season game — the official box score the scoring engine
-- prices (fct_player_game) and the play splits the RB matchup stories read (fct_play joined to fct_play_charting on
-- both keys). Grain (game_id, gsis_id). A running back = fct_player_game.position 'RB' for that game.
--
-- Eligible carry: a rush attempt that is not a scramble, a kneel, a nullified play or a two-point try.
-- Success = EPA > 0. Script buckets: Q3-Q4 only (no overtime), the offense's PRE-snap margin <= -9 / -8..+8 / >= +9.
-- Box splits: only carries with a charted box count (1-11); an uncharted carry is in neither split (unknown, not light).
with rb as (
    select g.gsis_id, g.game_id, g.season, g.week, g.team, g.opponent_team as opponent, g.player_name,
           g.carries, g.rushing_yards, g.rushing_tds, g.rushing_fumbles_lost, g.rushing_first_downs,
           g.rushing_2pt_conversions, g.targets, g.receptions, g.receiving_yards, g.receiving_tds,
           g.receiving_fumbles_lost, g.receiving_first_downs, g.receiving_2pt_conversions, g.fumbles_lost_total, g.fumbles_total,
           g.special_teams_tds, g.fumble_recovery_tds
    from {{ ref('fct_player_game') }} as g
    where g.season_type = 'REG' and g.position = 'RB'
),

plays as (
    select p.game_id, p.play_id, p.qtr, p.score_differential_pre as margin, p.yardline_100, p.yards_gained, p.epa,
           p.rusher_player_id, p.receiver_player_id,
           p.is_rush_attempt and not p.is_scramble and not p.is_kneel and not p.is_no_play and not p.is_two_point as is_carry,
           p.is_target and not p.is_no_play and not p.is_two_point                                              as is_tgt,
           case when c.n_defense_box between 1 and 11 then c.n_defense_box end                                   as box
    from {{ ref('fct_play') }} as p
    left join {{ ref('fct_play_charting') }} as c using (game_id, play_id)
    where p.season_type = 'REG'
),

carries as (
    select p.game_id, p.rusher_player_id as gsis_id,
           count(*) filter (where p.epa > 0)                                                as rush_success_n,
           count(*) filter (where p.yardline_100 <= 20)                                     as rz_carries,
           count(*) filter (where p.box is not null)                                        as box_known_n,
           count(*) filter (where p.box >= 8)                                               as box8_n,
           count(*) filter (where p.box >= 8 and p.epa > 0)                                 as box8_success_n,
           coalesce(sum(p.yards_gained) filter (where p.box >= 8), 0)                       as box8_yards,
           count(*) filter (where p.box <= 7)                                               as box7_n,
           count(*) filter (where p.box <= 7 and p.epa > 0)                                 as box7_success_n,
           coalesce(sum(p.yards_gained) filter (where p.box <= 7), 0)                       as box7_yards,
           count(*) filter (where p.qtr in (3, 4) and p.margin <= -9)                       as s_trail_carries,
           count(*) filter (where p.qtr in (3, 4) and p.margin between -8 and 8)            as s_close_carries,
           count(*) filter (where p.qtr in (3, 4) and p.margin >= 9)                        as s_lead_carries,
           count(*)                                                                         as pbp_carries
    from plays as p
    where p.is_carry and p.rusher_player_id is not null
    group by 1, 2
),

targets as (
    select p.game_id, p.receiver_player_id as gsis_id,
           count(*) filter (where p.yardline_100 <= 20)                                     as rz_targets,
           count(*) filter (where p.qtr in (3, 4) and p.margin <= -9)                       as s_trail_targets,
           count(*) filter (where p.qtr in (3, 4) and p.margin between -8 and 8)            as s_close_targets,
           count(*) filter (where p.qtr in (3, 4) and p.margin >= 9)                        as s_lead_targets,
           count(*)                                                                         as pbp_targets
    from plays as p
    where p.is_tgt and p.receiver_player_id is not null
    group by 1, 2
)

select
    rb.season, rb.week, rb.game_id, rb.gsis_id, rb.player_name, rb.team, rb.opponent,
    coalesce(rb.carries, 0)                    as carries,
    coalesce(rb.rushing_yards, 0)              as rushing_yards,
    coalesce(rb.rushing_tds, 0)                as rushing_tds,
    coalesce(rb.rushing_fumbles_lost, 0)       as rushing_fumbles_lost,
    coalesce(rb.rushing_first_downs, 0)        as rushing_first_downs,
    coalesce(rb.rushing_2pt_conversions, 0)    as rushing_2pt_conversions,
    coalesce(rb.targets, 0)                    as targets,
    coalesce(rb.receptions, 0)                 as receptions,
    coalesce(rb.receiving_yards, 0)            as receiving_yards,
    coalesce(rb.receiving_tds, 0)              as receiving_tds,
    coalesce(rb.receiving_fumbles_lost, 0)     as receiving_fumbles_lost,
    coalesce(rb.receiving_first_downs, 0)      as receiving_first_downs,
    coalesce(rb.receiving_2pt_conversions, 0)  as receiving_2pt_conversions,
    coalesce(rb.fumbles_lost_total, 0)         as fumbles_lost_total,
    coalesce(rb.fumbles_total, 0)              as fumbles_total,
    coalesce(rb.special_teams_tds, 0) + coalesce(rb.fumble_recovery_tds, 0) as other_tds,
    coalesce(c.pbp_carries, 0)                 as pbp_carries,
    coalesce(c.rush_success_n, 0)              as rush_success_n,
    coalesce(c.rz_carries, 0) + coalesce(t.rz_targets, 0) as rz_touches,
    coalesce(c.box_known_n, 0)                 as box_known_n,
    coalesce(c.box8_n, 0)                      as box8_n,
    coalesce(c.box8_success_n, 0)              as box8_success_n,
    coalesce(c.box8_yards, 0)                  as box8_yards,
    coalesce(c.box7_n, 0)                      as box7_n,
    coalesce(c.box7_success_n, 0)              as box7_success_n,
    coalesce(c.box7_yards, 0)                  as box7_yards,
    coalesce(c.s_trail_carries, 0)             as s_trail_carries,
    coalesce(c.s_close_carries, 0)             as s_close_carries,
    coalesce(c.s_lead_carries, 0)              as s_lead_carries,
    coalesce(t.pbp_targets, 0)                 as pbp_targets,
    coalesce(t.s_trail_targets, 0)             as s_trail_targets,
    coalesce(t.s_close_targets, 0)             as s_close_targets,
    coalesce(t.s_lead_targets, 0)              as s_lead_targets
from rb
left join carries as c on c.game_id = rb.game_id and c.gsis_id = rb.gsis_id
left join targets as t on t.game_id = rb.game_id and t.gsis_id = rb.gsis_id
