# SEO-1 — search discoverability and automated publishing

Task SEO-1 (2026-12-18). It makes isuckatfantasy's public football content readable by search engines and AI search
systems without JavaScript, and keeps that content published automatically. The owner's remaining manual steps are all in
**`docs/OWNER_SETUP.md`**. Code: `api/league_lab_api/public/`. Tests: `api/tests/test_seo_*.py` (in the release gate).

## 1. The audit (production, 2026-12-18, before SEO-1)

Requests used plain `curl` with a Googlebot user agent. Raw HTML is what a crawler gets before any JavaScript runs.

| Finding | Evidence | Consequence |
|---|---|---|
| DNS and HTTPS are fine | `isuckatfantasy.io` returns 200 over HTTP/2 through Cloudflare (DNS-only CNAME to Render), HSTS is on, and `http://` redirects 301 to `https://` | — |
| The body is empty before JavaScript | every page has the same `<div id="app"></div>`, 5.9–6.5 KB, **0 `<h1>`, 0 tables, 0 player names**; the rankings, prospects and players only appear after the app calls `/api/*` | crawlers that do not run JavaScript (most AI fetchers) see nothing. Google renders JavaScript, but later and with less weight |
| **Every screen without a preview claimed the home page as its canonical** | `/rookies`, `/prospects`, `/dynasty`, `/player/<id>`, `/trends` … all served `<link rel="canonical" href="https://isuckatfantasy.io/">` | told Google these pages were copies of the home page, which keeps them out of the index |
| Soft 404s | `/nope-xyz` returned 200 with the app shell | junk URLs are indexable and waste crawl budget |
| Sitemap: 11 URLs | home, blog, posts and tools; `/player/<id>` entries came only from an in-memory cache, so they vanished on every restart | dynasty, rookies, prospects and research were never listed |
| robots.txt allowed everything, training crawlers included | `User-agent: * / Allow: / / Disallow: /api/` | no line between search and model training |
| No structured data, no search engine verification | 0 `ld+json` blocks; no verification meta tags | — |
| Nothing at the edge blocks crawlers | Googlebot, bingbot, OAI-SearchBot, ChatGPT-User, GPTBot, PerplexityBot, ClaudeBot and CCBot user agents all got 200 from Cloudflare; the app's rate limiter covers `/api/` only | (this was checked from a cloud address with spoofed user agents; the owner confirms the Cloudflare settings: OWNER_SETUP § 5) |
| A second host serves the same site | `league-lab.onrender.com` serves the same pages | duplicate content on a second host |
| `www.isuckatfantasy.io` | could not be tested from this sandbox (the proxy does not allow the host); HANDOFF says Render redirects `www` to the apex | the owner checks it: OWNER_SETUP § 6 |

Response times for a shell were 0.12–0.42 s. Mobile: the app is phone-first (DESIGN.md). The server-rendered pages
scroll their tables sideways inside `.tw` instead of overflowing the page.

## 2. The approach and its reasons

* **Server-side rendering into the existing shell, with no framework migration.** The FastAPI server already put a
  per-path head between the `<!-- ll:seo -->` markers (IN-1, IP-2, IP-5). SEO-1 adds a real body: the page's HTML goes
  *inside* `<div id="app">`, and the Svelte app clears it when it mounts (`web/src/main.ts`, `web/src/lib/ssr.ts`) and
  then shows the same numbers on its own screens. Crawlers, readers without JavaScript and the first paint all get the
  content. Visitors and crawlers get the same information: there is no separate crawler version. A public screen
  opened with no league (a player, `/players`, `/trade-calc`, `/about` …) shows itself in Half PPR, never the league
  setup; the screens that need a team (`/team`, `/waivers` …) show the setup. Google calls dynamic rendering a
  workaround and recommends this approach (server-side rendering).
* **Built from the caches that already exist.** The dynasty pages use `dynasty_values.table()` and
  `rookie_board.table()` (one GitHub fetch a day). Prospects use `prospects.answer()` (one query per 5 minutes). NFL
  pages use one bulk query cached 6 hours. Research uses a JSON file committed in the package. A crawler's visit never
  calls a provider.
* **One family module per content kind.** Each implements `resolve(path, params)` and `entries()` (`public/registry.py`),
  writes HTML only through `public/markup.py` (every value escaped, a missing number shown as "—", never 0), and never
  raises into a request.

## 3. The public route inventory

| Canonical URL | Family | Indexable | Source | Notes |
|---|---|---|---|---|
| `/dynasty` | dynasty | while third-party is allowed | DynastyProcess, from FantasyPros (GPL-3.0 repo) | hub, top 10 in each format |
| `/dynasty/rankings/1qb`, `/dynasty/rankings/superflex` | dynasty | ″ | ″ | **distinct canonicals**; top 150 in HTML (606 players live) |
| `/dynasty/draft-picks` | dynasty | ″ | ″ | both formats side by side |
| `/dynasty/rookie-rankings/<class>` | dynasty | ″ | FantasyPros rookie consensus via DynastyProcess | only the class the board carries (2026 today; 2027 when FantasyPros flips, late Jan–early Feb) |
| `/dynasty/rookie-rankings/<class>/1qb`, `…/superflex` | dynasty | ″ | DynastyProcess values | the class ordered by value, a different ordering from the consensus; needs at least 10 valued rookies |
| `/dynasty/rookie-rankings/<next class>`, `…/1qb`, `…/superflex` | dynasty | while third-party is allowed (built from outside rankings) | the ISAF Consensus (DY-9, `prospects.consensus_rankings`: the mean of Draft Sharks, The Big Board, FantasyTrade Pro, and FreeGM for superflex), via each prospect row's `rk` | each format page exists once **10** prospects of the newest board class have a consensus rank in it; the class page is the overview of both. For a class that is also FantasyPros's, the consensus pages replace the DynastyProcess value pages at the same path. The SPA shows the server's page for `<class>` paths (`/dynasty/rookie-rankings` alone opens Rookies, on the class FantasyPros's board carries, and its server page is that class too) |
| `/prospects/<class>` | prospects | yes | ISAF's board (cfbfastR-data, CC BY 4.0) | **not a ranking** until `our_rank` is set: the page says it is ordered by college production |
| `/prospects/<class>/<espn id>-<slug>` | prospects | published players only | ″ | see § 6. Shows our 1QB/superflex ranks when set, and the nearest drafted players by one college season's per-game line (`research_data/prospect_comps.json`, 2015–2023 classes, z-scored; "neighbours, not projections"; receiving TDs excluded) |
| `/player/<gsis id>` | nfl | eligible players | nflverse | profile, last 3 regular seasons. An id that is no player's (not in `dim_player`) is a 404 |
| `/nfl`, `/nfl/<season>/<qb\|rb\|wr\|te>` | nfl | yes | nflverse | leaderboards: top 100 by PPR, min 4 games |
| `/research` | research | yes | ISAF analysis of nflverse (RM-1) | hub |
| `/research/rookie-hit-rates-by-draft-capital` | research | yes | ″ | 715 players, 2015–2023 drafts |
| `/research/college-production-vs-draft-capital` | research | yes | ″ + cfbfastR-data | the RM-1 finding |
| `/data/prospects-<class>.csv`, `/data/rookie-hit-rates-by-draft-capital.csv`, `/data/college-production-vs-draft-capital.csv` | — | — | ISAF's own data only | **no download of third-party numbers** |
| `/`, `/home`, `/blog`, `/blog/<slug>`, `/rankings`, `/players`, `/matchups`, `/trade-calc`, `/dfs` | (existing) | yes | — | head previews (IN-1, IP-2); `/` also gets a body of section links (`public/home.py`), and `/blog`, `/blog/<slug>` and `/rankings` their own text (`public/articles.py`: the posts, one post with `BlogPosting` data, this week's top 50 from the board the process holds, never a query). `/players`, `/matchups`, `/trade-calc`, `/dfs` and `/about` say what the screen does (`public/tools.py`), and `/players` links every published NFL profile. An unknown slug is a noindex 404 without a canonical |

**Aliases.** These are the app's existing screens and they keep working. Their head carries the canonical of the page
they show, so no redirect is needed:
* `/rookies` and `/dynasty/rookie-rankings` → `/dynasty/rookie-rankings/<class>`, the class FantasyPros's board carries (the
  one the Rookies screen shows); a later class with our own rankings is at its own path
* `/prospects` and `/prospects?class=…` → `/prospects/<class>`; `/prospects?player=<id>` → that player's profile
* any query parameter (`?position=`, `?all=1`, `?flavour=`) → the path without its query

No existing URL changed, so there are no 301s. `/trade-calc` stays the trade calculator's URL; the brief's
`/tools/trade-calculator` example would only have added a redirect.

**Not for search engines** (noindex, disallowed in robots.txt, and protected on the server where they hold private data):
`/account`, `/watchlist`, `/leagues`, `/waivers`, `/trades`, `/team`, `/league`, `/ros`, `/recap`, `/draft`, `/blog/new`,
`/blog/edit/*`, `/api/*`, and any URL with `?league=`. The app's other public screens (`/trends`, `/receivers`,
`/compare`, `/about`, …) carry their own canonical. Unknown paths return 404 (`public/spa.py`; a test keeps it in step
with the router).

## 4. The crawler policy (`GET /robots.txt`, generated by `public/routes.py`)

Sources were read on 2026-12-18. Network limits in the build sandbox meant they came through search summaries of the
official pages. Re-read them when the policy changes: OpenAI <https://developers.openai.com/api/docs/bots>, Perplexity
<https://docs.perplexity.ai/guides/perplexitybot>, Google
<https://developers.google.com/search/docs/crawling-indexing/google-common-crawlers>, Anthropic
<https://support.claude.com/en/articles/8896518>, Apple <https://support.apple.com/en-us/119829>, Common Crawl
<https://commoncrawl.org/ccbot>.

| Allowed: search and user-requested retrieval (they fall under `User-agent: *`) | Disallowed by default: model training |
|---|---|
| Googlebot (Search, including AI Overviews), Bingbot (Bing and Copilot), OAI-SearchBot (ChatGPT search), ChatGPT-User, PerplexityBot, Perplexity-User, Claude-SearchBot, Claude-User, Applebot, DuckDuckBot | GPTBot, ClaudeBot, Google-Extended (Gemini training and grounding; **does not affect Google Search**), Applebot-Extended, CCBot, Bytespider, meta-externalagent |

* **The owner decides.** `LEAGUE_LAB_AI_TRAINING=allow` drops the training block (OWNER_SETUP § 2).
* **User-requested fetchers may ignore robots.txt.** OpenAI's documentation says robots.txt rules "may not apply" to
  ChatGPT-User, and Perplexity says Perplexity-User generally ignores it. robots.txt is a request, not a lock. Every
  private screen is protected on the server, never only by this file.
* **Other hosts.** Any host other than `isuckatfantasy.io` (`league-lab.onrender.com`, previews, localhost) gets
  `Disallow: /`, and every page there is noindex. `LEAGUE_LAB_INDEXING=off` does the same on the real host, for staging.
* **Bing's new AI preferences.** Bing announced separate "AI training" and "AI grounding" preferences on 2026-10-30,
  honoured from 2027-02-01, replacing NOARCHIVE/NOCACHE. Only secondary sources were seen. Nothing is set for them: the
  default allows grounding (Copilot citations). Revisit in February (OWNER_SETUP § 2).

## 5. Sitemaps

* There is one `https://isuckatfantasy.io/sitemap.xml`, a `urlset`. The site has under 2,000 URLs, far below the 50,000
  URL / 50 MB limit for one file, so a sitemap index would add nothing. `blog.sitemap()` builds it from the fixed paths,
  the posts, IP-5's held players (only those with a published profile), and every `registry.entries()` page that is indexable and `in_sitemap`; an address two
  sources list appears once, with the date either has. It is
  deduplicated and skips noindex pages, aliases, filters, redirects and errors.
* **`lastmod`** is the date the page's *content* last changed. It comes from the publication record (`publish.pages`,
  § 7), else from the data's own date (the scrape date, the analysis date), else it is left out. It is never the time
  of the request or of a pipeline run. Google ignores `priority` and `changefreq`, so neither is written.
* **New pages appear without any manual work.** A newly eligible prospect, a new rookie class or a new season's
  players are in `entries()` as soon as the data has them.

## 6. Who gets a page (content eligibility)

| Family | Published when | Not published |
|---|---|---|
| Prospects | not hidden, `eligible = yes`, ≥ 6 games, and either ranked (`our_rank`, or an ISAF Consensus 1QB/superflex rank) or FBS within the production top N at his position (QB 15, RB 30, WR 40, TE 15); constants at the top of `prospect_pages.py` | the other ~1,850 of 1,954. The page still opens for a visitor (noindex, not in the sitemap); an unknown id is a 404 |
| NFL players | QB/RB/WR/TE with ≥ 4 games in the newest season or the one before | everyone else: the app's player screen, with IP-5's weekly card when it has one, else noindex (its HTML has nothing of his) |
| Rookie value pages | ≥ 10 rookies of the class have a value | — |
| ISAF rookie format pages | ≥ 10 prospects of the newest class have that format's rank | the format with fewer: no page, no link, not in the sitemap |
| Leaderboards | at least one qualifying player | rendered but noindex |

Every page names its season, the date of its data, its method and its source. The wording is deterministic and comes
from the numbers. There is no generated prose and no scouting claim. Read the prospect board's order as college
production, not talent (`docs/ROOKIE_MODEL.md`). The page says so, and calls nothing a ranking until the owner ranks the
class.

## 7. Structured data (JSON-LD)

| Page | Types |
|---|---|
| every page | `BreadcrumbList` (beside the visible breadcrumb) |
| rankings, boards, leaderboards | `ItemList` of the rows shown (position, name, URL only where linked) |
| player and prospect profiles | `ProfilePage` → `Person` (affiliation `SportsTeam` / `CollegeOrUniversity` only where shown) |
| research pages | `Article` (headline, dates from the commit date of the analysis, author: the site) + `Dataset` for the CSV |
| the prospect board | `Dataset` (CC BY 4.0, `isBasedOn` cfbfastR-data, `DataDownload`) |

Every property is something the page shows. None of it claims a rich result: Google retired Dataset rich results in
2025 (they now feed Dataset Search only), and sports lists are not a carousel type. The markup is there for machine
readability. A `</script>` in a value cannot close the block (`<` is written as `\u003c`).

## 8. Publication and IndexNow (the automation)

The pipeline: ingestion → dbt → hosted sync (the nightly, GitHub Actions — this repository has no Dagster; the nightly
is the scheduler and the one writer of Neon) → **`scripts/publish_pages.py`** → IndexNow.

* `scripts/hosted_publish.sql` creates schema `publish` (the sync never drops it), with tables `pages`, `runs` and
  `indexnow_log`. The app role can read it and nothing more.
* Each night it renders every entry. It hashes `Page.content_hash()` (head + body + JSON-LD + indexability; never the
  clock) and records each page as **added**, **changed**, **unchanged** or **retired**. A page that comes back is
  un-retired.
* **The retirement guard.** Nothing is retired from a family that produced no pages this run (its loader failed), and
  no more than max(25, half) of a family's live pages are retired at once, unless `--allow-mass-retire` is given.
* **IndexNow** (`public/indexnow.py`):
  * sends the added, changed and retired URLs, at most 10,000 per POST, to `https://api.indexnow.org/indexnow`, with
    the key file at `https://isuckatfantasy.io/<key>.txt`;
  * sends only URLs on the canonical host;
  * retries 429, 5xx and network errors with backoff, and does not retry 400, 403 or 422;
  * logs every response in `publish.indexnow_log`.
* **The preflight.** Before sending, the script checks that the live site serves the key file and that 3 sampled URLs
  answer 200. The nightly renders from the checkout, which can be ahead of what Render has deployed. If the check
  fails, the run is "deferred" and its URLs wait as `pending` for the next run that sends. A dry run followed by a real
  one loses nothing.
* **Status words:** `off`, `dry`, `deferred`, `nothing`, `ok`, `partial`, `failed`.
* **Who receives it.** IndexNow reaches Bing, Yandex, Naver and Seznam. **Google does not take part.** Google finds
  changes through the sitemap and its own crawl. Google's Indexing API is only for job postings and livestreams, and
  is not used here.
* **It cannot hurt ingestion.** The three nightly steps run after a successful sync, each with `continue-on-error`
  and its own timeout.
* **Locally:** the mode is `off` (`LEAGUE_LAB_INDEXNOW`). `dry` prints what would be sent.

## 9. Monitoring

* **`GET /api/public/status`** (no store) shows:
  * pages and indexable pages per family, and publication records read;
  * the switches;
  * **crawler request counts by user agent family** since the process started (no address, no cookie; a user agent
    can be spoofed, so these count what asked, not who), to an operator (docs/DEPLOY.md § Seeing it).
* **`scripts/seo_check.py`** (standard library only) checks robots.txt and the sitemap (valid XML, ≤ 50,000 URLs, all
  on the canonical host, no duplicates), then for each sampled page:
  * one `<title>`, a description, a canonical equal to the URL, no noindex, one `<h1>`;
  * JSON-LD that parses, and internal links that resolve;
  * duplicate titles and descriptions across pages.

  The nightly runs it against production (`--sample 40`) and writes the result to the run's summary. `--local` runs it
  inside the app.
* **The publication record** (`publish.runs`) holds every night's added, changed, retired and IndexNow status: the
  history and the freshness of each page.
* **Search Console and Bing Webmaster Tools** report impressions, clicks, position, queries and indexing once the owner
  verifies the site (OWNER_SETUP). Pulling their APIs into this repository is not built: it needs credentials the owner
  has not granted, and those reports are neither exhaustive nor real-time. No analytics cookie or tracking was added.

## 10. Tests (release gate: `scripts/gate.sh`, no database)

`test_seo_core.py` covers the shell, canonicals, noindex rules, robots.txt per host and switch, the key file, real
404s, escaping, JSON-LD safety, the sitemap and status, and that the router stays in step. The family tests are
`test_seo_dynasty.py` (both formats and rookie rankings), `test_seo_prospects.py`, `test_seo_nfl.py` and
`test_seo_research.py` (including a check that the generated JSON is not stale). `test_seo_publish.py` covers the diff,
the retirement guard, IndexNow batching, host filtering and retries, and the preflight. The image workflow's smoke step
checks the built image's raw HTML, canonical, 404, key file and robots.txt on both hosts. The private routes'
authentication is covered by the existing suites (`test_auth.py`, `test_ik*.py`): SEO-1 adds no private data to any page.

## 11. Deploy and rollback

* **Deploy:** merge to `main` → the image workflow (gate + smoke) → Render deploys on green checks (`render.yaml`). No
  new environment variable is required; every switch has a safe default (`public/config.py`). The next nightly creates
  schema `publish` and starts sending to IndexNow.
* **Rollback, in increasing order of effort:**
  1. stop indexing the third-party pages: `LEAGUE_LAB_PUBLIC_THIRD_PARTY=noindex`;
  2. stop all indexing: `LEAGUE_LAB_INDEXING=off`;
  3. stop notifications: set the nightly step's `LEAGUE_LAB_INDEXNOW` to `dry`, or delete the three SEO-1 steps;
  4. revert the SEO-1 commits. The `publish` schema is harmless if left (`drop schema publish cascade` removes it).

  Reverting restores the old soft 404s and the home-page canonicals. Prefer switches 1–3.

## 12. Known limitations

* **The 2027 1QB/superflex rookie rankings are the ISAF Consensus** (DY-9). Its providers' terms are unchecked
  (`docs/PROSPECT_RANKINGS_TERMS.md`), so these pages follow the third-party switch. FantasyPros's consensus moves to 2027 in
  late January to early February and takes the class page then; our format pages keep their paths.
* **The third-party terms are still open** (`docs/DYNASTY_TERMS.md`). FantasyPros's terms have not been read. The
  dynasty pages show what the app already showed publicly, with attribution and no file. The owner's decision is in
  OWNER_SETUP § 2.
* **The licence of ISAF's own CSV aggregates is not stated** until the owner chooses one (CC BY 4.0 proposed). The
  prospect CSV carries cfbfastR's CC BY 4.0.
* **Dates.** A page's `lastmod` is exact once the nightly has published it. Before that it is the data's date.
* **A cold server's first sitemap request** waits for the prospects and NFL loaders (one query each). If the database
  cannot be reached, those families publish nothing until it can (8 s pool timeout).
* **Indexing, ranking, traffic and AI citations are external outcomes.** This work maximises technical eligibility and
  cannot promise any of them.
