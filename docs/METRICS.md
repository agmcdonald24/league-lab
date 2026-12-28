# Metric contract

The registry of record is `dbt/seeds/metric_registry.csv` (name, version, numerator, denominator,
grain, status, notes); this file explains the rules behind it. Plan §6 is the source of the rules.

## Rules that apply to every rate

1. **Sum, then divide.** Season and window rates are computed from summed numerators and summed
   denominators, never by averaging per-game rates.
2. **Shared window.** The denominator is the team total *in the same games* as the numerator —
   by default the player's appearance games (`played = true`). Filters (weeks, season type,
   partial-game exclusion) apply to both sides identically. The denominator is never narrowed to
   the selected player; other positions' targets stay in it.
3. **Independent denominators.** Team totals come from `fct_team_game` (nflverse team file), not
   from summing player rows. A test verifies player sums never exceed team totals.
4. **Zero denominator → NULL.** Never 0, never ∞.
5. **Signed air yards** can make `air_yards_share` negative or above 100%; the value is kept and
   `air_yards_denominator_unstable` is flagged when team air yards ≤ 0. No generic 0–100% test.
6. **Unknown ≠ zero.** Missing snaps → `snaps_known = false`, `offense_snap_pct` NULL. Deferred
   metrics (first read, context splits, routes) are NULL/"unavailable" everywhere.

## Available in this build (v1.0)

| Metric | Definition |
|---|---|
| `target_share` | targets ÷ team targets (games appeared) |
| `carry_share` | carries ÷ team carries |
| `air_yards_share` | receiving air yards ÷ team passing air yards (signed; see rule 5) |
| `offense_snap_pct` / `avg_offense_snap_pct` | from snap counts (PFR); participation evidence, not routes |
| `adot` | receiving air yards ÷ targets |
| `catch_rate`, `yards_per_target`, `yac_per_reception`, `yards_per_carry` | as named |
| `completion_rate`, `yards_per_attempt` | as named |
| `dropbacks_excl_scrambles` | attempts + sacks suffered (player and team). Scrambles need play-by-play; the name says so |
| `targets_per_game`, `carries_per_game` | ÷ games played (appearance games) |
| recent form `*_l3`, `*_l5`, `*_std` | last 3 / last 5 appearance games in the same season & season type, ordered by week; denominators summed over the same games; season-to-date alongside |
| `points_current_scoring` | reference league's newest `scoring_settings` × nflverse stats (cross-year research, NFL-wide marts) |
| `points` (`fct_player_game_league`) | each *current* league-season's `scoring_settings` × nflverse stats, every NFL game (league pages, S-01a) |
| `points_recomputed` (league) | that season's `scoring_settings` × nflverse stats |
| `points_observed` (league) | Sleeper's own `players_points` — includes commissioner edits, bonuses, DEF |
| kicker streaming (realized) | started-kicker points per roster-week; common eligible weeks = weeks every roster started a K; changes and acquisitions counted from lineups/transactions |
| `lineup_efficiency` | points for ÷ Sleeper potential points (`ppts`) |

Appearance: `played = offense_snaps > 0 OR any of attempts/carries/targets/fg_att/pat_att > 0`.
`games_with_stats` counts nflverse stat rows (a player on the active roster with a zero line still
has one); `games_played` counts `played`.

## Manager's Edge metrics (v1.0, 2026-09-26)

| Metric | Definition |
|---|---|
| `points_expected` / `expected_per_game` | league scoring applied to ffverse expected stats (receptions, yards, TDs, 2-pt, INT for pass/rush/receive): the viewer's league on league pages (`mart_league_player_season`, S-01a), the reference league in the NFL-wide marts. No kicking or fumbles, so K expected points are NULL. `diff_per_game` = actual − expected in the same scoring; negative = producing below opportunity. The expected stats are built per target and per carry from air yards, field position and down, so depth of target is already allowed for (a short-route receiver's expected points are lower); a bad throw lowers the actual, not the expected (JB-4) |
| defense vs position | points (reference scoring) scored by opposing QB/RB/WR/TE/K against a defense, per game; season-to-date and last-4; rank 1 = allows the most. Regular season only. The same ranks appear as **Opp rank** on league pages |
| all-play | for each scored regular-season week, wins vs every other roster; season all-play win%; `expected_wins` = games × all-play win%; `luck_wins` = actual − expected |
| optimal lineup | best lineup from the players rostered that week using Sleeper observed points; greedy fill of fixed slots then REC_FLEX/WRRB_FLEX/FLEX/SUPER_FLEX (optimal for fixed slots + one flex type). `bench_points_left` = optimal − started; `lineup_efficiency` = started ÷ optimal. Validated against Sleeper's `ppts` (regular season): exact for 29/30 rosters |
| positional strength | sum of season ppg (the league's own scoring) over the top-N rostered players at a position (N = starting slots at that position); compared with the league median; rank 1 = strongest. **No page or pack reads it since B2** (superflex counted as a QB slot, FLEX never attributed): the roster views use § Roster value |
| availability | `rostered_by_*` from the current Sleeper roster payloads; free agent = not on any roster in that league. Team defenses (DEF) are not in the table (no NFL player id) |
| share trends | `target_share_trend` = last-3 share − season share (same for carries). Meaningless before 4 games |
| CB coverage context | PFR advanced defense when the defender was targeted: targets, completions, yards, TDs, passer rating allowed, aDOT, YAC, missed tackles; season-to-date; 2018+. The matchup page lists the opponent's LCB/RCB/NB (depth rank ≤ 2) from the latest depth chart. Not a shadow-coverage assignment |
| next matchup | next NFL week = first week with unplayed games; opponent from the schedule; bye when no game; injury = latest weekly report row |

## Trends (v1.0, 2026-09-26)

Every trend answers one question with two bars: *did the player's role change over his last three
games, and is the change bigger than his own week-to-week noise?*

| Term | Definition |
|---|---|
| window | the player's **last 3 played regular-season games** (`value_l3`) versus **every played game before them** (`value_prior`). Byes and DNP weeks are skipped, not counted as zero. Nothing is called before game 4 (`direction = insufficient`) |
| value | rate metrics are *sums over sums* inside each window (e.g. targets ÷ team targets over the 3 games), never the mean of three per-game rates; per-game metrics divide by games in the window |
| `change` | `value_l3 − value_prior`, compared with a **practical minimum** per metric (`seeds/trend_metrics.csv`: 3 points of target share, 5 of snap/carry/air-yard share, 1 target or 2 carries per game, 2 expected points, 3 fantasy points, 1 yard of aDOT, 3 pass attempts) |
| `z` ("Strength") | `(mean_l3 − mean_prior) ÷ (sd_game × √(1/3 + 1/n_prior))`, where `sd_game` is the standard deviation of the player's own per-game values this season. ±1 = beyond his usual noise; ±2 = a clear change. NULL when sd is 0 or there is no prior game |
| `direction` | **up** when `change ≥ min_change` *and* `z ≥ 1`; **down** symmetric; **flat** otherwise; **insufficient** below 4 games. `confidence` = strong (|z| ≥ 2) / moderate (≥ 1) / weak |
| `slope_per_game` | least-squares slope of the per-game value over game number, season-to-date (a smoother read than L3 vs prior; not used for direction) |
| `tags` ("Trend") | the up/down metrics spelled out, ordered by |z| — "↑ targets, ↑ snaps, ↓ aDOT" is more work at shallower depth; "↑ targets, ↑ aDOT" is a deeper role |
| `momentum` | mean `z` across the **opportunity** metrics only (targets/game, target share, air-yard share, carries/game, carry share, snap share, expected points; pass attempts for QBs). Fantasy points and aDOT are excluded on purpose: three touchdowns do not change a role. `opportunity_trend` = rising (≥ 1) / falling (≤ −1) / steady / insufficient |
| defense trend | points allowed to a position (current scoring, regular season) over the defense's last 3 games vs before, same `z` construction; **softer** when change ≥ 3 points and z ≥ 1, **stiffer** symmetric |

Metric positions: target/air-yard/aDOT metrics for RB/WR/TE; carry metrics for RB/QB; snaps and
expected points for all four; pass attempts for QB. Kickers and team defenses have no trends.

The older `target_share_trend` / `carry_share_trend` columns in `mart_player_availability` (L3 minus
season) are kept for the Waiver Wire sort; the trend marts supersede them for any judgement call.

## Scoring recomputation — approximations

| Sleeper key | Expression | Note |
|---|---|---|
| `fgmiss`, `xpmiss` | `fg_missed + fg_blocked`, `pat_missed + pat_blocked` | Sleeper treats blocked kicks as misses; nflverse separates them |
| `fgm_50p` | `fg_made_50_59 + fg_made_60_` | |
| `fum` | `fumbles_total` | any fumble |
| `fum_lost` | `fumbles_lost_total` | sack + rush + receiving fumbles lost |
| `st_td`, `fum_rec_td` | `special_teams_tds`, `fumble_recovery_tds` | |
| `fgmiss_0_19` … `fgmiss_50p` | `fg_missed_0_19` … `fg_missed_50_59 + fg_missed_60_` | nflverse has no per-distance blocked buckets, so a blocked FG scores 0 in a league with distance-bucketed misses (about 1% of attempts) |
| `pass_td_40p`, `rush_td_40p`, `rec_td_40p` (and `_50p`) | long-touchdown counts from play-by-play (`int_player_game_pbp`: touchdown plays with `yards_gained ≥ 40 / 50` by passer / rusher / receiver) | laterals credit the first receiver; 0 when a game has no plays loaded |
| `bonus_pass_yd_300/400`, `bonus_rush_yd_100/200`, `bonus_rec_yd_100/200` | `1` when `low ≤ yards < high` for the game | Sleeper's buckets are **exclusive** (100–199, 200+): a 210-yard game pays the 200+ bonus only. Kind `bonus` in the seed |
| **Expected points** | `stat` keys only (`league_points(…, include_bonuses=false)`) | a threshold on an expected yardage would pay deterministically at 100.0 and not at 99.9; in a league with bonuses, actual − expected carries the bonus points |
| DEF keys (`sack`, `int`, `pts_allow_*` …) | unmapped | team defense is out of MVP1; observed DEF points still come from Sleeper |
| position-conditional keys (`bonus_rec_te`, `bonus_rec_rb`, `bonus_rec_wr`), first-down keys (`*_fd`) | unmapped | the dbt test `assert_unmapped_scoring_keys_are_known` warns if a league uses one |

Reconciliation: `assert_recomputed_points_reconcile` warns on |observed − recomputed| > 0.5 for
QB/RB/WR/TE/K, in every configured league under that league-season's own settings. Differences are
information (stat corrections, unmodelled keys), not failures.

**Several leagues (per-league pricing, S-01a, 2026-09-27).** Two scales, one rule: *a league page
prices every player in that league's own current scoring; an NFL research page prices every player
and season in the reference league's scoring* (the first id in `LEAGUE_LAB_SLEEPER_LEAGUE_ID`;
`dim_league_season.is_reference_league`).

| Where | Scoring | Relations |
|---|---|---|
| League pages — Team Hub, Waiver Wire, Matchups start/sit, Trade Finder, League (manager profiles, draft), weekly packs: PPG, points, PPG (L3/L5), xPPG, PPG − xPPG, positional strength, keeper / roster-value ranks, draft season points | the selected league's **current** scoring | `fct_player_game_league` → `mart_league_player_season` → `mart_player_availability`, `mart_league_keeper_candidates`, `mart_league_positional_strength`; `mart_league_draft` via `chain_id` |
| Observed league history — standings, matchups, lineups, `points_recomputed` | that league-*season*'s own scoring (Sleeper's points) | `league_player_week`, `fct_league_matchup`, … |
| Rankings — projection v2 | the selected league's scoring | `mart_player_week_projections` |
| NFL research — Players, Trends, Receivers, defense vs position (and the **Opp rank** columns derived from it), the baseline projection formula, the projection features | reference scoring | `fct_player_game.points_current_scoring`, `mart_player_season`, `mart_player_recent_form`, `mart_player_expected_*`, `mart_defense_*`, `mart_player_week_features/_rankings` |

The per-league marts reuse the NFL-wide arithmetic — points over every stat row; PPG (1.1, 2026-12-26) = the
points of his appearance games ÷ those games (a touchdown or a fumble in a game he only played on special teams is in the
total and not in PPG; `mart_player_season.points_current_scoring_per_game`, a projection input, keeps every row's points on
top); L3/L5 = the last 3/5 appearance games of the season, xPPG and the difference over QB/RB/WR/TE game rows
with an expected row and an appearance (`games_with_expected`; no row for a game without a target, carry or throw, nor yet for a
new one), ranks over every NFL player at the position — so the reference
league's pages did not move by a cent (`assert_reference_league_matches_nfl_marts`), and
`assert_league_points_match_recomputed` holds every current league's per-game points equal to
`league_player_week.points_recomputed` for rostered players. Expected points stay without bonus keys
in every league. The metric-registry version for `positional_strength` still
reads 1.0: the seed was out of bounds for S-01a (see `docs/STATUS.md`). `scoring_diff_vs_reference`
still lists the keys where a league differs; the sidebar shows it under a one-line notice.

## Scoring spec (Wave I-C, IC-1, 2026-10-03; `league_lab.scoring.ScoringSpec`, `league_lab.scoring_audit`)

A league's rules as data, **per position**: what Sleeper's flat `scoring_settings` and MyFantasyLeague's position
groups both compile to (`from_sleeper`, `from_mfl`). It travels with the league (`league_scoring(league)` returns
the flat dict as a `LeagueScoring` carrying `.spec`; an MFL league's `mfl.scoring.spec` is its JSON); the flat dict
stays for the old readers (for MFL it is a summary, `flat_from_spec`).

| Part | Meaning | Example (MFL 70587 "Make Football Great Again") |
|---|---|---|
| `rates` | points per unit of a stat | `passing_interceptions: -3`, `fumbles_lost_total: -3`, 2-pt `2`; no `receptions` (no PPR) |
| `bands` | flat points once a game when `low ≤ stat < high + 1` (MFL's whole-number ranges) | RB `rushing_yards: (100, None, 10)`; WR / TE / QB `(75, None, 10)` rushing; TE `(75, None, 10)` receiving; QB `(250, None, 10)` passing; DEF `points_allowed: (0, 0, 10), (1, 3, 8)` |
| `distance` | per **play** by its length; every band holding the length pays (MFL's are disjoint; Sleeper's long-TD bonuses overlap the base rate) | `rushing_tds / receiving_tds / passing_tds / return_tds / fumble_recovery_tds: (0, 9, 6), (10, 39, 9), (40, 110, 12)`; K `fg_made: (0, 39, 3), (40, 49, 5), (50, 59, 10), (60, 99, 15)` |
| `steps` | MFL's `a/b` over a range: `base + a · floor((v − origin) / b)` while `low ≤ v ≤ high`; `thresholdPoints` t → base t, origin = the range's low | `rushing_yards: Step(10, None, 1, 10)` (1 a whole 10), QB `passing_yards: Step(20, None, 1, 20)` |
| `premiums` | per unit on top of `rates` for one position | Sleeper `bonus_rec_te 0.5` → TE `receptions: 0.5` |
| `unpriced` | events no stat line carries, with the platform's code and name | MFL `UY` "punt return yards"; Sleeper `def_st_ff` "special-teams forced fumble"; IDP groups |

Positions are QB RB WR TE K DEF; a unit prices with the position it stands for (`rules_for`: `TMQB` → QB, `TMPK` → K,
`TMDEF` / `Def` → DEF). Sleeper applies every key to every player, so its QB / RB / WR / TE / K (and `*`, a row with no
position) share one rule set; that is what keeps the house leagues' parity with the SQL macro.

**Actual lines** (`price_detail` / `compute_points_spec`, the scoring check): exact. A touchdown's length comes from
play-by-play (`analytics.fct_play`: `yards_gained` of the scoring play, passer / receiver / rusher) when the row's
count matches; else the row's `*_tds_40p / _50p` counts are exact at 40 and 50 and the split below 40 is interpolated
with the distance shares — said per row (`approximated_rows`). Proposed for the PO (dbt): `*_tds_10p` in
`int_player_game_pbp` → `fct_player_game`; the spec reads them when present and the check then needs no play-by-play.

**Projected lines** (`expected_frame`, what `price_lines` uses for any non-Sleeper spec, and for a Sleeper spec only
under `LEAGUE_LAB_EV_PRICING=1`):
* rates and premiums linear;
* `steps` at the **expected whole units** (`expected_floor_units`: Σ_j P(X ≥ origin + j·b)), not linear. MFL pays per
  whole 10; the brief suggested linear for an expectation, but M2 measured linear 0.3–0.5 a game too high per
  yardage stat on a 70587-style scoring (weekly bias QB −0.87 → −0.09 with the floor) — so the floor's expectation;
* a flat band at its probability, points × P(low ≤ X < high + 1 | projected mean) — M2's fitted curves
  (`scoring_ev.prob_at_least`), else (marked fallback) a normal with sd = a + b × mean (`SPREAD_FALLBACK`,
  placeholders). An MFL league always prices bands this way (a projected 249 vs 251 passing yards is not a 10-point
  difference); a Sleeper league keeps all-or-nothing on the mean until M2's yes;
* a distance band = projected TDs × Σ band points × the share of that family's TDs in the band at the position
  (`scoring_ev.td_distance_share`, else the placeholder shares `TD_SHARE_FALLBACK`: receiving ≥ 10 yd 0.55, ≥ 40 0.12;
  rushing 0.35 / 0.06; passing 0.60 / 0.14 — not measured here).

**K and DEF** price through kd1.0 (`kdef.price`) on a Sleeper-shaped dict from the spec (`kd_flat`): a Sleeper spec
hands back its own settings (no change); MFL: FG by distance onto Sleeper's buckets (50+ = the 50–59 band),
points-allowed bands onto Sleeper's by the average over each bucket's points (70587: 1–3 → 8 is 4.0 on 1–6), a
defensive / return TD at its expected points by distance.

**Parity.** For a Sleeper spec, `price_lines` is the flat path bit for bit (`compute_points_frame` on the same dict),
so the house leagues' projections did not move; `tests/test_scoring_spec.py` holds `compute_points_spec ==
compute_points` on every `tests/test_scoring.py` row and on 2,000 random lines each for Scrubs, the dynasty and a TE
premium + long-TD scoring (`compute_points` = the SQL macro, `tests/test_scoring.py`).

**The scoring check** (`scoring_audit.check`, `GET /api/league/scoring-check?league=&week=`, cached a day): for a
complete week (the clone: weeks 1–2), every rostered player's points as the platform scored them (Sleeper:
`analytics.league_player_week.points_observed`, else `staging.stg_sleeper__matchup_players`, else the matchups call's
`players_points`; MFL: `weeklyResults` per-player `score`) against `price_detail` on his `fct_player_game` line (a
`TMQB` = the team's QBs' summed line, `TMPK` the team's kickers', a defense `mart_kd_week`'s outcome line). `n` counts
rostered players matched to an NFL player who played or scored; `within_0_1`, `within_1`; each miss has
`likely_rule` — one of our pieces whose removal closes the gap to within a point (`band:rushing_yards:100`), one
event of a rate we may have counted differently (`count:sacks`), a touchdown or 2-pt we cannot see, or
`unexplained`; `suspect_rules` counts them. House leagues also compare with the dbt macro's twin
(`fct_player_game_league.points`): `sql: {n, agree, disagree}`.

Results on the clone (2026-09-26 snapshot): League of Scrubs week 1 146 / 146 within 0.1, week 2 144 / 144; the
dynasty 219 / 219 and 228 / 228; the SQL macro agrees on all of them (136 + 133, 219 + 228); the Test League 151 / 151
and 144 / 144 (by construction); MFL 70587 week 1 162 / 163 within 1 (161 to the tenth; the miss: Kansas City's
defense, 14 vs 12 — one sack more in MFL's count), week 2 156 / 156 (155 to the tenth).

## Play-by-play metrics (v1.0, Phase 2, 2026-09-26)

Source: nflfastR play-by-play (`fct_play`, one row per play, 2016+), NFL participation
(`bridge_play_participation`, players on the field, 2016 → last completed season) and FTN Data
charting (`fct_play_charting`, 2022+, CC-BY-SA 4.0 — attribute FTN Data when publishing).

### Eligibility flags (`fct_play`)

| Flag | Definition | Reconciliation |
|---|---|---|
| `is_no_play` | `play_type = 'no_play'` or `play_deleted` — nullified / no play. Kept, never counted | — |
| `is_pass_attempt` | ball thrown (completion, incompletion, interception **or spike**); sacks excluded | = team `attempts` in 5,340 of 5,344 team-games 2016–2026 (official stats count spikes) |
| `is_target` | pass attempt to an identified receiver, **excluding two-point tries** | = nflverse weekly `targets` in 4,533 of 4,533 player-weeks (2025); 5,342 of 5,344 team-games all seasons |
| `is_rush_attempt` | rush attempt incl. scrambles and kneels, excluding two-point tries | = nflverse weekly `carries` (1 player-week differs, Ogunbowale 2024) |
| `is_sack` / `is_scramble` | sack on a real play / `qb_scramble` on a run play | sacks = team `sacks_suffered` everywhere |
| `is_dropback` | `qb_dropback` on a real play, no two-point tries = attempts − spikes + sacks + scrambles | identity holds in every team-game |
| `is_two_point` / `is_two_point_target` | two-point conversion try; targeted two-point throws flagged separately | never a target, carry or dropback |
| `is_kneel`, `is_spike`, `has_penalty`, `is_aborted` | as named | spikes are attempts but not dropbacks; kneels are carries but not dropbacks |

### Context (`fct_play`, `mart_player_context`)

* **half**: `H1` / `H2` / `OT` (overtime separate). **score_state** from the offense's *pre-snap*
  differential: trailing 9+, trailing 1–8, tied, leading 1–8, leading 9+ (raw score and clock kept).
  **down_distance**: 1st; 2nd short (≤3) / medium (4–6) / long (7+); 3rd/4th short / medium / long.
  **field_zone**: own half, opp half (21–50), red zone 11–20, inside 10. **qb**: the passer on throws
  and sacks, the rusher on scrambles.
* `mart_player_context` (player × season × split × bucket): the player's targets, receptions, yards,
  first-read targets, carries and routes proxy in the bucket, next to the **team's** dropbacks,
  targets, carries and first-read targets in the same bucket over the same games (the games the
  player appeared in). A row exists for every bucket the team saw in those games, so 0 is a real
  zero. Test: halves sum to the season mart's totals.

### First-read target share

`first_read_target_share = player first-read targets ÷ team first-read targets` over the player's
appearance games (plan §6 definition, sums over sums, same window rules as target share).

`read_thrown` coding, **verified against the data** (every season 2022–2026):

| Code | Meaning | Evidence |
|---|---|---|
| `1` | first (primary) read | the majority code on targeted throws in every season (≈52%), where the first read is expected |
| `2` | second read or later | ≈11% |
| `CHK` | checkdown | ≈13% (one 2022 row is `" CHK"` with a leading space — trimmed) |
| `DES` | designed throw (screens, many RPOs) — **kept separate, never a first read** | ≈9% |
| `SD` | scramble drill | ≈6% |
| `0` (2023+) / `NULL` (2022) | **uncharted / not a throw** | sits on every run, kickoff and punt (≈19.8k plays a season) and on 2–3% of pass attempts — the same slice that is `NULL` in 2022 |

The nflreadr dictionary describes `0` as "first read from 2023"; the data contradicts it (a first-read
rate of 2% is impossible), so League Lab follows the data. `MVP1_PLAN.md` §6 carried the dictionary's
wording; treat this section as the correction.

Stored with every rate: `first_read_targets`, `team_first_read_targets`, `charted_targets`
(targets with any read code), `charting_coverage` (team charted ÷ team targets), `designed_targets`,
`checkdown_targets`, `later_read_targets`, `scramble_drill_targets`, `first_read_metric_version`.
Uncharted targets are never assumed to be first reads. `first_read_rate_of_targets` (first reads ÷
the player's own charted targets) is a different question and is published separately.

Manual reconciliation (plan §9.6), PHI vs DAL 2025 week 1: 20 PHI targets, 20 charted; first reads on
Dotson (51-yd, 3rd-and-6), D. Smith (1st-and-10, Q3) and A.J. Brown (2nd-and-11, Q4) — three by hand,
`team_first_read_targets = 3` in the mart; Goedert 7 targets, 5 checkdowns, 0 first reads; Brown
`first_read_target_share = 1/3`.

### Routes proxy, TPRR / YPRR proxy, route participation

* `routes_proxy` = dropbacks (`is_dropback`) the player was on the field for, from participation,
  **receiving positions only** (WR/TE/RB/FB/HB). It is a proxy: presence is not a route (blocking
  tight ends, chip-and-release backs), so it runs ≈10–15% above the charting services — Chase 2024:
  705 vs ≈615 published. `NULL` when the game has no participation row (unknown, not zero).
* `tprr_proxy` = targets ÷ routes_proxy and `yprr_proxy` = receiving yards ÷ routes_proxy over
  participation-covered games — **lower bounds**; compare players with each other, not with
  published TPRR/YPRR.
* `route_participation` = routes_proxy ÷ team dropbacks with participation data: the passing-down
  analogue of snap share.
* Participation files are published after each season's postseason, so the current season has no
  routes proxy in-season. A licensed feed imported with `league-lab import-routes` fills `routes`,
  `targets_per_route_run`, `yards_per_route_run` (no proxy label) — CSV contract in
  `src/league_lab/ingest/routes_feed.py`.

### Dropbacks

`dropbacks` (team and QB) = attempts − spikes + sacks + scrambles from play-by-play. The stats-only
`dropbacks_excl_scrambles` (attempts + sacks) is kept next to it; where both exist the play-by-play
version is the one to use (plan §6: dropbacks include scrambles).

## Rankings — baseline projection and backtest (v1.0, 2026-09-26)

### Feature snapshot (`mart_player_week_features`)

One row per rostered QB/RB/WR/TE and regular-season week in which his team plays. Every feature is
**as of the games before that week** (test `assert_features_never_peek`): the player's latest played
game before the week supplies season-to-date / last-3 / last-5 PPG, expected points, shares and snaps;
the previous season supplies `prev_ppg` / `prev_xppg`; the opponent's points allowed to the position
and the league average are computed over games before the week; the Vegas implied team total is
`(total ± spread) / 2` from the closing line; the injury report is the week's own. For the upcoming
week the universe is the latest published roster. `no_history` marks players with neither in-season
nor previous-season games (projected from position averages).

Finished `f_*` inputs never contain NULL: season form falls back to last season, then to the position's
regulars' mean PPG from the previous season (`pos_prev_ppg`, itself as-of). `f_sample` runs 0 → 1 over
the first six games so the interaction terms fade last season out.

### Projection (`mart_player_week_rankings`)

`proj_points = intercept + Σ weight × feature`, per position, weights in `seeds/ranking_weights.csv`
(ordinary least squares on 2019–2022 played player-weeks, `league-lab fit-rankings`; test
`assert_rankings_apply_seed_formula` keeps SQL and seed identical). Contributions are grouped as
**form** (xPPG L5, PPG season / L3 / previous and the fade interactions), **usage** (L3-vs-season
target/carry share, L3 snap share), **matchup** (opponent allowed − league average), **Vegas**
(implied team total) and **home**. `is_rankable` excludes Out, Doubtful and IR; ranks are per
season-week-position among rankable players.

| Feature | QB | RB | WR | TE |
|---|---|---|---|---|
| `intercept` | +0.260 | −0.721 | −1.323 | −1.804 |
| `f_xppg_l5` | +0.095 | +0.143 | +0.212 | +0.255 |
| `f_ppg_std` | +0.271 | −0.064 | −0.008 | −0.000 |
| `f_ppg_l3` | +0.133 | +0.152 | +0.047 | +0.012 |
| `f_ppg_prev` | +0.168 | +0.116 | +0.154 | +0.197 |
| `f_ppg_std_x_sample` | +0.038 | +0.404 | +0.364 | +0.286 |
| `f_ppg_prev_x_nosample` | +0.016 | +0.380 | +0.390 | +0.275 |
| `f_opp_allowed_diff` | +0.145 | +0.065 | +0.018 | +0.071 |
| `f_implied_total` | +0.103 | +0.039 | +0.053 | +0.072 |
| `f_home` | +0.466 | +0.147 | +0.087 | −0.033 |
| `f_target_trend` | — | −3.995 | −1.754 | −1.489 |
| `f_carry_trend` | +7.883 | +1.633 | — | — |
| `f_snap_l3` | +1.942 | +4.197 | +2.472 | +2.564 |
| player-weeks / R² (train) | 2,469 / 0.31 | 5,931 / 0.35 | 8,856 / 0.28 | 4,449 / 0.27 |

Reading the weights: expected points and season PPG (through the fade term) carry most of the load;
last season matters until about game six; the **negative** target-trend weight says a last-3 target
share above the season share partly reverts — a hot streak is treated as partly noise; the opponent
term is worth about 0.07–0.15 points per point of "allowed above average", i.e. matchups move a
projection by a point or two, not five; QBs get the biggest home bump.

### Backtest (`league-lab backtest`, `mart_backtest_summary`)

For each held-out season-week-position, on players who played: **Spearman** rank correlation between
the scorer's order and actual points; **top-N hit rate** (N = 12 QB/TE, 24 RB/WR) = share of the actual
top-N the scorer's top-N contained; **MAE** in points; the actual PPG of the scorer's top-N next to the
true top-N (the ceiling). Scorers: the baseline and three naive rankings — season PPG to date,
last-3 PPG, expected points L5 — built from the same as-of inputs.

2023–2025 (weights fitted on 2019–2022, mean over 54 season-weeks per position):

| Pos | Baseline Spearman | Best naive | Gap | Baseline hit rate | Best naive hit rate |
|---|---|---|---|---|---|
| QB | 0.501 | 0.469 (xPPG L5) | +0.032 | 51.9% | 51.7% |
| RB | 0.670 | 0.644 (season PPG) | +0.026 | 62.3% | 61.7% |
| WR | 0.604 | 0.565 (season PPG) | +0.039 | 46.4% | 44.1% |
| TE | 0.573 | 0.524 (xPPG L5) | +0.048 | 46.3% | 44.4% |

The baseline has the higher Spearman in all 12 position-seasons. The levels are the honest part:
weekly fantasy points are mostly noise, a 0.6 rank correlation is a good weekly ranking, and a
top-24 WR list catches under half of the actual top 24. Any later model (ML or otherwise) must beat
this table on the same harness, out of sample, before it replaces the baseline.

## Projection v2 — stat-line projections with an interval (v2.0, 2026-09-26)

Plan M-01 / M-03. Code: `league_lab.projections`; tables `ops.projections`, `ops.projection_backtest`,
`ops.projection_importance`; marts `mart_player_week_projections`, `mart_projection_backtest`,
`mart_projection_importance` (U-15).

### What is projected

Per position, one gradient-boosted regressor (scikit-learn `HistGradientBoostingRegressor`, fixed
hyperparameters, Poisson loss for counts and touchdowns, squared error for yards) per **stat-line
component**: QB — attempts, passing yards/TDs/INTs, carries, rushing yards/TDs, fumbles lost; RB —
carries, rushing yards/TDs, targets, receptions, receiving yards/TDs, fumbles lost; WR — the RB list
with receiving first; TE — targets, receptions, receiving yards/TDs, fumbles lost. Other components
are 0 for that position.

**Points** (`proj_points`) = the projected line put through a league's scoring map
(`league_lab.scoring.compute_points`, stat keys + yardage bonuses; long-TD keys are not projected).
One row per configured league, so two leagues with different scoring get different boards — the
first honest multi-league projection (S-01 for projections).

**Floor / ceiling** (`p10`, `p90`; `p50` = projection + median miss, informational) = quantile
regressors of the **miss around the priced line** (the league's actual points minus the line),
on the same features plus the line. The misses they learn from are **out-of-fold**: components
fitted on the odd training seasons price the even ones and vice versa, so the residuals are the
size of real forecast errors, not in-sample fits. (Quantile regression of raw points fails at
P10: a fifth of played WR weeks score 0, the initial constant sits on that mass and the model
never leaves it — the first attempt put every WR's floor at 0.) The three are made monotone by
sorting, then **split-conformal calibrated**: fitted on all training seasons but the newest, the
newest measures how far actuals fall outside [P10, P90], and both ends are widened by the 80th
percentile of that miss. Coverage on data the model never saw is reported, not assumed. **The
board ranks by `proj_points`** (the priced line) among rankable players (Out / Doubtful / IR
excluded, like the baseline); the interval belongs to that projection. **Plan D6** adds the 50% range
(`p25`, `p75`, "most weeks") with the same machinery: § Ranges and decisions.

### Features (all as-of the week; NULL allowed — the model treats "not known yet" as information)

Week, games to date, `f_sample`; season-to-date / last-3 / last-5 PPG and xPPG (reference scoring),
points SD; last season's PPG / xPPG / snap share / per-game component rates; position prior (last
season's regulars); target / carry / snap / air-yards shares (season, last 3); first-read share
(FTN, in-season); red-zone targets and carries per game; **per-game rate of every component,
season to date and last 3**; opponent's points allowed to the position (season, last 4, rank, league
average); implied team total, spread, total, home; Questionable flag. **Excluded on purpose:** the
routes proxy / route participation (the participation file arrives after the postseason, so it would
be NULL all season in production — the first backtest leaned on it for TEs and overstated the live
board). Feature list: `projections.FEATURES`.

### Backtest (`league-lab backtest-v2`, `mart_projection_backtest`)

Walk-forward: each held-out season N is scored by a model trained on 2016…N−1 (calibrated on N−1),
per league, on players who played, same harness as the baseline (Spearman, top-N hit rate, MAE)
plus **coverage_80** (share of actuals inside [P10, P90]), the pinball losses and the mean interval
width. Three scorers per league-season-week-position: `v2_p50`, `v2_points` (the priced line) and
`baseline` (the OLS formula, priced in reference scoring, scored against the league's actuals —
i.e. what a non-reference league saw before v2). Results are in `docs/STATUS.md` and on the page.

### Production (`league-lab project`, nightly)

Fits on every completed season (no calibration-season loss for the components; the interval gives
up one), projects every week of the current season for every configured league, writes
`ops.projections`; `mart_player_week_projections` adds names, context, the outcome priced under the
league's own scoring (`league_points` macro over the component outcomes) and `rank_pos`. Everything
shown for the current season is out of sample. Refit cadence: every refresh (≈1–2 min); a
hyperparameter change is a new `MODEL_VERSION`. Every week is re-projected by each refit, but only the
weeks that have not kicked off are **written**: a started week keeps the rows it had (next section).

### What drives the projection — importance (v2.0, plan U-15, 2026-09-30)

**Before U-15** Rankings showed the permutation importance of the **P50 interval model** (`importance()`,
written by `backtest-v2`): its inputs are the features *plus the priced line*, and the priced line
dominated, so "price line 0.017, snap 0.007" described the model that places the floor and ceiling around
the projection, not the projection. Those rows stay in `ops.projection_importance`, labelled
`model = 'quantile_p50'`, `component = 'p50_residual'`, and are no longer shown.

**Now** (`component_importance`, `importance_after_project`; rows `model = 'component'`):

* **Which models.** The component models (one per stat per position, `COMPONENTS`) that make the projection.
  They are measured as a **twin** of the production fit: same features, hyperparameters and training filter,
  fitted on the production window minus its newest season (`fit_seasons` 2016–2024) and scored on that newest
  season (`eval_season` 2025) — the models that grade 2025 in the walk-forward backtest. *Why not the
  production models on 2025* (the newest training season itself): both were measured on the clone. The top
  input per position is the same, but scoring rows a model was fitted on overstates what it memorised — QB
  rushing yards per game this season 0.20 points in-sample vs 0.05 held out, implied team total 0.34 vs 0.18;
  over all 74 inputs the two orders correlate 0.68 (QB), 0.80 (RB), 0.62 (WR), 0.58 (TE), top-10 overlap
  7, 9, 8, 6 of 10. The page shows the held-out number, consistent with "graded on seasons it never saw".
* **Scrambling.** Per input, `IMPORTANCE_REPEATS` = 5 shuffles of that column across the season's rows
  (`numpy` `default_rng(0)`, drawn for every input in `FEATURES` order, so an input that never varies — it
  scores 0 — never shifts the others); every component re-predicted from the scrambled matrix, clipped at 0
  like the board. `importance` = mean rise in error, `importance_sd` = its standard deviation over the 5.
* **Error: MAE, not Poisson deviance.** MAE is in the stat's own unit (targets, yards …), so times the points
  a unit is worth it is points; a deviance has no points equivalent.
* **One number per input per position** (`component = 'total'`, `unit = 'points'`): the rise in the MAE of the
  **priced line** against the points the player actually scored, both in the **reference league's scoring**
  (League of Scrubs; `unit_points`: 0.5 a catch, 0.1 a yard, 6 a TD, 0.04 a passing yard, 4 a passing TD, −1 an
  INT, −2 a fumble lost; it has no bonus keys, so a stat line's points are exactly that sum). This weights each
  component by its **points per unit** (not by its share of points) and adds the errors *before* taking the
  absolute value, so errors in different stats offset or compound the way they do in the projection, and the
  stats the model does not project (a WR's pass) stay in the actual points like the board's misses. Checked
  against the alternative the plan offered — the per-component rises weighted and summed
  (`importance_points` summed over components): the two order the 74 inputs almost identically (Spearman
  0.97–0.98 per position, top-10 overlap 8–9 of 10), so the choice moves the numbers, not the story.
  Targets, carries and attempts are worth 0 points per unit, so an input that moves only the targets model adds
  no points of error: volume matters through the catches, yards and touchdowns it predicts
  (`tests/test_projection_importance.py`).
* **Per stat** (`component` = the stat, `unit` = the stat): the rise in that component's MAE in its own unit,
  and `importance_points` = rise × |points per unit|, for a breakdown; `baseline_mae` is the unscrambled MAE
  (points for `total`), `n_rows` the rows scored.
* **Cadence.** Written by `league-lab project` after the projections, lineups and waiver moves, **once per
  `MODEL_VERSION` × training window** (`train_seasons` of the production fit); later runs keep it (the nightly
  restores the table from the hosted copy with the rest of `ops`). `projections.run_importance()` forces a
  recompute. It never reads or changes the production models: the board is byte-identical with or without it.
* **Published** by the view `mart_projection_importance` (`importance_rank` per model version × model × position
  × component; added to the `make project` / nightly projection-marts `--select`) and shown in Rankings' "The
  model" expander: top 10 per position, plain names from `projections.FEATURE_LABELS` (every input has one,
  tested), as "points of error added". Caveats said on the page: inputs that move together (targets and catches,
  a season and its last 3 games) share the credit, so each looks smaller than it is; importance is not cause.

### Decision record (plan B5, 2026-09-29): a week's board is frozen at its first kickoff

**Rule.** `league-lab project` rewrites a league-week's rows in `ops.projections` on every refit until
the week's **first kickoff** (`min(dim_game.kickoff_at)` over the season-week, every game type); from
then on the rows are never deleted or rewritten (`projections.freeze_plan`, applied by
`_write_projections` in one transaction). The first refit after kickoff labels the kept rows:

| `frozen_source` | `frozen_at` | Meaning |
|---|---|---|
| NULL | NULL | live board: the week has not kicked off (or has, and no refit has run since — it is labelled on the next one) |
| `kickoff` | the kept rows' `fitted_at` (always before the first kickoff) | **the board as published before kickoff** — what a manager saw when setting a lineup. The last refit before kickoff wins: with the nightly at 07:37 ET (GitHub Actions; 08:00 on the Mac) that is Thursday morning's board |
| `refit` | NULL | the week was already under way when its rows were locked: **2026 weeks 1–3**, played before this rule existed (their rows are the refit of 2026-09-26 23:53 UTC, after weeks 1–3 had kicked off), or a league-week first projected after its kickoff (a league added mid-season). Not a kickoff record, and the page says so |

A week without a scheduled kickoff counts as not started. To re-project a frozen week on purpose (a bug
fix), delete its rows by hand; the next refit writes it back labelled `refit`. Test:
`assert_frozen_projections_precede_kickoff` (a `kickoff` row's `frozen_at` equals its `fitted_at` and
precedes the week's first kickoff — kickoff times, not run times, since every scheduled game has one;
`refit` rows have no `frozen_at`; nothing written after kickoff is left live; one label per league-week).

**Why a column on `ops.projections`, not a separate `ops.projection_snapshots` table.** The acceptance
("after two consecutive `project` runs the played weeks' rows are byte-identical") is about
`ops.projections` itself; with a label on the table the row a manager saw is the only row there is, so
`mart_player_week_projections`, the Rankings board, the drift and the hosted copy (0.5 GB budget) need
no second copy, no "prefer the snapshot" join and no reconciliation of two versions of a played week.
What is given up: the refit values of a played week are no longer kept anywhere (they were never shown
after kickoff anyway), and the freeze is per week, not per game — a Sunday player's board is fixed at
Thursday's first kickoff, so Friday–Sunday injury news does not reach it (a per-game freeze is a
possible refinement).

### Drift (`league-lab drift`, `ops.projection_drift`, `mart_projection_drift`; plan M-06)

Once a week of the projected season has been played, the board (frozen at kickoff, B5) is scored the way the backtest
scores a held-out season: per league × week × position, on players who **played** and were
**rankable** (the board the page shows), projection = `proj_points`, actual = `points_actual` (the
league's own scoring), with the same harness — Spearman, top-N hit rate (QB/TE 12, RB/WR 24), MAE,
`coverage_80` (share of actuals inside [P10, P90]), mean P90 − P10 — and the same 8-player minimum.
`games_played / games_scheduled` mark a week still being played (Thursday night only is a handful
of players from two teams): its rows are written and refreshed nightly, but the season view averages
**complete weeks only** and reports the other as `week_in_progress`. The view sets each position's
season means next to the backtest's `v2_points` means over its held-out seasons (`backtest_*`).
Written at the end of every `league-lab project` and by `league-lab drift` on demand. **Scored on the
frozen board (B5):** the projection is read from `ops.projections` itself (rounded like the mart), i.e.
for a week that has kicked off the rows kept at kickoff, even if the mart has not been rebuilt since;
outcomes, availability and games come from `mart_player_week_projections` as last built (in the nightly
the full `dbt build` runs first, so they are that night's). `frozen_share` = share of the scored rows
whose `frozen_source` is `kickoff`; a week scored on `refit` (or not yet labelled) rows has 0, and the
view carries the player-weighted `frozen_share` over complete weeks plus `refit_weeks`, so the page says
"scored on the board as shown before kickoff" or "refit values" (2026 weeks 1–3 are refit values: they
were played before the freeze existed; their numbers did not move when B5 was deployed).
Scope difference from the backtest: the backtest scores every player who played, the drift only
rankable ones (Out / Doubtful / IR who played anyway are left out, as on the board). A few weeks are a small sample: read a gap to the backtest as a
question, not a verdict, until mid-season.

### NFL-wide outputs (plan F1, Wave F, 2026-10-02): reference scorings, `ops.projection_lines` / `_ranges`, `ops.kd_lines` / `_ranges`

The stat line is league-independent (`docs/ANY_LEAGUE.md`), so `league-lab project` now writes it once for the NFL
and the ranges once per **reference scoring**, not per house league. Same model (v3.0 / kd1.0), same fits.

**Reference scorings** (`dbt/seeds/reference_scorings.csv` → `analytics_seeds.reference_scorings`: `name`, `label`,
`scoring_settings` jsonb; read by `projections.reference_scorings`, the seed file when the table is not built yet):

| `name` | label | what it is |
|---|---|---|
| `scrubs` | Half PPR, 4-pt pass TD | League of Scrubs' `scoring_settings`, copied from `dim_league_season` on 2026-10-02 (Sleeper's defaults at half PPR; K and DEF keys) |
| `dynasty` | Full PPR, 6-pt pass TD, yardage and long-TD bonuses | Forever Unclean Dynasty's, copied the same day (−2 per INT, 0.05 per passing yard, 300/400-yard, 100/200-yard and 40+ TD bonuses) |
| `ppr` | Full PPR, 4-pt pass TD | Sleeper's defaults (= `scrubs`) with 1 point per catch |
| `standard` | Standard (no points per catch), 4-pt pass TD | Sleeper's defaults with 0 per catch |
| `te_premium` | Full PPR plus 0.5 per tight-end catch, 4-pt pass TD | `ppr` + `bonus_rec_te` 0.5 |

**What is fitted.** The residual quantile models (P10 / P25 / P50 / P75 / P90 and the per-tier conformal widening)
are fitted once per reference scoring (`PositionModel.quantiles[(scoring_name, q)]`); the component models once
(they are league-free). Each regressor has its own seed, so a reference's models are exactly what a league with that
scoring had before (the log's per-tier widening for `scrubs` / `dynasty` equals League of Scrubs' / Forever Unclean's
before F1, to the printed digit). A house league is matched to the reference that **is** its scoring
(`projections.exact_reference`: the same non-zero weights, within 1e-9, on the keys a projected QB–TE line can carry
— `scoring.priced_keys(scoring, ALL_COMPONENTS)`; kicking, 2-point, long-TD and defense keys do not decide). A house
league no reference is (its commissioner changed the scoring) is fitted on its own, as before F1, with a warning:
add its scoring to the seed. Cost: the residual models are most of `project`; five scorings instead of two.

**The tables** (one copy for every league; the B5 freeze applies to each, below):

| Table | Grain | Columns |
|---|---|---|
| `ops.projection_lines` | season × week × gsis_id (QB–TE) | `model_version`, `fitted_at`, `train_seasons`, `position`, the 12 `proj_*` components, `frozen_at`, `frozen_source` |
| `ops.projection_ranges` | scoring_name × season × week × gsis_id | `position`, `model_version`, `fitted_at`, `proj_points` (the line priced in the scoring, `scoring.compute_points`, bonuses included), `p10`, `p25`, `p50`, `p75`, `p90`, `frozen_at`, `frozen_source` |
| `ops.kd_lines` | season × week × position × unit_id (K, DEF) | `model_version` (kd1.0), `fitted_at`, `train_seasons`, the K line (`proj_fg_made_0_19` … `proj_fg_made_50p`, `proj_fg_missed` and its split `proj_fg_missed_*`, `proj_pat_made`, `proj_pat_missed`) or the DEF line (`proj_sacks`, `proj_interceptions`, `proj_fumble_recoveries`, `proj_forced_fumbles`, `proj_def_tds`, `proj_st_tds`, `proj_safeties`, `proj_blocked_kicks`, `proj_points_allowed`, the bucket probabilities `proj_pa_0` … `proj_pa_35p`), the other position's columns NULL; freeze labels |
| `ops.kd_ranges` | scoring_name × season × week × position × unit_id | `proj_points` = `kdef.price` of the line in the scoring, `p10` / `p50` / `p90` = `kdef.interval(proj_points, offsets)`, the offsets `off_p10` / `off_p50` / `off_p90` (fitted per scoring × position on the out-of-fold residuals, constant over the season); no rows for a scoring that pays nothing for the position |

`unit_id` is the kicker's gsis_id or the Sleeper defense id (`KC`, `LAR`) — `ops.projections.gsis_id` of the same K /
DEF row. **Pricing a K / DEF in any scoring**: `proj = kdef.price(line, position, scoring, "proj_")`, then
`kdef.interval(proj, (off_p10, off_p50, off_p90))` with the offsets of the reference the league is matched to (sort,
P10 ≥ 0, P90 ≥ the projection, P10 ≤ P50 ≤ P90).

**The house leagues' `ops.projections`** (the Streamlit console, drift, the backtest's record, lineups, waivers read
it) is derived from the same numbers: QB–TE rows = the line priced in the league's own scoring (`proj_points`) and
the P10–P90 of the reference the league is (`projections.house_rows`, which refuses a reference whose price of the
line differs by more than 1e-6); K / DEF rows = `kdef.predict_kd` in the league's scoring from the same lines and
the same offset fit as `ops.kd_ranges`. Tests: `assert_house_projections_are_the_nfl_wide_rows` (line, P10–P90,
label and `fitted_at` equal to 1e-9 for every week, no row on one side only), `assert_projection_ranges_price_the_lines`
(`proj_points` = the line re-priced by the SQL `league_points` macro, 1e-6, `scrubs` only since Wave I-D: the dynasty's
bonuses are priced at their probability by `scoring.price_projected` under `LEAGUE_LAB_EV_PRICING`, which the macro
cannot express — `tests/test_projections_ev.py` pins its nightly and request-side prices equal instead).

**The freeze (B5) on the new tables.** The same `freeze_plan`, relabel and repair as `ops.projections`, with one
`fitted_at` and one `now` per run for every table. Freeze unit: the week for the line tables, the scoring × week
for the range tables (a reference added mid-season gets its own labels). A started unit with nothing stored (the
tables' first run; a reference added mid-season) is filled so the tables agree with each other and with the record:
the QB–TE lines from `ops.projections`' rows of the week (the first house league's, labels and `fitted_at` kept); a
reference that is a house league takes that league's `ops.projections` ranges; any other reference is ranged around
the stored line by the current models and the week's as-of features (`predict_position(..., lines=...)`), labelled
`refit`. K / DEF: the record holds priced points only, so a started week with no stored line gets the current
line, labelled `refit`; `ops.kd_ranges` is always the stored line priced plus the offsets. On the first run
(2026-10-02): weeks 1–3 (`refit`, v2.0) and 4 (`kickoff`, v3.0) came from the record. Test:
`assert_frozen_nfl_wide_precede_kickoff` (the five rules of `assert_frozen_projections_precede_kickoff`, per unit).

**TE premium (and the RB / WR catch premiums).** `scoring.SLEEPER_POSITION_MAP` (`bonus_rec_te`, `bonus_rec_rb`,
`bonus_rec_wr`): `compute_points` pays the weight per catch when the stats row carries the player's `position`
(`projections.price` passes it; a row without one prices it 0, exactly as before). They are not in `MAPPED_KEYS` or
`scoring_stat_map`: the SQL `league_points` macro has no position to condition on, so `unmapped_keys` still reports
them and `assert_unmapped_scoring_keys_are_known` still flags a house league that enables one. `te_premium`'s
ranges therefore exist in Python only (the SQL pricing test covers `scrubs` and `dynasty`).

**Rules for the seed.** A reference scoring's settings are never edited once published — frozen weeks were priced
in them; add a new `name` instead (a house league whose commissioner changes the scoring stops matching its
reference and is fitted on its own until a reference for the new scoring is added). The two comparison tests
(`assert_projection_ranges_price_the_lines`, `assert_house_projections_are_the_nfl_wide_rows`) and the
`scoring_name` relationship test are `warn`: the nightly's full `dbt build` runs before `project`, and an error
there would stop the night before the refit that repairs the live weeks. The freeze test is `error`, like B5's.

### Projection v3 (v3.0, 2026-10-01; Wave D): personnel inputs by position

v3 is v2 (every input, hyperparameter and interval model above; D6's 50% range and per-tier conformal widening, §
"Ranges and decisions") plus the two personnel sub-groups the harness kept (§ "Personnel", § "Feature experiments"),
**per position** (`projections.FEATURES_BY_POSITION`; the lists live in `league_lab.feature_groups.personnel`):

| Position | Inputs | Added (plain name on Rankings) |
|---|---|---|
| QB | `FEATURES` + 5 | `pn_qb_starting` "Is he the projected starter?", `pn_qb_games_together` "Games he has played with this week's QB", `pn_qb_prev_ppg_diff` "This week's QB vs his usual QB, points per start", `pn_qb_is_rookie_or_backup` "This week's QB has started fewer than 8 games", `pn_qb_changed` "A different QB starts than in his recent games" |
| RB, WR, TE | `FEATURES` + 4 | `pn_top_target_out` "Top target on his team out this week", `pn_top_rusher_out` "Top ball carrier on his team out this week", `pn_teammate_share_out` "Share of the team's targets out this week", `pn_absence_beneficiary` "His role grew when a teammate went out, and that teammate is still out" |

The nine columns reach the model through `mart_player_week_features` (left-joined from `int_player_week_personnel`;
`assert_features_never_peek` covers them: `pn_asof_week` < week, the teammate inputs NULL in week 1). Dropped by the
harness and not in v3: game context, rest and travel, weather, team volume and style, the offensive line, a player's
own injury history. The K / DEF model is unchanged (kd1.0). The projected starter for a game nflverse has not filled
yet (more than about a week ahead) is the starter of the team's newest played game (`proj_qb_source = 'last_start'`):
the board's later weeks assume the same starter rather than leave unknown an input that is always known in training.

**Backtest** (`league-lab backtest-v2 --seasons 2021-2025`, both leagues, priced line, mean over seasons of the
league-averaged season means; "n/5" = seasons better; the v2.0 rows of `ops.projection_backtest` are its record from
an earlier run and stay; `mart_projection_backtest.is_current` picks v3.0):

| Pos | Spearman v2.0 → v3.0 | Δ (n/5) | MAE v2.0 → v3.0 | Δ (n/5) | Coverage 80 v2.0 → v3.0 | Coverage 50 v3.0 | Width 80 v2.0 → v3.0 | Width 50 v3.0 | Interval score v2.0 → v3.0 |
|---|---|---|---|---|---|---|---|---|---|
| QB | 0.538 → 0.582 | **+0.0445 (5)** | 7.01 → 6.49 | **−0.52 (5)** | 77.9% → 78.4% | 48.9% | 22.8 → 21.5 | 11.1 | 1.516 → 1.434 (−0.082) |
| RB | 0.662 → 0.670 | +0.0086 (5) | 4.54 → 4.50 | −0.044 (5) | 79.7% → 80.4% | 51.0% | 13.6 → 13.9 | 7.3 | 0.993 → 0.979 |
| WR | 0.617 → 0.622 | +0.0047 (4) | 4.47 → 4.46 | −0.002 (3) | 81.0% → 80.7% | 49.9% | 13.7 → 14.2 | 7.3 | 0.968 → 0.960 |
| TE | 0.562 → 0.565 | +0.0024 (4) | 3.29 → 3.29 | +0.002 (2) | 81.0% → 81.3% | 50.4% | 9.7 → 10.0 | 5.2 | 0.736 → 0.733 |

QB by season: +0.048 / +0.018 / +0.071 / +0.024 / +0.062. The coverage and width changes include D6's per-tier
widening (starters' ranges were too narrow), not only the new inputs. On identical data, 2023–2025 against the
harness's cached v2 baseline (key `cb461af0c56b4811`), v3.0 reproduces the harness: QB +0.0528 / MAE −0.541 /
interval score −0.082 (the `qb` group exactly, cell for cell), RB +0.0065, WR +0.0058, TE +0.0061 (the `teammates`
group: +0.0064 / +0.0053 / +0.0054; the ±0.002 difference is the Raiders 2016–19 / Chargers 2016 absence alerts the
`int_player_game_role` fix added to training). The stored v2.0 record itself differs from that baseline by up to
±0.004 per cell (an older run), which is why the five-season Δ at RB / WR / TE above is not the harness's to the digit.

**What drives it** (component importance, 2025 held out from a 2016–2024 twin, reference scoring; Rankings "What it
leans on most"): QB **1st `pn_qb_starting` (+1.83 points of error when scrambled; next, the implied total +0.18)**,
6th games with this week's QB (+0.07); RB 4th top ball carrier out (+0.06); WR 5th share of the team's targets out
(+0.02); TE 10th share of the team's targets out (+0.02).

**Live board.** On a database where week 4 froze before v3 shipped (the Mac: week 4's board froze at its first
kickoff, 2026-10-02 00:15 UTC, with v2.0 rows) v3 starts at week 5; weeks already frozen keep their v2.0 rows and
`model_version` says which model made each row; the drift strip compares a season with the backtest of the newest
model on its board. Two consecutive `project` runs write byte-identical weeks 4–18 (`ops.projections`, md5 in STATUS).

## Kicker and defense projections (kd1.0, plan R-13, 2026-09-30; `league_lab.kdef`, `league-lab backtest-kd`)

League of Scrubs starts a K and a DEF. Until R-13 the lineup valued a K at his season PPG, a DEF at the
points Sleeper had observed for it, and a newly rostered K / DEF at 0 ("unvalued"); the waiver engine could
not see free-agent defenses at all. kd1.0 projects both the way v2 projects QB–TE: a **stat line per
unit-week, priced in each league's own scoring**, with a calibrated interval, backtested walk-forward.

**Units and outcomes** (`mart_kd_team_game`, `mart_kd_week`). A K unit is a kicker (`gsis_id`); a DEF unit is
a team defense, keyed by its Sleeper id (`KC`; the Rams are `LAR` where nflverse says `LA`). Every kicker
who kicked in a week's game, plus every kicker on his team's latest weekly roster (ACT) for a week without
one (the upcoming weeks); every team × scheduled game for DEF. Outcomes come from the nflverse weekly
player stats (K) and team stats (DEF) and the schedule's final score; one franchise code throughout (the
2016–2019 schedule's OAK / SD are LV / LAC, as the stats files already say).

| Position | Line component (`out_*` / projected) | Source column | Priced by |
|---|---|---|---|
| K | FG made 0–19, 20–29, 30–39, 40–49, 50+ | `fg_made_*` (50+ = 50–59 + 60+) | `fgm_*` |
| K | FG missed (blocked counted as missed) | `fg_missed + fg_blocked` | `fgmiss` |
| K | FG missed by distance (projected: FG missed × the training seasons' distance shares; blocked kicks are not bucketed by nflverse) | `fg_missed_*` | `fgmiss_*` |
| K | PAT made / missed (blocked counted as missed) | `pat_made`, `pat_missed + pat_blocked` | `xpm`, `xpmiss` |
| DEF | sacks, interceptions, opponent fumbles recovered, forced fumbles | `def_sacks`, `def_interceptions`, `fumble_recovery_opp`, `def_fumbles_forced` | `sack`, `int`, `fum_rec`, `ff` |
| DEF | defensive TDs (interception and fumble returns) | `def_tds + fumble_recovery_tds` | `def_td` |
| DEF | special-teams TDs | `special_teams_tds` | `def_st_td` |
| DEF | safeties, blocked kicks (punt + FG + PAT) | `def_safeties`, `def_*_blocks` | `safe`, `blk_kick` |
| DEF | points allowed (the opponent's final score) | schedule | `pts_allow_0` … `pts_allow_35p` |

K keys price through the same Sleeper-key → nflverse-column map as every player (`scoring.SLEEPER_STAT_MAP`,
`league_points()`). The D/ST keys are not in that seed (it maps player keys and is generated from
`scoring.py`); `kdef.DEF_STAT_MAP` / `PTS_ALLOW_BUCKETS` and the dbt macro `def_points()` are the one
definition (a unit test checks the two list the same keys). **Reconciled with Sleeper**: League of Scrubs'
rostered D/ST weeks 2024–2025, priced this way against the points Sleeper counted: 349 of 398 exact, 388
within 1 point, MAE 0.19 (the misses are ±1 forced-fumble / recovery counting and special-teams
fumbles). Not projected (they price 0 and the log names them): `def_st_ff`, `def_st_fum_rec`, `st_ff`,
`st_fum_rec` (Scrubs weights them 1 each; about 0.1 a game), and yards-allowed buckets (no league scores them).

**Features** (as of the week: games before it; NULL = not known yet, handled natively by the trees):
the game — week, home, dome (roof dome / closed), Vegas implied totals for both sides, total, spread; the
team's per-game rates season to date, last 3 (this season) and last season — K: points scored, FG attempts
and makes, PAT attempts, red-zone plays, EPA per play; DEF: sacks, interceptions, fumble recoveries, forced
fumbles, defensive and special-teams TDs, blocked kicks, points allowed; the opponent's — K: points the
defense allows and FG attempts it allows; DEF: the offense's sacks taken, giveaways, points, EPA per play,
plays; and for K the kicker's career before the week: games, attempts 0–39, accuracy 0–39 / 40–49 / 50+ /
PAT each shrunk to a prior (0.93 / 0.80 / 0.66 / 0.94 with 10 pseudo-attempts), share of attempts from 50+.

**Model** (fixed constants; a change is a new version): one `HistGradientBoostingRegressor` per component,
Poisson loss for the counts, squared error for points allowed (150 iterations, learning rate 0.04, 7
leaves, ≥ 80 rows per leaf, L2 1.0, seed 0). Chosen over a hand rates model because the inputs interact
(implied total × dome × the kicker's range) and have holes (week 1, a new kicker, no line yet) the trees
handle as they are, and the stat-line machinery is v2's. **Points allowed as a distribution**: the
out-of-fold forecast errors of points allowed (components fitted on the odd training seasons predict the
even ones and vice versa) are added to the forecast; the share landing in each whole-point bucket
([lo − 0.5, hi + 0.5), below 0.5 = shutout) is the bucket's probability and the bucket points are the
probability-weighted sum. **Interval**: P10 / P50 / P90 = the projection + the 10th / 50th / 90th
percentile of the out-of-fold residuals of the league's points (a calibrated interval, not quantile models:
K and D/ST errors barely depend on the level, and a few thousand unit-weeks do not support a conditional
one); the floor is clipped at 0 like v2's (a Scrubs D/ST scores below 0 in 6.6% of team-weeks 2021–2025, a
K in 1.5%). Production fits on every completed season (2016–2025) and projects every unit-week of the
season; rows go to `ops.projections` (`model_version = 'kd1.0'`, `position` K / DEF, `gsis_id` = the
kicker's id or the Sleeper defense id) only for the leagues that start the position, through the same B5
writer as v2 (`projections.project` appends them before `_write_projections`), so the freeze applies
unchanged. v2's drift reads QB–TE only (`load_board` filters the positions) and v2's backtest bookkeeping
counts `v2.0` rows; `backtest-v2`'s delete leaves the `kd*` rows alone.

**Backtest** (walk-forward 2021–2025, League of Scrubs scoring, every kicker / D/ST that played, scored per
week on the unit-weeks all three scorers know; ~30 units a week, 18 weeks a season; `ops.projection_backtest`
rows tagged `kd1.0`, scorers `kd_points`, `season_ppg`, `last3_ppg`). `season_ppg` = league points per game
this season before the week (last season's before his first game); `last3_ppg` = his last three games
before the week, across seasons. Top-N = 10 (a 10-team league starts ten of each).

| Pos | Scorer | Spearman 2021 | 2022 | 2023 | 2024 | 2025 | **mean** | MAE (mean) | Top-10 hit | Coverage 80 |
|---|---|---|---|---|---|---|---|---|---|---|
| K | kd1.0 | 0.186 | 0.077 | 0.105 | 0.180 | 0.147 | **0.139** | 3.71 | 40.3% | 79.3% |
| K | season PPG | 0.101 | −0.000 | 0.045 | 0.082 | 0.118 | 0.069 | 4.06 | 36.3% | |
| K | last-3 PPG | 0.052 | 0.061 | 0.024 | 0.065 | 0.083 | 0.057 | 4.23 | 36.2% | |
| DEF | kd1.0 | 0.263 | 0.165 | 0.249 | 0.316 | 0.332 | **0.265** | 4.64 | 44.9% | 80.2% |
| DEF | season PPG | 0.098 | 0.013 | 0.050 | 0.154 | 0.076 | 0.078 | 5.14 | 36.6% | |
| DEF | last-3 PPG | 0.081 | 0.088 | 0.110 | 0.132 | 0.047 | 0.092 | 5.35 | 38.4% | |

**Ship rule** (Andrew: honest numbers, not a model for its own sake): the model ships for a position only
if its mean Spearman beats season PPG's; otherwise season PPG ships as that position's projection
(`kdef.KD_SHIP`, `ppg_projection`). kd1.0 beats season PPG in every held-out season at both positions (K
+0.070 on average, DEF +0.187) and has the lower MAE every season: both ship as the model. Weekly kicker
and defense scoring stays very noisy — a rank agreement of 0.14 for kickers means the order is only a
little better than a coin flip; the card copy says so.

**Where it is used.** `mart_player_week_projections` (K / DEF rows for the leagues that start them: context
and outcome from `mart_kd_week`, the actual priced in the league's scoring; a DEF row has `gsis_id` NULL and
is keyed by `team`); B1's lineups (`value_source = 'proj_points'`; § Lineup value); B3's waiver engine
(free-agent defenses from `mart_player_availability`'s DEF rows); the Kickers page's "Next week's kickers".

## Weather (plan D3, Wave D round 1, 2026-10-01; `league_lab.ingest.weather`, `int_game_weather`, `int_player_week_weather`)

Andrew asked about "weather during that day, wind conditions, precipitation". v2 does not use weather
(the Vegas total prices some of it in). D3 builds the feature group and measures it; nothing ships
until the feature-group harness keeps it (one `MODEL_VERSION` bump for v3).

**Where the numbers come from.** Open-Meteo at the stadium's coordinates (`raw.nfl_stadiums`), hourly,
for the **kickoff hour and the two after it**: wind speed and temperature at hours k, k+1, k+2
(instantaneous), gusts / precipitation / snowfall at k+1, k+2, k+3 (Open-Meteo reports those for the
preceding hour), so both cover the game's first three hours. Kickoff = nflverse `gameday` + `gametime`
in US Eastern (every game, London included), requested in UTC. History = the Open-Meteo archive (ERA5
reanalysis); the live board = the Open-Meteo forecast (up to 16 days ahead, refreshed nightly). Until
the first real run backfills `raw.nfl_weather` (Open-Meteo is unreachable from the development
sandbox), past games fall back to the schedules' observed `temp` / `wind` (no gust, no precipitation).

| Column (`int_player_week_weather`) | Definition | NULL when |
|---|---|---|
| `wx_dome` | 1 = the weather does not reach the field: a fixed dome (stadium reference), or a retractable roof that is closed — **or not decided yet** (every upcoming game: nflverse fills `roof` on game day; 370 of 418 retractable-roof games 2016–2025 were played closed, 89%); 0 = open to the weather. The reference wins over nflverse's `roof` for fixed roofs (nflverse calls the MCG, Stade de France and the Munich stadium `dome`) | the venue is not in the reference |
| `wx_wind_mph` | mean 10 m wind speed, mph (hours k..k+2); 0 in a dome | no source for an open-air game |
| `wx_gust_mph` | max 10 m gust, mph (k+1..k+3); 0 in a dome | Open-Meteo has not answered for the game (the schedules have no gusts) |
| `wx_precip_in` | precipitation (rain + snow water equivalent), inches, sum over k+1..k+3; 0 in a dome | as gusts; also when an hour is missing (a sum with a gap would understate it) |
| `wx_temp_f` | mean 2 m temperature, °F; **0 in a dome** (the contract: every weather feature 0 under a roof; `wx_dome` tells a dome from a 0 °F game) | no source |
| `wx_cold` | 1 when outdoors and `wx_temp_f` < 32 | `wx_temp_f` NULL |
| `wx_windy` | 1 when outdoors and `wx_wind_mph` ≥ 15 | `wx_wind_mph` NULL |
| `wx_snow` | 1 when Open-Meteo has snowfall or a WMO snow code (71–77, 85–86) in those hours | no Open-Meteo answer |
| `wx_source` | `archive` · `forecast` · `nflverse_observed` · `none` (open-air, nothing known) · `dome` — bookkeeping, not a model input | never |

**Which value a game gets** (`int_game_weather`): a played game takes the archive, else the schedules'
observation, else its last forecast; an upcoming game its newest forecast (always fetched before
kickoff). `assert_weather_never_peeks`: an observation only for a game played before it was fetched,
a forecast only from before kickoff, no observation for a game not yet played;
`assert_weather_dome_rows_zero`; one row per universe row (`assert_weather_one_row_per_universe_row`).

**Venue.** The schedules' `stadium_id`, except a per-game correction (`stadium_game_venues.csv`: the seven
2025 international games nflverse records at the home team's stadium — São Paulo, Dublin, London ×3,
Berlin, Madrid) and a stadium name that belongs to another venue (2026_05_PHI_JAX, `JAX00` "Tottenham
Hotspur Stadium" → London). `assert_stadium_reference_covers_schedules` (warn) flags a new stadium id or
an early kickoff at a US stadium.

### The train / serve gap (measure it, do not assume it away)

Training and the backtest see the weather **as it was** (archive, or the stadium's own report); the live
board sees **a forecast** made one to six days earlier. A model that learned "20 mph wind costs a
kicker 1.5 points" applies that to a forecast of 20 mph that may verify at 12. Three consequences:

1. The backtest's gain from a weather group is an **upper bound** on the live gain.
2. The schedules' observation (field level, the stadium's report) and the archive (10 m, model grid)
   differ in level as well: the sandbox evaluation uses the former, the first real run switches every
   past game to the archive, so the harness must be **re-run after the backfill** before any keep
   decision is final. `int_game_weather` keeps `archive_*`, `nflverse_*` and `forecast_*` side by side.
3. **The plan to measure it**: every forecast is kept (`raw.nfl_weather`, `source = 'forecast'`, one row
   per game per nightly fetch, `forecast_hours_ahead`; never overwritten by the archive). After one
   season of forecasts (2026: about 200 open-air games × up to 16 nightly fetches each), compare per lead time (0–24 h,
   1–2 d, 3–4 d, 5–7 d) the forecast with the archive for the same game: mean error and MAE of wind,
   temperature and precipitation, and the share of `wx_windy` / `wx_cold` flags that flip. Then re-score
   the season's played weeks with the features from the forecast the board actually had at its
   kickoff freeze (the B5 decision record time) instead of the archive: the difference in Spearman /
   MAE is the live value of the group. If it is gone at the board's usual lead time, the group stays
   out (or ships only for the Sunday-morning refit).

The retractable roof is a second, smaller gap: training knows whether it was open; the board assumes
closed until game day (the roof is open for about 1 game in 9, in mild weather).

## Lineup value (B1, 2026-09-29; `league-lab lineups`, `ops.lineups`, `mart_lineup_recommendation`)

**Objective.** For one roster and one week, the lineup value is the largest total of player values
that a *legal* lineup can reach: every starting slot of the league (`dim_league_season.roster_positions`
minus BN / IR / TAXI) takes at most one player, every player starts at most once, a player only fills
a slot his Sleeper `fantasy_positions` allow (QB, RB, WR, TE, K, DEF; FLEX = RB/WR/TE; SUPER_FLEX =
QB/RB/WR/TE; REC_FLEX = WR/TE; WRRB_FLEX = RB/WR; IDP slots are not modelled and are reported), and a
slot may stay empty. Solved exactly as a maximum-weight bipartite matching
(`scipy.optimize.linear_sum_assignment`, `src/league_lab/lineup.py::solve`), not greedily slot by slot:
SUPER_FLEX is a slot like any other, so a WR who is worth more than the QB2 starts there; a player whose
value is below zero never beats an empty slot. The objective is lexicographic: **total first, filled slots
second, valued starters third** (tiny tie-break weights, 1e-9 per filled slot and 1e-12 per valued
starter). The chosen starters are then seated with the better players in the narrower slots (WR before
FLEX), which changes neither the set nor the total.

**Unvalued players** (PO decision 2026-09-29). A playable, eligible player with no value yet — a K or DEF
Sleeper has not scored in this league (first rostered in a week not yet scored), a K with no NFL id and no
Sleeper points, a QB–TE with no v2 projection this week although his team plays — is carried at value 0
with `value_source = 'unvalued'` and `reason = 'no value yet'`. By the objective above he is seated only
in a slot nobody valued can fill (a filled slot beats an empty one at equal total, and a valued player,
even one worth exactly 0, beats him at a tie), so he never displaces a valued player and never changes
the total; his margin is 0 and he is never the weakest slot. `n_unvalued` counts such starters. An
**empty slot** therefore means nobody on the roster is eligible to play there this week (bye, Out,
Doubtful, IR, taxi, nobody at the position) — or, in a realised lineup, only a negative scorer.

**Margin.** Per filled, unlocked starting slot: `margin = lineup value − lineup value with that player
removed`, re-solving the whole lineup (a WR's absence may pull a RB into FLEX and a TE into …). It is
what the player is worth to *this* lineup this week, ≥ 0 by construction; 0 means an equal alternative
sits on the bench. The **weakest slot** is the starter with the smallest margin (ties: the lower value)
— the closest lineup call. A locked starter (his game has kicked off) is not a decision and has no
margin. **Bench value** = the lineup value the playable bench alone would reach if every starter sat.

**Value sources** (`value_source`).

| Lineup | Position | Value | Source |
|---|---|---|---|
| proposed | QB / RB / WR / TE | projection v2 `proj_points` for that league-week (this league's scoring, rounded like the mart) | `proj_points` |
| proposed | K, DEF (R-13, 2026-09-30) | the kd1.0 projection `proj_points` for that league-week (§ Kicker and defense projections); a K without an NFL id takes his NFL team's projected kicker that week when the team has exactly one (never guessed when it has two) | `proj_points` |
| proposed | K without a kd1.0 projection | season points per game in this league's scoring (`mart_league_player_season.ppg`, games played > 0) | `season_ppg` |
| proposed | DEF without a kd1.0 projection, or a K without either of the above (no NFL id, or no NFL game yet) | mean of the points Sleeper scored for him in this league over this season's scored weeks his team played (byes excluded) | `observed_ppg` |
| proposed | any, when none of the above exists yet | 0, seated only where nobody valued can play | `unvalued` |
| realised | every position | the points Sleeper counted that week (`league_player_week.points_observed`) | `sleeper_observed` |

The realised lineup uses Sleeper's points for QB/RB/WR/TE too, not `points_actual` of the projections
mart: `points_actual` prices the projected components only and so leaves out 2-point conversions and
long-TD bonuses (28 rostered player-weeks in weeks 1–2 of 2026 were exactly 2 points short); a realised
optimum on it would sit below Sleeper's own max points by construction.

**Who cannot play** (listed with the reason, never in the lineup): bye (no game for his team that week),
Out, Doubtful, NFL injured reserve (`roster_status = 'RES'`), no NFL team (QB–TE on no NFL roster), no
slot for his position in this league; in a week not yet
scored also the Sleeper IR slot and the taxi squad (today's roster flags; unknown for past weeks, so not
applied there) and "game started (bench)". **Questionable plays** and is flagged (`report_status`).
**Locks**: in a week Sleeper has not scored, a player whose game kicked off before `as_of` stays where
Sleeper had him — a starter keeps his slot (value counted, no margin), a bench player stays benched
("game started (bench)"); a starter whose game has not started is free to move. Where he was comes from
Sleeper's list for that week when it exists, otherwise from today's roster: Sleeper's `starters` array
(`stg_sleeper__rosters.starter_ids`), ordered like `roster_positions` without BN / IR / TAXI (IDP slots
keep their place), "0" = an empty slot. So a Thursday game is locked correctly even when the weekly
list has not been fetched yet (B1 follow-up 2).

**Rosters.** Per week the roster is Sleeper's list for that week when there is one (first choice: every
week played so far, including the one in progress), otherwise today's roster with today's starters in
the slots Sleeper's `starters` array implies. Proposed lineups of weeks already scored are the pre-kickoff counterfactual on that week's
roster (no locks): what projection v2 would have started, for comparison with the realised optimum.

**Checks.** `tests/test_lineup.py` compares `solve()` with exhaustive enumeration of every legal lineup
(1QB, 2QB, superflex, FLEX + REC_FLEX + WRRB_FLEX, dual eligibility, byes, locks, fewer players than
slots, K/DEF present and absent, an unvalued K alone, an unvalued WR behind valued WRs, an unvalued RB
and an otherwise-empty FLEX, 240 random rosters with unvalued and zero-valued players) on all three
levels of the objective and every margin, and times both real slot
sets (median < 5 ms with margins). `assert_exact_lineup_dominates_greedy` (error): on every scored
roster-week the realised optimum ≥ `mart_league_optimal_lineup.points_optimal`, the per-week
reconstruction of Sleeper's max points, which the existing warn test holds to Sleeper's season `ppts`.
On 1,384 scored roster-weeks 2021–2026 the exact optimum equals the greedy fill in 1,367 and beats it in
17 (13 a negative scorer left out, 4 Travis Hunter — Sleeper DB, eligible at WR — started at WR), never
below; the Hunter weeks explain the 2025 gaps of the greedy against Sleeper's ppts (League of Scrubs
roster 6 −9.70, dynasty roster 11 −17.30: exact = ppts for both).

**Not modelled.** Matchup win probability or variance (the objective is expected points; P10/P90 are
not used); since R-13 K and DEF carry the kd1.0 projection, so a K or DEF first rostered in a week
Sleeper has not scored yet is valued like everyone else (the PPG paths and "unvalued" remain the fallback
where no projection exists); a K / DEF whose value is negative (an empty slot beats him; none in 2026 so
far); IDP
slots; bye-week or multi-week planning (one week at a time — the 4-week horizon is B2); Sleeper's
per-player lock time beyond the scheduled kickoff; historical IR / taxi membership for past weeks; the
waiver pool (B3: § Waiver moves). Past weeks' proposals use this season's K / DEF points per game to date (hindsight for
those two positions only).

## Roster value (B2, 2026-09-30; `mart_league_roster_value`, `_rankings`, `_slot_strength`, `_horizon`, `mart_league_acquisitions`)

Everything here is read from the B1 lineup service (§ Lineup value): proposed lineups solved on projection v2
priced in each league's scoring, one per league × roster × remaining week. Nothing is re-solved in SQL.

**This week** = the first regular-season week with a kickoff after `now()` (the rule `league-lab lineups` uses
for its next week); a week in progress (Thursday played) stays this week until its last kickoff. **Horizon** =
this week and the next three with a proposed lineup (fewer at the end of the season, none after the league's own
final: § The last week that counts); every page names it
("week 4", "weeks 4–7").

| Metric | Definition | Grain |
|---|---|---|
| lineup value | `ops.lineup_totals.lineup_value` of this week: the best legal lineup (every slot solved together; FLEX / SUPER_FLEX by eligibility) | roster |
| weakest replaceable slot | the unlocked, valued starter with the smallest margin (`weakest_slot`, `weakest_margin`), with his **replacement**: the bench player who enters the re-solved lineup without him | roster |
| depth (bench value) | `bench_value`: the best legal lineup the bench alone would field if every starter sat (a QB3 counts here) | roster |
| 4-week horizon value | Σ lineup value over the horizon weeks (byes, Out / IR, taxi already in each week's lineup) | roster |
| starter strength | per slot type the roster starts: best lineup − best lineup with the roster's top starter at that slot type removed, the whole lineup re-solved | roster × slot type |
| league rank | `rank()` of the value among the league's rosters (1 = highest), per measure; each row carries its `horizon` | roster × measure |
| lineup gain (Trade Finder) | for a player X and a roster A that does not own him: best lineup of A with X − best lineup of A (= X's margin in A's re-solved lineup), per week and over the horizon | player × roster |
| lineup loss | X's margin in his own roster's lineup (0 on the bench, when he cannot play, or locked) | player |
| fit | gain of the receiving roster − loss of the giving roster: the lineup points a move creates | player × roster |
| acquired | the move that began the player's current stint on the roster (see below) | rostered player |

**Starter strength is read, not re-solved.** B1 already stores, for every unlocked starter, `margin = lineup value
− best lineup re-solved without him`, which is the definition. So starter strength is the margin of the
best-valued starter seated in a slot of that type (`is_top_at_slot_type`). Checked on the live data: all 773
unlocked starters of the 88 roster-weeks in the horizon (both leagues, weeks 4–7) have margin = lineup value −
a fresh `solve()` without him to the cent, and rebuilding each roster-week from the published rows reproduces
`lineup_value` to the cent (88/88; `docs/STATUS.md` § B2).

**Replacement.** Removing one starter from a maximum-weight matching changes the lineup along one alternating
path (a WR out, the FLEX WR slides to WR2, a bench RB joins at FLEX): exactly one bench player comes in, or
nobody worth anything (the slot stays empty or takes a player with no value yet), and the total falls by
value(starter) − value(entrant). So the entrant is the bench player worth value − margin to the cent (positive
values only; equal values: the better bench rank). Verified against the solver on the live data (773/773) and on
120 random rosters in `tests/test_roster_value.py`.

**Superflex and FLEX by eligibility.** A QB3 behind two starting QBs adds 0 to the lineup (Andrew's dynasty
roster: Rodgers 17.86 and Willis 17.28 on the bench, lineup 109.69 with or without them); a QB is a gain only
when he beats whoever sits at SUPER_FLEX (Kirk Cousins 16.19 adds +4.53 to The72Repeat, whose SUPER_FLEX is a RB
at 11.66, and 0 to Andrew's). A WR who beats the FLEX starter adds the difference even when he is nobody's WR1/WR2
(Tee Higgins 13.25 adds +3.25 to Pitts n' Titts through FLEX, over Tre Tucker 10.00). The retired
`mart_league_positional_strength` counted SUPER_FLEX as a QB slot and never attributed FLEX.

**Acquired** (`mart_league_acquisitions`). The latest move *into* this roster: a draft pick made by the roster
(`stg_sleeper__draft_picks.roster_id`), or a completed transaction whose `adds` put him there (trade, waiver,
free agent, commissioner), ordered by `status_updated` (draft picks by draft start + pick number). A dynasty reads
the whole chain (`dim_league_season.chain_id`, linked by `previous_league_id`; roster ids are stable along a
Sleeper chain); a redraft or keeper league only the current season (every season starts from its draft; a
keeper is that draft's keeper pick). Labels: "Rookie draft 2021 · 2.09" (round.pick in round), "Startup draft
2021 · 3.04" (a dynasty chain's first draft), "Trade 2025 offseason · from PhillyRoc" (the roster that gave him
up, its manager at the time; "offseason" = before that NFL season's first kickoff), "Waiver 2026 wk 2 · $36",
"Free agent 2025 wk 9". **Inherited**: when today's owner and co-owners managed none of the roster's seasons
before season S (a takeover), what it held before S is "Inherited S (<the event>)". Owner and co-owner swapping
roles is not a takeover. Sleeper records owners per season, so a mid-season takeover counts from its season.

**Not modelled.** Roster-size limits and the player sent back in a trade (the trade evaluator is Iteration 10
T-01; the waiver engine B3 handles add/drop pairs); a player on another roster's taxi squad counts as
available to the receiving roster (a roster choice, not an injury); a locked player (game kicked off) counts 0
both ways that week; a takeover within a season is dated to that season's start; the replacement's name is
ambiguous only when two bench players have exactly the same value (either is a correct answer: same total).
### Strength by slot, fixed (II-0, Wave I-I, 2026-10-04; `decisions.strength_by_slot`, `/api/team` `strength_by_slot`)

**The bug** (the fifth review § 1): Team's "Strength by slot" drew the bar from one number and the league beside it
from another. The bar was the roster's best starter at a slot type, **his projected points** (`top_value`: Puka 14.8);
"league average 5.0 / best 7.3" and the rank were every roster's **starter strength** (`starter_strength` = that
starter's margin over his replacement). A unit mismatch: on the clone's week 4 for MacZaddy, WR 12.75 sat against
"average 4.13, best 6.83", QB 20.26 against "best 18.48" (a best below the member shown), FLEX 12.16 against "2.50 /
5.18" — and the RB2, WR2 and FLEX2 slots were not shown at all (one bar per slot type).

**The rule.** One metric, one population, every slot of the allotment apart:

| Field | Definition | Population |
|---|---|---|
| a slot's value | this week's projected points (the league's scoring, the lineup's own `player_value`) of the player the roster starts at that slot; within a slot type the starters are ranked best first (RB1 ≥ RB2, FLEX1 ≥ FLEX2: the solver's order) | one per roster |
| league average / best / worst / rank | over every roster's value at the **same slot** (each roster's RB1 against the others' RB1) — the bar's own numbers, so the best can never be below a member (a test) | the league's rosters (10 in Scrubs) |
| an empty slot | 0 (it scores 0), counted in `n_empty`; the bar says "empty" | |
| an unvalued starter (no projection) | unknown, not 0: left out of the population, his bar shows "—" | |
| group total | a slot type's starters added up (RB1 + RB2; FLEX1 + FLEX2), with the league's average / best / rank over the same totals | one per roster × slot type |
| usable depth | `bench_value`: the best legal lineup the bench alone could field this week (B2's "depth"); the raw bench total (the bench players' projections added up) is shown beside it, never as it — surplus at one position fits no starting slot | one per roster |

The old `slot_strength` block (the recorded answers' shape) keeps its rows; its `league` line now reads `top_value`
over every roster (the bar's metric), equal to `strength_by_slot`'s first slot of each type. The mart
`mart_league_roster_slot_strength` is unchanged (its `starter_strength` column keeps the margin it always defined).
On a roster the availability overlay moved, the population takes that roster's context rows (IB-0's rule).

**Before → after** (the clone, League of Scrubs roster 2, week 4; bar · league average / best · rank):
QB 20.26 · 9.63 / 18.48 · 9th → 20.26 · 18.32 / 24.42 · 3rd; WR 12.75 · 4.13 / 6.83 · 6th → WR1 12.75 · 13.02 / 15.55 ·
6th and WR2 12.68 · 10.82 / 12.68 · 1st; RB 12.80 · 8.66 / 14.76 · 10th → RB1 12.80 · 16.52 / 21.81 · 8th and RB2 11.28
· 12.94 / 17.73 · 8th; FLEX 12.16 · 2.50 / 5.18 · 4th → FLEX1 12.16 · 11.42 / 15.16 · 4th and FLEX2 9.72 · 10.03 / 13.47
· 7th; TE 10.14 · 5.63 / 11.19 · 5th → 10.14 · 9.58 / 12.45 · 5th; K 8.07 · 8.17 / 8.93 · 7th (unchanged: a lone K's
margin is his value); DEF 7.16 · 6.79 / 10.54 · 4th → 7.16 · 7.73 / 10.54 · 6th. Usable depth 42.35 (4th of 10); the raw
bench total 59.60.

### The legal replacement chain (II-0; `lineup.replacement_chain`, `cards.replacement_chain_rows`)

"Losing Kyren costs 5.18, Malik Washington (WR) 7.56 comes in" was a true number with an unexplained (and possibly
illegal) story: a WR cannot replace an RB. The chain is the re-solved legal lineup without him, as data: locks kept (a
locked starter never moves, a locked bench player never enters), eligibility the slots' (FLEX, Superflex, MFL's
combined slots and team units), seated to move as few players as possible, read from the slot he leaves: who fills it,
who fills that player's old slot, … until someone comes off the bench or a slot goes empty. Words: "Bhayshul Tuten (RB)
moves from FLEX to RB; Michael Wilson (WR) fills the open FLEX" (positions only: "RB moves from FLEX to RB; a WR fills
the open FLEX"); no one: "no legal move: RB goes empty". `cost` = the lineup total − the re-solved total.

The cards (`cards.alternative`), the player card's "without him the lineup loses x" and My Week's lineup margins read
it. **A lock since the solve** (a game kicked off after the nightly solved the lineup: `locked_now` and not
`is_locked`) makes the stored margin wrong — it assumed a now-locked player could move or come in; the cards' and the
player card's number is then the chain's (`cards.chain_cost`), so the number and its words are one answer. My Week's
lineup table keeps the build's margin (the mart's and the console's number, pinned by the parity suites) and says the
re-solve beside it: `margin_now` and "no eligible reserve now (games kicked off since the build): sitting him costs
11.28" (Omarion Hampton on the clone at Sunday 15:45 ET, build margin 2.08). Without a lock since the solve the stored
margin stands (to the cent); before the kickoffs nothing moves.

### One frame, one story (II-0; `trades.week_story`)

The partner card said "Nothing changes this week; your lineup gains +7.2 over weeks 4–7" beside its own week strip's
−0.5 (the sentence only counted a gain as a change). `trades.week_story(weeks, by_week, span, this_week=)` builds the
words from the strip's numbers — "Your lineup loses 0.5 this week but gains 7.2 over weeks 4–7 in total (week 6 loses
0.6)" — and every number in the words is a number the table shows (a test). Partner rows carry `story`; the calculator's
answer carries `story` from its own `strip`.

## Waiver moves (B3, 2026-09-30; `league-lab waivers`, `ops.waiver_moves`, `mart_waiver_moves`)

**Question.** For one roster: which free-agent claim (and which drop) improves the lineup, by how many points,
this week and over the next few weeks — and is there any at all?

**Moves.** Per roster of every current league: every free agent on an active NFL roster
(`mart_player_availability`: `is_free_agent`, `roster_status = 'ACT'`, injury not Out / IR, a position the
league can start; free-agent defenses are not in that mart) × every droppable player (on the roster today, not
in the IR slot, not on the taxi squad, not locked: his game in the decision week has not kicked off, and not a
player with no value yet — see below). **Roster size:** active players (not IR, not taxi) against the starting +
bench slots of `roster_positions`; with an open spot "claim without a drop" is a move too; an over-full roster
has no legal single move.

**Value of a move.** The B1 lineup (§ Lineup value) re-solved after the move minus before, per week:

    gain(week) = best lineup(roster − drop + add) − best lineup(roster)

on exactly the players and values `ops.lineups` holds for that roster-week (locks kept), the add valued as B1
would value him on the roster (`lineup._proposed_player`: v2 `proj_points` in this league's scoring, K at the
league's season PPG, cannot play on a bye / Out / Doubtful / NFL IR / after his game kicked off). The
**decision week** is the first week with a game still to kick off at `as_of` (default: the time the lineups
were solved); **weekly gain** = its gain; **horizon gain** = the sum over the decision week and the next three
(byes, Out weeks and the dropped player's own starts all count: what he would have contributed is what the move
gives up). `lineup_before` is `ops.lineup_totals.lineup_value` (= `mart_lineup_recommendation.lineup_value`),
so the number on the page is the number My Week shows; the starter a claim displaces is shown with his
`mart_lineup_recommendation.player_value`.

**Lists.** *Start now*: weekly gain > 0. *Cover*: weekly gain ≤ 0 and horizon gain > 0 (a bye or injury you
can cover). A move that gains in neither is not stored; a roster with no move gets one `nothing` row ("nothing
beats what you have"). *Upside stash* (a role growing before the points) needs the role alerts (R-10) and is
omitted. **No evidence yet**: the add has not played this season (his projection rests on last season and his
role) — allowed, labelled. **Rank**: horizon gain, then weekly gain, then "no drop", then the drop with the
fewest projected points over the rest of the season (`drop_ros_points`, weeks he can play) — the least useful
player; per add the first such move is its best drop (`is_best_drop`), and adds are ranked by it (`add_rank`).
Gains are rounded to 0.01; a move must gain at least 0.01.

**Unknown is not zero.** B1 carries a player with no value yet (a K / DEF Sleeper has not scored in this
league, a player with no projection, e.g. an injured star who has not played) at 0. The engine therefore
(1) keeps such a starter in his slot, so no claim is credited with "beating" a 0 that is really unknown, and
(2) never proposes dropping a player with no value in any horizon week. Without this the first run proposed
dropping League of Scrubs rosters' only (unscored) defense and an injured Josh Jacobs.

**Pruning (exact).** Removing a player never raises a lineup's best total, so a move's gain in a week is at
most the add's gain with nobody dropped, and that gain is exactly
`max(0, value(add) − bar)` with `bar = lineup − max over the open slots s he can play of lineup(without slot s)`:
the cheapest way to free a slot he can play (the starter he would push out after the reshuffle; 0 for an empty
slot). The bar depends only on the roster-week and the add's position set, so it costs a few re-solves. A free
agent at or below the bar in every week of the horizon cannot appear in either list with any drop: he is
skipped. Survivors are paired with every legal drop; a drop who does not start in the best lineup with the add
changes nothing (that lineup stays optimal), so only drops among those starters are re-solved. Re-solves reuse
B1's matching (`lineup._match`) on the roster-week's free players (locked starters fixed); the decision week's
seat for the stored moves comes from B1's `solve()` itself. `roster_moves_unpruned` evaluates every free agent ×
every drop × every week from scratch with `solve()`; `league-lab waivers --verify LEAGUE:ROSTER` compares the
two row for row (tests do the same on 24 random rosters, and check the bar against `solve()` on 40).

**Checks.** `tests/test_waivers.py`; `mart_waiver_moves` tests (lineup before = the published lineup, gains add
up, gain ≤ the add alone, lists follow from the gains); `assert_waiver_moves_are_legal` (the add is a free agent
on an active NFL roster, not Out / IR; the drop is on the roster, not IR / taxi / locked; roster size; every
roster covered). Rows of a league whose rosters or statuses changed since the moves were computed
(`inputs_fingerprint`) are skipped by the legality test and flagged on the page.

**Not modelled.** Waiver priority / FAAB and other managers' claims; free-agent defenses (no value path until
R-13); anything beyond the four weeks (a dynasty rookie's future: the page says to look twice); two-for-one
moves; the add's own injury risk beyond the report status; K values are season points per game so far (small
samples early in the season).

### Drop cost (IF-1, Wave I-F, 2026-10-03; `waivers.choose_drops`, `drop_pieces`, `DropCost`)

The decision-quality review (Priority 2): B3 named, among equally good moves, the drop with the fewest projected
points, so a bench WR who does not start in the next four weeks was the drop for every claim ("he sits anyway"),
even for a kicker claim whose incumbent kicker becomes redundant. A drop now has a **cost**, per (add, drop) pair,
the most (never the sum) of five pieces, each in points of the league's scoring:

| Piece | Definition |
|---|---|
| `lineup_loss` | his starts over the horizon the move gives up **with the add on the roster**: the add's gain alone − the move's gain (Carlson for McPherson: 0, Carlson takes the K slot) |
| `depth_lost` | Σ over the horizon weeks he sits: max(0, his projection − the best free agent's at his position that week) × the chance a starter he can cover misses (1 − (1 − r)^n, n = starters at his position, r = `ABSENCE_RATE`: QB 0.06, RB 0.12, WR 0.10, TE 0.09, K 0.02, DEF 0 — documented constants, not yet fitted to the availability history) |
| `future_starts` | Σ over the weeks after the horizon he starts in today's roster's best lineup: what the lineup loses when he is replaced by the best free agent at his position (that free agent's season points ÷ the weeks left less a bye). Measured without the add: a free agent at the add's position is at least as good as the add, so the add can only lower it |
| `season_value` | `trades.price_by_player`'s rule: max(0, rest-of-season points − the best free agent's at his position) (`MARKET_SQL` / `REPLACEMENT_SQL`; on demand `market_points` / `replacement_level`; a team unit against the best free unit). A 1-QB wire holds starting QBs (a QB3 is worth ~0), a superflex wire does not |
| `upside` | Σ over the horizon of a role scenario's extra points (`ops.player_scenarios.points_gain`), when he has one |

**Net gain** = the move's lineup gain − (cost − lineup_loss) — the roster value the lineup numbers do not already
count; over the horizon it equals the add's gain alone − the cost. **The best drop per add** is the cheapest
(equal costs: the starter the add replaces this week — `drop_is_incumbent` —, then the fewest rest-of-season points).
Moves are ordered by net horizon gain, then net weekly gain. **Worthwhile** (`is_worthwhile`): net ≥ 1 this week
(`WORTH_WEEK`) or ≥ 3 over the horizon (`WORTH_HORIZON`); when no claim is, Waivers says "No claim is worth a roster
spot this week" instead of a claim. A **stash** recommends its drop only when the scenario's lineup gain beats the
drop's own cost; otherwise "watch" and what would change it.

**Columns** (`ops.waiver_moves`, added by `_write`'s `alter table … add column if not exists`): `drop_cost`,
`drop_cost_piece`, `drop_lineup_loss`, `drop_depth_lost`, `drop_future_starts`, `drop_future_start_weeks`,
`drop_season_value`, `drop_season_points`, `drop_replacement_points`, `drop_upside`, `drop_is_incumbent`,
`net_weekly_gain`, `net_horizon_gain`, `is_worthwhile`. A mart built before them is re-ranked on read by the API
with the season value (and upside) only.

**Not modelled.** Trade value from a real market; injury-specific absence rates (constants); the add's own future
starts beyond the horizon (only the drop's); a probability on the role scenario (it is a what-if).

**The stash writer (IG-3, Wave I-G, 2026-10-04; `waivers.upside_for_roster`, `upside_stashes`).** The nightly's upside
stashes (`ops.waiver_upside`) used B3's drop (the least lineup loss over the horizon, ties to the fewest
rest-of-season points) and the API decided claim / watch on read. Now each stash add is paired with every legal drop
(none on an open roster spot) at the scenario's projection ("if it holds"); each pairing is an `ops.waiver_moves`-shaped
row — the lineup loss with the add, plus the drop's pieces from the same sweep (`load_and_sweep(pieces_out=…)` hands
every droppable player's `drop_pieces` to the stash writer; run alone, it reads them back from `ops.waiver_moves`) —
and `choose_drops` names the cheapest. The row carries `stash_action` = **claim** when that pairing is worthwhile if the
role holds (net ≥ 1 this week or ≥ 3 over the horizon — the same bar as any claim), else **watch**, plus `drop_cost`,
`drop_cost_piece`, `net_weekly_gain`, `net_horizon_gain`. A watch row keeps the drop a claim would take (the legality
tests read it); the screen shows no drop for it. The API shows the writer's call as written and re-decides only rows
written before Wave I-G (the old rule: the scenario's lineup gain against the drop's own cost). The stash case itself
(no pairing gains at his projection) and every gain are unchanged. On `league_lab_i0b` (2026-09-26 clone): 83 stashes,
all **watch** (the scenarios add nothing to these lineups over weeks 4–7); their drops moved on 6 of 36 dynasty rows
(B3's Jordan Mason / Carson Beck → DeeJay Dallas / Greg Dulcich: the cheaper by season value), none on Scrubs.
### Decision cards (B4, 2026-09-30; `app/lib/cards.py`, Home "My week", Matchups, the player card)

No new number: a card restates B1's lineup for one roster-week. **Which week**: the first regular-season
week of the league's season whose last game has not kicked off (`dim_game`), so a Thursday game does not
end the week's decisions — its players show as locked. **Which starters**: the unlocked, valued starters
(`lineup_margin` not NULL, `value_source` ≠ `unvalued`, and his game not kicked off at page time — B1's
`is_locked` is as of the nightly run) in B1's weakest-slot order (margin, then value, then slot order;
at a tie of the cent-rounded stored margins the mart's `is_weakest_slot` goes first), skipping a starter
nobody on the bench can replace (margin = his whole value: the only K, the only DEF), up to three.
**The named alternative** is the player who enters the best lineup when that starter sits. B1's margin is
exactly that re-solve, and removing one starter changes the optimum along one alternating path (teammates
may slide between slots; exactly one bench player comes in), so the alternative is the bench player whose
value is `player_value − lineup_margin` (± 0.011: values and margins are stored to the cent, a K's season
PPG is solved unrounded). First choice: the best unlocked bench player eligible for the slot, when his
value is that one ("start Gainwell at RB2 over Wilson, 0.45"); otherwise the bench player with that value
comes in after a teammate slides over, and the card names the teammate ("Judkins would come in at FLEX and
Golden would move to WR2"). Checked against the solver on every proposed roster-week of 2026 weeks 4–18
(both leagues, 330 roster-weeks, 978 cards: 920 direct swaps, 58 slides, 978/978 re-solves bring in exactly
the named player and lose exactly the margin) and on 360 random rosters in `tests/test_cards.py`.
**Words**: the projected difference on the card is the margin; under 1 point "a coin flip", under 3 "a
lean", otherwise "clear". **Since plan D6** the headline is the probability that the starter outscores the
alternative (50–55% a coin flip, 55–65% a lean, 65%+ clear; § Ranges and decisions) and the margin is the
second line; the margin's words remain only where there is no probability (K, DEF, points-per-game values). The opponent's rank on a card is `mart_defense_vs_position_current.rank_std`
for his position (reference scoring, 1 = gives up the most), the same rank the Matchups page shows.
**Bench player on the player card**: the lowest-valued unlocked starter in a slot he can play and the gap
to him (a direct swap; a slide could make the real gap smaller — the card says "would have to beat", not
"is worth").

## Trades (T-01 evaluator, T-02 simulator, 2026-09-30; `league_lab.trades`, Trade Finder, the weekly pack)

**Question.** For a package — players of my roster for players of one other roster — what happens to *both*
best lineups this week and over the next four, to depth and roster size, and is it a fair price? Across the
league: who should I call, with what? Two answers, never blended: **fit** (lineup points) and **market**
(what the players are worth), plus a one-sentence verdict that reads both.

**Fit (lineup gain of a package).** Per roster and per week of the horizon (this week and the next three: the weeks
of `mart_league_roster_horizon`, § Roster value), with B1's `lineup.solve` on the players and values `ops.lineups`
holds for that roster-week (`RosterBoard`):

    gain(roster, week) = best lineup(roster − what it gives + what it gets − its cut) − best lineup(roster)

**Before** = `ops.lineup_totals.lineup_value` (reproduced to the cent by the re-solve). A player it gets is
carried as B1 carries him on his own roster (`roster_value.incoming_player`): nothing that week on a bye, Out /
Doubtful, NFL injured reserve or in Sleeper's IR slot; a taxi-squad player can play. **Locks**: a player whose
game that week has kicked off stays with his roster that week (his points count there) and moves from the
next week; a locked starter keeps his slot. **This week's gain** = the first week; **horizon gain** = the sum over
the four weeks. Gains are rounded to the cent; the page shows one decimal. Both sides are evaluated with the
same code (`evaluate(board, give, get)`: one board holds both rosters of the league).

**Depth, closest call, who starts and who sits** (this week, both sides). Depth = the best lineup the bench alone
would field (`solve(bench)`, B1's `bench_value`; before = `mart_league_roster_value.bench_value` to the cent).
Closest call = B1's `weakest` of the after-lineup (the unlocked starter with the smallest margin). Who starts = the
after-lineup's starters who did not start before (arrived, or up from the bench); who sits = the before-lineup's
starters who do not start after (traded, cut, or to the bench), each named on the page.

**Roster size.** Active spots = starting + bench slots of `roster_positions` (IR and TAXI slots are not spots);
active players = not in the IR slot, not on the taxi squad (B3's rule). Every player a roster gets takes an
active spot (Sleeper puts a traded player on the bench); a player it gives frees one only if he held one. A
roster left over its limit **cuts** until it fits (never more): the cut is the droppable player whose removal
costs the post-trade lineups least over the horizon (0 for a player who starts in none of them — the lineups
stay optimal without him), ties to the fewest rest-of-season projected points (B3's drop rule); every droppable
player is compared (the first version stopped after the first starter when no cut was free — found by the hand
check, fixed, and a test now holds it); two cuts are taken one at a time. Droppable = was on the roster, stays,
active, not locked this week, has a value in some horizon week (unknown is not zero). **The cut's loss is in the
after-lineups** (and so in the gain). A roster left with a spot **the trade opened** is shown the best free
agent to fill it: among free agents on an active NFL roster (not Out / IR; `mart_player_availability`), valued
per week at this league's projection (`ops.projections`; bye = no projection; Out / Doubtful, NFL IR or a game
already kicked off = can't play), the one whose addition raises the post-trade lineups most over the horizon,
then this week — exactly, with B3's entry bar (an add's gain with nobody dropped is max(0, value − bar), § Waiver
moves). The fill is reported, never added to the gain.

**Market (the fairness score), kept apart from fit.** Per player:

    season points = Σ ops.projections.proj_points (this league's scoring, each week rounded to the cent) from this week to the league's final
    market score  = max(0, season points − replacement(position))
    replacement   = the most season points of a free agent at that position (active NFL roster, not Out / IR); 0 if none

(`trades.MARKET_SQL`, `trades.REPLACEMENT_SQL`, `price_by_player`). What we chose and why:
*projection, not PPG*: the market score starts from the one projection every page uses (v2 in this league's
scoring, K and DEF at kd1.0), and v2 already weighs usage — its strongest inputs are expected points (xPPG, last 5
and season) next to points per game — so it is "xPPG-weighted" without a second model; the season's PPG and xPPG
are shown next to it (the market line) because PPG is what the other manager sees. *Position-adjusted by the
waiver wire*: a kicker projects about a WR3's season points, but a better one is on waivers (League of Scrubs:
the best free-agent kicker projects 127 season points, more than any rostered kicker), so his market score is
0; in the one-QB League of Scrubs the waiver wire holds 239-point QBs (a rostered QB below that scores 0), in the
superflex dynasty the best free-agent QB projects 113. *Whole points*: each player is rounded half up, then the
side is summed, so the fairness line's totals are the market column's numbers. A player with no projection has
no market score: counted as unknown and said so, never 0. **About even** = the two sides within 10 points or
10 % of the larger (`trades.about_even`).

*Why it is only a rough guide* (said on the page): it is this season only (a dynasty's future years, draft picks
and keeper costs are not in it); it counts every projected week, injured or benched (a player on IR is priced as
if he plays); the replacement is one free agent's projection (a hot pickup moves the bar); and other managers
price on names, PPG and need, not on our projection — the verdict says "expect", never "will".

**Market line** (every player in a package, next to the lineups, never added to them): market score, season points,
PPG and xPPG this season and position rank by season points in this league's scoring (`mart_league_player_season`),
games, age (from `dim_player.birth_date`) and NFL season (season − `rookie_season` + 1, 1 = rookie), and this
week's value.

**The three lines (T-02).**
* *Fit line*: "Fit (what the best lineups gain): you +g this week and +G over weeks 4–7; them +h and +H."
* *Market line*: "Market (season points above the best free agent at the position): you give M_out, you get M_in:
  about even | you get / give N more."
* *Verdict* (one sentence): whose lineup it helps and by how much (this week first, or the horizon first when the
  week is negative), then the market, then the likely answer — both lineups gain over the horizon: "worth
  offering", or "they may ask for more" when the market says they give up more; only mine gains: "expect a no",
  or "a rebuilding team might take it for the value" when the market says they get more; mine does not gain:
  "skip it", or "only worth it for the season value" when the market says I get more. Example (dynasty, Andrew's
  roster): "Helps you +5.4 this week (+27.3 over weeks 4–7), them +6.8 (+29.0 over weeks 4–7); the market calls
  it about even: worth offering."

**League rank change.** `mart_league_roster_rankings` (measures `lineup_value`, `horizon_value`, `bench_value`) with
the two rosters' values replaced by their post-trade totals; `rank()` semantics (ties share a rank).

**Partners (who to call).** For every other roster: the best **1-for-1** and the best **2-for-1** (two of mine
for one of theirs, or one of mine for two of theirs) that raise **both** lineups over the horizon (each ≥ 0.01),
ranked by the **smaller of the two horizon gains** (the trade both sides gain most from), then their sum; a trade
that helps only one side is never listed ("no trade helps both of you" is an answer per team). A two-for-one counts
only when each of the two players adds to the lineup of the team getting them after it loses the player it
gives; otherwise it is a one-for-one with a throw-in (a throw-in changes neither lineup: the receiver cuts his
cheapest player). The best partner = the roster whose best package ranks first. Moved players: every rostered
player with a value in some horizon week. The horizon is the test (it includes this week): a trade that helps
both this week and costs one side over four weeks is not one both should accept.

*Exact search with bounds (branch and bound).* A lineup is a maximum-weight matching, a gross-substitutes
valuation, hence submodular in the player set: adding a set of players gains at most the sum of what each would add
alone, and removing players never raises the total. So for a package my horizon gain is at most what its incoming
players add to (my roster − the players I give) minus what losing those costs me; the same for them; a 1-for-1's
bound is its exact value when no cut is needed, and a cut only lowers a gain. What one player adds to a roster-week
is exactly max(0, value − bar) (B3's entry bar), so every bound is a lookup once the bars of the rosters involved
(mine, theirs, each without one player) are prepared. Candidates are evaluated with the evaluator's own code in the
order of their bound until the bound drops below the best package found. `partners_exhaustive` evaluates every
package with no bound: identical results on 4 random 3-roster leagues × all shapes (tests) and on every partner of
both real leagues for all shapes (Andrew's rosters, after the cut fix: dynasty 11/11 partners identical, exhaustive
315 s vs 0.6 s; League of Scrubs 9/9, 64 s vs 0.6 s). **Timing** (page time, computed once per league / team / data
version and cached 10 min): every roster of both leagues, a fresh board each time, the sandbox shared with two
other builds (load 3.7): dynasty median 0.81 s, max 1.20 s (12 rosters, 114–288 packages re-solved in full each);
League of Scrubs median 0.63 s, max 0.98 s (10 rosters). Andrew's dynasty roster 12: 13,212 packages bounded, 149
evaluated.

**Checks.** `tests/test_trades.py` (33: 1-for-1 both gain reproduced by hand; 1-for-1 where one side loses, never a
partner trade; depth, closest call, who starts / sits; 2-for-1 with the forced cut and the market sums; the cheapest
cut when nobody is free (byes over the horizon; fails on the first version); a K-for-WR trade that empties the K
slot and prices the kicker at 0; bye weeks over the horizon; a trade that empties a slot; locks; IR / taxi spots;
the fill against brute force; 96 random packages never over the roster size, a single cut against brute force;
the partner search against the exhaustive search; fit / market / verdict lines; rank change; URL parameters) and
`tests/test_trade_finder_page.py` (AppTest on the database: the page opens on the best partner's trade, the
simulator equals `evaluate`, the market line's numbers are the table's, a pasted link reproduces the package,
broken links render, the buy-low list filters by position and owner).

**Not modelled.** Draft picks, keeper costs and seasons after this one (a dynasty trade's long run: the market
score is this season only); waiver priority / FAAB for the fill; what the other manager believes (the verdict
is a heuristic, not a prediction); a traded player's Sleeper IR / taxi status on his new roster (he takes a bench
spot); two cuts chosen jointly (they are taken one at a time); 3-for-1 or 2-for-2 in the partner search (the
simulator takes any package). No `metric_registry.csv` rows (seeds are out of bounds for this task); proposed:
`trade_fit` (v1.1: package gain per roster, week and horizon), `trade_market_score` (v1.0: season points above
the best free agent at the position, grain player × league × week).
## Value without a league (rv1.0, IN-2, Wave I-N, 2026-10-06; `refleague.value_table`, `refleague.values_from`, `/api/trade-calc/free`)

Browsing with a reference key (`ref:half`, `ref:ppr.sf.t10`, …; docs/ANY_LEAGUE.md § "The family of reference keys")
a player has **the same value the league screens show** — the trade calculator's market score (§ Trades: season points
above the replacement player at his position) — with the replacement level of a **typical league of the chosen
shape** instead of real rosters. One function (`values_from`), one population, the league path's horizon:

    season points = Σ his projection in this scoring, this week to the last regular-season week (byes out, each week
                    to the cent) — anyleague.ros_table over (this week, last REG week): MARKET_SQL's window
    value         = max(0, season points − replacement(position))
    replacement   = the season points of the best player at his position that a typical league of this shape leaves
                    free: the player right after the last one it rosters (0 when it rosters every one)

**The typical league** (`starter_counts`, `rostered_counts`): T teams (8 / 10 / 12 / 14), each starting QB, 2 RB, 2 WR,
TE, FLEX (RB / WR / TE), SUPER_FLEX (QB / RB / WR / TE) when the key says superflex, K and DEF. The starters are the top
of each position (T × the dedicated slots), then T FLEX and T SUPER_FLEX spots filled one at a time by the best player
left among the eligible positions. **Bench: 6 a team**, every size, shared by QB, RB, WR and TE in proportion to their
starting spots (largest remainders first); no kicker or defense on a bench, so the replacement K / DEF is the (T+1)th.
Population: every projected player on an active NFL roster (a team defense always) — `ros_table`'s `is_ranked`, the
rest-of-season mart's rank population. Rounded to a tenth (the screens show whole points).

**What it gives** (week 4, 2026, `ref:half`): rostered QB 23 · RB 50 · WR 61 · TE 22 · K 12 · DEF 12 (starters QB 12 ·
RB 27 · WR 33 · TE 12); replacement QB 212.6 (Justin Herbert) · RB 81.5 · WR 90.2 · TE 86.9 · K 112.6 · DEF 103.9. The
top: Bijan Robinson 201.9, Puka Nacua 139.8, Trey McBride 94.0, Patrick Mahomes 58.1. Value never falls as the league
grows (a deeper league leaves a weaker player free: TE top 80.0 / 81.8 / 94.0 / 98.8 at 8 / 10 / 12 / 14 teams), and
superflex raises a quarterback's (tested: `api/tests/test_in2.py`).

**Checked against the house league** (League of Scrubs — Half PPR, 10 teams, real rosters; its market score from
`MARKET_SQL` / `REPLACEMENT_SQL`): the season points are **identical** for every skill player of the top 12 at each
position (the reference prices the nightly's own lines; two defenses differ by 0.2–0.4: the DEF line is re-priced),
so the values differ only by the replacement level. They rank alike at RB and WR (Spearman 1.0 over each top 12), TE
0.98, QB 0.90; the levels differ: Scrubs' waiver wire holds better players than a typical league leaves (QB 243.1
Malik Willis, RB 107.8, WR 124.5, TE 111.3 — real managers roster by name, need and bye weeks, not by our projection,
and a 10-team league is shallower than a 12-team one), so `ref:half` reads 24–34 points above Scrubs at RB / WR / TE (the gap between the two replacement levels)
and its top QBs are worth 25–58 where Scrubs' are 0–28. At K and DEF they do not rank alike: Scrubs' best free kicker
(Cameron Dicker, 129.9) is the best kicker projected, so every kicker there is worth 0, while a typical league rosters
the top 12. The hand-back has the table (docs/STATUS.md § "Wave I-N" → IN-2).

**The trade calculator without a league** (`freetrade.py`): per side the values added up and the side's season points
with an 80% range (each player's rest-of-season P10–P90 read as a normal, players independent: the variances add);
the gap = what you get − what you give, its 80% range from the two sides' variances; **about even** when that range
holds zero, or the two sides are within 10 points or 10% (`trades.about_even`, the league calculator's rule); "how
much of the gap is one player": the most valuable player on the side that gets more, against the gap. An uneven
trade's spot is stated, never added: the side getting fewer players gets a spot back, worth one replacement-level
player (the best free FLEX-eligible player — QB too in superflex — whose value is 0 by definition). A player with no
rest-of-season projection makes his side's sum unknown, never 0.

**Not modelled.** A real league's waiver wire (above); keeper costs, draft picks, seasons after this one; injuries
beyond what the projection already holds; ESPN's and Yahoo's own K / DEF tables (the seed's are used). Registry row
`reference_value` (rv1.0, season points above the typical league's replacement, grain player × reference key × week;
`dbt/seeds/metric_registry.csv`, one appended line — the seed is IN-6's this wave).

## Cornerback matchups (cb1.0, plan R-14, 2026-09-30; `mart_cb_rankings`, `mart_cb_matchups`, `mart_receiver_vs_cb`)

**What public data can and cannot say.** Pro-Football-Reference's advanced defense (nflverse, 2018 on, a few
days after each game) charges each target to a *primary defender*: per defender-game targets, completions, yards,
TDs and INTs allowed. It does not say which receiver those targets went to. The participation file (nflverse, every
completed season; the current season arrives after its postseason) lists the defenders on the field per play (and,
from 2023, a man / zone label per play) — no assignment. FTN charting (`fct_play_charting`) has no coverage or
defender field (checked: read, catchable, contested, drop, screen, play action, box count, blitzers … nothing names
a defender). Nobody publishes receiver alignment (left / right / slot). So: **"covered by" is never claimed**; the
page says "likely across from him" (a guess from where his targets go, stated as one), "on the field for 61% of
his targets vs DET" (participation) and "in games he played" (the current season).

**Coverage snaps** (`int_defender_game_coverage_snaps`): the opponent's dropbacks he was on the field for
(participation); in the current season, his share of his team's defensive snaps (PFR snap counts) × the opponent's
dropbacks. Checked on 2025 against the play-level count: total 0.973 of it, 1.64 snaps a game off on average
(`assert_coverage_snap_estimate_tracks_participation`, warn).

**Rank** (`mart_cb_rankings`, one row per cornerback × season × window). Windows: `season` (that season to
date), `last_4` (his last 4 regular-season games, that season and the one before), `two_seasons` (the season
before + that season — what the card quotes: three games of a new season are a dozen targets per corner).
Cornerback = PFR snap position CB (or DB with a PFR position CB / DB) in at least half his games in the window
(PFR's own position when the snap row is missing); safeties and linebackers are out. Ranked pool = cornerbacks with
**≥ 20 coverage snaps per team game** in the window (80 over the last 4) and a target. Three numbers, sums first:
* targets per coverage snap (how often quarterbacks throw at him);
* **adjusted yards per target**: each game's expectation = the opposing offense's WR + TE yards per target over
  that game's season and the one before, the game left out; weighted by his targets in the game. Adjusted =
  his yards per target − that expectation + the pool's expectation, shrunk toward the pool's yards per target with
  30 targets: `((ypt − exp + pool_exp) × targets + pool_ypt × 30) / (targets + 30)`. It adjusts for the offenses he
  faced, not the receivers he covered (unknowable);
* passer rating allowed: the NFL formula on the summed components (targets as attempts), each part clamped to
  [0, 2.375] — not an average of per-game ratings.

`quality_score` = − the mean of the three z-scores inside the pool (sample sd); `quality_rank` 1 = hardest to
throw on (`rank()`); `quality_label` = **shutdown** (top quarter, `rank ≤ ceil(n/4)`), **target** (bottom quarter),
**solid** (the middle half). Component ranks (`rank_targets_per_snap`, `rank_adj_yards_per_target`,
`rank_passer_rating`, 1 = best) are published beside it. Sanity check, 2026 `two_seasons` (74 ranked): top 5
Patrick Surtain II, Joey Porter Jr., Trent McDuffie, Eric Stokes, Tarheeb Still; bottom 5 DeAundre Alford,
Tyrique Stevenson, Amik Robertson, Darrell Baker Jr., Cam Hart. 2025 `season` (72): top Surtain II, Porter Jr.,
Derek Stingley Jr., Still, Riq Woolen; bottom Greg Newsome II, DaRon Bland, Brandon Stephens, Hart, Baker Jr.,
Robertson. The first version (targets per snap alone, and a pool that let safeties in through a nickel depth-chart
listing) put Coby Bryant, Brian Branch and Kyle Hamilton at 1, 2 and 4 and Christian Gonzalez 78th of 82.

**Likely cover** (`mart_cb_matchups`, one row per WR / TE × regular-season week from 2025, every rostered WR / TE
plus every WR / TE on his latest team in the current season). The opponent's rank-1 LCB, RCB and NB from its depth
chart as of kickoff (the latest snapshot before it). His targets by pass location (left / middle / right, the
offense's view) since the start of last season, before the week (`fct_play`). Rule: fewer than 15 located targets →
no call; a TE → no call (tight ends mostly draw linebackers and safeties); else the outside corner on the side more
of his targets went — **the offense's left faces the defense's right corner** (LCB when the lean is right, RCB when
left; a tie goes right; a missing corner falls back to the other outside one, then the nickel). `side_share` /
`other_side_share` = the two outside shares; `call_strength` **clear** when they are 15+ points apart, else
**even**, and the other outside corner is named too. **Checked on 2025** (as-of rows, week 2 on, per corner-game
least squares of his PFR targets on the targets of the receivers called onto him and the offense's other targets,
among the three listed starters): clear calls (545 receiver-games, 1,434 targets) — the named corner was charged
with **0.204** of the receiver's targets (se 0.025), the other outside corner 0.141, any other target 0.137-0.140;
even calls (1,888 receiver-games) — 0.185 vs 0.163. The slot corner drew 0.115-0.146 per target of these receivers
(no more than other throws), so the card does not send a "slot" receiver to the nickel: public data cannot tell who
plays inside. **A lean, not an assignment.**

**Who he faced** (`mart_receiver_vs_cb`, receiver × cornerback × season, 2022 on). `on_field` (seasons with
participation): his targets / catches / yards / TDs on the plays that corner was on the field, and
`share_of_targets` = those targets ÷ all his targets against that corner's defense(s) that season. `same_game` (the
current season): his totals in the games the corner played and the corner's average share of the defense's snaps.
History on the card = against this defense this season (before the week) and with the likely cover on the field
(on-field rows, or same-game rows where the corner played half the snaps), summed since 2022.

**Shadow corners: tested, not shown.** Per corner-season, the targets he drew per target the opposing WR1 got
against per target everyone else got (two-regressor least squares over his games); flag = ≥ 10 games, ≥ 40 targets,
slope ≥ 0.30 and 0.25 above the other slope (`wr1_follow_slope`, `other_follow_slope`, `shadow_flag` in
`mart_cb_rankings`). On six corners commonly reported to shadow in 2025 it caught **1**: Jalen Ramsey (flagged);
Patrick Surtain II (the most negative slope of the season: quarterbacks stop throwing at a shadowed WR1), Derek
Stingley Jr., Sauce Gardner, Christian Gonzalez and A.J. Terrell missed. Of the 10 corners flagged in 2024, none was
flagged again in 2025 (1–6 of 13–20 in earlier years). The page says we cannot tell who follows the top receiver.

**Evidence on the page, no projection change.** "His points against the best corners": per WR on the roster,
points per game in the league's scoring (`fct_player_game_league`) since the start of last season in games where
the corner named across from him (that week's row) was a shutdown corner vs every other game with a named corner
(the corner's label from that season's `two_seasons` rank, i.e. with that season's later games — not as-of). The
projection (v2) is unchanged: using the corner would be a model change.

**Checks.** dbt: keys unique, ranked rows complete and in range (targets per snap 0–0.6, rating 0–158.4, adjusted
ypt 0–25, expectation 3–15), unranked rows carry no rank, `last_4` ≤ 4 games, labels in the set; called rows name a
corner with shares in order and a strength, clear calls name one corner 15+ points apart, uncalled rows name none,
location shares sum to 1, a ranked cover has a label; `assert_cb_rankings_pool_size` (≥ 48 ranked: the current
`two_seasons` pool and every completed season's own); `assert_cb_matchup_covers_lineup_receivers` (every WR / TE in
a proposed lineup of the current week whose team plays has a row, called or with a reason). `tests/test_matchups.py`:
`call_cover` and `rank_corners` are the Python twins of the two SQL rules, pinned on fixtures; the evidence script
re-derives every `mart_cb_matchups` call (16,972 rows, 0 differences) and rebuilds the 2026 `two_seasons` pool from
`int_defender_game_coverage_snaps` at full precision (74 ranked, 0 rank or label differences).

## Matchup comparison (plan R-11) and defense vs position as a picture (plan R-15), 2026-09-30

**Defense profile** (`mart_defense_position_profile`, metric defense_profile v1.0, one row per season × week ×
defense × position QB / RB / WR / TE), from the defense's regular-season games of that season **before** the week
(`assert_defense_profile_is_asof` recounts the games):
* opportunity allowed: targets + carries per game to the position (QB: pass attempts + carries); targets and
  carries also per game on their own (`rank_targets`, `rank_carries`);
* efficiency allowed: yards per opportunity (receiving + rushing; QB passing + rushing) and TD rate per opportunity
  (for a WR / TE opportunities are his targets and his few carries);
* points allowed per game (reference scoring, one scale for every league, as defense vs position);
* adjusted: points allowed above what the offenses it faced usually score to the position. Each game's baseline =
  that offense's points to the position in its other games before the week plus 3 × its last-season average,
  over (its other games + 3) (the league's last-season average when it has none); the sum of the game residuals ÷
  (games + 2), so two games cannot make a defense #1;
* indices vs the league over the same windows and `gives_up` in words (± 8% band): volume and big plays, volume,
  big plays, little of either, about average. Ranks: 1 = gives up the most, of the defenses with a game.

**The comparison**: two players (default = this week's closest call on the decision cards whose two players are
QB / RB / WR / TE: the starter and the bench player who replaces him), each with his projection, floor – ceiling
(v2 in the league's scoring, `mart_player_week_projections`), the opponent and its profile as of that week. The
verdict: **"The lineup says {starter} by {margin}"** — the margin the card shows (`lineup_margin`, the re-solve) —
when the pair is that decision, else "{A} projects {difference} more"; then the matchup: it **leans** to the player
whose defense's adjusted rank is 6 or more places kinder ("his defense gives up the 4th-most carries to RBs": the
lowest of the leaning player's defense ranks among carries / targets / yards per touch / TD rate for an RB,
targets / yards per target / TD rate for a WR or TE, volume / yards per play / TD rate for a QB), "agrees" when that
is the lineup's starter, or "the matchups are about even". The page says the projection decides (it already counts
the opponent); the comparison is context.

**The picture (R-15)**: `mart_defense_vs_position_current` (reference scoring, season to date and last 4 games).
Heatmap = every defense × every position the league starts (QB / RB / WR / TE, K where it starts one), cell color
= the defense's rank against the position (one blue ramp, darker = gives up more, so positions on different point
scales compare), the number = points allowed per game; your starters' opponents pinned at the top with ◀ and the
cell where your starter plays ringed; the other defenses by their mean rank across the positions. Ranked bars = one
position, every defense ranked, yours solid and labelled with the value and rank. "Only your opponents" is on by
default at the Phone level. The table behind both stays in the expander.
## Matchups: the tone and one rank direction (IB-3, Wave I-B, 2026-10-03; `research.defense_meaning` / `cb_meaning`)

The screen's main signal is a tone — **favorable / neutral / difficult** — and every rank on it runs one way:
**1 = the toughest for the offense**. Display only: the marts keep their own ranks (`rank_std`: 1 = gives up the
most; `quality_rank`: 1 = hardest to throw on) and the console keeps its words.

* **Defense vs position** (`/api/matchups/defense`, each team × position row): `n_ranked` = the defenses ranked at
  the position (`rank_std` not null); `tough_rank = n_ranked + 1 − rank_std` (1 = gives up the fewest points a game to
  the position this season, this league's scoring); `tough_rank_l4` the same on the last-4 rank. **Tone**: edge =
  round(n × 10 / 32) (10 of 32): `rank_std ≤ edge` → favorable, `rank_std ≥ n + 1 − edge` → difficult, else neutral —
  the same cut as the decision card's reason line (`cards.reason_pieces`: rank ≤ 10 "gives up the Nth-most", ≥ 23
  "the Nth-fewest"), so a card and a cell never disagree. `rank_words`: the nearer end in words ("gives up the
  2nd-most points to running backs" / "the 3rd-fewest").
* **Cornerbacks** (`/api/matchups/cb`, each receiver): `cover_rank` already runs 1 = hardest to throw on.
  **Certainty** from the mart's call: `call_strength = 'clear'` (his located targets lean 15+ points to one side) →
  *likely*; `'even'` → *unclear* (either outside corner, both named); no call (`tight end`, `too few targets`, `no depth
  chart yet`) → *no call*. **Tone** from the named corner's quarter (`quality_label`: shutdown → difficult, solid →
  neutral, target → favorable): on a *likely* call the likely corner's; on an *unclear* call the shared tone only when
  every named corner is ranked and they agree, else neutral (never the stronger of the two); no ranked corner named →
  none ("No read": unknown is not neutral). A corner's rank is said in words ("the 17th-hardest of 74 starting corners
  to throw on", the nearer end) with the certainty beside it; no "shutdown" badge.
* Tests: `api/tests/test_ib3.py` (the cut points, the scaling with n, the words, the corner rules; on both house
  leagues: `tough_rank` 1 = the fewest points allowed, difficult at the small ranks on both routes).

### Play evidence (px1.0, MX-2 and MX-3, 2026-12-28; `docs/PLAY_EVIDENCE.md`)

What the play-by-play, FTN's charting and PFR's advanced defense say happened, shown on In the Trenches and WR vs CB.
Research only. Every number is for a target week and reads the completed regular-season games of that season before
it; the league beside it is every team over the same weeks. Counts are summed before any division.

| Metric | Numerator | Denominator | Shown when |
| --- | --- | --- | --- |
| Hit-or-sack rate | dropbacks with a sack or a recorded QB hit (a play with both counts once) | the same dropbacks, all, or the charted ones with four / five or more / three or fewer rushers, or with / without a blitz | 20 dropbacks or more |
| Sack rate | sack plays | the same dropbacks | 20 or more |
| QB-fault sacks | sacks FTN flags as the quarterback's | sacks that carry the flag (never all sacks); the uncharted are a separate count | always as counts; a sentence at 5 charted |
| Rusher's line | PFR pressures, hurries, QB hits, sacks; the play-by-play's sack credit (halves 0.5) and QB-hit plays | none: nobody publishes pass-rush snaps | he has any figure |
| Run success by direction | designed rushes with EPA above 0 | designed rushes with known EPA, same direction | 5 or more |
| Stopped by direction | designed rushes gaining 0 or less | designed rushes with known yards, same direction | 5 or more |
| Deep target rate | targets thrown 20 air yards or more | targets with known air yards | 20 or more |
| Deep completion rate, completion over expected | completions (mean CPOE) on those throws | deep targets (with a known CPOE) | 10 or more |
| Catches of 20 or more a game | completions gaining 20 or more, whatever the depth | games | always |
| Disrupted targets | the receiver's targets with a credited pass defense or interception | his targets (`fct_player_game`) | always as counts |
| Passes broken up (corner) | plays with a pass-defense credit in the window's games (`mart_cb_rankings.pass_defenses`) | none | always |

A section is "thin" under three games (the pass-rush tables also under 20 charted dropbacks) and then has no sentence.
A designed rush is TR-1's. Blitz and rusher count are FTN's and are two separate splits. FTN's coding of blitzes and
of QB-fault sacks changed between 2025 and 2026, so no number here is compared across seasons. What is never derived:
a sack charged to a blocker, a receiver assigned to a defender, a pressure rate per rush. The limit printed with each
output is in the contract. Tests: `dbt/models/marts/nfl/play_evidence.yml` (three unit tests for the six regression
cases), six `dbt/tests/assert_play_evidence_*` and `assert_cb_rankings_credits_match_the_bridge`, `api/tests/test_mx3.py`,
`web/e2e/isaf-next-evidence/`.

### The corner's explanation (cbx1.0, MX-1, 2026-12-28; `mart_cb_rankings`, `corner_evidence`)

Why a corner ranks where he does, one tap from a receiver's matchup. It answers "how does this corner do when thrown
at"; it does not answer "how much of my receiver's work involves him" (that is the lean from his targets' side, shown
apart under "Who will he see?"). Nothing is computed outside the mart, and nothing that decides reads it.

* **New columns on `mart_cb_rankings`** (every season x window): `median_targets_per_coverage_snap`,
  `median_adj_yards_per_target`, `median_passer_rating_allowed` = `percentile_cont(0.5)` over the **ranked pool** of that
  season and window (the whole pool, never one team's; the same value on every row of the pool, unranked rows included
  for comparison); `yac_allowed`, `yac_completions`, `yac_per_completion_allowed` = PFR yards after the catch over the
  completions of the games that chart it (sums first; no completion, NULL); `first_game_date`, `last_game_date`
  (`dim_game.game_date`); `coverage_snaps_method` = `participation`, `snap_share` or `mixed` (a window holding both a
  completed season's on-field counts and this season's estimate).
* **The block** (`corner_evidence` on `GET /api/matchups/board` for WR and on `GET /api/matchups/cb`; nullable; one query
  for every corner the answer names, lists or expects, keyed by gsis id): per corner the three windows he has
  (`two_seasons` first: the board's own), each with rank / pool size / tier or "Too few snaps to rank" with the sample kept,
  games and first / last game, coverage snaps with the method and the minimum to rank, the three components (value,
  pool median, component rank), `strongest` (his best component rank; a tie names none) and "Throws his way" (completions,
  targets, completion rate, yards, raw yards per target, TDs, INTs, depth of target, YAC per catch, passer rating).
  Targets per coverage snap is shown per 100 snaps. `pass_defenses` is always null until MX-2 loads the play-by-play's
  credited defenders: shown as an em dash, never 0.
* **What the words say**: the score is the mean of three standardized numbers with the sign turned; the component ranks
  explain it and are never averaged; the three are not independent (yards count in the passer rating too). A coverage
  snap is a pass play he was on the field for: he may have rushed. A target is charged to one primary defender, whoever
  the receiver was.
* **Not done on purpose**: no recent-against-earlier comparison (it needs disjoint samples; `last_4` sits inside
  `season`); no head-to-head line (only charted matchup snaps could support one); no verdict on the receiver.
* Checks: `cb_rankings_ranked_rows_have_pool_medians`, `cb_rankings_window_dates_in_order`,
  `cb_rankings_yac_needs_completions`, `cb_rankings_method_matches_estimate`, `assert_cb_rankings_median_splits_pool`;
  `api/tests/test_mx1.py`; `web/e2e/isaf-next-coverage` (390 px and desktop).

### Current personnel (pers1.0, IF-3, Wave I-F, 2026-10-03; `cards.corner_personnel`, `research.matchup_evidence`)

A defense's rank against receivers was earned by the corners who played its games. When they are not the corners
expected this week, the rank is less representative and must not settle a close call. The **matchup evidence**
(`/api/compare` `a|b.matchup_evidence`, the player card's `matchup_evidence`, `/api/matchups/cb` rows) keeps three
parts apart:

* **History**: the rank the screen shows — Compare and Matchups: this league's scoring (`research.league_dvp`,
  `rank_std`); the card: `mart_defense_vs_position_current` (the reference league's scoring, the card's "Next:" line) —
  with its games, period ("2026, weeks 1–3"), scoring, and **not adjusted for the offenses it faced**; the
  opponent-adjusted rank (`mart_defense_position_profile.rank_adjusted`, reference scoring) beside it.
* **What changed** (receivers only; corners are what the evidence covers):
  * *regulars* = the defense's corners with at least **50% of the leading corner's coverage snaps** this season
    (`mart_cb_rankings`, window `season` — the games played so far, latest, not as-of; at most three);
  * *listed* = its depth chart as of the game: `mart_cb_matchups`' left / right / slot corner (rank 1, the latest
    snapshot before kickoff);
  * *cannot play* = the availability overlay (`availability.now`: ESPN / Sleeper, the newer wins; Out, Doubtful, IR,
    PUP, NFI, suspended, inactive) with its source and date. A listed starter who cannot play gives his spot to the
    next corner at that spot **on the same depth chart** (`mart_matchup_cb_context`, depth rank 2+);
  * *missing* = a regular who is not expected: he cannot play (status, source, date) or the depth chart no longer
    starts him ("no longer listed as a starter"); *expected* = the corners who start, each with his two-season rank
    in words or "unranked (insufficient snaps)", `is_new` when he is not a regular, `replaces` when he took a spot.
  * kind: `changed` (a regular is missing), `same`, `unknown` (no depth chart before the game, or no games this
    season); `not_checked` for QB / RB / TE.
* **Implication**: `less_representative` ("the historical rank is less representative this week: both starting
  corners changed" — the words count them), `stands` ("the same corners"), `unknown`, `unchecked`.
* **Forecast treatment**: **contextual only; not in the forecast.** The projection's opponent inputs
  (`projections.BASE_FEATURES`) are `opp_allowed_std`, `opp_allowed_l4`, `opp_rank_std`, `f_opp_allowed_diff`,
  `league_allowed_avg` (the points this defense has allowed to the position) and the betting lines
  (`implied_team_total`, `spread_line`, `total_line`); the personnel group (`pn_*`) is the player's own team. Nothing
  says who plays corner. `api/tests/test_if3.py` parses the feature list: an opponent-personnel input fails it.

**What it changes.** No number. A receiver whose opponent's corners changed: the card's matchup piece
(`cards.reason_pieces`) stays a fact but scores 0 under its own kind (`matchup_caveat`), so `cards._tiebreak` never
breaks a coin flip on the matchup (either player's) and the coin flip says "the matchup rank does not settle it this
week: Carolina's starting corners changed (Jackson and Horn are on injured reserve)"; the compare's verdict keeps the
projection's head and drops the matchup lean for the same words; `cards.decision_cards`' frame carries
`matchup_uncertain` (My Week's "No clear upgrade" words, IF-4). The console's cards read the depth chart only (no
overlay); the API sets `cards.STATUSES = availability.now`.

**Known limits.** The regulars come from the latest season window (a replay of an old week sees later games); a
corner who changed teams counts for his latest team; the overlay's entry is the status and its date, not the team's
announcement URL (`ops.events`, designed in the IF-3 hand-back, would carry it); one corner of two missing is already
"less representative" (no threshold is invented for "how much").
*Wave I-G (IG-2): the URL now carried.* The event store (`events.events`, `docs/HOSTING.md` § "Events") keeps each
injury-report move with its source URL, so every missing regular with a status carries the stored event:
`changed.missing[].event = {id, kind, source, url, at, status, headline}` and `changed.missing[].url`, with
`changed.events` listing them (`research._cite_missing`: the opponent's live availability events, `events.for_team`,
then the player's own, the last 60 days; the one that says he cannot play, his overlay status first). The URL is the
source's: the player's ESPN page for an ESPN report (ESPN's injuries feed carries no story link); a Sleeper report has
none. The team's own announcement (the Panthers' release) is still not read — no feed of team sites is licensed — so
the citation is ESPN's (or Sleeper's) record of it, dated with the report's time. No event (the store off, empty,
unreachable; a depth-chart change): `event` and `url` are null and the overlay's status, source and date stay. The
words and the numbers do not change.

## Matchups for everyone: the board and the one tone (mb1.0, IN-3, Wave I-N, 2026-10-06; mb1.1 the Wave I-O fix round: the defense's tone alone; `matchup_board.matchup_context`, `GET /api/matchups/board`)

**The context** (`matchup_board.matchup_context(season, week, gsis_ids=None)`; DFS and the home read it). One entry per
QB / RB / WR / TE with a game in the week: the week's projection rows (`mart_player_week_projections`, one row per
player) plus every receiver `mart_cb_matchups` lists for the week; the game from `dim_game` (a player on a bye is
absent). **Scoring-free**: one scale for every league.
* `defense` = `mart_defense_vs_position_current` (season to date, the reference league's Half PPR points allowed)
  through `research.defense_meaning`: `tough_rank` (1 = gives up the fewest points to the position), `n_ranked`, the
  tone (the IB-3 cut: 10 of 32 at each end), `words` ("Atlanta gives up the 7th-most points to receivers").
* `cb` (wide receivers only; `None` for TE / RB / QB) = the week's `mart_cb_matchups` row through `research.cb_meaning`:
  `certainty` likely (his located targets lean 15+ points to one side) / unclear (either outside corner) / no call;
  `corner` = the corner named first and `corner_rank` his two-season rank (1 = hardest to throw on, of `cb_n_ranked`);
  `shutdown` = every named corner is a shutdown corner (the top quarter): on a likely call the one, on an unclear call
  both; `tier` = the first named corner's quarter (shutdown = the top quarter, solid = the middle half, target = the
  bottom quarter; None when unranked) — **information**: `cb.tone` is always None (mb1.1, the Wave I-O fix round). A
  receiver with no row for the game: "no call". **A corner the call names who is not expected to
  play** (listed on the depth chart, but the availability overlay says he cannot play: `cards.corner_personnel`, the
  matchup evidence's own read) → "no call" ("no corner call: Trent McDuffie, named on his side, is not expected to
  play"): the context never names as across from him a corner who is out; the row's evidence names who is expected
  instead.
* **`tone` = the defense's alone** (`combine_tone`, mb1.1; **changed 2026-10-06, the Wave I-O fix round**, the PO's
  decision on IO-1's grade below — § "The context record": on 2,190 called receiver-games, 2025 and 2026 weeks 1–4,
  as-of ranks, a likely shutdown corner −0.39 points against the other called receivers (−1.39 to +0.72, 99 games), a
  likely easy corner −0.02 (−1.11 to +1.22, 79 games): no measurable effect). The corner, its certainty and its quarter
  never move it; no defense read → no tone (unknown is not neutral).

  | defense \ corner | any corner, any certainty, or no call |
  |---|---|
  | favorable | favorable |
  | neutral | neutral |
  | difficult | difficult |
  | none | none |

  Until mb1.1 (Wave I-N, mb1.0) a likely corner moved the tone: a shutdown / easy corner moved a neutral defense to its
  side and cancelled the opposite side to neutral.
* `words` = the defense's sentence only (mb1.1): "Atlanta gives up the 7th-most points to receivers." The corner's
  sentence is `cb.words`, short enough for a DFS chip, in plain words for the quarter: "Trent McDuffie (a top-quarter
  corner, #3 of 74) is likely across from him" · "either Woolen (top quarter, #8 of 69) or Mitchell (top quarter, #9 of
  69) could be across from him" · "no corner call: too few targets to tell his side" (mb1.0 said "a shutdown corner",
  "easy to throw on", "an average corner" and joined the two sentences). The board and the "My players" view show the
  corner in neutral ink (no tone colour, no "Shutdown corner" badge); the home's "Matchups to target" prints the
  defense's sentence only.
* Cached per (season, week) in the memory budget's `matchup_week` region (≤ 8 entries: the context, the corners now,
  the evidence; 10 minutes; ~800 players); each league scoring's board frame in `matchup_board` (≤ 24, least recently
  used first), so cycling the 20 reference scorings never evicts the week (the review's L2, fixed at the merge).
  Never raises: a missing mart, a week without games or any error → `{}`. Measured on the sandbox (week 4, 792
  players): 172 ms cold, 6 ms warm.

**The board** (`GET /api/matchups/board?league=&position=WR|TE|RB|QB&q=&game=&tone=&sort=&limit=&offset=`, the
`research` bucket). Rows: every player at the position with a game and a projection in the league's scoring this week
(`research.projections`: the league mart for a house league, the week priced on request otherwise), the game (home /
away, kickoff), the projection and its range (low-end p10 – high-end p90), the context, the corner detail (the named
corners in words, the certainty in words, his history against the likely corner) and the matchup evidence
(`research.matchup_evidence` on the reference mart, as the player card has it). A real league adds who has him; a
reference key never does. `q` = 2–40 characters, matched as text on the name (letters only after normalising; a
character no name has — `%`, `_`, a digit — matches nobody); `game` = one of the week's `dim_game` ids; `tone` =
favorable / neutral / difficult / none (the defense's tone, mb1.1); `sort` = projection (default) / tone (best matchup
first: the defense's) / corner (the easiest corner to throw on first, no ranked corner last — a sort, not a claim); `limit` 1–100 (25), `offset` 0–5,000. The evidence does not
depend on the league (its ranks are the reference mart's): it is kept per week for every league. Timings on the
sandbox (the fixture API over HTTP, WR, `ref:half`, six workers sharing two cores): **cold 0.59–0.64 s** (a fresh
process: the pool, the week's board, the prices), **warm 15–19 ms** (a house league 22 ms; `limit=100` 25 ms warm,
0.16–0.20 s the first time its rows' evidence is built). Memory: the two regions held 4.2 MB with every
position of five leagues paged through (the week's context, five league frames, the corners, ~580 players' evidence).

**What the WR vs CB view reads** (UX-1, additive; nothing is ranked or priced by it). A WR row also carries
`target_locations` = `{located, left, middle, right, first_season, season, through_week}`: `mart_cb_matchups`' own counts
of his regular-season targets with a recorded direction, from the start of last season up to the week before this one,
whatever team he was on, from the offense's view. It stands without a corner call (too few targets, no depth chart, a
corner who is out). `located` 0 = none recorded, so no share exists; null = the mart has no row for him. Each corner in
`cb_detail.named` has `gsis_id` (the mart's depth-chart id) and `headshot_url` (`dim_player` by that id; null = initials).
`gsis=<id>[,<id>…]` (≤ 40) returns those players whatever page they are on, started games included, with `gsis` echoed and
`absent` = the ones not on the board and why (bye / not playing / position / no team / no projection / unknown).
`/api/matchups/cb` adds `gsis_id` to `named_corners` and `roster_slot` (starter / bench / ir / taxi) to each receiver.

**What is in the projection, and what is not** (`IN_PROJECTION`, asserted against `projections.BASE_FEATURES` by
`api/tests/test_in3.py`): the defense against the position **is** an input (`opp_allowed_std`, `opp_allowed_l4`,
`opp_rank_std`, `f_opp_allowed_diff`, `league_allowed_avg`, read as of the week from `mart_defense_vs_position`), and
so are the betting lines; **who plays cornerback is not**. The corner calls are a lean from where his targets go,
checked on 2025 for which corner draws his targets (§ Cornerback matchups: 0.204 of his targets on a clear call against
0.141 for the other outside corner); **whether a tough corner lowers a receiver's points has not been graded**. The
screen says both, once.

**Coverage** (the sandbox's database, `ref:half`): week 4 (the pinned decision week), 219 wide receivers with a
projection and a game — **36 likely, 96 unclear, 87 no call** (all "too few targets with a direction to tell his
side"); 14 face shutdown corners only (7 on a likely call); the corner moved the tone for **6**. Among the 41 projected
8+ points: 6 likely, 35 unclear. Week 5: 207 — 43 likely, 90 unclear, 74 no call; the corner moved 9.

## "Value to my lineup" (IB-3, Wave I-B, 2026-10-03; `ondemand.lineup_values`, `/api/ros?view=lineup&team=`)

What a player is worth to **one roster's best lineup** over the weeks left (this week to the league's final), summed
week by week on the trade engine's rest-of-season board (`decisions.window_board(ctx, "ros")`: the four-week lineup
horizon, then the rest-of-season per-week projections; byes, the IR slot, NFL injured reserve as there; IB-0's
availability overlay through the board), each week solved with the waiver engine (`waivers.prepare` / `entry_bar` /
`_what_if` on `lineup.solve`'s matching):

* **one of yours**: what the lineup loses without him = total − max(the best lineup without him, the best lineup
  without him plus the best free agent at his position that week) — his edge over the next-best who would take his
  place, bench or waiver wire (a lone kicker is worth his edge over the best free kicker, not his whole projection);
* **anyone else** (free agent or another roster's): what he adds if he were on your roster, nobody dropped (a bench
  spot is assumed): Σ max(0, his value − the entry bar of the slots he can play). A free agent's weeks are his
  rest-of-season projection; Out / Doubtful this week (the overlay) → nothing this week; IR / PUP / suspended → nothing.
* **A starter whose game has started** (1.1, 2026-12-26): his slot is opened and the week solved again with every other
  lock kept, so he is worth what the lineup would lose without him (1.0 left him out of the solve and said 0). A value of
  0 names a free agent only when no player on your own bench does as well.
* **A rostered player with no projection** because he has no gsis id yet is listed by name (`no_projection` on
  `view=outlook`), never left out and never 0.
* `lineup_points` (≥ 0), `lineup_weeks` (weeks he starts, or would), `lineup_kind` (mine / fa / others), `lineup_why`
  (one sentence). Ranked by `lineup_points`, then `lineup_weeks`, then rest-of-season points. A backup QB in a one-QB
  league is 0 except in his starter's bye week (and 0 then too when a free agent would outscore him).

### Team units and the value rule (IG-1, Wave I-G, 2026-10-04; `decisions.unit_market`, `trades.value_gap`)

* **A team unit's season value** (MyFantasyLeague's team QB / team kicker, TMQB / TMPK): the trade context's market
  (`TradeContext.points` → `trades.market_by_player` / `price_by_player`) had no row for a unit, so the verdict's season
  value, the calculator's warning and the Finder's rule left it out ("Not counted (no season projection): Houston Texans
  QB"). Now: **season points** = Σ over the market's window (this week to the league's final —
  `market_points`' window, the season every player is priced over) of the unit's priced week (`lw.priced[w].units`: IC-4's
  per-week unit rows — the team's best-projected quarterback who can play that week, priced as TMQB; the team's kicker
  for TMPK), each week rounded to the cent; a bye week has no row and adds nothing (a player's bye likewise). **The
  replacement** = the most season points of a **free unit of the same kind** (`anyleague.free_agents` keeps one free unit
  per team), never a player; season value above replacement = max(0, season points − replacement). A unit with no
  priced week has no row (unknown, not 0); no free unit priced → baseline 0 (the players' rule for a position with no
  free agent). On the fixture (MFL 70587 team 8, weeks 4–18): Houston Texans QB 355 season points, the best free team QB
  Arizona Cardinals QB 378 → 0 above; the best free team kicker New Orleans Saints K 169. A unit's season points equal
  its rest-of-season rows (`weeks_json`) summed over the same weeks (`api/tests/test_ig1.py`). House leagues have no
  units: their market is unchanged to the bit.
* **The Finder's rule (a) on value, not volume** (ti1.2): `trades.value_gap` — the season value above replacement you
  give (whole points per player, as the tables sum it) exceeds what comes back by more than 25% of what you give **and**
  the two are not about even (`about_even`: within 10 points or 10% — a warning never contradicts the verdict's "about
  even by season value"); every player of the package needs a value. One rule for the Finder (`partners`' `allow`) and
  the calculator's warning (`calc_sanity`). The raw rest-of-season line stays on the calculator, labelled "all
  positions added up — not a fairness test" (IF-2). What it changes (fixtures / the clone, next four weeks): Scrubs
  roster 6 — 5 cards → 7, 2 left out → 10 (in: Williams → Purdy + Likely, Lamb → Allen + Chase, Williams → Kyler
  Murray, Lamb + Javonte Williams → Taylor; out: Warren → Andrews + Purdy "20 for 3", Lamb → Allen + Golden "69 for
  35"); MFL 70587 team 8 — 15 → 17 cards, the headline unchanged (Chicago Bears QB → Kansas City Chiefs QB + Rice, now
  "0 for 29"); "Chicago Bears QB + Tuten for Coker" (IA-2: "484 rest-of-season points for 141") is suggested (14 for 14);
  Tuten → Wan'Dale Robinson stays out ("14 for 0"). No gain number moved.
* **A side with an unvalued player** has no season-value sum (`decisions.known_value`: the Finder's rows' `price_out` /
  `price_in`, the calculator's other-objective words) — the partial sum of the others is not that side's value.
* **No projection** (AGENTS.md rule 5): the solver carries a player with no projection row at 0 (`value_source =
  'unvalued'`); the API sends `null` + `no_projection` (My Week's lineup and bench, Team's roster, the trade answers'
  lineups / starters in and out / `this_week`, a Waivers drop with no rest-of-season row), My Week's `n_unvalued` (the
  starters the total counts at 0) and `unvalued_words`; the web shows a dash titled "no projection", the console a
  blank with the flag "no projection".

### The three views (II-4, Wave I-I, 2026-10-04; `ondemand.season_view`, `/api/ros?view=outlook|upgrades|projections`)

The fifth review (§ 6): one label over two counterfactuals made an owned player's loss and another team's player's
hypothetical gain read as one number (Bijan, on another roster, led "Everyone" at about +124). Season is now **three
named views; the arithmetic above is unchanged** — the same rows, the same values (`api/tests/test_ii4.py` checks
every outlook / upgrades row's `lineup_points` against `view=lineup`'s, and projections' `ros_points` against
`view=points`'). `view=lineup` / `view=points` answer as before (old links, pinned tests).

| View | Rows | The number | The counterfactual said on the page |
|---|---|---|---|
| **My roster outlook** (`outlook`, the default with a team) | your players only (`lineup_kind = mine`) | `lineup_points`: what your best lineup loses over the weeks left without him | "Your players only. Each number is what your best lineup loses over the weeks left without him: his edge over whoever would start instead (your next-best player, or the best free agent at his position). A reserve who never starts adds nothing here; his injury cover is shown apart and is not added in." |
| **Potential upgrades** (`upgrades`; `who` = all / fa / others) | everyone else | `lineup_points`: what he would add if he were on your roster, nobody dropped, nothing sent — **before acquisition cost** | "Before acquisition cost: what each player would add to your best lineup over the weeks left if he were on your roster, with nobody dropped and nothing sent. A free agent costs a roster spot (the add / drop on Waivers prices it); a player on another team costs what you send (the trade calculator subtracts it). This is not his trade value." + "Not included: the drop a free agent needs, the players a trade sends, a waiver claim that might be lost." |
| **Rest-of-season projections** (`projections`; the web asks the plain `/api/ros` path and says the API's words from `lib/ros.ts` `PROJECTIONS_VIEW`, pinned equal) | everyone at the position | `ros_points` (total), `ros_per_game` (= ros_points ÷ ros_games, one decimal), `ros_games` (expected games: byes out), the 80% range (p10–p90), `playoff_points` (the league's playoff weeks) | "Projected points in this league's scoring over the weeks left, whoever rosters him: no roster, no lineup and no cost considered." |

* `season_view = {key, label, counterfactual, costs_included, costs_not_included}` on each of the three answers.
* **Contingent injury cover** (outlook rows, `cover = {points, weeks, words}`): over his **bench weeks** (the weeks he
  is in the pool but not a starter), max(0, his week value − the best free agent at his position that week), averaged
  per week — what he is worth if a starter there misses a week. **Never added to `lineup_points`.** `null` when he
  starts every week or no free-agent bar is known for any bench week (unknown is not zero); "none over the waiver wire"
  when the average is under 0.05.
* **The next step** (upgrades rows, `acquire`): a free agent → `/waivers?add=<sleeper id>` (the add / drop comparison:
  the drop is the cost); a rostered player → `/trade-calc?partner=<roster>&get=<sleeper id>` (what you send and any
  drop subtracted there). A hypothetical starter-point gain is never labelled trade or market value.
* `lineup_start_weeks` (the weeks he starts, or would) rides on every lineup row; `lineup_sid` / `lineup_owner` say who
  he is to the next step. No number moved.

## Role alerts (ra1.1 rule, version ra1.2 since 2026-10-01; plan R-10, 2026-09-30; `league_lab.signals`, `ops.player_role_alerts`, `mart_player_role_alerts`)

**Question.** Has a player's *role* changed in his last one to three games, and why — before his points show it?
A role alert is a detected role change with a stated cause, not a hot streak: a big game on the same snaps and
targets is not one.

**Inputs.** `intermediate.int_player_game_role`: every QB/RB/WR/TE on a team's weekly roster (or who played for it)
× each played regular-season team game, with `status` (played / out_injured / inactive), snap share (0 when he
missed a game that has snap counts), route share (routes proxy over dropbacks with participation — past seasons
only, NULL in-season), target and carry share with the team's totals; the injury report of the next week; last
season's median snap share; nflverse depth charts (2025 on): his best rank at his position in the team's last
snapshot before each game.

**Rule (per player × game W, k = 3, 2, 1 games held).** Window N = his last k games (injury absences skipped, a
healthy scratch counts 0), prior P = up to 8 games before it. A share *changed* when (1) the window level (mean
snap / route share; Σ targets / Σ team targets, carries likewise) is at least STEP above (below) the prior's
**median** (a short fill-in stint inside the prior does not become the baseline) — STEP snaps / routes 0.20 (QB
0.30), target share 0.08, carry share 0.15 — and every window game is past the step while the game before the window
was not; (2) the new level (up) or the old one (down) is a real role: FLOOR snaps / routes 0.45 (QB 0.50), targets
0.12, carries 0.30; (3) z = change / (σ × √(1/k + 1/n_prior)) ≥ 2.0, or ≥ 1.5 with a named reason, σ = the median
within-player game-to-game sd of that share at the position (2016–2025: snaps 0.12–0.17, routes 0.15–0.20, targets
0.055–0.072, carries 0.15). Then: at least one **structural** share (snaps or routes) changed, except an RB's carry
share with a named reason or two games (ra1.1: a target or carry share alone held 32–42% of the time in 2025); one
game alone needs a snap / route change and not a 20+-point blowout, or a named reason; a one-game **drop** needs a
named reason (ra1.1: 32% held without one) and is skipped when he is on next week's report as Out / Doubtful / IR;
a bigger role is never read from a game he missed, nor from his return from injury; an up change whose window
included an injured starter's absence that has already ended (the starter is back for the latest game) is expired,
not news. The alert keeps the longest k with a named reason, else the longest k; after three games the change is
his role (his last-3 inputs have caught up) and it stops being reported.

**Named reasons (`trigger_kind`) and kind.**

| Reason | Detected as | `kind` | `cause_text` |
|---|---|---|---|
| traded | his own team changed between the prior and the window | new_team | "traded to BUF" |
| teammate out, injured / traded / released | a starter of his group (QB; RB; WR+TE; median prior snap share ≥ 0.40 RB, 0.50 others; with < 2 prior games, last season's level) played the last prior game and missed every window game (out_injured, gone, traded_away; a game he barely played (< 10%) counts as injured when he is Out / Doubtful / IR next or misses the next game hurt) | absence_beneficiary | "Zack Moss out injured", "Amari Cooper traded" |
| teammate benched | the same, but inactive while healthy or < 10% of the snaps | depth_move | "Russell Wilson benched" |
| depth-chart move | his rank crossed the starter line (QB/RB/TE 1, WR 3) between the snapshot before the last prior game and the one before the latest game | depth_move | "up to RB1 on the depth chart" |
| a new starter took over (down only, a label) | a teammate below the starter line in the prior starts every window game | depth_move | "&lt;name&gt; took over" |
| teammate back (down) | a teammate missing from the last prior game starts every window game | role_down | "Chuba Hubbard back" |
| none | — | role_up / role_down | "no teammate out, no trade: the coaches changed his role" |

**Evidence, confidence, expiry.** `snap_from → snap_to` (and routes / targets / carries: before = prior median,
after = window level), `change_text`; `games_held` 1–3 ("one game so far" … "three games: this is his role now");
`expires_after_week` = W + 3, `expiry_rule`; an absence beneficiary's alert also ends when the injured teammate is
back: `mart_player_role_alerts.trigger_ended` (active on his NFL roster with no injury designation on the latest
report), and `is_live` = the alert game is his team's latest game and the reason has not ended.

**Validation (`league-lab signals-backtest`, the rule as it runs in season: no routes).** Known cases — the alert
fires in the week of the change with the right cause: Chase Brown (CIN) 2024 wk 9, absence_beneficiary "Zack Moss
out injured", snaps 36% → 80%, carries 49% → 87%; Cedric Tillman (CLE) 2024 wk 7, "Amari Cooper traded", target
share 1% → 25%, snaps 34% → 82%; Drake Maye (NE) 2024 wk 6, depth_move "Jacoby Brissett benched", snaps 0% → 100%;
Jaxson Dart (NYG) 2025 wk 4, depth_move "Russell Wilson benched", 4% → 97%; Rico Dowdle (CAR) 2025 wk 5,
"Chuba Hubbard out injured", snaps 36% → 67%, carries 32% → 72% (no alert in wk 7 when Hubbard was back; a second,
cause-less change from wk 9: "up to RB1 on the depth chart"); TreVeyon Henderson (NE) 2025 wk 9, "Rhamondre
Stevenson out injured", routes 30% → 90%; Amari Cooper (BUF) 2024 wk 7, new_team down, snaps 89% → 35%.
No alert for players who merely had a big week: of the 44 games in 2024–25 where an established (≥ 60% snaps over
his last 3) RB/WR/TE scored ≥ 25 points and ≥ 2.5× his PPG, 43 fired nothing — the one was TreVeyon Henderson's
third game of a real change. The two controls: Ja'Marr Chase 2024 wk 10 (49.9 points) and Kyle Pitts 2025 wk 15
(40.1 on a 7.7 PPG season) — no alert that week, nor any other week of their seasons. DeAndre Hopkins (KC) and Davante Adams (NYJ) after their 2024 trades: no
alert (their role did not change).

**Precision** — first detections (a change is re-reported at two and three games), "real" = the mean of the
primary share over his next three games (games missed injured skipped) kept at least half the change; an absence
alert whose injured teammate was back for the next game is "expired" (it lapsed as designed), not false; an
absence alert only counts the games the teammate still missed:

| Season | Bigger role: real / false (precision) | expired | unresolved | Smaller role: real / false (precision) |
|---|---|---|---|---|
| 2023 | 114 / 37 (75.5%) | 34 | 52 | 73 / 29 (71.6%) |
| 2024 | 123 / 41 (75.0%) | 34 | 49 | 62 / 42 (59.6%) |
| 2025 | 120 / 60 (66.7%) | 29 | 46 | 77 / 43 (64.2%) |

2025 by kind: absence_beneficiary 68%, depth_move 67%, role_up 62%, role_down 65%, new_team 4 of 6. ra1.0 (before
the structural requirement, the 1.5 bar with a reason and the one-game-drop rule) was 57% / 51% on 2025 (measured with routes).

## Scenario upside (sc1.0, plan R-12, 2026-09-30; `ops.player_scenarios`, `mart_player_scenarios`, `ops.waiver_upside`)

**Question.** If a bigger role holds, what does he project — and how much should anyone believe it?

**Scenario.** For every QB/RB/WR/TE with a live bigger-role alert (not lapsed: an injured teammate expected back
ends it), each week from the next unplayed one to `expires_after_week`: the **base** is the stored projection (the
same component models, refitted in `signals.component_models` on the same rows with the same seed; `project` checks
the refit reproduces every stored `proj_points` to 1e-6 and fails the step otherwise). The **larger role** re-predicts
the stat line from the same as-of row with his last-3 opportunity inputs set to the level of the games since the
change — snap share, target / carry / air-yard / first-read share, targets, carries, attempts, red-zone chances and
expected points per game — each capped at the position's 90th percentile of the training player-weeks unless his own
level is already above it; catches, yards and TDs per game scale with the volume at his own last-3 rate (a larger
role, not better hands); `ppg_l3` moves by the priced change of that line. Priced in each league's scoring.
`with_alert_points` = base + hold rate × (larger − base), hold rate = the share of 2016–2022 bigger-role alerts still
real three games later (one game held 69.5%, two 76.4%, three 81.4%).

**Calibration before a probability is shown** (`league-lab signals-backtest --seasons 2023-2025`): every bigger-role
alert of 2023–2025 at QB–TE with a next game (absence alerts whose teammate played that game dropped: lapsed), the
as-of row for his next game re-priced with component models fitted on the seasons before, against his points per
game over his next three games (reference scoring):

| Games held | alerts (scenario moved) | larger role nearer than the projection | "with the alert" nearer | mean miss: projection / larger / with | mean gap (larger − base) | mean (actual − base) |
|---|---|---|---|---|---|---|
| 1 | 285 | 45.6% | 47.0% | 3.34 / 3.37 / 3.31 | +1.04 | +1.12 |
| 2 | 266 | 47.4% | 48.1% | 3.30 / 3.29 / 3.29 | +0.48 | +0.71 |
| 3 | 18 | 72.2% | 72.2% | 2.70 / 2.53 / 2.56 | −0.19 | −0.31 |

**Decision: shipped as a "what if"** (`SCENARIO_SHIP = False`, `presentation = 'what if'`): neither line was the
nearer number more often than not at one or two games held, and the mean miss moved by under 0.04 points. The page
shows the larger role and its hit rate ("tested on 2023–2025: after 285 alerts like this, the next three games landed
nearer it than the projection 46% of the time"), never a chance. What the backtest does say: these players did
outscore their projection on average by about the scenario's gap (+1.12 vs +1.04 a game at one game held) — the
projection under-reacts to a new role on average, but single outcomes are too noisy (and right-skewed) for the
scenario to be the better call for one player. By position the gap was about right for RB, too big for WR (+0.83
gap, +0.17 actual) and too small for QB / TE. A rule or feature change re-runs the backtest before the constants
(`HOLD_RATE`, `BACKTEST`, `SCENARIO_SHIP`) change.

**Upside stash** (B3's `list_kind = 'upside'`, `ops.waiver_upside`): per roster, the free agents with a live
scenario who do not help that roster at their projection today (base horizon gain ≤ 0 — the start-now / cover lists
already carry the rest), valued the B3 way twice over the same horizon — at the projection and "if it holds" (the
scenario's projection for the weeks it covers) — with B3's drop rule (the droppable player whose loss costs the
lineup least over the horizon; ties to the fewest rest-of-season points; none on an open spot); ordered by the gain
if it holds, then the scenario's gain.

## Feature experiments (fx1.0, plan D1, Wave D, 2026-10-01; `league_lab.experiments`, `league-lab experiment`, `ops.feature_experiments`, `mart_feature_experiments`)

The gate for projection v3: a group of new inputs joins `FEATURES` only if it makes v2 better on seasons it
never saw, consistently, per position. Nothing edits `mart_player_week_features` until a group is kept.

**A group** is a table at `(gsis_id, season, week)` grain (one row per `int_player_week_universe` row, regular
season from 2016, columns prefixed by group: `gc_`, `wx_`, `ts_`, every column as-of the week, NULL where
unknown) plus the columns to try. It is registered in a module of `src/league_lab/feature_groups/` as
`GROUPS = {name: {"table": "schema.table", "columns": [...], "positions": [...] (default all), "in_season":
[...] (columns built from this season's games), "label": "plain words", "note": "..."}}`; one module per
family so parallel branches never edit the same lines. Validation (`check_spec`) refuses, with the reason: an
unknown or missing table, missing columns, a column that is already a v2 input or a key, a non-numeric /
non-boolean column, an unknown position, an `in_season` column that is not in `columns`, the name `baseline`.

**The run.** `league-lab experiment <group> [<group> ...] [--seasons 2023-2025] [--leagues id,id]`:
1. the no-peek check (below) on every named group's table — a failure refuses the group before any fit;
2. one frame (`projections.load_frame(..., extra_tables=...)`: the production frame with the groups' columns
   left-joined as floats, row order kept);
3. the **baseline**: `projections.walk_forward` (the loop `backtest-v2` runs, factored out unchanged) with
   `FEATURES`, every position, for each test season N trained on 2016..N-1, scored by `score_predictions`
   in every current league's scoring. Cached in `ops.feature_experiments` (`feature_group = 'baseline'`)
   under `model_version` + `test_seasons` + `data_key` (an md5 of the model version, harness version,
   `FEATURES`, `HGB`, the leagues' scoring and the training frame's row count, played count and points
   sum), so every group compares with the same numbers and a rebuilt mart refits it;
   `league-lab experiment baseline` refits it on demand;
4. the group: the same loop with `FEATURES + columns` on the group's positions;
5. per league × test season × position, the season means of the priced line's weekly scores (scorer
   `v2_points`, what the board ranks by): Spearman, top-N hit rate, MAE, coverage_80, interval width and the
   **interval score** = mean of the pinball losses at 0.1 and 0.9 (points; lower = a sharper range at the
   same honesty; it is 1/20 of the Winkler score of the 80% interval), each next to the baseline's and as
   Δ = group − baseline.

**The decision rule** (`experiments.decide`), per position, paired across test seasons (each season's Δ
averaged over the two leagues first: the season is the unit, the leagues share the component models):
* *helps*: mean ΔSpearman ≥ +0.005 **and** ΔSpearman > 0 in at least ⌈2n/3⌉ of the n test seasons (2 of 3),
  **or** mean ΔMAE ≤ −0.05 points with ΔMAE < 0 in at least ⌈2n/3⌉ seasons;
* *hurts*: the mirror image (mean ΔSpearman ≤ −0.005 and worse in ⌈2n/3⌉, or mean ΔMAE ≥ +0.05 and worse
  in ⌈2n/3⌉);
* position decision: **keep** = helps and not hurts; **mixed** = both (better order with a bigger miss, or
  the reverse); **drop** = otherwise — no consistent gain is a drop (inputs cost fit time and drift risk);
* group verdict: **keep** = helps at least one position and hurts none; **mixed** = helps one position and
  hurts another (the PO decides per position); **drop** = helps none.
The interval score and coverage are reported (Δ) but do not decide: v2's intervals are conformally widened,
so coverage stays near 80% whatever the inputs; a sharper range shows up as a lower interval score and width.

**The no-peek check** (`experiments.no_peek_check`), the harness's generic version of
`dbt/tests/assert_features_never_peek.sql`, run on the group's table before fitting. Refused:
1. *grain*: duplicate `(gsis_id, season, week)` keys;
2. *universe*: rows that are not player-weeks of `int_player_week_universe` (a join error);
3. *as-of marker* (the dbt test's first clause): any column named `*asof_week` must be < `week`;
4. *week 1* (its second clause): the group's `in_season` columns must be NULL in week 1;
5. *outcome probe* (for tables without an as-of marker, which is most of them): per position and column,
   on played player-weeks with a played week before and after in the same season, the correlation of the
   input with this week's points (reference scoring) against its correlations with the previous and the
   next played week's points. An input known before kickoff tracks this week barely more than its
   neighbours (on the 72 production inputs the largest excess is 0.047: the opponent's points allowed,
   QB); one built from the game itself jumps (the game's own targets, carries, yards: 0.11–0.52; the week's
   points: 0.52–0.66). Refused when |r_same| − max(|r_prev|, |r_next|) ≥ 0.10 on ≥ 500 rows.
Warned, recorded in `no_peek_warnings`, not refused:
6. *coverage*: universe player-weeks the table lacks;
7. *serve gap*: on the newest season, a column known on ≥ 50% of the played rows but on none of the rows of
   the first week nobody has played yet is only known after the game (observed weather): training sees
   something the live board cannot.
A planted leak (the week's own points as an input) fails check 5 at every position (r = 1.00 vs 0.34–0.48)
and triggers warning 7; a planted `*_asof_week = week` fails check 3; an `in_season` column filled in week 1
fails check 4 (`tests/test_experiments.py::test_no_peek_check_catches_planted_leaks`).

**Outputs.** `ops.feature_experiments`: one row per run × group × position × league × test season (`n_weeks`,
`n_player_weeks`, the six metrics, `baseline_*`, `delta_*`, `decision`, `group_verdict`, `runtime_s`,
`no_peek_warnings`, `data_key`). A rerun of a group replaces its rows for the same model version, test seasons
and leagues. `mart_feature_experiments` (view): per group × position from each group's latest run, the
league-averaged season deltas averaged over seasons, `seasons_better_spearman` / `seasons_better_mae`, the
decision and the verdict. Rankings → "The model" → "What we tried" shows it in plain words.

Runtime: the walk-forward refits every position for each test season (components, out-of-fold lines,
3 quantile models per league); with `OMP_NUM_THREADS=1` a group of 2023–2025 is measured in STATUS
§ "Wave D (Iteration 12)". Several groups in one call share the frame and the baseline.

### Wave E groups (plan E4, 2026-10-01; `feature_groups/rookie_prior.py`, `oline_quality.py`, `qb_x_offense.py`, `player_prior.py`)

Andrew's questions behind them: "are you treating everything equal? an elite QB going down on an elite offense vs a
bad QB on a bad offense; a really good lineman vs a replacement-level one" and "what else could make this better".
Four candidate groups against v3.0 (the baseline is the production model per position; a group adds its columns to
every position's inputs). Nothing in production reads them. Tables at the projection's grain, one row per
`int_player_week_universe` row (`assert_e4_feature_groups_cover_universe`); docs and tests in
`dbt/models/intermediate/features/int_e4_feature_groups.yml`; Python twins in the modules
(`tests/test_e4_feature_groups.py` pins them on fixtures and reproduces every 2025 row on its own path).

| Group (table) | Column | Definition |
|---|---|---|
| `rookie_prior` (`int_e4_player_week_rookie_prior`; static within a season, known before it) | `rk_draft_round`, `rk_draft_pick` | round 1–7 and overall pick (`raw.nfl_players`); NULL for an undrafted player |
| | `rk_draft_tier` | 3 = 1st round, 2 = day 2 (rounds 2–3), 1 = day 3 (rounds 4–7), 0 = undrafted; NULL = not in the players table |
| | `rk_undrafted` | 1 = in the players table without a draft round |
| | `rk_years_in`, `rk_is_rookie` | season − entry season (draft year; an undrafted player's rookie season), floored at 0; rookie = 0 |
| | `rk_age` | age on September 1 of the season, (Sep 1 − birth date) / 365.25, one decimal |
| `rookie_prior_early` (same table; a follow-up, see the verdicts) | `rk_early_*` | the same seven columns in weeks 1–4 only, NULL from week 5 on (the prior while his season has little history) |
| `oline_quality` (`int_e4_player_week_oline_quality`; helper `int_e4_ol_starter_week`; in-season: NULL exactly where D5's `pn_ol_starters_out` is — week 1, report not out) | `pn_olq_starters_out`, `pn_olq_snap_share_out` | copies of D5's `pn_ol_starters_out` / `pn_ol_snap_share_out` (the five starters = most offensive snaps over the team's last four played games; out = Out / Doubtful / reserve) |
| | `pn_olq_career_starts_out` | sum over the out starters of their games before the week (any team, 2016 on) with ≥ 50% of the offensive snaps |
| | `pn_olq_draft_capital_out` | sum of their draft score: 1st round 3, day 2 2, day 3 1, undrafted 0 |
| | `pn_olq_best_out` | the quality rank of the best starter out among the five by last season's snaps (1 = the line's most-used lineman last season … 5); 0 = nobody out |
| | `pn_olq_prev_season_share_out` | sum of their last-season snaps in season-equivalents: Σ per-game snap share over season S−1 / games per team that season (16 / 17); 0 = no snaps (a rookie) |
| `qb_x_offense` (`int_e4_player_week_qb_x_offense`; the harness joins one table per group, so the products are materialized) | `qbx_gap_x_implied` | `pn_qb_prev_ppg_diff` (D5: points per start of the projected starter − the usual QB's) × `implied_team_total` |
| | `qbx_gap_x_total` | the gap × `total_line` |
| | `qbx_gap_x_prev_ppg` | the gap × the team's points per game over its previous regular season (`dim_game` final scores — `fct_team_game` has no points; one code per franchise; NULL in 2016) |
| | `qbx_backup_x_implied` | `pn_qb_is_rookie_or_backup` (< 8 career starts) × `implied_team_total` |
| | `qbx_gap_x_prev_epa` | the gap × the team's EPA per play over its previous regular season (`fct_team_game`: (`passing_epa` + `rushing_epa`) / (attempts + sacks + carries); NULL in 2016) |
| | `qbx_gap_bucket` | the gap in four steps: 2 = big drop (≤ −6 points per start: a good starter replaced by a much worse one), 1 = some drop (−6, −2], 0 = like for like (−2, +2): the usual QB or a backup for a backup, −1 = upgrade (≥ +2); NULL = no gap known |
| `player_prior` (`ops.player_prior_oof`, built in Python: see below) | `pp_resid_ewm` | his running out-of-fold residual: exponentially weighted mean (half-life 8 games: weight 0.5^(k/8) for his k-th newest game, across seasons) of (actual − projected points, reference scoring) over his games with (season, week) < (S, W); NULL before his first scored game |
| | `pp_resid_games` | how many such games (0 = none) |

**player_prior — out of fold, as of the week.** The projection for a season-S game comes from the production model
trained only on seasons < S (`player_prior.component_walk_forward`: the component models of `fit_position` — same
training filter, inputs per position, hyper-parameters and frame order — for S = 2017 … 2026; the interval models are
not fitted, they do not move the point projection). Those projections are exactly the harness baseline's: scored
like the harness on 2023–2025 they reproduce its cached baseline's Spearman, MAE and hit rate to 0.00e+00 in all 24
league × season × position cells. The feature for (player, S, W) reads only residuals of his games before (S, W); in
the walk-forward for test season N a training row (season < N) uses residuals from models trained before its own
season, a test row residuals of season-N games before its week from the model trained on seasons < N (the fold's own
baseline). 2016 has no residuals (nothing earlier to train on). `pp_asof_week` (the week of the newest game used when
it is this season's) is < week on every row (the harness's check 3).

**The harness hook.** `player_prior`'s spec carries `"build": player_prior.build`: `experiments.get_group` calls it
before reading the table, and it refits only when `ops.player_prior_oof` is missing or its `data_key` (model version,
inputs per position, hyper-parameters, half-life, the leagues' scoring, the frame's rows / played / points) changed.
A build is 10 season-folds × 4 positions of component models: 395 CPU-s (672 s wall on the shared box). It also keeps
the per-row out-of-fold projections in `ops.player_prior_oof_pred` (99,272 rows, both leagues' scoring), which is
what a week subset of any group is scored against without refitting the baseline.

**Weeks 1–4.** The harness keeps season means only (`summarize_scores`; the cached baseline has no weekly rows), so a
week subset is scored from per-row point projections: the baseline's from `ops.player_prior_oof_pred`, the group's
from `component_walk_forward` with its columns (`scripts/e4/week_subsets.py`), each week scored exactly as
`score_predictions` does (played rows with every component known, weeks with ≥ 8 players), then averaged like the
harness. Spearman / MAE / hit rate only (they depend on the point projection alone); the interval scores need the
interval models.

**Verdicts** (harness 2023–2025, both leagues, each season's Δ averaged over the leagues; "better" = seasons of 3;
runtime with `OMP_NUM_THREADS=1` on the shared two-core box). Every group **drops** at every position:

| Group | QB ΔSpearman / ΔMAE | RB | WR | TE | Fit |
|---|---|---|---|---|---|
| `rookie_prior` (7) | −0.0091 (0/3) / +0.049 (0/3) | +0.0015 (2/3) / +0.003 (1/3) | +0.0013 (3/3) / −0.009 (2/3) | +0.0046 (3/3) / +0.010 (1/3) | 793 s |
| `rookie_prior_early` (7) | −0.0008 (1/3) / +0.015 (1/3) | +0.0011 (2/3) / −0.009 (2/3) | +0.0016 (3/3) / −0.013 (3/3) | +0.0019 (3/3) / +0.001 (1/3) | 602 s |
| `oline_quality` (6) | −0.0047 (0/3) / +0.035 (0/3) | −0.0004 (1/3) / −0.008 (3/3) | +0.0001 (2/3) / −0.015 (2/3) | −0.0018 (0/3) / −0.002 (1/3) | 652 s |
| `qb_x_offense` (6) | −0.0052 (1/3) / +0.032 (0/3) | −0.0004 (1/3) / −0.005 (1/3) | +0.0003 (2/3) / −0.013 (2/3) | −0.0031 (0/3) / +0.000 (2/3) | 529 s |
| `player_prior` (2) | −0.0019 (2/3) / +0.009 (1/3) | +0.0005 (2/3) / −0.000 (2/3) | +0.0017 (3/3) / −0.017 (2/3) | −0.0047 (1/3) / +0.011 (1/3) | 552 s (+ the table: 395 CPU-s once) |

No-peek: every group passes (no failure); the largest outcome-probe excess is 0.0075 (`pn_olq_best_out`, QB), then
0.0067 (`qbx_gap_x_implied`, RB); `pp_resid_ewm` / `pp_resid_games` stay below −0.0015 (they track the previous week as
much as this one); `pp_asof_week` < week on all 109,123 rows. `oline_quality` carries the same *serve gap* warning as
D5's `oline` / `personnel` (known on 52% of 2026's played rows, none of week 4's): the week-4 injury report is not in
the clone yet — the report is published before kickoff, so this is data timing, not a leak.

**Weeks 1–4** (`scripts/e4/week_subsets.py`, same scorer; the baseline from `ops.player_prior_oof_pred` reproduces the
harness's cached baseline to 0.00e+00 in all 24 cells, and the group's "all weeks" rows reproduce the harness's
group deltas). ΔSpearman (seasons better) / ΔMAE:

| Group, weeks 1–4 | QB | RB | WR | TE |
|---|---|---|---|---|
| `rookie_prior` | −0.0178 (1/3) / +0.049 | **+0.0067 (3/3)** / −0.003 | **+0.0054 (3/3)** / −0.020 (3/3) | +0.0038 (2/3) / +0.027 |
| `rookie_prior_early` | −0.0074 (1/3) / +0.019 | **+0.0079 (3/3)** / −0.003 | **+0.0078 (3/3)** / −0.006 (3/3) | +0.0047 (2/3) / +0.018 |
| `player_prior` | −0.0020 (2/3) / −0.046 | +0.0005 (2/3) / −0.009 | +0.0017 (3/3) / −0.015 | −0.0040 (1/3) / +0.010 |

Draft capital orders RBs and WRs better in weeks 1–4 (+0.005 to +0.008, every season, both variants) — over the
season that is +0.001–0.002, under the bar. It does not help rookies themselves: their weeks 1–4 MAE, pooled
(QB 78, RB 328, WR 500, TE 184 player-weeks), is unchanged or worse (`rookie_prior` QB 5.80 → 6.05, RB 4.41 → 4.42,
WR 4.29 → 4.27, TE 3.08 → 3.09; `_early` worse at every position) — v3's `pos_prev_ppg` and the Vegas line already
carry a rookie's expected role; draft capital mostly separates the second- and third-year players.

**player_prior as a correction, not an input** (`scripts/e4/player_prior_correction.py`). A player's past misses do
predict his next one — corr(`pp_resid_ewm`, this week's miss) = 0.12 QB, 0.11 RB, 0.07 WR, 0.09 TE on 2019–2025
rows with ≥ 8 earlier games — but as a tree input the signal is lost (the drop above). Applied linearly,
proj' = proj + k × `pp_resid_ewm`, k per position fitted on seasons < S only (k ≈ 0.46 QB, 0.34 RB, 0.23 WR, 0.25 TE),
point projection only: ΔMAE RB **−0.054 (3/3)**, WR −0.040 (3/3), TE −0.014 (3/3), QB +0.007 (2/3); ΔSpearman
+0.000 to +0.002. The control — the position's mean miss added as a constant — makes MAE worse (+0.03 to +0.12), so
the gain is the player, not a bias fix. Not a harness verdict (the harness tests inputs; the ranges were not refit):
a candidate for a v3.1 test, see STATUS § Wave E, E4.

**Andrew's two questions, from the out-of-fold projections** (v3.0 trained on seasons < S, 2019–2025, reference
scoring, miss = actual − projected, ± one standard error):
* *An elite QB lost on an elite offense vs a bad QB lost on a bad one.* RB / WR / TE teammates of a QB who is ≥ 6
  points per start worse than the usual one: −0.73 ± 0.28 on a top-third offense (last season's points), −0.43 ± 0.27
  middle, −0.29 ± 0.28 bottom third; with the usual QB −0.01 … +0.08 (28,000 rows). The model does lower them (it
  sees the teammates' own recent games, the Vegas total), but not quite enough, and more so on a good offense — about
  0.4–0.7 points a week on ~6% of player-weeks; at QB itself the misses do not depend on the drop. The explicit
  interactions (`qb_x_offense`) did not fix it in the walk-forward.
* *A Pro Bowl tackle vs a backup guard.* The model's misses do not depend on which lineman is out: QB +0.29 ± 0.31
  with one of the line's two most-used linemen out vs +0.36 ± 0.13 with nobody out; WR / TE −0.04 either way; RB
  −0.21 ± 0.17 vs +0.10 ± 0.07 (the only hint, 0.3 points). The proxy sees snaps, starts, draft slot and years —
  not PFF grades, pass-block win rates or contracts; a good lineman by those measures being out barely moves
  fantasy points, and the model is not systematically wrong about it.

## Team volume and style (team_style v1.0, plan D4, Wave D, 2026-10-01; feature group `team_style`)

Andrew asked about "team stats, defensively, time of possession, number of first downs". Projection v2 prices a
player's opportunity through his own shares and his team's Vegas implied total; it does not know how many plays
his offense runs, how fast, how often it throws, or what the opponent's defense forces. This group adds those,
as of the week, for the harness to judge (D1). Tables: `int_team_game_style` (team × game facts) →
`int_team_week_style` (team × week, as of) → `int_player_week_team_style` (the group's table at the projection's
grain). Python twins of the rules: `league_lab.feature_groups.team_style` (`tests/test_team_style.py`).

**Per game** (`int_team_game_style`, one row per offense × game, regular season and postseason, 2016+; additive
counts so any window pools sums over sums):

| Fact | Definition | Source |
|---|---|---|
| play | a dropback (pass attempt, sack, scramble) or a designed run; kneels, spikes, two-point tries and penalty-nullified snaps are not plays | `fct_play` flags |
| neutral | 1st or 2nd down, quarters 1–3, the offense's pre-play score within 7 points either way | `fct_play` |
| neutral pass rate | neutral dropbacks / neutral plays | `fct_play` |
| PROE (pass rate over expected) | (dropbacks − Σ xpass) / plays with xpass, every play. xpass = nflfastR's pre-snap probability of a dropback (down, distance, field position, clock, score, timeouts, win probability), one fixed model for every team, so the expectation is "an average team in this exact situation". League mean is −1 to −2.5% since 2017 (teams run more than the model's training years did): compare teams within a season | `fct_play.xpass` |
| pace (seconds per play) | game-clock seconds from a real snap (play, punt, field goal; not a nullified one) to the offense's next real snap on the same drive, from snaps in quarters 1–3 with the score within 7 (any down); lower = faster. Game clock, so an incompletion's stopped clock is not counted | `fct_play.game_seconds_remaining` |
| time of possession | the game clock from each play-by-play row to the next one in the same half, credited to that row's offense (a row without one — a timeout, stamped with the previous snap's time since 2022 — to the last offense before it); a kickoff return goes to the receiving team, a punt to the punting team, as the official stat does within a second or two | `fct_play` |
| drive | a run of rows with the same nflfastR `fixed_drive` and offense containing at least one play (kneel-only, spike-only and return-only possessions are not drives) | `fct_play` |
| drive points / scoring drive | the offense's score at the start of the next possession (or the final score, `dim_game`) minus its score at the drive's start: touchdowns, the try, field goals; a defensive or return score never counts for the offense. Scoring drive = drive points > 0 | `fct_play` pre-play scores |
| red-zone trip | a drive with a real snap at the opponent's 20 or closer | `fct_play` |
| first downs | passing + rushing first downs (penalty first downs excluded) | nflverse team stats (`fct_team_game`) |
| giveaways | interceptions thrown + fumbles lost | nflverse team stats |
| clock glitches | a row-to-row clock gap outside 0–75 s is a mislabelled quarter or a missing row in the source (`2020_01_LV_CAR` has Q2 clock times inside Q1): capped at 0 / 75 s for time of possession, left out of pace (0.2% of gaps; real snap-to-snap gaps are under a minute). After the cap 2,332 of 2,637 regulation games sum to 60:00 ± 15 s of possession, 138 differ by more than a minute | |

**Per week, as of** (`int_team_week_style`, team × season × regular-season week, byes and unplayed weeks
included). For the **offense** (`off_`) and the **defense** (`def_`: the same quantity over the offenses it
faced — plays faced, pace faced, pass rate faced, first downs allowed, sacks made per opponent dropback,
opponent giveaways = takeaways, points per drive allowed …), twelve metrics:

| Metric | Formula over the window's games |
|---|---|
| `plays_pg` | plays / games |
| `sec_per_play` | pace seconds / pace snaps |
| `neutral_pass_rate` | neutral dropbacks / neutral plays |
| `proe` | (dropbacks − Σ xpass) / plays with xpass |
| `first_downs_pg` | first downs / games with a team-stats row |
| `top_min_pg` | time of possession (minutes) / games |
| `red_zone_trips_pg` | red-zone trips / games |
| `points_per_drive` | drive points / drives |
| `scoring_drive_rate` | scoring drives / drives |
| `yards_per_play` | yards on plays (sacks negative) / plays |
| `sacks_per_dropback` | sacks / dropbacks (defense: sacks made per opponent dropback) |
| `giveaways_pg` | giveaways / games with a team-stats row (defense: takeaways) |

Windows: `_std` = the team's regular-season games of the season **before the week**; `_l4` = the last four of
those (fewer early on); `_prev` = the team's full previous regular season (the league's when the team has none).
Playoff games never count. **Shrinkage** (dbt macro `ts_shrink`, the 3-game weight `mart_defense_position_profile`
uses for an offense's last season): value = (n × window + 3 × prev) / (n + 3), n = the team's games this season
before the week, **for both windows** — the in-season weight grows with the season, not with the window: week 1
is last season; week 2 = ¼ this season; week 7 after 6 games = ⅔; week 10 after 9 games = ¾. No prior (2016, the
first season loaded): the window's own value (NULL in week 1); a window value with no denominator falls back to
the prior. `off_asof_week` / `def_asof_week` = the newest game week used (< week).

**Per player-week** (`int_player_week_team_style`, the group's table): one row per `int_player_week_universe` row;
`ts_off_<metric>_<std|l4>` = his offense this week (the universe's team), `ts_def_<metric>_<std|l4>` = this week's
opponent defense, `ts_off_games` / `ts_def_games` (n), `ts_off_asof_week` / `ts_def_asof_week` (the harness's
as-of marker), and two matchup inputs:
* `ts_pace_product` = `ts_off_plays_pg_std` × `ts_def_plays_pg_std` / the league's plays per game (mean of the 32
  teams' `off_plays_pg_std` that week): the expected play count of this matchup;
* `ts_pass_env` = `ts_off_neutral_pass_rate_std` × `ts_def_neutral_pass_rate_std` / the league's neutral pass rate
  that week: the matchup's expected neutral pass rate (log5-style; the plan's "offense × defense", divided by the
  league so it reads as a rate).
Team codes: one per franchise (`kd_team`: OAK → LV, SD → LAC, STL → LA), as play-by-play and the team stats use.

**League sanity, 2025 regular season** (pooled over every team-game): plays per game 60.3; neutral pass rate
53.2% (2023 54.2%, 2024 53.5%; the same filter on **all** downs is 58.5%: third downs are 80% passes); PROE −2.2%;
seconds per play 31.8; time of possession 30.2 minutes per team-game (overtime included; 30:00 by construction in
regulation); drives 10.1 per game; points per drive 2.17; scoring-drive share 40.8%; red-zone trips 3.26; first
downs 17.5; yards per play 5.43; sacks per dropback 6.5%; giveaways 1.16.

**What the market already knows.** On 4,766 team-games (2017–2025), the efficiency numbers track the Vegas
implied total closely (r = 0.60–0.67 for points per drive, yards per play, first downs, red-zone trips, scoring
drives, season to date) and add nothing to the drive points the team then scored once the implied total and the
game total are partialled out (partial r −0.01 to +0.02). Volume and pass rate are what the lines do not carry:
`ts_pace_product` r = 0.25 with the implied total, partial r = +0.115 with the plays the offense then ran
(seconds per play −0.118); `ts_off_proe_std` r = 0.26 with the implied total, partial r = +0.25 with the game's
dropback share (`ts_pass_env` +0.21, the opponent's PROE faced +0.09); the implied total itself correlates −0.03
with the dropback share. Script: `scratchpad/waveD/d4/market_corr.py`.

**Harness result** (D1's walk-forward, test seasons 2023–2025, both leagues; the table is in STATUS § "Wave D
(Iteration 12)" → D4): every group drops at RB, WR and TE (|ΔSpearman| ≤ 0.006, ΔMAE −0.004 to +0.032). The only
keep by the rule is `team_style_pass_rate` at QB (ΔSpearman +0.0096, better in 3 of 3; ΔMAE −0.014; interval score
−0.009), and it does not hold on 2021–2022 (−0.005 each): over five seasons +0.0037, better in 3 of 5. v2 already
sees each player's attempts / targets / carries per game, which carry his team's volume and pass rate; the team
numbers add little on top. Recommendation: drop for v3 (PO's decision).
## Game context (gc_, plan D2, Wave D, 2026-10-01; `int_player_week_game_context`, feature groups `game_context` / `rest` / `time` / `venue`)

A candidate for v3, evaluated by the harness above; not a v2 input. One row per `int_player_week_universe`
row (109,123: every rostered QB/RB/WR/TE × regular-season week his team plays, 2016–2026), every column from
the **published schedule** (`raw.nfl_schedules` → `stg_nflverse__games`), so it is known for future weeks
exactly as for past ones (`assert_game_context_known_before_kickoff`: every not-yet-played game has every
column whose schedule source is filled; the harness's outcome probe: largest excess 0.019, limit 0.10).

| Column | Definition | Known |
|---|---|---|
| `gc_weekday` | days from the week's Sunday — an **ordinal**, not one-hot (HGB splits it where it matters): Thu −3, Fri −2, Sat −1, Sun 0, Mon +1, Tue +2 (2020 reschedules), a Christmas Wednesday before the Sunday −4. From the game date and the date of the week's Sunday games | schedule |
| `gc_kickoff_hour_et` | `gametime` (nflverse: US Eastern) as hours, minutes as a fraction: 13.0, 16.42 (4:25), 20.33 (8:20), 9.5 (London) | schedule; a flexed game carries its flexed time (nflverse rewrites the schedule when the league flexes: 12+ days ahead, 6 for week 18); NULL gametime → NULL (never assumed 13:00; none in 2016–2026) |
| `gc_primetime` | kickoff ≥ 20:00 ET | as above |
| `gc_early_window` | kickoff 12:00–13:59 ET (the Sunday 1 pm games, Thanksgiving 12:30) | as above |
| `gc_rest_days` | days since the team's previous regular-season game this season, from the game dates; NULL in week 1 (and for 2017 MIA / TB in week 2, whose opener was postponed). nflverse's `home_rest` / `away_rest` agree on 101,768 of 102,476 week-2+ rows; the 675 that differ are late-season Saturday games (2019 week 16: BUF at NE on Saturday after a Sunday game is 6 days, nflverse says 7) and the 2021 COVID reschedules, where the dates are right. nflverse's week-1 value (7) is a placeholder | schedule |
| `gc_short_week` | rest ≤ 4 days | schedule |
| `gc_off_bye` | the team's previous game was ≥ 2 weeks earlier; NULL in week 1 | schedule |
| `gc_opp_rest_days`, `gc_rest_edge` | the opponent's rest; his team's rest − the opponent's | schedule |
| `gc_travel_tz` | time zones crossed from the team's home stadium to the venue, west → east positive (SEA at NYG +3, NYG at SEA −3, home 0, a Pacific team in Munich +9, the Rams in Melbourne −7: wrapped to the short way). A stadium → zone map in the model (every `stadium_id` since 2016; Arizona counted as Mountain; international venues at their in-season offset; an unknown stadium falls back to the home team's zone) | schedule |
| `gc_west_coast_early` | a Pacific-zone team (LA, LAC, LV/OAK, SD, SF, SEA) kicking off before 14:00 ET (the 1 pm body-clock game; London mornings included) | schedule |
| `gc_roof` | 1 = fixed dome, 0 = open air, **NULL = retractable**: whether the roof is open or closed is decided on game day (nflverse fills `open` / `closed` after the game and leaves future games empty), so training never sees the call either | stadium |
| `gc_surface_turf` | artificial turf (fieldturf, matrixturf, a_turf, sportturf, astroturf) vs grass; NULL when blank | stadium |
| `gc_div_game` | division game | schedule |
| `gc_neutral_site` | `location = 'Neutral'` (international and relocated games) | schedule |

Shares over the 109,123 rows: primetime 19.9%, 1 pm window 52.0%, short week 6.4%, off a bye 6.4%, west-coast
team at 1 pm 3.6%, fixed dome 18.5% (retractable NULL 15.4%), turf 43.3%, division game 36.5%, neutral site 1.9%.
Sub-groups for the harness: `time` = weekday, kickoff hour, primetime, 1 pm window, time zones crossed, west-coast
early (when the game is and the body clock); `rest` = the five rest columns; `venue` = roof, turf, division,
neutral site. Results (2026-10-01, harness fx1.0, test seasons 2023–2025, both leagues): **drop** for every group
and position: no mean ΔSpearman beyond ±0.004, no mean ΔMAE beyond ±0.02 points, interval score flat. The Vegas
lines v2 already uses price the game context. Table: STATUS § "Wave D (Iteration 12)" / D2; Rankings → "What we tried".

## Personnel (pn_, plan D5, Wave D round 2, 2026-10-01; `int_player_week_personnel`, feature groups `personnel` / `qb` / `oline` / `teammates` / `own_injury`)

Andrew: "certain injuries might make an impact … quarterback, that's a big one, but offensive line injuries". Round 1
found that game context, weather and team style add nothing beyond the betting lines; personnel is the family with a
mechanism the lines may not carry **at the player level**: a receiver's history was built with one quarterback and the
board prices him with another; a back runs behind a line missing two starters; the top target is out and the shares
move; a backup quarterback is projected from his own thin history. A candidate for v3, evaluated by the harness
(§ "Feature experiments"); not a v2 input. Tables: `int_pn_team_game` → `int_pn_player_game` (what each QB / RB / WR /
TE / lineman did in each played game) → `int_pn_player_week_status` (availability for week W) → `int_pn_window_player`
(the team's last four games before W, per player) → `int_player_week_personnel` (one row per `int_player_week_universe`
row). One code per franchise (`kd_team`). Python twins of the two hard-coded rules: `league_lab.feature_groups.personnel`.

**What "as of the week" means here.** History: only the team's / player's **played** regular-season games with
week < W. Availability: week W's **injury report** — nflverse `injuries`, one row per player-week: the team's final
game-status report of the week (Friday for a Sunday game, Wednesday or Thursday for a Thursday game); where nflverse
stamps `date_modified` (2016–2024) its median is 47–55 hours before kickoff, 24 of ≈ 52,000 rows were modified after
kickoff (13 of them 2020 reschedules); 2025–26 carry no stamp — plus the **weekly roster's reserve lists** (RES =
injured reserve / PUP / NFI, PUP, SUS, EXE, NON: placed before the roster deadline; 0 RES player-weeks 2017–2025 have
snaps in that week's game, 17 in 2016). The roster's ACT vs INA split is **never** read: INA is the game-day inactive
list (0 of 7,204 INA player-weeks 2022–25 played, 94% of ACT did), announced 90 minutes before kickoff. A team whose
week-W report has no row yet (an upcoming week) gets NULL report-based inputs: unpublished is unknown, not "nobody hurt".
The quarterback: the schedule's `home_qb_id` / `away_qb_id` (see the train / serve gap below).

| Column | Definition |
|---|---|
| `pn_qb_changed` | 1 = this week's projected starter (`proj_qb_id`) is not the QB his history was built with (`usual_qb_id`: the schedule's starting QB in the majority of his newest **four** played games, this season before the week or last season; ties → the more recent). NULL when either is unknown. A receiver traded in the offseason is "changed" until most of his last four games are with the new QB |
| `pn_qb_games_together` | games (2016 on, before the week) in which he and the projected starter both played ≥ 50% of the team's offensive snaps (a QB's own row: his games with ≥ 50%) |
| `pn_qb_prev_ppg_diff` | points per start (reference scoring) of the projected starter minus the usual QB's, each over his newest **17 starts of the last two seasons and this one** before the week (not "last season" alone: a backup's last start is often two seasons back; the brief left the choice). 0 for the same QB; NULL when either has no start in that span |
| `pn_qb_is_rookie_or_backup` | the projected starter has < 8 career starts before the week (counted from 2016: overstated in 2016–17, 61% / 20% of rows) |
| `pn_qb_starting` | QB rows: 1 = he is the projected starter, 0 = another QB is; NULL for RB / WR / TE |
| `pn_ol_starters_out` | of the team's five line starters — the five linemen with the most offensive snaps over the team's last four played games — how many are Out or Doubtful on week W's report or on a reserve list. NULL in week 1 and when the report is not out |
| `pn_ol_snap_share_out` | their combined snap share over those games (≈ 1 per full-time starter) |
| `pn_ol_games_since_change` | consecutive games through the team's last one that the same five linemen led it in snaps (1 = the five changed last game) |
| `pn_top_target_out` | 1 = the teammate (RB / WR / TE, **not him**) with the largest target share over the team's last four games is out this week (Out / Doubtful / reserve) or gone from the roster (released, traded — the C6 absence logic's "traded" / "gone"). For the top target himself it is about the second one |
| `pn_top_rusher_out` | the same for the largest carry share (QB included) |
| `pn_teammate_share_out` | the summed target share of the RB / WR / TE teammates out or gone this week (his own excluded) |
| `pn_absence_beneficiary` | 1 = an `absence_beneficiary` role alert (C6, `ops.player_role_alerts`) at his team's last game and the absent teammate is still out this week. NULL for team-seasons the alerts do not cover (the Raiders 2016–19 and the Chargers 2016: `int_player_game_role` joins `dim_game`'s OAK / SD to `fct_team_game`'s LV / LAC and loses them — a C6 defect for the PO) |
| `pn_games_missed_season` / `_prev` | team-games he missed injured (did not play and was Out / Doubtful / Questionable that week or on a reserve list — the C6 rule) this season before the week / last season (NULL with no team-game last season) |
| `pn_q_streak` | consecutive weeks (his team's game weeks) Questionable through this week's report; 0 when not Questionable |
| `pn_returning` | 1 = he missed his last two or more team-games injured (across seasons) and is not Out / Doubtful / reserve this week |
| `pn_report_status_ord` | 3 Out or reserve, 2 Doubtful, 1 Questionable, 0 not listed (v2 already has `questionable`) |
| `pn_practice_ord` | the report's practice participation: 2 did not participate, 1 limited, 0 full or not listed (added to the brief's list: a Questionable player who did not practise is a different case) |

In-season columns (NULL in week 1, the harness's check 4): the `oline` and `teammates` ones. `pn_asof_week` (the newest
game of this season any input read) is < week on every row (check 3).

**Evidence.** `dbt build --select int_pn_team_game+ int_pn_player_week_status+`: 5 models + 22 tests, PASS=27, 78 s on a quiet box (the feature table 57 s) (grain, ranges, as-of, week 1, QB flags agree,
`assert_personnel_is_asof`: universe row for row, the projected starter = the raw schedule's, the usual QB comes from a
game he played before the week, career starts re-counted on the raw schedule; `assert_personnel_ol_count_from_raw`: the
OL count re-derived on its own path from raw snap counts, injuries and weekly rosters for every team-week 2016–2026, 0
differences). Negative control: a window that includes the week's own game fails `pn_window_is_asof` on 113,684 rows and
changes the OL count on 631 of 5,018 team-weeks. The twins reproduce the table on every 2025 row (`tests/test_personnel.py`).
The harness's no-peek check passes all five groups (0 refusals; largest probe excess 0.040, `pn_top_rusher_out` at RB,
limit 0.10).

Hand checks. **QB change, 2025** (schedule `home_qb_id` / `away_qb_id`): CIN week 3 (Burrow hurt in week 2 → Browning),
NYG week 4 (Wilson benched → Dart), ARI week 6 (Murray hurt → Brissett): every Bengals / Giants / Cardinals RB / WR / TE
row has `pn_qb_changed` 0 the week before and 1 that week; the new starter's row has `pn_qb_starting` 1, the old one's 0;
`pn_qb_is_rookie_or_backup` 1 for Browning (7 career starts, all 2023) and Dart (0); the points-per-start gap −1.86
(Browning 20.05 over his 7 starts of 2023 vs Burrow 21.91 over his newest 17), −9.79 (Brissett vs Murray), NULL for Dart
(no start). One exception that is right: Noah Fant (from Seattle) is "changed" in CIN week 2 too — his last four games
were mostly with Geno Smith. **Offensive line**, MIN 2025 week 5 (reproduced from `raw.nfl_snap_counts`, `raw.nfl_injuries`,
`raw.nfl_rosters_weekly`; `scratchpad/waveD/d5/ol_handcheck.sql`): weeks 1–4, 239 team snaps; the five starters Fries
227 (0.9498), O'Neill 162 (0.6778, **Out** knee), Jackson 159 (0.6653, **Out** wrist), Skule 156 (0.6527), Jurgens 126
(0.5272, **Out** hamstring) → 3 out, share 1.8703 = the table (Kelly, on injured reserve, is 7th by snaps over the
window and not a starter by the rule). **Teammates**, LA 2025 week 7: Puka Nacua (target share 0.3103 over weeks 2–6)
Out → `pn_top_target_out` 1 and `pn_teammate_share_out` 0.3103 on every other Rams row, 0 on Nacua's own (his leading
teammate is Davante Adams, active).

Coverage (share of universe rows with a value; 2026 = the weeks published on 2026-09-26):

| Season | rows | qb (changed) | qb (ppg gap) | oline / teammates | oline, weeks 2+ | absence alert | own report | games missed last season |
|---|---|---|---|---|---|---|---|---|
| 2016 | 9,851 | 72.7% | 69.2% | 91.3% | 100.0% | 85.4% | 100.0% | — (no 2015) |
| 2017 | 9,681 | 88.0% | 85.8% | 94.0% | 99.6% | 91.6% | 99.8% | 80.7% |
| 2018 | 9,373 | 89.2% | 86.8% | 94.0% | 100.0% | 91.1% | 100.0% | 80.9% |
| 2019 | 9,608 | 87.5% | 85.1% | 93.8% | 100.0% | 90.8% | 100.0% | 80.7% |
| 2020 | 9,800 | 90.3% | 87.6% | 94.2% | 100.0% | 94.2% | 99.8% | 82.3% |
| 2021 | 10,538 | 91.8% | 89.1% | 94.4% | 100.0% | 94.4% | 100.0% | 85.8% |
| 2022 | 10,161 | 90.4% | 87.3% | 93.6% | 99.5% | 94.1% | 99.5% | 82.1% |
| 2023 | 10,034 | 91.6% | 89.3% | 94.0% | 99.8% | 94.2% | 99.8% | 81.1% |
| 2024 | 9,898 | 91.4% | 89.8% | 94.3% | 100.0% | 94.3% | 99.8% | 82.8% |
| 2025 | 10,268 | 91.7% | 89.2% | 94.4% | 100.0% | 94.4% | 100.0% | 82.6% |
| 2026 | 9,911 | 20.0% | 19.8% | 11.8% | 12.6% | 23.6% | 29.7% | 82.8% |

QB rows with `pn_qb_starting` known: 100% of 2016–2025. 2026: the projected starters are filled through week 4, the
reports through week 3 (week 4's comes out during the week).

**The train / serve gaps (measure them, do not assume them away).**
1. *The starting QB.* Training sees the QB who started; the live board sees nflverse's projected starter. Checked against
   today's nflverse file: the projections of 2026-09-26 for week 3's 30 unplayed team-games matched all 30 actual
   starters; for week 4, 2 of 32 projections changed during the week (CHI Bagent → Keenum, TB Mayfield → Jalon Daniels;
   the nightly picks such changes up until the freeze). A weaker source for comparison: ESPN's depth-chart QB1 at the last
   snapshot before kickoff (median 10.8 h) agreed with the starter in 495 of 544 2025 team-games and showed only 28 of
   the season's 55 starter changes. The archive keeps one copy of `games.parquet`; keeping a dated copy per nightly would
   measure the gap in-season.
2. *The injury report and the freeze.* Training sees the week's **final** report (Friday for a Sunday game); the decision
   record freezes a week's board at the week's **first** kickoff (B5, Thursday night), so a Sunday player's frozen
   projection was made before his final designation. v2's own `questionable` input has the same gap today. It matters
   for the report-based columns (`oline`, `teammates`, `own_injury`) and not for `qb` (the projected starter is filled
   a week ahead).

**Harness result** (fx1.0, test seasons 2023–2025, both leagues; mean over seasons of the league-averaged Δ, "n/3" =
seasons better; one session, 66 min wall, baseline from the cache): see STATUS § "Wave D (Iteration 12)" → D5 for the
full table. `qb` keeps QB (ΔSpearman +0.053, 3/3; ΔMAE −0.54 points, 3/3; interval score −0.084) and nothing else;
`teammates` keeps RB / WR / TE (+0.0064 / +0.0053 / +0.0054, all 3/3, MAE better 3/3) and hurts QB (−0.0069, 0/3:
mixed); `oline` and `own_injury` drop everywhere; `personnel` (all 20) keeps QB / RB / WR, drops TE (the extra columns
dilute the teammates signal). Where the QB gain comes from (2025, reference league, 677 played QB rows, MAE 6.04 →
5.39; `scratchpad/waveD/d5/qb_segments.py`): 74% from the 140 rows of QBs who played without being the projected
starter (relief and mop-up: v2 projected them 6.5 from their history, the actual mean was 2.1, with `qb` 3.3), 12% from
the 43 rows of a new starter (v2 9.0, actual 13.2, with `qb` 12.4), 14% from the 494 rows of the usual starter.

Five seasons (2021–2022 added with the harness's pieces, `scratchpad/waveD/d5/qb_wr_extend.py`; 2023 reproduces the
harness): `qb` at QB +0.046 / +0.018 / +0.072 / +0.022 / +0.065 (mean +0.0446, 5 of 5; MAE −0.51, 5 of 5); `teammates` at
WR +0.0032 / +0.0042 / +0.0023 / +0.0056 / +0.0082 (mean +0.0047, 5 of 5: consistent, 0.0003 under the bar); `personnel`
at WR +0.0059, 5 of 5. Recommendation (the PO's decision): v3 takes `qb` at QB and `teammates` at RB / WR / TE (per-position
inputs), drops `oline` and `own_injury`. **Shipped 2026-10-01 as v3.0** (§ "Projection v3"): the harness now refuses `personnel`, `qb` and
`teammates` (their columns are model inputs; kept for the record as `personnel.SHIPPED_GROUPS`); `oline` and `own_injury`
stay registered as candidates.
## Ranges and decisions (plan D6, Wave D round 2, 2026-10-01; `projections.fit_position` / `predict_position`, `league_lab.decisions`, `app/lib/cards.py`)

Andrew: "if an 80% confidence interval is like a 20-point spread, how useful is that?". The 80% range is
calibrated, so it cannot be narrowed by decree. Three things could change, and D6 tried all three: a
**sharper** range at the same honesty, a **50% range** to lead with, and the **decision quantity** itself.

### The two ranges

* **80% range, floor to ceiling** (`p10`, `p90`): unchanged from v2 (§ Projection v2: quantile regressors of
  the miss around the priced line on out-of-fold lines, split-conformal widened on the newest training season).
* **50% range, "most weeks"** (`p25`, `p75`, new columns on `ops.projections` and
  `mart_player_week_projections`): two more quantile regressors (0.25, 0.75) on the same rows and inputs as
  P10 / P90, fitted after them (each regressor has its own seed: P10 / P50 / P90 are bit-for-bit what they
  were), sorted, then widened by the split-conformal amount for 50%: the ceil((n + 1) × 0.5) / n quantile of
  `max(P25 − y, y − P75)` on the calibration season (`_conformal_widening`, the same function the 80% range
  uses). Production widenings (fit 2016–2025, calibrated on 2025, League of Scrubs, per projection tier
  low / middle / top — the tier rule below): 50% QB 0.53 / 0.80 / 0.91, RB −0.02 / 0.23 / 0.39, WR 0.00 / −0.17
  / 0.38, TE 0.02 / 0.03 / 0.30 points; 80% QB 0.79 / 1.81 / 1.28, RB −0.01 / 0.20 / 0.60, WR 0.00 / −0.04 /
  0.26, TE 0.00 / 0.04 / 0.32 (position-wide before the tier rule: 80% QB 1.06, RB 0.07; 50% QB 0.67, RB 0.03). Finally kept inside the 80% range around the
  median: `P10 ≤ P25 ≤ P50 ≤ P75 ≤ P90` (mart test `projection_50_range_inside_80_range`).
* **The tier rule (D6 follow-up, PO decision 2026-10-01).** Both widenings (80% and 50%) are computed **per
  position × league × projection tier**: the tiers are the terciles of the calibration season's priced line
  (out-of-fold) within the position (`TIER_QUANTILES = (1/3, 2/3)`; the cut points are kept on the model and a
  projected row takes its tier by its own `proj_points`); a tier with fewer than `TIER_MIN_ROWS = 200`
  calibration rows takes the position-wide widening (never needed so far: the smallest tier in the walk-forward
  has 206 rows, QB 2023; in production 213+). Why: position-wide, the board's starters held 76–77% (80%) and
  47–48% (50%) while the fringe held more; coverage at the nominal level is the contract, and per tier it holds
  on starters (78.8–80.5% / 48.1–51.0%) at no interval-score cost (−0.17% to +0.17%). Production widenings
  are logged per tier by `league-lab project`. NULL on rows written
  before D6 (2026 weeks 1–3 are frozen with P10 / P50 / P90 only; so is any week frozen before the first D6
  refit) and on K / DEF (kd1.0 has no 50% range); pages and the decision probability fall back to the 80%
  range there.
* **How wide** (walk-forward 2023–2025, both leagues, played player-weeks, the board's top 24 RB / WR and top
  12 QB / TE by projection each week): League of Scrubs — RB 17.9 → **9.5** points, WR 17.5 → **9.4**, TE 13.1 →
  7.5, QB 19.4 → 10.1 (80% → 50%); dynasty (full PPR, 6-point passing TDs) RB 20.4 → 10.7, WR 22.0 → 11.6, TE
  15.8 → 9.1, QB 27.4 → 14.1. **Coverage of the 50% range** (mean of 2023–2025 × both leagues, 4,042 QB,
  8,990 RB, 14,228 WR, 7,332 TE played player-weeks), with the tier rule: **RB 51.3%, WR 49.6%, TE 50.7%,
  QB 47.2%** (target 48–52%; position-wide before it: 51.3 / 49.7 / 50.7 / 46.7%). QB misses like its 80%
  range does (75.8%): see "Quarterbacks" below.

### Can the range be sharper? The experiment

Walk-forward 2023–2025 (each season N: components and out-of-fold lines fitted on 2016…N−1, the residual
models on 2016…N−2, calibrated on N−1), both leagues' scoring, played player-weeks, scored the harness's way
(per week with ≥ 8 players; season means; **interval score** = mean pinball loss at 0.1 and 0.9, lower =
sharper at the same honesty; the six league × season cells averaged per position). The component models and
priced lines were fitted once and shared by every variant, so the point projection and its Spearman are
identical across variants (QB 0.533, RB 0.683, WR 0.624, TE 0.583). The v2 variant reproduces the harness
baseline in `ops.feature_experiments` (key `cb461af0c56b4811`) to four decimals in every cell. Variants
(scripts and the full 18-variant table: `docs/STATUS.md` § D6):

| Variant | QB | RB | WR | TE |
|---|---|---|---|---|
| v2: interval score / coverage 80 / width 80 | 1.509 / 75.5% / 21.9 | 0.971 / 79.8% / 13.6 | 0.957 / 81.4% / 13.8 | 0.719 / 80.9% / 9.5 |
| (a) role inputs added to the quantile models (own points SD, dud rate and CV over the last 16 games, TD share of points, RB receiving share, QB rushing share; WR / TE aDOT and deep-target share) | −0.1% | −0.2% | −0.3% | −0.3% |
| (b) heteroscedastic: a scale model of the absolute miss × a fixed-shape residual distribution (normalised conformal) | +3.8% | +1.5% | +0.4% | +2.3% |
| (b) the same with the role inputs | +3.4% | +1.1% | +0.3% | +2.0% |
| (c) conformal per projection tier (terciles) | 0.0% | 0.0% | −0.1% | −0.2% |
| (c) conformal per role (deep / short WR-TE, receiving RB, rushing QB) | −0.1% | 0.0% | 0.0% | −0.1% |
| (c) each tail calibrated on its own (10% below, 10% above) | 0.0% | −0.1% | 0.0% | −0.2% |
| (a)+(c) role inputs, per tail, per tier | −0.1% | −0.5% | −0.7% | −0.5% |
| (d) two-part: separate models for regulars (snap share ≥ 50%) and the rest, per tail | −0.5% | +0.1% | +0.3% | +1.2% |
| regularised residual models (early stopping / leaf ≥ 200) | +0.7% / +0.4% | 0.0% / +0.2% | 0.0% / 0.0% | +0.3% / +0.5% |
| in-season recalibration (the season's played weeks join the calibration set) | −0.1% | 0.0% | 0.0% | 0.0% |
| control: **no inputs at all** (residual quantiles by projection bin) | +1.5% | +0.2% | −0.1% | 0.0% |

(Δ interval score vs v2; negative = sharper. Coverage stayed within 78.0–82.0% for every RB / WR / TE variant.)

**Verdict: nothing is kept.** No variant beats v2 by the 2% bar at any position; the best is −0.7% (WR).
The control explains why: residual quantiles that look only at the projection itself are within 0.2% of v2
at RB / WR / TE. Once the projection is known, the ~80 inputs do not tell a volatile player from a steady
one; the width is the week-to-week noise of fantasy points, not a modelling gap. A scale model is worse
(it chases noise). The 80% range is as sharp as this data allows.

Three findings that stand anyway:

* **Starters' ranges were slightly too narrow, the fringe's slightly too wide.** On the board's top 24 RB / WR
  and top 12 QB / TE the position-wide 80% range held 75.9–77.4% (50%: 46.8–47.9%); the average was right
  because players outside the top held more. Conformal per projection tier fixes it at no interval-score cost
  by making starters' ranges *wider* (top-24 WR 19.8 → 21.3 points at 80%). Not a sharpening (the 2% bar);
  **adopted as a calibration fix** (PO, 2026-10-01): the tier rule above, numbers below.
* **Quarterbacks** fall below the floor too often (15.4% instead of 10%; coverage 75.5% / 46.7%), in v2 and in
  every variant. The lower tail is partial games: in 2023, the 88 QB weeks with ≤ 25% of the snaps landed
  below P10 62.5% of the time, full games (507) 6.9%. The share of played QB weeks with ≤ 50% of the snaps
  rose from 12–13% (2016–17) to 18–20% (2020–25, 2022 aside at 15%), and none of the variants (per tail, per tier, in-season
  recalibration, regularised, two-part) closes the gap. It needs inputs that see the injury (plan D5).
* **P10 at 0** is the fringe: 17% of QB and RB, 34% of WR, 42% of TE played weeks have a floor of 0 (2023–2025,
  both leagues); by the snaps he actually played (2023, League of Scrubs): 80% of the WR weeks on ≤ 25% of the
  snaps, 3–7% of the weeks on ≥ 75% (healthy starters) at every position. The two-part split did not sharpen
  the starters' range (above).

**Per-tier calibration, before → after** (walk-forward 2023–2025, both leagues, the v2 residual models;
top-N = the board's top 24 RB / WR and top 12 QB / TE by projection each week among those who played, rest =
the others who played):

| Pos | Coverage 80: all / top-N / rest | Coverage 50: all / top-N / rest | Top-N width 80 / 50 (points) | Interval score 80 / 50 |
|---|---|---|---|---|
| QB | 75.5 → **75.8** / 77.4 → **78.8** / 74.6 → 74.3% | 46.7 → **47.2** / 47.6 → **48.1** / 46.2 → 46.9% | 23.4 → 24.1 / 12.1 → 12.2 | 1.5092 → 1.5094 (+0.01%) / 2.7785 → 2.7831 (+0.17%) |
| RB | 79.8 → **79.9** / 77.3 → **79.5** / 80.8 → 80.1% | 51.3 → **51.3** / 47.7 → **51.0** / 52.7 → 51.4% | 19.1 → 19.9 / 10.1 → 11.0 | 0.9709 → 0.9710 (+0.01%) / 1.7048 → 1.7055 (+0.04%) |
| WR | 81.4 → **81.1** / 75.9 → **79.7** / 82.7 → 81.4% | 49.7 → **49.6** / 46.8 → **49.0** / 50.4 → 49.8% | 19.8 → 21.3 / 10.5 → 11.1 | 0.9572 → 0.9558 (−0.15%) / 1.6752 → 1.6759 (+0.04%) |
| TE | 80.9 → **81.3** / 76.3 → **80.5** / 81.9 → 81.5% | 50.7 → **50.7** / 47.9 → **48.6** / 51.3 → 51.2% | 14.4 → 15.6 / 8.3 → 8.4 | 0.7186 → 0.7174 (−0.17%) / 1.2643 → 1.2648 (+0.04%) |

QB stays below both targets: partial games (above), not the tier.

### The decision probability (`league_lab.decisions`)

**P(A outscores B)** for a lineup call, from both players' calibrated quantiles in the league's scoring:

* each player is a **piecewise-linear quantile function** through P10 / P25 / P50 / P75 / P90 (three knots,
  P10 / P50 / P90, on a row without the 50% range): uniform density between knots; below P10 linear with the
  first segment's slope, never below 0; above P90 an exponential tail `P90 + s·ln(0.1 / (1 − u))` with
  `s = 0.1 ×` the last segment's slope, so the density is continuous and a 40-point week stays possible;
* the two are **independent unless they share a game**. Teammates and opponents use a Gaussian copula with
  the correlation measured on the walk-forward (normal scores of each played player-week's randomised PIT
  under its own distribution, pairs where both were projected ≥ 5 points, mean of the two leagues):
  teammates QB–WR **+0.22**, QB–TE +0.21, QB–RB +0.03, RB–RB **−0.08**, RB–WR −0.03, WR–WR +0.02, TE–WR +0.01,
  QB–QB **−0.41** (a starter and the backup who replaced him); opponents QB–QB +0.11, QB–WR +0.07, WR–WR +0.05,
  QB–TE +0.04, others within ±0.03; a pair with < 150 observations in a league (TE–TE teammates) uses the
  pooled value (teammates +0.05, opponents +0.03). From 540 pairs (QB–QB teammates) to 14,536 (RB–WR teammates), both leagues;
* **Monte Carlo**: 40,000 paired draws, fixed seed (the same pair always gets the same answer), a tie counts
  half (two floors of 0). Checked against the closed form for two normals (ρ = 0, 0.35, −0.3) within
  0.01, and the piecewise-linear version of those normals within 0.02 (`tests/test_decisions.py`).

**Calibration on 2024–2025** (walk-forward projections for the weeks, both leagues' Sleeper rosters of those
seasons; for every roster-week the B1 solver on QB–TE values (K / DEF / IDP slots dropped), every filled
slot's named alternative = the bench player the re-solve brings in, the probability before the week, the
outcome after): 5,374 pairs, **4,895 where both played** (the ranges are "if he plays"; 479 pairs had a
player who did not play). With the ranges as shipped (the tier rule): Brier **0.2208** vs 0.3672 for "the
higher projection wins = 100%" and 0.2491 for a coin flip; mean predicted 64.1%, observed 63.2% (2024: 63.5 /
63.7, Brier 0.2192; 2025: 64.6 / 62.7, 0.2225). Deciles (equal counts):

| Predicted | 49.7% | 53.3% | 55.8% | 58.3% | 61.1% | 64.0% | 67.1% | 70.9% | 75.8% | 84.8% |
|---|---|---|---|---|---|---|---|---|---|---|
| **Observed** | 49.2% | 52.8% | 52.9% | 58.0% | 61.1% | 60.4% | 64.8% | 75.2% | 75.7% | 82.1% |

By word: "a coin flip" (50–55%) 1,036 pairs, predicted 51.9%, observed 51.5%; "a lean" (55–65%) 1,821, 59.6% /
57.7%; "clear" (65%+) 2,038, 74.3% / 74.0%. The cards' three closest calls per roster-week (2,005 pairs):
Brier 0.2458 vs a coin flip's 0.2486 — the closest calls really are close to coin flips, and the percentage
says so (mean 56.2%, observed 54.1%). Slightly overconfident on average (0.9 points; 1.5 with the
position-wide ranges, Brier 0.2210); a shrink toward 50% fitted on one season did not help the other, so none
is applied. The same-game correlation is right in principle and immaterial here: 242 of the 4,895 pairs share
a game (Brier 0.2028 with it, 0.2025 without).

**On the cards** (`app/lib/cards.py`): the headline is "**Tucker outscores Monangai 54% of the time — a coin
flip.**" (whole percent, 1–99; 50–55% a coin flip, 55–65% a lean, 65%+ clear, read on either side of 50%),
the margin the lineup is solved on is the second line ("10.00 vs 9.85 projected: 0.15 apart."), then "Most
weeks: Tucker 6–14, Monangai 5–13." and "A bad week to a good week: 3–19 and 2–20." (whole points). Only for
two QB–TE projections; a kicker, a defense or a points-per-game value keeps the margin's words. When the
starter is below 50% the card says so and says both numbers: the range (how often) and the projection (how
many points on average) come from different models and can disagree on a close call. Week 4, League of Scrubs
roster 2: Croskey-Merritt projects 9.13 to Tuten's 9.07, but Tuten's range sits higher (most weeks 4–13 vs
4–12), so Croskey-Merritt outscores him 47% of the time. The Rankings board's range column is
the 50% range ("Most weeks"), the floor and ceiling in the full table; a week without it shows the 80% range
under its old name.

### Win probability — the week (wp1.0, IH-3, Wave I-H, 2026-10-04; `decisions.lineup_win_probability`, `myweek.win`, `/api/league/week-odds`)

The decision-quality review's item 5 ("the game objective"): how often **my starters outscore the opponent's** this
week, shown as information. It never picks a player: the lineup is still solved on expected points (§ Lineup value),
and "underdog" is never turned into an instruction to chase ceilings. My Week: one line under the opponent line —
"**This week is a coin flip: 53%, 120 to 117 expected.**" (League of Scrubs roster 6 vs MacZaddy, week 4); a double
header gets one line per game ("Big Mac Attack: You're a clear underdog this week: 34%, 96 to 115 expected." /
"Klaby Crew: … 37%, 96 to 111 expected."). The League screen: both teams' chance per game of the week
(`/api/league/week-odds`, asked after the screen shows).

* **The lineups**: our lineup for me (the one My Week proposes, its total = `lineup_value`) against the opponent's
  best lineup (the total the opponent line shows), both through the availability overlay — the same two numbers the
  opponent line prints. Empty slots score nothing; a starter with no range (a points-per-game value, no projection)
  counts as a point at his value; when ranges carry under half of a side's expected points there is no number ("no
  range for this league yet").
* **Each starter** is D6's piecewise-linear quantile function through his P10 … P90 in the league's scoring (three knots
  on rows without the 50% range; a K / DEF row with P10 / P90 only takes its projection as the median), **moved so its
  mean is his projection** (shape kept, floored at 0). Why: the stored ranges are fitted apart from the point
  projection, so their means drift (as stored, a lineup's range means sum to 3.5 points above its projected total on
  the 2024–2025 walk-forward; ± several points on 2026 week 4 either way); centred, the probability agrees with the
  expected totals printed next to it. Calibration is the same either way (2024–2025, raw: Brier 0.2430 centred vs
  0.2432 as stored).
* **One Gaussian copula over both lineups**: every pair that shares an NFL game gets D6's `pair_rho` — on either side
  (my WR and *their* QB who throws to him move together, which narrows the difference); pairs in different games are
  independent; a kicker, a defense or a team unit is independent of everyone (not measured). A correlation matrix that
  is not jointly consistent is repaired (eigenvalues floored, diagonal rescaled). 20,000 joint draws (whole percent: ±0.4 at 50%), fixed seed, a
  tie counts half; the same player on both sides is one draw.
* **Played games**: a starter's game is in once the nightly has scored it (his team has rows in
  `fct_player_game_league` for the week): his points are then the league's own — `league_player_week.points_observed`
  (Sleeper's number) on the house path, Sleeper's matchups `players_points` on demand; a starter missing from them
  scored 0. A game in progress still counts as his whole range. The line says so: "… 2 of your 9 have played, 3 of
  theirs." An MFL league's live scores are not read yet: once any starter's game is in, the line steps aside ("the week
  has started and this league's live scores are not read yet").
* **What is ignored** (the assumption on the line, `WEEK_ASSUMPTIONS`): "assuming the players' weeks are independent
  except teammates and opponents". Also: a starter who does not play at all (the ranges are "if he plays"; the
  morning's statuses already sit the ruled-out), a game in progress (its full range), the opponent setting a lineup
  other than his best.
* **The calibration shrink** (`WEEK_SHRINK = 0.60`): `p = sigmoid(0.60 × logit(p_raw))`. The raw Monte Carlo number is
  overconfident (2024–2025: the favourite predicted 62.7%, won 57.5%; "clear" 73% vs 63%) — the "if he plays" ranges
  and the cross-game dependence it ignores. Fitted on one season, the shrink improves the other: Brier 2025 0.2436 →
  **0.2403** with 2024's factor 0.60; 2024 0.2424 → **0.2387** with 2025's 0.585; 2026 weeks 1–2 0.2451 → 0.2410 with
  the pooled 0.593 (used rounded, 0.60). Whole percent 1–99 on the page (`percent`); a finished week is 0 or 1.
* **Words** (`week_words`, D6's scale read from my side): 50–55% either way **a coin flip**, 55–65% **a slight
  favorite / underdog**, 65%+ **a clear favorite / underdog**.

**Calibration** (`scratchpad/waveIH/ih3/calib.py`): the house leagues' real regular-season matchups, the starters each
manager actually started (`league_player_week`), every QB–TE starter's walk-forward range (the production fit on the
seasons before — `calibration.oof_rows(ranges=True)` — priced in the league's 2026 scoring), K / DEF one distribution
per league-season (that season's started K / DEF points; 2026: 2025's), the outcome `fct_league_matchup.result`; each
matchup once, read from the favourite's side; 0 starters without a range. As shipped (centred, shrink 0.60):

| | Matchups | Brier | Favourite predicted | Favourite won | "The higher projection wins" |
|---|---|---|---|---|---|
| 2024–2025 | 308 | **0.2395** (coin flip 0.25) | 58.0% | 57.5% | 57.1% |
| 2024 | 154 | 0.2387 | 58.4% | 57.8% | |
| 2025 | 154 | 0.2403 | 57.6% | 57.1% | |
| 2026 weeks 1–2 (frozen P10 / P50 / P90 rows) | 22 | 0.2410 | 58.6% | 63.6% | 63.6% |

2024–2025 by fifth of the prediction (equal counts): predicted 51.2 / 53.8 / 56.5 / 60.7 / 68.1%, won 50.0 / 56.5 /
53.2 / 55.7 / 72.1%. By word: "a coin flip" 123 matchups, 52.5% predicted / 53.7% won; "slight" 141, 59.2% / 54.6%;
"clear" 44, 69.7% / 77.3%. The honest reading: a fantasy week is close to a coin flip — the number beats "50%" by a
little (Brier 0.239 vs 0.25) and is calibrated on average within a point; by band the "slight" weeks run about 5
points hot and the "clear" ones about 8 points cold (44 matchups: noise of ±6), so the words are the safer read than
the exact percent. It is not a forecast to bet on. 2026 has two graded
weeks (22 matchups): too few to say more, and nothing in them is badly off, so the line shows the percentage (the
"early: N weeks graded" fallback, `myweek.WIN_EARLY`, stays off).

**My Week's one summary (IX-4, Wave I-X, 2026-10-11; `myweek.matchup_summary`).** Before either side's first kickoff
the summary prints each side's best lineup by our projections (`lineup_value`, `opponent.lineup_value`: the same sums
`lineup_win_probability` calls `mine` / `theirs` before any game is in) and the chance; once a starter of either side
has kicked off (`kickoff_at` ≤ the request's clock, counted per side as `n_started` / `opp_n_started` on `win`) it prints
`win.mine` / `win.theirs` (points in plus projections still to play) with how many have played; when every starter of
both sides has played, the score. The league line keeps the rank only. The recommended lineup's total (the table's last
row) is the sum of the recommended starters' projections: the best lineup's total unless a close call's injury tiebreak
put a bench player in a slot.

### Odds grades (og1.0, IL-3, Wave I-L, 2026-10-05; `league_lab.odds_grade`, `league-lab grade-odds`, `analytics.odds_grades`, `/api/status` `odds_grades`)

IH-3 calibrated the week's win probability once, by hand. This grades it **every night on the decision record** — the
lineups the app proposed, frozen before each week's first kickoff (`ops.lineup_record`, `kickoff`, or rebuilt once from
the frozen projections, `reconstructed`) — together with the ranges those lineups were built from.

**What is graded.** Per record roster-week of a Sleeper league with a **scored** week (`league_player_week.is_scored_week`;
an unscored week has no row, never a zero; MFL leagues are not read — their outcomes are MFL's):

* the **win probability** My Week showed: `decisions.lineup_win_probability` of the roster's record lineup against its
  opponent's record lineup (the opponent's best lineup, IH-3's choice), each starter's range from the frozen board
  (`ops.projections` of that league-week: P10 / P50 / P90, plus P25 / P75 where the row carries them — from 2026 week 4)
  centred on his record value, calibrated (`shrink_week`); a starter with no range row (a DEF on the house path, a K
  before week 4) counts at his record value; same-game pairs correlated (`pair_rho`) from his NFL team and opponent that
  week. Against the **matchup's real result** (`fct_league_matchup.result`: the lineups the managers submitted — the
  result a manager reads);
* each record **starter's range and median** against his points that week in the league (`validation._points_lookup`:
  Sleeper's count; no stat row = 0, Sleeper's rule — so an inactive starter is a miss: the ranges are "if he plays").

**Metrics** (one row per league × season × week × metric, `scope = 'week'`; season to date per league and pooled as
`league_id = 'all'`, `scope = 'to_date'`, `week` = the last week graded; `n` = what it was measured on):

| metric | definition | n |
|---|---|---|
| `brier` | mean (p − outcome)², outcome W 1 / T ½ / L 0; each matchup once (the score is the same from either side); a coin flip scores 0.25 | matchups |
| `log_loss` | mean −[y ln p + (1 − y) ln(1 − p)], p clipped to [1e-6, 1 − 1e-6]; a coin flip scores ln 2 = 0.693 | matchups |
| `favourite_won` | the share of matchups the side over 50% won (a tie ½; exactly 50% has no favourite); `detail.predicted` = the favourite's mean p | matchups with a favourite |
| `calibration` (to date only) | ten **fixed-width** deciles of the predicted p (0–10%, …, 90–100%), every matchup **from both sides** (p and 1 − p), so the table is symmetric; `detail.deciles` = [{decile, lo, hi, n, predicted, observed}]; `value` = the count-weighted mean \|predicted − observed\| | 2 × matchups |
| `coverage_80` | the share of starters whose points fell inside P10–P90 | starters with a range and points |
| `coverage_50` | inside P25–P75, **only the rows that carry P25 / P75** (the five-knot ranges, 2026 week 4 on) | those rows |
| `mae_median_<POS>` | mean \|P50 − points\| (a starter without a range: his record value) | starters at the position |
| `mae_projection_<POS>` | mean \|record value − points\| (the projection: the mean) | starters at the position |

`graded_at` is the run's real time (a writer's stamp). The nightly re-grades the whole season each run (the rows of the
season are replaced). `/api/status` → `odds_grades`: `{season, through_week, brier, coverage_50, coverage_80,
graded_at}` from the newest pooled to-date rows; `None` when there is no row.

**First grade** (the clone of the main database, 2026-10-05; weeks 1–2 scored, week 3 not yet; both weeks
`reconstructed` from the refit board with three knots, so no 50% range yet):

| | matchups | Brier | log loss | favourite won (predicted) | P10–P90 coverage (starters) |
|---|---|---|---|---|---|
| Forever Unclean Dynasty, weeks 1–2 | 12 | 0.202 | 0.593 | 75.0% (57.6%) | 69.3% (192) |
| League of Scrubs, weeks 1–2 | 10 | 0.354 | 0.921 | 40.0% (62.2%) | 70.0% (160) |
| both | 22 | **0.271** | 0.742 | 59.1% (59.7%) | **69.6%** (352) |

Calibration to date (both sides, 44): 20–30% predicted 25.3% → won 66.7% (3); 30–40% 36.5% → 60.0% (5); 40–50% 44.9% →
28.6% (14); 50–60% 55.1% → 71.4% (14); 60–70% 63.5% → 40.0% (5); 70–80% 74.7% → 33.3% (3); mean |predicted − observed|
0.214. Read with the counts: 22 matchups is noise (the Brier's standard error is ±0.029), and the 80% range's 70%
includes the 13 of 392 starters who did not play (0 points). The K / DEF values of weeks 1–3 are not projections (the record's
`value_source`: a kicker's `season_ppg`, a defense's `observed_ppg` — points it had already scored), so their MAE is
not a forecast's grade; from week 4 they are `proj_points`. IH-3's 0.2410 on the same weeks graded the lineups the managers started;
this grades the lineups the app proposed. The real re-grade is the nightly's from week 4 on (the frozen kickoff record
with the five-knot ranges).

## Power rankings and the season outlook (ol1.0, IN-6, Wave I-N, 2026-10-06; `api/league_lab_api/outlook.py`, `GET /api/league/outlook`)

Andrew (2026-10-06): "Under the League, though, it would be cool to maybe have, like, some power rankings, or, like,
rest of season projections kind of thing." The League screen's first two blocks. Both stand on pieces the app already
computes and grades; the season outlook itself is **not graded** — it is a simulation on graded weekly pieces, and the
screen says so ("Context, not a graded forecast").

### Power ranking

* **The metric (one, stated):** a team's **best lineup's expected points per week over the rest of the season** —
  the trade engine's rest-of-season board (`decisions.window_board(ctx, "ros")`: today's rosters; this week through the
  availability overlay and each roster's context; a player in the IR slot, on the taxi squad, on NFL injured reserve
  or with no NFL team stays out every week after; every later week his rest-of-season projection in the league's
  scoring, a bye a zero), each week's best legal lineup re-solved (`RosterBoard.lineup_value`), averaged over the weeks
  from this week to the league's final (`mart_player_ros_projection.last_week`: League of Scrubs weeks 5–16, the
  dynasty 5–17 on this sandbox). Playoff weeks are in it: it is "how good is this roster from here", not a record.
  Rank 1 = the most points per week; ties by roster id.
* **Beside it, not in it:** the record and the standing (wins, a tie half, then points for), points for and its rank,
  points against and its rank, **the gap in words** when the standing and the points-for rank are 3 places or more
  apart (a quarter of the league in a league over 12): "3–0 on the 7th-most points: a soft schedule so far" (standing
  better than the points) / "1–2 on the most points: a hard schedule so far"; **schedule left** = the opponents still to
  play in the regular season (the provider's pairings), their power number averaged per game; rank 1 = the hardest.
* **No movement arrows.** Last week's ranking needs last week's rest-of-season board; the nightly overwrites the weeks
  ahead (`ops.projections` keeps one row per player-week, refit; `ops.lineup_record` freezes only each week's own
  lineup at kickoff). Nothing stored rebuilds last week's ranking honestly, so the answer carries `movement: null` and
  the screen says why.

### Projected record, playoff odds, top seed, bye (the season outlook)

Up to `SEASONS` = 10,000 simulated seasons (fewer in a big league: § Bounds below) of the **remaining regular-season schedule** (the weeks after the last week in
the standings, to `playoff_week_start` − 1), fixed seed (the same answer on a reload).

* **The first week left** (normally this week): the week's odds' own pieces (§ Win probability — the week): every
  starter of every roster (`availability` contexts, `myweek.win_starters`; a game already in at the league's points)
  through his P10 … P90, centred on his projection, **one Gaussian copula over the whole league** (`pair_rho` for every
  pair `relationship` names — teammates, or one's team the other's opponent; K / DEF / team units independent). Each
  game is decided with the week's odds' calibration: `p_raw` = the share of draws side a outscores side b, `p =
  shrink_week(p_raw)` (the logit shrink 0.60), and a wins the draws whose margin is above the margin's (1 − p) quantile
  (so the game's simulated chance is the week's odds' number and a bigger margin still wins first). **Check**: on both
  house leagues' week 5 (the sandbox's clock set to week 5), every game's simulated chance against
  `/api/league/week-odds`: worst difference **0.45 points** (League of Scrubs, 5 games) and **0.62 points** (the
  dynasty, 6 games); the test `test_the_first_week_reproduces_the_weeks_odds_within_a_point` holds a hand-built league
  to 1 point against `lineup_win_probability`.
* **Every later week:** each team's best lineup that week on the power ranking's board (`mean`), spread like its own
  lineup: `cv` = the first week's pre-game standard deviation of its lineup total (every starter's range, played or
  not) ÷ its expected total (the league's median when a team has none), `sd = cv × mean ÷ 0.60` (the calibration's
  widening: for a near-normal margin `sigmoid(0.6 · logit Φ(z))` ≈ `Φ(0.6 z)`), plus a **drift**: a random walk per
  team and season, step `DRIFT` = 3% of its weekly level per week ahead (h weeks out: 3% × √h) — **an assumption, not
  fitted** (injuries, trades, role changes the projections cannot see: "the further out the week, the wider its
  range"). The replay below cannot tell 0%, 3% or 6% apart (Brier 0.135 / 0.136 / 0.137). Opposing lineups of later
  weeks are independent. Points are floored at 0.
* **The season:** wins (a tie half) and points for add up; the order is **wins, then points for** (the tie-break
  stated on the screen). **Projected record** = the mean final wins with the season's other games as losses ("8.5–5.5"),
  and the middle 80% of the win totals ("6 to 11 wins"). **Playoff odds** = the share of seasons inside the league's
  playoff spots; **top seed** = finishing first; **bye** = finishing in the bracket's byes (2^⌈log₂ spots⌉ − spots top
  seeds: 6 spots → 2, 4 → 0) — shown only in a league with byes. **No title odds**: the bracket is not simulated.
* **Clinched / out** are proven on wins alone, never read off the simulation (`clinch_flags`): clinched when fewer than
  `spots` other teams can still reach the team's wins (a tie could go either way on points), out when at least `spots`
  teams already have more wins than it can reach. Only then does the page print "In" / "Out"; otherwise a chance is
  "<1%" / ">99%" at the ends, never 0% or 100%.
* **Self-consistency** (tests): the playoff odds add up to the playoff spots and the top-seed odds to 1 (by
  construction, checked); a clinched team reads 100% and an eliminated one 0% in the simulation itself; two identical
  teams get equal odds within Monte Carlo error; a team certain to win wins every game.

**Who gets an outlook** (the provider must give the regular season's length, the remaining pairings and, for the
playoff columns, the playoff spots):

| Provider | Power rankings | Projected record | Playoff odds / top seed / bye |
|---|---|---|---|
| Sleeper (house and on demand) | yes | yes, from `/league/<id>/matchups/<week>` of every week left | yes (`playoff_teams`, `playoff_week_start`); a league with **divisions** gets none ("division winners' places are not simulated") |
| MyFantasyLeague | yes | yes (the schedule export, `lastRegularSeasonWeek`) | **no**: MFL's export has no playoff team count (the adapter guesses 2^rounds) — the screen says so |
| ESPN (public) | through the same seam (`playoffTeamCount`, the schedule from its matchups) — **unverified**, no fixture covers it | | |
| Yahoo | data access pending (`LEAGUE_LAB_YAHOO_ACCESS: pending`) | | |

A league with no outlook still gets the power rankings and one line saying why: the regular season is over; a week's
results are not final in the standings while it is also no longer this week ("week 3's results are not final yet: the
outlook returns once the league has scored it" — the on-demand fixture league); a week of the schedule missing; no
range for the league (the week's odds' rule: under half a side's points carried by ranges).

**The replay check** (2026-10-06, the sandbox's database; the script is not kept — the method is): the house leagues'
2024 and 2025 seasons (4 league-seasons, 44 teams), replayed from week 5, 8 and 11 with what was known then: the
standings before the week (`fct_league_matchup`), each roster at that week (`league_player_week`), each player's
walk-forward projection for that week (`ops.calibration_oof`: the production fit on the seasons before, priced in the
chain's 2026 scoring) held as his level for every week left — **the rest-of-season board of the time is not stored, so
later weeks are that projection, 0 on his bye** — K / DEF at their points per game before the week, the actual
remaining pairings; no per-player ranges for those seasons (their `cv` is the chain's 2026 week-5 median: 0.175 Scrubs,
0.204 dynasty) and no injuries. Outcome: the final standing inside the playoff spots (`mart_league_standings`).

| Replayed from | Teams | Brier (ours) | Today's standings order, top N = in (1 / 0) | Flat (spots ÷ teams) |
|---|---|---|---|---|
| week 5 | 44 | **0.179** | 0.273 | 0.245 |
| week 8 | 44 | 0.139 | 0.273 | 0.245 |
| week 11 | 44 | 0.089 | 0.136 | 0.245 |
| all (not independent) | 132 | 0.136 | 0.227 | 0.245 |

By bucket of the predicted playoff odds (all 132): 0–10% predicted 3% → 0 of 22 made it; 10–30% 21% → 19% (26);
30–50% 39% → 22% (23); 50–70% 62% → 80% (30); 70–90% 79% → 76% (21); 90–100% 96% → 100% (10). From week 5 alone (44):
0–10% 4% → 0/4; 10–30% 22% → 30% (10); 30–50% 41% → 18% (11); 50–70% 61% → 82% (11); 70–90% 78% → 71% (7); 90–100%
96% → 1/1. The honest reading: it beats both simple baselines at every start week, and the 30–70% teams went the
"obvious" way more often than predicted (outcomes more separated than the odds: the middle is somewhat under-confident)
— with 23–30 teams a bucket (±9 points of noise) and only four league-seasons, not a calibration to tune on. The
production outlook is sharper than the replay's (the real rest-of-season board, ranges per player, injuries), so this
grades the method, not the live numbers.

**Bounds (the fix round after the I-N review, M2 / L1).** One outlook runs on a public one-process server, so:
* **Seasons by size**: `seasons_for` = 10,000, fewer when teams × max(weeks left, starters per team) passes
  `WORK_BUDGET` (1.6 million): a 12-team league gets 10,000, 32 teams × 10 starters × 11 weeks 4,500, 32 × 24 × 17
  2,000, never under 1,000. The answer's `outlook.seasons` and the screen's line say the number run.
* **Chunks, tallies**: the first week is drawn ~64,000 numbers at a time (each chunk's starters' points summed into the
  team totals, then dropped); the season ~250,000 at a time, played out and counted (a histogram of final wins in
  halves, the distribution of final places, summed points for) — memory is flat in the season count (apart from the
  first week's team totals, seasons × teams numbers: 2.5 MB at most). The copula is rooted per NFL game (the matrix is
  block-diagonal: a pair `relationship` cannot name is 0), and the quantile step runs for every range with the same
  knots at once (`ppf_group` = `Predictive.ppf`, column for column).
* **Checks before a draw**: teams ≤ 32, weeks left ≤ 18, starters per team ≤ 30 (beyond: the power rankings answer
  and the outlook says why), then the schedule, the rosters and the week's odds' range rule — only then the simulation.
* **One simulation at a time** in the process (a lock; a second waits up to 5 s, then 429 `busy`: "Another league's
  season is being simulated right now. Try again in a few seconds." — nothing cached; the screen asks again 3 s later,
  up to 3 times), on top of the `heavy` bucket and the CPU slots.
* **The league key is canonical first** (`platforms.check_key`: padded, tabbed or upper-case spellings are the league
  they name), so the house check and the cache key see one spelling.
* **The schedule is kept** per league for 6 hours (`memo` region `outlook_schedule`, ≤ 256 leagues, ~2 KB each;
  future pairings do not change), read through the provider client (whose matchups cache the week's odds fill). A cold
  outlook for League of Scrubs asks the provider 12 times (the league's settings + weeks 4–14); a second cold one inside
  the 6 hours 0 times.

Peak memory (tracemalloc) and seconds of the simulation, through the functions, load ~0.2: 12 teams × 10 starters × 11
weeks (10,000 seasons) first week **7 MB / 0.20 s**, the rest **4 MB / 0.11 s** (before: 37 MB / 0.16 s + 50 MB / 0.10
s); 32 × 10 × 11 (4,500 seasons) 7 MB / 0.30 s + 4 MB / 0.19 s (before, 10,000: 100 MB / 0.52 s + 134 MB / 0.30 s);
32 × 24 × 17 (2,000 seasons) 7 MB / 0.71 s + 4 MB / 0.17 s (before, 10,000: 249 MB / 1.53 s + 208 MB / 0.44 s). On the
house leagues, cold: the simulation 0.17–0.19 s, the whole answer 0.67 s (League of Scrubs, the dynasty); warm < 1
ms (`memo` region `outlook`, ≤ 48 answers of ~10 KB, keyed by the canonical league, house / on demand, the build's
stamp and the overlay's; 10 minutes on a house league, 2 on demand). Against the version before the chunks, on the same
inputs and seed: the largest change in a playoff chance 1.5 points (League of Scrubs) and 1.2 (the dynasty), mean
wins 0.06, P10 / P90 none — Monte Carlo error. The first week against `/api/league/week-odds` (week 5): worst 0.62
points (Scrubs) and 0.82 (the dynasty).

<!-- ---- IO-2 -->
### Movement, the kept outlook and title odds (Wave I-O, IO-2, 2026-10-06; `outlook_store.py`, `scripts/hosted_outlook.sql`)

* **Kept**: every whole build offers `outlook.snapshots` one row per league-week (`week` = the first week the outlook
  has not seen played): per team the rank, the per-week number and the name; per team the mean wins, playoff, top seed
  and title chances; the version and when it was built. A later build replaces it only until that week's first
  kickoff (`analytics.dim_game`); after it nothing is written. Only Sleeper and MyFantasyLeague leagues.
* **Movement** (`power.rows[].moved`): last week's stored rank minus this week's (+ = up); `outlook.rows[].
  playoff_change`: this week's playoff chance minus last week's stored one, in points of percentage (rounded; the screen
  hides changes under 1). Drawn only from a stored row — a team missing from it gets none. Not a forecast: it
  describes how the ranking moved, and the ranking's own definition is above.
* **Title odds** (`outlook.rows[].title`, Sleeper leagues whose settings describe the bracket): the playoff weeks
  (`playoff_week_start`, ⌈log₂ spots⌉ rounds, `playoff_round_type` 0 / 1 / 2 = one week a round / a two-week final /
  two weeks a round) are drawn in the same simulated seasons after the regular season's weeks (the same spread and the
  drift carrying on); the seeds are the regular season's order (wins, then points for), the top seeds take the byes,
  a round is decided by the points over its weeks, a tie goes to the higher seed; `playoff_seed_type` 1 re-seeds
  before every round (the best seed left plays the worst) — the house dynasty's 2021, 2022 and 2024 winners brackets
  pair exactly so where a fixed bracket would not (2023 and 2025 fit both) — and 0 keeps a fixed bracket (assumed: League of Scrubs' 4-team
  brackets cannot tell the two apart). Not replayed on past seasons: context only, said under the table. Adding the
  playoff weeks to the draws changed the regular-season numbers by Monte Carlo error only: League of Scrubs' largest
  playoff-chance change 1.5 points, mean wins 0.04. Peak memory unchanged (tracemalloc, the simulation alone: 4.2–4.3
  MB with or without the bracket at 12 × 10, 32 × 11 and 32 × 17); +0.01–0.04 s. The work budget counts the playoff
  weeks (the dynasty: 9,500 seasons, was 10,000).
<!-- ---- end IO-2 -->

## Rest of season (ros1.1, plan E2, Wave E, 2026-10-01; finished games dropped 2026-12-26; `mart_player_ros_projection`, `app/lib/ros.py`, `league_lab.ros_games`)

**ros1.1 (the owner's decision, 2026-12-26: "drop finished games").** A game that is over leaves the rest of the
season: his points, his games, his points per game and his rank are over the games he has **left**, decided per team,
not per week. One rule, `league_lab.ros_games.game_over`: the schedule has the final score, or four hours have passed
since kickoff (`matchup_board`'s rule: the score reaches the schedule with the nightly). **A game in progress is not
over**: it still counts whole, at the projection it had before kickoff. (Unchanged: a table built after the week's **last**
game has kicked off starts at the next week, `lib.ui.current_week`'s rule, so that one game leaves at its kickoff.) A bye week leaves once every game of that week
is over. The mart applies the rule when it is built; every reader applies it again at request time (`ros_games.over`,
`drop_over`; stored rows through `lib.ros.board`), so a game that ended since the nightly is out at once. No games
left: the total and the rank are NULL and the pages say "no games left", never 0. The frozen, graded projection
records are not touched. **A week he is ruled out of is not a game either**: its stored 0 stays out of `ros_games` as
its points do, and `weeks_out` names it.

One row per league × player (current season): the projection added up over the games left in **the league's**
season. Read by the Player card (one line + the week-by-week list), Rankings ("Rest of season" section under the
weekly board) and Trade Finder (the package's totals next to the engine's fit and market). One row, one number
and one rank on all three pages.

| Column | Definition |
|---|---|
| `from_week` | the first week left for him: the first regular-season week whose last game has not kicked off, or the one after it when his own game that week is over |
| `last_week` | the league's championship week: `playoff_week_start` − 1 + rounds × weeks per round (+ 1 for a two-week final). Rounds = the winners bracket's rounds (`stg_sleeper__brackets`), else ⌈log₂ playoff_teams⌉; weeks per round from Sleeper's `settings.playoff_round_type` (0 one week, 1 two-week final, 2 two weeks per round — values 1 and 2 unverified, both leagues use 0). Never past the board's last week. **League of Scrubs: 16** (4 playoff teams, 2 rounds), **Forever Unclean Dynasty: 17** (6 teams, 3 rounds) |
| window | `from_week` … `last_week`; a week with no regular-season `dim_game` row for his team is a **bye**: 0 games and no points, not a projection (`bye_weeks` lists them). The current week counts until his own game is over (ros1.1) |
| `ros_points` | Σ `proj_points` (each week as the board rounds it, to the cent) over his weeks with a game in the window, whatever the board holds per week (a frozen kickoff board, refit values or the live board; a week held twice keeps the frozen row) |
| `ros_games` | the weeks summed, without those he is ruled out of; `ros_points_per_game` = `ros_points / ros_games` (NULL with no games) |
| `weeks_out` | the weeks of the window he is ruled out of (the board holds a 0 with its reason in `availability`): no game, no points |
| `weeks_sd` | `[[week, sd], …]`: each week's own spread, so a reader that drops a finished game can take it out of the range too |
| `playoff_points`, `playoff_games` | the same over `greatest(from_week, playoff_week_start)` … `last_week` (0 once the playoffs are past) |
| `ros_sd` | √Σ sd_week², sd_week = (p90 − p10) / 2.563 — each week's calibrated 80% range read as a normal (P10 and P90 sit 1.2816 sd either side of the middle) |
| `ros_p10`, `ros_p90` | `ros_points` ∓ 1.2816 · `ros_sd` (floored at 0); NULL when any week in the window has no range (unknown is not zero). Centred on the projection, not on the quantiles' median, so the range always brackets the total the pages print |
| `ros_rank_pos`, `ros_rank_all` | rank by `ros_points` within the league, by position and overall (K and DEF included where the league starts them), rostered and free agents alike; ties broken by `player_key`. Only `is_ranked` players get a rank: on an active NFL roster at the first week of his window (`roster_status` ACT; a team defense always). A player on injured reserve keeps his total (it assumes he plays every remaining game) and has no rank — the weekly board's rule, without the week-only Out / Doubtful exclusion (one week out does not end a season) |
| `weeks_with_lines` | weeks in the window with a Vegas implied total on the board. Today only the current week: `mart_player_week_features.implied_team_total` is NULL for every 2026 week ≥ 5 (verified: 0 of the week-5…18 rows), so the later weeks lean on usage, form and the schedule and come out flatter (Amon-Ra St. Brown, dynasty: 18.1 in week 4, 17.5–18.0 every week after) |
| `weeks_json` | `[[week, points], …]` in week order, the weeks summed (the Player card's "week by week" line) |
| `player_key` | `gsis_id`; a team defense's Sleeper id (`LAR` where nflverse says `LA`), the key `ops.projections` and the trade engine use |

**The independence assumption.** The weeks are combined as if each were its own draw. They are not: a role
change, an injury or a trade moves every later week the same way, and the projections for weeks without lines
share one set of inputs. Positive correlation between weeks widens the true range (with an average week-to-week
correlation ρ over n weeks the variance is n·sd²·(1 + (n − 1)·ρ); ρ = 0.1 over 13 weeks already doubles the
variance, √2.2 ≈ 1.48× the width). So `ros_p10` / `ros_p90` is the narrowest honest range, not a calibrated one,
and the pages say so ("if every week were its own roll of the dice … the real range is wider"). The range also
assumes he plays every game: the projection has no injury risk in it. **Open**: measure the coverage of this range
on 2024–2025 (walk-forward per-row projections from `backtest-v2`, weeks 4 → 17 summed against the actual totals)
and, if it under-covers, inflate `ros_sd` by the measured factor (one number per position) — the D6 conformal step
applied to the sum.

**Against the trade engine.** `league_lab.trades.MARKET_SQL` (the market's "Season pts") sums the same
`ops.projections` rows over the same weeks, and since ros1.1 it leaves out the same games (a player's game that is
over: `league_lab.ros_games`'s rule, by the league's clock), so it equals `ros_points` exactly
(`tests/test_ros.py::test_mart_matches_the_trade_engines_sum_on_the_same_weeks`). A player with no game left has no market
price (unknown), never 0; the replacement level drops the same games. Until 2026-12-26 the market ran to week
18 whatever the league's final (on average 14% more points than League of Scrubs plays, 7% for the dynasty).

### The last week that counts (lw1.0, owner decision 2026-12-26; `league_lab.league_window`)

The owner's decision: weeks after a league's own final are dropped (a league whose final is week 16 does not count weeks
17 and 18; a week-17 final keeps week 17). One window for everything a league decides over more than a week:

* **which week**: `mart_player_ros_projection.last_week`, the week `/api/ros` stops at. Once the final is played that mart
  has no row: `dim_league_season`'s playoff start + ⌈log₂ playoff teams⌉ − 1. A league solved on request:
  `anyleague.ros_window` on the provider's settings. No playoff start: not known, nothing is capped.
* **what it caps**: the four-week horizon (`mart_league_roster_horizon`, so roster value, rankings and slot strength; the
  waiver sweep; the on-demand solve), the drop's cost (later starts, season value), the add's rest-of-season points, the
  trade market **and its replacement level** (`MARKET_SQL` / `REPLACEMENT_SQL` take the same first and last week, so both
  sides of a trade and the free agent they are measured against are summed over one window).
* **what it does not cap**: the reference scorings and the free calculator (no league, no final: they keep the last
  regular-season week), and the weekly lineups (My Week).
* **after the final**: no horizon and no market; Waivers, Trades and Team say "This league's season is over: its final was
  week 16." instead of a number.
* **thresholds** (a claim worth ≥ 3 over the horizon, a fair price within 10 points or 10%) are unchanged: nothing is
  fitted or normalised over the weeks to 18. A shorter horizon adds up to less, as it already did in weeks 16–18, so fewer
  claims pass the horizon bar in a league's last weeks; the one-week bar (≥ 1) is the same.

Size: 645 + 581 rows (Scrubs incl. 32 K + 32 DEF, dynasty), ~1.1 MB with indexes. Tests:
`dbt/models/marts/edge/mart_player_ros_projection.yml` (key unique, games fit the window and its byes, playoffs inside
the window, the range brackets the total, `weeks_json` length = games, ranked ⇔ rank, DEF ⇔ no gsis id) and
`tests/test_ros.py` (every row recomputed in Python from the board, the schedule and the bracket; the trade engine's
sum on the same weeks; the page sentences).

## Projection record (pr1.0, plan E1, Wave E, 2026-10-02; `league_lab.ingest.sleeper_projections`, `mart_projection_record`, page "Our record")

The benchmark people already get for free: Sleeper's own weekly projections, held against League Lab's board
and the actual points, week by week, in each league's scoring.

**Sleeper's side.** `league-lab ingest sleeper-projections` pulls
`api.sleeper.com/projections/nfl/<season>/<week>?season_type=regular&position[]=QB…DEF&order_by=ppr`
(`LEAGUE_LAB_SLEEPER_PROJECTIONS_URL`; not part of the documented v1 API) into `raw.sleeper_projections`, one
**snapshot** per pull (every row of a pull shares its `fetched_at`; never overwritten; a pull identical to the
week's newest snapshot adds nothing). The record uses **the last snapshot fetched before the week's first
kickoff** (`min(dim_game.kickoff_at)`, regular season) — the moment `ops.projections` freezes (B5), so both
sides are judged on what they said at the same time; Friday–Sunday news is in neither.

**Pricing.** Sleeper's projected stat line (its scoring keys) is parsed into the weekly-stats column names
(`STAT_COLUMNS`: `pass_yd` → `passing_yards`, `rec_tgt` → `targets`, `fum_lost` → `fumbles_lost_total`,
`fgm_50p` → `fg_made_50_59` …) and priced with `league_points()` — the macro that prices our own line, yardage
bonuses applied to the projected line the same way (a 104-yard projection pays the 100-yard bonus, 99.9 does
not). Python twin: `sleeper_projections.price_line` (= `scoring.compute_points`). Check: in a standard half-PPR
league (League of Scrubs' settings) the priced line reproduces Sleeper's `pts_half_ppr` within 0.05 (and
`pts_ppr` / `pts_std` with rec = 1 / 0) on the 29 priced fixture players (`tests/test_sleeper_projections.py`;
worst difference 0.00: both sides round to the cent). A DEF is not priced (team-defense keys are unmapped): pairs involving one are counted apart.

**Ours.** `ops.projections` rows with `frozen_source = 'kickoff'` (the board as published before the first
kickoff), QB / RB / WR / TE, `proj_points` rounded to the cent like the mart. Refit weeks (2026 weeks 1–3) are
never on the record, and no week is filled in after the fact: the record starts the first week Sleeper was
pulled before kickoff.

**Population and scores** (per league × season × week × position; scope `week`):

| Column | Definition |
|---|---|
| `n_both` | players on both boards (Sleeper id → gsis id via `player_id_map`) |
| `n_players` | of those, played and rankable on our board (Out / Doubtful / IR excluded) with an actual — drift's population |
| `ours_spearman`, `sleeper_spearman` | rank correlation with `points_actual` (average ranks); NULL under 8 players (drift's `min_players`) |
| `ours_mae`, `sleeper_mae` | mean \|projection − actual\| in the league's scoring; the `ALL` row pools the four positions |
| `ours_hit_rate`, `sleeper_hit_rate` | \|top N by projection ∩ top N by actual\| / min(N, n): N = 12 QB, **24 RB, 36 WR**, 12 TE (WR 36 here vs 24 in the backtest / drift: the plan's choice — three starting WRs plus a flex per team) |
| `status` | `scored` once every game on the week's board has players in (drift's rule); `in_play` before: counts only, scores NULL |

**Start/sit calls** (`position = 'ALL'`). Per roster and week, the decision cards' pairs
(`app/lib/cards.py` `decisions`): the three smallest-margin valued starters of the proposed lineup
(`ops.lineups`, not realised; weakest slot first on a tie), each with the bench player who comes in (value =
starter value − margin; the slot's best eligible bench player when that matches, else the one with that value),
taken as they stood before kickoff (no locks). Reproduced in SQL: 132 of 132 pairs identical to
`cards.decisions()` on the same rows (both leagues, weeks 2 and 4 of the sandbox clone). Ours picks the starter;
Sleeper picks whichever of the two it projects higher in the league's scoring (equal = no call); the right call
is whoever scored more (`league_player_week.points_observed`, Sleeper's own count, else `points_actual`).
`pairs_listed` = every pair; `pairs_no_sleeper` = one of the two has no Sleeper number (a DEF); `pairs_push` =
equal actual points; `pairs_n` = the rest (graded) = both right + ours only + Sleeper only + neither;
`pairs_disagree` = graded pairs where Sleeper picked the bench player (or tied), `pairs_ours_right_disagree` =
how many of those we won — the number that separates the two sources.

**Season rows** (`scope = 'season'`): the scored weeks so far — weekly means of the scores (like drift), sums of
the counts and calls; `week` = the last scored week, `first_week` = the first.

**What it is not.** Not a backtest (no past seasons: Sleeper's past snapshots were never saved); not every
player Sleeper lists; not Sleeper's own scoring (its line is counted the league's way); a few weeks are noise
(the page says so under four weeks).

### Sleeper's lean on a close call (sl1.1, JB-2b, Wave J-B, 2026-10-14; was sl1.0, JB-2; `api/league_lab_api/sleeper_lean.py`)

A display rule, not a study: it moves no number and changes no call. On My Week, a close call (the card's own rule:
status "close" or strength "coin flip") whose other player Sleeper's line for the week has higher — by at least 0.05
points, both players priced in the league's scoring by `why.market_points` (the `market_points` the lineup rows already
carry) — gains one line: "Sleeper's numbers lean to <name>." **sl1.1: only when the Sleeper snapshot that prices the
two players (`mart_market_line`: the week's newest fetched) was fetched before BOTH players' own kickoffs** (each
player's game that week in `dim_game`, by his line's team) **and neither game has started at the request**; it never
reaches back to an older snapshot. **Why sl1.1** (the PO, JB-2b): sl1.0 asked for a snapshot fetched before the week's
FIRST kickoff, so once a pull landed after Thursday night's game the lean went quiet for the rest of the week — Friday,
Saturday and Sunday morning, when managers set most Sunday lineups; a Sunday pair priced by a Friday snapshot is a
number from before either of its games, which is what "pre-kickoff" has to mean for that call. A pair with a player
whose game has started shows nothing (unchanged). The tally below is unchanged: it comes from the record, whose lines are
pre-first-kickoff by construction. The tally — "This season, on the N close calls where we have disagreed, Sleeper was right M
times, we K." — is the record's season row for the league (scope `season`, position `ALL`): N = `pairs_disagree`,
K = `pairs_ours_right_disagree`, M = `pairs_sleeper_right` − `pairs_both_right` (Sleeper's right calls where ours was
wrong — the count About's record line says; a disagreement where Sleeper had the two level is neither's, so K + M can be
less than N: the live week 5, 13 = 4 + 8 + 1); said only from **10** graded disagreements (fewer: the lean alone);
an on-demand league has no record, so its lean stands alone. Unreadable (a table missing between a deploy and the
refresh, a failed read): no line, logged.

### The decision record (dr1.0, V-1, Wave I-G, 2026-10-04; `ops.lineup_record`, `league_lab.validation`, `mart_decision_record`, `mart_decision_calls`, `league-lab validate`)

The projection record grades the numbers; this grades **the lineups we recommended**. Before it, `lineups()` re-solved
and overwrote `ops.lineups` every night, so nothing kept what the app said before kickoff (the review's "audit the
distinction between a frozen evaluation snapshot and the forecasts actually served").

**The record** (`ops.lineup_record`, written by every `lineups()` run — so every `project` — and by `league-lab
validate`). Per league × week, the `ops.projections` freeze rule (B5): the **next** week to kick off is replaced by
every build (the last build before its first kickoff wins: `record_source = 'kickoff'`); a week that has kicked off
is never rewritten; a kicked-off week with no rows (2026 weeks 1–4, played before the record existed; a league added
mid-season) is **rebuilt once** from its frozen `ops.projections` rows, solved as of one second before its first
kickoff (no locks), and labelled `reconstructed`. One row per player of the proposed lineup (starters, empty slots,
bench, unplayable: `ops.lineups`' columns), the lineup total, `model_version`, `pricing` (M4's label of the
league-week's projections; `flat` before it), and on a starter's row the decision cards' call: `call_rank` 1–3 (the
three smallest-margin valued starters a bench player could replace, weakest slot first on a tie — `cards.decisions`,
reproduced in `lineup.close_calls`; `tests/test_v1.py` holds them equal on random rosters), the bench player who
would come in, `p_win` = P(starter outscores him) (`decisions.win_probability` on the frozen ranges; QB–TE pairs only,
like the card) and `is_coin_flip` (the card's rule: under 55%, else under a point apart).

**The grade** (per roster-week; `validation.grade_roster_weeks` = `mart_decision_record`, equal on the clone's 110
roster-weeks and 330 calls):

| Column | Definition |
|---|---|
| `submitted_points` | the starters Sleeper lists for the roster-week, at Sleeper's points (= the matchup score) |
| `app_points` | the record's starters at the points they scored that week: Sleeper's count in the league; a starter on no roster that week, his points in the league's scoring (`fct_player_game_league`); no stat row = he did not play = 0 (Sleeper's own rule); a K / DEF with no number = **unknown**: the roster-week's `app_points` is NULL, left out of the sums, counted in `n_app_unknown` |
| `optimum_points` | the hindsight optimum (`ops.lineup_totals` `is_realised`: the best lineup the roster Sleeper listed could have started, at Sleeper's points) |
| `regret` | optimum − submitted (≥ 0) |
| `app_edge` | app − submitted: what following our lineup would have added |
| `app_regret` | optimum − app (can be below 0 when the record's roster held a player dropped before kickoff who then scored) |
| `n_changed` | the record's starters Sleeper did not start |
| `is_news_affected` | a starter of a `kickoff` record whose week's final injury report (`mart_player_week_features`) differs from the one the build saw, or who went to NFL injured reserve; graded apart (`news`). A rebuilt week read the final report: never flagged |
| `status` | `scored` once Sleeper has scored the week; `in_play` before, every point column NULL |

**The calls** (`mart_decision_calls`): each card call graded by what happened — `outcome` 1 = the starter outscored the
bench player, ½ = equal, 0 = not. The calls with a percentage make the calibration: `decisions.coverage_table`
(equal-count bins, at least 10 calls a bin, at most 10 bins: predicted vs landed) and `decisions.brier`; the coin
flips (under 55%) make the line "The coin flips landed 54% for the side we leaned (52% expected, 31 calls)".

**The season to date** (`validation.summary`; `/api/record` `decisions`, About, the console's Record page): per scored
week the league's sums over the roster-weeks with every number known; the season = the sum of the weeks (to the
cent; `api/tests/test_v1.py`).

**What it is not.** Not a backtest (the record starts in 2026). The rebuilt weeks are kinder to us than a real
Thursday-morning call: they read the final injury report and, for weeks 1–3, the refit board (`frozen_source =
'refit'`, trained on 2016–2025, so no 2026 outcome is in the model, but the board is not the one managers saw). The
record freezes at the week's **first** kickoff (Thursday): Friday–Sunday news reaches the lineups served later in the
week, not the record — that is exactly what the news-affected cases measure. Two or three weeks are a small sample.

**First numbers** (the sandbox clone `league_lab_i0a`, 2026-09-26 snapshot, weeks 1–2 scored, both rebuilt from the
refit v2.0 board): League of Scrubs — our lineups would have scored 23.54 points fewer than the ones started (−20.88
week 1, −2.66 week 2; −1.2 a team a week); the best lineups in hindsight beat the ones started by 313.7; the coin flips
landed 59% for the side we leaned (52% expected, 34 calls); 60 graded calls, Brier 0.235. Forever Unclean Dynasty —
118.10 fewer (−148.05 week 1, +29.95 week 2); hindsight +677.9; coin flips 49% (52% expected, 42 calls); Brier 0.251.

#### Personal and live (dr1.1, V-2, Wave I-H, 2026-10-04; `league_lab.validation` V-2 block, `league_lab.record_mfl`, `league_lab.record_run`, `ops.decision_market`, `/api/record?team=`)

Four additions; every dr1.0 number above is unchanged (the clone's Scrubs and dynasty weeks grade to the cent as before).

**News from the event store.** `events.events` (IG-2) holds every injury-status move the server saw, with its time.
A `kickoff` record's starter is **news-affected** when the store has an availability event for him after the record's
`run_at` and before **his own** kickoff (his game's `dim_game.kickoff_at`; unknown → the week's first kickoff + 4
days) whose status differs from the one the build saw (`report_status`; none = `ACTIVE`). The store answers for a
league-week only when it was running across it (its first availability event at or before the week's first kickoff,
its newest at or after `run_at`); otherwise the dr1.0 rule (the final report differs) stands. Each roster-week says
which: `news_source` = `events` | `report` (`decisions.news.source`, `weeks[].news_source`: `mixed` when both). The
store lives on the hosted copy and the marts are built in the nightly's database, so the marts carry the report rule
and **the API applies the store's flags on the request** (`validation.news_overrides` → `apply_news`); `league-lab
validate` reads the store itself where the database has it. Graded apart as before; the sentence names the count and
the net, e.g.: "2 lineups had a starter's injury status change between our build and his kickoff; there our lineups scored
−4.1 against the ones started. They are graded apart: we could not have known." Rebuilt weeks are never flagged.

**"Had you started Sleeper's projections"** (`ops.decision_market`, written by `league-lab validate`; recomputed
every run, so not record state). For each record roster-week of a Sleeper league: the best lineup of **the roster the
record saw** (its starters and bench; the unplayable stay out) valued by Sleeper's projection — the last snapshot
fetched before the week's first kickoff (`mart_projection_record`'s rule) — priced in the league's scoring the way the
record priced ours (`scoring.price_projected` in the week's `pricing`; a K flat; `why.market_points`' rule). Sleeper's
DEF line is not priced: a DEF keeps our value, so the two lineups never differ there. A player Sleeper has no line for
is unvalued (seated only where nobody valued can play). Graded like ours: `market_points` (NULL when a starter has no
number, `n_market_unknown`), `market_edge` = market − submitted (`mart_decision_record`; a dbt test holds the
identity). A week's league sum (`weeks[].market`) only when every team has one; the season (`season_totals.market`,
`market_weeks`) over those weeks; `sentences.market`, e.g. (the shape; no number yet): "Weeks 5–6: had every team started Sleeper's projections, the
league would have scored 2410.3 — 12.4 fewer than our lineups and 8.1 more than the ones started." The house leagues
only (Sleeper's projections are archived for them); the sandbox clone holds no snapshot, so its numbers are null.

**One team** (`/api/record?league=&team=` → `decisions.team`; `validation.team_summary`; the Team page's "Your calls
this season", the console's Record page). The roster's graded weeks under the league's filter (scored, every number
known — so the teams' weeks add up to the league's to the cent: `api/tests/test_v2.py` sums all ten Scrubs rosters),
each with started / ours / best / Sleeper's / the edge / the regret / `n_changed` / the news flag and its close calls
("Chris Olave over Xavier Worthy (we gave it 64%): 18.6 to 11.0 — the right call."), the season sums, the calls'
calibration (n, landed, expected, Brier, the coin flips), the news-affected weeks, and the sentences: "Weeks 1–2: you
started 265.0; our lineup would have scored 253.9; the best possible was 281.7." · "Our closest calls for you landed 3
of 6 (3.3 expected)."

**MyFantasyLeague leagues.** An MFL league has no `ops.lineups` rows, so its record is the **on-demand** lineup
(`anyleague._solve_roster`, the frame My Week serves) frozen under the same rule (`record_mfl.mfl_record_rows`): the next
week to kick off is written before its first kickoff from the league's current rosters (`kickoff`); a played week
with no rows is rebuilt once (`reconstructed`) from the rosters MFL's `weeklyResults` lists for it, priced on that
week's frozen `ops.projection_lines` in the league's scoring, as of one second before its first kickoff; a week MFL
has not scored waits. The calls' odds come from the on-demand ranges (the opponent is left out of the pair's
correlation). Rows: `ops.lineup_record` with `league_id = 'mfl:<id>'`, written by `league-lab validate` for the keys
in `LEAGUE_LAB_RECORD_MFL` (or `--mfl`). **The grade** reads MFL itself on the request (`record_mfl.mfl_load`):
submitted = the franchise's starters at MFL's scores (= its score), optimum = MFL's own `opt_pts`, ours = the
record's starters at MFL's player scores (a listed player with no score = 0, MFL's count; a starter on no franchise
that week = unknown, never 0); a double-header franchise counted once a week; no final injury report (the news flag
only through the event store). The marts leave MFL rows out.

**First numbers.** Scrubs roster 6 (GoodGameBuddy), weeks 1–2 rebuilt: started 265.0, ours 253.9, best 281.7 (−11.1
for us; 16.7 left on the bench); calls 3 of 6 (3.3 expected). Dad's league (MFL 70587, the fixtures' weeks 1–3, all
rebuilt): started 4197, ours 4059, best 4880 — our lineups 138 fewer (−3.8 a team a week), the best lineups 683 more
(19.0 a team a week); coin flips 57% (52% expected, 27 calls); 100 calls with odds, Brier 0.225. Knight Train: started
224, ours 223, best 331.

## Effect on their starters and the sanity bound (ti1.1, IE-1, Wave I-E, 2026-10-03; was "Trade interest and the sanity bound", ti1.0, IA-2; `api/league_lab_api/decisions.py`, `league_lab.trades.sanity`)

- **Window**: the weeks a trade is priced over — `week` (this week), `next4` (this week and the next three: the board's
  horizon, the default), `ros` (this week to the league's final, `anyleague.ros_window`), `playoffs` (the league's
  `playoff_week_start` to the final). Weeks past the board's four come from the rest-of-season board (each player's
  projection that week in the league's scoring; a bye is unplayable; IR slot / taxi / NFL IR / no team as in the
  board's last week). Gain over the window = Σ over its weeks of (best lineup after − before), both rosters re-solved.
- **Effect on their starters** (the dial; ti1.1, IE-1 — the casual-user review: "Their interest: 0/100", "Likely" and
  "Hard to say no" implied a prediction of the other manager's answer that the number never was): from the other
  team's best-lineup gain over the window, g (unchanged). Label: g < −0.05 "Makes their lineup weaker", −0.05 ≤ g < 2
  "About even", 2 ≤ g ≤ 6 "Improves their lineup", g > 6 "Improves it a lot" (ti1.0's "No deal" / "Maybe" / "Likely" /
  "Hard to say no" retired; a gain in [−0.05, 0.05), formerly "No deal", now reads "About even"). The needle's position
  is unchanged — piecewise linear through (−6, 0), (0, 25), (2, 50), (6, 75), (12, 100), clamped — but the 0–100
  number is no longer shown. **The need** (`interest.need`, the calculator): one phrase from the other side's lineup
  this week by starter membership — "fills their empty RB", "starts at their WR/TE over Robinson" (who goes to the
  bench), "takes over their team QB from Kansas City Chiefs QB" (whom they trade away); none when nothing they get
  starts this week. Lineup fit by our projection — not an acceptance probability; any future acceptance model is
  validated separately and labelled apart from this.
- **The least costly package first** (IE-1, the Finder): when a partner's two-for-one gives two of yours for one of
  theirs and one of the two alone reaches the same gain for you (|Δ| < 0.05 over the window) and still raises both
  lineups, the one-for-one leads (`is_best`, the headline, "Try this trade"; `cheaper_than`) and the two-for-one names
  the extra player as `optional` with his rest-of-season points ("it costs you RB depth (RJ Harvey: 97 season
  points)"): a bench player's cost is never 0. Both packages keep their own gains.
- **Sanity bound** on partner suggestions (never on a trade the user builds; the calculator only says it): (b) the
  market — a player given whose projection this week is under 65% of Sleeper's (`raw.sleeper_projections`, the week's
  latest snapshot, priced in the league's scoring); (a) **the value gap** (ti1.2, IG-1, Wave I-G — was the raw
  rest-of-season totals, ti1.1): Σ season value above replacement given − Σ received > 25% of Σ given, and the two not
  about even (`trades.value_gap`; § "Value to my lineup" › "Team units and the value rule"). Either sets the package
  aside and the search takes the next best. Unknown is not zero: a player without the number is not judged.

- **Against the alternatives** (ta1.0, IF-2, Wave I-F, 2026-10-03 — the decision-quality review § Priority 3: the
  Finder's headline, +9.8 over weeks 4–7 on the live server, lost to a free Arizona team QB claim, +11.4, for an open
  spot, and nothing said so). One ladder per roster and window, the same weeks and scoring: **standing pat** (0), **the
  best legal waiver move** (`decisions.best_alternative`: IF-1's `best_waiver_move` — the claim's starter gain net of
  the drop's cost — when it is in `decisions`, over the next four weeks; else, and for the other windows, the open-spot
  fill on today's free agents, `ctx.fa_pool` + `trades.best_fill`, and with no open spot the best add for each droppable
  player with his lineup loss netted out), **the trade**. `beyond_alternative` = the trade's starter points over the
  window (this week's for the one-week window) − the alternative's; `beats_alternative` when it is ≥ 0.05. **Ranking**:
  the trades that beat the alternative first, then by `beyond_alternative` (= by your gain, the alternative being one
  number per roster and window), the bigger package never above its cheaper equal (IE-1); `rank` 1 is the headline —
  the headline and the first card are the same trade (they were not: the headline was the best partner's best package,
  the first card that partner's one-for-one). Was: partners by the smaller of the two gains, then the sum
  (`Package.order`; the search itself is unchanged and still finds, per partner, the package both sides gain most from).
  A trade below the alternative is marked (`demoted`) and keeps a reason only from the numbers (`other_objective`: more
  this week than the claim by ≥ 0.5; more season value above replacement coming in, not about even; in the calculator,
  the bench's best lineup up ≥ 2 this week) — never invented. A trade that takes the open roster spot the claim needs
  says so. **The strip**: per week, each side's best-lineup change (`trades.package_weeks`, `package_gains`' code); its
  sums are the gains. **The value concepts** (`trades.VALUE_CONCEPTS`), never added to one another: projected points
  (one player, one week), starter points (the best legal lineup's change over the window), backup coverage (the bench's
  best lineup), **season value above replacement** (`price_by_player`: the fairness test; package size named — the
  roster spots freed or used — and the players it cannot count), rest-of-season projected points (the raw totals,
  labelled "all positions added up — not a fairness test"). The calculator's warning (`calc_sanity`) is on season value
  above replacement (given − received > 25% of given, every player priced); the Finder's sanity bound on suggestions
  (rule (a), the raw rest-of-season totals) is unchanged.

### Credible trades (ct1.0, II-1, Wave I-I, 2026-10-04; `league_lab.trades` § II-1, `decisions.ii1_*`)

The fifth review (§ 2) reproduced "Nick Folk → Run Bijan Run for Matthew Stafford + Will Reichard": +19.4 for MacZaddy in
week 5 because Mahomes's bye left the QB slot empty and the engine priced it at **zero**, −8.4 in week 6 for Reichard's
bye, "Improves it a lot" for the other side, and a headline (Mahomes for Maye) that lost to its own waiver comparison. The
lineup gains (`evaluate`, `partners`, the IF-2 ladder) are unchanged; every Finder row and the calculator now carry a
**trade card** (`card`, INTERFACES.md § II-1) and the Finder a **threshold**.

**The covered frame** (`trades.fill_empty`, `covered_side`). Each roster-week is valued with every **empty** starting
slot filled from that week's free pool: the best free agent eligible for it (playable, valued), one at a time until no
slot is empty or nobody fits. Only empty slots — a free agent better than a rostered starter is a waiver move (the
alternatives), not coverage. Both teams, before and after, the same pool (two teams may want the same free kicker: not
modelled). The cover is a one-week pickup and needs a roster spot; the bench player it costs is not charged (said).
`your_effect` / `their_effect` = after − before on this frame, per week and over the window; `raw_window` keeps the old
number (an empty slot at zero); when they differ the card says the difference is bye cover the free pool gives anyway.

**Both teams' alternatives** (`decisions.ii1_alternative`). One function for both rosters: IF-2's `best_alternative`
(IF-1's best waiver move over the next four weeks, else the open-spot fill / best add-for-drop on today's free agents),
re-priced on the covered frame (`covered_move`: a claim that only covers a bye adds nothing the free fill did not), and
never below standing pat (0). `availability`: **guaranteed** (standing pat; an MFL first-come-first-served league) or
**claim** (the league runs waivers: it can be lost to a team ahead in the order or a bigger bid — per-player waiver state
is not read). `beyond.mine` / `beyond.theirs` = each side's covered gain − its own alternative's.

**Legality** (`card.legal`): ownership (`trades.clean_package` / `_owner`), roster limits and the required cuts (B3's rule,
`trades._after`; `drops`), locked players (`RosterBoard.is_locked`: he changes teams after this week), position
requirements (the solver's eligibility: a slot the trade leaves nobody for is named and covered from the free pool), the
trade deadline (Sleeper `settings.trade_deadline` / `dim_league_season.trade_deadline_week`; not read on MFL — said).

**The K / DEF guardrail** (`trades.guard_positions`, `streamable_for_starter`). Guard positions are derived per league:
not a skill position (QB / RB / WR / TE; a team QB unit), admitted by no multi-position slot of the league, and the free
pool's best projects at least as much as the league's weakest starter at that slot (average over the window) — K and DEF
in most leagues; none in a deep league whose free pool holds no starting kicker. A package where one side sends only
guard-position players and the other sends a **starter** at another position (starts in at least half the weeks) is
**implausible** unless the receiving side has that slot **empty** (nobody at the position in any week of the window; a
bye is not a need — the free pool covers it and the covered frame prices it). II-1's decision: the brief's second
exception, "or worse than the free pool", is **not** applied — on the clone the free pool's best kicker beats nearly
every rostered kicker by about a point (the best of ~20 near-equal projections), so it let every kicker-for-starter
package through (McLaughlin for Dak Prescott, against Brandon Aubrey); a team whose kicker is worse than the free pool
claims the free one, it does not give a starter for one. No player name is in the rule. Format: QB scarcity is not a guardrail; it lives in the replacement
levels (`price_by_player`: in a 1-QB league the free pool holds starting QBs, in a Superflex league it does not) and in the
covered frame (losing a QB in Superflex is priced against a poor free QB).

**Plausibility** (`trades.plausibility`): **Implausible** — the guardrail, or rule (a) from **their** side (they give
much more season value above replacement than they get: `their_value_gap`, the same rule as the Finder's for you);
**A roster-fit idea** — a market input is missing (a player with no season value, or no market line: Sleeper's projection
in `mart_market_line`; the clones have no such mart, so every card there is a roster-fit idea); else **Plausible offer**.
"Starter-point gain is not exchange value": the label never comes from the lineup gain.

**The threshold** (`trades.credible`): legal, `beyond.mine ≥ 1.0` and `beyond.theirs ≥ 1.0` (starter points over the
window; `CREDIBLE_MARGIN`), and not implausible. At most three (`CREDIBLE_MAX`) are promoted (`tier: "credible"`, first, in
IF-2's order); the rest are `tier: "explore"` behind **Explore alternatives**. None → `verdict.kind = "none"`, headline
**No compelling trade found** and the reason (how many fail each test; your best move).

**Words** (`why_consider`, `why_refuse`): from the numbers only — their gain and what it beats, who starts for them in
which weeks, season value in their favour, roster spots freed; their this-week loss, a gain under their own claim, the
guardrail's words, the cuts, the backups they lose, "our numbers only" without market inputs. **No acceptance
probability, anywhere.** Keeper / dynasty leagues: the card says the numbers cover this season's weeks only (next season,
ages and draft picks are not valued).

The Folk package on the fixture (`api/tests/test_ii1.py`, Scrubs clone with Folk on roster 2 and Reichard on Run Bijan
Run, MacZaddy without a backup QB as when the review ran): raw +0.5 / +17.7 / −8.4 / +0.5 for MacZaddy (their raw −17.5 /
−17.7 / −8.3 / −17.0: Run Bijan Run left with no QB at zero); covered +0.5 / −0.5 / +0.8 / +0.5 (+1.2) for MacZaddy and
−2.8 / +0.5 / +0.9 / +0.2 (−1.2) for them (this week's number moves with the kickoffs: −2.0 before the 1 PM games);
**Implausible** ("a K for a starter (Matthew Stafford): they have a K and the free pool holds one about as good, so a K is
not worth a starter to them"); beyond their own alternative −1.7; not promoted.

## Calibration of the top (cal1.0, Wave I-A M1, 2026-10-03; `league_lab.calibration`, flag `LEAGUE_LAB_PROJECTION_CALIBRATION`, off)

The question (Andrew, Iteration 17 B): does the model pull the best players toward the middle? If it did, the
player-weeks it projects highest would beat their projection on average. Measured out of sample, per player-week.

**Rows.** `ops.projection_backtest` keeps per-week scores only, so `calibration.oof_rows` re-runs the backtest's
walk-forward (`fit_position` / `predict_position`, production inputs, trained on 2016..S−1) and keeps every
player-week: projection, P10–P90, actual (the 12 components priced in the league's scoring, yardage bonuses
included; 2-point and 40-yard-TD bonuses are not in the components). On 2023–2025 the rows reproduce every stored
v3.0 cell of `ops.projection_backtest` exactly. `ops.calibration_oof` (an experiment clone, or
`calibration.run_build_oof()`) stores the played rows for fitting.

**Diagnosis** (`with_buckets`, `bias_table`). Bias = mean(actual − projected). It is computed per league × position ×
rank bucket (top 6 / 7–12 / 13–24 / 25+ by projection within the week, among the played rows the harness scores)
or × projected-points decile (within league × position). The standard error treats rows as independent, so it is
a lower bound. Result, 2023–2025: in the Scrubs scoring (no bonuses) the top 6 miss by −0.98 (QB) to +0.51 (WR),
changing sign by season. In the dynasty scoring the top 24 RB / WR / TE are +0.7 to +1.4, about two thirds of it the
yardage bonuses: they are priced on the projected line all or nothing (a 104-yard line pays the 100-yard bonus, 99
does not), but a top receiver crosses 100 in about a quarter of his games. Without bonuses the dynasty top-6 miss is
+0.5. Bottom half of every position: −0.3 to −0.6 (too high). Numbers and tables: STATUS § "Wave I-A" (M1).

**The map** (`fit_map`, `apply_maps`). Per position × scoring, with knot = the 80th percentile of the fitting rows'
projections: `cal(x) = x + level + s_lo·min(x − knot, 0) + s_hi·max(x − knot, 0)`. The coefficients come from least
squares on actual − projected, with t-statistics clustered by player (a player's weeks are not independent). A
coefficient is used in full at |t| ≥ 2 and scaled linearly to 0 at |t| ≤ 1, so noise gives the identity. Slopes stay
within ±0.5, so the map is strictly increasing: the order within a position, and so Spearman and the top-N, never
changes. Modes: `hinge` (level = s_lo = 0, s_hi ≥ 0) and `two_piece` (all three). The ranges move with the point,
except a band at 0 stays at 0 (the point mass of zero-point games). Fewer than 1,500 fitting rows: identity.
`walk_forward_calibrate` fits the map for season S on earlier seasons only (optionally the newest `window`).

**Measured** (walk-forward, 2023–2025 and 2026 weeks 1–3, both house scorings; MAE, pinball, interval score,
coverage, Spearman). `hinge` is the identity except dynasty WR (MAE +0.012). `two_piece` on the last 3 seasons
passes the harness's MAE bar (−0.05) only at WR (−0.082 dynasty / −0.074 Scrubs, 3 of 3; 2026: −0.14 / −0.15), by
lowering the fringe. RB −0.01 / −0.02 (2 of 3), TE ≈ 0, QB worse (+0.02 / +0.03). WR coverage rises to 0.85 because
P10s reach the floor; the interval score moves −0.003. Fitted on every earlier season it is worse: the bias drifts
by era.

**Production, off by default.** With `LEAGUE_LAB_PROJECTION_CALIBRATION=1`, `project` fits `two_piece` maps for
`CAL_POSITIONS` (WR) on the newest `WINDOW` (3) seasons of `ops.calibration_oof`. It applies them to the house
leagues' `ops.projections` rows and to `ops.projection_ranges` of the reference scorings those leagues are.
Kicked-off weeks keep their stored rows (B5), and `frozen_source` rows are never touched. The stat line
(`ops.projection_lines`) is unchanged, so on-demand leagues, priced from the line at request time, are not
calibrated. dbt's `assert_projection_ranges_price_the_lines` (warn) then flags the calibrated weeks, by design.
Without `ops.calibration_oof` the flag logs a warning and changes nothing. The PO's call: leave it off (a WR-only
gain that comes from the fringe).

**Expected yardage bonuses** (`fit_bonus_curves`, `bonus_delta`; a measured proposal, not wired). Each bonus is
priced at its probability: an isotonic P(yards ≥ threshold | projected yards) per position × stat × threshold,
fitted on earlier seasons. The curves are scoring-free. Dynasty 2023–2025: top-6 bias RB +1.19 → +0.51, WR +1.43 →
+0.61 (QB −0.34 → −1.23); weekly MAE +0.02 to +0.03, because a mean correction of a skewed bonus does not help a
median loss; Spearman ±0.005. It is right for totals (rest of season, trades) and does not help weekly start/sit.
It belongs in the pricing of a projected line (v3.1 candidate), not in a points map.

### v3.1: the ranges' target, the fringe level, cold starts (Wave I-G M5, 2026-10-04; three switches, all off)

Three candidates from M1's and M3's lists, each measured walk-forward and judged by a rule fixed before the verdicts
were read (one amendment, made on the first season's QB rows: a range whose v3.0 coverage is already outside 78–82% —
QB, about 73–76% — "holds" when it gets no farther from the nominal level). None changes the board unless its switch
is on; none bumps `MODEL_VERSION`.

**The harness.** `experiments.v31_rows` is the walk-forward of `backtest-v2`, kept per player-week (M1's `oof_rows`
with both range targets): for each test season S, `fit_position` on 2016..S−1 with the production inputs, applied to
S, in both house scorings. The two range targets share one set of component fits (`experiments.shared_component_fits`
returns the models already fitted for the same rows), so the point projection is identical by construction and only
the quantile models differ (checked on every fit). Every row carries both actuals: `actual` (the 12 components priced,
what `score_predictions` has always graded) and `graded` (`projections.graded_actual`: the same plus the 2-point
conversions, the 40+ / 50+ TD bonuses, fumble-recovery and special-teams TDs; equal to `fct_player_game_league.points`
on every 2024 played row of both house leagues, 5,735 each, to the cent). Scores: `experiments.score_v31` (Spearman,
top-N, MAE, the 80% and 50% ranges' coverage, width and interval score per league × week × position, the harness's
definitions), paired by `paired_v31` (the season is the paired unit). Test seasons: the point corrections 2021–2025
(the component-only walk-forward of 2018–2025 is cheap); the ranges 2023–2025, the harness's default — refitting the
quantile models twice per season took 15–40 minutes a season on the shared sandbox, so 2021–2022 did not fit the time
box. Rows: `scratch/rows` of the M5 run (not in git); the seed rows: `dbt/seeds/feature_experiments.csv`
(`range_target_graded`, `fringe_level`, `cold_start_prior`).

**1. The ranges' target** (`LEAGUE_LAB_RANGE_TARGET=graded`; `projections.range_actual`). The residual models were
fitted on the components' price, so everything the record grades beyond the 12 components fell outside every range:
per game the graded actual is above the components' price by QB 0.44 / RB 0.07 / WR 0.12 / TE 0.04 in the dynasty's
scoring and QB 0.12 / RB 0.03 / WR 0.04 / TE 0.03 in Scrubs' (2024; Scrubs has no long-TD bonus, the gap there is
2-point conversions). Under the switch `load_frame` joins the outcome columns (`outx_*`, `join_graded_extras`) and
`fit_position` takes the residuals against the graded actual; the conformal widening is measured on the same target.
Rule (`experiments.decide_ranges`, per league × position, both judged against the graded actual): keep when the mean
paired change of the 80% interval score is at most −0.005 points and lower in ceil(2n/3) seasons, **and** the coverage
holds (`coverage_holds`: 78–82% at 80% and 48–52% at 50%, or — QB, whose v3.0 range already covers about 73% — no
farther from the nominal level than v3.0's plus 0.005); a mean change under 0.005 either way is "no change".

Results (2023–2025, both house scorings, scored on the graded actual; the point projection, Spearman and MAE are
identical by construction). Δ = graded target − v3.0; the interval score is (pinball 10 + pinball 90) / 2 in points
(lower is better):

| League | Position | Δ interval score 80% (seasons lower, of 3) | Δ interval score 50% | Δ width 80% | coverage 80%: v3.0 → graded | coverage 50%: v3.0 → graded | per league |
|---|---|---|---|---|---|---|---|
| dynasty | QB | −0.0066 (2) | −0.0036 | +1.09 | 0.751 → 0.756 | 0.460 → 0.472 | keep |
| dynasty | RB | +0.0002 (1) | +0.0037 | +0.21 | 0.799 → 0.802 | 0.512 → 0.513 | no change |
| dynasty | WR | +0.0055 (0) | +0.0029 | +0.40 | 0.805 → 0.805 | 0.502 → 0.504 | drop |
| dynasty | TE | +0.0001 (1) | +0.0009 | +0.03 | 0.813 → 0.814 | 0.517 → 0.507 | no change |
| Scrubs | QB | −0.0036 (2) | +0.0050 | +0.16 | 0.761 → 0.761 | 0.474 → 0.478 | no change |
| Scrubs | RB | +0.0017 (2) | +0.0024 | +0.08 | 0.806 → 0.804 | 0.524 → 0.512 | no change |
| Scrubs | WR | +0.0013 (2) | +0.0019 | +0.14 | 0.805 → 0.808 | 0.499 → 0.495 | no change |
| Scrubs | TE | −0.0007 (3) | −0.0001 | +0.06 | 0.806 → 0.812 | 0.510 → 0.505 | no change |

Per season (Δ interval score 80%, the graded target's coverage): dynasty QB +0.0039 (0.720) / −0.0069 (0.766) /
−0.0168 (0.781); dynasty WR +0.0052 / +0.0081 / +0.0032. **Verdict: keep at QB, drop elsewhere.** The target matters
where the ungraded part is large — a QB's 40+ pass TDs (2 points each in the dynasty) and 2-point passes, 0.44 a game —
and there the 80% range is 1.1 points wider on average and gets closer to its nominal coverage in both bands; at
RB / TE the extra is 0.03–0.07 a game and nothing moves; at WR in the dynasty the wider range costs more than it
covers. `RANGE_TARGET_POSITIONS = ("QB",)`: the switch on applies at QB only (`graded-all`, the harness's setting,
everywhere). Judged on the components' actual instead, every cell is within ±0.0061 (dynasty WR +0.0061, the only
drop).

**2. The fringe level** (`LEAGUE_LAB_FRINGE_LEVEL=1`; `calibration.fit_fringe`, fr1.0). M1 found the bottom half of
every position 0.3–0.6 too high in 2023–2025. The correction: per position × scoring, tiers by weekly projected rank
(25–36, 37–60, 61+; cut points = the median over the fitting weeks of the 24th / 36th / 60th projection, in points),
each tier's level = its mean residual (actual − projected), player-clustered and shrunk like cal1.0 (0 at |t| ≤ 1, full
at |t| ≥ 2), anchored at 0 at the top-24 cut, linear between the tiers' median projections, never falling faster than
0.5 a point and never below half the line: strictly increasing, so the order within a position — Spearman, the top N —
cannot change, and the top 24 do not move. Fitted on the 3 seasons before S (cal1.0's window; the bias drifts by era).
Rule: `experiments.decide` on MAE / Spearman per position (the leagues averaged, the season paired) **and** the top-24
bias may not grow by more than 0.02 in either league.

Results (2021–2025; the interval columns 2023–2025, where the ranges exist):

| Position | Δ MAE (seasons lower, of 5) | Δ Spearman | top-24 bias, dynasty: before → after | top-24 bias, Scrubs | Δ interval score | coverage 80%: before → after | decision |
|---|---|---|---|---|---|---|---|
| QB | +0.084 (0) | 0 | +0.32 → +0.30 | −0.26 → −0.27 | +0.0031 | 0.760 → 0.760 | drop (hurts) |
| RB | −0.005 (2) | 0 | +0.98 → +0.98 | +0.49 → +0.49 | −0.0003 | 0.804 → 0.827 | drop |
| WR | −0.021 (3) | 0 | +0.85 → +0.85 | +0.13 → +0.13 | −0.0028 | 0.806 → 0.859 | drop |
| TE | +0.022 (1) | 0 | +0.37 → +0.38 | +0.19 → +0.19 | +0.0009 | 0.809 → 0.833 | drop |

**Verdict: drop at every position.** The fringe's miss changes sign by era: fitted on 2018–2020 the levels are
*positive* (the fringe then scored more than projected: QB +2.1, WR +0.3 to +0.6, TE +0.8), fitted on 2020–2022 they
are near 0 at RB / WR / TE (QB still +1.0), and in 2021–2025 the 25+ bucket's miss is QB +0.43 to +0.58, RB −0.13 to −0.19,
WR −0.28 to −0.32, TE −0.09 to −0.10. A level fitted on the seasons before cannot follow it; at QB it lifts the
backups too far (25+ bucket +0.58 → −0.36 in the dynasty; MAE +0.08). M1's "over-projected fringe" is real in 2023–2025 and not a stable property of the
model; the order is untouched either way (the map is monotone), so the board's decisions do not depend on it.

**3. Cold starts** (`LEAGUE_LAB_COLD_START=1`; `calibration.fit_cold_prior`, cs1.0). A player with fewer than 3
played regular-season games before the week (any position he was listed at; a career that began before 2016 is never
cold) has no last-3 or season shares, and the model sees NaNs. Measured on 2021–2025 (played rows, the components'
actual), cold starts are over-projected at every position, the debut most:

| Dynasty scoring, 2021–2025 | career games 0–2: n, bias, MAE | a new team, games 0–2 | the rest |
|---|---|---|---|
| QB | 183, −0.35, 5.54 | 372, +0.09, 6.08 | 2,775, +0.50, 7.93 |
| RB | 461, −0.65, 3.89 | 545, −0.51, 4.24 | 6,600, +0.30, 4.85 |
| WR | 690, −0.85, 3.95 | 943, −0.95, 4.16 | 10,193, +0.06, 4.98 |
| TE | 347, −1.06, 2.98 | 389, −0.44, 2.67 | 5,310, +0.19, 3.67 |

By career game (dynasty, bias): the debut is the worst — RB −1.79, WR −2.25, TE −1.49, QB −0.48; game 2 RB +0.19,
WR −0.12, TE −1.04; game 3 RB −0.20, WR −0.02, TE −0.60. A WR with no history gets about 6 points (the
rookie WRs without a game in the 2026 week-5 board sit at 5.8–6.1); a debut scores about 2 less than projected. Scrubs' table is the same shape
(RB −0.63, WR −0.76, TE −0.93). Veterans in their first games for a new team are over-projected too (RB −0.51, WR
−0.95, TE −0.44): a lead, not addressed here (the draft-slot prior is a rookie's).

The fix: per position × scoring, the mean actual of cold starts by draft slot (picks 1–32, 33–64, 65–128, 129+,
undrafted; shrunk to the position's mean by n / (n + 30)), blended with the projection as w·model + (1 − w)·prior,
w fitted per games-played step (0, 1, 2) on the seasons before S (2018..S−1) by absolute error over a 0.0–1.0 grid;
at 3 games and beyond the blend is the identity. The ranges move with the point (`shift_bands`). Rule: the cold rows'
MAE falls by at least 0.05 (the harness's bar) in ceil(2n/3) seasons (the leagues averaged), and the whole board is
not hurt (`decide`'s "hurts").

Results (2021–2025, the leagues averaged per season; "cold rows" = the blended player-weeks, the whole board =
every played row; the interval columns 2023–2025):

| Position | cold rows (both leagues) | cold Δ MAE (seasons lower, of 5) | cold bias: before → after | board Δ MAE | board Δ Spearman | board Δ interval score | decision |
|---|---|---|---|---|---|---|---|
| QB | 366 | 0.000 (0) | −0.30 → −0.30 | 0.000 | 0 | 0 | drop (the fit keeps the model: w = 1) |
| RB | 922 | −0.159 (4) | −0.64 → −0.35 | −0.009 | +0.0018 | −0.0006 | keep |
| WR | 1,380 | −0.314 (5) | −0.81 → −0.19 | −0.018 | +0.0034 | −0.0008 | keep |
| TE | 694 | −0.298 (5) | −0.99 → −0.12 | −0.017 | +0.0037 | −0.0007 | keep |

**Verdict: keep at RB / WR / TE.** The weights fitted on 2018–2024 (what 2025 used; the dynasty's, Scrubs' within
0.1): RB 0.0 / 1.0 / 0.8 on the model at career games 0 / 1 / 2, WR 0.0 / 0.5 / 0.6, TE 0.0 / 0.2 / 0.3, QB 1.0
throughout. The priors (dynasty, points a game, played weeks): WR picks 1–32 10.2, 33–64 6.1, 65–128 4.7, 129+ 3.6,
undrafted 2.6; RB 9.0 / 6.1 / 5.7 / 3.3 / 3.8; TE 4.4 / 3.6 / 3.2 / 2.6 / 2.0. The order changes only among cold
starts and the players around them, and for the better (whole-board Spearman +0.002 to +0.004).

**In production.** All three switches are off. The ranges' target lives inside `fit_position` (the residual
target), so `LEAGUE_LAB_RANGE_TARGET=graded` reaches every scoring the night it is turned on — at QB only
(`RANGE_TARGET_POSITIONS`), in every reference scoring (the harness judged the two house scorings). `project` applies
the fringe level and the cold-start prior through `calibration.calibrate_outputs` (after cal1.0's map) at the
positions the harness kept — `FRINGE_POSITIONS` (none) and `COLD_POSITIONS` (RB, WR, TE) — fitted on
`ops.calibration_oof` (`run_build_oof`, the 3 seasons before) and the game history (`fct_player_game`, every
position's weeks; `dim_player.draft_pick`). Like cal1.0 they move the house leagues' rows and their reference
ranges, not the stat line: on-demand leagues (priced from the line at request time) would not see them — the
request side and the record would disagree for exactly the players the prior moves (IB-0's class of bug) — and
dbt's `assert_projection_ranges_price_the_lines` (warn) would flag the moved rows. So the cold-start prior is kept by
the harness but **not ready to switch on as wired**: it belongs on the stat line (scale the line's components by the
blended / raw points of a reference scoring before `nfl_lines`, so `ops.projection_lines` and every request carry
it), which is a v3.1 change for the PO to schedule. What it would do to the 2026 board as wired (the main database,
read-only, weeks 5–18; weeks 1–4 are frozen): 2,754 of 19,822 QB–TE rows move, 120 players — mean −1.6 (RB) /
−0.9 (TE) / −1.8 (WR) a week in the dynasty, from −8.6 to +5.5; e.g. Germie Bernard (WR, pick 47, one game) 9.93 → 4.85,
Jordyn Tyson (WR, pick 8, no game yet) 6.08 → 8.42, rookie TEs 3.7–3.8 → 2.7. Turning any switch on is
a model change (v3.1): the PO's call, with the version bump.

### v3.2: the cold-start prior on the stat line, veterans on a new team (Wave I-H M6, 2026-10-04; `calibration.blend_lines`, `LEAGUE_LAB_COLD_START`, **on**)

**Why the move.** v3.1's cold-start prior (cs1.0, above) moved the house leagues' points and their reference ranges,
not the stat line. Every request is priced from the line (`ops.projection_lines` → `price_lines`), so the house
board and an on-demand league would have shown two numbers for the same rookie: IB-0's bug. v3.2 (cs1.1) applies the
same prior **to the line, before anything is priced from it**.

**How.** In `projections.project`, right after the models predict and before `nfl_lines`, `calibration.blend_lines`:

1. fits M5's prior and weights (`fit_cold_prior`: position × draft slot, w per games-played step) on
   `ops.calibration_oof` (the 3 seasons before), in **one** scoring, the anchor: the reference league's (the first id
   of `LEAGUE_LAB_SLEEPER_LEAGUE_ID`; Scrubs, half PPR, no bonus);
2. for each cold RB / WR / TE player-week (fewer than 3 played regular-season games, M5's rule), prices the model's
   line in the anchor scoring (`raw`), blends it (`blended`) and sets `k = blended / raw` (1 when nothing moves or
   the line is under half a point: `LINE_MIN_RAW`);
3. multiplies **every component** of that line by `k` and prices and ranges the scaled line with the same models,
   through the path a frozen line already takes (`predict_position(..., lines=)`): the range is the model's range
   for that line, not a shifted band.

So `ops.projection_lines`, `ops.projections`, `ops.projection_ranges` and every request agree to the cent, in any
scoring and either pricing mode (the line is the only input). In a linear scoring the points move by exactly `k`; in
a bonus scoring they move by the price of the scaled line (a 95-yard line × 1.2 crosses the 100-yard bonus band at
its odds). `signals.scenarios`' base follows the scaled line (`rescale_to_stored`; the larger role moves by the same
`k`). Frozen weeks (B5) never move. `MODEL_VERSION` stays v3.0 (the blend's version is `LINE_VERSION = "cs1.1"`,
logged with every run; a bump is the PO's call).

**The harness on the line** (`scratchpad/m6/harness.py`; the walk-forward of 2018–2025 with the stat line kept,
`oof_rows(..., lines=True)`, RB / WR / TE; applied to S = 2021–2025; both house scorings; the cold rows' MAE, the
leagues averaged per season; the whole board = every played row). Re-running M5's wiring on the same rows reproduces
M5's table to the third decimal, so the harness is the same one. One thing M5's harness and M5's production code did
not share: the harness fitted the prior on every season from 2018 to S−1, production (`v31_outputs`, and now
`line_scales`) on the 3 seasons before S (`WINDOW`, what `ops.calibration_oof` holds). v3.2 is measured both ways and
ships the production window (the decision row):

| Variant | Position | cold rows (a league) | cold Δ MAE (seasons lower, of 5) | cold bias: before → after | board Δ MAE | board Δ Spearman | decision |
|---|---|---|---|---|---|---|---|
| M5: points per scoring, priors on 2018..S−1 (cs1.0) | RB | 461 | −0.159 (4) | −0.62 → −0.33 | −0.009 | +0.0018 | keep |
| | WR | 690 | −0.314 (5) | −0.80 → −0.17 | −0.018 | +0.0034 | keep |
| | TE | 347 | −0.298 (5) | −0.98 → −0.08 | −0.017 | +0.0037 | keep |
| **v3.2: on the line, anchor = the reference league, priors on the 3 seasons before (cs1.1, shipped)** | RB | 461 | **−0.092 (4)** | −0.62 → −0.33 | −0.006 | +0.0012 | **keep** |
| | WR | 690 | **−0.314 (5)** | −0.80 → −0.12 | −0.018 | +0.0030 | **keep** |
| | TE | 347 | **−0.341 (5)** | −0.98 → +0.06 | −0.019 | +0.0028 | **keep** |
| on the line, the reference league, priors on 2018..S−1 | RB | 461 | −0.159 (4) | −0.62 → −0.32 | −0.009 | +0.0018 | keep |
| | WR | 690 | −0.320 (5) | −0.80 → −0.15 | −0.018 | +0.0034 | keep |
| | TE | 347 | −0.291 (5) | −0.98 → −0.05 | −0.016 | +0.0034 | keep |
| on the line, anchor = the dynasty, priors on 2018..S−1 (sensitivity) | RB | 461 | −0.158 (4) | −0.62 → −0.35 | −0.009 | +0.0018 | keep |
| | WR | 690 | −0.307 (5) | −0.80 → −0.20 | −0.018 | +0.0035 | keep |
| | TE | 347 | −0.303 (5) | −0.98 → −0.11 | −0.017 | +0.0038 | keep |

Per season (cold Δ MAE, shipped): RB −0.05 / +0.09 / −0.06 / −0.16 / −0.27; WR −0.56 / −0.22 / −0.12 / −0.37 / −0.29;
TE −0.31 / −0.41 / −0.24 / −0.38 / −0.37 (2021 → 2025). Per league: the dynasty RB −0.10 / WR −0.34 / TE −0.35,
Scrubs −0.09 / −0.29 / −0.33 — one scale serves both scorings as well as each scoring's own blend did. Same rule as
M5 (the cold rows' MAE ≥ 0.05 lower in ceil(2n/3) seasons, `decide` not "hurts" on the board). **Verdict: keep at RB /
WR / TE; the switch defaults on** (`COLD_DEFAULT = True`: unset or empty = on, `0` / `off` turns it off; read only by
the nightly writer). The 3-season fit is weaker at RB than the expanding one (−0.09 against −0.16) and better at TE;
both keep. The fitted weights differ from M5's too: on 2023–2025 (what 2026 uses) the reference league's WR weights
are 0.0 / 1.0 / 1.0 at career games 0 / 1 / 2 — a debut is the draft slot's, the model is kept from the first game
on (M5's 2018–2024 fit: 0.0 / 0.5 / 0.6). Ranges: not re-scored here (the harness rows are the component-only
walk-forward); the scaled line's range is the model's own for that line.

**Veterans on a new team.** M5's lead: a veteran's first games for a new team are over-projected (dynasty bias RB
−0.52, WR −0.94, TE −0.45 on 542 / 943 / 389 rows a league). "New team": not a cold start, at least 3 career games,
fewer than 3 with his current team in the current stint (`team_games_before`: the games since his last game for
another team; a trade or a signing resets it). Three shapes, the same harness, the same rule, the flagged rows' MAE:

| Shape | RB | WR | TE | decision |
|---|---|---|---|---|
| the cold-start blend keyed on games with the team (the brief's design; draft-slot prior) | +0.028 (2 of 5) | +0.011 (0) | +0.030 (2) | drop everywhere (the fitted weights stay at the model; bias unchanged) |
| a scale on the line per games-with-team step, fitted on MAE (0.70–1.10 grid) | −0.283 (4) | −0.438 (5) | −0.242 (5) | **not kept** (see below) |
| a mean-unbiased scale, Σ actual / Σ projected per step | −0.023 (3) | −0.102 (4) | +0.031 (1) | not kept (WR passes the rule; a lead) |

The MAE-fitted scale passes the rule everywhere, by projecting the median instead of the mean. Its factor sits at
the grid's floor (0.70) in most fits, and the mean bias flips sign (RB −0.52 → +1.00, WR −0.94 → +0.50, TE −0.45 →
+0.47). Every other number on the board is a mean, and lineups compare means, so this would under-rank every traded
veteran. It is not kept, on principle. The mean-unbiased scale is the honest version. It keeps at WR only
(−0.10, 4 of 5; bias −0.94 → −0.65), and it was the third shape tried after the first two were read, so it is a
v3.3 lead with a rule fixed first, not a keep. The helpers ship and the blend is wired for any kept position
(`NEW_TEAM_POSITIONS`, empty). Seed rows: `feature_experiments.csv` groups `cold_start_line`, `new_team_blend`,
`new_team_scale_mae`, `new_team_scale_mean` (30 rows each; whole-board rows, the decision from the flagged rows).

**Where the nightly fits it.** `calibration.ensure_oof` (the nightly's `calibration-oof` step, before `project`;
soft) rebuilds `ops.calibration_oof` only when it does not already hold the newest 3 completed seasons of this
`MODEL_VERSION` (a new column, `model_version`): once a season or after a model bump, else it reads two rows and
writes nothing. A rebuild is 3 seasons × 4 positions of component fits, about 2 CPU-minutes alone and 10 on the
shared sandbox (34,592 rows). The table is in `STATE_TABLES` (restored from the hosted copy; the sync publishes all of
`ops`), and `db migrate` creates it. Without rows `project` logs "stat lines unchanged" and publishes v3.0's lines.

**The 2026 board** (the clone `league_lab_m1`, flat mode; switch on against a switch-off build, which reproduces the
morning's board to the bit):

* **What moved**: 1,014 of 9,911 stat lines (78 players: RB 260, WR 260, TE 494 player-weeks) and 2,007 of 19,822 house
  rows, weeks 5–18 only; frozen weeks 1–4 moved 0. Every scaled line is the model's × k to 2.2e-16.
* **Mean change a row**: the dynasty RB −1.22, WR −2.26, TE −0.97; Scrubs RB −1.08, WR −1.86, TE −0.79. The range is
  −3.53 to +2.78.
* **The biggest moves** are undrafted WRs with no game (the model's "no history" 5–6 points → the undrafted prior,
  2.1 in Scrubs / 2.6 in the dynasty).
* **The names people roster**:
  * Jordyn Tyson (WR, pick 8, no game) 6.08 → 8.62 in the dynasty;
  * Jeremiyah Love (RB, pick 3, two games) 11.65 → 9.48;
  * Jadarian Price (RB, pick 32) 10.70 → 8.86;
  * Chip Trayanum 6.20 → 3.09;
  * Germie Bernard (WR, one game) 9.93, unchanged: the 2023–2025 WR weights keep the model from the first game.
* **Lineup totals**: 37 of 440 moved (dynasty mean −1.52, Scrubs −1.35, at most −2.50).
* **One number everywhere**: My Week equals the record (M4's parity) for every roster starting a rookie, and a
  rookie's line priced on request equals his stored projection.

### v3.3: the mean-unbiased new-team scale at WR (nt1.0, IL-3, Wave I-L, 2026-10-05; `calibration.new_team_scale`, `LEAGUE_LAB_NEW_TEAM_SCALE`, **on**; `MODEL_VERSION` v3.3)

M6 measured veterans on a new team three ways and kept none; the third shape (a mean-unbiased scale per
games-with-team step, the reference league only, fitted on 2018..S−1) passed M6's rule at WR after the first two had
been read, so it was a lead, not a keep. **One more shape, written down before any code or number (12:27 ET)**:

* **Flag**: M6's `is_new_team` — not a cold start, ≥ 3 career games, < 3 games with his current team in the current
  stint (`team_games_before`: a trade or a signing resets it). WR only.
* **Fit, per test season S**: the walk-forward rows (the production model fitted on 2016..S−1, applied to S, ranges on)
  of the **3 seasons before S** (production's window: what `ops.calibration_oof` holds), the flagged WR rows that were
  played and priced ≥ 0.5, **both house scorings pooled**: k_S = Σ actual / Σ projected — the scale that makes the mean
  of the scaled projection equal the mean of the actual on the fitting rows. Clipped to [0.70, 1.10]; **one k**, not
  one per step.
* **Apply**: every component of a flagged WR's line × k_S; the scaled line priced and ranged by the same models
  (`predict_position(..., lines=)`, the frozen-line path).
* **Rule**: keep only if (1) the flagged rows' MAE (each season's change averaged over the two leagues) is at least
  0.05 lower on average **and** lower in ⌈2·5/3⌉ = 4 of the 5 seasons (D1's MAE threshold and season count on the rows
  the change moves, as M5 / M6 applied it); (2) `experiments.decide` on the WR board is not "hurts"; (3) the flagged
  rows' mean bias shrinks in magnitude without flipping sign. Interval score and coverage reported (D1: they do not
  decide). Sensitivity, reported only: the same k on the expanding window 2018..S−1.

**The harness table** (`scratchpad/waveIL/il3/v33_rows.py` / `v33_table.py` on the clone `league_lab_il3`, WR, test
seasons 2021–2025, both house scorings; Δ = candidate − v3.0; the flagged rows' numbers are per-season means of the
two leagues, then averaged over the seasons; "board" = every played WR row, D1's paired season means):

| Variant | flagged rows (a league) | Δ MAE flagged (seasons lower) | flagged bias before → after | Δ interval score flagged (seasons lower) | flagged 80% / 50% coverage before → after | board Δ MAE | board Δ Spearman | board Δ interval score | decision |
|---|---|---|---|---|---|---|---|---|---|
| **one k, 3 seasons before, both scorings pooled (nt1.0)** | 943 | **−0.181 (4 of 5)** | −0.94 → **−0.41** | −0.014 (4 of 5) | 79.6 → 81.2% / 50.4 → 50.7% | −0.0140 | +0.0003 | −0.0011 | **keep** |
| the same k on 2018..S−1 (sensitivity) | 943 | −0.086 (4 of 5) | −0.94 → −0.69 | −0.008 (4 of 5) | 79.6 → 80.4% / 50.4 → 50.6% | −0.0067 | +0.0003 | −0.0006 | (would keep) |
| M6's third shape: k per step, reference league, 2018..S−1 (M6's table) | 943 | −0.102 (4 of 5) | −0.94 → −0.65 | not measured | — | −0.008 | +0.0004 | — | not kept (a lead) |

Per season (nt1.0): k = 1.022 / 0.918 / 0.912 / 0.833 / 0.822 (2021 → 2025, on 966–1,118 fitting rows across both
scorings), flagged Δ MAE +0.055 / −0.137 / −0.247 / −0.375 / −0.199, bias after −1.18 / +0.14 / −0.88 / −0.40 / +0.27;
per league Δ MAE −0.190 (the dynasty) / −0.171 (Scrubs). The one season it misses (2021) is the one whose k came out
above 1 (fitted on 2018–2020). On the WR board D1's `decide` reads "drop" (no consistent **board** gain: Δ MAE −0.014 is
under D1's 0.05 bar, better in 4 of 5; Δ Spearman +0.0003, better in 3 of 5) and **not "hurts"** — rule (2) passes.
All three parts of the rule pass: **kept, `MODEL_VERSION` v3.3**.

**In production** (`calibration._new_team_scale_rows`, called by `line_scales` after the cold-start blend; the same
`blend_lines` hook, so `ops.projection_lines`, `ops.projections`, `ops.projection_ranges` and every on-demand price of
the line agree to the cent): k fitted on `ops.calibration_oof` (the 3 seasons before; the house leagues' rows pooled),
on the clone **k = 0.7946 on 1,118 fitting rows for 2026** — the harness's own 2023–2025 rows give the same 0.7946 on
1,118 rows. A cold start is never also scaled. **The flag looks ahead one game a week** (`new_team_ahead`): the harness
flagged a row by the games he had actually played with the team before that week, so a future week adds his projected
games before it (his own earlier rows past the newest played week) — a WR with 2 games for his new team is scaled for
his next game only, not for the rest of the season (without it the 2026 board would scale 507 player-weeks of weeks 5–18 instead of
34). Switches: `LEAGUE_LAB_COLD_START=0` turns the whole line blend off (v3.0's lines); `LEAGUE_LAB_NEW_TEAM_SCALE=0`
only this part (v3.2). Frozen weeks never move. `backtest-v2` under v3.3 measures the model without either line blend
(as under v3.2): the About page's backtest numbers are the model's, the blends are measured here.

**The 2026 board** (the clone `league_lab_il3`, a full `project` with the default switches after `ensure_oof` built
`ops.calibration_oof` for v3.3, against the board before it — which had no `ops.calibration_oof`, so no cold-start
blend either): "nt1.0 new team WR: k = 0.7946 on 1118 fitting rows (2 scorings pooled), 202 player-weeks" (weeks
1–18; weeks 1–4 kept frozen). **34 WR lines move in weeks 5–18** (20 players: weeks 5 / 6 / 7 = 19 / 13 / 2 — each
until his third game with the team), every component × 0.7946 to 1.1e-16; house rows: the dynasty −1.01 a row on
average (−0.57 to −2.11), Scrubs −0.84 (−0.48 to −1.69). The biggest, week 5: A.J. Brown (NE, 1 game) 10.24 → 8.13
in the dynasty / 8.23 → 6.54 in Scrubs, Michael Pittman (PIT, 1 game) 9.84 → 7.82 / 7.94 → 6.31, Jauan Jennings (MIN)
6.45 → 5.13. Rostered in week 5: A.J. Brown (unplayable on both), Pittman, Jennings and Marquise Brown (bench) — no
week-5 starter is scaled. The same run's cold-start blend moves 1,014 lines (M6's count); frozen weeks 1–4 moved 0.

### v3.4: the quarterback weak spot (IP-1, Wave I-P, 2026-10-07; pt1.0 kept, `LEAGUE_LAB_QB_PASS_TD` **on**; rt1.0 and st1.0 dropped; `scripts/analysis/ip1_qb_diagnosis.py`, `ip1_qb_candidates.py`)

The home and About said: "quarterbacks are our weak spot: 6.5 points off on average, against 5.4 in past seasons"
(tight ends 3.5 against 3.0). Both numbers come from `mart_projection_drift` for the reference league (half PPR,
4-point passing TD): the season's complete weeks (2026 weeks 1–3; week 4 is still being played in this database, 15 of
16 games) against the backtest's mean over 2021–2025. Reproduced from the rows: `scripts/analysis/ip1_qb_diagnosis.py`
(read only; the walk-forward rows are the component models of `fit_position` trained on 2016..S−1, v2.0 and v3.0
inputs; their season means equal `ops.projection_backtest`'s to ±0.01, single weeks to ±0.21 — the stored record is
an older run on an older build of the features).

**1. The comparison was v2.0 against v3.0.** 2026 weeks 1–3 were projected by **v2.0** (the refit of 2026-09-29, after
those games; v3.0 shipped on 2026-10-01 and made week 4 on). The mart joined the backtest of the season's newest
`model_version` — v3.0, because week 4's rows exist — so the 6.5 (v2.0) sat beside **v3.0's** 5.4 (fixed below: § "The drift sets each week against its own model"). v3.0's main gain
was exactly at quarterback (MAE −0.52 in the backtest: "is he the projected starter?"). v2.0's own backtest is 5.86.

**2. Is 6.5 a signal?** Played, rankable QBs (the drift's scope), the reference league's scoring; interval = 95%,
resampling whole players (all his weeks together), 4,000 draws:

| Rows | player-weeks | MAE | 95% interval | by week |
|---|---|---|---|---|
| **2026 wk 1–3, the board as scored (v2.0)** | 112 | **6.52** | 5.56–7.51 | 6.72 / 6.50 / 6.35 |
| v2.0 inputs, wk 1–3 of 2021 / 2022 / 2023 / 2024 / 2025 | 116 / 109 / 115 / 118 / 117 | 6.42 / 5.62 / 5.80 / 5.63 / 6.42 | 5.73–7.18 … 5.61–7.12 | |
| v2.0 inputs, every week of 2021 / … / 2025 | 671 / 638 / 680 / 664 / 677 | 5.93 / 5.51 / 5.86 / 5.95 / 6.05 | | |
| v3.0 inputs, wk 1–3 of 2021 / … / 2025 | the same | 5.57 / 5.08 / 5.21 / 4.97 / 5.53 | 4.87–6.26 … 4.76–6.20 | |
| v3.0 inputs, every week of 2021 / … / 2025 | the same | 5.42 / 5.20 / 5.27 / 5.74 / 5.41 | | |
| 2026 wk 1–3, v3.0 inputs refit now (what v3.0 would have said) | 112 | 6.18 | 5.28–7.15 | 6.49 / 6.18 / 5.87 |
| 2026 wk 4, the board frozen at kickoff (v3.0; 15 of 16 games) | 32 | 4.37 | | |

* 2026 against v2.0's own weeks 1–3 of 2021–2025 (pooled): **+0.54 points (95% −0.45 to +1.62)** — not
  distinguishable; 6.52 is just above the range of v2.0's first three weeks (5.62–6.42; 2021 and 2025 were 6.42).
* 2026 (refit with v3.0's inputs) against v3.0's weeks 1–3: +0.91 (−0.12 to +1.99) — not distinguishable at 95%
  either (2026 worse in 96% of draws). Against the 5.4 the home printed, the v2.0 board is +1.26 (+0.28 to +2.32): a
  difference made mostly by the model change, not by 2026.
* Early weeks are not worse at QB under v3.0 (weeks 1–3 pooled 5.27 against 5.41 every week); slightly under v2.0
  (5.98 against 5.88). Three weeks are about 112 quarterback-games: the interval on one 3-week MAE is ±1 point.

**3. By component** (points of the reference scoring; "if exact" = the line's MAE with that one component replaced
by what happened, the change in brackets — how much of the miss it carries):

| Rows | passing yards: bias / MAE / if exact | passing TDs | interceptions | rushing yards | rushing TDs | the line: bias / MAE |
|---|---|---|---|---|---|---|
| 2026 wk 1–3, the board (v2.0) | −0.31 / 2.65 / 4.80 (−1.72) | +0.55 / 3.76 / 3.76 (−2.77) | +0.04 / 0.61 / (−0.08) | −0.01 / 1.02 / (−0.12) | +0.29 / 1.61 / (−0.58) | +0.56 / 6.52 |
| 2026 wk 1–3, v3.0 refit now | −0.15 / 2.35 / (−1.52) | +0.61 / 3.65 / (−2.58) | +0.01 / 0.60 / (−0.13) | −0.00 / 1.03 / (−0.12) | +0.31 / 1.62 / (−0.59) | +0.76 / 6.18 |
| 2021–2025 wk 1–3, v3.0 | −0.43 / 2.15 / (−1.18) | −0.22 / 3.18 / (−1.90) | +0.05 / 0.66 / (−0.06) | +0.01 / 1.18 / (−0.25) | +0.22 / 1.46 / (−0.50) | −0.36 / 5.27 |
| 2021–2025 every week, v3.0 | −0.12 / 2.25 / (−1.33) | +0.01 / 3.17 / (−2.00) | +0.01 / 0.65 / (−0.03) | −0.11 / 1.17 / (−0.28) | +0.21 / 1.38 / (−0.39) | +0.00 / 5.41 |

Passing touchdowns carry most of every miss (about 2 of the 5.4 points in the backtest, 2.8 of the 6.5 in 2026), then
passing yards. 2026's quarterbacks threw 1.41 touchdowns a game in weeks 1–3 (112 games) against 1.10–1.25 a season in 2021–2025:
the +0.55 is league-wide and three weeks old. **The one bias found in every sample is rushing touchdowns**: +0.21 to
+0.31 points a game too low (actual 0.148–0.168 rushing TDs a game a season, projected 0.102–0.154). Rushing yards are
unbiased. From the play-by-play (2021–2025 starters): scrambles are 13.2 rushing yards a start and designed runs 5.0,
but designed runs score most of the touchdowns (0.12 a start against 0.06): the goal-line sneak, not the scramble.

**4. By kind of quarterback** (2021–2025, v3.0 inputs, bias = actual − projected with a player-resampled 95%
interval; "bias² / MSE" = the share of the kind's squared miss that a constant correction could remove):

| Kind | n | bias | 95% interval | MAE | bias² / MSE | bias by season 2021 / 22 / 23 / 24 / 25 |
|---|---|---|---|---|---|---|
| every QB who played | 3,330 | +0.00 | −0.28 to +0.26 | 5.41 | 0% | |
| started | 2,674 | −0.02 | −0.35 to +0.30 | 5.82 | 0% | |
| came off the bench | 656 | +0.11 | −0.37 to +0.60 | 3.74 | 0% | |
| started, rushing < 15% of his points | 1,412 | +0.03 | −0.46 to +0.48 | 5.70 | 0% | +0.58 / −0.27 / +0.06 / −0.37 / +0.11 |
| started, rushing 15–30% | 735 | +0.05 | −0.56 to +0.64 | 5.75 | 0% | |
| started, rushing ≥ 30% | 417 | −0.31 | −1.02 to +0.38 | 6.52 | 0% | −0.87 / −0.81 / −0.54 / +0.54 / +0.10 |
| started, a new starter (< 8 career starts) | 373 | +0.32 | −0.45 to +1.15 | 5.81 | 0% | +0.58 / −0.78 / +0.94 / −0.14 / +0.50 |
| started, a rookie | 294 | +0.08 | −0.92 to +1.14 | 5.74 | 0% | −0.86 / −1.03 / −0.63 / +1.32 / +1.21 |
| started, a new team (< 3 games with it) | 192 | +0.21 | −0.75 to +1.12 | 5.47 | 0% | +0.36 / −1.11 / +0.55 / −0.52 / +1.91 |
| started, a new head coach this season (stand-in for a new play-caller: the data has no play-caller) | 635 | +0.35 | −0.23 to +0.96 | 5.70 | 0% | −0.04 / +0.44 / +0.63 / −0.27 / +0.99 |

No kind's bias is distinguishable from zero, none explains a measurable share of its own squared miss, and the
signs flip from season to season: **the misses by kind are variance, not bias.** The kinds the brief proposed (a
rushing archetype, a new starter, a rookie, a new team, a play-caller) give a candidate nothing stable to fit; M5
already measured the cold-start prior at QB (the fit kept the model, w = 1). 2026 weeks 1–3 (93 starters) show the
same: every kind's interval spans zero except "rushing < 15%" on the v2.0 board (+1.96, +0.08 to +3.70, n 41), which
v3.0's inputs shrink to +1.35 (−0.54 to +2.98).

**5. Game script** (starters, 2021–2025, v3.0; the team's points minus its implied total): ≥ 7 under −5.89 (n 584),
3–7 under −2.19, within 3 −0.09, 3–7 over +1.95, ≥ 7 over +5.93 (n 621). corr(miss, points − implied total) = 0.60:
**36% of a starter's squared miss is his team scoring more or less than Vegas expected** — known only after the game.
By the implied total known before it: < 20 −0.19, 20–24 +0.03, ≥ 24 +0.05: the projection already uses the line
correctly. 2026 weeks 1–3 have the same shape (≥ 7 under −7.31, ≥ 7 over +8.12).

**6. The three largest 2026 misses** (the board, weeks 1–3):
* **Sam Darnold, week 3 (SEA at WAS): 5.02 projected, 29.66 scored (+24.6).** The model did not know he was starting.
  He left week 1 after 2 passes and missed week 2; v2.0 had no starter input and read his one 2-pass game as his role
  (7.6 attempts projected; he threw 45). v3.0's input would not have saved it: **nflverse's schedule lists Drew Lock as
  Seattle's starter for weeks 3, 4 and 5** (Lock threw no pass in weeks 3–4), so v3.0 refit now gives Darnold 2.89. On
  this database's live board week 5 reads Lock 13.72, Darnold 4.38 (below).
* **Caleb Williams, week 1 (CHI at CAR): 16.88 → 37.26 (+20.4).** 65 rushing yards and 2 rushing TDs against 21 and 0.16
  projected: the rushing-touchdown tail.
* **Jaxson Dart, week 2 (NYG vs LA): 21.03 → 0.80 (−20.2).** He left after 5 passes: unknowable before kickoff.
* Next: Case Keenum week 3 (7.33 → 24.48: v2.0 did not know Williams was out; v3.0's input knew, 14.07), Bryce Young
  week 1 (361 yards, 3 TDs), Kyler Murray week 1 (left after 5 passes).

**7. The starter listing** (`raw.nfl_schedules` home_qb_id / away_qb_id → `int_pn_team_game.starting_qb_id`, the
source of v3.0's strongest QB input, "is he the projected starter?", +1.83 points of error when scrambled). The model
was trained on it as "the QB who started", but nflverse sometimes keeps the **pre-game** projected starter after the
game: team-games whose listed starter threw no pass — 2016–2021: 0 a season; 2022: 4; 2023: 0; **2024: 33** (WAS
weeks 9–13 "Mariota" while Daniels started, IND "Flacco" while Richardson started, TEN, CAR, NYG, NO, CLE, LV, MIA);
2025: 7; **2026 weeks 1–4: 5** (SEA weeks 3–4, CHI week 4 …). So 2024 trained and tested with starters labelled as
backups (v3.0's worst backtest season at QB, 5.74 against 5.20–5.42), and the live board inherits any listing nflverse
does not update.

**8. Tight ends** (one table; no candidate):

| Rows | player-weeks | MAE | 95% interval | receptions: bias / if exact | receiving yards | receiving TDs | the line's bias |
|---|---|---|---|---|---|---|---|
| **2026 wk 1–3, the board (v2.0)** | 234 | **3.51** | 3.05–4.02 | +0.02 / (−0.54) | −0.05 / (−1.29) | **+0.36** / (−1.33) | +0.38 |
| 2026 wk 1–3, v3.0 refit now | 234 | 3.52 | 3.05–4.03 | +0.02 / (−0.54) | −0.03 / (−1.32) | +0.36 / (−1.32) | +0.40 |
| v2.0, wk 1–3 of 2021 / 22 / 23 / 24 / 25 | 204–215 | 3.44 / 2.93 / 2.61 / 2.85 / 2.80 | 3.02–3.88 … 2.45–3.16 | | | | |
| v3.0, wk 1–3 of 2021–2025 (pooled) | 1,032 | 2.94 | | −0.01 / (−0.49) | −0.24 / (−1.21) | −0.17 / (−0.79) | −0.41 |
| v3.0, every week of 2021–2025 | 6,045 | 3.01 | | +0.02 / (−0.46) | −0.08 / (−1.17) | +0.03 / (−0.91) | +0.01 |
| 2026 wk 4, the board frozen at kickoff (v3.0; 15 of 16 games) | 73 | 3.05 | | | | | |

At tight end the gap **is** distinguishable: 2026 minus the weeks 1–3 of 2021–2025 = +0.59 (95% +0.09 to +1.12), the
same under either model's inputs (v2.0 and v3.0 differ by 0.01 at TE, so the v2 / v3 mix-up does not matter here). It
is made of touchdowns: tight ends caught more TDs than projected (+0.36 points a game, where 2021–2025's first weeks
were −0.17), and an exact TD count would cut the miss by 1.33 of 3.51. 2021's first three weeks were as bad (3.44).
Variance in a three-week touchdown count, by every number here; week 4 is back at 3.05.

#### Candidates through the harness

Written down before any candidate number was read (22:25 ET for rt1.0 and st1.0; 22:47 ET for pt1.0, after the first two
had been read — pt1.0 is the brief's third named idea, not a reshaping of either): each walk-forward on 2021–2025, the
production inputs (v3.0's component models: at QB v3.3 is v3.0) as the baseline, both house scorings, judged by
`experiments.decide` on the QB board (the season the paired unit; MAE ≥ 0.05 lower or Spearman ≥ 0.005 higher, in
⌈2·5/3⌉ = 4 of 5 seasons, and not "hurts"). Only what the tables point at:

* **pt1.0 — passing TDs regressed toward the team's implied total** (§ 3: passing TDs carry most of the miss): per
  test season S, least squares **without intercept** over the played QB rows of the 3 seasons before S (production's
  window; the walk-forward rows): actual passing TDs = a × the model's passing TDs + b × (implied team total × the model's
  attempts / 33); clipped at 0; applied to every QB line with an implied total. A mean fit, not an absolute-error fit
  (M6's lesson: a fit on MAE projects the median). a / b = 0.21 / 0.055, 0.12 / 0.058, 0.10 / 0.058, −0.02 / 0.064,
  −0.01 / 0.064 for 2021–2025 (0.035 / 0.064 for 2026, on 2,021 rows): the model's own count gets almost no weight.
* **rt1.0 — QB rushing TDs, a mean-unbiased scale** (§ 3: the one bias in every sample): k_S = Σ actual rushing TDs /
  Σ projected over the played QB rows of the 3 seasons before S, clipped to [0.70, 1.50]; every QB line's rushing TDs ×
  k_S. k = 1.50 (the clip) / 1.50 / 1.50 / 1.41 / 1.26 for 2021–2025 (1.19 for 2026).
* **st1.0 — "is he the starter?" from what happened** (§ 7; dbt var `pn_starter_from_play`, `int_pn_team_game`): a
  played game's starter = the listed QB if he threw a pass for the team, else the team's QB with the most attempts (any
  listed position: Taysom Hill started at QB listed as a TE — the first build filtered on position and mislabelled
  him; fixed before the run below, the first run read Δ MAE −0.018, drop); an unplayed game's = the listing, unless it
  repeats a listing the team's newest played game contradicted, then that game's real starter. Training rows read the
  corrected history; the test season keeps the stored listing with that guard applied (what a board before kickoff
  could have known). Also judged by M6's flagged-row rule (flagged = test rows whose input moved: MAE ≥ 0.05 lower on
  average and in 4 of 5 seasons).

| Candidate | Δ MAE board, by season 2021 / 22 / 23 / 24 / 25 | Δ MAE (seasons better, of 5) | Δ Spearman (seasons better) | bias before → after | flagged rows | decision |
|---|---|---|---|---|---|---|
| **pt1.0 passing TDs toward the implied total** | **−0.126 / −0.059 / −0.081 / −0.065 / −0.046** | **−0.076 (5)** | **+0.0145 (5)** | board +0.22 → +0.14; passing TDs +0.01 → −0.06 | every QB row with an implied total (all of 2021–2025) | **keep** |
| rt1.0 rushing-TD scale | +0.047 / +0.054 / +0.033 / +0.031 / +0.016 | +0.036 (0) | −0.0018 (2) | board +0.22 → −0.10; rushing TDs +0.21 → −0.11 | every QB row | **drop** (worse in every season) |
| st1.0 starter from what happened | +0.000 / +0.004 / +0.036 / −0.151 / −0.017 | −0.026 (2) | +0.0025 (2) | board +0.22 → +0.23 | 0 / 1 / 0 / 21 / 6 player-weeks a scoring: Δ — / +2.47 / — / **−4.40** / +0.96; lower in 1 of 5 | **drop** |

MAE here is the two house scorings averaged (the dynasty prices a passing TD at 6), so it is above the reference
league's 5.4. pt1.0 by league: the reference league 5.407 → 5.350, the dynasty 7.586 → 7.492; by role: projected starters
(≥ 20 attempts, 2,672 player-weeks a scoring) 7.07 → 6.98, the rest (658) 4.20 → 4.22. On 2026 weeks 1–3 refit with
v3.0's inputs (information, not judged): 7.46 → 7.43. Spearman per season +0.026 / +0.019 / +0.011 / +0.007 / +0.010.
The ranges are not part of the rule (D1); reported on 2023–2025 the production way (`fit_position` per season, the new
line ranged by the same quantile models through `predict_position(..., lines=)`; `ip1_qb_candidates.py pt-ranges`):
the 80% interval score is unchanged (the reference league −0.0027, the dynasty +0.0016), the 50% one sharper (−0.010 /
−0.016), coverage 80% 0.757 → 0.757 / 0.756 → 0.762, coverage 50% within 0.012 of before in every season.

rt1.0 removes the bias and costs accuracy every season: the board is graded on the absolute miss, which the median
minimises, and a quarterback's rushing-TD count is a skewed count — raising every mean moves most QBs away from what they
score. st1.0 is a large gain where the listing was stale (2024: the flagged rows' miss 11.47 → 7.07; the season −0.15)
and a loss elsewhere: the guard reads the right starter in 17 of the 26 played team-games where it fires in 2022–2025
(WAS 2024 weeks 10–13, TEN 11–14, CAR 12–14 …) and the wrong one in 9 — a listed starter who missed a game hurt and then
returned (PIT 2022 week 16 Pickett, WAS 2025 weeks 5 and 9 Daniels, IND 2024 weeks 9 and 17 Flacco …) — and the corrected
training labels move 2023 by +0.04. **pt1.0 is kept; rt1.0 and st1.0 are dropped.** st1.0's dbt switch ships off
(default false: the schedule's listing exactly as before — the rebuild with it off reproduced every QB input of
`mart_player_week_features` cell for cell; `assert_starter_from_play` checks the correction against the play data when
it is on). Seed rows: none (the harness rows live in the scripts' output, not `feature_experiments.csv`).

#### v3.4 in production (pt1.0; `calibration.pass_td_lines`, `LEAGUE_LAB_QB_PASS_TD`, **on**; `MODEL_VERSION` v3.4)

* **Where.** `projections.project` calls `calibration.pass_td_lines` right after the models predict and before M6's
  `blend_lines` (QB only, so the two never meet a line twice): it fits (a, b) on `pass_td_fit_rows` — the 3 seasons before
  the projected one, each projected by the production QB component models fitted on the seasons before it (the harness's
  rows; 3 QB component fits, about 10–30 s) — replaces each QB line's passing TDs where the week has an implied total,
  and prices and ranges the new line with the same models (`predict_position(..., lines=)`, the frozen-line path). So
  `ops.projection_lines`, `ops.projections`, `ops.projection_ranges` and every on-demand price of the line are one number
  (`tests/test_ip1_pass_td.py`: house rows = the request side's price of the NFL-wide line, bit for bit, flat and at the
  odds). Weeks without an implied total (more than about a week out: 2026 weeks 6–18) keep the model's count, as the
  harness never saw such a row.
* **The switch.** `LEAGUE_LAB_QB_PASS_TD`: unset or empty = on (`PASS_TD_DEFAULT`, the harness's verdict); `0` gives
  v3.3's lines. Under 300 fitting rows: the identity. `LAST_PASS_TD` keeps the run's a, b, rows and lines moved (logged).
* **Scenarios** (`signals.scenarios` refits the models, so its base is the model's line): `rescale_to_stored` now moves
  the larger role component by component (M6 scaled every component by one k, which is the same thing for a cold start),
  so a QB's base is the stored line and his larger role's passing TDs follow by the same ratio — the "points gain" stays
  the role's, not pt1.0's. "Why this number" prices the stored line, so its pieces carry the new passing TDs.
* **The nightly.** Nothing new to run: the fit is inside `project`, from the training frame it already loads; no table.
  The version bump makes the existing `calibration-oof` step (`ensure_oof`) rebuild `ops.calibration_oof` once for v3.4
  (M6: about 2–3 CPU-minutes alone) and `project` recompute the importance once (U-15). `backtest-v2` under v3.4
  measures the model without the line blends, as under v3.2 / v3.3 (its v3.0 numbers); pt1.0 is measured here.
* **The 2026 board** (this database, the production QB fit with the switch off and on, `predict_position` real): a =
  0.035, b = 0.0637 on 2,021 fitting rows (2023–2025); 465 QB lines have an implied total (weeks 1–5); weeks 1–4 are frozen
  (B5) and keep their rows, so **week 5 is what moves**. Week 5, the reference league: Josh Allen 20.67 → 21.87 (passing
  TDs 1.15 → 1.45: his history puts his touchdowns on the ground), Dak Prescott 22.17 → 20.95 (2.33 → 2.02), Jared Goff
  21.39 → 20.24, Matthew Stafford 20.88 → 20.07, Drake Maye 20.14 → 18.99; the week's order against the switch off,
  rank correlation 0.98 (dynasty 0.97). A full `project` on this database (12 min on the shared box; "pt1.0 QB passing
  TDs: a = 0.035 … b = 0.0637 … on 2021 fitting rows (2023-2025); 465 QB lines moved"): week 5's QB rows carry v3.4 and
  equal the isolated run to the cent; frozen weeks 1–4 moved 0 cells (4,856 house rows, 2,396 lines); the nightly's
  projection-marts selection with `assert_house_projections_are_the_nfl_wide_rows`, `assert_projection_ranges_price_the_lines`
  and the two freeze tests: PASS 147, WARN 0.

#### The drift sets each week against its own model (`mart_projection_drift`)

The view joined the backtest of the season's newest `model_version`. 2026's complete weeks 1–3 are v2.0's, so at QB the
reference league read 6.52 against v3.0's 5.41. It now sets each complete week against the backtest of the model that
made it — the newest backtested version at or before the week's own (v3.3 / v3.4 add line blends `backtest-v2` does
not run: v3.0's numbers) — averaged over the complete weeks like the season's own numbers; before the first complete
week, the newest backtested version at or before the board's. The reference league now reads QB 6.52 against **5.86**,
TE 3.51 against 3.01, RB 4.18 / 4.28, WR 4.15 / 4.07 (the dynasty QB 9.22 / 8.16). Without it, the first complete
v3.3 or v3.4 week would also have emptied the backtest columns on a database whose `ops.projection_backtest` has no rows
of that version (this one has v2.0 and v3.0 only). Versions compare by their numbers (`version_key`, IP-1 fix round 2; the review's L4): as text 'v3.10'
sorts before 'v3.9', so the drift's "newest version at or before" and `mart_projection_backtest.is_current` would have
read the wrong model at v3.10; `dbt/tests/assert_model_versions_compare_by_number.sql` pins v3.9 < v3.10.

**What the home says** (IP-1 fix round, `web/src/components/home/home.ts` `gradeRows` / `gradeLead`, a marked block; About's
grade row already carries the weeks behind each miss, `season.weeks_scored`, and the same model's seasons, `by_season`):
under six complete weeks a position more than 10% above its past is "unclear" and the lead reads *"Through week 3,
quarterbacks are where our projections miss most against past seasons: 6.5 points per game, against 5.9 for the same
model in past seasons — too few weeks to call that a difference."* From six weeks on a difference is called only above
every past season of the same model and more than 10% over its backtest ("… more than in any of them (5.2 to 5.7)").
"Weak spot" is never said. Words: docs/WORDS.md § "How the projections have done, honestly". Once week 4 is complete the
season mean at QB is about 6.0 against 5.75 (the weeks' own models): within 10%, "about as much as in past seasons".

**The starter listing, live** (not a model change; the PO's call): this database's week-5 board projects Drew Lock as
Seattle's starter (13.72, reference scoring) and Sam Darnold at 4.38, because the schedule still lists Lock; Darnold
threw 45 and 22 passes in weeks 3–4 and Lock none. st1.0's guard would read Darnold for SEA and Tyson Bagent for CHI
(listed Keenum, who threw no pass in week 4) — it is measured and dropped on 2021–2025 because it also misfires on a
returning starter, so it is not switched on here.


#### st1.1: the listed starter unless the evidence says it is stale (IP-1 fix round; dbt var `pn_starter_stale_rule`, **off**: it failed its rule)

**What kind of rule.** st1.1 is not a model candidate: it decides which quarterback the projection treats as the
starter — a fact the listing gets right or wrong — so it is judged on identification accuracy, and the harness only
checks that it does no harm to the board (ΔMAE ≤ +0.01), not that it clears the −0.05 keep bar a model change must. A
model candidate changes how a known input becomes points and must make the points better; a data rule must get the
input right and cost nothing.

**The rule** (written down before it was built, 23:49 ET; `int_pn_team_game`, `scripts/analysis/ip1_starter_rule.py`).
Week W's pick is Q instead of the listing L only when, in the team's two newest played games of the season before W
(g1 newer, g2): the schedule listed L for g1 too; L took no dropback in either (`fct_play`: a dropback, not a no-play;
passer, else the scrambler); the same QB Q led the team's dropbacks in both; and L was available in both — on the team's
weekly roster as ACT (not inactive, reserve, cut or practice squad) and not Out or Doubtful on that week's injury
report, so a hurt starter coming back keeps his listing. As-of inputs: W's listing; for g1 and g2 only their listings,
dropbacks, weekly rosters and injury reports. Nothing from W's game, report or roster. Truth: the dropback leader of W.
A stale listing is one whose QB took no dropback in W; one whose QB took some and lost the lead is an in-game change
(no rule before kickoff can see it; reported apart). To ship: (a) it fixes ≥ 60% of the stale listings, (b) it breaks
at most one right listing for every six it fixes, (c) the QB board's pooled MAE (2021–2025 walk-forward, the features
rebuilt under the rule for training and test, both house scorings) changes by ≤ +0.01.

**The confusion table** (played team-weeks 2022 – 2026 week 4 where the listing missed the dropback leader or the pick
moved):

| Season | fixed | still wrong | newly broken | in-game change (kept) | stale listings |
|---|---|---|---|---|---|
| 2022 | 0 | 4 | 0 | 12 | 4 |
| 2023 | 0 | 0 | 0 | 17 | 0 |
| 2024 | 11 | 22 | 2 | 16 | 33 |
| 2025 | 0 | 7 | 1 | 17 | 7 |
| 2026 (wk 1–4) | 0 | 5 | 0 | 4 | 5 |
| **all** | **11** | **38** | **3** | 66 | 49 |

(a) 11 of 49 = **22%** (needs 60%): **fail**. (b) 3 broken against 11 fixed (allowed 1.8): **fail**. (c) the QB board
−0.020 pooled over 3,330 QB player-weeks a scoring (by season 0 / 0 / 0 / −0.122 / +0.011): passes. **It does not
ship**; the var stays off (default false; off, `int_pn_team_game` reads none of st1.1's work and every QB input is the
same as before, checked cell for cell). Why it fails: most stale listings are single games or the first one or two
weeks of a run (2022's four, 2025's seven, SEA's weeks 3–4 of 2026), which a rule needing a repeated listing and two
games of evidence cannot reach; it fixed the long runs (WAS 2024 weeks 10–13, TEN 12–14, CAR 12–14, IND 13). The three
it broke were benchings the listing had caught up with (IND 2024 weeks 9 and 17 Flacco, NYJ 2025 week 12 Taylor). On
this database it would change one week-5 starter: Seattle, Drew Lock → Sam Darnold (week 4: Darnold 26 dropbacks, Lock 0
and active; week 3: Darnold 46, Lock 0 and active).

**The smallest honest alternative for the screen** (described, not built): **"starter unclear"**. When a team's listed
QB took no dropback in its newest played game while another QB led it, both quarterbacks are marked "Starter unclear"
on Rankings, the card and the pane, both are left out of the tiers, and their numbers stay as projected, with one line:
"Seattle lists Drew Lock; Sam Darnold took every dropback last week. Until the listing changes, both are left out of
the tiers." Measured as it would have fired (as of each week, 2022 – 2026 week 4): 46 / 33 / 48 / 37 / 5 team-weeks
(about two a week); it marks 32 of the 49 stale listings (65%) and 137 team-weeks whose listing was not stale — a
label and a missing tier line, never a changed number. Data: the listing
(`int_pn_team_game.listed_qb_id`, or the schedule) and the newest played game's dropback leader (`fct_play`), both
already in the database; the API would add one boolean per QB row (`starter_unclear`) to the rankings / board frames.
2026 week 5 here: Chicago, Seattle, Washington.

#### Starter unclear — the flag, built (su1.0, IP-1 fix round 2; `api/league_lab_api/starters.py` `unclear(season, week)`)

**The trigger** (the alternative above, unchanged): both quarterbacks of a team are flagged for week W when the
schedule's listed starter for W took no dropback in the team's newest played game of the season before W while another
quarterback led that game's dropbacks. As of the week: only games with `week < W`; W's own game never counts (2026 week 4
flags Seattle from week 3 and not Chicago, whose own week-4 game had Keenum take no dropback). **A label, never a
number**: the projection's "is he the starter?" input reads the schedule's listing, so the listed quarterback is
projected as the starter and the other as his backup, and the sentence says so.

**What it is worth** (the same trigger on the same data as the module reads it, played team-weeks 2022 – 2026 week 4,
re-measured through `unclear()` itself): 169 flags over 76 weeks, **about 2 team-weeks a week** (46 / 33 / 48 / 37 / 5 by
season); it marks **32 of the 49 listings that turned out stale** (the listed QB did not drop back in the game itself);
**137 of its 169 flags were not stale** — the listed quarterback did play in the game itself. So
the words say "unclear", never "wrong".

**What it reads** — only `analytics` relations the API's read-only role reads on the hosted copy, no new relation:
`dim_game` (the listed starters `home_qb_id` / `away_qb_id`; the season-week's games), `fct_player_game` (`dropbacks` per
player-game — pass attempts, sacks and scrambles — and `played`, which marks a team's game as played), `dim_player`
(names). A missing relation, a week outside 1–22 or any failed read gives `{}` (never an error: a label must not cost a
screen); a week whose starters nflverse has not listed yet gives `{}`. Cached per (season, week) in the memo region
`starters` (≤ 32 entries of a few KB, 10 minutes). `api/tests/test_ip1_starters.py`.

**2026 week 5** (this database): Chicago (listed Case Keenum; Tyson Bagent led week 4's dropbacks), Seattle (Drew Lock;
Sam Darnold), Washington (Jayden Daniels; Athan Kaliakmanis). Seattle's sentence: "Starter unclear: Seattle lists Drew
Lock as the starter, but he did not drop back once in week 4; Sam Darnold took most of the dropbacks. Our projections
assume the listing: Lock as the starter, Darnold as his backup."

### v3.5: rest-of-season quarterbacks (IQ-1, hotfix, 2026-10-07; `scripts/analysis/iq1_horizon.py`)

**The keep rule, written at 16:52 ET on 2026-10-07, before any candidate's number was read.** The horizon evaluation
(`iq1_horizon.py horizon`): seasons 2021–2025, one fit per season and position (2016..S−1, production inputs); as of
weeks W = 3, 5, 7, 9 the market week W+1 as the mart builds it and the later weeks W+2 … W+8 as the nightly builds a
future week (the player's history as of W, the future opponent's points allowed as of W, home / away, the week number,
no betting line, no injury report, the personnel of the team's newest played game — the `last_start` rule); scored
against what happened, per season × W × week × position with ≥ 8 players who played, both house scorings; "pooled 2–8"
= the mean over those cells with horizon 2–8. A candidate (or a combination named here) is **kept** when: its QB pooled
2–8 MAE is lower than the base's in at least 4 of the 5 seasons, **and** its QB pooled 2–8 Spearman (mean over the
seasons) is not lower, **and** RB, WR and TE pooled 2–8 MAE (mean over the seasons) are each not worse by more than
0.01. The market week (horizon 1) must not change unless the candidate says it touches it. Candidates, each defined in
the script before the run: **a** a future week's implied total and game total = the team's own mean over its games so
far this season, shrunk toward the league's mean by 3 games (the spread follows); **b** the future opponent's points
allowed shrunk toward the league average by 4 games; **c** the market week's betting-line effect (its projection
minus the same row without the line) added to the player's later weeks; **d** the personnel inputs of the market week
(the schedule's listed starter for it) carried into the later weeks instead of the newest played game's; and the
combinations **ad** and **abd**. If several pass, the one with the largest QB pooled MAE gain ships.

**What was wrong.** The live rest-of-season QB list (Half PPR, weeks 5–18) had Kyler Murray 2nd and Malik Willis 3rd,
Lamar Jackson 18th, Joe Burrow 17th; among the top 24 by the market-week (week-5) projection the correlation with the
mean of weeks 6–18 was QB 0.15 against RB 0.90 / WR 0.94 / TE 0.86. Nothing had ever graded a projection made more than
one week ahead.

**Diagnosis** (`iq1_horizon.py diagnose`: 2026 as of week 5, the production QB component models; each group of a later
week's inputs replaced by the player's own week-5 values; top 24 by the stored week-5 projection, rank correlation with
the later weeks' mean):

| Later weeks as | rank corr. with week 5 (stored) | with week 5 (model, before pt1.0) | mean later − week 5 | sd |
|---|---|---|---|---|
| the mart's rows (v3.4) | 0.44 | 0.42 | −1.52 | 2.69 |
| … with week 5's betting line | **0.78** | **0.85** | −0.84 | 2.10 |
| … with week 5's opponent | 0.51 | 0.53 | −1.54 | 2.65 |
| … with week 5's personnel (`pn_qb_*`) | 0.53 | 0.50 | −1.14 | 1.91 |
| … with week 5's injury report | 0.44 | 0.42 | −1.52 | 2.69 |
| … with week 5's week number | 0.48 | 0.45 | −1.11 | 2.71 |
| … with week 5's line and opponent | 0.79 | 0.87 | −0.80 | 2.11 |
| … with every week-5 input (control) | 0.94 | 1.00 | 0 | 0 |

* **The betting line re-orders the list.** A later week has none (`implied_team_total`, `spread_line`, `total_line`
  NULL; the `f_implied_total` 22.0 the PO saw is the OLS baseline's input, not v3's). The component models never saw a
  NULL line in training (every row has one), so at every split it takes the same branch: a QB's team loses its level
  (Allen 20.7 → 16.8–17.4, Willis 15.8 → 17–19). Alone it lifts the rank correlation from 0.42 to 0.85.
* **The personnel compresses one QB at a time**: a later week reads the newest played game's starter (`last_start`), not
  the schedule's listing for the market week — Jayden Daniels (listed for week 5 after missing week 4) was projected as a
  backup for weeks 6–18 (7.2 a game).
* **The opponent** (an unshrunk 4-game points-allowed: Murray at DET +10.8) and the week number move it a little; the
  injury report not at all. **The market-week-only steps**: pt1.0 changes the week-5 order a little (stored vs model
  0.94); the cold-start and new-team scales do not touch QBs.
* A trap found on the way (`iq1_horizon.predict`): `projections._matrix` turns a column that is NULL in the whole batch
  into 0; the nightly's batch is the whole season (the market week has a line), so it never fired there, but a batch of
  later weeks alone would read "no line" as an implied total of 0.

**The horizon evaluation** (`iq1_horizon.py horizon`; the rule above; 1,280 season × week × position × league cells; QB
10,526 player-weeks a scoring; the market week = horizon 1). Base = the nightly's later weeks before v3.5:

| Horizon | QB MAE | QB Spearman | RB MAE / Spearman | WR | TE |
|---|---|---|---|---|---|
| 1 (the market week) | 6.44 | 0.587 | 4.52 / 0.686 | 4.44 / 0.618 | 3.25 / 0.599 |
| 2 | 7.52 | 0.495 | 4.76 / 0.650 | 4.45 / 0.601 | 3.42 / 0.555 |
| 4 | 7.61 | 0.429 | 4.62 / 0.653 | 4.53 / 0.569 | 3.40 / 0.547 |
| 6 | 8.04 | 0.403 | 4.63 / 0.641 | 4.68 / 0.552 | 3.55 / 0.517 |
| 8 | 8.26 | 0.392 | 4.76 / 0.612 | 4.77 / 0.543 | 3.52 / 0.514 |
| pooled 2–8 | **7.74** | **0.436** | 4.71 / 0.633 | 4.61 / 0.568 | 3.42 / 0.540 |

A QB projection one week out misses by 6.4; two to eight weeks out by 7.7, and its order holds 0.44 against the
market week's 0.59. At RB / WR / TE the loss is small (MAE +0.2, Spearman −0.05). K was not run (its model, kd1.0, is
separate; its top-24 correlation is 0.48 and unchanged here).

**Candidates** (pooled horizons 2–8 against base; seasons 2021 / 22 / 23 / 24 / 25):

| Candidate | QB Δ MAE by season | QB Δ MAE (seasons lower) | QB Δ Spearman | RB / WR / TE Δ MAE | decision |
|---|---|---|---|---|---|
| a. line from the team's season | +0.011 / −0.133 / −0.076 / −0.018 / +0.005 | −0.042 (3) | +0.026 | −0.008 / −0.012 / −0.007 | drop (3 of 5) |
| b. opponent shrunk by 4 games | +0.003 / +0.022 / +0.022 / −0.007 / +0.016 | +0.011 (1) | −0.003 | −0.005 / +0.001 / −0.013 | drop |
| c. the market week's line effect carried | −0.032 / −0.113 / −0.068 / +0.068 / +0.160 | +0.003 (3) | +0.026 | −0.003 / −0.026 / −0.015 | drop |
| d. the market week's personnel carried | −0.143 / −0.001 / −0.110 / −0.197 / −0.264 | −0.143 (5) | +0.014 | 0 / 0 / 0 | passes |
| **ad** | **−0.139 / −0.123 / −0.198 / −0.199 / −0.259** | **−0.183 (5)** | **+0.038** | −0.008 / −0.012 / −0.007 | **passes, ships** (largest gain) |
| abd | −0.150 / −0.122 / −0.184 / −0.201 / −0.246 | −0.181 (5) | +0.039 | −0.013 / −0.012 / −0.020 | passes |

With ad the QB pooled 2–8 is MAE 7.56 (from 7.74) and Spearman 0.473 (from 0.436); by horizon 2 / 4 / 6 / 8: MAE 7.21 /
7.44 / 7.89 / 8.07, Spearman 0.536 / 0.478 / 0.442 / 0.440. **It closes part of the gap, not all of it**: of the 1.30
points a QB loses between one week out and two-to-eight weeks out it recovers 0.18, of the Spearman 0.15 it recovers
0.04. The rest is what a model without that week's line and injury news can know. The stability the guard reads (top 24
by the market week, rank correlation with the later weeks' mean, 20 season × week cells, `iq1_horizon.py stability`):
QB 0.67 (lowest 0.44) → **0.79 (lowest 0.59)**, RB 0.83 → 0.88, WR 0.87 → 0.89, TE 0.85 → 0.88. A caveat: in history
the market week's listed starter is mostly the real one (nflverse corrects a played game's listing), so d is measured
with a listing a little better than the live one.

**In production** (`calibration.future_inputs`, called by `projections.project` on the season's rows before anything
is predicted; `LEAGUE_LAB_FUTURE_INPUTS`, unset = on, `0` = v3.4's later weeks; `MODEL_VERSION` **v3.5**, fi1.0):
every unplayed week without a line gets the team's own mean implied total and game total over its games so far,
shrunk toward the league's by 3 games (the spread follows, the home team's view, as the frame keeps it); every week
after the market week gets the player's market-week personnel inputs. Played weeks are never touched; the market week
only while the books have posted no line for it. `implied_imputed` marks the imputed rows and pt1.0 skips them (it
was measured on real lines). The scenarios (`signals`) refit on the same target rows (base = stored to 0.00e+00 on 130
rows).

**The 2026 board** (`league_lab_im1`, a full `project`, v3.4 → v3.5): weeks 1–4 frozen, **0 of 4,856 house rows' cells
changed**; week 5 (the market week, lines posted) **0 cells changed**; weeks 5–18 now carry v3.5. 7,349 later-week
rows got a line, 240 a different personnel input. Top 24 by week 5, correlation (Pearson / rank) with the weeks 6–18
mean, reference league: QB **0.15 / 0.44 → 0.60 / 0.60**, RB 0.90 / 0.92 → 0.93 / 0.94, WR 0.94 / 0.93 → 0.97 / 0.95, TE
0.86 / 0.77 → 0.92 / 0.85; K 0.48 and DEF 0.41 unchanged (kd1.0, not touched). Rest of season, Half PPR: Allen #5 → #3
(225.6 → 241.6), Lamar Jackson #20 → #8, Joe Burrow #19 → #10, Malik Willis #4 → #13, Jayden Daniels #33 → #21 (104 →
202); **Kyler Murray stays #4** (238.7 → 238.3): his week-5 projection is already a starter's 17.4 and his later weeks
run 17–20 — the model's own view of him, not the missing line, and nothing here changes it. The nightly's
projection-marts selection with the guard: PASS 148.

**The guard** (`dbt/tests/assert_rest_of_season_follows_the_market_week.sql`, severity warn): among the top 24 at each
position by the market-week projection (reference league), the rank correlation with the later weeks' mean must be at
least 0.55 at QB and 0.65 at RB / WR / TE (below every v3.5 cell of the study). The v3.4 board read 0.44 at QB: it
would have warned; the v3.5 board reads 0.60.

**What the first nightly does once because of v3.5**: `backtests` runs `backtest-v2` (no rows for v3.5; it measures the
model on the market week, which v3.5 does not change: v3.0's numbers again), `calibration-oof` rebuilds
`ops.calibration_oof` for v3.5 (about 2–3 CPU-minutes), `project` recomputes the importance once (as for v3.4). No new
table, no new step, no `scripts/nightly.sh` line.


### v3.6: the quarterback model reads the quarterback (IQ-3, Wave I-Q, 2026-10-07; `scripts/analysis/iq3_qb.py`)

**The scope.** The 1-week QB board: seasons 2021–2025, every week, every QB row that played with its 12 outcomes known
(weeks with ≥ 8), scored per league × season × week, the season the mean of its weeks, both house scorings (Half PPR
"League of Scrubs" and the dynasty) averaged unless a table says "reference". The horizon study: `iq1_horizon.py`'s
rows (as of W = 3, 5, 7, 9; later weeks built as the nightly builds them, with v3.5's inputs), pooled over horizons
2–8. Every model is the production QB component models fitted on 2016..S−1 (`iq3_qb.py cache`, 9 fits, 2017–2025);
every weight below is fitted on the 3 seasons before the scored one.

**The baselines** (`iq3_qb.py baselines`). **B0** = v3.5 (the component lines; pt1.0's passing TDs where the week has a
real line). **M** = the same model without pt1.0. **B1** = a naive player baseline: his points per game this season and
last (the per-game stat lines priced in the scoring), shrunk by games toward the starters' mean — (g·this + λ·g_prev·last
+ k·prior) / (g + λ·g_prev + k), λ and k fitted. **B1r** = B1 with the prior of his listed role (the starters' mean for
the week's listed starter, the other QBs' who played for the rest: without it a backup with two relief games is priced
as a starter). **B2** = B1r with the opponent (points allowed to QBs against the league average) and the implied total
where there is a real one (least squares).

| season | B0 1 wk MAE | ρ | M MAE | ρ | B1 MAE | ρ | B1r MAE | ρ | B2 MAE | ρ |
|---|---|---|---|---|---|---|---|---|---|---|
| 2021 | 6.499 | 0.605 | 6.625 | 0.579 | 7.861 | 0.473 | 6.636 | 0.581 | 6.557 | 0.597 |
| 2022 | 6.168 | 0.593 | 6.228 | 0.575 | 7.105 | 0.470 | 6.520 | 0.537 | 6.260 | 0.583 |
| 2023 | 6.264 | 0.608 | 6.345 | 0.597 | 7.522 | 0.474 | 6.527 | 0.567 | 6.401 | 0.598 |
| 2024 | 6.779 | 0.573 | 6.844 | 0.565 | 7.731 | 0.454 | 6.908 | 0.538 | 6.858 | 0.554 |
| 2025 | 6.394 | 0.602 | 6.441 | 0.592 | 8.110 | 0.400 | 6.992 | 0.523 | 6.909 | 0.542 |
| **mean** | **6.421** | **0.596** | 6.497 | 0.582 | 7.666 | 0.454 | 6.717 | 0.549 | 6.597 | 0.575 |

| season | B0 2–8 wks MAE | ρ | B1 MAE | ρ | B1r MAE | ρ | B2 MAE | ρ |
|---|---|---|---|---|---|---|---|---|
| 2021 | 7.718 | 0.440 | 8.059 | 0.466 | 7.355 | 0.515 | 7.370 | 0.520 |
| 2022 | 7.202 | 0.510 | 7.247 | 0.429 | 6.966 | 0.527 | 6.999 | 0.535 |
| 2023 | 7.404 | 0.519 | 7.641 | 0.460 | 7.382 | 0.517 | 7.388 | 0.522 |
| 2024 | 7.624 | 0.479 | 8.177 | 0.368 | 7.640 | 0.470 | 7.678 | 0.477 |
| 2025 | 7.850 | 0.417 | 8.623 | 0.354 | 7.869 | 0.425 | 7.821 | 0.432 |
| **mean** | **7.560** | **0.473** | 7.949 | 0.416 | 7.442 | 0.491 | 7.451 | 0.497 |

Reference league alone: 1 week B0 5.350 / 0.598 (B2 5.485 / 0.578); 2–8 weeks B0 6.356 / 0.480, B1r 6.266 / 0.496, B2
6.279 / 0.502. By horizon (both scorings, seasons averaged), B0 → B2: h1 6.36 / 0.611 → 6.50 / 0.596; h2 7.21 / 0.536 →
7.21 / 0.546; h3 6.89 / 0.492 → 6.80 / 0.528; h4 7.44 / 0.478 → 7.48 / 0.476; h5 7.59 / 0.489 → 7.43 / 0.524; h6 7.89 /
0.442 → 7.73 / 0.479; h7 7.84 / 0.437 → 7.58 / 0.470; h8 8.07 / 0.440 → 7.93 / 0.458.

**The first finding**: one week ahead the model beats every naive baseline in every season (B2, the best, is 0.18
points and 0.021 of Spearman behind). **Two to eight weeks ahead the naive baseline with the role prior beats v3.5**:
B1r MAE 7.442 against 7.560 (lower in 3 of 5 seasons: 2021–2023; 2024 +0.016, 2025 +0.019), Spearman 0.491 against
0.473 (higher in 3 of 5); B2 0.497. From h3 on the naive line is ahead at every horizon but h4: the trees know the
player's level about as well as his own per-game record a week out, and lose it further out.

**The ceiling** (an oracle that knew each QB's season mean in the scoring, in the week's listed role, the week itself
left out; on the rows where it exists). 1 week: B0 6.466 / 0.578, the oracle **6.605 / 0.545** — the model already
beats knowing his season level; the oracle that also knows the week itself reaches 6.215 / 0.622. 2–8 weeks: B0 7.609 /
0.456, B2 7.494 / 0.482, the oracle 6.605 / 0.552 (it knows the target week's listed role, which a forecast weeks out
cannot), with the week 6.217 / 0.626. Among listed starters only (the order inside the starters' band, the live
symptom), 1 week: B0 Spearman 0.360, B2 0.334, the role oracle 0.313; 2–8 weeks: B0 0.237, B2 0.289. Reading: a QB's
week is mostly noise around his level; one week out the model is at the ceiling of what his level can tell; two to
eight weeks out the gap to the oracle (1.0 point, 0.10 of Spearman) mixes the role (who starts in week T, which the
oracle knows) and the level, and of the level the naive record holds more than the trees do.

**The keep rule, written at 20:40 ET on 2026-10-07, after the baselines and before any candidate's number was read.**
B0 (v3.5) is the base. A candidate is **kept** when all four hold:
1. *1 week*: either the candidate does not change the market week (0 cells of the 1-week board change), or on the
   1-week QB board (2021–2025, every week, both house scorings, the season the paired unit) its MAE is lower than B0's
   in at least 4 of the 5 seasons **and** its mean Spearman is higher; `experiments.decide` is run and reported, and a
   "hurts" fails.
2. *2–8 weeks*: on the horizon study pooled 2–8 (both house scorings), its MAE is lower than B0's in at least 4 of the
   5 seasons **and** its mean Spearman is higher.
3. *Ranges*: the QB 80 % range's coverage on the production path (`fit_position`, the candidate's line through
   `predict_position(..., lines=)`), 2021–2025, is within 77–83 % in each house scoring at 1 week; at 2–8 weeks it is
   reported.
4. *Other positions*: RB, WR and TE untouched (0 cells), or their MAE and Spearman not worse by more than 0.01.

The candidates, each defined in `iq3_qb.py` before the run, all QB-only and all on the stat line before anything is
priced (so lines, projections and ranges stay one number); every weight fitted on the 3 seasons before, pooled over the
two house scorings (one stat line): **hb1.0** — weeks after the market week (h ≥ 2) blend the model's line with the
player's naive per-game line (B1r per component), weight w_h per horizon (h > 8 takes w_8), grid 0–1 by 0.05; **hb1.1**
— hb1.0 with a weight for the market week too (judged by clause 1 in full); **pe1.0** — a player effect: the line plus
his shrunk mean residual per component (his scored games this season to date at weight 1 and last season's at 0.5, the
residuals of the walk-forward lines, n / (n + k), k fitted), every horizon; **pe1.0 + hb1.0**. If more than one passes,
the one with the largest mean pooled 2–8 Spearman gain ships. Not run unless time allows (and then judged by the same
rule): the per-dropback record as inputs (db1.0), rushing as its own input. **"Cured"** would be: pooled 2–8 Spearman at
least **0.53** (half-way from 0.473 to the 1-week 0.596) with the 1-week Spearman not below 0.596. The oracle above
(0.552 with knowledge of the target week's role) says that is near the ceiling.

**The candidates against the rule** (`iq3_qb.py candidates`, then `ranges`; Δ = candidate − B0, both house scorings):

| candidate | 1 wk: cells changed; Δ MAE by season | 1 wk: lower / Δ ρ mean (higher) | 2–8 wks: Δ MAE by season | 2–8: lower / Δ ρ mean (higher) | decision |
|---|---|---|---|---|---|
| **hb1.0** | **0 cells** | — (nothing moved: decide reads drop, hurts False) | **−0.391 / −0.308 / −0.006 / −0.004 / −0.060** | **5 of 5 / +0.0216 (3 of 5)** | **kept, ships** |
| hb1.1 | 14,977; −0.017 / +0.010 / +0.012 / −0.016 / +0.066 | 2 of 5 / +0.0023 (4 of 5) | as hb1.0 | 5 of 5 / +0.0216 | drop (clause 1) |
| pe1.0 | 19,811; −0.067 / +0.005 / −0.037 / −0.022 / +0.019 | 3 of 5 / +0.0010 (2 of 5) | −0.106 / +0.056 / −0.060 / +0.030 / +0.036 | 2 of 5 / +0.0102 | drop (clauses 1, 2) |
| pe1.0 + hb1.0 | as pe1.0 | 3 of 5 / +0.0010 | −0.393 / −0.310 / −0.007 / +0.000 / −0.043 | 4 of 5 / +0.0209 | drop (clause 1) |

hb1.0 pooled 2–8: MAE 7.560 → **7.406**, Spearman 0.473 → **0.495** (by season 0.519 / 0.533 / 0.518 / 0.478 / 0.426;
2023 −0.0008 and 2024 −0.0011, the other three higher). By horizon (B0 → hb1.0): h2 7.21 / 0.536 → 7.18 / 0.544; h3
6.89 / 0.492 → 6.77 / 0.527; h4 7.44 / 0.478 → 7.39 / 0.471; h5 7.59 / 0.489 → 7.40 / 0.523; h6 7.89 / 0.442 → 7.71 /
0.466; h7 7.84 / 0.437 → 7.54 / 0.471; h8 8.07 / 0.440 → 7.87 / 0.462. Listed starters only (information), 2–8 weeks:
Spearman 0.237 → 0.286. The weights it fitted (per season, h 2 … 8): 2021 1.0 / 1.0 / 1.0 / 1.0 / 0.95 / 0.85 / 0.9;
2025 0.45 / 0.65 / 0.55 / 0.8 / 0.75 / 1.0 / 1.0; for 2026 (fitted on 2023–2025): **0.0 / 0.5 / 0.2 / 0.35 / 0.55 /
0.95 / 0.75** (λ 0.25, k 6) — the week right after the market week keeps the model's line. The ranges (clause 3,
production path, coverage of the 80 % range, 2021–2025): 1 week 78.4 % (Half PPR) / 78.5 % (dynasty), unchanged by
hb1.0 (it does not touch the market week): **holds**; 2–8 weeks (reported) 71.9 % / 71.2 % → 73.4 % / 72.3 %, the 50 %
range 44.7 % / 44.5 % → 45.5 % / 45.6 % — the ranges are too narrow further out with or without hb1.0 (they are
calibrated a week ahead). Clause 4: QB only (RB / WR / TE 0 cells, below). The production function
(`calibration.fit_horizon_weights`) reproduces the study's weights exactly for 2024 and 2025.

**How far it got.** "Cured" (pooled 2–8 Spearman ≥ 0.53 with the 1-week 0.596 kept): **not reached** — 0.495, about two
fifths of the way (0.473 → 0.495 of 0.473 → 0.53). The ceiling says why: an oracle that knew each QB's season mean in the
target week's own role reaches 0.552 two to eight weeks out (on its rows, where B0 reads 0.456 and B2 0.482); one week
out the model is already past that oracle. What is left between 0.495 and the oracle is what the oracle knows and a
forecast cannot: who starts in week T (injuries, benchings) and the season's level, which the early weeks only hint at
(not split here).

**In production** (`calibration.horizon_blend_lines`, called by `projections.project` after pt1.0 and before the
cold-start blend; `LEAGUE_LAB_QB_HORIZON_BLEND`, unset = on, `0` = v3.5's later weeks; `MODEL_VERSION` **v3.6**,
hb1.0): the naive line's λ, k and role means from the scored QB rows of the 3 seasons before; the weights from those
seasons' horizon rows (`calibration.horizon_rows`, the same construction as the study's: the market-week row, the
future opponent as of W, the team's own line shrunk by 3 games), with the walk-forward QB component models pt1.0 already
fits (`walk_forward_models`, shared: no extra fit, about 2 s). A QB row of a week after the market week moves to
(1 − w_h) × its line + w_h × his naive line, then is priced and ranged from the new line by the same models (the
frozen-line path), so `ops.projection_lines`, `ops.projections`, `ops.projection_ranges` and every request price one
number. The market week and played weeks are never touched; nor is any other position. Also in v3.6 (no number moves on
a season's batch): `projections._matrix` keeps NaN (it turned a column unknown in the whole batch into 0 for
prediction too, so a batch of later weeks alone read "implied total 0"); the fits zero such a column themselves.

**The 2026 board** (`league_lab_im1`, a full `project`, v3.5 → v3.6): weeks 1–4 frozen **0 cells changed**
(`ops.projections` 4,856 rows, `projection_lines` 2,396, `projection_ranges` 11,980); week 5, the market week, **0
cells**; weeks 6–18 RB / WR / TE / K / DEF 0 cells; QB weeks 7–18 moved (1,061 lines; week 6, h = 2, has weight 0).
Top 24 by week 5, correlation (Pearson / rank) with the weeks 6–18 mean: Half PPR QB 0.60 / 0.60 → **0.60 / 0.53**,
dynasty QB 0.57 / 0.58 → 0.52 / 0.46; RB / WR / TE / K / DEF unchanged. Rest of season (weeks 5–18), Half PPR: Allen #3
→ #1 (241.6 → 267.9), Purdy #9 → #4, Hurts #17 → #10, Bryce Young #31 → #20, Tyler Shough #22 → #12, C.J. Stroud #7 →
#14, Kyler Murray #4 → #23 (238.3 → 204.1: his later weeks 17–20 → 14–16; 7.8 points per game in his three 2026 games,
16.2 in five last season).
These are evidence, not the criterion. The nightly's projection-marts selection with the guard: **PASS 147, WARN 1**:

**The guard warns** (`assert_rest_of_season_follows_the_market_week`, QB floor 0.55): the reference league's QB reads
0.53. The floor came from IQ-1's stability run, whose market week had no pt1.0 (the live one has it). On the live
footing (the market week with pt1.0, 20 season × W cells 2021–2025, `iq3_qb.py` lines): Half PPR v3.5 mean 0.69,
lowest 0.29, 1 cell below 0.55; v3.6 mean 0.66, lowest 0.47, 2 below; dynasty v3.5 0.62 / 0.26 / 6 below, v3.6 0.66 /
0.42 / 2 below. v3.6 lowers the agreement on this week's board and raises the floor of the study's; the guard's
floor is the PO's call (a QB floor of 0.45 sits below every v3.6 cell); it is left at 0.55 here.

**What the first nightly does once because of v3.6**: `backtests` runs `backtest-v2` (no rows for v3.6; it measures
the market week, which v3.6 does not change), `calibration-oof` rebuilds `ops.calibration_oof` (about 2–3 CPU-minutes),
`project` recomputes the importance once (2 minutes here). No new table, no new step, no `scripts/nightly.sh` line.

**db1.0, run after the ship** (time allowed; defined and committed before its run, `iq3_qb.py cache-db` /
`candidate-db`): the per-dropback record as inputs to the QB component models — EPA, passing-TD, interception, sack and
scramble rates per dropback (this season to date + 0.5 × last season + 0.25 × the seasons before, shrunk toward the
league's rate by 300 / 400 / 500 / 200 / 150 dropbacks), designed runs, their yards and rushing TDs per game (shrunk by 4
games), the effective dropbacks. Against B0: 1 week Δ MAE −0.033 / +0.064 / +0.085 / +0.037 / +0.094 (lower in 1 of
5), Δ Spearman −0.0030; 2–8 weeks Δ MAE +0.057 / +0.035 / +0.037 / +0.006 / +0.122 (0 of 5), Δ Spearman −0.0075 →
**drop** (clauses 1 and 2). The trees do not use the richer record (about 6,000 QB training rows a season).

**The ceiling, split** (2–8 weeks, the rows where both oracles exist): B0 7.382 / 0.477, B2 7.359 / 0.502; an oracle
that knew each QB's season mean in the **market week's** listed role 7.049 / **0.533**; in the **target week's** role
6.575 / 0.565. So 0.53 is what perfect knowledge of a QB's season level gives without knowing future role changes:
"cured" as defined is out of reach for a level model. The rest is the role: 1,234 of the 7,159 scored later-week QB
rows (17 %) have a listed role different from the market week's, and knowing it is worth 0.47 points of MAE.

**Not run** (left for the next package): a forecast of the role itself for later weeks (the probability that the
market week's starter still starts h weeks out, and that a backup does — the larger piece of the gap above); a model
class with a player effect on the components (pe1.0, a residual player effect on the trees, was the light version and
did not pass); the team's pass rate and pace for weeks without a line.

### v3.7: the role forecast (IT-5) (Wave I-T, 2026-10-09; `scripts/analysis/it5_role.py`)

**The question.** Two to eight weeks out the quarterback model assumes the market week's listed starter is still the
starter (and a backup still a backup). On the study's scored later-week rows 18 % (2021–2025) have a different listed
role in the target week than in the market week; IQ-3's ceiling split put the role at 0.47 points of MAE. Does a
forecast of the role, mixed into the line, beat v3.6?

**The rows** (the same as IQ-3's): `iq3_qb.py`'s cache rebuilt (`it5_role.py cache`, the same construction plus six
market-week columns the forecast reads): per season S the production QB component models fitted on 2016..S−1, the
horizon rows as of W = 3, 5, 7, 9 with v3.5's later-week inputs (`iq1_horizon.future_rows`, `impute_lines`,
`market_personnel`); seasons 2021–2025; both house scorings; scored per league × season × W × target week × horizon on
the QBs who played with the 12 outcomes known (≥ 8 a cell), pooled over horizons 2–8 (cells → league × season × h →
h → leagues), the season the paired unit, pooled = the mean over seasons.

**v3.6's own numbers on these rows** (`it5_role.py v36`, 03:19 ET, 12 s; reproduces IQ-3's table exactly):

| season | 2021 | 2022 | 2023 | 2024 | 2025 | pooled |
|---|---|---|---|---|---|---|
| v3.6 MAE 2–8 weeks | 7.328 | 6.894 | 7.398 | 7.620 | 7.790 | **7.406** |
| v3.6 Spearman 2–8 weeks | 0.519 | 0.533 | 0.518 | 0.478 | 0.426 | **0.4948** |
| v3.6 1 week (the market week) MAE / ρ | 6.499 / 0.605 | 6.168 / 0.593 | 6.264 / 0.608 | 6.779 / 0.573 | 6.394 / 0.602 | 6.421 / 0.596 |

By horizon (seasons averaged, MAE / Spearman): h2 7.178 / 0.544, h3 6.768 / 0.527, h4 7.391 / 0.471, h5 7.395 / 0.523,
h6 7.705 / 0.466, h7 7.535 / 0.471, h8 7.871 / 0.462.

**The useful-decision grade for quarterbacks re-graded on v3.6's rows** (ud1.0 as defined in § "The useful decision
grade": Half PPR, as of W = 3, 5, 7, 9, the four weeks W+1 … W+4, the top 24 by the calculator's own number, close pairs
within 20 %; computed on the cache's rows with `ir4_useful.pair_rates`). The same code on the model alone (IR-4's
v3.5-era rows) reproduces IR-4 exactly: 3,680 pairs, 0.594 against his own record's 0.615.

| line | pairs | 2021 | 2022 | 2023 | 2024 | 2025 | pooled | his own record (pooled) | seasons above both |
|---|---|---|---|---|---|---|---|---|---|
| the model alone (IR-4's rows) | 3,680 | .580 | .578 | .632 | .593 | .586 | 0.594 | 0.615 | 0 of 5 |
| v3.5 (+ pt1.0) | 3,776 | .581 | .580 | .630 | .609 | .586 | 0.597 | 0.617 | 1 of 5 |
| **v3.6 (+ hb1.0)** | 3,999 | .601 | .590 | .655 | .625 | .595 | **0.613** | 0.595 | **4 of 5** |

So on v3.6's rows the calculator is "useful" at quarterback too by ud1.0's reading (above 50 % and above his own record
in 4 of 5 seasons; 2022 is the one below). The pairs differ from IR-4's because the top 24 and the close pairs follow
each calculator's own number (the definition).

**The rule — written at 03:20 ET on 2026-10-09 and committed before any candidate's number was computed.** v3.6 is the
base. A candidate ships only if **all** of:

* **(a)** the market week is unchanged: 0 cells (the 1-week board rows and the h = 1 horizon rows).
* **(b)** quarterback MAE 2–8 weeks is lower than v3.6's **7.406** pooled **and** lower than v3.6's in at least 4 of
  the 5 seasons (7.328 / 6.894 / 7.398 / 7.620 / 7.790).
* **(c)** Spearman 2–8 weeks pooled is not lower than v3.6's **0.4948** (compared at full precision).
* **(d)** ud1.0 for quarterbacks (pooled over seasons) is not lower than v3.6's **0.613** on the same decisions.
* **(e)** no other position's rows move (0 cells); a receivers' change would be proposed separately with its own grade
  (none is).

Then face validity: the rest-of-season QB top 20 on `league_lab_im1` before and after, against points per game and
each team's situation this week; a list that passes the rule and looks wrong is not shipped. Seasons, boards and
clauses are fixed here; nothing is tuned on 2021–2025's outcomes (every fit below is on earlier seasons).

**The candidates, defined here before their run** (`it5_role.py study`):

* **rf1.0** (the one eligible to ship) — for a horizon row h ≥ 2, p = the probability that the player is the listed
  starter in week T, given his market-week role: one logistic regression per market-week role (starter / not),
  standardised inputs, C = 1, fitted walk-forward on the horizon rows of 2018..S−1 (every earlier season in the cache;
  every row that has a week-T row, played or not: the unconditional probability). Inputs, all from the market week's
  row (known at W): the horizon (one column per h), the injury designation (`questionable`), his snap share this
  season, his games with the team's skill players (log; the nearest thing to tenure the frame holds), a changed starter
  (`pn_qb_changed`), rookie or backup (`pn_qb_is_rookie_or_backup`), `pn_qb_prev_ppg_diff`, his points per game this
  season and last, his games this season and last. **The line**: the market week's starter: p × his v3.6 line + (1 − p) ×
  a backup's line (the non-starters' mean per component, the scored board rows of the 3 seasons before — the role
  prior hb1.0's naive line uses); the market week's non-starter: p × his starter line (B1r with the starters' prior: his
  per-game line this season and last shrunk toward the starters' mean by v3.6's own λ and k) + (1 − p) × his v3.6 line.
  Per component, before pricing (lines, projections and ranges stay one number). h = 1 and the board untouched.
* **rf1.1** (graded, **not eligible**) — rf1.0 with p fitted on the rows where he played in week T (the probability
  that he starts given that he plays). It reads the convention the trees are trained on (a line is "if he plays"),
  but production sums a backup's later weeks with no probability of playing, so a backup's rest of season would rise
  toward a starter's for weeks he will mostly not play. Reported as what the role is worth on the graded rows.
* **Baselines beside them**: v3.6 as is; **"the starter always keeps the job"** (p = 1 for the market week's starter,
  0 for the rest — today's assumption; by construction equal to v3.6, printed as a check of the mixture code); **the
  oracle that knows who started** (p = 1 when he was the listed starter in week T, else 0; the ceiling of this mixture).
* **Calibration first**: the reliability table of p by decile (2021–2025, out of sample), Brier score against the base
  rate, and by horizon, read before any points. The logistic fit is the calibration; nothing is refitted on the test
  seasons.
* **Not usable tonight** (not in the frame): age; tenure as the starter (only games with the team's skill players);
  a hand-set or disputed starter (the override list has no history); the team's record; a rookie behind him (the depth
  chart's second QB is not a column).

**Added at 03:22 ET, after rf1.0's and rf1.1's numbers were read, committed before its own run — post hoc, information
only, not eligible to ship whatever it reads:** **rf1.2** = rf1.0's probability applied to the market week's
non-starters only; the market week's starter keeps v3.6's line. (Why: on the rows the grade scores — the QBs who played
in week T — a market-week starter who played was the starter 95–99 % of the time, so an unconditional shrink of his
line can only cost; the backups' rows are where rf1.0 helped.) Judged by the same clauses as a reading for the next
package; a pass would need a grade on seasons it was not chosen on before it could ship.

**The result — nothing ships** (`it5_role.py study`, 03:20:57–03:21:27 ET; rf1.2 added 03:22:47–03:23:17; each run 30 s
on one thread; the cache 108 s; no production change, `MODEL_VERSION` stays v3.6).

*Calibration first* (the probability, 2021–2025 out of sample, every row with a week-T row; forecast / observed by
decile of the forecast):

| decile | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | Brier (base rate) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| the starter still starts (3,750 rows) | .40/.48 | .64/.64 | .73/.74 | .78/.77 | .82/.81 | .86/.85 | .89/.87 | .91/.93 | .94/.92 | .97/.94 | 0.145 (0.164) |
| a non-starter starts (6,320 rows) | .03/.06 | .04/.04 | .06/.06 | .07/.08 | .08/.10 | .09/.11 | .10/.13 | .12/.11 | .17/.19 | .41/.34 | 0.099 (0.106) |

By horizon the starter's forecast tracks the rate (h2 .904/.897 … h8 .709/.714) and the non-starter's too (h2 .056/.062
… h8 .165/.162): calibrated, with modest sharpness (Brier 11 % and 6 % under the base rate). On the rows the grade
scores (he played in week T) the market week's starter was the starter 95–99 % of the time at every horizon, a
non-starter 27 % (h2) to 56 % (h8) (2018–2025); rf1.1's conditional probability is calibrated for starters (.85–1.00) and
over-confident for non-starters at the top (decile 9: .82 forecast, .65 observed).

*Points, 2–8 weeks pooled, both house scorings* (MAE / Spearman):

| season | v3.6 | the starter keeps the job | **rf1.0** | rf1.1 (not eligible) | rf1.2 (post hoc) | the oracle |
|---|---|---|---|---|---|---|
| 2021 | 7.328 / .519 | 7.328 / .519 | 7.103 / .525 | 7.560 / .521 | 7.274 / .526 | 6.653 / .572 |
| 2022 | 6.894 / .533 | 6.894 / .533 | 6.901 / .531 | 6.766 / .545 | 6.751 / .532 | 6.366 / .526 |
| 2023 | 7.398 / .518 | 7.398 / .518 | 7.375 / .529 | 7.270 / .530 | 7.291 / .523 | 6.853 / .543 |
| 2024 | 7.620 / .478 | 7.620 / .478 | 8.146 / .460 | 7.733 / .456 | 7.555 / .480 | 7.471 / .486 |
| 2025 | 7.790 / .426 | 7.790 / .426 | 7.941 / .422 | 7.995 / .426 | 7.806 / .427 | 7.129 / .493 |
| **pooled** | **7.406 / .4948** | 7.406 / .4948 | **7.493 / .4935** | 7.465 / .4956 | 7.336 / .4974 | 6.894 / .5240 |
| ud1.0 (QB, pooled) | 0.613 | 0.613 | **0.603** | 0.627 | 0.611 | 0.628 |

By horizon (MAE / Spearman), v3.6 → rf1.0 → oracle: h2 7.178/.544 → 7.196/.555 → 6.982/.547; h3 6.768/.527 →
6.782/.538 → 6.305/.557; h4 7.391/.471 → 7.454/.466 → 7.043/.491; h5 7.395/.523 → 7.507/.521 → 6.822/.554; h6
7.705/.466 → 7.908/.446 → 7.280/.476; h7 7.535/.471 → 7.516/.490 → 6.701/.528; h8 7.871/.462 → 8.089/.439 →
7.127/.515. ud1.0 by season (2021 … 2025): v3.6 .601 .590 .655 .625 .595; rf1.0 .579 .595 .620 .611 .608; his own
record (v3.6's pairs) .598 .600 .599 .583 .594.

*Against the rule*: **rf1.0** — (a) 0 cells, holds; (b) 7.493 against 7.406, lower in 2 of 5 (Δ −0.224 / +0.006 /
−0.023 / +0.526 / +0.151): **fails**; (c) 0.4935 against 0.4948: **fails**; (d) 0.603 against 0.613: **fails**; (e)
QB-only code, holds. **Not shipped.** rf1.1 (not eligible): fails (b) (2 of 5). rf1.2 (post hoc, not eligible): (b)
7.336, lower in 4 of 5, holds; (c) 0.4974 holds; (d) 0.611 against 0.613 **fails**. The oracle passes every clause
(it is the ceiling, not a candidate). "The starter keeps the job" equals v3.6 on every cell (the mixture code's check).

*Why rf1.0 fails* (information, read after the run). The grade scores the QBs who played in week T; a market-week
starter who played was still the starter 93–98 % of the time (by season), while rf1.0's unconditional probability
averages about 0.79 on those rows, so every continuing starter's line is pulled about a fifth of the way toward a
backup's — paid in full on the scored rows, while the starters who did lose the job are mostly not scored (injured, did
not play). 2024 is the worst season (starters' rows MAE 7.432 → 8.306): veterans on a new team kept the job while the
forecast doubted them (Rodgers p 0.58 over 25 rows, Darnold 0.61, Maye 0.60 — the strongest inputs are games with the
team's skill players and last season's points per game, both low for a newcomer). On the market week's non-starters
rf1.0 helps (MAE 7.283 → 7.109, lower in 4 of 5) — which is what rf1.2 isolates, and it still lowers ud1.0 a little
(backups lifted into the top 24 change the close pairs). **A defect in the inputs as run**: the injury designation
listed among the inputs is always 0 on the later-week rows (`iq1_horizon.future_rows` writes `questionable = 0` for
h ≥ 2: the nightly has no report for a later week), so the forecast had no injury input; the market week's own
designation (the h = 1 row) was the one meant. Its coefficient is 0.000.

*The ceiling*: the oracle is worth 0.512 of MAE (7.406 → 6.894) and 0.029 of Spearman; almost all of it is on the market
week's non-starters (their MAE 7.283 → 5.951; the starters' 7.452 → 7.387). rf1.0 gets none of it pooled; rf1.2 gets
0.070 of the MAE (14 %) and 0.003 of the Spearman (9 %).

**What I would try next**: (1) the forecast for the market week's backups only, graded prospectively or on seasons it
was not chosen on (rf1.2 was chosen after reading rf1.0); its ud1.0 shortfall (−0.002) needs a look at which backups
enter the top 24; (2) the market week's injury designation and its practice status as inputs (the h = 1 row), the
starter's age and the team's record (a join to the players' birth dates and to the schedule's results), whether the
team drafted a QB in round 1–2; (3) a grade that counts a week he did not play as 0 at every horizon (ud1.0 does; the
MAE / Spearman board does not) — a forecast of who plays is only rewarded by such a grade, and production's later weeks
are summed as if every listed QB plays.

**Also found** (not a change): v3.6's ud1.0 at quarterback is 0.613 against his own record's 0.595, above both in 4 of
5 seasons — "useful" by ud1.0's reading, where IR-4's v3.5-era number (0.594 / 0.615) still stands on the live site
(`api/league_lab_api/provenance.py` `USEFUL["QB"]`, `src/league_lab/context_record.py` line 1666).

### The horizon grade that counts a missed week (IU-5) (Wave I-U, 2026-10-09; `scripts/analysis/iu5_grade.py`)

**Why.** IT-5's last finding: the 2–8 week board (§ v3.6, § v3.7) scores only the quarterbacks who played in week T, so
it cannot reward "he will not be starting"; ud1.0 counts every missed week as 0, injuries included, so it rewards
shrinking every line by the league's injury rate. This grade sits between them: a missed week counts when the team
chose someone else, not when he was hurt.

**The grade (hg1.0) — written at 13:46 ET on 2026-10-09 and committed before any number on it was computed.**

* **Rows**: the horizon study's quarterback rows (`iq3_qb.py` / `it5_role.py` cache: as of W = 3, 5, 7, 9 of
  2021–2025, h = 2–8, every QB with a market-week row and a row in week T — on an NFL roster that week by nflverse's
  weekly roster file, as the projection universe is built), both house scorings.
* **The outcome in week T**, by case:
  * **he played**: his points (the 12 outcomes known; a row with one unknown is excluded, as on the old board);
  * **bye** (his team has no game in week T): **excluded** — no row exists, nobody scores, the calculator counts 0 on
    both sides of a trade;
  * **did not play, injured**: week T's injury report lists him Out, Doubtful or Questionable, or his roster status
    in week T is `RES` (injured reserve, PUP, NFI, suspension) — **excluded**: an injury h weeks out is news no
    forecast made at W has, the model's lines are "if he plays", and on the screens the availability gate zeroes the
    injured at request time; counting these weeks would reward shrinking every line by the injury rate, not knowing
    who starts;
  * **did not play, healthy, on a roster** (`ACT`, `INA` — a healthy scratch, `DEV` — the practice squad): **0** — the
    team chose someone else: the role outcome itself, and what a manager who started him got;
  * **cut or retired with a row in week T** (`CUT`, `RET`): **0** — the same reason (the team chose someone else);
  * **anything else** (`E01` / `EXE`: exempt lists, a status the file does not explain) and did not play:
    **excluded**;
  * **cut with no row at all in week T** (not on any roster in the file, so not in the universe): not graded — the
    study has no row for him (a limitation: such a week is 0 for a manager; their count is reported).
* **Scored** like the old board: per league × season × W × target week × h, MAE and Spearman over the graded rows (≥ 8
  a cell), pooled over h = 2–8 (cells → league × season × h → h → leagues), the season the paired unit, pooled = the
  mean over seasons.
* **"Better" on hg1.0** (the same form as § v3.7 (b)–(c)): MAE lower than the base's pooled **and** in at least 4 of
  the 5 seasons, **and** Spearman pooled not lower. ud1.0 stays as it is (a separate grade).

**What it is for (item 2 of IU-5, information, not a ship decision)**: v3.6, "the starter keeps the job", rf1.0 and the
oracle on hg1.0 (`iu5_grade.py`, the IT-5 lines unchanged). Every 2021–2025 season has now been looked at, so nothing
chosen on them ships; the reading says only what this grade would have decided.

**The recorded forecast (item 3), defined here before any 2026 number exists.** Each nightly's `context-record` step
stores, for the live season's market week M and every QB with a row in M, for h = 1 … 8 (target week T = M + h − 1, his
team plays in T): **p_start** = the probability that he is the listed starter in week T (rf1.0's model: one logistic
regression per market-week role, standardised inputs, C = 1, fitted on every earlier season's horizon rows 2018..S−1,
h = 1 … 8, the inputs of § v3.7 with the market week's **own** injury designation — the defect IT-5 ran with fixed),
**v3.6's points** for week T (`ops.projections`, Half PPR "League of Scrubs"), and **the mixture's points** (a
market-week starter: p × v3.6's points + (1 − p) × the others' mean points; a market-week non-starter: p × the
starters' mean points + (1 − p) × v3.6's points; the role means of the scored QB weeks of the 3 seasons before, Half
PPR). A market week's rows are written while it has not kicked off and never rewritten after (a recorded forecast, as
the context record is). As 2026's weeks are played, `context-record` grades the stored rows on hg1.0's cases and on
the probability itself (Brier against the base rate); nothing on any screen reads them.

**The four lines on hg1.0** (`iu5_grade.py`, 13:46:39–13:47:03 ET, 24 s, on IT-5's cache; the cases on the later-week QB
rows of 2021–2025: played 4,542, healthy and not playing 4,463 — 3,985 of them market-week non-starters — injured
1,065 excluded; no cut / retired / exempt row in the study's rows: a released QB has no row in week T):

| season | v3.6 | the starter keeps the job | rf1.0 | the oracle |
|---|---|---|---|---|
| 2021 | 6.395 / .672 | 6.395 / .672 | 6.575 / .680 | 5.260 / .796 |
| 2022 | 6.371 / .660 | 6.371 / .660 | 6.565 / .666 | 5.230 / .789 |
| 2023 | 6.611 / .631 | 6.611 / .631 | 6.864 / .633 | 5.551 / .783 |
| 2024 | 6.845 / .653 | 6.845 / .653 | 7.411 / .627 | 6.460 / .702 |
| 2025 | 6.730 / .682 | 6.730 / .682 | 7.078 / .681 | 6.044 / .778 |
| **pooled** | **6.590 / .6596** | 6.590 / .6596 | **6.899 / .6572** | 5.709 / .7696 |

(MAE / Spearman, both house scorings; Half PPR alone v3.6 5.698 / .661, rf1.0 5.965 / .658; by horizon v3.6 → rf1.0 →
oracle: h2 6.234/.711 → 6.419/.711 → 5.730/.768 … h8 7.074/.594 → 7.516/.584 → 5.903/.748.)

**What hg1.0 would have decided**: rf1.0 **not better** — MAE higher in all 5 seasons (Δ +0.181 / +0.194 / +0.253 /
+0.567 / +0.348), Spearman lower pooled (0.6572 against 0.6596). The same verdict as the old board, for a different
reason: on hg1.0 half the graded rows are healthy QBs who did not play (mostly backups) and score 0, while both v3.6 and
rf1.0 give a backup his "if he plays" line (about 3 points) and rf1.0 adds q × a starter's line on top; a continuing
starter's shrink still costs as before. The oracle (the mixture with the role known) is better by 0.88 of MAE and 0.11
of Spearman — the role is worth more on this grade than on the old board (0.51), because a benched or idle QB's 0 now
counts. Reading of the grade itself: it rewards knowing **who plays at all** more than who starts; a forecast built
for it needs a play probability for the market week's backups (most of them never play), not only a start
probability — the old rf1.0 mixture does not have one. Spearman on hg1.0 is high (0.66) because the many idle backups'
zeros are easy to order; MAE is the clause that carries the information.

**The recorded forecast in production (rr1.0, built 13:48–13:51 ET, after the four lines above; its definition is the
one committed with the rule).** `calibration.fit_role_record` / `role_record_rows` (block `# ---- IU-5`) and
`context_record.write_horizon_record` / `horizon_record_grade_rows`, called from `league-lab context-record` (the
nightly's existing soft step; a failure is logged and never stops the context record's own write or its grade).

* **Where**: `ops.horizon_record` (created by `league-lab db migrate`, its DDL in `context_record.DDL`): run_at,
  first_kickoff_at, record_version `rr1.0`, model_version, scoring, season, market_week, target_week, h, gsis_id,
  player_name, team, mkt_start, p_start, proj_v36, proj_mix. The live market week = the first week whose first kickoff
  is after the run; its rows are replaced each night until that kickoff, then never again (the next night writes the
  next market week). A QB without a v3.6 line for week T has `proj_v36` NULL (unknown, not 0).
* **Size** (`league_lab_im1`, 2026 market week 6): 606 rows (85 QBs at h = 1; fewer where a team has a bye), 139 KB with
  its index; about 13 market weeks are left in 2026 → about 8,000 rows, **about 2 MB a season** on the hosted database.
  **Kept state that rides the publication**, like `ops.context_record`: `sync_to_hosted.sh` dumps `ops.*`, so the
  table is published (two copies during a swap: about 4 MB at a season's end, against 1 GB) and the nightly restores
  it from the hosted copy — once it is in the nightly's `STATE_TABLES` and `RECORD_TABLES` (the PO's lines; without
  them the CI runner's fresh database would start the record again every night). Nothing on a screen or in the API
  reads it.
* **Cost**: 16.4 s to write (the QB frame 2018–2026 and two logistic fits), 1.3 s to grade, measured alone on
  `league_lab_im1`.
* **The grade it writes**: `ops.context_grade` kind `role_record`, grp `all` / `h2-4` / `h5-8` (h ≥ 2, hg1.0's cases;
  a week T is graded once its last game kicked off 12 hours before and its played games are loaded): `n` QB-weeks,
  `games` = target weeks, `mean_miss` = the mixture's mean miss, `rest_beat_share` = v3.6's mean miss on the same rows,
  `vs_rest` = their difference, `beat_share` = the probability's Brier score, `lo` = the base rate's Brier, `words` one
  sentence. The API's grade readers filter by kind and ignore it.
* **When the first graded rows appear**: the first night after the merge stores market week 6 (its first kickoff
  Thursday 15 October, 20:15 ET). Its h = 2 rows are week 7, whose last game kicks off Monday 26 October 20:15 ET: the
  first `role_record` grade rows appear in the first nightly after **Tuesday 27 October 08:15 ET** whose stats include
  that week (in practice Wednesday 28 October's run); then one more target week each week.
* **What 2026 alone can say, and when**: the 4-of-5-seasons form cannot be read on one season, ever. What can be said:
  (1) the probability's calibration — Brier against the base rate and a reliability table by quintile — honestly from
  about mid-season (target weeks 7–12 graded, early December: roughly 2,000 QB-weeks at h ≥ 2, though the same players
  repeat across market weeks and horizons, so the effective sample is far smaller); (2) the mixture against v3.6 on
  hg1.0 as **one season, out of sample**, with an interval that resamples whole players — after week 18 (mid-January
  2027), and only as one season's evidence: a ship decision would still need the same rule on further seasons, or a
  rule written now for 2026 + 2027.

## Expected-value pricing (ev1.0, Wave I-C M2, 2026-10-03; `league_lab.scoring_ev`, seed `scoring_distributions`)

**Why.** A projected line is a set of means. A linear rule (points per yard, per catch, per TD) prices a mean
exactly. A flat bonus does not: "+10 at 100 rushing yards" on a projected 85-yard line pays nothing all or nothing,
yet that back crosses 100 in about one game in three (P = 0.33). Its expected value is 10 × P(yards ≥ 100 | 85). A TD
paid by distance (MFL 70587: 6 / 9 / 12 for 0–9 / 10–39 / 40+ yards) is the same problem: the line projects TDs, not
their lengths. MFL's "1 point per 10 yards" pays per *whole* 10, so its expectation is below the linear price.
`scoring_ev` holds the distributions that turn these rules into expected points. They are fitted offline and kept
as constants in the module (no database, no refit at import); `seed_rows()` writes `dbt/seeds/scoring_distributions.csv`
from them, and `tests/test_scoring_ev.py` pins the two equal. `scoring_ev_fit.run_fit()` refits both (about 6 CPU-minutes; the fit lives in its own module so the
server's import closure never names the play table — `scripts/hosted_relations.py`).

**Threshold curves** (`prob_at_least(stat, position, mean, threshold)`, `prob_in_band`, `expected_band_points`).
P(stat ≥ t in one game | the projection's mean), for passing / rushing / receiving yards and receptions. Two
families, both monotone in the mean by construction:

* *gamma* (rushing and receiving yards, receptions): m′ = scale × mean, shape k = k0 + k1 × m′, scale θ = m′ / k,
  P(X ≥ t) = Q(k, (t − 0.5) / θ). The 0.5 is the continuity correction of an integer stat. Shape and scale both rise
  with the mean (k0, k1 ≥ 0), and a gamma is stochastically increasing in both. The relative spread falls as
  1 / √(k1 × m′): a big projection is relatively less noisy.
* *normal* (passing yards): μ = scale × mean, sd = sd0 + sd1 × μ, P = Φ((μ − t + 0.5) / sd). Its derivative in the
  mean is proportional to sd0 + sd1 × t > 0. The fit puts sd at a flat 79 yards.

Each curve is fitted per position × stat on the walk-forward out-of-sample lines (`calibration.oof_rows(lines=True)`:
the production model, fitted on 2016..S−1, projecting S = 2019–2025; 39,622 played player-weeks). The fit minimises
the log loss of 1{actual ≥ t} over the thresholds leagues use (passing 150–400; rushing and receiving 25–200;
receptions 2–12). The curve is fitted to exactly what it prices. A position × stat with fewer than 1,500 rows
(TE rushing, QB receiving) takes the pooled curve. It replaces M1's isotonic curves (`calibration.fit_bonus_curves`),
which exist only at fixed thresholds and need the fitting rows at run time.

The two were compared on 2023–2025, each fitted on 2019–2022, by log loss summed over the thresholds (lower is
better). Gamma against isotonic: QB rushing 0.742 vs 0.777, RB rushing 1.553 vs 1.581, RB receiving 0.622 vs 0.625,
WR receiving 1.620 vs 1.620, TE receiving 1.063 vs 1.069, receptions RB 1.884 vs 1.894, WR 2.579 vs 2.579 and
TE 2.292 vs 2.307. For QB passing the normal scores 2.004, against 2.059 for a gamma and 2.010 for isotonic. A gamma
puts a 400-yard game at 3.4%, the normal at 1.7%; 0.9% happened. Mean predicted against observed (2023–2025, fitted
earlier):

| | RB rush ≥ 100 | WR rec ≥ 100 | WR rec ≥ 75 | TE rec ≥ 100 | QB pass ≥ 250 | QB pass ≥ 300 |
|---|---|---|---|---|---|---|
| all rows | 0.068 / 0.064 | 0.066 / 0.063 | 0.135 / 0.134 | 0.017 / 0.015 | 0.310 / 0.297 | 0.155 / 0.127 |
| top eighth of the projection | 0.248 / 0.235 | 0.234 / 0.239 | 0.414 / 0.436 | 0.077 / 0.072 | 0.599 / 0.565 | 0.358 / 0.292 |

QB passing bonuses come out about 20% high in 2023–2025, at every window length tried (2, 3 or every earlier
season). This is not the curve: passing in that era fell below what the QB lines project, so the QB projection runs
high (M1: the Scrubs top 6 are −0.98).

**TD distances** (`td_distance_share(family, position, low, high)`, `td_survival`, `expected_td_distance_points`).
The clone has no `raw.nfl_pbp`, but `analytics.fct_play` has every play of 2016–2026 with `yards_gained` and the TD
flags, so **the 10-yard split is measured, not a placeholder.** Distance is `yards_gained` of the scoring play (a
pass: air + run after the catch), the definition dbt uses for `*_tds_40p` (`int_player_game_pbp.sql`). With it, the
2019–2025 counts reproduce `fct_player_game`'s exactly: 5,632 receiving and 3,462 rushing TDs, and 673 / 397
receiving TDs of 40+ / 50+ and 213 rushing TDs of 40+. Return and defensive TDs take the return yards from nflverse's play description ("… for 61 yards,
TOUCHDOWN"; 0 for a recovery in the end zone). Survival shares S(d) are stored at 5, 10, 20, 30, 40, 50, 60, 70 and
80 yards, log-linear between knots (to 0 at 110). A position with n < 100 TDs is shrunk toward its family's pooled
share by (n × own + 30 × pooled) / (n + 30) ("shrunk"). Missed field goals returned (1 TD in 7 seasons) take the
kick-return shares ("proxy"). The spec's pooled families are there too: `return_tds` (kick and punt returns,
103 TDs) and `def_tds` (interception, fumble and blocked or missed kick returns, 430 TDs). So is `fg_made`, made field
goals by distance from `fct_player_game`'s buckets (6,170 makes; exact at 20 / 30 / 40 / 50 / 60 yards). The K line
projects makes by bucket up to 50+, so this splits 50–59 from 60+ and prices a made FG of unknown length. MFL's
event codes PS RS RC KO PR IR DR BF BP MF FG are accepted as the family. Regular seasons 2019–2025:

| Family | Position | TDs | ≥ 10 yd | ≥ 20 | ≥ 40 | ≥ 50 | median yd |
|---|---|---|---|---|---|---|---|
| passing | QB | 5,583 | 0.547 | 0.314 | 0.120 | 0.071 | 11 |
| receiving | WR | 3,476 | 0.604 | 0.387 | 0.166 | 0.098 | 13 |
| receiving | TE | 1,418 | 0.432 | 0.182 | 0.035 | 0.018 | 8 |
| receiving | RB | 664 | 0.536 | 0.248 | 0.068 | 0.048 | 10 |
| receiving | all | 5,632 | 0.548 | 0.315 | 0.119 | 0.070 | 11 |
| rushing | RB | 2,549 | 0.258 | 0.141 | 0.071 | 0.047 | 3 |
| rushing | QB | 714 | 0.216 | 0.067 | 0.021 | 0.010 | 3 |
| rushing | WR | 126 | 0.595 | 0.294 | 0.103 | 0.048 | 14.5 |
| rushing | all | 3,462 | 0.259 | 0.131 | 0.062 | 0.039 | 3 |
| interception return | DEF | 247 | 0.960 | 0.874 | 0.494 | 0.360 | 39 |
| fumble return | DEF | 149 | 0.711 | 0.597 | 0.309 | 0.215 | 27 |
| blocked punt / FG return | DEF | 33 | 0.697 | 0.545 | 0.303 | 0.273 | 21 |
| punt return | all | 54 | 0.926 | 0.926 | 0.907 | 0.870 | 75 |
| kick return | all | 49 | 0.939 | 0.939 | 0.939 | 0.837 | 99 |
| all defensive returns (`def_tds`) | DEF | 430 | 0.853 | 0.753 | 0.416 | 0.305 | — |
| made field goals (`fg_made`) | K | 6,170 | 1.000 | 0.996 | 0.433 | 0.162 | — (≥ 60: 0.005) |

The plan's fallback constants were close for receiving (≥ 10: 0.55, ≥ 40: 0.12) but high for rushing (0.35 against
0.26 measured) and for passing (0.60 / 0.14 against 0.55 / 0.12). Under 70587's 6 / 9 / 12, one expected TD is worth
6.99 for an RB's rush, 8.31 for a WR's catch, 7.42 for a TE's catch, 8.00 for a QB's pass and 10.36 for an
interception return. Its FG bands (0–39 / 40–49 / 50–59 / 60+ = 3 / 5 / 10 / 15) split made kicks
0.567 / 0.271 / 0.157 / 0.005, which is 4.70 points per made FG of unknown length.

**Per whole unit** (`expected_floor_units(stat, position, mean, per, start=0)`). MFL's `1/10` is
E[floor((X − start) / per)] = Σ_j P(X ≥ start + j × per). The linear price is high by about the expected remainder.
For an RB projected 85 rushing yards it is 8.20 points, against 8.50 linear. For a TE projected 35 receiving yards it
is 3.03 against 3.50, and for a QB projected 250 passing yards at 1 per 20 it is 11.76 against 12.50 (the curve's
scale of 0.98 included).

**Does it help.** The test re-prices the walk-forward projected lines in Forever Unclean Dynasty's scoring (3 / 6 at
100 / 200 rushing and receiving yards and 300 / 400 passing, 2 per 40+ TD). Before is the production price: bonuses
all or nothing on the projected line, 40+ TDs 0. After uses expected bonuses and the expected 40+ TD bonus,
projected TDs × S(40). The curves and shares for season S are fitted only on seasons before S. Actual is the league's
points from the outcome line plus the 40+ TD bonuses from `fct_player_game` (2-point conversions are in neither).
The rank is by each price within the week × position. 2023–2025:

| Position | Bucket | n | Bias before | Bias after | MAE before | MAE after |
|---|---|---|---|---|---|---|
| QB | top 6 | 324 | +0.07 | −1.39 | 9.02 | 9.11 |
| QB | 7–12 | 324 | +0.82 | −0.57 | 9.14 | 9.19 |
| QB | 13–24 | 648 | +1.24 | +0.45 | 8.31 | 8.38 |
| QB | 25+ | 725 | +0.58 | +0.23 | 6.27 | 6.23 |
| RB | top 6 | 324 | +1.34 | +0.31 | 8.09 | 8.17 |
| RB | 7–12 | 324 | +1.29 | +0.93 | 6.95 | 6.96 |
| RB | 13–24 | 648 | +1.40 | +0.83 | 6.38 | 6.35 |
| RB | 25+ | 3,199 | −0.24 | −0.34 | 3.77 | 3.79 |
| WR | top 6 | 324 | +1.65 | +0.70 | 8.66 | 8.91 |
| WR | 7–12 | 324 | +0.31 | −0.63 | 7.56 | 7.38 |
| WR | 13–24 | 648 | +0.82 | +0.27 | 7.30 | 7.37 |
| WR | 25+ | 5,818 | −0.22 | −0.39 | 4.19 | 4.23 |
| TE | top 6 | 324 | +0.91 | +0.65 | 6.30 | 6.34 |
| TE | 7–12 | 324 | +0.41 | +0.07 | 5.15 | 5.08 |
| TE | 13–24 | 648 | +0.80 | +0.80 | 4.46 | 4.50 |
| TE | 25+ | 2,370 | −0.03 | −0.05 | 2.64 | 2.64 |

Over all rows, bias goes QB +0.75 → −0.09, RB +0.22 → −0.03, WR −0.02 → −0.29 and TE +0.24 → +0.17. MAE goes
+0.01 to +0.03 and Spearman moves by ±0.001. With M1's definition of actual (no 40+ bonuses), the top 6 reproduce
M1's numbers: RB +1.19 → +0.31 (isotonic +0.42) and WR +1.43 → +0.65 (isotonic +0.61). The expected bonus per row
matches what was paid (expected / realized, yardage bonuses):

| | QB | RB | WR | TE |
|---|---|---|---|---|
| yardage bonuses | 0.547 / 0.416 | 0.217 / 0.203 | 0.205 / 0.193 | 0.053 / 0.045 |
| 40+ TD bonus | 0.297 / 0.275 | 0.041 / 0.050 | 0.076 / 0.065 | 0.013 / 0.012 |
| before (all or nothing) | 0.007 | 0.007 | 0.004 | 0.000 |

The all-or-nothing price pays almost no bonus at all, because a projected line rarely reaches 100 yards.

*Season totals* add up each player-season's played weeks, the sum rest of season and trades use. The rank is by
each projected total within the season × position. 2023–2025:

| Position | Bucket | n | Bias before | Bias after | MAE before | MAE after |
|---|---|---|---|---|---|---|
| QB | top 6 | 18 | +30.4 | +7.8 | 48.0 | 42.3 |
| QB | 7–12 | 18 | +19.9 | +0.1 | 44.3 | 40.4 |
| QB | 13–24 | 36 | +19.1 | +4.8 | 41.4 | 39.9 |
| QB | all | 243 | +6.2 | −0.7 | 24.1 | 23.3 |
| RB | top 6 | 18 | +45.3 | +32.1 | 57.0 | 55.3 |
| RB | 7–12 | 18 | +32.6 | +27.5 | 38.6 | 33.7 |
| RB | 13–24 | 36 | +26.7 | +16.7 | 36.9 | 31.0 |
| RB | all | 455 | +2.1 | −0.3 | 17.6 | 16.9 |
| WR | top 6 | 18 | +38.5 | +22.4 | 56.6 | 52.4 |
| WR | 7–12 | 18 | +18.1 | +6.0 | 35.0 | 35.8 |
| WR | 13–24 | 36 | +20.2 | +10.5 | 31.1 | 27.8 |
| WR | all | 687 | −0.2 | −3.0 | 18.4 | 18.3 |
| TE | top 6 | 18 | +28.6 | +24.3 | 39.8 | 37.8 |
| TE | 7–12 | 18 | +8.6 | +6.4 | 29.8 | 29.2 |
| TE | 13–24 | 36 | +15.6 | +12.2 | 25.9 | 23.5 |
| TE | all | 381 | +2.3 | +1.7 | 12.8 | 12.6 |

The large positive bias of the top buckets is a selection effect of ranking by a projected total: the totals with
the most played weeks, and players who beat their line, end up on top. It is the same before and after.

*A 70587-style scoring.* The same rows were priced in a scoring built like dad's league: TDs 6 / 9 / 12 by distance;
yards 1 per 10, QB passing 1 per 20; +10 at 100 rushing, 100 receiving (TE 75) and 250 passing (QB); INT −3; fumble
lost −3; no point per catch. Actual applies MFL's whole-10 rule and the real TD distances (`fct_play`). The flat
price is TDs at 6 with all-or-nothing bonuses. The placeholder price uses the plan's fallback shares. EV uses the
curves, the measured shares and linear yards. EV + floor adds `expected_floor_units`. Weekly bias / MAE, and season
total MAE, over all rows, 2023–2025:

| Position | Flat | Placeholder | EV | EV + floor | Season MAE flat → EV + floor |
|---|---|---|---|---|---|
| QB | +2.63 / 11.39 | −0.09 / 11.49 | −0.87 / 11.26 | −0.09 / 11.22 | 39.9 → 33.3 |
| RB | +0.36 / 5.09 | −0.05 / 5.19 | −0.65 / 5.31 | +0.06 / 5.04 | 21.4 → 18.5 |
| WR | +0.53 / 4.69 | +0.10 / 4.82 | −0.61 / 5.02 | −0.14 / 4.82 | 20.8 → 18.4 |
| TE | +0.45 / 3.30 | +0.16 / 3.40 | −0.23 / 3.50 | +0.20 / 3.32 | 13.9 → 12.3 |

**Decision (for the PO).** Turn EV pricing on for projected lines in every league whose rules have flat bonuses,
distance-banded TDs or whole-unit rates. A league without them prices exactly as before. The reasons:

* Season totals improve at every position. In dynasty, MAE per player-season goes −0.8 QB, −0.7 RB, −0.1 WR and
  −0.2 TE, and −0.6 to −5.9 in 11 of the 12 top-24 buckets (WR 7–12: +0.8). In a 70587-style league it goes −1.6
  to −6.6 against flat.
* The top-6 weekly bias falls from +1.34 / +1.65 / +0.91 to +0.31 / +0.70 / +0.65 (RB / WR / TE).
* Weekly start/sit is unaffected: Spearman ±0.001, and weekly MAE +0.01 to +0.03. A mean is not a median, so the
  MAE of a skewed bonus does not improve.

The one cost is the QB top 6, whose weekly bias goes from +0.07 to −1.39. The all-or-nothing price was hiding the
QB line's own over-projection behind a missing bonus. The fix belongs in the QB model (M1's v3.1 list), not in a
bonus priced at 0.

**Not covered.** 2-point conversions are not projected. Return TDs are not projected: their shares exist for a
league's actual lines and a team defense's rules, but no line projects them. Kickers' FG distance bands stay in
`kdef`. The curves are conditional on the production model (v3.0): a new model version needs `scoring_ev_fit.run_fit()` (the
seed's `version` changes).

### On the nightly (Wave I-D, M3, 2026-10-03; `scoring.price_projected`, flag `LEAGUE_LAB_EV_PRICING`, off)

**One entry point.** `scoring.price_projected(stats, scoring, position=None, *, ev=None)` prices every projected
stat line, on both sides: `projections.price(..., "proj_")` (the nightly: `predict_position`'s `proj_points` and the
ranges' anchor, `_oof_lines`, `house_rows`, the harness, signals' what-ifs) and `anyleague.price_lines` (My Week,
Waivers, Trades, rest of season, team units), plus the on-demand larger-role what-if (`decisions`). Actual lines
(`out_`) stay on `compute_points`: a bonus on an actual line happened or it did not. The engine:

* an MFL spec: `expected_frame(ev=True)`, always (unchanged);
* a Sleeper scoring, flag off (the default): the flat engine (`compute_points_frame`) — the pre-wave numbers to the bit;
* a Sleeper scoring, flag on, with a yardage or long-TD bonus (`ev_moves`): `expected_frame(ev=True)` on the spec of
  `projected_view(scoring)` — the flat engine's keys only, sorted, so only HOW a bonus is priced changes, never which
  keys count, and a house league prices exactly as the reference it is (`house_rows` checks it every night);
* a Sleeper scoring, flag on, with no such bonus (Scrubs, the Test League, ppr / standard / te_premium): the flat
  engine — unchanged to the bit by construction.

The flag is read at call time in each process: the nightly and the API must carry the same value.

**The ranges.** The P10 … P90 residual models are fitted around the priced line (`_quantile_features`). Under the flag
the anchor moves by the expected bonus, and `project` refits every residual model on the new anchor every night, so
the ranges are consistent after one nightly. Weeks already kicked off keep their stored rows and ranges (B5).

**The harness, both ways.** `calibration.oof_rows` (ranges and lines; the walk-forward of `backtest-v2`, kept per
row, because the rank buckets and the season totals need the rows), 2023–2025, both house leagues, one run per flag
state (17.5 minutes each on two cores). Flag off, its weekly scores reproduce all 432 stored v3.0 cells of
`ops.projection_backtest` exactly (Spearman, hit rate, MAE, 80% coverage). Flag on, **Scrubs is identical to the bit
in every column** (projection, P10 … P90, actual) and the stat lines are identical in both runs. The dynasty, with
actual = the 12 components priced + the 40+ TD bonuses Sleeper pays (`fct_player_game`; the harness's own actual
omits them, see below):

| Position | Spearman | Top-N hit rate | Weekly MAE | 80% coverage | 50% coverage |
|---|---|---|---|---|---|
| QB | 0.576 → 0.578 | 0.517 → 0.522 | 7.820 → 7.845 | 0.753 → 0.753 | 0.456 → 0.463 |
| RB | 0.692 → 0.692 | 0.645 → 0.643 | 4.685 → 4.707 | 0.799 → 0.803 | 0.511 → 0.519 |
| WR | 0.636 → 0.636 | 0.485 → 0.485 | 4.834 → 4.875 | 0.805 → 0.807 | 0.501 → 0.495 |
| TE | 0.596 → 0.596 | 0.474 → 0.469 | 3.504 → 3.511 | 0.813 → 0.813 | 0.517 → 0.517 |

Bias (actual − projected) and MAE by rank bucket within the week, and per player-season (the totals rest of season
and trades use; ranked by projected total within the season × position):

| Position | Bucket | n | Weekly bias | Weekly MAE | Seasons | Season bias | Season MAE |
|---|---|---|---|---|---|---|---|
| QB | top 6 | 324 | +0.07 → −1.29 | 9.02 → 9.10 | 18 | +30.4 → +9.0 | 48.0 → 42.4 |
| QB | 7–12 | 324 | +0.82 → −0.54 | 9.14 → 9.19 | 18 | +19.9 → +1.1 | 44.3 → 40.4 |
| QB | 13–24 | 648 | +1.24 → +0.45 | 8.31 → 8.34 | 36 | +19.1 → +5.5 | 41.4 → 39.8 |
| QB | 25+ | 725 | +0.58 → +0.29 | 6.27 → 6.26 | 171 | −0.4 → −2.7 | 15.8 → 16.0 |
| QB | all | | | | 243 | +6.2 → −0.4 | 24.1 → 23.3 |
| RB | top 6 | 324 | +1.34 → +0.36 | 8.09 → 8.12 | 18 | +45.3 → +32.2 | 57.0 → 55.3 |
| RB | 7–12 | 324 | +1.29 → +0.89 | 6.95 → 7.00 | 18 | +32.6 → +27.6 | 38.6 → 33.7 |
| RB | 13–24 | 648 | +1.40 → +0.84 | 6.38 → 6.35 | 36 | +26.7 → +16.8 | 36.9 → 31.0 |
| RB | 25+ | 3,199 | −0.24 → −0.34 | 3.77 → 3.79 | 383 | −3.6 → −4.8 | 13.0 → 13.0 |
| RB | all | | | | 455 | +2.1 → −0.3 | 17.6 → 16.9 |
| WR | top 6 | 324 | +1.65 → +0.74 | 8.66 → 8.90 | 18 | +38.5 → +23.0 | 56.6 → 52.4 |
| WR | 7–12 | 324 | +0.31 → −0.60 | 7.56 → 7.38 | 18 | +18.1 → +6.5 | 35.0 → 35.8 |
| WR | 13–24 | 648 | +0.82 → +0.29 | 7.30 → 7.38 | 36 | +20.2 → +10.9 | 31.1 → 27.9 |
| WR | 25+ | 5,818 | −0.22 → −0.38 | 4.19 → 4.23 | 615 | −3.0 → −4.7 | 16.1 → 16.2 |
| WR | all | | | | 687 | −0.2 → −2.9 | 18.4 → 18.3 |
| TE | top 6 | 324 | +0.91 → +0.65 | 6.30 → 6.34 | 18 | +28.6 → +24.2 | 39.8 → 37.8 |
| TE | 7–12 | 324 | +0.41 → +0.14 | 5.15 → 5.14 | 18 | +8.6 → +6.5 | 29.8 → 29.2 |
| TE | 13–24 | 648 | +0.80 → +0.77 | 4.46 → 4.47 | 36 | +15.6 → +12.3 | 25.9 → 23.5 |
| TE | 25+ | 2,370 | −0.03 → −0.05 | 2.64 → 2.64 | 309 | −1.2 → −1.1 | 8.7 → 8.9 |
| TE | all | | | | 381 | +2.3 → +1.7 | 12.8 → 12.6 |

Read: the season totals improve at every position (MAE −0.8 QB, −0.7 RB, −0.1 WR, −0.2 TE) and in 11 of the 12
top-24 buckets (WR 7–12 +0.8); the top-6 weekly bias falls RB +1.34 → +0.36, WR +1.65 → +0.74, TE +0.91 → +0.65;
both ranges hold their coverage (80%: 0.753–0.813, ±0.004; 50%: ±0.008); weekly start/sit is unchanged (Spearman
±0.002, hit rate ±0.005, weekly MAE +0.007 to +0.041). The QB top 6 goes +0.07 → −1.29, as M2 found: the QB line's
own over-projection (M1's v3.1 list), no longer hidden behind an unpaid bonus. With the harness's own actual (no 40+
TD bonus) the story is the same: top-6 bias RB +1.19 → +0.21, WR +1.43 → +0.51, QB −0.34 → −1.67; coverage 80%
0.758–0.813 → 0.759–0.813. These match M2's walk-forward (RB +0.31, WR +0.70, QB −1.39) within 0.1 although
`scoring_ev`'s constants were fitted on 2019–2025, i.e. in sample for these seasons: the in-sample curves do not
flatter the result.

**On the week-4 board** (the clone's `ops.projection_lines`): Scrubs moves 0 of 8,134 player-weeks (weeks 4–18). The
dynasty moves 8,037 of 8,134, by at most 1.63; the top 24 per position in week 5 by QB +1.01, RB +0.71, WR +0.73,
TE +0.18 a week (96 players: +0.66; none down), rest of season (weeks 5–18) for the top 24 by QB +11.9, RB +8.5,
WR +9.8, TE +2.4. A line projected past a threshold moves down: in week 4 two of the top 96 (Bijan Robinson
26.72 → 25.52 — a 100+ rushing-yard projection the all-or-nothing price paid in full). Josh Allen, week 4:
30.24 → 31.68.

**Not covered.** The residual models learn from the harness's actual, which carries no 40+ TD bonus (the outcome
columns of `mart_player_week_features` have no long-TD count): the ranges of a long-TD scoring sit below what Sleeper
pays by the bonus's average, 0.01 (TE) to 0.3 (QB) a game (both flag states; v3.1: price the actual's long TDs). K / DEF stay flat (`kdef`).
`dbt`'s `assert_projection_ranges_price_the_lines` (warn) re-prices the dynasty reference with the SQL macro (all
or nothing): with the flag on it warns on every dynasty row, by design, until it is limited to the scorings
`ev_moves` leaves flat. Sleeper's own projection in the record (`mart_projection_record`, `why`'s "Sleeper's
projection") is still priced all or nothing.

### The record's pricing column (Wave I-G, M4, 2026-10-04; `scoring.pricing_mode`, `ops.projections.pricing`)

**The column.** `pricing` (text, nullable) on `ops.projections`, `ops.projection_ranges` and `ops.projection_backtest`
says how a row's bonuses were priced: `flat` (all or nothing on the projected line) or `ev` (at their odds). The writer
sets it from `pricing_engine(scoring)` under the build's mode, with `spec` mapped to `ev` because an MFL spec is always
priced in expectation. K and DEF rows are always `flat` (`kdef`). A row written before the column existed is NULL,
which means flat. A frozen week keeps its rows and therefore its label. A range unit copied from the record keeps the
record's label. The writers add the column themselves (`add column if not exists`, also in `db migrate` and the two
marts' pre-hooks), so the hosted restore carries it. `mart_player_week_projections.pricing` carries the row's label.
`mart_projection_record.pricing` gives one label per league × week (every QB–TE row of a league-week is written by
one build), `mixed` if a week ever has two. A season row gets the scored weeks' label, or `mixed` when they differ.

**The mode.** `scoring.ev_pricing()`, M3's flag, is now a mode, resolved in this order:

1. The nightly writer's pinned mode. `projections.project` and `backtest` run under `pinned_pricing()`, which uses
   the env alone and defaults to flat. The writer never follows the record it is writing. So a rollback is "unset
   the env and re-run the nightly", and EV cannot keep itself on.
2. `LEAGUE_LAB_EV_PRICING` when it is set and non-empty. This is an override in either direction: `1` / `true` /
   `yes` / `on` means EV, anything else means flat.
3. The newest build in `ops.projections`: EV when any QB–TE row of the newest `fitted_at` says `ev`. Only Sleeper
   leagues count, because an MFL spec's `ev` says nothing about the build's mode.
4. Otherwise flat.

The record is read with one query (`RECORD_PRICING_SQL`), cached ten minutes per process. A failure (no database,
or no column before the first Wave I-G nightly) gives flat and is cached for a minute. The API reads the record
through its read-only `db.query`. The console and the CLI read it through `league_lab`'s connection, app role first.

`scoring.ev_for_week(season, week)` prices one week's lines. A week the record holds is priced as its rows were. A
week the record does not hold is priced as the newest build. `anyleague.price_lines` uses it per row: the frame's
`season` / `week`, or the board's week (`price_board`), or the record's newest season for a window frame that has
weeks but no season. `price_week`'s cache key carries the mode. `why.market_points` uses it for Sleeper's line.

**So the two sides agree by construction.** My Week, Waivers, Trades, rest of season and the player card price at
request time. Trends, the house board and the record were priced by the nightly. Both now use the same mode for the
same week. **Render needs no env change. The flip is the nightly's env alone**: `LEAGUE_LAB_EV_PRICING: "1"` in
`.github/workflows/nightly.yml`.

**The morning the record is half flat and half EV.** Take the first nightly after the flip, run during week 4.
Week 4 kicked off under flat and is frozen (B5): its rows stay flat and keep the label. Weeks 5–18 are rewritten
under EV. On the request side, from that nightly on:

* the newest build wins for every week it wrote;
* the frozen week is priced by its own label (week 4 stays flat on My Week and on the board alike);
* a frame with no week is priced as the newest build.

There is no window in which one side has flipped and the other has not. Rolling back works the same way in
reverse: weeks that kicked off under EV keep `ev`.

**Measured on the M4 clone** (`league_lab_m1`; `project` with the env on, against the flat build before it):

* Scrubs: 0 of 9,911 player-weeks moved, and 0 of 180 lineup totals.
* The dynasty: 7,464 of 9,911 player-weeks moved, all of them in weeks 5–18, by −1.26 to +1.63. Week 4 is
  unchanged because it is frozen. Lineup totals in weeks 5–18 rose by +4.97 per roster-week on average; Andrew's
  roster 12 went from 118.12 to 123.24 in week 5 and stayed at 111.15 in week 4.
* Under the record's mode, the week-5 top 24 moved as M3 measured: QB +1.01, RB +0.71, WR +0.73, TE +0.18
  (96 players, +0.66 on average, none down). Josh Allen in week 4 is 30.24 under the frozen flat label and 31.68
  priced at the odds; in week 5 he went from 22.85 to 23.76.
* The scenarios' base reproduces the stored projection to 0 under EV once the position rides along (`signals.py`,
  below).

**"Sleeper's projection"** (`why.market_points`: the card, rest of season, My Week, the Finder's market sanity bound)
is priced like ours. It goes through `price_projected` in the week's mode, and a K stays flat. In flat mode it gives
the pre-I-G number to the cent. Josh Allen's week-4 line (the fixture's invented line: 267 passing yards, 2.0 passing
TDs) in the dynasty is 31.58 flat and 33.20 at the odds (+1.62). Ours moves +1.44, so the ratio barely changes
(0.958 → 0.954). In Scrubs it is 25.50 both ways. In EV mode a long-TD bonus on Sleeper's line is priced the way
ours is: Sleeper's projected TDs × the measured share that long. Sleeper's own `*_tds_40p` columns are not used.

**Not covered.** The record's Sleeper side (`mart_projection_record.sl_priced`) is still the SQL macro, which pays a
bonus all or nothing. In an EV week ours is priced at the odds and Sleeper's is not. M2's measurements put the
effect at about ±0.02 on MAE and ±0.002 on Spearman. A few close start/sit calls could flip. The proposal for the PO:
a Python-priced `ops.market_record`, written by `project` for the league-weeks labelled `ev` (the pre-kickoff
snapshot already exists by then), coalesced in `sl_priced`. That change needs a `sources.yml` row.
*Built (M6, Wave I-H):* `projections.market_record` writes `ops.market_record` at the end of every `project`
(soft): for each house league-week labelled `ev`, Sleeper's last snapshot before the week's first kickoff, its QB–TE
lines priced with `price_projected(ev=True)` (`price_market`: the call `why.market_points` makes for that week);
`sl_priced` reads `coalesce(mr.sleeper_points, league_points(…))`, joined on the same snapshot (`fetched_at`) and only
when the week's label is `ev`. Flat weeks, Scrubs and every K / DEF keep the macro. Rewritten every run (the
snapshots are replayed from the archive each night); `sources.yml` has the row; `db migrate` and the mart's
pre-hook create the table.
`ops.projection_backtest` is rewritten only when the model version changes, so its v3.0 rows stay NULL, which means
flat, after the flip. Their numbers were priced flat, so the label is true.

**Found on the way.** `signals.scenarios` priced the scenario base without the position. Under EV the base then
used the pooled curves and missed the stored projection by 0.04. The scenario step failed (logged) and kept
yesterday's flat rows. The projection-marts step's test `scenario_base_is_the_projection` would then have failed the
first nightly after the flip. The position now rides along, as it does in `predict_position`. In flat mode nothing
moves, because the house leagues have no position premium.

## The Stats Explorer (sx1.0, II-3, Wave I-I, 2026-10-04; `api/league_lab_api/stats.py`, `GET /api/players?window=…`, Players · Stats)

The fifth review § 4: Players and Receivers become one research table, **Players · Stats**, with position presets
(WR / TE, RB, QB), whose players, NFL team, search, a window, totals or per game, minimum games, a column picker and 2–4
players side by side. The inventory of every column (status, source, coverage, permitted use) is
`docs/DATA_INVENTORY.md`; the definitions travel with the data as the API's `catalogue`.

**One source, one arithmetic.** Rows are `analytics.fct_player_game` (player × game, already on the hosted copy)
aggregated on request exactly as `mart_player_season` aggregates a season: counts summed over his game rows in the
window; the team's denominators (team targets, carries, air yards, red-zone targets / carries, charted first-read
targets, RB carries, inside-5 carries) summed over the games he **played**; then divided and rounded like Postgres
`numeric` (half away from zero, 4 places for shares). `api/tests/test_ii3.py` asserts the season window equals
`mart_player_season` for every QB / RB / WR / TE on the clone (2025 and 2026), column by column, so the table, the card
and the season table cannot drift.

**Multi-game shares** are the summed numerator over the summed denominator — never an unweighted mean of weekly
percentages (a test: 10 of 20 then 2 of 40 carries is 12 / 60 = 20%, not 27.5%). **Snap share is the one exception**:
nflverse publishes each game's snap share rounded to the percent, not the team's snap total, so a window's snap share
is the mean of his per-game shares over games with snap counts (each game weighted equally) — the card's Snap share.

**Windows.** *Season*: every regular-season week so far. *Last 3 / 5 games played*: his own last N appearances (a
player with fewer shows fewer). *Last 3 / 5 calendar weeks*: the last N weeks of the season with games, whatever he did
in them (a bye or a missed game leaves fewer games). *Week range*: calendar weeks lo–hi. The **G** column is always the
games he played in the window, and the screen states the window ("Last 3 calendar weeks (weeks 1–3)"), so "last 5"
never reads as five observed games. An appearance is an offensive snap or a pass, carry, target or kick
(`fct_player_game.played`).

**Per game** divides the window's total by the games he played in it; shares and rates keep their own denominators
(target share = targets / team targets in his games; yards per target = yards / targets). Points are this league's
scoring (the league mart for a house league, priced on request otherwise); points per game is the points of the games he
played ÷ those games, as `mart_league_player_season` does (the total beside it counts every point he scored).

**Carry share** includes quarterback scrambles and kneel-downs in the team's carries (nflverse `carries`; two-point
tries excluded) — the card's number. **Backfield carry share** (`rb_carry_share`) divides by the carries of his team's
RBs and FBs only. **Red-zone share** says which: targets (`red_zone_target_share`) or carries (`red_zone_carry_share`);
**red-zone opportunities** is a count, never a combined percentage. **First-read target share** is built from FTN's
charted targeted plays: of his team's charted targets thrown to the first read, the share thrown to him — it does not
know every play's first-read assignment. **Catchable-target rate** = catchable charted targets / his charted targets.
**Routes**: the estimates (`route_participation`, `tprr_proxy`, `yprr_proxy`) exist for completed seasons only
(participation is published after the postseason); in 2026 they are null with that reason, and the licensed `routes`
column is unavailable. **CPOE** is nflfastR's, attempt-weighted across games (close to, not equal to, the per-throw mean;
not Next Gen Stats'). NGS columns: § "Next Gen Stats" below (IL-1; they were planned here).

**Kyren Williams's carry share, reconciled.** The card's "Carry share" is `mart_player_availability.carry_share` =
`mart_player_recent_form.carry_share_std` = summed carries / summed team carries in his games this season; the Stats
table's season window is the same arithmetic from `fct_player_game`. On the clone (weeks 1–2): 23 of 57 = **40.4%** on
both (the weekly mean would be 40.4% too by coincidence: 37.9% and 42.9%); on the main database with week 3 in, the
card's **47.5%** is the table's number (the test `test_kyren_carry_share_card_and_table_agree` holds on any database).

**Unknown is null.** A zero denominator, a season before FTN charting (2022), a season without participation, a column
no feed supplies: `null`, shown as — with the catalogue's reason on hover; never 0. Sorting runs over the full filtered
set (nulls last) before the page is cut.

## Routes by coverage and touchdown points (rc1.0, SCT-2)

Every rate is a summed numerator over a summed denominator for the window; a zero denominator is null.

* `fdprr_proxy` = receiving first downs in games with participation ÷ `routes_proxy`.
* `yprr_man`, `yprr_zone`, `tprr_man`, `tprr_zone` = his receiving yards / targets on dropbacks with that label ÷ his
  dropbacks on the field with that label (`mart_player_game_coverage`). The label is nflverse participation's
  `defense_man_zone_type`: the defense's call on the play, not who covered him. An unlabelled dropback is in neither.
* All five are estimates (on the field for a dropback is not a route run) and exist for completed seasons only.
* `touchdown_points` = the league's price of his passing, rushing and receiving touchdowns with its long-touchdown
  bonuses, over games with points. Not in it: the yards and the catch on the same play, two-point tries, return and
  fumble-recovery touchdowns. `touchdown_points_share` = that ÷ his points in the same games; null when his
  points are zero or less, or less than the touchdown points (a share is a part of a whole).
* `separation_man` is unavailable: Next Gen Stats publishes one weekly separation with no coverage split.

### Next Gen Stats (ngs1.0, IL-1, Wave I-L, 2026-10-05; `analytics.mart_player_ngs_week`, `stats.py` § IL-1)

**The mart**: one row per gsis id × season × regular-season week from `stg_nflverse__ngs_passing` / `_rushing` /
`_receiving`, joined on gsis id (never by name); week 0 is NGS's own season aggregate (`is_season_aggregate`), which
the Stats windows never read. Postseason rows are left out (NGS numbers the playoffs from week 18 or 19). NGS publishes
a weekly row only for a qualifying player-week — in our data QBs with 15+ pass attempts, running backs with 10+ carries
(the rushing table has no QBs), WRs / TEs with 5+ targets (the receiving table has no running backs) — so a player-week
with no row is **unknown, not zero**.

**The window rule**: NGS's weekly values are already per-player aggregates, so a window is the mean of the weekly values
**weighted by the denominator NGS states**, over the weeks NGS published inside the window — never a mean of means:

| Column (registry) | Weekly value | Weight | History |
|---|---|---|---|
| `time_to_throw` (`ngs_time_to_throw`) | `avg_time_to_throw` (seconds) | NGS pass attempts | 2016 → |
| `ngs_cpoe` (`ngs_cpoe`) | `completion_percentage_above_expectation` | NGS pass attempts | 2016 → |
| `ryoe_per_attempt` (`ngs_ryoe_per_carry`) | `rush_yards_over_expected_per_att` | NGS carries | 2018 → (none for 2016–17) |
| `separation` (`ngs_separation`) | `avg_separation` (yards) | NGS targets | 2016 → |
| `yac_over_expected` (`ngs_yac_over_expected`) | `avg_yac_above_expectation` | NGS receptions (NGS's YAC is per catch) | 2016 → |

The sample travels with each row (`ngs_pass_weeks` / `ngs_pass_attempts`, `ngs_rush_weeks` / `ngs_rush_attempts`,
`ngs_rec_weeks` / `ngs_targets` / `ngs_receptions`) and the screen says it on hover ("NGS published 2 of his 2 games
(15+ pass attempts): 55 attempts, weighted by attempts"). A player with games and no published week in the window is
`null` (—) with the qualification as the reason; a season or selection NGS does not cover (the playoffs, RYOE before
2018) marks the column unavailable with its reason. These are context numbers, not talent scores (the review § 10).
The QB preset shows time to throw and the play-by-play `cpoe` (every passer has it); NGS's CPOE is in the picker.

### More columns, every one honest (adv1.0, IM-1, Wave I-M, 2026-10-06; `analytics.mart_player_game_advanced`, `stats.py` § IM-1)

Andrew, 2026-10-05: "upgrading the tables that are there to include more metrics." Fifty columns join the catalogue
(51 → 101), each with its definition, numerator, denominator, aggregation, source, status, positions, a `reason` when it
can be null, its **group** (the twelve in `stats.GROUPS`, which the catalogue follows in order) and, for a noisy rate, a
`minimum` (`{field, n}`: the sample below which the screen greys the number — e.g. EPA per target under 20 targets). The
inventory, with 2026 coverage on the clone, is `docs/DATA_INVENTORY.md`.

**Where the numbers come from.**
* `fct_player_game` (nflverse weekly stats + the play-by-play counts it already carried): receiving / rushing EPA
  (nflfastR), first downs, deep targets (20+ air yards), targets and carries inside the 10, and the line every rate
  below is built from.
* **`analytics.mart_player_game_advanced`** (new; one row per QB / RB / WR / TE / FB × game he played, 59,606 rows,
  9.3 MB on the clone, 2016 →) — numerators only, merged onto his game row by `stats.with_advanced`:
  * from `int_player_game_efficiency` (new, from `fct_play` with its eligibility flags): successful targets / carries /
    dropbacks (nflfastR's `success`: the play's EPA above 0), dropback EPA (the play's EPA on his dropbacks: passes,
    sacks, scrambles — a receiver's fumble after the catch counts against it, because nflfastR's `qb_epa` is not in
    `fct_play`), scramble yards; and his team's deep targets counted from his team's plays (an independent team total,
    never summed player rows). A separate model rather than columns on `int_player_game_pbp`: widening that one rebuilds
    `fct_player_game` and the 54 models under it, and widens `fct_player_game` on the hosted copy.
  * Pro Football Reference's weekly advanced stats (nflverse `pfr_advstats`, 2018 →, published in season), joined PFR id
    → gsis id through `analytics.player_id_map`, never by name. `has_pfr_rec` / `_rush` / `_pass` say PFR covered his
    game; a PFR count is divided only by the denominator of the games PFR covered (drops / targets in those games), so a
    game PFR has no row for is out of both — never a 0. Unmapped PFR rows are left out and counted
    (`dbt/tests/assert_pfr_advstats_rows_map_to_gsis.sql` warns above 0 in the newest season;
    `assert_pfr_advstats_map_share.sql` fails when more than 25 rows and more than 5% of the season's rows are unmapped —
    until 2026-11-30 the first failed above 25 rows, a count that grows every week: 26 of ~4,400 in week 12;
    `api/tests/test_im1.py`): 7 of 1,290 rows in 2026 on the clone (Matthew Hibner and Jack Strand, rookies the
    Sleeper-side map has not picked up — `int_pfr_gsis_map` knows them; Cody White, no PFR id in nflverse's players).
* `mart_player_ngs_week` gains `avg_time_to_los` and the receivers' `rec_avg_intended_air_yards`; the NGS window rule
  (§ "Next Gen Stats") covers the seven new NGS columns, each weighted by the denominator NGS states for it.
* This league's scoring (`research.league_games`) for expected points and the quarterback's rushing share.

**What PFR's weekly files carry** (read 2026-10-05, not assumed): receiving — drops, broken tackles, INTs and passer
rating when targeted; rushing — PFR's carries, yards before / after contact, broken tackles; passing — bad throws, his
receivers' drops, pressures, hurries, hits, blitzes, sacks. **Season files only** (no window can use them, so
`unavailable` with the reason): receiving yards before / after contact, on-target throws, pocket time. NGS publishes no
catch percentage over expected; no column claims one.

| Columns | Numerator / denominator (summed over the window first) | Notes |
|---|---|---|
| `receiving_epa`, `rushing_epa`, `dropback_epa` (+ per game) | EPA on his targets / carries / dropbacks | totals; the per-game twin divides by games played |
| `epa_per_target`, `epa_per_carry`, `epa_per_dropback` | that EPA / targets, carries, dropbacks | nflverse EPA for targets and carries; the play-by-play for dropbacks (same plays as `dropbacks`) |
| `receiving_success_rate`, `rushing_success_rate`, `passing_success_rate` | plays with EPA above 0 / targets, carries, dropbacks | the plays of `fct_play`'s flags |
| `receiving_first_downs`, `rushing_first_downs`; `first_downs_per_target`, `first_downs_per_carry` | nflverse first downs; / targets, carries | touchdowns count as first downs, as nflverse counts them |
| `wopr` | 1.5 × target share + 0.7 × air-yard share | each share summed / summed over the window, then combined (nflverse's weekly `wopr` is not averaged) |
| `racr` | receiving yards / receiving air yards | null when his air yards are zero or negative |
| `deep_targets`, `deep_target_share`, `deep_target_rate` | targets 20+ air yards; / the team's deep targets in his games; / his targets | team total from the plays |
| `inside_10_targets`, `inside_10_carries` | targets, carries at the opponent's 10 or closer | counts (+ per game) |
| `receiving_td_rate`, `rushing_td_rate` | TDs / targets, carries | |
| `yards_per_reception`, `yards_per_touch` | receiving yards / receptions; rushing + receiving yards / carries + receptions | |
| `adjusted_yards_per_attempt`, `td_rate`, `int_rate`, `sack_rate` | (yards + 20 × TD − 45 × INT) / attempts; TD / attempts; INT / attempts; sacks / (attempts + sacks) | PFR's AY/A formula; the official sack rate's denominator (scrambles out) |
| `scramble_yards` | rushing yards on his scrambles | play-by-play |
| `rushing_points_share` | his rushing line priced in this league's scoring / his fantasy points, the games he played with a points row | the same pricer as the league's points (`research.price_games`); rushing bonuses in, fumbles out; adv1.1: null unless his total is above 0 and the rushing points are between 0 and the total (with passing points below zero they are not a part of it; adv1.0 printed 150%) |
| `expected_points`, `points_over_expected` (+ per game) | expected points over his games with an expected value; his points − expected points on those same games | per game divides by those games |
| `cushion`, `ngs_intended_air_yards` (WR / TE), `rush_efficiency`, `stacked_box_rate`, `time_to_los` (RB), `aggressiveness`, `ngs_pass_intended_air_yards` (QB) | NGS's weekly value × NGS's weight / the weight, NGS-published weeks only | `aggressiveness` and `stacked_box_rate` are kept as fractions (NGS states percent) |
| `drops`, `drop_rate`, `broken_tackles`, `broken_tackle_rate`, `yards_before_contact_per_carry`, `yards_after_contact_per_carry`, `bad_throw_rate`, `times_pressured`, `pressure_rate` | PFR's counts / targets, touches, PFR carries, attempts, dropbacks **in the games PFR covered** | `bad_throw_rate` keeps spikes and throwaways in the attempts (PFR's own rate leaves them out, so ours reads a little lower); `pressure_rate` divides by the play-by-play's dropbacks (attempts + sacks + scrambles) |

**Positions.** Receiving-only columns (targets and the rates on them, air yards, red-zone targets, charting) now list
RB / WR / TE: a QB row no longer carries them, and the QB preset's Full table does not show them.

**Presets** keep their keys and lead with 14 columns each (WR / TE: games, points, targets, target share, receptions,
receiving yards and TDs, aDOT, air-yard share, WOPR, EPA per target, snap share, separation, YAC over expected; RB:
… carries inside the 10, EPA per carry, RYOE per carry; QB: … AY/A, EPA per dropback, rushing share of his points, time
to throw, CPOE), and carry `full` — every column that applies to the position and is available this season, in
catalogue order (`stats.presets(catalogue)`; the API's `presets` are the season's). `GET /api/players.csv` streams the
same frame (the preset's columns, `view=full`, or `cols=`; `per_game=1`; a header of labels; unknown = an empty cell;
a text cell starting `=`, `+`, `-` or `@` is prefixed with `'`).

**Before the nightly builds the mart** (the hosted copy today): the columns it feeds are `null` with "These columns
arrive with the nightly update; they are not on this copy yet." and the catalogue marks them unavailable, so the Full
table leaves them out — the request never fails (`test_before_the_nightly_builds_the_mart_the_columns_say_why`).

**Cost.** The season frame (`memo` region `stats`) widens from 56 to 89 columns: as the budget counts it, 2026 weeks
1–4 0.59 → 0.93 MB, a full season (2025) 2.53 → 3.95 MB. The window's aggregate is NFL-wide, so it is now kept per window
(new region `stats_agg`, at most 8 windows, 0.63 MB for 2026's season window, 0.81 MB for 2025's): a second league or
preset on the same window skips it. `/api/players?position=WR&window=season` on the clone (TestClient, Scrubs, base and
branch alternated in fresh processes on the loaded box): cold 0.34–0.61 s → 0.62–0.88 s, warm (median of 5) 0.15–0.28 s
→ 0.08–0.11 s; the 50-row answer 124 → 217 KB before gzip (the catalogue's 101 entries are most of the growth).

## Role, opportunity vs production, contingent upside (role1.0, IL-1, Wave I-L, 2026-10-05; `league_lab.roles`, the card's `role` section)

The fifth review § 10's first three analytics, as **labels about the past** — no model feature, no change to a
projection, no probability, never "due for regression" or "will continue". The drawer's **Role** block (after the
projection and its "Why this number"); the console's page does not draw it.

* **Role change** (`role_change`): recent = his last 2 games with an offensive snap (a game with no snap count counts
  when he played); earlier = his games before them this season, **at least 3** (else "Too early to say", with the
  counts). Per game: carries, targets, red-zone touches (red-zone carries + targets: a count), and snap share (the mean
  of per-game shares). A change is **named** only when the recent sample is 2 games **and** the difference exceeds one
  standard deviation of his earlier games (n − 1) **and** clears a floor (1.0 carries or targets per game, 0.5 red-zone
  touches per game, 5 points of snap share — so a receiver's 0 → 0.5 carries is not a change). Otherwise "steady"
  with both numbers and his usual swing. The headline leads with the position's first metric that changed (RB:
  carries; WR / TE: targets; QB: carries).
* **Opportunity vs production** (`opportunity_vs_production`): over his games on his current team this season, his
  share of his position group's opportunities (targets + carries, + pass attempts for a QB; WR and TE together) against
  his share of the group's fantasy points in **the league's scoring**. Labels: **production ahead of his volume**
  (points share ≥ opportunity share + 5 points and ≥ 1.25 ×), **volume ahead of his production** (≤ − 5 points and
  ≤ 0.8 ×), else **in line**; both shares printed, 2 games minimum. Beside it, from `fct_team_game`'s totals: his share
  of the whole team's targets + carries and his red-zone share (carries for RB / QB, targets for WR / TE). The group's
  points are summed player rows (no team table holds a position's points); every opportunity denominator for the team
  share is `fct_team_game`'s.
* **Contingent upside** (`pick_teammate`, `contingent_upside`): the teammate on his current team at his position (WR or
  TE for a receiver) with the highest opportunity share this season (targets for WR / TE, targets + carries for RB, pass
  attempts for QB). From 2024, same team only: the games he played while the teammate was on the roster that week
  (`player_team_history`: active, reserve or inactive) and did not play. With **2 or more**: his per-game opportunity
  and points (league scoring) in them against the games they both played, with the counts and the seasons ("in the 5
  games without Tee Higgins (2024), 10.0 targets and 17.7 points per game, against 11.0 and 19.1 in the 21 games with
  him (2024–25)"); fewer: "no games without X to go on". The words say what is assumed: same team, the games X missed
  while on the roster, not a forecast.

## The context record (cx1.0, IO-1, Wave I-O, 2026-10-06; `league_lab.context_record`, `ops.context_record`, `ops.context_grade`, `GET /api/context/record`)

Two kinds of context were shown without a grade: the **cornerback call** (the matchup board, the home, DFS) and DFS's
**"Worth a look"** (`dfs.worth`). This section grades both, says what changed because of it, and defines the record
that keeps grading them from now on. Everything below is reproducible with `league-lab context-record` on a database
with 2025 and 2026 through week 4 (the sandbox's `league_lab_im1`); the seed of the bootstrap is fixed (20261006).

### What the call knew (the look-ahead finding)

`mart_cb_matchups` builds the **call** from inputs before the game (the opponent's depth chart: the last snapshot
before kickoff; where his targets went: since the start of last season, before the week) — clean. But the **corner's
rank and quarter** come from `mart_cb_rankings` window `two_seasons` *of that season*: the season before plus the
season **as it stands now**, the week itself and every later week included. For a past week that is **look-ahead**
(for the next week to kick off it is not: the season so far is all that exists). Size: of 2,557 called receiver-weeks
of 2025, **497 (19%) carry a different quarter** than the one known before the game; of 598 in 2026 weeks 1–4, 63 (11%).

**What was done**: `context_record.cb_rank_asof(season, week)` recomputes the same ranking — the same pool (≥ 20
coverage snaps per team game, a target, a cornerback in at least half his games), the same three z-scores, the same
opponent adjustment (the offense's WR + TE yards per target over the game's season and the one before, the game left
out), the same quarters — from the games **before** the week only (the opponent adjustment too). Check: at the end of
a season it equals the mart **exactly** (2025: 64 of 64 ranked corners, the same rank and quarter; 2026: 69 of 69).
The grade uses only the as-of quarter. Test: a week's own games never enter its rank
(`tests/test_io1_context_record.py::test_asof_rank_never_reads_the_week_itself_or_later`).

The other inputs, rebuilt as-of: the defense against his position = the screen's rank
(`mart_defense_vs_position_current`: every defense's season-to-date points allowed per game to the position, ranked
among all of them) from each defense's latest game before the week (`context_record.defense_rank_asof`; for 2026 week
5 it equals the live mart, 160 of 160 defense-positions) — the same points allowed the projection reads as
`opp_allowed_std`; the role trend = `dfs.role_trend` on his games of the season before the
week, **routes per dropback left out** (the participation file arrives after the season: the live screen never had it);
the weather = the last forecast fetched before kickoff (`int_game_weather.forecast_*`) when one was kept.
**Not rebuilt as-of**: the betting line (`dim_game` keeps nflverse's closing line — later than a Thursday freeze for
a Sunday game); the weather for 2025 (no forecasts were kept: a rebuilt 2025 week has no weather signal; weather can only
remove a player from the list); the availability overlay that turns a call into "no call" when a named corner is not
expected to play, and the list's "who cannot play" filter (the report as it stood is not kept).

### How it is graded

The projection made before the game, in **Half PPR** (`ref:half`, the reference scoring the site opens on = the
League of Scrubs' scoring): 2025 from `ops.calibration_oof` (the production v3.0 fit on 2016–2024 applied walk-forward,
as-of features); 2026 from `ops.projections` (weeks 1–3: the v2.0 refit of 2026-09-26, labelled `refit` — fitted on
completed seasons with as-of features, but after those weeks kicked off, so not a kickoff record; week 4: the board
frozen at kickoff). **Miss** = actual − projected, both priced the same way (the projected components; no 2-point
conversions). Only player-weeks with a projection and a final game count. **Interval**: 95% bootstrap, 2,000 draws,
**resampling whole games** (every receiver of a drawn game comes along). **vs rest** = the group's mean miss minus the
mean miss of the comparison group (the other called receivers; for the list, everyone else at the position), with its
own game-resampled interval — the projection's own bias at the position cancels. **Scored above** = miss > 0. About
35% of receivers score above their projection in any group: the projection is a mean and the outcome is skewed right,
so compare a group's share with the rest's, never with 50%.

### The corner calls (receiver-games with a call, 2025 and 2026 weeks 1–4)

| Certainty | Corner's quarter (as-of) | n | games | Mean miss (95%) | Scored above | vs the other called receivers (95%) |
|---|---|---|---|---|---|---|
| likely | shutdown | 99 | 72 | −0.59 (−1.58 to +0.42) | 35 (35%) | −0.39 (−1.39 to +0.72) |
| likely | solid (average) | 133 | 100 | +0.32 (−0.61 to +1.33) | 46 (35%) | +0.57 (−0.48 to +1.63) |
| likely | target (easy to throw on) | 79 | 61 | −0.23 (−1.32 to +0.95) | 31 (39%) | −0.02 (−1.11 to +1.22) |
| likely | unranked | 160 | 109 | +0.60 (−0.32 to +1.56) | 69 (43%) | +0.88 (−0.02 to +1.80) |
| unclear | shutdown | 323 | 166 | −0.58 (−1.17 to 0.00) | 107 (33%) | −0.43 (−1.05 to +0.21) |
| unclear | solid | 516 | 229 | +0.17 (−0.32 to +0.71) | 223 (43%) | +0.50 (−0.05 to +1.12) |
| unclear | target | 271 | 141 | −0.76 (−1.40 to −0.05) | 89 (33%) | −0.63 (−1.35 to +0.08) |
| unclear | unranked | 609 | 238 | −0.37 (−0.82 to +0.07) | 214 (35%) | −0.21 (−0.75 to +0.29) |
| any | shutdown | 422 | 180 | −0.59 (−1.07 to −0.08) | 142 (34%) | −0.46 (−1.02 to +0.14) |
| any | solid | 649 | 242 | +0.20 (−0.22 to +0.65) | 269 (41%) | +0.59 (+0.10 to +1.12) |
| any | target | 350 | 146 | −0.64 (−1.21 to −0.07) | 120 (34%) | −0.51 (−1.15 to +0.09) |
| any | unranked | 769 | 249 | −0.16 (−0.59 to +0.27) | 283 (37%) | +0.08 (−0.43 to +0.55) |
| — | every called WR | 2,190 | 335 | −0.21 (−0.47 to +0.04) | 814 (37%) | |
| — | every WR with a projection | 2,921 | 335 | −0.31 (−0.50 to −0.11) | 1,013 (35%) | |

**The finding: no measurable effect.** A likely shutdown corner: −0.39 points against the other called receivers
(−1.39 to +0.72, 99 games); a likely easy corner: −0.02 (−1.11 to +1.22, 79 games). The direction the words imply is not
there: receivers facing an "easy" corner (any certainty) did no better than the rest (−0.51, −1.15 to +0.09), about as
much below as those facing a shutdown one (−0.46). The one interval clear of 0 is the middle quarter (solid, +0.59,
+0.10 to +1.12) — the tier that carries no direction, one of 12 cells tested at 95%, where one is expected by chance;
it is not acted on. By season (the same rule): 2025 alone, likely shutdown −0.15 (−1.22 to +0.95, 73), likely easy −0.56
(−1.63 to +0.60, 56); 2026 weeks 1–4, 26 and 23 games — too few to say anything. **In Standard scoring** (2025 only:
the same walk-forward fit's component lines re-priced with the seed `standard` through `calibration.oof_rows`, which
reproduces the Half PPR rows exactly): likely shutdown −0.19 (−1.10 to +0.72, 73), likely easy −0.58 (−1.50 to +0.42,
56) — the same answer. One cell worth watching, not acted on: a likely call on an **unranked** corner (a backup or a
new starter with too few snaps to rank) +0.88 against the rest (−0.02 to +1.80, 160 games; 2025 alone +1.22, +0.20 to
+2.30) — no tone is attached to "unranked" and the list never used it. The projection already counts the defense
against his position; whatever a corner's quarter adds beyond it is smaller than these samples can see.

### "Worth a look" (rebuilt with Wave I-N's rule — the corner counting)

Rebuilt each week from the as-of inputs above, through the screen's own functions (`dfs.signals`, `dfs.worth`), and
listed as the screen lists it (the top 8 per position by projection; never more than 8 were flagged in a week, so
listed = flagged). 2025 weeks 1–18 and 2026 weeks 1–4; the role trend first exists in week 5 of each season.

| Group | n | games | Mean miss (95%) | Scored above | vs comparison (95%) |
|---|---|---|---|---|---|
| listed | 37 | 29 | +0.40 (−1.47 to +2.51) | 15 (41%) | |
| everyone else at the position (WR) | 2,884 | 335 | −0.31 (−0.51 to −0.12) | 998 (35%) | listed +0.72 (−1.10 to +2.72) |
| everyone else projected 6+ points | 1,219 | 335 | −0.23 (−0.64 to +0.16) | 494 (41%) | listed +0.63 (−1.25 to +2.71) |

**Not distinguishable from chance** (in Standard scoring, 2025: −0.44 against the rest, −1.82 to +0.93, 28 games).
Every listed player is a receiver (only receivers get a corner call); all 37 had a
likely easy corner, 16 a favourable defense, 17 a team expected to score 26+, 11 a role up. By season: 2025, 28 listed,
10 above, −0.55 against the rest (−2.09 to +0.89); 2026 weeks 1–4, 9 listed, 5 above, +4.57 (−1.44 to +10.47).

### What changed because of it

* **The cornerback call no longer counts toward "Worth a look"** (`dfs.WORTH_IGNORES = {"corner"}`), neither as the
  favourable signal outside the projection nor as the difficult one that rules a player out. It was the only signal
  both outside the projection and able to be favourable (routes per dropback is unavailable during the season), so
  **the list is empty** and the screen says why. The rule was not tuned on these weeks: the change follows from the
  corner's grade alone; no other rule was tried in its place. (Looked at, not adopted: two favourable signals with the
  corner left out — all of them already in the projection — 829 player-weeks, +0.43 against the rest, +0.03 to +0.81:
  found on the weeks it is graded on, barely clear of 0, and a list of what the projection already holds. The record
  stores every signal, so it can be graded out of sample from 2026 week 5 before anyone adopts it.)
* The corner stays on each receiver as **context with its grade** (the chip loses its colour when its quarter's row
  holds 0; its words say "Graded: no measurable effect (…)").
* `ops.context_record` keeps **both** verdicts every week (`worth` / `listed`: today's rule; `worth_corner` /
  `listed_corner`: Wave I-N's), so the corner's list keeps being graded on weeks it has not seen.
* **Fix round (PO, after the merge)**: "Worth a look" is **off the screen** (a card empty by rule every week is
  clutter); one line under the board's intro (and a published slate's) says so with the record's numbers
  (`ops.context_grade` kind `summary`, grp `worth_off`; `summary()["worth"]["line"]`; no line without the record). The
  corner is **information**: DFS sends its signal with no tone (never green / red, nothing sorts or filters on it) and its
  quarter for the chip's words. The record adds **`worth_two`** — the candidate "two or more favourable signals other than
  the corner" (in-sample 829 player-weeks, +0.43, +0.03 to +0.81; rows written before the column are derived from their
  stored signals) — and the grade adds **out-of-sample** rows read only from weeks frozen before kickoff (2026 week 5 on):
  kind `worth_live` (grp `listed_corner`, `two`) and `corner_live` (per likely / unclear × quarter). What 2026 weeks 5–8
  can answer: the candidate gets about 50 player-weeks per week (52 frozen for week 5), ~200 by week 8, an interval about
  ±0.8 points — enough to see an edge near a point, not to confirm the +0.4 seen in-sample; the corner's list gets 2–4 per
  week (4 in week 5), too few to say anything on its own; likely shutdown / easy corners about 4–7 per week each (6 and 7 in
  week 5), which narrows the pooled corner intervals a little and cannot change their answer unless the effect is over a
  point.

### The record (`ops.context_record`) and the stored grade (`ops.context_grade`)

One row per player-week with a priced projection and a signal: the signals as the DFS screen shows them (jsonb: signal,
tone, words, in the projection), the defense's tone, the corner's certainty / quarter / rank / pool size, the role trend,
the game's tone, the weather's tone, `worth` / `listed` and `worth_corner` / `listed_corner`, the Half PPR projection at
the freeze and its model version, `record_source`, `as_of`, `first_kickoff_at`, and after the game `actual_points`,
`miss`, `graded_at`. **The freeze rule is `ops.lineup_record`'s** (`context_record.record_plan`): the next week to kick
off is rewritten by every run until its first kickoff (`kickoff`); a week that has kicked off and is stored is never
rewritten (only its actuals filled once final); a played week with nothing stored is rebuilt once from the as-of inputs
and labelled `reconstructed` (`as_of` = one second before its first kickoff). Every run then replaces
`ops.context_grade` (≈20 rows: per certainty × quarter, per quarter, per rule, and the two sentences) — what the site
reads. Sizes on the sandbox: 8,790 rows, 5.6 MB (2025: 5,829; 2026 weeks 1–4: 2,393; week 5: 568); about 570 rows and
0.35 MB a week. First run 31 s (22 weeks rebuilt), then 2–3 s a night.

### Weather on DFS (`analytics.mart_game_weather`)

One row per game of the current season and the one before (557 rows, 192 kB): `int_game_weather`'s value for the game
and its roof, the teams, `forecast_at`. DFS flags an outdoor game's **forecast** (`dfs.weather_flag`, unchanged) at wind
15 mph or more, precipitation 0.1 in or more, snow, below 32 °F (cold alone carries no tone); wind, rain or snow is
difficult for a passer or a receiver. What the marks rest on (2016–2025 regular season, observed weather, per game,
both teams' passing, not adjusted for who played): yards per attempt 7.34 in domes (759 games), 7.13 under 10 mph
(1,329), 6.86 at 10–15 (407), 6.79 at 15–20 (120), 6.16 at 20+ (24); EPA per attempt +0.044 under 10 mph, −0.030 at 15–20,
−0.120 at 20+; precipitation 0.1 in or more 6.48 yards per attempt (90 games) against 7.07 (1,790). **Not in the
projection**: projection v3 reads no `wx_` column (`tests/test_io1_context_record.py::test_weather_is_not_in_the_projection`);
plan D3 tested the group and did not keep it. A forecast can miss (the train / serve gap above, § Weather). The weather
flag is not graded (2025 kept no forecasts). `wx_code` is the highest WMO code of the game's hours, for the stadium photos only
(docs/HOME_FIELD.md); null for a dome or a stadium's own report.

## Trends and the role trend, graded (cx1.1, IP-3, Wave I-P, 2026-10-07; `league_lab.context_record` § IP-3, `ops.context_record` trend columns, `ops.context_grade` kinds `trend` / `trend_raw` / `role`)

Two more things the app says imply something about next week and had never been graded: **Trends' "below / above
expectation"** (`GET /api/trends`: his points per game minus his expected points per game — what his targets and
carries are usually worth, ffverse's per-game expected stats priced in the scoring — over the season so far;
`mart_league_player_season.diff_per_game`, both sides over the games with an expected value (`games_with_expected`: the row's
`actual_per_game`, not `ppg`, which is over every game he played); the screen calls it below / above past 0.5 per game, `research.NEAR`) and
the **role chips' "role up / down"** (`role_trend.role_trend`: his last two games against his games before them; DFS and
the Stats Explorer's "Role change"). Method = cx1.0's: as-of inputs, the miss against the projection made before the
game, intervals from bootstraps, every group against the rest and never against 50%.

### What a past week's tag knew (the look-ahead check)

* **The tag itself is never stored for a past week.** `mart_league_player_season` (and the Trends page for a past
  `season=`) holds the season **as it stands now**: read as "what Trends said in week W" it would be look-ahead (the
  week and every later game inside it). For the next week to play it is clean (the games so far are all that exist).
  **What was done**: the tag is rebuilt for every past week from his games **before** the week only
  (`context_record.asof_trend` / `trend_asof_week`), in Half PPR, with the reason the screen prints
  (`trend_reason` = the category of `research.trend_cause`, the same rules in the same order; a test checks the two
  agree). Test: a week's own game, and every later one, never enters its own tag
  (`tests/test_ip3_trend_record.py::test_a_weeks_own_game_never_enters_its_own_tag`).
* The reason's quarterback change reads `mart_player_week_features.pn_qb_changed` **for the week itself** — a
  projection input, built before kickoff (as-of by construction).
* Expected points per game come from ffverse's model of each game's own plays (we do not refit it; its training seasons
  are ffverse's): a past game's value never reads a later game.
* The role trend: `role_trend` on his games of the season before the week, routes per dropback left out (the
  participation file arrives after the season; the live screen never had it) — as cx1.0 rebuilt it.
* The projection made before each game: 2023–2025 `ops.calibration_oof` (walk-forward, v3.0, each season fitted on the
  ones before it); **2021–2022 projected walk-forward tonight in memory** with the same code
  (`calibration.oof_rows(..., ranges=False)`, today's `MODEL_VERSION` v3.3, fitted on 2016 up to the season before; not
  stored); 2026 `ops.projections` (weeks 1–3 the `refit` labelled in cx1.0 — fitted after those weeks kicked off — week 4
  the kickoff board). Two model versions are mixed across seasons: read the per-season rows below with that in mind.
  Sanity: the projections' miss over every graded player-game, by season 2021 … 2026 — mean absolute 4.26, 4.11, 3.99,
  4.11, 3.97, 4.20; mean −0.10, −0.18, −0.05, +0.02, −0.15, +0.13: the in-memory 2021–2022 fit is in line with the stored
  seasons.
* Actual points: Half PPR priced from the stat line exactly as the projection's (no 2-point conversions); so the gap
  here is Trends' gap in Half PPR, not each league's scoring.

### How it is graded

Every player-week (QB / RB / WR / TE, regular season, a played game) with the tag as it read before the week. **Next k
games** = this week's game and his next k − 1 played games of the season, all with a projection (fewer left: not in the
k row). **(a) Miss** = mean over those games of (actual − the projection made before each game): does the projection
already know? **(b) Raw** = his points per game over them minus his points per game before the week (regression to the
mean, for the sentence). **vs the rest** = the group's mean minus the mean of every other tagged player-week at the same
positions (below vs near + above; the projection's bias at a position cancels). **Interval**: 95% bootstrap, 2,000
draws, **resampling whole player-seasons** (his overlapping next-k windows come along together). Pre-registered
subsets (the brief's): gap size (terciles of |gap| within the tag), position, reason — 11 per tag, 22 in all, each at
k = 1, 2, 4 (66 cells): about 3 would clear 0 at 95% by chance. Looked at besides, as checks (not subsets to act
on): each season alone, the "near" group alone as the comparison, the projection's level held fixed, and games before
the week 1–3 against 4+ (4 cells). For the role trend: trend × position (6 subsets, 18 cells).

### "Below / above expectation" (2021–2025 and 2026 weeks 1–4, Half PPR)

| Tag | Next | n (players) | Raw: pts/g next − before (95%) | Miss vs projection (95%) | Scored above (rest) | vs the rest (95%) |
|---|---|---|---|---|---|---|
| below | 1 | 11,129 (2,134) | +1.19 (+1.07 to +1.32) | −0.16 (−0.28 to −0.04) | 37% (40%) | **−0.27** (−0.43 to −0.12) |
| below | 2 | 9,840 (1,933) | +1.30 (+1.17 to +1.43) | −0.09 (−0.21 to +0.04) | 41% (42%) | **−0.23** (−0.38 to −0.07) |
| below | 4 | 7,607 (1,575) | +1.45 (+1.30 to +1.61) | 0.00 (−0.13 to +0.14) | 42% (45%) | **−0.18** (−0.35 to −0.02) |
| above | 1 | 7,687 (1,594) | −1.54 (−1.69 to −1.39) | +0.24 (+0.09 to +0.40) | 42% (37%) | **+0.36** (+0.17 to +0.53) |
| above | 2 | 6,921 (1,484) | −1.57 (−1.73 to −1.40) | +0.25 (+0.09 to +0.40) | 44% (41%) | **+0.31** (+0.13 to +0.49) |
| above | 4 | 5,516 (1,219) | −1.60 (−1.79 to −1.41) | +0.30 (+0.14 to +0.48) | 47% (43%) | **+0.30** (+0.12 to +0.49) |

(near, |gap| ≤ 0.5: 6,897 player-weeks; no game before the week: 3,955.) By season, next game, vs the rest — below:
2021 −0.76 (−1.12 to −0.39), 2022 −0.01 (−0.30 to +0.31), 2023 −0.41 (−0.77 to −0.05), 2024 −0.40 (−0.80 to −0.03),
**2025 +0.22 (−0.14 to +0.55)**, 2026 wk 1–4 −0.17 (−0.90 to +0.56); above: 2021 +0.53 (+0.07 to +1.00), 2022 +0.20
(−0.18 to +0.56), 2023 +0.66 (+0.22 to +1.08), 2024 +0.64 (+0.21 to +1.07), **2025 −0.17 (−0.51 to +0.18)**, 2026 wk 1–4
−0.10 (−0.89 to +0.72). Checks: against "near" alone, below −0.13 (−0.30 to +0.03), above +0.28 (+0.09 to +0.47);
with the projection's level held fixed (the miss minus the mean miss of his position × projection decile), below −0.26
(−0.42 to −0.11), above +0.32 (+0.14 to +0.50) — not an artefact of who gets projected high. By games before the week:
1–3 games, below −0.10 (−0.34 to +0.13), above −0.03 (−0.30 to +0.25); 4+ games, below −0.35 (−0.54 to −0.15), above
+0.53 (+0.31 to +0.75).

| Tag | Group | n | Raw next game (95%) | vs the rest, next game (95%) | vs the rest, next 4 (95%, n) |
|---|---|---|---|---|---|
| below | small (gap −1.07 to −0.50) | 3,712 | +0.78 (+0.60 to +0.98) | −0.25 (−0.45 to −0.06) | −0.26 (−0.43 to −0.08, 2,413) |
| below | middle (−1.97 to −1.07) | 3,707 | +1.14 (+0.94 to +1.35) | −0.18 (−0.41 to +0.03) | −0.14 (−0.36 to +0.09, 2,462) |
| below | large (below −1.97) | 3,710 | +1.65 (+1.41 to +1.88) | −0.39 (−0.63 to −0.14) | −0.16 (−0.42 to +0.10, 2,732) |
| above | small (+0.50 to +1.08) | 2,562 | −0.35 (−0.56 to −0.13) | +0.16 (−0.05 to +0.39) | +0.19 (−0.01 to +0.39, 1,697) |
| above | middle (+1.08 to +2.16) | 2,562 | −0.88 (−1.13 to −0.63) | +0.40 (+0.15 to +0.66) | +0.24 (+0.02 to +0.46, 1,845) |
| above | large (above +2.16) | 2,563 | −3.40 (−3.71 to −3.10) | +0.50 (+0.18 to +0.82) | +0.45 (+0.14 to +0.75, 1,974) |
| below | QB | 1,775 | +1.21 (+0.77 to +1.61) | +0.18 (−0.38 to +0.75) | +0.45 (−0.18 to +1.09, 1,141) |
| below | RB | 2,779 | +1.21 (+0.96 to +1.47) | −0.51 (−0.85 to −0.18) | −0.30 (−0.64 to +0.05, 1,908) |
| below | WR | 4,638 | +1.18 (+1.01 to +1.35) | −0.21 (−0.44 to +0.03) | −0.24 (−0.47 to +0.02, 3,206) |
| below | TE | 1,937 | +1.18 (+0.99 to +1.39) | −0.39 (−0.65 to −0.13) | −0.31 (−0.59 to −0.01, 1,352) |
| above | QB | 681 | −2.09 (−2.72 to −1.44) | −0.25 (−0.86 to +0.39) | −0.51 (−1.19 to +0.16, 482) |
| above | RB | 1,877 | −1.52 (−1.87 to −1.19) | +0.59 (+0.20 to +0.98) | +0.44 (+0.06 to +0.82, 1,364) |
| above | WR | 3,469 | −1.63 (−1.85 to −1.41) | +0.45 (+0.17 to +0.72) | +0.43 (+0.13 to +0.69, 2,511) |
| above | TE | 1,660 | −1.16 (−1.44 to −0.89) | +0.22 (−0.08 to +0.54) | +0.33 (−0.01 to +0.68, 1,159) |
| below | reason: touchdowns | 2,401 | +1.76 (+1.52 to +2.02) | −0.37 (−0.61 to −0.12) | −0.22 (−0.48 to +0.04, 1,683) |
| below | reason: quarterback | 1,430 | +0.87 (+0.59 to +1.16) | −0.61 (−0.90 to −0.33) | −0.34 (−0.62 to −0.08, 915) |
| below | reason: share fell | 1,286 | +0.31 (−0.01 to +0.66) | −0.71 (−1.05 to −0.35) | −0.28 (−0.58 to +0.04, 906) |
| below | no reason named | 6,012 | +1.23 (+1.06 to +1.40) | −0.07 (−0.28 to +0.12) | −0.11 (−0.31 to +0.10, 4,103) |
| above | reason: touchdowns | 2,054 | −3.35 (−3.71 to −2.99) | +0.70 (+0.33 to +1.05) | +0.57 (+0.20 to +0.93, 1,575) |
| above | reason: quarterback | 712 | −1.92 (−2.36 to −1.45) | −0.09 (−0.49 to +0.31) | +0.24 (−0.11 to +0.60, 486) |
| above | reason: share rose | 1,570 | −0.33 (−0.65 to −0.02) | +0.42 (+0.10 to +0.75) | +0.24 (−0.04 to +0.53, 1,083) |
| above | no reason named | 3,351 | −0.92 (−1.13 to −0.72) | +0.23 (+0.02 to +0.46) | +0.20 (−0.02 to +0.40, 2,372) |

**The finding.** The gap does close in part — raw, players below expectation scored 1.2 more per game the next week
than before, those above 1.5 less (the bigger the gap, the bigger the move) — **and the projection already expects
that, and then some**: below-expectation players did *not* beat their projection afterwards (−0.27 against the rest,
−0.43 to −0.12; never above 0 in any season), and above-expectation players did not fall short of it (+0.36, +0.17 to
+0.53). Neither direction supports "buy low" or "sell high" for a manager who can see the projection. **The record's
weeks (2025 and 2026 weeks 1–4, what the site prints) say no measurable difference either way** (below +0.17, −0.15 to
+0.49, 2,467 games; above −0.15, −0.45 to +0.15, 1,815). **Subsets**: of the 22, the ones clear of 0 in the pooled
grade (above × touchdowns +0.70, below × share fell −0.71, below × quarterback −0.61, below × touchdowns −0.37, the
large gaps, RB / WR above) all come from 2021–2024 and **none holds in 2025–2026** (above × touchdowns 2021–24 +0.98,
+0.52 to +1.43; 2025–26 −0.22, −0.77 to +0.26; below × share fell +0.17, −0.65 to +1.06; below × quarterback −0.14, −0.73
to +0.46; below × touchdowns +0.20, −0.31 to +0.74) — **no row is marked on the screen**. What 2021–2024 does suggest,
for the model's owner and not acted on here: the projection pulled hot players (touchdown-heavy ones most) further back
than they went; 2025 does not show it — a candidate for the harness, not a fact.

### "Role up / role down" (2021–2025; 2026 weeks 1–4 have no call: the trend needs four games before the week)

| Trend | Measure | Next | n (players) | Before | Last two | Next | Moved | Held (95%) | Kept |
|---|---|---|---|---|---|---|---|---|---|
| up | target share | 2 | 2,375 (1,037) | 11.8% | 20.4% | 15.4% | +8.7 | +3.7 (+3.4 to +4.0) | 42% |
| up | carry share | 2 | 793 (301) | 29.8% | 50.1% | 42.0% | +20.3 | +12.2 (+10.5 to +13.9) | 60% |
| up | snap share | 2 | 3,078 (1,107) | 42.8% | 64.2% | 57.8% | +21.3 | +15.0 (+14.0 to +16.0) | 70% |
| down | target share | 2 | 1,769 (815) | 17.6% | 9.6% | 14.3% | −8.0 | −3.3 (−3.6 to −2.9) | 41% |
| down | carry share | 2 | 658 (258) | 42.5% | 24.8% | 31.6% | −17.8 | −11.0 (−12.5 to −9.4) | 62% |
| down | snap share | 2 | 2,398 (976) | 58.4% | 38.4% | 46.7% | −20.0 | −11.7 (−12.6 to −10.7) | 58% |

(Moved / held in points of share: held = the next two games' share minus the share before; kept = held ÷ moved. The
next game alone and the next four keep within 5 points of these — target share up 44% / 41%, snaps up 72% / 68%, snaps down 62% / 53%.)

| Trend | Group | Next | n (players) | Miss (95%) | Scored above (rest) | vs the rest (95%) |
|---|---|---|---|---|---|---|
| up | all | 1 | 5,133 (1,487) | +0.25 (+0.07 to +0.43) | 41% (37%) | **+0.29** (+0.07 to +0.49) |
| up | all | 2 | 4,522 (1,398) | +0.18 (0.00 to +0.35) | 44% (40%) | **+0.20** (+0.01 to +0.39) |
| up | all | 4 | 3,407 (1,203) | +0.20 (+0.04 to +0.37) | 46% (43%) | +0.12 (−0.03 to +0.30) |
| up | RB / WR / TE, next game | 1 | 1,461 / 2,475 / 1,197 | | | +0.29 (−0.17 to +0.75) / +0.23 (−0.06 to +0.51) / +0.43 (+0.06 to +0.81) |
| down | all | 1 | 4,066 (1,297) | −0.17 (−0.35 to +0.03) | 37% (37%) | −0.13 (−0.35 to +0.09) |
| down | all | 2 | 3,565 (1,216) | +0.04 (−0.13 to +0.23) | 41% (40%) | +0.07 (−0.12 to +0.27) |
| down | all | 4 | 2,629 (1,018) | +0.08 (−0.09 to +0.26) | 43% (43%) | 0.00 (−0.19 to +0.18) |

(The rest = every other RB / WR / TE game with four games before it and no call. By season, role up next game: 2021
+0.69 (+0.23 to +1.18), 2022 −0.01 (−0.47 to +0.46), 2023 +0.59 (+0.13 to +1.11), 2024 −0.03 (−0.49 to +0.42), 2025
+0.21 (−0.24 to +0.64).)

**The finding.** **The new role holds in part**: over the next two games a role up keeps about 70% of its snap-share
move, 60% of its carry-share move and 42% of its target-share move (a role down the same, mirrored) — real, and about
half of what the two games showed. **Is it priced?** Mostly: the projection reads `target_share_l3` / `carry_share_l3`
/ `snap_pct_l3` (the last three games: the two recent games are two thirds of it) and the season-to-date `_std` shares,
so a two-game move is already partly in the number. What is left is small and not steady: role up +0.29 points against
the rest the next game (+0.07 to +0.49; two seasons of five clear of 0, none below), +0.20 over two, +0.12 over four
(interval holds 0); role down **no measurable effect**. The record's weeks (2025) say no measurable difference (role up
+0.22, −0.21 to +0.64, 1,022 games). Six subsets (trend × position), 18 cells: TE role up +0.43 (+0.06 to +0.81) is the
only one clear of 0 at the next game — not marked.

### The record and the stored grade

`ops.context_record` gains `trend_games` (his games before the week; 0 = none), `trend_ppg`, `trend_gap`,
`trend_tag` (below / above / near; NULL = no game before), `trend_reason` — written by every freeze and rebuild like the
rest, and filled once for rows written before them (`backfill_trend`: the tag depends only on games before the week, so
it is what the freeze would have stored, a later stat correction aside). Size: +5 columns, ≈ 0.3 MB on 9,358 rows; the
first run after the deploy rewrites every row once (≈ 6 MB of dead rows until the table is vacuumed). `ops.context_grade`
gains kinds `trend` (grp `tag/by/group/k`: the miss against the projection over the next k graded rows of the record,
vs the rest), `trend_raw` (the same groups: points per game next minus before) and `role` (grp `trend/by/group/k`), and
`summary` grp `trend`, `trend_head`, `role` (the sentences): 21 → 192 rows, 80 kB. The next-k outcome is read from the
record itself (his next graded rows of the season), so the grade moves to kickoff-frozen weeks as they come. The run
went from ≈ 3 s to ≈ 8–14 s a night (the bootstraps). The site reads it through `context_record.summary()["trend"]` /
`["role"]` (`GET /api/context/record`, and `GET /api/trends`' `record`). Reproduce the long study: `uv run python -m
league_lab.context_record study` (≈ 2 minutes with the in-memory 2021–2022 fit; prints every table above as JSON).

## Deferred (status in registry)

| Metric | Status | What it needs |
|---|---|---|
| routes (licensed), TPRR, YPRR without the proxy label | unavailable until imported | a provider CSV through `league-lab import-routes`; **never** derived from snaps or targets |
| in-season routes proxy | unavailable in-season | the NFL publishes participation after the postseason |

## Versioning

Bump the `version` in `metric_registry.csv` when a definition changes; the explorer shows the
registry on the Data Status page. Old versions are not recomputed retroactively unless the change
is a bug fix, in which case say so in `STATUS.md`.

<!-- ---- IP-2 -->
## Rankings and tiers (rk1.0, IP-2, Wave I-P, 2026-10-07; `api/league_lab_api/rankings_api.py`, `GET /api/rankings`, `GET /api/rankings/start`)

**What is ranked.** No new number: the week view ranks the matchup board's week frame (`matchup_board._week_rows`:
every QB / RB / WR / TE with a game this week, the projection and P10 / P25 / P75 / P90 in the league's scoring) plus
P50 (the mart for a house league, `anyleague.price_week`'s ranges otherwise) and K / DEF (the mart / `price_week`'s
`kd` frames, where the slots start them); the season view ranks the rest-of-season table `/api/ros`'s projections view
reads (`mart_player_ros_projection` for a house league, `anyleague.ros_table` otherwise; `is_ranked` rows), its range
`ros_p10` / `ros_p90`. Rank = order by projection (ties by id). FLEX = RB, WR and TE in one list (its own tiers).

**The distribution** of a player's week (or season): `decisions._week_dist` on his quantiles and his projection — D6's
piecewise-linear quantile function (five knots; a row with P10 / P90 only takes its projection, clipped into the range,
as the median: K / DEF and the season) — moved so its mean is the projection (`decisions._centred`). This is the piece
the week's odds (`lineup_win_probability`) and the season outlook draw; nothing is fitted here.

**Tiers.** Down the list, a player joins the current tier while its first player (the opener) would outscore him in
fewer than **55** weeks in 100 (`TIER_P = decisions.COIN_FLIP`, D6's "coin flip" edge); the first player the opener
beats 55 times in 100 or more opens the next tier. Measured against the opener, not the neighbour: small steps add up
(a run of coin flips between neighbours still breaks once the opener clearly leads). P(A > B) for the tiers treats the
two as independent (a tier is a property of the list, not of one game) and is computed on a 400-level grid of each
distribution (`p_beats`: every pair of levels, a tie counting half; within 0.006 of D6's Monte Carlo on the same shapes,
within 0.02 of the closed form for normal-shaped ranges — `api/tests/test_ip2.py`). A player without a projection has no
tier and opens none; one without a range is a point at his projection. Not graded as a forecast: a tier says how far
apart two ranges are, the same quantity the start call grades below. Typical counts (week 4 of 2026, Half PPR): 16
tiers in 219 receivers, 4 in 32 kickers, 6 in 32 defenses. The season view draws none (fix round, below).

**Who should I start?** For two to four players this week: one Gaussian copula over them with D6's `pair_rho` for a
pair that shares a game (teammates, opponents; K / DEF independent), 40,000 draws (`decisions.N_DRAWS`, seed
`decisions.SEED`) symmetrised over every order of the players (the standard normals permuted before the copula's
symmetric root: identical players get identical chances; the draws follow the ids, so the order asked does not matter;
`P(A beats B) + P(B beats A) = 1` exactly, a tie split). Reported: each player's chance of scoring the most
(`p_best`, whole percent 1–99) and every pair's chance. **The call**: the pick is the highest `p_best`; the word is D6's
scale on the whole percent the sentence prints for the pick against the runner-up: under 55 **a coin flip** ("A coin
flip: … — either is fine."), 55–64 **a lean** ("Lean …: … — close; either is fine."), 65+ **clear** ("Start …: … — a
clear call, not a sure one."). **No calibration shrink**: D6 graded the pairwise number (4,895 start / sit pairs of
2024–2025 where both played; "a lean" predicted 59.6%, observed 57.7%; "clear" 74.3% / 74.0%; slightly overconfident on
average, 0.9 points) and a shrink fitted on one season did not help the other; the week's odds' shrink (0.60) is for a
sum of nine players and does not apply to a pair. Centring on the projection changes the week odds' Brier by 0.0002
(§ "Win probability — the week"); the pair grade above is on the uncentred ranges. **Not graded**: the chance of being
the highest of three or four (the screen says so). The honest floor on the screen quotes the ranges' 2026 coverage from
the record (fix round, below).

**Fix round (rk1.1, Wave I-P).** (1) **No tiers on the rest of the season** (the PO's decision): the season's ranges
read the weeks as independent normals and have not been graded; tiers drawn from them (42 at WR) would claim a
precision we do not have — `tier` is null on that view and the screen says so once. (2) **Starter unclear**: a
quarterback IP-1's `starters.unclear(season, week)` flags (his team's listed starter took no dropback in its newest game
while another led them — both of the team's quarterbacks; imported lazily, `{}` without it) keeps his rank by
projection, carries `starter_unclear` and is left out of the tiers (no distribution: he neither joins nor opens one, so
the others' tiers are exactly the list's without him); "Who should I start?" with him gives no chance and no call
("Starter unclear — no call."). (3) **The cache key** gains where the tone comes from ("reference" for a reference key,
"league" for a real league: review L3 — `research._ctx_key` is the same for `ref:ppr` and a real league priced in PPR,
whose own defense ranks differ on 123 of 219 receivers in week 4) and the flagged set. (4) The honest floor's
coverage is read from the record (`mart_projection_drift`, the reference league, pooled over the positions by
player-weeks — 80 in 100 through week 3 of 2026 here; else `analytics.odds_grades`), the stamp only without either.

**The cache**: `league_lab.memo` region `rankings` (10 minutes, ≤ 64 entries), one entry per (canonical scoring key,
the tone's source, season, week, view, position, the flagged quarterbacks) — ~0.1 MB; never keyed by the search or the
page; one more entry holds the floor's sentence. The start answer is not cached (two to
four ids are not a countable set): ~25 ms warm.
<!-- ---- end IP-2 -->

<!-- ---- IQ-4 -->
## Kickers and defenses beyond next week (kd1.0 2–8 weeks ahead, IQ-4, Wave I-Q, 2026-10-07; `scripts/analysis/iq4_kd_horizon.py`)

**The keep rule, written at 21:50 ET on 2026-10-07, before any number of the study was read.** The study
(`iq4_kd_horizon.py`): seasons 2021–2025, one kd1.0 fit per season and position on every completed season before it
(2016..S−1, `kdef.fit_kd`, the production constants); as of weeks W = 3, 5, 7, 9 each unit's row for week W+h (h = 1 … 8)
is rebuilt as the nightly builds a future week: the game's own columns (week, home, dome, opponent), its betting line
only at h = 1 (the market week: `implied_team_total`, `opp_implied_total`, `total_line`, `spread_line` NULL from h = 2,
as production has none), and every as-of input (the team's and the opponent's season-to-date, last-three and last-season
rates, the kicker's career) frozen at what was known after week W (the inputs of week W+1). Scored against what each
unit scored in week W+h, in each house league's scoring, per season × W × week × position × league with ≥ 8 units
that played; the naive number is **this season's points per game through week W** (`kdef.ppg_baselines`'
`season_ppg` as of week W+1: last season's before a unit's first game). "Pooled 2–8" = the mean over the cells with
h = 2 … 8, per season, both house leagues together. Per position (K, DEF), the decision:

* **keep** the kd1.0 rest-of-season list when its pooled 2–8 Spearman is higher than the naive number's in at least 4
  of the 5 seasons **and** its pooled 2–8 MAE is not higher in at least 4 of the 5;
* **replace by the naive number** when the naive number wins by the same rule (Spearman higher in ≥ 4 of 5 and MAE
  not higher in ≥ 4 of 5);
* otherwise the two are **no different**: the cheaper honest choice is the naive number (it is what a reader can
  check), stated as such;
* and in every case, **take the K / DEF "Rest of season" list off the public screen** when the better of the two
  has a pooled 2–8 Spearman (mean over the seasons) below **0.15** — an order that weak is not a ranking.

The market week (h = 1) is reported beside it and decides nothing. Names are not a criterion.

**The result** (`iq4_kd_horizon.py`, run at 21:52 ET after the rule above was committed in `db1b640`; one house league
starts K and DEF — League of Scrubs — so 20 cells a horizon: 5 seasons × 4 as-of weeks; ≥ 8 units a cell):

| | K MAE model | K MAE naive | K Spearman model | K Spearman naive | DEF MAE model | DEF MAE naive | DEF Spearman model | DEF Spearman naive |
|---|---|---|---|---|---|---|---|---|
| horizon 1 (the market week) | 3.77 | 4.18 | 0.095 | −0.004 | 4.32 | 5.04 | 0.257 | 0.037 |
| **pooled 2–8** | **3.75** | **4.14** | **0.028** | **0.016** | **4.78** | **5.30** | **0.040** | **0.033** |

By season (pooled 2–8, Spearman model / naive): K 2021 0.011 / 0.057, 2022 0.038 / 0.008, 2023 0.025 / 0.028, 2024
−0.006 / −0.016, 2025 0.073 / 0.005; DEF 2021 0.070 / 0.044, 2022 −0.016 / −0.002, 2023 0.011 / −0.026, 2024 0.031 /
0.083, 2025 0.105 / 0.066. The model's MAE is lower in 5 of 5 seasons at both positions (its level is right: the
naive number of three to nine games overshoots), its Spearman higher in 3 of 5 — **neither keep nor replace passes:
"no different"**; and the better pooled Spearman is **0.028 (K) and 0.040 (DEF), far below the 0.15 floor**. Context
that decides nothing: ranking each unit's points per game over weeks W+2 … W+8 (5+ played) — the list's own claim —
gives K 0.023 (model) / 0.087 (naive), DEF −0.019 / 0.158. One week out the defense model does order defenses (0.26);
two weeks out and beyond neither the model nor the naive number orders kickers or defenses.

**Decision (by the rule): take the K / DEF "Rest of season" list off the public screen.** Built behind a switch
(`api/league_lab_api/ros_grade.py`, `LEAGUE_LAB_KD_ROS`: unset / `off` = Rankings' season view of K and DEF answers
the sentence "Kickers and defenses: graded on 2021–2025, their order two to eight weeks ahead is no better than
chance, so they have no rest-of-season ranking here." with no rows; `on` = the list as before). `/ros` and the free
trade calculator keep their K / DEF numbers (league tools and a trade's value need a number) with the caveat "read
their numbers as a rough guide". The PO decides the switch's default; nothing in kd1.0 changed. The week view is
untouched (one week out kd1.0 is graded: METRICS § "Kicker and defense projections").

### What the rest-of-season screens say (IQ-4)

One sentence on Rankings' "Rest of season", `/ros` and the free trade calculator, its numbers in one place
(`ros_grade.py`, from § "v3.5" above, as of 2026-10-07): "Beyond next week there is no betting line yet. Graded on
2021–2025, a quarterback projection two to eight weeks ahead misses by about 7.6 points per game (6.4 for next week);
running backs, receivers and tight ends miss by about 0.2 more than next week." (7.56 and 6.44 are the QB pooled 2–8
and horizon-1 MAE of v3.5; 0.2 rounds RB 4.70 − 4.52, WR 4.60 − 4.44, TE 3.41 − 3.25.)

### The bye-week bug (IQ-4, 2026-10-07)

nflverse's weekly roster file lists only the teams that play that week. `int_player_week_universe`, `mart_kd_week`
and `int_pn_player_week_status` read "the newest roster week on or before W" across all teams, so once a bye week's
file was out (2026 week 5: no KC, no CAR) every player of the teams on a bye dropped out of every later week: no
projection rows for weeks 6–18, and so no rest of season, no value and no trade price anywhere. Now a team missing
from the newest file reads its own newest file for the weeks after it (unless the player is on a newer file
elsewhere); played weeks always have their own file, so history and every training row are unchanged (0 of 109,409
universe rows read an older file in a played week). On `league_lab_iq4` with nflverse's real 2026 file (week 5: 30
teams): the universe's KC / CAR rows for weeks 6–18 0 → 41 a week; `project` 20,390 → 21,482 rows; `/api/ros` QB (Half
PPR and League of Scrubs) 87 quarterbacks from 30 teams → 93 from 32; the guard (`assert_rest_of_season_follows_the_
market_week`) passes on both boards.
<!-- ---- end IQ-4 -->
<!-- ---- IQ-2 -->
## Who starts (IQ-2, Wave I-Q, 2026-10-07; seed `starter_overrides`, `int_starter_override`, `int_pn_team_game`, `mart_starter_check`, `api/league_lab_api/starters.py`, `scripts/analysis/iq2_starter_source.py`)

### The keep rule for a starter source — written at 19:36 ET on 2026-10-07, before any candidate's number was read

**What is judged.** Which quarterback the projection treats as a team's starter for a game not played yet (the
`int_pn_team_game.starting_qb_id` of an unplayed game, which feeds every `pn_qb_*` input of the QB and of his
receivers). A data rule, judged on **identification** (st1.1's kind), then checked for harm on the board.

**Truth.** The quarterback with the most dropbacks for the team in the game itself (`fct_player_game.dropbacks`:
pass attempts, sacks, scrambles; ties by id). Team-games: every played regular-season team-game 2021–2025 and 2026
weeks 1–4 with a dropback leader. A **stale listing**: the listed QB took no dropback in the game. A listing whose QB
dropped back but lost the lead is an **in-game change** (no rule before kickoff can see it; counted in "all", reported
apart).

**The as-of** (each input as it stood before the game's kickoff):
* the listing: the schedule's `home_qb_id` / `away_qb_id` for the game. For a played game this is nflverse's value
  today, which is usually updated to the real starter after the game — so the base is *better* in history than it is
  live (only one schedule snapshot is stored). The bias favours the listing: a candidate is judged against a base
  that has partly seen the answer.
* the depth chart: the team's newest snapshot (`stg_nflverse__depth_charts.snapshot_at`, nflverse's daily capture
  time `dt`) taken **before** the game's `kickoff_at`; its quarterbacks by `pos_rank`. Stored for **2025 and 2026 only**
  (221 and 217 daily snapshots); nflverse's older weekly depth charts are not in the database and cannot be fetched
  here, so every depth-chart candidate is judged on **2025 – 2026 week 4** only.
* the injury report: week W's `report_status` (Out / Doubtful rule a player out). 2021–2024: the entry's
  `date_modified` is before kickoff for ≥ 99.9% of Out / Doubtful rows (checked); 2025–2026 carry no stamp — the game
  status is by definition issued before the game.
* the reserve lists: week W's weekly-roster `roster_status` outside ACT / INA / DEV (RES, PUP, SUS, EXE, NON, E01, E14,
  CUT, RET, TRD …) rules a player out; INA (game-day inactive, announced 90 minutes before kickoff) is **not** read.
* the team's newest played game this season before W: its dropback leader (as `starters.unclear` reads it).

**Candidates** (defined here, before the run):
* **S0 listing** (the base).
* **S1 depth QB1**: the snapshot's first quarterback.
* **S2 depth, first available**: the snapshot's first quarterback not ruled out (report or reserve list); none → the
  listing.
* **S3 listing unless ruled out**: the listing, unless the report or a reserve list rules him out; then S2's pick where
  a depth chart exists, else (2021–2024) the available quarterback who led the team's newest played game's dropbacks,
  else the listing. Judged on 2025 – 2026 week 4 like the others, and also reported on 2021 – 2026 week 4.
* **S4 two sources agree (own)**: the listing, unless (i) he is ruled out — then S2's pick — or (ii) S2's pick and the
  newest played game's dropback leader are the same quarterback and he is not the listing — then him.

**To ship, a candidate must on its window**: (a) be at least as accurate as the listing on all team-games; (b) fix ≥ 60%
of the stale listings; (c) break at most one right listing for every six it fixes (newly broken ≤ fixed / 6); then
(d) the QB board through `experiments.decide`: the test rows' features rebuilt with the candidate's starter for the
games it changes (training rows untouched: the source only sets unplayed games), QB, RB, WR and TE not "hurts". (d)
is run only for a candidate that passes (a)–(c). Of several passing, the most accurate ships; ties → the fewest
broken. If none passes: the table, and the override list plus `mart_starter_check` is the answer. The override list
(below) ships regardless and wins over any source. Names (Darnold, Bagent …) are evidence, never the criterion.

**`starters.unclear`'s trigger** (the flag a screen shows). U0 = su1.0 (the listed QB took no dropback in the team's
newest played game while another led it); U1 = the listing differs from S2's pick; U2 = U0 or U1; U3 = U0 and U1.
Counted on 2025 – 2026 week 4 (the window where all exist): team-weeks flagged and stale listings caught. A variant
replaces U0 only if it catches **more** stale listings than U0 **and** flags no more team-weeks; of several, the most
catches (ties: fewer flags). Otherwise U0 stays and the disagreement is shown in `mart_starter_check` only.

### The result (`iq2_starter_source.py asof` / `study`, run at 19:55 ET, after the rule above was committed `3c19084`)

**The as-of.** Every played team-game of 2025 – 2026 week 4 (670) has a depth-chart snapshot before kickoff; the newest
one is taken a median 10.8 hours before kickoff (90th percentile 17.1, at most 18.7: one capture a day, about 06:00
UTC). The snapshot before a game names a different first quarterback from the first snapshot after it in 2 of 670
team-games — a chart rebuilt after the fact would always name the game's quarterback; this one changes on its own
days. So the stored daily snapshots are read as of their capture time. Before 2025 there is no chart in the database.

**Identification** (played team-games; truth = the dropback leader; stale = the listed QB took no dropback):

| Window | Candidate | Team-games | Accuracy (listing → candidate) | Stale listings fixed | Fixed | Newly broken | Still wrong | (a) | (b) | (c) | Board (d) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 2025 – 2026 wk 4 | S1 depth QB1 | 670 | 0.951 → 0.891 | 6 of 12 (50%) | 7 | 47 | 26 | fail | fail | fail | not run |
| 2025 – 2026 wk 4 | S2 depth, first available | 670 | 0.951 → 0.949 | **12 of 12 (100%)** | 13 | 14 | 20 | fail | pass | fail | not run |
| 2025 – 2026 wk 4 | S3 listing unless ruled out | 670 | 0.951 → **0.958** | 5 of 12 (42%) | 5 | **0** | 28 | pass | fail | pass | not run |
| 2025 – 2026 wk 4 | S4 two sources agree (own) | 670 | 0.951 → 0.957 | 10 of 12 (83%) | 10 | 6 | 23 | pass | pass | **fail** (6 > 10 / 6) | not run |
| 2021 – 2026 wk 4 | S3 listing unless ruled out | 2,844 | 0.955 → 0.958 | 10 of 49 (20%) | 10 | 0 | 119 | pass | fail | pass | not run |

(21 in-game changes in 2025 – 2026 week 4, 80 in 2021 – 2026 week 4: no rule before kickoff can see them; they are in
"still wrong". Stale listings by season: 0 / 4 / 0 / 33 / 7 / 5 for 2021–2025 and 2026 weeks 1–4.)

**No candidate passes; none ships.** The depth chart alone is worse than the listing (S1: it keeps a hurt starter on
top). The depth chart's first available quarterback finds every stale listing (S2: 12 of 12) but breaks as many right
listings as it fixes (14 against 13): mostly a hurt starter the chart kept on top who was Questionable on the report
and then inactive on game day (Murray ARI 2025 weeks 6, 7, 9; McCarthy MIN weeks 7–8; Purdy SF weeks 3 and 9 — INA is
announced 90 minutes before kickoff, after any board), and the week-18 rests (BUF, GB, LAC, PHI). The listing unless the report rules him out (S3) never breaks a listing
and fixes 10 in five seasons — but only 20–42% of the stale ones, because a stale listing is almost never a ruled-out
player: it is a healthy starter who lost the job (SEA 2026, NYJ 2025). The closest is S4 (83% of the stale listings,
more accurate overall), which fails (c) on six breaks — three of them week-18 rests (BUF, LAC, PHI 2025), one ARI
2025 week 6, ATL 2025 week 8, PIT 2025 week 12. The window is small (12 stale listings) and the base has partly seen the
answer (the historical listing is nflverse's post-game value), so S4's six breaks may include listings that were wrong
before kickoff too — but the rule was written before the run and is not moved. (d) was not run (it is for a
candidate that passes (a)–(c)). **The answer for now: the override list, plus `mart_starter_check` read weekly.**

**`starters.unclear`'s trigger** (2025 – 2026 week 4, 670 played team-weeks, 12 stale listings):

| Trigger | Flags | Stale caught | Flags not stale |
|---|---|---|---|
| U0 su1.0 (listing vs the newest game's dropbacks) | 42 | 7 | 35 |
| **U1 listing vs the depth chart's first available QB** | **27** | **12** | **15** |
| U2 either | 57 | 12 | 45 |
| U3 both | 12 | 7 | 5 |

(U0 on su1.0's own window, 2022 – 2026 week 4: 169 flags, 32 of 49 caught — this script reproduces su1.0's numbers
exactly.) **U1 catches more (12 against 7) with fewer flags (27 against 42): by the rule it replaces U0** wherever
`mart_starter_check` is built (`listing_disputed`); without the mart (a deploy before the nightly) the screens keep U0.
About 1.2 flags a week instead of 1.9, and 15 of 27 flags (56%) still turn out not stale — so the words stay "unclear".

### The override list (so1.0) and what it moves (`league_lab_im4`, two full `project` runs, v3.5 both: the list off with `--vars '{starter_overrides: false}'`, then on)

**The seed** (`dbt/seeds/starter_overrides.csv`): `season, team, from_week, through_week, gsis_id, reason, source,
added_on`. `int_starter_override` gives each row its state; `int_pn_team_game` applies a row in force to the team's
**unplayed** games of its weeks (`starter_source` 'override'); the switch `--vars '{starter_overrides: false}'` turns it
off. Tests: two dbt unit tests on hand-built rows (the expiry, the roster, the run of led games; unplayed games only,
an expired row, a window's end, two rows on one game) and three data tests (`assert_starter_override_on_roster`, error;
`assert_starter_override_is_fresh`, warn after 21 days; `assert_starter_override_unplayed_only`, error). Tonight's rows,
resolved in `dim_player` and on the week-4 roster (exactly one QB of that name on each team): **SEA from week 5, Sam
Darnold `00-0034869`** (listed Drew Lock `00-0035704`); **CHI from week 5, Tyson Bagent `00-0038416`** (listed Case Keenum
`00-0028986`). Both in force, both on the roster; Darnold has led Seattle's dropbacks since week 3, Bagent Chicago's in
week 4.

**What moved** (reference league, League of Scrubs; weeks 1–4 frozen and untouched): 76 of 7,917 rows, six players,
all Seattle and Chicago quarterbacks — week 5 / the sum of weeks 6–18 (12 games):

| Player | Week 5 before → after | Weeks 6–18 before → after | QB rank week 5 | QB rank weeks 5–18 |
|---|---|---|---|---|
| Sam Darnold (SEA) | 4.2 → **15.0** | 52.5 → **177.9** | #41 → #25 | #42 → #25 |
| Drew Lock (SEA) | 14.1 → 4.3 | 154.9 → 47.8 | #28 → #41 | #32 → #43 |
| Tyson Bagent (CHI) | 3.0 → **15.3** | 32.9 → **159.0** | #67 → #24 | #75 → #32 |
| Case Keenum (CHI) | 16.2 → 5.2 | 190.3 → 59.2 | #15 → #37 | #19 → #38 |
| Caleb Williams (CHI, out) | 7.4 → 8.1 | 93.7 → 101.2 | #32 → #31 | #34 → #33 |

**The receivers do not move** (Smith-Njigba 14.7 / 176.9, Swift, Odunze, Burden, Barner … identical to the decimal):
their `pn_qb_*` inputs do change (Smith-Njigba week 5: `pn_qb_changed` 1, `pn_qb_prev_ppg_diff` −0.96), but the RB / WR
/ TE models do not read the QB inputs (`projections.FEATURES_BY_POSITION`: QB only; D5 kept the teammate inputs for
the others). A receiver's projection does not know who throws to him — for IQ-3, not a defect of the list.

**Face validity** (the PO's check): among the top 24 QBs by week 5, the rank correlation with the later weeks' mean
0.60 → **0.64** (Pearson 0.60 → 0.61; RB / WR / TE unchanged 0.94 / 0.95 / 0.85); with the points per game they have
actually scored in 2026 (2+ games) 0.11 → 0.22 (n 23 → 24) — still weak: the QB model's read of the individual (IQ-3).
Against their own games: Darnold 15.0 against 29.7 and 14.3 in his two starts; Bagent 15.3 against 9.8 in his one
(the model's view of a starter, not of him). History is not corrected (by design: played games keep the listing), so
for Seattle the weeks 3–4 "starts" still belong to Lock: Darnold's and his receivers' `pn_qb_changed` read 1.

**The guard and the freeze**: `assert_rest_of_season_follows_the_market_week`, `assert_projection_ranges_price_the_lines`,
`assert_frozen_projections_precede_kickoff`, `assert_frozen_nfl_wide_precede_kickoff`: PASS; the nightly's
projection-marts selection 145 PASS (the 146th, the registry's unique metric, fixed and re-run: PASS).
<!-- ---- end IQ-2 -->

### Who starts, decided by the data (sq1.0, IW-1, Wave I-W, 2026-10-10) — the rule, written before any new number

The owner's requirement (Saturday 15:21): an unplayed game's starter comes from data, automatically; no hand list is in
force; no screen says "set by hand". This study picks the best automatic rule; it cannot decide "keep the listing".
**Seen before this was written**: S1 – S4's numbers of 7 October (above: S4 0.957 on 670 team-games, 10 of 12 stale
listings fixed, 6 newly broken). No number of S5 or S6 has been read.

**Truth, window, as-of**: as IQ-2 (the game's dropback leader; the played team-games of 2025 – 2026 week 4, where a dated
depth chart exists; each input as it stood before kickoff). The listing's 0.951 there is **helped by hindsight**:
nflverse usually rewrites a played game's listing to the real starter after the game, so the live listing (Seattle:
Drew Lock, two weeks after Sam Darnold took over) is worse than its history says.

**"Available"** = `availability_gate`'s question for the week: not Out / Doubtful on week W's report, not on a reserve
list (week W's roster status outside ACT / INA / DEV); for the week under way also Sleeper's directory word when the
gate would make him sit (its codes, dated after the previous week's last kickoff — the gate's stale rule). Questionable
is available. History has only the report and the reserve lists (the directory keeps no dated copy).

**Candidates** (defined here; L = the listing, D = the newest depth-chart snapshot before kickoff's first available
quarterback, N = the available quarterback who led the team's dropbacks in its newest played game this season):
* **S4** two sources agree (IQ-2's definition, reported again).
* **S5 the snaps first**: N; if there is no such game or he is not available, D; without a depth chart, the listing.
* **S6 two of three**: of L, D and N, the quarterback at least two name, if he is available; otherwise (no two agree,
  or the one two name is out) D; without a depth chart, S5.
* **Sleeper's directory** (`depth_chart_order`) is not a candidate: the copy holds one snapshot (5 October), no dated
  history; it can be graded from now on (the record below), not on the past.

**The rule that picks one**: among the candidates that fix **at least 80%** of the stale listings of the window, the
highest accuracy on all its team-games; ties → the fewer newly broken. If none fixes 80%: the one that fixes the most
(ties: accuracy). The pick ships as an unplayed game's `starting_qb_id`; nothing else (the board, a margin) can veto it.
Reported for every candidate: accuracy, stale fixed, newly broken **by name**, and 2021 – 2024 for the candidates that
need no depth chart (S5 without D falls to the listing there).

**The result** (`iq2_starter_source.py study`, run at 15:37 ET after the rule above was committed `b6dc3c1`; played
team-games of 2025 – 2026 week 4: 670, 12 stale listings, 21 in-game changes no rule can see):

| Candidate | Accuracy (listing 0.951 →) | Stale fixed | Fixed | Newly broken | Still wrong | ≥ 80% stale? |
|---|---|---|---|---|---|---|
| S4 two sources agree | **0.957** | 10 of 12 (83%) | 10 | 6 | 23 | yes |
| S5 the snaps first | 0.916 | 10 of 12 (83%) | 10 | 33 | 23 | yes |
| S6 two of three | 0.954 | 10 of 12 (83%) | 10 | 8 | 23 | yes |
| (S2 depth, first available, IQ-2) | 0.949 | 12 of 12 | 13 | 14 | 20 | yes |
| (S3 listing unless ruled out, IQ-2) | 0.958 | 5 of 12 | 5 | 0 | 28 | no |

2021 – 2024 (no depth chart): S5 = the newest game's leader, else the listing: 0.912 against the listing's 0.956 (29 of
37 stale fixed, 133 newly broken) — the snaps alone are worse than the listing in every window.

**The pick: S4** (the most accurate of the four that fix at least 80% of the stale listings). Its 6 newly broken games,
by name (the pick, then who started): Arizona 2025 wk 6 Kyler Murray / Jacoby Brissett; Atlanta 2025 wk 8 Michael Penix
Jr. / Kirk Cousins; Buffalo 2025 wk 18 Josh Allen / Mitchell Trubisky; the Chargers 2025 wk 18 Justin Herbert / Trey
Lance; Philadelphia 2025 wk 18 Jalen Hurts / Tanner McKee; Pittsburgh 2025 wk 12 Aaron Rodgers / Mason Rudolph — four
are a healthy starter rested or held out late (week 18), named by the chart and his last game; no data before kickoff
says it. The case to look for, a starter back from injury, is what S5 breaks (Baltimore 2025 wk 9: Tyler Huntley for
Lamar Jackson; Washington 2025 wk 5 and 9: Marcus Mariota for Jayden Daniels; San Francisco 2025 wk 4 and 11) and S4
does not: the listing and the chart name the returning starter, so S4 keeps him.

**Shipped** (`int_pn_team_game`, the IW-1 block): an unplayed game's `starting_qb_id` is S4's pick where the game has a
listing (`starter_source` 'data' when it differs from the listing); a game more than about a week out keeps no starter,
as before; played games keep the listing. The hand list (`starter_overrides.csv`) keeps its header only; its mechanism
stays in the code, unused. Kill switch: `--vars '{starter_from_data: false}'`. (Round 3: S7 ships instead — sq1.1 below.)

**Round 2 (16:50 ET, 2026-10-10): S7 and the PO's ship rule for it — written before any S7 number.**

* **S7** = S4, and in addition: when neither the depth chart's first available quarterback nor the newest game's dropback
  leader names the listed quarterback, the listing is dropped and the pick is the depth chart's first available (no
  depth chart: the newest game's dropback leader if available; else the listing).
* **The PO's ship rule — a product rule, and it says so**: the visible failure is a stale listing on a screen, so S7
  replaces S4 if, on the same 670 team-games, it fixes **at least 11 of the 12** stale listings and its accuracy is **at
  least S4's minus 0.003** (two team-games). If it meets that, S7 ships; if not, it does not, and the table and S7's
  newly broken games go to the PO, who decides.
* **History flatters the listing**: nflverse corrects a played game's listing after the game, so in history a stale
  listing is rarer than live and a rule that distrusts an unsupported listing looks worse in history than it is live.
* **A Questionable starter**: available (the gate says he does not sit), so he is the pick when the rule names him, and
  his row carries its Questionable words as today; when he is ruled out, the next refresh moves the pick.

**Round 2's result (`iq2_starter_source.py study`, 16:50 ET, after `09d75f6`)**: S7 on the same 670 team-games: 639
right (0.9537) against S4's 641 (0.9567) — inside the 0.003 allowance by the width of a rounding — and **10 of 12** stale
listings fixed, the same 10 as S4 (it still misses Seattle 2026 wk 3 and Chicago 2026 wk 4, where the listed quarterback
had led the newest game: supported by one source, so kept). **S7 does not meet the ship rule (11 of 12); it is not
shipped; the PO decides.** It differs from S4 in two games, both newly broken: Chicago 2026 wk 3 (Tyson Bagent picked;
Case Keenum started) and Green Bay 2025 wk 18 (Jordan Love picked; Clayton Tune started). Its 8 newly broken: S4's 6
(Arizona wk 6, Atlanta wk 8, Buffalo, the Chargers and Philadelphia wk 18, Pittsburgh wk 12) and those two. Live, for
Chicago week 5 (listing Keenum, the chart Caleb Williams first, week 4's snaps Bagent), S7 would pick Williams.

**The PO's decision (round 3, 16:53 ET, 2026-10-10) — sq1.1: S7 ships, S4 is recorded beside it.**

S7 did not meet the PO's bar (10 of 12 stale listings fixed; the bar was 11) and met the accuracy bar by nothing (two
team-games behind S4). The PO ships it anyway, and this is a product decision, not a finding. The clause S7 adds to S4 —
drop a listing that neither the depth chart nor the newest game's snaps supports — changed two games of the 670, both
wrong, on a base that has been corrected after the games: in history an unsupported listing is usually the answer
written in afterwards; live it has been a stale name both times it has happened this season (Seattle before week 4,
Chicago in week 5), and S4 would project Case Keenum as Chicago's starter this week. The past cannot test the clause, so
the season will: S4's pick is recorded beside S7's at every kickoff and both are graded against who took the snaps. The
PO reads the two records after four graded weeks and keeps the better.

**Shipped (sq1.1, round 3).** `int_pn_team_game`'s `starting_qb_id` is S7's pick for every unplayed game with a listing;
S4's and S7's picks are both kept (`s4_qb_id`, `s7_qb_id`) with the shipped rule's reason (`starter_reason`:
`listing_out` — the listed quarterback is ruled out; `two_sources` — the depth chart and the newest game both name
another; `unsupported` — S7's clause: neither names the listing) and the rule's name (`starter_rule`). The way back is
the dbt var `starter_from_data`: `s7` (default, the PO's decision), `s4` (the rule the study picked), `false` / `off` /
`listing` (the schedule's listing, as before IW-1); e.g. `--vars '{starter_from_data: s4}'`. The nearest week is the
first week with a game not kicked off at the build's clock (var `starter_now`, default `now`; the unit test pins it).

**The record (sq1.1, round 3; `ops.starter_record`, `league-lab starter-record`, `src/league_lab/starter_record.py`).**
Per team-game from 2026 week 5: until kickoff, every run rewrites the listing, S4's pick, S7's pick, the projected
quarterback and which rule shipped (`shipped`: `s7`, `s4`, `listing` or `override`); after kickoff the row is never
rewritten (the last run before kickoff; the same freeze as `ops.lineup_record`). Once the game is in, the team's
dropback leader (`truth_qb_id`, the leader `mart_starter_check` reads) and whether each pick was right
(`listed_right`, `s4_right`, `s7_right`, `projected_right`). `mart_starter_check` carries the season's tallies per
team (`record_games`, `record_projected_right`, `record_listed_right`, `record_s4_right`, `record_s7_right`); About
says "Our projected starter was the game's quarterback in N of M games since week 5" and nothing while M is 0.

## Who cannot play (av1.3, IR-1, Wave I-R, 2026-10-08; reserves without a directory entry 2026-12-26; `src/league_lab/availability_gate.py`, `api/league_lab_api/availability.py` § IR-1)

Andrew, 2026-10-08: De'Von Achane (IR, torn ACL) was the 21st running back on Rankings at 10.93 while his card said
"IR (knee - acl) · Sleeper, Sep 28". One definition now, read by `project`, every list and the audit.

* **Cannot play this week**: injured reserve, PUP, non-football injury, suspended, ruled Out, or on no NFL team
  (released, retired, unsigned). **Out indefinitely**: injured reserve, PUP, NFI, suspended (no return in sight).
  **Doubtful**: flagged, never removed. **Questionable**: untouched.
* **Sources and which one wins**: Sleeper's player directory (`injury_status` first; else a reserve list its `status`
  names; else no team; dated by `news_updated`) and ESPN's injuries feed (the API's overlay). The freshest dated word
  wins (ESPN before Sleeper on an equal time; an undated word loses to a dated one). A game status (Out / Doubtful /
  Questionable) dated before the previous week's last kickoff is that week's and rules nothing. nflverse's weekly
  injury report is never a source here (midweek its newest row is last week's game status); nflverse's weekly roster
  status of the projected week (`RES`, `SUS`) when no Sleeper directory copy exists at all and, since av1.3, for a
  player no directory entry maps to by id (never by name): with no word at all a reserve was ranked as if healthy.
  A player the directory knows keeps the directory's word. av1.3 also reads an empty directory field as empty: it had
  come back as "nan", which hid the no-team, inactive and named-reserve words from the nightly.
* **The stored board** (`project`, before anything is written; the live week = the first regular-season week whose
  first game has not kicked off): a player who cannot play keeps his row of the live week with every number 0 (he
  scores nothing if he does not play: a known 0, so lineups, waiver gains, trade weeks and the outlook sum the same
  rows; a missing row would read "no value yet" and the lineup solver could still seat him as a filler) and
  `availability` = the reason as JSON (frozen with the week: the record says why); a player out indefinitely has no
  row in any later week (no rest-of-season number, no return date guessed). Frozen weeks are never touched (B5). The
  copy is the Sleeper directory the nightly has just loaded (`raw.sleeper_player`); when tonight's fetch failed the
  table still holds the last good copy and `project` prints its date.
* **Every list, at request time** (`availability.statuses`): the stored record (`ops.projection_lines.availability`,
  read through `to_jsonb` so a database without the column answers) and the overlay's Sleeper and ESPN words,
  freshest first. With the overlay off or Sleeper / ESPN unreachable the stored record still applies. A player the
  record set to 0 and the overlay has cleared since is listed as "no number until the next update" (never ranked at 0).
* **Graded**: not a forecast — a rule. The check: `dbt/tests/assert_nobody_who_cannot_play_is_projected.sql` (the
  stored board against the directory, the live week and later) and the audit's first rule.
<!-- ---- IR-2 -->
### One trade verdict (ct1.1, IR-2, Wave I-R, 2026-10-08; `decisions.ir2_decision`, `trades.covered_pair`, `trades.slot_changes`)

The dependability review (2026-10-07/08, P0 1 and 2) found the calculator's dial, tiles and headline on the roster's own
lineup (an empty slot counted 0) and its "Worth proposing?" card on the covered frame (ct1.0): on the Folk package the
top said "Improves it a lot" and the card that their starters lose. **One basis now feeds every primary number**: the
replacement basis (the covered frame of ct1.0) against each team's best waiver move.

* **The decision** (`decision` on `POST /api/trades/evaluate`): both sides' before / after per week and in total, the
  gains (this week, the window, by week), the dial (their window gain, its label from that number), the verdict and the
  headline (`trades.verdict` read on these gains), the week strip and the story, the alternative (the claim re-priced on
  the same basis: `covered_move`, never below standing pat), the recommendation (`credible`: both sides beyond their own
  alternative by `CREDIBLE_MARGIN`, plausible, legal — and the alternative line beaten), the slot changes, the depth, the
  assumed pickups. The legacy top-level fields (`fit`, `before`, `after`, `interest`, `verdict`, `headline`, `strip`,
  `story`, `effect_words`, `alternative_words`, `beats_alternative`, `starters_in` / `_out`, `backup_words`,
  `hold_words`, `lineups.*.total`) are **copies** of it (`ir2_apply`). This-week numbers in the playoffs window: the
  this-week frame (`ii1_frame(…, "week")`).
* **One free agent, one team** (`covered_pair`): in each state of the league (before, after) the roster earlier in the
  league's order fills its empty slots first and the other team's fills exclude those players, week by week — so the
  answer is the same whichever side asks. Other teams of the league are not modelled: the pickups are said to be
  assumed, not sure (another team can add him first; on waivers a claim can be lost), and the bench spot a pickup takes
  on a full roster is not charged (said).
* **The roster-only result** (`decision.unfilled`: empty slots counted 0) is a separately labelled explanation, never
  the verdict. The other screens' lineup totals (My Week, Waivers, Team) are that number; the calculator's basis total is
  it plus the named pickups' projections (`api/tests/test_ib0.py`).
* **Explanations by slot** (`slot_changes`): the after lineup is re-seated to keep every player where he was
  (`lineup._reseat`); each changed slot pairs its two players, a chain starts where a player enters the lineup and
  follows the player he displaces (the FLEX cascade). Never the first incoming starter with the first outgoing one.
* **Depth, one definition** (`ir2_depth`, read by the backup line and the card): for each player a side loses who does
  not start this week, the players left at his position on the bench after the trade who can play that week, and —
  named separately — those who cannot (a bye, injured reserve, the IR slot, the taxi squad). Players a side gets who do
  not start join its bench (the backup line).
* Not graded: the verdict's accuracy (IR-4's grade of the useful decision is the number that answers it).
<!-- ---- end IR-2 -->
<!-- ---- IR-4 -->
## What each number has been checked against (IR-4, Wave I-R, 2026-10-08; `api/league_lab_api/provenance.py`)

The dependability review (P1 3) asked that every analysis say its model version, the data's publication time, the
horizon it covers and the validation status of that horizon and position; that uncertain starters reach the verdict;
that the trade calculator's horizons be graded separately against simple baselines; and that the "useful decision" be
graded. This section holds the definitions; the numbers below are the studies' (no new model run unless named).

### The status of a number (written 10:28 ET 2026-10-08 — after the studies' numbers were published, so it labels and decides nothing)

Per horizon and position, from the studies: **next week** = horizon 1 (the market week, with its line), **two to eight
weeks ahead** = horizons 2–8 pooled (`iq1_horizon.py` as of weeks 3 / 5 / 7 / 9 of 2021–2025, both house scorings; QB
from `iq3_qb.py`, v3.6 = hb1.0; K / DEF from `iq4_kd_horizon.py`). **graded**: the order (Spearman with what happened)
≥ 0.50; **graded, weak**: below 0.50; **no better than chance**: IQ-4's rule found the order no better than chance (K
and DEF two to eight weeks ahead); **not graded**: nothing has measured it (the ranges around a season total and around
a trade's gap, which add weekly ranges as if the weeks were independent).

| | QB | RB | WR | TE | K | DEF |
|---|---|---|---|---|---|---|
| next week: order / miss (points per game) | 0.587 / 6.44 graded | 0.686 / 4.52 graded | 0.618 / 4.44 graded | 0.599 / 3.25 graded | 0.095 / 3.77 weak | 0.257 / 4.32 weak |
| two to eight weeks ahead | 0.495 / 7.41 weak | 0.633 / 4.70 graded | 0.568 / 4.59 graded | 0.540 / 3.41 graded | 0.028 / 3.75 chance | 0.040 / 4.78 chance |

(The QB 2–8 miss is v3.6's 7.406; `ros_grade.py`'s sentence said 7.6, v3.5's 7.56, and now says 7.4.)

### The trade calculator's windows, by position (the horizons a trade uses)

Each week's projection in the window scored against what the player did that week, pooled over the window's weeks
(the mean over season × as-of week × target week × league cells, then over the 5 seasons) — **not** the window's total
(the study keeps no player-level rows; a total is what the "useful decision" grade below measures). **Next four
weeks** = horizons 1–4; **rest of season** = horizons 1–8 (the study's reach; a rest of season at week 5 is 14 weeks).
RB / WR / TE: `iq1_horizon.py`'s cells (variant *ad* = v3.5, unchanged by v3.6 at these positions; pooled at 10:21 ET
from the IQ-1 run's parquet). QB: v3.6 (hb1.0) and the naive baseline **B2** (his own per-game record with his listed
role, the opponent and the line where there is one) from § "v3.6" by horizon (both scorings, seasons averaged).

| window | QB v3.6 order / miss | QB baseline B2 | RB | WR | TE |
|---|---|---|---|---|---|
| next four weeks (h 1–4) | 0.538 / 6.93 | 0.537 / 7.00 | 0.660 / 4.63 | 0.594 / 4.48 | 0.564 / 3.35 |
| rest of season (h 1–8) | 0.509 / 7.28 | 0.510 / 7.33 | 0.640 / 4.68 | 0.574 / 4.57 | 0.547 / 3.39 |

(RB / WR / TE on all of IQ-1's rows; against his own record, on the rows where he has one, see the next section's
table — the numbers the record and About carry.)

The record's `QB/next1` row carries IQ-3's one-week baseline (B2 6.60 / 0.575, every week of 2021–2025: § "v3.6") beside
IQ-1's model numbers (as of weeks 3 / 5 / 7 / 9): the same question on slightly different rows. Reading: at QB the model
is level with its own per-game record on order over both windows and a little ahead on miss;
RB / WR / TE against his own record: the next section. K / DEF: not pooled by window;
two to eight weeks ahead no better than chance (above). These rows are written to the record as `ops.context_grade`
kind `horizon` (`context_record.horizon_grade_rows`, constants with this section as their source) so the site reads
them from one place; they are a study's numbers, not a prospective record: the nightly rewrites the later weeks' rows
every night, so no week-W projection of week W+3 is kept to grade later (a prospective horizon record needs the
rest-of-season board frozen at each kickoff — the PO's call, a new table).

### Starter uncertainty in a decision (the rule; `provenance.caveats_for` / `apply`)

A trade, start / sit call, waiver or lineup that depends on a quarterback whose team's starter is **unclear**
(`starters.unclear`: U1, the listing is not the depth chart's first available QB, nobody corrected it) — or on an MFL
team-QB unit of that team — is **withheld**: the numbers stay, the recommendation does not. Why: U1's flag turned out
stale 12 times in 27 (2025 – 2026 week 4, § "Who starts"), and a starter's week against his backup's is about 10 points
(Seattle week 5: 15.0 against 4.3), more than the 10-point "about even" band over a four-week window. A decision that
depends on a quarterback set **by hand** (`starters.corrected`) is **softened**: the verdict stands as a lean with the
sentence saying whom it assumes (the correction rests on evidence — he led the dropbacks — but a person made it). A
receiver, back or tight end of such a team carries nothing: their projections do not read the QB inputs. The flag is
the decision's first week's (the market week); later weeks of a window are assumed to follow it.

**On My Week (IX-4, Wave I-X, 2026-10-11; `myweek.rule_calls`).** The same rule on a lineup call, in a lineup's
words: a call (an action, a card, a "no clear upgrade" line) whose players include a quarterback or an MFL team-QB unit
of a flagged team is **withheld** when the starter is unclear — "X or Y at QB: check who starts first.", no "Start", the
caveat's sentence as its reason — and, when the sources disagree on the data rule's pick, a **lean**; a lean that is not
a clear call (the card's strength lean or coin flip: under 3 points and under 70%; without a card, a change under 3
points) is worded "check who starts first" too, because a starter's week against his backup's (about 10 points) is larger
than the gap. The numbers and the recommended lineup stay; the row of that player says "Check who starts for <team>
before kickoff". The review's case: Big Mac Attack, Chicago team QB over Houston team QB by 1.9 points, Chicago's
starter projected by the data rule (Caleb Williams; the schedule lists Case Keenum).

### The "useful decision" grade (ud1.0) — definition written at 10:29 ET 2026-10-08, before any of its numbers was read

**The question**: when the calculator favours one side, does that side score more over the next four weeks? Measured
on single players (the one-for-one version of a trade), past seasons, information as of the decision.

* **Decisions**: seasons 2021–2025; as of weeks W = 3, 5, 7, 9 (the decision is made before week W+1's games); the
  rows `iq1_horizon.future_rows` builds (week W+1 as the mart builds it, W+2 … W+4 as the nightly builds a future
  week), variant *ad* (v3.5; at QB v3.6 adds hb1.0, not applied in this run, so the QB rows grade v3.5); one fit per
  season and position on 2016..S−1 (the production inputs); Half PPR scoring (League of Scrubs).
* **The calculator's number**: each player's projected points summed over weeks W+1 … W+4 (a week without a row —
  a bye, off the board — is 0).
* **The outcome**: what he scored in those four weeks (a week he did not play is 0: what a manager gets).
* **Players**: at each position the top players by the calculator's number — QB 24, RB 36, WR 36, TE 24 — among those
  with a market-week row.
* **Pairs**: every pair at the same position whose projected totals differ by **at most 20 %** of the larger (the
  close calls a trade asks about); also reported: the pairs that differ by more than 10 % (where the calculator would
  not call it about even).
* **Useful**: the favoured player's four-week total is higher than the other's (a tie counts half). The **rate** is
  the share of pairs; 50 % is a coin flip.
* **Baseline**: the side favoured by his own per-game record — his points per game this season through week W
  (played games) times his games in weeks W+1 … W+4 by the schedule; with no game this season, last season's points
  per game; a pair where either has neither is left out of both.
* **Reported**: rate by season and position, model and baseline, pairs counted; pooled = the mean over seasons. No
  keep rule: a grade. The calculator is "useful" where its rate is above 50 % and above the baseline's in at least 4 of
  the 5 seasons; "no better than his own record" otherwise.

**The result** (`scripts/analysis/ir4_useful.py`, run 10:30–10:37 ET after the definition above was committed in
`b03ccac`; 20 fits, about 20 s each; rate = share of close pairs where the favoured player scored more over the four
weeks; pairs pair-weighted within a season, then the mean over seasons):

| position | close pairs | calculator | his own record | not about even (> 10 %): pairs | calculator | his own record | seasons above both 50 % and the baseline | reading |
|---|---|---|---|---|---|---|---|---|
| QB (v3.5 rows) | 3,680 | 0.594 | **0.615** | 1,694 | 0.640 | 0.640 | 0 of 5 | no better than his own record |
| RB | 6,320 | **0.575** | 0.552 | 3,156 | 0.611 | 0.572 | 4 of 5 | useful |
| WR | 8,643 | **0.584** | 0.539 | 3,847 | 0.629 | 0.569 | 4 of 5 | useful |
| TE | 2,939 | **0.555** | 0.524 | 1,463 | 0.601 | 0.523 | 4 of 5 | useful |

**2026-10-09 (PO, Wave I-T): the quarterback row re-graded on the current version.** IT-5 ran ud1.0 on v3.6's rows
(§ "v3.7: the role forecast (IT-5)"; `scripts/analysis/it5_role.py v36`, re-run by the PO with the same output): 3,999
pairs, the calculator's side 0.613 against 0.595 for his own record, above both 50 % and the record in 4 of the 5
seasons — "useful" by this section's rule, by the smallest margin of the four positions. The row above is v3.5's and is
kept as the record of what the site said until this date; `provenance.USEFUL["QB"]` and
`context_record.USEFUL_GRADES["QB"]` hold v3.6's.

By season (calculator / his own record): QB 0.580 / 0.647, 0.578 / 0.590, 0.632 / 0.643, 0.593 / 0.594, 0.586 / 0.603;
RB 0.554 / 0.586, 0.572 / 0.513, 0.578 / 0.554, 0.603 / 0.582, 0.569 / 0.524; WR 0.604 / 0.613, 0.615 / 0.558, 0.553 /
0.526, 0.566 / 0.498, 0.583 / 0.500; TE 0.544 / 0.535, 0.547 / 0.474, 0.572 / 0.545, 0.562 / 0.500, 0.550 / 0.565 (2021
… 2025). All positions, pair-weighted: 0.577 / 0.600, 0.587 / 0.539, 0.577 / 0.558, 0.580 / 0.538, 0.575 / 0.534.

**Reading.** On a close one-for-one at running back, receiver or tight end, the side the calculator favours scores more
over the next four weeks about 56–58 times in 100 (60–63 when it does not call it about even), and more often than the
side the player's own per-game record favours in 4 of 5 seasons. At quarterback it is right about 59 times in 100 but
**no better than his own per-game record** (0.594 against 0.615; level when it does not call it even) — the same
finding as § "v3.6" (a QB's later weeks are about his level, which his record holds), measured here on v3.5's rows;
v3.6's blend moves QB later weeks toward that record and is not in this run. What this is not: a package of several
players, a cross-position trade, the league's lineup effect (the connected calculator's number) or whether the other
manager accepts. The trade verdict's "about even" band is not graded by this either.
### His own record beyond next week at RB / WR / TE (the simple baseline) — definition written at 10:49 ET 2026-10-08, before any of its numbers was read

The windows above have a simple baseline at QB only. **The baseline**: a player's points per game this season through
week W (his played games), or last season's when he has not played this season; a row whose player has neither is left
out of both the model's and the baseline's numbers. **The rows**: `iq1_horizon.future_rows` as of W = 3, 5, 7, 9 of
2021–2025, horizons 1–8, variant *ad* (v3.5 = v3.6 at RB / WR / TE), one fit per season and position, both house
scorings; scored per season × W × target week × position × league on the players who played (≥ 8 a cell), MAE and
Spearman, pooled as above (next four weeks = h 1–4, rest of season = h 1–8; mean over cells within a season, then
over seasons). QB is run too, as a check against B2 (v3.5's rows). **The reading** (a grade, no keep rule): the model
"beats his own record" in a window at a position when its Spearman is higher **and** its MAE lower in at least 4 of the
5 seasons; "level with his own record" when neither side does that; otherwise "behind his own record".

**The result** (`ir4_useful.py --baseline`, run 10:50–10:55 ET after the definition was committed in `b148812`; 20
fits; 1,280 cells, 87,776 scored player-weeks; model / his own record, order and miss, mean over seasons; "ahead" =
seasons where the model's order is higher **and** its miss lower):

| window | RB | WR | TE | QB (v3.5 rows, his raw points per game) |
|---|---|---|---|---|
| next week (h 1) | 0.687 / 4.53 vs 0.644 / 4.70 (5 of 5) | 0.618 / 4.46 vs 0.572 / 4.64 (5) | 0.605 / 3.24 vs 0.519 / 3.45 (5) | 0.565 / 6.51 vs 0.484 / 7.14 (5) |
| next four weeks (h 1–4) | **0.664 / 4.64 vs 0.624 / 4.82 (5 of 5)** | **0.595 / 4.49 vs 0.560 / 4.64 (5)** | **0.570 / 3.35 vs 0.501 / 3.54 (5)** | 0.505 / 7.02 vs 0.466 / 7.44 (4) |
| two to eight weeks (h 2–8) | 0.636 / 4.73 vs 0.599 / 4.95 (5) | 0.569 / 4.62 vs 0.542 / 4.77 (5) | 0.545 / 3.42 vs 0.485 / 3.59 (5) | 0.454 / 7.58 vs 0.449 / 7.80 (3; behind in 1) |
| rest of season (h 1–8) | **0.642 / 4.71 vs 0.605 / 4.92 (5)** | **0.575 / 4.60 vs 0.546 / 4.75 (5)** | **0.553 / 3.40 vs 0.489 / 3.57 (5)** | 0.468 / 7.44 vs 0.453 / 7.72 (3) |

**Reading** (the rule): at running back, receiver and tight end the model **beats his own record** in every window, in
5 of 5 seasons (order +0.03 to +0.09, miss −0.15 to −0.22). At quarterback (v3.5's rows, against his raw points per
game, a weaker baseline than B2) it beats it over the next four weeks (4 of 5) and is **level** two to eight weeks out
and over the rest of season (3 of 5) — against B2 (role, opponent, line) v3.6 is level (above). The record's and
About's RB / WR / TE numbers are this run's (the rows with a record: next week's model numbers stay IQ-1's, within
0.02; IQ-1's 2–8 cells on all rows are 4.70 / 4.59 / 3.41, on these rows 4.73 / 4.62 / 3.42).
<!-- ---- end IR-4 -->

### A status that rarely plays (av1.1, IS-1, Wave I-S, 2026-10-08; `src/league_lab/availability_gate.py` `P_PLAY`, `UNLIKELY`)

**The rule, written before the numbers were read.** A game status (Out / Doubtful / Questionable on the injury
report) whose players played in **fewer than 25 %** of cases is **unlikely**: he sits this week exactly as a player
who cannot play (`sits()` true — 0 this week with the reason from `project`, out of this week's rankings and tiers,
"He is doubtful" in "Who should I start?", the same request-time gate), but he is **not** out indefinitely (his later
weeks stay), and his block carries `p_play` (the measured rate, two digits) so the words can say it. A status at or
above 25 % stays ranked and flagged, with its `p_play` for the words. A Questionable player's projection is **not**
scaled unless the bias table shows the stored number off by more than 10 % for that group — and then the number goes
to the PO, and no scaling ships that the PO has not seen.

**The measurement** (`<scratchpad>/is1/measure.py`, read only, on `league_lab_iq4`): nflverse's weekly injury reports
(`staging.stg_nflverse__injuries`, `game_type = 'REG'`, 2016–2025, the final report's status per player-week), QB / RB /
WR / TE; "played" = any offensive or special-teams snap (`intermediate.int_player_game_snaps`) or a stat line
(`fct_player_game.played`) that week. Points: Half PPR from nflverse's standard and PPR totals. "His season average" =
his points per game in the games he played earlier that season (at least two), chosen over his projection because the
walk-forward projections (`ops.calibration_oof`, v3.0, 2023–2025) exist only for games he played — the model is
trained on played games, so it cannot say what happened to the players who sat.

| Status | Pos | Listed | Played | Played % |
|---|---|---|---|---|
| Out | all | 3,165 | 2 | 0.1 % |
| **Doubtful** | all | **520** | **6** | **1.2 %** |
| Doubtful | QB / RB / WR / TE | 55 / 158 / 206 / 101 | 0 / 2 / 3 / 1 | 0 / 1.3 / 1.5 / 1.0 % |
| **Questionable** | all | **4,294** | **2,860** | **66.6 %** |
| Questionable | QB / RB / WR / TE | 319 / 1,115 / 2,026 / 834 | 146 / 708 / 1,425 / 581 | 45.8 / 63.5 / 70.3 / 69.7 % |

Doubtful by season (played / listed): 2016 0/76, 2017 1/36, 2018 1/43, 2019 1/50, 2020 2/52, 2021 0/63, 2022 0/50,
2023 1/49, 2024 0/72, 2025 0/29 — never above 4 %. **Doubtful is unlikely (`p_play` 0.01); Questionable is not (0.67).**

When he played, against his own season average (games with two or more earlier games that season):

| Status | n | Points when he played | His season average | Ratio | Ratio, zeros included |
|---|---|---|---|---|---|
| no status (all played games) | 41,388 | 7.61 | 7.44 | 1.02 | — |
| Questionable, all | 2,373 | 6.88 | 8.01 | 0.86 | 0.62 |
| Questionable QB / RB / WR / TE | 130 / 580 / 1,188 / 475 | 14.30 / 8.16 / 6.40 / 4.50 | 15.87 / 9.11 / 7.67 / 5.35 | 0.90 / 0.90 / 0.83 / 0.84 | 0.51 / 0.62 / 0.64 / 0.65 |
| Doubtful (4 who played) | 4 | 4.15 | 7.90 | 0.53 | 0.005 |

**How the stored projection treats each status today.** The model has one injury input, "Listed Questionable on the
injury report" (`questionable`), fitted on played games only; its measured importance is about 0 points (2025:
−0.0001 on the total). Walk-forward (v3.0, Half PPR, 2023–2025, played games only): projection ÷ his season average
is 1.03 with no status and 0.97 when Questionable — about a 5 % discount. Doubtful and Out have no input: the projection
is a healthy player's. **Bias of the stored number:**

| Group | Rows | Projection | Actual | Bias |
|---|---|---|---|---|
| walk-forward, Questionable, he played (2023–2025) | 672 | 7.61 | 7.24 | +5 % |
| walk-forward, no status, he played | 16,623 | 6.92 | 6.87 | +1 % |
| Questionable, zeros included (66.6 % played × 7.24) | — | 7.61 | ≈ 4.82 | **≈ +58 %** |
| 2026 stored board weeks 1–4, Questionable (League of Scrubs, zeros included) | 55 | 6.33 | 3.61 | **+75 %** |
| 2026 stored board weeks 1–4, Doubtful | 10 | 6.29 | 0.00 | (all sat) |
| 2026 stored board weeks 1–4, no status | 2,268 | 5.64 | 4.01 | +41 % (includes every bench player who did not play) |

The Questionable group is off by far more than 10 % once the games he sits count as zeros: **the PO's number is
≈ +58 % (history) / +75 % (2026, n = 55)**. Per the rule nothing is scaled: a Questionable player stays ranked,
flagged, with "players listed questionable have played about 67 in 100 times; ranked as if he plays." Whether to
scale him (by about 0.62, the played share × the when-played ratio) is the PO's and Andrew's decision.

### The week's own injury report, a frozen week, the audit's two lines (av1.2, IT-2, Wave I-T, 2026-10-09)

* **The old field at its cause.** `mart_player_next_matchup` took the newest injury-report row of any week; its
  report fields (`injury_status`, `injury`, `practice_status`) are now the coming week's only (`injury_week =
  next_week`), NULL otherwise, `injury_week` kept ("last listed in week N"). Unit test
  `next_matchup_report_is_the_coming_weeks_only` (fails on the old SQL: FAIL 1). On `league_lab_iq4` (calendar next
  week 4): players with a report word 63 → 39; the 24 who lost an older week's word include Kyler Murray (week 2 "Out"),
  Joe Burrow (week 2 "Questionable"), Jaylen Warren and Rome Odunze; `mart_player_availability` rows with a word
  126 → 78, 24 of the 48 lost on free agents (Murray in League of Scrubs among them); `mart_player_role_alerts`
  (latest 765): `trigger_ended` 86 → 88, `trigger_injury_now` 48 → 42.
* **A third source.** The week's own injury report (`mart_player_week_projections.report_status` of that week — the
  nightly rebuilds it, also for a frozen week) is the gate's third source, after the stored record, Sleeper and ESPN
  (`availability_gate.merge`, shared by `availability.statuses` and the audit). **It has a week, not a time**: an
  undated word, it rules only when no dated word speaks about him; any dated word outranks it — even an older
  reserve-list word (IR from September stays IR, never "Out", or his season would come back) — and a dated game
  status from before the week has already been dropped as last week's. On a copy with neither live source, a player
  Out on this week's report is not ranked; on the live site the feeds speak first.
* **A frozen week's record: nothing is written.** A week's rows freeze at its first kickoff (`freeze_plan`) and are
  never rewritten; `availability` is part of that record — what was known at kickoff and why a row is 0. Writing
  Friday's news into a kickoff row that still carries 12.94 would make the record say something nobody knew at
  kickoff, and a grader who reads `availability` to tell a decision-0 from a number would grade a different set of
  rows after the fact. So `project` writes nothing to a frozen week; the three readers that need Friday's news read it
  at read time: the routes (`availability.statuses`: stored record + Sleeper + ESPN + the week's report), the nightly
  lineup solve (`lineup._proposed_player`: the stored record + `report_block` of the week's report), the audit (the
  directory). A grader of the frozen projections reads `proj_points` / `p10`–`p90` exactly as published and
  `availability` exactly as known at kickoff.
* **The audit's first rule, two lines.** (a) **the alarm**, must be 0: rows a visitor can see — the stored lists after
  the routes' own request-time gate (the stored record, the directory standing for the live Sleeper word, the week's
  report); (b) **a note**: stored rows that still carry a number for a player who sits (a week frozen before his
  news), with the names and whether only the live word hides them. Who sits is still the directory's word alone.
* **Questionable by position** (2016–2025, played = a snap or a stat): QB 146 / 319 = **45.8 %**, RB 708 / 1,115 =
  63.5 %, WR 1,425 / 2,026 = 70.3 %, TE 581 / 834 = 69.7 %. The 25 % rule per position: **no position falls under
  it** (lowest QB 45.8 %); Doubtful by position 0.0 / 1.3 / 1.5 / 1.0 % — under it at every position. The row says
  "Questionable: about 1 in 2 play" (QB), "about 2 in 3" (RB), "about 7 in 10" (WR, TE) — the nearest plain fraction.
<!-- ---- IT-1 -->
### One basis on every trade screen (ct1.2, IT-1, Wave I-T, 2026-10-09; `decisions.it1_*`, `trades.basis_best_move`)

* **The Finder's rows are the calculator's answer** (`it1_row_decision`): each row's package goes through `ir2_decision`
  on the row's own card (the covered pair the card priced), then `provenance.with_trade` / `rule_trade` exactly as
  `POST /api/trades/evaluate` (a withheld verdict is not credible in the Finder either). The row's label, gains, strip,
  story, alternative line, tier and order (beats your best waiver move first, then the gain beyond it; IE-1's cheaper
  package never below its extra-asset twin) are copied from it; a compact copy rides on the row (`decision`). The
  search that proposes the packages is still `trades.partners` (roster-only gains); a package whose decision does not
  raise both lineups is not listed (`search.dropped_on_the_basis` counts them). A row whose partner's own move was not
  compared (IL-4) says so in its card and recommendation; its key and label are the calculator's.
* **The best waiver move on the basis** (`trades.basis_best_move`, used by `ii1_alternative` for both teams): each week's
  pool is the roster with its empty starting slots filled from that week's free pool; an add is worth what it raises
  that lineup (`best_fill`'s entry bar). Moves tried: an open spot, else a drop of the bench player with the fewest
  rest-of-season points (a starter only when the bench is empty: dropping a starter would let the free pool refill his
  slot weekly — a second pickup). Free agents used as a fill are not candidates. The basis move replaces the IF-1 / IF-2
  pick when it adds more on the basis (`roster_only_pick` keeps the other). The Finder's "Your best move" is the same.
* **One minus sign**: `it1_minus` on every sentence of the decision, the card and the Finder's headline.
* Not graded: whether the basis's pickups are available (another team can add the player first) — said on the card.
<!-- ---- end IT-1 -->

### The live week after its first kickoff (fr1.0, IU-2, Wave I-U, 2026-10-09) — the rule, written before the code

**What reads the frozen rows today** (read first, `projections.py` / the record marts / the nightly):

* The **decision record**: `ops.projections` (house leagues) and `ops.projection_lines` / `ops.projection_ranges` /
  `ops.kd_lines` / `ops.kd_ranges` (NFL-wide) rows of a league-week (or week) whose first kickoff has passed —
  `freeze_plan`'s `keep`, labelled `frozen_source = 'kickoff'` (written before the first kickoff: the board managers
  saw) or `'refit'`. They are graded by: `drift` / `load_board` → `ops.projection_drift` → `mart_projection_drift`
  (About's grades, the honest floor's coverage, `frozen_share`); `mart_projection_record` (only `frozen_source =
  'kickoff'`: our board against Sleeper's last pre-kickoff snapshot); `context_record` (`PROJ_SQL`, the record's
  source label); `signals` (no scenario for a kickoff week); `lineup.lineup_record` (the lineup recommended before the
  first kickoff, reconstructed from frozen rows); `market_record`. Kept across nights by `restore_state` (hosted copy)
  and the archive (`save-record` → `RECORD_DIR`, `restore_record_from_archive`); held to "written before the first
  kickoff" by `assert_frozen_projections_precede_kickoff` / `assert_frozen_nfl_wide_precede_kickoff`.
* The **live readers** of the same rows: `mart_player_week_projections` (every house screen, the card's chart,
  `ratings`), the ROS mart's board ("a week held twice keeps the frozen row"), `anyleague`'s NFL-wide board
  (`_FRESHEST`: frozen first — every reference key and any league on demand), `ratings` / `unitcard` (`frozen_source`
  shown as the row's source), the lineup and waiver solves inside `project` (`lineup.lineups` reads `ops.projections`
  for the week), My Week's realised rows (`ops.lineup_totals.is_realised`: played weeks, from Sleeper's points).
* **Why the whole week freezes at once**: the unit of `freeze_plan` is (league, week) — one label, one `frozen_at`,
  one `fitted_at` per unit, which the record's grades and both freeze tests assume (a week is "the board as
  published"), and a partly rewritten week would mix two fits under one label.
* **What a Saturday re-projection of a Sunday game would change** (the model's inputs for week W are as-of week W,
  `assert_features_never_peek`): Thursday's game does **not** enter a Sunday player's season-to-date features (they
  stop at week W−1). What does change between Thursday and Sunday: the week's **injury report** (`report_status`, the
  `questionable` input; Friday's final — and through it the personnel inputs of v3: `pn_top_target_out`,
  `pn_top_rusher_out`, `pn_teammate_share_out`, `pn_absence_beneficiary` for RB / WR / TE, the line starters out, and
  QB `pn_qb_*` (who starts), all read from week W's report and the reserve lists), the **market** (`implied_team_total`, `spread_line` as lines move), the
  **roster file / depth chart / starter overrides** (`int_depth_chart_current`, IQ-2's seed: who starts), the gate's
  word (Sleeper / ESPN / the report: a player who sits is 0). And one thing that must **not** move: the fit itself
  (tonight's models on the same training seasons — the coefficients of a re-run are the same up to the rows the
  calibration reads; `calibration.future_inputs` / `horizon_blend_lines` act on weeks after the market week only).
  So a re-projection of unplayed games is the same model on fresher inputs, not a peek at the week's results.

**The rule.**

1. **A game's rows are the record once that game kicks off.** Until then the nightly may re-project them with
   today's inputs. The board managers saw at the week's first kickoff (`frozen_source = 'kickoff'`) stays **kept,
   unchanged, where it is**, and every grade keeps reading it there (nothing above changes).
2. **Where the live number lives**: a separate overlay table, `ops.projection_live` (the shape of `ops.projections`
   plus `game_kickoff`), holding only the rows of the started week's games that have not kicked off, replaced on
   every run (empty when no week is under way, or when the switch is `week`). `db migrate` creates it. Size: one row
   per house league × player of an unplayed game, about 1,200 rows ≈ 0.3 MB on the hosted copy (it rides the `ops`
   publish; no grade reads it).
3. **The switch, `LEAGUE_LAB_FREEZE=week|game`, default `week`** — today's behaviour bit for bit: `freeze_plan`,
   the writers and every reader are untouched; `ops.projection_live` stays empty. With `game`: `project` writes
   `ops.projection_live` (the fresh rows of the unplayed games, through the same availability gate as the live week:
   a player who sits is 0 with the reason); `mart_player_week_projections` takes the live row for a (league, week,
   player) when one exists, else the stored one — so the house screens, the card and the lineup readers of the mart
   read Sunday's number until that game kicks off. Played and in-progress games keep their stored rows.
4. **Shadow first.** With the switch still `week`, `project` computes what `game` would write and saves the players
   whose live-week number would move by 2 points or more, with the reason (who sits; whose teammate sits), to
   `logs/freeze_shadow.json`; `league-lab freeze-shadow` prints it (a soft nightly step, seconds, never fails the
   night).
5. **What moves with `game` and what does not**: the injury report, the gate (Sleeper / ESPN / report), the market
   lines, IQ-2's starter override and the depth chart move a re-projection to the extent the model reads them (the
   override and the depth chart through who is the listed starter; the report through `questionable`, the gate and
   the personnel inputs). *Corrected 12:15 ET, before any code or number:* the first text of this point said the
   model has no "teammate out this week" feature — wrong: projection v3 reads `pn_top_target_out` /
   `pn_top_rusher_out` / `pn_teammate_share_out` / `pn_absence_beneficiary` (RB / WR / TE) and `pn_qb_*` (QB) from
   week W's report, so a starter ruled Out on Friday moves his teammates' numbers in a Saturday re-projection, by
   as much as the model learned those inputs to be worth. The shadow names the teammate who sits when it can.
   *Precised 12:42 ET (read in the SQL; a description, not a rule):* the **depth chart** does not
   reach the projections (`int_depth_chart_current` feeds `mart_player_next_matchup` and `mart_starter_check`, not
   `mart_player_week_features`); **who starts at QB** does — the schedule's projected starter or IQ-2's override
   (`int_pn_team_game.starting_qb_id`) — through `pn_qb_*`, on the **QB rows only** (RB / WR / TE read no QB input:
   a QB change reaches his receivers only through the market's implied total); the **roster file** through the
   reserve lists (the gate's fallback, the personnel inputs' "gone"); the **report** through the gate,
   `questionable` and the personnel inputs (RB / WR / TE teammates out, line starters out).
6. **Housekeeping of the overlay** (precision of point 2, before the code): a run deletes and rewrites the live rows
   of the games that have not kicked off; a game that kicked off since the last run keeps the live rows it had (the
   number at its own kickoff) until the week is over; with no week under way, or with the switch `week`, the
   overlay is emptied. Kicker and defense rows follow the same rule (their team's game).   overlay is emptied. Kicker and defense rows follow the same rule (their team's game).

**The evidence on the past — the rule, committed before its numbers (12:30 ET).** The warehouse dates one piece of
Saturday's news: week W's final injury report (nflverse; Friday's designations). It holds no Thursday copy of the
market lines, the depth chart or the report, so a "Thursday board" can only be rebuilt as the same model without
Friday's designations. Study:

* **Boards.** *Thursday* T: the model's number for every QB / RB / WR / TE player-week (a fit on the seasons before,
  as `project` fits: 2025 from a 2016–2024 fit, 2026 from the 2016–2025 fit), the week's features as built.
  *Saturday* S: T with every player whose final report says Out or Doubtful (or who is on a reserve list) set to 0 —
  the gate's part of a re-projection. 2026 week 4 also with its real kickoff board (`frozen_source = 'kickoff'`, v3.0)
  as T. The features as built already carry the final report (`questionable`, the personnel inputs), so T is more
  informed than a real Thursday board: the measured gain is a lower bound for the gate's part and says nothing about
  the teammates', the market's or the depth chart's part.
* **Population.** Players of the games after the week's first kickoff; weeks 1–18 of 2025 and 2026 weeks 2–4 (weeks
  2–3 of 2026 have no kickoff board, so only the rebuilt T there). Scored on the points they scored in the reference
  scoring (`ppr`), 0 when they did not play. (a) All of them; (b) those whose status changed: Out / Doubtful on the
  final report and not already on a reserve list at the week's start.
* **Metrics.** MAE (points), and Spearman within week × position averaged over week × position cells with 8 or more
  players.
* **Decision.** S is "better" if its MAE is lower in (a) in 2025 and in 2026 weeks 2–4 and its Spearman is not lower
  by more than 0.005 in either. Better → the hand-back recommends `game` after one weekend of the shadow; not better →
  the switch stays `week` and the shadow is the deliverable. Either way the number is the gate's part only.

**Result (IU-2, numbers after the rule; a refit of today's v3.6 on the seasons before, ppr, players of the games after
the week's first kickoff):** 2025 weeks 1–18, 9,594 player-weeks: MAE T 4.238 → S 3.249, Spearman 0.614 → 0.746 (72
week × position cells); 2026 weeks 2–4, 1,699: MAE 4.248 → 3.444, Spearman 0.606 → 0.713 (12 cells). Status changed
(Out / Doubtful on the final report, not on a reserve list): 2025 344 player-weeks, MAE 6.763 → 0.000 (none of them
played — 25 were Doubtful); 2026 45, 7.113 → 0.000; Spearman not computable (no cell of 8). Sensitivity, not the
decision — a Thursday board that already zeroed the reserve lists (as the gate does since IR-1): 2025 MAE 3.491 →
3.249, Spearman 0.713 → 0.746; 2026 3.632 → 3.444, 0.689 → 0.713. 2026 week 4's real kickoff board exists only in the
house scorings (ppr's week 4 ranges are refit values), so the rule's line for it is not computable as written; in
those scorings (labelled extra): scrubs MAE 3.957 → 3.135, Spearman 0.581 → 0.708; dynasty 4.778 → 3.802, 0.585 →
0.710 (554 players). **Verdict by the rule: S is better** in both seasons. What it means: the measured part is the
gate's — which the screens already apply at request time with the switch `week` (a player who sits is hidden); what
`game` adds beyond that (the stored number every solve and grade reads, his teammates' inputs, the market, the depth
chart) is not measured here. The hand-back recommends `game` after one weekend of the shadow.

**fr1.1 — the rule as it now stands (IV-1, Wave I-V, 2026-10-09).** With `LEAGUE_LAB_FREEZE=game`:

1. **The record is the kickoff board.** Every stored table keeps the week's rows as they were at its first kickoff
   (`freeze_plan`, untouched); every grader reads them there: `ops.lineup_record` (its reconstruction too: `lineup`
   reads the kickoff board for it), `context_record`, drift, `mart_projection_record`, odds grades, both freeze tests.
2. **The live number has one home per stored table**: `ops.projection_live` (house leagues), `ops.projection_lines_live`,
   `ops.projection_ranges_live`, `ops.kd_lines_live`, `ops.kd_ranges_live` (each `like` the table it overlays, plus
   `team`, `game_kickoff`; created by `db migrate`), written by `project` in one transaction: tonight's rows of the week
   under way for the units whose game had not kicked off, through the same gate as the live week (who sits: 0 with the
   reason; a kicker who sits: 0).
3. **One place answers "his number for the week under way"**: `league_lab.live_week.sql` — a stored table's rows
   without an overlay row, plus the overlay rows cast to the stored table's own columns. The API applies it to every
   statement it runs (`db._run`); `project`'s lineup and waiver solves apply it to their reads; the house marts read
   it in SQL (`mart_player_week_projections`). An overlay that does not exist or holds no row: the statement unchanged.
   The API follows the data, never an environment variable.
4. **A game that has kicked off keeps the last live number written before its kickoff** (the overlay is state:
   `STATE_TABLES` carries it), the same on every screen. The overlay of a week is read until the first nightly after
   the week's last kickoff, which empties it (no week under way); from then the played week shows the kickoff board.
5. `LEAGUE_LAB_FREEZE` unset or `week`: `project` empties every overlay; every reader reads the kickoff board, as before
   IU-2 (0 cells differ against `main`).
6. **The words follow.** In a week whose first game has kicked off, a player cleared after that kickoff is not told "his
   number comes with the next update" (no update brings one with `week`): "His status changed after this week's numbers
   were set at its first kickoff (…); there is no number for him this week." With `game` his live row carries tonight's
   word, so he has his number.
<!-- ---- IU-1 -->
### The Trade Finder searches on the basis; the basis waiver move nets its drop (ct1.3, IU-1, Wave I-U, 2026-10-09; `trades.partners(free=…)`, `trades.basis_best_move`, `decisions.it1_basis_alternative`)

* **The search proposes on the basis** (`trades.partners(..., free=…)`, the API's `/api/trades/partners`): every entry
  bar, loss and package gain the branch-and-bound reads is on the replacement frame — each roster-week's pool carries
  the free agents `fill_lineup` puts in its empty starting slots (`trades._covered_pool`), and a package's gains are
  each side's covered total after the trade (cuts included) against its covered total before. The bounds stay valid on
  that frame (tests/test_iu1_trades.py: the bounded search's best 1-for-1 is the exhaustive one); they ignore the one
  rule of `covered_pair` (a free agent never counted for both teams), which the decision applies to every row shown.
  `search.search_basis` says which frame proposed ("replacement"; `LEAGUE_LAB_FINDER_SEARCH=roster` switches back to
  the roster-only search for a comparison). IF-2's roster-only ladder (`rank_partners`, `row_story`) is no longer
  computed: the rows' order is the decision's (`it1_rank`). IE-1's one-of-two is priced on the same frame.
* **The rule that shipped it, committed before its numbers** (docs/STATUS.md § "Wave I-U" (IU-1)): the basis search is the default
  only if, on Scrubs roster 2, the Test League roster 3 and the Dynasty roster 12 at the pinned moment, its
  worth-proposing list is never shorter than the roster-only search's and every roster-only worth-proposing trade is
  found or replaced by one with the same partner and more gain; cold and warm within 1.5× of main's.
* **The basis waiver move nets its drop** (`waivers.choose_drops`' rule, the one the roster-only move's
  `net_horizon_gain` uses): net = the move's gain on the frame − (the drop's cost − his lineup loss), the cost the most
  of his lineup loss (on the frame), his season value above replacement (`price_by_player`) and his backup cover
  (`waivers.depth_lost` on the frame's weeks); his starts after the window and a role scenario's upside are not read
  here (unknown, as the sweep treats a missing piece). Up to three bench players are tried (fewest rest-of-season
  points first) and the best net wins. The roster-only pick is netted the same way before the two are compared; when
  the frame already uses that pick as a fill (a free kicker covering a bye), he is priced over the next free agent
  (`covered_move`'s number) and his drop netted. The netting rides on the move (`drop_cost`) and in its sentence.
* Not graded: a drop's starts after the window and its upside (the waiver sweep's other two pieces).
<!-- ---- end IU-1 -->

## A game left early (lf1.2, IX-1, Wave I-X, 2026-10-11) — the definitions and the grade's rule, written before any number

Andrew, 2026-10-11 00:31: a receiver who leaves early in the second quarter (Ja'Marr Chase, a concussion) shows an
artificially low target share for that game. Written at 00:55 ET, before any number of this section was read.
`fct_player_game.target_share` stays what it is (his targets ÷ his team's targets for the whole game); the columns
below are added beside it (`int_player_game_on_field`, joined onto `fct_player_game`). **The projection's inputs do not
change in this package** (IX-6 decides whether they should, by its own rule).

**On-field target share, exact** (`on_field_basis = 'participation'`; 2016 – 2025, the seasons nflverse's
participation file covers): his targets ÷ the team's targets on the plays he was on the field (`bridge_play_participation`
× play-by-play). A target = a play-by-play pass attempt with a receiver (no two-point tries); a carry = a rush attempt with
a rusher (no two-point tries). Numerator and denominator both from play-by-play. The same for carries.

**On-field target share, estimated** (`on_field_basis = 'snaps'`; every season with snap counts, the only one for 2026
— the participation file arrives after the postseason): his targets ÷ (the team's targets × his share of the team's
offensive snaps, `offense_snap_pct`); NULL when his snaps are unknown or zero; never above 1 (capped). The same for
carries. The shipped columns (`on_field_target_share`, `on_field_carry_share`) use the exact share where it exists and
the estimate otherwise, and say which (`on_field_basis`). Windows: summed on-field numerators ÷ summed on-field
denominators (rule 1), over the games where the denominator is known. lf1.2 (2026-12-26): a window's share above 1 is
unknown (—), not 100%: his own count is above the estimate of his team's plays with him on the field, so the estimate failed.
One game's stored share keeps its cap.

**Left early** (`left_early`, `left_early_reason`; knowable when the game ends — nothing from a later week; every
season with snap counts, 2026 included; no hand list). For a player-game he played:

* **the snap drop**: his `offense_snap_pct` is at most half the median of his previous games of the same season (regular
  season, played, snaps known), with at least two such games;
* **the injury signal**: a play-by-play note "<TEAM>-<jersey>-<name> was injured during the play" in this game that
  names him. He is identified by the play's ids first: the note's name equals the play's passer, receiver or rusher
  name and the note's team is the offence → that player's id. A note naming anyone else is **unmatched** (counted, never
  guessed; no name match beyond the play's own ids).

Candidates (defined now, before running):

* **LE-A** = the snap drop **and** the injury signal.
* **LE-B** = the snap drop **and** (the injury signal **or** he touched the ball — a target or a carry — in the first
  half and never after it).
* LE-0 = the snap drop alone (a reference row; it also catches benchings, so it cannot ship).

**The truth** (2016 – 2025, from participation): he **left early** when his last offensive play on the field came
before the fourth quarter (quarter 1 – 3) while his team ran at least 15 more offensive plays after it (plays in the
participation file), **and he was hurt**: an injury note identified for him in that game (as above), or a game status
(Out, Doubtful, Questionable) on his team's injury report for the following week, or he did not play his team's next
regular-season game of the season. (The truth may read the next week; the rule may not.)

**The grade, and the rule that picks**: on 2016 – 2025, regular season, RB / WR / TE / QB player-games he played:

* (a) the estimate against the exact share: the mean absolute difference of the target share (players with a target
  on the field or a known estimate) and of the carry share, on all player-games and on the truly-left-early ones;
  reported as is — if the estimate is poor on left-early games, this section says so in one sentence and the screen's
  key says it is an estimate;
* (b) each candidate against the truth: precision and recall (and F1) on all player-games where the snap drop can be
  evaluated (two previous games). **The shipped rule is the candidate with the higher F1; a tie ships LE-A** (the
  narrower one). It ships for display in any case (it changes no projection); IX-6 reads it.

**Display-only extension** (never an input): the game log's reason adds "then missed week N+1" when he did not play
his team's next game — a later week's fact, on the screen only.

**The result** (`scripts/analysis/ix1_left_early.py`, 01:00 ET, after the rule's commit `01a4f3a`). 2016 – 2025, regular
season, QB / RB / WR / TE player-games he played: 54,551; with participation 53,652; truly left early 1,926.

| (a) estimate against exact | Player-games | Mean abs. difference | Median | 90th pct | The whole-game share's difference |
|---|---:|---:|---:|---:|---:|
| target share, all | 52,131 | 0.035 | 0.013 | 0.086 | 0.087 |
| target share, left early | 1,732 | 0.060 | 0.017 | 0.178 | 0.200 |
| carry share, all | 52,314 | 0.038 | 0.000 | 0.136 | 0.118 |
| carry share, left early | 1,743 | 0.047 | 0.000 | 0.180 | 0.247 |

The estimate is a third of the whole-game share's error on the games that matter (left early: 0.060 against 0.200 for
targets), but it is **coarse in the tail**: one left-early game in ten is off by 18 share points or more (snap share
treats every snap alike; a receiver hurt on a pass-heavy drive is on the field for more of the targets than of the
snaps). The screen says 2026's is an estimate.

| (b) against the truth (42,803 player-games with two previous games; 1,465 true) | Flagged | Precision | Recall | F1 |
|---|---:|---:|---:|---:|
| LE-A snap drop + injury note | 224 | 0.955 | 0.146 | 0.253 |
| **LE-B snap drop + (note or no touch after half-time)** | 1,367 | 0.437 | 0.408 | **0.422** |
| LE-0 snap drop alone (reference) | 3,719 | 0.219 | 0.557 | 0.315 |

**By the rule, LE-B ships** (the higher F1). Plainly: LE-B's mark is right less than half the time (the "no touch after
half-time" arm also catches a player pulled from a lost role or a blowout), while LE-A is right 19 times in 20 but finds
one left-early game in seven (386 of the 1,465 true cases carry an injury note that names him by the play's own ids; 816 show the snap drop).
The reason says which signal fired ("hurt on a play in the 2nd quarter" / "no target or carry after half-time"), so the
screen never says "hurt" without the note. LE-A's precision per season: 0.86 – 1.00 (2016 – 2025). IX-6 may prefer
LE-A's precision for the projection; that is its rule to write.

**The projected target share** (`onfield.projected_target_share`): his projected targets ÷ the projected targets of
his team's players the model projects that week (QB / RB / WR / TE lines; a player who sits counts 0; a player without a
line is not in it). On 2026 weeks 1 – 4 the team's summed projected targets average 32.8 against 31.2 real targets, and
the projected share is 0.051 from the real whole-game share on average (1,281 RB / WR / TE player-weeks) — context, not a
graded forecast against a baseline.

**The projected target share, lf1.1 (IX-6, 2026-10-11)** — lf1.0's denominator (every projected player listed on his
team) summed to 40 – 47 targets a team (week 5: median 40.1, max 50.3; weeks 1 – 4: 43.6 – 47.1) against 29 – 33 in a
real game: the lines hold about 18.6 players a team (three quarterbacks, every backup), and each line is an "if he
plays" number, so the backups' few targets each add up; a share over that total understated every starter. **The
projection does not hand out too many targets**: summed over the players who did play, weeks 1 – 4's projected
targets average 31.7 a team against 31.2 real. lf1.1: **his projected targets ÷ the projected pass attempts of his
team's projected starting quarterback** (`mart_starter_check.projected_qb_id`, the starter the projection uses; the
live week's lines before kickoff), capped at 1; None when the starter has no line that week. Checked on 2026 weeks
1 – 4 (frozen lines; 1,195 RB / WR / TE player-weeks he played): the starters' projected attempts average 30.4 against
31.2 real team targets (32.9 real attempts); the share is **0.056** from his real target share on average, **+0.009**
on average (it reads a little high: a pass attempt is not always a target). Context, not graded against a baseline: the
card's Usage tab shows it as one line.

## Stats by game situation (IX-3, Wave I-X, 2026-10-11) — the Stats table's situation filter

Andrew, 2026-10-11 00:31: "Can we see stats based on certain conditions? Like in the lead or trailing?" The card's Usage
tab answers it for one player (IX-2); the Stats table answers it for every player over any window.

* **The groups are IX-2's, in its words** (`player.SITUATIONS`, `stats.SITUATION_WORDS`): **When trailing** = his
  team behind by 9 or more when the play began; **Within a score** = 8 points or fewer either way, tied included; **When
  leading** = his team ahead by 9 or more. From the play's pre-play score state (`int_play_context_long`, context
  `score_state`: `trailing_9plus` · `trailing_1_8`, `tied`, `leading_1_8` · `leading_9plus`).
* **The model**: `analytics.mart_player_game_situation`, player × game × situation for every game he played (QB / RB /
  WR / TE): his targets, receptions, receiving yards, carries and rushing yards in those plays; his team's targets,
  carries and dropbacks in the same plays of the same game; `team_plays` = dropbacks + carries (IX-2's "plays of his
  team's"). The same play set and team join as `mart_player_context`; summed by player, season and group it equals that
  mart's five buckets exactly (0 of 20,306 player-season-situation rows differ, 2016 – 2026).
* **The window**: the Stats window's games he played (season, last 3 / 5 games played or calendar weeks, a week range);
  counts summed; a share = summed numerator ÷ summed denominator in the same plays (rule 1), **null under 20 of his
  team's plays** in the group (IX-2's floor: "too few to read"); a count is null when his team was never in the group in
  his games (unknown, not 0). Per game = the group's total ÷ his games played in the window.
* **Split**: targets, target share, receptions, receiving yards, carries, carry share, rushing yards. **Not split**
  (null with the reason, never the all-plays number): points (the box score is not split by play), snap share and
  target / carry share on the field (snaps are per game), air yards share, red-zone, efficiency, Next Gen Stats, Pro
  Football Reference, charting and the role changes (each from whole-game or weekly files), and the value column.
  Games stays: it is the window's sample.

## What we claim, said once (IX-5, Wave I-X, 2026-10-11) — the rules that word the evidence above

No new number. Each rule below words § "What each number has been checked against (IR-4)" and nothing else.

* **The trust line** (`provenance._checked_words`): per span (next week; two to eight weeks ahead), one status for
  every position in play → the span and that status; some position graded → "graded" and the positions that are not,
  each with its own status; **none graded and the statuses differ → every position named with its own status** (was:
  the worst status for the whole span, so a quarterback with a kicker read "no better than chance, quarterbacks weak").
  Tested over all 63 position sets × three spans (`api/tests/test_ix5.py`: the sentence is read back and compared with
  `CHECKS`).
* **The trade window's caption, Next 4** (`decisions.WINDOW_WHY`, `lib/decisions.ts`): from § "The trade calculator's
  windows" — RB 0.660, WR 0.594, TE 0.564 over horizons 1–4 (graded); QB 0.538 against his own record's 0.537 (level:
  "a lean, level with their own record"); K / DEF not pooled by window, 0.095 / 0.257 next week (weak) and 0.028 /
  0.040 two to eight weeks ahead (no better than chance): "a rough guide, no better than chance after next week".
  "Near enough to trust" is gone: nothing measured supports it for QB, K or DEF.
* **Waivers' strongest three** (`decisions.ix5_kd_last`, `ix5_guide_card`): the graded positions (QB, RB, WR, TE;
  one claim per position) are chosen on the window's lineup gain as before; **a kicker or a defense (K, DEF, MFL
  team K / DEF) is never chosen on the window's gain**: it is chosen only on this week's lineup gain (≥ 0.05), only
  when the graded positions leave room in the three, listed after them, its card's number is this week's gain (no
  window total), and it says it is a rough guide. Why: K / DEF order is 0.095 / 0.257 next week and no better than
  chance after. League of Scrubs team 2 (this database, week 5): before, the Patriots defense +13.65 over weeks 5–8
  (+4.28 this week) was the third strongest; after, Brian Robinson (RB, +3.84 over weeks 5–8) is, and the Patriots
  stay in Help now on this week's gain. Help now and My Week's claim were already this week's gain; a kicker's or
  defense's window total is no longer printed there either.
* **Net lineup points** (was "Fit", `roster_value.trade_candidates` `fit_week` / `fit_horizon`): his new team's
  best-lineup gain minus his old team's best-lineup loss, over the lists' weeks (the next four). One meaning on the
  screens; each team's own gain is "Improvement to your starting lineup" (`trades.fit_line`, the API's words since IT-1).
* **A defense's rank** (`research.gives_up_words`, `cards.rank_words`, `cards.reason_pieces`, `lib/research.ts`,
  `lib/words.ts`): one direction everywhere, 1 = gives up the most points to the position; "the most" / "the fewest"
  at the ends, "the Nth-most" between (was the nearer end's "Nth-fewest" and the Matchups screen's "#N toughest"). The
  API keeps `tough_rank` for old readers; no screen prints it. A corner's rank (#1 = the hardest to throw on) is his
  own list and says so.

## Does handling a shortened game make the projection better? (lf2.0, IX-6, Wave I-X, 2026-10-11) — the rule, written before any number

Written at 05:15 ET, before any number of this study was read. The question: the week after a player left early, is
his projection more accurate if the left-early game stops dragging his windows down? Everything a candidate reads is
computable for 2026 and knowable when each game ends (lf1.0's columns: snap share, the play-by-play's injury note, the
touches by half; no participation, nothing from a later week).

**The marks** (both from `int_player_game_on_field`, lf1.0): **A** = LE-A (the snap drop and an injury note naming him by
the play's ids; precision 0.955, recall 0.146) and **B** = LE-B (what IX-1 shipped for display: the snap drop and the
note or no touch after half-time; precision 0.437, recall 0.408).

**The candidates** (each defined twice, with mark A and with mark B; implemented as dbt vars in
`mart_player_recent_form` / `int_player_game_asof`, the only place the windows are built):

* **P1-A / P1-B — shares on the field**: every game's team targets and team carries in the share windows (last 3, last
  5, season to date) are weighted by his snap share (lf1.0's estimate: team targets × `offense_snap_pct` when his snaps
  are known and above 0, else the team's total); and in the per-game windows (points per game, snap share, the
  per-game stat rates, attempts, expected points) **a marked game's value is left out of the window's average** (the
  window still spans the same games; a window with only marked games is unknown).
* **P2-A / P2-B — skip**: a marked game is left out of every window (it is not a game of his windows at all; the next
  game's windows are built from the games before it).
* **P3-A / P3-B — scaled**: P1's shares, and a marked game's per-game numbers scaled to a full game by his usual snap
  share (× usual ÷ his snap share in that game, `usual_snap_pct` of lf1.0) instead of left out.

**The backtest** (the lightest valid way, said before running): the walk-forward of `projections.walk_forward` —
for each test season N in **2021 – 2025**, the position's component models fitted on 2016 … N−1 (the production
features of each position, v3.6's `FEATURES_BY_POSITION`, the production regressor settings) and the season N
predicted. **Only the component models are fitted**: the projected points are the priced component predictions, which
is exactly the backtest's `proj_points` (the quantile and conformal models shape the range only, not the point). Not
included: the project-only steps applied after the fit (the cold-start prior, the QB pass-TD regression, the horizon
and market blends) — the same for every candidate and the baseline. Scored in **Half PPR** (the reference scoring the
site opens on) against the played games' priced actuals (`out_*`).

**The affected rows** (per candidate, by its own mark): a player's next three games played after a marked game, in the
same season (the rows whose features the candidate can change through the mark). Counted per season and said.

**The ship rule** (the brief's, unchanged): the candidate with the lowest mean absolute error on its affected rows
ships if **(a)** that error is at least **3% lower** than today's (the baseline's error on the same rows) and lower in
at least **four of the five** seasons, and **(b)** on all rows, by position (QB, RB, WR, TE), the mean absolute error is
no more than **0.005 points worse** and the order (the mean over weeks of the weekly Spearman correlation, weeks with 8
players or more, as the backtest's `spearman`) no more than **0.002 lower**. Otherwise nothing ships and this section
says so in one paragraph.

**Run-to-run noise** (item 0): two fits at one state must give the same numbers. If they do (shown in § "Item 0"
below), the 3% is read as is. If they do not, the baseline is fitted twice and a candidate's gain on the affected rows
must exceed 3% **and** twice the baseline's run-to-run difference on the same rows.

**Cut order** (the clock): the candidates run in the order P2-A, P2-B, P1-A, P1-B, P3-A, P3-B; a candidate not run
is reported as not run, and the rule picks among those run (never a weaker rule).

**Item 0 — the projection says the same thing twice** (05:16 ET). Where the difference came from: the projection's
fit and blends are deterministic at one state (the regressors carry `random_state=0`, the frame is read in a fixed
order, the chain runs one thread); what moved was an **input**: `mart_player_season.avg_offense_snap_pct` was a float
`avg` over an unordered group, so every build summed the same snap shares in another order and the feature
`prev_snap_pct` changed in its last bit (≤ 4.4e-16) on about 30,000 rows; two values that were equal in one build were
two distinct values in the next, the histogram binner of the gradient-boosted trees cut its bins elsewhere, and the
fitted models — and every unfrozen week's projection — moved (up to 1.5 points). Fixed at the source: the average is
summed in exact `numeric` arithmetic (order-free), then cast back. Shown: two rebuilds of the feature mart give one
hash; two compute passes of `project` (the frame, the four positions' fits, the predictions, the pass-TD, horizon and
market blends; `scripts/analysis/ix6_determinism.py`) at one state: **0 cells differ** (the frame's 109,409 rows, the
lines' 50,985 rows). The study's noise clause therefore does not apply: the 3% is read as is.

**The result (05:43 ET): nothing ships.** Walk-forward 2021 – 2025, component models, Half PPR (`scripts/analysis/
ix6_study.py`; 28,808 played player-weeks). Today's error on all rows: QB 5.412, RB 4.244, WR 4.076, TE 3.012 points;
order (mean weekly Spearman) QB 0.588, RB 0.669, WR 0.614, TE 0.557. On each candidate's own affected rows (mark A:
180 rows — 30, 28, 27, 48, 47 by season; mark B: 1,347 — 256, 360, 253, 246, 232):

| Candidate | Affected rows | Its error | Today's error | Change | Seasons better | All rows: max error worse | max order lower |
|---|---:|---:|---:|---:|---:|---:|---:|
| P2-A skip | 180 | 5.021 | 4.721 | **+6.4% worse** | 0 of 5 | 0.004 | 0.004 |
| P2-B skip | 1,347 | 3.724 | 3.519 | +5.8% worse | 0 of 5 | 0.006 | 0.002 |
| P1-A on the field | 180 | 4.974 | 4.721 | +5.4% worse | 0 of 5 | 0.005 | 0.002 |
| P1-B on the field | 1,347 | 3.690 | 3.519 | +4.9% worse | 0 of 5 | 0.030 | 0.006 |
| P3-A scaled | 180 | 5.148 | 4.721 | +9.1% worse | 0 of 5 | 0.014 | 0.004 |
| P3-B scaled | 1,347 | 3.777 | 3.519 | +7.3% worse | 0 of 5 | 0.022 | 0.003 |

The rule picks P1-B (the lowest error on its affected rows) and it fails (a): it is 4.9% **worse** than today's, not 3%
better, in every season. Every candidate is worse on the games after a shortened game, in every season, with either
mark: the game he left early carries information the next weeks bear out, and today's windows, dragged down, are
closer to what happens next than windows that treat the game as whole. (Why is not measured here; the likely reasons
are a player who left hurt coming back limited, and a "no touch after half-time" game being a lost role.) The projection keeps its inputs; IX-1's
on-field share and left-early mark stay display (context), and the card says nothing it cannot back: no screen claims
the projection discounts a shortened game. The candidates stay in the code behind `var('lf_candidate')` (unset), for a
later study.

## Us against Sleeper on the weeks Sleeper still serves (hh1.0, IZ-1, Wave I-Z, 2026-10-11) — the rule, written before any number

Written at 18:10 ET on 2026-10-11, before any number of this section exists: the sandbox cannot reach Sleeper, so the
first numbers are the nightly's. Andrew's roadmap item 2: "a head-to-head against Sleeper's free projections, by
position and on start / sit calls, and fix or borrow where we lose". The clean record (§ "Projection record", pr1.0:
our kickoff board against Sleeper's last snapshot fetched before the first kickoff, from 2026 week 5) is unchanged;
**this is a second, separate grade and the two are never added into one number.**

**What Sleeper serves for a past week.** The endpoint the record already reads still answers for past weeks (the PO,
2026-10-11: 2023 week 5, 2024 week 5, 2025 weeks 1 / 9 / 18, 2026 weeks 2 / 4; about 3,300 objects a week, 350–450
of them with a projected line; `company` "rotowire"). Every object of a week carries one `updated_at` /
`last_modified`, minutes after the week's last game (2023: none): a batch written after the week. **So no history row
can be shown to be the number a Sleeper user saw before kickoff.** If anything that favours Sleeper (a line rewritten
after the week can only have learned). Every surface that shows this grade says so in plain words.

**The pull** (`league-lab ingest sleeper-history`; `ops.sleeper_history`, `ops.sleeper_history_weeks`): seasons 2023,
2024, 2025 weeks 1–18, and each week of the current season whose last game is over and that has no snapshot in
`raw.sleeper_projections` fetched before its first kickoff (2026: weeks 1–4). One request a week, at least a second
apart, through the ingest's client; the answer is archived whole (`data/raw/sleeper/projections_history/`, never the
snapshot folder the record replays) and its rows with a projected line are kept in `ops.sleeper_history`, marked
`served = 'after_week'` with the payload's `updated_at`. A week held (`status = 'ok'`) is never asked again; a failed,
empty or malformed answer is a `failed` row and the next night asks again. **The record's pre-kickoff rule never
reads a history row**: they are in another table, never in `raw.sleeper_projections` (a dbt test keeps it so).

**Ours.**

* **2023–2025: the live model run on seasons it never saw** (`ops.h2h_ours`, built by `league-lab h2h` once per
  `MODEL_VERSION`): for each season S, the production component models fitted on 2016 … S−1, every step the live
  board applies to next week's line (the QB passing-TD regression pt1.0; the cold-start and WR new-team scales on the
  line, fitted on the model's own out-of-sample rows of the three seasons before S; the horizon steps do not touch next
  week), the line priced in each house league's scoring. Labelled with its version (`ours_version`).
* **What `ops.calibration_oof` is** (found 2026-10-11): the out-of-sample *component* projection of the three newest
  completed seasons (fitted on the seasons before each, priced in the house scorings) — the rows the cold-start and
  new-team scales are fitted on, so **before** those steps and before the passing-TD regression. `ensure_oof` rebuilds
  it when its `model_version` differs from `MODEL_VERSION`; on this copy it says v3.0 because it was built at 08:21 ET
  on 2026-10-05, when the constant still said v3.0 (v3.1 and v3.2 never bumped it; v3.3 came at 12:37 ET that day), and
  this copy has not run the nightly's step since. On the nightly it is rebuilt to the live version, still without the
  three steps. **Fallback**: when `ops.h2h_ours` holds no rows of the live `MODEL_VERSION`, the grade reads
  `ops.calibration_oof` and every surface says "our model re-run on past seasons, before the live board's adjustments
  (version X)" (`ours_source = 'stored_walk_forward'`).
* **The current season**: the board frozen at the week's first kickoff (`ops.projections`, `frozen_source =
  'kickoff'`; refit weeks — 2026 weeks 1–3 — are left out and counted; a week whose board was priced `ev` is left out,
  so both sides are priced one way). `ours_source = 'kickoff_board'`.

**Sleeper's side**: the history line priced in each house league's current scoring with `price_line` (=
`scoring.compute_points`, the record's flat pricing: the macro `league_points`), the same scoring our side is priced
in. Sleeper's id → gsis id through `analytics.player_id_map` (never by name); an id that does not map is **unmatched**
and counted. A DEF is not priced (no K / DEF on our out-of-sample side either: **QB, RB, WR, TE only**).

**The population** (per house league × season × week × position): players with both numbers who played, with the
actual points in that league's scoring (the walk-forward rows' priced actual; the current season's
`mart_player_week_projections.points_actual`, played and rankable).

**By position** — per week, the record's three measures: **error** = mean |projection − actual|; **order** = Spearman
(average ranks; none under 8 players); **top-N hit rate** (N = 12 QB, 24 RB, 36 WR, 12 TE). **Pooled** = the mean over
weeks of the weekly value; the difference ours − Sleeper per week, its mean, and a **95% interval by resampling weeks**
(2,000 percentile-bootstrap draws of the weeks with replacement, seed 20261011). Pooled over all weeks and by season;
per house scoring.

**Start / sit** (a call a manager faces, fixed now). Per house league × week × position, among the population:
**startable** = in the top 24 QB / 48 RB / 60 WR / 24 TE by our projection **or** by Sleeper's (ranked within the
population). **A close call they disagree on** = two startable players of one position, within 3 points of each other
by our projection or by Sleeper's, ranked the other way round by the two (a tie in either is not a disagreement), and
the actual points differ (a tie in actual is a push: counted, left out). Measure: the share of those calls our side
got right (the player we ranked higher scored more); pooled = pair-weighted; interval by resampling weeks as above; 50%
is level. **All startable pairs** (agreements too, no 3-point limit): the share each side orders right (a tie in a
side's projection counts half for that side; pushes left out) and the difference ours − Sleeper with its interval.

**The verdict words** (per position and house scoring, pooled; and by season). For each measure: **ahead** when the
interval of ours − Sleeper lies entirely on our side of zero (error below, order / hit rate / share above; the close
calls: the share's interval entirely above 50%), **behind** when entirely on Sleeper's side, **level** otherwise. The
position's one word reads **error and order**: ahead when one is ahead and neither behind; behind when one is behind
and neither ahead; level otherwise (both level, or one each way — the table shows both). Start / sit has its own word
(the close calls). The headline is League of Scrubs' scoring (Half PPR, the scoring the site opens on); the dynasty's
words are shown beside it.

**The blend, measured, never shipped (bl1.0).** Per house scoring and position: ours × (1 − w) + Sleeper × w, w from
{0, 0.05, …, 1} minimising the error on the earlier seasons only (2023 → tested on 2024; 2023–2024 → tested on 2025),
against ours alone and Sleeper's alone on the test season: error, order, the all-startable-pairs share. **The blend
"gains" at a position** when, in League of Scrubs' scoring, on **both** test seasons its error is at least **1% below
ours alone** and its order is **no more than 0.002 below** ours alone; otherwise "no gain". Nothing changes in the
projection either way: putting a third party's number into ours is Andrew's decision and a terms question
(`docs/SLEEPER_TERMS.md`).

**Where it shows**: `ops.sleeper_h2h` (the grade, rebuilt each night from the tables above), the nightly's summary (one
table: the pull's counts, the match counts, player-weeks graded by position and season, and per position error /
order / close calls with ours, Sleeper's, the difference, its interval and the word), `/api/record` `history`, and
About's one sentence built from the table (nothing while it has no rows; "not available right now" when it cannot be
read), with the caveat beside it: "Sleeper's numbers for past weeks are the ones its site serves now, written after the
games, so this favours Sleeper; the record above, from week 5 of 2026, compares numbers saved before kickoff."

**What it is not**: not the record (never mixed with it); not proof of what Sleeper showed before kickoff; not every
player Sleeper lists (players with both numbers who played); not a lineup decision in a real league (the start / sit
pairs are NFL-wide at a position, not two players on one roster).

### Borrowing Sleeper's number: what Andrew decides (bl1.0's paragraph; written 18:23 ET, after the rule's commit `c2b4b20` and before any number — it decides nothing)

**What the nightly will show him**: per position, bl1.0's word ("gains" / "no gain") with w and, on 2024 and 2025,
the error and order of ours alone, Sleeper's alone and the blend, and the share of startable pairs each orders right
(the run's summary; `/api/record` `history.blend`). **The gain, if any, is an upper bound**: Sleeper's past lines were
written after the games, so a blend fitted on them leans on Sleeper more than a blend fed the line Sleeper shows before
kickoff would. The honest test of a blend is the clean record (from 2026 week 5, a few weeks a season at a time).

**The terms question**: the line is RotoWire's (`company` "rotowire" on every object), served by Sleeper on an endpoint
outside its documented API (`docs/SLEEPER_TERMS.md` § "Sleeper's projections"). Comparing against it is reading a
number every Sleeper user sees for free; **putting it into ours** makes League Lab's projection partly a licensed third
party's — a question for Sleeper (and RotoWire) before any paid tier, and arguably before the beta shows a blended number
as "our projection". Nothing in this package changes a projection.

**The way back, if he says yes**: one switch (off by default), one place in `project` (after the cold-start and
new-team scales, before anything is priced: the line × (1 − w) + Sleeper's last pre-kickoff line × w, per position,
w and its rule version stored with the board); a player Sleeper has no line for keeps ours; a night Sleeper does not
answer is ours alone. Turning the switch off gives the model's own line the next night; the weeks already frozen keep
what they published (B5). Not built.

## Stretches of weeks and a stat week by week (JA-1, Wave J-A, 2026-10-12) — the Stats table's week slider

* **A stretch** is a set of calendar weeks of the season (`window=weeks&weeks=3-4`; Season, Last 3 / 5 weeks and This
  week are stretches too; his last 3 / 5 games played are not, and cannot be compared). Its numbers are aggregate()
  over the game rows he played in those weeks: a count is summed, **a rate or share is the stretch's summed numerator
  over its summed denominator for the same games, never an average of weekly rates** (rule 4: a receiver with 1 of 2
  team targets in week 1 and 9 of 30 in week 2 has 10 / 32 = 31.3%, not the 40% the weekly shares average to;
  `api/tests/test_ja1.py`). Per game = the stretch's total ÷ his games in it. A week he did not play adds nothing and
  is not a zero; a player with no game in a stretch has no numbers there (dashes).
* **Against another stretch** (`vs=1-2`): the same arithmetic over B's own games; the change = A − B (a share in points
  of share). Not compared: the role-change columns (already a change between his games) and the rest-of-season value
  (a forecast). A change is greyed when either side has one game or falls under the screen's small-sample sizes.
* **By week** (`by=<column>`): each week's value is aggregate() over his one game that week; a week without a number
  says why — his team's bye, he did not play, or no number for that game (e.g. a share with no team targets). The trend
  mark is the sign of a least-squares line through his weeks with a number (two or more). Context, not a forecast.

## Where we lose to Sleeper (gp1.0, JB-1, Wave J-B, 2026-10-14) — the rule, written before any number

Written at 11:10 ET on 2026-10-14 (commit `ef37fe4`), before any number of this section was computed. The question (Andrew's roadmap
item 2, "fix or borrow where we lose"): hh1.0 says we are behind Sleeper at RB, WR and TE on the history; **where** is
the gap, and what is the first fix? Nothing here puts Sleeper's number into ours (bl1.0 stays measured, not shipped).

**The population** (hh1.0's, League of Scrubs' scoring — the reference Half PPR the site opens on): QB / RB / WR / TE
player-weeks with both numbers and an actual — Sleeper's history line (`ops.sleeper_history`, priced flat) matched to
ours by id (`analytics.player_id_map`), the player played (and, for the current season, was rankable). Ours = v3.6 on
every row: `ops.h2h_ours` (the live model walk-forward, 2023–2025) and the board frozen at kickoff (2026: week 4 only —
weeks 1–3 are refit boards, never graded; week 5's actuals are not on this database). 2023–2025 is the study; 2026 week
4 is shown as its own season row and is left out of anything a candidate is judged on (it cannot be refitted).

**The gap.** Per player-week, **excess = |ours − actual| − |Sleeper − actual|** (points; > 0 = we missed by more). A
slice's **gap** = its mean excess; its **share** = its summed excess ÷ the population's summed excess (a family of slices
that partitions the population has shares summing to one; a slice can hold more than 100% when others are negative).
Beside each: n (player-weeks), the share of rows, the mean signed error ours (ours − actual) and Sleeper's (the
**sign**: do we over- or under-project the slice), and the close calls (hh1.0's definition) whose player **we rank
higher** is in the slice, with our share right. **Intervals**: 95%, percentile bootstrap over weeks (season × week drawn
with replacement, 2,000 draws, seed 20261014; the gap and every share of a family recomputed on the same draws).

**The slices** (each family a partition; "unknown" is its own slice, never folded into another):

* **position × tier**: our rank at the position among the population's rows of that league-week (our projection,
  highest first, ties by id): top-12, 13–24, 25–36, 37+. Sixteen cells.
* **first game back**: he played; his previous feature row of the season (his team's previous game week) says he did
  not play — back / not.
* **role**: a role alert (`ops.player_role_alerts`, ra1.2) for him raised in weeks W−3 … W−1 of the season (known
  before W) — role up / role down / both or other / none; separately, **his team's starting quarterback changed**
  (`pn_qb_changed`) — yes / no.
* **experience**: rookie (season = `dim_player.rookie_season`), second year, veteran, unknown.
* **history**: played regular-season games before the week (`fct_player_game`): 0–2 (a cold start, `COLD_N` 3), 3–7,
  8+ (a career begun before 2016 counts as 8+).
* **season stage**: weeks 1–4 / 5–18.
* **venue**: home / away (`is_home`).
* **game total**: the betting total (`total_line`) in thirds — tertiles of the population's held totals — and "not
  held".
* **season**: 2023, 2024, 2025, 2026 (week 4).
* **by component** (2023–2025; needs our stat line, so the walk-forward is re-run with the line kept — the same code
  and inputs as `ops.h2h_ours`, its priced points checked against the stored rows): per component c of passing yards,
  passing TDs, interceptions, rushing yards, rushing TDs, receptions, receiving yards, receiving TDs and fumbles lost,
  excess_c = |w_c| × (|ours_c − actual_c| − |Sleeper_c − actual_c|), w_c League of Scrubs' points per unit; a
  component's share = its summed excess ÷ the components' summed excess (the components do not add up to the points
  gap — a line's errors offset — so this says which part of the line carries the miss, not how many points).

**"Holds most of the gap"**: the two **position × tier cells** with the largest share (a partition, so the shares are
comparable), each named with n, gap, share and interval, and described by the other families inside the cell (its
component, sign, first game back, role, experience, history). The other families are reported whole beside them (the
six largest by share in the run's summary).

**The first fix (the rule a candidate ships by, fixed now; the candidates are written in a later commit after the
diagnosis and before any candidate number).** At most three candidates, each behind a switch unset by default; each
re-run walk-forward on 2023–2025 (`h2h.build_ours`: fitted only on the seasons before; one run at a time) against the
**baseline = the same run with every switch unset, on the same database state**. On the population (2023–2025, League
of Scrubs' scoring), a candidate **ships** (as `fx1.0`) when, at its target position, **(a)** its error (mean |ours −
actual|) is lower than the baseline's in **each** of 2023, 2024 and 2025, and its order (the mean weekly Spearman) is no
more than 0.002 lower in any of them; and **(b)** at each of the other three positions, pooled over the three seasons,
its error is no more than 0.005 worse and its order no more than 0.002 lower (lf2.0's standard). Several passing: the
lowest pooled error at its target position ships. None passing: nothing ships, each stays behind its switch with its
numbers. If one ships, `MODEL_VERSION` is bumped and `ops.h2h_ours` is rebuilt once by the nightly. Reported for every
candidate: the error and order by season and position, and the gap to Sleeper (hh1.0's pooled error difference) at
its target position before and after.

**Where it shows**: the run's summary (`league-lab h2h --md`) gains the six largest slices under the head-to-head;
`/api/record` `history` gains `gap` (the same rows).

### The diagnosis (`scripts/analysis/jb1_gap.py diagnose`, 11:19 ET, after `ef37fe4`)

**Population**: 15,983 player-weeks (2023 5,206 · 2024 5,188 · 2025 5,296 · 2026 week 4 293; League of Scrubs). Ours
misses by **+0.148 points a player-week more than Sleeper** (summed excess +2,361). The walk-forward re-run with the stat
line kept reproduces the stored `ops.h2h_ours` to the cent on all 15,690 rows of 2023–2025 (same code, same inputs).
By season the gap is 0.166 / 0.232 / 0.055 (2023 / 2024 / 2025): it narrows in 2025. (This database has no week-5
actuals: the clean record's week is not in the study.)

**The two cells that hold most of the gap** (position × our rank at the position that week):

| cell | player-weeks | rows | gap a player-week [95%] | share of the gap [95%] | error ours / Sleeper | bias ours / Sleeper | close calls (ours right) |
|---|---:|---:|---|---|---|---|---|
| **WR ranked 37+** | 4,814 | 30% | 0.192 [0.149, 0.228] | **39%** [31%, 48%] | 3.35 / 3.16 | **+0.21** / −0.16 | 8,334 (45%) |
| **RB ranked 37+** | 2,142 | 13% | 0.335 [0.251, 0.424] | **30%** [23%, 39%] | 3.21 / 2.87 | **+0.25** / −0.29 | 3,212 (42%) |
| TE 37+ | 1,381 | 9% | 0.121 [0.051, 0.193] | 7% [3%, 11%] | 1.98 / 1.86 | −0.03 / −0.59 | 6 |
| RB 25–36 | 660 | 4% | 0.244 [0.086, 0.404] | 7% [2%, 11%] | 4.96 / 4.71 | +0.07 / +0.07 | 2,981 (38%) |
| RB 13–24 | 660 | 4% | 0.161 [0.035, 0.292] | 5% [1%, 8%] | 5.53 / 5.36 | −0.94 / −0.48 | 2,716 (45%) |
| QB 25–36 | 385 | 2% | 0.269 [−0.137, 0.717] | 4% [−2%, 11%] | 5.85 / 5.58 | −1.00 / +0.58 | 55 |

The top twelve at every position are level with Sleeper (each cell's interval holds 0: QB −0.057, RB +0.020, WR +0.028,
TE +0.036); WR 13–24 +0.013. **The gap is the fringe: players we rank 37th or lower** (69% of it in two cells, 43% of the
rows) — and there we over-project while Sleeper under-projects.

**Inside them**: in WR 37+, the **first game back after a missed game** (15% of its rows) holds 35% [26%, 44%] of the
cell's gap (gap 0.436; bias ours +0.74, Sleeper −0.31), a **role-down** alert (7% of rows) 17% (0.451); the parts of the
line: **receiving yards 59%**, receptions 11%, receiving TDs 10%, fumbles 11% (Sleeper lists no fumble key for most
fringe players: priced 0). In RB 37+: the line's **rushing yards 41%**, rushing TDs 25%, receiving yards 24%; weeks
5–18 hold 80% (bias +0.35 there).

**The other families** (whole population): **first game back** 1,895 rows (12%) hold **35%** [27%, 44%] (gap 0.431; bias
ours +0.60, Sleeper −0.34; close calls 37% ours right of 2,474) — by position RB 0.682 (433 rows, 12.5% of the whole gap,
bias +0.88 / −0.55), WR 0.400 (807, 13.7%, +0.76 / −0.19), TE 0.265 (552, 6.2%), QB 0.507 (103, 2.2%). Role down 5% of
rows / 11% (gap 0.323); role up 10% / 12%. A cold start (0–2 games) 4% / 10% (gap 0.335). Rookies 15% / 16%, second year
15% / 18% (no concentration). QB changed 18% / 21%. Weeks 1–4 24% / 23%; home 54% / away 46%; the betting total's thirds
35 / 33 / 31% — no concentration. By component (2023–2025, all positions): receiving yards 56%, rushing yards 27%,
receptions 15%, passing yards 10%, rushing TDs 7%; receiving TDs −11% and passing TDs −5% (we are closer on touchdowns).

**A caveat that matters here**: Sleeper's past lines were rewritten after the games. A player who came back limited, or
lost his role during the week, is exactly where a line written afterwards can know more than one written before
kickoff — part of the first-game-back and role-down gap may be that, not our model. The fix below is judged on our own
error against what happened, not against Sleeper.

**Earlier evidence**: a monotone level on the fringe (fr1.0, v3.1, Wave I-G) was dropped at every position — the
fringe's miss changes sign by era, and a level fitted on the seasons before could not follow it (WR −0.021 in 3 of 5
seasons). So the first candidates are aimed at the part a level cannot reach: the player who missed his team's previous
game.

### The candidates (written 11:23 ET, after the diagnosis and before any candidate number; the switch `LEAGUE_LAB_GP_FIX`, unset by default)

Each is judged by gp1.0's ship rule **with RB and with WR as the target** (the two cells; it ships if it passes for
either: (a) at that position, (b) at the other three). "Back" = he did not play his team's previous game of the
season (his previous feature row says not played) while that team game has been played (some player of his team
played it); unknown for his first row of the season and for a week whose previous team game is still to come.

* **C1 `back_feature`** — a feature: `f_missed_prev` (1 back / 0 not / unknown) added to RB, WR and TE's inputs. The
  model learns what a return means from the seasons before; the order can change.
* **C2 `back_scale`** — a correction: a back player's whole stat line (RB / WR / TE) times k_pos, k_pos ∈ {0.50, 0.51,
  …, 1.20} the factor with the lowest mean |k × projected − actual| (League of Scrubs' points) over the back rows of the
  three seasons before (the model's own out-of-sample rows; under 100 rows: 1).
* **C3 `fringe_scale`** — a correction: a line projected (League of Scrubs) below the knot — the median over the
  fitting weeks of the 36th-highest projection at the position (RB / WR / TE) — times k_pos chosen the same way on the
  rows below the knot in the three seasons before. (fr1.0 fitted a mean level; this fits the error the rule grades.)

### The candidates' numbers (11:33–12:03 ET, after `28afbd3`), and what ships: fx1.0 = C1

Walk-forward 2023–2025 (`h2h.build_ours`, `scripts/analysis/jb1_gap.py run` / `compare`), each run 9–10 minutes, one at a
time; the baseline is the same run with the switch unset — it reproduces the stored `ops.h2h_ours` to the cent.
Population: 15,690 player-weeks (League of Scrubs, 2023–2025). Error = mean |projection − actual|; order = the mean
weekly Spearman; the gap = our error − Sleeper's.

| | RB error 2023 / 2024 / 2025 (pooled) | RB order (worst season change) | WR error 2023 / 2024 / 2025 (pooled) | WR order (worst) | TE error pooled (order) | gap to Sleeper RB / WR / TE | rule at RB / at WR |
|---|---|---|---|---|---|---|---|
| baseline (v3.6) | 4.324 / 4.420 / 4.488 (4.411) | 0.652 | 4.107 / 4.186 / 3.964 (4.086) | 0.604 | 3.072 (0.557) | +0.252 / +0.151 / +0.077 | — |
| **C1 `back_feature`** | **4.304 / 4.409 / 4.484 (4.400)** | 0.653 (−0.0004) | 4.088 / **4.188** / 3.949 (4.075) | 0.606 (−0.0005) | 3.066 (0.557) | +0.241 / +0.140 / +0.071 | **passes** / fails (2024 +0.002) |
| C2 `back_scale` | 4.248 / 4.383 / 4.444 (4.359) | 0.651 (**−0.008**) | 4.057 / 4.155 / 3.901 (4.038) | 0.597 (**−0.015**) | 3.037 (0.552) | +0.200 / +0.103 / +0.042 | fails (order) / fails (order) |
| C3 `fringe_scale` | 4.163 / 4.238 / 4.355 (4.253) | 0.652 (+0.0002) | 3.912 / 4.076 / 3.796 (3.928) | 0.604 (0) | 3.013 (0.557) | +0.094 / −0.007 / +0.018 | passes / passes |

QB is untouched by all three (5.879, 0.386). C2's factors: RB 0.66 / 0.57 / 0.54, WR 0.50 (the bound) every season, TE
0.52–0.54; C3's knots RB 7.4–7.8, WR 8.6–8.7, TE 3.3–3.5 points and factors RB 0.57–0.62, WR 0.63–0.67, TE 0.55–0.57.
The gap a player-week (gp1.0's excess, 2023–2025): baseline 0.150 → C1 0.142, C2 0.109, C3 0.030; on the first game back
0.434 → 0.314 / 0.086 / 0.108; WR 37+ 0.193 → 0.176 / 0.119 / −0.032; RB 37+ 0.347 → 0.347 / 0.253 / 0.057.

**What the rule did not grade** (computed after the candidates' numbers, the same rows): the **mean bias** (projection −
actual) at RB / WR / TE is −0.10 / +0.07 / −0.25 for the baseline, the same for C1 (−0.10 / +0.09 / −0.25), −0.30 / −0.18 /
−0.46 for C2 and **−1.07 / −1.09 / −0.69 for C3** (players we rank 37+: +0.18 → −1.30; Sleeper's −0.26). The **order
across RB / WR / TE** (one weekly ranking of the three, the FLEX call): 0.6215 baseline, 0.6229 C1, 0.6179 C2, **0.6167
C3**; of 228,513 cross-position pairs projected 4–14 points within 3 of each other, C3 flips 18.8% and gets 57.4% right
against the baseline's 57.9%.

**What ships, and the one departure from the rule as written.** By gp1.0's tie-break ("several passing: the lowest
pooled error ships"), C3 would ship. **It does not.** Absolute error is the loss a median minimises: C3 wins it by
scaling every fringe line by about 0.6, which turns those projections from expected points into something near a
median — about a point low on average at RB and WR. Our projections are *summed* as expected points (a lineup's total,
the week's odds, the season outlook, a trade's value), and the FLEX order across positions gets worse. That harm is
outside what the rule measured, so the tie-break is overridden here and said to be — not presented as the rule's
result. **C1 passes the same rule (target RB: lower error in each season, order within 0.002; WR, TE no worse) without
that harm (bias unchanged; the FLEX order a little better) and ships as fx1.0** (`MODEL_VERSION` v3.8 — "v3.7" is IT-5's
unshipped study's name, so the number is skipped). It is small: it closes about 4% of the RB gap and 7% of the WR gap,
and 28% of the first-game-back gap. C2 and C3 stay behind the switch with these numbers (`LEAGUE_LAB_GP_FIX=back_scale`
/ `fringe_scale`); `LEAGUE_LAB_GP_FIX=off` is v3.6's projection to the bit. **The fringe is still where we lose**: the
next candidate is a mean-unbiased way to say "this player may not see the field" (a probability of playing, not a
shrunk line) — and the record from week 5 is the test that does not favour Sleeper.

**The switch unset = today's projection, to the bit** (before C1 shipped): two `project` runs on this database — one at
the code before the candidates, one with the candidates' code and the switch unset — gave the same hashes on all seven
tables (`ops.projections` 19,364 rows `89937d40…`, `projection_lines` 9,234 `08e5cae5…`, `projection_ranges` 46,170
`7144af5a…`, `kd_lines` 1,088 `58fe5f8a…`; the three live overlays empty).

## Running back matchups to watch (rbw-1, RB-W, 2026-12-20; `mart_rb_team_game`, `mart_rb_player_game`, `api/league_lab_api/rb_matchups.py`) — research only

The contract and the story rules are `docs/RB_MATCHUPS.md`. Nothing here is a projection input: the board's RB stories
read the projection's carries, targets and points and never write one (`api/tests/test_rbw.py`).

* **Window.** The last six completed regular-season team games **before the target week**, byes skipped, counted
  separately for the offense and the defense; the league baseline sums every team's own window. Counts are summed
  before division; a zero denominator is NULL ("Unavailable"), never 0.
* **Eligible carry**: a rush attempt that is not a scramble, kneel, nullified play or two-point try, by a player whose
  `fct_player_game.position` is RB that game. **Eligible dropback**: `is_dropback`, not a spike / nullified play /
  two-point try (sacks and scrambles count). **Success** = EPA > 0. **Stuffed** = gained ≤ 0.
* **Points split** (`rb_points_split`): every opponent RB game priced by `scoring.compute_points` in the league's own
  scoring — rushing = rushing stats + rushing yardage bonuses; receiving = receiving stats + the RB catch premium +
  receiving bonuses; the rest (fumbles, return TDs) apart. Averaged per defense-game (a game no back scored in counts
  as zero). Ranked (1 = gives up the most) among defenses with ≥ 4 games. Long-TD bonus keys (`rush_td_40p` …) are not
  in the mart: an RB long-TD bonus lands in neither part (a small under-count, said here).
* **Script** (`rb_script_run_rate`): Q3–Q4, no overtime, by the offense's **pre-snap** margin (≤ −9 / −8..+8 / ≥ +9);
  team RB rushes ÷ (RB rushes + dropbacks); his carries ÷ team RB carries and his targets ÷ team dropbacks in the games
  he played for this team. Words need ≥ 30 plays and 2 games in the state, else counts only. The toggle never moves a
  projection.
* **The line**: nflverse `spread_line` (> 0 = home favored, as `int_player_week_universe`); team margin = spread if
  home else −spread; implied = (total + margin) / 2 (test: the two sides sum to the total). Lean: favored by 4+,
  within 4, underdog by 4+.
* **Run table** (`rb_rush_success`, `rb_rush_stuff_rate`): raw, with samples; **no run grade** (the base brief's
  Room to run / Tough on the ground / Mixed is not built). Trend: last three team games vs the three before, ≥ 30
  carries per block. **Yards before contact** (`rb_yards_before_contact`): no source — always Unavailable.
* **Boxes and blitzes** (`rb_stacked_box_rate`, `rb_box_split`, `rb_pass_blitz_rate`; FTN Data via nflverse, CC
  BY-SA 4.0): a box count is valid 1–11, a blitzer count 0–11 (explicit 0 = known no blitz); an uncharted play is in no
  numerator and no "known" denominator. Rates need ≥ 80 % charted; his 8+ vs ≤ 7 efficiency needs ≥ 20 carries and 3
  games in each; the blitz rate ≥ 75 known dropbacks. Kept apart from NGS `stacked_box_rate`.

## In the Trenches (tr1.0, TR-1, 2026-12-27; `mart_trench_*`, `src/league_lab/trenches.py`, `api/league_lab_api/trenches.py`) — research only

The contract, the status order and the gaps are `docs/TRENCHES.md`. No projection, start / sit call or rank reads it
(`tests/test_trenches.py` checks the imports and the tables written).

* **Window.** Completed regular-season games of earlier weeks, this season only, byes skipped: four for the line, the front
  and the backs, six for the run table. Everything is as of the target game's kickoff.
* **Share of a front unavailable** (`trench_group_unavailable_share`): the defensive snaps of the group's players confirmed
  unavailable ÷ all of the group's snaps. Doubtful, questionable and unresolved are separate counts over the same
  denominator; the five counts are disjoint and sum to it. No snaps: null. Under 90 % of the front classified: suppressed.
* **Same five** (`trench_same_five_games`): snap leaders, compared as a set. Spots are counted apart.
* **Runs** (`trench_rush_success`, `trench_rush_stopped`): designed runs by any ball carrier. `rb_rush_success` counts running
  backs only, so the two differ on purpose.
* **Carry share** (`trench_carry_share`): over every team game of the window, missed games included.

## The backfield split (bs1.0, 2026-12-26; `src/league_lab/backfield.py`, `api/league_lab_api/backfield.py`) — a description, never an input

`GET /api/player/{gsis}/backfield?season=&mode=&week=&back=`: a running back's share of his team's work over two stated
sets of regular-season games. It changes nothing in `roles.role_change`, the usage tiles, or a projection.

* **A share is a summed count over a summed count for the same games**, never a mean of weekly percentages; both counts,
  the weeks and the games travel with it. A change is the difference of the unrounded shares, in percentage points
  ("pp"), so it can differ by 0.1 from the two printed shares.
* **Six denominators, kept apart**: `rush_share` ÷ team rushes, `target_share` ÷ credited targets,
  `target_attempt_share` ÷ team pass attempts, `rz_rush_share` ÷ team red-zone rushes (all `fct_team_game`);
  `rb_rush_share` ÷ the RB and FB rows' rushes (the Stats table's `team_rb_carries`: no team table has it); `snap_share`
  ÷ the team's offensive snaps = round(the snap leader's snaps ÷ his snap share) (`int_pn_team_game`'s rule). His snaps
  are left out of a game where they disagree with his published share by more than 2 points.
* **Ranges** (`mode`): `team_weeks` (default) = the last three completed team games against the three before; a bye is not
  a game; a game counts once it is final and `fct_team_game` has it. `appearances` = his last three games played for this
  team against the three before, with the team games skipped in between named. `return` = the team games a back missed
  against the games from his return on (up to his next such absence). `split` = the season before a week against from it
  on. A short range stays short and says so.
* **Two bases.** His own table counts the games he played (the Player Stats rule: the same weeks there give the same
  carry and target shares; the snap share there is a mean of weekly shares, here summed snaps, so it can differ by a point). The
  backs' table counts every team game of the range for every back, missed ones too, so teammates share one denominator.
* **What a team game says about a player**: `played` (`zero` = played, no rush and no target: a real zero); `dnp` (a game
  row with 0 offensive snaps); without a game row, his weekly roster status: `inactive` (INA), `reserve` (RES, PUP, NON,
  SUS), `off_roster` (another status), `not_on_team` / `other_team`; `unavailable` = on the active roster with no game row,
  a row with neither snaps nor a count, or no roster for the week. **What cannot be told apart**: an active player with no
  game row may have sat all game or played without a statistic (the snap file reaches the app only through
  `fct_player_game`), so it is unknown, never "did not play". A reserve list's reason is not in the feed we read: none is given.
* **Unknown is not zero.** A count not on record leaves its game out of both sides of his share (`unknown_weeks`). In the
  backs' table an unknown participation leaves the count unknown, except that when the player rows account for every team
  rush (or target) of the game, his is 0. A played game with 0 rushes has 0 red-zone rushes (the play-by-play has no row).
* **Return to play**: a back's first game with an offensive snap, rush or target after at least two team games listed
  inactive or reserve, on the team throughout. It names a date. It never names a reason for the absence, nor for a change in shares.
* **Small sample**: fewer than 3 games, or a denominator under 20, on either side.
* **Checked** against the live Stats table's sums on 2026-12-26 (`tests/test_backfield.py`, Denver 2026).

## The game picture (gx1.0, plan UH-1, 2026-12-27; `league_lab.game_picture`, `ops.gx_team_week`, `ops.gx_player_week`, feature groups `gx_*`)

Andrew: "an O-line could be banged up, but the defense's cornerback could be injured ... their O-line might be banged
up, but their defense might be really good. And so the whole nature of the game could be changed", and "football is
very short term": a good player one year might not be good the next. D5 (`oline`) and E4 (`oline_quality`) tested the
player's own line alone, with career starts, draft capital and last season's snaps as the quality, and dropped it.
This is the rest of the game, with no input older than the current season's games except recent form in the first
weeks. No projection reads the tables; UH-2 shows the defense's absences (§ "The defense's absences"). The findings in plain words: `docs/GAME_PICTURE.md`.

**Who is a starter.** Per team and week W, from the team's newest four played games of the season before W
(`STARTER_GAMES`; no window before a team's first game, so every health input is NULL in week 1): the five offensive
linemen (snap-file codes T / G / C / OL / OT / OG) with the most offensive snaps, and the eleven defenders (DE / DT /
NT = line, LB, CB, FS / SS / DB = safeties) with the most defensive snaps. A player who has been out for a month is no
longer a starter: his absence is already in the team's recent form.

**Who is missing** (`game_picture.unavailable`; D5's rule, extended to defenders and to roster moves). For week W: Out or
Doubtful on the week's injury report, or on a reserve list with this team (RES, PUP, SUS, EXE, NON) = out; otherwise
not on this team's weekly roster as ACT / INA (traded, released, practice squad) = gone. Both count as missing. ACT vs
INA is never read (INA is the game-day inactive list). Questionable counts as available. A team whose report for the
week is not out has NULL health inputs (unknown, not "nobody hurt"). The line count agrees with D5's
`pn_ol_starters_out` on 5,322 of 5,402 team-weeks (98.5%); the 80 differences are trades and practice-squad moves,
which D5's count does not read (hand check: IND 2026 week 8, Quenton Nelson traded to SEA).

**The line by slot.** Left tackle, left guard, center, right guard, right tackle from the newest depth chart of a week
before W (2016-2024: nflverse's weekly chart, `raw.nfl_depth_charts_legacy`; 2025 on: the newest dated snapshot at
least a day before kickoff). Where no chart names him, only tackle / guard / center is known (the snap file's code)
and the left / right counts leave him out (`ol_slot_known` says how many of the five have a slot).

| input (`ops.gx_team_week`) | definition |
|---|---|
| `ol_out`, `ol_t_out` / `ol_g_out` / `ol_c_out` | line starters missing; by kind |
| `ol_lt_out`, `ol_rt_out`, `ol_left_out`, `ol_right_out` | by slot; left = LT or LG, right = RT or RG |
| `ol_new_out` | missing starters who played the team's last game (the new absence, as against one a few weeks old) |
| `ol_share_out` | the missing starters' share of the window's offensive snaps, summed (0-5) |
| `ol_lineups` | how many different top-five-by-snaps sets the window's games had (1 = the same five every game) |
| `d_out`, `d_dl_out` / `d_lb_out` / `d_cb_out` / `d_s_out` | defensive starters missing; by unit |
| `d_new_out`, `d_share_out` | as for the line; the share is of the eleven starters' snaps (0-1) |
| `d_cb1_out` | the corner with the most snaps over the window is missing |
| `d_top_rusher_out` | the defender with the most pressures over the newest eight games (`ROLE_GAMES`; at least 4 pressures) is missing; PFR, 2018 on |
| `d_press_share_out`, `d_cov_share_out`, `d_tackle_share_out` | the share of the defense's pressures / targets as the nearest defender / tackles over the newest eight games that belongs to missing players (any of them, starter or not); PFR, 2018 on |
| `o_qb_changed`, `o_qb_inexp` | this week's projected starter is not the one who started most of the last four games; he has fewer than 8 career starts |
| `o_target_share_out`, `o_carry_share_out` | D5's window (`int_pn_window_player`): the target / carry share of the missing skill players |

**Recent form** (`rolling_form`): the newest five played games before W (`FORM_GAMES`; reaches into last season in
weeks 1-5), sums divided once, never an average of rates. `f_o_*` is the offense, `f_d_*` what the defense allowed:
`pressure_rate` (PFR times pressured / dropbacks, 2018 on), `sack_rate`, `rb_success` (RB carries with EPA > 0),
`rb_stuff` (gained 0 or less), `rb_ypc`, `ybc` (PFR yards before contact per carry, 2018 on), `pass_epa` (per
dropback), `rush_epa`, `explosive_pass` (dropbacks gaining 20+), `ppg`. **Script lean** (`script_lean`): the offense's
RB run rate in the second half when ahead by 9+ and when behind by 9+ (`mart_rb_team_game`'s buckets) over the newest
sixteen games; NULL under 30 plays in a state.

**The player's row** (`ops.gx_player_week`, one per `int_player_week_universe` row): his team's line (`gx_ol_*`), the
defense he faces (`gx_opp_d_*`), the other half of the game (`gx_own_d_*`, `gx_opp_ol_out`, `gx_opp_o_*`), form
(`gx_f_o_*` his offense, `gx_f_opp_d_*` the defense he faces, `gx_f_own_d_*`, `gx_f_opp_o_*`), and:

| input | definition |
|---|---|
| `gx_mx_pressure`, `gx_mx_sack`, `gx_mx_rb_success`, `gx_mx_rb_stuff` | the average of his offense's rate and the rate the defense he faces allows |
| `gx_mx_net_health` | the defense's missing starter-snap share minus his line's (as a share of five): above 0 = the defense is the more depleted |
| `gx_mx_ol_out_x_pressure`, `gx_mx_ol_out_x_dl_out` | his line's missing starters x the defense's pressure rate / its missing linemen |
| `gx_mx_both_hobbled` | his line and the defense he faces are both missing a starter |
| `gx_mx_pass_d_holes` | corners + safeties missing |
| `gx_sc_team_spread`, `gx_sc_win_prob` | the closing spread from his team's side (positive = favored); Phi(spread / 13.5) |
| `gx_sc_run_rate_lead` / `_trail`, `gx_sc_run_lean`, `gx_sc_exp_run_rate` | his offense's run rate ahead / behind, the difference, and win probability x ahead + (1 - win probability) x behind |

**As of.** History is played games with week < W (`gx_asof_week` < week on every row; the harness's no-peek check
passes every group, 0 refusals). Availability is week W's report and roster. The harness warns of the same serve gap
as D5: the report of a week not yet played is not out, so the health inputs of the next week are NULL until Friday.

**Verdicts** (harness fx1.0, test seasons 2021-2025, both leagues, against production v3.8; `OMP_NUM_THREADS=2`; keep =
mean ΔSpearman ≥ +0.005 or ΔMAE ≤ −0.05 and better in at least 4 of 5 seasons; (n) = seasons better of 5). Baseline:
Spearman QB 0.5754 / RB 0.6714 / WR 0.6237 / TE 0.5656; MAE 6.540 / 4.483 / 4.441 / 3.277.

| group (inputs) | QB ΔSpearman / ΔMAE | RB | WR | TE | verdict | s |
|---|---|---|---|---|---|---|
| `gx_all` (65) | **+0.0124 (4) / −0.071 (5)** keep | −0.0008 (2) / +0.007 | −0.0007 (2) / +0.009 | −0.0048 (1) / +0.023 | keep (QB) | 713 |
| `gx_health` (30) | **+0.0093 (4)** / −0.046 (4) keep | +0.0005 (2) / +0.008 | +0.0002 (3) / +0.010 | −0.0000 (2) / −0.011 (4) | keep (QB) | 639 |
| `gx_opp_defense` (12) | **+0.0055 (4)** / −0.036 (3) keep | +0.0005 (3) / +0.009 | +0.0006 (3) / +0.001 | +0.0001 (2) / −0.007 (5) | keep (QB) | 575 |
| `gx_own_line` (10) | +0.0036 (3) / −0.001 (2) | −0.0002 (2) / +0.001 | +0.0004 (3) / +0.002 | −0.0004 (3) / −0.003 (5) | drop | 535 |
| `gx_trench_form` (25) | +0.0054 (3) / −0.027 (4) | −0.0008 (2) / +0.002 | −0.0005 (2) / +0.008 | −0.0027 (0) / +0.025 | drop | 613 |
| `gx_script` (10) | −0.0011 (3) / +0.013 (2) | −0.0006 (2) / +0.010 | −0.0006 (1) / +0.009 | +0.0012 (4) / +0.014 | drop | 575 |
| `gx_pass_defense` (6; chosen after the descriptive table, so not a clean test) | +0.0023 (3) / −0.023 (4) | −0.0009 (1) / +0.002 | +0.0006 (3) / +0.004 | −0.0002 (3) / −0.002 | drop | 545 |

QB ΔSpearman by season, `gx_all`: +0.0214 / +0.0276 / +0.0036 / −0.0018 / +0.0111 (2021 ... 2025): larger early. Nothing
ships: the recommendation and the descriptive tables (what happened to offenses and to starters' points against the
projection, by situation; a least-squares fit with every unit in it; a walk-forward lineup-call check; training on
shorter history) are in `docs/GAME_PICTURE.md`, the files in `docs/evidence/uh1/`.

## The defense's absences (do1.0, plan UH-2, 2026-12-27; `league_lab.defense_out`, `matchup_evidence.defense_out`)

One line in the matchup evidence of a quarterback, wide receiver or tight end, about the defense he faces that week.
**Display only**: no projection, lineup call, tone or rank reads it.

* **When.** The opponent's `ops.gx_team_week` row has at least one of: a starting corner missing (`d_cb_out` ≥ 1), its top
  corner (`d_cb1_out`), its top pass rusher (`d_top_rusher_out`), three or more starters (`d_out` ≥ 3). No line when
  `report_known` is false or the counts are NULL (before the week's report; a team's first game): unknown is not zero.
  Starter and missing are § "The game picture"'s definitions; the counts are the table's, never recounted.
* **Who.** Every missing starter (`d_out_ids`), plus the top corner or top pass rusher when he is missing and not one of the
  eleven. Names from `dim_player` by id; an id without a name is counted ("and 1 other").
* **What happened before.** The row of `docs/evidence/uh1/effects.csv` for the situation and position, outcome `resid_*`: actual
  minus projected points (reference scoring, players projected as starters), games with the situation minus games
  without it, 2017–2026; n = team-games. When several apply, the one quoted is the most-seen of those whose 95% interval
  leaves zero out; the sizes overlap and are never added. None clear: "no clear difference", with the sample, no size.
* **Clear of zero**: a starting corner (QB +1.6, n 872; WR +0.9, 868; TE +0.6, 668), the top pass rusher (QB +1.5, 218),
  three or more starters (QB +2.4, 182). Not clear: the top corner alone, at every position.
* **Not shown**: running backs (no effect in UH-1), the player's own offensive line (not distinguishable).
* The sizes are copied into `defense_out.EFFECTS` (the evidence files are not in the server's image);
  `tests/test_defense_out.py` holds them equal to the file. Re-running `scripts/uh/describe.py` means updating both.
