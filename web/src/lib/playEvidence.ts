// MX-3 (docs/PLAY_EVIDENCE.md, px1.0): the pure part of the play evidence. Nothing here computes a football number: the
// API sends counts and rates, this only says them. An unavailable value is an em dash, never 0. The words never say a
// defender covered anyone or a lineman gave up a sack: an event names who was *credited* on the play.
import type { PxEvent, PxFault, PxRole, PxRushRow, PxStatus, PxWeekRef } from "./api";

export const DASH = "—";
export const QUIET = "Not available yet.";
const ok = (x: number | null | undefined): x is number => typeof x === "number" && Number.isFinite(x);

/** "1,093" · "—" */
export const count = (x: number | null | undefined) => (ok(x) ? x.toLocaleString("en-US") : DASH);
/** "20.0%" · "—": the server's own percentage, to one decimal. */
export const pct1 = (x: number | null | undefined) => (ok(x) ? `${x.toFixed(1)}%` : DASH);
/** "4.1" · "—" */
export const dec1 = (x: number | null | undefined) => (ok(x) ? x.toFixed(1) : DASH);
/** "+3.1" · "−2.0" · "—" */
export const signed1 = (x: number | null | undefined) => (ok(x) ? `${x > 0 ? "+" : x < 0 ? "−" : ""}${Math.abs(x).toFixed(1)}` : DASH);
/** "60 of 300" · "—" (both counts or nothing). */
export const ofCount = (n: number | null | undefined, den: number | null | undefined) => (ok(n) && ok(den) ? `${count(n)} of ${count(den)}` : DASH);
/** "6.5" for half credits, "7" for whole ones. */
export const credit = (x: number | null | undefined) => (ok(x) ? (Number.isInteger(x) ? String(x) : x.toFixed(1)) : DASH);

/** A section the screen can draw (it is there and it is not `missing`), else null. */
export const usable = <T extends { status: PxStatus }>(s: T | null | undefined): T | null => (s && (s.status === "ready" || s.status === "thin") ? s : null);

// ---- the limit lines (docs/PLAY_EVIDENCE.md § "The limits, printed with each output"): the answer's own line when it
// sends one, else the contract's
export const LIMITS = {
  rush: "A blitz can still send four, so the two splits are separate. A recorded hit is only one kind of pressure. A play with a hit and a sack counts once.",
  rushers: "Pressures can be credited to more than one player on a play, so they do not add up to the team's. No rate per rush: pass-rush snaps are not published.",
  fault: "Only charted sacks carry the flag. A sack without it is not the line's: nobody published whose it was.",
  run: "The recorded direction is where the run went, which can differ from where it was designed to go. It grades no lineman.",
  disrupted: "The credited defender may have tipped the ball or arrived in help; he is not shown as the man covering. These are his credited plays, not a count of every throw his way.",
  deep: "Team numbers, not any one defender's. An incompletion says nothing about why the throw missed.",
} as const;
export const limitOf = (sent: string | null | undefined, key: keyof typeof LIMITS) => sent?.trim() || LIMITS[key];

/** "Through Week 16" and, only when the charting is behind (or ahead of) it, "Charting through Week 15". */
export function throughWords(through: PxWeekRef | null | undefined, charted: PxWeekRef | null | undefined): string[] {
  const a = ok(through?.week) ? through.week : null;
  const b = ok(charted?.week) ? charted.week : null;
  const differ = a !== b || (through?.season ?? null) !== (charted?.season ?? null);
  if (!differ || a === null || b === null) return a !== null ? [`Through Week ${a}`] : b !== null ? [`Charting through Week ${b}`] : [];
  return [`Through Week ${a}`, `Charting through Week ${b}`];
}

// ---- a team's row beside the league's, by key (the league never borrows the team's order)
export interface RushPair {
  key: string;
  label: string;
  team: PxRushRow | null;
  league: PxRushRow | null;
}
export function pairRush(team: PxRushRow[] | null | undefined, league: PxRushRow[] | null | undefined): RushPair[] {
  const lg = new Map((league ?? []).map((r) => [r.key, r]));
  return (team ?? []).map((r) => ({ key: r.key, label: r.label, team: r, league: lg.get(r.key) ?? null }));
}

// ---- one play
export const ROLE_WORDS: Record<PxRole, string> = { sack: "sack", half_sack: "half a sack", qb_hit: "QB hit", pass_defense: "pass broken up", interception: "interception" };
export const FAULT_WORDS: Record<PxFault, string> = { qb_fault: "Charted as the quarterback’s", not_flagged: "Not flagged", uncharted: "Not charted yet" };
export const NOBODY = "Nobody credited";
const ORDER: PxRole[] = ["sack", "half_sack", "interception", "pass_defense", "qb_hit"];

/** The credited defenders, one entry a man (his roles together): [{ name: "Chris Jones", roles: "sack, QB hit" }]. A
 *  defender the play-by-play did not name is "Nobody credited"; a play with no defender at all says the same. */
export function creditsOf(e: Pick<PxEvent, "defenders">): { key: string; name: string | null; roles: string }[] {
  const out: { key: string; name: string | null; roles: PxRole[] }[] = [];
  for (const [i, d] of (e.defenders ?? []).entries()) {
    const known = !!(d.gsis_id || d.name);
    const key = known ? (d.gsis_id ?? `n:${d.name}`) : `none:${i}`;
    const at = known ? out.find((x) => x.key === key) : undefined;
    if (at) at.roles.push(d.role);
    else out.push({ key, name: known ? (d.name ?? "Unnamed player") : null, roles: [d.role] });
  }
  if (!out.length) return [{ key: "none", name: null, roles: "" }];
  return out.map((x) => ({ key: x.key, name: x.name, roles: [...new Set(x.roles)].sort((a, b) => ORDER.indexOf(a) - ORDER.indexOf(b)).map((r) => ROLE_WORDS[r]).join(", ") })); // prettier-ignore
}

const NTH = ["", "1st", "2nd", "3rd", "4th"];
/** "3rd and 7" · "" when the down is not known (a two-point try, a kickoff). */
export const downWords = (e: Pick<PxEvent, "down" | "ydstogo">) => (ok(e.down) && NTH[e.down] ? `${NTH[e.down]} and ${ok(e.ydstogo) ? (e.ydstogo === 0 ? "goal" : e.ydstogo) : "?"}` : "");
/** "Q3 4:12" · "OT 2:01" */
export const clockWords = (e: Pick<PxEvent, "qtr" | "clock">) => [ok(e.qtr) ? (e.qtr > 4 ? "OT" : `Q${e.qtr}`) : "", e.clock ?? ""].filter(Boolean).join(" ");
/** "Week 15 vs DEN": the opponent is the other side from the one the log is about. */
export function gameWords(e: Pick<PxEvent, "week" | "offense" | "defense">, about: "offense" | "defense"): string {
  const opp = about === "offense" ? e.defense : e.offense;
  return [ok(e.week) ? `Week ${e.week}` : "", opp ? `vs ${opp}` : ""].filter(Boolean).join(" ");
}
const OUTCOME: Record<NonNullable<PxEvent["outcome"]>, string> = { sack: "", incomplete: "Incomplete", intercepted: "Intercepted", complete: "Caught", scramble: "Scramble" };
/** "Incomplete, thrown 14 yards downfield" · "" (a sack says so in its credit). */
export function outcomeWords(e: Pick<PxEvent, "outcome" | "air_yards">): string {
  const o = e.outcome ? OUTCOME[e.outcome] : "";
  const air = ok(e.air_yards) ? `thrown ${e.air_yards} yard${Math.abs(e.air_yards) === 1 ? "" : "s"} ${e.air_yards < 0 ? "behind the line" : "downfield"}`.replace("-", "") : "";
  return o && air ? `${o}, ${air}` : o || (air ? air[0].toUpperCase() + air.slice(1) : "");
}
/** "4 rushers, 1 blitzer, a contested ball": only what the chart recorded; null when the play has no chart yet. */
export function chartedWords(e: Pick<PxEvent, "charted">): string | null {
  const c = e.charted;
  if (!c) return null;
  const parts = [
    ok(c.rushers) ? `${c.rushers} rusher${c.rushers === 1 ? "" : "s"}` : "",
    ok(c.blitzers) ? (c.blitzers === 0 ? "no blitz" : `${c.blitzers} blitzer${c.blitzers === 1 ? "" : "s"}`) : "",
    c.contested === true ? "a contested ball" : c.contested === false ? "not contested" : "",
  ].filter(Boolean);
  return parts.length ? parts.join(", ") : null;
}
export const eventKey = (e: Pick<PxEvent, "game_id" | "play_id">) => `${e.game_id}|${e.play_id}`;
