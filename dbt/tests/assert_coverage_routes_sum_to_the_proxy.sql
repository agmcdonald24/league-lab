-- Man, zone and unlabelled dropbacks are the routes proxy split three ways: nothing lost, nothing counted twice.
select c.gsis_id, c.game_id, c.man_routes, c.zone_routes, c.unlabelled_routes, f.routes_proxy
from {{ ref('mart_player_game_coverage') }} as c
join {{ ref('fct_player_game') }} as f using (gsis_id, game_id)
where c.man_routes + c.zone_routes + c.unlabelled_routes <> f.routes_proxy
