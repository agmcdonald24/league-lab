// ISAF brief B · Player Matchups: "Fantasy points allowed to WR" as the unit, the rank un-inverted where it is safe
// ("3rd fewest · Difficult" for 30th-most of 32 with no tie), the original rank and direction for ties and incomplete
// samples, scoring / weeks / caveats in a disclosure. The pure wording (components/matchups/allowedRank.ts) is checked
// directly (the repo's convention for pure TS: a dynamic import inside a Playwright test); the screen on fixtures
// (e2e/fixtures.ts) at 390 / 320 px and 1300 px. Screenshots: SHOTS_DIR (default e2e/.out).
import { expect, test, type Page } from "@playwright/test";
import { mkdirSync } from "node:fs";
import { join } from "node:path";
import { DYNASTY, serveFixtures } from "../fixtures";

const SHOTS = process.env.SHOTS_DIR ?? join(import.meta.dirname, "..", ".out");
mkdirSync(SHOTS, { recursive: true });

type Cell = { defense: string; position: string; rank: number | null; games: number | null };
/** A full field of 32 at one position: ranks 1..32, every defense 13 games (some 14: one bye apart). */
const field = (pos = "WR", over: (c: Cell, i: number) => Cell = (c) => c): Cell[] =>
  Array.from({ length: 32 }, (_, i) => over({ defense: `D${i + 1}`, position: pos, rank: i + 1, games: i < 2 ? 14 : 13 }, i));

test.describe("allowedRank (pure)", () => {
  test("no ties, complete: 30th-most of 32 reads 3rd fewest; the nearer end otherwise", async () => {
    const { readRank, allowedRankShort, allowedSentence, allowedUnit, canInvert } = await import("../../src/components/matchups/allowedRank");
    const cells = field();
    const at = (rank: number) => readRank(cells[rank - 1], cells);
    expect(at(30)).toEqual({ rank: 30, n: 32, tied: false, complete: true });
    expect(canInvert(at(30))).toBe(true);
    expect(allowedRankShort(at(30))).toBe("3rd fewest"); // inverted rank = N − rank + 1 = 3
    expect(allowedRankShort(at(3))).toBe("3rd most");
    expect(allowedRankShort(at(16))).toBe("16th most"); // ≤ (N+1)/2 counts from the most
    expect(allowedRankShort(at(17))).toBe("16th fewest");
    expect(allowedRankShort(at(22))).toBe("11th fewest");
    expect(allowedUnit("WR")).toBe("Fantasy points allowed to WR");
    expect(allowedSentence(at(30), "WR")).toBe("allows the 3rd fewest fantasy points to WR");
  });

  test("rank 1 and rank N: Most and Fewest", async () => {
    const { readRank, allowedRankShort, allowedSentence } = await import("../../src/components/matchups/allowedRank");
    const cells = field();
    expect(allowedRankShort(readRank(cells[0], cells))).toBe("Most");
    expect(allowedRankShort(readRank(cells[31], cells))).toBe("Fewest");
    expect(allowedSentence(readRank(cells[0], cells), "RB")).toBe("allows the most fantasy points to RB");
    expect(allowedSentence(readRank(cells[31], cells), "RB")).toBe("allows the fewest fantasy points to RB");
  });

  test("ties keep the original rank and direction (only the tied defenses)", async () => {
    const { readRank, allowedRankShort, allowedSentence, isTied } = await import("../../src/components/matchups/allowedRank");
    // min-rank ties as the API computes them: two defenses share 30, the next is 32
    const cells = field("WR", (c, i) => (i === 30 ? { ...c, rank: 30 } : c));
    const a = readRank(cells[29], cells);
    const b = readRank(cells[30], cells);
    expect(a.tied && b.tied).toBe(true);
    expect(allowedRankShort(a)).toBe("30th-most (tied)");
    expect(allowedRankShort(b)).toBe("30th-most (tied)");
    expect(allowedSentence(a, "WR")).toBe("allows the 30th-most fantasy points to WR (tied)");
    expect(allowedRankShort(readRank(cells[31], cells))).toBe("Fewest"); // rank 32, untied: still safe
    expect(allowedRankShort(readRank(cells[2], cells))).toBe("3rd most"); // other defenses unaffected
    // a tie at the top: "Most (tied)", not "Most"
    const top = field("WR", (c, i) => (i === 1 ? { ...c, rank: 1 } : c));
    expect(allowedRankShort(readRank(top[0], top))).toBe("Most (tied)");
    // the same rank at another position is not a tie
    const mixed = [...field("WR"), ...field("TE")];
    expect(isTied(mixed[29], mixed)).toBe(false);
  });

  test("incomplete samples keep the original rank and direction", async () => {
    const { readRank, allowedRankShort, isComplete } = await import("../../src/components/matchups/allowedRank");
    // fewer teams than the full field: 28 ranked
    const few = field().slice(0, 28);
    const r = readRank(few[25], few);
    expect(r.complete).toBe(false);
    expect(allowedRankShort(r)).toBe("26th-most (of 28 ranked)");
    // a ranked defense missing games beyond its bye (12 when others have 14)
    const short = field("WR", (c, i) => (i === 5 ? { ...c, games: 12 } : c));
    expect(isComplete("WR", short)).toBe(false);
    expect(allowedRankShort(readRank(short[29], short))).toBe("30th-most (of 32 ranked)");
    // games unknown counts as incomplete (unknown is not complete)
    const unknown = field("WR", (c, i) => (i === 7 ? { ...c, games: null } : c));
    expect(isComplete("WR", unknown)).toBe(false);
    // an unranked defense (rank null) makes the field incomplete; it gets no words at all
    const unranked = field("WR", (c, i) => (i === 31 ? { ...c, rank: null } : c));
    expect(allowedRankShort(readRank(unranked[31], unranked))).toBe("");
    expect(allowedRankShort(readRank(unranked[29], unranked))).toBe("30th-most (of 31 ranked)");
    // tied and incomplete together
    const both = field("WR", (c, i) => (i === 30 ? { ...c, rank: 30 } : i === 0 ? { ...c, games: null } : c));
    expect(allowedRankShort(readRank(both[29], both))).toBe("30th-most (tied, of 32 ranked)");
    // one bye apart is complete
    expect(isComplete("WR", field())).toBe(true);
  });
});

async function noSideways(page: Page) {
  const { sw, iw } = await page.evaluate(() => ({ sw: document.documentElement.scrollWidth, iw: window.innerWidth }));
  expect(sw, "page wider than the screen").toBeLessThanOrEqual(iw);
}

test.describe("the Matchups screen", () => {
  test.beforeEach(async ({ context }) => {
    await serveFixtures(context);
  });

  test("starters: the unit per position, the rank un-inverted, ties kept, details on demand", async ({ page, isMobile }, info) => {
    await page.goto(`/matchups?league=${DYNASTY}&team=12`);
    // the answer: no "31st-most" to turn round (PIT vs WR is 31 of 32, untied, every defense has its games)
    await expect(page.getByTestId("matchups-answer")).toContainText(
      "Best matchup in your lineup: Jacory Croskey-Merritt (RB) vs IND, who allows the 2nd most fantasy points to RB: favorable. Toughest: Denzel Boston (WR) vs PIT, who allows the 2nd fewest fantasy points to WR: difficult.",
    );
    const rows = page.getByTestId("starters").getByTestId("starter");
    await expect(rows).toHaveCount(8);
    const boston = rows.filter({ hasText: "Denzel Boston" });
    await expect(boston.getByTestId("allowed-unit")).toHaveText("Fantasy points allowed to WR");
    await expect(boston.getByTestId("allowed")).toHaveText(/^\s*Fantasy points allowed to WR:\s+2nd fewest\s*$/);
    await expect(boston.getByTestId("tone-chip")).toHaveText(/^\s*▼ Difficult\s*$/);
    await expect(boston.getByTestId("tone-chip")).toHaveAttribute("data-tone", "difficult");
    const kittle = rows.filter({ hasText: "George Kittle" });
    await expect(kittle.getByTestId("allowed-unit")).toHaveText("Fantasy points allowed to TE");
    // every row: a unit, a rank in words, a tone word (not colour alone); never "#N of 32 vs" nor an "Nth-most" untied
    for (const r of await rows.all()) {
      await expect(r.getByTestId("allowed-unit")).toHaveText(/^Fantasy points allowed to (QB|RB|WR|TE)$/);
      await expect(r.getByTestId("tone-chip")).toContainText(/Favorable|Neutral|Difficult/);
      await expect(r.getByTestId("rank-small")).toHaveText(/^(Most|Fewest|\d+(st|nd|rd|th) (most|fewest)|(Most|\d+(st|nd|rd|th)-most) \((tied|of \d+ ranked|tied, of \d+ ranked)\))$/);
    }
    await expect(page.getByTestId("starters")).not.toContainText(/#\d+ of \d+ vs/);
    // details: scoring, weeks covered and the caveats, closed by default
    const det = page.getByTestId("allowed-details");
    await expect(det).not.toHaveAttribute("open", "");
    await det.locator("summary").click();
    await expect(page.getByTestId("allowed-details-body")).toContainText("in Forever Unclean Dynasty scoring, weeks 1–3");
    await expect(page.getByTestId("allowed-details-body")).toContainText("tied");
    // targets: the disclosure summary is at least 44 px tall
    const box = await det.locator("summary").boundingBox();
    expect(box!.height).toBeGreaterThanOrEqual(44);
    await noSideways(page);
    await page.screenshot({ path: join(SHOTS, `isaf_matchups_${info.project.name}.png`), fullPage: false });
    if (isMobile) {
      for (const w of [320, 430]) {
        await page.setViewportSize({ width: w, height: 844 });
        await noSideways(page);
        await page.screenshot({ path: join(SHOTS, `isaf_matchups_${w}.png`), fullPage: false });
      }
    }
  });

  test("a tie in the payload keeps the original rank and direction on screen", async ({ page, context }) => {
    // the fixture's CAR (Amon-Ra St. Brown's opponent) tied with another defense at WR
    const { readFileSync } = await import("node:fs");
    const fx = JSON.parse(readFileSync(join(import.meta.dirname, "..", "..", "fixtures", `matchups_defense_${DYNASTY}_12.json`), "utf8"));
    const car = fx.teams.find((t: { defense: string; position: string }) => t.defense === "CAR" && t.position === "WR");
    const other = fx.teams.find((t: { defense: string; position: string; rank_std: number }) => t.position === "WR" && t.defense !== "CAR" && t.rank_std === car.rank_std + 1);
    other.rank_std = car.rank_std;
    await context.route(/\/api\/matchups\/defense\?league=\d+&team=12$/, (route) =>
      route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(fx) }),
    );
    await page.goto(`/matchups?league=${DYNASTY}&team=12`);
    const arsb = page.getByTestId("starters").getByTestId("starter").filter({ hasText: "Amon-Ra St. Brown" });
    await expect(arsb.getByTestId("rank-small")).toHaveText(car.rank_std === 1 ? "Most (tied)" : new RegExp(`^${car.rank_std}(st|nd|rd|th)-most \\(tied\\)$`));
  });
});
