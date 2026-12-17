-- League Lab film library (Iteration 39, DY-8; docs/HOSTING.md § "The film library"). Plain SQL, idempotent.
--
-- YouTube uploads the nightly found on a short list of channels and playlists, matched to a short list of players, and
-- the editor's decision on each: approved film plays on the prospect's sheet, nothing else does. The first slice is
-- college only (prospects.board's key); the NFL key (gsis_id) has its column and its unique index so the NFL cards can
-- follow without a migration, but nothing publishes it yet.
--
--   film.source       one channel or playlist the editor approved (ref as typed: '@handle', a UC… channel id, a PL…
--                     playlist id); the scan's resolved ids, its last successful window and its backfill resume state.
--   film.target       the short list of prospects the scan proposes uploads for (plus aliases); the top 50 of our_rank
--                     join it automatically once ranks exist.
--   film.video_cache  one YouTube id: the API fields we need, when they were checked, when they expire (30 days).
--                     Refreshed by the scan apart from any decision; an expired row is deleted with its pending
--                     proposals (YouTube's developer policies: refresh or delete within 30 days).
--   film.review       one possible link between an upload and a player: the scan proposes, the editor decides.
--                     Decisions survive every rescan; the unique indexes keep a rescan from proposing a link twice.
--   film.marker       optional jump points inside an approved video (start seconds, a label).
--   film.pin_check    the board's hand-picked highlight_url checked against YouTube (private: a broken pin is flagged
--                     here, the board's value is never touched).
--
-- Review in DataGrip: open film.inbox, set `decision` to approved or rejected (the inbox is an updatable view: its
-- editable columns write through to film.review). Approving with season, scope or coverage left empty takes the
-- uploader's wording (the hint_ columns, shown beside it); coverage_verified stays false until the editor watched it.
--
-- The schema `film` is NOT one the sync replaces (scripts/sync_to_hosted.sh drops and restores analytics,
-- analytics_seeds and ops only). The read-only app role gets SELECT on film.published_prospect and nothing else.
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

create table if not exists film.target (
  class_year  int not null,
  athlete_id  text not null,
  aliases     text[] not null default '{}',      -- other names he is posted under ('Jeremiah Smith Jr.', 'JSmith')
  added_at    timestamptz not null default now(),
  primary key (class_year, athlete_id)
);

create table if not exists film.video_cache (
  video_id         text primary key,
  source_id        bigint references film.source (source_id) on delete set null,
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
  gsis_id             text,                      -- the NFL key (a later slice publishes it)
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
  constraint review_coverage  check (coverage is null or coverage in
                                  ('highlights', 'every_target', 'every_catch', 'every_carry', 'every_touch', 'every_dropback', 'other')),
  constraint review_hint_scope    check (hint_scope is null or hint_scope in ('game', 'season', 'multi_game')),
  constraint review_hint_coverage check (hint_coverage is null or hint_coverage in
                                  ('highlights', 'every_target', 'every_catch', 'every_carry', 'every_touch', 'every_dropback', 'other')),
  constraint review_phase     check (phase is null or phase in ('regular', 'post', 'pre')),
  constraint review_season    check (season is null or season between 2000 and 2100),
  constraint review_priority  check (featured_priority is null or featured_priority >= 1),
  constraint review_reason    check (reason is null or length(reason) <= 500),
  constraint review_approved  check (decision <> 'approved' or (season is not null and scope is not null and coverage is not null))
);
create unique index if not exists review_proposed on film.review (video_id, proposed_class_year, proposed_athlete_id)
  where proposed_athlete_id is not null;
create unique index if not exists review_college on film.review (video_id, class_year, athlete_id) where athlete_id is not null;
create unique index if not exists review_nfl on film.review (video_id, gsis_id) where gsis_id is not null;
create index if not exists review_player on film.review (class_year, athlete_id) where decision = 'approved';

-- reviewed_at and reviewer move when the decision does (DataGrip's edit is enough)
create or replace function film.review_touch() returns trigger language plpgsql as $$
begin
  if new.decision is distinct from old.decision then
    new.reviewed_at := now();
    if new.reviewer is not distinct from old.reviewer then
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

-- ---- the editor's screen: what waits, with the player and the upload side by side --------------------------------------
create or replace view film.inbox as
select r.review_id,
       r.decision, r.season, r.scope, r.coverage, r.coverage_verified, r.opponent, r.phase, r.game_id,
       r.featured_priority, r.reason, r.class_year, r.athlete_id,
       b.name as player, b.position, b.school, b.season as board_season, b.our_rank, b.hidden as player_hidden,
       v.title, v.channel_title, v.published_at::date as uploaded,
       case when v.duration_s is null then null
            else (v.duration_s / 60)::text || ':' || lpad((v.duration_s % 60)::text, 2, '0') end as length,
       'https://www.youtube.com/watch?v=' || r.video_id as watch,
       r.hint_season, r.hint_scope, r.hint_coverage, r.matched_on,
       case when v.video_id is null then 'not checked'
            when not v.available then 'unavailable'
            when v.privacy = 'unlisted' then 'link only'
            when v.embeddable is false then 'no embed'
            else 'ok' end as playback,
       left(v.description, 400) as description,
       r.video_id, r.proposed_at
  from film.review r
  left join film.video_cache v on v.video_id = r.video_id
  left join prospects.board b on b.class_year = r.class_year and b.athlete_id = r.athlete_id
 where r.decision = 'pending'
    or (r.decision = 'approved' and (v.video_id is null or not v.available))   -- approved but broken: look again
 order by b.our_rank nulls last, b.seed_rank, v.published_at desc, r.review_id;

comment on view film.inbox is
  'The review list: set decision to approved or rejected. Empty season / scope / coverage take the hint_ columns on approval.';

-- the inbox writes through to film.review (only the editor's columns)
create or replace function film.inbox_write() returns trigger language plpgsql as $$
begin
  update film.review r set
    decision          = new.decision,
    season            = coalesce(new.season, case when new.decision = 'approved' then r.hint_season end),
    scope             = coalesce(new.scope, case when new.decision = 'approved' then r.hint_scope end),
    coverage          = coalesce(new.coverage, case when new.decision = 'approved' then r.hint_coverage end),
    coverage_verified = coalesce(new.coverage_verified, false),
    opponent          = new.opponent,
    phase             = new.phase,
    game_id           = new.game_id,
    featured_priority = new.featured_priority,
    reason            = new.reason,
    class_year        = new.class_year,
    athlete_id        = new.athlete_id
   where r.review_id = old.review_id;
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

-- ---- what the app may read: approved, playable, not expired, the prospect not hidden ---------------------------------
create or replace view film.published_prospect as
select r.class_year, r.athlete_id, r.review_id, r.video_id, r.season, r.phase, r.opponent, r.game_id, r.scope,
       r.coverage, r.coverage_verified, r.featured_priority,
       v.title, v.channel_title, v.channel_id, v.published_at, v.duration_s,
       (v.privacy = 'public' and coalesce(v.embeddable, false)) as embed,
       coalesce((select jsonb_agg(jsonb_build_object('start_s', m.start_s, 'label', m.label) order by m.start_s)
                   from film.marker m where m.review_id = r.review_id), '[]'::jsonb) as markers
  from film.review r
  join film.video_cache v on v.video_id = r.video_id
  join prospects.board b on b.class_year = r.class_year and b.athlete_id = r.athlete_id
 where r.decision = 'approved'
   and r.athlete_id is not null
   and not b.hidden
   and v.available
   and v.privacy in ('public', 'unlisted')
   and v.expires_at > now();

comment on view film.published_prospect is
  'The approved, playable film of the visible prospects: the only film relation the app role reads.';

grant usage on schema film to league_lab_app;
revoke all on all tables in schema film from league_lab_app;
grant select on film.published_prospect to league_lab_app;
