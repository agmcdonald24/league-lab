-- MX-1 (cbx1.0): the pool's median really is the middle of the ranked pool, for each of the three numbers: at least
-- half the ranked corners of a season x window sit at or below it, and at least half at or above (rounding allowed).
with p as (
    select season, window_label, n_ranked,
           count(*) filter (where targets_per_coverage_snap <= median_targets_per_coverage_snap + 0.00006) as t_low,
           count(*) filter (where targets_per_coverage_snap >= median_targets_per_coverage_snap - 0.00006) as t_high,
           count(*) filter (where adj_yards_per_target <= median_adj_yards_per_target + 0.006)             as y_low,
           count(*) filter (where adj_yards_per_target >= median_adj_yards_per_target - 0.006)             as y_high,
           count(*) filter (where passer_rating_allowed <= median_passer_rating_allowed + 0.06)            as r_low,
           count(*) filter (where passer_rating_allowed >= median_passer_rating_allowed - 0.06)            as r_high
    from {{ ref('mart_cb_rankings') }}
    where is_ranked
    group by 1, 2, 3
)
select * from p
where least(t_low, t_high, y_low, y_high, r_low, r_high) * 2 < n_ranked
