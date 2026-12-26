# FINDINGS — agent "data" (data correctness/consistency), 2026-12-26

Target: https://isuckatfantasy.io (version d1f72c9f062b, publication 20261226T1259Z). All API calls made with
`league=ref:half` unless stated (no sign-in needed; `/api/session` → `{"gate":false,"signed_in":true}`).
Independent source: `https://api.sleeper.app/v1/state/nfl` (season 2026, week 16) and `/v1/players/nfl`.
Raw responses and check scripts are in `/tmp/claude-0/s/658912988716/scratchpad/qa/data/` (`chk*.py`, `pl/`, `pr/`, `pub/`).

---

### D1 Prospect board: touchdowns massively undercounted (QB passing TDs too), so points, PPG and "production rank" are wrong — also on indexed public pages
- Severity: high
- Category: data
- Where: `/api/prospects` (the /prospects Big Board / Prospect Explorer) and server-rendered `/prospects/2027/<id>-<slug>` pages
- Repro:
  - `curl -s 'https://isuckatfantasy.io/api/prospects'` → row `athlete_id 5219834`
  - `curl -s 'https://isuckatfantasy.io/api/prospects/2027/5219834/log'` → `totals.stats`
  - `curl -s https://isuckatfantasy.io/prospects/2027/5219834-drew-mestemaker`
- Expected vs actual (board row vs the site's own box-score game log for the same player/season):
  | Player | Board (`/api/prospects`) | Game log totals (`…/log`) |
  |---|---|---|
  | Drew Mestemaker QB Oklahoma State (consensus SF #3) | 285/426, 3,960 yds, **5 pass TD**, 11 INT, rush 36/277/5, points 215.1 | 286/435, 3,926 yds, **34 pass TD**, 11 INT, rush 50/181/5 |
  | Jeremiah Smith WR Ohio State (consensus #1) | 94 rec, 1,582 yds, **8 TD**, points 253.9 | 94 rec, 1,572 yds, **20 TD** |
  | Charlie Becker WR Indiana (consensus #2) | 73 rec, 1,409 yds, **0 TD**, points 185.6 | 73 rec, 1,409 yds, **15 TD** |
  | Easton Messer WR Florida Atlantic | 90 rec, 1,168 yds, **0 TD**, pass_td 0 | 90 rec, 1,105 yds, **15 TD**, 1 pass TD |
  Whole board: WR/TE rows sum to 32,947 catches but only 1,322 receiving TD (4.0%); Nick Marsh, KJ Duff, Trey'Dez Green, Cam Coleman all show 0 receiving TD.
  The public page prints "2026 college season: 3,960 pass yds, 5 TD, 11 INT … Half-PPR points 215.1 … College production rank at QB 65 of 360". With 34 TD it is ≈ 330 points.
- Evidence: `pr/5219834.log.json`, `pr/5079720.log.json`, `pr/5146735.log.json`, `pr/4914830.log.json`, `prosp.json`, `pub/prospect_mest.html`
- Note: HANDOFF (DY-11 trap) knows "the board seed's receiving TD are low (play file) — show box-score totals", and the page caveat says "The play file credits a touchdown catch to the passer only". The caveat is itself wrong: the passer is not credited either (Mestemaker 5 of 34). The board `line`, `points`, `ppg`, `rank`, `pos_rank` and the public page's production rank are all built on the low counts.
- Suspected source: `src/league_lab/prospects.py:153-155` (`rec_td=td_is.sum()`, `pass_td=td_is.sum()` from the play file); `scripts/prospects_seed.py`; public page `api/league_lab_api/public/` prospects family.
- Suggested fix direction: seed TD (and ideally all counting stats) from the box-score source already loaded for the game logs (`cfbfastR-cfb-data`), or overlay box-score totals onto the board row where `games_with_stats == games`; recompute points/ranks; fix the caveat text.
- Confidence: confirmed

### D2 A free agent's player card shows his last team, an upcoming game and a schedule, with no status
- Severity: medium
- Category: data
- Where: `/api/player/00-0023459?league=ref:half` (Aaron Rodgers), `/api/player/00-0036212?league=ref:half` (Tua Tagovailoa); public `/player/00-0023459`
- Repro: `curl -s 'https://isuckatfantasy.io/api/player/00-0023459?league=ref:half'`; compare `curl -s 'https://isuckatfantasy.io/api/search?league=ref:half&q=rodgers'`
- Expected vs actual: Sleeper has both with `team: null` (released). The site's own search says `"label": "Aaron Rodgers · QB · no team"`. The card says `"header": "QB · PIT"`, `"team": "PIT"`, `"injury_status": null`, `"availability": null`, `"game": {"week":16,"opponent":"CAR","home":true,"kickoff_words":"Sun 1:00 PM ET","state":"pre"}` and a `schedule` for weeks 16–18 (CAR, TEN, BAL). Tua: `"header": "QB · ATL"`, game vs TB, schedule 16–18, while the card's own `dynasty.team` is `"FA"`. Public page: "Aaron Rodgers — QB, PIT … Team PIT". Rodgers' last game was week 11; Tua's week 5.
- Evidence: `pl/00-0023459.card.json`, `pl/00-0036212.card.json`, `search_rodgers.json`, `search_tua.json`, `pub/rodgers.html`
- Suspected source: `api/league_lab_api/player.py:242` (header from the stats `team`), card `game`/`schedule` built from the last-played team; `player_team_history.roster_status` is not consulted (the HANDOFF backfield note says to check it).
- Suggested fix direction: take the current team from the Sleeper/roster source (as search does); when it is null show "no team", drop `game`/`schedule`, and label the public profile's team as "last team".
- Confidence: confirmed
- Same symptom, lower impact: Stats/leaderboards list released players under the last team (Jauan Jennings MIN, Najee Harris NYG, Marquise Brown PHI, Elijah Mitchell PHI, Marquez Valdes-Scantling DAL — all Sleeper `team: null`). That is a season-stat view, so only the card is reported as a defect.

### D3 Rest-of-season rankings: a player ruled Out this week still counts the week as a game, so his per-game number is halved and nothing flags him
- Severity: medium
- Category: data
- Where: `/api/rankings?league=ref:half&position=RB&view=season` (the /rankings "rest of season" view); player card `ros`
- Repro: `curl -s 'https://isuckatfantasy.io/api/rankings?league=ref:half&position=RB&view=season&limit=200'` → Bijan Robinson
- Expected vs actual: Bijan Robinson is Out for week 16 (week view `not_playing`: "Out (knee) · Sleeper, Dec 25", `p_play 0.0`; card schedule `week 16 proj 0.0`, `week 17 proj 16.81`). Season view row: `"proj_points": 16.81, "ros_games": 2, "ros_points_per_game": 8.4, "report_status": null, "availability": null`. Expected: `ros_games` 1 and 16.8 per game (rule 4: numerator and denominator share the window), plus the Out flag. Same pattern for Drake London (12.48, rank 63), Bucky Irving, Kyle Monangai, Mike Evans, Deebo Samuel, Carnell Tate, Drake Maye, Tyler Shough (all Sleeper `Out`, `availability: null` in the season view).
- Evidence: `rk_ref_half_season_RB.json`, `rk_ref_half_week_RB.json`, live card for `00-0038542`
- Suspected source: `api/league_lab_api/rankings_api.py:406,737` (`ros_games` / `ros_points_per_game` passed through from the mart); the mart's `ros_games` does not drop a week zeroed for an Out status.
- Suggested fix direction: count `ros_games` only over weeks with a non-zero expectation of playing (or divide by Σ p_play), and carry the availability object into season-view rows.
- Confidence: confirmed

### D4 Rest-of-season totals include a week-16 game that is already final
- Severity: medium (design-adjacent: METRICS.md § `from_week` documents the window rule, but the number shown is labelled "weeks left")
- Category: data
- Where: `/api/rankings?…&view=season` (all positions), card `ros`
- Repro: `curl -s 'https://isuckatfantasy.io/api/rankings?league=ref:half&position=QB&view=season'`
- Expected vs actual: response says `"assumes": "Projected points over the weeks left (weeks 16–17)"`. Caleb Williams is #1 with `"proj_points": 43.23, "ros_games": 2, "game_state": "final", "kickoff_at": "2026-12-25T18:00:00+00:00"` — his week-16 game was played yesterday, so one game is left. Same for every BUF, DEN, GB, CHI, HOU, PHI, LA, SEA player (4 of 16 games final at publication 12:59Z). The published snapshot is from after those games ended.
- Evidence: `rk_ref_half_season_QB.json`, `board.json` (`games[].state`)
- Suspected source: mart window `from_week` = first week whose last game has not kicked off (docs/METRICS.md line ~2693), `rankings_api.py` season view.
- Suggested fix direction: either subtract weeks whose game is final for that team, or change the words to "weeks 16–17, including games already played this week".
- Confidence: confirmed (behaviour); whether it is accepted design is the owner's call

### D5 The same card shows two different "rest of season" windows and two different position ranks
- Severity: medium
- Category: content/inconsistency
- Where: `/api/player/<gsis>?league=ref:half` — `ros` vs `ref_value`
- Repro: `curl -s 'https://isuckatfantasy.io/api/player/00-0038542?league=ref:half'`
- Expected vs actual: `"ros": {"points": 16.81, "games": 2, "pos_rank": 37, "from_week": 16, "last_week": 17}` beside `"ref_value": {"ros_points": 32.58, "pos_rank": 21, "from_week": 16, "last_week": 18, …"his projected points over weeks 16–18"}`. One card, "rest of season" = weeks 16–17 (RB37) and weeks 16–18 (RB21). The howto text says Rest of season is "every week left in the season, up to its final" and Value is "to the end of the regular season" — a reader sees 16.8 vs 32.6 for the same player.
- Evidence: live card output captured in the run log; `pl/*.card.json` have the same two blocks
- Suspected source: `api/league_lab_api/refleague.py` (`card`, value over weeks to 18) vs `player.py` `ros` (league final = 17)
- Suggested fix direction: use one horizon for a reference league (or label both numbers with their weeks right next to the value, and give only one position rank).
- Confidence: confirmed

### D6 /api/receivers target share uses team targets from games the player did not play
- Severity: medium
- Category: data
- Where: `/api/receivers?league=ref:half&limit=200` (Receivers page) vs `/api/players?league=ref:half&window=season` (Stats)
- Repro: fetch both; compare Dylan Sampson (`00-0040162`) and Xavier Restrepo (`00-0040522`); game log `/api/player/00-0040162/games?league=ref:half&season=2026`
- Expected vs actual: Sampson, 8 games played, 39 targets. Stats: `team_targets 254, target_share 0.1535`. Receivers: `team_targets 276, target_share 0.1413` (`games: 8`). His log has a week-1 row `played: false` (0 snaps); Receivers adds that game's team targets to the denominator. Restrepo: Stats 28/198 = 14.1%, Receivers 28/237 = 11.8% (week-8 `played:false` row). `air_yards_share` is off the same way (0.0598 vs 0.0489). AGENTS.md rule 4 (shared game window).
- Evidence: `receivers.json`, `players_season.json`, `pl/00-0040162.games.json`, `pl/00-0040522.games.json`
- Suspected source: `api/league_lab_api/research.py:1254-1262` — `p = df[df["_played"]]` is built, but `team_targets` / `team_air_yards` are summed over `g = df.groupby("gsis_id")` (all rows).
- Suggested fix direction: sum team denominators over played rows only (as `games` is), and add a test with an active-but-DNP game.
- Confidence: confirmed

### D7 Prospect board: unknown shown as zero (rule 5)
- Severity: medium
- Category: data
- Where: `/api/prospects`
- Repro: `curl -s https://isuckatfantasy.io/api/prospects` → rows `4923252` and `id` starting `rk:`
- Expected vs actual:
  - Dante Dowdell (RB, Georgia, consensus 1QB #54): `"games": 0, "points": 0.0, "line": "0 carries, 0 yds, 0 TD in 0 games", "rank": 1968, "pos_rank": 575`. His game log has 13 completed Georgia games all `status: "no_stats"` (`totals: null`, "participation unknown"). Unknown is printed as zeros and sorted to the bottom as a zero.
  - The five off-board ranked rows (Brendan Sorsby, Giovanni Lopez, Easton Messer/FIU, Kalieb Osborne, Jambres Dubar) carry `"games": 0, "pass_yds": 0, "rec": 0, …` with `"points": null` — counts are 0 where nothing is known.
  - `rank` sequence therefore is not 1…N for the whole list (5 rows `rank: null`) while `total` is 1973.
- Evidence: `prosp.json`, `pr/4923252.log.json`
- Suspected source: `api/league_lab_api/prospects.py:387-388` (`**{c: 0 for c in ("games","pass_cmp",…)}`); the seed row for a ranked player with no play-file line.
- Suggested fix direction: emit `null` for counts with no source, and make `line` say "no stat line" when `games` is unknown.
- Confidence: confirmed

### D8 One prospect split in two: Easton Messer is on the board (Florida Atlantic) and ranked as a separate "FIU" row
- Severity: low
- Category: data
- Where: `/api/prospects`
- Repro: filter rows by name "Easton Messer"
- Expected vs actual: `{"id":"4914830","school":"Florida Atlantic","rec":90,"rank":181,"rank_1qb":null,"rank_sf":null}` and `{"id":"rk:eastonmesser|WR","school":"FIU","on_board":false,"rank_1qb":88,"rank_sf":101}`. The consensus rank never reaches his board row or his prospect page; the ranked row opens with no stats. (The school in the ranking snapshot is likely wrong, and the match requires name+position+school.)
- Evidence: `prosp.json`
- Suspected source: `config/prospect_rankings/` snapshot (school "FIU") and the matching in `api/league_lab_api/prospects.py` (~line 370-381)
- Suggested fix direction: add an alias/override in the snapshot's mapping (not a bare name join), and list unmatched `rk:` rows in the nightly's validation output.
- Confidence: confirmed (split); likely (cause)

### D9 Dynasty pick values list a full set of "2026" rookie picks on 2026-12-26
- Severity: medium
- Category: data
- Where: `/api/dynasty?league=ref:half` (`picks`), public `/dynasty/draft-picks`
- Repro: `curl -s 'https://isuckatfantasy.io/api/dynasty?league=ref:half'` → `picks`; `curl -s https://isuckatfantasy.io/dynasty/draft-picks`
- Expected vs actual: 85 picks: 60 slotted "2026 Pick 1.01 … 5.12" (1.01 = 6,181, the top pick on the page), 20 "2027 Early/Mid/Late/round", 5 "2028 round". The 2026 rookie class is already drafted and playing: `/api/rookies` says `"class_year": 2026, "stage": "post_draft"`, and the same dynasty list values the 2026 rookies as players (Carson Beck, `draft_year 2026`, ARI). The public page headline: "values for 85 rookie draft picks across 3 seasons (2026–2028) … 2026 rookie draft picks". Scrape date shown is 2026-12-25, so it reads as current.
- Evidence: `dyn_1qb.json`, `pub/picks.html`
- Suspected source: upstream DynastyProcess `values-picks` passed through verbatim (`src/league_lab/dynasty_values.py:125-173`, `api/league_lab_api/dynasty.py:132`); I could not reach the upstream file to tell whether upstream labels are a season behind or the site's copy is stale.
- Suggested fix direction: check the upstream file; either drop/relabel pick seasons ≤ the last completed rookie draft or fix the loader's season mapping; add a nightly assertion that no pick season is in the past.
- Confidence: likely (symptom confirmed; root cause not verifiable from here)

### D10 Trends shows a stale team for players who changed teams
- Severity: low
- Category: data
- Where: `/api/trends?league=ref:half&limit=200` vs `/api/players?…&window=season` and Sleeper
- Repro: fetch both, compare `team` by `gsis_id`
- Expected vs actual: Devin Duvernay — Trends `ARI`, Stats `BAL`, Sleeper `BAL`. Pierre Strong — Trends `GB`, Stats/Sleeper `PIT`. Hayden Rucci — Trends `LAC`, Stats/Sleeper `PHI`. Jaleel McLaughlin — Trends `CLE`, Stats/Sleeper `LAC`. (Trends uses the team of the last game with stats.)
- Evidence: `trends.json`, `players_season.json`, `sleeper_players.json`
- Suspected source: `api/league_lab_api/research.py` trends (`TAG_COLS … "team"` from the trend mart rather than `DIM_SQL`'s `latest_team`, line ~199/404)
- Suggested fix direction: take the display team from `dim_player.latest_team` as Stats does.
- Confidence: confirmed

### D11 "On-field carry share" is exactly 100% for 43 players because the estimated denominator is smaller than the numerator
- Severity: low (the cap is documented in METRICS.md § "A game left early"; the result is still a wrong-looking number)
- Category: data
- Where: `/api/players?league=ref:half&window=season`, column "Car % on"
- Repro: fetch; filter `on_field_carries > on_field_team_carries`
- Expected vs actual: James Cook `"on_field_carries": 306, "on_field_team_carries": 292.94, "on_field_carry_share": 1.0` (his plain `carry_share` is 306/468 = 65%). 43 players are pinned at 1.0 this way; 2 for targets (Davon Booth 1 target / 0.5 → 1.0).
- Evidence: `players_season.json`, `chk2.py`
- Suspected source: `api/league_lab_api/stats.py:1190` (`.clip(upper=1)`), estimate = team carries × snap share
- Suggested fix direction: for 2026 show the estimate as unavailable for carries (a back is on the field for a far larger share of runs than of snaps, so the estimate is biased), or mark capped values as "≥".
- Confidence: confirmed

### D12 `rushing_points_share` outside 0–100%
- Severity: low
- Category: data
- Where: `/api/players?league=ref:half&window=season` (QB "share of points from rushing")
- Repro: fetch; min/max of `rushing_points_share`
- Expected vs actual: Davis Mills `-2.5` (−250%), Jack Strand `1.6667` (167%). Catalogue reason only covers "no fantasy points above zero in the window"; a tiny positive total with negative rushing points (or passing points below zero) still divides.
- Evidence: `players_season.json`
- Suspected source: `api/league_lab_api/stats.py` (`rushing_points_share` ratio)
- Suggested fix direction: NULL unless both total points > 0 and 0 ≤ rushing points ≤ total.
- Confidence: confirmed

### D13 Defense-vs-position "tough rank" skips and doubles numbers when two defenses tie
- Severity: low
- Category: data
- Where: `/api/matchups/defense?league=ref:half`
- Repro: fetch; list `tough_rank` per position
- Expected vs actual: K: `rank_std` has ties 4,4 / 6,6 / 10,10 / 12,12; `tough_rank` = 33 − rank gives 19, **21, 21, 23, 23**, 24, 25, **27, 27, 29, 29** (no 20, 22, 26, 28): two teams tied for 10th-most are both "23rd-toughest" instead of tied 22nd. Same for RB (24,24 → tough 9,9, no 8), TE, WR. Wording like "gives up the 23rd-fewest" is off by one for tied teams.
- Evidence: `def.json`
- Suspected source: `api/league_lab_api/research.py` matchups_defense (`tough_rank = n + 1 - rank`)
- Suggested fix direction: rank ascending independently (same tie method) instead of mirroring.
- Confidence: confirmed

### D14 Team code for the Rams differs between endpoints (LA vs LAR)
- Severity: low
- Category: content/inconsistency
- Where: `/api/search` (`"nfl_team": "LAR"`, "Tutu Atwell · WR · LAR"), `/api/dynasty` rows (`"team": "LAR"`, and `"JAC"` for Jacksonville) vs Stats/rankings/cards/schedules (`"LA"`, `"JAX"`)
- Repro: `curl -s 'https://isuckatfantasy.io/api/search?league=ref:half&q=tua'`; `/api/dynasty?league=ref:half` (Travis Hunter `JAC`, CJ Daniels `LAR`)
- Expected vs actual: one code per team across the product; any client-side filter/join on team code misses these.
- Evidence: `search_tua.json`, `dyn_1qb.json`
- Suggested fix direction: normalise provider codes (Sleeper `LAR`, FantasyPros `JAC`) to the nflverse code at the API boundary.
- Confidence: confirmed

### D15 Week rankings include players Sleeper lists as IR / inactive
- Severity: low
- Category: data
- Where: `/api/rankings?league=ref:half&position=QB|WR|TE&view=week&limit=200`
- Expected vs actual: ranked with a projection and no status: Matthew Caldwell (QB49, LA, 3.17), Jimmy Holiday (WR130, KC, 2.12), Thomas Yassmin (TE113, GB), Carson Towt (TE114, IND) — all Sleeper `status: Inactive`, `injury_status: IR`. Deep-bench only, but they are not in `not_playing`.
- Evidence: `rk_ref_half_week_*.json`, `chk6.py` output
- Suspected source: availability layer keyed on `injury_status` for mapped players; these may be unmapped to a gsis in the availability join.
- Suggested fix direction: treat Sleeper `status == "Inactive"` as not playing; log unmapped cases.
- Confidence: likely

---

## Unverified leads

- **Rookies list identical for 1QB and superflex**: `/api/rookies?league=ref:half` and `…ref:half.sf` return the same 146 rows in the same order (one FantasyPros rookie ECR). The public site has separate `/dynasty/rookie-rankings/2026/1qb` and `/superflex` pages ("by 1QB value / by Superflex value"), so the SPA Rookies page ignoring the league format may be by design. Not checked in the UI.
- **Josh Allen 2025 and 2026 both show exactly 3,668 passing yards** on `/player/00-0034857` (2025: 460 att, 25 TD; 2026: 455 att, 27 TD). The 2026 game log sums to 3,668, so probably coincidence; worth a glance at `s_25.json` vs the source.
- **Expected-points columns are one game behind points** for teams that played week 16 (Josh Allen `games 15`, `games_with_expected 14`; `points 367.72`, `expected_points 347.08`, `points_over_expected −5.5`). The per-game values divide by the right count (rule 4 holds), but a table showing `points` and `expected_points` side by side reads as +20.6 while the POE column says −5.5. A UI label question.
- **Depth-chart text on injured players**: card header "Puka Nacua · WR · LA · WR8 on the depth chart" (IR), "Drake Maye · QB3 on the depth chart" (Out). Matches Sleeper's `depth_chart_order` (8 and 3), so the source is the oddity; consider hiding it for IR/Out.
- **Role alerts on a reference league say `"who": "free agent"`** for every player (`/api/trends` `role_alerts`); there is no roster in a `ref:` league, so the UI may print "free agent" wrongly. Not checked in the UI.
- **`/api/receivers` returns `"weeks": [1, 18]`** while data is through week 16; cosmetic unless the page prints it.
- **Public leaderboard sentence grammar**: `/nfl/2026/wr` — "with the most full-PPR fantasy points in through week 16 of the 2026 regular season".
- **Prospect height/weight outliers** look plausible (min 5'6", 145 lb Ernest Campbell WR Colorado; max 6'8", 275 lb TE); not cross-checked.
- **Sleeper gsis `00-0034270`** is Ryan Izzo on Sleeper but Tyler Conklin on the site; Sleeper's gsis ids are sparse and sometimes wrong, so no site defect is claimed.

## Covered and found clean

- Freshness: `/api/health`, `/api/ready`, `/api/status` agree with Sleeper state (season 2026, week 16); status text "final games through 2026-12-25 (REG week 16) · league scored through week 15" matches the four final games on the board.
- Stats (`/api/players?window=season`, 600 rows): no duplicate ids or names; every share/rate equals numerator ÷ denominator to 4 dp; zero denominators are null, not 0; no numerator > denominator except D11; all `_per_game` = total ÷ games (expected-points columns ÷ `games_with_expected`, by design); route/participation metrics are null with a stated reason (nflverse participation not published for 2026).
- Game logs vs season totals for 23 players (QB/RB/WR/TE, traded and injured included): games, passing, rushing, receiving, red-zone, points and expected points all reconcile; `games_played` agrees across Stats, the plain players list and the card; game dates are correct in ET (the 01:15Z Dec 26 game is dated 2026-12-25).
- Windows: `last3` by games and by calendar weeks (weeks 14–16) reproduce from the game logs for all sampled players.
- Identity vs Sleeper (name+position match, 593 of 600): positions agree (only FB/RB labels and Velus Jones WR→RB); teams agree for every rostered player; no merged or split NFL players found; dynasty list ids (fp/gsis/sleeper) unique, names and gsis consistent with Sleeper and Stats.
- Weekly rankings (QB/RB/WR/TE/FLEX/K/DEF × half, PPR, half.sf): ranks 1…N without gaps or duplicates, sorted by projection, tiers monotone, p10 ≤ p25 ≤ p50 ≤ p75 ≤ p90, opponent / home-away / kickoff match the 16-game board schedule, no ranked player in `not_playing`, no team without a game ranked; PPR ≠ half values where they should differ; K/DEF hidden from the season view with a stated reason.
- Matchup board vs rankings: same projections and opponents; defense context on the board matches `/api/matchups/defense` (JAX vs WR: 27.97, 10th-most, 14 games through week 15).
- Defense vs position: 32 defenses × 5 positions, games 14/15 with `through_week` 15/16 consistent with who has played, ranks ordered by their values (ties aside, D13).
- Dynasty values: rank 1…571 sorted by value, 1QB vs superflex differ, pick values monotone within a season.
- Prospect consensus: 1QB (99) and superflex (118) ranks are gapless, ordered by mean score, ties broken as described, formats differ sensibly (QBs rise in superflex); class year is 2027 with season 2026 throughout; points = stated half-PPR formula for all 1,968 board rows; ppg = points ÷ games.
- Public pages vs API: `/player/00-0034857` (15 G, 3,668 yds, 27 TD, 14 INT, 524 rush) and `/nfl/2026/wr` (JSN 15 G, 148 tgt, 36.9% share, 1,734 yds, 16 TD) match the API; ages are right for the as-of date.
