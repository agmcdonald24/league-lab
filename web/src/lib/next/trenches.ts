// UX-1 (docs/UX_OVERHAUL.md): In the Trenches, what the redesign adds to lib/trenches.ts: which report opens first, the
// marks on the field, the names short enough for it, and dates in the viewer's own time zone. No runes and no fetch.
import type { TrAvailability, TrBack, TrDefender, TrGame, TrGroupKey, TrLinePlayer, TrRosterSlot, TrSlateRow, TrTone } from "../api";
import { splitName } from "../theme";
import { assume, isMine, pct, pctWords, projectedFive, surname, workloadOf, type Assumed, type MineMap, type Scenario, type Workload } from "../trenches";

// ---- dates, in the viewer's zone (classic says ET)
const at = (iso: string | null | undefined, o: Intl.DateTimeFormatOptions, zone?: string): string => {
  if (!iso) return "";
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? "" : d.toLocaleString("en-US", { ...o, timeZone: zone });
};
/** "Dec 27, 10:36 AM EST" */
export const localStamp = (iso: string | null | undefined, zone?: string) => at(iso, { month: "short", day: "numeric", hour: "numeric", minute: "2-digit", timeZoneName: "short" }, zone);
/** "Sun 8:20 PM" */
export const localKickoff = (iso: string | null | undefined, zone?: string) => at(iso, { weekday: "short", hour: "numeric", minute: "2-digit" }, zone).replace(", ", " ");
/** "Final", "Started", else the kickoff. */
export const whenWords = (r: { state: TrSlateRow["state"]; kickoff_at: string | null }) => (r.state === "final" ? "Final" : r.state === "started" ? "Started" : localKickoff(r.kickoff_at) || "Time not set");

/** The API's order (by kickoff), with the finished games after those still to come. */
export const stillToPlayFirst = (rows: TrSlateRow[]) => {
  const n = (r: TrSlateRow) => (r.state === "final" ? 1 : 0);
  return [...rows].sort((a, b) => n(a) - n(b));
};

// ---- the first report: the address, then the last one picked for this league and week, then a back of yours
const RANK: Record<TrRosterSlot, number> = { starter: 0, bench: 1, taxi: 2, ir: 3 };
// a back of yours with no work lately comes after every one who has some
const slotRank = (r: TrSlateRow, mine: MineMap) => Math.min(19, ...r.backs.map((b) => RANK[mine.get(b.gsis_id)!] ?? 19), ...(r.back_ids ?? []).map((i) => 10 + (RANK[mine.get(i)!] ?? 9)));
/** No address and no memory: your back whose game has a report change (still to play first, starters first), your back,
 *  then the next kickoff, then the first game. */
export function firstRow(rows: TrSlateRow[], mine: MineMap): TrSlateRow | null {
  const next = rows.filter((r) => !r.state).sort((a, b) => (a.kickoff_at ?? "9999").localeCompare(b.kickoff_at ?? "9999"));
  const own = (xs: TrSlateRow[]) => {
    const m = xs.filter((r) => isMine(r, mine)).sort((a, b) => slotRank(a, mine) - slotRank(b, mine));
    return m.find((r) => r.has_change) ?? m[0] ?? null;
  };
  return next.length ? (own(next) ?? next[0]) : (own(rows) ?? rows[0] ?? null);
}
const memoKey = (league: string, team: number | null, season: number, week: number) => `ll.nx.trenches|${league}|${team ?? ""}|${season}|${week}`;
export function remember(league: string, team: number | null, season: number, week: number, r: TrSlateRow): void {
  try {
    sessionStorage.setItem(memoKey(league, team, season, week), `${r.game_id}|${r.offense}`);
  } catch {
    // private mode: the next visit starts from the default
  }
}
export function recall(league: string, team: number | null, season: number, week: number, rows: TrSlateRow[]): TrSlateRow | null {
  try {
    const k = sessionStorage.getItem(memoKey(league, team, season, week));
    return (k && rows.find((r) => `${r.game_id}|${r.offense}` === k)) || null;
  } catch {
    return null;
  }
}

/** The back the report is about: the one the link named, else yours (a starter first), else the one with the most carries. */
export function featured<T extends { gsis_id: string }>(backs: readonly T[], mine: MineMap, asked: string | null = null): T | null {
  const own = backs.filter((b) => mine.has(b.gsis_id)).sort((a, b) => RANK[mine.get(a.gsis_id)!] - RANK[mine.get(b.gsis_id)!]);
  return backs.find((b) => b.gsis_id === asked) ?? own[0] ?? backs[0] ?? null;
}

// ---- the field
/** Family names, with an initial where two men on the same field share one. */
export function fieldNames(people: { gsis_id: string; player_name: string }[]): Map<string, string> {
  const uniq = [...new Map(people.map((p) => [p.gsis_id, p.player_name])).entries()];
  return new Map(
    uniq.map(([id, name]) => {
      const s = surname(name);
      const twins = uniq.filter(([i, n]) => i !== id && surname(n).toLowerCase() === s.toLowerCase());
      if (!twins.length) return [id, s];
      const first = splitName(name)[0];
      const same = twins.some(([, n]) => splitName(n)[0][0] === first[0]);
      return [id, first ? `${same ? first : `${first[0]}.`} ${s}` : s];
    }),
  );
}
export interface Mark {
  text: string;
  tone: "amber" | "coral" | "sky" | "line";
  words: string;
}
const CHANGE: Record<NonNullable<TrLinePlayer["change"]>, Mark> = {
  new: { text: "NEW", tone: "sky", words: "new in the five" },
  returning: { text: "NEW", tone: "sky", words: "back in the five" },
  moved: { text: "MOVE", tone: "sky", words: "moved spots" },
};
/** The letters on his picture and what they mean. A status outranks a change; an unknown one never looks healthy. */
export function markOf(a: TrAvailability | null | undefined, change: TrLinePlayer["change"] = null, assumed: Assumed | null = null): Mark | null {
  if (assumed === "out") return { text: "OUT?", tone: "amber", words: "out in your scenario, questionable on the report" };
  if (a?.confirmed_out) return { text: "OUT", tone: "coral", words: a.label.toLowerCase() };
  if (a?.code === "questionable") return { text: "Q", tone: "amber", words: "questionable" };
  if (a?.code === "doubtful") return { text: "D", tone: "amber", words: "doubtful" };
  if (a?.tone === "q") return { text: "?", tone: "amber", words: a.label.toLowerCase() };
  if (a?.tone === "unknown") return { text: "?", tone: "line", words: a.label.toLowerCase() };
  return change ? CHANGE[change] : null;
}
export type Lineman = Pick<TrLinePlayer, "slot" | "gsis_id" | "player_name" | "headshot_url" | "change" | "change_words"> & { availability: TrAvailability | null };
/** The offense's row: the projected five by spot, or, when the spots are not certain, the last game's snap leaders. */
export function lineRow(d: TrGame): { kind: "projected" | "leaders" | "names" | "none"; men: Lineman[] } {
  if (d.line.status === "slots") return { kind: "projected", men: projectedFive(d.line) };
  const last = d.line.history[d.line.history.length - 1];
  if (d.line.status === "names" && last?.players.length) {
    return {
      kind: "leaders",
      men: last.players.map((p) => {
        const now = d.line.projected.find((x) => x.gsis_id === p.gsis_id);
        const a = now ?? d.line.absent.find((x) => x.gsis_id === p.gsis_id);
        return { slot: null, gsis_id: p.gsis_id, player_name: p.player_name, headshot_url: now?.headshot_url ?? null, availability: a?.availability ?? null, change: null, change_words: null };
      }),
    };
  }
  return d.line.projected.length ? { kind: "names", men: d.line.projected.map((p) => ({ ...p, slot: null })) } : { kind: "none", men: [] };
}
export const GROUP_WORDS: Record<TrGroupKey, string> = { interior: "Interior", edge: "Edge" };

/** A share as one big number: "<1%", and a dash with no denominator (the words beside it say unavailable). */
export const bigPct = (n: number | null | undefined, den: number | null | undefined) => (pct(n, den) === null ? "—" : pctWords(n, den).replace("under ", "<"));

// ---- the scenario: each group's own questionable men over that group's own snaps
export const inGroup = (d: TrGame, k: TrGroupKey): TrDefender[] => d.front.rotation.filter((p) => p.group === k);
/** Once the game has started there is nothing left to assume. */
export const askable = (d: TrGame, k: TrGroupKey) => (d.state ? [] : inGroup(d, k).filter((p) => p.availability.code === "questionable" && (p.snaps ?? 0) > 0));
export function exposure(d: TrGame, k: TrGroupKey, s: Scenario): { base: Workload; now: Workload } | null {
  const base = workloadOf(d.front.groups[k]);
  return base ? { base, now: assume(base, inGroup(d, k), s) } : null;
}

/** Coral out, amber in question, sky for a change (lime is the chosen row). */
export const TONE: Record<TrTone, string> = { out: "text-bad", q: "text-warn", new: "nx-sky", same: "text-ink-2", unknown: "text-ink-3" };
/** A report change is keyed "front:<gsis>": whose it is, if the report on screen knows him. */
export const changeOwner = (key: string) => key.split(":")[1] ?? null;
export function person(d: TrGame, id: string | null): { gsis_id: string; player_name: string; headshot_url: string | null } | null {
  if (!id) return null;
  const all: { gsis_id: string; player_name: string; headshot_url?: string | null }[] = [...d.line.projected, ...d.front.rotation, ...d.front.spots, ...d.backs, ...d.line.absent];
  const p = all.find((x) => x.gsis_id === id);
  return p ? { ...p, headshot_url: p.headshot_url ?? null } : null;
}
export const backFraction = (b: Pick<TrBack, "carries" | "team_rushes">) => (b.carries == null || !b.team_rushes ? "carries unavailable" : `${b.carries} of ${b.team_rushes} carries`);
