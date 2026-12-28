// UX-1: which view of Matchups an address asks for. Old links win over the new default: anything that named a view, a
// position, a filter or a stretch of weeks opens the full slate it always opened; a bare /matchups opens In the Trenches.
import { isCoverage } from "../coverage";
import { isTrenches } from "../trenches";

export type MatchupMode = "trenches" | "coverage" | "mine" | "slate";
const SLATE_KEYS = ["view", "bpos", "q", "game", "tone", "bshow", "bsort", "boff", "dpos", "window", "weeks", "vs"];

export function matchupMode(p: URLSearchParams): MatchupMode {
  if (isTrenches(p)) return "trenches";
  if (isCoverage(p)) return "coverage";
  if (p.get("panel") === "mine") return "mine";
  // `vs` is also the player drawer's film key: with a drawer open it says nothing about the screen
  return SLATE_KEYS.some((k) => p.has(k) && !(k === "vs" && p.has("pane"))) ? "slate" : "trenches";
}
export const MODE_PATH: Record<MatchupMode, string> = {
  trenches: "/matchups?view=everyone&bpos=RB&panel=trenches",
  coverage: "/matchups?view=everyone&bpos=WR&panel=coverage",
  mine: "/matchups?panel=mine",
  slate: "/matchups?view=everyone",
};
