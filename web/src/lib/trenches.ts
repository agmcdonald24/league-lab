// ---- TR-1 (docs/TRENCHES.md): In the Trenches, the pure part — the view's URL, which offense shows first, the filters,
// the shares (always from counts: no denominator is "Unavailable", never 0 %), the what-if arithmetic (local to the
// page, never in a link) and the line's slot-by-game grid. No runes and no fetch, so the tests import it directly.
import type { TrAvailability, TrDefender, TrGroup, TrLine, TrLinePlayer, TrReport, TrRosterSlot, TrSlateRow, TrTone } from "./api";
import { surname as familyName } from "./personName";
import { teamLabel, TEAMS } from "./theme";

// ---- the URL. The board's own keys (q game tone bshow bsort boff) are never read or written here.
export const OWN_KEYS = ["tw", "tg", "offense", "tq", "tmine", "tchg"] as const;
const BACK_KEY = "tb"; // ---- UX-1: the back a link was about (his gsis id): the redesign marks him, whoever leads the backfield
const DRAWER_KEYS = ["pane", "from", "tab", "vs", "v", "t"];
export const isTrenches = (p: URLSearchParams) => p.get("panel") === "trenches" && (p.get("bpos") ?? "").toUpperCase() === "RB";

export const TRENCHES_PATH = "/matchups?view=everyone&bpos=RB&panel=trenches";

export interface TrenchTarget {
  offense?: string | null;
  game_id?: string | null;
  week?: number | null;
  back?: string | null; // ---- UX-1
}
/** A link to one offense's view. From Matchups (`keep`) the board's parameters ride along untouched; from elsewhere only
 *  the league and the team do. No game id: the view finds the offense's game in the week. */
export function trenchesHref(t: TrenchTarget, ctx: { league?: string | null; team?: number | string | null }, keep?: URLSearchParams | null): string {
  const p = new URLSearchParams(keep ? keep.toString() : "");
  for (const k of [...OWN_KEYS, BACK_KEY, ...DRAWER_KEYS]) p.delete(k);
  if (ctx.league && !p.has("league")) p.set("league", String(ctx.league));
  if (ctx.team != null && ctx.team !== "" && !p.has("team")) p.set("team", String(ctx.team));
  p.set("view", "everyone");
  p.set("bpos", "RB");
  p.set("panel", "trenches");
  if (t.week != null) p.set("tw", String(t.week));
  if (t.game_id) p.set("tg", t.game_id);
  if (t.offense) p.set("offense", t.offense);
  if (t.back) p.set(BACK_KEY, t.back);
  return `/matchups?${p.toString()}`;
}

// ---- the slate
export type MineMap = ReadonlyMap<string, TrRosterSlot>;
export const rowKey = (r: { game_id: string; offense: string }) => `${r.game_id}|${r.offense}`;
export const isMine = (r: TrSlateRow, mine: MineMap) => r.backs.some((b) => mine.has(b.gsis_id)) || (r.back_ids ?? []).some((id) => mine.has(id));
/** The backs a slate row names: those with a carry lately, and yours whatever his work. */
export const slateBacks = (r: TrSlateRow, mine: MineMap) => r.backs.filter((b) => (b.carries ?? 0) > 0 || mine.has(b.gsis_id));
export interface TrFilters {
  q: string;
  mine: boolean;
  changes: boolean;
}
const plain = (s: string) =>
  s
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase();
export function matchesSearch(r: TrSlateRow, q: string): boolean {
  const s = plain(q.trim());
  if (!s) return true;
  const teams = [r.offense, r.defense].flatMap((t) => [t, teamLabel(t) ?? "", TEAMS[t]?.name ?? ""]);
  return plain([...teams, ...r.backs.map((b) => b.player_name)].join(" ")).includes(s);
}
export const passes = (r: TrSlateRow, f: TrFilters, mine: MineMap) => (!f.mine || isMine(r, mine)) && (!f.changes || r.has_change) && matchesSearch(r, f.q);
/** The filters that keep `r` off the slate, one by one (a flip clears only these). */
export function conflicts(r: TrSlateRow, f: TrFilters, mine: MineMap): (keyof TrFilters)[] {
  const out: (keyof TrFilters)[] = [];
  if (!matchesSearch(r, f.q)) out.push("q");
  if (f.mine && !isMine(r, mine)) out.push("mine");
  if (f.changes && !r.has_change) out.push("changes");
  return out;
}
const byKickoff = (a: TrSlateRow, b: TrSlateRow) => (a.kickoff_at ?? "9999").localeCompare(b.kickoff_at ?? "9999");
/** What shows when no offense was asked for: a game of your backs still to play, then the next kickoff, then the first. */
export function defaultRow(rows: TrSlateRow[], mine: MineMap): TrSlateRow | null {
  const toPlay = rows.filter((r) => !r.state).sort(byKickoff);
  return toPlay.find((r) => isMine(r, mine)) ?? toPlay[0] ?? rows[0] ?? null;
}
/** The offense the URL asks for, checked against the week. `missing`: it has no game here (a bye, a wrong link). */
export function askedRow(rows: TrSlateRow[], gameId: string | null, offense: string | null): { row: TrSlateRow | null; missing: string | null } {
  if (!offense && !gameId) return { row: null, missing: null };
  const inGame = rows.filter((r) => r.game_id === gameId);
  if (!offense) return { row: inGame[0] ?? null, missing: inGame.length ? null : "That game" };
  const row = inGame.find((r) => r.offense === offense) ?? rows.find((r) => r.offense === offense) ?? null;
  return { row, missing: row ? null : (teamLabel(offense) ?? offense) };
}
export const otherSide = (rows: TrSlateRow[], r: TrSlateRow) => rows.find((x) => x.game_id === r.game_id && x.offense === r.defense) ?? null;

export const SLOT_WORDS: Record<TrRosterSlot, string> = { starter: "Your starter", bench: "Your bench", ir: "Your IR", taxi: "Your taxi" };
export const STATE_WORDS = { started: "Started", final: "Final" } as const;

/** The Week page's and home's few rows: the games of your backs still to play (starters' first), else the next games
 *  with a change. */
export function promoRows(rows: TrSlateRow[], mine: MineMap, limit = 3): { own: boolean; rows: { r: TrSlateRow; names: string[] }[] } {
  const next = rows.filter((r) => !r.state).sort(byKickoff);
  const starts = (r: TrSlateRow) => r.backs.some((b) => mine.get(b.gsis_id) === "starter");
  const own = next.filter((r) => r.backs.some((b) => mine.has(b.gsis_id))).sort((a, b) => Number(starts(b)) - Number(starts(a)));
  const pick = own.length ? own : next.filter((r) => r.has_change);
  return { own: own.length > 0, rows: pick.slice(0, limit).map((r) => ({ r, names: r.backs.filter((b) => mine.has(b.gsis_id)).map((b) => b.player_name) })) };
}

// ---- words
export const pairWords = (r: { offense: string; defense: string; is_home: boolean }) =>
  `${teamLabel(r.offense)} ${r.is_home ? "vs" : "at"} ${teamLabel(r.defense)}`;
/** "Dec 27, 3:38 PM ET" ("" for unknown). */
export function stamp(iso: string | null | undefined): string {
  if (!iso) return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  return `${d.toLocaleString("en-US", { month: "short", day: "numeric", hour: "numeric", minute: "2-digit", timeZone: "America/New_York" })} ET`;
}
export function weekWords(weeks: number[] | null | undefined): string {
  const w = [...(weeks ?? [])].sort((a, b) => a - b);
  if (!w.length) return "";
  if (w.length === 1) return `week ${w[0]}`;
  const runs: number[][] = [];
  for (const x of w) {
    const last = runs[runs.length - 1];
    if (last && x === last[last.length - 1] + 1) last.push(x);
    else runs.push([x]);
  }
  return `weeks ${runs.map((r) => (r.length > 1 ? `${r[0]}–${r[r.length - 1]}` : r[0])).join(", ")}`;
}
export const gamesWords = (n: number | null | undefined) => (n == null ? "" : `${n} game${n === 1 ? "" : "s"}`);
/** The family name for a small cell, its particle kept and its suffix dropped ("Cole Van Lanen Jr." → "Van Lanen"). */
export const surname = (name: string): string => familyName(name).replace(/\s+(jr\.?|sr\.?|ii|iii|iv|v)$/i, "") || name;
export const TONE_CLASS: Record<TrTone, string> = { out: "text-bad", q: "text-warn", new: "text-accent", same: "text-ink-2", unknown: "text-ink-3" };
export const availClass = (a: TrAvailability | null | undefined) =>
  a?.tone === "out" ? "text-bad" : a?.tone === "q" ? "text-warn" : a?.tone === "unknown" ? "text-ink-3" : "text-ink-2";
/** The few letters under a name on the field: "Out", "Ques.", "No report"; null when there is nothing to flag. */
const TAG: Partial<Record<TrAvailability["code"], string>> = {
  out: "Out",
  reserve: "Reserve",
  suspended: "Susp.",
  inactive: "Inactive",
  left_team: "Left team",
  doubtful: "Doubtful",
  questionable: "Ques.",
  practice_squad: "Prac. squad",
  pending: "No report",
};
export const availTag = (a: TrAvailability | null | undefined) => (a ? (TAG[a.code] ?? null) : null);
export const reportMissing = (r: TrReport | null | undefined) => !r || r.status !== "in";

// ---- shares, from the counts
export function pct(num: number | null | undefined, den: number | null | undefined): number | null {
  if (num == null || den == null || den <= 0) return null;
  return (100 * num) / den;
}
export function pctWords(num: number | null | undefined, den: number | null | undefined): string {
  const p = pct(num, den);
  if (p === null) return "Unavailable";
  if (p > 0 && p < 1) return "under 1%";
  return `${Math.round(p)}%`;
}
export const ofWords = (num: number | null | undefined, den: number | null | undefined) => (num == null || den == null ? "Unavailable" : `${num} of ${den}`);

// ---- the what-if: a questionable player taken as out or active on this page only
export type Assumed = "out" | "active";
export type Scenario = Readonly<Record<string, Assumed>>;
export interface Workload {
  den: number;
  out: number;
  doubtful: number;
  questionable: number;
  unresolved: number;
  available: number;
}
export function workloadOf(g: TrGroup | null | undefined): Workload | null {
  if (!g || g.status !== "ready" || !g.snaps || g.out == null) return null;
  return { den: g.snaps, out: g.out, doubtful: g.doubtful ?? 0, questionable: g.questionable ?? 0, unresolved: g.unresolved ?? 0, available: g.available ?? 0 };
}
export const questionableIn = (players: TrDefender[], group: "interior" | "edge") =>
  players.filter((p) => p.group === group && p.availability.code === "questionable" && (p.snaps ?? 0) > 0);
/** The group's counts with the assumed players moved out of "questionable". The denominator never moves. */
export function assume(w: Workload, players: TrDefender[], s: Scenario): Workload {
  const r = { ...w };
  for (const p of players) {
    const a = s[p.gsis_id];
    if (!a || p.availability.code !== "questionable") continue;
    const n = Math.min(p.snaps ?? 0, r.questionable);
    r.questionable -= n;
    if (a === "out") r.out += n;
    else r.available += n;
  }
  return r;
}

// ---- the line's grid: a row per slot, a column per game (oldest first), then this week's projection
export const SLOTS = ["LT", "LG", "C", "RG", "RT"] as const;
export interface LineCell {
  gsis_id: string;
  player_name: string;
  snaps: number | null;
  mark: "new" | "moved" | null; // against the game before it
}
export interface LineColumn {
  key: string;
  week: number | null; // null: this week's projection
  opponent: string | null;
  slots: Record<string, LineCell | null> | null; // null: the five are known, their slots are not
  names: LineCell[];
}
export function lineColumns(line: TrLine): LineColumn[] {
  const cols: LineColumn[] = [];
  let prev: Map<string, string | null> | null = null;
  const add = (key: string, week: number | null, opponent: string | null, hasSlots: boolean, players: { slot: string | null; gsis_id: string; player_name: string; offense_snaps?: number | null }[]) => {
    const names = players.map((p): LineCell => {
      const before = prev?.get(p.gsis_id);
      const mark = !prev ? null : before === undefined ? "new" : hasSlots && before && p.slot && before !== p.slot ? "moved" : null;
      return { gsis_id: p.gsis_id, player_name: p.player_name, snaps: p.offense_snaps ?? null, mark };
    });
    const at = (slot: string) => names[players.findIndex((p) => p.slot === slot)] ?? null;
    cols.push({ key, week, opponent, names, slots: hasSlots ? Object.fromEntries(SLOTS.map((s) => [s, at(s)])) : null });
    prev = players.length ? new Map(players.map((p) => [p.gsis_id, hasSlots ? p.slot : null])) : null;
  };
  for (const g of line.history) add(g.game_id, g.week, g.opponent, g.has_slots, g.players);
  if (line.projected.length) add("projected", null, null, line.status === "slots", line.projected);
  return cols;
}
/** The projected five in slot order (names without slots keep the API's order). */
export function projectedFive(line: TrLine): TrLinePlayer[] {
  if (line.status !== "slots") return line.projected;
  return SLOTS.map((s) => line.projected.find((p) => p.slot === s)).filter((p): p is TrLinePlayer => !!p);
}
