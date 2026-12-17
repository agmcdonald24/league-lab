# The ISAF redesign — captures (2026-12-16)

Dark mode, fixtures (League of Scrubs roster 2; the draft on the Test League), full page, 1 px per CSS pixel:
`*_desktop.png` at 1280 × 720, `*_phone.png` at 390 × 844 (iPhone 13 emulation). `before-*` is the branch before the
change; `after-*` the same route after it. Routes: `home` (public home), `myweek`, `waivers`, `trades` (Partners),
`calc-empty` (the calculator with no picks), `calc-result` (Kyren Williams for Christian McCaffrey, the fixture's
package), `calc-picker` (the roster picker open on "You get", the viewport only), `league`, `players` (Stats; the
fixture has no players answer for this league, so the error state), `draft`. Compare with the design review PDF:
pp. 1–2 (calculator), 8 (Partners), 3 (My Week), 4 (Waivers), 5 (Stats), 6 (Draft), 7 (League), 9 (Home), 11 (the
visual rules). Captured with `web/e2e-scratch/shots.spec.ts` (not checked in: a scratch harness for the sandbox's
Chromium).

**Second slice (the same day)**: the `after-*` captures were retaken once My Week (p. 3), the waiver claim cards
(p. 4) and League (p. 7, the standings view) were on the brief's patterns, so `after-myweek`, `after-waivers` and
`after-league` show the second slice; the other routes are unchanged from the first. `after-myweek` is the base
fixture (an answer recorded before the weekly actions existed, so the older "calls that matter" cards); the matchup
panel, the lineup header and the slot colours are the new ones.

**Third slice (the same day)**: `after-home`, `after-players` and `after-draft` retaken. The scratch harness serves no
board for the reference league and no players answer for League of Scrubs, so `after-home` shows the hero and the
tools without the list and `after-players` the error state; the specs' own captures show the rest: `after-home-live-*`
(from `e2e/in1`: the list, the matchups, the record) and `after-players-table-*` (from `e2e/im2`: Key stats on a
375 phone, the Full table at 1300).

**Fourth slice (the same day)**: `after-dynasty_*` (the player values view), `after-dynasty-rosters_*`,
`after-dynasty-picks_*`, `after-rookies_*`, `after-rookies-mine_*` and `after-dfs_*` (the harness has no DraftKings
projections fixture, so the projections column shows the fixture's refusal; the optional step and the file box are
the change). Captured with `web/e2e-scratch/shots4.spec.ts`.

**Fifth slice (the same day)**: `after-about_*` (the recorded `ref:half` answer with versions and the checked
section, from `web/fixtures/ir4`), `after-blog_*` and `after-post_*` (the recorded post from `web/fixtures/in1`),
`after-post-drawer_*` (a player opened from a synthetic post, the viewport), `after-account_*` (signed out, passkeys
and email on, opened from the watchlist so the back link reads "Watchlist") and `after-watchlist-out_*` (signed out,
League of Scrubs); `after-watchlist_*` is the signed-in list from `e2e/il5`'s own capture. Captured with
`web/e2e-scratch/shots5.spec.ts`. DFS is dropped from the redesign, so `after-dfs_*` is the last DFS capture.

**Sixth slice (2026-12-17)**: `after-leagues_*` (Sleeper, nothing typed), `after-leagues-found_*` (fixture_user's
three leagues), `after-leagues-mfl_*` (the MFL card from `web/fixtures/mfl`'s IE-2 recording, with the estimate
line and a pre-selected team), `after-context_*` (My Week; on the phone the bar's one league · team control) and
`after-context-open_phone` (the sheet open); `after-context_320.png` is My Week at 320 px. Captured with
`web/e2e-scratch/shots6.spec.ts`; no horizontal overflow at 320, 390 or 1280.
