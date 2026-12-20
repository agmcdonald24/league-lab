// WK-A (ISAF "My Week refresh", brief § A): My Week's identity, scoreboard, one decision area, lineup (full and
// focused) and the per-state order, on fixtures. The answers are web/fixtures/week/*.json — two GET /api/my-week
// answers recorded from production on 2026-12-19 and their variants (make_week_fixtures.py): locked games, linked swaps
// with two locks, no moves (submitted known / unknown), a tie and a toss-up, a missing submitted lineup, a postponed
// game, absent odds, final, bye, regular season, offseason and long names. The rest (leagues, dynasty values, picks,
// prospects, waivers) is the fixture API's.
//   npm run build && FIXTURES_PORT=8601 npx playwright test --config playwright.fixtures.config.ts e2e/week/week.spec.ts
import { expect, test, type Page, type Route } from "@playwright/test";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { serveDecisions } from "../decisions-fixtures";
import { DYNASTY, SCRUBS, serveFixtures } from "../fixtures";

const FIX = join(import.meta.dirname, "..", "..", "fixtures", "week");
const SHOTS = process.env.SHOTS_DIR ?? join(import.meta.dirname, "..", ".out");
// eslint-disable-next-line @typescript-eslint/no-explicit-any
const variant = (name: string): any => JSON.parse(readFileSync(join(FIX, `${name}.json`), "utf8"));

async function open(page: Page, name: string) {
  const body = variant(name);
  const league = body.league_id === SCRUBS ? SCRUBS : DYNASTY;
  const team = body.roster_id;
  await page.route(/\/api\/my-week\?/, (route: Route) =>
    route.fulfill({ status: 200, contentType: "application/json", headers: { "Cache-Control": "no-store" }, body: JSON.stringify(body) }),
  );
  await page.goto(`/?league=${league}&team=${team}`);
  await expect(page.getByTestId("team-name")).toBeVisible();
  return body;
}
const shot = (page: Page, name: string, project: string, fullPage = false) => page.screenshot({ path: join(SHOTS, `week-${name}-${project}.png`), fullPage });
const top = async (page: Page, id: string) => {
  const b = await page.getByTestId(id).first().boundingBox();
  return b!.y + (await page.evaluate(() => window.scrollY));
};
async function noSidewaysScroll(page: Page) {
  const { sw, iw } = await page.evaluate(() => ({ sw: document.documentElement.scrollWidth, iw: window.innerWidth }));
  expect(sw, "page wider than the screen").toBeLessThanOrEqual(iw);
}

test.beforeEach(async ({ context }) => {
  await serveFixtures(context);
  await serveDecisions(context);
});

test("dynasty playoff: identity, one scoreboard row, linked swaps with the injury toss-up, the lock, then lineup and long term", async ({ page, isMobile }, info) => {
  await open(page, "dyn_playoff");
  // identity: week and bracket, team, record · standing · compact format
  await expect(page.getByTestId("week-eyebrow")).toHaveText("Week 15 · Playoff quarterfinal");
  await expect(page.getByTestId("record-line")).toHaveText("7–7 · 5th of 12");
  await expect(page.getByTestId("identity-line")).not.toContainText("superflex"); // the format once: in the league switcher
  // scoreboard: both totals, the opponent's name, the chance in the centre, the weekly lineup rank labelled apart
  await expect(page.getByTestId("matchup")).toHaveCount(1);
  await expect(page.getByTestId("score-label")).toContainText("Projected finish");
  await expect(page.getByTestId("score-live")).toBeVisible();
  await expect(page.getByTestId("matchup-mine")).toHaveText("124");
  await expect(page.getByTestId("matchup-theirs")).toHaveText("133");
  await expect(page.getByTestId("matchup-opponent")).toHaveText("Fourth and Forever");
  await expect(page.getByTestId("matchup-chance")).toContainText("43%");
  await expect(page.getByTestId("matchup-chance")).toContainText("WIN");
  await expect(page.getByTestId("matchup-chance")).toHaveAttribute("aria-label", /43% chance to win/);
  // ISAF Week & Team: the label says what the totals are while games are on; never "Score now"
  await expect(page.getByTestId("score-label")).toContainText("Games in progress");
  await expect(page.getByText("Score now")).toHaveCount(0);
  // the weekly lineup rank is a short detail under the explanation (the API's sentence as-is, never parsed)
  await expect(page.getByTestId("league-line")).toBeHidden();
  // screen readers hear each cell's column (the visual header is aria-hidden)
  await expect(page.locator('[data-testid="decision-row"][data-slot="WR2"]').getByTestId("decision-submitted")).toContainText("In Sleeper now:");
  await expect(page.locator('[data-testid="decision-row"][data-slot="WR2"]').getByTestId("decision-suggested")).toContainText("Suggested:");
  await expect(page.getByText(/124 to 133 expected/)).toHaveCount(0); // no sentence repeating both totals
  await expect(page.getByTestId("matchup-basis")).toBeHidden();
  await page.getByTestId("matchup-how").locator("summary").click();
  await expect(page.getByTestId("matchup-basis")).toContainText("Points scored so far plus projections");
  await expect(page.getByTestId("matchup-assumptions")).toContainText("independent except teammates");
  await expect(page.getByTestId("matchup-stamp").first()).toContainText("Projections built");
  // the forecast names its lineup and keeps the three lineups' numbers apart
  await expect(page.getByTestId("matchup-lineup-basis")).toContainText("Forecast lineup: Highest projection.");
  await expect(page.getByTestId("matchup-lineup-basis")).toContainText("not added to this forecast");
  await expect(page.getByTestId("matchup-totals")).toContainText("Submitted in Sleeper");
  await expect(page.getByTestId("matchup-totals")).toContainText("Recommended 123.2");
  await expect(page.getByTestId("matchup-totals")).toContainText("Highest projection 123.5");
  await expect(page.getByTestId("league-line")).toContainText("Your best lineup ranks 8th of 12 in the league in week 15.");
  // one decision area: two swaps (slots that change, not alert objects), linked, the earliest lock, the gain
  const dec = page.getByTestId("week-decision");
  await expect(dec).toHaveAttribute("data-swaps", "2");
  await expect(page.getByTestId("review-title")).toHaveText("Two lineup changes");
  await expect(page.getByTestId("decision-lock")).toHaveText("Locks Sun 1:00 PM ET");
  await expect(page.getByTestId("decision-gain")).toHaveText("+2.4 proj. pts total vs submitted");
  await expect(page.getByTestId("decision-group")).toHaveCount(1);
  await expect(page.getByTestId("decision-group")).toHaveAttribute("data-linked", "true");
  await expect(page.getByTestId("decision-linked")).toHaveText("Linked · make these 2 together");
  const rows = page.getByTestId("decision-row");
  await expect(rows).toHaveCount(2);
  const wallace = page.locator('[data-testid="decision-row"][data-slot="RB2"]');
  await expect(wallace).toHaveAttribute("data-kind", "swap");
  await expect(wallace.getByTestId("decision-submitted")).toContainText("Likely");
  await expect(wallace.getByTestId("decision-suggested")).toContainText("Wallace III");
  await expect(wallace.getByTestId("decision-alt")).toHaveText("≈ Toss-up with Ollie Gordon II (Questionable): the healthy player starts");
  await expect(page.locator('[data-testid="decision-row"][data-slot="WR2"]').getByTestId("decision-submitted")).toContainText("Bryant");
  // never implies ISAF submitted: the provider column is "In Sleeper", the link opens Sleeper
  await expect(dec).toContainText("In Sleeper");
  await expect(page.getByTestId("edit-link")).toHaveAttribute("href", /sleeper\.com/);
  await expect(page.getByTestId("nothing-submitted")).toContainText("never changes your lineup");
  // no Next move card any more, and no second copy of the action sentence
  await expect(page.getByTestId("next-move")).toHaveCount(0);
  await expect(page.getByTestId("action-card")).toHaveCount(0);
  // details: the reasons, the injury source, the freshness, the record — behind one disclosure
  await expect(page.getByTestId("decision-reason").first()).toBeHidden();
  await page.getByTestId("decision-why").locator("summary").click();
  await expect(page.getByTestId("decision-reason").first()).toContainText("about 2 more projected points");
  await expect(page.getByTestId("decision-news-line").first()).toContainText("questionable");
  await expect(page.getByTestId("injuries-checked")).toContainText("Injuries checked");
  // the same headline is not repeated in News
  const gordon = "Gordon (ankle) is listed as questionable";
  await expect(page.getByTestId("what-changed").getByText(gordon)).toHaveCount(0);
  // lineup: full and focused views; the focused view shows the changed rows and the close calls
  await expect(page.getByTestId("lineup-head")).toHaveText("Suggested starters");
  await expect(page.getByTestId("lineup-vs-provider")).toHaveText("≠ 2 changes from your Sleeper lineup.");
  await expect(page.getByTestId("lineup").locator("tbody tr")).toHaveCount(8);
  await page.getByTestId("decision-review").click();
  await expect(page.getByTestId("lineup-view-focus")).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByTestId("lineup").locator("tbody tr")).toHaveCount(3);
  await expect(page.getByTestId("week-lineup")).toBeInViewport();
  await page.getByTestId("lineup-view-full").click();
  await expect(page.getByTestId("lineup").locator("tbody tr")).toHaveCount(8);
  // the order: scoreboard, decision, lineup, then the dynasty long term (with pick inventory)
  expect(await top(page, "scoreboard")).toBeLessThan(await top(page, "week-decision"));
  if (isMobile) {
    expect(await top(page, "week-decision")).toBeLessThan(await top(page, "week-lineup"));
    expect(await top(page, "week-lineup")).toBeLessThan(await top(page, "long-term"));
  } else {
    // desktop: decision and shortcuts left, the full lineup right, side by side
    expect(Math.abs((await top(page, "week-decision")) - (await top(page, "week-lineup")))).toBeLessThan(5);
  }
  await expect(page.getByTestId("long-term-picks")).toContainText("2027");
  await expect(page.getByTestId("trade-deadline")).toHaveText("Trade deadline passed (week 14)");
  await noSidewaysScroll(page);
  await page.evaluate(() => window.scrollTo(0, 0));
  await shot(page, "dyn_playoff", info.project.name);
  await shot(page, "dyn_playoff_full", info.project.name, true);
});

test("redraft consolation: a swap and a toss-up told apart, the compact season recap right after the decision, a jump to the calls", async ({ page, isMobile }, info) => {
  await open(page, "los_consolation");
  await expect(page.getByTestId("week-eyebrow")).toHaveText("Week 15 · Consolation");
  await expect(page.getByTestId("week-eyebrow")).toHaveAttribute("data-bracket", "consolation");
  await expect(page.getByTestId("identity-line")).not.toContainText("half PPR"); // the format once: in the league switcher
  await expect(page.getByTestId("review-title")).toHaveText("One lineup change");
  await expect(page.getByTestId("decision-sub")).toContainText("One toss-up: no clear upgrade.");
  await expect(page.locator('[data-testid="decision-row"][data-slot="FLEX2"]')).toHaveAttribute("data-kind", "swap");
  const qb = page.locator('[data-testid="decision-row"][data-slot="QB"]');
  await expect(qb).toHaveAttribute("data-kind", "tossup");
  await expect(qb.getByTestId("decision-kind")).toHaveText("≈ Toss-up · 0.2 pts apart");
  await expect(qb.getByTestId("decision-compare")).toHaveAttribute("href", /\/compare\?a=/);
  await expect(page.locator('[data-testid="decision-row"][data-slot="FLEX2"]').getByTestId("decision-alt")).toContainText("Toss-up with Parker Washington");
  // the season wrap-up follows the decision (before the lineup) — compact
  await expect(page.getByTestId("season-wrap")).toHaveAttribute("data-compact", "true");
  if (isMobile) {
    expect(await top(page, "week-decision")).toBeLessThan(await top(page, "season-wrap"));
    expect(await top(page, "season-wrap")).toBeLessThan(await top(page, "week-lineup"));
  }
  await expect(page.getByTestId("long-term")).toHaveCount(0);
  await expect(page.getByTestId("decision-review")).toHaveText(/Review the change/);
  await page.getByTestId("decision-review").click();
  await expect(page.getByTestId("week-lineup")).toBeInViewport();
  await expect(page.getByTestId("week-lineup")).toHaveAttribute("data-view", "focus");
  await noSidewaysScroll(page);
  await page.evaluate(() => window.scrollTo(0, 0));
  await shot(page, "los_consolation", info.project.name);
  await shot(page, "los_consolation_full", info.project.name, true);
});

test("the earliest affected lock leads when linked moves lock at different kickoffs", async ({ page }) => {
  await open(page, "dyn_two_locks");
  await expect(page.getByTestId("decision-lock")).toHaveText("Locks Sat 4:30 PM ET");
  await expect(page.getByTestId("decision-group")).toHaveCount(2);
  await expect(page.locator('[data-testid="decision-group"][data-linked="true"]')).toHaveCount(0);
  await expect(page.getByTestId("decision-gain")).toContainText("+2.4");
});

test("locked game: a locked starter is marked in the lineup; before kickoff nothing is locked and there is no Live chip", async ({ page }) => {
  await open(page, "dyn_playoff");
  await expect(page.getByTestId("lineup").locator("tr", { hasText: "Kittle" })).toContainText(/locked/i);
  await open(page, "dyn_prekickoff");
  await expect(page.getByTestId("score-live")).toHaveCount(0);
  await expect(page.getByTestId("matchup")).toHaveAttribute("data-state", "before");
  await expect(page.getByTestId("lineup").locator("tr", { hasText: "Kittle" })).not.toContainText(/locked/i);
});

test("missing submitted lineup: no provider comparison anywhere, never 'Lineup set'", async ({ page }, info) => {
  await open(page, "dyn_unknown_submitted");
  const dec = page.getByTestId("week-decision");
  await expect(dec).toHaveAttribute("data-known", "false");
  await expect(dec).not.toContainText("In Sleeper");
  await expect(page.getByTestId("decision-row")).toHaveCount(0);
  await expect(page.getByTestId("action-text")).toHaveCount(1); // the API's own action, unchanged
  await expect(page.getByTestId("review-title")).not.toHaveText(/Lineup set/);
  await expect(page.getByTestId("lineup-vs-provider")).toHaveCount(0);
  await expect(page.getByTestId("lineup-unknown")).toContainText("can't see the lineup submitted in Sleeper");
  await page.getByTestId("decision-why").locator("summary").click();
  await expect(page.getByTestId("action-submitted")).toHaveCount(0);
  await shot(page, "dyn_unknown_submitted", info.project.name);
});

test("no moves: one quiet 'Lineup set' when the submission is known (the monitoring toss-up kept); not when unknown", async ({ page }, info) => {
  await open(page, "los_no_moves");
  await expect(page.getByTestId("review-title")).toHaveText(/^✓\s*Lineup set$/);
  await expect(page.getByTestId("week-decision")).toHaveAttribute("data-state", "set");
  await expect(page.getByTestId("decision-lock")).toHaveCount(0);
  await expect(page.getByTestId("review-line")).toHaveCount(1);
  await expect(page.getByTestId("edit-link")).not.toHaveClass(/primary/); // still one tap to the provider, not the call to action
  await shot(page, "los_no_moves", info.project.name);
  await open(page, "los_no_moves_unknown");
  await expect(page.getByTestId("review-title")).toHaveText("No changes suggested");
  await expect(page.getByTestId("decision-sub")).toContainText("can't see your submitted Sleeper lineup");
});

test("a tie: the only difference is a toss-up (not a swap) and a level matchup shows 50%", async ({ page }) => {
  await open(page, "los_tie");
  await expect(page.getByTestId("week-decision")).toHaveAttribute("data-swaps", "0");
  await expect(page.getByTestId("review-title")).toHaveText("No clear upgrade · 1 toss-up");
  await expect(page.getByTestId("decision-kind")).toHaveText("≈ Toss-up · 0.0 pts apart");
  await expect(page.getByTestId("matchup-chance")).toContainText("50%");
  await expect(page.getByTestId("matchup-mine")).toHaveText("118");
  await expect(page.getByTestId("matchup-theirs")).toHaveText("118");
});

test("postponed game: no lock time from the API, so no countdown; the flag sits beside the player", async ({ page }) => {
  await open(page, "los_postponed");
  await expect(page.getByTestId("decision-lock")).toHaveCount(0);
  await expect(page.locator('[data-testid="decision-row"][data-slot="FLEX2"]').getByTestId("decision-flag")).toHaveText("⚠︎ Game postponed");
});

test("absent odds: the totals stay, the probability is hidden", async ({ page }) => {
  await open(page, "dyn_no_odds");
  await expect(page.getByTestId("matchup-chance")).toHaveCount(0);
  await expect(page.getByTestId("matchup-bar")).toHaveCount(0);
  await expect(page.getByTestId("matchup-vs")).toHaveText("vs");
  await expect(page.getByTestId("matchup-mine")).toHaveText("124");
  await page.getByTestId("matchup-how").locator("summary").click();
  await expect(page.getByTestId("matchup-assumptions")).toHaveCount(0);
});

test("final: actual scores, no chance, no countdown; the next task (dynasty long term) promoted above the lineup", async ({ page, isMobile }, info) => {
  await open(page, "dyn_final");
  await expect(page.getByTestId("score-label")).toHaveText("Final score");
  await expect(page.getByTestId("matchup-mine")).toHaveText("131");
  await expect(page.getByTestId("matchup-chance")).toHaveCount(0);
  await expect(page.getByTestId("decision-lock")).toHaveCount(0);
  await expect(page.getByTestId("decision-closed")).toContainText("games are over");
  if (isMobile) expect(await top(page, "long-term")).toBeLessThan(await top(page, "week-lineup"));
  await shot(page, "dyn_final", info.project.name);
});

test("bye: no scoreboard odds and no countdown", async ({ page }) => {
  await open(page, "dyn_bye");
  await expect(page.getByTestId("scoreboard")).toHaveCount(0);
  await expect(page.getByTestId("week-nomatch")).toContainText("Bye this week");
  await expect(page.getByTestId("decision-lock")).toHaveCount(0);
  await expect(page.getByTestId("matchup-chance")).toHaveCount(0);
  await expect(page.getByTestId("week-eyebrow")).toHaveText("Week 15 · Playoff bye");
});

test("regular season: standings with the playoff field size, the lineup before the long-term tools, the open trade deadline under Moves", async ({ page }) => {
  await open(page, "los_regular");
  await expect(page.getByTestId("week-eyebrow")).toHaveText("Week 9");
  await expect(page.getByTestId("record-line")).toHaveText("7–7 · 5th of 10 · 4 playoff spots");
  await expect(page.getByTestId("season-wrap")).toHaveCount(0);
  await expect(page.getByTestId("week-moves")).toContainText("Trade deadline: week 11");
});

test("offseason: no odds, no countdown, the long-term tools (dynasty) and the season recap (redraft)", async ({ page }, info) => {
  await open(page, "dyn_offseason");
  await expect(page.getByTestId("week-notice")).toContainText("season is over");
  await expect(page.getByTestId("scoreboard")).toHaveCount(0);
  await expect(page.getByTestId("week-decision")).toHaveCount(0);
  await expect(page.getByTestId("long-term")).toBeVisible();
  await expect(page.getByTestId("week-eyebrow")).toHaveText("Offseason");
  await shot(page, "dyn_offseason", info.project.name);
  await open(page, "los_offseason");
  await expect(page.getByTestId("season-wrap")).toBeVisible();
  await expect(page.getByTestId("season-wrap-lead")).toHaveText("Your season is over. Here is how it went.");
});

test("phone: the forecast, the first decision and its lock above the bottom bar; the last item clear of the bar; 320 px fits", async ({ page, isMobile }, info) => {
  test.skip(!isMobile, "phone layout");
  for (const name of ["los_consolation", "dyn_playoff"]) {
    await open(page, name);
    const bar = await page.evaluate(() => {
      const n = [...document.querySelectorAll("nav")].find((e) => getComputedStyle(e).position === "fixed");
      return n ? n.getBoundingClientRect().top : window.innerHeight;
    });
    for (const id of ["scoreboard", "review-title", "decision-lock"]) {
      const b = (await page.getByTestId(id).first().boundingBox())!;
      expect(b.y + b.height, `${name}: ${id} above the bottom bar`).toBeLessThanOrEqual(bar);
    }
    const first = (await page.getByTestId("decision-row").first().boundingBox())!;
    expect(first.y + first.height, `${name}: first decision row above the bottom bar`).toBeLessThanOrEqual(bar);
    const lineup = await top(page, "lineup-head");
    const parts: string[] = [];
    for (const id of ["week-identity", "scoreboard", "week-decision", "season-wrap", "lineup-head"]) {
      if (await page.getByTestId(id).count()) parts.push(`${id}=${Math.round(await top(page, id))}`);
    }
    console.log(`WK-A measure ${name} 390x844 lineup-head top=${Math.round(lineup)} (${parts.join(" ")})`);
    // the last item scrolls clear of the bottom bar
    await page.evaluate(() => window.scrollTo(0, document.documentElement.scrollHeight));
    const last = await page.evaluate(() => {
      const items = [...document.querySelectorAll("main > *")];
      const r = items[items.length - 1].getBoundingClientRect();
      return r.bottom;
    });
    expect(last).toBeLessThanOrEqual(bar + 1);
  }
  await page.setViewportSize({ width: 320, height: 700 });
  for (const name of ["dyn_long_names", "los_consolation", "dyn_unknown_submitted"]) {
    await open(page, name);
    await noSidewaysScroll(page);
    await shot(page, `${name}_320`, info.project.name);
  }
  await page.setViewportSize({ width: 430, height: 932 });
  await open(page, "dyn_playoff");
  await noSidewaysScroll(page);
});

test("keyboard: the disclosure, the lineup tabs and the review jump are reachable and 44 px tall", async ({ page }) => {
  await open(page, "los_consolation");
  for (const id of ["decision-review", "lineup-view-full", "lineup-view-focus", "edit-link"]) {
    const b = (await page.getByTestId(id).boundingBox())!;
    expect(b.height, `${id} 44 px`).toBeGreaterThanOrEqual(43.5);
  }
  const s = page.getByTestId("decision-why").locator("summary");
  expect((await s.boundingBox())!.height).toBeGreaterThanOrEqual(43.5);
  await s.focus();
  await page.keyboard.press("Enter");
  await expect(page.getByTestId("decision-why")).toHaveAttribute("open", "");
  await page.getByTestId("lineup-view-focus").focus();
  await page.keyboard.press("Enter");
  await expect(page.getByTestId("lineup-view-focus")).toHaveAttribute("aria-pressed", "true");
});

// ---- week-fix: review findings
test("no proposed lineup: the API's notice, never 'can't see your lineup' or 'No changes suggested'; the no-submit line without an edit link", async ({ page }, info) => {
  await open(page, "dyn_no_proposal");
  const dec = page.getByTestId("week-decision");
  await expect(page.getByTestId("decision-notice")).toHaveText("Lineup decisions unavailable: no proposed lineup for week 15 yet (the nightly refresh writes it).");
  await expect(dec).not.toContainText("can't see");
  await expect(page.getByTestId("review-title")).not.toHaveText(/No changes suggested|Lineup set/);
  await expect(page.getByTestId("decision-empty")).toHaveCount(0);
  await expect(page.getByTestId("decision-sub")).toHaveCount(0);
  await expect(page.getByTestId("edit-link")).toHaveCount(0);
  await expect(page.getByTestId("nothing-submitted")).toContainText("never changes your lineup");
  await shot(page, "dyn_no_proposal", info.project.name);
});

test("nobody on the bench can play: 'Lineup set' comes with the API's notice", async ({ page }) => {
  await open(page, "los_no_bench");
  await expect(page.getByTestId("review-title")).toHaveText(/Lineup set/);
  await expect(page.getByTestId("decision-notice")).toHaveText("No lineup calls this week: nobody on your bench can play (byes, injuries).");
});

test("a locked row keeps its injury beside the lock", async ({ page }) => {
  await open(page, "dyn_locked_injury");
  const wr = page.locator('[data-testid="decision-row"][data-slot="WR2"]');
  await expect(wr).toHaveAttribute("data-locked", "true");
  await expect(wr.getByTestId("decision-locked")).toHaveText("🔒 Locked");
  await expect(wr.getByTestId("decision-flag")).toHaveText("⚠︎ Questionable");
});

test("no matchup without a bye: a neutral line, never 'No opponent this week'", async ({ page }) => {
  await open(page, "dyn_nomatch");
  await expect(page.getByTestId("scoreboard")).toHaveCount(0);
  await expect(page.getByTestId("week-nomatch")).toContainText("Matchup not available.");
  await expect(page.getByText("No opponent this week")).toHaveCount(0);
});

test("compare links in the decision area are 44 px targets", async ({ page }) => {
  await open(page, "los_consolation");
  const b = (await page.getByTestId("decision-compare").first().boundingBox())!;
  expect(b.height).toBeGreaterThanOrEqual(43.5);
  await open(page, "los_no_moves");
  const r = (await page.getByTestId("review-compare").first().boundingBox())!;
  expect(r.height).toBeGreaterThanOrEqual(43.5);
});

// Fix 2026-12-20 (Andrew: "Superflex, Malik Willis … the text is overlapping"): a suggested swap at Superflex. The slot
// column is narrow on a phone; the word ran into the name. Now "SF" (the full word for a screen reader and on hover),
// and no slot label is wider than its column.
test("a Superflex swap: the full slot sits on its own line above the incoming player", async ({ page }) => {
  const body = variant("dyn_playoff");
  for (const r of body.recommended.rows)
    if (r.slot === "Superflex") Object.assign(r, { player_name: "Malik Willis", now_in: { name: "Rattler", key: "11562" }, now_words: "In Sleeper now: Rattler", by_call: true });
  await page.route(/\/api\/my-week\?/, (route: Route) => route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(body) }));
  for (const width of [320, 390]) {
    await page.setViewportSize({ width, height: 900 });
    await page.goto(`/?league=${DYNASTY}&team=${body.roster_id}`);
    const row = page.locator('[data-testid="decision-row"][data-slot="Superflex"]');
    // ISAF Week & Team: the full slot on its own line above the incoming player — it can never meet the name
    await expect(row.getByTestId("decision-slot")).toHaveText(/Superflex/);
    const slot = (await row.getByTestId("decision-slot").boundingBox())!;
    const name = (await row.getByTestId("decision-suggested").boundingBox())!;
    expect(slot.y + slot.height, `slot above the name at ${width}px`).toBeLessThanOrEqual(name.y + 0.5);
    await expect(row.getByTestId("decision-submitted")).toContainText("For Spencer Rattler");
    await noSidewaysScroll(page);
  }
});

// ---- ISAF Week & Team (2026-12-20): one count of player changes; reseats, locks and toss-ups apart; the review action
// above the bottom bar before scrolling; widths 320–430 and enlarged text without overlap
test("a reseat is shown at its row and never counted as a player change", async ({ page }) => {
  await open(page, "dyn_reseat");
  const dec = page.getByTestId("week-decision");
  await expect(dec).toHaveAttribute("data-swaps", "2");
  await expect(page.getByTestId("review-title")).toHaveText("Two lineup changes");
  const seat = page.locator('[data-testid="decision-row"][data-change="reseat"]');
  await expect(seat).toHaveCount(1);
  await expect(seat).toHaveAttribute("data-slot", "RB2");
  await expect(seat.getByTestId("decision-submitted")).toContainText("Already starting at FLEX");
  await expect(page.getByTestId("decision-sub")).toContainText("One starter changes slot");
});

test("a locked pair: no action on that slot, the count drops", async ({ page }) => {
  await open(page, "dyn_locked_pair");
  const wr = page.locator('[data-testid="decision-row"][data-slot="WR2"]');
  await expect(wr).toHaveAttribute("data-change", "locked");
  await expect(wr.getByTestId("decision-locked")).toContainText("cannot change");
  await expect(page.getByTestId("week-decision")).toHaveAttribute("data-swaps", "1");
  await expect(page.getByTestId("review-title")).toHaveText("One lineup change");
});

test("a zero projection is shown as 0.0, not as missing", async ({ page }) => {
  await open(page, "los_zero_proj");
  await expect(page.locator('[data-testid="decision-row"][data-slot="FLEX2"]').getByTestId("decision-proj")).toContainText("0.0");
});

test("a doubleheader: one scoreboard row per game", async ({ page }) => {
  await open(page, "los_doubleheader");
  await expect(page.getByTestId("matchup")).toHaveCount(2);
  await expect(page.getByTestId("matchup-opponent").nth(1)).toHaveText("Opponent Two");
  await expect(page.getByTestId("matchup-chance").nth(1)).toContainText("62%");
});

test("phone first screen: opponent, what the score is, the next change, its deadline and Review above the bottom bar", async ({ page, isMobile }, info) => {
  test.skip(!isMobile, "phone layout");
  for (const width of [320, 375, 390, 430]) {
    await page.setViewportSize({ width, height: width === 320 ? 640 : 844 });
    for (const name of ["dyn_playoff", "los_consolation"]) {
      await open(page, name);
      const bar = await page.evaluate(() => {
        const n = [...document.querySelectorAll("nav")].find((e) => getComputedStyle(e).position === "fixed");
        return n ? n.getBoundingClientRect().top : window.innerHeight;
      });
      await shot(page, `${name}_first_${width}`, info.project.name);
      const ids = width === 320 ? ["matchup-opponent", "score-label", "decision-lock"] : ["matchup-opponent", "score-label", "decision-lock", "decision-row", "decision-review"];
      for (const id of ids) {
        const b = (await page.getByTestId(id).first().boundingBox())!;
        expect(b.y + b.height, `${name} @${width}: ${id} above the bottom bar`).toBeLessThanOrEqual(bar);
      }
      await noSidewaysScroll(page);
    }
  }
  // enlarged text (the browser's 150% text size): nothing overlaps, nothing scrolls sideways
  await page.setViewportSize({ width: 390, height: 844 });
  await open(page, "dyn_playoff");
  await page.addStyleTag({ content: "html{font-size:150% !important}" });
  await noSidewaysScroll(page);
  const overlaps = await page.evaluate(() => {
    const rows = [...document.querySelectorAll('[data-testid="decision-row"]')];
    return rows.some((r) => {
      const s = r.querySelector('[data-testid="decision-slot"]')!.getBoundingClientRect();
      const n = r.querySelector('[data-testid="decision-suggested"]')!.getBoundingClientRect();
      return s.bottom > n.top + 0.5;
    });
  });
  expect(overlaps).toBe(false);
  await shot(page, "dyn_playoff_text150", info.project.name);
});

// rm1.0 (Build B) on Week: at most one research-only "Matchup to watch", after the decision, never on the first screen's
// way and never on a final week; the synthetic rm1 fixture (made-up teams T00–T31), never the design's sample figures.
test("matchup to watch: one research-only card after the decision; none when the week is final or the read fails", async ({ page }, info) => {
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const RM: any = JSON.parse(readFileSync(join(import.meta.dirname, "..", "..", "fixtures", "rm1", "api_rm1.json"), "utf8"));
  let watch: unknown = RM.watch;
  await page.route(/\/api\/matchups\/run-watch\?/, (route: Route) =>
    watch === null
      ? route.fulfill({ status: 500, contentType: "application/json", body: '{"error":"x"}' })
      : route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(watch) }),
  );
  await open(page, "dyn_playoff");
  const card = page.getByTestId("run-watch");
  await expect(card).toHaveCount(1);
  await expect(card).toContainText("Matchup to watch");
  await expect(card).toContainText("Research only");
  await expect(card).toHaveAttribute("data-call", RM.watch.card.call);
  expect(await top(page, "run-watch")).toBeGreaterThan(await top(page, "decision-review"));
  await expect(page.getByTestId("decision-review")).toBeInViewport(); // the first screen still ends on Review
  await shot(page, "dyn_playoff_watch", info.project.name, true);
  await page.unroute(/\/api\/my-week\?/);
  await open(page, "dyn_final");
  await expect(page.getByTestId("run-watch")).toHaveCount(0);
  watch = null;
  await page.unroute(/\/api\/my-week\?/);
  await open(page, "dyn_playoff");
  await expect(page.getByTestId("decision-review")).toBeVisible();
  await expect(page.getByTestId("run-watch")).toHaveCount(0);
});
