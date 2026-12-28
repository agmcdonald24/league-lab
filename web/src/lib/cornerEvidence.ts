// MX-1 (cbx1.0): the pure part of the corner's explanation. Nothing here computes a football number: the API sends the
// mart's own values, this only says them. An unavailable value is an em dash, never 0.
import type { CornerComponent, CornerEvidence, CornerGameRef, CornerWindow, CornerWindowKey } from "./api";

export const DASH = "—";
const ok = (x: number | null | undefined): x is number => typeof x === "number" && Number.isFinite(x);
export const num = (x: number | null | undefined, digits = 0) => (ok(x) ? x.toFixed(digits) : DASH);
export const pctOf = (x: number | null | undefined) => (ok(x) ? `${Math.round(100 * x)}%` : DASH);

/** The corner's windows the block carries, in its own order; the one to open on (the board's, else the first he has). */
export function windowsOf(ev: CornerEvidence | null | undefined, id: string | null | undefined): { keys: CornerWindowKey[]; first: CornerWindowKey | null } {
  const c = ev && id ? ev.corners[id] : null;
  if (!ev || !c) return { keys: [], first: null };
  const keys = ev.windows.map((w) => w.key).filter((k) => !!c.windows[k]);
  return { keys, first: keys.includes(ev.default_window) ? ev.default_window : (keys[0] ?? null) };
}

const MONTH = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
/** "Nov 30, 2025": from the date's own text, never through a time zone. */
export function dayWords(d: string | null | undefined): string | null {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(d ?? "");
  if (!m) return null;
  const mo = MONTH[Number(m[2]) - 1];
  return mo ? `${mo} ${Number(m[3])}, ${m[1]}` : null;
}
const gameWords = (g: CornerGameRef) => dayWords(g.date) ?? (g.season != null && g.week != null ? `week ${g.week} of ${g.season}` : null);
/** "9 games · weeks 1 to 16 of 2026" · "4 games · Dec 14, 2025 to Sep 20, 2026" (dates when the window crosses a season). */
export function sampleWords(w: CornerWindow): string {
  const games = w.games == null ? null : `${w.games} game${w.games === 1 ? "" : "s"}`;
  const a = w.first_game;
  const b = w.last_game;
  let span: string | null = null;
  if (w.crosses_seasons || w.key === "last_4") {
    const from = gameWords(a);
    const to = gameWords(b);
    span = from && to ? (from === to ? from : `${from} to ${to}`) : null;
  } else if (a.season != null && a.week != null && b.week != null) {
    span = a.week === b.week ? `week ${a.week} of ${a.season}` : `weeks ${a.week} to ${b.week} of ${a.season}`;
  }
  return [games, span].filter(Boolean).join(" · ");
}

/** "Targeted on 41 of about 330 coverage snaps." The denominator is always said, and "about" when any of it is estimated. */
export function targetedWords(w: CornerWindow): string | null {
  const t = w.throws.targets;
  const s = w.coverage.snaps;
  if (!ok(t) || !ok(s) || s <= 0) return null;
  const est = w.coverage.method !== "participation";
  return `Targeted on ${t} of ${est ? "about " : ""}${s} coverage snaps.`;
}

/** Where a rank sits on one common scale, 0 (last) to 1 (first); null without a rank or with a pool of one. */
export function markOf(c: Pick<CornerComponent, "rank" | "of">): number | null {
  if (!ok(c.rank) || !ok(c.of) || c.of < 2) return null;
  return Math.min(1, Math.max(0, 1 - (c.rank - 1) / (c.of - 1)));
}
export const digitsOf = (key: string) => (key === "yards" ? 2 : 1);
/** "No. 6 of 74", or an em dash: a corner outside the pool has no component rank. */
export const rankOf = (c: Pick<CornerComponent, "rank" | "of">) => (ok(c.rank) ? `No. ${c.rank}${ok(c.of) ? ` of ${c.of}` : ""}` : DASH);
/** "27 / 41" */
export const fraction = (a: number | null | undefined, b: number | null | undefined) => (ok(a) && ok(b) ? `${a} / ${b}` : DASH);
