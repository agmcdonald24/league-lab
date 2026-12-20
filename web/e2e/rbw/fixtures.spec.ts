// RB-W (docs/RB_MATCHUPS.md): "Matchups to watch" on the RB board — the weekly feature under the position selector, the
// lead story and two headlines, My backs · All backs, the inline evidence (What to watch · Where the defense gives up
// points · If the score changes · Can they run? · Check the evidence), the teammate switch, the score toggle that moves
// no projection, a thin state with counts only, yards before contact Unavailable (never 0), 360 px, the keyboard.
//
// The board's and the story's answers come from web/fixtures/rbw/api_rbw.json (hand-written to the contract: the Week 15
// Jonah Coleman example from the owner's brief, a Miami backfield with every module, a story whose evidence is missing);
// the rest from serveFixtures. Screenshots: SHOTS_RBW (default e2e/.out).
import { expect, test, type BrowserContext, type Page } from "@playwright/test";
import { mkdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { DYNASTY, serveFixtures } from "../fixtures";

const RECORDED = join(import.meta.dirname, "..", "..", "fixtures", "rbw", "api_rbw.json");
const SHOTS = process.env.SHOTS_RBW ?? join(import.meta.dirname, "..", ".out");
type Recorded = Record<string, { status: number; body: unknown }>;
const recorded = JSON.parse(readFileSync(RECORDED, "utf8")) as Recorded;

const COLEMAN = "00-0041496";
const WRIGHT = "00-0039874";
const GORDON = "00-0040198";
const RB_URL = `/matchups?league=${DYNASTY}&team=12&view=everyone&bpos=RB`;

const keyOf = (u: URL) => {
  const q = [...u.searchParams.entries()].sort(([a], [b]) => a.localeCompare(b));
  return `${u.pathname}?${new URLSearchParams(q).toString()}`;
};
const mine = (u: URL) => u.pathname === "/api/matchups/board" || u.pathname === "/api/matchups/rb/story";

async function api(context: BrowserContext): Promise<string[]> {
  const calls: string[] = [];
  await context.route(/^https?:\/\/(?!localhost)/, (route) => route.abort()); // headshots, GA: never fetched by a test
  await serveFixtures(context);
  await context.route(/\/api\//, async (route) => {
    const u = new URL(route.request().url());
    if (!mine(u)) return route.fallback();
    calls.push(keyOf(u));
    const hit = recorded[keyOf(u)];
    if (!hit) return route.fulfill({ status: 404, contentType: "application/json", body: JSON.stringify({ error: `not recorded: ${keyOf(u)}` }) });
    return route.fulfill({ status: hit.status, contentType: "application/json", body: JSON.stringify(hit.body) });
  });
  return calls;
}

async function noSideways(page: Page) {
  const { sw, iw } = await page.evaluate(() => ({ sw: document.documentElement.scrollWidth, iw: window.innerWidth }));
  expect(sw, "no sideways page scroll").toBeLessThanOrEqual(iw + 1);
  const { mw, cw } = await page.evaluate(() => {
    const m = document.querySelector("[data-testid=rbwatch]") as HTMLElement;
    return { mw: m.scrollWidth, cw: m.clientWidth };
  });
  expect(mw, "nothing in the feature wider than the feature").toBeLessThanOrEqual(cw + 1);
}

async function openRb(page: Page) {
  await page.goto(RB_URL);
  await expect(page.getByTestId("rbwatch")).toBeVisible({ timeout: 30_000 });
}

/** All backs, then the Miami story's evidence (every module). */
async function openMiami(page: Page) {
  await openRb(page);
  await page.getByTestId("rbwatch-whose-all").click();
  const card = page.locator("[data-testid=rbwatch-card][data-angle=points_split]");
  await card.getByTestId("rbwatch-evidence").click();
  await expect(card.getByTestId("rbstory-watch")).toBeVisible();
  return card;
}

test.beforeEach(async ({ page, isMobile }) => {
  if (isMobile) await page.setViewportSize({ width: 375, height: 812 });
});

test("the feature shows on RB only, under the selector, before the board", async ({ context, page }) => {
  const calls = await api(context);
  await openRb(page);
  expect(calls.some((c) => c.includes("position=RB") && c.includes("team=12"))).toBe(true); // the RB board names the team
  // the feature sits between the selector panel and the rows
  const order = await page.evaluate(() => {
    const f = document.querySelector("[data-testid=rbwatch]")!;
    const pos = document.querySelector("[data-testid=board-pos]")!;
    const rows = document.querySelector("[data-testid=board-rows]")!;
    return [pos.compareDocumentPosition(f) & Node.DOCUMENT_POSITION_FOLLOWING, f.compareDocumentPosition(rows) & Node.DOCUMENT_POSITION_FOLLOWING];
  });
  expect(order.every((x) => x > 0)).toBe(true);
  await expect(page.getByTestId("board-row").first()).toBeVisible();
  // WR: no feature, the board as before, no team in its request
  await page.getByTestId("board-pos-WR").click();
  await expect(page.getByTestId("board-row").first()).toBeVisible();
  await expect(page.getByTestId("board-name").first()).toHaveText("Jordan Addison");
  await expect(page.getByTestId("rbwatch")).toHaveCount(0);
  expect(calls.filter((c) => c.includes("position=WR")).every((c) => !c.includes("team="))).toBe(true);
  // an RB board with nothing ready: no editorial space at all
  await context.route(/\/api\/matchups\/board\?/, async (route) => {
    const u = new URL(route.request().url());
    const body = recorded[keyOf(u)]?.body as { rb_feature?: object } | undefined;
    if (!body?.rb_feature) return route.fallback();
    await route.fulfill({ status: 200, json: { ...body, rb_feature: { ...body.rb_feature, status: "empty", stories: [], mine: [] } } });
  });
  await page.goto(RB_URL);
  await expect(page.getByTestId("board-row").first()).toBeVisible({ timeout: 30_000 });
  await expect(page.getByTestId("rbwatch")).toHaveCount(0);
});

test("one summary: it collapses and the choice is remembered", async ({ context, page }) => {
  await api(context);
  await openRb(page);
  const toggle = page.getByTestId("rbwatch-toggle");
  await expect(toggle).toHaveAttribute("aria-expanded", "true"); // open by default
  await expect(toggle).toContainText("Matchups to watch");
  await expect(page.getByTestId("rbwatch-card")).toHaveCount(1);
  await toggle.click();
  await expect(toggle).toHaveAttribute("aria-expanded", "false");
  await expect(page.getByTestId("rbwatch-body")).toHaveCount(0);
  await expect(page.getByTestId("board-row").first()).toBeVisible(); // the table stays
  expect(await page.evaluate(() => localStorage.getItem("isaf.rbwatch.open"))).toBe("0");
  await page.reload();
  await expect(page.getByTestId("rbwatch-toggle")).toHaveAttribute("aria-expanded", "false", { timeout: 30_000 });
  await page.getByTestId("rbwatch-toggle").click();
  await expect(page.getByTestId("rbwatch-card").first()).toBeVisible();
  expect(await page.evaluate(() => localStorage.getItem("isaf.rbwatch.open"))).toBe("1");
});

test("My backs by default, All backs on a tap; the card's pieces; the name opens the player drawer", async ({ context, page }) => {
  await api(context);
  await openRb(page);
  await expect(page.getByTestId("rbwatch-whose-mine")).toHaveAttribute("aria-pressed", "true");
  const lead = page.getByTestId("rbwatch-card").first();
  await expect(lead).toHaveAttribute("data-lead", "true");
  await expect(lead.getByTestId("rbwatch-name")).toHaveText("Jonah Coleman");
  await expect(lead.getByTestId("rbwatch-game")).toContainText(/^DEN at LV · \w{3} \d+:\d\d [AP]M ET\s·\sYours$/);
  await expect(lead.getByTestId("rbwatch-game")).toContainText("ET");
  await expect(lead.getByTestId("rbwatch-game")).toContainText("Yours");
  await expect(lead.getByTestId("rbwatch-angle")).toHaveText("Role watch");
  await expect(lead.getByTestId("rbwatch-headline")).toHaveText("Watch the targets if Denver falls behind.");
  const words = (await lead.getByTestId("rbwatch-preview").innerText()).split(/\s+/).length;
  expect(words).toBeLessThanOrEqual(40);
  await expect(lead.getByTestId("rbwatch-values")).toContainText("Proj. carries");
  await expect(lead.locator("[data-key=proj_carries] dd")).toHaveText("13.5");
  await expect(lead.locator("[data-key=proj_targets] dd")).toHaveText("3.2");
  await expect(lead.locator("[data-key=proj_points] dd")).toHaveText("15.2");

  await page.getByTestId("rbwatch-whose-all").click();
  await expect(page.getByTestId("rbwatch-whose-all")).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByTestId("rbwatch-card")).toHaveCount(3);
  await expect(page.getByTestId("rbwatch-card").first()).toHaveAttribute("data-angle", "points_split");
  await expect(page.getByTestId("rbwatch-card").nth(1)).toHaveAttribute("data-lead", "false");
  await page.getByTestId("rbwatch-whose-mine").click();
  await expect(page.getByTestId("rbwatch-card")).toHaveCount(1);

  // the name: the standard drawer (its own testids), the board stays under it
  await page.getByTestId("rbwatch-name").first().click();
  await expect(page).toHaveURL(new RegExp(`pane=${COLEMAN}`));
  await expect(page.getByTestId("pane-title")).toContainText("Coleman", { timeout: 30_000 });
});

test("the evidence: every module in order, box and blitz one level deeper, the method", async ({ context, page }, info) => {
  await api(context);
  const card = await openMiami(page);
  await expect(card.getByTestId("rbwatch-evidence")).toHaveAttribute("aria-expanded", "true");
  const ids = ["rbstory-watch", "rbstory-points", "rbstory-script", "rbstory-run", "rbstory-check"];
  for (const id of ids) await expect(card.getByTestId(id)).toBeVisible();
  const ys = [];
  for (const id of ids) ys.push((await card.getByTestId(id).boundingBox())!.y);
  expect([...ys].sort((a, b) => a - b)).toEqual(ys); // the brief's order
  await expect(card.getByTestId("rbstory-claim")).toHaveText("Wright needs the game to stay close.");
  await expect(card.getByTestId("rbstory-facts").locator("li")).toHaveCount(2);
  await expect(card.getByTestId("rbstory-risk")).toBeVisible();
  await expect(card.getByTestId("rbstory-research")).toContainText("Research only");
  await expect(card.getByTestId("rbstory-points-table").locator("[data-row=rec] td").first()).toHaveText("16.4");
  await expect(card.getByTestId("rbstory-points-table").locator("[data-row=total] td").nth(1)).toHaveText("23.2");
  // six bars a side, the missing game a gap
  await expect(card.getByTestId("rbstory-bars-offense").getByTestId("rbstory-bar")).toHaveCount(6);
  await expect(card.getByTestId("rbstory-bars-offense").locator("[data-gap=true]")).toHaveCount(1);
  await expect(card.getByTestId("rbstory-league-mark-label").first()).toContainText("league 43%");
  await card.getByTestId("rbstory-metric-stuff").click();
  await expect(card.getByTestId("rbstory-metric-stuff")).toHaveAttribute("aria-pressed", "true");
  await expect(card.getByTestId("rbstory-league-mark-label").first()).toContainText("league 19%");
  // one level deeper
  await expect(card.getByTestId("rbstory-deeper")).toHaveCount(0);
  await card.getByTestId("rbstory-deeper-toggle").click();
  await expect(card.getByTestId("rbstory-boxes")).toContainText("34% · 34 of 100 RB runs");
  await expect(card.getByTestId("rbstory-blitz")).toContainText("29% · 43 of 150 charted dropbacks");
  await expect(card.getByTestId("rbstory-box-player")).toContainText("7 or fewer");
  // check the evidence: links and the method
  await expect(card.getByTestId("rbstory-link-film")).toHaveAttribute("href", new RegExp(`/player/${WRIGHT}\\?tab=film`));
  await expect(card.getByTestId("rbstory-link-log")).toBeVisible();
  await card.getByTestId("rbstory-method-toggle").click();
  const method = card.getByTestId("rbstory-method");
  await expect(method).toContainText("Full PPR");
  await expect(method).toContainText("FTN Data via nflverse, CC BY-SA 4.0");
  await expect(method).toContainText("nflverse play-by-play");
  await expect(method).toContainText("rbw-1");
  await expect(method).toContainText("Box counts on 100 of 100 RB runs");
  await card.getByTestId("rbstory-run").scrollIntoViewIfNeeded();
  await page.screenshot({ path: join(SHOTS, `rbw-story-${info.project.name}.png`), fullPage: true });

  // the Coleman story (My backs): its missing modules are left out, not shown empty
  await page.getByTestId("rbwatch-whose-mine").click();
  const c = page.getByTestId("rbwatch-card").first();
  await c.getByTestId("rbwatch-evidence").click();
  await expect(c.getByTestId("rbstory-watch")).toBeVisible();
  await expect(c.getByTestId("rbstory-role")).toContainText("Red-zone touches");
  await expect(c.getByTestId("rbstory-personal")).toContainText("RB1");
  for (const id of ["rbstory-points", "rbstory-script", "rbstory-run", "rbstory-teammates"]) await expect(c.getByTestId(id)).toHaveCount(0);
  await expect(c.getByTestId("rbstory-check")).toBeVisible();
  // a story whose evidence is missing: the notice
  await page.getByTestId("rbwatch-whose-all").click();
  const h = page.locator("[data-testid=rbwatch-card][data-angle=crowded_box]");
  await h.getByTestId("rbwatch-evidence").click();
  await expect(h.getByTestId("rbstory-notice")).toContainText("not built yet");
});

test("the teammate switch asks again; the defense's figures stay", async ({ context, page }) => {
  const calls = await api(context);
  const card = await openMiami(page);
  const pts = await card.getByTestId("rbstory-points-table").innerText();
  await expect(card.locator(`[data-testid=rbstory-teammate][data-gsis="${WRIGHT}"]`)).toHaveAttribute("aria-pressed", "true");
  await card.locator(`[data-testid=rbstory-teammate][data-gsis="${GORDON}"]`).click();
  await expect(card.getByTestId("rbstory")).toHaveAttribute("data-gsis", GORDON);
  await expect(card.getByTestId("rbstory-claim")).toHaveText("Gordon can win through the air.");
  await expect(card.locator(`[data-testid=rbstory-teammate][data-gsis="${GORDON}"]`)).toHaveAttribute("aria-pressed", "true");
  expect(calls.some((c) => c.startsWith("/api/matchups/rb/story?") && c.includes(`gsis_id=${GORDON}`))).toBe(true);
  expect(await card.getByTestId("rbstory-points-table").innerText()).toBe(pts);
  await expect(card.getByTestId("rbstory-values").locator("[data-key=proj_targets] dd")).toHaveText("3.8");
  // his thin box split: counts only
  await card.getByTestId("rbstory-deeper-toggle").click();
  await expect(card.getByTestId("rbstory-box-player")).toContainText("Too few plays to read");
});

test("the score toggle changes the words, never the projection; a thin state shows counts only", async ({ context, page }) => {
  await api(context);
  const card = await openMiami(page);
  const proj = card.getByTestId("rbstory-values").locator("[data-key=proj_points] dd");
  await expect(proj).toHaveText("11.6");
  await expect(card.getByTestId("rbstory-line")).toContainText("6.5-point underdog");
  // the underdog opens on Behind 9+
  await expect(card.getByTestId("rbstory-state-behind")).toHaveAttribute("aria-pressed", "true");
  await expect(card.getByTestId("rbstory-state-team")).toHaveText("22% RB runs · 11 of 50 plays");
  await expect(card.getByTestId("rbstory-state-words")).toContainText("7 of 11 RB carries");
  await card.getByTestId("rbstory-state-close").click();
  await expect(card.getByTestId("rbstory-state-close")).toHaveAttribute("aria-pressed", "true");
  await expect(card.getByTestId("rbstory-state-team")).toHaveText("40% RB runs · 24 of 60 plays");
  await expect(card.getByTestId("rbstory-state-words")).toContainText("17 of 24");
  await expect(proj).toHaveText("11.6");
  await expect(page.getByTestId("rbwatch-card").first().locator("[data-key=proj_points] dd").first()).toHaveText("11.6");
  await expect(card.getByTestId("rbstory-script-note")).toContainText("Historical second halves · no change to projections");
  // thin: the counts, no narrative, no rate
  await card.getByTestId("rbstory-state-ahead").click();
  await expect(card.getByTestId("rbstory-state")).toHaveAttribute("data-thin", "true");
  await expect(card.getByTestId("rbstory-state-team")).toHaveText("9 of 16 plays · Too few plays to read");
  await expect(card.getByTestId("rbstory-state-words")).toHaveCount(0);
  await expect(card.getByTestId("rbstory-state-player")).toHaveCount(0);
  await expect(card.getByTestId("rbstory-state")).not.toContainText("%");
  await expect(proj).toHaveText("11.6");
});

test("yards before contact: Unavailable, never 0", async ({ context, page }) => {
  await api(context);
  const card = await openMiami(page);
  const ybc = card.getByTestId("rbstory-run-table").locator("[data-row=ybc]");
  await expect(ybc.locator("[data-side=offense]")).toHaveText("Unavailable");
  await expect(ybc.locator("[data-side=defense]")).toHaveText("Unavailable");
  await expect(ybc).not.toContainText(/\b0(\.0)?\b/);
  const success = card.getByTestId("rbstory-run-table").locator("[data-row=success]");
  await expect(success.locator("[data-side=offense]")).toContainText("40%");
  await expect(success.locator("[data-side=offense]")).toContainText("48 of 120");
});

test("360 px: no sideways scroll, 44 px targets, the league on its own line", async ({ context, page }) => {
  await api(context);
  await page.setViewportSize({ width: 360, height: 780 });
  const card = await openMiami(page);
  await card.getByTestId("rbstory-deeper-toggle").click();
  await card.getByTestId("rbstory-method-toggle").click();
  await noSideways(page);
  await expect(card.getByTestId("rbstory-run-league").first()).toBeVisible(); // League under the metric on a phone
  for (const id of ["rbwatch-toggle", "rbwatch-evidence", "rbwatch-name", "rbstory-state-behind", "rbstory-metric-success", "rbstory-teammate", "rbstory-deeper-toggle", "rbstory-method-toggle"]) {
    const box = await page.getByTestId(id).first().boundingBox();
    expect(box!.height, `${id} is a 44 px target`).toBeGreaterThanOrEqual(43.5);
  }
});

test("keyboard: the summary, the evidence and the toggles are reachable and work", async ({ context, page }) => {
  await api(context);
  await openRb(page);
  const toggle = page.getByTestId("rbwatch-toggle");
  await toggle.focus();
  await page.keyboard.press("Enter");
  await expect(toggle).toHaveAttribute("aria-expanded", "false");
  await page.keyboard.press("Space");
  await expect(toggle).toHaveAttribute("aria-expanded", "true");
  // Tab forward to All backs, then to the first card's evidence button
  const reach = async (testid: string) => {
    for (let i = 0; i < 30; i++) {
      await page.keyboard.press("Tab");
      if (await page.evaluate((t) => document.activeElement?.getAttribute("data-testid") === t, testid)) return;
    }
    throw new Error(`${testid} not reached by Tab`);
  };
  await reach("rbwatch-whose-all");
  await page.keyboard.press("Enter");
  await expect(page.getByTestId("rbwatch-card")).toHaveCount(3);
  await reach("rbwatch-evidence");
  await page.keyboard.press("Enter");
  const card = page.getByTestId("rbwatch-card").first();
  await expect(card.getByTestId("rbstory-watch")).toBeVisible();
  await reach("rbstory-state-close");
  await page.keyboard.press("Enter");
  await expect(card.getByTestId("rbstory-state-close")).toHaveAttribute("aria-pressed", "true");
  await reach("rbstory-metric-stuff");
  await page.keyboard.press("Space");
  await expect(card.getByTestId("rbstory-metric-stuff")).toHaveAttribute("aria-pressed", "true");
  await reach("rbstory-deeper-toggle");
  await page.keyboard.press("Enter");
  await expect(card.getByTestId("rbstory-deeper")).toBeVisible();
});

test("screenshots of the expanded story at 2× (360 phone, 1300 desktop)", async ({ browser }, info) => {
  test.skip(info.project.name !== "desktop", "once");
  const dir = process.env.SHOTS_RBW_2X ?? join(SHOTS, "rbw-2x");
  mkdirSync(dir, { recursive: true });
  for (const [name, width, height, mobile] of [
    ["phone-360", 360, 780, true],
    ["desktop-1300", 1300, 900, false],
  ] as const) {
    const context = await browser.newContext({ viewport: { width, height }, deviceScaleFactor: 2, isMobile: mobile, hasTouch: mobile, serviceWorkers: "block" });
    await api(context);
    const page = await context.newPage();
    const card = await openMiami(page);
    await card.getByTestId("rbstory-deeper-toggle").click();
    await card.getByTestId("rbstory-method-toggle").click();
    await noSideways(page);
    await page.getByTestId("rbwatch").screenshot({ path: join(dir, `rbw-story-${name}.png`) });
    await context.close();
  }
});
