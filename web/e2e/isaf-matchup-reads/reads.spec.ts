// MR-1 (docs/MATCHUP_READS.md): the first screen of In the Trenches and WR vs CB answers "what matters, does it change my
// decision, what should I check". Made-up weeks (../isaf-trenches/slate, ../isaf-next-coverage/week) and a made-up card.
import { expect, test, type BrowserContext, type Page } from "@playwright/test";
import type { BoardRow, CardDecision, CardEvidence, GameVenue, PlayerCard, TrGame } from "../../src/lib/api";
import { DYNASTY, serveFixtures } from "../fixtures";
import { lowOnWhite } from "../isaf-home-field/contrast";
import { board, CHART, FEW, LEAN, mine as myCbs, ONE, OUTCB, ROWS, SPLIT } from "../isaf-next-coverage/week";
import { game, LEAD, mine, slate } from "../isaf-trenches/slate";

const ME = `league=${DYNASTY}&team=12`;
const PUBLIC = "league=ref:half";
const RB = "view=everyone&bpos=RB&panel=trenches&tw=16";
const WR = "view=everyone&bpos=WR&panel=coverage";
const DEN = `${RB}&tg=2026_16_DEN_KC&offense=DEN`;
const KC = `${RB}&tg=2026_16_DEN_KC&offense=KC`;

type Row = CardEvidence["rows"][number];
const r = (metric: string, label: string, earlier: number, recent: number, flag = false, unit: Row["unit"] = "per_game"): Row => ({ metric, label, unit, earlier, recent, flag });
const rows = (...x: Row[]): CardEvidence => ({ through_week: 15, games_earlier: 9, games_recent: 2, weeks_recent: [14, 15], rows: x, headline: null, takeaway: null, stale: false, link: null });
const STEADY: CardEvidence = { ...rows(r("carries", "Carries", 14.2, 14.5), r("targets", "Targets", 3.1, 2.9)), takeaway: "ISAF projects 14 carries, about his usual." };
const FLAGGED: CardEvidence = { ...rows(r("targets", "Targets", 5.7, 9, true), r("snap_share", "Snap share", 0.71, 0.74, false, "pct")), headline: "More targets", takeaway: "ISAF projects 6.6 targets, below his two-game average." };
const NOBODY: CardDecision = { state: "open", ownership: "none", call: null };
const KEEP: CardDecision = {
  state: "open", ownership: "mine", sleeper: { known: true, slot: "FLEX", words: "Sleeper · FLEX" }, call: { kind: "keep", slot: "FLEX", headline: "Keep him at FLEX", reason: "He is your best eligible option." },
  alternative: { status: "found", player: { gsis_id: "00-0099999", name: "Alt Backup", proj: 9.1 }, slot: "FLEX" },
}; // prettier-ignore
const ALONE: CardDecision = { ...KEEP, alternative: { status: "none", player: null, slot: null } };
const LOCKED: CardDecision = { ...KEEP, state: "locked", call: { kind: "locked", slot: "FLEX", headline: "Locked at FLEX", reason: null }, alternative: null };

function card(gsis: string, opponent: string, o: { decision?: CardDecision; evidence?: CardEvidence | null; week?: number; locked?: boolean; p25?: number | null; name?: string } = {}): PlayerCard {
  const week = o.week ?? 16;
  return {
    gsis_id: gsis, player_name: o.name ?? "Den Fakeback", position: "RB", team: "DEN", header: "", league_id: "x", league_name: "x", season: 2026, week, rostered_by_roster_id: null, is_free_agent: true, injury_status: null,
    locked: !!o.locked, proj_points: 14.2, sections: {}, howto: "",
    game: { week, opponent, home: false, state: "pre" }, forecast: { proj: 14.2, p25: o.p25 === undefined ? 8.4 : o.p25, p75: 19.6, pregame: false, season_ppg: 13 },
    decision: o.decision ?? NOBODY, evidence: o.evidence === undefined ? STEADY : o.evidence,
  } as PlayerCard; // prettier-ignore
}
interface Opts {
  card?: (gsis: string) => PlayerCard | null;
  bad?: Set<string>; // "card", "line": 500 while in here
  slow?: { card?: number };
  row?: (x: BoardRow) => BoardRow;
  edit?: (g: TrGame) => TrGame;
  venue?: GameVenue;
}
async function api(context: BrowserContext, o: Opts = {}) {
  await context.addInitScript(() => localStorage.setItem("ll.ui2", "next"));
  await context.route(/^https?:\/\/(?!localhost)/, (x) => x.abort());
  await serveFixtures(context);
  await context.route(/\/api\/(matchups\/|player\/[^/?]+\?)/, async (x) => {
    const u = new URL(x.request().url());
    const json = (status: number, body: unknown) => x.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    if (u.pathname.startsWith("/api/player/")) {
      const gsis = decodeURIComponent(u.pathname.split("/")[3]);
      if (o.slow?.card) await new Promise((ok) => setTimeout(ok, o.slow!.card));
      if (o.bad?.has("card")) return json(500, { error: "broken" });
      const opp = ROWS.find((y) => y.gsis_id === gsis)?.opponent ?? slate(16).rows.find((y) => y.back_ids?.includes(gsis) || y.backs.some((b) => b.gsis_id === gsis))?.defense ?? "KC";
      return json(200, o.card?.(gsis) ?? card(gsis, opp));
    }
    if (u.pathname.includes("/evidence/")) return json(404, { error: "not in this test" });
    if (u.pathname.endsWith("/board")) {
      const b = board(u.searchParams);
      return json(200, { ...b, rows: o.row ? b.rows.map(o.row) : b.rows, games: b.games.map((g) => ({ ...g, venue: o.venue ?? null })) });
    }
    if (u.pathname.endsWith("/cb")) return json(200, myCbs(u.searchParams.get("league")!, { [LEAN]: "starter" }));
    if (u.pathname.endsWith("/trenches")) return json(200, slate(Number(u.searchParams.get("week") ?? 16)));
    if (u.pathname.endsWith("/trenches/mine")) return json(200, mine(u.searchParams.get("league")!, "12", [{ gsis_id: LEAD, slot: "starter" }]));
    if (o.bad?.has("line")) return json(500, { error: "broken" });
    const gid = decodeURIComponent(u.pathname.split("/").pop()!);
    const g = game(Number(gid.split("_")[1]), gid, u.searchParams.get("offense") ?? "");
    return g ? json(200, o.edit ? o.edit(g) : g) : json(404, { error: "no such game" });
  });
}
const T = (page: Page, t: string) => page.getByTestId(t);
async function open(page: Page, qs: string) {
  await page.goto(`/matchups?${qs}`);
  await expect(T(page, "take-title")).toBeVisible({ timeout: 30_000 });
}
const noSideways = async (page: Page) => expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(0);

test.describe("lib/next/matchupRead (pure)", () => {
  test.beforeEach(({ isMobile }) => test.skip(isMobile, "once is enough"));
  const load = () => {
    (globalThis as { __LL_GA__?: string }).__LL_GA__ = "off"; // vite's build-time switch, read by a module it imports
    return import("../../src/lib/next/matchupRead");
  };

  test("usage: a flagged change leads, a change with no row is still said, and nothing unflagged is called one", async () => {
    const m = await load();
    expect(m.usageRead("Den Fakeback", STEADY, "RB").title).toBe("Fakeback’s role has held steady.");
    expect(m.usageRead("Wes Leaner", FLAGGED, "WR")).toMatchObject({ title: "Leaner is seeing more targets.", limit: "Two games are a short sample." });
    const beyond = { ...rows(r("carries", "Carries", 15, 15)), beyond: r("snap_share", "Snap share", 0.67, 0.53, true, "pct") };
    expect(m.usageRead("Den Fakeback", beyond, "RB")).toMatchObject({ title: "Fakeback is on the field less.", body: expect.stringContaining("53% of snaps, from 67%") });
    // neither a headline nor a takeaway (an older server): something may have moved, so never "steady"
    expect(m.usageRead("Den Fakeback", rows(r("carries", "Carries", 15, 15)), "RB").title).toBe("Fakeback’s recent usage, side by side.");
    expect(m.usageRead("Den Fakeback", { ...STEADY, stale: true }, "RB").title).toBe("Fakeback has not played since week 15.");
    expect(m.usageRead("Den Fakeback", null, "RB").title).toContain("not enough games");
  });
  test("only what was known at kickoff: this week's own game is never in the comparison", async () => {
    const m = await load();
    expect(m.usageOf(card("a", "KC"), 16)).not.toBeNull();
    expect(m.usageOf(card("a", "KC"), 15)).toBeNull();
    expect(m.cardFits(card("a", "KC"), { season: 2026, week: 15, opponent: "KC" })).toBe(false);
    expect(m.cardFits(card("a", "KC"), { season: 2026, week: 16, opponent: "LV" })).toBe(false);
  });
  test("the line: same, changed with names and spots, and not settled; never better or worse", async () => {
    const m = await load();
    expect(m.lineRead(game(16, "2026_16_DEN_KC", "KC")!)).toMatchObject({ kind: "same", men: [] });
    const den = m.lineRead(game(16, "2026_16_DEN_KC", "DEN")!);
    expect(den.title).toBe("A new right tackle for the Broncos.");
    expect(den.body).toContain("Den Testwell (RT, out, foot)");
    expect(den.body).toContain("Den Newmock is new at right tackle.");
    expect(den.men).toHaveLength(5);
    expect(m.lineRead(game(16, "2026_16_BUF_MIA", "BUF")!)).toMatchObject({ kind: "unknown", men: [] });
    const guards = structuredClone(game(16, "2026_16_DEN_KC", "KC")!);
    for (const i of [1, 3]) guards.line.projected[i].change = "new";
    expect(m.lineRead(guards).title).toBe("Both guard spots change.");
  });
  test("the run defense: both directions said when they disagree, no comparison on a few runs, nothing when missing", async () => {
    const m = await load();
    const g = structuredClone(game(16, "2026_16_DEN_KC", "DEN")!);
    // 22 % stopped (NFL 18 %), 40 % successful (42 %): the made-up week's own numbers
    expect(m.runRead(g)!.title).toMatch(/^The Chiefs stop more runs|^The Chiefs/);
    g.run.defense!.success_n = 75;
    expect(m.runRead(g)!.title).toBe("The Chiefs allow successful runs but also create stops.");
    Object.assign(g.run.offense!, { attempts: 160, yards_known: 160, stuff_n: 10 });
    expect(m.runRead(g)!.words).toContain("so the two sides disagree");
    Object.assign(g.run.defense!, { yards_known: 20, epa_known: 20, stuff_n: 9, success_n: 2 });
    expect(m.runRead(g)).toMatchObject({ title: "Only 20 runs against the Chiefs so far.", words: expect.stringContaining("Too few to compare.") });
    expect(m.runRead(game(16, "2026_16_LA_SEA", "LA")!)).toBeNull();
  });
  test("the corners: two keep two ranks; an unranked one has no number; an absence is an absence", async () => {
    const m = await load();
    const of = (x: string) => m.coverRead(ROWS.find((y) => y.gsis_id === x)!);
    expect(of(SPLIT).corners.map((c) => c.rank)).toEqual([74, null]);
    expect(of(SPLIT).title).toMatch(/^Two corners could see Split/);
    expect(of(LEAN).corners).toHaveLength(1);
    expect([of(OUTCB).title, of(FEW).title, of(CHART).title]).toEqual(["The listed corner is out.", "Too few targets to tell his side.", "No depth chart for this game yet."]);
    expect(m.allowedRead(null, "WR")).toBeNull();
    expect(m.allowedRead(ROWS[0].matchup_evidence, "WR")).toBeNull(); // a rank it does not have is not made up
  });
  test("the next step: a real alternative, none, locked, over, someone else's", async () => {
    const m = await load();
    expect(m.stepOf(KEEP, "a", "RB", "open").step).toMatchObject({ kind: "compare", label: "Compare with Backup", href: "/compare?mode=start&a=a&b=00-0099999" });
    expect(m.stepOf(ALONE, "a", "RB", "open")).toMatchObject({ step: { kind: "usage" }, none: "No eligible swap on your roster right now." });
    expect(m.stepOf(LOCKED, "a", "RB", "open")).toEqual({ step: null, none: "His spot is locked." });
    expect(m.stepOf(KEEP, "a", "RB", "final").step).toBeNull();
    expect(m.stepOf(NOBODY, "a", "RB", "open").step?.kind).toBe("usage");
  });
});

test("unchanged line: the header, one takeaway, one quiet line, the evidence under it", async ({ page, context }) => {
  await api(context);
  await open(page, `${PUBLIC}&${KC}`);
  await expect(T(page, "report-player")).toHaveText("Kc Fakeback");
  await expect(T(page, "head-proj")).toHaveText("14.2");
  await expect(T(page, "head-range")).toHaveText(/^Middle 50% · 8.*20$/);
  await expect(T(page, "take-title")).toHaveText("Fakeback’s role has held steady.");
  await expect(T(page, "line-note")).toHaveAttribute("data-kind", "same");
  await expect(T(page, "line-note")).toContainText("same five linemen as last game");
  await expect(T(page, "line-five")).toHaveCount(0);
  await expect(T(page, "take-step")).toHaveText("Compare usage"); // a visitor: no lineup advice
  await expect(T(page, "takeaway")).not.toContainText(/start|sit\b|bench|boost|smash/i);
  // all of it on the first screen, the field below it
  const y = async (t: string) => (await T(page, t).first().boundingBox())!;
  const h = page.viewportSize()!.height;
  const step = await y("take-step");
  expect(step.y + step.height).toBeLessThan(h);
  expect((await y("field")).y).toBeGreaterThan(step.y);
});

test("a new absence: both names and the spot, the five drawn once with the change marked, no grade", async ({ page, context }) => {
  await api(context);
  await open(page, `${PUBLIC}&${DEN}`);
  const n = T(page, "line-note");
  await expect(n).toHaveAttribute("data-kind", "changed");
  await expect(n).toContainText("A new right tackle for the Broncos.");
  await expect(n).toContainText("Den Testwell");
  await expect(n).toContainText("Den Newmock");
  await expect(n).toContainText("New names do not make it a better or worse line.");
  await expect(T(page, "line-five").locator("li")).toHaveCount(5);
  const step = (await T(page, "take-step").boundingBox())!;
  expect(step.y + step.height).toBeLessThan(page.viewportSize()!.height - (page.viewportSize()!.width < 700 ? 64 : 0)); // clear of the phone's bar
  await expect(n).not.toContainText("Den Placeholder"); // the defense's rotation stays in its own section
});

test("missing replacements and late data: an unsettled line is said, no five is drawn; unknown runs are not an average", async ({ page, context }) => {
  await api(context);
  await open(page, `${PUBLIC}&${RB}&tg=2026_16_BUF_MIA&offense=BUF`);
  await expect(T(page, "line-note")).toHaveAttribute("data-kind", "unknown");
  await expect(T(page, "line-note")).toContainText("line is not settled");
  await expect(T(page, "line-five")).toHaveCount(0);
  await open(page, `${PUBLIC}&${RB}&tg=2026_16_LA_SEA&offense=LA`);
  await expect(T(page, "run-title")).toHaveText("Run numbers are not available yet.");
  await expect(T(page, "run-rate")).toHaveCount(0);
});

test("a slow or failed card: the line is already there; his part has its own Try again", async ({ page, context }) => {
  const bad = new Set(["card"]);
  const slow = { card: 1500 };
  await api(context, { bad, slow });
  await page.goto(`/matchups?${PUBLIC}&${DEN}`);
  await expect(T(page, "line-note")).toBeVisible({ timeout: 30_000 });
  await expect(T(page, "take-loading")).toBeVisible(); // still on its way, and the line did not wait
  await expect(T(page, "take-retry")).toBeVisible({ timeout: 20_000 });
  await expect(T(page, "head-proj")).not.toContainText("0");
  await expect(T(page, "role-none")).toContainText("Unavailable");
  await expect(T(page, "line-note")).toBeVisible();
  bad.clear();
  slow.card = 0;
  const url = page.url();
  await T(page, "take-retry").click();
  await expect(T(page, "take-title")).toHaveText("Fakeback’s role has held steady.");
  expect(page.url()).toBe(url);
});

test("the matchup fails, his card does not: his read stays, the matchup has its own retry", async ({ page, context }) => {
  const bad = new Set(["line"]);
  await api(context, { bad });
  await open(page, `${PUBLIC}&${DEN}`);
  await expect(T(page, "report-error")).toBeVisible();
  await expect(T(page, "take-title")).toHaveText("Fakeback’s role has held steady.");
  bad.clear();
  await T(page, "report-retry").click();
  await expect(T(page, "line-note")).toBeVisible();
});

test("my player: the lineup call in the card's words and a comparison with a player who can take the spot", async ({ page, context }) => {
  let decision = KEEP;
  let locked = false;
  await api(context, { card: (g) => card(g, "KC", { decision, locked }) });
  await open(page, `${ME}&${DEN}`);
  await expect(T(page, "take-label")).toHaveText("Your lineup · Sleeper · FLEX");
  await expect(T(page, "take-title")).toHaveText("Keep him at FLEX.");
  await expect(T(page, "take-step")).toHaveText("Compare with Backup");
  const to = new URL((await T(page, "take-step").getAttribute("href"))!, "http://x").searchParams;
  expect([to.get("mode"), to.get("a"), to.get("b"), to.get("league"), to.get("team")]).toEqual(["start", LEAD, "00-0099999", DYNASTY, "12"]);

  decision = ALONE; // no eligible backup
  await open(page, `${ME}&${DEN}`);
  await expect(T(page, "take-none")).toHaveText("No eligible swap on your roster right now.");
  await expect(T(page, "take-step")).toHaveAttribute("data-kind", "usage");

  decision = LOCKED; // his game has started: nothing to change, nothing offered
  locked = true;
  await open(page, `${ME}&${DEN}`);
  await expect(T(page, "takeaway")).toHaveAttribute("data-phase", "started");
  await expect(T(page, "take-label")).toContainText("as it stood before kickoff");
  await expect(T(page, "take-step")).toHaveCount(0);
  await expect(T(page, "head-stat")).toContainText("Pregame proj.");
});

test("completed games: labelled pregame, no swap; an earlier week shows no projection of today", async ({ page, context }) => {
  await api(context, { card: (g) => card(g, "LV", { decision: KEEP }) });
  await open(page, `${ME}&${RB}&tg=2026_16_LAC_LV&offense=LAC`);
  await expect(T(page, "take-label")).toHaveText("Final · as it stood before kickoff");
  await expect(T(page, "take-step")).toHaveCount(0);
  await expect(T(page, "head-stat")).toContainText("Pregame proj.");
  await open(page, `${ME}&view=everyone&bpos=RB&panel=trenches&tw=15&tg=2026_15_DEN_LV&offense=DEN`);
  await expect(T(page, "take-label")).toContainText("Week 15");
  await expect(T(page, "head-stat")).toHaveCount(0);
  await expect(T(page, "take-step")).not.toContainText("Compare with");
});

test("WR vs CB, two corners: both ranks, no grade; his usage beside them; the wide range has its own name", async ({ page, context }) => {
  await api(context, { card: (g) => card(g, "DEN", { evidence: FLAGGED, name: "Evan Split Jr." }) });
  await open(page, `${PUBLIC}&${WR}&wr=${SPLIT}`);
  await expect(T(page, "take-title")).toContainText("seeing more targets");
  await expect(T(page, "take-limit")).toContainText("neither rank decides this alone");
  await expect(T(page, "cover-corner")).toHaveCount(2);
  await expect(T(page, "cover-corner").nth(0)).toContainText("74 of 74");
  await expect(T(page, "cover-corner").nth(1)).toContainText("Unranked");
  await expect(T(page, "role-row").first()).toHaveAttribute("data-flag", "true");
  await expect(T(page, "head-range")).toContainText("Middle 50%");
  await expect(T(page, "coverage-wide")).toContainText("Middle 80% of outcomes");
  await noSideways(page);
});

test("WR vs CB, the listed corner out with no stand-in: the absence is named, no empty opponent, no league average", async ({ page, context }) => {
  const bare = (x: BoardRow): BoardRow => (x.gsis_id === OUTCB ? ({ ...x, matchup_evidence: { ...x.matchup_evidence, changed: { ...x.matchup_evidence!.changed, expected: [] } } } as BoardRow) : x);
  await api(context, { row: bare });
  await open(page, `${PUBLIC}&${WR}&wr=${OUTCB}`);
  await expect(T(page, "cover-panel")).toContainText("The listed corner is out.");
  await expect(T(page, "call")).toContainText("Greg Gone");
  await expect(T(page, "pairing")).toHaveCount(0);
  await expect(T(page, "cover-corner")).toHaveCount(0);
  await expect(T(page, "role-row").first()).toBeVisible();
  for (const [who, words] of [[ONE, "not clear"], [FEW, "Too few targets"], [CHART, "No depth chart"]]) {
    await open(page, `${PUBLIC}&${WR}&wr=${who}`);
    await expect(T(page, "cover-panel")).toContainText(words);
    await expect(T(page, "cover-panel")).not.toContainText(/average/i);
  }
});

test("a card for another week is not this game's: no usage, no call, no error", async ({ page, context }) => {
  await api(context, { card: (g) => card(g, "KC", { week: 17, decision: KEEP }) });
  await open(page, `${ME}&${WR}&wr=${LEAN}`);
  await expect(T(page, "take-title")).toContainText("not enough games");
  await expect(T(page, "take-step")).toHaveAttribute("data-kind", "usage");
});

test("by keyboard: a jump lands on its evidence and keeps the matchup; the card opens and gives the focus back", async ({ page, context }) => {
  await api(context);
  for (const qs of [`${PUBLIC}&${DEN}`, `${PUBLIC}&${WR}&wr=${LEAN}`]) {
    await open(page, qs);
    const url = page.url();
    const depth = await page.evaluate(() => history.length);
    const jumps = T(page, "take-jumps").getByRole("button");
    for (let i = 0; i < (await jumps.count()); i++) {
      await jumps.nth(i).focus();
      await page.keyboard.press("Enter");
      const at = await page.evaluate(() => ({ tag: document.activeElement!.tagName, top: document.activeElement!.getBoundingClientRect().top, h: innerHeight }));
      expect(at.tag).toMatch(/^H[2-4]$/);
      expect(at.top).toBeGreaterThanOrEqual(0);
      expect(at.top).toBeLessThan(at.h);
    }
    expect(page.url()).toBe(url);
    expect(await page.evaluate(() => history.length)).toBe(depth);
    await T(page, "take-card").focus();
    await page.keyboard.press("Enter");
    await expect(T(page, "pane")).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(T(page, "pane")).toBeHidden();
    await expect(T(page, "take-card")).toBeFocused();
  }
});

test("320 px: nothing scrolls sideways; no range when an end is missing", async ({ page, context }) => {
  await page.setViewportSize({ width: 320, height: 640 });
  await api(context, { card: (g) => card(g, "KC", { decision: KEEP, p25: null }) });
  for (const qs of [`${ME}&${DEN}`, `${ME}&${WR}&wr=${LEAN}`, `${ME}&${WR}&wr=${SPLIT}`]) {
    await open(page, qs);
    await noSideways(page);
  }
  await open(page, `${ME}&${DEN}`);
  await expect(T(page, "head-range")).toHaveCount(0);
});

test("the projection over a white photo keeps 4.5 to 1 at every width", async ({ page, context, isMobile }) => {
  test.skip(isMobile, "sets its own widths");
  await api(context, { venue: { stadium_id: "KAN00", name: "GEHA Field at Arrowhead Stadium", place: "Kansas City, MO" } });
  for (const w of [320, 390, 768, 1125, 1360]) {
    await page.setViewportSize({ width: w, height: 900 });
    await open(page, `${PUBLIC}&${WR}&wr=${LEAN}`);
    await expect(T(page, "game-head")).toHaveAttribute("data-photo", "kc");
    await expect(T(page, "head-range")).toBeVisible();
    expect(await lowOnWhite(page, "game-head"), `at ${w}`).toEqual([]);
  }
});
