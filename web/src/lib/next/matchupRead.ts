// MR-1 (docs/MATCHUP_READS.md): the first screen of In the Trenches and WR vs CB in words. Pure: no runes, no fetch, no
// new number. The projection, the middle 50 %, the usage comparison and the roster call are the player card's own
// (GET /api/player/{gsis}: `forecast`, `evidence`, `decision`); the run rates and the line are the trenches report's; the
// corners are the board's. Nothing here decides who starts: without a roster call the words describe, they do not advise.
import type { BoardRow, CardDecision, CardEvidence, CardEvidenceRow, PlayerCard, TrGame, TrLinePlayer, TrRunSide } from "../api";
import { callOf, namedOf } from "../coverage";
import { evidenceValue, lastName, ordinal } from "../player-top";
import { TEAMS } from "../theme";

/** "Giants", "49ers": a team in a sentence. */
export const nick = (team: string | null | undefined) => (team ? (TEAMS[team]?.name.split(" ").pop() ?? team) : "The defense");
const poss = (s: string) => `${s}${/s$/i.test(s) ? "’" : "’s"}`;
const and = (xs: string[]) => (xs.length < 3 ? xs.join(" and ") : `${xs.slice(0, -1).join(", ")} and ${xs[xs.length - 1]}`);
const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);

// ---- which card is this game's
export interface GameRef {
  season: number;
  week: number | null;
  opponent: string;
}
/** The card speaks for the week being decided only. Another week, season or opponent: its numbers are not this game's. */
export const cardFits = (c: PlayerCard | null, g: GameRef): boolean => !!c && c.season === g.season && !!c.game && c.game.week === g.week && c.game.opponent === g.opponent;
/** His usage as it was known at kickoff: a comparison that already counts this week's game is not. */
export const usageOf = (c: PlayerCard | null, week: number | null): CardEvidence | null => (c?.evidence?.rows.length && (week === null || c.evidence.through_week < week) ? c.evidence : null);

// ---- the read
export type Phase = "open" | "started" | "final";
export interface Read {
  label: string; // whose decision this is, or that it was made before kickoff
  title: string;
  body: string | null;
  limit: string | null;
}
const CHANGE: Record<string, [up: string, down: string]> = {
  targets: ["seeing more targets", "seeing fewer targets"],
  carries: ["getting more carries", "getting fewer carries"],
  red_zone_touches: ["getting more red-zone work", "getting less red-zone work"],
  snap_share: ["on the field more", "on the field less"],
};
const up = (r: CardEvidenceRow) => (r.recent ?? 0) > (r.earlier ?? 0);
const work = (r: CardEvidenceRow) => (r.unit === "pct" ? `${evidenceValue(r, r.recent)} of snaps` : `${evidenceValue(r, r.recent)} ${r.label.toLowerCase()} a game`);

/** What his usage says, in one title and the numbers behind it. A row the API did not flag is never called a change or
 *  "steady": only its numbers are shown. */
export function usageRead(name: string, e: CardEvidence | null, position: "RB" | "WR", past = false): { title: string; body: string | null; limit: string | null } {
  const who = lastName(name);
  if (!e) return { title: `There are not enough games to compare ${poss(who)} role.`, body: null, limit: null };
  if (e.stale) return { title: `${who} has not played since week ${e.through_week}.`, body: null, limit: "His usage may be different when he returns." };
  const flag = e.rows.find((r) => r.flag) ?? e.beyond ?? undefined;
  const volume = e.rows.find((r) => r.metric === (position === "RB" ? "carries" : "targets"));
  const lead = flag ?? volume;
  const head = lead ? `In his last ${e.games_recent}: ${work(lead)}, from ${evidenceValue(lead, lead.earlier)} in the ${e.games_earlier} before.` : null;
  if (!flag) {
    // the API gives a takeaway with no headline only when nothing moved; with neither, something did that no row here shows
    const steady = !e.headline && !!e.takeaway;
    return { title: steady ? `${poss(who)} role has held steady.` : `${poss(who)} recent usage, side by side.`, body: head, limit: "Past usage is not a promise of the same work this week." };
  }
  const beside = volume && volume !== flag ? ` ${volume.label}: ${evidenceValue(volume, volume.recent)}, from ${evidenceValue(volume, volume.earlier)}.` : "";
  return {
    title: `${who} ${past ? "was" : "is"} ${CHANGE[flag.metric]?.[up(flag) ? 0 : 1] ?? "in a different role"}.`,
    body: `${head}${beside}${!past && e.takeaway ? ` ${e.takeaway}` : ""}`,
    limit: `${e.games_recent === 2 ? "Two games are" : `${e.games_recent} game${e.games_recent === 1 ? " is" : "s are"}`} a short sample.`,
  };
}

const period = (s: string) => (/[.!?]$/.test(s) ? s : `${s}.`);
/** The first screen's sentence, evidence and limit. A roster call leads only for the manager's own player before kickoff,
 *  and only in the card's words; everyone else gets what changed. */
export function readOf(o: { name: string; position: "RB" | "WR"; card: PlayerCard; week: number | null; phase: Phase; limit?: string | null }): Read {
  const past = o.phase !== "open";
  const u = usageRead(o.name, usageOf(o.card, o.week), o.position, past);
  const limit = o.limit ?? u.limit;
  if (past) return { label: o.phase === "final" ? "Final · as it stood before kickoff" : "Game started · as it stood before kickoff", title: u.title, body: u.body, limit };
  const d = o.card.decision;
  if (d?.ownership === "mine" && d.call && d.call.kind !== "none") {
    const locked = d.state === "locked" || d.call.kind === "locked";
    const label = locked ? "Your lineup · Locked" : `Your lineup${d.sleeper?.known ? ` · ${d.sleeper.words}` : ""}`;
    // "keep" needs no defending: his usage is the news. A change does: the call's own reason comes first
    const why = d.call.kind === "keep" || locked ? null : d.call.reason;
    return { label, title: period(d.call.headline), body: [why, u.body ? u.body : why ? null : d.call.reason].filter(Boolean).join(" ") || null, limit };
  }
  const label = d?.ownership === "other_team" ? (d.sleeper?.words ?? "On another team") : d?.ownership === "free_agent" ? "Free agent" : "Player read";
  return { label, title: u.title, body: u.body, limit };
}

// ---- the one next step
export interface Step {
  kind: "compare" | "review" | "usage";
  label: string;
  href: string; // without the league and the team
}
/** Compare him with a player who can take his spot (or give it up), locks kept; nobody can: `none` says so. A player who
 *  is not on this roster gets the usage comparison. After kickoff there is nothing left to change. */
export function stepOf(d: CardDecision | null | undefined, gsis: string, position: string, phase: Phase): { step: Step | null; none: string | null } {
  const q = encodeURIComponent;
  const usage: Step = { kind: "usage", label: "Compare usage", href: `/compare?mode=research&position=${position}&a=${q(gsis)}` };
  if (d?.ownership !== "mine") return { step: usage, none: null };
  if (phase !== "open" || d.state === "locked") return { step: null, none: phase === "open" ? "His spot is locked." : null };
  const other = d.comparison?.other.gsis_id ? d.comparison.other : d.alternative?.status === "found" ? d.alternative.player : null;
  if (other?.gsis_id) return { step: { kind: "compare", label: `Compare with ${lastName(other.name)}`, href: `/compare?mode=start&a=${q(gsis)}&b=${q(other.gsis_id)}` }, none: null };
  if (d.action?.href && d.action.label) return { step: { kind: "review", label: d.action.label, href: d.action.href }, none: null };
  return { step: usage, none: d.alternative?.status === "none" ? "No eligible swap on your roster right now." : null };
}

// ---- the offensive line
const SPOT: Record<string, string> = { LT: "left tackle", LG: "left guard", C: "center", RG: "right guard", RT: "right tackle" };
export interface LineRead {
  kind: "same" | "changed" | "unknown";
  title: string;
  body: string | null;
  men: Pick<TrLinePlayer, "slot" | "gsis_id" | "player_name" | "change">[]; // the diagram: only when a spot changed
}
/** Who is new, who moved and who is gone, by name and spot. Never better or worse: a change of men is not a grade. */
export function lineRead(d: TrGame): LineRead {
  const team = nick(d.offense);
  if (d.line.status !== "slots") return { kind: "unknown", title: `The ${poss(team)} line is not settled.`, body: d.line.reason ?? "The five are not listed by spot, so changes cannot be named.", men: [] };
  const men = d.line.projected;
  const moved = men.filter((p) => p.change);
  const unsure = men.filter((p) => p.availability?.tone === "q").map((p) => `${p.player_name} is ${p.availability.label.toLowerCase()}.`);
  const out = (p: TrGame["line"]["absent"][number]) => `${p.player_name} (${[p.slot, (p.availability?.label ?? "out").toLowerCase(), p.availability?.injury?.toLowerCase()].filter(Boolean).join(", ")})`;
  if (!moved.length) {
    const still = d.line.absent.filter((p) => !p.is_new && p.availability?.confirmed_out);
    return {
      kind: "same",
      title: `The ${team} expect the same five linemen as last game.`,
      body: [still.length ? `Out last game too: ${and(still.map(out))}.` : null, ...unsure].filter(Boolean).join(" ") || null,
      men: [],
    };
  }
  const slots = moved.map((p) => p.slot).filter((s): s is NonNullable<typeof s> => !!s);
  const guards = slots.length === 2 && slots.includes("LG") && slots.includes("RG");
  const tackles = slots.length === 2 && slots.includes("LT") && slots.includes("RT");
  const n = slots.length;
  const title = guards ? "Both guard spots change." : tackles ? "Both tackle spots change." : n === 1 ? `A new ${SPOT[slots[0]]} for the ${team}.` : `${n === 5 ? "All five" : cap(["", "", "two", "three", "four"][n])} line spots change for the ${team}.`;
  const gone = d.line.absent.filter((p) => p.in_last_five ?? p.is_new);
  const how = { new: "is new at", returning: "returns at", moved: "moves to" } as const;
  return {
    kind: "changed",
    title,
    body: `${gone.length ? `Out of last game’s five: ${and(gone.map(out))}. ` : ""}${moved.map((p) => `${p.player_name} ${how[p.change!]} ${SPOT[p.slot ?? ""] ?? "the line"}.`).join(" ")} ${unsure.length ? `${unsure.join(" ")} ` : ""}New names do not make it a better or worse line.`,
    men,
  };
}

// ---- the run defense, against the league, on the same runs
export interface Rate {
  key: "defense" | "league" | "offense";
  label: string;
  n: number;
  of: number;
  pct: number;
}
export interface RunRead {
  title: string;
  words: string;
  stopped: Rate[];
  games: number | null;
}
const NEAR = 2; // points of percentage: closer than this to the league reads "about average"
const MIN_RUNS = 50; // fewer: the count is shown, no comparison is drawn
const share = (n: number | null | undefined, of: number | null | undefined) => (n == null || !of ? null : (100 * n) / of);
const side = (x: number | null, lg: number | null) => (x === null || lg === null ? null : x - lg >= NEAR ? 1 : lg - x >= NEAR ? -1 : 0);
export function runRead(d: TrGame): RunRead | null {
  const { offense: off, defense: def, league: lg } = d.run;
  if (d.run.status === "missing" || !def || !lg) return null;
  const rate = (key: Rate["key"], label: string, s: TrRunSide | null): Rate[] => {
    const pct = share(s?.stuff_n, s?.yards_known);
    return pct === null ? [] : [{ key, label, n: s!.stuff_n!, of: s!.yards_known!, pct }];
  };
  const stopped = [...rate("defense", `${nick(d.defense)} defense`, def), ...rate("league", "NFL average", lg), ...rate("offense", `${nick(d.offense)} offense`, off)];
  const ds = share(def.stuff_n, def.yards_known);
  const ls = share(lg.stuff_n, lg.yards_known);
  if (ds === null || ls === null) return null;
  const who = nick(d.defense);
  const facts = `The ${who} stopped ${Math.round(ds)}% of designed runs for no gain or a loss. NFL average ${Math.round(ls)}%.`;
  if (def.yards_known! < MIN_RUNS) return { title: `Only ${def.yards_known} runs against the ${who} so far.`, words: `${facts} Too few to compare.`, stopped, games: def.games };
  const de = share(def.success_n, def.epa_known);
  const le = share(lg.success_n, lg.epa_known);
  const S = side(ds, ls);
  const E = side(de, le);
  const title =
    S === 1 && E === 1 ? `The ${who} allow successful runs but also create stops.`
    : S === -1 && E === -1 ? `The ${who} make fewer stops but allow fewer successful runs.`
    : S === 1 ? `The ${who} stop more runs at the line than average.`
    : S === -1 ? `The ${who} stop fewer runs at the line than average.`
    : E === 1 ? `The ${who} allow more successful runs than average.`
    : E === -1 ? `The ${who} allow fewer successful runs than average.`
    : `The ${who} are close to average against the run.`; // prettier-ignore
  const both = E !== null && E !== 0 && de !== null && le !== null ? ` Opponents gained expected points on ${Math.round(de)}% of runs, against ${Math.round(le)}%.` : "";
  const os = off && off.yards_known != null && off.yards_known >= MIN_RUNS ? share(off.stuff_n, off.yards_known) : null;
  const O = side(os, ls);
  // the two sides of the same number, when they do not agree: neither settles it
  const clash = S && O && os !== null && S !== O ? ` The ${nick(d.offense)} were stopped on ${Math.round(os)}%, ${O < 0 ? "less" : "more"} often than average, so the two sides disagree.` : "";
  return { title, words: facts + both + clash, stopped, games: def.games };
}

// ---- the corners
export interface CoverRead {
  title: string;
  corners: { name: string; side: string | null; rank: number | null; of: number | null }[];
  limit: string; // the takeaway's one limit: who will cover him is not known, or cannot be read
}
export function coverRead(r: BoardRow): CoverRead {
  const kind = callOf(r);
  const him = lastName(r.player_name);
  const named = namedOf(r).map((c) => ({ name: c.name!, side: c.side ?? null, rank: c.rank ?? null, of: r.cb_detail?.n_ranked ?? null }));
  if (kind === "likely") return { title: "One corner is the likely matchup.", corners: named.slice(0, 1), limit: `${lastName(named[0].name)} is the likely corner, but he may not follow ${him}.` };
  if (kind === "either") return { title: `Two corners could see ${him}.`, corners: named.slice(0, 2), limit: `Two corners could see ${him}, so neither rank decides this alone.` };
  if (kind === "unclear") return { title: "The corner across from him is not clear.", corners: named.slice(0, 1), limit: "The corner across from him is not clear." };
  const w = r.context.cb?.words ?? "";
  if (/not expected to play/i.test(w)) {
    const many = /\bare not\b/.test(w);
    return { title: many ? "The listed corners are out." : "The listed corner is out.", corners: [], limit: `The listed corner${many ? "s are" : " is"} out, so there is no individual matchup to read.` };
  }
  if (/too few targets/i.test(w)) return { title: "Too few targets to tell his side.", corners: [], limit: "There is no corner estimate: too few of his targets have a direction." };
  if (/depth chart/i.test(w)) return { title: "No depth chart for this game yet.", corners: [], limit: "There is no corner estimate until the depth chart is out." };
  return { title: "No corner estimate this week.", corners: [], limit: "There is no corner estimate for him this week." };
}

/** What the defense has allowed to his position: its rank, sample and direction, and whether its men have changed. */
export interface AllowedRead {
  rank: string;
  words: string;
  sample: string;
  changed: boolean;
  modeled: boolean; // the projection already counts it
}
export function allowedRead(ev: BoardRow["matchup_evidence"] | PlayerCard["matchup_evidence"], position: "RB" | "WR"): AllowedRead | null {
  const h = ev?.history;
  if (!h || typeof h.rank_most !== "number") return null;
  return {
    rank: `${ordinal(h.rank_most)} most`,
    words: `fantasy points allowed to ${position === "RB" ? "running backs" : "receivers"} by the ${nick(ev!.opponent)}, of ${h.n}`,
    sample: [h.period, h.games ? `${h.games} games` : null].filter(Boolean).join(", "),
    changed: ev!.changed?.kind === "changed",
    modeled: !!ev!.forecast_treatment,
  };
}
