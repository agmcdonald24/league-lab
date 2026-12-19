-- PR 3: Sleeper's traded picks, one row per future pick that has changed hands (/league/<id>/traded_picks).
-- roster_id is the pick's ORIGINAL owner, owner_id its current owner, previous_owner_id the owner before the last move.
select
    league_id,
    season::integer        as season,
    round,
    roster_id              as original_roster_id,
    owner_id               as owner_roster_id,
    previous_owner_id      as previous_owner_roster_id,
    fetched_at
from {{ source('raw', 'sleeper_traded_pick') }}
