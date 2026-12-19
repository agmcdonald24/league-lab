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

// WK-A (ISAF "My Week refresh", on purpose): MW-2's context chip, Next move card and live-first order are replaced by
// the identity's eyebrow (week · bracket round; the standings label with the playoff field size on the record line), ONE
// decision area after the scoreboard, and the per-state order of the brief (e2e/week/week.spec.ts covers the rest).
test("regular season: rank and field size on the record line; the decision with its lock after the scoreboard; How it's calculated is collapsed", async ({ page }, info) => {
  await serveWeek(page, week("before", "regular"));
  await expect(page.getByTestId("record-line")).toContainText("5th of 10 · 4 playoff spots");
  const eb = page.getByTestId("week-eyebrow");
  await expect(eb).toHaveAttribute("data-source", "standings");
  await expect(eb).toHaveAttribute("data-eliminated", "false");
  await expect(page.getByTestId("next-move")).toHaveCount(0);
  await expect(page.getByTestId("week-decision")).toContainText("Your quarterback spot is open");
  await expect(page.getByTestId("decision-lock")).toHaveText("Locks Sun 1:00 PM ET");
  expect(await top(page, "week-identity")).toBeLessThan(await top(page, "scoreboard"));
  expect(await top(page, "scoreboard")).toBeLessThan(await top(page, "week-decision"));
  // the projection's explanation is behind How it's calculated
  await expect(page.getByTestId("matchup-basis")).toBeHidden();
  await page.getByTestId("matchup-how").locator("summary").click();
  await expect(page.getByTestId("matchup-basis")).toBeVisible();
  await expect(page.getByTestId("matchup-basis")).toHaveText("Each side's best lineup by our projections.");
  await expect(page.getByTestId("matchup-assumptions")).toContainText("independent except teammates and opponents");
  // the weekly lineup rank says what it is; a redraft league has no long-term row and no wrap-up
  await expect(page.getByTestId("league-line-label")).toHaveText("Weekly lineup rank");
  await expect(page.getByTestId("long-term")).toHaveCount(0);
  await expect(page.getByTestId("season-wrap")).toHaveCount(0);
  await noSidewaysScroll(page);
  await shot(page, "regular", info.project.name);
});

test("an ongoing matchup: the bracket round in the eyebrow, the scoreboard marked live above the decision", async ({ page }, info) => {
  await serveWeek(page, week("live", "semifinal"));
  await expect(page.getByTestId("week-eyebrow")).toContainText("Playoff semifinal");
  await expect(page.getByTestId("week-eyebrow")).toHaveAttribute("data-source", "bracket");
  await expect(page.getByTestId("matchup")).toHaveAttribute("data-state", "live");
  await expect(page.getByTestId("score-live")).toBeVisible();
  expect(await top(page, "scoreboard")).toBeLessThan(await top(page, "week-decision"));
  await expect(page.getByTestId("season-wrap")).toHaveCount(0);
  await shot(page, "live", info.project.name);
});

test("a closed lineup deadline: the week's games are over, nothing to change, no countdown", async ({ page }) => {
  const d = week("live", "regular");
  await serveWeek(page, { ...d, actions: [], more_actions: [], review: [], matchup: { ...(d.matchup as object), state: "final" } as Week["matchup"] });
  await expect(page.getByTestId("week-decision")).toHaveAttribute("data-state", "closed");
  await expect(page.getByTestId("decision-closed")).toHaveText("This week's games are over — lineups are locked.");
  await expect(page.getByTestId("decision-lock")).toHaveCount(0);
  await expect(page.getByTestId("matchup-chance")).toHaveCount(0);
});

test("an open deadline with nothing to change: no move, no countdown, never 'Lineup set' without the submitted lineup", async ({ page }) => {
  const d = week("before", "regular");
  // nothing to change: no action and no row that differs from the submitted lineup (`recommended.rows[].now_in`)
  const rec = d.recommended as { rows: Record<string, unknown>[] } | undefined;
  const recommended = rec ? { ...rec, changes: 0, rows: rec.rows.map((r) => ({ ...r, now_in: null, now_words: null })) } : rec;
  await serveWeek(page, { ...d, recommended, actions: [], more_actions: [], review: [], set_line: null,
    next_lock: { kickoff: "2026-10-11T17:00:00+00:00", words: "before Sun 1:00 PM ET", players: [] } });
  const known = !!(d.recommended as { known?: boolean } | undefined)?.known;
  await expect(page.getByTestId("review-title")).toHaveText(known ? /Lineup set/ : "No changes suggested");
  await expect(page.getByTestId("decision-lock")).toHaveCount(0);
});

test("the consolation bracket (a confirmed elimination, redraft): the season wrap-up right after the decision; the matchup stays", async ({ page }, info) => {
  await serveWeek(page, week("before", "consolation"));
  await expect(page.getByTestId("week-eyebrow")).toContainText("Consolation");
  await expect(page.getByTestId("week-eyebrow")).toHaveAttribute("data-eliminated", "true");
  const wrap = page.getByTestId("season-wrap");
  await expect(wrap).toBeVisible();
  for (const [id, path] of [["recap", "/recap"], ["calls", "/team"], ["draft", "/draft"]]) {
    const a = page.getByTestId(`season-wrap-${id}`);
    await expect(a).toHaveAttribute("href", `${path}?league=${SCRUBS}&team=2`);
    const box = (await a.boundingBox())!;
    expect(box.height, `${id}: a 44 px target`).toBeGreaterThanOrEqual(44);
  }
  await expect(page.getByTestId("matchup")).toBeVisible(); // the current matchup is still there
  await expect(page.getByTestId("week-decision")).toBeVisible(); // and the lineup decision, before the wrap-up
  if (info.project.name === "phone") {
    expect(await top(page, "week-decision")).toBeLessThan(await top(page, "season-wrap"));
    expect(await top(page, "season-wrap")).toBeLessThan(await top(page, "week-lineup"));
  }
  await noSidewaysScroll(page);
  await shot(page, "consolation", info.project.name);
  await page.getByTestId("season-wrap-recap").click();
  await expect(page).toHaveURL(new RegExp(`/recap\\?league=${SCRUBS}&team=2$`));
});

test("missing bracket data in the playoff weeks: rank and field size, never eliminated, no wrap-up", async ({ page }) => {
  await serveWeek(page, week("before", "missing"));
  await expect(page.getByTestId("record-line")).toContainText("5th of 10 · 4 playoff spots");
  const eb = page.getByTestId("week-eyebrow");
  await expect(eb).toHaveAttribute("data-phase", "playoffs");
  await expect(eb).toHaveAttribute("data-bracket-missing", "true");
  await expect(eb).toHaveAttribute("data-eliminated", "false");
  await expect(page.getByTestId("season-wrap")).toHaveCount(0);
});

test("unknown playoff settings: no label at all (not a guess)", async ({ page }) => {
  await serveWeek(page, week("before", "unknown"));
  await expect(page.getByTestId("matchup")).toBeVisible();
  await expect(page.getByTestId("week-eyebrow")).toHaveText(/^Week \d+$/);
  await expect(page.getByTestId("season-wrap")).toHaveCount(0);
});

test("dynasty playoffs: the bracket round, the long-term row after the decision, market value apart from the weekly rank", async ({ page }, info) => {
  await serveWeek(page, week("before", "quarterfinal_dynasty"), DYNASTY, 12);
  await expect(page.getByTestId("week-eyebrow")).toContainText("Playoff quarterfinal");
  await expect(page.getByTestId("trade-deadline")).toHaveText("Trade deadline passed (week 14)"); // WK-A: under Moves
  await expect(page.getByTestId("trade-deadline")).toHaveAttribute("data-state", "closed");
  await expect(page.getByTestId("week-moves")).toContainText("Moves");
  const row = page.getByTestId("long-term");
  await expect(row).toBeVisible();
  await expect(page.getByTestId("long-term-value")).toContainText("Dynasty market value");
  await expect(page.getByTestId("long-term-value")).toContainText(/^Dynasty market value\s*10th of 12 · [\d,]+/);
  await expect(page.getByTestId("long-term-taxi")).toContainText("3 of 3");
  await expect(page.getByTestId("long-term-class")).toContainText("2027 prospects");
  await expect(page.getByTestId("long-term-class").locator("a")).toHaveAttribute("href", `/prospects?class=2027&league=${DYNASTY}&team=12`);
  await expect(page.getByTestId("league-line-label")).toHaveText("Weekly lineup rank");
  expect(await top(page, "long-term")).toBeGreaterThan(await top(page, "week-decision"));
  await expect(page.getByTestId("season-wrap")).toHaveCount(0);
  await noSidewaysScroll(page);
  await shot(page, "dynasty", info.project.name);
});

test("a playoff bye: the eyebrow says so, no scoreboard odds this week, the long-term tools", async ({ page }) => {
  await serveWeek(page, week("before", "bye_dynasty", { matchup: null, opponent: null, win: null }), DYNASTY, 12);
  await expect(page.getByTestId("week-eyebrow")).toContainText("Playoff bye");
  await expect(page.getByTestId("matchup")).toHaveCount(0);
  await expect(page.getByTestId("long-term")).toBeVisible();
});

test("offseason: dynasty keeps the long-term tools; redraft gets the season wrap-up", async ({ page }, info) => {
  const off = (ctx: string): Week => ({ ...week("before", ctx), week: null, actions: undefined, matchup: null, opponent: null,
    notice: "The regular season is over: no lineup decisions left." });
  await serveWeek(page, off("offseason_dynasty"), DYNASTY, 12);
  await expect(page.getByTestId("week-eyebrow")).toHaveText("Offseason");
  await expect(page.getByTestId("week-notice")).toBeVisible();
  await expect(page.getByTestId("long-term")).toBeVisible();
  await expect(page.getByTestId("week-decision")).toHaveCount(0);
  await shot(page, "offseason-dynasty", info.project.name);
  await page.unroute(/\/api\/my-week\?/);
  await serveWeek(page, off("offseason_redraft"));
  await expect(page.getByTestId("week-eyebrow")).toHaveText("Offseason");
  await expect(page.getByTestId("season-wrap")).toBeVisible();
  await expect(page.getByTestId("season-wrap-lead")).toHaveText("Your season is over. Here is how it went.");
  await expect(page.getByTestId("long-term")).toHaveCount(0);
});

test("320 px: the identity, the decision and the wrap-up fit with no sideways scroll", async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 640 });
  await serveWeek(page, week("before", "consolation"));
  await expect(page.getByTestId("week-eyebrow")).toBeVisible();
  await noSidewaysScroll(page);
  await serveWeek(page, week("before", "quarterfinal_dynasty"), DYNASTY, 12);
  await expect(page.getByTestId("long-term")).toBeVisible();
  await noSidewaysScroll(page);
});
