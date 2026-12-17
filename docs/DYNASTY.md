# Dynasty, recaps and draft intelligence — the off-season direction (Iteration 39, 2026-12-15)

Andrew's ask (2026-12-15): "really optimize the site for dynasty and not only just redraft", dynasty rankings pulled
from somewhere, superflex recommendations, upcoming rookie evaluations, a season-recap page and a draft-trends page
(two mock screenshots), and the draft-trends mock as the design direction for the whole site.

This note says what the codebase already does for dynasty leagues, what it cannot do yet and why, which decisions
are Andrew's before anything is built, and the specification of the two mock pages against the data we have.
The task list and acceptance live in `docs/PROJECT_PLAN.md` § "Iteration 39". **Built in this iteration: DY-1,
the draft-intelligence screen.** Everything else here is a plan, not a promise.

## 1. What already exists for a dynasty league

* **Every number is priced in the league's own scoring** (S-01a, 2026-09-27): a dynasty league with full PPR, a 6-pt
  pass TD and yardage bonuses sees its own points on every screen. `anyleague.scoring_label` names it
  ("12-team superflex dynasty · full PPR · 6-pt pass TD").
* **Superflex is solved, not assumed** (B1): `lineup.solve` treats `SUPER_FLEX` as a slot any of QB/RB/WR/TE can fill
  and never as "a second QB slot". A QB3 does not raise a superflex roster's starting strength. Trades, waivers, My
  Week and rest-of-season value all go through that solver, so the QB premium in a superflex league is already in
  every verdict for *this season*.
* **The house dynasty league** (Forever Unclean Dynasty, 12 teams, superflex, chain 2021–2026) is one of the two
  leagues the nightly builds: its standings, matchups, transactions and draft marts exist
  (`mart_league_standings`, `fct_league_matchup`, `mart_league_transactions`, `mart_league_draft`).
* **The season horizon is this season.** Rest-of-season projections (E1) stop at week 18. Nothing in the app values a
  player beyond the current season, values a draft pick, or knows a player's age.

## 2. What is missing, and what each piece needs

| Piece | What it needs | Where it would come from |
|---|---|---|
| Multi-year player value (dynasty rankings) | a value per player that reflects age, contract-free longevity and the market, not this season's points | a third-party value feed (§ 3), or our own model from age + production — not built, and explicitly out of the October review's scope ("do not expand into … a complete dynasty valuation engine") |
| Pick values (2027 1st, 2028 2nd …) | a market value per future pick, by draft slot once the order is known | the same feed; Sleeper's `traded_picks` endpoint gives who owns which pick, not what it is worth |
| Age and experience | per-player birth date and years in the league | Sleeper's player directory carries `age`, `birth_date` and `years_exp` on the live feed (our fixture copy is trimmed to the fields the app reads today; verify on the live directory before relying on it); nflverse rosters carry them too |
| Superflex dynasty rankings | the value feed in a superflex flavour (QBs move a full tier) | FantasyCalc and KeepTradeCut both publish 1QB and superflex sets |
| Rookie evaluations | a ranked rookie class with a short word on each | a third-party pre-draft board until the NFL draft (late April 2027), then the same feed's post-draft rookie values; we hold no scouting data and should not pretend to |

## 3. The dynasty value source — Andrew's decision, with the terms

This is the one decision nothing else can start without. The honest options (read in December 2026; the terms of
each must be re-read and quoted here before use, as `docs/SLEEPER_TERMS.md` does for Sleeper):

| Source | What it offers | Access | Terms question |
|---|---|---|---|
| **FantasyCalc** | crowd-sourced trade values from real Sleeper/MFL trades, 1QB and superflex, dynasty and redraft, pick values included, updated continuously | a public JSON API, no key | the site states no formal licence for commercial use; a note to the author before a paid product reads it |
| **DynastyProcess** | open data (values, picks, the id crosswalk we already use) on GitHub, rebuilt weekly | CSV files, no key; the repository's LICENSE is **GPL-3.0** (read 2026-12-15 — not MIT as SOURCES.md had said) | `docs/DYNASTY_TERMS.md`; the values are derived from FantasyPros ECR, whose own terms apply. **Chosen by Andrew 2026-12-15; built as DY-3** |
| **KeepTradeCut** | the market's most-quoted dynasty values, 1QB and superflex, picks | **no API**; the values sit in the page | scraping is against their terms; a partnership request is the only clean route |
| **Sleeper** | nothing: Sleeper publishes no dynasty values | — | — |
| **Our own model** | age curves × our projections | ours | none, but it is the "complete dynasty valuation engine" the review excluded, and it would not be the market's number managers quote in trade chats |

Recommendation: **DynastyProcess for the first build** (picks included, superflex flavour, the id crosswalk we already
read), FantasyCalc as the second feed once Andrew has written to them. KeepTradeCut only with a written yes.

**Built (DY-3, 2026-12-15).** DynastyProcess's `values.csv` keys every player by FantasyPros's id, and its
`db_playerids.csv` (the id table the app has read since Wave I-0) carries that same id next to the Sleeper, gsis, MFL,
ESPN and Yahoo ids — so identity goes id to id (606 of 609 rows on 2026-12-11; the three without an id are kept
aside and shown nowhere), never through a name, and no `player_id_map` change was needed. The file is read like the
id table (`src/league_lab/dynasty_values.py`: downloaded once a day, a failed download keeps the last copy, fixture
mode for tests), not loaded into Postgres: the values are league-independent and change weekly, and the app's
any-league path is request-time. A history (for "steals and busts over time") would be a raw archive written by the
nightly; not built. Every answer names the source, its derivation and the scrape date.

## 4. Rookie evaluations — built as a labelled board (DY-5, 2026-12-15)

The 2027 rookie class does not exist as a draftable set until the NFL draft (late April 2027). Andrew asked for
rookie rankings for next year anyway, so `/rookies` under Research shows **FantasyPros's rookie expert consensus as
DynastyProcess publishes it** (`files/db_fpecr_latest.csv`, the `drk` rows of the /nfl/rankings/rookies.php page;
`src/league_lab/rookie_board.py`, `GET /api/rookies`), named as theirs on every line — never our own evaluation.
What the board holds and when (read from the source's six-year history file):

* **Today** (and until FantasyPros flips the page, which happened between the last January scrape and the first
  February scrape in 2023, 2024 and 2026, and before 31 January in 2025): the **2026 class** after the NFL draft,
  146 rookies with their NFL teams.
* **From the flip to the NFL draft**: the **2027 prospects** as a pre-draft board — every row a free agent (the page
  says `FA`), the order moving with the combine and the draft. The screen says "before the NFL draft: the experts'
  pre-draft board, no NFL teams yet" and the class year.
* **After the NFL draft**: the 2027 class with landing spots; from September, our own weekly numbers on the card.

The class rule is a count, not a date table: more than half the rows FA → pre-draft board for the scrape year; else
post-draft, the scrape year's class from May, the year before in January–April. Identity is the FantasyPros id
through the id table (a prospect usually has none yet: shown by name, no card, no owner); in a league the board says
who has each rookie and which are free agents. What it does not do: no evaluation of ours, no landing-spot grade, no
pick-to-player mapping (the Dynasty tab prices the picks; this board says who the market expects at the slot).

### 4.1 The December 2026 corrections and the format-aware screen (2026-12-17)

* **Availability is one labelled predicate** (`rookie_board.availability`): every row carries `free`, `rostered`,
  `identity_unresolved` or `data_unavailable`. Only `free` passes "Available". A rookie with no Sleeper id (not in the
  id table, or in it without a Sleeper id) is `identity_unresolved`: nobody checked a roster for him, so he is never
  counted as a free agent. A league whose rosters hold no players is `data_unavailable` for every row. The counts
  (`counts`, `counts_by_position`) are tallies of the same labels and sum to the class; yours is a subset of rostered.
  Ownership names its league (`ownership_league`) and the screen drops an answer whose league is not the one open.
* **One common list.** The DynastyProcess file has exactly one rookie ranking (the `drk` rows of FantasyPros's
  rookies page); there is no superflex or scoring-specific rookie list. The answer says so (`board.common_source`) and
  puts the league's scoring beside it; the order never changes with the league.
* **The class is explicit.** `class_year` in the request and `?class=` in the URL. The class a read carries is kept
  under its year (`rookie_board.archive`, in the cache directory), so when FantasyPros flips the page the old class is
  still served, marked `archived`. A class neither on the feed nor kept answers `class_not_available`. Next year's
  college prospects are the Prospects screen, never rows of this table.
* **Redraft** opens on the confirmed free agents. A row's details ask the waiver engine (`GET /api/waivers`, the
  same answer the Waivers tab shows) for the lineup before and after, the starter displaced and the drop, and the
  free agent's last-three-game snap and target share; a rookie outside the engine's returned moves or free agents
  says "unavailable" (not zero). The link opens Waivers with him selected (`?add=<sleeper id>`). Nothing on the screen
  tells a redraft manager to move a rookie pick.
* **Dynasty / keeper** opens on your rookies, then the free stashes. From the league's own records: the pick he was
  taken with in the class year's completed draft (`original_selection`; `selections.available` false with the reason
  when Sleeper has none), his roster slot today (starter, bench, taxi, reserve), and his use in the league's scored
  lineups (`usage`). The label contributor / spot starter / development needs at least four scored weeks
  (`MIN_WEEKS_FOR_STAGE`) and is otherwise absent. Today's DynastyProcess value in the league's flavour is shown with
  its date.
* **Not shipped, and why.** Value movement: no dated value snapshot exists, and a past price is never rebuilt from
  today's (`market.movement.available` false, "no earlier snapshot yet"). Hold / Watch / Explore trade labels: no
  evidence to stand on without that history (`action_labels.available` false). Next opponent on a redraft row: not
  built.

## 4b. Our own board for the 2027 class — built as a seed to rank by hand (DY-7, 2026-12-16)

Andrew, on hearing that no feed ranks the 2027 class yet: "Why don't we figure out a way to make one? … can you
scrape one from someplace? And we could start working off of that … a database here that I could connect my
DataGrip to, and I could maybe go in and rank how I want … the only way to make this something that people would
use is to actually have analysis with it." So the 2027 board is **ours**, in three parts:

* **The seed** (`src/league_lab/prospects.py`, `scripts/prospects_seed.py`): every junior, senior and sophomore
  quarterback, back, receiver and tight end on a 2026 college roster with at least 25 half-PPR points in the 2026
  season, in production order — from cfbfastR-data (sportsdataverse, CC BY 4.0): `rosters/parquet/rosters_2026.parquet`
  (ESPN athlete id, school, class year 1–4, position, height, weight, headshot; 29,312 rows) and
  `player_stats/csv/player_stats_2026.csv` (225,622 play-level stat rows: the passer, the receiver, the rusher, the
  scorer). Identity is the ESPN athlete id in both files, never a name. 1,952 rows on 2026-12-16 (1,126 FBS; 355 QB,
  570 RB, 834 WR, 193 TE). What the seed is not: a talent grade. Half-PPR production puts FCS quarterbacks on top; the
  level filter and the ranks are what make it a board.
* **The table** (`scripts/hosted_prospects.sql`, schema `prospects`, never dropped by the sync): `prospects.board`
  keyed by (class_year, athlete_id) — the seed columns the script owns and rewrites every night, and the **hand
  columns** only Andrew writes, in DataGrip as the database owner: `our_rank` (ties allowed, then the seed order),
  `tier`, `notes` (shown on the page, ≤ 2,000 characters), `hidden`, and `fp_id` / `sleeper_id` to link a row to
  the FantasyPros rookie board and to Sleeper once those exist (by hand or by a confirmed suggestion — never a name
  join), and `highlight_url` (added 2026-12-16): a YouTube link to his tape, embedded when his row is opened on the
  page (only YouTube; the API passes the video id, never the link). A trigger stamps `updated_at` when a hand column changes. `prospects.seed_runs` logs each seed. The app role
  reads; nothing on the site writes. `docs/HOSTING.md` § "The prospect board" has the editing instructions.
* **The page** (`/prospects` under Research, `GET /api/prospects`, no league read): our ranks first, the unranked
  below in seed order with a grey number, each with his school, level, class year ("eligible if redshirted" for
  sophomores), height and weight, the season in a few words, the points, our tier and note; position, level and
  filters; the method and the caveats on the screen. Unavailable (no table, no rows) says so. (Superseded in part
  by § 4b.1: the screen is an explorer until grades are published.)

### 4b.1 The December 2026 corrections (2026-12-17)

* **The touchdown warning was half wrong, and is replaced by what was checked.** The play file names ONE scorer per
  play (`touchdown_player_id`). On the 4,872 completed touchdown passes of the 2026 file it names the receiver on
  1,801, the passer on 3,070 and somebody else on 1. Receiving **yards** were never missing. Under the old rule
  (TD rule 1) both receivers and passers were undercounted. **TD rule 2** (`prospects.td_flags`): a completed pass
  whose touchdown is credited to the passer or the receiver counts for both.
* **Validation** (`scripts/prospects_validate.py`, against ESPN's play-by-play in the sportsdataverse-data release,
  joined on game id and ESPN athlete id; 925 games are in both files, of 1,643 in the seed file — FBS 904 of 904,
  FCS 148 of 866, other 0 of 48):

  | 2026, the shared games | ours (rule 2) | ESPN | rule 1 |
  |---|---|---|---|
  | receiving touchdowns | 2,759 | 2,828 | 1,022 |
  | passing touchdowns | 2,770 | 2,829 | 1,754 |
  | rushing touchdowns | 2,888 | 2,934 | |
  | catches | 33,873 | 34,159 | |
  | receiving yards | 406,666 | 403,404 | |
  | receiver player-games with equal TDs | 13,560 of 13,630 | | 12,040 |

  Receiving touchdowns by position: WR 1,847 of 1,887, TE 560 of 574, RB 251 of 257; FCS 156 of 168. **Not
  verified**: games ESPN's file does not carry (most FCS-versus-FCS and every lower-division game); nothing here was
  checked against the CollegeFootballData API (its host is not reachable from the build environment).
* **Identity.** Still the ESPN athlete id in both files. Seven athletes are on two rosters (transfers): the roster
  row whose team matches the team of most of his stat rows wins. 209 athletes have one or two stray rows under
  another team label; sums are per athlete, so they do not move. The most games any athlete has is 15.
* **A seed written under rule 1 says so.** `prospects.seed_runs.source.td_rule` travels with each seed; the API shows
  the undercount warning and "at least N" beside touchdown counts for a rule-1 seed, and the verified caveat for a
  rule-2 seed. The hosted table holds a rule-1 seed until the nightly re-seeds it.
* **The Prospect Explorer.** While no grade is published the screen is an explorer sorted by college points, and says
  so ("ISAF grades coming soon"); the rank-only filter is absent until `grades_published`. Filters: position, level
  (FBS, FCS, other), school, games, per game, a device-local watchlist per class; a declaration filter appears only
  when the hand column `declaration` has data. A row's `seed_rank` / `seed_pos_rank` are places in the whole pool;
  the screen labels a filtered place as such; `points_pos_pctile` / `ppg_pos_pctile` compare within the position.
* **The editorial layer** (`scripts/hosted_prospects.sql`, additive): `tier`, `tier_order`, `reason`, `risk`,
  `reviewed_on`, `review_status` (`unreviewed` / `draft` / `published`), `declaration` — hand columns the seed's
  upsert never names (`prospects_seed.HAND_COLS`, tested on a real Postgres in `tests/test_prospects_seed.py`).
  Only a published row's evaluation leaves the API; `n_evaluated` counts them apart from the production pool, and no
  number of evaluations is required. The SQL has not been run on the hosted database by this change.
* **Prospects for the picks you own**: a marked hook, `capital.available` false with reason `pick_inventory`, until a
  pick inventory exists.

The other caveats stand: the roster file does not say who redshirted and nobody's declaration is in the data; every
division is in; a game without a carry, catch or pass of his is not counted. When FantasyPros opens the 2027 rookie
page the Rookies tab shows the consensus and this board stays ours; the `fp_id` column is the bridge.

## 5. The season recap — the mock against our data

The recap mock is a long infographic. Each section, what data it needs, and whether we have it:

| Mock section | Needs | House league (database) | Any Sleeper league (on demand) |
|---|---|---|---|
| Season recap tiles + standings | wins, points for/against, rank | `mart_league_standings` | `season_matchups` (one call per played week) — the standings code from Wave G (G2) |
| Scoring & matchup chaos (highest/lowest weeks, closest games, luck) | roster × week points | `fct_league_matchup` | the same matchups |
| Waiver-wire arms race (claims, FAAB spent, best pickup) | transactions with FAAB bids and the player's points after the claim | `mart_league_transactions` + `fct_player_game_league` | `transactions` per week + the matchups' `players_points` |
| Franchise history (all-time records per manager) | every season of the chain | the chain is loaded for the house leagues (2021–2026 for the dynasty) | `draft_intel.fetch_chain` already walks `previous_league_id`; standings per season cost ~18 calls each |
| League superlatives | derived from the two rows above | yes | yes |
| Positional war (which roster won at each position) | per-roster points by position per week | `fct_player_game_league` × rosters | the matchups' `players_points` with positions from the directory |
| MVP power rankings | a player's share of his roster's points | same | same |
| Dynasty draft steals / busts | draft pick × points since drafted, against the pick's slot | `mart_league_draft` × `fct_player_game_league` | DY-1's picks × the matchups' `players_points` (rostered weeks only — a player cut after week 3 shows three weeks; say so) |
| The dynasty trade market | trades with both sides valued | the trades exist; **the values need § 3** | same |
| Hall of shame (worst weeks, worst start-sit) | the matchups; the realised vs optimal lineup | `fct_league_matchup`, `mart_league_optimal_lineup` | the matchups; the exact solver on each week's roster |

So the recap is buildable for every Sleeper league from data we already fetch, except the trade-market values. Two
decisions in the plan (DY-2): **on demand or nightly** (on demand costs ~18 matchup calls + ~18 transaction calls per
season per league, cached a day; fine inside Sleeper's 1,000/min), and **the share** — the mock is a long image for
a group chat, which means a server-rendered PNG, not a screen. The first build is the screen; the image is a second
task.

**Built 2026-12-16 (DY-2), on demand** (Andrew: "Recap on demand"). `src/league_lab/recap.py` is pure: it takes the
league, rosters, users, the scored weeks, the season's transactions, the directory, the chain and any prior seasons'
weeks, and returns every section with its own `available` and `basis`. `GET /api/recap?league=&team=` reads it all
from Sleeper when the page is opened (the weeks through `last_scored_leg`, the moves through the current `leg`, the
chain with its drafts, each prior season's weeks when Sleeper still serves them) and keeps it an hour; `/recap`
under Research draws it. What each section is built on, and what it says when the data is not there:

| Section | Built on | Says when it cannot |
|---|---|---|
| Standings, chaos, hall of shame's games | the regular-season matchups (before `playoff_week_start`; a bye has no `matchup_id`); all-play and luck as the League screen | "no scored week" |
| Waivers | `transactions` of type waiver / free_agent with status complete; FAAB from `settings.waiver_bid`. Activity (adds) and return are separate: a pickup's return = his `players_points` in the adding roster's **starting lineup** from the add's week on, with his starts (`pickups`, `best_return`) | the counts always; without `starters`: his points while rostered, labelled, and no performance award; without player points: "what the pickups scored is not known" |
| Starter points by position, MVP (`starter_points`, `mvp`; rc1.0 in docs/METRICS.md) | `players_points` of the `starters` per matchup over the weeks the standings count; the MVP's share = his starter points for that roster ÷ the roster's PF over the same weeks | `basis: rostered` (every rostered player, labelled; no share) when Sleeper carried no starters; `available: false, reason: no_player_points` |
| **Rookie drafts in hindsight** (the feature asked for on 2026-12-16; regraded the same evening — Andrew: "go off dynasty value for best drafters") | the chain's drafts of kind rookie (`draft_intel.draft_kind`; the first season's biggest draft is the startup, a short second draft that season is a rookie draft). Two lenses on every pick: **value** (the main one when the DynastyProcess file is loaded): the player's dynasty value today in the league's flavour, his place among his class's priced picks by it (rc1.2: a player the market does not list is **unpriced** — no rank, no value over the slot, neither a hit nor a miss, out of every denominator; coverage "N of M picks priced" is shown per draft and franchise, and a franchise under 3 priced picks or a third priced is not graded, under two thirds its grade is partial), `value_slots` = place among the priced by pick number − place by value; **points**: `players_points` in the draft's season and every later season with weeks, `points_rank`, `points_slots`. A hit = a top-N place in the main lens, N the first round's size. Graded per **franchise** (the roster, which Sleeper keeps across seasons, named by its team today with every manager who picked for it): picks, average slots by each lens, value drafted and value per pick, hits and hit rate, best and worst pick, and the overall grade with a value feed, **value over the slot**: each pick's value today minus the going rate of its part of the draft (the league's own picks from the top half of round 1 · the rest of round 1 · round 2 · 3 · …, averaged; round 1 split only with 8+ picks), averaged per franchise; a rank and a letter by quintile on it, and the three measures ranked beside it (the page's chips) | without the value file and without points for a draft's season: listed as not graded; no rookie draft: said |
| Trades | trades with status complete, each side read apart: **immediate return** (starts and starter points of the players received, from the trade's week on), **market value** (dynasty / keeper: DynastyProcess today, dated; never in redraft), **picks** as the transaction carries them (season, round, original roster, previous owner, new owner; unspent with the feed's range for the round, or exercised and not yet linked to its selection), and **unresolved** | no overall winner while anything is unresolved; a side of picks alone has no points number (not 0); `replacement_impact` unavailable (the matchups do not say who would have started) |
| Draft returns (redraft / keeper) | this season's draft: production against the same round (sample shown), steals, disappointments, return by manager, later-round regular starters; production apart from what the drafting team started | no draft with picks; an auction; no player points; `adp.available: false` always (no ADP dated to the draft is archived) |
| Bench points left | `lineup.solve` on each week's `players_points` against the starters' total | "Sleeper did not carry who started" |
| Franchise history | each season's roster `settings` (wins, losses, fpts), the all-time table by franchise (the roster across every manager who held it — a Sleeper user who took over a roster does not split its history); the champion only when the next season's league carries `metadata.latest_league_winner_roster_id` | "champions are not known" |

What Sleeper carries varies by league and season: the Test League fixture has player points for its two scored
weeks and no starters; the house dynasty fixture has neither, so its recap says so section by section. The
shareable image is still a second task.

**Corrected 2026-12-17 (the Research audit).** The answer carries `league_type`; a redraft league gets `draft_returns`
and no rookie-draft section (`rookie_drafts.applies: false`), a dynasty league the reverse. `positions` is now
`starter_points`; the MVP share's window and the trades' four readings are in the table above; rookie grades carry
`by_class`, `by_manager`, `current_manager`, `changed_hands` and each class's age; the awards carry their measure,
unit and supporting rows ("Waiver Shark" is "Most Active"; "Positional War" is gone). `team` adds `story`
(`recap.team_story`): the selected team's season from the same sections. The full-season rules are tested on two
synthetic leagues, one per format (`api/tests/fixtures/make_recap_fixtures.py`, `api/tests/test_recap_formats.py`).

**Pick chains in the trades (2026-12-17, rc1.1).** Every pick a trade of the season moved is read through the pick
inventory (§ 6) instead of the recap's own season rule: `picks[]` carries `key` (season-round-original roster),
`label` ("2026 1st (Moon Love's)": two firsts in one deal read apart), `status` (unspent / exercised), `price`
(`pick_inventory.price`), `resolution` (the selection) and `chain`: `steps[]` in order — `origin`, `trade` (with
`this_trade`), `unread` (a change of owner no transaction read explains), then `selection` and one `ownership` step
per roster the player was on, or `unspent` with the holder — plus `contribution` (the selecting team's starts and
lineup points over the regular-season weeks), `periods[]`, `history` (untraded / complete / partial) and
`counted_as`. The route reads the league's and the season's drafts' traded-pick rows, each draft's order by roster,
and — only while some chain is still partial — the transactions of up to three earlier seasons of the chain, newest
first, stopping when every chain is whole (`on_demand.pick_chains`, `trades.picks`). What is not established: a
chain is `partial` when a change of owner is in none of those; a season with several drafts is linked only through
its one rookie draft; a selection is not linked when the draft's order by roster cannot be read. An exercised pick
and the player it became are never both counted: the pick loses its price, the player is in no total of the trade
(`picks_return.in_totals: false`), and a deal with an exercised pick stays open rather than name a winner on totals
that leave him out. **Not seen live:** Sleeper's `traded_picks` endpoints and `slot_to_roster_id`; the transaction
pick rows (season, round, original roster) were seen through the live recap. The chains are tested on the synthetic
dynasty league only.

**The standalone images (2026-12-17).** The "second task" above is built for the sections, client-side. Each of the
six section headings carries **Image**: a preview and a PNG download of that section as the league sees it —
standings; starter points by position; the rookie-draft grades (dynasty / keeper) or the draft returns by manager
(redraft); the trade results; the awards; the franchise history. `web/src/lib/recapImage.ts` draws it on a canvas
from the recap's answer (not a screenshot): the product's mark and name, the league, the season and the weeks it
covers, the section's measure and unit, the prices' source and date where prices appear, then every row. 1080 px
wide, at most 1500 px tall; a longer section is cut on row boundaries into several images ("1 of 2", a trade's
sides and result kept together) and no row is dropped. A number column is as wide as its widest number; a long
team name wraps (three lines), and only what still does not fit is ellipsized. The builders never read `you`,
`story` or the My team filter, so the file is byte-for-byte the same from a manager's view and from the league
view (tested). A section with nothing to draw offers no image and says why. **Download only**: canvas → blob → the
browser's own download; no request leaves the page (tested), and there is no share or post control. Not built: an
image of the selected team's story, of the pick chains, or of the waiver table; a server-rendered image for link
previews; a public page that needs no session (the league view still opens inside the app).

## 6. Draft intelligence — built (DY-1)

The draft-trends mock became `/draft` under Research (Sleeper leagues only; MFL / ESPN / Yahoo say so). The rules
are in `src/league_lab/draft_intel.py` and are counts, not projections:

* **The chain**: the league and every `previous_league_id` behind it, newest first, at most six seasons; each
  season's drafts and picks (`/league/<id>/drafts`, `/draft/<id>/picks`), users and rosters.
* **Early rounds** = the first five rounds (all rounds of a shorter draft); keepers are not picks.
* **A manager** is a Sleeper user (`picked_by`, else the roster's owner), so a manager who changed team names is one
  row and a manager who left is listed as gone.
* **Archetype**, in this order (the first rule that fits): early elite QB (QB by round 3 in more than half of the
  drafts) → early elite TE (by round 4) → RB-oriented / WR-oriented (more than 60% of early picks) → late-round QB
  (never before round 9) → late TE → RB/WR depth (RB + WR ≥ 90%) → flexible.
* **Returning** = drafted in every season shown and owns a roster now. **Repeat picks** = the same player in two or
  more seasons' drafts.
* **Takeaways** are four sentences built from those counts (patterns, the league's build, leverage points, loyalty);
  a league with no pattern says so.

* **Rookie drafts (DY-4, 2026-12-15)**: a dynasty or keeper chain with a rookie draft reads the tendencies from the
  rookie drafts only (`basis: rookie`); the startup draft is listed, not counted — its 20-odd rounds would drown
  three or four rookie rounds. "Early" in a rookie draft is its first half (rounds 1–2 of 4); the archetype has no
  by-round-3 / never-before-round-9 rules (a rookie QB in round 1 of a superflex league is the norm): Rookie QB in R1 ·
  Rookie TE in R1 · RB-oriented · WR-oriented · Backs and receivers only · Flexible. A first-year dynasty (startup
  only) reads as any draft.

What it does not do: no projections, no ADP, no "value" of a pick, no auction prices beyond listing the draft as an
auction. The numbers are checkable against Sleeper's draft board.

### 6.1 The observed action leads; manager and franchise scopes (di2.0, 2026-12-17)

This replaces the archetype chips above ("Early elite QB … Flexible"): a label named a style without saying what
was seen. A profile now leads with the action and its sample, then the league's rate for the same action, then
the picks.

* **The action**, the first that fits (two drafts or more): a QB by round 3 in more than half of the drafts → a TE
  by round 4 → RB or WR with more than 60% of the early picks → no QB before round 9 in any draft → no TE before
  round 9 → RB or WR with 90% or more. Otherwise the position he took most, with its count ("RB with 6 of 15
  picks"), keyed `mix`. One draft: `limited` — the counts are shown under "Limited history", no tendency is claimed.
  In a rookie chain the actions are about early-round rookie picks by position.
* **The league's rate** is the same action over the same unit: manager-drafts for a timing action, early picks for
  a position action.
* **The picks behind it**: the player, the overall pick, the round and draft slot, the year, and the next three
  players taken at the position after him (who was still on the board).
* **Scope**: by manager (the Sleeper user who made the pick, the default) or by franchise (the roster, across its
  managers, each named with his seasons). A predecessor's picks are never attributed to the current manager.
  Tenure is in seasons: Sleeper does not say when a roster changed hands.
* **What is counted**: completed drafts with picks. A draft not held yet, or one whose picks Sleeper did not serve,
  is listed in `missing` and never counted. The first QB and TE are kept per draft (`firsts_by_draft`), so two
  counted drafts in one season do not overwrite each other. "Rounds 1–1" is said as "round 1".

### 6.2 Dynasty: opportunity (fo1.0)

In a rookie chain a first-round pick is something a manager may not have had. The profile says how many firsts he
used, in how many of the drafts in his tenure he held one, the years without one and the drafts with missing data;
then "QB selected with X of Y firsts, in X of Y years with a first", the positions of every first, and the pick
moves the draft's own order verifies (a pick made from another team's slot). Repeat players are not shown in a
rookie chain: a rookie is drafted once.

### 6.3 Between my picks (bp1.0)

`?view=between`. The order comes from `pick_inventory.draft_order`: confirmed when the next draft's object carries
an order (with the traded picks applied, the same manager repeated when he holds several picks); unsettled
otherwise, with nothing listed between picks — in a dynasty league the picks each roster holds by round are still
shown. A scenario is only ever the reader's choice and is labelled: last year's order repeated, or a slot of his
own (nobody else placed); every selection it lists is marked simulated. For each manager between: his need by
position from the league's starting slots against his roster and the picks already made (unknown before a redraft
draft), and his picks at comparable cost — the same round, one earlier or one later — with the drafts they come
from. Competition by position is "n of m managers between took one at this cost", never a percentage.

### 6.4 The manager comparison (mc1.0)

`?view=compare`. Draft return against comparable pick cost (a rookie chain: the recap's value over the slot, from
`recap.rookie_drafts` as it is; a redraft chain: the pick's points in the season he was drafted against the mean
of the same round), the best and worst picks behind it, moves per season (trades, waiver claims, free-agent adds),
trade partners with every deal's date and assets (two or more: recurring), and potential partners — rosters short
or thin where the other has spare, dated, with the counts. Nothing estimates anyone's willingness to trade. A
season whose points or transactions Sleeper does not serve is named unavailable.

Pick ownership, the order and the trades above have only been run on synthetic fixtures in the documented Sleeper
shapes (`api/tests/fixtures/make_dy8_fixtures.py`, `make_dy9_fixtures.py`), never on a live league's payload.

### Draft classification — one rule for every screen (dc1.0, 2026-12-17)

Draft intelligence and the recap used to decide what a draft was by two different rules (the audit of 2026-12-16:
five rookie drafts on one screen, six on the other, and the dynasty league's two 2021 events both called startups).
Both now read `src/league_lab/draft_class.py` — `classify_chain(seasons)` gives every draft of the chain a kind
(`startup | rookie | redraft | auction | unclassified`), the evidence, and one sentence of reason:

* the strongest evidence that settles it wins, in this order: Sleeper's draft type (auction) → the league type
  (a redraft league redrafts) → the draft's `player_type` setting when Sleeper sends one (assumed from the draft
  room's options; no recorded payload carries it) → **the picks themselves** → the draft's own name ("rookie",
  "startup"; not the league's name) → where the draft sits in the league's life;
* **the picks**: the share of picks whose player was a rookie that season — by the caller's NFL-draft-year lookup by
  id (the API passes DynastyProcess's `draft_year`), else the pick's `metadata.years_exp`, read both as written at
  the pick (a rookie reads 0) and as of today (a rookie of season S reads newest season − S), because which of the
  two Sleeper serves is not established. 80% or more: a rookie draft. 50% or fewer: a draft of veterans (the startup
  in a dynasty league, a redraft in a keeper league). Between: unclassified. The picks count as evidence only when a
  quarter of them, and at least four, can be read;
* **never from length alone**: a short second draft in a league's first season is a rookie draft only if its picks,
  its setting or its name say so; otherwise it is `unclassified`, listed with the reason and counted nowhere;
* a later season's draft of a dynasty league with no readable picks is a rookie draft by structure (rosters carry
  over) unless it is long enough to refill the starting lineup, which is left unclassified.

`/api/draft-intel` says its scope separately — `events`, `included_drafts`, `excluded_drafts` (each with a reason),
`total_picks = included_picks + excluded_picks`, `early_picks` (the position mix's denominator), `max_round` (the
timing axis: the included drafts' last round; the screen adds a "None" column), `early_rounds`, `scope_words` — and
every draft carries `kind_basis`, `kind_reason`, `kind_evidence`. `/api/recap` `rookie_drafts` carries
`n_rookie_drafts` and `unclassified`.

**The dynasty league's 2021 events, checked 2026-12-17 against the live answers** (Sleeper's host is not reachable
from the build machine, so the picks' own metadata was not seen): the four-round event's 48 selections are the 2021
NFL rookie class (Najee Harris, Kyle Pitts, Trevor Lawrence … Amon-Ra St. Brown at pick 21); 25 of the 48 are still
in the value file and every one of the 25 has `draft_year` 2021. It was a rookie draft held in the league's first
year, beside the 16-round startup — so the chain has six rookie drafts, as the recap counted, and draft intelligence
was the screen that was wrong. The picks of the 16-round event are not exposed by any live answer; it classifies as
the startup if its readable picks are mostly not 2021 rookies, which the first live answer after the deploy shows.

### Pick inventory — who holds which pick (pi1.0, 2026-12-17)

`src/league_lab/pick_inventory.py`, pure, on Sleeper's traded picks (`/league/<id>/traded_picks`: `roster_id` = the
original owner, `owner_id` = who holds it, `previous_owner_id` = where it last came from), the drafts and their
picks. **Never seen against live Sleeper data**: the shapes are the documentation's (docs.sleeper.com) and the tests
run on a synthetic league (`api/tests/fixtures/make_dy8_fixtures.py`, the Test Dynasty league `9000000000000000031`);
only the trades' `draft_picks` rows match a recorded real payload.

* a pick is `(season, round, original roster)` — two firsts in one trade are two picks, labelled by the team each
  came from; a pick traded twice is one pick with a chain of owners (`pick_chains`: the trades read, the owners in
  order, `history: partial` with the gaps named when a trade was not read);
* `inventory`: every unspent pick from the first season whose draft has not been held through the last season a
  traded pick names (at least next season), `draft_rounds` rounds a season; the number of rounds is never assumed
  (`rounds_unknown`). An exercised pick — a selection exists — is in `exercised`, never in `picks`;
* a slot only when the draft object carries an order (`slot_status: confirmed`, else `unresolved`): no slot from
  standings, no lottery guess;
* `draft_order` / `between`: every pick of a draft in order with its owner after trades, and the selections between
  two consecutive picks of one roster (repeats listed twice; back-to-back picks: none; no order: `unsettled`; a
  hypothetical order passed by the caller: every pick marked `simulated`);
* `price`: the value file's own pick rows — the exact slot, the slot's third of the round, the round's lowest and
  highest value when the slot is not confirmed (no midpoint), the round as a whole, or `unpriced`. Never 0.

`GET /api/dynasty` carries it as `pick_inventory` (`available`, `picks`, `rosters` with a `value_min`–`value_max`
subtotal over the priced picks and the unpriced count beside it, `coverage`), next to `picks`, which stays the
source's price list.

## 7. The design direction

The draft mock is dense, dark, chart-first: tiles, a stacked bar per manager, a dot plot, chips, two donuts, a
"how to use this" strip. `docs/DESIGN.md` already asks for answer-first screens with the counts under the answer;
the mock's parts that fit it were taken (tiles, bars, dots, donut, profile chips, the three-step strip). Two things
were not: a dark theme by default (the app follows the system theme and every token has a dark value already) and
"Simulate drafts — coming soon" (we promise nothing on a screen). Making every screen look like this one is a
separate pass (DY-6 in the plan), screen by screen, after Andrew has used `/draft` on his own leagues and said
which parts he actually wants everywhere.

## 8. What this iteration does not claim

* No live check: the sandbox reaches neither Sleeper nor a database. DY-1 was built on synthetic three-season
  fixtures (`api/tests/fixtures/make_dy1_fixtures.py`) whose managers were written to hit each archetype; a real
  league will be messier (co-owners, mid-season owner swaps, auction drafts, keepers in round slots).
* No dynasty values, no pick values, no rookie page, no recap: those are DY-2 … DY-5 and wait on § 3.
* (2026-12-16) The 2027 board is a seed in production order until Andrew ranks it; no row has been ranked yet, the
  table has not been seeded on Neon (the first nightly after the merge does it), and no row is linked to a
  FantasyPros or Sleeper id.

## 9. The franchise dashboard — the Dynasty screen reworked (fv1.0, fa1.0, 2026-12-17)

The December 2026 audit's Dynasty findings and the handoff's "franchise dashboard", built on the pick inventory of
§ 6. The rules are `src/league_lab/franchise_value.py`; the answer is `GET /api/dynasty` (`sheet`, `you.sheet`,
`pick_inventory.next_draft`, `scale`, `league_type`, `flavour_override`); the screen is `web/src/routes/Dynasty.svelte`
with `web/src/components/dynasty/`.

* **The labels.** The page said "0–10,000" while the December file's top values are 10,136 (superflex) and 10,256
  (one QB). The number is now called **DynastyProcess value** and no ceiling is stated or assumed (`scale.upper_bound`
  is null); bars are drawn against the highest value among the rows on screen; the raw figures are untouched.
  "Flavour" reads **Valuation format** on every screen. The wire still says `flavour` — the trade calculators, the
  recap and the rookie board read that field, so the name was kept whole rather than renamed in some places.
* **One format, one date.** Every block of one answer is in the same format and on the same value-file date, and both
  are on screen above every view. Another format than the league's is a **manual format**, marked beside the totals
  with "Use league settings"; it belongs to the league it was picked in and is dropped when the league changes.
* **A redraft league** gets a **market reference** (marked), opens on the player values, has no balance sheet, and
  offers a shortcut to each saved dynasty league; the league changes only when the reader taps one.
* **The balance sheet (fv1.0)** is the default view of a dynasty or keeper league: player value + draft capital =
  franchise value. Players are the roster's unique ids (a player with two positions, or listed twice, counts once);
  picks are the unspent picks of the inventory (an exercised pick is the player it became, never both). A pick with
  no confirmed slot is priced as the source's range for its round, so capital and the total are a **min–max range**,
  never a midpoint; an asset the source does not price is **listed and counted as unpriced, never 0**.
* **Starters and reserves.** Starter value is the best legal lineup by market value: the league's own starting slots
  (`lineup.solve`, so FLEX and SUPER_FLEX admit what they admit) filled from the priced players who are not on the
  taxi squad. It is not this week's lineup — an injured-reserve player keeps his market value and may be a starter
  here. Bench = priced, not taxi, not in that lineup; taxi = Sleeper's `taxi` array. starters + bench + taxi = the
  player subtotal, and the positional subtotals sum to it too (the tests hold both).
* **Ranks.** The player-only rank is always given. The combined rank is given only when every roster's picks are all
  priced — otherwise the screen says how many picks on how many rosters are unpriced. With ranges it is itself a
  range (the best and worst place the overlapping totals allow).
* **Pick inventory replaces the price list** as the picks view of a dynasty league: the next open draft first — year,
  round, original team, current owner, the slot only when the draft's order is set on Sleeper (else "unresolved"),
  the price or range, and a link to that class on Prospects. **No player is mapped to a pick before it is made.** The
  source's whole price list (85 entries in December 2026, past slots included) is the second view. **Ownership
  follows Sleeper's traded-pick records** and, as § 6 says, has been run on synthetic fixtures only — never yet
  against live Sleeper traded picks.
* **Age (fa1.0).** By position and overall: the value-weighted age Σ(value × age) / Σ(value) of the priced players
  whose age the value file gives (its own `age` column), the share of value in four bands (23 and under, 24–26,
  27–29, 30 and over), and "N of M priced players have an age". Consensus prices already include age: nothing
  discounts a price for age a second time, and **no future price is modelled**.
* **Fixture reconciliation** (values of 11 Dec 2026): Test Dynasty, Aces, superflex — 55,682 players + 4,172–17,324
  picks = 59,854–73,006 (starters 44,557 + bench 11,125 + taxi 0; rank 2 of 6, combined 1–2). The house league's
  roster 12 on the fixture's value excerpt — 26,617 + 1,447–6,177 = 28,064–32,794 (starters 23,186 + bench 949 + taxi
  2,482). Test League (redraft), roster 3 — 41,241, no picks.

## 10. Dated changes — snapshots, recorded from now on (fs1.0, 2026-12-17)

There was no value history: the source rebuilds its file in place and rosters move. **A past price is never
reconstructed from a current one**, so history starts on the day the first snapshot is written.

* **The record** (`src/league_lab/value_snapshots.py`): one league, one valuation format (the league's own), one
  day — every roster's balance-sheet numbers and every asset's price (owned players priced or not, unspent picks with
  their range, the last two drafts' selections so a pick that became a player reads as a conversion).
* **The store**: `franchise.snapshots` (`scripts/hosted_franchise.sql`; the schema is not one the sync drops; the app
  role gets SELECT only). **One writer**: `scripts/franchise_snapshot.py`, run by the nightly sync as the owner after
  the SQL file, for the leagues in `LEAGUE_LAB_FRANCHISE_LEAGUES` (comma-separated Sleeper ids; default the
  pipeline's own leagues; redraft leagues are skipped). A night on which nothing moved moves `last_seen_on` instead
  of writing a copy. `LEAGUE_LAB_FRANCHISE_SNAPSHOT=0` switches the recorder off.
* **The read side**: `GET /api/dynasty` → `history` (`state`: none | first | ready; with one snapshot: "Recording
  started <date>; a comparison is available after the next snapshot"); `GET /api/dynasty/changes?league=&team=&from=&to=`
  → the two-date comparison. Two snapshots are compared only when league, format and `scale`
  (`value_snapshots.SCALE`) match — a manual format has no snapshots and borrows none.
* **The comparison** separates: gains on **retained** players, **incoming** and **outgoing** players, **pick
  conversions** (pick → the player it was used on, still on the roster), retained / incoming / outgoing picks (two
  ranges are shown side by side, not subtracted), and **changes in data coverage** (an asset priced at one date
  only — not a gain or a loss). The player lines add up to the change in player value (`reconciles`).
* **Not deployed until a nightly runs it**: the table does not exist on the hosted database until
  `scripts/sync_to_hosted.sh` (which now runs the SQL file and the recorder) has run once; until then the screen says
  value history is not being recorded. The recorder was tested against a local Postgres 16
  (`tests/test_franchise.py`, `LEAGUE_LAB_TEST_PG_DSN`), not against Neon, and against the Sleeper fixtures, not
  live Sleeper.
* **Open**: the Rookies screen's `market.movement` is still `no_snapshot`; `league_lab_api.dynasty.movement(league)`
  returns each owned player's change since the last snapshot on an earlier value file and is ready to be read there.
