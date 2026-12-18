// ---- DY-8b: the Film Room (/film), the NFL drawer's and full page's film, on fixtures (web/fixtures/film, made by
// make_film_fixtures.py). Never a real video: youtube-nocookie is aborted. Checks the display rules of docs/FILM_ROOM.md:
// one frame per screen, no autoplay, the credit (title, "Uploaded by <channel> on YouTube", Watch on YouTube) visible.
//   npm run build && npx playwright test --config playwright.fixtures.config.ts e2e/dy8b     (SHOTS_DIR for screenshots)
import { expect, test, type Page } from "@playwright/test";
import { join } from "node:path";
import { serveFixtures, TEST_LEAGUE } from "../fixtures";

const SHOTS = process.env.SHOTS_DIR ?? join(import.meta.dirname, "..", ".out");
const shot = (page: Page, name: string, project: string) => page.screenshot({ path: join(SHOTS, `dy8b-${name}-${project}.png`), fullPage: false });

async function oneFrame(page: Page, id: string, start = 0) {
  const frames = page.locator("iframe");
  await expect(frames).toHaveCount(1);
  const src = await frames.getAttribute("src");
  // DY-8b round 3: the frame asks for the player's events (enablejsapi=1, our origin) — still no autoplay, no script
  const u = new URL(src!);
  expect(`${u.origin}${u.pathname}`).toBe(`https://www.youtube-nocookie.com/embed/${id}`);
  expect(u.searchParams.get("start")).toBe(start ? String(start) : null);
  expect(u.searchParams.get("enablejsapi")).toBe("1");
  expect(u.searchParams.get("origin")).toBe(new URL(page.url()).origin);
  expect(src).not.toMatch(/autoplay/);
  await expect(frames).toHaveAttribute("referrerpolicy", "strict-origin-when-cross-origin");
  await expect(frames).toHaveAttribute("allowfullscreen", "");
}

test.beforeEach(async ({ context }) => {
  await context.route(/youtube-nocookie\.com/, (route) => route.abort());
  await serveFixtures(context);
});

test("Film Room: NFL opens on the latest week with film; a pick plays with its credit; Back returns", async ({ page }, info) => {
  await page.goto(`/film?league=${TEST_LEAGUE}&team=3`);
  await expect(page).toHaveURL(/season=2026/);
  await expect(page).toHaveURL(/week=14/);
  const rows = page.getByTestId("film-list").getByTestId("film-row");
  await expect(rows).toHaveCount(1);
  await expect(rows.first()).toContainText("Josh Allen");
  await expect(page.getByTestId("film-player-name")).toHaveText("Josh Allen");
  await oneFrame(page, "o0asGzaUTO8");
  const credit = page.getByTestId("film-now");
  await expect(credit).toBeVisible();
  await expect(credit).toContainText("Uploaded by NFL on YouTube");
  await expect(credit.getByRole("link", { name: "NFL" })).toHaveAttribute("href", "https://www.youtube.com/channel/UCfixtureNFLofficial0000");
  await expect(page.getByTestId("film-watch")).toHaveAttribute("href", "https://www.youtube.com/watch?v=o0asGzaUTO8");
  await expect(page.getByTestId("film-watch")).toHaveAttribute("target", "_blank");
  await expect(page.getByTestId("film-line")).toContainText("ISAF data");
  await expect(page.getByTestId("film-more-list").getByTestId("film-row")).toHaveCount(1); // More of Josh Allen: his Week 2 upload
  await shot(page, "nfl-latest", info.project.name);

  // every week: James Cook's Week 12 with chapters
  await page.getByTestId("film-week").selectOption("all");
  await expect(page).toHaveURL(/week=all/);
  await expect(rows).toHaveCount(3);
  await rows.filter({ hasText: "James Cook" }).click();
  await expect(page).toHaveURL(/v=SUT1M56jxsc/);
  await expect(page.getByTestId("film-player-name")).toHaveText("James Cook");
  await expect(page.getByTestId("film-player-name")).toBeFocused(); // the pick moves focus to the player
  await oneFrame(page, "SUT1M56jxsc");
  await expect(page.getByTestId("film-now")).toContainText("Uploaded by STACKED Fantasy | Film Breakdowns on YouTube");
  await page.getByTestId("film-markers").getByRole("button", { name: /3:38/ }).click();
  await oneFrame(page, "SUT1M56jxsc", 218);
  await expect(page.getByTestId("film-watch")).toHaveAttribute("href", "https://www.youtube.com/watch?v=SUT1M56jxsc&t=218s");
  await expect(page.getByTestId("film-line-none")).toBeVisible(); // no game row for this game in the fixtures: said, never another game's
  await shot(page, "nfl-cook", info.project.name);

  // the link-only upload: no frame, the credit and the link
  await rows.filter({ hasText: "on YouTube only" }).click();
  await expect(page.locator("iframe")).toHaveCount(0);
  await expect(page.getByTestId("film-linkonly")).toBeVisible();
  await expect(page.getByTestId("film-watch")).toHaveAttribute("href", "https://www.youtube.com/watch?v=fixtureLnk1");
  await expect(page.getByTestId("film-line")).toContainText(/passing yards/i); // ISAF data: his Week 2 row by game id (round 3: the box score)
  await expect(page.getByTestId("film-more-list").getByTestId("film-row")).toHaveCount(1); // More of Josh Allen: Week 14

  // Back: the previous pick, then the list as it was
  await page.goBack();
  await expect(page).toHaveURL(/v=SUT1M56jxsc/);
  await oneFrame(page, "SUT1M56jxsc");
  await page.goBack();
  await expect(page).not.toHaveURL(/v=/);
  await expect(rows).toHaveCount(3);
});

test("Film Room: filters in the URL, an empty result with Clear filters, College mode from Prospects", async ({ page }, info) => {
  await page.goto(`/film?league=${TEST_LEAGUE}&team=3&week=all&q=zzz`);
  await expect(page.getByTestId("film-empty")).toBeVisible();
  await expect(page.locator("iframe")).toHaveCount(0);
  await page.getByTestId("film-clear").click();
  await expect(page.getByTestId("film-list").getByTestId("film-row")).toHaveCount(3);
  await page.getByTestId("film-position").selectOption("RB");
  await expect(page).toHaveURL(/position=RB/);
  await expect(page.getByTestId("film-list").getByTestId("film-row")).toHaveCount(1);

  await page.goto(`/film?level=college&league=${TEST_LEAGUE}&team=3`);
  await expect(page.getByTestId("film-mode-college")).toHaveAttribute("aria-pressed", "true");
  const rows = page.getByTestId("film-list").getByTestId("film-row");
  await expect(rows).toHaveCount(2);
  await expect(page.getByTestId("film-player-name")).toHaveText("Jeremiah Smith");
  await oneFrame(page, "_PMMwjYph0I");
  await expect(page.getByTestId("film-now")).toContainText("Uploaded by DF Cutups on YouTube");
  await page.getByTestId("film-opp").fill("texas");
  await expect(page).toHaveURL(/opp=texas/);
  await expect(rows).toHaveCount(1);
  await page.getByTestId("film-opp").fill("");
  await expect(rows).toHaveCount(2);
  await rows.nth(1).click();
  await oneFrame(page, "MhacadRYgpQ");
  await expect(page.getByTestId("film-more-list").getByTestId("film-row")).toHaveCount(1); // the Texas game
  await expect(page.getByTestId("film-prospect")).toHaveAttribute("href", "/prospects/2027/9900001");
  await shot(page, "college", info.project.name);
});

test("Film Room on a phone: the player first, Browse film jumps to the list, one tap back", async ({ page, isMobile }, info) => {
  test.skip(!isMobile, "phone layout");
  await page.goto(`/film?league=${TEST_LEAGUE}&team=3&week=all`);
  const player = page.getByTestId("film-player");
  const results = page.getByTestId("film-results");
  await expect(player).toBeVisible();
  const [pb, rb] = [await player.boundingBox(), await results.boundingBox()];
  expect(pb!.y).toBeLessThan(rb!.y);
  const frame = await page.locator("iframe").boundingBox();
  expect(frame!.width).toBeGreaterThanOrEqual(200);
  expect(frame!.height).toBeGreaterThanOrEqual(200);
  await expect(page.getByTestId("film-now")).toBeInViewport();
  await shot(page, "phone-player", info.project.name);
  await page.getByTestId("film-browse").click();
  await expect(page.getByTestId("film-to-player")).toBeInViewport();
  await shot(page, "phone-list", info.project.name);
  await page.getByTestId("film-list").getByTestId("film-row").filter({ hasText: "James Cook" }).click();
  await expect(page.getByTestId("film-player-name")).toBeInViewport();
  await expect(page.getByTestId("film-player-name")).toBeFocused();
  await oneFrame(page, "SUT1M56jxsc");
});

test("the NFL drawer and the full page: his latest game with film, a week picker of film weeks only, the line apart", async ({ page }, info) => {
  await page.goto(`/players?league=${TEST_LEAGUE}&team=3&pane=00-0034857`);
  await expect(page.getByTestId("pane")).toBeVisible();
  // DY-8b round 3: the Overview's first screen says the film ("Watch film · Week 14 vs CIN"); one tap opens the Film tab
  await expect(page.getByTestId("drawer-overview")).toBeVisible();
  await expect(page.getByTestId("pane-watch-film")).toContainText("Watch film · Week 14 vs CIN");
  await expect(page.locator("iframe")).toHaveCount(0);
  await page.getByTestId("pane-watch-film").click();
  await expect(page.getByTestId("drawer-tab-film")).toHaveAttribute("aria-selected", "true");
  const film = page.getByTestId("drawer-film").getByTestId("pane-film");
  await expect(film).toBeVisible();
  await expect(page.getByTestId("pane-film-label")).toContainText("2026 Week 14 vs CIN");
  await oneFrame(page, "o0asGzaUTO8");
  await expect(page.getByTestId("pane-film-now")).toContainText("Uploaded by NFL on YouTube");
  const weeks = page.getByTestId("pane-film-week").locator("option");
  await expect(weeks).toHaveText(["Week 14 vs CIN", "Week 2 vs DET"]);
  await page.getByTestId("pane-film-week").selectOption({ label: "Week 2 vs DET" });
  await expect(page.locator("iframe")).toHaveCount(0); // embedding off: a link only
  await expect(page.getByTestId("pane-film-linkonly")).toBeVisible();
  await expect(page.getByTestId("pane-film-line")).toContainText("ISAF data · Week 2 vs DET");
  await expect(page.getByTestId("pane-film-line")).toContainText("40.8"); // his Week 2 2026 row (game id 2026_02_DET_BUF)
  await film.scrollIntoViewIfNeeded();
  await shot(page, "drawer", info.project.name);
  // close: the frame goes with the drawer
  await page.getByTestId("pane-close").click();
  await expect(page.locator("iframe")).toHaveCount(0);

  await page.goto(`/player/00-0034857?league=${TEST_LEAGUE}&team=3`);
  await expect(page.getByTestId("player-film")).toBeVisible();
  await oneFrame(page, "o0asGzaUTO8");
  await expect(page.getByTestId("player-film-now")).toBeVisible();
  await page.getByTestId("player-film").scrollIntoViewIfNeeded();
  await shot(page, "player-page", info.project.name);
});
