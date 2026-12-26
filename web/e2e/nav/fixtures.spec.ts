// ISAF nav (PR 1 · Stable navigation) on fixtures: the five destinations (Week · Team · Moves · Research · League) in
// the same order for both house leagues; every label whole at 320 / 390 / 430 / 1300 px with no sideways scroll; a
// direct link lights its destination; the Research chooser (grouped, quick links by format, Escape / Back close it and
// give focus back, a pick navigates once); one tap Week → Team and Week → Waivers; Film Room → Week at 320 px keeps
// the active item fully on screen; the trade tools read Simulation after the deadline; the switcher's two lines.
//   npm run build && npx playwright test --config playwright.fixtures.config.ts e2e/nav/fixtures.spec.ts
import { expect, test, type Locator, type Page } from "@playwright/test";
import { serveDecisions } from "../decisions-fixtures";
import { DYNASTY, SCRUBS, serveFixtures } from "../fixtures";

const DYN = `league=${DYNASTY}&team=12`;
const SCR = `league=${SCRUBS}&team=2`;
const LABELS = ["Week", "Team", "Moves", "Research", "League"];

test.beforeEach(async ({ context }) => {
  await context.route(/youtube-nocookie\.com/, (route) => route.abort());
  await serveFixtures(context);
  await serveDecisions(context); // the team answer (the league's rules: the trade deadline) and the decision screens
});

async function tap(page: Page, loc: Locator, isMobile: boolean) {
  if (isMobile) await loc.tap();
  else await loc.click();
}

const primary = (page: Page) => page.getByTestId("tabs").locator("[data-dest]");

/** Every primary item whole: inside the viewport, its label not clipped, the page not wider than the screen. */
async function allFit(page: Page) {
  const width = page.viewportSize()!.width;
  const items = primary(page);
  await expect(items).toHaveCount(5);
  for (let i = 0; i < 5; i++) {
    const it = items.nth(i);
    await expect(it).toBeVisible();
    const box = (await it.boundingBox())!;
    expect(box.x, `${LABELS[i]} starts on screen`).toBeGreaterThanOrEqual(0);
    expect(box.x + box.width, `${LABELS[i]} ends on screen`).toBeLessThanOrEqual(width + 0.5);
    expect(box.height, `${LABELS[i]} is a 44 px target`).toBeGreaterThanOrEqual(40);
    const clipped = await it.locator("[data-label]").evaluate((el) => el.scrollWidth > el.clientWidth + 0.5);
    expect(clipped, `${LABELS[i]} label clipped`).toBe(false);
  }
  const { sw, iw } = await page.evaluate(() => ({ sw: document.documentElement.scrollWidth, iw: window.innerWidth }));
  expect(sw, "page wider than the screen").toBeLessThanOrEqual(iw);
}

for (const width of [320, 390, 430, 1300]) {
  test(`every primary label fits at ${width} px, same five in the same order for both leagues`, async ({ page }) => {
    await page.setViewportSize({ width, height: 844 });
    for (const ctx of [DYN, SCR]) {
      await page.goto(`/?${ctx}`);
      await expect(page.getByTestId("decision-card").first()).toBeVisible();
      await expect(primary(page)).toHaveText(LABELS);
      await allFit(page);
      if (width < 1024) {
        // the bottom bar: at the foot of the screen, and the page's foot is not hidden behind it
        const bar = (await page.getByTestId("tabs").boundingBox())!;
        expect(bar.y + bar.height).toBeGreaterThan(844 - 2);
        const pad = await page.locator(".ll-under-bar").evaluate((el) => parseFloat(getComputedStyle(el).paddingBottom));
        expect(pad).toBeGreaterThanOrEqual(bar.height);
      }
    }
  });
}

const DIRECT: [string, string][] = [
  ["/", "week"],
  ["/team", "team"],
  ["/ros", "team"],
  ["/film?scope=my_team&week=all&level=nfl", "team"],
  ["/waivers", "moves"],
  ["/trades", "moves"],
  ["/trade-calc", "moves"],
  ["/players", "research"],
  ["/trends", "research"],
  ["/rankings", "research"],
  ["/dynasty", "research"],
  ["/rookies", "research"],
  ["/film", "research"],
  ["/league", "league"],
  ["/draft", "league"],
  ["/recap", "league"],
];

test("a direct link lights its destination (one map for the phone bar, the desktop bar and deep links)", async ({ page }) => {
  for (const [path, dest] of DIRECT) {
    await page.goto(`${path}${path.includes("?") ? "&" : "?"}${DYN}`);
    const on = page.getByTestId("tabs").locator(`[data-dest="${dest}"]`);
    await expect(on, path).toHaveAttribute("aria-current", "page");
    await expect(page.getByTestId("tabs").locator('[aria-current="page"]'), path).toHaveCount(1);
  }
});

test("one tap: Week → Team (starters) and Week → Waivers", async ({ page, isMobile }) => {
  await page.goto(`/?${DYN}`);
  await expect(page.getByTestId("decision-card").first()).toBeVisible();
  await tap(page, page.getByTestId("tab-team"), isMobile);
  await expect(page).toHaveURL(new RegExp(`/team\\?${DYN}$`));
  await expect(page.getByTestId("tab-team")).toHaveAttribute("aria-current", "page");
  await expect(page.getByTestId("context-team")).toContainText("Shake & Bake");
  await page.goBack();
  await expect(page.getByTestId("decision-card").first()).toBeVisible();
  await tap(page, page.getByTestId("tab-waivers"), isMobile);
  await expect(page).toHaveURL(new RegExp(`/waivers\\?${DYN}$`));
  await expect(page.getByTestId("waivers")).toBeVisible();
  // Moves: Trade Finder and Calculator beside Waivers; this league's deadline (week 12) is still open
  await expect(page.getByTestId("sub-trades")).toHaveText("Trade Finder");
  await expect(page.getByTestId("sub-waivers")).toHaveAttribute("aria-current", "page");
  await expect(page.getByTestId("sub-trade-calc")).toHaveText("Calculator");
  await expect(page.getByTestId("moves-sim")).toHaveCount(0);
});

test("after the trade deadline the trade tools read Simulation (both stay one tap away)", async ({ page }) => {
  await page.goto(`/waivers?${SCR}`); // Scrubs: deadline week 3, the answers' week 4
  await expect(page.getByTestId("moves-sim")).toHaveText("Simulation");
  await expect(page.getByTestId("sub-trades")).toHaveAttribute("aria-label", /simulation/);
  await expect(page.getByTestId("sub-trade-calc")).toBeVisible();
});

test("the Research chooser: grouped, quick links by format, Escape restores focus, a pick navigates once, Back closes it", async ({ page, isMobile }) => {
  await page.goto(`/?${DYN}`);
  await expect(page.getByTestId("decision-card").first()).toBeVisible();
  const before = await page.evaluate(() => history.length);
  const research = page.getByTestId("tab-players");
  await research.focus();
  await page.keyboard.press("Enter");
  const sheet = page.getByTestId("tools");
  await expect(sheet).toBeVisible();
  await expect(page).toHaveURL(new RegExp(`/\\?${DYN}$`)); // the page stays under it
  await expect(page.getByTestId("decision-card").first()).toBeAttached();
  for (const g of ["watch", "players", "dynasty"]) await expect(page.getByTestId(`tools-group-${g}`)).toBeVisible();
  await expect(page.getByTestId("tools-group-watch").getByRole("link")).toHaveText(["Film Room", "My Team Film"]);
  await expect(page.getByTestId("tools-group-players").getByRole("link")).toHaveText(["Player Stats", "Rankings", "Trends", "Player Matchups", "Compare"]);
  // the class years come from the boards (the rookie class and the next draft class), never a fixed year
  await expect(page.getByTestId("tools-group-dynasty").getByRole("link")).toHaveText(["Dynasty Values", "2026 NFL Rookies", "2027 Draft Class"]);
  // a dynasty league's quick links
  await expect(page.getByTestId("tools-quick").getByRole("link")).toHaveText(["2027 Draft Class", "Dynasty Values", "Film Room"]);
  const teamFilm = new URL((await page.getByTestId("tool-teamfilm").getAttribute("href"))!, "http://x");
  expect(Object.fromEntries(teamFilm.searchParams)).toMatchObject({ level: "nfl", scope: "my_team", week: "all", season: "2026", league: DYNASTY, team: "12" });
  // Escape: closed, focus back on Research
  await page.keyboard.press("Escape");
  await expect(sheet).toBeHidden();
  await expect(research).toBeFocused();
  await expect(page).toHaveURL(new RegExp(`/\\?${DYN}$`));
  // Back: closed, the page under it unchanged
  await tap(page, research, isMobile);
  await expect(sheet).toBeVisible();
  await page.goBack();
  await expect(sheet).toBeHidden();
  await expect(page).toHaveURL(new RegExp(`/\\?${DYN}$`));
  await expect(page.getByTestId("decision-card").first()).toBeVisible();
  // a pick navigates once: one history entry more than before the chooser, Back returns to Week
  await tap(page, research, isMobile);
  await tap(page, page.getByTestId("tool-trends"), isMobile);
  await expect(page).toHaveURL(new RegExp(`/trends\\?${DYN}$`));
  await expect(sheet).toBeHidden();
  expect(await page.evaluate(() => history.length)).toBe(before + 1);
  // the research screen names its tool, with All tools beside it
  await expect(page.getByTestId("sub-trends")).toHaveText("Trends");
  await expect(page.getByTestId("all-tools")).toBeVisible();
  await page.goBack();
  await expect(page).toHaveURL(new RegExp(`/\\?${DYN}$`));
  await expect(page.getByTestId("tab-myteam")).toHaveAttribute("aria-current", "page");
});

test("redraft quick links: Rankings, Compare, Film Room (the full set stays below)", async ({ page, isMobile }) => {
  await page.goto(`/trends?${SCR}`);
  await tap(page, page.getByTestId("all-tools"), isMobile);
  await expect(page.getByTestId("tools-quick").getByRole("link")).toHaveText(["Rankings", "Compare", "Film Room"]);
  await expect(page.getByTestId("tool-dynasty")).toBeVisible();
  await expect(page.getByTestId("tool-trends")).toHaveAttribute("aria-current", "page");
  // the chooser scrolls vertically inside itself, never sideways
  const { sw, cw } = await page.getByTestId("tools").evaluate((el) => ({ sw: el.scrollWidth, cw: el.clientWidth }));
  expect(sw).toBeLessThanOrEqual(cw);
  await page.getByTestId("tools-close").click();
  await expect(page.getByTestId("tools")).toBeHidden();
  await expect(page.getByTestId("all-tools")).toBeFocused();
});

test("Film Room → Week at 320 px: the active item is fully visible", async ({ page, isMobile }) => {
  await page.setViewportSize({ width: 320, height: 640 });
  await page.goto(`/film?${DYN}`);
  await expect(page.getByTestId("tab-players")).toHaveAttribute("aria-current", "page");
  await tap(page, page.getByTestId("tab-myteam"), isMobile);
  await expect(page).toHaveURL(new RegExp(`/\\?${DYN}$`));
  const week = page.getByTestId("tab-myteam");
  await expect(week).toHaveAttribute("aria-current", "page");
  const box = (await week.boundingBox())!;
  expect(box.x).toBeGreaterThanOrEqual(0);
  expect(box.x + box.width).toBeLessThanOrEqual(320);
  await allFit(page);
});

test("the switcher: two lines (league, format); open it shows team, league and rules; the overflow says Public research", async ({ page, isMobile }) => {
  await page.goto(`/?${DYN}`);
  await expect(page.getByTestId("context-league")).toHaveText("Forever Unclean Dynasty");
  await expect(page.getByTestId("context-format")).toContainText("dynasty");
  await tap(page, page.getByTestId("context-open"), isMobile);
  await expect(page.getByTestId("context-sheet")).toBeVisible();
  await expect(page.getByTestId("context-team-full")).toContainText("Shake & Bake");
  await expect(page.getByTestId("context-scoring")).toContainText("superflex dynasty");
  await expect(page.getByTestId("context-type")).toHaveText("Dynasty");
  await expect(page.getByTestId("pick-team")).toHaveValue("12");
  await page.keyboard.press("Escape");
  await expect(page.getByTestId("context-sheet")).toBeHidden();
  await tap(page, page.getByTestId("overflow"), isMobile);
  await expect(page.getByTestId("menu-research")).toHaveText("Public research");
  await expect(page.getByTestId("menu-research")).toHaveAttribute("href", "/research");
});

test("browsing without a league keeps the public set (Home · Rankings · Research · Trades)", async ({ page, isMobile }) => {
  await page.goto("/rankings?league=ref:half");
  await expect(primary(page)).toHaveText(["Home", "Rankings", "Research", "Trades"]);
  await expect(page.getByTestId("tab-rankings")).toHaveAttribute("aria-current", "page");
  await tap(page, page.getByTestId("tab-players"), isMobile);
  await expect(page.getByTestId("tool-teamfilm")).toHaveCount(0); // needs a team
  await expect(page.getByTestId("tool-film")).toBeVisible();
});

// the reported bug (2026-12-26): on a phone the open sheet was fixed to the screen, so it rode along with the scroll,
// and a tap outside did not close it on iOS (no click there for a tap on plain content: pointerdown is what arrives)
test("the switcher's sheet scrolls away with the bar, closes on a press outside and once the league's team is known", async ({ page }) => {
  await page.goto(`/?${SCR}`);
  await expect(page.getByTestId("team-name")).toBeVisible();
  await page.goto(`/?${DYN}`);
  await expect(page.getByTestId("team-name")).toBeVisible();
  const sheet = page.getByTestId("context-sheet");
  await page.getByTestId("context-open").click();
  await expect(sheet).toBeVisible();
  const vw = page.viewportSize()!.width;
  const before = (await sheet.boundingBox())!;
  expect(before.x).toBeGreaterThanOrEqual(0);
  expect(before.x + before.width).toBeLessThanOrEqual(vw);
  const bar = (await page.getByTestId("context-open").boundingBox())!;
  expect(before.y).toBeGreaterThanOrEqual(bar.y + bar.height);
  await page.evaluate(() => window.scrollTo(0, 300));
  await expect.poll(async () => Math.round((await sheet.boundingBox())!.y)).toBe(Math.round(before.y - 300));
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.locator("body").dispatchEvent("pointerdown");
  await expect(sheet).toBeHidden();
  // a league whose team this device remembers: nothing left to pick
  await page.getByTestId("context-open").click();
  await page.getByTestId("pick-league").selectOption(SCRUBS);
  await expect(sheet).toBeHidden();
  await expect(page).toHaveURL(new RegExp(SCR));
  // the overflow menu closes on a press outside too
  await page.getByTestId("overflow").click();
  await expect(page.getByTestId("overflow-menu")).toBeVisible();
  await page.locator("body").dispatchEvent("pointerdown");
  await expect(page.getByTestId("overflow-menu")).toBeHidden();
});
