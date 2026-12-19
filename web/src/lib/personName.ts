// Column labels for a handful of players shown side by side (Compare's tables). The narrow header wants the surname,
// but a last-token split turns "Harrison Wallace III" into "III" and "Amon-Ra St. Brown" into "Brown". The surname
// here is theme.ts's splitName (suffixes and particles kept whole: "Wallace III", "Thomas Jr.", "St. Brown",
// "Van Lanen"); two players of the list with the same surname get a first name grown until they differ ("Jam.
// Williams" / "Jav. Williams": the rule of names.svelte.ts's shortName, kept here because that module holds Svelte
// state and cannot be imported by the plain-Node unit checks in e2e/). Neither shared helper changes.
import { splitName } from "./theme";

/** The surname with its suffix or particle kept ("Harrison Wallace III" → "Wallace III"); a one-word name as is. */
export function surname(name: string | null | undefined): string {
  const n = (name ?? "").trim();
  if (!n) return "";
  return splitName(n)[1] || n;
}

/** One label per name, in the same order: the surname, unless another name in the list has the same surname — then
 * the shortest first-name prefix that tells them apart ("Jam. Williams"), or the full name when even that cannot. */
export function columnLabels(names: readonly (string | null | undefined)[]): string[] {
  const sur = names.map((n) => surname(n));
  return names.map((n, i) => {
    if (!n || !n.trim()) return "";
    const clash = sur.some((s, j) => j !== i && s && s.toLowerCase() === sur[i].toLowerCase());
    if (!clash) return sur[i];
    const [first, last] = splitName(n.trim());
    if (!first) return n.trim();
    const rivals = names
      .filter((o, j) => j !== i && !!o && surname(o).toLowerCase() === sur[i].toLowerCase())
      .map((o) => splitName((o ?? "").trim())[0].toLowerCase());
    for (let k = 1; k < first.length; k++) {
      const head = first.slice(0, k).toLowerCase();
      if (!rivals.some((r) => r.startsWith(head))) return `${first.slice(0, k)}. ${last}`;
    }
    return n.trim(); // the same first name too ("Mike Williams" twice): the whole name; the colour and order tell them apart
  });
}
