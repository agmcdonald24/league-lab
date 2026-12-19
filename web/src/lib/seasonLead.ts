// ISAF brief C1 / C3 (Season Outlook): the lead line of My roster outlook / Potential upgrades, built only from the
// row's own fields (lineup_points, lineup_weeks, lineup_start_weeks, ros_points) and the answer's window — no number
// derived here — and the "Not playing" group scoped to the selected roster (stable ids, IR and taxi included).
import type { MyWeek, NotPlaying, RosPlayer } from "./api";
import { valueText, whole } from "./ros";

/** "Weeks 15–17" (consecutive), "Week 15", "Weeks 4–6, 8–16" (runs, a gap said once); null without weeks. */
export function weeksWords(ws: readonly number[] | null | undefined): string | null {
  const w = [...new Set((ws ?? []).filter((x) => Number.isFinite(x)))].sort((a, b) => a - b);
  if (!w.length) return null;
  if (w.length === 1) return `Week ${w[0]}`;
  // runs of consecutive weeks: "Weeks 4–6, 8–16" (a bye's gap said once, not twelve numbers)
  const runs: [number, number][] = [];
  for (const x of w) {
    const r = runs[runs.length - 1];
    if (r && x === r[1] + 1) r[1] = x;
    else runs.push([x, x]);
  }
  return `Weeks ${runs.map(([a, b]) => (a === b ? `${a}` : `${a}–${b}`)).join(", ")}`;
}

/** "Weeks 15–17" from a window's first / last week (null when either is unknown). */
export function windowWords(first: number | null | undefined, last: number | null | undefined): string | null {
  if (first == null || last == null) return null;
  return first === last ? `Week ${first}` : `Weeks ${first}–${last}`;
}

export interface SeasonLead {
  name: string;
  value: string; // "+42 pts over replacement"
  starts: string | null; // "3 projected starts"
  weeks: string | null; // "Weeks 15–17"
  apart: string | null; // the sentence that keeps the value apart from his own projected points
}

/** The lead of a lineup view (outlook / upgrades) for its top row. */
export function seasonLead(view: "outlook" | "upgrades", p: RosPlayer, window: { first: number | null; last: number | null } | null): SeasonLead {
  const v = valueText(p.lineup_points);
  const n = p.lineup_weeks;
  const starts = n == null ? null : `${n} projected start${n === 1 ? "" : "s"}`;
  // the weeks he starts when the answer lists them; else the window the value is summed over
  const startWeeks = weeksWords(p.lineup_start_weeks);
  const win = window ? windowWords(window.first, window.last) : null;
  const weeks = startWeeks ?? (win ? `${starts ? "in " : ""}${win}` : null);
  const pts = whole(p.ros_points);
  const over = win ? ` over ${win.replace(/^W/, "w")}` : "";
  const apart =
    pts == null || v === "—"
      ? null
      : view === "outlook"
        ? `${v} is what your lineup loses without him${over} — not his ${pts} projected points.`
        : `${v} is what he would add to your lineup${over}, before acquisition cost — not his ${pts} projected points.`;
  return {
    name: p.player_name,
    value: view === "outlook" ? `${v} pts over replacement` : `${v} pts to your lineup`,
    starts,
    weeks,
    apart,
  };
}

/** The ids that name the selected roster: My Week's full roster (starters, bench, IR and taxi — the "unplayable" rows)
 * by gsis id and by its roster key, plus the answer's own rows marked as this team's. null when My Week is not loaded
 * for this league and team (no reliable roster set: the caller suppresses the scoped count). */
export function rosterIds(mw: MyWeek | null, players: readonly RosPlayer[], team: number | null): Set<string> | null {
  if (!mw || team === null || mw.roster_id !== team) return null;
  const ids = new Set<string>();
  for (const r of mw.lineup_full ?? []) {
    const key = (r as { key?: string | null }).key;
    if (r.gsis_id) ids.add(r.gsis_id);
    if (key) ids.add(key);
  }
  if (!ids.size) return null;
  for (const p of players) {
    if (p.rostered_by_roster_id !== team) continue;
    if (p.gsis_id) ids.add(p.gsis_id);
    if (p.player_key) ids.add(p.player_key);
  }
  return ids;
}

/** The "Not playing" rows a view shows: outlook = the selected roster's only (null: no reliable roster set, show none);
 * upgrades = everyone but the selected roster (null: no reliable roster set); projections = everyone. Then the position filter. */
export function scopedNotPlaying(
  rows: readonly NotPlaying[],
  view: "outlook" | "upgrades" | "projections",
  ids: Set<string> | null,
  position: string,
): NotPlaying[] | null {
  const pos = (r: NotPlaying) => position === "ALL" || r.position === position;
  const mine = (r: NotPlaying) => !!ids && ((!!r.gsis_id && ids.has(r.gsis_id)) || (!!r.key && ids.has(r.key)));
  if (view === "outlook") return ids ? rows.filter((r) => mine(r) && pos(r)) : null;
  // without a roster set "everyone else" cannot leave the roster's own players out: none (the caller points to Projections)
  if (view === "upgrades") return ids ? rows.filter((r) => !mine(r) && pos(r)) : null;
  return rows.filter(pos);
}
