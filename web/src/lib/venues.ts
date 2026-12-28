// HF-1 (docs/HOME_FIELD.md): the NFL's home fields and their photos. Two questions, kept apart: where a TEAM plays its home
// games in a season (a player's backdrop), and what the building of a GAME looks like (asked by the stadium id the API
// resolved, never by the teams). Buffalo's two buildings share an id in the schedules, so both answers need the season.
//
// A photo ships only with a credit: `assets/venues/<id>-{sm,lg}.webp` in git AND a row in CREDITS. Without both the
// place keeps its name and the plain dark panel. `assets/venues/private/` is git-ignored: files there show on the machine
// that has them, to look at a photo before its licence is settled.
import { teamKey, teamLabel } from "./theme";
import { CREDITS, type Credit } from "./venueCredits";

/** The rollback, in one line: false = no photo, no picker, everywhere. */
export const HOME_FIELD = true;

export interface Venue {
  id: string; // what a manager's choice stores
  stadium: string; // the registry's id (src/league_lab/ingest/reference/stadiums.csv)
  teams: string[];
  name: string;
  place: string;
  x: number; // where the crop looks, in percent
  y: number;
  since?: number; // first and last season, where the building or the tenant changed
  until?: number;
  also?: string; // another name people search for
}
export const VENUES: Venue[] = [
  { id: "dal", stadium: "DAL00", teams: ["DAL"], name: "AT&T Stadium", place: "Arlington, TX", x: 50, y: 60 },
  { id: "atl", stadium: "ATL97", teams: ["ATL"], name: "Mercedes-Benz Stadium", place: "Atlanta, GA", x: 50, y: 64 },
  { id: "bal", stadium: "BAL00", teams: ["BAL"], name: "M&T Bank Stadium", place: "Baltimore, MD", x: 50, y: 62 },
  { id: "car", stadium: "CAR00", teams: ["CAR"], name: "Bank of America Stadium", place: "Charlotte, NC", x: 50, y: 62 },
  { id: "chi", stadium: "CHI98", teams: ["CHI"], name: "Soldier Field", place: "Chicago, IL", x: 50, y: 60 },
  { id: "cin", stadium: "CIN00", teams: ["CIN"], name: "Paycor Stadium", place: "Cincinnati, OH", x: 50, y: 58 },
  { id: "cle", stadium: "CLE00", teams: ["CLE"], name: "Huntington Bank Field", place: "Cleveland, OH", x: 50, y: 50 },
  { id: "den", stadium: "DEN00", teams: ["DEN"], name: "Empower Field at Mile High", place: "Denver, CO", x: 50, y: 74 },
  { id: "det", stadium: "DET00", teams: ["DET"], name: "Ford Field", place: "Detroit, MI", x: 50, y: 62 },
  { id: "nyc", stadium: "NYC01", teams: ["NYG", "NYJ"], name: "MetLife Stadium", place: "East Rutherford, NJ", x: 50, y: 48 },
  { id: "ne", stadium: "BOS00", teams: ["NE"], name: "Gillette Stadium", place: "Foxborough, MA", x: 48, y: 48 },
  { id: "ari", stadium: "PHO00", teams: ["ARI"], name: "State Farm Stadium", place: "Glendale, AZ", x: 50, y: 50 },
  { id: "gb", stadium: "GNB00", teams: ["GB"], name: "Lambeau Field", place: "Green Bay, WI", x: 50, y: 60 },
  { id: "hou", stadium: "HOU00", teams: ["HOU"], name: "Reliant Stadium", place: "Houston, TX", x: 50, y: 78, also: "NRG Stadium" },
  { id: "ind", stadium: "IND00", teams: ["IND"], name: "Lucas Oil Stadium", place: "Indianapolis, IN", x: 50, y: 82 },
  { id: "sofi", stadium: "LAX01", teams: ["LA", "LAC"], name: "SoFi Stadium", place: "Inglewood, CA", x: 50, y: 56, since: 2020 },
  { id: "jax", stadium: "JAX00", teams: ["JAX"], name: "EverBank Stadium", place: "Jacksonville, FL", x: 50, y: 50 },
  { id: "kc", stadium: "KAN00", teams: ["KC"], name: "Arrowhead Stadium", place: "Kansas City, MO", x: 50, y: 60 },
  { id: "was", stadium: "WAS00", teams: ["WAS"], name: "Northwest Stadium", place: "Landover, MD", x: 50, y: 40 },
  { id: "lv", stadium: "VEG00", teams: ["LV"], name: "Allegiant Stadium", place: "Las Vegas, NV", x: 50, y: 76, since: 2020 },
  { id: "mia", stadium: "MIA00", teams: ["MIA"], name: "Hard Rock Stadium", place: "Miami Gardens, FL", x: 50, y: 56 },
  { id: "min", stadium: "MIN01", teams: ["MIN"], name: "U.S. Bank Stadium", place: "Minneapolis, MN", x: 50, y: 72 },
  { id: "ten", stadium: "NAS00", teams: ["TEN"], name: "Nissan Stadium", place: "Nashville, TN", x: 50, y: 55 },
  { id: "no", stadium: "NOR00", teams: ["NO"], name: "Caesars Superdome", place: "New Orleans, LA", x: 50, y: 58 },
  { id: "buf", stadium: "BUF00", teams: ["BUF"], name: "Highmark Stadium", place: "Orchard Park, NY", x: 50, y: 60, since: 2026 },
  { id: "buf-old", stadium: "BUF00", teams: ["BUF"], name: "Highmark Stadium (to 2025)", place: "Orchard Park, NY", x: 50, y: 55, until: 2025 },
  { id: "phi", stadium: "PHI00", teams: ["PHI"], name: "Lincoln Financial Field", place: "Philadelphia, PA", x: 50, y: 45 },
  { id: "pit", stadium: "PIT00", teams: ["PIT"], name: "Acrisure Stadium", place: "Pittsburgh, PA", x: 50, y: 45 },
  { id: "sf", stadium: "SFO01", teams: ["SF"], name: "Levi’s Stadium", place: "Santa Clara, CA", x: 50, y: 56 },
  { id: "sea", stadium: "SEA00", teams: ["SEA"], name: "Lumen Field", place: "Seattle, WA", x: 50, y: 60 },
  { id: "tb", stadium: "TAM00", teams: ["TB"], name: "Raymond James Stadium", place: "Tampa, FL", x: 50, y: 42 },
];

export interface Photo {
  sm: string;
  lg: string;
  credit: Credit | null; // null only for a private file
}
const files = import.meta.glob<string>("../assets/venues/**/*.webp", { eager: true, query: "?url", import: "default" });
const at = (dir: string, id: string) => {
  const [sm, lg] = ["sm", "lg"].map((s) => files[`../assets/venues/${dir}${id}-${s}.webp`]);
  return sm && lg ? { sm, lg } : null;
};
export function photoOf(v: Venue | null | undefined): Photo | null {
  if (!HOME_FIELD || !v) return null;
  const credit = CREDITS[v.id] ?? null;
  const open = credit ? at("", v.id) : null;
  if (open) return { ...open, credit };
  const own = at("private/", v.id);
  return own ? { ...own, credit: null } : null;
}

const inSeason = (v: Venue, season: number) => season >= (v.since ?? 0) && season <= (v.until ?? 9999);
/** Where a team plays its home games that season. */
export function homeOf(team: string | null | undefined, season: number): Venue | null {
  const k = teamKey(team);
  return (k && VENUES.find((v) => v.teams.includes(k) && inSeason(v, season))) || null;
}
/** The building a game was resolved to. A place we have no picture of (London, Munich) is null, never the home team's. */
export function buildingOf(stadium: string | null | undefined, season: number): Venue | null {
  return (stadium && VENUES.find((v) => v.stadium === stadium && inSeason(v, season))) || null;
}

/** The places a manager can pick: only those with a photo, by city. */
export const choices = (): Venue[] => VENUES.filter((v) => photoOf(v)).sort((a, b) => a.place.localeCompare(b.place));
export const teamsOf = (v: Venue) => v.teams.map((t) => teamLabel(t)).join(" / ");
export function matches(v: Venue, q: string): boolean {
  const words = [v.name, v.also, v.place, teamsOf(v), ...v.teams].join(" ").toLowerCase();
  // from the start of a word: "lar" is the Rams, not Santa Clara
  return q.toLowerCase().split(/\s+/).every((w) => ` ${words}`.includes(` ${w}`));
}
/** A stored choice, if it still names a place with a photo. */
export const chosenVenue = (id: string | null): Venue | null => {
  const v = VENUES.find((x) => x.id === id);
  return v && photoOf(v) ? v : null;
};
