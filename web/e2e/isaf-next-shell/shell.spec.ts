// UX-1 (docs/UX_OVERHAUL.md): the redesign's shell on fixtures. The flag (on by address, remembered, off again, never in a
// shared link); the same five destinations for both leagues at every width; every address that worked before still opens
// its screen and lights its place; the search finds tools and players; a league switch keeps the task and drops what
// belonged to the league left behind; Back.
import { expect, test, type Page } from "@playwright/test";
import { serveDecisions } from "../decisions-fixtures";
import { DYNASTY, SCRUBS, serveFixtures } from "../fixtures";

const DYN = `league=${DYNASTY}&team=12`;
const SCR = `league=${SCRUBS}&team=2`;
const REF = "league=ref:half";
const LABELS = ["Team", "Matchups", "Players", "Moves", "League"];

test.beforeEach(async ({ context }) => {
  await context.route(/youtube-nocookie\.com/, (r) => r.abort());
  await serveFixtures(context);
  await serveDecisions(context);
});
const on = (page: Page) => page.addInitScript(() => {
    if (window === window.top) localStorage.setItem("ll.ui2", "next"); // not inside the film's frame
  });
const lit = (page: Page) => page.getByTestId("tabs").locator('[aria-current="page"]');
const sideways = (page: Page) => page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);

test.describe("a browser that has made no choice", () => {
  test.use({ storageState: { cookies: [], origins: [] } });
  test("the redesign is the default; classic by the menu or the address, remembered, gone from the address", async ({ page }) => {
    await page.goto(`/waivers?${SCR}`);
    await expect(page.getByTestId("next-bar")).toBeVisible();
    await expect(page.getByTestId("top-bar")).toHaveCount(0);

    await page.getByTestId("overflow").click();
    await page.getByTestId("menu-classic").click();
    await expect(page.getByTestId("top-bar")).toBeVisible();
    await page.reload();
    await expect(page.getByTestId("top-bar")).toBeVisible();

    await page.goto(`/waivers?${SCR}&ui=next`);
    await expect(page.getByTestId("next-bar")).toBeVisible();
    expect(page.url()).not.toContain("ui=");
    await page.goto(`/waivers?${SCR}&ui=classic`);
    await expect(page.getByTestId("top-bar")).toBeVisible();
    expect(page.url()).not.toContain("ui=");
  });
  test("a choice made before the redesign was the default is not read", async ({ page }) => {
    await page.addInitScript(() => localStorage.setItem("ll.ui", "classic"));
    await page.goto(`/waivers?${SCR}`);
    await expect(page.getByTestId("next-bar")).toBeVisible();
  });
});

for (const width of [320, 390, 768, 1024, 1300]) {
  test(`the same five destinations for both leagues at ${width} px, whole and 44 px tall`, async ({ page }) => {
    await on(page);
    await page.setViewportSize({ width, height: 844 });
    for (const ctx of [DYN, SCR]) {
      await page.goto(`/waivers?${ctx}`);
      const items = page.getByTestId("tabs").locator("[data-dest]");
      await expect(items).toHaveText(LABELS);
      for (const it of await items.all()) {
        const b = (await it.boundingBox())!;
        expect(b.x).toBeGreaterThanOrEqual(0);
        expect(b.x + b.width).toBeLessThanOrEqual(width + 0.5);
        expect(b.height).toBeGreaterThanOrEqual(44);
        expect(await it.locator("[data-label]").evaluate((el) => el.scrollWidth > el.clientWidth + 0.5)).toBe(false);
      }
      expect(await sideways(page)).toBeLessThanOrEqual(0);
    }
  });
}

// the route parity inventory: every address of the classic app → the destination it lights now
const PARITY: [string, string | null][] = [
  ["/", "Team"],
  ["/team", "Team"],
  ["/ros", "Team"],
  ["/watchlist", "Team"],
  ["/film?scope=my_team&level=nfl&week=all", "Team"],
  ["/matchups", "Matchups"],
  ["/matchups?view=everyone&bpos=WR", "Matchups"],
  ["/matchups?view=everyone&bpos=RB&panel=trenches", "Matchups"],
  ["/trenches", "Matchups"],
  ["/players", "Players"],
  ["/players?position=RB", "Players"],
  ["/receivers", "Players"],
  ["/receivers?view=cards", "Players"],
  ["/compare", "Players"],
  ["/film", "Players"],
  ["/rankings", "Players"],
  ["/trends", "Players"],
  ["/dynasty", "Players"],
  ["/dynasty/rankings/superflex", "Players"],
  ["/dynasty/draft-picks", "Players"],
  ["/rookies", "Players"],
  ["/dynasty/rookie-rankings", "Players"],
  ["/prospects", "Players"],
  ["/prospects/2027", "Players"],
  ["/waivers", "Moves"],
  ["/trades", "Moves"],
  ["/trade-calc", "Moves"],
  ["/league", "League"],
  ["/league?view=rosters", "League"],
  ["/draft", "League"],
  ["/recap", "League"],
  ["/about", null],
  ["/record", null],
  ["/dfs", null],
  ["/blog", null],
];
for (const part of [0, 1, 2, 3]) {
test(`every old address still opens a screen and lights its place (${part + 1} of 4)`, async ({ page }) => {
  await on(page);
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(`${new URL(page.url()).pathname}: ${e.message} ${(e.stack ?? "").split("\n")[1] ?? ""}`));
  for (const [path, want] of PARITY.filter((_, i) => i % 4 === part)) {
    await page.goto(`${path}${path.includes("?") ? "&" : "?"}${SCR}`);
    await expect(page.getByTestId("next-bar"), path).toBeVisible();
    await expect(page.locator(".ll-under-bar main, .ll-under-bar h1").first(), path).toBeVisible();
    await expect(page.getByTestId("not-found"), path).toHaveCount(0);
    await expect(page.getByTestId("app-crashed"), path).toHaveCount(0);
    if (want) await expect(lit(page), path).toHaveText(want);
    else await expect(lit(page), path).toHaveCount(0);
    expect(await sideways(page), path).toBeLessThanOrEqual(0);
  }
  expect(errors).toEqual([]);
});
}

test("old Matchups addresses win over the new default; a bare one opens In the Trenches", async ({ page }) => {
  await on(page);
  for (const [q, mode] of [
    ["", "trenches"],
    ["view=everyone&bpos=TE&", "slate"],
    ["q=smith&", "slate"],
    ["game=2026_16_JAX_DAL&", "slate"],
    ["panel=mine&", "mine"],
    ["view=everyone&bpos=WR&panel=coverage&", "coverage"],
  ]) {
    await page.goto(`/matchups?${q}${SCR}`);
    await expect(page.getByTestId("next-matchups"), q).toHaveAttribute("data-mode", mode);
    await expect(page.locator("main"), q).toHaveCount(1);
    await expect(page.locator("h1"), q).toHaveCount(1);
  }
});

test("a visitor without a league: Matchups is a public tab, and nothing asks for a roster", async ({ page }) => {
  await on(page);
  const asked: string[] = [];
  page.on("request", (r) => r.url().includes("/api/") && asked.push(r.url()));
  await page.goto("/home");
  await expect(page.getByTestId("tabs").locator("[data-dest]")).toHaveText(["Home", "Matchups", "Players", "Trades"]);
  await page.getByTestId("nx-tab-matchups").click();
  await expect(page.getByTestId("next-matchups")).toHaveAttribute("data-mode", "trenches");
  await expect(page.getByTestId("view-mine")).toHaveCount(0);
  await page.goto(`/matchups?panel=mine&${REF}`);
  await expect(page.getByTestId("next-matchups")).toHaveAttribute("data-mode", "coverage");
  expect(asked.filter((u) => /\/mine|\/cb\?|my-week|\/rosters/.test(u))).toEqual([]);
});

test("search: slash opens it, a tool by its other name, Escape gives the focus back, a player opens his card and Back closes only that", async ({ page }) => {
  await on(page);
  await page.goto(`/waivers?${SCR}`);
  await expect(page.getByTestId("next-bar")).toBeVisible();
  await page.getByTestId("search-open").focus();
  await page.keyboard.press("/");
  await expect(page.getByTestId("search")).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(page.getByTestId("search")).toHaveCount(0);
  await expect(page.getByTestId("search-open")).toBeFocused();

  for (const [typed, label] of [
    ["cornerback", "WR vs CB"],
    ["shadow", "WR vs CB"],
    ["wr/cb", "WR vs CB"],
    ["o-line", "In the Trenches"],
    ["film", "Film Room"],
    ["faab", "Waivers"],
  ]) {
    await page.getByTestId("search-open").click();
    await page.getByTestId("search").fill(typed);
    await expect(page.getByTestId("search-place").first(), typed).toContainText(label);
    await page.keyboard.press("Escape");
    await expect(page.getByTestId("search")).toHaveCount(0);
  }
  // a slash typed into a field stays a slash
  await page.getByTestId("search-open").click();
  await page.getByTestId("search").pressSequentially("wr/cb");
  await expect(page.getByTestId("search")).toHaveValue("wr/cb");
  await page.keyboard.press("Enter");
  await expect(page.getByTestId("next-matchups")).toHaveAttribute("data-mode", "coverage");
  await page.goBack();
  await expect(page).toHaveURL(/\/waivers/);

  await page.getByTestId("search-open").click();
  await page.getByTestId("search").fill("bijan");
  await page.getByTestId("search-hit").first().click();
  await expect(page).toHaveURL(/pane=/);
  await expect(page.getByTestId("search")).toHaveCount(0);
  await page.goBack();
  await expect(page).not.toHaveURL(/pane=/);
  await expect(page).toHaveURL(/\/waivers/);
});

test("a league switch keeps the task and drops the other league's roster and card", async ({ page }) => {
  await on(page);
  await page.goto(`/matchups?view=everyone&bpos=RB&panel=trenches&tw=16&offense=JAX&${SCR}`);
  await page.getByTestId("context-open").click();
  await page.getByTestId("pick-league").selectOption(DYNASTY);
  await expect(page).toHaveURL(new RegExp(`league=${DYNASTY}`));
  await expect(page).toHaveURL(/panel=trenches/);
  await expect(page).toHaveURL(/offense=JAX/);
  await page.goto(`/team?roster=4&${SCR}`);
  await page.getByTestId("context-open").click();
  await page.getByTestId("pick-league").selectOption(DYNASTY);
  await expect(page).toHaveURL(new RegExp(`league=${DYNASTY}`));
  await expect(page).not.toHaveURL(/roster=/);
});

test("Players: three screens in the row, the rest under More by kind; Moves and League one row; Team and Matchups none", async ({ page }) => {
  await on(page);
  await page.goto(`/players?${SCR}`);
  const row = page.getByTestId("subtabs");
  await expect(row.locator(":scope > a")).toHaveText(["Search", "Compare", "Film Room"]);
  await page.getByTestId("more-tools").click();
  await expect(page.locator("#nx-more")).toContainText("NFL research");
  await expect(page.locator("#nx-more")).toContainText("Rookies and prospects");
  await page.keyboard.press("Escape");
  await expect(page.locator("#nx-more")).toBeHidden();
  await page.getByTestId("more-tools").click();
  await page.getByTestId("sub-trends").click();
  await expect(page).toHaveURL(/\/trends/);
  await expect(page.getByTestId("more-tools")).toContainText("Trends");
  for (const p of ["/team", "/matchups"]) {
    await page.goto(`${p}?${SCR}`);
    await expect(page.getByTestId("next-bar")).toBeVisible();
    await expect(row, p).toHaveCount(0);
  }
  await page.goto(`/ros?${SCR}`);
  await expect(row.locator('[aria-current="page"]')).toHaveText("Outlook");
});
