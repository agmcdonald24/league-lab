// The Recap screen on fixtures, by league format (the December 2026 Research audit). Two synthetic leagues carry a
// full season with starters and player points — a redraft league and a dynasty league (api/tests/fixtures/
// make_recap_fixtures.py; their answers recorded by api/tests/test_recap_formats.py::test_record_e2e_answers) — and
// the Test League / the house dynasty fixtures carry the "Sleeper did not record it" states. Phone (390 × 844) and
// desktop. Screenshots and the page heights: SHOTS_DIR (default e2e/.out), recap_<name>_<project>.png / recap_heights.json.
import { expect, test, type Page } from "@playwright/test";
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { DYNASTY as HOUSE_DYNASTY, FIXTURES, serveFixtures, TEST_LEAGUE } from "../fixtures";

const REDRAFT = "9000000000000000101";
const DYNASTY = "9000000000000000201";
const SHOTS = process.env.SHOTS_DIR ?? join(import.meta.dirname, "..", ".out");
mkdirSync(SHOTS, { recursive: true });
const SECTIONS = ["overview", "performance", "draft", "transactions", "awards", "history"];

type Answer = Record<string, any>; // eslint-disable-line @typescript-eslint/no-explicit-any
const recorded = (league: string): Answer => JSON.parse(readFileSync(join(FIXTURES, `recap_${league}.json`), "utf8")) as Answer;

interface Served {
  delay: Record<string, number>; // league → ms before its answer
  fail: number; // how many answers to fail first (500)
  calls: string[];
}

/** The two format leagues in the league picker, and /api/recap answered as the API does: the selected team's story
 *  only when `team` is sent (the league view sends none). */
async function serve(page: Page): Promise<Served> {
  const s: Served = { delay: {}, fail: 0, calls: [] };
  await serveFixtures(page.context());
  const leagues = [REDRAFT, DYNASTY].map((id) => {
    const d = recorded(id);
    return { league_id: id, league_name: d.league_name, season: d.season, scoring_label: d.league_type, is_reference_league: false };
  });
  await page.route(/\/api\/leagues(\?.*)?$/, (route) => route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(leagues) }));
  await page.route(/\/api\/leagues\/\d+\/rosters/, (route) => {
    const id = new URL(route.request().url()).pathname.split("/")[3];
    if (id !== REDRAFT && id !== DYNASTY) return route.fallback();
    const rows = (recorded(id).standings.rows as Answer[]).map((r) => ({ roster_id: r.roster_id, team_name: r.team_name, manager_name: r.manager_name }));
    return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(rows) });
  });
  await page.route(/\/api\/recap\?/, async (route) => {
    const q = new URL(route.request().url()).searchParams;
    const league = q.get("league") ?? "";
    s.calls.push(q.toString());
    if (s.fail > 0) {
      s.fail -= 1;
      return route.fulfill({ status: 500, contentType: "application/json", body: JSON.stringify({ error: "boom" }) });
    }
    if (!existsSync(join(FIXTURES, `recap_${league}.json`))) return route.fallback();
    const d = recorded(league);
    const team = q.get("team");
    if (team === null) Object.assign(d, { you: null, story: null, roster_id: null });
    else if (Number(team) !== d.roster_id) Object.assign(d, { you: { roster_id: Number(team), team_name: d.standings.rows.find((r: Answer) => r.roster_id === Number(team))?.team_name }, story: null, roster_id: Number(team) });
    if (s.delay[league]) await new Promise((r) => setTimeout(r, s.delay[league]));
    return route.fulfill({ status: 200, contentType: "application/json", headers: { "Cache-Control": "no-store" }, body: JSON.stringify(d) });
  });
  return s;
}

async function noSidewaysScroll(page: Page) {
  const { sw, iw } = await page.evaluate(() => ({ sw: document.documentElement.scrollWidth, iw: window.innerWidth }));
  expect(sw, "page wider than the screen").toBeLessThanOrEqual(iw);
}

async function capture(page: Page, name: string, project: string) {
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.screenshot({ path: join(SHOTS, `recap_${name}_${project}.png`), fullPage: true });
  const h = await page.evaluate(() => document.documentElement.scrollHeight);
  const f = join(SHOTS, "recap_heights.json");
  const all = existsSync(f) ? (JSON.parse(readFileSync(f, "utf8")) as Record<string, unknown>) : {};
  all[`${name}_${project}`] = h;
  all[`${name}_${project}_parts`] = await page.evaluate(() =>
    Object.fromEntries([...document.querySelectorAll('[data-testid="recap"] > *, [data-testid="recap"] > section > *')].map((e, i) => [`${i}:${e.id || e.getAttribute("data-testid") || e.tagName.toLowerCase()}`, Math.round(e.getBoundingClientRect().height)])),
  );
  writeFileSync(f, JSON.stringify(all, null, 1));
  return h;
}

const inView = async (page: Page, id: string) =>
  page.evaluate((x) => {
    const r = document.getElementById(x)!.getBoundingClientRect();
    return r.top >= -2 && r.top < window.innerHeight * 0.5;
  }, id);

test("Recap, redraft: the team's story leads, this season's draft replaces the rookie grades, trades on points only", async ({ page }, info) => {
  await serve(page);
  const d = recorded(REDRAFT);
  await page.goto(`/recap?league=${REDRAFT}&team=2`);
  await expect(page.getByTestId("recap")).toHaveAttribute("data-format", "redraft");
  await expect(page.getByTestId("recap-head")).toContainText("Recap Redraft League: the 2026 season recap");
  // the selected team's story, above the league report: finish, record, all-play, adds; the drill-down: which adds started
  const story = page.getByTestId("recap-story");
  await expect(story).toHaveAttribute("data-format", "redraft");
  await expect(page.getByTestId("story-words")).toHaveText(d.story.words);
  await expect(page.getByTestId("story-words")).toContainText("33 adds");
  await expect(page.getByTestId("story-adds").getByTestId("stat-value")).toHaveText("33");
  await expect(page.getByTestId("story-pickups")).toContainText(`${d.story.adds.pickups_started} of your 33 pickups started: ${d.story.adds.pickup_starts} starts, ${d.story.adds.pickup_starter_points.toFixed(1)} points that counted for you.`);
  await expect(page.getByTestId("story-pickup")).toHaveCount(d.story.adds.pickups_started);
  await expect(page.getByTestId("story-replacement")).toContainText("Over the player each one displaced: not available");
  expect(await page.evaluate(() => document.querySelector('[data-testid="recap-story"]')!.compareDocumentPosition(document.querySelector('[data-testid="recap-standings"]')!) & Node.DOCUMENT_POSITION_FOLLOWING)).toBeTruthy();
  // starter points, in points, and the MVP's share: starter points over the team's points for
  await expect(page.getByTestId("recap-starter-points")).toContainText("Starter points by position");
  await expect(page.getByTestId("recap")).not.toContainText(/positional war/i);
  await expect(page.getByTestId("pos-row")).toHaveCount(10);
  const lock = d.mvp.rows.find((r: Answer) => r.roster_id === 10);
  const share = ((lock.player.starter_points / lock.player.team_points_for) * 100).toFixed(1);
  // the list opens on its three leaders and the selected team; the rest is one tap away
  await expect(page.getByTestId("team-mvp-row")).toHaveCount(3);
  await page.getByTestId("mvp-all").click();
  await expect(page.getByTestId("team-mvp-row")).toHaveCount(10);
  const row = page.getByTestId("team-mvp-row").filter({ hasText: "Lock In" });
  await expect(row.getByTestId("team-mvp-number")).toContainText(`${lock.player.starter_points.toFixed(1)} of ${Math.round(lock.player.team_points_for)} · ${share}%`);
  await expect(row).toContainText(`13 starts, ${lock.player.bench_points.toFixed(1)} more on the bench`);
  await expect(page.getByTestId("mvp-basis")).toContainText("share of the team's points for over the same weeks");
  await expect(page.getByTestId("mvp-top-basis")).toContainText("not the player's season total");
  // the draft: no rookie-draft card at all in a redraft league; this season's draft in hindsight in its place
  await expect(page.getByTestId("recap-rookies")).toHaveCount(0);
  await expect(page.getByTestId("rookies-unavailable")).toHaveCount(0);
  const dr = page.getByTestId("recap-draft-returns");
  await expect(dr.getByTestId("draft-returns-basis")).toContainText("Compared with the same round of this draft (10 picks a round, one season); no draft-day ADP is archived.");
  await dr.getByTestId("draft-returns-method").locator("summary").click();
  await expect(dr.getByTestId("draft-returns-method")).toContainText("No average draft position dated to this draft is archived");
  await dr.getByTestId("draft-returns-method").locator("summary").click();
  await expect(dr.getByTestId("draft-by-round")).toContainText("n = 10 picks a round");
  await expect(dr.getByTestId("round-row")).toHaveCount(3);
  await dr.getByTestId("rounds-all").click();
  await expect(dr.getByTestId("round-row")).toHaveCount(14);
  await dr.getByTestId("rounds-all").click();
  await expect(dr.getByTestId("draft-late")).not.toContainText(/other|Butker/);
  await expect(dr.getByTestId("draft-manager-row")).toHaveCount(4); // the three leaders and the selected team
  await dr.getByTestId("draft-managers-all").click();
  await expect(dr.getByTestId("draft-manager-row")).toHaveCount(10);
  await dr.getByTestId("draft-managers-all").click();
  await expect(dr.getByTestId("draft-steals").getByTestId("draft-pick").first()).toContainText(d.draft_returns.steals[0].player_name);
  await expect(dr.getByTestId("draft-disappointments").getByTestId("draft-pick").first()).toContainText(d.draft_returns.disappointments[0].player_name);
  await expect(dr.getByTestId("draft-late-row").first()).toContainText("14 starts");
  await expect(dr.getByTestId("draft-pickups")).toContainText("starts");
  // trades: three, on points only — no market value on the page
  await expect(page.getByTestId("trade-row")).toHaveCount(3);
  await expect(page.getByTestId("trades-all")).toHaveCount(0);
  await expect(page.getByTestId("trade-market")).toHaveCount(0);
  await expect(page.getByTestId("recap-trades")).toContainText("Dynasty prices do not apply to a redraft league");
  await expect(page.getByTestId("recap-trades")).not.toContainText(/value \d/);
  await expect(page.getByTestId("trades-replacement")).toContainText("Replacement impact is not available");
  await expect(page.locator('[data-testid="trade-row"][data-state="winner"]')).toHaveCount(2);
  await expect(page.getByTestId("trade-row").filter({ hasText: "Week 15" })).toContainText("nothing to compare yet");
  await expect(page.getByTestId("trade-row").filter({ hasText: "Week 15" }).getByTestId("trade-immediate").first()).toHaveText("Points since: not known (no week has been scored since the deal).");
  // the waiver wire: three pickups in view, the rest behind "View all N"
  await expect(page.getByTestId("pickup-row")).toHaveCount(3);
  await page.getByTestId("adds-all").click();
  await expect(page).toHaveURL(/adds=all/);
  await expect(page.getByTestId("pickup-row")).toHaveCount(d.waivers.pickups.length);
  await page.getByTestId("adds-all").click();
  await expect(page.getByTestId("pickup-row")).toHaveCount(3);
  // the awards: activity is called activity; each opens to its rows
  const awards = page.getByTestId("recap-superlatives");
  await expect(awards).toContainText("Most Active");
  await expect(awards).not.toContainText(/Waiver Shark|Positional/);
  const active = page.locator('[data-testid="superlative"][data-award="most_active"]');
  await expect(active).toContainText("Wire Hawks (you)");
  await expect(active.getByTestId("superlative-rows")).toBeHidden();
  await active.getByTestId("superlative-summary").click();
  await expect(active.getByTestId("superlative-rows")).toBeVisible();
  await expect(active.getByTestId("superlative-rows")).toContainText("Measured by waiver claims and free-agent adds (adds).");
  await expect(page.locator('[data-testid="superlative"][data-award="waiver_return"]')).toContainText("Scrote Patrol");
  await active.getByTestId("superlative-summary").click();
  await noSidewaysScroll(page);
  // measured as the page opens: nothing expanded
  await page.reload();
  await expect(page.getByTestId("standing-row").first()).toBeVisible();
  const h = await capture(page, "redraft", info.project.name);
  if (info.project.name === "phone") expect(h, "the phone page is shorter than the audit's 7,480 px").toBeLessThan(7480);
});

const hitsOf = (n: number, of: number, priced: number | null) => ((priced ?? of) ? `${n} of ${priced ?? of}` : `none of ${of} priced`);

test("Recap, dynasty: the trades' four readings, no winner while a deal is open, rookie grades by class and by manager", async ({ page }, info) => {
  await serve(page);
  const d = recorded(DYNASTY);
  await page.goto(`/recap?league=${DYNASTY}&team=12`);
  await expect(page.getByTestId("recap")).toHaveAttribute("data-format", "dynasty");
  const story = page.getByTestId("recap-story");
  await expect(story).toHaveAttribute("data-format", "dynasty");
  await expect(page.getByTestId("story-words")).toContainText("in 2 of the league's 8 trades");
  await expect(page.getByTestId("story-trades").getByTestId("stat-value")).toHaveText("2 of 8");
  await expect(page.getByTestId("story-used")).toContainText("your starters' points, the same total as your points for");
  await expect(page.getByTestId("story-pick-in")).toHaveCount(3);
  await expect(page.getByTestId("story-pick-in").filter({ hasText: "2026 1st" })).toHaveCount(2); // two firsts, their original teams named
  const [moon, chillen] = d.trades.rows.flatMap((t: Answer) => t.sides.flatMap((x: Answer) => x.picks)).filter((p: Answer) => p.season === "2026" && p.owner_roster_id === 12) as Answer[];
  await expect(page.getByTestId("story-pick-in").filter({ hasText: "2026 1st (Moon Love's)" })).toContainText(`exercised: became ${moon.resolution.player_name}`);
  await expect(page.getByTestId("story-pick-in").filter({ hasText: "2026 1st (Chillen's)" })).toContainText(`exercised: became ${chillen.resolution.player_name}`);
  await expect(page.getByTestId("story-pick-in").filter({ hasText: "2027 3rd (Griddy's)" })).toContainText(/unspent, market estimate \d+–\d+/);
  await expect(page.getByTestId("story-pick-out")).toHaveCount(1);
  await expect(page.getByTestId("story-pickups")).toHaveCount(0); // the redraft drill-down is not shown here
  // the draft section: rookie grades, and no redraft card
  await expect(page.getByTestId("recap-draft-returns")).toHaveCount(0);
  await expect(page.getByTestId("rookies-classes")).toContainText("2025 (1 year old), 2026 (this year's class). A class is only ranked against itself.");
  await expect(page.getByTestId("franchise-row")).toHaveCount(12);
  const mine = page.locator('[data-testid="franchise-row"][data-you]');
  await expect(mine).toHaveAttribute("data-changed-hands", "true");
  await expect(mine.getByTestId("franchise-tenure")).toHaveText("Franchise record · lee since 2026: 6 picks of these 10");
  await mine.locator("summary").click();
  await expect(mine.getByTestId("class-row")).toHaveCount(2);
  await expect(mine.getByTestId("class-row").first()).toContainText("2025 (1 year old)");
  await expect(mine.getByTestId("class-row").first()).toContainText("old");
  const f12 = d.rookie_drafts.franchises.find((f: Answer) => f.roster_id === 12);
  const [old, lee] = f12.by_manager;
  await expect(mine.getByTestId("manager-record").first()).toHaveText(`old (2024–2025): 4 picks, ${old.hits} hit${old.hits === 1 ? "" : "s"} (round 1: ${hitsOf(old.r1_hits, old.r1_picks, old.r1_priced)}; later: ${hitsOf(old.later_hits, old.later_picks, old.later_priced)})`);
  // unpriced is never 0: the coverage is on the screen, a franchise with too few priced picks has no grade and no rank
  const cov = d.rookie_drafts.coverage;
  expect(cov.unpriced_picks).toBeGreaterThan(0);
  await expect(page.getByTestId("rookies-coverage")).toHaveText(`${cov.priced_picks} of ${cov.picks} picks are priced; the rest are left out, never counted as 0.`);
  const withheld = d.rookie_drafts.franchises.filter((f: Answer) => f.grade_status === "withheld");
  expect(withheld.length).toBeGreaterThan(0);
  await expect(page.locator('[data-testid="franchise-row"][data-grade-status="withheld"]')).toHaveCount(withheld.length);
  await expect(page.locator('[data-testid="franchise-row"][data-grade-status="withheld"]').first().getByTestId("franchise-grade")).toHaveText("–");
  await expect(page.getByTestId("franchise-row").last()).toHaveAttribute("data-grade-status", "withheld"); // below the graded
  await expect(mine.getByTestId("franchise-coverage")).toContainText(f12.coverage_words);
  await expect(page.getByTestId("franchise-number").first()).toBeInViewport({ ratio: 1 }); // the number is on the row, not pushed off it
  await expect(page.locator("main")).not.toContainText("counts as 0");
  await expect(mine.locator('[data-testid="manager-record"][data-current]')).toContainText(`lee (2026, manager now): 6 picks, ${lee.hits} hits`);
  await page.getByTestId("recap-grade-hits").click();
  await expect(page).toHaveURL(/grade=hits/);
  await expect(page.getByTestId("recap-grade-words")).toContainText("top 12 of his own class");
  // the trades: three in view, "View all 8"
  await expect(page.getByTestId("trade-row")).toHaveCount(3);
  await expect(page.getByTestId("trades-all")).toHaveText("View all 8");
  await page.getByTestId("trades-all").click();
  await expect(page).toHaveURL(/trades=all/);
  await expect(page.getByTestId("trade-row")).toHaveCount(8);
  await expect(page.locator('[data-testid="trade-row"][data-state="open"]')).toHaveCount(6);
  await expect(page.locator('[data-testid="trade-row"][data-state="winner"]')).toHaveCount(1);
  await expect(page.locator('[data-testid="trade-row"][data-state="settled"]')).toContainText("Split:");
  for (const t of await page.locator('[data-testid="trade-row"][data-state="open"]').all()) {
    await expect(t.getByTestId("trade-verdict")).toContainText("No overall winner");
    await expect(t.getByTestId("trade-unresolved").first()).toBeVisible();
  }
  // a pick for a pick: no points on either side and that is said, never "0.0 points"
  const byWeek = [...(d.trades.rows as Answer[])].sort((a, b) => a.week - b.week || a.created - b.created);
  const row = (i: number) => page.locator(`[data-testid="trade-row"][data-trade="${byWeek[i].transaction_id}"]`);
  const swap = row(1);
  await expect(swap.getByTestId("trade-immediate")).toHaveText(["Points since: not known (no player came back, so there are no points to count).", "Points since: not known (no player came back, so there are no points to count)."]);
  await swap.getByTestId("trade-detail").first().locator("summary").click();
  await swap.getByTestId("trade-detail").last().locator("summary").click();
  await expect(swap).not.toContainText(/\b0\.0 points/);
  await expect(swap.locator('[data-testid="trade-pick"][data-status="unspent"]')).toContainText(/market estimate \d+–\d+/);
  await expect(swap.locator('[data-testid="trade-pick"][data-status="exercised"]')).toContainText("exercised: became ");
  // ---- the pick chains: closed until asked for; each pick its own button and its own chain
  await expect(page.getByTestId("pick-chain-toggle")).toHaveCount(7); // seven moves of six picks
  await expect(page.getByTestId("pick-chain")).toHaveCount(0);
  const openChain = async (i: number, key: string) => {
    const b = row(i).locator(`[data-testid="pick-chain-toggle"][data-key="${key}"]`);
    await b.click();
    await expect(b).toHaveAttribute("aria-expanded", "true");
    return row(i).locator(`[data-testid="pick-chain"][data-key="${key}"]`);
  };
  // two firsts in one trade: two buttons, labelled by the team each began with; one chain whole (its 2025 trade was
  // read), one partial (how Taco Corp came by Chillen's first is in no transaction read) — said, nothing filled in
  await expect(row(0).getByTestId("pick-chain-toggle")).toHaveText(["2027 3rd (Shake N Bake's)", "2026 1st (Moon Love's)", "2026 1st (Chillen's)"]);
  const moonChain = await openChain(0, "2026-1-11");
  await expect(moonChain).toHaveAttribute("data-history", "complete");
  await expect(moonChain.getByTestId("chain-step")).toHaveText([/Moon Love's own 2026 1st/, /Traded, week 9 of 2025: Moon Love to Taco Corp/, /This trade, week 1: Taco Corp to Shake N Bake/, new RegExp(`Exercised: Shake N Bake selected ${moon.resolution.player_name}`), /Shake N Bake, weeks 1–14 \(drafted him\): 14 starts/]);
  await expect(moonChain.locator('[data-testid="chain-step"][data-this]')).toHaveCount(1);
  await expect(moonChain.getByTestId("chain-contribution")).toContainText(`For Shake N Bake, who selected him: 14 starts and ${moon.chain.contribution.starter_points} points in its lineup, regular season through week 14.`);
  await expect(moonChain.getByTestId("chain-counted")).toContainText("Counted once, as the player");
  await expect(moonChain.getByTestId("chain-history")).toContainText("has not been checked against a live league's records"); // not overstated
  const chillenChain = await openChain(0, "2026-1-7");
  await expect(chillenChain).toHaveAttribute("data-history", "partial");
  await expect(chillenChain.locator('[data-testid="chain-step"][data-kind="unread"]')).toContainText("Chillen to Taco Corp: how it got there is in no transaction that was read");
  await expect(chillenChain.getByTestId("chain-history")).toContainText("the chain is partial and nothing is filled in");
  await expect(chillenChain.getByTestId("chain-contribution")).toContainText(/no start in 14 weeks on its roster \([\d.]+ points on its bench, which did not count\)/); // a real zero: he sat every week
  await expect(row(0).getByTestId("trade-picks-return")).toContainText("shown apart and not added to the lines above");
  await noSidewaysScroll(page);
  await row(0).screenshot({ path: join(SHOTS, `recap_pick_chain_${info.project.name}.png`) });
  // an exercised pick whose player was moved again: each period of ownership its own line
  const movedChain = await openChain(1, "2026-1-8");
  await expect(movedChain.locator('[data-testid="chain-step"][data-kind="ownership"]')).toHaveText([/Pitts Stop, weeks 1–5 \(drafted him\)/, /Kuch Crew, weeks 6–14 \(by trade\)/]);
  await expect(movedChain.locator('[data-testid="chain-step"][data-kind="ownership"][data-selecting]')).toHaveCount(1);
  await expect(movedChain.getByTestId("chain-contribution")).toContainText("His later stays are listed apart.");
  // one pick traded twice: the same chain in both trades, the holder now named, unspent and priced as a pick
  for (const [i, wk] of [[1, 1], [6, 10]] as const) {
    const c = await openChain(i, "2027-2-1");
    await expect(c).toHaveAttribute("data-end", "unspent");
    await expect(c.getByTestId("chain-step")).toHaveText([/Pitts Stop's own 2027 2nd/, /week 1: Pitts Stop to Taco Corp/, /week 10: Taco Corp to Mason Jar/, /Unspent: held by Mason Jar; its slot is not set yet\. Its price: market estimate \d+–\d+\./]);
    await expect(c.locator('[data-testid="chain-step"][data-this]')).toContainText(`This trade, week ${wk}`);
    await expect(c.getByTestId("chain-counted")).toHaveCount(0);
  }
  await row(1).locator('[data-testid="pick-chain-toggle"][data-key="2027-2-1"]').click(); // and it closes again
  await expect(row(1).locator('[data-testid="pick-chain"][data-key="2027-2-1"]')).toHaveCount(0);
  await expect(page.getByTestId("trades-picks-words")).toContainText("a pick and the player it became are never both counted. 2 chains are partial.");
  await noSidewaysScroll(page);
  // the market value is dated, sourced and in the league's format; an unlisted player is unpriced
  await expect(page.getByTestId("trades-words")).toContainText(`DynastyProcess value, superflex, as of ${d.values_source.scrape_date}`);
  await expect(page.getByTestId("trade-market").first()).toContainText("Market today:");
  await expect(page.getByTestId("recap-trades")).toContainText("unpriced");
  await expect(page.getByTestId("method-rookies")).toContainText("A first-round hit kept its value; a later-round hit beat its cost");
  await noSidewaysScroll(page);
  await page.getByTestId("trades-all").click();
  await expect(page.getByTestId("method-rookies")).toContainText("a franchise is graded with at least 3 priced picks and at least 33% of its picks priced; under 67% priced the grade is marked partial");
  await page.getByTestId("recap-grade-over").click();
  // measured as the page opens: nothing expanded
  await page.reload();
  await expect(page.getByTestId("standing-row").first()).toBeVisible();
  const h = await capture(page, "dynasty", info.project.name);
  if (info.project.name === "phone") expect(h, "the phone page is shorter than the audit's 9,286 px").toBeLessThan(9286);
});

test("Recap: six real section anchors on every width, in reading order; Back returns to the section", async ({ page }) => {
  await serve(page);
  await page.goto(`/recap?league=${REDRAFT}&team=2`);
  const nav = page.getByTestId("recap-nav");
  await expect(nav.getByRole("link")).toHaveText(["Overview", "Performance", "Draft", "Transactions", "Awards", "History"]);
  // the anchors are the sections' own ids and the DOM order is the reading order (nothing reordered by CSS)
  expect(await page.evaluate(() => [...document.querySelectorAll('[data-testid="recap"] > section[id]')].map((s) => s.id))).toEqual(SECTIONS);
  expect(await page.evaluate(() => [...document.querySelectorAll('[data-testid="recap"] > section[id]')].map((s) => Math.round(s.getBoundingClientRect().top + window.scrollY)))).toEqual(
    (await page.evaluate(() => [...document.querySelectorAll('[data-testid="recap"] > section[id]')].map((s) => Math.round(s.getBoundingClientRect().top + window.scrollY)))).sort((a, b) => a - b),
  );
  for (const id of SECTIONS) await expect(page.getByTestId(`recap-nav-${id}`)).toHaveAttribute("href", `#${id}`);
  for (const id of ["transactions", "awards", "performance"]) {
    await page.getByTestId(`recap-nav-${id}`).click();
    await expect(page).toHaveURL(new RegExp(`#${id}$`));
    await expect.poll(() => inView(page, id)).toBe(true);
    await expect(page.getByTestId(`recap-nav-${id}`)).toHaveAttribute("aria-current", "location");
    await expect(page.locator(`#h-${id}`)).toBeFocused();
  }
  // a filter keeps the anchor; leaving the page and coming Back lands on the same section
  await page.getByTestId("recap-nav-transactions").click();
  await page.getByTestId("recap-mine").click();
  await expect(page).toHaveURL(/mine=1#transactions$/);
  await page.getByTestId("recap-mine").click();
  await page.getByTestId("recap-nav-transactions").click();
  await expect.poll(() => inView(page, "transactions")).toBe(true);
  const before = await page.evaluate(() => window.scrollY);
  expect(before).toBeGreaterThan(300);
  // the link is followed where the reader stands (a Playwright click would first scroll the page up to it)
  await page.evaluate(() => (document.querySelector('[data-testid="sub-draft"]') as HTMLElement).click());
  await expect(page.getByTestId("recap")).toHaveCount(0);
  await page.goBack();
  await expect(page).toHaveURL(/#transactions$/);
  await expect(page.getByTestId("section-transactions")).toBeVisible();
  await expect.poll(() => page.evaluate(() => window.scrollY)).toBeGreaterThan(before - 5);
  await expect.poll(() => inView(page, "transactions")).toBe(true);
  // a link straight to a section opens on it
  await page.goto(`/recap?league=${DYNASTY}&team=12#awards`);
  await expect(page.getByTestId("section-awards")).toBeVisible();
  await expect.poll(() => inView(page, "awards")).toBe(true);
  await expect(page.getByTestId("recap-nav-awards")).toHaveAttribute("aria-current", "location");
  // the strip stays on screen while the page scrolls
  await page.evaluate(() => window.scrollTo(0, document.documentElement.scrollHeight));
  await expect(nav).toBeInViewport();
});

test("Recap: My team narrows the lists; a slow answer never brings back the other league (both directions)", async ({ page }) => {
  const s = await serve(page);
  await page.goto(`/recap?league=${REDRAFT}&team=2`);
  await expect(page.getByTestId("waiver-row")).toHaveCount(3);
  await page.getByTestId("waiver-teams-all").click();
  await expect(page.getByTestId("waiver-row")).toHaveCount(10);
  await page.getByTestId("recap-mine").click();
  await expect(page).toHaveURL(/mine=1/);
  await expect(page.getByTestId("recap-mine")).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByTestId("recap-mine-words")).toContainText("Showing Wire Hawks's rows in each list; the standings stay whole.");
  await expect(page.getByTestId("standing-row")).toHaveCount(10);
  await expect(page.getByTestId("waiver-row")).toHaveCount(1);
  await expect(page.getByTestId("team-mvp-row")).toHaveCount(1);
  await expect(page.getByTestId("pos-row")).toHaveCount(1);
  await expect(page.getByTestId("draft-manager-row")).toHaveCount(1);
  await expect(page.getByTestId("history-row")).toHaveCount(1);
  await expect(page.getByTestId("trade-row")).toHaveCount(1); // Wire Hawks made one of the three trades
  for (const a of await page.getByTestId("superlative").all()) await expect(a).toHaveAttribute("data-you", "true");
  // → the dynasty league, its answer slow: the redraft league's rows are gone at once and the space is held
  s.delay[DYNASTY] = 1500;
  await page.getByTestId("pick-league").selectOption(DYNASTY);
  await expect(page).toHaveURL(new RegExp(`league=${DYNASTY}`));
  await expect(page.getByTestId("loading")).toBeVisible();
  await expect(page.getByTestId("recap")).not.toContainText("Wire Hawks");
  await expect(page.getByTestId("standing-row")).toHaveCount(0);
  // ← and straight back before it answers (the redraft answer is still held by the page): the late dynasty answer is dropped
  await page.getByTestId("pick-league").selectOption(REDRAFT);
  await expect(page.getByTestId("recap")).toHaveAttribute("data-league", REDRAFT);
  await page.waitForTimeout(1900); // the dynasty answer has arrived by now
  await expect(page.getByTestId("recap")).toHaveAttribute("data-league", REDRAFT);
  await expect(page.getByTestId("recap")).toHaveAttribute("data-format", "redraft");
  await expect(page.getByTestId("standing-row")).toHaveCount(10);
  await expect(page.getByTestId("recap-rookies")).toHaveCount(0);
  await expect(page.getByTestId("recap")).not.toContainText("Shake N Bake");
  // → the dynasty league for good: its own format, its own rows, the filter on this league's team or the invitation to pick one
  s.delay[DYNASTY] = 0;
  await page.getByTestId("pick-league").selectOption(DYNASTY);
  await expect(page.getByTestId("recap")).toHaveAttribute("data-league", DYNASTY, { timeout: 10_000 });
  await expect(page.getByTestId("recap")).toHaveAttribute("data-format", "dynasty");
  await expect(page.getByTestId("standing-row")).toHaveCount(12);
  await expect(page.getByTestId("recap-rookies")).toBeVisible();
  await expect(page.getByTestId("recap-draft-returns")).toHaveCount(0);
  await expect(page.getByTestId("recap")).not.toContainText("Wire Hawks");
  if (await page.getByTestId("recap-mine").count()) await expect(page.getByTestId("waiver-row").first()).toBeVisible();
  else await expect(page.getByTestId("recap-no-team")).toBeVisible();
  // the other direction, from a fresh page on the dynasty league with the filter on: the redraft answer is the slow one
  await page.goto(`/recap?league=${DYNASTY}&team=12&mine=1`);
  await expect(page.getByTestId("waiver-row")).toHaveCount(1);
  s.delay[REDRAFT] = 1500;
  await page.getByTestId("pick-league").selectOption(REDRAFT);
  await expect(page.getByTestId("loading")).toBeVisible();
  await expect(page.getByTestId("recap")).not.toContainText("Shake N Bake");
  await expect(page.getByTestId("franchise-row")).toHaveCount(0);
  await page.getByTestId("pick-league").selectOption(DYNASTY);
  await expect(page.getByTestId("recap")).toHaveAttribute("data-league", DYNASTY);
  await page.waitForTimeout(1900);
  await expect(page.getByTestId("recap")).toHaveAttribute("data-league", DYNASTY);
  await expect(page.getByTestId("franchise-row")).toHaveCount(1); // still the dynasty league, still filtered to its team
  await expect(page.getByTestId("recap-draft-returns")).toHaveCount(0);
  await expect(page.getByTestId("recap")).not.toContainText("Wire Hawks");
  s.delay[REDRAFT] = 0;
  await page.getByTestId("pick-league").selectOption(REDRAFT);
  await expect(page.getByTestId("recap")).toHaveAttribute("data-league", REDRAFT, { timeout: 10_000 });
  await expect(page.getByTestId("recap-draft-returns")).toBeVisible();
  await expect(page.getByTestId("recap")).not.toContainText("Shake N Bake");
});

test("Recap: the league view to share carries nothing personal", async ({ page }, info) => {
  const s = await serve(page);
  await page.goto(`/recap?league=${DYNASTY}&team=12&mine=1`);
  await expect(page.getByTestId("recap-story")).toBeVisible();
  await expect(page.locator('[data-testid="recap"] [data-you]').first()).toBeAttached();
  await page.getByTestId("recap-share").click();
  await expect(page).toHaveURL(/view=league/);
  await expect(page).not.toHaveURL(/mine=1/);
  await expect(page.getByTestId("recap")).toHaveAttribute("data-view", "league");
  await expect(page.getByTestId("recap-league-view")).toBeVisible();
  expect(s.calls.at(-1)).toBe(`league=${DYNASTY}`); // no team is sent for the league view
  await expect(page.getByTestId("standing-row")).toHaveCount(12);
  await expect(page.getByTestId("recap-story")).toHaveCount(0);
  await expect(page.getByTestId("recap-mine")).toHaveCount(0);
  await expect(page.locator('[data-testid="recap"] [data-you]')).toHaveCount(0);
  await expect(page.getByTestId("recap")).not.toContainText(/\(you\)|You are |Your season|your /);
  await expect(page.getByTestId("recap-answer")).toContainText("Built from Sleeper");
  await expect(page.getByTestId("waiver-row")).toHaveCount(3);
  await page.getByTestId("waiver-teams-all").click();
  await expect(page.getByTestId("waiver-row")).toHaveCount(12);
  expect(await page.locator('[data-testid="standing-row"] td[title]').evaluateAll((els) => els.map((e) => e.getAttribute("title")).filter(Boolean))).toEqual([]); // no manager account names in the league view
  await capture(page, "dynasty_league_view", info.project.name);
  // the link that is shared opens the same view, whoever opens it
  await page.goto(`/recap?league=${REDRAFT}&view=league`);
  await expect(page.getByTestId("recap")).toHaveAttribute("data-view", "league");
  await expect(page.getByTestId("recap-story")).toHaveCount(0);
  await expect(page.locator('[data-testid="recap"] [data-you]')).toHaveCount(0);
  await capture(page, "redraft_league_view", info.project.name);
  await page.getByTestId("recap-my-view").click();
  await expect(page).not.toHaveURL(/view=league/);
});

test("Recap: what Sleeper did not record is said, never 0; a failed load retries in place", async ({ page }, info) => {
  const s = await serve(page);
  // the Test League: player points without starters, a redraft league
  await page.goto(`/recap?league=${TEST_LEAGUE}&team=3`);
  await expect(page.getByTestId("recap-head")).toContainText("Test League: the 2026 season recap");
  await expect(page.getByTestId("recap-answer")).toContainText("2 weeks scored, the regular season is still going");
  await expect(page.getByTestId("standing-row")).toHaveCount(10);
  await expect(page.locator('[data-testid="standing-row"][data-you]')).toContainText("Team 3");
  await expect(page.getByTestId("recap-starter-points")).toContainText("Points by position, every rostered player");
  await expect(page.getByTestId("starter-points-basis")).toContainText("Sleeper did not record who started");
  await expect(page.getByTestId("mvp-basis")).toContainText("a share of the team's points for cannot be said");
  await expect(page.getByTestId("team-mvp-number").first()).toContainText("share not known");
  await expect(page.getByTestId("recap-mvp")).not.toContainText("%");
  await expect(page.getByTestId("story-pickups")).toContainText(/Not known: Sleeper did not record who started|You made no add/);
  await expect(page.getByTestId("draft-late-unknown")).toHaveText("Not known.");
  await expect(page.getByTestId("draft-by-round")).toContainText("not known");
  await expect(page.getByTestId("draft-pickups")).toContainText("Not known: Sleeper did not record who started.");
  await expect(page.getByTestId("bench-unavailable")).toContainText("Sleeper did not record who started");
  await expect(page.getByTestId("trade-row")).toContainText("De'Von Achane");
  await expect(page.getByTestId("trade-immediate").first()).toContainText("not known (no week has been scored since the deal)");
  await expect(page.getByTestId("recap-rookies")).toHaveCount(0);
  await page.getByTestId("history-all").click();
  await expect(page.getByTestId("history-row")).toHaveCount(10);
  await expect(page.locator('[data-testid="superlative"][data-award="waiver_return"]')).toHaveCount(0); // no lineup, no performance award
  await expect(page.locator('[data-testid="superlative"][data-award="most_active"]')).toHaveCount(1);
  await expect(page.getByTestId("sub-recap")).toBeVisible();
  await noSidewaysScroll(page);
  await capture(page, "test_league", info.project.name);
  // the house dynasty fixture: no player points at all
  await page.goto(`/recap?league=${HOUSE_DYNASTY}&team=12`);
  await expect(page.getByTestId("standing-row")).toHaveCount(12);
  await expect(page.getByTestId("starter-points-unavailable")).toContainText("did not record player points");
  await expect(page.getByTestId("mvp-unavailable")).toContainText("did not record player points");
  await expect(page.getByTestId("pickups-unknown")).toContainText("did not record player points");
  await expect(page.getByTestId("recap-waivers")).toContainText("What the pickups scored is not known");
  await expect(page.getByTestId("trade-row")).toHaveCount(3);
  await expect(page.getByTestId("trades-all")).toHaveText("View all 4");
  await expect(page.locator('[data-testid="trade-row"][data-state="winner"]')).toHaveCount(0);
  await expect(page.getByTestId("trade-immediate").first()).toContainText("not known");
  await expect(page.getByTestId("recap-draft-returns")).toHaveCount(0);
  await expect(page.getByTestId("rookies-unavailable")).toBeVisible();
  await capture(page, "house_dynasty", info.project.name);
  // a failed load: the card holds the space and retries in place
  s.fail = 1;
  await page.goto(`/recap?league=${REDRAFT}&team=2`);
  await expect(page.getByTestId("error-card")).toBeVisible();
  await expect(page.getByTestId("standing-row")).toHaveCount(0);
  await page.getByTestId("error-retry").click();
  await expect(page.getByTestId("standing-row")).toHaveCount(10);
});

// ------------------------------------------------------------------------------------------------ the standalone images
const EXPORTS = ["overview", "performance", "draft", "transactions", "awards", "history"] as const;

/** A PNG's signature and the width and height its header (IHDR) declares. */
function png(path: string): { ok: boolean; width: number; height: number; bytes: number } {
  const b = readFileSync(path);
  return { ok: b.subarray(0, 8).equals(Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a])) && b.subarray(12, 16).toString("latin1") === "IHDR", width: b.readUInt32BE(16), height: b.readUInt32BE(20), bytes: b.length };
}

/** How many rows each section's image must carry, counted again from the recorded answer. */
function expectedRows(d: Answer): Record<(typeof EXPORTS)[number], number> {
  return {
    overview: d.standings.rows.length,
    performance: d.starter_points.rows.length,
    draft: d.league_type === "redraft" ? d.draft_returns.by_manager.length : d.rookie_drafts.franchises.length,
    transactions: (d.trades.rows as Answer[]).reduce((a, t) => a + t.sides.length + 1, 0), // each side, and the trade's result
    awards: d.superlatives.length,
    history: d.history.all_time.length,
  };
}

async function openExport(page: Page, section: string) {
  await page.locator(`[data-testid="export-open"][data-section="${section}"]`).click();
  const dlg = page.locator(`[data-testid="export-dialog"][data-section="${section}"]`);
  await expect(dlg).toBeVisible();
  return dlg;
}

/** Press Download and take the file: every request the page makes from the press on is collected. */
async function downloadOne(page: Page, button: string, to: string) {
  const requests: string[] = [];
  const seen = (r: { method(): string; url(): string }) => requests.push(`${r.method()} ${r.url()}`);
  page.on("request", seen);
  const [dl] = await Promise.all([page.waitForEvent("download"), page.getByTestId(button).click()]);
  await dl.saveAs(to);
  await page.waitForTimeout(400); // anything sent after the file would show here
  page.off("request", seen);
  return { name: dl.suggestedFilename(), requests, url: dl.url() };
}

for (const [format, league, team] of [["redraft", REDRAFT, 2], ["dynasty", DYNASTY, 12]] as const) {
  test(`Recap image, ${format}: every section previews and downloads a legible PNG with every row; the download sends nothing`, async ({ page }, info) => {
    await serve(page);
    const d = recorded(league);
    const want = expectedRows(d);
    await page.goto(`/recap?league=${league}&team=${team}`);
    await expect(page.getByTestId("standing-row").first()).toBeVisible();
    await expect(page.getByTestId("export-open")).toHaveCount(6); // one per section, on its heading
    await expect(page.getByTestId("export-none")).toHaveCount(0);
    for (const section of EXPORTS) {
      const dlg = await openExport(page, section);
      // the preview: the image itself, 1080 wide whatever the screen, never taller than a page
      const canvas = dlg.getByTestId("export-canvas");
      const size = await canvas.evaluate((c: HTMLCanvasElement) => ({ w: c.width, h: c.height, shown: c.getBoundingClientRect().width }));
      expect(size.w).toBe(1080);
      expect(size.h).toBeGreaterThan(400);
      expect(size.h).toBeLessThanOrEqual(1500);
      expect(size.shown).toBeLessThanOrEqual(page.viewportSize()!.width); // scaled to fit a phone
      expect(String(size.h)).toBe(await canvas.getAttribute("data-height"));
      // every row is on some page; nothing is ellipsized (the 45-character team name wraps)
      const pageRows = ((await dlg.getAttribute("data-page-rows")) ?? "").split(",").map(Number);
      expect(Number(await dlg.getAttribute("data-rows")), `${section}: rows`).toBe(want[section]);
      expect(pageRows.reduce((a, b) => a + b, 0)).toBe(want[section]);
      expect(pageRows.length).toBe(Number(await dlg.getAttribute("data-pages")));
      expect(Number(await dlg.getAttribute("data-clipped")), `${section}: ellipsized cells`).toBe(0);
      // something is drawn: the canvas is not one flat colour
      const colours = await canvas.evaluate((c: HTMLCanvasElement) => {
        const px = c.getContext("2d")!.getImageData(0, 0, c.width, c.height).data;
        const set = new Set<number>();
        for (let i = 0; i < px.length; i += 4 * 97) set.add((px[i] << 16) | (px[i + 1] << 8) | px[i + 2]);
        return set.size;
      });
      expect(colours).toBeGreaterThan(8);
      await expect(dlg.getByTestId("export-note")).toContainText("It posts nothing to the league and sends nothing anywhere.");
      await expect(dlg).not.toContainText("(you)");
      await expect(dlg.locator("a, [data-testid*='share']")).toHaveCount(0); // download only: no link out, no share control
      // the download: a PNG of the same size, made in the page — no request of any kind from the press on
      const file = join(SHOTS, `recap_image_${format}_${section}_${info.project.name}.png`);
      const got = await downloadOne(page, "export-download", file);
      expect(got.name).toMatch(new RegExp(`^isaf-recap-recap-${format}-league-2026-[a-z0-9-]+\\.png$`));
      expect(got.url.startsWith("blob:")).toBe(true);
      expect(got.requests.filter((r) => !r.startsWith("GET blob:")), `${section}: requests after Download`).toEqual([]);
      expect(got.requests.filter((r) => !r.startsWith("GET "))).toEqual([]);
      const p = png(file);
      expect(p.ok).toBe(true);
      expect(p.width).toBe(1080);
      expect(p.height).toBe(size.h);
      expect(p.bytes).toBeGreaterThan(20_000);
      await expect(dlg.getByTestId("export-note")).toContainText("Saved 1 image to this device.");
      // on a phone the whole dialog, its Download included, is on the screen
      const box = (await dlg.boundingBox())!;
      const btn = (await dlg.getByTestId("export-download").boundingBox())!;
      expect(box.x).toBeGreaterThanOrEqual(0);
      expect(box.x + box.width).toBeLessThanOrEqual(page.viewportSize()!.width);
      expect(btn.y + btn.height).toBeLessThanOrEqual(page.viewportSize()!.height);
      expect(btn.height).toBeGreaterThanOrEqual(44);
      if (section === "transactions") await page.screenshot({ path: join(SHOTS, `recap_image_dialog_${format}_${info.project.name}.png`) });
      await dlg.getByTestId("export-close").click();
      await expect(dlg).toHaveCount(0);
      await expect(page.locator(`[data-testid="export-open"][data-section="${section}"]`)).toBeFocused(); // back where it was opened
    }
    await noSidewaysScroll(page);
  });
}

test("Recap image: a long section comes as several images with every row; a long team name wraps; the league view's image is the same file", async ({ page }, info) => {
  await serve(page);
  const d = recorded(DYNASTY);
  await page.goto(`/recap?league=${DYNASTY}&team=12&mine=1`); // My team is on: the image is still the whole league
  await expect(page.getByTestId("standing-row").first()).toBeVisible();
  // ---- pagination: eight trades do not fit one page
  let dlg = await openExport(page, "transactions");
  const n = Number(await dlg.getAttribute("data-pages"));
  expect(n).toBeGreaterThan(1);
  const perPage = ((await dlg.getAttribute("data-page-rows")) ?? "").split(",").map(Number);
  expect(perPage.reduce((a, b) => a + b, 0)).toBe((d.trades.rows as Answer[]).reduce((a, t) => a + t.sides.length + 1, 0)); // My team did not narrow it
  expect(perPage.every((r) => r % 3 === 0), "a trade's two sides and its result stay on one page").toBe(true);
  await expect(dlg.getByTestId("export-words")).toContainText(`Every row is on one of the ${n} images.`);
  await expect(dlg.getByTestId("export-page")).toHaveText(`1 of ${n}`);
  await expect(dlg.getByTestId("export-prev")).toBeDisabled();
  const first = await dlg.getByTestId("export-canvas").evaluate((c: HTMLCanvasElement) => c.toDataURL().length);
  await dlg.getByTestId("export-next").click();
  await expect(dlg.getByTestId("export-page")).toHaveText(`2 of ${n}`);
  await expect(dlg.getByTestId("export-canvas")).toHaveAttribute("data-page", "1");
  expect(await dlg.getByTestId("export-canvas").evaluate((c: HTMLCanvasElement) => c.toDataURL().length)).not.toBe(first);
  await expect(dlg.getByTestId("export-download")).toHaveText("Download image 2");
  // Download all: one file per page, named "k of n", nothing sent
  const requests: string[] = [];
  page.on("request", (r) => requests.push(`${r.method()} ${r.url()}`));
  const names: string[] = [];
  const all = new Promise<void>((resolve) => {
    page.on("download", async (dl) => {
      const f = join(SHOTS, `recap_image_pages_${names.length + 1}_${info.project.name}.png`);
      names.push(dl.suggestedFilename());
      await dl.saveAs(f);
      expect(png(f).width).toBe(1080);
      if (names.length === n) resolve();
    });
  });
  await dlg.getByTestId("export-download-all").click();
  await all;
  expect(names.sort()).toEqual(Array.from({ length: n }, (_, i) => `isaf-recap-recap-dynasty-league-2026-trade-results-${i + 1}of${n}.png`));
  await expect(dlg.getByTestId("export-note")).toContainText(`Saved ${n} images to this device.`);
  expect(requests.filter((r) => !r.startsWith("GET blob:"))).toEqual([]);
  page.removeAllListeners("download");
  await dlg.getByTestId("export-close").click();
  // ---- the same image from my view and from the league view: nothing personal is in it
  const mine = join(SHOTS, `recap_image_mine_${info.project.name}.png`);
  const shared = join(SHOTS, `recap_image_league_view_${info.project.name}.png`);
  dlg = await openExport(page, "overview");
  await downloadOne(page, "export-download", mine);
  await dlg.getByTestId("export-close").click();
  await page.goto(`/recap?league=${DYNASTY}&view=league`);
  await expect(page.getByTestId("recap")).toHaveAttribute("data-view", "league");
  dlg = await openExport(page, "overview");
  await downloadOne(page, "export-download", shared);
  expect(readFileSync(mine).equals(readFileSync(shared)), "the image does not change with the viewer").toBe(true);
  await dlg.getByTestId("export-close").click();
  // ---- long names: the redraft league's 45-character team wraps and stays whole
  await page.goto(`/recap?league=${REDRAFT}`);
  dlg = await openExport(page, "overview");
  expect(Number(await dlg.getAttribute("data-wrapped"))).toBeGreaterThanOrEqual(1);
  expect(Number(await dlg.getAttribute("data-clipped"))).toBe(0);
  await dlg.getByTestId("export-close").click();
  // … and a name that no wrapping can hold is ellipsized, counted, and the table keeps its width
  const monster = "Supercalifragilisticexpialidocious".repeat(4);
  await page.route(/\/api\/recap\?/, (route) => {
    const x = recorded(REDRAFT);
    Object.assign(x, { you: null, story: null, roster_id: null, league_name: `The ${"Very ".repeat(30)}Long League Name` });
    x.standings.rows[0].team_name = monster;
    return route.fulfill({ status: 200, contentType: "application/json", headers: { "Cache-Control": "no-store" }, body: JSON.stringify(x) });
  });
  await page.goto(`/recap?league=${REDRAFT}&view=league`);
  dlg = await openExport(page, "overview");
  expect(Number(await dlg.getAttribute("data-clipped"))).toBe(1);
  const c = await dlg.getByTestId("export-canvas").evaluate((el: HTMLCanvasElement) => ({ w: el.width, h: el.height }));
  expect(c.w).toBe(1080);
  expect(c.h).toBeLessThanOrEqual(1500);
  await downloadOne(page, "export-download", join(SHOTS, `recap_image_long_names_${info.project.name}.png`));
  await noSidewaysScroll(page);
});

test("Recap image: a section with nothing to draw offers no image and says why", async ({ page }) => {
  await serve(page);
  // the house dynasty fixture: Sleeper carried no player points, and no rookie draft could be graded
  await page.goto(`/recap?league=${HOUSE_DYNASTY}&team=12`);
  await expect(page.getByTestId("standing-row").first()).toBeVisible();
  await expect(page.locator('[data-testid="export-none"][data-section="performance"]')).toHaveText("No image: Sleeper carried no player points for these weeks, so there are no points by position.");
  await expect(page.locator('[data-testid="export-none"][data-section="draft"]')).toContainText("No image: ");
  await expect(page.locator('[data-testid="export-open"][data-section="performance"]')).toHaveCount(0);
  await expect(page.locator('[data-testid="export-open"][data-section="draft"]')).toHaveCount(0);
  for (const s of ["overview", "transactions", "awards", "history"]) await expect(page.locator(`[data-testid="export-open"][data-section="${s}"]`)).toHaveCount(1);
  await noSidewaysScroll(page);
});

test("Recap: a real zero is shown as zero with the next thing to do, and has no image", async ({ page }) => {
  await serve(page);
  await page.route(/\/api\/recap\?/, (route) => {
    const x = recorded(REDRAFT);
    Object.assign(x, { you: null, story: null, roster_id: null });
    x.trades = { ...x.trades, available: false, rows: [], n: 0, n_open: 0, n_complete: 0, by_team: [], words: "No trade this season." };
    x.waivers = { ...x.waivers, available: false, rows: [], pickups: [], moves: 0, words: "No waiver claim or free-agent add this season." };
    return route.fulfill({ status: 200, contentType: "application/json", headers: { "Cache-Control": "no-store" }, body: JSON.stringify(x) });
  });
  await page.goto(`/recap?league=${REDRAFT}`);
  await expect(page.getByTestId("tile-trades").getByTestId("stat-value")).toHaveText("0");
  await expect(page.getByTestId("trades-words")).toContainText("No trade this season.");
  await expect(page.getByTestId("trades-zero").locator("a")).toHaveAttribute("href", `/trades?league=${REDRAFT}`);
  await expect(page.getByTestId("waivers-words")).toContainText("No waiver claim or free-agent add this season.");
  await expect(page.getByTestId("waivers-zero").locator("a")).toHaveAttribute("href", `/waivers?league=${REDRAFT}`);
  await expect(page.getByTestId("draft-pickups-zero").locator("a")).toHaveAttribute("href", `/waivers?league=${REDRAFT}`);
  await expect(page.locator('[data-testid="export-none"][data-section="transactions"]')).toHaveText("No image: no trade was made this season.");
  await expect(page.locator('[data-testid="export-open"][data-section="transactions"]')).toHaveCount(0);
  await expect(page.getByTestId("export-open")).toHaveCount(5);
  await noSidewaysScroll(page);
});
