// ---- MS-1 (My Season): the few number and word formats the season's stories share.
import type { GameResult, ReplayLine, SeasonPostseason, SeasonStoryKey } from "../../lib/api";

export const rec = (l: { wins: number; losses: number; ties: number }) => `${l.wins}–${l.losses}${l.ties ? `–${l.ties}` : ""}`;
export const ordinal = (n: number) => `${n}${n % 100 >= 11 && n % 100 <= 13 ? "th" : (["th", "st", "nd", "rd"][n % 10] ?? "th")}`;
export const pts = (v: number | null | undefined, digits = 2) =>
  v == null ? "—" : v.toLocaleString("en-US", { minimumFractionDigits: digits, maximumFractionDigits: digits });
export const signed = (v: number | null | undefined, digits = 2) => (v == null ? "—" : `${v > 0 ? "+" : v < 0 ? "−" : "±"}${pts(Math.abs(v), digits)}`);
export const RESULT_WORD: Record<GameResult, string> = { W: "Win", L: "Loss", T: "Tie" };
export const POSTSEASON_WORD: Record<SeasonPostseason, string> = {
  eliminated: "Out in the playoffs",
  alive: "Still alive in the playoffs",
  champion: "Champion",
  out: "Missed the playoffs",
  unknown: "",
  regular_season: "Regular season still going",
};
export const cutWord = (l: ReplayLine) => (l.made_playoffs ? "inside the cut" : "outside the cut");
export const weeksWord = (ws: number[]) => {
  const s = ws.slice().sort((a, b) => a - b);
  if (s.length === 0) return "";
  if (s.length === 1) return `Week ${s[0]}`;
  return `Weeks ${s.slice(0, -1).join(", ")} and ${s[s.length - 1]}`;
};
export const lastName = (n: string) => {
  const parts = n.trim().split(/\s+/);
  return parts.length > 1 && !/^(jr\.?|sr\.?|ii|iii|iv)$/i.test(parts[parts.length - 1]) ? parts[parts.length - 1] : (parts[parts.length - 2] ?? n);
};
/** The My Season link (a story of this team's season). */
export function storyHref(league: string, team: number, story?: SeasonStoryKey | null): string {
  const qs = new URLSearchParams({ league, team: String(team), view: "mine" });
  if (story) qs.set("story", story);
  return `/recap?${qs.toString()}`;
}
/** A slot in words: the API numbers them ("RB1", "FLEX2"); the bench is "BN". */
export const slotLabel = (s: string | null | undefined) => {
  const base = (s ?? "").replace(/\d+$/, "");
  return !base || base === "BN" ? "Bench" : base === "SUPER_FLEX" ? "Superflex" : base;
};
/** The replay's summary: a sentence, or the API's `{words}`. */
export const summaryWords = (s: unknown) => (typeof s === "string" ? s : s && typeof (s as { words?: unknown }).words === "string" ? (s as { words: string }).words : "");
