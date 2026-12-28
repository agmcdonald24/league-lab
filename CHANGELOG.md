# Changelog

Newest first. Home's "What's new" is `app/whats_new.md`, the same releases in plain words (docs/WORDS.md).

## 2026-12-28 — The game's weather on the stadium photos (HF-3)

- The player card, Team's preview, In the Trenches and WR vs CB draw the game's forecast (rain, snow, fog, clouds) and its light at kickoff
  (day, dusk, night) over the stadium photo, and say it in words. Nothing under a roof.
- A player's header is the stadium of his week's game; without one, his team's home field as before.
- API: `venue.air` on the matchup games, `game.venue` on the player card. Data: `wx_code` on `int_game_weather` and `mart_game_weather`.
  No projection reads any of it.

## 2026-12-28 — Matchups open with the decision (MR-1)

- **In the Trenches, WR vs CB**: the first screen is the player, his projection with its middle 50%, one takeaway with its limit
  and one next step; then his role beside the run defense or the corners. The field, depth, plays and sources are below.
- The five linemen are one sentence unless a spot changes. No opponent is drawn when no corner can be named.
- The takeaway loads apart from the matchup, with its own retry.
- API, additive: `decision.alternative` and `evidence.beyond` on `/api/player/{gsis}`. Contract: `docs/MATCHUP_READS.md`.
- No projection, call, tone or rank changes; no data partition.

## 2026-12-28 — Home Field without the picker (HF-1b)

- The stadium picker on Team is gone; its score panel is as it was. Choices saved in a browser or an account are not read.
- The player card and page have his NFL team's stadium behind his name, with or without film; the separate no-film picture is gone.
- Photo credits moved to About. The matchup headers and the API are unchanged.

## 2026-12-28 (late night) — The plays behind the matchup (MX-2, MX-3)

- **In the Trenches**: three new sections under each game. Pass rush: how often the defense hit or sacked the passer with
  four rushers, with five or more, with and without a blitz, beside the league; who was credited, by game, and the plays.
  Protection: the same for the offense's own dropbacks, and how many of its charted sacks were charted as the
  quarterback's. Run direction: runs, successful and stopped by the seven recorded directions for each back, the offense,
  the defense and the league.
- **WR vs CB**: a corner's "Passes broken up" is now a number, with his credited plays; a receiver's matchup adds the
  defense's deep-ball numbers and the receiver's targets on which a defender was credited with a breakup or an interception.
- **Data (px1.0)**: the play-by-play's credited defenders are loaded (`qb_hit_*`, `pass_defense_*`, half-sack names in
  `PBP_CORE_COLUMNS`; a file already loaded is loaded again when the column list changed). New models
  `bridge_play_defender`, `fct_pass_play_evidence`, `mart_pass_rush_game`, `mart_run_direction_game`,
  `mart_pass_defense_deep_game`, `mart_defender_pressure_game`, `mart_defender_play_log`, `mart_play_evidence_coverage`;
  `mart_cb_rankings` + `pass_defenses`, `interceptions_credited`. API: `GET /api/matchups/evidence/trenches/{game_id}`
  and `GET /api/matchups/evidence/coverage`; `corner_evidence` is `cbx1.1`. Contract: `docs/PLAY_EVIDENCE.md`.
- Nothing charges a sack to a blocker or assigns a receiver to a corner: the public data names who was credited, not who
  was beaten. No projection, call, tone or rank changes. `scripts/film_pilot_queue.py` draws the film pilot's review queue (MX-4).

## 2026-12-28 (late night) — Home Field: stadium photos (HF-1)

- **Team**: a manager picks a home stadium per league and team; its photo sits behind one scoreboard. Nothing is chosen for him.
- **Player preview and card**: the portrait in front of his team's stadium that season. On the card only when there is no film.
- **In the Trenches, WR vs CB**: a short header with the game's own place, looked up by game id; a neutral or unknown site
  never shows the home team's stadium.
- API, additive and nullable: `games[].venue` = `{stadium_id, name, place}` on `/api/matchups/trenches` and `/api/matchups/board`.
  `league_lab.stadiums` is split out of `ingest/weather.py` so that the API can read the registry.
- Photos ship only with a source, a creator and a licence (`lib/venueCredits.ts`, shown in the picker). Contract and rollback:
  `docs/HOME_FIELD.md`. The redesign only; no projection, call or rank changes; no data partition.

## 2026-12-28 (night) — Why a corner ranks where he does (MX-1)

- **WR vs CB**: a corner's sheet now explains his rank: the three numbers behind it, each beside the typical qualifying
  corner and with its own rank; the throws charged to him; who the receiver may see; this season, the last 4 games or two
  seasons. A corner with too few snaps keeps his sample and gets no rank. On a desktop it opens down the right edge.
- `mart_cb_rankings` gains the ranked pool's medians, yards after the catch per completion, the window's dates and how its
  coverage snaps were counted (cbx1.0). API, additive and nullable: `corner_evidence` on `/api/matchups/board` (WR) and
  `/api/matchups/cb`. Passes broken up show "—": the play-by-play's credited defenders are not loaded yet (MX-2).
- No projection, call, tone or rank changes. Plan for the rest of the brief: `docs/MATCHUP_EVIDENCE.md`.

## 2026-12-28 (later) — The redesign is on for everyone (UX-1b)

- The redesign is the default. `?ui=classic`, or "Back to the classic design" in the bar's menu, keeps the old screens in that
  browser. Choices made earlier today are not read, so nobody stays on the old design by accident.

## 2026-12-28 — The site redesign, behind a flag (UX-1)

- **Off by default.** `?ui=next` turns it on in that browser, `?ui=classic` turns it off. Every old address still works.
- Five places in every league: Team, Matchups, Players, Moves, League. Matchups opens on In the Trenches or WR vs CB, and the
  way back returns to the same row. Team, Waivers, League and Compare lead with the answer.
- API, additive: `win.points_in` on My Week; on the matchup board `target_locations`, corner ids and pictures, `gsis=` with the
  reason an id is absent; `roster_slot` on `/api/matchups/cb`. No projection, call or rank changes.

## 2026-12-27 — Matchup evidence: who the defense is missing (UH-2)

- **New line** for quarterbacks, receivers and tight ends on Compare, the Matchups board, the cornerback cards and the player
  card when the defense they face is missing a starting corner, its top corner, its top pass rusher or three or more
  starters: who, and how such games went against the projection, with the sample. Display only.
- `matchup_evidence.defense_out` on the API (`league_lab.defense_out`, do1.0), from `ops.gx_team_week`; the nightly rebuilds
  the current season's rows (`league-lab game-picture --season current`), which gain `d_cb_out_ids`, `d_cb1_id`,
  `d_top_rusher_id`. `ops.gx_player_week` stays out of the hosted copy.

## 2026-12-27 — In the Trenches gets a front door; the dynasty public pages publish again

- In the Trenches is in the Research menu and its quick links, a tab on Matchups, a card on the Week page (your backs' games)
  and on the public home, and at `/trenches`. It was only reachable through Matchups → Everyone → RB.
- The nightly's page publisher loaded the dynasty pages through an import cycle and published none of them; the live ones
  stayed up unrefreshed. The app's main module now loads first, as the prospect pages already did.

## 2026-12-27 — The film scan finishes again (DY-11 fix)

- The scan stopped at its per-season summary whenever an upload had no known season ("unknown" compared with a year), so
  approved clips were not re-checked and the run was not logged. Unknown seasons now come last.
- The scan writes to the database in batches instead of a round trip a row, so it stays inside its 900 s limit.

## 2026-12-27 — In the Trenches: every run game's line and front (TR-1)

- **New view** at Matchups → Everyone → RB (`panel=trenches`): the projected line at its spots, who led the snaps in the last
  four games, the front's recent snaps by availability, the backfield, and both teams' run results. Every game, both
  directions. The Board stays the default. Links from the board's RB rows, the RB stories and the player card.
- `GET /api/matchups/trenches`, `/trenches/{game_id}?offense=` and `/trenches/mine`; marts `mart_trench_chart`, `_game`,
  `_player_game`, `_player_week`; `league-lab trenches-record` keeps each game's last copy before kickoff.
- Research only: no projection, start / sit call or rank reads it.

## 2026-12-27 — Research: injuries on both sides of the ball (UH-1)

- **No change to any projection, lineup or page.** A study of what line and defensive injuries did to fantasy points,
  2017–2026, with the whole game on the table: both lines by slot, both secondaries, both quarterbacks, recent form and
  game script. Findings in `docs/GAME_PICTURE.md`.
- **What it found.** A defense missing a starting corner gives up about a point and a half more to quarterbacks than
  the projection expects, and the betting total does not fully carry it. A player's own line being short-handed does
  little on its own; which lineman is out cannot be told apart. In the model the full picture helps quarterbacks a
  little and nobody else, so nothing ships.
- New research tables `ops.gx_team_week` and `ops.gx_player_week` (`league-lab game-picture`), seven feature groups, a
  new nflverse source for 2016–2024 depth charts.

## 2026-12-26 — Scatterplot: routes, coverage, touchdown points and a season picker (SCT-2)

- **Season picker** on the scatterplot (this season and the two before it). An axis list also names the stats these
  weeks do not have, with the reason, and offers last season where it has them.
- New columns in Player Stats and the scatterplot: first downs per route, yards and targets per route against man and
  against zone (estimates, completed seasons only), fantasy points from touchdowns and their share of his points.
  "Points over expected" reads "Fantasy points over expected". Four presets. Separation against man coverage is listed
  as unavailable: no connected source splits it.
- New dbt model `mart_player_game_coverage` and its test; it reaches the site with a nightly run. Until then the four
  coverage columns say so.

## 2026-12-26 — QA sweep: the fixes

- **Numbers.** Prospect season lines come from one source per row, box scores first (a quarterback's passing touchdowns
  were mostly missing). Trends' expected, actual and difference cover the same games. Points per game, target share and
  rushing-points share use the games they name. An unknown college number is "—", never 0.
- **Rest of season (ros1.1, Andrew's decision).** A game that is over and a week a player is ruled out of leave his total,
  games, per-game number and rank. No game left reads so, never 0.
- **League horizon (Andrew's decision).** Waivers, trades and Team stop at the league's own final week, not week 18.
- **Players.** A released player shows no team and no next game. One spelling per team code. Reserves gate correctly.
- **Dynasty.** Position places are places in the list; picks of a class already drafted leave at kickoff.
- **Links.** Public pages open without a league; an unknown address or player is a 404; a link never replaces your saved
  team, and a league is saved only once it is known to exist. A league Sleeper does not have is a 404, not an outage.
- **Phone and keyboard.** The header fits 320 px, the player card is a real dialog on a phone, menus and search work from
  the keyboard, light-theme contrast is fixed, pages print.
- **Film.** The box score names its scoring; milestones are no longer seasons; press conferences are not footage.
- **Server.** The server's operational numbers are for a signed-in editor or `LEAGUE_LAB_OPERATOR_TOKEN`
  (docs/DEPLOY.md); HEAD answers on pages; workflows pinned to commits; dependencies refreshed.

## 2026-12-26 — Film: three low-quality channels removed

- Babu Talks Sports, FantasyNow+ - Get Tilted and Sports Scan Production are hidden everywhere and no longer scanned,
  matched or promoted. The list is in `scripts/hosted_film.sql` (`film.suppress`); no schema change.

## 2026-12-26 — Compare: the scatterplot (SCT-1)

- **Compare → Scatterplot** (`/compare?mode=research&view=scatter`): every WR, RB, TE or QB on any two stats, nobody
  picked to start with. Presets, a searchable list for each axis, separate minimums for games and each kind of volume,
  mean / median / Top 10 / Top 12 reference lines, the actual = expected diagonal or a linear fit, up to four
  highlighted players, and a table of every value. Saves a PNG and a CSV; a link for public scoring.
- **Player Stats → Plot** opens it with the same weeks, minimums, team and ticked players.
- The start / sit tab reads "Who to start?" so three tabs fit one line on a phone.
- New: `web/src/lib/scatter.ts` (the rules, pure), `scatterScene.ts` (one layout for the page and the file),
  `scatterPng.ts`, `web/src/components/research/{CompareScatter,ScatterChart,AxisPicker}.svelte`. No API or database change.

## 2026-12-26 — Running backs: the backfield split (bs1.0)

- A running back's **Usage** shows his share of team rushes, RB rushes, credited targets, pass attempts, red-zone rushes
  and snaps over two stated sets of games, with both counts: the last three team games, his last three appearances, a
  back's return to play, or any week; then every back on the team over the same games, and his line week by week.
- New: `GET /api/player/{gsis}/backfield`, `src/league_lab/backfield.py`, `api/league_lab_api/backfield.py`,
  `web/src/components/card/BackfieldSplit.svelte`. No dbt model or schema change; six metric registry rows.

## 2026-12-26 — Compare: the research view (CMP-1)

- **Compare** (`/compare`) opens on **Research**: two to four players over the weeks you pick, empty on a fresh visit.
  Actual against expected points, one stat against earlier weeks (shares in percentage points), or week by week; one
  table; PNG and CSV; a link for public scoring. **Who should I start?** is the existing screen, unchanged, on the
  second tab (`mode=start`); an older `/compare?a=&b=` link still opens there.
- New: `web/src/routes/CompareMode.svelte`, `web/src/components/research/Compare{Research,Chart,Weeks}.svelte`,
  `web/src/lib/compareResearch.ts` (the rules, pure), `web/src/lib/comparePng.ts`. No API or database change.

## 2026-12-19 — ISAF My Week refresh and stats cleanup (brief "Week and Stats"; lead + nine agents)

- **My Week** (`routes/MyWeek.svelte`, new `components/week/Week{Identity,Scoreboard,Decision,Lineup,News}.svelte`,
  `lib/weekView.ts`): identity eyebrow (week · bracket), one-row scoreboard (projected finish / final score, win chance
  labelled apart from the weekly lineup rank, hidden when absent or final), one decision area counting slot changes
  (swap vs toss-up, linked moves grouped, earliest lock, provider column only when the submitted lineup is known, the
  API notice when there is no proposal), "Why these moves?" disclosure, news de-duplicated against the call, full /
  "Review N calls" lineup views. Fixture variants in `web/fixtures/week/` (generator `make_week_fixtures.py`).
- **Compare**: suffix-aware column names (`lib/personName.ts`), one player order and colour across sections, "Toss-up ·
  X pts apart" from the server's verdict (`lib/compareCall.ts`), calibration behind a disclosure.
- **Player Stats**: info control + separate Export; compact phone table (player, G, Pts/G, one sortable metric) with
  "All columns"; All · Key stats uses total points instead of targets.
- **Trends**: "Actual vs expected points per game" table first; "How this is measured" after results.
  **Rankings**: one control row, data-built summary, tiers on demand, owner/matchup second line, "My players only".
  **Matchups**: "Fantasy points allowed to WR · 3rd fewest" when untied and complete (`components/matchups/allowedRank.ts`).
- **Season Outlook**: "Not playing" scoped to the whole roster (IR, taxi) by stable id in My roster (108 → 2 for Shake &
  Bake); table first; value-over-replacement lead. **Waivers**: one "Hold your roster" + best alternative line, timing
  and eligibility before recommendations, one precision per card, "next 4 NFL weeks (15–18)".
- **Dynasty Values**: compact roster value / top asset lines and one metadata line. **League**: standings first with a
  "You" tag, "{season} draft" vs draft history, schedule luck and bench in Season insights.
- No model, projection or sort changes; no API changes. Missing API fields are listed in STATUS.

## 2026-12-17 — the ISAF redesign, sixth slice: league setup and the phone's context control

- **League setup** (`/leagues`): the context line and "Open your league" head; the step strip as pills; the platform
  cards; the Find buttons as the primary control; **Try again** when a lookup failed because the platform did not
  answer, was busy or could not be reached; an amber line before the team choice when custom scoring is partly
  estimated or not priced; 44-px team rows with the pre-selected one ringed. The flows, ids, saved leagues, guest
  strip and private-league box are unchanged. **The phone's context control**: under 768 px the league and team
  selects are one button in the bar and a sheet under it (a team pick, a tap outside or Escape closes it); the
  wordmark's mark shows on phones. Specs that pick a league or team open the control first on the phone.

## 2026-12-16 (night) — DY-7b: a prospect opens; his highlight tape from YouTube

- **A tap on a prospect opens him** (Andrew: "I would like to be able to click and open these players … pull like
  the highlight video that comes out of YouTube"): the row is a button; `?player=<athlete id>` opens a modal sheet
  (`<dialog>`: Escape, ×, a tap outside and Back close it; focus returns to the row) with his picture (ESPN's, the
  silhouette when it fails), name and tier, the position line, our rank and seed, our note, the tape, the season's
  numbers, and a link to his ESPN page. A row with a tape says "▶ tape".
- **The tape**: a new hand column `highlight_url` on `prospects.board` (`scripts/hosted_prospects.sql`: `add column
  if not exists` for the table already on Neon, a check constraint that accepts only a youtube.com / youtu.be link
  or an 11-character video id, in the `board_touch` trigger and the table comment; tested on a scratch Postgres:
  the shipped shape first, today's file twice, the trigger stamps the edit, `https://example.com/x` is refused).
  `GET /api/prospects` returns `youtube_id` (`prospects.youtube_id`: watch?v=, youtu.be, /shorts/, /embed/, /live/,
  a bare id; anything else is None) and never the link; the page embeds
  `https://www.youtube-nocookie.com/embed/<id>` (already in the CSP's `frame-src`), lazily, only once the sheet is
  open, with a line saying it is someone else's video and YouTube sets cookies on play.
- **Not built**: an ESPN news feed. ESPN publishes no licensed feed for college players, and this environment
  reaches no ESPN host; the sheet links to his ESPN page instead.
- Tests: `api/tests/test_dy7.py` (the id on the answer, the link never; 13 link shapes), the fixture
  `prospects_board.csv` / `make_dy7_fixtures.py` with two tapes, `web/fixtures/prospects.json` re-recorded; the
  e2e "Prospects: a tap opens the prospect…" (the sheet, the embed's `src`, no tape, Escape, a direct link).

## 2026-12-16 (night) — DY-2e: the overall rookie-draft grade is value over the slot

- **Value over the slot** (Andrew: "the value per pick probably rewards fewer picks … there's got to be like some
  sort of combo value … an overall grade"): `recap.rookie_drafts` now sets a going rate for each part of the draft
  from the league's own rookie picks — the average dynasty value today of every pick ever made from the top half of
  round 1, the rest of round 1, round 2, 3, … (round 1 is split only when it has 8+ picks; a player the market does
  not list counts as 0) — and each pick carries `slot_bucket` and `value_over_slot` = value today − that rate. Each
  franchise carries `avg_value_over_slot` and `rank_by_value_over_slot`; with a value feed that is the overall order,
  `rank` and `grade` (without one the order stays by slots), `rank_by_slots` is its own rank, and the answer carries
  `overall` and `slot_rates` (bucket, label, picks, rate). The words open "Best overall: …"; Draft Guru is the overall
  best. On the page: a fourth chip, Overall, first and default, with one line naming the going rates; the three
  measures stay as the breakdown. On the live league: Taco Corp. +652, masonbrandonn +643, Shake & Bake +346 (3rd
  of 12), the rest from +224 to −517; the top half of round 1 is worth 3,627 today, round 4 216.
- Tests: `tests/test_dy2_recap.py` (the synthetic chain's rates 3,500 / 50 and the order 4 · 3 · 1 · 2), the API
  fixtures re-recorded (`web/fixtures/recap_*.json`: the new keys, no rookie draft to grade in either).

## 2026-12-16 (late) — DY-2 regraded: rookie drafts by dynasty value, franchises not users

- **Per pick, three ways, one at a time** (Andrew: "on a per pick basis we're probably one of the best teams";
  then "maybe make it all three and some kind of a selector" and "you worded it into oblivion"): each franchise
  carries `value_per_pick`, `avg_pick`, `rank_by_value_per_pick`, `rank_by_hit_rate` and `rank_by_slots`; the page
  has chips — Value per pick · Hit rate · Beat the slot (`?grade=`, value by default; slot when no value feed) — and
  orders, letters and numbers the franchises by the chosen one, with one short line saying what it is. The rookie
  card's copy, the method card and the section notes were cut to plain words (WORDS.md § "The season recap");
  the API's `words` for the section name the best by each of the three. The Draft Guru superlative is by value
  per pick.

- **The rookie-draft grades go off dynasty value** (Andrew: "I would like this to go off dynasty value for best
  drafters"): `recap.rookie_drafts(..., value_of)` carries two lenses per pick — `dynasty_value` / `value_rank` /
  `value_slots` (DynastyProcess today, the league's flavour; a player the market does not list counts as 0) and
  `points_since` / `points_rank` / `points_slots` — with `rank`, `slots` and `hit` by the main lens (`lens:
  "value"` when the file is loaded, else `"points"`); steals, busts and the best rookies by the same lens (the
  cross-draft list no longer favours older classes). A draft with no points for its season still grades by value.
- **Franchises, not Sleeper users.** `rookie_drafts.franchises` and `history.all_time` group by `roster_id` (Sleeper
  keeps it across seasons), named by the team today with `managers: [{name, seasons}]` for everyone who held the
  roster — a team whose owner account changed (Shake and Bake → Shake & Bake) is one line again. `managers` is gone
  from `rookie_drafts`; `user_id` is gone from `all_time` (AGENTS.md rule 9: consumers updated — api.ts,
  Recap.svelte, the tests, the e2e).
- The screen: "Which franchises draft best" with both averages, the value drafted, the managers; the history table
  names the managers under a roster that changed hands; the method card says so.

## 2026-12-16 (evening) — Iteration 39: the season recap, on demand, with rookie drafts graded in hindsight (DY-2)

- **DY-2 — the season recap.** `src/league_lab/recap.py` (pure, over Sleeper's shapes): `standings` (regular season,
  all-play, luck), `chaos` (highest / lowest week, closest, blowout, luckiest, steadiest, wildest), `waivers`
  (claims, free-agent adds, drops, FAAB, biggest bid, best pickups by the player's points for that roster after the
  add), `positions` (by starters when carried, else every rostered player; `basis` said), `mvp` (each team's top
  scorer and share; the league's top ten), `rookie_drafts` (the chain's rookie drafts: each pick's points since the
  draft across the seasons with weeks, hindsight rank, value = pick − rank, hit = top-N with N the first round, steals,
  busts, the best rookies, each manager's picks / average value / hits / best and worst pick / rank / letter grade
  by quintile; `seasons_counted` said), `trades` (sides, picks, points since for the new roster, DynastyProcess value
  today, the hindsight winner), `shame` (worst week, heaviest loss, robbed, got away with it, bench points left by
  `lineup.solve` when starters exist), `history` (each season's records from roster settings, the champion when the
  next season names him, the all-time table), `superlatives`, `build`. `GET /api/recap?league=&team=`
  (`api/league_lab_api/recap.py`; research bucket; memo an hour): the league, weeks through `last_scored_leg`,
  transactions through `leg`, the directory, `draft_intel.fetch_chain`, each prior season's weeks when Sleeper serves
  them; a non-Sleeper key → `reason: provider`; no scored week → `reason: no_weeks`; a reference key → `needs_league`.
  `/recap` under Research (`routes/Recap.svelte`): tiles, superlatives, standings, chaos, positional war (stacked
  bars), rookie drafts in hindsight (grades, best rookies, each draft's steals and busts), MVPs, the arms race, the
  trade market, the hall of shame, franchise history, how it is built. Fixtures: `web/fixtures/recap_<league>.json`
  for the Test League (points, no starters, a redraft chain) and the house dynasty league (no player points).


## 2026-12-16 — the ISAF redesign, fifth slice: About, the blog, Account and Watchlist

- **About**: the model's version, date, grading seasons and this season's window in one line under the title; the
  grades as one compact table and the graded / not-graded section first; the training windows, the ranges, what it
  leans on, what changed and the Sleeper comparison after; the deep links keep their ids. **Blog**: dateline,
  headline, a clamped excerpt and wrapping tags on each item; the sidebar keeps RSS and the tools without repeating
  the introduction; an article's dateline on its own line. **Opening a player from an article and closing the drawer
  keeps the reading position** (the post was read again on every URL change and the skeleton sent the page to the
  top). **Account**: the returning passkey sign-in apart from creating an account, what comes with the account and
  what stays on the device, the back link honours `?back=`. **Watchlist**: a why-sign-in card with one passkey CTA
  that comes back to the watchlist; rows lead with the status; empty and failed states are their own cards, with
  Try again. The watchlist spec waits for the remove event before reading GA (a race under load). DFS is dropped
  from the redesign.

## 2026-12-16 — the ISAF redesign, fourth slice: Dynasty, Rookies and DFS; the research context lines

- **Dynasty**: player values, roster totals and pick prices as three views on `?view=`; the format, source and date
  as a context line under the answer. **Rookies**: Available and My rookies as quick filters, with empty states that
  say which filter emptied the list; the class, stage, source and date as a context line. **DFS**: the salary file as
  an explicit optional step; the site and week in the context line. Every research screen's context line in the
  mockups' slash form. No number changed; the dynasty spec opens the views it reads.

## 2026-12-16 — the ISAF redesign, third slice: the public home, Stats and Draft on the brief's patterns

- **Public home** (PDF p. 9): the title asks "Who should you start this week?" under a context line that names the
  site and the week; one sentence; Open your league beside Browse players; the fine print (providers, no account,
  beta) under the actions from 1024 px and after the list on a phone, so the list follows the actions; "Top
  projections" with the week and scoring as its context line and "All rankings ›"; "Explore this week" as five
  actions (Compare joins the four). The matchups, the record and the blog below are unchanged.
- **Stats** (PDF p. 5): "Player stats" under "Research / the league"; the season, scoring, window and count as a
  context line from 640 px; the named views, By week and the Full table in one labelled View menu (a native select)
  instead of a row of tabs; "Export CSV"; the comparison bar leads with the count and names and ends in "Compare
  players ›". Every filter, column, saved view, CSV and by-week behaviour is unchanged.
- **Draft** (PDF p. 6): the early-round mix and the first-QB / first-TE timing as one row per manager across both
  charts (the new `DraftRows`; `MixBars` and `TimingDots` deleted), you first and picked by default; a row is a
  button whose pick reads that manager's exact counts, years and rounds into the profile card beside it ("Repeat
  picks" with "×2"); under 1024 px a switch shows one chart at a time; "Who to watch" for the takeaways. Every
  figure is the answer's own count.
- **Tests**: the Home spec reads the question and the five tools; the Stats specs select the View option; the Draft
  spec is unchanged (same ids, same dot count). Lint and typecheck clean; e2e: see STATUS.

## 2026-12-16 — the ISAF redesign, second slice: My Week, Waivers and League on the brief's patterns

- **My Week** (PDF p. 3): the matchup as one panel — your total, the win chance with its bar, the opponent's total,
  the sentence and its basis under the bar (the three lines stay when a total is missing); the decisions in one card
  titled by their count ("Three changes to review" / "Your lineup is set"), a change amber-tinted, the rest rows; the
  recommended lineup's total in its header and the slots in position colours. No new numbers: the answer's.
- **Waivers** (PDF p. 4): a claim card opens with its rank, the player, two gain tiles (this week / the window, each
  "starter pts"), then who loses a start ("Starts over: Likely · 7.2 to 7.8") and who leaves the roster ("Suggested
  drop") before the sentence and its reasons; two cards across from 1024 px, three from 1440. The list rows keep
  their shape.
- **League** (PDF p. 7): standings first, by default; power rankings, matchups, season insights (luck, bench,
  weekly ranks), activity and the draft as labelled views on `?view=`; "Your season" (standing, points rank, schedule
  luck) and the week's projected points beside the standings; Share in the head's aside, its link opening the power
  view. The outlook is asked only in its view.
- **Tests**: the eight League specs open the view they read; the claim and My Week ids are unchanged
  (`lineup-total` moved to the header). Lint and typecheck clean; e2e: see STATUS.

## 2026-12-16 — the ISAF redesign, first slice: the shared tokens, the trade calculator and Partners, the league's rules on the API

- **The shared tokens** (`web/src/app.css`, `docs/DESIGN.md` § Tokens): the brief's dark palette name for name (canvas
  `#0b1017`, panel `#141b26`, raised `#1a2331`, rule `#303b4a`, control edge `#68798f`, text `#f6f8fc` / `#d6dfeb` /
  `#abb9cd`, action `#3dde78` on `#07140d`, selected `#122d26`, risk `#ffc168` on `#31271b`, loss `#ff8b82`, insight
  `#a0ef55`, focus `#9bd4ff`); the light set keeps its roles. Position tags carry the abbreviation in the position's
  color on its wash (RB green, WR blue, QB orange, TE purple, K cyan, DEF gray). Helvetica Neue / Avenir Next local
  stacks (nothing downloaded); the display title (`.ll-display`, 800, −0.03 em); 12 / 9 / 6 px radii; 1504 px content
  width with fluid gutters, gaps and panel insets; a 3 px focus ring on everything; 44 px controls (`.ll-control`:
  outlined on the canvas, selected = the tinted surface inside the green outline, `.primary` = solid green — the
  current section and the strongest action only); the amber notice (`.ll-warning`). `wide` is **1024 px** (was 900),
  in CSS and in the four matchMedia / media queries that mirrored it. `Tabs`, `Chips`, the sub-tabs, `WindowControl`
  and the top bar follow the control hierarchy; `Card` pads 20–24 px; `ScreenHead` gets the context line, the display
  title and an `aside` slot (a week or window control beside the title from 1024 px); `Expander` gets a caption.
- **The trade calculator** (`routes/decisions/TradeCalc.svelte`, new `RosterPicker.svelte`; DESIGN.md § "The trade
  screens"): the editor ("Your trade": partner, chips for both sides with "+ Add player", the fit line, "Changes here
  never update Sleeper.") beside the result from 1024 px, first on a phone; the result one live region with a held
  height (the editor moves 0 px when the answer lands); the roster picker a modal dialog (full screen on a phone, a
  panel on the right from 1024 px) with search, position chips, role and projection, multi-select, Cancel / "Add N
  players", focus restored; the best claim beside the trade's margin over it; the five questions and the arithmetic
  behind three disclosures ("Who changes slots?", "Depth, risk and market value", "How this was calculated", with the
  model version and publish date as its caption). Changing the partner keeps what you give, clears what you get and
  says so. The verdict bar appears only once the result has scrolled past the top (a scroll listener).
- **The deadline**: `decisions.league_rules(league_id, is_house)` (from `ii1_rules`) is on `GET /api/team` as `rules`
  and on the trade card as `card.rules` ({trade_deadline, league_type, platform; the card adds `this_week`});
  `lib/decisions.tradeDeadline()` reads it (fallback: the recorded card's legal note). Passed: "Trade deadline passed in
  Week N. You can still test a deal here." + SIMULATION ONLY on the calculator and Partners ("…explore team fit."),
  the Try buttons read "Test …", and "Simulation only" sits under the recommendation. The web team fixtures carry
  `rules` (Scrubs: a passed deadline — the closed state the brief asks to show; the others open).
- **Patterns on the other screens**: Home's hero in the display face with the control hierarchy; My Week's context
  line and display title; Waivers' "Claims process" beside the title; the Partners "Try" buttons; Rankings' compare.
- **Tests**: `e2e/fixtures.ts` gains `pickPlayers()` / `chipNames()`; the specs that ticked the old roster lists
  (decisions, ia2, ib2, ie0) drive the picker; the order specs (ie2, iz2) and the ones reading sections 2–5 (ii1, ir2,
  ja4, if2, ig1) open the disclosures first; `fixtures.spec.ts` asserts the new dark canvas. Lint and typecheck clean;
  `api/tests/test_ii1.py` + `test_ir2.py` 9 passed (9 need the database). The full fixtures suite: see STATUS.

## 2026-12-16 — Iteration 39: our board for the 2027 class (DY-7); the rookie-model research (RM-1)

- **RM-1 — rookie-model research (no product change).** `analysis/rookie_model/build_dataset.py` (college athlete-seasons
  2014–2026 with team shares from cfbfastR-data; nflverse players / draft picks / combine / season PPR 2014–2025; one
  row per drafted QB/RB/WR/TE by ESPN athlete id; `out/dataset.csv` committed, the parquet not) and `analyze.py`
  (base rates by round, Spearman raw and partial after log pick, leave-one-class-out ridge / logistic: pick only,
  college only, both, a few). Finding: draft capital dominates; college stats add nothing held out. `docs/ROOKIE_MODEL.md`.

- **DY-7 — our prospect board.** No feed ranks the 2027 class in December, so the board is ours. `src/league_lab/prospects.py`
  reads cfbfastR-data (sportsdataverse, CC BY 4.0): the season's rosters parquet (ESPN athlete id, school, class
  year, position, height, weight, headshot) and play-level player stats csv (one row per stat: passer, receiver,
  rusher, scorer), aggregates per athlete id (completions, incompletions, interceptions thrown, carries, catches,
  yards, touchdowns by who is named as the scorer, games), keeps QB/RB/WR/TE in class years 2–4 (sophomores marked
  "if redshirted"; the file's bad `year` values dropped) with ≥ 25 half-PPR points, and ranks by points (`seed_rank`,
  `seed_pos_rank`); the level (FBS / FCS / other) from the school's conference. Files downloaded weekly into the
  cache dir (`LEAGUE_LAB_CFB_ROSTERS` / `LEAGUE_LAB_CFB_STATS` override). Caveat carried everywhere: the play file
  credits a touchdown catch to the passer only. `scripts/hosted_prospects.sql`: schema `prospects` (never dropped by
  the sync), `prospects.board` (seed columns + hand columns `our_rank`, `tier`, `notes`, `hidden`, `fp_id`,
  `sleeper_id`; a trigger stamps `updated_at` on a hand change; the app role SELECT only) and `prospects.seed_runs`.
  `scripts/prospects_seed.py`: build + upsert of the seed columns only (`--dry-run`, `--apply-sql`, `--season`,
  `--class-year`); `scripts/sync_to_hosted.sh` runs both after the blog step (`LEAGUE_LAB_PROSPECTS_SEED=0` skips
  the seed; a failure never fails the publish). `GET /api/prospects?class_year=&position=` (research bucket; memo
  five minutes, an unavailable answer one minute): the class's rows not hidden in our order (our ranks first, ties
  kept, then the seed), each with a one-line season, our tier and note, the counts, when seeded and when last
  ranked, the method and caveats, the source with its licence; no table / no rows → `available: false` in words.
  `/prospects` under Research (no league read): tiles, the board with position / level / "ranked by us" chips,
  accent numbers for our ranks and grey for the seed's, "how this board was made", "what it is for" (attribution).
  Tests: `tests/test_dy7_prospects.py` (5, on fictional fixtures `tests/fixtures/cfb/`, generator
  `make_cfb_fixtures.py`), `api/tests/test_dy7.py` (6, a stand-in for `db.query` on `ff/prospects_board.csv` — the
  real seed's top 80 with hand columns, generator `make_dy7_fixtures.py`; records `web/fixtures/prospects.json`),
  e2e `fixtures.spec.ts` "Prospects:", the ib1 / ix5 sub-tab lists. The SQL, the seed and the grants were run on a
  local Postgres 16 (evidence in `docs/STATUS.md`). Docs: `docs/DYNASTY.md` § 4b, `docs/HOSTING.md` § "The prospect
  board" (editing in DataGrip), `docs/SOURCES.md`, `docs/WORDS.md`, `docs/PROJECT_PLAN.md` DY-7.

## 2026-12-15 — Iteration 39: draft tendencies; the dynasty direction; dynasty values (DY-3); the market on the calculators, rookie drafts, the rookie board (DY-4, DY-5)

- **DY-5 — the rookie board.** `src/league_lab/rookie_board.py` reads DynastyProcess's `files/db_fpecr_latest.csv`
  (every FantasyPros ranking page's latest scrape, 5,456 rows, ~0.9 MB) the way the values file is read (once a day
  into the cache dir, `LEAGUE_LAB_ROOKIE_BOARD_CSV` for tests, the last copy kept, an empty board held ten minutes) and
  keeps the 146 `ecr_type = drk` rows — FantasyPros's dynasty rookie expert consensus: rank (`ecr`), spread (`best`,
  `worst`, `sd`), `rank_delta`, per cent rostered, team (`FA` before the NFL draft). Identity by the FantasyPros `id`
  through the id table; a rookie it does not know (33 of 146 in the fixture; a prospect, usually) is shown by name
  with no card and no owner. **The class rule** (from the source's six-year history: the page flips to the next class
  between late January and early February, and every prospect is FA until the draft): more than half FA → a pre-draft
  board for the scrape year; else post-draft, the scrape year's class from May, the year before in January–April.
  `GET /api/rookies?league=&position=&team=` (research bucket; memo region ten minutes): the class and stage, the
  consensus order, who has each rookie in this league (through Sleeper ids), by-position counts, the viewer's rookies,
  the source with its scrape date; a reference key answers with no owners. `/rookies` under Research: tiles (class,
  ranked, yours / rostered, date), the board with position and "free agents" chips, your rookies, "how to read this"
  (the 2027 class arrives when the page flips; pre-draft ranks have no teams). Tests: `tests/test_dy5_rookie_board.py`
  (5), `api/tests/test_dy5.py` (8, recording `web/fixtures/rookies_<league>.json`), e2e `fixtures.spec.ts` "Rookies:".
  Fixtures: `api/tests/fixtures/ff/fpecr_latest.csv` (the 146 rookies + 6 other rows; generator `make_dy5_fixtures.py`,
  which also added 17 rookies' id rows to `ff/db_playerids.csv`). `docs/DYNASTY_TERMS.md` lists the third file.
- **DY-4 (first part) — the dynasty market on both trade calculators.** `dynasty.trade_block(league, give, get, by=)`:
  each side's DynastyProcess total in the league's flavour (Sleeper ids on a league, gsis ids on the free calculator),
  a lean (`even` within 10% of the bigger side), the assets with no value named (a pick, a defense, the unvalued — never
  priced as 0), the source and date in one sentence. `POST /api/trades/evaluate` and `GET /api/trade-calc/free` carry
  it as `dynasty` (None without a file; the verdict stands without it). The calculator shows it as a fourth
  "kept apart" line — "Dynasty value (the dynasty market's long-run price, superflex, not part of the verdict): you
  give 3,521, you get 6,217. DynastyProcess, from FantasyPros, 11 Dec 2026." — and as two bars beside our season
  value in "How we calculated this"; the free calculator as one line under the verdict. The 66 recorded
  `trades_evaluate_*` fixtures carry the block (patched in fixture mode). Tests: `api/tests/test_dy4.py` (6 + 2 that
  need the database), e2e `e2e/dy4/`.
- **DY-4 — rookie drafts in draft intelligence.** A chain with a rookie draft reads the tendencies from the rookie
  drafts only (`basis: rookie`; the startup is listed with `counted: false`); "early" in a rookie draft is its first
  half (`rookie_early`: rounds 1–2 of 4, 1–3 of 5); `rookie_archetype` has no by-round-3 / never-before-round-9 rules
  (Rookie QB in R1 · Rookie TE in R1 · RB-oriented · WR-oriented · Backs and receivers only · Flexible, labels in
  `ROOKIE_ARCHETYPES`); `rookie_tendency_words`; the takeaways say "in rookie drafts". The screen names the basis in
  the answer, the mix caption, the drafts tile and "Listed, not counted: 2024 startup draft (22 rounds)". A redraft
  chain is unchanged (`basis: all`). Tests: `tests/test_dy4_rookie_drafts.py` (8).
- **The "Your drafting tendencies" card** (Andrew, from his phone: "the format is kinda weird") is the donut and its
  legend on one row and the facts under it as labelled lines (Style, First QB, First TE, Drafted twice as a list),
  instead of a run-on paragraph squeezed beside the donut.
- `dynasty_values.table()` and `rookie_board.table()`: the empty table is held `RETRY_S` as documented (the hold
  compared the empty table's missing path with the configured one and refetched on every request).

- **DY-3 — dynasty values from DynastyProcess** (Andrew's choice of source, 2026-12-15). `src/league_lab/dynasty_values.py`
  reads `values.csv` (609 players + 85 picks, rebuilt weekly from FantasyPros' dynasty expert consensus) the way the id
  table is read: once a day into the cache dir, a failed download keeps the last copy, `LEAGUE_LAB_DYNASTY_VALUES_CSV`
  for tests, an empty table held ten minutes when there is no file. Identity: the file's `fp_id` ↔ the id table's
  `fantasypros_id` (a new column kept from `db_playerids.csv`; the IL-5 duplicate rule covers it) → Sleeper / gsis /
  MFL / ESPN / Yahoo ids — never a name; rows without an id (3 of 609) are kept aside and shown nowhere. Two flavours
  (one QB, superflex), picked from the league's slots. `GET /api/dynasty?league=&flavour=&position=&team=` (research
  bucket; memo region ten minutes): the ranked list with who has him in this league (any provider: the adapters hand
  rosters back in Sleeper ids), the rosters' totals, the picks' values, the source with its scrape date; a reference key
  answers the list in its shape. `/dynasty` under Research: flavour and position chips, your rows marked, roster totals,
  picks, "how to read this". The card carries one sentence ("Dynasty value 6,846 in one quarterback (QB1 by the experts'
  consensus; 10,136 in superflex). DynastyProcess, from FantasyPros, 11 Dec 2026."), on the drawer's Overview and the
  full page; none: nothing drawn. **Terms**: `docs/DYNASTY_TERMS.md` quotes the repository (its LICENSE is GPL-3.0 —
  `docs/SOURCES.md` had said MIT; corrected) and lists Andrew's three questions. Tests: `tests/test_dy3_dynasty_values.py`
  (10), `api/tests/test_dy3.py` (12, recording `web/fixtures/dynasty_<league>.json`), e2e `fixtures.spec.ts` "Dynasty:"
  and `e2e/dy3/`. Fixtures: `api/tests/fixtures/ff/values.csv` (a 155-player excerpt; generator
  `make_dy3_fixtures.py`). Not built: Trade Finder side by side, a Rankings tab; nothing checked on the hosted app.

- **DY-1 — draft tendencies.** `/draft` under Research (Sleeper leagues): the league's draft history across the
  `previous_league_id` chain (≤ 6 seasons, `drafts` + `draft_picks` in the client, cached a day), each manager's
  early-round position mix (rounds 1–5, keepers out), first-QB / first-TE round per draft, a style from a fixed rule
  order (early elite QB → early elite TE → RB- / WR-oriented → late-round QB → late TE → RB/WR depth → flexible), the
  opener, repeat picks, who returns, four takeaways; the screen in the mock's shape (tiles, stacked bars, the timing
  dot plot, profile chips, two donuts, "how to use this"). `GET /api/draft-intel?league=&team=` (research bucket;
  memo region an hour; `available: false` with `reason` provider / no_draft). Managers are Sleeper users (`picked_by`,
  else the roster's owner); a manager who left is listed as gone; unknown is a hollow mark, never 0. Rules:
  `src/league_lab/draft_intel.py`; words: docs/WORDS.md § "Draft tendencies"; tests: `tests/test_dy1_draft_intel.py`
  (12), `api/tests/test_dy1.py` (8, on a synthetic three-season chain of the Test League —
  `api/tests/fixtures/make_dy1_fixtures.py`), the fixtures e2e. **Not checked on a live league** (no Sleeper here).
- **The direction.** `docs/DYNASTY.md`: what dynasty support exists, what is missing, the value-source options with
  their terms (Andrew's decision), rookie timing, the recap mock audited against the data we fetch, the design
  direction. `docs/PROJECT_PLAN.md` § "Iteration 39": DY-2 recap, DY-3 value feed, DY-4 picks and the trade market,
  DY-5 rookies (after the NFL draft), DY-6 the design pass.
- Two navigation e2e specs list the new Research sub-tab.
## 2026-11-30 — the nightly publishes again: a check that grew with the season; the weather step's time budget

- **Fix.** Every nightly from 2026-11-25 stopped at `dbt-build` on one test: `assert_pfr_advstats_rows_map_to_gsis`
  failed above 25 unmapped Pro Football Reference rows, and the count grows a few rows a week (26 of ~4,400 in week
  12, 0.6%; nothing broken). It now warns only; the new `assert_pfr_advstats_map_share` fails when more than 25 rows
  and more than 5% of the season's rows are unmapped. Nothing published from 11-28 14:37 UTC to 12-10 14:37 UTC, when nflverse mapped two of the players upstream (21 rows since).
- **Fix.** `fetch-weather` hung for two hours on 11-29 with Open-Meteo unreachable and the job limit cancelled the night.
  No live weather call starts once 15 minutes have passed since the first (`LIVE_BUDGET_SECONDS`); the step fails soft,
  as before. Details: STATUS § "30 November".

## 2026-10-15 — v3.8's first night: the new input's plain name; one morning run, never two

- **PO — fix.** Run #50 (the trigger's first morning run, 07:37) stopped at `projection-marts`: the marts' test
  `projection_importance_component_rows_complete` refused 24 rows — `f_missed_prev` (fx1.0, v3.8) had no plain name in
  `FEATURE_LABELS`, and the sandbox never wrote those rows (the importance is computed once per version by the
  backtest night). The name is added; kept importance rows take a name added since they were written
  (`relabel_importance`, idempotent); the label test covers the per-position lists. Reproduced on the sandbox
  (`run_importance(force=True)`: the same 24 rows), then the step passed: PASS=146.
- **PO — the trigger.** Three dispatched runs appeared within 30 s at 07:37 (#50, #51 cancelled by concurrency, #52 a
  second full night). The morning fire now skips when a run was created in the last ten minutes or is queued or going
  (`ops/nightly-trigger`; 11 checks). Deploy: `cd ops/nightly-trigger && npx wrangler deploy`.

## 2026-10-14 — Wave J-B

- **PO — the merge.** `scripts/nightly.sh` keeps `ops.sleeper_h2h_gap` across nights; `scripts/post_deploy_check.py`
  picks a live trade when none is given and waits for the warm-up (JB-3's diff); whats_new; the warm-up's thread named
  in `test_io4`'s list. docs/STATUS.md § "Wave J-B".
- **JB-2 — the clean record on the screen.** A close call on My Week says when Sleeper's pre-kickoff numbers lean the
  other way: "Sleeper's numbers lean to Justin Jefferson. This season, on the 13 close calls where we have disagreed,
  Sleeper was right 8 times, we 4." — only from the week's snapshot fetched before the first kickoff, the tally only from
  10 graded disagreements (the record's season row; About's count), nothing moves; both paths (`sleeper_lean.py`, sl1.0).
  About shows the record week by week — the miss ours · Sleeper's and the close calls (ours · Sleeper's · both ·
  neither), by position on tap, labelled "both numbers frozen before kickoff" — the week's lineups in one line ("In week 5
  our recommended lineups scored 1,251.1; managers' own 1,287.3; Sleeper's numbers would have scored 1,323.0."), and
  the earlier seasons' table labelled "served after the games"; "Our record is not available right now." when it cannot
  be read.
- JB-1: where we lose to Sleeper's free projections, and the first fix. The gap is the fringe — receivers and backs we
  rank 37th or lower hold 69% of it, where we project too high and Sleeper too low — and a player's first game back
  after a missed one (35% of it on 12% of the weeks); our top 12 at every position is level with Sleeper (gp1.0, the
  rule committed before the numbers). Projections v3.8: running backs, receivers and tight ends now know when a player
  missed his team's last game (fx1.0: lower error at running back in each of 2023–2025, no position worse). Two other
  fixes were measured and not shipped (one hurt the order; one lowered the error by shrinking the fringe's numbers
  about a point below what they score on average). The nightly's summary and `/api/record` `history.gap` show where
  the gap is.
- JB-4: the card explains points over expected in one sentence (Usage tab, by the role lines, and the full page): "His 44 targets usually bring about 64 points; he has 44. Depth of target is already allowed for." — season to date in the league's scoring, summed over his played games with an expected value (the Stats column's own games); a back counts carries + targets; under 20, a quarterback or no expected value: no line, never a 0. The Stats column's How-to-read line says depth of target, field position and down are allowed for, and that a bad throw lowers his points, not his expected points.
- **JB-3 — Sunday keeps answering.** A request waiting on the database holds no CPU slot: its slot is given back while
  a statement runs and taken again after, ahead of new requests (on a slowed database the busy minute went from 31
  "busy" answers to none). After a new publication the server warms the house leagues' heavy screens once, one at a
  time, only while slots are free (`/api/status` `warm`). The after-publish check can pick its trade from the current
  rosters (`scripts/post_deploy_trade.py`; the PO's line).

## 2026-10-12 — the trigger says whether its token can start a run

- **PO — `ops/nightly-trigger`.** The status page read `token: set` on 11 and 12 October while no morning run started:
  the new token could read Actions but not write. The page now says **`can start a run: yes | NO — HTTP 403: …`** (a
  dispatch asked for a branch that does not exist: nothing starts; GitHub answers 422 to a token that may dispatch and
  403 to one that may not) and, under **`due today`**, whether the morning run and each game-day slot already past
  started a run (`NO RUN STARTED`). No binding needed. `node ops/nightly-trigger/test.mjs`: 10 checks.
  docs/STATUS.md § "The trigger, 12 October".

## 2026-10-12 — Wave J-A

- **PO — the merge.** `scripts/post_deploy_check.py` prints the pool's and the CPU slots' peak and longest wait after
  the trade check (information, never a failure). docs/STATUS.md § "Wave J-A".
- **JA-6 — the CPU-slot limiter, visible.** `/api/status` shows `slots` beside `pool`: size, in use, waiting, and since
  the process started the longest wait for a slot, the requests answered "busy" by route, the longest hold; a wait over
  a second or a "busy" answer is one log line. Nothing a request is answered changed.

- **JA-5 — Stats opens on the table on a desktop too.** From 900 px the controls are one row: the positions, the weeks
  as one line ("Season · weeks 1–4 ▾", the slider in place), the situation as a select, and one Filters button that
  names what is in force and opens the rest in place (the same fold as the phone's). At 1300 × 900 the first row sits
  at 416 px (was about 880) with eight rows on the first screen, eight too with a stretch, a comparison, a situation
  and two filters in force. The phone is unchanged.
- **JA-4 — small faults on game-day screens.** Waivers' top claims carry their player's news line (My Week's component and
  words), asked after the claims show (`/api/news/players`: at most four players, the feed's cache, the `read` bucket) —
  the claims never wait and no number moves on a headline. Why a player cannot play is a sentence everywhere it was a
  status in brackets: the trade's depth and refuse reason ("because his game has started"; "Jaylen Warren's game has
  started, so he cannot be moved this week"; was "(game started (bench))", "(Breece Hall Out cannot)"), the card's
  roster line, My Week's fallback. The trade's section 5 says each player's role note where the card has one (the
  Role headline, a game cut short). The Stats CSV's name already says the weeks, the comparison and the situation (JA-1).
- **JA-3 — a request never waits for a database connection it could have had.** The server's pool is 10 connections
  (it was 4 — the four CPU slots alone could take all of them, so the blog and other small reads waited behind slow
  statements after a publish); one wait for every caller (8 s; the blog's 5 s is gone); a wait over a second is one log
  line with how long, how many were in use and the route; `/api/status` shows the pool. Measured through a transaction
  pooler: no connection is held across CPU work or a provider call.

- **JA-2 — the same weeks on Compare and Matchups.** JA-1's week control closes on a phone to one line naming what is
  in force ("Weeks 3–4 against weeks 1–2 ▾"; three table rows at 375 × 812) and offers one preset when "the weeks
  before" and "the rest of the season" are the same weeks. **Compare** shows the two players' usage and production over
  the weeks picked and, with other weeks, A, B and the change ("his early weeks against his recent ones";
  `/api/compare/weeks`); the forecasts say they are forecasts and do not move. **Matchups** shows each defense over the
  weeks (points per game to the position, the rank, 1 = gives up the most, the change in rank, one game said;
  `/api/matchups/defense` with `window` / `weeks` / `vs`); the season's heatmap and every matchup word a decision reads
  keep the season. Stats' side by side opens Compare with the same weeks.
- **JA-1 — Stats: the weeks you choose, one stretch against another, and a stat week by week.** A week slider
  (`components/stretch/WeekSlider.svelte`; URL `window`, `weeks`, `vs`) replaces the week-range select: two handles
  over the played weeks (drag, a tap on a week number, arrow keys), a single week when they meet, the choice in words,
  quick picks (Season, Last 3 / 5 weeks, This week, Last 3 / 5 games); outside the phone's Filters fold whenever it is
  not the season. **Compare with other weeks** adds a second stretch (its own hatched lane; presets "the weeks before",
  "the rest of the season"): under each value its change (a share in points of share), sort by the change, a thin
  side greyed with its sizes, a headline "Biggest rise in target share, weeks 3–4 against weeks 1–2". **By week**: one
  column across the weeks, the stretch's value and a trend mark; a bye or a missed game is a dash with its reason.
  `/api/players` takes `vs=` and `by=` in the same call (validated, cached); the CSV carries both stretches and names
  the weeks and the situation.

## 2026-10-11 — Wave I-Z

- **PO — the merge.** `scripts/nightly.sh`: `sleeper-history` and `h2h` (soft), four state tables, the head-to-head's
  table in the run's summary. docs/STATUS.md § "Wave I-Z".
- **IZ-4 — news on the decision it affects.** On My Week a news item about a player in a decision (either player of a
  close call, the player a roster alert names, a "no clear upgrade" line's two) sits on that decision — its words, source,
  how long ago and what the projection does with it ("Context only: not in the projection") — at most two, the newest
  first, the rest under its "Why"; the News feed keeps only items that touch no decision and is not drawn without them.
  The trade calculator's section 5 carries the same line per player (`news` on `/api/trades/evaluate`, the feed's
  `news.recent`). Waivers' claims: cut (a new read). Nothing reads the news: the decisions, their order and every number
  are identical with the feed on and off (`test_iz4`, both paths).
- IZ-3: the player card says what he means for your roster, right under the forecast — he starts for you at a slot and by how much over the next man, sits on your bench behind whom, a free agent who would start over whom (and by how much this week) or would not, or on another team (whose) — every number one My Week's "Recommended lineup" shows (`player.roster_line`); then at most three reasons (role, matchup with 1 = gives up the most, form), each one sentence naming where to read more (`player.reasons`). The Overview reads forecast → roster line → reasons → status → actions, drawer and full page, house and on-demand leagues; no league: neither.
- **IZ-2 — a trade answers five questions in order.** The calculator's answer reads top to bottom: what changes in your starters (a lineup panel — each slot that changes, before → after, the displaced player named, the weeks under it), what they get and why they might say no (words, never a chance), what it costs beyond the players named (cut, depth, bye cover, roster spots), keep / claim / trade side by side on one basis (three totals, the claim named and its assumption), and what could change the answer (the notes on every player in the trade, the checks for their positions, what is missing; a marked place for IZ-4's news line). Lineup points, market price (its source and date) and plausibility are said apart, by name. The free calculator says what applies and what a league would add. Nothing is re-priced: the known Folk trade gives the same numbers before and after.
- IZ-1: us against Sleeper's free projections on every past week Sleeper still serves (hh1.0, the rule committed
  before any number): the nightly pulls each of 2023–2025's weeks and this season's weeks without a pre-kickoff
  snapshot once (`league-lab ingest sleeper-history`; kept apart from the record, marked as served after the week),
  re-runs the live model on 2023–2025 with only the seasons before each (`ops.h2h_ours`, once per model version), and
  grades both by position (miss, order, top-N, with an interval from resampling weeks) and on the close start / sit
  calls they disagree on, with the words ahead / level / behind (`league-lab h2h`, `ops.sleeper_h2h`); a blend with
  Sleeper's number is measured (bl1.0) and never shipped. `/api/record` gains `history`; About's record says one
  sentence built from it, with the caveat that Sleeper's past numbers were written after the games. The first numbers
  are the nightly's.

## 2026-10-11 — Wave I-Y

- IY-3: a published post never disappears because one read of the database failed: the list, a post and its pictures
  are served from the last good read while reads fail (tried again within 5 seconds, logged once by kind); a server
  that has never read the posts says "This post did not load. Try again in a few seconds." (503, never kept by a
  cache) instead of "No post at that address.", with Try again on the page. X's frame has no scrollbar (no white bar
  beside the card), lets its video go full screen, and a post opened in a background tab still shows when you look.
- IY-2: the post from X shows by itself. No button: our card (the words, the author, the date, "Open on X") from the
  first paint; X's frame is made out of sight as the block nears the screen and takes the card's place at X's own size
  once X has laid the post out (no empty box, no jump), at most 550 px wide with no white backdrop on a dark page. If
  X never answers, the card stays. A YouTube block shows the video's still under its Play button.
- **PO — round 3.** A published post answered "No post at that address" for two minutes (one failed read cached as
  "no posts"); IY-3 below serves the last good answer and answers 503, not 404, for what could not be read; X's frame
  loses its scrollbar and tries again after a give-up. docs/STATUS.md § "Wave I-Y", the second addendum.
- **PO — round 2.** Andrew: "you have to click to show it and it loads a bit weird." IY-2 below; the PO checked the
  hidden-frame swap against real X on the live page before delivering. docs/STATUS.md § "Wave I-Y", the addendum.
- **PO — the merge.** The X block's words drop the media pointer X leaves at their end (a trailing `https://t.co/…`).
  docs/STATUS.md § "Wave I-Y".
- IY-1: embed code pasted into a blog post works. X's "Embed post" code (with or without its script, one line or
  several) is read, not passed through: the post shows the words, "Name (@handle) · date", **Show the post** (X's own
  view of the post in a sandboxed frame, only after the tap, sized by X's message) and **Open on X**; YouTube's iframe
  code becomes the Play block. Any other pasted HTML stays text. The CSP's `frame-src` gains
  `https://platform.twitter.com`. Andrew's stored post renders right with no edit.

## 2026-10-11 — Wave I-X

- **PO — the merge.** `sync_to_hosted.sh` publishes `mart_player_game_situation` as a window of seasons; the console's
  Home says its total once and names its table; the console's Trade Finder says net lineup points; the review is kept
  at `docs/reviews/2026-10-10-competitive-review-and-design-plan.md`. docs/STATUS.md § "Wave I-X".
- **IX-6 — does handling a shortened game make the projection better? No (lf2.0).** Six candidates (the left-early
  game skipped, its shares taken on the field, its numbers scaled to a full game; each with the precise mark LE-A and
  the shipped LE-B), walk-forward 2021 – 2025: every one is worse on the games after a shortened game, in every season
  (+4.9% to +9.1% error); nothing ships, the projection keeps its inputs. **`project` now says the same thing twice**:
  the season snap share was a float average over an unordered group, so each build moved `prev_snap_pct`'s last bit and
  the trees' bins with it (up to 1.5 points on unfrozen weeks); it is summed exactly now. **Role alerts (ra1.3)**: a game
  he left hurt is not a smaller role (Ja'Marr Chase's and Konata Mumpfield's week-4 alerts are gone). **The projected
  target share (lf1.1)** is over his quarterback's projected passes (lf1.0's denominator counted every listed player:
  40 – 47 targets a team), one line on the card's Usage tab.
- **IX-5 — what we claim, said once and truly; a simpler menu.** The trust line names each position's verdict (a quarterback with a kicker no longer reads "no better than chance" for both; tested over all 63 position sets). "Near enough to trust" is gone: Next 4 says RB / WR / TE graded, QB a lean, K / DEF a rough guide. A kicker or defense is never Waivers' strongest move on a four-week gain (this week's gain, a rough guide, after the graded positions). "Fit" is net lineup points over the weeks. A defense's rank runs one way everywhere ("gives up the Nth-most", 1 = the most; no "toughest" numbering). Waivers names the provider, not a table. The menu: My Week · Waivers · Trades · Research (Home · Rankings · Research · Trades without a league); DFS in the ⋯ menu. The known Folk trade has a regression test.
- **IX-4 — My Week: one matchup number, the lineup it is, three decisions.** One summary in place of three figures:
  before the first kickoff "Week 5 vs X: you project 98, they project 122" labelled "Each side's best lineup by our
  projections", with the chance (no second total); once a game of either side has kicked off the live line (points in
  plus projections still to play, how many have played); the league line keeps the rank only (`cards.league_line`, the
  console's Home too). The table is **Recommended lineup**: a close call that keeps a bench player puts him in the slot
  (no "the call above keeps …" flag), its own total, and where the provider's lineup is known "Matches your Sleeper
  lineup" / "2 changes from your Sleeper lineup" with "In Sleeper now: X" on each row that differs. A call on a
  quarterback or team-QB slot whose starter is unclear — or a close one whose starter the sources disagree on — says
  "check who starts first" in the call (the review's Chicago team QB over Houston by 1.9). Three decisions first, the
  rest behind **More**; no news card without news. Both paths (`myweek.finish` / `rule_calls`; house and on-demand).
- **IX-3 — Stats: a table that opens on an answer.** Every width opens on **Key stats** (eight columns, was 14; the
  desktop opened on the 97-column Full table); named views **Production · Opportunity · Role changes · Efficiency ·
  Advanced** each answer one question (the line under the switch) in at most eight columns, IX-1's on-field shares in
  Opportunity; the Full table one tap away; the view remembered per position (`ll.stats.tables`; IM-2's one key carried
  over once). A **game situation** filter (All plays · When trailing · Within a score · When leading — IX-2's groups
  and 20-play floor) from the new `mart_player_game_situation` (player × game × situation, tested, equal to
  `mart_player_context` on every player-season): targets, target share, receptions, receiving yards, carries, carry
  share and rushing yards are split; every other column is a dash with the reason. No table name in any source line;
  "Snaps" (not "Snaps and routes") in a season with no route column; the table's box says "Filter this table by name".
- **IX-2 — the player card: who he is, a shorter Overview, his splits.** A bio line under the name (height, weight,
  age, season, college, draft) on every card; the Overview keeps one forecast (the head), loses the ratings' plain
  average and the repeated projection tiles, and speaks one role vocabulary (the Role section's); the ratings and
  "By game situation" (when trailing · within a score · when leading, with the plays behind each) are on Usage; the
  points chart and the games he played far less than usual ("Left early" only with the play-by-play's injury note;
  `left_early_kind` hurt | short) are on the game log, with his target share on the field and its sample.

- **IX-1 — a game a player left early (lf1.0).** Per game, beside the whole-game shares: the **target / carry share on
  the field** (2016 – 2025 counted play by play from participation; 2026 estimated as his targets ÷ (team targets × his
  snap share), capped at 1) with its basis, and **left early** (knowable when the game ends: snaps at most half his
  usual median and an injury note naming him or no touch after half-time — LE-B, picked by the rule committed first;
  precision 0.44, recall 0.41 against the participation truth) with its reason. Stats' "Target share on the field" /
  "Carry share on the field", the game log's mark, the card's projected target share (the live week). The projection's
  inputs are unchanged (IX-6 decides).

## 2026-10-10 — Wave I-W

- **PO — after the first live run (the trade check's 500).** The publish runs `ANALYZE` on every table it restores,
  inside the transaction, in both paths (a restored table had no planner statistics until autovacuum reached it). A
  pooled connection is waited for 12 s (`db.POOL_WAIT_S`; it was 30), then the request is `db.Busy`: 503 "busy" in
  words with `Retry-After: 5`, the pool's counts in the log. A 500 carries `kind` (the exception's class, never its
  text) and `scripts/post_deploy_check.py` prints it. `api/tests/test_iw0.py`, in the release gate. docs/STATUS.md
  § "Wave I-W" (the addendum).
- **PO — the merge, and game-day refreshes.** `ops.starter_record` in `nightly.sh`'s `STATE_TABLES` and
  `RECORD_TABLES` and the soft `starter-record` step after `context-record`. The Cloudflare Worker
  (`ops/nightly-trigger`) dispatches the nightly again at `GAME_SLOTS_ET` (default Sun 11:52, Sun 15:37, Sun 18:52,
  Mon 18:52, Thu 18:52 New York: after each window's inactives; crons :37 and :52; the morning run answers :37 only);
  it takes effect when Andrew deploys the Worker. docs/STATUS.md § "Wave I-W".
- **IW-1 — who starts at quarterback, decided by the data (sq1.0).** No hand list in force (`starter_overrides.csv`
  keeps its header) and no screen says "set by hand" or "Starter corrected". An unplayed game's starter is the
  listing unless he is ruled out (then the depth chart's first available quarterback) or the depth chart and the
  team's newest game's dropback leader both name another (then him) — S4, the most accurate of the candidates that fix
  at least 80% of the stale listings on 2025 – 2026 week 4 (0.957 against the listing's 0.951, which hindsight helps;
  10 of 12 stale fixed, 6 newly broken, named in METRICS § "Who starts, decided by the data"). Where the sources
  disagree, one sentence says whom we project and why; a decision on him stays a lean.
- **IW-1 round 3 — the PO's decision (sq1.1): S7 ships, S4 is recorded beside it, both graded.** S7 = S4, and a
  listing that neither the depth chart nor the newest game's snaps names is dropped for the depth chart's first
  available quarterback (Chicago: Caleb Williams, not Case Keenum). `ops.starter_record` keeps the listing, S4's and
  S7's picks until kickoff and grades them against the dropback leader once the game is in (`league-lab
  starter-record`); `mart_starter_check` shows it; About says "Our projected starter was the game's quarterback in N
  of M games since week 5" once a game is graded. The way back: `--vars '{starter_from_data: s4}'` (or `false`).
  `project`'s waiver solve reads the live week (the market and the replacement through `live_week.sql`). Rankings'
  "Not playing" rows stay inside a 375 px page.

## 2026-10-09 — Wave I-V

- **PO — the live week is on.** `LEAGUE_LAB_FREEZE: game` in `nightly.yml`; the five overlays in `nightly.sh`'s
  `STATE_TABLES`. `live_week.relation` names the overlay's columns (a plain scan; one JSON cast a row as the
  fallback): a live statement costs 1–3 ms over the stored read, not 77–160. Rollback = delete the env line and run
  the nightly. docs/STATUS.md § "Wave I-V".
- **IV-1 — the live week, switchable on for Sunday (fr1.1).** With `LEAGUE_LAB_FREEZE=game` every stored projection
  table a live reader reads has an overlay of its own shape (`ops.projection_live` and, new, the NFL-wide
  `projection_lines_live` / `projection_ranges_live` / `kd_lines_live` / `kd_ranges_live`: the week under way's games not
  kicked off, gated, written in one transaction; created by `db migrate`). `league_lab.live_week` is the one place a
  read becomes live: the API's every statement (`db._run`), `project`'s lineup and waiver solves; the graders keep the
  kickoff board. No overlay, or an empty one: unchanged. A game that kicked off keeps its last live number until the
  week is over. A player cleared after a frozen week's first kickoff is no longer promised "the next update".

## 2026-10-09 — Wave I-U

- **PO — the merge.** The nightly publishes with `LEAGUE_LAB_HOSTED_PUBLISH: auto` and `LEAGUE_LAB_HOSTED_CAP_MB:
  "800"` (`nightly.yml`) and its summary says which way the publication went; `sync_to_hosted.sh` waits 20 s between
  a refused swap and the fallback's restore on a hosted target; the `freeze-shadow` step runs after `project`
  (recorded, never failing the night; its table in the summary); `ops.horizon_record` is in `STATE_TABLES` and
  `RECORD_TABLES`; the editor's help line gets its lost space. docs/STATUS.md § "Wave I-U".
- **IU-4 — the gap-free publish on the free plan.** `scripts/sync_to_hosted.sh`'s `auto` swaps when two copies fit
  the plan's 1 GB (cap 800 MB, the copy's estimate × 1.2) and, when the swap stops before its commit for any reason,
  publishes by the drop path in the same run; the previous copy is kept only when the next swap still fits beside it;
  `/api/ready` asks again the moment a request finds the tables away, so a drop-path publish shows as `publishing`.
- **IU-2 — the live week after its first kickoff (fr1.0, shadow).** The kickoff board stays the record, kept where it
  is; a switch, `LEAGUE_LAB_FREEZE=week|game` (default `week`: today's rule bit for bit, 0 cells differ on a copy),
  lets `project` re-project the started week's games that have not kicked off into an overlay,
  `ops.projection_live` (created by `db migrate`; gated like the live week), which `mart_player_week_projections`
  reads before the stored row. With `week`, `project` writes only the shadow — the house-league rows that would move
  by 2 points or more, and why (`logs/freeze_shadow.json`, `league-lab freeze-shadow`; a nightly step that never
  fails the night). The evidence (rule first; the only dated news is the final injury report, so it measures the
  gate's part): MAE 4.24 → 3.25 (2025), 4.25 → 3.44 (2026 weeks 2–4) — `game` recommended after a weekend of the
  shadow. Rule and readers: docs/METRICS.md § "The live week after its first kickoff".
- **IU-5 — a grade that can reward the right quarterback forecast, and this season's own record.** The rule first
  (docs/METRICS.md § "The horizon grade that counts a missed week (IU-5)", hg1.0: a missed week counts 0 when he was
  healthy and on a roster, is left out when he was hurt or on a bye). On it rf1.0 is still not better than v3.6 (MAE
  6.899 against 6.590, higher in 5 of 5); the oracle is (5.709). New: each nightly's `context-record` stores rr1.0 —
  every quarterback's probability of starting 1–8 weeks out, v3.6's line beside the mixture's — in
  `ops.horizon_record` (kept state, about 2 MB a season) and grades it on hg1.0 as 2026's weeks are played. Nothing on
  a screen changes.
- **IU-3 — small things that made screens disagree or read oddly.** "Who should I start?" follows the trade verdict's
  starter rule: a quarterback whose team's starter was set by hand gets the call as a lean that says whom it assumes
  (unclear: no call, as before). The card says a Questionable player's measured rate ("Questionable: about 7 in 10
  play"), and its points chart says why a week he sits is 0. Trends leaves out a player who sits this week (Doubtful
  included) through the one definition, with his reason. About's saved answer re-recorded. My Week, Team and Waivers
  print a projection and a margin to one decimal like the other screens. docs/STATUS.md § "Wave I-U" (IU-3).
- **IU-1 — the Trade Finder searches on the basis; a waiver move says what it drops.** The partner search proposes and
  bounds every package on the replacement frame the verdict judges it on (`trades.partners(free=…)`; the roster-only
  ladder is no longer computed); the basis waiver move nets its drop the way the roster-only move does (season value,
  backup cover, lineup loss) and its sentence names the drop and the netting; a Finder row's reason reads the league
  screens' one note. ct1.2 → ct1.3. docs/STATUS.md § "Wave I-U" (IU-1).
- IU-6: the blog can carry a cover, smaller pictures and embeds. A post's cover (one of the editor's own pictures, `blog.posts.cover`, added by `scripts/hosted_blog.sql`; the API works without the column until the nightly adds it) is its banner, its thumbnail in the list and on the home, and its link preview (`og:image` / `twitter:image` in the HTML a crawler gets). A picture over 300 KB is made smaller in the editor's browser (the server's checks unchanged). A YouTube link alone on its line is a Play button that loads the youtube-nocookie player only after the tap; a post on X is a plain link card (no script from X). A link in a post may go to any https site (`rel="noopener noreferrer nofollow ugc"`). The CSP gains `frame-src https://www.youtube-nocookie.com`.

## 2026-10-09 — Wave I-T

- **PO — the merge and what the devs left for each other.** `decisions.best_waiver_move` and the kicker branch of
  `lineup._proposed_player` ask the gate. Four more caches are `published` (`stats`, `stats_agg`, `outlook`, the
  league `contexts`). `sync_to_hosted.sh` prints the publication id and the nightly's post-publish check waits for it
  (`--expect-publication`, 150 s at most). About's quarterback useful-decision clause is v3.6's (IT-5, re-run by the
  PO: 0.613 against 0.595 for his own record, 4 of 5 seasons; it was v3.5's 0.594 against 0.615). The alternative's
  sentence says where Waivers' first claim went when the basis search picks another one ("…; Jacoby Brissett is
  already counted in every number here (he fills a starting spot that is empty)"); every saved trade answer re-saved
  from the merged API. docs/STATUS.md § "Wave I-T".
- **IT-4 — publication.** No API connection prepares statements (`prepare_threshold=None`; `scripts/pooler_check.sh`
  runs both pooler modes); `db.one_publication` — a trade evaluation computed on one publication, a second change is
  a 503 in words; `scripts/post_deploy_check.py --expect-publication / --wait`. docs/STATUS.md § "Wave I-T" (IT-4).
- **IT-2 — the injury field at its cause, a third source, an audit line that means something.** The coming week's
  injury report only (`mart_player_next_matchup`: an older week's word is no longer this week's — 24 free-agent rows
  lose one, Kyler Murray's week-2 "Out" among them); the week's own report is the gate's third source (it rules when nothing dated
  speaks: a player Out on it is not ranked on a copy with no live feed); a frozen week's record is never rewritten
  (the routes, the lineup solve and the audit read Friday's news at read time); the audit's first line is what a
  visitor can see (must be 0), the frozen stored rows a note with names; "Questionable: about 2 in 3 play" under the
  ranked row, by position.
- **IT-3 — inside a league: the last readers, and the caveats on screen.** The waiver views, MFL's team-quarterback
  unit and the role alerts ask the one definition (`league_gate` / `availability_gate.sits`); a role alert or a
  role-up "upside" is not offered for a player who sits; the card's points chart draws 0 for the card's week of a
  player who sits, like its head. My Week and Waivers show their provenance line and the starter caveats in a
  lineup's words ("Tampa Bay's starter is unclear … check who starts before kickoff"). My Week no longer pairs a
  receiver "in place of" a quarterback when the submitted lineup still holds a player who left the roster (the slot
  chain kept him in no slot). docs/STATUS.md § "Wave I-T" (IT-3).
- **IT-1 — one basis on every trade screen.** The Trade Finder's suggestions are now the trade calculator's own answer
  for each package (the same label, gains, sentences and recommendation, the starter rule included), and "your best
  waiver move" is searched on the same comparison as the trades. One minus sign in every sentence; the calculator's
  tiles name the roster-only total other screens show; a player who sits shows why on the trade rosters.
  docs/STATUS.md § "Wave I-T" (IT-1).
- **IT-5 — the quarterback beyond next week: who still starts (a study; nothing ships).** The rule was committed first
  (docs/METRICS.md § "v3.7: the role forecast (IT-5)", with v3.6's own numbers on the same rows and the quarterback
  useful-decision grade re-graded on v3.6's rows: 0.613 against his own record's 0.595, above it in 4 of 5 seasons).
  The candidate (rf1.0: the probability that the market week's starter still starts h weeks out, calibrated, mixed
  into the line) fails three of the five clauses (2–8 weeks MAE 7.493 against 7.406, Spearman 0.4935 against 0.4948,
  useful decisions 0.603 against 0.613). No production change; the harness `scripts/analysis/it5_role.py`.

## 2026-10-08 — Wave I-S (dependability, second round)

- **PO — the merge, the lineup's second source, the caches, the workflow lines.** `availability_gate.sits` /
  `report_block`: the one question, and one week's own injury-report status asked through the gate — the lineup
  solver keeps it beside the stored record (frozen at the week's first kickoff). The caches that hold published
  numbers register as `published` (dropped at a new publication). `image.yml` runs on `tests/**`, `scripts/gate.sh`
  and `scripts/post_deploy_check.py`; `nightly.yml`'s "already published today" is New York's morning.
  `assert_waiver_moves_are_legal` no longer tests the old status field (it failed 385 legal adds on the rehearsal and
  is a hard step); `assert_waiver_adds_do_not_sit` (Sleeper's directory; a warning in the builds, an error in the
  nightly's soft availability step). The card, the watchlist row and the console's player page keep this week's own
  injury report when the live sources say nothing (`player.status_note`). Questionable is not scaled
  (docs/STATUS.md § "Wave I-S": the decisions, the rehearsal, what is not done).
- **IS-4 — what only the hosted setup can break.** `scripts/pooler_check.sh` runs the readiness probe, the API's pool,
  the usage writer, the sync's checks and the post-deploy check through a local transaction-mode PgBouncer (it fails on
  `748ff76`'s probe, passes now); a statement timeout is "query" on `/api/ready`; a new publication drops the API's
  published caches within 30 s (`memo.region(..., published=True)`); the trigger Worker counts New York's morning.
- **IS-1 — a status that rarely plays is not ranked as if it will.** Measured first (2016–2025, 520 Doubtful listings,
  6 played; 4,294 Questionable, 66.6 % played), the 25 % rule written before: Doubtful is *unlikely* — 0 this week from
  `project` with the reason, out of this week's rankings and tiers, "He is doubtful" in "Who should I start?", his
  season kept; Questionable stays ranked and says how often such players play (not scaled: the bias table goes to the
  PO). The older overlay's code sets are views of the gate. "Not playing" in two parts ("Out", "Unlikely to play"),
  the players a visitor looks for first. Kickers' league-free lines, the value without a league and the player page's
  preview are gated; the house rest-of-season mart withholds a player out indefinitely; the audit reads Sleeper's
  directory alone.
- **IS-2 — inside a league, the same "can he play" check as the public lists, with the reason beside the zero.**
  Waivers (the browse, the nightly's free agents and stashes, any league's on-demand free agents), the trade fill's
  free agents, the replacement level, the rest-of-season lineup values, the league card, the scenario expiry and the
  nightly lineup no longer read `mart_player_availability.injury_status` / nflverse's `report_status` (last week's
  game status midweek) or a set of codes of their own: they ask `availability.statuses` + `sits` (API) or
  `availability_gate` through `league_lab.league_status` (src). My Week, Team, Waivers and the league card show the
  status, its source and date ("IR (knee - acl) · Sleeper, Sep 28") beside a player who sits; the card withholds a
  projection the stored mart still holds for him. Kyler Murray (last week's "Out") is a free agent to add again in
  League of Scrubs, as the Rankings rank him. docs/STATUS.md § "Wave I-S" (IS-2).
- **IS-3 — the trade tests whole again.** The three trade-calculator browser tests parked this afternoon run again on
  trades that are legal on today's test data (a League of Scrubs package whose extra player changes the dial's label;
  a kicker for a starting quarterback, labelled implausible), re-saved from the API. docs/STATUS.md § "Wave I-S" (IS-3).

## 2026-10-08 — hotfix: /api/ready through the hosted pooler; the release gate enforced

- **`/api/ready` answered 503 on the live site while every screen worked.** The probe opened its connection with
  `options=-c statement_timeout=…`; the hosted database is reached through a pooler that refuses startup options
  (the app's own pool, same address, sends none). The probe now connects without them and sets the timeout inside
  its own transaction (`set local`). `api/tests/test_ir0.py::test_the_readiness_probe_sends_no_startup_options`.
- **The release gate blocks.** Its first run on GitHub (image #29, `748ff76`) was green in 1m 9s; `image.yml` no
  longer turns a red gate into a warning. `scripts/gate.sh` also runs `api/tests/test_ir0.py` (805 tests).
- The nightly's `availability-gate` step stays soft on purpose (docs/STATUS.md § "Wave I-R", "After the push").

## 2026-10-08 — Wave I-R (dependability)

- **PO — the merge, the starter rule on the league trade verdict, the nightly's lines.** The league trade verdict
  reads IR-1's definition for "out with no return date" (`decisions.ir2_out_indefinitely`) and applies IR-4's
  starter rule (`provenance.rule_trade` in `trades_evaluate`: starter unclear → no verdict and "No recommendation",
  the numbers stand; starter set by hand → "(a lean)"); `api/tests/test_ir0.py`. `scripts/nightly.sh`: the
  stored-board check `assert_nobody_who_cannot_play_is_projected` as a soft step before the audit (hard after one
  green night); backtests soft when a backtest record exists; the post-publish check after the sync in CI, its lines
  in the run's summary. `nightly.yml`: `LEAGUE_LAB_HOSTED_RETRIES=2`. `image.yml`: the `gate` job is advisory on
  its first day (a warning, not a stop). docs/STATUS.md § "Wave I-R" has why the audit missed Achane, the
  decisions, the rehearsal and what is not done.
- **IR-3 — releases and publication that cannot quietly break.** The image workflow runs a gate first
  (`scripts/gate.sh`: 798 decision tests with no database, ruff, the web lint, type check and build; a skip fails it)
  and builds nothing when it is red. `/api/ready` answers 200 only when the published numbers can be served, else 503
  with the reason in words; `/api/health` stays the liveness answer Render checks. `scripts/post_deploy_check.py`
  walks health, ready, a Rankings top (nobody who cannot play) and the review's trade, reconciled and reversed.
  `scripts/sync_to_hosted.sh` stamps each publication and marks the database while the tables are away; a new
  `LEAGUE_LAB_HOSTED_PUBLISH=swap` (off by default: two copies do not fit Neon's free tier) restores beside the live
  publication and switches in one transaction, with `--rollback`. docs/HOSTING.md § "Publishing without the gap",
  docs/DEPLOY.md § "The release gate", docs/STATUS.md § "Wave I-R" (IR-3).
- **IR-1 — nobody who cannot play is ranked, valued or projected.** De'Von Achane (IR, torn ACL) was the 21st running
  back on Rankings. One definition (`src/league_lab/availability_gate.py`: cannot play = IR, PUP, NFI, suspended, Out,
  no team; out indefinitely = the reserve lists; Doubtful flagged; the freshest word of Sleeper's directory and ESPN
  wins, last week's game status rules nothing). `project` gives a player who cannot play 0 in the live week with the
  reason recorded (`ops.projections.availability`, `ops.projection_lines.availability`) and no later week when he is
  out indefinitely; Rankings (week and season), "Who should I start?" ("He is out"), `/api/ros`, the free calculator
  (refuses to price him), Compare, DFS and the matchup board apply it at request time and list him under "Not
  playing" with his status, its source and time. The audit's first rule counts who cannot play and is still ranked;
  `assert_nobody_who_cannot_play_is_projected` checks the stored board.
- **IR-2 — one trade verdict.** The trade calculator's dial, tiles, week table, headline, alternative and
  recommendation now read one answer on one basis — against realistic replacements: an empty starting slot is filled
  with the best free agent for that week, for both teams, never the same free agent for both — and say so; the
  roster-only result is a labelled explanation ("If empty slots were left empty"). Sentences pair the two players of the
  same slot ("puts Folk at their K in place of Reichard"), a FLEX move is a chain, and depth has one definition (who can
  play that week; who cannot, named). docs/METRICS.md § "One trade verdict", docs/STATUS.md § "Wave I-R" (IR-2).
- **IR-4 — say what is verified, and carry starter uncertainty into the verdict** (the review's P1 3). Every analysis
  carries `provenance` (`api/league_lab_api/provenance.py`): the stored board's model version, the data's publication
  time, the weeks it covers and what has been checked for that horizon and position (graded / graded, weak / no better
  than chance / not graded, each with its docs/METRICS.md section) — on `/api/rankings`, `/api/ros`, the free trade
  calculator, the trade evaluation and the player card, and one quiet line on those screens ("Beta · " on the trade
  answers). A decision on a quarterback whose team's starter is unclear is withheld, one on a starter set by hand is a
  lean (`caveats` as data; the free calculator's verdict follows the rule; the league trade verdict's one call is
  `provenance.apply`). About lists the model's versions with their dates (the "recipe stays the same all season"
  sentence was false) and what each number has been checked against; "Beta" on the home. The trade calculator's
  horizons by position go to the record (`ops.context_grade` kind `horizon`); the useful-decision grade (ud1.0) on
  2021–2025. `ros_grade`'s quarterback sentence now says v3.6's 7.4 (was v3.5's 7.6).

## 2026-10-08 — Wave I-Q

- **PO — the merge, the nightly's audit step, the roster rule.** `scripts/nightly.sh` runs `league-lab audit-lists`
  as a soft step and folds the report into the run's summary. An override row whose quarterback is not on the team's
  roster is ignored and warned (it was a hard stop). Chicago's row ends at week 5 (the source corrected itself). The
  guard's QB floor is 0.45 under v3.6. `api/RELEASE`: the last commit of a delivery now touches a path Render's
  build filter watches (Wednesday night's push did not deploy). docs/STATUS.md § "Wave I-Q" has the findings, the
  decisions, the rehearsal of the nightly on the merged tree and the audit's first report.
<!-- ---- IQ-4 -->
- **IQ-4 — the trust guard.** The bye-week bug: nflverse's weekly roster file lists only the teams that play, and
  the projection universe, the kickers and the personnel status read "the newest roster week" across all teams, so
  once week 5's file was out every Chiefs and Panthers player had no projection for weeks 6–18 and vanished from every
  rest-of-season list, value and trade price (87 QBs from 30 teams); a team missing from the newest file now reads its
  own (history unchanged; dbt unit tests; every reader tested on the real bye week; "Bye this week" on Rankings).
  `league-lab audit-lists` prints every public list's laughable rows with reasons (exit 0; `logs/list_audit.md`).
  Kickers and defenses 2–8 weeks ahead graded (keep rule first): no better than chance → their rest-of-season list
  off Rankings behind `LEAGUE_LAB_KD_ROS`. One sentence of what we know on Rankings, `/ros` and the free calculator
  (`ros_grade.py`). Usage: a view while browsing (a `ref:` key) failed the table's checks — now counted; `rankings`
  is a screen; one retry on a connection error; failures by kind; sessions' depth. docs/handbacks/IQ-4.md.
<!-- ---- end IQ-4 -->
<!-- ---- IQ-2 -->
- **IQ-2 — who starts.** A hand-kept override list (seed `starter_overrides`: Seattle → Sam Darnold, Chicago → Tyson
  Bagent from week 5) sets the starter of unplayed games only, expires by itself once the team plays a game he does not
  lead, is checked against the team's roster (dbt, error) and warns after three weeks; the corrected quarterback's row
  says so in one sentence ("Set by hand on 7 Oct.") and keeps his tier and calls. Four sources for the starter were
  measured against who led the dropbacks (rule written first): none passes (the closest fixes 10 of 12 stale listings
  and breaks 6), so none ships; `analytics.mart_starter_check` lists every team's listing, depth chart, last game and
  injury status for a weekly check, and "Starter unclear" now reads the depth chart (12 of 12 stale listings caught
  with 27 flags, against 7 with 42).
<!-- ---- end IQ-2 -->
<!-- ---- IQ-3 -->
- **IQ-3 — v3.6: a quarterback's later weeks lean on his own record.** Baselines first: two to eight weeks ahead a
  naive line (his points per game this season and last, shrunk toward his role's mean) beat the model (MAE 7.44
  against 7.56, Spearman 0.491 against 0.473, 2021–2025); one week ahead the model beats every baseline and even an
  oracle that knew each QB's season level. Now a QB's weeks after the market week blend the model's line with that
  naive line, the weight by how far out the week is, fitted on the 3 seasons before (`calibration.horizon_blend_lines`,
  `LEAGUE_LAB_QB_HORIZON_BLEND`, on); the market week and played weeks are untouched. Judged by a rule written first:
  pooled 2–8 weeks MAE −0.154 in 5 of 5 seasons, Spearman 0.473 → 0.495; the ranges hold; RB / WR / TE untouched.
  Not "cured" (the target was 0.53; an oracle that knew each QB's season level and his role in the week reaches 0.55).
  Also: `projections._matrix` no longer turns a column unknown in the whole batch into 0 (no change on a season's batch).
<!-- ---- end IQ-3 -->

## 2026-10-07 — hotfix: rest-of-season quarterbacks

- **IQ-1 — v3.5: the weeks after the market week read a line and a starter.** A week more than one ahead had no
  betting line (the models never saw one missing, so every QB's team lost its level) and took its personnel from the
  newest played game: the rest-of-season QB list was re-ordered (top 24 by week 5 against the later weeks: 0.15). Now
  such a week reads the team's own season-so-far line (shrunk by 3 games) and the market week's personnel
  (`calibration.future_inputs`, `LEAGUE_LAB_FUTURE_INPUTS`, on). Judged by a new horizon study (2021–2025, horizons 2–8,
  rule written first): QB MAE −0.183 in 5 of 5 seasons, Spearman +0.038, RB / WR / TE not worse; three other
  candidates dropped. 2026: QB 0.15 → 0.60, Lamar #20 → #8, Burrow #19 → #10, Willis #4 → #13; Murray stays #4; frozen
  and market weeks unchanged. A warn-level guard (`assert_rest_of_season_follows_the_market_week`). METRICS § "v3.5";
  `scripts/analysis/iq1_horizon.py`; docs/handbacks/IQ-1.md.

## 2026-10-07 — hotfix: the player card's picture; headshots at the size they are drawn

- **The player card shows the player.** `GET /api/player/{gsis}` now carries `headshot_url` (`dim_player`; `None` = the
  silhouette). The web has read that key since Wave G and the API never sent it, so the player page and the drawer
  drew a silhouette for every player — on the card Wave I-P had just built around the picture. Every test accepted the
  silhouette because a test reaches no picture host; `web/e2e/ip0` answers the picture host itself and checks the
  picture is drawn. `api/tests/test_ip0.py`.
- **Headshots at the size they are drawn** (`web/src/lib/headshot.ts`, `Headshot.svelte`). nflverse's link is the
  NFL's original: 3400 x 2450 pixels, 0.5 – 0.9 MB each (measured on the live Rankings page: a 50-row list was about
  30 MB of pictures). The NFL's image host resizes on request (`…/f_auto,q_auto,w_192/…` answered 192 pixels wide):
  a Headshot asks for 128 / 192 / 256 / 320 pixels by its circle's size; if the resized picture fails it asks for the
  original once, then draws the silhouette. Any other address is left alone.

## 2026-10-07 — Wave I-P

- **PO — the merge, a nightly fix, the console.** `league-lab db migrate` creates `ops.context_record` and
  `ops.context_grade` (IP-3's block): Wave I-O listed them as state tables the migrate did not create, so the nightly
  stopped at restore-state on its fresh database. Registry rows `rankings_tier` and `start_call`. The console says
  what the web says: Matchups loses the look-ahead "best corners" expander; Trade Finder's lists are "Scoring below
  his work" / "Scoring above his work" with the grade's line; the Player page's help drops "running hot / due". An
  independent review of the merged tree (two Mediums, four Lows, all fixed in the round): docs/SECURITY_PUBLIC.md
  § 16. docs/STATUS.md § "Wave I-P" has the grades, the decisions and the evidence.
- **IP-5 — robustness and reach.** A refused or failed provider read is never kept as data: the provider clients note
  it (`league_lab.provider_trouble`), and the caches on a request path (the roster contexts My Week shares, the
  decision memos, a league's solved weeks and rest of season, the outlook) keep nothing built during one — the last
  good value is served with its own stamps, else "busy" (503) and the screen retries; an empty Sleeper directory, a
  null roster or an empty MFL body is a failure, the directory's disk copy (up to 2 days old) answers a refusal, a held
  answer past its TTL (rosters and live scores up to an hour) is served to its requester and kept by nobody, the injury
  and news feeds keep their held copy over an empty answer, MFL's id lookup refused is busy (never "MFL player 1234").
  MFL's League screen cold: the same numbers (150,736 compared, three leagues) with about 20 % less CPU (the TMQB
  starter in one pass, the window's units priced once). The look-ahead "best corners" split is gone. Player pages
  share as the player's card (from what the server already holds; never a query), the sitemap lists the 200 highest
  projections, and a page with a league in its address is `noindex`. SECURITY_PUBLIC § 15.
- **IP-3 — Trends and the role chips, graded.** Every player-week of 2021–2025 and 2026 weeks 1–4 rebuilt as Trends
  would have read it before the week (the mart only holds the season as it stands: a past week's tag read from it is
  look-ahead) and followed over his next 1, 2 and 4 games against the projection made before each. "Below expectation"
  players scored 1.2 more per game the next week than before — and did not beat their projection (−0.27 against the
  rest, −0.43 to −0.12; 11,129 player-weeks); "above" players scored 1.5 less and did not fall short of theirs (+0.36,
  +0.17 to +0.53); the record's weeks (2025–2026): no measurable difference either way. Trends stops implying "buy low":
  its head carries the record's line, the words say "what happened, and his projection already counts it". A role up
  keeps 42–70% of its move over two games and is mostly priced (+0.29 the next game, +0.07 to +0.49, not steady by
  season); a role down, no measurable effect. `ops.context_record` keeps the tag every week; `summary()` gains `trend`
  and `role` (docs/METRICS.md cx1.1).
- **IP-3 fix round — the grade wherever the app implied otherwise.** Trades' "Buy low" / "Sell high" are now
  **Scoring below his work** / **Scoring above his work** with the record's line under the heading ("Their projections
  already expect the gap to close part-way: no edge in buying or selling on it — graded on 4,282 games"); the cards lead
  with the lineup fit ("the fit, from the projections, is the reason to ask about him — not the gap"); the lists were
  already ordered by fit, not re-ranked. The player card's help drops "running hot / due". The role trend's grade shows on
  DFS (the chip's detail, "What the projection already holds") and on Stats (Role change), from the record only.
- **IP-1 — the quarterback weak spot, diagnosed; v3.4.** The home's "6.5 points off, against 5.4" set v2.0's weeks
  1–3 against v3.0's backtest; against v2.0's own first three weeks of 2021–2025 it is +0.54 (95% −0.45 to +1.62, 112
  QB-games): not a signal. QB misses are variance (no kind of quarterback has a bias; 36% of a starter's squared miss is
  his team beating or missing its Vegas total); passing TDs carry most of it. Three candidates through
  `experiments.decide` (2021–2025, both house scorings): **pt1.0 kept** — a QB's passing TDs regressed toward his
  team's implied total, on the line (MAE −0.076 and Spearman +0.0145, better in 5 of 5 seasons; `LEAGUE_LAB_QB_PASS_TD`,
  on; `MODEL_VERSION` v3.4; no new table or nightly step); rt1.0 (a rushing-TD scale) and st1.0 (the starter from what
  happened, dbt var `pn_starter_from_play`, off) dropped. `mart_projection_drift` now sets each week against the
  backtest of the model that made it (QB: 6.52 against 5.86). Found: nflverse's schedule keeps stale projected starters
  (33 team-games in 2024; SEA weeks 3–5 of 2026 list Lock while Darnold plays). docs/METRICS.md § "v3.4: the
  quarterback weak spot"; `scripts/analysis/ip1_qb_diagnosis.py`, `ip1_qb_candidates.py`; docs/STATUS.md § "Wave I-P". Fix
  round: **st1.1**, a data rule for who starts (the listing unless a repeated listing's QB, available and dropback-less,
  watched one other QB lead two games), judged on identification accuracy: fixed 11 of 49 stale listings (needed 60%),
  broke 3 (allowed 1.8) — **not shipped** (dbt var `pn_starter_stale_rule`, off); the "starter unclear" label is described
  for the screen. The home's grades call a difference only from six weeks on and outside every past season: "… — too
  few weeks to call that a difference", never "weak spot". Round 2: the label's data half, `api/league_lab_api/starters.py`
  `unclear(season, week)` (analytics `dim_game` + `fct_player_game` + `dim_player`, as of the week, `{}` on any
  failure; 2026 week 5: CHI, SEA, WAS); model versions compare by their numbers in the drift and the backtest's
  `is_current` (`version_key`; the review's L4).
- **IP-2 — rankings for everyone, and "Who should I start?"** `/rankings` (a tab while browsing, a Players sub-tab with
  a league): this week's or the rest of the season's rankings at QB / RB / WR / TE / Flex (K and DEF where the scoring
  starts them) in the bar's scoring or the league's own, the range as a bar, the defense's matchup chip (never the
  corner), who has him with a league, and **tiers** (a run the first of them outscores in fewer than 55 weeks in 100).
  Pick two to four → Compare opens on the answer in words from the ranges the week's odds draw ("Lean Olave: he
  outscores Nacua in 57 of 100 such weeks — close; either is fine.") with how sure such a call is. `GET /api/rankings`,
  `GET /api/rankings/start` (research bucket, no new relation); the home's "Every player ›" opens it; `/rankings` in the
  shell's previews and the sitemap. **Fix round**: a quarterback whose team's listed starter did not play its last game
  shows **Starter unclear** (a neutral chip, a dashed edge, his rank kept, no tier) and "Who should I start?" gives no
  call for him; no tiers on "Rest of season" (its ranges are not graded); the cache keyed by where the tone comes from
  (review L3); the "how sure" line reads the record's coverage.
- **IP-4 — the player card.** The player page and the drawer lead with a card: his picture on his team's colour, this
  week's projection as the one headline number with its range (low-end, typical, high-end) and his value in the scoring on
  screen; **ratings** — his percentile (0–99) among his position's players this season with a stated minimum sample, for
  seven or eight numbers that matter at the position, the raw number beside each, a dash and the reason under the sample,
  an overall that is the plain average of the ones shown, "not a projection" on the panel (`GET
  /api/player/{gsis}/ratings`, built on the Stats frame's cached season aggregate); **charts** — his points by week
  against the projection made before each game and its range (`GET /api/player/{gsis}/projections`, the frozen board),
  his role by week (target, carry and snap share, toggled), the game log's expected against actual; tap, keyboard and
  "Show the numbers" on each. Every section the card had stays, in two columns from 900 px and three from 1280 px.

## 2026-10-06 — Wave I-O

- **PO — the wave merged, reviewed and hardened; the corner call stops moving anything.** Four branches (IO-1 … IO-4)
  on `integ/IO`, the full suites by the PO on the merged tree (no failure `main` does not have, by name), an
  independent security review with two editor accounts and an ordinary one (nothing Critical or High; two Mediums —
  any account could bypass the outlook store's cap, one client's refused provider calls were cached as a broken
  outlook for everyone — and five Lows, all fixed in a second round). **IO-1's grade** (2,190 called receiver-games,
  as-of ranks, whole-game bootstraps): a likely shutdown corner −0.39 points against the rest (−1.39 to +0.72), a
  likely easy one −0.02 (−1.11 to +1.22), "Worth a look" +0.72 (−1.10 to +2.72) on 37 picks — no measurable effect.
  The PO's decisions: the matchup board's one tone is the defense's alone, the home's "Matchups to target" says the
  defense's sentence only, "Worth a look" is off the DFS screen with one line saying why. The PO's lines:
  `scripts/nightly.sh` (`league-lab context-record`; the record's tables kept; one outlook build per house league
  after the sync), `scripts/sync_to_hosted.sh` (`hosted_outlook.sql`, `hosted_blog.sql`), registry rows,
  `render.yaml` `LEAGUE_LAB_EDITORS` (`sync: false`). docs/STATUS.md § "Wave I-O".
- **IO-4 — the fix list and two things left twice.** My Week names "M. Washington" / "P. Washington" when two players
  on a roster share a last name (`cards.display_name` decides; nobody else changes); a submitted lineup holding a
  player who has left the roster is one roster alert per spot ("A player in your Sleeper lineup is no longer on your
  roster — set that spot again."). The matchup board moves games that have kicked off below the games to come, marked
  Started / Final, with **Still to play** the default once one has; in a real league its defense rank is the league's
  own (the heatmap's), browsing keeps the reference; the honesty line reads IO-1's context record when it is there.
  **Stats: a Role change group** — target, carry and snap share change (his last 2 games against his games before
  them, DFS's role trend, now `league_lab.role_trend` — one implementation). **Each visitor has his own share of
  Sleeper's and MFL's budget** (150 Sleeper calls at once then 60 a minute; MFL 50 then 12), set by the limiter's
  middleware, never applied to the nightly or the tests (SECURITY_PUBLIC § 13).
- **IO-1 — the context, graded; the record kept; weather on DFS.** The cornerback call and DFS's "Worth a look" were
  rebuilt for 2025 and 2026 weeks 1–4 from what was known before each game (the corner's rank in
  `mart_cb_matchups` read the whole season — look-ahead; `context_record.cb_rank_asof` rebuilds it, equal to the mart at
  season end) and graded against the projection (Half PPR, game-resampled intervals): **no measurable effect** for a
  likely shutdown corner (−0.39, −1.39 to +0.72, 99 games) or an easy one (−0.02, −1.11 to +1.22, 79), and the list was
  not distinguishable from chance (37 games, +0.72, −1.10 to +2.72). So the corner no longer counts toward "Worth a
  look" (the list is empty and says why), its chip carries its grade, and the card prints the record's sentence.
  `league-lab context-record` keeps `ops.context_record` (frozen before each first kickoff; played weeks rebuilt once,
  labelled) and `ops.context_grade`; `GET /api/context/record`; `analytics.mart_game_weather` puts the forecast
  on DFS's chips (not in the projection). docs/METRICS.md § "The context record" (cx1.0), docs/STATUS.md § "Wave I-O" → IO-1.
  Fix round: "Worth a look" is off the screen — one line from the record says why (none without it) — the corner chip
  is never coloured, and the record grades the two-favourable-signals candidate out of sample from week 5.
- **IO-2 — the League page: movement, and a link worth sharing.** Each week's outlook is kept (`outlook.snapshots`,
  `scripts/hosted_outlook.sql`: one row per league-week, replaced only until the week's first kickoff, written off the
  request path, house and saved leagues always, at most 20 new other leagues a day and 200 held, 20 weeks kept; off and
  quiet without the table); the power rankings show ▲ ▼ places and the playoff odds' change from last week's kept row
  only; **Share** on League (Sleeper and MyFantasyLeague) → `/league?league=<key>`, opened with no team as a guest with
  "Is this your league? Pick your team"; the link's preview card from what is cached or stored (never a provider call or
  a simulation); the power rankings first (`part=power`) and a market-free board for leagues not kept every night: MFL
  70587's League screen cold 12.3 s → power rankings 2.6 s, rest of season 3.3 s; **title odds** for Sleeper leagues
  whose settings describe the bracket (played out in the same simulated seasons, re-seeded when `playoff_seed_type` is
  1, as the dynasty's past brackets pair; context, not replayed) (docs/STATUS.md § "Wave I-O" → IO-2).
- **IO-3 — the blog editor.** Andrew writes on the site, on his phone if he likes: `/blog/new` and `/blog/edit/<id>`
  (**Write** in the ⋯ menu and on `/blog`, for an account listed in `LEAGUE_LAB_EDITORS` only — no password, no token;
  unset, the editor does not exist). Title, summary, tags, author line, address, the markdown body with a live preview
  through `mdDoc` (side by side at 1300, Write / Preview at 375), a toolbar with **Player** and **Players table**,
  drafts that save themselves (and stay on the device when the connection drops), a two-tab conflict shown in words,
  **Earlier versions** (the last 20 kept), **Picture** (PNG / JPEG / WebP by their first bytes, ≤ 300 KB, ≤ 50, served at
  `/blog/img/db/<id>`), Publish / Unpublish / Delete (30 days to restore), **Download every post** (the files' own
  markdown, one zip), and
  **New post from…** three starters filled from this week's numbers on Half PPR (written in, never published by
  themselves). Posts live in a new `blog` schema (`scripts/hosted_blog.sql`: `blog.posts`, `blog.revisions`,
  `blog.images`, ≤ 30 MB in all);
  the public list, a post, RSS, the sitemap and the link previews serve them beside the files. Without the schema or
  the variable the blog is exactly the files'. The Account screen shows **Your account id** with Copy. docs/BLOG.md.

## 2026-10-06 — Wave I-N

- **PO — the wave merged, reviewed and hardened.** Six branches (IN-1 … IN-6) on `integ/IN`, the full suites run by
  the PO on the merged tree (API 1,021 passed, root 1,537 passed; no failure that `main` does not have, by name), an
  independent security review (nothing Critical or High; two Mediums — the DFS slate listing rebuilt every slate on
  every call past four files, a cold League outlook grew to ~450 MB for a very large league — and five Lows, all
  fixed in a second round by the same devs). The PO's joins: `lib/api.ts` rebuilt block by block (the home reads
  IN-3's real board types), a **Home** tab while browsing, the invitation card's scoring words; `api/Dockerfile` +
  `.dockerignore` copy `blog/` and `dfs/slates/`; **`render.yaml` `plan: standard`** (2 GB, 1 CPU, $25 a month —
  Andrew's call). IN-5's pinned-clock mechanism for the horizon view was taken back out (it split the API's week
  from the console's in the suites; `db.py` and the view are exactly `967b2d9`'s). docs/STATUS.md § "Wave I-N".
- **IN-3 — matchups for everyone.** `/matchups` lays out every player at a position this week, player by player (WR by
  default, TE / RB / QB): his game, his projection and range in the chosen scoring, the defense against his position,
  for a wide receiver the cornerback likely across from him (rank, certainty, shutdown corner, his history against
  him), and one matchup tone for the two; search by name, filter by game and tone, sort by projection, matchup or
  corner, paged; a row opens the matchup evidence. With a league and a team: **My players · Everyone** (who has him).
  The screen says once what the projection counts (the defense: yes; the corner: no, ungraded). New
  `matchup_board.matchup_context` (read by DFS and the home) and `GET /api/matchups/board` (`research` bucket);
  docs/INTERFACES.md § IN-3, METRICS § "Matchups for everyone", WORDS.
- **IN-2 — the lab without a league: scoring choices, a value for every player, the trade calculator.** The reference
  key is a closed family of 160 (`ref:<ppr|half|std|espn|yahoo>[.sf][.tep][.p6][.t8|.t10|.t14]`, one parser:
  `platforms.parse_reference`); the bar's scoring picker (scoring with its rules, superflex, TE premium, 6-pt pass TD,
  8–14 teams; remembered on the device, in the URL); "No league" is gone from every surface, the API's `league_name`
  included. Every player has a value without a league — season points above the replacement level of a typical league
  of that shape (docs/METRICS.md § "Value without a league") — on the pane and the player page, with no ownership line
  and one foot line. Browsing, the tabs are Players · Trades · DFS and Trades is the calculator:
  `GET /api/trade-calc/free` (two sides by search, the gap in words with its 80% range, how much of it is one player,
  the roster-spot effect stated). The league calculator's path is unchanged.
- **IN-1 — a home page, the setup screen on a desktop, the blog.** `/home` (and `/` when no league is remembered on
  the device): the name, one sentence, "Open your league" / "Browse players" and this week's top projections above the
  fold at 375 and 1300; below, matchups to target (IN-3's board, hidden without it), how the projections have done
  (About's grades with the bad ones first, the record's line), the newest posts, the tools — every module on Half PPR,
  each hidden when its call fails. `/leagues` is only "open your league" now: the results sit beside the form from
  900 px and come into view (and take focus) after "Find my leagues". **The blog**: posts are `blog/<date>-<slug>.md`
  (front matter; `draft: true`; pictures in `blog/img/`), `GET /api/blog`, `/api/blog/{slug}`, `/blog/rss.xml`,
  `/blog/img/{name}`, `/sitemap.xml` (`api/league_lab_api/blog.py`), `/blog` and `/blog/<slug>` (copy link, a readable
  measure, tables that scroll by themselves), `lib/md.ts` `mdDoc` (headings, lists, quotes, tables, code, our pictures —
  escaped first). Link previews per path in the HTML shell (`og:*`, `twitter:card`, canonical; `web/public/og.png`),
  robots points at the sitemap. The launch post "How to read this site's numbers"; `blog/README.md` for writing one.
  `docs/BLOG.md`, docs/STATUS.md § "Wave I-N" → IN-1.
- **IN-4 — DFS without the homework.** `/dfs` opens on the week's board with the context the projection does not hold
  (the matchup from IN-3's `matchup_context`, the role trend, the betting line; each labelled "In the projection" / "Not
  in the projection" from the model's own input list) and "Worth a look" per position (context, no backtest, said so);
  published slates (`dfs/slates/`, `GET /api/dfs/slates`, `GET /api/dfs/slate/{id}`) open on their values with no
  upload; lineups take stacks (QB + 1 or 2 pass catchers, a bring-back, no defense against the QB) and a maximum
  exposure, and accept a published `slate_id`. No real salary file ships. `tests/test_in4_dfs.py`, `api/tests/test_in4.py`,
  `web/e2e/in4`.
<!-- ---- IN-5 -->
- **IN-5 — My Week says what it means, and no screen can go blank.** A starting spot nobody on the roster can fill is
  its own roster alert ("Your quarterback spot is open: Mahomes and Young are on a bye. Add a quarterback before Sun
  1:00 PM ET." + "Find a quarterback on Waivers ›"); an incoming player is paired only with one he can legally replace
  (his slot or the slot chain) — never a receiver "in place of" a quarterback (`myweek.open_spots`, `fits`,
  `open_deadline`, `more_words`). "Change needed" → **Roster alert**, "What changed" → **News feed**. Every keyed
  `{#each}` on API data takes a key that cannot collide (42 lists in 19 files); two `<svelte:boundary>` blocks in
  `App.svelte` show `ErrorCard` ("This screen hit a problem" + Reload, an `exception` event with the screen's name) on
  a render error; no "nan" / "None" id on the way out (`decisions._sid` on the alternative and the transactions,
  "None" too). The five tests that turned red at week 4's last kickoff: the view `mart_league_roster_horizon` decides
  "this week" by the database's `now()` while the suites pin week 4 — diagnosed, not fixed (a clean fix needs every
  read path, API, console and root package, on one clock). `api/tests/test_in5.py` (Andrew's morning from the
  database's week-5 rows), `web/e2e/in5`, docs/STATUS.md § "Wave I-N" → IN-5.
<!-- ---- end IN-5 -->
- **IN-6 — the League screen's power rankings and the rest of the season** (`GET /api/league/outlook`, `outlook.py`,
  `components/league/Outlook.svelte`; METRICS § "Power rankings and the season outlook", ol1.0): every team ranked by
  its best lineup's expected points per week over the rest of the season (record, points for / against, the
  record-vs-points gap in words and the schedule left beside it; no arrows: last week's board is not kept), and 10,000
  simulated seasons of the weeks left on the week's odds' own pieces — projected record with its middle 80%, playoff
  odds (wins, then points for), top seed, a bye where the bracket has byes; clinched / out only when proven; no title
  odds; MyFantasyLeague without playoff odds (no playoff team count). Replayed on 2024–25 from week 5: Brier 0.179
  against 0.245 flat. The `heavy` bucket; `memo` region `outlook`.

## 2026-10-06 — hotfix: the Team screen with two open lineup spots

- **PO — Team was blank for a roster with two open starting spots** (Andrew's, week 5: QB and TE both open, Mahomes,
  Young and Kelce on a bye). The API sent the text `"nan"` as the Sleeper id of an open spot (a frame turns `None` into
  NaN, `str()` made it a word), the screen keys its roster rows by that id, and two equal keys stop Svelte's list
  (`each_key_duplicate`): the whole screen stayed on its loading blocks. `decisions._sid` (an open spot has no id:
  `null`), the roster list's key carries the row's position, and My Week no longer says "Start Kelce out of your
  lineup" for a spot nobody on the bench can fill ("Take Kelce out of your lineup."; the full open-spot action is
  Wave I-N's). `api/tests/test_in0.py`. Found on live 2026-10-06 09:20 ET, minutes after Wave I-M's deploy; the bug is
  older than the wave (latent since the keyed list, first week with two open spots).

## 2026-10-06 — Wave I-M

- **PO — the wave merged, reviewed and hardened; the site is public from this deploy.** Five branches (IM-1 … IM-5)
  on `integ/IM`; an independent security review of the merged tree found two Highs in DFS (a quadratic salary-file
  parser and an unbounded lineup solve, both on the event loop) and four Mediums in the public hardening (a
  case-sensitive `view=` check, research priced as a cheap read, IPv6 rotation, provider caches that never evicted) —
  all fixed in a second round by the same devs and re-checked by the PO with the reviewer's own scripts.
  `render.yaml`: **`LEAGUE_LAB_GATE: open`** (`password` brings the beta password back). `sync_to_hosted.sh` windows
  `mart_player_game_advanced`. One name for a visitor (`ratelimit.client_group`: the limiter's source, IPv6 by /64) —
  the accounts' limits use it. `/dfs` with no league opens on the reference league. Accounts turn on by themselves
  (passkeys) at the first nightly after the push. Checks: API 824 passed / 92 failed (all on the known data-state
  list), root 1,462 / 4, e2e 431 (`docs/STATUS.md` § "Wave I-M" PO section).

- **IM-1 — the Stats tables' data: more metrics, every one honest.** Andrew's two empty WR / TE columns (separation, YAC
  over expected) fill once the nightly builds `mart_player_ngs_week`: on the clone all 40 of the top 40 receivers by
  targets have both, and every receiver without one had no week with 5+ targets (NGS's rule). 50 new Stats columns (51 →
  101): EPA (total, per target / carry / dropback), success rates, first downs, WOPR, RACR, deep targets and deep-target
  share, looks inside the 10, touchdown rates, yards per reception / touch, AY/A, TD / INT / sack rates, scramble yards,
  the QB's rushing share of his points, expected points and points over expected, seven more Next Gen Stats fields, and
  Pro Football Reference's weekly drops, broken tackles, yards before / after contact, bad throws and pressures — new
  `analytics.mart_player_game_advanced` (+ `int_player_game_efficiency`), PFR joined by id through `player_id_map`
  (unmapped rows counted). Every column has a `group`; presets lead with 14 columns and carry a `full` list;
  `GET /api/players.csv`. docs/METRICS.md § "More columns" (adv1.0), DATA_INVENTORY, WORDS; docs/STATUS.md § "IM-1".
- **IM-3 — the open door.** `LEAGUE_LAB_GATE` = `open` | `password` (unset: today's rule — password when
  `LEAGUE_LAB_APP_PASSWORD` is set); `open` ignores the password, `password` with no password keeps the door shut. A rate
  limiter on every `/api/` route but the health check (`ratelimit.py`: per client, keyed by an HMAC of
  `CF-Connecting-IP` on Render, buckets read 300/min burst 150 · heavy 20/min burst 20 · write 60/min burst 30, 429 with
  `Retry-After`, `LEAGUE_LAB_RATE_LIMIT=off`, `GET /api/ratelimit` to verify the keying live); the Guard
  (`security.py`: cross-site writes refused by `Origin` / `Sec-Fetch-Site`, bodies bounded, `nosniff`,
  `Referrer-Policy`, a CSP the app and GA pass with `frame-ancestors 'none'`, HSTS on https); provider errors no longer
  echo their cause; MFL redirects only to `*.myfantasyleague.com`. Reference league keys `ref:ppr` / `ref:half` /
  `ref:std` (`refleague.py`) on every research route without ownership, `needs_league` on the decision routes; the web's
  front door ("Browse the lab"), the "No league · Half PPR ▾" picker and the invitation cards; title / description /
  Open Graph / canonical and `robots.txt`. `docs/SECURITY_PUBLIC.md`.
- **IM-4 — passkeys: accounts that work with no email.** "Create an account with a passkey" (one tap, the device's own
  sheet; this browser's leagues, default, Stats views and Yahoo / ESPN connection go to the account by themselves),
  "Sign in with a passkey" on any device (nothing typed), "Add another passkey", the list with labels and last use,
  Remove (never the only way in), "Add an email" when the server has a mailer. WebAuthn with py_webauthn 3.0.1
  (discoverable credentials, user verification preferred, attestation none); challenges kept on the server (single use,
  5 minutes, bound to the browser, the site and the purpose); `LEAGUE_LAB_PASSKEY_ORIGINS` (default
  `https://isuckatfantasy.io`). `LEAGUE_LAB_ACCOUNTS=auto` now turns accounts on when the API secret is set and the
  tables exist, with the methods the server has (`passkey` once the nightly has applied the new part of
  `scripts/hosted_accounts.sql`, `email` with the Resend key). Every state-changing account route refuses another site
  (`cross_site`). docs/ACCOUNTS.md § "Passkeys".
- **IM-5 — DFS: values, undervalued players and lineups from the site's own salary file** (`/dfs`, the DFS tab; no
  league needed; docs/DFS.md). Nothing fetches salaries: the user adds DraftKings' or FanDuel's salary CSV (classic,
  showdown, full roster), parsed in one request and kept only in that browser tab. Our stat lines re-priced in the
  site's scoring (DraftKings' +3 bonuses at their odds), the range from the nearest reference scoring, points per
  $1,000, each position's salary line on the slate and every player's gap to it (undervalued / overpriced with the
  app's own reason), unmatched players listed and never guessed, an exact lineup optimiser (checked against brute force;
  1 s a lineup; cash or tournament, 1–20 lineups, always in / leave out, the sites' team rules) and the lineup-upload
  CSV (formulas neutralised). `GET /api/dfs/projections`, `POST /api/dfs/slate`, `POST /api/dfs/lineups`. Salary files
  in the tests are synthetic; the real formats wait for Andrew's upload.
- **IM-2 — the Stats tables' screen: the full table, readable without clicking into anyone.** Players · Stats has two
  views one tap apart: **Key stats** (the preset's columns) and **Full table** (every column the position has, 31 for
  WR / TE today, under group headers: Receiving · Air yards · Red zone · Next Gen Stats · …); Full table from 900 px,
  Key stats on a phone; `?view=` and remembered on the device. A table built for width (`components/stats/`): the name
  column and both header rows sticky, sideways scroll inside the box only, sort on any column (`aria-sort`), group
  toggles over the column picker, a tapped row highlighted, a dash's reason and a small sample's size on hover or tap,
  "Showing 50 of 291 — Show all" (past 100 rows only the rows near the visible part are in the page: smooth at 450 rows
  x 46 columns), **Download CSV** (`/api/players.csv` when the API has it, else built in the browser). Works on today's
  answer and on IM-1's (`group`, `full`). The search's pending write no longer lands on the next page's address.

## 2026-10-05 — Wave I-L

- **PO — Yahoo refuses the app, and the app said so wrongly.** A friend connected with Yahoo four times in three minutes
  ("Your Yahoo connection has expired. Connect with Yahoo again.") and then got "league is private or does not exist"
  for a public prize league (`1598462`; Yahoo's own page opens signed out). Render's log: four clean sign-ins, no
  league ever listed, three 404s — every Yahoo data call failing, which is what Yahoo answers an app whose Fantasy
  access it has not approved (401 / 403 `oauth_problem="additional_authorization_required"`; self-serve access ended
  in August 2026). `yahoo_client`: that refusal is `YahooAccessPending` (the `yahoo_not_configured` code: "coming
  soon", in words that say Yahoo's approval is pending and nothing is wrong with the league or the sign-in), never a
  session expiry or a private league; a non-200 on a resource that names no league is never "that league is private";
  every non-200 is logged (status, `oauth_problem`, resource, the description — no token) and kept for
  `/api/yahoo/status` (`access`, and `?probe=1` for one live call). `render.yaml`: `LEAGUE_LAB_YAHOO_ACCESS: pending` —
  `/api/providers` `yahoo_configured` false + `yahoo_pending` true, the setup screen's disabled "Connect with Yahoo —
  coming soon" with the pending words; Yahoo's own refusal holds the same state for an hour without the switch. The
  league list's "expired" note is only for a refused token now. Yahoo's attribution ("Fantasy data provided by Yahoo
  Fantasy", linked) is under every screen of a Yahoo league and on its setup card — the docs said it was; no screen
  had it (`docs/STATUS.md` § "PO — Yahoo refuses the app").

- **PO, after the deploy — MyFantasyLeague's moves verified live; the weekend's moves were missing.** Checked
  `mfl:70587` and `mfl:21861` on the live app against MFL's own transactions export: every listed move matched (time,
  team, adds, drops, blind bids), but MFL files a move made once a week's games have begun under the *next* week, so
  the newest moves — dad's two of the weekend — were not listed until MFL's week turned. `MFLLeagues.transactions`
  reads the next week's file with MFL's current week (listed under the week in progress; a later round is empty, so
  nothing shows twice). A dropped team unit on no roster was named by its id (`mfl:0667`) on the first read after a
  start: the moves are read before the names now (`decisions.moved_directory`). MFL's transactions row loses "as
  built, not verified on a live league yet" (`platforms._CAPS`, the pins in `test_ii5` / `test_ik3`, PROVIDERS, the
  il5 / il2 recordings). No trade has been seen on a live MFL league yet (`docs/STATUS.md` § "PO — MFL's transactions
  verified live").

- **IL-4 — Sleeper's player directory a quarter of its size; the Trade Finder's first answer faster.** The directory
  (Sleeper's ~12,200 players × 53 fields, 37 MB in the server live) is trimmed as it is read to the 15 fields the code
  reads, nulls dropped, text shared, one read-only copy: **38.7 → 8.8 MB** at Sleeper's size (a synthetic directory of
  that size and shape, `scripts/measure_memory.py --synthetic-directory`); the server after the four leagues **281 →
  247 MB**. The Finder prices another manager's own best waiver move only when one of his trades can still be credible
  (`LEAGUE_LAB_FINDER_LAZY_THEIRS`, default on; the other cards say "not compared" and why) and reads a league's free
  agents once instead of once per roster: a cold Finder on an on-demand league **23.5–25.6 s → 8.7–10.1 s** with the
  whole directory (8.7–11.3 → 6.1–8.2 s with the fixtures'), the same verdict and credible trades. `/api/status`
  `memory.directory`. No screen changed but those "Explore alternatives" cards' "Theirs:" line; unverified live until
  the PO reads `/api/status` after the deploy (`docs/STATUS.md` § IL-4).

- **IL-2 — MyFantasyLeague complete on dad's league.** MFL's transactions export is read (`MFL.transactions`, week by
  week, a past week cached a day; `MFLLeagues.transactions` in Sleeper's shape: free agents, waivers with the blind
  bid, trades both ways with future picks): League's "Latest moves" lists an MFL league's moves, and Waivers gains
  **"Recently added in this league"** on every platform (every team's adds of this week and last). MFL's live scoring
  narrows the week's odds the way Sleeper's points do (a starter MFL says is done counts at MFL's points; a game in
  progress keeps its range) and the League card shows each team's score so far ("8.0 so far"). The Waivers stamp line
  names the team's place in an MFL waiver order or its blind-bid balance when MFL's export carries them. The
  correctness sweep on `mfl:70587`: every rule MFL states is priced; weeks 1–2 recomputed franchise by franchise from
  our scoring: 21 of 24 exact, 3 within 2 points (team defenses: a sack count, two return TDs without a length); 0 of
  167 rostered players unmapped; slots exact both ways; the playoff team count capped at the league's size; the
  check's names read "Kansas City Chiefs". **Built from MFL's documentation on a synthetic transactions fixture — not
  verified on a live league yet** (`docs/STATUS.md` § IL-2).

- **IL-5 — accounts phase 2: connections, the watchlist, the providers' loose ends.** A Yahoo or (switch on) ESPN
  connection made while signed in is kept with the account, sealed with the API secret (`accounts.connections`;
  Yahoo's refresh token + GUID, ESPN's two cookies; never in the clear, never logged): a sign-in on another device
  re-issues the cookie from it, Disconnect deletes it, deleting the account cascades, a refused Yahoo refresh marks it
  expired; guests unchanged; `/api/account/me` lists `connections`; `ll_session`'s path is `/api`. **`/watchlist`**:
  the players saved with **☆ Watch / ★ Watching** in the drawer (signed in), each with his status today, this week's
  projection in the league on screen and free agent / rostered by whom (`GET /api/account/watchlist`, read the lean
  way — equal to the drawer's card, ~5× cheaper); a tap opens the drawer; Remove; the ⋯ entry; GA `watchlist_add` /
  `watchlist_remove` (ids only); a one-line invitation signed out. `/api/providers` follows the switches:
  `LEAGUE_LAB_PROVIDER_VERIFIED=espn,yahoo` flips a provider to supported without a deploy, `LEAGUE_LAB_ESPN_LEAGUES=off`
  says "not available right now" in place of the form. The duplicate-id rule on `mfl_id` / `espn_id` / `yahoo_id` (4
  ESPN ids in nflverse's table, all retired / free agents, now map to nobody). Root 1,258 / API 730 (4 failed on the
  clone, as on `main`) / e2e 380, 0 failed. Verified live: no (`docs/STATUS.md` § IL-5).

- **IL-3 — the week's odds graded every night; v3.3 (a receiver on a new team); the registry.** `league-lab
  grade-odds` grades the win probability My Week showed (Brier, log loss, how often the favourite won, a ten-decile
  calibration table) and the ranges (P10–P90 and P25–P75 coverage, the median's miss per position) on the decision
  record's scored weeks, per league and week and season to date, into `analytics.odds_grades`; `/api/status` carries
  the latest (`odds_grades`). First grade on 2026 weeks 1–2: 22 matchups, Brier 0.271, 80% ranges held 69.6% of 352
  starters — two weeks are noise; the nightly re-grades from week 4 with the five-knot ranges. **v3.3**: a veteran WR
  in his first games with a new team is projected about a fifth lower (k = 0.79 for 2026; one mean-unbiased scale on
  his stat line, fitted on the three seasons before, both scorings), kept by a rule written before the run: on
  2021–2025 his projection's miss fell 0.18 a game (4 of 5 seasons), its bias −0.94 → −0.41, the board not hurt;
  `MODEL_VERSION` v3.3, `LEAGUE_LAB_NEW_TEAM_SCALE=0` turns it off. Twelve metric registry rows (the odds grades, v3.3
  and seven documented families that had none) and a test that lists any METRICS family without one (`docs/STATUS.md` §
  IL-3).

- **IL-1 — the advanced-data layer (the fifth review § 10).** `analytics.mart_player_ngs_week` (NFL Next Gen Stats per
  gsis id × season × regular-season week, week 0 = NGS's season aggregate; 26,069 rows 2016 → 2026 week 3; dbt PASS 12 /
  WARN 1: two NGS players not in `player_id_map`). Players · Stats gains **time to throw**, **NGS CPOE**, **RYOE per
  carry** (2018 →), **separation** and **YAC over expected** (WR / TE: NGS publishes no RBs) — each window the mean of
  NGS's weekly values weighted by NGS's own denominator, never a mean of means; "—" with NGS's qualification as the
  reason (QB 15+ attempts, RB 10+ carries, WR / TE 5+ targets), never 0; presets QB + TTT + CPOE, RB + RYOE, WR / TE +
  separation + YACOE. The drawer's **Role** block (`league_lab.roles`): his last 2 games against his earlier ones (a
  change named only past one s.d. of the earlier games and a floor; else "steady" / "too early to say"), his share of
  his position group's opportunities against its points in the league's scoring ("production ahead of his volume" /
  "volume ahead of his production" / "in line"), and the games a positional teammate missed while on the roster (2024
  on, same team, 2+ games or "no games without X to go on") — words about the past, no probability, no model change.
  For the PO: `player_team_history` into `SLIM_TABLES` (sync); nothing for the nightly.

## 2026-10-05 — Wave I-K

- **PO (the merge, 2026-10-05 12:30 ET).** The accounts block in `scripts/sync_to_hosted.sh`; the accounts schema on
  the sandbox's main database; the setup header names all four platforms. Root 1,263 / API 722 / e2e 366, 0 failed.
  ESPN and Yahoo ship labelled **unverified** until the PO opens a live league after the deploy; the ESPN private
  switch is off; Yahoo's button is "coming soon" until Andrew's app registration; accounts are off until a Resend key.

- **IK-3 — ESPN and Yahoo in the setup flow; the four-provider seam; the id-map audit.** The `Router` dispatches
  `espn:<id>` and `yahoo:<game>.l.<id>` keys to IK-1's and IK-2's adapters (a provider not set up answers in words,
  never a 500; Sleeper / MFL answers unchanged); `/api/leagues?espn=` / `?yahoo=` / `?yahoo_me=1` with specific errors;
  `/api/providers` says `espn_private` / `yahoo_configured`; ESPN and Yahoo "as built, not verified on a live league
  yet" on every feature. `/leagues` offers four platforms: ESPN by id or link ("Private league?" only behind the
  server's switch, off), Yahoo by "Connect with Yahoo" → your leagues → My Week ("coming soon" until the app is
  registered); remembered with "· ESPN" / "· Yahoo". The audit: ESPN and MFL ids cover every rostered skill player;
  nflverse has no `yahoo_id` for any 2025 / 2026 rookie. Usage counts ESPN / Yahoo views. Unverified live: everything
  ESPN / Yahoo (`docs/STATUS.md` § IK-3).

- **IK-1 — ESPN leagues on demand (unofficial).** A public ESPN league opens by its id or link (`espn:<id>`):
  `league_lab.espn_client` reads ESPN's own web endpoints (`lm-api-reads.fantasy.espn.com/apis/v3/games/ffl/…`, the
  views `mSettings`, `mStatus`, `mTeam`, `mRoster`, `mMatchupScore`, `mTransactions2`, `kona_player_info`, as the
  open-source client cwendt94/espn-api documents them) with TTL caches, a 30-a-minute budget and the answers trimmed to
  what is read; `league_lab.espn_leagues.ESPNLeagues` serves the league in Sleeper's shapes — ESPN's lineup slots (OP as
  superflex, D/ST as the team's defense, IDP / P / HC left out and said), its scoring on Sleeper's keys (what is
  approximated or not priced listed on the card), rosters with ESPN's starters, the schedule and points, adds / drops /
  trades. Private leagues are in the code behind `LEAGUE_LAB_ESPN_PRIVATE` (**off**): the user's own `espn_s2` /
  `SWID` cookies, sealed into an `ll_espn` cookie in their browser, never stored or logged. `LEAGUE_LAB_ESPN_LEAGUES=off`
  is the kill switch. Synthetic fixtures `espn:4242` (public) / `espn:5150` (private); **not verified live** — the PO
  checks after the deploy (STATUS § IK-1), and Andrew needs any public ESPN league id for 2026.

- **IK-2 — Yahoo leagues through Yahoo's official API** (as built, **not verified live**). *Connect with Yahoo*
  (OAuth 2.0: `GET /api/yahoo/connect` → Yahoo's consent → `/api/yahoo/callback` → back to `/leagues?platform=yahoo`)
  keeps the manager's Yahoo tokens only in an encrypted `ll_yahoo` cookie on his device (`LEAGUE_LAB_API_SECRET`; never
  logged or stored); `yahoo_client` reads the Fantasy Sports API (settings, teams, rosters by week, scoreboard,
  standings, transactions, free agents, my leagues) with one normaliser for Yahoo's nested JSON, Yahoo's stat ids on
  Sleeper's scoring keys, W/R/T → FLEX and Q/W/R/T → SUPER_FLEX, a per-manager cache and a budget; `YahooLeagues`
  serves `yahoo:461.l.4242` in Sleeper's shapes (starters exactly where Yahoo seats them; `yahoo_id` from nflverse's
  table, else by name, else listed). Every read needs a connected manager, even for a public league (Yahoo's OAuth 2.0
  has no app-only token). Without `LEAGUE_LAB_YAHOO_CLIENT_ID` / `_SECRET` the connect route answers 503
  `yahoo_not_configured`. Synthetic 12-team superflex fixture league; it prices and solves through the real pipeline.
  `docs/YAHOO_TERMS.md`, HOSTING § Yahoo (Andrew's app registration). No Sleeper / MFL number moves.

- **IK-4 — accounts, phase 1 (built, off until the Resend key is set).** Sign in with an emailed link (no password;
  `/account`, the ⋯ menu, a line on the setup screen): the leagues, the team in each, a default league and the saved
  Stats views follow the account — a fresh browser that signs in gets them and opens the default league's week with
  no setup (the fifth review § 9's acceptance; `web/e2e/ik4` at 375 / 1300). `scripts/hosted_accounts.sql` (schema
  `accounts`, the design's eight tables, the app role's grants on those only), `api/league_lab_api/accounts.py`
  (`/api/account/*`, `ll_session` 90 days and revocable, limits 5 / address / hour, 30 / IP, 90 a day), `db.run_rw`;
  the link's token rides in the URL fragment and is never logged. Without `LEAGUE_LAB_RESEND_API_KEY` nothing shows.
  For the PO: the `sync_to_hosted.sh` lines, Resend + four DNS records (HOSTING § "Accounts"). Verified live: no.

## 2026-10-05 — Wave I-J

- **PO (the merge, 2026-10-05 01:50 ET).** `MALLOC_ARENA_MAX=2` / `MALLOC_TRIM_THRESHOLD_` in the image; the memory
  script re-run on the merged code: four leagues 404 → 272 MB. Render's auto-deploy trigger (`checksPass` → `commit`)
  is left to Andrew (the PO's tooling will not change a CI gate); until then pushes are deployed by hand.

- **INF-2 — the memory diet** (Render ran out of its 512 MB on Sunday 2026-10-04). Every in-process cache is now a
  region of one byte budget (`league_lab.memo`, `LEAGUE_LAB_CACHE_MB`, default 64; least recently used out first,
  TTLs kept), text values are interned at the fetch and `numeric` read as float, one projections Board per week is
  shared by every league (its raw rows not kept beside it), the cache hands out copy-on-write copies, and the server
  `malloc_trim`s after a request. Four leagues: **405 → 276 MB** on the PO's script (272 with `MALLOC_ARENA_MAX=2`,
  the Dockerfile line for the PO; the server alone 243); a fifth league and two more rounds of all five hold at ~308.
  `/api/status` gains `memory` (RSS, the budget by region), the console's Data Status page one line,
  `scripts/measure_memory.py` re-measures, DEPLOY § Memory. Same answers: no test re-pinned.

- **II-6 — the presentation list.** Waivers' top three: the name wins — a narrow card (three across at 1300, the drawer
  open, a phone) puts the gain and its label under the name ("+9.8 WEEKS 4–7 IN TOTAL"), the name wraps and is never
  cut ("Tyler …" before), no badge under the label (`ClaimCard`, a container query). Trades says "No compelling trade
  found" once: the answer at the top; the Finder adds nothing for Any, and one line of that position's reason under a
  position chip. Closing the drawer (×, Escape, Back) keeps what the screen wrote to the URL while it was open — a search
  typed just before the tap, a filter changed beside it — still one history entry per screen (the router's pop hook).
  `e2e/app.spec.ts` (the live-API suite) follows the drawer (a tap → the drawer, `pane-full` → the page); the II-4
  recording re-recorded at the pinned clock (its words differed). Fixtures e2e 344 passed. For the PO: web only; the
  live-API suite was updated blind (type-checked); the re-record's injury-check stamp is real time.

## 2026-10-04 — Wave I-I

- **PO (the merge, 2026-10-05).** The pinned clock lands (`league_lab.clock`, `LEAGUE_LAB_NOW`; both suites pinned to
  2026-10-03 16:00Z — API 630 passed, 0 failed on a Sunday evening); Google Analytics 4 wired (`G-HJWGHZ79BG`, no PII,
  `LEAGUE_LAB_GA`). The Waivers answer on the API is the web's `topIntro` (API, console and web agree); the replacement
  chain keeps the shown lineup on ties (no phantom swap of two tied defenses); the drawer counts a GA `select_content`
  once; `metric_registry` seeded (+8 rows). Known and left: Waivers' top-three card names squeeze beside an open drawer
  at 1300; the Trades screen says "No compelling trade found" twice.

- **II-0 — the calculation audit (the fifth review § 1).** Team's "Strength by slot" compared a starter's projected
  points with every roster's *margin* (Puka 14.8 against "average 5.0, best 7.3"); it now draws one bar per starting
  slot (RB1 and RB2, each FLEX apart), the player you start there against every roster's starter at the same slot, in
  the same points — the best is never below a member — with each position's starters added up and usable depth (the
  bench's own best lineup, not its raw points) under the bars (`/api/team` `strength_by_slot`). A replacement is a legal
  chain: "Bhayshul Tuten (RB) moves from FLEX to RB; Michael Wilson (WR) fills the open FLEX" (`lineup.replacement_chain`,
  locks kept: a locked FLEX stays put, a locked bench player never comes in; after a kickoff since the build the card's
  number is the re-solve's). Full names when two players on a roster share one (`cards.display_name`). The partner
  card says a losing week ("loses 0.5 this week but gains 7.2 over weeks 4–7"), never "Nothing changes this week"
  beside its own −0.5 (`trades.week_story`).

- **II-1 — credible trades.** The Finder promotes a trade only when it is legal, beats **both** teams' own best
  alternative by a starter point (every empty slot — a bye — filled from the free pool for both sides, never priced at
  zero) and is a plausible offer (a kicker or defense for a starter is not, derived from the league's slots and free
  pool; nor a trade that takes much more season value than it gives); otherwise "**No compelling trade found**" with the
  reason, the rest under "Explore alternatives". Each card: the label (plausible offer / a roster-fit idea /
  implausible), both lineup effects, required drops, depth, both waiver alternatives (guaranteed or a claim), why they
  might consider it, reasons they might refuse — no probability. The review's Folk package is a regression fixture:
  Implausible, not promoted.

- **II-2 — one player viewer everywhere: the drawer.** Every player name on a league screen (Players, Waivers,
  Receivers, Team, Season, Trades, League, Matchups, My Week, search, names inside sentences) opens the same drawer —
  beside the screen from 900 px, a full-height sheet on a phone — and the screen under it keeps its search, filters,
  sort and scroll. A compact first view in four sections (Overview · Usage · Game log · News), Expand (a larger view
  with every section), Add to compare, Full player page; Escape, × and browser Back close it and focus returns to the
  name that opened it. Waivers' free agents offer Evaluate add / drop from it. The research screens no longer re-mount
  when the drawer opens.

- **II-3 — Players · Stats: one research table with WR / TE, RB and QB presets, and a data inventory.** Receivers is
  the WR / TE preset (`/receivers` redirects; role cards at `/receivers?view=cards`); windows (season, last 3 / 5 games
  played, last 3 / 5 calendar weeks, a week range), totals or per game, whose players, NFL team, minimum games / opportunities, a column
  picker with definitions, sticky player column and header, saved views, 2–4 side by side. Shares over several games
  are summed numerator / summed denominator; unknown is — with the reason; routes are unavailable in-season (said).
  `docs/DATA_INVENTORY.md` lists every column: 15 verified present, 29 derived, 2 planned, 2 unavailable.

- **II-5 — one setup flow; what each platform gives, said; ESPN and Yahoo researched; accounts designed.** The league
  screen is one **Fantasy platform** choice (Sleeper / MyFantasyLeague, remembered, `?platform=`) → the username or the
  league link → the league → the team → My Week, with "where do I find it?" and an example per platform, specific
  errors with the fix ("That Sleeper username does not exist: “x”.", "MFL league 70587 is private or does not exist. Ask
  the commissioner to allow API access…"; `code` / `fix` on the API's 404s), a Sleeper league by its link
  (`/api/leagues?sleeper=`), a team picker where you have no team, and "No account needed". `platforms.capabilities()`
  (`/api/providers`): eight features per provider, said instead of substituted — League's moves on an MFL league read
  "Transactions: not available for MFL leagues yet." `docs/PROVIDERS.md` (the matrix; ESPN: public leagues read-only at
  most, not built, never login cookies; Yahoo: after accounts and Yahoo's approval) and `docs/ACCOUNTS.md` (the model;
  sign-in by an emailed link, ~$0 at beta scale).

- **II-4 — the copy standard, Season's three views, news as a decision feed.** Rates say "per game / per target / per
  week" everywhere (`scripts/copy_standard.py`, WORDS.md § "The copy standard" with each metric's denominator; Carry
  share defined on the card). Season is **My roster outlook** (default) / **Potential upgrades** (before acquisition
  cost: the add / drop or the trade is the next step) / **Rest-of-season projections**, each with its counterfactual
  said — the numbers unchanged; injury cover apart. My Week's "What changed" items say the decision status
  (Recommendation changed / Watch for confirmation / No action currently indicated), the forecast status ("Included
  in the current projection" only with a recorded update; context only; update pending), why it matters here and the
  next step; the home runs decisions → changes → lineup status; three clocks (data built · injuries checked · news),
  never a stale warning. Waivers' top claims say when they help (this week / a bye / later / stash) and name the
  claims competing for one spot; Team's depth defined; League's luck and hindsight words.

- **INF-1 — a pinned clock for the suites; Google Analytics.** `league_lab.clock.now()` (an in-process pin, else
  `LEAGUE_LAB_NOW`, else the wall clock — unset in production) now decides the locks and the decision week on the
  request path (`anyleague`, `decisions`, the card, `lineup.build`, events, PlayerWire, `app/lib/ui.first_open_week`,
  `app/lib/cards` — whose `kicked_off` was the database's `now()`); the stale rule and every fetch / write stamp keep
  the real time. Both suites run at Saturday 2026-10-03 16:00 UTC: on a Sunday evening during games, on the main
  database, the API suite is 575 passed / 0 failed (`main` in the same minutes: 54 failed) and the root suite 1,141
  passed / 0 failed (`main`: 2 failed); IH-2's three xfails are plain passing tests. The web app sends Google
  Analytics 4 (property 557285408, `G-HJWGHZ79BG`) page views, screen views and a few taps — ids only, only after
  sign-in, only from isuckatfantasy.io (`LEAGUE_LAB_GA=off` removes it at build time); About says so; no cookie
  banner for the password-gated beta (PO call). HOSTING § "Usage" → "Google Analytics".

## 2026-10-04 — Wave I-H

- **PO (integration).** Five packages merged (M6, V-2, IH-1, IH-2, IH-3 below). On Andrew's word the stale banner
  never shows to a league-mate (the state stays on `/api/health`, `/api/status` and the console); the nightly gains
  the failure summary step and `LEAGUE_LAB_RECORD_MFL`; registry rows `decision_market_edge`, `week_win_probability`.
  Root 1118 / API 518 / e2e 271 (plus the Sunday-afternoon clock failures that `main` shares).
- **M6 — v3.2: a rookie's first games are projected from his draft slot, on the stat line, and on by default.** M5's
  cold-start prior moved onto the line itself (`calibration.blend_lines`, before anything is priced): the house board,
  the NFL-wide line, the ranges and every on-demand league now carry the same number for a player in his first three
  games (re-measured on the line: cold rows' MAE RB −0.09 / WR −0.31 / TE −0.34, 4–5 of 5 seasons — kept, so
  `LEAGUE_LAB_COLD_START` defaults on). Veterans on a new team measured three ways, none kept (STATUS § M6). The nightly
  builds the prior's fitting rows itself (`calibration-oof`, a no-op once current; `ops.calibration_oof` travels).
  "Why this number" prices its pieces in the week's own mode. The record's Sleeper side is priced at the odds in an
  EV week (`ops.market_record`), like ours.

- **V-2: the decision record, personal and live.** The Team page's "Your calls this season" (what you started, what
  our lineup would have scored, the best possible, each close call and how it landed; `/api/record?league=&team=` →
  `decisions.team`, the console's Record page too), "had you started Sleeper's projections" next to ours
  (`ops.decision_market`, `league-lab validate`), the news-affected weeks from the event store's status moves (the
  injury report stays the fallback), and MyFantasyLeague leagues in the record: the on-demand lineup frozen before
  kickoff (`LEAGUE_LAB_RECORD_MFL`), graded from MFL's own weekly results — dad's league shows weeks 1–3, rebuilt.

- **IH-1: the product says when it is stale; the operator hears when the nightly fails.** One rule
  (`league_lab/freshness.py`: the newest projections' fit older than 30 hours): `/api/health` `stale` + `age_hours`,
  `/api/status` `nightly` {as_of, age_hours, stale, limit_hours, words}; My Week's one line above the actions
  ("Yesterday's numbers: the morning update did not run. Injury statuses are still live."), the footer's "Updated …"
  and the console's Data Status page say the same. The web app's error states: `components/ErrorCard.svelte` (the API
  down, a 500 naming `/api/status`, still waiting after 25 s — each with a Try again that really asks again) on My
  Week, the first screen, Trends, Receivers, Players and Compare; "Signed out — sign in again" on a 401 after sign-in;
  a 500 from the API is the contract's plain words. `scripts/nightly_failure_summary.sh` for a proposed `notify` step
  (the failing stage, published or not, the last 40 log lines; the PO wires it); GitHub's failure email to the run's
  actor (Andrew) in HOSTING § 5; the trigger's page reports the last dispatch (an optional KV binding `STATE`).
  Events retention: `hosted_events.sql` prunes superseded news / briefs after 120 days and availability after 400.

- **IH-2: the small opens from I-G.** A dropped MFL team unit has a season value and a replacement (IG-1's
  `unit_market` in Waivers' drop cost): a kicker claim now drops the kicker it replaces (dad's league teams 2, 4, 6,
  9, 10, 12; team 8 has an open spot and does not move); a trade verdict with an uncounted player leans on nothing;
  the console's stash card reads the nightly's claim / watch (one source for the watch words); the Team page says when
  MFL's roster was read; Sleeper's `daily_waivers_days` decoded ("Claims run every day except Saturday at 5:00 AM
  ET"); a Questionable starter shows once in "What changed"; availability events carry their `game_key`.

- **IH-3: the week's win probability, as information.** My Week says under the opponent line how often your starters
  outscore his ("This week is a coin flip: 53%, 120 to 117 expected."; one line per game of a double header; "2 of your
  9 have played, 3 of theirs" once games are in), and the League screen shows both teams' chance for every game of the
  week (`/api/league/week-odds`, asked after the screen shows). Both lineups' ranges, centred on the projections, one
  copula with D6's teammate / opponent correlations across both sides, played games at their actual points; calibrated
  on 308 house-league matchups of 2024–2025 (a shrink toward 50%: Brier 0.2395 against a coin flip's 0.25; the
  favourite predicted 58.0%, won 57.5%). It never picks a player: the cards still decide on expected points.
  METRICS § "Win probability — the week".

## 2026-10-04 — Wave I-G

- **The nightly's trigger.** GitHub's schedule started every nightly 3.5–6 hours late; `ops/nightly-trigger/` (a
  Cloudflare Worker on a cron) dispatches the workflow at 07:37 ET and re-checks at 09:37 / 11:37 (HOSTING § 5 "The
  trigger"); the workflow's own schedule stays as the last resort.
- **PO (integration).** Six packages merged overnight (M4, M5, IG-1, IG-2, V-1, IG-3 below); the registry rows
  `decision_edge`, `decision_regret`, `call_calibration`, `unit_season_value`; the flip of `LEAGUE_LAB_EV_PRICING`
  ships (the nightly's env only — Render untouched; the first nightly after the push prices weeks 5–18 at their
  odds, week 4 stays flat and frozen); v3.1 measured and left off; the hosted copy gains `mart_decision_record`,
  `mart_decision_calls`, `ops.lineup_record` and the `events` schema. Root 1082 / API 548 / e2e 222.
- **M4: the record says how it was priced, and every screen prices as the record does.** `ops.projections`,
  `ops.projection_ranges` and `ops.projection_backtest` carry `pricing` (`flat` | `ev`); `LEAGUE_LAB_EV_PRICING` is now
  an override and, when unset, the newest build's label decides (a frozen week keeps its own), so My Week, Waivers,
  Trades and the player card can no longer disagree with Trends and the record over the bonuses; "Sleeper's
  projection" is priced the same way; `/api/record` and About say "Weeks 1–4 were priced flat; from week 5 the bonuses
  are priced at their odds." The flip is the nightly's env alone (a separate commit: "M4: the flip"). Fixed on the
  way: the scenarios' base under expected-value pricing (it would have failed the first nightly after the flip).

- **M5 — v3.1 measured, nothing switched on.** Three candidates through the walk-forward harness, each behind its own
  switch (off): the ranges fitted on the graded points (`LEAGUE_LAB_RANGE_TARGET=graded`: the 2-point and long-TD
  points the record grades were outside every range), a level for the fringe (`LEAGUE_LAB_FRINGE_LEVEL`) and a
  draft-slot prior for a player's first games (`LEAGUE_LAB_COLD_START`). Kept: the graded target at QB (interval score
  −0.007 in the dynasty, coverage closer to 80%) and the cold-start prior at RB / WR / TE (their first three career
  games' MAE −0.16 / −0.31 / −0.30, 4–5 of 5 seasons); dropped: the fringe level (its miss changes sign by era). The
  harness table and the rules: STATUS § "Wave I-G" (M5), METRICS § "Calibration of the top" → "v3.1"; the rows in
  `dbt/seeds/feature_experiments.csv`.

- **IG-1** — team units count: MFL's team QB / team kicker get a season value above the best free unit of the same kind
  ("Houston Texans QB + Tuten for Rice" no longer says "Not counted"); the Finder leaves out trades on the season-value
  gap, not the raw rest-of-season totals; a player with no projection shows a dash and "no projection", never 0.00
  (the API sends null; My Week says how many starters its total counts at 0).

- **IG-2: the event store.** The server keeps what it learned and showed — each injury-report status move (ESPN /
  Sleeper), each ESPN headline and PlayerWire brief a screen showed — in `events.events` (keyed by player, team and
  game; source URL, publication / effective / ingestion times, superseded), written off the request path by one
  writer thread (`scripts/hosted_events.sql`, run by the sync after U-1; `LEAGUE_LAB_EVENTS=off`). My Week's "What
  changed" reads it: a status line cites its source, the report's time and the player's ESPN page; his PlayerWire brief
  shows there too. The matchup evidence's missing corners carry the event and its URL. `/api/status` → `events`;
  `/api/events?league=&team=` for QA; About says what is kept (docs/HOSTING.md § "Events").

- **V-1: the decision record — what our lineups would have scored, graded.** `ops.lineup_record` keeps the lineup
  the app recommended for every team before each week's first kickoff (the projections' freeze rule; weeks played
  before it existed are rebuilt once from the frozen projections and labelled so), with the cards' closest calls and
  their odds. `league_lab.validation` and the marts `mart_decision_record` / `mart_decision_calls` grade it: the points
  our lineups would have added over the ones started, the best lineup in hindsight, how the coin flips landed against
  their percentages, the lineups whose starter's injury report changed after the build. `/api/record` carries
  `decisions`; About and the console's Record page show "Our lineups against the ones started"; `league-lab validate`
  writes and grades (a nightly step proposed).

- **IG-3, the small opens.** The nightly's upside stashes name their drop by IF-1's cost (`choose_drops`) and say
  claim or watch on the row, so the mart and the screen agree; Waivers says when claims run, from the league's own
  settings ("Claims run Wednesday 3:00 AM ET (rolling waivers); players lock at their own kickoff — the next game
  starts Sunday 1:00 PM ET", MFL: first come, first served / "see MFL"); My Week for an MFL league says when MFL's
  rosters were read ("MFL rosters updated 4:05 AM ET ›"); About puts the MFL grade's qualification under the headline
  grade; `usage.events` keeps 180 days (the sync deletes older views); the console's page guide lists Usage.

## 2026-10-04 — the product is isuckatfantasy

- **Renamed.** Everything a manager sees — the sign-in screen, the top bar, the home-screen icon and its mark ("isaf"),
  the page title, the manifest, every sentence that named the app ("isuckatfantasy never changes your lineup or
  claims…") — now says isuckatfantasy (`web/src/lib/brand.ts`, `api/league_lab_api/settings.py:APP_NAME`). The
  codebase, the package, the environment variables, the roles, the repository, the Render service and the research
  console keep the name League Lab. The domain follows (Andrew).
- **CI.** The image workflow's smoke step and `scripts/smoke.sh` check the served page for the product name (the
  rename's first run failed on the old title; the image was not pushed, so that deploy was by hand).
- **N2 merged** (branch `playerwire-integration`, cut before Waves I-E/I-F; the PO resolved it): PlayerWire's briefs
  lead the news line and ESPN fills the rest in IF-4's order — every item carries `kind` ("playerwire" | "espn") and
  `about` (a brief is his by id: "player"); N2's own entry is below under 2026-10-03.
- **Fixed.** Compare (`/api/research/compare`) answered 500 whenever both players had an adjusted rank: the PO's I-F
  verdict words import `cards.rank_words` relative to `app/lib`, and the API loaded `matchups.py` outside applib's
  package (`research._load_matchups`); it is a member of that package now, as on the console.

## 2026-10-03 — Wave I-F

- **PO (integration).** `mart_waiver_moves` carries the drop's cost pieces (the rows fill at the next nightly; older
  rows are re-ranked on read); the Compare verdict's adjusted ranks read in one direction in words ("9th-fewest WR
  points allowed by Worthy's"); three registry rows (`drop_cost`, `trade_beyond_alternative`, `matchup_personnel`).

- **U-1 (usage tracking).** The web app counts screen views — which screen, which league and team number, when —
  in `usage.events` on the hosted copy (a schema the nightly never drops; `scripts/hosted_usage.sql`, run by the sync
  after the restore): `POST /api/usage` (beacon, 204, behind the password, 1 a second per browser-day with bursts of 5,
  `LEAGUE_LAB_USAGE=off` stops it), one explicit read-write transaction on its own connection while the app role stays
  read-only; no names, usernames or IP addresses. Read it on the console's Usage page or `GET /api/usage/summary`;
  About says so in one line.

- IF-1: waiver drops are valued before they are prescribed — each drop's cost in pieces (lineup loss with the claim, depth, later starts, season value above the waiver wire, upside); the cheapest drop per claim, one alternative and why (Carlson for McPherson, not Harrison); "No claim is worth a roster spot this week"; stashes say "watch" instead of a drop; `best_waiver_move` for the trade finder.

- **IF-3 (matchup evidence and current personnel).** A defense's rank against receivers now comes with the corners it
  was earned with: Compare, the player card / pane (under "Next:") and Matchups' cornerback rows say the history
  (games, period, scoring, not adjusted for the offenses faced), what changed (a regular corner on IR / out per the
  ESPN–Sleeper overlay with its source and date, or no longer on the depth chart; who starts instead, ranked or
  "unranked (insufficient snaps)"), what it means ("the historical rank is less representative this week") and that the
  forecast does not know it ("contextual only; not in the forecast"). A changed defense never breaks a coin flip or
  leans the compare's verdict; `cards.decision_cards` carries `matchup_uncertain` for My Week. No number moved.

- **IF-2: trades compete with the simpler alternatives.** The Trade Finder ranks trades by the starter points they add
  beyond your best waiver move over the same weeks, says it ("+14.6 over weeks 4–7: 1.8 more than your best waiver
  move"), marks the ones that do not beat it ("Below your best waiver move") and keeps a reason only from the numbers;
  the headline is the first card; every card and the calculator show the week-by-week strip for both sides. The
  calculator names its numbers (projected points, starter points, backup coverage, season value above replacement)
  and labels the raw rest-of-season totals "not a fairness test".

- **IF-4 (the decision-quality review § Priority 4).** My Week keeps a close call in view when the lineup already
  follows it — "Tuten or Williams at FLEX: a coin flip, 0.3 points apart; your lineup has Williams — no clear upgrade.
  Compare ›" and "No clear upgrade elsewhere." instead of "nothing to change" —, adds What changed (the injury
  report's moves and the week's news from the last 24 hours, the source and the time on each), names each margin's
  comparator ("over Lloyd" / "no eligible reserve"), shows only the bench in the bench expander and "Updated … ago"
  in the footer; the pane leads with the decision (the week by week, the season numbers, the new schedule table and
  the game log behind expanders); Compare bolds only what bears on the call; "Typical range" everywhere; the role line
  says "not enough games to say" or "role steady over N games"; empty tiles are defined; the news line shows the item
  about him first ("League news" for an article-level headline); the matchup rank in words ("12th-fewest WR points
  allowed"); no "expect him to pick up". No number moved.

## 2026-10-03 — Wave I-E

- **PO (integration).** The trade verdict says what each starting lineup gains and what the season value says —
  never a guess at the other manager's answer ("expect a no" / "worth offering" are gone); the three strongest
  waiver claims are ordered by this week's gain, which they now lead with; when a close call's injury tiebreak keeps
  the healthy player, the lineup table's two rows say so ("Questionable — the call above keeps Addison here for
  now") instead of reading as the opposite; the 70587 e2e answers re-recorded.

- **IE-0: MFL behaves correctly (the casual-user review's P0s).** The trade calculator keeps every asset of a package:
  a provider key such as `mfl:0682` (the Houston Texans QB unit) is opaque from the link to the answer, so the Finder's
  "Houston Texans QB + Tuten for Rice" opens as that two-for-one (it opened as Tuten alone and flipped the verdict); an
  asset that cannot be analysed is named ("Can't analyse …: not on Madeyes Revenge's roster") with no verdict, never
  dropped. Waivers' reasons come from the evaluated move: a candidate fills an empty slot only if he can play it (no
  "team QB fills the empty DEF"), slots in the league's words ("WR/TE 2"). MFL leagues read "MFL", not "Sleeper", show
  no Sleeper market line, and state points per game once with its source; a team unit's badge is its team, never
  "Free agent".

- **IE-2: a trade in starting-lineup words.** The calculator leads with what you give and get, one sentence on the
  effect ("about 3.4 more points this week, about 10 more in total over weeks 4–7"), who starts and who sits by name
  (a starter who only moves from WR/TE 2 to WR/TE 3 is not a change), the backup coverage lost, the other side, and
  standing pat / the best free agent for the same need; the arithmetic is under "How we calculated this". The review's
  metric dictionary (`docs/WORDS.md`), the setup screen with the team picker first and the scoring one status line,
  supporting text at ≥ 4.97:1 in both themes, labels 12 px.

- **IE-1: the weekly action list.** My Week opens with at most three actions, the most urgent first — a change your
  submitted lineup needs before the next kickoff, a close call, a waiver claim that changes this week's starters —
  each in one sentence with the reason under it and the numbers behind "Why?"; calls that share a player are one
  decision ("Keep Addison and Nabers ahead of McConkey for now"); "Your lineup is set — nothing to change" is a whole
  answer; every action says whether it is already in your MFL / Sleeper lineup, with "Open MFL to edit your lineup"
  and the line that League Lab never submits anything. Waivers' cards lead with this week's starter points and say the
  four-week number is a total; the answer, the three strongest and the Help now list no longer repeat one move. The
  trade dial is "Effect on their starters" (no 0–100, no "interest"); the Finder leads with the cheaper package when an
  extra player adds nothing for you. No projection, lineup total or gain changed.

## 2026-10-03 — N2: PlayerWire briefs on the news line

- **N2: PlayerWire first, ESPN fills.** The player card's news line leads with Andrew's own PlayerWire briefs —
  "News · 2 h ago · *Jefferson (ankle) ruled out for Sunday* · Minnesota Vikings via PlayerWire › OFFICIAL" with the
  brief's one-sentence news under it — and ESPN's headlines fill the rest (`kind`, `summary`, `verification`,
  `related` are new keys; N1's four stay). The briefs reach Neon from the Mac every 15 minutes
  (`scripts/playerwire_sync.py`, launchd, role `playerwire_writer`, schema `playerwire`, which the nightly never
  touches); a withdrawn brief loses its text on the next sync. Players are matched by Sleeper / gsis id through
  `player_id_map`; briefs nobody maps to are kept and counted in `/api/status`. `LEAGUE_LAB_PLAYERWIRE=off` hides them.
  Proposed for Andrew: HOSTING.md § 5 becomes "one writer per schema" (`docs/PLAYERWIRE.md`); nothing is installed
  until he says yes.

## 2026-10-03 — Wave I-D

- **PO (integration).** dbt's `assert_projection_ranges_price_the_lines` re-prices `scrubs` only: the dynasty's
  bonuses are priced at their probability under `LEAGUE_LAB_EV_PRICING`, which the SQL macro cannot express
  (`tests/test_projections_ev.py` pins the nightly and the request side equal). The flag stays off until Monday;
  STATUS § "Wave I-D" has the flip's order.

- **M3: the nightly on the scoring spec.** One function prices every projected line, in the nightly and on request
  (`scoring.price_projected`), so turning on expected-value pricing (`LEAGUE_LAB_EV_PRICING`, still off) moves the
  player page, Trends, the record and My Week together. Off, nothing changes; on, the dynasty's yardage and 40+ TD
  bonuses are priced at their chance (top 24 about +0.7 a week, season totals closer at every position), Scrubs is
  unchanged to the bit.

- **IC-4: the team units and the double header, finished.** Rest of season lists dad's league's team QBs and kickers
  (each week priced from that week's starting quarterback or kicker, the bye a week off, the team's badge where the
  face goes) and counts them against the free units in "Value to my lineup"; a unit opens its starter's card; the Team
  Hub names it "Bengals QB"; MFL teams no longer show their name twice as the manager; the League screen lists a
  double-header week's games, counts all-play once a week and the record from both games; Waivers puts the claim that
  fills an empty starting slot first.

- **N1: the news line on the card.** The player page and the research pane show the newest ESPN headline under the
  availability lines — "News · 2 h ago · *Jefferson (ankle) has been ruled out…* · RotoWire via ESPN ›", linked out —
  from ESPN's public player news, read when a card is opened (one player, cached an hour, 15 minutes on game days),
  nothing older than 14 days, nothing of the story kept; `LEAGUE_LAB_NEWS=off` turns it off (`docs/ESPN_TERMS.md`).

## 2026-10-03 — Wave I-C

- **PO (integration).** `fct_player_game` and its league twins carry the 10-yard touchdown cut (`*_tds_10p`), so
  MFL's touchdowns by distance are exact on actual lines without play-by-play on the server; the card's scoring
  read-back names the stat and the position of every rule ("1 pt per 20 passing yards · +10 at 100 rushing (RB) /
  receiving (RB/WR)"); a double-header week names both opponents and both totals on My Week; the MFL note reads the
  spec's words; M2's seed is in dbt. Expected-value pricing is on for MFL leagues and waits, for Sleeper leagues, on
  the nightly pricing with the same engine (v3.1).

- **IC-3: the Leagues card tells the truth.** After a pick, an MFL league's card and every Sleeper league row read
  back the lineup and the scoring League Lab uses, in the league's own words, say what is not priced, and show the
  scoring check; dad's league 70587 is a fixture end to end; the audit of Scrubs and the dynasty: the scoring
  matches Sleeper's to 0.1 (865 / 865 in weeks 1–2), the dynasty's bonuses are what the projections miss.

- **M2: the numbers expected-value pricing needs.** `league_lab.scoring_ev` prices the rules a projected line
  cannot price all or nothing, for example "+10 at 100 yards", TDs paid 6 / 9 / 12 by distance, or "1 point per whole
  10 yards". It has P(yards or catches ≥ any threshold | the projection), fitted on 2019–2025 out-of-sample lines,
  and the share of TDs by distance, measured on every TD play of 2019–2025 (no placeholders). The constants are in
  the module, with the seed `scoring_distributions.csv` proposed. On the dynasty scoring, expected bonuses take the
  top-6 RB / WR miss from +1.3 / +1.7 to +0.3 / +0.7 points a week and make season totals closer at every position.

- **IC-1: a real scoring engine, and the scoring check that proves it.** A league's rules are now data per position
  (`scoring.ScoringSpec`, compiled from Sleeper's settings and MyFantasyLeague's rules: TDs by distance, "1/10" yards,
  flat bonuses at any threshold, FG by distance, team units, premiums; unknown events listed by name). Projections of
  an MFL league price on it (dad's 70587 had priced its TDs and yards at 0); the house leagues' numbers are unchanged
  to the bit. `/api/league/scoring-check` compares our points with the league's own for a played week: Scrubs and the
  dynasty 100% to the tenth in weeks 1–2 (the SQL macro agrees everywhere), 70587 162 / 163 and 156 / 156 within a point.

- **IC-2: slots as eligibility sets, team units as players.** A slot is the set of positions it admits
  (`lineup.Slot(label, type, elig, order)`): Sleeper's names, MyFantasyLeague's combined slots (`WR+TE`, `RB+WR+TE`) and
  team units (`TMQB`, `TMPK`, `TMDEF`) in the league's own words ("WR/TE 1", "team QB"). A rostered MFL team QB / kicker
  is a player with its NFL team, priced from the team's starting quarterback's line / its kicker; Waivers lists the
  unrostered ones. MFL's starters are seated in the slot that admits them (a started TE no longer lands at RB2). A
  player no slot admits reads "No slot for a K in this league", never "Can't play". Dad's league 70587, team 1, week 4
  (fixture): 3 slots and 13.34 before, 8 slots and 38.65 now.

## 2026-10-03 — Wave I-B

- **PO merge.** IB-2's "who starts" reads IB-0's roster context (one overlay pass); the API suite answers MFL from
  fixtures for every test.
- **IB-0: one availability truth.** Every screen now reads a roster's week from one place,
  `availability.roster_context` (the nightly's lineup + the injury overlay, re-solved when a status changed since the
  build): My Week and the opponent's projected total, Waivers (the total, the weakest starter, each move's this-week
  gain and seat, the drop's cost — a player who starts because Jefferson is out is never "would not start"), the Team
  Hub (lineup / bench / horizon values, the closest call, slot strengths, the roster, the league's ranks), the player
  card (its lineup line, and "Justin Jefferson is out (ankle): he starts at FLEX2 this week" in Availability, the
  overlay's injury status) and the trade board (the calculator's "before"). The lineup total is one number: Scrubs
  roster 2 with Jefferson Out read 113.54 on My Week and 117.02 on Waivers and Team; all four screens now read 113.54
  (Test League 95.41, was 123.09 on Waivers / Team). My Week's cards carry `status` (change / set / close, against
  Sleeper's current lineup) and `strength` (clear / lean / coin flip) from `cards.decisions` for the web's card.

- **IB-3: matchup meaning first, "Value to my lineup", the card's default content.** Matchups lead with Favorable /
  Neutral / Difficult (cells, starters, cornerback calls), every rank runs 1 = the toughest for the offense, a corner
  call carries likely / unclear beside it and no shutdown badge (`/api/matchups/*`: `tone`, `tough_rank`, `rank_words`,
  `certainty`, `named_corners`); the Season screen opens on "Value to my lineup" (`/api/ros?view=lineup&team=&who=`:
  what each player adds to, or what you lose without him in, your best lineup over the weeks left, with a sentence);
  My Week's cards: status chip (Change needed / Already set / Close call), the call, the strength, one reason,
  "Compare these players", the numbers behind "Why?". `api/tests/test_ib3.py`, `web/e2e/ib3/`.

- **IB-2: Waivers short, the trade builder with the decision in view.** Waivers opens with the three strongest moves
  (one card each: the claim, the lineup gain over the next 4 weeks, one reason — "Starts at K this week over
  McLaughlin (8.1)", "Fills your empty DEF in week 5, when Kansas City Chiefs is on a bye" — and the claim's cost),
  then one view at a time behind chips: Help now · Bye coverage (the next bye your bench cannot cover) · Stashes · All
  available (`/api/waivers` gains `top3`, `views`, `default_view`; one answer, so a chip switches at once). A claim
  whose drop starts for you this week or next says so and shows the best claim that keeps him ("Or drop
  Croskey-Merritt instead (he sits) and keep Kansas City Chiefs: +9.7 over weeks 4–7"), or that none does. The trade
  calculator leads with the decision: once the dial scrolls away a verdict bar stays pinned at the top (the package,
  the dial's label, your gain; a tap opens it on a phone); the explanation and the lineups are behind "Why?" and
  "Lineups". Trades' suggestions: the package, the dial's label, your gain, one reason, Try it. Names on Waivers and
  Trades open the research pane when it is in the build.

- **IB-1: navigation by task, the research pane everywhere.** Four tabs — My Team (This week · Season · Team · League)
  · Waivers · Trades (Partners · Calculator) · Players (Trends · Matchups · Receivers · Compare · Players) — every path
  kept; a search field in the top bar; About the numbers in the ⋯ menu and at the foot of My Team; the player's page
  keeps the tabs. A player's name on My Week's lineup, in Players' list, in a search hit (and a Trends row on a phone)
  opens his card beside the screen (900 px+) or as a sheet (a phone) with "Compare with my starter" / "Evaluate add /
  drop" / "Add to trade" by where it was opened, and "Full page". Sticky panels stick again (`overflow-x: clip`).

## 2026-10-03 — Wave I-A

- **Nightly: a backup time.** GitHub dropped the 11:37 UTC scheduled run on 2026-10-03 (no run at all); a second cron
  at 13:07 UTC now runs behind a `gate` job that skips when a nightly already succeeded today (`actions: read`).
- **PO merge.** `analytics.mart_market_line` (Sleeper's latest projected line per player-week, league-free; the API
  prices it per league — the trade finder's market rule reads it too); a coin flip reads "A or B — a coin flip";
  About shows "How to read the rankings"; the Decisions tab says "Calculator"; three metric-registry rows.
- **IA-1: say it like a person would.** My Week's cards say why in one sentence under the call — the matchup ("he is
  at home against the Colts, who give up the 2nd-most points to running backs"), his share of his team's carries or
  targets moving, an injury, the betting line — and a coin flip says "Too close to call" and names the tiebreaker;
  "outscores him 51% of the time" and the numbers are the small print (`cards.reason_line`, shared with the console).
  The slot list shows a headshot on every row and short names on a phone ("J. Croskey-Merritt"), under one plain
  header ("Your lineup"). Trends is "Below and above expectation", each row with targets / carries a game (last 3 and
  the season), snaps, expected and actual points and a sentence ("Getting the targets of a 20.0-point player, scoring
  39.4: 4 touchdowns in 2 games on 6 red-zone targets"). Matchups' cornerback section lists receivers only, under a
  real title; Compare says "Choose a player".

- **IA-2: the decisions screens.** The **trade calculator** is its own link (Decisions › Trade calculator, `/trade-calc`):
  tick players both ways and an **interest dial** swings on every change to how much the other team would want it (No
  deal · Maybe · Likely · Hard to say no, "by our numbers over weeks 4–7") with your own gain beside it; the lineups are
  shown once (yours, then theirs under an expander). A **window control** (this week · next 4 · rest of season ·
  playoffs) on the calculator and the partner suggestions says why those weeks; `window=` on `POST
  /api/trades/evaluate` and `/api/trades/partners` (the longer windows extend the board with the rest-of-season board).
  Partner suggestions have a **sanity bound**: none gives away over 25% more rest-of-season points than it brings back,
  or works only because our number for a player you give is under 65% of Sleeper's ("Justin Jefferson for MarShawn
  Lloyd" is refused); what was left out is counted (`rejected`). **Buy low / sell high** moved from Waivers to Trades
  (`GET /api/trades/lists`; no longer in `/api/waivers`).

- **IA-3: the rankings — more to see, and "why this number".** Rest of season shows each player's headshot, bye,
  games left, a floor–ceiling range bar and the stat line a game (QB attempts · yards · TDs · INTs; RB carries · rush
  yards · targets · catches · rec yards · TDs; WR / TE targets · catches · yards · TDs) as sortable columns from 900 px
  and, everywhere, a tap-to-expand row with the pieces and "why this number" (the line × the league's scoring = the
  points a game × games = the total). The player card's Projection gets the same list for this week, the market line
  ("Sleeper has him at 16.2", the gap in words under 70% / over 140%) and the three inputs the model leans on most.
  A "How to read the rankings" paragraph tops the screen. `market_points` on `/api/ros`, `/api/player`, `/api/my-week`
  (null until the proposed `analytics.mart_market_line` is built; `why.py`).

- **M1: are the stars under-projected? No.** Measured out of sample on 2023–2025, player-week by player-week: the top 6 at
  each position land within about a point of their projection in a plain scoring (League of Scrubs: −0.98 QB to
  +0.51 WR, changing sign by season). In the dynasty league's scoring the top 24 RB / WR / TE beat their projection
  by 0.7–1.4 points, about two thirds of it the yardage bonuses (priced all-or-nothing on the projected line). Our
  top 24 sits about 2 points a week under Sleeper's: a level gap, not a star gap. `src/league_lab/calibration.py`
  (the per-row walk-forward, the bias tables, a monotone two-piece map, expected-bonus curves), wired into `project`
  behind `LEAGUE_LAB_PROJECTION_CALIBRATION=1`, **off**: it helps only WR, by trimming the fringe. docs/METRICS.md
  § "Calibration of the top".

## 2026-10-03 — Wave I-0

- **I0-A: who can play, checked every 15 minutes on game days.** My Week no longer starts a player ruled out after the
  nightly build: ESPN's injuries feed (15 min on game days, hourly otherwise) and Sleeper's directory are overlaid at
  request time; the lineup is re-solved and says who moved ("Justin Jefferson is out (ankle) — Michael Wilson starts at
  FLEX2"), the player row shows OUT / DOUBTFUL / IR, and "Injuries checked 2:40 PM" replaces the stale-news warning.
  Trends leave out Out / IR / PUP / suspended players; Waivers never suggest a player who cannot play or two QBs of
  one team; trades count an Out player as 0 this week; rest of season shows the status (`availability.py`).
- **MyFantasyLeague, read-only, on demand (I0-B).** Paste an MFL league link on the Leagues screen, pick your team,
  and the same My Week (and every other screen) runs on it: league keys `mfl:<id>`, `src/league_lab/mfl_client.py`
  (caches by kind, 60 calls a minute, the league's host followed), `platforms.py` (MFL answered in Sleeper's shapes),
  `player_ids.py` (the nflverse id table, downloaded once a day); `GET /api/leagues?mfl=`. League 21861: 216 of 216
  rostered players mapped. docs/ANY_LEAGUE.md § "MyFantasyLeague", docs/MFL_TERMS.md.
- **I0-C: find an MFL league by its name.** The MyFantasyLeague box on the Leagues screen takes a link, an id or the
  league's name as it appears in the MFL app; a name lists this season's matching leagues (at most 25, "MFL · 2026"),
  and tapping one opens the team picker as before. `GET /api/leagues?mfl_search=` (MFL's public league search, cached
  10 minutes; a link or id answers as `?mfl=`), `mfl_client.MFL.league_search`.

## 2026-10-02 — Wave H

- **Hotfix: the nightly on GitHub Actions.** Its first real run (#4, secrets set) failed in `restore-state`: Neon runs
  Postgres 18.6 and the runner installed `postgresql-client-17`, whose `pg_dump` refuses a newer server. The runner's
  service and client are now 18 (`nightly.yml`); HOSTING.md says so and has the row for next time. Run #5 was the
  first green nightly on Actions (23 min; 79 relations verified on the hosted copy): Actions is the writer of Neon.
- **Hotfix: the build context.** `api/Dockerfile.dockerignore` (a pre-Wave H duplicate that BuildKit preferred over
  the root `.dockerignore`) kept `app/pages` out of the image and failed the first Render build; it is deleted, and
  `api/tests/test_build_context.py` keeps the Dockerfile's `COPY` sources and `.dockerignore` in step.
- **One writer, the record kept, the hosted relation audit (H2).** GitHub Actions' nightly is the only writer of the
  hosted copy: off Actions `nightly.sh` skips `sync-hosted` and `sync_to_hosted.sh` refuses (exit 7) unless
  `LEAGUE_LAB_MAC_WRITES_HOSTED=1`, so the Mac's launchd refresh builds only the Mac's database. The NFL-wide boards
  (`ops.projection_lines` / `_ranges`, `ops.kd_lines` / `_ranges`) join the decision record (`RECORD_TABLES`: restored
  hard, saved to the archive); a record table the hosted copy has never had is said so and taken from this database
  or the archive instead of stopping the night. What the hosted copy holds is derived in one place,
  `scripts/hosted_relations.py`, from the Streamlit console AND the product API (`api/`, the `src/league_lab` modules
  it imports): the API's 63 relations verified after every publish; `fct_player_game_league` and
  `mart_player_week_features` join the three-season window and E4's experiment tables stay out — ~200 MB, with a
  480 MB refusal before anything is touched (`docs/HOSTING.md` § 5).

- **The deploy kit (H0).** `docs/DEPLOY.md` walks Andrew through putting the API and the phone app on Render ($7 a
  month, Starter): `render.yaml` (a Blueprint: one Docker web service built from `api/Dockerfile`, health check
  `/api/health`, the two secrets asked for, deployed after GitHub's checks pass), `.github/workflows/image.yml` (every
  push to `main` builds the image, starts it once and pushes `ghcr.io/<owner>/league-lab:<sha>` and `:main`),
  `scripts/smoke.sh <url> [password] [username]` (one line per check, exit 1 on a failure) and `/api/health` now
  answering the version, the database's newest projection fit (`as_of`) and whether the database answers. The image
  was proven stage by stage without Docker and fixed: `app/pages` was missing (Waivers and Trades would have failed on
  the server), it listens on `$PORT` (else 8080), runs as `nobody`, ships no uv / dev dependencies / package test
  suites, and `.dockerignore` keeps `data/` and `.env` out of the build. On the sandbox's copy of Neon, My Week, the
  player card, Matchups, Compare and rest of season fail until the nightly publishes the current tables
  (`docs/STATUS.md` § Wave H, H0 lists them).

- **The gaps Wave G left (H1).** Waivers shows the upside stash (a free agent whose role grew before his points did, with
  the what-if) and buy low / sell high (the Trade Finder's lists, best by position) for any league; About shows what the
  projection leans on most (bars per position) and its grades (this season vs the backtest) from the new `/api/about`;
  rest of season for any league is read in one round of queries and priced in one pass (cold 1.1–1.7 s → 0.25–0.53 s);
  the player search works for any Sleeper league (Sleeper's directory).

## 2026-10-02 — Wave G

- **The research for any league (G1).** Seven API routes serve the research pages as JSON for any Sleeper league —
  `/api/trends` (over- vs under-performing: points vs expected points per game, the trend tags, role alerts),
  `/api/matchups/defense` (points allowed by defense × position: the heatmap's cells, the trend, the defense profile),
  `/api/matchups/cb` (the cornerback lines, the corners, his points vs shutdown corners), `/api/players` (season tables:
  filter, sort, page, search), `/api/receivers` (the Receivers page's window, recent form, first reads, context splits),
  `/api/compare` (two players with the same keys) and `/api/player/{gsis}/games` (the card's chart) — with headshots,
  teams and whose roster on every player row, and every point in the league's own scoring: the league marts for a house
  league, priced on request with `scoring.compute_points` elsewhere (identical to the marts on every 2024–26 game of both
  house leagues); reference-scored fields keep the mart's name + `_ref` (`api/README.md` § Research (G1)).

- **The decisions, on demand (G2).** `/api/waivers` (the claims that improve your lineup, each with its drop, the gains
  and the Waiver Wire's own sentences; the priced free agents), `POST /api/trades/evaluate` (both lineups before / after,
  fit, market, verdict) and `/api/trades/partners` (the partner finder, `want=` a position), `/api/team` (roster value,
  ranks, slot strength, the horizon) and `/api/league` (standings, all-play and luck, transactions) — from the marts for
  the house leagues and computed on request for any Sleeper league (every roster solved; free agents = Sleeper's
  directory minus the rosters; Sleeper's played weeks and transactions), reproducing every mart row to the cent.

- **A design system and the research screens in the app (G3).** Dark first (light from the system), the player card
  as the unit (headshot, a big number, position and team badges), team accents for all 32 teams, one hand-rolled chart
  kit (`docs/DESIGN.md`); one bar with five tabs (a bottom bar on a phone); new Trends (who is due, who is running hot),
  Matchups (defense-vs-position heatmap, cornerbacks), Players, Receivers, Compare, the player card's points-by-week
  chart; "Our record" folded into About the numbers (`/about`); fixture e2e at 390 / 1300 px, light and dark (34 passed).

- **The decision screens (G4).** Waivers, Trade Finder, Team and League in the web app under Decisions, on G2's
  routes and G3's design system: each opens with its answer (the top claim, the best trade partner, your lineup's rank,
  your luck), player cards with headshots, bars against the league (slot strength, the next four weeks, luck, the
  market), a trade evaluated as you tick players (both lineups before / after, the verdict) and shared as a link; free
  agents by position with their range; fixture e2e at 390 / 1300 px, light and dark (18 passed).

## 2026-10-02 — Wave F

- **NFL-wide model outputs (F1).** `league-lab project` fits the ranges per reference scoring (new seed
  `reference_scorings.csv`: `scrubs`, `dynasty`, `ppr`, `standard`, `te_premium`) and writes `ops.projection_lines`,
  `ops.projection_ranges`, `ops.kd_lines`, `ops.kd_ranges` under the B5 freeze; the house leagues' `ops.projections`
  is derived from them (identical numbers, tested); `bonus_rec_te` priced in Python; METRICS § "NFL-wide outputs".

- **The API for any Sleeper league (F3).** `/api/leagues?username=` (a user's leagues and their team in each), the
  week's opponent on `/api/my-week` (Sleeper's matchups; his best lineup solved), the player card and `/api/ros` for any
  league (priced on request; a house league reproduces the marts to the cent), `/api/record`; F1's NFL-wide tables
  read when present (`anyleague.NFL_WIDE`), K / DEF priced in any scoring; the Sleeper client with caches, the player
  directory on disk and a 300-calls-a-minute budget (`docs/SLEEPER_TERMS.md`); JSON errors `{"error": …}`.

- **Web app, phase 1 (F2).** `web/`: sign in with a Sleeper username → the user's leagues this season (own team
  pre-selected, remembered on the phone) → My Week for any league with the week's opponent ("Week 4 vs **X**,
  projects 108 — you project 134"), the player card with the rest-of-season line (sections the API lists in
  `missing` left out and named), new screens Rest of season (`/ros`) and Our record (`/record`); built against the
  Wave F API contract with fixtures (`web/fixtures/`, a fictional any-league "Test League"), Playwright on fixtures at
  390 / 1300 px (14 passed), first content ≈ 0.1 s on fixtures.

## 2026-10-02 — Wave E

- **Model tests (E4), no production change.** Four feature groups through the harness, 2023–2025, both leagues —
  `rookie_prior` (+ `rookie_prior_early`), `oline_quality`, `qb_x_offense`, `player_prior` (the model's own out-of-fold
  miss on the player, `ops.player_prior_oof`, built through a new `build` hook in `experiments.get_group`): all drop at
  every position. Draft capital orders RBs / WRs better in weeks 1–4 only (+0.005–0.008, 3 of 3 seasons); the player's
  past miss works as a linear correction (RB MAE −0.054, WR −0.040, 3 of 3) but not as an input — the PO's v3.1 leads.
  New tables `int_e4_*` (dbt) and `ops.player_prior_oof` / `_pred`; METRICS § "Feature experiments" → "Wave E groups".

- **Rest of season (E2).** `mart_player_ros_projection`: one row per league × player (1,226 rows, ~1.1 MB) — the
  board's `proj_points` summed from `current_week` to the league's final (Scrubs 16, dynasty 17: winners-bracket
  rounds), byes excluded, the playoff subtotal, ranks by position and overall in the league (active NFL roster only),
  an 80% range from the weekly ranges combined as independent normals (stated as the assumption: it understates), the
  week-by-week values. Player card (one line + the week-by-week list), Rankings ("Rest of season" section under the
  weekly board, own position switch incl. K / DEF / All), Trade Finder (the package's totals next to fit and market;
  "Rest of season" and "ROS rank" columns in the market expander). Same totals as the trade engine's market on the same
  weeks (all rows); the market runs to week 18. `app/lib/ros.py`, `tests/test_ros.py`, METRICS § Rest of season.

- **Our record (E1).** `league-lab ingest sleeper-projections` saves Sleeper's own weekly projections as snapshots
  (`raw.sleeper_projections`, archive `data/raw/sleeper/projections/`, nightly `fetch-projections` /
  `replay-projections`); `mart_projection_record` holds the board frozen at kickoff against Sleeper's last
  pre-kickoff snapshot, priced in each league's scoring, and the actual points (Spearman, MAE, top-N hits on the
  players both projected; the cards' start/sit calls: who called it right), week by week and season to date; new
  page "Our record", linked from Rankings. Starts the first week Sleeper is pulled before kickoff.

- **Any league (E3, design + spike).** `docs/ANY_LEAGUE.md`: stat lines stored once NFL-wide, a league's scoring applied per request, lineups solved per request, ranges from the nearest fitted scoring scaled by the price ratio (measured on the two leagues, each rebuilt from the other: mean gap P10 0.19–0.23, P90 0.69–0.84 points; 80% coverage 78.0% vs 79.2% / 78.2% fitted). `src/league_lab/anyleague.py` + `api/league_lab_api/ondemand.py`: `/api/my-week` serves a Sleeper league the database does not have (fixture mode `LEAGUE_LAB_SLEEPER_FIXTURES`); for the two known leagues it reproduces the nightly's lineup exactly (111.46 / 117.02, same slots, values, margins, bench), ~150 ms warm / ~300 ms cold. The API image now carries `src/league_lab` (the cards needed it since D6).

## 2026-10-01 — Projection v3 and the decision ranges

- **Projection v3.0 (D5 + the v3 ship).** Per-position inputs, `projections.FEATURES_BY_POSITION`: QB = v2's inputs + 5
  starting-QB inputs (`pn_qb_starting`, games with this week's QB, points-per-start gap, < 8 career starts, QB
  changed); RB / WR / TE = v2's + 4 teammate inputs (top target / top ball carrier out, share of targets out, live
  absence alert). From `int_player_week_personnel` (new: `int_pn_team_game`, `int_pn_player_game`,
  `int_pn_player_week_status`, `int_pn_window_player`) joined into `mart_player_week_features`
  (`assert_features_never_peek` covers them). Walk-forward 2021–2025, both leagues: QB Spearman 0.538 → 0.582 (better in
  5 of 5 seasons), MAE 7.01 → 6.49, interval score 1.516 → 1.434; RB +0.009, WR +0.005, TE +0.002. `MODEL_VERSION`
  v3.0; v2.0's backtest rows stay (`mart_projection_backtest` gains `model_version` in its grain, `is_current`,
  `coverage_50`, `interval_width_50`, `interval_score`; `ops.projection_backtest` keeps the 50% range's scores from
  v3.0 on); the drift strip compares with the backtest of the model on the board. The scenario refits
  (`signals.py`) and the component importance use the position's inputs; nine plain labels; `pn_qb_starting` is the
  QB model's top input. A projected starter not filled yet (beyond about a week) is the team's last starter. K / DEF
  unchanged (kd1.0). Live boards already frozen keep their v2.0 rows (on the Mac v3 starts at week 5).
- **Ranges and decisions (D6).** A 50% range (`p25` / `p75`, "most weeks") next to the 80% one, both split-conformal
  widened per projection tier (starters' ranges were too narrow: top-N coverage 75.9–77.4% → 78.8–80.5%); decision
  cards lead with "A outscores B x% of the time" (`league_lab.decisions`: the two players' quantiles, a Gaussian
  copula with measured same-game correlations; Brier 0.221 on 5,374 lineup calls of 2024–2025 vs 0.249 for a coin flip).
- **After QA.** A card whose starter projects more but wins less often leads with the recommendation and says both;
  Home's intro moves under My week once a team is picked (the first card is above the fold on a phone); the Player
  page and `/api/player` show the "most weeks" range; the experiment record ships as the seed
  `dbt/seeds/feature_experiments.csv` (unioned into `mart_feature_experiments`), so "What we tried" fills on any build.
- **Feature-group harness (D1) and what it rejected (D2–D5).** `league-lab experiment <group>`: the production model with
  and without a group on 2023–2025, a paired keep / drop rule per position, a no-peek check; results in
  `ops.feature_experiments` / `mart_feature_experiments` and on Rankings → "What we tried". Dropped: game context
  (kickoff, rest, travel, venue), weather (Open-Meteo loader built, `league-lab ingest weather`), team volume and
  style, offensive-line absences, own injury history. The harness's baseline is now the production model (per
  position) and refuses a group whose columns are already inputs.
- **Fixes.** `int_player_game_role` matches teams on one code per franchise (the Raiders 2016–19 and the Chargers 2016
  were missing: 5,264 → 5,344 team-games, role alerts 7,074 → 7,157 under version ra1.2, which recomputes every
  season once). The read-only API (D7) gains `scipy` (the cards' decision probability needs it).

## 2026-09-30 — Wave C (mobile, plain words, kickers and defenses)

- **Matchups: cornerbacks, defense vs position as a picture, two players side by side (R-14, R-15, R-11).** New
  marts `mart_cb_rankings` (every starting corner ranked per season / last 4 games / two seasons on targets per
  coverage snap, yards per target adjusted for the offenses faced and rating allowed: shutdown / solid / target),
  `mart_cb_matchups` (per WR / TE-week: the opponent's corners from its depth chart before kickoff, where his targets
  went, the corner likely across from him — clear or even split — and his history), `mart_receiver_vs_cb` (who was on
  the field for his targets), `mart_defense_position_profile` (opportunity vs efficiency allowed, opponent-adjusted, as
  of each week) and `int_defender_game_coverage_snaps`; `mart_defender_coverage_season` and `mart_matchup_cb_context`
  retired. Matchups below the decision cards: a side-by-side card that opens on the closest call and quotes its margin
  ("The lineup says Gainwell by 0.45; the matchup agrees: his defense gives up the most carries to RBs"), one
  cornerback line per starting receiver, and a heatmap of every defense × position (your opponents pinned and ringed)
  with ranked bars for one position. No projection change; shadow coverage was tested and is not shown (it caught 1
  of 6 well-known 2025 shadow corners).
- **Plain words, and an honest "what drives the projection" (U-14, U-15).** Home is rewritten for a league-mate: a
  three-sentence intro, **Worth a look** (your schedule luck, points left on your bench, the best bargain on your
  roster, the player on it who is most often his quarterback's first look — each a link to the page behind it), the pages listed as the
  questions they answer, and "What's new" in plain words (`app/whats_new.md`) instead of this file. Every page's "How
  to read this" box says what to do with the page in three to five bullets, and the column tooltips lost their jargon
  (`docs/WORDS.md` is the word list). Rankings' "The model" section answers "is this a model you trained?" and the
  importance table now measures the projection itself: the component models (targets, catches, yards, TDs …),
  scrambled one input at a time on the newest training season (2025, scored by a twin fitted on 2016–2024), in
  **points of error added** in the reference scoring, with plain names, top 10 per position (snap share over the
  last 3 games leads for QB and WR, carry share for RB, target share for TE). The old table (price line
  0.017, snap 0.007) was the floor–ceiling model's median, whose main input is the projection; its rows stay in
  `ops.projection_importance` labelled `model = 'quantile_p50'`, off the page. New view `mart_projection_importance`
  (added to the `project` / nightly projection-marts `--select`); written by `league-lab project` after the
  projections, which are byte-identical to before.
- **Trade evaluator and simulator (T-01, T-02).** New `src/league_lab/trades.py` on B1's lineup service:
  `evaluate(board, give, get)` re-solves **both** rosters in every week of the horizon (this week + 3; byes, Out / IR,
  taxi and locks as in `ops.lineups`) and reports each side's lineup value before / after, depth (the bench's own
  lineup), the closest call, who starts and who sits, the roster size — a side over its limit cuts the player whose
  loss over the horizon is smallest (counted in the gain), a side left with an open spot is shown the best free agent
  — and the **market** kept apart from the fit: rest-of-season projected points above the best free agent at the
  position (`REPLACEMENT_SQL`; a kicker is ~0, a one-QB league's QBs are cheap), plus PPG / xPPG / position rank / age
  / NFL season per player. `partners(board, me)` ranks every other roster by its best 1-for-1 and 2-for-1 that raise
  both lineups over the horizon, by the smaller gain: an exact branch and bound on the lineup's submodularity,
  identical to the exhaustive search on both leagues, ~1 s a roster, cached 10 min. **Trade Finder** rewritten
  phone-first: three cards (best partner + package + both gains, your best buy-low by position, your best sell-high),
  **Try a trade** (partner, players both ways; both lineups this week and over four weeks, league rank change on
  lineup / 4 weeks / depth, roster size, the fit line, the market line and a one-sentence verdict), the package in the
  URL (`?partner=&give=&get=`), buy-low / sell-high lists by position and owner. The weekly pack's team brief gains
  "Trade partners" (with the market columns). Definitions: `docs/METRICS.md` § Trades. No new table or mart.
- **Player signals: role alerts, what-if upside, receiver and kicker context (C6: R-10, R-12, U-17).** New
  `src/league_lab/signals.py` (rule `ra1.1`), run by `league-lab project` right after the projections (one import +
  one call) and on its own as `league-lab signals`: a **role alert** is a step change in a QB/RB/WR/TE's snap, route
  (past seasons), target or carry share over his last one to three games, past his usual swing and held in every
  game, with a stated cause — `kind` role_up / role_down / absence_beneficiary (an injured, traded or released
  starter) / depth_move (a benching, a new starter, a depth-chart move: nflverse depth charts from 2025) /
  new_team — evidence before → after, games held and an expiry (a fill-in's alert ends when the starter is back
  on the report). New `intermediate.int_player_game_role`, `ops.player_role_alerts`, view
  `mart_player_role_alerts` (appended to the `project` / nightly projection-marts `--select`). Validated on known
  cases (Chase Brown 2024 wk 9 "Zack Moss out injured", Cedric Tillman 2024 wk 7 "Amari Cooper traded", Drake
  Maye 2024 wk 6 and Jaxson Dart 2025 wk 4 benchings, Rico Dowdle 2025 wk 5, TreVeyon Henderson 2025 wk 9); 43 of
  44 big 2024–25 weeks by established receivers and backs fired nothing; still real three games later: 67% of
  2025's bigger roles and 64% of the smaller ones, as the rule runs in season. **Scenario upside**
  (`ops.player_scenarios`, view `mart_player_scenarios`): the same component models re-price the next weeks with
  his last-3 inputs at the new role's level (capped at the position's 90th percentile), per league, with the
  probability-weighted "with the alert" line; calibrated on 2023–2025 first (`league-lab signals-backtest`): the
  larger role was the nearer number only 46–47% of the time, so it ships as a **what-if** with that hit rate, no
  probability. `ops.projections` is byte-identical with the hook. Waiver Wire's third card region is the
  **upside stash** list (`ops.waiver_upside`, view `mart_waiver_upside`: free agents with a live bigger role who do
  not help at their projection today, valued as it is and if it holds, with the cheapest legal drop). Trends opens
  with "Role alerts this week", the Player card ends with **Signals**; Receivers and Kickers explain why each number
  matters with worked examples and yardsticks from the selected season.

- **Built for your phone.** Open League Lab on a phone and every table shows at most five columns (a new **Phone**
  setting next to Essentials and Everything in the sidebar), and every page starts with its answer — a line or a
  card — with the big tables one tap below. **League Intel is gone: its charts now open the League page** — schedule
  luck, points left on the bench and each week's scoring rank for every team (not just eight), your team marked, under
  one line such as "You've been the unluckiest team by schedule; your bench has left 49 points unstarted". Rankings'
  filters fit in one row (position, week, the rest under "More filters"; injuries are a filter now) and the board is
  five columns: rank, player, opponent, projection and the bad-week-to-good-week range. Matchups sums up the corners
  your receivers face and your best and worst matchups in a line each. Tap a player's name in almost any table —
  Team Hub, Trade Finder, both sides of a waiver claim, League's lineups, moves and draft, Receivers, Players,
  Kickers — to open his card. And every page now agrees on which week "this week" is.
- **Kickers and defenses get real projections.** Each week's kicker is now projected from what his team is
  expected to score, how often it kicks field goals and extra points, the defense it faces, a dome, and his own
  accuracy from each distance; each defense from its sacks and takeaways, the offense it faces and how many points
  it is likely to allow — both priced in League of Scrubs' scoring. Tested on the last five seasons, these ordered
  kickers and defenses better than points per game in every season. Your lineup now uses them (a kicker or defense
  you just picked up is no longer counted as 0), the waiver list now includes free-agent defenses, and the Kickers
  page opens with next week's projections: your kicker, and the best one on waivers.

## 2026-09-30 — Wave B (decision engine)

- **My week, and a card for every player.** Home now opens on your week: your best lineup, and the two or three
  closest calls as plain cards — "RB2: start Kenny Gainwell over Emanuel Wilson, 7.54 vs 7.09 projected, 0.45 apart,
  a coin flip", with each player's opponent and how that defense ranks against the position. It uses the same
  projection as the rest of the league pages, in your league's scoring (the old "Your week" table used a simpler
  formula in League of Scrubs scoring, which is why a player could show 11.5 there and 10.3 on Waiver Wire). The same
  cards sit at the top of Matchups, with the start/sit board one tap below. Tap any player's name in a table — or
  search on the new **Player** page — for one screen on him: how much he is used, this week's projection with a bad
  and a good week, whether he is available (whose team, injury, bye, locked or not) and what he is worth in your
  league, including where he sits in his team's lineup this week.
- Behind the pages, League Lab now works out the **best legal lineup** for every team in both leagues, every
  week: all slots solved together (FLEX and superflex included — a WR who beats your QB2 goes in the superflex),
  byes, Out / Doubtful, IR and taxi left out, Questionable flagged, players whose game has started kept where
  they are. A kicker or defense you just picked up still fills its slot, counted as 0 until Sleeper has scored him
  in your league, and never ahead of anyone with a value; an empty slot now means nobody on the roster can play
  there. Each starter gets a **margin** — how many points the lineup loses without him — so the closest call
  of the week is named. For weeks already played it also computes the best lineup you could have started; it
  matches Sleeper's own max points (weeks 1–2: all 22 teams, to the cent, except one where it is 1 point higher
  by leaving a −1 defense out). No page shows it yet: the start/sit, waiver and roster views are being rebuilt on it.
- **Team Hub, Trade Finder and League Intel now read your real lineup.** Team Hub opens with the answer: your best
  lineup this week and your closest call (e.g. "FLEX, your starter over your best bench player by 0.15"), the next four weeks
  and your depth, each ranked against the league, and how your starters got there; the roster is one table
  (player, slot, value, margin, acquired). **"Acquired" is now right for the dynasty**: it reads every season of the
  league, so a 2023 trade says "Trade 2023 offseason · from <the manager you traded with>", not "Waiver / free agent". Trade Finder lists
  buy-low and sell-high players by position with what each would add to your lineup and cost his owner's, this
  week and over four weeks — a WR who beats your FLEX counts, a third QB behind two starters does not. League Intel
  ranks every team on this week, the next four weeks and depth. The old position-by-position strength bars are gone.
- **What the board said before kickoff is now kept.** From week 4 on, each week's projection v2 board (Rankings)
  is frozen when the week's first game kicks off: later refreshes no longer rewrite it, the page says "the board as
  published before the first kickoff (Thu …)", and the "How the model is doing this season" strip is scored on that
  frozen board. Weeks 1–3 were played before this existed, so their projections are labelled as **refit values**
  (from a later run of the same model), on the board and in the strip. Every page also warns when the injury report
  is stale ("Injury report is from Sat Sep 26, 7:02 AM ET — treat Questionable tags as stale (…)") — when it was
  loaded before the last final game's date or more than 48 hours before the next kickoff.
- Behind the scenes: the nightly data refresh can now run on GitHub's servers (about 7:40 a.m. Eastern) instead of
  Andrew's laptop, so a closed laptop no longer means yesterday's numbers. Same steps, same checks; the banner on every
  page still says when the data was last published.
- The "loaded" line under every page title now shows Eastern time with the label ("**nflverse** loaded Tue Sep 29,
  4:34 PM ET"), like the injury warning below it, and it means when that data arrived from the source: a nightly
  rebuild no longer makes week-old files look like they loaded this morning.
- The live board no longer jitters between refreshes with no news: two fits of the same data now give the same
  numbers (the training rows were read in an unordered scan, which moved the model's internal validation split;
  differences reached 1.5 points on a player).
- **Waiver Wire now answers "who should I claim, and who goes?"** Pick your team and the page opens with the claim
  that improves your lineup most, in one line: "Claim Michael Mayer (TE), drop Dylan Sampson: +1.1 this week at TE,
  +2.4 over the next 4 weeks", with the player he pushes out of your lineup and his projection (the same numbers as
  your lineup elsewhere, no second model). Every free agent is tried against every player you could drop, and your
  whole lineup is rebuilt each time — FLEX and superflex included, byes and the dropped player's own future starts
  counted over four weeks. Then the best **cover** for a coming bye, a **flyer** on someone with no games yet, or a
  plain "Nothing beats what you have". The full ranked list is one tap away; browsing every free agent moved under
  it. The "Adds worth a claim" position-by-position shortlist is gone.

## 2026-09-27 — Your league's scoring on every league page

- Team Hub, Waiver Wire, the Matchups start/sit board, Trade Finder, League Intel and the League page's draft review
  now price every player in **the league you picked**: PPG, PPG over the last 3 and 5 games, xPPG and PPG − xPPG,
  positional strength, roster-value and keeper ranks, draft season points. Until now a second league saw those in
  League of Scrubs scoring — Josh Allen showed 38.2 PPG on the Forever Unclean Dynasty Team Hub; it is 49.6 there
  now, exactly his Sleeper points per game. Nothing changes for League of Scrubs.
- The NFL research pages — Players, Trends, Receivers and defense vs position (with the Opp rank columns built from
  it) — keep one scale for everyone, League of Scrubs scoring, and each now says so. The sidebar notice is down to
  that one line.
- Home's "highest projections" panel is labelled for what it is: the baseline formula in League of Scrubs scoring.
  Projection v2 in your league's scoring is on the Rankings page.
- The sidebar says what kind of league you picked in one line under the league name, on every page
  ("12-team superflex dynasty · full PPR · 6-pt pass TD · yardage bonuses"); the key-by-key scoring differences
  moved into a collapsed "Scoring differences vs the reference league" section, one click away.
- Waiver Wire opens with **Adds worth a claim** for your team: per position your league starts, up to three free
  agents who beat your weakest projected starter this week (projection v2, your league's scoring) or your best
  bench player's PPG, each saying so in words ("+0.3 over your TE1 this week (Proj 7.9 vs 7.6)") with floor and
  ceiling; otherwise "Nothing on the wire beats what you have at RB." The free-agent table now ranks by projection
  v2 for next week by default; every other ranking and filter is still there.
- Rankings (projection v2) has a new strip, **"How the model is doing this season"**: once a week is complete, the live
  board is scored like the backtest — per position, this season's rank correlation and floor–ceiling coverage next
  to the backtest's, with the number of weeks scored. After weeks 1–2 of 2026 RB is at or above its backtest in both
  leagues, WR and QB below (QB 0.43 vs 0.54 in League of Scrubs) — two weeks is a small sample.

## 2026-09-26 — Projection v2

- Rankings now default to **Projection v2**: a projected stat line (targets, receptions, yards, TDs, carries,
  attempts, INTs) per player-week from a gradient-boosted model, priced in **your league's** scoring, with a
  **floor (P10) and ceiling (P90)** calibrated so about 80% of outcomes land inside. The baseline formula stays
  as the check; the backtest section scores both on seasons the model never saw, per league.
- Fixes from the first two-league walkthrough: League and Kickers pages pick the season within the selected
  league; League Intel history is per league; blank cells are blank (not "None"); no kicker options in a league
  without a kicker slot; superflex counts as a second QB starter; dynasty leagues get "roster value" instead of
  "keeper facts"; dates render as dates; Rankings only offers played weeks and the next one.

## 2026-09-26 — Second league

- Several Sleeper leagues at once: `LEAGUE_LAB_SLEEPER_LEAGUE_ID=<id>,<id>`; the first is the
  *reference* league whose scoring prices NFL-wide pages. `?league=<id>` opens the app on a league;
  the sidebar lists where a league's scoring differs from the reference.
- Scoring keys a league might use that were unmapped are now recomputed: yardage-game bonuses
  (`bonus_rec_yd_100` …, exclusive buckets), 40+/50+ yard touchdowns (from play-by-play) and
  distance-bucketed missed field goals. Expected points leave bonuses out on purpose.
- Sleeper's "no previous league" marker (`"0"`) no longer produces a failed partition.
- The league and team you pick now carry across pages (Streamlit drops the URL's `?league=&team=`
  when you switch pages; the choice is remembered for the browser session, and a shared link still
  wins when it carries one).
- A league without kicker slots no longer breaks Trade Finder and League Intel; a table missing
  during a hosted refresh shows a notice instead of a traceback; the Rankings guard no longer
  demands a mart the page does not read.

## 2026-09-26 — Share-ready beta

- Hosted publishing: `make sync-hosted` pushes the marts (never raw data) to a hosted Postgres in one
  atomic transaction; the app reads Streamlit secrets; optional beta password; feedback link.
- Sidebar **Table detail** toggle: *Essentials* hides denominators, noise statistics and fine-grained
  counts on every table; *Everything* shows every column.
- Home is a landing page: your week at a glance, what's new, data sources and licences.
- Rankings (page 4): a transparent weekly projection per position with form / usage / matchup / Vegas /
  home terms and a backtest scoreboard (2023–2025 out of sample).
- Play-by-play layer: first-read target share, routes proxy (TPRR / YPRR), context splits by half,
  score state, down & distance and QB on the play; true dropbacks; red-zone shares.
- Trends (page 3): which usage metrics moved over the last three games beyond a player's own noise;
  momentum; defenses getting softer or stiffer.
