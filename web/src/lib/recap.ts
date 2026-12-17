// The Recap screen's shared words and number formats (routes/Recap.svelte, components/recap/*).
import type { RecapTradePick, RecapValuesSource } from "./api";

/** The section links, in page order: real anchors (`#overview` …) on every width. */
export const RECAP_SECTIONS = [
  { id: "overview", label: "Overview" },
  { id: "performance", label: "Performance" },
  { id: "draft", label: "Draft" },
  { id: "transactions", label: "Transactions" },
  { id: "awards", label: "Awards" },
  { id: "history", label: "History" },
] as const;
export type RecapSectionId = (typeof RECAP_SECTIONS)[number]["id"];

export const n1 = (v: number | null | undefined, digits = 1) => (v == null ? "—" : v.toFixed(digits));
export const n0 = (v: number | null | undefined) => (v == null ? "—" : Math.round(v).toLocaleString());
export const signed = (v: number | null | undefined, digits = 1) => (v == null ? "—" : `${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v).toFixed(digits)}`);
export const signed0 = (v: number | null | undefined) => (v == null ? "—" : `${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.round(Math.abs(v)).toLocaleString()}`);
export const pct = (v: number | null | undefined, digits = 0) => (v == null ? "—" : `${(v * 100).toFixed(digits)}%`);
export const rec = (w: number, l: number, t: number) => `${w}–${l}${t ? `–${t}` : ""}`;
export const ordinal = (n: number) => `${n}${n % 100 >= 11 && n % 100 <= 13 ? "th" : (["th", "st", "nd", "rd"][n % 10] ?? "th")}`;
export const plural = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;
export const seasonsWord = (ss: number[]) => (ss.length > 1 ? `${ss[0]}–${ss[ss.length - 1]}` : `${ss[0] ?? ""}`);

/** "superflex" / "one quarterback": the valuation format in words. */
export const formatWord = (flavour: string | null | undefined) => (flavour === "sf" ? "superflex" : flavour === "1qb" ? "one quarterback" : (flavour ?? ""));
export const valuesWord = (v: RecapValuesSource | null | undefined) => (v ? `${v.name} value, ${formatWord(v.flavour)}${v.scrape_date ? `, as of ${v.scrape_date}` : ""}` : "");

/** A traded pick in words: "2027 round 3 (originally Griddy)"; never a number. */
export const pickWord = (p: RecapTradePick) => `${p.label}${p.original_team_name ? ` (originally ${p.original_team_name})` : ""}`;
/** Its market state: a range when the feed prices the round, else "unpriced" — never 0. */
export const pickPrice = (p: RecapTradePick) =>
  p.market_estimate ? (p.market_estimate.low === p.market_estimate.high ? `market estimate ${n0(p.market_estimate.low)}` : `market estimate ${n0(p.market_estimate.low)}–${n0(p.market_estimate.high)}`) : "unpriced";

export const IMMEDIATE_REASON: Record<string, string> = {
  no_players: "no player came back, so there are no points to count",
  no_weeks_since: "no week has been scored since the deal",
  no_player_points: "Sleeper did not record player points for these weeks",
};

/** The first `n` rows of a ranked list plus the selected team's own row; everything when `all` (or when the cut would hide a single row). */
export function lead<T extends { roster_id: number | null }>(rows: T[], n: number, me: number | null, all: boolean): T[] {
  if (all || rows.length <= n + 1) return rows;
  const head = rows.slice(0, n);
  const own = me == null ? undefined : rows.find((r) => r.roster_id === me);
  return own && !head.includes(own) ? [...head, own] : head;
}
