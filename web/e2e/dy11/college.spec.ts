// ---- DY-11: the college game log on a prospect's page and in the College Film Room (docs/COLLEGE_FILM.md § 4), on
// the hand-written fixtures (web/fixtures/college_log_2027_5079720*.json, film_prospects.json; e2e/fixtures.ts serves
// them). Never a real video: youtube-nocookie is aborted. Widths 320, 390 (phones: the sheet) and 1280 (the player
// beside the log):
//   npm run build && npx playwright test --config playwright.dy11.config.ts      (SHOTS_DIR for the screenshots)
import { expect, test, type Page } from "@playwright/test";
import { join } from "node:path";
import { serveFixtures, TEST_LEAGUE } from "../fixtures";

const SHOTS = process.env.SHOTS_DIR ?? join(import.meta.dirname, "..", ".out");
const shot = (page: Page, name: string, project: string) => page.screenshot({ path: join(SHOTS, `dy11-${name}-${project}.png`), fullPage: false });
const CTX = `league=${TEST_LEAGUE}&team=3`;
const SMITH = `/prospects/2027/5079720-jeremiah-smith?${CTX}`;
const WASHINGTON = "fx2025osu04";

/** At most one frame on the screen, and when there is one, this video. */
async function oneFrame(page: Page, id: string) {
  const frames = page.locator("iframe");
  await expect(frames).toHaveCount(1);
  const src = new URL((await frames.getAttribute("src")) ?? "about:blank");
  expect(`${src.origin}${src.pathname}`).toBe(`https://www.youtube-nocookie.com/embed/${id}`);
}
const sheetMode = (page: Page) => (page.viewportSize()?.width ?? 1300) < 1024;
const row = (page: Page, opp: string) => page.getByTestId("cl-rows").getByTestId("cl-row").filter({ hasText: opp });
async function noSideScroll(page: Page) {
  const [sw, w] = await page.evaluate(() => [document.documentElement.scrollWidth, window.innerWidth]);
  expect(sw).toBeLessThanOrEqual(w);
}

test.beforeEach(async ({ context }) => {
  await context.route(/youtube-nocookie\.com/, (route) => route.abort());
  await context.route(/i\.ytimg\.com/, (route) => route.abort());
  await serveFixtures(context);
});

test("the profile: the dated reel and the game log under the identity; With film (2); Rutgers says No stat line", async ({ page }, info) => {
  await page.goto(SMITH);
  await expect(page.getByTestId("pr-profile-name")).toHaveText("Jeremiah Smith");
  await expect(page.getByTestId("pr-watch-reel")).toHaveText(/Watch 2025 season highlights/);
  await expect(page.getByTestId("pr-game-log")).toHaveText("2025 game log");
  await expect(page.getByTestId("pr-newer-log")).toHaveText("2026 game log");
  await expect(page.getByTestId("cl-log-title")).toHaveText("2025 game log");
  await expect(page.getByTestId("cl-log-sub")).toHaveText("Film for 2 of 13 games with stats");
  await expect(page.getByTestId("cl-totals-year")).toContainText("2025 season");
  await expect(page.getByTestId("cl-totals")).toContainText("1,243");
  const rows = page.getByTestId("cl-rows").getByTestId("cl-row");
  await expect(rows).toHaveCount(14);
  await expect(rows.first()).toContainText("vs Texas");
  await expect(rows.first()).toContainText("W 14–7");
  await expect(row(page, "Washington")).toContainText("at Washington");
  await expect(row(page, "Washington").getByTestId("cl-credit")).toContainText("Football Junkies");
  await expect(row(page, "Minnesota").getByTestId("cl-credit")).toContainText("Uploader says: every target");
  await expect(row(page, "Indiana").getByTestId("cl-round")).toHaveText("Big Ten Championship");
  await expect(row(page, "Indiana").getByTestId("cl-date")).toHaveText("Dec 6 · Neutral");
  await expect(row(page, "Miami").getByTestId("cl-date")).toHaveText("Dec 31 · Neutral"); // the New York date, not Jan 1
  await expect(row(page, "Miami").getByTestId("cl-round")).toHaveText("CFP Quarterfinal · Cotton Bowl");
  // a game with no box row: said in words, never zeros, never DNP
  const rutgers = row(page, "Rutgers");
  await expect(rutgers).toHaveAttribute("data-status", "no_stats");
  await expect(rutgers.getByTestId("cl-status")).toHaveText("No stat line");
  await expect(rutgers.getByTestId("cl-nofilm")).toHaveText("—");
  await expect(page.getByTestId("cl-watch")).toHaveCount(2);
  // the player: one frame beside the log from 1024 px; none on a phone until Watch
  if (sheetMode(page)) await expect(page.locator("iframe")).toHaveCount(0);
  else await oneFrame(page, "MhacadRYgpQ");
  await noSideScroll(page);
  await shot(page, "profile", info.project.name);
  await page.getByTestId("cl-log-title").scrollIntoViewIfNeeded();
  await shot(page, "profile-log", info.project.name);

  // With film: the two filmed games, in order; the filter is in the URL, in place
  await page.getByTestId("cl-filter-film").click();
  await expect(page.getByTestId("cl-filter-film")).toHaveText("With film (2)");
  await expect(page).toHaveURL(/log=film/);
  await expect(rows).toHaveCount(2);
  await expect(rows.nth(0)).toContainText("at Washington");
  await expect(rows.nth(1)).toContainText("vs Minnesota");
  await page.getByTestId("cl-filter-all").click();
  await expect(rows).toHaveCount(14);
});

test("Watch opens the Washington clip with 8/81/1; Back returns to the row", async ({ page }, info) => {
  await page.goto(SMITH);
  const wash = row(page, "Washington");
  await wash.scrollIntoViewIfNeeded();
  // the action stays on screen at every width
  const box = await wash.getByTestId("cl-watch").boundingBox();
  const width = page.viewportSize()!.width;
  expect(box).not.toBeNull();
  expect(box!.x + box!.width).toBeLessThanOrEqual(width);
  const y = await page.evaluate(() => window.scrollY);
  await wash.getByTestId("cl-watch").click();
  await expect(page).toHaveURL(new RegExp(`vs=${WASHINGTON}`));
  await expect(page).toHaveURL(/v=uhhIivA-4wE/);
  const where = sheetMode(page) ? page.getByTestId("cl-sheet") : page.getByTestId("cl-panel");
  await expect(where.getByTestId("cl-sel-head")).toHaveText("Jeremiah Smith at Washington");
  await expect(where.getByTestId("cl-sel-line")).toHaveText("W 24–6 · 8 rec · 81 yds · 1 TD");
  await expect(where.getByTestId("cl-film-uploader")).toContainText("Uploaded by Football Junkies on YouTube");
  await expect(where.getByTestId("cl-film-uploader").getByRole("link")).toHaveAttribute("href", "https://www.youtube.com/channel/UCuWgxnaS2jY0Tr0z5PzvQlw");
  await expect(where.getByTestId("cl-film-watch")).toHaveAttribute("href", "https://www.youtube.com/watch?v=uhhIivA-4wE");
  await oneFrame(page, "uhhIivA-4wE");
  if (sheetMode(page)) {
    await expect(page.getByTestId("cl-sheet")).toBeVisible();
    await expect(page.getByTestId("cl-sheet-close")).toBeInViewport();
  } else {
    await expect(wash).toHaveAttribute("aria-current", "true");
    await expect(page.getByTestId("cl-back-reel")).toHaveText("Back to 2025 season reel");
  }
  await noSideScroll(page);
  await shot(page, "watch-washington", info.project.name);
  // the browser's Back: the selection closes, the row's Watch has the focus, the page has not moved
  await page.goBack();
  await expect(page).not.toHaveURL(/vs=/);
  await expect(page.getByTestId("cl-sheet")).toHaveCount(0);
  await expect(wash.getByTestId("cl-watch")).toBeFocused();
  await expect.poll(() => page.evaluate(() => window.scrollY)).toBeGreaterThan(y - 40);
  if (!sheetMode(page)) await oneFrame(page, "MhacadRYgpQ");
  else await expect(page.locator("iframe")).toHaveCount(0);
  // a deep link opens the same game; "Back to season reel" (desktop) or the close button (a phone) leaves it
  await page.goto(`${SMITH}&vs=${WASHINGTON}&v=uhhIivA-4wE`);
  await oneFrame(page, "uhhIivA-4wE");
  if (sheetMode(page)) {
    await page.getByTestId("cl-sheet-close").click();
    await expect(page.getByTestId("cl-sheet")).toHaveCount(0);
  } else {
    await page.getByTestId("cl-back-reel").click();
    await oneFrame(page, "MhacadRYgpQ");
  }
  await expect(page).not.toHaveURL(/vs=/);
});

test("the season reel on a phone opens in the sheet with its year; desktop plays it beside the log", async ({ page }, info) => {
  await page.goto(SMITH);
  await page.getByTestId("pr-watch-reel").click();
  if (sheetMode(page)) {
    await expect(page.getByTestId("cl-sheet")).toBeVisible();
    await expect(page.getByTestId("cl-sheet").getByTestId("cl-sel-head")).toHaveText("2025 season highlights");
    await oneFrame(page, "MhacadRYgpQ");
    await shot(page, "reel-sheet", info.project.name);
    await page.goBack();
    await expect(page.getByTestId("cl-sheet")).toHaveCount(0);
  } else {
    await expect(page.getByTestId("cl-panel").getByTestId("cl-sel-head")).toHaveText("2025 season highlights");
    await oneFrame(page, "MhacadRYgpQ");
  }
});

test("the 2026 game log is its own action; a season with no reel offers the 2025 reel by its year", async ({ page }, info) => {
  await page.goto(SMITH);
  await page.getByTestId("pr-newer-log").click();
  await expect(page).toHaveURL(/season=2026/);
  await expect(page.getByTestId("cl-log-title")).toHaveText("2026 game log");
  await expect(page.getByTestId("cl-no-reel")).toContainText("No 2026 season reel yet.");
  await expect(page.getByTestId("cl-older-reel")).toHaveText("Watch the 2025 season highlights (an older season) ›");
  await expect(page.getByTestId("pr-watch-reel")).toHaveCount(0); // the 2025 reel is never presented as 2026's
  await expect(page.getByTestId("pr-older-reel")).toContainText("2025 season highlights (an older season)");
  await expect(page.getByTestId("cl-totals-year")).toContainText("2026 season");
  // Back: the 2025 log again
  await page.goBack();
  await expect(page.getByTestId("cl-log-title")).toHaveText("2025 game log");
  // a direct link to 2026: the same explicitly dated link, to the 2025 season
  await page.goto(`${SMITH}&season=2026`);
  await expect(page.getByTestId("cl-older-reel")).toHaveAttribute("href", /season=2025/);
  if (!sheetMode(page)) {
    // the season's latest game with film plays, said as such
    await oneFrame(page, "_PMMwjYph0I");
    await expect(page.getByTestId("cl-panel").getByTestId("cl-sel-head")).toHaveText("Jeremiah Smith vs Texas");
  }
  await shot(page, "season-2026", info.project.name);
  await page.getByTestId("cl-older-reel").click();
  await expect(page).toHaveURL(/season=2025/);
  await expect(page.getByTestId("cl-log-title")).toHaveText("2025 game log");
});

test("Production: Season totals / Game log, each season by its year; a prospect with no log keeps the older page", async ({ page }) => {
  await page.goto(SMITH);
  await expect(page.getByTestId("pr-prod-tabs-log")).toHaveAttribute("aria-pressed", "true");
  await page.getByTestId("pr-prod-tabs-totals").click();
  await expect(page).toHaveURL(/prod=totals/);
  await expect(page.getByTestId("pr-totals-year")).toHaveText("2026 season");
  await expect(page.getByTestId("pr-sheet-stats")).toContainText("Receiving");
  const seasons = page.getByTestId("pr-seasons").locator("li");
  await expect(seasons).toHaveCount(2);
  await expect(seasons.nth(1)).toContainText("2025");
  await expect(seasons.nth(1)).toContainText("13 games with stats · 2 with film · 87 rec · 1,243 yds · 12 TD");
  await expect(page.getByTestId("cl-view")).toHaveCount(0);
  await expect(page.locator("iframe")).toHaveCount(0);
  await page.getByTestId("pr-game-log").click();
  await expect(page.getByTestId("cl-log-title")).toBeVisible();
  // the ranking boxes stay
  await expect(page.getByTestId("pr-profile-ranks")).toBeVisible();
});

test("the College Film Room: the player-season list first; a prospect opens his reel and log; a game search stays grouped", async ({ page }, info) => {
  await page.goto(`/film?level=college&${CTX}`);
  const list = page.getByTestId("film-college-row");
  await expect(page.getByTestId("film-college-count")).toHaveText("20 of 25 prospect seasons with film");
  await expect(list.first()).toContainText("Jeremiah Smith");
  await expect(list.first().getByTestId("film-college-season")).toHaveText("2025 season");
  await expect(list.first()).toContainText("Season reel · 2 games with film");
  await noSideScroll(page);
  await shot(page, "room-list", info.project.name);
  // a filter: the list again, from the API's facets
  if (sheetMode(page)) await page.getByTestId("film-filters-toggle").click();
  await page.getByTestId("film-school").selectOption("Ohio State");
  await expect(page).toHaveURL(/school=Ohio\+State/);
  await expect(list).toHaveCount(2);
  await list.first().click();
  await expect(page).toHaveURL(/player=2027(%3A|:)5079720/);
  await expect(page).toHaveURL(/season=2025/);
  await expect(page.getByTestId("film-player-name")).toHaveText("Jeremiah Smith");
  await expect(page.getByTestId("cl-log-title")).toHaveText("2025 game log");
  await expect(page.getByTestId("film-prospect")).toHaveAttribute("href", "/prospects/2027/5079720-jeremiah-smith");
  await row(page, "Minnesota").getByTestId("cl-watch").click();
  await oneFrame(page, "qokZfHPgVa4");
  await expect((sheetMode(page) ? page.getByTestId("cl-sheet") : page.getByTestId("cl-panel")).getByTestId("cl-sel-line")).toHaveText("W 42–3 · 7 rec · 67 yds · 2 TD");
  await shot(page, "room-player", info.project.name);
  await page.goBack();
  await page.getByTestId("film-college-back").click();
  await expect(page).not.toHaveURL(/player=/);
  await expect(list).toHaveCount(2); // the school filter is kept
  // an explicit game search: the grouped view
  await page.goto(`/film?level=college&${CTX}&opponent=Texas`);
  await expect(page.getByTestId("film-count")).toHaveText("1 of 1 shown");
  await expect(page.getByTestId("film-list").getByTestId("film-row").first()).toContainText("Jeremiah Smith");
});
