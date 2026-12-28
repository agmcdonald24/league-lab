// ISAF mobile navigation (PR 1, "Stable navigation"): ONE map from a route to the place it lives in the app — the
// primary destination lit in the bottom bar (phone) and the top bar (desktop), the secondary row under it, and the
// Research chooser's tools. Deep links, the phone bar and the desktop bar all read this file; nothing else decides
// which destination a screen belongs to.
//
// With a league the five destinations are the same, in the same order, for every league:
//   Week · Team · Moves · Research · League
// Browsing without a league (a reference key, lib/refleague.ts) keeps the public set: Home · Rankings · Research ·
// Trades (the calculator alone).
import type { RouteName } from "./router.svelte";
import { isTrenches, TRENCHES_PATH } from "./trenches";

export type Dest = "week" | "team" | "moves" | "research" | "league";
export type BrowseDest = "home" | "rankings" | "research" | "trades";
export type AnyDest = Dest | BrowseDest;

export interface Screen {
  key: string; // the test id's suffix (`sub-<key>`) and the lit check
  label: string;
  path: string; // with its own query, when the screen is a preset of another (Team film)
}

export interface Destination {
  key: AnyDest;
  label: string;
  path: string; // the first tap ("" for Research: it opens the chooser)
  testid: string; // kept from the earlier bar where a destination took over a tab (other specs read them)
}

/** The five destinations with a league, in their fixed order. */
export const DESTINATIONS: Destination[] = [
  { key: "week", label: "Week", path: "/", testid: "tab-myteam" },
  { key: "team", label: "Team", path: "/team", testid: "tab-team" },
  { key: "moves", label: "Moves", path: "/waivers", testid: "tab-waivers" },
  { key: "research", label: "Research", path: "", testid: "tab-players" },
  { key: "league", label: "League", path: "/league", testid: "tab-league" },
];

/** Browsing without a league: the public set (a screen that needs a team is not here). */
export const BROWSE_DESTINATIONS: Destination[] = [
  { key: "home", label: "Home", path: "/home", testid: "tab-home" },
  { key: "rankings", label: "Rankings", path: "/rankings", testid: "tab-rankings" },
  { key: "research", label: "Research", path: "", testid: "tab-players" },
  { key: "trades", label: "Trades", path: "/trade-calc", testid: "tab-trades" },
];

// ---- the research tools (the chooser's groups; the strip on each research screen names the one on screen)
export type ToolKey = "film" | "teamfilm" | "players" | "rankings" | "trends" | "matchups" | "trenches" | "compare" | "dynasty" | "rookies" | "prospects";
export type ToolGroup = "watch" | "players" | "dynasty";
export interface Tool {
  key: ToolKey;
  group: ToolGroup;
  label: string;
  path: string;
  needsTeam?: boolean; // My Team Film: only with a league and a team
}
export const GROUPS: { key: ToolGroup; label: string }[] = [
  { key: "watch", label: "Watch" },
  { key: "players", label: "Players" },
  { key: "dynasty", label: "Dynasty & draft" },
];

export interface ToolYears {
  rookies: number | null; // the rookie class on the board (GET /api/rookies → class_year)
  prospects: number | null; // the next class (GET /api/prospects → classes[0] / class_year)
}

/** Team film: NFL, the selected season, My team, every week (the archive, not the latest week). */
export function teamFilmPath(season: number | null): string {
  const q = new URLSearchParams({ level: "nfl", scope: "my_team", week: "all" });
  if (season !== null) q.set("season", String(season));
  return `/film?${q.toString()}`;
}

export function tools(years: ToolYears, season: number | null): Tool[] {
  return [
    { key: "film", group: "watch", label: "Film Room", path: "/film" },
    { key: "teamfilm", group: "watch", label: "My Team Film", path: teamFilmPath(season), needsTeam: true },
    { key: "players", group: "players", label: "Player Stats", path: "/players" },
    { key: "rankings", group: "players", label: "Rankings", path: "/rankings" },
    { key: "trends", group: "players", label: "Trends", path: "/trends" },
    { key: "matchups", group: "players", label: "Player Matchups", path: "/matchups" },
    { key: "trenches", group: "players", label: "In the Trenches", path: TRENCHES_PATH },
    { key: "compare", group: "players", label: "Compare", path: "/compare" },
    { key: "dynasty", group: "dynasty", label: "Dynasty Values", path: "/dynasty" },
    { key: "rookies", group: "dynasty", label: years.rookies ? `${years.rookies} NFL Rookies` : "NFL Rookies", path: "/rookies" },
    { key: "prospects", group: "dynasty", label: years.prospects ? `${years.prospects} Draft Class` : "Draft Class", path: "/prospects" },
  ];
}

/** The quick links at the head of the chooser: by the league's format (the full set stays below in both). */
export const QUICK: Record<"redraft" | "dynasty", ToolKey[]> = {
  redraft: ["trenches", "rankings", "compare", "film"],
  dynasty: ["trenches", "prospects", "dynasty", "film"],
};

/** A league reads as dynasty when its rules say so, else when its scoring line does (the house labels do). */
export function isDynasty(leagueType: string | null | undefined, scoringLabel: string | null | undefined): boolean {
  if (leagueType) return leagueType === "dynasty";
  return /\bdynasty\b/i.test(scoringLabel ?? "");
}

const isTeamFilm = (name: RouteName, params: URLSearchParams) => name === "film" && params.get("scope") === "my_team";

/** The research tool on screen, or null (not a research screen). */
export function toolOf(name: RouteName, params: URLSearchParams, path = ""): ToolKey | null {
  switch (name) {
    case "film":
      return isTeamFilm(name, params) ? "teamfilm" : "film";
    case "players":
    case "receivers":
      return "players";
    case "matchups":
      return isTrenches(params) ? "trenches" : "matchups"; // ---- TR-1: its own tool, on the Matchups screen
    case "rankings":
    case "trends":
    case "compare":
    case "dynasty":
    case "rookies":
    case "prospects":
      return name;
    case "public":
      // a canonical public page the app has no screen of its own for: a class's ranking, a prospect's page
      if (/^\/dynasty\/rookie-rankings(\/|$)/.test(path)) return "rookies";
      if (/^\/prospects(\/|$)/.test(path)) return "prospects";
      if (/^\/dynasty(\/|$)/.test(path)) return "dynasty";
      return null; // /nfl, /research: the public site (the ⋯ menu), not the league's tools
    default:
      return null;
  }
}

/**
 * The destination a route lives in. A player's page, About and the like belong to none (the caller keeps the last
 * one lit: Back goes there). `browsing`: without a league (the public set).
 */
export function destOf(name: RouteName, params: URLSearchParams, browsing: boolean, path = ""): AnyDest | null {
  if (browsing) {
    if (name === "home") return "home";
    if (name === "rankings") return "rankings";
    if (name === "trade-calc" || name === "trades") return "trades";
    return toolOf(name, params, path) ? "research" : null;
  }
  switch (name) {
    case "week":
      return "week";
    case "team":
    case "ros":
    case "watchlist":
      return "team";
    case "waivers":
    case "trades":
    case "trade-calc":
      return "moves";
    case "league":
    case "draft":
    case "recap":
      return "league";
    default:
      if (isTeamFilm(name, params)) return "team"; // Team film: the roster's own film (Team's row)
      return toolOf(name, params, path) ? "research" : null;
  }
}

/** The secondary row of a destination (empty: none). Research has no row: the chooser and the tool strip. */
export function screensOf(dest: AnyDest | null, opts: { season: number | null; watchlist: boolean; browsing: boolean }): Screen[] {
  if (opts.browsing) return [];
  switch (dest) {
    case "team":
      return [
        { key: "team", label: "Roster", path: "/team" },
        { key: "ros", label: "Season outlook", path: "/ros" },
        { key: "teamfilm", label: "Team film", path: teamFilmPath(opts.season) },
        ...(opts.watchlist ? [{ key: "watchlist", label: "Watchlist", path: "/watchlist" }] : []),
      ];
    case "moves":
      return [
        { key: "waivers", label: "Waivers", path: "/waivers" },
        { key: "trades", label: "Trade Finder", path: "/trades" },
        { key: "trade-calc", label: "Calculator", path: "/trade-calc" },
      ];
    case "league":
      return [
        { key: "league", label: "Standings", path: "/league" },
        { key: "draft", label: "Draft History", path: "/draft" },
        { key: "recap", label: "Season Recap", path: "/recap" },
      ];
    default:
      return [];
  }
}

/** The key of the secondary screen on screen (Team film is a preset of /film; /receivers is Stats). */
export function screenKeyOf(name: RouteName, params: URLSearchParams): string {
  if (isTeamFilm(name, params)) return "teamfilm";
  return name;
}

/** Team-specific destinations: the selected team's name is shown on them. */
export const TEAM_DESTS: ReadonlySet<AnyDest> = new Set<AnyDest>(["week", "team", "moves"]);
