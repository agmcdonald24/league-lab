# FINDINGS — agent `seo-links` (server-rendered public surface, link integrity, assets, perf basics)

Target: https://isuckatfantasy.io, 2026-12-26, repo HEAD d1f72c9. Read-only; ~2 req/s.
Evidence lives beside this file: `crawl1.jsonl` (207 URLs: every non-entity sitemap URL + 85 players + 45 prospects +
41 alias/private/404 probes), `crawl2.jsonl` (243 internal links found on those pages and in the hydrated SPA),
`pw-desktop.jsonl` / `pw-phone.jsonl` (42 URLs, JS off vs JS on, 1366x850 and Pixel 7), `shots/`, `sitemap.xml`.
All 450 crawled URLs that should answer 200 did; no broken internal link was found.

---

### SL-01 Player profile pages (595 sitemap URLs) are replaced by the "Open your league" setup screen once JS runs
- Severity: high
- Category: seo / bug
- Where: every `/player/<gsis id>` opened directly by a visitor with no league remembered (any search visitor, and
  Googlebot's renderer). Desktop 1366x850 and Pixel 7.
- Repro: fresh browser profile → open `https://isuckatfantasy.io/player/00-0038997`.
- Expected vs actual: the server HTML is a full profile (h1 "Josh Downs — WR, KC", season table, 2024–2026 stats).
  After the app mounts the page shows h1 "Open your league" and the platform picker; none of the player's numbers
  remain. The `<title>` stays "Josh Downs Stats & Fantasy Profile (WR, KC) | isuckatfantasy" and the canonical stays
  self-referencing and indexable, so the rendered page a search engine sees is a login-style wall under a player
  title, identical across 595 URLs. docs/SEO.md §2 promises "Visitors and crawlers get the same information".
  Clicking a player inside the app (e.g. from `/nfl/2026/wr`) is fine: it opens the pane (`?pane=...`). Only the
  direct landing is walled.
- Evidence: `shots/desktop-post-_player_00-0038997.png`, `shots/desktop-pre-_player_00-0038997.png`;
  `pw-desktop.jsonl` (pre h1 `Josh Downs — WR, KC`, post h1 `Open your league`); throttled-phone run `perf.js` gives
  the same h1.
- Suspected source: `web/src/App.svelte:113-114` (`PUBLIC_DOORS` / `openDoor` does not include `player`) and the
  branch `{:else if r.name === "leagues" || (!league && !openDoor)}` (~line 295) that renders `LeaguesPage`.
- Suggested fix direction: treat `player` as an open door without a league (frame on `REF_DEFAULT`, as `/rankings`,
  `/matchups` and `/dfs` already do), or have the app keep the captured server page for `/player/<id>` when no league
  is set.
- Confidence: confirmed

### SL-02 `/players`, `/trade-calc`, `/about`, `/trends`, `/compare`, `/receivers` are indexable (two are in the sitemap) but show only the setup wall without a league
- Severity: medium
- Category: seo / bug
- Where: the six URLs above, no league remembered, desktop + phone.
- Repro: fresh profile → open each URL. `curl` each for the head.
- Expected vs actual: all answer 200, self-canonical, no noindex, **empty `#app`** in raw HTML; with JS every one
  renders h1 "Open your league" (same body as `/leagues`). `/players` and `/trade-calc` are listed in
  `sitemap.xml`; the site's own meta description says "Browse every player's numbers without a league", and the
  server pages' footer links `/about` as "How the numbers are made" — a no-JS reader gets a blank page, a JS reader
  the setup wall. `/about`, `/trends`, `/compare`, `/receivers`, `/film` also all carry the bare title
  "isuckatfantasy" and the home page's description in raw HTML (5 duplicate titles/descriptions; `seo_check.py`
  would flag them if they were sampled).
- Evidence: `pw-desktop.jsonl` rows for those URLs (post h1 `Open your league`); `crawl1.jsonl` (title
  `isuckatfantasy`, text length 0).
- Suspected source: same branch as SL-01 (`web/src/App.svelte` `openDoor`); head: `api/league_lab_api/public/routes.py`
  `default_shell` (canonical only, no own title/description); `api/league_lab_api/blog.py:385` `SITEMAP_PATHS`.
- Suggested fix direction: open these on the reference league like `/rankings`, or mark them noindex and drop them
  from the sitemap; give each public screen its own title/description in the shell.
- Confidence: confirmed

### SL-03 Soft 404: any `/player/<anything>` answers 200, indexable, self-canonical
- Severity: medium
- Category: seo
- Where: `https://isuckatfantasy.io/player/doesnotexist`, `/player/00-9999999`
- Repro: `curl -s -D - https://isuckatfantasy.io/player/doesnotexist | grep -iE 'HTTP/2|canonical|robots'`
- Expected vs actual: expected 404 + noindex (as `/prospects/2027/999999-x`, `/dynasty/nope`, `/nfl/nope`,
  `/research/nope` correctly do). Actual: `HTTP/2 200`, `<link rel="canonical" href=".../player/doesnotexist">`, no
  robots meta, title "isuckatfantasy", empty body; with JS the setup wall.
- Evidence: `crawl1.jsonl` row `/player/doesnotexist`; second request above gave the same.
- Suspected source: `api/league_lab_api/public/spa.py:16` (`PATTERNS` `^/player/[^/]+$` counts as a known app path);
  `nfl_pages.resolve` returns None instead of raising `PageNotFound` for an id that is no player at all.
- Suggested fix direction: 404 when the id is not a known gsis id (id map / IP-5 card lookup); at least noindex the
  shell when neither a public page nor a held card exists.
- Confidence: confirmed

### SL-04 Server pages link to ~1 in 4 `/player/<id>` URLs that have no server page: blank, generic-title, indexable
- Severity: medium
- Category: seo
- Where: links from `/dynasty/rookie-rankings/2026` (+`/1qb`, `/superflex`), prospect comparison lists
  (`/prospects/2027/<id>`), dynasty rankings. 27 of 120 sampled linked player URLs.
- Repro: `curl -s https://isuckatfantasy.io/player/00-0041550 | grep -E '<title|canonical|id="app"'`
  (linked from `/dynasty/rookie-rankings/2026`); also `/player/00-0036946` (linked from
  `/prospects/2027/4685401-josh-hoover`).
- Expected vs actual: a crawlable link should lead to content or not be a link. Actual: 200, title "isuckatfantasy"
  (or the IP-5 weekly card title), self-canonical, indexable, empty `#app`; with JS → SL-01's wall. These are the
  "not eligible" players of docs/SEO.md §6 (fewer than 4 games), but the server pages still link them, and three
  such players are in the sitemap through the IP-5 list (e.g. `/player/00-0040203` Will Howard, `/player/00-0041561`
  Carson Beck: title only, no body, no h1).
- Evidence: `crawl2.jsonl` (rows with empty `h1`), list printed in the session: 00-0036946, 00-0033899, 00-0038396,
  00-0036657, 00-0041550, 00-0040906, 00-0037265, 00-0040876, …
- Suspected source: `api/league_lab_api/public/dynasty_pages.py` / `prospect_pages.py` link every player with a gsis
  id; `api/league_lab_api/blog.py:472` adds `player_share.top()` to the sitemap without checking eligibility.
- Suggested fix direction: link only players `nfl_pages` publishes (or noindex the bare shell for the others); keep
  IP-5 ids out of the sitemap unless they resolve to a public page.
- Confidence: confirmed

### SL-05 Every prospect page has two `<h1>` and two breadcrumbs in the server HTML
- Severity: medium
- Category: seo / a11y
- Where: `/prospects`, `/prospects/2027` and all `/prospects/2027/<id>-<slug>` (45 of 45 sampled + 95 more linked);
  visible to no-JS readers and on first paint.
- Repro: `curl -s https://isuckatfantasy.io/prospects/2027/4918126-lj-martin | grep -o '<h1>[^<]*</h1>'` → two
  identical lines ("LJ Martin — RB, BYU"); `/prospects/2027` → "2027 Rookie Big Board" twice.
- Expected vs actual: one h1 (docs/SEO.md §9: `seo_check.py` asserts "one `<h1>`"). Actual: heading, "Data as of"
  line, then the breadcrumb and the heading again.
- Evidence: `shots/phone-pre-_prospects_2027_4918126-lj-martin.png`; `crawl1.jsonl` `h1` arrays of length 2.
- Suspected source: `api/league_lab_api/public/prospect_pages.py:327` and `:467` put `M.breadcrumbs(...)` and
  `<h1>` into `body`, and `public/render.py` `fragment()` adds its own breadcrumb + h1.
- Suggested fix direction: drop the breadcrumb/h1 from the prospect bodies (the SPA's PublicPage gets them from
  `h1`/`breadcrumbs`), and find out why the nightly `seo_check.py` did not fail on it.
- Confidence: confirmed

### SL-06 Film Room prints "points in [object Object] scoring"
- Severity: medium
- Category: bug
- Where: `https://isuckatfantasy.io/film` (desktop and Pixel 7), the box-score card beside the clip.
- Repro: open `/film` with no league; read the line under the stat table: "Season average over 15 games (this one
  included), 2026; points in [object Object] scoring. — means unavailable."
- Expected vs actual: "points in Half PPR scoring".
- Evidence: `pw-desktop.jsonl` and `pw-phone.jsonl` rows for `/film`; the API answer
  `GET /api/player/00-0039793/film/line?game_id=2026_16_LA_SEA&league=ref%3Ahalf` has
  `"scoring": {"league":"ref:half","name":"Half PPR","reference":false}`.
- Suspected source: `web/src/components/film/FilmGameLine.svelte:62` (`const scoringWords = line?.scoring ?? scoring`
  — `line.scoring` is an object) used at `:97`.
- Suggested fix direction: use `line.scoring?.name ?? scoring`.
- Confidence: confirmed

### SL-07 The server answers 405 to every HEAD request (pages, robots.txt, sitemap, og image, API)
- Severity: medium
- Category: seo / bug
- Where: whole site.
- Repro: `curl -sI https://isuckatfantasy.io/` → `HTTP/2 405`, `allow: GET`. Same for `/robots.txt`, `/sitemap.xml`,
  `/og.png`, `/dynasty`, `/blog/img/db/<id>`, `/api/health`.
- Expected vs actual: HEAD should mirror GET. Link checkers, uptime monitors, some link-preview scrapers and CDN
  health checks use HEAD and will see the whole site as failing.
- Evidence: five URLs returned 405 in two separate runs.
- Suspected source: FastAPI routes registered with `methods=["GET"]` only (`api/league_lab_api/main.py` catch-all
  `web`, `public/routes.py`, `blog.py`).
- Suggested fix direction: accept HEAD on the shell/static/text routes (`methods=["GET","HEAD"]` or a small
  middleware turning HEAD into GET without a body).
- Confidence: confirmed

### SL-08 Sitemap: the 200 most relevant players have no `lastmod`, and prospect/NFL `lastmod` follows the nightly run
- Severity: low
- Category: seo
- Where: `https://isuckatfantasy.io/sitemap.xml` (764 URLs, valid XML, no duplicates, all on the canonical host).
- Repro: count `<url>` entries under `/player/` without `<lastmod>`: 200 of 595. All 133 prospect URLs carry
  `2026-12-26`; 395 player URLs carry 12-25 or 12-26.
- Expected vs actual: (a) `blog.sitemap()` appends the IP-5 top-200 with `None` first and de-duplicates keeping the
  first entry, so exactly the highest-projected players lose the date the publication record has for them.
  (b) docs/SEO.md §5 says lastmod "is never the time … of a pipeline run", but every prospect page's `updated` is
  `max(seeded_at, …)`, i.e. the nightly seed date, also printed as "Data as of 2026-12-26" and `dateModified` on
  pages whose college stats did not change (season over). A lastmod that moves on every URL every night is ignored
  by Google.
- Evidence: `sitemap.xml`; counts by family and date in the session (player: 200 none / 72 on 12-25 / 323 on 12-26;
  prospects: 133 on 12-26).
- Suspected source: `api/league_lab_api/blog.py:472` then `:486` (dedupe keeps first);
  `api/league_lab_api/public/prospect_pages.py:316,445,694` (`seeded_at`).
- Suggested fix direction: build the registry entries first (or merge dates when de-duplicating); derive the
  prospect date from the data's own date or keep the page hash free of the seed date.
- Confidence: confirmed (a); likely (b) — `seeded_at` semantics read from the code, not from the database

### SL-09 `/dfs` is still in the sitemap, on the public home and has its own link preview although DFS was dropped from the redesign
- Severity: low
- Category: content/inconsistency
- Where: `sitemap.xml` (`https://isuckatfantasy.io/dfs`), public home card "Price a DFS slate", `/dfs` page (works,
  h1 "Daily fantasy values", CLS 0.32 on Pixel 7, 0.11 desktop).
- Repro: `curl -s https://isuckatfantasy.io/sitemap.xml | grep -o '[^>]*dfs[^<]*'`; open `/home`.
- Expected vs actual: docs/HANDOFF.md: "DFS is dropped from the redesign (Andrew, 2026-12-16)". It is still promoted.
  Needs the owner's call: remove the links/sitemap entry or keep and restyle.
- Evidence: `sitemap.xml`; `pw-desktop.jsonl` `/dfs` row.
- Suspected source: `api/league_lab_api/blog.py:385` (`SITEMAP_PATHS`), `web/src/routes/Home.svelte:101`.
- Suggested fix direction: if DFS is retired, drop it from `SITEMAP_PATHS`, the home cards and `blog.preview`, and
  noindex the route.
- Confidence: confirmed (that it is linked); whether "dropped" means "remove" is the owner's decision

### SL-10 Unknown URLs return 404 but the app shows the setup screen titled "My Week", not a "not found" message
- Severity: low
- Category: bug
- Where: `https://isuckatfantasy.io/nope-xyz`, `/Rankings`, `/stats` (any unknown path), no league remembered.
- Repro: open `/nope-xyz` in a fresh profile.
- Expected vs actual: the status is correctly 404 + noindex, but the visitor sees h1 "Open your league" with tab
  title "My Week · isuckatfantasy" and no hint the address was wrong. (`/dynasty/nope` and `/blog/nope` do show
  "No page at that address." / "No post at that address.") Also: paths are case-sensitive (`/Rankings`, `/DYNASTY`
  → 404, no redirect to the lowercase page).
- Evidence: `pw-desktop.jsonl` `/nope-xyz` row; `shots/desktop-post-_nope-xyz.png`.
- Suspected source: `web/src/lib/router.svelte.ts` (unknown path falls back to `week`), `web/src/App.svelte`.
- Suggested fix direction: add a not-found route; optionally 301 uppercase paths to lowercase.
- Confidence: confirmed

### SL-11 `/blog/new` is indexable, and unknown blog slugs 404 without noindex while claiming `/blog` as canonical
- Severity: low
- Category: seo
- Where: `https://isuckatfantasy.io/blog/new`, `https://isuckatfantasy.io/blog/nope`
- Repro: `curl -s -D - https://isuckatfantasy.io/blog/new | grep -iE 'HTTP/2|x-robots|canonical|name="robots"'`
- Expected vs actual: docs/SEO.md §3 lists `/blog/new` as "noindex … protected". Actual: 200, no robots meta, no
  `X-Robots-Tag`, canonical `/blog` (the other private screens all have both). `/blog/nope`: 404 with canonical
  `https://isuckatfantasy.io/blog` and no noindex (other 404s drop the canonical and add noindex).
- Evidence: `crawl1.jsonl` rows; repeated by curl.
- Suspected source: `api/league_lab_api/blog.py` `preview()`/`shell` handles `/blog/*` before
  `public/routes.default_shell`'s `spa.private()` check.
- Suggested fix direction: run the private/404 noindex treatment for `/blog/new`, `/blog/edit/*` and unknown slugs.
- Confidence: confirmed

### SL-12 Blog articles and `/blog`, `/rankings` have no content in raw HTML; article description is 399 chars cut mid-sentence; no Article JSON-LD
- Severity: medium
- Category: seo
- Where: `/blog`, `/blog/what-s-monti-ossenfort-up-to-now`, `/blog/week-5-over-under-values`,
  `/blog/how-to-read-this-sites-numbers`, `/rankings`, `/matchups` (all in the sitemap).
- Repro: `curl -s https://isuckatfantasy.io/blog/week-5-over-under-values | grep -c '<h1'` → 0; body is
  `<div id="app"></div>`.
- Expected vs actual: SEO-1's stated goal is content "readable … without JavaScript"; the site's only editorial
  text (the articles) is invisible to non-JS crawlers and AI fetchers, with no h1 and no `Article`/`BlogPosting`
  JSON-LD (only og tags + `article:published_time`). The Ossenfort post's meta description is 399 characters and
  ends "…and I wouldn't be surprised if" (cut without ellipsis). SEO.md §3 lists these as "unchanged head previews",
  so this is a gap in the contract rather than a regression.
- Evidence: `crawl1.jsonl` (text length 0, `h1: []`, `ld: []` for those URLs); head excerpt in the session.
- Suspected source: `api/league_lab_api/blog.py` (`preview`, `seo_tags`); no blog family in `public/registry.py`.
- Suggested fix direction: add a `blog` family module rendering the article HTML + `BlogPosting` JSON-LD; trim
  descriptions to ~155 chars at a word boundary with an ellipsis.
- Confidence: confirmed

### SL-13 Titles change after hydration and use two separators; several titles exceed 70 characters
- Severity: low
- Category: seo / content/inconsistency
- Where: `/rankings` ("Fantasy rankings this week · isuckatfantasy" → "Rankings · isuckatfantasy"), `/players`
  ("Every player's numbers · …" → "Player Stats · …"), `/matchups` ("This week's matchups" → "Player Matchups"),
  `/trade-calc`, `/dfs`, and prospect profiles ("LJ Martin, RB, BYU: 2027 NFL Draft Prospect | isuckatfantasy" →
  "LJ Martin, RB, BYU — 2027 Rookie Big Board", brand dropped).
- Repro: compare `curl` title with `document.title` after load (`pw-desktop.jsonl` `pre.title` / `post.title`).
- Expected vs actual: one title per URL. Google indexes the rendered title, so the server's keyworded titles are
  overwritten. Separator is " · " on app/blog pages and " | " on SEO-1 pages. 20 of 45 sampled prospect titles and
  all 12 leaderboard titles are 71–91 chars (e.g. "2024 Running Back Stats & Fantasy Leaders — Carries, Carry
  Share, Targets | isuckatfantasy", 91) and will be truncated in results; 30 of 45 prospect descriptions are
  172–212 chars.
- Evidence: `pw-desktop.jsonl`, `crawl1.jsonl`.
- Suspected source: `web/src/lib/title.svelte.ts` (`keepServerTitle` only covers SSR-captured paths),
  `web/src/routes/Prospects.svelte` title; `api/league_lab_api/public/nfl_pages.py` / `prospect_pages.py` title
  builders.
- Suggested fix direction: let the app keep the server title on every public path; pick one separator; shorten the
  leaderboard titles.
- Confidence: confirmed

### SL-14 `/rookies` and `/dynasty/rookie-rankings` are documented as aliases of one page but canonicalise to different classes
- Severity: low
- Category: seo / content/inconsistency
- Where: `/rookies` → canonical `/dynasty/rookie-rankings/2026` (h1 "2026 dynasty rookie rankings");
  `/dynasty/rookie-rankings` → canonical `/dynasty/rookie-rankings/2027`. The site nav's "Rookie rankings" and the
  home section "Dynasty rookie rankings — the incoming NFL rookie class" go to the 2027 one, the app's Rookies
  screen shows the 2026 class ("Rookie rankings: the 2026 class") — a class drafted eight months ago, presented as
  rookie rankings in late December 2026.
- Repro: `curl -s https://isuckatfantasy.io/rookies | grep canonical`; same for `/dynasty/rookie-rankings`.
- Expected vs actual: docs/SEO.md §3 "Aliases": both → `/dynasty/rookie-rankings/<class>` (one class). Also: after JS
  `/dynasty/rookie-rankings` (bare) "still opens Rookies" (2026) while its canonical/server HTML is the 2027 page,
  so pre-JS and post-JS content differ in class year.
- Evidence: `crawl1.jsonl` rows `/rookies`, `/dynasty/rookie-rankings`.
- Suspected source: `api/league_lab_api/public/dynasty_pages.py` alias resolution; `web/src/lib/router.svelte.ts`.
- Suggested fix direction: decide which class the alias means and make server, canonical and app agree.
- Confidence: confirmed (canonicals); the pre/post-JS class mismatch on the bare path is read from SEO.md + the
  crawl, not screenshotted

### SL-15 Dynasty server pages vs the app screen: different heading, "Half PPR: dynasty values"
- Severity: low
- Category: content/inconsistency
- Where: `/dynasty`, `/dynasty/rankings/1qb`, `/dynasty/rankings/superflex`, `/dynasty/draft-picks`, desktop + phone.
- Repro: open `/dynasty/rankings/superflex` with no league.
- Expected vs actual: server h1 "Dynasty Superflex rankings: player values"; app h1 on all four URLs is
  "Half PPR: dynasty values" (the reference league's scoring label, although market values do not depend on PPR
  scoring, and the format — 1QB / superflex — is the thing the URL is about). The format itself is honoured (1QB
  top asset Jaxon Smith-Njigba, superflex Josh Allen 10,089, matching the server tables) and `/dynasty/draft-picks`
  opens on "Pick prices".
- Evidence: `shots/desktop-post-_dynasty_draft-picks.png`, `pw-desktop.jsonl`.
- Suspected source: `web/src/routes/Dynasty.svelte` heading (league name / reference label).
- Suggested fix direction: without a league, head the screen by format ("Superflex dynasty values").
- Confidence: confirmed

### SL-16 Prospect profile's server page overflows a phone viewport sideways (532 px in 412 px)
- Severity: low
- Category: ui/responsive
- Where: `/prospects/2027/<id>` with JS off / first paint, Pixel 7 (412 px).
- Repro: Playwright, `javaScriptEnabled:false`, Pixel 7, open `/prospects/2027/4918126-lj-martin`;
  `document.documentElement.scrollWidth` = 532.
- Expected vs actual: SEO.md §1 says server pages "scroll their tables sideways inside `.tw` instead of overflowing
  the page". The "Production" `dl.facts` has a long `dt` ("College production rank at RB in this class (not a
  projection)") and `grid-template-columns:max-content 1fr`, pushing `dd` to x=532. Other families checked: no
  overflow.
- Evidence: `nav.js` output in session (`DT right=476`, `DD right=532`).
- Suspected source: `api/league_lab_api/public/render.py` STYLE `.ssr dl.facts{grid-template-columns:max-content 1fr}`.
- Suggested fix direction: `grid-template-columns:minmax(0,max-content) 1fr` / allow `dt` to wrap.
- Confidence: confirmed

### SL-17 Prospects screens download the whole class (1.7 MB JSON, 172 KB gzipped) even for one player, and repeat calls
- Severity: low
- Category: perf
- Where: `/prospects`, `/prospects/2027`, `/prospects/2027/<id>`, `/dynasty/rookie-rankings/*`, `/rookies`.
- Repro: DevTools network on `/prospects/2027/4918126-lj-martin`.
- Expected vs actual: `GET /api/prospects?class_year=2027` = 1,696,588 bytes (174,820 on the wire) on every one of
  these pages, including a single prospect's profile; plus `GET /api/prospects?position=TE` (164 KB / 17.6 KB gz)
  from the top bar on every research page just to list the class years; and the game log twice
  (`/api/prospects/2027/4918126/log` and `…/log?season=2026`, byte-identical apart from one char). Elsewhere:
  home fetches `/api/matchups/board` twice (with and without `sort=tone`), `/film` calls `/api/film/groups` three
  times, `/matchups` calls `/api/matchups/defense` twice. Throttled Pixel 7 (1.6 Mbps, 4x CPU): prospects pages
  transfer 427–430 KB and go idle at 4.6–5.6 s versus ~3.2 s / 200–255 KB for `/`, `/rankings`, `/player`,
  `/dynasty/rankings/superflex`.
- Evidence: `perf.js` output in session; sizes from curl.
- Suspected source: `web/src/components/TopBar.svelte:159`; `web/src/routes/Prospects.svelte`; `web/src/lib/college-log.ts`.
- Suggested fix direction: a small `/api/prospects/classes` endpoint; a per-player endpoint (or reuse the captured
  server page) for profiles; dedupe the log request.
- Confidence: confirmed

### SL-18 Un-hashed static files are served `Cache-Control: no-cache`; no `/favicon.ico`
- Severity: low
- Category: perf
- Where: `/og.png` (103,688 B), `/icons/*.png`, `/manifest.webmanifest`; `/favicon.ico`, `/apple-touch-icon.png`.
- Repro: `curl -s -D - -o /dev/null https://isuckatfantasy.io/icons/icon-192.png | grep -i cache-control`
- Expected vs actual: icons and the share image revalidate on every use (`no-cache`, `cf-cache-status: DYNAMIC`);
  hashed `/assets/*` are correctly `public, max-age=31536000, immutable` and gzip'd. `/favicon.ico` and
  `/apple-touch-icon.png` (the default paths browsers, feed readers and iOS probe) return the 404 HTML shell; the
  declared `<link rel="icon" href="/icons/favicon-64.png">` works.
- Evidence: header dumps in session.
- Suspected source: static mount in `api/league_lab_api/main.py`.
- Suggested fix direction: `max-age=86400` for `/icons/*` and `/og.png`; serve or redirect `/favicon.ico`.
- Confidence: confirmed

### SL-19 Service worker stores every navigation response under the key "/" (offline fallback can show another page's server content, or a 404)
- Severity: low
- Category: bug
- Where: `https://isuckatfantasy.io/sw.js` (installed PWA / repeat visitors, offline or flaky network).
- Repro (code reading; not reproduced live because writes to a profile's cache need an offline toggle — see
  confidence): visit `/dynasty/rankings/1qb` online, go offline, open `/research`.
- Expected vs actual: `fetch` handler does `cache.put("/", copy)` for **any** navigation, including server-rendered
  pages and 404 responses. Offline, any URL gets the last-visited page's HTML: its title/canonical, and its `.ssr`
  body, which `captureSsr` records under the *current* `location.pathname`, so `PublicPage` can show the 1QB table at
  `/research`. Comment and cache name also still say "League Lab" (`league-lab-v1`; not user-visible).
- Evidence: `curl https://isuckatfantasy.io/sw.js` (saved in session output).
- Suspected source: `web/public/sw.js` (navigate branch); `web/src/lib/ssr.ts:28-38`.
- Suggested fix direction: cache only `res.ok` responses of the bare shell (fetch `/index.html` for the fallback), or
  key by pathname.
- Confidence: likely (source-confirmed, not reproduced offline)

### SL-20 Internal file names and leftover "League Lab" in reader-facing text; manifest wording
- Severity: low
- Category: content/inconsistency
- Where / actual:
  - Every `/player/<id>`, `/nfl` and `/nfl/<season>/<pos>` page: "…counted over the games the player appeared in
    (docs: METRICS.md)." (192 pages in the sample). `/research` pages: "Analysis: isuckatfantasy
    (docs/ROOKIE_MODEL.md in the site's repository)" with no link.
  - Trade calculator result: "From League Lab's rest-of-season projections" —
    `web/src/routes/decisions/TradeCalc.svelte:491` (source-confirmed; not reproduced live, it needs a league).
  - `manifest.webmanifest`: description "…in your Sleeper league's scoring" (the site says Sleeper,
    MyFantasyLeague, ESPN or Yahoo); `theme_color` `#15803d` vs the page's `theme-color` `#ffffff`/`#121721`.
  - The setup screen says "on Sleeper, MyFantasyLeague, ESPN or Yahoo" while `Leagues.svelte:242,633` still carries
    "Yahoo leagues are coming soon" copy (shown when Yahoo is not configured; not checked live).
- Repro: `curl -s https://isuckatfantasy.io/nfl | grep -o 'docs: METRICS.md'`;
  `curl -s https://isuckatfantasy.io/manifest.webmanifest`.
- Suspected source: `api/league_lab_api/public/nfl_pages.py:332`; `research_pages.py`; `web/public/manifest.webmanifest`.
- Suggested fix direction: link "How these numbers are made" to `/about` instead of naming a repo file; use
  `APP_NAME`; align the manifest.
- Confidence: confirmed (METRICS.md, manifest); likely (TradeCalc, Yahoo copy — source only)

---

## Unverified leads
- **Possible wrong passing TDs on the prospect board**: `/prospects/2027/5219834-drew-mestemaker` shows
  "3,960 pass yds, 5 TD, 11 INT … Rush TD 5" (Pass TD 5 on 426 attempts / 3,960 yards is implausible; rushing TD is
  also 5). HANDOFF's DY-11 trap says the seed's *receiving* TDs are low (play file); passing TDs may have the same
  problem or a column mix-up. One row seen; for the data agent to check against `/api/prospects/2027/5219834/log`.
- **Stale season labels in dynasty**: `/dynasty/draft-picks` lists "2026 Pick 1.01 … 1.08" (a rookie draft held in
  spring 2026) and `/dynasty/rookie-rankings/2026` is "146 rookies by FantasyPros consensus" on 2026-12-26. SEO.md
  says the upstream feed flips late Jan–early Feb, so probably by design/upstream; worth a "last season's class"
  label.
- **`www.isuckatfantasy.io` and `league-lab.onrender.com`** could not be reached from this sandbox (proxy), so the
  www→apex redirect and the non-canonical host's `Disallow: /` are untested (same as SEO.md §1).
- **Home `/` layout shift**: CLS 0.17 on Pixel 7 in one run (0.07 on desktop, 0.07 on `/home`); `/blog` 0.14,
  blog article 0.13, `/dfs` 0.32 on Pixel 7. Single runs, not screenshotted frame by frame. Desktop prospect profile
  gave 0.587 once, 0.076 on phone/throttled.
- **`//dynasty`** (double slash) answers 200 with the right canonical, and `/index.html` answers 200 with the home
  canonical: harmless duplicates, no redirect.
- **Home card "Compare players — See two to four options side by side"** links `/compare?league=ref:half` without
  `mode` (HANDOFF: a bare `/compare` is Research, and "a new link to either must say `mode`"); the card's wording
  reads like start/sit. Not opened with a league.
- **`Person.affiliation.name`** in player JSON-LD is the team abbreviation ("KC"), and prospect breadcrumbs put the
  board under "Research" while the nav has "Prospects" at top level. Cosmetic.
- **Prospect board counts**: description says "108 dynasty rookie prospects ranked … (24 QB, 38 RB, 53 WR, 17 TE
  listed)" = 132 listed, `ItemList` has 100, sitemap has 133 profiles. Each number may be right for its own
  definition; not reconciled.

## Covered and found clean
- `robots.txt`: 200, text/plain, matches SEO.md §4 (private paths + 7 training agents disallowed, sitemap line).
- `sitemap.xml`: valid XML, 764 URLs, 0 duplicates, all `https://isuckatfantasy.io/…`, no private paths, no future
  dates; all 166 sampled listed URLs answer 200.
- `http://` → 301 `https://` (path kept); trailing slash (`/rankings/`, `/dynasty/`, `/nfl/2026/qb/`) → 200 with the
  slash-less canonical; query filters (`?position=QB`) → canonical without the query; `?league=` → noindex meta +
  `X-Robots-Tag`.
- Real 404 + noindex + no canonical for `/nope-xyz`, `/dynasty/nope`, `/nfl/nope`, `/nfl/2026/k`, `/nfl/1999/qb`,
  `/research/nope`, `/prospects/2027/999999-x`, `/prospects/2026`, `/prospects/2028`,
  `/dynasty/rookie-rankings/2030`, `/blog/edit/x`, `/stats`.
- Private screens (`/account`, `/watchlist`, `/leagues`, `/waivers`, `/trades`, `/team`, `/league`, `/ros`,
  `/recap`, `/draft`): noindex meta + header, no canonical. Not linked from any server-rendered page (only from the
  app's own chrome).
- Dynasty, NFL leaderboard, NFL player (eligible), research families: one title, one h1, description 120–165 chars,
  self canonical, absolute og:url, og:image 200 (1200x630 PNG; blog cover JPEG 200), `lang="en"`, JSON-LD parses on
  every page; every `ItemList` name appears in the visible table (19 lists checked, counts equal the rows);
  no duplicate titles among 130 entity pages.
- Hydration: the server block is always removed (`.ssr` count 0 after mount on all 42 URLs x 2 devices), exactly one
  h1 after mount everywhere, no page ends on a spinner or error card, no same-origin request failures other than the
  expected 404 probes; NFL/research/rookie-format pages show the same heading before and after JS.
- Links: 243 internal links from server pages and hydrated pages (players, prospects, film, data CSVs) all 200; no
  `http://` (mixed content) links; no `target=_blank` without `rel=noopener`; the three `/data/*.csv` downloads 200.
- Assets: hashed JS/CSS `immutable` + gzip; entry JS 120 KB gzipped, total JS 168–197 KB per page; manifest valid
  JSON with 192/512/maskable icons all 200; `sw.js` 200; RSS `/blog/rss.xml` valid with 3 items; `/llms.txt` 200;
  API JSON compressed (br/gzip), `/api/health` and `/api/public/status` `no-store`.
- Throttled Pixel 7 (1.6 Mbps, 150 ms RTT, 4x CPU): app heading visible in 1.6–2.5 s on `/`, `/rankings`,
  `/player/<id>`, `/prospects`; longest task 317 ms.
- No "lorem", "TODO", "undefined", "NaN", "null" in the text of 450 server pages or 84 hydrated pages (only the
  `[object Object]` of SL-06).
