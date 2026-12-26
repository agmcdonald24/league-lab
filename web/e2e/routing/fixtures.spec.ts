// Where a link lands, and what this device remembers from it: the public screens open without a league, an address that
// is nothing says so, and a league or a team in a link becomes this device's own only when it exists. On fixtures.
import { expect, test, type BrowserContext, type Page } from "@playwright/test";
import { DYNASTY, SCRUBS, serveFixtures } from "../fixtures";

const GONE = "999999999999999999";
const store = (page: Page, k: string) => page.evaluate((key) => localStorage.getItem(key), k);
const seed = (context: BrowserContext, rows: Record<string, string>) =>
  context.addInitScript((r) => {
    if (sessionStorage.getItem("seeded")) return; // the first page only: what the app writes afterwards stays
    sessionStorage.setItem("seeded", "1");
    for (const [k, v] of Object.entries(r)) localStorage.setItem(k, v);
  }, rows);
/** One league's rosters answer that is not a fixture. */
const rosters = (context: BrowserContext, league: string, status: number, body: unknown) =>
  context.route(new RegExp(`/api/leagues/${league}/rosters`), (route) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) }));

for (const path of ["/player/00-0036442", "/players", "/receivers", "/compare", "/trends", "/trade-calc", "/about", "/record"]) {
  test(`${path} with no league opens the page in Half PPR, not the setup screen, and remembers no league`, async ({ page, context }) => {
    const api = await serveFixtures(context);
    await page.goto(path);
    await expect(page.getByTestId("ref-open")).toBeVisible(); // the frame, browsing without a league
    await expect(page.getByTestId("leagues")).toHaveCount(0);
    if (path === "/trade-calc") await expect(page.getByTestId("free-trade")).toBeVisible(); // asks nothing until a player is picked
    else await expect.poll(() => api.calls.some((c) => c.includes("league=ref%3Ahalf"))).toBe(true);
    expect(new URL(page.url()).searchParams.get("league")).toBeNull(); // the address the page's canonical names
    expect(await store(page, "ll.league")).toBeNull();
    await expect(page).not.toHaveTitle(/Open your league/);
  });
}

for (const path of ["/team", "/waivers", "/league"]) {
  test(`${path} with no league shows the setup screen, and the tab says so`, async ({ page, context }) => {
    await serveFixtures(context);
    await page.goto(path);
    await expect(page.getByRole("heading", { level: 1 })).toHaveText("Open your league");
    await expect(page).toHaveTitle("Open your league · isuckatfantasy");
  });
}

test("an address that is nothing says so, with and without a league", async ({ page, context }) => {
  await serveFixtures(context);
  for (const path of ["/nope-xyz", "/rookies/2027", "/Rankings", `/nope-xyz?league=${SCRUBS}&team=2`]) {
    await page.goto(path);
    await expect(page.getByTestId("not-found")).toContainText("No page at that address.");
    await expect(page).toHaveTitle("Not found · isuckatfantasy");
    await expect(page.locator("h1")).toHaveCount(1);
  }
  expect(await store(page, "ll.league")).toBeNull();
});

test("a link to a team that is not there leaves the team this device has", async ({ page, context }) => {
  await seed(context, { "ll.league": SCRUBS, [`ll.team.${SCRUBS}`]: "2" });
  await serveFixtures(context);
  await page.goto(`/team?league=${SCRUBS}&team=99`);
  await expect(page.getByTestId("picker")).toBeVisible();
  await page.waitForLoadState("networkidle");
  expect(await store(page, `ll.team.${SCRUBS}`)).toBe("2");
  await page.goto("/");
  await expect.poll(() => new URL(page.url()).searchParams.get("team")).toBe("2");
});

test("a league-mate's link shows their team for the visit; My team stays", async ({ page, context }) => {
  await seed(context, { "ll.league": SCRUBS, [`ll.team.${SCRUBS}`]: "2" });
  await serveFixtures(context);
  await page.goto(`/?league=${SCRUBS}&team=4`);
  await expect(page.getByTestId("pick-team")).toHaveValue("4");
  await page.waitForLoadState("networkidle");
  expect(new URL(page.url()).searchParams.get("team")).toBe("4");
  expect(await store(page, `ll.team.${SCRUBS}`)).toBe("2");
  await page.goto("/");
  await expect.poll(() => new URL(page.url()).searchParams.get("team")).toBe("2");
});

test("the first link opened here is remembered once its league answers; a team picked in the switcher replaces it", async ({ page, context }) => {
  await serveFixtures(context);
  await page.goto(`/?league=${SCRUBS}&team=2`);
  await expect.poll(() => store(page, "ll.league")).toBe(SCRUBS);
  await expect.poll(() => store(page, `ll.team.${SCRUBS}`)).toBe("2");
  await page.getByTestId("context-open").click();
  await page.getByTestId("pick-team").selectOption("4");
  await expect.poll(() => store(page, `ll.team.${SCRUBS}`)).toBe("4");
});

test("a league that does not exist, or cannot be read, never replaces the one this device has", async ({ page, context }) => {
  await seed(context, { "ll.league": SCRUBS, [`ll.team.${SCRUBS}`]: "2" });
  await serveFixtures(context);
  await rosters(context, GONE, 404, { error: "no Sleeper league", code: "sleeper_league_unknown" });
  await rosters(context, DYNASTY, 502, { error: "Sleeper did not answer", code: "provider_down" });
  for (const l of [GONE, DYNASTY]) {
    await page.goto(`/?league=${l}&team=2`);
    await expect(page.getByTestId("picker")).toBeVisible();
    await page.waitForLoadState("networkidle");
    expect(await store(page, "ll.league")).toBe(SCRUBS);
    expect(await store(page, `ll.team.${l}`)).toBeNull();
  }
});

test("what an old bad link left here is let go: a league that is gone, a team that is not in the league", async ({ page, context }) => {
  await seed(context, { "ll.league": GONE });
  await serveFixtures(context);
  await rosters(context, GONE, 404, { error: "no Sleeper league", code: "sleeper_league_unknown" });
  await page.goto("/");
  await expect.poll(() => store(page, "ll.league")).toBeNull();
  await page.goto("/");
  await expect(page.getByTestId("home")).toBeVisible();
  await page.evaluate(([l]) => {
    localStorage.setItem("ll.league", l);
    localStorage.setItem(`ll.team.${l}`, "99");
  }, [SCRUBS]);
  await page.goto("/");
  await expect.poll(() => store(page, `ll.team.${SCRUBS}`)).toBeNull();
  await expect.poll(() => new URL(page.url()).searchParams.get("team")).toBeNull();
});

test("a remembered league that cannot be read just now stays remembered", async ({ page, context }) => {
  await seed(context, { "ll.league": SCRUBS, [`ll.team.${SCRUBS}`]: "2" });
  await serveFixtures(context);
  await rosters(context, SCRUBS, 502, { error: "Sleeper did not answer", code: "provider_down" });
  await page.goto("/");
  await expect(page.getByTestId("picker")).toBeVisible();
  await page.waitForLoadState("networkidle");
  expect(await store(page, "ll.league")).toBe(SCRUBS);
  expect(await store(page, `ll.team.${SCRUBS}`)).toBe("2");
});

test("the setup screen opens on the saved league's platform, and a saved league can be taken off this device", async ({ page, context }) => {
  const row = (league_id: string, name: string) => ({ league_id, name, scoring_label: null, total_rosters: 10, roster_id: 2, team_name: "A team" });
  await seed(context, { "ll.league": SCRUBS, [`ll.team.${SCRUBS}`]: "2", "ll.mflLeagues": JSON.stringify([row(SCRUBS, "Scrubs"), row("mfl:21861", "An MFL league")]) });
  await serveFixtures(context);
  await page.goto("/leagues");
  await expect(page.getByTestId("platform-sleeper").locator("input")).toBeChecked();
  await expect(page.getByTestId("mfl-saved").getByTestId("league-row")).toHaveCount(2);
  await page.getByRole("button", { name: "Remove Scrubs from this device" }).click();
  await expect(page.getByTestId("mfl-saved").getByTestId("league-row")).toHaveCount(1);
  expect(await store(page, "ll.league")).toBeNull();
  expect(await store(page, `ll.team.${SCRUBS}`)).toBeNull();
  await expect(page.getByTestId("to-home")).toBeVisible(); // no league is open here any more
  await page.goto("/");
  await expect(page.getByTestId("home")).toBeVisible();
});
