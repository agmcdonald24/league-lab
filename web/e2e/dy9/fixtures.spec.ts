// Manager scouting on the Draft screen (the December 2026 handoff), on the two synthetic leagues — the redraft Test
// League and the Test Dynasty league — each from its own recorded answers (web/fixtures/draft-intel_<league>*.json,
// recorded by api/tests/test_dy1.py, test_dy8.py and test_dy9_scout.py): the profile leads with the observed action,
// the dynasty opportunity counts, the manager and franchise scopes, "Between my picks" (unsettled, a scenario,
// a confirmed order with a traded pick and back-to-back picks), the manager comparison, the phone's way back to
// the picked row, the Research strip, and a league switch under a slow answer.
import { expect, test, type BrowserContext, type Locator, type Page } from "@playwright/test";
import { mkdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { FIXTURES, serveFixtures, TEST_DYNASTY, TEST_LEAGUE } from "../fixtures";

const SHOTS = process.env.SHOTS_DIR ?? join(import.meta.dirname, "..", ".out");
mkdirSync(SHOTS, { recursive: true });
const shot = (page: Page, name: string, project: string, full = true) => page.screenshot({ path: join(SHOTS, `dy9_${name}_${project}.png`), fullPage: full });
// eslint-disable-next-line @typescript-eslint/no-explicit-any -- fixture JSON, read as written
const fx = (name: string) => JSON.parse(readFileSync(join(FIXTURES, name), "utf8")) as any;
const NEXT_DYNASTY = "9000000000000000061"; // the Test Dynasty league's next season: a rookie draft with its order set
const NEXT_REDRAFT = "9000000000000000071"; // the Test League's next season: a draft with its order set, empty rosters
const M3 = "u:9100000000000000103"; // Manager 3 (you in the Test League)
const M10 = "u:9100000000000000110"; // Manager 10: took Team 10 over in 2025
const NAV = 72; // the phone's bottom bar

async function tap(loc: Locator, isMobile: boolean) {
  if (isMobile) await loc.tap();
  else await loc.click();
}
async function noSidewaysScroll(page: Page) {
  const { sw, iw } = await page.evaluate(() => ({ sw: document.documentElement.scrollWidth, iw: window.innerWidth }));
  expect(sw, "page wider than the screen").toBeLessThanOrEqual(iw);
}
/** the draft-intel answers of `as` served for the league `league` (its next season's league, recorded on its own) */
const serveAs = (context: BrowserContext, league: string, as: string) =>
  context.route(/\/api\/draft-intel/, (route) => {
    const q = new URL(route.request().url()).searchParams;
    if (q.get("league") !== league || q.get("view") || q.get("order") || q.get("slot")) return route.fallback();
    return route.fulfill({ status: 200, contentType: "application/json", body: readFileSync(join(FIXTURES, `draft-intel_${as}.json`), "utf8") });
  });

test.beforeEach(async ({ context }) => {
  await serveFixtures(context);
});

test("Draft profile (redraft): the observed action and its sample lead, the league's rate for the same action, then the picks", async ({ page, isMobile }, info) => {
  const d = fx(`draft-intel_${TEST_LEAGUE}.json`);
  await page.goto(`/draft?league=${TEST_LEAGUE}&team=3`);
  const you = page.getByTestId("draft-you");
  await expect(you.getByTestId("profile-headline")).toHaveText("TE by Round 4 in 3 of 3 drafts");
  await expect(you.getByTestId("profile-sample")).toContainText("3 drafts read (2024, 2025, 2026)");
  await expect(you.getByTestId("profile-league-rate")).toContainText("League: TE by Round 4 in 7 of 30 manager-drafts");
  // the picks behind it: the player, the overall pick, the draft slot, the year, and who went next at the position
  const picks = you.getByTestId("profile-pick");
  await expect(picks).toHaveCount(3);
  await expect(picks.first()).toContainText("2024");
  await expect(picks.first()).toContainText("Ben Yurosek");
  await expect(picks.first()).toContainText("pick 23");
  await expect(picks.first()).toContainText("slot 3");
  await expect(picks.first().getByTestId("profile-next")).toContainText("Nate Adkins (pick 29)");
  // a redraft league has no opportunity counts (every manager picks in every round) and keeps its repeat picks
  await expect(you.getByTestId("profile-opportunity")).toHaveCount(0);
  await expect(you.getByTestId("profile-repeats")).toBeVisible();
  // no chip says "Flexible": a manager who repeats nothing is a counted mix, a one-draft manager is limited history
  const chips = await page.getByTestId("style-chip").allTextContents();
  expect(chips).toHaveLength(10);
  expect(chips.filter((c) => /flexible/i.test(c))).toEqual([]);
  for (const m of d.managers.filter((x: { in_league_now: boolean }) => x.in_league_now))
    await expect(page.locator(`[data-testid="profile-row"][data-key="${m.key}"]`).getByTestId("row-headline")).toContainText(m.headline.words);
  await expect(page.getByTestId("draft-answer")).toContainText("9 of 10 managers repeat one action in most drafts");
  await expect(page.getByTestId("draft-answer")).toContainText("Rounds 1–5 show how managers build their teams");
  await noSidewaysScroll(page);
  await shot(page, "profile-redraft", info.project.name);
  if (!isMobile) await expect(page.getByTestId("profile-back")).toBeHidden(); // the profile is beside the chart from 1024 px
});

test("Draft scope: by manager a predecessor's picks are never his; by franchise every manager of the roster is named with his seasons", async ({ page, isMobile }) => {
  await page.goto(`/draft?league=${TEST_LEAGUE}&team=3&m=${M10}`);
  const profile = page.getByTestId("draft-profile");
  // by manager (the default): Manager 10 took Team 10 over in 2025 — two drafts, never the 2024 one
  await expect(page.getByTestId("draft-scope").locator('[aria-pressed="true"]')).toHaveText("By manager");
  await expect(profile.getByTestId("profile-headline")).toHaveText("No QB before Round 9 in 2 of 2 drafts");
  await expect(profile.getByTestId("profile-tenure")).toContainText("2025–2026 (2 seasons)");
  await expect(profile.getByTestId("profile-tenure")).not.toContainText("Old Manager");
  await expect(page.getByTestId("draft-gone")).toContainText("Old Manager (2024)");
  // by franchise: the roster's three drafts, and both managers named with the seasons each ran it
  await tap(page.getByTestId("draft-scope").getByText("By franchise"), isMobile);
  await expect(page).toHaveURL(/scope=franchise/);
  await expect(page).not.toHaveURL(/[?&]m=/); // a manager's key is not a franchise's
  await expect(page.getByTestId("draft-scope-words")).toContainText("By franchise: every pick the roster made");
  await tap(page.locator('[data-testid="profile-row"][data-key="r:10"] button'), isMobile);
  await expect(profile.getByTestId("profile-headline")).toHaveText("No QB before Round 9 in 3 of 3 drafts");
  await expect(profile.getByTestId("profile-tenure")).toContainText("Old Manager");
  await expect(profile.getByTestId("profile-tenure")).toContainText("2024");
  await expect(profile.getByTestId("profile-tenure")).toContainText("Manager 10");
  await expect(page.getByTestId("mix-row")).toHaveCount(10);
  // a reload keeps the scope and the picked franchise
  await page.reload();
  await expect(page.getByTestId("draft-scope").locator('[aria-pressed="true"]')).toHaveText("By franchise");
  await expect(profile.getByTestId("profile-headline")).toHaveText("No QB before Round 9 in 3 of 3 drafts");
});

test("Draft profile (dynasty): firsts are counted against opportunity — picks used beside years with a first — and the verified pick moves replace repeat players", async ({ page, isMobile }, info) => {
  const d = fx(`draft-intel_${TEST_DYNASTY}.json`);
  await page.goto(`/draft?league=${TEST_DYNASTY}&team=1`);
  const you = page.getByTestId("draft-you");
  await expect(you.getByTestId("profile-headline")).toHaveText("RB or WR with 7 of 7 picks in rookie-draft rounds 1–2");
  await expect(you.getByTestId("profile-league-rate")).toContainText("League: RB or WR with 26 of 36 picks in rookie-draft rounds 1–2");
  await expect(you.getByTestId("profile-opportunity")).toContainText("4 firsts used");
  await expect(you.getByTestId("profile-qb-firsts")).toContainText("QB selected with 0 of 4 firsts, in 0 of 3 years with a first");
  await expect(you.getByTestId("profile-opportunity")).toContainText("3 of 3 years with a first");
  await expect(you.getByTestId("profile-opportunity")).toContainText("0 with missing data");
  await expect(you.getByTestId("profile-first-positions")).toContainText("3 RB");
  await expect(you.getByTestId("profile-firsts")).toContainText("Adonai Mitchell");
  await expect(you.getByTestId("profile-moves")).toContainText("Quinshon Judkins");
  await expect(you.getByTestId("profile-moves")).toContainText("Comets");
  await expect(you.getByTestId("profile-repeats")).toHaveCount(0); // a rookie is drafted once: no repeat players in a dynasty chain
  // a manager with a year without a first: the year is counted as no opportunity, never as "did not take a QB"
  const o3 = d.managers.find((m: { display_name: string }) => m.display_name === "Owner 3");
  expect(o3.opportunity.years_without_pick).toBe(1);
  await tap(page.locator(`[data-testid="profile-row"][data-key="${o3.key}"] button`), isMobile);
  const opp = page.getByTestId("draft-profile").getByTestId("profile-opportunity");
  await expect(opp).toContainText("2 firsts used");
  await expect(opp).toContainText("2 of 3 years with a first");
  await expect(opp).toContainText(`1 without one (${o3.opportunity.seasons_without_pick[0]})`);
  await expect(page.getByTestId("draft-answer")).toContainText("Rounds 1–2 show how managers build their teams");
  expect(await page.getByTestId("draft").innerText()).not.toMatch(/rounds 1–1\b/i);
  await noSidewaysScroll(page);
  await shot(page, "profile-dynasty", info.project.name);
});

test("Draft on a phone: picking a manager brings his profile to the top with a way back to his row; the chart switch is kept", async ({ page, isMobile }, info) => {
  test.skip(!isMobile, "the profile sits beside the chart from 1024 px");
  await page.goto(`/draft?league=${TEST_LEAGUE}&team=3`);
  await tap(page.getByTestId("draft-chart").getByText("QB and TE timing"), true);
  await expect(page).toHaveURL(/chart=timing/);
  const row = page.locator(`[data-testid="mix-row"][data-key="${M10}"]`);
  await row.scrollIntoViewIfNeeded();
  await tap(row, true);
  await expect(page).toHaveURL(/chart=timing/); // the switch survives the pick
  const profile = page.getByTestId("draft-profile");
  const head = profile.getByTestId("profile-headline");
  await expect(head).toHaveText("No QB before Round 9 in 2 of 2 drafts");
  // the heading is on screen, clear of the bottom bar (it used to land behind it)
  await expect(head).toBeInViewport();
  const box = (await head.boundingBox())!;
  expect(box.y + box.height).toBeLessThan(844 - NAV);
  expect(box.y).toBeGreaterThanOrEqual(0);
  await shot(page, "phone-profile", info.project.name, false);
  // and the way back: the row that was picked, in view and holding the focus
  const back = profile.getByTestId("profile-back");
  await expect(back).toHaveText(/Back to Manager 10's row/);
  await tap(back, true);
  await expect(row).toBeInViewport();
  await expect(row).toBeFocused();
  await expect(row).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByTestId("draft-rows")).toHaveAttribute("data-show", "timing");
  // from the list of profiles the way back is the list's row
  const listRow = page.locator(`[data-testid="profile-row"][data-key="${M3}"] button`);
  await listRow.scrollIntoViewIfNeeded();
  await tap(listRow, true);
  await expect(page.getByTestId("draft-you").getByTestId("profile-headline")).toBeInViewport();
  await tap(page.getByTestId("draft-you").getByTestId("profile-back"), true);
  await expect(listRow).toBeFocused();
  await noSidewaysScroll(page);
});

test("Between my picks (redraft): unsettled until Sleeper has an order; a slot of my own or last year's order is a labelled scenario, every pick simulated, needs unknown", async ({ page, isMobile }, info) => {
  await page.goto(`/draft?league=${TEST_LEAGUE}&team=3&view=between`);
  const b = page.getByTestId("between");
  await expect(b).toHaveAttribute("data-order", "unsettled");
  await expect(page.getByTestId("between-words")).toContainText("The order is unsettled");
  await expect(page.getByTestId("gap-row")).toHaveCount(0); // nothing is listed between picks that do not exist
  await expect(page.getByTestId("between-holdings")).toHaveCount(0); // a redraft league holds no future picks
  await expect(page.getByTestId("between-needs")).toContainText("Roster needs are unknown before a redraft draft");
  // the hypothetical slot is the reader's choice — never a default
  await expect(page.getByTestId("scenario-slot")).toHaveValue("");
  await page.getByTestId("scenario-slot").selectOption("4");
  await expect(page).toHaveURL(/slot=4/);
  await expect(b).toHaveAttribute("data-order", "simulated");
  await expect(page.getByTestId("between-order")).toHaveText(/simulated/i);
  await expect(page.getByTestId("between-words")).toContainText("A scenario, not the real order: you in slot 4");
  await expect(page.getByTestId("gap-pick").first()).toContainText("1.04 → 2.04");
  await expect(page.getByTestId("gap-row")).toHaveCount(12);
  await expect(page.locator('[data-testid="gap-row"]:not([data-status="simulated"])')).toHaveCount(0);
  await expect(page.getByTestId("gap-owner").first()).toContainText(/not set|nobody/i); // only my slot is set
  await expect(page.getByTestId("competition-basis")).toContainText("this counts every other manager in the league");
  expect(await b.innerText()).not.toMatch(/\d\s?%|likely|\bchance/i); // counts, never a chance
  await shot(page, "between-redraft-slot", info.project.name);
  // last year's order, repeated: every manager placed, still simulated, the needs still unknown
  await tap(page.getByTestId("scenario-last"), isMobile);
  await expect(page).toHaveURL(/order=last/);
  await expect(page).not.toHaveURL(/slot=/);
  await expect(page.getByTestId("between-words")).toContainText("the 2026 order repeated");
  await expect(page.getByTestId("gap-pick").first()).toContainText("1.03 → 2.03");
  await expect(page.getByTestId("gap-owner").first()).toContainText("Manager 4");
  await expect(page.getByTestId("gap-need").first()).toContainText("unknown (no roster before a redraft draft)");
  await expect(page.getByTestId("gap-history").first()).toContainText(/picks? in rounds 1–2 of 3 prior drafts/);
  await expect(page.locator('[data-testid="gap-row"]:not([data-status="simulated"])')).toHaveCount(0);
  // another gap, in the URL
  await tap(page.getByTestId("gap-pick").nth(1), isMobile);
  await expect(page).toHaveURL(/gap=1/);
  await expect(page.getByTestId("gap-words")).toContainText("2.03");
  // clearing it goes back to unsettled, with nothing listed
  await tap(page.getByTestId("scenario-clear"), isMobile);
  await expect(b).toHaveAttribute("data-order", "unsettled");
  await expect(page.getByTestId("gap-row")).toHaveCount(0);
  await expect(page).not.toHaveURL(/order=|slot=|gap=/);
  await noSidewaysScroll(page);
});

test("Between my picks (redraft, order set): the confirmed order, each manager between in order, needs unknown before the draft", async ({ context, page }, info) => {
  await serveAs(context, TEST_LEAGUE, NEXT_REDRAFT);
  const want = fx(`draft-intel_${NEXT_REDRAFT}.json`).between;
  await page.goto(`/draft?league=${TEST_LEAGUE}&team=3&view=between`);
  await expect(page.getByTestId("between")).toHaveAttribute("data-order", "confirmed");
  await expect(page.getByTestId("between-words")).toContainText("Confirmed order: you hold 15 picks in the 2027 draft");
  await expect(page.getByTestId("between-scenario")).toHaveCount(0); // a real order needs no scenario
  await expect(page.getByTestId("gap-pick")).toHaveCount(want.gaps.length);
  const g = want.gaps[0];
  await expect(page.getByTestId("gap-row")).toHaveCount(g.picks.length);
  await expect(page.locator('[data-testid="gap-row"][data-status="confirmed"]')).toHaveCount(g.picks.length);
  await expect(page.getByTestId("gap-owner").first()).toContainText(g.picks[0].owner.display_name);
  await expect(page.getByTestId("gap-need").first()).toContainText("unknown");
  await expect(page.getByTestId("competition-row").first()).toContainText(/\d+ of \d+/);
  await shot(page, "between-redraft-confirmed", info.project.name);
});

test("Between my picks (dynasty): the real owners with trades, back-to-back picks, roster needs and past picks at comparable cost", async ({ context, page, isMobile }, info) => {
  // before the order exists: unsettled, but who holds which pick (with the trades) is already known
  await page.goto(`/draft?league=${TEST_DYNASTY}&team=1&view=between`);
  await expect(page.getByTestId("between")).toHaveAttribute("data-order", "unsettled");
  await expect(page.getByTestId("holding-round").first()).toContainText("Round 1");
  await expect(page.getByTestId("holding-round").first()).toContainText("Aces");
  await expect(page.getByTestId("gap-row")).toHaveCount(0);
  await shot(page, "between-dynasty-unsettled", info.project.name);
  // the order set: the confirmed owners
  await serveAs(context, TEST_DYNASTY, NEXT_DYNASTY);
  const want = fx(`draft-intel_${NEXT_DYNASTY}.json`).between;
  await page.reload();
  await expect(page.getByTestId("between")).toHaveAttribute("data-order", "confirmed");
  await expect(page.getByTestId("between-words")).toContainText("Confirmed order: you hold 5 picks in the 2027 rookie draft");
  const picks = page.getByTestId("gap-pick");
  await expect(picks).toHaveCount(4);
  // picks 1.03 and 1.04 are both mine (1.04 came in a trade): back to back, nobody between
  expect(want.gaps[0].consecutive).toBe(true);
  await expect(picks.first()).toContainText("1.03 → 1.04");
  await expect(page.getByTestId("gap-words")).toContainText(/back-to-back/i);
  await expect(page.getByTestId("gap-row")).toHaveCount(0);
  // the next gap: one manager between, with his roster need and what he did at this cost before
  const ix = want.gaps.findIndex((x: { picks: { traded: boolean }[] }) => x.picks.some((p) => p.traded));
  const at = ix >= 0 ? ix : 1;
  await tap(picks.nth(at), isMobile);
  const g = want.gaps[at];
  await expect(page.getByTestId("gap-row")).toHaveCount(g.picks.length);
  await expect(page.locator('[data-testid="gap-row"][data-status="confirmed"]')).toHaveCount(g.picks.length);
  for (const [i, p] of g.picks.entries()) await expect(page.getByTestId("gap-owner").nth(i)).toContainText(p.owner.display_name); // in order, repeats included
  if (ix >= 0) await expect(page.getByTestId("gap-traded").first()).toContainText("pick, traded");
  await expect(page.getByTestId("gap-need").first()).toContainText(g.picks[0].need.words);
  await expect(page.getByTestId("gap-history").first()).toContainText(g.picks[0].history.words);
  await expect(page.getByTestId("competition-row").first()).toContainText(g.competition[0].words);
  expect(await page.getByTestId("between").innerText()).not.toMatch(/\d\s?%|likely|\bchance/i);
  await expect(page.getByTestId("between-rules")).toContainText("Comparable cost: his picks in the same round, one round earlier or one round later");
  await noSidewaysScroll(page);
  await shot(page, "between-dynasty-confirmed", info.project.name);
});

test("Compare managers (dynasty): draft return against comparable pick cost, activity by season, recurring partners with the deals, complementary needs with their date", async ({ page, isMobile }, info) => {
  const c = fx(`draft-intel_${TEST_DYNASTY}_compare.json`);
  await page.goto(`/draft?league=${TEST_DYNASTY}&team=1&view=compare`);
  await expect(page.getByTestId("draft-view").locator('[aria-pressed="true"]')).toHaveText("Compare managers");
  await expect(page.getByTestId("compare-row")).toHaveCount(c.managers.filter((m: { in_league_now: boolean }) => m.in_league_now).length);
  await expect(page.getByTestId("compare-return-words")).toContainText("value over the slot");
  await expect(page.getByTestId("compare-activity-words")).toContainText("Not served by Sleeper: 2024, 2025"); // unavailable seasons are named, never zero
  await expect(page.getByTestId("compare-scope")).toContainText("a predecessor's picks and trades are never counted");
  const detail = page.getByTestId("compare-detail");
  await expect(detail.getByTestId("detail-best")).toContainText("Ashton Jeanty");
  await expect(detail.getByTestId("detail-activity")).toContainText("2026");
  await expect(detail.getByTestId("detail-activity-unavailable")).toContainText("2024");
  // the recurring partner, and the deals behind the count: the date and what each side got
  const partner = detail.getByTestId("partner").first();
  await expect(partner).toContainText("Owner 3: 2 trades (2026)");
  await expect(partner).toContainText(/recurring/i);
  await tap(partner.locator("summary"), isMobile);
  await expect(partner.getByTestId("deal")).toHaveCount(2);
  await expect(partner.getByTestId("deal").first()).toContainText("2026-10-10");
  await expect(partner.getByTestId("deal").first()).toContainText("Owner 1 got Josh Allen (QB)");
  await expect(partner.getByTestId("deal").first()).toContainText("2028 1st");
  // a potential partner is roster counts with a date — never a guess at whether he would deal
  await expect(detail.getByTestId("fit").first()).toContainText("Owner 5");
  await expect(detail.getByTestId("fit").first()).toContainText("TE: Owner 1 has 1 for 1 slot (+2 flex), Owner 5 has 4");
  await expect(detail.getByTestId("fits-as-of")).toContainText(`Rosters as of ${c.fits.as_of}`);
  expect(await page.getByTestId("compare").innerText()).not.toMatch(/willing|likely to trade|probab/i);
  // another manager: the detail follows, with a way back to his row on a phone
  const other = page.locator('[data-testid="compare-row"]:not([data-you])').first();
  await tap(other, isMobile);
  await expect(page).toHaveURL(/cm=/);
  await expect(detail).toHaveAttribute("data-key", (await other.getAttribute("data-key"))!);
  if (isMobile) {
    await expect(detail.getByTestId("compare-back")).toBeInViewport();
    await tap(detail.getByTestId("compare-back"), true);
    await expect(other).toBeInViewport();
    await expect(other).toBeFocused();
  }
  await noSidewaysScroll(page);
  await shot(page, "compare-dynasty", info.project.name);
});

test("Compare managers (redraft): points over the round for the seasons that have points; the other seasons are unavailable, by name", async ({ page, isMobile }, info) => {
  await page.goto(`/draft?league=${TEST_LEAGUE}&team=3&view=compare`);
  await expect(page.getByTestId("compare-return-words")).toContainText("against the average of the picks of the same round");
  await expect(page.getByTestId("compare-return-unavailable")).toContainText("2024");
  await expect(page.getByTestId("compare-return-unavailable")).toContainText("2025");
  await expect(page.getByTestId("compare-row")).toHaveCount(10);
  const you = page.locator('[data-testid="compare-row"][data-you]');
  await expect(you.getByTestId("compare-return")).toHaveText("-2.3");
  await expect(you.getByTestId("compare-moves")).toHaveText("4");
  const detail = page.getByTestId("compare-detail");
  await expect(detail.getByTestId("detail-best")).toContainText("Tetairoa McMillan");
  await expect(detail.getByTestId("partner")).toHaveCount(1);
  await expect(detail.getByTestId("partner")).not.toContainText(/recurring/i); // one trade is not a pattern
  await expect(detail.getByTestId("fits-none")).toBeVisible(); // a valid zero: the rosters were read, none complements
  // back to the profiles: the view is in the URL, and Back returns to the comparison
  await tap(page.getByTestId("draft-view").getByText("Profiles"), isMobile);
  await expect(page).not.toHaveURL(/view=/);
  await expect(page.getByTestId("draft-you")).toBeVisible();
  await noSidewaysScroll(page);
  await shot(page, "compare-redraft", info.project.name);
});

test("Research strip: the open screen's tab is scrolled into view on load, on a resize and on Back, with a labelled menu of every research screen", async ({ page, isMobile }, info) => {
  const seen = async () => {
    const tab = page.getByTestId("sub-draft");
    await expect(tab).toHaveAttribute("aria-current", "page");
    await expect(tab).toBeInViewport({ ratio: 0.99 });
  };
  await page.goto(`/draft?league=${TEST_LEAGUE}&team=3`);
  await expect(page.getByTestId("draft-answer")).toBeVisible();
  await seen();
  if (isMobile) {
    // a narrower screen, then a wider one: the tab stays in view
    await page.setViewportSize({ width: 340, height: 700 });
    await seen();
    await page.setViewportSize({ width: 390, height: 844 });
    await seen();
    // the labelled menu of every research screen; the four primary destinations stay in the bottom bar
    const all = page.getByTestId("subtabs-all");
    await expect(all).toBeVisible();
    await expect(all).toHaveText(/All research/i);
    await tap(all, true);
    const menu = page.getByTestId("subtabs-all-menu");
    await expect(menu).toBeVisible();
    await expect(menu.getByTestId("all-draft")).toHaveAttribute("aria-current", "page");
    const n = await page.getByTestId("subtabs").locator("a").count();
    await expect(menu.locator("a")).toHaveCount(n);
    await shot(page, "research-menu", info.project.name, false);
    await expect(page.getByTestId("tabs").locator("a")).toHaveCount(4);
    // to another research screen from the menu, then Back: the Draft tab is in view again
    await tap(menu.locator("a").first(), true);
    await expect(page).not.toHaveURL(/\/draft/);
    await expect(page.getByTestId("subtabs").locator('[aria-current="page"]')).toBeInViewport({ ratio: 0.99 });
    await page.goBack();
    await expect(page).toHaveURL(/\/draft/);
    await seen();
  } else {
    await expect(page.getByTestId("subtabs-all")).toBeHidden(); // the row fits from 1024 px
  }
});

test("Draft: a league switch with a manager, the timing chart and the franchise scope on, both ways — a slow answer never restores the other league's managers", async ({ context, page, isMobile }) => {
  const hold: Record<string, number> = {};
  await context.route(/\/api\/draft-intel/, async (route) => {
    const ms = hold[new URL(route.request().url()).searchParams.get("league") ?? ""] ?? 0;
    if (ms) await new Promise((r) => setTimeout(r, ms));
    return route.fallback();
  });
  // both synthetic leagues in the picker (the house list has neither)
  await context.route(/\/api\/leagues(\?.*)?$/, (route) =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify([
        { league_id: TEST_LEAGUE, league_name: "Test League", season: 2026, scoring_label: "10-team redraft · half PPR", is_reference_league: false },
        { league_id: TEST_DYNASTY, league_name: "Test Dynasty", season: 2026, scoring_label: "6-team dynasty", is_reference_league: false },
      ]),
    }),
  );
  const LG: Record<string, { name: string; rows: number; key: string; who: string }> = { [TEST_LEAGUE]: { name: "Test League", rows: 10, key: "r:10", who: "Manager 10" }, [TEST_DYNASTY]: { name: "Test Dynasty", rows: 6, key: "r:3", who: "Owner 3" } };
  const shows = async (lg: string) => {
    await expect(page.getByTestId("draft")).toHaveAttribute("data-league", lg);
    await expect(page.getByTestId("draft-head")).toContainText(LG[lg].name);
    await expect(page.getByTestId("mix-row")).toHaveCount(LG[lg].rows);
    await expect(page).toHaveURL(/scope=franchise/); // the scope and the chart survive the switch …
    await expect(page).toHaveURL(/chart=timing/);
    await expect(page.getByTestId("draft-scope").locator('[aria-pressed="true"]')).toHaveText("By franchise");
    if (isMobile) await expect(page.getByTestId("draft-rows")).toHaveAttribute("data-show", "timing");
  };
  const nothingOf = async (lg: string) => {
    await expect(page.getByTestId("mix-row")).toHaveCount(0);
    await expect(page.getByTestId("profile-row")).toHaveCount(0);
    await expect(page.getByTestId("draft")).not.toContainText(LG[lg].who);
  };
  for (const [from, to] of [
    [TEST_LEAGUE, TEST_DYNASTY],
    [TEST_DYNASTY, TEST_LEAGUE],
  ]) {
    hold[from] = 0;
    hold[to] = 0;
    await page.goto(`/draft?league=${from}&scope=franchise&chart=timing&m=${LG[from].key}`);
    await shows(from);
    await expect(page.locator(`[data-testid="mix-row"][data-key="${LG[from].key}"]`)).toHaveAttribute("aria-pressed", "true");
    // 1. the other league answers slowly: while it loads, none of the first league's managers is on screen
    hold[to] = 1500;
    await page.getByTestId("pick-league").selectOption(to);
    await expect(page).toHaveURL(new RegExp(`league=${to}`));
    await expect(page).not.toHaveURL(/[?&]m=/); // … the picked manager does not: he belongs to the league that was left
    await nothingOf(from);
    await expect(page.getByTestId("loading")).toBeVisible();
    // 2. back before it lands: the first league again, and the late answer changes nothing
    await page.getByTestId("pick-league").selectOption(from);
    await shows(from);
    await page.waitForTimeout(2000);
    await shows(from);
    // 3. the switch itself, once the slow answer lands: the new league's managers, the same scope and chart
    await page.getByTestId("pick-league").selectOption(to);
    await shows(to);
    await expect(page.getByTestId("draft")).not.toContainText(LG[from].who);
  }
});

test("Draft states: a failed answer is an error with a retry, a first-year league is unavailable in words — neither is a zero", async ({ context, page }) => {
  // a first-year league: no completed draft to read — the profiles say so, and "between" stays unsettled with no scenario to copy
  await context.route(/\/api\/draft-intel/, (route) => {
    const u = new URL(route.request().url()).searchParams;
    if (u.get("league") !== TEST_LEAGUE || u.get("view")) return route.fallback();
    return route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        available: false,
        reason: "no_draft",
        words: "This league has no completed draft to read yet.",
        league_id: TEST_LEAGUE,
        league_name: "Test League",
        between: {
          ...fx(`draft-intel_${TEST_LEAGUE}.json`).between,
          scenarios: [
            { key: "last", label: "Repeat last year's order", available: false, reason: "no_prior_draft" },
            { key: "slot", label: "Choose my slot", available: false, reason: "no_prior_draft" },
          ],
          history: { drafts: 0, seasons: [], words: "No prior draft to read: a first-year league." },
        },
      }),
    });
  });
  await page.goto(`/draft?league=${TEST_LEAGUE}&team=3`);
  await expect(page.getByTestId("draft-unavailable")).toContainText("no completed draft to read yet");
  await expect(page.getByTestId("mix-row")).toHaveCount(0);
  await expect(page.getByTestId("draft-tiles")).toHaveCount(0); // no tile shows 0 for a number that does not exist
  await page.goto(`/draft?league=${TEST_LEAGUE}&team=3&view=between`);
  await expect(page.getByTestId("between")).toHaveAttribute("data-order", "unsettled");
  await expect(page.getByTestId("scenario-last")).toBeDisabled();
  await expect(page.getByTestId("scenario-slot")).toBeDisabled();
  await expect(page.getByTestId("scenario-why")).toBeVisible();
  await expect(page.getByTestId("between-rules")).toContainText("No prior draft to read: a first-year league.");
  // a failed answer: the error card with its retry, on every view that needs the answer
  await context.route(/\/api\/draft-intel/, (route) => route.fulfill({ status: 500, contentType: "application/json", body: JSON.stringify({ detail: "boom" }) }));
  await page.goto(`/draft?league=${TEST_DYNASTY}&team=1`);
  await expect(page.getByTestId("error-card")).toBeVisible();
  await expect(page.getByTestId("mix-row")).toHaveCount(0);
  await page.goto(`/draft?league=${TEST_DYNASTY}&team=1&view=compare`);
  await expect(page.getByTestId("error-card")).toBeVisible();
  await expect(page.getByTestId("compare-row")).toHaveCount(0);
});
