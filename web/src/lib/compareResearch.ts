// CMP-1 · Compare's research view: the pure pieces (no component state, no fetch) — which columns can be compared, a
// player's value with the honesty rules, the ranks, the peers, the rows a chart draws, the file. Every number is the
// Stats frame's own (GET /api/players?window=…): shares arrive already divided (summed numerator over summed
// denominator), so nothing here averages a percentage. Unknown stays null and reads "—"; it is never 0.
import type { StatsByWeek, StatsColumn, StatsFrame, StatsRow } from "./api";
import { isRef, refLabel } from "./refleague";
import { teamLabel } from "./theme";
import { weeksOf, type Range, type Stretch } from "./stretch";

export const ACTUAL = "points_per_game";
export const EXPECTED = "expected_points_per_game";
export const GAP = "points_over_expected_per_game";
/** Every column that needs expected points for all of his games in the stretch: with fewer, the value is withheld. */
const NEEDS_EXPECTED = new Set([EXPECTED, GAP, "expected_points", "points_over_expected"]);
const NOT_COMPARABLE = new Set(["games", "ros_value", "target_share_change", "snap_share_change", "carry_share_change"]);

export const RESEARCH_POSITIONS = ["WR", "RB", "TE", "QB", "ALL"] as const;
export type ResearchPosition = (typeof RESEARCH_POSITIONS)[number];
export type Plot = "points" | "metric" | "week";
export type TableGroup = "key" | "work" | "eff" | "all";
export const PLAYER_KEYS = ["a", "b", "c", "d"] as const;
export const MAX_PLAYERS = 4;
export const PUBLIC_SCORING = [
  { key: "ref:ppr", label: "Full PPR" },
  { key: "ref:half", label: "Half PPR" },
  { key: "ref:std", label: "Standard" },
] as const;

const KEY_METRICS = [
  ACTUAL, EXPECTED, GAP, "targets_per_game", "target_share", "first_read_target_share", "air_yards_share", "adot",
  "red_zone_target_share", "inside_10_targets_per_game", "snap_share", "receiving_yards_per_game",
  "receiving_first_downs_per_game", "receiving_tds_per_game", "tprr_proxy", "yprr_proxy", "route_participation",
  "carries_per_game", "carry_share", "rb_carry_share", "red_zone_carry_share", "rushing_yards_per_game",
  "attempts_per_game", "passing_yards_per_game", "passing_tds_per_game",
]; // prettier-ignore

export type Mode = "research" | "start";
/** The scatterplot is the research view with `view=scatter` (components/research/CompareScatter.svelte). */
export const isScatter = (params: URLSearchParams) => params.get("view") === "scatter" && modeOf(params) === "research";
/** An explicit mode wins; a link with a player and no mode is an older start / sit link; anything else is research. */
export function modeOf(params: URLSearchParams): Mode {
  const m = params.get("mode");
  if (m === "research" || m === "start") return m;
  return params.get("a") && params.get("view") !== "scatter" ? "start" : "research";
}

/** The same comparison in the other mode: every choice stays in the link, so coming back finds the view as it was. */
export function modeHref(params: URLSearchParams, mode: Mode, league: string, team: number | null, view: "scatter" | null = null): string {
  const qs = new URLSearchParams(params);
  if (view) qs.set("view", view);
  else qs.delete("view");
  for (const k of ["pane", "from"]) qs.delete(k); // the drawer's own keys
  qs.set("mode", mode);
  qs.set("league", league);
  if (team === null) qs.delete("team");
  else qs.set("team", String(team));
  return `/compare?${qs.toString()}`;
}

const isNum = (x: unknown): x is number => typeof x === "number" && Number.isFinite(x);
export const norm = (s: string) => s.toLowerCase().normalize("NFD").replace(/[^a-z0-9]/g, "");

// ------------------------------------------------------------------------------------------------ the request
export const overlaps = (x: Range, y: Range) => x[0] <= y[1] && y[0] <= x[1];
/** Why the baseline asked for cannot be used (null: it can, or none was asked). `through`: the last week played. */
export function baselineProblem(s: Stretch, through: number): string | null {
  if (!s.vs) return null;
  const a = weeksOf(s, 1, through);
  if (!a) return "A player's last games can fall in any week, so they have no fixed baseline. Pick weeks to compare with earlier weeks.";
  return overlaps(a, s.vs) ? "The two sets of weeks overlap, so the change is not shown. Pick weeks that do not share a week." : null;
}

export function framePath(o: { league: string; position: string; stretch: Stretch; season?: string | null; by?: string | null; situation?: string | null }): string {
  const { win, weeks, vs } = o.stretch;
  const qs = new URLSearchParams({ league: o.league, position: o.position, limit: "1000", season_type: "REG", window: win.replace(/w$/, "") });
  if (win.startsWith("last")) qs.set("basis", win.endsWith("w") ? "weeks" : "games");
  if (win === "weeks" && weeks) qs.set("weeks", weeks.join("-"));
  if (o.season && /^20\d\d$/.test(o.season)) qs.set("season", o.season);
  if (o.situation) qs.set("situation", o.situation);
  if (o.by) qs.set("by", o.by);
  else if (vs) qs.set("vs", vs.join("-"));
  return `/api/players?${qs.toString()}`;
}

/** A frame we can rank in: every player of the group in one answer (a cut-off pool would give wrong ranks). */
export const incomplete = (f: StatsFrame) => f.total > f.players.length;

/** The answer both views read, its weeks cut at the last one played (a link that asks for 14–18 in week 16 reads "Weeks
 * 14–16"); null when the list was cut off. */
export function completeFrame<T extends StatsFrame>(d: T | null): T | null {
  if (!d || incomplete(d)) return null;
  const { weeks, through_week: end } = d.window;
  return weeks && end && weeks[1] > end ? { ...d, window: { ...d.window, weeks: [weeks[0], end] } } : d;
}
/** "Weeks 10–15", "Week 3", "Last 3 games". */
export function windowWords(f: StatsFrame | null): string {
  const w = f?.window;
  if (!w) return "";
  if (w.basis === "games") return `Last ${w.n} games`;
  return w.weeks ? (w.weeks[0] === w.weeks[1] ? `Week ${w.weeks[0]}` : `Weeks ${w.weeks[0]}–${w.weeks[1]}`) : w.label;
}
/** The scoring the numbers use (`sc`: a public one read here only, the app's own league stays picked), the choices, and
 * the name a saved file may carry: a private league's name never goes into a file made to be posted. */
export function scoringOf(params: URLSearchParams, league: string, leagueName: string) {
  const key = PUBLIC_SCORING.some((s) => s.key === params.get("sc")) ? params.get("sc")! : league;
  const choices = [...(PUBLIC_SCORING.some((s) => s.key === league) ? [] : [{ key: league, label: leagueName }]), ...PUBLIC_SCORING];
  const file = isRef(key) ? (PUBLIC_SCORING.find((s) => s.key === key)?.label ?? refLabel(key)) : "My league's scoring";
  return { key, choices, file };
}

/** The last week in the stretch when it is the week in play (some teams may still have a game): null otherwise. */
export function weekInPlay(f: StatsFrame & { week?: number | null; league_season?: number }): number | null {
  const last = Math.min(f.window.weeks?.[1] ?? 0, f.window.through_week ?? 0);
  return f.season === f.league_season && last > 0 && f.week === last ? last : null;
}

// ------------------------------------------------------------------------------------------------ columns and values
/** `key` is the row's field; `id` the catalogue's; `label` says "per game" when the field does. */
export type Metric = StatsColumn & { key: string };
export function metricsOf(f: StatsFrame): Map<string, Metric> {
  const out = new Map<string, Metric>();
  const known = (k: string) => f.players.some((p) => isNum(p[k]));
  for (const c of f.catalogue) {
    if (c.available === false || NOT_COMPARABLE.has(c.id)) continue;
    if (known(c.id)) out.set(c.id, { ...c, key: c.id });
    const pg = `${c.id}_per_game`;
    if (c.per_game && known(pg)) out.set(pg, { ...c, key: pg, label: `${c.label} per game` });
  }
  return out;
}

type Row = Partial<StatsRow> | null | undefined;
export function measure(p: Row, key: string): number | null {
  // the baseline answer holds a row of zeros for a player with no game in those weeks: that is unknown, not 0
  if (!p || !isNum(p.games) || p.games <= 0) return null;
  if (NEEDS_EXPECTED.has(key) && (!isNum(p.games_with_expected) || p.games_with_expected !== p.games)) return null;
  const v = p[key];
  return isNum(v) ? v : null;
}

export function show(v: number | null | undefined, m: Metric | undefined, change = false): string {
  if (!isNum(v)) return "—";
  const pct = m?.format === "pct";
  const places = m?.format === "dec2" ? 2 : m?.format === "int" && m.key === m.id ? 0 : 1;
  const t = Math.abs(v * (pct ? 100 : 1)).toFixed(places);
  const zero = Number(t) === 0; // never "−0.0"
  const sign = zero ? "" : v < 0 ? "−" : change ? "+" : "";
  return `${sign}${t}${pct ? (change ? " pp" : "%") : ""}`;
}

/** The change between two values AS SHOWN (25.1% → 23.2% reads −1.9 pp, not the −2.0 of the unrounded pair): a reader who
 * subtracts gets the number printed. The file keeps the exact values. */
export function shownChange(a: number | null, b: number | null, m: Metric | undefined): number | null {
  if (a === null || b === null) return null;
  const f = 10 ** ((m?.format === "dec2" ? 2 : m?.format === "int" && m.key === m.id ? 0 : 1) + (m?.format === "pct" ? 2 : 0));
  // rounded the way show() prints (toFixed on the magnitude), so the two never disagree on a half
  const r = (v: number) => Number(show(v, m).replace("−", "-").replace("%", "")) / (m?.format === "pct" ? 100 : 1);
  return Math.round((r(b) - r(a)) * f) / f;
}

/** 1 + the qualified players at his position with a strictly higher value (ties share a rank); null when he is not ranked. */
export function rankOf(pool: StatsRow[], p: StatsRow, key: string, min: number): { rank: number; of: number } | null {
  const v = measure(p, key);
  if (v === null || p.games < min) return null;
  const same = pool.filter((x) => x.position === p.position && x.games >= min && measure(x, key) !== null);
  return { rank: 1 + same.filter((x) => measure(x, key)! > v).length, of: same.length };
}

/** The qualified players at the anchor's position closest to him in one number, by absolute distance. */
export function peersOf(pool: StatsRow[], anchor: StatsRow | undefined, key: string, chosen: string[], min: number): StatsRow[] {
  const v = measure(anchor, key);
  if (!anchor || v === null) return [];
  const far = (p: StatsRow) => Math.abs(measure(p, key)! - v);
  return pool
    .filter((p) => p.position === anchor.position && !chosen.includes(p.gsis_id) && p.games >= min && measure(p, key) !== null)
    .sort((x, y) => far(x) - far(y) || x.gsis_id.localeCompare(y.gsis_id))
    .slice(0, MAX_PLAYERS - chosen.length);
}
export const leadersOf = (pool: StatsRow[], min: number): StatsRow[] =>
  pool
    .filter((p) => p.games >= min && isNum(p[ACTUAL]))
    .sort((x, y) => (y[ACTUAL] as number) - (x[ACTUAL] as number) || x.gsis_id.localeCompare(y.gsis_id))
    .slice(0, MAX_PLAYERS);

/** The key stats are those of the positions on screen (no carries under four receivers, no targets under quarterbacks). */
export function tableKeys(cols: Map<string, Metric>, group: TableGroup, picked: string | null, positions: string[]): string[] {
  if (group === "key") {
    const has = (...ps: string[]) => positions.some((p) => ps.includes(p));
    const fits = (k: string) =>
      /^(attempts|passing)/.test(k) ? has("QB") : /carr|rushing/.test(k) ? has("RB", "QB") : /target|receiving|air_yards|adot|prr|route/.test(k) ? has("RB", "WR", "TE") : true;
    return [...new Set([...(picked ? [picked] : []), ...KEY_METRICS.filter(fits)])].filter((k) => cols.has(k));
  }
  const re = group === "work" ? /target|share|snap|carrie|route|attempt|air_yard/ : /rate|yac|epa|yprr|tprr|over_expected|per_target|per_carry|adot/;
  return [...cols.keys()].filter((k) => group === "all" || re.test(k));
}

// ------------------------------------------------------------------------------------------------ what a chart draws
export interface ChartRow {
  id: string;
  name: string;
  detail: string;
  a: number | null; // the first mark: expected points, or the baseline weeks
  b: number | null; // the second: actual points, or the weeks chosen
  text: [string, string, string];
}
export function chartRows(f: StatsFrame, picked: StatsRow[], cols: Map<string, Metric>, plot: Plot, key: string, min: number): ChartRow[] {
  const duo = plot === "points";
  const [first, second] = duo ? [EXPECTED, ACTUAL] : [key, key];
  const paired = duo || !!f.vs;
  return picked.map((p) => {
    const before = f.vs?.players[p.gsis_id];
    const a = duo ? measure(p, first) : measure(before, first);
    const b = measure(p, second);
    // the points gap is the server's own number, the one the table (and Player Stats) prints
    const change = duo ? (a !== null ? measure(p, GAP) : null) : shownChange(a, b, cols.get(second));
    const r = rankOf(f.players, p, second, min);
    const gp = !duo && f.vs ? `${before?.games ?? 0} → ${p.games} games` : `${p.games} game${p.games === 1 ? "" : "s"}`;
    const m = cols.get(second);
    return {
      id: p.gsis_id,
      name: p.player_name,
      detail: [teamLabel(p.team) ?? "FA", gp, r ? `${p.position}${r.rank} of ${r.of}` : ""].filter(Boolean).join(" · "),
      a,
      b,
      text: [paired ? show(a, cols.get(first)) : "", show(b, m), paired ? show(change, m, true) : ""],
    };
  });
}

/** Value → 0–100 along a track that always holds 0. */
export function scaleOf(values: (number | null | undefined)[]): (v: number) => number {
  const xs = values.filter(isNum);
  const lo = Math.min(0, ...xs);
  const hi = Math.max(0, ...xs);
  return (v) => (100 * (v - lo)) / (hi - lo || 1);
}

export interface WeekCell {
  week: number;
  v: number | null;
  word: string; // the number, or "Bye" / "Out" / "—"
}
/** One player's weeks. A stretch of games (not weeks) only knows the games it holds, and the week in play cannot tell a
 * bye from a game still to come: both read "—" rather than a reason that may be wrong. */
export function weekCells(w: StatsByWeek, gsis: string, m: Metric, weeks: number[], opts: { games: boolean; inPlay: number | null }): WeekCell[] {
  const weekly: Metric = { ...m, key: m.id };
  return weeks.map((week) => {
    const i = w.weeks.indexOf(week);
    const v = w.values[gsis]?.[i] ?? null;
    const why = w.why[gsis]?.[i];
    const word = v !== null ? show(v, weekly) : opts.games ? "—" : why === "bye" && week !== opts.inPlay ? "Bye" : why === "out" ? "Out" : "—";
    return { week, v, word };
  });
}
/** The weeks worth a row: all of them, or (his last N games) those where one of the players has a number. */
export const weeksShown = (w: StatsByWeek, ids: string[], games: boolean): number[] =>
  games ? w.weeks.filter((_, i) => ids.some((g) => isNum(w.values[g]?.[i]))) : w.weeks;

// ------------------------------------------------------------------------------------------------ the file
/** A cell that a spreadsheet would read as a formula is quoted as text; numbers stay numbers. */
export const csvCell = (x: unknown) => `"${String(typeof x === "string" && /^[=+@\-\t\r]/.test(x) ? `'${x}` : (x ?? "")).replace(/"/g, '""')}"`;
export function csvOf(o: { frame: StatsFrame; picked: StatsRow[]; cols: Map<string, Metric>; scoring: string; windows: [string, string]; week?: { grid: StatsByWeek; metric: Metric } | null }): string {
  const { frame, picked, cols, scoring, windows, week } = o;
  const value = (v: number, c: StatsColumn) => (c.format === "pct" ? Number((v * 100).toFixed(4)) : v);
  const unit = (c: StatsColumn) => (c.format === "pct" ? "percent" : "number");
  const out: unknown[][] = [["Season", "Scoring", "Window", "Player", "Player ID", "Position", "Team", "Games", "Metric", "Value", "Unit", "Games with expected points"]];
  for (const p of picked) {
    const who = [p.player_name, p.gsis_id, p.position, teamLabel(p.team)];
    for (const [label, row] of [[windows[0], p], [windows[1], frame.vs?.players[p.gsis_id]]] as [string, Row][]) {
      if (!row) continue;
      for (const [k, c] of cols) {
        const v = measure(row, k);
        if (v !== null) out.push([frame.season, scoring, label, ...who, row.games, c.label, value(v, c), unit(c), row.games_with_expected]);
      }
    }
    if (week) {
      const base = frame.catalogue.find((c) => c.id === week.metric.id) ?? week.metric;
      week.grid.weeks.forEach((w, i) => {
        const v = week.grid.values[p.gsis_id]?.[i];
        out.push([frame.season, scoring, `Week ${w}`, ...who, "", base.label, isNum(v) ? value(v, base) : "", unit(base), ""]);
      });
    }
  }
  return out.map((r) => r.map(csvCell).join(",")).join("\r\n");
}
