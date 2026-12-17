// The web app, phase 1 (plan F2), on fixtures (e2e/fixtures.ts answers every /api call from web/fixtures/*.json):
// the stranger's path — password → Sleeper username → league picker → My Week → tap a player → his card → Back (same
// scroll) → rest of season → our record — at 390 × 844 (phone) and 1300 × 900 (desktop), for a league the database
// has never seen (the fictional Test League) and for the house leagues. Screenshots: SHOTS_DIR (default e2e/.out).
import { expect, test, type Locator, type Page } from "@playwright/test";
import { mkdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { DYNASTY, FIXTURE_PASSWORD, SCRUBS, serveFixtures, TEST_DYNASTY, TEST_LEAGUE } from "./fixtures";

// ---- IX-3 round 2 (Wave I-X): under 900 px the Stats filters fold behind one "Filters" button — a phone test opens it
// before it uses a folded control (a no-op on a desktop, or when it is open)
async function openFilters(page: import("@playwright/test").Page) {
  const t = page.getByTestId("stats-filters-toggle");
  if ((await t.count()) && (await t.isVisible()) && (await t.getAttribute("aria-expanded")) !== "true") await t.click();
}

const SHOTS = process.env.SHOTS_DIR ?? join(import.meta.dirname, ".out");
mkdirSync(SHOTS, { recursive: true });

async function noSidewaysScroll(page: Page) {
  const { sw, iw } = await page.evaluate(() => ({ sw: document.documentElement.scrollWidth, iw: window.innerWidth }));
  expect(sw, "page wider than the screen").toBeLessThanOrEqual(iw);
}

async function tap(page: Page, loc: Locator, isMobile: boolean) {
  if (isMobile) await loc.tap();
  else await loc.click();
}

// IB-1 (Wave I-B): About the numbers is in the top bar's overflow menu (⋯), not a tab
async function openAbout(page: Page, isMobile: boolean) {
  await tap(page, page.getByTestId("overflow"), isMobile);
  await tap(page, page.getByTestId("menu-about"), isMobile);
}

async function shot(page: Page, name: string, project: string, full = true) {
  await page.screenshot({ path: join(SHOTS, `f2_${name}_${project}.png`), fullPage: full });
}

test.beforeEach(async ({ context }) => {
  await serveFixtures(context); // signed in (no gate) unless a test serves its own
});

test("a stranger: password → username → picker → My Week → player → Back → rest of season → record (Test League, no database)", async ({
  browser,
  isMobile,
}, info) => {
  const context = await browser.newContext({ ...info.project.use, serviceWorkers: "block" });
  const api = await serveFixtures(context, { gate: true });
  const page = await context.newPage();
  const project = info.project.name;
  let popups = 0;
  context.on("page", () => popups++);

  // 1. the beta password stays first
  await page.goto("/");
  await expect(page.getByTestId("login")).toBeVisible();
  await page.getByPlaceholder("Password").fill("not it");
  await page.getByRole("button", { name: "Open isuckatfantasy" }).click();
  await expect(page.getByText("That is not it.")).toBeVisible();
  await page.getByPlaceholder("Password").fill(FIXTURE_PASSWORD);
  await page.getByRole("button", { name: "Open isuckatfantasy" }).click();

  // 2. no league known on this phone: the home page (IN-1), "Open your league" → the username screen
  await expect(page.getByTestId("home")).toBeVisible();
  await page.getByTestId("home-open").click();
  await expect(page.getByTestId("username-form")).toBeVisible();
  await expect(page.getByText("Your Sleeper username")).toBeVisible();
  await noSidewaysScroll(page);
  await shot(page, "signin", project, false);
  await page.getByTestId("username").fill("nobody_here");
  await page.getByTestId("username-go").click();
  await expect(page.getByTestId("username-error")).toContainText("Sleeper has no user called “nobody_here”");
  await page.getByTestId("username").fill("fixture_user");
  await page.getByTestId("username-go").click();

  // 3. the picker: the user's leagues this season (name, size + scoring, the user's own team)
  const rows = page.getByTestId("league-row");
  await expect(rows).toHaveCount(3);
  await expect(rows.nth(0)).toContainText("Forever Unclean Dynasty");
  const testRow = page.locator(`[data-testid="league-row"][data-league="${TEST_LEAGUE}"]`);
  await expect(testRow).toContainText("Test League");
  await expect(testRow).toContainText("10-team redraft · half PPR"); // size + scoring (the label starts with the size)
  await expect(testRow).toContainText("Your team: Fixture Falcons");
  await noSidewaysScroll(page);
  await shot(page, "picker", project);

  // 4. one tap → My Week for a league the database has never seen, the user's team pre-selected
  await tap(page, testRow, isMobile);
  await expect(page).toHaveURL(new RegExp(`/\\?league=${TEST_LEAGUE}&team=3$`));
  await expect(page.getByTestId("team-name")).toHaveText("Fixture Falcons");
  await expect(page.getByTestId("record-line")).toHaveText("2-1, #3 in the league");
  // IX-4 (on purpose): one matchup summary, labelled (was "Week 4 vs Hail Marys, projects 108 — you project 134")
  await expect(page.getByTestId("matchup-line")).toHaveText("Week 4 vs Hail Marys: you project 134, they project 108.");
  await expect(page.getByTestId("matchup-basis")).toHaveText("Each side's best lineup by our projections.");
  await expect(page.getByTestId("decision-card")).toHaveCount(3);
  const first = page.getByTestId("decision-card").first();
  const box = (await first.boundingBox())!;
  expect(box.y + box.height, "the first card ends below the first screen").toBeLessThanOrEqual(page.viewportSize()!.height);
  expect(await page.getByTestId("lineup").locator("thead th").count()).toBeLessThanOrEqual(5);
  await expect(page.getByTestId("pick-team")).toHaveValue("3");
  await noSidewaysScroll(page);
  expect(await page.getByText(/not in the database/i).count()).toBe(0);
  await shot(page, "week_test", project, false);
  await page.getByTestId("lineup-full").locator("summary").click();
  await page.getByTestId("howto").locator("summary").click();
  await noSidewaysScroll(page);
  await shot(page, "week_test_full", project);

  // 5. a name in the lineup: one tap, same tab → the player card in this league
  const link = page.getByTestId("lineup").locator("a", { hasText: "Trey McBride" });
  await link.scrollIntoViewIfNeeded();
  await page.evaluate(() => window.scrollBy(0, 40));
  const y = await page.evaluate(() => window.scrollY);
  expect(y).toBeGreaterThan(0);
  const h0 = await page.evaluate(() => history.length);
  await tap(page, link, isMobile); // IB-1: a lineup name opens the research pane; "Full page" his page
  await expect(page.getByTestId("pane")).toBeVisible();
  await tap(page, page.getByTestId("pane-full"), isMobile);
  await expect(page).toHaveURL(new RegExp(`/player/00-0037744\\?league=${TEST_LEAGUE}&team=3$`));
  await expect(page.getByTestId("player-name")).toHaveText("Trey McBride");
  expect(await page.evaluate(() => history.length)).toBe(h0 + 1);
  for (const s of ["projection", "availability", "usage", "signals"]) await expect(page.getByTestId(`section-${s}`)).toBeVisible();
  await expect(page.getByTestId("section-value")).toHaveCount(0); // listed in `missing`: omitted, said in one line
  await expect(page.getByTestId("missing")).toHaveText("Not shown for Test League yet: Value.");
  await expect(page.getByTestId("section-projection")).toContainText(/Rest of season: \d+ points over \d+ games/);
  await expect(page.getByTestId("section-projection").getByRole("link", { name: "Every TE for the rest of the season" })).toBeVisible();
  await noSidewaysScroll(page);
  await shot(page, "player_test", project);

  // 6. Back: My Week at the same scroll position
  await tap(page, page.getByTestId("back"), isMobile);
  await expect(page).toHaveURL(new RegExp(`/\\?league=${TEST_LEAGUE}&team=3$`));
  await expect(page.getByTestId("decision-card").first()).toBeVisible();
  await expect.poll(() => page.evaluate(() => window.scrollY)).toBe(y);

  // 7. rest of season: the answer first, then yours, then the list; K / DEF because this league starts them
  await tap(page, page.getByTestId("sub-ros"), isMobile); // IB-1: My Team · Season
  await expect(page).toHaveURL(new RegExp(`/ros\\?league=${TEST_LEAGUE}&team=3$`));
  // II-4: "My roster outlook" leads with a team picked; "Rest-of-season projections" is the third view (was IB-3's two)
  await expect(page.getByTestId("ros-title")).toHaveText("My roster outlook");
  await tap(page, page.getByTestId("ros-view-projections"), isMobile);
  await expect(page).toHaveURL(new RegExp(`/ros\\?league=${TEST_LEAGUE}&team=3&view=projections$`));
  await expect(page.getByTestId("ros-answer")).toContainText(/^#1 overall for the rest of the season: .+ \((QB|RB|WR|TE)\), \d+ points over \d+ games/);
  await expect(page.getByTestId("ros-pos-K")).toBeVisible();
  await expect(page.getByTestId("ros-pos-DEF")).toBeVisible();
  await tap(page, page.getByTestId("ros-pos-WR"), isMobile);
  await expect(page).toHaveURL(new RegExp(`/ros\\?league=${TEST_LEAGUE}&team=3&view=projections&position=WR$`)); // II-4
  await expect(page.getByTestId("ros-answer")).toContainText(
    "#1 WR for the rest of the season: Puka Nacua, 185 points over 12 games (likely 150–219) · playoffs: 30.",
  );
  await expect(page.getByTestId("ros-yours")).toContainText("Yours: #3 Jaxon Smith-Njigba 178");
  // IA-3 (Wave I-A): sortable headers (the sorted one marked), the range, the pieces from 900 px, the expand column
  expect((await page.getByTestId("ros-table").locator("thead th").allTextContents()).map((t) => t.trim())).toEqual(
    ["Rank▲", "Player", "Games", "Points", "Per game", "Likely", "Playoffs", "Tgt", "Rec", "Rec yd", "TD", "More"], // II-4: per game
  );
  await expect(page.getByTestId("ros-table").locator("tbody tr")).toHaveCount(50);
  await noSidewaysScroll(page);
  await shot(page, "ros_test", project, false);

  // 8. about the numbers (the record folded in, Wave G): an unknown league has none, said in plain words
  await openAbout(page, isMobile);
  await expect(page).toHaveURL(new RegExp(`/about\\?league=${TEST_LEAGUE}`));
  await expect(page.getByTestId("model-learned")).toBeVisible();
  await expect(page.getByTestId("record-empty")).toContainText("No record for Test League. The record is kept for the leagues the nightly scores.");
  await noSidewaysScroll(page);
  await shot(page, "record_test", project, false);

  // 9. remembered on this phone: a bare visit (the home-screen icon) opens the same league and team
  await page.goto("/");
  await expect(page.getByTestId("team-name")).toHaveText("Fixture Falcons");
  await expect(page).toHaveURL(new RegExp(`/\\?league=${TEST_LEAGUE}&team=3$`));
  expect(popups, "a new tab opened").toBe(0);
  expect(api.calls.some((c) => c.startsWith("/api/leagues?username=fixture_user"))).toBe(true);
  await context.close();
});

test("a house league through the picker: opponent, a card's name, all five sections, rest of season (no K / DEF), the record", async ({
  page,
  isMobile,
}, info) => {
  const project = info.project.name;
  await page.goto("/leagues"); // IN-1: "/" without a league is the home page now; the setup screen is /leagues
  await page.getByTestId("username").fill("fixture_user");
  await page.getByTestId("username-go").click();
  await tap(page, page.locator(`[data-testid="league-row"][data-league="${DYNASTY}"]`), isMobile);
  await expect(page.getByTestId("team-name")).toHaveText("Shake & Bake");
  await expect(page.getByTestId("record-line")).toHaveText("0-2, #10 in the league");
  await expect(page.getByTestId("matchup-line")).toHaveText("Week 4 vs 2 da Moon wit Love: you project 111.2, they project 110.7."); // IX-4
  await shot(page, "week_dyn12", project, false);
  const name = page.getByTestId("decision-card").first().locator("a").first();
  const who = (await name.textContent())!.trim();
  await tap(page, name, isMobile);
  await tap(page, page.getByTestId("pane-full"), isMobile); // II-2: a name opens the drawer; its Full player page is the page
  await expect(page.getByTestId("player-name")).toHaveText(who);
  for (const s of ["projection", "value", "availability", "usage", "signals"]) await expect(page.getByTestId(`section-${s}`)).toBeVisible();
  await expect(page.getByTestId("missing")).toHaveCount(0);
  await shot(page, "player_dyn12", project);
  await page.goBack();
  await expect(page.getByTestId("team-name")).toHaveText("Shake & Bake");
  await tap(page, page.getByTestId("sub-ros"), isMobile); // IB-1: My Team · Season
  await expect(page.getByTestId("ros-answer")).toBeVisible();
  await expect(page.getByTestId("ros-pos-K")).toHaveCount(0); // the dynasty starts no kicker / defense
  await expect(page.getByTestId("ros-pos-DEF")).toHaveCount(0);
  await tap(page, page.getByTestId("ros-view-projections"), isMobile); // II-4: the projections view (My roster outlook leads)
  await tap(page, page.getByTestId("ros-pos-WR"), isMobile);
  await expect(page.getByTestId("ros-yours")).toContainText("Amon-Ra St. Brown");
  await shot(page, "ros_dyn12", project, false);
  await openAbout(page, isMobile);
  await expect(page.getByTestId("record-answer")).toContainText("Through week 3, we called 63 of 107 start/sit calls right; Sleeper's numbers called 58.");
  await expect(page.getByTestId("record-answer")).toContainText("Where we and Sleeper disagreed (19 calls), we were right 12 times and Sleeper 7.");
  await expect(page.getByTestId("record-table").locator("tbody tr")).toHaveCount(3);
  expect(await page.getByTestId("record-table").locator("thead th").count()).toBeLessThanOrEqual(5);
  await noSidewaysScroll(page);
  await shot(page, "record_dyn12", project);
});

test("a shared link wins (no username needed); Scrubs: K and DEF in rest of season; an empty record says so", async ({ page, isMobile }, info) => {
  const project = info.project.name;
  await page.goto(`/?league=${SCRUBS}&team=2`);
  await expect(page.getByTestId("team-name")).toHaveText("MacZaddy");
  await expect(page.getByTestId("matchup-line")).toHaveText("Week 4 vs Daejon Loves PR team: you project 117, they project 115."); // IX-4
  await tap(page, page.getByTestId("sub-ros"), isMobile); // IB-1: My Team · Season
  await tap(page, page.getByTestId("ros-view-projections"), isMobile); // II-4: the projections view (My roster outlook leads)
  await expect(page.getByTestId("ros-pos-K")).toBeVisible();
  await tap(page, page.getByTestId("ros-pos-K"), isMobile);
  await expect(page.getByTestId("ros-answer")).toContainText("#1 K for the rest of the season:");
  await page.goto(`/record?league=${SCRUBS}&team=2`); // a Wave F link still opens it
  await expect(page.getByTestId("about")).toBeVisible();
  await expect(page.getByTestId("menu-about")).toHaveAttribute("aria-current", "page");
  await expect(page.getByTestId("record-empty")).toContainText("No week on the record yet.");
  await shot(page, "record_scrubs_empty", project, false);
  // the league select's last option opens the sign-in / picker; "‹ My week" comes back to the same team
  await page.getByTestId("pick-league").selectOption("__leagues");
  await expect(page).toHaveURL(/\/leagues$/);
  await expect(page.getByTestId("username-form")).toBeVisible();
  await tap(page, page.getByTestId("to-week"), isMobile);
  await expect(page.getByTestId("team-name")).toHaveText("MacZaddy");
});

test("no team in a league (commissioner only): said in plain words, pick a team, then My Week", async ({ page, isMobile }, info) => {
  await page.goto("/leagues");
  await page.getByTestId("username").fill("fixture_commish");
  await page.getByTestId("username-go").click();
  const row = page.getByTestId("league-row");
  await expect(row).toHaveCount(1);
  await expect(row).toContainText("You have no team in this league");
  await tap(page, row, isMobile);
  await expect(page.getByTestId("no-team")).toContainText("You have no team in Test League");
  await shot(page, "noteam", info.project.name, false);
  await page.getByTestId("pick-team").selectOption("3");
  await expect(page.getByTestId("team-name")).toHaveText("Fixture Falcons");
  await expect(page).toHaveURL(new RegExp(`\\?league=${TEST_LEAGUE}&team=3$`));
});

test("Sleeper down, and Not you? forgets the username", async ({ page }) => {
  await page.goto("/leagues");
  await page.getByTestId("username").fill("sleeper_down");
  await page.getByTestId("username-go").click();
  await expect(page.getByTestId("username-error")).toHaveText("Sleeper did not answer. Try again in a minute.");
  await page.getByTestId("username").fill("fixture_user");
  await page.getByTestId("username-go").click();
  await expect(page.getByTestId("league-row")).toHaveCount(3);
  await page.reload();
  await expect(page.getByTestId("league-row")).toHaveCount(3); // remembered: no typing on the next visit
  await expect(page.getByTestId("username")).toHaveValue("fixture_user");
  await page.getByTestId("not-me").click();
  await expect(page.getByTestId("league-row")).toHaveCount(0);
  await expect(page.getByTestId("username")).toHaveValue("");
});

test("dark mode follows the system", async ({ browser }, info) => {
  const ctx = await browser.newContext({ ...info.project.use, colorScheme: "dark" });
  await serveFixtures(ctx);
  const page = await ctx.newPage();
  await page.goto(`/?league=${TEST_LEAGUE}&team=3`);
  await expect(page.getByTestId("decision-card").first()).toBeVisible();
  // a linked league in neither list (no username here) is named from My Week's answer
  await expect(page.getByTestId("pick-league").locator("option:checked")).toHaveText("Test League");
  expect(await page.evaluate(() => getComputedStyle(document.body).backgroundColor)).not.toBe("rgb(255, 255, 255)");
  await shot(page, "week_test_dark", info.project.name, false);
  await ctx.close();
});

test.describe("with the service worker", () => {
  test.use({ serviceWorkers: "allow" });
  test("installable: manifest, icons, service worker", async ({ page }) => {
  await page.goto(`/?league=${TEST_LEAGUE}&team=3`);
  await expect(page.getByTestId("decision-card").first()).toBeVisible();
  const manifest = await (await page.request.get("/manifest.webmanifest")).json();
  expect(manifest.display).toBe("standalone");
  expect(manifest.icons.map((i: { sizes: string }) => i.sizes)).toEqual(expect.arrayContaining(["192x192", "512x512"]));
  await expect.poll(() => page.evaluate(async () => !!(await navigator.serviceWorker.getRegistration())), { timeout: 10_000 }).toBe(true);
});
});

// ---- G3 (Wave G): the design system's screens — research (Trends, Matchups, Players, Receivers, Compare), the player
// card's game log, About the numbers — on fixtures, at 390 × 844 and 1300 × 900, light and dark.
const G3_SHOTS = process.env.G3_SHOTS_DIR ?? SHOTS;
mkdirSync(G3_SHOTS, { recursive: true });
const dyn = (path: string, extra = "") => `${path}?league=${DYNASTY}&team=12${extra}`;

test("Trends: the answer first (below / above expectation), the gap bars, filters in the URL, a name opens his card with its chart", async ({ page, isMobile }, info) => {
  await page.goto(dyn("/trends"));
  // G1's rows (fixtures saved from the API); IA-1's words: below / above expectation, the work and the reason in a sentence
  await expect(page.getByTestId("answer")).toContainText("Below expectation: Jameis Winston (getting the throws and runs of a 15.3-point player, scoring 3.6).");
  await expect(page.getByTestId("answer")).toContainText("Above expectation: Jaxon Smith-Njigba (getting the targets of a 20.0-point player, scoring 39.4: 4 touchdowns in 2 games on 6 red-zone targets).");
  await expect(page.getByTestId("card-due")).toContainText("−11.7");
  await expect(page.getByTestId("card-hot")).toContainText("+19.4");
  await expect(page.getByTestId("tab-players")).toHaveAttribute("aria-current", "page");
  await expect(page.getByTestId("sub-trends")).toHaveAttribute("aria-current", "page");
  const rows = page.getByTestId("trends-list").getByTestId("player-row");
  await expect(rows).toHaveCount(30);
  await expect(rows.first().getByTestId("gap")).toHaveText("+19.4");
  await noSidewaysScroll(page);
  if (isMobile) await expect(page.getByTestId("trends-detail")).toBeHidden();
  else {
    await expect(page.getByTestId("trends-detail")).toBeVisible(); // list + detail at 1300
    await expect(page.getByTestId("trends-detail").getByTestId("game-log").getByTestId("line-chart")).toBeVisible();
  }
  await tap(page, page.getByTestId("view-due"), isMobile);
  await expect(page).toHaveURL(/view=due/);
  await expect(rows.first()).toContainText("Jameis Winston");
  await openFilters(page); // IX-3 round 2
  await tap(page, page.getByTestId("who-mine"), isMobile);
  await expect(page).toHaveURL(/who=mine/);
  const n = await rows.count();
  expect(n).toBeGreaterThan(0);
  for (let i = 0; i < n; i++) await expect(rows.nth(i)).toHaveAttribute("data-yours", "1");
  await shot(page, "g3_trends_filtered", info.project.name, false);
  // one tap on a name → his card (same tab), the game log: points by week vs expected, a legend for the two
  const name = rows.filter({ hasText: "Emanuel Wilson" }).locator("a").first();
  const who = (await name.textContent())!.trim();
  await tap(page, name, isMobile);
  await tap(page, page.getByTestId("pane-full"), isMobile); // II-2: a name opens the drawer; its Full player page is the page
  await expect(page.getByTestId("player-name")).toHaveText(who);
  await expect(page.getByTestId("player-header")).toBeVisible();
  const log = page.getByTestId("game-log");
  await expect(log.getByTestId("legend")).toContainText("Expected points");
  await expect(log.getByTestId("game-log-answer")).toContainText("points per game");
  await expect(log.locator("svg circle").first()).toBeVisible();
  await tap(page, log.getByTestId("game-log-season-2025"), isMobile); // last season: more weeks
  await expect.poll(() => log.locator("svg circle").count()).toBeGreaterThan(3);
  await noSidewaysScroll(page);
});

test("Matchups: your starters' best and toughest, the heatmap with your cells ringed, the cornerbacks your receivers face", async ({ page, isMobile }) => {
  await page.goto(dyn("/matchups"));
  await expect(page.getByTestId("matchups-answer")).toContainText(
    // IB-3: the tone first, the rank in words (IX-5: one direction everywhere, 1 = gives up the most)
    "Best matchup in your lineup: Jacory Croskey-Merritt (RB) vs IND, who gives up the 2nd-most to RBs: favorable. Toughest: Denzel Boston (WR) vs PIT, who gives up the 31st-most to WRs: difficult.",
  );
  await expect(page.getByTestId("starters").getByTestId("player-row")).toHaveCount(8);
  await expect(page.getByTestId("heatmap").getByTestId("heat-row")).toHaveCount(32);
  await expect(page.getByTestId("heatmap").locator("thead th")).toHaveText(["", "QB", "RB", "WR", "TE"]); // the dynasty starts no kicker
  expect(await page.getByTestId("heat-marked").count()).toBeGreaterThanOrEqual(6);
  await expect(page.getByTestId("heatmap").getByTestId("heat-row").first()).toHaveAttribute("data-row", /IND|LAC|CAR|NO|CIN|DEN|PIT|SF/); // yours first
  const cbs = page.locator('[data-testid="cb-section"] > [data-testid="cb-card"]'); // your starting receivers (the bench is behind an expander)
  await expect(cbs).toHaveCount(3); // IA-1: the tight end is left out, not explained
  await expect(cbs.nth(1)).toContainText("Likely across from him: DJ Turner II (right corner): the 18th-hardest of 74 starting corners to throw on"); // IB-3
  await expect(cbs.nth(1).getByTestId("side-bar")).toContainText("Left 47%");
  await expect(page.getByTestId("cb-section")).not.toContainText("tight ends mostly draw linebackers and safeties");
  await noSidewaysScroll(page);
  void isMobile;
});

// ---- II-3 (Wave I-I): Players is the Stats Explorer now (its own spec: e2e/ii3); here the shared basics on the dynasty
test("Players · Stats: the sorted column's leader, search, position, sort, whose — the table scrolls in its box, not the page", async ({ page, isMobile }) => {
  await page.goto(dyn("/players"));
  await expect(page.getByTestId("players-answer")).toContainText(/Highest fantasy points per game: .+ · \d+ players · Season \(weeks 1–3\)\./);
  const table = page.getByTestId("players-table");
  await expect(table.getByTestId("players-table-row")).toHaveCount(50);
  await noSidewaysScroll(page);
  await tap(page, page.getByTestId("pos-WR"), isMobile);
  await expect(page).toHaveURL(/position=WR/);
  await expect(page.getByTestId("players-answer")).toContainText("Highest target share:");
  await page.getByTestId("sort-points").evaluate((n) => n.scrollIntoView({ block: "center" })); // clear of the phone's tab bar
  await tap(page, page.getByTestId("sort-points"), isMobile);
  await expect(page).toHaveURL(/sort=points&dir=desc/);
  await openFilters(page); // IX-3 round 2
  await page.getByTestId("players-search").fill("st. brown");
  await expect(table.getByTestId("players-table-row")).toHaveCount(1);
  await expect(table.getByTestId("players-table-row")).toContainText("Amon-Ra St. Brown");
  await expect(table.getByTestId("players-table-row")).toHaveClass(/ll-mine/); // yours
  await openFilters(page); // IX-3 round 2
  await page.getByTestId("players-search").fill("");
  await openFilters(page); // IX-3 round 2
  await tap(page, page.getByTestId("who-mine"), isMobile);
  const mine = table.getByTestId("players-table-row");
  await expect(mine.first()).toBeVisible();
  for (const row of await mine.all()) await expect(row).toHaveClass(/ll-mine/);
});

test("Receivers: /receivers lands on the Stats WR / TE preset; the role cards keep their own view (biggest share first, TE switch)", async ({ page, isMobile }) => {
  await page.goto(dyn("/receivers"));
  await expect(page).toHaveURL(/\/players\?.*position=WRTE/);
  await expect(page.getByTestId("players-table")).toBeVisible();
  await openFilters(page); // IX-3 round 2
  await expect(page.getByTestId("role-cards")).toBeVisible();
  await page.goto(dyn("/receivers", "&view=cards"));
  await expect(page.getByTestId("receivers-answer")).toContainText("Biggest share of his team's targets: Jaxon Smith-Njigba (44%; the top-12 WRs average 29%).");
  const detail = page.getByTestId("receivers-detail");
  await expect(detail).toBeVisible(); // stacked on a phone (the answer first), on the right at 1300
  await expect(detail.getByTestId("role-bars").getByTestId("bar")).toHaveCount(6); // routes are filled in after the season: not a 0
  await expect(detail.getByTestId("role-bars")).not.toContainText("On the field for pass plays");
  await expect(detail.getByTestId("role-bars")).toContainText("Share of his team's targets");
  await tap(page, page.getByTestId("receivers-list").getByTestId("player-row").nth(1).locator(".ll-label, [data-testid=row-value]").first(), isMobile);
  await expect(page).toHaveURL(/pick=/);
  await tap(page, page.getByTestId("pos-TE"), isMobile);
  await expect(page.getByTestId("receivers-answer")).toContainText("top-12 TEs average");
  await noSidewaysScroll(page);
});
// ---- end II-3

test("Compare: opens on your closest call (same numbers as My Week), paired bars, pick another player", async ({ page, isMobile }) => {
  await page.goto(dyn("/compare"));
  await expect(page).toHaveURL(/a=00-0038797&b=00-0036919/); // My Week's first card: Emanuel Wilson over Kenny Gainwell
  await expect(page.getByTestId("compare-answer")).toContainText("Emanuel Wilson projects 8.7, Kenny Gainwell 8.2 in week 4");
  await expect(page.getByTestId("compare-card-a").getByTestId("card-name")).toHaveText("Wilson"); // shown in capitals (CSS)
  await expect(page.getByTestId("compare-card-b").getByTestId("card-name")).toHaveText("Gainwell");
  expect(await page.getByTestId("compare-group").count()).toBeGreaterThanOrEqual(4);
  await expect(page.getByTestId("compare-group").first().getByTestId("pair").first().getByTestId("pair-a")).toHaveText("8.7");
  await expect(page.getByTestId("compare-next").locator("tbody tr")).toHaveCount(4);
  await noSidewaysScroll(page);
  await page.getByTestId("compare-search-b").fill("kittle");
  await tap(page, page.getByTestId("compare-hits-b").getByRole("button", { name: /George Kittle/ }), isMobile);
  await expect(page).toHaveURL(/b=00-0033288/);
  await expect(page.getByTestId("compare-answer")).toContainText("George Kittle 10.4");
});

test("the Test League (no database): Trends, Matchups and Compare answer on fixtures", async ({ page, isMobile }) => {
  await page.goto(`/trends?league=${TEST_LEAGUE}&team=3`);
  await expect(page.getByTestId("trends-answer")).toBeVisible();
  await tap(page, page.getByTestId("sub-matchups"), isMobile);
  await expect(page).toHaveURL(new RegExp(`/matchups\\?league=${TEST_LEAGUE}&team=3$`));
  await expect(page.getByTestId("heatmap").locator("thead th")).toHaveText(["", "QB", "RB", "WR", "TE", "K"]);
  await expect(page.getByTestId("matchups-answer")).toContainText("Best matchup in your lineup:");
  await tap(page, page.getByTestId("sub-compare"), isMobile);
  await expect(page.getByTestId("compare-answer")).toContainText("projects");
  await noSidewaysScroll(page);
});

test("headshots: a picture when it loads, the silhouette when it does not", async ({ page }) => {
  // one picture served (a tiny PNG); every other headshot is aborted by the fixture server → silhouette
  const png = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==", "base64");
  await page.route(/zvo9xatffmqn9lnukpgk/, (r) => r.fulfill({ status: 200, contentType: "image/png", body: png }));
  await page.goto(dyn("/matchups"));
  const nix = page.getByTestId("starters").getByTestId("player-row").first();
  await expect(nix).toContainText("Bo Nix");
  await expect.poll(() => nix.locator("img").evaluate((i: HTMLImageElement) => i.complete && i.naturalWidth)).toBe(1);
  await expect(page.getByTestId("starters").getByTestId("player-row").nth(1).getByTestId("silhouette")).toBeVisible();
});

test("the decisions tabs say what is coming; the bottom bar on a phone, the top bar on a desktop", async ({ page, isMobile }) => {
  await page.goto(dyn("/"));
  await expect(page.getByTestId("decision-card").first()).toBeVisible();
  const bar = (await page.getByTestId("tabs").boundingBox())!;
  if (isMobile) expect(bar.y + bar.height).toBeGreaterThan(page.viewportSize()!.height - 2);
  else expect(bar.y).toBeLessThan(80);
  await tap(page, page.getByTestId("tab-waivers"), isMobile); // IB-1: the four tabs by task
  await expect(page).toHaveURL(/\/waivers\?/);
  await expect(page.getByTestId("waivers")).toBeVisible();
  await tap(page, page.getByTestId("tab-trades"), isMobile);
  for (const s of ["trades", "trade-calc"]) await expect(page.getByTestId(`sub-${s}`)).toBeVisible();
  await tap(page, page.getByTestId("tab-myteam"), isMobile);
  for (const s of ["team", "league"]) await expect(page.getByTestId(`sub-${s}`)).toBeVisible();
  await tap(page, page.getByTestId("tab-players"), isMobile);
  await expect(page).toHaveURL(/\/players\?/); // ---- II-3: the Players tab opens Stats
});

// ---- DY-1 (Iteration 39): the Draft screen on the Test League's three synthetic drafts (web/fixtures/draft-intel_<league>.json,
// recorded by api/tests/test_dy1.py): the answer first, the tiles, one mix bar and one profile per manager (you marked),
// the timing dots, your tendencies, the league's mix; the Research row has the Draft sub-tab; no sideways scroll
test("Draft: the answer first, a mix bar and a profile per manager, the timing dots, your tendencies (Test League)", async ({ page, isMobile }, info) => {
  await page.goto(`/draft?league=${TEST_LEAGUE}&team=3`);
  await expect(page.getByTestId("draft-answer")).toContainText("3 drafts (2024–2026), 450 picks");
  await expect(page.getByTestId("draft-answer")).toContainText("9 of 10 managers have a clear tendency");
  await expect(page.getByTestId("tile-returning").getByTestId("stat-value")).toHaveText("9 / 10");
  await expect(page.getByTestId("mix-row")).toHaveCount(10);
  await expect(page.locator('[data-testid="mix-row"][data-you]')).toHaveCount(1);
  await expect(page.locator('[data-testid="mix-row"][data-you]')).toContainText("(you)");
  await expect(page.getByTestId("profile-row")).toHaveCount(10);
  await expect(page.locator('[data-testid="profile-row"][data-you]')).toContainText("Manager 3 (you)");
  await expect(page.locator('[data-testid="profile-row"][data-you]')).toContainText("Early elite TE");
  await expect(page.getByTestId("dot-qb")).toHaveCount(29); // one per manager per draft: nine × 3 + Manager 10's two
  await expect(page.getByTestId("dot-te")).toHaveCount(29);
  await expect(page.getByTestId("draft-you")).toContainText("TE in R3 every year");
  await expect(page.getByTestId("draft-takeaways")).toContainText("Predictable patterns");
  await expect(page.getByTestId("draft-league-mix")).toContainText("All managers");
  await expect(page.getByTestId("draft-profiles")).toContainText("No longer in the league: Old Manager (2024)");
  await expect(page.getByTestId("sub-draft")).toBeVisible(); // the Research row's sub-tab, lit
  await noSidewaysScroll(page);
  await shot(page, "draft", info.project.name);
  // a league whose draft history is not read says so (no fixture: the API's 404 is an error card, never a blank page)
  await page.goto(`/draft?league=${SCRUBS}&team=2`);
  await expect(page.getByTestId("draft-head")).toBeVisible();
  await expect(page.getByTestId("error-card")).toBeVisible();
  if (isMobile) await noSidewaysScroll(page);
});
// ---- end DY-1

// ---- the shared draft classification (src/league_lab/draft_class.py) on the Test Dynasty league (synthetic: a 10-round
// startup and a 3-round rookie draft in its first year, then two rookie drafts; web/fixtures/draft-intel_<league>.json,
// recorded by api/tests/test_dy8.py): the header, the mix's head, the timing axis and the tiles all speak of the
// three rookie drafts that are counted — the axis ends at round 3 and "None", never at the startup's round 10
test("Draft (dynasty): the header, the axis and the denominators agree with the drafts that are counted", async ({ page, isMobile }, info) => {
  await page.goto(`/draft?league=${TEST_DYNASTY}&team=1`);
  const answer = page.getByTestId("draft-answer");
  await expect(answer).toContainText("3 rookie drafts (2024–2026), 54 picks counted of 114 across 4 draft events; 1 listed, not counted.");
  await expect(answer).toContainText("Rounds 1–2 show how managers build their teams");
  await expect(page.getByTestId("tile-drafts").getByTestId("stat-value")).toHaveText("3");
  await expect(page.getByTestId("tile-drafts")).toContainText("of 4 draft events");
  await expect(page.getByTestId("tile-picks").getByTestId("stat-value")).toHaveText("54");
  await expect(page.getByTestId("tile-picks")).toContainText("60 left out · 36 early");
  await expect(page.getByTestId("draft-basis")).toContainText("Rookie-draft picks in rounds 1–2");
  await expect(page.getByTestId("mix-head")).toHaveText("Rounds 1–2 picks"); // the chart's own head: the same rounds as the header
  await expect(page.getByTestId("axis-round")).toHaveCount(3); // the rookie drafts' three rounds …
  await expect(page.getByTestId("axis-none")).toHaveText("None"); // … and the "None" column, not the startup's ten
  await expect(page.getByTestId("draft-not-counted")).toHaveText("Listed, not counted: 2024 startup draft (10 rounds, 60 picks).");
  await expect(page.getByTestId("draft-league-mix")).toContainText("36 picks");
  await expect(page.getByTestId("mix-row")).toHaveCount(6);
  await expect(page.getByTestId("mix-row").first()).toHaveAttribute("aria-label", /of rounds 1 to 2; first quarterback 2024: /);
  if (!isMobile) await expect(page.getByTestId("dot-qb")).toHaveCount(18); // one per manager per counted draft: 6 × 3
  await noSidewaysScroll(page);
  await shot(page, "draft-dynasty", info.project.name);
  // the redraft chain keeps its real fifteen rounds and its rounds 1–5
  await page.goto(`/draft?league=${TEST_LEAGUE}&team=3`);
  await expect(page.getByTestId("mix-head")).toHaveText("Rounds 1–5 picks");
  await expect(page.getByTestId("axis-round")).toHaveCount(15);
  await expect(page.getByTestId("tile-picks").getByTestId("stat-value")).toHaveText("450");
});

// ---- DY-3 (Iteration 39): the Dynasty screen on the recorded answers (web/fixtures/dynasty_<league>.json: the Test
// League in one QB with team 3, the house dynasty league in superflex with team 12)
// ---- DY-5, the December 2026 redesign: this year's NFL rookies, adapted to the league's format. One common list
// (the source has a single rookie ranking); a redraft league opens on the confirmed free agents with the waiver
// engine's answer beside each; a dynasty league opens on your rookies and the free stashes; no league shows the list
// and one invitation. From web/fixtures/rookies_<league>.json and waivers_<league>_<team>_ALL.json.
const rookiesFx = (name: string) => readFileSync(join(import.meta.dirname, "..", "fixtures", name), "utf8");
const rkRow = (page: Page, name: string) => page.locator(`[data-testid="rk-row"][data-name="${name}"]`);

test("Rookies, redraft: opens on Available, the waiver engine's lineup change, the link to Waivers with him selected", async ({ context, page, isMobile }, info) => {
  await context.route(/\/api\/waivers\?/, (route) => route.fulfill({ status: 200, contentType: "application/json", body: rookiesFx(`waivers_${SCRUBS}_2_ALL.json`) }));
  const want = JSON.parse(rookiesFx(`rookies_${SCRUBS}.json`)) as { counts: Record<string, number>; class_year: number; board: { league_scoring_label: string } };
  await page.goto(`/rookies?league=${SCRUBS}&team=2`);
  await expect(page.getByTestId("rookies-head")).toContainText(`${want.class_year} NFL rookies`);
  await expect(page).toHaveURL(new RegExp(`class=${want.class_year}`)); // the class is explicit once loaded
  await expect(page.getByTestId("class-next")).toHaveAttribute("href", new RegExp(`^/prospects\\?.*class=${want.class_year + 1}`));
  await expect(page.getByTestId("rookies-board")).toContainText("One common list");
  await expect(page.getByTestId("rookies-scoring")).toContainText(want.board.league_scoring_label);
  // the default is Available: every row a confirmed free agent, and the count on the button is the number of rows
  await expect(page.getByTestId("rookies-who-free")).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByTestId("rookies-who-free")).toContainText(String(want.counts.free));
  await expect(page.locator('[data-testid="rk-row"]:not([data-availability="free"])')).toHaveCount(0);
  await expect(page.getByTestId("rookies-who-stash")).toHaveCount(0); // no stash view in a redraft league
  await expect(page.getByTestId("rookies-you")).toHaveCount(0); // no second list of your rookies
  // both numeric columns are named at every width; the range is in the row's details on a phone
  await expect(page.getByTestId("rookies-colhead")).toContainText("Avg rank");
  if (!isMobile) await expect(page.getByTestId("rookies-colhead")).toContainText("Range");
  await expect(page.getByTestId("rookies-howto")).toContainText("Avg rank");
  // a rookie the waiver engine has a move for: the lineup change, the starter displaced, the drop, and the link
  const ej = rkRow(page, "Emmett Johnson");
  await expect(ej.getByTestId("rk-next")).toContainText("a claim adds +6.5 over the coming weeks, nothing this week");
  await ej.getByTestId("rk-expand").click();
  await expect(ej.getByTestId("rk-range")).toContainText("best ");
  await expect(ej.getByTestId("rk-slots")).toContainText("RB");
  await expect(ej.getByTestId("rk-claim")).toHaveAttribute("data-available", "true");
  await expect(ej.getByTestId("rk-claim")).toContainText("your lineup goes from 117.0 to 117.0 (0.0)");
  await expect(ej.getByTestId("rk-claim")).toContainText("Starter displaced: none");
  await expect(ej.getByTestId("rk-claim")).toContainText("The drop: Jacory Croskey-Merritt (RB)");
  await expect(ej.getByTestId("rk-opportunity")).toHaveAttribute("data-available", "false"); // not in the engine's free-agent list: unknown, not 0%
  await expect(ej.getByTestId("rk-waivers")).toHaveAttribute("href", `/waivers?league=${SCRUBS}&team=2&add=13337`);
  await noSidewaysScroll(page);
  await shot(page, "rookies-redraft", info.project.name);
  // a rookie the engine lists as a free agent: his recent opportunity
  const gb = rkRow(page, "Germie Bernard");
  await gb.getByTestId("rk-expand").click();
  await expect(gb.getByTestId("rk-opportunity")).toContainText("79% of snaps, 22% of targets over his last three games");
  // the same rookie, this league's next action: a free agent the engine has no listed move for — unknown, said so
  const ml = rkRow(page, "Makai Lemon");
  await expect(ml).toHaveAttribute("data-availability", "free");
  await expect(ml.getByTestId("rk-next")).toHaveText("Free agent · compare in Waivers");
  await ml.getByTestId("rk-expand").click();
  await expect(ml.getByTestId("rk-claim")).toHaveAttribute("data-available", "false");
  await expect(ml.getByTestId("rk-claim")).toContainText("its best 50 of 121 moves");
  await expect(ml.getByTestId("rk-value")).toHaveCount(0); // no dynasty market value in a redraft league
  // a redraft manager is never told to move a rookie pick
  await expect(page.getByTestId("rookies")).not.toContainText(/rookie pick|move it|trade it/i);
  // the full board is searchable whatever the filter (Jonah Coleman is rostered, so not in Available)
  await page.getByTestId("rookies-search").fill("jonah coleman");
  await expect(page.getByTestId("rk-row")).toHaveCount(1);
  await expect(page.getByTestId("rk-row")).toHaveAttribute("data-availability", "rostered");
  await expect(page.getByTestId("rookies-showing")).toContainText("a search looks through the full board");
  await page.getByTestId("rookies-search").fill("");
  // the position filter
  await page.getByTestId("rookies-pos-TE").click();
  await expect(page).toHaveURL(/position=TE/);
  await expect(page.getByTestId("rk-row").first()).toContainText("TE");
  await page.getByTestId("rookies-who-all").click();
  await expect(page.getByTestId("rk-row")).toHaveCount(30);
});

test("Rookies, redraft: when the waiver engine does not answer, the lineup change is unavailable with a retry — the board stays", async ({ page }) => {
  // serveFixtures has no /api/waivers: the engine's answer fails, only that part of the row says so
  await page.goto(`/rookies?league=${SCRUBS}&team=2`);
  const ml = rkRow(page, "Makai Lemon");
  await ml.getByTestId("rk-expand").click();
  await expect(ml.getByTestId("rk-claim")).toHaveAttribute("data-available", "false");
  await expect(ml.getByTestId("rk-claim-retry")).toBeVisible();
  await expect(page.getByTestId("rookies-waiver-state")).toContainText("unavailable");
  await expect(ml.getByTestId("rk-range")).toBeVisible();
  await expect(ml.getByTestId("rk-waivers")).toBeVisible();
});

test("Rookies, dynasty: opens on your rookies and the free stashes; the count is a filter; value today and no invented movement", async ({ page }, info) => {
  const want = JSON.parse(rookiesFx(`rookies_${DYNASTY}.json`)) as { counts: Record<string, number> };
  await page.goto(`/rookies?league=${DYNASTY}&team=12`);
  await expect(page.getByTestId("rookies-who-stash")).toHaveAttribute("aria-pressed", "true");
  await page.getByTestId("rookies-more").click();
  await expect(page.getByTestId("rk-row")).toHaveCount(want.counts.mine + want.counts.free);
  await expect(page.getByTestId("rk-group")).toHaveCount(2);
  await expect(page.getByTestId("rk-group").first()).toContainText(`Your rookies (${want.counts.mine})`);
  await expect(page.locator('[data-testid="rk-row"][data-availability="identity_unresolved"]')).toHaveCount(0);
  await expect(page.getByTestId("rookies-you")).toHaveCount(0);
  // the same rookie as in the redraft league, a different next action: he is yours here, on the taxi squad
  const ml = rkRow(page, "Makai Lemon");
  await expect(ml).toHaveAttribute("data-you", "true");
  await expect(ml.getByTestId("rk-next")).toContainText("Yours, on the taxi squad");
  await ml.getByTestId("rk-expand").click();
  await expect(ml.getByTestId("rk-value")).toContainText("1,815 (DynastyProcess, superflex, 11 Dec 2026)");
  await expect(ml.getByTestId("rk-movement")).toHaveAttribute("data-available", "false");
  await expect(ml.getByTestId("rk-movement")).toContainText("No earlier snapshot yet");
  await expect(ml.getByTestId("rk-selection")).toHaveAttribute("data-available", "false"); // no draft recorded for this league
  await expect(ml.getByTestId("rk-stage")).toHaveAttribute("data-available", "false"); // no lineups recorded: no label
  await expect(ml.getByTestId("rk-waivers")).toHaveCount(0);
  await expect(page.getByTestId("rookies-labels-state")).toContainText("No Hold, Watch or Explore-trade label is given");
  await noSidewaysScroll(page);
  await shot(page, "rookies-dynasty", info.project.name);
  // "your rookies" is a working filter, and the only list of them
  await page.getByTestId("rookies-who-mine").click();
  await expect(page).toHaveURL(/who=mine/);
  await expect(page.getByTestId("rk-row")).toHaveCount(want.counts.mine);
  await expect(page.locator('[data-testid="rk-row"]:not([data-you="true"])')).toHaveCount(0);
  await expect(page.getByTestId("rk-group")).toHaveCount(0);
  await shot(page, "rookies-dynasty-mine", info.project.name);
});

test("Rookies, no league: the same list, no ownership, one invitation", async ({ context, page }, info) => {
  await context.route(/\/api\/rookies\?league=ref/, (route) => route.fulfill({ status: 200, contentType: "application/json", body: rookiesFx("rookies_ref_half.json") }));
  await page.goto("/rookies?league=ref:half");
  await expect(page.getByTestId("rookies-head")).toContainText("2026 NFL rookies");
  await expect(page.getByTestId("rookies-invite")).toHaveCount(1);
  await expect(page.getByTestId("rookies-counts")).toHaveCount(0);
  await expect(page.getByTestId("rk-next")).toHaveCount(0);
  await expect(page.getByTestId("rookies-format")).toHaveCount(0);
  await expect(page.getByTestId("rk-row")).toHaveCount(40);
  await expect(page.getByTestId("rk-row").first()).toContainText("Jeremiyah Love");
  await page.getByTestId("rk-row").first().getByTestId("rk-expand").click();
  await expect(page.getByTestId("rk-detail")).toContainText("Experts' range");
  await expect(page.getByTestId("rk-value")).toHaveCount(0);
  await noSidewaysScroll(page);
  await shot(page, "rookies-no-league", info.project.name);
});

test("Rookies: a class the source no longer carries and nobody kept is unavailable, with the classes that exist", async ({ context, page }) => {
  await context.route(/\/api\/rookies\?.*class_year=2024/, (route) =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({ available: false, reason: "class_not_available", league_id: SCRUBS, class_year: 2024, classes: { requested: 2024, on_feed: 2026, feed_stage: "post_draft", archived: [2026] }, words: "The 2024 class is not available here.", source: { name: "DynastyProcess", url: "", date_words: null } }),
    }),
  );
  await page.goto(`/rookies?league=${SCRUBS}&team=2&class=2024`);
  await expect(page.getByTestId("rookies-unavailable")).toContainText("The 2024 class is not available here.");
  await expect(page.getByTestId("rookies-other-classes")).toContainText("2026 NFL rookies");
  await expect(page.getByTestId("rk-row")).toHaveCount(0);
});

// ---- the December 2026 audit, P0 (availability): Available → Show all passes only confirmed free agents; the summary and
// the filter read ONE label (the API's `availability`); free + rostered + not matched (+ unreadable) = the class; yours ⊂
// rostered. One recorded answer per league format (web/fixtures/rookies_<league>.json: the redraft League of Scrubs,
// the superflex dynasty league).
const rookieCounts = async (page: Page) => {
  const c = page.getByTestId("rookies-counts");
  await expect(c).toBeVisible();
  const n = async (k: string) => Number((await c.getAttribute(`data-${k}`)) ?? "NaN");
  return { free: await n("free"), rostered: await n("rostered"), unmatched: await n("unmatched"), unread: await n("unread"), mine: await n("mine"), total: await n("total") };
};
for (const [name, lg, team] of [
  ["redraft (League of Scrubs)", SCRUBS, 2],
  ["dynasty (Forever Unclean)", DYNASTY, 12],
] as const) {
  test(`Rookies availability, ${name}: Available → Show all is only confirmed free agents and the counts reconcile`, async ({ page }) => {
    const want = JSON.parse(readFileSync(join(import.meta.dirname, "..", "fixtures", `rookies_${lg}.json`), "utf8")) as { counts: Record<string, number>; league_name: string };
    await page.goto(`/rookies?league=${lg}&team=${team}&who=free&all=1`);
    const c = await rookieCounts(page);
    expect(c.free + c.rostered + c.unmatched + c.unread).toBe(c.total);
    expect(c).toEqual({ free: want.counts.free, rostered: want.counts.rostered, unmatched: want.counts.identity_unresolved, unread: want.counts.data_unavailable, mine: want.counts.mine, total: want.counts.total });
    expect(c.unmatched).toBeGreaterThan(0); // the fixture has unmatched rookies: the case the audit found counted as free
    expect(c.mine).toBeLessThanOrEqual(c.rostered);
    await expect(page.getByTestId("rookies-counts")).toContainText(`In ${want.league_name}`);
    // the filter: every row free, and as many rows as the summary says
    await expect(page.getByTestId("rk-row")).toHaveCount(c.free);
    await expect(page.locator('[data-testid="rk-row"]:not([data-availability="free"])')).toHaveCount(0);
    // the unmatched have their own filter, and are never in Available
    await page.getByTestId("rookies-who-unmatched").click();
    await expect(page.getByTestId("rk-row")).toHaveCount(c.unmatched);
    await expect(page.locator('[data-testid="rk-row"]:not([data-availability="identity_unresolved"])')).toHaveCount(0);
    await expect(page.getByTestId("rk-row").first()).toContainText("ownership not checked");
    // yours ⊂ rostered
    await page.getByTestId("rookies-who-mine").click();
    await expect(page.getByTestId("rk-row")).toHaveCount(c.mine);
    await expect(page.locator('[data-testid="rk-row"]:not([data-availability="rostered"])')).toHaveCount(0);
  });
}

test("Rookies: a league switch with a filter on, both ways — a slow answer never restores the other league's ownership", async ({ context, page }) => {
  // the answer for a league can be held back (registered after serveFixtures: Playwright asks the newest route first)
  const hold: Record<string, number> = {};
  await context.route(/\/api\/rookies/, async (route) => {
    const ms = hold[new URL(route.request().url()).searchParams.get("league") ?? ""] ?? 0;
    if (ms) await new Promise((r) => setTimeout(r, ms));
    return route.fallback();
  });
  const fx = (lg: string) => JSON.parse(readFileSync(join(import.meta.dirname, "..", "fixtures", `rookies_${lg}.json`), "utf8")) as { counts: Record<string, number> };
  const shows = async (lg: string, name: string) => {
    await expect(page.getByTestId("rookies-counts")).toContainText(`In ${name}`);
    await expect(page.getByTestId("rookies-counts")).toHaveAttribute("data-free", String(fx(lg).counts.free));
    await expect(page).toHaveURL(/who=free/); // the filter survives the switch; the ownership does not
    await expect(page.locator('[data-testid="rk-row"]:not([data-availability="free"])')).toHaveCount(0);
  };
  for (const [from, fromName, to, toName] of [
    [SCRUBS, "League of Scrubs", DYNASTY, "Forever Unclean Dynasty"],
    [DYNASTY, "Forever Unclean Dynasty", SCRUBS, "League of Scrubs"],
  ] as const) {
    hold[from] = 0;
    hold[to] = 0;
    await page.goto(`/rookies?league=${from}&who=free&all=1`);
    await shows(from, fromName);
    // 1. the other league answers slowly: while it loads, nothing of the first league's ownership is on screen
    hold[to] = 1500;
    await page.getByTestId("pick-league").selectOption(to);
    await expect(page).toHaveURL(new RegExp(`league=${to}`));
    await expect(page.getByTestId("rookies-counts")).toHaveCount(0);
    await expect(page.getByTestId("rk-row")).toHaveCount(0);
    // 2. back before it lands: the first league again (its own answer), and the late answer changes nothing
    await page.getByTestId("pick-league").selectOption(from);
    await shows(from, fromName);
    await page.waitForTimeout(2000);
    await shows(from, fromName);
    // 3. and the switch itself, once the slow answer is allowed to land: the new league's ownership, the same filter
    await page.getByTestId("pick-league").selectOption(to);
    await shows(to, toName);
  }
});

// ---- the December 2026 audit: the Prospect Explorer (web/fixtures/prospects.json: nothing published, the screen as it
// is live) and the board once evaluations are published (prospects_published.json, served by a route of the test's own)
type ProspectFx = { class_year: number; season: number; total: number; n_evaluated: number; td_rule: number; stat_notes: Record<string, string | null>; rows: { athlete_id: string; name: string; position: string; level: string | null; school: string; seed_rank: number; seed_pos_rank: number; evaluated: boolean; games: number; ppg: number; points: number; rec_td: number; youtube_id: string | null; tier: string | null }[] };
const prospectFx = (name = "prospects.json") => JSON.parse(readFileSync(join(import.meta.dirname, "..", "fixtures", name), "utf8")) as ProspectFx;
const serveProspects = async (context: import("@playwright/test").BrowserContext, body: unknown) =>
  context.route(/\/api\/prospects/, (route) => route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(body) }));

test("Prospect Explorer: nothing published — the class and season in the head, a search for the rank tile, no rank-only filter, labelled ranks, a page at a time", async ({ page, isMobile }, info) => {
  const fx = prospectFx();
  expect(fx.n_evaluated).toBe(0);
  // the dynasty league on screen is full PPR and superflex: the basis stays the standardized half-PPR, and says so
  await page.goto(`/prospects?league=${DYNASTY}&team=12`);
  await expect(page.getByTestId("prospects-head")).toContainText("Prospect Explorer");
  await expect(page.getByTestId("prospects-meta")).toHaveText(`${fx.class_year} prospects · ${fx.season} college production`);
  await expect(page.getByTestId("prospects-answer")).toHaveText("Sorted by college points. ISAF grades coming soon.");
  await expect(page.getByTestId("prospects-basis")).toContainText("standardized half-PPR college points");
  await expect(page.getByTestId("prospects-basis")).toContainText("not your league's scoring");
  // P1: with nothing published there is no "ranked by us" tile or filter to answer "No prospect matches"
  await expect(page.getByTestId("prospects-search")).toBeVisible();
  await expect(page.getByTestId("tile-evaluated")).toHaveCount(0);
  await expect(page.getByTestId("prospects-who-evaluated")).toHaveCount(0);
  await expect(page.getByTestId("prospects-evaluated")).toHaveCount(0);
  await expect(page.getByTestId("prospects-empty")).toHaveCount(0);
  await expect(page.getByTestId("tile-pool").getByTestId("stat-value")).toHaveText(String(fx.total));
  // a page at a time, never the whole class: 40 rows, then 40 more; the method is folded, the caveat beside the sort
  const rows = page.getByTestId("pr-row");
  await expect(rows).toHaveCount(40);
  await expect(page.getByTestId("prospects-more")).toContainText(`40 of ${fx.total} shown`);
  await expect(page.getByTestId("prospects-howto")).not.toHaveAttribute("open", "");
  const height = await page.evaluate(() => document.documentElement.scrollHeight);
  if (isMobile) expect(height, "the phone page is one page of rows, not the class").toBeLessThan(7500);
  const howtoY = await page.getByTestId("prospects-howto-toggle").evaluate((el) => el.getBoundingClientRect().top + window.scrollY);
  const basisY = await page.getByTestId("prospects-basis").evaluate((el) => el.getBoundingClientRect().top + window.scrollY);
  expect(basisY, "the scoring basis is above the list, not under it").toBeLessThan(howtoY);
  if (isMobile) expect(basisY).toBeLessThan(1500);
  // the first row is the class's first by points, and says which rank is which
  const first = fx.rows[0];
  await expect(rows.first()).toContainText(first.name);
  await expect(rows.first().getByTestId("pr-ranks")).toContainText(`${first.position}${first.seed_pos_rank} · #${first.seed_rank} overall`);
  await expect(rows.first().getByTestId("pr-view-n")).toHaveText("1");
  await noSidewaysScroll(page);
  await shot(page, "prospects-explorer-dynasty", info.project.name);
  await page.getByTestId("prospects-more").click();
  await expect(rows).toHaveCount(80);
  await expect(page).toHaveURL(/n=80/);
  // the hook for "the capital I own": present, unavailable, with its reason (no pick inventory on this screen yet)
  await expect(page.getByTestId("prospects-capital")).toHaveAttribute("data-available", "false");
  await expect(page.getByTestId("prospects-capital")).toContainText("needs a pick inventory");
  await expect(page.getByTestId("prospects-invite")).toHaveCount(0);

  // the audit's case: FBS receivers — the first visible row is far down the class and high in his position, and says both
  const fbsWr = fx.rows.filter((x) => x.position === "WR" && x.level === "FBS").sort((a, b) => a.seed_rank - b.seed_rank);
  await page.getByTestId("prospects-pos-WR").click();
  await page.getByTestId("prospects-level-FBS").click();
  await expect(page).toHaveURL(/position=WR/);
  await expect(page).toHaveURL(/level=FBS/);
  await expect(page).not.toHaveURL(/n=80/); // a filter starts the list again
  await expect(page.getByTestId("prospects-count")).toHaveAttribute("data-matching", String(fbsWr.length));
  expect(fbsWr[1].seed_rank).toBeGreaterThan(20);
  expect(fbsWr[1].seed_pos_rank).toBeGreaterThan(2); // an FCS receiver sits between them: the position rank is the class's
  for (const [i, w] of fbsWr.slice(0, 2).entries()) {
    await expect(rows.nth(i)).toContainText(w.name);
    await expect(rows.nth(i).getByTestId("pr-ranks")).toContainText(`WR${w.seed_pos_rank} · #${w.seed_rank} overall`);
    await expect(rows.nth(i).getByTestId("pr-view-n")).toHaveText(String(i + 1));
    await expect(rows.nth(i).getByTestId("pr-within")).toContainText("WRs by points");
  }
  // FCS stays one tap away
  await page.getByTestId("prospects-level-FCS").click();
  const fcsWr = fx.rows.filter((x) => x.position === "WR" && x.level === "FCS");
  await expect(page.getByTestId("prospects-count")).toHaveAttribute("data-matching", String(fcsWr.length));
  await expect(rows.first()).toContainText("(FCS)");
  await page.getByTestId("prospects-clear").click();
  await expect(page).not.toHaveURL(/position=|level=/);

  // the search: a player or a school
  const school = fbsWr[0].school;
  await page.getByTestId("prospects-search").fill(school.toLowerCase());
  const atSchool = fx.rows.filter((x) => x.school.toLowerCase().includes(school.toLowerCase()) || x.name.toLowerCase().includes(school.toLowerCase()));
  await expect(page.getByTestId("prospects-count")).toHaveAttribute("data-matching", String(atSchool.length));
  await expect(rows.first()).toContainText(school);
  await page.getByTestId("prospects-search").fill("zzzz-nobody");
  await expect(page.getByTestId("prospects-empty")).toContainText("No prospect matches these filters.");
  await page.getByTestId("prospects-clear").click();

  // more filters: games played, points per game, school, class; within-position sort
  await page.getByTestId("prospects-more-filters").locator("summary").click();
  await page.getByTestId("prospects-games-10").click();
  await page.getByTestId("prospects-ppg-20").click();
  const strict = fx.rows.filter((x) => x.games >= 10 && x.ppg >= 20);
  await expect(page.getByTestId("prospects-count")).toHaveAttribute("data-matching", String(strict.length));
  await expect(page.getByTestId("prospects-eligibility-note")).toContainText("Nobody's declaration is in the data yet");
  await expect(page.getByTestId("prospects-declared")).toHaveCount(0); // no declaration data: no declaration filter
  await page.getByTestId("prospects-school").selectOption(school);
  await expect(page).toHaveURL(/school=/);
  await page.getByTestId("prospects-clear").click();
  await page.getByTestId("prospects-sort-pos").click();
  await expect(rows.first().getByTestId("pr-within")).toContainText("ahead of 100%");
  await expect(page.getByTestId("prospects-basis")).toContainText("Within position");
  if (!isMobile) await expect(page.getByTestId("prospects-list")).toContainText("Per game");
  await noSidewaysScroll(page);
});

test("Prospect Explorer: the watchlist is this device's and the class's own; with no league, one invitation and the same research", async ({ page }, info) => {
  const fx = prospectFx();
  await page.goto(`/prospects?league=${SCRUBS}&team=2`);
  const rows = page.getByTestId("pr-row");
  await expect(rows).toHaveCount(40);
  // an empty watchlist is a valid zero: it says so and what to do, not "no prospect matches"
  await page.getByTestId("prospects-watch-filter").click();
  await expect(page.getByTestId("prospects-empty")).toContainText(`Your ${fx.class_year} watchlist is empty`);
  await page.getByTestId("prospects-watch-filter").click();
  const second = fx.rows[1];
  await rows.nth(1).getByTestId("pr-watch").click();
  await expect(rows.nth(1).getByTestId("pr-watch")).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByTestId("prospects-watch-filter")).toContainText(`My ${fx.class_year} watchlist (1)`);
  expect(await page.evaluate((k) => localStorage.getItem(k), `ll.prospects.watch.${fx.class_year}`)).toBe(JSON.stringify([second.athlete_id]));
  expect(await page.evaluate((k) => localStorage.getItem(k), `ll.prospects.watch.${fx.class_year + 1}`)).toBeNull();
  await page.getByTestId("prospects-watch-filter").click();
  await expect(page).toHaveURL(/watch=1/);
  await expect(rows).toHaveCount(1);
  await expect(rows.first()).toContainText(second.name);
  // it is still there after a reload, and the redraft league changed nothing about the research
  await page.reload();
  await expect(rows).toHaveCount(1);
  await expect(page.getByTestId("prospects-meta")).toHaveText(`${fx.class_year} prospects · ${fx.season} college production`);
  await shot(page, "prospects-watchlist-redraft", info.project.name);
  // no league connected: the same pool, one invitation, no "your picks"
  await page.goto("/prospects?league=ref:half");
  await expect(page.getByTestId("prospects-head")).toContainText("Prospect Explorer");
  await expect(rows).toHaveCount(40);
  await expect(page.getByTestId("prospects-invite")).toHaveCount(1);
  await expect(page.getByTestId("prospects-invite").getByTestId("invite-open")).toHaveAttribute("href", "/leagues");
  await expect(page.getByTestId("prospects-capital")).toHaveCount(0);
  await shot(page, "prospects-no-league", info.project.name);
});

test("Prospect Explorer: a seed written before both sides of a touchdown pass were credited says so beside the numbers", async ({ context, page }) => {
  const fx = prospectFx();
  const note = "undercounted on this seed: the source names one scorer per touchdown pass and only he was credited";
  await serveProspects(context, { ...fx, td_rule: 1, validation: null, stat_notes: { ...fx.stat_notes, rec_td: note, pass_td: note } });
  await page.goto(`/prospects?league=${TEST_LEAGUE}&team=3&position=WR`);
  await expect(page.getByTestId("prospects-td-note")).toContainText("undercounted on this seed");
  await page.getByTestId("pr-row").first().getByTestId("pr-open").click();
  await expect(page.getByTestId("pr-sheet-stats").locator('[data-stat="rec_td"]')).toContainText("at least");
  await expect(page.getByTestId("pr-sheet-td-note")).toContainText("undercounted");
  await page.keyboard.press("Escape");
  // today's seed (the recorded answer): no such note, a plain count
  await context.unroute(/\/api\/prospects/);
  await page.goto(`/prospects?league=${DYNASTY}&team=12&position=WR`);
  await expect(page.getByTestId("pr-row")).toHaveCount(fx.rows.filter((x) => x.position === "WR").length);
  await expect(page.getByTestId("prospects-td-note")).toHaveCount(0);
  await page.getByTestId("pr-row").first().getByTestId("pr-open").click();
  await expect(page.getByTestId("pr-sheet-stats").locator('[data-stat="rec_td"]')).not.toContainText("at least");
  await expect(page.getByTestId("pr-sheet-td-note")).toHaveCount(0);
});

test("Prospect Board: once evaluations are published — N evaluated by tier, then the production pool with its own ranks", async ({ context, page, isMobile }, info) => {
  const fx = prospectFx("prospects_published.json");
  await serveProspects(context, fx);
  await page.goto(`/prospects?league=${DYNASTY}&team=12`);
  await expect(page.getByTestId("prospects-head")).toContainText("Prospect Board");
  await expect(page.getByTestId("prospects-meta")).toHaveText(`${fx.class_year} prospects · ${fx.season} college production`);
  await expect(page.getByTestId("prospects-answer")).toContainText(`${fx.n_evaluated} evaluated (last reviewed 17 Dec 2026).`);
  await expect(page.getByTestId("prospects-answer")).toContainText(`The other ${fx.total - fx.n_evaluated} are the production pool`);
  await expect(page.getByTestId("tile-evaluated").getByTestId("stat-value")).toHaveText(String(fx.n_evaluated));
  // the evaluated, by tier and the order inside it
  const ev = page.getByTestId("prospects-evaluated");
  await expect(ev.getByTestId("pr-row")).toHaveCount(fx.n_evaluated);
  await expect(ev.getByTestId("pr-tier-head")).toHaveText(["Tier 1", "Tier 2", "Watch"]);
  const want = fx.rows.filter((x) => x.evaluated);
  for (const [i, w] of want.entries()) await expect(ev.getByTestId("pr-row").nth(i)).toContainText(w.name);
  await expect(ev.getByTestId("pr-row").first().getByTestId("pr-reason")).toContainText("Risk:");
  await expect(ev.getByTestId("pr-row").first().getByTestId("pr-view-n")).toHaveText(""); // no made-up overall number for an evaluated row
  // the pool: its own heading, production ranks; the first is the class's #1 by points, never "rank 6"
  const pool = page.getByTestId("prospects-pool");
  await expect(pool).toContainText("not evaluated");
  const top = fx.rows.find((x) => !x.evaluated)!;
  expect(top.seed_rank).toBe(1);
  await expect(pool.getByTestId("pr-row").first()).toContainText(top.name);
  await expect(pool.getByTestId("pr-row").first().getByTestId("pr-ranks")).toContainText("#1 overall");
  await expect(pool.locator('[data-testid="pr-row"][data-evaluated]')).toHaveCount(0);
  // a draft is not on the page as an evaluation
  const draft = pool.locator('[data-testid="pr-row"][data-overall="11"]');
  await expect(draft).toHaveCount(1);
  await expect(draft.getByTestId("pr-reason")).toHaveCount(0);
  await noSidewaysScroll(page);
  await shot(page, "prospects-published", info.project.name);
  // the filter exists now, and holds only the evaluated
  await page.getByTestId("prospects-who-evaluated").click();
  await expect(page).toHaveURL(/who=evaluated/);
  await expect(page.getByTestId("pr-row")).toHaveCount(fx.n_evaluated);
  await expect(page.getByTestId("prospects-pool")).toHaveCount(0);
  // a recorded declaration brings its filter
  await page.getByTestId("prospects-who-evaluated").click();
  await page.getByTestId("prospects-more-filters").locator("summary").click();
  await page.getByTestId("prospects-declared-returning").click();
  await expect(page.getByTestId("prospects-count")).toHaveAttribute("data-matching", "1");
  if (!isMobile) await expect(page.getByTestId("prospects-list")).toContainText("Per game");
});

test("Prospects: a tap opens the prospect — his numbers, our evaluation, his highlight tape embedded from YouTube when the row has one", async ({ context, page }, info) => {
  // the tape is never fetched in a test: the embed's frame is aborted (youtube-nocookie.com is the CSP's frame-src)
  await context.route(/youtube-nocookie\.com/, (route) => route.abort());
  const fx = prospectFx("prospects_published.json");
  await serveProspects(context, fx);
  const top = fx.rows[0];
  await page.goto(`/prospects?league=${TEST_LEAGUE}&team=3`);
  const rows = page.getByTestId("pr-row");
  await expect(rows.first()).toContainText(top.name);
  await expect(rows.first().getByTestId("pr-tape")).toBeVisible(); // the row says it has a tape
  await expect(page.locator('[data-testid="pr-row"][data-tape]')).toHaveCount(2);
  await rows.first().getByTestId("pr-open").click();
  const sheet = page.getByTestId("pr-sheet");
  await expect(sheet).toBeVisible();
  await expect(page).toHaveURL(new RegExp(`player=${top.athlete_id}`));
  await expect(page.getByTestId("pr-sheet-name")).toContainText(top.name);
  await expect(page.getByTestId("pr-sheet-name")).toContainText("Tier 1");
  await expect(page.getByTestId("pr-sheet-status")).toContainText("Evaluated by ISAF on 2026-12-17");
  await expect(page.getByTestId("pr-sheet-notes")).toContainText("The one we want");
  await expect(page.getByTestId("pr-sheet-notes")).toContainText("Risk.");
  await expect(page.getByTestId("pr-sheet-tape").locator("iframe")).toHaveAttribute("src", "https://www.youtube-nocookie.com/embed/abcdefghijk");
  await expect(page.getByTestId("pr-sheet-stats")).toContainText("Rushing yards");
  await expect(sheet.getByRole("link", { name: "His ESPN page" })).toHaveAttribute("href", `https://www.espn.com/college-football/player/_/id/${top.athlete_id}`);
  await shot(page, "prospect-sheet", info.project.name);
  // the watchlist from the sheet; × closes it and the URL forgets him
  await page.getByTestId("pr-sheet-watch").click();
  await expect(page.getByTestId("pr-sheet-watch")).toHaveAttribute("aria-pressed", "true");
  await page.getByTestId("pr-sheet-close").click();
  await expect(sheet).toBeHidden();
  await expect(page).not.toHaveURL(/player=/);
  await expect(page.getByTestId("prospects-watch-filter")).toContainText("(1)");
  // an unevaluated player: no tape, no evaluation, and the sheet says so
  const plain = fx.rows.find((x) => !x.evaluated && !x.youtube_id)!;
  await page.getByTestId("prospects-pool").getByTestId("pr-row").first().getByTestId("pr-open").click();
  await expect(sheet).toBeVisible();
  await expect(page.getByTestId("pr-sheet-name")).toContainText(plain.name);
  await expect(page.getByTestId("pr-sheet-status")).toContainText("Not evaluated by ISAF yet");
  await expect(page.getByTestId("pr-sheet-no-tape")).toHaveText("No highlight tape yet.");
  await expect(page.getByTestId("pr-sheet-tape")).toHaveCount(0);
  await expect(page.getByTestId("pr-sheet-notes")).toHaveCount(0);
  await page.keyboard.press("Escape");
  await expect(sheet).toBeHidden();
  // a link straight to a prospect opens him
  await page.goto(`/prospects?league=${TEST_LEAGUE}&team=3&player=${top.athlete_id}`);
  await expect(page.getByTestId("pr-sheet-name")).toContainText(top.name);
});

test("Recap: the standings first, every section says its basis, the rookie drafts said when none, your rows marked", async ({ page }, info) => {
  // ---- DY-2 (Iteration 39): the season recap on the Test League (two scored weeks with player points, no starters,
  // a redraft chain: no rookie draft to grade), from web/fixtures/recap_<league>.json
  await page.goto(`/recap?league=${TEST_LEAGUE}&team=3`);
  await expect(page.getByTestId("recap-head")).toContainText("Test League: the 2026 season recap");
  await expect(page.getByTestId("recap-answer")).toContainText("2 weeks scored, the regular season is still going");
  await expect(page.getByTestId("recap-answer")).toContainText("You are Team 3.");
  await expect(page.getByTestId("tile-weeks").getByTestId("stat-value")).toHaveText("2");
  await expect(page.getByTestId("tile-teams").getByTestId("stat-value")).toHaveText("10");
  await expect(page.getByTestId("tile-trades").getByTestId("stat-value")).toHaveText("1");
  await expect(page.getByTestId("standing-row")).toHaveCount(10);
  await expect(page.locator('[data-testid="standing-row"][data-you]')).toHaveCount(1);
  await expect(page.locator('[data-testid="standing-row"][data-you]')).toContainText("Team 3");
  await expect(page.getByTestId("recap-chaos")).toContainText("Closest game");
  await expect(page.getByTestId("recap-positions")).toContainText("Sleeper did not record who started, so every rostered player counts");
  await expect(page.getByTestId("pos-row")).toHaveCount(10);
  await expect(page.getByTestId("recap-mvp")).toContainText("Josh Allen");
  await expect(page.getByTestId("mvp-row")).toHaveCount(10);
  await expect(page.getByTestId("recap-waivers")).toContainText("18 adds this season");
  await expect(page.getByTestId("recap-trades")).toContainText("1 trade this season");
  await expect(page.getByTestId("trade-row")).toContainText("De'Von Achane");
  await expect(page.getByTestId("trade-row")).toContainText("points since: not known"); // the trade is in the current, unscored week
  await expect(page.getByTestId("rookies-unavailable")).toHaveText("This league's chain has no rookie draft to grade.");
  await expect(page.getByTestId("bench-unavailable")).toContainText("Sleeper did not record who started");
  await expect(page.getByTestId("history-row")).toHaveCount(10); // ten franchises (rosters); the manager who left is named on his old roster's line
  await expect(page.locator('[data-testid="history-row"][data-you]')).toContainText("Team 3");
  await expect(page.getByTestId("recap-history")).toContainText("3 seasons in this league's history");
  await expect(page.getByTestId("superlative").first()).toContainText("The Juggernaut");
  await expect(page.getByTestId("sub-recap")).toBeVisible();
  await noSidewaysScroll(page);
  await shot(page, "recap", info.project.name);
  // the house dynasty league: no player points at all — the sections built on them say so
  await page.goto(dyn("/recap"));
  await expect(page.getByTestId("recap-answer")).toContainText("2 weeks scored");
  await expect(page.getByTestId("standing-row")).toHaveCount(12);
  await expect(page.getByTestId("positions-unavailable")).toContainText("did not record player points");
  await expect(page.getByTestId("mvp-unavailable")).toContainText("did not record player points");
  await expect(page.getByTestId("recap-waivers")).toContainText("What the pickups scored is not known");
  await expect(page.getByTestId("trade-row")).toHaveCount(4);
});

// ---- the December 2026 audit: the franchise dashboard. Three recorded leagues, kept apart: the redraft Test League
// (a market reference), the synthetic Test Dynasty (traded picks, a recorded value history) and the house dynasty
// league (taxi squads). The numbers asserted are read from the recorded answers, never typed in.
type DynFx = {
  league_name: string;
  flavour: string;
  flavour_words: string;
  rows: { name: string; value: number }[];
  picks: unknown[];
  source: { date_words: string };
  you: { team_name: string; total: number; sheet: { players: { value: number; rank: number; of: number; n_valued: number; n_players: number; n_unpriced: number; starters: { value: number; n: number }; bench: { value: number }; taxi: { value: number; n: number }; by_position: { position: string; value: number }[] }; picks: { n: number; value_min: number | null; value_max: number | null }; total: { value_min: number; value_max: number }; combined_rank: { min: number; max: number } | null; age: { overall: { weighted_age: number; n_used: number; n_priced: number } } } };
  pick_inventory: { picks: { season: number; yours: boolean; traded: boolean; key: string }[] };
};
const dynFx = (name: string) => JSON.parse(readFileSync(join(import.meta.dirname, "..", "fixtures", `dynasty_${name}.json`), "utf8")) as DynFx;
const n = (v: number) => v.toLocaleString("en-US");
const rng = (lo: number, hi: number) => (lo === hi ? n(lo) : `${n(lo)}–${n(hi)}`);
const TEST_DYN = "9000000000000000031";

test("Dynasty, redraft: a market reference with the real scale, the price list, and a shortcut that never switches by itself", async ({ page, isMobile }, info) => {
  const fx = dynFx(TEST_LEAGUE);
  await page.goto(`/dynasty?league=${TEST_LEAGUE}&team=3`);
  await expect(page.getByTestId("dynasty-reference")).toContainText("Market reference");
  await expect(page.getByTestId("dynasty-reference")).toContainText("Test League is a redraft league, so this is a market reference");
  await expect(page.getByTestId("dynasty-head")).toContainText("Test League: dynasty market reference");
  // a market reference opens on the player values; no balance sheet, age or changes view is offered for a redraft league
  await expect(page.getByTestId("dyn-row")).toHaveCount(60);
  for (const v of ["balance", "age", "changes"]) await expect(page.getByTestId(`dynasty-views-${v}`)).toHaveCount(0);
  // the audit's label finding: the top value is above 10,000, the words name no ceiling, and the bar still fits
  expect(fx.rows[0].value).toBeGreaterThan(10000);
  await expect(page.getByTestId("dyn-row").first()).toContainText(fx.rows[0].name);
  await expect(page.getByTestId("dyn-row").first()).toContainText(n(fx.rows[0].value));
  await expect(page.getByTestId("dynasty-scale")).toContainText("DynastyProcess value");
  await expect(page.getByTestId("dynasty-scale")).toContainText("No upper bound is assumed");
  await expect(page.getByTestId("dynasty")).not.toContainText("0–10,000");
  const widths = await page.getByTestId("dyn-bar").evaluateAll((els) => els.map((e) => parseFloat((e as HTMLElement).style.width)));
  expect(Math.max(...widths)).toBe(100);
  expect(Math.min(...widths)).toBeGreaterThanOrEqual(0);
  await expect(page.locator('[data-testid="dyn-row"][data-you]').first()).toContainText("you");
  // the valuation format and the date are on every view; the league's own format carries no override mark
  await expect(page.getByTestId("dynasty-format-1qb")).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByTestId("dynasty-format-bar")).toContainText("Valuation format");
  await expect(page.getByTestId("dynasty")).not.toContainText("Flavour");
  await expect(page.getByTestId("dynasty-override")).toHaveCount(0);
  for (const v of ["rosters", "picks", "players"]) {
    await page.getByTestId(`dynasty-views-${v}`).click();
    await expect(page.getByTestId("dynasty-format-date")).toContainText(`values of ${fx.source.date_words}`);
  }
  await page.getByTestId("dynasty-views-rosters").click();
  await expect(page.getByTestId("dyn-roster")).toHaveCount(10);
  await expect(page.locator('[data-testid="dyn-roster"][data-you]')).toContainText("(you)");
  await expect(page.locator('[data-testid="dyn-roster"][data-you]').getByTestId("dyn-roster-players")).toHaveText(n(fx.you.total));
  // a redraft league holds no future picks: the inventory is inapplicable and says so; the price list takes its place
  await page.getByTestId("dynasty-views-picks").click();
  await expect(page.getByTestId("picks-none")).toContainText("A redraft league holds no future picks");
  await expect(page.getByTestId("inv-pick")).toHaveCount(0);
  await expect(page.getByTestId("dyn-pick")).toHaveCount(12);
  await page.getByTestId("prices-all").click();
  await expect(page.getByTestId("dyn-pick")).toHaveCount(fx.picks.length); // every entry of the source's list is kept
  await noSidewaysScroll(page);
  await page.getByTestId("dynasty-views-players").click();
  await expect(page.getByTestId("sub-dynasty")).toBeVisible();
  await shot(page, "dynasty-redraft", info.project.name);
  // the position filter is on the screen (one answer holds every position); "Show all" lists the rest
  await page.getByTestId("dynasty-pos-QB").click();
  await expect(page).toHaveURL(/position=QB/);
  const count = await page.getByTestId("dyn-row").count();
  expect(count).toBeGreaterThan(5);
  expect(count).toBeLessThan(60);
  const qbWidths = await page.getByTestId("dyn-bar").evaluateAll((els) => els.map((e) => parseFloat((e as HTMLElement).style.width)));
  expect(Math.max(...qbWidths)).toBe(100); // the bars fit the maximum of the rows on screen
  await page.getByTestId("dynasty-pos-ALL").click();
  await page.getByTestId("dynasty-more").click();
  await expect(page.getByTestId("dyn-row")).toHaveCount(fx.rows.length);
  // the shortcut to a saved dynasty league is offered, and the league changes only when it is tapped
  await expect(page.getByTestId("dynasty-shortcut")).toHaveCount(1);
  await expect(page.getByTestId("dynasty-shortcut")).toHaveText("Open Forever Unclean Dynasty");
  await expect(page).toHaveURL(new RegExp(`league=${TEST_LEAGUE}`));
  await page.getByTestId("dynasty-shortcut").click();
  await expect(page).toHaveURL(new RegExp(`league=${DYNASTY}`));
  await expect(page.getByTestId("dynasty-balance")).toBeVisible();
  await expect(page.getByTestId("dynasty-reference")).toHaveCount(0);
  if (isMobile) await noSidewaysScroll(page);
  // a league with no recorded answer: the head and an error card, never a blank page
  await page.goto(`/dynasty?league=9000000000000000099&team=2`);
  await expect(page.getByTestId("dynasty-head")).toBeVisible();
  await expect(page.getByTestId("error-card")).toBeVisible();
});

test("Dynasty, Test Dynasty: the balance sheet reconciles; the next draft's picks with their owners; age; dated changes", async ({ page }, info) => {
  const fx = dynFx(TEST_DYN);
  const y = fx.you.sheet;
  await page.goto(`/dynasty?league=${TEST_DYN}&team=1`);
  // the balance sheet is the default view of a dynasty league: players, capital and the total at one date and format
  await expect(page.getByTestId("dynasty-views-balance")).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByTestId("dynasty-head")).toContainText("Test Dynasty: franchise value");
  await expect(page.getByTestId("tile-players").getByTestId("stat-value")).toHaveText(n(y.players.value));
  await expect(page.getByTestId("tile-players")).toContainText(`${y.players.n_valued} of ${y.players.n_players} players priced · rank ${y.players.rank} of ${y.players.of}`);
  expect(y.picks.value_min).not.toBe(y.picks.value_max); // no slot is confirmed: capital is a range, never a midpoint
  await expect(page.getByTestId("tile-capital").getByTestId("stat-value")).toHaveText(rng(y.picks.value_min!, y.picks.value_max!));
  await expect(page.getByTestId("tile-capital")).toContainText(`${y.picks.n} unspent picks`);
  await expect(page.getByTestId("tile-total").getByTestId("stat-value")).toHaveText(rng(y.total.value_min, y.total.value_max));
  expect(y.total.value_min).toBe(y.players.value + y.picks.value_min!);
  expect(y.total.value_max).toBe(y.players.value + y.picks.value_max!);
  await expect(page.getByTestId("tile-total")).toContainText(`rank ${y.combined_rank!.min}–${y.combined_rank!.max} of ${y.players.of}`);
  await expect(page.getByTestId("balance-basis")).toContainText(`${n(y.players.value)} in players + ${rng(y.picks.value_min!, y.picks.value_max!)} in picks = ${rng(y.total.value_min, y.total.value_max)}`);
  await expect(page.getByTestId("balance-basis")).toContainText(`in ${fx.flavour_words} on the values of ${fx.source.date_words}`);
  // the splits reconcile on the screen, and the unpriced player is said, not zeroed
  expect(y.players.starters.value + y.players.bench.value + y.players.taxi.value).toBe(y.players.value);
  await expect(page.getByTestId("split-starters")).toContainText(n(y.players.starters.value));
  await expect(page.getByTestId("split-bench")).toContainText(n(y.players.bench.value));
  await expect(page.getByTestId("split-sum")).toContainText(n(y.players.value));
  await expect(page.getByTestId("pos-sum")).toContainText(n(y.players.value));
  for (const b of y.players.by_position) await expect(page.getByTestId(`pos-${b.position}`)).toContainText(n(b.value));
  await expect(page.getByTestId("starter-words")).toContainText("best legal lineup by market value");
  await expect(page.getByTestId("balance-unpriced-note")).toContainText(`${y.players.n_unpriced} player without a market price is listed below and not added as zero`);
  await expect(page.getByTestId("coverage-players")).toContainText(`${y.players.n_valued} of ${y.players.n_players} players`);
  await page.getByTestId("balance-unpriced").click();
  await expect(page.getByTestId("unpriced-row")).toHaveCount(y.players.n_unpriced);
  await page.getByTestId("balance-lineup").click();
  await expect(page.getByTestId("lineup-slot")).toHaveCount(y.players.starters.n);
  await expect(page.getByTestId("lineup-slot").last()).toContainText("SUPERFLEX");
  await noSidewaysScroll(page);
  await shot(page, "dynasty-balance", info.project.name);

  // pick inventory: the next open draft first; original team, current owner, slot unresolved, a range; the class link
  await page.getByTestId("dynasty-views-picks").click();
  await expect(page.getByTestId("dynasty-format-date")).toContainText(fx.source.date_words);
  const next = fx.pick_inventory.picks.filter((p) => p.season === 2027);
  await expect(page.getByTestId("dynasty-picks")).toContainText("Pick inventory: the 2027 draft");
  await expect(page.getByTestId("picks-season-2027")).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByTestId("picks-season-2027")).toContainText("2027 (next)");
  await expect(page.getByTestId("inv-pick")).toHaveCount(next.length);
  await expect(page.getByTestId("picks-order")).toContainText("not set on Sleeper yet");
  await expect(page.getByTestId("picks-order")).toContainText("unresolved");
  await expect(page.getByTestId("picks-prospects")).toHaveAttribute("href", /\/prospects\?league=9000000000000000031&team=1&class=2027/);
  await expect(page.getByTestId("picks-ownership")).toContainText("Ownership follows Sleeper's traded-pick records");
  // two firsts from one trade: two rows, each named by the team it came from, both held by you
  const comets = page.locator('[data-testid="inv-pick"][data-key="2027-1-3"]');
  await expect(comets).toContainText("1st · Comets' pick");
  await expect(comets).toContainText("Held by you (traded) · slot unresolved");
  await expect(comets.getByTestId("inv-price")).toContainText("–"); // a range, not one invented number
  await expect(page.locator('[data-testid="inv-pick"][data-key="2027-1-4"]')).toContainText("Dynamo's pick");
  await expect(page.locator('[data-testid="inv-pick"][data-key="2027-2-6"]')).toContainText("Held by Eagles (traded)"); // traded twice: its holder now
  await page.getByTestId("picks-mode-mine").click();
  await expect(page.getByTestId("inv-pick")).toHaveCount(next.filter((p) => p.yours).length);
  await page.getByTestId("picks-season-2028").click();
  await expect(page.getByTestId("dynasty-picks")).toContainText("Pick inventory: the 2028 draft");
  await noSidewaysScroll(page);
  await shot(page, "dynasty-picks", info.project.name);
  // the source's whole price list, past slots included, is the second view
  await page.getByTestId("picks-mode-prices").click();
  await expect(page.getByTestId("dyn-pick").first()).toContainText("2026 Pick 1.01");
  await page.getByTestId("prices-all").click();
  await expect(page.getByTestId("dyn-pick")).toHaveCount(fx.picks.length);
  await expect(page.getByTestId("prices-words")).toContainText("says nothing about who holds a pick");

  // age: weighted by value, with its coverage and the note that age is not discounted twice
  await page.getByTestId("dynasty-views-age").click();
  await expect(page.getByTestId("dynasty-format-date")).toContainText(fx.source.date_words);
  await expect(page.getByTestId("age-row")).toHaveCount(5);
  await expect(page.locator('[data-testid="age-row"][data-position="All"]').getByTestId("age-value")).toHaveText(y.age.overall.weighted_age.toFixed(1));
  await expect(page.locator('[data-testid="age-row"][data-position="All"]').getByTestId("age-coverage")).toContainText(`${y.age.overall.n_used} of ${y.age.overall.n_priced} priced players have an age`);
  await expect(page.getByTestId("age-words")).toContainText("in proportion to his market value");
  await expect(page.getByTestId("age-note")).toContainText("Consensus prices already include age");
  await expect(page.getByTestId("age-note")).toContainText("no future price is modelled");
  await noSidewaysScroll(page);
  await shot(page, "dynasty-age", info.project.name);

  // dated changes between two recorded snapshots: every kind of change on its own line, and the lines add up
  type Chg = { from: string; player_value: { from: number; to: number; change: number }; retained: { change: number }; outgoing: { n: number; value: number; rows: { name: string }[] }; rank: { from: number; to: number } };
  const chg = JSON.parse(readFileSync(join(import.meta.dirname, "..", "fixtures", `dynasty_changes_${TEST_DYN}.json`), "utf8")) as Chg;
  await page.getByTestId("dynasty-views-changes").click();
  await expect(page.getByTestId("dynasty-changes")).toHaveAttribute("data-state", "ready");
  await expect(page.getByTestId("changes-basis")).toContainText("Past prices are never rebuilt from today's values");
  await expect(page.getByTestId("changes-from")).toHaveValue(chg.from);
  const sign = (v: number) => `${v > 0 ? "+" : v < 0 ? "−" : ""}${n(Math.abs(v))}`;
  await expect(page.getByTestId("chg-players").getByTestId("stat-value")).toHaveText(sign(chg.player_value.change));
  await expect(page.getByTestId("chg-rank").getByTestId("stat-value")).toHaveText(`${chg.rank.from} → ${chg.rank.to}`);
  await expect(page.getByTestId("line-retained")).toContainText(sign(chg.retained.change));
  await expect(page.getByTestId("line-outgoing")).toContainText(sign(-chg.outgoing.value));
  await expect(page.getByTestId("line-sum")).toContainText(sign(chg.player_value.change));
  expect(chg.player_value.change).toBe(chg.retained.change - chg.outgoing.value);
  await expect(page.getByTestId("changes-reconcile")).toContainText("The lines add up to the change.");
  await expect(page.getByTestId("chg-outgoing")).toHaveCount(chg.outgoing.n);
  await expect(page.getByTestId("chg-outgoing").first()).toContainText(chg.outgoing.rows[0].name);
  await expect(page.getByTestId("line-coverage")).toContainText("not a gain or a loss");
  await noSidewaysScroll(page);
  await shot(page, "dynasty-changes", info.project.name);
  // a manual format has no snapshots of its own: nothing is borrowed from the league's format
  await page.getByTestId("dynasty-format-1qb").click();
  await expect(page.getByTestId("dynasty-override")).toHaveText("Manual format");
  await expect(page.getByTestId("changes-waiting")).toContainText("No snapshot has been recorded for this league yet");
  await expect(page.getByTestId("changes-waiting")).toContainText("Snapshots are recorded in the league's own format only");
  await expect(page.getByTestId("changes-tiles")).toHaveCount(0);
  await page.getByTestId("dynasty-use-league").click();
  await expect(page.getByTestId("changes-tiles")).toBeVisible();
});

test("Dynasty, the house league: taxi and bench apart, the league table with ranges, history not recorded yet, the market card first", async ({ page, isMobile }, info) => {
  const fx = dynFx(DYNASTY);
  const y = fx.you.sheet;
  await page.goto(`/dynasty?league=${DYNASTY}&team=12`);
  await expect(page.getByTestId("dynasty-format-sf")).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByTestId("dynasty-answer")).toContainText(`${fx.you.team_name} holds ${n(y.players.value)} in players`);
  await expect(page.getByTestId("tile-players").getByTestId("stat-value")).toHaveText(n(y.players.value));
  expect(y.players.taxi.n).toBeGreaterThan(0); // this league has a taxi squad
  await expect(page.getByTestId("split-taxi")).toContainText(n(y.players.taxi.value));
  await expect(page.getByTestId("split-taxi")).toContainText("cannot start until promoted");
  await expect(page.getByTestId("split-sum")).toContainText(n(y.players.value));
  await expect(page.getByTestId("coverage-players")).toContainText(`${y.players.n_valued} of ${y.players.n_players} players`);
  await shot(page, "dynasty-house", info.project.name);
  // the league: player-only rank for every roster, the range with picks beside it
  await page.getByTestId("dynasty-views-rosters").click();
  await expect(page.getByTestId("dyn-roster")).toHaveCount(12);
  await expect(page.locator('[data-testid="dyn-roster"][data-you]').getByTestId("dyn-roster-players")).toHaveText(n(y.players.value));
  await expect(page.locator('[data-testid="dyn-roster"][data-you]').getByTestId("dyn-roster-total")).toContainText(rng(y.total.value_min, y.total.value_max));
  await expect(page.getByTestId("dynasty-rank-words")).toContainText("Ranked on players plus picks");
  if (isMobile) await noSidewaysScroll(page);
  // no snapshot store answers in this recording: the screen says recording has not started, and compares nothing
  await page.getByTestId("dynasty-views-changes").click();
  await expect(page.getByTestId("changes-off")).toContainText("Value history is not being recorded here yet");
  await expect(page.getByTestId("changes-tiles")).toHaveCount(0);
  // a player opened from the long-term ranking: the market card leads, the weekly view follows
  await page.getByTestId("dynasty-views-players").click();
  await expect(page.getByTestId("dyn-row").first()).toContainText("Josh Allen");
  const row = page.getByTestId("dyn-row").filter({ hasText: "Amon-Ra St. Brown" });
  const value = fx.rows.find((r) => r.name === "Amon-Ra St. Brown")!.value;
  await row.getByRole("button").click();
  await expect(page.getByTestId("pane-market")).toBeVisible();
  await expect(page.getByTestId("pane-market")).toContainText("Market value · Superflex");
  await expect(page.getByTestId("pane-market-value")).toHaveText(n(value));
  await expect(page.getByTestId("pane-market")).toContainText("not a weekly projection");
  await expect(page.getByTestId("pane-weekly-label")).toBeVisible();
  const order = await page.getByTestId("drawer-overview").first().evaluate((el) => {
    const ids = [...el.querySelectorAll("[data-testid]")].map((e) => e.getAttribute("data-testid"));
    return [ids.indexOf("pane-market"), ids.indexOf("pane-card")];
  });
  expect(order[0]).toBeGreaterThanOrEqual(0);
  expect(order[0]).toBeLessThan(order[1]); // the market card is first, his weekly card is still there
  await shot(page, "dynasty-player", info.project.name, false);
});

test("Prospects: the picks you own in the class on screen, from the league's pick inventory (Test Dynasty)", async ({ page }) => {
  const cap = JSON.parse(readFileSync(join(import.meta.dirname, "..", "fixtures", `dynasty_capital_${TEST_DYN}.json`), "utf8")) as { picks: { season: number; label: string }[] };
  const cls = prospectFx().class_year;
  const mine = cap.picks.filter((p) => p.season === cls);
  expect(mine.length).toBeGreaterThan(1);
  await page.goto(`/prospects?league=${TEST_DYN}&team=1`);
  const box = page.getByTestId("prospects-capital");
  await expect(box).toHaveAttribute("data-available", "true");
  await expect(box).toContainText(`Your ${cls} picks: ${mine.length}.`);
  for (const p of mine) await expect(box).toContainText(p.label); // two firsts from one trade read apart, by the team each came from
  await expect(box).toContainText("Ownership follows Sleeper's traded-pick records");
  await expect(box).toContainText("no slot is shown");
  await expect(page.getByTestId("prospects-capital-link")).toHaveAttribute("href", /\/dynasty\?league=9000000000000000031&team=1&view=picks/);
});

test("Dynasty: switching leagues both ways with a team, a view and a format override active never carries the old league over", async ({ page, context }) => {
  const hold: Record<string, number> = {};
  await context.route(/\/api\/dynasty\?/, async (route) => {
    const ms = hold[new URL(route.request().url()).searchParams.get("league") ?? ""] ?? 0;
    if (ms) await new Promise((r) => setTimeout(r, ms));
    return route.fallback();
  });
  const scrubs = dynFx(SCRUBS);
  const house = dynFx(DYNASTY);
  const houseOver = dynFx(`${DYNASTY}_1qb`);
  const scrubsOver = dynFx(`${SCRUBS}_sf`);
  const main = page.getByTestId("dynasty");
  await page.goto(`/dynasty?league=${SCRUBS}&team=2`); // the team picked in each league is remembered on this device
  await expect(main).toHaveAttribute("data-league", SCRUBS);
  // 1. the dynasty league, the League view, a manual One QB override: every number is the override's, and it is marked
  await page.goto(`/dynasty?league=${DYNASTY}&team=12&view=rosters&flavour=1qb`);
  await expect(main).toHaveAttribute("data-league", DYNASTY);
  await expect(main).toHaveAttribute("data-format", "1qb");
  await expect(page.getByTestId("dynasty-override")).toHaveText("Manual format");
  await expect(page.getByTestId("dynasty-format-line")).toContainText("not this league's own format (Superflex");
  await expect(page.locator('[data-testid="dyn-roster"][data-you]').getByTestId("dyn-roster-players")).toHaveText(n(houseOver.you.total));
  expect(houseOver.you.total).not.toBe(house.you.total);
  // 2. to the redraft league, which answers slowly: nothing of the dynasty league stays on screen while it loads
  hold[SCRUBS] = 1500;
  await page.getByTestId("pick-league").selectOption(SCRUBS);
  await expect(page).toHaveURL(new RegExp(`league=${SCRUBS}`));
  await expect(page).not.toHaveURL(/flavour=/); // the override belonged to the league it was picked in
  await expect(page.getByTestId("dyn-roster")).toHaveCount(0);
  await expect(page.getByTestId("dynasty-override")).toHaveCount(0);
  await expect(page.getByTestId("loading")).toBeVisible();
  // 3. it lands: the redraft league's own format, date, rosters and units; the view kept; marked a market reference
  await expect(main).toHaveAttribute("data-league", SCRUBS);
  await expect(main).toHaveAttribute("data-format", scrubs.flavour);
  await expect(page.getByTestId("dynasty-reference")).toContainText(`${scrubs.league_name} is a redraft league`);
  await expect(page.getByTestId("dynasty-format-1qb")).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByTestId("dynasty-override")).toHaveCount(0);
  await expect(page.getByTestId("dynasty-format-date")).toContainText(`values of ${scrubs.source.date_words}`);
  await expect(page).toHaveURL(/view=rosters/);
  await expect(page.getByTestId("dyn-roster")).toHaveCount(10);
  await expect(page.locator('[data-testid="dyn-roster"][data-you]')).toContainText(scrubs.you.team_name);
  await expect(page.locator('[data-testid="dyn-roster"][data-you]').getByTestId("dyn-roster-players")).toHaveText(n(scrubs.you.total));
  // 4. a superflex override here, then back to the dynasty league (slow): superflex there is the league's own, unmarked
  await page.getByTestId("dynasty-format-sf").click();
  await expect(page.getByTestId("dynasty-override")).toHaveText("Manual format");
  await expect(page.locator('[data-testid="dyn-roster"][data-you]').getByTestId("dyn-roster-players")).toHaveText(n(scrubsOver.you.total));
  await page.getByTestId("dynasty-use-league").click(); // "Use league settings" is the way back
  await expect(page.getByTestId("dynasty-override")).toHaveCount(0);
  await expect(page).not.toHaveURL(/flavour=/);
  await page.getByTestId("dynasty-format-sf").click();
  await expect(page.getByTestId("dynasty-override")).toHaveText("Manual format");
  hold[DYNASTY] = 1500;
  hold[SCRUBS] = 0;
  await page.getByTestId("pick-league").selectOption(DYNASTY);
  await expect(page.getByTestId("dyn-roster")).toHaveCount(0);
  await expect(page.getByTestId("dynasty-reference")).toHaveCount(0);
  // 5. back and forth before the slow answer lands: the late answer changes nothing
  await page.getByTestId("pick-league").selectOption(SCRUBS);
  await expect(main).toHaveAttribute("data-league", SCRUBS);
  await expect(page.getByTestId("dynasty-override")).toHaveCount(0);
  await page.waitForTimeout(2000);
  await expect(main).toHaveAttribute("data-league", SCRUBS);
  await expect(page.locator('[data-testid="dyn-roster"][data-you]').getByTestId("dyn-roster-players")).toHaveText(n(scrubs.you.total));
  // 6. and the switch itself: the dynasty league in its own superflex, its twelve rosters, no reference mark
  await page.getByTestId("pick-league").selectOption(DYNASTY);
  await expect(main).toHaveAttribute("data-league", DYNASTY);
  await expect(main).toHaveAttribute("data-format", "sf");
  await expect(page).not.toHaveURL(/flavour=/);
  await expect(page.getByTestId("dynasty-override")).toHaveCount(0);
  await expect(page.getByTestId("dynasty-reference")).toHaveCount(0);
  await expect(page.getByTestId("dyn-roster")).toHaveCount(12);
  await expect(page.locator('[data-testid="dyn-roster"][data-you]').getByTestId("dyn-roster-players")).toHaveText(n(house.you.total));
  await expect(page.getByTestId("dynasty-views-balance")).toBeVisible(); // the dynasty views are back
});
// ---- end DY-3

// every screen, light and dark, at this project's size: no sideways scroll, the screen's answer on screen; screenshots
const SCREENS: { name: string; url: string; ready: string }[] = [
  { name: "week", url: dyn("/"), ready: "decision-card" },
  { name: "ros", url: dyn("/ros", "&position=WR&view=points"), ready: "ros-answer" }, // IB-3: the scoring view (lineup: ib3)
  { name: "player", url: `/player/00-0036963?league=${DYNASTY}&team=12`, ready: "game-log-answer" },
  { name: "trends", url: dyn("/trends"), ready: "trends-answer" },
  { name: "matchups", url: dyn("/matchups"), ready: "cb-card" },
  { name: "players", url: dyn("/players"), ready: "players-table" },
  { name: "receivers", url: dyn("/receivers", "&view=cards"), ready: "receivers-detail" }, // ---- II-3: the role cards
  { name: "compare", url: dyn("/compare"), ready: "compare-group" },
  { name: "about", url: dyn("/about"), ready: "record-answer" },
  { name: "leagues", url: "/leagues", ready: "username-form" },
];
for (const scheme of ["light", "dark"] as const) {
  test(`every screen in ${scheme}: no sideways scroll, the answer on screen (screenshots)`, async ({ browser }, info) => {
    test.setTimeout(120_000);
    const ctx = await browser.newContext({ ...info.project.use, colorScheme: scheme });
    await serveFixtures(ctx);
    const page = await ctx.newPage();
    for (const s of SCREENS) {
      await page.goto(s.url);
      await expect(page.getByTestId(s.ready).first()).toBeVisible();
      await page.evaluate(() => document.fonts.ready);
      await noSidewaysScroll(page);
      const bg = await page.evaluate(() => getComputedStyle(document.body).backgroundColor);
      if (scheme === "dark") expect(bg, `${s.name}: dark background`).toBe("rgb(11, 16, 23)");
      else expect(bg, `${s.name}: light background`).toBe("rgb(242, 244, 247)");
      await page.screenshot({ path: join(G3_SHOTS, `g3_${s.name}_${info.project.name}_${scheme}.png`), fullPage: true });
    }
    await ctx.close();
  });
}
