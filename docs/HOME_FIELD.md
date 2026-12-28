# HF-1, Home Field: the contract

Owner brief: `ISAF-Home-Field.md` with a prototype (Andrew's upload, 2026-12-28; not in the repository). Its roster, scores
and game-to-stadium table are illustrative and did not ship. On the redesign only; the classic design is unchanged.

## Which photo goes where

| Surface | Whose stadium | File |
| --- | --- | --- |
| The player card and the player's page, behind his name, with or without film | his NFL team, that season | `components/card/PlayerTop.svelte` |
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

## Traps

- `BUF00` is two buildings: the schedules kept the id when the Bills moved in 2026. `lib/venues.ts` tells them apart by season
  (`since`, `until`), so every lookup takes one.
- `league_lab.stadiums` is standard library only: the API's environment has no `httpx`, so it must not import `ingest.weather`.
- The contrast test paints the photo white and measures what is left, so a lighter fade fails it whatever the photo is.

Rollback: `HOME_FIELD = false` in `lib/venues.ts` takes out every photo; the place line stays.
