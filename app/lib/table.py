"""Plain-English tables.

Every column the explorer shows is registered here once with a label, a display kind and a
one-line explanation. Pages pass raw mart columns to ``show()`` and get readable headers,
percentages shown as percentages, booleans as words, and a hover tooltip on every header.
The Home page renders the same registry as a glossary.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd
import streamlit as st


@dataclass(frozen=True)
class Col:
    label: str
    kind: str = "auto"  # pct | signed_pct | num1 | num2 | signed1 | int | text | bool | yes | dt | pct100
    help: str = ""
    yes: str = "Yes"  # for bool kinds: text shown when true
    no: str = ""  # text shown when false


C = Col
COLUMNS: dict[str, Col] = {
    # ---- identity
    "player_name": C("Player"), "defender_name": C("Defender"), "kicker_name": C("Kicker"),
    "position": C("Pos"), "nfl_team": C("Team"), "team": C("Team"), "teams": C("Teams", help="Every NFL team the player appeared for this season"),
    "opponent": C("Opp", help="Next opponent (blank on a bye)"), "opponent_team": C("Opp"), "defense": C("Defense"),
    "season": C("Season", "int"), "week": C("Week", "int"), "next_week": C("Week", "int"),
    "team_name": C("Team"), "manager_name": C("Manager"), "rostered_by_team": C("Rostered by"), "rostered_by_manager": C("Manager"),
    "games_played": C("GP", "int", "Games played this season"), "games": C("G", "int"), "games_with_expected": C("GP (xPts)", "int", "Games with an expected-points estimate"),
    "games_with_qb": C("G w/ QB", "int"),
    # ---- status
    "is_current_starter": C("Lineup", "bool", "Whether the player is in the roster's current starting lineup", yes="Starter", no="Bench"),
    "their_starter": C("Their lineup", "bool", yes="Starter", no="Bench"), "starter": C("Lineup", "bool", yes="Starter", no="Bench"),
    "is_on_ir": C("IR", "bool", "On the roster's injured-reserve slot", yes="IR", no=""),
    "is_bye": C("Bye", "bool", "No NFL game next week", yes="BYE", no=""),
    "is_home": C("Site", "bool", yes="Home", no="Away"),
    "is_starter": C("Started", "bool", yes="Yes", no="No"), "is_champion": C("Champion", "bool", yes="Yes", no=""),
    "is_free_agent": C("Free agent", "bool", yes="Yes", no=""), "changed_kicker": C("New K", "bool", "Started a different kicker than the week before", yes="Yes", no=""),
    "coverage_known": C("Coverage data", "bool", yes="Yes", no="None"), "played": C("Played", "bool", yes="Yes", no="No"),
    "is_playoff_week": C("Playoffs", "bool", yes="Yes", no=""), "is_keeper": C("Keeper", "bool", yes="Yes", no=""),
    "has_nfl_stat_row": C("NFL stats", "bool", yes="Yes", no="None"), "complementary": C("Fit", "bool", "You are thin here and the partner is deep", yes="Yes", no=""),
    "injury_status": C("Injury", help="Latest official injury report status (Out / Doubtful / Questionable)"),
    "injury": C("Injury detail"), "practice_status": C("Practice", help="Latest practice participation from the injury report"),
    "roster_status": C("NFL status", help="ACT active, RES injured reserve, INA inactive, CUT, DEV practice squad"),
    "depth_rank": C("Depth", "int", "Rank on the team's latest depth chart at the player's position (1 = starter)"),
    "depth_pos": C("Depth slot"), "depth_position": C("Slot"), "acquired": C("Acquired", help="How the current roster got the player"),
    # ---- production
    "ppg_std": C("PPG", "num1", "Fantasy points per game this season, this league's scoring"),
    "points_per_game_l3": C("PPG (L3)", "num1", "Points per game over the last three games played"),
    "points_per_game_l5": C("PPG (L5)", "num1", "Points per game over the last five games played"),
    "expected_per_game": C("xPPG", "num1", "Expected points per game: what his targets and carries are usually worth, given where on the field they came, in this league's scoring (passing, rushing and receiving only)"),
    "diff_per_game": C("PPG − xPPG", "signed1", "Points per game minus expected points per game, both over his games with an expected value (a game without a target, carry or throw has none, and a new game waits a day or two). Below zero = scoring less than his work is worth (likely to pick up); above zero = scoring more (likely to cool off)"),
    "points_std": C("Points", "num1", "Season fantasy points, this league's scoring"), "points_current_scoring": C("Points", "num1"),
    "points": C("Points", "num1"), "points_observed": C("Points", "num1", "Points as Sleeper scored them"), "points_recomputed": C("Recomputed", "num1", "Points recomputed from NFL stats under this season's scoring (blank for DEF)"),
    "points_actual": C("Actual", "num1"), "points_expected": C("Expected", "num1"), "points_diff": C("Diff", "signed1"),
    "points_started": C("Started", "num1", "Points scored by the lineup actually started"),
    "points_optimal": C("Best possible", "num1", "Points of the best lineup available from the roster that week"),
    "bench_points_left": C("Left on bench", "num1", "Best possible minus started"),
    "lineup_efficiency": C("Lineup eff.", "pct", "Started points as a share of the best possible lineup"),
    "targets": C("Tgt", "int"), "carries": C("Car", "int"), "attempts": C("Att", "int"), "completions": C("Comp", "int"),
    "receptions": C("Rec", "int"), "receiving_yards": C("Rec yds", "int"), "rushing_yards": C("Rush yds", "int"),
    "passing_yards": C("Pass yds", "int"), "receiving_tds": C("Rec TD", "int"), "rushing_tds": C("Rush TD", "int"),
    "passing_tds": C("Pass TD", "int"), "passing_interceptions": C("INT", "int"), "sacks_suffered": C("Sacked", "int"),
    "receiving_air_yards": C("Air yds", "int"), "team_targets": C("Team tgt", "int", "The team's total targets in the same games"),
    "team_carries": C("Team car", "int"), "team_air_yards": C("Team air yds", "int"), "rec_yards": C("Rec yds", "int"),
    "targets_per_game": C("Tgt/G", "num1"), "carries_per_game": C("Car/G", "num1"),
    "target_share": C("Target %", "pct", "His share of his team's targets, in the games he played"),
    "target_share_l3": C("Target % (L3)", "pct", "Target share over the last three games played"),
    "target_share_l5": C("Target % (L5)", "pct"), "target_share_std": C("Target % (season)", "pct"),
    "target_share_trend": C("Target trend", "signed_pct", "Last-three target share minus season target share (needs 4+ games)"),
    "target_share_in_qb_games": C("Target %", "pct"),
    "carry_share": C("Carry %", "pct", "His share of his team's carries, in the games he played"), "carry_share_l3": C("Carry % (L3)", "pct"),
    "carry_share_trend": C("Carry trend", "signed_pct"), "carry_share_std": C("Carry % (season)", "pct"),
    "air_yards_share": C("Air-yard %", "pct", "His share of how far downfield his team throws (air yards). Can go above 100% or below 0 in odd games"),
    "air_yards_share_l3": C("Air-yard % (L3)", "pct"),
    "avg_offense_snap_pct": C("Snap %", "pct", "Share of his team's offensive plays he was on the field for"),
    "offense_snap_pct": C("Snap %", "pct"), "snap_pct_l3": C("Snap % (L3)", "pct"), "snap_pct": C("Snap %", "pct"),
    "adot": C("aDOT", "num1", "How far downfield his targets travel on average, in yards (average depth of target)"), "catch_rate": C("Catch %", "pct"),
    "yards_per_target": C("Y/Tgt", "num1"), "yac_per_reception": C("YAC/Rec", "num1"), "yac_per_rec": C("YAC/Rec", "num1"),
    "yards_per_carry": C("Y/Car", "num1"), "completion_rate": C("Comp %", "pct"), "yards_per_attempt": C("Y/Att", "num1"),
    "dropbacks_excl_scrambles": C("Dropbacks", "int", "Pass attempts + sacks (scrambles need play-by-play)"),
    "fg_att": C("FGA", "int"), "fg_made": C("FGM", "int"), "fg_pct": C("FG %", "pct"), "fg_made_under_40": C("FG <40", "int"),
    "fg_made_40_49": C("FG 40-49", "int"), "fg_made_50p": C("FG 50+", "int"), "fg_long": C("Long", "int"), "pat_att": C("XPA", "int"), "pat_made": C("XPM", "int"),
    "nflverse_ppr_per_game": C("PPR PPG", "num1"), "points_current_scoring_per_game": C("PPG", "num1"),
    # ---- matchup context
    "opp_rank_std": C("Opp rank", "int", "Next opponent's rank against this position this season: 1 = gives up the most points (the matchup you want), 32 = the fewest. One scale for every league"),
    "opp_rank_l4": C("Opp rank (L4)", "int", "Same rank over the opponent's last four games"),
    "opp_points_allowed_pg_std": C("Opp pts allowed/G", "num1", "Points the next opponent gives up per game to this position this season (one scale for every league)"), "kickoff_at": C("Kickoff", "dt"),
    "points_allowed_per_game_std": C("Pts allowed/G", "num1", "Points this defense gives up per game to the position this season (one scale for every league)"),
    "points_allowed_per_game_l4": C("Pts allowed/G (L4)", "num1"), "rank_std": C("Rank", "int", "1 = allows the most points to the position"),
    "rank_l4": C("Rank (L4)", "int"),
    "completion_pct_allowed": C("Comp % allowed", "pct"), "yards_allowed": C("Yds allowed", "int"),
    "yards_per_target_allowed": C("Y/Tgt allowed", "num1"), "tds_allowed": C("TD allowed", "int"), "interceptions": C("INT", "int"),
    "avg_passer_rating_allowed_when_targeted": C("Rating allowed", "num1", "Average passer rating on throws at this defender (lower = better coverage)"),
    "adot_allowed": C("aDOT allowed", "num1"), "missed_tackles": C("Missed tackles", "int"),
    # ---- league
    "standing": C("Rank", "int"), "wins": C("W", "int"), "losses": C("L", "int"), "ties": C("T", "int"),
    "sleeper_wins": C("Sleeper W", "int"), "sleeper_losses": C("Sleeper L", "int"),
    "points_for": C("PF", "num1"), "points_against": C("PA", "num1"), "avg_points": C("Avg", "num1"), "stddev_points": C("Std dev", "num1"),
    "best_week": C("Best week", "num1"), "worst_week": C("Worst week", "num1"),
    "all_play_win_pct": C("All-play %", "pct", "Win rate if the roster had played every other roster every week"),
    "all_play_wins": C("All-play W", "int"), "all_play_losses": C("All-play L", "int"), "all_play_ties": C("All-play T", "int"),
    "all_play_rank": C("All-play rank", "int"), "expected_wins": C("Expected W", "num2", "Wins the team's points deserve: games played × its all-play win rate"),
    "luck_wins": C("Luck", "signed1", "Actual wins minus expected wins. Positive = the schedule has been kind"),
    "top_half_weeks": C("Top-half weeks", "int"), "avg_points_rank": C("Avg weekly rank", "num1"), "week_points_rank": C("Weekly rank", "int"),
    "week_median_others": C("Median of others", "num1"), "median_of_others": C("Median of others", "num1"),
    "avg_bench_points_left": C("Bench pts left/wk", "num1", "Average points per week the roster left on its bench"),
    "total_bench_points_left": C("Bench pts left", "num1"), "avg_lineup_efficiency": C("Lineup eff.", "pct"),
    "weeks_left_10_plus": C("Weeks left 10+", "int", "Weeks with at least 10 points left on the bench"),
    "waiver_adds": C("Waiver adds", "int"), "free_agent_adds": C("FA adds", "int"), "trades": C("Trades", "int"),
    "failed_waiver_claims": C("Failed claims", "int"), "faab_spent": C("FAAB spent", "int"), "sleeper_waiver_budget_used": C("FAAB used (Sleeper)", "int"),
    "kicker_adds": C("K adds", "int"), "defense_adds": C("DEF adds", "int"),
    "n_qb": C("QB", "int"), "n_rb": C("RB", "int"), "n_wr": C("WR", "int"), "n_te": C("TE", "int"), "n_k": C("K", "int"), "n_def": C("DEF", "int"), "n_ir": C("IR", "int"),
    "matchup_id": C("Matchup", "int"), "result": C("Result"), "week_type": C("Type"), "margin": C("Margin", "signed1"), "opponent_points": C("Opp points", "num1"),
    "starters_counted": C("Starters", "int"), "optimal_slots_filled": C("Slots", "int"),
    "starter_ppg": C("Starter PPG", "num1", "Sum of season PPG over the players who would start at this position"),
    "league_median_starter_ppg": C("League median", "num1"), "starter_ppg_vs_median": C("vs median", "signed1"),
    "position_rank": C("Rank", "int", "1 = strongest in the league at this position"), "best_bench_ppg": C("Best bench PPG", "num1"),
    "top_players": C("Top players"), "players": C("Rostered", "int"), "starter_avg_ppg": C("Avg starter PPG", "num1"), "bench_ppg": C("Bench PPG", "num1"),
    "you_vs_median": C("You vs median", "signed1"), "partner_vs_median": C("Partner vs median", "signed1"), "partner_best_bench_ppg": C("Partner best bench PPG", "num1"),
    "draft_round": C("Round", "int"), "draft_pick": C("Pick", "int"), "pick_no": C("Pick", "int"), "round": C("Round", "int"),
    "position_rank_std": C("Pos rank (pts)", "int", "Rank among all NFL players at the position by season points"),
    "position_rank_ppg": C("Pos rank (PPG)", "int"), "position_rank_by_pick": C("Pos rank by pick", "int"), "position_rank_by_points": C("Pos rank by pts", "int"),
    "drafted_team": C("NFL team at draft"), "nfl_reg_games_played": C("GP", "int"), "nfl_reg_points_current_scoring": C("Season pts", "num1", "Regular-season fantasy points under this league's current scoring"),
    "points_started_for_any_roster": C("Pts while started", "num1"), "points_rostered_any": C("Pts while rostered", "num1"),
    "transaction_type": C("Type"), "action": C("Add/Drop"), "waiver_bid": C("Bid", "int"), "created_at": C("When", "dt"), "status": C("Status"),
    "slot": C("Slot"), "week_avg": C("Week avg K", "num1"), "week_avg_started_k": C("Week avg K", "num1"), "week_rank": C("Rank", "int"),
    "weeks_started_k": C("Weeks", "int"), "common_weeks": C("Common weeks", "int", "Weeks in which every roster started a kicker"),
    "total_points_common_weeks": C("Pts (common)", "num1"), "avg_points_common_weeks": C("Avg (common)", "num1"),
    "stddev_points_common_weeks": C("Std dev", "num1"), "avg_points_vs_week_avg": C("vs week avg", "signed1"),
    "distinct_kickers_started": C("Kickers used", "int"), "kicker_changes": C("Changes", "int"), "kicker_acquisitions": C("Acquired", "int"),
    "rank_common_weeks": C("Rank", "int"), "total_points": C("Points", "num1"),
    "game_date": C("Date", "date"), "went_to_overtime": C("OT", "bool", yes="OT", no=""), "starting_qb": C("Starting QB"),
    "window": C("Window"), "game_no": C("Game #", "int"), "first_week": C("First wk", "int"), "last_week": C("Last wk", "int"),
    "team_count": C("Teams", "int"), "games_l3": C("G (L3)", "int"), "games_l5": C("G (L5)", "int"),
    "targets_l3": C("Tgt (L3)", "int"), "team_targets_l3": C("Team tgt (L3)", "int"), "targets_l5": C("Tgt (L5)", "int"), "team_targets_l5": C("Team tgt (L5)", "int"),
    "carries_l3": C("Car (L3)", "int"), "points_per_game_std": C("PPG (season)", "num1"),
    # ---- trends
    "tags": C("Trend", help="What moved over his last 3 games, beyond his usual week-to-week swings (strongest first)"),
    "momentum": C("Momentum", "signed1", "His role trend: how much his work (targets, snaps, carries, deep targets, expected points) has changed over the last 3 games. +1 or more = growing, −1 or less = shrinking"),
    "opportunity_trend": C("Opportunity", help="rising / steady / falling: his role trend in one word"),
    "metric_label": C("Metric"), "value_l3": C("Last 3", "num2"), "value_prior": C("Before that", "num2"), "value_season": C("Season", "num2"),
    "value_latest": C("Latest game", "num2"),
    "change": C("Change", "signed1", "Last three games minus the games before them"),
    "change_vs_minimum": C("Change vs minimum", "signed1", "The change next to the smallest change that matters (3 points of target share, 5 of snap or carry share, 2 expected points): 2.0 = twice that. Lets shares and points be compared"),
    "z": C("Strength", "signed1", "How unusual the change is for this player, next to his normal week-to-week swings: ±1 = worth noticing, ±2 = clear"),
    "slope_per_game": C("Slope / game", "signed1", "Average change per game over the season (a straight line through his games)"),
    "direction": C("Direction"), "confidence": C("Confidence"), "games_with_metric": C("G", "int"),
    "n_up": C("# up", "int"), "n_down": C("# down", "int"),
    "target_share_change": C("Target % change", "signed_pct"), "target_share_z": C("Target strength", "signed1"),
    "snap_share_l3": C("Snap % (L3)", "pct"), "snap_share_change": C("Snap % change", "signed_pct"), "snap_share_z": C("Snap strength", "signed1"),
    "carry_share_change": C("Carry % change", "signed_pct"), "carry_share_z": C("Carry strength", "signed1"),
    "air_yards_share_change": C("Air-yard % change", "signed_pct"), "adot_change": C("aDOT change", "signed1"),
    "expected_points_l3": C("xPPG (L3)", "num1"), "expected_points_change": C("xPPG change", "signed1"), "expected_points_z": C("xPPG strength", "signed1"),
    "points_l3": C("PPG (L3)", "num1"), "points_change": C("PPG change", "signed1"),
    "allowed_l3": C("Allowed/G (L3)", "num1"), "allowed_prior": C("Allowed/G before", "num1"), "allowed_season": C("Allowed/G season", "num1"),
    "latest_week": C("Through wk", "int"),
    # ---- Phase 2: play-by-play, first reads, routes proxy, context
    "first_read_targets": C("1st-read tgt", "int", "Targets where he was the quarterback's first look (FTN charting, 2022 on)"),
    "team_first_read_targets": C("Team 1st-read tgt", "int", "The team's first-read targets in the same games"),
    "first_read_target_share": C("1st-read share", "pct", "When the quarterback throws to his first look, how often it is this player (same games): who the play is drawn up for, which targets alone hide"),
    "first_read_share": C("1st-read share", "pct", "When the quarterback throws to his first look, how often it is this player (same games)"),
    "first_read_share_l3": C("1st-read % (L3)", "pct", "How often he is the quarterback's first look, last 3 games"),
    "first_read_share_std": C("1st-read % (season)", "pct", "How often he is the quarterback's first look, this season"),
    "first_read_rate_of_targets": C("1st read of own tgt", "pct", "Of his charted targets, the share where he was the first look (not the same question as first-read share)"),
    "designed_targets": C("Designed tgt", "int", "Targets on designed throws (screens and the like), counted apart from first looks"),
    "designed_rate_of_targets": C("Designed of own tgt", "pct", "Share of this player's charted targets that were designed throws"),
    "checkdown_targets": C("Checkdown tgt", "int"), "later_read_targets": C("2nd+ read tgt", "int"), "scramble_drill_targets": C("Scramble-drill tgt", "int"),
    "charted_targets": C("Charted tgt", "int", "Targets FTN charted with where the quarterback looked. Not every throw is charted; an uncharted one is never counted as a first look"),
    "charting_coverage": C("Charting coverage", "pct", "Share of the team's targets that were charted in these games. Below 90%, treat the first-look numbers as partial"),
    "routes_proxy": C("Routes (proxy)", "int", "Pass plays he was on the field for (NFL play data). An estimate: being on the field is not always running a route, so it runs 10–15% above counted routes"),
    "routes_proxy_per_game": C("Routes/G (proxy)", "num1"),
    "route_participation": C("Route %", "pct", "How often he is on the field when his quarterback drops back to pass (estimate)"),
    "route_participation_l3": C("Route % (L3)", "pct"),
    "tprr_proxy": C("TPRR (proxy)", "pct", "Targets per route (estimate, runs a little low). Earning targets when he is out there is the stickiest receiver skill"),
    "yprr_proxy": C("YPRR (proxy)", "num2", "Receiving yards per route (estimate, runs a little low)"),
    "routes": C("Routes", "int", "Routes run, from a licensed data provider"), "routes_provider": C("Routes source"),
    "targets_per_route_run": C("TPRR", "pct", "Targets per route run (licensed routes)"), "yards_per_route_run": C("YPRR", "num2", "Yards per route run (licensed routes)"),
    "tprr": C("TPRR", "pct"), "yprr": C("YPRR", "num2"),
    "team_dropbacks": C("Team dropbacks", "int", "Pass attempts + sacks + scrambles (no spikes, kneels or two-point tries)"),
    "team_dropbacks_with_participation": C("Team dropbacks (part.)", "int"),
    "dropbacks": C("Dropbacks", "int", "Pass attempts + sacks + scrambles"), "dropbacks_per_game": C("Dropbacks/G", "num1"),
    "scrambles": C("Scrambles", "int"), "sacks_taken": C("Sacks", "int"),
    "dropback_rate": C("Dropback %", "pct", "Share of the team's plays that were dropbacks to pass"),
    "red_zone_targets": C("RZ tgt", "int", "Targets inside the 20"), "red_zone_carries": C("RZ carries", "int"),
    "red_zone_target_share": C("RZ target %", "pct", "His share of the team's targets inside the opponent's 20, same games"),
    "red_zone_carry_share": C("RZ carry %", "pct"),
    "inside_10_targets": C("Inside-10 tgt", "int"), "inside_10_carries": C("Inside-10 carries", "int"), "inside_5_carries": C("Inside-5 carries", "int"),
    "deep_targets": C("Deep tgt", "int", "Targets with 20+ air yards"),
    "drops": C("Drops", "int", "FTN-charted drops"), "catchable_targets": C("Catchable tgt", "int"), "contested_targets": C("Contested tgt", "int"),
    "context_type": C("Split"), "bucket": C("Situation"),
    "air_yards": C("Air yds", "int"),
    # ---- rankings
    "rank_pos": C("#", "int", "Projected rank at the position this week (Out / Doubtful / IR excluded)"),
    "actual_rank_pos": C("Actual rank", "int", "Where the player actually finished at the position that week"),
    "proj_points": C("Proj", "num1", "Projected points this week in this league's scoring (on the old formula's board, the parts to its right add up to it)"),
    "c_form": C("Form", "signed1", "Recent and season scoring and what his work is worth, weighted; last season fades out over his first six games"),
    "c_usage": C("Usage", "signed1", "Snap share, and whether his last-3-game share of targets or carries is above his season share (a hot streak partly cools, so this can be negative)"),
    "c_matchup": C("Matchup", "signed1", "Opponent's points allowed per game to this position vs the league average, as of the games played so far"),
    "c_vegas": C("Vegas", "signed1", "Points Vegas expects the team to score, from the closing spread and over/under"),
    "c_home": C("Home", "signed1"),
    "xppg_l5": C("xPPG (L5)", "num1", "Expected points per game over his last 5 games: what his targets and carries were worth"),
    "ppg_l3": C("PPG (L3)", "num1"), "prev_ppg": C("Prev PPG", "num1", "Last season's points per game"),
    "games_to_date": C("G so far", "int", "Games played this season before this week"),
    "opp_allowed_std": C("Opp allows", "num1", "Points per game the opponent has allowed to this position so far"),
    "league_allowed_avg": C("League avg", "num1", "League-wide points allowed per game to this position, as of the same point"),
    "implied_team_total": C("Implied total", "num1", "Points Vegas expects his team to score"),
    "report_status": C("Injury", help="Report status for the week (Out / Doubtful excluded from the rank; Questionable stays in)"),
    # ---- projection v2
    "p10": C("Floor", "num1", "Floor: a bad week for him. 1 week in 10 lands below it (that is what P10 means)"),
    "p50": C("Middle", "num1", "Median of this league's points: as likely above as below"),
    "p90": C("Ceiling", "num1", "Ceiling: a good week for him. 1 week in 10 lands above it (that is what P90 means)"),
    "interval_width": C("Range", "num1", "Ceiling minus floor, in points: the bigger it is, the less sure the projection"),
    "proj_targets": C("Tgt", "num1", "Projected targets"), "proj_receptions": C("Rec", "num1", "Projected receptions"),
    "proj_receiving_yards": C("Rec yds", "num1", "Projected receiving yards"), "proj_receiving_tds": C("Rec TD", "num2", "Projected receiving touchdowns (expected count)"),
    "proj_carries": C("Car", "num1", "Projected carries"), "proj_rushing_yards": C("Rush yds", "num1", "Projected rushing yards"),
    "proj_rushing_tds": C("Rush TD", "num2", "Projected rushing touchdowns (expected count)"),
    "proj_attempts": C("Att", "num1", "Projected pass attempts"), "proj_passing_yards": C("Pass yds", "num1", "Projected passing yards"),
    "proj_passing_tds": C("Pass TD", "num2", "Projected passing touchdowns (expected count)"), "proj_passing_interceptions": C("INT", "num2", "Projected interceptions (expected count)"),
    "proj_fumbles_lost": C("Fum lost", "num2"),
    "actual_inside_interval": C("In range", "bool", "Did his real score land between floor and ceiling?", yes="yes", no="no"),
    "coverage_80": C("Coverage", "pct", "How often the real score landed between floor and ceiling (the aim is 8 weeks in 10)"),
    "league_name": C("League"), "train_seasons": C("Trained on"), "model_version": C("Model"),
    "scorer_label": C("Ranking"), "weeks": C("Weeks", "int"), "top_n": C("N", "int"),
    "spearman": C("Order score", "num2", "Order score: how well the projected order of players matched the order they really finished in, averaged over weeks. 1 = perfect, 0 = no better than random"),
    "hit_rate": C("Top-N hit rate", "pct", "Share of the actual top-N scorers the ranking's top-N caught"),
    "mae": C("MAE", "num2", "Average miss, in points"),
    "top_n_picked_ppg": C("Top-N picked PPG", "num1", "Actual PPG of the players the ranking put in its top-N"),
    "top_n_ceiling_ppg": C("Top-N ceiling PPG", "num1", "Actual PPG of the true top-N that week (perfect foresight)"),
    # ---- U-11 waiver shortlist
    "proj_v2": C("Proj", "num1", "This week's projected points in this league's scoring, the same number as on Rankings and in your lineup. Blank = no projection: a kicker, a bye, practice squad, cut or retired"),
    # ---- M-06 drift
    "weeks_scored": C("Weeks scored", "int", "Complete weeks of this season the live board has been scored on (a week counts once its last game is in)"),
    "backtest_spearman": C("Order score · backtest", "num2", "The same order score on past seasons the model never saw (2021 to 2025), in this league's scoring"),
    "backtest_coverage_80": C("Coverage · backtest", "pct", "How often the real score landed between floor and ceiling on past seasons the model never saw (the aim is 8 in 10)"),
    # ---- B1 lineups
    "slot_type": C("Slot type", help="The league's slot: QB, RB, WR, TE, FLEX (RB/WR/TE), SUPER_FLEX (QB/RB/WR/TE), K, DEF"),
    "slot_order": C("#", "int", "Position of the slot in the league's lineup"),
    "player_value": C("Value", "num1", "The points his lineup counts him for this week: his projection in this league's scoring (kickers and defenses have their own projections now); points per game only when no projection exists; 0 if there is no number yet"),
    "value_source": C("Value from", help="Where the value comes from: proj_points = this week's projection (players, kickers and defenses) · season_ppg / observed_ppg = points per game, used only when no projection exists · unvalued = no number yet (counted as 0, started only where nobody else can play)"),
    "lineup_margin": C("Margin", "num1", "How much your best lineup loses without him, with the rest of the lineup re-picked. Small = a close call; 0 = an equal option sits on the bench. Blank once his game has started"),
    "is_weakest_slot": C("Closest call", "bool", "The starter with the smallest margin: the lineup decision that matters most this week", yes="closest call", no=""),
    "is_empty_slot": C("Empty", "bool", "Nobody on the roster is eligible for this slot this week (bye, Out, IR, taxi, or nobody at the position)", yes="EMPTY", no=""),
    "is_locked": C("Locked", "bool", "His game has kicked off: he stays where Sleeper has him", yes="locked", no=""),
    "is_questionable": C("Q", "bool", "Questionable on the injury report: counted as playing", yes="Q", no=""),
    "lineup_value": C("Lineup", "num1", "Total value of the best legal lineup this roster can start (every slot solved together, FLEX and superflex included)"),
    "bench_value": C("Bench lineup", "num1", "The best legal lineup the bench alone could field if every starter sat: depth, in points"),
    "weakest_slot": C("Closest-call slot", help="The slot whose starter has the smallest margin"),
    "weakest_margin": C("Its margin", "num1", "Points the lineup would lose by benching the closest-call starter for the best alternative"),
    "empty_slots": C("Empty slots", help="Slots nobody on the roster can fill this week"),
    "n_unvalued": C("No value yet", "int", "Starters with no value yet (a K / DEF Sleeper has not scored in this league, a player with no projection this week): counted as 0, started only where nobody with a value could play"),
    "realised_optimal": C("Best possible (actual)", "num1", "For a week Sleeper has scored: the best legal lineup this roster could have started at the points Sleeper counted (hindsight)"),
    # ---- B5 decision record
    "frozen_share": C("Kickoff board", "pct", "Share of the graded games whose projection is the one shown before that week's first kickoff "
                                              "(locked since); the rest are re-runs of the same model, for weeks played before boards were locked"),
    # ---- B2 roster value
    "acquired_label": C("Acquired", help="How he joined this roster: draft round.pick, trade (from whom), waiver / free agent, with the season; "
                                         "read across the whole league history for a dynasty. 'Inherited' = the roster had him before its manager took over"),
    "horizon_value": C("Next 4 weeks", "num1", "The best lineup of each of the next four weeks added up (byes and injuries already in each week)"),
    "horizon_label": C("Horizon", help="The weeks a value or rank covers"),
    "starter_strength": C("Strength", "num2", "The best lineup minus the best lineup without the roster's top starter at that slot (the whole lineup re-picked)"),
    "replacement_name": C("Next man up", help="Who comes into the lineup when that starter sits"),
    "league_rank": C("Rank", "int", "Rank among the league's rosters (1 = highest); the horizon says which weeks"),
    "gain_week": C("You gain · wk", "signed1", "What your best lineup this week gains by adding him (his margin in your re-picked lineup)"),
    "gain_horizon": C("You gain · 4 wks", "signed1", "The same over the next four weeks"),
    "loss_week": C("They lose · wk", "num1", "What his roster's best lineup this week loses without him (his margin there; 0 on the bench)"),
    "loss_horizon": C("They lose · 4 wks", "num1", "The same over the next four weeks"),
    "fit_week": C("Fit · wk", "signed1", "Lineup points the move creates this week: what the receiving roster gains minus what the giving roster loses"),
    "fit_horizon": C("Fit · 4 wks", "signed1", "Lineup points the move creates over the next four weeks: receiver's gain minus giver's loss. Positive = the player is worth more on the other roster"),
    "best_partner": C("Best fit", help="The roster whose lineup gains the most from him over the next four weeks"),
    # ---- B3 waiver engine
    "waiver_claim": C("Claim", help="The free agent to claim (on an active NFL roster, not Out or on injured reserve)"),
    "waiver_drop": C("Drop", help="The player to let go: the one whose loss costs your lineup least over the next four weeks (among equals, the one projected to score least the rest of the season). Open spot = nobody has to go"),
    "weekly_gain": C("This week", "signed1", "Your best lineup this week after the claim minus your best lineup now (every slot re-filled, FLEX and superflex included)"),
    "horizon_gain": C("Next 4 wks", "signed1", "The same gain summed over this week and the next three: covers a bye or an injury, and counts the games the dropped player would have started"),
    "waiver_why": C("Why", help="Where he plays this week and whom he replaces, the later weeks he helps, and anything to check (no games yet, Questionable, a drop who projects more for the season)"),
    # ---- C4 trades (T-01 evaluator, T-02 simulator: app/pages/6_Trade_Finder.py)
    "trade_value": C("Value", "num2", "His value to this lineup this week: the projection in this league's scoring"),
    "trade_change": C("Change", "signed1", "This lineup slot after the trade minus before (a teammate may slide over; the changes add up to the lineup's change)"),
    "market_price": C("Market", "int", "Market score: rest-of-season projected points in this league's scoring above the best free agent at his position. A price, not a lineup: blank = no projection yet"),
    "season_points": C("Season pts", "int", "Rest-of-season projected points in this league's scoring (every remaining week, injured or not)"),
    "trade_age": C("Age", "int"), "nfl_year": C("NFL yr", "int", "His NFL season: 1 = rookie"),
    "moving_to": C("Goes to", help="The team that gets him in the trade"),
    "you_get": C("You get", help="The player(s) you would ask for"), "you_give": C("You give", help="The player(s) you would send"),
    "you_gain_h": C("You · 4 wks", "signed1", "What your best lineups over the next four weeks gain with the trade, added up"),
    "they_gain_h": C("Them · 4 wks", "signed1", "What their best lineups over the next four weeks gain with the trade, added up"),
    # ---- C5 matchups (R-14 cornerbacks, R-11 comparison)
    "quality_rank": C("CB rank", "int", "Rank among starting corners (at least 20 pass plays in coverage a team game in the window) on three numbers weighed equally: how often he is thrown at, yards per throw at him adjusted for the offenses he faced, and the quarterback rating on those throws. 1 = hardest to throw on"),
    "quality_label": C("Label", help="Shutdown = the top quarter of the rank, target = the bottom quarter (quarterbacks go after him), solid = the middle half"),
    "rank_this_season": C("Rank (season)", "int", "The same rank on this season's games only: a few games are a handful of throws"),
    "rank_last_4": C("Rank (L4)", "int", "The same rank on his last 4 games"),
    "targets_per_coverage_snap": C("Thrown at", "pct", "How often he is the target when he is on the field for a pass play (targets per coverage snap). Lower = quarterbacks stay away from him"),
    "adj_yards_per_target": C("Yds/throw (adj)", "num1", "Yards per throw at him, adjusted for the offenses he faced (what their receivers usually gain per target) and pulled toward the average when he has few targets. Lower = tougher"),
    "passer_rating_allowed": C("Rating allowed", "num1", "Quarterback rating on throws at him (the NFL formula on all those throws together): lower = tougher"),
    "coverage_snaps": C("Pass plays", "int", "Pass plays he was on the field for in the window (this season estimated from his share of snaps until the league publishes who was on the field)"),
    "defender_snap_share": C("His snaps", "pct", "The corner's share of his defense's snaps in those games"),
    "share_of_targets": C("Of his targets", "pct", "The share of the receiver's targets against that defense with this corner on the field: on the field, not necessarily covering him"),
    "likely_cover_name": C("Named corner", help="The corner we named across from him that week (the outside corner on the side more of his targets went)"),
    "cover_rank": C("CB rank", "int", "That corner's rank that season (since the start of the season before)"),
    "cover_label": C("Label", help="Shutdown = the top quarter, target = the bottom quarter, solid = the rest"),
    "latest_team": C("Team"),
    "ppg_vs_shutdown": C("PPG vs shutdown", "num1", "His points per game (this league's scoring) in games where the corner we named across from him was a shutdown corner (top quarter)"),
    "games_vs_shutdown": C("G", "int", "Games behind the number to the left"),
    "ppg_vs_rest": C("PPG vs rest", "num1", "His points per game in every other game with a named corner"),
    "games_vs_rest": C("G ", "int", "Games behind the number to the left"),
    # ---- C6 signals (R-10 role alerts, R-12 scenario upside)
    "role_label": C("Change", help="What kind of change: filling in for an injured starter, a new starter, a new team, or a bigger / smaller role the coaches gave him"),
    "role_change": C("What changed", help="His share before the change (his usual level) → since the change: of the snaps, the targets, the carries"),
    "role_games": C("Held", help="How many games the change has held: one game is a first look, three games is his role now"),
    "role_cause": C("Why", help="The reason we can name: a teammate out or back, a benching or a depth-chart move, a trade. \"The coaches changed his role\" when there is none"),
    "role_who": C("Rostered by", help="Who has him in this league (Free agent = nobody)"),
    "upside_stash": C("Stash", help="A free agent whose role grew in his last one to three games and who would not start for you as he is"),
    "upside_if_holds": C("If it holds", "num1", "What if the bigger role holds: his projection this week with his last three games at the new level, in this league's scoring. A what-if, not a forecast"),
    "upside_gain": C("Lineup gain if it holds", "signed1", "What claiming him adds to your best lineup over the next four weeks if the bigger role holds (the drop counted)"),
    "upside_drop": C("Drop", help="The player your lineup misses least over the next four weeks. Blank = an open roster spot"),
    # ---- E2 rest of season (analytics.mart_player_ros_projection: Player card, Rankings, Trade Finder)
    "ros_rank": C("Rank", "int", "Rank for the rest of the season among every player at the position in this league (overall under All), rostered or free agent"),
    "ros_rank_pos": C("Pos rank", "int", "Rank at his position for the rest of the season in this league, rostered or free agent"),
    "ros_rank_all": C("Overall", "int", "Rank among every player in this league for the rest of the season, all positions"),
    "pos_rank": C("Pos rank", help="Rank at his position for the rest of the season in this league (RB8 = the eighth running back)"),
    "ros_points": C("Rest of season", "num1", "His projected points added up over every week left in this league's season, up to its final, in this league's scoring. A bye counts no game"),
    "ros_points_per_game": C("Per game", "num1", "Rest-of-season points divided by the games left"),
    "ros_games": C("Games", "int", "Games left for him in this league's season: one fewer when his bye is still ahead"),
    "ros_range": C("Likely", help="Where 8 seasons in 10 would land if every week were its own roll of the dice. A role change or an injury moves the weeks together, so the real range is wider"),
    "ros_p10": C("Likely from", "num1", "The low end of the rest-of-season range (1 in 10 lands below it, weeks taken as independent)"),
    "ros_p90": C("Likely to", "num1", "The high end of the rest-of-season range (1 in 10 lands above it, weeks taken as independent)"),
    "playoff_points": C("Playoffs", "num1", "His projected points over this league's playoff weeks (from the playoff start to the final)"),
    "playoff_games": C("Playoff games", "int", "Games he plays in this league's playoff weeks"),
    "ros_byes": C("Bye", help="His bye week still ahead (blank: already played)"),
    "ros_pts": C("Points", "int", "Rest of season: his projected points added up over every week left in this league's season, up to its final, in this league's scoring. A bye counts no game"),
    "playoff_pts": C("Playoffs", "int", "His projected points over this league's playoff weeks (from the playoff start to the final)"),

    # ---- E1 record (plan E1, "Our record": League Lab against Sleeper's own projections)
    "n_players": C("Players", "int", "Players both projected who played (Out and Doubtful left out)"),
    "ours_spearman": C("Order · ours", "num2", "How well our projected order matched the real one (1 = perfect, 0 = random)"),
    "sleeper_spearman": C("Order · Sleeper", "num2", "How well Sleeper's projected order matched the real one (1 = perfect, 0 = random)"),
    "ours_mae": C("Miss · ours", "num2", "Our average miss, in points (this league's scoring)"),
    "sleeper_mae": C("Miss · Sleeper", "num2", "Sleeper's average miss, in points, its stat line counted this league's way"),
    "ours_hit_rate": C("Top group · ours", "pct", "How many of the week's real top 12 QBs / 24 RBs / 36 WRs / 12 TEs we had in our top group"),
    "sleeper_hit_rate": C("Top group · Sleeper", "pct", "How many of the week's real top group Sleeper had in its top group"),
    "pairs_n": C("Calls", "int", "Start/sit calls graded: the three closest per team each week (a tie, or a call involving a defense, is left out)"),
    "pairs_ours_right": C("Ours right", "int", "Calls where the player we said to start outscored the other"),
    "pairs_sleeper_right": C("Sleeper right", "int", "Calls where the player Sleeper projected higher outscored the other"),
    "pairs_disagree": C("Disagreed", "int", "Calls where Sleeper projected the bench player higher than our starter"),
    "pairs_ours_right_disagree": C("Ours right when we disagreed", "int", "Of the calls where we disagreed with Sleeper, how many we got right"),
}


# Columns hidden in "Essentials" mode (sidebar detail toggle): denominators, statistics of a
# statistic, coverage/provenance fields and fine-grained counts. Everything is one click away.
ADVANCED_PATTERNS = ("team_", "_z", "slope_per_game", "confidence", "charted_targets", "charting_coverage", "games_with_",
                     "nflverse_", "denominator", "c_intercept", "n_up", "n_down", "opp_games", "prev_games",
                     "asof_week", "later_read", "scramble_drill", "checkdown", "contested", "catchable", "inside_10", "inside_5",
                     "deep_targets", "two_point", "league_allowed_avg", "routes_provider", "points_current_scoring_league",
                     "value_prior", "value_latest", "change_vs_minimum", "practice_status", "spread_line", "total_line",
                     "first_read_rate_of_targets", "designed_rate", "designed_targets", "drops", "top_n_ceiling", "top_n_picked",
                     "games_l3", "targets_l3", "carries_l3", "week_avg", "yac_per", "receiving_air_yards", "air_yards")
ADVANCED_EXACT = {"opponent_points", "margin"}
ESSENTIAL_EXACT = {"team", "teams", "team_name", "nfl_team", "implied_team_total", "receptions", "team_dropbacks",
                   "red_zone_target_share", "red_zone_carry_share", "air_yards_share", "c_home"}


def is_advanced(column: str) -> bool:
    if column in ADVANCED_EXACT:
        return True
    if column in ESSENTIAL_EXACT:
        return False
    return any(pat in column for pat in ADVANCED_PATTERNS)


# ---- C1 (U-13): the Phone level. Three table-detail levels, set by the sidebar radio in ui.setup():
#   phone      - at most five columns per table (the caller's `phone_cols`, else the first five essentials);
#                injury / IR / report-status columns only when some row is not Healthy (then one of them
#                takes the fifth place); the first column pinned
#   essentials - hides denominators, noise statistics and fine-grained counts (ADVANCED_PATTERNS)
#   everything - every column the page passes
DETAIL_LEVELS = ("phone", "essentials", "everything")
DETAIL_LABELS = {"phone": "Phone", "essentials": "Essentials", "everything": "Everything"}
PHONE_MAX_COLUMNS = 5
# injury-report columns: never among a Phone table's five, except that the first of INJURY_STATUS_COLUMNS (in
# the caller's order) with a row that is not Healthy takes the fifth place; practice status and the injury text
# are detail and stay off the Phone level
INJURY_COLUMNS = ("report_status", "injury_status", "is_on_ir", "is_questionable", "injury", "practice_status")
INJURY_STATUS_COLUMNS = ("report_status", "injury_status", "is_on_ir", "is_questionable")
_HEALTHY = {"", "healthy", "act", "active", "none", "nan", "false", "0"}
_ID_COLUMNS = {"gsis_id", "roster_id", "league_id", "sleeper_id", "sleeper_player_id"}


def detail_level() -> str:
    """'phone' | 'essentials' | 'everything' - the sidebar radio in setup() (Essentials outside a Streamlit run)."""
    level = st.session_state.get("detail_level", "essentials")
    return level if level in DETAIL_LEVELS else "essentials"


def default_detail_level(user_agent: str | None = None) -> str:
    """The level a new viewer starts on: Phone when the browser says it is a phone (the User-Agent carries
    "Mobi" on iPhone and Android phones, not on tablets or desktops), else Essentials. The request header is
    read server-side (st.context), so no JavaScript round trip is needed; the sidebar toggle overrides it."""
    if user_agent is None:
        try:
            user_agent = st.context.headers.get("User-Agent") or ""
        except Exception:  # noqa: BLE001 - outside a Streamlit run
            user_agent = ""
    return "phone" if "Mobi" in str(user_agent) else "essentials"


def essential_columns(cols: list[str], overrides: dict | None = None) -> list[str]:
    """The Essentials subset of `cols` (a page's explicit override marks a column essential)."""
    keep = [c for c in cols if c in (overrides or {}) or not is_advanced(c)]
    return keep or list(cols)


def not_healthy(series: pd.Series) -> pd.Series:
    """True where an injury-report value says something (Questionable, Out, IR, a True flag); blank / Healthy / ACT
    / False are healthy."""
    if pd.api.types.is_bool_dtype(series):
        return series.fillna(False).astype(bool)
    return series.map(lambda v: not (v is None or (isinstance(v, float) and pd.isna(v)) or v is False
                                     or str(v).strip().lower() in _HEALTHY)).astype(bool)


def _is_id(column: str) -> bool:
    """An identifier carried for links and joins, never worth one of a phone's five columns."""
    return column in _ID_COLUMNS or column.endswith(("_gsis_id", "_sleeper_id"))


def phone_columns(df: pd.DataFrame, cols: list[str] | None = None, overrides: dict | None = None,
                  phone_cols: list[str] | None = None, limit: int = PHONE_MAX_COLUMNS) -> list[str]:
    """The columns a table shows at the Phone level (pure): the caller's `phone_cols`, else the first `limit`
    essentials of `cols`; no injury-report column unless some row is not Healthy - then the first such column
    (in `cols` order) takes the last place. Never more than `limit` columns."""
    wanted = [c for c in (list(cols) if cols else list(df.columns)) if not _is_id(c)]
    base = list(phone_cols) if phone_cols else essential_columns(wanted, overrides)
    base = [c for c in base if c in df.columns and c not in INJURY_COLUMNS and not _is_id(c)]
    candidates = [c for c in [*(phone_cols or []), *wanted] if c in INJURY_STATUS_COLUMNS and c in df.columns]
    hurt = next((c for c in dict.fromkeys(candidates) if not_healthy(df[c]).any()), None)
    if hurt is None:
        return base[:limit]
    return [*base[:limit - 1], hurt]


def _auto_kind(series: pd.Series) -> str:
    if pd.api.types.is_bool_dtype(series):
        return "bool"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "dt"
    if pd.api.types.is_integer_dtype(series):
        return "int"
    if pd.api.types.is_float_dtype(series):
        return "num1"
    return "text"


def _num(s: pd.Series) -> pd.Series:
    """Coerce to float64 (an all-None object column would otherwise render as the word None)."""
    return pd.to_numeric(s, errors="coerce").astype("float64")


def prepare(df: pd.DataFrame, cols: list[str] | None = None, overrides: dict[str, Col] | None = None):
    """Return (display_df, column_config) with readable labels and formats."""
    src = df[cols] if cols else df
    out = src.copy()
    config: dict = {}
    reg = {**COLUMNS, **(overrides or {})}
    for c in out.columns:
        spec = reg.get(c) or Col(c.replace("_", " ").capitalize(), "auto")
        kind = spec.kind if spec.kind != "auto" else _auto_kind(out[c])
        label, hlp = spec.label, spec.help or None
        if kind == "pct":
            out[c] = _num(out[c]) * 100
            config[c] = st.column_config.NumberColumn(label, help=hlp, format="%.1f%%")
        elif kind == "signed_pct":
            out[c] = _num(out[c]) * 100
            config[c] = st.column_config.NumberColumn(label, help=hlp, format="%+.1f%%")
        elif kind == "pct100":
            out[c] = _num(out[c])
            config[c] = st.column_config.NumberColumn(label, help=hlp, format="%.1f%%")
        elif kind == "num1":
            out[c] = _num(out[c])
            config[c] = st.column_config.NumberColumn(label, help=hlp, format="%.1f")
        elif kind == "num2":
            out[c] = _num(out[c])
            config[c] = st.column_config.NumberColumn(label, help=hlp, format="%.2f")
        elif kind == "signed1":
            out[c] = _num(out[c])
            config[c] = st.column_config.NumberColumn(label, help=hlp, format="%+.1f")
        elif kind == "int":
            out[c] = pd.to_numeric(out[c], errors="coerce").astype("Int64")
            config[c] = st.column_config.NumberColumn(label, help=hlp, format="%d")
        elif kind == "bool":
            out[c] = out[c].map(lambda v, y=spec.yes, n=spec.no: n if v is None or (isinstance(v, float) and pd.isna(v)) or not v else y)
            config[c] = st.column_config.TextColumn(label, help=hlp)
        elif kind == "dt":
            s = pd.to_datetime(out[c], errors="coerce", utc=True)
            out[c] = s.dt.tz_convert("America/New_York").dt.strftime("%a %b %-d, %-I:%M %p")
            config[c] = st.column_config.TextColumn(label, help=hlp)
        elif kind == "date":
            out[c] = pd.to_datetime(out[c], errors="coerce").dt.strftime("%Y-%m-%d")
            config[c] = st.column_config.TextColumn(label, help=hlp)
        else:
            out[c] = out[c].astype(object).where(out[c].notna(), "")
            config[c] = st.column_config.TextColumn(label, help=hlp)
    return out, config


# name column -> id column linked to the Player card whenever both are in the frame (C1 extends B4's player_name)
AUTO_LINKS = {"player_name": "gsis_id", "kicker_name": "gsis_id"}


def show(df: pd.DataFrame, cols: list[str] | None = None, height: int | None = None, overrides: dict[str, Col] | None = None,
         index: pd.Series | None = None, *, phone_cols: list[str] | None = None,
         links: dict[str, str | tuple[str, str]] | None = None, widths: dict[str, str | int] | None = None,
         pin: bool = False) -> None:
    """Render a mart DataFrame as a readable table (labels, %, words instead of checkboxes).

    * Detail level (sidebar): Phone = `phone_columns()` (≤ 5, first column pinned), Essentials, Everything.
    * Links: `player_name` / `kicker_name` link to the Player card when the frame carries `gsis_id` (shown or
      not); `links={"col": "id_col"}` links any other name column, `{"col": ("id_col", "plain_name_col")}` when
      the shown text is not the bare name (a row without an id then searches the plain name).
    * `widths` (column -> "small" | "medium" | "large" | px) and `pin` (pin the first column) for phone-first tables."""
    if df is None or df.empty:
        st.caption("Nothing to show yet.")
        return
    level = detail_level()
    if level == "phone":
        cols = phone_columns(df, cols, overrides, phone_cols)
    elif level == "essentials":
        # a page's explicit override marks the column essential for that table
        cols = essential_columns(cols or list(df.columns), overrides)
    out, config = prepare(df, cols, overrides)
    link_map: dict[str, str | tuple[str, str]] = {c: i for c, i in AUTO_LINKS.items() if c in out.columns and i in df.columns}
    link_map.update(links or {})
    for col, spec in link_map.items():
        id_col, plain = (spec, None) if isinstance(spec, str) else spec
        if col in out.columns and id_col in df.columns:
            link_column(out, df, config, col, id_col, plain)
    for c, w in (widths or {}).items():
        if c in config:
            config[c]["width"] = w
    if (pin or level == "phone") and len(out.columns) > 1:
        config[out.columns[0]]["pinned"] = True
    if index is not None:
        out.index = index
    kwargs = {"height": height} if height else {}
    # placeholder="": a missing value is an empty cell, not the word "None" (Streamlit's default)
    st.dataframe(out, column_config=config, hide_index=index is None, width="stretch", placeholder="", **kwargs)


def link_player_names(out: pd.DataFrame, df: pd.DataFrame, config: dict) -> None:
    """B4: every player name links to his card (Player?name=…&id=<gsis>&league=…&team=…) when the frame
    carries gsis_id, whether or not gsis_id is a displayed column."""
    link_column(out, df, config, "player_name", "gsis_id")


def link_column(out: pd.DataFrame, df: pd.DataFrame, config: dict, col: str, id_col: str, plain: str | None = None) -> None:
    """Turn the shown column `col` into links to the player card: `Player?name=<shown text>&id=<id>&league=…&team=…`.
    `out` is `df[cols]` in the same row order, so the two align by position. A row without an id links to the
    card's search for the bare name (`plain`, else the shown text); a row with neither stays empty."""
    from .ui import PLAYER_PAGE, player_url

    def blank(v) -> bool:
        if v is None:
            return True
        try:
            if pd.isna(v):
                return True
        except (TypeError, ValueError):
            pass
        return isinstance(v, str) and v.strip() in ("", "—")

    shown, ids = out[col].to_numpy(), df[id_col].to_numpy()
    bare = df[plain].to_numpy() if plain and plain in df.columns else shown
    urls = []
    for s, i, b in zip(shown, ids, bare, strict=True):
        if not blank(i):
            urls.append(player_url(i, s if not blank(s) else i))
        elif not blank(b):
            urls.append(player_url(None, b))
        else:
            urls.append(None)
    out[col] = urls
    spec = config.get(col) or {}
    config[col] = st.column_config.LinkColumn(
        spec.get("label", "Player"), help=spec.get("help"), alignment="left",
        display_text=rf"^{PLAYER_PAGE}\?name=([^&]*)",   # shows the name (URL-decoded by the grid)
    )


def howto(*lines: str, title: str = "How to read this table") -> None:
    """A short, collapsible 'how to use this' next to a table."""
    with st.expander(title):
        st.markdown("\n".join(f"- {ln}" for ln in lines))


def glossary_rows() -> pd.DataFrame:
    rows = [(v.label, k, v.help) for k, v in COLUMNS.items() if v.help]
    df = pd.DataFrame(rows, columns=["Column", "Source field", "Meaning"]).sort_values(["Column", "Source field"])
    return df.drop_duplicates("Column", keep="first")
