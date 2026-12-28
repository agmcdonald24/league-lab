{{ config(indexes=[
    {'columns': ['game_id', 'posteam'], 'unique': True},
    {'columns': ['season', 'posteam', 'week']},
    {'columns': ['season', 'defteam', 'week']},
    {'columns': ['season', 'week']},
]) }}
-- MX-2 (docs/PLAY_EVIDENCE.md, px1.0): one row per offense x game: its dropbacks and how the defense got home, counted in
-- PLAYS (fct_pass_play_evidence), never a sum of player credits. Grain (game_id, posteam); the defense's view is the
-- same row read by defteam. Counts only: every rate is formed by the reader over the games it sums.
--   charted_dropbacks  dropbacks with an FTN row and a rusher count (the denominator of r3 + r4 + r5)
--   r3 / r4 / r5       three or fewer / four / five or more pass rushers (FTN)
--   blitz / no_blitz   FTN counted a blitzer or none; a separate split (a blitz can still send four), over dropbacks
--                      whose blitzer count is known
--   sacks_charted / sacks_uncharted   sack plays with / without FTN's QB-fault flag; sacks_qb_fault = flagged
-- Identities (tested): sack_plays = sacks_charted + sacks_uncharted; r3 + r4 + r5 dropbacks = charted_dropbacks;
-- hit_or_sack_plays <= dropbacks; blitz + no_blitz dropbacks <= dropbacks.
{% set splits = [('r3', "rush_bucket = 'three_or_fewer'"), ('r4', "rush_bucket = 'four'"), ('r5', "rush_bucket = 'five_plus'"),
                 ('blitz', 'is_blitz'), ('no_blitz', 'not is_blitz')] %}
select
    game_id, posteam, defteam, season, season_type, week,
    count(*)::int                                                          as dropbacks,
    (count(*) filter (where is_sack))::int                                 as sack_plays,
    (count(*) filter (where is_qb_hit))::int                               as qb_hit_plays,
    (count(*) filter (where is_hit_or_sack))::int                          as hit_or_sack_plays,
    (count(*) filter (where rush_bucket is not null))::int                 as charted_dropbacks,
    {% for k, cond in splits %}
    (count(*) filter (where {{ cond }}))::int                              as {{ k }}_dropbacks,
    (count(*) filter (where {{ cond }} and is_hit_or_sack))::int           as {{ k }}_hit_or_sack_plays,
    (count(*) filter (where {{ cond }} and is_sack))::int                  as {{ k }}_sack_plays,
    {% endfor %}
    (count(*) filter (where qb_fault in ('qb_fault', 'not_flagged')))::int as sacks_charted,
    (count(*) filter (where qb_fault = 'qb_fault'))::int                   as sacks_qb_fault,
    (count(*) filter (where qb_fault = 'uncharted'))::int                  as sacks_uncharted
from {{ ref('fct_pass_play_evidence') }}
where posteam is not null
group by 1, 2, 3, 4, 5, 6
