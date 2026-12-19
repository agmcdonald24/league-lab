// ---- PR 1 (ISAF mobile navigation · roster first, the archive apparent): Team opens on the roster with its starters on
// the first screen, one tap to Team Film (NFL · the season · My team · every week), Every roster on League, another
// manager's roster marked as such, the Film Room's "All weeks" with its count (a week with nothing included), and the
// roster's place and filters kept through a player's card, its Film tab and Back.
//   npm run build && npx playwright test --config playwright.fixtures.config.ts e2e/pr1/team.spec.ts
import { expect, test, type Page } from "@playwright/test";
import { join } from "node:path";
import { serveDecisions } from "../decisions-fixtures";
import { DYNASTY, SCRUBS, serveFixtures, TEST_LEAGUE } from "../fixtures";

const SHOTS = process.env.SHOTS_DIR ?? join(import.meta.dirname, "..", ".out");
const shot = (page: Page, name: string, project: string) => page.screenshot({ path: join(SHOTS, `pr1-${name}-${project}.png`) });

test.beforeEach(async ({ context }) => {
  await context.route(/youtube-nocookie\.com/, (route) => route.abort());
  await serveFixtures(context);
  await serveDecisions(context); // /api/team, /api/league and the other decision screens
});

async function noSidewaysScroll(page: Page) {
  const { sw, iw } = await page.evaluate(() => ({ sw: document.documentElement.scrollWidth, iw: window.innerWidth }));
  expect(sw, "page wider than the screen").toBeLessThanOrEqual(iw);
}

for (const [league, team, name] of [
  [DYNASTY, 12, "dynasty"],
  [SCRUBS, 2, "redraft"],
] as const) {
  test(`Team (${name}): the roster first — starters on the first screen, then bench, IR, taxi; analysis collapsed`, async ({ page }, info) => {
    await page.goto(`/team?league=${league}&team=${team}`);
    await expect(page.getByTestId("team-label")).toContainText("My Team");
    await expect(page.getByTestId("team-name")).toBeVisible();
    const starters = page.getByTestId("roster-section-starters");
    await expect(starters).toBeVisible();
    // the first starter is on the first screen (390 × 844 on the phone project), not thousands of pixels down
    const first = await page.getByTestId("roster-starter").first().boundingBox();
    const vh = page.viewportSize()!.height;
    expect(first, "a starter row").not.toBeNull();
    expect(first!.y + first!.height).toBeLessThanOrEqual(vh);
    await expect(page.getByTestId("roster-section-bench")).toBeVisible();
    if (league === DYNASTY) {
      await expect(page.getByTestId("roster-section-ir")).toContainText("IR");
      await expect(page.getByTestId("roster-section-taxi")).toContainText("Taxi squad");
      await expect(page.getByTestId("roster-section-taxi").getByTestId("roster-unplayable")).toHaveCount(3);
    } else {
      await expect(page.getByTestId("roster-section-taxi")).toHaveCount(0); // a redraft league has no taxi squad
    }
    // Team Film and the watchlist one tap away; the analysis is there, collapsed
    await expect(page.getByTestId("team-film-link")).toBeVisible();
    await expect(page.getByTestId("team-watchlist-link")).toBeVisible();
    await expect(page.getByTestId("team-analysis")).toBeVisible();
    await expect(page.getByTestId("team-tiles")).toBeHidden();
    await expect(page.getByTestId("team-league")).toHaveCount(0); // Every roster lives on League now
    await noSidewaysScroll(page);
    await shot(page, `team-${name}`, info.project.name);
    await page.getByTestId("team-analysis").locator("summary").first().click();
    await expect(page.getByTestId("team-tiles")).toBeVisible();
    await expect(page.getByTestId("team-slots")).toBeVisible();
  });
}

test("Team Film: one tap opens NFL, the season, My team, every week; games counted apart from videos", async ({ page }, info) => {
  await page.goto(`/team?league=${DYNASTY}&team=12`);
  await page.getByTestId("team-film-link").click();
  await expect(page).toHaveURL(/\/film\?/);
  const url = new URL(page.url());
  expect(url.searchParams.get("season")).toBe("2026");
  expect(url.searchParams.get("week")).toBe("all");
  expect(url.searchParams.get("scope")).toBe("my_team");
  expect(url.searchParams.get("league")).toBe(DYNASTY);
  expect(url.searchParams.get("team")).toBe("12");
  expect(url.searchParams.get("level")).toBeNull(); // NFL
  await expect(page.getByTestId("film-scope-my_team")).toHaveAttribute("aria-pressed", "true");
  // the fixture roster (Allen, Cook) has film only in older weeks: 14, 12 and 2 — all three games, every week
  await expect(page.getByTestId("film-list").getByTestId("film-row")).toHaveCount(3);
  await expect(page.getByTestId("film-answer")).toHaveText("3 games · 3 videos · NFL · 2026, every week");
  await expect(page.getByTestId("film-all-weeks")).toHaveCount(0); // already every week
  await shot(page, "team-film", info.project.name);
  // Back returns to the roster
  await page.goBack();
  await expect(page).toHaveURL(/\/team\?/);
  await expect(page.getByTestId("roster-section-starters")).toBeVisible();
});

test("Film only in an older week: an explicit week stays, with All weeks and its count; the general room keeps the latest week", async ({ page }, info) => {
  const CTX = `league=${TEST_LEAGUE}&team=3`;
  // the general Film Room: the latest week with film, automatically
  await page.goto(`/film?${CTX}`);
  await expect(page).toHaveURL(/week=15/);
  await expect(page).toHaveURL(/auto=1/);
  await expect(page.getByTestId("film-all-weeks-count")).toHaveText(/^·\s*\d+$/);
  // My team in that week: nothing — the archive is one tap away, counted
  await page.getByTestId("film-scope-my_team").click();
  await expect(page.getByTestId("film-empty")).toBeVisible();
  await expect(page.getByTestId("film-empty-all-weeks")).toHaveText("All weeks · 3 games");
  await expect(page.getByTestId("film-all-weeks-count")).toHaveText(/^·\s*3$/);
  // an explicitly chosen week stays chosen, even with nothing in it
  await page.getByTestId("film-week").selectOption("15");
  await expect(page).toHaveURL(/week=15/);
  await expect(page).not.toHaveURL(/auto=1/);
  await expect(page.getByTestId("film-empty-all-weeks")).toHaveText("All weeks · 3 games");
  await page.reload();
  await expect(page).toHaveURL(/week=15/);
  await expect(page.getByTestId("film-empty")).toBeVisible();
  await shot(page, "film-empty-week", info.project.name);
  await page.getByTestId("film-empty-all-weeks").click();
  await expect(page).toHaveURL(/week=all/);
  await expect(page.getByTestId("film-list").getByTestId("film-row")).toHaveCount(3);
  await expect(page.getByTestId("film-answer")).toContainText("3 games · 3 videos");
  // a week with film for My team: picked explicitly, it stays (no widening, no automatic jump)
  await page.getByTestId("film-week").selectOption("14");
  await expect(page.getByTestId("film-list").getByTestId("film-row")).toHaveCount(1);
  await expect(page).toHaveURL(/week=14/);
  await expect(page.getByTestId("film-all-weeks-count")).toHaveText(/^·\s*3$/);
});

test("a league change recomputes the results and keeps My team and All weeks", async ({ page }) => {
  const asked: string[] = [];
  page.on("request", (r) => {
    if (r.url().includes("/api/film/groups")) asked.push(r.url());
  });
  await page.goto(`/film?league=${DYNASTY}&team=12&season=2026&week=all&scope=my_team`);
  await expect(page.getByTestId("film-list").getByTestId("film-row")).toHaveCount(3);
  expect(asked.some((u) => u.includes(`league=${DYNASTY}`) && u.includes("scope=my_team"))).toBe(true);
  // the switcher rewrites the league and team in place (the app's own setParams)
  asked.length = 0;
  await page.evaluate(
    ([l]) => {
      const u = new URL(location.href);
      u.searchParams.set("league", l);
      u.searchParams.set("team", "2");
      history.pushState(history.state, "", u.pathname + u.search);
      dispatchEvent(new PopStateEvent("popstate", { state: history.state }));
    },
    [SCRUBS],
  );
  await expect.poll(() => asked.some((u) => u.includes(`league=${SCRUBS}`) && u.includes("team=2") && u.includes("scope=my_team"))).toBe(true);
  const url = new URL(page.url());
  expect(url.searchParams.get("scope")).toBe("my_team");
  expect(url.searchParams.get("week")).toBe("all");
  expect(url.searchParams.get("season")).toBe("2026");
  await expect(page.getByTestId("film-list").getByTestId("film-row")).toHaveCount(3);
});

test("Every roster on League; another manager's roster is marked and never changes My Team", async ({ page }, info) => {
  await page.goto(`/league?league=${DYNASTY}&team=12`);
  await page.getByTestId("league-views-rosters").click();
  await expect(page).toHaveURL(/view=rosters/);
  const bars = page.getByTestId("league-bar");
  await expect(bars).toHaveCount(12);
  await expect(page.locator('[data-testid="league-bar"][data-yours="1"]')).toHaveCount(1);
  await page.locator('[data-testid="league-bar"][data-roster="8"]').click();
  await expect(page).toHaveURL(/\/team\?/);
  const url = new URL(page.url());
  expect(url.searchParams.get("roster")).toBe("8");
  expect(url.searchParams.get("team")).toBe("12"); // My Team unchanged
  await expect(page.getByTestId("team")).toHaveAttribute("data-viewing", "other");
  await expect(page.getByTestId("team-label")).toContainText("Another manager's roster");
  await expect(page.getByTestId("team-other")).toContainText("does not change it");
  await expect(page.getByTestId("team-film-link")).toHaveCount(0);
  await expect(page.getByTestId("roster-section-starters")).toBeVisible();
  await shot(page, "team-other", info.project.name);
  await page.getByTestId("team-back-mine").click();
  await expect(page.getByTestId("team")).toHaveAttribute("data-viewing", "mine");
  await expect(page.getByTestId("team-label")).toContainText("My Team");
  expect(new URL(page.url()).searchParams.get("roster")).toBeNull();
});

test("Back from a player's Film tab returns to the same roster position and filters", async ({ page }) => {
  await page.goto(`/team?league=${DYNASTY}&team=12&roster=8`);
  await expect(page.getByTestId("roster-section-bench")).toBeVisible();
  const row = page.getByTestId("roster-section-bench").getByTestId("roster-bench").nth(3);
  await row.scrollIntoViewIfNeeded();
  await page.evaluate(() => window.scrollBy(0, 120));
  const y0 = await page.evaluate(() => window.scrollY);
  expect(y0).toBeGreaterThan(100);
  const before = page.url();
  await row.locator("a").first().click();
  await expect(page).toHaveURL(/pane=/);
  const film = page.getByTestId("drawer-tab-film");
  await expect(film).toBeVisible();
  await film.click();
  await expect(film).toHaveAttribute("aria-selected", "true");
  // Back (as many steps as the drawer took) lands on the roster as it was
  for (let i = 0; i < 3 && page.url() !== before; i++) await page.goBack();
  expect(page.url()).toBe(before);
  await expect(page.getByTestId("team-label")).toContainText("Another manager's roster");
  await expect.poll(() => page.evaluate(() => window.scrollY)).toBeGreaterThan(y0 - 4);
  expect(Math.abs((await page.evaluate(() => window.scrollY)) - y0)).toBeLessThanOrEqual(4);
});
