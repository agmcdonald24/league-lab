// TR-1 (docs/TRENCHES.md): In the Trenches on a synthetic week (slate.ts: every player is made up). The pure helpers
// first (lib/trenches.ts), then the screen at 360 / 390 px (phone) and 768 / 1280 px (desktop): the board's switch, the
// slate and its picker, a contributor, a flip, a back's card, Back, the filters, the what-if, weeks, leagues, the empty
// and error states and the four ways in. Screenshots: SHOTS_DIR (default e2e/.out).
import { expect, test, type BrowserContext, type Page } from "@playwright/test";
import { mkdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { DYNASTY, SCRUBS, serveFixtures } from "../fixtures";
import { game, id, LEAD, mine, slate } from "./slate";

const SHOTS = process.env.SHOTS_DIR ?? join(import.meta.dirname, "..", ".out");
mkdirSync(SHOTS, { recursive: true });
const recorded = JSON.parse(readFileSync(join(import.meta.dirname, "..", "..", "fixtures", "rbw", "api_rbw.json"), "utf8")) as Record<string, { status: number; body: unknown }>;

const ME = `league=${DYNASTY}&team=12`;
const VIEW = "view=everyone&bpos=RB&panel=trenches";
const DEN = "tw=16&tg=2026_16_DEN_KC&offense=DEN";

interface Opts {
  roster?: { gsis_id: string; slot: "starter" | "bench" | "ir" | "taxi" }[];
  rosterStatus?: number;
  slowScrubs?: number;
  fail?: Set<string>; // a path's first answers are 500 while it is in here
}
async function api(context: BrowserContext, o: Opts = {}): Promise<string[]> {
  const calls: string[] = [];
  await context.route(/^https?:\/\/(?!localhost)/, (r) => r.abort());
  await serveFixtures(context);
  await context.route(/\/api\/matchups\/(board|rb\/story|trenches)/, async (r) => {
    const u = new URL(r.request().url());
    calls.push(u.pathname + u.search);
    const json = (status: number, body: unknown) => r.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    if (o.fail?.has(u.pathname)) return json(500, { error: "broken" });
    if (u.pathname.endsWith("/trenches")) return json(200, slate(Number(u.searchParams.get("week") ?? 16)));
    if (u.pathname.endsWith("/trenches/mine")) {
      const league = u.searchParams.get("league")!;
      if (league !== DYNASTY) {
        await new Promise((ok) => setTimeout(ok, o.slowScrubs ?? 0));
        return json(200, mine(league, "2", [{ gsis_id: id("KC", "rb1"), slot: "starter" }]));
      }
      return json(o.rosterStatus ?? 200, mine(league, "12", o.roster ?? [{ gsis_id: id("BUF", "rb2"), slot: "bench" }, { gsis_id: LEAD, slot: "starter" }, { gsis_id: id("PHI", "rb1"), slot: "ir" }]));
    }
    if (u.pathname.includes("/trenches/")) {
      const gid = decodeURIComponent(u.pathname.split("/").pop()!);
      const g = game(Number(gid.split("_")[1]), gid, u.searchParams.get("offense") ?? "");
      return g ? json(200, g) : json(404, { error: "no such game" });
    }
    const key = `${u.pathname}?${new URLSearchParams([...u.searchParams.entries()].sort(([a], [b]) => a.localeCompare(b))).toString()}`;
    const hit = recorded[key];
    return hit ? json(hit.status, hit.body) : json(404, { error: `not recorded: ${key}` });
  });
  return calls;
}
async function noSideways(page: Page) {
  const { sw, iw } = await page.evaluate(() => ({ sw: Math.max(document.documentElement.scrollWidth, document.body.scrollWidth), iw: window.innerWidth }));
  expect(sw, "page wider than the screen").toBeLessThanOrEqual(iw);
  // the body clips, so ask the view itself too: only the line's table may be wider than its box
  const wide = await page.getByTestId("trenches").evaluate((m) => {
    const right = m.getBoundingClientRect().right;
    return [...m.querySelectorAll("*")].filter((e) => !e.closest("[data-testid=trenches-table]") && !e.closest(".sr-only") && e.getClientRects().length && e.getBoundingClientRect().right > right + 1).map((e) => e.outerHTML.slice(0, 120));
  });
  expect(wide, "nothing wider than the view").toEqual([]);
}
const open = async (page: Page, qs: string) => {
  await page.goto(`/matchups?${qs}`);
  await expect(page.getByTestId("trenches-takeaway")).toBeVisible({ timeout: 30_000 });
};
const title = (page: Page) => page.getByTestId("trenches-title");
const param = (page: Page, k: string) => new URL(page.url()).searchParams.get(k);

test.describe("lib/trenches (pure)", () => {
  test.beforeEach(({ isMobile }) => test.skip(isMobile, "once is enough"));

  test("the slate: 32 directions, the default, the asked offense, the filters", async () => {
    const t = await import("../../src/lib/trenches");
    const rows = slate(16).rows;
    expect(new Set(rows.map(t.rowKey)).size).toBe(32);
    const none = new Map();
    expect(t.defaultRow(rows, none)?.offense).toBe("DEN"); // the final Thursday game is passed over
    expect(t.defaultRow(rows, new Map([[id("LAC", "rb1"), "starter" as const], [id("GB", "rb2"), "taxi" as const]]))?.offense).toBe("GB");
    expect(t.defaultRow(slate(15).rows, none)?.offense).toBe("DEN"); // every game final: the first, still reachable
    expect(t.askedRow(rows, "2026_16_DEN_KC", "KC").row?.defense).toBe("DEN");
    expect(t.askedRow(rows, "2026_16_DEN_KC", "BUF").row?.game_id).toBe("2026_16_BUF_MIA"); // not in that game: its own
    expect(t.askedRow(slate(14).rows, null, "DEN")).toEqual({ row: null, missing: "DEN" }); // a bye adds no game
    const f = (o: object) => ({ q: "", mine: false, changes: false, ...o });
    expect(rows.filter((r) => t.passes(r, f({ q: "buffalo" }), none)).map((r) => r.offense)).toEqual(["BUF", "MIA"]);
    expect(rows.filter((r) => t.passes(r, f({ q: "den mock" }), none)).map((r) => r.offense)).toEqual(["DEN"]);
    expect(t.conflicts(rows.find((r) => r.offense === "KC")!, f({ q: "den", changes: true }), none)).toEqual(["changes"]);
  });

  test("shares come from counts: 34 / 11 / 45, and no denominator is never 0", async () => {
    const t = await import("../../src/lib/trenches");
    const g = game(16, "2026_16_DEN_KC", "DEN")!;
    const w = t.workloadOf(g.front.groups.interior)!;
    const say = (x: typeof w) => [x.out, x.questionable].map((n) => t.pctWords(n, x.den));
    expect(say(w)).toEqual(["34%", "11%"]);
    const qs = t.questionableIn(g.front.rotation, "interior").map((p) => p.gsis_id);
    expect(qs).toHaveLength(2); // the player who only missed practice is not one of them
    const all = (a: "out" | "active") => Object.fromEntries(qs.map((q) => [q, a]));
    expect(say(t.assume(w, g.front.rotation, all("out")))).toEqual(["45%", "0%"]);
    expect(say(t.assume(w, g.front.rotation, all("active")))).toEqual(["34%", "0%"]);
    expect(say(t.assume(w, g.front.rotation, { [qs[0]]: "out" }))).toEqual(["41%", "4%"]);
    expect(t.pctWords(0, 0)).toBe("Unavailable");
    expect(t.pctWords(null, 10)).toBe("Unavailable");
    expect(t.pctWords(0, 10)).toBe("0%");
    expect(t.workloadOf(game(16, "2026_16_BUF_MIA", "BUF")!.front.groups.interior)).toBeNull();
  });

  test("the line grid: marks only against the game before; a game without slots is names", async () => {
    const t = await import("../../src/lib/trenches");
    const den = t.lineColumns(game(16, "2026_16_DEN_KC", "DEN")!.line);
    expect(den).toHaveLength(5);
    expect(den[4].slots!.RT).toMatchObject({ player_name: "Den Newmock", mark: "new" });
    expect(den.slice(0, 4).flatMap((c) => c.names).every((n) => n.mark === null)).toBe(true);
    const buf = t.lineColumns(game(16, "2026_16_BUF_MIA", "BUF")!.line);
    expect(buf.map((c) => !!c.slots)).toEqual([true, true, false, false, false]);
    expect(buf.flatMap((c) => c.names).some((n) => n.mark)).toBe(false); // unknown slots are never "moved"
    expect(t.weekWords([1, 2, 3, 5, 8, 9])).toBe("weeks 1–3, 5, 8–9");
    expect(t.surname("Cole Vander Mock Jr.")).toBe("Mock");
  });

  test("a link keeps the board's keys and drops the drawer's; from elsewhere only league and team", async () => {
    const t = await import("../../src/lib/trenches");
    const kept = new URL(t.trenchesHref({ offense: "DEN", week: 16 }, { league: "1", team: 2 }, new URLSearchParams("league=1&team=2&view=everyone&bpos=RB&q=ab&bsort=tone&pane=x&tq=old")), "http://x").searchParams;
    expect(Object.fromEntries(kept)).toEqual({ league: "1", team: "2", view: "everyone", bpos: "RB", q: "ab", bsort: "tone", panel: "trenches", tw: "16", offense: "DEN" });
    expect(t.trenchesHref({ offense: "DEN" }, { league: "ref:ppr", team: null })).toBe("/matchups?league=ref%3Appr&view=everyone&bpos=RB&panel=trenches&offense=DEN");
  });
});

test("open, inspect a contributor, flip, a back's card, and Back restores each step", async ({ page, context, isMobile }) => {
  await api(context);
  for (const w of isMobile ? [360, 390] : [768, 1280]) {
    await page.setViewportSize({ width: w, height: 844 });
    await open(page, `${ME}&${VIEW}&${DEN}`);
    await expect(title(page)).toHaveText(/DEN run game\s+at KC/);
    await noSideways(page);
    // the takeaway comes before the field, and the board and its heatmap are away
    const order = await page.evaluate(() => {
      const y = (s: string) => document.querySelector(`[data-testid=${s}]`)!.getBoundingClientRect().top;
      return y("trenches-takeaway") < y("trenches-field");
    });
    expect(order).toBe(true);
    await expect(page.getByTestId("board-rows")).toHaveCount(0);
    await expect(page.getByTestId("defense")).toHaveCount(0);
    // five readable slots, each a 44 px target, words beside the color
    const spots = page.getByTestId("trenches-line").getByRole("button");
    await expect(spots).toHaveCount(5);
    for (const b of await spots.all()) {
      const box = (await b.boundingBox())!;
      expect(Math.min(box.width, box.height)).toBeGreaterThanOrEqual(44);
    }
    await expect(spots.last()).toContainText("New");
    // a contributor: his evidence under the field; Escape closes it and focus is back on him
    const dt = page.getByTestId("trenches-front").getByRole("button", { name: "Kc Placeholder" });
    await dt.click();
    await expect(page.getByTestId("trenches-spot")).toContainText("170 of 500 interior snaps (34%)");
    await page.keyboard.press("Escape");
    await expect(page.getByTestId("trenches-spot")).toHaveCount(0);
    await expect(dt).toBeFocused();
    // a back opens his card over the page; Back closes it, same matchup
    const back = page.getByTestId("trenches-back").first();
    await back.click();
    await expect.poll(() => param(page, "pane")).toBe(LEAD);
    await page.goBack();
    await expect.poll(() => param(page, "pane")).toBeNull();
    await expect(title(page)).toHaveText(/DEN run game/);
    await expect(back).toBeFocused();
    // the flip keeps the game and swaps the units; Back undoes it
    await page.getByTestId("trenches-flip").click();
    await expect(title(page)).toHaveText(/KC run game\s+vs DEN/);
    expect(param(page, "tg")).toBe("2026_16_DEN_KC");
    await page.goBack();
    await expect(title(page)).toHaveText(/DEN run game\s+at KC/);
  }
});

test("every control in the view is at least 44 px tall", async ({ page, context }) => {
  await api(context);
  await open(page, `${ME}&${VIEW}&${DEN}`);
  const small = await page.getByTestId("trenches").evaluate((m) =>
    [...m.querySelectorAll("button, select, input, summary, a")].filter((e) => e.getClientRects().length && e.getBoundingClientRect().height < 43.5).map((e) => (e as HTMLElement).innerText.slice(0, 40)),
  );
  expect(small).toEqual([]);
});

test("the slate: all 32 offenses; the picker on a phone; a pick is a step Back undoes", async ({ page, context, isMobile }) => {
  await api(context);
  await open(page, `${ME}&${VIEW}&${DEN}`);
  if (isMobile) {
    const picker = page.getByLabel(/Offense and game/);
    await expect(picker.locator("option")).toHaveCount(32);
    await expect(page.getByTestId("trenches-slate")).toBeHidden();
    await expect(picker.locator("option", { hasText: "BUF at MIA" })).toContainText("★ Buf Mockrunner");
    await picker.selectOption("2026_16_DET_GB|GB");
  } else {
    await expect(page.getByTestId("trenches-row")).toHaveCount(32);
    await expect(page.getByTestId("trenches-count")).toHaveText("32 offenses");
    const phi = page.locator("[data-testid=trenches-row][data-offense=PHI]");
    await expect(phi).toContainText("Phi Fakeback (your ir)");
    await page.locator("[data-testid=trenches-row][data-offense=GB]").click();
  }
  await expect(title(page)).toHaveText(/GB run game\s+vs DET/);
  await page.goBack();
  await expect(title(page)).toHaveText(/DEN run game/);
});

test("filters combine; a flip clears only the filter in its way, says so, and Back brings it back", async ({ page, context }) => {
  await api(context);
  await open(page, `${ME}&${VIEW}&${DEN}&tchg=1&tmine=1`);
  await expect(page.getByTestId("trenches-mine")).toHaveAttribute("aria-pressed", "true");
  await page.getByTestId("trenches-search").fill("den");
  await expect.poll(() => param(page, "tq")).toBe("den");
  await page.getByTestId("trenches-flip").click();
  await expect(title(page)).toHaveText(/KC run game/);
  await expect(page.getByTestId("trenches-cleared")).toHaveText("My backs and Changes only cleared to show the KC run game. Back brings them back.");
  expect([param(page, "tq"), param(page, "tmine"), param(page, "tchg")]).toEqual(["den", null, null]);
  await page.goBack();
  await expect(title(page)).toHaveText(/DEN run game/);
  await expect(page.getByTestId("trenches-changes")).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByTestId("trenches-cleared")).toHaveCount(0);
  // nothing fits: say so, one way out
  await page.getByTestId("trenches-search").fill("zzz");
  await expect(page.getByTestId("trenches-empty")).toContainText("No offense in week 16 fits these filters.");
  await page.getByTestId("trenches-clear").click();
  await expect(title(page)).toHaveText(/DEN run game/);
  await page.getByTestId("trenches-reset").click();
  await expect.poll(() => ["tw", "tg", "offense", "tq", "tmine", "tchg"].map((k) => param(page, k)).join("")).toBe("");
});

test("the what-if: 34% and 11%; out 45%; active 34%; one player alone; never in the link or the next visit", async ({ page, context }) => {
  await api(context);
  await open(page, `${ME}&${VIEW}&${DEN}`);
  const out = page.getByTestId("trenches-interior-out");
  await expect(out).toContainText("34% 170 of 500");
  await expect(page.getByTestId("trenches-interior-questionable")).toContainText("11% 55 of 500");
  await expect(page.getByTestId("trenches-edge-doubtful")).toContainText("36% 150 of 420");
  await expect(page.getByTestId("trenches-edge-unresolved")).toContainText("14% 60 of 420");
  const url = page.url();
  const all = page.getByTestId("trenches-whatif-all");
  await all.getByRole("button", { name: "Out", exact: true }).click();
  await expect(out).toContainText("45% 225 of 500");
  await expect(page.getByTestId("trenches-scenario")).toContainText("What-if, not a report.");
  await expect(page.getByTestId("trenches-front")).toContainText("What if: out");
  await all.getByRole("button", { name: "Active" }).click();
  await expect(out).toContainText("34% 170 of 500");
  await page.getByTestId("trenches-scenario-clear").click();
  await expect(page.getByTestId("trenches-scenario")).toHaveCount(0);
  await page.getByTestId("trenches-whatif-one").filter({ hasText: "Kc Examplar" }).getByRole("button", { name: "Out", exact: true }).click();
  await expect(out).toContainText("41% 205 of 500");
  expect(page.url()).toBe(url);
  await page.getByTestId("trenches-flip").click();
  await page.goBack();
  await expect(out).toContainText("34% 170 of 500");
  await page.reload();
  await expect(out).toContainText("34% 170 of 500");
});

test("states: names without slots, a suppressed front, a pending or old report, unknown counts, a final game", async ({ page, context }) => {
  await api(context);
  await open(page, `${ME}&${VIEW}&tw=16&tg=2026_16_BUF_MIA&offense=BUF`);
  await expect(page.getByTestId("trenches-line")).toHaveAttribute("data-status", "names");
  await expect(page.getByTestId("trenches-field")).toContainText("the five are names only");
  await expect(page.getByTestId("trenches-group-interior-missing")).toContainText("Only 74% of the snaps");
  await expect(page.getByTestId("trenches-workload")).not.toContainText("0%");
  await expect(page.getByTestId("trenches-status").locator("[data-report=pending]")).toHaveCount(2);
  await expect(page.getByTestId("trenches-table")).toContainText("Slots not certain");
  await expect(page.getByTestId("trenches-back").nth(1)).toContainText("★ Your bench"); // the second back, marked
  await expect(page.getByTestId("trenches-splits")).toContainText("too few to compare");

  await open(page, `${ME}&${VIEW}&tw=16&offense=LA`); // no game id: found from the offense
  await expect(page.getByTestId("trenches-line-missing")).toContainText("No depth chart was published");
  await expect(page.getByTestId("trenches-front-missing")).toBeVisible();
  await expect(page.getByTestId("trenches-back-snaps").first()).toContainText("Unavailable");
  await expect(page.getByTestId("trenches-game")).not.toContainText(/\b0%/);
  await expect(page.getByTestId("trenches-status").locator("[data-report=stale]")).toBeVisible();

  await open(page, `${ME}&${VIEW}&tw=16&offense=LAC`);
  await expect(page.getByTestId("trenches-game")).toContainText("Final");
  await expect(page.getByTestId("trenches-basis")).toHaveText("Rebuilt after the game.");
  await expect(page.getByTestId("trenches-whatif")).toHaveCount(0);
});

test("weeks: a change drops the game, keeps the offense, never shows the old week; a bye, an empty and a missing week", async ({ page, context }) => {
  await api(context);
  await open(page, `${ME}&${VIEW}&${DEN}`);
  await page.getByTestId("trenches-week").selectOption("15");
  await expect(title(page)).toHaveText(/DEN run game\s+at LV/);
  expect(param(page, "tg")).toBeNull();
  await page.getByTestId("trenches-week").selectOption("14");
  await expect(page.getByTestId("trenches-no-game")).toContainText("DEN has no game in week 14. Showing KC at LV.");
  await page.getByTestId("trenches-week").selectOption("13");
  await expect(page.getByTestId("trenches-notice")).toHaveAttribute("data-status", "missing");
  await expect(page.getByTestId("trenches-game")).toHaveCount(0);
  await page.getByTestId("trenches-week").selectOption("12");
  await expect(page.getByTestId("trenches-notice")).toHaveAttribute("data-status", "empty");
  await page.goBack();
  await page.goBack();
  await page.goBack();
  await page.goBack();
  await expect(title(page)).toHaveText(/DEN run game\s+at KC/);
});

test("no roster: the public view has no roster controls or badges; the first game to play leads", async ({ page, context }) => {
  const calls = await api(context);
  await open(page, `league=ref:ppr&${VIEW}`);
  await expect(title(page)).toHaveText(/DEN run game/);
  await expect(page.getByTestId("trenches-mine")).toHaveCount(0);
  await expect(page.getByTestId("trenches")).not.toContainText("★");
  expect(calls.some((c) => c.includes("/trenches/mine"))).toBe(false);
  expect(calls.filter((c) => c.includes("/trenches")).some((c) => c.includes("league"))).toBe(false); // the football is asked without a league
});

test("your roster: the default is your next back; none this week, empty and a failed roster each say so", async ({ page, context }) => {
  const o: Opts = { roster: [{ gsis_id: id("GB", "rb2"), slot: "taxi" }] };
  await api(context, o);
  await open(page, `${ME}&${VIEW}`);
  await expect(title(page)).toHaveText(/GB run game/);
  o.roster = [{ gsis_id: "fake-elsewhere", slot: "bench" }];
  await page.goto(`/matchups?${ME}&${VIEW}&tmine=1`);
  await expect(page.getByTestId("trenches-empty")).toContainText("None of the backs on your roster has a game in week 16.");
  o.roster = [];
  await page.goto(`/matchups?${ME}&${VIEW}&tmine=1`);
  await expect(page.getByTestId("trenches-empty")).toContainText("Your roster is empty");
  o.rosterStatus = 500;
  await open(page, `${ME}&${VIEW}&tmine=1`);
  await expect(page.getByTestId("trenches-mine-error")).toBeVisible();
  await expect(page.getByTestId("trenches-mine")).toBeDisabled();
});

test("another league: the badges go at once, the football stays the same", async ({ page, context }) => {
  const calls = await api(context, { slowScrubs: 1500 });
  await open(page, `${ME}&${VIEW}&${DEN}`);
  await expect(page.getByTestId("trenches-back-own")).toHaveText("★ Your starter");
  const words = await page.getByTestId("trenches-workload").innerText();
  const asked = calls.filter((c) => /\/trenches(\?|\/2026)/.test(c)).length;
  await page.evaluate(([l]) => {
    const u = new URL(location.href);
    u.searchParams.set("league", l);
    u.searchParams.set("team", "2");
    history.pushState({}, "", u);
    dispatchEvent(new PopStateEvent("popstate"));
  }, [SCRUBS]);
  await expect(page.getByTestId("trenches-back-own")).toHaveCount(0, { timeout: 1000 });
  await expect(title(page)).toHaveText(/DEN run game/);
  expect(await page.getByTestId("trenches-workload").innerText()).toBe(words);
  expect(calls.filter((c) => /\/trenches(\?|\/2026)/.test(c)).length).toBe(asked);
  await page.getByTestId("trenches-flip").click();
  await expect(page.getByTestId("trenches-back-own")).toHaveText("★ Your starter"); // the other league's back
});

test("a failure is local and retried in place", async ({ page, context }) => {
  const fail = new Set(["/api/matchups/trenches"]);
  await api(context, { fail });
  await page.goto(`/matchups?${ME}&${VIEW}&${DEN}`);
  await expect(page.getByTestId("trenches-error")).toBeVisible();
  fail.clear();
  fail.add("/api/matchups/trenches/2026_16_DEN_KC");
  await page.getByTestId("trenches-retry").click();
  await expect(page.getByTestId("trenches-game-error")).toBeVisible();
  await expect(title(page)).toHaveText(/DEN run game/); // the matchup's name is known from the week
  fail.clear();
  await page.getByTestId("trenches-game-retry").click();
  await expect(page.getByTestId("trenches-takeaway")).toBeVisible();
});

test("from the board: the switch, a row's link and a story's link; Back finds the row, the story, the scroll and the focus", async ({ page, context }) => {
  await api(context);
  await page.goto(`/matchups?${ME}&view=everyone&bpos=RB&bsort=projection`);
  await expect(page.getByTestId("board-rows")).toBeVisible({ timeout: 30_000 });
  await page.getByTestId("board-panel-trenches").click();
  await expect(page.getByTestId("trenches-takeaway")).toBeVisible();
  await expect(page.getByTestId("board-rows")).toBeHidden();
  await page.getByTestId("board-panel-board").click();
  await expect(page.getByTestId("board-rows")).toBeVisible();

  const row = page.locator(`[data-testid=board-row][data-gsis="${LEAD}"]`);
  await row.getByTestId("board-row-open").click();
  const link = row.getByTestId("board-trenches-link");
  await link.scrollIntoViewIfNeeded();
  const y = await page.evaluate(() => window.scrollY);
  await link.click();
  await expect(title(page)).toHaveText(/DEN run game\s+at LV/);
  expect(param(page, "bsort")).toBe("projection"); // the board's own keys ride along
  await page.goBack();
  await expect(link).toBeVisible();
  await expect(link).toBeFocused();
  expect(Math.abs((await page.evaluate(() => window.scrollY)) - y)).toBeLessThanOrEqual(2);

  await page.getByTestId("rbwatch-evidence").first().click();
  const story = page.getByTestId("rbstory-trenches-link").first();
  await story.click();
  await expect(page.getByTestId("trenches-takeaway")).toBeVisible();
  await page.goBack();
  await expect(story).toBeFocused();
  // another position has no trenches
  await page.getByTestId("board-pos-WR").click();
  await expect(page.getByTestId("board-panel")).toHaveCount(0);
});

test("easy to find: the Research menu, the tab on Matchups, the Week page's card and /trenches all open it", async ({ page, context }) => {
  await api(context);
  await page.goto(`/?${ME}`);
  const promo = page.getByTestId("trenches-promo");
  await expect(promo.getByTestId("trenches-promo-row").first()).toBeVisible();
  await expect(promo).toContainText("for your backs");
  await promo.getByTestId("trenches-promo-link").first().click();
  await expect(page.getByTestId("trenches-field")).toBeVisible();
  await expect(page).toHaveTitle(/In the Trenches/);
  await page.goBack();
  await expect(promo).toBeVisible();

  await page.getByTestId("tab-players").filter({ visible: true }).click();
  await page.getByTestId("tools-group-players").getByRole("link", { name: "In the Trenches" }).click();
  await expect(page.getByTestId("trenches-field")).toBeVisible();
  expect(param(page, "panel")).toBe("trenches");

  await page.goto(`/matchups?${ME}`);
  const tabs = page.getByTestId("matchups-view");
  await tabs.getByText("In the Trenches").click();
  await expect(page.getByTestId("trenches-field")).toBeVisible();
  await tabs.getByText("Everyone").click();
  await expect(page.getByTestId("trenches")).toHaveCount(0);
  expect([param(page, "view"), param(page, "panel")]).toEqual(["everyone", null]);
  await page.goBack();
  await expect(page.getByTestId("trenches-field")).toBeVisible();
  await tabs.getByText("My players").click();
  expect([param(page, "view"), param(page, "panel")]).toEqual([null, null]);

  await page.goto(`/trenches?${ME}`);
  await expect(page.getByTestId("trenches-field")).toBeVisible();
  expect(new URL(page.url()).pathname).toBe("/matchups");
});

test("the card without its data still leads there; the public home has it too", async ({ page, context }) => {
  await api(context, { fail: new Set(["/api/matchups/trenches"]) });
  await page.goto(`/?${ME}`);
  await expect(page.getByTestId("trenches-promo-all")).toHaveText(/Every run game/);
  await expect(page.getByTestId("trenches-promo-row")).toHaveCount(0);
  await page.goto("/home");
  await expect(page.getByTestId("trenches-promo-all")).toBeVisible();
});

test("from My players and from a back's card, and Back to each", async ({ page, context }) => {
  await api(context);
  await page.goto(`/matchups?${ME}`);
  const link = page.getByTestId("starter-trenches-link").first();
  await expect(link).toBeVisible({ timeout: 30_000 });
  await link.click();
  await expect(page.getByTestId("trenches")).toBeVisible();
  await page.goBack();
  await expect(link).toBeFocused();

  await open(page, `${ME}&${VIEW}&${DEN}`);
  await page.getByTestId("trenches-back").first().click();
  const item = page.getByTestId("pane-followups-matchup");
  await item.locator("summary").click();
  const card = page.getByTestId("pane-followups-trenches-link");
  await card.click();
  await expect.poll(() => param(page, "pane")).toBeNull();
  await expect(title(page)).toHaveText(/DEN run game\s+at LV/); // the card fixture's week (15), found from the offense
  await page.goBack();
  await expect.poll(() => param(page, "pane")).toBe(LEAD);
  await expect(card).toBeFocused();
});

for (const scheme of ["light", "dark"] as const)
  test(`screenshots, ${scheme}`, async ({ page, context, isMobile }) => {
    await api(context);
    await page.emulateMedia({ colorScheme: scheme });
    await page.setViewportSize(isMobile ? { width: 390, height: 844 } : { width: 1280, height: 900 });
    const w = isMobile ? 390 : 1280;
    await open(page, `${ME}&${VIEW}&${DEN}`);
    await page.screenshot({ path: join(SHOTS, `trenches_${w}_${scheme}.png`), fullPage: true });
    await page.getByTestId("trenches-front").getByRole("button", { name: "Kc Placeholder" }).click();
    await page.getByTestId("trenches-whatif-all").getByRole("button", { name: "Out", exact: true }).click();
    await page.screenshot({ path: join(SHOTS, `trenches_${w}_${scheme}_whatif.png`), fullPage: true });
    await open(page, `${ME}&${VIEW}&tw=16&offense=BUF`);
    await page.screenshot({ path: join(SHOTS, `trenches_${w}_${scheme}_names.png`), fullPage: true });
    await noSideways(page);
  });
