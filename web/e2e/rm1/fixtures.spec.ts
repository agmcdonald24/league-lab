// rm1.0 (Build B, Run matchup): Research → Matchups → RB on fixtures, and the player card's one expandable row.
// The board's RB answers and /api/matchups/run come from web/fixtures/rm1/api_rm1.json — a synthetic week of 32 made-up
// teams recorded from the API code (api/tests/test_rm1.py, RM1_RECORD=1); everything else from serveFixtures. Phone at
// 375 and desktop at 1300; screenshots into e2e/.out (SHOTS_RM1 for another folder; never docs/handbacks).
import { expect, test, type BrowserContext, type Page } from "@playwright/test";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { SCRUBS, serveFixtures } from "../fixtures";

const REC = JSON.parse(readFileSync(join(import.meta.dirname, "..", "..", "fixtures", "rm1", "api_rm1.json"), "utf8")) as Record<string, unknown>;
const SHOTS = process.env.SHOTS_RM1 ?? join(import.meta.dirname, "..", ".out");
const KYREN = "00-0037840"; // a Scrubs back with a card fixture; his /api/matchups/run answer is the synthetic lead back's
type Board = { rows: { gsis_id: string; rostered_by_roster_id?: number | null; player_role?: { projected_carries: number | null } | null }[]; total: number };

async function api(context: BrowserContext): Promise<string[]> {
  const calls: string[] = [];
  await context.route(/^https?:\/\/(?!localhost)/, (route) => route.abort());
  await serveFixtures(context);
  await context.route(/\/api\/matchups\/(board|run)/, async (route) => {
    const u = new URL(route.request().url());
    calls.push(u.pathname + u.search);
    const q = u.searchParams;
    let body: unknown;
    if (u.pathname === "/api/matchups/board" && q.get("position") === "RB") {
      const b = structuredClone(REC[q.get("window") === "season" ? "board_season" : "board_last6"]) as Board & Record<string, unknown>;
      if (q.get("roster") === "mine") b.rows = b.rows.filter((r) => r.rostered_by_roster_id === Number(q.get("team")));
      if (q.get("sort") === "workload") b.rows.sort((x, y) => (y.player_role?.projected_carries ?? 0) - (x.player_role?.projected_carries ?? 0));
      b.total = b.rows.length;
      b.sort = q.get("sort") ?? "projection";
      body = b;
    } else if (u.pathname === "/api/matchups/run") {
      const g = q.get("gsis_id") === KYREN ? "00-0099001" : q.get("gsis_id");
      body = REC[`run:${g}:${q.get("window") ?? "last6"}`] ?? null;
    } else if (u.pathname === "/api/matchups/run-watch") {
      body = REC.watch;
    } else return route.fallback();
    if (body === null) return route.fulfill({ status: 404, contentType: "application/json", body: '{"error":"not recorded"}' });
    return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(body) });
  });
  return calls;
}

async function noSideways(page: Page) {
  const { sw, iw } = await page.evaluate(() => ({ sw: document.documentElement.scrollWidth, iw: window.innerWidth }));
  expect(sw, "no sideways page scroll").toBeLessThanOrEqual(iw + 1);
}

test.beforeEach(async ({ page, isMobile }) => {
  if (isMobile) await page.setViewportSize({ width: 375, height: 812 });
});

test("RB board: the Run matchup beside Fantasy points allowed, a row opens the two-sided comparison", async ({ context, page }, info) => {
  const calls = await api(context);
  await page.goto(`/matchups?league=${SCRUBS}&team=2&view=everyone&bpos=RB`);
  await expect(page.getByTestId("board-row").first()).toBeVisible({ timeout: 30_000 });
  await expect(page.getByTestId("board-run-controls")).toBeVisible();
  // three labels, never merged: the run call has its own chip and words
  const chips = page.getByTestId("board-run-chip");
  await expect(chips).toHaveCount(4);
  await expect(chips.nth(0)).toHaveText(/Room to run/);
  await expect(chips.nth(2)).toHaveText(/Tough on the ground/);
  await expect(chips.nth(3)).toHaveText(/Mixed/);
  await expect(page.getByTestId("board")).not.toContainText(/OL \/ DL|line grade/i);
  await noSideways(page);
  await page.screenshot({ path: join(SHOTS, `rm1-board-${info.project.name}.png`) });

  // the lead back's row: the paired metrics with their samples, the league marker, his role apart
  await page.getByTestId("board-row-open").first().click();
  const d = page.getByTestId("board-run-detail");
  await expect(d).toBeVisible();
  await expect(d).toHaveAttribute("data-call", "room_to_run");
  await expect(page.getByTestId("board-run-detail-research-only")).toHaveText(/Research only/i);
  await expect(page.getByTestId("board-run-detail-metric")).toHaveCount(6);
  await expect(page.getByTestId("board-run-detail-off-ybc")).toHaveText("2.84");
  await expect(page.getByTestId("board-run-detail-league-marker").first()).toBeAttached();
  await expect(page.getByTestId("board-run-detail-role")).toContainText("61% of his team's RB carries (92 of 150)");
  await expect(page.getByTestId("board-run-detail-honest")).toContainText("They do not grade a lineman");
  await expect(page.getByTestId("board-run-detail-samples")).toContainText("150 eligible RB carries");
  const lead = await page.getByTestId("board-run-detail-words").textContent();
  await noSideways(page);
  await d.scrollIntoViewIfNeeded();
  await page.screenshot({ path: join(SHOTS, `rm1-detail-${info.project.name}.png`) });

  // his teammate (the receiving back): the same team conditions, a different role
  await page.getByTestId("board-row-open").nth(1).click();
  await expect(page.getByTestId("board-run-detail-words")).toHaveText(lead!);
  await expect(page.getByTestId("board-run-detail-role")).toContainText("27 targets");

  // a Mixed game shows the facts that disagree; the tough one explains receiving points allowed
  await page.getByTestId("board-row-open").nth(3).click();
  await expect(page.getByTestId("board-run-detail-conflicts")).toBeVisible();
  await expect(page.getByTestId("board-run-detail-role")).toHaveAttribute("data-thin", "true");
  await page.getByTestId("board-row-open").nth(2).click();
  await expect(page.getByTestId("board-run-detail-receiving")).toContainText("gives up fantasy points to running backs, yet stops");

  // the season toggle, the sorts, my roster: each is the server's (a request with the parameter)
  await page.getByTestId("board-rwin-season").click();
  await expect(page).toHaveURL(/rwin=season/);
  await expect.poll(() => calls.some((c) => /position=RB/.test(c) && /window=season/.test(c))).toBe(true);
  await page.getByTestId("board-sort").selectOption("workload");
  await expect.poll(() => calls.some((c) => /sort=workload/.test(c))).toBe(true);
  await expect(page.getByTestId("board-name").first()).toHaveText("Lead Back");
  await page.getByTestId("board-sort").selectOption("run");
  await expect.poll(() => calls.some((c) => /sort=run/.test(c))).toBe(true);
  await page.getByTestId("board-roster-mine").click();
  await expect.poll(() => calls.some((c) => /roster=mine/.test(c) && /team=2/.test(c))).toBe(true);
  await expect(page.getByTestId("board-row")).toHaveCount(3);
  await noSideways(page);
});

test("the WR board is unchanged: no run controls, no RB sorts", async ({ context, page }) => {
  await api(context);
  await page.goto(`/matchups?league=${SCRUBS}&team=2&view=everyone`);
  await expect(page.getByTestId("board")).toBeVisible({ timeout: 30_000 });
  await expect(page.getByTestId("board-run-controls")).toHaveCount(0);
  await expect(page.getByTestId("board-sort").locator("option[value=run]")).toHaveCount(0);
});

test("player page: one expandable Run matchup row for a back", async ({ context, page }, info) => {
  const calls = await api(context);
  await page.goto(`/player/${KYREN}?league=${SCRUBS}&team=2`);
  const row = page.getByTestId("player-run");
  await expect(row).toBeVisible({ timeout: 30_000 });
  await expect(page.getByTestId("player-run-chip")).toHaveText(/Room to run/);
  await expect(page.getByTestId("player-run-body")).toHaveCount(0); // closed until tapped
  await page.getByTestId("player-run-toggle").click();
  await expect(page.getByTestId("player-run-detail")).toBeVisible();
  await expect(page.getByTestId("player-run-detail-metric")).toHaveCount(6);
  await expect(page.getByTestId("player-run-detail-role")).toContainText("61% of his team's RB carries");
  await expect(page.getByTestId("player-run-log")).toHaveAttribute("href", new RegExp(`/player/${KYREN}\\?tab=gamelog`));
  await page.getByTestId("player-run-detail-window-season").click();
  await expect.poll(() => calls.some((c) => c.startsWith("/api/matchups/run?") && /window=season/.test(c))).toBe(true);
  await expect(page.getByTestId("player-run-detail-role")).toContainText("(138 of 225)");
  await noSideways(page);
  await row.scrollIntoViewIfNeeded();
  await page.screenshot({ path: join(SHOTS, `rm1-card-${info.project.name}.png`) });
});

test("player drawer: the same row in the Overview", async ({ context, page }) => {
  await api(context);
  await page.goto(`/players?league=${SCRUBS}&team=2&pane=${KYREN}`);
  await expect(page.getByTestId("drawer-overview")).toBeVisible({ timeout: 30_000 });
  await expect(page.getByTestId("pane-run-chip")).toHaveText(/Room to run/);
  await page.getByTestId("pane-run-toggle").click();
  await expect(page.getByTestId("pane-run-detail-words")).toContainText("yards before contact");
});
