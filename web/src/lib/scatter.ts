// Compare's scatterplot: the pure rules (no component state, no fetch). Who is in the field, where the guide lines sit,
// the fit, the presets, the file. Every value is the Stats frame's own through compareResearch.measure(), so unknown and
// partial expected points stay out. Order matters: the filters choose the eligible players, the reference group is
// picked from ALL of them, and only then does a missing X or Y take a player off the chart — a gap never lets the 13th
// scorer into a "top 12". Pins and display choices never change any of it.
import type { StatsFrame, StatsRow } from "./api";
import { ACTUAL, csvCell, EXPECTED, measure, metricsOf, show, type Metric } from "./compareResearch";
import { SMALL } from "../components/stats/columns";
import { teamLabel } from "./theme";

export type ScatterPosition = "WR" | "RB" | "TE" | "QB";
export const SCATTER_POSITIONS: ScatterPosition[] = ["WR", "RB", "TE", "QB"];
export const REFS = ["mean", "median", "top10", "top12", "off"] as const;
export type Ref = (typeof REFS)[number];
export type RankBy = "ppg" | "xppg";
export const MARKS = ["spotlight", "faces", "bubbles", "teams"] as const;
export type Marks = (typeof MARKS)[number];
export const GUIDES = ["auto", "trend", "off"] as const;
export const LABELS = ["smart", "pinned", "off"] as const;
export const SCOPES = ["all", "mine", "fa", "others"] as const;
export type Scope = (typeof SCOPES)[number];
export const oneOf = <T extends string>(xs: readonly T[], v: string | null, d: T): T => (xs.includes(v as T) ? (v as T) : d);

const num = (v: unknown): number | null => (typeof v === "number" && Number.isFinite(v) ? v : null);
const WEEKS_ZERO = 1e-9;

// ------------------------------------------------------------------------------------------------ volume minimums
export interface Volume {
  key: string;
  label: string; // "targets"
  note?: string;
}
const V: Record<string, Volume> = {
  targets: { key: "targets", label: "targets" },
  receptions: { key: "receptions", label: "receptions" },
  carries: { key: "carries", label: "carries" },
  touches: { key: "touches", label: "touches", note: "carries + receptions" },
  opportunities: { key: "opportunities", label: "opportunities", note: "carries + targets" },
  dropbacks: { key: "dropbacks", label: "dropbacks" },
  attempts: { key: "attempts", label: "pass attempts" },
  routes: { key: "routes", label: "routes" },
  routes_proxy: { key: "routes_proxy", label: "routes (estimate)", note: "dropbacks on the field" },
  charted_targets: { key: "charted_targets", label: "charted targets" },
  red_zone_targets: { key: "red_zone_targets", label: "red-zone targets" },
  red_zone_carries: { key: "red_zone_carries", label: "red-zone carries" },
  times_pressured: { key: "times_pressured", label: "pressured plays" },
};
const BY_POSITION: Record<ScatterPosition, string[]> = {
  WR: ["targets", "receptions", "opportunities", "routes", "routes_proxy", "charted_targets", "red_zone_targets"],
  TE: ["targets", "receptions", "opportunities", "routes", "routes_proxy", "charted_targets", "red_zone_targets"],
  RB: ["carries", "targets", "touches", "opportunities", "routes_proxy", "red_zone_carries"],
  QB: ["dropbacks", "attempts", "carries", "opportunities", "times_pressured"],
};
/** The raw total behind a minimum (never a rounded per-game rate × games). A quarterback's opportunities count his
 * pass attempts too, as Player Stats' "Min. opportunities" does. */
export function volume(p: StatsRow, key: string): number | null {
  if (key !== "opportunities") return num(p[key]);
  const parts = [p.targets, p.carries, p.position === "QB" ? p.attempts : null].map(num).filter((v): v is number => v !== null);
  return parts.length ? parts.reduce((a, b) => a + b, 0) : null;
}
export const volumesOf = (pos: ScatterPosition, pool: StatsRow[]): Volume[] =>
  BY_POSITION[pos]
    .filter((k) => pool.some((p) => (volume(p, k) ?? 0) > 0))
    .map((k) => (k === "opportunities" && pos === "QB" ? { ...V[k], note: "carries + pass attempts" } : V[k]));

export interface Floor {
  key: string;
  n: number;
}
/** `mins=targets:25,carries:10`; "none" is an explicit "no minimum"; absent (null) means the automatic one. */
export function parseFloors(s: string | null): Floor[] | null {
  if (!s) return null;
  if (s === "none") return [];
  const out: Floor[] = [];
  for (const part of s.split(",")) {
    const m = part.match(/^([a-z_]+):(\d{1,4})$/);
    if (m && Object.hasOwn(V, m[1]) && Number(m[2]) > 0 && !out.some((f) => f.key === m[1])) out.push({ key: m[1], n: Number(m[2]) });
  }
  return out;
}
export const floorsParam = (fs: Floor[]) => fs.filter((f) => f.n > 0).map((f) => `${f.key}:${f.n}`).join(",") || "none";
export const volumeLabel = (key: string) => V[key]?.label ?? key;

const PER_WEEK: Record<ScatterPosition, number> = { WR: 4.2, TE: 3, RB: 6.7, QB: 15 };
/** The automatic minimums, by the length of the window: weeks 10–15 → 4 games and 25 targets. Never applied over a
 * number someone typed. Under a game situation the counts are only those plays, so nothing is assumed. */
export function autoMinimums(pos: ScatterPosition, weeks: number, situation: boolean): { games: number; floors: Floor[] } {
  if (situation) return { games: 1, floors: [] };
  return { games: Math.min(8, Math.ceil(weeks * 0.6)), floors: [{ key: BY_POSITION[pos][0], n: Math.max(5, 5 * Math.round((PER_WEEK[pos] * weeks) / 5)) }] };
}

// ------------------------------------------------------------------------------------------------ the axes
export const axesOf = (f: StatsFrame, pos: ScatterPosition): Map<string, Metric> => new Map([...metricsOf(f)].filter(([, c]) => c.positions.includes(pos)));

const GROUP: Record<string, string> = {
  "Games and points": "Scoring", "Expected points": "Scoring", Snaps: "Role", "Snaps and routes": "Role", "Red zone": "Red zone", Receiving: "Receiving", "Role change": "Role",
  "Air yards": "Receiving", Rushing: "Rushing", Passing: "Passing", Efficiency: "Efficiency", "Next Gen Stats": "Tracking", Charting: "Charting", "Advanced (PFR)": "Charting",
}; // prettier-ignore
export const AXIS_GROUPS = ["Scoring", "Role", "Routes", "Red zone", "Receiving", "Rushing", "Passing", "Efficiency", "Tracking", "Charting", "Other"];
export const axisGroup = (c: Metric): string => (c.group === "Snaps and routes" && c.kind !== "share" ? "Routes" : c.kind === "share" && c.group !== "Red zone" && c.group !== "Games and points" ? "Role" : (GROUP[c.group ?? ""] ?? "Other"));

/** The name on an axis and in the title: this screen is all fantasy points, so the word goes. */
export const axisName = (c: Metric) => c.label.replace(/^Fantasy points/, "Points").replace(/^Expected fantasy points/, "Expected points");

export interface Preset {
  id: string;
  label: string;
  x: string;
  y: string;
  positions: ScatterPosition[];
  corners?: [string, string, string, string]; // top left, top right, bottom left, bottom right: this pair, this way round
}
const REC: ScatterPosition[] = ["WR", "TE"];
const STEADY = (what: string): Preset["corners"] => [`Fewer successes, higher ${what}`, `More successes, higher ${what}`, `Fewer successes, lower ${what}`, `More successes, lower ${what}`];
export const PRESETS: Preset[] = [
  { id: "scoring", label: "Actual and expected points", x: EXPECTED, y: ACTUAL, positions: SCATTER_POSITIONS, corners: ["Fewer expected, more scored", "More expected, more scored", "Fewer expected, fewer scored", "More expected, fewer scored"] },
  { id: "first-read", label: "First reads and targets", x: "first_read_target_share", y: "target_share", positions: REC },
  { id: "downfield", label: "Volume and depth", x: "target_share", y: "air_yards_share", positions: REC },
  { id: "red-zone", label: "Targets near the goal line", x: "target_share", y: "red_zone_target_share", positions: REC },
  { id: "depth", label: "Target depth and catches", x: "adot", y: "catch_rate", positions: REC },
  { id: "separation", label: "Separation and targets", x: "separation", y: "target_share", positions: REC },
  { id: "routes", label: "Route participation and targets per route", x: "route_participation", y: "tprr_proxy", positions: [...REC, "RB"] },
  { id: "route-eff", label: "Targets and yards per route", x: "tprr_proxy", y: "yprr_proxy", positions: [...REC, "RB"] },
  { id: "man-zone", label: "Yards per route: man and zone", x: "yprr_man", y: "yprr_zone", positions: REC },
  { id: "rush-eff", label: "Rushing success and EPA", x: "rushing_success_rate", y: "epa_per_carry", positions: ["RB"], corners: STEADY("EPA") },
  { id: "contact", label: "Before and after contact", x: "yards_before_contact_per_carry", y: "yards_after_contact_per_carry", positions: ["RB"] },
  { id: "tackles", label: "Broken tackles and contact", x: "broken_tackle_rate", y: "yards_after_contact_per_carry", positions: ["RB"] },
  { id: "boxes", label: "Heavy boxes and yards over expected", x: "stacked_box_rate", y: "ryoe_per_attempt", positions: ["RB"] },
  { id: "backfield", label: "Backfield role", x: "carry_share", y: "target_share", positions: ["RB"] },
  { id: "pass-eff", label: "Dropback success and EPA", x: "passing_success_rate", y: "epa_per_dropback", positions: ["QB"], corners: STEADY("EPA") },
  { id: "pressure", label: "Pressure and sacks", x: "pressure_rate", y: "sack_rate", positions: ["QB"] },
  { id: "touchdowns", label: "Touchdowns and points over expected", x: "touchdown_points_per_game", y: "points_over_expected_per_game", positions: SCATTER_POSITIONS },
  // the plain ones, last: what a game situation still has
  { id: "work-rec", label: "Target share and yards", x: "target_share", y: "receiving_yards_per_game", positions: REC },
  { id: "work-rush", label: "Carry share and yards", x: "carry_share", y: "rushing_yards_per_game", positions: ["RB"] },
  { id: "work-pass", label: "Attempts and passing yards", x: "attempts_per_game", y: "passing_yards_per_game", positions: ["QB"] },
  { id: "mobility", label: "Scrambles and rushing yards", x: "scrambles_per_game", y: "rushing_yards_per_game", positions: ["QB"] },
]; // prettier-ignore
const varies = (xs: number[]) => xs.length >= 2 && Math.max(...xs) - Math.min(...xs) > WEEKS_ZERO;
/** The presets worth offering: both stats exist for the position and neither is empty or constant among `rows`. */
export function presetsFor(pos: ScatterPosition, axes: Map<string, Metric>, rows: StatsRow[]): Preset[] {
  return PRESETS.filter((s) => {
    if (!s.positions.includes(pos) || !axes.has(s.x) || !axes.has(s.y)) return false;
    const both = rows.map((p) => [measure(p, s.x), measure(p, s.y)]).filter((v): v is [number, number] => v[0] !== null && v[1] !== null);
    return varies(both.map((v) => v[0])) && varies(both.map((v) => v[1]));
  });
}
/** The y = x line means something only for the same quantity counted two ways, whichever way round: its words. */
const SAME: Record<string, string> = {
  [`${EXPECTED}|${ACTUAL}`]: "actual = expected", "expected_points|points": "actual = expected", "yprr_man|yprr_zone": "the same against man and zone", "tprr_man|tprr_zone": "the same against man and zone",
}; // prettier-ignore
export const equalPair = (x: string, y: string): string | null => SAME[`${x}|${y}`] ?? SAME[`${y}|${x}`] ?? null;

/** Stats that need who-was-on-the-field data: published after the season, so the last completed one has them. */
const AFTER_SEASON = new Set(["route_participation", "tprr_proxy", "yprr_proxy", "fdprr_proxy", "yprr_man", "yprr_zone", "tprr_man", "tprr_zone"]);
export interface Missing {
  id: string;
  label: string;
  reason: string;
  later: boolean; // an earlier season has it
}
/** The catalogue's stats this position could have and these numbers do not, each with the server's reason. */
export const missingOf = (f: StatsFrame, pos: ScatterPosition, inSeason: boolean): Missing[] =>
  f.catalogue
    .filter((c) => c.available === false && c.status !== "planned" && c.positions.includes(pos))
    .map((c) => ({ id: c.id, label: c.label, reason: c.reason ?? "Not available for these weeks.", later: inSeason && AFTER_SEASON.has(c.id) }))
    .sort((a, b) => Number(b.later) - Number(a.later));

// ------------------------------------------------------------------------------------------------ the field
export interface Choice {
  x: string;
  y: string;
  games: number;
  floors: Floor[];
  nfl: string;
  ref: Ref;
  rank: RankBy;
}
export interface Point {
  p: StatsRow;
  x: number;
  y: number;
}
export interface Guide {
  x: number;
  y: number;
  cohort: { size: number; members: StatsRow[]; plotted: number; last: number; tie: boolean; unranked: number } | null;
}
export interface Fit {
  slope: number;
  b: number;
  r2: number;
  n: number;
}
export interface Field {
  eligible: StatsRow[];
  points: Point[];
  missing: number; // eligible, but X or Y is unknown
  guide: Guide | null;
  fit: Fit | null;
}

/** Why a player is outside the eligible group, in words (null: he is in it). */
export function excluded(p: StatsRow, c: Pick<Choice, "games" | "floors" | "nfl">): string | null {
  if (c.nfl && teamLabel(p.team) !== c.nfl && p.team !== c.nfl) return `plays for ${teamLabel(p.team) ?? "no team"}, not ${c.nfl}`;
  if (p.games < c.games) return `${p.games} game${p.games === 1 ? "" : "s"}, minimum ${c.games}`;
  for (const f of c.floors) {
    const v = volume(p, f.key);
    if (v === null) return `no count of ${volumeLabel(f.key)}`;
    if (v < f.n) return `${v} ${volumeLabel(f.key)}, minimum ${f.n}`;
  }
  return null;
}

export function cohortOf(eligible: StatsRow[], size: number, rank: RankBy): { members: StatsRow[]; last: number; tie: boolean; unranked: number } | null {
  const key = rank === "ppg" ? ACTUAL : EXPECTED;
  const ranked = eligible.filter((p) => measure(p, key) !== null).sort((a, b) => measure(b, key)! - measure(a, key)! || a.gsis_id.localeCompare(b.gsis_id));
  if (ranked.length < size) return null;
  const last = measure(ranked[size - 1], key)!;
  // a tie on the last place keeps everyone level with it: no player is dropped by the order of his id
  const members = ranked.filter((p) => measure(p, key)! >= last);
  return { members, last, tie: members.length > size, unranked: eligible.length - ranked.length };
}

const mean = (v: number[]) => v.reduce((a, b) => a + b, 0) / v.length;
const median = (v: number[]) => {
  const s = [...v].sort((a, b) => a - b);
  return (s[Math.floor(s.length / 2)] + s[Math.floor((s.length - 1) / 2)]) / 2;
};

export function fitOf(pts: Pick<Point, "x" | "y">[]): Fit | null {
  if (pts.length < 5 || !varies(pts.map((q) => q.x)) || !varies(pts.map((q) => q.y))) return null;
  const mx = mean(pts.map((q) => q.x));
  const my = mean(pts.map((q) => q.y));
  let xx = 0, yy = 0, xy = 0; // prettier-ignore
  for (const q of pts) {
    xx += (q.x - mx) ** 2;
    yy += (q.y - my) ** 2;
    xy += (q.x - mx) * (q.y - my);
  }
  return { slope: xy / xx, b: my - (xy / xx) * mx, r2: (xy * xy) / (xx * yy), n: pts.length };
}

export function fieldOf(pool: StatsRow[], c: Choice): Field {
  const eligible = pool.filter((p) => excluded(p, c) === null);
  const points: Point[] = [];
  for (const p of eligible) {
    const x = measure(p, c.x);
    const y = measure(p, c.y);
    if (x !== null && y !== null) points.push({ p, x, y });
  }
  let guide: Guide | null = null;
  if (c.ref === "mean" || c.ref === "median") {
    const mid = c.ref === "mean" ? mean : median;
    if (points.length) guide = { x: mid(points.map((q) => q.x)), y: mid(points.map((q) => q.y)), cohort: null };
  } else if (c.ref !== "off") {
    const size = c.ref === "top10" ? 10 : 12;
    const group = cohortOf(eligible, size, c.rank);
    const ids = new Set(group?.members.map((p) => p.gsis_id));
    const on = points.filter((q) => ids.has(q.p.gsis_id));
    if (group && on.length) guide = { x: mean(on.map((q) => q.x)), y: mean(on.map((q) => q.y)), cohort: { size, ...group, plotted: on.length } };
  }
  return { eligible, points, missing: eligible.length - points.length, guide, fit: fitOf(points) };
}

const rankWord = (r: RankBy) => (r === "ppg" ? "points per game" : "expected points per game");
/** "Top 12 by points per game, mean (11 of 12 plotted)". */
export function guideWords(c: Choice, g: Guide | null): string {
  if (!g) return "";
  if (!g.cohort) return c.ref === "mean" ? "Mean of plotted players" : "Median of plotted players";
  const { members, plotted, size } = g.cohort;
  return `Top ${size} by ${rankWord(c.rank)}, mean${plotted < members.length || members.length !== size ? ` (${plotted} of ${members.length} plotted)` : ""}`;
}
/** Who is in the reference group and how it was picked. */
export function cohortWords(c: Choice, g: Guide | null, by: Metric | undefined): string {
  const k = g?.cohort;
  if (!k) return "";
  return [
    `Ranked by ${rankWord(c.rank)} among players who meet the filters (at least ${c.games} game${c.games === 1 ? "" : "s"}), before missing stats are removed.`,
    `Number ${k.size} has ${show(k.last, by)}; the lines are the group's mean, not that number.`,
    k.tie ? `A tie for number ${k.size} keeps ${k.members.length} players in the group.` : "",
    k.plotted < k.members.length ? `${k.members.length - k.plotted} of them ${k.members.length - k.plotted === 1 ? "has" : "have"} no number on one axis and ${k.members.length - k.plotted === 1 ? "is" : "are"} left out of the mean; nobody takes the place.` : "",
    k.unranked ? `${k.unranked} without that number ${k.unranked === 1 ? "is" : "are"} not ranked.` : "",
    `${k.members.map((p) => p.player_name).join(", ")}.`,
  ].filter(Boolean).join(" "); // prettier-ignore
}

// ------------------------------------------------------------------------------------------------ samples and coverage
const NGS_WEEKS: Record<string, string> = { ngs_targets: "targets", ngs_receptions: "receptions", ngs_rush_attempts: "carries", ngs_pass_attempts: "pass attempts" };
/** The sample a rate rests on and the size under which it is thin: the catalogue's own rule, else the Stats table's. */
const NGS_REC: [string, number, string] = ["ngs_targets", 10, ""];
const NGS_RUSH: [string, number, string] = ["ngs_rush_attempts", 20, ""];
const NGS_PASS: [string, number, string] = ["ngs_pass_attempts", 50, ""];
/** Rates with no minimum of their own in the catalogue: the Stats page's limit for the same sample, and ten team
 * plays for a share of something rare. */
const MORE_SMALL: Record<string, [string, number, string]> = {
  tprr_proxy: ["routes_proxy", 50, ""], yprr_proxy: ["routes_proxy", 50, ""], cushion: NGS_REC, ngs_intended_air_yards: NGS_REC, rush_efficiency: NGS_RUSH, stacked_box_rate: NGS_RUSH, time_to_los: NGS_RUSH, aggressiveness: NGS_PASS, ngs_pass_intended_air_yards: NGS_PASS,
  first_read_target_share: ["team_first_read_targets", 10, "charted team first reads"], red_zone_target_share: ["team_red_zone_targets", 10, "team red-zone targets"],
  red_zone_carry_share: ["team_red_zone_carries", 10, "team red-zone carries"], inside_5_carry_share: ["team_inside_5_carries", 10, "team carries inside the 5"],
}; // prettier-ignore
export function sampleOf(p: StatsRow, c: Metric): { n: number; words: string; thin: boolean } | null {
  const min = (c as Metric & { minimum?: { field: string; n: number } | null }).minimum;
  const [field, floor, word] = min ? [min.field, min.n, min.field.replace(/_pfr$/, "").replace(/^pfr_/, "").replaceAll("_", " ")] : (SMALL[c.id] ?? MORE_SMALL[c.id] ?? [null, 0, ""]);
  const n = field ? num(p[field]) : null;
  if (n === null || !field) return null;
  return { n, words: `${Math.round(n)} ${NGS_WEEKS[field] ?? word}`, thin: n < floor };
}
export const isThin = (p: StatsRow, ...cs: (Metric | undefined)[]) => cs.some((c) => c && sampleOf(p, c)?.thin);

/** The two axes do not rest on the same games: which source stops earlier, or publishes only some of his weeks. */
export function coverageWarning(x: Metric, y: Metric, lastWeek: number | null): string | null {
  const parts = [x, y].flatMap((c) => {
    const end = Number(/(\d+)\s*$/.exec(c.coverage ?? "")?.[1] ?? NaN);
    const late = Number.isFinite(end) && lastWeek !== null && end < lastWeek ? `${c.label} stops at week ${end}` : "";
    const some = c.group === "Next Gen Stats" ? `${c.label} counts only weeks that clear Next Gen Stats' own minimum` : "";
    return [late, some].filter(Boolean);
  });
  const sources = new Set([x, y].map((c) => `${c.group === "Next Gen Stats"}|${c.coverage ?? ""}`));
  return parts.length && sources.size > 1 ? `The two axes cover different games: ${parts.join("; ")}.` : parts.length ? `${parts[0]}.` : null;
}

export const sourcesOf = (...cs: Metric[]) => [...new Set(cs.map((c) => c.source.replace(/^this league's scoring over /, "")))].join("; ");

// ------------------------------------------------------------------------------------------------ the way in, the file
/** Player Stats → the same weeks, situation, NFL team, minimums, scope, search and ticked players on a chart. */
export function fromStats(params: URLSearchParams, o: { position: string; league: string; team: number | null; minGames: number; minOpp: number }): string {
  const qs = new URLSearchParams({ mode: "research", view: "scatter", league: o.league, position: o.position });
  if (o.team !== null) qs.set("team", String(o.team));
  for (const k of ["window", "weeks", "sit", "nfl", "q"]) if (params.get(k)) qs.set(k, params.get(k)!);
  const who = oneOf(SCOPES, params.get("who") === "rostered" ? "others" : params.get("who"), "all");
  if (who !== "all") qs.set("who", who);
  qs.set("min_games", String(o.minGames));
  qs.set("mins", floorsParam([{ key: "opportunities", n: o.minOpp }]));
  (params.get("sel") ?? "").split(",").filter(Boolean).slice(0, 4).forEach((g, i) => qs.set("abcd"[i], g)); // prettier-ignore
  return `/compare?${qs.toString()}`;
}

export interface ScatterFile {
  pool: StatsRow[];
  field: Field;
  choice: Choice;
  x: Metric;
  y: Metric;
  volumes: Volume[];
  pins: string[];
  shown: Set<string>;
  season: number;
  scoring: string;
  window: string;
  situation: string;
  position: string;
  guide: string;
}
/** Every player of the position: the values the chart draws, whether he qualified (and why not), and the flags. */
export function scatterCsv(o: ScatterFile): string {
  const unit = (c: Metric) => (c.format === "pct" ? "percent" : c.format === "pts" ? "fantasy points" : "number");
  const val = (v: number | null, c: Metric) => (v === null ? "" : c.format === "pct" ? Number((v * 100).toFixed(4)) : v);
  const members = new Set(o.field.guide?.cohort?.members.map((p) => p.gsis_id));
  const on = new Set(o.field.points.map((q) => q.p.gsis_id));
  const g = o.field.guide;
  const minimums = [`${o.choice.games}+ games`, ...o.choice.floors.map((f) => `${f.n}+ ${volumeLabel(f.key)}`), o.choice.nfl].filter(Boolean).join("; ");
  const out: unknown[][] = [[
    "Season", "Scoring", "Window", "Plays", "Position", "Filters", "Player", "Player ID", "NFL team", "Games", ...o.volumes.map((v) => `Total ${v.label}`), "Games with expected points",
    `X: ${o.x.label}`, "X unit", `Y: ${o.y.label}`, "Y unit", "Meets filters", "Why not", "Plotted", "Small sample", "Highlighted", "Displayed", "In reference group", "Reference", "Reference X", "Reference Y", "Guide", "Source",
  ]]; // prettier-ignore
  const yes = (b: boolean) => (b ? "yes" : "no");
  for (const p of o.pool) {
    const why = excluded(p, o.choice);
    const inField = on.has(p.gsis_id);
    // a mean or median of the plotted players has the whole field as its group
    const inRef = g ? (g.cohort ? members.has(p.gsis_id) && inField : inField) : false;
    out.push([
      o.season, o.scoring, o.window, o.situation, o.position, minimums, p.player_name, p.gsis_id, p.team, p.games, ...o.volumes.map((v) => volume(p, v.key)), p.games_with_expected,
      val(measure(p, o.x.key), o.x), unit(o.x), val(measure(p, o.y.key), o.y), unit(o.y), yes(why === null), why ?? (inField ? "" : "no number on one axis"), yes(inField), yes(!!isThin(p, o.x, o.y)),
      yes(o.pins.includes(p.gsis_id)), yes(o.shown.has(p.gsis_id)), yes(inRef), guideWords(o.choice, g), g ? val(g.x, o.x) : "", g ? val(g.y, o.y) : "", o.guide, sourcesOf(o.x, o.y),
    ]); // prettier-ignore
  }
  return out.map((r) => r.map(csvCell).join(",")).join("\r\n");
}
