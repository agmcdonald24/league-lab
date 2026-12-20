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

// ---- DY-8b round 3: the Film Room's own checks moved to e2e/dy8b/room.spec.ts (the room is grouped by player-game now)

test("the NFL drawer and the full page: his latest game with film, a week picker of film weeks only, the line apart", async ({ page }, info) => {
  await page.goto(`/players?league=${TEST_LEAGUE}&team=3&pane=00-0034857`);
  await expect(page.getByTestId("pane")).toBeVisible();
  // DY-8b round 3: the Overview's first screen says the film ("Watch film · Week 14 vs CIN"); one tap opens the Film tab.
  // Owner request: the Overview leads with the clip itself (one frame on screen)
  await expect(page.getByTestId("drawer-overview")).toBeVisible();
  // ISAF r2: the clip and ONE credit line ("<creator> · W14 · CIN · YouTube ↗"); no Watch button — the Film tab is beside it
  await expect(page.getByTestId("pane-watch-film")).toHaveCount(0);
  await expect(page.getByTestId("pane-lead-watch")).toContainText("W14 · CIN · YouTube");
  await oneFrame(page, "o0asGzaUTO8");
  await page.getByTestId("drawer-tab-film").click();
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
  await expect(page.getByTestId("player-lead-now")).toBeVisible(); // ISAF r2: it plays in the shared top
  await expect(page.getByTestId("player-film-now")).toBeVisible(); // the catalogue's credit
  await page.getByTestId("player-film").scrollIntoViewIfNeeded();
  await shot(page, "player-page", info.project.name);
});
