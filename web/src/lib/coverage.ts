// UX-1 (docs/UX_OVERHAUL.md § WR vs CB): the pure part of the view, starting with its address. The receiver is his
// gsis id, never his name. The board's own keys (q game tone bshow bsort boff) and the trenches' (tw tg …) are not ours.
export const COVERAGE_KEYS = ["wr", "cq", "cg", "cmine", "cm"] as const; // receiver, search, game, my receivers, metric ("count")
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
