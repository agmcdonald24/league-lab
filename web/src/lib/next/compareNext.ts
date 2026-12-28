// UX-1 · Compare in the new design: the pure pieces of its weekly chart. A missing week is a gap, never 0.
import { ACTUAL, EXPECTED, measure, type Metric } from "../compareResearch";
import type { StatsByWeek, StatsRow } from "../api";

/** Line colours by place (blue, coral, lime, violet: told apart with red-green colour blindness), each with a marker shape. */
export const LINE = ["#8bd4ff", "#ff7a4a", "#d2ff50", "#9a6bff"] as const;

export const POSITION_WORDS: Record<string, string> = { WR: "Wide receivers", RB: "Running backs", TE: "Tight ends", QB: "Quarterbacks", ALL: "All positions" };

/** The four stats a position is read by, first to last. The rest stay in the Stat menu. */
export function quickStats(position: string, cols: Map<string, Metric>): { key: string; label: string }[] {
  const all = [
    { key: ACTUAL, label: "Points" },
    { key: EXPECTED, label: "Expected" },
    ...(position === "QB"
      ? [{ key: "attempts_per_game", label: "Attempts" }, { key: "passing_yards_per_game", label: "Pass yards" }]
      : position === "RB"
        ? [{ key: "carries_per_game", label: "Carries" }, { key: "targets_per_game", label: "Targets" }]
        : [{ key: "targets_per_game", label: "Targets" }, { key: "target_share", label: "Target %" }]),
  ]; // prettier-ignore
  return all.filter((x) => cols.has(x.key));
}

export const BENCHMARKS = [
  { key: "top12", label: "Top 12 average" },
  { key: "top24", label: "Top 24 average" },
  { key: "all", label: "Average of everyone" },
] as const;
export type BenchmarkKey = (typeof BENCHMARKS)[number]["key"];

/** Who the benchmark averages: the position's eligible players by points per game over the whole window. The group does
 * not depend on the stat charted, so every stat is held against the same players. */
export function cohort(pool: StatsRow[], position: string, key: BenchmarkKey, min: number): string[] {
  const ranked = pool
    .filter((p) => p.position === position && p.games >= min && measure(p, ACTUAL) !== null)
    .sort((x, y) => measure(y, ACTUAL)! - measure(x, ACTUAL)! || x.gsis_id.localeCompare(y.gsis_id));
  return (key === "all" ? ranked : ranked.slice(0, key === "top12" ? 12 : 24)).map((p) => p.gsis_id);
}

/** The group's average each week, over those of them with a number that week; null when none has one. */
export function weeklyAverage(grid: StatsByWeek, ids: string[], weeks: number[]): (number | null)[] {
  return weeks.map((w) => {
    const i = grid.weeks.indexOf(w);
    const xs = ids.map((g) => grid.values[g]?.[i]).filter((v): v is number => typeof v === "number" && Number.isFinite(v));
    return xs.length ? xs.reduce((a, b) => a + b, 0) / xs.length : null;
  });
}

/** Round gridlines that hold 0 and every value. */
export function ticksOf(values: (number | null)[]): number[] {
  const xs = values.filter((v): v is number => v !== null);
  const lo = Math.min(0, ...xs);
  const hi = Math.max(0, ...xs) || 1;
  const raw = (hi - lo) / 4;
  const mag = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map((k) => k * mag).find((s) => s >= raw - 1e-9)!;
  const out: number[] = [];
  for (let k = Math.floor(lo / step + 1e-9); k * step < hi + step - 1e-9; k++) out.push(Number((k * step).toFixed(6)));
  return out;
}

/** The runs of weeks with a number: a line never crosses a missing week. */
export function runsOf(values: (number | null)[]): number[][] {
  const out: number[][] = [];
  values.forEach((v, i) => {
    if (v === null) return;
    const last = out[out.length - 1];
    if (last && last[last.length - 1] === i - 1) last.push(i);
    else out.push([i]);
  });
  return out;
}
