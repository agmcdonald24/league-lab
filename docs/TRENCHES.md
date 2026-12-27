# In the Trenches (TR-1) — the contract

Owner brief: `ISAF-Trenches-Build.md` + `ISAF-In-the-Trenches.html` (Andrew's uploads, 2026-12-27; not in the
repository; the prototype's players, injuries and numbers are fictional and none of them ship). A permanent view at
Matchups → Everyone → RB that answers: **do the last few games still describe the players who will block and defend this
run game?** Research only: nothing here writes a projection, a start / sit call or a rank.

## Definitions (method `tr1.0`)

| Item | Rule |
| --- | --- |
| Window | The team's completed regular-season games before the target game, this season only, byes skipped. Line and front: last 4. Run context: last 6. Fewer early on; the count is always shown. |
| Game five | The five offensive linemen with the most offensive snaps in a game: "snap leaders", never "starters". |
| Slots (LT LG C RG RT) | From the last depth chart published before that game's kickoff. Shown only when all five fit five different listed slots in exactly one best way; otherwise the five are names without slots. |
| Continuity | Consecutive completed games, newest first, whose five are the same players as the newest game's. Stops at the first difference or at a game without snaps. "At least" when it reaches the season's first game. Same set and same slots are counted separately. |
| Projected five | The newest depth chart before kickoff: per slot the first listed player who is not confirmed out. Labelled projected. |
| Opening reference | "Week 1 snap leaders" (the team's first game): how many are in the projected five. |
| Regulars | The five linemen with the most snaps summed over the last four games. |
| Front groups | One group per defender, from his listed depth position: interior = 4-3 LDT / RDT, 3-4 NT / LDE / RDE; edge = 4-3 LDE / RDE, and 3-4 SLB / WLB whose roster position is OLB or DE. Other linebackers are off the ball; anyone unlisted falls back to the roster position (DT / NT = interior), else unclassified. "Snaps by players listed at the position", never where he lined up on a play. |
| Exposure | Σ defensive snaps in the last four team games of a group's players confirmed unavailable ÷ Σ all of the group's snaps. Questionable, doubtful and unresolved are separate, disjoint numerators over the same denominator. Special teams never count. Suppressed when under 90 % of the front's snaps are classified. |
| Confirmed unavailable | Out on the game's report, on a reserve list, suspended, on the game-day inactive list, or no longer with the team. |
| Not confirmed | Doubtful, questionable, practice squad (needs a call-up), a report not published yet. A practice absence alone never is "Out". |
| New absence | Unavailable or in question now, and he played in the team's previous game. |
| Designed rush | Rush attempt, not a scramble, kneel, nullified play or two-point try; every ball carrier. Success = EPA > 0 ÷ rushes with known EPA. Stopped = gained ≤ 0 ÷ rushes with known yards. Same definition on both sides, counts summed before division. |
| Splits | The top two backs' carries in games both played against games only one did (season to date). Shown only with two games or more on each side. |

A missing denominator is null, never 0. A report that has not been published is "pending", never "healthy".

## Status precedence

1. Game-day inactive list (weekly roster `INA`; exists only once the game was played).
2. Reserve lists and team membership of the week's roster file (`RES` / `PUP` / `NFI` / `SUS` / `EXE` / `NON`; `CUT` /
   `RET` / `TRC` or another team's roster = left the team; `DEV` = practice squad).
   A depth chart that lists him here is newer than a roster file that has him elsewhere, and wins over it.
3. The week's official report (Out / Doubtful / Questionable). Practice status is shown beside it.
4. ESPN's live feed (15 min on a game day), only an entry dated inside this game week and before kickoff. Out always
   applies. Doubtful or questionable applies unless the final report, which left him off, is newer. A less severe status
   applies only when it is newer than the official report's fetch.
5. No row: the team's report is in → "not on the report"; no row for the team → "report pending".

## API

Public, no league: identical for every manager. `snapshot_id` is a hash of the week's content; both answers carry it.

### `GET /api/matchups/trenches?season=&week=` (both optional: the week being decided)

```jsonc
{ "status": "ready" | "empty" | "missing", "notice": null, "season": 2026, "week": 16, "weeks": [1, …, 18],
  "current_week": 16, "snapshot_id": "…", "method": "tr1.0", "updated_at": "…", "research_only": true, "words": "…",
  "games": [{ "game_id", "home", "away", "kickoff_at", "state": null | "started" | "final" }],
  "rows": [{                                          // two per game, by kickoff
    "game_id", "offense", "defense", "is_home", "kickoff_at", "state",
    "backs": [{ "gsis_id", "player_name", "headshot_url", "carries", "team_rushes" }],
    "back_ids": ["…"],                                // every back on the team, work or not ("My backs" reads it)
    "fact": { "key", "words", "tone": "out" | "q" | "new" | "same" | "unknown" },      // one short change
    "changes": [{ "key", "words", "tone", "is_new": true }],                            // everything "Changes only" reads
    "has_change": true,
    "report": Report,                                 // the pair's: the worse of the two
    "coverage": { "line": "slots" | "names" | "missing", "front": "ready" | "suppressed" | "missing" } }] }
```

### `GET /api/matchups/trenches/{game_id}?offense=DEN`

404 for an unknown game; 400 when `offense` is not in it.

```jsonc
{ "season", "week", "game_id", "offense", "defense", "is_home", "kickoff_at", "state", "snapshot_id", "method", "updated_at",
  "basis": "live" | "pregame_snapshot" | "retrospective", "basis_words": "…",
  "reports": { "offense": Report, "defense": Report },
  "takeaway": [{ "words": "…", "tone": "same" | "new" | "out" | "q" | "unknown" }],     // 1–3 short factual sentences
  "line": { "status": "slots" | "names" | "missing", "reason": null | "…",
    "projected": [{ "slot": "LT" | null, "gsis_id", "player_name", "headshot_url", "availability": Availability,
                    "change": null | "new" | "returning" | "moved", "change_words": null | "…" }],
    "projected_words": "…",
    "history": [{ "week", "game_id", "opponent", "has_slots", "chart_at", "team_snaps",
                  "players": [{ "slot": "LT" | null, "gsis_id", "player_name", "offense_snaps", "projected": true }] }],  // oldest first, ≤ 4
    "continuity": { "same_five_games": 3, "at_least": false, "same_slots_games": 3 | null, "words": "…" } | null,
    "opening": { "week": 1, "retained": 4, "players": ["…"], "words": "…" } | null,
    "absent": [{ "gsis_id", "player_name", "slot", "availability", "is_new", "in_last_five", "words" }] },
  "front": { "status": "ready" | "suppressed" | "missing", "reason",
    "spots": [Defender],                               // the field row: regulars of the rotation, absent ones included (≤ 6)
    "rotation": [Defender],                            // everyone with a defensive snap in the window, by group, most snaps first
    "groups": { "interior": Group, "edge": Group },
    "coverage": { "classified_snaps", "unclassified_snaps", "words" } },
  "backs": [{ "gsis_id", "player_name", "headshot_url", "carries", "team_rushes", "carry_pct", "rz_carries", "team_rz_rushes",
              "offense_snaps", "team_snaps", "snap_pct", "games", "team_games", "availability", "returning": false, "note": null }],
  "splits": { "status": "ready" | "thin" | "missing", "words",
              "together": { "games", "weeks": [], "rows": [{ "gsis_id", "player_name", "carries", "team_rushes" }] }, "apart": { … } } | null,
  "run": { "status": "ready" | "missing",
           "offense": RunSide, "defense": RunSide, "league": RunSide, "definition": "…" },
  "sources": [{ "key", "label", "provider", "fetched_at", "note", "stale": false }],
  "definitions": [{ "term", "words" }] }

Report       = { "status": "in" | "practice_only" | "pending" | "stale", "words", "fetched_at" }
Availability = { "code": "out" | "reserve" | "suspended" | "inactive" | "left_team" | "doubtful" | "questionable" |
                         "practice_squad" | "active" | "not_listed" | "pending",
                 "label": "Out", "tone": "out" | "q" | "ok" | "unknown", "confirmed_out": true,
                 "practice": "DNP" | "Limited" | "Full" | null, "injury": "Ankle" | null, "source": "Official report",
                 "as_of": "…" | null, "words": "Out (ankle) · official report" }
Defender     = { "gsis_id", "player_name", "headshot_url", "group": "interior" | "edge", "listed": "DT", "snaps", "group_snaps",
                 "share_pct", "games", "availability", "is_new" }
Group        = { "status": "ready" | "suppressed" | "missing", "reason", "games", "weeks": [], "snaps", "out", "doubtful",
                 "questionable", "unresolved", "available",           // counts, disjoint, sum to snaps
                 "out_pct", "doubtful_pct", "questionable_pct", "unresolved_pct", "available_pct", "words" }
RunSide      = { "team", "games", "weeks": [], "attempts", "epa_known", "success_n", "success_pct", "yards_known",
                 "stuff_n", "stuff_pct" }
```

### `GET /api/matchups/trenches/mine?league=&team=` — the roster overlay, its own request

`{ "league", "team", "players": [{ "gsis_id", "slot": "starter" | "bench" | "ir" | "taxi" }] }`. By id, bench, IR and
taxi included and named. Never mixed into the public answers.

## URL

`/matchups?view=everyone&bpos=RB&panel=trenches&tw=16&tg={game_id}&offense=DEN`, plus the view's own filters `tq`
(search), `tmine=1`, `tchg=1`. The board's `q game tone bshow bsort boff` are never touched. Game, week and offense
choices push history; typing replaces.


## The record

`league-lab trenches-record` (a soft nightly step) keeps, for the first week with a game to play:

* `ops.trench_snapshots`: each unplayed game and direction as the view showed it, rewritten until that game's kickoff and
  never after. Once the game has started the API answers from it (`basis: pregame_snapshot`, `saved_at`); without a copy it
  rebuilds the game from the week's own files and says so (`retrospective`).
* `ops.trench_status_log`: one row each time a player's availability changed, with the source and the source's own time.
  It starts 2026-12-27. Earlier weeks have no such history, so they can support a retrospective, not a pregame study.

Both are state and record tables in `scripts/nightly.sh`. The nightly runs every morning and again on game days after the
inactives (HOSTING.md § 5: Sunday 11:52, 15:37 and 18:52, Monday and Thursday 18:52, New York time). Between runs the API
lays ESPN's feed over the reports at request time. Each source fails alone: without ESPN the official report stands,
without a report the players are pending, without a chart the line is names.

## Sources

| Field | Provider, table | Refresh | From | Terms | When it is missing |
| --- | --- | --- | --- | --- | --- |
| Slots, listed front | Depth charts (nflverse), `raw.nfl_depth_charts` | nightly; the source publishes daily | 2025-08 (dated charts) | nflverse data, CC BY 4.0 | names without spots |
| Snaps | Pro Football Reference via nflverse, `stg_nflverse__snap_counts` | nightly, after the game | 2025 here | as above | no continuity, no shares |
| Designations, practice | Official report via nflverse, `raw.nfl_injuries` | nightly | 2025 here | as above | "report pending" |
| Reserve lists, team, inactives | Weekly rosters via nflverse, `int_player_week_team` | nightly; inactives once played | 2025 here | as above | the report alone |
| Game-day status | ESPN's injury feed, `league_lab.injury_feed` | at request, 15 min on a game day | live only | unofficial endpoint, already used by the site | the official report stands |
| Runs, EPA | nflverse play-by-play, `fct_play` | nightly, after the game | 2025 here | as above | "Unavailable" |

## Coverage and checks

`docs/trenches/COVERAGE.md` (team by week, labels by team) and `coverage.csv` come from `scripts/trench_coverage.py`;
`dbt/analyses/trench_defense_mapping.sql` is the brief's mapping query. A real answer is `docs/trenches/sample-detail.json`.

Named cases: Minnesota 2025 Week 5 (the old measure's three linemen and 1.8703 reproduce; Jackson, Jurgens and O'Neill are
each Out on the official report), a bye (Minnesota, Week 7 reads Weeks 2 to 5), a trade (Quinnen Williams, Jets, Week 10), a
late scratch (Tristan Wirfs, Week 14), a game injury (Minnesota's center, Week 4): `api/tests/test_trenches.py`.

## Known gaps

* **The projected five is a projection.** Graded with each game's final report and inactive list, it had all five snap
  leaders right in 64.5 % of 2025's team-games and 77.0 % of 2026's. Midweek it does worse (60.4 % and 71.0 % on the
  reports without the inactive list).
* **Snap leaders are not starters.** A lineman hurt early can be missing from a game's five.
* **Groups are listed positions.** No source here says where a defender lined up on a play.
* **A healthy scratch is seen late.** The league's inactive list reaches this warehouse after the game. Before it, a scratch
  shows only if ESPN's feed carries it.
* **The official report has no time of its own** in the source, only when this site read it.
* **Practice squad players** stay unresolved until they are elevated.
* **No effect on scoring is claimed or measured.** Any use in a projection needs a walk-forward test on the pregame copies.
