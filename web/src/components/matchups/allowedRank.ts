// ISAF brief B · Player Matchups: a defense's rank against a position, said without mental inversion.
//
// The API's rank (GET /api/matchups/defense `teams[].rank_std` → DefenseCell.rank) runs one way: 1 = the defense that
// gives up the MOST fantasy points per game to the position, computed with ties sharing the lower rank
// (pandas `rank(method="min")` in src/league_lab/research.py `defense_allowed`). "30th-most of 32" makes a reader turn
// it round; "3rd fewest" does not. The turn is only safe when the order is a clean 1..N over the whole field:
//   - no other defense at the position shares the rank (a tie: "3rd fewest" would hide that two defenses are 30th), and
//   - the sample is complete: all 32 NFL defenses ranked at the position, and no ranked defense missing a game beyond
//     its one bye (games ≥ the most games played at the position − 1; a missing `games` counts as incomplete).
// Otherwise the original rank and direction stay ("30th-most", with "tied" / "of 28 ranked" said out loud).
// The tone (Favorable / Neutral / Difficult) is NOT decided here: it is the API's `tone`, from the thresholds already in
// research.py / lib/research.ts `toneEdge` (10 of 32 at each end). This file only words the rank.
import { ordinal } from "../../lib/research";

/** The full field: every NFL defense. Fewer ranked at a position = an incomplete sample. */
export const FULL_FIELD = 32;

export interface RankCell {
  defense: string;
  position: string;
  rank: number | null;
  games: number | null;
}

export interface RankRead {
  rank: number | null; // the API's rank, 1 = gives up the most
  n: number; // defenses ranked at the position
  tied: boolean;
  complete: boolean;
}

/** Another ranked defense at the same position holds the same rank. */
export function isTied(cell: RankCell, cells: readonly RankCell[]): boolean {
  if (cell.rank == null) return false;
  return cells.some((c) => c.position === cell.position && c.defense !== cell.defense && c.rank === cell.rank);
}

/** All 32 defenses ranked at the position and none of them short of games (one bye allowed). */
export function isComplete(position: string, cells: readonly RankCell[], field = FULL_FIELD): boolean {
  const ranked = cells.filter((c) => c.position === position && c.rank != null);
  if (ranked.length < field) return false;
  if (ranked.some((c) => c.games == null)) return false;
  const most = Math.max(...ranked.map((c) => c.games as number));
  return ranked.every((c) => (c.games as number) >= most - 1);
}

/** The read for one cell against the whole matrix (`n` = the API's n_ranked when sent, else the ranked count). */
export function readRank(cell: RankCell & { n_ranked?: number | null }, cells: readonly RankCell[]): RankRead {
  const counted = cells.filter((c) => c.position === cell.position && c.rank != null).length;
  const n = cell.n_ranked ?? counted;
  return { rank: cell.rank, n, tied: isTied(cell, cells), complete: n >= FULL_FIELD && isComplete(cell.position, cells) };
}

/** True when the rank may be turned round ("3rd fewest"): ranked, untied, complete. */
export const canInvert = (r: RankRead) => r.rank != null && r.n > 0 && !r.tied && r.complete && r.rank <= r.n;

/**
 * The rank in words, the short form for a chip: "Most", "3rd most", "3rd fewest", "Fewest" on a clean ranking (the
 * nearer end: rank ≤ (N+1)/2 counts from the most, else inverted rank = N − rank + 1 counts from the fewest); on a tie or
 * an incomplete sample the original direction: "30th-most (tied)", "30th-most of 28 ranked". "" when unranked.
 */
export function allowedRankShort(r: RankRead): string {
  if (r.rank == null || !r.n) return "";
  if (canInvert(r)) {
    if (r.rank === 1) return "Most";
    if (r.rank === r.n) return "Fewest";
    return r.rank <= (r.n + 1) / 2 ? `${ordinal(r.rank)} most` : `${ordinal(r.n - r.rank + 1)} fewest`;
  }
  const base = r.rank === 1 ? "Most" : `${ordinal(r.rank)}-most`;
  const notes = [r.tied ? "tied" : null, r.complete ? null : `of ${r.n} ranked`].filter(Boolean);
  return notes.length ? `${base} (${notes.join(", ")})` : base;
}

/** The unit the rank is in, per position: "Fantasy points allowed to WR". */
export const allowedUnit = (pos: string) => `Fantasy points allowed to ${pos}`;

/** For a sentence: "allows the 3rd fewest fantasy points to WR" / "allows the 30th-most fantasy points to WR (tied)". */
export function allowedSentence(r: RankRead, pos: string): string {
  const s = allowedRankShort(r);
  if (!s) return "";
  const m = /^(.*?)( \(.*\))?$/.exec(s)!;
  return `allows the ${m[1].toLowerCase()} fantasy points to ${pos}${m[2] ?? ""}`;
}
