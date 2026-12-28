// HF-1: the home stadium a manager picked, per league and team. This browser keeps it (lib/prefs.ts); signed in, it goes to
// the account with the other preferences. It is decoration: nothing about a player, a game or a projection reads it.
import { accountPrefs } from "./prefs";

export const PLAIN = "plain";
const keyOf = (league: string, team: number) => `${league}|${team}`;
let picked = $state.raw<Record<string, string>>(accountPrefs.stadiums());

/** The stored id, "plain", or null when nobody chose. */
export const stadiumPick = (league: string, team: number | null): string | null => (team === null ? null : (picked[keyOf(league, team)] ?? null));
export function setStadium(league: string, team: number, id: string): void {
  picked = { ...picked, [keyOf(league, team)]: id }; // on screen even when nothing can be stored
  accountPrefs.setStadiums(picked);
}
/** After a sign-in brought the account's choices. */
export const rereadStadiums = () => (picked = accountPrefs.stadiums());
