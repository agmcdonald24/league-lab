// A type-ahead's keys (the combobox pattern: focus stays in the field, `aria-activedescendant` names the option): the
// top search and the trade calculator's two fields. The Film Room's field has its own (it takes free text as well).

/** The option the key moves to among `n` (arrows, wrapping); null: not a key that moves. */
export function comboMove(e: KeyboardEvent, active: number, n: number): number | null {
  if (!n) return null;
  if (e.key === "ArrowDown") return (active + 1) % n;
  if (e.key === "ArrowUp") return (active - 1 + n) % n;
  return null;
}

/** What a screen reader hears when the list changes (a role="status" line beside the field). */
export const countWords = (n: number, one = "player", many = "players") => (n === 0 ? `No ${many} found.` : `${n} ${n === 1 ? one : many} found.`);
