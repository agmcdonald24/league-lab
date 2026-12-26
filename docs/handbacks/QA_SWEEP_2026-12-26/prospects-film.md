# FINDINGS — agent "prospects-film" (dynasty / rookies / prospects / film)

Target: https://isuckatfantasy.io (HEAD d1f72c9), tested 2026-12-26, Chromium desktop 1366x768 and iPhone 15
descriptor. Evidence (scripts `t*.js`, JSON captures, `shots/`) is in
`/tmp/claude-0/s/658912988716/scratchpad/qa/prospects-film/`. YouTube/ESPN hosts are blocked in the sandbox; nothing
below is about the embed or headshots failing.

Counts: 0 critical · 2 high · 7 medium · 9 low.

---

### PF-01 Board, Explorer and the public SEO pages show play-file touchdowns that are far below the box score (QB with 3,960 yds "5 TD"; WRs "0 TD")
- Severity: high
- Category: data
- Where: `/prospects` (Big Board "Last college season", Explorer TD column and its sort), server-rendered
  `/dynasty/rookie-rankings`, `/dynasty/rookie-rankings/2027`, `/2027/superflex`, `/2027/1qb`,
  `/prospects/2027/<id>-<slug>` (SSR body + `<meta name="description">`). Desktop and phone.
- Repro: `curl -s https://isuckatfantasy.io/api/prospects` vs `curl -s https://isuckatfantasy.io/api/prospects/2027/<id>/log`
  (box totals); or view-source of `/dynasty/rookie-rankings/2027/superflex`.
- Expected vs actual (board `rows[]` vs `log.totals.stats`, season 2026):
  | Player | board (shown) | box score |
  |---|---|---|
  | Drew Mestemaker QB | 3,960 yds, **5** pass TD | 3,926 yds, **34** TD |
  | Austin Simmons QB | **2** TD | **28** TD |
  | Darian Mensah QB | 21 TD | 38 TD |
  | Trinidad Chambliss QB | 15 TD | 26 TD |
  | Jeremiah Smith WR | 1,582 yds, **8** TD | 1,572 yds, **20** TD |
  | Charlie Becker WR | **0** TD | **15** TD |
  | Nick Marsh / KJ Duff / Cam Coleman / Ryan Wingo WR | 0 TD | 10 / 9 / 8 / 8 TD |
  42 of the 43 film prospects whose log is on 2026 differ somewhere. The same player's own page (after hydration) says
  "94 catches, 1,572 yds, 20 TD · from box scores", while its SSR HTML and meta description say
  "94 rec, 1,582 yds, 8 TD in 12 games, 253.9 half-PPR points". The public ranking pages print
  "Charlie Becker … 73 rec, 1,409 yds, 0 TD", "Drew Mestemaker … 3,960 pass yds, 5 TD, 11 INT".
  Big Board QB rows print the wrong pass TD ("3,960 pass yds · 5 TD · 11 INT"); Explorer `?mode=explore&position=QB&sort=pass_td`
  ranks the class by it. `points`/`ppg`/`seed_rank` ("College production rank at WR 2 of 840") are computed from these
  numbers too. Extreme case of the same file: Keali'i Ah Yat (Montana) 9/9, 282 yds, 6 TD in 6 games (only scoring
  plays present) tops `sort=cmp_pct` at 100.0%.
- Known/by design?: HANDOFF DY-11 trap says "the board seed's receiving TD are low (play file) — show box-score totals";
  the caveat text mentions receivers only. The profile was moved to box totals; the board, the Explorer, the SSR pages
  and the production rank were not, and passing TD are affected just as badly (not covered by the caveat).
- Evidence: `_api_prospects.json`, `logs/*_log.json`, `raw_pub_dynasty_rookie_rankings_2027_superflex.html`,
  `raw_pub_prospects_2027_5079720_jeremiah_smith.html`, `shots/desktop_prospects.png`,
  `shots/desktop_pub_dynasty_rookie_rankings_2027_top.png`.
- Suspected source: `api/league_lab_api/prospects.py:215` (`_line`), `web/src/routes/Prospects.svelte` (`keyLine`, `COLS`),
  `api/league_lab_api/public/prospect_pages.py:198-206, 413-415`; seed in `scripts/prospects_seed.py` / `src/league_lab/prospects.py`.
- Suggested fix direction: where `prospects.college_player_game` has the season, build the board line / stats / points
  from box totals (as the profile already does); otherwise omit TD rather than print the play-file value. Keep SSR and SPA on one source.
- Confidence: confirmed

### PF-02 Film Room box score footer prints "points in [object Object] scoring"
- Severity: high (visible on every NFL game clip in the Film Room; small but obviously broken text under ISAF's own numbers)
- Category: bug
- Where: `/film?...&who=<gsis>&vs=<game>` (any NFL game group), desktop and phone
- Repro: open `https://isuckatfantasy.io/film?season=2026&week=16&position=QB&who=00-0036264&vs=2026_16_GB_CHI&v=n2Yf1k39OoA`,
  read the line under "ISAF DATA · WEEK 16 VS CHI".
- Expected vs actual: expected "points in Half PPR scoring"; actual
  "Season average over 15 games (this one included), 2026; points in [object Object] scoring."
- Evidence: `shots/ph_film_pick.png`, `shots/film_desktop_detail.png`; API
  `GET /api/player/00-0036264/film/line?game_id=2026_16_GB_CHI` → `"scoring":{"league":null,"name":"League of Scrubs","reference":true}`.
- Suspected source: `web/src/components/film/FilmGameLine.svelte:62` — `const scoringWords = $derived(line?.scoring ?? scoring)`
  uses the object; should be `line?.scoring?.name`. Second issue in the same payload: without `league=` the API labels
  the reference scoring with a real league's name ("League of Scrubs", from `research.reference_name()` in
  `api/league_lab_api/film_line.py:145-153`) — once the object bug is fixed that name would be shown to every visitor.
- Suggested fix direction: read `.name`; make the no-league label the reference scoring's own words ("Half PPR").
- Confidence: confirmed

### PF-03 `/dynasty/rookie-rankings` serves the 2027 ISAF page to crawlers, then the app replaces it with the 2026 FantasyPros class
- Severity: medium
- Category: content/inconsistency (SEO)
- Where: `https://isuckatfantasy.io/dynasty/rookie-rankings` (desktop and phone)
- Repro: `curl -s https://isuckatfantasy.io/dynasty/rookie-rankings | grep -o '<title>[^<]*'` → "2027 Dynasty Rookie Rankings — 1QB & Superflex",
  canonical `/dynasty/rookie-rankings/2027`, body = ISAF consensus top 10 (Jeremiah Smith …). Load it in a browser:
  after hydration the page is "Rookie rankings: the 2026 class — 146 rookies … Jeremiyah Love", while the tab title
  still says 2027.
- Expected vs actual: the alias should hydrate to the same page it server-renders (as `/dynasty/rookie-rankings/2027` does).
- Evidence: `raw_pub_dynasty_rookie_rankings.html`, `shots/desktop_pub_dynasty_rookie_rankings_top.png` vs
  `shots/desktop_pub_dynasty_rookie_rankings_2027_top.png`.
- Suspected source: `api/league_lab_api/public/dynasty_pages.py:585-593` (alias resolves to the "current class" = 2027) vs
  the SPA route for `/dynasty/rookie-rankings` mounting `Rookies.svelte` (2026, FantasyPros).
- Suggested fix direction: pick one meaning of "current class" for the alias, or redirect the alias to its canonical path.
- Confidence: confirmed

### PF-04 Past seasons are labelled with the prospect's current school (transfers), in the College Film Room list and the season picker
- Severity: medium
- Category: data
- Where: `/film?level=college` (list rows), prospect page season select, `GET /api/film/prospects`, `GET /api/prospects/{cy}/{id}/log` `seasons[].schools`
- Repro: `curl -s 'https://isuckatfantasy.io/api/film/prospects?per_page=24&page=3'` and compare with `/api/prospects/2027/<id>/log`.
- Expected vs actual:
  - Film list: "Raleek Brown · 2025 season · Texas" (his own 2025 log says Arizona State); "Quintrevion Wisner 2025 · Florida State"
    (log: Texas); "Hollywood Smothers 2025 · Texas" (log: NC State); "Eric Singleton Jr. 2025 · Florida" (log: Auburn).
  - Season select for a season with no schedule rows falls back to today's school: Wisner "2024 · Florida State",
    Singleton "2024 · Florida", Ahmad Hardy "2024 · Missouri" (the reel's own title says "Missouri & UL Monroe").
- Evidence: `fp*.json`, `logs/*_log.json`, `prof_desktop_wisner.txt`, `prof_desktop_single.txt`.
- Suspected source: `api/league_lab_api/college_log.py:406-412` (fallback to `player["school"]`) and the landing query (~line 600, uses the board school).
- Suggested fix direction: the landing should take the season's school from `prospects.game_log`; with no roster/box rows for a season, show no school rather than the current one.
- Confidence: confirmed

### PF-05 A milestone number in a title becomes a "2000 season" (college film facets, season picker, list)
- Severity: medium
- Category: data
- Where: `/film?level=college` → Performance season list contains 2000; Antwan Raymond's page season select has "2000 · Rutgers";
  `/film?level=college&season=2000`
- Repro: `curl -s 'https://isuckatfantasy.io/api/film?level=college&season=2000'` →
  `title: "Antwan Raymond | 2000 Career Rushing YDs | Rutgers Football"`, `season: 2000`, `published: 2026-09-26`,
  `match_reason: "no season, game or opponent words"`; facets `"seasons":[2026,2025,2024,2000]`.
- Expected vs actual: the clip belongs to 2026 (upload date); "2000" is a yardage milestone.
- Suspected source: `src/league_lab/film.py:381` `_YEAR = \b(20\d\d)\b` with no plausibility bound.
- Suggested fix direction: accept a title year only inside the athlete's possible playing seasons (seasons with game_log rows, or upload year ±1); else fall back to `college_season(published_at)`.
- Confidence: confirmed

### PF-06 Same prospect listed twice: an unranked board row and a ranked off-board `rk:` row
- Severity: medium
- Category: data
- Where: `/prospects?show=ranked`, `/prospects?mode=explore&q=lopez` / `q=messer`, the two profiles
- Repro: `/api/prospects` rows:
  `{"id":"4920227","name":"Gio Lopez","position":"QB","school":"Wake Forest","games":12,"rank_sf":null}` and
  `{"id":"rk:giovannilopez|QB","name":"Giovanni Lopez","school":"Wake Forest","rank_sf":67,"on_board":false}`;
  `{"id":"4914830","name":"Easton Messer","school":"Florida Atlantic","rank_sf":null}` and
  `{"id":"rk:eastonmesser|WR","school":"FIU","rank_1qb":88,"rank_sf":101}`.
- Expected vs actual: one row each. Today `/prospects/2027/4920227-gio-lopez` says "Unranked · no source" with a full
  12-game line, while `/prospects?player=rk:giovannilopez|QB` says "#67 … No college line in our files".
- Known/by design?: `src/league_lab/prospect_rankings.py` only auto-links on exact name+position+school; a nickname or
  `school_differs` waits for a manual link. So this is a pending-queue item, but it is live and user-visible.
- Suggested fix direction: link these two by hand (alias Gio/Giovanni; Messer FIU→FAU), and report `school_differs`/`unmatched` rows that have a same-surname same-position board row in the nightly summary.
- Confidence: confirmed (Lopez: same school, position); likely (Messer: same name/position, school differs)

### PF-07 `/rookies`: "103 of the 146 are free agents" contradicts "10 rostered in the league"
- Severity: medium
- Category: bug (wrong count)
- Where: `/rookies?league=1389709692405551104&team=2`
- Repro: `curl -s 'https://isuckatfantasy.io/api/rookies?league=1389709692405551104&team=2'` → `n_rookies 146, unmapped 33, rostered 10`.
- Expected vs actual: 146 − 10 = 136 are not rostered; the sentence says 103 because it counts only id-mapped rookies
  (113 − 10) but divides by all 146. The 33 unmapped rookies are neither.
- Suspected source: `web/src/routes/Rookies.svelte:42` (`x.mapped && rostered_by_roster_id === null`) and `:66` (`of the {d.n_rookies}`).
- Suggested fix direction: say "103 of the 113 we can match" (and "33 not matched to a Sleeper id"), or count unmapped as free agents.
- Confidence: confirmed

### PF-08 The 2026 NFL rookie class includes players who are still in college and are on the 2027 board
- Severity: medium
- Category: data
- Where: `/rookies`, `/dynasty/rookie-rankings/2026`
- Repro: `/api/rookies?league=ref:half` rows: `#72 Brendan Sorsby`, `#103 Conner Weigman`, `#110 Arch Manning`
  (`team: null, mapped: false`); the same players are 2027 prospects (`/api/prospects`: Arch Manning rank_sf 15,
  Sorsby rk row 55; Weigman in the 2027 snapshot).
- Expected vs actual: the page says "the 2026 class … after the NFL draft: this class as it stands today"; 35 of 146
  have no NFL team and some demonstrably did not enter the draft.
- Suggested fix direction: after the draft, drop (or mark "did not declare") feed rows with no team that match a row of the next class's board/rankings.
- Confidence: confirmed (the overlap); the cause is upstream (FantasyPros via DynastyProcess)

### PF-09 Unknown reference league returns HTTP 500 "Something broke on our side"
- Severity: medium
- Category: bug (API)
- Where: `GET /api/dynasty?league=ref:half_ppr`, `GET /api/rookies?league=ref:nope`
- Repro: `curl -si 'https://isuckatfantasy.io/api/dynasty?league=ref:nope'` → 500
  `{"error":"Something broke on our side. …","kind":"LeagueNotFound"}` (the free trade calculator answers the same input with 404 "Not a scoring we know.").
- Expected vs actual: 404 with a plain message; a 500 is logged as an outage and the page shows the generic failure card.
- Suspected source: `api/league_lab_api/dynasty.py:241`, `rookies.py:112` do not catch `LeagueNotFound` (cf. `freetrade.py:302`).
- Suggested fix direction: map `LeagueNotFound` to 404 in one exception handler.
- Confidence: confirmed

### PF-10 Film Room: unknown college player deep link renders a blank "Prospect" page
- Severity: low
- Category: bug (empty state)
- Where: `/film?level=college&player=2027:1` (any id not on the board), desktop and phone
- Expected vs actual: a "no such prospect" message with a way back; actual: heading "Prospect", a "Prospect page ›" link
  (to a 404 profile) and nothing else. `GET /api/prospects/2027/1/log` → 404.
- Evidence: `shots/film_desktop_colplayerbad.png`
- Suspected source: `web/src/routes/Film.svelte:593` (`collegeLog?.player.name ?? "Prospect"`, no error branch).
- Confidence: confirmed

### PF-11 A prospect whose only reel is old opens on an empty season
- Severity: low
- Category: bug (default view)
- Where: `/prospects/2027/5095360-eric-singleton-jr`
- Expected vs actual: page opens on "2024 season highlights · 2024 game log · Film for 0 of 0 games with stats · No games
  in this season's schedule." His 2026 (8 games) and 2025 (12 games, 2 with film) logs are one select away; the header
  buttons offer "2024 game log | 2025 game log" and no 2026 log. The rule "the featured reel's season" is documented
  (COLLEGE_FILM § 3 as built), but for a season with no schedule rows it lands on nothing. Same pattern for 14 prospects
  whose page opens on 2025 although 2026 is complete (Arch Manning, John Mateer, …) — by design, listed for awareness.
- Evidence: `prof_desktop_single.txt`, `shots/prof_desktop_single.png`
- Suggested fix direction: prefer the latest season with schedule rows for the log and keep the older reel as `older_reel`.
- Confidence: confirmed

### PF-12 Press conferences, news recaps and one-play clips are published as a player's "Individual cutup" game film
- Severity: low
- Category: data (classification)
- Where: `/film` NFL groups; `GET /api/player/00-0036264/film` (Jordan Love: 69 of 91 items are `section: game, coverage: other`)
- Examples: "Jordan Love on Green Bay's Week 16 Loss vs. Bears | I Thought We Could Have Played A Lot Better" (0:46, press
  conference), "Packers vs Dolphins Recap: Jordan Love Runs Wild!…", "Zero Flags on Jalen Carter's Blatant FACEMASK on
  C.J. Stroud…" — each listed as "Individual cutup · Uploader says: other" and counted in "N videos"/"games with film".
- Expected vs actual: interviews/recaps are not his film; at least they should not carry the "Individual cutup" label.
  Also the label "Uploader says: other" is not a sentence a visitor can read (the uploader said nothing).
- Suggested fix direction: classify titles with "on <team>'s Week N win/loss", "press conference", "recap", "reacts" as
  `other`/excluded; render coverage `other` as no coverage words.
- Confidence: confirmed (labels); judgment call on severity

### PF-13 Uncaught `TypeError: Cannot read properties of null (reading 'headshot_url')` when opening a prospect from the board
- Severity: low
- Category: bug (JS error)
- Where: `/prospects?mode=explore` → click the first row (desktop and phone); reproduced in 3 separate runs
- Actual: `pageerror` thrown from the `<img>` error handler of a board row's headshot after the row was torn down
  (`get url` in `Prospects-*.js`, called from `HTMLImageElement` onerror). The page keeps working. In this sandbox every
  ESPN headshot fails, so it always fires; in the wild it needs a missing headshot (common for FCS players) plus a quick click.
- Suspected source: `web/src/components/Headshot.svelte` onerror reading a prop of an unmounted parent
  (`web/src/routes/Prospects.svelte:291`, `components/prospects/ProspectProfile.svelte:285`).
- Suggested fix direction: guard the handler (`x?.headshot_url`) or capture the url in a local before the handler.
- Confidence: confirmed (in sandbox conditions)

### PF-14 Unknown paths under `/rookies/…` and `/player/<id>` without a league render the "Open your league" setup screen
- Severity: low
- Category: bug / content
- Where: `/rookies/2027` (HTTP 404, title "My Week · isuckatfantasy", body = league setup form) — compare `/dynasty/foo`
  which renders "Not found". `/trade-calc` and `/player/00-0036264` with no league also land on the setup form with the
  page title "Trade Calculator" / the player's route, although `/trade-calc?league=ref:half` and
  `/player/<id>?league=ref:half` work for a visitor.
- Evidence: `shots/desktop_pub_rookies_2027.png`, `shots/desktop_tradecalc.png`, `shots/pl_desktop_tabfilm.png`
- Suggested fix direction: 404 view for unknown paths; default league-less visitors to the reference league on these two screens (as `/dynasty`, `/rookies`, `/film` do).
- Confidence: confirmed

### PF-15 `/prospects?class=<year>` accepts any year 2020–2100 and shows internal wording
- Severity: low
- Category: content/inconsistency
- Where: `/prospects?class=2026`, `?class=2028`, `/prospects/2026/…`
- Actual: h1 "2026 Rookie Big Board", sub-nav chip still "2027 Draft Class", text "Our board for the 2026 class has no
  rows yet: the seed has not been written." / "The college statistics for this class have not been loaded yet."
  (developer wording; 2026 is a past class that will never be seeded).
- Evidence: `shots/pb__prospects_class_2026.png`
- Suggested fix direction: limit to `classes[]` from the API and fall back to the current class; reword.
- Confidence: confirmed

### PF-16 Small wording / formatting defects on prospect and film screens
- Severity: low
- Category: content
- Items (all seen on production):
  - "91 rush yds, 0 TD, **1 catches** in 5 games" (Ahmad Hardy page; `ProspectProfile.svelte:87-88` has no singular).
  - Season totals → RECEIVING shows Catches / Yards / Yards per catch / Yards per game but **no TD**, although the card above says "20 TD · from box scores" (Jeremiah Smith, `?prod=totals`).
  - Big Board row "94 rec · 1,582 yds" vs his page "1,572 yds" (see PF-01).
  - Film Room: "2026 · 2026 multi-game reel" (year twice); game date printed raw "2026-12-25" beside "Week 16 vs CHI".
  - `/film?season=2026&week=99` shows the raw API message "week is 0 to 30" in a red card with a "Week 99" option selected.
  - `rankings.disclosure` says "Individual rankings are attributed to their respective sources" while every source is hidden (`shown: false`).
  - Public ranking tables have a "Tier" column that is "—" on every row.
- Confidence: confirmed

### PF-17 "← 2027 Rookie Big Board" on a directly-opened profile replaces the history entry
- Severity: low
- Category: bug (navigation)
- Where: open `/prospects/2027/5079720-jeremiah-smith` directly, click "← 2027 Rookie Big Board", press Back
- Expected vs actual: Back returns to the profile; actual: it goes to whatever was before the profile (or leaves the site for a visitor who arrived from search).
- Suspected source: `web/src/routes/Prospects.svelte:318` `back(...)`.
- Confidence: confirmed (t4.js step C/C2, both devices)

### PF-18 College landing fires two unused `groups` requests
- Severity: low
- Category: perf
- Where: `/film?level=college` — besides `/api/film/prospects` the page requests `/api/film/groups?level=college&per_page=20`
  and `/api/film/groups?level=college&player=<first>&per_page=50`, whose results are not shown on the landing.
- Confidence: confirmed (network log in t10.js output)

---

## Unverified leads
- **Consensus `score`/`n`/`of` in the payload.** Hidden providers' own ranks are NOT in the JSON (`rk.src: {}`, `rk.nfl: null`
  on all 127 ranked rows; `?source=draftsharks` and `?compare=1` fall back to the consensus). But each row carries the
  mean `score` with `n`/`of`; for a player ranked by one source (e.g. Michael Hawkins Jr. `{"rank":54,"score":45.75,"n":1,"of":4}`)
  that source's (capped) rank can be solved from the documented method (4×45.75 − 51 − 49 − 51 = 32). The terms doc
  hides the spread "because it reveals individual ranks"; whether `score` should be hidden too is the owner's call.
  Also: the repository CSV `config/prospect_rankings/2027_2026-12-17.csv` holds every provider's rank (HANDOFF notes the repo is public).
- **Pick prices in December 2026 still lead with "2026 Pick 1.01 … 6,181"** (`/dynasty?view=picks`, `/dynasty/draft-picks`:
  60 of 85 valued picks are 2026 slots) although the 2026 rookie drafts are past and `/rookies` calls 2026 "after the NFL
  draft". It is what the feed's file says (scrape 25 Dec 2026); I could not check upstream. Looks stale to a reader.
- **Game log tab → film actions and "Watch film" on Overview** of the player pane: the Film tab and deep links work
  (below), but I did not manage to drive the per-row film action in the Game log tab or find a "Watch film" button on the
  Overview with the reference league; not confirmed either way.
- **League scopes in the Film Room** (My team / Free agents / My opponent): only reachable with a real league and team in
  local storage; with `?scope=my_team` and no league it silently shows all players. Not tested with a league.
- Explorer `sort=cmp_pct` / `ypa` has no minimum-attempts floor (3-for-3 passers lead at 100%). Design choice?
- Phone top bar: the scoring pill is truncated to "H.." at 393 px (seen on every page; probably another agent's scope).
- "Sophomores … if redshirted" marks e.g. Julian Sayin and Drew Mestemaker; roster-file limitation, documented.

## Covered and found clean
- **Processing order on /prospects** (source over the class → filters → scope): verified in code
  (`Prospects.svelte` `boardRanked`/`boardRows`) and on the page for 21 URL states: position/level/eligibility/film/search
  filters keep the overall rank (QB filter in Superflex shows 3, 5, 7, 15 …; in 1QB 14, 16, 22, 26 …), Top 25/50/All ranked,
  `dir=desc`, 1QB/Superflex switch, combined filters; heading counts always equal the rows shown (50/12/8/2/118/99/25/10/3/0).
  Consensus ranks are a gapless 1–99 (1QB) and 1–118 (Superflex) with no duplicates.
- Explorer: every sort key, direction toggle, invalid sort fallback, `n=` paging and "Show 50 more", position-specific columns,
  "Showing 50 of N" counts, off-board rows show "—" not 0.
- Empty states on the board ("No ranked prospect matches …" with reset links), ISAF Scouting Board absent (n_ranked 0) and
  `?mode=scouting` falls back to the Big Board.
- Deep links + reload on board/explorer/profile/`?player=rk:`; filters replace state (no history spam); Back from a
  profile returns to the same board state; `rk:` rows open on `?player=` and survive reload.
- Slugs: wrong or missing slug → 200 with the right player and a canonical to the correct slug; unknown id / wrong class /
  extra path → 404 + `noindex`.
- No duplicate athlete ids in the class (1,973 rows); the four same-name pairs other than PF-06 are different people at different schools.
  Heights 66–80 in, 9 null; weights plausible.
- College game logs (57 prospects, 176 log files): every lead/source clip's title names the right opponent; published
  date never precedes the game; item game_date = row date = America/New_York date of kickoff (incl. the 01:00Z Jan 2
  Rose Bowl → Jan 1); no clip attached to two player-games; condensed games sit only under "Condensed game" and are not
  counted in `games_with_film`; counts (`games_with_film`, `games_with_stats`) match the rows; "No stat line" rows carry
  null stats (never zeros), 171 such rows; upcoming bowls show "Upcoming".
- Board film counts vs profile (`film` = items; `film_games` = sum over seasons).
- Profile film UI: one iframe, re-created per pick; picking a game adds one history entry and Back returns; picking
  another upload/reel changes in place; season switch, "With film (n)", condensed game, reload and Back/Forward all
  restore state; phone uses a full-screen sheet that Back closes. With YouTube unreachable the frame is black, with the
  title, credit and "Watch on YouTube" present; nothing hangs.
- NFL Film Room: 300 groups sampled — player name in every title (one accent difference), no week mismatches, no video on
  two players; filters (week, all weeks, position, type, coverage, q, season, phase, player) and their counts; Load more;
  group pick/Back/reload; no horizontal overflow on phone.
- `?tab=film` on `/player/<gsis>` (listed as open in HANDOFF): works on production with a league in the URL — the film
  is on the first screen and `&vs=&v=` selects the upload, on the page and in the pane, after reload too; an invalid
  `vs`/`v` is dropped silently.
- `/dynasty` (values 1QB/Superflex, positions, pick prices), `/dynasty/rankings/1qb|superflex`, `/dynasty/draft-picks`,
  `/rookies` position filter and Who filter: ranks gapless, values monotonic, no duplicates, SSR matches app (except PF-03).
- Free trade calculator with a 2026 rookie: verdict + dynasty price returned; same player both sides → 400; bad id → 400.
  Draft picks are out of scope there by design (`freetrade.py` docstring).
- API error handling: bad level/season/game id → 400/422; unknown prospect film → `available:false`; `/api/prospects`
  is gzip (175 kB on the wire for 1.7 MB JSON).
