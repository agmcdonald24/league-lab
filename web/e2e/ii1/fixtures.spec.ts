// Wave I-I (II-1): credible trades — the product and analytics handoff § 2. The Finder promotes a trade only when it beats
// BOTH teams' own best alternative (empty slots filled from the free pool for both sides) and is a plausible offer; the
// rest go behind "Explore alternatives"; "No compelling trade found" is a first-class answer with its reason. Each card
// shows the plausibility label (a plausible offer / a roster-fit idea / implausible), both lineup effects, both waiver
// alternatives, why they might consider it and reasons they might refuse — never a probability. Phone 375, desktop 1300.
//
// The answers are the API's own, recorded from a fixture API (II-1's clone league_lab_i0b for League of Scrubs, the
// Sleeper fixtures for the Test League) into web/fixtures/ii1/api_ii1.json and replayed here. Re-record:
//   (api on :8722 — scratchpad/ii1/api_ii1.sh: LEAGUE_LAB_MFL_FIXTURES / _SLEEPER_FIXTURES / _ESPN_FIXTURES / _PLAYER_IDS_CSV)
//   II1_RECORD=http://127.0.0.1:8722 FIXTURES_PORT=8622 npx playwright test --config playwright.fixtures.config.ts e2e/ii1
import { expect, test, type Page, type Route } from "@playwright/test";
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { serveFixtures } from "../fixtures";

const FILE = join(import.meta.dirname, "..", "..", "fixtures", "ii1", "api_ii1.json");
const RECORD = process.env.II1_RECORD ?? "";
type Saved = { status: number; body: unknown };
// recording merges into the file (one test at a time with -g on a slow machine); replay reads it
const saved: Record<string, Saved> = existsSync(FILE) ? (JSON.parse(readFileSync(FILE, "utf8")) as Record<string, Saved>) : {};
const MINE = /\/api\/(trades|rosters|leagues\?mfl)|mfl|1389709692405551104|9000000000000000001|1321941740235550720/i; // IT-1: + Dynasty
const WAIT = RECORD ? 900_000 : 10_000; // recording: the API answers live (minutes on a loaded machine)
test.setTimeout(RECORD ? 1_800_000 : 60_000);
const SCRUBS = "1389709692405551104";
const DYNASTY = "1321941740235550720"; // IT-1

const keyOf = (u: URL, body: string | null) => {
  const q = [...u.searchParams.entries()].sort(([a], [b]) => a.localeCompare(b));
  return u.pathname + (q.length ? `?${new URLSearchParams(q).toString()}` : "") + (body ? ` ${body}` : "");
};

async function answer(route: Route) {
  const req = route.request();
  const u = new URL(req.url());
  const body = req.method() === "POST" ? req.postData() : null;
  const key = keyOf(u, body);
  if (!MINE.test(decodeURIComponent(u.pathname + u.search))) return route.fallback();
  if (RECORD) {
    const r = await fetch(RECORD + u.pathname + u.search, body ? { method: "POST", body, headers: { "content-type": "application/json" } } : {});
    const text = await r.text();
    let parsed: unknown = text;
    try {
      parsed = JSON.parse(text);
    } catch {
      /* keep the text */
    }
    saved[key] = { status: r.status, body: parsed };
    return route.fulfill({ status: r.status, contentType: "application/json", body: text });
  }
  const s = saved[key];
  if (!s) return route.fulfill({ status: 404, contentType: "application/json", body: JSON.stringify({ error: `no fixture for ${key}` }) });
  return route.fulfill({ status: s.status, contentType: "application/json", headers: { "Cache-Control": "no-store" }, body: JSON.stringify(s.body) });
}

test.afterAll(() => {
  if (RECORD) {
    mkdirSync(dirname(FILE), { recursive: true });
    writeFileSync(FILE, JSON.stringify(saved, null, 1) + "\n");
  }
});

test.beforeEach(async ({ context, page }, info) => {
  test.skip(!RECORD && !existsSync(FILE), "no recording yet: run with II1_RECORD (see the header)");
  await serveFixtures(context);
  await context.route(/\/api\//, answer);
  if (info.project.name === "phone") await page.setViewportSize({ width: 375, height: 812 });
});

async function noSidewaysScroll(page: Page) {
  const { sw, iw } = await page.evaluate(() => ({ sw: document.documentElement.scrollWidth, iw: window.innerWidth }));
  expect(sw, "page wider than the screen").toBeLessThanOrEqual(iw);
}

const shot = (page: Page, name: string, project: string) =>
  page.screenshot({ path: join(process.env.SHOTS_DIR ?? "e2e/.out", `ii1-${name}-${project}.png`), fullPage: true });

test("Scrubs roster 2: No compelling trade found, the reason, and the trades behind Explore alternatives", async ({ page }, info) => {
  await page.goto(`/trades?league=${SCRUBS}&team=2`);
  const head = page.getByTestId("best-partner");
  await expect(head.getByTestId("no-compelling")).toHaveText("No compelling trade found.", { timeout: WAIT });
  await expect(head).toContainText("is worth proposing");
  await expect(head).toContainText("Your best move:");
  await expect(page.getByTestId("try-best")).toHaveCount(0);
  // II-6 (Wave I-J): said once — the answer above says it (with the reason and the best move); the Finder does not repeat it
  const explore = page.getByTestId("explore");
  await expect(explore).toBeVisible({ timeout: WAIT });
  await expect(page.getByTestId("finder-none")).toHaveCount(0);
  expect((await page.locator("main").innerText()).split("No compelling trade found").length - 1).toBe(1);
  expect((await page.locator("main").innerText()).split("Your best move:").length - 1).toBe(1);
  await expect(explore).toContainText("Explore alternatives");
  await explore.locator("summary").first().click();
  await expect(page.getByTestId("explore-why")).toBeVisible();
  const cards = explore.getByTestId("partner-row");
  await expect(cards.first()).toBeVisible();
  // a compact trade card on every explored trade: the label and both sides' effects; no probability anywhere
  const card = cards.first().getByTestId("trade-card");
  await expect(card.getByTestId("card-plausibility")).toHaveText(/^(Plausible offer|A roster-fit idea|Implausible)$/);
  await expect(card.getByTestId("card-your-effect")).toContainText("Your starters:");
  await expect(card.getByTestId("card-their-effect")).toContainText("starters:");
  await expect(page.locator("main")).not.toContainText(/probab|% chance|likely to accept/i);
  await noSidewaysScroll(page);
  await shot(page, "scrubs2-finder", info.project.name);
});

test("credible trades lead, each with its full card; the rest behind Explore (Forever Unclean Dynasty, roster 12)", async ({ page }, info) => {
  // IT-1: on the calculator's basis (each trade against the best waiver move searched on that basis) no Test League team
  // has a trade worth proposing at the pinned moment; Forever Unclean Dynasty's roster 12 has three (re-recorded)
  await page.goto(`/trades?league=${DYNASTY}&team=12`);
  const head = page.getByTestId("best-partner");
  await expect(head).toContainText("Best partner:", { timeout: WAIT });
  await expect(page.getByTestId("try-best")).toBeVisible();
  const finder = page.getByTestId("finder");
  const first = finder.getByTestId("partner-row").first();
  const card = first.getByTestId("trade-card");
  await expect(card.getByTestId("card-credible")).toHaveText("Beats both teams' alternatives", { timeout: WAIT });
  await expect(card.getByTestId("card-plausibility")).toHaveText(/^(Plausible offer|A roster-fit idea)$/);
  await expect(card.getByTestId("card-alternatives")).toContainText("Yours:");
  await expect(card.getByTestId("card-alternatives")).toContainText("Theirs:");
  await expect(card.getByTestId("card-alternatives")).toContainText(/claim|first come|nothing to claim/);
  await expect(card.getByTestId("card-consider")).toContainText("Why they might consider it");
  // the rest are behind Explore alternatives
  await expect(page.getByTestId("explore")).toContainText("Explore alternatives");
  await expect(page.locator("main")).not.toContainText(/probab|% chance|likely to accept/i);
  await noSidewaysScroll(page);
  await shot(page, "dynasty12-finder", info.project.name);
});

test("the calculator: a kicker for a starter is labelled implausible, from the slots and the free pool", async ({ page }, info) => {
  // IS-3: re-recorded on today's fixtures — MacZaddy's kicker is now Nick Folk (650; McLaughlin is gone), for GIBB ME
  // ANOTA ONE's starting QB (Dak Prescott); their kicker is as good as the free pool's best, so a kicker is not worth a
  // starter to them
  await page.goto(`/trade-calc?league=${SCRUBS}&team=2&partner=10&give=650&get=3294`);
  // IZ-2 (on purpose): the calculator says the card's parts in its five questions (the card is the Trade Finder's)
  await expect(page.getByTestId("five-plausibility")).toHaveText("Implausible", { timeout: WAIT });
  // December 2026: questions 2–5 sit behind the disclosures
  for (const x of ["lineups-x", "depth-x"]) await page.getByTestId(x).locator("summary").first().click();
  await expect(page.getByTestId("five-refuse")).toContainText("A K for a starter (Dak Prescott)");
  await expect(page.getByTestId("trade-alternative")).toContainText("Against your best waiver move:");
  await expect(page.getByTestId("three-ways")).toBeVisible();
  await expect(page.getByTestId("recommendation")).not.toContainText(/^Worth proposing/);
  await noSidewaysScroll(page);
  await shot(page, "scrubs2-calc-k-for-qb", info.project.name);
});
