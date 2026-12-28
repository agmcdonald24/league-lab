// UX-1, WR vs CB: a made-up week 16 for the spec (every player, count and rank is invented; only team codes are real).
// `board()` answers as GET /api/matchups/board does, `gsis` and `absent` included; `old` is the server before UX-1:
// it ignores `gsis` and sends no counts, corner ids or pictures.
import type { AbsentPlayer, BoardRow, CbMatchup, CornerEvidence, CornerWindow, MatchupBoard, TargetLocations } from "../../src/lib/api";

export const LEAN = "00-0000001"; // likely, a photo, a real zero over the middle
export const SPLIT = "00-0000002"; // two corners, one unranked, no photo
export const ONE = "00-0000003"; // unclear with one candidate
export const FEW = "00-0000004"; // no call: 4 located targets
export const CHART = "00-0000005"; // no call: no depth chart; the feed has no locations
export const OUTCB = "00-0000006"; // no call: the listed corner is out; the secondary changed
export const TRADED = "00-0000007"; // changed teams: no call for this game, his targets still count
export const NOLOC = "00-0000008"; // located 0
export const LONG = "00-0000009";
export const LAST = "00-0000040"; // on the second page
export const BYE = "00-0000050";
export const SCRATCH = "00-0000051";
export const TE = "00-0000052";
const PHOTO = "data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='10' height='10'><rect width='10' height='10' fill='%23789'/></svg>";
const GAMES: [string, string][] = [["DEN", "KC"], ["BUF", "MIA"], ["DET", "GB"], ["LAC", "LV"]];
const at = (left: number, middle: number, right: number): TargetLocations => ({ located: left + middle + right, left, middle, right, first_season: 2025, season: 2026, through_week: 15 });
type Corner = { name: string; id: string; side: "left corner" | "right corner"; rank: number | null; photo?: boolean };

function row(id: string, name: string, team: string, o: { proj: number; corners?: Corner[]; certainty?: "likely" | "unclear" | "no call"; words?: string; cw?: string; loc?: TargetLocations | null; history?: string; changed?: boolean; photo?: boolean; status?: string }): BoardRow {
  const [away, home] = GAMES.find((g) => g.includes(team))!;
  const opp = team === home ? away : home;
  const named = o.corners ?? [];
  const certainty = o.certainty ?? "no call";
  return {
    gsis_id: id, player_name: name, position: "WR", team, headshot_url: o.photo ? PHOTO : null, report_status: o.status ?? null, opponent: opp, is_home: team === home,
    kickoff_at: team === "LAC" || team === "LV" ? "2026-12-25T01:15:00Z" : "2026-12-27T18:00:00Z", game_id: `2026_16_${away}_${home}`, game_state: team === "LAC" || team === "LV" ? "final" : null,
    proj_points: o.proj, p10: o.proj / 3, p25: o.proj / 2, p75: o.proj * 1.4, p90: o.proj * 1.8,
    context: {
      opponent: opp, home: team === home, tone: "difficult", words: `${opp} gives up the 5th-fewest points to receivers.`,
      defense: { tone: "difficult", tough_rank: 5, n_ranked: 32, words: `${opp} gives up the 5th-fewest points to receivers` },
      cb: { tone: null, certainty, corner: named[0]?.name ?? null, corner_rank: named[0]?.rank ?? null, shutdown: false, words: o.words ?? null },
    },
    cb_detail: certainty === "no call" && !/few/.test(o.words ?? "") ? null : { n_ranked: 74, certainty_words: o.cw ?? null, history: o.history ?? null, named: named.map((c) => ({ name: c.name, side: c.side, rank: c.rank, label: c.rank && c.rank < 20 ? "shutdown" : null, words: null, tone: null, gsis_id: c.id, headshot_url: c.photo ? PHOTO : null })) },
    matchup_evidence: {
      history: { period: "2026, weeks 1–15", games: 14 },
      changed: o.changed
        ? { kind: "changed", words: "Gone is out (ESPN, Dec 26)", missing: [], regulars: [], listed: [], expected: [{ gsis_id: "00-0000099", name: "Nick Newman", slot: "RCB", replaces: "Greg Gone", is_new: true, rank: null, n_ranked: 74 }] }
        : { kind: "same", words: null, missing: [], regulars: [], listed: named.map((c) => ({ gsis_id: c.id, name: c.name, slot: c.side === "left corner" ? "LCB" : "RCB" })), expected: [] },
      ...(o.changed ? { defense_out: { who_words: "Detroit is without Greg Gone (corner).", history_words: "In games like it receivers scored 0.9 more points (868 team-games).", treatment_words: "History, not a change to his projection.", starters_out: 1, effect: { situation: "corner" } } } : {}),
    } as unknown as BoardRow["matchup_evidence"],
    ...(o.loc === undefined ? {} : { target_locations: o.loc }),
  } as BoardRow; // prettier-ignore
}

export const ROWS: BoardRow[] = [
  row(LEAN, "Wes Leaner", "DEN", { proj: 16, photo: true, certainty: "likely", cw: "likely: 60% of his targets go to that side, 40% to the other", corners: [{ name: "Rob Rightman", id: "00-0000091", side: "right corner", rank: 12, photo: true }], loc: at(30, 0, 20), history: "3 catches for 27 yards on 7 targets with Rightman on the field (2025).", status: "Questionable" }),
  row(SPLIT, "Evan Split Jr.", "KC", { proj: 15, certainty: "unclear", cw: "unclear: 37% of his targets one way, 33% the other, so either corner", corners: [{ name: "Lou Leftfield", id: "00-0000092", side: "left corner", rank: 74 }, { name: "Sam Montgomery-Featherstonehaugh III", id: "00-0000093", side: "right corner", rank: null }], loc: at(9, 8, 10) }),
  row(ONE, "Owen Single", "BUF", { proj: 14, certainty: "unclear", cw: "unclear: 40% of his targets one way, 38% the other, so either corner", corners: [{ name: "Only Oneal", id: "00-0000094", side: "left corner", rank: 30 }], loc: at(19, 11, 20) }),
  row(FEW, "Fen Fewell", "BUF", { proj: 13, words: "no corner call: too few targets to tell his side", loc: at(1, 2, 1) }),
  row(CHART, "Chad Chartless", "MIA", { proj: 12, words: "no corner call: no depth chart for this game yet", loc: null }),
  row(OUTCB, "Cole Outman", "DET", { proj: 11, words: "no corner call: Greg Gone, named on his side, is not expected to play", loc: at(25, 5, 10), changed: true }),
  row(TRADED, "Trey Newteam", "GB", { proj: 10, words: "no corner call: no depth chart for this game yet", loc: at(12, 4, 6) }),
  row(NOLOC, "Noah Nolook", "GB", { proj: 9, words: "no corner call: too few targets to tell his side", loc: at(0, 0, 0) }),
  row(LONG, "Maximilian Vandersloot-Featherstonehaugh III", "MIA", { proj: 8, certainty: "likely", cw: "likely: 62% of his targets go to that side, 20% to the other", corners: [{ name: "Christopherson Montgomery-Abernathy Jr.", id: "00-0000095", side: "left corner", rank: 1 }], loc: at(10, 9, 31) }),
  ...Array.from({ length: 31 }, (_, i) => row(`00-00000${10 + i}`, `Filler ${String.fromCharCode(65 + (i % 26))}${i > 25 ? "x" : ""}`, ["LAC", "LV"][i % 2], { proj: 7 - i / 10, words: "no corner call: too few targets to tell his side", loc: at(1, 0, 0) })),
];
const ABSENT: AbsentPlayer[] = [
  { gsis_id: BYE, player_name: "Bye Byerson", position: "WR", team: "SEA", headshot_url: null, why: "bye", words: null },
  { gsis_id: SCRATCH, player_name: "Scott Scratch", position: "WR", team: "KC", headshot_url: null, why: "not playing", words: "Out (knee) · ESPN, Dec 26" },
  { gsis_id: TE, player_name: "Ty Tightend", position: "TE", team: "KC", headshot_url: null, why: "position", words: null },
];
function strip(r: BoardRow): BoardRow {
  const { target_locations: _t, ...x } = r;
  void _t;
  return { ...x, cb_detail: x.cb_detail && { ...x.cb_detail, named: x.cb_detail.named.map(({ gsis_id: _g, headshot_url: _h, ...c }) => (void _g, void _h, c)) } };
}

// ---- MX-1: the corners' explanation (GET /api/matchups/board `corner_evidence`); every number invented. Rightman has all
// three windows (his last four games cross a season), Leftfield is last of 74, Montgomery-… has too few snaps to rank and
// no target in his one window; Oneal and the long name have no entry (an id the mart does not know).
const win = (key: CornerWindow["key"], o: Partial<CornerWindow> = {}): CornerWindow => ({
  key, games: 9,
  first_game: { season: 2026, week: 1, date: "2026-09-13" }, last_game: { season: 2026, week: 15, date: "2026-12-20" }, crosses_seasons: false,
  ranked: true, rank: 12, of: 74, tier: "shutdown",
  coverage: { snaps: 330, estimated_snaps: 330, method: "snap_share", min_to_rank: 300 },
  components: [
    { key: "targets", value: 12.4, median: 14.1, rank: 21, of: 74 },
    { key: "yards", value: 5.83, median: 7.3, rank: 6, of: 74 },
    { key: "rating", value: 78.2, median: 91, rank: 18, of: 74 },
  ],
  strongest: "yards",
  throws: { targets: 41, completions: 27, completion_rate: 0.659, yards: 290, yards_per_target: 7.07, tds: 2, ints: 1, adot: 11.2, yac_per_catch: 3.4, passer_rating: 78.2, pass_defenses: null },
  ...o,
}); // prettier-ignore
const none = { targets: 0, completions: 0, completion_rate: null, yards: 0, yards_per_target: null, tds: 0, ints: 0, adot: null, yac_per_catch: null, passer_rating: null, pass_defenses: null };
export const EVIDENCE: CornerEvidence = {
  version: "cbx1.0", season: 2026, default_window: "two_seasons",
  windows: [{ key: "two_seasons", label: "Two seasons" }, { key: "season", label: "This season" }, { key: "last_4", label: "Last 4 games" }],
  components: [{ key: "targets", label: "Targets per 100 coverage snaps", strongest_words: "being thrown at rarely" }, { key: "yards", label: "Adjusted yards per target", strongest_words: "limiting yards per target" }, { key: "rating", label: "Passer rating allowed", strongest_words: "the passer rating on throws at him" }],
  unranked_words: "Too few snaps to rank",
  snaps_words: { snap_share: "Coverage snaps are an estimate.", mixed: "Coverage snaps are counted from on-field lists in completed seasons and estimated in this one.", participation: "Coverage snaps are counted from on-field lists." },
  definition: "The rank is one score: the average of three standardized numbers among the corners who qualify.", snaps_limit: "He may rush the passer.",
  source: "Pro-Football-Reference charting through nflverse.", limit: "These are throws charged to him, whoever the receiver was.", through: { season: 2026, week: 15 },
  corners: {
    "00-0000091": { gsis_id: "00-0000091", name: "Rob Rightman", team: "KC", windows: {
      two_seasons: win("two_seasons", { games: 26, first_game: { season: 2025, week: 1, date: "2025-09-07" }, crosses_seasons: true, coverage: { snaps: 812, estimated_snaps: 330, method: "mixed", min_to_rank: 640 }, throws: { ...win("season").throws, targets: 96, completions: 58 } }),
      season: win("season", { rank: 9, of: 69 }),
      last_4: win("last_4", { games: 4, rank: 30, of: 61, tier: "solid", strongest: null, first_game: { season: 2025, week: 18, date: "2026-01-04" }, last_game: { season: 2026, week: 3, date: "2026-09-27" }, crosses_seasons: true }),
    } },
    "00-0000092": { gsis_id: "00-0000092", name: "Lou Leftfield", team: "DEN", windows: { two_seasons: win("two_seasons", { rank: 74, tier: "target", strongest: null }) } },
    "00-0000093": { gsis_id: "00-0000093", name: "Sam Montgomery-Featherstonehaugh III", team: "DEN", windows: {
      two_seasons: win("two_seasons", { games: 3, ranked: false, rank: null, tier: null, strongest: null, coverage: { snaps: 44, estimated_snaps: 44, method: "snap_share", min_to_rank: 640 },
        components: [{ key: "targets", value: 0, median: 14.1, rank: null, of: null }, { key: "yards", value: null, median: 7.3, rank: null, of: null }, { key: "rating", value: null, median: 91, rank: null, of: null }], throws: none }),
    } },
  },
}; // prettier-ignore

export function board(q: URLSearchParams, old = false): MatchupBoard {
  const limit = Number(q.get("limit") ?? 25);
  const offset = Number(q.get("offset") ?? 0);
  const ids = !old && q.get("gsis") ? q.get("gsis")!.split(",") : null;
  const s = (q.get("q") ?? "").toLowerCase();
  const hit = ROWS.filter((r) => (!ids || ids.includes(r.gsis_id)) && (!q.get("game") || r.game_id === q.get("game")) && r.player_name.toLowerCase().includes(s)).sort((a, b) => Number(!!a.game_state) - Number(!!b.game_state) || b.proj_points! - a.proj_points!);
  return {
    league_id: q.get("league")!, league_name: "x", season: 2026, week: 16, position: "WR", q: null, game: q.get("game"), tone: null, sort: "projection", limit, offset, scoring: "Half PPR", projection_words: "", tone_words: "", position_note: null,
    rows: hit.slice(offset, offset + limit).map((r) => (old ? strip(r) : r)), total: hit.length, counts: {},
    games: GAMES.map(([away, home]) => ({ game_id: `2026_16_${away}_${home}`, home, away, kickoff_at: null, state: away === "LAC" ? "final" : null })),
    not_playing: [{ gsis_id: SCRATCH, player_name: "Scott Scratch", why: "Out (knee) · ESPN, Dec 26" }] as never,
    ...(ids ? { gsis: ids, absent: ABSENT.filter((a) => ids.includes(a.gsis_id)) } : {}),
    ...(old ? {} : { corner_evidence: EVIDENCE }),
  } as MatchupBoard; // prettier-ignore
}

/** GET /api/matchups/cb: the manager's own, with counts. `slots`: gsis id → where he sits. */
export function mine(league: string, slots: Record<string, "starter" | "bench" | "ir" | "taxi">, old = false) {
  return {
    league_id: league, season: 2026, week: 16,
    matchups: Object.entries(slots).map(([g, slot]) => {
      const r = ROWS.find((x) => x.gsis_id === g)!;
      const t = r.target_locations;
      return {
        gsis_id: g, player_name: r.player_name, position: "WR", team: r.team, headshot_url: r.headshot_url, season: 2026, week: 16, game_id: r.game_id, opponent: r.opponent, is_home: r.is_home, is_starter: slot === "starter",
        located_targets: t?.located ?? null, tgt_left: t?.left ?? null, tgt_middle: t?.middle ?? null, tgt_right: t?.right ?? null, left_share: null, middle_share: null, right_share: null, named_corners: [], call_status: "called", call_strength: "clear",
        lcb_gsis_id: "00-0000092", rcb_gsis_id: "00-0000091", nb_gsis_id: null, proj_points: r.proj_points,
        corners: [{ gsis_id: "00-0000091", coverage_snaps: 812, targets: 96, yards_per_target_allowed: 6.44, passer_rating_allowed: 81.2 }],
        ...(old ? {} : { roster_slot: slot }),
      } as unknown as CbMatchup; // prettier-ignore
    }),
  };
}
export const rosterRow = (gsis_id: string, player_name: string, position: string, team: string, o: object = {}) => ({ sleeper_id: gsis_id, gsis_id, player_name, position, team, headshot_url: null, role: "bench", slot: null, reason: null, report_status: null, submitted: false, ...o });
