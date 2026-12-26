// ISAF brief B (Trends, Rankings): research screens easier to scan.
// Trends: the answer is a table — player, expected, actual, the signed difference (the payload's own gap: a real minus,
// ▲ / ▼ beside the colour) — the data window and "descriptive" under the title, the method and the historical grade
// in "How this is measured" after the results. Rankings: position, period and search in one row, "Week 4 · 216 WR ·
// 16 tiers" from the data, the tier rule on demand, the matchup and who has him on the row's second line, "My players"
// only where the API sent ownership. Phone 390 (and 320), desktop 1300. Screenshots: SHOTS_ISAFB (default e2e/.out).
import { expect, test, type BrowserContext, type Page } from "@playwright/test";
import { mkdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { DYNASTY, FIXTURES, SCRUBS, serveFixtures } from "../fixtures";

const SHOTS = process.env.SHOTS_ISAFB ?? join(import.meta.dirname, "..", ".out");
mkdirSync(SHOTS, { recursive: true });
type Rec = Record<string, { status: number; body: { rows: { rostered_by_roster_id?: number | null; key: string }[]; total: number; week: number; tiers: number } }>;
const REC = JSON.parse(readFileSync(join(FIXTURES, "ip2", "api_ip2.json"), "utf8")) as Rec;
const SCRUBS_WR = REC[`/api/rankings?league=${SCRUBS}&limit=50&offset=0&position=WR&view=week`].body;
const REF_WR = REC["/api/rankings?league=ref%3Ahalf&limit=50&offset=0&position=WR&view=week"].body;

/** /api/rankings from IP-2's recordings: the league's (or browsing's) first WR page, whatever the limit asked. */
async function rankingsApi(context: BrowserContext, asked: string[]) {
  await context.route(/^https?:\/\/(?!localhost)/, (route) => route.abort());
  await serveFixtures(context);
  await context.route(/\/api\/rankings\?/, (route) => {
    const u = new URL(route.request().url());
    asked.push(u.search);
    const body = /^ref:/.test(u.searchParams.get("league") ?? "") ? REF_WR : SCRUBS_WR;
    return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(body) });
  });
}

async function noSideways(page: Page) {
  const { sw, iw } = await page.evaluate(() => ({ sw: document.documentElement.scrollWidth, iw: window.innerWidth }));
  expect(sw, "no sideways page scroll").toBeLessThanOrEqual(iw);
}
const top = async (page: Page, testid: string) =>
  page.getByTestId(testid).first().evaluate((e) => Math.round(e.getBoundingClientRect().top + window.scrollY));

test("Trends: the table leads — expected, actual, the signed difference; window and method after", async ({ page, context }, info) => {
  await serveFixtures(context);
  const t = JSON.parse(readFileSync(join(FIXTURES, `trends_${DYNASTY}.json`), "utf8")) as {
    season: number;
    players: { player_name: string; gap: number | null; xppg: number | null; ppg: number | null; latest_week: number | null }[];
  };
  const withGap = t.players.filter((p) => p.gap !== null).sort((a, b) => a.gap! - b.gap!);
  const [due, hot] = [withGap[0], withGap[withGap.length - 1]];
  const last = Math.max(...t.players.map((p) => p.latest_week ?? 0));
  await page.goto(`/trends?league=${DYNASTY}&team=12`);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Actual vs expected points per game");
  await expect(page.getByTestId("trends-window")).toHaveText(`${t.season} regular season, weeks 1–${last} · Forever Unclean Dynasty scoring.`);
  await expect(page.getByTestId("trends-descriptive")).toHaveText("Descriptive: what has happened, not a forecast.");
  // the columns, then the two rows with the payload's numbers (one decimal, a real minus sign, ▲ / ▼ beside the colour)
  const table = page.getByTestId("trends-table");
  await expect(table.locator("thead th")).toHaveText(["Player", "Expected", "Actual", "Difference"]);
  const one = (v: number | null) => (v === null ? "—" : v.toFixed(1));
  const signed = (v: number) => `${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v).toFixed(1)}`;
  for (const [testid, p, glyph] of [["card-due", due, "▼"], ["card-hot", hot, "▲"]] as const) {
    const row = page.getByTestId(testid);
    await expect(row.getByTestId("trends-lead-name")).toHaveText(p.player_name);
    await expect(row.getByTestId("lead-expected")).toHaveText(one(p.xppg));
    await expect(row.getByTestId("lead-actual")).toHaveText(one(p.xppg! + p.gap!)); // his points over the expected value's own games
    await expect(row.getByTestId("lead-diff")).toContainText(glyph); // the cue beside the colour
    await expect(row.getByTestId("lead-diff")).toContainText(signed(Number(one(p.xppg! + p.gap!)) - Number(one(p.xppg)))); // as printed
  }
  expect(signed(due.gap!)).toMatch(/^−/); // U+2212, never a hyphen
  // the summary that repeated both rows is gone; the grade waits in "How this is measured", after the results
  await expect(page.getByTestId("answer")).not.toContainText("Below expectation:");
  await expect(page.getByTestId("trends-record")).toBeHidden();
  const howto = page.getByTestId("howto");
  await expect(howto.locator("summary")).toHaveText(/How this is measured/);
  expect(await top(page, "howto")).toBeGreaterThan(await top(page, "trends-list"));
  expect(await top(page, "trends-table")).toBeLessThan(await top(page, "trends-list"));
  await noSideways(page);
  const name = info.project.name;
  console.log(`[isafb] trends ${name} ${page.viewportSize()!.width}: table ${await top(page, "trends-table")} first list row ${await top(page, "player-row")} howto ${await top(page, "howto")}`);
  await page.screenshot({ path: join(SHOTS, `isafb-trends-${name}.png`) });
  await howto.locator("summary").click();
  await expect(page.getByTestId("trends-window-detail")).toContainText("per game over the same games");
  if (name === "phone") {
    await page.setViewportSize({ width: 320, height: 700 });
    await noSideways(page);
    await page.evaluate(() => window.scrollTo(0, 0));
    await page.screenshot({ path: join(SHOTS, `isafb-trends-320.png`) });
    await page.setViewportSize({ width: 430, height: 932 });
    await noSideways(page);
  }
});

test("Rankings: one control row, a summary from the data, the tier rule on demand, owner and matchup on line two", async ({ page, context }, info) => {
  const asked: string[] = [];
  await rankingsApi(context, asked);
  await page.goto(`/rankings?league=${SCRUBS}&team=2`);
  await expect(page.getByTestId("rankings-row").first()).toBeVisible();
  await expect(page.getByTestId("rankings-summary")).toHaveText(`Week ${SCRUBS_WR.week} · ${SCRUBS_WR.total} WR · ${SCRUBS_WR.tiers} tiers`);
  await expect(page.getByTestId("rankings-answer")).toContainText("League of Scrubs scoring");
  // position, period and search on one row (the same top edge)
  const ys = await Promise.all(["rankings-pos", "rankings-view", "rankings-search"].map((t) => top(page, t)));
  expect(Math.max(...ys) - Math.min(...ys), "one control row").toBeLessThanOrEqual(1);
  for (const t of ["rankings-pos", "rankings-view", "rankings-search", "rankings-tier-help", "rankings-mine"]) {
    const b = await page.getByTestId(t).boundingBox();
    expect(b!.height, `${t} is a 44 px target`).toBeGreaterThanOrEqual(44);
  }
  await expect(page.getByTestId("rankings-pos")).toHaveValue("WR");
  await expect(page.getByTestId("rankings-view")).toHaveValue("week");
  // the tier rule: on demand
  await expect(page.getByTestId("rankings-tier-words")).toBeHidden();
  await page.getByTestId("rankings-tier-help").click();
  await expect(page.getByTestId("rankings-tier-help")).toHaveAttribute("aria-expanded", "true");
  await expect(page.getByTestId("rankings-tier-words")).toContainText("fewer than 55 weeks in 100");
  await page.getByTestId("rankings-tier-help").click();
  await expect(page.getByTestId("rankings-tier-words")).toBeHidden();
  const tierY = await top(page, "tier-break");
  console.log(`[isafb] rankings ${info.project.name} ${page.viewportSize()!.width}: first tier ${tierY} first row ${await top(page, "rankings-row")}`);
  if (info.project.name === "phone") {
    expect(tierY, "the first tier well above the old 546 px").toBeLessThan(450);
    // the second line: the game, its matchup and who has him
    const line2 = page.getByTestId("rankings-row").first().getByTestId("rankings-line2");
    await expect(line2.getByTestId("rankings-chip")).toBeVisible();
    await expect(line2.getByTestId("rankings-owner")).toBeVisible();
    await expect(line2.getByTestId("rankings-owner")).toContainText(/Who has him:\s\S/);
  }
  await noSideways(page);
  await page.screenshot({ path: join(SHOTS, `isafb-rankings-${info.project.name}.png`) });

  // My players: the API's largest page, the team's own rows, their ranks and tiers kept; off again
  const mine = SCRUBS_WR.rows.filter((r) => r.rostered_by_roster_id === 2).map((r) => r.key);
  expect(mine.length).toBeGreaterThan(0);
  await page.getByTestId("rankings-mine").click();
  await expect(page).toHaveURL(/mine=1/);
  await expect(page.getByTestId("rankings-mine")).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByTestId("rankings-row")).toHaveCount(mine.length);
  expect(await page.getByTestId("rankings-row").evaluateAll((els) => els.map((e) => e.getAttribute("data-key")))).toEqual(mine);
  expect(asked.some((s) => /[?&]limit=200(&|$)/.test(s) && /[?&]offset=0(&|$)/.test(s))).toBe(true);
  await expect(page.getByTestId("rankings-count")).toHaveText(`Your ${mine.length} of the top 50 wide receivers (${SCRUBS_WR.total} ranked)`);
  await expect(page.getByTestId("rankings-prev")).toHaveCount(0);
  await noSideways(page);
  await page.screenshot({ path: join(SHOTS, `isafb-rankings-mine-${info.project.name}.png`) });
  // a refresh keeps it (the URL holds it); a second tap turns it off (filters replace the history entry, as before)
  await page.reload();
  await expect(page.getByTestId("rankings-row")).toHaveCount(mine.length);
  await page.getByTestId("rankings-mine").click();
  await expect(page).not.toHaveURL(/mine=1/);
  await expect(page.getByTestId("rankings-row")).toHaveCount(50);

  if (info.project.name === "phone") {
    await page.setViewportSize({ width: 320, height: 700 });
    await page.evaluate(() => window.scrollTo(0, 0));
    await noSideways(page);
    console.log(`[isafb] rankings 320: first tier ${await top(page, "tier-break")}`);
    await page.screenshot({ path: join(SHOTS, `isafb-rankings-320.png`) });
  }
});

test("Rankings browsing (no league): no My players, the same one-row controls", async ({ page, context }) => {
  await rankingsApi(context, []);
  await page.goto("/rankings?league=ref:half");
  await expect(page.getByTestId("rankings-row").first()).toBeVisible();
  await expect(page.getByTestId("rankings-mine")).toHaveCount(0);
  await expect(page.getByTestId("rankings-summary")).toHaveText(`Week ${REF_WR.week} · ${REF_WR.total} WR · ${REF_WR.tiers} tiers`);
  // a shared mine=1 link without a league is ignored: the normal page
  await page.goto("/rankings?league=ref:half&mine=1");
  await expect(page.getByTestId("rankings-row")).toHaveCount(50);
  await noSideways(page);
});

test("Rankings: a mine=1 link where the API sent no ownership falls back to the normal page", async ({ page, context }) => {
  const asked: string[] = [];
  await context.route(/^https?:\/\/(?!localhost)/, (route) => route.abort());
  await serveFixtures(context);
  const bare = structuredClone(SCRUBS_WR);
  for (const r of bare.rows as Record<string, unknown>[]) {
    delete r.rostered_by_roster_id;
    delete r.rostered_by_team;
  }
  await context.route(/\/api\/rankings\?/, (route) => {
    asked.push(new URL(route.request().url()).search);
    return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(bare) });
  });
  await page.goto(`/rankings?league=${SCRUBS}&team=2&mine=1`);
  await expect(page.getByTestId("rankings-count")).toHaveText(`Showing 1–50 of ${SCRUBS_WR.total} wide receivers`);
  await expect(page.getByTestId("rankings-row")).toHaveCount(50);
  await expect(page.getByTestId("rankings-next")).toBeVisible();
  await expect(page.getByTestId("rankings-mine")).toHaveCount(0);
  // the 200-row read was tried once, then the normal page of 50
  expect(asked.some((s) => /[?&]limit=50(&|$)/.test(s))).toBe(true);
  expect(asked.filter((s) => /[?&]limit=200(&|$)/.test(s)).length).toBeLessThanOrEqual(1);
});
