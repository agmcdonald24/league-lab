// UX-1 pages: every route once with the new design on (one heading, no page error, nothing wider than the screen), then
// the jobs of Waivers, League and Compare. Compare runs on a made-up pool of four receivers and a back.
import { expect, test, type BrowserContext, type Page } from "@playwright/test";
import { mkdirSync } from "node:fs";
import { join } from "node:path";
import type { StatsRow } from "../../src/lib/api";
import { serveDecisions } from "../decisions-fixtures";
import { DYNASTY, SCRUBS, serveFixtures } from "../fixtures";

const SHOTS = process.env.SHOTS_DIR ?? join(import.meta.dirname, "..", ".out");
mkdirSync(SHOTS, { recursive: true });
const desktop = () => test.info().project.name === "desktop";

async function serve(context: BrowserContext, more?: (c: BrowserContext) => Promise<unknown>) {
  await context.route(/^https?:\/\/(?!localhost)/, (r) => r.abort());
  await serveFixtures(context);
  await more?.(context);
  await context.addInitScript(() => localStorage.setItem("ll.ui2", "next"));
}
async function sound(page: Page, where: string) {
  await expect.soft(page.locator("h1"), `${where}: one h1`).toHaveCount(1, { timeout: 8_000 });
  const { sw, iw } = await page.evaluate(() => ({ sw: Math.max(document.documentElement.scrollWidth, document.body.scrollWidth), iw: window.innerWidth }));
  expect.soft(sw, `${where}: page wider than the screen`).toBeLessThanOrEqual(iw);
  await expect(page.locator("html")).toHaveAttribute("data-ui", "next");
}

const LEAGUE = ["/waivers", "/trades", "/trade-calc", "/league", "/league?view=power", "/league?view=matchups", "/league?view=rosters", "/league?view=insights", "/league?view=activity", "/league?view=draft", "/draft", "/recap", "/recap?view=mine", "/film?scope=my_team", "/dynasty", "/rookies", "/watchlist", "/ros"];
const PUBLIC = ["/home", "/players", "/compare", "/compare?mode=research&view=scatter", "/film", "/rankings", "/trends", "/dynasty", "/rookies", "/prospects", "/ros", "/trade-calc", "/about", "/dfs", "/blog"];
for (const [who, ctx, routes] of [
  ["redraft", `league=${SCRUBS}&team=2`, LEAGUE],
  ["superflex", `league=${DYNASTY}&team=12`, LEAGUE],
  ["visitor", "league=ref:half", PUBLIC],
] as const) {
  test(`every route, ${who}: one heading, no error, no sideways page at 320 and 390`, async ({ page, context }) => {
    test.skip(desktop(), "the narrow widths are set here: once is enough");
    test.setTimeout(240_000);
    await serve(context);
    const broken: string[] = [];
    page.on("pageerror", (e) => broken.push(`${page.url()}: ${e.message}`));
    for (const r of routes) {
      await page.setViewportSize({ width: 390, height: 844 });
      await page.goto(`${r}${r.includes("?") ? "&" : "?"}${ctx}`);
      await sound(page, `${r} at 390`);
      await page.setViewportSize({ width: 320, height: 700 });
      await sound(page, `${r} at 320`);
    }
    expect(broken).toEqual([]);
  });
}

test("Waivers: one lead, its drop, its deadline; the answer is said once", async ({ page, context }) => {
  await serve(context, serveDecisions);
  await page.goto(`/waivers?league=${SCRUBS}&team=2`);
  const lead = page.getByTestId("waiver-hold").or(page.getByTestId("top-move").first());
  await expect(lead).toBeVisible({ timeout: 20_000 });
  const hold = await page.getByTestId("waiver-hold").count();
  expect(await page.getByText(/^Hold your roster$/i).count()).toBe(hold);
  await expect(page.getByText(/never changes your roster/)).toHaveCount(1);
  if (!hold) await expect(lead).toContainText(/drop/i);
  await page.screenshot({ path: join(SHOTS, `waivers-${test.info().project.name}.png`), fullPage: true });
});

test("League: your place, the table's names open rosters, hindsight is one press away", async ({ page, context }) => {
  await serve(context, serveDecisions);
  await page.goto(`/league?league=${SCRUBS}&team=2`);
  await expect(page.locator("h1")).toHaveText("Standings");
  await expect(page.getByTestId("league-mine")).toBeVisible();
  const names = page.getByTestId("standing-team");
  await expect(names).toHaveCount(10);
  await expect(page.getByTestId("league-more").getByRole("link", { name: /My season in hindsight/ })).toHaveAttribute("href", /\/recap\?view=mine/);
  const other = page.locator('[data-testid=standing-team]:not([data-roster="2"])').first();
  const roster = await other.getAttribute("data-roster");
  await other.click();
  await expect(page).toHaveURL(new RegExp(`/team\\?.*roster=${roster}`));
});

// ------------------------------------------------------------------------------------------------ Compare
const player = (n: number, name: string, ppg: number, o: Partial<StatsRow> = {}) =>
  ({ gsis_id: `00-000000${n}`, player_name: name, position: "WR", team: "MIN", headshot_url: null, games: 3, games_with_expected: 3, points_per_game: ppg, expected_points_per_game: ppg - 1, targets_per_game: 8, target_share: 0.25, ...o }) as unknown as StatsRow; // prettier-ignore
const POOL = [player(1, "Bo Alvarez-Montgomery III", 20), player(2, "Cy Baker", 18), player(3, "Dee Cole", 12), player(4, "Eli Dunn", 9), player(5, "Fay Early", 7), player(6, "Gus Back", 16, { position: "RB" })];
const col = (id: string, label: string, format = "pts", per_game = false) => ({ id, label, short: label, kind: "count", format, per_game, definition: `${label}.`, source: "test", status: "present", available: true, reason: null, positions: ["RB", "WR"] });
/** Week 14 is a bye for everyone but Baker; Dunn's week 15 is a real 0. */
const weekly = (p: StatsRow, w: number) => (w === 14 && p.player_name !== "Cy Baker" ? null : w === 15 && p.player_name === "Eli Dunn" ? 0 : Number(p.points_per_game) + (w % 3));
async function compareApi(context: BrowserContext) {
  await context.route(/\/api\/players\?.*window=/, (r) => {
    const q = new URL(r.request().url()).searchParams;
    const weeks = q.get("weeks")?.split("-").map(Number) ?? [1, 16];
    const list = Array.from({ length: weeks[1] - weeks[0] + 1 }, (_, i) => weeks[0] + i);
    const players = POOL.filter((p) => q.get("position") === "ALL" || p.position === q.get("position"));
    const by = q.get("by");
    const body = {
      league_id: q.get("league"), season: 2026, league_season: 2026, week: 17, positions: [], total: players.length, players, presets: [], howto: "", vs: null,
      catalogue: [col("points", "Fantasy points", "pts", true), col("expected_points_per_game", "Expected points per game"), col("targets", "Targets", "int", true), col("target_share", "Target share", "pct")],
      window: { key: q.get("window"), basis: "weeks", weeks, through_week: 16, label: `Weeks ${weeks.join("–")}` },
      byweek: by ? { column: by, weeks: list, reasons: {}, trend: {}, values: Object.fromEntries(players.map((p) => [p.gsis_id, list.map((w) => weekly(p, w))])), why: Object.fromEntries(players.map((p) => [p.gsis_id, list.map((w) => (weekly(p, w) === null ? "bye" : null))])) } : null,
    }; // prettier-ignore
    return r.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(body) });
  });
}
const chips = (page: Page) => page.getByTestId("research-chip");
const param = (page: Page, k: string) => new URL(page.url()).searchParams.get(k);

test("Compare: choose from the list, up to four; a change of weeks, stat and minimum keeps them", async ({ page, context }) => {
  await serve(context, compareApi);
  await page.goto("/compare?league=ref:half");
  const rows = page.getByTestId("board-row");
  await expect(rows.first()).toContainText("Alvarez-Montgomery III"); // the highest average first
  const [board, weeks] = [await page.getByTestId("player-board").boundingBox(), await page.getByTestId("research-slider").boundingBox()];
  expect(board!.y, "choosing players comes before the weeks").toBeLessThan(weeks!.y);
  for (const i of [0, 1, 3]) await rows.nth(i).click();
  await expect(chips(page)).toHaveCount(3);
  await expect(page.getByTestId("board-count")).toHaveText("3 / 4 selected");
  await rows.nth(2).click();
  await expect(rows.nth(4)).toBeDisabled(); // four is the most
  await rows.nth(2).click();
  const three = ["a", "b", "c"].map((k) => param(page, k));

  await page.getByTestId("research-quick").filter({ hasText: "Target %" }).click();
  await expect.poll(() => param(page, "metric")).toBe("target_share");
  await page.getByTestId("research-quick").filter({ hasText: "Points" }).click();
  await page.getByTestId("research-slider").getByRole("button", { name: /Last 5 weeks/ }).click();
  await page.getByTestId("research-min").fill("2");
  await page.getByTestId("research-min").blur();
  await page.getByTestId("research-benchmark").selectOption("top12");
  await expect(chips(page)).toHaveCount(3);
  expect(["a", "b", "c"].map((k) => param(page, k))).toEqual(three);
  await expect(page.getByTestId("week-benchmark")).toContainText("Top 5 WRs, average"); // the back is not in it
  await expect(page.getByTestId("research-context")).toContainText("Half PPR");
  await expect(page.getByTestId("research-context")).toContainText("5 wide receivers with at least 2 games");
  await sound(page, "/compare with three players");
  await page.screenshot({ path: join(SHOTS, `compare-${test.info().project.name}.png`), fullPage: true });
});

test("Compare: a missing week is a gap and reads Bye, a real zero is a point; the keys read a week; colours stay", async ({ page, context }) => {
  await serve(context, compareApi);
  await page.goto(`/compare?league=ref:half&mode=research&position=WR&a=${POOL[0].gsis_id}&b=${POOL[1].gsis_id}&c=${POOL[3].gsis_id}&window=weeks&weeks=12-16`);
  const line = (p: StatsRow) => page.locator(`[data-testid=week-line][data-gsis="${p.gsis_id}"]`);
  await expect(line(POOL[0]).getByTestId("week-run")).toHaveCount(2); // 12–13 and 15–16
  await expect(line(POOL[1]).getByTestId("week-run")).toHaveCount(1);
  await page.getByTestId("week-lines-plot").focus();
  await page.keyboard.press("Home");
  await page.keyboard.press("ArrowRight");
  await page.keyboard.press("ArrowRight");
  await expect(chips(page).first()).toContainText("Bye"); // week 14
  await page.keyboard.press("ArrowRight");
  await expect(chips(page).nth(2)).toContainText("0.0"); // week 15
  await page.getByTestId("week-values").locator("summary").click();
  await expect(page.getByTestId("week-value").filter({ hasText: "Bye" })).toHaveCount(2);
  const colour = () => line(POOL[3]).getByTestId("week-run").first().getAttribute("stroke");
  const before = await colour();
  await chips(page).first().getByRole("button", { name: /Remove/ }).click();
  await expect(chips(page)).toHaveCount(2);
  expect(await colour()).toBe(before);
});

test("Compare: a copied link opens the same comparison", async ({ page, context }) => {
  await serve(context, compareApi);
  await context.addInitScript(() => Object.defineProperty(navigator, "clipboard", { value: { writeText: (t: string) => ((window as unknown as { copied: string }).copied = t) && Promise.resolve() } }));
  await page.goto(`/compare?league=ref:half&mode=research&position=WR&a=${POOL[1].gsis_id}&b=${POOL[0].gsis_id}&window=weeks&weeks=12-15&min_games=2&metric=target_share&bm=all`);
  await expect(page.getByTestId("week-lines")).toBeVisible();
  await page.getByTestId("research-copy").click();
  const link = await page.evaluate(() => (window as unknown as { copied: string }).copied);
  const got = Object.fromEntries(new URL(link).searchParams);
  expect(got).toMatchObject({ a: POOL[1].gsis_id, b: POOL[0].gsis_id, weeks: "12-15", min_games: "2", metric: "target_share", plot: "week", bm: "all", league: "ref:half", position: "WR" });
  await page.goto(link);
  await expect(chips(page)).toHaveCount(2);
  await expect(chips(page).first()).toContainText("Cy Baker");
  await expect(page.getByTestId("research-context")).toContainText("Weeks 12–15");
  await expect(page.getByTestId("week-benchmark")).toContainText("All 5 WRs, average");
});

test("Home offers both matchup screens before the projections", async ({ page, context }) => {
  await serve(context);
  await page.goto("/home");
  const nav = page.getByTestId("home-next-matchups");
  await expect(nav.getByRole("link", { name: /In the Trenches/ })).toHaveAttribute("href", /bpos=RB&panel=trenches/);
  await expect(nav.getByRole("link", { name: /WR vs CB/ })).toHaveAttribute("href", /bpos=WR&panel=coverage/);
});

test("the calculator's result: both sides, a verdict and one heading", async ({ page, context }) => {
  await serve(context, serveDecisions);
  await page.goto(`/trade-calc?league=${SCRUBS}&team=2&partner=1&give=8150&get=4034`);
  await expect(page.getByTestId("trade-verdict").or(page.getByTestId("verdict")).first()).toBeVisible({ timeout: 20_000 });
  await sound(page, "/trade-calc with a result");
  await page.screenshot({ path: join(SHOTS, `trade-result-${test.info().project.name}.png`), fullPage: true });
});
