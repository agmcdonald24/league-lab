-- MX-2 (docs/PLAY_EVIDENCE.md): mart_pass_rush_game's team counts are plays, and reconcile to fct_play game by game:
-- dropbacks = fct_play.is_dropback, sack plays = dropbacks that are sacks, QB-hit plays = dropbacks with a recorded hit,
-- hit-or-sack = the distinct plays of the two. Any row is a definition bug (a dropback lost or counted twice).
with plays as (
    select game_id, posteam,
           count(*)                                         as dropbacks,
           count(*) filter (where is_sack)                  as sack_plays,
           count(*) filter (where is_qb_hit)                as qb_hit_plays,
           count(*) filter (where is_sack or is_qb_hit)     as hit_or_sack_plays
    from {{ ref('fct_play') }}
    where is_dropback
    group by 1, 2
)

select coalesce(p.game_id, m.game_id) as game_id, coalesce(p.posteam, m.posteam) as posteam,
       p.dropbacks as play_dropbacks, m.dropbacks as mart_dropbacks,
       p.sack_plays as play_sacks, m.sack_plays as mart_sacks,
       p.qb_hit_plays as play_qb_hits, m.qb_hit_plays as mart_qb_hits,
       p.hit_or_sack_plays as play_hit_or_sack, m.hit_or_sack_plays as mart_hit_or_sack
from plays as p
full join {{ ref('mart_pass_rush_game') }} as m on m.game_id = p.game_id and m.posteam = p.posteam
where p.game_id is null or m.game_id is null
   or p.dropbacks <> m.dropbacks or p.sack_plays <> m.sack_plays
   or p.qb_hit_plays <> m.qb_hit_plays or p.hit_or_sack_plays <> m.hit_or_sack_plays
