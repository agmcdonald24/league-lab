// ---- DY-8b round 3: the Film Room by player-game (GET /api/film/groups on fixtures: e2e/fixtures.ts groups the raw
// catalog of web/fixtures/film/film_<level>.json like the API). Never a real video: youtube-nocookie is aborted.
//   npm run build && npx playwright test --config playwright.fixtures.config.ts e2e/dy8b/room.spec.ts
// (the fixtures config matches fixtures.spec.ts only: run with a config whose testMatch includes room.spec.ts)
import { expect, test, type Page } from "@playwright/test";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { FIXTURES, serveFixtures, TEST_LEAGUE } from "../fixtures";

const SHOTS = process.env.SHOTS_DIR ?? join(import.meta.dirname, "..", ".out");
const shot = (page: Page, name: string, project: string) => page.screenshot({ path: join(SHOTS, `r3-${name}-${project}.png`), fullPage: false });
const CTX = `league=${TEST_LEAGUE}&team=3`;
const PURDY_WEEK15 = "n:00-0037834:2026:regular:2026_15_SF_LAC";

/** At most one frame on the screen, and when there is one, this video. */
async function oneFrame(page: Page, id: string) {
  const frames = page.locator("iframe");
  await expect(frames).toHaveCount(1);
  // the src carries enablejsapi/origin (and start=N on a chapter): compare the frame's host and video only
  const src = new URL((await frames.getAttribute("src")) ?? "about:blank");
  expect(`${src.origin}${src.pathname}`).toBe(`https://www.youtube-nocookie.com/embed/${id}`);
}
const rows = (page: Page) => page.getByTestId("film-list").getByTestId("film-row");

test.beforeEach(async ({ context }) => {
  await context.route(/youtube-nocookie\.com/, (route) => route.abort());
  await serveFixtures(context);
  // the app's player search (the selector's NFL source): James Cook, and a second "Cook" so names never merge
  await context.route(/\/api\/search\?/, (route) =>
    route.fulfill({
      contentType: "application/json",
      body: JSON.stringify([
        { gsis_id: "00-0037248", player_name: "James Cook", position: "RB", nfl_team: "BUF", rostered_by_team: null, is_free_agent: false, label: "James Cook · RB · BUF" },
        { gsis_id: "00-0099999", player_name: "James Cook", position: "WR", nfl_team: "TEN", rostered_by_team: null, is_free_agent: true, label: "James Cook · WR · TEN" },
      ]),
    }),
  );
});

test("one row per player-game: Purdy's Week 15 is one row of 4 videos across a raw page boundary; Curtain Call leads; a pick is kept", async ({ page, isMobile }, info) => {
  await page.goto(`/film?${CTX}`);
  await expect(page).toHaveURL(/season=2026/);
  await expect(page).toHaveURL(/week=15/);
  await expect(page).toHaveURL(/auto=1/);
  await expect(page.getByTestId("film-all-weeks")).toBeVisible(); // "All weeks" in plain view
  const purdy = page.locator(`[data-key="${PURDY_WEEK15}"]`);
  await expect(purdy).toHaveCount(1);
  await expect(purdy.getByTestId("film-row-count")).toHaveText("4 videos");
  await expect(purdy).toContainText("Brock Purdy");
  await expect(purdy).toContainText("Week 15 vs LAC");
  await expect(purdy).toContainText("24 of 33");
  await expect(page.getByTestId("film-count")).toHaveText("20 of 23 shown");
  await shot(page, isMobile ? "phone-results" : "desktop-room", info.project.name);
  // the next page of GROUPS: no Purdy twice, three more players
  await page.getByTestId("film-more-btn").click();
  await expect(rows(page)).toHaveCount(23);
  await expect(page.locator(`[data-key="${PURDY_WEEK15}"]`)).toHaveCount(1);
  await expect(page.locator("iframe")).toHaveCount(isMobile ? 0 : 1); // desktop: the first row plays; a phone: results first

  await purdy.click();
  await expect(page).toHaveURL(/who=00-0037834/);
  await expect(page).toHaveURL(/vs=2026_15_SF_LAC/);
  await expect(page.getByTestId("film-player-name")).toHaveText("Brock Purdy");
  await expect(page.getByTestId("film-player-when")).toContainText("SF · 2026 · Week 15 vs LAC");
  const sources = page.getByTestId("film-source");
  await expect(sources).toHaveCount(4);
  await expect(sources.first()).toContainText("Curtain Call Replays");
  await expect(sources.first().getByTestId("film-source-lead")).toBeVisible();
  await expect(sources.first()).toContainText("Uploader says: every snap");
  await expect(page.locator('[data-testid="film-source"][data-video="fixtStack15"]')).toContainText("Analysis");
  await expect(page.locator('[data-testid="film-source"][data-video="fixtStack15"]')).toContainText("All-22");
  await expect(page.locator('[data-testid="film-source"][data-video="fixtNFLpd15"]')).toContainText("Highlights");
  await oneFrame(page, "fixtCurtn15");
  await expect(page.getByTestId("film-now")).toContainText("Uploaded by Curtain Call Replays on YouTube");

  // the user's pick stays: through a reload and a trip to another game and Back
  await page.locator('[data-testid="film-source"][data-video="WjMnL5Cl3Wc"]').click();
  await expect(page).toHaveURL(/v=WjMnL5Cl3Wc/);
  await oneFrame(page, "WjMnL5Cl3Wc");
  await expect(page.getByTestId("film-now")).toContainText("Uploaded by NBC Sports on YouTube");
  await page.evaluate(() => window.scrollTo(0, 0));
  await shot(page, isMobile ? "phone-panel" : "desktop-purdy", info.project.name);
  await page.reload();
  await oneFrame(page, "WjMnL5Cl3Wc");
  await expect(page.locator('[data-testid="film-source"][data-video="WjMnL5Cl3Wc"]')).toHaveAttribute("aria-pressed", "true");
});

test("a deep link selects its game past page one; a vanished upload is said, with the game's other sources", async ({ page }) => {
  // Cook's Week 12 is not in the Week 15 list: found through his own groups
  await page.goto(`/film?${CTX}&season=2026&week=15&who=00-0037248&vs=2026_12_KC_BUF&v=SUT1M56jxsc`);
  await expect(page.getByTestId("film-player-name")).toHaveText("James Cook");
  await oneFrame(page, "SUT1M56jxsc");
  // a deep link with the player filter
  await page.goto(`/film?${CTX}&player=00-0037834&vs=2026_15_SF_LAC&v=WjMnL5Cl3Wc`);
  await oneFrame(page, "WjMnL5Cl3Wc");
  // the upload has gone: said, and the lead plays
  await page.goto(`/film?${CTX}&player=00-0037834&vs=2026_15_SF_LAC&v=fixtGone001`);
  await expect(page.getByTestId("film-gone")).toContainText("no longer available");
  await oneFrame(page, "fixtCurtn15");
  await expect(page.getByTestId("film-source")).toHaveCount(4);
});

test("an automatic week widens on a player search; an explicit week stays and offers every week", async ({ page }) => {
  await page.goto(`/film?${CTX}`);
  await expect(page).toHaveURL(/auto=1/);
  await page.getByTestId("film-player-input").fill("Cook");
  const opts = page.getByTestId("film-player-opt");
  await expect(opts).toHaveCount(2); // two players of one name: two choices, each with position and team
  await expect(opts.nth(0)).toContainText("RB · BUF");
  await expect(opts.nth(1)).toContainText("WR · TEN");
  await opts.nth(0).click();
  await expect(page).toHaveURL(/player=00-0037248/);
  await expect(page.getByTestId("film-widened")).toBeVisible();
  await expect(rows(page)).toHaveCount(1);
  await expect(rows(page).first()).toContainText("Week 12 vs KC");
  await expect(page.getByTestId("film-player-chip")).toContainText("James Cook");

  // an explicit week: kept; empty → "Show all weeks for James Cook"
  await page.goto(`/film?${CTX}&season=2026&week=15`);
  await page.getByTestId("film-player-input").fill("Cook");
  await page.getByTestId("film-player-opt").first().click();
  await expect(page).toHaveURL(/week=15/);
  const all = page.getByTestId("film-all-weeks-for");
  await expect(all).toHaveText(/^Show all weeks for James Cook( \(\d+ games?\))?$/);
  await all.click();
  await expect(page).toHaveURL(/week=all/);
  await expect(page).toHaveURL(/player=00-0037248/);
  await expect(rows(page)).toHaveCount(1);
});

test("college: an exact opponent from the API (Texas is not Texas State), the right total from page two of the raw catalog", async ({ page, isMobile }, info) => {
  await page.goto(`/film?level=college&${CTX}`);
  await expect(page.getByTestId("film-mode-college")).toHaveAttribute("aria-pressed", "true");
  // ---- DY-11: the college room opens on the player-season list; an opponent is a game search (the grouped view)
  await expect(page.getByTestId("film-college-count")).toHaveText("4 of 4 prospect seasons with film"); // the recorded film_prospects.json
  await page.getByTestId("film-opponent").selectOption("Texas State");
  await expect(page).toHaveURL(/opponent=Texas\+State/);
  await expect(page.getByTestId("film-count")).toHaveText("1 of 1 shown");
  await expect(rows(page).first()).toContainText("Fixture Prospect 23");
  await page.getByTestId("film-opponent").selectOption("Texas");
  await expect(page.getByTestId("film-count")).toHaveText("1 of 1 shown");
  await expect(rows(page).first()).toContainText("Jeremiah Smith");
  await expect(rows(page).first()).toContainText("vs Texas");
  await shot(page, "college", info.project.name);
  if (isMobile) await rows(page).first().click();
  await oneFrame(page, "_PMMwjYph0I");
  await expect(page.getByTestId("film-prospect")).toHaveAttribute("href", "/prospects/2027/5079720");
});

test("the Big Board's ▶ opens Smith's film (2025 reel and 2026 Texas game) and Back restores the board", async ({ page, isMobile }) => {
  // the fixture board has no film count for Smith: give him one (the library has his two uploads)
  const board = JSON.parse(readFileSync(join(FIXTURES, "prospects.json"), "utf8")) as { rows: { athlete_id: string; film?: number }[] };
  for (const r of board.rows) if (r.athlete_id === "5079720") r.film = 2;
  await page.route(/\/api\/prospects(\?|$)/, (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify(board) }));
  await page.goto(`/prospects?class=2027&format=1qb&level=FBS&${CTX}`);
  const tape = page.getByTestId(isMobile ? "pr-tape-phone" : "pr-tape").filter({ hasText: "Film of Jeremiah Smith" });
  await expect(tape).toHaveCount(1);
  await tape.scrollIntoViewIfNeeded();
  const y = await page.evaluate(() => window.scrollY);
  expect(y).toBeGreaterThan(0);
  await tape.click();
  await expect(page).toHaveURL(/\/film\?level=college&player=2027(%3A|:)5079720/);
  // ---- DY-11: a prospect opens on his reel and game log (docs/COLLEGE_FILM.md § 4)
  await expect(page.getByTestId("film-player-name")).toHaveText("Jeremiah Smith");
  await expect(page.getByTestId("cl-log-title")).toHaveText("2025 game log");
  if (!isMobile) await oneFrame(page, "MhacadRYgpQ");
  // one of his games, no retyping
  await page.getByTestId("cl-rows").getByTestId("cl-row").filter({ hasText: "Minnesota" }).getByTestId("cl-watch").click();
  await oneFrame(page, "qokZfHPgVa4");
  await page.goBack();
  await expect(page).toHaveURL(/\/film\?level=college&player=/);
  await expect(page).not.toHaveURL(/vs=/);
  await page.goBack();
  await expect(page).toHaveURL(/\/prospects\?class=2027&format=1qb&level=FBS/);
  await expect(tape).toBeVisible();
  await expect.poll(() => page.evaluate(() => window.scrollY)).toBeGreaterThan(y - 40);
});

test("a phone: results first, a focused viewing panel, Back to results restores the scroll and the row", async ({ page, isMobile }, info) => {
  test.skip(!isMobile, "phone layout");
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(`/film?${CTX}`);
  await expect(page.getByTestId("film-filters")).toBeVisible();
  await expect(page.getByTestId("film-player-input")).toBeVisible();
  await expect(page.getByTestId("film-week")).toBeVisible();
  await expect(page.getByTestId("film-filters-toggle")).toBeVisible();
  await expect(page.getByTestId("film-chips")).toBeVisible(); // "Week 15 · latest with film"
  await expect(page.getByTestId("film-q")).toBeHidden(); // behind Filters
  await page.getByTestId("film-filters-toggle").click();
  await expect(page.getByTestId("film-q")).toBeVisible();
  await page.getByTestId("film-filters-toggle").click();
  await expect(page.locator("iframe")).toHaveCount(0);
  const row = rows(page).nth(12);
  await row.scrollIntoViewIfNeeded();
  const key = await row.getAttribute("data-key");
  const y = await page.evaluate(() => window.scrollY);
  expect(y).toBeGreaterThan(200);
  await row.click();
  // the focused panel: Back to results on top, the video, no list under it
  await expect(page.getByTestId("film-back")).toBeInViewport();
  await expect(page.getByTestId("film-results")).toBeHidden();
  await expect(page.getByTestId("film-filters")).toBeHidden();
  await expect(page.getByTestId("film-player-name")).toBeFocused();
  await expect(page.locator("iframe")).toHaveCount(1);
  await expect(page.getByTestId("film-now")).toBeVisible();
  await shot(page, "phone-focused", info.project.name);
  await page.getByTestId("film-back").click();
  await expect(page.getByTestId("film-results")).toBeVisible();
  await expect(page.locator("iframe")).toHaveCount(0);
  await expect(page.locator(`[data-key="${key}"]`)).toBeFocused();
  await expect.poll(() => page.evaluate(() => window.scrollY)).toBeGreaterThan(y - 40);
  // the browser's Back from a pick does the same
  await rows(page).nth(3).click();
  await expect(page.getByTestId("film-back")).toBeVisible();
  await page.goBack();
  await expect(page.getByTestId("film-results")).toBeVisible();
  await expect(rows(page).nth(3)).toBeFocused();
});

test("league scopes: only with a league and a team; the private scope reads with its league and leaves the URL clean", async ({ page }) => {
  await page.goto(`/film?week=all`);
  await expect(page.getByTestId("film-room")).toBeVisible();
  await expect(page.getByTestId("film-scope")).toHaveCount(0);
  await page.goto(`/film?${CTX}&week=all`);
  await expect(page.getByTestId("film-scope")).toBeVisible();
  await expect(page.getByTestId("film-scope-watchlist")).toHaveCount(0); // not signed in
  const asked: string[] = [];
  page.on("request", (r) => r.url().includes("/api/film/groups") && asked.push(r.url()));
  await page.getByTestId("film-scope-my_team").click();
  await expect(page).toHaveURL(/scope=my_team/);
  await expect(rows(page)).toHaveCount(3);
  await expect(page.getByTestId("film-list")).not.toContainText("Brock Purdy");
  expect(asked.some((u) => u.includes("scope=my_team") && u.includes(`league=${TEST_LEAGUE}`) && u.includes("team=3"))).toBe(true);
  expect(page.url()).not.toMatch(/00-0034857|00-0037248/); // no roster in the URL
  await page.getByTestId("film-scope-opponent").click();
  await expect(page.getByTestId("film-scope-opponent")).toHaveText("My opponent (Week 15)");
  await expect(rows(page)).toHaveCount(1);
  await expect(rows(page).first()).toContainText("Brock Purdy");
});

test("Player card from the selected game opens the drawer's Film tab; no second frame under it", async ({ page, isMobile }) => {
  test.skip(isMobile, "desktop: the drawer over the room");
  await page.goto(`/film?${CTX}&player=00-0037834&vs=2026_15_SF_LAC&v=WjMnL5Cl3Wc`);
  await oneFrame(page, "WjMnL5Cl3Wc");
  await page.getByTestId("film-player-card").click();
  await expect(page).toHaveURL(/pane=00-0037834/);
  await expect(page).toHaveURL(/tab=film/);
  await expect(page).toHaveURL(/v=WjMnL5Cl3Wc/);
  await expect(page.getByTestId("film-in-card")).toBeVisible();
  expect(await page.locator("iframe").count()).toBeLessThanOrEqual(1);
});
