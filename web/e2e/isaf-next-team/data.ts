// UX-1, the Team screen on fixtures: GET /api/team and the week's slate made to agree with a My Week answer
// (web/fixtures/week/*.json), so the roster, the score and the games on screen are of one week. The names and the
// projections are the week fixture's; the pairings are the synthetic slate's (e2e/isaf-trenches/slate.ts).
import type { BrowserContext, Page, Route } from "@playwright/test";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import type { TrSlate } from "../../src/lib/api";
import { serveDecisions } from "../decisions-fixtures";
import { FIXTURES, serveFixtures } from "../fixtures";
import { game, slate } from "../isaf-trenches/slate";

/* eslint-disable @typescript-eslint/no-explicit-any -- recorded answers, patched by the tests */
export const week = (name: string): any => JSON.parse(readFileSync(join(FIXTURES, "week", `${name}.json`), "utf8"));

export function teamOf(w: any): any {
  const base = { league_id: w.league_id, source: "sleeper", roster_id: w.roster_id, team_name: w.team_name, manager_name: w.manager_name, week: w.week, value: null, roster: [], notice: w.notice };
  if (w.week === null) return base;
  const known = !!w.recommended?.known;
  const starts: { key: string | null; slot: string }[] = known
    ? w.recommended.rows.map((r: any) => ({ key: r.now_in ? r.now_in.key : r.key, slot: r.slot }))
    : w.lineup_full.filter((r: any) => r.role === "starter").map((r: any) => ({ key: r.key, slot: r.slot }));
  const code = (s: string) => (s === "Superflex" ? "SUPER_FLEX" : s.replace(/\d+$/, ""));
  return {
    ...base,
    submitted: { known, source: known ? "provider" : null, fetched_at: null, platform_name: "Sleeper", n_differ: null, default_view: known ? "submitted" : "recommended", words: "" },
    rules: { league_type: w.league_type, trade_deadline: null, platform: "sleeper" },
    roster: w.lineup_full.map((r: any) => {
      const at = starts.findIndex((s) => s.key === r.key);
      const flag = r.flag as string;
      const locked = /locked/.test(flag);
      const status = /questionable/i.test(flag) ? "Questionable" : /^out/i.test(flag) ? "Out" : null;
      return {
        sleeper_id: r.key, gsis_id: r.gsis_id, player_name: r.player_name, position: r.position, team: r.team, headshot_url: r.headshot_url,
        role: r.role, slot: r.role === "starter" ? r.slot : null, slot_type: null, bench_rank: null, value: r.value, value_source: "proj_points", margin: null,
        no_projection: r.no_projection, is_locked: locked, report_status: status, reason: r.role === "unplayable" ? flag : null, acquired: null, acquired_how: null,
        availability: status ? { status, why: `${status} (ankle) · Sleeper, Dec 19`, sits: status === "Out", out_indefinitely: false } : null,
        submitted: known ? at >= 0 : null, submitted_slot: known && at >= 0 ? code(starts[at].slot) : null, submitted_index: known && at >= 0 ? at : null,
      };
    }),
  };
}

export interface Served {
  week: any;
  team: any;
  slate: TrSlate | null;
}
const json = (route: Route, body: unknown) => route.fulfill({ status: 200, contentType: "application/json", headers: { "Cache-Control": "no-store" }, body: JSON.stringify(body) });

/** The flag on and every answer of one week; `patch` changes the answers first. */
export async function serve(context: BrowserContext, name: string, patch: (s: Served) => void = () => {}): Promise<Served> {
  await context.addInitScript(() => localStorage.setItem("ll.ui2", "next"));
  await context.route(/youtube-nocookie\.com|i\.ytimg\.com/, (r) => r.abort());
  await serveFixtures(context);
  await serveDecisions(context);
  const w = week(name);
  const live = w.week === null ? null : slate(w.week);
  // before its kickoff every game is still to play; a week that is over has only final games
  const state = w.matchup?.state === "final" ? ("final" as const) : null;
  live?.games.forEach((g) => (g.state = state));
  live?.rows.forEach((r) => (r.state = state));
  const s: Served = { week: w, team: teamOf(w), slate: live };
  patch(s);
  await context.route(/\/api\/my-week\?/, (r) => json(r, s.week));
  await context.route(/\/api\/team\?/, (r) => json(r, s.team));
  await context.route(/\/api\/matchups\/trenches(\?|$)/, (r) => (s.slate ? json(r, s.slate) : r.fulfill({ status: 500, body: "{}" })));
  await context.route(/\/api\/matchups\/trenches\/[^/?]+/, (r) => {
    const u = new URL(r.request().url());
    const g = game(s.week.week, u.pathname.split("/").pop()!, u.searchParams.get("offense")!);
    return g ? json(r, g) : r.fulfill({ status: 404, body: "{}" });
  });
  return s;
}
export const home = (s: Served, extra = "", path = "/") => `${path}?league=${s.week.league_id}&team=${s.week.roster_id}${extra}`;
export async function sideways(page: Page): Promise<number> {
  return page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
}
