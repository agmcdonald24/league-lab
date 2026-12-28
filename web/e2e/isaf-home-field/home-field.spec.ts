// HF-1 (docs/HOME_FIELD.md): his team's home field behind a player, the game's own place on a matchup; nothing to choose.
// Everything is asserted on the photos in git, so a photo without a credit, or a credit without a photo, fails here.
//   npm run build && npx playwright test -c playwright.fixtures.config.ts e2e/isaf-home-field
import { expect, test, type BrowserContext, type Page } from "@playwright/test";
import { mkdirSync, readdirSync } from "node:fs";
import { join } from "node:path";
import { CREDITS } from "../../src/lib/venueCredits";
import type { GameVenue } from "../../src/lib/api";
import { board } from "../isaf-next-coverage/week";
import { home, serve, sideways } from "../isaf-next-team/data";
import { lowOnWhite } from "./contrast";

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

test("words over the photo keep 4.5 to 1, and nothing is wider than the screen", async ({ page, context, isMobile }) => {
  test.skip(isMobile, "sets its own widths");
  test.setTimeout(120_000);
  // the worst photo there is: plain white, so what is measured is the fade
  const s = await serve(context, "dyn_prekickoff");
  for (const w of [320, 390, 768, 950, 1125, 1360]) {
    await page.setViewportSize({ width: w, height: w < 700 ? 844 : 900 });
    await page.goto(home(s, `&pane=${JC}&from=lineup`));
    await expect(top(page)).toHaveAttribute("data-venue", "den");
    expect(await sideways(page), String(w)).toBeLessThanOrEqual(0);
    const low = await lowOnWhite(page, "pane-top");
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
