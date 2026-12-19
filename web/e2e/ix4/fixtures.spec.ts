// Wave I-X (IX-4): My Week — one matchup number, the lineup it is, three decisions (the review of 10 October § 1, § 4's
// Big Mac Attack paragraph, § 5's news sentence). Phone at 375 (no sideways page scroll) and desktop at 1300.
//
// The answers are the API's own, recorded from this branch's API on league_lab_iq4 (web/fixtures/ix4/; `curl
// /api/my-week?league=<id>&team=<n>` with the on-demand timings dropped) at three clocks: Thursday 8 October 12:00 UTC
// (week 5 before its first kickoff: "before"), Saturday 10 October 16:00 UTC (Thursday's game has kicked off: "live",
// no points in yet) and Monday 5 October 12:00 UTC (week 4 with every Sunday game in: "played"). The rest of the screen
// (leagues, status, waivers) is the fixture API's (e2e/fixtures.ts, e2e/decisions-fixtures.ts).
import { expect, test, type Page, type Route } from "@playwright/test";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { serveDecisions } from "../decisions-fixtures";
import { SCRUBS, serveFixtures } from "../fixtures";

const IX4 = join(import.meta.dirname, "..", "..", "fixtures", "ix4");
const SHOTS = process.env.SHOTS_IX4 ?? join(import.meta.dirname, "..", ".out");
// eslint-disable-next-line @typescript-eslint/no-explicit-any
const read = (name: string): any => JSON.parse(readFileSync(join(IX4, name), "utf8"));
const MFL = "mfl:70587";

async function serveWeek(page: Page, file: string) {
  await page.route(/\/api\/my-week\?/, (route: Route) =>
    route.fulfill({ status: 200, contentType: "application/json", headers: { "Cache-Control": "no-store" }, body: readFileSync(join(IX4, file), "utf8") }),
  );
}

test.beforeEach(async ({ context, page }, info) => {
  await serveFixtures(context);
  await serveDecisions(context);
  if (info.project.name === "phone") await page.setViewportSize({ width: 375, height: 812 });
});

async function noSidewaysScroll(page: Page) {
  const { sw, iw } = await page.evaluate(() => ({ sw: document.documentElement.scrollWidth, iw: window.innerWidth }));
  expect(sw, "page wider than the screen").toBeLessThanOrEqual(iw);
}

const shot = (page: Page, name: string, project: string) =>
  page.screenshot({ path: join(SHOTS, `ix4-${name}-${project === "phone" ? "375" : "1300"}.png`), fullPage: true });


// WK-A (ISAF "My Week refresh", on purpose): the head is the scoreboard — both totals, the chance in the centre, what the
// numbers are under "How it's calculated"; IX-4's summary sentence ("Week 5 vs X: you project 98, they project 122.") and
// its chance sentence are gone (the brief: no sentence repeating both totals); the league rank as detail, no other total
async function oneSummary(page: Page, d: { matchup: { line: string; basis: string | null; chance: string | null; state: string; mine: number | null; theirs: number | null }; lineup_value: number }) {
  const m = d.matchup;
  await expect(page.getByTestId("matchup")).toHaveCount(1);
  await expect(page.getByTestId("matchup")).toHaveAttribute("data-state", m.state);
  await expect(page.getByTestId("matchup-line")).toHaveCount(0);
  if (m.mine !== null) await expect(page.getByTestId("matchup-mine")).toHaveText(/^\d+(\.\d)?$/);
  if (m.basis) await expect(page.getByTestId("matchup-basis")).toHaveText(m.basis);
  const pct = m.chance ? /(\d{1,2})%/.exec(m.chance) : null;
  if (pct) await expect(page.getByTestId("matchup-chance")).toContainText(`${pct[1]}%`);
  await expect(page.getByTestId("opponent-line")).toHaveCount(0);
  await expect(page.getByTestId("win-line")).toHaveCount(0);
  const head = await page.locator("main section").first().innerText();
  expect(head).not.toContain(d.lineup_value.toFixed(2)); // "125.07" nowhere in the head: the total is said once
  expect(head).not.toContain("best lineup projects");
}

// the table: the suggestion, its total, the provider's lineup compared where known
async function recommended(page: Page, d: { recommended: { rows: { now_words?: string | null }[]; total: number | null; words: string | null } }) {
  const r = d.recommended;
  await expect(page.getByTestId("lineup-head")).toHaveText("Suggested starters"); // WK-A (IX-4: "Recommended lineup")
  if (r.words) await expect(page.getByTestId("lineup-vs-provider")).toContainText(r.words);
  else await expect(page.getByTestId("lineup-vs-provider")).toHaveCount(0);
  await expect(page.getByTestId("lineup").locator("tbody tr")).toHaveCount(r.rows.length);
  await expect(page.getByTestId("lineup-now")).toHaveCount(r.rows.filter((x) => x.now_words).length);
  if (r.total !== null) await expect(page.getByTestId("lineup-total")).toHaveText(r.total.toFixed(1));
  await expect(page.getByText(/the call above keeps/)).toHaveCount(0);
}

// WK-A (on purpose; the brief: "group dependent moves together and display all of them"): one decision area, every
// move shown (IX-4's "at most three, the rest behind More" is gone); no news card without news
async function threeFirst(page: Page, d: { actions: unknown[]; more_actions: unknown[]; review: unknown[]; changed: { lines: unknown[] } }) {
  await expect(page.getByTestId("week-decision")).toBeVisible();
  await expect(page.getByTestId("decisions-more")).toHaveCount(0);
  if (!d.changed.lines.length) await expect(page.getByTestId("what-changed")).toHaveCount(0);
  await expect(page.getByText("Nothing has changed since the morning build.")).toHaveCount(0);
}

test("League of Scrubs team 2 before week 5's first kickoff: each side's best lineup, labelled, and the chance", async ({ page }, info) => {
  const d = read("my-week_scrubs_2_before.json");
  expect(d.matchup.state).toBe("before");
  await serveWeek(page, "my-week_scrubs_2_before.json");
  await page.goto(`/?league=${SCRUBS}&team=2`);
  await expect(page.getByTestId("team-name")).toHaveText("MacZaddy");
  await oneSummary(page, d);
  await expect(page.getByTestId("matchup-basis")).toHaveText("Each side's best lineup by our projections.");
  await recommended(page, d);
  await threeFirst(page, d);
  await noSidewaysScroll(page);
  await shot(page, "scrubs2-before", info.project.name);
});

test("League of Scrubs team 2 during week 5: the live line is the one summary", async ({ page }, info) => {
  const d = read("my-week_scrubs_2_live.json");
  expect(d.matchup.state).toBe("live");
  await serveWeek(page, "my-week_scrubs_2_live.json");
  await page.goto(`/?league=${SCRUBS}&team=2`);
  await oneSummary(page, d);
  await expect(page.getByTestId("matchup-basis")).toContainText("Points scored so far plus projections for players still to play");
  await recommended(page, d);
  await threeFirst(page, d);
  await noSidewaysScroll(page);
  await shot(page, "scrubs2-live", info.project.name);
});

test("a week with games already played: points in plus projections, how many have played", async ({ page }, info) => {
  const d = read("my-week_scrubs_2_played.json");
  expect(d.win.n_played).toBeGreaterThan(0);
  await serveWeek(page, "my-week_scrubs_2_played.json");
  await page.goto(`/?league=${SCRUBS}&team=2`);
  await oneSummary(page, d);
  await expect(page.getByTestId("matchup-basis")).toContainText(`${d.win.n_played} of your ${d.win.n_starters}`);
  await recommended(page, d);
  await noSidewaysScroll(page);
  await shot(page, "scrubs2-played", info.project.name);
});

test("MFL Big Mac Attack: the Chicago team-QB call says check who starts first, on the call and on its row", async ({ page }, info) => {
  const d = read("my-week_mfl70587_8_live.json");
  await serveWeek(page, "my-week_mfl70587_8_live.json");
  await page.goto(`/?league=${encodeURIComponent(MFL)}&team=8`);
  await expect(page.getByTestId("team-name")).toHaveText("Big Mac Attack");
  await oneSummary(page, d);
  await expect(page.getByTestId("league-line")).toHaveCount(0);           // no rank on demand, and never the total
  const call = page.locator('[data-testid="action-card"]').filter({ hasText: "check who starts first" });
  await expect(call).toHaveCount(1);
  await expect(call.getByTestId("action-text")).toHaveText("Chicago Bears QB or Houston Texans QB at team QB: check who starts first.");
  await expect(page.getByTestId("decision-why").getByTestId("action-reason").filter({ hasText: "Chicago" })).toHaveCount(1); // WK-A: the reason in the disclosure
  await expect(call.getByTestId("action-kind")).toContainText("Close call");
  await expect(page.getByTestId("lineup-check")).toHaveText("? Check who starts for Chicago before kickoff");
  await recommended(page, d);
  await expect(page.getByTestId("lineup-now").first()).toContainText("In MFL now: Houston Texans QB");
  await threeFirst(page, d);
  await noSidewaysScroll(page);
  await shot(page, "mfl8-live", info.project.name);
});
