// CMP-1 · Compare's research view, on a made-up pool (no API). What must hold: a fresh visit is empty; an older
// ?a=&b= link still opens start / sit; the picks survive a change of weeks, position and league; unknown is "—" and
// draws no mark while a real 0 prints 0; partial expected points are withheld; ties share a rank; a private league
// never reaches a link or a file; the page never scrolls sideways.
import { expect, test, type BrowserContext, type Page } from "@playwright/test";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import type { StatsColumn, StatsFrame, StatsRow } from "../../src/lib/api";
import { DYNASTY, serveFixtures } from "../fixtures";

const SHOTS = process.env.ISAF_RESEARCH_SHOTS ?? join(import.meta.dirname, "..", ".out");
const col = (id: string, label: string, format: string, per_game = false, positions = ["RB", "WR"]) =>
  ({ id, label, short: label, kind: "count", format, per_game, definition: `${label}, defined.`, numerator: null, denominator: null, aggregation: null, source: "test", status: "present", available: true, reason: null, positions }) as StatsColumn;
const CATALOGUE = [
  col("games", "Games played", "int"),
  col("points", "Fantasy points", "pts", true),
  col("expected_points_per_game", "Expected fantasy points per game", "pts"),
  col("points_over_expected", "Points over expected", "pts", true),
  col("targets", "Targets", "int", true),
  col("target_share", "Target share", "pct"),
  col("carry_share", "Carry share", "pct", false, ["RB"]),
];
const row = (n: number, name: string, ppg: number, xppg: number | null, o: Partial<StatsRow> = {}) =>
  ({
    gsis_id: `00-000000${n}`, player_name: name, position: "WR", team: "MIN", games: 3, games_with_expected: 3, points_per_game: ppg, expected_points_per_game: xppg,
    points_over_expected_per_game: xppg === null ? null : ppg - xppg, targets: 24, targets_per_game: 8, target_share: 0.25, carry_share: 0, ...o,
  }) as unknown as StatsRow; // prettier-ignore
const ALVAREZ = row(1, "Bo Alvarez III", 20, 15, { target_share: 0.2316 });
const BAKER = row(2, "Cy Baker", 18, 19);
const COLE = row(3, "Dee Cole", 18, 10, { games_with_expected: 2, target_share: null }); // partial expected points; share unknown
const DUNN = row(4, "Eli Dunn", 9, 14, { targets: 0, targets_per_game: 0, target_share: 0 }); // a real zero
const ONE = row(5, "Fitz One-Game", 30, 15.1, { games: 1, games_with_expected: 1 });
const BACK = row(6, "Gus Back", 16, 16, { position: "RB", team: "=SUM(A1)", carry_share: 0.6 });
const POOL = [ALVAREZ, BAKER, COLE, DUNN, ONE, BACK];
const id = (p: StatsRow) => p.gsis_id;

function frame(q: URLSearchParams): Partial<StatsFrame> & Record<string, unknown> {
  const w = q.get("window")!;
  const byGames = q.get("basis") === "games";
  const weeks = q.get("weeks") ? (q.get("weeks")!.split("-").map(Number) as [number, number]) : w === "season" || byGames ? [1, 16] : [w === "last3" ? 14 : 12, 16];
  let players = POOL.filter((p) => q.get("position") === "ALL" || p.position === q.get("position"));
  if (weeks[0] === 16) players = players.filter((p) => p !== BAKER); // no game in week 16
  if (q.get("league") === "ref:half") players = players.map((p) => ({ ...p, points_per_game: (p.points_per_game ?? 0) - 1 }));
  const vs = q.get("vs")?.split("-").map(Number) as [number, number] | undefined;
  const by = q.get("by");
  const list = Array.from({ length: weeks[1] - weeks[0] + 1 }, (_, i) => weeks[0] + i);
  const window = (r: number[]) => ({ key: w, basis: byGames ? "games" : "weeks", ...(byGames ? { n: 3 } : {}), weeks: r, through_week: 16, label: `Weeks ${r[0]}–${r[1]} (calendar weeks)` });
  return {
    league_id: q.get("league")!, season: 2026, league_season: 2026, week: 16, positions: [], total: players.length, players, catalogue: CATALOGUE, presets: [], howto: "",
    window: window(weeks) as StatsFrame["window"],
    vs: vs ? { window: window(vs) as StatsFrame["window"], not_compared: [], players: { [id(ALVAREZ)]: { ...ALVAREZ, games: 9, target_share: 0.2514, points_per_game: 11 }, [id(DUNN)]: { ...DUNN, games: 8 }, [id(BAKER)]: { ...BAKER, games: 0, target_share: 0, points_per_game: 0 } } } : null,
    byweek: by
      ? {
          column: by, weeks: list, reasons: {}, trend: {},
          values: Object.fromEntries(players.map((p) => [id(p), list.map((x) => (x === 15 ? (p === DUNN ? 0 : 0.3) : null))])),
          why: Object.fromEntries(players.map((p) => [id(p), list.map((x) => (x === 15 ? null : x === 14 ? "out" : "bye"))])),
        }
      : null,
  }; // prettier-ignore
}
async function serve(context: BrowserContext): Promise<string[]> {
  const asked: string[] = [];
  await serveFixtures(context);
  await context.route(/\/api\/players\?.*window=/, (r) => {
    const u = new URL(r.request().url());
    asked.push(u.search);
    return r.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(frame(u.searchParams)) });
  });
  return asked;
}
const url = (ps: StatsRow[], extra = "", league = "ref:ppr") => `/compare?league=${encodeURIComponent(league)}&mode=research&position=WR${ps.map((p, i) => `&${"abcd"[i]}=${id(p)}`).join("")}${extra}`;
const chart = (page: Page, p: StatsRow) => page.locator(`[data-testid=research-chart-row][data-gsis="${id(p)}"]`);
async function noSideways(page: Page) {
  const { sw, iw } = await page.evaluate(() => ({ sw: document.documentElement.scrollWidth, iw: window.innerWidth }));
  expect(sw, "page wider than the screen").toBeLessThanOrEqual(iw);
}

test("the pure pieces: modes, ranks, printing, the shown change, the request, a formula in the file", async () => {
  test.skip(test.info().project.name !== "desktop", "pure code: once is enough");
  const R = await import("../../src/lib/compareResearch");
  const mode = (s: string) => R.modeOf(new URLSearchParams(s));
  expect([mode(""), mode("a=1"), mode("a=1&mode=research"), mode("mode=start"), mode("mode=x&a=1")]).toEqual(["research", "start", "research", "start", "start"]);
  const f = frame(new URLSearchParams("league=ref:ppr&position=WR&window=season")) as unknown as StatsFrame;
  const cols = R.metricsOf(f);
  expect(cols.has("games")).toBe(false);
  expect(cols.get("targets_per_game")!.label).toBe("Targets per game");
  const share = cols.get("target_share")!;
  expect([R.show(null, share), R.show(0, share), R.show(-0.0001, share, true), R.show(0.05, share, true), R.show(-0.05, share, true)]).toEqual(["—", "0.0%", "0.0 pp", "+5.0 pp", "−5.0 pp"]);
  expect(R.show(R.shownChange(0.2514, 0.2316, share), share, true)).toBe("−1.9 pp"); // 25.1% → 23.2%, as printed
  expect(R.rankOf(f.players, BAKER, "points_per_game", 2)).toEqual({ rank: 2, of: 4 }); // One-Game (30) is outside the pool
  expect(R.rankOf(f.players, COLE, "points_per_game", 2)).toEqual({ rank: 2, of: 4 }); // a tie shares the rank
  expect(R.rankOf(f.players, DUNN, "points_per_game", 2)!.rank).toBe(4);
  expect(R.rankOf(f.players, ONE, "points_per_game", 2)).toBeNull();
  expect(R.peersOf(f.players, ALVAREZ, "expected_points_per_game", [id(ALVAREZ)], 2).map((p) => p.player_name)).toEqual(["Eli Dunn", "Cy Baker"]); // Cole's is partial
  const st = { win: "weeks" as const, weeks: [13, 15] as [number, number], vs: [1, 12] as [number, number] };
  expect(R.framePath({ league: "ref:ppr", position: "WR", stretch: st })).toBe("/api/players?league=ref%3Appr&position=WR&limit=1000&season_type=REG&window=weeks&weeks=13-15&vs=1-12");
  expect(R.framePath({ league: "x", position: "RB", stretch: { win: "last3w", weeks: null, vs: null } })).toContain("window=last3&basis=weeks");
  expect(R.framePath({ league: "x", position: "RB", stretch: { win: "last3", weeks: null, vs: null } })).toContain("window=last3&basis=games");
  expect(R.baselineProblem(st, 16)).toBeNull();
  expect(R.baselineProblem({ ...st, vs: [1, 13] }, 16)).toContain("overlap");
  expect(R.baselineProblem({ win: "season", weeks: null, vs: [1, 3] }, 16)).toContain("overlap");
  expect(R.baselineProblem({ win: "last3", weeks: null, vs: [1, 3] }, 16)).toContain("fixed baseline");
  const csv = R.csvOf({ frame: f, picked: [{ ...ALVAREZ, team: "=1+1" }], cols, scoring: "Full PPR", windows: ["Weeks 1–16", ""] });
  // no game in the baseline: the server's row of zeros is unknown
  expect(R.measure({ ...DUNN, games: 0, target_share: 0 }, "target_share")).toBeNull();
  expect(csv).toContain(`"'=1+1"`);
  expect(csv).toContain(`"Target share","23.16","percent"`);
});

test("a fresh visit is empty; find a player, fill with his peers, clear", async ({ page, context }) => {
  const asked = await serve(context);
  await page.goto("/compare?league=ref:ppr");
  await expect(page.getByTestId("research-empty")).toBeVisible();
  await expect(page.getByTestId("research-chip")).toHaveCount(0);
  expect(asked).toHaveLength(1);
  await page.getByTestId("research-find").fill("alvar");
  await page.getByTestId("research-hits").getByRole("button").first().click();
  await expect(page).toHaveURL(new RegExp(`mode=research&position=WR&a=${id(ALVAREZ)}`));
  await expect(page.getByTestId("research-weeks")).toBeVisible(); // one player is enough
  await page.getByTestId("research-filters-toggle").click(); // the filters fold away with the first pick
  await page.getByTestId("research-min").fill("2");
  await page.getByTestId("research-min").blur();
  await page.getByTestId("research-add").click();
  await page.getByTestId("research-near").click();
  await expect(page.getByTestId("research-chip")).toHaveCount(4);
  await expect(page.getByTestId("research-chip").nth(1)).toContainText("Baker"); // 18 ties with Cole: the id decides
  await expect(page.getByTestId("research-find")).toHaveCount(0); // four is the most
  await expect(page.getByTestId("research-add")).toHaveCount(0);
  await page.getByTestId("research-clear").click();
  await page.getByTestId("research-leaders").click();
  await expect(page.getByTestId("research-chip")).toHaveCount(4);
  await expect(page.getByTestId("research-picks")).not.toContainText("One-Game"); // one game is under the minimum
  await page.getByTestId("research-clear").click();
  await expect(page.getByTestId("research-chip")).toHaveCount(0);
  await noSideways(page);
});

test("actual and expected: the gap, partial coverage withheld, ranks with their pool", async ({ page, context }, info) => {
  await serve(context);
  await page.goto(url([ALVAREZ, BAKER, COLE, DUNN], "&plot=points"));
  await expect(chart(page, ALVAREZ).getByTestId("research-value-gap")).toHaveText("+5.0");
  await expect(chart(page, BAKER).getByTestId("research-value-gap")).toHaveText("−1.0");
  await expect(chart(page, COLE).getByTestId("research-value-a")).toHaveText("—");
  await expect(chart(page, COLE).getByTestId("research-value-gap")).toHaveText("—");
  await expect(chart(page, COLE).getByTestId("research-mark-a")).toHaveCount(0);
  await expect(chart(page, COLE).getByTestId("research-value-b")).toHaveText("18.0");
  await expect(page.getByTestId("research-partial")).toContainText("Dee Cole has 2 of 3");
  await expect(chart(page, BAKER)).toContainText("WR3 of 5");
  await expect(chart(page, COLE)).toContainText("WR3 of 5");
  await expect(page.getByTestId("research-in-play")).toContainText("Week 16 is this week");
  await expect(page.getByTestId("research-row").filter({ hasText: "Carry share" })).toHaveCount(0); // receivers only
  await noSideways(page);
  await page.screenshot({ path: join(SHOTS, `isaf-research-${info.project.name}.png`), fullPage: true });
});

test("one stat against earlier weeks: points of share, a missing baseline is a dash, zero is zero; overlap is refused", async ({ page, context }) => {
  const asked = await serve(context);
  await page.goto(url([ALVAREZ, BAKER, DUNN], "&window=weeks&weeks=13-15&vs=1-12&plot=points"));
  await page.getByTestId("research-row").filter({ hasText: "Target share" }).getByRole("button").click();
  await expect(page).toHaveURL(/plot=metric&metric=target_share/);
  await expect(chart(page, ALVAREZ).getByTestId("research-value-gap")).toHaveText("−1.9 pp");
  await expect(chart(page, ALVAREZ)).toContainText("9 → 3 games");
  await expect(chart(page, BAKER).getByTestId("research-value-a")).toHaveText("—");
  await expect(chart(page, BAKER).getByTestId("research-value-gap")).toHaveText("—"); // his baseline row is 0 games of zeros
  await expect(chart(page, BAKER)).toContainText("0 → 3 games");
  await expect(page.getByTestId("research-row").filter({ hasText: "Target share" }).locator(`[data-gsis="${id(BAKER)}"]`).getByTestId("research-before")).toHaveText("—");
  await expect(chart(page, DUNN).getByTestId("research-value-b")).toHaveText("0.0%");
  await expect(chart(page, DUNN).getByTestId("research-mark-b")).toHaveCount(1);
  await page.goto(url([ALVAREZ, BAKER], "&window=weeks&weeks=12-15&vs=1-12&plot=metric"));
  await expect(page.getByTestId("research-baseline-problem")).toContainText("overlap");
  await expect(chart(page, ALVAREZ).getByTestId("research-value-gap")).toHaveCount(0);
  expect(asked.at(-1)).not.toContain("vs=");
});

test("by week: a dash, Out and a real zero; the week in play never says Bye", async ({ page, context }) => {
  await serve(context);
  await page.goto(url([ALVAREZ, DUNN], "&window=weeks&weeks=13-16&plot=week&metric=target_share"));
  const marks = (p: StatsRow) => page.locator(`[data-testid=research-line][data-line="${id(p)}"]`).getByTestId("research-week-mark");
  const him = (p: StatsRow, w: number) => page.locator(`[data-testid=research-weeks-player][data-gsis="${id(p)}"] [data-week="${w}"]`);
  await expect(him(ALVAREZ, 13)).toContainText("Bye");
  await expect(him(ALVAREZ, 14)).toContainText("Out");
  await expect(him(ALVAREZ, 15)).toContainText("30.0%");
  await expect(him(ALVAREZ, 16)).toContainText("—");
  await expect(marks(ALVAREZ)).toHaveCount(1); // only week 15 has a number
  await expect(him(DUNN, 15)).toContainText("0.0%");
  await expect(marks(DUNN)).toHaveCount(1); // a real zero is a point on the line
  await expect(page.getByTestId("research-week-shown")).toHaveText("Week 15"); // not the empty week in play
  // his last 3 games can sit in any week: only weeks with a number, and no reason that may be wrong
  await page.goto(url([ALVAREZ, DUNN], "&window=last3&plot=week&metric=target_share"));
  await expect(page.getByTestId("research-week")).toHaveCount(2);
  await noSideways(page);
});

test("the picks stay when the weeks, the position or the scoring change", async ({ page, context }) => {
  const asked = await serve(context);
  await page.goto(url([ALVAREZ, BAKER, COLE], "&plot=points"));
  await page.getByTestId("research-filters-toggle").click();
  await expect(page.getByTestId("research-chart-row")).toHaveCount(3);
  await page.getByTestId("research-position").selectOption("RB");
  await expect(page.getByTestId("research-missing")).toContainText("3 players have no numbers here");
  await expect(page.getByTestId("research-chip").first()).toContainText("Alvarez III"); // still named
  await page.getByTestId("research-position").selectOption("ALL");
  await expect(page.getByTestId("research-chart-row")).toHaveCount(3);
  await page.getByTestId("research-scoring").selectOption("ref:half");
  await expect(chart(page, ALVAREZ).getByTestId("research-value-b")).toHaveText("19.0");
  await expect(page.getByTestId("research-context")).toContainText("Half PPR");
  expect(asked.at(-1)).toContain("league=ref%3Ahalf");
});

test("a private league: its own scoring is asked, its name stays off the graphic, no link; public scoring copies one", async ({ page, context }, info) => {
  const asked = await serve(context);
  await page.goto(url([ALVAREZ, BAKER], "&window=last3w&plot=points", DYNASTY));
  await expect(page.getByTestId("research-chart-row")).toHaveCount(2);
  expect(asked[0]).toContain(`league=${DYNASTY}`);
  await expect(page.getByTestId("research-context")).toContainText("My league's scoring");
  await expect(page.getByTestId("research-context")).toContainText("week 16 not complete");
  await expect(page.getByTestId("research-copy")).toBeDisabled();
  await expect(page.getByTestId("research-private")).toBeVisible();
  await page.getByTestId("research-filters-toggle").click();
  await page.getByTestId("research-scoring").selectOption("ref:ppr");
  await expect(page.getByTestId("research-chart-row")).toHaveCount(2);
  await page.evaluate(() => Object.defineProperty(navigator, "clipboard", { value: { writeText: (t: string) => ((window as unknown as { copied: string }).copied = t) } }));
  await page.getByTestId("research-copy").click();
  await expect(page.getByTestId("research-said")).toContainText("Link copied");
  const copied = await page.evaluate(() => (window as unknown as { copied: string }).copied);
  expect(copied).not.toContain(DYNASTY);
  const q = new URL(copied).searchParams;
  expect(Object.fromEntries(q)).toMatchObject({ mode: "research", league: "ref:ppr", window: "weeks", weeks: "14-16", season: "2026", a: id(ALVAREZ), b: id(BAKER) });
  for (const [button, ext] of [["research-png", "png"], ["research-csv", "csv"]]) {
    const [d] = await Promise.all([page.waitForEvent("download"), page.getByTestId(button).click()]);
    const bytes = readFileSync(await d.path());
    expect(d.suggestedFilename()).toMatch(new RegExp(`\\.${ext}$`));
    if (ext === "png") expect([bytes.subarray(1, 4).toString(), bytes.readUInt32BE(16)]).toEqual(["PNG", 1440]);
    else expect(bytes.toString()).toContain(`"Bo Alvarez III","${id(ALVAREZ)}"`);
  }
  void info;
});

test("older links open start / sit; the switch carries the players both ways and Back returns", async ({ page, context }) => {
  await serve(context);
  const [WALKER, STBROWN] = ["00-0038134", "00-0036963"];
  await page.goto(`/compare?league=${DYNASTY}&team=12&a=${STBROWN}&b=${WALKER}`);
  await expect(page.getByTestId("compare")).toBeVisible();
  await expect(page.getByTestId("compare-mode-start")).toHaveAttribute("aria-current", "page");
  await page.getByTestId("compare-mode-research").click();
  await expect(page.getByTestId("compare-research")).toBeVisible();
  await expect(page).toHaveURL(new RegExp(`league=${DYNASTY}&team=12&a=${STBROWN}&b=${WALKER}&mode=research`));
  await page.getByTestId("compare-mode-start").click();
  await expect(page.getByTestId("compare-now-a")).toContainText("Amon-Ra St. Brown");
  await page.goBack();
  await expect(page.getByTestId("compare-research")).toBeVisible();
});

test("the switch keeps every research choice; weeks not played yet are not named", async ({ page, context }) => {
  await serve(context);
  await page.goto(url([ALVAREZ, BAKER], "&sc=ref:half&window=weeks&weeks=14-18&plot=metric&metric=target_share&min_games=3"));
  await expect(page.getByTestId("research-context")).toContainText("Half PPR · Weeks 14–16");
  await page.getByTestId("compare-mode-research").click(); // the tab already on
  await page.getByTestId("compare-mode-start").click();
  await page.getByTestId("compare-mode-research").click();
  await expect(page.getByTestId("research-context")).toContainText("Half PPR · Weeks 14–16");
  await expect(page.getByTestId("research-filters-line")).toContainText("3+ games");
  await expect(page.getByTestId("research-title")).toHaveText("Target share");
});

test("a late start / sit answer never writes players into the research view", async ({ page, context }) => {
  await serve(context);
  let release = () => {};
  const held = new Promise<void>((r) => (release = r));
  await context.route(/\/api\/my-week/, async (r) => {
    await held;
    await r.fallback();
  });
  await page.goto(`/compare?league=${DYNASTY}&team=12&mode=start`);
  await expect(page.getByTestId("compare")).toBeVisible();
  await page.getByTestId("compare-mode-research").click();
  await expect(page.getByTestId("research-empty")).toBeVisible();
  const answered = page.waitForResponse(/\/api\/my-week/);
  release();
  await answered;
  await page.waitForTimeout(300);
  expect(new URL(page.url()).searchParams.get("a")).toBeNull();
  await expect(page.getByTestId("research-chip")).toHaveCount(0);
});

test("by week asks for the picks' own position only when the stat is one of that position's", async ({ page, context }) => {
  const asked = await serve(context);
  await page.goto(url([ALVAREZ, BAKER], "&plot=week&metric=target_share").replace("position=WR", "position=ALL"));
  await expect(page.getByTestId("research-weeks")).toBeVisible();
  expect(asked.at(-1)).toContain("position=WR");
  await page.getByTestId("research-metric").selectOption("carry_share"); // the made-up catalogue: running backs only
  await expect(page.getByTestId("research-title")).toContainText("Carry share");
  await expect.poll(() => asked.at(-1)).toMatch(/position=ALL.*by=carry_share/);
});

for (const width of [320, 375, 430]) {
  test(`research at ${width} px: four names whole, only the table scrolls sideways`, async ({ page, context }) => {
    test.skip(test.info().project.name !== "phone", "phone widths");
    await page.setViewportSize({ width, height: 844 });
    await serve(context);
    await page.goto(url([ALVAREZ, BAKER, COLE, DUNN], "&window=weeks&weeks=13-15&vs=1-12&plot=metric"));
    await expect(page.getByTestId("research-chart-row")).toHaveCount(4);
    await expect(page.getByTestId("research-table").locator("thead")).toContainText("Alvarez III");
    await noSideways(page);
    for (const t of ["research-png", "research-csv", "research-filters-toggle"]) expect((await page.getByTestId(t).boundingBox())!.height).toBeGreaterThanOrEqual(40);
  });
}
