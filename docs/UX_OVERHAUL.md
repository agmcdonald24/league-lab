# UX-1, the site redesign: the contract

Owner brief: `ISAF-UX-Overhaul.md` + `ISAF-Redesign.html` (Andrew's uploads, 2026-12-27; not in the repository). The
prototype's roster selections, projections, coverage calls and counts are illustrative; none of them ship.

## The flag

`web/src/lib/ui.svelte.ts`. `?ui=next` turns the redesign on for that browser, `?ui=classic` turns it off; the choice is
remembered (`ll.ui`) and leaves the address at once. `NEXT_BY_DEFAULT` is the rollout and the rollback in one line.
Classic screens are not changed: new CSS is scoped to `<html data-ui="next">` (`web/src/next.css`), new screens live in
`routes/next/` and `components/next/` and load in their own chunks.

## Where things are

| Piece | File |
| --- | --- |
| Which routes have a new screen | `lib/next/pages.ts` (a route not listed keeps its classic screen in the new shell) |
| Five destinations, screens, search aliases | `lib/next/nav.ts` |
| The bar, the search | `components/next/NextBar.svelte`, `NextSearch.svelte` |
| Which Matchups view an address asks for | `lib/next/matchups.ts` (old addresses win over the new default) |
| Links | `trenchesHref` (`lib/trenches.ts`), `coverageHref` (`lib/coverage.ts`), `components/next/PanelLink.svelte` |
| Events | `lib/next/events.ts` (kinds and milliseconds, never names, leagues or typed text) |
| Shared pieces | `components/next/{Face,Icon,Sheet}.svelte`, the `nx-` classes |

## In the Trenches

`components/next/trenches/`: `TrenchesPanel` (address, week, roster, list) → `Report` (one offense in one game: `Field`,
what changed, `Exposure`, `Backfield`, `RunContext`), `SlateList` (beside the report from 62rem of the screen's own
width, else in a sheet), `ManSheet`. Pure parts in `lib/next/trenches.ts`; the arithmetic stays in `lib/trenches.ts`.

- **First report**: the address; else the last one picked for this league and week (sessionStorage); else a game still to
  play of a back of yours, one with a report change first; else the next kickoff. With every game final the same order runs
  over all of them. The choice is written into the address, so reload, a shared link and Back agree.
- **`tb`** marks the back a link was about. If he has no work in the window the backfield says so and marks nobody.
- **Filters** (`tq tmine tchg`) narrow the list only and rewrite the entry; a game, a week or a flip is a new entry. A flip
  clears a filter that would hide the other side, and says so.
- **Scenario**: one switch per questionable defender with snaps, in either group, only before kickoff; it dies with the matchup.
- **Uncertain spots**: last game's five as a loose "Recent snap leaders" group, with this week's status on each.
