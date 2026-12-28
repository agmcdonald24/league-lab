// UX-1 (docs/UX_OVERHAUL.md): In the Trenches in the redesign, on the made-up week of ../isaf-trenches/slate.ts plus the
// one real answer in docs/trenches/sample-detail.json (JAX at DAL, saved before kickoff). Phone and desktop.
import { expect, test, type BrowserContext, type Page } from "@playwright/test";
import { mkdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import type { TrGame, TrSlate, TrSlateRow } from "../../src/lib/api";
import { DYNASTY, SCRUBS, serveFixtures } from "../fixtures";
import { game, id, LEAD, mine, slate } from "../isaf-trenches/slate";

const SHOTS = process.env.SHOTS_DIR ?? join(import.meta.dirname, "..", ".out");
mkdirSync(SHOTS, { recursive: true });
const sample = JSON.parse(readFileSync(join(import.meta.dirname, "..", "..", "..", "docs", "trenches", "sample-detail.json"), "utf8")) as { slate_row: TrSlateRow; detail: TrGame };
const JAX = sample.detail.game_id;
const TUTEN = "00-0040719";
const RODRIGUEZ = "00-0038611";
const OGBONNIA = "00-0037270";

const ME = `league=${DYNASTY}&team=12`;
const VIEW = "view=everyone&bpos=RB&panel=trenches";
const JAX_QS = `${VIEW}&tw=16&tg=${JAX}&offense=JAX`;

/** The made-up week with the real game in it. Its other side is made up from the same row. */
function week(n: number): TrSlate {
  const s = slate(n);
  if (n !== 16) return s;
  const g = { game_id: JAX, home: "DAL", away: "JAX", kickoff_at: sample.detail.kickoff_at, state: null };
  const back: TrSlateRow = { ...sample.slate_row, offense: "DAL", defense: "JAX", is_home: true, backs: [], back_ids: [], fact: null, changes: [], has_change: false };
  const gone = (t: string) => t === "JAX" || t === "DAL";
  return { ...s, snapshot_id: "snap-16", games: [...s.games.filter((x) => !gone(x.home) && !gone(x.away)), g], rows: [...s.rows.filter((r) => !gone(r.offense) && !gone(r.defense)), sample.slate_row, back] };
}
function detail(gid: string, off: string): TrGame | null {
  if (gid === JAX) {
    const other = game(16, "2026_16_DEN_KC", "KC")!;
    return off === "JAX" ? { ...sample.detail, snapshot_id: "snap-16" } : { ...other, game_id: JAX, offense: "DAL", defense: "JAX", kickoff_at: sample.detail.kickoff_at };
  }
  return game(Number(gid.split("_")[1]), gid, off);
}

interface Opts {
  roster?: { gsis_id: string; slot: "starter" | "bench" | "ir" | "taxi" }[];
  fail?: Set<string>; // a path answers 500 while it is in here
  edit?: (g: TrGame) => TrGame;
  slow?: Record<string, number>; // offense: ms
}
async function api(context: BrowserContext, o: Opts = {}): Promise<string[]> {
  const calls: string[] = [];
  await context.route(/^https?:\/\/(?!localhost)/, (r) => r.abort());
  await serveFixtures(context);
  await context.addInitScript(() => localStorage.setItem("ll.ui2", "next"));
  await context.route(/\/api\/matchups\//, async (r) => {
    const u = new URL(r.request().url());
    if (u.pathname.includes("/evidence/")) return r.fulfill({ status: 404, contentType: "application/json", body: '{"error":"not in this test"}' }); // MX-3's own request: ../isaf-next-evidence
    calls.push(u.pathname + u.search);
    const json = (status: number, body: unknown) => r.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    if (o.fail?.has(u.pathname)) return json(500, { error: "broken" });
    if (u.pathname.endsWith("/trenches")) return json(200, week(Number(u.searchParams.get("week") ?? 16)));
    if (u.pathname.endsWith("/trenches/mine")) return json(200, mine(u.searchParams.get("league")!, "12", o.roster ?? []));
    if (u.pathname.includes("/trenches/")) {
      const off = u.searchParams.get("offense") ?? "";
      const g = detail(decodeURIComponent(u.pathname.split("/").pop()!), off);
      if (o.slow?.[off]) await new Promise((ok) => setTimeout(ok, o.slow![off]));
      return g ? json(200, o.edit ? o.edit(g) : g) : json(404, { error: "no such game" });
    }
    return json(404, { error: "not in this test" });
  });
  return calls;
}
const report = (page: Page) => page.getByTestId("trenches-report");
async function open(page: Page, qs: string) {
  await page.goto(`/matchups?${qs}`);
  await expect(report(page)).toHaveAttribute("data-ready", "yes", { timeout: 30_000 });
}
const param = (page: Page, k: string) => new URL(page.url()).searchParams.get(k);
async function noSideways(page: Page) {
  const wide = await page.getByTestId("trenches-panel").evaluate((m) => {
    const right = Math.min(innerWidth, m.getBoundingClientRect().right) + 1;
    return { doc: document.documentElement.scrollWidth - innerWidth, els: [...m.querySelectorAll("*")].filter((e) => !e.closest(".sr-only") && !e.closest("dialog") && e.getClientRects().length && e.getBoundingClientRect().right > right).map((e) => e.outerHTML.slice(0, 120)) };
  });
  expect(wide.doc).toBeLessThanOrEqual(0);
  expect(wide.els).toEqual([]);
}
/** The week's list: beside the report on a desktop, in its sheet on a phone. */
async function list(page: Page, isMobile: boolean) {
  if (isMobile) await page.getByTestId("game-selector").click();
  return page.getByTestId(isMobile ? "slate-sheet" : "slate-list");
}

test.describe("lib/next/trenches (pure)", () => {
  test.beforeEach(({ isMobile }) => test.skip(isMobile, "once is enough"));

  test("which report opens first, and whose face is on it", async () => {
    const t = await import("../../src/lib/next/trenches");
    const rows = slate(16).rows;
    const m = (...x: [string, "starter" | "bench"][]) => new Map(x);
    expect(t.firstRow(rows, m())?.offense).toBe("DEN"); // the final Thursday game is passed over
    expect(t.firstRow(rows, m([id("GB", "rb1"), "starter"], [id("PHI", "rb2"), "bench"]))?.offense).toBe("PHI"); // a change beats a starter
    expect(t.firstRow(rows, m([id("GB", "rb1"), "bench"]))?.offense).toBe("GB");
    const idle = rows.map((r) => (r.offense === "HOU" ? { ...r, back_ids: ["idle"] } : r)); // HOU has a change too, but he has no work there
    expect(t.firstRow(idle, m(["idle", "starter"], [id("PHI", "rb1"), "bench"]))?.offense).toBe("PHI");
    expect(t.firstRow([], m())).toBeNull();
    const backs = rows.find((r) => r.offense === "PHI")!.backs;
    expect(t.featured(backs, m())?.gsis_id).toBe(id("PHI", "rb1"));
    expect(t.featured(backs, m([id("PHI", "rb2"), "bench"]))?.gsis_id).toBe(id("PHI", "rb2"));
    expect(t.featured(backs, m([id("PHI", "rb2"), "bench"]), id("PHI", "rb1"))?.gsis_id).toBe(id("PHI", "rb1"));
  });
  test("names, marks and local dates", async () => {
    const t = await import("../../src/lib/next/trenches");
    const names = t.fieldNames([["1", "Quinnen Williams"], ["2", "Trent Williams"], ["3", "Cole Van Lanen Jr."], ["4", "Josh Allen"], ["5", "John Allen"]].map(([gsis_id, player_name]) => ({ gsis_id, player_name })));
    expect([...names.values()]).toEqual(["Q. Williams", "T. Williams", "Van Lanen", "Josh Allen", "John Allen"]);
    const q = sample.detail.line.projected[4];
    expect(t.markOf(q.availability, q.change)?.text).toBe("Q"); // a status outranks "back in the five"
    expect(t.markOf(sample.detail.line.projected[0].availability, "moved")?.text).toBe("MOVE");
    expect(t.markOf({ ...q.availability, code: "pending", tone: "unknown", label: "Report pending" })?.text).toBe("?"); // never looks healthy
    expect(t.localStamp("2026-12-27T15:36:25+00:00", "America/Los_Angeles")).toBe("Dec 27, 7:36 AM PST");
    expect(t.localKickoff("2026-12-28T01:20:00+00:00", "America/New_York")).toBe("Sun 8:20 PM");
  });
  test("a scenario moves only its own group's snaps", async () => {
    const t = await import("../../src/lib/next/trenches");
    const x = t.exposure(sample.detail, "interior", { [OGBONNIA]: "out" })!;
    expect([x.base.out, x.now.out, x.now.questionable, x.now.den]).toEqual([39, 147, 0, 658]);
    expect(t.exposure(sample.detail, "edge", { [OGBONNIA]: "out" })!.now.out).toBe(44);
  });
});

test("JAX at DAL: the field, the fractions, the scenario, and a flip that drops it", async ({ page, context, isMobile }) => {
  const calls = await api(context);
  await open(page, `${ME}&${JAX_QS}`);
  await expect(page.getByTestId("matchups-week")).toHaveText(/Week 16/);
  await expect(page.getByTestId("report-title")).toHaveText(/JAX offense\s+at\s+DAL/);
  // five defenders in two groups, the five by spot, the back; the questionable men say so
  await expect(page.getByTestId("field-front").getByTestId("field-man")).toHaveCount(5);
  await expect(page.getByTestId("field-line").getByTestId("field-man").locator("small")).toHaveText(["LT", "LG", "C", "RG", "RT"]);
  await expect(page.getByRole("button", { name: "Otito Ogbonnia, DAL interior, listed NT, questionable" })).toHaveAttribute("data-mark", "Q");
  await expect(page.getByRole("button", { name: "Daniel Faalele, projected at RT, questionable" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Wyatt Milum, projected at LT, moved spots" })).toBeVisible();
  await expect(page.getByTestId("field-back")).toContainText("41 of 118 carries");
  if (isMobile) {
    const y = await page.evaluate(() => ["trenches-report", "takeaway", "line-note", "field"].map((t) => document.querySelector(`[data-testid=${t}]`)!.getBoundingClientRect()).map((r) => [r.top, r.bottom]));
    // MR-1: the read and the line come first; the field is the evidence under them (isaf-matchup-reads)
    expect(y[0][0]).toBeLessThan(360);
    expect(y[1][0]).toBeLessThan(550);
    expect(y[3][0]).toBeGreaterThan(y[2][0]);
  }
  await noSideways(page);
  await page.screenshot({ path: join(SHOTS, `nx-trenches-${isMobile ? "phone" : "desktop"}.png`), fullPage: true });

  // 39 of 658 is out; Ogbonnia's 108 are apart; with him it would be 147, and the edge never moves
  await expect(page.getByTestId("exposure-interior-pct")).toHaveText("6%");
  await expect(page.getByTestId("exposure-interior-of")).toHaveText("39 of 658 recent interior snaps, 4 team games");
  await expect(page.getByTestId("exposure-interior-questionable")).toContainText("108 of 658");
  await expect(page.getByTestId("exposure-edge-of")).toContainText("44 of 498");
  const sw = page.getByRole("switch", { name: /Assume Ogbonnia sits/ });
  await sw.click();
  await expect(sw).toHaveAttribute("aria-checked", "true");
  await expect(page.getByTestId("exposure-interior-pct")).toHaveText("22%");
  await expect(page.getByTestId("exposure-interior-of")).toContainText("147 of 658");
  await expect(page.getByTestId("exposure-scenario")).toContainText("Scenario, not a report");
  await expect(page.getByTestId("exposure-edge-of")).toContainText("44 of 498");
  expect(page.url()).not.toContain(OGBONNIA);
  await page.getByTestId("scenario-reset").click();
  await expect(page.getByTestId("exposure-interior-pct")).toHaveText("6%");
  await sw.click();

  await page.getByTestId("report-flip").click();
  await expect(report(page)).toHaveAttribute("data-offense", "DAL");
  await expect(page.getByTestId("report-flip")).toBeFocused();
  await expect(page.getByTestId("exposure-scenario")).toHaveCount(0);
  await page.goBack();
  await expect(report(page)).toHaveAttribute("data-offense", "JAX");
  await expect(page.getByTestId("exposure-interior-pct")).toHaveText("6%");
  // the week, the two reports, the roster: nothing else from Matchups (index.html still warms the classic board's answer)
  expect([...new Set(calls)].sort()).toEqual([`/api/matchups/trenches/${JAX}?offense=DAL`, `/api/matchups/trenches/${JAX}?offense=JAX`, "/api/matchups/trenches/mine?league=" + DYNASTY + "&team=12", "/api/matchups/trenches?week=16"].sort());
});

test("a man's sheet: his work and his source; Back closes it; only a back has the card", async ({ page, context }) => {
  await api(context);
  await open(page, `${ME}&${JAX_QS}`);
  const og = page.locator(`[data-testid=field-man][data-id="${OGBONNIA}"]`);
  await og.click();
  const sheet = page.getByTestId("man-sheet");
  await expect(sheet).toContainText("Otito Ogbonnia");
  await expect(sheet.getByTestId("man-facts")).toContainText("Questionable");
  await expect(sheet.getByTestId("man-facts")).toContainText("Ankle");
  await expect(sheet.getByTestId("man-facts")).toContainText("Official report");
  await expect(sheet.getByTestId("man-work")).toContainText("108 of 658 interior snaps (16%)");
  await expect(sheet.getByTestId("man-card")).toHaveCount(0);
  await page.goBack();
  await expect(sheet).toBeHidden();
  await expect(og).toBeFocused();
  expect(param(page, "offense")).toBe("JAX");
  await page.getByTestId("field-back").click();
  await sheet.getByTestId("man-card").click();
  await expect.poll(() => param(page, "pane")).toBe(TUTEN);
  await expect(sheet).toBeHidden();
  await page.goBack();
  await expect.poll(() => param(page, "pane")).toBeNull();
  await expect(report(page)).toHaveAttribute("data-offense", "JAX");
});

test("tb marks the back a link was about, though he is second; without it yours, else the leader", async ({ page, context }) => {
  await api(context, { roster: [{ gsis_id: RODRIGUEZ, slot: "bench" }] });
  await open(page, `${ME}&${JAX_QS}&tb=${TUTEN}`);
  await expect(page.getByTestId("field-back")).toHaveAttribute("data-id", TUTEN);
  await open(page, `${ME}&${JAX_QS}`);
  await expect(page.getByTestId("field-back")).toHaveAttribute("data-id", RODRIGUEZ);
  await expect(page.locator("[data-asked=yes]")).toHaveCount(0);
  await open(page, `league=ref:half&${JAX_QS}&tb=${RODRIGUEZ}`);
  await expect(page.getByTestId("field-back")).toHaveAttribute("data-id", RODRIGUEZ);
  await expect(page.locator("[data-asked=yes]")).toHaveAttribute("data-id", RODRIGUEZ);
  await expect(page.locator(`[data-testid=backfield-row][data-id="${TUTEN}"]`)).toContainText("41 of 118 carries, played 2 of 4");
  await open(page, `league=ref:half&${JAX_QS}&tb=00-0041217`); // on the team, no work: said, and nobody stands in as him
  await expect(page.getByTestId("backfield-idle")).toBeVisible();
  await expect(page.locator("[data-asked=yes]")).toHaveCount(0);
});

test("the default is your back with a change, then the one you picked; the address always says it", async ({ page, context, isMobile }) => {
  await api(context, { roster: [{ gsis_id: id("GB", "rb1"), slot: "starter" }, { gsis_id: LEAD, slot: "bench" }] });
  await open(page, ME);
  await expect(report(page)).toHaveAttribute("data-offense", "DEN");
  await expect.poll(() => param(page, "tg")).toBe("2026_16_DEN_KC");
  const box = await list(page, isMobile);
  await box.locator("[data-offense=GB]").click();
  await expect(report(page)).toHaveAttribute("data-offense", "GB");
  await page.goBack();
  await expect(report(page)).toHaveAttribute("data-offense", "DEN");
  await page.goForward();
  await expect(report(page)).toHaveAttribute("data-offense", "GB");
  await open(page, ME); // a fresh entry: the last one picked for this league and week
  await expect(report(page)).toHaveAttribute("data-offense", "GB");
  await open(page, `${ME}&${JAX_QS}`); // an explicit address wins over it
  await expect(report(page)).toHaveAttribute("data-offense", "JAX");
});

test("the list: search, Mine, Changed, one reset; the report stays; a flip clears what hides it", async ({ page, context, isMobile }) => {
  await api(context, { roster: [{ gsis_id: LEAD, slot: "starter" }] });
  await open(page, `${ME}&${VIEW}&tw=16&tg=2026_16_DEN_KC&offense=DEN`);
  const box = await list(page, isMobile);
  const rows = box.getByTestId("slate-row");
  await expect(rows).toHaveCount(30);
  await box.getByTestId("slate-search").fill("buffalo");
  await expect(rows).toHaveCount(2);
  await expect(box.getByTestId("slate-count")).toHaveText("2 of 30");
  await expect(report(page)).toHaveAttribute("data-offense", "DEN");
  await box.getByTestId("slate-search").fill("zzz");
  await expect(box.getByTestId("slate-none")).toBeVisible();
  await box.getByTestId("slate-reset").click();
  await expect(rows).toHaveCount(30);
  await box.getByTestId("slate-mine").click();
  await expect(rows).toHaveCount(1);
  await expect(rows).toContainText("your starter");
  if (isMobile) {
    await box.getByTestId("slate-sheet-close").click();
    await expect(page.getByTestId("selector-count")).toHaveText("1 of 30 games");
  }
  await expect.poll(() => param(page, "tmine")).toBe("1");
  await page.getByTestId("report-flip").click();
  await expect(report(page)).toHaveAttribute("data-offense", "KC");
  await expect(page.getByTestId("trenches-cleared")).toContainText("Mine cleared");
  expect(param(page, "tmine")).toBeNull();
  await page.goBack();
  await expect(report(page)).toHaveAttribute("data-offense", "DEN");
  expect(param(page, "tmine")).toBe("1");
});

test("another week: from the sheet nothing moves until a game is picked; a bye is said", async ({ page, context, isMobile }) => {
  await api(context);
  await open(page, `${ME}&${VIEW}&tw=16&tg=2026_16_DEN_KC&offense=DEN`);
  const box = await list(page, isMobile);
  await box.getByTestId("slate-week").selectOption("15");
  if (isMobile) {
    await expect(box.locator("[data-key='2026_15_DEN_LV|DEN']")).toBeVisible();
    expect(param(page, "tw")).toBe("16");
    await box.locator("[data-key='2026_15_DEN_LV|DEN']").click();
  }
  await expect(report(page)).toHaveAttribute("data-game", "2026_15_DEN_LV");
  expect(param(page, "tw")).toBe("15");
  await expect(page.getByTestId("report-basis")).toContainText("Rebuilt after the game");
  await page.goBack();
  await expect(report(page)).toHaveAttribute("data-game", "2026_16_DEN_KC");
  await open(page, `${ME}&${VIEW}&tw=14&offense=DEN`);
  await expect(page.getByTestId("trenches-no-game")).toContainText("DEN has no game in week 14");
});

test("uncertain spots, a pending report, unknown work: said, never drawn as healthy or 0", async ({ page, context }) => {
  await api(context);
  await open(page, `${ME}&${VIEW}&tw=16&tg=2026_16_BUF_MIA&offense=BUF`);
  await expect(page.getByTestId("field-line")).toHaveAttribute("data-kind", "leaders");
  await expect(page.getByTestId("field-line")).toContainText("Recent snap leaders");
  await expect(page.getByTestId("field-line").locator("small")).toHaveCount(0);
  await expect(page.getByTestId("report-warnings")).toContainText("injury report not published yet");
  await expect(page.getByTestId("exposure-interior-missing")).toContainText("Unavailable");
  await expect(page.getByTestId("field-front").getByTestId("field-man").first()).toHaveAttribute("data-mark", "?");
  await open(page, `${ME}&${VIEW}&tw=16&tg=2026_16_LA_SEA&offense=LA`);
  await expect(page.getByTestId("field-line-missing")).toBeVisible();
  await expect(page.getByTestId("field-front-missing")).toBeVisible();
  await expect(page.getByTestId("exposure-missing")).toContainText("Unavailable");
  await expect(page.getByTestId("report-warnings")).toContainText("out of date");
  await expect(page.getByTestId("backfield-row").first()).toContainText("snaps unavailable");
  await expect(page.getByTestId("exposure")).not.toContainText("0%");
});

test("four defenders stay four, a missing picture is his initials, a long name fits at 320 px", async ({ page, context, isMobile }) => {
  await page.setViewportSize({ width: isMobile ? 320 : 768, height: 844 });
  await api(context, {
    edit: (g) => ({ ...g, front: { ...g.front, spots: g.front.spots.slice(0, 4).map((p, i) => (i ? p : { ...p, player_name: "Felix Anudike-Uzomah-Vandermeersch", headshot_url: null })) } }),
  });
  await open(page, `${ME}&${JAX_QS}`);
  await expect(page.getByTestId("field-front")).toHaveAttribute("data-count", "4");
  await expect(page.getByTestId("field-front").getByTestId("field-man")).toHaveCount(4);
  const face = page.getByTestId("field-front").getByTestId("face").first();
  await expect(face).toHaveAttribute("data-photo", "no");
  await expect(face).toContainText("FA");
  await noSideways(page);
  await page.screenshot({ path: join(SHOTS, `nx-trenches-${isMobile ? 320 : 768}.png`) });
});

test("no games, a missing week, a failed week and a failed report each keep a way on", async ({ page, context }) => {
  const fail = new Set<string>([`/api/matchups/trenches/${JAX}`]);
  await api(context, { fail });
  await page.goto(`/matchups?${ME}&${VIEW}&tw=12`);
  await expect(page.getByTestId("trenches-notice")).toContainText("No games in week 12");
  await page.goto(`/matchups?${ME}&${VIEW}&tw=13`);
  await expect(page.getByTestId("trenches-notice")).toContainText("Week 13 is not available");
  await page.getByTestId("trenches-now").click();
  await expect(report(page)).toHaveAttribute("data-ready", "yes");
  await page.goto(`/matchups?${ME}&${JAX_QS}`);
  await expect(page.getByTestId("report-error")).toContainText("This report did not load");
  await expect(page.getByTestId("field")).toHaveCount(0);
  await expect(page.getByTestId("exposure")).toHaveCount(0);
  await expect(page.getByTestId("report-flip")).toBeVisible();
  fail.clear();
  await page.getByTestId("report-retry").click();
  await expect(page.getByTestId("exposure-interior-pct")).toHaveText("6%");
  fail.add("/api/matchups/trenches");
  await page.goto(`/matchups?${ME}&${JAX_QS}`);
  await expect(page.getByTestId("trenches-error")).toBeVisible();
  fail.clear();
  await page.getByTestId("trenches-retry").click();
  await expect(report(page)).toHaveAttribute("data-ready", "yes");
});

test("a late answer never replaces the game picked after it", async ({ page, context }) => {
  await api(context, { slow: { DAL: 1200 } });
  await open(page, `${ME}&${JAX_QS}`);
  await page.getByTestId("report-flip").click();
  await expect(report(page)).toHaveAttribute("data-ready", "no");
  await page.getByTestId("report-flip").click();
  await expect(report(page)).toHaveAttribute("data-offense", "JAX");
  await page.waitForTimeout(1500);
  await expect(page.getByTestId("report-title")).toHaveText(/JAX offense/);
  await expect(page.getByTestId("exposure-interior-of")).toContainText("39 of 658");
});

test("a visitor sees the whole week and no roster is asked for; another league asks for its own", async ({ page, context, isMobile }) => {
  const calls = await api(context);
  await open(page, "league=ref:half");
  await expect(report(page)).toHaveAttribute("data-offense", "DEN");
  const box = await list(page, isMobile);
  await expect(box.getByTestId("slate-row")).toHaveCount(30);
  await expect(box.getByTestId("slate-mine")).toHaveCount(0);
  expect(calls.filter((c) => c.includes("/mine"))).toEqual([]);
  await open(page, `league=${SCRUBS}&team=2&${JAX_QS}`);
  expect(calls.filter((c) => c.includes("/mine"))).toEqual([`/api/matchups/trenches/mine?league=${SCRUBS}&team=2`]);
});
