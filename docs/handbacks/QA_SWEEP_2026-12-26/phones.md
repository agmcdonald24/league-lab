# FINDINGS — agent "phones" (phone profiles, public routes) — 2026-12-26

Target: https://isuckatfantasy.io (HEAD d1f72c9). Playwright/Chromium with device descriptors
iPhone SE (320x568), iPhone 15 Pro (393x659), Pixel 7 (412), Galaxy S9+ (320 CSS px in Playwright), iPhone 15 Pro Max
landscape (932x430 → tested 852x393 too), plus a 320/360/375/390/412/430 width ladder for the header.
All paths below are under /tmp/claude-0/s/658912988716/scratchpad/qa/phones/ (scripts: sweep.js, ix1..ix8.js;
per-device sweep results: sweep_<device>.json; screenshots: shots/<device>/, ix/).
Third-party hosts (YouTube, nfl.com / espncdn headshots) are blocked in the sandbox: black film embeds and
placeholder avatars in the screenshots are NOT findings.

---

### PH-01 Sitemap / shared deep links open the "Open your league" setup screen for a first-time visitor
- Severity: high
- Category: bug (seo / navigation)
- Where: `/players`, `/trade-calc`, `/player/<gsis>` (595 of these are in sitemap.xml), `/about`, `/record`, `/compare`,
  `/trends`, `/receivers`, `/watchlist` — any phone (not viewport-specific), fresh browser profile (no `ll.league` in
  localStorage, no `?league=`).
- Repro: fresh context → open `https://isuckatfantasy.io/player/00-0034857` (or `/players`, `/trade-calc`, `/about`).
- Expected vs actual: the server HTML and `<title>` are the real page ("Josh Allen Stats & Fantasy Profile (QB, BUF)"),
  robots.txt allows them and sitemap.xml lists `/players`, `/trade-calc` and every `/player/<id>`; but once the SPA
  boots the visitor sees only the league-setup form ("Open your league … Sleeper / MyFantasyLeague / ESPN / Yahoo",
  with a "‹ Home" link) — body text is the same 691 characters on every one of these routes. The same pages work
  when `?league=ref%3Ahalf` is added. `/rankings`, `/matchups`, `/dfs`, `/dynasty`, `/rookies`, `/prospects`, `/film`
  already self-redirect to the reference league, so this is an omission, not a design.
- Evidence: shots/iPhone_SE/_players.png, shots/iPhone_SE/_about.png, shots/iPhone_15_Pro/_player_00_0034857.png;
  sweep_*.json (`len=691` rows on all 5 devices).
- Suspected source: web/src/App.svelte:113-114 (`PUBLIC_DOORS` / `openDoor`), :154-166 (the three effects that add
  `REF_DEFAULT` only for dfs / matchups / rankings), :297 (`!league && !openDoor` → LeaguesPage).
- Suggested fix direction: treat `player`, `players`, `receivers`, `compare`, `trends`, `trade-calc`, `about` like
  rankings/matchups (set `league=REF_DEFAULT` when none is known), or add them to `PUBLIC_DOORS`. `/about` in particular
  should never need a league.
- Confidence: confirmed

### PH-02 "[object Object] scoring" in the film box-score note (player page and Film Room)
- Severity: medium
- Category: bug
- Where: `/player/<gsis>?league=ref%3Ahalf` (film block under the embed) and `/film` when a game's film is open
  (seen on /film in landscape, where the first card auto-opens). All phones.
- Repro: open `https://isuckatfantasy.io/player/00-0034857?league=ref%3Ahalf`, scroll to the box score under the film.
- Expected vs actual: "…Season average over 15 games (this one included), 2026; points in Half PPR scoring." Actual:
  "…2026; points in [object Object] scoring. — means unavailable."
- Evidence: ix/z_SE_15_object_object.png; sweep_*.json `bad` entries for the three player routes on all five devices
  and `/film` on the landscape profile.
- Suspected source: api/league_lab_api/film_line.py:145-163 and :204 return `scoring` as a dict
  (`{"league","name","reference"}`); web/src/components/film/FilmGameLine.svelte:62 (`line?.scoring ?? scoring`) and
  :96-97 interpolate it as a string; the type in web/src/lib/api.ts (~:5103) says `scoring: string | null`.
- Suggested fix direction: use `line.scoring?.name` (or make the API return the label string) and fix the TS type; add
  an e2e assertion that the note never contains "[object".
- Confidence: confirmed

### PH-03 Phone header: scoring picker is blank / "H.." and "Open your league" covers the search button at 320 px
- Severity: medium
- Category: ui/responsive
- Where: the top bar on every screen while browsing without a league. Blank picker at 320–375 px wide; "H.." at
  390–393 px (iPhone 15 Pro); overlap at 320 px (iPhone SE, and Galaxy S9+ which is 320 CSS px).
- Repro: open `/home` at 320 px. Measured (ix8.js): at 320 px `ref-button` is x 56–82 with a 0 px label, `ref-open`
  ("Open your league") is x 90–234, `search-open` is x 208–252 → 26 px overlap; `elementFromPoint` across the search
  button returns `ref-open` for the left 4 of 7 sample points, so a tap on the left half of the magnifier goes to
  /leagues. Label width of `ref-short` by viewport: 320→0, 360→0, 375→1, 390→16 ("H.."), 412→38, 430→56 px.
- Expected vs actual: a readable scoring label ("Half PPR" / "Half") and non-overlapping controls; actual: an empty
  bordered box with a chevron, and the green button drawn over the search icon.
- Evidence: shots/iPhone_SE/root.png, shots/iPhone_15_Pro/root.png (inside shots/c15_2.png), ix/hdr_360.png.
- Suspected source: web/src/components/scoring/ScoringPicker.svelte:40-58 (picker button is `min-w-0 shrink`, the CTA is
  `shrink-0 whitespace-nowrap`), inside web/src/components/TopBar.svelte:~370 (`order-3 flex min-w-0 flex-1`).
- Suggested fix direction: under ~430 px shorten the CTA ("Open league" / icon) or move it out of the bar, give the
  picker a min-width that fits `refShort`, and let the row never overlap (`overflow-hidden` on the flex child at least).
- Confidence: confirmed

### PH-04 `/dynasty/rookie-rankings`: crawlers get the 2027 class, the app shows the 2026 class
- Severity: medium
- Category: content/inconsistency (seo)
- Where: https://isuckatfantasy.io/dynasty/rookie-rankings (all devices)
- Repro: `curl -s https://isuckatfantasy.io/dynasty/rookie-rankings | grep -o '<title>[^<]*\|<h1>[^<]*\|rel="canonical" href="[^"]*'`
  → title "2027 Dynasty Rookie Rankings — 1QB & Superflex", h1 "2027 dynasty rookie rankings", canonical
  `/dynasty/rookie-rankings/2027`. Open the same URL in a browser → the Rookies screen "Rookie rankings: the 2026
  class — 146 rookies … FantasyPros's ranks" (identical to `/rookies`, whose server HTML says 2026).
- Expected vs actual: the server-rendered page and the hydrated screen should be the same class; the tab title keeps
  saying 2027 while the visible page is 2026.
- Evidence: sweep_iPhone_SE.json rows `/dynasty/rookie-rankings` (title 2027, text length 3462 = `/rookies`),
  shots/iPhone_SE/_dynasty_rookie_rankings.png.
- Suspected source: web/src/lib/router.svelte.ts:107 (`/dynasty/rookie-rankings` → Rookies screen, no class) vs
  api/league_lab_api/public/dynasty_pages.py:12 ("Aliases … answer the current class's page") — the two sides disagree
  on what "current class" is.
- Suggested fix direction: make the alias resolve to one class on both sides (either the SPA opens the public page for
  the class the server chose, or the server alias serves the 2026 page).
- Confidence: confirmed

### PH-05 Dynasty values: position rank label is a rounded average, so the #1 asset reads "WR2" and nobody is WR1/RB1
- Severity: medium
- Category: data
- Where: `/dynasty`, `/dynasty/rankings/1qb`, `/dynasty/rankings/superflex` (all devices)
- Repro: open `/dynasty`. Row 1 Jaxon Smith-Njigba "WR2", row 2 Ja'Marr Chase "WR2", Bijan Robinson "RB2" and Jahmyr
  Gibbs "RB2", three different "WR11", Garrett Wilson "WR22" listed above Nico Collins "WR16". API
  `GET /api/dynasty?league=ref%3Ahalf` shows why: `ecr_pos` is a mean rank (1.8, 2.2, 1.6, 1.6 …) and the page rounds it.
- Expected vs actual: a positional rank (WR1, WR2, RB1 …) with no duplicates, or a label that says it is an average.
- Evidence: ix/g7.png (from ix/m_iPhoneSE_09_dyn.png); API excerpt `'name': 'Jaxon Smith-Njigba' … 'ecr_pos': 1.8`,
  `"Ja'Marr Chase" … 'ecr_pos': 2.2`, `'Bijan Robinson' … 1.6`, `'Jahmyr Gibbs' … 1.6`.
- Suspected source: web/src/routes/Dynasty.svelte:145 (`{x.position}{Math.round(x.ecr_pos)}`).
- Suggested fix direction: compute the ordinal within position from the sorted list (or from `ecr_pos` order), or show
  the average as "avg rank 1.8" rather than as a position rank.
- Confidence: confirmed

### PH-06 Receivers' role cards: the surname is broken mid-word or hidden under the avatar on phones
- Severity: medium
- Category: ui/responsive
- Where: `/receivers?view=cards&league=ref%3Ahalf` — iPhone 15 Pro (393) and iPhone SE (320)
- Repro: open the URL; look at the first card (Jaxon Smith-Njigba).
- Expected vs actual: readable name. At 393 px the surname renders as "SMI / TH- / NJI / GB / A" (five lines, broken
  inside the word); at 320 px the avatar circle sits on top of the name so only "S", "M" are visible.
- Evidence: shots/c15_0.png (3rd panel), shots/cse_r0.png (2nd panel).
- Suspected source: the role-card component used by web/src/routes/Receivers.svelte (big stat + name + absolute avatar
  in one row).
- Suggested fix direction: stack the name under the stat on narrow widths, reduce the display size, and never use
  `break-all` on names; keep the avatar out of the text flow.
- Confidence: confirmed

### PH-07 Unknown URL shows the league-setup screen (tab title "My Week"), not a "not found" page
- Severity: medium
- Category: bug
- Where: any unknown path, e.g. `/this-is-nonsense-xyz`; also `/player/not-a-player` (which additionally answers
  HTTP 200). All devices.
- Repro: open `https://isuckatfantasy.io/this-is-nonsense-xyz` in a fresh profile → HTTP 404 (good) but the screen is
  "Open your league" with `document.title` "My Week · isuckatfantasy". `curl -s -o /dev/null -w '%{http_code}'
  https://isuckatfantasy.io/player/not-a-player` → 200 (soft 404; with a league the app says "No player with id …").
- Expected vs actual: a "No page at that address" card like the one `/nfl/2019/qb` and `/blog/no-such-post` already
  show (those are handled well).
- Evidence: ix/z_SE_16_404.png, shots/iPhone_SE/_this_is_nonsense_xyz.png, ix/g9.png (good examples, panels 3–5).
- Suspected source: web/src/lib/router.svelte.ts:126 (`NAMED[path] ?? canon?.name ?? "week"` — every unknown path is
  My Week); api/league_lab_api/public/spa.py:17 (`^/player/[^/]+$` answers 200 without checking the id).
- Suggested fix direction: add a `notfound` route name for unmatched paths and render the existing not-found card;
  have the server 404 `/player/<id>` when the id is not a known player.
- Confidence: confirmed

### PH-08 Public stat tables on phones show only Rank / Player / Team; all the stats are off-screen with no cue
- Severity: medium
- Category: ui/responsive
- Where: `/nfl/2026/qb` (and the other `/nfl/<season>/<pos>` pages), `/dynasty/rookie-rankings/2027/superflex`,
  `/research/college-production-vs-draft-capital` — iPhone SE; same on 393 px.
- Repro: open `/nfl/2026/qb` on a phone. The table is 1132 px wide in a 286 px scroller (`overflow-x:auto`), research
  tables 1027–1077 px, rookie rankings 937 px.
- Expected vs actual: it does scroll sideways, but the first screenful shows no statistic at all, there is no sticky
  name column (names scroll away as soon as a stat is visible) and no fade/hint that more columns exist. (The SPA's own
  Stats and Prospect Explorer tables do have a sticky player column.)
- Evidence: ix/s9.png (from ix/z_SE_11_nfl_qb.png); measured widths in the ix7.js output.
- Suspected source: api/league_lab_api/public/markup.py / nfl_pages.py table markup + the public-page CSS.
- Suggested fix direction: sticky first (player) column, put the headline stat (PPR pts, pts/g) right after the name,
  and add a scroll shadow.
- Confidence: confirmed

### PH-09 Trade calculator on a phone: after the first player is added, the inputs are pushed two screens down
- Severity: low
- Category: ui/responsive
- Where: `/trade-calc?league=ref%3Ahalf`, iPhone SE (also 393 px)
- Repro: type "gibbs" in "You give", pick Jahmyr Gibbs. The verdict card, the beta note and the "A trade's five
  questions, without a league" card are inserted above the two side cards; "You get" is now ~2,000 px down the page.
  With only one side filled the page also prints a comparison: "YOU GET 0" and "The dynasty market says you give more.
  You give 9,184, you get 0".
- Expected vs actual: the inputs stay reachable while building the trade, and no give/get verdict (or a 0 for the
  empty side) before both sides have a player (project rule: unknown is not zero).
- Evidence: ix/g5.png, ix/g5b.png (from ix/m_iPhoneSE_03_tc_result.png). Also a typo in the intro: "Values are for in
  a 12-team Half PPR league" (shots/c15_1.png, 2nd panel).
- Suspected source: web/src/components/scoring/FreeTrade.svelte (card order; `ft-dynasty` shown with one side empty).
- Suggested fix direction: on phones keep the side cards first (results below), and hold the dynasty sentence and the
  "YOU GET 0" bar until both sides have an asset.
- Confidence: confirmed

### PH-10 Landscape phone: the ⋯ menu runs off the bottom of the screen and cannot scroll
- Severity: low
- Category: ui/responsive
- Where: any screen, phone landscape (852x393 / 932x430)
- Repro: rotate to landscape, tap ⋯. Menu bottom is at y=498 in a 393 px viewport (`overflow: hidden`,
  scrollHeight = clientHeight = 440): "Public research" is cut, "NFL stats" and "DFS" are below the fold; the menu is
  drawn over the bottom tab bar. They are reachable only by scrolling the page behind it (not possible on short pages).
- Evidence: ix/land_menu.png (in ix/g10.png, top-left); metrics in the ix8.js output.
- Suspected source: web/src/components/TopBar.svelte (`overflow-menu`).
- Suggested fix direction: `max-height: calc(100dvh - bar - tabbar); overflow-y: auto` on the menu.
- Confidence: confirmed
- Related, same root (no finding of its own): in landscape the fixed bottom tab bar takes ~65 of 393 px, and with the
  top bar and research strip only ~1/3 of the first screen is content (shots/land_0.png).

### PH-11 Small-phone truncation that removes the information itself
- Severity: low
- Category: ui/responsive
- Where / what (iPhone SE 320 px unless noted):
  - Research strip: the current tool's name is clipped with no ellipsis — "Player Mat", "Dynasty Va", "2027 Draft",
    "NFL Rookie", "Player Stat" (shots/iPhone_SE/_matchups.png, _dynasty.png, shots/contact_se_3.png).
  - `/leagues`: "MyFantasyLeague" overflows its button edge to edge; the username / league-id field is ~95 px wide and
    shows "Username o" / "League link o" (shots/iPhone_SE/_about.png, ix/s8.png).
  - `/dfs`: rows show "Jahmyr Gi…", "vs NYG (17th-…" — the opponent rank sentence is cut before the number means
    anything, and the team is dropped for everyone but short names (ix/s6.png).
  - `/compare`: picker placeholders "Choose a pla"; week ruler labels run together "9 10111213141516" (ix/g6.png).
  - `/matchups`: status cut to "Questionabl…" (ix/s5.png).
- Suggested fix direction: allow two lines or shorter copy under 360 px; `text-overflow: ellipsis` where clipping stays.
- Confidence: confirmed

### PH-12 Reference-league copy says "This league" / exposes the house league's name
- Severity: low
- Category: content/inconsistency
- Where: `/trends?league=ref%3Ahalf` ("2026 regular season, weeks 1–16 · This league scoring"), `/ros?league=ref%3Ahalf`
  (eyebrow "REST OF SEASON · THIS LEAGUE", "Weeks 16–17 in This league scoring"), `/about?league=ref%3Ahalf` (eyebrow
  "ABOUT / THIS LEAGUE"; "this season: League of Scrubs, weeks 1–15"), `/dynasty` (h1 "Half PPR: dynasty values").
- Expected vs actual: "Half PPR scoring" as Rankings and the home page say; a visitor without a league has no
  "this league".
- Evidence: shots/c15_1.png (1st panel), shots/c15_2.png (1st panel), shots/c15_0.png (1st panel), ix/g7.png.
- Suspected source: web/src/lib/leagues.ts:50 (`names[current] ?? "This league"`), web/src/routes/About.svelte:28/88;
  Waivers/Trades already special-case the string (routes/Waivers.svelte:48).
- Suggested fix direction: use `refScoringLabel(league)` whenever `isRef(league)`.
- Confidence: confirmed
- Also on `/receivers?view=cards`: missing space "…average 29%).Rising: Jakobi Meyers" (web/src/routes/Receivers.svelte:82).

### PH-13 Same prospect, two different season totals (Explorer vs his own page)
- Severity: low
- Category: data
- Where: `/prospects?mode=explore` vs `/prospects/2027/5079720-jeremiah-smith`
- Repro: Explorer row Jeremiah Smith: G 12, REC 94, REC YDS 1,582. His page: "94 catches, 1,572 yds, 20 TD in 12
  games · from box scores".
- Expected vs actual: one number. docs/HANDOFF.md (DY-11 traps) says the board seed's play-file totals are off and to
  "show box-score totals" — the Explorer still shows the seed's.
- Evidence: ix/g8.png (2nd panel), ix/s3.png.
- Suggested fix direction: feed the Explorer's production columns from the same box-score totals as the prospect page.
- Confidence: likely (only one prospect compared)

---

## Unverified leads
- Player search pool contains long-retired / teamless players and sorts alphabetically: "allen" → first hit "Allen
  Hurns · WR · MIA" (card says "not in this season's player pool"), Josh Allen is 7th; "chase" lists Chase Coffman,
  Chase Claypool, Chase Allen "· no team" (`GET /api/search?league=ref%3Ahalf&q=chase`; one has `gsis_id: null`).
  May be intended (Sleeper's full list); ranking by relevance/active would help. ix/g2.png, ix/g5b.png.
- `/api/recap?league=ref%3Ahalf` answers 404 (console error) although the screen degrades cleanly to "Open your league
  to see this" — `recap` is not in `NEEDS_LEAGUE` (web/src/lib/refleague.ts:105), so the request is made at all.
- Film Room cards say "Week 16 vs DEN" for an away game (Rankings says "BUF at DEN") — "vs" may be used for every
  opponent. ix/s4.png.
- `/leagues` with an unknown Sleeper username: API 404 is expected; I did not capture where the error text lands on a
  320 px screen (the first viewport after submit showed no message) — check it is scrolled into view.
- `/matchups` renders every WR card at once (page height 29,404 px on iPhone SE, 158 players): possible scroll/perf
  cost on low-end phones; not measured.
- `/nfl` and `/research` public pages do not light the "Research" tab in the bottom bar although the ⋯ menu files them
  under research.
- Public `/nfl/...` pages say "full-PPR" (Josh Allen 23.6/g) while Stats shows 24.5/g in Half PPR for the same QB; the
  gap is consistent with −2 vs −1 per interception, i.e. two scoring systems side by side with no note. Not checked in
  source.

## Covered and found clean
- No document-level horizontal overflow on any of 63 routes × 5 phone profiles (scrollWidth == innerWidth everywhere).
- No uncaught JS errors (pageerror) on any route; the only 4xx were the deliberate 404 probes and `/api/recap` (above).
- No raw "undefined" / "NaN" / "null" / "Infinity" in visible text on any swept route (only PH-02's "[object Object]").
- Unavailable metrics render as "—" / "unavailable", not 0, where I looked: Stats value column, film box-score
  "Expected points —", pane "Week 16 · no projection", prospect game log "—" for no film (only PH-09's empty side).
- ⋯ menu, scoring panel, Research chooser, search box (open, results, cancel, no-result, HTML-ish input rendered as
  text), player pane (open, tabs, close, Back closes it, Forward/reload reopens it) — iPhone 15 Pro portrait.
- Query-string state survives reload: Rankings (position, period, q), Stats (position, sort, dir), Compare (mode, a,
  b), Trade calc (give), Dynasty (flavour, view), Prospects (mode, format, n), Film (season, week), DFS (site).
- Rotation portrait → landscape → portrait on Stats keeps URL state and layout (no overflow either way).
- Dark colour scheme: renders correctly (home, Stats, pane, chooser); theme-color meta has light and dark values.
- Stats table: sticky player column, sideways scroll, column sort, Show all, view info panel. Prospect Explorer table:
  scrolls sideways with sticky player column. Rankings list, tiers, search, pagination text.
- Prospects: Big Board, Explorer, filters panel, 1QB/Superflex, search, a prospect page (header, production, game log,
  film list), Back restores the list and scroll; unknown prospect id → "That prospect is not in the 2027 class".
- Blog list, two articles, missing post ("No post at that address"), `/account` (signed out), `/watchlist` and
  `/waivers` invite card on the reference league, `/leagues` platform switch (Sleeper / MFL / ESPN / Yahoo).
- Public families `/nfl`, `/nfl/<season>/<pos>`, `/research`, both research articles, `/dynasty/rankings/*`,
  `/dynasty/draft-picks`, `/dynasty/rookie-rankings/<class>[/format]`, `/prospects/2027`: load, no overflow, breadcrumbs
  fine; unknown `/nfl/2019/qb` → proper 404 card.
- Not covered (out of scope or blocked): league-connected screens, tablets/desktop, real film playback (YouTube
  blocked in sandbox), passkey flows, WebKit/Firefox engines (Chromium only).
