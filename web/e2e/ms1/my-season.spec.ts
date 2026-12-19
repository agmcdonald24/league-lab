// ---- MS-1 (My Season, Release 1; docs/MY_SEASON.md) on fixtures: web/fixtures/my_season_<league>.json (GET
// /api/recap/mine) and my_season_replay_<league>.json (POST /api/recap/replay), recorded from the API on the synthetic
// test leagues (api/tests/fixtures/make_my_season_fixtures.py; "Team Alpha" … names):
//   redraft 9000000000000000031, Team Bravo (roster 2): 7–7, 5th of 10, 4 spots; the lead: Mahomes for Brissett in
//   weeks 1 and 3 → 9–5, 4th; either alone → 8–6, 5th (outside the cut).
//   dynasty 9000000000000000041, Team Lima (roster 12): the rookie class leads (Rivers 71%), then lineup depth.
// Screenshots: SHOTS_DIR (default e2e/.out).
import { expect, test, type Page } from "@playwright/test";
import { mkdirSync } from "node:fs";
import { join } from "node:path";
import { serveFixtures, type FixtureApi } from "../fixtures";

const SHOTS = process.env.SHOTS_DIR ?? join(import.meta.dirname, "..", ".out");
mkdirSync(SHOTS, { recursive: true });
const REDRAFT = "9000000000000000031";
const DYN = "9000000000000000041";
const mine = (league: string, team: number, extra = "") => `/recap?league=${league}&team=${team}&view=mine${extra}`;
let api: FixtureApi;
test.beforeEach(async ({ context }) => {
  api = await serveFixtures(context);
});

async function noSideScroll(page: Page) {
  const over = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  expect(over).toBeLessThanOrEqual(0);
}

test("the lineup replay: the lead solution, a swap off (8–6 outside the cut), undo, reset, the URL", async ({ page }, info) => {
  await page.goto(mine(REDRAFT, 2));
  await expect(page.getByTestId("my-season-head")).toContainText("Team Bravo");
  await expect(page.getByTestId("my-season-record")).toContainText("7–7");
  await expect(page.getByTestId("my-season-record")).toContainText("5th of 10");
  await expect(page.getByTestId("my-season-format")).toContainText("10 teams · 1QB · half PPR");
  const lead = page.getByTestId("season-lead");
  await expect(lead.getByTestId("story-tags")).toContainText("Hindsight · Weeks 1 and 3");
  await expect(lead.getByTestId("story-caveat")).toContainText("Assuming both swaps were available");
  // the replay opens with the lead solution already replayed (no POST); the League recap is not asked for
  await expect(page.getByTestId("replay-record")).toHaveText("7–7 → 9–5");
  await expect(page.getByTestId("replay-finish")).toHaveText("5th → 4th");
  await expect(page.getByTestId("replay-cut")).toContainText("inside the cut");
  await expect(page.getByTestId("replay-label")).toHaveText("Hindsight");
  expect(api.calls.some((c) => c.startsWith("/api/recap/replay"))).toBe(false);
  expect(api.calls.some((c) => c.startsWith("/api/recap?"))).toBe(false);
  const toggles = page.getByTestId("swap-toggle");
  await expect(toggles).toHaveCount(2);
  await expect(toggles.nth(0)).toHaveAttribute("aria-checked", "true");
  await expect(toggles.nth(0)).toContainText("Patrick Mahomes for Jacoby Brissett");
  const w1 = page.locator('[data-testid="replay-week"][data-week="1"]');
  await expect(w1.getByTestId("week-actual-result")).toHaveText("L");
  await expect(w1.getByTestId("week-replay-result")).toHaveText("W");
  await expect(w1).toContainText("92.34–104.75");
  await expect(w1).toContainText("122.14–104.75");
  await expect(page.getByTestId("replay-week")).toHaveCount(2); // only the changed weeks
  // the standings around the cut: you highlighted, the playoff line drawn; the other ways in listed
  await expect(page.locator('[data-testid="replay-standing"][data-you]')).toContainText("9–5");
  await expect(page.getByTestId("replay-cut-line")).toHaveCount(1);
  await expect(page.getByTestId("replay-ways")).toContainText("One way in.");
  expect(await page.getByTestId("replay-way").count()).toBeGreaterThan(1);
  await page.screenshot({ path: join(SHOTS, `ms1-lineup-${info.project.name}.png`), fullPage: true });

  // week 3 off → 8–6, outside the cut (a POST); the URL keeps the toggles
  const t3 = page.locator('[data-testid="swap-toggle"][data-week="3"]');
  await t3.click();
  await expect(t3).toHaveAttribute("aria-checked", "false");
  await expect(page.getByTestId("replay-record")).toHaveText("7–7 → 8–6");
  await expect(page.getByTestId("replay-cut")).toContainText("outside the cut");
  await expect(page.getByTestId("replay-finish")).toHaveText("5th → 5th");
  expect(new URL(page.url()).searchParams.get("weeks")).toBe("1");
  expect(api.calls.some((c) => c.startsWith("/api/recap/replay"))).toBe(true);
  await page.screenshot({ path: join(SHOTS, `ms1-lineup-off-${info.project.name}.png`), fullPage: true });

  // undo → both on again; the other one off, then Reset
  await page.getByTestId("replay-undo").click();
  await expect(page.getByTestId("replay-record")).toHaveText("7–7 → 9–5");
  await page.locator('[data-testid="swap-toggle"][data-week="1"]').click();
  await expect(page.getByTestId("replay-record")).toHaveText("7–7 → 8–6");
  await page.getByTestId("replay-reset").click();
  await expect(page.getByTestId("replay-record")).toHaveText("7–7 → 9–5");
  expect(new URL(page.url()).searchParams.get("weeks")).toBeNull();
});

test("a toggle by keyboard, a custom swap the server refuses (422 words), the League switch", async ({ page }) => {
  await page.goto(mine(REDRAFT, 2, "&weeks=1"));
  // the URL's toggles are restored
  const t3 = page.locator('[data-testid="swap-toggle"][data-week="3"]');
  await expect(t3).toHaveAttribute("aria-checked", "false");
  await expect(page.getByTestId("replay-record")).toHaveText("7–7 → 8–6");
  // keyboard: focus the week-3 switch and press Space
  await t3.focus();
  await page.keyboard.press("Space");
  await expect(t3).toHaveAttribute("aria-checked", "true");
  await expect(page.getByTestId("replay-record")).toHaveText("7–7 → 9–5");
  expect((await t3.boundingBox())!.height).toBeGreaterThanOrEqual(44);

  // a custom swap in All weeks (week 2): the fixture has no answer → 422, its words beside the swap; the old answer stays
  await page.getByTestId("all-weeks").locator("summary").first().click();
  await page.getByTestId("custom-week").selectOption("2");
  await page.getByTestId("custom-out").selectOption({ index: 2 });
  await page.getByTestId("custom-in").selectOption({ index: 1 });
  await page.getByTestId("custom-add").click();
  await expect(page.getByTestId("replay-problem")).toHaveAttribute("data-kind", "invalid");
  await expect(page.getByTestId("custom-error")).toContainText("cannot fill that starter's slot");
  await expect(page.getByTestId("replay-added-swap").getByTestId("replay-error-words")).toBeVisible();
  await expect(page.getByTestId("replay-record")).toHaveText("7–7 → 9–5");
  await page.getByTestId("replay-added-swap").getByRole("button", { name: /Remove/ }).click();
  await expect(page.getByTestId("replay-problem")).toHaveCount(0);

  // the League switch: the League recap (its own request), and Back
  await page.getByTestId("recap-view-league").click();
  await expect.poll(() => new URL(page.url()).searchParams.get("view")).toBeNull();
  await expect(page.getByTestId("my-season")).toHaveCount(0);
  await expect.poll(() => api.calls.some((c) => c.startsWith(`/api/recap?league=${REDRAFT}`))).toBe(true);
  await page.goBack();
  await expect(page.getByTestId("my-season")).toBeVisible();
  await expect(page.getByTestId("recap-view-mine")).toHaveAttribute("aria-current", "page");
});

test("the rookie class (a row's weeks), the depth chain, the share preview", async ({ page }, info) => {
  await page.goto(mine(DYN, 12));
  await expect(page.getByTestId("season-lead").getByTestId("story-headline")).toContainText("71% of your rookie class");
  await expect(page.getByTestId("season-panel")).toHaveAttribute("data-story", "rookies");
  await expect(page.getByTestId("rookie-row")).toHaveCount(5);
  await expect(page.getByTestId("rookies-totals")).toContainText("11");
  await expect(page.getByTestId("rookies-totals")).toContainText("171.2");
  await expect(page.getByTestId("rookies-basis")).toContainText("starting points");
  const r110 = page.locator('[data-testid="rookie-row"][data-pick="1.10"]');
  await expect(r110.getByTestId("rookie-via-trade")).toBeVisible();
  await expect(page.getByTestId("rookies-elsewhere")).toContainText("Your original 1.03 became Brian Robinson");
  const expand = r110.getByTestId("rookie-expand");
  await expand.click();
  await expect(expand).toHaveAttribute("aria-expanded", "true");
  await expect(page.getByTestId("rookie-week").filter({ hasText: "Yes" })).toHaveCount(6);
  await page.screenshot({ path: join(SHOTS, `ms1-rookies-${info.project.name}.png`), fullPage: true });

  await page.locator('[data-testid="season-more-link"][data-key="depth"]').click();
  await expect(page.getByTestId("season-panel")).toHaveAttribute("data-story", "depth");
  await expect(page.getByTestId("depth-label")).toHaveText("Historical ceiling");
  await expect(page.getByTestId("depth-pair")).toContainText("8 weeks");
  await expect(page.getByTestId("depth-week")).toHaveCount(8);
  await expect(page.getByTestId("depth-week").first()).toContainText("Isaiah Likely");
  await page.screenshot({ path: join(SHOTS, `ms1-depth-${info.project.name}.png`), fullPage: true });
  // the lineup story of a team already in: wins, no change of place in or out
  await page.locator('[data-testid="season-more-link"][data-key="lineup"]').click();
  await expect(page.getByTestId("replay-record")).toHaveText("8–6 → 10–4");

  await page.getByTestId("share-open").click();
  const preview = page.getByTestId("share-preview");
  await expect(preview).toContainText("My 2026 season (12 teams · Superflex");
  await expect(preview).toContainText("In hindsight");
  await expect(preview).not.toContainText(DYN);
});

test("phone widths: nothing scrolls sideways", async ({ page }) => {
  for (const width of [375, 390, 430]) {
    await page.setViewportSize({ width, height: 844 });
    await page.goto(mine(REDRAFT, 2));
    await expect(page.getByTestId("replay-record")).toBeVisible();
    await page.getByTestId("all-weeks").locator("summary").first().click();
    await noSideScroll(page);
    await page.goto(mine(DYN, 12));
    await expect(page.getByTestId("rookie-row").first()).toBeVisible();
    await page.locator('[data-testid="rookie-row"]').first().getByTestId("rookie-expand").click();
    await noSideScroll(page);
    await page.goto(mine(DYN, 12, "&story=depth"));
    await expect(page.getByTestId("depth-week").first()).toBeVisible();
    await noSideScroll(page);
  }
});
