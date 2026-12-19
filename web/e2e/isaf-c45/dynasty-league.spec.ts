// ---- ISAF C4/C5 (My Week refresh and stats cleanup): Dynasty Values' compact market lines and League's standings-first
// layout, on fixtures (web/fixtures/dynasty_<league>.json, league_<league>_<team>.json). Logs the vertical positions
// (CSS px from the document top) the brief asks to compare.
import { expect, test, type Page } from "@playwright/test";
import { mkdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { serveDecisions } from "../decisions-fixtures";
import { DYNASTY, FIXTURES, SCRUBS, serveFixtures, TEST_LEAGUE } from "../fixtures";

const SHOTS = process.env.SHOTS_DIR ?? join(import.meta.dirname, "..", ".out");
mkdirSync(SHOTS, { recursive: true });
const fx = (name: string) => JSON.parse(readFileSync(join(FIXTURES, name), "utf8"));
const top = (page: Page, sel: string) => page.locator(sel).first().evaluate((e) => Math.round(e.getBoundingClientRect().top + scrollY));
async function noSideways(page: Page) {
  const { sw, iw } = await page.evaluate(() => ({ sw: document.documentElement.scrollWidth, iw: window.innerWidth }));
  expect(sw, "page wider than the screen").toBeLessThanOrEqual(iw);
}

test.beforeEach(async ({ context }) => {
  await serveFixtures(context);
  await serveDecisions(context); // /api/league from web/fixtures/league_*.json
});

test("Dynasty: roster value and top asset in two lines, one metadata line, the table sooner", async ({ page }, info) => {
  const d = fx(`dynasty_${DYNASTY}.json`);
  await page.goto(`/dynasty?league=${DYNASTY}&team=12`);
  await expect(page.getByTestId("dynasty-roster-value")).toHaveText(
    new RegExp(`Roster value\\s*${d.you.total.toLocaleString("en-US")}\\s*·\\s*10th of 12`),
  );
  await expect(page.getByTestId("dynasty-top-asset")).toHaveText(
    new RegExp(`Top asset\\s*${d.you.top.name}\\s*·\\s*${d.you.top.value.toLocaleString("en-US")}`),
  );
  await expect(page.getByTestId("dynasty-meta")).toHaveText(
    `Dynasty market values · Superflex · DynastyProcess · 11 Dec 2026 · ${d.total} players, ${d.picks.length} picks valued`,
  );
  // no tiles, no repeated paragraph
  await expect(page.getByTestId("dynasty-tiles")).toHaveCount(0);
  await expect(page.getByTestId("dynasty-answer")).toHaveCount(0);
  // the market rank is never worded as a weekly lineup rank
  await expect(page.getByTestId("dynasty-head")).not.toContainText(/lineup/i);
  const list = await top(page, '[data-testid="dynasty-list"]');
  const row = await top(page, '[data-testid="dyn-row"]');
  console.log(`[measure] ${info.project.name} dynasty list@${list} first row@${row}`);
  if (info.project.name === "phone") expect(row).toBeLessThan(844);
  await noSideways(page);
  await page.screenshot({ path: join(SHOTS, `c4-dynasty-${info.project.name}.png`), fullPage: true });
  // My Picks untouched on the picks view
  await page.getByTestId("dynasty-views-picks").click();
  await expect(page.getByTestId("my-picks")).toBeVisible();
  // the Test League (one QB, team 3) and the no-team form (the market's top asset)
  await page.goto(`/dynasty?league=${TEST_LEAGUE}&team=3`);
  await expect(page.getByTestId("dynasty-roster-value")).toContainText("6th of 10");
  await expect(page.getByTestId("dynasty-meta")).toContainText("One quarterback");
});

test("League: standings first with your row named, one Standings label, insights hold luck and bench, this season's draft vs history", async ({
  page,
}, info) => {
  const l = fx(`league_${DYNASTY}_12.json`);
  await page.goto(`/league?league=${DYNASTY}&team=12`);
  const mine = page.locator('[data-testid="standing-row"][data-yours="1"]');
  await expect(mine).toHaveCount(1);
  await expect(mine.getByTestId("standing-you")).toHaveText("You"); // words, not colour alone
  await expect(page.getByTestId("standing-you")).toHaveCount(1);
  // in the screen (the nav bar aside), "Standings" is the view tab and the list's hidden heading only
  const shownLabels = await page.getByTestId("league").evaluate((main) =>
    [...main.querySelectorAll<HTMLElement>("*")].filter(
      (e) => e.children.length === 0 && e.textContent?.trim() === "Standings" && !e.closest(".sr-only") && e.offsetParent !== null,
    ).length,
  );
  expect(shownLabels).toBe(1);
  await expect(page.getByRole("heading", { name: "Standings" })).toHaveCount(1);
  // schedule luck and the bench are not on the standings view
  await expect(page.getByTestId("league-answer")).toHaveCount(0);
  await expect(page.getByTestId("season-luck")).toHaveCount(0);
  const st = await top(page, '[data-testid="standing-row"]');
  const me = await top(page, '[data-testid="standing-row"][data-yours="1"]');
  console.log(`[measure] ${info.project.name} league first standing row@${st} your row@${me}`);
  if (info.project.name === "phone") expect(st).toBeLessThan(500);
  await noSideways(page);
  await page.screenshot({ path: join(SHOTS, `c5-league-${info.project.name}.png`), fullPage: true });
  // Season insights: the summary first ("Your season" links there)
  await page.getByTestId("to-insights").click();
  await expect(page).toHaveURL(/view=insights/);
  const sum = page.getByTestId("insights-summary");
  await expect(sum.getByTestId("league-answer")).toContainText("unluckiest team by schedule");
  await expect(sum.getByTestId("league-answer")).toContainText("bench has left 49 points");
  await expect(sum.getByTestId("season-luck")).toBeVisible();
  await expect(page.getByTestId("luck-bar")).toHaveCount(l.all_play.length);
  // the draft view: this season's results, a link to the multi-season history
  await page.getByTestId("league-views-draft").click();
  await expect(page.getByTestId("league-views-draft")).toHaveText(`${l.season} draft`);
  await expect(page.getByTestId("draft")).toContainText(`${l.season} draft results`);
  await expect(page.getByTestId("draft-scope")).toContainText("This season's draft only");
  const link = page.getByTestId("draft-history-link");
  await expect(link).toHaveAttribute("href", new RegExp(`^/draft\\?league=${DYNASTY}&team=12`));
  await link.click();
  await expect(page).toHaveURL(/\/draft\?/);
  await page.goBack();
  await expect(page).toHaveURL(/view=draft/);
  // deep links still open their view; sharing is still offered on a Sleeper league
  await page.goto(`/league?league=${SCRUBS}&team=2&view=insights`);
  await expect(page.getByTestId("view-insights")).toBeVisible();
  await expect(page.getByTestId("league-share")).toBeVisible();
  await page.goto(`/league?league=${SCRUBS}&team=2&view=power`);
  await expect(page.getByTestId("view-power")).toBeVisible();
});

test.describe("320 px", () => {
  test.use({ viewport: { width: 320, height: 700 } });
  test("League standings keep the names readable (all-play under the name) and Dynasty's lines fit", async ({ page }, info) => {
    await page.goto(`/league?league=${DYNASTY}&team=12`);
    const first = page.getByTestId("standing-row").first();
    await expect(first).toContainText("All-play 22-0");
    const nameWidth = await first.locator("span.line-clamp-2").evaluate((e) => e.getBoundingClientRect().width);
    expect(nameWidth).toBeGreaterThan(110);
    await noSideways(page);
    await page.screenshot({ path: join(SHOTS, `c5-league-320-${info.project.name}.png`), fullPage: true });
    await page.goto(`/dynasty?league=${DYNASTY}&team=12`);
    await expect(page.getByTestId("dynasty-top-asset")).toBeVisible();
    await noSideways(page);
  });
});
