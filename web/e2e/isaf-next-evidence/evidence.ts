// MX-3 (docs/PLAY_EVIDENCE.md, px1.0): hand-written answers for the two evidence routes, in the made-up week 16 of
// ../isaf-trenches/slate.ts (DEN at KC) and ../isaf-next-coverage/week.ts (Wes Leaner of DEN against KC's Rob Rightman).
// Every player, count and play is invented; only the team codes are real. What is in here on purpose: a sack split
// between two half-sack defenders, a sack nobody was credited with, a sack with no chart yet, an interception off
// another defender's tip, a thin split with no percentage, sections that are `missing`, and corners with 0 and with
// no pass-defense count.
import type { CoverageEvidence, MatchupBoard, PxEvent, PxRunCell, PxRushRow, TrenchEvidence } from "../../src/lib/api";
import { LEAN, SPLIT } from "../isaf-next-coverage/week";

export const GAME = "2026_16_DEN_KC";
export const RIGHTMAN = "00-0000091"; // KC: 11 passes broken up over two seasons, credited plays listed
export const LEFTFIELD = "00-0000092"; // DEN: a real 0
export const MONTGOMERY = "00-0000093"; // DEN: no count (null) and no entry in the evidence answer

export const LIMIT = {
  rush: "A blitz can still send four, so the two splits are separate. A recorded hit is only one kind of pressure. A play with a hit and a sack counts once.",
  rushers: "Pressures can be credited to more than one player on a play, so they do not add up to the team's. No rate per rush: pass-rush snaps are not published.",
  fault: "Only charted sacks carry the flag. A sack without it is not the line's: nobody published whose it was.",
  run: "The recorded direction is where the run went, which can differ from where it was designed to go. It grades no lineman.",
  disrupted: "The credited defender may have tipped the ball or arrived in help; he is not shown as the man covering. These are his credited plays, not a count of every throw his way.",
  deep: "Team numbers, not any one defender's. An incompletion says nothing about why the throw missed.",
};

const rr = (key: string, label: string, dropbacks: number, hit: number, sacks: number): PxRushRow => ({
  key, label, dropbacks, hit_or_sack_plays: hit, sack_plays: sacks,
  rate_pct: dropbacks < 20 ? null : Math.round((1000 * hit) / dropbacks) / 10, sack_pct: dropbacks < 20 ? null : Math.round((1000 * sacks) / dropbacks) / 10,
}); // prettier-ignore
const DIRS = [["left_end", "Left end"], ["left_tackle", "Left tackle"], ["left_guard", "Left guard"], ["middle", "Middle"], ["right_guard", "Right guard"], ["right_tackle", "Right tackle"], ["right_end", "Right end"]] as const; // prettier-ignore
/** [attempts, successful, stopped] for each of the seven directions; a percentage only from five runs. */
const cells = (rows: [number, number, number][]): PxRunCell[] =>
  rows.map(([attempts, s, st], i) => ({
    key: DIRS[i][0], attempts, success_n: s, success_pct: attempts < 5 ? null : Math.round((1000 * s) / attempts) / 10, stopped_n: st, stopped_pct: attempts < 5 ? null : Math.round((1000 * st) / attempts) / 10,
    yards_per_carry: attempts ? 4.1 : null,
  })); // prettier-ignore

let play = 100;
function ev(o: Partial<PxEvent> & Pick<PxEvent, "kind" | "week" | "text" | "defenders">): PxEvent {
  play += 7;
  return {
    game_id: `2026_${String(o.week).padStart(2, "0")}_X_Y`, play_id: play, season: 2026, date: `2026-12-${String(o.week).padStart(2, "0")}`, offense: "DEN", defense: "KC", qtr: 3, clock: "4:12", down: 3, ydstogo: 7,
    target: null, qb: { gsis_id: "00-0000201", name: "Quinn Back" }, outcome: o.kind === "sack" ? "sack" : null, air_yards: null, charted: { rushers: 4, blitzers: 0, contested: null }, qb_fault: o.kind === "sack" ? "not_flagged" : null,
    ...o,
  }; // prettier-ignore
}
const P = (id: string, name: string, role: PxEvent["defenders"][number]["role"], credit = 1) => ({ gsis_id: id, name, role, credit });

// ---- the KC defense's sacks and QB hits, newest first (11, so the list has a "Show all")
const KC_RUSH: PxEvent[] = [
  ev({ kind: "sack", week: 15, offense: "LAC", defense: "KC", qtr: 4, clock: "1:58", down: 2, ydstogo: 10, text: "(1:58) (Shotgun) L.Charger sacked at LAC 31 for -8 yards (sack split by K.Halfman and C.Otherhalf).", defenders: [P("00-0000301", "Kit Halfman", "half_sack", 0.5), P("00-0000302", "Cal Otherhalf", "half_sack", 0.5), P("00-0000301", "Kit Halfman", "qb_hit")] }),
  ev({ kind: "sack", week: 15, offense: "LAC", defense: "KC", qtr: 2, clock: "9:40", down: 1, ydstogo: 10, text: "(9:40) L.Charger sacked at LAC 44 for -3 yards.", defenders: [{ gsis_id: null, name: null, role: "sack", credit: 1 }], qb_fault: "qb_fault", charted: { rushers: 3, blitzers: 0, contested: null } }),
  ev({ kind: "sack", week: 15, offense: "LAC", defense: "KC", qtr: 1, clock: "12:03", down: 3, ydstogo: 6, text: "(12:03) (Shotgun) L.Charger sacked at LAC 20 for -9 yards (S.Edgerton).", defenders: [P("00-0000303", "Sol Edgerton", "sack"), P("00-0000303", "Sol Edgerton", "qb_hit")], charted: null, qb_fault: "uncharted" }),
  ev({ kind: "pass_defense", week: 14, offense: "LV", defense: "KC", qtr: 4, clock: "13:13", down: 2, ydstogo: 4, text: "(13:13) Pass incomplete short middle to a receiver (K.Halfman).", defenders: [P("00-0000301", "Kit Halfman", "qb_hit"), P("00-0000301", "Kit Halfman", "pass_defense")], outcome: "incomplete", charted: { rushers: 4, blitzers: 0, contested: null } }),
  ...[14, 13, 12, 11, 10, 9, 8].map((w, i) =>
    ev({ kind: "qb_hit", week: w, offense: ["LV", "BUF", "HOU", "CLE", "NYJ", "TEN", "CAR"][i], defense: "KC", qtr: 1 + (i % 4), clock: `${10 - i}:0${i}`, text: `(${10 - i}:0${i}) Pass incomplete short right to a receiver (S.Edgerton).`, defenders: [P("00-0000303", "Sol Edgerton", "qb_hit")], outcome: i ? "incomplete" : null, charted: { rushers: 5, blitzers: 1, contested: null } }),
  ),
]; // prettier-ignore
// ---- the DEN offense's sacks taken
const DEN_SACKS: PxEvent[] = [
  ev({ kind: "sack", week: 15, defense: "LV", qtr: 4, clock: "0:44", down: 3, ydstogo: 12, text: "(:44) (Shotgun) Q.Back sacked at DEN 22 for -7 yards (M.Raider).", defenders: [P("00-0000401", "Max Raider", "sack")], charted: null, qb_fault: "uncharted" }),
  ev({ kind: "sack", week: 13, defense: "NYJ", qtr: 2, clock: "6:15", down: 2, ydstogo: 8, text: "(6:15) Q.Back sacked at DEN 40 for -2 yards.", defenders: [{ gsis_id: null, name: null, role: "sack", credit: 1 }], qb_fault: "qb_fault", charted: { rushers: 4, blitzers: 0, contested: null } }),
  ev({ kind: "sack", week: 12, defense: "CLE", qtr: 1, clock: "3:30", down: 1, ydstogo: 10, text: "(3:30) Q.Back sacked at CLE 48 for -6 yards (sack split by B.Brown and D.Dawg).", defenders: [P("00-0000402", "Bo Brown", "half_sack", 0.5), P("00-0000403", "Dee Dawg", "half_sack", 0.5)], charted: { rushers: 5, blitzers: 1, contested: null } }),
]; // prettier-ignore

const SOURCES = [
  { key: "pbp", label: "Play-by-play", provider: "nflverse", note: "Who was credited on each play." },
  { key: "ftn", label: "Charting", provider: "FTN Data via nflverse (CC BY-SA 4.0)", note: "Rushers, blitzers and the quarterback-fault flag." },
  { key: "pfr", label: "Pressures", provider: "Pro-Football-Reference via nflverse", note: null },
];
const LEAGUE_RUSH = { dropbacks: 17553, charted_dropbacks: 16773, by_rushers: [rr("four", "Four rushers", 11800, 2030, 700), rr("five_plus", "Five or more", 3900, 860, 300), rr("three_or_fewer", "Three or fewer", 1073, 110, 31)], by_blitz: [rr("blitz", "Blitz", 4300, 950, 330), rr("no_blitz", "No blitz", 12473, 2050, 701)] }; // prettier-ignore

/** DEN's offense against KC: everything ready, the three-man rush thin. */
export const DEN: TrenchEvidence = {
  version: "px1.0", season: 2026, week: 16, game_id: GAME, offense: "DEN", defense: "KC", research_only: true, notice: null,
  through: { season: 2026, week: 15 }, charted_through: { season: 2026, week: 14 },
  pass_rush: {
    status: "ready", team: "KC", games: 14, weeks: [1, 2, 3, 4, 5, 6, 7, 8, 9, 11, 12, 13, 14, 15], dropbacks: 520, charted_dropbacks: 498,
    by_rushers: [rr("four", "Four rushers", 330, 66, 22), rr("five_plus", "Five or more", 156, 36, 12), rr("three_or_fewer", "Three or fewer", 12, 1, 0)],
    by_blitz: [rr("blitz", "Blitz", 140, 35, 13), rr("no_blitz", "No blitz", 358, 68, 21)],
    league: LEAGUE_RUSH, words: "KC got a hit or a sack on 20.0% of dropbacks when it sent four; the league is at 17.2%.", limit: LIMIT.rush,
  },
  rushers: {
    status: "ready", team: "KC", games: 14, weeks: [1, 2, 3, 4, 5, 6, 7, 8, 9, 11, 12, 13, 14, 15], team_sack_plays: 38, team_hit_or_sack_plays: 96,
    rows: [
      { gsis_id: "00-0000303", name: "Sol Edgerton", headshot_url: null, position: "DE", games: 14, pressures: 52, hurries: 28, qb_hits: 14, sacks: 10, sack_credit: 10, qb_hit_plays: 21,
        by_game: [{ week: 15, opponent: "LAC", pressures: 5, hurries: 3, qb_hits: 1, sacks: 1, sack_credit: 1, qb_hit_plays: 2, snaps: 48 }, { week: 14, opponent: "LV", pressures: 4, hurries: 2, qb_hits: 2, sacks: 0, sack_credit: 0, qb_hit_plays: 2, snaps: null }] },
      { gsis_id: "00-0000301", name: "Kit Halfman", headshot_url: null, position: "DT", games: 13, pressures: 31, hurries: 18, qb_hits: 7, sacks: 6.5, sack_credit: 6.5, qb_hit_plays: 9, by_game: [] },
      { gsis_id: "00-0000302", name: "Cal Otherhalf", headshot_url: null, position: "LB", games: 9, pressures: null, hurries: null, qb_hits: null, sacks: null, sack_credit: 2.5, qb_hit_plays: 4, by_game: [] },
    ],
    events: KC_RUSH, limit: LIMIT.rushers,
  },
  protection: {
    status: "ready", team: "DEN", games: 14, weeks: [1, 2, 3, 4, 5, 6, 7, 8, 10, 11, 12, 13, 14, 15], dropbacks: 505, charted_dropbacks: 470,
    by_rushers: [rr("four", "Four rushers", 320, 48, 17), rr("five_plus", "Five or more", 132, 30, 11), rr("three_or_fewer", "Three or fewer", 18, 2, 1)],
    by_blitz: [rr("blitz", "Blitz", 120, 27, 10), rr("no_blitz", "No blitz", 350, 53, 19)],
    league: LEAGUE_RUSH, words: null, limit: LIMIT.rush,
    qb_fault: { sacks: 30, charted: 27, qb_fault: 6, not_flagged: 21, uncharted: 3, league: { sacks: 1155, charted: 1093, qb_fault: 168, not_flagged: 925, uncharted: 62 }, words: "6 of DEN's 27 charted sacks were charted as the quarterback's. 3 more are not charted yet.", limit: LIMIT.fault },
    sacks: DEN_SACKS,
  },
  run_direction: {
    status: "ready", games: { offense: 14, defense: 14 }, directions: DIRS.map(([key, label]) => ({ key, label })),
    backs: [
      { gsis_id: "00-0041496", name: "Den Fakeback", headshot_url: null, attempts: 188, cells: cells([[22, 9, 4], [31, 14, 6], [34, 13, 7], [41, 15, 10], [28, 12, 5], [19, 7, 4], [13, 6, 2]]) },
      { gsis_id: "fake-DEN-rb2", name: "Den Mockrunner", headshot_url: null, attempts: 41, cells: cells([[4, 1, 1], [7, 3, 1], [8, 2, 3], [9, 4, 2], [6, 2, 1], [7, 3, 0], [0, 0, 0]]) },
    ],
    offense: { team: "DEN", attempts: 262, cells: cells([[31, 12, 6], [42, 19, 8], [46, 17, 11], [58, 22, 14], [38, 16, 7], [27, 11, 5], [20, 8, 4]]) },
    defense: { team: "KC", attempts: 301, cells: cells([[35, 16, 5], [47, 20, 9], [52, 18, 14], [66, 21, 19], [44, 17, 9], [33, 15, 6], [24, 12, 3]]) },
    league: { attempts: 9120, cells: cells([[1010, 420, 180], [1400, 590, 250], [1500, 600, 300], [1900, 740, 400], [1480, 600, 290], [1350, 570, 240], [980, 410, 170]]) },
    unlocated: { offense: 3, defense: 5 }, limit: LIMIT.run,
  },
  definitions: [{ term: "Successful run", words: "A run that left the offense better placed to score than before the snap." }, { term: "Stopped", words: "A run for no gain or a loss." }, { term: "Blitz", words: "The chart counted at least one extra rusher. A blitz can still send four." }],
  sources: SOURCES,
}; // prettier-ignore

/** The other side (KC's offense against DEN): a notice, the rushers thin, the protection and the run direction missing. */
export const KC: TrenchEvidence = {
  ...DEN, offense: "KC", defense: "DEN", notice: "Week 15 is still being loaded: these numbers stop at week 14.", through: { season: 2026, week: 14 }, charted_through: { season: 2026, week: 14 },
  pass_rush: { ...DEN.pass_rush!, status: "thin", team: "DEN", games: 1, weeks: [1], dropbacks: 31, charted_dropbacks: 0, by_rushers: [rr("four", "Four rushers", 0, 0, 0), rr("five_plus", "Five or more", 0, 0, 0), rr("three_or_fewer", "Three or fewer", 0, 0, 0)], by_blitz: [rr("blitz", "Blitz", 0, 0, 0), rr("no_blitz", "No blitz", 0, 0, 0)], words: null },
  rushers: { status: "thin", team: "DEN", games: 1, weeks: [1], team_sack_plays: 0, team_hit_or_sack_plays: 0, rows: [], events: [], limit: LIMIT.rushers },
  protection: { status: "missing" } as TrenchEvidence["protection"],
  run_direction: null,
}; // prettier-ignore

export const trenches = (gameId: string, offense: string): TrenchEvidence | null => (gameId !== GAME ? null : offense === "DEN" ? DEN : offense === "KC" ? KC : null);

// ---- WR vs CB
const TIPPED = ev({ kind: "interception", week: 9, defense: "KC", qtr: 2, clock: "0:31", down: 3, ydstogo: 9, text: "(:31) (Shotgun) Q.Back pass deep right intended for W.Leaner INTERCEPTED by S.Safetyman at KC 12 (tipped by R.Rightman).", defenders: [P(RIGHTMAN, "Rob Rightman", "pass_defense"), P("00-0000305", "Sy Safetyman", "pass_defense"), P("00-0000305", "Sy Safetyman", "interception")], target: { gsis_id: LEAN, name: "Wes Leaner", position: "WR" }, outcome: "intercepted", air_yards: 27, charted: { rushers: 4, blitzers: 0, contested: true }, vs_defense: true }); // prettier-ignore
const BREAKUP = ev({ vs_defense: false, kind: "pass_defense", week: 12, defense: "CLE", qtr: 1, clock: "8:02", down: 2, ydstogo: 5, text: "(8:02) Q.Back pass incomplete short left to W.Leaner (C.Corner).", defenders: [P("00-0000404", "Cy Corner", "pass_defense")], target: { gsis_id: LEAN, name: "Wes Leaner", position: "WR" }, outcome: "incomplete", air_yards: 6, charted: null }); // prettier-ignore
const RIGHTMAN_PLAYS: PxEvent[] = [
  ev({ kind: "pass_defense", week: 15, offense: "LAC", defense: "KC", qtr: 3, clock: "11:20", down: 1, ydstogo: 10, text: "(11:20) L.Charger pass incomplete deep left to T.Target (R.Rightman).", defenders: [P(RIGHTMAN, "Rob Rightman", "pass_defense")], target: { gsis_id: "00-0000501", name: "Ty Target", position: "WR" }, outcome: "incomplete", air_yards: 24, charted: { rushers: 4, blitzers: 0, contested: true } }),
  { ...TIPPED, vs_defense: undefined },
]; // prettier-ignore

const DEEP_LEAGUE = { targets: 15800, air_known: 15740, deep_targets: 1810, deep_rate_pct: 11.5, deep_completions: 640, deep_completion_pct: 35.4, deep_cpoe: 0, deep_cpoe_n: 1790, explosive_completions: 1480, explosive_per_game: 3.3 };
/** GET /api/matchups/evidence/coverage: KC is ready, DEN is thin (no percentage, no completion over expected), any other defense is missing. */
export function coverage(q: URLSearchParams): CoverageEvidence {
  const defense = q.get("defense") ?? "";
  const receiver = q.get("receiver");
  const corners = (q.get("corners") ?? "").split(",").filter(Boolean);
  const base = { version: "px1.0", season: Number(q.get("season") ?? 2026), week: Number(q.get("week") ?? 16), defense, research_only: true, notice: null, through: { season: 2026, week: 15 }, charted_through: { season: 2026, week: 14 }, definitions: [{ term: "Deep", words: "A target thrown 20 or more yards downfield." }], sources: SOURCES };
  const deep: CoverageEvidence["deep"] =
    defense === "KC"
      ? { status: "ready", team: "KC", games: 14, weeks: [1, 2, 3, 4, 5, 6, 7, 8, 9, 11, 12, 13, 14, 15], targets: 480, air_known: 478, deep_targets: 52, deep_rate_pct: 10.9, deep_completions: 20, deep_completion_pct: 38.5, deep_cpoe: 3.1, deep_cpoe_n: 50, explosive_completions: 44, explosive_per_game: 3.1,
          by_direction: [{ key: "left", label: "Left", deep_targets: 18, deep_completions: 7, explosive_completions: 15 }, { key: "middle", label: "Middle", deep_targets: 9, deep_completions: 5, explosive_completions: 12 }, { key: "right", label: "Right", deep_targets: 25, deep_completions: 8, explosive_completions: 17 }],
          league: DEEP_LEAGUE, words: "Offenses threw deep on 10.9% of their targets against KC and completed 20 of 52.", limit: LIMIT.deep }
      : defense === "DEN"
        ? { status: "thin", team: "DEN", games: 1, weeks: [1], targets: 31, air_known: 31, deep_targets: 3, deep_rate_pct: null, deep_completions: 1, deep_completion_pct: null, deep_cpoe: null, deep_cpoe_n: 3, explosive_completions: 2, explosive_per_game: null, by_direction: [], league: { ...DEEP_LEAGUE, deep_cpoe: null }, words: null, limit: LIMIT.deep }
        : ({ status: "missing" } as CoverageEvidence["deep"]); // prettier-ignore
  const rec: CoverageEvidence["receiver"] =
    receiver === LEAN ? { status: "ready", gsis_id: LEAN, name: "Wes Leaner", targets: 120, disrupted: 9, events: [BREAKUP, TIPPED], limit: LIMIT.disrupted }
    : receiver === SPLIT ? { status: "thin", gsis_id: SPLIT, name: "Evan Split Jr.", targets: 6, disrupted: 0, events: [], limit: LIMIT.disrupted }
    : receiver ? ({ status: "missing", gsis_id: receiver } as CoverageEvidence["receiver"])
    : null; // prettier-ignore
  const known: CoverageEvidence["corners"] = {
    [RIGHTMAN]: { gsis_id: RIGHTMAN, name: "Rob Rightman", pass_defense_plays: 8, interception_plays: 0, events: RIGHTMAN_PLAYS },
    [LEFTFIELD]: { gsis_id: LEFTFIELD, name: "Lou Leftfield", pass_defense_plays: 0, interception_plays: 0, events: [] },
  };
  return { ...base, deep, receiver: rec, corners: Object.fromEntries(corners.filter((c) => known[c]).map((c) => [c, known[c]])) };
}

// ---- what the server answers until the marts are built: every key, every section `missing`, counts null, lists empty
export const NOTICE = "The play evidence is being prepared. It will be here after the next data update.";
const NO_SPLIT = { by_rushers: [], by_blitz: [], dropbacks: null, charted_dropbacks: null };
const NO_SIDE = { status: "missing" as const, team: null, games: null, weeks: [], ...NO_SPLIT, league: NO_SPLIT, words: null, limit: LIMIT.rush };
const NO_FAULT = { sacks: null, charted: null, qb_fault: null, not_flagged: null, uncharted: null };
export const EMPTY_TRENCHES: TrenchEvidence = {
  version: "px1.0", season: 2026, week: 16, game_id: GAME, offense: "DEN", defense: "KC", research_only: true, notice: NOTICE, through: null, charted_through: null,
  pass_rush: NO_SIDE,
  protection: { ...NO_SIDE, qb_fault: { ...NO_FAULT, league: NO_FAULT, words: null, limit: LIMIT.fault }, sacks: [] },
  rushers: { status: "missing", team: null, games: null, weeks: [], team_sack_plays: null, team_hit_or_sack_plays: null, rows: [], events: [], limit: LIMIT.rushers },
  run_direction: { status: "missing", games: { offense: null, defense: null }, directions: DIRS.map(([key, label]) => ({ key, label })), backs: [], offense: { team: "DEN", attempts: null, cells: [] }, defense: { team: "KC", attempts: null, cells: [] }, league: { attempts: null, cells: [] }, unlocated: { offense: null, defense: null }, limit: LIMIT.run },
  definitions: DEN.definitions, sources: SOURCES,
}; // prettier-ignore
const NO_DEEP = { targets: null, air_known: null, deep_targets: null, deep_rate_pct: null, deep_completions: null, deep_completion_pct: null, deep_cpoe: null, deep_cpoe_n: null, explosive_completions: null, explosive_per_game: null };
export function emptyCoverage(q: URLSearchParams): CoverageEvidence {
  const receiver = q.get("receiver");
  const corners = (q.get("corners") ?? "").split(",").filter(Boolean);
  return {
    version: "px1.0", season: 2026, week: 16, defense: q.get("defense") ?? "", research_only: true, notice: NOTICE, through: null, charted_through: null,
    deep: { status: "missing", team: q.get("defense"), games: null, weeks: [], ...NO_DEEP, by_direction: [], league: NO_DEEP, words: null, limit: LIMIT.deep },
    receiver: receiver ? { status: "missing", gsis_id: receiver, name: null, targets: null, disrupted: null, events: [], limit: LIMIT.disrupted } : null,
    corners: Object.fromEntries(corners.map((c) => [c, { gsis_id: c, name: null, pass_defense_plays: null, interception_plays: null, events: [] }])),
    definitions: [], sources: SOURCES,
  }; // prettier-ignore
}

/** MX-1's block with the count MX-3 fills in (cbx1.1): a number, a real 0, and a mart that does not have the column. */
export function withBreakups(b: MatchupBoard): MatchupBoard {
  const ce = b.corner_evidence;
  if (!ce) return b;
  const set = (id: string, n: number | null) => {
    const c = ce.corners[id];
    return c ? { [id]: { ...c, windows: Object.fromEntries(Object.entries(c.windows).map(([k, w]) => [k, { ...w, throws: { ...w.throws, pass_defenses: n } }])) } } : {};
  };
  return { ...b, corner_evidence: { ...ce, version: "cbx1.1", corners: { ...ce.corners, ...set(RIGHTMAN, 11), ...set(LEFTFIELD, 0), ...set(MONTGOMERY, null) } } };
}
