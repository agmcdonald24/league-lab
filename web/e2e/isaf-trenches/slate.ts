// TR-1 (docs/TRENCHES.md): a synthetic week for the In the Trenches specs. Every player, injury and number is made up
// (the names say so: "Den Fakeback", "Mockley"); only the team codes are real. Sixteen games, thirty-two offenses, no
// RB story. The cases, all in week 16:
//   DEN at KC   500 interior snaps, 170 out, 55 questionable (two players: 35 and 20); a new right tackle; a full report
//   KC vs DEN   the same five; nothing changed (the other side of a flip from "Changes only")
//   BUF at MIA  the rostered back is the second one; slots not certain; the front suppressed; the report pending
//   LAC at LV   Thursday, final; retrospective
//   LA at SEA   every denominator unknown
// Week 15 pairs the teams differently; in week 14 DEN has a bye; week 13 is missing; week 12 has no games.
import type { TrAvailability, TrBack, TrDefender, TrFact, TrGame, TrGroup, TrLineGame, TrLinePlayer, TrMine, TrReport, TrSlate, TrSlateRow } from "../../src/lib/api";

const PAIRS: Record<number, [string, string][]> = {
  16: [["LAC", "LV"], ["DEN", "KC"], ["BUF", "MIA"], ["LA", "SEA"], ["DET", "GB"], ["PHI", "DAL"], ["TB", "ATL"], ["ARI", "SF"], ["BAL", "PIT"], ["CIN", "CLE"], ["HOU", "IND"], ["JAX", "TEN"], ["CHI", "MIN"], ["CAR", "NO"], ["NYG", "WAS"], ["NE", "NYJ"]],
  15: [["DEN", "LV"], ["KC", "LAC"], ["MIA", "BUF"], ["SEA", "SF"], ["GB", "CHI"], ["DAL", "NYG"], ["ATL", "CAR"], ["LA", "ARI"], ["PIT", "CIN"], ["CLE", "BAL"], ["IND", "JAX"], ["TEN", "HOU"], ["MIN", "DET"], ["NO", "TB"], ["WAS", "PHI"], ["NYJ", "NE"]],
  14: [["KC", "LV"], ["BUF", "NE"], ["DET", "MIN"], ["SEA", "LA"]],
};
/** The id of a recorded card fixture (web/fixtures/player), so a tap has a card to open. */
export const LEAD = "00-0041496";
export const id = (team: string, what: string) => (team === "DEN" && what === "rb1" ? LEAD : `fake-${team}-${what}`);
const cap = (t: string) => t[0] + t.slice(1).toLowerCase();
export const rb = (team: string, n: 1 | 2) => `${cap(team)} ${n === 1 ? "Fakeback" : "Mockrunner"}`;
const SLOTS = ["LT", "LG", "C", "RG", "RT"];
const OL = ["Mockley", "Fakerton", "Samplesen", "Dummond", "Testwell"];
const AT = "2026-12-26T21:00:00+00:00";

const kickoff = (week: number, i: number) => {
  const sunday = Date.UTC(2026, 11, 27 - 7 * (16 - week), 18, 0);
  if (week === 16 && i === 0) return new Date(sunday - 3 * 864e5 + 7.25 * 36e5).toISOString();
  return new Date(sunday + (i < 9 ? 0 : i < 14 ? 3.4 * 36e5 : 7.3 * 36e5)).toISOString();
};
const gid = (week: number, [away, home]: [string, string]) => `2026_${week}_${away}_${home}`;
const pendingTeam = (t: string) => t === "BUF" || t === "MIA";

function report(team: string, week: number): TrReport {
  if (week === 16 && pendingTeam(team)) return { status: "pending", words: "not published yet", fetched_at: AT };
  if (week === 16 && team === "SEA") return { status: "stale", words: "last read two days ago", fetched_at: "2026-12-24T21:00:00+00:00" };
  return { status: "in", words: "final injury report is in", fetched_at: AT };
}
function changes(off: string, def: string, week: number): TrFact[] {
  if (week !== 16) return [];
  if (off === "DEN")
    return [
      { key: "ol_new", words: "New right tackle: Den Newmock", tone: "new", is_new: true },
      { key: "dl_out", words: `${def} without 34% of its interior snaps`, tone: "out", is_new: true },
    ];
  if (off === "BUF") return [{ key: "report", words: "A regular's status is not known yet", tone: "unknown", is_new: true }];
  if (off === "PHI") return [{ key: "dl_q", words: `${def}: one interior regular questionable`, tone: "q", is_new: true }];
  if (off === "HOU") return [{ key: "ol_back", words: "Left guard is back", tone: "new", is_new: true }];
  return [];
}

export function slate(week: number): TrSlate {
  const base = { season: 2026, week, weeks: Array.from({ length: 18 }, (_, i) => i + 1), current_week: 16, method: "tr1.0", updated_at: AT, research_only: true, snapshot_id: `snap-${week}` };
  if (!PAIRS[week]) {
    const missing = week === 13;
    return { ...base, status: missing ? "missing" : "empty", notice: missing ? "Snap counts for week 13 have not been loaded." : `No games in week ${week}.`, words: null, games: [], rows: [] };
  }
  const state = (i: number) => (week < 16 || i === 0 ? ("final" as const) : null);
  const rows = PAIRS[week].flatMap((p, i) =>
    [p, [p[1], p[0]] as [string, string]].map(([off, def], side): TrSlateRow => {
      const ch = changes(off, def, week);
      return {
        game_id: gid(week, p),
        offense: off,
        defense: def,
        is_home: side === 1,
        kickoff_at: kickoff(week, i),
        state: state(i),
        backs: [1, 2].map((n) => ({ gsis_id: id(off, `rb${n}`), player_name: rb(off, n as 1 | 2), headshot_url: null, carries: n === 1 ? 60 : 31, team_rushes: 104 })),
        fact: ch[0] ?? { key: "same", words: off === "LA" ? "Line history unavailable" : "Same five for 3 games", tone: off === "LA" ? "unknown" : "same" },
        changes: ch,
        has_change: ch.length > 0,
        report: report(def, week),
        coverage: { line: off === "BUF" ? "names" : off === "LA" ? "missing" : "slots", front: off === "BUF" ? "suppressed" : off === "LA" ? "missing" : "ready" },
      };
    }),
  );
  return {
    ...base,
    status: "ready",
    notice: null,
    words: "Snap counts say who played, not how well. Research only.",
    games: PAIRS[week].map((p, i) => ({ game_id: gid(week, p), home: p[1], away: p[0], kickoff_at: kickoff(week, i), state: state(i) })),
    rows,
  };
}

const avail = (code: TrAvailability["code"], more: Partial<TrAvailability> = {}): TrAvailability => {
  const label = { out: "Out", questionable: "Questionable", doubtful: "Doubtful", practice_squad: "Practice squad", pending: "Report pending", not_listed: "Not on the report" }[code as string] ?? "Active";
  const tone = code === "out" ? "out" : ["questionable", "doubtful", "practice_squad"].includes(code) ? "q" : code === "pending" ? "unknown" : "ok";
  return { code, label, tone, confirmed_out: code === "out", practice: null, injury: null, source: "Official report", as_of: AT, words: `${label}${more.injury ? ` (${more.injury.toLowerCase()})` : ""}`, ...more };
};
const group = (c: [number, number, number, number], den: number, weeks: number[]): TrGroup => {
  const [out, doubtful, questionable, unresolved] = c;
  const available = den - out - doubtful - questionable - unresolved;
  const p = (n: number) => Math.round((1000 * n) / den) / 10;
  return { status: "ready", reason: null, games: weeks.length, weeks, snaps: den, out, doubtful, questionable, unresolved, available, out_pct: p(out), doubtful_pct: p(doubtful), questionable_pct: p(questionable), unresolved_pct: p(unresolved), available_pct: p(available), words: null };
};
const noGroup = (status: "suppressed" | "missing", reason: string): TrGroup => ({
  status, reason, games: null, weeks: [], snaps: null, out: null, doubtful: null, questionable: null, unresolved: null, available: null, out_pct: null, doubtful_pct: null, questionable_pct: null, unresolved_pct: null, available_pct: null, words: null,
});

export function game(week: number, gameId: string, off: string): TrGame | null {
  const row = slate(week).rows.find((r) => r.game_id === gameId && r.offense === off);
  if (!row) return null;
  const def = row.defense;
  const star = week === 16 && off === "DEN";
  const names = off === "BUF" && week === 16;
  const none = off === "LA" && week === 16;
  const weeks = [week - 4, week - 3, week - 2, week - 1];
  const ol = (i: number, newRt: boolean): { gsis_id: string; player_name: string } =>
    i === 4 && newRt ? { gsis_id: id(off, "ol9"), player_name: `${cap(off)} Newmock` } : { gsis_id: id(off, `ol${i}`), player_name: `${cap(off)} ${OL[i]}` };
  const history: TrLineGame[] = none
    ? []
    : weeks.map((w, k) => {
        const slots = !names || k < 2;
        return { week: w, game_id: `hist-${w}`, opponent: ["NYJ", "TEN", "CLE", "CAR"][k], has_slots: slots, chart_at: AT, team_snaps: 64, players: SLOTS.map((s, i) => ({ slot: slots ? s : null, ...ol(i, false), offense_snaps: 64 - i, projected: !(star && i === 4) })) };
      });
  const projected: TrLinePlayer[] = none
    ? []
    : SLOTS.map((s, i) => ({ slot: names ? null : s, ...ol(i, star), headshot_url: null, availability: avail(names ? "pending" : i === 1 && star ? "questionable" : "not_listed", i === 1 && star ? { injury: "Knee", practice: "Limited" } : {}), change: star && i === 4 ? "new" : null, change_words: star && i === 4 ? "He takes over from Den Testwell, who is out." : null }));
  const d = (key: string, last: string, g: "interior" | "edge", listed: string, snaps: number, den: number, a: TrAvailability): TrDefender => ({
    gsis_id: id(def, key), player_name: `${cap(def)} ${last}`, headshot_url: null, group: g, listed, snaps, group_snaps: den, share_pct: Math.round((1000 * snaps) / den) / 10, games: snaps > 50 ? 4 : 2, availability: a, is_new: a.confirmed_out,
  });
  const ok = avail("not_listed");
  const rotation: TrDefender[] = [
    d("dl1", "Placeholder", "interior", "DT", 170, 500, star ? avail("out", { injury: "Ankle", practice: "DNP" }) : ok),
    d("dl2", "Stubbington", "interior", "NT", 165, 500, star ? avail("not_listed", { practice: "DNP", words: "Not ruled out: missed practice (rest)" }) : ok),
    d("dl3", "Examplar", "interior", "DT", 35, 500, star ? avail("questionable", { injury: "Hip" }) : ok),
    d("dl4", "Notreal", "interior", "DT", 20, 500, star ? avail("questionable", { injury: "Back" }) : ok),
    d("dl5", "Fillerman", "interior", "DT", 110, 500, ok),
    d("de1", "Pretendson", "edge", "LDE", 210, 420, ok),
    d("de2", "Inventor", "edge", "RDE", 150, 420, star ? avail("doubtful", { injury: "Calf" }) : ok),
    d("de3", "Makebelieve", "edge", "RDE", 60, 420, star ? avail("practice_squad") : ok),
  ];
  const back = (n: 1 | 2): TrBack => ({
    gsis_id: id(off, `rb${n}`), player_name: rb(off, n), headshot_url: null, carries: n === 1 ? 60 : 31, team_rushes: 104, carry_pct: n === 1 ? 57.7 : 29.8, rz_carries: none ? null : n === 1 ? 11 : 4, team_rz_rushes: none ? null : 18, offense_snaps: none ? null : n === 1 ? 150 : 88, team_snaps: none ? null : 256, snap_pct: null, games: n === 1 ? 4 : 3, team_games: 4,
    availability: names ? avail("pending") : ok, returning: false, note: n === 2 && star ? "He missed one of the four games, so his share covers three." : null,
  });
  const suppressed = "Only 74% of the snaps by this front could be matched to a listed position, so no share is shown.";
  const side = (team: string | null, a: number, s: number, t: number) => ({ team, games: 6, weeks: [week - 6, week - 5, week - 4, week - 3, week - 2, week - 1], attempts: a, epa_known: a, success_n: s, success_pct: null, yards_known: a, stuff_n: t, stuff_pct: null });
  return {
    season: 2026, week, game_id: gameId, offense: off, defense: def, is_home: row.is_home, kickoff_at: row.kickoff_at, state: row.state, snapshot_id: `snap-${week}`, method: "tr1.0", updated_at: AT,
    basis: row.state ? "retrospective" : "live",
    basis_words: row.state ? "Reports and depth charts from before kickoff, read later." : "Snaps from the last four completed games.",
    reports: { offense: report(off, week), defense: report(def, week) },
    takeaway: star
      ? [
          { words: "Denver projects four of last game's five, with a new right tackle.", tone: "new" },
          { words: "Kansas City is missing players with 34% of its interior snaps over four games.", tone: "out" },
          { words: "Another 11% belongs to players listed as questionable.", tone: "q" },
        ]
      : names
        ? [{ words: "Neither team's report is out yet, so no absence is confirmed.", tone: "unknown" }]
        : none
          ? []
          : [{ words: `${off} has used the same five for three games, and ${def} has no confirmed absence up front.`, tone: "same" }],
    line: {
      status: none ? "missing" : names ? "names" : "slots",
      reason: none ? "No depth chart was published before this game." : names ? "Two linemen are listed at the same slot, so the five are names only." : null,
      projected, projected_words: "Projected from the depth chart of Dec 26.", history,
      continuity: none ? null : { same_five_games: 3, at_least: false, same_slots_games: names ? null : 3, words: "The same five led the line in the last three games." },
      opening: none ? null : { week: 1, retained: 4, players: [], words: "Four of the week 1 five are in this week's projection." },
      absent: star ? [{ gsis_id: id(off, "ol4"), player_name: "Den Testwell", slot: "RT", availability: avail("out", { injury: "Foot" }), is_new: true, words: "Out (foot)" }] : [],
    },
    front: {
      status: none ? "missing" : names ? "suppressed" : "ready",
      reason: none ? "Snap counts are missing for this team." : names ? suppressed : null,
      spots: none ? [] : names ? rotation.slice(0, 5).map((x) => ({ ...x, availability: avail("pending") })) : [rotation[5], rotation[6], rotation[7], ...rotation.slice(0, 3)],
      rotation: none ? [] : rotation,
      groups: none
        ? { interior: noGroup("missing", "Snap counts are missing for this team."), edge: noGroup("missing", "Snap counts are missing for this team.") }
        : names
          ? { interior: noGroup("suppressed", suppressed), edge: noGroup("suppressed", suppressed) }
          : { interior: group(star ? [170, 0, 55, 0] : [0, 0, 0, 0], 500, weeks), edge: group(star ? [0, 150, 0, 60] : [0, 0, 0, 0], 420, weeks) },
      coverage: none ? null : { classified_snaps: 920, unclassified_snaps: 12, words: "920 of 932 front snaps are by players with a listed position." },
    },
    backs: [back(1), back(2)],
    splits: star
      ? { status: "ready", words: null, together: { games: 9, weeks: [1, 2, 3, 4, 5, 6, 8, 9, 10], rows: [1, 2].map((n) => ({ gsis_id: id(off, `rb${n}`), player_name: rb(off, n as 1 | 2), carries: n === 1 ? 130 : 78, team_rushes: 240 })) }, apart: { games: 3, weeks: [11, 12, 15], rows: [{ gsis_id: id(off, "rb1"), player_name: rb(off, 1), carries: 58, team_rushes: 80 }] } }
      : { status: "thin", words: "The two backs have been apart in one game, too few to compare.", together: null, apart: null },
    run: none ? { status: "missing", offense: null, defense: null, league: null, definition: null } : { status: "ready", offense: side(off, 160, 72, 24), defense: side(def, 150, 60, 33), league: side(null, 5000, 2100, 900), definition: "Scrambles and kneels are left out." },
    sources: [
      { key: "snaps", label: "Snap counts", provider: "Fixture provider", fetched_at: AT, note: null, stale: false },
      { key: "injuries", label: "Injury reports", provider: "Fixture provider", fetched_at: AT, note: "Friday's report.", stale: week === 16 && def === "SEA" },
    ],
    definitions: [{ term: "Interior", words: "Players listed at defensive tackle or nose tackle." }],
  };
}

export const mine = (league: string, team: string, players: TrMine["players"]): TrMine => ({ league, team, players });
