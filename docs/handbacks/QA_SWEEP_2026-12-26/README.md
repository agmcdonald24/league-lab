# QA sweep of the live site — 2026-12-26

Target: https://isuckatfantasy.io at `d1f72c9` (week 16, playoffs in progress). Nine agents, read-only: nothing in the
repository or on production was changed. This file is the triage index; the full entries (repro, expected vs actual,
evidence, suspected source, fix direction, confidence) are in the per-area files beside it. IDs are stable:
`PH` phones.md · `TD` tablet-desktop.md · `LF` league-flows.md · `D` data.md · `SL` seo-links.md · `A11Y` a11y.md ·
`PF` prospects-film.md · `PR` player-research.md. Security findings (`SEC`, seven, all low) are deliberately not in
this public repository; the owner has them.

136 raw entries, roughly 105–110 distinct once the same defect seen by several agents is merged. No critical. Each
file ends with "Unverified leads" and "Covered and found clean" — read the second before re-testing anything.

## Limits of this sweep

* Chromium only (no Safari/WebKit, no Firefox), emulated devices, no real screen reader.
* Phones: iPhone SE, 15 Pro, 15 Pro Max landscape, Pixel 7, a 320–430 px ladder. Tablets: iPad Mini, iPad Pro 11
  landscape, Galaxy Tab S4. Desktop: 1023/1024/1025, 1366, 1920, 2560.
* No signed-in (passkey) screens, no ESPN/Yahoo past the credential wall, no real film playback (YouTube is blocked in
  the sandbox), no database access (API and pages only), `www.` and the Render host unreachable.
* Screenshots and raw captures lived in the session's scratch directory and are gone; every entry carries its repro.
* Three entries were re-checked by the coordinating session (WP1 source, WP2 source, WP3 live + source). The rest
  are as reported by one agent each, marked confirmed/likely in their entries. Re-reproduce before fixing.

## Work packages, in suggested order

### WP1 — Public deep links hit the "Open your league" wall (HIGH) · PH-01 TD-01 SL-01 SL-02 SL-04 PR-06 PF-14 A11Y-11
A first-time visitor (or a crawler running JS) opening `/player/<id>` (595 sitemap URLs), `/players`, `/trade-calc`,
`/about`, `/compare`, `/trends`, `/receivers` gets the setup form; the server HTML for the same URL has the content.
`openDoor` / `PUBLIC_DOORS` in `web/src/App.svelte:113-114` (and :155-166, :297) let only home, blog, public, dynasty,
rookies, prospects, film through; rankings and matchups already fall back to the reference league.
Same area: unknown URLs render the setup screen titled "My Week" instead of "not found" (PH-07 TD-06 SL-10), and
`/player/<anything>` is a soft 404 (SL-03).

### WP2 — "points in [object Object] scoring" under every film box score (MEDIUM, one-line fix) · PH-02 TD-02 SL-06 PR-04 PF-02 LF-08
`web/src/components/film/FilmGameLine.svelte:62,96-97` prints `line.scoring` (an object from `film_line.py:145-163,204`).
Once fixed, the no-league reference scoring would read "League of Scrubs" (PF-02, PH-12): fix the label too.

### WP3 — Prospect board touchdowns undercounted, QB passing TDs included (HIGH, data) · D1 PF-01 PH-13, then D7
Mestemaker: "3,960 pass yds, 5 TD" on the board and the indexed page; his game log says 34. J. Smith 8 vs 20,
Becker 0 vs 15. Points, PPG and production rank are built on these. `src/league_lab/prospects.py:153-155` credits a TD
only when `touchdown_player_id` equals the rusher/receiver/completion id. HANDOFF lists receiving TDs as a known trap
("show box-score totals"); passing TDs are not covered and the board does not show box-score totals. D7: a prospect
with no stat lines reads "0 carries, 0 yds, 0 TD in 0 games" (rule 5).

### WP4 — Trends "Difference" contradicts Expected/Actual (HIGH, data) · PR-01, then PR-02 PR-05 D6 D10 D12/PR-10 D11
Rucci: Exp 3.5, Act 1.8, "+3.7 above expected"; 122 of 469 rows off by > 0.3, 16 with the wrong sign. ppg, xppg and
gap use three game sets (`mart_league_player_season.sql:48`, `Trends.svelte`) — rule 4. Same family: PTS/G summing
points from games not counted (PR-02, `stats.py:1305-1313`); "over 15 games" with 14 values (PR-05); `/api/receivers`
target share with team targets from games he missed (D6, `research.py:1254-1262`); rushing-points share outside
0–100% (D12, PR-10).

### WP5 — Rest-of-season numbers · LF-02 (HIGH) D3 D5/PR-13 · owner decision: D4 LF-04
`/ros` My roster shows locked starters at value 0 with "the best free agent at RB projects as much" (Cook 16.7 vs
8.4); wording `ondemand.py:531-535`, upstream cause not traced. A player ruled Out still counts the week as a game
(D3). One card shows two ROS windows and ranks (D5, PR-13). **Needs the owner, not a fix**: totals include a week-16
game already final (D4) and weeks 17–18 for a league whose final is week 16 (LF-04; METRICS.md:2716-2723 records the
window as an open decision).

### WP6 — League-connected screens · LF-01 LF-03 LF-05 LF-06 LF-07 LF-09 PF-09, lows LF-10..LF-15
A `league=`/`team=` in any URL is saved as "mine" before validation (`App.svelte:169-178`): one bad link breaks later
bare visits, a leaguemate's link replaces your team (LF-01). My Week prints raw markdown and the wrong players in
"Your Sleeper lineup has…" (LF-03, `myweek.py:2302-2314`, `WeekDecision.svelte:150`). Bench player whose game started
badged OUT (LF-05). `/leagues` reopens on MFL after a Sleeper open (LF-06, `Leagues.svelte:153-155`). Nonexistent
league id → 502 "Sleeper did not answer" (LF-07); unknown `ref:` league → 500 (PF-09). Unmapped kicker half-supported
(LF-09).

### WP7 — Dynasty and rookies · PH-04/TD-03/PF-03/SL-14 PH-05/TD-05 D9 PF-07 PF-08 D8/PF-06
`/dynasty/rookie-rankings` server-renders the 2027 class (title, canonical), the app then shows 2026
(`router.svelte.ts:106-107` vs `dynasty_pages.py:12`). Position labels are `Math.round` of an average rank, so two
"WR2" and no WR1 (`Dynasty.svelte:145`). Sixty slotted "2026 Pick x.xx" values after the 2026 draft (D9, likely;
upstream not reachable). "103 of the 146 are free agents" beside "10 rostered" (PF-07). 2026 NFL class includes
players still in college (PF-08). One prospect listed twice (D8, PF-06).

### WP8 — Status and identity · D2 D15 D14/TD-11/PR-14 D10 LF-10
Free agents' cards show a team and an upcoming game (Rodgers "QB · PIT", Tagovailoa "QB · ATL"; check
`player_team_history.roster_status`). Week rankings include IR/inactive players. Rams are LA in some endpoints and LAR
in others. Stale team on Trends and in Recap MVP for traded players.

### WP9 — Responsive · PH-03/A11Y-02 PH-06 PH-08 PH-09 PH-10 PH-11 TD-04 TD-07 TD-12 SL-16
Phone header: scoring picker blank at ≤ 375 px, and at 320 px "Open your league" covers the search button
(`ScoringPicker.svelte:40-58`). Receiver role cards break surnames. Public stat tables show no stats in the first
phone screen and have no sticky name column. Matchups selects collapse at 768 px (`matchups/Board.svelte:131-153`).
No print stylesheet. No page-level horizontal overflow anywhere else (63 routes × 5 phones, 26 routes × 9 wider).

### WP10 — Accessibility · A11Y-01 (HIGH) A11Y-03 A11Y-04 A11Y-05 A11Y-07, lows A11Y-06..A11Y-18
Phone player pane is not modal: focus goes behind it (`PlayerPane.svelte:473`). Trends row pick is mouse-only
(`PlayerRow.svelte:50`). "More" menu and type-aheads lack keyboard/ARIA behaviour (`TopBar.svelte:323-437`). Light
theme contrast failures (`lib/research.ts:76-78`, `app.css:110,120`).

### WP11 — SEO and platform · SL-05 SL-07 SL-12, lows SL-08 SL-09 SL-11 SL-13 SL-15 SL-17..SL-20
Two `<h1>` and two breadcrumbs on every prospect page (`prospect_pages.py:327,467`). Every HEAD request answers 405.
Blog, `/blog` and `/rankings` have no content in raw HTML. `/dfs` still in the sitemap and on the home. 1.7 MB
`/api/prospects` per screen. Service worker caches every navigation under "/" (source only, not reproduced).

### WP12 — Research and film odds and ends · PR-03 PR-08 PR-09 PR-11 PR-12 PR-15 PF-04 PF-05 PF-10..PF-18 D13
Stats "Compare players" link drops players 3–4 and omits `mode` (`Players.svelte:689`). Past seasons labelled with a
transfer's current school (PF-04); "2000 Career Rushing YDs" read as a 2000 season (PF-05). Headshot TypeError on
opening a prospect (PF-13, TD-13). Press conferences published as game film (PF-12).

### WP13 — Copy · TD-09 TD-10 TD-14 TD-15/PF-15 PH-12/PR-07/TD-08 LF-15 PF-16 SL-20
"Values are for in a…", "points in through week 16", "this league scoring" with no league, leftover "League Lab" and
`METRICS.md` in reader-facing text, internal wording on empty prospect classes.
