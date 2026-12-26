// The research screens' words and small sums (Wave G, G3). Words follow docs/WORDS.md: "expected points per game: what
// his targets and carries are usually worth"; below / above expectation (IA-1: Andrew's words in place of "due / running
// hot"). IP-3 (Wave I-P) graded the gap: the next week it closes in part, and the projection already expects that — so
// the words describe what happened and send the reader to the projection, never "due" or "buy".
import { fmt } from "./theme";

export const NEAR = 0.5; // points per game: closer than this to his work is "about what his work is worth"

export function gapWords(gap: number | null | undefined): string {
  if (gap === null || gap === undefined) return "no expected points yet";
  // ---- IF-4 (the decision-quality review: no promise of regression): the observed gap, said as one
  // ---- IP-3 (Wave I-P): graded — the projection already counts it (docs/METRICS.md § "Trends and the role trend")
  if (gap > NEAR) return `${fmt.pts(gap)} above what his opportunities suggest: what happened, and his projection already counts it`;
  if (gap < -NEAR) return `${fmt.pts(-gap)} below what his opportunities suggest: what happened, and his projection already counts it`;
  return "about what his work is worth";
}

/** "14.9 per game on work worth 25.3" */
export function workLine(ppg: number | null, xppg: number | null): string {
  if (ppg === null) return "no games yet";
  return xppg === null ? `${fmt.pts(ppg)} per game` : `${fmt.pts(ppg)} per game on work worth ${fmt.pts(xppg)}`;
}

/** Who owns him, from the viewer's side: "yours" / the team / "free agent". */
export function ownerWord(p: { rostered_by_roster_id: number | null; rostered_by_team: string | null }, team: number | null): string {
  if (!("rostered_by_team" in p)) return "—"; // ---- IM-3: no league open (`ref:` keys): the API sends no owner at all
  if (team !== null && p.rostered_by_roster_id === team) return "yours";
  return p.rostered_by_team ?? "free agent";
}

export type Who = "all" | "mine" | "fa" | "rostered";
export function whoFilter(who: Who, team: number | null) {
  return (p: { rostered_by_roster_id: number | null }) =>
    who === "all" ||
    (who === "mine" && team !== null && p.rostered_by_roster_id === team) ||
    (who === "fa" && p.rostered_by_roster_id === null) ||
    (who === "rostered" && p.rostered_by_roster_id !== null);
}

/** A matchup rank in words (1 = gives up the most to the position): the matchup you want … a tough one. */
export function rankWord(rank: number | null | undefined, n = 32): string {
  if (rank === null || rank === undefined) return "";
  if (rank <= Math.round(n / 4)) return "a good matchup";
  if (rank > n - Math.round(n / 4)) return "a tough matchup";
  return "an average matchup";
}

export const pct = (v: number | null | undefined) => fmt.pct(v);

// ---- IA-1: Trends in plain words
const WORK_WORDS: Record<string, string> = { QB: "the throws and runs", RB: "the carries and targets", WR: "the targets", TE: "the targets" };

/** "getting the targets of a 15.3-point player, scoring 3.6" (the API's `why` without its reason; for rows saved before it) */
export function expectLine(p: { position?: string | null; ppg: number | null; xppg: number | null; actual_per_game?: number | null }): string {
  if (p.ppg === null || p.ppg === undefined) return "no games yet";
  if (p.xppg === null || p.xppg === undefined) return `scoring ${fmt.pts(p.ppg)} per game`;
  const x = p.xppg.toFixed(1);
  const an = /^(8|11\.|18\.)/.test(x) ? "an" : "a";
  return `getting ${WORK_WORDS[p.position ?? ""] ?? "the work"} of ${an} ${x}-point player, scoring ${(p.actual_per_game ?? p.ppg).toFixed(1)}`;
}

/** Actual − expected AS SHOWN (both to a tenth), so a reader who subtracts gets the number printed. */
export function shownGap(p: { xppg: number | null; actual_per_game: number | null; gap: number | null }): number | null {
  if (p.xppg === null || p.actual_per_game === null) return p.gap;
  return Math.round(10 * (Number(p.actual_per_game.toFixed(1)) - Number(p.xppg.toFixed(1)))) / 10;
}

/** "Over his 10 games with an expected value, of 11 played." when the two differ; "" when they are the same games. */
export function gapGames(p: { games_with_expected: number | null; league_games?: number | null }): string {
  const n = p.games_with_expected;
  const m = p.league_games ?? null;
  return n === null || m === null || n >= m ? "" : `Over his ${n} game${n === 1 ? "" : "s"} with an expected value, of ${m} played.`;
}

/** "7.5 (7.0)": the last 3 games, the season in brackets; "—" when unknown (unknown is not zero) */
export function l3Season(l3: number | null | undefined, season: number | null | undefined): { l3: string; season: string } {
  const f = (v: number | null | undefined) => (v === null || v === undefined ? "—" : v.toFixed(1));
  return { l3: f(l3), season: f(season) };
}
// ---- end IA-1

// ---- IB-3 (Wave I-B): matchup meaning first. Favorable / Neutral / Difficult is the signal; a defense's rank runs one
// way everywhere (IX-5: 1 = gives up the most; the "toughest" numbering is gone; a corner's own rank: 1 = the hardest to
// throw on) and is said in words where that reads better. The API sends `tone`, `tough_rank`, `rank_words` (defense)
// and `tone`, `certainty`, `named_corners` (cornerbacks); these mirror research.py for an answer saved before them.
export type Tone = "favorable" | "neutral" | "difficult";
export const TONE_WORD: Record<Tone, string> = { favorable: "Favorable", neutral: "Neutral", difficult: "Difficult" };
/** The tone's token (the state colors: good / ink-3 / bad) and a glyph, so color never carries the tone alone. */
export const TONE_COLOR: Record<Tone, string> = { favorable: "var(--ll-good)", neutral: "var(--ll-ink-3)", difficult: "var(--ll-bad)" };
/** The wash under a tone word or a heat cell: at 22 % the tone's own color reads ≥ 4.5:1 on it in both themes. */
export const WASH_PCT = 22;
export const TONE_GLYPH: Record<Tone, string> = { favorable: "▲", neutral: "", difficult: "▼" };
export const toneWash = (t: Tone | null | undefined, pct = WASH_PCT) =>
  t ? `color-mix(in oklab, ${TONE_COLOR[t]} ${t === "neutral" ? Math.round(pct * 0.6) : pct}%, transparent)` : "var(--ll-sunken)";

/** How many ranks at each end of n are favorable / difficult: 10 of 32 (the card's reason line: ≤ 10, ≥ 23). */
export const toneEdge = (n: number) => Math.max(1, Math.round((n * 10) / 32));

/** The tone from the mart's rank (1 = gives up the most to the position) among n defenses. */
export function defenseTone(rankMost: number | null | undefined, n: number): Tone | null {
  if (rankMost === null || rankMost === undefined || !n) return null;
  const e = toneEdge(n);
  return rankMost <= e ? "favorable" : rankMost >= n + 1 - e ? "difficult" : "neutral";
}


export function ordinal(k: number): string {
  const s = k % 100 >= 10 && k % 100 <= 20 ? "th" : ({ 1: "st", 2: "nd", 3: "rd" } as Record<number, string>)[k % 10] ?? "th";
  return `${k}${s}`;
}

/** "gives up the 2nd-most" / "gives up the 26th-most" (IX-5: one direction, 1 = the most); the ends "the most", "the fewest". */
export function givesUpWords(rankMost: number | null | undefined, n: number): string | null {
  if (rankMost === null || rankMost === undefined || !n) return null;
  if (rankMost === 1) return "gives up the most";
  return rankMost >= n ? "gives up the fewest" : `gives up the ${ordinal(rankMost)}-most`;
}

/** The rank under a tone chip, one direction (IX-5; was "#N toughest vs POS"): "#2 of 32 vs RB" (1 = gives up the most). */
export const rankShort = (rankMost: number | null | undefined, n: number, pos: string) =>
  rankMost === null || rankMost === undefined || !n ? "" : `#${rankMost} of ${n} vs ${pos}`;

const PLURAL: Record<string, string> = { QB: "QBs", RB: "RBs", WR: "WRs", TE: "TEs", K: "kickers" };
/** The short form for a row: "gives up the 2nd-most to RBs". */
export const givesUpShort = (rankMost: number | null | undefined, n: number, pos: string) => {
  const w = givesUpWords(rankMost, n);
  return w ? `${w} to ${PLURAL[pos] ?? pos}` : "";
};

/** A cornerback call's certainty as a chip word (the mart's call_strength): likely / unclear / no call. */
export function certaintyOf(m: { call_status: string | null; call_strength: string | null; certainty?: string | null }): string {
  if (m.certainty) return m.certainty;
  if (m.call_status !== "called") return "no call";
  return m.call_strength === "clear" ? "likely" : "unclear";
}
// ---- end IB-3

// ---- IP-3 (Wave I-P): Trends' tag, graded (GET /api/trends `record` = /api/context/record's `trend`)
/** The "How to read this" bullets for below / above expectation, in the words the grade allows: what happened, already
 * in the projection — never "due", "buy" or "sell". */
export const TREND_HOWTO_GAP =
  "- **Below expectation** scores less than his opportunities suggest: his targets and carries usually bring more points. Graded on past weeks, players like him scored more the next week, about as much as their projection already expected: the gap is what happened, not a reason to buy on its own — look at his projection.\n" +
  "- **Above expectation** scores more than his opportunities suggest (touchdowns, a big play). Players like him scored less the next week, again about as much as their projection expected: not a reason to sell on its own.\n";
// ---- end IP-3
