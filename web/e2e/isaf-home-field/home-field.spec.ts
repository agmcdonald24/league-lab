// HF-1 (docs/HOME_FIELD.md): the home stadium on Team, his home field behind a player, the game's own place on a matchup.
// Everything is asserted on the photos in git, so a photo without a credit, or a credit without a photo, fails here.
//   npm run build && npx playwright test -c playwright.fixtures.config.ts e2e/isaf-home-field
import { expect, test, type BrowserContext, type Page } from "@playwright/test";
import { mkdirSync, readdirSync } from "node:fs";
import { join } from "node:path";
import { CREDITS } from "../../src/lib/venueCredits";
import type { GameVenue } from "../../src/lib/api";
import { board } from "../isaf-next-coverage/week";
import { DYNASTY, SCRUBS } from "../fixtures";
import { home, serve, sideways } from "../isaf-next-team/data";

const SHOTS = process.env.SHOTS_DIR ?? join(import.meta.dirname, "..", ".out");
mkdirSync(SHOTS, { recursive: true });
const DIR = join(import.meta.dirname, "..", "..", "src", "assets", "venues");
const files = readdirSync(DIR).filter((f) => f.endsWith(".webp"));
const JC = "00-0041496"; // Jonah Coleman, DEN
const KEY = "isaf:stadium:v1";
const score = (page: Page) => page.getByTestId("team-score");
const pictures = (page: Page) => {
  const got: string[] = [];
  page.on("request", (r) => /\/assets\/[a-z-]+-(sm|lg)-.*\.webp/.test(r.url()) && got.push(r.url()));
  return got;
};
async function open(page: Page, context: BrowserContext, name = "dyn_prekickoff") {
  const s = await serve(context, name);
  await page.goto(home(s));
  await expect(page.getByTestId("roster-row").first()).toBeVisible();
  return s;
}
async function choose(page: Page, id: string) {
  await page.getByTestId("stadium-open").click();
  await page.locator(`[data-testid=stadium-tile][data-id=${id}]`).click();
  await expect(score(page)).toHaveAttribute("data-venue", id);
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

test("nobody gets a stadium they did not pick; picking asks for one photo, and each league keeps its own", async ({ page, context, isMobile }) => {
  const s = await open(page, context);
  const got = pictures(page);
  await expect(score(page)).toHaveAttribute("data-venue", "none");
  await expect(page.getByRole("heading", { name: "My team" })).toBeVisible();
  await choose(page, "pit");
  await expect(page.locator("dialog[open]")).toHaveCount(0);
  await expect(page.getByTestId("stadium-open")).toBeFocused();
  await expect(page.getByRole("heading", { name: "My team" })).toHaveCount(1);
  got.length = 0;
  await page.reload();
  await expect(score(page)).toHaveAttribute("data-venue", "pit");
  await page.waitForLoadState("networkidle");
  expect(got.filter((u) => u.includes("/pit-")).length).toBe(1);
  expect(got.length).toBeLessThanOrEqual(isMobile ? 1 : 2); // a desktop adds the previewed player's field, nothing else
  await page.screenshot({ path: join(SHOTS, `home-field-team-${isMobile ? "phone" : "desktop"}.png`) });

  const r = await serve(context, "los_regular");
  await page.goto(home(r));
  await expect(score(page)).toHaveAttribute("data-venue", "none");
  await choose(page, "sea");
  expect(await page.evaluate((k) => JSON.parse(localStorage.getItem(k)!), KEY)).toEqual({ [`${DYNASTY}|${s.week.roster_id}`]: "pit", [`${SCRUBS}|${r.week.roster_id}`]: "sea" });
  await page.getByTestId("stadium-open").click();
  await page.getByTestId("stadium-plain").click();
  await expect(score(page)).toHaveAttribute("data-venue", "none");
  await expect(page.getByTestId("stadium-open")).toBeFocused();
});

test("the picker: search, nothing found, Escape and Back; the page under it does not move", async ({ page, context }) => {
  const got = pictures(page);
  await open(page, context);
  await page.waitForLoadState("networkidle");
  expect(got.filter((u) => u.includes("/sea-"))).toEqual([]);
  await page.evaluate(() => window.scrollTo(0, 40));
  const y = await page.evaluate(() => window.scrollY);
  await page.getByTestId("stadium-open").click();
  const q = page.getByTestId("stadium-search");
  await q.fill("eatt"); // from the start of a word only
  await expect(page.getByTestId("stadium-tile")).toHaveCount(0);
  await q.fill("seattle");
  await expect(page.getByTestId("stadium-tile")).toHaveCount(1);
  await q.fill("zzz");
  await expect(page.getByTestId("stadium-none")).toHaveText(/No stadiums found/);
  await page.keyboard.press("Escape");
  if (await page.locator("dialog[open]").count()) await page.keyboard.press("Escape"); // the first one empties a search box
  await expect(page.locator("dialog[open]")).toHaveCount(0);
  await expect(page.getByTestId("stadium-open")).toBeFocused();
  await page.getByTestId("stadium-open").click();
  await expect(page.getByTestId("stadium-credits")).toBeAttached();
  await page.goBack();
  await expect(page.locator("dialog[open]")).toHaveCount(0);
  expect(await page.evaluate(() => window.scrollY)).toBe(y);
});

test("no storage, a stale choice and a photo that fails: the screen stays whole", async ({ page, context }) => {
  await context.addInitScript(([k, v]) => localStorage.setItem(k, v), [KEY, JSON.stringify({ [`${DYNASTY}|12`]: "gone", x: 4 })]);
  await open(page, context);
  await expect(score(page)).toHaveAttribute("data-venue", "none");
  await page.evaluate(() => (Storage.prototype.setItem = () => { throw new Error("full"); })); // prettier-ignore
  await choose(page, "pit");
  const tall = (await score(page).boundingBox())!.height;
  await context.route(/\/assets\/sea-/, (r) => r.abort());
  await choose(page, "sea");
  await expect(score(page).getByTestId("scene")).toHaveCount(0);
  expect((await score(page).boundingBox())!.height).toBe(tall);
});

test("words over the photo keep 4.5 to 1, and nothing is wider than the screen", async ({ page, context, isMobile }) => {
  test.skip(isMobile, "sets its own widths");
  test.setTimeout(120_000);
  // the worst photo there is: plain white, so what is measured is the fade
  const s = await serve(context, "dyn_long_names");
  await context.addInitScript(([k, v]) => localStorage.setItem(k, v), [KEY, JSON.stringify({ [`${s.week.league_id}|${s.week.roster_id}`]: "pit" })]);
  for (const w of [320, 390, 768, 950, 1125, 1360]) {
    await page.setViewportSize({ width: w, height: w < 700 ? 844 : 900 });
    await page.goto(home(s));
    await expect(score(page)).toHaveAttribute("data-venue", "pit");
    expect(await sideways(page), String(w)).toBeLessThanOrEqual(0);
    await page.addStyleTag({ content: ".stage .nx-scene{content:url(\"data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='9' height='9'%3E%3Crect width='9' height='9' fill='white'/%3E%3C/svg%3E\")!important;filter:none}" });
    const words = await score(page).evaluate((el) => {
      const out: { text: string; x: number; y: number; w: number; h: number; color: number[]; big: boolean }[] = [];
      const walk = document.createTreeWalker(el.querySelector(".stage")!, NodeFilter.SHOW_TEXT);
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
    await page.addStyleTag({ content: ".stage *{-webkit-text-fill-color:transparent!important} .stage svg,.stage .nx-bar,.stage .rounded-full{visibility:hidden}" });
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

test("a player stands on his own team's field, whatever the manager picked", async ({ page, context, isMobile }) => {
  await open(page, context);
  await choose(page, "sea");
  if (!isMobile) {
    await page.locator(`[data-testid="roster-row"][data-id="${JC}"]`).click();
    await expect(page.getByTestId("preview").locator("[data-venue]").first()).toHaveAttribute("data-venue", "den");
  }
  await expect(score(page)).toHaveAttribute("data-venue", "sea");
});

test("the card: film keeps the place at the top; without film his portrait does, with no play button", async ({ page, context, isMobile }) => {
  const s = await serve(context, "dyn_prekickoff");
  await page.goto(home(s, `&pane=${JC}&from=lineup`));
  await expect(page.getByTestId("pane-lead")).toBeVisible();
  await expect(page.getByTestId("player-poster")).toHaveCount(0);
  await context.route(/\/api\/player\/[^/]+\/film(\?|$)/, (r) => r.fulfill({ status: 200, contentType: "application/json", body: '{"available":false}' }));
  await page.reload();
  const poster = page.getByTestId("pane-card").getByTestId("player-poster");
  await expect(poster).toHaveAttribute("data-venue", "den");
  await expect(poster).toContainText("Home field: Empower Field at Mile High");
  await expect(poster.locator("button, a")).toHaveCount(0);
  const b = (await poster.boundingBox())!;
  expect(b.width / b.height).toBeLessThan(1.85);
  await page.screenshot({ path: join(SHOTS, `home-field-card-${isMobile ? "phone" : "desktop"}.png`) });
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
