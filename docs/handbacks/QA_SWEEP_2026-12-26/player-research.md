# FINDINGS — agent "player-research" (NFL research features), 2026-12-26

Target: https://isuckatfantasy.io (repo HEAD d1f72c9), browsing without a league (`league=ref:half`, also ref:ppr / ref:std / ref:half.sf).
Devices: desktop 1366x768 and Pixel 7 (Chromium). Evidence root: `/tmp/claude-0/s/658912988716/scratchpad/qa/player-research/`
(`shots/`, `cards/`, `cmp/` = screenshots + page text dumps; `api/` = saved JSON). State at test time: `/api/status` says
"NFL 2026 final games through 2026-12-25 (REG week 16)", 4 of 16 week-16 games final.

Counts: 0 critical · 1 high · 5 medium · 9 low.

---

### PR-01 Trends: the "Difference" contradicts the Expected and Actual printed beside it (sign flips included)
- Severity: high
- Category: data
- Where: `/trends?league=ref:half` (desktop + phone); same fields on `/api/trends`
- Repro: `curl -s "https://isuckatfantasy.io/api/trends?league=ref:half&limit=1000"`; compare `ppg - xppg` with `gap` per player. In the page, scroll the list to Hayden Rucci / Pat Bryant.
- Expected vs actual: Difference should equal Actual − Expected (the page's own footnote says it "can differ from Actual − Expected by a tenth"). Actual:
  - Hayden Rucci (TE, LAC): Exp **3.5**, Act **1.8**, Difference **▲ +3.7 "above expected"**, narrative "Getting the targets of a 3.5-point player, scoring 1.8." JSON: `"games":4,"games_with_expected":1,"ppg":1.8,"xppg":3.53,"gap":3.67,"gap_direction":"over"`.
  - Pat Bryant: Exp 7.6, Act 12.3, Difference +3.7 (12.3 − 7.6 = 4.7). JSON `ppg 12.3, xppg 7.64, gap 3.68, games 11, games_with_expected 10`.
  - Nick Muse: ppg 0.9, xppg 5.11, gap **+2.09** (games 8, with expected 1). Anthony Tyus III: ppg 2.77, xppg 1.67, gap +6.63.
  - Over the 469 rows with a gap: **122 differ from ppg − xppg by more than 0.3; 16 have the opposite sign** (|gap| > 0.5).
  - Same screen, Jaxon Smith-Njigba: lead table "+7.5 · 14 games", narrative "16 touchdowns in 15 games", chart caption "7.6 above what his opportunities suggest over 15 games".
- Cause: `ppg` = points / all games played; `xppg` = expected / games with expected; `gap` = mean(points − expected) over games with expected only. Three different game sets on one row (AGENTS rule 4: numerator and denominator share the window). The page lists players with as few as 1 game with expected (`min_games=2` filters games played, not games with expected).
- Evidence: `shots/desk_trends_rucci.png`, `shots/desk_tr.png`, `trends_all.json`
- Suspected source: `dbt/models/marts/league/mart_league_player_season.sql:48` (`diff_per_game`), `api/league_lab_api/research.py:572-579` (renames to xppg/gap), `web/src/routes/Trends.svelte:93-94,143,270`
- Suggested fix direction: show Actual over the same games as Expected (or withhold the row when `games_with_expected < games`, as Compare's research view already does), and filter on `games_with_expected`.
- Confidence: confirmed

### PR-02 Stats / Compare count points from games a player did not "play", but not the game: PTS/G is wrong and disagrees with his card
- Severity: medium (rare: 0 of the top 260 scorers affected; hits fringe players with a special-teams event)
- Category: data
- Where: `/players?league=ref:half&q=Jaydon%20Blue`, `/compare?league=ref:half&mode=research&position=RB&a=00-0039139&b=00-0038134&c=00-0033280&d=00-0040586`, vs `/player/00-0040586?league=ref:half`
- Repro: `curl -s "https://isuckatfantasy.io/api/players?league=ref:half&window=season&q=Jaydon%20Blue"` and `curl -s "https://isuckatfantasy.io/api/player/00-0040586/games?league=ref:half&season=2026"`
- Expected vs actual: Jaydon Blue has one counted game (wk 8: 1.4 pts, `played:true`) and a wk-11 row with `played:false, fumbles_lost_total:1, points:-2.0`.
  - Stats: `games 1, points -0.6, points_per_game -0.6` (table shows G 1 · PTS/G −0.6).
  - Card: "1.4 Season PPG", "1.4 points per game over 1 game on work worth 1.0 (0.4 above …)".
  - Compare research: "Expected 1.0 · Actual −0.6 · Gap +0.4" (self-contradicting); "RB152 of 152".
  - Trends row: `ppg -0.6, xppg 1.03, gap 0.37`, narrative "Getting the carries and targets of a 1.0-point player, scoring -0.6."
  - Same root: Snap share 4.0% on Stats and the card's Usage tile (his one game was 12%: 8 snaps over three team games) while G = 1.
- Evidence: `cmp/desk_four.txt`, `cards/desk_00-0040586.txt`, `api/games_00-0040586.json`
- Suspected source: `api/league_lab_api/stats.py:1305-1313` (`_pc = by["pc"].sum()` sums every row; `games_p` counts only `played` rows); the mart equivalent in `mart_league_player_season.sql`
- Suggested fix direction: sum points only over `played` rows (or count the game), so total, per game and games share one set of rows.
- Confidence: confirmed

### PR-03 Stats comparison bar: "Compare players" drops the 3rd and 4th player and opens start/sit instead of Research
- Severity: medium
- Category: bug
- Where: `/players?league=ref:half&position=RB` (desktop; same code on phone)
- Repro: tick four players (Gibbs, Walker III, Hubbard, Pollard). Bar reads "4 selected · Side by side (4 of 4)". Click "Compare players ›".
- Expected vs actual: Compare's research view with all four. Actual: href is `/compare?a=00-0039139&b=00-0038134&league=ref%3Ahalf`: only two players, no `mode`, so it opens "Who should I start? — Start Gibbs: he outscores Walker in 74 of 100". The chosen weeks ride along (`stretchQs`) but start/sit ignores them. docs/HANDOFF.md (CMP-1) says "a new link to either must say `mode`".
- Evidence: `shots/desk_compare_bar.png`, `shots/desk_compare_from_bar.png`
- Suspected source: `web/src/routes/Players.svelte:689`
- Suggested fix direction: build the link with `mode=research`, `position`, and `a`/`b`/`c`/`d` for every selected player.
- Confidence: confirmed

### PR-04 Player card film box prints "points in [object Object] scoring"
- Severity: medium
- Category: bug
- Where: `/player/00-0034857?league=ref:half`, `/player/00-0029604?league=ref:half` (every card with film; desktop + phone), block "ISAF DATA · WEEK n VS opp"
- Repro: open the card, scroll to Film, read the line under the This game / Season average table.
- Expected vs actual: "…points in Half PPR scoring." Actual: "Season average over 15 games (this one included), 2026; points in [object Object] scoring. — means unavailable."
- Evidence: `cards/desk_00-0034857.txt`, `cards/desk_00-0029604.txt`
- Suspected source: `web/src/components/film/FilmGameLine.svelte:62` (`line?.scoring ?? scoring`) and `:97`; the API returns `scoring` as an object `{league, name}` (`api/league_lab_api/film_line.py:3,204`)
- Suggested fix direction: use `line.scoring.name` (fall back to the prop).
- Confidence: confirmed

### PR-05 Expected points: the card and film box say "over 15 games" when only 14 have an expected value; Compare withholds the same number
- Severity: medium
- Category: data / content-inconsistency
- Where: `/player/00-0034857?league=ref:half` (any player whose week-16 game is final: charting lags ~48 h) vs `/compare?league=ref:half&mode=research&position=QB&a=00-0034857&b=00-0029604`
- Repro: `curl -s "https://isuckatfantasy.io/api/player/00-0034857/games?league=ref:half&season=2026"`: week 16 has `points 26.14, expected_points null`.
- Expected vs actual:
  - Card "Points by week": "24.5 points per game over 15 games on work worth 24.8 (0.3 below what his opportunities suggest **over 15 games**)". 24.8 is 347.08 / 14 games; over those 14 games he scored 341.58, so the like-for-like gap is −0.39, and no figure covers 15 games.
  - Film box: "Expected points — | 24.8" under "Season average over 15 games (this one included)".
  - Compare research, same player and window: "Expected — · Gap — … Expected points are missing for some games: Josh Allen has 14 of 15. The number and the gap are left out." (Jaxon Smith-Njigba likewise.)
- Evidence: `cards/desk_00-0034857.txt`, `cmp/desk_two.txt`, `api/games_00-0034857.json`
- Suspected source: the card's points-by-week sentence (GameLog / `player.py` value block around `:429-431`) and `film_line.py` `sample_n`; Compare's rule is `NEEDS_EXPECTED` in `web/src/lib/compareResearch.ts:12`
- Suggested fix direction: state the games the expected figure covers ("on work worth 24.8 over 14 games") or apply Compare's withhold rule everywhere. Same family as PR-01.
- Confidence: confirmed

### PR-06 A bare research URL (no `league`) shows the league-setup wall; /rankings and /matchups fall back to Half PPR
- Severity: medium
- Category: content/inconsistency (UX)
- Where: fresh browser, desktop + phone: `/players`, `/receivers`, `/compare`, `/trends`, `/record`, `/about`, `/trade-calc`, `/player/00-0034857`
- Repro: open any of them in a clean profile.
- Expected vs actual: the page in the reference scoring, as `/rankings` and `/matchups` do (they rewrite to `?league=ref%3Ahalf`). Actual: "ISUCKATFANTASY / SETUP — Open your league" with only a small "Or look around first ›" link; the URL stays bare. A hand-typed or trimmed player link never shows the player.
- Evidence: `shots/desk_players.png`, `shots/desk_bare_player.png`, `shots/phone_player_00_0034857.png`; t1 output
- Suspected source: `web/src/App.svelte:155-166` (the ref fallback exists only for dfs, matchups, rankings)
- Suggested fix direction: apply the same `setParams({league: REF_DEFAULT})` fallback to the research routes and the player page (refleague.ts says these screens work with a reference key).
- Confidence: confirmed (behaviour); likely (that it is unintended)

### PR-07 "This league scoring" / "this league's scoring" shown when there is no league
- Severity: low
- Category: content/inconsistency
- Where: `/trends?league=ref:half` head ("2026 regular season, weeks 1–16 · This league scoring."), its chart caption ("…in This league scoring."), Compare research By-week note ("Fantasy points in this league's scoring."), Matchups "Defenses over weeks" note, About eyebrow "ABOUT / THIS LEAGUE"
- Expected vs actual: "Half PPR scoring" (the Stats, Compare header and card all say Half PPR).
- Evidence: `shots/desk_tr.png`, `shots/desk_trends_rucci.png`, `cmp/desk_wk16.txt`
- Suspected source: `web/src/routes/Trends.svelte:38` (`?? "this league"`; CompareResearch uses `refLabel(league)`)
- Suggested fix direction: use `isRef(league) ? refLabel(league) : name` as `CompareResearch.svelte:34` does.
- Confidence: confirmed

### PR-08 Stats with a week range past the current week: bare red error, the week picker disappears, no way back
- Severity: low
- Category: bug
- Where: `/players?league=ref:half&window=weeks&weeks=17-18` (also `&view=byweek&stat=bogus`)
- Expected vs actual: clamp to the played weeks (Compare turns 14–18 into "Weeks 14–16") or offer a reset (Compare shows "Try again · Show the whole season"). Actual: only "weeks: weeks 1–16 have been played this season" in a red box; the week slider, View menu and table are gone, so the user must edit the URL. A link saved late in one season breaks at the start of the next. Reversed / out-of-range ranges (`5-3`, `99-99`) silently show the whole season.
- Evidence: `shots/pl_w17.png`
- Suspected source: `web/src/routes/Players.svelte` (error branch) and `web/src/lib/stretch.ts:10-16` (`parseRange` accepts up to 22)
- Suggested fix direction: clamp with `weeksOf(...)` before the request, or render the slider plus a "Show the whole season" action in the error state.
- Confidence: confirmed

### PR-09 Team-defense card: "Game started" for a finished game, empty role block, "Season PPG —"
- Severity: low
- Category: content/inconsistency
- Where: `/player/BUF?league=ref:half`
- Expected vs actual: header "DEF · at DEN · **Game started**" while Josh Allen's card for the same game says "at DEN · Final" and the DEF chart caption gives the result ("Week 16 at DEN: 4.0 points"). "Bills's role · Week 16" heading has no body; "Season PPG —" although 15 weekly scores are charted below. `/api/player/BUF/games` returns 404 "No player with id `BUF`".
- Evidence: `cards/desk_BUF.txt`
- Suspected source: `api/league_lab_api/unitcard.py` (game state / forecast block)
- Suggested fix direction: reuse the player card's game-state words; hide the role heading for a unit; fill season PPG from the unit's weekly points.
- Confidence: confirmed

### PR-10 A quarterback's "share of his fantasy points from rushing" goes far outside 0–100%
- Severity: low
- Category: data
- Where: `/players?league=ref:half&position=QB&view=opportunity` (column `rushing_points_share`), `/api/players?league=ref:half&window=season&limit=1000`
- Expected vs actual: a share in 0–100% or "—". Actual: Davis Mills −250%, Joshua Dobbs −250%, Jarrett Stidham −55.6%, Tyrod Taylor −55.6%, Jack Strand 166.7% (1–3 games, tiny or negative totals). The catalogue reason says it is unavailable only with "no fantasy points above zero in the window".
- Evidence: `api/stats_season.json`
- Suspected source: `api/league_lab_api/stats.py` (`rushing_points_share`, near `:1300-1325`)
- Suggested fix direction: NULL when rushing points are negative or exceed the total (or below a minimum sample).
- Confidence: confirmed (API values); likely (as rendered)

### PR-11 Misleading API errors on out-of-range parameters
- Severity: low
- Category: bug
- Where / repro (each a single GET on `/api/players?league=ref:half&window=season&limit=2…`):
  - `&season=1999`, `&season=2030`, `&season=-1`, `&season_type=POST`, `&min_games=99` → 400 `{"error":"cannot sort by points"}` (an empty result, not a sort problem)
  - `&limit=-5` and `&limit=0` → 200 with 1 row; `&min_games=-3` → total 613 instead of 600
  - `/api/players?league=999&limit=2` → **502** "Sleeper did not answer… Try again in a minute" for a league id that does not exist
- Expected vs actual: an empty list or "no games in that season"; 422 for a non-positive limit; 404 for an unknown league. No 500s were seen anywhere.
- Suspected source: `api/league_lab_api/research.py` (`_sort` on an empty frame), league lookup error mapping
- Confidence: confirmed

### PR-12 Rankings: wrong empty state past the last page, and a tier count that ignores the search
- Severity: low
- Category: bug
- Where: `/rankings?league=ref:half&position=QB&off=900`; `/rankings?league=ref:half&position=RB&q=D'Andre`
- Expected vs actual: `off=900` shows "Week 16 · 77 QB · 15 tiers" then "**No quarterbacks to rank yet.**" (there are 77; expected the last page or "no more"). Search header reads "1 RB named like “D'Andre” · **14 tiers**" above one row.
- Evidence: `shots/desk_rk_off_big.txt`, `shots/desk_rk_q.txt`
- Suspected source: `web/src/routes/Rankings.svelte:48` (offset clamp to 1000, not to total) and the head line
- Confidence: confirmed

### PR-13 One card, two "rest of season" answers with different ranks; "Next 4" lists three weeks
- Severity: low
- Category: content/inconsistency
- Where: `/player/00-0034857?league=ref:half`, `/player/00-0037692?league=ref:half`
- Expected vs actual: Josh Allen — Projection: "Rest of season: 43 points over 2 games … **QB2** … (weeks 16–17, through a typical league's final)"; Value: "**QB1** by value: 65 projected points over weeks 16–18". Brandon Aubrey — "K12" (17 pts) vs "K14" (25 pts). Both blocks are labelled rest of season. Also "Next 4: wk 16 @ DEN · wk 17 @ MIA · wk 18 vs NYJ" (three entries). JSON: `ros.last_week 17, pos_rank 2` vs `ref_value.last_week 18, pos_rank 1`.
- Note: counting the in-progress week whole until its last kickoff is by design (docs/METRICS.md:2695); the two horizons are the inconsistency.
- Suggested fix direction: one horizon for both blocks, or name each ("through week 17" / "through week 18") next to its rank; label "Next 3" when three remain.
- Confidence: confirmed (values); likely (as a defect)

### PR-14 Ambiguous or inconsistent team names
- Severity: low
- Category: content/inconsistency
- Where: Gibbs's card "Matchup · New York" and board/API words "New York gives up the 17th-most points to running backs" (NYG, not NYJ; same risk for Los Angeles); Compare research shows the chip "Puka Nacua LAR" but the result card "LA · 7 games" (`cmp/desk_seasonbad.txt`); Stats API `team:"LA"` vs table badge "LAR".
- Suggested fix direction: "New York Giants" / nickname for shared cities; one team code through `teamLabel`.
- Confidence: confirmed

### PR-15 Stats: the in-progress week is not flagged, and the context line ignores filters
- Severity: low
- Category: content/inconsistency
- Where: `/players?league=ref:half` and `&window=weeks&weeks=16-16`
- Expected vs actual: Compare says "Week 16 is this week: some teams may not have finished playing. End at week 15" and titles "week 16 not complete". Stats says only "Season (weeks 1–16) · games through week 16" and "WEEK 16 · 82 PLAYERS" with 4 of 16 games in; By week prints "—" for a game not yet played (the how-to says a dash is "a bye or a game he did not play"). Trends is the same ("weeks 1–16"). No double counting was found: totals match the game logs.
  Also: the green context line keeps "600 PLAYERS" when a name/team filter leaves "1 player" (`shots/pl_q_apos.png`); `&sort=bogus` drops the headline sentence and silently sorts by total points.
- Suggested fix direction: reuse Compare's in-play note (`weekInPlay`) on Stats and Trends; make the context count follow the filters.
- Confidence: confirmed

---

## Unverified leads
- Compare By week, Jaydon Blue (traded PHI→NO): W16 shows "Out" while every other player whose team has not played shows "—", and W10 shows "Bye" although his card says "Wk 10: not on this team". Seen once in `cmp/desk_four_week.txt`; not traced.
- Phone Compare, four players: the side-by-side table shows three name columns; the fourth needs a horizontal scroll with no visible cue (`cmp/phone_four_week.png`). Not confirmed as a clip versus a scroll.
- Defense-vs-position grid, K column: 11 defenses marked ▲ Favorable (legend says "one of the 10"); ARI 9.1 unmarked while TB 9.1 and KC 9.1 are marked. Probably rounding ties.
- Global search `q=José` returns Joseph Manjack IV and Josh Allen; Stats name filter returns nothing for the same text. Search also returns a row with `gsis_id:null` (Joseph Manjack IV) and two indistinguishable "Mike Williams · WR · no team"; where a null-id result leads was not tested.
- `GET /api/search?league=ref:half&q='; drop table x;--` returned a 403 HTML "Blocked" page. Could be the site's WAF or this sandbox's proxy; not determined.
- `/api/status` exposes an internal error string: `"playerwire":{"error":"DataNotReady: relation \"playerwire.briefs\" does not exist"}` (for the security/ops agent).
- `/record?league=ref:half` renders the same page as `/about` (both call `/api/record` and `/api/about`). Possibly intended without a league.
- Matchup board `projection_words` on the RB / QB / TE boards talks only about receivers and shutdown corners.
- Start/sit Compare prints "Air-yard share -0%" for Josh Allen.

## Covered and found clean
- **Stats sorting, UI**: 986 header-click checks (All / WR-TE / RB / QB × Key stats, Production, Opportunity, Role changes, Efficiency, Advanced, Full table; per game and totals; desc and asc): numeric order correct, dashes always last, `aria-sort` correct, no unparsed cells (`t4.desk.log`).
- **Stats sorting, API**: all 107 catalogue columns × asc/desc: ordered, nulls last; only the four unavailable columns answer 400 (`sortcheck.log`).
- **Stats filters**: position, NFL team, sort land in the URL, survive reload and Back (URL identical after closing the player pane); "Show all" works; tampered `position`, `view`, `sit`, `vs`, `cols`, `mode`, `min`, `nfl` fall back cleanly; week 1 only and week 16 only work; `vs` comparison and By week render.
- **Search edge cases** (Stats filter and `/api/search`): D'Andre with straight and curly apostrophe, "dandre", Smith-Njigba with and without hyphen, "walker iii", "harrison jr", "st. brown" / "st brown", empty, one character, `%`, `_`, 500–3000 characters, `<img onerror>` (rendered as text, not executed), no-result state.
- **Race**: RB → QB → WR clicked 150 ms apart with the RB and QB answers delayed 4 s and 2.5 s: the table stayed on WR; no late overwrite (`Remote` guards by path).
- **Cross-page numbers** (16 players incl. Allen, Gibbs, Walker III, McCaffrey, Cousins (LV→MIN), Dobbins (DEN→JAX), Nacua (IR, 7 games), L. Jackson (5 games), Hurts, Warren, Coleman (rookie), Aubrey (K), Swift): games, season points and PPG agree between Stats, the card and the game log (e.g. Allen 15 · 367.72 · 24.5; Gibbs 13 · 354.1 · 27.2); top-260 scorers' Stats totals equal their summed game logs; carry share / snap share / passes per game match between card, Stats and Compare (Allen 21.8% · 99.0% · 30.3); week projection identical on card, Rankings, Matchups board and Compare (Allen 21.5; Gibbs 22.0); rest-of-season points and rank agree between card, Rankings and start/sit (Allen 43 · #2).
- **Card**: "Above his projection in 9 of 15" recomputed from `/api/player/…/projections` (correct); usage "Earlier 11 / Latest two" sums to the season total; backfield split's two tables differ only as documented (own games vs every team game); traded backs show "with another team / not on this team"; kicker shows "unavailable" for role blocks, not 0; missing data prints "—" / "not on record"; unknown id → "No player with id 00-9999999. Search for him above."
- **Compare research**: 2, 3 and 4 players; season, last 3 games, week 16 only, 14–18 (clamped to 14–16), overlapping `vs` (explained), By week (Bye / Out / —), One stat, scoring switch, 2025 season, bad season / position, unknown id and duplicate id (clear messages), a player with no game in the window ("Player without a game here"); links with `a` and no `mode` open start/sit as documented; start/sit with an unknown id gives a clean message.
- **Rankings**: 4 formats × 7 positions × week / rest of season: ranks sequential, projections descending, tiers monotonic, projection inside p10–p90, no duplicates; K / DEF rest-of-season shows its explanatory notice; tampered position / view / offset / pick ids do not crash.
- **Matchups**: board tone and projection equal Rankings for all 337 shared rows (QB, RB, WR, TE); defense ranks on the card match the grid (DEN #12 vs QB, 18.2); RB "Matchups to watch" numbers verified against the game log (Walker 22.0 last two vs 19.0 over the six before); tampered `bpos`, `tone`, `bsort`, `game`, `boff` show the API's sentence in the page.
- **Stability**: no JavaScript page errors and no 5xx on any page on either device; the only 4xx were the tampered requests above; no horizontal page overflow on the Pixel 7 on any tested page; CSV export answers with a sensible filename.
