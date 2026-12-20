// DY-3 (Iteration 39): the card's dynasty sentence — on the drawer's Overview (by the roster line) and on the full
// page — the source's number with its name and date; a card without one draws nothing (never a 0). The fixture API
// (serveFixtures) with Justin Jefferson's card in League of Scrubs carrying a `dynasty` field of the API's shape.
import { expect, test, type BrowserContext } from "@playwright/test";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { FIXTURES, SCRUBS, serveFixtures } from "../fixtures";

const JJ = "00-0036322"; // Justin Jefferson (a fixture card)
const DYN = {
  words: "Dynasty value 7,912 in one quarterback (WR3 by the experts' consensus; 7,401 in superflex). DynastyProcess, from FantasyPros, 11 Dec 2026.",
  value: 7912,
  value_1qb: 7912,
  value_sf: 7401,
  flavour: "1qb",
  league_flavour: "1qb",
  name: "Justin Jefferson",
  position: "WR",
  source: { name: "DynastyProcess", url: "https://github.com/DynastyProcess/data", scrape_date: "2026-12-11", date_words: "11 Dec 2026" },
};

async function cardWith(context: BrowserContext, extra: Record<string, unknown>) {
  await serveFixtures(context);
  const card = JSON.parse(readFileSync(join(FIXTURES, "player", `${SCRUBS}_${JJ}.json`), "utf8")) as Record<string, unknown>;
  await context.route(new RegExp(`/api/player/${JJ}\\?`), (route) =>
    route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ ...card, ...extra }) }),
  );
}

test("the drawer's Overview and the full page say the dynasty sentence (in a dynasty league, under “Dynasty · WR3”)", async ({ page, context }) => {
  // ISAF player profiles r2: dynasty value is a follow-up, and only in a dynasty league (no market words in redraft)
  await cardWith(context, { dynasty: DYN, league_type: "dynasty" });
  await page.goto(`/players?league=${SCRUBS}&team=2&pane=${JJ}`);
  const pane = page.getByTestId("pane");
  await expect(pane.getByTestId("pane-card")).toBeVisible();
  await pane.getByTestId("pane-followups-dynasty").getByText("Dynasty · WR3").click();
  await expect(pane.getByTestId("pane-dynasty-line")).toHaveText(DYN.words);
  await page.goto(`/player/${JJ}?league=${SCRUBS}&team=2`);
  await page.getByTestId("player-followups-dynasty").getByText("Dynasty · WR3").click();
  await expect(page.getByTestId("player-dynasty-line")).toHaveText(DYN.words);
});

test("a redraft league: no dynasty value on the card", async ({ page, context }) => {
  await cardWith(context, { dynasty: DYN, league_type: "redraft" });
  await page.goto(`/players?league=${SCRUBS}&team=2&pane=${JJ}`);
  await expect(page.getByTestId("pane").getByTestId("pane-card")).toBeVisible();
  await expect(page.getByTestId("pane-followups-dynasty")).toHaveCount(0);
  await expect(page.getByTestId("pane-dynasty-line")).toHaveCount(0);
});

test("no value in the answer: nothing drawn, never a 0", async ({ page, context }) => {
  await cardWith(context, { dynasty: null });
  await page.goto(`/players?league=${SCRUBS}&team=2&pane=${JJ}`);
  const pane = page.getByTestId("pane");
  await expect(pane.getByTestId("pane-card")).toBeVisible();
  await expect(pane.getByTestId("pane-dynasty-line")).toHaveCount(0);
  await page.goto(`/player/${JJ}?league=${SCRUBS}&team=2`);
  await expect(page.getByTestId("player-roster-line").or(page.getByTestId("player-header"))).toBeVisible();
  await expect(page.getByTestId("player-dynasty-line")).toHaveCount(0);
});
