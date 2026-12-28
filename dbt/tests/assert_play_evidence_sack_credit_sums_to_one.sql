-- MX-2 (docs/PLAY_EVIDENCE.md): the credit over a sack play's 'sack' / 'half_sack' rows sums to 1.0 (one full sack, or
-- two halves), unless the play has a row with nobody credited. And a play is never both a full sack and a half sack.
select game_id, play_id, sum(credit) as credit, count(*) as credit_rows,
       count(*) filter (where role = 'sack') as sack_rows, count(*) filter (where role = 'half_sack') as half_sack_rows
from {{ ref('bridge_play_defender') }}
where role in ('sack', 'half_sack')
group by 1, 2
having (sum(credit) <> 1.0 and count(*) filter (where gsis_id is null) = 0)
    or (count(*) filter (where role = 'sack') > 0 and count(*) filter (where role = 'half_sack') > 0)
    or count(*) filter (where role = 'sack') > 1
