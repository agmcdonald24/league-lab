// MX-3 (docs/PLAY_EVIDENCE.md, px1.0): the play evidence on In the Trenches and WR vs CB, on hand-written answers
// (evidence.ts) over the made-up week of the two neighbouring specs. Phone 390 px and desktop.
import { expect, test, type Browser, type BrowserContext, type Page } from "@playwright/test";
import { mkdirSync } from "node:fs";
import { join } from "node:path";
import type { MatchupBoard } from "../../src/lib/api";
import { DYNASTY, serveFixtures } from "../fixtures";
import { board, LEAN, mine as cbMine, SPLIT, FEW } from "../isaf-next-coverage/week";
import { game, mine, slate } from "../isaf-trenches/slate";
import { coverage, EMPTY_TRENCHES, emptyCoverage, GAME, LEFTFIELD, LIMIT, NOTICE, RIGHTMAN, trenches, withBreakups } from "./evidence";

const ME = `league=${DYNASTY}&team=12`;
const PUBLIC = "league=ref:half";
const TRENCH = `view=everyone&bpos=RB&panel=trenches&tw=16&tg=${GAME}`;
const COVER = "view=everyone&bpos=WR&panel=coverage";

interface Opts {
  fail?: Set<string>; // a path answers 500 while it is in here
  evidence?: (path: string) => unknown; // another answer for an evidence path (undefined: the fixture's)
}
async function api(context: BrowserContext, o: Opts = {}): Promise<string[]> {
  const calls: string[] = [];
  await context.route(/^https?:\/\/(?!localhost)/, (r) => r.abort());
  await serveFixtures(context);
  await context.addInitScript(() => localStorage.setItem("ll.ui2", "next"));
  await context.route(/\/api\/matchups\//, async (r) => {
    const u = new URL(r.request().url());
    const q = u.searchParams;
    calls.push(u.pathname + u.search);
    const json = (status: number, body: unknown) => r.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    if (o.fail?.has(u.pathname)) return json(500, { error: "broken" });
    const other = o.evidence?.(u.pathname + u.search);
    if (other !== undefined) return json(200, other);
    if (u.pathname.startsWith("/api/matchups/evidence/trenches/")) {
      const e = trenches(decodeURIComponent(u.pathname.split("/").pop()!), q.get("offense") ?? "");
      return e ? json(200, e) : json(404, { error: "no such game" });
    }
    if (u.pathname === "/api/matchups/evidence/coverage") return json(200, coverage(q));
    if (u.pathname === "/api/matchups/trenches") return json(200, slate(Number(q.get("week") ?? 16)));
    if (u.pathname === "/api/matchups/trenches/mine") return json(200, mine(q.get("league")!, "12", []));
    if (u.pathname.startsWith("/api/matchups/trenches/")) {
      const gid = decodeURIComponent(u.pathname.split("/").pop()!);
      const g = game(Number(gid.split("_")[1]), gid, q.get("offense") ?? "");
      return g ? json(200, g) : json(404, { error: "no such game" });
    }
    if (u.pathname === "/api/matchups/board") return json(200, withBreakups(board(q) as MatchupBoard));
    if (u.pathname === "/api/matchups/cb") return json(200, cbMine(q.get("league")!, { [SPLIT]: "starter", [LEAN]: "bench" }));
    return json(404, { error: `not made up: ${u.pathname}` });
  });
  return calls;
}

const evidence = (page: Page) => page.getByTestId("trench-evidence");
async function openTrench(page: Page, offense: string, who = ME) {
  await page.goto(`/matchups?${who}&${TRENCH}&offense=${offense}`);
  await expect(page.getByTestId("trenches-report")).toHaveAttribute("data-ready", "yes", { timeout: 30_000 });
  await evidence(page).scrollIntoViewIfNeeded();
  await expect(evidence(page)).not.toHaveAttribute("data-ready", "no");
}
async function openCover(page: Page, wr: string, who = PUBLIC) {
  await page.goto(`/matchups?${who}&${COVER}&wr=${wr}`);
  await expect(page.getByTestId("coverage-report")).toBeVisible({ timeout: 30_000 });
}
const receiver = async (page: Page) => {
  const r = page.getByTestId("receiver-evidence");
  await r.scrollIntoViewIfNeeded();
  await expect(r).not.toHaveAttribute("data-ready", "no");
  return r;
};
/** Nothing wider than the screen, apart from what scrolls sideways inside its own region. */
async function noSideways(page: Page, root: string) {
  const wide = await page.getByTestId(root).evaluate((m) => {
    const right = Math.min(innerWidth, m.getBoundingClientRect().right) + 1;
    const els = [...m.querySelectorAll("*")].filter((e) => !e.closest(".sr-only") && !e.closest("dialog") && !e.closest("[data-scroll] table") && e.getClientRects().length && e.getBoundingClientRect().right > right);
    return { doc: Math.max(document.documentElement.scrollWidth, document.body.scrollWidth) - innerWidth, els: els.map((e) => e.outerHTML.slice(0, 120)) };
  });
  expect(wide.doc, "page wider than the screen").toBeLessThanOrEqual(0);
  expect(wide.els, "nothing wider than the view").toEqual([]);
}
const limit = (kind: string) => `[data-testid=px-limit][data-limit=${kind}]`;

test.describe("lib/playEvidence (pure)", () => {
  test.beforeEach(({ isMobile }) => test.skip(isMobile, "once is enough"));

  test("a missing value is a dash, a zero is a zero, and a section that is missing is not drawn", async () => {
    const p = await import("../../src/lib/playEvidence");
    expect([p.count(0), p.count(null), p.count(1093), p.pct1(20), p.pct1(null), p.signed1(3.1), p.signed1(-2), p.signed1(0), p.signed1(null)]).toEqual(["0", "—", "1,093", "20.0%", "—", "+3.1", "−2.0", "0.0", "—"]);
    expect([p.ofCount(6, 27), p.ofCount(0, 0), p.ofCount(null, 27), p.credit(6.5), p.credit(7), p.credit(null)]).toEqual(["6 of 27", "0 of 0", "—", "6.5", "7", "—"]);
    expect([p.usable(null), p.usable({ status: "missing" }), p.usable(undefined)]).toEqual([null, null, null]);
    expect(p.usable({ status: "thin" })).toEqual({ status: "thin" });
    expect(p.limitOf(null, "run")).toBe(LIMIT.run); // the contract's line when the answer sends none
    expect(p.limitOf("Its own.", "run")).toBe("Its own.");
    for (const k of Object.keys(LIMIT) as (keyof typeof LIMIT)[]) expect(p.LIMITS[k]).toBe(LIMIT[k]);
  });

  test("through and charted: both only when they differ", async () => {
    const p = await import("../../src/lib/playEvidence");
    const w = (week: number | null) => ({ season: 2026, week });
    expect(p.throughWords(w(16), w(15))).toEqual(["Through Week 16", "Charting through Week 15"]);
    expect(p.throughWords(w(16), w(16))).toEqual(["Through Week 16"]);
    expect(p.throughWords(w(16), null)).toEqual(["Through Week 16"]);
    expect(p.throughWords(null, null)).toEqual([]);
  });

  test("credits: one entry a man, halves named, nobody said; never a verb the data cannot support", async () => {
    const p = await import("../../src/lib/playEvidence");
    const d = (id: string | null, name: string | null, role: "sack" | "half_sack" | "qb_hit" | "pass_defense" | "interception") => ({ gsis_id: id, name, role, credit: role === "half_sack" ? 0.5 : 1 });
    expect(p.creditsOf({ defenders: [d("1", "A", "qb_hit"), d("1", "A", "half_sack"), d("2", "B", "half_sack")] }).map((c) => [c.name, c.roles])).toEqual([["A", "half a sack, QB hit"], ["B", "half a sack"]]);
    expect(p.creditsOf({ defenders: [d(null, null, "sack")] }).map((c) => c.name)).toEqual([null]);
    expect(p.creditsOf({ defenders: [] }).map((c) => c.name)).toEqual([null]);
    expect(p.creditsOf({ defenders: [d("1", "A", "pass_defense"), d("2", "B", "interception"), d("2", "B", "pass_defense")] }).map((c) => c.roles)).toEqual(["pass broken up", "interception, pass broken up"]);
    expect([p.downWords({ down: 3, ydstogo: 7 }), p.downWords({ down: null, ydstogo: 2 }), p.clockWords({ qtr: 5, clock: "2:01" }), p.clockWords({ qtr: 3, clock: "4:12" })]).toEqual(["3rd and 7", "", "OT 2:01", "Q3 4:12"]);
    expect([p.gameWords({ week: 15, offense: "LAC", defense: "KC" }, "defense"), p.gameWords({ week: 15, offense: "LAC", defense: "KC" }, "offense")]).toEqual(["Week 15 vs LAC", "Week 15 vs KC"]);
    expect([p.chartedWords({ charted: null }), p.chartedWords({ charted: { rushers: 4, blitzers: 0, contested: true } }), p.chartedWords({ charted: { rushers: null, blitzers: null, contested: null } })]).toEqual([null, "4 rushers, no blitz, a contested ball", null]);
    expect(Object.values(p.FAULT_WORDS)).toEqual(["Charted as the quarterback’s", "Not flagged", "Not charted yet"]);
    const said = JSON.stringify([p.ROLE_WORDS, p.FAULT_WORDS, p.NOBODY, p.QUIET]);
    expect(said).not.toMatch(/cover|beaten|allowed|gave up/i);
  });
});

test("In the Trenches: pass rush, protection and run direction, each with its limit; its own request", async ({ page, context, isMobile }) => {
  const calls = await api(context);
  await openTrench(page, "DEN");
  const ev = evidence(page);
  await expect(ev).toHaveAttribute("data-ready", "yes");
  expect(calls.filter((c) => c.includes("/evidence/"))).toEqual([`/api/matchups/evidence/trenches/${GAME}?offense=DEN`]);
  await expect(ev.getByTestId("px-through")).toContainText("Through Week 15. Charting through Week 14.");
  await expect(ev.getByTestId("px-notice")).toHaveCount(0);

  // ---- the defense
  const rush = ev.getByTestId("px-pass-rush");
  await expect(rush.getByRole("heading", { name: "KC pass rush" })).toBeVisible();
  await expect(rush).toContainText("14 games, weeks 1–9, 11–15. 498 of 520 dropbacks charted.");
  await expect(rush.getByTestId("px-words")).toHaveText("KC got a hit or a sack on 20.0% of dropbacks when it sent four; the league is at 17.2%.");
  const four = rush.getByTestId("px-rush-rushers").locator("[data-key=four]");
  await expect(four.locator("[data-side=team]")).toHaveText(/20\.0%\s*66 of 330\s*22 sacks/);
  await expect(four.locator("[data-side=league]")).toHaveText(/17\.2%\s*2,030 of 11,800\s*700 sacks/);
  await expect(rush.getByTestId("px-rush-rushers").locator("tbody th")).toHaveText(["Four rushers", "Five or more", "Three or fewer"]);
  // twelve dropbacks: the counts, and no percentage
  await expect(rush.getByTestId("px-rush-rushers").locator("[data-key=three_or_fewer] [data-side=team]")).toHaveText(/^\s*—\s*1 of 12\s*0 sacks\s*$/);
  await expect(rush.getByTestId("px-rush-blitz").locator("tbody th")).toHaveText(["Blitz", "No blitz"]);
  await expect(rush.locator(limit("rush"))).toHaveText(LIMIT.rush);
  await expect(rush.locator(limit("rushers"))).toHaveText(LIMIT.rushers);

  // who gets there: PFR's four, a dash where it has no line, and his games on request
  const rows = rush.getByTestId("px-rusher");
  await expect(rows).toHaveCount(3);
  await expect(rows.nth(0)).toHaveText(/Sol Edgerton\s*DE · 14 games\s*14\s*52\s*28\s*14\s*10/);
  await expect(rows.nth(1)).toHaveText(/Kit Halfman\s*DT · 13 games\s*13\s*31\s*18\s*7\s*6\.5/);
  // the games: a column where there is room, under his name on a phone; never both
  await expect(rows.nth(0).locator("td").first()).toBeVisible({ visible: !isMobile });
  await expect(rows.nth(0).getByText("· 14 games")).toBeVisible({ visible: isMobile });
  await expect(rows.nth(2).locator("td")).toHaveText(["9", "—", "—", "—", "—"]);
  await expect(rush.getByTestId("px-rusher-game")).toHaveCount(0);
  await rows.nth(0).getByTestId("px-rusher-open").click();
  await expect(rows.nth(0).getByTestId("px-rusher-open")).toHaveAttribute("aria-expanded", "true");
  await expect(rush.getByTestId("px-rusher-credits")).toHaveText("Credited in the play-by-play: 10 sacks, 21 plays with a QB hit.");
  await expect(rush.getByTestId("px-rusher-game")).toHaveCount(2);
  await expect(rush.getByTestId("px-rusher-game").nth(0)).toHaveText(/Week 15 vs LAC\s*48 snaps\s*5\s*3\s*1\s*1/);
  await expect(rush.getByTestId("px-rusher-game").nth(1)).toContainText("Snaps unavailable");

  // ---- the offense
  const prot = ev.getByTestId("px-protection");
  await expect(prot.getByRole("heading", { name: "DEN protection" })).toBeVisible();
  await expect(prot.getByTestId("px-prot-rushers").locator("[data-key=four] [data-side=team]")).toHaveText(/15\.0%\s*48 of 320\s*17 sacks/);
  await expect(prot.getByTestId("px-prot-rushers").locator("[data-key=three_or_fewer] [data-side=team]")).toHaveText(/^\s*—\s*2 of 18\s*1 sack\s*$/);
  await expect(prot.getByTestId("px-prot-blitz").locator("[data-key=blitz] [data-side=league]")).toContainText("950 of 4,300");
  await expect(prot.getByRole("heading", { name: "Sacks taken: whose?" })).toBeVisible();
  // of the charted sacks only; the uncharted ones are counted apart, never folded into a percentage
  await expect(prot.getByTestId("px-fault-charted").locator("td").nth(0)).toHaveText(/^\s*6 of 27\s*22% of charted sacks\s*$/);
  await expect(prot.getByTestId("px-fault-charted").locator("td").nth(1)).toHaveText(/^\s*168 of 1,093\s*15% of charted sacks\s*$/);
  await expect(prot.getByTestId("px-fault-uncharted").locator("td")).toHaveText([/3 of 30\s*sacks/, /62 of 1,155\s*sacks/]);
  await expect(prot.getByTestId("px-fault")).not.toContainText("20%"); // 6 of all 30 is never said
  await expect(prot.locator(limit("rush"))).toHaveText(LIMIT.rush);
  await expect(prot.locator(limit("fault"))).toHaveText(LIMIT.fault);

  // ---- the runs
  const run = ev.getByTestId("px-run-direction");
  await expect(run.getByRole("heading", { name: "Run direction" })).toBeVisible();
  await expect(run.getByTestId("px-run-strip").locator("thead th")).toHaveText(["Direction", "Left end", "Left tackle", "Left guard", "Middle", "Right guard", "Right tackle", "Right end"]);
  await expect(run.getByTestId("px-run-who")).toHaveText([/Den Fakeback\s*188 runs/, /Den Mockrunner\s*41 runs/, /DEN, every carrier\s*262 runs/, /Against KC\s*301 runs allowed/, /League\s*9,120 runs/]);
  await expect(run.locator("[data-row='b:00-0041496'] tr th[scope=row]")).toHaveText(["Runs", "Successful", "Stopped"]);
  await expect(run.locator("[data-row='b:00-0041496'] [data-dir=left_end]")).toHaveText(["22", "9 · 41%", "4 · 18%"]);
  await expect(run.locator("[data-row='b:00-0041496'] [data-line=runs] td")).toHaveText(["22", "31", "34", "41", "28", "19", "13"]);
  // four runs: the counts stay, the percentages do not
  await expect(run.locator("[data-row='b:fake-DEN-rb2'] [data-dir=left_end]")).toHaveText(["4", "1", "1"]);
  await expect(run.locator("[data-row='b:fake-DEN-rb2'] [data-dir=right_end]")).toHaveText(["0", "0", "0"]); // nobody ran there: a real 0, no share
  await expect(run.locator("[data-row=league] [data-dir=middle]")).toHaveText(["1,900", "740 · 39%", "400 · 21%"]);
  await expect(run.getByTestId("px-unlocated")).toContainText("3 DEN runs and 5 runs against KC have no recorded direction");
  await expect(run.locator(limit("run"))).toHaveText(LIMIT.run);

  // the three come after the run game, in order
  const order = await page.evaluate(() => ["run-context", "px-pass-rush", "px-protection", "px-run-direction"].map((t) => document.querySelector(`[data-testid=${t}]`)!.getBoundingClientRect().top + scrollY));
  expect(order[1]).toBeGreaterThan(order[0]);
  expect(order[2]).toBeGreaterThanOrEqual(order[1]);
  expect(order[3]).toBeGreaterThan(order[2]);
  await noSideways(page, "trenches-panel");
  if (isMobile) {
    // the strip scrolls inside its own box, the row's name stays in view
    const box = run.getByTestId("px-run-scroll");
    expect(await box.evaluate((b) => b.scrollWidth > b.clientWidth)).toBe(true);
    await box.evaluate((b) => (b.scrollLeft = b.scrollWidth));
    const pinned = (sel: string) => run.locator(sel).first().evaluate((th) => th.getBoundingClientRect().left - th.closest("[data-scroll]")!.getBoundingClientRect().left);
    expect(Math.abs(await pinned("[data-line=runs] th"))).toBeLessThanOrEqual(2);
    const who = await pinned("[data-testid=px-run-who]");
    expect(who).toBeGreaterThanOrEqual(0); // whose runs they are stays in view too
    expect(who).toBeLessThan(40);
    // at least three directions fit beside the pinned label
    const fit = await box.evaluate((b) => { const r = b.getBoundingClientRect(); const first = b.querySelector("[data-line=runs] th")!.getBoundingClientRect().right; b.scrollLeft = 0; return [...b.querySelectorAll("thead th")].slice(1).filter((h) => h.getBoundingClientRect().right <= r.right + 12 && h.getBoundingClientRect().left >= first - 1).length; });
    expect(fit).toBeGreaterThanOrEqual(3);
    await noSideways(page, "trenches-panel");
  }
  await expect(ev.getByTestId("px-about")).toContainText("FTN Data via nflverse (CC BY-SA 4.0)");
  await expect(ev).not.toContainText(/\b(covered|beaten|gave up)\b/i);
  await expect(ev.getByTestId("px-pass-rush")).not.toContainText(/allowed/i);
  await expect(ev.getByTestId("px-protection")).not.toContainText(/allowed/i);
});

test("the play log: nobody credited, both halves of a sack, a sack with no chart yet; eight, then all", async ({ page, context }) => {
  await api(context);
  await openTrench(page, "DEN");
  const rush = evidence(page).getByTestId("px-pass-rush");
  const plays = rush.getByTestId("px-rush-plays");
  await expect(plays).not.toHaveAttribute("open", "");
  await expect(plays.locator("summary")).toContainText("Plays the newest 11 of 96 with a credited sack or QB hit");
  await plays.locator("summary").click();
  const log = rush.getByTestId("px-rush-log").getByTestId("play");
  await expect(log).toHaveCount(8);
  await expect(log.nth(0)).toContainText("Week 15 vs LAC");
  await expect(log.nth(0)).toContainText("Q4 1:58");
  await expect(log.nth(0)).toContainText("2nd and 10");
  await expect(log.nth(0)).toContainText("L.Charger sacked at LAC 31 for -8 yards");
  await expect(log.nth(0).getByTestId("play-credit")).toHaveText("Credited: Kit Halfman (half a sack, QB hit), Cal Otherhalf (half a sack)");
  await expect(log.nth(0).getByTestId("play-charted")).toHaveText("Charted: 4 rushers, no blitz.");
  await expect(log.nth(0).getByTestId("play-fault")).toHaveText("Whose sack: Not flagged.");
  await expect(log.nth(1).getByTestId("play-credit")).toHaveText("Nobody credited");
  await expect(log.nth(1).getByTestId("play-fault")).toHaveText("Whose sack: Charted as the quarterback’s.");
  await expect(log.nth(2).getByTestId("play-credit")).toHaveText("Credited: Sol Edgerton (sack, QB hit)");
  await expect(log.nth(2).getByTestId("play-fault")).toHaveText("Whose sack: Not charted yet.");
  await expect(log.nth(2).getByTestId("play-charted")).toHaveCount(0); // no chart: nothing charted is said
  // a hit on a throw that was broken up: the play's kind is the breakup, both of his credits are said, and no sack words
  await expect(log.nth(3)).toHaveAttribute("data-kind", "pass_defense");
  await expect(log.nth(3).getByTestId("play-credit")).toHaveText("Credited: Kit Halfman (pass broken up, QB hit)");
  await expect(log.nth(3).getByTestId("play-fault")).toHaveCount(0);
  await expect(log.nth(4)).toHaveText(/Credited:\s*Sol Edgerton \(QB hit\)\s*Charted: 5 rushers, 1 blitzer\.\s*$/); // no outcome sent: none said
  await rush.getByTestId("play-all").click();
  await expect(log).toHaveCount(11);
  await expect(rush.getByTestId("play-all")).toHaveCount(0);

  // the offense's own sacks: who was credited, and whose the chart says each was
  const prot = evidence(page).getByTestId("px-protection");
  await prot.getByTestId("px-prot-plays").locator("summary").click();
  const sacks = prot.getByTestId("px-prot-log").getByTestId("play");
  await expect(sacks).toHaveCount(3);
  await expect(sacks.nth(0)).toContainText("Week 15 vs LV");
  await expect(sacks.nth(0).getByTestId("play-credit")).toHaveText("Credited: Max Raider (sack)");
  await expect(sacks.nth(0).getByTestId("play-fault")).toHaveText("Whose sack: Not charted yet.");
  await expect(sacks.nth(1).getByTestId("play-credit")).toHaveText("Nobody credited");
  await expect(sacks.nth(2).getByTestId("play-credit")).toHaveText("Credited: Bo Brown (half a sack), Dee Dawg (half a sack)");
  await expect(sacks.nth(2).getByTestId("play-charted")).toHaveText("Charted: 5 rushers, 1 blitzer.");
});

test("missing sections, a notice, a thin answer and a failed one: one quiet line each, never an error or a zero rate", async ({ page, context }) => {
  const fail = new Set<string>();
  await api(context, { fail });
  await openTrench(page, "KC");
  const ev = evidence(page);
  await expect(ev.getByTestId("px-notice")).toHaveText("Week 15 is still being loaded: these numbers stop at week 14.");
  await expect(ev.getByTestId("px-through")).toContainText("Through Week 14.");
  await expect(ev.getByTestId("px-through")).not.toContainText("Charting"); // the same week: said once
  for (const t of ["px-protection", "px-run-direction"]) {
    await expect(ev.getByTestId(t)).toHaveAttribute("data-status", "missing");
    await expect(ev.getByTestId(t).getByTestId("px-quiet")).toHaveText("Not available yet.");
    await expect(ev.getByTestId(t).locator("table")).toHaveCount(0);
  }
  // thin: the counts, a dash for every rate, no sentence
  const rush = ev.getByTestId("px-pass-rush");
  await expect(rush).toHaveAttribute("data-status", "thin");
  await expect(rush.getByTestId("px-rush-rushers").locator("[data-side=team] [data-testid=rate]")).toHaveText(["—", "—", "—"]);
  await expect(rush.getByTestId("px-words")).toHaveCount(0);
  await expect(rush).toContainText("No rusher has a credited pressure in these games.");
  await rush.getByTestId("px-rush-plays").locator("summary").click();
  await expect(rush.getByTestId("px-rush-log-empty")).toHaveText("No credited play in these games.");
  await expect(page.getByRole("alert")).toHaveCount(0);

  // the request fails: the report is whole, one quiet line where the three sections would be
  fail.add(`/api/matchups/evidence/trenches/${GAME}`);
  await page.getByTestId("report-flip").click();
  await expect(page.getByTestId("trenches-report")).toHaveAttribute("data-offense", "DEN");
  await expect(page.getByTestId("trenches-report")).toHaveAttribute("data-ready", "yes");
  await evidence(page).scrollIntoViewIfNeeded();
  await expect(evidence(page)).toHaveAttribute("data-ready", "failed");
  await expect(evidence(page).getByTestId("px-quiet")).toHaveText("Not available yet.");
  await expect(page.getByTestId("run-context")).toBeVisible();
  await expect(page.getByTestId("report-error")).toHaveCount(0);
});

test("before the data is built: the notice and one quiet line a section; no zero, no empty table, no empty list", async ({ page, context }) => {
  await api(context, { evidence: (p) => (p.includes("/evidence/trenches/") ? EMPTY_TRENCHES : p.includes("/evidence/coverage") ? emptyCoverage(new URL(p, "http://x").searchParams) : undefined) });
  await openTrench(page, "DEN");
  const ev = evidence(page);
  await expect(ev.getByTestId("px-notice")).toHaveText(NOTICE);
  await expect(ev.getByTestId("px-quiet")).toHaveText(["Not available yet.", "Not available yet.", "Not available yet."]);
  for (const t of ["px-pass-rush", "px-protection", "px-run-direction"]) await expect(ev.getByTestId(t)).toHaveAttribute("data-status", "missing");
  await expect(ev.locator("table, details:not([data-testid=px-about]), ol")).toHaveCount(0);
  await expect(ev.getByTestId("px-through")).toHaveCount(0);
  expect((await ev.locator("section").allInnerTexts()).join(" ")).not.toMatch(/\d/); // not one number, so not one zero
  await expect(page.getByRole("alert")).toHaveCount(0);

  await openCover(page, LEAN);
  const r = await receiver(page);
  await expect(r.getByTestId("px-notice")).toHaveText(NOTICE);
  await expect(r.getByTestId("px-quiet")).toHaveText(["Not available yet.", "Not available yet."]);
  await expect(r.locator("table, ol")).toHaveCount(0);
  expect((await r.locator("section").allInnerTexts()).join(" ")).not.toMatch(/\d/);
  await page.getByTestId("pairing-cb").click();
  const plays = page.getByTestId("corner-sheet").getByTestId("cx-plays");
  await expect(plays.getByTestId("px-notice")).toHaveText(NOTICE);
  await expect(plays.getByTestId("px-quiet")).toHaveText("Not available yet.");
  await expect(plays.locator("details")).toHaveCount(0);
  await expect(page.getByTestId("corner-sheet").getByTestId("cx-breakups").locator("b")).toHaveText("11"); // MX-1's own count is the board's
});

test("an answer in another shape, or with no sections at all, draws nothing false", async ({ page, context }) => {
  await api(context, { evidence: (p) => (p.includes("/evidence/trenches/") ? { version: "px1.0", offense: "DEN", defense: "KC", through: null, charted_through: null } : undefined) });
  await openTrench(page, "DEN");
  const ev = evidence(page);
  await expect(ev.getByTestId("px-quiet")).toHaveText(["Not available yet.", "Not available yet.", "Not available yet."]);
  await expect(ev.getByTestId("px-through")).toHaveCount(0);
  await expect(ev.locator("table")).toHaveCount(0);
});

test("the collapsibles are the page's own: the address, the history and the place on the page stay", async ({ page, context, isMobile }) => {
  await api(context);
  await openTrench(page, "KC");
  await page.getByTestId("report-flip").scrollIntoViewIfNeeded();
  await page.getByTestId("report-flip").click(); // a step in history: KC's offense is one Back away
  await expect(page.getByTestId("trenches-report")).toHaveAttribute("data-offense", "DEN");
  await evidence(page).scrollIntoViewIfNeeded();
  await expect(evidence(page)).toHaveAttribute("data-ready", "yes");
  const rush = evidence(page).getByTestId("px-pass-rush");
  await rush.getByTestId("px-rush-plays").locator("summary").scrollIntoViewIfNeeded();
  const before = await page.evaluate(() => ({ url: location.href, n: history.length, state: JSON.stringify(history.state) }));
  await rush.getByTestId("px-rush-plays").locator("summary").click();
  await rush.getByTestId("play-all").click();
  await rush.getByTestId("px-rusher-open").first().click();
  await evidence(page).getByTestId("px-prot-plays").locator("summary").click();
  await evidence(page).getByTestId("px-about").locator("summary").click();
  const open = await page.evaluate(() => ({ url: location.href, n: history.length, state: JSON.stringify(history.state) }));
  expect(open).toEqual(before);
  await rush.getByTestId("px-rush-plays").locator("summary").scrollIntoViewIfNeeded();
  // closed again: the same address, and the summary that was tapped is still where it was
  const top = () => rush.getByTestId("px-rush-plays").locator("summary").evaluate((s) => Math.round(s.getBoundingClientRect().top));
  const at = await top();
  const y = await page.evaluate(() => scrollY);
  await rush.getByTestId("px-rush-plays").locator("summary").evaluate((s) => (s as HTMLElement).click()); // no scrolling of the test's own
  await expect(rush.getByTestId("px-rush-plays")).not.toHaveAttribute("open", "");
  expect(await page.evaluate(() => scrollY)).toBe(y);
  await expect(rush.getByTestId("px-rush-log")).toBeHidden();
  expect(await top()).toBe(at);
  expect(await page.evaluate(() => [location.href, history.length])).toEqual([before.url, before.n]);
  if (isMobile) await noSideways(page, "trenches-panel");
  // Back is still the flip, not a collapsible
  await page.goBack();
  await expect(page.getByTestId("trenches-report")).toHaveAttribute("data-offense", "KC");
  expect(new URL(page.url()).searchParams.get("offense")).toBe("KC");
  await page.goForward();
  await expect(page.getByTestId("trenches-report")).toHaveAttribute("data-offense", "DEN");
  // the answer is kept: coming back asks nothing new, and the log starts closed
  await evidence(page).scrollIntoViewIfNeeded();
  await expect(evidence(page).getByTestId("px-rush-plays")).not.toHaveAttribute("open", "");
});

test("the corner's sheet: passes broken up as a number, a real 0, a dash; his credited plays, asked when the sheet opens", async ({ page, context, isMobile }) => {
  const calls = await api(context);
  await openCover(page, LEAN);
  expect(calls.filter((c) => c.includes("corners="))).toEqual([]); // not before the sheet
  await page.getByTestId("pairing-cb").click();
  const sheet = page.getByTestId("corner-sheet");
  await expect(sheet.getByTestId("cx-breakups").locator("b")).toHaveText("11");
  const plays = sheet.getByTestId("cx-plays");
  await expect(plays).toHaveAttribute("data-ready", "yes");
  expect(calls.filter((c) => c.includes("corners="))).toEqual([`/api/matchups/evidence/coverage?season=2026&week=16&defense=KC&corners=${encodeURIComponent(RIGHTMAN)}`]);
  await expect(plays.getByTestId("cx-plays-list")).not.toHaveAttribute("open", "");
  await expect(plays.locator("summary")).toHaveText(/His credited plays\s*2/);
  await expect(plays.getByTestId("cx-plays-totals")).toHaveText("This season before week 16: 8 plays with a pass broken up, 0 interceptions.");
  await expect(plays.locator(limit("disrupted"))).toHaveText(LIMIT.disrupted);
  const url = page.url();
  await plays.locator("summary").click();
  const log = plays.getByTestId("cx-plays-log").getByTestId("play");
  await expect(log).toHaveCount(2);
  await expect(log.nth(0)).toContainText("Week 15 vs LAC");
  await expect(log.nth(0).getByTestId("play-credit")).toHaveText("Credited: Rob Rightman (pass broken up)");
  await expect(log.nth(0).getByTestId("play-target")).toHaveText("Thrown to Ty Target (WR).");
  await expect(log.nth(0)).toContainText("Incomplete, thrown 24 yards downfield.");
  await expect(log.nth(0).getByTestId("play-charted")).toHaveText("Charted: 4 rushers, no blitz, a contested ball.");
  // the tip: both men, each with what he was credited with
  await expect(log.nth(1).getByTestId("play-credit")).toHaveText("Credited: Rob Rightman (pass broken up), Sy Safetyman (interception, pass broken up)");
  await expect(sheet).not.toContainText(/\b(covered|beaten|gave up)\b/i);
  expect(page.url()).toBe(url);
  if (isMobile) expect(await sheet.evaluate((s) => s.scrollWidth <= s.clientWidth)).toBe(true);
  await page.goBack(); // Back closes the sheet, as before
  await expect(sheet).toBeHidden();
  expect(new URL(page.url()).searchParams.get("wr")).toBe(LEAN);

  // a real zero is 0; a mart without the column is a dash; a corner the answer does not have says so quietly
  await openCover(page, SPLIT);
  await page.getByTestId("corner-row").nth(0).click();
  await expect(sheet.getByTestId("cx-breakups").locator("b")).toHaveText("0");
  await expect(sheet.getByTestId("cx-plays").locator("summary")).toHaveText(/His credited plays\s*0/);
  await sheet.getByTestId("cx-plays").locator("summary").click();
  await expect(sheet.getByTestId("cx-plays-log-empty")).toHaveText("He has no credited play in these games.");
  expect(calls.some((c) => c.includes(`defense=DEN&corners=${encodeURIComponent(LEFTFIELD)}`))).toBe(true);
  await page.keyboard.press("Escape");
  await expect(sheet).toBeHidden();
  await page.getByTestId("corner-row").nth(1).click();
  await expect(sheet.getByTestId("cx-breakups").locator("b")).toHaveText("—");
  await expect(sheet.getByTestId("cx-plays").getByTestId("px-quiet")).toHaveText("Not available yet.");
});

test("a receiver's matchup: the deep ball against this defense and the targets a defender got a hand on", async ({ page, context, isMobile }) => {
  const calls = await api(context);
  await openCover(page, LEAN);
  const r = await receiver(page);
  await expect(r).toHaveAttribute("data-ready", "yes");
  expect(calls.filter((c) => c.includes("/evidence/"))).toEqual([`/api/matchups/evidence/coverage?season=2026&week=16&defense=KC&receiver=${encodeURIComponent(LEAN)}`]);
  const deep = r.getByTestId("px-deep");
  await expect(deep.getByRole("heading", { name: "Deep ball against this defense" })).toBeVisible();
  await expect(deep).toContainText("Every pass thrown at KC, whoever the receiver: 14 games, weeks 1–9, 11–15. Through Week 15. Charting through Week 14.");
  await expect(deep.getByTestId("px-deep-rate")).toHaveText(/Thrown deep\s*10\.9%\s*52 of 478 targets\s*11\.5%\s*1,810 of 15,740 targets/);
  await expect(deep.getByTestId("px-deep-caught")).toHaveText(/Deep throws caught\s*38\.5%\s*20 of 52\s*35\.4%\s*640 of 1,810/);
  await expect(deep.getByTestId("px-deep-cpoe")).toHaveText(/Completion over expected.*\+3\.1\s*50 throws\s*0\.0\s*1,790 throws/);
  await expect(deep.getByTestId("px-deep-explosive")).toHaveText(/Catches of 20\+ yards a game\s*3\.1\s*44 in 14 games\s*3\.3\s*1,480 in all/);
  await expect(deep.getByTestId("px-deep-directions").locator("tbody tr")).toHaveText([/Left\s*18\s*7\s*15/, /Middle\s*9\s*5\s*12/, /Right\s*25\s*8\s*17/]);
  await expect(deep.locator(limit("deep"))).toHaveText(LIMIT.deep);

  const hand = r.getByTestId("px-disrupted");
  await expect(hand.getByRole("heading", { name: "Targets a defender got a hand on" })).toBeVisible();
  await expect(hand.getByTestId("px-disrupted-count")).toHaveText("9 of 120 targets to Leaner this season before week 16 had a defender credited with a breakup or an interception.");
  const log = hand.getByTestId("px-disrupted-log").getByTestId("play");
  await expect(log).toHaveCount(2);
  await expect(log.nth(0)).toContainText("Week 12 vs CLE");
  await expect(log.nth(0).getByTestId("play-vs")).toHaveCount(0);
  await expect(log.nth(0).getByTestId("play-charted")).toHaveCount(0);
  await expect(log.nth(1)).toHaveAttribute("data-vs", "yes");
  await expect(log.nth(1).getByTestId("play-vs")).toHaveText("Against KC");
  await expect(log.nth(1).getByTestId("play-credit")).toHaveText("Credited: Rob Rightman (pass broken up), Sy Safetyman (interception, pass broken up)");
  await expect(log.nth(1).getByTestId("play-target")).toHaveText("Thrown to Wes Leaner (WR).");
  await expect(hand.locator(limit("disrupted"))).toHaveText(LIMIT.disrupted);
  await expect(r).not.toContainText(/\b(covered|beaten|gave up|allowed)\b/i);
  await noSideways(page, "coverage");
  if (isMobile) {
    // on a phone the corners stay right under the matchup; the evidence comes after them
    const y = await page.evaluate(() => ["corner-panel", "receiver-evidence"].map((t) => document.querySelector(`[data-testid=${t}]`)!.getBoundingClientRect().top));
    expect(y[1]).toBeGreaterThan(y[0]);
  }

  // thin: the counts with no percentage and no completion over expected; a receiver with no such target says so
  await openCover(page, SPLIT);
  const thin = await receiver(page);
  await expect(thin.getByTestId("px-deep")).toHaveAttribute("data-status", "thin");
  await expect(thin.getByTestId("px-deep-rate")).toHaveText(/Thrown deep\s*—\s*3 of 31 targets\s*11\.5%/);
  await expect(thin.getByTestId("px-deep-caught")).toHaveText(/Deep throws caught\s*—\s*1 of 3/);
  await expect(thin.getByTestId("px-deep-cpoe")).toHaveCount(0);
  await expect(thin.getByTestId("px-deep-explosive")).toHaveText(/—\s*2 in 1 game\s*3\.3/);
  await expect(thin.getByTestId("px-deep-directions")).toHaveCount(0);
  await expect(thin.getByTestId("px-disrupted-count")).toContainText("0 of 6 targets to Split Jr. this season");
  await expect(thin.getByTestId("px-disrupted-log-empty")).toHaveText("No target of his has a credited defender in these games.");

  // missing: one quiet line a block, the matchup above untouched
  await openCover(page, FEW);
  const none = await receiver(page);
  await expect(none.getByTestId("px-quiet")).toHaveText(["Not available yet.", "Not available yet."]);
  await expect(page.getByTestId("call")).toBeVisible();
  await expect(page.getByRole("alert")).toHaveCount(0);
});

test("the coverage evidence fails: the matchup is whole and the address is untouched", async ({ page, context }) => {
  await api(context, { fail: new Set(["/api/matchups/evidence/coverage"]) });
  await openCover(page, LEAN, ME);
  const url = page.url();
  const r = await receiver(page);
  await expect(r).toHaveAttribute("data-ready", "failed");
  await expect(r.getByTestId("px-quiet")).toHaveText("Not available yet.");
  await expect(page.getByTestId("call")).toContainText("Likely");
  await page.getByTestId("pairing-cb").click();
  const sheet = page.getByTestId("corner-sheet");
  await expect(sheet.getByTestId("cx-rank")).toHaveText("No. 12 of 74");
  await expect(sheet.getByTestId("cx-plays").getByTestId("px-quiet")).toHaveText("Not available yet.");
  await expect(page.getByRole("alert")).toHaveCount(0);
  await page.keyboard.press("Escape");
  await expect(sheet).toBeHidden();
  expect(page.url()).toBe(url);
});

// ---- pictures for a person to look at: PX_SHOTS=<folder> (2x; not part of the run otherwise)
const SHOTS = process.env.PX_SHOTS;
test.describe("pictures", () => {
  test.skip(!SHOTS, "set PX_SHOTS to a folder");
  const sized = async (browser: Browser, baseURL: string | undefined, width: number) => {
    const context = await browser.newContext({ baseURL, viewport: { width, height: 900 }, deviceScaleFactor: 2, isMobile: width < 500, hasTouch: width < 500, serviceWorkers: "block" });
    await api(context);
    return { context, page: await context.newPage() };
  };
  test("trenches, the corner's sheet, the receiver's blocks", async ({ browser, baseURL, isMobile }) => {
    mkdirSync(SHOTS!, { recursive: true });
    const w = isMobile ? 390 : 1300;
    const { context, page } = await sized(browser, baseURL, w);
    await openTrench(page, "DEN");
    await evidence(page).getByTestId("px-rusher-open").first().click();
    await evidence(page).getByTestId("px-rush-plays").locator("summary").click();
    await evidence(page).getByTestId("px-prot-plays").locator("summary").click();
    await evidence(page).screenshot({ path: join(SHOTS!, `trench-evidence-${w}.png`) });
    await page.screenshot({ path: join(SHOTS!, `trench-page-${w}.png`), fullPage: true });
    await openTrench(page, "KC");
    await evidence(page).screenshot({ path: join(SHOTS!, `trench-missing-${w}.png`) });
    await openCover(page, LEAN);
    await (await receiver(page)).screenshot({ path: join(SHOTS!, `receiver-deep-${w}.png`) });
    await page.screenshot({ path: join(SHOTS!, `coverage-page-${w}.png`), fullPage: true });
    await page.getByTestId("pairing-cb").click();
    const sheet = page.getByTestId("corner-sheet");
    await sheet.getByTestId("cx-plays").locator("summary").click();
    await sheet.getByTestId("cx-plays").scrollIntoViewIfNeeded();
    await page.screenshot({ path: join(SHOTS!, `corner-sheet-${w}.png`) });
    await context.close();
  });
});
