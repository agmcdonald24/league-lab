// ---- PR 3 (ISAF Mobile Navigation): My Picks on fixtures (web/fixtures/team-picks_<league>_<team>.json, recorded by
// api/tests/test_pr3_team_picks.py with production's team names). Mounted here on the Dynasty screen's "Pick prices"
// view (the Team screen mounts it at <!-- MY-PICKS-MOUNT -->). The regression case: Shake & Bake (house dynasty, team 12)
// sent its own 2027 3rd to Taco Corp. and holds Them GriDDy Njigba's 2027 3rd — the net is unchanged and both still
// show. Each pick opens its class board in the league's format; ▶ the class's film. Never on a redraft league.
import { expect, test } from "@playwright/test";
import { mkdirSync } from "node:fs";
import { join } from "node:path";
import {
  DYNASTY,
  serveFixtures,
  TEST_LEAGUE,
  type FixtureApi,
} from "../fixtures";

const SHOTS = process.env.SHOTS_DIR ?? join(import.meta.dirname, "..", ".out");
mkdirSync(SHOTS, { recursive: true });
let api: FixtureApi;
test.beforeEach(async ({ context }) => {
  api = await serveFixtures(context);
});

test("My Picks: origin shown when the count is unchanged, the traded-away pick, the class board and film", async ({
  page,
}, info) => {
  await page.goto(`/dynasty?league=${DYNASTY}&team=12&view=picks`);
  const card = page.getByTestId("my-picks");
  await expect(card).toBeVisible();
  await expect(card.getByTestId("my-picks-format")).toHaveText(
    "Superflex boards",
  );
  const s27 = card.locator(
    '[data-testid="my-picks-season"][data-season="2027"]',
  );
  await expect(s27.getByTestId("my-picks-summary")).toHaveText(
    "4 picks · 1 acquired · 1 traded away · net even",
  );
  const acquired = s27.locator(
    '[data-testid="my-pick"][data-origin="acquired"]',
  );
  await expect(acquired).toHaveCount(1);
  await expect(acquired).toContainText("2027 3rd");
  await expect(acquired.getByTestId("my-pick-origin")).toHaveText(
    "· from Them GriDDy Njigba’s",
  );
  await expect(s27.getByTestId("my-pick-away")).toHaveText(
    /Own 2027 3rd\s*→\s*traded to\s*Taco Corp\./,
  );
  await expect(
    s27.locator('[data-testid="my-pick"][data-origin="own"]'),
  ).toHaveCount(3);
  await expect(card.locator('[data-testid="my-picks-season"]')).toHaveCount(3);
  await expect(card.getByTestId("my-pick-uncertain")).toHaveCount(0);
  await card.screenshot({
    path: join(SHOTS, `pr3-my-picks-${info.project.name}.png`),
  });
  // the touch targets
  const box = await acquired.getByTestId("my-pick-board").boundingBox();
  expect(box!.height).toBeGreaterThanOrEqual(44);
  // film: the 2027 class in the Film Room
  await expect(acquired.getByTestId("my-pick-film")).toHaveAttribute(
    "href",
    "/film?level=college&class_year=2027",
  );
  // the class board in the league's format
  await acquired.getByTestId("my-pick-board").click();
  await expect(page).toHaveURL(/\/prospects\?class=2027&format=superflex/);
  await expect(page.getByTestId("prospects")).toBeVisible();
});

test("My Picks: nothing on a redraft league", async ({ page }) => {
  await page.goto(`/dynasty?league=${TEST_LEAGUE}&team=3&view=picks`);
  await expect(page.getByTestId("dynasty-picks")).toBeVisible();
  await expect
    .poll(() => api.calls.some((c) => c.startsWith("/api/team/picks")))
    .toBe(true); // asked, answered not_dynasty
  await expect(page.getByTestId("my-picks")).toHaveCount(0);
});
