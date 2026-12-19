// ---- DY-11: the college game log on a prospect's page and in the College Film Room (docs/COLLEGE_FILM.md § 4), on
// the API's recorded answers (web/fixtures/college_log_2027_5079720*.json, film_prospects.json, recorded by
// api/tests/test_dy11_college_log.py::test_record_e2e_answers; e2e/fixtures.ts serves them). Never a real video: youtube-nocookie is aborted. Widths 320, 390 (phones: the sheet) and 1280 (the player
// beside the log):
//   npm run build && npx playwright test --config playwright.dy11.config.ts      (SHOTS_DIR for the screenshots)
import { expect, test, type Page } from "@playwright/test";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { filmGroups, serveFixtures, TEST_LEAGUE, type RawFilm } from "../fixtures";

const SHOTS = process.env.SHOTS_DIR ?? join(import.meta.dirname, "..", ".out");
const shot = (page: Page, name: string, project: string) => page.screenshot({ path: join(SHOTS, `dy11-${name}-${project}.png`), fullPage: false });
const CTX = `league=${TEST_LEAGUE}&team=3`;
const SMITH = `/prospects/2027/5079720-jeremiah-smith?${CTX}`;
const WASHINGTON = "401752852"; // ESPN game ids
const MICHIGAN_2026 = "401858540";

/** At most one frame on the screen, and when there is one, this video. */
async function oneFrame(page: Page, id: string) {
  const frames = page.locator("iframe");
  await expect(frames).toHaveCount(1);
  const src = new URL((await frames.getAttribute("src")) ?? "about:blank");
  expect(`${src.origin}${src.pathname}`).toBe(`https://www.youtube-nocookie.com/embed/${id}`);
}
const sheetMode = (page: Page) => (page.viewportSize()?.width ?? 1300) < 1024;
const row = (page: Page, opp: string) => page.getByTestId("cl-rows").getByTestId("cl-row").filter({ hasText: opp });
async function noSideScroll(page: Page) {
  const [sw, w] = await page.evaluate(() => [document.documentElement.scrollWidth, window.innerWidth]);
  expect(sw).toBeLessThanOrEqual(w);
}

test.beforeEach(async ({ context }) => {
  await context.route(/youtube-nocookie\.com/, (route) => route.abort());
  await context.route(/i\.ytimg\.com/, (route) => route.abort());
  await serveFixtures(context);
});

test("the profile: the dated reel and the game log under the identity; With film (2); Rutgers says No stat line", async ({ page }, info) => {
  await page.goto(SMITH);
  await expect(page.getByTestId("pr-profile-name")).toHaveText("Jeremiah Smith");
  await expect(page.getByTestId("pr-watch-reel")).toHaveText(/Watch 2025 season highlights/);
  await expect(page.getByTestId("pr-game-log")).toHaveText("2025 game log");
  await expect(page.getByTestId("pr-newer-log")).toHaveText("2026 game log");
  await expect(page.getByTestId("cl-log-title")).toHaveText("2025 game log");
  await expect(page.getByTestId("cl-log-sub")).toHaveText("Film for 2 of 13 games with stats");
  await expect(page.getByTestId("cl-totals-year")).toContainText("2025 season");
  await expect(page.getByTestId("cl-totals")).toContainText("1,243");
  const rows = page.getByTestId("cl-rows").getByTestId("cl-row");
  await expect(rows).toHaveCount(14);
  await expect(rows.first()).toContainText("vs Texas");
  await expect(rows.first()).toContainText("W 14–7");
  await expect(row(page, "Washington")).toContainText("at Washington");
  await expect(row(page, "Washington").getByTestId("cl-credit")).toContainText("Football Junkies");
  await expect(row(page, "Minnesota").getByTestId("cl-credit")).toContainText("Game highlights · 10:00 · Football Junkies");
  await expect(row(page, "Indiana").getByTestId("cl-round")).toHaveText("Big Ten Championship");
  await expect(row(page, "Indiana").getByTestId("cl-date")).toHaveText("Dec 6 · Neutral");
  await expect(row(page, "Miami").getByTestId("cl-date")).toHaveText("Dec 31 · Neutral"); // the New York date, not Jan 1
  await expect(row(page, "Miami").getByTestId("cl-round")).toHaveText("CFP Quarterfinal · Cotton Bowl");
  // a game with no box row: said in words, never zeros, never DNP
  const rutgers = row(page, "Rutgers");
  await expect(rutgers).toHaveAttribute("data-status", "no_stats");
  await expect(rutgers.getByTestId("cl-status")).toHaveText("No stat line");
  await expect(rutgers.getByTestId("cl-nofilm")).toHaveText("—");
  await expect(page.getByTestId("cl-watch")).toHaveCount(2);
  // the player: one frame beside the log from 1024 px; none on a phone until Watch
  if (sheetMode(page)) await expect(page.locator("iframe")).toHaveCount(0);
  else await oneFrame(page, "MhacadRYgpQ");
  await noSideScroll(page);
  await shot(page, "profile", info.project.name);
  await page.getByTestId("cl-log-title").scrollIntoViewIfNeeded();
  await shot(page, "profile-log", info.project.name);

  // With film: the two filmed games, in order; the filter is in the URL, in place
  await page.getByTestId("cl-filter-film").click();
  await expect(page.getByTestId("cl-filter-film")).toHaveText("With film (2)");
  await expect(page).toHaveURL(/log=film/);
  await expect(rows).toHaveCount(2);
  await expect(rows.nth(0)).toContainText("at Washington");
  await expect(rows.nth(1)).toContainText("vs Minnesota");
  await page.getByTestId("cl-filter-all").click();
  await expect(rows).toHaveCount(14);
});

test("Watch opens the Washington clip with 8/81/1; Back returns to the row", async ({ page }, info) => {
  await page.goto(SMITH);
  const wash = row(page, "Washington");
  await wash.scrollIntoViewIfNeeded();
  // the action stays on screen at every width
  const box = await wash.getByTestId("cl-watch").boundingBox();
  const width = page.viewportSize()!.width;
  expect(box).not.toBeNull();
  expect(box!.x + box!.width).toBeLessThanOrEqual(width);
  const y = await page.evaluate(() => window.scrollY);
  await wash.getByTestId("cl-watch").click();
  await expect(page).toHaveURL(new RegExp(`vs=${WASHINGTON}`));
  await expect(page).toHaveURL(/v=uhhIivA-4wE/);
  const where = sheetMode(page) ? page.getByTestId("cl-sheet") : page.getByTestId("cl-panel");
  await expect(where.getByTestId("cl-sel-head")).toHaveText("Jeremiah Smith at Washington");
  await expect(where.getByTestId("cl-sel-line")).toHaveText("W 24–6 · 8 rec · 81 yds · 1 TD");
  await expect(where.getByTestId("cl-film-uploader")).toContainText("Uploaded by Football Junkies on YouTube");
  await expect(where.getByTestId("cl-film-uploader").getByRole("link")).toHaveAttribute("href", "https://www.youtube.com/channel/UCuWgxnaS2jY0Tr0z5PzvQlw");
  await expect(where.getByTestId("cl-film-watch")).toHaveAttribute("href", "https://www.youtube.com/watch?v=uhhIivA-4wE");
  await oneFrame(page, "uhhIivA-4wE");
  if (sheetMode(page)) {
    await expect(page.getByTestId("cl-sheet")).toBeVisible();
    await expect(page.getByTestId("cl-sheet-close")).toBeInViewport();
  } else {
    await expect(wash).toHaveAttribute("aria-current", "true");
    await expect(page.getByTestId("cl-back-reel")).toHaveText("Back to 2025 season reel");
  }
  await noSideScroll(page);
  await shot(page, "watch-washington", info.project.name);
  // the browser's Back: the selection closes, the row's Watch has the focus, the page has not moved
  await page.goBack();
  await expect(page).not.toHaveURL(/vs=/);
  await expect(page.getByTestId("cl-sheet")).toHaveCount(0);
  await expect(wash.getByTestId("cl-watch")).toBeFocused();
  await expect.poll(() => page.evaluate(() => window.scrollY)).toBeGreaterThan(y - 40);
  if (!sheetMode(page)) await oneFrame(page, "MhacadRYgpQ");
  else await expect(page.locator("iframe")).toHaveCount(0);
  // a deep link opens the same game; "Back to season reel" (desktop) or the close button (a phone) leaves it
  await page.goto(`${SMITH}&vs=${WASHINGTON}&v=uhhIivA-4wE`);
  await oneFrame(page, "uhhIivA-4wE");
  if (sheetMode(page)) {
    await page.getByTestId("cl-sheet-close").click();
    await expect(page.getByTestId("cl-sheet")).toHaveCount(0);
  } else {
    await page.getByTestId("cl-back-reel").click();
    await oneFrame(page, "MhacadRYgpQ");
  }
  await expect(page).not.toHaveURL(/vs=/);
});

test("the season reel on a phone opens in the sheet with its year; desktop plays it beside the log", async ({ page }, info) => {
  await page.goto(SMITH);
  await page.getByTestId("pr-watch-reel").click();
  if (sheetMode(page)) {
    await expect(page.getByTestId("cl-sheet")).toBeVisible();
    await expect(page.getByTestId("cl-sheet").getByTestId("cl-sel-head")).toHaveText("2025 season highlights");
    await oneFrame(page, "MhacadRYgpQ");
    await shot(page, "reel-sheet", info.project.name);
    await page.goBack();
    await expect(page.getByTestId("cl-sheet")).toHaveCount(0);
  } else {
    await expect(page.getByTestId("cl-panel").getByTestId("cl-sel-head")).toHaveText("2025 season highlights");
    await oneFrame(page, "MhacadRYgpQ");
  }
});

test("the 2026 game log is its own action; a season with no reel offers the 2025 reel by its year", async ({ page }, info) => {
  await page.goto(SMITH);
  await page.getByTestId("pr-newer-log").click();
  await expect(page).toHaveURL(/season=2026/);
  await expect(page.getByTestId("cl-log-title")).toHaveText("2026 game log");
  await expect(page.getByTestId("cl-no-reel")).toContainText("No 2026 season reel yet.");
  await expect(page.getByTestId("cl-older-reel")).toHaveText("Watch the 2025 season highlights (an older season) ›");
  await expect(page.getByTestId("pr-watch-reel")).toHaveCount(0); // the 2025 reel is never presented as 2026's
  await expect(page.getByTestId("pr-older-reel")).toContainText("2025 season highlights (an older season)");
  await expect(page.getByTestId("cl-totals-year")).toContainText("2026 season");
  // Back: the 2025 log again
  await page.goBack();
  await expect(page.getByTestId("cl-log-title")).toHaveText("2025 game log");
  // a direct link to 2026: the same explicitly dated link, to the 2025 season
  await page.goto(`${SMITH}&season=2026`);
  await expect(page.getByTestId("cl-older-reel")).toHaveAttribute("href", /season=2025/);
  if (!sheetMode(page)) {
    // the season's latest game with film plays, said as such
    await oneFrame(page, "smith26mich");
    await expect(page.getByTestId("cl-panel").getByTestId("cl-sel-head")).toHaveText("Jeremiah Smith vs Michigan");
  }
  await shot(page, "season-2026", info.project.name);
  await page.getByTestId("cl-older-reel").click();
  await expect(page).toHaveURL(/season=2025/);
  await expect(page.getByTestId("cl-log-title")).toHaveText("2025 game log");
});

test("Production: Season totals / Game log, each season by its year; a prospect with no log keeps the older page", async ({ page }) => {
  await page.goto(SMITH);
  await expect(page.getByTestId("pr-prod-tabs-log")).toHaveAttribute("aria-pressed", "true");
  await page.getByTestId("pr-prod-tabs-totals").click();
  await expect(page).toHaveURL(/prod=totals/);
  await expect(page.getByTestId("pr-totals-year")).toHaveText("2026 season");
  await expect(page.getByTestId("pr-sheet-stats")).toContainText("Receiving");
  const seasons = page.getByTestId("pr-seasons").locator("li");
  await expect(seasons).toHaveCount(2);
  await expect(seasons.nth(1)).toContainText("2025");
  await expect(seasons.nth(1)).toContainText("13 games with stats · 2 with film · 87 rec · 1,243 yds · 12 TD");
  await expect(page.getByTestId("cl-view")).toHaveCount(0);
  await expect(page.locator("iframe")).toHaveCount(0);
  await page.getByTestId("pr-game-log").click();
  await expect(page.getByTestId("cl-log-title")).toBeVisible();
  // the ranking boxes stay
  await expect(page.getByTestId("pr-profile-ranks")).toBeVisible();
});

test("the College Film Room: the player-season list first; a prospect opens his reel and log; a game search stays grouped", async ({ page }, info) => {
  await page.goto(`/film?level=college&${CTX}`);
  const list = page.getByTestId("film-college-row");
  await expect(page.getByTestId("film-college-count")).toHaveText("4 of 4 prospect seasons with film");
  await expect(list.first()).toContainText("Jeremiah Smith");
  await expect(list.first().getByTestId("film-college-season")).toHaveText("2025 season");
  await expect(list.first()).toContainText("Season reel · 2 games with film");
  await noSideScroll(page);
  await shot(page, "room-list", info.project.name);
  // a filter: the list again, from the API's facets
  if (sheetMode(page)) await page.getByTestId("film-filters-toggle").click();
  await page.getByTestId("film-school").selectOption("Ohio State");
  await expect(page).toHaveURL(/school=Ohio\+State/);
  await expect(list).toHaveCount(2);
  await list.first().click();
  await expect(page).toHaveURL(/player=2027(%3A|:)5079720/);
  await expect(page).toHaveURL(/season=2025/);
  await expect(page.getByTestId("film-player-name")).toHaveText("Jeremiah Smith");
  await expect(page.getByTestId("cl-log-title")).toHaveText("2025 game log");
  await expect(page.getByTestId("film-prospect")).toHaveAttribute("href", "/prospects/2027/5079720-jeremiah-smith?season=2025"); // the season on screen goes along
  await row(page, "Minnesota").getByTestId("cl-watch").click();
  await oneFrame(page, "qokZfHPgVa4");
  await expect((sheetMode(page) ? page.getByTestId("cl-sheet") : page.getByTestId("cl-panel")).getByTestId("cl-sel-line")).toHaveText("W 42–3 · 7 rec · 67 yds · 2 TD");
  await shot(page, "room-player", info.project.name);
  await page.goBack();
  await page.getByTestId("film-college-back").click();
  await expect(page).not.toHaveURL(/player=/);
  await expect(list).toHaveCount(2); // the school filter is kept
  // an explicit game search: the grouped view
  await page.goto(`/film?level=college&${CTX}&opponent=Texas`);
  await expect(page.getByTestId("film-count")).toHaveText("1 of 1 shown");
  await expect(page.getByTestId("film-list").getByTestId("film-row").first()).toContainText("Jeremiah Smith");
});

test("2026: a game with two uploads offers a selector; a condensed-only game is not film of him; an unresolved clip stays apart", async ({ page }, info) => {
  await page.goto(`${SMITH}&season=2026`);
  await expect(page.getByTestId("cl-log-title")).toHaveText("2026 game log");
  await expect(page.getByTestId("cl-filter-film")).toHaveText("With film (2)"); // Indiana, Michigan — not Northwestern
  const michigan = row(page, "Michigan");
  await expect(michigan.getByTestId("cl-multi")).toHaveText("2 videos");
  // Northwestern: only a team broadcast — no Watch, a dash, and the broadcast under "Condensed game"
  const nw = row(page, "Northwestern");
  await expect(nw).toHaveAttribute("data-film", "0");
  await expect(nw.getByTestId("cl-watch")).toHaveCount(0);
  await expect(nw.getByTestId("cl-nofilm")).toHaveText("—");
  await expect(page.getByTestId("cl-condensed")).toContainText("vs Northwestern");
  await expect(page.getByTestId("cl-condensed")).toContainText("Ohio State Football");
  await expect(page.getByTestId("cl-other-film")).toContainText("Jeremiah Smith is a cheat code");
  await expect(page.getByTestId("cl-other-film")).toContainText("Game not identified");
  // two uploads of one game: the lead plays, the other is one pick away (in place: Back still leaves the game)
  await michigan.getByTestId("cl-watch").click();
  await expect(page).toHaveURL(new RegExp(`vs=${MICHIGAN_2026}`));
  await oneFrame(page, "smith26mich");
  const where = sheetMode(page) ? page.getByTestId("cl-sheet") : page.getByTestId("cl-panel");
  await expect(where.getByTestId("cl-sel-line")).toHaveText("W 45–0 · 8 rec · 90 yds · 3 TD");
  const pick = where.getByTestId("cl-source-select");
  await expect(pick.locator("option")).toHaveCount(2);
  await expect(pick.locator("option").nth(1)).toContainText("Football Junkies");
  await pick.selectOption("smith26mic2");
  await expect(page).toHaveURL(/v=smith26mic2/);
  await oneFrame(page, "smith26mic2");
  await expect(where.getByTestId("cl-film-uploader")).toContainText("Uploaded by Football Junkies on YouTube");
  await shot(page, "michigan-two-sources", info.project.name);
  await page.goBack();
  await expect(page).not.toHaveURL(/vs=/);
  // the condensed game plays labelled as a team broadcast
  await page.getByTestId("cl-condensed-watch").click();
  await oneFrame(page, "osu26nwcond");
  await expect((sheetMode(page) ? page.getByTestId("cl-sheet") : page.getByTestId("cl-panel")).getByTestId("cl-sel-condensed")).toContainText("Condensed game");
});

test("one total per season: the 2026 card and Season totals read the box scores, not the board's play-file line", async ({ page }) => {
  await page.goto(SMITH);
  const card = page.getByTestId("pr-season-line");
  await expect(card).toHaveText("94 catches, 1,572 yds, 20 TD in 12 games · from box scores");
  await expect(page.getByTestId("pr-profile-ranks")).not.toContainText("1,582");
  await page.getByTestId("pr-prod-tabs-totals").click();
  await expect(page.getByTestId("pr-totals-year")).toHaveText("2026 season");
  await expect(page.getByTestId("pr-production")).toContainText("12 games with stats · from box scores");
  await expect(page.getByTestId("pr-sheet-stats")).toContainText("1,572");
  await expect(page.getByTestId("pr-production")).not.toContainText("1,582");
  const seasons = page.getByTestId("pr-seasons").locator("li");
  await expect(seasons.nth(0)).toContainText("12 games with stats · 2 with film · 94 rec · 1,572 yds · 20 TD");
  await expect(seasons.nth(1)).toContainText("13 games with stats · 2 with film · 87 rec · 1,243 yds · 12 TD");
});

// ---- the grouped college Film Room: a team broadcast is its own group of kind "condensed" (t:…), labelled Condensed
// game and never one of his games. The groups fixture (film_college.json) gains one broadcast in this test only.
const NW_CONDENSED: RawFilm = {
  video_id: "osu26nwcond",
  level: "college",
  section: "condensed",
  title: "Ohio State vs Northwestern | Condensed Game (fixture)",
  channel: "Ohio State Football",
  channel_id: "UCoooooooooooooooooooooo",
  published: "2026-11-15",
  season: 2026,
  phase: "regular",
  week: null,
  game_id: "401858522",
  game_date: "2026-11-14",
  opponent: "Northwestern",
  team: "Ohio State",
  scope: "game",
  coverage: "highlights",
  coverage_words: "Game highlights",
  embed: true,
  playback: "untested",
  player: { gsis_id: null, class_year: 2027, athlete_id: "5079720", name: "Jeremiah Smith", position: "WR", team: null, school: "Ohio State" },
  // the rest of an API item, shaped like film_college.json's
  kind: "film",
  channel_url: "https://www.youtube.com/channel/UCoooooooooooooooooooooo",
  length: "21:40",
  duration_s: 1300,
  verified: false,
  embed_url: "https://www.youtube-nocookie.com/embed/osu26nwcond",
  watch_url: "https://www.youtube.com/watch?v=osu26nwcond",
  markers: [],
  source_priority: 50,
  angle: null,
  tags: [],
};
test("the grouped room: a condensed broadcast is a Condensed game group, never one of his games", async ({ page, context }) => {
  await context.route(/\/api\/film\/groups\?/, (route) =>
    route.fulfill({ contentType: "application/json", body: filmGroups(new URL(route.request().url()).searchParams, [NW_CONDENSED]) ?? "{}" }),
  );
  await page.goto(`/film?level=college&${CTX}&opponent=Northwestern`);
  const rows = page.getByTestId("film-list").getByTestId("film-row");
  await expect(rows).toHaveCount(1);
  await expect(rows.first()).toHaveAttribute("data-key", "t:2027:5079720:2026:401858522");
  await expect(rows.first()).toContainText("Condensed game · Ohio State Football");
  await rows.first().click();
  await expect(page.getByTestId("film-condensed-note")).toContainText("Condensed game — a whole-team broadcast of vs Northwestern");
  await expect(page.getByTestId("film-material")).toContainText("Condensed game");
  await oneFrame(page, "osu26nwcond");
  // his Texas game: the broadcast is not among "Other games of Jeremiah Smith"; it stands apart
  await page.goto(`/film?level=college&${CTX}&opponent=Texas`);
  await rows.first().click();
  await expect(page.getByTestId("film-more-list")).not.toContainText("Northwestern");
  await expect(page.getByTestId("film-more-condensed")).toContainText("vs Northwestern");
});

// ---- owner review § 3: a game or reel link names the season it was made in. The default season moves when a newer
// reel arrives; a saved 2025 link must keep opening the 2025 game (never the newer default season's log).
const LOG_API = /\/api\/prospects\/2027\/5079720\/log(\?|$)/;
const fixtureJson = (name: string) => JSON.parse(readFileSync(join(import.meta.dirname, "..", "..", "fixtures", name), "utf8"));

test("a saved 2025 game link still opens the 2025 game after a 2026 reel arrives (the season is pinned)", async ({ page, context }) => {
  await page.goto(SMITH); // no season asked: the API's default (2025) resolves
  await expect(page.getByTestId("cl-log-title")).toHaveText("2025 game log");
  await expect(page).not.toHaveURL(/season=/);
  await row(page, "Washington").getByTestId("cl-watch").click();
  await expect(page).toHaveURL(new RegExp(`vs=${WASHINGTON}`));
  await expect(page).toHaveURL(/season=2025/); // pinned although the visitor never touched the season
  const saved = page.url();
  // the reel link is pinned too
  if (sheetMode(page)) await page.getByTestId("cl-sheet-close").click();
  else expect(await page.getByTestId("pr-watch-reel").getAttribute("href")).toMatch(/season=2025/);

  // a 2026 season reel arrives: the default season is now 2026 (2025 still answers when asked by its year)
  const y26 = fixtureJson("college_log_2027_5079720_2026.json");
  const reel26 = { ...y26.older_reel.item, video_id: "smith26reel", season: 2026, title: "Jeremiah Smith 2026 Season Highlights", group_key: "s:2027:5079720:college:2026:season" };
  const newDefault = {
    ...y26,
    season_explicit: false,
    featured: { season: 2026, item: reel26, alternates: [], link_only: false },
    older_reel: null,
    seasons: y26.seasons.map((s: { season: number }) => (s.season === 2026 ? { ...s, has_reel: true } : s)),
  };
  await context.route(LOG_API, (route) => {
    const season = new URL(route.request().url()).searchParams.get("season");
    if (!season) return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(newDefault) });
    if (season === "2026") return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ ...newDefault, season_explicit: true }) });
    return route.fallback(); // 2025: the recorded answer
  });
  // the change took: an unpinned page now opens on 2026
  await page.goto(SMITH);
  await expect(page.getByTestId("cl-log-title")).toHaveText("2026 game log");
  // the saved link: still the 2025 Washington game, 8/81/1
  await page.goto(saved);
  await expect(page.getByTestId("cl-log-title")).toHaveText("2025 game log");
  await expect(page.getByTestId("cl-missing-game")).toHaveCount(0);
  const where = sheetMode(page) ? page.getByTestId("cl-sheet") : page.getByTestId("cl-panel");
  await expect(where.getByTestId("cl-sel-head")).toHaveText("Jeremiah Smith at Washington");
  await expect(where.getByTestId("cl-sel-line")).toHaveText("W 24–6 · 8 rec · 81 yds · 1 TD");
  await oneFrame(page, "uhhIivA-4wE");
});

test("season, game and video go along between the Film Room and the prospect page, both ways", async ({ page }) => {
  await page.goto(`/film?level=college&player=2027:5079720&${CTX}`); // no season asked
  await expect(page.getByTestId("cl-log-title")).toHaveText("2025 game log");
  await row(page, "Washington").getByTestId("cl-watch").click();
  await expect(page).toHaveURL(/season=2025/);
  const toProfile = await page.getByTestId("film-prospect").getAttribute("href");
  expect(toProfile).toMatch(/^\/prospects\/2027\/5079720-jeremiah-smith\?/);
  const q1 = new URL(toProfile!, "http://x").searchParams;
  expect([q1.get("season"), q1.get("vs"), q1.get("v")]).toEqual(["2025", WASHINGTON, "uhhIivA-4wE"]);
  await page.goto(`${toProfile}&${CTX}`);
  const where = () => (sheetMode(page) ? page.getByTestId("cl-sheet") : page.getByTestId("cl-panel"));
  await expect(where().getByTestId("cl-sel-head")).toHaveText("Jeremiah Smith at Washington");
  await oneFrame(page, "uhhIivA-4wE");
  // and back: the Film Room link from the profile keeps them
  const toRoom = await page.getByTestId("pr-film-room-top").getAttribute("href");
  const q2 = new URL(toRoom!, "http://x").searchParams;
  expect([q2.get("level"), q2.get("player"), q2.get("season"), q2.get("vs"), q2.get("v")]).toEqual(["college", "2027:5079720", "2025", WASHINGTON, "uhhIivA-4wE"]);
  await page.goto(`${toRoom}&${CTX}`);
  await expect(page.getByTestId("cl-log-title")).toHaveText("2025 game log");
  await expect(where().getByTestId("cl-sel-head")).toHaveText("Jeremiah Smith at Washington");
  // a 2026 game opened in the room keeps 2026 on the way to the profile
  await page.goto(`/film?level=college&player=2027:5079720&season=2026&${CTX}`);
  await expect(page.getByTestId("cl-log-title")).toHaveText("2026 game log");
  expect(new URL((await page.getByTestId("film-prospect").getAttribute("href"))!, "http://x").searchParams.get("season")).toBe("2026");
});

test("a played game with no box line says No stat line in the row and the selection, never 0 or blank", async ({ page, context }) => {
  const d = fixtureJson("college_log_2027_5079720.json");
  d.rows = d.rows.map((r: { game_id: string }) => (r.game_id === WASHINGTON ? { ...r, status: "played", status_words: null, stats: null } : r));
  await context.route(LOG_API, (route) =>
    new URL(route.request().url()).searchParams.get("season") ? route.fallback() : route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(d) }),
  );
  await page.goto(`${SMITH}&vs=${WASHINGTON}&v=uhhIivA-4wE`);
  await expect(row(page, "Washington").getByTestId("cl-status")).toHaveText("No stat line");
  const where = sheetMode(page) ? page.getByTestId("cl-sheet") : page.getByTestId("cl-panel");
  await expect(where.getByTestId("cl-sel-line")).toHaveText("W 24–6 · No stat line");
});
