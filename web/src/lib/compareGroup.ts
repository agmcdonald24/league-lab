// CMP-2 · the group a player is measured against in Compare · Research ("WR 1–12"), and the geometry of the
// week-by-week chart (the screen's SVG and the PNG draw the same one). The rules: the group is ranked ONCE, over the
// whole window, by one number, among the whole position; the same players are then used for every stat and every week.
// A week counts the players who have a number that week (a real 0 counts, a bye does not) and says how many.
import { linear, linePath, niceTicks } from "./chart";
import type { WeekCell } from "./compareResearch";

export const BANDS = { tier: [1, 12], top10: [1, 10], edge: [8, 16], second: [13, 24], off: [0, 0] } as const;
export type Band = keyof typeof BANDS;
export type Agg = "mean" | "median";
export type Order = "actual" | "expected";
export const bandOf = (s: string | null): Band => (s !== null && Object.hasOwn(BANDS, s) ? (s as Band) : "tier");
export const bandWords = (b: Band) => `${BANDS[b][0]}–${BANDS[b][1]}`;

type Value = number | null | undefined;
const known = (x: Value): x is number => typeof x === "number" && Number.isFinite(x);

export interface Group<T> {
  members: T[]; // in rank order; empty when the position has too few players for the band
  count: number; // the players who could be ranked
  cutoff: number | null; // the last member's number
  tied: boolean; // someone outside the group has the same number as someone at its edge (the id decided)
}
export function groupOf<T extends { gsis_id: string; position: string; games: number }>(pool: T[], position: string, min: number, band: Band, value: (p: T) => number | null): Group<T> {
  const [lo, hi] = BANDS[band];
  const ranked = pool
    .filter((p) => p.position === position && p.games >= min)
    .map((p) => ({ p, v: value(p) }))
    .filter((r): r is { p: T; v: number } => known(r.v))
    .sort((a, b) => b.v - a.v || (a.p.gsis_id < b.p.gsis_id ? -1 : 1));
  const count = ranked.length;
  if (!hi || count < hi) return { members: [], count, cutoff: null, tied: false };
  const same = (i: number, j: number) => i >= 0 && j < count && ranked[i].v === ranked[j].v;
  return { members: ranked.slice(lo - 1, hi).map((r) => r.p), count, cutoff: ranked[hi - 1].v, tied: same(hi - 1, hi) || same(lo - 2, lo - 1) };
}

export interface Summary {
  v: number | null;
  n: number; // how many numbers it is made of
}
/** One vote per player; unknown is left out, never 0. */
export function summary(values: Value[], agg: Agg): Summary {
  const xs = values.filter(known).sort((a, b) => a - b);
  const n = xs.length;
  if (!n) return { v: null, n };
  return { v: agg === "median" ? (xs[(n - 1) >> 1] + xs[n >> 1]) / 2 : xs.reduce((s, x) => s + x, 0) / n, n };
}
/** The group's line: the same players each week. `rows`: each member's numbers, one per week of `weeks`. */
export const groupCells = (weeks: number[], rows: Value[][], agg: Agg, word: (v: number | null) => string): WeekCell[] =>
  weeks.map((week, i) => {
    const { v, n } = summary(rows.map((r) => r[i]), agg); // prettier-ignore
    return { week, v, n, word: word(v) };
  });

// ------------------------------------------------------------------------------------------------ the chart
export interface Line {
  id: string;
  name: string;
  slot: number; // the player's colour and shape (0–3), his for as long as he is on screen
  ref?: boolean; // the group: dashed, neutral
  cells: WeekCell[];
}
/** The player's mark: a circle, a diamond, a triangle, a square (shape as well as colour). */
export function markPath(slot: number, x: number, y: number, r: number): string {
  const f = (n: number) => n.toFixed(1);
  if (slot === 1) return `M${f(x)},${f(y - r * 1.35)}L${f(x + r * 1.35)},${f(y)}L${f(x)},${f(y + r * 1.35)}L${f(x - r * 1.35)},${f(y)}Z`;
  if (slot === 2) return `M${f(x)},${f(y - r * 1.3)}L${f(x + r * 1.25)},${f(y + r * 0.95)}L${f(x - r * 1.25)},${f(y + r * 0.95)}Z`;
  if (slot === 3) return `M${f(x - r)},${f(y - r)}H${f(x + r)}V${f(y + r)}H${f(x - r)}Z`;
  return `M${f(x - r)},${f(y)}a${f(r)},${f(r)} 0 1,0 ${f(2 * r)},0a${f(r)},${f(r)} 0 1,0 ${f(-2 * r)},0Z`;
}
/** One shared scale that always holds 0; a line breaks where a week is missing. */
export function plotOf(lines: Line[], pct: boolean, box: { w: number; h: number; l: number; r: number; t: number; b: number }) {
  const unit = pct ? 100 : 1;
  const weeks = lines[0]?.cells.map((c) => c.week) ?? [];
  const xs = lines.flatMap((l) => l.cells.map((c) => c.v)).filter(known).map((v) => v * unit); // prettier-ignore
  const ticks = niceTicks(Math.min(0, ...xs), Math.max(0, ...xs), box.h > 260 ? 5 : 4);
  const pad = Math.min(16, box.w * 0.03);
  const at = linear(0, Math.max(1, weeks.length - 1), box.l + pad, box.w - box.r - pad);
  const x = (i: number) => (weeks.length === 1 ? (box.l + box.w - box.r) / 2 : at(i));
  const y = linear(ticks[0], ticks[ticks.length - 1], box.h - box.b, box.t);
  const points = (l: Line) => l.cells.map((c, i) => ({ week: c.week, x: x(i), y: c.v === null ? null : y(c.v * unit) }));
  const path = (l: Line) => linePath(points(l).flatMap((p, i, all) => (i && p.week !== all[i - 1].week + 1 ? [{ x: p.x, y: null }, p] : [p])));
  return { weeks, ticks, x, y, points, path };
}
