// UX-1 (docs/UX_OVERHAUL.md § WR vs CB): the pure part of the view, starting with its address. The receiver is his
// gsis id, never his name. The board's own keys (q game tone bshow bsort boff) and the trenches' (tw tg …) are not ours.
import type { BoardCorner, BoardRow, CbMatchup } from "./api";
import { columnLabels, surname } from "./personName";
import { teamLabel } from "./theme";

export const COVERAGE_KEYS = ["wr", "cq", "cg", "cmine", "cm"] as const; // receiver, search, game, my receivers, metric ("share", else counts)
const DRAWER_KEYS = ["pane", "from", "tab", "vs", "v", "t"];
export const COVERAGE_PATH = "/matchups?view=everyone&bpos=WR&panel=coverage";
export const isCoverage = (p: URLSearchParams) => p.get("panel") === "coverage";

export interface CoverageTarget {
  wr?: string | null; // gsis id
  game_id?: string | null;
}
/** A link to one receiver's matchup. `keep`: the parameters on screen ride along (filters, season); from elsewhere only
 *  the league and the team do. */
export function coverageHref(t: CoverageTarget, ctx: { league?: string | null; team?: number | string | null }, keep?: URLSearchParams | null): string {
  const p = new URLSearchParams(keep ? keep.toString() : "");
  for (const k of ["wr", ...DRAWER_KEYS]) p.delete(k);
  if (ctx.league && !p.has("league")) p.set("league", String(ctx.league));
  if (ctx.team != null && ctx.team !== "" && !p.has("team")) p.set("team", String(ctx.team));
  p.set("view", "everyone");
  p.set("bpos", "WR");
  p.set("panel", "coverage");
  if (t.game_id) p.set("cg", t.game_id);
  if (t.wr) p.set("wr", t.wr);
  return `/matchups?${p.toString()}`;
}

// ---- the address
const GSIS = /^\d{2}-\d{7}$/;
export interface CoverageView {
  wr: string | null; // a gsis id, or null: the default shows
  q: string;
  game: string;
  mine: boolean;
  count: boolean; // the metric: raw counts, else shares
}
export function readCoverage(p: URLSearchParams): CoverageView {
  const wr = p.get("wr")?.trim() ?? "";
  return { wr: GSIS.test(wr) ? wr : null, q: p.get("cq") ?? "", game: p.get("cg") ?? "", mine: p.get("cmine") === "1", count: p.get("cm") !== "share" };
}

// ---- the call. The API owns it: nothing here turns a share, a bar or a number of names into a surer word.
export type CallKind = "likely" | "either" | "unclear" | "none";
export const CALL_LABEL: Record<CallKind, string> = { likely: "Likely", either: "Either corner", unclear: "Coverage unclear", none: "No call" };
export function callOf(r: BoardRow): CallKind {
  const c = r.context.cb?.certainty;
  const named = namedOf(r).length;
  if (c === "likely" && named > 0) return "likely";
  if (c === "unclear" || c === "likely") return named >= 2 ? "either" : "unclear";
  return "none";
}
/** The corners the call names, those with a name (a vacant spot is never an anonymous opponent). */
export const namedOf = (r: BoardRow): BoardCorner[] => (r.cb_detail?.named ?? []).filter((c) => !!c.name);
const SIDE: Record<string, string> = { "left corner": "Left CB", "right corner": "Right CB", "slot corner": "Slot CB" };
export const sideWords = (side: string | null | undefined) => SIDE[side ?? ""] ?? "CB";
const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);
const stop = (s: string) => (/[.!?]$/.test(s) ? s : `${s}.`);
/** "No corner named" and why, in a few words. */
export function noCallTag(r: BoardRow): string {
  const w = r.context.cb?.words ?? "";
  if (/too few targets/i.test(w)) return "Limited sample";
  if (/depth chart/i.test(w)) return "Awaiting depth chart";
  if (/not expected to play/i.test(w)) return /\bare not\b/.test(w) ? "Listed corners out" : "Listed corner out";
  return "No estimate this week";
}

// ---- where his targets went, from the offense's view (never turned round: the mart already counts it that way)
export type Locations =
  | { kind: "counts" | "shares"; left: number; middle: number; right: number; located: number | null; words: string } // counts, or fractions
  | { kind: "none"; words: string }; // no denominator: the reason, never three zeros
const num = (x: unknown): x is number => typeof x === "number" && Number.isFinite(x);
const since = (first: number, season: number, through: number | null | undefined) =>
  through ? `${first} season through week ${through} of ${season}` : `${first} season`;
/** `mine`: the same receiver's row of the private overlay, used only for the same game. */
export function locationsOf(r: BoardRow, season: number, week: number | null, mine?: CbMatchup | null): Locations {
  const t = r.target_locations;
  const m = !t && mine && mine.gsis_id === r.gsis_id && mine.game_id === r.game_id && mine.season === season && mine.week === week ? mine : null;
  const period = t ? since(t.first_season, t.season, t.through_week) : since(season - 1, season, week ? week - 1 : null);
  const counts = t ? [t.left, t.middle, t.right] : m ? [m.tgt_left, m.tgt_middle, m.tgt_right] : [];
  const located = t ? t.located : (m?.located_targets ?? null);
  if (located === 0) return { kind: "none", words: `No target of his has a recorded direction (${period}).` };
  if (located !== null && counts.length === 3 && counts.every(num)) {
    const [left, middle, right] = counts as number[];
    return { kind: "counts", left, middle, right, located, words: period };
  }
  if (m && num(m.left_share) && num(m.middle_share) && num(m.right_share))
    return { kind: "shares", left: m.left_share, middle: m.middle_share, right: m.right_share, located, words: period };
  return { kind: "none", words: "No location sample available for him yet." };
}
export interface Zone {
  key: "left" | "middle" | "right";
  count: number | null; // null when only shares exist: a count is never worked back from a rounded share
  share: number; // 0–1
  most: boolean; // the one largest side
}
export function zonesOf(l: Locations): Zone[] {
  if (l.kind === "none") return [];
  const v = { left: l.left, middle: l.middle, right: l.right };
  const den = l.kind === "counts" ? (l.located ?? 0) : 1;
  const top = Math.max(v.left, v.middle, v.right);
  const alone = Object.values(v).filter((x) => x === top).length === 1;
  return (["left", "middle", "right"] as const).map((key) => ({ key, count: l.kind === "counts" ? v[key] : null, share: den > 0 ? v[key] / den : 0, most: alone && v[key] === top }));
}
export const shareWords = (x: number) => (x > 0 && x < 0.01 ? "under 1%" : `${Math.round(100 * x)}%`);

/** One evidence sentence under the pairing. */
export function callSentence(r: BoardRow, l: Locations): string {
  const kind = callOf(r);
  const named = namedOf(r);
  const [a, b] = columnLabels(named.map((c) => c.name)); // the first name too when both share a surname
  const his = surname(r.player_name);
  const z = zonesOf(l);
  const side = (k: string) => shareWords(z.find((x) => x.key === k)?.share ?? 0);
  if (kind === "likely") {
    if (z.length) {
      const [lean, other] = z[0].share > z[2].share ? ["left", "right"] : ["right", "left"];
      const head = `${side(lean)} of ${possessive(his)} targets went ${lean} and ${side(other)} ${other}.`;
      // the offense's left faces the defense's right corner; with nobody listed there the call falls to another one
      const faces = lean === "left" ? "right corner" : "left corner";
      return named[0].side === faces ? `${head} ${a} is the ${named[0].side} on that side.` : `${head} ${teamLabel(r.opponent)} lists no corner on that side, so the call falls to ${a}.`;
    }
    const w = r.cb_detail?.certainty_words?.replace(/^likely: /, "");
    return w ? stop(cap(w.replace("his targets", `${possessive(his)} targets`).replace("to that side", `to ${possessive(a)} side`))) : `${a} is the likely corner across from him.`;
  }
  if (kind === "either") {
    const split = z.length ? `${possessive(his)} targets split ${side("left")} left and ${side("right")} right.` : null;
    const w = r.cb_detail?.certainty_words?.replace(/^unclear: /, "").replace(/, so either corner$/, "").replace(/(\d+%) of his targets one way, (\d+%) the other/, `$1 of ${possessive(his)} targets go one way and $2 the other`);
    return `${split ?? (w ? stop(cap(w)) : "Neither side leads clearly.")} It could be ${a} or ${b}.`;
  }
  if (kind === "unclear")
    return a ? `${a} may be across from him. The other side is just as likely, and ${teamLabel(r.opponent)} lists no corner there.` : "The report does not settle on a corner for him.";
  const few = /too few targets/i.test(r.context.cb?.words ?? "") && l.kind === "counts";
  if (few) return `Only ${l.located} of his targets ${l.located === 1 ? "has" : "have"} a recorded direction, too few to tell his side.`;
  const why = (r.context.cb?.words ?? "").replace(/^no corner call:\s*/i, "").trim();
  return why ? stop(cap(why)) : "There is no coverage estimate for him this week.";
}
export const possessive = (s: string) => `${s}${/s$/i.test(s) ? "’" : "’s"}`;

/** "No. 12 of 74": 1 is the hardest to throw on. Not ranked is said, never a number. */
export const rankWords = (rank: number | null | undefined, n: number | null | undefined) => (rank == null ? "Unranked" : `No. ${rank}${n ? ` of ${n}` : ""}`);
/** The corner's id: the board's, else (an older answer) the overlay's for the same slot of the same game. */
export function cornerId(c: BoardCorner, r: BoardRow, mine?: CbMatchup | null): string | null {
  if (c.gsis_id) return c.gsis_id;
  if (!mine || mine.gsis_id !== r.gsis_id || mine.game_id !== r.game_id) return null;
  return (c.side === "right corner" ? mine.rcb_gsis_id : c.side === "left corner" ? mine.lcb_gsis_id : c.side === "slot corner" ? mine.nb_gsis_id : null) ?? null;
}
/** His line against them, only when the sentence carries its own sample and dates ("… on 7 targets … (2025)."). */
export function historyOf(r: BoardRow): string | null {
  const h = r.cb_detail?.history?.trim();
  return h && callOf(r) !== "none" && /\d+ targets?\b/.test(h) && /\b20\d\d\b|this season/.test(h) ? h : null;
}
/** What changed in the defense's corners since its numbers were earned; null when nothing is known to have. */
export function personnelOf(r: BoardRow): string | null {
  const c = r.matchup_evidence?.changed;
  return c?.kind === "changed" && c.words ? stop(cap(c.words)) : null;
}

// ---- your receivers (the private overlay)
export const SLOT_BADGE: Record<string, string> = { starter: "Starter", bench: "Bench", ir: "IR", taxi: "Taxi" };
/** gsis id → where he sits. An older answer only knows the starters: the rest are "Your team", not guessed as bench. */
export function badgesOf(rows: CbMatchup[]): Map<string, string> {
  return new Map(rows.filter((m) => m.position === "WR").map((m) => [m.gsis_id, m.roster_slot ? SLOT_BADGE[m.roster_slot] : m.is_starter ? "Starter" : "Your team"]));
}
/** The receiver a manager sees first: a starter still to play, any starter with a game, then anyone of his. */
export function myDefault(rows: BoardRow[], badges: ReadonlyMap<string, string>): string | null {
  const own = rows.filter((r) => badges.has(r.gsis_id)).sort((a, b) => (b.proj_points ?? -1) - (a.proj_points ?? -1));
  const starts = own.filter((r) => badges.get(r.gsis_id) === "Starter");
  return (starts.find((r) => !r.game_state) ?? starts[0] ?? own.find((r) => !r.game_state) ?? own[0])?.gsis_id ?? null;
}
const plain = (s: string) =>
  s
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .replace(/[^a-z0-9 ]/g, "");
export const passesFilters = (r: { player_name: string; game_id?: string | null }, q: string, game: string) => (!game || r.game_id === game) && plain(r.player_name).includes(plain(q.trim()));
/** Flip sides: the other offense's receiver in the same game — one of yours if you have one, else the best projected. */
export function flipTo(rows: BoardRow[], from: BoardRow, badges: ReadonlyMap<string, string>): BoardRow | null {
  const other = rows.filter((r) => r.position === "WR" && r.game_id === from.game_id && r.team !== from.team).sort((a, b) => (b.proj_points ?? -1) - (a.proj_points ?? -1));
  return other.find((r) => badges.has(r.gsis_id)) ?? other[0] ?? null;
}
