-- MX-2 (docs/PLAY_EVIDENCE.md): mart_cb_rankings' pass_defenses / interceptions_credited in the 'season' window are the
-- corner's credited plays (bridge_play_defender, not nullified) in that regular season's games he has a PFR row in:
-- never more than his credited plays of the whole regular season, and equal to them when he has a PFR row in every game
-- he was credited in (checked on the pressure mart, which keeps has_pfr per game).
with credits as (
    select gsis_id, season,
           sum(pass_defense_plays) filter (where has_pfr) as pass_defenses,
           sum(interception_plays) filter (where has_pfr) as interceptions_credited
    from {{ ref('mart_defender_pressure_game') }}
    where season_type = 'REG'
    group by 1, 2
)

select r.gsis_id, r.season, r.pass_defenses, c.pass_defenses as bridge_pass_defenses,
       r.interceptions_credited, c.interceptions_credited as bridge_interceptions
from {{ ref('mart_cb_rankings') }} as r
left join credits as c on c.gsis_id = r.gsis_id and c.season = r.season
where r.window_label = 'season'
  and (r.pass_defenses <> coalesce(c.pass_defenses, 0) or r.interceptions_credited <> coalesce(c.interceptions_credited, 0))
