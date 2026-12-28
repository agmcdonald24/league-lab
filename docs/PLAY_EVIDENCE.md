# Play evidence (MX-2, MX-3): the contract

Owner brief: `ISAF-Matchup-Evidence.md` §3–4 (2026-12-27; not in the repository). Plan and task table:
`docs/MATCHUP_EVIDENCE.md`. This file is what MX-2 (one play event model) and MX-3 (the play log's six questions) build:
models, columns, API answers, and the limit each output prints. Method `px1.0`. **Research only**: no projection, lineup
call, tone or rank reads any of it (a test greps the projection modules, as for MX-1 and TR-1).

What it never produces: a sack charged to a blocker, or a receiver assigned to a cornerback. Public play-by-play names
who was *credited* with an event. It does not say who was beaten or who was covering.

## What the data looked like (local warehouse, 2023–2026, 2026-12-28)

| Check | 2023 | 2024 | 2025 | 2026 |
| --- | ---: | ---: | ---: | ---: |
| Sack plays | 1,459 | 1,392 | 1,352 | 1,155 |
| Sack plays with nobody credited | 11 | 10 | 9 | 9 |
| Plays with half sacks | 179 | 144 | 159 | 147 |
| QB-hit plays (`qb_hit = 1`) | 3,159 | 3,005 | 3,040 | 2,682 |
| QB-hit plays without a player id | 0 | 0 | 0 | 0 |
| Sack plays that are also QB-hit plays | 1,377 | 1,317 | 1,271 | 1,092 |
| Plays with a credited pass defense | 2,382 | 2,282 | 2,396 | 2,098 |
| Interceptions (all carry a pass-defense credit) | 443 | 405 | 406 | 362 |
| Interceptions where the first pass-defense credit is another player (a tip) | 79 | 55 | 64 | 61 |
| Credited pass defense, no named target | 25 | 15 | 12 | 16 |
| Incompletions with nobody credited | 4,445 | 4,162 | 4,224 | 3,530 |
| Nullified plays carrying any credit | 0 | 0 | 0 | 0 |
| Regular-season dropbacks | 20,775 | 20,215 | 19,830 | 17,553 |
| … with an FTN row | 20,775 | 20,215 | 19,830 | 16,773 |
| Sacks with no FTN row | 0 | 0 | 0 | 62 |
| FTN QB-fault sacks | 454 | 479 | 445 | 168 |
| Charted dropbacks with a blitz and four or fewer rushers | 847 | 1,050 | 1,041 | 4 |

Read from that: a sack is nearly always also a recorded QB hit, so "hits plus sacks" double counts and the rate must
count **distinct plays**. FTN lags the play-by-play inside a season (780 uncharted dropbacks in 2026), so every charted
rate carries its charted-play count. FTN's blitz and QB-fault coding moved between 2025 and 2026 (4 blitzes with four or
fewer rushers against about 1,000 a season before; QB-fault sacks at well under half the earlier rate), so **nothing is
compared across seasons**: every comparison is against the league in the same season and weeks.

## As built (differences from the first draft of this file)

* A dropback is `fct_play.is_dropback`, which leaves out two-point tries: 17,474 in 2026's regular season (16,696 with
  FTN's rusher count), not the raw 17,553 of the table above.
* `sacks_uncharted` counts a sack with no FTN row **or** an FTN row whose flag is null (68 in 2026: 62 + 6).
  `sacks_charted` is "carries the flag". `mart_play_evidence_coverage.sack_plays_ftn` is "has an FTN row".
* A sack nobody is credited with has `credit = 1.0` and a null player, so credit sums to 1.0 on every sack play.
* `is_deep` is false on a dropback that is not a target, null only on a target with unknown air yards.
* `fct_play` also gains `source_fetched_at` and the seven ids. `direction = 'unknown'` includes a side with no gap.
* The API: both answers carry `notice` (a string while the marts are not on this copy, else null). `outcome` is never
  `"scramble"` (the play log has no such flag) and can be null. A rusher's `sacks` and `sack_credit` move in halves.
  `attempts` includes unlocated runs. Every receiver event has `vs_defense` true or false. `through` and
  `charted_through` are the newest weeks inside the window. `receiver.targets` is read from `fct_player_game`.
  Thresholds: METRICS § "Play evidence".
* A rusher count of 0 in FTN's file is "not counted" (some are sacks): no `rush_bucket`, not a charted dropback.
* Rusher rows carry `pfr_games`: the games PFR has charted for him, which its totals cover. The pass-rush `limit` says the
  blitz split repeats the five-or-more row when the league's two rows are within 1 % of each other (2026).
* The new sections sit under both columns of the trench report (the direction strip needs the width).

## Models (dbt)

`stg_nflverse__pbp` gains `sack_player_id`, `half_sack_1_player_id`, `half_sack_2_player_id`, `qb_hit_1_player_id`,
`qb_hit_2_player_id`, `pass_defense_1_player_id`, `pass_defense_2_player_id` and the flag `qb_hit`. `fct_play` gains
`is_qb_hit` (`qb_hit` on a play that is not nullified). The raw columns come from `PBP_CORE_COLUMNS`
(`ingest/nflverse.py`); a file already loaded is loaded again when the column list changed (`_columns_changed`).

### `bridge_play_defender` — the defense's credited roles

One row per `(game_id, play_id, role, slot)`. Offense actors stay in `bridge_play_actor`.

| Column | Meaning |
| --- | --- |
| `game_id, play_id, season, season_type, week` | the play |
| `team` | the defense (`defteam`) |
| `role` | `sack` (one player, full credit), `half_sack`, `qb_hit`, `pass_defense`, `interception` |
| `slot` | 1 or 2: the play-by-play's own order |
| `gsis_id` | the credited player; **null** on a sack play with nobody credited (one `sack` row, slot 1) |
| `credit` | 1.0, or 0.5 for `half_sack` |
| `is_no_play` | from `fct_play`; a nullified play's rows are kept and never counted |

A player can hold two roles on a play (a sack and its QB hit; a pass defense and its interception): two rows. Tests:
unique `(game_id, play_id, role, slot)`; for a non-null player unique `(game_id, play_id, role, gsis_id)`;
`credit` per sack play sums to 1.0 or the player is null.

### `fct_pass_play_evidence` — one row per dropback

Grain `(game_id, play_id)`, every `fct_play.is_dropback` play (regular season and postseason; nullified plays are not
dropbacks and are counted apart in the coverage report). Left join FTN.

`game_id, play_id, season, season_type, week, game_date, posteam, defteam, qtr, clock, down, ydstogo, description,
qb_player_id, receiver_player_id, is_sack, is_qb_hit, is_hit_or_sack, is_scramble, is_target, is_complete,
is_interception, air_yards, yards_gained, pass_location, cpoe, epa, is_deep, is_explosive, n_sack_credits,
n_qb_hit_credits, n_pass_defense_credits, has_ftn, n_pass_rushers, n_blitzers, rush_bucket, is_blitz, qb_fault,
is_play_action, is_screen_pass, is_qb_out_of_pocket, is_throw_away, is_catchable_ball, is_contested_ball, is_drop,
is_motion, read_thrown, charted_at, source_fetched_at`

* `is_hit_or_sack` = sack or recorded QB hit: one play, however many defenders were credited.
* `is_deep` = target with `air_yards >= 20`; null when air yards are unknown. `is_explosive` = completion gaining 20 or more.
* `rush_bucket` = `three_or_fewer` | `four` | `five_plus`; null when there is no FTN row or no rusher count.
* `is_blitz` = `n_blitzers > 0`; null when uncharted. Independent of `rush_bucket` (a blitz can still send four).
* `qb_fault` = `qb_fault` | `not_flagged` | `uncharted` on a sack; `not_applicable` on anything else. Three states, never a boolean.
* FTN's booleans are null when `has_ftn` is false (unknown is not false).

### Team-game marts (denominators are plays of the same games; never a sum of player rows)

**`mart_pass_rush_game`**, grain `(game_id, posteam)`; `defteam, season, season_type, week`:
`dropbacks, sack_plays, qb_hit_plays, hit_or_sack_plays, charted_dropbacks` (FTN row with a rusher count), then for each
of `r3` (three or fewer), `r4`, `r5` (five or more), `blitz`, `no_blitz`: `<k>_dropbacks, <k>_hit_or_sack_plays,
<k>_sack_plays`; and `sacks_charted, sacks_qb_fault, sacks_uncharted` (`sack_plays = sacks_charted + sacks_uncharted`).

**`mart_run_direction_game`**, grain `(game_id, posteam, rusher_player_id, run_location, run_gap)`; designed rushes by
TR-1's definition (rush attempt, not a scramble, kneel, nullified play or two-point try), every ball carrier:
`defteam, season, season_type, week, rusher_position, direction` (`left_end` … `right_end`, `middle`, `unknown`),
`attempts, epa_known, epa_positive, yards_known, stopped, yards`. `run_location` / `run_gap` null → `'unknown'` in the key.

**`mart_pass_defense_deep_game`**, grain `(game_id, defteam, pass_location)` (`left`, `middle`, `right`, `unknown`):
`posteam, season, season_type, week, targets, air_known, deep_targets, deep_completions, deep_cpoe_sum, deep_cpoe_n,
completions, explosive_completions`.

### Player and play marts

**`mart_defender_pressure_game`**, grain `(gsis_id, game_id)`: `season, season_type, week, team, opponent,
player_name, position`, PFR's `pfr_pressures, pfr_hurries, pfr_qb_hits, pfr_sacks, pfr_times_blitzed` (null where PFR has
no row) and the play-by-play's `sack_credit` (halves are 0.5), `sack_plays, qb_hit_plays, pass_defense_plays,
interception_plays`, `defense_snaps` (PFR snap counts; null when missing), `has_pfr`. PFR ids go through
`int_pfr_gsis_map`. No pressure rate: nobody publishes pass-rush snaps.

**`mart_defender_play_log`**, grain `(game_id, play_id, role, slot)` for credited plays that are not nullified:
`season, season_type, week, game_date, offense, defense, qtr, clock, down, ydstogo, description, role, slot, credit,
defender_id, defender_name, defender_position, target_id, target_name, target_position, qb_id, qb_name, is_complete,
is_interception, is_sack, air_yards, pass_location, yards_gained, has_ftn, n_pass_rushers, n_blitzers, qb_fault,
is_contested_ball, is_catchable_ball, source_fetched_at`.
Sack plays with nobody credited keep their row (`defender_id` null). Names come from `dim_player` by id.

**`mart_cb_rankings`** gains `pass_defenses` (plays with a pass-defense credit in the window's own games) and
`interceptions_credited` (the play-by-play's, beside PFR's `interceptions`).

**`mart_play_evidence_coverage`**, grain `(season, season_type, week)`: `games, plays, no_plays, no_plays_with_penalty,
dropbacks, dropbacks_ftn, dropbacks_rushers_known, sack_plays, sack_plays_uncredited, sack_plays_ftn, qb_hit_plays,
pass_defense_plays, interception_plays, targets, targets_air_known, designed_rushes, designed_rushes_located,
pfr_defender_rows, pbp_fetched_at, ftn_charted_at`. The coverage report by source and week.

### Regression cases (dbt unit tests on `bridge_play_defender`, `fct_pass_play_evidence`, `mart_defender_play_log`)

Two half sacks; a defender with two roles on one play; a tipped interception; an incompletion with nobody credited; a
dropback with no FTN row; a corrected play (a nullified row keeps `is_no_play` and is in no count). None has a column
that charges a blocker or assigns a receiver to a defender: the models have no such column.

## Windows

Every answer is for a target `(season, week)` and reads **completed regular-season games of that season before that
week** (no lookahead; byes skipped). The league row is every team over the same weeks. `games` and `weeks` are always
sent. A team with no games yet: `status: "missing"`.

## API

Public, no league, the same for every manager. Both are their own requests, so the board and the trench answers stay
as they are; each is `null`-safe section by section (`status: "ready" | "thin" | "missing"`).

### `GET /api/matchups/evidence/trenches/{game_id}?offense=DEN`

404 unknown game, 400 when `offense` is not in it (as the trench detail).

```jsonc
{ "version": "px1.0", "season": 2026, "week": 17, "game_id": "…", "offense": "DEN", "defense": "KC", "research_only": true,
  "through": { "season": 2026, "week": 16 } | null,                 // newest play-by-play week loaded
  "charted_through": { "season": 2026, "week": 15 } | null,         // newest FTN week loaded
  "pass_rush": {                                                    // Q1: is the defense getting home with four?
    "status", "team": "KC", "games": 14, "weeks": [1, …],
    "dropbacks": 520, "charted_dropbacks": 498,
    "by_rushers": [RushRow],   // keys "four", "five_plus", "three_or_fewer", in that order
    "by_blitz":   [RushRow],   // keys "blitz", "no_blitz"
    "league": { "by_rushers": [RushRow], "by_blitz": [RushRow], "dropbacks", "charted_dropbacks" },
    "words": "…" | null,       // one factual sentence, or null when thin
    "limit": "…" },
  "protection": {                                                   // the same table for the offense's own dropbacks, + Q3
    "status", "team": "DEN", "games", "weeks", "dropbacks", "charted_dropbacks",
    "by_rushers": [RushRow], "by_blitz": [RushRow], "league": { … },
    "qb_fault": { "sacks": 30, "charted": 27, "qb_fault": 6, "not_flagged": 21, "uncharted": 3,
                  "league": { "sacks", "charted", "qb_fault", "not_flagged", "uncharted" }, "words", "limit" },
    "sacks": [Event],          // the offense's sacks taken, newest first, ≤ 40
    "limit": "…" },
  "rushers": {                                                      // Q2: is one rusher driving it?
    "status", "team": "KC", "games", "weeks",
    "team_sack_plays": 38, "team_hit_or_sack_plays": 96,
    "rows": [{ "gsis_id", "name", "headshot_url", "position", "games",
               "pressures", "hurries", "qb_hits", "sacks",          // PFR's; null where PFR has no row for him
               "sack_credit", "qb_hit_plays",                        // the play-by-play's credits
               "by_game": [{ "week", "opponent", "pressures", "hurries", "qb_hits", "sacks", "sack_credit", "qb_hit_plays", "snaps" }] }],  // ≤ 12 rows, by pressures then credits
    "events": [Event],         // the defense's sacks and QB hits, newest first, ≤ 60
    "limit": "…" },
  "run_direction": {                                                // Q4: where can this back run?
    "status", "games": { "offense": 14, "defense": 14 },
    "directions": [{ "key": "left_end" | "left_tackle" | "left_guard" | "middle" | "right_guard" | "right_tackle" | "right_end", "label": "Left end" }],
    "backs":   [{ "gsis_id", "name", "headshot_url", "attempts", "cells": [RunCell] }],   // RB / FB with a designed run, ≤ 4, most attempts first
    "offense": { "team", "attempts", "cells": [RunCell] },            // every ball carrier
    "defense": { "team", "attempts", "cells": [RunCell] },            // what this defense allowed
    "league":  { "attempts", "cells": [RunCell] },
    "unlocated": { "offense": 3, "defense": 5 },                      // designed rushes with no recorded direction
    "limit": "…" },
  "definitions": [{ "term", "words" }],
  "sources": [{ "key", "label", "provider", "note" }] }

RushRow = { "key", "label", "dropbacks": 300, "hit_or_sack_plays": 60, "sack_plays": 20,
            "rate_pct": 20.0 | null,          // hit_or_sack_plays ÷ dropbacks × 100; null under 20 dropbacks
            "sack_pct": 6.7 | null }
RunCell = { "key", "attempts": 22, "success_n": 9, "success_pct": 40.9 | null,     // EPA > 0 ÷ rushes with known EPA; null under 5
            "stopped_n": 4, "stopped_pct": 18.2 | null, "yards_per_carry": 4.1 | null }
Event   = { "game_id", "play_id", "season", "week", "date", "offense", "defense", "qtr", "clock", "down", "ydstogo",
            "kind": "sack" | "qb_hit" | "pass_defense" | "interception",
            "text": "…",                                              // the play-by-play's own description
            "defenders": [{ "gsis_id" | null, "name" | null, "role": "sack" | "half_sack" | "qb_hit" | "pass_defense" | "interception", "credit": 1.0 }],
            "target": { "gsis_id", "name", "position" } | null,
            "qb": { "gsis_id", "name" } | null,
            "outcome": "sack" | "incomplete" | "intercepted" | "complete" | "scramble" | null,
            "air_yards": 14 | null,
            "charted": { "rushers": 4 | null, "blitzers": 0 | null, "contested": true | false | null } | null,   // null: no FTN row yet
            "qb_fault": "qb_fault" | "not_flagged" | "uncharted" | null }                                          // sacks only
```

An event is one play: every credited defender on it is in `defenders`. `kind` is the play's strongest event
(`sack` > `interception` > `pass_defense` > `qb_hit`).

### `GET /api/matchups/evidence/coverage?season=&week=&defense=KC&receiver={gsis}&corners={gsis,gsis}`

`season` and `week` default to the week being decided. `defense` is required; `receiver` and `corners` (≤ 8) optional.

```jsonc
{ "version": "px1.0", "season", "week", "defense": "KC", "research_only": true, "through", "charted_through",
  "deep": {                                                         // Q6: is the pass defense vulnerable deep?
    "status", "team": "KC", "games", "weeks",
    "targets": 480, "air_known": 478, "deep_targets": 52, "deep_rate_pct": 10.9 | null,
    "deep_completions": 20, "deep_completion_pct": 38.5 | null, "deep_cpoe": 3.1 | null, "deep_cpoe_n": 50,
    "explosive_completions": 44, "explosive_per_game": 3.1 | null,
    "by_direction": [{ "key": "left" | "middle" | "right", "label", "deep_targets", "deep_completions", "explosive_completions" }],
    "league": { "targets", "air_known", "deep_targets", "deep_rate_pct", "deep_completions", "deep_completion_pct", "deep_cpoe", "deep_cpoe_n",
                "explosive_completions", "explosive_per_game" },
    "words", "limit": "…" },
  "receiver": {                                                     // Q5: did a defender disrupt this receiver's target?
    "status", "gsis_id", "name", "targets": 120,                    // his targets this season before the week
    "disrupted": 9,                                                 // of them, plays with a credited pass defense or interception
    "events": [Event],                                              // newest first, ≤ 30; `vs_defense: true` on plays against `defense`
    "limit": "…" } | null,
  "corners": { "<gsis_id>": { "gsis_id", "name", "pass_defense_plays": 8, "interception_plays": 2, "events": [Event] } },   // this season before the week, ≤ 30 each
  "definitions": [{ "term", "words" }],
  "sources": [{ "key", "label", "provider", "note" }] }
```

### `corner_evidence` (MX-1's block) — one change

`throws.pass_defenses` is the mart's `pass_defenses` for the window (an integer, 0 included) and stays `null` on a
copy whose mart does not have the column yet. Version `cbx1.1`.

## The limits, printed with each output

| Output | Limit line |
| --- | --- |
| Pass rush by rushers | A blitz can still send four, so the two splits are separate. A recorded hit is only one kind of pressure. A play with a hit and a sack counts once. |
| Rushers | Pressures can be credited to more than one player on a play, so they do not add up to the team's. No rate per rush: pass-rush snaps are not published. |
| QB fault | Only charted sacks carry the flag. A sack without it is not the line's: nobody published whose it was. |
| Run direction | The recorded direction is where the run went, which can differ from where it was designed to go. It grades no lineman. |
| Disrupted targets | The credited defender may have tipped the ball or arrived in help; he is not shown as the man covering. These are his credited plays, not a count of every throw his way. |
| Deep ball | Team numbers, not any one defender's. An incompletion says nothing about why the throw missed. |

FTN Data via nflverse (CC BY-SA 4.0) is credited in `sources`, as is Pro-Football-Reference via nflverse and nflverse
play-by-play.

## Where it shows

* **In the Trenches** detail (`?panel=trenches`): three sections after the run context, each loaded by the one evidence
  request and each with its limit: "Pass rush" (Q1 + Q2 with the play log), "Protection" (the offense's side + Q3),
  "Run direction" (Q4).
* **WR vs CB**: in the corner's sheet, "Passes broken up" is a number and "His credited plays" lists them; on a
  receiver's matchup, "Deep ball against this defense" (Q6) and "Targets a defender got a hand on" (Q5).

No new navigation entry. Phone 390 px and desktop.
