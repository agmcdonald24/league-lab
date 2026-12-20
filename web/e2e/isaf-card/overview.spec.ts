// ISAF player profiles, revision 2 (docs/PLAYER_CARD.md; the build brief § 1–2 and Pass C): the shared Overview top on
// fixtures — the four frozen review examples (web/fixtures/player: Washington in Forever Unclean and League of Scrubs,
// Coleman in Forever Unclean, Charbonnet locked in League of Scrubs; their film in web/fixtures/film/card), an unknown
// lineup and the fallback without `decision`, no film, a locked card without swap actions, Team → drawer → full
// profile → Back, no sideways scroll at 360 / 390 px, the first screen at 390 × 844, and a new player replacing the
// frame. Never a real video: youtube-nocookie is aborted.
//   npm run build && npx playwright test -c playwright.fixtures.config.ts e2e/isaf-card
import { expect, test, type BrowserContext, type Page } from "@playwright/test";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { DYNASTY, FIXTURES, SCRUBS, serveFixtures } from "../fixtures";
import { serveDecisions } from "../decisions-fixtures";

const PW = "00-0038606"; // Parker Washington
const JC = "00-0041496"; // Jonah Coleman
const ZC = "00-0039165"; // Zach Charbonnet (locked)
const JJ = "00-0036322"; // Justin Jefferson: an older card (no new fields), no film
const drawerAt = (league: string, team: number, gsis: string, screen = "team") =>
  screen === "team" ? `/team?league=${league}&team=${team}&pane=${gsis}` : `/players?league=${league}&team=${team}&pane=${gsis}`;

test.describe.configure({ timeout: 90_000 });
test.beforeEach(async ({ context }) => {
  await context.route(/youtube-nocookie\.com|i\.ytimg\.com/, (route) => route.abort());
  await serveFixtures(context);
  await serveDecisions(context);
});

const card = (page: Page) => page.getByTestId("pane").getByTestId("pane-card");

async function frameSrc(page: Page): Promise<string> {
  const f = page.locator("iframe");
  await expect(f).toHaveCount(1);
  return new URL((await f.getAttribute("src")) ?? "about:blank").pathname;
}

/** One card with fields replaced (a route over the fixture's). */
async function cardWith(context: BrowserContext, league: string, gsis: string, patch: (d: Record<string, unknown>) => Record<string, unknown>) {
  const d = JSON.parse(readFileSync(join(FIXTURES, "player", `${league}_${gsis}.json`), "utf8")) as Record<string, unknown>;
  await context.route(new RegExp(`/api/player/${gsis}\\?`), (route) =>
    route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(patch(d)) }),
  );
}

async function noSideways(page: Page) {
  const over = await page.evaluate(() => document.scrollingElement!.scrollWidth - document.scrollingElement!.clientWidth);
  expect(over, "the page scrolls sideways").toBeLessThanOrEqual(0);
  const pane = page.getByTestId("pane");
  if (await pane.count()) expect(await pane.evaluate((el) => el.scrollWidth - el.clientWidth)).toBeLessThanOrEqual(0);
}

test("Washington, Forever Unclean: Sleeper bench apart from the ISAF pick, both changes, film first with one credit line", async ({ page }) => {
  await page.goto(drawerAt(DYNASTY, 12, PW));
  const c = card(page);
  await expect(c.getByTestId("card-call")).toHaveText("Start Washington at WR2");
  await expect(c.getByTestId("card-sleeper")).toHaveText("Sleeper · Bench");
  await expect(c.getByTestId("card-decision-cap")).toHaveText(/ISAF pick/i);
  await expect(c.getByTestId("card-reason")).toHaveText("On your Sleeper bench. Start him over Pat Bryant and review the FLEX change.");
  await expect(c.getByTestId("card-number")).toHaveText("11.0");
  await expect(c.getByTestId("card-range")).toContainText("5–16");
  await expect(c.getByTestId("card-season")).toHaveText("16.9");
  await expect(c.getByTestId("card-action")).toHaveText("Review both changes");
  // the middle 50 % explained on a tap
  await c.getByTestId("card-range").click();
  await expect(c.getByTestId("card-range-help")).toContainText("Half his weeks land in this range");
  // the evidence: three aligned rows, one flagged change, the window and the samples
  const ev = c.getByTestId("card-evidence");
  await expect(ev.getByTestId("card-evidence-through")).toHaveText("Through Week 11");
  await expect(ev.getByRole("columnheader")).toHaveText(["Metric", "Earlier 8", "Wks 10–11"]);
  await expect(ev.getByTestId("card-evidence-row")).toHaveCount(3);
  await expect(ev.locator('[data-flag="true"]')).toHaveCount(1);
  await expect(ev.locator('[data-flag="true"]')).toHaveAttribute("data-metric", "targets");
  await expect(ev.locator('[data-metric="snap_share"] td').last()).toHaveText("80%");
  await expect(ev.getByTestId("card-evidence-takeaway")).toHaveText("ISAF projects 6.9 targets at Houston, well below his two-game average.");
  // the follow-ups: both changes (the whole action's gain), the hypothetical chain, matchup, dynasty
  const more = c.getByTestId("pane-followups");
  await more.getByText("Review both lineup changes").click();
  await expect(more.getByTestId("pane-followups-change")).toHaveText(["WR2 · Washington for Pat Bryant", "FLEX · Harrison Wallace III for Isaiah Likely"]);
  await expect(more.getByTestId("pane-followups-changes")).toContainText("Together these changes add 2.0 projected points.");
  await more.getByText("See the replacement chain").click();
  await expect(more.getByTestId("pane-followups-chain-label")).toHaveText(/Hypothetical · projections only/i);
  await expect(more.getByTestId("pane-followups-matchup")).toContainText("Matchup · Houston");
  await expect(more.getByTestId("pane-followups-dynasty")).toContainText("Dynasty · WR18");
  // the film: the full embed, one credit line, no Watch button, no routine "unconfirmed" warning
  expect(await frameSrc(page)).toBe("/embed/fixturePW11");
  await expect(page.getByTestId("pane-lead-uploader")).toContainText("Curtain Call Replays");
  await expect(page.getByTestId("pane-lead-watch")).toContainText("W11 · NYG · YouTube");
  await expect(page.getByTestId("pane-watch-film")).toHaveCount(0);
  await expect(page.getByTestId("pane-lead-frame-status")).toHaveCount(0);
  await expect(page.getByTestId("pane")).not.toContainText("Starts for you");
  await expect(page.getByTestId("pane")).not.toContainText("gives up the most");
  // the old duplicates are gone; every research tab is still there
  for (const t of ["pane-why", "pane-roster-line", "pane-reasons"]) await expect(page.getByTestId(t)).toHaveCount(0);
  await expect(page.getByTestId("drawer-tabs").getByRole("tab")).toHaveText(["Overview", "Film", "Usage", "Game log", "News"]);
  // "See targets by game" opens Usage, where the Role section now lives
  await ev.getByTestId("card-evidence-link").click();
  await expect(page.getByTestId("drawer-tab-usage")).toHaveAttribute("aria-selected", "true");
  await expect(page.getByTestId("pane-section-role")).toBeVisible();
  // the primary action goes to My Week
  await page.getByTestId("drawer-tab-overview").click();
  await expect(page.getByTestId("card-action")).toHaveAttribute("href", `/?league=${DYNASTY}&team=12`);
});

test("Washington, League of Scrubs: keep him on the bench, compare the FLEX option with the margin before rounding, no dynasty words", async ({ page }) => {
  await page.goto(drawerAt(SCRUBS, 2, PW, "players"));
  const c = card(page);
  await expect(c.getByTestId("card-call")).toHaveText("Keep Washington on the bench");
  await expect(c.getByTestId("card-sleeper")).toHaveText("Sleeper · Bench");
  await expect(c.getByTestId("card-number")).toHaveText("8.6");
  await expect(c.getByTestId("card-range")).toContainText("4–12");
  await expect(c.getByTestId("card-season")).toHaveText("13.4");
  const action = c.getByTestId("card-action");
  await expect(action).toHaveText("Compare with Coleman");
  expect(await action.getAttribute("href")).toBe(`/compare?a=${PW}&b=${JC}&league=${SCRUBS}&team=2`);
  const more = c.getByTestId("pane-followups");
  await more.getByText("Compare the FLEX option").click();
  // 13.4 − 8.6 reads 4.8 but the margin is 4.74: one more decimal
  await expect(more.getByTestId("pane-followups-compare")).toContainText("13.36");
  await expect(more.getByTestId("pane-followups-compare")).toContainText("8.62");
  await expect(more.getByTestId("pane-followups-compare")).toContainText("Coleman leads by 4.74");
  await expect(more.getByTestId("pane-followups-dynasty")).toHaveCount(0);
  await expect(page.getByTestId("pane")).not.toContainText("Dynasty value");
  await expect(more.getByTestId("pane-followups-changes")).toHaveCount(0);
});

test("Coleman, Forever Unclean: keep at RB1, the chain labelled hypothetical, fewer chances as a receiver, a link-only clip", async ({ page }) => {
  await page.goto(drawerAt(DYNASTY, 12, JC));
  const c = card(page);
  await expect(c.getByTestId("card-call")).toHaveText("Keep Coleman at RB1");
  await expect(c.getByTestId("card-sleeper")).toHaveText("Sleeper · RB1");
  await expect(c.getByTestId("card-reason")).toContainText("loses about 5.2 points without him");
  await expect(c.getByTestId("card-action")).toHaveCount(0);
  await expect(c.getByTestId("card-number")).toHaveText("15.2");
  await expect(c.getByTestId("card-evidence-headline")).toHaveText("Fewer chances as a receiver");
  await expect(c.locator('[data-testid="card-evidence-row"][data-flag="true"]')).toHaveAttribute("data-metric", "targets");
  await expect(c.getByTestId("card-evidence-through")).toHaveText("Through Week 14");
  const more = c.getByTestId("pane-followups");
  await more.getByText("See the replacement chain").click();
  await expect(more.getByTestId("pane-followups-chain")).toContainText("Ollie Gordon II moves from FLEX to RB.");
  await expect(more.getByTestId("pane-followups-chain")).toContainText("Harrison Wallace III moves from the bench to FLEX.");
  await expect(more.getByTestId("pane-followups-chain")).toContainText("about 5.2 points");
  // a clip that only plays on YouTube: the player-sized tile, no frame
  await expect(page.getByTestId("pane-lead-linkonly-tile")).toHaveAttribute("href", "https://www.youtube.com/watch?v=fixtureJC14");
  await expect(page.locator("iframe")).toHaveCount(0);
  await expect(page.getByTestId("pane")).not.toContainText("Starts for you");
});

test("Charbonnet locked: no swap actions, the pregame projection labelled, the latest game update, his film", async ({ page }) => {
  await page.goto(drawerAt(SCRUBS, 2, ZC, "players"));
  const c = card(page);
  await expect(c.getByTestId("card-call")).toHaveText("Locked in your RB2 slot");
  await expect(c.getByTestId("card-sleeper")).toHaveText("Sleeper · RB2 · Locked");
  await expect(c.getByTestId("card-decision-cap")).toHaveText(/Game status/i);
  await expect(c.getByTestId("card-forecast")).toContainText("Pregame proj.");
  await expect(c.getByTestId("card-number")).toHaveText("12.7");
  await expect(c.getByTestId("card-season")).toHaveText("12.1");
  await expect(c.getByTestId("card-range")).toHaveCount(0);
  await expect(c.getByTestId("card-action")).toHaveCount(0);
  for (const k of ["changes", "chain", "compare"]) await expect(c.getByTestId(`pane-followups-${k}`)).toHaveCount(0);
  await expect(c.getByTestId("card-update")).toContainText("Latest game update");
  await expect(c.getByTestId("card-update")).toContainText("concussion");
  await expect(c.getByTestId("card-status")).toHaveText("Questionable");
  await expect(c.getByTestId("card-evidence")).toHaveCount(0); // no evidence sent: no block
  expect(await frameSrc(page)).toBe("/embed/fixtureZC14");
  await expect(page.getByTestId("pane-lead-uploader")).toContainText("Hall Highlights");
});

test("an unknown lineup says so; without `decision` the roster words in a neutral box, never “Starts for you”", async ({ page, context }) => {
  await cardWith(context, DYNASTY, PW, (d) => {
    const dec = d.decision as Record<string, unknown>;
    return { ...d, decision: { ...dec, sleeper: { known: false, slot: null, platform: "Sleeper", words: "Lineup unavailable" } } };
  });
  await page.goto(drawerAt(DYNASTY, 12, PW));
  await expect(card(page).getByTestId("card-sleeper")).toHaveText("Lineup unavailable");
  await expect(card(page).getByTestId("card-call")).toHaveText("Start Washington at WR2");

  await context.unrouteAll({ behavior: "ignoreErrors" });
  await context.route(/youtube-nocookie\.com|i\.ytimg\.com/, (route) => route.abort());
  await serveFixtures(context);
  await serveDecisions(context);
  await cardWith(context, DYNASTY, PW, (d) => ({ ...d, decision: null, forecast: null, evidence: null, game: null, matchup_line: null }));
  await page.goto(`/players?league=${DYNASTY}&team=12&pane=${PW}`);
  const c = card(page);
  await expect(c.getByTestId("card-decision")).toHaveAttribute("data-kind", "fallback");
  await expect(c.getByTestId("card-call")).toHaveText("Week 15 outlook");
  await expect(c.getByTestId("card-reason")).toHaveText(/^ISAF's projected lineup has him at WR2 this week/);
  await expect(c.getByTestId("card-sleeper")).toHaveText("Lineup unavailable");
  await expect(c.getByTestId("card-action")).toHaveCount(0);
  await expect(c.getByTestId("card-evidence")).toHaveCount(0);
  await expect(c.getByTestId("card-number")).toHaveText("11.0"); // the card's own projection
  await expect(page.getByTestId("pane")).not.toContainText("Starts for you");
});

test("an older card with no film: no frame, no skeleton left behind; the fallback box", async ({ page }) => {
  await page.goto(drawerAt(SCRUBS, 2, JJ, "players"));
  const c = card(page);
  await expect(c.getByTestId("card-decision")).toBeVisible();
  await expect(c.getByTestId("card-decision")).toHaveAttribute("data-kind", "fallback");
  await expect(c.getByTestId("pane-lead-loading")).toHaveCount(0);
  await expect(c.getByTestId("pane-lead")).toHaveCount(0);
  await expect(page.locator("iframe")).toHaveCount(0);
  await expect(page.getByTestId("pane")).not.toContainText("Starts for you");
});

test("the full page: the same decision; from 1024 px the film beside it; league · scoring · week once", async ({ page, isMobile }) => {
  await page.goto(`/player/${PW}?league=${DYNASTY}&team=12`);
  const h = page.getByTestId("player-header");
  await expect(h.getByTestId("card-call")).toHaveText("Start Washington at WR2");
  await expect(h.getByTestId("card-sleeper")).toHaveText("Sleeper · Bench");
  await expect(h.getByTestId("player-top-context")).toHaveText("Forever Unclean Dynasty · PPR · Week 15");
  await expect(page.getByTestId("player-roster-line")).toHaveCount(0);
  await expect(page.getByTestId("player-reasons")).toHaveCount(0);
  expect(await frameSrc(page)).toBe("/embed/fixturePW11"); // one frame: the catalogue below drives it
  await expect(page.getByTestId("player-film-plays-above")).toBeVisible();
  const film = (await h.getByTestId("player-lead").boundingBox())!;
  const dec = (await h.getByTestId("card-decision").boundingBox())!;
  if (isMobile) expect(dec.y).toBeGreaterThan(film.y + film.height - 1);
  else {
    expect(dec.x).toBeGreaterThan(film.x + film.width - 1);
    expect(Math.abs(dec.y - film.y)).toBeLessThan(4);
  }
  // usage and the game log, full width, under the top
  await expect(page.getByTestId("player-usage")).toBeAttached();
  await h.getByTestId("card-evidence-link").click();
  await expect(page.getByTestId("player-usage")).toBeInViewport();
});

test("Team → drawer → full profile → Back keeps the list position", async ({ page }) => {
  await page.goto(`/team?league=${DYNASTY}&team=12`);
  await expect(page.getByTestId("roster-section-bench")).toBeVisible();
  const link = page.getByTestId("team").locator("a", { hasText: "Parker Washington" }).filter({ visible: true }).first();
  await link.scrollIntoViewIfNeeded();
  await page.evaluate(() => window.scrollBy(0, 120));
  const y0 = await page.evaluate(() => window.scrollY);
  await link.click();
  await expect(page.getByTestId("pane")).toHaveAttribute("data-gsis", PW);
  await expect(card(page).getByTestId("card-call")).toHaveText("Start Washington at WR2");
  await page.getByTestId("pane-full").click();
  await expect(page).toHaveURL(new RegExp(`/player/${PW}\\?`));
  await expect(page.getByTestId("player-header").getByTestId("card-call")).toHaveText("Start Washington at WR2");
  await page.getByTestId("back").click();
  await expect(page).toHaveURL(/\/team\?/);
  await expect(page.getByTestId("team")).toBeVisible();
  await expect.poll(() => page.evaluate(() => window.scrollY)).toBeGreaterThan(y0 - 6);
  expect(Math.abs((await page.evaluate(() => window.scrollY)) - y0)).toBeLessThanOrEqual(6);
});

for (const w of [360, 390]) {
  test(`${w} px: no sideways scroll on the drawer or the full page`, async ({ page }) => {
    await page.setViewportSize({ width: w, height: 800 });
    for (const [league, team, gsis, screen] of [
      [DYNASTY, 12, PW, "team"],
      [DYNASTY, 12, JC, "team"],
      [SCRUBS, 2, ZC, "players"],
    ] as const) {
      await page.goto(drawerAt(league, team, gsis, screen));
      await expect(card(page).getByTestId("card-call")).toBeVisible();
      await page.getByTestId("pane-followups").locator("summary").first().click();
      await noSideways(page);
      await page.goto(`/player/${gsis}?league=${league}&team=${team}`);
      await expect(page.getByTestId("player-header").getByTestId("card-call")).toBeVisible();
      await noSideways(page);
    }
  });
}

test("390 × 844: film, its credit, the Sleeper state, the call and the projection on the first screen", async ({ page, isMobile }) => {
  test.skip(!isMobile, "phone layout");
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(drawerAt(DYNASTY, 12, PW));
  const c = card(page);
  await expect(c.getByTestId("card-call")).toBeVisible();
  await frameSrc(page);
  for (const id of ["pane-lead-frame", "pane-lead-now", "card-sleeper", "card-call", "card-number"]) {
    const b = (await page.getByTestId(id).first().boundingBox())!;
    expect(b, id).not.toBeNull();
    expect(b.y + b.height, `${id} ends below the first screen`).toBeLessThanOrEqual(844);
    expect(b.y, id).toBeGreaterThanOrEqual(0);
  }
  const fr = (await page.getByTestId("pane-lead-frame").boundingBox())!;
  expect(fr.height).toBeGreaterThanOrEqual(200);
  expect(fr.y).toBeLessThan((await c.getByTestId("card-decision").boundingBox())!.y); // film first
});

test("changing players replaces the frame (the last video stops)", async ({ page }) => {
  await page.goto(drawerAt(SCRUBS, 2, PW, "players"));
  expect(await frameSrc(page)).toBe("/embed/fixturePW11");
  const old = await page.locator("iframe").elementHandle();
  await page.evaluate((gsis) => {
    const u = new URL(location.href);
    u.searchParams.set("pane", gsis);
    history.pushState(history.state, "", u.pathname + u.search);
    dispatchEvent(new PopStateEvent("popstate", { state: history.state }));
  }, ZC);
  await expect(page.getByTestId("pane")).toHaveAttribute("data-gsis", ZC);
  await expect(card(page).getByTestId("card-call")).toHaveText("Locked in your RB2 slot");
  expect(await frameSrc(page)).toBe("/embed/fixtureZC14");
  expect(await old!.evaluate((el) => el.isConnected)).toBe(false);
});
