// UX-1: the redesign's one map from a route to its place: Team · Matchups · Players · Moves · League, the same five for
// every league. The classic map (lib/nav.ts) is untouched; this file only regroups the same paths, so no address changes.
import type { RouteName } from "../router.svelte";
import { teamFilmPath } from "../nav";

export type NextDest = "team" | "matchups" | "players" | "moves" | "league" | "home" | "trades";
export interface NextItem {
  key: NextDest;
  label: string;
  path: string;
}
export const NEXT_DESTS: NextItem[] = [
  { key: "team", label: "Team", path: "/" },
  { key: "matchups", label: "Matchups", path: "/matchups" },
  { key: "players", label: "Players", path: "/players" },
  { key: "moves", label: "Moves", path: "/waivers" },
  { key: "league", label: "League", path: "/league" },
];
/** Without a league: everything here works for a visitor; what needs a roster is not offered. */
export const NEXT_BROWSE: NextItem[] = [
  { key: "home", label: "Home", path: "/home" },
  { key: "matchups", label: "Matchups", path: "/matchups" },
  { key: "players", label: "Players", path: "/players" },
  { key: "trades", label: "Trades", path: "/trade-calc" },
];

export interface NextScreen {
  key: string;
  label: string;
  path: string;
  short?: string; // what the More button says while this screen is open (one line at 390 px)
  group?: string; // under More: which kind of research it is
}
const isTeamFilm = (name: RouteName, p: URLSearchParams) => name === "film" && p.get("scope") === "my_team";

export function nextDestOf(name: RouteName, p: URLSearchParams, browsing: boolean, path = ""): NextDest | null {
  switch (name) {
    case "home":
      return browsing ? "home" : null;
    case "week":
    case "team":
    case "ros":
    case "watchlist":
      return browsing ? null : "team";
    case "matchups":
      return "matchups";
    case "waivers":
    case "trades":
    case "trade-calc":
      return browsing ? "trades" : "moves";
    case "league":
    case "draft":
    case "recap":
      return browsing ? null : "league";
    case "film":
      return isTeamFilm(name, p) && !browsing ? "team" : "players";
    case "players":
    case "receivers":
    case "compare":
    case "rankings":
    case "trends":
    case "dynasty":
    case "rookies":
    case "prospects":
      return "players";
    case "public":
      return /^\/(dynasty|prospects)(\/|$)/.test(path) ? "players" : null;
    default:
      return null;
  }
}

/** The key of the screen on screen, as `nextScreens` names them. */
export function nextScreenKey(name: RouteName, p: URLSearchParams, path = ""): string {
  if (isTeamFilm(name, p)) return "teamfilm";
  if (name === "receivers") return "players";
  if (name === "week") return "team";
  if (name === "public") return /^\/prospects/.test(path) ? "prospects" : /rookie/.test(path) ? "rookies" : "dynasty";
  return name;
}

/** A destination's screens: `main` in the row, `more` behind one disclosure. Team and Matchups show no row on their own
 *  screen (Team carries its links in the page, Matchups its views). */
export function nextScreens(
  dest: NextDest | null,
  o: { season: number | null; watchlist: boolean; rookies: number | null; prospects: number | null },
): { main: NextScreen[]; more: NextScreen[] } {
  switch (dest) {
    case "team":
      return {
        main: [
          { key: "team", label: "Roster", path: "/team" },
          { key: "ros", label: "Outlook", path: "/ros" },
          { key: "teamfilm", label: "Team film", path: teamFilmPath(o.season) },
          ...(o.watchlist ? [{ key: "watchlist", label: "Watchlist", path: "/watchlist" }] : []),
        ],
        more: [],
      };
    case "players":
      return {
        main: [
          { key: "players", label: "Search", path: "/players" },
          { key: "compare", label: "Compare", path: "/compare" },
          { key: "film", label: "Film Room", path: "/film" },
        ],
        more: [
          { key: "rankings", label: "Rankings", path: "/rankings", group: "NFL research" },
          { key: "trends", label: "Trends", path: "/trends", group: "NFL research" },
          { key: "dynasty", label: "Dynasty values", short: "Dynasty", path: "/dynasty", group: "NFL research" },
          { key: "rookies", label: o.rookies ? `${o.rookies} rookies` : "Rookies", path: "/rookies", group: "Rookies and prospects" },
          { key: "prospects", label: o.prospects ? `${o.prospects} draft class` : "Draft class", short: o.prospects ? `${o.prospects} draft` : "Draft class", path: "/prospects", group: "Rookies and prospects" },
        ],
      };
    case "moves":
      return {
        main: [
          { key: "waivers", label: "Waivers", path: "/waivers" },
          { key: "trades", label: "Trade finder", path: "/trades" },
          { key: "trade-calc", label: "Calculator", path: "/trade-calc" },
        ],
        more: [],
      };
    case "league":
      return {
        main: [
          { key: "league", label: "Standings", path: "/league" },
          { key: "draft", label: "Drafts", path: "/draft" },
          { key: "recap", label: "Recap", path: "/recap" },
        ],
        more: [],
      };
    default:
      return { main: [], more: [] };
  }
}

// ---- the search's destinations: a name and the words people type for it
export interface FindItem {
  label: string;
  hint: string;
  path: string;
  words: string;
  league?: boolean; // only with a league and a team
}
export const FIND: FindItem[] = [
  { label: "In the Trenches", hint: "Lines, fronts and backfields", path: "/matchups?view=everyone&bpos=RB&panel=trenches", words: "in the trenches trench offensive line o-line oline ol defensive line front blocking run game rb matchups injuries" },
  { label: "WR vs CB", hint: "Receivers and the corners they face", path: "/matchups?view=everyone&bpos=WR&panel=coverage", words: "wr vs cb wr/cb wr cb cornerback cornerbacks corner coverage shadow secondary receiver matchups" },
  { label: "Every matchup", hint: "The full slate by position", path: "/matchups?view=everyone", words: "every matchup full slate defense vs position dvp opponents" },
  { label: "Team", hint: "Your score and lineup", path: "/", words: "my team lineup roster starters week score bench taxi ir", league: true },
  { label: "Season outlook", hint: "Rest of season for your roster", path: "/ros", words: "season outlook rest of season ros", league: true },
  { label: "Waivers", hint: "Who to add and drop", path: "/waivers", words: "waivers waiver wire add drop faab free agents pickups moves", league: true },
  { label: "Trade finder", hint: "Partners and offers", path: "/trades", words: "trade finder trades partners", league: true },
  { label: "Trade calculator", hint: "Weigh one deal", path: "/trade-calc", words: "trade calculator calc value picks" },
  { label: "Standings", hint: "Your league", path: "/league", words: "league standings scores games playoffs", league: true },
  { label: "Season recap", hint: "Your league's year", path: "/recap", words: "recap season history champions my season", league: true },
  { label: "Draft history", hint: "Your league's drafts", path: "/draft", words: "draft history picks tendencies", league: true },
  { label: "Player stats", hint: "Every player", path: "/players", words: "player stats players search table" },
  { label: "Compare", hint: "Players side by side", path: "/compare", words: "compare scatter chart versus side by side" },
  { label: "Film Room", hint: "Watch the snaps", path: "/film", words: "film room video highlights watch tape college" },
  { label: "Rankings", hint: "This week and rest of season", path: "/rankings", words: "rankings ranks who to start" },
  { label: "Trends", hint: "Roles on the move", path: "/trends", words: "trends usage snaps rising falling" },
  { label: "Dynasty values", hint: "Players and picks", path: "/dynasty", words: "dynasty values picks market" },
  { label: "Rookies", hint: "The NFL rookie class", path: "/rookies", words: "rookies rookie rankings class" },
  { label: "Draft class", hint: "College prospects", path: "/prospects", words: "draft class prospects college big board devy" },
];
const plain = (s: string) => s.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
/** The destinations whose name or words start with what was typed (every typed word, in any order). */
export function findPlaces(q: string, hasTeam: boolean, limit = 4): FindItem[] {
  const typed = plain(q).split(/\s+/).filter(Boolean);
  const pool = FIND.filter((f) => hasTeam || !f.league);
  if (!typed.length) return pool.slice(0, limit);
  const score = (f: FindItem) => (plain(f.label).startsWith(typed.join(" ")) ? 0 : 1);
  return pool
    .filter((f) => {
      const ws = plain(`${f.label} ${f.words}`).split(/\s+/);
      return typed.every((t) => ws.some((w) => w.startsWith(t)));
    })
    .sort((a, b) => score(a) - score(b))
    .slice(0, limit);
}
