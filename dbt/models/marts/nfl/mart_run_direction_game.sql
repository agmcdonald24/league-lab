{{ config(indexes=[
    {'columns': ['game_id', 'posteam', 'rusher_player_id', 'run_location', 'run_gap'], 'unique': True},
    {'columns': ['season', 'posteam', 'week']},
    {'columns': ['season', 'defteam', 'week']},
    {'columns': ['rusher_player_id', 'season']},
    {'columns': ['season', 'week']},
]) }}
-- MX-2 (docs/PLAY_EVIDENCE.md, px1.0): designed rushes by recorded direction. Grain (game_id, posteam, rusher_player_id,
-- run_location, run_gap); a missing location / gap is 'unknown' in the key (never dropped, never guessed).
--   designed rush   TR-1's definition, the same predicate as the run context of that view: rush attempt, not a scramble / kneel /
--                   nullified play / two-point try, any ball carrier
--   direction       'left_end' | 'left_tackle' | 'left_guard' | 'middle' | 'right_guard' | 'right_tackle' | 'right_end';
--                   'unknown' when the play-by-play records no location, or a side without a gap
--   epa_positive    EPA > 0, over rushes whose EPA is known (epa_known); stopped = gained <= 0, over yards_known
-- The recorded direction is where the run went, which can differ from where it was designed to go. It grades no lineman.
with runs as (
    select p.game_id, p.posteam, p.defteam, p.season, p.season_type, p.week, p.rusher_player_id,
           coalesce(p.run_location, 'unknown') as run_location,
           coalesce(p.run_gap, 'unknown')      as run_gap,
           p.epa, p.yards_gained
    from {{ ref('fct_play') }} as p
    where p.is_rush_attempt and not p.is_scramble and not p.is_kneel and not p.is_no_play and not p.is_two_point
      and p.posteam is not null
)

select
    r.game_id, r.posteam, r.rusher_player_id, r.run_location, r.run_gap,
    r.defteam, r.season, r.season_type, r.week,
    d.position                                                   as rusher_position,
    case when r.run_location = 'middle' then 'middle'
         when r.run_location in ('left', 'right') and r.run_gap in ('end', 'tackle', 'guard')
             then r.run_location || '_' || r.run_gap
         else 'unknown' end                                      as direction,
    count(*)::int                                                as attempts,
    count(r.epa)::int                                            as epa_known,
    (count(*) filter (where r.epa > 0))::int                     as epa_positive,
    count(r.yards_gained)::int                                   as yards_known,
    (count(*) filter (where r.yards_gained <= 0))::int           as stopped,
    sum(r.yards_gained)                                          as yards
from runs as r
left join {{ ref('dim_player') }} as d on d.gsis_id = r.rusher_player_id
group by 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11
