// HF-1 (docs/HOME_FIELD.md): his team's home field behind a player, the game's own place on a matchup; nothing to choose.
// Everything is asserted on the photos in git, so a photo without a credit, or a credit without a photo, fails here.
//   npm run build && npx playwright test -c playwright.fixtures.config.ts e2e/isaf-home-field
import { expect, test, type BrowserContext, type Page } from "@playwright/test";
import { mkdirSync, readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { CREDITS } from "../../src/lib/venueCredits";
import type { GameVenue } from "../../src/lib/api";
import { gameLight, type GameAir } from "../../src/lib/atmosphere";
import { FIXTURES } from "../fixtures";
import { board } from "../isaf-next-coverage/week";
import { home, serve, sideways } from "../isaf-next-team/data";

const SHOTS = process.env.SHOTS_DIR ?? join(import.meta.dirname, "..", ".out");
mkdirSync(SHOTS, { recursive: true });
const DIR = join(import.meta.dirname, "..", "..", "src", "assets", "venues");
const files = readdirSync(DIR).filter((f) => f.endsWith(".webp"));
const JC = "00-0041496"; // Jonah Coleman, DEN
const top = (page: Page) => page.getByTestId("pane-top");
const pictures = (page: Page) => {
  const got: string[] = [];
  page.on("request", (r) => /\/assets\/[a-z-]+-(sm|lg)-.*\.webp/.test(r.url()) && got.push(r.url()));
  return got;
};
async function card(page: Page, context: BrowserContext, film = true) {
  const s = await serve(context, "dyn_prekickoff");
  if (!film) await context.route(/\/api\/player\/[^/]+\/film(\?|$)/, (r) => r.fulfill({ status: 200, contentType: "application/json", body: '{"available":false}' }));
  await page.goto(home(s, `&pane=${JC}&from=lineup`));
  await expect(top(page)).toBeVisible();
  return s;
}

test("every photo in git has its credit, and every credit its two photos", () => {
  expect(files.sort()).toEqual(Object.keys(CREDITS).flatMap((id) => [`${id}-lg.webp`, `${id}-sm.webp`]).sort());
  for (const [id, c] of Object.entries(CREDITS)) {
    expect(c.by, id).not.toBe("");
    expect(c.license, id).toMatch(/^(CC BY(-SA)? \d\.\d|CC0|Public domain)/);
    expect(c.source, id).toMatch(/^https:\/\//);
    expect(c.licenseUrl, id).toMatch(/^https:\/\//);
  }
});

test("there is no stadium to choose: Team keeps its own score panel, even with a choice saved earlier", async ({ page, context }) => {
  const s = await serve(context, "dyn_prekickoff");
  await context.addInitScript(([k, v]) => localStorage.setItem(k, v), ["isaf:stadium:v1", JSON.stringify({ [`${s.week.league_id}|${s.week.roster_id}`]: "pit" })]);
  await page.goto(home(s));
  await expect(page.getByTestId("team-score")).toBeVisible();
  await expect(page.getByRole("heading", { name: "My team" })).toBeVisible();
  await expect(page.getByTestId("team-score").locator(".nx-scene")).toHaveCount(0);
  await expect(page.getByTestId("stadium-open")).toHaveCount(0);
});

for (const film of [true, false])
  test(`the card's header is his team's home field, ${film ? "with" : "without"} film`, async ({ page, context, isMobile }) => {
    const got = pictures(page);
    await card(page, context, film);
    await expect(top(page)).toHaveAttribute("data-venue", "den");
    await expect(top(page).getByTestId("scene")).toHaveCount(1);
    await page.waitForLoadState("networkidle");
    expect(got.filter((u) => !u.includes("/den-"))).toEqual([]);
    expect(await sideways(page)).toBeLessThanOrEqual(0);
    await page.screenshot({ path: join(SHOTS, `home-field-card-${film ? "film" : "nofilm"}-${isMobile ? "phone" : "desktop"}.png`) });
  });

test("a photo that fails leaves the header its size and its words", async ({ page, context }) => {
  await card(page, context);
  const tall = (await top(page).boundingBox())!.height;
  await context.route(/\/assets\/den-/, (r) => r.abort());
  await page.reload();
  await expect(top(page)).toContainText("Jonah Coleman");
  await expect(top(page).getByTestId("scene")).toHaveCount(0);
  expect((await top(page).boundingBox())!.height).toBe(tall);
});

test("About credits every photo", async ({ page, context }) => {
  const s = await serve(context, "dyn_prekickoff");
  await page.goto(home(s, "", "/about"));
  await page.getByText("Stadium photo credits").click();
  await expect(page.getByTestId("stadium-credits").locator("li")).toHaveCount(Object.keys(CREDITS).length);
});

for (const told of [false, true])
test(`words over the photo keep 4.5 to 1, and nothing is wider than the screen${told ? ", with the weather" : ""}`, async ({ page, context, isMobile }) => {
  test.skip(isMobile, "sets its own widths");
  test.setTimeout(120_000);
  // the worst photo there is: plain white, so what is measured is the fade
  const s = await serve(context, "dyn_prekickoff");
  if (told) await atVenue(context, SNOW, "2026-12-20T18:00:00+00:00");
  for (const w of [320, 390, 768, 950, 1125, 1360]) {
    await page.setViewportSize({ width: w, height: w < 700 ? 844 : 900 });
    await page.goto(home(s, `&pane=${JC}&from=lineup`));
    await expect(top(page)).toHaveAttribute("data-venue", told ? "pit" : "den");
    expect(await sideways(page), String(w)).toBeLessThanOrEqual(0);
    await page.addStyleTag({ content: "[data-testid=pane-top] .nx-scene{content:url(\"data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='9' height='9'%3E%3Crect width='9' height='9' fill='white'/%3E%3C/svg%3E\")!important;filter:none}" });
    const words = await top(page).evaluate((el) => {
      const out: { text: string; x: number; y: number; w: number; h: number; color: number[]; big: boolean }[] = [];
      const walk = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
      const px = document.createElement("canvas").getContext("2d")!;
      while (walk.nextNode()) {
        const t = walk.currentNode;
        if (!t.textContent!.trim()) continue;
        const range = document.createRange();
        range.selectNodeContents(t);
        const r = range.getBoundingClientRect();
        const p = t.parentElement!.getBoundingClientRect(); // a clamped name's hidden lines are not on screen
        const b = { x: r.x, y: Math.max(r.y, p.y), width: r.width, height: Math.min(r.bottom, p.bottom) - Math.max(r.y, p.y) };
        if (b.width < 2 || b.height < 2) continue;
        const c = getComputedStyle(t.parentElement!);
        px.fillStyle = c.color;
        px.fillRect(0, 0, 1, 1);
        out.push({ text: t.textContent!.trim(), x: b.x, y: b.y, w: b.width, h: b.height, color: [...px.getImageData(0, 0, 1, 1).data].slice(0, 3), big: parseFloat(c.fontSize) >= 24 });
      }
      return out;
    });
    await page.addStyleTag({ content: "[data-testid=pane-top] *{-webkit-text-fill-color:transparent!important} [data-testid=pane-top] .rounded-full{visibility:hidden}" });
    const shot = (await page.screenshot()).toString("base64");
    const low = await page.evaluate(async ([src, ws]) => {
      const img = new Image();
      img.src = `data:image/png;base64,${src}`;
      await img.decode();
      const cv = document.createElement("canvas");
      cv.width = img.width;
      cv.height = img.height;
      const g = cv.getContext("2d")!;
      g.drawImage(img, 0, 0);
      const lum = (c: ArrayLike<number>) => [0, 1, 2].map((i) => c[i] / 255).map((v) => (v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4)).reduce((a, v, i) => a + v * [0.2126, 0.7152, 0.0722][i], 0);
      const bad: string[] = [];
      for (const t of ws as { text: string; x: number; y: number; w: number; h: number; color: number[]; big: boolean }[]) {
        const d = g.getImageData(t.x, t.y, Math.max(1, t.w), Math.max(1, t.h)).data;
        let top = 0;
        for (let i = 0; i < d.length; i += 4) top = Math.max(top, lum(d.subarray(i, i + 3)));
        const ratio = (lum(t.color) + 0.05) / (top + 0.05);
        if (ratio < (t.big ? 3 : 4.5)) bad.push(`${t.text}: ${ratio.toFixed(2)}`);
      }
      return bad;
    }, [shot, words] as const);
    expect(low, `at ${w}`).toEqual([]);
  }
});

test("a matchup is where its game is: the photo stays through a flip, London has a name and no photo, an unknown place nothing", async ({ page, context, isMobile }) => {
  const s = await serve(context, "dyn_prekickoff");
  let at: GameVenue | null = { stadium_id: "KAN00", name: "GEHA Field at Arrowhead Stadium", place: "Kansas City, MO" };
  await context.route(/\/api\/matchups\/board\?/, (r) => {
    const x = board(new URL(r.request().url()).searchParams);
    return r.fulfill({ json: { ...x, games: x.games.map((g) => ({ ...g, venue: at })) } });
  });
  const url = home(s, "&view=everyone&bpos=WR&panel=coverage", "/matchups");
  const head = page.getByTestId("game-head");
  await page.goto(url);
  await expect(head).toHaveAttribute("data-photo", "kc");
  const title = await head.getByRole("heading").textContent();
  await page.screenshot({ path: join(SHOTS, `home-field-wrcb-${isMobile ? "phone" : "desktop"}.png`) });
  await page.getByTestId("coverage-flip").click();
  await expect(head.getByRole("heading")).not.toHaveText(title!);
  await expect(head).toHaveAttribute("data-photo", "kc");
  at = { stadium_id: "LON02", name: "Tottenham Hotspur Stadium", place: "London, United Kingdom" };
  await page.goto(url);
  await expect(page.getByTestId("game-venue")).toContainText("Tottenham Hotspur Stadium");
  await expect(head).toHaveAttribute("data-photo", "none");
  at = null;
  await page.goto(url);
  await expect(head).toHaveAttribute("data-photo", "none");
  await expect(page.getByTestId("game-venue")).toHaveCount(0);
});

test("the classic design has none of it", async ({ page, context }) => {
  const s = await serve(context, "dyn_prekickoff");
  await context.addInitScript(() => localStorage.setItem("ll.ui2", "classic"));
  await page.goto(home(s));
  await expect(page.getByTestId("my-week")).toHaveCount(1);
  await expect(page.locator(".nx-scene, [data-testid=stadium-open]")).toHaveCount(0);
});

// ---- HF-3: the game's weather and its light
const NIGHT = "2026-12-21T01:20:00+00:00";
const place = (stadium_id: string, name: string, air: Partial<GameAir>): GameVenue => ({ stadium_id, name, place: "", air: { latitude: 40.45, longitude: -80.02, ...air } });
const SNOW = place("PIT00", "Acrisure Stadium", { source: "forecast", sky: "Snow", temp_f: 27.4, wind: 14.2, precip_in: 0.05 });
const atVenue = (context: BrowserContext, venue: GameVenue | null, kickoff: string) =>
  context.route(new RegExp(`/api/player/${JC}\\?`), async (r) => {
    const d = JSON.parse(readFileSync(join(FIXTURES, "player", `1321941740235550720_${JC}.json`), "utf8"));
    await r.fulfill({ json: { ...d, game: { ...d.game, kickoff, venue } } });
  });
async function cardAt(page: Page, context: BrowserContext, venue: GameVenue | null, kickoff = NIGHT) {
  const s = await serve(context, "dyn_prekickoff");
  await atVenue(context, venue, kickoff);
  await page.goto(home(s, `&pane=${JC}&from=lineup`));
  await expect(top(page)).toBeVisible();
}
/** How much of the canvas has anything on it, and a fingerprint to tell whether it moves. */
const paint = (page: Page) =>
  top(page).getByTestId("scene-air").evaluate((el) => {
    const c = el as HTMLCanvasElement;
    const d = c.getContext("2d")!.getImageData(0, 0, c.width, c.height).data;
    let sum = 0;
    let on = 0;
    for (let i = 3; i < d.length; i += 4) {
      if (!d[i]) continue;
      on += 1;
      sum = (sum * 31 + d[i] + d[i - 1] + i) % 1e9;
    }
    return { on, sum };
  });

test("a road game: the stadium he plays in, its weather in words and falling, and a Pause that stops it", async ({ page, context, isMobile }) => {
  await cardAt(page, context, SNOW);
  await expect(top(page)).toHaveAttribute("data-venue", "pit");
  const c = top(page).getByTestId("conditions");
  await expect(c).toContainText("Acrisure Stadium · Forecast: snow, 27°F, wind 14 mph");
  await expect(c).toHaveAttribute("data-light", "Night");
  const a = await paint(page);
  expect(a.on).toBeGreaterThan(0);
  await expect.poll(async () => (await paint(page)).sum).not.toBe(a.sum);
  await page.screenshot({ path: join(SHOTS, `home-field-snow-${isMobile ? "phone" : "desktop"}.png`) });
  await page.getByRole("button", { name: "Pause the weather" }).click();
  const b = await paint(page);
  await page.waitForTimeout(400);
  expect((await paint(page)).sum).toBe(b.sum);
  await expect(page.getByRole("button", { name: "Play the weather" })).toBeVisible();
  expect(await sideways(page)).toBeLessThanOrEqual(0);
});

test("reduced motion: the same weather, standing still, with no button", async ({ page, context }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await cardAt(page, context, SNOW);
  await expect(top(page).getByTestId("conditions")).toContainText("snow");
  await expect(page.getByRole("button", { name: "Pause the weather" })).toBeHidden();
  const a = await paint(page);
  expect(a.on).toBeGreaterThan(0);
  await page.waitForTimeout(400);
  expect((await paint(page)).sum).toBe(a.sum);
});

for (const [what, venue, photo, words, sky] of [
  ["under a roof nothing falls, whatever is sent", place("DET00", "Ford Field", { roof: "fixed", sky: "Snow" }), "det", "Ford Field · Under a roof", "Clear"],
  ["a retractable roof nobody has announced", place("DAL00", "AT&T Stadium", { roof: "undecided" }), "dal", "AT&T Stadium · Retractable roof", "Clear"],
  ["no forecast yet: the place alone", place("GNB00", "Lambeau Field", {}), "gb", "Lambeau Field", "Clear"],
  ["a stadium with no photo: his home field, dry, and the words", place("LON02", "Tottenham Hotspur Stadium", { source: "forecast", sky: "Rain" }), "den", "Tottenham Hotspur Stadium · Forecast: rain", "Clear"],
] as const)
  test(what, async ({ page, context }) => {
    await cardAt(page, context, venue);
    await expect(top(page)).toHaveAttribute("data-venue", photo);
    await expect(top(page).getByTestId("conditions")).toHaveText(words);
    await expect(top(page).getByTestId("conditions")).toHaveAttribute("data-sky", sky);
    await expect(page.getByRole("button", { name: "Pause the weather" })).toHaveCount(0);
  });

test("the light is the sun's at that stadium at kickoff", () => {
  const pit = { latitude: 40.4468, longitude: -80.0158 };
  const sea = { latitude: 47.5952, longitude: -122.3316 };
  expect(gameLight("2026-12-20T18:00:00Z", pit)).toBe("Day"); // 1:00 PM
  expect(gameLight("2026-12-20T21:25:00Z", pit)).toBe("Dusk"); // 4:25 PM, half an hour before sunset
  expect(gameLight("2026-12-20T21:25:00Z", sea)).toBe("Day"); // the same instant is 1:25 PM in Seattle
  expect(gameLight(NIGHT, pit)).toBe("Night");
  expect(gameLight("2026-12-20T18:00:00", pit)).toBe("Original"); // no zone: not guessed
  expect(gameLight(null, pit)).toBe("Original");
});

test("the matchup header has the game's weather too", async ({ page, context, isMobile }) => {
  const s = await serve(context, "dyn_prekickoff", (x) => x.slate?.games.forEach((g) => (g.venue = SNOW)));
  await page.goto(home(s, "&panel=trenches", "/matchups"));
  const head = page.getByTestId("game-head").first();
  await expect(head).toHaveAttribute("data-photo", "pit");
  await expect(head.getByTestId("conditions")).toContainText("Forecast: snow, 27°F");
  await expect(head.getByTestId("scene-air")).toHaveCount(1);
  expect(await sideways(page)).toBeLessThanOrEqual(0);
  await page.screenshot({ path: join(SHOTS, `home-field-trenches-snow-${isMobile ? "phone" : "desktop"}.png`) });
});

test("Team's preview has this week's stadium and weather", async ({ page, context, isMobile }) => {
  test.skip(isMobile, "the preview is a desktop's");
  const s = await serve(context, "dyn_prekickoff", (x) => x.slate?.games.forEach((g) => (g.venue = SNOW)));
  await page.goto(home(s));
  const p = page.getByTestId("preview");
  await expect(p.locator("header")).toHaveAttribute("data-venue", "pit");
  await expect(p.getByTestId("conditions")).toContainText("Acrisure Stadium · Forecast: snow");
  await page.screenshot({ path: join(SHOTS, "home-field-preview-snow.png") });
});
