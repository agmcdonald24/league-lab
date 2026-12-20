// ---- DY-11: the college game log's words (docs/COLLEGE_FILM.md § 4). Numbers come from the API's box rows only:
// null is "not in the box score" (an em dash or a status word, never 0); a status is said in words (Upcoming, No stat
// line, DNP), never as zeros. Dates are the API's America/New_York dates, formatted without a time zone shift.
import type { CollegeExtraKey, CollegeLineKey, CollegeLog, CollegeLogRow, CollegeStats, FilmRoomItem } from "./api";
import { coverageLabel } from "./film";

type Stats = Partial<CollegeStats> | null | undefined;

const num = (v: number | null | undefined): number | null => (typeof v === "number" && Number.isFinite(v) ? v : null);
export const fmt = (v: number | null | undefined) => {
  const n = num(v);
  return n === null ? "—" : n.toLocaleString("en-US");
};

/** "Sep 27" from "2025-09-27" (the date as the API gives it: no shift into the reader's zone). */
export function dateWords(d: string | null | undefined): string {
  if (!d || !/^\d{4}-\d{2}-\d{2}/.test(d)) return "";
  const t = new Date(`${d.slice(0, 10)}T12:00:00Z`);
  return t.toLocaleDateString("en-US", { month: "short", day: "numeric", timeZone: "UTC" });
}

/** "vs Texas", "at Washington", "Indiana" (neutral: the date line says Neutral). */
export function opponentWords(r: Pick<CollegeLogRow, "home_away" | "opponent">): string {
  const o = r.opponent ?? "Opponent unknown";
  return r.home_away === "away" ? `at ${o}` : r.home_away === "neutral" ? o : `vs ${o}`;
}

/** "W 24–6" (the team's points first), or null when there is no result. */
export function resultWords(r: Pick<CollegeLogRow, "result">): string | null {
  const x = r.result;
  if (!x || !x.outcome) return null;
  return `${x.outcome} ${x.team_points}–${x.opp_points}`;
}

export const STATUS_WORDS: Record<NonNullable<CollegeLogRow["status"]>, string | null> = {
  played: null,
  no_stats: "No stat line",
  upcoming: "Upcoming",
  dnp: "DNP",
};

/** The row's status in words: the API's (Result pending, …) when it sends them, never "Final" (the result says it). */
export function statusText(r: Pick<CollegeLogRow, "status" | "status_words">): string | null {
  if (r.status_words && r.status_words !== "Final") return r.status_words;
  return r.status ? STATUS_WORDS[r.status] : null;
}

export const LINE_LABEL: Record<CollegeLineKey, string> = {
  rec: "Rec",
  rec_yds: "Yds",
  rec_td: "TD",
  rush_att: "Car",
  rush_yds: "Yds",
  rush_td: "TD",
  pass_cmp_att: "C/A",
  pass_yds: "Yds",
  pass_td: "TD",
  pass_int: "INT",
};
const LINE_WORD: Record<CollegeLineKey, string> = {
  rec: "rec",
  rec_yds: "yds",
  rec_td: "TD",
  rush_att: "car",
  rush_yds: "rush yds",
  rush_td: "TD",
  pass_cmp_att: "",
  pass_yds: "pass yds",
  pass_td: "TD",
  pass_int: "INT",
};
const TILE_LABEL: Record<CollegeLineKey, string> = {
  rec: "Catches",
  rec_yds: "Yards",
  rec_td: "TD",
  rush_att: "Carries",
  rush_yds: "Yards",
  rush_td: "TD",
  pass_cmp_att: "Cmp / Att",
  pass_yds: "Yards",
  pass_td: "TD",
  pass_int: "INT",
};

/** The position's line from the API (WR/TE: rec, yds, TD; RB: car, yds, TD; QB: C/A, yds, TD, INT). */
export function lineKeys(log: Pick<CollegeLog, "line"> | null | undefined): CollegeLineKey[] {
  const l = log?.line ?? [];
  return l.length ? l : ["rec", "rec_yds", "rec_td"];
}

export function cell(s: Stats, k: CollegeLineKey): string {
  if (!s) return "—";
  if (k === "pass_cmp_att") {
    if (s.pass_cmp_att) return s.pass_cmp_att;
    const c = num(s.pass_cmp);
    const a = num(s.pass_att);
    return c === null || a === null ? "—" : `${c}/${a}`;
  }
  return fmt(s[k]);
}

/** "8 rec · 81 yds · 1 TD" — the line in words (the sheet's head, a screen reader's row). Null with no box row. */
export function lineWords(s: Stats, keys: CollegeLineKey[]): string | null {
  if (!s) return null;
  const parts = keys.map((k) => (k === "pass_cmp_att" ? cell(s, k) : `${cell(s, k)} ${LINE_WORD[k]}`.trim()));
  return parts.every((p) => p.startsWith("—")) ? null : parts.join(" · ");
}

const EXTRA_WORD: Record<CollegeExtraKey, (v: number) => string> = {
  targets: (v) => `${v} target${v === 1 ? "" : "s"}`,
  rec_long: (v) => `long ${v}`,
  rush_att: (v) => `${v} car`,
  rush_yds: (v) => `${v} rush yds`,
  rush_td: (v) => `${v} rush TD`,
  rec: (v) => `${v} rec`,
  rec_yds: (v) => `${v} rec yds`,
  rec_td: (v) => `${v} rec TD`,
};

/** The secondary numbers, only where the box score has them (a carry or two for a receiver, the long catch). */
export function extraWords(s: Stats, keys: CollegeExtraKey[] | null | undefined): string | null {
  if (!s || !keys?.length) return null;
  const has = (k: CollegeExtraKey) => num(s[k]) !== null;
  // a group of a different kind (a receiver's carries) is said only when he had one; a lone zero says nothing
  const rushing = (["rush_att", "rush_yds", "rush_td"] as CollegeExtraKey[]).filter((k) => keys.includes(k));
  const receiving = (["rec", "rec_yds", "rec_td"] as CollegeExtraKey[]).filter((k) => keys.includes(k));
  const out: string[] = [];
  for (const k of keys) {
    if (!has(k)) continue;
    const v = num(s[k]) as number;
    if (rushing.includes(k) && !(num(s.rush_att) ?? 0)) continue;
    if (receiving.includes(k) && !(num(s.rec) ?? 0)) continue;
    if (k === "rush_td" || k === "rec_td") {
      if (!v) continue;
    }
    out.push(EXTRA_WORD[k](v));
  }
  return out.length ? out.join(" · ") : null;
}

/** The season's tiles: games with stats, then the line's totals. */
export function totalTiles(log: CollegeLog): { key: string; label: string; value: string }[] {
  const t = log.totals;
  if (!t) return [];
  return [
    { key: "games", label: "Games", value: fmt(t.games_with_stats) },
    ...lineKeys(log).map((k) => ({ key: k, label: TILE_LABEL[k], value: cell(t.stats, k) })),
  ];
}

/** "Every target (the uploader's words) · 3:59" or "Game highlights · 3:09": what a filmed row's lead is. */
export function clipWords(f: FilmRoomItem): string {
  const cov = coverageLabel(f);
  const what = f.clip_kind === "condensed_game" ? "Condensed game" : f.clip_kind === "season_reel" ? "Season highlights" : (cov ?? "Game highlights");
  return [what, f.length].filter(Boolean).join(" · ");
}

/** The selected game's head: "Sep 27 · at Washington · W 24–6". */
export function gameHead(r: CollegeLogRow): string {
  return [dateWords(r.date), opponentWords(r), resultWords(r) ?? statusText(r)].filter(Boolean).join(" · ");
}

/** The playable order of one selection: the asked upload, then the rest in the API's order (a failed clip moves on). */
export function selectionSources(r: CollegeLogRow | null, condensed: boolean): FilmRoomItem[] {
  if (!r) return [];
  return condensed ? r.film.condensed : r.film.sources.length ? r.film.sources : r.film.lead ? [r.film.lead] : [];
}
