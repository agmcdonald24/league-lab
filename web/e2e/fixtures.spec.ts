// The web app, phase 1 (plan F2), on fixtures (e2e/fixtures.ts answers every /api call from web/fixtures/*.json):
// the stranger's path — password → Sleeper username → league picker → My Week → tap a player → his card → Back (same
// scroll) → rest of season → our record — at 390 × 844 (phone) and 1300 × 900 (desktop), for a league the database
// has never seen (the fictional Test League) and for the house leagues. Screenshots: SHOTS_DIR (default e2e/.out).
import { expect, test, type Locator, type Page } from "@playwright/test";
import { mkdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import {
  DYNASTY,
  FIXTURE_PASSWORD,
  SCRUBS,
  serveFixtures,
  TEST_LEAGUE,
} from "./fixtures";

// ---- IX-3 round 2 (Wave I-X): under 900 px the Stats filters fold behind one "Filters" button — a phone test opens it
// before it uses a folded control (a no-op on a desktop, or when it is open)
async function openFilters(page: import("@playwright/test").Page) {
  const t = page.getByTestId("stats-filters-toggle");
  if (
    (await t.count()) &&
    (await t.isVisible()) &&
    (await t.getAttribute("aria-expanded")) !== "true"
  )
    await t.click();
}

const SHOTS = process.env.SHOTS_DIR ?? join(import.meta.dirname, ".out");
mkdirSync(SHOTS, { recursive: true });

// ISAF (setup slice): under 768 px league and team are one control in the bar; a tap opens the two selects in a sheet
async function openContext(page: Page) {
  const ctl = page.getByTestId("context-open");
  if (await ctl.isVisible()) await ctl.click();
}

async function noSidewaysScroll(page: Page) {
  const { sw, iw } = await page.evaluate(() => ({
    sw: document.documentElement.scrollWidth,
    iw: window.innerWidth,
  }));
  expect(sw, "page wider than the screen").toBeLessThanOrEqual(iw);
}

async function tap(page: Page, loc: Locator, isMobile: boolean) {
  if (isMobile) await loc.tap();
  else await loc.click();
}

// ISAF nav (PR 1): the season outlook is a Team screen (Team → Season outlook: two taps from Week)
async function openSeason(page: Page, isMobile: boolean) {
  await tap(page, page.getByTestId("tab-team"), isMobile);
  await tap(page, page.getByTestId("sub-ros"), isMobile);
}

// ISAF nav (PR 1): a research tool is picked from the chooser ("All tools" on a research screen)
async function openTool(page: Page, key: string, isMobile: boolean) {
  await tap(page, page.getByTestId("all-tools"), isMobile);
  await tap(page, page.getByTestId(`tool-${key}`), isMobile);
}

// IB-1 (Wave I-B): About the numbers is in the top bar's overflow menu (⋯), not a tab
async function openAbout(page: Page, isMobile: boolean) {
  await tap(page, page.getByTestId("overflow"), isMobile);
  await tap(page, page.getByTestId("menu-about"), isMobile);
}

async function shot(page: Page, name: string, project: string, full = true) {
  await page.screenshot({
    path: join(SHOTS, `f2_${name}_${project}.png`),
    fullPage: full,
  });
}

test.beforeEach(async ({ context }) => {
  await serveFixtures(context); // signed in (no gate) unless a test serves its own
});

test("a stranger: password → username → picker → My Week → player → Back → rest of season → record (Test League, no database)", async ({
  browser,
  isMobile,
}, info) => {
  const context = await browser.newContext({
    ...info.project.use,
    serviceWorkers: "block",
  });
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
  await expect(page.getByTestId("username-error")).toContainText(
    "Sleeper has no user called “nobody_here”",
  );
  await page.getByTestId("username").fill("fixture_user");
  await page.getByTestId("username-go").click();

  // 3. the picker: the user's leagues this season (name, size + scoring, the user's own team)
  const rows = page.getByTestId("league-row");
  await expect(rows).toHaveCount(3);
  await expect(rows.nth(0)).toContainText("Forever Unclean Dynasty");
  const testRow = page.locator(
    `[data-testid="league-row"][data-league="${TEST_LEAGUE}"]`,
  );
  await expect(testRow).toContainText("Test League");
  await expect(testRow).toContainText("10-team redraft · half PPR"); // size + scoring (the label starts with the size)
  await expect(testRow).toContainText("Your team: Fixture Falcons");
  await noSidewaysScroll(page);
  await shot(page, "picker", project);

  // 4. one tap → My Week for a league the database has never seen, the user's team pre-selected
  await tap(page, testRow, isMobile);
  await expect(page).toHaveURL(new RegExp(`/\\?league=${TEST_LEAGUE}&team=3$`));
  await expect(page.getByTestId("team-name")).toHaveText("Fixture Falcons");
  await expect(page.getByTestId("record-line")).toHaveText(
    "2–1 · #3 in the league", // WK-A: record · standing (was "2-1, #3 in the league")
  );
  // WK-A (on purpose): the scoreboard — both totals and the opponent, no sentence repeating them (IX-4's line was
  // "Week 4 vs Hail Marys: you project 134, they project 108.")
  await expect(page.getByTestId("matchup-mine")).toHaveText("134");
  await expect(page.getByTestId("matchup-theirs")).toHaveText("108");
  await expect(page.getByTestId("matchup-opponent")).toHaveText("Hail Marys");
  await expect(page.getByTestId("matchup-basis")).toHaveText(
    "Each side's best lineup by our projections.",
  );
  await expect(page.getByTestId("decision-card")).toHaveCount(3);
  const first = page.getByTestId("decision-card").first();
  const box = (await first.boundingBox())!;
  expect(
    box.y + box.height,
    "the first card ends below the first screen",
  ).toBeLessThanOrEqual(page.viewportSize()!.height);
  expect(
    await page.getByTestId("lineup").locator("thead th").count(),
  ).toBeLessThanOrEqual(5);
  await expect(page.getByTestId("pick-team")).toHaveValue("3");
  await noSidewaysScroll(page);
  expect(await page.getByText(/not in the database/i).count()).toBe(0);
  await shot(page, "week_test", project, false);
  await page.getByTestId("lineup-full").locator("summary").click();
  await page.getByTestId("howto").locator("summary").click();
  await noSidewaysScroll(page);
  await shot(page, "week_test_full", project);

  // 5. a name in the lineup: one tap, same tab → the player card in this league
  const link = page
    .getByTestId("lineup")
    .locator("a", { hasText: "Trey McBride" });
  await link.scrollIntoViewIfNeeded();
  await page.evaluate(() => window.scrollBy(0, 40));
  const y = await page.evaluate(() => window.scrollY);
  expect(y).toBeGreaterThan(0);
  const h0 = await page.evaluate(() => history.length);
  await tap(page, link, isMobile); // IB-1: a lineup name opens the research pane; "Full page" his page
  await expect(page.getByTestId("pane")).toBeVisible();
  await tap(page, page.getByTestId("pane-full"), isMobile);
  await expect(page).toHaveURL(
    new RegExp(`/player/00-0037744\\?league=${TEST_LEAGUE}&team=3$`),
  );
  await expect(page.getByTestId("player-name")).toHaveText("Trey McBride");
  expect(await page.evaluate(() => history.length)).toBe(h0 + 1);
  for (const s of ["projection", "availability", "usage", "signals"])
    await expect(page.getByTestId(`section-${s}`)).toBeVisible();
  await expect(page.getByTestId("section-value")).toHaveCount(0); // listed in `missing`: omitted, said in one line
  await expect(page.getByTestId("missing")).toHaveText(
    "Not shown for Test League yet: Value.",
  );
  await expect(page.getByTestId("section-projection")).toContainText(
    /Rest of season( \(weeks? [\d–]+\))?: \d+ points over \d+ games/,
  );
  await expect(
    page
      .getByTestId("section-projection")
      .getByRole("link", { name: "Every TE for the rest of the season" }),
  ).toBeVisible();
  await noSidewaysScroll(page);
  await shot(page, "player_test", project);

  // 6. Back: My Week at the same scroll position
  await tap(page, page.getByTestId("back"), isMobile);
  await expect(page).toHaveURL(new RegExp(`/\\?league=${TEST_LEAGUE}&team=3$`));
  await expect(page.getByTestId("decision-card").first()).toBeVisible();
  await expect.poll(() => page.evaluate(() => window.scrollY)).toBe(y);

  // 7. rest of season: the answer first, then yours, then the list; K / DEF because this league starts them
  await openSeason(page, isMobile); // ISAF nav: Team · Season outlook
  await expect(page).toHaveURL(
    new RegExp(`/ros\\?league=${TEST_LEAGUE}&team=3$`),
  );
  // II-4: "My roster outlook" leads with a team picked; "Rest-of-season projections" is the third view (was IB-3's two)
  await expect(page.getByTestId("ros-title")).toHaveText("My roster outlook");
  await tap(page, page.getByTestId("ros-view-projections"), isMobile);
  await expect(page).toHaveURL(
    new RegExp(`/ros\\?league=${TEST_LEAGUE}&team=3&view=projections$`),
  );
  await expect(page.getByTestId("ros-answer")).toContainText(
    /^#1 overall for the rest of the season: .+ \((QB|RB|WR|TE)\), \d+ points over \d+ games/,
  );
  await expect(page.getByTestId("ros-pos-K")).toBeVisible();
  await expect(page.getByTestId("ros-pos-DEF")).toBeVisible();
  await tap(page, page.getByTestId("ros-pos-WR"), isMobile);
  await expect(page).toHaveURL(
    new RegExp(
      `/ros\\?league=${TEST_LEAGUE}&team=3&view=projections&position=WR$`,
    ),
  ); // II-4
  await expect(page.getByTestId("ros-answer")).toContainText(
    "#1 WR for the rest of the season: Puka Nacua, 185 points over 12 games (likely 150–219) · playoffs: 30.",
  );
  await expect(page.getByTestId("ros-yours")).toContainText(
    "Yours: #3 Jaxon Smith-Njigba 178",
  );
  // IA-3 (Wave I-A): sortable headers (the sorted one marked), the range, the pieces from 900 px, the expand column
  expect(
    (
      await page.getByTestId("ros-table").locator("thead th").allTextContents()
    ).map((t) => t.trim()),
  ).toEqual(
    [
      "Rank▲",
      "Player",
      "Games",
      "Points",
      "Per game",
      "Likely",
      "Playoffs",
      "Tgt",
      "Rec",
      "Rec yd",
      "TD",
      "More",
    ], // II-4: per game
  );
  await expect(page.getByTestId("ros-table").locator("tbody tr")).toHaveCount(
    50,
  );
  await noSidewaysScroll(page);
  await shot(page, "ros_test", project, false);

  // 8. about the numbers (the record folded in, Wave G): an unknown league has none, said in plain words
  await openAbout(page, isMobile);
  await expect(page).toHaveURL(new RegExp(`/about\\?league=${TEST_LEAGUE}`));
  await expect(page.getByTestId("model-learned")).toBeVisible();
  await expect(page.getByTestId("record-empty")).toContainText(
    "No record for Test League. The record is kept for the leagues the nightly scores.",
  );
  await noSidewaysScroll(page);
  await shot(page, "record_test", project, false);

  // 9. remembered on this phone: a bare visit (the home-screen icon) opens the same league and team
  await page.goto("/");
  await expect(page.getByTestId("team-name")).toHaveText("Fixture Falcons");
  await expect(page).toHaveURL(new RegExp(`/\\?league=${TEST_LEAGUE}&team=3$`));
  expect(popups, "a new tab opened").toBe(0);
  expect(
    api.calls.some((c) => c.startsWith("/api/leagues?username=fixture_user")),
  ).toBe(true);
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
  await tap(
    page,
    page.locator(`[data-testid="league-row"][data-league="${DYNASTY}"]`),
    isMobile,
  );
  await expect(page.getByTestId("team-name")).toHaveText("Shake & Bake");
  await expect(page.getByTestId("record-line")).toHaveText(
    "0–2 · #10 in the league", // WK-A
  );
  // WK-A: the scoreboard (IX-4's line was "Week 4 vs 2 da Moon wit Love: you project 111.2, they project 110.7.")
  await expect(page.getByTestId("matchup-mine")).toHaveText("111.2");
  await expect(page.getByTestId("matchup-theirs")).toHaveText("110.7");
  await expect(page.getByTestId("matchup-opponent")).toHaveText("2 da Moon wit Love");
  await shot(page, "week_dyn12", project, false);
  const name = page.getByTestId("decision-card").first().locator("a").first();
  const who = (await name.textContent())!.trim();
  await tap(page, name, isMobile);
  await tap(page, page.getByTestId("pane-full"), isMobile); // II-2: a name opens the drawer; its Full player page is the page
  await expect(page.getByTestId("player-name")).toHaveText(who);
  for (const s of ["projection", "value", "availability", "usage", "signals"])
    await expect(page.getByTestId(`section-${s}`)).toBeVisible();
  await expect(page.getByTestId("missing")).toHaveCount(0);
  await shot(page, "player_dyn12", project);
  await page.goBack();
  await expect(page.getByTestId("team-name")).toHaveText("Shake & Bake");
  await openSeason(page, isMobile); // ISAF nav: Team · Season outlook
  await expect(page.getByTestId("ros-answer")).toBeVisible();
  await expect(page.getByTestId("ros-pos-K")).toHaveCount(0); // the dynasty starts no kicker / defense
  await expect(page.getByTestId("ros-pos-DEF")).toHaveCount(0);
  await tap(page, page.getByTestId("ros-view-projections"), isMobile); // II-4: the projections view (My roster outlook leads)
  await tap(page, page.getByTestId("ros-pos-WR"), isMobile);
  await expect(page.getByTestId("ros-yours")).toContainText(
    "Amon-Ra St. Brown",
  );
  await shot(page, "ros_dyn12", project, false);
  await openAbout(page, isMobile);
  await expect(page.getByTestId("record-answer")).toContainText(
    "Through week 3, we called 63 of 107 start/sit calls right; Sleeper's numbers called 58.",
  );
  await expect(page.getByTestId("record-answer")).toContainText(
    "Where we and Sleeper disagreed (19 calls), we were right 12 times and Sleeper 7.",
  );
  await expect(
    page.getByTestId("record-table").locator("tbody tr"),
  ).toHaveCount(3);
  expect(
    await page.getByTestId("record-table").locator("thead th").count(),
  ).toBeLessThanOrEqual(5);
  await noSidewaysScroll(page);
  await shot(page, "record_dyn12", project);
});

test("a shared link wins (no username needed); Scrubs: K and DEF in rest of season; an empty record says so", async ({
  page,
  isMobile,
}, info) => {
  const project = info.project.name;
  await page.goto(`/?league=${SCRUBS}&team=2`);
  await expect(page.getByTestId("team-name")).toHaveText("MacZaddy");
  // WK-A: the scoreboard (IX-4's line was "Week 4 vs Daejon Loves PR team: you project 117, they project 115.")
  await expect(page.getByTestId("matchup-mine")).toHaveText("117");
  await expect(page.getByTestId("matchup-theirs")).toHaveText("115");
  await openSeason(page, isMobile); // ISAF nav: Team · Season outlook
  await tap(page, page.getByTestId("ros-view-projections"), isMobile); // II-4: the projections view (My roster outlook leads)
  await expect(page.getByTestId("ros-pos-K")).toBeVisible();
  await tap(page, page.getByTestId("ros-pos-K"), isMobile);
  await expect(page.getByTestId("ros-answer")).toContainText(
    "#1 K for the rest of the season:",
  );
  await page.goto(`/record?league=${SCRUBS}&team=2`); // a Wave F link still opens it
  await expect(page.getByTestId("about")).toBeVisible();
  await expect(page.getByTestId("menu-about")).toHaveAttribute(
    "aria-current",
    "page",
  );
  await expect(page.getByTestId("record-empty")).toContainText(
    "No week on the record yet.",
  );
  await shot(page, "record_scrubs_empty", project, false);
  // the league select's last option opens the sign-in / picker; "‹ My week" comes back to the same team
  await openContext(page);
  await page.getByTestId("pick-league").selectOption("__leagues");
  await expect(page).toHaveURL(/\/leagues$/);
  await expect(page.getByTestId("username-form")).toBeVisible();
  await tap(page, page.getByTestId("to-week"), isMobile);
  await expect(page.getByTestId("team-name")).toHaveText("MacZaddy");
});

test("no team in a league (commissioner only): said in plain words, pick a team, then My Week", async ({
  page,
  isMobile,
}, info) => {
  await page.goto("/leagues");
  await page.getByTestId("username").fill("fixture_commish");
  await page.getByTestId("username-go").click();
  const row = page.getByTestId("league-row");
  await expect(row).toHaveCount(1);
  await expect(row).toContainText("You have no team in this league");
  await tap(page, row, isMobile);
  await expect(page.getByTestId("no-team")).toContainText(
    "You have no team in Test League",
  );
  await shot(page, "noteam", info.project.name, false);
  await openContext(page);
  await page.getByTestId("pick-team").selectOption("3");
  await expect(page.getByTestId("team-name")).toHaveText("Fixture Falcons");
  await expect(page).toHaveURL(new RegExp(`\\?league=${TEST_LEAGUE}&team=3$`));
});

test("Sleeper down, and Not you? forgets the username", async ({ page }) => {
  await page.goto("/leagues");
  await page.getByTestId("username").fill("sleeper_down");
  await page.getByTestId("username-go").click();
  await expect(page.getByTestId("username-error")).toHaveText(
    "Sleeper did not answer. Try again in a minute.",
  );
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
  const ctx = await browser.newContext({
    ...info.project.use,
    colorScheme: "dark",
  });
  await serveFixtures(ctx);
  const page = await ctx.newPage();
  await page.goto(`/?league=${TEST_LEAGUE}&team=3`);
  await expect(page.getByTestId("decision-card").first()).toBeVisible();
  // a linked league in neither list (no username here) is named from My Week's answer
  await expect(
    page.getByTestId("pick-league").locator("option:checked"),
  ).toHaveText("Test League");
  expect(
    await page.evaluate(() => getComputedStyle(document.body).backgroundColor),
  ).not.toBe("rgb(255, 255, 255)");
  await shot(page, "week_test_dark", info.project.name, false);
  await ctx.close();
});

test.describe("with the service worker", () => {
  test.use({ serviceWorkers: "allow" });
  test("installable: manifest, icons, service worker", async ({ page }) => {
    await page.goto(`/?league=${TEST_LEAGUE}&team=3`);
    await expect(page.getByTestId("decision-card").first()).toBeVisible();
    const manifest = await (
      await page.request.get("/manifest.webmanifest")
    ).json();
    expect(manifest.display).toBe("standalone");
    expect(manifest.icons.map((i: { sizes: string }) => i.sizes)).toEqual(
      expect.arrayContaining(["192x192", "512x512"]),
    );
    await expect
      .poll(
        () =>
          page.evaluate(
            async () => !!(await navigator.serviceWorker.getRegistration()),
          ),
        { timeout: 10_000 },
      )
      .toBe(true);
  });
});

// ---- G3 (Wave G): the design system's screens — research (Trends, Matchups, Players, Receivers, Compare), the player
// card's game log, About the numbers — on fixtures, at 390 × 844 and 1300 × 900, light and dark.
const G3_SHOTS = process.env.G3_SHOTS_DIR ?? SHOTS;
mkdirSync(G3_SHOTS, { recursive: true });
const dyn = (path: string, extra = "") =>
  `${path}?league=${DYNASTY}&team=12${extra}`;

test("Trends: the answer first (below / above expectation), the gap bars, filters in the URL, a name opens his card with its chart", async ({
  page,
  isMobile,
}, info) => {
  await page.goto(dyn("/trends"));
  // G1's rows (fixtures saved from the API). ISAF B: the answer is a table — expected, actual, the signed difference;
  // the data window and "descriptive" under the title (the sentence that repeated both rows is gone)
  await expect(page.getByTestId("answer")).toContainText("2026 regular season, weeks 1–3");
  await expect(page.getByTestId("answer")).toContainText("Descriptive: what has happened, not a forecast.");
  await expect(page.getByTestId("card-due")).toContainText("Jameis Winston");
  await expect(page.getByTestId("card-due")).toContainText("−11.6"); // 3.7 − 15.3 as printed beside it
  await expect(page.getByTestId("card-hot")).toContainText("Jaxon Smith-Njigba");
  await expect(page.getByTestId("card-hot")).toContainText("+19.4");
  await expect(page.getByTestId("tab-players")).toHaveAttribute(
    "aria-current",
    "page",
  );
  await expect(page.getByTestId("sub-trends")).toHaveAttribute(
    "aria-current",
    "page",
  );
  const rows = page.getByTestId("trends-list").getByTestId("player-row");
  await expect(rows).toHaveCount(30);
  await expect(rows.first().getByTestId("gap")).toContainText("+19.4"); // ISAF B: with ▲ beside it
  await noSidewaysScroll(page);
  if (isMobile) await expect(page.getByTestId("trends-detail")).toBeHidden();
  else {
    await expect(page.getByTestId("trends-detail")).toBeVisible(); // list + detail at 1300
    await expect(
      page
        .getByTestId("trends-detail")
        .getByTestId("game-log")
        .getByTestId("line-chart"),
    ).toBeVisible();
  }
  await tap(page, page.getByTestId("view-due"), isMobile);
  await expect(page).toHaveURL(/view=due/);
  await expect(rows.first()).toContainText("Jameis Winston");
  await openFilters(page); // IX-3 round 2
  await tap(page, page.getByTestId("who-mine"), isMobile);
  await expect(page).toHaveURL(/who=mine/);
  const n = await rows.count();
  expect(n).toBeGreaterThan(0);
  for (let i = 0; i < n; i++)
    await expect(rows.nth(i)).toHaveAttribute("data-yours", "1");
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
  await expect(log.getByTestId("game-log-answer")).toContainText(
    "points per game",
  );
  await expect(log.locator("svg circle").first()).toBeVisible();
  await tap(page, log.getByTestId("game-log-season-2025"), isMobile); // last season: more weeks
  await expect.poll(() => log.locator("svg circle").count()).toBeGreaterThan(3);
  await noSidewaysScroll(page);
});

test("Matchups: your starters' best and toughest, the heatmap with your cells ringed, the cornerbacks your receivers face", async ({
  page,
  isMobile,
}) => {
  await page.goto(dyn("/matchups"));
  await expect(page.getByTestId("matchups-answer")).toContainText(
    // IB-3: the tone first, the rank in words; ISAF B: un-inverted where untied and complete (PIT is 31st of 32 vs WR)
    "Best matchup in your lineup: Jacory Croskey-Merritt (RB) vs IND, who allows the 2nd most fantasy points to RB: favorable. Toughest: Denzel Boston (WR) vs PIT, who allows the 2nd fewest fantasy points to WR: difficult.",
  );
  await expect(
    page.getByTestId("starters").getByTestId("player-row"),
  ).toHaveCount(8);
  await expect(page.getByTestId("heatmap").getByTestId("heat-row")).toHaveCount(
    32,
  );
  await expect(page.getByTestId("heatmap").locator("thead th")).toHaveText([
    "",
    "QB",
    "RB",
    "WR",
    "TE",
  ]); // the dynasty starts no kicker
  expect(await page.getByTestId("heat-marked").count()).toBeGreaterThanOrEqual(
    6,
  );
  await expect(
    page.getByTestId("heatmap").getByTestId("heat-row").first(),
  ).toHaveAttribute("data-row", /IND|LAC|CAR|NO|CIN|DEN|PIT|SF/); // yours first
  const cbs = page.locator(
    '[data-testid="cb-section"] > [data-testid="cb-card"]',
  ); // your starting receivers (the bench is behind an expander)
  await expect(cbs).toHaveCount(3); // IA-1: the tight end is left out, not explained
  await expect(cbs.nth(1)).toContainText(
    "Likely across from him: DJ Turner II (right corner): the 18th-hardest of 74 starting corners to throw on",
  ); // IB-3
  await expect(cbs.nth(1).getByTestId("side-bar")).toContainText("Left 47%");
  await expect(page.getByTestId("cb-section")).not.toContainText(
    "tight ends mostly draw linebackers and safeties",
  );
  await noSidewaysScroll(page);
  void isMobile;
});

// ---- II-3 (Wave I-I): Players is the Stats Explorer now (its own spec: e2e/ii3); here the shared basics on the dynasty
test("Players · Stats: the sorted column's leader, search, position, sort, whose — the table scrolls in its box, not the page", async ({
  page,
  isMobile,
}) => {
  await page.goto(dyn("/players"));
  await expect(page.getByTestId("players-answer")).toContainText(
    /Highest fantasy points per game: .+ · \d+ players · Season \(weeks 1–3\)\./,
  );
  const table = page.getByTestId("players-table");
  await expect(table.getByTestId("players-table-row")).toHaveCount(50);
  await noSidewaysScroll(page);
  await tap(page, page.getByTestId("pos-WR"), isMobile);
  await expect(page).toHaveURL(/position=WR/);
  await expect(page.getByTestId("players-answer")).toContainText(
    "Highest target share:",
  );
  await page
    .getByTestId("sort-points")
    .evaluate((n) => n.scrollIntoView({ block: "center" })); // clear of the phone's tab bar
  await tap(page, page.getByTestId("sort-points"), isMobile);
  await expect(page).toHaveURL(/sort=points&dir=desc/);
  await openFilters(page); // IX-3 round 2
  await page.getByTestId("players-search").fill("st. brown");
  await expect(table.getByTestId("players-table-row")).toHaveCount(1);
  await expect(table.getByTestId("players-table-row")).toContainText(
    "Amon-Ra St. Brown",
  );
  await expect(table.getByTestId("players-table-row")).toHaveClass(/ll-mine/); // yours
  await openFilters(page); // IX-3 round 2
  await page.getByTestId("players-search").fill("");
  await openFilters(page); // IX-3 round 2
  await tap(page, page.getByTestId("who-mine"), isMobile);
  const mine = table.getByTestId("players-table-row");
  await expect(mine.first()).toBeVisible();
  for (const row of await mine.all()) await expect(row).toHaveClass(/ll-mine/);
});

test("Receivers: /receivers lands on the Stats WR / TE preset; the role cards keep their own view (biggest share first, TE switch)", async ({
  page,
  isMobile,
}) => {
  await page.goto(dyn("/receivers"));
  await expect(page).toHaveURL(/\/players\?.*position=WRTE/);
  await expect(page.getByTestId("players-table")).toBeVisible();
  await openFilters(page); // IX-3 round 2
  await expect(page.getByTestId("role-cards")).toBeVisible();
  await page.goto(dyn("/receivers", "&view=cards"));
  await expect(page.getByTestId("receivers-answer")).toContainText(
    "Biggest share of his team's targets: Jaxon Smith-Njigba (44%; the top-12 WRs average 29%).",
  );
  const detail = page.getByTestId("receivers-detail");
  await expect(detail).toBeVisible(); // stacked on a phone (the answer first), on the right at 1300
  await expect(detail.getByTestId("role-bars").getByTestId("bar")).toHaveCount(
    6,
  ); // routes are filled in after the season: not a 0
  await expect(detail.getByTestId("role-bars")).not.toContainText(
    "On the field for pass plays",
  );
  await expect(detail.getByTestId("role-bars")).toContainText(
    "Share of his team's targets",
  );
  await tap(
    page,
    page
      .getByTestId("receivers-list")
      .getByTestId("player-row")
      .nth(1)
      .locator(".ll-label, [data-testid=row-value]")
      .first(),
    isMobile,
  );
  await expect(page).toHaveURL(/pick=/);
  await tap(page, page.getByTestId("pos-TE"), isMobile);
  await expect(page.getByTestId("receivers-answer")).toContainText(
    "top-12 TEs average",
  );
  await noSidewaysScroll(page);
});
// ---- end II-3

test("Compare: opens on your closest call (same numbers as My Week), paired bars, pick another player", async ({
  page,
  isMobile,
}) => {
  await page.goto(dyn("/compare", "&mode=start")); // CMP-1: a bare /compare is the research view
  await expect(page).toHaveURL(/a=00-0038797&b=00-0036919/); // My Week's first card: Emanuel Wilson over Kenny Gainwell
  await expect(page.getByTestId("compare-answer")).toContainText(
    "Emanuel Wilson projects 8.7, Kenny Gainwell 8.2 in week 4",
  );
  await expect(
    page.getByTestId("compare-card-a").getByTestId("card-name"),
  ).toHaveText("Wilson"); // shown in capitals (CSS)
  await expect(
    page.getByTestId("compare-card-b").getByTestId("card-name"),
  ).toHaveText("Gainwell");
  expect(
    await page.getByTestId("compare-group").count(),
  ).toBeGreaterThanOrEqual(4);
  await expect(
    page
      .getByTestId("compare-group")
      .first()
      .getByTestId("pair")
      .first()
      .getByTestId("pair-a"),
  ).toHaveText("8.7");
  await expect(
    page.getByTestId("compare-next").locator("tbody tr"),
  ).toHaveCount(4);
  await noSidewaysScroll(page);
  await page.getByTestId("compare-search-b").fill("kittle");
  await tap(
    page,
    page
      .getByTestId("compare-hits-b")
      .getByRole("button", { name: /George Kittle/ }),
    isMobile,
  );
  await expect(page).toHaveURL(/b=00-0033288/);
  await expect(page.getByTestId("compare-answer")).toContainText(
    "George Kittle 10.4",
  );
});

test("the Test League (no database): Trends, Matchups and Compare answer on fixtures", async ({
  page,
  isMobile,
}) => {
  await page.goto(`/trends?league=${TEST_LEAGUE}&team=3`);
  await expect(page.getByTestId("trends-answer")).toBeVisible();
  await openTool(page, "matchups", isMobile); // ISAF nav: the Research chooser
  await expect(page).toHaveURL(
    new RegExp(`/matchups\\?league=${TEST_LEAGUE}&team=3$`),
  );
  await expect(page.getByTestId("heatmap").locator("thead th")).toHaveText([
    "",
    "QB",
    "RB",
    "WR",
    "TE",
    "K",
  ]);
  await expect(page.getByTestId("matchups-answer")).toContainText(
    "Best matchup in your lineup:",
  );
  await openTool(page, "compare", isMobile);
  await expect(page.getByTestId("compare-research")).toBeVisible(); // CMP-1: it opens on the research view, empty
  await page.getByTestId("compare-mode-start").click();
  await expect(page.getByTestId("compare-answer")).toContainText("projects");
  await noSidewaysScroll(page);
});

test("headshots: a picture when it loads, the silhouette when it does not", async ({
  page,
}) => {
  // one picture served (a tiny PNG); every other headshot is aborted by the fixture server → silhouette
  const png = Buffer.from(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==",
    "base64",
  );
  await page.route(/zvo9xatffmqn9lnukpgk/, (r) =>
    r.fulfill({ status: 200, contentType: "image/png", body: png }),
  );
  await page.goto(dyn("/matchups"));
  const nix = page.getByTestId("starters").getByTestId("player-row").first();
  await expect(nix).toContainText("Bo Nix");
  await expect
    .poll(() =>
      nix
        .locator("img")
        .evaluate((i: HTMLImageElement) => i.complete && i.naturalWidth),
    )
    .toBe(1);
  await expect(
    page
      .getByTestId("starters")
      .getByTestId("player-row")
      .nth(1)
      .getByTestId("silhouette"),
  ).toBeVisible();
});

test("the decisions tabs say what is coming; the bottom bar on a phone, the top bar on a desktop", async ({
  page,
  isMobile,
}) => {
  await page.goto(dyn("/"));
  await expect(page.getByTestId("decision-card").first()).toBeVisible();
  const bar = (await page.getByTestId("tabs").boundingBox())!;
  if (isMobile)
    expect(bar.y + bar.height).toBeGreaterThan(page.viewportSize()!.height - 2);
  else expect(bar.y).toBeLessThan(80);
  // ISAF nav: Week · Team · Moves · Research · League — Moves opens Waivers with the trade tools beside it
  await tap(page, page.getByTestId("tab-waivers"), isMobile);
  await expect(page).toHaveURL(/\/waivers\?/);
  await expect(page.getByTestId("waivers")).toBeVisible();
  for (const s of ["waivers", "trades", "trade-calc"])
    await expect(page.getByTestId(`sub-${s}`)).toBeVisible();
  await tap(page, page.getByTestId("tab-team"), isMobile);
  await expect(page).toHaveURL(/\/team\?/);
  for (const s of ["team", "ros"])
    await expect(page.getByTestId(`sub-${s}`)).toBeVisible();
  await tap(page, page.getByTestId("tab-league"), isMobile);
  await expect(page).toHaveURL(/\/league\?/);
  for (const s of ["league", "draft", "recap"])
    await expect(page.getByTestId(`sub-${s}`)).toBeVisible();
  await tap(page, page.getByTestId("tab-players"), isMobile); // Research: the chooser, the page stays
  await expect(page.getByTestId("tools")).toBeVisible();
  await expect(page).toHaveURL(/\/league\?/);
  await tap(page, page.getByTestId("tool-players"), isMobile);
  await expect(page).toHaveURL(/\/players\?/);
});

// ---- DY-1 (Iteration 39): the Draft screen on the Test League's three synthetic drafts (web/fixtures/draft-intel_<league>.json,
// recorded by api/tests/test_dy1.py): the answer first, the tiles, one mix bar and one profile per manager (you marked),
// the timing dots, your tendencies, the league's mix; the Research row has the Draft sub-tab; no sideways scroll
test("Draft: the answer first, a mix bar and a profile per manager, the timing dots, your tendencies (Test League)", async ({
  page,
  isMobile,
}, info) => {
  await page.goto(`/draft?league=${TEST_LEAGUE}&team=3`);
  await expect(page.getByTestId("draft-answer")).toContainText(
    "3 drafts (2024–2026), 450 picks",
  );
  await expect(page.getByTestId("draft-answer")).toContainText(
    "9 of 10 managers have a clear tendency",
  );
  await expect(
    page.getByTestId("tile-returning").getByTestId("stat-value"),
  ).toHaveText("9 / 10");
  await expect(page.getByTestId("mix-row")).toHaveCount(10);
  await expect(page.locator('[data-testid="mix-row"][data-you]')).toHaveCount(
    1,
  );
  await expect(page.locator('[data-testid="mix-row"][data-you]')).toContainText(
    "(you)",
  );
  await expect(page.getByTestId("profile-row")).toHaveCount(10);
  await expect(
    page.locator('[data-testid="profile-row"][data-you]'),
  ).toContainText("Manager 3 (you)");
  await expect(
    page.locator('[data-testid="profile-row"][data-you]'),
  ).toContainText("Early elite TE");
  await expect(page.getByTestId("dot-qb")).toHaveCount(29); // one per manager per draft: nine × 3 + Manager 10's two
  await expect(page.getByTestId("dot-te")).toHaveCount(29);
  await expect(page.getByTestId("draft-you")).toContainText(
    "TE in R3 every year",
  );
  await expect(page.getByTestId("draft-takeaways")).toContainText(
    "Predictable patterns",
  );
  await expect(page.getByTestId("draft-league-mix")).toContainText(
    "All managers",
  );
  await expect(page.getByTestId("draft-profiles")).toContainText(
    "No longer in the league: Old Manager (2024)",
  );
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

// ---- DY-3 (Iteration 39): the Dynasty screen on the recorded answers (web/fixtures/dynasty_<league>.json: the Test
// League in one QB with team 3, the house dynasty league in superflex with team 12)
test("Rookies: the class and its stage first, the consensus order, who has each rookie here, your rookies, the filters", async ({
  page,
  isMobile,
}, info) => {
  // ---- DY-5 (Iteration 39): the rookie board on the Test League (team 3), from web/fixtures/rookies_<league>.json
  await page.goto(`/rookies?league=${TEST_LEAGUE}&team=3`);
  await expect(page.getByTestId("rookies-head")).toContainText(
    "Rookie rankings: the 2026 class",
  );
  await expect(page.getByTestId("rookies-answer")).toContainText(
    "146 rookies in the experts' consensus order (after the NFL draft: this class as it stands today), from DynastyProcess on 11 Dec 2026.",
  );
  await expect(page.getByTestId("rookies-answer")).toContainText(
    "107 of the 113 on Sleeper are free agents in Test League (33 more are not on Sleeper yet); you have ",
  );
  await expect(
    page.getByTestId("tile-class").getByTestId("stat-value"),
  ).toHaveText("2026");
  await expect(
    page.getByTestId("tile-ranked").getByTestId("stat-value"),
  ).toHaveText("146");
  await expect(page.getByTestId("tile-ranked")).toContainText(
    "24 QB · 35 RB · 57 WR · 30 TE",
  );
  await expect(page.getByTestId("rk-row")).toHaveCount(60); // the first 60, then "Show all"
  await expect(page.getByTestId("rk-row").first()).toContainText(
    "Jeremiyah Love",
  );
  await expect(page.getByTestId("rk-row").first()).toContainText("RB1");
  await expect(page.getByTestId("rookies-you")).toBeVisible();
  await expect(page.getByTestId("sub-rookies")).toBeVisible();
  await noSidewaysScroll(page);
  await shot(page, "rookies", info.project.name);
  // the position filter and "free agents" are on the screen (one answer holds the whole class)
  await page.getByTestId("rookies-pos-TE").click();
  await expect(page).toHaveURL(/position=TE/);
  await expect(page.getByTestId("rk-row")).toHaveCount(30);
  await expect(page.getByTestId("rk-row").first()).toContainText("TE1");
  await page.getByTestId("rookies-who-free").click();
  await expect(page).toHaveURL(/who=free/);
  const rows = page.getByTestId("rk-row");
  const n = await rows.count();
  expect(n).toBeGreaterThan(0);
  for (let i = 0; i < Math.min(n, 5); i++)
    await expect(rows.nth(i)).not.toContainText(
      /^(?!.*(free agent|not on Sleeper yet)).*$/,
    );
  if (!isMobile)
    await expect(page.getByTestId("rookies-list")).toContainText("Spread");
});

// ---- DY-10 (Iteration 39): the Rookie Big Board. Without outside rankings (web/fixtures/prospects.json) the screen opens
// on the Prospect Explorer — production sorted and filtered, never called a rank — and the ISAF Scouting Board holds the
// editor's ranks; a prospect opens on his own page (the public canonical path), with his film.
test("Prospects: no outside rankings — the Explorer (sort, search, filters, pages), the Scouting Board", async ({
  page,
}, info) => {
  await page.goto(`/prospects?league=${TEST_LEAGUE}&team=3`);
  await expect(page.getByTestId("prospects-title")).toHaveText(
    "2027 Rookie Big Board",
  );
  const mode = page.getByTestId("prospects-mode");
  await expect(mode).not.toContainText("Big Board"); // no consensus for this class: no empty board offered
  await expect(mode).toContainText("Prospect Explorer");
  await expect(mode).toContainText("ISAF Scouting Board");
  const rows = page.getByTestId("pr-row");
  await expect(rows).toHaveCount(50);
  await expect(page.getByTestId("prospects-count")).toHaveText(
    "Showing 50 of 79 prospects",
  );
  await page.getByTestId("prospects-more").click();
  await expect(rows).toHaveCount(79);
  await expect(page.getByTestId("prospects-count")).toHaveText(
    "Showing 79 of 79 prospects",
  );
  // a position brings its own columns; a column sorts the whole class, most first
  await page.getByTestId("prospects-pos-QB").click();
  await expect(page).toHaveURL(/position=QB/);
  await expect(
    page.getByTestId("prospects-explorer").locator("thead"),
  ).toContainText("Cmp%");
  await expect(
    page.getByTestId("prospects-explorer").locator("thead"),
  ).toContainText("Y/A");
  await page.getByTestId("xsort-pass_yds").click();
  await expect(page).toHaveURL(/sort=pass_yds/);
  await expect(rows.first()).toContainText("Darian Mensah");
  await expect(rows.nth(1)).toContainText("Caden Veltkamp");
  await page.getByTestId("xsort-pass_yds").click(); // reversed
  await expect(page).toHaveURL(/dir=asc/);
  await expect(rows.first()).not.toContainText("Darian Mensah");
  // search, then reset everything
  await page.getByTestId("prospects-search").fill("veltkamp");
  await expect(page).toHaveURL(/q=veltkamp/);
  await expect(rows).toHaveCount(1);
  await expect(rows.first()).toContainText("Caden Veltkamp");
  await page.getByTestId("prospects-reset").click();
  await expect(page).not.toHaveURL(/q=|position=|sort=/);
  await expect(page.getByTestId("prospects-search")).toHaveValue("");
  // the secondary filters live behind Filters
  await expect(page.getByTestId("prospects-filters")).toHaveCount(0);
  await page.getByTestId("prospects-filters-toggle").click();
  await page.getByTestId("prospects-level-FCS").click();
  await expect(page).toHaveURL(/level=FCS/);
  await expect(page.getByTestId("prospects-filters-toggle")).toHaveText(
    "Filters (1)",
  );
  const n = await rows.count();
  expect(n).toBeGreaterThan(0);
  expect(n).toBeLessThan(50);
  await page.getByTestId("prospects-film-only").check();
  await expect(rows).toHaveCount(0);
  await expect(page.getByTestId("prospects-empty")).toBeVisible();
  await page.getByTestId("prospects-reset").click();
  // the editor's own board: separate, in its own order
  await mode.getByText("ISAF Scouting Board").click();
  await expect(page).toHaveURL(/mode=scouting/);
  await expect(rows).toHaveCount(5);
  await expect(rows.first()).toContainText("Jackson Gutierrez");
  await expect(page.getByTestId("prospects-scouting")).toContainText(
    "Separate from the ISAF Consensus",
  );
  await shot(page, "prospects-explorer", info.project.name);
});

test("Prospects: a prospect's own page — overview, production, film from the library, Back to the board", async ({
  context,
  page,
}, info) => {
  // the tape is never fetched in a test: the embed's frame is aborted (youtube-nocookie.com is the CSP's frame-src)
  await context.route(/youtube-nocookie\.com/, (route) => route.abort());
  await page.goto(`/prospects?league=${TEST_LEAGUE}&team=3&mode=scouting`);
  const rows = page.getByTestId("pr-row");
  await expect(rows.first()).toContainText("Jackson Gutierrez");
  await rows.first().getByTestId("pr-link").click();
  await expect(page).toHaveURL(/\/prospects\/2027\/5220473-jackson-gutierrez/);
  const profile = page.getByTestId("pr-profile");
  await expect(page.getByTestId("pr-profile-name")).toHaveText(
    "Jackson Gutierrez",
  );
  await expect(page.getByTestId("pr-profile-scouting")).toContainText(
    "The one we want",
  );
  await expect(
    page.getByTestId("pr-sheet-tape").locator("iframe"),
  ).toHaveAttribute(
    "src",
    /^https:\/\/www\.youtube-nocookie\.com\/embed\/abcdefghijk(\?|$)/, // the src carries enablejsapi / origin
  );
  // ---- DY-8: the hand-picked tape leads, then the approved film under Highlights and Game film
  await expect(
    page.getByTestId("pr-film-highlights").getByTestId("pr-film-item"),
  ).toHaveCount(1);
  await expect(
    page.getByTestId("pr-film-game").getByTestId("pr-film-item"),
  ).toHaveCount(2);
  await expect(page.getByTestId("pr-film-watch")).toHaveAttribute(
    "href",
    "https://www.youtube.com/watch?v=abcdefghijk",
  );
  await page
    .getByTestId("pr-film-game")
    .getByTestId("pr-film-item")
    .first()
    .click();
  await expect(
    page.getByTestId("pr-sheet-tape").locator("iframe"),
  ).toHaveAttribute(
    "src",
    /^https:\/\/www\.youtube-nocookie\.com\/embed\/gamefilm001(\?|$)/,
  );
  await expect(page.getByTestId("pr-film-game")).toContainText(
    "Every dropback, as the uploader describes it",
  );
  await page
    .getByTestId("pr-film-markers")
    .getByRole("button", { name: /3:51/ })
    .click();
  await expect(
    page.getByTestId("pr-sheet-tape").locator("iframe"),
  ).toHaveAttribute(
    "src",
    /^https:\/\/www\.youtube-nocookie\.com\/embed\/gamefilm001\?start=231(&|$)/,
  );
  await expect(page.getByTestId("pr-film-watch")).toHaveAttribute(
    "href",
    "https://www.youtube.com/watch?v=gamefilm001&t=231s",
  );
  await page
    .getByTestId("pr-film-game")
    .getByTestId("pr-film-item")
    .nth(1)
    .click(); // embedding off: a link, no iframe
  await expect(page.getByTestId("pr-sheet-tape")).toHaveCount(0);
  await expect(page.getByTestId("pr-film-linkonly")).toBeVisible();
  // ISAF build review §2: one watch action — the player-sized tile — and no second link in the credit
  await expect(page.getByTestId("pr-film-linkonly-tile")).toHaveAttribute(
    "href",
    "https://www.youtube.com/watch?v=linkonly001",
  );
  await expect(page.getByTestId("pr-film-watch")).toHaveCount(0);
  // production by kind, with the efficiency the line implies
  await expect(page.getByTestId("pr-sheet-stats")).toContainText("Rushing");
  await expect(page.getByTestId("pr-sheet-stats")).toContainText("1,776");
  await expect(page.getByTestId("pr-sheet-stats")).toContainText(
    "Yards / carry",
  );
  await expect(
    profile.getByRole("link", { name: "ESPN player page" }),
  ).toHaveAttribute(
    "href",
    "https://www.espn.com/college-football/player/_/id/5220473",
  );
  await shot(page, "prospect-profile", info.project.name);
  // Back returns to the board as it was
  await page.getByTestId("pr-profile-back").click();
  await expect(page).toHaveURL(/\/prospects\?.*mode=scouting/);
  await expect(rows).toHaveCount(5);
  // a prospect without film says so; nothing is embedded
  await rows.nth(2).getByTestId("pr-link").click();
  await expect(page.getByTestId("pr-film-none")).toBeVisible();
  await expect(page.getByTestId("pr-sheet-tape")).toHaveCount(0);
  // a link straight to a prospect opens him (the canonical path, and the older ?player= link)
  await page.goto(
    `/prospects/2027/5220473-jackson-gutierrez?league=${TEST_LEAGUE}&team=3`,
  );
  await expect(page.getByTestId("pr-profile-name")).toHaveText(
    "Jackson Gutierrez",
  );
  await page.goto(`/prospects?league=${TEST_LEAGUE}&team=3&player=5220473`);
  await expect(page.getByTestId("pr-profile-name")).toHaveText(
    "Jackson Gutierrez",
  );
  await page.goto(`/prospects?league=${TEST_LEAGUE}&team=3&player=999`);
  await expect(page.getByTestId("pr-missing")).toBeVisible();
});

// ---- the Big Board with the outside rankings (web/fixtures/prospects_ranked.json; api/tests/test_dy9.py: the real
// 2026-12-17 snapshot; Draft Sharks and Ultimate Big Board cleared, the rest not)
test("Prospects: the Big Board — format, source over the whole class, position keeps the overall rank, compare, methodology", async ({
  page,
}, info) => {
  const ranked = readFileSync(
    join(import.meta.dirname, "..", "fixtures", "prospects_ranked.json"),
    "utf8",
  );
  await page.route(/\/api\/prospects(\?|$)/, (route) =>
    route.fulfill({ contentType: "application/json", body: ranked }),
  );
  await page.goto(`/prospects?league=${TEST_LEAGUE}&team=3&format=superflex`);
  const rows = page.getByTestId("pr-row");
  await expect(rows).toHaveCount(50); // the consensus top 50 by default
  await expect(page.getByTestId("prospects-count")).toContainText(
    "the top 50 by ISAF Consensus, Superflex",
  );
  await expect(rows.first()).toContainText("Jeremiah Smith");
  await expect(rows.nth(2)).toContainText("Drew Mestemaker");
  await expect(rows.nth(2).getByTestId("pr-rank")).toHaveText("3");
  await expect(rows.nth(2).getByTestId("pr-other")).toHaveText("14"); // his 1QB consensus beside it
  await expect(page.getByTestId("tile-ranked")).toContainText("118");
  // only cleared providers are offered; a 1QB board never offers FreeGM
  await expect(
    page.getByTestId("prospects-source").locator("option"),
  ).toHaveText([
    "ISAF Consensus",
    "Draft Sharks",
    "Ultimate Big Board (NFL Draft)",
  ]);
  // 1QB: another order, never a Superflex rank in its place
  await page.getByTestId("prospects-format-1qb").click();
  await expect(page).toHaveURL(/format=1qb/);
  await expect(rows.nth(2)).toContainText("Jadan Baugh");
  await expect(page.getByTestId("tile-ranked")).toContainText("99");
  await expect(
    page.locator('[data-testid="pr-row"]', { hasText: "John Mateer" }),
  ).toHaveCount(0); // unranked in 1QB
  await page.getByTestId("prospects-filters-toggle").click();
  await page.getByTestId("prospects-show-ranked").click();
  await expect(rows).toHaveCount(99);
  await expect(
    page.locator('[data-testid="pr-row"]', { hasText: "John Mateer" }),
  ).toHaveCount(0); // still: unranked is not last, it is absent
  await page.getByTestId("prospects-show-50").click();
  // one provider re-ranks the whole class: its own top 50, not the consensus top 50 re-sorted
  await page.getByTestId("prospects-source").selectOption("draftsharks");
  await expect(page).toHaveURL(/source=draftsharks/);
  await expect(rows).toHaveCount(50);
  await expect(
    page
      .locator('[data-testid="pr-row"]', { hasText: "Omarion Miller" })
      .getByTestId("pr-rank"),
  ).toHaveText("35"); // consensus 55
  await expect(
    page.locator('[data-testid="pr-row"]', { hasText: "Carlos Hernandez" }),
  ).toHaveCount(0); // DS 1QB 75: past 50
  // a position keeps the published overall rank
  await page.getByTestId("prospects-pos-RB").click();
  await expect(rows.first()).toContainText("Jadan Baugh");
  await expect(rows.first().getByTestId("pr-rank")).toHaveText("3");
  await page.getByTestId("prospects-pos-ALL").click();
  // compare: the other cleared columns, each sortable; the NFL board stands apart; one selection state
  await page.getByTestId("prospects-compare-toggle").check();
  await expect(page).toHaveURL(/compare=1/);
  const head = page.getByTestId("prospects-board").locator("thead th");
  await expect(head).toHaveText([
    "Rank ↑",
    "Prospect",
    "Pos",
    "Superflex",
    "ISAF",
    "NFL Draft",
    "Sources",
    "Last college season",
    "Film",
  ]);
  await page.getByTestId("sort-ultimatebigboard").click();
  await expect(page).toHaveURL(/source=ultimatebigboard/);
  await expect(page.getByTestId("prospects-source")).toHaveValue(
    "ultimatebigboard",
  );
  await expect(page.getByTestId("prospects-count")).toContainText(
    "not a fantasy ranking",
  );
  await expect(rows.first()).toContainText("Jeremiah Smith");
  await expect(rows.first().getByTestId("pr-rank")).toHaveText("1");
  await page.getByTestId("sort-ultimatebigboard").click(); // reversed: 50 down to 1, the unranked never shown as last
  await expect(page).toHaveURL(/dir=desc/);
  await expect(rows.last().getByTestId("pr-rank")).toHaveText("1");
  await page.getByTestId("prospects-reset").click();
  await expect(page).not.toHaveURL(/source=|dir=/);
  await expect(page.getByTestId("prospects-source")).toHaveValue("consensus");
  // the methodology: below the board, closed until asked
  await page.getByTestId("prospects-method").locator("summary").click();
  await expect(page.getByTestId("prospects-sources")).toContainText(
    "ISAF Consensus aggregates publicly available dynasty rookie rankings",
  );
  await expect(page.getByTestId("prospects-source-list")).toContainText(
    "FreeGM — publishes Superflex only; not in the 1QB consensus",
  );
  await expect(page.getByTestId("prospects-source-list")).toContainText(
    "The Big Board — in the 1QB consensus; contributes to the consensus only",
  );
  await expect(page.getByTestId("prospects-source-list")).toContainText(
    "Draft Sharks — in the 1QB consensus; ranks shown for comparison",
  );
  await expect(page.getByTestId("prospects-snapshot")).toContainText(
    "Collected 17 Dec 2026",
  );
  await shot(page, "prospects-board", info.project.name);
  // a ranked player with no college line opens too, and says why there are no numbers
  await page.getByTestId("prospects-format-superflex").click();
  await page.getByTestId("prospects-show-ranked").click(); // the filters are still open
  await page.getByTestId("prospects-search").fill("sorsby");
  await expect(rows).toHaveCount(1);
  await rows.first().getByTestId("pr-link").click();
  await expect(page).toHaveURL(/player=rk%3A/);
  await expect(page.getByTestId("pr-sheet-offboard")).toBeVisible();
  await expect(page.getByTestId("pr-profile-ranks")).toContainText(
    "ISAF Consensus · Superflex",
  );
});

test("Recap: the standings first, every section says its basis, the rookie drafts said when none, your rows marked", async ({
  page,
}, info) => {
  // ---- DY-2 (Iteration 39): the season recap on the Test League (two scored weeks with player points, no starters,
  // a redraft chain: no rookie draft to grade), from web/fixtures/recap_<league>.json
  await page.goto(`/recap?league=${TEST_LEAGUE}&team=3`);
  await expect(page.getByTestId("recap-head")).toContainText(
    "Test League: the 2026 season recap",
  );
  await expect(page.getByTestId("recap-answer")).toContainText(
    "2 weeks scored, the regular season is still going",
  );
  await expect(page.getByTestId("recap-answer")).toContainText(
    "You are Team 3.",
  );
  await expect(
    page.getByTestId("tile-weeks").getByTestId("stat-value"),
  ).toHaveText("2");
  await expect(
    page.getByTestId("tile-teams").getByTestId("stat-value"),
  ).toHaveText("10");
  await expect(
    page.getByTestId("tile-trades").getByTestId("stat-value"),
  ).toHaveText("1");
  await expect(page.getByTestId("standing-row")).toHaveCount(10);
  await expect(
    page.locator('[data-testid="standing-row"][data-you]'),
  ).toHaveCount(1);
  await expect(
    page.locator('[data-testid="standing-row"][data-you]'),
  ).toContainText("Team 3");
  await expect(page.getByTestId("recap-chaos")).toContainText("Closest game");
  await expect(page.getByTestId("recap-positions")).toContainText(
    "Sleeper did not record who started, so every rostered player counts",
  );
  await expect(page.getByTestId("pos-row")).toHaveCount(10);
  await expect(page.getByTestId("recap-mvp")).toContainText("Josh Allen");
  await expect(page.getByTestId("mvp-row")).toHaveCount(10);
  await expect(page.getByTestId("recap-waivers")).toContainText(
    "18 adds this season",
  );
  await expect(page.getByTestId("recap-trades")).toContainText(
    "1 trade this season",
  );
  await expect(page.getByTestId("trade-row")).toContainText("De'Von Achane");
  await expect(page.getByTestId("trade-row")).toContainText(
    "points since: not known",
  ); // the trade is in the current, unscored week
  await expect(page.getByTestId("rookies-unavailable")).toHaveText(
    "This league's chain has no rookie draft to grade.",
  );
  await expect(page.getByTestId("bench-unavailable")).toContainText(
    "Sleeper did not record who started",
  );
  await expect(page.getByTestId("history-row")).toHaveCount(10); // ten franchises (rosters); the manager who left is named on his old roster's line
  await expect(
    page.locator('[data-testid="history-row"][data-you]'),
  ).toContainText("Team 3");
  await expect(page.getByTestId("recap-history")).toContainText(
    "3 seasons in this league's history",
  );
  await expect(page.getByTestId("superlative").first()).toContainText(
    "The Juggernaut",
  );
  await expect(page.getByTestId("sub-recap")).toBeVisible();
  await noSidewaysScroll(page);
  await shot(page, "recap", info.project.name);
  // the house dynasty league: no player points at all — the sections built on them say so
  await page.goto(dyn("/recap"));
  await expect(page.getByTestId("recap-answer")).toContainText(
    "2 weeks scored",
  );
  await expect(page.getByTestId("standing-row")).toHaveCount(12);
  await expect(page.getByTestId("positions-unavailable")).toContainText(
    "did not record player points",
  );
  await expect(page.getByTestId("mvp-unavailable")).toContainText(
    "did not record player points",
  );
  await expect(page.getByTestId("recap-waivers")).toContainText(
    "What the pickups scored is not known",
  );
  await expect(page.getByTestId("trade-row")).toHaveCount(4);
});

test("Dynasty: the answer first, the list in the league's flavour, your rows marked, the roster totals, the picks", async ({
  page,
  isMobile,
}, info) => {
  await page.goto(`/dynasty?league=${TEST_LEAGUE}&team=3`);
  // ISAF C4: two compact market lines and one metadata line (no tiles, no repeated paragraph)
  await expect(page.getByTestId("dynasty-meta")).toHaveText(
    "Dynasty market values · One quarterback · DynastyProcess · 11 Dec 2026 · 155 players, 25 picks valued",
  );
  await expect(page.getByTestId("dynasty-roster-value")).toContainText(
    "6th of 10",
  );
  await expect(page.getByTestId("dyn-row")).toHaveCount(60); // the first 60, then "Show all"
  await expect(page.getByTestId("dyn-row").first()).toContainText(
    "Jaxon Smith-Njigba",
  );
  await expect(page.getByTestId("dyn-row").first()).toContainText("10,256");
  await expect(
    page.locator('[data-testid="dyn-row"][data-you]').first(),
  ).toContainText("you");
  await expect(page.getByTestId("dynasty-flavour-1qb")).toHaveAttribute(
    "aria-pressed",
    "true",
  );
  // the redesign: roster totals and pick prices are views of their own (?view=)
  await page.getByTestId("dynasty-views-rosters").click();
  await expect(page.getByTestId("dyn-roster")).toHaveCount(10);
  await expect(
    page.locator('[data-testid="dyn-roster"][data-you]'),
  ).toContainText("(you)");
  await page.getByTestId("dynasty-views-picks").click();
  await expect(page.getByTestId("dyn-pick")).toHaveCount(12);
  await expect(page.getByTestId("dyn-pick").first()).toContainText(
    "2027 Early 1st",
  );
  await page.getByTestId("dynasty-views-players").click();
  await expect(page.getByTestId("dyn-row")).toHaveCount(60);
  await expect(page.getByTestId("sub-dynasty")).toBeVisible();
  await noSidewaysScroll(page);
  await shot(page, "dynasty", info.project.name);
  // the position filter is on the screen (one answer holds every position); "Show all" lists the rest
  await page.getByTestId("dynasty-pos-QB").click();
  await expect(page).toHaveURL(/position=QB/);
  const qb = page.getByTestId("dyn-row");
  await expect(qb.first()).toContainText("QB");
  const n = await qb.count();
  expect(n).toBeGreaterThan(5);
  expect(n).toBeLessThan(60);
  await page.getByTestId("dynasty-pos-ALL").click();
  await page.getByTestId("dynasty-more").click();
  await expect(page.getByTestId("dyn-row")).toHaveCount(155);
  // the house dynasty league opens in superflex, with its twelve rosters
  await page.goto(`/dynasty?league=${DYNASTY}&team=12`);
  await expect(page.getByTestId("dynasty-meta")).toContainText("Superflex");
  await expect(page.getByTestId("dynasty-roster-value")).toContainText(
    "10th of 12",
  );
  await expect(page.getByTestId("dynasty-flavour-sf")).toHaveAttribute(
    "aria-pressed",
    "true",
  );
  await expect(page.getByTestId("dyn-row").first()).toContainText("Josh Allen");
  await page.getByTestId("dynasty-views-rosters").click(); // the redesign: the rosters are a view
  await expect(page.getByTestId("dyn-roster")).toHaveCount(12);
  if (isMobile) await noSidewaysScroll(page);
  // a league with no recorded answer: the head and an error card, never a blank page
  await page.goto(`/dynasty?league=${SCRUBS}&team=2`);
  await expect(page.getByTestId("dynasty-head")).toBeVisible();
  await expect(page.getByTestId("error-card")).toBeVisible();
});
// ---- end DY-3

// every screen, light and dark, at this project's size: no sideways scroll, the screen's answer on screen; screenshots
const SCREENS: { name: string; url: string; ready: string }[] = [
  { name: "week", url: dyn("/"), ready: "decision-card" },
  {
    name: "ros",
    url: dyn("/ros", "&position=WR&view=points"),
    ready: "ros-answer",
  }, // IB-3: the scoring view (lineup: ib3)
  {
    name: "player",
    url: `/player/00-0036963?league=${DYNASTY}&team=12`,
    ready: "game-log-answer",
  },
  { name: "trends", url: dyn("/trends"), ready: "trends-answer" },
  { name: "matchups", url: dyn("/matchups"), ready: "cb-card" },
  { name: "players", url: dyn("/players"), ready: "players-table" },
  {
    name: "receivers",
    url: dyn("/receivers", "&view=cards"),
    ready: "receivers-detail",
  }, // ---- II-3: the role cards
  { name: "compare", url: dyn("/compare", "&mode=start"), ready: "compare-group" },
  { name: "about", url: dyn("/about"), ready: "record-answer" },
  { name: "leagues", url: "/leagues", ready: "username-form" },
];
for (const scheme of ["light", "dark"] as const) {
  test(`every screen in ${scheme}: no sideways scroll, the answer on screen (screenshots)`, async ({
    browser,
  }, info) => {
    test.setTimeout(120_000);
    const ctx = await browser.newContext({
      ...info.project.use,
      colorScheme: scheme,
    });
    await serveFixtures(ctx);
    const page = await ctx.newPage();
    for (const s of SCREENS) {
      await page.goto(s.url);
      await expect(page.getByTestId(s.ready).first()).toBeVisible();
      await page.evaluate(() => document.fonts.ready);
      await noSidewaysScroll(page);
      const bg = await page.evaluate(
        () => getComputedStyle(document.body).backgroundColor,
      );
      if (scheme === "dark")
        expect(bg, `${s.name}: dark background`).toBe("rgb(11, 16, 23)");
      else expect(bg, `${s.name}: light background`).toBe("rgb(242, 244, 247)");
      await page.screenshot({
        path: join(G3_SHOTS, `g3_${s.name}_${info.project.name}_${scheme}.png`),
        fullPage: true,
      });
    }
    await ctx.close();
  });
}
