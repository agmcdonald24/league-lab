-- The owner's decision of 2026-12-26 (docs/METRICS.md, "The last week that counts"): no lineup week after the league's
-- own final. The final is read here from the league's settings alone, so the test does not lean on the mart it checks.
with final as (
    select league_id, playoff_week_start - 1 + ceil(ln(playoff_teams) / ln(2))::int as last_week
    from {{ ref('dim_league_season') }}
    where is_current_season and playoff_week_start > 0 and playoff_teams > 1
)
select h.league_id, h.roster_id, h.week, f.last_week
from {{ ref('mart_league_roster_horizon') }} h
join final f using (league_id)
where h.week > f.last_week
