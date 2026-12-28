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
