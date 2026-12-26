// ---- DY-8b round 3 (the Film Room implementation brief § 1, § 4, § 5): film on the actual player card, on fixtures
// (web/fixtures/film/card, made by make_card_fixtures.py; e2e/fixtures.ts's "card" block). Never a real video:
// youtube-nocookie is aborted. Phone (390 × 844) and desktop (1300 × 900).
//  * Cook opened from his roster, research (Stats), waivers (a pane link) and the search field: "Watch film · Week 12
//    vs KC" on the first screen; one tap opens the Film tab.
//  * Week 12 + SUT1M56jxsc + a chapter survive Usage → Game log → Film; the game log's "Watch Week N" (keyboard), never
//    a neighbour week; the box score's real 0 and its em dash; "All film" carries who / player / vs / v,
//    and Back restores the card, the game, the upload and the chapter.
//  * `?pane=<gsis>&tab=film&vs=<game>&v=<video>` opens that upload (Purdy's NBC WjMnL5Cl3Wc of four sources, Curtain
//    Call leading by default); a gone upload is said, with the game's other sources offered.
//  * Purdy's full page → search Cook: name, numbers, URL and film change together.
//  * Playback: onError 150 from the youtube-nocookie frame → a link card and the next source (another origin ignored).
//  * At most one frame; at 390 px the Film tab is visible without scrolling the tab bar; keyboard through the tabs.
//  * Owner request (film first on the card): the Overview leads with his film (the clip under his name, then "Watch film");
//    the Film tab sits beside the Overview; the full page has its film section right under the head. A player without
//    film: no clip, no placeholder left behind.
//   npm run build && npx playwright test --config <a config that also matches card.spec.ts> e2e/dy8b/card.spec.ts
import { expect, test, type Page, type TestInfo } from "@playwright/test";
import { mkdirSync } from "node:fs";
import { join } from "node:path";
import { serveFixtures, TEST_LEAGUE } from "../fixtures";
import { serveDecisions } from "../decisions-fixtures";

const SHOTS = process.env.SHOTS_DIR ?? join(import.meta.dirname, "..", ".out");
mkdirSync(SHOTS, { recursive: true });
const shot = (page: Page, name: string, info: TestInfo) => page.screenshot({ path: join(SHOTS, `dy8b-card-${name}-${info.project.name}.png`) });
const COOK = "00-0037248";
const PURDY = "00-0037834";
const W12 = "2026_12_KC_BUF";
const tst = (path: string, extra = "") => `${path}${path.includes("?") ? "&" : "?"}league=${TEST_LEAGUE}&team=3${extra}`;
// the screen under the drawer: rest of season, running backs (recorded for the test league; Cook is on it)
const RB = "/ros?position=RB&view=projections";

test.describe.configure({ timeout: 120_000 });
test.beforeEach(async ({ context }) => {
  await context.route(/youtube-nocookie\.com/, (route) => route.abort());
  await serveFixtures(context);
  await serveDecisions(context);
});

async function frameIs(page: Page, id: string, start = 0) {
  const frames = page.locator("iframe");
  await expect(frames).toHaveCount(1);
  await expect.poll(async () => {
    const u = new URL((await frames.getAttribute("src")) ?? "about:blank");
    return `${u.pathname}|${u.searchParams.get("start") ?? 0}|${u.searchParams.get("enablejsapi")}`;
  }).toBe(`/embed/${id}|${start}|1`);
}
const atMostOneFrame = async (page: Page) => expect(await page.locator("iframe").count()).toBeLessThanOrEqual(1);

// ISAF player profiles r2 (the build brief § 1): the Overview's first screen is his film itself — the full embed and
// ONE credit line ("<creator> · W12 · KC · YouTube ↗"); the "Watch film · Week N" button under it is gone (the Film tab
// is beside the Overview)
async function watchOnFirstScreen(page: Page) {
  const lead = page.getByTestId("pane").getByTestId("pane-lead");
  await expect(lead).toBeVisible();
  await expect(page.getByTestId("pane-lead-now")).toBeInViewport({ ratio: 1 });
  await expect(page.getByTestId("pane-watch-film")).toHaveCount(0);
  await expect(page.getByTestId("pane")).toHaveAttribute("data-section", "overview");
}

test("Cook from his roster, research, waivers and search: Watch film on the card's first screen, one tap to the Film tab", async ({ page, isMobile }, info) => {
  // roster (team 6 has him)
  await page.goto(`/team?league=${TEST_LEAGUE}&team=6`);
  await page.getByTestId("team").getByRole("link", { name: "James Cook", exact: true }).filter({ visible: true }).first().click();
  await expect(page.getByTestId("pane")).toHaveAttribute("data-gsis", COOK);
  await watchOnFirstScreen(page);
  await frameIs(page, "fixtureCC12"); // owner request: the Overview leads with his film (Curtain Call's Week 12)
  await expect(page.getByTestId("pane-lead-uploader")).toBeVisible(); // the creator, linked
  await expect(page.getByTestId("pane-lead-watch")).toContainText("W12 · KC · YouTube");
  if (isMobile) await shot(page, "overview", info);

  // research (rest of season, running backs)
  await page.goto(tst(RB));
  await page.getByRole("main").getByRole("link", { name: "James Cook", exact: true }).first().click();
  await watchOnFirstScreen(page);

  // waivers (a link to his card there)
  await page.goto(tst("/waivers", `&pane=${COOK}&from=waiver`));
  await watchOnFirstScreen(page);

  // the search field
  await page.goto(tst(RB));
  if (isMobile) await page.getByTestId("search-open").click();
  await page.getByTestId("search").fill("james cook");
  await page.getByTestId("search-hit").filter({ hasText: "James Cook" }).first().click();
  await watchOnFirstScreen(page);
  await page.getByTestId("drawer-tab-film").click();
  await expect(page.getByTestId("drawer-tab-film")).toHaveAttribute("aria-selected", "true");
  await frameIs(page, "fixtureCC12"); // Curtain Call (priority 10) leads Week 12 by default
  await expect(page).toHaveURL(/tab=film/);
});

test("Week 12 + SUT1M56jxsc + a chapter survive Usage → Game log → Film; All film carries it; Back restores it", async ({ page }, info) => {
  await page.goto(tst(RB, `&pane=${COOK}`));
  await page.getByTestId("drawer-tab-film").click();
  const film = page.getByTestId("pane-film");
  await expect(film.getByTestId("pane-film-week")).toHaveValue(W12);
  const sources = film.getByTestId("pane-film-source");
  await expect(sources).toHaveCount(2);
  await expect(sources.first()).toHaveAttribute("data-video", "fixtureCC12");
  await expect(sources.first()).toHaveAttribute("aria-pressed", "true");
  await sources.filter({ hasText: "STACKED" }).click();
  await frameIs(page, "SUT1M56jxsc");
  await expect(page.getByTestId("pane-film-now")).toContainText("Uploaded by STACKED Fantasy | Film Breakdowns on YouTube");
  await film.getByTestId("pane-film-markers").getByRole("button", { name: /3:38/ }).click();
  await frameIs(page, "SUT1M56jxsc", 218);
  await expect(page).toHaveURL(new RegExp(`vs=${W12}.*v=SUT1M56jxsc.*t=218|v=SUT1M56jxsc.*vs=${W12}`));

  // the box score: ISAF data, This game / Season average, the sample and the scoring; a real 0, an em dash
  const line = page.getByTestId("pane-film-line");
  await expect(line).toContainText("ISAF data · Week 12 vs KC");
  await expect(line.getByRole("columnheader", { name: "This game" })).toBeVisible();
  await expect(line.getByRole("columnheader", { name: "Season average" })).toBeVisible();
  const row = (key: string) => line.locator(`[data-testid="pane-film-line-row"][data-key="${key}"]`);
  await expect(row("targets").getByTestId("pane-film-line-game")).toHaveText("0");
  await expect(row("expected_points").getByTestId("pane-film-line-game")).toHaveText("—");
  await expect(row("expected_points").getByTestId("pane-film-line-avg")).not.toHaveText("—");
  await expect(page.getByTestId("pane-film-line-sample")).toContainText("13 games (this one included)");
  await expect(page.getByTestId("pane-film-line-sample")).toContainText("points in Test League scoring");
  await expect(page.getByTestId("pane-film-line")).not.toContainText("[object");
  await expect(page.getByTestId("pane-film-line")).not.toContainText("Uploaded by"); // apart from the credit
  await shot(page, "film-tab", info);

  // Usage → Game log → Film: the same game, upload and chapter
  await page.getByTestId("drawer-tab-usage").click();
  await expect(page.locator("iframe")).toHaveCount(0);
  await page.getByTestId("drawer-tab-gamelog").click();
  // the game log: Watch Week N only for games with film (by game id; the bye and a game without film have none)
  const table = page.getByTestId("chart-table");
  await table.locator("summary").click();
  const tw = table.getByTestId("game-log-table-watch");
  await expect(tw).toHaveCount(3); // weeks 5, 9, 12 — never 7 (a bye), 10 or 13
  await expect(tw.filter({ hasText: "Watch Week 12" })).toHaveAttribute("data-game", W12);
  await expect(table.locator("tr", { hasText: "Week 13" }).getByTestId("game-log-table-watch")).toHaveCount(0);
  // keyboard: the chart is a slider; the week read keeps its summary and its action
  const slider = page.getByTestId("game-log").getByRole("slider");
  await slider.focus();
  await page.keyboard.press("End");
  await expect(page.getByTestId("game-log-picked")).toContainText("Week 14 vs CIN");
  await expect(page.getByTestId("game-log-nofilm")).toBeVisible();
  await page.keyboard.press("ArrowLeft");
  await page.keyboard.press("ArrowLeft");
  await expect(page.getByTestId("game-log-picked")).toContainText("Week 12 vs KC");
  const pickedWatch = page.getByTestId("game-log-picked").getByTestId("game-log-watch");
  for (let i = 0; i < 6 && !(await pickedWatch.evaluate((el) => el === document.activeElement)); i++) await page.keyboard.press("Tab");
  await expect(pickedWatch).toBeFocused();
  await expect(page.getByTestId("game-log-picked").getByTestId("game-log-watch")).toHaveText(/Watch Week 12/);
  await page.getByTestId("drawer-tab-film").click();
  await frameIs(page, "SUT1M56jxsc", 218);
  await expect(page.getByTestId("pane-film-week")).toHaveValue(W12);

  // "All film" (ISAF build review §2: navigation, named apart from playback): the Film Room on his stable id, this game
  // and upload selected
  const all = page.getByTestId("pane-film-all");
  await expect(all).toHaveText(/^All film\s*›$/);
  await expect(all).toHaveAccessibleName("All film: James Cook in the Film Room");
  const href = new URL((await all.getAttribute("href"))!, "http://x");
  expect(href.pathname).toBe("/film");
  expect(href.searchParams.get("who")).toBe(COOK);
  expect(href.searchParams.get("player")).toBe(COOK);
  expect(href.searchParams.get("vs")).toBe(W12);
  expect(href.searchParams.get("v")).toBe("SUT1M56jxsc");
  expect(href.searchParams.get("league")).toBe(TEST_LEAGUE);
  expect(href.searchParams.get("team")).toBe("3");
  await all.click();
  await expect(page).toHaveURL(/\/film\?/);
  await expect(page.getByTestId("pane")).toHaveCount(0);
  await atMostOneFrame(page);
  await page.goBack();
  await expect(page.getByTestId("pane")).toHaveAttribute("data-gsis", COOK);
  await expect(page.getByTestId("drawer-tab-film")).toHaveAttribute("aria-selected", "true");
  await frameIs(page, "SUT1M56jxsc", 218);

  // a game log tap on another game: that game's lead, no neighbour
  await page.getByTestId("drawer-tab-gamelog").click();
  await page.getByTestId("chart-table").locator("summary").click();
  await page.getByTestId("game-log-table-watch").filter({ hasText: "Watch Week 5" }).click();
  await expect(page.getByTestId("drawer-tab-film")).toHaveAttribute("aria-selected", "true");
  await expect(page.getByTestId("pane-film-week")).toHaveValue("2026_05_BUF_HOU");
  await frameIs(page, "fixtureCk05");
});

test("a card link opens the Film tab on that upload; a gone upload is said with the game's other sources", async ({ page }, info) => {
  await page.goto(tst(RB, `&pane=${PURDY}&tab=film&vs=2026_15_SF_LAC&v=WjMnL5Cl3Wc`));
  await expect(page.getByTestId("drawer-tab-film")).toHaveAttribute("aria-selected", "true");
  const sources = page.getByTestId("pane-film-source");
  await expect(sources).toHaveCount(4); // four uploads of one game: one game, four sources
  await expect(sources.first()).toHaveAttribute("data-video", "fixturePu1a"); // Curtain Call first
  await expect(sources.filter({ hasText: "NBC Sports" })).toHaveAttribute("aria-pressed", "true");
  await frameIs(page, "WjMnL5Cl3Wc");
  await expect(page.getByTestId("pane-film-label")).toContainText("Week 15 vs LAC");
  await expect(page.getByTestId("pane-film-week").locator("option")).toHaveText(["Week 15 vs LAC · 4 videos", "Week 2 vs MIA"]);
  await shot(page, "purdy-sources", info);

  await page.goto(tst(RB, `&pane=${PURDY}&tab=film&vs=2026_15_SF_LAC&v=fixtureGone`));
  await expect(page.getByTestId("pane-film-missing")).toContainText("no longer in our library for this game");
  await expect(page.getByTestId("pane-film-source")).toHaveCount(4);
  await frameIs(page, "fixturePu1a");
  // a game he has no film of: said, never another game in its place
  await page.goto(tst(RB, `&pane=${PURDY}&tab=film&vs=2026_14_SF_TEN&v=fixtureGone`));
  await expect(page.getByTestId("pane-film-missing")).toContainText("no other film of that game");
});

test("Purdy's full page → search Cook: the name, numbers, URL and film change together", async ({ page, isMobile }, info) => {
  await page.goto(`/player/${PURDY}?league=${TEST_LEAGUE}&team=3`);
  await expect(page.getByTestId("player-name")).toHaveText("Brock Purdy");
  // ISAF r2: the film plays in the shared top (under his name, beside the decision from 1024 px), on the first screen;
  // the Film section further down is the catalogue (games, sources, box score) that drives that one frame
  await expect(page.getByTestId("player-film")).toHaveAttribute("data-gsis", PURDY);
  await expect(page.getByTestId("player-film-label")).toContainText("Week 15 vs LAC");
  await expect(page.getByTestId("player-lead")).toBeInViewport();
  await expect(page.getByTestId("player-watch-film")).toHaveCount(0);
  await frameIs(page, "fixturePu1a");
  await expect(page.getByTestId("player-film-plays-above")).toBeAttached();
  // on a phone the clip is whole on the first screen, above the catalogue's pickers and sources
  if (isMobile) {
    const fb = (await page.getByTestId("player-lead-frame").boundingBox())!;
    expect(fb.y + fb.height).toBeLessThanOrEqual(844);
    expect(fb.y).toBeLessThan((await page.getByTestId("player-film-week").boundingBox())!.y);
    expect(fb.y).toBeLessThan((await page.getByTestId("player-film-sources").boundingBox())!.y);
  }
  const filmTop = (await page.getByTestId("player-lead").boundingBox())!.y;
  await expect(page.getByTestId("card-points").first()).toBeAttached();
  const pointsTop = (await page.getByTestId("card-points").first().boundingBox())!.y;
  expect(filmTop).toBeLessThan(pointsTop);
  const purdyLog = await page.getByTestId("game-log-answer").innerText();
  if (!isMobile) await shot(page, "player-page", info);

  if (isMobile) await page.getByTestId("search-open").click();
  await page.getByTestId("search").fill("cook");
  await page.getByTestId("search-hit").filter({ hasText: "James Cook" }).first().click();
  await expect(page).toHaveURL(new RegExp(`/player/${COOK}\\?`));
  await expect(page).toHaveURL(new RegExp(`league=${TEST_LEAGUE}`));
  await expect(page.getByTestId("player-name")).toHaveText("James Cook");
  await expect(page.getByTestId("pane")).toHaveCount(0); // a page, not a drawer under it
  await expect(page.getByTestId("player-film")).toHaveAttribute("data-gsis", COOK);
  await expect(page.getByTestId("player-film-label")).toContainText("Week 12 vs KC");
  await frameIs(page, "fixtureCC12");
  await expect(page.getByTestId("game-log-answer")).not.toHaveText(purdyLog);
  await expect(page.getByTestId("game-log-answer")).toContainText("13 games");
  await page.goBack();
  await expect(page.getByTestId("player-name")).toHaveText("Brock Purdy");
  await frameIs(page, "fixturePu1a");
});

test("playback: an onError 150 from the frame turns it into a link card and offers the next source; a restricted clip is a link", async ({ page }) => {
  await page.goto(tst(RB, `&pane=${COOK}&tab=film&vs=2026_05_BUF_HOU`));
  await frameIs(page, "fixtureCk05");
  await expect(page.getByTestId("pane-film-frame-status")).toHaveAttribute("data-status", "untested");
  const post = (origin: string, info: number) =>
    page.evaluate(
      ([o, i]) => {
        const f = document.querySelector("iframe");
        window.dispatchEvent(new MessageEvent("message", { data: JSON.stringify({ event: "onError", info: i }), origin: o as string, source: f!.contentWindow }));
      },
      [origin, info] as const,
    );
  await post("https://evil.example", 150); // another origin: ignored
  await post("https://www.youtube-nocookie.com", 2); // a transient error: still a frame
  await frameIs(page, "fixtureCk05");
  await post("https://www.youtube-nocookie.com", 150);
  await expect(page.locator("iframe")).toHaveCount(0);
  await expect(page.getByTestId("pane-film-linkonly")).toHaveAttribute("data-status", "failed");
  // ISAF build review §2: ONE watch action (the tile) plus the uploader's credit — no second "Watch on YouTube" link
  await expect(page.getByTestId("pane-film-watch")).toHaveCount(0);
  await expect(page.getByTestId("pane-film-uploader")).toBeVisible();
  await expect(page.getByTestId("pane-film").getByText("Watch on YouTube", { exact: false })).toHaveCount(1);
  // it still looks like a player: one big tile that opens the upload on YouTube
  await expect(page.getByTestId("pane-film-linkonly-tile")).toBeVisible();
  await expect(page.getByTestId("pane-film-linkonly-tile")).toHaveAttribute("href", "https://www.youtube.com/watch?v=fixtureCk05");
  expect((await page.getByTestId("pane-film-linkonly-tile").boundingBox())!.height).toBeGreaterThanOrEqual(150);
  await page.getByTestId("pane-film-linkonly-next").click();
  await frameIs(page, "fixtureCk5b");
  // Week 9: only a restricted upload — the credit and the link, no frame
  await page.getByTestId("pane-film-week").selectOption("2026_09_MIA_BUF");
  await expect(page.locator("iframe")).toHaveCount(0);
  await expect(page.getByTestId("pane-film-linkonly")).toHaveAttribute("data-status", "restricted");
  await expect(page.getByTestId("pane-film-watch")).toHaveCount(0); // the tile is the one watch action
  await expect(page.getByTestId("pane-film-linkonly-tile")).toHaveAttribute("href", "https://www.youtube.com/watch?v=fixtureCk09");
  await expect(page.getByTestId("pane-film-linkonly-tile")).toHaveAttribute("target", "_blank");
});

test("the full page with ?tab=film and no chosen video opens at his film", async ({ page }) => {
  await page.goto(`/player/${COOK}?league=${TEST_LEAGUE}&team=3&tab=film`);
  await expect(page.getByTestId("player-film")).toHaveAttribute("data-gsis", COOK);
  // ISAF r2: his film plays in the shared top: the page opens (and focuses) there
  await expect(page.getByTestId("player-lead")).toBeInViewport();
  await expect(page.locator("#player-lead-top")).toBeFocused();
});

test("phone: the Film tab is visible without scrolling the tab bar; keyboard and focus through the tabs", async ({ page, isMobile }, info) => {
  test.skip(!isMobile, "phone layout");
  await page.goto(tst(RB, `&pane=${COOK}`));
  const bar = page.getByTestId("drawer-tabs");
  await expect(page.getByTestId("drawer-tab-film")).toBeInViewport({ ratio: 1 });
  const fits = await bar.evaluate((el) => el.scrollWidth <= el.clientWidth + 1);
  expect(fits, "the tab bar scrolls").toBe(true);
  const box = await page.getByTestId("drawer-tab-film").boundingBox();
  expect(box!.x + box!.width).toBeLessThanOrEqual(390);
  await watchOnFirstScreen(page);
  await shot(page, "mobile-card", info);
  // keyboard: the tabs are an ARIA tablist (← → Home End); Tab then reaches the Film tab's first control. Owner request:
  // Film is next to the Overview
  await expect(page.getByTestId("drawer-tabs").getByRole("tab")).toHaveText(["Overview", "Film", "Usage", "Game log", "News"]);
  await page.getByTestId("drawer-tab-overview").focus();
  await page.keyboard.press("ArrowRight");
  await expect(page.getByTestId("drawer-tab-film")).toBeFocused();
  await expect(page.getByTestId("drawer-tab-film")).toHaveAttribute("aria-selected", "true");
  // the clip leads the Film tab: Tab lands on the player itself (the frame), on screen
  await page.keyboard.press("Tab");
  const active = await page.evaluate(() => {
    const el = document.activeElement;
    if (!el || el === document.body) return null;
    const r = el.getBoundingClientRect();
    return { tag: el.tagName, top: r.top, bottom: r.bottom };
  });
  expect(active, "Tab reaches a control").not.toBeNull();
  expect(active!.tag).toBe("IFRAME");
  expect(active!.bottom).toBeGreaterThan(0);
  expect(active!.top).toBeLessThan(844);
  await page.getByTestId("drawer-tab-news").focus();
  await page.keyboard.press("Home");
  await page.keyboard.press("ArrowRight");
  await expect(page.getByTestId("drawer-tab-film")).toBeFocused();
  await frameIs(page, "fixtureCC12");
  await shot(page, "mobile-film-tab", info);
});

test("desktop: the card's Film tab beside the screen, one frame", async ({ page, isMobile }, info) => {
  test.skip(isMobile, "desktop layout");
  await page.goto(tst(RB, `&pane=${COOK}`));
  await watchOnFirstScreen(page);
  await shot(page, "desktop-card", info);
  await page.getByTestId("drawer-tab-film").click();
  await frameIs(page, "fixtureCC12");
  await atMostOneFrame(page);
  await shot(page, "desktop-film-tab", info);
  // Expand: every section in the larger view, still one frame
  await page.getByTestId("drawer-expand").click();
  await expect(page.getByTestId("drawer-expanded")).toBeVisible();
  await atMostOneFrame(page);
  await page.keyboard.press("Escape");
  await atMostOneFrame(page);
});

test("owner request: on open the film is the first thing on the card — within the first screen at 390 × 844; none without film", async ({ page, isMobile }, info) => {
  test.skip(!isMobile, "phone layout");
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(tst(RB, `&pane=${COOK}`));
  const pane = page.getByTestId("pane");
  await expect(pane).toHaveAttribute("data-section", "overview"); // the Overview stays the default: nothing switches later
  const lead = pane.getByTestId("pane-lead");
  await expect(lead).toBeVisible();
  await frameIs(page, "fixtureCC12");
  const frame = pane.getByTestId("pane-lead-frame");
  await expect(frame).toBeInViewport({ ratio: 1 });
  // the first thing under his name: above the card's head and the projection
  const frameBox = (await frame.boundingBox())!;
  expect(frameBox.y + frameBox.height).toBeLessThanOrEqual(844);
  expect(frameBox.y).toBeLessThan((await pane.getByTestId("card-decision").boundingBox())!.y); // ISAF r2: under the identity, above the decision
  await expect(pane.getByTestId("pane-lead-uploader")).toBeVisible(); // the uploader's credit
  await expect(pane.getByTestId("pane-watch-film")).toHaveCount(0); // ISAF r2: no Watch button under the film
  await shot(page, "lead-film", info);

  // a clip that cannot play here is still the player-sized tile, in the same place
  await page.goto(tst(RB, `&pane=${COOK}&tab=film&vs=2026_09_MIA_BUF`));
  await expect(page.getByTestId("pane-film-linkonly")).toHaveAttribute("data-status", "restricted");
  await page.getByTestId("drawer-tab-overview").click();
  const tile = pane.getByTestId("pane-lead-linkonly-tile");
  await expect(tile).toBeInViewport({ ratio: 1 });
  await expect(tile).toHaveAttribute("href", "https://www.youtube.com/watch?v=fixtureCk09");
  await expect(page.locator("iframe")).toHaveCount(0);

  // a player without film: no clip, no tile, no placeholder left; the head is first
  await page.goto(tst(RB, `&pane=00-0032764`));
  await expect(pane).toHaveAttribute("data-gsis", "00-0032764");
  await expect(pane.getByTestId("pane-card")).toBeVisible();
  await expect(pane.getByTestId("pane-lead-loading")).toHaveCount(0);
  await expect(pane.getByTestId("pane-lead")).toHaveCount(0);
  await expect(pane.getByTestId("pane-watch-film")).toHaveCount(0);
  await expect(page.locator("iframe")).toHaveCount(0);
});
