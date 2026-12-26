# College Film Room and prospect game logs (DY-11) — the contract

Status: contract, 2026-12-19. Built by four workers against this file (pipeline data, film matching, API, web).
The owner's brief ("ISAF · College Film Room and prospect game logs") and its HTML preview are uploads, not in the
repository. NFL film, league scoring and league navigation do not change. Film publishing stays fully automatic
(reviewer `auto`, kill switch `LEAGUE_LAB_FILM_AUTO`); there is no approval step.

## What was checked before this contract (2026-12-19)

* **Source**: `sportsdataverse/cfbfastR-cfb-data` (CC BY 4.0, the same family as the seed's cfbfastR-data), files
  committed in the repository and served by raw.githubusercontent.com:
  * `cfb/cfb_schedules/parquet/cfb_schedules_{season}.parquet` — every game of every division, **including upcoming**
    (`completed` false), `season_type` regular|postseason, `playoff_round_name`, `playoff_bowl_name`, `notes`,
    `neutral_site`, `start_date` (ISO UTC), `home_id/away_id` (ESPN team ids), `home_team/away_team` (school),
    `home_points/away_points`. 2026: 3,850 games. Every ESPN-box game id is present.
  * `cfb/player_box/parquet/player_box_{season}.parquet` — one row per athlete × category × game. **Columns are
    camelCase, not what DATASETS.md says** (`receptions`, `receivingYards`, `receivingTouchdowns`, `longReception`,
    `rushingAttempts`, `rushingYards`, `rushingTouchdowns`, `longRushing`, `completions/passingAttempts` ("9/13"),
    `passingYards`, `passingTouchdowns`, `interceptions` — shared with the defensive interceptions category: read it only
    on `category = 'passing'`). All values are strings; `athlete_id`, `team_id`, `game_id` are integers. No targets.
  * `cfb/game_rosters/parquet/game_rosters_{season}.parquet` (~11 MB) — one row per rostered athlete per game with
    `team_id`. `did_not_play` is **false on all 214,432 rows of 2025**: it can never establish a DNP. Roster membership
    gives the school at game time, never participation.
  * `cfb/schedules/parquet/cfb_schedule_{season}.parquet` (ESPN-native, completed games only) is not needed.
* **Jeremiah Smith (athlete 5079720), 2025, from these files**: 14 Ohio State dates, 13 games with a receiving row,
  87 receptions, 1,243 yards, 12 TD; Rutgers (Nov 22) has no box row; Washington 8/81/1; Minnesota 7/67/2. This matches
  CFBStats exactly. 2026: 12 games, 94/1,572/20 through Nov 28.
* Dates: `start_date` is UTC. The game date shown is the **America/New_York** local date (the Miami game is
  2026-01-01T00:30Z → Dec 31; Indiana Dec 6; UCLA Nov 15).
* College season ≠ class year ≠ calendar year: the Jan 1 bowl belongs to season 2025. Class year = season + 1 for the
  board's own season, but a prospect has rows for every season he played.
* Production today: Smith's Film Room has 10 uploads, nine marked "unidentified" (no `game_id`, no `opponent`) and the
  2025 CFB ON FOX season reel (`MhacadRYgpQ`) is the only `scope = season` row. Three 2026 uploads are titled
  "Condensed Game" (team broadcasts).

## 1 · Pipeline data (owner: pipeline worker)

New module `src/league_lab/college_games.py`, loader `scripts/college_games_load.py`, schema in
`scripts/hosted_prospects.sql` (the `prospects` schema is never dropped by the sync). Run by
`scripts/sync_to_hosted.sh` right after `scripts/prospects_seed.py`, **before** `scripts/film_scan.py` (the scan resolves
clips against these tables). Seasons loaded: every season a board row's athlete could have played that the source
has — at least the board's own season and the one before (2025 and 2026 today). Download into the cache, reuse a
copy younger than 24 h during the season; on any download or parse failure keep the last valid rows (never delete a
season's rows because a file failed). Upsert by stable ids; rerun every night so late stat corrections land.

Tables (all `text` ids, ESPN):

```
prospects.college_game        -- one row per game (all divisions)
  game_id text pk, season int, week int, season_type text ('regular'|'postseason'), phase text ('regular'|'post'),
  kickoff_at timestamptz, game_date date (America/New_York), neutral bool, completed bool, status text,
  home_id text, home_school text, away_id text, away_school text, home_points int, away_points int,
  round_words text,                 -- 'CFP First Round', 'Rose Bowl', 'Big Ten Championship' when known, else null
  updated_at timestamptz
prospects.college_player_game  -- one row per athlete per game with a box row (categories combined once)
  game_id, athlete_id, season, team_id, pass_cmp, pass_att, pass_yds, pass_td, pass_int,
  rush_att, rush_yds, rush_td, rush_long, rec, rec_yds, rec_td, rec_long, targets (always null today),
  updated_at; pk (game_id, athlete_id)
prospects.college_roster_game  -- the school at game time; only athletes on prospects.board (any class)
  game_id, athlete_id, season, team_id; pk (game_id, athlete_id)
prospects.college_ingest       -- run log: season, file, rows, ok, words, ran_at
```

Read-only view for the app, **`prospects.game_log`**: one row per (board class_year, athlete_id, season, game_id) for
every game of every team the athlete was on that season (roster rows; else the team of his box rows), left-joined to
his box row:

```
class_year, athlete_id, season, game_id, week, phase, round_words, kickoff_at, game_date,
team_id, school, opponent_id, opponent, home_away ('home'|'away'|'neutral'),
team_points, opp_points, result ('W'|'L'|'T'|null), completed,
status ('played'|'no_stats'|'upcoming'|'dnp'),   -- dnp only from a source that says so: none today
pass_cmp ... rec_long, targets                   -- null when no box row; 0 is a real zero
```

`status`: completed with a box row → `played`; completed without → `no_stats` (participation unknown: shown as "No stat
line", never as a zero and never as DNP); not completed → `upcoming`. Grant SELECT on `prospects.game_log` to the app
role (as the existing grants do). Validate in tests against the Smith 2025 numbers above (from a committed fixture
excerpt, not hardcoded in the module). Report row counts per season in the loader's last line.

`src/league_lab/college_games.py` also exports `normalize_school(name) -> str` (lowercase, strip mascots via the
schedule's school names, `st.`/`state`, `(fl)`/`(oh)` parentheses kept as part of the key, `&`→`and`) used by the scan.

## 2 · Film classification and matching (owner: film worker)

Files: `src/league_lab/film.py`, `scripts/film_scan.py`, `scripts/hosted_film.sql`, `scripts/film_report.py`,
`tests/test_dy8*`/new `tests/test_dy11_*`.

`film.review` gains (additive):

```
clip_kind     text  check in ('season_reel','partial_season','player_game','condensed_game','unresolved')
match_reason  text  -- 'unique: opponent michigan, season 2026, school ohio state' | 'rematch: date 2025-12-06' | ...
matched_at    timestamptz
game_date     date  (exists)
```

* **clip_kind** from the title/description words (the uploader's words, never a fact): full-season highlights
  (`season highlights`, `<year> highlights` without an opponent, `full season`) → `season_reel`; `season so far`,
  `midseason`, `first half of`, `through week N` → `partial_season`; one opponent named and the player named →
  `player_game`; `condensed game`, `full game`, `game highlights` naming both teams with no player-specific
  coverage → `condensed_game` (a title mentioning a player in a whole-team broadcast is still `condensed_game`);
  anything else, or an opponent that does not resolve → `unresolved`.
* **Playing season**: from the title's season year, else the upload date against the college calendar (an upload
  Aug–Jan belongs to that season; Feb–Jul to the season before). A "2027 draft prospect" / "2027 NFL Draft" year is a
  **class year and never the playing season** (existing rule for college reels: such rows stay pending — keep it; and
  never use that number as `season`).
* **Game resolution** (`player_game` and `condensed_game`): the athlete's team(s) that season from
  `prospects.game_log`, the normalized opponent from the title, the playing season → exactly one schedule row, or for a
  rematch (same opponent twice: conference championship, playoff) corroboration by date (upload within 3 days after a
  game), week, phase or round words. Store `game_id`, `opponent` (the schedule's school), `week`, `phase`,
  `game_date`, `team`, `scope = 'game'`, `match_reason`, `matched_at`. No unique match → `clip_kind = 'unresolved'`,
  `game_id` null, the title kept (shown under Other film). Never by player name alone (rule 3): the athlete id comes
  from the existing review proposal.
* **Backfill**: every scan re-resolves every college row whose `game_id` is null or whose `matched_at` is older than
  the schedule's newest `updated_at` (so clips retry automatically when the schedule changes), and reclassifies
  historical rows (`condensed_game` included). Never changes a human decision (reviewer ≠ 'auto' keeps its link).
* **Coverage claims**: `every_target`, `every_touch`, … stay only when the uploader's words say so (existing rule). A
  season reel's coverage is `highlights`.
* **Scan**: extend the nightly channel scan and search to look for `"<name> <school> <season> season highlights"`
  and single-game cuts; prioritise missing season reels for the top 50 of the consensus board, then newly completed
  games (`prospects.game_log` completed in the last 8 days without film), within the current quota. Never call YouTube
  at page render. Log per season: new reels, matched games, condensed games, unmatched uploads, restricted embeds.
* `film.published_prospect` appends `clip_kind`, `match_reason`, `game_date`, `team` (append at the end; the API reads
  columns by name). `film.pin_check` gains `clip_kind` (the hydrated pin's classification) and `published_pin`
  appends it.
* `scripts/film_report.py`: coverage for the top 50 and the full board separately — prospects with season reels,
  prospects with individual game film, exact game matches, unresolved clips, condensed games, stat discrepancies
  (season totals in `prospects.board` vs sums of `college_player_game`, box-score lines only), indexed vs playback-tested videos.

### § 2 as built (film worker, 2026-12-19)

* Columns: `film.review.clip_kind`, `match_reason` (≤ 500), `matched_at`; `film.pin_check.clip_kind` (same check);
  `film.published_prospect` ends `…, angle, tags, clip_kind, match_reason, game_date, team`; `film.published_pin` ends
  `…, embed, clip_kind`; `film.inbox` appends `clip_kind, match_reason, matched_at`; `film.search_log.kind` gains
  `prospect_reel`, `prospect_game` (the old `prospect` search is replaced by them).
* Rules: `league_lab.film.classify` (title → kind, season, coverage, matchup, week, round words, draft year),
  `resolve_college_game` (schedule rows → one game or the reason), `apply_college` (the proposal's hints),
  `college_season` (Aug–Jan that season, Feb–Jul the one before, the date in the East). "Every play" is `every_snap`.
  A draft-class year is dropped from `hints()` too. Rematches: round words, week, the only game played by the upload,
  or an upload ≤ 3 days after exactly one game. A title year with no such game is tried as the season before's
  postseason ("2026 Cotton Bowl" → season 2025).
* Auto-approval: a college clip whose season comes only from the upload date is published only when it is a season
  reel / part of a season or the schedule resolved its game; a title whose only year is a draft class's stays pending.
* The trigger `film.review_touch` leaves `reviewer` alone when the transaction set `film.writer = 'scan'` (the scan's
  re-linking of its own `auto` rows); any other edit still stamps the editor.
* A milestone year ("2,000 yards", "since 1995") is not a season: a title year is his season only when it is
  at most seven years before the upload. A reel approved by `auto` on a season its title does not name goes back to pending.
* `film.normalize_school` is the same key as `league_lab.college_games.normalize_school` without its `schools`
  argument (kept in film.py so the film rules import without the pipeline module; one copy at merge).
* Backfill (`film_scan.reconcile_college`, every scan): scan-owned rows (pending with no reviewer, or approved by
  `auto`) with no classification, no game, no `matched_at` or one older than `max(prospects.college_game.updated_at)`;
  a person's row only gets a classification when it has none. Without `prospects.game_log` only unclassified rows are
  touched (game clips: `unresolved`, reason "no schedule (prospects.game_log) yet").
* Search: one season-reel search a prospect a run ("<name> <school> <season> season highlights", newest missing
  played season first, a season from 15 November on), then the targets' `played` games of the last 8 days with no
  published `player_game` film ("<name> vs <opponent> <season>", every 2 days at most).

## 3 · API (owner: API worker)

Files: `api/league_lab_api/prospects.py`, new `api/league_lab_api/college_log.py`, `film_items.py`, `film_groups.py`,
`film_api.py`, `public/spa.py` if a path is added, `api/tests/`, the recorded `web/fixtures/prospect*.json` and new
`web/fixtures/college_log*.json`. Read Postgres only. The schedule must work if film fails and vice versa.

FilmItem gains `clip_kind`, `match_reason`, `game_date` (null when absent). A college item's `section`: `season` for
`season_reel`/`partial_season`, `game` for `player_game`, `condensed` for `condensed_game`, `other` for `unresolved`.

**Featured reel rule** (one function, `college_log.featured(...)`, used by the board, the profile and the Film Room):
without an explicit selection, the latest season that has an eligible `season_reel` (not `partial_season`); within
it: a pinned reel (a pin whose `clip_kind` is `season_reel`), then playback `confirmed`, then `untested`, then
`featured_priority`, `source_priority`, `video_id`. A `restricted`/not-embeddable reel can lead only when nothing
playable exists and is labelled link-only. A pinned single-game clip stays in its game's sources, never featured.
An explicit `v=` always wins.

**`GET /api/prospects/{class_year}/{athlete_id}/log?season=`**

```
{ available, class_year, athlete_id,
  player {name, position, school, class_year, athlete_id, path},
  seasons [{season, schools [..], has_reel, games_with_film, games_with_stats, schedule_games}],  -- newest first
  season,                       -- the season shown: ?season= if given, else the latest with schedule rows
  season_explicit (bool),
  featured {season, item: FilmItem, alternates [FilmItem]} | null,   -- per the rule; its own season always present
  older_reel {season, item} | null,      -- a selected season without a reel: an explicitly dated older reel
  newer_game_log {season, games_with_film} | null,   -- featured reel is older than the latest season with game film
  totals {season, games_with_stats, stats {...}, source {name, url, licence, words}} | null,
  line ['rec','rec_yds','rec_td'] | ['rush_att','rush_yds','rush_td'] | ['pass_cmp_att','pass_yds','pass_td','pass_int'],
  extra ['targets','rec_long','rush_att','rush_yds','rush_td'] | ['rec','rec_yds','rec_td'] | ['rush_att','rush_yds','rush_td'],
  rows [{ game_id, date, kickoff_at, week, phase, round, home_away, opponent, opponent_id, school,
          status, result {outcome, team_points, opp_points} | null,
          stats {rec, rec_yds, rec_td, rec_long, targets, rush_att, rush_yds, rush_td, rush_long,
                 pass_cmp, pass_att, pass_yds, pass_td, pass_int} | null,
          film { lead: FilmItem | null, sources [FilmItem] (player-specific, ordered: every target/touch/dropback
                 coverage, then playable, then priority, newest, video_id), condensed [FilmItem],
                 player_videos int, condensed_videos int } }],      -- chronological
  counts {schedule_games, games_with_stats, games_with_film, player_uploads, condensed_uploads, unresolved},
  other_film [FilmItem],          -- unresolved and partial-season clips of this season
  stats_available, film_available, words }
```

`games_with_film` counts distinct games with player-specific film (not condensed, not uploads). The denominator
shown is `games_with_stats` ("2 of 13 games with stats"), because participation is not reliable (no DNP source).
A missing game never gets unrelated footage. 404 when the athlete is not on the board.

**Board (`GET /api/prospects`) rows** gain `reel {season, video_id} | null` and `film_games` (distinct games with
player film, all seasons) from the same rule, so the board's play icon, the profile and the Film Room agree.

**College Film Room landing**: `GET /api/film/prospects?class_year=&position=&school=&season=&q=&page=&per_page=` →
`{available, items [{player {..}, school, season, reel FilmItem|null, games_with_film, uploads, log_path}], total,
page, per_page, facets {class_years, positions, schools, seasons}}`: one result per prospect × playing season that
has any film; ordered: has a reel first, then the board's consensus order, then name; ranked in SQL **before**
pagination. Game search stays on `GET /api/film/groups` (`opponent`, `week`).

### § 3 as built (API, 2026-12-19; `api/league_lab_api/college_log.py`, tests `api/tests/test_dy11_college_log.py`)

* **Season shown** without `?season=`: the featured reel's season (so `newer_game_log` can point past it), else the
  latest season with schedule rows, else the latest with film. `?season=` is never switched (`season_explicit`).
  With an explicit season, `featured` is that season's reel or null (then `older_reel`); `?v=<video>` is also accepted
  and always wins (`featured.item` = that video, any kind). `featured` adds `link_only`.
  When the reel's season has no games in the log, the latest season with games is shown and the reel is offered as
  `older_reel`.
* **School**: a season's school comes from that season's rosters and games; a season with neither has none. The board's
  school (his current one) is never written on an earlier season. The landing's school filter and menu read the same.
* **Restricted reels**: a restricted / not-embeddable reel leads only when no season has a playable reel; then the
  latest such reel leads with `link_only: true`.
* **Pins**: "pinned" = the board pin's video when it is one of his approved rows, or `film.published_pin` holds it.
  A pin-only reel (`published_pin.clip_kind = 'season_reel'`, not in `published_prospect`) takes its season from the
  upload date (Aug–Jan → that season, Feb–Jul → the one before). The landing does not read pin-only reels.
* **Rows** add `status_words` (`Final` | `No stat line` | `Upcoming` | `Result pending` — upcoming with a kickoff
  in the past | `DNP`) and `stats.pass_cmp_att` ("9/13"). A category without a box row stays null in the row;
  `totals.stats` sums it as 0 (`targets`, which has no source, stays null). `rec_long` / `rush_long` totals are maxima.
  Rows drop nothing of the contract; `school` is the school at game time.
* **Without `prospects.game_log`**: `stats_available: false`, rows are the filmed games (from the film rows: date,
  opponent, week, phase; `status` null), `totals` null. **Without the film**: `film_available: false`, the schedule
  and totals as usual. **Before the DY-11 view** (no `clip_kind`): nothing is derived — no reel is featured, game
  rows with a `game_id` still attach as player film, sections stay DY-8b's.
* `counts.player_uploads` / `condensed_uploads`: distinct videos attached to the shown season's rows;
  `counts.unresolved`: `other_film` items that are not `partial_season`. `other_film` also holds a clip whose game is
  not in his schedule (never attached to another game).
* **Landing** items add `consensus_rank` (ISAF superflex consensus, null when not ranked); `log_path` is the API path
  (`/api/prospects/{class}/{athlete}/log?season=`), `player.path` the profile page. Order: reel first, superflex
  consensus, our rank, seed rank, name, newer season. Without the DY-9 tables the consensus key is skipped.
* The prospect film sheet (`/film`) adds `condensed` and `other` counts. Buckets: both new routes are `read`.

## 4 · Web (owner: web worker)

Files: `web/src/routes/Prospects.svelte`, `web/src/components/prospects/ProspectProfile.svelte`,
`web/src/routes/Film.svelte`, `web/src/lib/api.ts`, new `web/src/components/film/CollegeGameLog.svelte` (shared by the
profile and the Film Room), the existing FilmPlayer/FilmCredit/FilmMarkers/FilmSources, e2e specs.

* **Profile**: just below the identity, **Watch season highlights** (the featured reel, its year visible: "2025 season
  highlights") and **Game log**; when `newer_game_log`, a separate **2026 game log** action. Inside Production:
  **Season totals / Game log** with each season's totals next to its own year label. Ranking and comparison links stay.
* **Game log**: full schedule, chronological, with **With film (N)**; rows: date, home/away/neutral opponent, result or
  status (Upcoming / No stat line / DNP / Final), the position line, a visible Watch action (or "—"), a mark for games
  with several sources, the postseason round. Narrow phones stack secondary stats under the opponent; the action stays
  on screen at 320 px. No iframe per row: one player.
* **Watch**: opens that exact game in one action — desktop updates the adjacent player; mobile opens a sheet with
  opponent, stat line, player and credits; other sources in a selector; team broadcasts only under **Condensed game**.
  An unavailable video never removes the stat line. Embed failure → the next eligible source of the same selection, or
  **Watch on YouTube**. Uploader linked to the channel and the original video link on every source.
* **URL state**: `season`, `vs=<game_id>`, `v=<video_id>` (+ existing filters/league/team); Back returns to the row
  (restore scroll); an easy "Back to season reel". Never switch years silently.
* **Film Room (college)**: the default browse is the player-season list from `/api/film/prospects` (search, class,
  position, school, season filters); a player opens his log + reel (same component); an explicit game search
  (opponent/week) uses the grouped view. NFL Film Room unchanged.
* Verify at 320, 390 and desktop widths.
