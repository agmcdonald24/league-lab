// ISAF brief B · Compare: suffix-aware column names ("Wallace III", never "III"), one player order and one colour per
// place across every section, one compact call ("Toss-up · 0.1 pts apart" for the server's coin flip), a 2–4 player
// selector, calibration and method behind a disclosure, weeks / sample sizes / per-game units still visible.
// The pure helpers (src/lib/personName.ts, src/lib/compareCall.ts) are checked here as plain code (ip0's convention).
// The screen runs on the fixtures (serveFixtures) with /api/rankings/start and /api/compare/weeks answered from
// answers built in this file on top of recorded ones (fixtures/ip2, fixtures/ja2). Screens into ISAF_COMPARE_SHOTS.
import { expect, test, type BrowserContext, type Page } from "@playwright/test";
import { mkdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { DYNASTY, FIXTURES, serveFixtures } from "../fixtures";

const SHOTS = process.env.ISAF_COMPARE_SHOTS ?? join(import.meta.dirname, "..", ".out");
const WALKER = "00-0038134"; // Kenneth Walker III
const STBROWN = "00-0036963"; // Amon-Ra St. Brown
const MALIK = "00-0039880"; // Malik Washington
const PARKER = "00-0038606"; // Parker Washington
const PENIX = "00-0039917"; // Michael Penix Jr.
const GODWIN = "00-0033921"; // Chris Godwin Jr.

const sides = JSON.parse(readFileSync(join(FIXTURES, `compare_${DYNASTY}.json`), "utf8")) as Record<string, { player_name: string; position: string; team: string }>;
const ja2 = JSON.parse(readFileSync(join(FIXTURES, "ja2", "api_ja2.json"), "utf8")) as Record<string, { body: Record<string, unknown> }>;
const weeksTemplate = ja2["/api/compare/weeks?a=00-0036322&b=00-0038606&league=1389709692405551104"].body;
const startTemplate = Object.values(JSON.parse(readFileSync(join(FIXTURES, "ip2", "api_ip2.json"), "utf8")) as Record<string, { body: Record<string, unknown> }>).find(
  (r) => Array.isArray((r.body as { players?: unknown }).players) && "floor" in r.body,
)!.body;

/** A coin flip the server would send: the runner-up listed second, the pick (B) first — the screen must reorder. */
function startBody(ids: string[], proj: Record<string, number>, verdict = "a coin flip") {
  const players = ids
    .map((g, i) => ({
      gsis_id: g,
      player_name: sides[g].player_name,
      position: sides[g].position,
      team: sides[g].team,
      headshot_url: null,
      opponent: "NYG",
      is_home: false,
      proj_points: proj[g],
      p10: 2,
      p90: 20,
      rank: i + 1,
      tier: 1,
      p_best: 0.5,
      pct_best: 50,
      vs: {},
    }))
    .reverse(); // the server lists the likeliest first
  const [pick, runner] = [players[0].gsis_id, players[1].gsis_id];
  const words = `A coin flip: ${sides[pick].player_name} outscores ${sides[runner].player_name} in 50 of 100 such weeks — either is fine.`;
  return { ...startTemplate, ids, players, missing: [], answer: { pick, runner_up: runner, verdict, p_vs_runner_up: 0.5, words }, multi_note: null, notice: undefined, out: [] };
}
function weeksBody(a: string, b: string) {
  return { ...weeksTemplate, players: { [a]: { name: sides[a].player_name, position: sides[a].position, games: 3, games_vs: null }, [b]: { name: sides[b].player_name, position: sides[b].position, games: 4, games_vs: null } } };
}
async function serve(context: BrowserContext, proj: Record<string, number> = {}) {
  await serveFixtures(context);
  await context.route(/\/api\/(rankings\/start|compare\/weeks)\?/, (route) => {
    const u = new URL(route.request().url());
    const body =
      u.pathname === "/api/compare/weeks"
        ? weeksBody(u.searchParams.get("a")!, u.searchParams.get("b")!)
        : startBody((u.searchParams.get("ids") ?? "").split(","), proj);
    return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(body) });
  });
}
const url = (a: string, b: string, extra = "") => `/compare?league=${DYNASTY}&team=12&a=${a}&b=${b}${extra}`;
async function noSideways(page: Page) {
  const { sw, iw } = await page.evaluate(() => ({ sw: document.documentElement.scrollWidth, iw: window.innerWidth }));
  expect(sw, "page wider than the screen").toBeLessThanOrEqual(iw);
}

test("personName: surnames keep suffixes and particles; same surnames grow a first name (pure code)", async () => {
  test.skip(test.info().project.name !== "desktop", "pure code: once is enough");
  const { surname, columnLabels } = await import("../../src/lib/personName");
  expect(surname("Harrison Wallace III")).toBe("Wallace III");
  expect(surname("Michael Penix Jr.")).toBe("Penix Jr.");
  expect(surname("Marvin Harrison Sr.")).toBe("Harrison Sr.");
  expect(surname("Ollie Gordon II")).toBe("Gordon II");
  expect(surname("Amon-Ra St. Brown")).toBe("St. Brown");
  expect(surname("Ben Van Lanen")).toBe("Van Lanen");
  expect(surname("Ben VanSumeren")).toBe("VanSumeren");
  expect(surname("Jaxon Smith-Njigba")).toBe("Smith-Njigba");
  expect(surname("Houston")).toBe("Houston");
  expect(surname(null)).toBe("");
  expect(columnLabels(["Raheem Sanders", "Harrison Wallace III"])).toEqual(["Sanders", "Wallace III"]);
  expect(columnLabels(["Jameson Williams", "Javonte Williams"])).toEqual(["Jam. Williams", "Jav. Williams"]);
  expect(columnLabels(["Malik Washington", "Parker Washington"])).toEqual(["M. Washington", "P. Washington"]);
  expect(columnLabels(["Amon-Ra St. Brown", "Equanimeous St. Brown"])).toEqual(["A. St. Brown", "E. St. Brown"]);
  expect(columnLabels(["Marvin Harrison Jr.", "Marvin Harrison Sr."])).toEqual(["Harrison Jr.", "Harrison Sr."]);
  expect(columnLabels(["Mike Williams", "Mike Williams"])).toEqual(["Mike Williams", "Mike Williams"]);
  expect(columnLabels(["Michael Penix Jr.", "Chris Godwin Jr."])).toEqual(["Penix Jr.", "Godwin Jr."]);
});

test("compareCall: a coin flip reads 'Toss-up · 0.1 pts apart'; other verdicts keep the server's words (pure code)", async () => {
  test.skip(test.info().project.name !== "desktop", "pure code: once is enough");
  const { callHeadline, inOrder, shownGap } = await import("../../src/lib/compareCall");
  const ps = [
    { gsis_id: "w", proj_points: 10.1 },
    { gsis_id: "s", proj_points: 10.2 },
  ];
  expect(callHeadline({ verdict: "a coin flip", words: "x", pick: "w", runner_up: "s" }, ps)).toEqual({ tossUp: true, text: "Toss-up · 0.1 pts apart" });
  expect(callHeadline({ verdict: "a coin flip", words: "x", pick: "w", runner_up: "s" }, [{ gsis_id: "w", proj_points: 10.24 }, { gsis_id: "s", proj_points: 10.12 }]).text).toBe("Toss-up · 0.1 pts apart"); // the shown 10.2 and 10.1
  expect(callHeadline({ verdict: "a coin flip", words: "x", pick: "w", runner_up: "s" }, [{ gsis_id: "w", proj_points: 9 }, { gsis_id: "s", proj_points: 9.04 }]).text).toBe("Toss-up · same projection");
  expect(callHeadline({ verdict: "a coin flip", words: "x", pick: "w", runner_up: null }, ps).text).toBe("Toss-up");
  expect(callHeadline({ verdict: "a lean", words: "Lean Sanders: …", pick: "s", runner_up: "w" }, ps)).toEqual({ tossUp: false, text: "Lean Sanders: …" });
  expect(callHeadline({ verdict: "clear", words: "Start Sanders: …", pick: "s", runner_up: "w" }, ps).tossUp).toBe(false);
  expect(shownGap(null, 3)).toBeNull();
  expect(inOrder([{ gsis_id: "w" }, { gsis_id: "s" }, { gsis_id: "x" }], ["s", "w"]).map((p) => p.gsis_id)).toEqual(["s", "w", "x"]);
});

test("Compare: suffix names in both tables, one order and one colour everywhere, the toss-up line, the disclosure", async ({ page, context }, info) => {
  await serve(context, { [WALKER]: 10.24, [STBROWN]: 10.12 });
  await page.goto(url(STBROWN, WALKER)); // a = St. Brown (blue), b = Walker III (orange)
  const start = page.getByTestId("compare-start");
  await expect(page.getByTestId("compare-start-call")).toHaveText("Toss-up · 0.1 pts apart", { timeout: 30_000 });
  await expect(page.getByTestId("compare-start-words")).toHaveAttribute("data-verdict", "a coin flip");
  // the server listed Walker first; the screen keeps a, b
  await expect(start.getByTestId("compare-start-player")).toHaveCount(2);
  expect(await start.getByTestId("compare-start-player").evaluateAll((els) => els.map((e) => e.getAttribute("data-gsis")))).toEqual([STBROWN, WALKER]);
  // calibration and method on demand; the chance's unit stays out
  const how = page.getByTestId("compare-start-how");
  await expect(how).not.toHaveAttribute("open", "");
  await expect(page.getByTestId("compare-start-floor")).toBeHidden();
  await expect(page.getByTestId("compare-start-unit")).toBeVisible();
  // the head's sentence of the two projections stands aside while the call is there
  await expect(page.getByTestId("compare-answer")).toHaveCount(0);
  // both tables: "St. Brown" and "Walker III", in a, b order and colours
  await expect(page.getByTestId("compare-weeks-head")).toHaveText(["St. Brown", "Walker III"]);
  await expect(page.getByTestId("compare-next-head")).toHaveText(["St. Brown", "Walker III"]);
  const colours = async (id: string) => page.getByTestId(id).evaluateAll((els) => els.map((e) => getComputedStyle(e).color));
  const weekCols = await colours("compare-weeks-head");
  expect(await colours("compare-next-head")).toEqual(weekCols);
  expect(weekCols[0]).not.toEqual(weekCols[1]);
  const startDots = await start
    .getByTestId("compare-start-player")
    .evaluateAll((els) => els.map((e) => getComputedStyle(e.querySelector("[data-testid=compare-start-dot]") as Element).backgroundColor));
  expect(startDots).toEqual(weekCols);
  await expect(page.getByTestId("compare-now-a")).toContainText("Amon-Ra St. Brown");
  await expect(page.getByTestId("compare-now-b")).toContainText("Kenneth Walker III");
  // weeks, sample sizes and per-game units still on screen
  await expect(page.getByTestId("compare-weeks-table")).toContainText("Season (weeks 1–4)");
  await expect(page.getByTestId("compare-weeks-row").filter({ hasText: "Games" }).first()).toBeVisible();
  await expect(page.getByTestId("compare-weeks-table")).toContainText("per game");
  await expect(page.getByTestId("compare-group").filter({ hasText: "Points per game" }).first()).toBeVisible();
  await how.locator("summary").click();
  await expect(page.getByTestId("compare-start-floor")).toBeVisible();
  await noSideways(page);
  mkdirSync(SHOTS, { recursive: true });
  await page.screenshot({ path: join(SHOTS, `isaf-compare-${info.project.name}.png`), fullPage: true });
});

test("Compare: duplicate surnames and two Jr.s stay apart in the tables", async ({ page, context }) => {
  await serve(context, { [MALIK]: 8, [PARKER]: 9 });
  await page.goto(url(MALIK, PARKER));
  await expect(page.getByTestId("compare-next-head")).toHaveText(["M. Washington", "P. Washington"], { timeout: 30_000 });
  await expect(page.getByTestId("compare-weeks-head")).toHaveText(["M. Washington", "P. Washington"]);
  await page.goto(url(PENIX, GODWIN));
  await expect(page.getByTestId("compare-next-head")).toHaveText(["Penix Jr.", "Godwin Jr."], { timeout: 30_000 });
});

test("Compare: four players — the selector holds a, b, c, d, the call lists them in that order with their colours", async ({ page, context }) => {
  await serve(context, { [STBROWN]: 10, [WALKER]: 9, [MALIK]: 8, [PARKER]: 7 });
  await page.goto(url(STBROWN, WALKER, `&c=${MALIK}&d=${PARKER}`));
  const start = page.getByTestId("compare-start");
  await expect(start.getByTestId("compare-start-player")).toHaveCount(4, { timeout: 30_000 });
  expect(await start.getByTestId("compare-start-player").evaluateAll((els) => els.map((e) => e.getAttribute("data-gsis")))).toEqual([STBROWN, WALKER, MALIK, PARKER]);
  await expect(page.getByTestId("compare-extra-chip")).toHaveCount(2);
  await expect(page.getByTestId("compare-search-x")).toHaveCount(0); // four is the most
  const chipDots = await page.getByTestId("compare-extra-chip").evaluateAll((els) => els.map((e) => getComputedStyle(e.querySelector("span") as Element).backgroundColor));
  const startDots = await start
    .getByTestId("compare-start-player")
    .evaluateAll((els) => els.map((e) => getComputedStyle(e.querySelector("[data-testid=compare-start-dot]") as Element).backgroundColor));
  expect(chipDots).toEqual(startDots.slice(2));
  // 44 px targets on the selector
  for (const id of ["compare-search-a", "compare-search-b"]) expect((await page.getByTestId(id).boundingBox())!.height).toBeGreaterThanOrEqual(44);
  const x = page.getByTestId("compare-extra-chip").first().getByRole("button");
  expect((await x.boundingBox())!.height).toBeGreaterThanOrEqual(44);
  await x.click();
  await expect(page).not.toHaveURL(new RegExp(`c=${MALIK}`));
  await expect(page.getByTestId("compare-extra-chip")).toHaveCount(1);
});

for (const width of [320, 390, 430]) {
  test(`Compare at ${width} px: no sideways scroll; the history comes before the matchup essays`, async ({ page, context }) => {
    test.skip(test.info().project.name !== "phone", "phone widths");
    await page.setViewportSize({ width, height: 844 });
    await serve(context, { [WALKER]: 10.24, [STBROWN]: 10.12 });
    await page.goto(url(STBROWN, WALKER));
    await expect(page.getByTestId("compare-weeks-table")).toBeVisible({ timeout: 30_000 });
    await noSideways(page);
    const top = (id: string) => page.getByTestId(id).first().evaluate((e) => Math.round(e.getBoundingClientRect().top + window.scrollY));
    const weeks = await top("compare-weeks");
    if (await page.getByTestId("compare-evidence").count()) expect(weeks).toBeLessThan(await top("compare-evidence"));
    console.log(`isaf-compare ${width}px: weeks card at ${weeks}px, first group at ${await top("compare-group")}px`);
  });
}
