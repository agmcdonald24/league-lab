// The research screens' windows: a number, its expected value and their difference are over the same games and add up as
// printed (Trends, the game log); a deep link past the data offers the way back (Stats' weeks, Rankings' pages); every
// ticked player travels to Compare. Made-up answers on top of the recorded ones; no API.
import { expect, test, type BrowserContext } from "@playwright/test";
import { DYNASTY, serveFixtures } from "../fixtures";

const ID = "00-0000001";
const TREND = {
  gsis_id: ID, player_name: "Bo Alvarez", position: "RB", team: "MIN", games: 11, latest_week: 12, league_games: 11, games_with_expected: 10,
  ppg: 25.1, actual_per_game: 23.24, xppg: 17.15, gap: 6.09, gap_direction: "over", targets_pg: 3, carries_pg: 15, metrics: [], why: null,
}; // prettier-ignore
const trends = (league: string, week = 12) => ({
  league_id: league, league_name: "L", season: 2026, league_season: 2026, week, players: [TREND], total: 1, role_alerts: [],
}); // prettier-ignore
const game = (week: number, points: number, expected_points: number | null) => ({
  season: 2026, season_type: "REG", week, played: true, opponent: "GB", is_home: true, points, expected_points,
}); // prettier-ignore

async function serve(context: BrowserContext, answers: Record<string, (q: URLSearchParams) => { status?: number; body: unknown }>) {
  await serveFixtures(context);
  for (const [path, answer] of Object.entries(answers))
    await context.route(
      (u) => u.pathname === path,
      (route) => {
        const a = answer(new URL(route.request().url()).searchParams);
        return route.fulfill({ status: a.status ?? 200, contentType: "application/json", body: JSON.stringify(a.body) });
      },
    );
}

test("Trends: expected + difference = actual as printed, over the games it names", async ({ page, context }) => {
  await serve(context, { "/api/trends": (q) => ({ body: trends(q.get("league")!) }) });
  await page.goto(`/trends?league=${DYNASTY}&team=12`);
  const row = page.getByTestId("trends-list").locator("li").first();
  await expect(row.getByTestId("stat-expected")).toHaveText("17.1");
  await expect(row.getByTestId("stat-actual")).toHaveText("23.2"); // not the season's 25.1
  await expect(row.getByTestId("gap")).toContainText("+6.1");
  await expect(row.getByTestId("trend-why")).toContainText("scoring 23.2");
  await expect(row.getByTestId("trend-why")).toContainText("Over his 10 games with an expected value, of 11 played.");
  await expect(page.getByTestId("trends-in-play")).toContainText("Week 12 is this week");
});

test("Trends under a reference scoring: names it, and has nobody to call yours", async ({ page, context }) => {
  await serve(context, { "/api/trends": (q) => ({ body: trends(q.get("league")!, 13) }) });
  await page.goto("/trends?league=ref:half");
  await expect(page.getByTestId("trends-window")).toContainText("Half PPR scoring.");
  await expect(page.getByTestId("trends-list").locator("li")).toHaveCount(1);
  await expect(page.getByTestId("who-mine")).toHaveCount(0);
  await expect(page.getByTestId("trends-in-play")).toHaveCount(0); // week 12 is over
});

test("the game log's sentence: the expected value and the gap over the games that have one", async ({ page, context, isMobile }) => {
  const games = [game(1, 20, 18), game(2, 10, 16), game(3, 30, null)];
  await serve(context, {
    "/api/trends": (q) => ({ body: trends(q.get("league")!) }),
    [`/api/player/${ID}/games`]: () => ({ body: { games } }),
  });
  test.skip(isMobile, "the log is beside the list on a desktop");
  await page.goto(`/trends?league=${DYNASTY}&team=12`);
  await expect(page.getByTestId("game-log-answer")).toContainText(
    /20\.0 points per game over 3 games\. In the 2 games with an expected value he scored 15\.0\s+on work worth 17\.0/,
  );
  await expect(page.getByTestId("game-log-answer")).toContainText("2.0 below what his opportunities suggest over 2 games");
});

const col = (id: string, label: string) =>
  ({ id, label, short: label, kind: "count", format: "num1", per_game: id !== "games", definition: `${label}.`, source: "test", status: "present", available: true, reason: null, positions: ["RB", "WR", "TE", "QB"] }); // prettier-ignore
const stat = (n: number) => ({ gsis_id: `00-000000${n}`, player_name: `Player ${n}`, position: "WR", team: "MIN", games: 3, points: 30 - n, points_per_game: 10 - n, targets: n, targets_per_game: n });
const stats = (q: URLSearchParams) =>
  q.get("weeks") === "16-17"
    ? { status: 400, body: { detail: "No games in weeks 16–17 yet." } }
    : {
        body: {
          league_id: q.get("league"), season: 2026, league_season: 2026, week: 3, positions: ["WR"], total: 3, players: [1, 2, 3].map(stat), presets: [], howto: "",
          catalogue: [col("games", "Games"), col("points", "Fantasy points"), col("targets", "Targets")],
          window: { key: "season", basis: "weeks", weeks: [1, 3], through_week: 3, label: "Season" },
        },
      }; // prettier-ignore

test("Stats: a saved link to weeks nobody has played offers the whole season", async ({ page, context }) => {
  await serve(context, { "/api/players": stats });
  await page.goto(`/players?league=${DYNASTY}&team=12&position=WR&window=weeks&weeks=16-17`);
  await page.getByTestId("stats-reset-weeks").click();
  await expect(page).not.toHaveURL(/weeks=/);
  await expect(page.getByTestId("players-table-row")).toHaveCount(3);
  await expect(page.getByTestId("stats-in-play")).toContainText("Week 3 is this week");
});

test("Stats: every ticked player goes to Compare's research view; an unknown sort falls back with its headline", async ({ page, context }) => {
  await serve(context, { "/api/players": stats });
  await page.goto(`/players?league=${DYNASTY}&team=12&position=WR&sort=bogus&sel=00-0000001,00-0000002,00-0000003`);
  await expect(page.getByTestId("players-table-row").first()).toContainText("Player 1");
  await expect(page.getByTestId("answer")).toContainText(/Highest fantasy points/i);
  const q = new URL((await page.getByTestId("stats-open-compare").getAttribute("href"))!, "http://x").searchParams;
  expect([q.get("mode"), q.get("position"), q.get("a"), q.get("b"), q.get("c")]).toEqual(["research", "WR", "00-0000001", "00-0000002", "00-0000003"]);
});

test("Rankings: past the end of the list says so and goes to the last page", async ({ page, context }) => {
  const seen: string[] = [];
  await serve(context, {
    "/api/rankings": (q) => {
      seen.push(q.get("offset") ?? "0");
      return { body: { league_id: "ref:half", view: "week", position: "WR", positions: ["WR"], season: 2026, week: 12, scoring: "Half PPR", offset: Number(q.get("offset") ?? 0), limit: 50, rows: [], total: 120, tiers: 9 } };
    },
  });
  await page.goto("/rankings?league=ref:half&position=WR&off=900");
  await expect(page.getByTestId("rankings-empty")).toContainText("past the end of the list: 120");
  await page.getByTestId("rankings-last-page").click();
  await expect(page).toHaveURL(/off=100/);
  await expect.poll(() => seen.at(-1)).toBe("100");
  await expect(page.getByTestId("rankings-summary")).toContainText("9 tiers");
  await page.goto("/rankings?league=ref:half&position=WR&q=smith");
  await expect(page.getByTestId("rankings-summary")).toContainText("named like");
  await expect(page.getByTestId("rankings-summary")).not.toContainText("tier"); // the whole position's count
});
