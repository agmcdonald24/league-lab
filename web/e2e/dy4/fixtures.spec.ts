// ---- DY-4 (Iteration 39): the dynasty market's price on both trade calculators, beside the verdict and never in it.
// The league calculator replays web/fixtures/trades_evaluate_* (each carries `dynasty`, DynastyProcess's totals in the
// league's flavour); the free calculator replays IQ-4's recorded answer with a hand-built `dynasty` block.
import { expect, test, type BrowserContext } from "@playwright/test";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { DYNASTY, FIXTURES, serveFixtures } from "../fixtures";
import { serveDecisions } from "../decisions-fixtures";

type Recorded = Record<string, { status: number; body: unknown }>;
const FX = join(import.meta.dirname, "..", "..", "fixtures");
const iq4 = JSON.parse(readFileSync(join(FX, "iq4", "api_iq4.json"), "utf8")) as Recorded;
const CALC_KEY = "/api/trade-calc/free?get=00-0036555&give=00-0033873&league=ref%3Ahalf";
// eslint-disable-next-line @typescript-eslint/no-explicit-any -- fixture JSON, read as written
const ev = JSON.parse(readFileSync(join(FIXTURES, `trades_evaluate_${DYNASTY}_12_1_11563_6904.json`), "utf8")) as any;

const DYN = {
  flavour: "1qb", flavour_words: "one quarterback", give: 6846, get: 2210, lean: "give",
  words: "The dynasty market says you give more. You give 6,846, you get 2,210 in one quarterback dynasty value (DynastyProcess, from FantasyPros, 11 Dec 2026).",
  players: {}, unknown: [],
  source: { name: "DynastyProcess", url: "https://github.com/DynastyProcess/data", scrape_date: "2026-12-11", date_words: "11 Dec 2026" },
};

async function freeApi(context: BrowserContext): Promise<void> {
  await serveFixtures(context);
  await context.route(/\/api\/trade-calc\/free/, (route) =>
    route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ ...(iq4[CALC_KEY].body as object), dynasty: DYN }) }),
  );
}

test("the league calculator: a fourth line, Dynasty value, with the market's totals and its source; bars in the details", async ({ page, context }) => {
  await serveFixtures(context);
  await serveDecisions(context);
  await page.goto(`/trade-calc?league=${DYNASTY}&team=12&partner=1&give=11563&get=6904`);
  await expect(page.getByTestId("verdict")).toHaveText(ev.verdict);
  const line = page.getByTestId("apart-dynasty");
  await expect(line).toContainText("Dynasty value");
  await expect(line).toContainText(`(the dynasty market's long-run price, ${ev.dynasty.flavour_words}, not part of the verdict): you give ${ev.dynasty.give.toLocaleString("en-US")}, you get ${ev.dynasty.get.toLocaleString("en-US")}.`);
  await expect(line).toContainText("DynastyProcess, from FantasyPros, 11 Dec 2026.");
  // the market line (our season value) is still its own line, a different number
  await expect(page.getByTestId("apart-market")).toContainText(`you give ${ev.market.give}, you get ${ev.market.get}`);
  await page.getByTestId("why").locator("summary").click();
  const detail = page.getByTestId("dynasty");
  await expect(detail).toContainText(`Dynasty value · ${ev.dynasty.flavour_words}`);
  await expect(detail.getByTestId("bar-value").first()).toHaveText(ev.dynasty.give.toLocaleString("en-US"));
  await expect(detail.getByTestId("dynasty-words")).toHaveText(ev.dynasty.words);
});

test("the free calculator: one Dynasty value line under the verdict, never in it", async ({ page, context }) => {
  await freeApi(context);
  await page.goto("/trade-calc?league=ref:half&give=00-0033873&get=00-0036555");
  await expect(page.getByTestId("ft-words")).toBeVisible();
  await expect(page.getByTestId("ft-dynasty")).toContainText("Dynasty value (one quarterback, not part of the verdict): The dynasty market says you give more. You give 6,846, you get 2,210");
  await expect(page.getByTestId("ft-words")).not.toContainText("dynasty");
});
