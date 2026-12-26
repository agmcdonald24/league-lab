// Prospects, the Film Room and the rookie board: what a visitor reads when a number is unknown, a link is old, or the
// data is of another season. On the recorded answers (web/fixtures), with the rows the seed writes since a season line
// has one source (`stats_source`) put in place of the recorded ones.
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { expect, test, type Page } from "@playwright/test";
import { serveFixtures } from "../fixtures";

const asked = (calls: string[], p: string) => calls.filter((c) => c.startsWith(p));

const SMITH = "5079720";
const board = () => JSON.parse(readFileSync(join(import.meta.dirname, "..", "..", "fixtures", "prospects_ranked.json"), "utf8"));
const NONE = { games: null, pass_cmp: null, pass_att: null, pass_yds: null, pass_td: null, pass_int: null, rush_att: null, rush_yds: null, rush_td: null, rec: null, rec_yds: null, rec_td: null, points: null, ppg: null };

/** The board with some rows changed, answering `player=` like the API. */
async function withRows(page: Page, change: (r: Record<string, unknown>) => Record<string, unknown> | null) {
  const d = board();
  d.rows = d.rows.map((r: Record<string, unknown>) => ({ ...r, ...(change(r) ?? {}) }));
  await page.route(/\/api\/prospects(\?|$)/, (route) => {
    const id = new URL(route.request().url()).searchParams.get("player");
    return route.fulfill({ json: id ? { ...d, rows: d.rows.filter((r: { id: string }) => r.id === id) } : d });
  });
}

test("a profile reads the board's box-score line, asks for one row and one game log, and Back returns to it", async ({ page, context }) => {
  const api = await serveFixtures(context);
  await withRows(page, (r) =>
    r.athlete_id === SMITH ? { ...NONE, stats_source: "box", team_games: 13, box_games: 12, games: 12, rec: 94, rec_yds: 1572, rec_td: 20, rush_att: 1, rush_yds: 4, rush_td: 0, points: 324.9, ppg: 27.08 } : null,
  );
  const reads: string[] = [];
  page.on("request", (q) => q.url().includes("/api/prospects") && reads.push(q.url()));
  await page.goto(`/prospects/2027/${SMITH}-jeremiah-smith?prod=totals`);
  await expect(page.getByTestId("pr-season-line")).toHaveText("94 catches, 1,572 yds, 20 TD in 12 games · from box scores, 12 of the team's 13 games");
  const receiving = page.getByTestId("pr-sheet-stats").locator("div", { hasText: "Receiving" }).first();
  await expect(receiving).toContainText("TD");
  await expect(receiving).toContainText("20");
  expect(reads.filter((u) => /\/api\/prospects\?/.test(u)).every((u) => u.includes(`player=${SMITH}`))).toBe(true);
  expect(asked(api.calls, `/api/prospects/2027/${SMITH}/log`).length).toBe(1);
  await page.getByTestId("pr-profile-back").click();
  await expect(page.getByTestId("prospects-title")).toBeVisible();
  await expect(page.getByTestId("pr-row").nth(5)).toBeVisible(); // the whole class now
  await page.goBack();
  await expect(page.getByTestId("pr-profile-name")).toHaveText("Jeremiah Smith");
});

test("an unknown number is a dash or left out, never 0; one catch is a catch", async ({ page, context }) => {
  await serveFixtures(context);
  await withRows(page, (r) =>
    r.athlete_id === SMITH
      ? { ...NONE, stats_source: null, seed_rank: null, line: "No stat line in the season's files" }
      : r.name === "Cam Coleman"
        ? { ...NONE, stats_source: "play", team_games: 12, box_games: 1, games: 12, rec: 1, rec_yds: 9, line: "1 catch, 9 yds in 12 games (from play-by-play; touchdowns not known)" }
        : null,
  );
  await page.goto("/prospects?mode=explore&position=WR&q=jeremiah%20smith");
  const row = page.getByTestId("pr-row").filter({ hasText: "Jeremiah Smith" });
  await expect(row).toContainText("—");
  await expect(row.locator("td", { hasText: /^0$/ })).toHaveCount(0);
  await page.goto(`/prospects/2027/${SMITH}-jeremiah-smith?prod=totals`);
  await expect(page.getByTestId("pr-production")).toContainText("no complete stat line");
  await expect(page.getByTestId("pr-season-line")).toHaveCount(0);
  await page.goto("/prospects?mode=explore&position=WR&q=cam%20coleman");
  await page.getByTestId("pr-link").first().click();
  await expect(page.getByTestId("pr-season-line")).toHaveText("1 catch, 9 yds in 12 games (from play-by-play; touchdowns not known)");
  await expect(page.locator("main")).not.toContainText("1 catches");
});

test("a class we have no board for says so and offers the ones we have", async ({ page, context }) => {
  await serveFixtures(context);
  await page.goto("/prospects?class=2025");
  await expect(page.getByTestId("prospects-answer")).toHaveText("We have no board for the 2025 class.");
  await expect(page.getByTestId("prospects-title")).toHaveText("Rookie Big Board");
  await page.getByTestId("prospects-class-link").click();
  await expect(page.getByTestId("prospects-title")).toHaveText("2027 Rookie Big Board");
});

test("a picture that fails after its row left the page throws nothing", async ({ page, context }) => {
  await serveFixtures(context);
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  let release = () => {};
  const gate = new Promise<void>((r) => (release = r));
  await page.route(/espncdn\.com/, async (route) => {
    await gate;
    await route.abort().catch(() => {});
  });
  await page.goto("/prospects");
  await page.getByTestId("pr-link").first().click();
  await expect(page.getByTestId("pr-profile-name")).toBeVisible();
  release();
  await page.waitForTimeout(500);
  expect(errors).toEqual([]);
});

test("Film Room: an unknown prospect, a week no season has, and what the college list asks for", async ({ page, context }) => {
  const api = await serveFixtures(context);
  await page.goto("/film?level=college&player=2027:1");
  await expect(page.getByTestId("film-college-none")).toContainText("No such prospect");
  await expect(page.getByTestId("film-prospect")).toBeHidden();
  await page.getByTestId("film-college-none").getByRole("button").click();
  await expect(page.getByTestId("film-college-row").first()).toBeVisible();
  const groups = asked(api.calls, "/api/film/groups");
  expect(groups.filter((c) => c.includes("player="))).toEqual([]);
  await page.goto("/film?season=2026&week=99");
  await expect(page.getByTestId("film-results")).toBeVisible();
  await expect(page.getByTestId("film-error")).toHaveCount(0);
  expect(asked(api.calls, "/api/film/groups").some((c) => c.includes("week=99"))).toBe(false);
});
