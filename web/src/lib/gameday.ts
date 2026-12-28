// HF-3 (docs/HOME_FIELD.md § "The game's weather and light"): what a header shows of one game. The photo is the game's own
// building, so rain never falls on a stadium the game is not in. Only what the API sent is said or drawn.
import type { GameVenue } from "./api";
import { gameLight, STILL, type Atmosphere, type GameAir } from "./atmosphere";
import { buildingOf, photoOf, type Venue } from "./venues";

export interface GameDay {
  venue: Venue | null; // the photo behind the header: the game's building, else `home`, else none
  air: Atmosphere;
  words: string | null; // "Forecast: snow, 27°F, wind 14 mph"
  falling: boolean; // rain or snow keeps moving, so it needs its Pause
}

const ROOF = { fixed: "Under a roof", closed: "Roof closed", undecided: "Retractable roof" } as const;
const SKY = { Clear: "clear", Clouds: "cloudy", Rain: "rain", Snow: "snow", Fog: "fog" } as const;

export function airWords(a: GameAir | undefined): string | null {
  if (!a) return null;
  if (a.roof) return ROOF[a.roof];
  const wind = a.wind === undefined ? null : Math.round(a.wind);
  const parts = [a.sky && SKY[a.sky], a.temp_f !== undefined && `${Math.round(a.temp_f)}°F`, wind !== null && (wind < 3 ? "calm" : `wind\u00a0${wind}\u00a0mph`)].filter((x): x is string => !!x);
  if (!a.source || !parts.length) return null;
  return `${a.source === "forecast" ? "Forecast" : "At the game"}: ${parts.join(", ")}`;
}

/** How thick to draw it: a tenth of an inch of rain over the game is about steady; snow holds far less water. */
const amountOf = (a: GameAir) => (a.precip_in === undefined ? 1 : Math.min(1.6, 0.45 + a.precip_in * (a.sky === "Snow" ? 9 : 5)));

export function gameDay(place: GameVenue | null | undefined, season: number, kickoff: string | null | undefined, home: Venue | null = null): GameDay {
  const at = buildingOf(place?.stadium_id, season);
  const a = place?.air;
  const words = airWords(a);
  // no picture of that place (London), or the place is not known: his home field as it is, with nothing falling on it
  if (!at || !photoOf(at)) return { venue: photoOf(home) ? home : null, air: STILL, words, falling: false };
  const sky = (!a?.roof && a?.sky) || "Clear";
  return { venue: at, air: { light: gameLight(kickoff, a), sky, wind: a?.wind ?? 0, amount: a ? amountOf(a) : 1 }, words, falling: sky === "Rain" || sky === "Snow" };
}
