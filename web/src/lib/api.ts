// The read-only API (api/league_lab_api/main.py). Same origin: the API serves this app.
// Answers are kept in memory for five minutes, so Back and a second tap render at once.
import { trackTradeEvaluate } from "./analytics"; // ---- INF-1: Google Analytics

export interface Metric {
  label: string;
  value: string | null;
  delta: string | null;
  trend?: "up" | "down" | "off" | null;
  help: string | null;
}

export interface Block {
  kind: string; // markdown | caption | unavailable | metrics | info | warning
  text?: string;
  metrics?: Metric[];
}

export interface League {
  league_id: string;
  league_name: string;
  season: number;
  scoring_label: string | null;
  is_reference_league: boolean;
}

/** GET /api/leagues?username= (Wave F contract): the user's leagues this season. */
export interface SleeperUser {
  user_id: string;
  username: string;
  display_name: string | null;
  avatar: string | null;
}

export interface UserLeague {
  league_id: string;
  name: string;
  season: number;
  total_rosters: number | null;
  scoring_label: string | null;
  roster_id: number | null; // the user's own team in that league; null = no team (a commissioner-only league)
  team_name: string | null;
  status: string | null;
  in_database: boolean;
}

export interface UserLeagues {
  user: SleeperUser;
  season: number;
  leagues: UserLeague[];
}

export interface Roster {
  roster_id: number;
  team_name: string;
  manager_name: string | null;
}

export interface LineupRow {
  role: "starter" | "bench" | "unplayable";
  slot: string;
  player_name: string | null;
  gsis_id: string | null;
  position: string | null;
  value: number | null;
  margin: number | null;
  flag: string;
  // ---- IA-1: the slot list's headshot and team (the player card unit's small size on every row)
  headshot_url?: string | null;
  team?: string | null;
  // ---- end IA-1
}

export interface DecisionCard {
  slot: string;
  slot_label: string;
  gsis_id: string | null;
  player_name: string;
  value: number | null;
  alt_gsis_id: string | null;
  alt_name: string | null;
  alt_value: number | null;
  margin: number | null;
  verdict: string;
  how: string;
  why?: string | null; // ---- IA-1: the reason sentence (also the card's second block)
  // ---- IB-0: the call's status (Change needed / Already set / Close call; null when Sleeper's lineup is unknown),
  // its strength, and who of the two Sleeper starts right now
  status?: "change" | "set" | "close" | null;
  strength?: "clear" | "lean" | "coin flip" | null;
  in_sleeper_lineup?: { player: boolean; alt: boolean } | null;
  // ---- end IB-0
  // ---- JW-1: where the other player would actually play (FLEX when an RB slides into RB2 and he takes FLEX), and the
  // slide in words; alt_slot_label / chain_words are null when he takes the card's own slot
  alt_slot?: string | null;
  alt_slot_label?: string | null;
  chain_words?: string | null;
  blocks: Block[];
}

// ---- IB-0: one availability truth - the roster context's summary that Waivers and Team carry (My Week: `availability`)
export interface RosterContextSummary {
  league_id: string;
  roster_id: number;
  week: number;
  lineup_value: number | null;
  changed: boolean;
  changes: string[];
  checked_at: string | null;
  as_of_build: string | null;
}
// ---- end IB-0

export interface Mover {
  gsis_id: string | null;
  player_name: string;
  position: string;
  tags: string | null;
  momentum: number | null;
}

/** The week's opponent (Wave F contract); today's database path still sends the team name as a string. */
export interface Opponent {
  roster_id: number | null;
  team_name: string;
  manager: string | null;
  lineup_value: number | null;
  changes?: string[]; // ---- IB-0: his lineup through the same overlay (who moved and why)
  also?: Opponent[]; // ---- I-C: a double header's other opponent(s) (MFL leagues can play twice in a week)
}

export interface MyWeek {
  league_id: string;
  league_name: string;
  season: number;
  scoring_label: string | null;
  roster_id: number;
  team_name: string;
  manager_name: string | null;
  week: number | null;
  record: { wins: number; losses: number; standing: number } | null;
  opponent: Opponent | string | null;
  source?: "database" | "sleeper";
  summary: string;
  league_line: string;
  lineup_value?: number | null;
  cards: DecisionCard[];
  notice: string | null;
  lineup: LineupRow[];
  lineup_full: LineupRow[];
  howto: string | null;
  movers: Mover[];
}

export interface Section {
  title: string;
  blocks: Block[];
}

// ---- IX-2 (Wave I-X): who he is, and his usage by game situation (the card's answer, every league kind)
export interface PlayerBio {
  height?: string;
  weight?: string;
  age?: string;
  experience?: string;
  college?: string;
  draft?: string;
  words: string;
}
export interface SituationGroup {
  key: "trailing" | "close" | "leading";
  label: string;
  means: string;
  plays: number;
  too_few: boolean;
  targets: number;
  carries: number;
  target_share: number | null;
  carry_share: number | null;
  words: string;
}
export interface Situations {
  season: number;
  groups: SituationGroup[];
  how: string;
}
// ---- end IX-2
export interface PlayerCard {
  bio?: PlayerBio | null; // ---- IX-2
  roster_line?: { kind: string; words: string } | null; // ---- IZ-3: what he means for this roster (no league: none)
  reasons?: { key: "role" | "matchup" | "form"; words: string }[]; // ---- IZ-3: at most three
  expected_line?: {
    kind: "receiver" | "back";
    words: string;
    targets: number;
    carries: number;
    expected: number;
    actual: number;
    games: number;
  } | null; // ---- JB-4: points over expected, one sentence (Usage)
  situations?: Situations | null; // ---- IX-2
  gsis_id: string;
  player_name: string;
  position: string;
  team: string | null;
  header: string;
  league_id: string;
  league_name: string;
  season: number;
  week: number | null;
  rostered_by_roster_id: number | null;
  is_free_agent: boolean;
  injury_status: string | null;
  locked: boolean;
  proj_points: number | null;
  sections: Partial<Record<SectionKey, Section>>;
  howto: string;
  /** Wave F: rest of season (numbers; the sentence is in the Projection section, or `line` when the API sends it) */
  ros?: Ros | null;
  /** Wave F: sections the API could not build for this league (omitted, said in one line) */
  missing?: string[];
}

export type SectionKey =
  | "usage"
  | "projection"
  | "availability"
  | "value"
  | "signals"
  | "role"; // ---- IL-1: + role

export interface Ros {
  points: number | null;
  games: number | null;
  p10: number | null;
  p90: number | null;
  pos_rank: number | null;
  playoff_points: number | null;
  from_week: number | null;
  last_week: number | null;
  line?: string | null; // requested of F3: ros.card_line(), the Streamlit card's sentence
}

/** GET /api/ros?league=&position=&limit= (Wave F contract) */
export interface RosPlayer {
  gsis_id: string | null;
  player_name: string;
  position: string;
  team: string | null;
  ros_points: number | null;
  ros_games: number | null;
  playoff_points: number | null;
  p10: number | null;
  p90: number | null;
  pos_rank: number | null;
  rank?: number | null; // the overall rank on position=ALL, if the API sends it (else the list order)
  rostered_by_roster_id: number | null;
  rostered_by_team: string | null;
}

export interface RosList {
  league_id: string;
  from_week: number | null;
  lines_note?: string | null; // the betting-line caveat (QA, Wave F)
  last_week: number | null;
  players: RosPlayer[];
  positions?: string[]; // requested of F3: the positions this league starts (K / DEF only when it has them)
}

/** One row of analytics.mart_projection_record (GET /api/record) */
export interface RecordRow {
  scope?: string;
  week: number | null;
  position: string;
  status: string | null;
  n_both?: number | null;
  n_players?: number | null;
  ours_spearman?: number | null;
  sleeper_spearman?: number | null;
  ours_mae?: number | null;
  sleeper_mae?: number | null;
  pairs_listed?: number | null;
  pairs_n?: number | null;
  pairs_ours_right?: number | null;
  pairs_sleeper_right?: number | null;
  pairs_both_right?: number | null;
  pairs_disagree?: number | null;
  pairs_ours_right_disagree?: number | null;
  league_name?: string | null;
}

export interface RecordAnswer {
  available?: boolean;
  why?: string;
  league_id?: string;
  from_week?: number | null;
  weeks?: RecordRow[];
  summary?: RecordRow | null;
}

// ---- V-1 (Wave I-G): the decision record (GET /api/record `decisions`; INTERFACES.md § V-1): per scored week the
// league's sums over its teams — what they started, what our lineups (recorded before the first kickoff) would have
// scored, the best lineups in hindsight — the season (= the sum of the weeks), the close calls graded by the outcome
// (the coin-flip line, the calibration table) and the lineups whose starter's injury report changed after our build
export interface RecordDecisionWeek {
  week: number;
  record_source: "kickoff" | "reconstructed" | "mixed";
  rosters: number;
  submitted: number;
  app: number;
  optimum: number;
  regret: number;
  edge: number;
  news_rosters: number;
}
export interface RecordDecisions {
  available: boolean;
  season?: number;
  why?: string;
  weeks?: RecordDecisionWeek[];
  season_totals?: {
    weeks: number;
    roster_weeks: number;
    submitted: number;
    app: number;
    optimum: number;
    regret: number;
    edge: number;
    market?: number | null;
    market_weeks?: number[];
  } | null; // V-2: market
  calls?: {
    n: number;
    won: number | null;
    expected: number | null;
    brier: number | null;
    coin_flips: { n: number; won: number | null; expected: number | null };
    table: {
      bin: number;
      n: number;
      p_lo: number;
      p_hi: number;
      predicted: number;
      observed: number;
    }[];
  };
  news?: {
    roster_weeks: number;
    edge: number | null;
    regret: number | null;
    source?: "events" | "report" | "mixed";
  }; // V-2: source
  sentences?: {
    edge: string | null;
    calls: string | null;
    news: string | null;
    market?: string | null;
  }; // V-2: market
  reconstructed_weeks?: number[];
  note?: string | null;
}
export interface RecordAnswer {
  decisions?: RecordDecisions;
}
// ---- end V-1

// ---- V-2 (Wave I-H): the decision record, personal and live (GET /api/record?league=&team= `decisions`; INTERFACES.md
// § V-2): Sleeper's projections as a lineup (`market`), where the news flag came from (`news_source`: the event store
// or the injury report), an MFL league's record (`platform: "mfl"`), and one team's view (`team`)
export interface RecordDecisionWeek {
  market?: number | null;
  news_source?: "events" | "report" | "mixed";
}
export interface RecordTeamCall {
  call_rank: number;
  slot: string | null;
  player_name: string | null;
  alt_player_name: string | null;
  p_win: number | null;
  is_coin_flip: boolean | null;
  starter_points: number | null;
  alt_points: number | null;
  outcome: number | null;
  words: string;
}
export interface RecordTeamWeek {
  week: number;
  record_source: "kickoff" | "reconstructed";
  submitted: number;
  app: number;
  optimum: number;
  market: number | null;
  edge: number;
  regret: number;
  market_edge: number | null;
  n_changed: number | null;
  news: boolean;
  news_source: "events" | "report";
  calls: RecordTeamCall[];
}
export interface RecordTeam {
  roster_id: number;
  team_name: string | null;
  available: boolean;
  why?: string;
  weeks: RecordTeamWeek[];
  season_totals: {
    weeks: number;
    submitted: number;
    app: number;
    optimum: number;
    edge: number;
    regret: number;
    market: number | null;
    market_weeks: number[];
    market_edge: number | null;
  } | null;
  calls: {
    n: number;
    won: number | null;
    expected: number | null;
    brier: number | null;
    coin_flips: { n: number; won: number | null; expected: number | null };
  } | null;
  news: { weeks: number[]; edge: number | null } | null;
  sentences: {
    season: string | null;
    market: string | null;
    calls: string | null;
    news: string | null;
  };
}
export interface RecordDecisions {
  platform?: "mfl";
  team?: RecordTeam | null;
}
export const recordTeamPath = (league: string, team: number) =>
  `/api/record?league=${encodeURIComponent(league)}&team=${team}`;
// ---- end V-2

export interface Hit {
  gsis_id: string;
  player_name: string;
  position: string;
  nfl_team: string | null;
  rostered_by_team: string | null;
  is_free_agent: boolean;
  label: string;
}

export interface Status {
  freshness: string;
  warning: string | null;
}

export class Unauthorized extends Error {}

export class ApiError extends Error {
  status: number;
  body: unknown; // ---- IE-0: the error's JSON (a trade's `unavailable` assets), when there is one
  constructor(status: number, message: string, body: unknown = null) {
    super(message);
    this.status = status;
    this.body = body;
  }
}

declare global {
  interface Window {
    // started by the inline script in index.html before this bundle loads (the first screen's data)
    __llPrefetch?: { url: string; res: Promise<Response> };
  }
}

function takePrefetch(path: string): Promise<Response> | undefined {
  const pre = typeof window !== "undefined" ? window.__llPrefetch : undefined;
  if (!pre || pre.url !== path) return undefined;
  window.__llPrefetch = undefined;
  return pre.res;
}

const TTL_MS = 5 * 60_000;
const cache = new Map<string, { at: number; data: unknown }>();
const inflight = new Map<string, Promise<unknown>>();

/** The cached answer for a path, if fresh (lets a page render synchronously on Back). */
export function peek<T>(path: string): T | undefined {
  const hit = cache.get(path);
  return hit && Date.now() - hit.at < TTL_MS ? (hit.data as T) : undefined;
}

export async function get<T>(path: string): Promise<T> {
  const hit = peek<T>(path);
  if (hit !== undefined) return hit;
  const running = inflight.get(path);
  if (running) return running as Promise<T>;
  const p = (async () => {
    const res = await (takePrefetch(path) ??
      fetch(path, {
        credentials: "same-origin",
        headers: { Accept: "application/json" },
      }));
    if (res.status === 401) throw new Unauthorized("sign in");
    if (!res.ok) {
      let detail = res.statusText;
      let body: unknown = null; // ---- IM-3: the error's JSON rides on the ApiError (`code`: needs_league, rate_limited)
      try {
        body = await res.json();
        const b = body as { error?: string; detail?: string };
        detail = b.error ?? b.detail ?? detail;
      } catch {
        /* not JSON */
      }
      throw new ApiError(res.status, detail, body);
    }
    const data = (await res.json()) as T;
    cache.set(path, { at: Date.now(), data });
    return data;
  })();
  inflight.set(path, p);
  try {
    return await p;
  } finally {
    inflight.delete(path);
  }
}

export function clearCache(): void {
  cache.clear();
}

export async function session(): Promise<{
  gate: boolean;
  signed_in: boolean;
}> {
  const res = await fetch("/api/session", { credentials: "same-origin" });
  return res.json();
}

export async function login(password: string): Promise<boolean> {
  const res = await fetch("/api/login", {
    method: "POST",
    credentials: "same-origin",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ password }),
  });
  return res.ok;
}

export const paths = {
  leagues: () => "/api/leagues",
  rosters: (league: string) =>
    `/api/leagues/${encodeURIComponent(league)}/rosters`,
  myWeek: (league: string, team: number) =>
    `/api/my-week?league=${encodeURIComponent(league)}&team=${team}`,
  player: (gsis: string, league: string, team: number | null) =>
    `/api/player/${encodeURIComponent(gsis)}?league=${encodeURIComponent(league)}${team != null ? `&team=${team}` : ""}`,
  search: (league: string, q: string) =>
    `/api/search?league=${encodeURIComponent(league)}&q=${encodeURIComponent(q)}`,
  status: () => "/api/status",
  userLeagues: (username: string) =>
    `/api/leagues?username=${encodeURIComponent(username)}`,
  ros: (league: string, position: string, limit = 50) =>
    `/api/ros?league=${encodeURIComponent(league)}&position=${encodeURIComponent(position)}&limit=${limit}`,
  record: (league: string) =>
    `/api/record?league=${encodeURIComponent(league)}`,
};

// ---- G3 (Wave G): the research screens' shapes. G1's answers reach them through lib/shapes.ts (the one mapping layer);
// the fixtures (web/fixtures/*_<league>.json) are G1's saved answers (make_research_fixtures.py)

/** The player fields every research row carries (joined from dim_player). */
export interface PlayerHead {
  gsis_id: string;
  player_name: string;
  position: string;
  team: string | null;
  headshot_url: string | null;
}

export interface Owned {
  rostered_by_roster_id: number | null;
  rostered_by_team: string | null;
}

export interface RoleAlert {
  direction: "up" | "down";
  kind: string;
  direction_label: string | null;
  label: string | null; // app/lib/signals.kind_label: "Filling in", "Bigger role" …
  change_text: string | null;
  cause_text: string | null;
  games_held: number | null;
}

/** GET /api/trends?league=&view=over|under|all&position=&limit= — mart_player_trend_tags + actual vs expected */
export interface TrendRow extends PlayerHead, Owned {
  games: number | null;
  latest_week: number | null;
  tags: string | null;
  momentum: number | null;
  opportunity_trend: string | null;
  n_up: number | null;
  n_down: number | null;
  target_share_l3: number | null;
  target_share_change: number | null;
  snap_share_l3: number | null;
  snap_share_change: number | null;
  carry_share_change: number | null;
  expected_points_l3: number | null;
  expected_points_change: number | null;
  points_l3: number | null;
  points_change: number | null;
  games_with_expected: number | null;
  league_games?: number | null; // every game he played (the games `ppg` is over)
  ppg: number | null; // points per game, this league's scoring
  // the next three are over the same games (games_with_expected): actual_per_game = xppg + gap
  actual_per_game: number | null;
  xppg: number | null; // expected points per game (what his work is usually worth)
  gap: number | null; // actual_per_game − xppg
  direction: "over" | "under" | "even";
  role_alert: RoleAlert | null;
  // ---- IA-1: the work per game (last 3 games and the season), snaps over the last 3, the reason in a sentence
  targets_pg_l3?: number | null;
  targets_pg?: number | null;
  carries_pg_l3?: number | null;
  carries_pg?: number | null;
  snap_pct_l3?: number | null;
  rz_targets?: number | null;
  rz_carries?: number | null;
  tds?: number | null;
  why?: string | null; // "Getting the targets of a 10.5-point player, scoring 3.6: no touchdowns on 4 red-zone targets."
  cause?: string | null;
  // ---- end IA-1
}

export interface Trends {
  league_id: string;
  league_name?: string | null;
  season: number;
  league_season?: number | null; // the season the league is in: `week` belongs to it
  week: number | null;
  players: TrendRow[];
}

/** GET /api/matchups/defense?league=&team= — mart_defense_vs_position_current per team × position */
export interface DefenseCell {
  defense: string;
  position: string;
  games: number | null;
  points_allowed_pg: number | null;
  rank: number | null; // 1 = gives up the most to the position (the matchup you want)
  points_allowed_pg_l4: number | null;
  rank_l4: number | null;
  trend: "up" | "down" | "steady" | null;
}

export interface Starter extends PlayerHead {
  opponent: string | null;
  is_home: boolean | null;
  slot: string | null;
}

export interface DefenseMatrix {
  league_id: string;
  season: number;
  week: number | null;
  weeks_used: number | null;
  positions: string[];
  teams: DefenseCell[];
  starters?: Starter[]; // with team=: your starters this week and the defense each faces (added to G1 at integration)
}

/** GET /api/matchups/cb?league=&team= — mart_cb_matchups (+ mart_cb_rankings, the projection) for your receivers */
export interface CbMatchup extends PlayerHead, Owned {
  opponent: string | null;
  is_home: boolean | null;
  call_status: string | null; // called | too few targets | tight end | no depth chart yet
  call_strength: string | null; // clear | lean
  alignment_lean: string | null;
  located_targets: number | null;
  left_share: number | null;
  middle_share: number | null;
  right_share: number | null;
  side_share: number | null;
  other_side_share: number | null;
  likely_cover_gsis_id: string | null;
  likely_cover_name: string | null;
  likely_cover_slot: string | null;
  cover_rank: number | null;
  cover_label: string | null; // shutdown | solid | target
  other_cover_name: string | null;
  other_cover_slot: string | null;
  cb_n_ranked: number | null;
  shadow_flag: boolean | null;
  games_vs_cover: number | null;
  targets_vs_cover: number | null;
  receptions_vs_cover: number | null;
  yards_vs_cover: number | null;
  tds_vs_cover: number | null;
  line: string; // app/lib/matchups.cb_line (markdown)
  lean: string | null; // app/lib/matchups.lean_text
  proj_points: number | null;
  p25: number | null;
  p75: number | null;
  is_starter: boolean;
}

export interface CbMatchups {
  league_id: string;
  season: number;
  week: number | null;
  matchups: CbMatchup[];
}

/** GET /api/players?league=&season=&limit= — mart_player_season + points in this league's scoring */
export interface SeasonRow extends PlayerHead, Owned {
  games_played: number | null;
  points: number | null;
  points_per_game: number | null;
  targets: number | null;
  target_share: number | null;
  receptions: number | null;
  receiving_yards: number | null;
  receiving_tds: number | null;
  carries: number | null;
  carry_share: number | null;
  rushing_yards: number | null;
  rushing_tds: number | null;
  attempts: number | null;
  passing_yards: number | null;
  passing_tds: number | null;
  passing_interceptions: number | null;
  avg_offense_snap_pct: number | null;
  adot: number | null;
  first_read_target_share: number | null;
  route_participation: number | null;
}

export interface Players {
  league_id: string;
  season: number;
  total: number;
  players: SeasonRow[];
}

/** GET /api/receivers?league=&season= — mart_player_season usage + mart_player_recent_form, with the yardsticks */
export interface ReceiverRow extends PlayerHead, Owned {
  games_played: number | null;
  ppg: number | null;
  target_share: number | null;
  targets_per_game: number | null;
  air_yards_share: number | null;
  adot: number | null;
  first_read_target_share: number | null;
  route_participation: number | null;
  tprr_proxy: number | null;
  yprr_proxy: number | null;
  avg_offense_snap_pct: number | null;
  target_share_l3: number | null;
  target_share_l5: number | null;
  snap_pct_l3: number | null;
  route_participation_l3: number | null;
  first_read_share_l3: number | null;
}

export type Yardstick = Partial<
  Record<keyof ReceiverRow | "ppg", number | null>
>;

export interface Receivers {
  league_id: string;
  season: number;
  through_week: number | null;
  yardsticks: Record<string, Yardstick>; // WR / TE: the top 12's averages (WORDS.md "yardstick")
  receivers: ReceiverRow[];
}

/** GET /api/compare?league=&a=&b= — the same keys on both sides */
export interface CompareSide extends PlayerHead, Owned {
  week: number | null;
  proj_points: number | null;
  p10: number | null;
  p25: number | null;
  p75: number | null;
  p90: number | null;
  opponent: string | null;
  opp_rank: number | null;
  injury_status: string | null;
  season_stats: {
    games_played: number | null;
    ppg: number | null;
    xppg: number | null;
    targets_per_game: number | null;
    carries_per_game: number | null;
    receiving_yards_pg: number | null;
    rushing_yards_pg: number | null;
    passing_yards_pg: number | null;
    tds_pg: number | null;
  };
  form: {
    games_l3: number | null;
    ppg_l3: number | null;
    target_share_l3: number | null;
    carry_share_l3: number | null;
    snap_pct_l3: number | null;
  };
  usage: {
    target_share: number | null;
    carry_share: number | null;
    snap_pct: number | null;
    route_participation: number | null;
    first_read_target_share: number | null;
    air_yards_share: number | null;
  };
  ros: {
    points: number | null;
    games: number | null;
    p10: number | null;
    p90: number | null;
    pos_rank: number | null;
    playoff_points: number | null;
  } | null;
  next4: {
    week: number;
    opponent: string | null;
    is_home: boolean | null;
    opp_rank: number | null;
  }[];
}

export interface Compare {
  a: CompareSide;
  b: CompareSide;
}

/** GET /api/player/{gsis}/games?league=&season= — fct_player_game, points in this league's scoring */
export interface GameRow {
  season: number;
  week: number;
  opponent: string | null;
  is_home: boolean | null;
  played: boolean | null;
  offense_snap_pct: number | null;
  targets: number | null;
  receptions: number | null;
  receiving_yards: number | null;
  receiving_tds: number | null;
  carries: number | null;
  rushing_yards: number | null;
  rushing_tds: number | null;
  attempts: number | null;
  passing_yards: number | null;
  passing_tds: number | null;
  passing_interceptions: number | null;
  points: number | null;
  expected_points: number | null;
}

export interface Games {
  games: GameRow[];
}

const q = encodeURIComponent;
export const researchPaths = {
  trends: (league: string) =>
    `/api/trends?league=${q(league)}&view=all&limit=200&metrics=none&min_games=2`,
  defense: (league: string, team: number | null) =>
    `/api/matchups/defense?league=${q(league)}${team != null ? `&team=${team}` : ""}`,
  cb: (league: string, team: number) =>
    `/api/matchups/cb?league=${q(league)}&team=${team}`,
  players: (league: string) =>
    `/api/players?league=${q(league)}&sort=points&dir=desc&limit=500`,
  receivers: (league: string) => `/api/receivers?league=${q(league)}&limit=150`,
  compare: (league: string, a: string, b: string) =>
    `/api/compare?league=${q(league)}&a=${q(a)}&b=${q(b)}`,
  games: (gsis: string, league: string, season: number) =>
    `/api/player/${q(gsis)}/games?league=${q(league)}&season=${season}`,
};

/** Wave G: the contract adds the picture to the player card (dim_player.headshot_url; null = a silhouette). */
export interface PlayerCard {
  headshot_url?: string | null;
}

// ---- G4: the decision screens (Wave G, plan G4) on G2's routes: /api/waivers, /api/trades/evaluate,
// /api/trades/partners, /api/team, /api/league. The shapes are G2's (dev/G2 `api/league_lab_api/decisions.py`; the
// fixtures are its saved answers): rows carry the marts' column names, player objects carry headshot_url / team /
// position, and the pages' sentences come as `words`. Fields marked "requested" are asked of G2 (the fixtures add them).

/** A player on a decision screen (G2's `_player`). */
export interface DPlayer {
  sleeper_id: string | null;
  gsis_id: string | null;
  player_name: string | null;
  position: string | null;
  team: string | null;
  headshot_url: string | null;
}

export interface WaiverAdd extends DPlayer {
  projection: number | null;
  value_source: string | null;
  p10: number | null;
  p25: number | null;
  p75: number | null;
  p90: number | null;
  report_status: string | null;
  reason: string | null;
  games_played: number | null;
  is_no_evidence: boolean | null;
  ros_points: number | null;
  ros_rank_pos: number | null;
  season_points_left: number | null;
}

export interface WaiverDrop extends DPlayer {
  projection: number | null;
  is_starter: boolean | null;
  horizon_loss: number | null;
  season_points_left: number | null;
  ros_points: number | null;
  // ---- IB-0: he starts this week by the roster's context (the overlay), and where; never "would not start" then
  starts_this_week?: boolean;
  slot_this_week?: string | null;
  // ---- end IB-0
}

/** One row of mart_waiver_moves (or the on-demand sweep), nested: the free agent, the drop, the gains, the card's words. */
export interface WaiverMove {
  move_rank: number | null;
  add_rank: number | null;
  list_kind: "start_now" | "cover" | "nothing";
  is_best_drop: boolean | null;
  add: WaiverAdd;
  drop: WaiverDrop | null;
  weekly_gain: number;
  horizon_gain: number;
  week_gains: (number | null)[] | null;
  add_horizon_gain: number | null;
  lineup_before: number | null;
  lineup_after: number | null;
  add_slot: string | null;
  fills_empty_slot: boolean | null;
  displaced:
    | (DPlayer & { projection: number | null; slot: string | null })
    | null;
  open_roster_spots: number | null;
  words: {
    headline: string;
    lines: string[];
    why: string | null;
    source?: string;
  };
}

export interface FreeAgent extends DPlayer {
  projection: number | null;
  p10: number | null;
  p25: number | null;
  p75: number | null;
  p90: number | null;
  injury_status: string | null;
  games_played: number | null;
  ros_points: number | null;
  ros_rank_pos: number | null;
  game_started?: boolean; // his game this week has kicked off: the projection cannot help this week's lineup
  ppg_std?: number | null;
  expected_per_game?: number | null;
  diff_per_game?: number | null;
  target_share_l3?: number | null;
  snap_pct_l3?: number | null;
}

export interface Waivers {
  league_id: string;
  source: "database" | "sleeper";
  roster_id: number;
  team_name?: string | null;
  position: string;
  week: number | null;
  horizon_last_week?: number | null;
  lineup_value?: number | null;
  weakest: {
    slot: string;
    player: DPlayer;
    value: number | null;
    margin: number | null;
    replacement_name: string | null;
    replacement_value: number | null;
  } | null;
  roster_context?: RosterContextSummary; // ---- IB-0
  moves: WaiverMove[];
  total_moves: number;
  cards: {
    title: string;
    add_sleeper_id: string;
    drop_sleeper_id: string | null;
    move_rank: number | null;
    move: WaiverMove;
  }[];
  notice: string | null; // markdown: "Nothing beats what you have." …
  free_agents: FreeAgent[];
  as_of?: string | null;
  inputs_current?: boolean | null;
  on_current_lineup?: boolean | null;
  positions?: string[]; // requested: the positions the league starts (the free-agent tabs)
}

/** A player in a trade (G2's TradeContext.player). */
export interface TradePlayer extends DPlayer {
  sleeper_id: string;
  this_week: number | null;
  cannot_play: string | null;
  market_price: number | null;
  season_points: number | null;
  roster_id: number | null;
  goes_to?: string;
}

export interface LineupState {
  this_week: number;
  horizon: number;
  bench: number | null;
  by_week: number[];
}

export interface TradeSide {
  roster_id: number;
  team_name: string;
  gain_week: number;
  gain_horizon: number;
  cuts: {
    player: TradePlayer;
    horizon_loss: number;
    season_points: number | null;
  }[];
  opened: number;
  limit: number;
}

export interface TradeEval {
  league_id: string;
  source: "database" | "sleeper";
  roster_id: number;
  partner: number;
  partner_team: string;
  week: number;
  weeks: number[];
  span: string; // "weeks 4–7"
  give: TradePlayer[];
  get: TradePlayer[];
  before: { mine: LineupState; theirs: LineupState };
  after: { mine: LineupState; theirs: LineupState };
  fit: {
    this_week: { mine: number; theirs: number };
    next_4: { mine: number; theirs: number };
    words: string;
  };
  market: {
    give: number | null;
    get: number | null;
    unknown: string[];
    replacement: Record<
      string,
      { season_points: number; player_name: string | null }
    >;
    words: string;
    players: TradePlayer[];
  };
  dynasty?: DynastyTrade | null; // ---- DY-4: the dynasty market's price of each side (DynastyProcess), beside the verdict, never in it
  verdict: string;
  headline: string; // markdown: "**You give …; you get ….** <verdict>"
  ros: {
    give: number | null;
    get: number | null;
    window: string | null;
    words: string | null;
  } | null;
  ranks?: { words: string | null } | null;
  size_words: string | null;
  sides: { mine: TradeSide; theirs: TradeSide };
  lineups: Record<
    "mine" | "theirs",
    {
      slots: {
        slot: string;
        player_name: string | null;
        gsis_id: string | null;
        value: number | null;
        change: number | null;
      }[];
      notes: string[];
      closest_call: string | null;
    }
  >;
}

export interface PartnerRow {
  partner: number;
  partner_team: string;
  shape: string;
  kind?: string;
  is_best: boolean;
  give: TradePlayer[];
  get: TradePlayer[];
  you_gain_week: number;
  you_gain_horizon: number;
  they_gain_week: number;
  they_gain_horizon: number;
  price_out: number | null;
  price_in: number | null;
}

export interface Partners {
  league_id: string;
  roster_id: number;
  want: string | null;
  week: number;
  span: string;
  partners: PartnerRow[];
  no_trade_with: string[];
  words: { headline: string | null };
}

/** Team Hub: mart_league_roster_value / _rankings / _slot_strength / _horizon for one roster (+ every roster's values). */
export interface TeamRosterRow extends DPlayer {
  role: "starter" | "bench" | "unplayable" | "empty";
  slot: string | null;
  slot_type: string | null;
  bench_rank: number | null;
  value: number | null;
  value_source: string | null;
  margin: number | null;
  is_locked: boolean | null;
  report_status: string | null;
  reason: string | null;
  acquired: string | null;
  acquired_how: string | null;
}

export interface TeamSlot {
  slot_type: string;
  slots: number;
  empty_slots: number | null;
  top:
    | (DPlayer & {
        slot: string | null;
        value: number | null;
        is_locked: boolean | null;
      })
    | null;
  starter_strength: number | null;
  replacement_name: string | null;
  replacement_value: number | null;
  league?: {
    avg: number | null;
    best: number | null;
    rank: number | null;
    n: number;
  }; // requested
}

export interface TeamRank {
  value: number;
  league_rank: number;
  n_rosters: number;
  horizon: string;
  rank_label: string;
}

/** The league's rules that frame a trade (api decisions.league_rules): on the team hub and the trade card. */
export interface LeagueRules {
  trade_deadline: number | null; // the last week trades go through; null = unknown or none
  league_type: string | null;
  platform: "sleeper" | "mfl";
  this_week?: number | null; // on the card: the week the deadline is compared with
}
export interface Team {
  league_id: string;
  source: "database" | "sleeper";
  roster_id: number;
  team_name: string;
  manager_name: string | null;
  week: number;
  notice?: string | null; // nothing ahead (the league's final is played): `week` and `value` are then null
  rules?: LeagueRules | null; // absent on answers recorded before December 2026
  roster_context?: RosterContextSummary; // ---- IB-0
  value: {
    week: number;
    season?: number | null; // the NFL season the values are for (PR 1: Team Film opens on it)
    horizon_weeks: number;
    week_label: string;
    horizon_label: string;
    lineup_value: number;
    bench_value: number;
    horizon_value: number;
    empty_slots: string | null;
    n_unvalued: number | null;
    n_locked: number | null;
    n_questionable: number | null;
    weakest_slot: string | null;
    weakest_margin: number | null;
    weakest_player_name: string | null;
    weakest_gsis_id: string | null;
    weakest_position: string | null;
    weakest_value: number | null;
    weakest_replacement_name: string | null;
    weakest_replacement_value: number | null;
    worst_week: number | null;
    worst_week_value: number | null;
  };
  ranks: Partial<
    Record<"lineup_value" | "horizon_value" | "bench_value", TeamRank>
  >;
  league: {
    roster_id: number;
    team_name: string;
    is_me: boolean;
    lineup_value: number;
    horizon_value: number;
    bench_value: number;
    lineup_value_rank: number;
  }[];
  slot_strength: TeamSlot[];
  roster: TeamRosterRow[];
  weekly: {
    week: number;
    lineup_value: number | null;
    bench_value: number | null;
    league?: {
      median: number | null;
      best: number | null;
      rank: number | null;
      n: number;
    };
  }[];
  season: {
    wins: number;
    losses: number;
    standing: number | null;
    all_play_win_pct?: number | null;
    luck_wins?: number | null;
    avg_bench_points_left?: number | null;
  } | null;
  words: { lineup: string[]; horizon: string[] } | null;
}

export interface StandingRow {
  standing: number;
  roster_id: number;
  team_name: string;
  manager_name: string | null;
  wins: number;
  losses: number;
  ties: number | null;
  points_for: number | null;
  points_against: number | null;
}

export interface AllPlayRow {
  roster_id: number;
  team_name: string;
  wins: number;
  losses: number;
  all_play_wins: number;
  all_play_losses: number;
  all_play_win_pct: number | null;
  expected_wins: number | null;
  luck_wins: number | null;
}

export interface TransactionRow {
  created_at: string;
  week: number | null;
  transaction_id: string;
  transaction_type: string; // waiver / free_agent / trade / commissioner
  status: string;
  action: string; // add / drop
  roster_id: number | null;
  team_name: string | null;
  sleeper_player_id: string | null;
  gsis_id: string | null;
  player_name: string | null;
  position: string | null;
  team: string | null;
  headshot_url: string | null;
  waiver_bid: number | null;
}

export interface DraftPick {
  pick_no: number;
  round: number;
  draft_slot: number | null;
  roster_id: number | null;
  team_name: string | null;
  gsis_id: string | null;
  player_name: string | null;
  position: string | null;
  drafted_team: string | null;
  headshot_url?: string | null;
  is_keeper: boolean | null;
  position_rank_by_pick: number | null;
  position_rank_by_points: number | null;
}

export interface LeagueView {
  league_id: string;
  source: "database" | "sleeper";
  season: number;
  weeks_scored: number;
  standings: StandingRow[];
  all_play: AllPlayRow[];
  all_play_week: {
    week: number;
    roster_id: number;
    team_name: string;
    points: number;
    result: string | null;
    week_points_rank: number;
  }[];
  profiles:
    | {
        roster_id: number;
        team_name: string;
        total_bench_points_left: number | null;
      }[]
    | null; // null: not on demand
  transactions: TransactionRow[];
  transactions_total?: number;
  draft: DraftPick[] | null;
  not_on_demand?: string | null;
  words: { headline: string | null } | null;
}

const encG4 = encodeURIComponent;
export const decisionPaths = {
  waivers: (league: string, team: number, position = "ALL") =>
    `/api/waivers?league=${encG4(league)}&team=${team}&position=${encG4(position)}`,
  team: (league: string, team: number) =>
    `/api/team?league=${encG4(league)}&team=${team}`,
  league: (league: string, team: number | null) =>
    `/api/league?league=${encG4(league)}${team != null ? `&team=${team}` : ""}`,
  // "any position" is no `want` at all (G2 answers 400 to want=ALL)
  partners: (league: string, team: number, want = "ALL") =>
    `/api/trades/partners?league=${encG4(league)}&team=${team}${want === "ALL" ? "" : `&want=${encG4(want)}`}`,
  evaluate: () => "/api/trades/evaluate",
};

/** POST /api/trades/evaluate (not cached: a package is evaluated once per tap). */
export async function postEvaluate(body: {
  league: string;
  team: number;
  partner: number;
  give: string[];
  get: string[];
}): Promise<TradeEval> {
  trackTradeEvaluate(body); // ---- INF-1: GA `trade_evaluate` (the partner's number, the package's size; no names)
  const res = await fetch(decisionPaths.evaluate(), {
    method: "POST",
    credentials: "same-origin",
    headers: { "Content-Type": "application/json", Accept: "application/json" },
    body: JSON.stringify(body),
  });
  if (res.status === 401) throw new Unauthorized("sign in");
  if (!res.ok) {
    let detail = res.statusText;
    let body: unknown = null;
    try {
      const b = await res.json();
      body = b;
      detail = b.error ?? b.detail ?? detail;
    } catch {
      /* not JSON */
    }
    throw new ApiError(res.status, detail, body); // ---- IE-0: the body carries `unavailable`
  }
  return (await res.json()) as TradeEval;
}

// ---- H1 (Wave H): the upside stash and buy low / sell high on /api/waivers; GET /api/about ---------------------------
/** One upside stash (mart_waiver_upside; on demand: the NFL-wide alert with its what-if priced in the league's scoring). */
export interface UpsideStash {
  rank: number | null;
  add: DPlayer;
  drop: DPlayer | null;
  base_value: number | null;
  scenario_value: number | null;
  points_gain: number | null;
  holds_weekly_gain: number | null; // null on demand (worked out each night for the house leagues)
  holds_horizon_gain: number | null;
  holds_slot: string | null;
  change_text: string | null;
  cause_text: string | null;
  since_week: number | null;
  games_held: number | null;
  kind: string | null;
  headline: string;
  lines: string[];
}

/** One row of the Trade Finder's buy-low / sell-high lists (roster_value.trade_candidates). */
export interface TradeListRow {
  player: DPlayer;
  roster_id: number | null; // buy low: his owner; sell high: the roster that gains most
  team_name: string | null;
  ppg: number | null;
  xppg: number | null;
  diff_per_game: number | null;
  gain_week: number | null;
  gain_horizon: number | null;
  loss_week: number | null;
  loss_horizon: number | null;
  fit_week: number | null;
  fit_horizon: number | null;
}

// declaration merging: the H1 fields of GET /api/waivers
export interface Waivers {
  upside?: {
    title: string;
    stashes: UpsideStash[];
    why: string | null;
    howto: string[];
    source?: string;
  };
  trade_lists?: {
    buy_low: TradeListRow[];
    sell_high: TradeListRow[];
    best_buy_by_position?: Record<string, TradeListRow>;
    buy_line?: string;
    sell_line?: string;
    weeks?: string;
    howto?: string[];
    why?: string | null;
  };
}

export interface ImportanceFeature {
  rank: number;
  feature_label: string;
  importance: number | null;
}

export interface GradeNumbers {
  spearman: number | null;
  mae: number | null;
  coverage_80: number | null;
}

/** GET /api/about: the model, what it leans on most (mart_projection_importance), its grades (drift + backtest). */
export interface AboutAnswer {
  league_id: string;
  league_name: string;
  source: "database" | "sleeper";
  why?: string;
  rankings_howto?: string; // ---- IA-3 (PO merge): "How to read the rankings", the same text as /api/ros howto_rankings
  model: {
    answer: string;
    sections: { key: string; title: string; text: string }[];
  };
  importance: {
    model_version: string | null;
    eval_season: number;
    fit_seasons: string | null;
    scored_in: string | null;
    how_measured: string;
    unit: string;
    positions: {
      position: string;
      baseline_mae: number | null;
      top: string;
      lead: string;
      features: ImportanceFeature[];
    }[];
  } | null;
  grades: {
    scored_in: string | null;
    season: number | null;
    weeks: string | null;
    backtest_seasons: string | null;
    answer: string;
    howto: string[];
    positions: {
      position: string;
      season: GradeNumbers & { weeks_scored: number };
      backtest: GradeNumbers;
      by_season: (GradeNumbers & { season: number; weeks: number })[];
    }[];
  } | null;
}

export const aboutPath = (league: string) =>
  `/api/about?league=${encodeURIComponent(league)}`;
// ---- end H1

// ---- IA-2 (Wave I-A): the trade calculator's window and interest dial, the partner finder's sanity bound, buy low /
// sell high on Trades (GET /api/trades/lists; no longer on /api/waivers). Additive: declaration merging + new helpers.
export type TradeWindow = "week" | "next4" | "ros" | "playoffs";

/** The dial: the other manager's interest 0–100 by our numbers over the window, the label, your gain. */
export interface Interest {
  score: number;
  label: EffectLabel; // IE-1: the effect on their starters (was "No deal" | "Maybe" | "Likely" | "Hard to say no")
  their_gain: number;
  you: number | null;
  caption: string; // "by our numbers over weeks 4–7"
}

export interface TradeEval {
  window?: TradeWindow;
  window_label?: string;
  window_why?: string;
  interest?: Interest;
  sanity?: string | null; // why the partner finder would not suggest this package (the market, rest of season), or null
  // fit.next_4 is the window's gain (its name before IA-2; fit.window on the API carries the same numbers)
}

export interface PartnerRow {
  interest?: Interest;
}

export interface Partners {
  window?: TradeWindow;
  window_label?: string;
  window_why?: string;
  weeks?: number[];
  rejected?: {
    partner_team: string;
    give: string[];
    get: string[];
    why: string;
  }[];
  rejected_count?: number;
  sanity?: {
    ros_gap_share: number;
    market_share: number;
    ros_players: number;
    market_players: number;
    market_note: string | null;
    rule?: "season_value";
    value_players?: number;
    words?: string;
  }; // ---- IG-1: rule (a) on season value, said in words
}

/** GET /api/trades/lists: buy low / sell high (Wave H's lists, moved from /api/waivers). */
export type TradeLists = NonNullable<Waivers["trade_lists"]> & {
  league_id: string;
  roster_id: number;
  position: string;
};

export const tradePaths = {
  partners: (
    league: string,
    team: number,
    want = "ALL",
    window: TradeWindow = "next4",
  ) =>
    decisionPaths.partners(league, team, want) +
    (window === "next4" ? "" : `&window=${window}`),
  lists: (league: string, team: number) =>
    `/api/trades/lists?league=${encodeURIComponent(league)}&team=${team}`,
};

/** POST /api/trades/evaluate over a window (next4, the default, is not sent: the body stays the G4 one). */
export function evaluateIn(
  body: {
    league: string;
    team: number;
    partner: number;
    give: string[];
    get: string[];
  },
  window: TradeWindow,
): Promise<TradeEval> {
  return postEvaluate(
    window === "next4" ? body : ({ ...body, window } as typeof body),
  );
}
// ---- end IA-2

// ---- IA-3 (Wave I-A): the rankings' pieces, "why this number", the market line (GET /api/ros, /api/player, /api/my-week)
/** One piece of a projection: the stat, what it is worth in this league's scoring, said in words. */
export interface WhyPiece {
  stat: string; // "receptions" … or "rest" (bonuses / rounding: what a per-unit price cannot show)
  label: string;
  value: number | null;
  each: number | null; // points per unit in this league's scoring
  points: number;
  words: string; // "5.5 catches × 0.5 = +2.7"
}
/** The stat line × the league's scoring = the points (per game over the window on /api/ros, this week on the card). */
export interface Why {
  per: "game" | "week";
  points: number;
  pieces: WhyPiece[];
  sentence: string; // "8.9 targets → 5.5 catches → 96 yards → 0.48 TDs → 15.4 points per game × 12 games = 185"
  games: number | null;
  total: number | null;
}
export interface Market {
  market_points: number | null; // Sleeper's projection for the week, in this league's scoring
  ours: number | null;
  ratio: number | null;
  week: number | null;
  words: string | null; // "Sleeper has him at 16.2." + the gap in words when ours is under 70% / over 140% of it
  why: string | null; // why there is no market number
  far: boolean;
}
export interface LeansOn {
  features: string[];
  words: string; // About's sentence: "For WRs the model leans most on **…**. Next: *…* · *…*."
  scored_in: string | null;
}
export interface RosPlayer {
  player_key?: string | null; // a defense's Sleeper id (gsis_id null)
  headshot_url?: string | null;
  bye_weeks?: number[];
  ros_points_per_game?: number | null;
  per_game?: Record<string, number | null>; // the table's columns for his position (per game, projected)
  why?: Why | null;
  market_points?: number | null; // this week's
  week_points?: number | null; // this week's projection (ours), the market's comparison
  market_words?: string | null; // "Sleeper has him at 16.2." + the gap in words when far
}
export interface RosList {
  piece_columns?: Record<string, string[]>;
  leans_on?: Record<string, LeansOn>;
  market_week?: number | null;
  market_note?: string;
  howto_rankings?: string;
}
export interface LineupRow {
  market_points?: number | null; // Sleeper's number for the week (null where the market has none)
}
export interface PlayerCard {
  why?: Why | null;
  market?: Market | null;
  leans_on?: LeansOn | null;
}
// ---- end IA-3

// ---- IB-3 (Wave I-B): matchup meaning first (GET /api/matchups/defense, /api/matchups/cb): the tone, one rank
// direction (1 = the toughest for the offense), the rank in words, a cornerback call's certainty
export interface DefenseCell {
  n_ranked?: number | null; // defenses ranked at the position
  tough_rank?: number | null; // 1 = gives up the fewest (the toughest for the offense)
  tough_rank_l4?: number | null;
  tone?: "favorable" | "neutral" | "difficult" | null;
  rank_words?: string | null; // "gives up the 2nd-most points to running backs"
}
export interface DefenseMatrix {
  rank_note?: string;
}
export interface NamedCorner {
  name: string | null;
  slot: string | null; // LCB | RCB | NB
  side: string; // "left corner"
  rank: number | null; // 1 = the hardest to throw on
  label: string | null; // shutdown | solid | target (the mart's)
  words: string; // "the 17th-hardest of 74 starting corners to throw on" / "unranked: too few snaps to rank"
  tone: "favorable" | "neutral" | "difficult" | null;
}
export interface CbMatchup {
  tone?: "favorable" | "neutral" | "difficult" | null;
  certainty?: "likely" | "unclear" | "no call" | null;
  certainty_words?: string | null; // "likely: 47% of his targets go to that side, 29% to the other"
  cover_rank_words?: string | null;
  named_corners?: NamedCorner[];
  history?: string | null; // "11 catches for 137 yards on 11 targets with Turner on the field (2023–25)."
}
// ---- end IB-3

// ---- IB-3 (Wave I-B): "Value to my lineup" (GET /api/ros?view=lineup&team=&who=)
export interface RosPlayer {
  lineup_points?: number | null; // what he adds to (yours: what you lose without him in) your best lineup, the weeks left
  lineup_weeks?: number | null; // the weeks he starts (or would) for you
  lineup_kind?: "mine" | "fa" | "others" | null;
  lineup_why?: string | null; // "Your QB2 only plays in week 7: 16 points over your next-best there."
  lineup_rank?: number | null;
}
export interface RosList {
  view?: "points" | "lineup" | "outlook" | "upgrades" | "projections"; // ---- II-4: the three named Season views
  team?: number;
  who?: string;
  window?: {
    first: number | null;
    last: number | null;
    weeks: number;
    span: string | null;
  };
  lineup_note?: string;
}
// ---- end IB-3

// ---- IB-2 (Wave I-B): Waivers short — GET /api/waivers' `top3` (the three strongest moves, one reason each), the views
// (Help now · Bye coverage · Stashes · All available; one answer carries them all: the chips switch without a request),
// and on every move whose drop starts this week or next: `drop_starts` + `keep_alternative` (the best claim that keeps
// him, or the line that none does). Additive: declaration merging.
export type WaiverView = "help" | "bye" | "stash" | "all";

/** One claim as the screen shows it: the move, one reason (a fact: the role, the bye, the slot), the claim's cost. */
export interface WaiverCard {
  move: WaiverMove;
  reason: string;
  cost: string;
  gain: number | null; // the lineup gain over the horizon (gain_label: "weeks 4–7")
  gain_label: string;
  this_week: number | null;
  week_gain?: number | null; // Bye coverage: the gain in the bye week (week_gain_label: "week 5")
  week_gain_label?: string;
}

export interface WaiverViews {
  help: { label: string; line: string | null; moves: WaiverCard[] };
  bye: {
    label: string;
    line: string | null;
    week: number | null;
    on_bye: string[];
    empty_slots: string[];
    moves: WaiverCard[];
  };
  stash: { label: string; count: number };
  all: { label: string; count: number };
}

export interface WaiverMove {
  drop_starts?: { weeks: number[]; slot: string | null; text: string } | null;
  keep_alternative?: {
    move: {
      add: DPlayer;
      drop: (DPlayer & { player_name: string | null }) | null;
      weekly_gain: number | null;
      horizon_gain: number | null;
    } | null;
    line: string;
  } | null;
}

export interface Waivers {
  top3?: WaiverCard[];
  views?: WaiverViews;
  default_view?: WaiverView;
}
// ---- end IB-2

// ---- IC-4 (Wave I-D): the team units and the double header, finished (INTERFACES.md § IC-4). Additive: declaration
// merging. A unit's rest-of-season row (`unit`, the player its weeks are priced from); the Team Hub names a unit with
// its team (`short_name` "Bengals QB", the badge); the League screen's matchups (each game once; both games of a
// double header) and each team-week's games.
export interface RosPlayer {
  unit?: boolean;
  priced_from?: { gsis_id: string | null; player_name: string | null } | null;
  priced_from_words?: string | null; // "Priced from Joe Burrow's line (the team's starting QB each week)"
}
export interface DPlayer {
  unit?: boolean;
  short_name?: string | null;
}
export interface TeamSlot {
  replacement_short?: string | null;
}
export interface MatchupSide {
  roster_id: number;
  team_name: string | null;
  points: number | null; // null before the games
  result: "W" | "L" | "T" | null;
  live?: number | null; // ---- IL-2: this week's score so far (the platform's live points; MFL's live scoring); null before any
}
export interface WeekMatchups {
  week: number;
  played: boolean;
  double_header: boolean;
  games: {
    matchup_id: number;
    a: MatchupSide;
    b: MatchupSide;
    mine: boolean;
  }[];
}
export interface LeagueView {
  matchups?: WeekMatchups[]; // this week's (not played yet) and the last scored week's
}
// ---- end IC-4

// ---- N1 (Wave I-D): the news line on the card — ESPN's latest headlines for him (api/league_lab_api/news.py): at most
// 3, newest first, none older than 14 days; [] when there is none or the feed is off / out. Only the headline is sent.
export interface NewsItem {
  headline: string;
  date: string; // ISO UTC, ESPN's `published` (PlayerWire: the brief's `published_at`)
  source: string; // "RotoWire via ESPN" | "ESPN" | "<publisher> via PlayerWire"
  url: string; // https, an espn.com page (the story, or his ESPN player page); PlayerWire: the brief's first evidence link
  // ---- N2: PlayerWire's hand-reviewed briefs come first (api/league_lab_api/playerwire.py); ESPN fills the rest
  kind?: "playerwire" | "espn";
  summary?: string | null; // PlayerWire only: the brief's news text
  verification?: "official" | "reported" | "corroborated" | "disputed" | null; // PlayerWire only
  related?: boolean; // PlayerWire only: he is named in the brief, not its subject
}
export interface PlayerCard {
  news?: NewsItem[];
}
// ---- end N1

// ---- IE-0 (Wave I-E): the trade calculator's asset keys (INTERFACES.md § IE-0). A key is opaque ("mfl:0682" like
// "12490"); POST /api/trades/evaluate answers 400 with every asset it cannot analyse named — never a silent drop.
export interface UnavailableAsset {
  key: string;
  side: "give" | "get";
  name: string | null;
  why: string; // "not on Big Mac Attack's roster", "not a player League Lab knows in this league", …
}
/** The `unavailable` list of a 400 from the evaluate call, or [] for any other error. */
export function unavailableOf(e: unknown): UnavailableAsset[] {
  if (!(e instanceof ApiError) || e.status !== 400) return [];
  const b = e.body as { unavailable?: UnavailableAsset[] } | null;
  return Array.isArray(b?.unavailable) ? b.unavailable : [];
}
// ---- end IE-0

// ---- IE-2 (Wave I-E): the trade explained through the starting lineup (POST /api/trades/evaluate, decisions.trade_story):
// who enters your starters and who leaves — by membership, a starter who only changes slot number is in neither list —,
// the required cut, the backup coverage, the other side in the same words, the window named and the comparison with
// standing pat / the best free agent for the same need. `lineups.<side>` gains the starters who left (`out`), the slot
// moves (`reshuffled`, detail only) and the total; a slot row's `change` is the player's own (null: he only moved slot).
export interface StarterMove {
  player: TradePlayer;
  slot: string; // "WR/TE", "team QB" (the league's words, unnumbered)
  value: number; // this week's projected points
  how?: "trade" | "bench";
  why?: "traded" | "cut" | "to the bench";
}
export interface TradeLineupX {
  slots: {
    slot: string;
    player_name: string | null;
    gsis_id: string | null;
    value: number | null;
    change: number | null;
    status?: "new" | "in" | null;
  }[];
  notes: string[];
  closest_call: string | null;
  out?: {
    slot: string;
    player_name: string;
    gsis_id: string | null;
    value: number;
    change: number;
    why: string;
  }[];
  reshuffled?: string[];
  total?: { before: number; after: number; change: number };
}
export interface TradeEval {
  starters_in?: StarterMove[];
  starters_out?: StarterMove[];
  cut?: { player: TradePlayer; season_points: number | null; words: string }[];
  effect_words?: string;
  lineup_words?: string;
  backup_words?: string | null;
  their_change?: {
    gain_week: number;
    gain_window: number;
    starters_in: StarterMove[];
    starters_out: StarterMove[];
    effect_words: string;
    lineup_words: string;
  };
  window_words?: string;
  hold_words?: string;
  hold?: { hold: string; waiver: string | null; waiver_gain: number | null };
  how?: {
    fit: string | null;
    market: string | null;
    ros: string | null;
    size: string | null;
    ranks: string | null;
  };
}
// ---- end IE-2

// ---- IE-1 (Wave I-E, the casual-user review): My Week's actions (at most three, the most urgent first; INTERFACES.md
// § IE-1), the cards' keys and tiebreaker, Waivers' this-week-first card fields and `home_action`, the dial as the effect
// on their starters, the Finder's cheaper package. Additive: declaration merging.
export type EffectLabel =
  | "Makes their lineup weaker"
  | "About even"
  | "Improves their lineup"
  | "Improves it a lot";
export type ActionKind = "change" | "close" | "move";
export interface ActionPlayer {
  key: string | null;
  name: string;
  link?: string;
}
export interface WeekAction {
  kind: ActionKind;
  urgency: 1 | 2 | 3;
  slots: (string | null)[];
  slot_label: string;
  action: string; // markdown: the action in one sentence (layer 1)
  reason: string; // why, who moves, what could change it (layer 2)
  start: ActionPlayer[];
  sit: ActionPlayer[];
  submitted: boolean | null; // the suggested starters are already in the submitted lineup (null: unknown)
  submitted_words: string | null;
  lock: { kickoff: string; words: string } | null; // "before Sun 1:00 PM ET"
  cards: number[]; // indexes into MyWeek.cards: the analysis behind "Why?" (layer 3)
  gain: number | null;
  href: string | null; // "/waivers" for a claim
  drop?: ActionPlayer | null; // a claim's drop
}
export interface MyWeek {
  actions?: WeekAction[];
  set_line?: string | null;
  next_lock?: { kickoff: string; words: string; players: string[] } | null;
  edit_link?: { label: string; url: string; platform: string } | null;
  nothing_submitted?: string;
  platform_name?: string;
}
export interface DecisionCard {
  key?: string | null;
  alt_key?: string | null;
  tiebreak?: { kind: string; pick: string; side: "me" | "alt" } | null;
  action?: number | null;
}
export interface WaiverCard {
  lead?: string; // "Bears defense instead of Jaguars: about 2 more starter points this week"
  total_words?: string | null; // "+12.4 over weeks 4–7 in total"
  alternative_to?: string | null; // an earlier card that takes the same spot this week
  guide?: string | null; // IX-5: a kicker or defense, judged on this week only ("Kickers and defenses are judged on …")
}
export interface Waivers {
  answer?: string | null;
  not_additive?: string;
  home_action?: WeekAction | null;
}
export interface Interest {
  title?: string; // "Effect on their starters"
  need?: string | null; // "fills their empty RB2"
}
export interface PartnerRow {
  optional?: {
    sleeper_id: string;
    player_name: string;
    season_points: number | null;
    words: string;
  } | null;
  cheaper_than?: { give: string[]; words: string } | null;
}
// ---- end IE-1

// ---- IF-1 (Wave I-F): the drop's cost in pieces, the net gain, one alternative drop and why; "no worthwhile move";
// stashes stay a watchlist (INTERFACES.md § IF-1). Additive: declaration merging.
export interface DropCost {
  lineup_loss: number | null;
  depth_lost: number | null;
  future_starts: number | null;
  future_start_weeks: number | null;
  season_value: number | null;
  season_points: number | null;
  replacement_points: number | null;
  upside: number | null;
  cost: number | null;
  piece:
    | "lineup_loss"
    | "season_value"
    | "future_starts"
    | "depth_lost"
    | "upside"
    | null;
  is_incumbent?: boolean | null;
}

export interface WaiverMove {
  drop_cost?: DropCost | null;
  net_weekly_gain?: number | null;
  net_horizon_gain?: number | null;
  is_worthwhile?: boolean | null;
  drop_why?: string | null;
  alternative_drop?: {
    player: DPlayer;
    cost: number | null;
    piece: string | null;
    net_horizon_gain: number | null;
    words: string | null;
  } | null;
}

export interface Waivers {
  no_worthwhile_move?: {
    words: string;
    best_net_week: number;
    best_net_horizon: number;
    add: string | null;
    drop: string | null;
  } | null;
}

export interface UpsideStash {
  stash_action?: "claim" | "watch";
  watch_words?: string | null;
  drop_cost?: (Partial<DropCost> & { cost: number | null }) | null;
}
// ---- end IF-1

// ---- IF-3 (Wave I-F, the decision-quality review § Priority 1): the matchup evidence object (research.matchup_evidence)
// on /api/compare (`a` / `b`), the player card (`matchup_evidence`) and /api/matchups/cb rows (receivers only). Three
// parts kept apart — the history, what changed in the defense's corners, the implication — plus the forecast's treatment
// ("contextual only; not in the forecast": the projection has no opponent-personnel input) and the two sentences.
export interface EvidencePerson {
  gsis_id: string;
  name: string;
}
export interface MatchupEvidence {
  gsis_id: string;
  player_name: string;
  position: string;
  season: number;
  week: number;
  opponent: string;
  opponent_name: string;
  is_home: boolean | null;
  history: {
    rank_most: number | null; // 1 = gives up the most
    tough_rank: number | null; // 1 = gives up the fewest
    n: number | null;
    words: string | null; // "gives up the 2nd-fewest points to receivers"
    games: number | null;
    period: string | null; // "2026, weeks 1–3"
    points_allowed_pg: number | null;
    scoring: string;
    adjusted: boolean;
    adjusted_words: string;
    adjusted_rank: {
      rank_most: number | null;
      n: number | null;
      words: string | null;
      scoring: string;
    } | null;
  };
  changed: {
    kind: "changed" | "same" | "unknown" | "not_checked";
    depth_chart_at: string | null;
    regulars: (EvidencePerson & {
      share: number;
      coverage_snaps: number;
      games: number;
    })[];
    listed: (EvidencePerson & { slot: string })[];
    missing: (EvidencePerson & {
      status: string | null;
      code: string | null;
      source: string | null;
      as_of: string | null;
      date_words?: string | null;
      note: string | null;
      reason: "status" | "depth chart";
    })[];
    expected: (EvidencePerson & {
      slot: string;
      replaces: string | null;
      is_new: boolean;
      rank: number | null;
      rank_words?: string;
    })[];
    words: string | null;
  };
  implication: {
    kind: "less_representative" | "stands" | "unknown" | "unchecked";
    words: string;
  };
  forecast_treatment: {
    kind: "contextual";
    words: string;
    detail: string;
    features: string[];
  };
  matchup_uncertain: boolean;
  caveat: string | null;
  sentences: string[];
  defense_out?: DefenseOut | null; // ---- UH-2
}
// ---- UH-2: who is missing from the defense a quarterback or pass catcher faces and what happened in games like it
// (league_lab.defense_out, do1.0). null = nothing to say or not known yet; the counts are ops.gx_team_week's.
export interface DefenseOut {
  method: string;
  starters_out: number;
  corners_out: number;
  situations: ("corner" | "top_corner" | "top_rusher" | "many")[];
  missing: { gsis_id: string; name: string | null; role: string | null; starter: boolean }[];
  effect: { situation: string; n: number; points: number; lo: number; hi: number; clear: boolean; seasons: string };
  who_words: string;
  history_words: string;
  treatment_words: string;
  detail: string;
  built_at: string | null;
}
// ---- end UH-2
export interface CompareSide {
  matchup_evidence?: MatchupEvidence | null;
}
export interface Compare {
  verdict?: string;
}
export interface PlayerCard {
  matchup_evidence?: MatchupEvidence | null;
}
export interface CbMatchup {
  matchup_evidence?: MatchupEvidence | null;
}
// ---- end IF-3

// ---- IF-2 (Wave I-F, the decision-quality review § Priority 3): trades compete with the simpler alternatives — the
// ladder (standing pat, the best legal waiver move, the trade) over the same weeks; each trade's starter points beyond
// the best alternative; the week strip for both sides; the value concepts named and kept apart. Additive.
export interface TradeAlternative {
  kind: "waiver" | "stand_pat";
  player: {
    sleeper_id: string;
    gsis_id: string | null;
    player_name: string;
    position: string | null;
  } | null;
  drop: {
    sleeper_id: string;
    gsis_id: string | null;
    player_name: string;
    position: string | null;
  } | null;
  open_spot: boolean;
  gain_week: number;
  gain_window: number; // net of the drop's cost when IF-1's move is the source
  by_week: number[];
  weeks: number[];
  span: string;
  words: string; // "the Atlanta Falcons defense claim gives +12.8 over weeks 4–7 for an open spot"
  source: string;
}
export interface WeekStrip {
  weeks: number[];
  mine: number[]; // your starter points gained per week
  theirs: number[];
}
export interface VersusAlternative {
  beyond_alternative?: number; // your starter points over the window minus the best alternative's
  beats_alternative?: boolean;
  alternative_words?: string;
  other_objective?: {
    kind: "this_week" | "season_value" | "depth";
    words: string;
  } | null;
  strip?: WeekStrip;
}
export interface ValueConcept {
  label: string;
  words: string | null;
  fairness?: boolean;
}
export interface PartnerRow extends VersusAlternative {
  rank?: number;
  demoted?: boolean;
}
export interface Partners {
  best_alternative?: TradeAlternative;
  alternatives?: TradeAlternative[];
  ordering?: { key: string; words: string };
}
export interface TradeEval extends VersusAlternative {
  alternative?: TradeAlternative;
  values?: {
    projected_points: ValueConcept;
    starter_points: ValueConcept & { mine: number; theirs: number };
    depth: ValueConcept & {
      mine: { before: number | null; after: number | null };
      theirs: { before: number | null; after: number | null };
    };
    season_value: ValueConcept & {
      give: number | null;
      get: number | null;
      unknown: string[];
    };
    ros_points: ValueConcept & {
      give: number | null;
      get: number | null;
      window: string | null;
    };
  };
}
// ---- end IF-2

// ---- IF-4 (Wave I-F, the decision-quality review § Priority 4): My Week's "Decisions worth reviewing" (a close call the
// submitted lineup already follows: "No clear upgrade") and "What changed" (INTERFACES.md § IF-4). Additive.
export interface ReviewPlayer {
  key: string;
  name: string;
  link: string;
  gsis_id: string | null;
  value: number | null;
}
export interface ReviewLine {
  kind: "no_clear_upgrade";
  slot: string | null;
  slot_label: string;
  start: ReviewPlayer; // the one the submitted lineup starts (ours when unknown)
  other: ReviewPlayer;
  margin: number | null;
  strength: string;
  matchup_uncertain: boolean;
  words: string; // markdown: "Williams or Tuten at FLEX: a coin flip, 0.2 points apart; your lineup has Tuten — no clear upgrade."
  submitted: boolean | null;
  compare: { a: string; b: string } | null;
  cards: number[];
}
export interface ChangedLine {
  kind: "status" | "news";
  gsis_id: string | null;
  player_name?: string | null;
  text: string;
  source: string | null;
  at: string | null;
  url: string | null;
  about?: "player" | "league";
}
export interface MyWeek {
  review?: ReviewLine[];
  changed?: { lines: ChangedLine[]; empty: string };
}
export interface DecisionCard {
  matchup_uncertain?: boolean;
}
export interface NewsItem {
  about?: "player" | "league"; // the item about him first; "league" = an article-level headline (labelled)
}
export interface Status {
  updated_at?: string | null; // the newest load of the data the screens read (ISO UTC)
}
export interface ScheduleRow {
  week: number;
  opponent: string | null; // null = bye
  is_home: boolean | null;
  opp_rank: number | null; // 1 = gives up the most to his position
  proj: number | null; // the rest-of-season board's number for that week (null = none: unknown, not 0)
}
export interface LineupRow {
  margin_vs?: string | null; // the bench player who would come in for him
  margin_words?: string; // "over Lloyd" / "no eligible reserve: the slot would be empty" / "" (no margin)
}
export interface PlayerCard {
  schedule?: ScheduleRow[];
  games_played?: number | null;
}
// ---- end IF-4

// ---- M4 (Wave I-G): how the record's weeks were priced (GET /api/record `pricing`; INTERFACES.md § M4): `flat` = a
// bonus counted only when the projected line reaches it, `ev` = at its odds; `sentence` is About's one line (null when
// every week is flat and so is now — a league without a bonus to price)
export interface RecordPricing {
  now: "flat" | "ev";
  by_week: Record<string, "flat" | "ev" | "mixed">;
  sentence: string | null;
}
export interface RecordAnswer {
  pricing?: RecordPricing;
}
export interface RecordRow {
  pricing?: "flat" | "ev" | "mixed" | null;
}
// ---- end M4

// ---- IG-1 (Wave I-G): unknown is not zero (INTERFACES.md § IG-1). A player with no projection row is sent with
// `value: null` and `no_projection: true` (never 0); My Week says how many starters its total counts at 0.
export interface LineupRow {
  no_projection?: boolean;
}
export interface MyWeek {
  n_unvalued?: number;
  unvalued_words?: string | null;
}
export interface TeamRosterRow {
  no_projection?: boolean;
}
// ---- end IG-1

// ---- IG-3 (Wave I-G): the waiver deadline on Waivers; MFL's roster freshness on My Week; the MFL grade's
// qualification next to the headline grade on About (INTERFACES.md § IG-3)
export interface WaiverDeadline {
  platform: "sleeper" | "mfl";
  kind: string | null; // rolling | reverse_standings | faab | fcfs | blind_bid | blind_bid_fcfs | waiver_order | none
  kind_words: string | null;
  daily: boolean | null;
  runs_at: string | null; // the next time claims run (ISO UTC); null: the platform does not say (MFL)
  runs_words: string | null; // "Wednesday 3:00 AM ET" / "every day at 5:00 AM ET"
  clear_days: number | null;
  lock: { kickoff: string; words: string } | null; // the week's next kickoff not yet played
  words: string; // the one line under the title
  source: string;
}
export interface Waivers {
  deadline?: WaiverDeadline | null;
}
export interface MyWeek {
  roster_updated_at?: string | null; // MFL: when the rosters export was read from MyFantasyLeague (ISO UTC)
  roster_source?: string | null; // "MFL"
}
export interface AboutAnswer {
  grade_note?: string | null; // the qualification shown right under the headline grade (a league we do not score)
  starter_record?: string | null; // ---- IW-1: "Our projected starter was the game's quarterback in N of M games since week 5"
}
// ---- end IG-3

// ---- IH-1 (Wave I-H): the stale state (/api/status `nightly`; league_lab/freshness.py) and a retry that really asks
// again (INTERFACES.md § IH-1)
export interface Nightly {
  as_of: string | null; // the newest projections' fit (ISO); null = unknown
  age_hours: number | null;
  stale: boolean | null; // true: older than limit_hours (a missed morning update); null: unknown
  limit_hours: number; // 30
  words: string | null; // the banner's sentence when stale, else null
}
export interface Status {
  nightly?: Nightly;
}
/** Forget a path's cached answer and its request in flight, so the next get() asks the server again (a retry). */
export function forget(path: string): void {
  cache.delete(path);
  inflight.delete(path);
}
// ---- end IH-1

// ---- IH-2 (Wave I-H): the Team page's MFL roster freshness (the same fields as My Week's); which days daily waivers
// run (INTERFACES.md § IH-2)
export interface Team {
  roster_updated_at?: string | null; // MFL: when the rosters export was read from MyFantasyLeague (ISO UTC)
  roster_source?: string | null; // "MFL"
}
export interface WaiverDeadline {
  days?: string[] | null; // the days daily waivers run (Monday first) when they skip a day; null: every day / weekly
  days_mask?: number | null; // Sleeper's raw daily_waivers_days
}
// ---- end IH-2

// ---- ISAF build review 2026-12-19 §1: the Team page defaults to the lineup SUBMITTED in the provider (read-only); a
// roster row's `role` is our projected best lineup ("Recommended"), never who starts
export interface TeamSubmitted {
  known: boolean;
  source: "provider" | "nightly" | null; // provider: read live; nightly: the morning build's copy (who starts, not where)
  fetched_at: string | null; // when the submitted lineup was read (ISO); null for the nightly's copy
  platform_name: string;
  n_differ: number | null; // submitted starters our recommended lineup does not start
  default_view: "submitted" | "recommended";
  words: string;
}
export interface TeamRosterRow {
  submitted?: boolean | null; // in the submitted lineup; null = unknown
  submitted_slot?: string | null; // the provider's slot code ("RB", "FLEX"); null = not known
  submitted_index?: number | null; // the provider's slot order
}
export interface Team {
  submitted?: TeamSubmitted | null; // absent on answers recorded before 2026-12-19
}
// ---- end ISAF §1

// ---- IH-3 (Wave I-H): the week's win probability on My Week (INTERFACES.md § IH-3) — information, never a pick: the
// cards decide the lineup on expected points; this line only describes the matchup
export interface WinProbability {
  opponent_roster_id: number | null;
  p: number | null; // calibrated P(my starters outscore theirs); null: no range for this league yet / live scores unread
  percent: number | null; // whole percent, 1–99
  words: string | null; // "a coin flip" | "a slight favorite" | "a clear favorite" | "a slight underdog" | "a clear underdog"
  side: "favorite" | "underdog" | "even" | null;
  line: string | null; // "You're a slight favorite this week: 58%, 121 to 117 expected."
  note: string | null; // why there is no number ("no range for this league yet")
  assumptions?: string; // "assuming the players' weeks are independent except teammates and opponents"
  early: boolean;
  mine?: number | null; // expected totals: the lineups' projections, actual points where the game is in
  theirs?: number | null;
  n_played?: number;
  n_starters?: number;
  opp_n_played?: number;
  opp_n_starters?: number;
  played_words?: string | null; // "2 of your 9 have played, 3 of theirs"
  also?: WinProbability[]; // a double header's other game(s)
}
export interface MyWeek {
  win?: WinProbability | null;
}
/** /api/league/week-odds: this week's games with both teams' chance (asked after the League screen shows) */
export interface WeekOddsSide {
  roster_id: number;
  team_name: string | null;
  percent?: number; // whole percent; the two sides add to 100
  expected?: number; // the best lineup's projection (actual points where the game is in)
  n_played?: number;
}
export interface WeekOddsGame {
  matchup_id: number;
  a: WeekOddsSide;
  b: WeekOddsSide;
  p: number | null; // a's chance
  words: string | null; // "a coin flip" | "a slight favorite" | "a clear favorite" (the favourite's side)
  favorite?: number | null;
  note: string | null;
  label?: string | null; // a playoff week's game: "Playoff final", "3rd-place game", "Consolation"
}
export interface WeekOdds {
  league_id: string;
  season: number;
  week: number | null;
  games: WeekOddsGame[];
  assumptions: string;
  note: string | null;
}
export const weekOddsPath = (league: string) =>
  `/api/league/week-odds?league=${encodeURIComponent(league)}`;
// ---- end IH-3

// ---- II-0 (Wave I-I): strength by slot, one metric over one population (GET /api/team `strength_by_slot`; INTERFACES.md
// § II-0) and the partner row's story (the words from the row's own numbers)
export interface SlotLeague {
  avg: number | null;
  best: number | null;
  worst: number | null;
  rank: number | null; // 1 = best
  n: number;
  n_empty?: number;
}
export interface StrengthSlot {
  slot: string; // "RB1", "RB2", "FLEX1", "QB"
  slot_type: string;
  slot_order: number | null;
  player: (DPlayer & { unit?: boolean; short_name?: string | null }) | null; // null: an empty slot
  value: number | null; // projected points; 0 for an empty slot; null = no projection (unknown, not 0)
  empty: boolean;
  unvalued: boolean;
  is_locked: boolean;
  league: SlotLeague;
}
export interface StrengthBySlot {
  metric: "projected_points";
  metric_words: string;
  week: number | null;
  n_rosters: number;
  population: string;
  slots: StrengthSlot[];
  groups: {
    slot_type: string;
    slots: number;
    total: number | null;
    n_unvalued: number;
    league: SlotLeague;
  }[];
  depth: {
    usable: number | null;
    raw_bench: number;
    league: SlotLeague;
    words: string | null;
  };
  words: string;
}
export interface Team {
  strength_by_slot?: StrengthBySlot | null;
}
export interface WeekStory {
  this_week: {
    week: number | null;
    change: number | null;
    kind: "gain" | "loss" | "none" | "unknown";
  };
  window: { change: number | null; kind: "gain" | "loss" | "none" | "unknown" };
  by_week: { week: number; change: number | null }[];
  words: string;
}
export interface PartnerRow {
  story?: WeekStory | null;
}
// ---- end II-0

// ---- II-1 (Wave I-I, the product and analytics handoff § 2): the trade card and the Finder's threshold (INTERFACES.md
// § II-1). Every Finder row and the calculator's answer carry `card`; the Finder carries `verdict` ("No compelling trade
// found" with the reason when no trade passes) and each row's `tier` (credible / explore). No probability anywhere.
export interface CardAlternative extends TradeAlternative {
  covered_window: number | null; // the claim's gain once empty slots are filled from the free pool (the card's frame)
  covered_week: number | null;
  covered_by_week: number[] | null;
  availability: "guaranteed" | "claim";
  availability_words: string;
}
export interface CardEffect {
  this_week: number;
  window: number;
  by_week: number[];
  raw_window: number | null; // the same gain with an empty slot left empty (the old number)
  words: string;
}
export interface TradeCard {
  give: TradePlayer[];
  get: TradePlayer[];
  partner: number;
  drops: {
    mine: { player: TradePlayer; words: string }[];
    theirs: { player: TradePlayer; words: string }[];
  };
  your_effect: CardEffect;
  their_effect: CardEffect;
  depth_cost: {
    mine: string | null;
    theirs: string | null;
    roster_spots: number;
    season_value: { give: number | null; get: number | null };
    horizon: string | null;
  };
  waiver_alternative: {
    mine: CardAlternative;
    theirs: CardAlternative;
    words: string;
  };
  beyond: { mine: number; theirs: number; margin: number };
  why_consider: string[];
  why_refuse: string[];
  plausibility: {
    key: "plausible" | "roster_fit" | "implausible";
    label: string;
    reasons: string[];
  };
  guardrails: { rule: string; words: string }[];
  legal: { ok: boolean; notes: string[]; checks: string[] };
  credible: boolean;
  rules?: LeagueRules; // absent on answers recorded before December 2026
}
export interface PartnerRow {
  card?: TradeCard;
  tier?: "credible" | "explore";
}
export interface Partners {
  verdict?: {
    kind: "compelling" | "none";
    headline: string | null;
    reason: string | null;
  };
  credible_count?: number;
  explore_count?: number;
  margin?: number;
}
export interface TradeEval {
  card?: TradeCard;
}
// ---- end II-1

// ---- II-3: the Stats Explorer (GET /api/players?window=…; api/league_lab_api/stats.py). Unknown is null (never 0).
export type StatsStatus = "present" | "derived" | "planned" | "unavailable";
export interface StatsColumn {
  id: string;
  label: string; // "Target share"
  short: string; // "Tgt %"
  kind: "games" | "count" | "share" | "rate";
  format: "int" | "pct" | "dec1" | "dec2" | "pts";
  per_game: boolean; // a count with a `<id>_per_game` twin
  definition: string;
  numerator: string | null;
  denominator: string | null;
  aggregation: string | null;
  source: string;
  status: StatsStatus;
  available: boolean; // for the season asked (routes estimates need participation; first read needs charting)
  reason: string | null; // why a cell is —
  coverage?: string | null;
  positions: string[];
  group?: string; // ---- IM-2 (IM-1's shape): "Receiving", "Air yards", … — absent on older answers (the screen derives it)
}
export interface StatsPreset {
  key: "wrte" | "rb" | "qb";
  label: string;
  positions: string[];
  columns: string[];
  extra: string[];
  sort: string;
  full?: string[]; // ---- IM-2 (IM-1's shape): every column for the position, available, in catalogue order — absent on older answers
}
export interface StatsWindow {
  key: "season" | "last3" | "last5" | "weeks";
  basis: "games" | "weeks";
  n?: number;
  weeks: [number, number] | null;
  through_week: number | null;
  label: string;
  note?: string;
}
export interface StatsRow extends PlayerHead, Owned {
  games: number;
  first_week: number | null;
  last_week: number | null;
  points: number | null;
  points_per_game: number | null;
  [field: string]: unknown;
}
export interface StatsFrame {
  league_id: string;
  season: number;
  positions: string[];
  window: StatsWindow;
  total: number;
  players: StatsRow[];
  catalogue: StatsColumn[];
  presets: StatsPreset[];
  howto: string;
}
export const statsPath = (
  league: string,
  o: {
    position: string;
    window: string;
    basis?: string;
    weeks?: string;
    season?: number | null;
  },
) => {
  const qs = new URLSearchParams({
    league,
    limit: "1000",
    position: o.position,
    window: o.window,
  });
  if (o.basis) qs.set("basis", o.basis);
  if (o.weeks) qs.set("weeks", o.weeks);
  if (o.season) qs.set("season", String(o.season));
  return `/api/players?${qs.toString()}`;
};
// ---- IM-2: the same request as a file (GET /api/players.csv, IM-1): the Stats frame's parameters + the screen's
// filters, sort and columns (catalogue ids; `mode` says per game or totals). A 404 → the screen builds the file itself.
export const statsCsvPath = (
  league: string,
  o: {
    position: string;
    window: string;
    basis?: string;
    weeks?: string;
    season?: number | null;
    sort: string;
    dir: string;
    cols: string[];
    mode: string;
    who?: string;
    team?: number | null;
    nfl?: string;
    q?: string;
    min?: number;
  },
) => {
  const qs = new URLSearchParams({
    league,
    limit: "1000",
    position: o.position,
    window: o.window,
    sort: o.sort,
    dir: o.dir,
    cols: o.cols.join(","),
  });
  if (o.mode === "game") qs.set("per_game", "1"); // PO (the merge): IM-1's route says per_game=1
  if (o.basis) qs.set("basis", o.basis);
  if (o.weeks) qs.set("weeks", o.weeks);
  if (o.season) qs.set("season", String(o.season));
  if (o.who && o.who !== "all") qs.set("who", o.who);
  if (o.team !== null && o.team !== undefined) qs.set("team", String(o.team));
  if (o.nfl) qs.set("nfl", o.nfl);
  if (o.q) qs.set("q", o.q);
  if (o.min && o.min > 1) qs.set("min_games", String(o.min));
  return `/api/players.csv?${qs.toString()}`;
};
// ---- end II-3

// ---- II-4 (Wave I-I): Season's three named views (GET /api/ros?view=outlook|upgrades|projections; INTERFACES.md
// § II-4), the news item's five parts on My Week's "What changed" lines, the home's three clocks. Additive.
export interface SeasonView {
  key: "outlook" | "upgrades" | "projections";
  label: string; // "My roster outlook" | "Potential upgrades" | "Rest-of-season projections"
  counterfactual: string; // the view's counterfactual, said once at the top
  costs_included: string[];
  costs_not_included: string[];
}
export interface RosList {
  season_view?: SeasonView;
  no_projection?: { sleeper_id: string; player_name: string | null; position: string | null }[]; // outlook: yours, not on the board
}
export interface RosPlayer {
  lineup_start_weeks?: number[]; // the weeks he starts for you (outlook) / would (upgrades)
  cover?: { points: number; weeks: number; words: string } | null; // contingent injury cover — never in lineup_points
  acquire?: { kind: "add_drop" | "trade"; words: string; path: string } | null; // upgrades: where the cost is priced
  ros_per_game?: number | null; // projections: points per game over the games left
}
export type DecisionStatus = "changed" | "watch" | "none";
export type ForecastStatus = "included" | "contextual" | "pending";
export interface ChangedLine {
  what_changed?: {
    text: string;
    source: string | null;
    event_at: string | null;
    published_at: string | null;
    checked_at: string | null;
  };
  why_here?: string;
  decision_status?: DecisionStatus;
  decision_words?: string;
  forecast_status?: ForecastStatus;
  forecast_words?: string;
  next_step?: {
    kind: "player" | "compare" | "matchup";
    label: string;
    gsis_id: string | null;
  };
  item_kind?: "development" | "recap";
  priority?: number;
}
export interface Clocks {
  data_built: string | null; // the morning build's newest data load (ISO UTC)
  injuries_checked: string | null; // the injury report's last check
  news: string | null; // the newest news item among What changed's lines
}
export interface MyWeek {
  clocks?: Clocks;
}
export interface NewsItem {
  forecast_status?: ForecastStatus; // the card's items: "contextual" (the projection reads no news)
  forecast_words?: string;
}
// ---- end II-4

// ---- IL-2 (Wave I-L): Waivers' "Recently added in this league" (every team's adds of the decision week and the week
// before, from the moves the League screen lists) and MFL's waiver order / blind-bid balance on the stamp line
export interface RecentAdd {
  week: number | null;
  transaction_type: string; // free_agent | waiver
  roster_id: number | null;
  team_name: string | null;
  player_name: string | null;
  position: string | null;
  gsis_id: string | null;
  waiver_bid: number | null;
  created_at: string | null;
  mine: boolean;
}
export interface RecentAdds {
  weeks: number[];
  rows: RecentAdd[];
  total: number;
  unavailable: string | null; // "Transactions: not available for … leagues yet" / "Recent adds: not read right now"
  source: string | null;
}
export interface Waivers {
  recent_adds?: RecentAdds | null;
}
export interface WaiverDeadline {
  budget_left?: number | null; // MFL blind bids: the team's balance when MFL's league export carries it
  waiver_order?: number | null; // MFL waiver order: the team's place
}
// ---- end IL-2

// ---- IN-3 (Wave I-N): matchups for everyone — GET /api/matchups/board?league=&position=&q=&game=&tone=&sort=&limit=&offset=
// (api/league_lab_api/matchup_board.py). `context` is matchup_board.matchup_context's shape (DFS and the home read it too).
export type MatchupTone = "favorable" | "neutral" | "difficult";
export interface MatchupContext {
  opponent: string;
  home: boolean | null;
  defense: {
    tone: MatchupTone | null;
    tough_rank: number | null;
    n_ranked: number | null;
    words: string | null;
  };
  cb: {
    tone: MatchupTone | null;
    certainty: "likely" | "unclear" | "no call";
    corner: string | null;
    corner_rank: number | null;
    shutdown: boolean;
    words: string | null;
  } | null;
  tone: MatchupTone | null;
  words: string | null;
}
export interface BoardCorner {
  name: string | null;
  side: string | null;
  rank: number | null;
  label: string | null;
  words: string | null;
  tone: MatchupTone | null;
}
export interface BoardRow {
  gsis_id: string;
  player_name: string;
  position: string;
  team: string | null;
  headshot_url: string | null;
  report_status: string | null;
  opponent: string;
  is_home: boolean | null;
  kickoff_at: string | null;
  game_id: string;
  proj_points: number | null;
  p10: number | null;
  p25: number | null;
  p75: number | null;
  p90: number | null;
  rostered_by_roster_id?: number | null; // absent without a league (`ref:` keys)
  rostered_by_team?: string | null;
  context: MatchupContext;
  cb_detail: {
    n_ranked: number | null;
    certainty_words: string | null;
    history: string | null;
    named: BoardCorner[];
  } | null;
  matchup_evidence: MatchupEvidence | null;
}
export interface BoardGame {
  game_id: string;
  home: string;
  away: string;
  kickoff_at: string | null;
}
export interface MatchupBoard {
  league_id: string;
  league_name: string;
  season: number;
  week: number | null;
  position: string;
  q: string | null;
  game: string | null;
  tone: string | null;
  sort: string;
  limit: number;
  offset: number;
  scoring: string;
  projection_words: string;
  tone_words: string;
  position_note: string | null;
  rows: BoardRow[];
  total: number;
  games: BoardGame[];
  counts: Partial<Record<MatchupTone | "none", number>>;
  notice?: string;
}
export interface BoardQuery {
  position: string;
  q: string;
  game: string;
  tone: string;
  sort: string;
  offset: number;
  limit: number;
}
export const boardPath = (league: string, b: BoardQuery) => {
  const p = new URLSearchParams({
    league,
    position: b.position,
    limit: String(b.limit),
    offset: String(b.offset),
  });
  if (b.q.trim().length >= 2) p.set("q", b.q.trim());
  if (b.game) p.set("game", b.game);
  if (b.tone) p.set("tone", b.tone);
  if (b.sort && b.sort !== "projection") p.set("sort", b.sort);
  // ---- RB-W: the running backs' board names the team, so the weekly feature can mark "My backs" (RB only)
  if (b.position === "RB" && b.team != null) p.set("team", String(b.team));
  return `/api/matchups/board?${p.toString()}`;
};
// ---- end IN-3

// ---- IN-2 (Wave I-N): the lab without a league — a player's value on a reference key (the card's `ref_value`, its
// foot line) and the trade calculator without a league (GET /api/trade-calc/free; api/league_lab_api/freetrade.py)
export interface RefPricing {
  fitted: boolean;
  reference: string | null;
  words: string;
}
export interface RefValue {
  value: number | null;
  ros_points: number | null;
  replacement: number;
  replacement_name: string | null;
  position: string;
  value_rank_pos: number;
  pos_rank: number | null;
  from_week: number | null;
  last_week: number | null;
  teams: number;
  superflex: boolean;
  bench: number;
  assumes: string;
  words: string | null;
  pricing: RefPricing;
}
export interface PlayerCard {
  ref_value?: RefValue | null;
  foot?: string | null;
  scoring?: { key: string; label: string; pricing: RefPricing } | null;
}
export interface FreeTradeOutlook {
  week: number | null;
  points: number | null;
  p10: number | null;
  p90: number | null;
  bye: boolean;
  per_game: number | null;
  games: number | null;
}
export interface FreeTradePlayer {
  gsis_id: string;
  player_name: string | null;
  position: string | null;
  team: string | null;
  value: number | null;
  ros_points: number | null;
  ros_p10?: number | null;
  ros_p90?: number | null;
  value_rank_pos?: number;
  pos_rank?: number | null;
  replacement?: number | null;
  outlook?: FreeTradeOutlook;
  no_projection: boolean;
  why?: string;
}
export interface FreeTradeSide {
  players: FreeTradePlayer[];
  n: number;
  value: number | null;
  ros_points: number | null;
  low: number | null;
  high: number | null;
  sd: number | null;
  unknown: string[];
}
export interface FreeTrade {
  league_id: string;
  league_name: string;
  assumes: string;
  value_words: string | null;
  pricing: RefPricing;
  window: { first: number | null; last: number | null; words: string | null };
  give: FreeTradeSide;
  get: FreeTradeSide;
  verdict: {
    even: boolean | null;
    lean: "give" | "get" | null;
    gap: number | null;
    low: number | null;
    high: number | null;
    one_player: {
      gsis_id: string;
      player_name: string;
      value: number;
      share: number;
      words: string;
    } | null;
    words: string;
  };
  roster_spots: {
    you_get_back: number;
    replacement_points: number | null;
    replacement_position: string | null;
    replacement_name: string | null;
    words: string;
  } | null;
  league_words: string;
  max_side: number;
}
export interface CompareSide {
  ros_value?: number | null; // a reference key only: the value without a league (refleague.compare_values)
}
export const freeTradePath = (
  league: string,
  give: string[],
  getIds: string[],
) =>
  `/api/trade-calc/free?league=${encodeURIComponent(league)}&give=${encodeURIComponent(give.join(","))}&get=${encodeURIComponent(getIds.join(","))}`;
// ---- end IN-2

// ---- IN-1 (Wave I-N): the blog (GET /api/blog, /api/blog/{slug}; api/league_lab_api/blog.py) and the home's reads
export interface BlogMeta {
  slug: string;
  title: string;
  date: string; // YYYY-MM-DD
  summary: string;
  author: string;
  tags: string[];
  minutes: number;
  image: string | null; // "/blog/img/<name>" or null
  draft?: boolean; // only with LEAGUE_LAB_BLOG_DRAFTS=on
}
export interface BlogPost extends BlogMeta {
  markdown: string;
}
export const blogPaths = {
  list: (limit = 20) => `/api/blog?limit=${limit}`,
  post: (slug: string) => `/api/blog/${encodeURIComponent(slug)}`,
};
// the home reads IN-3's matchup board (MatchupBoard / BoardRow above) and hides its module when the route fails
export const homePaths = {
  board: (
    league: string,
    position: string,
    sort: string | null,
    limit: number,
  ) =>
    `/api/matchups/board?league=${encodeURIComponent(league)}&position=${position}${sort ? `&sort=${sort}` : ""}&limit=${limit}`,
  ros: (league: string, position: string, limit: number) =>
    `/api/ros?league=${encodeURIComponent(league)}&position=${position}&limit=${limit}`,
};
// ---- end IN-1

// ---- IN-5 (Wave I-N): a starting spot nobody on the roster can fill is its own action (kind "change": a roster alert):
// `open_slot` says which spot and who cannot play; `href` is Waivers at that position, `href_label` the link's words
// ("Find a quarterback on Waivers"). Additive: declaration merging.
export interface OpenSlot {
  slot_type: string; // QB, TE, FLEX …
  slots: string[]; // the lineup's labels of the open spots of that type
  position: string | null; // the Waivers position (null: a flex — every free agent)
  words: string; // "quarterback"
  players: string[]; // the submitted lineup's players it takes over (roster keys)
  named: string[]; // every player of that position who cannot play (roster keys)
}
export interface WeekAction {
  open_slot?: OpenSlot | null;
  href_label?: string | null;
}
// ---- end IN-5

// ---- IN-6 (Wave I-N): the League screen's power rankings and the rest of the season (GET /api/league/outlook;
// api/league_lab_api/outlook.py, docs/METRICS.md § "Power rankings and the season outlook")
export interface PowerRow {
  roster_id: number;
  team_name: string;
  manager_name: string | null;
  rank: number; // by per_week, 1 = the most
  per_week: number; // the best lineup's expected points per week over the rest of the season
  wins: number;
  losses: number;
  ties: number;
  standing: number; // by wins, then points for
  points_for: number | null;
  points_for_rank: number | null;
  points_against: number | null;
  points_against_rank: number | null;
  gap_words: string | null; // "3–1 on the 8th-most points: a soft schedule so far"
  schedule_left: number | null; // the opponents left: their per_week, averaged
  schedule_left_rank: number | null; // 1 = the hardest
  schedule_left_games: number;
  mine: boolean;
}
export interface OutlookRow {
  roster_id: number;
  wins_mean: number; // the final regular-season wins, averaged over the simulated seasons
  wins_p10: number;
  wins_p90: number;
  games_left: number;
  wins_left_mean: number;
  points_for_mean: number;
  playoff: number | null; // null: the league's playoff rules are not known (playoff_reason)
  top_seed: number;
  bye: number | null; // null: no byes (or no playoff rules)
  rank_mean: number;
  status: "clinched" | "eliminated" | null; // proven on wins alone
  mine: boolean;
}
export interface LeagueOutlook {
  league_id: string;
  season: number;
  version: string;
  played_weeks: number;
  roster_id: number | null;
  power: {
    rows: PowerRow[];
    weeks: number[];
    span: string;
    words: string;
    note: string | null;
    movement: null;
    movement_note: string;
  };
  outlook: {
    available: boolean;
    reason: string | null;
    weeks: number[];
    seasons: number;
    playoff_teams: number | null;
    playoff_week_start: number | null;
    byes: number | null;
    tiebreak: string;
    playoff_reason: string | null;
    assumptions: string[];
    rows: OutlookRow[];
  };
  definitions: Record<string, string>;
}
export const outlookPath = (league: string, team: number | null) =>
  `/api/league/outlook?league=${encodeURIComponent(league)}${team != null ? `&team=${team}` : ""}`;
// ---- end IN-6

// ---- IO-4 (Wave I-O): the matchup board's started games (`game_state` per row, `state` per game, `show` = "Still to
// play" / "All games") and where its defense rank comes from (the league's own scoring in a real league). Interfaces
// merge with IN-3's above.
export type GameState = "started" | "final" | null;
export type BoardShow = "to_play" | "all";
export interface BoardRow {
  game_state?: GameState;
}
export interface BoardGame {
  state?: GameState;
  venue?: GameVenue | null; // ---- HF-1
}
/** HF-1: where a game is played, from its own id (null: not known). `stadium_id` is the registry's. */
export interface GameVenue {
  stadium_id: string;
  name: string;
  place: string;
  air?: import("./atmosphere").GameAir; // ---- HF-3
}
export interface MatchupBoard {
  show?: BoardShow;
  started_games?: number;
  started_players?: number;
  defense_source?: "league" | "reference";
}
export const boardShowPath = (path: string, show: string) =>
  show === "all" || show === "to_play" ? `${path}&show=${show}` : path;
// ---- end IO-4
// ---- IO-2 (Wave I-O): the outlook kept each week (movement from last week's stored ranking), the power part first, the
// League link (api/league_lab_api/outlook.py § IO-2, outlook_store.py)
export type PowerRowMoved = PowerRow & { moved?: number | null }; // places up (+) / down (−) since last week's kept ranking
export type OutlookRowMoved = OutlookRow & {
  playoff_change?: number | null;
  title?: number | null;
}; // points of percentage since then; title odds
export interface LeagueOutlookMoved extends Omit<
  LeagueOutlook,
  "power" | "outlook"
> {
  league_name?: string | null;
  week?: number; // the week the ranking looks ahead from (the one it is kept for)
  shareable?: boolean; // anyone can read this league (Sleeper, MyFantasyLeague): a share link
  power: Omit<LeagueOutlook["power"], "rows" | "movement"> & {
    rows: PowerRowMoved[];
    movement: { week: number; built_at: string } | null;
    kept?: string | null;
  };
  outlook: Omit<LeagueOutlook["outlook"], "rows"> & {
    rows: OutlookRowMoved[];
    pending?: boolean;
    title?: boolean; // title odds: the bracket played out in every season (Sleeper, the bracket readable)
    title_reason?: string | null;
    bracket?: { rounds: number[][]; reseed: boolean } | null;
  };
}
export const outlookPowerPath = (league: string, team: number | null) =>
  `${outlookPath(league, team)}&part=power`;
// ---- end IO-2
// ---- IP-3 (Wave I-P): what Trends' "below / above expectation" and the role chips have meant for the next game
// (api/league_lab_api/context_record.py `summary()`: `trend` and `role`; GET /api/trends carries `record` = `trend`)
export interface GradedCell {
  n: number;
  vs_rest: number | null; // the next game's miss against the projection minus the rest's (points)
  lo: number | null;
  hi: number | null;
  effect: "none" | "measured" | null;
  span?: string | null;
  raw?: number | null; // points in the next game minus his points per game before (the gap closing, raw)
}
export interface TrendRecord {
  graded: boolean;
  n: number;
  words: string | null;
  head: string | null; // Trends' line under its title
  tags: { below?: GradedCell | null; above?: GradedCell | null };
}
export type TrendsGraded = Trends & { record?: TrendRecord | null };
// ---- end IP-3
// ---- IP-3 fix round (Wave I-P): the Stats "Role change" columns' grade; the Trades lists' titles and the record's line
export interface StatsColumn {
  graded?: string | null; // the record's sentence on what "role up / down" has meant (Role change columns; absent without it)
}
export type TradeListsGraded = TradeLists & {
  titles?: { below: string; above: string };
  gap_line?: string | null;
  gap_graded?: boolean;
};
// ---- end IP-3 fix round
// ---- IP-2 (Wave I-P): rankings for everyone — GET /api/rankings?league=&position=&view=week|season&limit=&offset=&q= and
// "Who should I start?" — GET /api/rankings/start?league=&ids=a,b[,c,d] (api/league_lab_api/rankings_api.py)
export type RankPosition = "QB" | "RB" | "WR" | "TE" | "FLEX" | "K" | "DEF";
export type RankView = "week" | "season";
export interface RankRow {
  key: string; // gsis_id, or "DEF:<team>" for a defense
  gsis_id: string | null;
  player_name: string;
  position: string;
  team: string | null;
  headshot_url: string | null;
  rank: number;
  tier: number | null;
  tier_p: number | null; // how often the tier's first player outscores him (null: he opens the tier)
  proj_points: number | null;
  p10: number | null;
  p25?: number | null;
  p50?: number | null;
  p75?: number | null;
  p90: number | null;
  opponent: string | null;
  is_home: boolean | null;
  kickoff_at: string | null;
  game_state: GameState;
  report_status: string | null;
  matchup: { tone: MatchupTone; words: string | null } | null; // the defense's tone only (never the corner)
  rostered_by_roster_id?: number | null; // with a league only
  rostered_by_team?: string | null;
  ros_games?: number | null; // the season view
  ros_points_per_game?: number | null;
  bye_weeks?: number[];
  // fix round (Wave I-P): his team's listed starter did not play its newest game (IP-1's starters.unclear): no tier
  starter_unclear?: StarterUnclear | null;
}
export interface StarterUnclear {
  team: string | null;
  listed: string | null;
  played: string | null;
  role: "listed" | "played" | "depth" | null; // IQ-2: "depth" -- the depth chart's first available quarterback
  words: string;
}
export interface Rankings {
  season: number;
  week: number | null;
  view: RankView;
  position: RankPosition;
  scoring: string;
  positions: RankPosition[];
  league_name: string | null;
  rows: RankRow[];
  total: number;
  tiers: number;
  limit: number;
  offset: number;
  q: string | null;
  tier_words: string;
  tier_rule: string | null; // null on the rest of the season (no tiers there: its ranges are not graded)
  tier_p: number | null;
  unclear_words?: string | null; // the week's quarterbacks: what the dashed edge means, when one is flagged
  assumes?: string;
  from_week?: number;
  last_week?: number;
  notice?: string;
}
export interface StartPlayer {
  gsis_id: string;
  player_name: string;
  position: string;
  team: string | null;
  headshot_url: string | null;
  opponent: string | null;
  is_home: boolean | null;
  proj_points: number | null;
  p10: number | null;
  p25?: number | null;
  p75?: number | null;
  p90: number | null;
  rank: number | null;
  tier: number | null;
  p_best: number | null; // null: no call (a starter unclear)
  pct_best: number | null;
  vs: Record<string, number>;
  starter_unclear?: StarterUnclear | null;
}
export interface StartAnswer {
  season: number;
  week: number | null;
  scoring: string;
  ids: string[];
  players: StartPlayer[];
  missing: { gsis_id: string; why: string }[];
  answer: {
    pick: string | null;
    runner_up: string | null;
    verdict: "clear" | "a lean" | "a coin flip" | "no call" | "out"; // no call: a starter unclear; out: IR-1, a picked player cannot play
    p_vs_runner_up: number | null;
    words: string;
  } | null;
  starter_unclear?: (StarterUnclear & { gsis_id: string })[];
  floor: string;
  assumes: string;
  multi_note: string | null;
  same_game?: boolean;
  started_note?: string | null; // a picked player's game has kicked off: the chances are from before kickoff
  notice?: string;
}
export interface RankQuery {
  position: string;
  view: RankView;
  q: string;
  offset: number;
  limit: number;
}
export const rankingsPath = (league: string, r: RankQuery) => {
  const p = new URLSearchParams({
    league,
    position: r.position,
    view: r.view,
    limit: String(r.limit),
    offset: String(r.offset),
  });
  if (r.q.trim().length >= 2) p.set("q", r.q.trim());
  return `/api/rankings?${p.toString()}`;
};
export const startPath = (league: string, ids: string[]) =>
  `/api/rankings/start?league=${encodeURIComponent(league)}&ids=${ids.map(encodeURIComponent).join(",")}`;
// ---- end IP-2

// ---- IP-4 (Wave I-P): the player card's ratings (GET /api/player/{gsis}/ratings: percentiles of the Stats frame's
// season columns among his position's players with a stated minimum sample; NFL-wide, not a forecast) and the
// projection made before each game (GET /api/player/{gsis}/projections: the frozen board, `source` kickoff | refit |
// null = this week's live one; `weeks: []` + `why` where past boards are not kept)
export interface Rating {
  key: string;
  label: string;
  value: number | null;
  display: string;
  percentile: number | null; // 0–100 (share of the ranked players below him, ties half)
  rating: number | null; // 0–99; null = not rated (the reason in `words`)
  n: number | null; // players ranked on this column
  lower_is_better: boolean;
  minimum: string | null; // this column's own sample ("20+ targets")
  definition: string | null;
  source: string | null;
  words: string;
}
export interface Ratings {
  gsis_id: string;
  player_name: string;
  season: number;
  through_week: number | null;
  position: string;
  n_ranked: number;
  population?: string; // "15+ targets"
  qualified?: boolean;
  ratings: Rating[];
  overall: number | null; // the plain mean of the ratings shown (3 or more), 0–99
  overall_n?: number;
  overall_words?: string;
  label?: string;
  how?: string;
  words: string | null;
}
export interface WeekProjection {
  week: number;
  proj_points: number | null;
  p10: number | null;
  p25: number | null;
  p75: number | null;
  p90: number | null;
  source: "kickoff" | "refit" | null;
}
export interface PastProjections {
  gsis_id: string;
  season: number;
  through_week: number;
  weeks: WeekProjection[];
  why: string | null;
  notes: string[];
  games?: GameRow[]; // a team defense: its points by week (the game log's shape)
}
export interface GameRow {
  target_share?: number | null;
  carry_share?: number | null;
  season_type?: string | null;
}
export const cardPaths = {
  // fix round: no `league` (NFL-wide; a league in the query would only mark it "seen" for the rate limiter)
  ratings: (gsis: string) => `/api/player/${q(gsis)}/ratings`,
  projections: (gsis: string, league: string) =>
    `/api/player/${q(gsis)}/projections?league=${q(league)}`,
};
// ---- end IP-4

// ---- the backfield split (GET /api/player/{gsis}/backfield, bs1.0; docs/METRICS.md § "The backfield split"): a running
// back's share of his team's work over two stated sets of games, both counts with every share. Unknown is null, never 0
export type BackfieldMode = "team_weeks" | "appearances" | "return" | "split";
export type BackfieldSideKey = "before" | "after";
export interface BackfieldCell {
  num: number | null;
  den: number | null;
  share: number | null;
  games: number; // the games in both counts
  weeks: number[];
  unknown_weeks: number[]; // games left out because a count is not on record
}
export interface BackfieldMetric {
  key: string;
  label: string; // "Rushes"
  of: string; // "of team rushes"
  before: BackfieldCell;
  after: BackfieldCell;
  delta_pp: number | null;
  delta_words: string; // "−13.1 pp" | "—"
  small: boolean;
}
export interface BackfieldSide {
  weeks: number[];
  team_games: number;
  played: number;
  weeks_played: number[];
  not_played: { week: number; status: string; words: string }[];
}
export interface BackfieldBack {
  gsis_id: string;
  player_name: string | null;
  is_him: boolean;
  before: BackfieldSide;
  after: BackfieldSide;
  metrics: BackfieldMetric[]; // over every team game of the range
}
export interface BackfieldGame {
  week: number;
  status: string; // played | dnp | inactive | reserve | off_roster | not_on_team | other_team | unavailable | bye
  words: string;
  opponent?: string;
  is_home?: boolean;
  carries?: number | null;
  targets?: number | null;
  snaps?: number | null;
  snap_pct?: number | null;
  team_carries?: number | null;
  team_targets?: number | null;
}
export interface BackfieldReturn {
  gsis_id: string;
  player_name: string | null;
  week: number;
  previous_week: number | null;
  missed: number;
  before: number[];
  after: number[];
}
export interface Backfield {
  available: boolean;
  why?: string;
  gsis_id: string;
  player_name: string;
  season: number;
  team: string;
  mode: BackfieldMode;
  choice: { week?: number | null; back?: string };
  through_week: number | null;
  split_weeks: number[];
  sides: Record<BackfieldSideKey, BackfieldSide>;
  metrics: BackfieldMetric[]; // over the games he played
  small: boolean;
  small_words: string | null;
  summary: string[];
  backs: BackfieldBack[];
  games: BackfieldGame[];
  returns: BackfieldReturn[];
  notes: string[];
}
export const backfieldPath = (gsis: string, season: number, mode: BackfieldMode, week?: number | null, back?: string | null) =>
  `/api/player/${q(gsis)}/backfield?season=${season}&mode=${mode}${week != null ? `&week=${week}` : ""}${back ? `&back=${q(back)}` : ""}`;
// ---- end backfield
// ---- IQ-4 (Wave I-Q): what we know about the rest of season (api ros_grade.py, the one place for the numbers) and the
// bye-week row; interfaces merged with the ones above
export interface RosGrade {
  words: string; // "Beyond next week there is no betting line yet. Graded on 2021–2025, …"
  kd_words: string | null; // kickers and defenses, when the answer has them
  graded_on: string;
  as_of: string;
  source: string;
  qb_next_week_mae: number;
  qb_later_mae: number;
  other_extra_mae: number;
  kd_shown: boolean; // LEAGUE_LAB_KD_ROS: the K / DEF rest-of-season list is shown
}
export interface Rankings {
  ros_grade?: RosGrade; // the season view
  kd_hidden?: boolean; // the season view of K / DEF: no list (the notice says why)
}
export interface RankRow {
  bye_this_week?: boolean; // the season view: ranked by his remaining games, no game this week
}
export interface RosList {
  ros_grade?: RosGrade;
}
export interface FreeTrade {
  ros_grade?: RosGrade;
  dynasty?: DynastyTrade | null; // ---- DY-4
}
// ---- end IQ-4

// ---- IQ-2 (Wave I-Q) / IW-1: who starts when the sources disagree (starters.corrected): the quarterback the data rule sets as his team's
// starter and the listed one carry one sentence; both keep their tiers and their start / sit calls
export interface StarterCorrected {
  team: string | null;
  listed: string | null;
  set: string | null;
  role: "set" | "listed" | null;
  words: string;
}
export interface RankRow {
  starter_corrected?: StarterCorrected | null;
}
export interface StartPlayer {
  starter_corrected?: StarterCorrected | null;
}
// ---- end IQ-2

// ---- IR-1 (Wave I-R): nobody who cannot play is ranked, valued or projected. A list's "Not playing" group (the status,
// its source and time, the reason in words — never a number); a ranked player's Doubtful / Questionable label; "Who
// should I start?"'s "He is out"; the free calculator's refusal to price a trade on a player out indefinitely
export interface NotPlaying {
  key: string;
  gsis_id: string | null;
  player_name: string | null;
  position: string | null;
  team: string | null;
  headshot_url?: string | null;
  status: string | null; // IR, PUP, NFI, Suspended, Out, No team (null: cleared since last night's number)
  code: string | null;
  source: string | null; // Sleeper, ESPN
  as_of: string | null;
  why: string | null; // "IR (knee - acl) · Sleeper, Sep 28"
  out_indefinitely: boolean;
  words: string | null;
}
export interface PlayAvailability {
  status: string | null;
  code: string | null;
  why: string | null;
  source?: string | null;
  as_of?: string | null;
  cannot_play?: boolean;
  out_indefinitely?: boolean;
  week_words?: string | null;
  ros_words?: string | null;
}
export interface Rankings {
  not_playing?: NotPlaying[];
  not_playing_words?: string;
}
export interface RankRow {
  availability?: PlayAvailability | null;
}
export interface CompareSide {
  availability?: PlayAvailability | null;
}
export interface StartAnswer {
  out?: (NotPlaying & { words: string })[];
}
export interface FreeTradePlayer {
  out?: {
    status: string | null;
    code: string | null;
    why: string | null;
    source: string | null;
    as_of: string | null;
  };
}
export interface FreeTradeOutlook {
  out?: string | null;
  why?: string | null;
}
export interface RosList {
  not_playing?: NotPlaying[];
}
export interface MatchupBoard {
  not_playing?: NotPlaying[];
}
// ---- end IR-1

// ---- IR-2 (Wave I-R): one trade verdict — the calculator reads every primary number and sentence from `decision`
// (api/league_lab_api/decisions.py::ir2_decision): the replacement basis (empty slots filled from the free pool, both
// teams alike, one free agent never counted for both) against each team's best waiver move. `unfilled` is the
// separately labelled roster-only explanation.
export interface DecisionState {
  this_week: number;
  window: number;
  by_week: number[];
}
export interface DecisionSide {
  before: DecisionState;
  after: DecisionState;
  gain_week: number;
  gain_window: number;
  by_week: number[];
  cuts: TradePlayer[];
}
export interface DecisionChange {
  slot: string;
  slot_word: string;
  in: string | null;
  out: string | null;
  in_from: string | null;
  out_to: string | null;
  in_how: "trade" | "bench" | "free agent" | "slot" | null;
  out_why:
    | "traded"
    | "cut"
    | "bench"
    | "free agent no longer needed"
    | "slot"
    | null;
  in_value: number | null;
  out_value: number | null;
  words: string;
}
export interface DecisionDepth {
  words: string | null;
  lost: {
    position: string;
    usable: string[];
    cannot_play: { player_name: string; why: string }[];
    words: string;
  }[];
  joins: string[];
}
export interface TradeRecommendation {
  credible: boolean;
  key: "worth_proposing" | "not_worth_proposing";
  label: string;
  words: string;
  plausibility: string | null;
}
export interface UnfilledSide {
  gain_week: number;
  gain_window: number;
  by_week: number[];
  before?: { this_week: number; window: number }; // the roster-only totals (IT-1: named beside the tiles)
  after?: { this_week: number; window: number };
}
export interface TradeDecision {
  basis: "replacement";
  basis_label: string;
  basis_words: string;
  weeks: number[];
  span: string;
  window: TradeWindow;
  this_week: number | null;
  mine: DecisionSide;
  theirs: DecisionSide;
  dial: {
    score: number;
    label: string;
    their_gain: number;
    you: number | null;
    caption: string;
    title: string;
    need: string | null;
  };
  verdict: string;
  headline: string;
  effect_words: string;
  their_effect_words: string;
  fit_words: string;
  strip: { weeks: number[]; mine: number[]; theirs: number[] };
  story: { words: string };
  alternative: {
    words: string;
    beats: boolean;
    beyond: { mine: number; theirs: number | null };
    other_objective: { kind: string; words: string } | null;
  };
  recommendation: TradeRecommendation;
  changes: {
    mine: DecisionChange[];
    theirs: DecisionChange[];
    words: { mine: string[]; theirs: string[] };
  };
  depth: { mine: DecisionDepth; theirs: DecisionDepth };
  fills: { mine: { words: string | null }; theirs: { words: string | null } };
  unfilled: {
    label: string;
    words: string;
    mine: UnfilledSide;
    theirs: UnfilledSide;
  };
  out_indefinitely: { players: TradePlayer[]; words: string } | null;
}
export interface TradeEval {
  decision?: TradeDecision;
}
export interface TradeCard {
  recommendation?: TradeRecommendation;
}
// ---- end IR-2
// ---- IR-4 (Wave I-R): what is verified, with every analysis (api provenance.py), and the starter caveats as data;
// interfaces merged with the ones above
export type ProvenanceStatus =
  | "graded"
  | "graded_weak"
  | "chance"
  | "not_graded";
export interface ProvenanceCheck {
  span: "next" | "later" | "season_range" | "trade_gap";
  position: string | null;
  status: ProvenanceStatus;
  words: string;
  ref: string; // its docs/METRICS.md section
  mae: number | null;
  order: number | null;
}
export interface Provenance {
  model_version: string; // the stored board's version for these weeks
  kd_model_version: string | null;
  published_at: string | null; // the board's newest fit
  horizon: {
    first: number | null;
    last: number | null;
    market_week: number | null;
    words: string | null;
  };
  checks: ProvenanceCheck[];
  status: ProvenanceStatus; // the weakest of the checks
  beta: boolean;
  words: string; // the one quiet line, printed as it is
}
export interface DecisionCaveat {
  kind: "starter_unclear" | "starter_projected"; // ---- IW-1: the data rule's pick (was a hand-set row)
  effect: "withhold" | "soften";
  team: string;
  players: string[];
  words: string;
}
export interface Provenanced {
  provenance?: Provenance;
  caveats?: DecisionCaveat[];
  caveat_effect?: "withhold" | "soften" | null;
  caveat_rule?: string;
}
export interface Rankings {
  provenance?: Provenance;
  caveats?: DecisionCaveat[];
  caveat_effect?: "withhold" | "soften" | null;
  caveat_rule?: string;
}
export interface RosList {
  provenance?: Provenance;
  caveats?: DecisionCaveat[];
  caveat_effect?: "withhold" | "soften" | null;
  caveat_rule?: string;
}
export interface FreeTrade {
  provenance?: Provenance;
  caveats?: DecisionCaveat[];
  caveat_effect?: "withhold" | "soften" | null;
  caveat_rule?: string;
}
export interface TradeEval {
  provenance?: Provenance;
  caveats?: DecisionCaveat[];
  caveat_effect?: "withhold" | "soften" | null;
  caveat_rule?: string;
}
export interface PlayerCard {
  provenance?: Provenance;
  caveats?: DecisionCaveat[];
  caveat_effect?: "withhold" | "soften" | null;
  caveat_rule?: string;
}
export interface AboutWindowGrade {
  mae: number;
  order: number;
  base_mae: number | null; // the simple baseline (quarterbacks: his own per-game record)
  base_order: number | null;
}
export interface AboutCheckedRow {
  position: string;
  next: {
    status: ProvenanceStatus;
    words: string;
    mae: number;
    order: number;
  } | null;
  later: {
    status: ProvenanceStatus;
    words: string;
    mae: number;
    order: number;
  } | null;
  next4: AboutWindowGrade | null;
  ros: AboutWindowGrade | null;
}
export interface AboutAnswer {
  versions?: {
    current: string;
    kd: string | null;
    published_at: string | null;
    published_words: string | null;
    list: {
      version: string;
      date: string;
      date_words: string;
      words: string;
    }[];
    by_week: string | null; // "weeks 1–3: v2.0; week 4: v3.0; weeks 5–18: v3.6"
    words: string;
  };
  checked?: {
    head: string;
    graded_on: string;
    rows: AboutCheckedRow[];
    not_graded: string[];
    windows_words: string;
    rule: string;
    useful?: {
      words: string;
      by_position: Record<
        string,
        {
          pairs: number;
          rate: number;
          base: number;
          seasons: number;
          useful: boolean;
        }
      >;
    };
  };
}
// ---- end IR-4

// ---- IS-1 (Wave I-S): a status that rarely plays (Doubtful) sits like a player who cannot play; the "Not playing" group
// in two labelled parts; a ranked Questionable player's label carries how often such players play
export interface NotPlaying {
  group?: "out" | "unlikely";
  group_label?: string;
  p_play?: number | null;
}
export interface PlayAvailability {
  p_play?: number | null;
  words?: string | null;
}
// ---- end IS-1

// ---- IT-2 (Wave I-T): the short rate words beside a flagged status on a ranked row
export interface PlayAvailability {
  short?: string | null;
}
// ---- end IT-2

// ---- IX-1 (Wave I-X), lf1.0: a game left early (docs/METRICS.md § "A game left early"; IX-2 and IX-3 read these)
/** The model's own forecast of his share of the team's targets this week: his projected targets / the projected targets
 * of his team's players the model projects that week (the live week's rows before each kickoff). RB / WR / TE. */
export interface ProjectedTargetShare {
  share: number; // 0-1: his projected targets / his team's projected starting quarterback's projected pass attempts (lf1.1, IX-6)
  targets: number; // his projected targets, one decimal
  team_attempts: number; // the projected starter's projected pass attempts, one decimal
  week: number;
  quarterback: string | null; // the projected starter's name
  words: string; // "7.9 of the 33.8 passes we project Joe Burrow to throw in week 5 (23%): the model's own forecast …"
}
export interface PlayerCard {
  projected_target_share?: ProjectedTargetShare | null; // null: no line, a QB, he sits, no starter's line this week
}
export interface GameRow {
  left_early?: boolean; // knowable when the game ended: his snaps fell to half his usual and he was hurt or had no touch after half-time
  left_early_reason?: string | null; // "15 snaps (20% of the team's; usually 94%); hurt on a play in the 2nd quarter[; then missed week 5]"
  on_field_target_share?: number | null; // his targets / the team's targets on the plays he was on the field
  on_field_carry_share?: number | null;
  on_field_basis?: "participation" | "snaps" | null; // participation: counted play by play (2016-2025); snaps: estimated (2026)
}
// ---- end IX-1
// ---- IX-3 (Wave I-X): Stats — the named views (each answers one question in at most eight columns) and the situation
// filter (GET /api/players?window=…&situation=trailing|close|leading)
export interface StatsViewDef {
  key: string;
  label: string;
  question: string;
  columns: string[];
}
export interface StatsPreset {
  views?: StatsViewDef[];
}
export interface StatsSituation {
  key: "trailing" | "close" | "leading";
  label: string; // "When trailing"
  means: string; // "his team behind by 9 or more"
  columns: string[]; // the columns split by situation; every other column is — with `reason`
  reason: string;
  min_plays: number; // under this many of his team's plays a share reads "too few to read"
}
export interface StatsFrame {
  views?: Record<string, StatsViewDef[]>;
  situation?: StatsSituation | null;
}
export interface StatsColumn {
  unsplit?: boolean; // the screen's mark under a situation: the column is not split by it (— with `reason`)
  situation?: string; // the screen's mark under a situation: split, read "when trailing"
}
// ---- end IX-3

// ---- IX-4 (Wave I-X): My Week — one matchup summary, the recommended lineup (and how it differs from the provider's),
// the starter rule on the calls it affects, the actions beyond the first three. Additive: declaration merging.
export interface MatchupGame {
  state: "before" | "live" | "final";
  line: string; // markdown: "Week 5 vs **X**: you project 125, they project 105." / "…: 118 to 117 expected."
  basis: string | null; // what the numbers are: "Each side's best lineup by our projections."
  chance: string | null; // "You're a slight favorite this week: 58%." (no second total)
  mine: number | null;
  theirs: number | null;
}
export interface Matchup extends MatchupGame {
  also?: MatchupGame[]; // a double header's other game(s)
  assumptions?: string | null;
}
export interface RecommendedRow extends LineupRow {
  key?: string | null;
  now_words?: string | null; // "In Sleeper now: Jefferson" — this row differs from the provider's lineup
  check_words?: string | null; // "Check who starts for Chicago before kickoff"
  by_call?: boolean; // a close call above put him in this slot
}
export interface Recommended {
  rows: RecommendedRow[];
  bench: LineupRow[];
  total: number | null; // the recommended starters' projections, summed
  best_total: number | null; // the best lineup on paper (lineup_value)
  known: boolean; // the provider's submitted lineup is known
  changes: number | null;
  words: string | null; // "Matches your Sleeper lineup." / "2 changes from your Sleeper lineup."
  platform_name: string;
}
export interface CallCaveat {
  effect: "withhold" | "soften";
  words: string | null;
  check_first: boolean;
}
export interface WeekAction {
  caveat?: CallCaveat | null;
}
export interface WinProbability {
  n_started?: number; // starters whose game has kicked off (or is in)
  opp_n_started?: number;
}
export interface MyWeek {
  matchup?: Matchup | null;
  recommended?: Recommended | null;
  more_actions?: WeekAction[];
}
// ---- end IX-4

// ---- IZ-1 (Wave I-Z): GET /api/record `history` — us against Sleeper on the weeks Sleeper still serves (hh1.0)
export interface RecordHistoryMeasure {
  ours: number | null;
  sleeper: number | null;
  diff: number | null;
  diff_lo: number | null;
  diff_hi: number | null;
  word: string | null;
  weeks: number | null;
  n: number | null;
  share?: number | null;
}
export interface RecordHistory {
  available: boolean;
  status: "unavailable" | "none" | "graded";
  sentence: string | null; // built from the table; "… not available right now." when it cannot be read
  caveat: string | null;
  rule?: string | null;
  scored_in?: string | null;
  ours?: string | null;
  weeks?: number | null;
  seasons?: string | null;
  by_position?: {
    position: string;
    word: string | null;
    error: RecordHistoryMeasure | null;
    order: RecordHistoryMeasure | null;
    close_calls: RecordHistoryMeasure | null;
    blend: string | null;
  }[];
}
export interface RecordAnswer {
  history?: RecordHistory | null;
}
// ---- end IZ-1

// ---- IZ-4 (Wave I-Z): a news line on the decision it affects (the feed's line, moved), and section 5's per player
export interface WeekAction {
  news?: ChangedLine[]; // at most two, the newest first
  news_more?: ChangedLine[]; // the rest, under "Why"
}
export interface ReviewLine {
  news?: ChangedLine[];
  news_more?: ChangedLine[];
}
export interface TradeEval {
  news?: Record<string, ChangedLine[]>; // sleeper id → the feed's newest item about him
}
// ---- end IZ-4
// ---- JA-1 (Wave J-A): Stats — a second stretch (`vs=`) and one stat week by week (`by=`) in the same answer
export interface StatsVs {
  window: StatsWindow; // B's weeks and label
  not_compared: string[]; // columns that cannot be compared (a role change, the value)
  players: Record<string, StatsRow>; // B's numbers by gsis_id (unknown fields left out); no entry = no game in B
}
export interface StatsByWeek {
  column: string;
  weeks: number[];
  reasons: Record<string, string>; // "bye" | "out" | "none" → words
  values: Record<string, (number | null)[]>;
  why: Record<string, (string | null)[]>;
  trend: Record<string, number | null>; // 1 up, 0 flat, -1 down (a straight line through his weeks); null under 2 weeks
}
export interface StatsFrame {
  vs?: StatsVs | null;
  byweek?: StatsByWeek | null;
}
// ---- end JA-1
// ---- JA-2 (Wave J-A): Compare over the weeks chosen — GET /api/compare/weeks?league&a&b&window&weeks&vs
export interface CompareWeeksCell {
  a: number | null; // the stretch chosen (A)
  b: number | null; // the other weeks (B), with vs
}
export interface CompareWeeks {
  season: number;
  window: StatsWindow;
  vs: StatsWindow | null;
  players: Record<
    string,
    {
      name: string | null;
      position: string | null;
      games: number;
      games_vs: number | null;
    }
  >;
  rows: {
    id: string;
    label: string;
    format: "int" | "dec1" | "pct";
    a: CompareWeeksCell;
    b: CompareWeeksCell;
  }[];
  note: string;
}
export const compareWeeksPath = (
  league: string,
  a: string,
  b: string,
  keys: URLSearchParams,
) => {
  const qs = new URLSearchParams({ league, a, b });
  for (const k of ["window", "weeks", "vs"])
    if (keys.get(k)) qs.set(k, keys.get(k)!);
  return `/api/compare/weeks?${qs.toString()}`;
};
// ---- end JA-2
// ---- JA-2: Matchups over the weeks chosen — /api/matchups/defense?…&window&weeks&vs adds `stretch`
export interface DefenseStretchCell {
  defense: string;
  position: string;
  games: number;
  ppg: number;
  rank: number | null; // among the defenses with two games or more; 1 = gives up the most
  few: boolean; // fewer than two games in the stretch
  vs_games?: number;
  vs_ppg?: number | null;
  vs_rank?: number | null;
  rank_change?: number | null; // B's rank − A's: positive = gives up more now
}
export interface DefenseStretch {
  weeks: [number, number];
  words: string;
  vs: [number, number] | null;
  vs_words: string | null;
  cells: DefenseStretchCell[];
  note: string;
}
export const defenseWeeksPath = (
  league: string,
  team: number | null,
  keys: URLSearchParams,
) => {
  const qs = new URLSearchParams({
    league,
    window: keys.get("window") ?? "season",
  });
  if (team != null) qs.set("team", String(team));
  for (const k of ["weeks", "vs"]) if (keys.get(k)) qs.set(k, keys.get(k)!);
  return `/api/matchups/defense?${qs.toString()}`;
};
// ---- end JA-2

// ---- JB-2 (Wave J-B): a close call says when Sleeper's pre-kickoff numbers lean the other way; the clean record week by week
export interface WeekAction {
  sleeper_lean?: string | null; // "Sleeper's numbers lean to Justin Jefferson. This season, on the 13 close calls …"
}
export interface ReviewLine {
  sleeper_lean?: string | null;
}
export interface RecordRow {
  pairs_neither_right?: number | null;
}
// ---- end JB-2

// ---- DY-1 (Iteration 39): the draft history and each manager's tendencies — GET /api/draft-intel?league=&team=
// (api/league_lab_api/draft_intel.py; the rules in src/league_lab/draft_intel.py)
export type DraftPosition = "RB" | "WR" | "QB" | "TE" | "other";
export type DraftArchetype =
  | "early_qb"
  | "early_te"
  | "rb"
  | "wr"
  | "late_qb"
  | "late_te"
  | "depth"
  | "flexible";
export interface DraftRecord {
  season: number;
  draft_id: string;
  league_id: string;
  type: string | null; // snake | linear | auction
  status: string | null;
  rounds: number;
  teams: number | null;
  picks: number; // keepers left out
  keepers: number;
  kind: "startup" | "rookie" | "redraft" | "auction";
  early_rounds: number; // rounds 1–5, or every round of a shorter draft; a rookie draft: its first half
  counted: boolean; // ---- DY-4: in the tendencies (a startup draft in a chain with rookie drafts is listed, not counted)
}
export interface DraftManager {
  user_id: string;
  display_name: string;
  team_name: string;
  you: boolean;
  in_league_now: boolean;
  seasons: number[];
  drafts: number;
  returning: boolean;
  picks: number;
  early: Record<DraftPosition, number>;
  early_total: number;
  early_share: Record<DraftPosition, number | null>;
  first_qb_round: Record<string, number | null>; // by season; null = never took one
  first_te_round: Record<string, number | null>;
  first_qb_median: number | null;
  first_te_median: number | null;
  opener: string | null; // "RB-RB" when the same two-position start in most of his drafts
  archetype: { key: DraftArchetype; label: string };
  tendency: string;
  repeat_picks: { player_name: string; seasons: number[] }[];
}
export interface DraftTakeaway {
  key: string;
  head: string;
  words: string;
}
export interface DraftIntel {
  available: boolean;
  reason?: "provider" | "no_draft";
  words?: string; // when not available
  league_id: string;
  league_name?: string | null;
  league_type?: "redraft" | "keeper" | "dynasty";
  scoring_label?: string | null;
  seasons?: number[];
  drafts?: DraftRecord[];
  total_picks?: number;
  kept?: number;
  teams?: number | null;
  returning?: { n: number; of: number };
  early_rounds?: number;
  basis?: "all" | "rookie"; // ---- DY-4: which drafts the tendencies are read from
  basis_words?: string;
  counted_drafts?: number;
  league_early?: Record<DraftPosition, number>;
  league_early_total?: number;
  league_mix?: Record<DraftPosition, number | null>;
  managers?: DraftManager[];
  timing?: {
    user_id: string;
    season: number;
    first_qb_round: number | null;
    first_te_round: number | null;
  }[];
  you?: DraftManager | null;
  roster_id?: number | null;
  takeaways?: DraftTakeaway[];
}
export const draftIntelPath = (league: string, team: number | null) =>
  `/api/draft-intel?league=${encodeURIComponent(league)}${team != null ? `&team=${team}` : ""}`;
// ---- end DY-1

// ---- PR 3 (ISAF Mobile Navigation): a dynasty team's draft picks (GET /api/team/picks; api/league_lab_api/team_picks.py,
// the rule in src/league_lab/pick_ownership.py). Ownership from the league's rounds and Sleeper's traded picks; a pick's
// number only from a confirmed order (else the round alone); an unplaceable or unread row is said (certain: false).
export type PickOrigin = "own" | "acquired" | "traded_away";
export interface TeamPick {
  season: number;
  round: number;
  round_label: string; // "3rd"
  pick_label: string; // "2027 3rd", or "2027 3.05" once the order is confirmed
  original_roster_id: number;
  owner_roster_id: number | null;
  previous_owner_roster_id: number | null;
  original_team: string | null;
  owner_team: string | null;
  previous_owner_team: string | null;
  traded: boolean;
  slot: number | null;
  pick_in_round: number | null;
  order_confirmed: boolean;
  certain: boolean;
  uncertain_reason: "unread" | "outside_settings" | "unknown_owner" | "conflict" | null;
  origin: PickOrigin;
  board_href: string; // the class board in the league's format
  film_href: string; // that class's film in the Film Room
}
export interface TeamPicksSeason {
  season: number;
  owned: number;
  own: number;
  acquired: number;
  traded_away: number;
  default: number;
  net: number;
}
export interface TeamPicks {
  league_id: string;
  league_name?: string | null;
  available: boolean;
  reason?: "not_dynasty" | "provider" | "no_rounds";
  words?: string | null;
  team?: number;
  team_name?: string;
  format?: RankFormat;
  format_words?: string;
  seasons?: number[];
  rounds?: number;
  rounds_from?: "league" | "draft";
  ownership_known?: boolean;
  owned?: TeamPick[];
  traded_away?: TeamPick[];
  by_season?: TeamPicksSeason[];
  issues?: string[];
}
export const teamPicksPath = (league: string, team: number) =>
  `/api/team/picks?league=${encodeURIComponent(league)}&team=${team}`;
// ---- end PR 3

// ---- DY-3 (Iteration 39): dynasty values from DynastyProcess (GET /api/dynasty; api/league_lab_api/dynasty.py)
export type DynastyFlavour = "1qb" | "sf";
// ---- DY-4: both trade calculators' `dynasty` block (api dynasty.trade_block): each side's total in the league's flavour
export interface DynastyTrade {
  flavour: DynastyFlavour;
  flavour_words: string;
  give: number | null; // null: nobody on either side has a value
  get: number | null;
  lean: "even" | "give" | "get" | null;
  words: string;
  players: Record<
    string,
    {
      name: string;
      position: string;
      value: number;
      ecr_pos: number | null;
      age: number | null;
    }
  >;
  unknown: string[]; // ids with no dynasty value (picks, defenses, the unvalued)
  source: DynastySource;
}
export interface DynastyRow {
  rank: number;
  fp_id: string;
  name: string;
  position: "QB" | "RB" | "WR" | "TE";
  team: string | null;
  age: number | null;
  draft_year: number | null;
  value: number | null; // in the flavour asked for
  ecr: number | null; // the experts' consensus rank in that flavour
  ecr_pos: number | null; // the experts' AVERAGE rank at his position (2.2): never a label
  pos_rank: number | null; // his place at his position in this list's order, one player a place
  value_1qb: number | null;
  value_sf: number | null;
  sleeper_id: string | null;
  gsis_id: string | null;
  rostered_by_roster_id: number | null;
  rostered_by_team: string | null;
  yours: boolean;
}
export interface DynastyRoster {
  roster_id: number;
  team_name: string | null;
  total: number;
  n_valued: number;
  n_players: number;
  top: { name: string; position: string; value: number | null } | null;
  rank: number;
  n_taxi?: number | null; // ---- MW-2: the taxi squad's size; null = the league has no taxi squad (or does not say)
  taxi_slots?: number | null; // ---- MW-2
}
export interface DynastyPick {
  rank: number;
  label: string;
  season: number;
  round: number;
  slot: number | null;
  tier: "early" | "mid" | "late" | null;
  value: number | null;
  ecr: number | null;
}
export interface DynastySource {
  name: string;
  url: string;
  derived_from: string;
  licence: string;
  scrape_date: string | null;
  date_words: string | null;
}
export interface Dynasty {
  available: boolean;
  reason?: "no_values";
  words?: string;
  league_id: string;
  league_name?: string;
  flavour?: DynastyFlavour;
  flavour_words?: string;
  league_flavour?: DynastyFlavour;
  flavour_reason?: string;
  position?: string;
  rows?: DynastyRow[];
  total?: number;
  rosters?: DynastyRoster[];
  ownership?: boolean;
  picks?: DynastyPick[];
  unmapped?: number;
  returned?: number; // players of the source's list left out: still in college
  source: DynastySource;
  you?: (DynastyRoster & { of: number; players: DynastyRow[] }) | null;
}
export interface PlayerCard {
  dynasty?:
    | (DynastyRow & {
        league_flavour: DynastyFlavour;
        flavour: DynastyFlavour;
        words: string;
        source: DynastySource;
      })
    | null;
}
export function dynastyPath(
  league: string,
  flavour: DynastyFlavour | null,
  team: number | null,
): string {
  const q = new URLSearchParams({ league });
  if (flavour) q.set("flavour", flavour);
  if (team !== null) q.set("team", String(team));
  return `/api/dynasty?${q.toString()}`;
}
// ---- end DY-3
// ---- DY-5 (Iteration 39): the dynasty rookie board (GET /api/rookies; api/league_lab_api/rookies.py; the loader
// src/league_lab/rookie_board.py): FantasyPros's rookie expert consensus as DynastyProcess publishes it, on this league
export interface Rookie {
  fp_id: string;
  name: string;
  position: "QB" | "RB" | "WR" | "TE";
  team: string | null; // null before the NFL draft
  ecr: number | null; // the consensus rank (the experts' average)
  sd: number | null;
  best: number | null;
  worst: number | null;
  rank_delta: number | null;
  owned_avg: number | null; // per cent rostered across the hosts the page reports
  scrape_date: string | null;
  sleeper_id: string | null;
  gsis_id: string | null;
  mapped: boolean; // the id table knows him (a link, an owner); a prospect usually is not
  rank: number;
  pos_rank: number;
  rostered_by_roster_id: number | null;
  rostered_by_team: string | null;
  yours: boolean;
}
export interface Rookies {
  available: boolean;
  reason?: "no_board";
  words?: string;
  league_id: string;
  league_name?: string;
  position?: string;
  class_year?: number | null;
  stage?: "pre_draft" | "post_draft" | null;
  stage_words?: string;
  class_words?: string;
  fa_share?: number | null;
  rows?: Rookie[];
  total?: number;
  n_rookies?: number;
  by_position?: Record<"QB" | "RB" | "WR" | "TE", number>;
  unmapped?: number;
  returned?: number; // players of the source's list left out: still in college
  rostered?: number | null;
  ownership?: boolean;
  source: DynastySource;
  you?: { roster_id: number; rookies: Rookie[]; n: number } | null;
}
export const rookiesPath = (league: string, team: number | null) =>
  `/api/rookies?league=${encodeURIComponent(league)}${team != null ? `&team=${team}` : ""}`;
// ---- end DY-5
// ---- DY-7 (Iteration 39): our prospect board — the next draft class seeded from college production, ranked by hand
// (GET /api/prospects; api/league_lab_api/prospects.py; the table scripts/hosted_prospects.sql; docs/DYNASTY.md § 4b)
// ---- DY-9: the outside rookie rankings on a row (null: no source ranks him). A provider's own ranks (src, nfl) and the
// spread (best/worst/sd) are present only once its terms were checked (the API leaves them out otherwise)
export type RankFormat = "1qb" | "superflex";
export interface ConsensusRank {
  rank: number | null; // null: no source in this format ranks him (never the worst rank)
  score: number | null;
  n: number | null; // sources ranking him
  of: number | null; // sources that apply to the format
  best?: number | null;
  worst?: number | null;
  sd?: number | null;
}
export interface ProspectRanks {
  "1qb": ConsensusRank | null;
  superflex: ConsensusRank | null;
  nfl: number | null; // Ultimate Big Board's NFL draft rank (shown only once checked)
  src: Record<string, Partial<Record<RankFormat, number>>>;
}
export interface RankingSource {
  source_id: string;
  name: string;
  url: string | null;
  formats: string[]; // "1qb" | "superflex" | "nfl_draft"
  kind: "fantasy_rookie" | "nfl_draft";
  in_consensus: string[];
  shown: boolean; // its own ranks are on the page (its terms checked)
}
export interface ProspectRankings {
  available: boolean;
  words?: string;
  snapshot_date?: string;
  snapshot_words?: string | null;
  methodology?: string;
  players?: number;
  ranked?: Record<RankFormat, number>;
  off_board?: number;
  sources?: RankingSource[];
  disclosure?: string;
  method_words?: string[];
}
// ---- end DY-9
export interface Prospect {
  id?: string; // DY-9: the row's key — the athlete id, or "rk:<name|pos>" for a ranked player with no board row
  on_board?: boolean; // DY-9: false: ranked by outside sources, not on our board (no college line)
  rk?: ProspectRanks | null; // DY-9
  athlete_id: string | null; // the ESPN athlete id (null: a ranked player with no board row, DY-9) (cfbfastR-data's key)
  name: string;
  position: "QB" | "RB" | "WR" | "TE";
  school: string;
  conference: string | null;
  level: "FBS" | "FCS" | "other" | null;
  year: number | null;
  year_word: string | null; // SO · JR · SR
  eligible: string | null; // "yes" | "if redshirted"
  height_in: number | null;
  height_words: string | null;
  weight_lb: number | null;
  headshot_url: string | null;
  season: number | null;
  // the season's line, one source for every number of it; null: unknown (no line, or a number its source misses), never 0
  stats_source?: "box" | "play" | null; // box scores · play-by-play · no line (undefined: an older API)
  team_games?: number | null; // his team's completed games
  box_games?: number | null; // …of those, the games whose box score we have
  games: number | null;
  pass_cmp: number | null;
  pass_att: number | null;
  pass_yds: number | null;
  pass_td: number | null;
  pass_int: number | null;
  rush_att: number | null;
  rush_yds: number | null;
  rush_td: number | null;
  rec: number | null;
  rec_yds: number | null;
  rec_td: number | null;
  points: number | null; // the season's half-PPR points
  ppg: number | null;
  seed_rank: number | null; // production order, players with box scores only
  seed_pos_rank: number | null;
  our_rank: number | null; // null = not ranked by us yet
  tier: string | null;
  notes: string | null;
  fp_id: string | null;
  sleeper_id: string | null;
  youtube_id: string | null; // his highlight tape on YouTube (the 11-character id; the page embeds it when his row is opened)
  film?: number; // DY-8: approved videos of him in the film library (0: none; the list comes from prospectFilmPath)
  reel?: { season: number; video_id: string } | null; // DY-11: the featured season reel (college_log.featured), all seasons
  film_games?: number; // DY-11: distinct games with player-specific film, all seasons
  updated: string | null; // the day a hand column last changed
  rank: number | null; // the board's order: our ranks first, then the seed
  pos_rank: number | null;
  ranked: boolean;
  line: string; // the season in a few words
}
export interface ProspectSource {
  name: string;
  url: string;
  licence: string;
  attribution: string;
  files: string[];
  season?: number | null;
}
export interface Prospects {
  available: boolean;
  classes?: number[]; // DY-10: the classes on the board, newest first (the class picker)
  reason?: "no_table" | "empty";
  words?: string;
  class_year: number | null;
  season?: number | null;
  position?: string;
  rows?: Prospect[];
  total?: number;
  n_ranked?: number;
  by_position?: Record<"QB" | "RB" | "WR" | "TE", number>;
  by_level?: Record<"FBS" | "FCS" | "other", number>;
  seeded_at?: string | null;
  seeded_words?: string | null;
  ranked_at?: string | null;
  ranked_words?: string | null;
  method_words?: string;
  scoring_words?: string;
  caveats?: string[];
  rankings?: ProspectRankings; // DY-9
  source: ProspectSource;
}
export const prospectsPath = (classYear: number | null) =>
  `/api/prospects${classYear != null ? `?class_year=${classYear}` : ""}`;
/** One prospect's row alone (the class's facts beside it): a profile opened directly does not read the whole class. */
export const prospectPath = (classYear: number, id: string) => `/api/prospects?class_year=${classYear}&player=${encodeURIComponent(id)}`;
export const PROSPECT_CLASSES = "/api/prospects/classes"; // the class menu
// ---- end DY-7

// ---- DY-8 (Iteration 39): the film library — approved YouTube film of a prospect, read on demand when his sheet opens
// (GET /api/prospects/{class_year}/{athlete_id}/film; api/league_lab_api/prospects.py; scripts/hosted_film.sql)
export interface FilmMarker {
  start_s: number;
  label: string;
  at: string; // "3:51"
  game_id?: string | null; // DY-8b: the game a chapter of a multi-game upload shows
  watch_url?: string | null; // DY-8b: the watch link at this second (&t={s}s)
}
export interface FilmItem {
  video_id: string;
  kind: "pin" | "film"; // pin: the board's hand-picked tape, always first
  section: "highlights" | "game" | "season" | "condensed" | "other"; // DY-8b: + season; DY-11 (college): + condensed (a team broadcast), other (unresolved)
  title: string | null; // the uploader's title (null for a pin the library has not seen)
  channel: string | null;
  channel_url: string | null;
  published: string | null;
  length: string | null;
  season: number | null;
  phase: "regular" | "post" | "pre" | null;
  opponent: string | null;
  scope: "game" | "season" | "multi_game" | null;
  coverage: string | null;
  coverage_words: string | null; // "Every target, as the uploader describes it" until the editor verified it
  verified: boolean;
  embed: boolean; // false: a link to YouTube only, never an iframe
  watch_url: string;
  markers: FilmMarker[];
  // ---- DY-8b (docs/FILM_ROOM.md: one FilmItem on every surface; additive, so the prospect answer still fits)
  channel_id?: string | null;
  duration_s?: number | null;
  level?: "college" | "nfl";
  player?: FilmPlayerRef;
  week?: number | null;
  game_id?: string | null;
  game_date?: string | null;
  team?: string | null; // the player's team at game time (NFL) or school (college)
  embed_url?: string | null;
  // ---- DY-11 (docs/COLLEGE_FILM.md § 3): the clip's classification (the uploader's words, never a fact), why it was
  // matched to its game, and the game's local date (null when absent)
  clip_kind?: CollegeClipKind | null;
  match_reason?: string | null;
}
export interface FilmPlayerRef {
  gsis_id: string | null;
  class_year: number | null;
  athlete_id: string | null;
  name: string;
  position: string | null;
  team?: string | null;
  school?: string | null;
}
export interface ProspectFilm {
  available: boolean;
  reason?: "no_table" | "no_player";
  words: string | null;
  class_year: number;
  athlete_id: string;
  items: FilmItem[];
  highlights?: number;
  game?: number;
}
export const prospectFilmPath = (classYear: number, athleteId: string) =>
  `/api/prospects/${classYear}/${encodeURIComponent(athleteId)}/film`;
// ---- end DY-8

// ---- DY-8b: the Film Room (GET /api/film) and an NFL player's film (GET /api/player/{gsis}/film); docs/FILM_ROOM.md
export type FilmLevel = "nfl" | "college";
export type FilmType = "highlights" | "game" | "season";
export interface FilmQuery {
  level: FilmLevel;
  season?: number | null;
  week?: number | null;
  position?: string | null;
  player?: string | null;
  q?: string | null;
  type?: FilmType | null;
  channel?: string | null;
  page?: number;
  per_page?: number;
}
export interface FilmList {
  available: boolean;
  level: FilmLevel;
  items: FilmItem[];
  total: number;
  page: number;
  per_page: number;
  facets: { seasons: number[]; weeks: number[]; positions: string[]; channels: { channel_id: string; channel: string }[] };
  latest: { season: number; week: number } | null;
  words: string | null;
}
export interface PlayerFilm {
  available: boolean;
  gsis_id: string;
  season: number | null;
  seasons: number[];
  items: FilmItem[];
  games: Record<string, string[]>; // game_id → video ids
  college: { class_year: number; athlete_id: string; path: string } | null;
  words: string | null;
}
export function filmListPath(f: FilmQuery): string {
  const qs = new URLSearchParams({ level: f.level });
  const put = (k: string, v: string | number | null | undefined) => {
    if (v !== null && v !== undefined && v !== "") qs.set(k, String(v));
  };
  put("season", f.season);
  put("week", f.week);
  put("position", f.position);
  put("player", f.player);
  put("q", f.q?.trim());
  put("type", f.type);
  put("channel", f.channel);
  if (f.page && f.page > 1) put("page", f.page);
  put("per_page", f.per_page);
  return `/api/film?${qs.toString()}`;
}
export const playerFilmPath = (gsis: string, season?: number | null) =>
  `/api/player/${encodeURIComponent(gsis)}/film${season ? `?season=${season}` : ""}`;
export interface GameRow {
  game_id?: string | null; // DY-8b: the game's key (nflverse game_id), to pair a game with its film
}
// ---- end DY-8b

// ---- DY-2 (Iteration 39): the season recap, built on demand from Sleeper — GET /api/recap?league=&team=
// (api/league_lab_api/recap.py; the rules in src/league_lab/recap.py; docs/DYNASTY.md § 5). Every section carries
// its own `available` and, where player points are needed, a `basis`: a thing Sleeper did not carry is said, never 0.
export interface RecapTeam {
  roster_id: number;
  team_name: string;
  manager_name: string | null;
  user_id: string | null;
}
export interface RecapStandingRow extends RecapTeam {
  wins: number;
  losses: number;
  ties: number;
  games: number;
  points_for: number | null;
  points_against: number | null;
  avg_points: number | null;
  stddev_points: number | null;
  best_week: number | null;
  worst_week: number | null;
  all_play_wins: number;
  all_play_losses: number;
  all_play_ties: number;
  all_play_pct: number | null;
  expected_wins: number | null;
  luck_wins: number | null;
  standing: number;
}
export interface RecapGame {
  roster_id: number;
  team_name: string | null;
  week: number;
  points: number;
  opponent_roster_id?: number;
  opponent_team_name: string | null;
  opponent_points: number;
  margin: number;
}
export interface RecapSection {
  available: boolean;
  reason?: string;
  words?: string;
  basis?: string;
  basis_words?: string;
}
export interface RecapStandings extends RecapSection {
  rows: RecapStandingRow[];
  weeks?: number;
}
export interface RecapChaos extends RecapSection {
  highest_week?: RecapGame;
  lowest_week?: RecapGame;
  closest_game?: RecapGame | null;
  biggest_blowout?: RecapGame | null;
  luckiest?: RecapStandingRow | null;
  unluckiest?: RecapStandingRow | null;
  steadiest?: RecapStandingRow | null;
  wildest?: RecapStandingRow | null;
  all_scores?: number[];
}
export interface RecapPickup {
  roster_id: number;
  team_name: string;
  sleeper_player_id: string;
  player_name: string;
  position: string;
  kind: "waiver" | "free_agent";
  bid: number | null;
  week: number;
  points_after: number | null;
}
export interface RecapWaiverRow extends RecapTeam {
  claims: number;
  free_agent_adds: number;
  drops: number;
  faab_spent: number;
  biggest_bid: {
    bid: number;
    sleeper_player_id: string;
    player_name: string;
    week: number;
  } | null;
}
export interface RecapWaivers extends RecapSection {
  rows: RecapWaiverRow[];
  moves?: number;
  biggest_bid?:
    | (RecapWaiverRow["biggest_bid"] & { roster_id: number; team_name: string })
    | null;
  best_pickups?: RecapPickup[];
  pickups_basis?: "players_points" | "none";
  most_active?: RecapWaiverRow | null;
}
export type RecapPosition = "QB" | "RB" | "WR" | "TE" | "K" | "DEF";
export interface RecapPositionRow extends RecapTeam {
  total: number | null;
  QB: number | null;
  RB: number | null;
  WR: number | null;
  TE: number | null;
  K: number | null;
  DEF: number | null;
  other: number | null;
  shares: Record<RecapPosition, number | null>;
}
export interface RecapPositions extends RecapSection {
  rows: RecapPositionRow[];
  leaders?: Partial<
    Record<
      RecapPosition,
      { roster_id: number; team_name: string; points: number | null }
    >
  >;
}
export interface RecapPlayer {
  sleeper_player_id: string;
  player_name: string;
  position: string;
  points: number | null;
  share?: number | null;
  roster_id?: number;
  team_name?: string | null;
  split?: { roster_id: number; team_name: string | null; points: number }[] | null; // he scored for more than one team
}
export interface RecapMvp extends RecapSection {
  rows: (RecapTeam & { player: RecapPlayer | null })[];
  top: RecapPlayer[];
}
export interface RecapPick {
  pick_no: number | null;
  round: number | null;
  roster_id: number | null;
  user_id: string | null;
  manager_name: string | null;
  team_name: string | null;
  sleeper_player_id: string;
  player_name: string;
  position: string;
  franchise: string | null; // the roster's team today
  points_since: number | null;
  points_rank: number | null;
  points_slots: number | null; // pick number − place in the class by points: positive is a steal
  dynasty_value: number | null; // DynastyProcess today, the league's flavour; null = the market does not list him
  valued: boolean;
  value_rank: number | null;
  value_slots: number | null;
  rank: number; // by the lens in use
  slots: number;
  hit: boolean;
  season: number;
  slot_bucket?: string; // which part of the draft the pick came from (r1a, r1b, r2, ...)
  value_over_slot?: number | null; // value today − the going rate of that bucket in this league (value lens)
}
export interface RecapDraft {
  draft_id: string;
  season: number;
  rounds: number | null;
  picks: number;
  available: boolean;
  reason?: string;
  words: string;
  seasons_counted: number[];
  has_points?: boolean;
  rows: RecapPick[];
  steals?: RecapPick[];
  busts?: RecapPick[];
  best?: RecapPick[];
}
export interface RecapFranchise {
  roster_id: number;
  team_name: string | null; // the team today
  manager_name: string | null;
  managers: { name: string; seasons: number[] }[]; // everyone who picked for this roster
  drafts: number;
  picks: number;
  avg_slots: number | null; // by the lens in use
  avg_value_slots: number | null;
  avg_points_slots: number | null;
  dynasty_value: number | null;
  value_per_pick: number | null; // the haul per pick (rewards early picks); its own league rank beside it
  avg_pick: number | null;
  avg_value_over_slot: number | null; // the overall grade with a value feed: value today over the slot's going rate, per pick
  rank_by_value_per_pick: number | null;
  rank_by_hit_rate: number | null;
  rank_by_value_over_slot: number | null;
  rank_by_slots: number;
  valued: number;
  hits: number;
  hit_rate: number | null;
  r1_picks: number;
  r1_hits: number;
  best_pick: RecapPick | null;
  worst_pick: RecapPick | null;
  rank: number;
  grade: "A" | "B" | "C" | "D" | "F";
}
export interface RecapRookieDrafts extends RecapSection {
  lens?: "value" | "points";
  lens_words?: string;
  drafts: RecapDraft[];
  franchises: RecapFranchise[];
  best_rookies: RecapPick[];
  seasons_counted?: number[];
  n_drafts?: number;
  n_graded?: number;
  overall?: "value_over_slot" | "slots"; // what rank and grade are by
  slot_rates?: RecapSlotRate[]; // the going rate of each part of the draft, from this league's own picks
}
export interface RecapSlotRate {
  bucket: string;
  label: string;
  picks: number;
  rate: number;
}
export interface RecapTradeSide {
  roster_id: number;
  team_name: string;
  players: {
    sleeper_player_id: string;
    player_name: string;
    position: string;
  }[];
  picks: {
    season: string;
    round: number | null;
    original_roster_id: number | null;
  }[];
  points_since: number | null;
  dynasty_value?: number | null;
  unvalued?: number;
}
export interface RecapTrade {
  transaction_id: string;
  week: number;
  created: number | null;
  sides: RecapTradeSide[];
  hindsight_winner_roster_id: number | null;
  hindsight_winner_team_name: string | null;
}
export interface RecapTrades extends RecapSection {
  rows: RecapTrade[];
  n?: number;
  by_team?: { roster_id: number; team_name: string | null; trades: number }[];
}
export interface RecapShame extends RecapSection {
  worst_week?: RecapGame;
  heaviest_loss?: RecapGame | null;
  robbed?: RecapGame | null;
  luckiest_win?: RecapGame | null;
  bench?: RecapSection & {
    rows?: {
      roster_id: number;
      team_name: string | null;
      left_on_bench: number;
    }[];
  };
}
export interface RecapSeasonRow extends RecapTeam {
  wins: number;
  losses: number;
  ties: number;
  points_for: number | null;
  points_against: number | null;
  champion: boolean;
  finish: number;
}
export interface RecapSeason {
  season: number;
  league_id: string;
  name: string | null;
  status: string | null;
  champion_roster_id: number | null;
  champion_known: boolean;
  champion_team_name: string | null;
  rows: RecapSeasonRow[];
}
export interface RecapAllTime {
  roster_id: number; // the franchise: Sleeper keeps the roster across seasons
  manager_name: string | null;
  team_name: string | null; // the team today
  managers: { name: string; seasons: number[] }[];
  wins: number;
  losses: number;
  ties: number;
  seasons: number;
  titles: number;
  best_finish: number | null;
  points_for: number | null;
  win_pct: number | null;
}
export interface RecapHistory extends RecapSection {
  seasons: RecapSeason[];
  all_time: RecapAllTime[];
  n_seasons?: number;
}
export interface RecapSuperlative {
  title: string;
  roster_id: number | null;
  team_name: string | null;
  why: string;
}
export interface Recap {
  available: boolean;
  reason?: "no_weeks" | "provider";
  words?: string;
  league_id: string;
  league_name?: string | null;
  season?: number | null;
  status?: string | null;
  weeks_scored?: number[];
  playoff_week_start?: number | null;
  regular_season_done?: boolean;
  teams?: number;
  roster_id?: number | null;
  you?: Partial<RecapTeam> | null;
  standings?: RecapStandings;
  chaos?: RecapChaos;
  waivers?: RecapWaivers;
  positions?: RecapPositions;
  mvp?: RecapMvp;
  rookie_drafts?: RecapRookieDrafts;
  trades?: RecapTrades;
  shame?: RecapShame;
  history?: RecapHistory;
  superlatives?: RecapSuperlative[];
  values_source?: {
    name: string;
    url: string;
    scrape_date: string | null;
    flavour: string;
  } | null;
  on_demand?: {
    weeks_fetched: number[];
    transaction_rounds: number;
    seasons_in_chain: number;
    prior_seasons_with_weeks: number;
    seconds: number;
  };
}
export const recapPath = (league: string, team: number | null) =>
  `/api/recap?league=${encodeURIComponent(league)}${team != null ? `&team=${team}` : ""}`;
// ---- end DY-2

// ---- DY-8b round 3 · Film Room groups (web: the Film Room worker; docs/FILM_ROOM.md § "Round 3 contract").
// GET /api/film/groups: filters → eligibility → grouping → count → page; one row per player-game (or season reel,
// multi-game cut, unresolved upload). Additive: /api/film stays usable. Facet lists are read leniently (a plain value or
// {key, label}) so a facet that gains a label needs no change here.
export type FilmPlayback = "confirmed" | "untested" | "restricted" | "unavailable";
export type FilmRoomItem = FilmItem & {
  source_priority?: number | null; // lower leads (Curtain Call Replays = 10)
  playback?: FilmPlayback | null;
  angle?: "all22" | "broadcast" | "endzone" | null;
  tags?: string[] | null; // e.g. ["qb_concepts"]
  group_key?: string | null;
};
export type FilmGroupKind = "game" | "condensed" | "season" | "multi_game" | "video"; // DY-11: condensed = a college team broadcast of one game
export interface FilmGroup {
  key: string; // n:{gsis}:{season}:{phase}:{game_id} · c:{class}:{athlete}:{season}:{game_id} · s:… · v:…
  kind: FilmGroupKind;
  player: FilmPlayerRef;
  season: number | null;
  phase: "regular" | "post" | "pre" | null;
  week: number | null;
  game_id: string | null;
  game_date: string | null;
  team: string | null; // team (NFL) or school (college) at game time
  opponent: string | null;
  stat_line: string | null;
  videos: number; // distinct uploads in the group
  lead: FilmRoomItem;
  sources: FilmRoomItem[]; // ≤ 12: priority, playable first, coverage match, newest, video_id
}
export type FilmFacetOption = string | number | { key: string | number; label?: string | null; n?: number | null };
export interface FilmGroupFacets {
  seasons: number[];
  weeks: number[];
  positions: string[];
  channels: { channel_id: string; channel: string }[];
  opponents?: FilmFacetOption[];
  schools?: FilmFacetOption[];
  class_years?: FilmFacetOption[];
  coverages?: FilmFacetOption[];
  players?: FilmPlayerRef[]; // optional: the selector falls back to search / the board when absent
}
export type FilmScope = "all" | "my_team" | "watchlist" | "free_agents" | "opponent";
export interface FilmCounts {
  groups: number;
  videos: number;
  games: number;
  reels: number;
}
export interface FilmGroups {
  available: boolean;
  level: FilmLevel;
  groups: FilmGroup[];
  total_groups: number;
  total_videos: number;
  total_games?: number; // PR 1: distinct games among the groups (n: / c: keys)
  total_reels?: number; // PR 1: season and multi-game reels among the groups (s: keys)
  page: number;
  per_page: number;
  facets: FilmGroupFacets;
  latest: { season: number; week: number } | null;
  week_was_auto: boolean;
  filters?: Record<string, unknown>;
  empty_hint?: { kind?: string; words?: string | null; week?: string | number | null } | string | null;
  all_weeks?: FilmCounts | null; // PR 1: the same filters and scope without the week (NFL, an answer with a week)
  scope_week?: number | null; // the week "My opponent" is read for
  words?: string | null;
}
export interface FilmGroupsQuery {
  level: FilmLevel;
  season?: number | null;
  week?: number | null;
  auto_week?: boolean;
  position?: string | null;
  player?: string | null; // gsis id, or CLASS:ATHLETE
  q?: string | null;
  type?: FilmType | null;
  channel?: string | null;
  opponent?: string | null;
  school?: string | null;
  class_year?: number | null;
  phase?: string | null;
  coverage?: string | null;
  scope?: FilmScope | null;
  league?: string | null;
  team?: number | null;
  page?: number;
  per_page?: number;
}
export function filmGroupsPath(f: FilmGroupsQuery): string {
  const qs = new URLSearchParams({ level: f.level });
  const put = (k: string, v: string | number | null | undefined) => {
    if (v !== null && v !== undefined && v !== "") qs.set(k, String(v));
  };
  put("season", f.season);
  put("week", f.week);
  if (f.auto_week && f.week != null) put("auto_week", 1);
  put("position", f.position);
  put("player", f.player);
  put("q", f.q?.trim());
  put("type", f.type);
  put("channel", f.channel);
  put("opponent", f.opponent);
  put("school", f.school);
  put("class_year", f.class_year);
  put("phase", f.phase);
  put("coverage", f.coverage);
  if (f.scope && f.scope !== "all") {
    put("scope", f.scope);
    put("league", f.league);
    put("team", f.team);
  }
  if (f.page && f.page > 1) put("page", f.page);
  put("per_page", f.per_page);
  return `/api/film/groups?${qs.toString()}`;
}
// ---- end DY-8b round 3 · Film Room groups
// ---- DY-8b round 3 · the player card's film (docs/FILM_ROOM.md "Round 3 contract"; owner: the card worker). Read
// through a structural view so the FilmItem fields another block adds (source_priority, playback, …) never clash.
/** The round-3 fields of a FilmItem, as the card reads them (all optional: an older answer lacks them). */
export interface FilmItemR3Fields {
  source_priority?: number | null;
  playback?: FilmPlayback | null;
  angle?: string | null;
  tags?: string[] | null;
  group_key?: string | null;
}
/** GET /api/player/{gsis}/film/line?game_id=&league= — the game's box score beside its film (ISAF data, the marts). */
export interface FilmLineMetric {
  key: string;
  label: string;
  game: number | null; // null: unavailable (an em dash), 0: a real zero
  season_avg: number | null;
  n?: number; // the games the average covers
}
export interface FilmLine {
  position: string | null;
  scoring: { league: string | null; name: string | null; reference: boolean } | null; // the scoring both columns are in
  game_id: string;
  season: number | null;
  phase: string | null;
  sample_n: number | null; // the appearances averaged (the selected game included)
  sample_words?: string | null;
  metrics: FilmLineMetric[];
  words: string | null;
}
export const filmLinePath = (gsis: string, gameId: string, league: string) =>
  `/api/player/${encodeURIComponent(gsis)}/film/line?game_id=${encodeURIComponent(gameId)}&league=${encodeURIComponent(league)}`;
// ---- end DY-8b round 3 · the player card's film

// ---- DY-11: the college game log and the College Film Room (docs/COLLEGE_FILM.md § 3; owner of the API: the API worker)
export type CollegeClipKind = "season_reel" | "partial_season" | "player_game" | "condensed_game" | "unresolved";
export type CollegeLineKey = "rec" | "rec_yds" | "rec_td" | "rush_att" | "rush_yds" | "rush_td" | "pass_cmp_att" | "pass_yds" | "pass_td" | "pass_int";
export type CollegeExtraKey = "targets" | "rec_long" | "rush_att" | "rush_yds" | "rush_td" | "rec" | "rec_yds" | "rec_td";
/** One game's box numbers: null = not in the box score (never shown as 0); 0 = a real zero. */
export interface CollegeStats {
  rec: number | null;
  rec_yds: number | null;
  rec_td: number | null;
  rec_long: number | null;
  targets: number | null;
  rush_att: number | null;
  rush_yds: number | null;
  rush_td: number | null;
  rush_long: number | null;
  pass_cmp: number | null;
  pass_att: number | null;
  pass_yds: number | null;
  pass_td: number | null;
  pass_int: number | null;
  pass_cmp_att?: string | null; // "9/13" (the API's own words for the QB line)
}
export type CollegeGameStatus = "played" | "no_stats" | "upcoming" | "dnp";
export interface CollegeLogRow {
  game_id: string;
  date: string | null; // YYYY-MM-DD, America/New_York
  kickoff_at: string | null;
  week: number | null;
  phase: "regular" | "post" | null;
  round: string | null; // "Big Ten Championship", "CFP Quarterfinal · Cotton Bowl"
  home_away: "home" | "away" | "neutral" | null;
  opponent: string | null;
  opponent_id: string | null;
  school: string | null;
  status: CollegeGameStatus | null; // null: no schedule (stats_available false)
  status_words?: string | null; // Final | No stat line | Upcoming | Result pending | DNP (the API's words; preferred)
  result: { outcome: "W" | "L" | "T"; team_points: number; opp_points: number } | null;
  stats: Partial<CollegeStats> | null;
  film: {
    lead: FilmRoomItem | null;
    sources: FilmRoomItem[]; // player-specific, the API's order
    condensed: FilmRoomItem[]; // team broadcasts: only under "Condensed game"
    player_videos: number;
    condensed_videos: number;
  };
}
export interface CollegeLogSeason {
  season: number;
  schools: string[];
  has_reel: boolean;
  games_with_film: number;
  games_with_stats: number;
  schedule_games: number;
}
export interface CollegeLog {
  available: boolean;
  class_year: number;
  athlete_id: string;
  player: { name: string; position: string | null; school: string | null; class_year: number; athlete_id: string; path: string | null };
  seasons: CollegeLogSeason[]; // newest first
  season: number | null; // the season shown
  season_explicit: boolean;
  featured: { season: number; item: FilmRoomItem; alternates: FilmRoomItem[]; link_only?: boolean } | null;
  older_reel: { season: number; item: FilmRoomItem } | null; // a selected season without a reel: an explicitly dated older reel
  newer_game_log: { season: number; games_with_film: number } | null;
  totals: {
    season: number;
    games_with_stats: number;
    stats: Partial<CollegeStats>;
    source: { name: string; url: string | null; licence: string | null; words: string | null } | null;
  } | null;
  line: CollegeLineKey[];
  extra: CollegeExtraKey[];
  rows: CollegeLogRow[]; // chronological
  counts: { schedule_games: number; games_with_stats: number; games_with_film: number; player_uploads: number; condensed_uploads: number; unresolved: number };
  other_film: FilmRoomItem[]; // unresolved and partial-season clips of this season
  stats_available: boolean;
  film_available: boolean;
  words: string | null;
}
export const collegeLogPath = (classYear: number, athleteId: string, season?: number | null) =>
  `/api/prospects/${classYear}/${encodeURIComponent(athleteId)}/log${season ? `?season=${season}` : ""}`;

/** GET /api/film/prospects: the College Film Room's landing, one result per prospect × playing season with film. */
export interface FilmProspectSeason {
  player: FilmPlayerRef & { path?: string | null }; // path: the prospect's page
  consensus_rank?: number | null; // the ISAF superflex consensus (null: not ranked)
  school: string | null;
  season: number;
  reel: FilmRoomItem | null;
  games_with_film: number;
  uploads: number;
  log_path: string | null; // the API path of his log for that season
}
export interface FilmProspects {
  available: boolean;
  items: FilmProspectSeason[];
  total: number;
  page: number;
  per_page: number;
  facets: { class_years: FilmFacetOption[]; positions: string[]; schools: FilmFacetOption[]; seasons: number[] };
  words?: string | null;
}
export interface FilmProspectsQuery {
  class_year?: number | null;
  position?: string | null;
  school?: string | null;
  season?: number | null;
  q?: string | null;
  page?: number;
  per_page?: number;
}
export function filmProspectsPath(f: FilmProspectsQuery): string {
  const qs = new URLSearchParams();
  const put = (k: string, v: string | number | null | undefined) => {
    if (v !== null && v !== undefined && v !== "") qs.set(k, String(v));
  };
  put("class_year", f.class_year);
  put("position", f.position);
  put("school", f.school);
  put("season", f.season);
  put("q", f.q?.trim());
  if (f.page && f.page > 1) put("page", f.page);
  put("per_page", f.per_page);
  const s = qs.toString();
  return `/api/film/prospects${s ? `?${s}` : ""}`;
}
// ---- end DY-11
// ---- MW-2 (ISAF mobile navigation, PR 2 · "Give Week the right context"): where the team stands, above the matchup
// (GET /api/my-week `context`; api/league_lab_api/week_context.py). `label` comes from the bracket's actual round
// ("Playoff semifinal", "Consolation", "Playoff bye"), else rank and field size ("5th of 10 · 4 playoff spots"), else
// null (the settings unknown: no guess). `eliminated` is true only when the bracket says so — never from rank.
export interface WeekTradeDeadline {
  week: number | null;
  state: "open" | "this_week" | "closed" | "none";
  words: string;
}
export interface WeekContext {
  phase: "regular" | "playoffs" | "offseason" | null;
  label: string | null;
  source: "bracket" | "standings" | "season" | null;
  bracket: "winners" | "losers" | null;
  bye: boolean;
  eliminated: boolean;
  season_over: boolean;
  league_type: "redraft" | "keeper" | "dynasty" | null;
  rank: number | null;
  of: number | null;
  tied: boolean;
  playoff_teams: number | null;
  playoff_week_start: number | null;
  bracket_round: number | null;
  bracket_missing: boolean;
  trade_deadline: WeekTradeDeadline | null;
  why_no_label: string | null;
}
export interface MyWeek {
  context?: WeekContext | null;
  league_type?: "redraft" | "keeper" | "dynasty" | null;
}
// ---- end MW-2

// ---- MS-1 (My Season, Release 1): what changed your season? GET /api/recap/mine?league=&team= and POST
// /api/recap/replay (docs/MY_SEASON.md — the contract). Hindsight only: every replay is on actual scores.
export type SeasonStoryKey = "lineup" | "rookies" | "depth";
export interface SeasonStory {
  key: SeasonStoryKey;
  headline: string;
  figures: { label: string; value: string }[]; // ≤ 3
  tags: string[];
  caveat: string | null;
  action: { label: string; story: SeasonStoryKey };
}
export type SeasonPostseason = "eliminated" | "alive" | "champion" | "out" | "unknown" | "regular_season";
export interface MySeasonTeam {
  roster_id: number;
  team_name: string;
  avatar: string | null;
  wins: number;
  losses: number;
  ties: number;
  points_for: number;
  standing: number;
  seed: number | null;
  made_playoffs: boolean;
  postseason: SeasonPostseason;
  postseason_words?: string | null; // the API's own words for `postseason` (preferred when present)
}
export interface MySeasonFormat {
  teams: number;
  qb: "1QB" | "Superflex";
  ppr: number;
  bonuses: boolean;
  kind: "redraft" | "dynasty" | "keeper";
  playoff_teams: number;
  label: string;
}
export interface MySeasonBaseline {
  revision: string;
  weeks: number[];
  through_week: number;
  tiebreak: string;
  assumptions: string[];
  coverage: { weeks_with_lineups: number; weeks_missing: number[] };
}
export interface Slotted {
  player_id: string;
  name: string;
  position: string;
  nfl_team: string | null;
  slot: string | null;
  points: number | null;
  eligible_slots: string[];
  reserve: boolean;
}
export type GameResult = "W" | "L" | "T";
export interface WeekLineup {
  week: number;
  opponent: { roster_id: number; team_name: string } | null; // null: a bye (no matchup)
  points: number;
  opponent_points: number | null;
  result: GameResult | null;
  adjusted: boolean;
  starters: Slotted[];
  bench: Slotted[];
}
export interface SwapRef {
  week: number;
  out_id: string;
  in_id: string;
}
export interface Solution {
  swaps: SwapRef[];
  qualifies: boolean;
  wins_gained: number;
  points_gained: number;
  availability: "assumed" | "verified";
  line?: ReplayLine; // the solution replayed (the API adds it)
  details?: { week: number; out_id: string; in_id: string; out_name: string; in_name: string; out_slot: string | null; in_slot: string | null; out_points: number | null; in_points: number | null; delta: number | null }[];
}
export interface ReplayLine {
  wins: number;
  losses: number;
  ties: number;
  points_for: number;
  points_against: number;
  standing: number;
  seed: number | null;
  made_playoffs: boolean;
  reason?: string | null; // "tie_at_cut": no seed claim
}
export interface Reseat {
  player_id: string;
  name?: string;
  from_slot: string;
  to_slot: string;
}
export interface ReplayGame {
  points: number;
  opponent_points: number | null;
  result: GameResult | null;
}
export interface ReplayWeek {
  week: number;
  opponent: { roster_id: number; team_name: string } | null;
  actual: ReplayGame;
  replay: ReplayGame;
  changes: { out: Slotted; in: Slotted; reseat: Reseat[] }[];
  changed?: boolean;
}
export interface ReplayStanding {
  roster_id: number;
  team_name: string;
  is_you: boolean;
  actual: ReplayLine;
  replay: ReplayLine;
  moved: number; // places up (+) or down (−) from actual to replay
}
export interface ReplayResult {
  revision: string;
  label: "Hindsight";
  availability: "assumed" | "verified";
  assumptions: string[];
  actual: ReplayLine;
  replay: ReplayLine;
  cut: number;
  changed_roster_ids: number[];
  standings: ReplayStanding[];
  weeks: ReplayWeek[];
  summary: string | { words: string; wins_gained?: number; points_gained?: number; made_playoffs_changed?: boolean } | null; // the API sends the object
  seed_reason?: string | null; // "tie_at_cut": no seed claim
}
export interface LineupStory {
  available: boolean;
  reason?: string;
  words?: string;
  label: "Hindsight";
  scope: string;
  solution: Solution | null;
  alternatives: Solution[];
  n_solutions: number;
  replay: ReplayResult | null;
}
export interface RookieWeek {
  week: number;
  on_roster: boolean;
  started: boolean;
  slot: string | null;
  points: number | null;
}
export interface RookieRow {
  pick: string; // "1.04"
  round: number;
  slot: number;
  pick_no: number;
  player_id: string;
  name: string;
  position: string;
  original_roster_id: number | null;
  original_team_name: string | null;
  via_trade: boolean;
  starts: number;
  starting_points: number;
  rostered_points: number | null;
  weeks: RookieWeek[];
}
export interface RookieStory {
  available: boolean;
  reason?: string;
  words?: string;
  season: number;
  draft_id: string;
  basis: string;
  rows: RookieRow[];
  totals: { selections: number; starts: number; starting_points: number };
  top: { player_id: string; share: number; name?: string; starting_points?: number } | null;
  own_picks_elsewhere: { pick: string; selected_by_roster_id: number; team_name: string; player_id: string; name: string }[];
}
export interface DepthPlayer {
  player_id: string;
  name: string;
  position: string;
  nfl_team?: string | null;
  birth_date?: string | null; // the contract's `P` names no fields: read leniently
  age?: number | null;
}
export interface DepthStory {
  available: boolean;
  reason?: string;
  words?: string;
  label: "Historical ceiling";
  pair: { older: DepthPlayer; younger: DepthPlayer };
  weeks_together: number[];
  removed_id: string;
  weeks: {
    week: number;
    actual_points: number;
    ceiling_points: number;
    lost: number;
    chain: { player_id: string; name: string; from_slot: string | null; to_slot: string | null; kind?: "enters" | "slides" | string }[];
    words: string;
  }[];
  totals: { weeks: number; lost: number };
}
export interface MySeasonReady {
  league_id: string;
  league_name?: string | null; // optional: the page falls back to the picker's name
  season: number;
  roster_id: number;
  available: true;
  team: MySeasonTeam;
  format: MySeasonFormat;
  baseline: MySeasonBaseline;
  lead: SeasonStory | null;
  more: SeasonStory[];
  lineup: LineupStory;
  rookies: RookieStory;
  depth: DepthStory;
  weeks: WeekLineup[];
}
export interface MySeasonUnavailable {
  league_id: string;
  season: number | null;
  roster_id: number | null;
  available: false;
  reason: string; // "provider" | "no_team" | …
  words?: string;
}
export type MySeason = MySeasonReady | MySeasonUnavailable;
export const mySeasonPath = (league: string, team: number) =>
  `/api/recap/mine?league=${encodeURIComponent(league)}&team=${team}`;

export interface ReplaySwap {
  week: number;
  out: string;
  in: string;
}
export interface ReplayFieldError {
  index: number;
  code: string;
  words: string;
}
/** POST /api/recap/replay (read-only; not cached here — the screen keeps its own answers by scenario). A 409 `stale`
 * or a 422 `{errors}` arrives as an ApiError with the body; `replayErrorOf` reads it. */
export async function postReplay(body: { league: string; team: number; season: number; revision: string; swaps: ReplaySwap[] }): Promise<ReplayResult> {
  const res = await fetch("/api/recap/replay", {
    method: "POST",
    credentials: "same-origin",
    headers: { "Content-Type": "application/json", Accept: "application/json" },
    body: JSON.stringify(body),
  });
  if (res.status === 401) throw new Unauthorized("sign in");
  if (!res.ok) {
    let detail = res.statusText;
    let b: unknown = null;
    try {
      b = await res.json();
      const o = b as { error?: string; detail?: string };
      detail = (typeof o.error === "string" ? o.error : null) ?? (typeof o.detail === "string" ? o.detail : null) ?? detail;
    } catch {
      /* not JSON */
    }
    throw new ApiError(res.status, detail, b);
  }
  return (await res.json()) as ReplayResult;
}
/** What a failed replay means for the screen: `stale` (the season's scores changed: reload), `invalid` (the swaps the
 * server refused, each with its index into the list sent and its words), or `other` (null: not a replay error). */
export function replayErrorOf(e: unknown): { kind: "stale" } | { kind: "invalid"; errors: ReplayFieldError[] } | null {
  if (!(e instanceof ApiError)) return null;
  const b = e.body as { code?: string; errors?: ReplayFieldError[]; detail?: { code?: string; errors?: ReplayFieldError[] } } | null;
  const inner = b && typeof b.detail === "object" && b.detail !== null ? b.detail : b; // FastAPI may wrap it in `detail`
  if (e.status === 409 || inner?.code === "stale") return { kind: "stale" };
  if (e.status === 422 && Array.isArray(inner?.errors)) return { kind: "invalid", errors: inner.errors };
  return null;
}
// ---- end MS-1

// ---- ISAF player profiles, revision 2 (docs/PLAYER_CARD.md): the Overview's typed facts — the roster decision, the
// forecast, one usage comparison, this week's game and the matchup line. All optional: the web keeps a fallback (an
// older deploy, no league). Business logic never parses the display copy; the words are built upstream from the facts.
export interface CardPlayerRef {
  gsis_id: string | null;
  name: string;
}
export type CardCallKind = "start" | "keep" | "bench" | "locked" | "add" | "compare" | "none";
export interface CardDecision {
  state: "open" | "locked" | "no_week";
  ownership: "mine" | "other_team" | "free_agent" | "none";
  owner_team?: string | null;
  sleeper?: { known: boolean; slot: string | null; platform?: string | null; words: string } | null;
  call?: { kind: CardCallKind; slot: string | null; headline: string; reason: string | null } | null;
  changes?: { slot: string; in: CardPlayerRef; out: CardPlayerRef | null }[] | null;
  gain?: number | null;
  comparison?: {
    kind: "same_slot" | "flex" | "superflex";
    slot: string | null;
    me: CardPlayerRef & { proj: number | null };
    other: CardPlayerRef & { proj: number | null };
    margin: number | null;
  } | null;
  chain?: {
    hypothetical: boolean;
    loss: number | null;
    moves: (CardPlayerRef & { from: string; to: string })[];
    differs_from_suggestion?: boolean;
  } | null;
  /** MR-1: the eligible player to compare him with; "none" = nobody can take (or give up) the spot; null = not known */
  alternative?: { status: "found" | "none"; player: (CardPlayerRef & { proj: number | null }) | null; slot: string | null } | null;
  action?: { kind: "review_changes" | "compare" | "my_week" | null; label: string | null; href: string | null } | null;
  lock?: { kickoff: string | null; words: string | null } | null;
  source?: { at: string | null; revision?: string | null } | null;
}
export interface CardForecast {
  proj: number | null;
  p25: number | null;
  p75: number | null;
  pregame: boolean;
  season_ppg: number | null;
  season_games?: number | null;
  scoring?: string | null;
}
export interface CardEvidenceRow {
  metric: string;
  label: string;
  unit: "per_game" | "pct";
  earlier: number | null;
  recent: number | null;
  flag: boolean;
}
export interface CardEvidence {
  through_week: number;
  games_earlier: number;
  games_recent: number;
  weeks_recent?: number[] | null;
  rows: CardEvidenceRow[];
  beyond?: CardEvidenceRow | null; // MR-1: the one named change when no row above shows its metric (a back's snap share)
  headline?: string | null;
  takeaway?: string | null;
  stale?: boolean;
  link?: { tab: "usage" | "gamelog"; label: string } | null;
}
export interface CardGame {
  week: number;
  opponent: string | null;
  opponent_name?: string | null;
  home: boolean | null;
  kickoff?: string | null;
  kickoff_words?: string | null;
  state: "pre" | "live" | "final" | "bye";
  venue?: GameVenue | null; // ---- HF-3: where he plays that week, home or away
}
export interface PlayerCard {
  decision?: CardDecision | null;
  forecast?: CardForecast | null;
  evidence?: CardEvidence | null;
  game?: CardGame | null;
  /** "Houston allows the 19th-most fantasy points to WRs." with its scoring basis ("Half-PPR reference") */
  matchup_line?: string | { words: string; basis?: string | null } | null;
  /** the league's kind, when the API sends it (dynasty value is said only in a dynasty league) */
  league_type?: "redraft" | "keeper" | "dynasty" | null;
}
// ---- end ISAF player profiles
// ---- RB-W (docs/RB_MATCHUPS.md): RB matchups to watch — the weekly feature in the board's envelope (`rb_feature`, only
// for position=RB) and the story's evidence (GET /api/matchups/rb/story, fetched when a story is opened)
export interface BoardQuery {
  team?: number | null; // RB only: the roster id, so the server can mark "mine"
}
export type RbRateStatus = "ready" | "thin" | "missing" | "stale" | "pending";
/** One rate with its counts: `rate` = num / den (a share 0–1; yards per carry for `ybc`). */
export interface RbRate {
  num: number | null;
  den: number | null;
  rate: number | null;
  covered?: number | null;
  eligible?: number | null;
  games?: number | null;
  through_week?: number | null;
  status: RbRateStatus;
  source?: string | null;
}
export interface RbValue {
  key: string;
  label: string;
  value: number | null;
}
export type RbAngle = "points_split" | "trail_script" | "crowded_box" | "changing_conditions" | "role_watch";
export interface RbCardPlayer {
  gsis_id: string;
  player_name: string;
  headshot_url: string | null;
  proj_carries: number | null;
  proj_targets: number | null;
  proj_points: number | null;
  rostered_by_roster_id?: number | null;
  mine?: boolean; // absent on a reference league (ownership stripped)
}
export interface RbStoryCard {
  id: string;
  angle: RbAngle;
  angle_label: string;
  game_id: string;
  offense: string;
  defense: string;
  is_home: boolean | null;
  kickoff_at: string | null;
  lead_gsis_id: string;
  players: RbCardPlayer[];
  headline: string;
  preview: string;
  values: RbValue[];
  fact_keys: string[];
}
export interface RbFeature {
  status: "ready" | "empty" | "missing";
  season: number;
  week: number | null;
  through_week: number | null;
  method_version: string;
  research_only: boolean;
  cutoff_utc?: string | null;
  words?: string | null;
  stories: RbStoryCard[];
  mine?: RbStoryCard[];
  fired?: Record<string, number>;
  suppressed?: Record<string, number>;
}
export interface MatchupBoard {
  rb_feature?: RbFeature;
}
export interface RbTeammate {
  gsis_id: string;
  player_name: string;
  proj_carries: number | null;
  proj_targets: number | null;
  proj_points: number | null;
  role: "lead" | "receiving" | "other";
}
export interface RbScriptState {
  key: "behind" | "close" | "ahead";
  label: string;
  team: RbRate;
  player_carries: RbRate;
  player_targets: RbRate;
  words: string | null;
}
export interface RbRunGame {
  week: number;
  opponent: string | null;
  n: number | null;
  success_n: number | null;
  stuff_n: number | null;
}
export interface RbRunSide {
  success: RbRate;
  stuff: RbRate;
  ybc: RbRate;
}
export interface RbBoxSplit {
  n: number | null;
  games?: number | null;
  success: RbRate | null;
  ypc: number | null;
}
export interface RbRole {
  games: number | null;
  weeks?: number[] | null;
  carries?: number | null;
  targets?: number | null;
  carries_pg: number | null;
  targets_pg: number | null;
  rz_pg: number | null;
}
export interface RbStory {
  status?: "ready" | "missing"; // missing: `notice` says why (the rest may be absent)
  notice?: string | null;
  through_week?: number | null;
  method?: { window?: string | null; success?: string | null; sources?: string[]; rules?: unknown } | null;
  season: number;
  week: number;
  game_id: string;
  offense: string;
  defense: string;
  kickoff_at: string | null;
  is_home: boolean | null;
  scoring: string;
  as_of: string | null;
  method_version: string;
  research_only: boolean;
  player: { gsis_id: string; player_name: string; headshot_url: string | null; proj_carries: number | null; proj_targets: number | null; proj_points: number | null };
  teammates: RbTeammate[];
  story: { angle: RbAngle; angle_label: string; headline: string; body: string; watch: string | null; risk: string | null; fact_keys: string[] } | null;
  watch: { claim: string; facts: string[]; risk: string | null; values: RbValue[] } | null;
  points_split: {
    status: RbRateStatus;
    games: number | null;
    through_week: number | null;
    scoring: string;
    defense: { rush_pg: number | null; rec_pg: number | null; other_pg: number | null; total_pg: number | null; rank_total: number | null; rank_rush: number | null; rank_rec: number | null; n_ranked: number | null };
    league: { rush_pg: number | null; rec_pg: number | null; total_pg: number | null };
    words: string | null;
  } | null;
  script: {
    line: { spread: number | null; total: number | null; implied: number | null; margin: number | null; lean: "favored" | "close" | "underdog" | null; words: string | null } | null;
    states: RbScriptState[];
    note: string | null;
  } | null;
  run: {
    grade: null;
    status: RbRateStatus;
    games: { offense: RbRunGame[]; defense: RbRunGame[] };
    offense: RbRunSide;
    defense: RbRunSide;
    league: RbRunSide;
    trend: { status: RbRateStatus; recent: RbRate; prior: RbRate; change_pp: number | null; stuff_change_pp?: number | null; words: string | null } | null;
  } | null;
  boxes: {
    defense: RbRate;
    league: RbRate;
    offense: RbRate;
    player: { status: RbRateStatus; covered?: number | null; eligible?: number | null; eight: RbBoxSplit; seven: RbBoxSplit; words: string | null } | null;
  } | null;
  pass_blitz: { defense: RbRate; league: RbRate; words: string | null } | null;
  role: { status: RbRateStatus; prior: RbRole | null; last2: RbRole | null; flag: string | null; through_week?: number | null } | null;
  links: { player: string; film: string; game_log: string } | null;
  personal: { team: number | string | null; slot: string | null; words: string | null } | null;
}
export const rbStoryPath = (league: string, gsisId: string, team?: number | null) => {
  const p = new URLSearchParams({ league, gsis_id: gsisId });
  if (team != null) p.set("team", String(team));
  return `/api/matchups/rb/story?${p.toString()}`;
};
// ---- end RB-W

// ---- TR-1 (docs/TRENCHES.md): In the Trenches — each week's lines and fronts, every offense in every game. The slate
// and the game are public (identical for every manager, one snapshot_id); the roster overlay is its own request. The
// screen computes every share from the counts, so a missing denominator stays unknown and never reads 0 %.
export type TrTone = "out" | "q" | "new" | "same" | "unknown";
export type TrGameState = "started" | "final" | null;
export interface TrReport {
  status: "in" | "practice_only" | "pending" | "stale";
  words: string;
  fetched_at: string | null;
}
export interface TrFact {
  key: string;
  words: string;
  tone: TrTone;
  is_new?: boolean;
}
export interface TrSlateRow {
  game_id: string;
  offense: string;
  defense: string;
  is_home: boolean;
  kickoff_at: string | null;
  state: TrGameState;
  backs: { gsis_id: string; player_name: string; headshot_url: string | null; carries: number | null; team_rushes: number | null }[];
  back_ids?: string[]; // every back on the team, work or not: "My backs" reads it
  fact: TrFact | null;
  changes: TrFact[];
  has_change: boolean;
  report: TrReport | null;
  coverage: { line: "slots" | "names" | "missing"; front: "ready" | "suppressed" | "missing" };
}
export interface TrSlate {
  status: "ready" | "empty" | "missing";
  notice: string | null;
  season: number;
  week: number;
  weeks: number[];
  current_week: number | null;
  snapshot_id: string | null;
  method: string;
  updated_at: string | null;
  research_only: boolean;
  words: string | null;
  games: { game_id: string; home: string; away: string; kickoff_at: string | null; state: TrGameState; venue?: GameVenue | null }[];
  rows: TrSlateRow[];
}
export interface TrAvailability {
  code:
    | "out"
    | "reserve"
    | "suspended"
    | "inactive"
    | "left_team"
    | "doubtful"
    | "questionable"
    | "practice_squad"
    | "active"
    | "not_listed"
    | "pending";
  label: string;
  tone: "out" | "q" | "ok" | "unknown";
  confirmed_out: boolean;
  practice: "DNP" | "Limited" | "Full" | null;
  injury: string | null;
  source: string | null;
  as_of: string | null;
  words: string;
}
export interface TrLinePlayer {
  slot: string | null;
  gsis_id: string;
  player_name: string;
  headshot_url: string | null;
  availability: TrAvailability;
  change: "new" | "returning" | "moved" | null;
  change_words: string | null;
}
export interface TrLineGame {
  week: number;
  game_id: string;
  opponent: string;
  has_slots: boolean;
  chart_at: string | null;
  team_snaps: number | null;
  players: { slot: string | null; gsis_id: string; player_name: string; offense_snaps: number | null; projected: boolean }[];
}
export interface TrLine {
  status: "slots" | "names" | "missing";
  reason: string | null;
  projected: TrLinePlayer[];
  projected_words: string | null;
  history: TrLineGame[]; // oldest first, at most four
  continuity: { same_five_games: number; at_least: boolean; same_slots_games: number | null; words: string } | null;
  opening: { week: number; retained: number; players: string[]; words: string } | null;
  absent: { gsis_id: string; player_name: string; slot: string | null; availability: TrAvailability; is_new: boolean; in_last_five?: boolean; words: string | null }[];
}
export type TrGroupKey = "interior" | "edge";
export interface TrDefender {
  gsis_id: string;
  player_name: string;
  headshot_url: string | null;
  group: TrGroupKey;
  listed: string | null;
  snaps: number | null;
  group_snaps: number | null;
  share_pct: number | null;
  games: number | null;
  availability: TrAvailability;
  is_new: boolean;
}
export interface TrGroup {
  status: "ready" | "suppressed" | "missing";
  reason: string | null;
  games: number | null;
  weeks: number[];
  snaps: number | null; // the denominator: the five counts below are disjoint and sum to it
  out: number | null;
  doubtful: number | null;
  questionable: number | null;
  unresolved: number | null;
  available: number | null;
  out_pct: number | null;
  doubtful_pct: number | null;
  questionable_pct: number | null;
  unresolved_pct: number | null;
  available_pct: number | null;
  words: string | null;
}
export interface TrFront {
  status: "ready" | "suppressed" | "missing";
  reason: string | null;
  spots: TrDefender[];
  rotation: TrDefender[];
  groups: Record<TrGroupKey, TrGroup>;
  coverage: { classified_snaps: number | null; unclassified_snaps: number | null; words: string | null } | null;
}
export interface TrBack {
  gsis_id: string;
  player_name: string;
  headshot_url: string | null;
  carries: number | null;
  team_rushes: number | null;
  carry_pct: number | null;
  rz_carries: number | null;
  team_rz_rushes: number | null;
  offense_snaps: number | null;
  team_snaps: number | null;
  snap_pct: number | null;
  games: number | null;
  team_games: number | null;
  availability: TrAvailability | null;
  returning: boolean;
  note: string | null;
}
export interface TrSplit {
  games: number;
  weeks: number[];
  rows: { gsis_id: string; player_name: string; carries: number | null; team_rushes: number | null }[];
}
export interface TrRunSide {
  team: string | null;
  games: number | null;
  weeks: number[];
  attempts: number | null;
  epa_known: number | null;
  success_n: number | null;
  success_pct: number | null;
  yards_known: number | null;
  stuff_n: number | null;
  stuff_pct: number | null;
}
export interface TrSource {
  key: string;
  label: string;
  provider: string | null;
  fetched_at: string | null;
  note: string | null;
  stale: boolean;
}
export interface TrGame {
  season: number;
  week: number;
  game_id: string;
  offense: string;
  defense: string;
  is_home: boolean;
  kickoff_at: string | null;
  state: TrGameState;
  snapshot_id: string | null;
  method: string;
  updated_at: string | null;
  basis: "live" | "pregame_snapshot" | "retrospective";
  saved_at?: string | null; // pregame_snapshot: when the matchup was saved
  basis_words: string | null;
  reports: { offense: TrReport | null; defense: TrReport | null };
  takeaway: { words: string; tone: TrTone }[];
  line: TrLine;
  front: TrFront;
  backs: TrBack[];
  splits: { status: "ready" | "thin" | "missing"; words: string | null; together: TrSplit | null; apart: TrSplit | null } | null;
  run: { status: "ready" | "missing"; offense: TrRunSide | null; defense: TrRunSide | null; league: TrRunSide | null; definition: string | null };
  sources: TrSource[];
  definitions: { term: string; words: string }[];
}
export type TrRosterSlot = "starter" | "bench" | "ir" | "taxi";
export interface TrMine {
  league: string;
  team: number | string;
  players: { gsis_id: string; slot: TrRosterSlot }[];
}
export const trenchesPath = (week: string | null) => `/api/matchups/trenches${week ? `?week=${encodeURIComponent(week)}` : ""}`;
export const trenchesGamePath = (gameId: string, offense: string) =>
  `/api/matchups/trenches/${encodeURIComponent(gameId)}?offense=${encodeURIComponent(offense)}`;
export const trenchesMinePath = (league: string, team: number) => `/api/matchups/trenches/mine?${new URLSearchParams({ league, team: String(team) }).toString()}`;
// ---- end TR-1

// ---- UX-1: each player's own points once his game is in (Sleeper id → points; api/league_lab_api/myweek.py points_in).
// A player who is not in it: not known yet, never 0. Absent on older answers and when the live scores were not read.
export interface WinProbability {
  points_in?: Record<string, number>;
}
export interface TeamRosterRow {
  availability?: { status: string | null; why: string | null; sits: boolean; out_indefinitely?: boolean } | null; // GET /api/team's IS-2 note
}

// ---- UX-1, WR vs CB (docs/METRICS.md § "Matchups for everyone"): a receiver's located targets as counts, the named
// corners by id with their pictures, players asked for by id, and where a rostered receiver sits. All additive: an
// answer without them still renders (shares or nothing, initials, "on your team"). Interfaces merge with those above.
/** Counts from the offense's view, regular season, `first_season` week 1 up to `through_week`; `located` 0 = none recorded. */
export interface TargetLocations {
  located: number;
  left: number;
  middle: number;
  right: number;
  first_season: number;
  season: number;
  through_week: number | null; // null: week 1, so last season only
}
export interface BoardRow {
  target_locations?: TargetLocations | null;
}
export interface BoardCorner {
  gsis_id?: string | null;
  headshot_url?: string | null;
}
export interface AbsentPlayer {
  gsis_id: string;
  player_name: string | null;
  position: string | null;
  team: string | null;
  headshot_url: string | null;
  why: "bye" | "not playing" | "position" | "no team" | "no projection" | "unknown";
  words: string | null;
}
export interface MatchupBoard {
  gsis?: string[]; // the ids asked for; absent = a server that does not know the filter
  absent?: AbsentPlayer[];
}
export interface NamedCorner {
  gsis_id?: string | null;
}
export interface CbCorner {
  gsis_id: string;
  coverage_snaps: number | null;
  targets: number | null;
  yards_per_target_allowed: number | null;
  passer_rating_allowed: number | null;
}
export interface CbMatchup {
  season?: number;
  week?: number;
  game_id?: string | null;
  tgt_left?: number | null;
  tgt_middle?: number | null;
  tgt_right?: number | null;
  lcb_gsis_id?: string | null;
  rcb_gsis_id?: string | null;
  nb_gsis_id?: string | null;
  corners?: CbCorner[];
  roster_slot?: TrRosterSlot | null;
}
/** The board's rows for a few players, wherever they sort. `offset` only matters to a server that ignores `gsis`. */
export const boardIdsPath = (league: string, ids: string[], offset = 0) =>
  `/api/matchups/board?${new URLSearchParams({ league, position: "WR", show: "all", limit: "100", offset: String(offset), gsis: ids.join(",") }).toString()}`;
// ---- end UX-1

// ---- MX-1 (docs/METRICS.md § "The corner's explanation", cbx1.0): why a named corner ranks where he does. One shared,
// nullable block on GET /api/matchups/board and GET /api/matchups/cb, keyed by gsis id; every number is the mart's own.
export type CornerWindowKey = "two_seasons" | "season" | "last_4";
export interface CornerComponent {
  key: "targets" | "yards" | "rating";
  value: number | null;
  median: number | null; // the qualifying corners' median, same season and window
  rank: number | null; // 1 = allows the least
  of: number | null;
}
export interface CornerGameRef {
  season: number | null;
  week: number | null;
  date: string | null; // YYYY-MM-DD
}
export interface CornerWindow {
  key: CornerWindowKey;
  games: number | null;
  first_game: CornerGameRef;
  last_game: CornerGameRef;
  crosses_seasons: boolean;
  ranked: boolean;
  rank: number | null;
  of: number | null;
  tier: "shutdown" | "solid" | "target" | null;
  coverage: { snaps: number | null; estimated_snaps: number | null; method: "participation" | "snap_share" | "mixed" | null; min_to_rank: number | null };
  components: CornerComponent[];
  strongest: CornerComponent["key"] | null; // his best component rank; a tie names none
  throws: {
    targets: number | null;
    completions: number | null;
    completion_rate: number | null;
    yards: number | null;
    yards_per_target: number | null;
    tds: number | null;
    ints: number | null;
    adot: number | null;
    yac_per_catch: number | null;
    passer_rating: number | null;
    pass_defenses: number | null;
  };
}
export interface CornerBreakdown {
  gsis_id: string;
  name: string | null;
  team: string | null;
  windows: Partial<Record<CornerWindowKey, CornerWindow>>;
}
export interface CornerEvidence {
  version: string;
  season: number | null;
  default_window: CornerWindowKey;
  windows: { key: CornerWindowKey; label: string }[];
  components: { key: CornerComponent["key"]; label: string; strongest_words: string }[]; // said once, not per corner
  unranked_words: string;
  snaps_words: Partial<Record<"participation" | "snap_share" | "mixed", string>>;
  corners: Record<string, CornerBreakdown>;
  definition: string;
  snaps_limit: string;
  source: string;
  limit: string;
  through: { season: number | null; week: number | null } | null;
}
export interface MatchupBoard {
  corner_evidence?: CornerEvidence | null;
}
export interface CbMatchups {
  corner_evidence?: CornerEvidence | null;
}
// ---- end MX-1

// ---- MX-3 (docs/PLAY_EVIDENCE.md, px1.0): the play log's six questions. Two public answers, each its own request, asked
// when its section is on screen; every section carries its own status and its limit line. Research only. Nothing here
// charges a sack to a blocker or assigns a receiver to a defender: an event names who was credited on the play.
export type PxStatus = "ready" | "thin" | "missing";
export interface PxWeekRef {
  season: number | null;
  week: number | null;
}
export interface PxRushRow {
  key: string; // four | five_plus | three_or_fewer | blitz | no_blitz
  label: string;
  dropbacks: number | null;
  hit_or_sack_plays: number | null;
  sack_plays: number | null;
  rate_pct: number | null; // null under 20 dropbacks
  sack_pct: number | null;
}
export interface PxRunCell {
  key: string;
  attempts: number | null;
  success_n: number | null;
  success_pct: number | null; // null under 5
  stopped_n: number | null;
  stopped_pct: number | null;
  yards_per_carry: number | null;
}
export type PxRole = "sack" | "half_sack" | "qb_hit" | "pass_defense" | "interception";
export type PxFault = "qb_fault" | "not_flagged" | "uncharted";
export interface PxEvent {
  game_id: string;
  play_id: number | string;
  season: number | null;
  week: number | null;
  date: string | null;
  offense: string | null;
  defense: string | null;
  qtr: number | null;
  clock: string | null;
  down: number | null;
  ydstogo: number | null;
  kind: "sack" | "qb_hit" | "pass_defense" | "interception";
  text: string | null; // the play-by-play's own description
  defenders: { gsis_id: string | null; name: string | null; role: PxRole; credit: number | null }[];
  target: { gsis_id: string | null; name: string | null; position: string | null } | null;
  qb: { gsis_id: string | null; name: string | null } | null;
  outcome: "sack" | "incomplete" | "intercepted" | "complete" | "scramble" | null;
  air_yards: number | null;
  charted: { rushers: number | null; blitzers: number | null; contested: boolean | null } | null; // null: no FTN row yet
  qb_fault: PxFault | null; // sacks only
  vs_defense?: boolean; // a receiver's event: the play was against the defense asked about
}
export interface PxRushSplit {
  by_rushers: PxRushRow[];
  by_blitz: PxRushRow[];
  dropbacks: number | null;
  charted_dropbacks: number | null;
}
export interface PxRushSide extends PxRushSplit {
  status: PxStatus;
  team: string | null;
  games: number | null;
  weeks: number[];
  league: PxRushSplit | null;
  words?: string | null;
  limit: string | null;
}
export interface PxFaultCounts {
  sacks: number | null;
  charted: number | null;
  qb_fault: number | null;
  not_flagged: number | null;
  uncharted: number | null;
}
export interface PxRusherGame {
  week: number | null;
  opponent: string | null;
  pressures: number | null;
  hurries: number | null;
  qb_hits: number | null;
  sacks: number | null;
  sack_credit: number | null;
  qb_hit_plays: number | null;
  snaps: number | null;
}
export interface PxRusher {
  gsis_id: string;
  name: string | null;
  headshot_url: string | null;
  position: string | null;
  games: number | null;
  pfr_games?: number | null;
  pressures: number | null; // PFR's four; null where PFR has no row for him
  hurries: number | null;
  qb_hits: number | null;
  sacks: number | null;
  sack_credit: number | null; // the play-by-play's credits
  qb_hit_plays: number | null;
  by_game: PxRusherGame[];
}
export interface PxRunLine {
  attempts: number | null;
  cells: PxRunCell[];
}
export interface PxSource {
  key: string;
  label: string;
  provider: string | null;
  note: string | null;
}
export interface TrenchEvidence {
  version: string;
  season: number;
  week: number;
  game_id: string;
  offense: string;
  defense: string;
  research_only: boolean;
  notice?: string | null;
  through: PxWeekRef | null; // newest play-by-play week loaded
  charted_through: PxWeekRef | null; // newest charting week loaded
  pass_rush: PxRushSide | null;
  protection: (PxRushSide & { qb_fault: (PxFaultCounts & { league: PxFaultCounts | null; words: string | null; limit: string | null }) | null; sacks: PxEvent[] }) | null;
  rushers: { status: PxStatus; team: string | null; games: number | null; weeks: number[]; team_sack_plays: number | null; team_hit_or_sack_plays: number | null; rows: PxRusher[]; events: PxEvent[]; limit: string | null } | null;
  run_direction: {
    status: PxStatus;
    games: { offense: number | null; defense: number | null } | null;
    directions: { key: string; label: string }[];
    backs: (PxRunLine & { gsis_id: string; name: string | null; headshot_url: string | null })[];
    offense: (PxRunLine & { team: string | null }) | null;
    defense: (PxRunLine & { team: string | null }) | null;
    league: PxRunLine | null;
    unlocated: { offense: number | null; defense: number | null } | null;
    limit: string | null;
  } | null;
  definitions: { term: string; words: string }[];
  sources: PxSource[];
}
export interface PxDeepNumbers {
  targets: number | null;
  air_known: number | null;
  deep_targets: number | null;
  deep_rate_pct: number | null;
  deep_completions: number | null;
  deep_completion_pct: number | null;
  deep_cpoe: number | null;
  deep_cpoe_n: number | null;
  explosive_completions: number | null;
  explosive_per_game: number | null;
}
export interface CoverageEvidence {
  version: string;
  season: number;
  week: number;
  defense: string;
  research_only: boolean;
  notice?: string | null;
  through: PxWeekRef | null;
  charted_through: PxWeekRef | null;
  deep:
    | (PxDeepNumbers & {
        status: PxStatus;
        team: string | null;
        games: number | null;
        weeks: number[];
        by_direction: { key: string; label: string; deep_targets: number | null; deep_completions: number | null; explosive_completions: number | null }[];
        league: PxDeepNumbers | null;
        words: string | null;
        limit: string | null;
      })
    | null;
  receiver: { status: PxStatus; gsis_id: string; name: string | null; targets: number | null; disrupted: number | null; events: PxEvent[]; limit: string | null } | null;
  corners: Record<string, { gsis_id: string; name: string | null; pass_defense_plays: number | null; interception_plays: number | null; events: PxEvent[] }>;
  definitions: { term: string; words: string }[];
  sources: PxSource[];
}
export const trenchEvidencePath = (gameId: string, offense: string) => `/api/matchups/evidence/trenches/${encodeURIComponent(gameId)}?offense=${encodeURIComponent(offense)}`;
/** `season` and `week` are sent when the screen knows them (the server's default is the week being decided). */
export function coverageEvidencePath(o: { season?: number | null; week?: number | null; defense: string; receiver?: string | null; corners?: string[] }): string {
  const q = new URLSearchParams();
  if (o.season != null) q.set("season", String(o.season));
  if (o.week != null) q.set("week", String(o.week));
  q.set("defense", o.defense);
  if (o.receiver) q.set("receiver", o.receiver);
  if (o.corners?.length) q.set("corners", o.corners.slice(0, 8).join(","));
  return `/api/matchups/evidence/coverage?${q.toString()}`;
}
// ---- end MX-3
