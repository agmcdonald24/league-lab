# UX-1, the site redesign: the contract

Owner brief: `ISAF-UX-Overhaul.md` + `ISAF-Redesign.html` (Andrew's uploads, 2026-12-27; not in the repository). The
prototype's roster selections, projections, coverage calls and counts are illustrative; none of them ship.

## The flag

`web/src/lib/ui.svelte.ts`. `?ui=next` turns the redesign on for that browser, `?ui=classic` turns it off; the choice is
remembered (`ll.ui2`) and leaves the address at once. `NEXT_BY_DEFAULT` is the rollout and the rollback in one line.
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

## WR vs CB and My players

`components/next/coverage/`, view-model in `lib/coverage.ts`. "Likely" only when the API's call is clear; two named corners
are "either", never a pick; a corner who is out is never named. Targets by side are regular-season located targets from
the start of last season (METRICS); no location is "none recorded", never 0%. A corner's rank is neutral, his absence comes above it,
and UH-2's missing defenders follow in the API's own words. "All WR" / "My WR" are filters; the receiver is in the address (`wr`).
An API without the new fields still renders: shares or nothing, initials, "on your team".

## Team

`routes/next/Team.svelte`, `lib/next/team.ts`. One score, one verdict (it never says to change a player whose game has started),
one list by group with Trenches on backs and WR vs CB on receivers. IR and Taxi appear only when someone is there. A
finished player shows his points from `win.points_in`; without them the row says so, it never shows 0.

## Players, Moves, League

The classic screens with `ui.next` branches: `LeagueHome`, `WaiverTop`, `PlayerBoard` + `WeekLines` (`lib/next/compareNext.ts`),
`next-pages.css`. With the flag on, a Compare link without `plot` opens by week; `bm` is the benchmark's group and is not in the
CSV or the PNG.

## Rollout

1. 2026-12-28: merged with the flag off; checked on the live site (the new API fields on the production database, 115 page and
   width checks, Back from WR vs CB).
2. 2026-12-28, the same day: **on for everyone** (`NEXT_BY_DEFAULT = true`), Andrew's decision: he is the only user. The iPhone, screen
   reader and five-manager checks below were not done first.
3. `?ui=classic`, or "Back to the classic design" in the bar's menu, keeps the old screens for one browser. Rollback for everyone:
   `NEXT_BY_DEFAULT = false`. Choices made while the flag was off (`ll.ui`) are not read; the key is now `ll.ui2`.
4. The classic screens are deleted in their own change (UX-1c, AGENTS rule 9). Until then their specs run on the classic design
   (`web/playwright.classic.ts`).

**Five-manager test** (not run). Five people from the two leagues, own phone, no help. From Team: (a) who is missing on the line your back
runs behind; (b) which corner your receiver probably sees and how sure we are; (c) back to where you started; (d) should you
change your lineup; (e) find a player who is not yours. Pass: 4 of 5 finish (a) to (c) in under a minute each and none reads
"Likely" as certain. Worth running before the site is shared more widely.

Not on the new Team: the season story, the season wrap and the dynasty value row (League → Recap and Dynasty values have them).
