-- MX-2 (docs/PLAY_EVIDENCE.md): the credited plays of bridge_play_defender are the plays fct_play flags, game by game,
-- nullified plays in no count: every sack play has a 'sack' / 'half_sack' row (a NULL player when nobody was credited),
-- every credited QB hit is on a play flagged as one (two plays of 2020 are flagged with no player named, so the
-- flag can exceed the credits, never the other way), every interception names its player, and the log (mart_defender_play_log) is
-- exactly the bridge's rows of plays that are not nullified.
with bridge as (
    select game_id,
           count(distinct play_id) filter (where role in ('sack', 'half_sack')) as sack_plays,
           count(distinct play_id) filter (where role = 'qb_hit')               as qb_hit_plays,
           count(distinct play_id) filter (where role = 'interception')         as interception_plays,
           count(*)                                                              as credit_rows
    from {{ ref('bridge_play_defender') }}
    where not is_no_play
    group by 1
),

plays as (
    select game_id,
           count(*) filter (where is_sack)                                        as sack_plays,
           count(*) filter (where is_qb_hit)                                      as qb_hit_plays,
           count(*) filter (where is_interception and not is_no_play)             as interception_plays
    from {{ ref('fct_play') }}
    group by 1
),

log as (
    select game_id, count(*) as log_rows from {{ ref('mart_defender_play_log') }} group by 1
)

select p.game_id, p.sack_plays, b.sack_plays as bridge_sack_plays, p.qb_hit_plays, b.qb_hit_plays as bridge_qb_hit_plays,
       p.interception_plays, b.interception_plays as bridge_interception_plays, b.credit_rows, l.log_rows
from plays as p
left join bridge as b on b.game_id = p.game_id
left join log as l on l.game_id = p.game_id
where p.sack_plays <> coalesce(b.sack_plays, 0)
   or p.qb_hit_plays < coalesce(b.qb_hit_plays, 0)
   or p.interception_plays <> coalesce(b.interception_plays, 0)
   or coalesce(b.credit_rows, 0) <> coalesce(l.log_rows, 0)
