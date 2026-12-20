// rm1.0 (Build B, Run matchup): "Can my back find room on the ground this week, and how much of his role depends on
// that?" The types of the API's `run_matchup` object (api/league_lab_api/run_matchup.py; league_lab.run_matchup.build),
// the Player role, the two routes, and the words the screens share. Three labels never merge: "Fantasy points allowed
// to RBs" (defense vs position, the matchup tone), "Run matchup" (this) and "Player role". Research only: nothing here
// moves a projection, a range, a tone or a lineup (`in_projection` is always false).

export type RunCall = "room_to_run" | "tough_on_the_ground" | "mixed";
export type RunWindow = "last6" | "season";
export type UnitLean = "friendly" | "tough" | "split" | "middle";

export interface RunMetric {
  value: number | null; // num / den, unrounded (null: unknown — never 0)
  num: number | null;
  den: number | null;
  shrunk?: number | null; // toward the league with 50 carries (the two ranked indicators only)
  pct?: number | null; // runner-friendly percentile among the comparable units (1 = friendliest)
}
export interface RunUnit {
  team: string;
  side: "offense" | "defense";
  games: number;
  first_week: number | null;
  last_week: number | null;
  last_game_id: string | null;
  last_game_date: string | null;
  carries: number | null;
  covered_carries: number | null;
  pfr_carries: number | null;
  coverage: number | null; // covered carries / eligible carries
  games_missing_pbp: number;
  games_missing_pfr: number;
  pfr_carry_mismatch_player_games: number;
  qualified: boolean;
  reasons: string[];
  lean: UnitLean | null;
  comparable_teams: number;
  metrics: {
    ybc: RunMetric;
    stuff: RunMetric;
    success: RunMetric;
    short_yardage: RunMetric;
    inside_stuff: RunMetric;
    outside_stuff: RunMetric;
  };
  receiving_allowed?: {
    targets: number | null;
    receptions: number | null;
    yards: number | null;
    tds: number | null;
    receptions_per_game: number | null;
    yards_per_game: number | null;
    league_receptions_per_game: number | null;
    league_yards_per_game: number | null;
  };
}
export interface RunMatchup {
  label: string; // "Run matchup"
  version: string; // "rm1.0"
  call: RunCall | null;
  call_words: string | null;
  featured: boolean;
  status: "qualified" | "insufficient" | "unavailable";
  reasons: string[];
  season: number | null;
  target_week: number | null;
  game_id: string | null;
  offense: string;
  defense: string;
  window: RunWindow;
  window_words: string;
  cutoff: string | null;
  offense_unit: RunUnit;
  defense_unit: RunUnit;
  league: { ybc: RunMetric; stuff: RunMetric; success: RunMetric; short_yardage: RunMetric };
  facts: string[];
  conflicts: string[];
  words: string | null;
  source_dates: { pbp_loaded_at: string | null; pfr_loaded_at: string | null; pfr_last_week: number | null };
  rules: { words: string; min_games: number; min_carries: number; min_coverage: number; min_teams: number };
  not_ol_words: string;
  in_projection: false;
}
export interface PlayerRole {
  label: string; // "Player role"
  projected_carries: number | null;
  projected_targets: number | null;
  carries: number | null;
  team_carries: number | null;
  carry_share: number | null;
  games_with_carry: number | null;
  team_games: number | null;
  targets: number | null;
  short_yardage_carries: number | null;
  team_short_yardage_att: number | null;
  short_yardage_share: number | null;
  window: RunWindow | null;
  thin: boolean;
  words: string;
}
export interface RunPlayerAnswer {
  label: string;
  fpa_label: string; // "Fantasy points allowed to RBs"
  role_label: string; // "Player role"
  version: string;
  season: number;
  week: number | null;
  window: RunWindow;
  gsis_id: string;
  team?: string;
  run_matchup: RunMatchup | null;
  player_role: PlayerRole | null;
  fpa: { tone: string | null; tough_rank: number | null; n_ranked: number | null; words: string | null } | null;
  receiving_note: string | null;
  notice?: string;
  in_projection: false;
}
export interface RunWatchCard {
  gsis_id: string;
  player_name: string | null;
  team: string;
  starter: boolean;
  projected_carries: number | null;
  call: RunCall;
  call_words: string;
  words: string | null;
  window_words: string;
  cutoff: string | null;
  game_id: string | null;
  opponent: string;
  run_matchup: RunMatchup;
  player_role: PlayerRole;
}
export interface RunWatchAnswer {
  label: string; // "Matchup to watch"
  version: string;
  research_only: true;
  in_projection: false;
  card: RunWatchCard | null;
  notice?: string;
}

// the board's RB rows carry them (module augmentation: api.ts stays as it is)
declare module "./api" {
  interface MatchupContext {
    run_matchup?: RunMatchup | null;
  }
  interface BoardRow {
    player_role?: PlayerRole | null;
    run_receiving_note?: string | null;
  }
  interface MatchupBoard {
    run_window?: RunWindow | null;
    run_label?: string;
    fpa_label?: string;
    role_label?: string;
    run_version?: string;
    run_available?: boolean;
    roster?: "mine" | "all";
  }
}

export const RUN_WINDOWS: { key: RunWindow; label: string }[] = [
  { key: "last6", label: "Last six games" },
  { key: "season", label: "Season to date" },
];
export const RUN_LABEL = "Run matchup";
export const FPA_LABEL = "Fantasy points allowed to RBs";
export const ROLE_LABEL = "Player role";
export const RESEARCH_ONLY = "Research only";

export const runPath = (league: string, gsis: string, window: RunWindow = "last6") =>
  `/api/matchups/run?${new URLSearchParams({ league, gsis_id: gsis, ...(window !== "last6" ? { window } : {}) }).toString()}`;
export const runWatchPath = (league: string, team: number | null) =>
  team === null ? null : `/api/matchups/run-watch?${new URLSearchParams({ league, team: String(team) }).toString()}`;

/** "Room to run" · "Tough on the ground" · "Mixed" · "Not enough data" · "Unavailable" */
export function callWords(m: RunMatchup | null | undefined): string {
  if (!m) return "Unavailable";
  if (m.call_words) return m.call_words;
  return m.status === "unavailable" ? "Unavailable" : "Not enough data";
}
/** The chip's colour family: runner-friendly is the good state, tough the bad one, the rest neutral. */
export function callTone(m: RunMatchup | null | undefined): "favorable" | "difficult" | "neutral" | null {
  if (!m?.call) return null;
  return m.call === "room_to_run" ? "favorable" : m.call === "tough_on_the_ground" ? "difficult" : "neutral";
}
export const ybc = (v: number | null | undefined) => (v === null || v === undefined || Number.isNaN(v) ? "—" : v.toFixed(2));
export const rate = (v: number | null | undefined) => (v === null || v === undefined || Number.isNaN(v) ? "—" : `${(v * 100).toFixed(0)}%`);
/** "12 of 88" — the sample beside a rate (unknown: "no sample") */
export const sample = (m: RunMetric | null | undefined) =>
  !m || m.den === null || m.den === undefined ? "no sample" : `${Math.round(m.num ?? 0)} of ${Math.round(m.den)}`;
/** "top third for runners" / "bottom third" / "middle third" from a runner-friendly percentile */
export function thirdWords(p: number | null | undefined): string | null {
  if (p === null || p === undefined) return null;
  return p >= 2 / 3 ? "runner-friendly top third" : p <= 1 / 3 ? "bottom third for runners" : "middle third";
}
/** "Weeks 8–14 · cutoff Thu 8:15 PM ET" */
export function windowLine(m: RunMatchup): string {
  const o = m.offense_unit;
  const span = o.first_week != null && o.last_week != null ? `weeks ${o.first_week}–${o.last_week}` : "no games yet";
  const cut = m.cutoff
    ? new Date(m.cutoff).toLocaleString("en-US", { weekday: "short", hour: "numeric", minute: "2-digit", timeZone: "America/New_York" })
    : null;
  return `${m.window_words} · offense ${span}${cut ? ` · data before ${cut} ET` : ""}`;
}
