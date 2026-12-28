// UH-2: the defense's absences in the matchup evidence, on Compare, on the board's opened row, on the cornerback cards and
// in the player card's matchup section. The line is the API's own words (league_lab.defense_out, pinned in
// tests/test_defense_out.py), laid over IF-3's and IN-3's recordings, so no recording is made again for one field.
import { expect, test, type BrowserContext, type Page, type Route } from "@playwright/test";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { SCRUBS, serveFixtures } from "../fixtures";

type Saved = Record<string, { status: number; body: unknown }>;
const read = (f: string) => JSON.parse(readFileSync(join(import.meta.dirname, "..", "..", "fixtures", f), "utf8")) as Saved;
const saved: Saved = { ...read("in3/api_in3.json"), ...read("if3/api_if3.json") };
const WILLIAMS = "00-0037240";
const TUTEN = "00-0040719";
const OUT = {
  method: "do1.0",
  starters_out: 2,
  corners_out: 2,
  situations: ["corner", "top_corner"],
  missing: [
    { gsis_id: "00-0036944", name: "Jaycee Horn", role: "top corner", starter: true },
    { gsis_id: "00-0035277", name: "Mike Jackson", role: "corner", starter: true },
  ],
  effect: { situation: "corner", n: 868, points: 0.9, lo: 0.3, hi: 1.4, clear: true, seasons: "2017–2026" },
  who_words: "Carolina is without Jaycee Horn (top corner) and Mike Jackson (corner).",
  history_words:
    "Against a defense missing at least one starting corner, wide receivers have finished 0.9 points better against our projection than in other games (868 team-games, 2017–2026).",
  treatment_words: "History, not a change to his projection.",
  detail: "95% interval +0.3 to +1.4 points in reference scoring, players projected as starters.",
  built_at: null,
};

/** The recorded answers with the line on receivers' evidence only (as the API: never a running back's). */
function lay(v: unknown): unknown {
  if (Array.isArray(v)) return v.map(lay);
  if (!v || typeof v !== "object") return v;
  const o = Object.fromEntries(Object.entries(v as Record<string, unknown>).map(([k, x]) => [k, lay(x)]));
  const ev = o.matchup_evidence as Record<string, unknown> | null | undefined;
  if (ev) o.matchup_evidence = { ...ev, defense_out: ev.position === "WR" ? OUT : null };
  return o;
}
async function api(context: BrowserContext) {
  await serveFixtures(context);
  await context.route(/\/api\/(compare|matchups|player\/)/, (route: Route) => {
    const u = new URL(route.request().url());
    const q = [...u.searchParams.entries()].sort(([a], [b]) => a.localeCompare(b));
    const hit = saved[u.pathname + (q.length ? `?${new URLSearchParams(q).toString()}` : "")];
    return hit ? route.fulfill({ status: hit.status, contentType: "application/json", body: JSON.stringify(lay(hit.body)) }) : route.fallback();
  });
}
async function noSideways(page: Page) {
  const { sw, iw } = await page.evaluate(() => ({ sw: document.documentElement.scrollWidth, iw: window.innerWidth }));
  expect(sw, "page wider than the screen").toBeLessThanOrEqual(iw);
}
const shot = (page: Page, name: string, project: string) => page.screenshot({ path: join(process.env.SHOTS_DIR ?? "e2e/.out", `uh2-${name}-${project}.png`), fullPage: true });

test.beforeEach(async ({ context, page }, info) => {
  await api(context);
  if (info.project.name === "phone") await page.setViewportSize({ width: 375, height: 812 });
});

test("Compare: the receiver's side says who is missing, the sample and that it is history; the back's side has no line", async ({ page }, info) => {
  await page.goto(`/compare?league=${SCRUBS}&team=6&a=${WILLIAMS}&b=${TUTEN}`);
  const a = page.getByTestId("compare-evidence-a");
  const line = a.getByTestId("defense-out");
  await expect(line).toHaveCount(1);
  await expect(line).toHaveAttribute("data-count", "2");
  await expect(line).toContainText("Carolina is without Jaycee Horn (top corner) and Mike Jackson (corner).");
  await expect(line).toContainText("868 team-games");
  await expect(line).toContainText("History, not a change to his projection.");
  await a.getByText("The evidence").click();
  await expect(a.getByTestId("evidence-defense-out")).toContainText("95% interval");
  await expect(page.getByTestId("compare-evidence-b")).toBeVisible();
  await expect(page.getByTestId("compare-evidence-b").getByTestId("defense-out")).toHaveCount(0);
  await noSideways(page);
  await shot(page, "compare", info.project.name);
});

test("the board: the opened row carries the line and the way to the same defense's front", async ({ page }, info) => {
  await page.goto("/matchups?league=ref:half");
  await page.getByTestId("board-row-open").first().click();
  const detail = page.getByTestId("board-detail");
  await expect(detail.getByTestId("defense-out")).toBeVisible();
  await expect(detail.getByTestId("board-trenches-link")).toHaveAttribute("href", /panel=trenches/);
  await noSideways(page);
  await shot(page, "board", info.project.name);
});

test("the player card's matchup section says it too", async ({ page }) => {
  await page.goto(`/compare?league=${SCRUBS}&team=6&a=${WILLIAMS}&b=${TUTEN}&pane=${WILLIAMS}&from=compare`);
  await expect(page.getByTestId("pane-section-projection")).toContainText("Carolina is without Jaycee Horn (top corner)");
});
