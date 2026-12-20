// ---- PR 1 (ISAF mobile navigation · roster first, the archive apparent): Team opens on the roster with its starters on
// the first screen, one tap to Team Film (NFL · the season · My team · every week), Every roster on League, another
// manager's roster marked as such, the Film Room's "All weeks" with its count (a week with nothing included), and the
// roster's place and filters kept through a player's card, its Film tab and Back.
//   npm run build && npx playwright test --config playwright.fixtures.config.ts e2e/pr1/team.spec.ts
import { expect, test, type Page } from "@playwright/test";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { serveDecisions } from "../decisions-fixtures";
import { DYNASTY, SCRUBS, serveFixtures, TEST_LEAGUE } from "../fixtures";

const SHOTS = process.env.SHOTS_DIR ?? join(import.meta.dirname, "..", ".out");
const shot = (page: Page, name: string, project: string) => page.screenshot({ path: join(SHOTS, `pr1-${name}-${project}.png`) });

test.beforeEach(async ({ context }) => {
  await context.route(/youtube-nocookie\.com/, (route) => route.abort());
  await serveFixtures(context);
  await serveDecisions(context); // /api/team, /api/league and the other decision screens
});

async function noSidewaysScroll(page: Page) {
  const { sw, iw } = await page.evaluate(() => ({ sw: document.documentElement.scrollWidth, iw: window.innerWidth }));
  expect(sw, "page wider than the screen").toBeLessThanOrEqual(iw);
}

for (const [league, team, name] of [
  [DYNASTY, 12, "dynasty"],
  [SCRUBS, 2, "redraft"],
] as const) {
  test(`Team (${name}): the roster first — starters on the first screen, then bench, IR, taxi; analysis collapsed`, async ({ page }, info) => {
    await page.goto(`/team?league=${league}&team=${team}`);
    await expect(page.getByTestId("team-label")).not.toContainText("My Team"); // the heading names the team: no second line
    await expect(page.getByTestId("team-name")).toBeVisible();
    const starters = page.getByTestId("roster-section-starters");
    await expect(starters).toBeVisible();
    // the first starter is on the first screen (390 × 844 on the phone project), not thousands of pixels down
    const first = await page.getByTestId("roster-starter").first().boundingBox();
    const vh = page.viewportSize()!.height;
    expect(first, "a starter row").not.toBeNull();
    expect(first!.y + first!.height).toBeLessThanOrEqual(vh);
    await expect(page.getByTestId("roster-section-bench")).toBeVisible();
    if (league === DYNASTY) {
      await expect(page.getByTestId("roster-section-ir")).toContainText("IR");
      await expect(page.getByTestId("roster-section-taxi")).toContainText("Taxi squad");
      await expect(page.getByTestId("roster-section-taxi").getByTestId("roster-unplayable")).toHaveCount(3);
    } else {
      await expect(page.getByTestId("roster-section-taxi")).toHaveCount(0); // a redraft league has no taxi squad
    }
    // Team film one tap away in the header's row — not repeated in the head (ISAF build review §2); the analysis is there, collapsed
    await expect(page.getByTestId("sub-teamfilm")).toBeVisible();
    await expect(page.getByTestId("team-film-link")).toHaveCount(0);
    await expect(page.getByTestId("team-watchlist-link")).toHaveCount(0);
    await expect(page.getByTestId("team-analysis")).toBeVisible();
    await expect(page.getByTestId("team-tiles")).toBeHidden();
    await expect(page.getByTestId("team-league")).toHaveCount(0); // Every roster lives on League now
    await noSidewaysScroll(page);
    await shot(page, `team-${name}`, info.project.name);
    await page.getByTestId("team-analysis").locator("summary").first().click();
    await expect(page.getByTestId("team-tiles")).toBeVisible();
    await expect(page.getByTestId("team-slots")).toBeVisible();
  });
}

test("Team Film: one tap opens NFL, the season, My team, every week; games counted apart from videos", async ({ page }, info) => {
  await page.goto(`/team?league=${DYNASTY}&team=12`);
  await expect(page.getByTestId("team-name")).toBeVisible();
  await page.getByTestId("sub-teamfilm").click(); // ISAF build review §2: the header's row is the one Team film link
  await expect(page).toHaveURL(/\/film\?/);
  const url = new URL(page.url());
  expect(url.searchParams.get("season")).toBe("2026");
  expect(url.searchParams.get("week")).toBe("all");
  expect(url.searchParams.get("scope")).toBe("my_team");
  expect(url.searchParams.get("league")).toBe(DYNASTY);
  expect(url.searchParams.get("team")).toBe("12");
  expect(url.searchParams.get("level") ?? "nfl").toBe("nfl"); // NFL (the header's Team film says so)
  await expect(page.getByTestId("film-scope-my_team")).toHaveAttribute("aria-pressed", "true");
  // the fixture roster (Allen, Cook) has film only in older weeks: 14, 12 and 2 — all three games, every week
  await expect(page.getByTestId("film-list").getByTestId("film-row")).toHaveCount(3);
  await expect(page.getByTestId("film-answer")).toHaveText("3 games · 3 videos · NFL · 2026, every week");
  await expect(page.getByTestId("film-all-weeks")).toHaveCount(0); // already every week
  await shot(page, "team-film", info.project.name);
  // Back returns to the roster
  await page.goBack();
  await expect(page).toHaveURL(/\/team\?/);
  await expect(page.getByTestId("roster-section-starters")).toBeVisible();
});

test("Film only in an older week: an explicit week stays, with All weeks and its count; the general room keeps the latest week", async ({ page }, info) => {
  const CTX = `league=${TEST_LEAGUE}&team=3`;
  // the general Film Room: the latest week with film, automatically
  await page.goto(`/film?${CTX}`);
  await expect(page).toHaveURL(/week=15/);
  await expect(page).toHaveURL(/auto=1/);
  await expect(page.getByTestId("film-all-weeks-count")).toHaveText(/^·\s*\d+$/);
  // My team in that week: nothing — the archive is one tap away, counted
  await page.getByTestId("film-scope-my_team").click();
  await expect(page.getByTestId("film-empty")).toBeVisible();
  await expect(page.getByTestId("film-empty-all-weeks")).toHaveText("All weeks · 3 games");
  await expect(page.getByTestId("film-all-weeks-count")).toHaveText(/^·\s*3$/);
  // an explicitly chosen week stays chosen, even with nothing in it
  await page.getByTestId("film-week").selectOption("15");
  await expect(page).toHaveURL(/week=15/);
  await expect(page).not.toHaveURL(/auto=1/);
  await expect(page.getByTestId("film-empty-all-weeks")).toHaveText("All weeks · 3 games");
  await page.reload();
  await expect(page).toHaveURL(/week=15/);
  await expect(page.getByTestId("film-empty")).toBeVisible();
  await shot(page, "film-empty-week", info.project.name);
  await page.getByTestId("film-empty-all-weeks").click();
  await expect(page).toHaveURL(/week=all/);
  await expect(page.getByTestId("film-list").getByTestId("film-row")).toHaveCount(3);
  await expect(page.getByTestId("film-answer")).toContainText("3 games · 3 videos");
  // a week with film for My team: picked explicitly, it stays (no widening, no automatic jump)
  await page.getByTestId("film-week").selectOption("14");
  await expect(page.getByTestId("film-list").getByTestId("film-row")).toHaveCount(1);
  await expect(page).toHaveURL(/week=14/);
  await expect(page.getByTestId("film-all-weeks-count")).toHaveText(/^·\s*3$/);
});

test("a league change recomputes the results and keeps My team and All weeks", async ({ page }) => {
  const asked: string[] = [];
  page.on("request", (r) => {
    if (r.url().includes("/api/film/groups")) asked.push(r.url());
  });
  await page.goto(`/film?league=${DYNASTY}&team=12&season=2026&week=all&scope=my_team`);
  await expect(page.getByTestId("film-list").getByTestId("film-row")).toHaveCount(3);
  expect(asked.some((u) => u.includes(`league=${DYNASTY}`) && u.includes("scope=my_team"))).toBe(true);
  // the switcher rewrites the league and team in place (the app's own setParams)
  asked.length = 0;
  await page.evaluate(
    ([l]) => {
      const u = new URL(location.href);
      u.searchParams.set("league", l);
      u.searchParams.set("team", "2");
      history.pushState(history.state, "", u.pathname + u.search);
      dispatchEvent(new PopStateEvent("popstate", { state: history.state }));
    },
    [SCRUBS],
  );
  await expect.poll(() => asked.some((u) => u.includes(`league=${SCRUBS}`) && u.includes("team=2") && u.includes("scope=my_team"))).toBe(true);
  const url = new URL(page.url());
  expect(url.searchParams.get("scope")).toBe("my_team");
  expect(url.searchParams.get("week")).toBe("all");
  expect(url.searchParams.get("season")).toBe("2026");
  await expect(page.getByTestId("film-list").getByTestId("film-row")).toHaveCount(3);
});

test("Every roster on League; another manager's roster is marked and never changes My Team", async ({ page }, info) => {
  await page.goto(`/league?league=${DYNASTY}&team=12`);
  await page.getByTestId("league-views-rosters").click();
  await expect(page).toHaveURL(/view=rosters/);
  const bars = page.getByTestId("league-bar");
  await expect(bars).toHaveCount(12);
  await expect(page.locator('[data-testid="league-bar"][data-yours="1"]')).toHaveCount(1);
  await page.locator('[data-testid="league-bar"][data-roster="8"]').click();
  await expect(page).toHaveURL(/\/team\?/);
  const url = new URL(page.url());
  expect(url.searchParams.get("roster")).toBe("8");
  expect(url.searchParams.get("team")).toBe("12"); // My Team unchanged
  await expect(page.getByTestId("team")).toHaveAttribute("data-viewing", "other");
  await expect(page.getByTestId("team-label")).toContainText("Another manager's roster");
  await expect(page.getByTestId("team-other")).toContainText("does not change it");
  await expect(page.getByTestId("team-film-link")).toHaveCount(0);
  await expect(page.getByTestId("roster-section-starters")).toBeVisible();
  await shot(page, "team-other", info.project.name);
  await page.getByTestId("team-back-mine").click();
  await expect(page.getByTestId("team")).toHaveAttribute("data-viewing", "mine");
  await expect(page.getByTestId("team-label")).not.toContainText("Another manager");
  expect(new URL(page.url()).searchParams.get("roster")).toBeNull();
});

test("Back from a player's Film tab returns to the same roster position and filters", async ({ page }) => {
  await page.goto(`/team?league=${DYNASTY}&team=12&roster=8`);
  await expect(page.getByTestId("roster-section-bench")).toBeVisible();
  const row = page.getByTestId("roster-section-bench").getByTestId("roster-bench").nth(3);
  await row.scrollIntoViewIfNeeded();
  await page.evaluate(() => window.scrollBy(0, 120));
  const y0 = await page.evaluate(() => window.scrollY);
  expect(y0).toBeGreaterThan(100);
  const before = page.url();
  await row.locator("a").first().click();
  await expect(page).toHaveURL(/pane=/);
  const film = page.getByTestId("drawer-tab-film");
  await expect(film).toBeVisible();
  await film.click();
  await expect(film).toHaveAttribute("aria-selected", "true");
  // Back (as many steps as the drawer took) lands on the roster as it was
  for (let i = 0; i < 3 && page.url() !== before; i++) await page.goBack();
  expect(page.url()).toBe(before);
  await expect(page.getByTestId("team-label")).toContainText("Another manager's roster");
  await expect.poll(() => page.evaluate(() => window.scrollY)).toBeGreaterThan(y0 - 4);
  expect(Math.abs((await page.evaluate(() => window.scrollY)) - y0)).toBeLessThanOrEqual(4);
});

// ---- ISAF build review 2026-12-19 §2: Team mounts PR 3's My Picks after the roster (dynasty only) with a "My picks"
// jump link in the head; the module follows a league switch, the way back and another manager's roster, and keeps the
// selected manager and the league's Superflex boards on its links. The tab's title follows every route change.
const inPlace = (page: Page, params: Record<string, string | null>) =>
  page.evaluate((p) => {
    const u = new URL(location.href);
    for (const [k, v] of Object.entries(p)) {
      if (v === null) u.searchParams.delete(k);
      else u.searchParams.set(k, v);
    }
    history.pushState(history.state, "", u.pathname + u.search);
    dispatchEvent(new PopStateEvent("popstate", { state: history.state }));
  }, params);

test("Team: My picks after the roster on a dynasty roster, never on a redraft one; refetched on league and roster change", async ({ page }, info) => {
  const asked: string[] = [];
  page.on("request", (r) => {
    if (r.url().includes("/api/team/picks")) asked.push(new URL(r.url()).search);
  });
  await page.goto(`/team?league=${DYNASTY}&team=12`);
  const link = page.getByTestId("team-picks-link");
  await expect(link).toHaveText(/My picks/);
  const card = page.getByTestId("team-picks").getByTestId("my-picks");
  await expect(card).toBeVisible();
  await expect(card.getByTestId("my-picks-format")).toHaveText("Superflex boards");
  const s27 = card.locator('[data-testid="my-picks-season"][data-season="2027"]');
  await expect(s27.getByTestId("my-picks-summary")).toHaveText("4 picks · 1 acquired · 1 traded away · net even");
  await expect(s27.locator('[data-testid="my-pick"][data-origin="acquired"]').getByTestId("my-pick-origin")).toHaveText("· from Them GriDDy Njigba’s");
  await expect(s27.getByTestId("my-pick-away")).toHaveText(/Own 2027 3rd\s*→\s*traded to\s*Taco Corp\./);
  // after the roster (the module sits under it in the same column)
  const rosterBox = (await page.getByTestId("team-roster").boundingBox())!;
  expect((await card.boundingBox())!.y).toBeGreaterThan(rosterBox.y + rosterBox.height - 1);
  // the board link keeps the league, My Team and the league's format
  const board = new URL((await s27.getByTestId("my-pick-board").first().getAttribute("href"))!, "http://x");
  expect(board.pathname).toBe("/prospects");
  expect(board.searchParams.get("format")).toBe("superflex");
  expect(board.searchParams.get("league")).toBe(DYNASTY);
  expect(board.searchParams.get("team")).toBe("12");
  // the jump link scrolls the module into view without adding a "#" to the URL
  await link.click();
  await expect(card).toBeInViewport();
  expect(page.url()).not.toContain("#");
  await noSidewaysScroll(page);
  await shot(page, "team-my-picks", info.project.name);
  expect(asked.filter((q) => q.includes(`league=${DYNASTY}`) && q.includes("team=12")).length).toBeGreaterThanOrEqual(1);

  // switch to the redraft league: no module, no link, nothing asked
  asked.length = 0;
  await inPlace(page, { league: SCRUBS, team: "2" });
  await expect(page.getByTestId("team-name")).toHaveText("MacZaddy");
  await expect(page.getByTestId("team-picks")).toHaveCount(0);
  await expect(page.getByTestId("team-picks-link")).toHaveCount(0);
  expect(asked).toEqual([]);

  // back to the dynasty: the module again, Shake & Bake's picks
  await page.goBack();
  await expect(page.getByTestId("team-name")).toHaveText("Shake & Bake");
  await expect(card.locator('[data-testid="my-picks-season"][data-season="2027"]').getByTestId("my-picks-summary")).toHaveText(
    "4 picks · 1 acquired · 1 traded away · net even",
  );

  // another manager's roster (Taco Corp., who holds Shake & Bake's 3rd): refetched for roster 8, My Team kept on the links
  asked.length = 0;
  await inPlace(page, { roster: "8" });
  await expect(page.getByTestId("team")).toHaveAttribute("data-viewing", "other");
  await expect(page.getByTestId("team-picks-link")).toHaveText(/Their picks/);
  await expect(card.locator("h2")).toHaveText("Taco Corp.'s picks");
  const t27 = card.locator('[data-testid="my-picks-season"][data-season="2027"]');
  await expect(t27.locator('[data-testid="my-pick"][data-origin="acquired"]').getByTestId("my-pick-origin")).toHaveText("· from Shake & Bake");
  await expect(card.getByTestId("my-picks-format")).toHaveText("Superflex boards");
  expect(asked.some((q) => q.includes(`league=${DYNASTY}`) && q.includes("team=8"))).toBe(true);
  const other = new URL((await t27.getByTestId("my-pick-board").first().getAttribute("href"))!, "http://x");
  expect(other.searchParams.get("team")).toBe("12"); // My Team, not the roster on screen
  expect(other.searchParams.get("format")).toBe("superflex");
  expect(new URL(page.url()).searchParams.get("team")).toBe("12");
});

test("the tab's title follows every route change (a prospect's profile does not stay on Dynasty Values or Team)", async ({ page }) => {
  await page.goto(`/prospects?league=${DYNASTY}&team=12`);
  await expect(page.getByTestId("prospects")).toBeVisible();
  await expect(page).toHaveTitle(/Draft Class · isuckatfantasy$/);
  // open the first prospect's profile: his name in the tab
  await page.getByTestId("prospects").locator('a[href^="/prospects/"]').first().click();
  await expect(page).toHaveTitle(/Rookie Big Board$/);
  // leave it: Dynasty Values, then Team, each its own title
  await page.evaluate(() => {
    history.pushState(history.state, "", `/dynasty${location.search}`);
    dispatchEvent(new PopStateEvent("popstate", { state: history.state }));
  });
  await expect(page).toHaveTitle("Dynasty Values · isuckatfantasy");
  await page.evaluate(() => {
    history.pushState(history.state, "", `/team${location.search}`);
    dispatchEvent(new PopStateEvent("popstate", { state: history.state }));
  });
  await expect(page).toHaveTitle("Team · isuckatfantasy");
});

// ---- ISAF build review 2026-12-19 §1: the roster defaults to the lineup SUBMITTED in Sleeper (when the answer carries
// it), with when it was read; our projected lineup is the "Recommended" view, labelled as ours. The recorded answer is
// given a submitted lineup that benches two of our projected starters and starts two of our bench players.
test("Team: the submitted lineup by default, the projected one as Recommended", async ({ page }) => {
  const ans = JSON.parse(readFileSync(join(import.meta.dirname, "..", "..", "fixtures", `team_${DYNASTY}_12.json`), "utf8"));
  type Row = { role: string; sleeper_id: string | null; slot: string | null; slot_type: string | null; player_name: string | null };
  const roster = ans.roster as Row[];
  const ours = roster.filter((r) => r.role === "starter" && r.sleeper_id);
  const bench = roster.filter((r) => r.role === "bench" && r.sleeper_id);
  expect(ours.length).toBeGreaterThan(2);
  expect(bench.length).toBeGreaterThan(1);
  const benched = ours.slice(-2);
  const started = bench.slice(0, 2);
  const lineup = [...ours.slice(0, -2), ...started];
  lineup.forEach((r, i) => Object.assign(r, { submitted: true, submitted_slot: (i < ours.length - 2 ? r.slot_type : benched[i - (ours.length - 2)].slot_type) ?? null, submitted_index: i }));
  for (const r of roster) if (!lineup.includes(r)) Object.assign(r, { submitted: false, submitted_slot: null, submitted_index: null });
  ans.submitted = { known: true, source: "provider", fetched_at: "2026-12-20T16:05:00+00:00", platform_name: "Sleeper", n_differ: 2, default_view: "submitted", words: "Your Sleeper lineup as submitted." };
  await page.route(new RegExp(`/api/team\\?league=${DYNASTY}&team=12$`), (route) => route.fulfill({ json: ans }));
  await page.goto(`/team?league=${DYNASTY}&team=12`);
  await expect(page.getByTestId("roster-lineup-words")).toHaveText("Submitted · Your Sleeper lineup as submitted, read Sun 11:05 AM ET.");
  await expect(page.getByTestId("roster-view-submitted")).toHaveAttribute("aria-pressed", "true");
  const st = page.getByTestId("roster-section-starters");
  for (const r of started) await expect(st).toContainText(r.player_name!);
  for (const r of benched) {
    await expect(st).not.toContainText(r.player_name!);
    await expect(page.getByTestId("roster-section-bench")).toContainText(r.player_name!);
  }
  // ISAF Week & Team: no contrary "we'd start / bench him" text; this answer has no shared recommendation, so the
  // projected best lineup is called what it is
  await expect(page.locator("main")).not.toContainText("we'd bench him");
  await expect(page.locator("main")).not.toContainText("we'd start him");
  await expect(page.getByTestId("roster-view-recommended")).toHaveText("Highest projection");
  await page.getByTestId("roster-view-recommended").click();
  await expect(page.getByTestId("roster-lineup-words")).toContainText("Highest projection — the most projected points on paper.");
  for (const r of benched) await expect(page.getByTestId("roster-section-starters")).toContainText(r.player_name!);
});


// ---- ISAF Week & Team (2026-12-20): Week and Team show the SAME recommended players (the API's one recommendation;
// api/tests/test_isaf_week_team.py asserts the server side). The Team answer here carries `recommendation` built the
// way lineup_share.summary builds it from the Week answer; the highest-projected lineup (Gordon) stays apart.
test("Week and Team: the same recommended starters; Highest projection kept in a disclosure", async ({ page }, info) => {
  const week = JSON.parse(readFileSync(join(import.meta.dirname, "..", "..", "fixtures", "week", "dyn_playoff.json"), "utf8"));
  const ans = JSON.parse(readFileSync(join(import.meta.dirname, "..", "..", "fixtures", `team_${DYNASTY}_12.json`), "utf8"));
  type WRow = { key: string | null; player_name: string | null; gsis_id: string | null; position: string | null; value: number | null; slot: string; team?: string };
  const recRows = (week.recommended.rows as WRow[]).filter((r) => r.key && r.player_name);
  const recKeys = new Set(recRows.map((r) => r.key));
  const best = new Set((week.lineup as WRow[]).map((r) => r.key));
  const full = week.lineup_full as (WRow & { role: string; flag?: string })[];
  ans.week = week.week;
  ans.value = { ...ans.value, week: week.week };
  ans.roster = full.filter((r) => r.key).map((r) => {
    const rec = recRows.find((x) => x.key === r.key);
    return {
      sleeper_id: r.key, gsis_id: r.gsis_id, player_name: r.player_name, position: r.position, team: r.team ?? null, headshot_url: null,
      role: best.has(r.key) ? "starter" : r.role === "starter" ? "bench" : r.role, slot: r.slot, slot_type: null, bench_rank: null, value: r.value,
      value_source: "model", margin: null, is_locked: /locked/.test(r.flag ?? ""), report_status: /Gordon/.test(r.player_name ?? "") ? "Questionable" : null,
      reason: null, acquired: null, acquired_how: null, recommended: recKeys.has(r.key), recommended_slot: rec?.slot ?? null, highest: best.has(r.key),
      submitted: null, submitted_slot: null, submitted_index: null,
    };
  });
  ans.submitted = { known: false, source: null, fetched_at: null, platform_name: "Sleeper", n_differ: null, default_view: "recommended", words: "" };
  ans.recommendation = { available: true, as_of: week.recommended.as_of, week: week.week, rows: recRows.map((r) => ({ key: r.key, gsis_id: r.gsis_id, slot: r.slot, check_first: false })),
    totals: week.recommended.totals, counts: week.recommended.counts };
  await page.route(new RegExp(`/api/team\\?league=${DYNASTY}&team=12$`), (route) => route.fulfill({ json: ans }));
  await page.route(/\/api\/my-week\?/, (route) => route.fulfill({ json: week }));
  await page.goto(`/?league=${DYNASTY}&team=12`);
  const weekNames = (await page.getByTestId("lineup").locator("tbody tr").allInnerTexts()).join("\n");
  const surname = (n: string) => n.split(" ").filter((w) => !/^(II|III|IV|Jr\.?|Sr\.?)$/.test(w)).slice(-1)[0];
  for (const r of recRows) expect(weekNames).toContain(surname(r.player_name!));
  await page.goto(`/team?league=${DYNASTY}&team=12`);
  await expect(page.getByTestId("roster-view-recommended")).toHaveCount(0); // the submitted lineup is unknown: no toggle
  await expect(page.getByTestId("roster-lineup-words")).toContainText("Recommended — the same lineup My Week suggests");
  await expect(page.getByTestId("roster-as-of")).toContainText("Recommendation as of");
  const st = page.getByTestId("roster-section-starters");
  for (const r of recRows) await expect(st).toContainText(r.player_name!);
  await expect(st).not.toContainText("Ollie Gordon II");
  await expect(page.getByTestId("roster-section-bench")).toContainText("Ollie Gordon II");
  await expect(page.getByTestId("roster-section-bench")).toContainText("Questionable"); // the unresolved status survives
  await expect(page.getByTestId("roster-proj-head").first()).toHaveText("Proj");
  await page.getByTestId("roster-highest").locator("summary").click();
  await expect(page.getByTestId("roster-highest-diff")).toContainText("Ollie Gordon II");
  await expect(page.getByTestId("roster-highest-totals")).toContainText("Recommended 123.2 · Highest projection 123.5");
  await page.screenshot({ path: join(process.env.SHOTS_DIR ?? join(import.meta.dirname, "..", ".out"), `team-recommended-${info.project.name}.png`) });
});
