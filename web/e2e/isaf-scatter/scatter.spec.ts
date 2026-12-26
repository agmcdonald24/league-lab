// Compare's scatterplot on a made-up pool (no API). What must hold: it opens with nobody picked; the reference group is
// picked before a missing stat removes anyone (no backfill); pins, "highlighted only" and roster scope change what is
// drawn, never the scales, lines or counts; typed minimums outlive a change of weeks; a private league never reaches
// a file or a link; the page never scrolls sideways; a picture that fails leaves a mark.
import { expect, test, type BrowserContext, type Page } from "@playwright/test";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import type { StatsColumn, StatsFrame, StatsRow } from "../../src/lib/api";
import { DYNASTY, serveFixtures } from "../fixtures";

const SHOTS = process.env.ISAF_SCATTER_SHOTS ?? join(import.meta.dirname, "..", ".out");
const ALL = ["QB", "RB", "WR", "TE"];
const col = (id: string, label: string, format: string, positions = ALL, more: Partial<StatsColumn> = {}) =>
  ({ id, label, short: label, kind: "rate", format, per_game: false, definition: `${label}, defined.`, numerator: null, denominator: null, aggregation: null, source: "test feed", status: "present", available: true, reason: null, positions, ...more }) as StatsColumn;
const CATALOGUE = [
  col("games", "Games played", "int"),
  col("points", "Fantasy points", "pts", ALL, { per_game: true, kind: "count", group: "Games and points", source: "this league's scoring over nflverse weekly player stats" }),
  col("expected_points_per_game", "Expected fantasy points per game", "pts", ALL, { group: "Expected points" }),
  col("targets", "Targets", "int", ["RB", "WR", "TE"], { per_game: true, kind: "count", group: "Receiving" }),
  col("target_share", "Target share", "pct", ["RB", "WR", "TE"], { kind: "share", group: "Receiving" }),
  col("separation", "Average separation (yards)", "dec1", ["WR", "TE"], { group: "Next Gen Stats", coverage: "Next Gen Stats weeks 1–14" }),
  col("epa_per_carry", "EPA per carry", "dec2", ["RB"], { group: "Efficiency", ...({ minimum: { field: "carries", n: 20 } } as object) }),
  col("rushing_success_rate", "Rushing success rate", "pct", ["RB"], { group: "Efficiency" }),
  col("drop_rate", "Drops per target", "pct", ["WR"], { group: "Advanced (PFR)" }), // the same for everyone: never a preset
];
// the last completed season has who was on the field; the one in play does not; nobody splits separation by coverage
const ROUTES = [["route_participation", "Route participation (estimate)", "pct"], ["tprr_proxy", "Targets per route run (estimate)", "pct"], ["yprr_man", "Yards per route, man (estimate)", "dec2"], ["yprr_zone", "Yards per route, zone (estimate)", "dec2"]].map(([id, label, format]) =>
  col(id, label, format, ["RB", "WR", "TE"], { group: "Snaps and routes", kind: id === "route_participation" ? "share" : "rate", ...({ minimum: id.startsWith("yprr") ? { field: `${id.slice(5)}_routes`, n: 50 } : undefined } as object) }),
); // prettier-ignore
const SEP_MAN = col("separation_man", "Separation against man coverage", "dec1", ["WR", "TE"], { group: "Next Gen Stats", status: "unavailable", available: false, reason: "One separation number a week, man and zone together." });
const seasonOf = (q: URLSearchParams) => Number(q.get("season") ?? 2026);
const catalogueOf = (s: number) => [...CATALOGUE, ...ROUTES.map((c) => (s === 2026 ? { ...c, available: false, reason: "Published after the season." } : c)), SEP_MAN];
const NFL = "https://static.www.nfl.com/image/upload/f_auto,q_auto/league/";
const gid = (n: number) => `00-00000${String(n).padStart(2, "0")}`;
// 16 receivers: number n scores n, and is expected to score (n + 4) / 2, so actual = 2 × expected − 4 exactly
const WRS = Array.from({ length: 16 }, (_, i) => {
  const n = i + 1;
  return {
    gsis_id: gid(n), player_name: `Player Number${n}`, position: "WR", team: n <= 5 ? "MIN" : "SEA", headshot_url: `${NFL}${n === 16 ? "broken" : `p${n}`}`, games: 6, games_with_expected: 6,
    points: n * 6, points_per_game: n, expected_points_per_game: (n + 4) / 2, targets: 20 + n, targets_per_game: (20 + n) / 6, receptions: n, carries: 0, target_share: n / 100, separation: n === 15 ? null : 2 + ((n * 7) % 5) / 10,
    ngs_targets: n === 14 ? 6 : 30, drop_rate: 0, rostered_by_roster_id: n % 4 === 0 ? 12 : n % 4 === 1 ? null : 3,
  } as unknown as StatsRow;
}); // prettier-ignore
WRS[14] = { ...WRS[14], team: "=SUM(A1)" } as StatsRow;
const BENCH = { ...WRS[0], gsis_id: gid(40), player_name: "Bench Warmer", games: 6, targets: 3 } as StatsRow; // under the volume minimum
const HURT = { ...WRS[0], gsis_id: gid(41), player_name: "Hurt Early", games: 2, games_with_expected: 2, targets: 40 } as StatsRow; // under the games minimum
const RBS = Array.from({ length: 6 }, (_, i) => ({ ...WRS[i], gsis_id: gid(60 + i), player_name: `Back ${"ABCDEF"[i]}`, position: "RB", carries: i ? 60 : 45, epa_per_carry: -0.1 + i / 20, rushing_success_rate: i === 2 ? 0 : 0.3 + i / 50 }) as unknown as StatsRow);
const POOL = [...WRS, BENCH, HURT, ...RBS];

function frame(q: URLSearchParams): Partial<StatsFrame> & Record<string, unknown> {
  const weeks = (q.get("weeks") ?? (q.get("window") === "season" ? "1-16" : "14-16")).split("-").map(Number) as [number, number];
  const open = q.get("league")!.startsWith("ref:");
  let players = POOL.filter((p) => p.position === q.get("position"));
  if (weeks[0] === 16) players = [];
  if (open) players = players.map(({ rostered_by_roster_id: _, ...p }) => (void _, p as unknown as StatsRow));
  if (q.get("league") === "ref:half") players = players.map((p) => ({ ...p, points_per_game: (p.points_per_game ?? 0) - 1 }) as StatsRow);
  const season = seasonOf(q);
  if (season < 2026) players = players.map((p, i) => ({ ...p, route_participation: 0.5 + i / 100, tprr_proxy: 0.1 + i / 100, routes_proxy: 200, yprr_man: i === 3 ? null : 1 + i / 10, yprr_zone: 2 - i / 20, man_routes: i === 5 ? 12 : 80, zone_routes: 200 }) as unknown as StatsRow);
  return {
    league_id: q.get("league")!, season, league_season: 2026, week: 16, positions: [], total: players.length, players, catalogue: catalogueOf(season), presets: [], howto: "",
    window: { key: "weeks", basis: "weeks", weeks, through_week: 16, label: "" } as StatsFrame["window"],
  }; // prettier-ignore
}
const PIXEL = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==", "base64");
async function serve(context: BrowserContext, cors = true): Promise<string[]> {
  const asked: string[] = [];
  await serveFixtures(context);
  await context.route(/\/api\/players\?.*window=/, (r) => {
    const u = new URL(r.request().url());
    asked.push(u.search);
    return r.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(frame(u.searchParams)) });
  });
  await context.route(/static\.www\.nfl\.com/, (r) =>
    r.request().url().includes("broken") ? r.fulfill({ status: 404 }) : r.fulfill({ body: PIXEL, contentType: "image/png", headers: cors ? { "access-control-allow-origin": "*" } : {} }),
  );
  return asked;
}
const url = (extra = "", league = "ref:ppr") => `/compare?league=${encodeURIComponent(league)}&mode=research&view=scatter&position=WR&window=weeks&weeks=10-15${extra}`;
const mark = (page: Page, n: number) => page.locator(`[data-testid=scatter-mark][data-gsis="${gid(n)}"]`);
const at = async (page: Page, n: number) => [await mark(page, n).getAttribute("data-x"), await mark(page, n).getAttribute("data-y")];
async function noSideways(page: Page) {
  const { sw, iw } = await page.evaluate(() => ({ sw: document.documentElement.scrollWidth, iw: window.innerWidth }));
  expect(sw, "page wider than the screen").toBeLessThanOrEqual(iw);
}
async function filters(page: Page) {
  await page.getByTestId("scatter-filters").click();
  await expect(page.getByTestId("scatter-filter-panel")).toBeVisible();
}
async function saved(page: Page, id: string): Promise<{ name: string; body: Buffer }> {
  const [file] = await Promise.all([page.waitForEvent("download"), page.getByTestId(id).click()]);
  return { name: file.suggestedFilename(), body: readFileSync((await file.path())!) };
}

test("the pure pieces: the group before the gaps, ties, the fit, minimums, presets, the Stats hand-off", async () => {
  test.skip(test.info().project.name !== "desktop", "pure code: once is enough");
  const S = await import("../../src/lib/scatter");
  const wr = frame(new URLSearchParams("league=ref:ppr&position=WR&weeks=10-15")) as unknown as StatsFrame;
  const pool = wr.players;
  const c = { x: "expected_points_per_game", y: "points_per_game", games: 4, floors: [{ key: "targets", n: 20 }], nfl: "", ref: "mean" as const, rank: "ppg" as const };
  const f = S.fieldOf(pool, c);
  expect(f.points).toHaveLength(16);
  expect([f.fit!.slope, f.fit!.b, f.fit!.r2].map((v) => Number(v.toFixed(9)))).toEqual([2, -4, 1]);
  expect(f.guide).toMatchObject({ x: 6.25, y: 8.5 });
  expect(S.fieldOf(pool, { ...c, ref: "median" }).guide).toMatchObject({ x: 6.25, y: 8.5 });
  expect(S.fieldOf(pool, { ...c, ref: "top10" }).guide!.y).toBe(11.5);
  // number 15 has no separation: he stays in the top 12 and nobody takes his place in the mean
  const gap = S.fieldOf(pool, { ...c, ref: "top12", x: "separation" });
  expect(gap.missing).toBe(1);
  expect(gap.guide!.cohort).toMatchObject({ plotted: 11, last: 5 });
  expect(gap.guide!.cohort!.members).toHaveLength(12);
  expect(gap.guide!.y).toBeCloseTo((12 * 10.5 - 15) / 11, 9);
  expect(S.guideWords({ ...c, ref: "top12" }, gap.guide)).toContain("(11 of 12 plotted)");
  // a tie on the last place keeps both
  const tied = pool.map((p) => (p.gsis_id === gid(4) ? { ...p, points_per_game: 5 } : p)) as StatsRow[];
  expect(S.fieldOf(tied, { ...c, ref: "top12" }).guide!.cohort).toMatchObject({ tie: true, plotted: 13 });
  expect(S.fieldOf(pool, { ...c, ref: "top12", nfl: "MIN" }).guide).toBeNull();
  // partial expected points are unknown, zeros and negatives are values
  expect(S.fieldOf([{ ...pool[0], games_with_expected: 5 } as StatsRow], c).points).toHaveLength(0);
  expect(S.fieldOf(RBS, { ...c, x: "rushing_success_rate", y: "epa_per_carry" }).points.map((q) => q.x)).toContain(0);
  // one point, no point, a constant, four points
  expect(S.fieldOf(pool.slice(0, 1), { ...c, floors: [] }).fit).toBeNull();
  expect(S.fieldOf([], c)).toMatchObject({ guide: null, fit: null, points: [] });
  expect(S.fitOf(Array.from({ length: 9 }, (_, i) => ({ x: 0.1 + 0.2, y: i })))).toBeNull();
  expect(S.fitOf([1, 2, 3, 4].map((i) => ({ x: i, y: i })))).toBeNull();
  expect([S.autoMinimums("WR", 6, false), S.autoMinimums("RB", 6, false), S.autoMinimums("RB", 3, false)]).toEqual([
    { games: 4, floors: [{ key: "targets", n: 25 }] },
    { games: 4, floors: [{ key: "carries", n: 40 }] },
    { games: 2, floors: [{ key: "carries", n: 20 }] },
  ]);
  expect(S.parseFloors("targets:25,evil:3,touches:x,carries:10,targets:9")).toEqual([{ key: "targets", n: 25 }, { key: "carries", n: 10 }]);
  expect([S.parseFloors(null), S.parseFloors("none"), S.floorsParam([])]).toEqual([null, [], "none"]);
  expect(S.volume(RBS[0], "opportunities")).toBe(45 + 21);
  expect(S.volume({ position: "WR" } as StatsRow, "opportunities")).toBeNull();
  expect(S.excluded(BENCH, c)).toBe("3 targets, minimum 20");
  expect(S.excluded(HURT, c)).toBe("2 games, minimum 4");
  const axes = S.axesOf(wr, "WR");
  expect(axes.has("epa_per_carry")).toBe(false);
  expect(S.presetsFor("WR", axes, pool).map((p) => p.id)).toEqual(["scoring", "separation"]);
  expect([S.equalPair("points_per_game", "expected_points_per_game"), S.equalPair("points_per_game", "target_share")]).toEqual(["actual = expected", null]);
  expect(S.equalPair("yprr_zone", "yprr_man")).toBe("the same against man and zone");
  expect(S.coverageWarning(axes.get("separation")!, axes.get("target_share")!, 15)).toContain("stops at week 14");
  expect(S.coverageWarning(axes.get("points_per_game")!, axes.get("target_share")!, 15)).toBeNull();
  const href = S.fromStats(new URLSearchParams("window=weeks&weeks=3-9&who=mine&nfl=SEA&sit=close&sel=1,2&view=full&mode=total"), { position: "WRTE", league: "L", team: 4, minGames: 2, minOpp: 20 });
  expect(Object.fromEntries(new URL(href, "http://x").searchParams)).toEqual({ mode: "research", view: "scatter", league: "L", position: "WRTE", team: "4", window: "weeks", weeks: "3-9", sit: "close", nfl: "SEA", who: "mine", min_games: "2", mins: "opportunities:20", a: "1", b: "2" });
});

test("the layout: same scales whoever is shown, area is volume, pins that overlap keep their points", async () => {
  test.skip(test.info().project.name !== "desktop", "pure code: once is enough");
  const { sceneOf, under } = await import("../../src/lib/scatterScene");
  const S = await import("../../src/lib/scatter");
  const axes = S.axesOf(frame(new URLSearchParams("league=ref:ppr&position=WR")) as unknown as StatsFrame, "WR");
  const [x, y] = [axes.get("expected_points_per_game")!, axes.get("points_per_game")!];
  const twin = { p: { ...WRS[7], gsis_id: gid(50) }, x: 6, y: 8 };
  const points = [...WRS.map((p) => ({ p, x: p.expected_points_per_game as number, y: p.points_per_game! })), twin];
  const base = { points, shown: new Set(points.map((q) => q.p.gsis_id)), pins: [gid(8), gid(50)], mine: new Set<string>(), thin: () => false, x, y, guide: null, line: null, marks: "spotlight" as const, labels: "smart" as const, corners: null, names: new Map(), teams: new Map(), size: (q: { p: StatsRow }) => q.p.targets as number, bad: new Set<string>(), width: 900, height: 500 };
  const all = sceneOf(base)!;
  const few = sceneOf({ ...base, shown: new Set(base.pins) })!;
  const find = (s: typeof all, id: string) => s.marks.find((m) => m.id === id)!;
  expect([find(few, gid(8)).x, find(few, gid(8)).y]).toEqual([find(all, gid(8)).x, find(all, gid(8)).y]);
  expect(few.xt).toEqual(all.xt);
  const [a, b] = [find(all, gid(8)), find(all, gid(50))];
  expect([b.x, b.y]).toEqual([a.x, a.y]); // the same coordinate…
  expect(Math.hypot(a.face!.x - b.face!.x, a.face!.y - b.face!.y)).toBeGreaterThan(a.face!.r + b.face!.r); // …two photos side by side
  expect(under(all, a.x, a.y, 5).length).toBeGreaterThan(1);
  const area = sceneOf({ ...base, marks: "bubbles", size: (q) => (q.p.gsis_id === gid(1) ? 25 : 100) })!;
  expect(find(area, gid(2)).r / find(area, gid(1)).r).toBeCloseTo(2, 6);
  expect(sceneOf({ ...base, points: [], shown: new Set() })).toBeNull();
  const one = sceneOf({ ...base, points: points.slice(0, 1) })!;
  expect(one.marks.every((m) => Number.isFinite(m.x) && Number.isFinite(m.y))).toBe(true);
  const zero = sceneOf({ ...base, points: points.map((q) => ({ ...q, x: 0, y: 0 })) })!;
  expect(zero.marks.every((m) => Number.isFinite(m.x) && Number.isFinite(m.y))).toBe(true);
});

test("opens on the whole position with nobody picked; a pin changes emphasis only; Back leaves the chart", async ({ page, context }, info) => {
  const asked = await serve(context);
  await page.goto("/compare?league=ref:ppr&window=weeks&weeks=10-15");
  await expect(page.getByTestId("research-empty")).toBeVisible();
  await page.getByTestId("compare-mode-scatter").click();
  await expect(page).toHaveURL(/view=scatter/);
  await page.goto(url("&mins=targets:20&ref=top12"));
  await expect(page.getByTestId("scatter-mark")).toHaveCount(16);
  await expect(page.getByTestId("scatter-chip")).toHaveCount(0);
  await expect(page.getByTestId("scatter-title")).toHaveText("Points per game vs. expected points per game");
  await expect(page.getByTestId("scatter-who-counts")).toContainText("4+ games · 20+ targets · 16 plotted of 18");
  await expect(page.getByTestId("scatter-guide-words")).toContainText("Top 12 by points per game, mean: X 7.3, Y 10.5");
  await expect(page.getByTestId("scatter-line")).toHaveCount(1);
  // the picture that fails leaves the mark, in every browser
  await expect(mark(page, 16).getByTestId("scatter-photo")).toHaveCount(0);
  const before = await at(page, 9);
  const words = await page.getByTestId("scatter-guide-words").innerText();
  await page.getByTestId("scatter-find").fill("number9");
  await page.getByTestId("scatter-hits").getByRole("button").click();
  await expect(page).toHaveURL(new RegExp(`a=${gid(9)}`));
  await expect(mark(page, 9)).toHaveAttribute("data-pin", "0");
  await expect(page.getByTestId("scatter-detail-name")).toHaveText("Player Number9");
  await expect(page.getByTestId("scatter-gap")).toContainText("+2.5");
  await page.getByTestId("scatter-only").check();
  await expect(page.getByTestId("scatter-mark")).toHaveCount(1);
  expect(await at(page, 9)).toEqual(before);
  expect(await page.getByTestId("scatter-guide-words").innerText()).toBe(words);
  await page.getByTestId("scatter-clear").click();
  await expect(page.getByTestId("scatter-mark")).toHaveCount(16);
  await noSideways(page);
  await page.screenshot({ path: join(SHOTS, `isaf-scatter-${info.project.name}.png`), fullPage: true });
  await page.goBack();
  await page.goBack();
  await expect(page.getByTestId("research-empty")).toBeVisible();
  expect(asked.every((q) => !q.includes("by="))).toBe(true);
});

test("every photo fails: dots, no script error, and the file still saves", async ({ page, context }) => {
  await serve(context);
  await context.route(/static\.www\.nfl\.com/, (r) => r.abort());
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.goto(url(`&mins=targets:20&a=${gid(9)}`));
  await expect(page.getByTestId("scatter-mark")).toHaveCount(16);
  await expect(page.getByTestId("scatter-photo")).toHaveCount(0);
  expect((await saved(page, "scatter-png")).body.length).toBeGreaterThan(20_000);
  expect(errors).toEqual([]);
});

test("tap a player, open his card, Back; an excluded player is found with the reason; the table does it all from a keyboard", async ({ page, context }) => {
  await serve(context);
  await page.goto(url("&mins=targets:20&labels=off&marks=bubbles"));
  await expect(page.getByTestId("scatter-size-key")).toContainText("targets");
  const svg = (await page.getByTestId("scatter-svg").boundingBox())!;
  const [x, y] = (await at(page, 16)).map(Number);
  await page.mouse.click(svg.x + x, svg.y + y);
  await expect(page.getByTestId("scatter-detail-name")).toHaveText("Player Number16");
  await page.getByTestId("scatter-open").click();
  await expect(page).toHaveURL(new RegExp(`pane=${gid(16)}`));
  await page.goBack();
  await expect(page).not.toHaveURL(/pane=/);
  await expect(page.getByTestId("scatter-mark")).toHaveCount(16);
  await page.getByTestId("scatter-find").fill("bench");
  await expect(page.getByTestId("scatter-hits")).toContainText("Not plotted: 3 targets, minimum 20");
  await page.getByTestId("scatter-hits").getByRole("button").click();
  await expect(page.getByTestId("scatter-chip")).toContainText("Not plotted: 3 targets, minimum 20");
  await page.getByTestId("scatter-table-find").fill("number12");
  await expect(page.getByTestId("scatter-row")).toHaveCount(1);
  await page.getByRole("button", { name: "Highlight Player Number12" }).press("Enter");
  await expect(mark(page, 12)).toHaveAttribute("data-pin", "1");
});

test("axes: search, swap (the diagonal stays), a preset, a stat this position does not have", async ({ page, context }) => {
  await serve(context);
  await page.goto(url("&mins=targets:20"));
  await page.getByTestId("scatter-swap").click();
  await expect(page).toHaveURL(/x=points_per_game&y=expected_points_per_game/);
  await expect(page.getByTestId("scatter-line")).toHaveCount(1);
  await page.getByTestId("scatter-x").click();
  await page.getByTestId("scatter-axis-find").fill("separ");
  await page.getByTestId("scatter-axis-option").click();
  await expect(page.getByTestId("scatter-x")).toBeFocused();
  await expect(page.getByTestId("scatter-x")).toHaveAttribute("data-metric", "separation");
  await expect(page.getByTestId("scatter-line")).toHaveCount(0);
  await expect(page.getByTestId("scatter-who-counts")).toContainText("15 plotted of 18 · 1 without both numbers");
  await expect(page.getByTestId("scatter-coverage")).toContainText("stops at week 14");
  await expect(page.getByTestId("scatter-thin")).toContainText("1 player");
  await expect(mark(page, 14)).toHaveAttribute("data-thin", "true");
  await expect(page.getByTestId("scatter-preset").locator("option")).toHaveText(["Custom pair", "Actual and expected points", "Separation and targets"]);
  await page.getByTestId("scatter-preset").selectOption("separation");
  await expect(page).toHaveURL(/y=target_share/);
  await page.getByTestId("scatter-position-RB").click();
  await expect(page.getByTestId("scatter-replaced")).toContainText("no numbers for RB");
  await expect(page.getByTestId("scatter-mark")).toHaveCount(6);
});

test("route and coverage stats: this season says why not and leads to the last one; the season stays in the link", async ({ page, context }, info) => {
  await serve(context);
  await page.goto(url("&mins=targets:20"));
  await expect(page.getByTestId("scatter-season")).toHaveValue("2026");
  await expect(page.getByTestId("scatter-season").locator("option")).toHaveText(["2026", "2025", "2024"]);
  await page.getByTestId("scatter-x").click();
  await expect(page.getByTestId("scatter-axis-missing").locator("li")).toHaveCount(5);
  await page.getByTestId("scatter-axis-find").fill("separation against");
  await expect(page.getByTestId("scatter-axis-missing")).toContainText("One separation number a week");
  await expect(page.getByTestId("scatter-axis-past")).toHaveCount(0);
  await page.getByTestId("scatter-axis-find").fill("route, man (");
  await expect(page.getByTestId("scatter-axis-option")).toHaveCount(0);
  await page.getByTestId("scatter-axis-past").click();
  await expect(page).toHaveURL(/season=2025/);
  await expect(page.getByTestId("scatter-season")).toHaveValue("2025");
  await expect(page.getByTestId("scatter-x")).toHaveAttribute("data-metric", "yprr_man");
  await page.getByTestId("scatter-preset").selectOption("man-zone");
  await expect(page.getByTestId("scatter-line")).toHaveCount(1);
  // one had no man play (unknown, not 0); one ran 12 against man: drawn hollow
  await expect(page.getByTestId("scatter-who-counts")).toContainText("1 without both numbers");
  await expect(page.getByTestId("scatter-thin")).toContainText("1 player");
  await page.screenshot({ path: join(SHOTS, `man-zone-${info.project.name}.png`) });
  // back to this season: the pair is not there, and the screen says which stat and where it is
  await page.getByTestId("scatter-season").selectOption("2026");
  await expect(page).not.toHaveURL(/season=/);
  await expect(page.getByTestId("scatter-replaced")).toContainText("Yards per route, man");
  await page.getByTestId("scatter-see-past").click();
  await expect(page.getByTestId("scatter-replaced")).toHaveCount(0);
  await expect(page.getByTestId("scatter-y")).toHaveAttribute("data-metric", "yprr_zone");
});

test("minimums: suggested ones follow the weeks, typed ones stay, reset brings the suggestion back; an empty field says so", async ({ page, context }) => {
  await serve(context);
  await page.goto(url());
  await expect(page.getByTestId("scatter-who-counts")).toContainText("4+ games · 25+ targets");
  await filters(page);
  await page.getByTestId("scatter-min-targets").fill("30");
  await page.getByTestId("scatter-min-targets").blur();
  await page.getByTestId("scatter-min-receptions").fill("12");
  await page.getByTestId("scatter-min-receptions").blur();
  await expect(page).toHaveURL(/mins=targets%3A30%2Creceptions%3A12/);
  await expect(page.getByTestId("scatter-mark")).toHaveCount(5);
  await page.goto(page.url().replace("weeks=10-15", "weeks=13-15"));
  await expect(page.getByTestId("scatter-who-counts")).toContainText("2+ games · 30+ targets · 12+ receptions");
  await filters(page);
  await page.getByTestId("scatter-auto-reset").click();
  await expect(page.getByTestId("scatter-who-counts")).toContainText("2+ games · 15+ targets");
  await page.goto(url("&min_games=18"));
  await expect(page.getByTestId("scatter-empty")).toBeVisible();
  await expect(page.getByTestId("scatter-png")).toBeDisabled();
  await page.getByTestId("scatter-empty").getByRole("button").click();
  await expect(page.getByTestId("scatter-svg")).toBeVisible();
  await page.goto(url("&nfl=MIN&mins=none&ref=top12"));
  await expect(page.getByTestId("scatter-mark")).toHaveCount(7 - 1); // five, and Bench Warmer; Hurt Early has too few games
  await expect(page.getByTestId("scatter-no-ref")).toContainText("Too few ranked players for Top 12");
});

test("typed minimums on another position's count wait for the way back; a strict filter keeps the pair; no blank chart", async ({ page, context }) => {
  await serve(context);
  await page.goto(url(`&mins=receptions:12&a=${gid(16)}&only=1`).replace("position=WR", "position=QB"));
  await expect(page.getByTestId("scatter-no-axes")).toBeVisible(); // no quarterback in this pool
  await page.goto(url(`&mins=carries:50&a=${gid(16)}&only=1`));
  await expect(page.getByTestId("scatter-who-counts")).toContainText("25+ targets"); // a receiver has no carries minimum
  await page.getByTestId("scatter-position-RB").click();
  await expect(page.getByTestId("scatter-who-counts")).toContainText("50+ carries · 5 plotted of 6");
  await expect(page.getByTestId("scatter-none-shown")).toBeVisible();
  await page.getByTestId("scatter-none-shown").getByRole("button").click();
  await expect(page.getByTestId("scatter-mark")).toHaveCount(5);
  await page.goto(url("&mins=targets:500"));
  await expect(page.getByTestId("scatter-title")).toHaveText("Points per game vs. expected points per game");
  await expect(page.getByTestId("scatter-empty")).toBeVisible();
});

test("a private league: roster scope and marks stay on the screen; the CSV and PNG do not carry them; no link", async ({ page, context }) => {
  await serve(context);
  await page.goto(url(`&team=12&mins=targets:20&who=mine&own=1&a=${gid(1)}`, DYNASTY));
  await expect(page.getByTestId("scatter-mark")).toHaveCount(5); // his four, and the pin
  await expect(page.getByTestId("scatter-mine")).toHaveCount(4);
  await expect(page.getByTestId("scatter-who-counts")).toContainText("16 plotted of 18");
  await expect(page.getByTestId("scatter-copy")).toBeDisabled();
  const csv = (await saved(page, "scatter-csv")).body.toString("utf8");
  expect(csv).toContain("My league's scoring");
  expect(csv).not.toContain(DYNASTY);
  expect(csv.split("\r\n")).toHaveLength(19); // the header and all 18, the two below a minimum with the reason
  expect(csv).toContain(`"3 targets, minimum 20"`);
  expect(csv).toContain(`"'=SUM(A1)"`);
  const head = csv.split("\r\n")[0];
  expect(head).not.toMatch(/roster|owner/i);
  const shown = head.slice(1, -1).split(`","`).indexOf("Displayed");
  expect(csv.split("\r\n").filter((r) => r.slice(1, -1).split(`","`)[shown] === "yes")).toHaveLength(16); // not only his
  expect((await saved(page, "scatter-png")).body.subarray(1, 4).toString()).toBe("PNG");
});

test("the link: public scoring, every choice; it reopens the same chart. The PNG saves without the photo host's leave", async ({ page, context }, info) => {
  await serve(context, false);
  await page.addInitScript(() => Object.defineProperty(navigator, "clipboard", { value: { writeText: (t: string) => ((window as unknown as { copied: string }).copied = t) } }));
  await page.goto(url(`&sc=ref:half&team=12&who=mine&own=1&a=${gid(9)}&x=target_share&y=points_per_game&guide=trend&ref=median`, DYNASTY));
  await expect(page.getByTestId("scatter-guide-words")).toContainText("Linear fit: R² 1.00");
  await page.getByTestId("scatter-copy").click();
  const link = await page.evaluate(() => (window as unknown as { copied: string }).copied);
  expect(link).not.toMatch(new RegExp(`${DYNASTY}|team=|who=|own=|sc=`));
  expect(link).toContain("league=ref%3Ahalf");
  const [words, count] = [await page.getByTestId("scatter-guide-words").innerText(), await page.getByTestId("scatter-who-counts").innerText()];
  const png = await saved(page, "scatter-png");
  expect([png.body.readUInt32BE(16), png.body.readUInt32BE(20)]).toEqual([2280, 1540]);
  expect(png.name).toBe("scatter-wr-target-share-vs-points-per-game.png");
  await page.goto(link);
  await expect(page.getByTestId("scatter-guide-words")).toHaveText(words);
  await expect(page.getByTestId("scatter-who-counts")).toHaveText(count);
  await expect(mark(page, 9)).toHaveAttribute("data-pin", "0");
  await expect(page.getByTestId("scatter-context")).toContainText("Half PPR");
  void info;
});

test("from Player Stats: a mixed list asks for the position and keeps the filters", async ({ page, context }) => {
  await serve(context);
  await page.goto("/compare?league=ref:ppr&mode=research&view=scatter&position=WRTE&window=weeks&weeks=10-15&min_games=1&mins=none&nfl=MIN");
  await expect(page.getByTestId("scatter-position-ask")).toBeVisible();
  await page.getByTestId("scatter-position-WR").click();
  await expect(page.getByTestId("scatter-who-counts")).toContainText("1+ game · MIN · 7 plotted of 18");
  await expect(page).toHaveURL(/weeks=10-15/);
});

for (const width of [320, 360, 390, 768, 1280]) {
  test(`${width} px: no sideways scroll, 44 px controls, the chart near the top`, async ({ page, context }) => {
    test.skip(test.info().project.name !== (width < 1000 ? "phone" : "desktop"), "one project each");
    await page.setViewportSize({ width, height: 844 });
    await serve(context);
    await page.goto(url(`&a=${gid(16)}&b=${gid(3)}`));
    await expect(page.getByTestId("scatter-svg")).toBeVisible();
    await noSideways(page);
    for (const id of ["scatter-filters", "scatter-preset", "scatter-ref", "scatter-x", "scatter-swap", "scatter-y", "scatter-png", "scatter-find", "scatter-position-WR"]) expect((await page.getByTestId(id).boundingBox())!.height, id).toBeGreaterThanOrEqual(44);
    if (width <= 390) expect((await page.getByTestId("scatter-svg").boundingBox())!.y).toBeLessThan(680);
    await filters(page);
    await noSideways(page);
  });
}
