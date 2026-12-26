// SEO-1: the public site's canonical paths open the app's own screens (lib/router.svelte.ts `canonical`), and the
// public screen (routes/PublicPage.svelte) shows a server page in the frame. On fixtures (serveFixtures): `vite preview`
// has no server-rendered page, so the public screen reads `GET /api/public/page` (answered here); the first load's
// server page (lib/ssr.ts) is checked against the real API by the SEO-1 browser check (the handoff names it).
import { expect, test, type BrowserContext } from "@playwright/test";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { DYNASTY, FIXTURES, serveFixtures } from "../fixtures";

const asked = (calls: string[], p: string) => calls.filter((c) => c.startsWith(p));

test("the dynasty rankings' paths carry their flavour; a chip that changes it leaves the path", async ({ page, context }) => {
  const api = await serveFixtures(context);
  await page.goto(`/dynasty/rankings/1qb?league=${DYNASTY}`);
  await expect(page.getByTestId("dynasty")).toBeVisible();
  await expect(page.getByTestId("dynasty-flavour")).toBeVisible();
  expect(asked(api.calls, "/api/dynasty").at(-1)).toContain("flavour=1qb");
  expect(new URL(page.url()).pathname).toBe("/dynasty/rankings/1qb"); // the league written in the query, the path kept
  // the league's own flavour (superflex here) clears the parameter: the screen's own path, never the 1QB path back
  await page.getByTestId("dynasty-flavour-sf").click();
  await expect.poll(() => new URL(page.url()).pathname).toBe("/dynasty");
  expect(new URL(page.url()).searchParams.get("flavour")).toBeNull();

  await page.goto(`/dynasty/rankings/superflex?league=${DYNASTY}`);
  await expect(page.getByTestId("dynasty-flavour")).toBeVisible();
  expect(asked(api.calls, "/api/dynasty").at(-1)).toContain("flavour=sf");
  // a query parameter wins over the path's
  await page.goto(`/dynasty/rankings/superflex?league=${DYNASTY}&flavour=1qb`);
  await expect(page.getByTestId("dynasty-flavour")).toBeVisible();
  expect(asked(api.calls, "/api/dynasty").at(-1)).toContain("flavour=1qb");
  await page.getByTestId("dynasty-flavour-1qb").click(); // one QB is not the league's: kept in the query, off the path
  await expect.poll(() => new URL(page.url()).pathname).toBe("/dynasty");
  expect(new URL(page.url()).searchParams.get("flavour")).toBe("1qb");
});

test("a stranger (no league) landing on a canonical path sees the screen, on the reference league, never the sign-in", async ({ page, context }) => {
  const api = await serveFixtures(context);
  await page.goto("/dynasty/rankings/superflex");
  await expect(page.getByTestId("dynasty")).toBeVisible();
  await expect.poll(() => asked(api.calls, "/api/dynasty").at(-1) ?? "").toContain("league=ref%3Ahalf");
  expect(asked(api.calls, "/api/dynasty").at(-1)).toContain("flavour=sf");
  await page.goto("/prospects/2027");
  await expect(page.getByTestId("prospects")).toBeVisible();
  await page.goto("/dynasty/rookie-rankings");
  await expect(page.getByTestId("rookies")).toBeVisible();
});

test("the draft-picks path opens Pick prices; the rookie rankings open Rookies", async ({ page, context }) => {
  await serveFixtures(context);
  await page.goto(`/dynasty/draft-picks?league=${DYNASTY}`);
  await expect(page.getByTestId("dynasty-views-picks")).toHaveAttribute("aria-pressed", "true");
  await page.getByTestId("dynasty-views-players").click();
  await expect.poll(() => new URL(page.url()).pathname).toBe("/dynasty");
  await page.goto(`/dynasty/rookie-rankings?league=${DYNASTY}`);
  await expect(page.getByTestId("rookies")).toBeVisible();
  await expect(page.getByTestId("sub-rookies")).toHaveAttribute("aria-current", "page");
});

test("a prospect's path opens his own page on his class; Back to the board keeps the class", async ({ page, context }) => {
  const api = await serveFixtures(context);
  const board = JSON.parse(readFileSync(join(FIXTURES, "prospects.json"), "utf8")) as { class_year: number; rows: { athlete_id: string; name: string }[] };
  const p = board.rows[0];
  await page.goto(`/prospects/${board.class_year}/${p.athlete_id}-some-name?league=${DYNASTY}`);
  await expect(page.getByTestId("pr-profile")).toBeVisible(); // DY-10: a page of his own, not a dialog over the board
  await expect(page.getByTestId("pr-profile-name")).toHaveText(p.name);
  expect(asked(api.calls, "/api/prospects").some((c) => c.includes(`class_year=${board.class_year}`))).toBe(true); // the board (his film comes after)
  await page.getByTestId("pr-profile-back").click(); // opened here: no page behind, so the board of his class
  await expect(page.getByTestId("pr-profile")).toBeHidden();
  await expect.poll(() => new URL(page.url()).pathname).toBe("/prospects");
  expect(new URL(page.url()).searchParams.get("class")).toBe(String(board.class_year));
  expect(new URL(page.url()).searchParams.get("player")).toBeNull();
});

const PAGES: Record<string, unknown> = {
  "/dynasty/rookie-rankings/2028": {
    path: "/dynasty/rookie-rankings/2028",
    title: "2028 Dynasty Rookie Rankings | isuckatfantasy",
    h1: "2028 dynasty rookie rankings",
    body: '<p>Our rankings.</p><ul><li><a href="/dynasty/rookie-rankings/2028/1qb">1QB</a></li></ul>',
    updated: "2026-12-01",
    breadcrumbs: [
      { name: "Home", path: "/" },
      { name: "Dynasty", path: "/dynasty" },
      { name: "2028 rookie rankings", path: "/dynasty/rookie-rankings/2028" },
    ],
  },
  "/research": {
    path: "/research",
    title: "Fantasy football research | isuckatfantasy",
    h1: "ISAF research",
    body: '<p>Studies.</p><ul><li><a href="/research/hit-rates">Hit rates</a></li></ul><div class="tw"><table><thead><tr><th scope="col" class="text">Study</th><th scope="col" class="num">Players</th></tr></thead><tbody><tr><th scope="row" class="text">Hit rates &lt;b&gt;</th><td class="num">412</td></tr><tr><th scope="row" class="text">Unknown</th><td class="num na">—</td></tr></tbody></table></div><p class="src">Source: nflverse.</p>',
    updated: "2026-12-01",
    breadcrumbs: [
      { name: "Home", path: "/home" },
      { name: "Research", path: "/research" },
    ],
  },
  "/research/hit-rates": {
    path: "/research/hit-rates",
    title: "Hit rates | isuckatfantasy",
    h1: "Rookie hit rates",
    body: '<p>Back to <a href="/research">research</a>.</p>',
    updated: null,
    breadcrumbs: [
      { name: "Home", path: "/home" },
      { name: "Research", path: "/research" },
      { name: "Hit rates", path: "/research/hit-rates" },
    ],
  },
};

async function servePages(context: BrowserContext) {
  const asks: string[] = [];
  await context.route(/\/api\/public\/page\?/, (route) => {
    const p = new URL(route.request().url()).searchParams.get("path") ?? "";
    asks.push(p);
    const hit = PAGES[p];
    return route.fulfill({ status: hit ? 200 : 404, contentType: "application/json", body: JSON.stringify(hit ?? { detail: "no public page at that path" }) });
  });
  return asks;
}

test("the public screen: the page in the frame, links in place, a missing page says so", async ({ page, context }) => {
  await serveFixtures(context);
  const asks = await servePages(context);
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(String(e)));
  await page.goto(`/research?league=${DYNASTY}`);
  await expect(page.getByTestId("public-title")).toHaveText("ISAF research");
  await expect(page).toHaveTitle("Fantasy football research | isuckatfantasy");
  await expect(page.getByTestId("public-updated")).toContainText("2026-12-01");
  const body = page.getByTestId("public-body");
  await expect(body.locator("table")).toBeVisible();
  await expect(body.locator("tbody th").first()).toHaveText("Hit rates <b>"); // escaped by the server, shown as text
  await expect(body.locator("td.na")).toHaveText("—");
  await expect(page.locator("h1")).toHaveCount(1);
  // a link inside the page: the app's navigation (no reload), the next page from the API
  await page.evaluate(() => ((window as unknown as { marker: number }).marker = 1));
  await body.getByRole("link", { name: "Hit rates" }).click();
  await expect(page.getByTestId("public-title")).toHaveText("Rookie hit rates");
  await expect(page.getByTestId("public-crumbs")).toContainText("Research");
  expect(await page.evaluate(() => (window as unknown as { marker?: number }).marker)).toBe(1);
  expect(new URL(page.url()).pathname).toBe("/research/hit-rates");
  await page.goBack();
  await expect(page.getByTestId("public-title")).toHaveText("ISAF research");
  expect(asks).toEqual(["/research", "/research/hit-rates"]); // Back is the cached answer
  // a class's own rookie path is the server's page (our rankings of a later class), not the Rookies screen
  await page.goto(`/dynasty/rookie-rankings/2028?league=${DYNASTY}`);
  await expect(page.getByTestId("public-title")).toHaveText("2028 dynasty rookie rankings");
  // a page the API does not know
  await page.goto(`/research/no-such-study?league=${DYNASTY}`);
  await expect(page.getByTestId("public-missing")).toBeVisible();
  // the ⋯ menu's Public research and NFL stats (the one on screen marked). ISAF nav: the public site is apart from the
  // league's Research tools, so no destination is lit on it
  await page.goto(`/nfl?league=${DYNASTY}`);
  await expect(page.getByTestId("tabs").locator('[aria-current="page"]')).toHaveCount(0);
  await expect(page.getByTestId("menu-research")).toHaveAttribute("href", "/research");
  await expect(page.getByTestId("menu-research")).toHaveText("Public research");
  await expect(page.getByTestId("menu-nfl")).toHaveAttribute("aria-current", "page");
  const over = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  expect(over).toBeLessThanOrEqual(0);
  expect(errors).toEqual([]);
});

test("the title the server wrote stays on the page it names, until the reader picks another position", async ({ page, context }) => {
  await serveFixtures(context);
  // `vite preview` writes no preview: the server's title is put in the shell here, as api/league_lab_api/blog.py does
  await context.route(/\/rankings(\?|$)/, async (route) => {
    if (route.request().resourceType() !== "document") return route.fallback();
    const html = await (await route.fetch()).text();
    return route.fulfill({ contentType: "text/html", body: html.replace(/<title>[^<]*<\/title>/, "<title>Running back rankings this week · isuckatfantasy</title>") });
  });
  await page.goto(`/rankings?position=RB&league=${DYNASTY}`);
  await expect(page.getByTestId("rankings")).toBeVisible();
  await expect(page).toHaveTitle("Running back rankings this week · isuckatfantasy");
  await page.evaluate(() => {
    const u = new URL(location.href);
    u.searchParams.set("position", "WR");
    history.pushState(null, "", u);
    dispatchEvent(new PopStateEvent("popstate"));
  });
  await expect(page).toHaveTitle("Rankings · isuckatfantasy");
});

test("Dynasty without a league is headed by its format", async ({ page, context }) => {
  await serveFixtures(context);
  await page.goto("/dynasty/rankings/superflex");
  await expect(page.getByTestId("dynasty-head")).toContainText("Superflex dynasty values");
  await page.goto("/dynasty/rankings/1qb");
  await expect(page.getByTestId("dynasty-head")).toContainText("One QB dynasty values");
});

test.describe("offline", () => {
  test.use({ serviceWorkers: "allow" });
  test("the service worker keeps the bare shell, never the last page's own answer", async ({ page, context }) => {
    await page.goto("/research");
    await page.evaluate(async () => void (await navigator.serviceWorker.ready));
    await expect.poll(() => page.evaluate(() => navigator.serviceWorker.controller !== null)).toBe(true);
    await page.goto("/nfl"); // a navigation the worker answers
    const kept = () =>
      page.evaluate(async () => {
        const out: string[] = [];
        for (const k of await caches.keys()) for (const r of await (await caches.open(k)).keys()) out.push(new URL(r.url).pathname);
        return out.filter((p) => !p.startsWith("/assets/"));
      });
    await expect.poll(kept).toEqual(["/index.html"]);
    await context.setOffline(true);
    await page.goto("/about");
    await expect(page.locator("#app")).toBeAttached();
    await context.setOffline(false);
  });
});
