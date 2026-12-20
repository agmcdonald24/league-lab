{{ config(severity='warn') }}
-- rm1.0 (Build B): eligible RB carries + the RB kneels and scrambles excluded = the official RB carries (nflverse weekly
-- stats, game-date position), per game and team. A row is a gap to reconcile (an upstream revision, a position the two
-- files disagree on), never imputed; warn so a single upstream disagreement does not stop the nightly. 2025 and 2026
-- weeks 1-15 (2026-12-20): 0 rows.
select season, week, game_id, team, eligible_carries, rb_kneels, rb_scrambles, official_rb_carries, reconciliation_gap
from {{ ref('mart_rb_run_coverage') }}
where has_pbp and official_rb_carries is not null and reconciliation_gap <> 0
