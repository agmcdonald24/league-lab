// ISAF player profiles, revision 2 (docs/PLAYER_CARD.md; the build brief § 1–3): the Overview's shared top — identity,
// film, the roster decision and its forecast, one usage comparison, follow-ups — read from the card's typed facts
// (`decision`, `forecast`, `evidence`, `game`, `matchup_line`). Every helper here formats; none decides. When a fact is
// missing (an older API, no league) the fallbacks read what the card already carries and never say "Starts for you".
import { peek, paths, type CardEvidence, type CardEvidenceRow, type CardForecast, type League, type PlayerCard } from "./api";
import { headRange, nextGame, pts1 } from "./card";
import { isDynasty } from "./nav";
import { teamLabel, TEAMS } from "./theme";

/** The last word of a name ("Harrison Wallace III" → "Wallace", "Ollie Gordon II" → "Gordon"). */
export function lastName(name: string): string {
  const parts = name.trim().split(/\s+/).filter((p) => !/^(jr\.?|sr\.?|ii|iii|iv|v)$/i.test(p));
  return parts.length ? parts[parts.length - 1] : name;
}

/** The three forecast numbers: the API's `forecast`, else the card's own projection, range and points per game. */
export function forecastOf(d: PlayerCard): CardForecast {
  if (d.forecast) return d.forecast;
  const r = headRange(d);
  const ppg = (d.sections.value?.blocks ?? []).flatMap((b) => b.metrics ?? []).find((m) => m.label === "Points / game")?.value ?? null;
  const n = ppg === null ? NaN : Number(String(ppg).replace(/[^\d.-]/g, ""));
  return { proj: d.proj_points ?? null, p25: r.p25, p75: r.p75, pregame: !!d.locked, season_ppg: Number.isFinite(n) ? n : null, scoring: null };
}

/** "5–16": the middle 50 % as whole points (null when either end is unknown). */
export function rangeWords(f: Pick<CardForecast, "p25" | "p75">): string | null {
  if (f.p25 === null || f.p25 === undefined || f.p75 === null || f.p75 === undefined) return null;
  return `${Math.round(f.p25)}–${Math.round(f.p75)}`;
}

/** The tap-to-explain words for the middle 50 %. */
export function rangeHelp(f: Pick<CardForecast, "p25" | "p75">): string {
  const r = rangeWords(f);
  if (!r) return "";
  return `Half his weeks land in this range: in a quarter he scores under ${Math.round(f.p25!)}, in a quarter over ${Math.round(f.p75!)}. It is the middle of ISAF's modeled outcomes, not a promise.`;
}

/** The evidence table's column heads: "Earlier 8" and "Wks 10–11" (two consecutive weeks) or "Latest 2". */
export function evidenceHeads(e: CardEvidence): { earlier: string; recent: string } {
  const w = (e.weeks_recent ?? []).slice().sort((a, b) => a - b);
  const consecutive = w.length >= 2 && w.every((x, i) => i === 0 || x === w[i - 1] + 1);
  const recent = consecutive ? `Wks ${w[0]}–${w[w.length - 1]}` : w.length === 1 ? `Wk ${w[0]}` : e.games_recent === 2 ? "Latest two" : `Latest ${e.games_recent}`;
  return { earlier: `Earlier ${e.games_earlier}`, recent };
}

/** A usage value: one decimal per game; a share as a whole percent (0.74 and 74 both read "74%"); "—" for unknown. */
export function evidenceValue(r: CardEvidenceRow, v: number | null): string {
  if (v === null || v === undefined || Number.isNaN(v)) return "—";
  if (r.unit === "pct") return `${Math.round(Math.abs(v) <= 1 ? v * 100 : v)}%`;
  return pts1(v);
}

/** "the 19th" style ordinals for the matchup fallback. */
export function ordinal(n: number): string {
  const s = n % 100 >= 11 && n % 100 <= 13 ? "th" : ({ 1: "st", 2: "nd", 3: "rd" } as Record<number, string>)[n % 10] ?? "th";
  return `${n}${s}`;
}

/** His opponent's full city or team name ("Houston"), from the game, else the team table. */
export function opponentName(d: PlayerCard): string | null {
  if (d.game?.opponent_name) return d.game.opponent_name;
  const opp = d.game?.opponent ?? nextGame(d)?.opponent ?? null;
  if (!opp) return null;
  const full = TEAMS[opp]?.name ?? null;
  // two teams share New York and Los Angeles: say which one, as the API does ("New York (Giants)")
  return full ? full.replace(/^(New York|Los Angeles) (\S+)$/, "$1 ($2)").replace(/\s+[^\s()]+$/, "") : (teamLabel(opp) ?? opp);
}

/** The matchup line and its basis: the API's, else the matchup evidence's first sentence, else the schedule's rank. */
export function matchupOf(d: PlayerCard): { words: string; basis: string | null } | null {
  const m = d.matchup_line;
  if (typeof m === "string" && m) return { words: m, basis: null };
  if (m && typeof m === "object" && m.words) return { words: m.words, basis: m.basis ?? null };
  const ev = d.matchup_evidence?.sentences?.[0];
  if (ev) return { words: ev, basis: null };
  const g = nextGame(d);
  const name = opponentName(d);
  if (g?.rank && name) return { words: `${name} allows the ${ordinal(g.rank)}-most fantasy points to ${d.position}s.`, basis: null };
  return null;
}

/** "W11 · NYG" for a game clip. */
export function clipGameWords(f: { week?: number | null; opponent?: string | null }): string | null {
  if (f.week === null || f.week === undefined) return null;
  return [`W${f.week}`, f.opponent ? (teamLabel(f.opponent) ?? f.opponent) : null].filter(Boolean).join(" · ");
}

/** The fallback roster words without "Starts for you" (the projected lineup is not the submitted one). */
export function neutralRosterWords(words: string | null | undefined): string | null {
  if (!words) return null;
  return words
    .replace(/^Starts for you at (\S+) this week/, "ISAF's projected lineup has him at $1 this week")
    .replace(/^On your bench this week/, "Not in ISAF's projected lineup this week");
}

/** Two projections apart: the margin as the rounded numbers show it, with one more decimal when rounding hides it. */
export function marginWords(me: number | null, other: number | null, margin: number | null): { me: string; other: string; margin: string | null } {
  const shown = (v: number | null, digits: number) => (v === null || v === undefined ? "—" : digits === 1 ? pts1(v) : v.toFixed(digits));
  if (me === null || other === null) return { me: shown(me, 1), other: shown(other, 1), margin: margin === null ? null : pts1(Math.abs(margin)) };
  const m = margin ?? other - me;
  const consistent = Math.abs(Number(pts1(other)) - Number(pts1(me)) - Number(pts1(m))) < 1e-9;
  const d = consistent ? 1 : 2;
  return { me: shown(me, d), other: shown(other, d), margin: shown(Math.abs(m), d) };
}

/** A dynasty league: the card's `league_type` when the API sends it, else the league list's scoring label. */
export function cardIsDynasty(d: PlayerCard): boolean {
  if (d.league_type) return d.league_type === "dynasty";
  const house = peek<League[]>(paths.leagues());
  const l = Array.isArray(house) ? house.find((x) => x.league_id === d.league_id) : undefined;
  return isDynasty(null, l?.scoring_label ?? null);
}

/** The position rank in the dynasty words ("WR18"). */
export function dynastyRank(d: PlayerCard): string | null {
  const m = d.dynasty?.words?.match(/\b(QB|RB|WR|TE)\d+\b/);
  return m ? m[0] : null;
}

/** The kickoff or the game's state for the identity header: "Sun 1:00 PM ET", "Game started", "Final", "Bye". */
export function kickoffWords(d: PlayerCard): string | null {
  const g = d.game;
  if (g) {
    if (g.state === "bye") return "Bye";
    if (g.state === "live") return "Game started";
    if (g.state === "final") return "Final";
    if (g.kickoff_words) return g.kickoff_words;
  }
  const n = nextGame(d);
  if (d.locked) return "Game started";
  return n?.kickoff ?? null;
}

/** "at HOU" / "vs NYG" / "Bye". */
export function opponentWords(d: PlayerCard): string | null {
  if (d.game) return d.game.state === "bye" || !d.game.opponent ? "Bye" : `${d.game.home ? "vs" : "at"} ${teamLabel(d.game.opponent) ?? d.game.opponent}`;
  const n = nextGame(d);
  if (!n) return null;
  return n.opponent ? `${n.home ? "vs" : "at"} ${teamLabel(n.opponent) ?? n.opponent}` : "Bye";
}
