// ---- WK-A (ISAF "My Week refresh", brief § A): the view models of My Week's presentation components
// (components/week/Week*.svelte). Everything here READS the My Week answer (GET /api/my-week) and arranges it: no
// projection, chance or total is computed in the browser, no rendered sentence is parsed to recover a player (players
// come from the structured rows: `recommended.rows[].now_in`, `actions[].start/sit`, `cards[].key/alt_key`,
// `review[].start/other`). Used only by routes/MyWeek.svelte and components/week/*.
import type { ChangedLine, DecisionCard, LineupRow, Matchup, MatchupGame, MyWeek, RecommendedRow, ReviewLine, WeekAction, WeekContext } from "./api";

// ---------------------------------------------------------------------------------------------------------------- helpers
export function ordinal(n: number): string {
  const s = n % 100 >= 11 && n % 100 <= 13 ? "th" : (({ 1: "st", 2: "nd", 3: "rd" }) as Record<number, string>)[n % 10] ?? "th";
  return `${n}${s}`;
}

/** "Sun 1:00 PM ET" from the API's lock words ("before Sun 1:00 PM ET"). */
export function lockLabel(words: string | null | undefined): string | null {
  if (!words) return null;
  return words.replace(/^before\s+/i, "");
}

/** "Sat 3:02 PM ET" — a stamp in New York time (the API's clocks are UTC ISO). "" when unreadable. */
export function stampET(iso: string | null | undefined): string {
  if (!iso) return "";
  const t = new Date(iso);
  if (Number.isNaN(t.getTime())) return "";
  return `${t.toLocaleString("en-US", { timeZone: "America/New_York", weekday: "short", month: "short", day: "numeric", hour: "numeric", minute: "2-digit" })} ET`;
}

// The fields the live answer carries that lib/api.ts does not declare (read, never required).
export type WeekRow = RecommendedRow & {
  now_in?: { name: string | null; key: string | null } | null;
  reason?: string | null;
  sits?: boolean;
};
type Card = DecisionCard & { p_win?: number | null; key?: string | null; alt_key?: string | null };
type Swap = { in: string; in_name?: string; out: string; out_name?: string; status?: string | null };
type Answer = MyWeek & { swaps?: Swap[] | null; availability?: { checked_at?: string | null } | null };

// ---------------------------------------------------------------------------------------------------------------- identity
export interface Identity {
  eyebrow: string; // "Week 15 · Playoff quarterfinal"
  record: string | null; // "7–7"
  standing: string | null; // "5th of 12"
  format: string | null; // "12-team superflex dynasty · full PPR"
  bracket: "title" | "consolation" | "table" | "season" | null;
}

/** Week and bracket as the eyebrow; record, standing and compact format under the team name. The bracket label is the
 * API's (`context.label`, from the confirmed bracket or the standings with the playoff field size); unknown → nothing. */
export function identityOf(d: MyWeek): Identity {
  const c = d.context ?? null;
  const wk = d.week ? `Week ${d.week}` : c?.phase === "offseason" ? "Offseason" : "My week";
  const label = c?.label && c.source === "bracket" ? c.label : null;
  const eyebrow = [wk, label].filter(Boolean).join(" · ");
  const rec = d.record ? `${d.record.wins}–${d.record.losses}` : null;
  const of = c?.of ?? null;
  const rank = c?.rank ?? d.record?.standing ?? null;
  let standing: string | null = rank ? (of ? `${ordinal(rank)} of ${of}` : `#${rank} in the league`) : null;
  // the standings label carries the playoff field size ("5th of 10 · 4 playoff spots"): keep it whole when the bracket is unknown
  if (c?.label && c.source === "standings") standing = c.label;
  const fmt = (d.scoring_label ?? "").split(" · ").slice(0, 2).join(" · ") || null;
  const bracket = !c ? null : c.source === "bracket" ? (c.eliminated ? "consolation" : "title") : c.source === "standings" ? "table" : "season";
  return { eyebrow, record: rec, standing, format: fmt, bracket };
}

// ---------------------------------------------------------------------------------------------------------------- scoreboard
export interface BoardGame {
  state: MatchupGame["state"];
  mine: number | null;
  theirs: number | null;
  opponent: string;
  pct: number | null; // hidden (null) when the API has no number, and always on a final
  chanceWords: string | null; // "a slight underdog"
}
export interface Board {
  games: BoardGame[];
  label: string; // "Projected finish" | "Final score"
  rank: string | null; // "8th of 12" (weekly lineup rank) — only from a structured field, never read out of a sentence
  rankWords: string | null; // the API's sentence (`league_line`), shown as-is when there is no structured rank
  basis: string | null;
  assumptions: string | null;
  played: string | null;
}

/** The scoreboard: one row per game (a double header: one per game) — the two totals as the API sends them
 * (`matchup.mine/theirs`: projections before kickoff; points in + projections still to play while live; final points
 * after), the chance in the centre (`win.percent`; hidden when absent or once the games are final). */
export function boardOf(d: MyWeek, mu: Matchup | null, rankSentence: string): Board | null {
  if (!mu) return null;
  const games = [mu as MatchupGame, ...(mu.also ?? [])];
  const o = d.opponent && typeof d.opponent === "object" ? d.opponent : null;
  const names = o ? [o.team_name, ...(o.also ?? []).map((x) => x.team_name)] : [];
  const wins = d.win ? [d.win, ...(d.win.also ?? [])] : [];
  const out: BoardGame[] = games.map((g, i) => {
    const w = wins[i] ?? null;
    const pct = g.state === "final" || !w || w.p === null || w.p === undefined ? null : (w.percent ?? Math.round(w.p * 100));
    return { state: g.state, mine: g.mine, theirs: g.theirs, opponent: names[i] ?? "Opponent", pct, chanceWords: pct === null ? null : (w?.words ?? null) };
  });
  // The compact "8th of 12" needs a structured field the answer does not carry yet (missing: GET /api/my-week
  // `lineup_rank` / `lineup_rank_of`). The rendered `league_line` sentence is never parsed for it: until those fields
  // exist the API's sentence is shown as-is. Read here, never required, so the compact form appears once they ship.
  const r = d as MyWeek & { lineup_rank?: number | null; lineup_rank_of?: number | null };
  const rank = typeof r.lineup_rank === "number" && typeof r.lineup_rank_of === "number" ? `${ordinal(r.lineup_rank)} of ${r.lineup_rank_of}` : null;
  return {
    games: out,
    label: mu.state === "final" ? "Final score" : "Projected finish",
    rank,
    rankWords: rank ? null : rankSentence || null,
    basis: mu.basis,
    assumptions: mu.assumptions ?? null,
    played: d.win?.played_words ?? null,
  };
}

// ---------------------------------------------------------------------------------------------------------------- decision
export interface Person {
  name: string;
  gsis_id: string | null;
  key: string | null;
}
export interface ChangeRow {
  slot: string;
  kind: "swap" | "tossup"; // a swap changes the submitted lineup; a toss-up: the submitted player is as good (no clear upgrade)
  submitted: Person | null; // who is in the slot in the provider's submitted lineup (null: an open slot)
  suggested: Person & { value: number | null };
  locked: boolean;
  flag: string | null; // "Questionable", "Out (ankle) · ESPN …" — beside the affected player
  check: string | null; // "Check who starts for Chicago before kickoff"
  alt: (Person & { margin: number | null }) | null; // a coin-flip alternative to the suggested player
  injury: { name: string; status: string | null } | null; // an injury tiebreak put him in (myweek `swaps`: who he replaces, that player's status)
  compare: string | null; // /compare?a=&b= for the call on this slot
  margin: number | null;
  // ---- ISAF Week & Team: the API's kind of difference (`recommended.rows[].change_kind`): a player change, a reseat
  // (a submitted starter changes slot so a change fits: not counted), a pair a lock rules out (no action)
  change: "swap" | "reseat" | "locked";
  changeWords: string | null;
  headshot: string | null;
  team: string | null;
}
export interface DecisionGroup {
  id: string;
  rows: ChangeRow[];
  action: WeekAction | null;
  linked: boolean; // two or more moves the API grouped into one action (they depend on each other)
}
export interface Decision {
  known: boolean; // the provider's submitted lineup is known (else: no provider comparison at all)
  proposal: boolean; // the API sent a suggested lineup (`recommended`); false: no proposal yet (the notice says why)
  notice: string | null; // the API's own line when there are no calls (`notice` with `cards` empty), shown as-is
  platform: string;
  groups: DecisionGroup[];
  loose: WeekAction[]; // change / close actions with no row to show (an open slot; an unknown submitted lineup)
  claims: WeekAction[]; // a waiver claim that changes this week's starters
  watch: ReviewLine[]; // close calls the submitted lineup already follows (monitoring)
  swaps: number; // ONE count: the player changes the manager can make (no reseat, no toss-up, no locked slot)
  reseats: number;
  lockedRows: number;
  tossups: number;
  gain: number | null; // the API's projected gain of the change actions, summed
  lock: string | null; // the earliest lock of an affected player ("Sun 1:00 PM ET")
  lockAt: string | null;
  focus: Set<string>; // the lineup rows (by key) the focused view shows
  title: string;
  sub: string | null;
  state: "moves" | "tossups" | "set" | "none";
}

const isCoinFlip = (c: Card) => c.strength === "coin flip" || c.status === "close";

function fullName(key: string | null | undefined, rows: LineupRow[], fallback: string | null): Person | null {
  if (!key && !fallback) return null;
  const r = key ? (rows as WeekRow[]).find((x) => x.key === key) : undefined;
  return { name: r?.player_name ?? fallback ?? "a player", gsis_id: r?.gsis_id ?? null, key: key ?? null };
}

function cmp(a: string | null | undefined, b: string | null | undefined): string | null {
  return a && b ? `/compare?a=${encodeURIComponent(a)}&b=${encodeURIComponent(b)}` : null;
}

const NUMBER_WORDS = ["No", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine"];
const plural = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;

/** The one decision area: the slots whose suggested player differs from the submitted lineup (`recommended.rows[]
 * .now_in`; counted per slot, not per alert object), each a swap or a toss-up, grouped by the action that links them;
 * the earliest lock among the affected players; the projected difference the API states. */
export function decisionOf(d: MyWeek, extra: (WeekAction | ReviewLine)[] = []): Decision {
  const a = d as Answer;
  const rec = d.recommended ?? null;
  // the provider's submitted lineup is known: `recommended.known`; an answer from before IX-4 (no `recommended`) says so
  // per action (`submitted` true / false; null = unknown)
  const known = rec
    ? !!rec.known
    : [...(d.actions ?? []).filter((x) => x.kind !== "move"), ...(d.review ?? [])].some((x) => x.submitted !== null && x.submitted !== undefined);
  const platform = rec?.platform_name ?? d.platform_name ?? "your league's app";
  const rows = (rec?.rows ?? []) as WeekRow[];
  const all = d.lineup_full ?? [];
  const cards = (d.cards ?? []) as Card[];
  const review = d.review ?? [];
  const actions = [...(d.actions ?? []), ...(d.more_actions ?? []), ...extra.filter((x): x is WeekAction => x.kind === "move")];
  const swapsBy = new Map((a.swaps ?? []).map((s) => [s.in, s]));

  const changeRows: ChangeRow[] = [];
  if (known) {
    for (const r of rows) {
      if (!r.now_in || !r.player_name) continue;
      const subKey = r.now_in.key ?? null;
      const submitted = subKey || r.now_in.name ? fullName(subKey, all, r.now_in.name) : null;
      const rv = review.find((x) => (x.start.key === subKey && x.other.key === r.key) || (x.other.key === subKey && x.start.key === r.key));
      const flips = cards.filter((c) => isCoinFlip(c) && r.key && (c.key === r.key || c.alt_key === r.key));
      const card = flips.find((c) => c.slot === r.slot) ?? flips[0]; // the call on this slot first
      let alt: ChangeRow["alt"] = null;
      let tossup = !!rv;
      if (card) {
        const mine = card.key === r.key;
        const k = mine ? (card.alt_key ?? null) : (card.key ?? null);
        const p = { name: (mine ? card.alt_name : card.player_name) ?? "", gsis_id: mine ? card.alt_gsis_id : card.gsis_id, key: k, margin: card.margin };
        if (k && k === subKey) tossup = true;
        else if (p.name) alt = p;
      }
      const sw = r.key ? swapsBy.get(r.key) : undefined;
      const flag = (r.flag ?? "").trim();
      const locked = /locked/i.test(flag);
      // a locked row keeps its injury / reason beside the lock: the flag's other parts ("Questionable · locked …")
      const rest = flag.split(" · ").filter((x) => x && !/locked/i.test(x)).join(" · ");
      const change: ChangeRow["change"] = r.change_kind === "reseat" || r.change_kind === "locked" ? r.change_kind : "swap";
      const calls = cards.filter((c) => r.key && (c.key === r.key || c.alt_key === r.key));
      const callCard = calls.find((c) => c.slot === r.slot) ?? calls[0];
      changeRows.push({
        slot: r.slot,
        kind: tossup ? "tossup" : "swap",
        submitted,
        suggested: { name: r.player_name, gsis_id: r.gsis_id, key: r.key ?? null, value: r.value },
        locked,
        flag: r.reason || (locked ? rest : flag) || null,
        check: r.check_words ?? null,
        alt,
        injury: sw ? { name: fullName(sw.out, all, sw.out_name ?? null)?.name ?? sw.out_name ?? "a player", status: sw.status ?? null } : null,
        compare: rv?.compare ? cmp(rv.compare.a, rv.compare.b) : callCard ? cmp(callCard.gsis_id, callCard.alt_gsis_id) : null,
        margin: rv?.margin ?? card?.margin ?? null,
        change,
        changeWords: r.change_words ?? null,
        headshot: (r as WeekRow & { headshot_url?: string | null }).headshot_url ?? null,
        team: (r as WeekRow & { team?: string | null }).team ?? null,
      });
    }
  }

  // group the rows by the action that names their players (the API groups dependent moves into one action)
  const groups: DecisionGroup[] = [];
  const used = new Set<ChangeRow>();
  const changeActs = actions.filter((x) => x.kind === "change");
  changeActs.forEach((act, i) => {
    const starts = new Set(act.start.map((p) => p.key).filter(Boolean));
    const sits = new Set(act.sit.map((p) => p.key).filter(Boolean));
    const mine = changeRows.filter((r) => !used.has(r) && ((r.suggested.key && starts.has(r.suggested.key)) || (r.submitted?.key && sits.has(r.submitted.key))));
    mine.forEach((r) => used.add(r));
    if (mine.length) groups.push({ id: `a${i}`, rows: mine, action: act, linked: mine.length > 1 });
  });
  for (const r of changeRows) if (!used.has(r)) groups.push({ id: `s${r.slot}`, rows: [r], action: null, linked: false });
  // the swaps first, then the toss-ups
  groups.sort((x, y) => Number(x.rows.every((r) => r.kind === "tossup")) - Number(y.rows.every((r) => r.kind === "tossup")));

  const grouped = new Set(groups.map((g) => g.action).filter(Boolean));
  const loose = actions.filter((x) => (x.kind === "change" || x.kind === "close") && !grouped.has(x));
  const claims = actions.filter((x) => x.kind === "move");
  const shownKeys = new Set(changeRows.flatMap((r) => [r.suggested.key, r.submitted?.key]).filter(Boolean));
  const watch = review.filter((x) => !(shownKeys.has(x.start.key) && shownKeys.has(x.other.key)));

  const swaps = changeRows.filter((r) => r.kind === "swap" && r.change === "swap").length + loose.filter((x) => x.kind === "change").reduce((n, x) => n + Math.max(1, x.slots.filter(Boolean).length), 0);
  const tossups = changeRows.filter((r) => r.kind === "tossup" && r.change !== "locked").length;
  const reseats = changeRows.filter((r) => r.kind === "swap" && r.change === "reseat").length;
  const lockedRows = changeRows.filter((r) => r.change === "locked").length;
  const gains = changeActs.map((x) => x.gain).filter((g): g is number => g !== null && g !== undefined);
  const gain = gains.length ? Math.round(gains.reduce((s, g) => s + g, 0) * 10) / 10 : null;
  const locks = [...changeActs, ...loose].map((x) => x.lock).filter((l): l is { kickoff: string; words: string } => !!l);
  locks.sort((x, y) => x.kickoff.localeCompare(y.kickoff));
  const nl = changeRows.length && !locks.length ? (d.next_lock ?? null) : null;
  const lock = lockLabel(locks[0]?.words ?? nl?.words);
  const lockAt = locks[0]?.kickoff ?? nl?.kickoff ?? null;

  const focus = new Set<string>();
  for (const r of rows) if (r.key && (r.now_in || r.by_call)) focus.add(r.key);
  for (const c of cards) for (const k of [c.key, c.alt_key]) if (k && rows.some((r) => r.key === k)) focus.add(k);
  for (const x of review) for (const k of [x.start.key, x.other.key]) if (k && rows.some((r) => r.key === k)) focus.add(k);

  const state: Decision["state"] = swaps > 0 ? "moves" : tossups > 0 || loose.length ? "tossups" : known ? "set" : "none";
  // the API's notice when it has no calls ("Lineup decisions unavailable: no proposed lineup for week 15 yet …", "No
  // lineup calls this week: nobody on your bench can play …"): it explains an empty decision area, so it replaces the
  // generic words below
  const notice = !(d.cards ?? []).length && d.notice ? d.notice : null;
  let title: string;
  if (state === "moves") title = swaps === 1 ? "One lineup change" : `${NUMBER_WORDS[swaps] ?? swaps} lineup changes`;
  else if (state === "tossups") title = tossups ? `No clear upgrade · ${plural(tossups, "toss-up", "toss-ups")}` : "A call to check";
  else if (state === "set") title = "Lineup set";
  else title = notice ? "Lineup calls" : "No changes suggested";
  const bits: string[] = [];
  // (the gain is the decision's own chip: "+2.4 proj. pts total vs submitted", not repeated here)
  if (state === "moves" && reseats) bits.push(`${NUMBER_WORDS[reseats] ?? reseats} starter${reseats === 1 ? " changes slot" : "s change slot"} to fit ${swaps === 1 ? "it" : "them"}.`);
  if (state === "moves" && tossups) bits.push(`${NUMBER_WORDS[tossups] ?? tossups} toss-up${tossups === 1 ? "" : "s"}: no clear upgrade.`);
  if (state === "set") bits.push(`Matches your ${platform} lineup.`);
  // only with a proposal whose submitted lineup is unknown: no proposal (rec null) is not "we can't see your lineup"
  if (state === "none" && rec && !rec.known && !notice) bits.push(`We can't see your submitted ${platform} lineup: compare it with the suggested starters below.`);
  return { known, proposal: !!rec, notice, platform, groups, loose, claims, watch, swaps, reseats, lockedRows, tossups, gain, lock, lockAt, focus, title, sub: bits.join(" ") || null, state };
}

/** The news lines already shown with a call (its details), so News does not repeat the same headline. */
export function callNewsKeys(d: MyWeek): Set<string> {
  const s = new Set<string>();
  const add = (l: ChangedLine) => s.add(newsKey(l));
  for (const a of [...(d.actions ?? []), ...(d.more_actions ?? [])]) [...(a.news ?? []), ...(a.news_more ?? [])].forEach(add);
  for (const r of d.review ?? []) [...(r.news ?? []), ...(r.news_more ?? [])].forEach(add);
  return s;
}
export function newsKey(l: ChangedLine): string {
  const id = (l as ChangedLine & { event_id?: number | string | null }).event_id;
  return id !== null && id !== undefined ? `e${id}` : `${l.gsis_id ?? l.player_name ?? ""}|${l.text}`;
}

export interface NewsGroup {
  key: string;
  player: string | null;
  gsis_id: string | null;
  lines: ChangedLine[];
}
/** News, grouped by player (repeated reports of one event once: the same event id or the same words), the lines shown
 * under a call left out; league-wide items last. */
export function newsGroups(lines: ChangedLine[], skip: Set<string>): NewsGroup[] {
  const seen = new Set<string>();
  const by = new Map<string, NewsGroup>();
  for (const l of lines) {
    const k = newsKey(l);
    const words = `${l.gsis_id ?? ""}|${l.text.trim().toLowerCase()}`;
    if (skip.has(k) || seen.has(k) || seen.has(words)) continue;
    seen.add(k);
    seen.add(words);
    const who = l.about === "league" || (!l.gsis_id && !l.player_name) ? "__league" : (l.gsis_id ?? l.player_name ?? "__league");
    const g = by.get(who) ?? { key: who, player: who === "__league" ? null : (l.player_name ?? null), gsis_id: who === "__league" ? null : l.gsis_id, lines: [] };
    g.lines.push(l);
    by.set(who, g);
  }
  const out = [...by.values()];
  return [...out.filter((g) => g.key !== "__league"), ...out.filter((g) => g.key === "__league")];
}

// ---------------------------------------------------------------------------------------------------------------- page state
export type WeekState = "offseason" | "bye" | "final" | "live" | "before" | "nomatch";

/** What the week is: no week (offseason), a bye / no opponent, the games final, under way, or before kickoff. */
export function weekStateOf(d: MyWeek, mu: Matchup | null): WeekState {
  const c: WeekContext | null = d.context ?? null;
  if (d.week === null || c?.phase === "offseason") return "offseason";
  if (c?.bye) return "bye";
  if (!mu) return "nomatch";
  return mu.state;
}
