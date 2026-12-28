// UX-1 (docs/UX_OVERHAUL.md § WR vs CB): the pure view-model first (lib/coverage.ts), then the screen on a made-up week
// (week.ts): each kind of call, the addresses, the filters, a league switch, a visitor, an older server, My players.
import { expect, test, type BrowserContext, type Page } from "@playwright/test";
import { mkdirSync } from "node:fs";
import { join } from "node:path";
import { DYNASTY, SCRUBS, serveFixtures } from "../fixtures";
import { id as backId, slate } from "../isaf-trenches/slate";
import { board, BYE, CHART, FEW, LAST, LEAN, LONG, mine, NOLOC, ONE, OUTCB, rosterRow, ROWS, SCRATCH, SPLIT, TE, TRADED } from "./week";

const SHOTS = process.env.SHOTS_DIR ?? join(import.meta.dirname, "..", ".out");
mkdirSync(SHOTS, { recursive: true });
const PUBLIC = "league=ref:half";
const ME = `league=${DYNASTY}&team=12`;
const VIEW = "view=everyone&bpos=WR&panel=coverage";
const SLOTS = { [DYNASTY]: { [SPLIT]: "starter", [FEW]: "taxi", [LEAN]: "bench" }, [SCRUBS]: { [OUTCB]: "starter" } } as const;

interface Opts {
  old?: boolean;
  slow?: (path: string) => number;
  fail?: Set<string>;
}
async function api(context: BrowserContext, o: Opts = {}): Promise<string[]> {
  const calls: string[] = [];
  await context.addInitScript(() => localStorage.setItem("ll.ui2", "next"));
  await context.route(/^https?:\/\/(?!localhost)/, (r) => r.abort());
  await serveFixtures(context);
  await context.route(/\/api\/(matchups\/|team\?)/, async (r) => {
    const u = new URL(r.request().url());
    const q = u.searchParams;
    if (u.pathname.includes("/evidence/")) return r.fulfill({ status: 404, contentType: "application/json", body: '{"error":"not in this test"}' }); // MX-3's own request: ../isaf-next-evidence
    calls.push(u.pathname + u.search);
    const json = (status: number, body: unknown) => r.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    const wait = o.slow?.(u.pathname + u.search) ?? 0;
    if (wait) await new Promise((ok) => setTimeout(ok, wait));
    if (o.fail?.has(u.pathname)) return json(500, { error: "broken" });
    const league = q.get("league")!;
    if (u.pathname === "/api/matchups/board") return json(200, board(q, o.old));
    if (u.pathname === "/api/matchups/cb") return json(200, mine(league, SLOTS[league as keyof typeof SLOTS] ?? {}, o.old));
    if (u.pathname === "/api/matchups/trenches") return json(200, slate(16));
    if (u.pathname === "/api/team")
      return json(200, {
        league_id: league, week: 16,
        roster: league === SCRUBS ? [rosterRow("1", "Quinn Back", "QB", "DEN")] : [
          rosterRow(backId("DEN", "rb1"), "Den Fakeback", "RB", "DEN", { submitted: true, submitted_slot: "FLEX" }),
          rosterRow(LEAN, "Wes Leaner", "WR", "DEN", { submitted: true, submitted_slot: "WR", report_status: "Questionable" }),
          rosterRow(FEW, "Fen Fewell", "WR", "BUF", { role: "unplayable", reason: "taxi squad" }),
          rosterRow(BYE, "Bye Byerson", "WR", "XXX"),
          rosterRow("00-0000060", "Ty Tightend", "TE", "KC"),
        ],
      }); // prettier-ignore
    return json(404, { error: `not made up: ${u.pathname}` });
  });
  return calls;
}
const open = async (page: Page, qs: string) => {
  await page.goto(`/matchups?${qs}`);
  await expect(page.getByTestId("coverage-report")).toBeVisible({ timeout: 30_000 });
};
const at = (page: Page) => page.getByTestId("coverage");
const param = (page: Page, k: string) => new URL(page.url()).searchParams.get(k);
const call = (page: Page) => page.getByTestId("call");
async function noSideways(page: Page) {
  const { sw, iw } = await page.evaluate(() => ({ sw: Math.max(document.documentElement.scrollWidth, document.body.scrollWidth), iw: window.innerWidth }));
  expect(sw, "page wider than the screen").toBeLessThanOrEqual(iw);
  const wide = await at(page).evaluate((m) => {
    const right = m.getBoundingClientRect().right;
    return [...m.querySelectorAll("*")].filter((e) => !e.closest(".sr-only") && e.getClientRects().length && e.getBoundingClientRect().right > right + 1).map((e) => e.outerHTML.slice(0, 120));
  });
  expect(wide, "nothing wider than the view").toEqual([]);
}
/** The list: beside the matchup on a desktop, behind the picker on a phone. */
async function list(page: Page, phone: boolean) {
  if (phone && !(await page.getByTestId("wr-sheet").isVisible())) await page.getByTestId("wr-picker").click();
  return page.getByTestId(phone ? "wr-sheet-list" : "wr-list");
}
const pick = async (page: Page, phone: boolean, gsis: string) => (await list(page, phone)).locator(`[data-gsis="${gsis}"]`).click();

test.describe("lib/coverage (pure)", () => {
  test.beforeEach(({ isMobile }) => test.skip(isMobile, "once is enough"));
  const row = (id: string) => ROWS.find((r) => r.gsis_id === id)!;

  test("the call is the feed's; two names never make it surer", async () => {
    const c = await import("../../src/lib/coverage");
    expect([LEAN, SPLIT, ONE, FEW, CHART, OUTCB].map((i) => c.callOf(row(i)))).toEqual(["likely", "either", "unclear", "none", "none", "none"]);
    const nobody = { ...row(LEAN), cb_detail: { ...row(LEAN).cb_detail!, named: [{ name: null, side: "right corner", rank: 3, label: null, words: null, tone: null }] } };
    expect(c.callOf(nobody)).toBe("unclear"); // a likely call without a name is not an anonymous opponent
    expect(c.noCallTag(row(OUTCB))).toBe("Listed corner out");
  });

  test("locations: counts, shares only, a real zero, none, and never a count from a share", async () => {
    const c = await import("../../src/lib/coverage");
    const z = c.zonesOf(c.locationsOf(row(LEAN), 2026, 16));
    expect(z.map((x) => [x.count, c.shareWords(x.share)])).toEqual([[30, "60%"], [0, "0%"], [20, "40%"]]);
    expect(c.locationsOf(row(NOLOC), 2026, 16)).toEqual({ kind: "none", words: "No target of his has a recorded direction (2025 season through week 15 of 2026)." });
    const bare = { ...row(LEAN), target_locations: undefined };
    expect(c.locationsOf(bare, 2026, 16).kind).toBe("none");
    const over = { gsis_id: LEAN, game_id: row(LEAN).game_id, season: 2026, week: 16, located_targets: null, left_share: 0.5, middle_share: 0.223, right_share: 0.277 } as never;
    const s = c.locationsOf(bare, 2026, 16, over);
    expect([s.kind, c.zonesOf(s).map((x) => x.count)]).toEqual(["shares", [null, null, null]]);
    expect(c.locationsOf(bare, 2026, 17, over).kind).toBe("none"); // another week's row is not this game's
    expect(c.zonesOf({ kind: "counts", left: 5, middle: 5, right: 1, located: 11, words: "" }).some((x) => x.most)).toBe(false);
  });

  test("sentences: the offense's left meets the right corner; an empty side falls to the other one and says so", async () => {
    const c = await import("../../src/lib/coverage");
    const say = (r: ReturnType<typeof row>) => c.callSentence(r, c.locationsOf(r, 2026, 16));
    expect(say(row(LEAN))).toBe("60% of Leaner’s targets went left and 40% right. Rightman is the right corner on that side.");
    const flipped = { ...row(LEAN), cb_detail: { ...row(LEAN).cb_detail!, named: [{ ...row(LEAN).cb_detail!.named[0], side: "left corner" }] } };
    expect(say(flipped)).toContain("KC lists no corner on that side, so the call falls to Rightman.");
    expect(say({ ...row(LEAN), target_locations: undefined })).toBe("60% of Leaner’s targets go to Rightman’s side, 40% to the other.");
    expect(say({ ...row(SPLIT), target_locations: undefined })).toContain("37% of Split Jr.’s targets go one way and 33% the other.");
    expect(say(row(FEW))).toBe("Only 4 of his targets have a recorded direction, too few to tell his side.");
    expect([c.rankWords(12, 74), c.rankWords(null, 74), c.rankWords(3, null)]).toEqual(["No. 12 of 74", "Unranked", "No. 3"]);
    expect(c.historyOf({ ...row(LEAN), cb_detail: { ...row(LEAN).cb_detail!, history: "He has beaten him before." } })).toBeNull();
  });

  test("the address: ids only; a link keeps the filters and drops the drawer", async () => {
    const c = await import("../../src/lib/coverage");
    expect(c.readCoverage(new URLSearchParams("wr=Pat+Bryant&cmine=1&cm=share"))).toEqual({ wr: null, q: "", game: "", mine: true, count: false });
    const kept = new URL(c.coverageHref({ wr: LEAN }, { league: "1", team: 2 }, new URLSearchParams("league=1&team=2&cq=ab&pane=x&season=2026&wr=old")), "http://x").searchParams;
    expect(Object.fromEntries(kept)).toEqual({ league: "1", team: "2", cq: "ab", season: "2026", view: "everyone", bpos: "WR", panel: "coverage", wr: LEAN });
    const badges = new Map([[FEW, "Starter"], [LAST, "Starter"], [LEAN, "Bench"]]);
    expect(c.myDefault([row(LAST), row(LEAN), row(FEW)], badges)).toBe(FEW); // still to play before a final game, a starter before the bench
    expect(c.flipTo(ROWS, row(LEAN), new Map())?.gsis_id).toBe(SPLIT);
  });
});

test("likely, either, unclear, no call: each is drawn as what it is", async ({ page, context, isMobile }) => {
  await api(context);
  const w = isMobile ? 390 : 1360;
  await page.setViewportSize({ width: w, height: 930 });
  const cbs = page.getByTestId("pairing-cb");
  await open(page, `${PUBLIC}&${VIEW}&wr=${LEAN}`);
  await expect(call(page)).toHaveText("Likely · 60% of Leaner’s targets went left and 40% right. Rightman is the right corner on that side.");
  await expect(cbs).toHaveCount(1);
  await expect(cbs.getByTestId("face")).toHaveAttribute("data-photo", "yes");
  await expect(page.getByTestId("corner-rank")).toHaveText("No. 12 of 74");
  await expect(page.getByTestId("history")).toContainText("on 7 targets with Rightman on the field (2025)");
  await expect(page.getByTestId("team-defense")).toContainText("KC gives up the 5th-fewest points to receivers (2026, weeks 1–15, 14 games)");
  await noSideways(page);
  await page.screenshot({ path: join(SHOTS, `coverage-likely-${w}.png`), fullPage: true });

  await open(page, `${PUBLIC}&${VIEW}&wr=${SPLIT}`);
  await expect(call(page)).toHaveText(/^Either corner · .*It could be Leftfield or Montgomery-Featherstonehaugh III\.$/);
  await expect(cbs).toHaveCount(2);
  const [a, b] = [(await cbs.nth(0).boundingBox())!, (await cbs.nth(1).boundingBox())!];
  expect(Math.abs(a.width - b.width)).toBeLessThan(1); // equal weight
  await expect(cbs.nth(0).getByTestId("face")).toHaveAttribute("data-photo", "no"); // initials
  await expect(page.getByTestId("corner-rank")).toHaveText(["No. 74 of 74", "Unranked"]);
  await noSideways(page);
  await page.screenshot({ path: join(SHOTS, `coverage-either-${w}.png`), fullPage: true });

  await open(page, `${PUBLIC}&${VIEW}&wr=${ONE}`);
  await expect(page.getByTestId("cover-panel")).toContainText("The corner across from him is not clear.");
  await expect(page.getByTestId("pairing-wr")).toHaveCount(0); // MR-1: nobody is drawn across from him
  await expect(cbs).toHaveCount(0);
  await expect(call(page)).toContainText("Oneal may be across from him. The other side is just as likely");

  await open(page, `${PUBLIC}&${VIEW}&wr=${FEW}`);
  await expect(page.getByTestId("cover-panel")).toContainText("Too few targets to tell his side.");
  await expect(call(page)).toHaveText("No call · Only 4 of his targets have a recorded direction, too few to tell his side.");
  await expect(page.getByTestId("sides-sample")).toContainText("4 located targets"); // still evidence
  await expect(page.locator(".zone.most")).toHaveCount(0);
  await page.screenshot({ path: join(SHOTS, `coverage-nocall-${w}.png`), fullPage: true });

  await open(page, `${PUBLIC}&${VIEW}&wr=${CHART}`);
  await expect(page.getByTestId("cover-panel")).toContainText("No depth chart for this game yet.");
  await expect(page.getByTestId("sides-none")).toHaveText("No location sample available for him yet.");
  await expect(page.getByTestId("sides-count")).toHaveCount(0);

  await open(page, `${PUBLIC}&${VIEW}&wr=${NOLOC}`);
  await expect(page.getByTestId("sides-none")).toContainText("No target of his has a recorded direction");
  await expect(page.getByTestId("side-left")).toHaveCount(0); // never three zeros

  await open(page, `${PUBLIC}&${VIEW}&wr=${TRADED}`); // changed teams: no call in the new game, his targets still count
  await expect(call(page)).toContainText("No call");
  await expect(page.getByTestId("side-left")).toContainText("12");
  // never a claim or a verdict anywhere
  expect(await page.locator("main").innerText()).not.toMatch(/shadow|smash|boost|start him|sit him/i);
});

test("a corner who is out: no stale name, the change above the ranks", async ({ page, context }) => {
  await api(context);
  await open(page, `${PUBLIC}&${VIEW}&wr=${OUTCB}`);
  await expect(page.getByTestId("cover-panel")).toContainText("The listed corner is out.");
  await expect(page.getByTestId("pairing-cb")).toHaveCount(0);
  await expect(call(page)).toHaveText("No call · Greg Gone, named on his side, is not expected to play.");
  await expect(page.getByTestId("personnel")).toHaveText("Corners changed. Gone is out (ESPN, Dec 26).");
  const y = async (t: string) => (await page.getByTestId(t).boundingBox())!.y;
  expect(await y("personnel")).toBeLessThan(await y("corner-expected"));
  await expect(page.getByTestId("corner-expected")).toContainText(/Nick Newman Right CB\s*Unranked/);
  await expect(page.getByTestId("cover-out")).toContainText("Detroit is without Greg Gone (corner)."); // UH-2, in the API's own words
  await expect(page.getByTestId("cover-out")).toContainText("not a change to his projection");
});

test("share and count: a zero is a zero; the choice is in the address and survives another receiver", async ({ page, context, isMobile }) => {
  await api(context);
  await open(page, `${PUBLIC}&${VIEW}&wr=${LEAN}`);
  await expect(page.getByTestId("sides-sample")).toHaveText("Offense’s view · 50 located targets · 2025 season through week 15 of 2026");
  await expect(page.getByTestId("side-middle").locator(".big")).toHaveText("0");
  await expect(page.getByTestId("side-left").locator(".big")).toHaveText("30");
  const depth = await page.evaluate(() => history.length);
  await page.getByTestId("sides-share").click();
  await expect(page.getByTestId("side-left").locator(".big")).toHaveText("60%");
  await expect(page.getByTestId("side-middle").locator(".big")).toHaveText("0%");
  expect(await page.evaluate(() => history.length)).toBe(depth); // a filter rewrites the entry
  expect(param(page, "cm")).toBe("share");
  await pick(page, isMobile, SPLIT);
  await expect(page.getByTestId("side-left").locator(".big")).toHaveText("33%");
});

test("the corner's sheet from an older server: rank, denominator and direction; Back and Escape close it where it was", async ({ page, context }) => {
  await api(context, { old: true });
  await open(page, `${ME}&${VIEW}&wr=${LEAN}`);
  const face = page.getByTestId("pairing-cb");
  await face.click();
  const sheet = page.getByTestId("corner-sheet");
  await expect(sheet.getByTestId("sheet-rank")).toHaveText("No. 12 of 74");
  await expect(sheet).toContainText("Among 74 qualifying corners since the start of last season. No. 1 is the toughest to throw on.");
  await expect(sheet).toContainText("nobody publishes who covers whom");
  await expect(sheet.getByTestId("sheet-line")).toHaveText("Since the start of 2025: 96 targets on 812 coverage snaps, allowing 6.4 yards a target and a 81.2 passer rating.");
  await expect(sheet.getByTestId("corner-evidence")).toHaveCount(0);
  await page.goBack();
  await expect(sheet).toBeHidden();
  await expect(face).toBeFocused();
  expect(param(page, "wr")).toBe(LEAN);
  await page.goto(`/matchups?${ME}&${VIEW}&wr=${SPLIT}`);
  await page.getByTestId("corner-row").nth(1).click();
  await expect(sheet.getByTestId("sheet-rank")).toHaveText("Unranked");
  await expect(sheet).toContainText("Too few coverage snaps to rank him among the 74 starting corners who qualify");
  await page.keyboard.press("Escape");
  await expect(sheet).toBeHidden();
});

// ---- MX-1 (cbx1.0): why the corner ranks where he does, one tap from the receiver's matchup
test("the corner's explanation: one tap, the three numbers with the pool's median and rank, his throws, the windows", async ({ page, context }, info) => {
  await api(context);
  await open(page, `${ME}&${VIEW}&wr=${LEAN}&cq=wes`);
  const face = page.getByTestId("pairing-cb");
  await face.scrollIntoViewIfNeeded(); // MR-1: under the read, so the tap itself does not have to scroll to it
  const top = await page.evaluate(() => scrollY);
  await face.click(); // the one tap
  const sheet = page.getByTestId("corner-sheet");
  const ev = sheet.getByTestId("corner-evidence");
  await expect(ev).toHaveAttribute("data-window", "two_seasons"); // the board's own window first
  await expect(sheet.getByTestId("sheet-rank")).toHaveCount(0);
  await expect(ev.getByTestId("cx-rank")).toHaveText("No. 12 of 74");
  await expect(ev.getByTestId("cx-sample")).toHaveText("Two seasons · 26 games · Sep 7, 2025 to Dec 20, 2026");
  await expect(ev.getByTestId("cx-lead")).toContainText("Targeted on 96 of about 812 coverage snaps.");
  await expect(ev.getByTestId("cx-lead")).toContainText("His best of the three: limiting yards per target.");
  await expect(ev.getByTestId("cx-targets")).toHaveText(/Targets per 100 coverage snaps\s*12\.4\s*14\.1\s*No\. 21 of 74/);
  await expect(ev.getByTestId("cx-yards")).toHaveText(/Adjusted yards per target\s*5\.83\s*7\.30\s*No\. 6 of 74/);
  await expect(ev.getByTestId("cx-rating")).toHaveText(/Passer rating allowed\s*78\.2\s*91\.0\s*No\. 18 of 74/);
  await expect(ev.getByTestId("cx-throws")).toContainText("58 / 96");
  await expect(ev.getByTestId("cx-throws")).toContainText("66%");
  await expect(ev.getByTestId("cx-breakups").locator("b")).toHaveText("—"); // not loaded yet: never 0
  await expect(ev.getByTestId("cx-definition")).not.toHaveAttribute("open", "");
  await ev.getByTestId("cx-definition").locator("summary").click();
  await expect(ev.getByTestId("cx-definition")).toContainText("counted from on-field lists in completed seasons and estimated in this one");
  await expect(ev.getByTestId("cx-definition")).toContainText("Through week 15 of 2026.");
  // who will he see: throw destinations with their sample, and the corners the defense lists
  const who = sheet.getByTestId("cx-who");
  await expect(who.getByTestId("cx-mix")).toHaveText("Throws to Leaner: 60% left · 0% middle · 40% right");
  await expect(who).toContainText("50 located targets");
  await expect(who).toContainText("the middle of the field is not the slot");
  await expect(who.getByTestId("cx-listed")).toContainText("Rob Rightman Right CB");
  await page.screenshot({ path: join(SHOTS, `mx1-corner-${info.project.name}.png`) });
  // another window: its own rank, pool and dates
  await ev.getByTestId("cx-window-last_4").click();
  await expect(ev).toHaveAttribute("data-window", "last_4");
  await expect(ev.getByTestId("cx-rank")).toHaveText("No. 30 of 61");
  await expect(ev.getByTestId("cx-sample")).toHaveText("Last 4 games · 4 games · Jan 4, 2026 to Sep 27, 2026");
  await expect(ev.getByTestId("cx-lead")).not.toContainText("His best");
  await ev.getByTestId("cx-window-season").click();
  await expect(ev.getByTestId("cx-rank")).toHaveText("No. 9 of 69");
  await expect(ev.getByTestId("cx-sample")).toHaveText("This season · 9 games · weeks 1 to 15 of 2026");
  // the sheet is no wider than the screen, and closing it leaves the league, the receiver, the filter and the place
  expect(await sheet.evaluate((el) => el.scrollWidth <= el.clientWidth + 1)).toBe(true);
  await page.goBack();
  await expect(sheet).toBeHidden();
  await expect(face).toBeFocused();
  expect([param(page, "wr"), param(page, "cq"), param(page, "league"), param(page, "team")]).toEqual([LEAN, "wes", DYNASTY, "12"]);
  expect(await page.evaluate(() => scrollY)).toBe(top);
});

test("the explanation with thin or missing evidence: no rank, no made-up zeros, and an unknown id keeps the old sheet", async ({ page, context }) => {
  await api(context);
  await open(page, `${ME}&${VIEW}&wr=${SPLIT}`);
  const sheet = page.getByTestId("corner-sheet");
  await page.getByTestId("corner-row").nth(1).click(); // too few snaps, no target
  const ev = sheet.getByTestId("corner-evidence");
  await expect(ev.getByTestId("cx-rank")).toHaveText("Too few snaps to rank");
  await expect(ev.getByTestId("cx-lead")).toContainText("Ranking needs 640 coverage snaps in this window; he has about 44. That says nothing about how good he is.");
  await expect(ev.getByTestId("cx-targets")).toHaveText(/0\.0\s*14\.1\s*—/); // a real zero rate, and no rank
  await expect(ev.getByTestId("cx-yards")).toHaveText(/Adjusted yards per target\s*—\s*7\.30\s*—/);
  await expect(ev.getByTestId("cx-throws")).toContainText("0 / 0");
  await expect(ev.getByTestId("cx-throws").locator("dd").nth(1)).toHaveText("—"); // no catch rate without a target
  await expect(ev.getByTestId("cx-window-season")).toBeDisabled(); // he has one window only
  await expect(sheet.getByTestId("cx-who")).toContainText("No clear lean, so any of DEN’s corners");
  await expect(sheet.getByTestId("cx-listed").locator("li")).toHaveCount(2);
  await expect(sheet.getByTestId("cx-listed")).toContainText("No. 74 of 74");
  await expect(sheet.getByTestId("cx-listed")).toContainText("Unranked");
  await page.keyboard.press("Escape");
  await expect(sheet).toBeHidden();
  // a corner the block does not know (a missing id): the rank alone, as before, and still who he may see
  await page.goto(`/matchups?${ME}&${VIEW}&wr=${ONE}`);
  await page.getByTestId("corner-row").first().click();
  await expect(sheet.getByTestId("sheet-rank")).toHaveText("No. 30 of 74");
  await expect(sheet.getByTestId("corner-evidence")).toHaveCount(0);
  await expect(sheet.getByTestId("cx-who")).toBeVisible();
});

test("a visitor: every receiver, the first of them, and no private request; only this view's data", async ({ page, context }) => {
  const all = await api(context);
  const asked = () => all;
  await open(page, `${PUBLIC}&${VIEW}`);
  await expect(at(page)).toHaveAttribute("data-wr", LEAN);
  await expect(page.getByTestId("scope-mine")).toHaveCount(0);
  await expect(page.getByTestId("matchups-week")).toHaveText("NFL / Week 16");
  expect([...new Set(asked().map((c) => c.split("?")[0]))]).toEqual(["/api/matchups/board"]);
  expect(asked()).toHaveLength(1);
  await page.getByTestId("view-trenches").click(); // the other tab asks for its own, not for ours again
  await expect(page.getByTestId("coverage")).toHaveCount(0);
  await page.waitForTimeout(300);
  expect(all.filter((c) => /\/(board|cb)\?/.test(c))).toHaveLength(1);
});

test("an address finds its receiver on any page, reloads, and wins over the default", async ({ page, context, isMobile }) => {
  const calls = await api(context);
  await open(page, `${ME}&${VIEW}&wr=${LAST}&cm=share`);
  await expect(page.getByTestId("coverage-player")).toContainText("Filler");
  expect(calls.some((c) => c.includes(`gsis=${LAST}`))).toBe(true);
  await page.reload();
  await expect(at(page)).toHaveAttribute("data-wr", LAST);
  await expect(page.getByTestId("coverage-player")).toContainText("Filler");
  const l = await list(page, isMobile);
  await expect(l.getByTestId("wr-row").first()).toHaveAttribute("data-gsis", LAST); // the one on screen stays in the list
  await expect(l.getByTestId("wr-row").first()).toHaveAttribute("aria-current", "true");
  await l.getByTestId("wr-next").click();
  await expect(l.getByTestId("wr-count")).toHaveText("26–40 of 40");
});

test("a bye, a scratch, a tight end, a stranger: said, never an empty matchup", async ({ page, context }) => {
  await api(context);
  for (const [id, words] of [
    [BYE, "Bye Byerson is on a bye in week 16."],
    [SCRATCH, "Scott Scratch is not expected to play in week 16: Out (knee) · ESPN, Dec 26."],
    [TE, "Ty Tightend is not a wide receiver. This view covers wide receivers only."],
    ["00-0999999", "This player has no receiver matchup in week 16."],
  ]) {
    await page.goto(`/matchups?${PUBLIC}&${VIEW}&wr=${id}`);
    await expect(page.getByTestId("coverage-absent").getByRole("status")).toHaveText(words);
    await expect(page.getByTestId("pairing")).toHaveCount(0);
  }
  await page.goto(`/matchups?${PUBLIC}&${VIEW}&wr=Pat%20Bryant`); // a name is not an id: the default
  await expect(at(page)).toHaveAttribute("data-wr", LEAN);
});

test("mine: a starter first, his badge, My WR and the filters; choosing is a step, filtering is not", async ({ page, context, isMobile }) => {
  await api(context);
  await open(page, `${ME}&${VIEW}`);
  await expect(at(page)).toHaveAttribute("data-wr", SPLIT); // my starter, not the board's first
  let l = await list(page, isMobile);
  await expect(l.locator(`[data-gsis="${LEAN}"]`).getByTestId("wr-badge")).toHaveText("Bench");
  await l.getByTestId("scope-mine").click();
  await expect(l.getByTestId("wr-row")).toHaveCount(3);
  await expect(l.getByTestId("wr-badge")).toHaveText(["Starter", "Taxi", "Bench"]);
  await l.getByTestId("wr-search").fill("lean");
  await expect(l.getByTestId("wr-row")).toHaveCount(1);
  await expect(page).toHaveURL(/cq=lean/);
  await expect(at(page)).toHaveAttribute("data-wr", SPLIT); // typing does not move the matchup
  if (isMobile) {
    await page.getByTestId("wr-sheet-close").click(); // the sheet's own history entry goes; its filters do not
    await expect(page.getByTestId("wr-sheet")).toBeHidden();
    await expect(page).toHaveURL(/cmine=1.*cq=lean/);
    l = await list(page, true);
    await expect(l.getByTestId("wr-search")).toHaveValue("lean");
  }
  await l.locator(`[data-gsis="${LEAN}"]`).click();
  await expect(at(page)).toHaveAttribute("data-wr", LEAN);
  await expect(page.getByTestId("receiver-panel")).toContainText("Your team · Bench");
  await page.goBack();
  await expect(at(page)).toHaveAttribute("data-wr", SPLIT);
  await expect(page).toHaveURL(/cq=lean/);
  l = await list(page, isMobile);
  await l.getByTestId("wr-search").fill("");
  await l.getByTestId("scope-all").click();
  await l.getByTestId("wr-game").selectOption("2026_16_DET_GB");
  await expect(l.getByTestId("wr-row")).toHaveCount(3);
  await l.getByTestId("wr-search").fill("zzz");
  await expect(l.getByTestId("wr-empty")).toHaveText("No receiver named “zzz” with a game this week in this game.");
});

test("flip sides: the other offense's receiver, the filters it had to clear, the metric kept", async ({ page, context }) => {
  await api(context);
  await open(page, `${ME}&${VIEW}&wr=${FEW}&cmine=1&cm=share`);
  await page.getByTestId("coverage-flip").click();
  await expect(at(page)).toHaveAttribute("data-wr", CHART);
  await expect(page.getByTestId("flip-note")).toHaveText("My WR cleared to show Chad Chartless. Back undoes it.");
  expect([param(page, "cmine"), param(page, "cm")]).toEqual([null, "share"]);
  await page.goBack();
  await expect(at(page)).toHaveAttribute("data-wr", FEW);
  expect(param(page, "cmine")).toBe("1");
});

test("another league: the badges go at once and a late answer never brings them back", async ({ page, context, isMobile }) => {
  await api(context, { slow: (p) => (p.includes("/cb?") ? (p.includes(SCRUBS) ? 300 : 1200) : 0) });
  await page.goto(`/matchups?${ME}&${VIEW}&wr=${LEAN}`);
  await expect(page.getByTestId("receiver-panel")).toContainText("Receiver · DEN");
  const go = (l: string, t: string) =>
    page.evaluate(([l, t]) => {
      const u = new URL(location.href);
      u.searchParams.set("league", l);
      u.searchParams.set("team", t);
      history.pushState({}, "", u);
      dispatchEvent(new PopStateEvent("popstate"));
    }, [l, t]);
  await go(SCRUBS, "2"); // the first league's roster is still on its way
  await page.waitForTimeout(1600);
  await expect(page.getByTestId("receiver-panel")).toContainText("Receiver · DEN"); // he is on the dynasty team, not on this one
  await go(DYNASTY, "12");
  await expect(page.getByTestId("receiver-panel")).toContainText("Your team · Bench");
  await go(SCRUBS, "2");
  await expect(page.getByTestId("receiver-panel")).not.toContainText("Your team", { timeout: 1000 });
  const l = await list(page, isMobile);
  await expect(l.locator(`[data-gsis="${OUTCB}"]`).getByTestId("wr-badge")).toHaveText("Starter");
  await expect(l.getByTestId("wr-badge")).toHaveCount(1);
});

test("his card, Compare and the trenches: each about him, and Back returns here", async ({ page, context }) => {
  await api(context);
  await open(page, `${ME}&${VIEW}&wr=${LEAN}&cm=share`);
  const here = page.url();
  await page.getByTestId("coverage-card").click();
  await expect(page).toHaveURL(new RegExp(`pane=${LEAN}`));
  await page.goBack();
  await expect(page).toHaveURL(here);
  const compare = page.getByTestId("coverage-compare");
  const p = new URL((await compare.getAttribute("href"))!, "http://x").searchParams;
  expect(Object.fromEntries(p)).toEqual({ mode: "research", position: "WR", a: LEAN, league: DYNASTY, team: "12" }); // him, and no week of its own
  await compare.click();
  await expect(page).toHaveURL(/\/compare\?/);
  await page.goBack();
  await expect(at(page)).toHaveAttribute("data-wr", LEAN);
  await expect(page).toHaveURL(here);
  const tr = page.getByTestId("coverage-trenches");
  await tr.click();
  expect([param(page, "panel"), param(page, "bpos"), param(page, "offense"), param(page, "tg"), param(page, "tw")]).toEqual(["trenches", "RB", "DEN", "2026_16_DEN_KC", "16"]);
  await page.goBack();
  await expect(at(page)).toHaveAttribute("data-wr", LEAN);
  await expect(tr).toBeFocused();
});

test("an older server: found by paging, initials, counts for mine only, no invented numbers", async ({ page, context }) => {
  await api(context, { old: true });
  await open(page, `${PUBLIC}&${VIEW}&wr=${LEAN}`);
  await expect(page.getByTestId("sides-none")).toHaveText("No location sample available for him yet.");
  await expect(page.getByTestId("pairing-cb").getByTestId("face")).toHaveAttribute("data-photo", "no");
  await expect(call(page)).toHaveText("Likely · 60% of Leaner’s targets go to Rightman’s side, 40% to the other.");
  await open(page, `${PUBLIC}&${VIEW}&wr=${LAST}`);
  await expect(page.getByTestId("coverage-player")).toContainText("Filler");
  await open(page, `${ME}&${VIEW}&wr=${LEAN}`);
  await expect(page.getByTestId("side-left").locator(".big")).toHaveText("30");
  await expect(page.getByTestId("receiver-panel")).toContainText("On your team"); // not guessed as "bench"
});

test("a failure is said and retried; the roster's failure leaves the football", async ({ page, context }) => {
  const fail = new Set(["/api/matchups/board"]);
  await api(context, { fail });
  await page.goto(`/matchups?${PUBLIC}&${VIEW}`);
  const card = page.getByTestId("coverage").getByTestId("error-card");
  await expect(card).toBeVisible();
  fail.clear();
  await card.getByRole("button", { name: /try again/i }).click();
  await expect(at(page)).toHaveAttribute("data-wr", LEAN);
  fail.add("/api/matchups/cb");
  await open(page, `${ME}&${VIEW}`);
  await expect(at(page)).toHaveAttribute("data-wr", LEAN);
});

test("320 px and long names: nothing wider than the screen, targets tall enough", async ({ page, context }) => {
  await api(context);
  await page.setViewportSize({ width: 320, height: 690 });
  for (const wr of [LONG, SPLIT, OUTCB]) {
    await open(page, `${ME}&${VIEW}&wr=${wr}`);
    await noSideways(page);
    const small = await at(page).locator("button:visible, a:visible").evaluateAll((els) => els.filter((e) => e.getBoundingClientRect().height < 43.5).map((e) => e.textContent?.trim()));
    expect(small).toEqual([]);
  }
  await page.getByTestId("wr-picker").click();
  await expect(page.getByTestId("wr-sheet-list").getByTestId("wr-row").first()).toBeVisible();
  await page.screenshot({ path: join(SHOTS, "coverage-sheet-320.png") });
  await page.keyboard.press("Escape");
  await expect(page.getByTestId("wr-picker")).toBeFocused();
});

test.describe("My players", () => {
  test("grouped, with slot, state and one fact; each row goes to its own view and Back returns to it", async ({ page, context, isMobile }) => {
    const calls = await api(context);
    await page.goto(`/matchups?${ME}&panel=mine`);
    const wr = page.getByTestId("mine-wr").getByTestId("mine-row");
    await expect(wr).toHaveCount(3); // no tight end
    await expect(page.getByTestId("mine-rb").getByTestId("mine-row")).toHaveCount(1);
    await expect(wr.nth(0)).toContainText(/Wes Leaner.*DEN vs KC|Wes Leaner.*DEN at KC/s);
    await expect(wr.nth(0)).toContainText("Questionable");
    await expect(wr.nth(0).getByTestId("mine-fact")).toHaveText("Likely Rightman (No. 12 of 74)");
    await expect(wr.nth(1).getByTestId("mine-fact")).toHaveText("No call: limited sample");
    await expect(wr.nth(1)).toContainText("Taxi");
    await expect(wr.nth(2)).toContainText("Bye this week");
    await expect(wr.nth(2).getByTestId("mine-link")).toHaveCount(0);
    expect(calls.filter((c) => c.includes("/board?"))).toHaveLength(1); // one request for all of them
    await page.screenshot({ path: join(SHOTS, `mine-${isMobile ? 390 : 1300}.png`), fullPage: true });
    await wr.nth(0).getByTestId("mine-link").click();
    await expect(at(page)).toHaveAttribute("data-wr", LEAN);
    await page.goBack();
    await expect(wr.nth(0).getByTestId("mine-link")).toBeFocused();
    await page.getByTestId("mine-rb").getByTestId("mine-link").click();
    expect([param(page, "panel"), param(page, "offense"), param(page, "tb")]).toEqual(["trenches", "DEN", backId("DEN", "rb1")]);
  });

  test("a roster without a back or a receiver says so; a visitor lands on WR vs CB", async ({ page, context }) => {
    const calls = await api(context);
    await page.goto(`/matchups?league=${SCRUBS}&team=2&panel=mine`);
    await expect(page.getByTestId("mine-empty")).toBeVisible();
    calls.length = 0;
    await page.goto(`/matchups?${PUBLIC}&panel=mine`);
    await expect(page.getByTestId("coverage-report")).toBeVisible();
    expect(calls.filter((c) => /\/(cb|team)\?/.test(c))).toEqual([]);
  });
});
