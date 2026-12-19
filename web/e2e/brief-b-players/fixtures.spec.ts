// The brief (B · Player stats): the view's explanation behind a named info control beside View, the export its own
// action; on a phone Key stats opens compact (player, position / team, games, fantasy points per game and one sortable
// metric) inside the ~356 px a 390 px phone has, the view's every column one tap away with the name sticky; "All" shows
// fantasy points per game and the total (the answer's own `points`), no targets for a quarterback; QB / RB / WR / TE keep
// their columns; the CSV, the sort, the deep links and the side by side unchanged.
//
// Recordings: web/fixtures/ii3/api_ii3.json (the default Stats answers of e2e/fixtures.ts): the dynasty league's "All"
// and the redraft league's QB. Screenshots and measurements: BRIEFB_SHOTS (default e2e/.out).
import { expect, test, type Page } from "@playwright/test";
import { mkdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { serveFixtures, SCRUBS } from "../fixtures";

const DYN = "1321941740235550720";
const SHOTS = process.env.BRIEFB_SHOTS ?? "e2e/.out";
type Row = Record<string, unknown> & { gsis_id: string; player_name: string; position: string; games: number; points: number; points_per_game: number };
const ii3 = JSON.parse(readFileSync(join(import.meta.dirname, "..", "..", "fixtures", "ii3", "api_ii3.json"), "utf8")) as Record<string, { body: { players: Row[] } }>;
const ALL = ii3[`/api/players?league=${DYN}&limit=1000&position=ALL&window=season`].body.players;
const all = (extra = "") => `/players?league=${DYN}&team=12${extra}`;
const qb = (extra = "") => `/players?league=${SCRUBS}&team=2&position=QB${extra}`;
const table = (page: Page) => page.getByTestId("players-table");
const heads = (page: Page) => table(page).locator("thead th[scope=col] [data-testid^='sort-']");
/** On a phone the compact table's "All N columns" sits in the view's explanation (behind the info control). */
async function allColumns(page: Page) {
  const t = page.getByTestId("stats-compact-toggle");
  if (!(await t.isVisible())) await page.getByTestId("stats-view-info").click();
  await t.click();
}
const headIds = async (page: Page) => (await heads(page).evaluateAll((els) => els.map((e) => e.getAttribute("data-testid")!.replace(/^sort-/, ""))));

async function fits(page: Page) {
  const m = await page.evaluate(() => {
    const sc = document.querySelector<HTMLElement>('[data-testid="stats-scroll"]')!;
    const t = document.querySelector<HTMLElement>('[data-testid="players-table"]')!;
    return { doc: document.documentElement.scrollWidth, vw: innerWidth, table: Math.round(t.getBoundingClientRect().width), box: sc.clientWidth };
  });
  expect(m.doc, "page wider than the screen").toBeLessThanOrEqual(m.vw);
  return m;
}

test("All: points per game and the total (the answer's own), no targets or carries; the info control names the view and opens its explanation; the CSV carries the total", async ({ page, context, isMobile }) => {
  await serveFixtures(context);
  await page.goto(all());
  await expect(table(page).getByTestId("players-table-row").first()).toBeVisible();
  // the info control: a button with a name, beside View; the explanation closed until it is opened
  const info = page.getByTestId("stats-view-info");
  await expect(info).toHaveAccessibleName("About the Key stats view");
  await expect(info).toHaveAttribute("aria-expanded", "false");
  await expect(page.getByTestId("stats-view-question")).toBeHidden();
  const ib = (await info.boundingBox())!;
  expect(ib.width).toBeGreaterThanOrEqual(44);
  expect(ib.height).toBeGreaterThanOrEqual(44);
  const vb = (await page.getByTestId("stats-table-view").boundingBox())!;
  expect(Math.abs(ib.y + ib.height / 2 - (vb.y + vb.height / 2)), "info beside View").toBeLessThan(6);
  await info.click();
  await expect(info).toHaveAttribute("aria-expanded", "true");
  await expect(page.getByTestId("stats-view-question")).toBeVisible();
  await expect(page.getByTestId("stats-view-question")).toContainText("Key stats:");
  await expect(page.getByTestId("stats-view-question")).toContainText("targets and carries are in Opportunity and the Full table");
  // the export: its own action with a name
  await expect(page.getByTestId("stats-csv")).toHaveAccessibleName("Export CSV");
  if (isMobile) await page.getByTestId("stats-compact-toggle").click(); // every column (the explanation is open here)
  expect(await headIds(page)).toEqual(["games", "points", "points_total", "snap_share"]);
  // a quarterback's row: points per game and the total from the answer, no targets cell
  const burrow = ALL.find((p) => p.player_name === "Joe Burrow")!;
  const row = table(page).locator(`tr[data-id="${burrow.gsis_id}"]`);
  await expect(row.locator('[data-col="points"]')).toHaveText(burrow.points_per_game.toFixed(1));
  await expect(row.locator('[data-col="points_total"]')).toHaveText(burrow.points.toFixed(1));
  await expect(row.locator('[data-col="targets"]')).toHaveCount(0);
  // sort by the total: the whole set by the answer's `points`
  await page.getByTestId("sort-points_total").click();
  await expect(page).toHaveURL(/sort=points_total&dir=desc/);
  const top = [...ALL].sort((a, b) => b.points - a.points || a.player_name.localeCompare(b.player_name))[0];
  await expect(table(page).getByTestId("players-table-row").first()).toHaveAttribute("data-id", top.gsis_id);
  // totals: the pair swaps (Pts is the catalogue's column, the other one per game)
  await page.goto(all("&mode=total"));
  await expect(table(page).getByTestId("players-table-row").first()).toBeVisible();
  if (isMobile) await allColumns(page);
  expect(await headIds(page)).toEqual(["games", "points", "points_avg", "snap_share"]);
  await page.goto(all());
  // the CSV, built here (the API's CSV does not know the screen's points pair): a total column
  const [dl] = await Promise.all([page.waitForEvent("download"), page.getByTestId("stats-csv").click()]);
  const text = readFileSync((await dl.path())!, "utf8");
  expect(text.split("\r\n")[0]).toContain("Fantasy points, total");
  await expect(page.getByTestId("stats-csv")).toHaveAttribute("data-from", "browser");
  // the link itself is that same file (a Cmd/Ctrl-click agrees with a plain click): no server URL with an unknown sort
  await expect(page.getByTestId("stats-csv")).toHaveAttribute("href", /^blob:/);
  const [dl2] = await Promise.all([page.waitForEvent("download"), page.getByTestId("stats-csv").click({ modifiers: ["ControlOrMeta"] })]);
  expect(readFileSync((await dl2.path())!, "utf8")).toBe(text);
});

test("All: a link sorted by targets keeps targets on screen; Opportunity and the Full table keep targets", async ({ page, context, isMobile }) => {
  await serveFixtures(context);
  await page.goto(all("&sort=targets&dir=desc"));
  await expect(table(page).getByTestId("players-table-row").first()).toBeVisible();
  expect(await headIds(page)).toContain("targets"); // compact: the sorted column is its one metric
  await expect(page.getByTestId("sort-targets").locator("xpath=..")).toHaveAttribute("aria-sort", "descending");
  if (isMobile) await allColumns(page);
  await page.getByTestId("stats-table-view").selectOption("opportunity");
  expect(await headIds(page)).toContain("targets");
  await page.getByTestId("stats-table-view").selectOption("full");
  expect(await headIds(page)).toContain("targets");
});

test("QB keeps its position columns; on a phone the compact table fits the screen and the rest is one tap away, the name sticky", async ({ page, context, isMobile }) => {
  await serveFixtures(context);
  await page.goto(qb());
  await expect(table(page).getByTestId("players-table-row").first()).toBeVisible();
  const full = ["games", "points", "attempts", "passing_yards", "passing_tds", "passing_interceptions", "carries", "rushing_yards"]; // the mirror's QB Key stats (ii3 has no `views`)
  if (!isMobile) {
    expect(await headIds(page)).toEqual(full);
    await expect(page.getByTestId("stats-compact")).toHaveCount(0);
    return;
  }
  expect(await headIds(page)).toEqual(["games", "points", "passing_yards"]);
  await expect(page.getByTestId("stats-compact")).toBeHidden(); // in the explanation, closed: no extra line above the table
  await page.getByTestId("stats-view-info").click();
  await expect(page.getByTestId("stats-compact-count")).toHaveText(`On a phone: 3 of ${full.length} columns (G, Pts/G, Pass yds/G).`);
  mkdirSync(SHOTS, { recursive: true });
  await page.screenshot({ path: join(SHOTS, "briefb-qb-info-open-390.png") });
  const m = await fits(page);
  expect(m.table, `compact table ${m.table} px in a ${m.box} px box`).toBeLessThanOrEqual(m.box);
  // the toggle: 44 px, pressed state said
  const t = page.getByTestId("stats-compact-toggle");
  expect((await t.boundingBox())!.height).toBeGreaterThanOrEqual(44);
  await expect(t).toHaveAttribute("aria-pressed", "false");
  await t.click();
  await expect(t).toHaveAttribute("aria-pressed", "true");
  await expect(t).toHaveAccessibleName(`All ${full.length} columns`);
  expect(await headIds(page)).toEqual(full);
  await fits(page); // still no sideways page scroll: the table scrolls in its own box
  const stick = await table(page).locator("tbody tr").first().locator("th.ll-stick").evaluate((n) => getComputedStyle(n).position);
  expect(stick).toBe("sticky");
  // sort by attempts in the full set, then back to compact: the sorted column is the one metric
  await page.getByTestId("sort-attempts").click();
  await expect(page).toHaveURL(/sort=attempts&dir=desc/);
  await t.click();
  expect(await headIds(page)).toEqual(["games", "points", "attempts"]);
});

test("the side by side keeps every column of the view (not the phone's compact three)", async ({ page, context }) => {
  await serveFixtures(context);
  await page.goto(qb());
  const rows = table(page).getByTestId("players-table-row");
  await expect(rows.first()).toBeVisible();
  await rows.nth(0).getByTestId("stats-select").check();
  await rows.nth(1).getByTestId("stats-select").check();
  await expect(page).toHaveURL(/sel=[^&]+%2C|sel=[^&]+,/);
  const cmp = page.getByTestId("stats-compare");
  await expect(cmp).toContainText("Passing yards per game");
  await expect(cmp).toContainText("Rushing yards per game");
  await expect(page.getByTestId("stats-open-compare")).toBeVisible();
});

for (const w of [320, 390, 430]) {
  test(`measure at ${w}: the toolbar is one row, the table fits, no sideways page scroll`, async ({ page, context, isMobile }) => {
    test.skip(!isMobile, "phone widths");
    mkdirSync(SHOTS, { recursive: true });
    await page.setViewportSize({ width: w, height: 844 });
    await serveFixtures(context);
    for (const [name, u] of [["all", all()], ["qb", qb()]] as const) {
      await page.goto(u);
      await expect(table(page).getByTestId("players-table-row").first()).toBeVisible();
      const m = await fits(page);
      const tb = (await page.getByTestId("stats-toolbar").boundingBox())!;
      const top = (await table(page).boundingBox())!.y + (await page.evaluate(() => scrollY));
      console.log(`BRIEFB ${name} @${w}: table ${m.table}px in box ${m.box}px, doc ${m.doc}/${m.vw}, toolbar h ${Math.round(tb.height)}, table top ${Math.round(top)}, heads ${(await headIds(page)).join(",")}`);
      await page.screenshot({ path: join(SHOTS, `briefb-${name}-${w}.png`) });
      expect(tb.height, "toolbar on one row").toBeLessThanOrEqual(44);
      expect(m.table, "the compact table fits its box").toBeLessThanOrEqual(m.box);
    }
  });
}
