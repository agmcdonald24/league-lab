-- League Lab prospect board (Iteration 39, DY-7; docs/DYNASTY.md § 4b, docs/HOSTING.md § "The prospect board"). Plain SQL,
-- idempotent.
--
-- One table, prospects.board: one row per draft class and college player — **our** board for the next NFL draft
-- class, seeded from college production (scripts/prospects_seed.py: cfbfastR-data's rosters and play-level stats,
-- CC BY 4.0) and ranked by hand. Two kinds of column:
--
--   * seed columns — the script's. Name, school, class year, position, height and weight, the season's counting stats,
--     the half-PPR points, the seed rank. The script replaces them on every run (upsert on the key) and touches nothing
--     else; a player who leaves the source stays (his hand columns may hold work) with the seed he had.
--   * hand columns — Andrew's, in DataGrip as the database owner: our_rank, tier, notes, hidden, fp_id, sleeper_id,
--     highlight_url (a YouTube link to his tape, embedded on the page when a row is opened).
--     The script never writes them. `updated_at` moves by trigger when one of them changes, so the page can say when
--     the board was last ranked. `hidden` takes a row off the page without deleting it.
--
-- The schema `prospects` is NOT one the sync replaces: scripts/sync_to_hosted.sh drops and restores analytics,
-- analytics_seeds and ops only, then runs this file — so the rows survive every nightly. The read-only app role gets
-- SELECT on the two tables and nothing else: the API reads, the owner writes.
--
-- Run it as the database owner:
--   hosted:  the sync does it every night (LEAGUE_LAB_HOSTED_ADMIN_URL, the Neon owner role)
--   local:   psql "$(uv run python -c 'from league_lab.config import get_settings; print(get_settings().pipeline_dsn())')" \
--                 -v ON_ERROR_STOP=1 -f scripts/hosted_prospects.sql

set client_min_messages = warning;    -- a re-run's "already exists, skipping" notices stay out of the nightly's log
create schema if not exists prospects;

create table if not exists prospects.board (
  class_year    int not null,
  athlete_id    text not null,                    -- the ESPN athlete id (cfbfastR-data's key); never a name
  -- seed columns (scripts/prospects_seed.py writes these and only these)
  first_name    text not null,
  last_name     text not null,
  name          text not null,
  position      text not null,
  school        text not null,
  conference    text,
  level         text,                             -- FBS | FCS | other, from the school's conference; null when unknown
  year          int not null,                     -- the class year the roster file carries: 2 SO, 3 JR, 4 SR
  year_word     text not null,
  eligible      text not null,                    -- 'yes' (JR, SR) | 'if redshirted' (SO)
  height_in     int,
  weight_lb     int,
  headshot_url  text,
  season        int not null,                     -- the college season the stats are from (the class year − 1)
  games         int not null default 0,
  pass_cmp      int not null default 0,
  pass_att      int not null default 0,
  pass_yds      int not null default 0,
  pass_td       int not null default 0,
  pass_int      int not null default 0,
  rush_att      int not null default 0,
  rush_yds      int not null default 0,
  rush_td       int not null default 0,
  rec           int not null default 0,
  rec_yds       int not null default 0,
  rec_td        int not null default 0,
  points        numeric(8, 2) not null default 0, -- the season's half-PPR points (league_lab.prospects.SCORING)
  ppg           numeric(6, 2),
  seed_rank     int not null,
  seed_pos_rank int not null,
  seeded_at     timestamptz not null default now(),
  -- hand columns (Andrew's; the seed never writes them)
  our_rank      int,                              -- our board's order; null = not ranked yet (the page shows the seed order)
  tier          text,                             -- a short word or number of ours: '1', 'A', 'day two', ...
  notes         text,                             -- what we think, in plain words (shown on the page)
  hidden        boolean not null default false,   -- true: off the page, row kept
  fp_id         text,                             -- FantasyPros id, once his rookie-page row exists (links the two boards)
  sleeper_id    text,                             -- Sleeper id, once he is in Sleeper's player list (after the NFL draft)
  highlight_url text,                             -- a YouTube link (or the 11-character video id) to his highlight tape
  updated_at    timestamptz,                      -- the last change to a hand column (trigger below)
  updated_by    text,
  primary key (class_year, athlete_id),
  constraint board_class_year  check (class_year between 2020 and 2100),
  constraint board_position    check (position in ('QB', 'RB', 'WR', 'TE')),
  constraint board_year        check (year between 1 and 4),
  constraint board_level       check (level is null or level in ('FBS', 'FCS', 'other')),
  constraint board_eligible    check (eligible in ('yes', 'if redshirted')),
  constraint board_our_rank    check (our_rank is null or our_rank >= 1),
  constraint board_tier_len    check (tier is null or length(tier) <= 24),
  constraint board_notes_len   check (notes is null or length(notes) <= 2000),
  constraint board_fp_id       check (fp_id is null or fp_id ~ '^[0-9]{1,12}$'),
  constraint board_sleeper_id  check (sleeper_id is null or sleeper_id ~ '^[0-9]{1,12}$'),
  constraint board_highlight   check (highlight_url is null or (length(highlight_url) <= 200 and
                                      highlight_url ~ '^(https://(www\.|m\.)?(youtube\.com|youtu\.be)/|[A-Za-z0-9_-]{11}$)'))
);
-- a column added after the table first shipped (2026-12-16, the highlight tapes): the same shape on an older table
alter table prospects.board add column if not exists highlight_url text;
alter table prospects.board drop constraint if exists board_highlight;
alter table prospects.board add constraint board_highlight check (highlight_url is null or (length(highlight_url) <= 200 and
  highlight_url ~ '^(https://(www\.|m\.)?(youtube\.com|youtu\.be)/|[A-Za-z0-9_-]{11}$)'));
-- SEO-1 (2026-12-18): our rookie rankings per league format — hand columns like our_rank, filled in DataGrip. Ten or more
-- rows of a class with one → the public page /dynasty/rookie-rankings/<class>/1qb (or /superflex) exists and is in the
-- sitemap the next night (api/league_lab_api/public/dynasty_pages.py). Additive and nullable: nothing existing changes.
alter table prospects.board add column if not exists rank_1qb int;
alter table prospects.board add column if not exists rank_sf int;
alter table prospects.board drop constraint if exists board_rank_1qb;
alter table prospects.board add constraint board_rank_1qb check (rank_1qb is null or rank_1qb >= 1);
alter table prospects.board drop constraint if exists board_rank_sf;
alter table prospects.board add constraint board_rank_sf check (rank_sf is null or rank_sf >= 1);
comment on column prospects.board.rank_1qb is 'Our rookie rank for one-quarterback leagues; null = not ranked. Ten or more in a class publish /dynasty/rookie-rankings/<class>/1qb.';
comment on column prospects.board.rank_sf is 'Our rookie rank for superflex leagues; null = not ranked. Ten or more in a class publish /dynasty/rookie-rankings/<class>/superflex.';
create index if not exists board_class_order on prospects.board (class_year, hidden, our_rank, seed_rank);
drop index if exists prospects.board_our_rank_once;   -- ranks may tie: a hand edit that swaps two rows must not fail half way

comment on table prospects.board is
  'Our board for the next NFL draft class (Iteration 39, DY-7): seed columns from college production (the script''s), hand columns ours (our_rank, rank_1qb, rank_sf, tier, notes, hidden, fp_id, sleeper_id, highlight_url). The page reads it; the owner edits it.';
comment on column prospects.board.our_rank is 'Our order; ties allowed (then the seed order). null = not ranked: the page shows him in seed order after the ranked.';
comment on column prospects.board.notes is 'Plain words, shown on the page. At most 2000 characters.';
comment on column prospects.board.hidden is 'true takes the row off the page; the row stays.';
comment on column prospects.board.highlight_url is 'A YouTube link to his highlight tape (youtube.com/watch?v=…, youtu.be/…, a Short) or the 11-character video id. The page embeds it when his row is opened. Nothing else.';

-- updated_at moves when a hand column changes (never on the seed's upsert)
create or replace function prospects.board_touch() returns trigger language plpgsql as $$
begin
  if new.our_rank is distinct from old.our_rank or new.tier is distinct from old.tier
     or new.notes is distinct from old.notes or new.hidden is distinct from old.hidden
     or new.fp_id is distinct from old.fp_id or new.sleeper_id is distinct from old.sleeper_id
     or new.highlight_url is distinct from old.highlight_url
     or new.rank_1qb is distinct from old.rank_1qb or new.rank_sf is distinct from old.rank_sf then
    new.updated_at := now();
    if new.updated_by is not distinct from old.updated_by then
      new.updated_by := current_user;
    end if;
  end if;
  return new;
end $$;
drop trigger if exists board_touch on prospects.board;
create trigger board_touch before update on prospects.board for each row execute function prospects.board_touch();

-- one row per seed run: what was read and how many rows it wrote (the page's "seeded on" line)
create table if not exists prospects.seed_runs (
  id            bigserial primary key,
  class_year    int not null,
  season        int not null,
  rows          int not null,
  inserted      int not null,
  updated       int not null,
  source        text not null,
  rosters_file  text,
  stats_file    text,
  seeded_at     timestamptz not null default now()
);
create index if not exists seed_runs_class on prospects.seed_runs (class_year, seeded_at desc);
delete from prospects.seed_runs r
 using (select id, row_number() over (partition by class_year order by seeded_at desc) as k from prospects.seed_runs) old
 where r.id = old.id and old.k > 60;

grant usage on schema prospects to league_lab_app;
grant select on prospects.board, prospects.seed_runs to league_lab_app;
revoke insert, update, delete, truncate, references, trigger on prospects.board, prospects.seed_runs from league_lab_app;
