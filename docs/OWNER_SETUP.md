# Owner setup — what only Andrew can do (SEO-1)

Every manual step for search discoverability is listed here, in order. Nothing in it needs a password or an MFA code
shared with anyone. The repository side is done (docs/SEO.md). Steps 1, 3 and 5 matter most. Do step 1 first: until the branch is deployed,
production still serves the old soft 404s and has no IndexNow key file, so the nightly's IndexNow run waits.

## 1. Merge and deploy (≈ 5 min)

1. Merge branch `claude/amazing-heisenberg-u2i9kw` into `main`. Render deploys it once the image workflow is green.
2. **Verify** (any terminal):
   ```bash
   curl -s https://isuckatfantasy.io/robots.txt | head -5
   ```
   ```bash
   curl -s -o /dev/null -w "%{http_code}\n" https://isuckatfantasy.io/no-such-page
   ```
   ```bash
   curl -s https://isuckatfantasy.io/633a51bfc83ccb9c5cc11db702bd09f2.txt
   ```
   ```bash
   curl -s https://isuckatfantasy.io/research/rookie-hit-rates-by-draft-capital | grep -c "<h1>"
   ```
   Expect: the crawler-policy header, `404`, the key echoed back, and `1`.
   ```bash
   python3 scripts/seo_check.py --sample 40 --strict
   ```
   Expect: "0 hard failures".

## 2. Decisions (no deadline; the defaults are already live)

| Decision | Default now | To change it |
|---|---|---|
| **Index the dynasty and rookie pages, whose numbers come from DynastyProcess / FantasyPros.** The app already shows them publicly with attribution; SEO-1 makes them readable without JavaScript. FantasyPros's terms are unread (docs/DYNASTY_TERMS.md, questions 1–3) | indexed (`index`) | Render → league-lab → Environment → add `LEAGUE_LAB_PUBLIC_THIRD_PARTY` = `noindex`. They stay visible, but leave the sitemap and get noindex |
| **Model-training crawlers** (GPTBot, ClaudeBot, Google-Extended, Applebot-Extended, CCBot, Bytespider, meta-externalagent). Search and user-requested retrieval (Googlebot, Bingbot, OAI-SearchBot, ChatGPT-User, PerplexityBot, Claude-SearchBot, Applebot) are allowed either way | disallowed | `LEAGUE_LAB_AI_TRAINING` = `allow` |
| **Licence of ISAF's own downloadable aggregates** (`/data/rookie-hit-rates-by-draft-capital.csv`, `/data/college-production-vs-draft-capital.csv`) | none stated | say which (CC BY 4.0 proposed); a developer adds `license` to `research_pages._dataset()` and one line on the pages |
| **How many prospects get a page** (now: FBS production top QB 15 / RB 30 / WR 40 / TE 15, plus everyone you rank) | as stated | rank players in `prospects.board.our_rank` (DataGrip): every ranked player is published the next night. Or change `POS_CAP` in `api/league_lab_api/public/prospect_pages.py` |
| **Bing's AI training / grounding preferences** (announced 2026-10-30, honoured from 2027-02-01; secondary sources only) | nothing set: Copilot may cite the site | revisit in February 2027 in Bing Webmaster Tools → Configuration |

## 3. Google Search Console (≈ 10 min + DNS wait)

1. Open <https://search.google.com/search-console> → **Add property** → **Domain** → `isuckatfantasy.io`. A Domain
   property covers `https://`, `www` and every subdomain.
2. Google shows a **TXT record** (`google-site-verification=…`). In **Cloudflare** → isuckatfantasy.io → **DNS** →
   **Add record**: Type `TXT`, Name `@`, Content = the whole value Google shows, TTL Auto. Save.
3. Back in Search Console → **Verify**. It can take minutes, up to 48 h. **Keep the record for good**: removing it ends
   the verification.
4. **Sitemaps** (left menu) → enter `sitemap.xml` → **Submit** (it becomes `https://isuckatfantasy.io/sitemap.xml`).
5. **Verify:** Sitemaps shows "Success" with the URL count. A few days later, **Pages** shows the indexed count.
   **URL Inspection** on `https://isuckatfantasy.io/dynasty/rankings/superflex` → "Test live URL" → "View tested page"
   shows the table in the HTML.

*Alternative if DNS is inconvenient:* a URL-prefix property for `https://isuckatfantasy.io/` with the **HTML tag**
method. Set Render env `LEAGUE_LAB_GOOGLE_SITE_VERIFICATION` = only the `content="…"` value (letters, digits, `-`,
`_`); the server adds the meta tag to every public page.

## 4. Bing Webmaster Tools (≈ 5 min, after step 3)

1. Open <https://www.bing.com/webmasters> → sign in → **Import from Google Search Console**, and pick the property.
   Bing verifies the site and imports the sitemap; no DNS record is needed.
2. *Without Google:* **Add site** → `https://isuckatfantasy.io/` → choose **meta tag** and set Render env
   `LEAGUE_LAB_BING_SITE_VERIFICATION` = the `content` value of `msvalidate.01`; or choose **CNAME** and add the record
   Bing shows in Cloudflare DNS.
3. **Verify:** Sitemaps lists `https://isuckatfantasy.io/sitemap.xml`. After the first nightly that sends (step 5),
   **IndexNow** (left menu) shows the submitted URLs.

## 5. Cloudflare: make sure the edge lets the good crawlers in (≈ 5 min)

Cloudflare blocks AI crawlers by default on domains added since July 2025, and its controls have been renamed more than
once. In the dashboard → isuckatfantasy.io:

1. **Security → Bots** (or **AI Crawl Control**): **Bot Fight Mode** may stay on, since verified bots such as Googlebot
   and Bingbot are excluded. In **AI Crawl Control**, make sure **OAI-SearchBot, ChatGPT-User, PerplexityBot,
   Claude-SearchBot, Applebot, Googlebot and Bingbot are Allowed**. Blocking the training crawlers there as well is fine.
2. **Managed robots.txt**: leave it **off**. When on, Cloudflare puts its own lines at the top of ours.
3. **Verify:**
   ```bash
   curl -s https://isuckatfantasy.io/robots.txt
   ```
   It must start with `# isuckatfantasy - crawler policy`.

## 6. The `www` and Render hosts (≈ 2 min, check only)

* Open `https://www.isuckatfantasy.io/dynasty` in a browser. It must redirect (301) to `https://isuckatfantasy.io/dynasty`.
  Render does this for a custom domain. If not: Render → league-lab → **Settings → Custom Domains** → make sure
  `www.isuckatfantasy.io` is listed and redirects to the root.
* `https://league-lab.onrender.com/robots.txt` must say `Disallow: /`. This is automatic: every host but the real one is
  noindex.

## 7. The first IndexNow run (automatic; check once)

There is nothing to set up: the key is committed and served at `/633a51bfc83ccb9c5cc11db702bd09f2.txt`, and the nightly
needs no new secret (it uses `LEAGUE_LAB_HOSTED_ADMIN_URL`).

* **Verify after the first nightly that follows the deploy.** GitHub → Actions → nightly → the latest run:
  * the step **"Publish public pages (SEO-1)"** shows `indexnow: ok` (or `deferred` if Render had not finished deploying;
    it then sends the next night);
  * the step **"Check the public site"** shows 0 hard failures.
* **To run it by hand once** (optional), with the hosted admin URL in the environment:
  ```bash
  cd api && uv run python ../scripts/publish_pages.py --apply-sql --mode on
  ```
* **To rotate the key** (only if it is ever abused):
  1. set Render env `LEAGUE_LAB_INDEXNOW_KEY` (8–128 of `a-z A-Z 0-9 -`, hex preferred);
  2. change `DEFAULT_INDEXNOW_KEY` in `api/league_lab_api/public/config.py` and `scripts/seo_check.py` (a test keeps the
     two equal).

## 8. Your 1QB and superflex rookie rankings (whenever they are ready)

The pages are built; they appear when the data does.

1. Run nothing first. The first nightly after the merge adds two columns to `prospects.board` on Neon: `rank_1qb` and
   `rank_sf` (whole numbers from 1; empty = not ranked; ties allowed).
2. In DataGrip, as the database owner, fill them in for the 2027 class the same way as `our_rank`:
   ```sql
   update prospects.board set rank_1qb = 1, rank_sf = 1 where class_year = 2027 and name = '…';
   ```
   Check the row you hit (the `where` above is for you in DataGrip only; the site never matches players by name).
3. Once **10** players in the class have a `rank_1qb`, the next nightly publishes
   `https://isuckatfantasy.io/dynasty/rookie-rankings/2027/1qb`; the same for `rank_sf` and `…/superflex`. The
   overview `…/rookie-rankings/2027` lists both. Every ranked player also gets a profile page. All of it joins the
   sitemap and goes to Bing through IndexNow by itself. Google picks it up from the sitemap you submitted in § 3.
4. Fewer than 10 in a format: no page and no link for that format, on purpose, so a half-done list is not published.

## 9. Optional, later

* **Search Console / Bing data in our own reports.** Not built. It needs an API credential (a Google Cloud service
  account added to the Search Console property as a **restricted** user, read-only; a Bing API key from Settings → API
  Access). Ask for it to be built only if the dashboards' own reports are not enough.
* Nothing in SEO-1 adds a paid service, a cookie or user tracking.
