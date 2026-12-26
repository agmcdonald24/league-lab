// CMP-2 · Compare · Research with the week-by-week chart in front and a group from the position beside the players, on a
// made-up pool (no API). What must hold: one player is enough; the group is ranked once over the window and is the same
// for every stat and every week; a week counts the players who have a number (a real 0 counts, a bye does not) and says
// how many; the screen, the CSV, the PNG and the link agree; nothing shows a group that cannot be ranked fairly.
import { expect, test, type BrowserContext, type Page } from "@playwright/test";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import type { StatsColumn, StatsRow } from "../../src/lib/api";
import { DYNASTY, serveFixtures } from "../fixtures";

const SHOTS = process.env.ISAF_RESEARCH_SHOTS ?? join(import.meta.dirname, "..", ".out");
const col = (id: string, label: string, format: string, per_game = false) =>
  ({ id, label, short: label, kind: "count", format, per_game, definition: `${label}, defined.`, status: "present", available: true, reason: null, positions: ["RB", "WR"] }) as unknown as StatsColumn;
const CATALOGUE = [
  col("games", "Games played", "int"),
  col("points", "Fantasy points", "pts", true),
  col("expected_points_per_game", "Expected fantasy points per game", "pts"),
  col("points_over_expected", "Points over expected", "pts", true),
  col("targets", "Targets", "int", true),
  col("target_share", "Target share", "pct"),
];
/** Receiver n of 16 scores 30 − n a game, so he is WR n; 12 and 13 are tied at 18. His expected points run the other way. */
const wr = (n: number, o: Partial<StatsRow> = {}) => {
  const ppg = n === 13 ? 18 : 30 - n;
  const x = 5 + n;
  return {
    gsis_id: `00-00001${String(n).padStart(2, "0")}`, player_name: `Rec Eiver${n}`, position: "WR", team: "MIN", games: 5, games_with_expected: 5, points_per_game: ppg, expected_points_per_game: x,
    points_over_expected_per_game: ppg - x, targets: 5 * n, targets_per_game: n, target_share: n / 100, ...o,
  } as unknown as StatsRow; // prettier-ignore
};
const WRS = Array.from({ length: 16 }, (_, i) => wr(i + 1));
WRS[1] = wr(2, { games_with_expected: 4 }); // WR2 by points; his expected points are not complete
const FLASH = wr(17, { player_name: "One Biggame", games: 1, games_with_expected: 1, points_per_game: 40 });
const RBS = Array.from({ length: 12 }, (_, i) => ({ ...wr(i + 1), gsis_id: `00-00002${String(i + 1).padStart(2, "0")}`, player_name: `Run Ner${i + 1}`, position: "RB" }));
const [W1, W2, W3] = WRS;
const W14 = WRS[13];
const id = (p: StatsRow) => p.gsis_id;

type Opts = { zero?: boolean; pool?: StatsRow[] };
function frame(q: URLSearchParams, o: Opts): unknown {
  const weeks = (q.get("weeks") ?? "1-16").split("-").map(Number) as [number, number];
  const byGames = q.get("basis") === "games";
  const by = q.get("by");
  let players = (o.pool ?? [...WRS, FLASH, ...RBS]).filter((p) => q.get("position") === "ALL" || p.position === q.get("position"));
  // one week's own answer: WR3 had his bye in week 10, and everyone's numbers are that week's
  if (weeks[0] === weeks[1]) players = players.filter((p) => !(weeks[0] === 10 && p === W3)).map((p) => ({ ...p, games: 1, games_with_expected: 1, points_per_game: 7, target_share: 0.5 }));
  const list = Array.from({ length: weeks[1] - weeks[0] + 1 }, (_, i) => weeks[0] + i);
  const n = (p: StatsRow) => Number(p.gsis_id.slice(-2));
  // week by week: n in every week; receiver 3 has a bye in week 10; in the week in play only receiver 1 has played
  const at = (p: StatsRow, w: number) => (o.zero ? 0 : (w === 10 && p === W3) || (w === 16 && p !== W1) ? null : by === "target_share" ? n(p) / 100 : by === "points_over_expected" ? 5 - n(p) : n(p));
  const window = { key: q.get("window"), basis: byGames ? "games" : "weeks", ...(byGames ? { n: 3 } : {}), weeks, through_week: 16, label: "" };
  return {
    league_id: q.get("league"), season: 2026, league_season: 2026, week: 16, positions: [], total: players.length, players, catalogue: CATALOGUE, presets: [], howto: "", window, vs: null,
    byweek: by ? { column: by, weeks: list, reasons: {}, trend: {}, values: Object.fromEntries(players.map((p) => [id(p), list.map((w) => at(p, w))])), why: Object.fromEntries(players.map((p) => [id(p), list.map((w) => (at(p, w) === null ? "bye" : null))])) } : null,
  }; // prettier-ignore
}
async function serve(context: BrowserContext, o: Opts = {}): Promise<string[]> {
  const asked: string[] = [];
  await serveFixtures(context);
  await context.route(/\/api\/players\?.*window=/, (r) => {
    const u = new URL(r.request().url());
    asked.push(u.search);
    return r.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(frame(u.searchParams, o)) });
  });
  return asked;
}
const url = (ps: StatsRow[], extra = "", o: { league?: string; position?: string } = {}) =>
  `/compare?league=${encodeURIComponent(o.league ?? "ref:ppr")}&mode=research&position=${o.position ?? "WR"}${ps.map((p, i) => `&${"abcd"[i]}=${id(p)}`).join("")}${extra}`;
const TEN = "&window=weeks&weeks=10-15&min_games=4";
const group = (page: Page, week: number) => page.getByTestId("research-weeks-group").locator(`[data-week="${week}"]`);
const inGroup = (page: Page, stat: string) => page.locator(`[data-testid=research-row][data-metric=${stat}]`).getByTestId("research-group-value");
const read = (page: Page, line: string) => page.getByTestId("research-readout").locator(`[data-line="${line}"]`);
async function noSideways(page: Page) {
  const { sw, iw } = await page.evaluate(() => ({ sw: document.documentElement.scrollWidth, iw: window.innerWidth }));
  expect(sw, "page wider than the screen").toBeLessThanOrEqual(iw);
}

test("the pure pieces: who is in the group, the edge, one vote each, the weeks, the scale", async () => {
  test.skip(test.info().project.name !== "desktop", "pure code: once is enough");
  const G = await import("../../src/lib/compareGroup");
  const { measure } = await import("../../src/lib/compareResearch");
  const pool = [...WRS, FLASH, ...RBS];
  const by = (band: Parameters<typeof G.groupOf>[3], key = "points_per_game", min = 4) => G.groupOf(pool, "WR", min, band, (p) => measure(p, key));
  expect(by("tier").members.map((p) => p.gsis_id)).toEqual(WRS.slice(0, 12).map(id)); // no RB, no one-game player
  expect(by("tier")).toMatchObject({ cutoff: 18, count: 16, tied: true }); // 12 and 13 share 18: the id decides
  expect(by("top10")).toMatchObject({ cutoff: 20, tied: false });
  expect([by("edge").members.length, by("edge").members[0].gsis_id]).toEqual([9, id(WRS[7])]);
  expect(by("second").members).toEqual([]); // 16 receivers cannot fill 13–24
  expect(by("off").members).toEqual([]);
  expect(by("tier", "points_per_game", 1).members[0]).toBe(FLASH);
  expect(by("tier", "expected_points_per_game").count).toBe(15); // incomplete expected points cannot be ranked
  expect(G.groupOf([...pool].reverse(), "WR", 4, "tier", (p) => measure(p, "points_per_game")).members.map(id)).toEqual(by("tier").members.map(id));
  expect(G.summary([null, 0, 4, undefined, 1], "median")).toEqual({ v: 1, n: 3 });
  expect(G.summary([0, 4], "mean")).toEqual({ v: 2, n: 2 });
  expect(G.summary([null], "mean")).toEqual({ v: null, n: 0 });
  expect(G.groupCells([3, 4, 5], [[null, 0, null], [6, 4, null]], "mean", String).map((c) => [c.v, c.n])).toEqual([[6, 1], [2, 2], [null, 0]]); // prettier-ignore
  expect([G.bandOf(null), G.bandOf("edge"), G.bandOf("toString")]).toEqual(["tier", "edge", "tier"]);
  const line = (vs: (number | null)[], weeks = vs.map((_, i) => i + 1)) => ({ id: "x", name: "x", slot: 0, cells: vs.map((v, i) => ({ week: weeks[i], v, word: "" })) });
  const plot = (l: ReturnType<typeof line>, pct = false) => G.plotOf([l], pct, { w: 300, h: 200, l: 30, r: 10, t: 10, b: 20 });
  expect(plot(line([-4, 3])).ticks[0]).toBeLessThanOrEqual(-4);
  expect(plot(line([5, 9])).ticks[0]).toBe(0);
  expect(plot(line([0, 0])).y(0)).toBe(180); // all zero: on the floor, not off the chart
  const starts = (l: ReturnType<typeof line>) => plot(l).path(l).match(/M/g)!.length;
  expect([starts(line([1, 2, 3])), starts(line([1, null, 3])), starts(line([1, 2, 3], [1, 2, 5]))]).toEqual([1, 2, 2]); // a gap breaks the line
});

test("one player: the weekly chart comes first, the group under it stays the same whatever is charted", async ({ page, context }, info) => {
  await serve(context);
  await page.goto(url([W14], TEN));
  await expect(page.getByTestId("research-title")).toHaveText("Fantasy points by week");
  await expect(page.getByTestId("research-line")).toHaveCount(2);
  if (info.project.name === "phone") {
    const plot = (await page.getByTestId("research-weeks-plot").boundingBox())!;
    expect(plot.y + 200, "the chart is on the first screen").toBeLessThan(844);
  }
  // full window: 16 − mean(29…18) = 23.5
  await expect(page.getByTestId("research-versus")).toContainText("Rec Eiver14");
  await expect(page.getByTestId("research-versus").locator("dd")).toHaveText(["16.0", "23.5", "−7.5"]);
  const summary = page.getByTestId("research-members").locator("summary");
  await expect(summary).toContainText("Cutoff: 18.0 points per game");
  await summary.click();
  const names = await page.getByTestId("research-members").locator("li").allInnerTexts();
  expect(names).toHaveLength(12);
  await expect(page.getByTestId("research-tied")).toBeVisible();
  // the week he was on a bye, receiver 3 is out of the count: (78 − 3) / 11
  await expect(group(page, 10)).toHaveText("6.811/12");
  await expect(group(page, 11)).toHaveText("6.512/12");
  await page.getByTestId("research-metric").selectOption("target_share");
  await expect(group(page, 11)).toHaveText("6.5%12/12");
  await expect(page.getByTestId("research-versus").locator("dd")).toHaveText(["14.0%", "6.5%", "+7.5 pp"]);
  expect(await page.getByTestId("research-members").locator("li").allInnerTexts()).toEqual(names);
  await noSideways(page);
  await page.screenshot({ path: join(SHOTS, `isaf-research-group-${info.project.name}.png`), fullPage: true });
});

test("rank by, the range and the median: each changes the group; incomplete expected points are left out and counted", async ({ page, context }) => {
  await serve(context);
  await page.goto(url([W14], TEN));
  await expect(inGroup(page, "expected_points_per_game")).toHaveText("11.911 of 12"); // receiver 2 is not complete: mean of 6, 8…17
  await page.getByTestId("research-order").selectOption("expected");
  await expect(page).toHaveURL(/order=expected/);
  await expect(page.getByTestId("research-members").locator("summary")).toContainText("Cutoff: 10.0 expected points per game"); // 21 … 10
  await page.getByTestId("research-order").selectOption("actual");
  await page.getByTestId("research-band").selectOption("edge");
  await expect(page.getByTestId("research-group-head")).toHaveText("WR 8–16 average");
  await expect(page.getByTestId("research-members").locator("li").first()).toContainText("8. Rec Eiver8");
  await page.getByTestId("research-agg").selectOption("median");
  await expect(inGroup(page, "points_per_game")).toHaveText("18.0"); // 22 21 20 19 18 18 16 15 14
  await page.getByTestId("research-band").selectOption("second");
  await expect(page.getByTestId("research-no-group")).toContainText("Only 16 WRs");
  await expect(page.getByTestId("research-group-head")).toHaveCount(0);
  await page.getByTestId("research-band").selectOption("off");
  await expect(page.getByTestId("research-line")).toHaveCount(1);
  await expect(page.getByTestId("research-order")).toHaveCount(0);
});

test("read a week by tap or click, and with the keys; the table shows that week for the same group", async ({ page, context }, info) => {
  const asked = await serve(context);
  await page.goto(url([W14, W3], TEN));
  const plot = page.getByTestId("research-weeks-plot");
  await expect(page.getByTestId("research-week-shown")).toHaveText("Week 15");
  await plot.scrollIntoViewIfNeeded();
  const box = (await plot.boundingBox())!;
  const left = { x: box.x + 50, y: box.y + 100 };
  if (info.project.name === "phone") await page.touchscreen.tap(left.x, left.y);
  else {
    await page.mouse.move(left.x, left.y);
    await expect(page.getByTestId("research-week-shown")).toHaveText("Week 10");
    await page.mouse.move(left.x, box.y - 60);
    await expect(page.getByTestId("research-week-shown")).toHaveText("Week 15"); // a look, not a pick
    await page.mouse.click(left.x, left.y);
    await page.mouse.move(left.x, box.y - 60);
  }
  await expect(page.getByTestId("research-week-shown")).toHaveText("Week 10");
  await expect(read(page, id(W3))).toContainText("Bye");
  await expect(read(page, "group")).toContainText("11 of 12");
  const before = asked.length;
  await page.getByTestId("research-evidence-10").click();
  await expect(inGroup(page, "target_share")).toHaveText("50.0%11 of 12");
  await expect(page.locator(`[data-testid=research-row][data-metric=target_share] [data-gsis="${id(W3)}"]`)).toHaveText("—");
  expect(asked.slice(before)).toHaveLength(1);
  expect(asked.at(-1)).toContain("weeks=10-10");
  await plot.focus();
  await page.keyboard.press("ArrowRight");
  await expect(page.getByTestId("research-week-shown")).toHaveText("Week 11");
  await expect(plot).toHaveAttribute("aria-valuetext", /Week 11: Rec Eiver14 14\.0, Rec Eiver3 3\.0, WR 1–12 average 6\.5 from 12 of 12/);
  expect(asked, "reading another week asks for nothing").toHaveLength(before + 1);
  await page.keyboard.press("End");
  await expect(page.getByTestId("research-week-shown")).toHaveText("Week 15");
  await page.getByTestId("research-evidence-all").click();
  await expect(inGroup(page, "target_share")).toHaveText("6.5%");
});

test("the week in play says so; below zero and all-zero weeks stay on the chart; one week is a point", async ({ page, context }) => {
  await serve(context);
  await page.goto(url([W1, W14], "&window=weeks&weeks=14-16&min_games=4&metric=points_over_expected_per_game"));
  await expect(page.getByTestId("research-week-shown")).toHaveText("Week 16 · not complete");
  await expect(read(page, "group")).toContainText("1 of 12");
  await expect(read(page, id(W14))).toContainText("—");
  await expect(page.locator(`[data-week="15"]`).nth(1)).toHaveText("−9.0");
  const inside = await page.getByTestId("research-weeks-plot").evaluate((el) => {
    const r = el.getBoundingClientRect();
    return [...el.querySelectorAll("[data-testid=research-week-mark]")].every((m) => m.getBoundingClientRect().bottom <= r.bottom - 18 && m.getBoundingClientRect().top >= r.top);
  });
  expect(inside).toBe(true);
  await page.goto(url([W14], "&window=weeks&weeks=12-12"));
  await expect(page.getByTestId("research-line").first().getByTestId("research-week-mark")).toHaveCount(1);
  await context.unroute(/\/api\/players\?.*window=/);
  await serve(context, { zero: true });
  await page.goto(url([W14], `${TEN}&season=2026`));
  await expect(read(page, id(W14))).toContainText("0.0");
  await expect(page.getByTestId("research-line").first().getByTestId("research-week-mark")).toHaveCount(6);
});

test("no group that would mislead: two positions, too few players, one big game, last games played", async ({ page, context }) => {
  await serve(context);
  await page.goto(url([W1, RBS[0]], TEN, { position: "ALL" }));
  await expect(page.getByTestId("research-no-group")).toContainText("do not share a position");
  await expect(page.getByTestId("research-line")).toHaveCount(2);
  await page.goto(url([W1], "&window=weeks&weeks=10-15"));
  await expect(page.getByTestId("research-thin")).toContainText("1 of the 12 played fewer than 4 games");
  await page.getByTestId("research-thin").getByRole("button").click();
  await expect(page.getByTestId("research-thin")).toHaveCount(0);
  await expect(page.getByTestId("research-filters-line")).toContainText("4+ games");
  await page.goto(url([W1], "&window=last3"));
  await expect(page.getByTestId("research-group-games")).toBeVisible();
  await expect(page.getByTestId("research-line")).toHaveCount(1);
  await expect(page.getByTestId("research-group-head")).toBeVisible(); // the table still has it
  await page.getByTestId("research-group-games").getByRole("button").click();
  await expect(page).toHaveURL(/window=last3w/);
  await expect(page.getByTestId("research-line")).toHaveCount(2);
});

test("running backs in a private league: their own group, the league stays out of the files", async ({ page, context }) => {
  const asked = await serve(context);
  await page.goto(url([RBS[2]], TEN, { league: DYNASTY, position: "RB" }));
  await expect(page.getByTestId("research-group-head")).toHaveText("RB 1–12 average");
  await expect(page.getByTestId("research-members")).toContainText("Run Ner12");
  expect(asked.every((a) => a.includes(`league=${DYNASTY}`))).toBe(true);
  await expect(page.getByTestId("research-copy")).toBeDisabled();
  const [d] = await Promise.all([page.waitForEvent("download"), page.getByTestId("research-csv").click()]);
  const csv = readFileSync(await d.path()).toString();
  expect(csv).toContain("My league's scoring");
  expect(csv).not.toContain(DYNASTY);
});

test("the CSV, the PNG and the link hold what the screen shows", async ({ page, context }) => {
  await serve(context);
  await page.addInitScript(() => Object.defineProperty(navigator, "clipboard", { value: { writeText: (t: string) => ((window as unknown as { copied: string }).copied = t) } }));
  await page.goto(url([W14, W3], `${TEN}&metric=target_share&bench=top10&order=expected&agg=median`));
  await expect(page.getByTestId("research-group-head")).toHaveText("WR 1–10 median");
  const [d] = await Promise.all([page.waitForEvent("download"), page.getByTestId("research-csv").click()]);
  const rows = readFileSync(await d.path()).toString().split("\r\n").map((l) => l.slice(1, -1).split('","')); // prettier-ignore
  const at = (name: string) => rows[0].indexOf(name);
  const kind = (k: string) => rows.filter((r) => r[at("Row")] === k);
  expect(new Set(rows.slice(1).map((r) => r[0]))).toEqual(new Set(["Player", "Player week", "Group", "Group week", "Group player"]));
  expect(kind("Group player")).toHaveLength(10);
  expect(kind("Group player")[0][at("Player")]).toBe("Rec Eiver16"); // the most expected points
  expect(kind("Group player")[9][at("Rank in position")]).toBe("10");
  const shown = await page.getByTestId("research-weeks-group").getByTestId("research-week").allInnerTexts();
  expect(kind("Group week").map((r) => `${Number(r[at("Value")]).toFixed(1)}%\n${r[at("Players counted")].replace(" of ", "/")}`)).toEqual(shown.map((s) => s.trim()));
  const share = kind("Group").find((r) => r[at("Metric")] === "Target share")!;
  await expect(page.getByTestId("research-versus").locator("dd").nth(1)).toHaveText(`${Number(share[at("Value")]).toFixed(1)}%`);
  const [img] = await Promise.all([page.waitForEvent("download"), page.getByTestId("research-png").click()]);
  const png = readFileSync(await img.path());
  expect([png.readUInt32BE(16), png.readUInt32BE(20)]).toEqual([1440, 1000]);
  await page.getByTestId("research-copy").click();
  await expect(page.getByTestId("research-said")).toContainText("Link copied");
  const copied = await page.evaluate(() => (window as unknown as { copied: string }).copied);
  const versus = await page.getByTestId("research-versus").innerText();
  await page.goto(copied);
  await expect(page.getByTestId("research-versus")).toBeVisible();
  expect(await page.getByTestId("research-versus").innerText()).toBe(versus);
  // start / sit and back: the choices are still there
  await page.getByTestId("compare-mode-start").click();
  await page.goBack();
  await expect(page.getByTestId("research-group-head")).toHaveText("WR 1–10 median");
});

test("older links keep their stat; a player keeps his colour when another leaves", async ({ page, context }) => {
  await serve(context);
  await page.goto(url([W1, W2, W14], `${TEN}&plot=week`)); // named its chart, not its stat: target share then
  await expect(page.getByTestId("research-title")).toHaveText("Target share by week");
  await page.goto(url([W1, W2, W14], TEN));
  await expect(page.getByTestId("research-title")).toHaveText("Fantasy points by week");
  const color = () => page.locator(`[data-testid=research-line][data-line="${id(W14)}"] path`).first().getAttribute("stroke");
  const was = await color();
  await page.getByTestId("research-chip").first().getByRole("button").click();
  await expect(page.getByTestId("research-line")).toHaveCount(3);
  expect(await color()).toBe(was);
});

for (const [width, zoom] of [[320, 1], [360, 1], [390, 1.3]] as const) {
  test(`four players at ${width} px, text at ${zoom * 100}%: the page never scrolls sideways`, async ({ page, context }) => {
    test.skip(test.info().project.name !== "phone", "phone widths");
    await page.setViewportSize({ width, height: 844 });
    await serve(context, { pool: [...WRS.slice(0, 13), { ...W14, player_name: "Bartholomew Featherstonehaugh-Montgomery III" }, ...WRS.slice(14)] });
    await page.goto(url([W14, W1, W2, W3], `${TEN}&metric=target_share`));
    await page.addStyleTag({ content: `html{font-size:${zoom * 100}%}` });
    await expect(page.getByTestId("research-line")).toHaveCount(5);
    await noSideways(page);
    expect(await page.getByTestId("research-table-scroll").evaluate((e) => e.scrollWidth > e.clientWidth)).toBe(true);
  });
}
