# FINDINGS — agent "tablet-desktop" (tablet + desktop, public routes) — 2026-12-26

Target https://isuckatfantasy.io (HEAD d1f72c9). Chromium/Playwright. Profiles: iPad Mini portrait, iPad Pro 11
landscape, Galaxy Tab S4, 1023/1024/1025x768, 1366x768, 1920x1080, 2560x1440, plus 200% zoom (683x384 @2x) and print.
All paths below are under /tmp/claude-0/s/658912988716/scratchpad/qa/tablet-desktop/ (scripts `*.js`, screenshots `shots/`).
Third-party hosts (YouTube, nfl.com/espncdn headshots) are blocked in the sandbox and are NOT reported.

---

### TD-01 Sitemap-listed deep links (/player/<id>, /players, /trade-calc) and /about, /compare, /trends open the "Open your league" setup wall for a first-time visitor
- Severity: high
- Category: bug (also seo)
- Where: `/player/00-0039139`, `/players`, `/receivers`, `/compare`, `/trends`, `/trade-calc`, `/about`, `/record`, `/watchlist` with no `?league=` and nothing in localStorage. Every profile (iPad Mini … 2560px).
- Repro: fresh browser profile → open `https://isuckatfantasy.io/player/00-0039139` (it is in `sitemap.xml`, with a self canonical).
- Expected vs actual: Expected the player's page on the reference league (as `/rankings`, `/matchups`, `/dfs`, `/dynasty`, `/prospects`, `/film` do: they rewrite the URL to `?league=ref:half`). Actual: the tab title says "Jahmyr Gibbs Stats & Fantasy Profile (RB, DET) | isuckatfantasy" but the screen is the league-setup form (h1 "Open your league"), with no player content and no link to it. The server HTML for the same URL contains the full profile (`<h1>Jahmyr Gibbs — RB, DET</h1>`), so crawlers and users see different pages. The same URLs with `?league=ref:half` work. `sitemap.xml` lists `/players`, `/trade-calc` and ~hundreds of `/player/<gsis>`; the home page's own text link "About the numbers" works only because it carries the league param.
- Evidence: `shots/w1_wall__player_00_0039139.png`, `shots/w1_wall__trade_calc.png`, `shots/w1_wall__about.png`, `shots/ipadmini__players.png`; `sweep1.jsonl` (h1 "Open your league" for these routes on all 9 profiles); `curl -s https://isuckatfantasy.io/player/00-0039139 | grep '<h1'`.
- Suspected source: `web/src/App.svelte:297` (`r.name === "leagues" || (!league && !openDoor)` → LeaguesPage) and `:113-114` (`PUBLIC_DOORS` lacks player/players/receivers/compare/trends/trade-calc/about); the ref-league redirects exist only for dfs/matchups/rankings (`:155-166`).
- Suggested fix direction: treat every screen that works on a reference league (everything not in `NEEDS_LEAGUE`) as an open door / apply the same `setParams({league: REF_DEFAULT})` effect, so a bare deep link opens on `ref:half`.
- Confidence: confirmed (two runs, fresh contexts)

### TD-02 "[object Object] scoring" printed under the film box score (Film Room and every player page with film)
- Severity: medium
- Category: bug
- Where: `/film` (first game auto-selected) and `/player/<id>?league=ref:half` (Gibbs, Allen, Smith-Njigba, Rodgers all show it), widths ≥1024 for /film (detail column), all widths on the player page.
- Repro: open `/film` at 1366px; read the note under the "ISAF DATA" table. Or `/player/00-0039139?league=ref:half`, section "Film".
- Expected vs actual: Expected "…; points in Half PPR scoring." Actual: "Season average over 15 games (this one included), 2026; points in [object Object] scoring. — means unavailable."
- Evidence: `shots/w2560__film.png`, `shots/p2_obj.png`; API: `curl 'https://isuckatfantasy.io/api/player/00-0039793/film/line?game_id=2026_16_LA_SEA&league=ref:half'` → `"scoring":{"league":"ref:half","name":"Half PPR","reference":false}`.
- Suspected source: `web/src/components/film/FilmGameLine.svelte:62,96-97` interpolates `line.scoring` as a string; `api/league_lab_api/film_line.py:145-163,204` returns a dict. (Also `"reference": false` for a `ref:` key looks wrong: `_scoring` only sets it true when there is no league.)
- Suggested fix direction: use `line.scoring?.name` in the component (and fix the TS type in `lib/api.ts`), or return the label string from the API; update the fixture/e2e that missed it.
- Confidence: confirmed

### TD-03 /dynasty/rookie-rankings: server page, title and canonical are the 2027 class; the app shows the 2026 class
- Severity: medium
- Category: content/inconsistency (seo)
- Where: `/dynasty/rookie-rankings` (all profiles)
- Repro: open the URL. Tab title "2027 Dynasty Rookie Rankings — 1QB & Superflex | isuckatfantasy"; on screen h1 "Rookie rankings: the 2026 class" (146 drafted rookies, FantasyPros consensus).
- Expected vs actual: one class. Server HTML: `<h1>2027 dynasty rookie rankings</h1>`, canonical `/dynasty/rookie-rankings/2027`. The SPA's `canonical()` maps the same path to the Rookies screen, which is the 2026 class. `/rookies` itself is titled 2026 (canonical `/dynasty/rookie-rankings/2026`).
- Evidence: `pr2.js` output ("d/rr … title 2027 … h1 Rookie rankings: the 2026 class"); `sweep1.jsonl` rows for `/dynasty/rookie-rankings`.
- Suspected source: `web/src/lib/router.svelte.ts:106` vs `api/league_lab_api/public/dynasty_pages.py` (what the server resolves for the bare path).
- Suggested fix direction: make the bare path mean the same class on both sides (either route it to the public screen like `/dynasty/rookie-rankings/2027`, or have the server render 2026 there).
- Confidence: confirmed

### TD-04 Matchups board: Game and Sort selects collapse to 26px arrows and stick out of the filter card at 768px (iPad portrait)
- Severity: medium
- Category: ui/responsive
- Where: `/matchups` at 768px wide (iPad Mini portrait, Galaxy Tab S4 portrait is similar); at 1023–1024px the selects are 121px ("Sort: proje…" truncated).
- Repro: open `/matchups` at 768x1024.
- Expected vs actual: two readable selects ("All games", "Sort: projected points"), wrapping to their own row. Actual: both are 26px wide (only the chevron), stacked, and overflow the card's right edge by 5px (select right=754, card right=749); the current game/sort cannot be read.
- Evidence: `shots/ipadmini__matchups.png`, `shots/m1_768.png`; `m1.js` output (`w:26,right:754,cardRight:749`).
- Suspected source: `web/src/components/matchups/Board.svelte:131-153` (`<div class="flex min-w-0 flex-1 flex-wrap …">` holding two `select.min-w-0.flex-1` with no basis, so the group never wraps and shrinks to nothing).
- Suggested fix direction: give the group/selects a flex-basis or min-width (e.g. `basis-full sm:basis-auto`, `min-w-40`) so they wrap under the chips.
- Confidence: confirmed

### TD-05 Dynasty values: position label is a rounded average rank ("WR2" twice, no WR1, TE1/TE2/TE4)
- Severity: medium
- Category: data (presentation)
- Where: `/dynasty`, `/dynasty/rankings/1qb|superflex` (app screen), all widths
- Repro: open `/dynasty`. Row 1 Jaxon Smith-Njigba "WR2", row 2 Ja'Marr Chase "WR2", CeeDee Lamb "WR4" listed above Puka Nacua "WR3", Bijan and Gibbs both "RB2", Golden "WR10" and London "WR10"; TE filter shows TE1, TE2, TE4.
- Expected vs actual: an ordinal positional rank (WR1, WR2, WR3 …) or the decimal shown as a decimal. Actual: `Math.round(ecr_pos)` of the experts' *average* positional rank (API `ecr_pos: 1.8` → "WR2"), which reads as a wrong ranking. The Rookies screen shows proper ordinals (RB1, WR1, WR2 …).
- Evidence: `shots/w2560__dynasty.png`; `dyn.json` (API row for Smith-Njigba); `s1.js` output.
- Suspected source: `web/src/routes/Dynasty.svelte:145`.
- Suggested fix direction: compute the ordinal within position from the sorted list (per flavour), or label it "avg pos. rank 1.8".
- Confidence: confirmed

### TD-06 Unknown URL: HTTP 404 but the app shows the league-setup screen titled "My Week" (no "not found")
- Severity: low
- Category: bug
- Where: `/this-is-404` (any unknown top-level path), all profiles
- Repro: open `https://isuckatfantasy.io/this-is-404` in a fresh profile.
- Expected vs actual: a "No page at that address." screen like `/nfl/2026` or `/blog/nope-nope` get. Actual: title "My Week · isuckatfantasy", h1 "Open your league" (with a remembered league it would render My Week at the wrong URL: the router falls back to `"week"`).
- Evidence: `shots/w1366__this_is_404.png`, `shots/ipadmini__this_is_404.png`.
- Suspected source: `web/src/lib/router.svelte.ts:130` (`NAMED[path] ?? canon?.name ?? "week"`).
- Suggested fix direction: add a not-found route for paths that match nothing (only `/` should be "week").
- Confidence: confirmed

### TD-07 No print stylesheet: the fixed tab bar prints on every page and hides rows; wide tables are cut off
- Severity: low
- Category: ui/responsive
- Where: print of `/nfl/2026/wr` (Letter); same for research and blog pages
- Repro: open `/nfl/2026/wr`, print to PDF.
- Expected vs actual: clean content. Actual: the top bar prints, the fixed bottom tab bar repeats on all 6 pages and covers a table row per page (ranks 17, 42, 67 and 92 are missing from the printout), the table's right-hand columns (aDOT onward) are clipped, and a 6th page holds only the tab bar.
- Evidence: `shots/print__nfl_2026_wr.pdf`.
- Suspected source: no `@media print` anywhere in `web/src` or `api/league_lab_api/public`.
- Suggested fix direction: `@media print { nav, header bars {display:none}; .tw {overflow:visible}; table {font-size smaller / auto layout} }`.
- Confidence: confirmed

### TD-08 Trends on a reference league: "this league scoring" wording and dead "Yours" / "Free agents" filters
- Severity: low
- Category: content/inconsistency
- Where: `/trends?league=ref:half`, all widths
- Repro: open it. Header line reads "2026 regular season, weeks 1–16 · This league scoring." and the chart note "… in This league scoring." Click "Yours" or "Free agents": "0 PLAYERS · No player matches these filters."
- Expected vs actual: "Half PPR scoring" (the API sends `league_name: "Half PPR"`), and no ownership chips without rosters (or Free agents = everyone).
- Evidence: `shots/d1_trends_full.png`, `shots/t1_yours.png`, `shots/t1_fa.png`.
- Suspected source: `web/src/routes/Trends.svelte:38` (`options.find(...)?.name ?? "this league"`, a ref key is never in `options`) and `:175-183` (the "Whose" chips are unconditional).
- Suggested fix direction: fall back to `r.data.league_name` / `refScoringLabel(league)`; hide the "Whose" chips when `isRef(league)`.
- Confidence: confirmed

### TD-09 Trade calculator empty state: "Values are for in a 12-team Half PPR league"
- Severity: low
- Category: content/inconsistency
- Where: `/trade-calc?league=ref:half`
- Repro: open it with no players added.
- Expected vs actual: "Values are for a 12-team …". Actual: "Add a player to each side to compare them. Values are for in a 12-team Half PPR league, one quarterback."
- Evidence: `shots/d1_trade-calc.png`.
- Suspected source: `web/src/components/scoring/FreeTrade.svelte:223` (`refAssumes(league).replace(/^Value/, "for")` leaves "in").
- Suggested fix direction: replace `/^Value in/` with "for".
- Confidence: confirmed

### TD-10 NFL leaderboard intro: "…fantasy points in through week 16 of the 2026 regular season"
- Severity: low
- Category: content/inconsistency
- Where: `/nfl/2026/wr` (and the other in-progress-season boards)
- Repro: read the first paragraph.
- Expected vs actual: "…points through week 16…". Actual: "in through week 16".
- Evidence: `shots/print__nfl_2026_wr.pdf` page 1.
- Suspected source: `api/league_lab_api/public/nfl_pages.py:407-408` ("points in " + `_through_words()` which returns "through week N of …" at `:217`).
- Suggested fix direction: drop "in " when the words start with "through".
- Confidence: confirmed

### TD-11 Rams shown as "LA" in some places and "LAR" in others
- Severity: low
- Category: content/inconsistency
- Where: Film Room list and box score ("Week 16 vs LA", "Blake Corum · LA"), DFS ("vs LA (28th-most WR points allowed)"), Compare research rows ("Puka Nacua · LA · 3 games" beside a chip "Puka Nacua LAR"), `/nfl/2026/wr` team column ("LA"); everywhere else "LAR" (rankings, matchups, dynasty, schedule).
- Repro: `/film`, `/dfs`, `/compare?league=ref:half&mode=research&position=WR&a=00-0038543&b=00-0039075`.
- Expected vs actual: one abbreviation. `teamLabel()` exists for this and is not applied on these surfaces.
- Evidence: `shots/w2560__film.png`, `shots/d1_dfs_full.png`, `shots/c1_l3g.png`.
- Suspected source: `web/src/lib/theme.ts:69-73` (`teamLabel`) not used by the film, DFS and compare-research components; server pages print the nflverse code.
- Suggested fix direction: run team codes through `teamLabel` (and its server twin) on those surfaces.
- Confidence: confirmed

### TD-12 Research article tables need sideways scrolling on a 1366px laptop (last column cut: "small sar…")
- Severity: low
- Category: ui/responsive
- Where: `/research/rookie-hit-rates-by-draft-capital` at ≤1366px (fits from ~1500px)
- Repro: open at 1366x768; the "SAMPLE" column is clipped in all five tables.
- Expected vs actual: an 9-column table fits a 1296px container. Actual: the table is 1389px (nowrap cells) inside a 1296px `overflow:auto` box, with no scroll cue.
- Evidence: `shots/pub_1366__research_rookie_hit_rates_by_draft_capital.png`; `pub2.js` output.
- Suspected source: `api/league_lab_api/public/markup.py` table CSS (`.tw` wrapper, nowrap headers).
- Suggested fix direction: allow header wrapping / tighter padding so it fits ≥1280px.
- Confidence: confirmed

### TD-13 Uncaught TypeError when a prospect is opened from the Big Board while a headshot is failing
- Severity: low
- Category: bug
- Where: `/prospects` → click a prospect row (1366px)
- Repro: open `/prospects`, click any name; console shows 2× `TypeError: Cannot read properties of null (reading 'headshot_url')` at `get url` (Prospects chunk) ← `Headshot` `onerror`. Reproduced 3 times. In the sandbox the headshot host is blocked, so every image errors; in production it would fire only for a headshot that 404s/aborts during the navigation. The page still renders.
- Expected vs actual: no uncaught error.
- Evidence: `pr3.js` output (stack).
- Suspected source: `web/src/components/Headshot.svelte:25-28` (`broke()` reads `url`/`src` after the row's snippet argument is gone) with `web/src/routes/Prospects.svelte:291`.
- Suggested fix direction: guard `broke()` (try/catch or capture `url` in a local on mount).
- Confidence: likely (root cause inferred; trigger depends on a failing image)

### TD-14 Rookies board: average rank mixes "45" and "45.0" style numbers
- Severity: low
- Category: content/inconsistency
- Where: `/rookies` RANK column
- Repro: rows 40 "45", 47 "51", 1 "1" beside 39 "45.0", 52 "53.0", 55 "57.0".
- Expected vs actual: one decimal everywhere (tabular figures). Whole numbers lose the ".0" while values that only round to .0 keep it.
- Evidence: `shots/pr2_rookies.png`.
- Suspected source: the rank formatter in `web/src/routes/Rookies.svelte`.
- Suggested fix direction: `toFixed(1)` always.
- Confidence: confirmed (visual)

### TD-15 /prospects/<class with no board> shows internal wording
- Severity: low
- Category: content/inconsistency
- Where: `/prospects/2026`, `/prospects/2031` (server answers 404, correctly)
- Repro: open `/prospects/2026`.
- Expected vs actual: a not-found / "no board for this class" message. Actual: h1 "2026 Rookie Big Board", "Our board for the 2026 class has no rows yet: the seed has not been written." while the sub-tab above says "2027 Draft Class".
- Evidence: `shots/pr2_2026.png`.
- Suspected source: `api/league_lab_api/prospects.py:56` (`EMPTY_WORDS`).
- Suggested fix direction: user-facing words, and a link to the current class.
- Confidence: confirmed

---

## Unverified leads
- `/prospects` opens in Superflex for any reference league, including `ref:half` (a one-QB key), while `/dynasty` on the same key says "a one-quarterback reference league" and opens One QB. `Prospects.svelte:40` does this on purpose when there is no real league; may be a product decision.
- Dynasty and Rookies show an empty "WHO HAS HIM" column on a reference league (no rosters): cosmetic.
- Film Room: "1 car 1 yds" plural; game box score shows "Expected points —" for week 16 with a season average present (probably the documented ~48 h FTN lag, by design).
- Player card: "Rest of season: 41 points over 2 games (weeks 16–17)" beside "POINTS, WK 16–18: 62". Probably fantasy-playoff window vs regular season, but the two sit close together unexplained. Data-lane agents should check.
- Headshot markup repeats the name in an `sr-only` span next to the visible name (screen readers hear each name twice in lists).
- No skip-to-content link; first Tab stop is the logo (8 stops before content).
- `film/line` returns `"reference": false` for `league=ref:half`.
- Rankings "Who to start this week" keeps players whose game is already Final in the list (marked "Final") — looks deliberate.

## Covered and found clean
- Horizontal overflow: none on any of 26 routes × 9 profiles (`sweep1.jsonl`); content is bounded (~1424px) at 1920 and 2560.
- 1023 / 1024 / 1025 breakpoint: top bar ↔ bottom tab bar switch, matchups list ↔ grid, home layout: no breakage.
- Player Stats table: all five default columns plus 7 sampled Full-table columns sort numerically both ways, NULLs last, `sort`/`dir`/`view` in the URL, reload keeps state; 100-column table scrolls inside its own box on iPad; header/body columns aligned.
- Rankings: position / period / search write the URL, reload restores; K/DEF rest-of-season explains itself; no-match search OK.
- Compare (Research and Who should I start): Top 4, window chips, mode switch, Back/Forward, reload; unavailable expected points shown as "—" with a note (not 0).
- Matchups: position/tone/game/sort state in URL and restored on reload; a Final game picked while "Still to play" switches to all games.
- Dynasty: flavour and position chips, canonical path → `/dynasty` on change, reload; Pick prices; `/dynasty/draft-picks`.
- Prospects: Big Board ↔ Explorer, format toggle, rank sort/reverse, prospect page open, Back, deep link reload.
- Film Room: NFL/College, All weeks, player filter, reload keeps `season/week/q`.
- Trade calculator: keyboard pick (ArrowDown+Enter) on both sides, verdict, URL `give/get`, reload.
- Keyboard: Tab order through the bar with visible 3px focus outline; search (type, Esc, ArrowDown+Enter opens the pane, Esc closes, Back correct); "All tools" dialog and "More" menu close on Escape and outside click; focus returns to the trigger.
- Tablet touch: tap a name opens the player pane, Back closes it; no hover-only control found on the tested screens.
- 200% zoom (683x384): no horizontal scroll, bars remain usable on 8 routes.
- Blog list, a post, unknown post (proper "No post at that address."), `/nfl`, `/nfl/2026/wr`, `/research`, `/research/rookie-hit-rates-by-draft-capital`, `/about?league=ref:half`, `/account`, `/leagues`, `/dfs`: no JS errors, no failed first-party API calls, no "undefined/NaN/null" text.
- Uncaught JS errors / failed first-party requests across the sweep: none other than TD-13 and the intended 404s.
