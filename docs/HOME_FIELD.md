# HF-1, Home Field: the contract

Owner brief: `ISAF-Home-Field.md` with a prototype (Andrew's upload, 2026-12-28; not in the repository). Its roster, scores
and game-to-stadium table are illustrative and did not ship. On the redesign only; the classic design is unchanged.

## Which photo goes where

| Surface | Whose stadium | File |
| --- | --- | --- |
| Team's scoreboard | the one the manager picked for that league and team; nobody gets one by default | `components/next/team/{Scoreboard,StadiumPicker}.svelte` |
| Team's player preview (desktop) | the player's NFL team, that season | `components/next/team/Preview.svelte` |
| The card's 16:9 place, only when he has no film to show | the same | `components/next/PlayerPoster.svelte`, through `FilmLead`'s `none` |
| In the Trenches and WR vs CB, the header | the game's own place | `components/next/GameHead.svelte` |

A manager's pick is decoration: no player, game, projection or weather reads it. Rows, tables and lists have no photos.

## Photos and licences

- **A photo ships only with a credit.** Two files in `web/src/assets/venues/` (`<id>-sm.webp`, 480 px; `<id>-lg.webp`, up to
  1440 px) and one row in `lib/venueCredits.ts`, copied from the source page. `lib/venues.ts` shows neither without the other
  and `e2e/isaf-home-field` fails on a mismatch. The repository is public: committing a photo publishes it.
- The owner's 28 uploads are **not** in the repository: none came with a licence, one is marked "All Rights Reserved" (Icon
  Sportswire). A copy can sit in `web/src/assets/venues/private/`, ignored by git and by the image build, to look at locally.
- Credits are in the picker, under "Photo credits".
- A venue without a photo is left out of the picker; a player's or a game's header then keeps its plain dark panel.

## The matchup's venue

`league_lab_api/venues.py`, one lookup by game id, on `games[].venue` of `GET /api/matchups/trenches` and
`/api/matchups/board`: `{stadium_id, name, place}` or null. The name is `dim_game.stadium`, resolved by
`league_lab.stadiums.resolve_venue` (also the weather's): a per-game correction, then whichever stadium owns the name, today's
or an older one. An unknown name is null and the header has no place line. It is never guessed from the teams.

## Traps

- `BUF00` is two buildings: the schedules kept the id when the Bills moved in 2026. `lib/venues.ts` tells them apart by season
  (`since`, `until`), so every lookup takes one.
- `league_lab.stadiums` is standard library only: the API's environment has no `httpx`, so it must not import `ingest.weather`.
- The choice is `isaf:stadium:v1` in this browser (`{"<league>|<roster>": "<id>" | "plain"}`) and the account's `stadiums`
  preference when signed in. The brief's key had an account id in it; the web app is never told one.
- The contrast test paints the photo white and measures what is left, so a lighter fade fails it whatever the photo is.

Rollback: `HOME_FIELD = false` in `lib/venues.ts` takes out every photo and the picker; the place line stays.
