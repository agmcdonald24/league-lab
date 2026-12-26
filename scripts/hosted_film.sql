-- League Lab film library (Iteration 39, DY-8; DY-8b the NFL film; docs/HOSTING.md § "The film library",
-- docs/FILM_ROOM.md the contract). Plain SQL, idempotent and additive: every replay adds what is missing and changes
-- nothing an editor wrote.
--
-- YouTube uploads the nightly found on a short list of channels and playlists, matched to a short list of players, and
-- the editor's decision on each: approved film plays on the prospect's sheet and the NFL player cards, nothing else does.
--
--   film.source       one channel or playlist the editor approved (ref as typed: '@handle', a UC… channel id, a PL…
--                     playlist id); the scan's resolved ids, its last successful window, a capped window's resumable
--                     cursor and its backfill resume state. `enabled = false` stops scanning it (nothing is hidden).
--   film.video_source every source an upload was found on (the uploader is always video_cache.channel_id, from
--                     videos.list, never the playlist's owner).
--   film.target       the college prospects the scan proposes uploads for (plus aliases); the top 50 of our_rank and the
--                     latest 1QB and Superflex consensus top 50s join it automatically.
--   film.nfl_target   the keyed NFL watch list (gsis_id); the current season's QB/RB/WR/TE join it automatically.
--   film.nfl_player   a private copy of NFL identity (name, position, team) the scan writes from `analytics`, so no
--                     film view depends on the nightly-rebuilt analytics schema.
--   film.video_cache  one YouTube id: the API fields we need, when they were checked, when they expire (30 days).
--                     Refreshed by the scan apart from any decision; an expired row is deleted with its pending
--                     proposals (YouTube's developer policies: refresh or delete within 30 days).
--   film.review       one possible link between an upload and a player: the scan proposes, the editor decides.
--                     Decisions survive every rescan; the unique indexes on the immutable proposal keep a rescan from
--                     proposing a link twice, even after the editor corrected the identity.
--   film.marker       optional jump points inside an approved video (start seconds, a label, the game).
--   film.pin_check    the board's hand-picked highlight_url checked against YouTube (private: a broken pin is flagged
--                     here, the board's value is never touched).
--   film.suppress     the removal path: a video or a whole channel hidden from every public view at once.
--   film.playback     round 3: whether an upload plays here (confirmed | untested | restricted | unavailable), apart
--                     from approval and from the uploader's priority; kept from metadata by the scan; `confirmed` only
--                     from a trusted signal (config/film/playback_confirmed.json), never from a browser report.
--   film.candidate_channel  round 3: uploaders the NFL searches found (by channel id), their evidence, and whether the
--                     promotion rule made them a recurring source (scripts/film_scan.py PROMOTE_*).
--
-- Review in DataGrip: open film.inbox (filter on `state`: pending, ambiguous, broken, blocked, reviewed), set `decision`
-- to approved or rejected (the inbox is an updatable view: its editable columns write through to film.review). Approving
-- with season, scope or coverage left empty takes the uploader's wording (the hint_ columns, shown beside it); an NFL
-- approval with week / game left empty takes the scan's resolved game (hint_game_id, only ever set when exactly one
-- played game fits). coverage_verified stays false until the editor watched it, and goes back to false when the editor
-- changes the coverage or the identity. `hidden` / `channel_hidden` write film.suppress.
--
-- The schema `film` is NOT one the sync replaces (scripts/sync_to_hosted.sh drops and restores analytics,
-- analytics_seeds and ops only), and no film view reads `analytics`. The read-only app role gets SELECT on
-- film.published_prospect, film.published_nfl and film.published_pin and nothing else (re-asserted on every replay).
--
-- Run it as the database owner:
--   hosted:  the sync does it every night after scripts/hosted_prospects.sql (it reads prospects.board)
--   local:   psql "$DSN" -v ON_ERROR_STOP=1 -f scripts/hosted_prospects.sql -f scripts/hosted_film.sql

set client_min_messages = warning;
create schema if not exists film;

create table if not exists film.source (
  source_id        bigserial primary key,
  ref              text not null unique,         -- as the editor typed it: @handle, UC… channel id, PL… playlist id
  label            text,                         -- the editor's name for it ('DF Cutups')
  level            text not null default 'both', -- which players it is matched against
  enabled          boolean not null default true,-- false: the per-source shutoff (the scan skips it, nothing is deleted)
  channel_id       text,                         -- resolved by the scan (channels.list)
  playlist_id      text,                         -- the uploads playlist or the playlist itself
  verified_video   text,                         -- a sample upload the editor checked belongs to this channel
  last_success_at  timestamptz,                  -- the start of the last scan whose window was fully read
  resume_token     text,                         -- a backfill's next page (null: none in progress)
  resume_before    timestamptz,                  -- the backfill's lower date bound
  last_error       text,                         -- the last failure in words (never the key, never a URL with it)
  last_error_at    timestamptz,
  created_at       timestamptz not null default now(),
  constraint source_level check (level in ('college', 'nfl', 'both')),
  constraint source_ref   check (ref ~ '^(@[A-Za-z0-9._-]{3,30}|UC[A-Za-z0-9_-]{22}|(PL|UU|FL|OL)[A-Za-z0-9_-]{10,64})$'),
  constraint source_video check (verified_video is null or verified_video ~ '^[A-Za-z0-9_-]{11}$')
);
-- DY-8b: a nightly window that ran out of pages keeps its place (the incremental scan's cursor, apart from a backfill's)
alter table film.source add column if not exists cursor_token   text;          -- the next page of the capped window
alter table film.source add column if not exists cursor_since   timestamptz;   -- the window's fixed lower bound
alter table film.source add column if not exists cursor_started timestamptz;   -- the window's fixed upper bound (its run's start)
-- 2026-12-18 (automation): a new source first reads back to the start of its seasons (college: the season before the
-- current one, for the draft class's reels; NFL: the current season), across as many runs as needed (the cursor above);
-- backfill_done_at is set once that window is complete. Afterwards the nightly windows are incremental.
alter table film.source add column if not exists backfill_done_at timestamptz;
-- round 3 (2026-12-18): which uploader leads when several have the same game (lower leads). Seeded once: Curtain Call
-- Replays 10, every other source 50 (a search-only uploader has no row: the views read it as 90). Only a NULL is ever
-- filled, so a priority the owner changed survives every replay; new rows take config/film/sources.json's value or 50.
alter table film.source add column if not exists priority int;
update film.source set priority = 10
 where priority is null and (ref = 'UC_hzY5r_WT4C5gi0Tl2u0yg' or channel_id = 'UC_hzY5r_WT4C5gi0Tl2u0yg');
update film.source set priority = 50 where priority is null;
alter table film.source alter column priority set default 50;
alter table film.source alter column priority set not null;
alter table film.source drop constraint if exists source_priority;
alter table film.source add constraint source_priority check (priority between 0 and 1000);

create table if not exists film.target (
  class_year  int not null,
  athlete_id  text not null,
  aliases     text[] not null default '{}',      -- other names he is posted under ('Jeremiah Smith Jr.', 'JSmith')
  added_at    timestamptz not null default now(),
  primary key (class_year, athlete_id)
);

-- DY-8b: the NFL watch list, keyed (never a name)
create table if not exists film.nfl_target (
  gsis_id   text primary key,
  aliases   text[] not null default '{}',
  added_at  timestamptz not null default now(),
  constraint nfl_target_gsis check (gsis_id ~ '^00-[0-9]{7}$')
);

-- DY-8b: identity copied from analytics by the scan (no film view may read the nightly-rebuilt analytics schema)
create table if not exists film.nfl_player (
  gsis_id     text primary key,
  name        text not null,
  position    text,
  team        text,                              -- the latest team (a review carries the team at game time)
  updated_at  timestamptz not null default now(),
  constraint nfl_player_gsis check (gsis_id ~ '^00-[0-9]{7}$')
);

create table if not exists film.video_cache (
  video_id         text primary key,
  source_id        bigint references film.source (source_id) on delete set null,   -- the first source it was found on
  channel_id       text,
  channel_title    text,
  title            text,
  description      text,
  tags             text[],
  published_at     timestamptz,
  duration_s       int,
  privacy          text,                         -- public | unlisted | private
  upload_status    text,                         -- processed | uploaded | deleted | failed | rejected
  embeddable       boolean,
  region_blocked   text[],
  region_allowed   text[],
  available        boolean not null,             -- false: videos.list no longer returns it, or it is private / not processed
  checked_at       timestamptz not null,
  expires_at       timestamptz not null,         -- checked_at + 30 days; past it the row is deleted unless refreshed
  constraint video_id check (video_id ~ '^[A-Za-z0-9_-]{11}$')
);
create index if not exists video_cache_expiry on film.video_cache (expires_at);

-- DY-8b: every source an upload was found on (a curated playlist never stands in for the uploader)
create table if not exists film.video_source (
  video_id       text not null,
  source_id      bigint not null references film.source (source_id) on delete cascade,
  first_seen_at  timestamptz not null default now(),
  primary key (video_id, source_id),
  constraint video_source_id check (video_id ~ '^[A-Za-z0-9_-]{11}$')
);

-- DY-8b: the removal path (a hidden video or channel leaves every public view at once; film.source.enabled is the
-- separate stop-scanning switch)
create table if not exists film.suppress (
  kind        text not null,
  ref         text not null,                     -- the video id, or the UC… channel id
  reason      text,
  created_at  timestamptz not null default now(),
  reviewer    text,
  primary key (kind, ref),
  constraint suppress_kind check (kind in ('video', 'channel')),
  constraint suppress_ref  check ((kind = 'video' and ref ~ '^[A-Za-z0-9_-]{11}$')
                               or (kind = 'channel' and ref ~ '^UC[A-Za-z0-9_-]{22}$')),
  constraint suppress_reason check (reason is null or length(reason) <= 500)
);
-- Channels the owner removed as low quality. Every replay hides each one (its clips leave every public view, the scan
-- proposes nothing from it, the promotion rule passes it over) and stops scanning it. This list wins over film.inbox: to
-- bring a channel back, delete its line here, then its film.suppress row, and enable its film.source row if it has one.
insert into film.suppress (kind, ref, reason, reviewer) values
  ('channel', 'UC79C8nkueqM5vUmjnQdKhmQ', 'Low quality: Babu Talks Sports', 'owner'),              -- 2026-12-26
  ('channel', 'UCYVj7kCSQ5iogXUGoVV5uqA', 'Low quality: FantasyNow+ - Get Tilted', 'owner'),      -- 2026-12-26
  ('channel', 'UCTUY0FxJ_mKN_qyl_c-Bvlg', 'Low quality: Sports Scan Production', 'owner')         -- 2026-12-26
on conflict do nothing;
update film.source set enabled = false
 where enabled and (ref in ('UC79C8nkueqM5vUmjnQdKhmQ', 'UCYVj7kCSQ5iogXUGoVV5uqA', 'UCTUY0FxJ_mKN_qyl_c-Bvlg')
                    or channel_id in ('UC79C8nkueqM5vUmjnQdKhmQ', 'UCYVj7kCSQ5iogXUGoVV5uqA', 'UCTUY0FxJ_mKN_qyl_c-Bvlg'));

create table if not exists film.review (
  review_id           bigserial primary key,
  video_id            text not null,             -- no foreign key: a decision outlives a cache row's refresh
  -- the scan's proposal (never changed by the editor: a rescan finds it and proposes nothing new)
  proposed_class_year int,
  proposed_athlete_id text,
  matched_on          text,                      -- the words that matched ('title: jeremiah smith')
  hint_season         int,                       -- the uploader's wording, never a fact: the year in the title
  hint_scope          text,
  hint_coverage       text,
  proposed_at         timestamptz not null default now(),
  -- the link (the editor may correct the identity)
  class_year          int,
  athlete_id          text,
  gsis_id             text,                      -- the NFL key
  season              int,                       -- the season the footage is from (not the class, not the upload)
  phase               text,                      -- regular | post | pre
  game_id             text,
  opponent            text,
  scope               text,
  coverage            text,
  coverage_verified   boolean not null default false,
  -- the decision
  decision            text not null default 'pending',
  reviewer            text,
  reason              text,
  reviewed_at         timestamptz,
  featured_priority   int,                       -- 1 leads; null: after the featured, newest first
  constraint review_video     check (video_id ~ '^[A-Za-z0-9_-]{11}$'),
  constraint review_one_key   check ((class_year is not null and athlete_id is not null and gsis_id is null)
                                  or (class_year is null and athlete_id is null and gsis_id is not null)),
  constraint review_gsis      check (gsis_id is null or gsis_id ~ '^00-[0-9]{7}$'),
  constraint review_decision  check (decision in ('pending', 'approved', 'rejected')),
  constraint review_scope     check (scope is null or scope in ('game', 'season', 'multi_game')),
  constraint review_hint_scope    check (hint_scope is null or hint_scope in ('game', 'season', 'multi_game')),
  constraint review_phase     check (phase is null or phase in ('regular', 'post', 'pre')),
  constraint review_season    check (season is null or season between 2000 and 2100),
  constraint review_priority  check (featured_priority is null or featured_priority >= 1),
  constraint review_reason    check (reason is null or length(reason) <= 500),
  constraint review_approved  check (decision <> 'approved' or (season is not null and scope is not null and coverage is not null))
);
-- DY-8b: the NFL proposal (immutable, like proposed_athlete_id), the game the footage is from, and the scan's
-- game hints (the uploader's week resolved against the schedule: hint_game_id only when exactly one played game fits)
alter table film.review add column if not exists proposed_gsis_id text;
alter table film.review add column if not exists week           int;
alter table film.review add column if not exists team           text;      -- the player's team at game time
alter table film.review add column if not exists game_date      date;
alter table film.review add column if not exists hint_week      int;
alter table film.review add column if not exists hint_game_id   text;
alter table film.review add column if not exists hint_team      text;
alter table film.review add column if not exists hint_opponent  text;
alter table film.review add column if not exists hint_phase     text;
alter table film.review add column if not exists hint_game_date date;

-- the coverage words (DY-8b: "every snap" and "every pass attempt" are not "every dropback"; round 3: "every route")
alter table film.review drop constraint if exists review_coverage;
alter table film.review add constraint review_coverage check (coverage is null or coverage in
  ('highlights', 'every_target', 'every_catch', 'every_carry', 'every_touch', 'every_dropback', 'dropbacks_and_runs',
   'every_pass', 'passes_and_runs', 'every_snap', 'every_route', 'other'));
alter table film.review drop constraint if exists review_hint_coverage;
alter table film.review add constraint review_hint_coverage check (hint_coverage is null or hint_coverage in
  ('highlights', 'every_target', 'every_catch', 'every_carry', 'every_touch', 'every_dropback', 'dropbacks_and_runs',
   'every_pass', 'passes_and_runs', 'every_snap', 'every_route', 'other'));
-- round 3: the camera angle and the analysis tags, apart from the coverage (a route cut is every_route AND all22);
-- the uploader's words like the coverage (coverage_verified says nothing about them)
alter table film.review add column if not exists angle text;
alter table film.review add column if not exists tags  text[] not null default '{}';
alter table film.review drop constraint if exists review_angle;
alter table film.review add constraint review_angle check (angle is null or angle in ('all22', 'broadcast', 'endzone'));
alter table film.review drop constraint if exists review_tags;
alter table film.review add constraint review_tags check (tags <@ array['qb_concepts', 'routes', 'breakdown']::text[]);
alter table film.review drop constraint if exists review_proposed_gsis;
alter table film.review add constraint review_proposed_gsis check (proposed_gsis_id is null or proposed_gsis_id ~ '^00-[0-9]{7}$');
alter table film.review drop constraint if exists review_week;
alter table film.review add constraint review_week check ((week is null or week between 1 and 23)
                                                     and (hint_week is null or hint_week between 1 and 23));
alter table film.review drop constraint if exists review_hint_phase;
alter table film.review add constraint review_hint_phase check (hint_phase is null or hint_phase in ('regular', 'post', 'pre'));
-- an approved NFL game row names its game
alter table film.review drop constraint if exists review_nfl_game;
alter table film.review add constraint review_nfl_game check (decision <> 'approved' or gsis_id is null
                                                          or scope is distinct from 'game'
                                                          or (game_id is not null and season is not null and week is not null));

-- DY-11 (docs/COLLEGE_FILM.md § 2): what a college upload is (the uploader's words: a season reel, part of a season, one
-- player's game, a team's condensed game, or unresolved), why it is the game it is linked to (or why none is), and when
-- the scan last resolved it against prospects.game_log (a row whose schedule changed since is resolved again)
alter table film.review add column if not exists clip_kind    text;
alter table film.review add column if not exists match_reason text;
alter table film.review add column if not exists matched_at   timestamptz;
alter table film.review drop constraint if exists review_clip_kind;
alter table film.review add constraint review_clip_kind check (clip_kind is null or clip_kind in
  ('season_reel', 'partial_season', 'player_game', 'condensed_game', 'unresolved'));
alter table film.review drop constraint if exists review_match_reason;
alter table film.review add constraint review_match_reason check (match_reason is null or length(match_reason) <= 500);

create unique index if not exists review_proposed on film.review (video_id, proposed_class_year, proposed_athlete_id)
  where proposed_athlete_id is not null;
create unique index if not exists review_proposed_nfl on film.review (video_id, proposed_gsis_id)
  where proposed_gsis_id is not null;
create unique index if not exists review_college on film.review (video_id, class_year, athlete_id) where athlete_id is not null;
create unique index if not exists review_nfl on film.review (video_id, gsis_id) where gsis_id is not null;
create index if not exists review_player on film.review (class_year, athlete_id) where decision = 'approved';
create index if not exists review_nfl_player on film.review (gsis_id, season) where decision = 'approved';

-- reviewed_at and reviewer move when the editor's decision or link does (DataGrip's edit is enough); the proposal
-- itself never changes
create or replace function film.review_touch() returns trigger language plpgsql as $$
begin
  if new.video_id is distinct from old.video_id
     or new.proposed_class_year is distinct from old.proposed_class_year
     or new.proposed_athlete_id is distinct from old.proposed_athlete_id
     or new.proposed_gsis_id is distinct from old.proposed_gsis_id then
    raise exception 'film.review %: the proposal (video_id, proposed_*) never changes; correct class_year / athlete_id / gsis_id instead', old.review_id;
  end if;
  if new.decision is distinct from old.decision
     or new.class_year is distinct from old.class_year or new.athlete_id is distinct from old.athlete_id
     or new.gsis_id is distinct from old.gsis_id or new.season is distinct from old.season
     or new.scope is distinct from old.scope or new.coverage is distinct from old.coverage
     or new.coverage_verified is distinct from old.coverage_verified or new.game_id is distinct from old.game_id
     or new.week is distinct from old.week or new.featured_priority is distinct from old.featured_priority then
    new.reviewed_at := now();
    -- DY-11: the scan re-resolving its own ('auto') link says so for its transaction (film.writer = 'scan'): the row
    -- stays the scan's; any other unchanged reviewer becomes the person who made the edit
    if new.reviewer is not distinct from old.reviewer
       and coalesce(current_setting('film.writer', true), '') <> 'scan' then
      new.reviewer := current_user;
    end if;
  end if;
  return new;
end $$;
drop trigger if exists review_touch on film.review;
create trigger review_touch before update on film.review for each row execute function film.review_touch();

create table if not exists film.marker (
  review_id  bigint not null references film.review (review_id) on delete cascade,
  start_s    int not null,
  label      text not null,
  game_id    text,
  primary key (review_id, start_s),
  constraint marker_start check (start_s >= 0),
  constraint marker_label check (length(label) between 1 and 80)
);

create table if not exists film.pin_check (
  class_year  int not null,
  athlete_id  text not null,
  video_id    text not null,
  ok          boolean not null,
  words       text,                              -- why not: 'not found', 'private', 'not embeddable'
  checked_at  timestamptz not null default now(),
  primary key (class_year, athlete_id)
);
-- DY-8b: the board value the check read (a pin edited since is not published until the next check)
alter table film.pin_check add column if not exists highlight_url text;
-- DY-11: the checked pin's classification from its title (a pinned season reel can lead a profile; a pinned game cut
-- never does)
alter table film.pin_check add column if not exists clip_kind text;
alter table film.pin_check drop constraint if exists pin_check_clip_kind;
alter table film.pin_check add constraint pin_check_clip_kind check (clip_kind is null or clip_kind in
  ('season_reel', 'partial_season', 'player_game', 'condensed_game', 'unresolved'));

-- 2026-12-18 (automation): the searches the scan ran (search.list costs 100 units: a query is not repeated while it is
-- recent), and one row per scan with its counts and the API units it used (scripts/film_report.py reads them).
create table if not exists film.search_log (
  search_id   bigserial primary key,
  query       text not null,
  kind        text not null,                     -- prospect | nfl_game
  class_year  int,
  athlete_id  text,
  gsis_id     text,
  game_id     text,
  ran_at      timestamptz not null default now(),
  results     int,                               -- uploads search.list returned
  proposed    int,                               -- proposals they made (new rows)
  constraint search_kind check (kind in ('prospect', 'nfl_game'))
);
create index if not exists search_log_query on film.search_log (query, ran_at);
-- round 3: the creator-discovery searches (a team's thin coverage) and the team they were for
alter table film.search_log add column if not exists team text;
alter table film.search_log drop constraint if exists search_kind;
alter table film.search_log add constraint search_kind check (kind in ('prospect', 'nfl_game', 'nfl_discovery',
                                                                     'prospect_reel', 'prospect_game'));
create index if not exists search_log_game on film.search_log (gsis_id, game_id, ran_at) where game_id is not null;

-- round 3: playback, per upload, apart from approval and priority. From metadata on every cache write (not available
-- → unavailable; not embeddable → restricted; public and embeddable → untested), except that `confirmed` (only ever
-- set by the scan from the owner's config/film/playback_confirmed.json) stays while the metadata still allows playing.
-- No browser report writes here (the app role cannot).
create table if not exists film.playback (
  video_id    text primary key,
  status      text not null,
  reason      text,
  checked_at  timestamptz not null default now(),
  constraint playback_status check (status in ('confirmed', 'untested', 'restricted', 'unavailable')),
  constraint playback_video  check (video_id ~ '^[A-Za-z0-9_-]{11}$'),
  constraint playback_reason check (reason is null or length(reason) <= 200)
);
-- the metadata's word for one cached row (the scan writes through the same rule)
create or replace function film.playback_from(v film.video_cache) returns text language sql immutable as $$
  select case when not v.available or coalesce(v.privacy, '') <> 'public'
                   or coalesce(v.upload_status, 'processed') <> 'processed'
                   or coalesce('US' = any (v.region_blocked), false)
                   or (coalesce(cardinality(v.region_allowed), 0) > 0 and not 'US' = any (v.region_allowed))
              then 'unavailable'
              when v.embeddable is not true then 'restricted'
              else 'untested' end
$$;
insert into film.playback (video_id, status, reason, checked_at)
select v.video_id, film.playback_from(v), 'from metadata', v.checked_at
  from film.video_cache v
on conflict (video_id) do nothing;

-- round 3: uploaders the scan's NFL searches found (one row per channel id). Only ids and counts we derive, plus the
-- channel's title, which the scan refreshes on every sighting and blanks 30 days after the last one (YouTube's
-- developer policies). A candidate that meets the promotion rule becomes an enabled NFL source (priority 60) once;
-- a source the owner disabled is never re-enabled, and a hidden channel is never promoted.
create table if not exists film.candidate_channel (
  channel_id     text primary key,
  title          text,
  first_seen     timestamptz not null default now(),
  last_checked   timestamptz not null default now(),
  covered_teams  text[] not null default '{}',
  sample_videos  text[] not null default '{}',     -- at most 10 representative uploads
  evidence       text,                             -- the last match in our words (the player key, the game, the query)
  hits           int not null default 0,           -- matched uploads seen (a video counts once)
  promoted_at    timestamptz,
  constraint candidate_channel_id check (channel_id ~ '^UC[A-Za-z0-9_-]{22}$'),
  constraint candidate_evidence  check (evidence is null or length(evidence) <= 300)
);

create table if not exists film.scan_log (
  run_id      bigserial primary key,
  started_at  timestamptz not null,
  finished_at timestamptz not null default now(),
  units       int not null,                      -- YouTube Data API units this run used
  stats       jsonb not null                     -- the scan's counts (no key, no URL)
);

-- ---- what may be shown at all: cached, current, public, processed, not region-blocked here, not suppressed ----------
-- (private: the published views below read it as the owner)
create or replace view film.playable_video as
select v.video_id, v.channel_id, v.channel_title, v.title, v.published_at, v.duration_s,
       coalesce(v.embeddable, false) as embed
  from film.video_cache v
 where v.available
   and v.privacy = 'public'                                         -- unlisted is omitted by default
   and coalesce(v.upload_status, 'processed') = 'processed'
   and v.expires_at > now()
   and not coalesce('US' = any (v.region_blocked), false)
   and (coalesce(cardinality(v.region_allowed), 0) = 0 or 'US' = any (v.region_allowed))
   and not exists (select 1 from film.suppress s where s.kind = 'video' and s.ref = v.video_id)
   and not exists (select 1 from film.suppress s where s.kind = 'channel' and s.ref = v.channel_id);

-- ---- the editor's screen: every link, with the player and the upload side by side ------------------------------------
create or replace view film.inbox as
select r.review_id,
       r.decision, r.season, r.scope, r.coverage, r.coverage_verified, r.opponent, r.phase, r.game_id,
       r.featured_priority, r.reason, r.class_year, r.athlete_id,
       coalesce(b.name, np.name) as player, coalesce(b.position, np.position) as position, b.school,
       b.season as board_season, b.our_rank, b.hidden as player_hidden,
       v.title, v.channel_title, v.published_at::date as uploaded,
       case when v.duration_s is null then null
            else (v.duration_s / 60)::text || ':' || lpad((v.duration_s % 60)::text, 2, '0') end as length,
       'https://www.youtube.com/watch?v=' || r.video_id as watch,
       r.hint_season, r.hint_scope, r.hint_coverage, r.matched_on,
       case when sv.ref is not null or sc.ref is not null then 'hidden'
            when v.video_id is null then 'not checked'
            when not v.available then 'unavailable'
            when v.expires_at <= now() then 'expired'
            when v.privacy = 'unlisted' then 'link only'
            when coalesce('US' = any (v.region_blocked), false)
              or (coalesce(cardinality(v.region_allowed), 0) > 0 and not 'US' = any (v.region_allowed)) then 'region blocked'
            when v.embeddable is false then 'no embed'
            else 'ok' end as playback,
       left(v.description, 400) as description,
       r.video_id, r.proposed_at,
       -- DY-8b (appended: the columns above keep their order)
       case when sv.ref is not null or sc.ref is not null then 'blocked'
            when r.decision = 'approved' and (pv.video_id is null
                                              or (r.gsis_id is not null and np.gsis_id is null)) then 'broken'
            when r.decision = 'pending' and (r.matched_on like '%same name%' or r.matched_on like '%contradicts the schedule%'
                                             or (r.gsis_id is not null and r.hint_week is not null and r.hint_game_id is null))
                 then 'ambiguous'
            when r.decision = 'pending' then 'pending'
            else 'reviewed' end as state,
       case when r.gsis_id is not null then 'nfl' else 'college' end as level,
       r.gsis_id, np.team as nfl_team,
       r.week, r.team, r.game_date,
       r.hint_week, r.hint_game_id, r.hint_team, r.hint_opponent, r.hint_phase, r.hint_game_date,
       r.proposed_class_year, r.proposed_athlete_id, r.proposed_gsis_id,
       v.channel_id,
       'https://www.youtube.com/channel/' || v.channel_id as channel,
       (sv.ref is not null) as hidden,
       (sc.ref is not null) as channel_hidden,
       r.reviewer, r.reviewed_at,
       r.clip_kind, r.match_reason, r.matched_at                        -- DY-11 (appended)
  from film.review r
  left join film.video_cache v on v.video_id = r.video_id
  left join film.playable_video pv on pv.video_id = r.video_id
  left join prospects.board b on b.class_year = r.class_year and b.athlete_id = r.athlete_id
  left join film.nfl_player np on np.gsis_id = r.gsis_id
  left join film.suppress sv on sv.kind = 'video' and sv.ref = r.video_id
  left join film.suppress sc on sc.kind = 'channel' and sc.ref = v.channel_id
 order by case when r.decision = 'pending' then 0 when r.decision = 'approved' and pv.video_id is null then 1 else 2 end,
          b.our_rank nulls last, b.seed_rank, v.published_at desc, r.review_id;

comment on view film.inbox is
  'The review list (filter on state: pending, ambiguous, broken, blocked, reviewed): set decision to approved or rejected. '
  'Empty season / scope / coverage take the hint_ columns on approval; an NFL approval takes the resolved game (hint_game_id). '
  'hidden / channel_hidden hide the upload / its channel everywhere (film.suppress).';

-- the inbox writes through to film.review (only the editor's columns) and film.suppress
create or replace function film.inbox_write() returns trigger language plpgsql as $$
declare
  appr       boolean := new.decision = 'approved';
  ident      boolean := new.class_year is distinct from old.class_year or new.athlete_id is distinct from old.athlete_id
                        or new.gsis_id is distinct from old.gsis_id;
  -- the scan's game fills an NFL approval only when the identity is the proposed one and the editor named no other game
  use_game   boolean := new.decision = 'approved' and old.decision <> 'approved' and new.gsis_id is not null
                        and not ident and old.hint_game_id is not null
                        and coalesce(new.game_id, old.hint_game_id) = old.hint_game_id;
  cov        text;
  verified   boolean;
begin
  cov := coalesce(new.coverage, case when appr then old.hint_coverage end);
  verified := case when new.coverage_verified is distinct from old.coverage_verified then coalesce(new.coverage_verified, false)
                   when ident or cov is distinct from old.coverage then false
                   else coalesce(new.coverage_verified, false) end;
  update film.review r set
    decision          = new.decision,
    season            = coalesce(new.season, case when appr then r.hint_season end),
    scope             = coalesce(new.scope, case when appr then r.hint_scope end),
    coverage          = cov,
    coverage_verified = verified,
    opponent          = coalesce(new.opponent, case when use_game then r.hint_opponent end),
    phase             = coalesce(new.phase, case when use_game then r.hint_phase end),
    game_id           = coalesce(new.game_id, case when use_game then r.hint_game_id end),
    week              = coalesce(new.week, case when use_game then r.hint_week end),
    team              = coalesce(new.team, case when use_game then r.hint_team end),
    game_date         = coalesce(new.game_date, case when use_game then r.hint_game_date end),
    featured_priority = new.featured_priority,
    reason            = new.reason,
    class_year        = new.class_year,
    athlete_id        = new.athlete_id,
    gsis_id           = new.gsis_id,
    reviewer          = case when new.reviewer is distinct from old.reviewer then new.reviewer else r.reviewer end
   where r.review_id = old.review_id;
  if new.hidden is distinct from old.hidden then
    if new.hidden then
      insert into film.suppress (kind, ref, reason, reviewer)
      values ('video', old.video_id, new.reason, coalesce(new.reviewer, current_user)) on conflict do nothing;
    else
      delete from film.suppress where kind = 'video' and ref = old.video_id;
    end if;
  end if;
  if new.channel_hidden is distinct from old.channel_hidden then
    if old.channel_id is null then
      raise exception 'film.inbox: the uploader of % is not known yet (no cached channel): hide the video instead', old.video_id;
    end if;
    if new.channel_hidden then
      insert into film.suppress (kind, ref, reason, reviewer)
      values ('channel', old.channel_id, new.reason, coalesce(new.reviewer, current_user)) on conflict do nothing;
    else
      delete from film.suppress where kind = 'channel' and ref = old.channel_id;
    end if;
  end if;
  return new;
end $$;
drop trigger if exists inbox_write on film.inbox;
create trigger inbox_write instead of update on film.inbox for each row execute function film.inbox_write();

-- the board's hand-picked tapes that do not play any more (private: the board is never changed)
create or replace view film.broken_pins as
select p.class_year, p.athlete_id, b.name, b.highlight_url, p.video_id, p.words, p.checked_at
  from film.pin_check p
  join prospects.board b using (class_year, athlete_id)
 where not p.ok;

-- round 3: an upload's priority (source_priority in the published views) is the lowest among the sources it was found on
-- and the source that is its uploader's channel; 90 for an uploader found only by search (no source row). Written
-- inline in the views (a function would run with the app role's rights, which cannot read film.source).
drop function if exists film.video_priority(text, text);

-- ---- what the app may read: approved, playable, not expired, not suppressed, the player visible ----------------------
create or replace view film.published_prospect as
select r.class_year, r.athlete_id, r.review_id, r.video_id, r.season, r.phase, r.opponent, r.game_id, r.scope,
       r.coverage, r.coverage_verified, r.featured_priority,
       v.title, v.channel_title, v.channel_id, v.published_at, v.duration_s,
       v.embed,
       coalesce((select jsonb_agg(jsonb_build_object('start_s', m.start_s, 'label', m.label, 'game_id', m.game_id)
                                  order by m.start_s)
                   from film.marker m
                  where m.review_id = r.review_id and v.duration_s is not null and m.start_s < v.duration_s),
                '[]'::jsonb) as markers,
       r.week,
       -- round 3 (appended): the uploader's priority (lower leads), playback, the camera angle and the tags
       coalesce(least((select min(s.priority) from film.video_source vs join film.source s using (source_id)
                               where vs.video_id = v.video_id),
                             (select min(s.priority) from film.source s where s.channel_id = v.channel_id)),
                       90) as source_priority,
       coalesce(pb.status, 'untested') as playback,
       r.angle, r.tags,
       -- DY-11 (appended): the classification, why its game is the one, the game's date and his school that day
       r.clip_kind, r.match_reason, r.game_date, r.team
  from film.review r
  join film.playable_video v on v.video_id = r.video_id
  join prospects.board b on b.class_year = r.class_year and b.athlete_id = r.athlete_id
  left join film.playback pb on pb.video_id = r.video_id
 where r.decision = 'approved'
   and r.athlete_id is not null
   and not b.hidden;

comment on view film.published_prospect is
  'The approved, playable film of the visible prospects (public, processed, current, not hidden).';

create or replace view film.published_nfl as
select r.gsis_id, p.name, p.position, r.team, r.season, r.phase, r.week, r.game_id, r.game_date, r.opponent,
       r.review_id, r.video_id, r.scope, r.coverage, r.coverage_verified, r.featured_priority,
       v.title, v.channel_title, v.channel_id, v.published_at, v.duration_s, v.embed,
       coalesce((select jsonb_agg(jsonb_build_object('start_s', m.start_s, 'label', m.label, 'game_id', m.game_id)
                                  order by m.start_s)
                   from film.marker m
                  where m.review_id = r.review_id and v.duration_s is not null and m.start_s < v.duration_s),
                '[]'::jsonb) as markers,
       -- round 3 (appended): the uploader's priority (lower leads), playback, the camera angle and the tags
       coalesce(least((select min(s.priority) from film.video_source vs join film.source s using (source_id)
                               where vs.video_id = v.video_id),
                             (select min(s.priority) from film.source s where s.channel_id = v.channel_id)),
                       90) as source_priority,
       coalesce(pb.status, 'untested') as playback,
       r.angle, r.tags
  from film.review r
  join film.playable_video v on v.video_id = r.video_id
  join film.nfl_player p on p.gsis_id = r.gsis_id
  left join film.playback pb on pb.video_id = r.video_id
 where r.decision = 'approved'
   and r.gsis_id is not null;

comment on view film.published_nfl is
  'The approved, playable film of NFL players (public, processed, current, not hidden); team is the team at game time.';

create or replace view film.published_pin as
select b.class_year, b.athlete_id, v.video_id, v.title, v.channel_title, v.channel_id, v.published_at, v.duration_s,
       v.embed,
       p.clip_kind                                                     -- DY-11 (appended)
  from film.pin_check p
  join prospects.board b on b.class_year = p.class_year and b.athlete_id = p.athlete_id
                        and b.highlight_url = p.highlight_url          -- the pin as checked, not one edited since
  join film.playable_video v on v.video_id = p.video_id
 where not b.hidden;

comment on view film.published_pin is
  'The board''s hand-picked tapes the scan checked and that pass the same rules, with the uploader''s credit.';

grant usage on schema film to league_lab_app;
revoke all on all tables in schema film from league_lab_app;
revoke all on all sequences in schema film from league_lab_app;
grant select on film.published_prospect, film.published_nfl, film.published_pin to league_lab_app;
