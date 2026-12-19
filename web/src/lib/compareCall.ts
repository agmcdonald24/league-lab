// Compare's one-line recommendation. The call itself is the server's (GET /api/rankings/start answer.verdict: under
// 55 in 100 "a coin flip", 55–65 "a lean", 65+ "clear" — the D6 scale in api/); this only words it. A coin flip
// reads "Toss-up · 0.1 pts apart" (the gap between the two projections as they are shown, one decimal); any other
// verdict keeps the server's own words. No new math: the gap is the difference of the two displayed projections.
import { fmt } from "./theme";

export interface CallInput {
  verdict: string;
  words: string;
  pick: string | null;
  runner_up: string | null;
}
export interface CallPlayer {
  gsis_id: string;
  proj_points: number | null;
}

/** The two projections' gap as shown ("0.1"), from the one-decimal numbers on screen; null when either is unknown. */
export function shownGap(a: number | null | undefined, b: number | null | undefined): string | null {
  if (a == null || b == null || Number.isNaN(a) || Number.isNaN(b)) return null;
  return Math.abs(Number(fmt.pts(a)) - Number(fmt.pts(b))).toFixed(1);
}

/** The headline: "Toss-up · 0.1 pts apart" for the server's coin flip (with the pick and the runner-up's
 * projections), "Toss-up · same projection" at 0.0, "Toss-up" when a projection is missing; else the server's words. */
export function callHeadline(answer: CallInput, players: readonly CallPlayer[]): { tossUp: boolean; text: string } {
  if (answer.verdict !== "a coin flip") return { tossUp: false, text: answer.words };
  const proj = (g: string | null) => players.find((p) => p.gsis_id === g)?.proj_points ?? null;
  const gap = shownGap(proj(answer.pick), proj(answer.runner_up));
  if (gap === null) return { tossUp: true, text: "Toss-up" };
  if (gap === "0.0") return { tossUp: true, text: "Toss-up · same projection" };
  return { tossUp: true, text: `Toss-up · ${gap} pts apart` };
}

/** The players in the order the screen shows them everywhere (the URL's a, b, c, d); any the order does not name
 * keep the server's order after them. */
export function inOrder<T extends { gsis_id: string }>(players: readonly T[], ids: readonly string[]): T[] {
  const at = (g: string) => {
    const i = ids.indexOf(g);
    return i < 0 ? ids.length : i;
  };
  return players.map((p, i) => ({ p, i })).sort((x, y) => at(x.p.gsis_id) - at(y.p.gsis_id) || x.i - y.i).map((x) => x.p);
}
