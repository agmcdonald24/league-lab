# Film Room — DY-8b (NFL film) and the Film Room screen

Status: built on a branch, fixture-tested (2026-12-18); not yet run against YouTube or deployed. Additions beyond this contract made while building: coverage values `every_pass`, `passes_and_runs`, `every_snap`, `dropbacks_and_runs`; inbox `state` adds `reviewed`; `film.playable_video` (the shared publish rule; treats US region blocks as unplayable); FilmItem `checked`; `GET /api/film` returns `filters`. The owner's brief ("ISAF Film Room · build brief for the coding agent") and setup
guide are uploads, not in the repository. This file is the contract the pieces are built against. DY-8's first slice
(college prospects) is described in `docs/HOSTING.md` § "The film library" and `scripts/hosted_film.sql`.

**Automation (2026-12-18, the owner's decision; supersedes "nothing publishes without an editor").** The scan approves
unambiguous matches itself as reviewer `auto` (`league_lab.film.auto_decision`; HOSTING § "DY-8b" lists the rules),
adds the channels of `config/film/sources.json`, backfills new sources to the start of their seasons, hydrates the
seeds and searches for missing film. Ambiguous matches stay pending. Kill switch: `LEAGUE_LAB_FILM_AUTO=0` (or
`--no-auto`). Undo: `decision = 'rejected'` (or `hidden` / `channel_hidden`) in `film.inbox`; a human decision is never
changed by a scan, and rejected rows outlive the cache. Identity still resolves only to a target's own key (board key or
gsis_id): a title never creates a player (AGENTS.md rule 3). No football fact or statistic is ever derived from YouTube
metadata. Production counts: `scripts/film_report.py` (the **film ingest** workflow's summary).

## Pieces and who owns which files

| Piece | Files |
| --- | --- |
| Provider check (manual Actions job) and pilot import | `scripts/film_check.py`, `config/film/pilot_samples.json`, `.github/workflows/film_check.yml`, `tests/test_film_check.py` |
| Schema, rules, scanner | `scripts/hosted_film.sql`, `src/league_lab/film.py`, `scripts/film_scan.py`, `tests/test_dy8_film.py` (+ new `tests/test_dy8b_*.py`), the film section of `scripts/sync_to_hosted.sh` |
| API | `api/league_lab_api/film_api.py` (new), `api/league_lab_api/film_items.py` (new, shared item builder), `api/league_lab_api/prospects.py`, `api/league_lab_api/player.py` (game id on game rows), `api/league_lab_api/main.py` (router), `api/league_lab_api/public/spa.py` (`/film`), `api/tests/` |
| Web | `web/src/**` |

## Schema additions (all additive and replayable; `film` is never dropped by the sync)

* `film.review`: `proposed_gsis_id text` (immutable, like `proposed_athlete_id`), `week int`, `team text` (the
  player's team at game time), `game_date date`, `hint_week int`, `hint_game_id text`, `hint_team text`,
  `hint_opponent text`. Unique index `(video_id, proposed_gsis_id) where proposed_gsis_id is not null`. An approved
  NFL row with `scope = 'game'` must carry `game_id`, `season` and `week`.
* `film.video_source (video_id, source_id, first_seen_at)`: every source an upload was found on. The uploader is
  always `video_cache.channel_id` (from `videos.list`), never the playlist owner.
* `film.nfl_target (gsis_id pk, aliases text[], added_at)`: the keyed NFL watch list.
* `film.nfl_player (gsis_id pk, name, position, team, updated_at)`: a private copy of identity written by the scan from
  `analytics` so no film view depends on the nightly-rebuilt `analytics` schema.
* `film.suppress (kind 'video'|'channel', ref, reason, created_at, reviewer)`: the removal path. A suppressed video or
  channel disappears from every public view at once. Separate from `film.source.enabled` (stop scanning).
  `scripts/hosted_film.sql` carries the owner's list of low-quality channels, re-applied by every sync.
* Coverage values gain `passes_and_runs` (and `every_pass` if needed). "Every snap" and "every pass attempt" are no
  longer `every_dropback`.

## Public projections (the only `film` relations `league_lab_app` may SELECT)

Every one: decision approved; cache row present, `available`, `privacy = 'public'` (unlisted is omitted by default),
`upload_status` processed, not expired; neither the video nor its channel in `film.suppress`.

* `film.published_prospect` — existing columns kept, plus `week`, `game_id` in markers.
* `film.published_nfl` — `gsis_id, name, position, team, season, phase, week, game_id, game_date, opponent, review_id,
  video_id, scope, coverage, coverage_verified, featured_priority, title, channel_title, channel_id, published_at,
  duration_s, embed, markers` (markers: `[{start_s, label, game_id}]`).
* `film.published_pin` — `class_year, athlete_id, video_id, title, channel_title, channel_id, published_at,
  duration_s, embed`: a board pin that the scan hydrated and that passes the same rules.

## API (read Postgres only; no YouTube call on user traffic)

A **FilmItem** (one shape on every surface; the existing prospect fields are kept):

```
video_id, kind ('film'|'pin'), section ('highlights'|'game'|'season'),
title, channel, channel_id, channel_url ("https://www.youtube.com/channel/{channel_id}" or null),
published, length, duration_s,
level ('college'|'nfl'), player {gsis_id|null, class_year|null, athlete_id|null, name, position, team|school},
season, phase, week, game_id, game_date, opponent, team,
scope, coverage, coverage_words, verified,
embed (bool), embed_url ("https://www.youtube-nocookie.com/embed/{id}" or null when not embeddable),
watch_url ("https://www.youtube.com/watch?v={id}"),
markers [{start_s, label, at, game_id, watch_url (with &t={s}s)}]
```

* `GET /api/film?level=nfl|college&season=&week=&position=&player=&q=&type=highlights|game|season&channel=&page=&per_page=`
  (per_page ≤ 50) → `{available, level, items, total, page, per_page, facets {seasons, weeks, positions, channels
  [{channel_id, channel}]}, latest {season, week} | null, words}`.
* `GET /api/player/{gsis_id}/film?season=` → `{available, gsis_id, season, seasons, items, games {game_id:
  [video_id]}, college {class_year, athlete_id, path} | null, words}`. `college` only through an unambiguous
  confirmed `prospects.board.sleeper_id` ↔ `analytics.player_id_map` mapping.
* `GET /api/prospects/{class_year}/{athlete_id}/film` — unchanged contract; items become FilmItems (additive), and a
  pin's credit comes from `film.published_pin`. An unchecked pin is link-only (`embed: false`), never assumed
  embeddable. Board counts, the With-film filter and the profile agree.
* The NFL games response used by `GameLog` gains `game_id` on each row (additive).

## Display rules

Native `youtube-nocookie` iframe, one per screen, keyed so a change of video adds no history step;
`referrerpolicy="strict-origin-when-cross-origin"`, title, fullscreen; no autoplay, no overlay. Under every placement:
the original title, **Uploaded by [channel] on YouTube** (linked to the channel), **Watch on YouTube ↗**. A
non-embeddable item shows the credit and the link only. ISAF stats sit apart, labelled as ISAF data.

## Round 3 contract (2026-12-18, the "Film Room implementation" brief: card, grouping, filters, box score, sources)

All additive. Existing flat responses stay usable.

**Pipeline → views (owner: pipeline).** `film.source.priority int` (lower leads; seeded once from
`config/film/sources.json`, never overwritten: Curtain Call Replays `UC_hzY5r_WT4C5gi0Tl2u0yg` = 10, others 50, search
uploaders 90). `film.review.angle text` (null | `all22` | `broadcast` | `endzone`), `film.review.tags text[]` (e.g.
`{qb_concepts}`), coverage gains `every_route`. `film.playback (video_id pk, status, reason, checked_at)` with status
`confirmed | untested | restricted | unavailable` (metadata: not embeddable → restricted; public+embeddable → untested;
`confirmed` only from a trusted signal). `film.published_nfl` and `film.published_prospect` append: `source_priority`,
`playback`, `angle`, `tags`, `channel_priority_rank` not needed — API sorts.

**FilmItem gains** `source_priority`, `playback`, `angle`, `tags`, `group_key`.

**Grouped endpoint (owner: API).** `GET /api/film/groups` — same filters as `/api/film` plus `player` (canonical id:
gsis or `CLASS:ATHLETE`), `opponent` (exact normalised team/school), `school`, `class_year`, `phase`, `coverage`,
`scope` (`all | my_team | watchlist | free_agents | opponent`, with `league`, `team`; private scopes never cached shared),
`auto_week` (1 = the week was the automatic default; a player search widens it). Filters → eligibility → grouping →
count → page. Group key: NFL `n:{gsis}:{season}:{phase}:{game_id}`; college game `c:{class}:{athlete}:{season}:{game_id}`;
season/multi-game `s:{player}:{level}:{season}:{scope}`; unresolved `v:{player}:{video_id}`. Response:
`{available, level, groups:[{key, kind ('game'|'season'|'multi_game'|'video'), player, season, phase, week, game_id,
game_date, team, opponent, stat_line|null, videos (distinct count), lead (FilmItem), sources [FilmItem, ≤ 12, ordered:
priority, playable first, coverage match, newest, video_id]}], total_groups, total_videos, page, per_page, facets
{seasons, weeks, positions, channels, opponents, schools, class_years, coverages}, latest, week_was_auto, filters}`.

**Box score (owner: API).** `GET /api/player/{gsis}/film/line?game_id=&league=` →
`{position, scoring, game_id, season, phase, sample_n, metrics:[{key, label, game, season_avg}], words}` from the
existing marts only (QB: attempts, pass yds, pass TD, INT, rush yds; RB: carries, rush yds, targets, catches, rec yds;
WR/TE: targets, catches, rec yds, target share, snap share; all: fantasy points in the league's scoring, expected points
when the mart has them). Null = unavailable (em dash), 0 = zero.

### Round 3 as built (deltas from the contract above)

* Source order in a group is **playable first, then priority** (Curtain Call 10 leads among playable sources), then
  newest, then video id. A `coverage` filter applies before grouping, so it changes the lead and the count.
* Extra fields: `/groups` `week_widened`, `scope_words`, `facets.players [{id, name, position, team_or_school}]`,
  `empty_hint {all_weeks, words}`; `/film/line` `unit` and per-metric `n`, `sample_words`; `league` optional (reference
  scoring). A restricted or unavailable item has `embed: false`.
* The API never picks a week: the client applies `latest` and sends `auto_week=1` only with an explicit week.
* PR 1 (Team Film, the archive apparent): `/groups` also returns `total_games` (n:/c: groups), `total_reels` (s:
  groups) and `all_weeks {groups, videos, games, reels}` — the same filters and scope without the week, on every NFL
  answer that has a week (a zero-result week included; null otherwise). The room's heading reads "158 games · 3 reels ·
  412 videos"; "All weeks · N" carries the count (the answer's, else a remembered every-week answer of the same
  filters). Team's "Team Film" opens `/film?season=<season>&week=all&scope=my_team` (no automatic week); the general
  room keeps its latest-week default; an explicitly chosen week stays even when empty.
* Card URL keys: `tab=film`, `vs=<game_id or group key>`, `v=<video>`, `t=<chapter second>`; the Film Room uses the same
  `who`/`vs`/`v`. `openPlayer(gsis, {section: "film"})` opens the drawer on its Film tab.
* The iframe src carries `enablejsapi=1&origin=…`; YouTube's onError 100/101/150 (postMessage from the nocookie origin,
  this frame only) turns a clip into a link card locally and offers the next source. Nothing is reported to the server.
* Pipeline: `film.source.priority`, `film.review.angle`/`tags`, coverage `every_route`, `film.playback`,
  `film.candidate_channel`, `search_log.team`, kind `nfl_discovery`; candidate channels from
  `config/film/candidate_channels.json` are resolved and registered by every scan; promotion rule there
  (≥ 5 auto-approved single-player uploads over ≥ 2 teams in 30 days → enabled source, priority 60;
  `LEAGUE_LAB_FILM_PROMOTE=0` turns it off). `config/film/playback_confirmed.json` is the only way to mark `confirmed`.
* Footage only: `film.skip_reason` leaves out a title that is talk about a game (interviews, press conferences,
  reactions, recaps, leader lists) unless it claims plays ("every dropback", "best plays"). Every scan applies the rule
  again to what `auto` approved: a video that fails it leaves the site (pending, nothing for anyone to decide).
* Coverage `other` has no words (`coverage_words` null). A clip under a minute that claims no coverage is labelled
  "Clip".
* `/film/line`: `scoring` is `{league, name, reference}` (with no league, the reference scoring by name). The expected
  points average is withheld, with words, when it covers fewer games than the fantasy points average beside it.
* NFL calendar: a title year newer than the newest NFL season, on a Jan–Jul upload, is the season before; an NFL
  non-game row newer than the latest season stays pending; every scan puts back to pending any `auto` NFL row whose
  season is newer than the data or whose game id's season differs (the cause of the 2027 option in the season filter).
