# Handoff — League Lab, 2026-10-05

For the next agent (Claude Code or any other) picking this repo up. Read in this order:
`AGENTS.md` (rules) → this file → `docs/PROJECT_PLAN.md` § Iteration 9 (the tasks) →
`docs/STATUS.md` (evidence) → `docs/METRICS.md` and `docs/DATA_MODEL.md` when touching a metric or mart.

## Where things stand

* **MR-1, the matchup reads (2026-12-28)**: `docs/MATCHUP_READS.md` is the contract; STATUS § "MR-1". Traps: the card answers for the
  week being decided only, so `cardFits` must stay in front of anything it says; an older API has neither `alternative` nor `beyond`, and
  the page then says less, never "steady"; `.nx-*` rules are scoped under `:root[data-ui="next"]` and beat utilities (use `!`).
* **MX-2 and MX-3, the plays behind the matchup (2026-12-28)**: `docs/PLAY_EVIDENCE.md` is the contract (px1.0); METRICS
  § "Play evidence"; STATUS § "MX-2, MX-3". Traps: both evidence routes answer 200 with every section `missing` and a
  `notice` until the hosted marts exist, and `corner_evidence` falls back to the old column list (pass defenses null)
  until `mart_cb_rankings` has `pass_defenses`; a sack is nearly always also a QB hit, so count plays, never credits;
  FTN lags the play-by-play, and its blitz and QB-fault coding changed in 2026, so never compare seasons; `sacks_charted`
  means "carries FTN's flag" (an FTN row with a null flag is uncharted); five of the marts are in `SLIM_TABLES`, so the
  hosted copy holds the newest seasons only; a changed `PBP_CORE_COLUMNS` reloads every season's file once
  (`_columns_changed`). MX-4 to MX-6 are open; the pilot's queue is `scripts/film_pilot_queue.py`.
* **HF-3, the game's weather on the photos (2026-12-28)**: `docs/HOME_FIELD.md` § "The game's weather and light". Traps: a player's header is
  now the stadium of his week's game, not always his home; `wx_code` (clouds, fog) needs a nightly after the deploy; display only.
* **HF-1, Home Field (2026-12-28)**: `docs/HOME_FIELD.md` is the contract; STATUS § "HF-1".
  Traps: a photo needs its row in `lib/venueCredits.ts` or it is not shown; the owner's own photos are not licensed and stay out
  of this public repository; `BUF00` is two buildings, told apart by season; `league_lab.stadiums` stays standard library only.
* **MX-1, the corner's explanation (2026-12-28)**: `docs/MATCHUP_EVIDENCE.md` is the contract (MX-2 to MX-6 are not
  started); METRICS § "The corner's explanation"; STATUS § "MX-1". Traps: the block is `null` until the hosted
  `mart_cb_rankings` has the new columns (a nightly), and the sheet then shows the rank alone; `pass_defenses` is null on
  purpose (the play-by-play's `pass_defense_*` and `qb_hit_*` ids are not in the ingest's column list); the medians are the
  ranked pool's, so never recompute them after a team filter; `last_4` sits inside `season`, so no "recent against before".
* **UX-1, the site redesign behind a flag (2026-12-28)**: `docs/UX_OVERHAUL.md` is the contract; STATUS § "UX-1". On for everyone since
  2026-12-28; `?ui=classic` keeps the old screens. Traps: classic and next share `Matchups`, `CompareResearch`, `Waivers` and `League`, so a change there
  needs both looks checked; `lib/next/pages.ts` must return the loaded component itself (a wrapper remounts the screen on
  every address change); the web and the API ship together (`points_in`, corner ids and photos, target counts); Vite allows
  one preview per folder, so parallel Playwright shards each need their own checkout, and a shard that never started reports no failure.
* **UH-2, the defense's absences as matchup evidence (2026-12-27)**: METRICS § "The defense's absences"; STATUS § "UH-2".
  Traps: `league_lab.defense_out` holds copies of `docs/evidence/uh1/effects.csv` rows (a test compares them; the file is not
  in the image); the counts are last night's `ops.gx_team_week`, while In the Trenches and the corner check lay ESPN's
  feed over the reports, so they can differ for a few hours; never let a projection read it.
* **TR-1, In the Trenches (2026-12-27)**: `docs/TRENCHES.md` is the contract; STATUS § "TR-1". Traps: the API and the record
  run the same `league_lab.trenches.build`, so a rule changes in one place; after kickoff the page answers from
  `ops.trench_snapshots`, never recomputed; `INA` in the weekly roster counts only for its own played week; a depth chart
  row beats an older roster file on which team a man is on; ESPN's feed is closed in the cloud container (fixtures only).
* **SCT-2, routes, coverage and touchdown points (2026-12-26)**: STATUS § "SCT-2". Traps: the per-route stats exist only
  for completed seasons, never fill them for the season in play; `separation_man` is in the catalogue as unavailable on purpose.
* **SCT-1, Compare's scatterplot (2026-12-26)**: STATUS § "SCT-1". Traps: it is `mode=research&view=scatter`, so a link
  must carry both; `fieldOf` picks the Top 10 / 12 before it drops players without a number, keep that order;
  `sceneOf` lays out both the page and the PNG, so change it there, never in one painter; `who` and `own` are
  this-screen-only and must stay out of `copyLink`, the PNG and the CSV.
* **QA-1, the QA sweep's fixes (2026-12-26)**: STATUS § "QA-1" (what is partly done or left). Traps:
  `analytics.mart_player_ros_projection.ros_points` can be NULL (no games left), so a `desc` needs `nulls last`; a game is over
  when final or 4 h past kickoff, in `ros_games.py` and again in `trades.MARKET_SQL`; the trade routes answer 409 for a
  league whose season is over; `/api/status` gives its operational blocks only to an operator (`operators.py`); a played
  game can have no expected value, so partial windows are normal; the rookies class drops a player with no NFL team and no
  id whose name and position are on the next class's board (it removes, it never identifies). A fresh database has no
  frozen board, so `scenario_lives_after_the_alert_until_expiry` fails there in mid-week. Owner's open calls:
  the class `/dynasty/rookie-rankings` shows (now 2026), PlayerWire, passkey user verification for editors.
* **Backfield split, bs1.0 (2026-12-26)**: STATUS § "Backfield split". Traps: his own table counts the games he played,
  the all-backs table every team game (both labelled), so the two differ by design; snap share is summed snaps, not
  the mean of weekly shares that Stats shows. No return offered for a back: check `player_team_history.roster_status`.
* **CMP-1, Compare's research view (2026-12-26)**: STATUS § "CMP-1". Traps: a bare `/compare` is Research, a link with
  `a` and no `mode` is start / sit (`modeOf`), so a new link to either must say `mode`; the API answers "bye" for a team
  that has not played yet in the week in play and "out" for games outside "last N games" (`weekCells` prints "—").
* **RB-W, running back matchups to watch (2026-12-20)**: `docs/RB_MATCHUPS.md` is the contract; STATUS § "RB-W".
  Traps: the base RB run-matchup build the brief extends does not exist, so there is no run grade (`run.grade` null,
  Room to run off); the window ends before the target week (no lookahead) and FTN lags ~48 h; `mine`/ownership keys are
  stripped for `ref:` keys; nothing here may write a projection (a test greps the module).
* **Live checks against Sleeper (2026-12-20)**: this cloud sandbox reaches `api.sleeper.app` and the live site, so
  "no Sleeper in the sandbox" is out of date. DY-1, DY-2, DY-4's owned picks and MS-1 were checked field by field
  against raw Sleeper; two bugs fixed on `claude/busy-clarke-s0p2n1` (champions a season early in the recap's history;
  a first-season rookie draft read as a startup). STATUS § "Live checks 2026-12-20". Trap: a champion is the season's
  own final, never the next season's metadata.
* **MS-1, My Season Release 1, built and tested on a branch (2026-12-19)**: Recap's My Season / League switch
  (`view=mine`), the lineup replay (`POST /api/recap/replay`), the rookie class and the depth chain, one story card on
  My Week. `docs/MY_SEASON.md` is the contract; STATUS § "MS-1". The brief's numbers reproduce on the real leagues
  (`scripts/my_season_acceptance.py` on a local download). Traps: fixtures are synthetic (`make_my_season_fixtures.py`)
  and the web e2e asserts their recorded numbers, so regenerating them means updating `e2e/ms1/my-season.spec.ts`;
  `/api/recap` stays team-free (a test pins it); Releases 2–3 (policies, schedule swap, trades, grades, dynasty
  outlook) are not started.
* **DY-11, the College Film Room and prospect game logs (2026-12-19)**: `docs/COLLEGE_FILM.md` is the contract (with
  "as built" notes per part); STATUS § "DY-11". New nightly step `scripts/college_games_load.py` (after the seed, before
  the film scan). Traps: no source confirms a DNP (shown "No stat line"); game dates are America/New_York; a "2027 NFL
  Draft" title year is a class, never a season; team broadcasts are `condensed_game` and never count as his games
  (`t:` group key); the board seed's receiving TD are low (play file) — show box-score totals.
* **DY-8b verified on production (2026-12-19)**: backfill complete (16 sources), college draft-year seasons fixed, counts and
  screenshots in STATUS § "DY-8b round 3 — verified on production". Open: `?tab=film` on the /player page.
* **DY-8b round 3 (2026-12-18)**: film on the player card (Film tab, Watch film on Overview, Game log actions), the Film
  Room by player-game (`GET /api/film/groups`), box score beside the clip (`/film/line`), league scopes, seven candidate
  NFL channels resolved by the scan, Curtain Call priority, playback states. `docs/FILM_ROOM.md` § "Round 3 as built".
  Film publishing is fully automatic by the owner's decision (reviewer `auto`; kill switch `LEAGUE_LAB_FILM_AUTO`).
* **DY-8b, NFL film and the Film Room, is built on a branch** (2026-12-18): `docs/FILM_ROOM.md` is the contract,
  HOSTING § "DY-8b" the owner's steps. Nothing is real yet: the provider check has never run against YouTube, and no
  source or review exists on Neon. Traps: `film_api` must be imported after `league_lab_api.main` (circular import);
  the api tests re-record `web/fixtures/prospect*.json`; the inbox lists every review (filter on `state`); no film view
  may read `analytics` (the sync drops it with CASCADE).
* **DY-12, rankings provenance and permissions, is in** (2026-12-20): every snapshot needs a manifest beside it (checksum,
  collection, methodology, permitted use, validation, per-provider pages and statuses); the 2027 CSV is immutable
  (checksum pinned). Two switches, independent: `ranking_sources.public_ok` (needs `permission_individual = granted`)
  and `ranking_publication.consensus_public`. Traps: provenance is not permission; a provider host the sandbox cannot
  reach is an access limitation, never evidence the provider is not real; the repository is public, so committing a
  provider's ranks publishes them. `docs/PROSPECT_RANKINGS_TERMS.md`.
* **DY-10, the Rookie Big Board, is in** (2026-12-18): /prospects has three modes (Big Board, Prospect Explorer, ISAF
  Scouting Board when `our_rank` exists), and a prospect opens on his own page (`/prospects/<class>/<id>-<slug>`). Traps:
  the processing order (source over the whole class, then filters, then scope) is the point of the change, so keep it;
  `rk:<key>` rows (ranked, no board row) open on `?player=`; the film iframe is re-created per pick (`{#key}`), so a
  changed `src` never adds a Back step. Owner decisions: `docs/HANDBACK_DY10_ROOKIE_BIG_BOARD.md`.
* **DY-9, outside rookie rankings and the ISAF consensus, is in** (2026-12-18): snapshots in
  `config/prospect_rankings/`, loaded nightly before the seed. /prospects opens on the consensus, top 50, in the
  league's format. Providers' own ranks stay hidden until `ranking_sources.public_ok` (docs/PROSPECT_RANKINGS_TERMS.md).
  Traps: `our_rank` is Andrew's and is never filled from the consensus; the row key on the page is `id` (an athlete id,
  or `rk:<name|pos>` for a ranked player with no board row); `Prospects.svelte` has `fmt` (numbers) and `rf` (the
  league format).
* **DY-8, the film library's first slice, is in** (2026-12-17): YouTube film for the prospect board. The nightly
  proposes, Andrew approves in DataGrip (`film.inbox`), and approved film plays on the prospect's sheet. It is off until
  `LEAGUE_LAB_YOUTUBE_API_KEY` and `film.source` / `film.target` rows exist (HOSTING § "The film library"). The NFL
  cards are DY-8b. Traps: a title match is only a proposal (rule 3 holds); `test_dy8_film.py`'s Postgres test needs
  `LEAGUE_LAB_FILM_TEST_DSN` pointing at a scratch database it may drop schemas in.
* **SEO-1, search discoverability (2026-12-18)**: public pages are server-rendered into the shell (dynasty and
  rookie rankings, the ISAF consensus 1QB/superflex rookie rankings (DY-9) for the next class, prospects with historical comparisons, NFL player profiles and leaderboards, research), with robots.txt per host, a sitemap
  with content dates, JSON-LD, real 404s, and the nightly's publication record + IndexNow. Read `docs/SEO.md`; the
  owner's steps are in `docs/OWNER_SETUP.md`. Traps:
  * a new SPA path goes in `api/league_lab_api/public/spa.py` too, or it answers 404 (a test compares the two);
  * a new public page is a family module in `public/` (`resolve` + `entries`), writing HTML only through `markup`;
  * the e2e run rewrites `docs/handbacks/` (restore before committing).
* **The ISAF redesign's sixth slice is in** (2026-12-17): league setup (the head, the step pills, the platform
  cards, Try again on a platform failure, the scoring-estimate line before the team choice) and the phone's
  one-control league + team picker — `docs/STATUS.md` § "sixth slice", `docs/DESIGN.md`. Still open from the brief:
  the fields the API does not send (Compare's kickoff, Dynasty's league type, the watchlist's changed status and
  next kickoff). DFS is dropped.
* **The ISAF redesign's fifth slice is in** (2026-12-16): About (the model line, the grades table, graded first),
  the blog and its articles (the reading position survives the drawer), Account (returning sign-in apart from
  creating, what syncs) and Watchlist (why sign in, one passkey CTA that comes back) — `docs/STATUS.md` § "fifth
  slice", `docs/DESIGN.md`. DFS is dropped from the redesign (Andrew, 2026-12-16). Still open from the brief: the
  setup screen's restyle, the phone's one-control league + team picker, and the fields the API does not send
  (Compare's kickoff, Dynasty's league type, the watchlist's changed status and next kickoff).
* **The ISAF redesign's fourth slice is in** (2026-12-16): Dynasty as three views, Rookies' quick filters, DFS's
  optional file step, the research context lines — `docs/STATUS.md` § "fourth slice", `docs/DESIGN.md`. Still open
  from the brief: Compare's kickoff and Dynasty's "market research" mark (both need a field the API does not send),
  league setup (/leagues: the flow already shows the step, the platform and one field; a restyle only), support and
  editorial (About, Blog, Article, Account, Watchlist), and the phone's one-control league + team picker.
* **The ISAF redesign's third slice is in** (2026-12-16): the public home (the question, the list after the
  actions on a phone), Stats (one View menu, the comparison bar) and Draft (one row per manager across both charts,
  the picked manager's profile) — `docs/STATUS.md` § "third slice", `docs/DESIGN.md`. Still open from the brief:
  research (Compare, Matchups, Trends, Dynasty, Rookies, Prospects, DFS), setup (/leagues), support and editorial,
  and the phone's one-control league + team picker.
* **The ISAF redesign's second slice is in** (2026-12-16): My Week, the waiver claim cards and the League screen
  (standings by default, the rest as `?view=` views) on the brief's patterns — `docs/STATUS.md` § "second slice",
  `docs/DESIGN.md`. The rest of the brief's pages (Stats, Draft, the public home, research / setup / support /
  editorial, the phone's one-control context picker) are still open.
* **The ISAF redesign (2026-12-16) is one slice in**: the shared tokens (`web/src/app.css`; DESIGN.md § Tokens),
  the trade calculator and Partners (DESIGN.md § "The trade screens"), the league's `rules` on `GET /api/team` and
  the trade card. The other screens wear the tokens but keep their layouts — STATUS.md § "The ISAF redesign" lists
  what the brief still asks for, page by page, and the data questions to settle against the model before any
  number changes. `wide` is now 1024 px. The brief, the PDF and `isaf-theme.css` are Andrew's uploads, not in the
  repository.

* **The product's name is isuckatfantasy** (2026-10-04, Andrew: "rename the app effective immediately"; he is on the
  domain). One constant on each side — `web/src/lib/brand.ts` (`APP_NAME`, `APP_MARK` "isaf"; the icons from
  `web/scripts/make-icons.py`) and `api/league_lab_api/settings.py` (`APP_NAME`) — every sentence a manager reads
  takes it from there. The codebase, the package, the `LEAGUE_LAB_*` variables, the roles, the repository, the
  Render service and the console stay League Lab. **The domain `isuckatfantasy.io` (2026-10-04)**: Cloudflare has
  the two DNS-only CNAMEs and SSL "Full" (done by the PO on Andrew's yes); `render.yaml` carries `domains:
  [isuckatfantasy.io]` (the service is Blueprint-managed: the push syncs it, Render adds `www.` and the certificate);
  README / HOSTING § "The domain" / DEPLOY / smoke.sh say the address. **Verify after the push**: Render's service
  page lists the domain as verified; `https://isuckatfantasy.io/api/health` answers. The
  `image` workflow's smoke step and `scripts/smoke.sh` assert the product name in the served page title (the rename's
  first CI run failed there; fixed 2026-10-04) — a future rename changes `brand.ts`, `settings.py` and those two lines.

* Everything through **Wave A of Iteration 9** is built, tested and committed: two Sleeper leagues side by
  side (`LEAGUE_LAB_SLEEPER_LEAGUE_ID=<reference>,<other>`), the Phase 2 play-by-play layer, the
  OLS baseline rankings with backtest, and **Projection v2** (per-league stat-line projections with
  a calibrated floor/ceiling, walk-forward validated 2021–2025). The Streamlit console is live on Streamlit
  Community Cloud and **the beta (FastAPI + Svelte, any Sleeper league) is live on Render:
  `https://league-lab.onrender.com`** (Blueprint `league-lab` from `render.yaml`, Starter, Ohio; deployed
  2026-10-02, every route and screen checked on the server — `docs/STATUS.md` § "Deploy"). Both read the
  Neon Postgres copy. **Who writes Neon: GitHub Actions' nightly** (Wave H's one writer), live since
  2026-10-02 evening: Andrew set its three secrets (`LEAGUE_LAB_SLEEPER_LEAGUE_ID`, `LEAGUE_LAB_HOSTED_ADMIN_URL`,
  `LEAGUE_LAB_HOSTED_APP_PASSWORD`), run #4 failed on `pg_dump` 17 vs Neon's Postgres 18 (fixed: the runner is
  18, `bded338`), run #5 went green in 23 min with `verified: all 79 relations … on the hosted copy`. The Mac's
  08:00 launchd refresh builds only the Mac's database once `LEAGUE_LAB_MAC_WRITES_HOSTED=1` is out of its `.env`
  (Andrew removes it the same evening; if it is still there, remove it — two publishers overwrite each other's
  record). It runs at 07:37 ET; a red run leaves the previous night's copy in place (`/api/status` shows load times).
* Two leagues: **League of Scrubs** (reference; 10 teams, half PPR, K + DEF) and **Forever Unclean
  Dynasty** (12 teams, superflex, full PPR, 6-pt pass TD, yardage and long-TD bonuses, no K/DEF).
  Since **S-01a** (done 2026-09-27) league pages price every player in the selected league's own
  current scoring (`fct_player_game_league` → `mart_league_player_season` → availability, keeper
  facts, positional strength, league draft); the NFL research pages, defense vs position (and the
  Opp rank columns), the baseline formula and the projection features stay in the reference
  league's scoring (`points_current_scoring`) and say so.
* Test agents walked every page on both leagues on 2026-09-26; every finding is fixed, the
  per-league pricing last (S-01a; evidence in `docs/STATUS.md` § "S-01a").
* **Iteration 39 (2026-12-15), the off-season direction — read `docs/DYNASTY.md` first.** Andrew wants the site
  optimised for dynasty (rankings from a feed, superflex, rookie evaluations), a season-recap page and a draft-trends
  page from two mocks, and the draft mock's look everywhere. **Built: DY-1**, `/draft` under Research (Sleeper leagues
  only; `GET /api/draft-intel`; the rules in `src/league_lab/draft_intel.py`; synthetic three-season fixtures of the
  Test League from `api/tests/fixtures/make_dy1_fixtures.py` — never seen a live league). **Not built, waiting on
  Andrew**: the dynasty value source and its terms (DY-3; the sandbox reaches no feed host), on demand or nightly
  for the recap (DY-2), which parts of the draft look go everywhere (DY-6). Rookie evaluations (DY-5) cannot exist
  before the NFL draft (late April 2027). The October review's "no complete dynasty valuation engine" stands.
  Trap: the fixtures e2e writes hand-back screenshots into `docs/handbacks/`; `git checkout -- docs/handbacks` before
  a commit, and set `SHOTS_DIR` outside the repository.
  **DY-3 built the same day** (Andrew: "Use DynastyProcess"): `src/league_lab/dynasty_values.py`, `GET /api/dynasty`,
  `/dynasty` under Research, one sentence on the card; identity by FantasyPros id through the id table's new
  `fantasypros_id` column. **Read `docs/DYNASTY_TERMS.md`**: the repository's LICENSE is GPL-3.0 (SOURCES.md had said
  MIT) and three questions wait on Andrew before the feature leaves the free beta. The api test conftest points every
  test at the fixture excerpt (`api/tests/fixtures/ff/values.csv`); regenerate it with `make_dy3_fixtures.py` from the
  real files (never committed). A fresh server with no network shows "Dynasty values are not available right now".
  **DY-4 (first part) and DY-5 the same evening** (Andrew, from his phone: the tendencies card's format, "add the
  dynasty stuff to our trade calculator", "the draft strat for rookies", "Dynasty rookie rankings … the 2027 class",
  then the recap): both trade calculators carry `dynasty` (`dynasty.trade_block`: DynastyProcess totals per side in
  the league's flavour, a lean within 10%, unknown assets named; a fourth "kept apart" line, never in the verdict);
  draft intelligence reads a dynasty chain's rookie drafts only (`basis: rookie`, the startup listed not counted,
  first-half early rounds, rookie archetypes); `/rookies` under Research from DynastyProcess's `db_fpecr_latest.csv`
  (`src/league_lab/rookie_board.py`, `GET /api/rookies`; the class rule in its docstring — the 2027 prospects appear
  when FantasyPros flips the page, late January–early February, as a pre-draft board). Fixtures: `ff/fpecr_latest.csv`
  (`make_dy5_fixtures.py`, which also adds rookies' rows to `ff/db_playerids.csv`); the 66 `trades_evaluate_*` web
  fixtures were patched with the block (a script in fixture mode, not re-recorded). Traps: `dynasty.py` imports from
  `main.py`, so a script must import `league_lab_api.main` first; `rookie_board.table()` / `dynasty_values.table()`
  hold an empty table `RETRY_S` (the hold used to compare its missing path with `path()` and refetch every request).
  **DY-7 the next day (2026-12-16)**: Andrew wants rankings for the **2027** class, which no feed carries in
  December, and said "figure out a way to make one … a database … I could connect my DataGrip to … rank how I want".
  So: `prospects.board` on Neon (`scripts/hosted_prospects.sql`, schema never dropped by the sync), seeded nightly
  by `scripts/prospects_seed.py` from cfbfastR-data's 2026 college rosters + play-level stats (`src/league_lab/prospects.py`;
  CC BY 4.0; ESPN athlete id, never a name; 1,952 rows in production order), hand columns Andrew edits
  (`our_rank`, `tier`, `notes`, `hidden`, `fp_id`, `sleeper_id`; HOSTING.md § "The prospect board"), `/prospects`
  under Research. **Not yet seeded on Neon**: the first nightly after the merge runs the SQL and the seed; until
  then the page says "not available right now" (the gate's image has no table). Traps: the play file credits a
  touchdown catch to the passer only (receivers' TDs undercounted — said on the page); FCS production tops the
  seed (the level chip); the api tests stand in for `db.query` (`api/tests/test_dy7.py` `FakeDB`) — the SQL itself
  was run on a local Postgres 16 in the sandbox (`initdb` as `nobody`; the evidence in STATUS), not in CI.
  **RM-1 the same day**: Andrew's side mission, a rookie model from college stats — `analysis/rookie_model/` and
  `docs/ROOKIE_MODEL.md`. The finding is the brake: draft pick alone beats every college feature held out (2018–2023
  classes, 437 players); do not let a college-stats ranking onto a page as a prediction. The inputs (~900 MB) are
  downloaded, not committed (`ROOKIE_DATA_DIR`); `out/dataset.csv` is.
  **DY-2 the same day: the season recap, on demand** (`src/league_lab/recap.py` pure, `GET /api/recap`, `/recap`
  under Research), with the feature Andrew relayed — rookie drafts graded in hindsight per pick and per franchise; the
  overall grade is value over the slot (value today minus the going rate of that part of the draft in this league),
  with value per pick, hit rate and slots beaten as the breakdown (chips). The
  traps: every section has its own `available` and `basis` (Sleeper does not always carry `starters` or
  `players_points`; the fixtures show both states); the moves are read through the current `leg`, the weeks through
  `last_scored_leg`; the first season's biggest draft is the startup and a short second one is a rookie draft
  (`draft_kind` alone calls every first-season draft a startup); a prior season's weeks are read only when Sleeper
  still serves them, and the grades say which seasons were counted. Seen live on the dynasty league (six drafts
  graded in 10 s). The same evening Andrew asked for the grades to go off dynasty value and noticed his roster split
  in two across a change of Sleeper account: the grades now carry a value lens (main when DynastyProcess is loaded)
  and a points lens, and both the grades and the all-time history group by roster (franchise), every manager named.
  He also doubts one 2021 attribution (Zach Wilson): Sleeper's pick record says roster 1 / bdv128; a traded pick's
  record on Sleeper is what we show, and DY-4's `traded_picks` half is where to check it. **Next**: Andrew on
  `/recap` with his dynasty league, then DY-4's open half (owned picks from Sleeper's `traded_picks`), the recap's
  shareable image, and the FantasyPros link on the board when the rookie page opens.

## The tasks, in order (details and acceptance in `docs/PROJECT_PLAN.md` § Iteration 9b)

Wave A (S-01a, U-10, U-11, M-06) is delivered. **Wave B** builds the decision engine from
`docs/league-lab-next-iteration-2026-09-29.md`:

Round 1 (independent, in parallel): **B1** exact lineup service · **B5** decision record (frozen
projections, published drift) · **B6** GitHub Actions nightly — **delivered 2026-09-29** (`ba2c9c5`,
STATUS § "Wave B / PO merge and QA — round 1").
Round 2 (all consume B1): **B2** roster value and rankings · **B3** waiver engine · **B4** player
card + My Week — **delivered 2026-09-30** (STATUS § "PO merge and QA — round 2"), with the acceptance amended by Andrew's mobile review (plan § "Round 1 status and
Andrew's mobile review": answer-first cards, phone width, one projection, plain words). Then
Iteration 10 as Wave C: round 1 (U-13 mobile pass + U-16 League consolidation, U-14 plain-language
pass + U-15 model explainer, R-13 kicker and defense projections) **delivered 2026-09-30**; round 2 (**C4** T-01 trade
evaluator + T-02 simulator · **C5** R-14 cornerback matchups + R-15 defense-vs-position picture + R-11 matchup
comparison · **C6** R-10 role alerts + R-12 scenario upside + U-17 Receivers/Kickers context) **delivered
2026-09-30**. Iteration 10 is complete apart from P-01 (profiles + any league), which needs a design note first.
**Iteration 12 (Wave D) delivered 2026-10-01: projection v3.0** (starting-QB inputs at QB, teammate-out inputs
at RB/WR/TE — every other candidate group was tested through the feature harness and dropped), the 50% range,
per-tier calibration, the win probability on the decision cards, and the front-end spike with its decision note
(`docs/FRONTEND_DECISION.md`). Next: Andrew's decisions on the front end and P-01; the weather backfill and
kicker-wind re-test; the Iteration 11 operations rows.

**Iteration 13 (Wave E) delivered 2026-10-02 — from a lab to a product** (Andrew's direction: a $4–5/month
tool the fantasy population would pay for): "Our record" (Sleeper's own projections archived before kickoff
and scored against ours — the record starts the first week the nightly pulls them; `make sleeper-projections`),
rest-of-season projections on Player / Rankings / Trade Finder, the any-league design and spike
(`docs/ANY_LEAGUE.md`: stat lines stored once, scoring applied per request; `/api/my-week` for any Sleeper
league id), and four more model tests (all dropped; two v3.1 leads in STATUS). **Next: Wave F**, the customer
app on the D7 stack (FastAPI + Svelte; Streamlit stays as the research console) — first step E3's proposal:
reference scorings + `ops.projection_lines` / `ops.projection_ranges`; then Wave G (accounts, payments, hosting,
one nightly writer). Andrew checks Sleeper's commercial terms before anything is sold.

**Iteration 14 (Wave F) delivered 2026-10-02 — the customer app, phase 1**: NFL-wide model outputs (`ops.projection_lines`
/ `_ranges` per reference scoring, `ops.kd_lines` / `_ranges`), the API for any Sleeper league (`/api/leagues?username=`,
on-demand My Week with the opponent, player card, rest of season, record; Sleeper client with caches + token bucket;
Dockerfile serving `web/dist`), the web app (username → picker → My Week → player → rest of season → record). Sleeper's
API terms: free for non-commercial use, a licence for commercial use — **not asked** (Andrew, 2026-10-04: a prototype he
would love to commercialize, the odds slim; the licence question waits until it is prod-ready). **Wave G** shipped as the beta. Run it: `cd web && npm ci && npm run build`, then
`cd api && uv sync && uv run uvicorn league_lab_api.main:app --port 8581` → http://localhost:8581/.

**Iteration 15 (Wave G) delivered 2026-10-02 — the lab in the app**: the research (trends, matchups, players, receivers,
compare, game logs) and the decisions (waivers, trades, team hub, league) for any Sleeper league on demand, a design system
(`docs/DESIGN.md`: dark-first, team colors, the player card as the unit, an inline-SVG chart kit), every screen in the
web app, "About the numbers" (the model explanation + the record). Same run commands as Wave F.

**Iteration 16 (Wave H) delivered 2026-10-02 — the beta on a server**: the deploy kit (`render.yaml`, the Dockerfile,
`image.yml`, `scripts/smoke.sh`, `docs/DEPLOY.md`), the gaps (upside stash, buy low / sell high, About's "what it leans
on most", one-query rest of season, search for any league), one writer (GitHub Actions publishes the hosted copy; the
Mac's launchd builds locally only), the NFL-wide boards in the record, the hosted relation closure in
`scripts/hosted_relations.py`. Deployed 2026-10-02 (`docs/DEPLOY.md`).
* **Wave I-0 (2026-10-03, after Andrew's beta walk — plan § Iteration 17)**: My Week (house and on-demand) re-solves
  the lineup at request time from an availability overlay — ESPN's public injuries feed (15 min on game days,
  hourly otherwise) + Sleeper's daily directory — and says who moved and why; Trends / Waivers / trades / ROS exclude
  players who cannot play (`api/league_lab_api/availability.py`, `src/league_lab/injury_feed.py`;
  `LEAGUE_LAB_AVAILABILITY=off` disables it). **MyFantasyLeague** leagues work on demand with `mfl:<id>` keys
  (`src/league_lab/mfl_client.py`, `platforms.py` — MFL answered in Sleeper's shapes, so no screen changed —
  `player_ids.py`, the nflverse id table downloaded into `LEAGUE_LAB_CACHE_DIR` once a day); the Leagues screen takes
  an MFL league link and a team picker. `docs/ANY_LEAGUE.md` § "Availability" / § "MyFantasyLeague"; `docs/MFL_TERMS.md`.
* **Wave I-A (2026-10-03, Saturday small hours)**: My Week's calls say why (`cards.reason_line`, shared with the
  console; a coin flip reads "A or B — a coin flip"), short names + headshots on the phone, Trends = "Below and above
  expectation" with reasons and a stat strip, the trade calculator as its own link with the interest dial and the
  window control (`window=week|next4|ros|playoffs`), the partner finder's sanity bound (`trades.sanity`), buy low /
  sell high on Trades, the rankings' pieces + "why this number" + the market line (`analytics.mart_market_line`,
  priced per league by `api/league_lab_api/why.py`), "How to read the rankings". M1: **no star penalty** (STATUS §
  "Wave I-A" M1): the gap Andrew sees is a level gap with the market (ours ~1–3 under Sleeper's top 24) plus an
  over-projected fringe; `calibration.py` exists behind `LEAGUE_LAB_PROJECTION_CALIBRATION` (off; WR fringe only).
* **Wave I-B (2026-10-03, Saturday midday, the second review)**: one availability truth
  (`availability.roster_context` — every screen reads the same overlay-adjusted roster; one lineup total everywhere;
  the cards' `status` / `strength`), navigation by task (My Team · Waivers · Trades · Players; About in the ⋯ menu; the
  player page inside the frame; the research pane `PlayerPane.svelte` / `lib/pane.svelte.ts` from any player name
  with Compare / Evaluate add-drop / Add to trade), Waivers short (top 3 + views, the best alternative before a drop),
  the calculator's pinned verdict, Favorable / Neutral / Difficult with one rank direction and corner certainty,
  **Value to my lineup** leading Season (`/api/ros?view=lineup`), the card's default content.
* **Wave I-C (2026-10-03, Saturday afternoon, dad's league)**: scoring and rosters are dynamic. A league's rules
  are data per position (`scoring.ScoringSpec`: rates, flat bands at any threshold, TDs and kicks by distance, MFL's
  whole-unit steps, premiums; `from_sleeper` / `from_mfl`; `anyleague.league_spec(league)`; the spec travels as
  `scoring_spec` next to the flat `scoring_settings` every old reader keeps) — actual lines priced exactly
  (`price_detail`), projected lines in expectation (`expected_frame` with `scoring_ev`'s threshold curves and
  TD-distance shares; MFL specs always, Sleeper specs behind `LEAGUE_LAB_EV_PRICING`, **off** until the nightly
  prices with the same engine so the player page and My Week agree). **The scoring check**
  (`/api/league/scoring-check?league=&week=`, `scoring_audit.check`): our points against the league's own for every
  rostered player of a played week — Scrubs and the dynasty 100% to the tenth (2026 weeks 1–2; the SQL macro agrees),
  MFL 70587 155 / 156 within a point. Slots are eligibility sets (`lineup.Slot`, `WR+TE`, `TMQB` / `TMPK` / `TMDEF`)
  and MFL team units are players priced from the team's starter; the Leagues card reads the lineup and the scoring
  back in the league's own words and shows the check; double headers name both opponents. dbt: `fct_player_game`
  (and the league twins) carry `pass/rush/rec_tds_10p`. Fixtures: `api/tests/fixtures/mfl/70587/`.
* **Wave I-D (2026-10-03, Saturday late afternoon)**: the nightly on the spec — `scoring.price_projected` is the one
  entry point for projected lines, called by `projections.price` (every nightly path) and `anyleague.price_lines`
  (the request side), so `LEAGUE_LAB_EV_PRICING` moves both at once (pinned bit for bit; the harness both ways in
  METRICS § "Expected-value pricing" → "On the nightly"); the team units on rest of season, the Team Hub, the League
  screen and the unit's card (`/api/player/mfl:0656`); the League screen's double headers and `/api/record` for MFL;
  Waivers fills an empty starting slot first; the player news line (`news_feed.py`, ESPN's public fantasy news
  endpoint, headline + link out, `LEAGUE_LAB_NEWS=off`; `docs/ESPN_TERMS.md`).
* **Wave I-E (2026-10-03, Saturday evening, the casual-user review)**: the third outside review
  (`docs/reviews/2026-10-03-mfl-70587-usability-review.md`) as the specification — the trade calculator keeps
  provider-keyed assets (`mfl:0682`; `parseIds` had dropped the colon) and names what it cannot analyse; Waivers'
  bye words come from the candidate's own move; platform words on MFL leagues; **My Week is a weekly action list**
  (`actions` ≤ 3 by urgency, combined calls, `set_line`, `edit_link` "Open MFL to edit your lineup", `nothing_submitted`);
  Waivers' top three lead with this week's gain; the dial is "Effect on their starters"; the Finder leads with the
  cheaper package; the trade result is told through the starting lineup (`trade_story`: starters in / out by
  membership, the cut, their side, the window, hold / waivers; no gains from slot renumbering); the dictionary
  (`docs/WORDS.md` § "The dictionary"); the setup screen with the team picker first; contrast ≥ 5.3. PO: the verdict
  without acceptance guesses, the lineup table's rows agreeing with the call (`annotate_swaps`).
* **Wave I-F (2026-10-03/04, Saturday night, the decision-quality review)**: the fourth outside review
  (`docs/reviews/2026-10-03-decision-quality-review.md`) — a drop's cost in pieces (`waivers.drop_cost`, `choose_drops`,
  14 columns on `ops.waiver_moves` and `mart_waiver_moves`; "Drop McPherson: Carlson replaces him at K"; stashes a
  watchlist; "no claim is worth a roster spot"); the finder ranked by gain beyond the best alternative
  (`decisions.best_alternative`, `beyond_alternative`, demotion, the value concepts named, `WeekStrip`); the matchup
  evidence (`research.matchup_evidence`: history · what changed · implication · `forecast_treatment` "contextual
  only"; the matchup tiebreak dropped when the corners changed); My Week's `review` lines ("No clear upgrade"),
  "What changed" (the "News feed" since Wave I-N), the pane trimmed, the language table, the I-E leftovers; **usage tracking** (`usage.events`,
  `scripts/hosted_usage.sql` run by the sync, `POST /api/usage`, the console's Usage page — no new secret; the table
  appears on Neon at the next nightly; `GET /api/usage/summary` says `ready`).

* **N2 (2026-10-03 evening, branch `playerwire-integration`; merged 2026-10-04)**: PlayerWire's briefs lead the news line (the Mac syncs
  them every 15 minutes into Neon's own schema `playerwire` as role `playerwire_writer`; ESPN fills the rest;
  `docs/PLAYERWIRE.md`). Waits on Andrew's yes to HOSTING.md § 5 as "one writer per schema", then five set-up steps. Merged over
  IF-4: ESPN's items keep IF-4's order and `about`; a PlayerWire brief is `about: "player"` (his by id); every item has `kind`.

* **Wave I-G (2026-10-04, overnight, six Opus devs; STATUS § "Wave I-G" PO section first)**: the record's `pricing`
  column and the request side following the record's label per week (M4; **the flip ships**: `LEAGUE_LAB_EV_PRICING:
  "1"` on the nightly's `project` step only — never on Render; the first nightly after the push prices weeks 5–18 at
  their odds, week 4 stays flat); v3.1 measured and off (M5: the cold-start prior is the keep worth finishing — on
  the stat line, v3.2); team units' season value, the Finder on season value above replacement, unknown is not zero
  (IG-1); the event store `events.events` written by the overlay / the news line / PlayerWire's briefs and read by
  "What changed" (the News feed) and the matchup evidence (IG-2; `scripts/hosted_events.sql` by the sync; `LEAGUE_LAB_EVENTS=off`,
  `LEAGUE_LAB_EVENTS_ESPN_NEWS=off`); the validation harness — `ops.lineup_record` frozen at kickoff,
  `mart_decision_record` / `mart_decision_calls`, `league-lab validate`, `/api/record` `decisions`, About's block
  (V-1; the first numbers are small-sample and unflattering: −1.2 a team a week on the rebuilt weeks 1–2 of Scrubs;
  the real record starts at week 5's kickoff); the stash writer's drop rule, MFL's freshness line, the waiver
  deadline, the MFL grade's qualification, usage retention 180 days (IG-3).

* **Wave I-H (2026-10-04, Sunday; five Opus devs; STATUS § "Wave I-H" PO section first)**: v3.2 (the cold-start
  prior on the stat line, on by default — `LEAGUE_LAB_COLD_START=0` turns it off; the first nightly builds
  `ops.calibration_oof`, ~3 min once), the decision record personal / live / MFL (`LEAGUE_LAB_RECORD_MFL` on the
  nightly), error states (`ErrorCard`), the stale state **operator-only** (Andrew: never tell people the data is
  stale), events retention, the nightly's failure summary, the I-G opens, the week's win probability. **Sunday
  afternoons turn ~45 API tests and 2 root tests red on any branch** (the on-demand path locks players as games kick
  off): compare against `main` at the same hour before believing a failure — **fixed in Wave I-I** (the pinned
  clock, `league_lab.clock.now()` + `LEAGUE_LAB_NOW`; the suites are green any day).

  **The nightly's trigger (2026-10-04)**: GitHub's `schedule` fired 3.5–6 h late every day since 2026-09-30 —
  `ops/nightly-trigger/` (a Cloudflare Worker, 07:37 ET + re-checks) replaces it as the clock; needs Andrew's
  fine-grained token in the Worker's secret (HOSTING § 5 "The trigger"). Until it exists, "Run workflow" by hand.

* **Wave I-L (2026-10-05, Monday 12:20–15:10 ET; five Opus devs; STATUS § "Wave I-L" PO section first)**: the
  deferred list. **Data**: `analytics.mart_player_ngs_week` (NGS weekly; the nightly's `dbt build` makes it, the sync
  publishes it — until then Stats says "Next Gen Stats arrive with the nightly update") and `src/league_lab/roles.py`
  behind the drawer's Role block (reads `player_team_history`, now windowed in `sync_to_hosted.sh`). **MFL**:
  transactions, live points, waiver order / blind bids — built on a synthetic fixture; **the transactions verified
  live 2026-10-05** on `mfl:70587` and `mfl:21861` (STATUS § "PO — MFL's transactions verified live"): MFL files a move
  made once a week's games have begun under the NEXT week, so `MFLLeagues.transactions` reads the next week's file
  with MFL's current week; a moved player on no roster is named from a directory read after the moves
  (`decisions.moved_directory`). No trade seen live yet (neither league has one).
  **Model**: `MODEL_VERSION` **v3.3** (the WR new-team scale, `LEAGUE_LAB_NEW_TEAM_SCALE=0` restores v3.2 on the
  `project` step) — the first nightly re-runs `backtest-v2` and the calibration once; `league-lab grade-odds` is a soft
  nightly step writing `analytics.odds_grades` (`/api/status` `odds_grades`; the Record page's table). **Memory**: the
  Sleeper directory trimmed at the read (`DIRECTORY_FIELDS` in `sleeper_client.py` — a new screen that needs a field
  adds it there; `/api/status` `memory.directory`), `LEAGUE_LAB_FINDER_LAZY_THEIRS` (default on). **Accounts phase
  2**: `accounts.connections`, `/watchlist`, `LEAGUE_LAB_PROVIDER_VERIFIED=espn,yahoo` on Render flips a provider to
  supported with no deploy; `ll_session`'s path is `/api`. Run `scripts/measure_memory.py` before touching the
  directory or the Finder again.

* **Wave I-M (2026-10-05/06, Monday night 22:45 – 02:00 ET; five Opus devs, an independent security review, a fix
  round; STATUS § "Wave I-M" PO section first)**: **the site is public** — `render.yaml` `LEAGUE_LAB_GATE: open`
  (`password` brings the beta password back; `auth.py`), a front door, **reference leagues** `ref:ppr` / `ref:half` /
  `ref:std` (`api/league_lab_api/refleague.py`: research routes with no team and no ownership; decision routes answer
  `needs_league`), the limiter (`ratelimit.py`: buckets `read` / `research` / `heavy` / `write`, the client from
  `CF-Connecting-IP` on Render, IPv6 by /64 and /48, an all-clients ceiling, 4 CPU slots — **a new route goes in the
  right bucket in `bucket_for`**; `ratelimit.client_group` is the one name of a visitor; never key on `request.client`:
  uvicorn's `--forwarded-allow-ips='*'` makes it client-written), the Guard (`security.py`: cross-site writes, body
  sizes, the CSP — a new outside host or inline script must pass it), `docs/SECURITY_PUBLIC.md` (what was checked and
  what is left). **Stats**: 101 columns in 12 groups (`stats.py` `CATALOGUE`; `mart_player_game_advanced`, PFR weekly),
  "Key stats" / "Full table" (`web/src/components/stats/`), `GET /api/players.csv`. **Accounts by passkey**
  (`passkeys.py`, `accounts.passkeys`; `LEAGUE_LAB_ACCOUNTS=auto` turns them on when the nightly has applied
  `scripts/hosted_accounts.sql` — for everyone; ceilings of 30 new accounts an hour / 200 a day; `docs/ACCOUNTS.md`
  § Passkeys). **DFS** (`src/league_lab/dfs.py`, `api/league_lab_api/dfs.py`, `/dfs`, `docs/DFS.md`): the user's
  DraftKings / FanDuel salary file → value, undervalued / overpriced, exact lineups; **nothing is fetched from either
  site** (their terms; the PO's tools cannot open them) and the parsers are **unverified against a real file**; the
  two POSTs run off the event loop one at a time (a semaphore) with a 5-second budget — keep it that way: the server
  is one process. **The sandbox's suites**: 92 API and 4 root tests fail on any tree in this session's database (2026
  through week 4, the clock pinned to 2026-10-03; five of them read the real date somewhere — unfound): compare
  failures by name against a run of `main` on the same database, never by count. **After the push the PO verifies live**
  (STATUS PO section): `/api/ratelimit` first.


* **Wave I-N (2026-10-06, Tuesday 09:20 – 13:00 ET; six Opus devs, an independent security review, a fix round;
  STATUS § "Wave I-N" PO section first)**: **`/` is the home page** when no league is remembered (`routes/Home.svelte`;
  `/home` always; a manager's `/` is still My Week) and `/leagues` is only "open your league". **The blog** is
  markdown files in `blog/` (front matter; `blog/README.md`; a push publishes; `api/league_lab_api/blog.py`,
  `lib/md.ts` `mdDoc` — escape-first, extend it there and nowhere else; the shell's per-path meta tags are built in
  `main.py`'s SPA fallback; `docs/BLOG.md`). **Reference keys are a closed family of 160**
  (`platforms.parse_reference` is the one parser; `refleague.py`; never parse a key elsewhere — `is_reference` /
  `label`), the bar's scoring picker (`components/scoring/`), a value without a league (rv1.0), the free trade
  calculator (`freetrade.py`); **"No league" is never shown**. **The matchup board** (`matchup_board.py`:
  `matchup_context` is scoring-free and never raises — the home and DFS read it; the corner is NOT in the
  projection, the defense IS: a test pins the words to the feature list). **DFS** opens with no file (context chips
  with "in the projection" / "not", `dfs.SIGNAL_INPUTS`), **published slates** are files in `dfs/slates/` (none
  ships; nothing fetches a salary), stacks and exposure. **My Week**: an open spot is its own roster alert
  (`myweek.open_spots`; pairing only through legal replacements), the words are "Roster alert" and "News feed";
  **every keyed `{#each}` carries an index-suffixed key and every screen sits in a `<svelte:boundary>`** (keep both
  when adding a list or a screen: a duplicate key blanked Team on the live site). **League outlook**
  (`outlook.py`: chunked simulation, one at a time, canonical league key before any cache). `render.yaml` is
  **`plan: standard`** (2 GB). `api/Dockerfile` copies `blog/` and `dfs/slates/` (a new top-level folder the server
  reads needs a `COPY` **and** a `.dockerignore` line). Known and left: the horizon view reads the database's
  `now()` (the suites' five Monday-night failures; do not "fix" one read path alone — the API and the console must
  share one clock).
* **Yahoo is "coming soon" again (2026-10-05 evening; STATUS § "PO — Yahoo refuses the app")**: Yahoo has not approved
  the app's Fantasy access, so the sign-in works and every data call is refused (401 / 403
  `additional_authorization_required`); a friend was told "expired, connect again" four times, then "league is private
  or does not exist" for a public league. `render.yaml` carries **`LEAGUE_LAB_YAHOO_ACCESS: pending`** (remove it once
  `/api/yahoo/status?probe=1` answers ok — HOSTING § Yahoo, "The probe"); `yahoo_client` raises `YahooAccessPending`
  for that refusal (and holds "coming soon" for an hour by itself if Yahoo ever takes the access away), logs every
  non-200 Yahoo answer (`yahoo refused: HTTP … problem=… resource=…`, never a token) and no longer calls a refusal on a
  resource that names no league "that league is private". **Yahoo's actual answer has not been seen yet** (the old
  code threw it away): the first probe after the deploy shows it. Andrew was given the Client ID and the form's text
  for `sports.yahoo.com/developer/access/` at 17:20 ET (he had never been asked to send it); Yahoo's attribution line
  is on the Yahoo league screens now. **Live since 21:14 ET (`8446cb7`)**, MFL's moves and the pending screen verified
  (STATUS, both PO sections); `image` #19 (`93deea5`) had failed at GitHub (no runner), so nothing deployed between.

* **Wave I-K (2026-10-05, Monday 08:40–12:30 ET; four Opus devs; STATUS § "Wave I-K" PO section first)**: **ESPN**
  leagues on demand (`espn:<id>`, public read-only, unofficial; private via the manager's cookies behind
  `LEAGUE_LAB_ESPN_PRIVATE=off`; kill switch `LEAGUE_LAB_ESPN_LEAGUES=off`), **Yahoo** leagues through the official
  OAuth API (`yahoo:<game>.l.<id>`; needs `LEAGUE_LAB_YAHOO_CLIENT_ID` / `_SECRET` / `_REDIRECT_URI` on Render after
  Andrew registers the app — HOSTING § Yahoo; until then "coming soon"), the four-provider seam (`platforms.provider_of`,
  `Router(sleeper, mfl, espn, yahoo)`, `capabilities()` `unverified` for both until a live league is checked), the
  setup flow's four platforms, **accounts phase 1** (`scripts/hosted_accounts.sql` applied by the nightly's sync; sign-in
  by an emailed link via Resend — `LEAGUE_LAB_RESEND_API_KEY` turns it on; HOSTING § Accounts has the DNS records).
  **Nothing ESPN / Yahoo / accounts is verified live yet** — the PO's checklist is in the STATUS PO section; after it
  passes, flip `capabilities` to `supported`, the words, PROVIDERS, and the pins in `test_ik3` / `test_ii5`. Memory:
  ESPN answers are trimmed before caching; Yahoo caches are per manager; both clients go through `league_lab.memo`'s
  rules (`docs/DEPLOY.md` § Memory) — re-run `scripts/measure_memory.py` after the first live leagues.

* **Wave I-J (2026-10-04/05, Sunday night 22:30–01:50 ET; two Opus devs; STATUS § "Wave I-J" PO section first)**: the memory
  diet after Sunday's out-of-memory restart (Starter, 512 MB; four leagues → 400 MB before) — strings interned at the
  fetch, one Board per week shared, one byte budget over every per-league cache (`src/league_lab/memo.py`,
  `LEAGUE_LAB_CACHE_MB` default 64, LRU), `malloc_trim`, `MALLOC_ARENA_MAX=2` in the image, `/api/status` `memory`,
  `scripts/measure_memory.py` (**run it before and after any change that touches caches or frames**: four leagues
  404 → 272 MB, the server alone ~240; per on-demand league +97 → +29; a plateau over five leagues cycled twice).
  Also II-6's presentation leftovers. **Open**: Render's auto-deploy trigger — `checksPass` has produced no deploy
  since the domain's Blueprint sync; the fix is `autoDeployTrigger: commit` (Andrew's one word in `render.yaml`, or
  Render → Settings → Auto-Deploy → "On Commit"); until then deploy by hand after every push. Sleeper's player
  directory is outside the budget (`outside_mb.sleeper`) — the next lever if a Sunday still climbs.

* **Wave I-I (2026-10-04/05, Sunday evening; seven Opus devs + an integration engineer; STATUS § "Wave I-I" PO
  section first)**: the fifth review delivered in its order — the calculation audit (Team's strength by slot on one
  metric and population, legal replacement chains, full names, one frame for the trade story), credible trades (the
  covered frame, both teams' alternatives, the K / DEF guardrail, "No compelling trade found", the trade card; the Folk
  package Implausible), the drawer everywhere, the Stats Explorer + `docs/DATA_INVENTORY.md`, the copy standard
  (`scripts/copy_standard.py --check` must stay clean), Season's three views, the news feed, one setup flow +
  `platforms.capabilities()` + `docs/PROVIDERS.md` (the ESPN verdict) + `docs/ACCOUNTS.md` (design only). **The
  pinned clock is in**: `league_lab.clock.now()`, `LEAGUE_LAB_NOW`; both suites pin `2026-10-03T16:00:00Z` in their
  conftests (`PINNED_NOW`; `real_clock` fixture for a test that needs the wall clock) — the Sunday-afternoon red is
  over; a new wall-clock read on the request path goes through `clock.now()`. **Google Analytics 4** is wired
  (`web/src/lib/analytics.ts`, `G-HJWGHZ79BG` in `brand.ts`, `LEAGUE_LAB_GA=off` to strip it; no PII — ids only);
  Andrew's three GA settings are in the STATUS PO section.

  **Render has not auto-deployed a push since the domain's Blueprint sync** (`c47c5ea` and `786c2f5`: CI green, no
  deploy event at all; `786c2f5` deployed by the PO by hand 2026-10-04 20:31 ET) — after every push, check Render's
  Events for a "Deploy started" and otherwise **Manual Deploy → Deploy latest commit** (DEPLOY § troubleshooting).
  **The server ran out of memory once** (2026-10-04 15:25 ET, Starter's 512 MB, recovered on its own): Andrew's call
  between Standard ($25) and the memory diet (DEPLOY § Memory).

  **Next**: after the push, deploy (by hand if Render does not) and verify live (`/api/health` `version`, Team's
  bars, the Finder's verdict, the drawer, GA's realtime view once Andrew opens the site); the presentation list in STATUS (Waivers' card names beside the drawer,
  the Finder's doubled headline, the drawer's Back and the URL, `app.spec.ts`); accounts (ACCOUNTS.md) when Andrew
  says so; the two planned NGS columns as marts; the Finder's cold cost if Render's first answer matters; Wave J
  (Stripe, ESPN beyond public read) parked until the prototype is prod-ready (Andrew, 2026-10-04; no licence request
  made; ESPN's terms bear on the news line and injury overlay — a decision before anything is charged for).

Do one task per handoff. Update `docs/STATUS.md` and `CHANGELOG.md` in the same change, add the
dbt/unit tests named in the acceptance column, and cite the task ID in the commit. A release a
league-mate would notice also gets a plain-words entry in `app/whats_new.md` (Home's "What's new"), and
page copy follows `docs/WORDS.md`.

## How to work here

```bash
make sync                                   # uv, from uv.lock
make pytest && make lint                    # no database needed
make build                                  # dbt seed + run + test (migrate first)
make project                                # projection v2 for this season, then its marts
make backtest-v2                            # only when the model or its features change (~12 min)
make app                                    # http://127.0.0.1:8501
make sync-hosted                            # refuses off Actions (the one writer) unless LEAGUE_LAB_MAC_WRITES_HOSTED=1 — HOSTING.md § launchd
```

Headless page check that catches most regressions before a browser does:

```python
# every page on both leagues; exceptions=0 everywhere or you are not done
import sys, pathlib; sys.path.insert(0, "app")
from streamlit.testing.v1 import AppTest
for league, team in (("1321941740235550720", "1"), ("1389709692405551104", "2")):
    for page in ["Home.py", *sorted(str(p.relative_to("app")) for p in pathlib.Path("app/pages").glob("*.py"))]:
        at = AppTest.from_file(f"app/{page}", default_timeout=180)
        at.query_params["league"], at.query_params["team"] = league, team
        at.run(); assert not at.exception, (page, league, [e.value for e in at.exception])
```

## Things that will bite you (each cost real time once)

* **Two leagues share seasons.** Never key anything on `season` alone; `dim_league_season` has
  `league_id` (one per league-season), `chain_id` (the newest season's id, for "this league's
  seasons") and `is_reference_league`. Pages get the league from `perspective()` in the sidebar
  and seasons from `season_picker(league_id)`; positions from `league_slots(league_id)` — the
  dynasty league has no K/DEF, hard-coded `["QB","RB","WR","TE","K"]` breaks it.
* **Streamlit drops `?league=&team=` on page navigation.** `perspective()` keeps the choice in
  `st.session_state` (URL > session > reference league). Any new page must call it.
* **`require_relations("x")` must name only relations the page reads as `analytics.x`.** The
  hosted sync derives what to publish from those references; `tests/test_app_guards.py` enforces it.
* **Missing cells**: `show()` passes `placeholder=""`; do not print NaN/None yourself.
* **Two scoring scales.** A league page reads points from `mart_league_player_season` /
  `mart_player_availability` / `fct_player_game_league` (the league's own scoring) — never
  `points_current_scoring`. The NFL-wide marts (`fct_player_game`, `mart_player_season`,
  `mart_player_recent_form`, `mart_player_expected_*`) stay reference-scored because the projection
  features read them; do not re-key them. `assert_reference_league_matches_nfl_marts` fails if the
  two sets of arithmetic drift apart. Do not name `analytics.fct_player_game_league` in page code
  unless a page reads it: the hosted sync publishes every relation the code names (≈52 MB more; `mart_league_player_season` is ≈8 MB).
* **Seeds are generated.** `scoring_stat_map.csv` comes from `league_lab.scoring.write_seed()`;
  `tests/test_scoring.py` fails if they diverge. Seeds always full-refresh (`+full_refresh: true`).
  Pricing anywhere in SQL goes through the `league_points(scoring_jsonb, alias, include_bonuses)`
  macro, with `zero_stat_columns(have)` to fill columns a relation lacks.
* **Projection v2 rules** (`src/league_lab/projections.py`): features must be available
  *in-season* (the routes proxy is not — the participation file arrives after the postseason);
  a quantile model on raw points collapses at P10 because a fifth of played weeks score 0 — the
  interval is a quantile of the *out-of-fold* miss around the priced line, conformally widened;
  hyperparameters are constants and a change is a new `MODEL_VERSION`; anything new must beat the
  baseline on `make backtest-v2` before the page prefers it.
* **Rules that never bend** (AGENTS.md): join players by `player_id_map`, never by name;
  denominators from `fct_team_game`, never summed players; unknown is NULL, never 0; raw payloads
  are kept; nothing keyed to Andrew's username; Andrew writes the newsletter — data packs only.
* **Hosted copy budget**: Neon free tier is 0.5 GB and the sync cannot hold two copies; today
  ≈ 300 MB. A new mart the pages read must be small or slimmed.
* **On the Mac**: Postgres 17 via Homebrew; `.env` holds the Neon owner URL (never commit it);
  `make sync-hosted` from the repo root; the launchd job logs to `logs/`.

## What Andrew wants from a handoff (AGENTS.md § handoff format)

Task ID, plan sections touched, exact files changed, commands run, validation evidence (test
output, row counts, reconciliation numbers, the headless page check, a browser walk on both
leagues), data partitions touched, unresolved limitations, next task. Honest, no varnish: if a
number is worse, say so and show it.

* **The trigger, 12 October (STATUS § "The trigger, 12 October")**: the morning run did not start on Sunday or Monday
  — the Worker's new token could read Actions but not write, and its page said `token: set`. **Read `can start a run`
  and `due today` on the trigger's page, never `token: set`.** Lessons the PO paid for: (1) a check that proves
  something exists is not a check that it works; (2) when Andrew reports a fault, make the state readable **now** —
  do not answer with "the next slot will tell us"; (3) read `/api/health` twice before saying a push has not happened
  (a deploy takes five minutes). Neon is on the **Launch** plan since 12 October (usage-based; a $10 spending alert;
  the Free plan's 5 GB of transfer would have suspended the database mid-month).
* **Wave J-B (2026-10-14, Wednesday; STATUS § "Wave J-B (Iteration 38)")**: the roadmap's "fixing or borrowing
  where we lose", after the first clean week put Sleeper ahead at every position. **Where the gap is** (gp1.0, the rule
  before the numbers): the fringe — receivers and backs we rank 37th or lower hold 69% of it, where we project too
  high and Sleeper too low — and a player's first game back (35%); **our top 12 at every position is level with
  Sleeper**. **Projections v3.8** (fx1.0): the line knows he missed his team's last game — a 4% / 7% gain, shipped
  because it met the rule in every season; a candidate that beat it on error by shrinking the fringe's lines a point
  low **does not ship** — our numbers are added up (lineups, odds, trades), so the mean matters; **the next rule bounds
  the bias**. **The clean record is on the screen**: a close call says when Sleeper leans the other way and how that
  has gone on graded disagreements (sl1.1: before each player's own kickoff, so Saturday's lineup still sees it after
  Thursday's game); About shows the record week by week, both numbers frozen before kickoff, the earlier seasons
  labelled "served after the games". **A request waiting on the database holds no CPU slot** (busy answers 31 → 0 on a
  slowed database), the after-publish check picks a live trade (the Folk players left the league), and the heavy
  screens are warmed after a publication. **The card says what his targets usually bring** with depth of target
  already allowed for. What a successor must know: (1) Sleeper's past lines exist only on the hosted copy — the
  sandbox gets them by Andrew's one paste (`\copy` three tables to `.git-bundles/`, loaded by column name); (2) a
  study's rule is committed before its numbers, and when the PO overrides the rule's pick it is written as an override
  in METRICS; (3) borrowing (the blend) is Andrew's decision and has not been given.
* **Wave J-A (2026-10-12, Monday overnight; STATUS § "Wave J-A (Iteration 37)")**: Andrew asked for **weeks you
  choose** — "kind of a slider … weeks one to two versus weeks three to four" — on Stats, Compare and Matchups. One
  component (`web/src/components/stretch/WeekSlider.svelte`, `lib/stretch.ts`; URL keys `window`, `weeks`, `vs`):
  two handles over the played weeks, a second stretch to compare with, the change under each value and sortable, and
  on Stats a "By week" view. **A rate over a stretch is that stretch's summed parts, never an average of weekly
  rates** (tested on a constructed player), and **no number a decision reads follows the slider** (the card's, My
  Week's and the trade's matchup words keep the season's rank). The Stats screen's controls are one row at every
  width — positions, the weeks as one line, the situation, one Filters button that names what is in force: **a new
  control never pushes the table off the first screen** (the slider did, on the desktop, until JA-5). **The pool is
  ten connections with one 8-second wait for every caller** (it was four: four heavy requests each held one and
  everything else queued — Saturday's hang and Sunday's vanished post); `/api/status` shows `pool` and `slots`, and the
  post-publish check prints them (`info load`). **Open**: the CPU-slot limiter holds a slot across statements, so a
  slow database answers "busy" with the CPU idle — measured in the sandbox, not yet seen live; read `slots` before
  changing it.
* **Wave I-Z (2026-10-11, Sunday evening; STATUS § "Wave I-Z (Iteration 36)")**: **roadmap item 2 is built: us
  against Sleeper's projections on about sixty weeks, not one.** Sleeper's endpoint still serves every week back to
  2023 (its rows are touched once, minutes after each week closes: they cannot be proved pre-kickoff — say so wherever
  history is used; the clean record from our own snapshots starts at week 5 of 2026 and the two are never one number).
  The nightly pulls them once (`ingest sleeper-history` → `ops.sleeper_history`), builds the live model's walk-forward
  rows once per `MODEL_VERSION` (`ops.h2h_ours`, 8.5 minutes; `ops.calibration_oof` is NOT the live model's — it is
  the component projection, labelled with the version of the day it was built) and grades by position and on close
  start / sit calls (`league-lab h2h`, `ops.sleeper_h2h`, hh1.0). **Read the table in the run's summary the morning
  after the push and tell Andrew where we are ahead, level and behind.** The blend (bl1.0) is measured there and
  **never shipped without his word** (a third party's number, an undocumented endpoint). Only the nightly can make
  these numbers: neither the sandbox nor the device shell reaches Sleeper. Also in this wave, the review's Pass 2: the
  trade calculator answers five questions in order with a two-team lineup panel and keep / claim / trade on one basis
  (`TradeFive.svelte`; nothing re-priced), the card's roster line and three reasons, news attached to the decision it
  affects (no number moves on a headline). **An interrupted launch marks the agent stopped for good: a rejected spawn
  is the user wanting to say something, not a veto of the work — read what he says, and if it does not say stop, ask
  in one line whether to go on rather than assuming either way** (the PO first assumed "go", then "stop"; both wrong).
* **Wave I-Y (2026-10-11, Sunday midday; STATUS § "Wave I-Y (Iteration 35)")**: a blog post understands **the embed
  code X and YouTube hand a writer**, not only a bare link (Andrew pasted X's blockquote + script into a published post
  and it printed as text). `md.ts` reads the code by strict patterns and never passes pasted HTML through; an X post
  is our own block (its words, author, date) from the first paint; as it nears the screen X's own frame
  (`https://platform.twitter.com/embed/Tweet.html?id=…`, sandboxed — the only new origin in the CSP's `frame-src`; no
  script of X's ever runs on our page) is made over the card with opacity 0 and **takes the card's place when X
  reports its size**; no answer in 10 s and the card stays. **There is no tap: Andrew rejected one within the hour
  ("you have to click to show it and it loads a bit weird") — an embed shows itself; a video still waits for Play, over
  its own still.** A frame that must be measured is hidden with opacity, never `visibility: hidden` or height 0 (a
  browser stops rendering those and X never reports a size); `color-scheme: light` on the frame stops the white
  backdrop on a dark page; X sends no size to a hidden tab, so a check in a hidden browser pane proves nothing —
  a screenshot forces the paint. **Round 3, the same afternoon: his published post answered "No post at that address" for
  two minutes and the PO told him he had unpublished it — he had not.** One failed read of the blog's tables (no pooled
  connection in 5 s) was cached as "no posts" for a minute. Now a failed read serves the last good answer and a post
  that cannot be read answers 503 "try again", never 404. **Two rules from it: (1) never explain a fault you have not
  diagnosed with something the user did — say what you see and that you do not know why yet; (2) a catch-all that
  turns "could not read" into "there is nothing" is a defect wherever it is: unknown is not zero applies to rows as
  much as to numbers.** Also: the Actions page lists `image` runs (a push building the site) beside `nightly` runs (the
  data), and a scheduled nightly of a few seconds is a skip — when he says "it ran", read which.
* **Wave I-X (2026-10-11, Sunday overnight; STATUS § "Wave I-X (Iteration 34)")**: **Andrew opened the next push
  himself** — his stat asks (splits by game situation, a game left early, bio on the card, a projected target share)
  and an outside review (`docs/reviews/2026-10-10-competitive-review-and-design-plan.md`) "to incorporate for our next
  big push". The three-item roadmap of Wave I-W still governs model work; **the review's two passes are the screens'
  roadmap: Pass 1 is this wave, Pass 2 (keep / claim / trade side by side, the lineup-diff panel, the comparison tray)
  is next, after he has used Pass 1.** What a successor must know: (1) **a game left early** is marked per game
  (`fct_player_game.left_early`, lf1.0) and the screens say "Left early" **only with the injury note**
  (`left_early_kind` = hurt); the on-field share for the season under way is an **estimate from snaps** (participation
  comes after the postseason) and is never shown under 10 snaps. (2) **The projection does not use it, on evidence**:
  six candidates, five seasons, every one worse on the games after a shortened game (lf2.0) — do not "fix" this again
  without a new idea; the candidates sit behind the dbt var `lf_candidate`, unset. (3) **`project` is reproducible
  now** (the season snap share is summed exactly; two runs, 0 rows differ): a run-to-run difference is a defect again,
  not noise — `/home/claude/waveIX/verify.sh` hashes the projection tables across two runs. (4) **My Week's table is
  "Recommended lineup"** (the calls applied, a total, every slot that differs from the provider's lineup marked); the
  summary is one number with its label; an unclear starter sits on the call. (5) **Trust words**: each position's
  verdict by name (`provenance._checked_words`, a test over every position set); a kicker or defense is judged on
  this week only and never leads Waivers; a defense's rank is "Nth-most", 1 = gives up the most, everywhere.
  (6) The menu is My Week · Waivers · Trades · Research; DFS is under ⋯. **How the wave ran is the pattern to keep**:
  packages one after another in one worktree on one database, each from the last one's branch — six packages, no
  merge conflict, five hours. A developer's full e2e run rewrites other packages' screenshots under
  `docs/handbacks`: `git checkout -- docs/handbacks` after it.
* **Wave I-W (2026-10-10, Saturday; STATUS § "Wave I-W (Iteration 33)") — READ THIS ONE FIRST: the owner reset the
  roadmap.** Andrew: "you really need to get this an effective and useful product. I don't care about a lot of these
  non needle moving shit." and "Having to hand set (and tell people it was set by hand) is not acceptable." The
  site's own record backs him: our lineup against the ones managers started is +0.7 points per team per week; we have
  never scored ourselves against Sleeper's free projections. **The roadmap is three things: starters from the data
  (done here), a head-to-head against Sleeper's projections and fixing or borrowing where we lose, a refresh after
  each window's inactives. Before proposing anything else, say what it adds for a manager setting a lineup; if the
  answer is "consistency", "wording" or "a record of our own work", it waits.** Cut by him: defensive absences, the
  backup play probability, the blog, publishing checks. **Starters**: an unplayed game's quarterback is the rule's
  pick in `int_pn_team_game` (S7: the listing unless ruled out, or the depth chart and the last game's snaps agree on
  another, or neither names him; dbt var `starter_from_data` = `s7` | `s4` | `false` is the way back); the hand list
  is empty and stays empty; no screen says "set by hand". S7 is **the PO's product decision, not a study result**
  (it missed the PO's own bar; METRICS says so): `ops.starter_record` grades S7 and S4 every week — read both after
  four graded weeks and keep the better. **Game-day refreshes** come from the Cloudflare Worker (`GAME_SLOTS_ET`,
  crons :37 and :52), never from GitHub's schedule (hours late); only Andrew deploys the Worker (`npx wrangler
  deploy` in `ops/nightly-trigger`). **An agent the user stopped is not resumed**, and a spawn he rejects is a
  message: stop and read what he says next before starting anything else.
* **After Wave I-W's first live run (2026-10-10 evening; STATUS § "Wave I-W", the addendum)**: the post-publish
  check's trade line was a 500 after 30.15 s, once, and the site was healthy minutes later. The only 30 s wait in the
  API was the connection pool's; the cause of four busy connections is **not known** (the server's log is Render's;
  ask Andrew for the lines, do not guess in his hearing). Now: the publish runs `ANALYZE` in its transaction, the
  pool waits 12 s and then answers 503 "busy", a 500 carries its `kind`, and the check prints it — **read the
  post-publish block of every run: a `[kind]` there is the diagnosis.** The Worker's game-day slots stay undeployed
  until two publications in a row pass with this in. `pooler_check.sh` does not restore: a change to the publish's
  SQL is drilled on a scratch database (`LEAGUE_LAB_HOSTED_ALLOW_LOCAL=1 LEAGUE_LAB_HOSTED_SKIP_ROLE=1`, both
  `LEAGUE_LAB_HOSTED_PUBLISH=drop` and `auto`). Privacy: the notice is two paragraphs on About, Google Analytics sets
  cookies for every visitor with no prompt, and several things go unsaid — offered to Andrew, not built.
* **Wave I-V (2026-10-09, Friday evening; STATUS § "Wave I-V (Iteration 32)")**: **the live week is on**
  (`LEAGUE_LAB_FREEZE: game` in `nightly.yml`; fr1.1). A week's first kickoff still freezes **the record** — the
  kickoff board, which every grade reads and nothing rewrites — but the screens read tonight's number for every game
  of that week that has not kicked off: `project` writes five overlays (`ops.projection_live`,
  `projection_lines_live`, `projection_ranges_live`, `kd_lines_live`, `kd_ranges_live`; state, in `STATE_TABLES`)
  and **`league_lab.live_week.sql` is the one place a read becomes live** — the API applies it to every statement in
  `db._run`, `project`'s lineup and waiver solves and the audit call it, a grader never does. No overlay rows = every
  statement unchanged. The way back: delete the env line and run the nightly. **When you add a statement that reads
  `ops.projections` / `projection_lines` / `projection_ranges` / `kd_lines` / `kd_ranges`** write it as the others
  are (`from` / `join` the unquoted table, then an alias) and add its form to `tests/test_iv1_live.py` if it is new; a
  grader must read on its own connection, never through `db._run`. **A "wait for the evidence" decision is
  re-opened the moment the evidence arrives**: the shadow's first table (Baltimore's starter at 4.8) was the
  evidence, on a Friday, with Sunday's games ahead. **After a container restart**: start Postgres and wait for
  recovery (`pg_isready`), look at every worktree's `git status` (a dev's baseline checkout may be staged), and have
  the dev re-run whatever was in flight — a log that stops is not a result.
* **Wave I-U (2026-10-09, Friday; STATUS § "Wave I-U (Iteration 31)")**: **the nightly publishes with `auto`** —
  a swap with no gap when the hosted size + 1.2 × the copy fits 800 MB of Neon Free's 1 GB, and **a swap that stops
  before its commit falls back to the drop path in the same run**; the run's summary says which way it went (read
  it every morning; the cap is `LEAGUE_LAB_HOSTED_CAP_MB` in `nightly.yml`, rollback = delete the two lines). We
  stay on the free plan (Andrew). **`LEAGUE_LAB_FREEZE` stays `week`**: the `freeze-shadow` step shows each night
  who would move if a started week's unplayed games were re-projected (`ops.projection_live` is the overlay; not in
  `STATE_TABLES` yet — a condition for `game`). **The Finder searches on the calculator's basis**
  (`LEAGUE_LAB_FINDER_SEARCH=roster` is the way back). **hg1.0 is the horizon grade that counts a missed week**
  (a healthy quarterback who sat = 0; injured and bye excluded) and **the role record** (`ops.horizon_record`,
  rr1.0) is this season's own evidence: first graded rows about 28 October, readable as evidence after week 18,
  never as a ship decision on one season. **The blog has covers, resized pictures and embeds from a closed list**:
  the only outside frame the CSP allows is `https://www.youtube-nocookie.com`, no outside script is ever loaded,
  and `blog.posts.cover` is added by `hosted_blog.sql` AFTER a deploy (the nightly's sync) — **code that reads a
  new column of a schema the sync alters must work without it** (the API looks once a minute while it is absent).
  **Agents spawned in one message run one after another**: the last package of six got 21 minutes before a shared
  hard stop. Give each package its own clock (a stop "N minutes after you start"), or send the late ones back alone
  as the PO did with IU-6; never count a wave's time as if the devs were side by side. While a dev works beside the
  PO's suites, it gets its own database and ports and kills only its own process ids.
* **Wave I-T (2026-10-09 overnight; STATUS § "Wave I-T (Iteration 30)")**: **the trade screens are one answer** — a
  Finder row is `ir2_decision` for its package and the best waiver move is searched on the same basis
  (`trades.basis_best_move`); a new sentence or number on Trades reads the decision, never its own arithmetic.
  **The injury field is fixed where it is made** (`mart_player_next_matchup`: the report row only when
  `injury_week = next_week`) and **the week's own report is the gate's third source** (`availability_gate.merge`).
  **A frozen week is never rewritten, not even its `availability` record**: read Friday's news at request time; the
  audit's first line is the alarm (what a visitor can see: must be 0) and its note lists frozen stored rows the
  screens gate. **No API connection prepares statements** (`prepare_threshold=None`) and
  `scripts/pooler_check.sh` runs both pooler modes: run it before any merge that touches a connection.
  **A study ships only by a rule committed before its numbers** — IT-5's role forecast was calibrated and failed
  three of five clauses; v3.6 stays, and no variant picked after the numbers may ship (every graded season has been
  seen: the next test is 2026's own weeks). **When a study re-grades a number the site states, the PO re-runs it and
  the site's sentence changes the same night** (About's quarterback clause was v3.5's). **After a merge the PO opens
  the same roster on every screen that names a "best" thing**: Waivers and the Finder named two different best
  claims and neither said why. Do not edit code while a suite is running: three source-reading tests failed on the
  PO's own mid-run edits and passed on the tree.
* **Wave I-S (2026-10-08 evening; STATUS § "Wave I-S (Iteration 29) — dependability, second round")**: **one
  question, `availability_gate.sits(block)`** ("is he left out this week?" = cannot play, or a status that rarely
  plays: Doubtful, 6 of 520 since 2016). No reader tests a status code or string: API code calls
  `availability.statuses()` / `league_gate`, `src/` code `league_status` (it cannot import the API). **Two sources
  can be older than the news**: a week's stored record is frozen at its first kickoff, so a nightly solve also asks
  the week's own injury report through the gate (`availability_gate.report_block`), and the screens ask Sleeper and
  ESPN at request time. **Before a merge that touches a connection, a cache or the publish: `scripts/pooler_check.sh`**
  (a local transaction-mode PgBouncer; it reproduces the afternoon's `/api/ready` 503). A cache that holds published
  numbers is created with `memo.region(..., published=True)` so a new publication drops it within 30 s. **A dev who changes what a stored
  table means runs the nightly's middle on its copy (`/home/claude/waveIS/is_chain.sh`: full dbt build, `project`,
  the projection marts, the guards, the audit), not `project` alone**: the merged tree failed a hard dbt guard
  (`assert_waiver_moves_are_legal`, still reading last week's status) that would have stopped every nightly; a
  guard on stored rows that runs before `project` must never test something that can change overnight. A package
  that would change every saved answer of a screen (the Finder) needs its own evening: IS-3's items 1, 2 and 5 are
  the next build's first package. Resuming the morning's developers on their own packages worked (three of four).
* **Wave I-R (2026-10-08; STATUS § "Wave I-R (Iteration 28) — dependability", the PO section first)**: a player on
  injured reserve was ranked RB21 on the public screen and Andrew found it. **One definition of "cannot play"**
  (`src/league_lab/availability_gate.py`; the API's `availability.statuses`): any new list, value or verdict calls
  it — never `mart_player_availability.injury_status` directly (the readers still on the old field are listed in
  STATUS). **A guard must not read the field it guards**: Wave I-Q's audit checked statuses through the same stored
  field as the lists and passed with Achane ranked. **One trade verdict** (`decisions.ir2_decision`): a new sentence
  or tile on the trade screen reads `decision`, never its own arithmetic. **Every analysis carries `provenance`**
  and the starter rule (`provenance.rule_trade`: starter unclear → no verdict; set by hand → a lean). **The release
  gate** (`scripts/gate.sh`, the `gate` job in `image.yml`) blocks the image since the hotfix of the same afternoon
  (its first run on GitHub was green); the nightly's `availability-gate` step stays soft on purpose (a red guard
  must not cost the publication: the screens gate at request time and the audit's first line is the alarm). **A
  connection to the hosted database never passes startup `options`** (the pooler refuses them: `/api/ready` was 503
  on the live site for an hour) — and anything that only the hosted setup can break is checked on the live site
  right after the deploy, not assumed from the sandbox. Do not
  run `scripts/gate.sh` (it rebuilds `web/dist`) while the e2e suite is running. **The safe publish (`swap`) is
  built and off**: two copies do not fit Neon's free 512 MB; on is Andrew's decision. After a deploy:
  `python3 scripts/post_deploy_check.py https://isuckatfantasy.io` from any machine that reaches the site (the
  sandbox does not; the nightly runs it and prints it in the run's summary).
* **Wave I-Q (2026-10-07/08; STATUS § "Wave I-Q (Iteration 27) — trust", the PO section first)**: **after any gap,
  read the sandbox before answering** (`git branch --sort=-committerdate`, `git worktree list`, the newest
  `/home/claude/wave*/BRIEF.md`): this wave sat finished overnight after a usage limit and the PO started it twice.
  **A week freezes at its first kickoff (Thursday 20:15 ET) and is never rewritten** — anything wrong then is on the
  site until Tuesday; starters must be right by Thursday afternoon. **Who starts**: `dbt/seeds/starter_overrides.csv`
  (hand-kept; unplayed games only; a row expires once its quarterback does not lead a game; an off-roster row is
  ignored and warned) and `analytics.mart_starter_check` — **every Tuesday and Thursday morning**: `select team,
  listed_name, depth_available_name, last_name, listed_report, override_name, projected_name from
  analytics.mart_starter_check where not agree` (on the hosted copy through the audit in the nightly's summary),
  check the disagreements against public reports, add / re-date / delete rows. No automatic source passed the
  identification rule (METRICS § "Who starts"). **The audit**: `league-lab audit-lists` runs in the nightly (soft)
  and its whole report is in the run's summary on GitHub — read it every morning before telling Andrew a number
  is fine; its first rule is coverage (every team in every list: the bye-week bug). **Model v3.6** = v3.5 + hb1.0
  (`calibration.horizon_blend_lines`, `LEAGUE_LAB_QB_HORIZON_BLEND`): a QB's weeks after the market week blend with
  his own per-game line; the market week is untouched and is where the open QB error now is (the audit flags it
  weekly). K / DEF rest-of-season rankings are off the public screen (`LEAGUE_LAB_KD_ROS`). **Deliveries**: the last
  commit of every bundle touches `api/RELEASE` (Render's `buildFilter` skipped a push whose last commit was
  documents); **a PO edit to a dbt model or test gets a full `dbt build` on a real copy before delivery**
  (`/home/claude/waveIQ/iq_chain.sh`: build, project, projection marts, audit).
* **Hotfix v3.5 (2026-10-07 evening; STATUS § "PO — hotfix v3.5")**: a reader caught the rest-of-season QB list
  (Murray and Willis ahead of Allen). **A projection more than one week ahead had never been graded.** Now:
  `scripts/analysis/iq1_horizon.py` (as of week W, project 1–8 weeks ahead, 2021–2025) is the harness for anything
  that touches the weeks after the market week; `calibration.future_inputs` (fi1.0, `LEAGUE_LAB_FUTURE_INPUTS`) gives
  those weeks the team's own season-so-far line and the market week's personnel; the dbt test
  `assert_rest_of_season_follows_the_market_week` (warn) watches the top-24 agreement per position. **Before a
  number goes on a public screen: a grade, or the PO's own face-validity check against what the players have
  scored** (the five-minute query that found this: top 24 by this week's projection against the later weeks' mean;
  QB was 0.15). Known and open: QB accuracy 2–8 weeks ahead is still 7.56 against 6.44 for next week; the listed
  starter is stale for some teams (SEA, CHI) and nothing corrects it yet; `projections._matrix` turns a column that
  is NULL in a whole batch into 0 (harmless for the nightly's season batch — do not predict a later-weeks-only batch).
* **Wave I-P (2026-10-06/07, overnight; five Opus devs, an independent review, fix rounds; STATUS § "Wave I-P" PO
  section first)**: **delivery changed for good** — the PO never runs git on Andrew's Mac (git needs to delete its
  lock files and deleting is off there: Wave I-O's delivery left the repository locked) and never asks for delete
  permission (declined, 2026-10-06: the folder is not fully backed up). Write **one bundle file under ~13 MB** into
  `league-lab/.git-bundles/` and give Andrew one line (`cd ~/PycharmProjects/league-lab && git fetch
  .git-bundles/<name>.bundle +main:refs/bundles/x && git merge --ff-only refs/bundles/x && git push`); read whether
  he pushed from `/api/health` and GitHub Actions. **The nightly on a fresh database**: every table in
  `scripts/nightly.sh` `STATE_TABLES` must be created by `league-lab db migrate` (`src/league_lab/db.py`) —
  `restore_state` counts each right after the migrate and the Actions database is new every night; Wave I-O missed
  it for `ops.context_record` / `ops.context_grade`. Before delivery run init + migrate on a scratch database and
  count every state table (the PO's `fresh_db_check.sh`). **Model**: v3.4 = v3.3 + pt1.0
  (`calibration.pass_td_lines`, switch `LEAGUE_LAB_QB_PASS_TD`); `mart_projection_drift` sets a week against the
  backtest of the model that made it and versions compare by number (`version_key`) — never compare a season's
  weeks with another model's backtest again (the home's "weak spot" was that). **Who starts**: nflverse's schedule
  keeps stale projected starters (SEA 2026: Lock listed, Darnold playing); two correcting rules failed their
  accuracy rules and are off (dbt vars `pn_starter_from_play`, `pn_starter_stale_rule`); `api/league_lab_api/starters.py`
  `unclear(season, week)` flags both quarterbacks and Rankings / "Who should I start?" give them no tier and no
  call — a label, not a correction. **Rankings**: `/rankings` + `/api/rankings` + `/api/rankings/start`
  (`rankings_api.py`, the `rankings` memo region, keyed by scoring **and the tone's source**); a tier runs while its
  first player outscores the next in fewer than 55 in 100 (`decisions.COIN_FLIP`); no tiers on the season view
  until the season ranges are graded. **The grades** (`context_record.summary()` keys `corner`, `worth`, `trend`,
  `role`; METRICS cx1.1): Trends' gap is what happened and the projection already counts it, a role change is
  mostly priced — do not write "buy low", "sell high", "due" or "running hot" anywhere again; a past week's tag in
  `mart_league_player_season` / `mart_player_trend_tags` is look-ahead (rebuild as-of: `context_record.asof_trend`).
  **The player card**: `components/card/**`, `GET /api/player/{gsis}/ratings` (percentiles on the Stats frame's
  cached season aggregate; `read`; no `league` parameter) and `/projections` (`read`), `unitcard.py` (a defense's
  card), one decimal the API's way on the card (`lib/card.ts` `pts1`). **Provider reads**:
  `src/league_lab/provider_trouble.py` — a cache on a request path builds inside `watch()` and keeps nothing built
  during a refused, failed or stale read (`kept()` serves the last good value, else `SleeperBusy` → 503 "busy"); a
  reader must not swallow a refusal into a default on an on-demand path (SECURITY_PUBLIC § 15 lists every site).
  **Shells**: `player_share.py` (the player page's card from the board the process already holds; never a query),
  any page with `?league=` is `noindex`.
* **Wave I-O (2026-10-06, Tuesday 18:25 – 21:30 ET; four Opus devs, an independent security review, a fix round;
  STATUS § "Wave I-O" PO section first)**: **the context record** — `ops.context_record` / `ops.context_grade`,
  written by `league-lab context-record` in the nightly (frozen before the week's first kickoff, graded after),
  read by `api/league_lab_api/context_record.py` `summary()`; **a past week's corner rank in `mart_cb_matchups` is
  look-ahead** (the season to date): grade only through `context_record.cb_rank_asof`. **The corner call has no
  measurable effect** (2,190 receiver-games): `matchup_board.combine_tone` returns the defense's tone, `cb["tone"]`
  is always None, the corner is information in neutral styling — do not colour, sort "best matchup" or build a list
  on it again without an out-of-sample grade in the record; "Worth a look" is off the DFS screen (`dfs.worth`
  stays for the record). **League**: `outlook_store.py` + `scripts/hosted_outlook.sql` (`outlook.snapshots`: one
  ceiling for every non-house league, a size guard, replaced until kickoff), movement only from a stored row, the
  Share link `/league?league=<key>` with a guest view (Sleeper / MFL only; an ESPN or Yahoo league is never shared,
  stored or carded), the shell's League card from cache or the store only, `?part=power` first, title odds; **a
  refused provider read inside a build is raised, never cached**. **The blog editor**: `blog_store.py` +
  `scripts/hosted_blog.sql`, editors = account ids in `LEAGUE_LAB_EDITORS` (Render's dashboard, `sync: false`;
  unset → the editor's routes are 404), every write same-site + `write` bucket + the per-post floor; rendering stays
  escape-first through `lib/md.ts` `mdDoc`; `docs/BLOG.md`. **Per-client provider share**:
  `src/league_lab/provider_share.py` (a context variable set by the limiter's middleware — **a new thread pool on a
  request path must carry the context** (`ctx.copy().run`): `test_io4` lists every pool and fails on a new one).
  **Shared**: `src/league_lab/role_trend.py` (DFS's chips and Stats' "Role change" group). **Hosted SQL**: a new
  schema the API writes gets its own idempotent `scripts/hosted_<name>.sql` and a block in `sync_to_hosted.sh`; the
  API must answer without it (the deploy lands before the nightly).
