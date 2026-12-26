// The league-connected screens on fixtures: a failed read offers Try again, a started game is locked (not "out"), a free
// agent whose game has started is marked, a traded player's points name every team, a playoff game says what it is, a
// table wider than its card says so, and a league whose final is played says that instead of empty tiles.
import { expect, test, type BrowserContext } from "@playwright/test";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { serveDecisions } from "../decisions-fixtures";
import { SCRUBS, serveFixtures } from "../fixtures";

const read = (name: string) => JSON.parse(readFileSync(join(import.meta.dirname, "..", "..", "fixtures", name), "utf8"));
const answer = (context: BrowserContext, path: RegExp, body: unknown, status = 200) =>
  context.route(path, (route) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) }));
const at = (path: string) => `${path}?league=${SCRUBS}&team=2`;

test.beforeEach(async ({ context }) => {
  await serveFixtures(context);
  await serveDecisions(context);
});

for (const [name, path, api, ready] of [
  ["Rest of season", "/ros", /\/api\/ros\?/, "ros-answer"],
  ["Team", "/team", /\/api\/team\?/, "team-head"],
  ["Waivers", "/waivers", /\/api\/waivers\?/, "waiver-answer"],
] as const) {
  test(`${name}: a read that fails says so and Try again asks anew`, async ({ context, page }) => {
    let down = true;
    await context.route(api, (route) => (down ? route.abort() : route.fallback()));
    await page.goto(at(path));
    const card = page.getByTestId("error").getByTestId("error-card");
    await expect(card).toContainText("Check your connection");
    await expect(page.getByText("Failed to fetch")).toHaveCount(0);
    down = false;
    await card.getByRole("button", { name: "Try again" }).click();
    await expect(page.getByTestId(ready)).toBeVisible();
    await expect(page.getByTestId("error")).toHaveCount(0);
  });
}

test("Team: a bench player whose game has started is locked; a player ruled out is out", async ({ context, page }) => {
  const team = read(`team_${SCRUBS}_2.json`);
  delete team.submitted;
  const bench = team.roster.filter((r: { role: string }) => r.role === "bench");
  Object.assign(bench[0], { role: "unplayable", reason: "game started (bench)", report_status: null, availability: null });
  Object.assign(bench[1], { role: "unplayable", reason: "game started (bench)", report_status: "Out", availability: null });
  await answer(context, /\/api\/team\?/, team);
  await page.goto(at("/team"));
  await expect(page.getByTestId("team-head")).toBeVisible();
  const row = (n: string) => page.getByTestId("roster-unplayable").filter({ hasText: n }).first();
  await expect(row(bench[0].player_name)).toContainText(/—\s*locked$/);
  await expect(row(bench[1].player_name)).toContainText(/—\s*out$/);
});

test("Waivers: a free agent whose game has started is marked", async ({ context, page }) => {
  const w = read(`waivers_${SCRUBS}_2_ALL.json`);
  w.free_agents[0].game_started = true;
  await answer(context, /\/api\/waivers\?/, w);
  await page.goto(`${at("/waivers")}&view=all`);
  const rows = page.getByTestId("fa-row");
  await expect(rows.first()).toContainText("His game has started: no help this week");
  await expect(rows.nth(1)).not.toContainText("His game has started");
});

test("Recap: a traded player's points name both teams", async ({ context, page }) => {
  const r = read("recap_9000000000000000001.json");
  r.mvp.top[0].split = [
    { roster_id: 1, team_name: "Blue Tent", points: 193 },
    { roster_id: 2, team_name: "Good Buddy", points: 64.2 },
  ];
  await answer(context, /\/api\/recap\?/, r);
  await page.goto("/recap?league=9000000000000000001&team=3");
  await expect(page.getByTestId("mvp-split")).toHaveText("Blue Tent 193.0 · Good Buddy 64.2");
});

test("Rest of season: your player with no projection is named", async ({ context, page }) => {
  const r = read(`ros-lineup_${SCRUBS}_2_ALL_mine.json`);
  await answer(context, /\/api\/ros\?/, { ...r, no_projection: [{ sleeper_id: "13545", player_name: "Rookie Kicker", position: "K" }] });
  await page.goto(at("/ros"));
  await expect(page.getByTestId("ros-no-projection")).toHaveText("Also on your roster, with no rest-of-season projection yet: Rookie Kicker (K).");
});

test("League: the power rankings say there is more to the side only while there is", async ({ context, page, isMobile }) => {
  await answer(context, /\/api\/league\/outlook\?/, read("in6/outlook_scrubs_2.json"));
  await page.goto(`${at("/league")}&view=power`);
  const scroll = page.getByTestId("power-scroll");
  await scroll.scrollIntoViewIfNeeded();
  if (!isMobile) return expect(page.getByTestId("power-more")).toHaveCount(0);
  await expect(page.getByTestId("power-more")).toBeVisible();
  await scroll.evaluate((n) => n.scrollTo({ left: n.scrollWidth }));
  await expect(page.getByTestId("power-more")).toHaveCount(0);
});

test("a league whose final is played: the sentence, no tiles and no claims", async ({ context, page }) => {
  const over = "This league's season is over: its final was week 16.";
  const base = { league_id: SCRUBS, source: "database", roster_id: 2, team_name: "GoodGameBuddy", week: null };
  await answer(context, /\/api\/team\?/, { ...base, notice: `${over} No lineups ahead.` });
  await answer(context, /\/api\/waivers\?/, { ...base, position: "ALL", weakest: null, moves: [], total_moves: 0, cards: [], free_agents: [], notice: `${over} No waiver claims left.` });
  await answer(context, /\/api\/(ros\?|trades\/)/, { error: over, detail: over }, 409);
  await page.goto(at("/team"));
  await expect(page.getByTestId("team-notice")).toHaveText(`${over} No lineups ahead.`);
  await page.goto(at("/waivers"));
  await expect(page.getByTestId("waivers-over")).toHaveText(`${over} No waiver claims left.`);
  await page.goto(at("/ros"));
  await expect(page.getByTestId("error-words")).toContainText(over);
  await page.goto(at("/trades"));
  await expect(page.locator("main")).toContainText(over);
});
