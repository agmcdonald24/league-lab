// ---- MW-2 (ISAF mobile navigation, PR 2 · "Give Week the right context"): My Week's order and its lead line, from
// the answer's `context` (api/league_lab_api/week_context.py), its actions and its matchup state.
//   * the context label above the matchup ("Playoff semifinal", "Consolation", "5th of 10 · 4 playoff spots");
//   * the next actionable lineup change with its lock time first — or, while a game is on, the live matchup first;
//   * a CONFIRMED eliminated redraft team (the bracket says so, never the rank): the season wrap-up leads;
//   * a dynasty league: the long-term row under the weekly decision (also in the offseason).
import type { MyWeek, WeekAction, WeekContext } from "./api";

export type NextMove =
  | { kind: "change"; action: WeekAction; lock: string | null } // a change to make, and when it locks
  | { kind: "set"; words: string; lock: string | null } // nothing to change; the next kickoff when known
  | { kind: "live"; words: string } // games are on and nothing is left to change
  | { kind: "final"; words: string }; // the week's games are over: the lineup deadline has passed

export const FINAL_WORDS = "This week's games are over — lineups are locked.";
export const LIVE_WORDS = "Games are under way — nothing left to change before the next kickoff.";
export const SET_WORDS = "Your lineup is set — nothing to change.";

export function contextOf(d: MyWeek | null): WeekContext | null {
  return d?.context ?? null;
}

/** The lead line: the first change to make (it carries its lock time), else what the week's state says. Null for an
 * answer from before the actions existed (the page shows its cards as it did). */
export function nextMove(d: MyWeek, first: (WeekAction | { kind: string })[] | null, state: string | null): NextMove | null {
  if (!d.actions || !first) return null;
  const change = first.find((x): x is WeekAction => x.kind === "change" && "action" in x);
  if (change) return { kind: "change", action: change, lock: change.lock?.words ?? null };
  if (state === "final") return { kind: "final", words: FINAL_WORDS };
  if (state === "live") return { kind: "live", words: LIVE_WORDS };
  return { kind: "set", words: d.set_line ?? SET_WORDS, lock: d.next_lock?.words ?? null };
}

/** While a game of either side is on, the matchup leads (both formats). */
export function matchupFirst(state: string | null | undefined): boolean {
  return state === "live";
}

/** The season wrap-up leads only for a redraft team the BRACKET has eliminated (never a rank, never a guess). */
export function seasonWrapFirst(c: WeekContext | null, leagueType: string | null | undefined): boolean {
  return !!c && c.source === "bracket" && c.eliminated === true && (leagueType ?? c.league_type) === "redraft";
}

export function isDynasty(d: MyWeek | null): boolean {
  return (d?.league_type ?? d?.context?.league_type ?? null) === "dynasty";
}

/** The chip's tone: the title race, the consolation bracket, the table (rank), the offseason. */
export function contextTone(c: WeekContext): "title" | "out" | "table" | "season" {
  if (c.source === "bracket") return c.eliminated ? "out" : "title";
  return c.source === "standings" ? "table" : "season";
}
