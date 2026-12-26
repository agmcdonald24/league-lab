// The backfield split on a running back's Usage tab and page (docs/PLAYER_CARD.md § "Usage: the backfield split"), on
// fixtures: web/fixtures/isaf-backfield/denver.json = league_lab.backfield over tests/fixtures/backfield_den_2026.json
// (Denver 2026 as the live site served it; that file's `_about` says what is assumed). Two ranges with their weeks,
// games and counts; the modes; a return to play with every back over the same games; unknown is a dash; no causes; a
// server without the route shows nothing. Phone and desktop. Screenshots: SHOTS_DIR (default e2e/.out).
//   npm run build && FIXTURES_PORT=8591 npx playwright test -c playwright.fixtures.config.ts e2e/isaf-backfield
import { expect, test, type BrowserContext, type Page } from "@playwright/test";
import { mkdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { DYNASTY, FIXTURES, serveFixtures } from "../fixtures";
import { serveDecisions } from "../decisions-fixtures";

const SHOTS = process.env.SHOTS_DIR ?? join(import.meta.dirname, "..", ".out");
mkdirSync(SHOTS, { recursive: true });
const JC = "00-0041496"; // Jonah Coleman
const PW = "00-0038606"; // Parker Washington: a receiver
const answers = JSON.parse(readFileSync(join(FIXTURES, "isaf-backfield", "denver.json"), "utf8")) as Record<string, unknown>;

async function serveSplit(context: BrowserContext, as = JC): Promise<string[]> {
  const asked: string[] = [];
  await context.route(/\/api\/player\/[^/]+\/backfield\?/, (route) => {
    const u = new URL(route.request().url());
    asked.push(u.search);
    const [m, w] = [u.searchParams.get("mode"), u.searchParams.get("week")];
    const body = answers[`${as}|${m}${w ? `|${w}` : ""}`];
    return route.fulfill({ status: body ? 200 : 400, contentType: "application/json", body: JSON.stringify(body ?? { error: "no such split" }) });
  });
  return asked;
}
test.beforeEach(async ({ context }) => {
  await context.route(/youtube-nocookie\.com|i\.ytimg\.com/, (route) => route.abort());
  await serveFixtures(context);
  await serveDecisions(context);
});
async function openUsage(page: Page, gsis = JC) {
  await page.goto(`/team?league=${DYNASTY}&team=12&pane=${gsis}`);
  await page.getByTestId("drawer-tab-usage").click();
  await expect(page.getByTestId("drawer-usage")).toBeVisible();
}
/** The panel whole: the drawer scrolls inside itself, so the window grows first. */
async function shot(page: Page, name: string) {
  const size = page.viewportSize()!;
  await page.setViewportSize({ width: size.width, height: 3200 });
  await split(page).screenshot({ path: join(SHOTS, `${name}.png`) });
  await page.setViewportSize(size);
}
const split = (page: Page) => page.getByTestId("pane-backfield");
const rowOf = (page: Page, key: string) => split(page).locator(`[data-testid="pane-backfield-row"][data-key="${key}"]`);
async function noSideways(page: Page) {
  expect(await page.evaluate(() => document.scrollingElement!.scrollWidth - document.scrollingElement!.clientWidth)).toBeLessThanOrEqual(0);
  for (const id of ["pane", "pane-backfield", "player-backfield"]) {
    const el = page.getByTestId(id);
    if (await el.count()) expect(await el.evaluate((e) => e.scrollWidth - e.clientWidth), id).toBeLessThanOrEqual(0);
  }
}

test("the default: three team games against three, both counts beside every share", async ({ page, context }, info) => {
  const asked = await serveSplit(context);
  await openUsage(page);
  const s = split(page);
  await expect(s.getByTestId("pane-backfield-range-before")).toContainText("Weeks 9, 11, 12");
  await expect(s.getByTestId("pane-backfield-range-after")).toContainText("Weeks 13–15");
  await expect(s.getByTestId("pane-backfield-range-after")).toContainText("Played 3 of 3");
  await expect(rowOf(page, "rush_share")).toContainText("64.4%");
  await expect(rowOf(page, "rush_share")).toContainText("56 of 87");
  await expect(rowOf(page, "rush_share")).toContainText("42 of 82");
  await expect(rowOf(page, "rush_share")).toContainText("−13.1 pp");
  await expect(s.getByTestId("pane-backfield-row").locator("th")).toHaveText([
    /Rushes\s*of team rushes/, /Rushes\s*of RB rushes/, /Targets\s*of credited targets/, /Targets\s*of team pass attempts/, /Red-zone rushes/, /Snaps/,
  ]);
  await expect(rowOf(page, "rz_rush_share")).toContainText("small sample");
  await expect(s.getByTestId("pane-backfield-small")).toHaveCount(0);
  expect(asked).toEqual(["?season=2026&mode=team_weeks"]);
  // no league in the request; no cause, no verdict on the panel
  await s.getByText("How to read this").click();
  await expect(s).toContainText("The Role section compares his last 2 games");
  expect((await s.innerText()).toLowerCase()).not.toMatch(/injur|because|breakout|\bbuy\b|\bsell\b|expected to/);
  await noSideways(page);
  await shot(page, `backfield_default_${info.project.name}`);
});

test("a return to play: every back over the same games, the missed ones named, unknown a dash", async ({ page, context }, info) => {
  const asked = await serveSplit(context);
  await openUsage(page);
  const s = split(page);
  await s.getByTestId("pane-backfield-mode-return").click();
  await expect(s.getByTestId("pane-backfield-event")).toContainText("RJ Harvey's return to play: Week 13, his first game since Week 7");
  await expect(s.getByTestId("pane-backfield-range-before")).toContainText("Weeks 8, 9, 11, 12");
  await expect(rowOf(page, "rush_share")).toContainText("67 of 110");
  await expect(rowOf(page, "rz_rush_share")).toContainText("14 of 20");
  const harvey = s.locator('[data-testid="pane-backfield-back"][data-id="00-0040730"]');
  await expect(harvey).toContainText("0 of 110");
  await expect(harvey).toContainText("Played 0 of 4, then 3 of 3");
  await expect(harvey.getByTestId("pane-backfield-missed")).toContainText("Wks 8, 9, 11, 12: on a reserve list");
  const badie = s.locator('[data-testid="pane-backfield-back"][data-id="00-0037085"]');
  await expect(badie.getByTestId("pane-backfield-missed")).toContainText("participation unavailable");
  await s.getByTestId("pane-backfield-metric-snap_share").click();
  await expect(badie.locator("td").first()).toContainText("—");
  await shot(page, `backfield_return_${info.project.name}`);
  // another back's return, picked from the list
  await s.getByTestId("pane-backfield-returns").selectOption({ index: 1 });
  await expect(s.getByTestId("pane-backfield-event")).toContainText("Jonah Coleman's return to play: Week 7");
  expect(asked.at(-1)).toBe(`?season=2026&mode=return&week=7&back=${JC}`);
  await noSideways(page);
});

test("a manual split week, and the games one by one", async ({ page, context }, info) => {
  await serveSplit(context);
  await openUsage(page);
  const s = split(page);
  await s.getByTestId("pane-backfield-mode-split").click();
  await s.getByTestId("pane-backfield-week").selectOption("8");
  await expect(s.getByTestId("pane-backfield-range-before")).toContainText("Before Week 8", { ignoreCase: true });
  await expect(rowOf(page, "rush_share")).toContainText("19 of 69");
  await expect(s.getByTestId("pane-backfield-range-before")).toContainText("Wks 3–6: inactive");
  await s.getByText("Game by game").click();
  const g = (w: number) => s.locator(`[data-testid="pane-backfield-game"][data-week="${w}"]`);
  await expect(g(10)).toContainText("Bye");
  await expect(g(4)).toContainText("Inactive");
  await expect(g(1)).toContainText("Played, no rush or target");
  await expect(g(1)).toContainText("0 of 15");
  await expect(g(4)).not.toContainText("0 of");
  await noSideways(page);
  await shot(page, `backfield_split_${info.project.name}`);
});

test("his last three games say the weeks between, with a small sample said on the team's weeks", async ({ page, context }, info) => {
  await serveSplit(context, "00-0040730");
  await openUsage(page);
  const s = split(page);
  await expect(s.getByTestId("pane-backfield-small")).toContainText("he played 0 of 3 and 3 of 3");
  await expect(rowOf(page, "rush_share")).toContainText("not on record");
  await expect(rowOf(page, "rush_share")).toContainText("—");
  await s.getByTestId("pane-backfield-mode-appearances").click();
  await expect(s.getByTestId("pane-backfield-range-after")).toContainText("Weeks 7, 13, 14");
  await expect(s.getByTestId("pane-backfield-note").first()).toContainText("run from Week 7 to Week 14: his team also played in Weeks 8, 9, 11, 12");
  await shot(page, `backfield_appearances_${info.project.name}`);
});

test("the full page has it; a receiver and a server without the route do not", async ({ page, context }, info) => {
  await openUsage(page);
  await expect(page.getByTestId("pane-section-usage")).toBeVisible();
  await expect(split(page)).toHaveCount(0); // the fixture server answers 404: nothing, and no error
  await expect(page.getByTestId("pane-backfield-error")).toHaveCount(0);
  const asked = await serveSplit(context);
  await openUsage(page, PW);
  await expect(page.getByTestId("pane-section-usage")).toBeVisible();
  expect(asked).toEqual([]);
  await page.goto(`/player/${JC}?league=${DYNASTY}&team=12`);
  await expect(page.getByTestId("player-backfield-row")).toHaveCount(6);
  await noSideways(page);
  await page.getByTestId("player-backfield").scrollIntoViewIfNeeded();
  await page.getByTestId("player-usage").screenshot({ path: join(SHOTS, `backfield_page_${info.project.name}.png`) });
});
