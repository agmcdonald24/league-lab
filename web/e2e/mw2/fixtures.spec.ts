// MW-2 (ISAF mobile navigation, PR 2 · "Give Week the right context"): My Week's context line above the matchup, the
// next lineup change first with its lock time (the live matchup first while a game is on), the projection's
// explanation behind How it works, the season wrap-up for a bracket-eliminated redraft team, the dynasty long-term row
// — on the regular season, the playoff and consolation brackets, a bye, missing bracket data, unknown settings, an
// open and a closed lineup deadline, and the offseason.
//
// The answers: IX-4's recorded My Week (web/fixtures/ix4/my-week_scrubs_2_before.json / _live.json) with a `context`
// from web/fixtures/mw2/contexts.json (written by api/tests/test_mw2.py::test_record_e2e_contexts from the API's own
// week_context.context on synthetic brackets). The rest (dynasty values, prospects, leagues) is the fixture API's.
import { expect, test, type Page, type Route } from "@playwright/test";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { serveDecisions } from "../decisions-fixtures";
import { DYNASTY, SCRUBS, serveFixtures } from "../fixtures";

const FIX = join(import.meta.dirname, "..", "..", "fixtures");
// eslint-disable-next-line @typescript-eslint/no-explicit-any
const read = (name: string): any => JSON.parse(readFileSync(join(FIX, name), "utf8"));
const CONTEXTS = read("mw2/contexts.json");
const SHOTS = process.env.SHOTS_DIR ?? join(import.meta.dirname, "..", ".out");
const shot = (page: Page, name: string, project: string) =>
  page.screenshot({ path: join(SHOTS, `mw2-${name}-${project}.png`), fullPage: false });

type Week = Record<string, unknown> & { matchup?: { state: string } | null; actions?: { kind: string }[] };

/** A My Week answer: IX-4's recording (before / live), the case's context, and any override. */
function week(kind: "before" | "live", ctx: string, extra: Partial<Week> = {}): Week {
  const d = read(`ix4/my-week_scrubs_2_${kind}.json`) as Week;
  const c = CONTEXTS[ctx];
  return { ...d, context: c, league_type: c.league_type, ...extra };
}

async function serveWeek(page: Page, body: Week, league = SCRUBS, team = 2) {
  await page.route(/\/api\/my-week\?/, (route: Route) =>
    route.fulfill({ status: 200, contentType: "application/json", headers: { "Cache-Control": "no-store" },
      body: JSON.stringify({ ...body, league_id: league, roster_id: team }) }),
  );
  await page.goto(`/?league=${league}&team=${team}`);
  await expect(page.getByTestId("team-name")).toBeVisible();
}

const top = async (page: Page, id: string) => (await page.getByTestId(id).first().boundingBox())!.y;

async function noSidewaysScroll(page: Page) {
  const { sw, iw } = await page.evaluate(() => ({ sw: document.documentElement.scrollWidth, iw: window.innerWidth }));
  expect(sw, "page wider than the screen").toBeLessThanOrEqual(iw);
}

test.beforeEach(async ({ context }) => {
  await serveFixtures(context);
  await serveDecisions(context);
});

test("regular season: rank and field size above the matchup; the next change and its lock lead; How it works is collapsed", async ({ page }, info) => {
  await serveWeek(page, week("before", "regular"));
  const label = page.getByTestId("week-context");
  await expect(label).toHaveText("5th of 10 · 4 playoff spots");
  await expect(label).toHaveAttribute("data-source", "standings");
  await expect(label).toHaveAttribute("data-eliminated", "false");
  // the order: the label, the next move, the matchup
  await expect(page.getByTestId("next-move")).toHaveAttribute("data-kind", "change");
  await expect(page.getByTestId("next-move-text")).toContainText("Your quarterback spot is open");
  await expect(page.getByTestId("next-move-lock")).toHaveText("Locks Sun 1:00 PM ET");
  expect(await top(page, "week-context")).toBeLessThan(await top(page, "next-move"));
  expect(await top(page, "next-move")).toBeLessThan(await top(page, "matchup"));
  // the projection's explanation is behind How it works
  await expect(page.getByTestId("matchup-basis")).toBeHidden();
  await page.getByTestId("matchup-how").locator("summary").click();
  await expect(page.getByTestId("matchup-basis")).toBeVisible();
  await expect(page.getByTestId("matchup-basis")).toHaveText("Each side's best lineup by our projections.");
  await expect(page.getByTestId("matchup-assumptions")).toContainText("independent except teammates and opponents");
  // the weekly lineup rank says what it is; a redraft league has no long-term row and no wrap-up
  await expect(page.getByTestId("league-line-label")).toHaveText("Weekly lineup rank");
  await expect(page.getByTestId("long-term")).toHaveCount(0);
  await expect(page.getByTestId("season-wrap")).toHaveCount(0);
  // the next move's link scrolls to the decisions
  await page.getByTestId("next-move-why").click();
  await expect(page.getByTestId("week-actions")).toBeInViewport();
  await noSidewaysScroll(page);
  await shot(page, "regular", info.project.name);
});

test("an ongoing matchup leads: the live matchup above the next move", async ({ page }, info) => {
  await serveWeek(page, week("live", "semifinal"));
  await expect(page.getByTestId("week-context")).toHaveText("Playoff semifinal");
  await expect(page.getByTestId("week-context")).toHaveAttribute("data-source", "bracket");
  await expect(page.getByTestId("matchup")).toHaveAttribute("data-state", "live");
  expect(await top(page, "week-context")).toBeLessThan(await top(page, "matchup"));
  expect(await top(page, "matchup")).toBeLessThan(await top(page, "next-move"));
  await expect(page.getByTestId("season-wrap")).toHaveCount(0);
  await shot(page, "live", info.project.name);
});

test("a closed lineup deadline: the week's games are over, nothing to change", async ({ page }) => {
  const d = week("live", "regular");
  await serveWeek(page, { ...d, actions: [], more_actions: [], review: [], matchup: { ...(d.matchup as object), state: "final" } as Week["matchup"] });
  await expect(page.getByTestId("next-move")).toHaveAttribute("data-kind", "final");
  await expect(page.getByTestId("next-move-text")).toHaveText("This week's games are over — lineups are locked.");
  await expect(page.getByTestId("next-move-lock")).toHaveCount(0);
});

test("an open deadline with nothing to change: the lineup is set, the next kickoff named", async ({ page }) => {
  const d = week("before", "regular");
  await serveWeek(page, { ...d, actions: [], more_actions: [], review: [], set_line: null,
    next_lock: { kickoff: "2026-10-11T17:00:00+00:00", words: "before Sun 1:00 PM ET", players: [] } });
  await expect(page.getByTestId("next-move")).toHaveAttribute("data-kind", "set");
  await expect(page.getByTestId("next-move-text")).toContainText("Your lineup is set");
  await expect(page.getByTestId("next-move-lock")).toHaveText("Locks Sun 1:00 PM ET");
});

test("the consolation bracket (a confirmed elimination, redraft): the season wrap-up leads; the matchup stays", async ({ page }, info) => {
  await serveWeek(page, week("before", "consolation"));
  await expect(page.getByTestId("week-context")).toHaveText("Consolation");
  await expect(page.getByTestId("week-context")).toHaveAttribute("data-eliminated", "true");
  const wrap = page.getByTestId("season-wrap");
  await expect(wrap).toBeVisible();
  expect(await top(page, "season-wrap")).toBeLessThan(await top(page, "matchup"));
  for (const [id, path] of [["recap", "/recap"], ["calls", "/team"], ["draft", "/draft"]]) {
    const a = page.getByTestId(`season-wrap-${id}`);
    await expect(a).toHaveAttribute("href", `${path}?league=${SCRUBS}&team=2`);
    const box = (await a.boundingBox())!;
    expect(box.height, `${id}: a 44 px target`).toBeGreaterThanOrEqual(44);
  }
  await expect(page.getByTestId("matchup")).toBeVisible();          // the current matchup is still there
  await expect(page.getByTestId("week-actions")).toBeVisible();     // and the lineup decisions
  await noSidewaysScroll(page);
  await shot(page, "consolation", info.project.name);
  await page.getByTestId("season-wrap-recap").click();
  await expect(page).toHaveURL(new RegExp(`/recap\\?league=${SCRUBS}&team=2$`));
});

test("missing bracket data in the playoff weeks: rank and field size, never eliminated, no wrap-up", async ({ page }) => {
  await serveWeek(page, week("before", "missing"));
  const label = page.getByTestId("week-context");
  await expect(label).toHaveText("5th of 10 · 4 playoff spots");
  await expect(label).toHaveAttribute("data-phase", "playoffs");
  await expect(label).toHaveAttribute("data-bracket-missing", "true");
  await expect(label).toHaveAttribute("data-eliminated", "false");
  await expect(page.getByTestId("season-wrap")).toHaveCount(0);
});

test("unknown playoff settings: no label at all (not a guess)", async ({ page }) => {
  await serveWeek(page, week("before", "unknown"));
  await expect(page.getByTestId("matchup")).toBeVisible();
  await expect(page.getByTestId("week-context")).toHaveCount(0);
  await expect(page.getByTestId("season-wrap")).toHaveCount(0);
});

test("dynasty playoffs: the bracket round, the long-term row under the weekly decision, market value apart from the weekly rank", async ({ page }, info) => {
  await serveWeek(page, week("before", "quarterfinal_dynasty"), DYNASTY, 12);
  await expect(page.getByTestId("week-context")).toHaveText("Playoff quarterfinal");
  await expect(page.getByTestId("trade-deadline")).toHaveText("Trade deadline passed (week 14)");
  await expect(page.getByTestId("trade-deadline")).toHaveAttribute("data-state", "closed");
  const row = page.getByTestId("long-term");
  await expect(row).toBeVisible();
  await expect(page.getByTestId("long-term-value")).toContainText("Dynasty market value");
  await expect(page.getByTestId("long-term-value")).toContainText(/^Dynasty market value\s*10th of 12 · [\d,]+/);
  await expect(page.getByTestId("long-term-taxi")).toContainText("3 of 3");
  await expect(page.getByTestId("long-term-class")).toContainText("2027 prospects");
  await expect(page.getByTestId("long-term-class").locator("a")).toHaveAttribute("href", `/prospects?class=2027&league=${DYNASTY}&team=12`);
  await expect(page.getByTestId("league-line-label")).toHaveText("Weekly lineup rank");
  expect(await top(page, "long-term")).toBeGreaterThan(await top(page, "week-actions"));
  await expect(page.getByTestId("season-wrap")).toHaveCount(0);
  await noSidewaysScroll(page);
  await shot(page, "dynasty", info.project.name);
});

test("a playoff bye: the label says so with no matchup this week", async ({ page }) => {
  await serveWeek(page, week("before", "bye_dynasty", { matchup: null, opponent: null, win: null }), DYNASTY, 12);
  await expect(page.getByTestId("week-context")).toHaveText("Playoff bye");
  await expect(page.getByTestId("matchup")).toHaveCount(0);
  await expect(page.getByTestId("long-term")).toBeVisible();
});

test("offseason: dynasty keeps the long-term tools; redraft gets the season wrap-up", async ({ page }, info) => {
  const off = (ctx: string): Week => ({ ...week("before", ctx), week: null, actions: undefined, matchup: null, opponent: null,
    notice: "The regular season is over: no lineup decisions left." });
  await serveWeek(page, off("offseason_dynasty"), DYNASTY, 12);
  await expect(page.getByTestId("week-context")).toHaveText("Offseason");
  await expect(page.getByTestId("week-notice")).toBeVisible();
  await expect(page.getByTestId("long-term")).toBeVisible();
  await expect(page.getByTestId("next-move")).toHaveCount(0);
  await shot(page, "offseason-dynasty", info.project.name);
  await page.unroute(/\/api\/my-week\?/);
  await serveWeek(page, off("offseason_redraft"));
  await expect(page.getByTestId("week-context")).toHaveText("Offseason");
  await expect(page.getByTestId("season-wrap")).toBeVisible();
  await expect(page.getByTestId("season-wrap-lead")).toHaveText("Your season is over. Here is how it went.");
  await expect(page.getByTestId("long-term")).toHaveCount(0);
});

test("320 px: the context line, the next move and the wrap-up fit with no sideways scroll", async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 640 });
  await serveWeek(page, week("before", "consolation"));
  await expect(page.getByTestId("week-context")).toBeVisible();
  await noSidewaysScroll(page);
  await serveWeek(page, week("before", "quarterfinal_dynasty"), DYNASTY, 12);
  await expect(page.getByTestId("long-term")).toBeVisible();
  await noSidewaysScroll(page);
});
