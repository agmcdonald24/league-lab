// ---- RB-W (docs/RB_MATCHUPS.md): the words of the RB matchups feature — a Rate as the screen shows it (a share and its
// counts; thin → counts only; missing / pending / stale → a word, never 0), the game line, the remembered open state.
import type { RbRate, RbStoryCard } from "./api";
import { teamLabel } from "./theme";

export const THIN_WORDS = "Too few plays to read";
const STATUS_WORD: Record<string, string> = { missing: "Unavailable", pending: "Pending", stale: "Out of date" };

/** "Unavailable" / "Pending" / "Out of date" when the rate cannot be shown (null when it can). */
export function rateUnavailable(r: RbRate | null | undefined): string | null {
  if (!r) return "Unavailable";
  if (r.status in STATUS_WORD) return STATUS_WORD[r.status];
  if (r.status === "thin") return r.num == null || r.den == null ? "Unavailable" : null;
  if (r.rate == null || r.num == null || r.den == null) return "Unavailable";
  return null;
}

/** The headline number: "22%" (or "1.3" yards for `yards`); thin → "11 of 50"; unavailable → its word. */
export function rateValue(r: RbRate | null | undefined, kind: "share" | "yards" = "share"): string {
  const no = rateUnavailable(r);
  if (no) return no;
  if (r!.status === "thin") return `${r!.num} of ${r!.den}`;
  return kind === "yards" ? r!.rate!.toFixed(1) : `${Math.round(r!.rate! * 100)}%`;
}

/** The counts under it: "11 of 50" (ready), "Too few plays to read" (thin), "" otherwise. */
export function rateCounts(r: RbRate | null | undefined, unit = ""): string {
  if (rateUnavailable(r)) return "";
  if (r!.status === "thin") return THIN_WORDS;
  return `${r!.num} of ${r!.den}${unit ? ` ${unit}` : ""}`;
}

/** One line: "22% · 11 of 50 plays"; thin: "11 of 50 plays · Too few plays to read"; unavailable: the word. */
export function rateLine(r: RbRate | null | undefined, unit = "", what = ""): string {
  const no = rateUnavailable(r);
  if (no) return no;
  if (r!.status === "thin") return `${r!.num} of ${r!.den}${unit ? ` ${unit}` : ""} · ${THIN_WORDS}`;
  return `${Math.round(r!.rate! * 100)}%${what ? ` ${what}` : ""} · ${r!.num} of ${r!.den}${unit ? ` ${unit}` : ""}`;
}

export const isReady = (r: RbRate | null | undefined) => !!r && r.status === "ready" && r.rate != null;

export function kickoffWords(iso: string | null | undefined): string {
  if (!iso) return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  return `${d.toLocaleString("en-US", { weekday: "short", hour: "numeric", minute: "2-digit", timeZone: "America/New_York" })} ET`;
}

/** "DEN at LV" / "MIA vs BUF" (the offense first). */
export const gameWords = (s: { offense: string; defense: string; is_home: boolean | null }) =>
  `${teamLabel(s.offense) ?? s.offense} ${s.is_home ? "vs" : "at"} ${teamLabel(s.defense) ?? s.defense}`;

export const leadOf = (s: RbStoryCard) => s.players.find((p) => p.gsis_id === s.lead_gsis_id) ?? s.players[0] ?? null;

export const fmtValue = (v: number | null | undefined) => (v == null || Number.isNaN(v) ? "—" : v.toFixed(1));

// the summary's open / closed choice, kept on this device (default open)
export const OPEN_KEY = "isaf.rbwatch.open";
export function readOpen(): boolean {
  try {
    return localStorage.getItem(OPEN_KEY) !== "0";
  } catch {
    return true;
  }
}
export function writeOpen(open: boolean): void {
  try {
    localStorage.setItem(OPEN_KEY, open ? "1" : "0");
  } catch {
    // private mode: the choice lasts for this page only
  }
}
