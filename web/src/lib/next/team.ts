// UX-1 (docs/UX_OVERHAUL.md § My Team): the pure part of the Team screen — the roster in its league's groups, each
// player's game and number for the week, the one verdict, and the preview's role numbers. It arranges the API's answers
// (GET /api/team, /api/my-week, /api/matchups/trenches): no projection and no chance is computed here.
import type { GameRow, GameVenue, LineupRow, MyWeek, PlayerCard, Team, TeamRosterRow, TrBack, TrGameState, TrSlate } from "../api";
import { surname } from "../personName";
import { teamKey, teamLabel } from "../theme";
import { slotShort, waiversFor } from "../week";
import { lockLabel, stampET, type Board, type Decision, type WeekRow, type WeekState } from "../weekView";

// ------------------------------------------------------------------------------------------------ the roster's groups
export type GroupKey = "starters" | "bench" | "ir" | "taxi" | "picks";
export const GROUP_LABEL: Record<GroupKey, string> = { starters: "Starters", bench: "Bench", ir: "IR", taxi: "Taxi", picks: "Picks" };
export interface Row {
  id: string; // stable across visits: his gsis id, else the league's id, else the slot
  slot: string;
  slotFull: string;
  p: TeamRosterRow | null; // null: an open starting slot
}
export interface Groups {
  known: boolean; // the lineup is the one submitted in the league's app; else our suggestion
  starters: Row[];
  bench: Row[];
  ir: Row[];
  taxi: Row[];
}

const plainSlot = (s: string) => s.replace(/(?<=[A-Z])\d+$/i, "");
const slotWord = (s: string) => (/^super_?flex$/i.test(s) ? "Superflex" : s);
const reserve = (p: TeamRosterRow): "ir" | "taxi" | null =>
  p.role !== "unplayable" ? null : /^ir\b/i.test(p.reason ?? "") ? "ir" : /^taxi\b/i.test(p.reason ?? "") ? "taxi" : null;
const rowOf = (p: TeamRosterRow, slot: string): Row => ({ id: p.gsis_id ?? p.sleeper_id ?? `${slot}-${p.player_name}`, slot: slotShort(plainSlot(slot)), slotFull: slotWord(slot), p });

/** Starting slots with nobody in them in the submitted lineup (`recommended.rows[].now_in` with no player). */
export function openSlots(week: MyWeek | null): WeekRow[] {
  return week?.recommended?.known ? (week.recommended.rows as WeekRow[]).filter((r) => r.now_in && !r.now_in.key && !r.now_in.name) : [];
}

export function groupsOf(roster: TeamRosterRow[], known: boolean, week: MyWeek | null): Groups {
  const people = roster.filter((r) => r.role !== "empty" && r.player_name);
  let starters: Row[];
  if (known) {
    const on = people.filter((r) => r.submitted).sort((a, b) => (a.submitted_index ?? 99) - (b.submitted_index ?? 99));
    const held = new Set(on.map((r) => r.submitted_index));
    const gaps = [...Array(on.length + 10).keys()].filter((i) => !held.has(i)); // an open slot keeps its place in the order
    const all = [
      ...on.map((r) => ({ at: r.submitted_index ?? 99, row: rowOf(r, r.submitted_slot ?? r.position ?? "") })),
      ...openSlots(week).map((r, i) => ({ at: gaps[i] ?? 99, row: { id: `open:${r.slot}`, slot: slotShort(plainSlot(r.slot)), slotFull: slotWord(r.slot), p: null } as Row })),
    ];
    starters = all.sort((a, b) => a.at - b.at).map((x) => x.row);
  } else {
    starters = roster
      .filter((r) => r.role === "starter" || r.role === "empty")
      .map((r) => (r.player_name ? rowOf(r, r.slot ?? "") : { id: `open:${r.slot}`, slot: slotShort(plainSlot(r.slot ?? "")), slotFull: slotWord(r.slot ?? ""), p: null }));
  }
  const rest = people.filter((r) => (known ? !r.submitted : r.role !== "starter"));
  const byValue = (a: TeamRosterRow, b: TeamRosterRow) => (b.value ?? -1) - (a.value ?? -1);
  const pick = (k: "ir" | "taxi" | null, slot: string | null) =>
    rest.filter((r) => reserve(r) === k).sort(byValue).map((r) => rowOf(r, slot ?? r.position ?? ""));
  return { known, starters, bench: pick(null, null), ir: pick("ir", null), taxi: pick("taxi", null) };
}

/** The roster of an answer without one (between seasons GET /api/team has none): My Week's list of names, no numbers. */
export function namesOnly(rows: LineupRow[]): TeamRosterRow[] {
  return rows.filter((r) => r.player_name).map((r) => ({
    sleeper_id: null, gsis_id: r.gsis_id, player_name: r.player_name, position: r.position, team: r.team ?? null, headshot_url: r.headshot_url ?? null,
    role: /^ir\b|^taxi\b/i.test(r.flag ?? "") ? "unplayable" : "bench", slot: null, slot_type: null, bench_rank: null, value: null, value_source: null, margin: null,
    is_locked: null, report_status: null, reason: /^ir\b|^taxi\b/i.test(r.flag ?? "") ? r.flag : null, acquired: null, acquired_how: null, no_projection: true,
  }));
}

export const submittedKnown = (t: Team | null): boolean => !!t?.submitted?.known && t.roster.some((r) => r.submitted);

// ------------------------------------------------------------------------------------------------ his game this week
export interface PlayerGame {
  bye: boolean;
  game_id: string | null;
  opponent: string | null;
  home: boolean | null;
  state: TrGameState;
  kickoff: string | null;
  venue: GameVenue | null; // HF-3
}
/** His team's game from the week's slate. Null: not known (no slate, no team) — never a bye by guess. */
export function gameOf(slate: TrSlate | null, week: number | null, team: string | null | undefined): PlayerGame | null {
  const k = teamKey(team);
  if (!k || !slate || slate.status !== "ready" || !slate.games.length || slate.week !== week) return null;
  const g = slate.games.find((x) => teamKey(x.home) === k || teamKey(x.away) === k);
  if (!g) return { bye: true, game_id: null, opponent: null, home: null, state: null, kickoff: null, venue: null };
  const home = teamKey(g.home) === k;
  return { bye: false, game_id: g.game_id, opponent: home ? g.away : g.home, home, state: g.state, kickoff: g.kickoff_at, venue: g.venue ?? null };
}
export function gameWords(team: string | null | undefined, g: PlayerGame | null): string {
  const t = teamLabel(team) ?? "Free agent";
  return !g ? t : g.bye ? `${t} · Bye` : `${t} ${g.home ? "vs" : "at"} ${teamLabel(g.opponent)}`;
}

const isBye = (p: TeamRosterRow, g: PlayerGame | null) => !!g?.bye || /^bye\b/i.test(p.reason ?? "");
export const isOut = (p: TeamRosterRow) => !!p.availability?.sits || /^(out|ir|pup|suspended)$/i.test(p.report_status ?? "");
export const isLocked = (p: TeamRosterRow, g: PlayerGame | null) => !!p.is_locked || /game started/i.test(p.reason ?? "") || !!g?.state;
/** The word beside his name: "Out", "Questionable", null. A bye is said with his team. */
export function statusOf(p: TeamRosterRow): { word: string; tone: "coral" | "amber" } | null {
  const w = p.availability?.status ?? p.report_status;
  if (isOut(p)) return { word: w ?? "Out", tone: "coral" };
  return w && /^(questionable|doubtful)$/i.test(w) ? { word: w, tone: "amber" } : null;
}

/** The row's number and what it is: his points once his game is in, else his projection. Null: nothing to show. */
export function numberOf(p: TeamRosterRow, g: PlayerGame | null, points: Record<string, number> | undefined): { value: number; kind: "pts" | "proj" } | null {
  const got = p.sleeper_id ? points?.[p.sleeper_id] : undefined;
  if (got !== undefined) return { value: got, kind: "pts" };
  if (p.value === null || p.no_projection || isBye(p, g) || (p.value === 0 && isOut(p))) return null;
  return { value: p.value, kind: "proj" };
}

/** The matchup his row opens: a back's front, a receiver's corners. None on a bye, on reserve or with no team. */
export function panelOf(p: TeamRosterRow, g: PlayerGame | null): "trenches" | "coverage" | null {
  if (!p.gsis_id || !teamKey(p.team) || isBye(p, g) || p.availability?.out_indefinitely || reserve(p) === "ir") return null;
  return p.position === "RB" ? "trenches" : p.position === "WR" ? "coverage" : null;
}
export function panelTarget(p: TeamRosterRow, g: PlayerGame | null, week: number | null) {
  return p.position === "RB"
    ? { offense: teamKey(p.team), week, game_id: g?.game_id ?? null, back: p.gsis_id }
    : { wr: p.gsis_id, game_id: g?.game_id ?? null };
}
/** The same for a player's card, which carries its own game. */
export function cardPanel(d: PlayerCard): "trenches" | "coverage" | null {
  if (!d.team || !d.game?.opponent || d.game.state === "bye") return null;
  return d.position === "RB" ? "trenches" : d.position === "WR" ? "coverage" : null;
}
export const versus = (team: string | null, g: PlayerGame | null) => (g?.opponent ? `${teamLabel(team)} vs ${teamLabel(g.opponent)}` : null);

// ------------------------------------------------------------------------------------------------ the one verdict
export interface Verdict {
  kind: "closed" | "open" | "out" | "check" | "improve" | "unknown" | "set";
  tone: "coral" | "amber" | "lime" | "plain";
  title: string;
  words: string | null;
  lock: string | null;
  href: { path: string; label: string } | null;
  act: boolean; // there is something to change in the league's app
  why: boolean; // the calls behind it are worth opening
  gsis: string | null; // whose row it is about
}
const say = (kind: Verdict["kind"], tone: Verdict["tone"], title: string, words: string | null, more: Partial<Verdict> = {}): Verdict => ({
  kind, tone, title, words, lock: null, href: null, act: false, why: false, gsis: null, ...more,
});
const until = (kickoff: string | null | undefined) => stampET(kickoff).replace(/, [A-Z][a-z]{2} \d+,?/, "") || null;

function result(board: Board | null): string {
  const g = (board?.games ?? []).filter((x) => x.mine !== null && x.theirs !== null);
  if (!g.length) return "This week's games are over";
  if (g.length > 1) {
    const w = g.filter((x) => x.mine! > x.theirs!).length;
    return `You won ${w} of ${g.length}`;
  }
  const by = g[0].mine! - g[0].theirs!;
  return Math.abs(by) < 0.005 ? "You tied" : `You ${by > 0 ? "won" : "lost"} by ${Math.abs(by).toFixed(2)}`;
}
/** "Projected 6 points behind." — the difference of the two totals shown, so the three numbers agree. */
function margin(board: Board | null): string | null {
  const g = board?.games.length === 1 ? board.games[0] : null;
  if (!g || g.mine === null || g.theirs === null) return null;
  const by = Math.round(g.mine) - Math.round(g.theirs);
  return by === 0 ? "Projected even." : `Projected ${Math.abs(by)} point${Math.abs(by) === 1 ? "" : "s"} ${by > 0 ? "ahead" : "behind"}.`;
}

/** One thing to know about the lineup, by urgency: an open slot, a starter who will not play, a designation to check, an
 * improvement the API validated, else that it is set. Locked players are never part of it: nothing can be done. */
export function verdictOf(o: { week: MyWeek; state: WeekState; board: Board | null; dec: Decision | null; groups: Groups | null; game: (team: string | null) => PlayerGame | null }): Verdict {
  const { week, state, board, dec, groups, game } = o;
  if (state === "offseason") return say("closed", "plain", "Offseason", week.notice);
  if (state === "bye") return say("closed", "plain", "You're on a bye", "No matchup and no lineup to set this week.");
  if (state === "final") return say("closed", "plain", result(board), "Lineups are locked.");

  const platform = dec?.platform ?? "your league's app";
  const recs = (week.recommended?.rows ?? []) as WeekRow[];
  const movable = (r: WeekRow) => !!r.player_name && !/locked/i.test(r.flag ?? "");
  if (groups?.known) {
    const open = groups.starters.find((r) => !r.p);
    if (open) {
      const into = recs.find((r) => `open:${r.slot}` === open.id && movable(r));
      const slot = into?.slot ?? open.slotFull;
      return into
        ? say("open", "coral", `${plainSlot(open.slotFull)} is open`, `Start ${into.player_name} there.`, { act: true, why: true, gsis: into.gsis_id })
        : say("open", "coral", `${plainSlot(open.slotFull)} is open`, "Nobody on your bench can fill it.", { act: true, href: { path: waiversFor(slot), label: "Find a player" } });
    }
    const free = groups.starters.flatMap((r) => (r.p ? [{ r, p: r.p, g: game(r.p.team) }] : [])).filter((x) => !isLocked(x.p, x.g));
    const out = free.find((x) => isOut(x.p) || isBye(x.p, x.g));
    if (out) {
      const into = out.p.sleeper_id ? recs.find((r) => r.now_in?.key === out.p.sleeper_id && movable(r)) : undefined;
      const bye = isBye(out.p, out.g);
      return say("out", "coral", bye ? `${out.p.player_name} is on a bye` : `${out.p.player_name} is out`, into ? `Start ${into.player_name} at ${plainSlot(into.slot)}.` : "Pick a replacement before kickoff.", {
        lock: until(out.g?.kickoff), act: true, why: !!into, gsis: out.p.gsis_id, href: into ? null : { path: waiversFor(out.r.slotFull), label: "Find a player" },
      });
    }
    const maybe = free.find((x) => statusOf(x.p)?.tone === "amber");
    if (maybe) return say("check", "amber", `Check ${maybe.p.player_name} before kickoff`, `${statusOf(maybe.p)!.word} at ${maybe.r.slot}.`, { lock: until(maybe.g?.kickoff), why: true, gsis: maybe.p.gsis_id });
  }

  const starting = new Set(groups?.known ? groups.starters.map((r) => r.p?.sleeper_id).filter(Boolean) : []);
  // a slot shuffle among the same starters is not an improvement, and neither is a move for a locked player
  const moves = (dec?.groups ?? [])
    .filter((g) => g.action?.kind === "change")
    .map((g) => ({ a: g.action!, rows: g.rows.filter((r) => r.kind === "swap" && !r.locked && r.submitted && !(r.suggested.key && starting.has(r.suggested.key))) }))
    .filter((g) => g.rows.length);
  if (dec?.known && moves.length) {
    const rows = moves.flatMap((m) => m.rows);
    const gains = moves.map((m) => m.a.gain).filter((x): x is number => x != null);
    const gain = gains.length === moves.length ? gains.reduce((s, x) => s + x, 0) : null;
    const locks = moves.map((m) => m.a.lock).filter((x): x is { kickoff: string; words: string } => !!x).sort((a, b) => a.kickoff.localeCompare(b.kickoff));
    const one = rows.length === 1 ? rows[0] : null;
    return say("improve", "lime", one ? `Start ${surname(one.suggested.name)} over ${surname(one.submitted!.name)}` : `${rows.length} lineup changes to make`,
      gain !== null && gain >= 0.05 ? `About ${gain.toFixed(1)} more projected points.` : null, { lock: lockLabel(locks[0]?.words), act: true, why: true, gsis: rows[0].suggested.gsis_id });
  }
  if (dec && !dec.known) {
    return dec.notice
      ? say("unknown", "plain", "No lineup calls yet", dec.notice)
      : say("unknown", "plain", "We can't see your lineup", `Compare ours with your ${platform} lineup.`, { act: true, why: dec.groups.length + dec.loose.length > 0 });
  }
  const played = state === "live" && week.win?.played_words ? `${week.win.played_words}.` : null;
  return say("set", "lime", "Lineup set", [margin(board), played].filter(Boolean).join(" ") || dec?.notice || null, { why: (dec?.watch.length ?? 0) > 0 });
}

// ------------------------------------------------------------------------------------------------ the preview's numbers
export interface Metric {
  value: string;
  label: string; // "Carries · 57/99"
}
export interface Role {
  window: string; // "Share over 4 team games"
  metrics: Metric[];
}
const share = (label: string, n: number | null, d: number | null): Metric | null => (n === null || !d ? null : { value: `${Math.round((100 * n) / d)}%`, label: `${label} · ${n}/${d}` });
const some = (m: (Metric | null)[]) => m.filter((x): x is Metric => x !== null);

/** A back's share of his team's work, from the trenches report's own counts. */
export function backRole(b: TrBack | null | undefined): Role | null {
  if (!b) return null;
  const m = some([share("Carries", b.carries, b.team_rushes), share("Red zone", b.rz_carries, b.team_rz_rushes), share("Snaps", b.offense_snaps, b.team_snaps)]);
  return m.length ? { window: b.team_games ? `Share over ${b.team_games} team game${b.team_games === 1 ? "" : "s"}` : "Share of his team", metrics: m } : null;
}

/** His last games played (at most four): counts with their own denominators; a game whose count is unknown is left out. */
export function gamesRole(position: string | null, games: GameRow[]): Role | null {
  const last = games.filter((g) => g.played).sort((a, b) => b.season - a.season || b.week - a.week).slice(0, 4);
  if (!last.length) return null;
  const n = last.length;
  const both = (label: string, a: keyof GameRow, b: keyof GameRow) => {
    const ok = last.filter((g) => g[a] != null && g[b] != null);
    return ok.length === n ? share(label, sum(a), sum(b)) : null;
  };
  const sum = (k: keyof GameRow) => last.reduce((s, g) => s + Number(g[k]), 0);
  const per = (label: string, k: keyof GameRow, total: string): Metric | null => (last.every((g) => g[k] != null) ? { value: (sum(k) / n).toFixed(1), label: `${label} · ${sum(k)} ${total}` } : null);
  const m =
    position === "QB"
      ? some([both("Completions", "completions" as keyof GameRow, "attempts"), per("Yards a game", "passing_yards", "total"), per("TD a game", "passing_tds", "total")])
      : position === "RB"
        ? some([per("Carries a game", "carries", "total"), per("Targets a game", "targets", "total"), per("Rush yards a game", "rushing_yards", "total")])
        : position === "WR" || position === "TE"
          ? some([per("Targets a game", "targets", "total"), both("Catches", "receptions", "targets"), per("Yards a game", "receiving_yards", "total")])
          : [];
  return m.length ? { window: n === 1 ? `Week ${last[0].week}, his only game` : `Last ${n} games played`, metrics: m } : null;
}
