# league-flows — findings (2026-12-26, live https://isuckatfantasy.io, HEAD d1f72c9)

Profiles: iPhone 15 (Playwright descriptor, Chromium) and desktop 1366x768.
Leagues used (the project's own): redraft `1389709692405551104` League of Scrubs (team 2, amcdonald24) and
superflex dynasty `1321941740235550720` Forever Unclean Dynasty (team 12). Sleeper state: week 16, both `post_season`.
Scrubs' final is week 16 (4 playoff teams from week 15); the dynasty's is week 17.
Evidence root: `/tmp/claude-0/s/658912988716/scratchpad/qa/league-flows/` (`crawl/<league>_<profile>/<page>.png|.txt`,
`crawl/.../api/*.json` = the API answers the page got, `raw/` = Sleeper API answers, `shots/`, `shots2/`).

---

### LF-01 A bad or foreign `league=` / `team=` in a link is saved as "my league / my team" before it is validated
- Severity: medium
- Category: bug
- Where: any league screen, both profiles (reproduced on iPhone 15; logic is shared)
- Repro (with a league already set up):
  1. Open `/team?league=1389709692405551104&team=99` → "isuckatfantasy cannot find this for your league on Sleeper".
     `localStorage["ll.team.1389709692405551104"]` is now `"99"`.
  2. Open bare `/`, `/team`, `/waivers`, `/league` → every one is rewritten to `…&team=99` and shows an error
     ("That team is not in this league. Pick your team above." / "cannot find this…"; API 404s).
  3. Open `/?league=999999999999999999&team=2` → `ll.league` becomes `999999999999999999`. Every later bare visit
     (`/`, `/team`, `/league`) opens that dead league ("Sleeper did not answer. Try again in a minute."), and the
     picker gains a permanent-looking "This league" option. Same with `league=<img src=x onerror=alert(1)>` (stored
     verbatim; it is NOT executed — text only).
  4. Same mechanism with a valid foreign team: opening a leaguemate's link `/team?league=…&team=4` silently makes
     Scrote Squad "My team" on this device (bare `/` then opens as Scrote Squad).
- Expected vs actual: a link should only be remembered once the league/team resolved (and arguably a shared link
  should not replace the device's own team at all). Actual: remembered unconditionally; one bad link breaks the home
  screen until the user finds the picker. While `team=99` the header still says "My team: Mike Tomlins Fantasy Team".
- Evidence: `t5.js`/`t6.js` output; `shots/after99_phone_home.txt`, `shots/afterbadlg_phone_home.txt`,
  `shots/afterbadlg_phone_picker.png`.
- Suspected source: `web/src/App.svelte:169-178` (the "remember the pick" effect: `prefs.setLeague(league)`,
  `prefs.setTeam(league, team)` with no check that the roster/league exists).
- Suggested fix direction: persist only after `/api/leagues/<id>/rosters` succeeded and contains the team; on a
  404/502 for the URL's league fall back to the previously stored one. Decide whether `team=` in a shared link
  should ever overwrite the stored team.
- Confidence: confirmed

### LF-02 Rest-of-season outlook says "the best free agent at RB projects as much" for locked starters (value shown 0)
- Severity: high (wrong number + wrong reason)
- Category: data
- Where: `/ros?league=1389709692405551104&team=2` (My roster), both profiles
- Repro: open the page on a day when some of your starters' games have started (today: James Cook, Jonah Coleman).
- Expected vs actual: Cook projects 16.7 and Coleman 12.5; the best free-agent RB in the same API is Audric Estime
  8.44 (`/api/ros?league=…&position=RB`, `/api/waivers` free_agents). Expected value ≈ +8.2 and ≈ +4.0. Actual:
  value `0`, "Starts for you in all 1 weeks left, but the best free agent at RB projects as much: he adds nothing
  over the waiver wire." Unlocked players are right (Washington +3.8 = 12.1 − 8.3 best FA WR, Williams +3.2,
  Concepcion +1.2), so it is the locked rows only (`lineup_points: 0.0`).
- Evidence: `crawl/scrubs_phone/ros.txt`, `crawl/scrubs_phone/api/ros__ros_…view=outlook_team=2.json`.
- Suspected source: `api/league_lab_api/ondemand.py:531-535` (`lineup_why`: any value < 0.05 gets the "best free
  agent projects as much" sentence) plus whatever zeroes a started game's lineup value upstream.
- Suggested fix direction: give a started/locked player his own wording ("his game has started") or keep his value;
  never claim a free agent matches him when none does.
- Confidence: confirmed (symptom); root cause likely

### LF-03 My Week prints raw markdown and names the wrong players in "Your Sleeper lineup has … there now"
- Severity: medium
- Category: bug
- Where: `/?league=1321941740235550720&team=12` (dynasty, week 16), both profiles, "Close call · SUPERFLEX" row
- Repro: open the page; read the line under "Rattler, Kittle, Willis or Likely at Superflex: check who starts first."
- Expected vs actual: shown literally: `→ Your Sleeper lineup has [Willis](/player/00-0038128) and
  [Likely](/player/00-0037838) there now.` (1) markdown link syntax is not rendered. (2) It is false: the Sleeper
  superflex slot holds Parker Washington (the same page says "≠ In Sleeper now: Washington"; Sleeper matchups
  week 16 roster 12 starters confirm); Willis is on the bench and Likely is at FLEX.
- Evidence: `crawl/dyn_desktop/myweek.png`, `crawl/dyn_phone/myweek.txt`, `raw/dm16.json`.
- Suspected source: `api/league_lab_api/myweek.py:2302-2314` (`outs` uses `p.get("link")` — markdown — and is the
  model's sit list, not the submitted slot's occupant); `web/src/components/week/WeekDecision.svelte:150,181`
  render `submitted_words` as plain text.
- Suggested fix direction: build the sentence from the submitted lineup's player in that slot, with plain names
  (or render through the markdown component used for `action`).
- Confidence: confirmed

### LF-04 Waivers / Trade Finder / Team count weeks 17–18 in a league whose final is week 16
- Severity: medium
- Category: content/inconsistency (data window)
- Where: `/waivers`, `/trades`, `/trade-calc`, `/team` analysis for `league=1389709692405551104&team=2`, both profiles
- Repro: open the pages in the league's championship week.
- Expected vs actual: Scrubs ends in week 16 (`/ros` correctly says "Week 16 … up to the league's final",
  `last_week: 16`). But: Waivers "Each card's total is its gain over the next 3 NFL weeks (16–18)", drop reasons
  quote "22 season points"; Trade Finder "weeks 16–18", "Your best move: the Justin Tucker claim gives +3.6 over
  weeks 16–18" (a kicker claim that Waivers and My Week do not recommend — they say Saints DEF +2.1 / Rattler +1.3),
  and "Jordan Love … Run Bijan Run's week-16 lineup would gain +0.0, yours lose 0.0 (net +4.3 lineup points over
  weeks 16–18)". All of that value is in weeks nobody in the league plays. `/api/team` `horizon_last_week: 18`.
- Note: `docs/METRICS.md:2716-2723` records the week-18 market window as a known, open PO call — so this is a
  documented decision, but in the final week it produces advice that is plainly wrong for the league.
- Evidence: `crawl/scrubs_phone/waivers.txt`, `trades.txt`, `api/waivers__…json` (`horizon_last_week: 18`).
- Suspected source: `dbt/models/marts/edge/mart_league_roster_horizon.sql:50`; `league_lab.trades.MARKET_SQL`.
- Suggested fix direction: cap the horizon at the league's `last_week` (already computed for `/ros`).
- Confidence: confirmed

### LF-05 A healthy bench player whose game has started is badged "OUT" on Team
- Severity: medium
- Category: ui/responsive (misleading status)
- Where: `/team?league=1389709692405551104&team=2`, both profiles
- Repro: open Team after a bench player's game kicked off (today: Jordan Love, GB).
- Expected vs actual: Love is Active with no injury (Sleeper `injury_status: null`; API `report_status: null`,
  `role: "unplayable"`, `reason: "game started (bench)"`, value 16.12). The row shows "Locked · bench", projection
  "—" and the badge "OUT", identical to Zach Charbonnet who really is Out (concussion).
- Evidence: `crawl/scrubs_phone/team_t.png`, `crawl/scrubs_desktop/team.png`,
  `crawl/scrubs_phone/api/team__team_…json`.
- Suspected source: `web/src/routes/Team.svelte` / `components/PlayerRow.svelte` mapping `role === "unplayable"` → "OUT".
- Suggested fix direction: badge "LOCKED" (or "PLAYED") when the reason is a started game; keep "OUT" for `availability.sits`.
- Confidence: confirmed

### LF-06 /leagues reopens on MyFantasyLeague after a Sleeper league was opened by its id or link
- Severity: medium
- Category: bug
- Where: `/leagues`, both profiles (reproduced iPhone 15, fresh browser)
- Repro: fresh browser → `/leagues` → leave Sleeper selected → paste `1389709692405551104` → Find my leagues → pick
  a team → go back to `/leagues`.
- Expected vs actual: expected the Sleeper box. Actual: the MyFantasyLeague platform is selected ("FIND YOUR
  MYFANTASYLEAGUE LEAGUE", "What isuckatfantasy reads from MFL leagues") above the saved "League of Scrubs Sleeper".
- Evidence: `shots/leagues_bylink1_phone.png|.txt`, `state_bylink_phone.json` (`ll.mflLeagues` holds the Sleeper league).
- Suspected source: `web/src/routes/Leagues.svelte:153-155` — default is `"mfl"` when `prefs.mflLeagues().length`
  and no username list, but since II-5 Sleeper/ESPN leagues opened by link are stored in `ll.mflLeagues` too; the
  platform is only written to `ll.platform` when the user clicks a platform chip.
- Suggested fix direction: derive the default from the saved leagues' key prefix (or the current league), or save
  the platform on a successful find.
- Confidence: confirmed

### LF-07 A league id that does not exist is reported as "Sleeper did not answer. Try again in a minute." (HTTP 502)
- Severity: medium
- Category: bug
- Where: `/leagues` (Sleeper box) and any deep link `/?league=<id>`; both profiles
- Repro: `curl -s -w '%{http_code}' 'https://isuckatfantasy.io/api/leagues?sleeper=999999999999999999'` → 502
  `{"error":"Sleeper did not answer",…,"code":"provider_down"}`. Sleeper itself answers at once:
  `curl https://api.sleeper.app/v1/league/999999999999999999` → 404 `null`.
- Expected vs actual: expected the existing "Sleeper has no league with that id. Check the link…" message (shown
  for a non-numeric id) and a 404. Actual: a "provider down" error with a "Try again" button that can never work;
  also `/api/my-week`, `/api/team`, `/api/league`, `/api/leagues/<id>/rosters` all 502.
- Evidence: `t2_phone.log`, `shots/bad_league_phone.txt`.
- Suspected source: the Sleeper client's handling of a 404/`null` league → `main.py:119-120` provider_down handler.
- Suggested fix direction: treat Sleeper's 404/`null` for `/league/<id>` as "no such league" (404, code like `sleeper_league_not_found`).
- Confidence: confirmed

### LF-08 "points in [object Object] scoring" on the player page's film stat line
- Severity: low
- Category: bug
- Where: `/player/00-0037248?league=…` (any player with film; also the Film room), both profiles
- Repro: open the page, scroll to "ISAF DATA · WEEK 15 VS CHI" under the film.
- Expected vs actual: "…points in League of Scrubs scoring." Actual: "Season average over 15 games (this one
  included), 2026; points in [object Object] scoring."
- Evidence: `shots2/player_cook_S_phone.txt` line 391; API
  `/api/player/00-0037248/film/line?game_id=2026_15_CHI_BUF&league=…` returns
  `"scoring": {"league": "…", "name": "League of Scrubs", "reference": false}`.
- Suspected source: `web/src/components/film/FilmGameLine.svelte:62,96-97` (`line?.scoring` interpolated as a string);
  `api/league_lab_api/film_line.py:204` returns an object.
- Suggested fix direction: use `line.scoring.name` (and fix the TS type).
- Confidence: confirmed

### LF-09 A rostered player with no gsis mapping (K Trey Smack) is half-supported everywhere
- Severity: medium
- Category: data
- Where: Scrubs team 2: `/`, `/team`, `/ros`, League win odds; both profiles
- Repro: open the pages; Smack is the starting kicker (Sleeper id 13545, team GB, played Friday, 8.0 points).
- Expected vs actual: (a) Team shows no NFL team badge (`team: null`; Sleeper says GB). (b) My Week / League say
  "2 of your 10 have played" though 3 have (`n_started: 3`, `n_played: 2`); the live expected score 97.35 uses his
  7.16 projection instead of his 8.0 actual. (c) He is missing from the `/ros` My-roster list (14 of 15 players).
  (d) His name is not a link (no card).
- Evidence: `crawl/scrubs_phone/api/team__team_…json` (`gsis_id: null`), `myweek__my-week_…json` (`win`),
  `crawl/scrubs_phone/ros.txt`, `raw/m16b.json`.
- Suspected source: `analytics.player_id_map` has no row for sleeper 13545; live scoring keyed on gsis in `myweek.py`.
- Suggested fix direction: map the rookie kicker; fall back to Sleeper's `team` and `players_points` by sleeper id for unmapped players.
- Confidence: confirmed

### LF-10 Season Recap "MVP power rankings" credits a traded player's whole season to his former team
- Severity: low
- Category: data
- Where: `/recap?league=1389709692405551104&team=2`, both profiles
- Repro: read "MVP POWER RANKINGS" vs "EACH TEAM'S MVP".
- Expected vs actual: "7 · Christian McCaffrey · All Blue Tent Team · 257.2", but McCaffrey was traded to
  GoodGameBuddy in week 11. From Sleeper matchups weeks 1–14: 193.0 for All Blue Tent Team + 64.2 for GoodGameBuddy
  = 257.2. The team list right below says "All Blue Tent Team: Christian McCaffrey 193.0". The top list should
  either split by team or name his current team.
- Evidence: `crawl/scrubs_phone/recap.txt`, `api/recap__recap_…json` (`mvp.top[6]`, `mvp.rows[8]`), `raw/m*_1389709692405551104.json`.
- Suspected source: `api/league_lab_api/recap.py` (mvp.top team attribution).
- Suggested fix direction: label with the team he scored most for and say "(two teams)", or rank team-stints.
- Confidence: confirmed

### LF-11 /ros shows the raw browser error "Failed to fetch" when the request fails; other screens lack "Try again"
- Severity: low
- Category: bug
- Where: `/ros`, both profiles (request aborted with Playwright `route.abort`)
- Expected vs actual: other screens say "Cannot reach isuckatfantasy right now. Check your connection, then try
  again." `/ros` shows a red box "Failed to fetch" and two uncaught `TypeError: Failed to fetch` page errors. Also
  only My Week, Recap and Dynasty offer a "Try again" button; Team, League, Waivers, Trades, Ros show text only.
- Evidence: `shots2/err_tile.png`, `shots2/err_abort_ros_phone.png`.
- Suspected source: `web/src/routes/Ros.svelte:~113-118` (falls through to `e.message`); should use `lib/remote.svelte.ts`.
- Confidence: confirmed

### LF-12 Slot labels disagree between the lineup table and the news / call text on My Week
- Severity: low
- Category: content/inconsistency
- Where: `/?league=1389709692405551104&team=2`, both profiles
- Expected vs actual: the Suggested-starters table (shown in Sleeper's slot order when "Matches your Sleeper
  lineup") has Concepcion at WR1 and P. Washington at FLEX1; the news line says Concepcion "Starts at FLEX1 in your
  best lineup this week" and the review call is "FLEX1: start KC Concepcion over Raheim Sanders".
- Evidence: `crawl/scrubs_phone/myweek_t.png`, `api/myweek__my-week_…json` (`lineup_full[6]` vs `recommended.rows[3]`).
- Suggested fix direction: use one slot assignment (the displayed one) for `why_here` and the call titles.
- Confidence: confirmed

### LF-13 No way to remove a remembered league; "Not you?" leaves the forgotten user's league and team active
- Severity: low
- Category: bug / product gap
- Where: `/leagues`, picker; both profiles
- Expected vs actual: a league opened by id/link is stored in `ll.mflLeagues` and listed forever — there is no
  remove control in `/leagues` or the picker (`prefs` has no delete for it). "Not you?" clears `ll.user` /
  `ll.userLeagues` only; `/` still opens "Mike Tomlins Fantasy Team" in League of Scrubs afterwards (by the code
  comment in `web/src/lib/prefs.ts:89` this is intended — flag for a product decision on shared devices).
- Evidence: `t9.js` output, `shots/notme_phone.txt`, `web/src/routes/Leagues.svelte:860-877`.
- Confidence: confirmed

### LF-14 Playoff weeks: no bracket, no labels, and week-15 playoff results appear nowhere
- Severity: low
- Category: content/inconsistency
- Where: `/league` (all views), `/recap`; both leagues, both profiles
- Expected vs actual: My Week labels the user's own game correctly ("WEEK 16 · CONSOLATION", "5TH-PLACE GAME" —
  both match Sleeper's brackets). But League → Matchups lists week 16's games with no label (the championship
  Scrote Squad vs LOCK IN CHAT looks like any other game), teams with no game (rosters 1 and 8) are simply absent,
  Standings/"14 weeks played"/insights stop at week 14, and Recap says "15 weeks scored, the regular season is done.
  Scrote Squad leads at 10–4" without the semifinal results or who is in the final.
- Evidence: `crawl/scrubs_phone/league_matchups.txt`, `recap.txt`, `raw/winners_bracket_*.json`.
- Confidence: confirmed (as a gap; may be planned work)

### LF-15 Small copy / consistency items
- Severity: low
- Category: content/inconsistency
- Items (all confirmed on the live pages):
  - Picker option "Other leagues (Sleeper or MFL)…" while ESPN is offered (`components/nav/LeagueSwitcher.svelte`).
  - `/leagues` headline "…on Sleeper, MyFantasyLeague, ESPN or Yahoo" while Yahoo is "coming soon" and its note says
    "Sleeper and MyFantasyLeague leagues work today" (omits ESPN).
  - Same player named "James Cook" (Team, My Week, card) and "James Cook III" (League → 2026 draft, Recap trades).
  - Compare start/sit prints the same sentence twice in a row ("This week, the next 4 weeks and the rest of the
    season … are forecasts…") — `shots2/compare_ss_S_phone.txt`.
  - All-available waivers list shows a week-16 projection for free agents whose game is already over (Bo Nix 20.1
    "WK 16", top of the list, DEN played Friday) with no "played/locked" mark.
  - Phone, League → Power rankings: the table's right columns (record · points for, against, schedule left) are cut
    off at the card edge with no scroll hint (`crawl/t_ph1.png`, second panel).

## Unverified leads
- Dynasty → Pick prices lists "2026 Pick 1.01 … 1.08" on 25 Dec 2026, months after the league's 2026 rookie draft
  (Sleeper draft status `complete`). Could be how DynastyProcess labels its file; not checked upstream.
- Team/Recap "MVP" and "Best pickup" count points scored while rostered (bench included: Mahomes 193.0 through
  week 14, of which only 109.9 as a starter) and use different windows (MVP ≤ week 14, pickups ≤ week 15). May be
  intended; the labels do not say so.
- `GET /api/leagues` (no auth) lists the owner's two leagues to every visitor ("house leagues"), and after
  "Not you?" the picker offers them. Looks intended (reference leagues) but is worth a privacy look.
- Trade calculator deep link with gsis ids (`give=00-…`) shows the raw id "(not on this roster)" and a 400 from
  `/api/trades/evaluate`; the documented link format uses Sleeper ids, so probably my input, not a bug.
- Waiver claim time "Wednesday 3:00 AM ET" (30 Dec) is after Scrubs' final; harmless but pointless in the last week.

## Covered and found clean
- 24 league screens × 2 leagues × 2 profiles (My Week, Team, Waivers ×3 views, Trades, Trade calc, League ×7 views,
  Ros, Draft, Recap League + mine, Dynasty ×3 views, Rookies, Watchlist, Compare): no JS errors, no failed API
  calls, no page-level horizontal overflow, no "undefined"/"NaN"/"null" text (only LF-08's "[object Object]").
- Against raw Sleeper (Scrubs team 2, dynasty team 12): record, standing, every team's W-L and points for/against,
  points-for ranks, all-play 69–57, schedule luck 7.67 expected wins, opponent and bracket label for week 16, the
  submitted lineup and locked players, acquisitions, hindsight replay (weeks 8 and 10 scores and swap gains),
  dynasty pick ownership (2027 3rd in/out), taxi 1 of 3, trade deadlines (week 11 / 14), live expected score maths.
- Cross-page consistency: projections identical on My Week, Team, Waivers, Ros, League rosters/power, Compare and
  the player card (e.g. Cook 16.7, Douglas 7.8, Sanders 6.3; lineup 108.2; 97 v 116, 32%).
- State: league and team survive reload, bare URLs, Back; phone picker (one control, league + team) switches league
  and team in place without adding history steps; `view=bogus` falls back to Standings.
- /leagues input handling: empty/whitespace (button disabled), unknown username, illegal characters (HTML shown as
  text, not executed), Sleeper links (sleeper.com and sleeper.app) and bare id, case/space-insensitive username,
  ESPN garbage/negative/huge/unknown id and full URL, MFL name search / id / link / private id, Yahoo "coming soon".
- Error states for 502 / 503 / offline / slow (skeletons) on My Week, Team, League, Waivers, Trades, Recap, Dynasty.
- Watchlist signed out (sign-in prompt only; nothing written).
- Not covered: desktop run of the picker/back-button script (same code path, phone only), Pixel 7, ESPN/Yahoo
  beyond the credential wall, week-boundary rollover itself (only the mid-week-16 state was observable).
