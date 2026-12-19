// ISAF brief § C items 1–3 on fixtures: Season Outlook's "Not playing" scoped to the selected roster (IR and taxi
// included) with the table first and a lead that keeps the lineup value apart from his projected points; Waivers'
// "Hold your roster" said once with the best alternative in one line, the claims' timing before any recommendation,
// one precision per claim card and one add / drop block; the claims' window said as "next 4 NFL weeks (15–18)".
// Fixtures: web/fixtures/isaf-c/*.json — the live API's answers of 19 Dec 2026 (week 15) for the dynasty's team 12 and
// League of Scrubs' team 2 (the waiver answers trimmed to a few rows), served over the saved fixtures.
import { expect, test, type Page } from "@playwright/test";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { DYNASTY, FIXTURES, SCRUBS, serveFixtures } from "../fixtures";
import { serveDecisions } from "../decisions-fixtures";

const raw = (name: string) => readFileSync(join(FIXTURES, "isaf-c", name), "utf8");
// eslint-disable-next-line @typescript-eslint/no-explicit-any -- the saved API answers, read as JSON
const fx = (name: string): any => JSON.parse(raw(name));

test.beforeEach(async ({ context }) => {
  await serveFixtures(context);
  await serveDecisions(context);
});

async function serveLive(page: Page, opts: { myWeek?: "ok" | "fail" } = {}) {
  await page.route(/\/api\/ros\?/, (r) => r.fulfill({ contentType: "application/json", body: raw("ros-outlook_dynasty_12.json") }));
  await page.route(/\/api\/my-week\?/, (r) =>
    opts.myWeek === "fail" ? r.fulfill({ status: 500, body: "{}" }) : r.fulfill({ contentType: "application/json", body: raw("my-week_dynasty_12.json") }),
  );
}

async function noSidewaysScroll(page: Page) {
  const { sw, iw } = await page.evaluate(() => ({ sw: document.documentElement.scrollWidth, iw: window.innerWidth }));
  expect(sw, "page wider than the screen").toBeLessThanOrEqual(iw);
}
const top = (page: Page, testid: string) =>
  page.evaluate((t) => (document.querySelector(`[data-testid="${t}"]`) as HTMLElement).getBoundingClientRect().top + window.scrollY, testid);

test("Season outlook: Not playing is your roster only (IR and taxi by id), the table first, the lead apart from his points", async ({ page }) => {
  const ros = fx("ros-outlook_dynasty_12.json");
  const mw = fx("my-week_dynasty_12.json");
  expect(ros.not_playing.length).toBe(108); // the league-wide list the live page counted
  const roster = new Set(mw.lineup_full.map((r: { gsis_id: string }) => r.gsis_id));
  const mine = ros.not_playing.filter((r: { gsis_id: string }) => roster.has(r.gsis_id));
  expect(mine.map((r: { player_name: string }) => r.player_name).sort()).toEqual(["Kenny Gainwell", "Michael Penix Jr."]); // both on IR
  await serveLive(page);
  await page.goto(`/ros?league=${DYNASTY}&team=12`);
  await expect(page.getByTestId("ros-title")).toHaveText("My roster outlook");
  const np = page.getByTestId("ros-not-playing");
  await expect(np.locator("h2")).toHaveText("Not playing · 2");
  await expect(np.getByTestId("ros-not-playing-row")).toHaveCount(2);
  await expect(np).toContainText("IR and taxi included");
  // the lead: who, the value to the lineup, the starts and their weeks; the 74 projected points kept apart
  await expect(page.getByTestId("ros-lineup-answer")).toHaveText("Bo Nix · +42 pts over replacement · 3 projected starts · Weeks 15–17");
  await expect(page.getByTestId("ros-lead-apart")).toHaveText("+42 is what your lineup loses without him over weeks 15–17 — not his 74 projected points.");
  // the table before the honesty box and the Not playing group
  expect(await top(page, "ros-table")).toBeLessThan(await top(page, "ros-honesty"));
  expect(await top(page, "ros-table")).toBeLessThan(await top(page, "ros-not-playing"));
  await noSidewaysScroll(page);
  // the position filter applies after the roster scope
  await page.getByTestId("ros-pos-QB").click();
  await expect(page.getByTestId("ros-not-playing").getByTestId("ros-not-playing-row")).toHaveCount(1);
  await expect(page.getByTestId("ros-not-playing")).toContainText("Michael Penix Jr.");
  await page.getByTestId("ros-pos-WR").click();
  await expect(page.getByTestId("ros-not-playing")).toHaveCount(0);
  // the league-wide list stays in the broader views
  await page.getByTestId("ros-pos-ALL").click();
  await page.getByTestId("ros-view-projections").click();
  await expect(page.getByTestId("ros-not-playing").locator("h2")).toHaveText("Not playing · 108");
  await page.getByTestId("ros-view-upgrades").click();
  await expect(page.getByTestId("ros-not-playing").locator("h2")).toHaveText("Not playing · 106");
});

test("Season outlook without a roster set: no scoped count, the league-wide list is one tap away", async ({ page }) => {
  await serveLive(page, { myWeek: "fail" });
  await page.goto(`/ros?league=${DYNASTY}&team=12`);
  await expect(page.getByTestId("ros-table")).toBeVisible();
  await expect(page.getByTestId("ros-not-playing")).toHaveCount(0);
  await expect(page.getByTestId("ros-not-playing-elsewhere")).toBeVisible();
  await page.getByTestId("ros-not-playing-elsewhere").getByRole("button", { name: "Projections" }).click();
  await expect(page.getByTestId("ros-not-playing").locator("h2")).toHaveText("Not playing · 108");
});

test("Waivers, dynasty with nothing worth a claim: Hold your roster once, the alternative in one line, the timing first", async ({ page }) => {
  const w = fx("waivers_dynasty_12.json");
  await page.route(/\/api\/waivers\?/, (r) => r.fulfill({ contentType: "application/json", body: raw("waivers_dynasty_12.json") }));
  await page.goto(`/waivers?league=${DYNASTY}&team=12`);
  await expect(page.getByTestId("waiver-answer")).toHaveText("Hold your roster.");
  await expect(page.getByTestId("waiver-hold-alt")).toHaveText(
    "Best alternative: Emanuel Wilson for Adam Randall · +0.4 this week · +1.1 over the next 4 NFL weeks (15–18), after what the drop costs — not worth the roster spot.",
  );
  // the API's no-claim paragraph is not repeated in the Help now / Bye coverage view
  await expect(page.getByText(w.no_worthwhile_move.words)).toHaveCount(0);
  await expect(page.getByTestId("view-line")).toHaveCount(0);
  // processing, lock, dropped players and the roster spot — apart, and above the answer
  await expect(page.getByTestId("waiver-deadline")).toHaveText("every day except Saturday at 5:00 AM ET (FAAB blind bids)");
  await expect(page.getByTestId("waiver-deadline").locator("time")).toHaveAttribute("datetime", w.deadline.runs_at);
  await expect(page.getByTestId("waiver-lock")).toHaveText("at their own kickoff · next game Saturday 5:00 PM ET");
  await expect(page.getByTestId("waiver-clear")).toHaveText("on waivers 1 day before anyone can add them");
  await expect(page.getByTestId("waiver-eligibility")).toHaveText("roster full: each claim needs a drop");
  expect(await top(page, "waiver-timing")).toBeLessThan(await top(page, "waiver-answer"));
  await noSidewaysScroll(page);
});

test("Waivers, redraft: one precision on the Bo Nix card, one add / drop block, the window as NFL weeks", async ({ page }) => {
  const w = fx("waivers_scrubs_2.json");
  await page.route(/\/api\/waivers\?/, (r) => r.fulfill({ contentType: "application/json", body: raw("waivers_scrubs_2.json") }));
  await page.goto(`/waivers?league=${SCRUBS}&team=2`);
  await expect(page.getByTestId("waiver-answer")).toContainText("Each card's total is its gain over the next 4 NFL weeks (15–18).");
  const card = page.getByTestId("top-move").first();
  await expect(card.getByTestId("claim-add")).toHaveText("Bo Nix");
  await expect(card.getByTestId("top-move-horizon")).toHaveText("Helps this week");
  await expect(card.getByTestId("claim-gain")).toHaveText("+1.7");
  await expect(card.getByTestId("claim-gain-2")).toHaveText("+1.7");
  await expect(card.getByTestId("claim-gain-box")).toContainText("Next 4 NFL weeks (15–18)");
  await expect(card).not.toContainText("about 2");
  await expect(card.getByTestId("claim-lead")).toHaveCount(0);
  await expect(card.getByTestId("claim-total")).toHaveCount(0);
  await expect(card.getByTestId("claim-drop")).toHaveText("Caleb Douglas");
  await expect(card.getByTestId("claim-cost")).toHaveCount(1);
  await expect(card.getByTestId("claim-cost")).toHaveText(w.top3[0].cost);
  // the kicker's card: still this week only, a rough guide
  await expect(page.getByTestId("top-move").nth(1).getByTestId("top-move-horizon")).toHaveText("Helps this week: a rough guide");
  expect(await top(page, "waiver-timing")).toBeLessThan(await top(page, "top3"));
  await noSidewaysScroll(page);
});

for (const width of [320, 430]) {
  test(`no sideways scroll at ${width} px: Season outlook and both Waivers`, async ({ page }) => {
    await page.setViewportSize({ width, height: 844 });
    await serveLive(page);
    await page.goto(`/ros?league=${DYNASTY}&team=12`);
    await expect(page.getByTestId("ros-table")).toBeVisible();
    await noSidewaysScroll(page);
    for (const [lg, t, f] of [[DYNASTY, 12, "waivers_dynasty_12.json"], [SCRUBS, 2, "waivers_scrubs_2.json"]] as const) {
      await page.unroute(/\/api\/waivers\?/);
      await page.route(/\/api\/waivers\?/, (r) => r.fulfill({ contentType: "application/json", body: raw(f) }));
      await page.goto(`/waivers?league=${lg}&team=${t}`);
      await expect(page.getByTestId("waiver-timing")).toBeVisible();
      await noSidewaysScroll(page);
    }
  });
}
