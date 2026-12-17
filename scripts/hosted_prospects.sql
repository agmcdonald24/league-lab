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
--   * hand columns — Andrew's, in DataGrip as the database owner. The script never writes them (tests/test_prospects_seed.py
--     holds it to that), so a stats refresh cannot overwrite a note:
--       the evaluation   review_status ('unreviewed' → 'draft' → 'published': only a published row's evaluation is on
--                        the page), tier, tier_order (the order within the tier, optional), reason (why, one or two
--                        sentences), risk (what could go wrong), reviewed_on (the day we looked), our_rank (an optional
--                        overall order among the published), notes (longer words);
--       about him        declaration ('declared' | 'returning'; null = not known — his eligibility, kept apart from
--                        whether WE have reviewed him), fp_id, sleeper_id, highlight_url (a YouTube link to his tape);
--       the page         hidden (true takes the row off the page without deleting it).
--     The key (class_year, athlete_id) is the class and the stable player id (ESPN's athlete id); position is the
--     seed's. `updated_at` moves by trigger when a hand column changes, never on the seed's upsert.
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
-- columns added for the editorial layer (the December 2026 audit): the same shape on an older table. All additive, all
-- nullable or defaulted; none is a seed column.
alter table prospects.board add column if not exists tier_order int;
alter table prospects.board add column if not exists reason text;
alter table prospects.board add column if not exists risk text;
alter table prospects.board add column if not exists reviewed_on date;
alter table prospects.board add column if not exists declaration text;
do $$
begin
  if not exists (select 1 from information_schema.columns
                  where table_schema = 'prospects' and table_name = 'board' and column_name = 'review_status') then
    alter table prospects.board add column review_status text not null default 'unreviewed';
    -- once, as the column arrives: a row ranked by hand before there was a status was on the page, so it stays there
    update prospects.board set review_status = 'published' where our_rank is not null;
  end if;
end $$;
alter table prospects.board drop constraint if exists board_tier_order;
alter table prospects.board add constraint board_tier_order check (tier_order is null or tier_order >= 1);
alter table prospects.board drop constraint if exists board_reason_len;
alter table prospects.board add constraint board_reason_len check (reason is null or length(reason) <= 400);
alter table prospects.board drop constraint if exists board_risk_len;
alter table prospects.board add constraint board_risk_len check (risk is null or length(risk) <= 400);
alter table prospects.board drop constraint if exists board_review_status;
alter table prospects.board add constraint board_review_status check (review_status in ('unreviewed', 'draft', 'published'));
alter table prospects.board drop constraint if exists board_declaration;
alter table prospects.board add constraint board_declaration check (declaration is null or declaration in ('declared', 'returning'));
create index if not exists board_class_order on prospects.board (class_year, hidden, our_rank, seed_rank);
drop index if exists prospects.board_our_rank_once;   -- ranks may tie: a hand edit that swaps two rows must not fail half way

comment on table prospects.board is
  'Our board for the next NFL draft class (Iteration 39, DY-7): seed columns from college production (the script''s), hand columns ours (review_status, tier, tier_order, reason, risk, reviewed_on, our_rank, notes, declaration, hidden, fp_id, sleeper_id, highlight_url). The page reads it; the owner edits it.';
comment on column prospects.board.our_rank is 'Our order; ties allowed (then the seed order). null = not ranked: the page shows him in seed order after the ranked.';
comment on column prospects.board.review_status is 'unreviewed | draft | published. Only a published row''s tier, order, reason, risk, rank and notes are on the page; the page counts the published as "N evaluated" and lists everyone else in production order.';
comment on column prospects.board.tier_order is 'The order within the tier, optional (1 first). Rows of a tier without one follow, by our_rank then production.';
comment on column prospects.board.reason is 'Why he is in this tier, in a sentence or two. At most 400 characters.';
comment on column prospects.board.risk is 'What could go wrong, in a sentence or two. At most 400 characters.';
comment on column prospects.board.reviewed_on is 'The day we last looked at him.';
comment on column prospects.board.declaration is 'declared | returning; null = not known. His eligibility, not our review: a declared player can be unreviewed.';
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
     or new.tier_order is distinct from old.tier_order or new.reason is distinct from old.reason
     or new.risk is distinct from old.risk or new.reviewed_on is distinct from old.reviewed_on
     or new.review_status is distinct from old.review_status or new.declaration is distinct from old.declaration then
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
