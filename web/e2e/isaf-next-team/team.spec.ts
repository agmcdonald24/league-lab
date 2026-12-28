// UX-1 (docs/UX_OVERHAUL.md § My Team, § The player card), the redesign's Team screen on fixtures: the groups each league
// has, the row's two actions, the preview in place, Back to the row, the one verdict by urgency, every state of the week,
// and the card's matchup action under the film. The panels a link opens are other specs' concern.
//   npm run build && npx playwright test -c playwright.fixtures.config.ts e2e/isaf-next-team
import { expect, test, type Page } from "@playwright/test";
import { mkdirSync } from "node:fs";
import { join } from "node:path";
import { DYNASTY } from "../fixtures";
import { home, serve, sideways, type Served } from "./data";

const SHOTS = process.env.SHOTS_DIR ?? join(import.meta.dirname, "..", ".out");
mkdirSync(SHOTS, { recursive: true });
const JC = "00-0041496"; // Jonah Coleman, a starting back
const verdict = (page: Page) => page.getByTestId("verdict");
const row = (page: Page, id: string) => page.locator(`[data-testid="roster-row"][data-id="${id}"]`);
const param = (page: Page, k: string) => new URL(page.url()).searchParams.get(k);
const rosterRow = (s: Served, name: string) => s.team.roster.find((r: { player_name: string }) => r.player_name === name);

test.describe.configure({ timeout: 60_000 });

test("each league has only its own groups: taxi, IR and picks in the dynasty, none in the redraft", async ({ page, context }) => {
  const s = await serve(context, "dyn_prekickoff");
  await page.goto(home(s));
  await expect(page.getByTestId("roster-row")).toHaveCount(8);
  await expect(page.getByTestId("roster-tabs").getByRole("button")).toHaveText(["Starters", "Bench", "IR", "Taxi", "Picks"]);
  await expect(page.locator('[data-slot="SF"]')).toHaveCount(1);
  await page.getByTestId("group-taxi").click();
  await expect(page.getByTestId("roster-row")).toHaveCount(1);
  expect(param(page, "group")).toBe("taxi");
  await page.getByTestId("group-picks").click();
  await expect(page.getByTestId("picks-year").first()).toBeVisible();
  await expect(page.getByTestId("pick").filter({ hasText: /From / }).first()).toBeVisible();
  await page.reload();
  await expect(page.getByTestId("group-picks")).toHaveAttribute("aria-pressed", "true");
});

test("the redraft league: no taxi, no picks, and an address that asks for them shows the starters", async ({ page, context }) => {
  const s = await serve(context, "los_regular");
  await page.goto(home(s, "&group=picks", "/team"));
  await expect(page.getByTestId("roster-row").first()).toBeVisible();
  await expect(page.getByTestId("group-starters")).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByTestId("group-taxi")).toHaveCount(0);
  await expect(page.getByTestId("group-picks")).toHaveCount(0);
});

test("the first screen at 390 x 844 holds the first starter and the first back's action", async ({ page, context, isMobile }) => {
  test.skip(!isMobile, "a phone's screen");
  const s = await serve(context, "dyn_prekickoff");
  await page.goto(home(s));
  const bar = (await page.getByTestId("tabs").boundingBox())!.y;
  for (const l of [page.getByTestId("roster-row").first(), page.locator('[data-pos="RB"]').first().getByTestId("row-panel")]) {
    await expect(l).toBeVisible();
    const b = (await l.boundingBox())!;
    expect(b.y + b.height).toBeLessThanOrEqual(bar);
  }
  await page.screenshot({ path: join(SHOTS, "team-390.png") });
});

test("a row's own number, its game and its links: backs to the trenches, receivers to the corners, nobody on a bye", async ({ page, context }) => {
  const s = await serve(context, "dyn_prekickoff", (x) => {
    x.week.win = { ...x.week.win, points_in: { [rosterRow(x, "Bo Nix").sleeper_id]: 0 } };
    x.slate!.games = x.slate!.games.filter((g) => g.home !== "SF" && g.away !== "SF"); // Kittle's bye
  });
  await page.goto(home(s));
  const back = row(page, JC).getByTestId("row-panel");
  await expect(back).toHaveText("Trenches");
  const u = new URL((await back.getAttribute("href"))!, "http://x");
  expect(Object.fromEntries(["panel", "offense", "tw", "tg", "tb", "league", "team"].map((k) => [k, u.searchParams.get(k)]))).toEqual({
    panel: "trenches", offense: "DEN", tw: "15", tg: "2026_15_DEN_LV", tb: JC, league: DYNASTY, team: "12",
  });
  const wr = page.locator('[data-pos="WR"]').first();
  const c = new URL((await wr.getByTestId("row-panel").getAttribute("href"))!, "http://x");
  expect(c.searchParams.get("panel")).toBe("coverage");
  expect(c.searchParams.get("wr")).toBe(await wr.getAttribute("data-id"));
  // points once his game is in, a real 0 included; everyone else is a projection and says so
  await expect(page.getByTestId("row-number").first()).toHaveText(/0\.0\s*pts/);
  await expect(row(page, JC).getByTestId("row-number")).toHaveText(/15\.2\s*proj/);
  const te = page.locator('[data-pos="TE"]').filter({ hasText: "Kittle" });
  if (await te.count()) {
    await expect(te.getByTestId("row-game")).toHaveText("SF · Bye");
    await expect(te.getByTestId("row-number")).toHaveAttribute("data-kind", "none");
  }
});

test("a desktop: a row changes the preview in place; the player card takes its place and gives it back", async ({ page, context, isMobile }) => {
  test.skip(isMobile, "from 1024 px");
  const s = await serve(context, "los_no_moves");
  await page.goto(home(s));
  const pv = page.getByTestId("preview");
  await expect(pv).toBeVisible();
  const first = await pv.getAttribute("data-gsis");
  const next = page.locator('[data-pos="RB"]').nth(1);
  const id = (await next.getAttribute("data-id"))!;
  expect(id).not.toBe(first);
  const url = page.url();
  await next.getByTestId("row-open").click();
  await expect(pv).toHaveAttribute("data-gsis", id);
  await expect(next).toHaveClass(/\bon\b/);
  expect(page.url()).toBe(url);
  await expect(pv.getByTestId("preview-panel")).toHaveAttribute("href", new RegExp(`tb=${id}`));
  await page.screenshot({ path: join(SHOTS, "team-desktop.png") });
  await pv.getByTestId("preview-card").click();
  await expect(page.getByTestId("pane")).toBeVisible();
  await expect(pv).toHaveCount(0);
  await expect(next).toHaveClass(/\bon\b/);
  await page.goBack();
  await expect(pv).toHaveAttribute("data-gsis", id);
});

test("a phone: the row opens the player card, the link beside it goes straight to the matchup", async ({ page, context, isMobile }) => {
  test.skip(!isMobile, "a phone");
  const s = await serve(context, "dyn_prekickoff");
  await page.goto(home(s));
  await row(page, JC).getByTestId("row-open").click();
  await expect(page.getByTestId("pane")).toBeVisible();
  expect(param(page, "pane")).toBe(JC);
  await page.goBack();
  await expect(page.getByTestId("pane")).toHaveCount(0);
  await expect(page.getByTestId("preview")).toHaveCount(0);
  await row(page, JC).getByTestId("row-panel").click();
  await expect(page).toHaveURL(/\/matchups\?.*panel=trenches/);
});

test("Back from a matchup: the same group, the same scroll, the focus on the link that was taken", async ({ page, context }) => {
  const s = await serve(context, "dyn_prekickoff");
  await page.goto(home(s, "&group=bench"));
  const link = page.getByTestId("row-panel").last();
  await link.scrollIntoViewIfNeeded();
  const entry = await link.getAttribute("data-trenches-entry");
  const y = await page.evaluate(() => window.scrollY);
  await link.click();
  await expect(page.getByTestId("next-matchups")).toBeVisible();
  await page.goBack();
  await expect(page.getByTestId("group-bench")).toHaveAttribute("aria-pressed", "true");
  await expect.poll(() => page.evaluate(() => document.activeElement?.getAttribute("data-trenches-entry"))).toBe(entry);
  expect(Math.abs((await page.evaluate(() => window.scrollY)) - y)).toBeLessThanOrEqual(2);
});

// ---------------------------------------------------------------------------------------------------------- one verdict
test("the verdict, by urgency: open slot, out, a designation, an improvement, set", async ({ page, context }) => {
  const s = await serve(context, "dyn_prekickoff");
  const starters = () => s.team.roster.filter((r: { submitted: boolean }) => r.submitted);
  const see = async (kind: string, title: string | RegExp) => {
    await page.goto(home(s));
    await expect(verdict(page)).toHaveAttribute("data-kind", kind);
    await expect(page.getByTestId("verdict-title")).toHaveText(title);
    await expect(page.getByTestId("verdict")).toHaveCount(1);
  };
  const clear = () => starters().forEach((r: Record<string, unknown>) => Object.assign(r, { report_status: null, availability: null }));
  clear();
  await see("improve", "2 lineup changes to make");
  await expect(page.getByTestId("verdict-words")).toContainText("About 2.4 more projected points.");
  await page.getByTestId("verdict-why").click();
  await expect(page.getByTestId("why").getByTestId("decision-row")).toHaveCount(2);
  const st = rosterRow(s, "Amon-Ra St. Brown");
  Object.assign(st, { report_status: "Questionable", availability: { status: "Questionable", why: "Questionable (ribs)", sits: false } });
  await see("check", "Check Amon-Ra St. Brown before kickoff");
  const te = rosterRow(s, "George Kittle");
  Object.assign(te, { is_locked: false, report_status: "Out", availability: { status: "Out", why: "Out (foot)", sits: true } });
  await see("out", "George Kittle is out");
  Object.assign(te, { is_locked: true }); // his game started: nothing to do about him
  await see("check", /Amon-Ra/);
  // nobody in a slot in Sleeper, and the suggestion for it
  const bryant = rosterRow(s, "Pat Bryant");
  Object.assign(bryant, { submitted: false, submitted_slot: null, submitted_index: null });
  s.week.recommended.rows.find((r: { slot: string }) => r.slot === "WR2").now_in = { name: null, key: null };
  await see("open", "WR is open");
  await expect(page.getByTestId("verdict-words")).toContainText("Start Parker Washington there.");
  await expect(page.locator('[data-id="open:WR2"]')).toContainText("Open slot");
});

test("a shuffle of the same starters is a set lineup", async ({ page, context }) => {
  const s = await serve(context, "los_no_moves", (x) => {
    const w = x.week.recommended.rows.filter((r: { position: string }) => r.position === "WR").slice(0, 2);
    w[0].now_in = { name: w[1].player_name, key: w[1].key };
    w[1].now_in = { name: w[0].player_name, key: w[0].key };
    x.week.recommended.changes = 2;
    x.team.roster.forEach((r: Record<string, unknown>) => Object.assign(r, { report_status: null, availability: null }));
  });
  await page.goto(home(s));
  await expect(page.getByTestId("verdict-title")).toHaveText("Lineup set");
});

test("the week's states: what the score is called, and what is said about the lineup", async ({ page, context }) => {
  const s = await serve(context, "dyn_prekickoff");
  await page.goto(home(s));
  await expect(page.getByTestId("score-cap")).toHaveText("Projected");
  const at = async (name: string) => {
    const x = await serve(context, name);
    await page.goto(home(x));
    await expect(page.getByTestId("team-score")).toBeVisible();
    await expect(page.getByTestId("roster").getByTestId("roster-row").first()).toBeVisible();
    // the hindsight lineup lives in League, never here
    await expect(page.getByText(/best possible|perfect lineup|hindsight/i)).toHaveCount(0);
    expect(await sideways(page)).toBeLessThanOrEqual(0);
  };
  await at("dyn_playoff");
  await expect(page.getByTestId("score-cap")).toHaveText("Projected finish");
  await expect(page.getByTestId("score-chance")).toContainText("Live");
  await at("dyn_final");
  await expect(page.getByTestId("score-cap")).toHaveText("Final");
  await expect(page.getByTestId("verdict-title")).toHaveText(/^You (won|lost) by \d+\.\d\d$/);
  await expect(page.getByTestId("score-chance")).not.toContainText("%");
  await at("dyn_bye");
  await expect(page.getByTestId("verdict-title")).toHaveText("You're on a bye");
  await at("dyn_nomatch");
  await expect(page.getByTestId("no-game")).toContainText("opponent isn't available yet");
  await at("dyn_no_odds");
  await expect(page.getByTestId("no-chance")).toBeVisible();
  await at("los_consolation");
  await expect(page.getByTestId("team-eyebrow")).toHaveText(/Consolation/);
  await at("dyn_no_proposal");
  await expect(verdict(page)).toHaveAttribute("data-kind", "unknown");
  await at("los_no_moves_unknown");
  await expect(page.getByTestId("suggested-note")).toBeVisible();
  await expect(page.getByTestId("verdict-title")).toHaveText("We can't see your lineup");
});

test("between seasons: no score, the notice instead, and the roster and picks still there", async ({ page, context }) => {
  const s = await serve(context, "dyn_offseason");
  await page.goto(home(s));
  await expect(page.getByTestId("verdict-title")).toHaveText("Offseason");
  await expect(page.getByTestId("verdict-words")).toContainText("lineups open in September");
  await expect(page.getByTestId("score-mine")).toHaveCount(0);
  await expect(page.getByTestId("roster-row").first()).toBeVisible();
  await expect(page.getByTestId("row-number").first()).toHaveText("—");
  await expect(page.getByTestId("group-picks")).toBeVisible();
  await page.screenshot({ path: join(SHOTS, `team-offseason-${test.info().project.name}.png`) });
});

test("one answer failing leaves the rest: the week's error has a retry and the roster stays", async ({ page, context }) => {
  const s = await serve(context, "dyn_prekickoff", (x) => (x.slate = null));
  let fail = true;
  await context.route(/\/api\/my-week\?/, (r) => (fail ? r.fulfill({ status: 500, contentType: "application/json", body: '{"error":"broken"}' }) : r.fallback()));
  await page.goto(home(s));
  await expect(page.getByTestId("roster-row").first()).toBeVisible();
  await expect(row(page, JC).getByTestId("row-panel")).toHaveAttribute("href", /offense=DEN/); // the week's games unknown: his link still works
  await expect(page.getByTestId("row-game").filter({ hasText: "Bye" })).toHaveCount(0); // and nobody is on a bye by guess
  fail = false;
  await page.getByRole("button", { name: /try again/i }).first().click();
  await expect(page.getByTestId("team-score")).toBeVisible();
});

test("another manager's roster keeps the classic screen", async ({ page, context }) => {
  const s = await serve(context, "dyn_prekickoff");
  await page.goto(home(s, "&roster=8", "/team"));
  await expect(page.getByTestId("next-team")).toHaveCount(0);
  await expect(page.locator("main")).toBeVisible();
});

test("long names at 320 px: nothing wider than the screen, every action a full target", async ({ page, context, isMobile }) => {
  test.skip(!isMobile, "a small phone");
  await page.setViewportSize({ width: 320, height: 700 });
  const s = await serve(context, "dyn_long_names", (x) => (rosterRow(x, "Jonah Coleman").player_name = "Christopher Featherstonehaugh-Wellington III"));
  await page.goto(home(s));
  await expect(page.getByTestId("roster-row")).toHaveCount(8);
  expect(await sideways(page)).toBeLessThanOrEqual(0);
  for (const a of await page.getByTestId("row-panel").all()) expect((await a.boundingBox())!.height).toBeGreaterThanOrEqual(44);
  await page.screenshot({ path: join(SHOTS, "team-320.png"), fullPage: true });
  const spill = await page.getByTestId("next-team").evaluate((m) => [...m.querySelectorAll("p,a,button,span")].filter((e) => e.getClientRects().length && !e.closest(".sr-only,[data-testid=roster-tabs]") && e.getBoundingClientRect().right > window.innerWidth).map((e) => e.outerHTML.slice(0, 160)));
  expect(spill).toEqual([]);
});

// --------------------------------------------------------------------------------------------------- the player's card
test("the card: film first, then his matchup, said once; Back returns to the same card", async ({ page, context }) => {
  const s = await serve(context, "dyn_prekickoff");
  await page.goto(home(s, `&pane=${JC}&from=lineup`));
  const card = page.getByTestId("pane").getByTestId("pane-card");
  const act = card.getByTestId("card-panel");
  await expect(act).toHaveText(/In the Trenches · DEN vs /);
  const y = async (id: string) => (await card.getByTestId(id).boundingBox())!.y;
  expect(await y("pane-lead")).toBeLessThan(await y("card-panel"));
  expect(await y("card-panel")).toBeLessThan(await y("card-call"));
  await expect(card.getByTestId("pane-followups-trenches-link")).toHaveCount(0);
  await act.click();
  await expect(page).toHaveURL(new RegExp(`/matchups\\?.*tb=${JC}`));
  await page.goBack();
  await expect.poll(() => page.evaluate(() => document.activeElement?.getAttribute("data-trenches-entry"))).toBe(`card:${JC}:trenches`);
  expect(param(page, "pane")).toBe(JC);
});

test("a receiver's card goes to his corners", async ({ page, context }) => {
  const s = await serve(context, "dyn_prekickoff");
  await page.goto(home(s, "&pane=00-0038606&from=lineup")); // Parker Washington
  const act = page.getByTestId("pane-card").getByTestId("card-panel");
  await expect(act).toHaveText(/WR vs CB · JAX vs /);
  await expect(act).toHaveAttribute("href", /panel=coverage.*wr=00-0038606/);
});

test("on the classic design the card and the home screen are the classic ones", async ({ page, context }) => {
  const s = await serve(context, "dyn_prekickoff");
  await context.addInitScript(() => localStorage.setItem("ll.ui2", "classic"));
  await page.goto(home(s, `&pane=${JC}&from=lineup`));
  await expect(page.getByTestId("pane-card")).toBeVisible();
  await expect(page.getByTestId("card-panel")).toHaveCount(0);
  await expect(page.getByTestId("my-week")).toHaveCount(1);
});
