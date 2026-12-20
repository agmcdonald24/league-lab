// ISAF player profiles r2: before / after captures for a human (deviceScaleFactor 2) — Parker Washington in Forever
// Unclean (dynasty), the drawer from Team and the full page, at 390 × 844 and 1300 × 900. Only when ISAF_SHOTS_DIR is
// set (FIXTURES_PORT may point at another build, e.g. the one before a change):
//   ISAF_SHOTS_DIR=/tmp/shots ISAF_SHOTS_TAG=after npx playwright test -c playwright.fixtures.config.ts e2e/isaf-card/shots.spec.ts --project=desktop
import { test } from "@playwright/test";
import { join } from "node:path";
import { DYNASTY, serveFixtures } from "../fixtures";
import { serveDecisions } from "../decisions-fixtures";

const DIR = process.env.ISAF_SHOTS_DIR;
const TAG = process.env.ISAF_SHOTS_TAG ?? "after";
const PW = "00-0038606";
test.skip(!DIR, "captures only when ISAF_SHOTS_DIR is set");

for (const [w, h] of [
  [390, 844],
  [1300, 900],
] as const) {
  test(`Washington dynasty at ${w}×${h}: drawer and full page (${TAG})`, async ({ browser }) => {
    const context = await browser.newContext({ viewport: { width: w, height: h }, deviceScaleFactor: 2, isMobile: w < 500, hasTouch: w < 500, serviceWorkers: "block", baseURL: test.info().project.use.baseURL });
    await context.route(/youtube-nocookie\.com|i\.ytimg\.com/, (r) => r.abort());
    await serveFixtures(context);
    await serveDecisions(context);
    const page = await context.newPage();
    await page.goto(`/team?league=${DYNASTY}&team=12&pane=${PW}`);
    await page.getByTestId("pane").waitFor();
    await page.getByTestId("pane-card").or(page.getByTestId("pane-card")).first().waitFor();
    await page.waitForTimeout(1200);
    await page.screenshot({ path: join(DIR!, `${TAG}-drawer-${w}x${h}.png`) });
    await page.goto(`/player/${PW}?league=${DYNASTY}&team=12`);
    await page.getByTestId("player-header").waitFor();
    await page.waitForTimeout(1500);
    await page.screenshot({ path: join(DIR!, `${TAG}-page-${w}x${h}.png`) });
    await page.screenshot({ path: join(DIR!, `${TAG}-page-${w}x${h}-full.png`), fullPage: true });
    await context.close();
  });
}
