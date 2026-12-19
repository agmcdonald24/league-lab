// ---- MS-1 (My Season): the lineup replay's scenario — which solution, which of its swaps are on, and the swaps the
// user added in All weeks. The scenario lives in the URL (`sol`, `weeks`, `add`) so Back restores it; the answer is
// the lead solution's replay (in the GET, no request) or a POST /api/recap/replay, debounced, kept per scenario.
//   sol=1            the second solution (0 = the lead, left out)
//   weeks=8,10       the solution's swaps that are on, by week (left out = all on; "none" = all off)
//   add=11:8150:5947 the user's own swaps (week:out:in, comma-separated)
import { postReplay, replayErrorOf, Unauthorized, type MySeasonReady, type ReplayFieldError, type ReplayResult, type ReplaySwap, type Solution, type SwapRef } from "../../lib/api";
import { errorWords } from "../../lib/remote.svelte";
import { route, setParams } from "../../lib/router.svelte";

export const SCENARIO_KEYS = ["sol", "weeks", "add"] as const;
export interface ScenarioParams {
  sol: number;
  on: number[] | null; // null: every swap of the solution
  add: ReplaySwap[];
}
export type ReplayProblem = { kind: "stale"; words: string } | { kind: "invalid"; words: string; errors: ReplayFieldError[] } | { kind: "other"; words: string };

const sameSwap = (a: SwapRef, b: SwapRef) => a.week === b.week && a.out_id === b.out_id && a.in_id === b.in_id;
const solKey = (s: Solution) => s.swaps.map((x) => `${x.week}:${x.out_id}:${x.in_id}`).join(",");
export const swapKey = (s: ReplaySwap[]) =>
  s
    .slice()
    .sort((a, b) => a.week - b.week || a.out.localeCompare(b.out))
    .map((x) => `${x.week}:${x.out}:${x.in}`)
    .join(",");

export function parseAdd(raw: string | null): ReplaySwap[] {
  if (!raw) return [];
  const out: ReplaySwap[] = [];
  for (const part of raw.split(",")) {
    const [w, o, i] = part.split(":");
    const week = Number(w);
    if (Number.isInteger(week) && week > 0 && o && i) out.push({ week, out: o, in: i });
  }
  return out.slice(0, 8);
}
const addParam = (s: ReplaySwap[]) => (s.length ? s.map((x) => `${x.week}:${x.out}:${x.in}`).join(",") : null);

export class Scenario {
  readonly data: MySeasonReady;
  readonly league: string;
  readonly team: number;
  #onauth: () => void;
  /** the lead solution first, then the alternatives (the lead's copy among them dropped) */
  readonly solutions: Solution[];
  result = $state<ReplayResult | null>(null);
  pending = $state(false);
  problem = $state<ReplayProblem | null>(null);
  // eslint-disable-next-line svelte/prefer-svelte-reactivity -- the answers by scenario: read in run(), never observed
  #cache = new Map<string, ReplayResult>();
  #timer: ReturnType<typeof setTimeout> | null = null;
  #asked = "";
  #undo: ScenarioParams[] = [];
  undoDepth = $state(0);

  constructor(data: MySeasonReady, league: string, team: number, onauth: () => void) {
    this.data = data;
    this.league = league;
    this.team = team;
    this.#onauth = onauth;
    const lead = data.lineup?.solution ?? null;
    const alts = (data.lineup?.alternatives ?? []).filter((s) => !lead || solKey(s) !== solKey(lead));
    this.solutions = lead ? [lead, ...alts] : alts;
    if (lead && data.lineup.replay) this.#cache.set(swapKey(lead.swaps.map((x) => ({ week: x.week, out: x.out_id, in: x.in_id }))), data.lineup.replay);
    this.result = data.lineup?.replay ?? null;
  }

  /** The scenario on screen, from the URL; anything that does not belong to this team's season is dropped. */
  get params(): ScenarioParams {
    const q = route.current.params;
    const solRaw = Number(q.get("sol") ?? 0);
    const sol = Number.isInteger(solRaw) && solRaw >= 0 && solRaw < this.solutions.length ? solRaw : 0;
    const weeksIn = this.solutions[sol]?.swaps.map((s) => s.week) ?? [];
    const w = q.get("weeks");
    const on = w === null ? null : w === "none" ? [] : w.split(",").map(Number).filter((x) => weeksIn.includes(x));
    // eslint-disable-next-line svelte/prefer-svelte-reactivity -- a scratch set inside a getter
    const known = new Set(this.data.weeks.map((x) => x.week));
    const add = parseAdd(q.get("add")).filter((s) => known.has(s.week));
    return { sol, on, add };
  }
  get solution(): Solution | null {
    return this.solutions[this.params.sol] ?? null;
  }
  isOn(week: number): boolean {
    const on = this.params.on;
    return on === null || on.includes(week);
  }
  /** The swaps sent: the solution's swaps that are on, then the user's own. */
  get swaps(): ReplaySwap[] {
    const s = this.solution;
    const mine = (s?.swaps ?? []).filter((x) => this.isOn(x.week)).map((x) => ({ week: x.week, out: x.out_id, in: x.in_id }));
    return [...mine, ...this.params.add];
  }
  /** True when the scenario is the lead solution with every swap on and nothing added. */
  get isLead(): boolean {
    const p = this.params;
    return p.sol === 0 && (p.on === null || p.on.length === (this.solution?.swaps.length ?? 0)) && p.add.length === 0;
  }

  #write(next: ScenarioParams, remember = true): void {
    if (remember) {
      this.#undo.push(this.params);
      if (this.#undo.length > 30) this.#undo.shift();
      this.undoDepth = this.#undo.length;
    }
    const all = this.solutions[next.sol]?.swaps.length ?? 0;
    const on = next.on === null || next.on.length === all ? null : next.on.length === 0 ? "none" : next.on.slice().sort((a, b) => a - b).join(",");
    setParams({ sol: next.sol ? String(next.sol) : null, weeks: on, add: addParam(next.add), story: "lineup" });
  }
  toggle(week: number): void {
    const p = this.params;
    const all = this.solution?.swaps.map((s) => s.week) ?? [];
    const cur = p.on ?? all;
    const on = cur.includes(week) ? cur.filter((w) => w !== week) : [...cur, week];
    this.#write({ ...p, on });
  }
  choose(sol: number): void {
    this.#write({ sol, on: null, add: this.params.add });
  }
  reset(): void {
    this.#write({ sol: this.params.sol, on: null, add: [] });
  }
  undo(): void {
    const prev = this.#undo.pop();
    this.undoDepth = this.#undo.length;
    if (prev) this.#write(prev, false);
  }
  addSwap(s: ReplaySwap): void {
    const p = this.params;
    if (p.add.some((x) => x.week === s.week && x.out === s.out && x.in === s.in)) return;
    this.#write({ ...p, add: [...p.add, s].slice(0, 8) });
  }
  removeAdded(i: number): void {
    const p = this.params;
    this.#write({ ...p, add: p.add.filter((_, j) => j !== i) });
  }
  isSolutionSwap(s: SwapRef): boolean {
    return (this.solution?.swaps ?? []).some((x) => sameSwap(x, s));
  }

  /** Called from an $effect with the scenario's key: the cached answer at once, else a POST after a pause (the old
   * answer stays on screen, dimmed). */
  run(): void {
    const swaps = this.swaps;
    const key = swapKey(swaps);
    if (this.#timer !== null) clearTimeout(this.#timer);
    this.#timer = null;
    this.problem = null;
    const hit = this.#cache.get(key);
    if (hit) {
      this.#asked = key;
      this.result = hit;
      this.pending = false;
      return;
    }
    this.pending = true;
    this.#asked = key;
    this.#timer = setTimeout(() => {
      postReplay({ league: this.league, team: this.team, season: this.data.season, revision: this.data.baseline.revision, swaps })
        .then((r) => {
          this.#cache.set(key, r);
          if (this.#asked !== key) return;
          this.result = r;
          this.pending = false;
        })
        .catch((e) => {
          if (this.#asked !== key) return;
          this.pending = false;
          if (e instanceof Unauthorized) return this.#onauth();
          const re = replayErrorOf(e);
          if (re?.kind === "stale") this.problem = { kind: "stale", words: "The season's scores changed since this page opened. Reload to replay on the new numbers." };
          else if (re?.kind === "invalid") this.problem = { kind: "invalid", words: "That swap cannot be replayed.", errors: re.errors };
          else this.problem = { kind: "other", words: errorWords(e) };
        });
    }, 280);
  }
  dispose(): void {
    if (this.#timer !== null) clearTimeout(this.#timer);
  }
  /** The swap an error's index points at (into the list sent). */
  swapAt(index: number): ReplaySwap | null {
    return this.swaps[index] ?? null;
  }
}

/** Clears the scenario parameters (a league or team change). */
export function clearScenario(): void {
  const q = route.current.params;
  if (SCENARIO_KEYS.some((k) => q.has(k))) setParams({ sol: null, weeks: null, add: null });
}
