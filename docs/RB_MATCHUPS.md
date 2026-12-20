# RB matchups to watch (RB-W) — the contract

Owner brief: `ISAF-RB-Matchups-to-Watch.md` + `.html` (Andrew's uploads, 2026-12-19; not in the repository). It is an
extension of a base brief, `ISAF-RB-Run-Matchups.md`, whose build (`run_matchup`, the paired offense-vs-defense table,
the **Room to run / Tough on the ground / Mixed** grade) **does not exist on any branch** as of 2026-12-20 (checked:
every `origin/claude/*` branch and `main`). So this build:

* adds the editorial layer (the weekly feature, stories, the evidence) on its own two marts;
* **does not grade run blocking** — no featured run grade, no "Room to run" story. The raw paired success / stuff table
  is shown with samples (the brief allows a raw table without the grade). When the base build lands, its grade replaces
  the `run.grade` slot (always `null` here) and the **Room to run** angle switches on;
* never changes a projection, a lineup or a My Week recommendation (research only; a test compares).

## Data (dbt, schema `analytics`)

### `mart_rb_player_game` — grain (season, week, game_id, gsis_id), regular season, completed games

Every running back game (`dim_player.position = 'RB'` at load, the player's team that game). Box score from
`fct_player_game` (official totals); play splits from `fct_play` ⋈ `fct_play_charting` (both keys).

| column | meaning |
| --- | --- |
| season, week, game_id, gsis_id, player_name, team, opponent | identity (opponent = the defense he faced) |
| carries, rushing_yards, rushing_tds, targets, receptions, receiving_yards, receiving_tds, fumbles_lost, rushing_2pt, receiving_2pt | official box score (the scoring engine's inputs; plus any column `scoring.compute_points` reads for an RB) |
| rush_success_n | his eligible carries with EPA > 0 |
| rz_touches | carries + targets snapped inside the opponent 20 |
| box_known_n, box8_n, box8_success_n, box8_yards, box7_n, box7_success_n, box7_yards | his carries by FTN box count (known = `n_defense_box` 1–11; 8+ / ≤7) |
| s_trail_carries, s_close_carries, s_lead_carries, s_trail_targets, s_close_targets, s_lead_targets | Q3–Q4 (no OT), by the offense's **pre-snap** margin: ≤ −9 / −8..+8 / ≥ +9 |

Eligible carry: `is_rush_attempt and not is_scramble and not is_kneel and not is_no_play and not is_two_point`.
Eligible dropback: `is_dropback and not is_spike and not is_no_play and not is_two_point` (sacks and scrambles in).

### `mart_rb_team_game` — grain (season, week, game_id, team), regular season, completed games

One row per team-game; offense columns describe this team's offense, `def_*` what this team's defense allowed.

| column | meaning |
| --- | --- |
| season, week, game_id, team, opponent, kickoff_at | identity |
| rb_rush_n, rb_rush_success_n, rb_rush_stuff_n, rb_rush_yards | team RB eligible carries, EPA > 0, gained ≤ 0, yards |
| dropback_n, rb_target_n | eligible dropbacks; targets to RBs |
| rb_box_known_n, rb_box8_n | team RB carries with a valid box count; 8+ |
| s_trail_rb_rush_n, s_close_rb_rush_n, s_lead_rb_rush_n, s_trail_dropback_n, s_close_dropback_n, s_lead_dropback_n, s_trail_rb_target_n, s_close_rb_target_n, s_lead_rb_target_n | Q3–Q4 script buckets (as above) |
| def_rb_rush_n, def_rb_rush_success_n, def_rb_rush_stuff_n, def_rb_rush_yards, def_rb_box_known_n, def_rb_box8_n | the same, allowed |
| def_dropback_n, def_blitz_known_n, def_blitz_n | dropbacks faced; with a valid `n_blitzers` (0–11, explicit 0 counts); with ≥ 1 |
| charted_n, latest_charting_pull | plays with a charting row; `max(charted_at)` |

Unknown is not zero: a play without a charting row is never a light box or a no-blitz play.

## The API

### `GET /api/matchups/board?position=RB&team=<roster_id>` — `rb_feature` in the envelope

Only when `position=RB` (other positions: the key is absent, the board is unchanged).

```jsonc
"rb_feature": {
  "status": "ready" | "empty" | "missing",        // missing: a mart is absent; empty: no story qualified
  "season": 2026, "week": 15, "through_week": 14, "method_version": "rbw-1", "research_only": true,
  "cutoff_utc": "…", "words": "Research only: these stories move no projection or lineup.",
  "stories": [StoryCard, …],                      // ≤ 3, different games, ranked
  "mine": [StoryCard, …],                         // `team` given: stories whose backs are on that roster (≤ 3)
  "fired": {"points_split": 4, …}, "suppressed": {"thin": 3, …}
}
StoryCard = {
  "id": "2026-15-DEN-2026_15_DEN_LV",            // season-week-offense-game: stable, public (no league / user)
  "angle": "points_split" | "trail_script" | "crowded_box" | "changing_conditions" | "role_watch",
  "angle_label": "Where the points come from",
  "game_id", "offense", "defense", "is_home", "kickoff_at",
  "lead_gsis_id": "…",
  "players": [{"gsis_id", "player_name", "headshot_url", "proj_carries", "proj_targets", "proj_points",
               "rostered_by_roster_id", "mine": bool}],
  "headline": "Watch the targets if Denver falls behind.",
  "preview": "35–40 words",
  "values": [{"key": "proj_carries", "label": "Proj. carries", "value": 13.5}, …],   // exactly three
  "fact_keys": ["role.targets_last2", …]
}
```

### `GET /api/matchups/rb/story?league=&gsis_id=&team=&source=` — the evidence (lazy)

Any RB with a game this week (a story or not). Every rate is a `Rate`:
`{"num", "den", "rate", "covered", "eligible", "games", "through_week", "status", "source"}` with `status` one of
`ready | thin | missing | stale | pending`. A `thin` rate keeps its counts and has no narrative.

```jsonc
{
  "season", "week", "game_id", "offense", "defense", "kickoff_at", "is_home", "scoring": "Full PPR",
  "as_of": "…", "method_version": "rbw-1", "research_only": true,
  "player": {"gsis_id", "player_name", "headshot_url", "proj_carries", "proj_targets", "proj_points"},
  "teammates": [{"gsis_id", "player_name", "proj_carries", "proj_targets", "proj_points", "role": "lead" | "receiving" | "other"}],
  "story": {"angle", "angle_label", "headline", "body", "watch", "risk", "fact_keys"} | null,
  "watch": {"claim", "facts": [str, str], "risk", "values": [3 × {key,label,value}]},
  "points_split": {"status", "games", "through_week", "scoring",
                   "defense": {"rush_pg", "rec_pg", "other_pg", "total_pg", "rank_total", "rank_rush", "rank_rec", "n_ranked"},
                   "league": {"rush_pg", "rec_pg", "total_pg"}, "words"},
  "script": {"line": {"spread", "total", "implied", "margin", "lean": "favored" | "close" | "underdog" | null, "words"},
             "states": [{"key": "behind" | "close" | "ahead", "label": "Behind 9+",
                         "team": Rate,                       // team RB rushes / (RB rushes + dropbacks)
                         "player_carries": Rate,             // his carries / team RB carries, his active games
                         "player_targets": Rate,             // his targets / team dropbacks, his active games
                         "words"}],
             "note"},
  "run": {"grade": null, "status", "games": {"offense": [{"week", "opponent", "n", "success_n", "stuff_n"}], "defense": [...]},
          "offense": {"success": Rate, "stuff": Rate, "ybc": Rate}, "defense": {...}, "league": {...},
          "trend": {"status", "recent": Rate, "prior": Rate, "change_pp", "words"} | null},
  "boxes": {"defense": Rate, "league": Rate, "offense": Rate,
            "player": {"status", "eight": {"n", "success": Rate, "ypc"}, "seven": {...}, "words"}},
  "pass_blitz": {"defense": Rate, "league": Rate, "words"},
  "role": {"status", "prior": {"games", "carries_pg", "targets_pg", "rz_pg"}, "last2": {...}, "flag": "targets_down" | … | null},
  "links": {"player": "/player/<gsis>", "film": "/player/<gsis>?tab=film", "game_log": "/player/<gsis>?tab=log"},
  "personal": {"team", "slot", "words"} | null      // only with an authorized `team`; never in a shared link
}
```

`yards before contact` (`ybc`) is always `missing`: no source in the warehouse carries it.

## Rules (method `rbw-1`; thresholds are display settings in `rb_matchups.RULES`)

Window: the last six **completed regular-season team games before the target week** (byes skipped), separately for
the offense and the defense; the league baseline sums every team's same window. Player role: his current team's games
in that window that he played. Counts are summed before division.

| angle | fires when |
| --- | --- |
| `points_split` — Where the points come from | opponent top third in RB points allowed per game, bottom third in rushing points, top third in receiving; ≥ 4 games; ≥ 24 ranked defenses |
| `trail_script` — What happens if they trail? | underdog by 4+; lead back projected ≤ 2 targets; team RB run rate trailing 9+ ≥ 10 pp below its close-game rate; ≥ 30 plays and 2 games in each state |
| `crowded_box` — Crowded box | defense 8+ rate top third (≥ 80 % charted); the back has ≥ 20 carries and 3 games in each split |
| `changing_conditions` — Changing conditions | 6 offense games, success shifts ≥ 8 pp between the blocks (≥ 30 carries each), and the stop rate moves the same way |
| `role_watch` — Role watch | last 2 games vs the prior games: carries ±3/g, or targets ±2/g; and the projection sits on the other side of the change |

Eligibility: a game still to play, not locked, not ruled out, a valid projection; ≥ 8 projected carries for a ground
angle, ≥ 3.5 projected targets for a receiving one. One story per offense-game, first rule that fires (the order
above). Rank by that order, then projected carries + targets, then ids. Up to three different games.
