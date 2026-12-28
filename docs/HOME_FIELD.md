# HF-1, Home Field: the contract

Owner brief: `ISAF-Home-Field.md` with a prototype (Andrew's upload, 2026-12-28; not in the repository). Its roster, scores
and game-to-stadium table are illustrative and did not ship. On the redesign only; the classic design is unchanged.

## Which photo goes where

| Surface | Whose stadium | File |
| --- | --- | --- |
| The player card and the player's page, behind his name, with or without film | this week's game; without one, his NFL team, that season | `components/card/PlayerTop.svelte` |
| Team's player preview (desktop) | the same | `components/next/team/Preview.svelte` |
| In the Trenches and WR vs CB, the header | the game's own place | `components/next/GameHead.svelte` |

**Nobody chooses anything** (Andrew, 2026-12-28: "backgrounds for certain pages, especially when there's team related stuff, but
not a you set your own background kind of thing"). The brief's picker shipped for an hour and is gone (HF-1b). A fantasy team has no
NFL stadium, so Team's score panel has no photo. Rows, tables and lists have none either.

## Photos and licences

- **A photo ships only with a credit.** Two files in `web/src/assets/venues/` (`<id>-sm.webp`, 480 px; `<id>-lg.webp`, up to
  1440 px) and one row in `lib/venueCredits.ts`, copied from the source page. `lib/venues.ts` shows neither without the other
  and `e2e/isaf-home-field` fails on a mismatch. The repository is public: committing a photo publishes it.
- The owner's 28 uploads are **not** in the repository: none came with a licence, one is marked "All Rights Reserved" (Icon
  Sportswire). A copy can sit in `web/src/assets/venues/private/`, ignored by git and by the image build, to look at locally.
- Credits are at the foot of About, under "Stadium photo credits".
- Without a photo a game's header keeps its plain dark panel and a player's keeps his team's colour.

## The matchup's venue

`league_lab_api/venues.py`, one lookup by game id, on `games[].venue` of `GET /api/matchups/trenches` and
`/api/matchups/board`: `{stadium_id, name, place}` or null. The name is `dim_game.stadium`, resolved by
`league_lab.stadiums.resolve_venue` (also the weather's): a per-game correction, then whichever stadium owns the name, today's
or an older one. An unknown name is null and the header has no place line. It is never guessed from the teams.

## The game's weather and light

HF-3 (Andrew, 2026-12-28: "responsive to what the weather's going to be like in those games, so that when we look at the player,
the matchup, you can see. Same with the time of day"). From his kit `ISAF-Photo-Motion-Kit.zip`, wired to the site's own data.

- **A player's header shows the stadium he plays in that week**, home or away, so the weather is never drawn on a place the game is
  not in. No game known, a bye, or no photo of the place (London): his team's home field, with nothing drawn on it.
- **`venue.air`** (`venues._air`), on `games[].venue` and on the card's `game.venue`: coordinates always; `roof`
  (`fixed`, `closed`, `undecided`) when the weather does not reach the field, and then no weather at all; else `source`, `sky`, `temp_f`,
  `wind`, `precip_in`, `forecast_at`, each left out when it is not known. From `analytics.mart_game_weather`; `wx_code` tells clouds and fog.
- **Sky**: snow by the source's flag; rain from 0.01 in over the game's first three hours; then the WMO code (45, 48 fog; 3 and trace
  drizzle clouds; 0 to 2 clear). Rain or snow is thicker with more water and slants with the wind.
- **Light** is the sun's height at that stadium at kickoff (`gameLight`): over 5 degrees day, under -6 night, between them dusk.
- `lib/gameday.ts` decides, `lib/atmosphere.ts` draws (a canvas between the photo and the fade), `Conditions.svelte` and the card say it in words.
- Rain and snow have a Pause. Reduced motion: a still frame. Off screen or in a hidden tab: stopped.

## Traps

- The forecast is as old as the last nightly; it is not radar. A finished game keeps its forecast until the stadium's report (temperature
  and wind only) or, about five days later, the archive replaces it.
- A retractable roof nobody has announced counts as closed (89 % were, 2016 to 2025).
- The photos of CHI, DEN and WAS were taken at night: a day game there still looks like night.
- `BUF00` is two buildings: the schedules kept the id when the Bills moved in 2026. `lib/venues.ts` tells them apart by season
  (`since`, `until`), so every lookup takes one.
- `league_lab.stadiums` is standard library only: the API's environment has no `httpx`, so it must not import `ingest.weather`.
- The contrast test paints the photo white and measures what is left, so a lighter fade fails it whatever the photo is.

Rollback: `HOME_FIELD = false` in `lib/venues.ts` takes out every photo; the place line stays.
