-- League Lab outside rookie rankings and the ISAF consensus (Iteration 39, DY-9; docs/HOSTING.md § "Outside rankings").
-- Plain SQL, idempotent. Run after scripts/hosted_prospects.sql (same schema, `prospects`, never dropped by the sync).
--
-- The load (scripts/prospect_rankings_load.py) reads each snapshot CSV in config/prospect_rankings/ and writes:
--
--   prospects.ranking_sources     one row per provider: its name, kind, formats, attribution. The URL and the
--                                 permission columns are Andrew's: the load never writes them.
--   prospects.source_rankings     one published rank: player key × source × format × draft year × snapshot date.
--                                 Uncapped, as published. A repeat load inserts nothing.
--   prospects.consensus_rankings  the ISAF consensus per player key × format × snapshot × methodology version.
--   prospects.ranking_identity    which ESPN athlete id a snapshot's player is. The load proposes (auto only when
--                                 name, position and school single out one roster athlete); Andrew decides the rest by
--                                 setting athlete_id and status = 'confirmed' (or 'rejected'). A hand decision is
--                                 never overwritten.
--   prospects.ranking_imports     one row per load that wrote something, with its reconciliation report.
--
-- The rankings are keyed by the snapshot's player key (normalised name | position), never by a board row: a ranked
-- player with no board row (not on the season's roster, a transfer to confirm) is kept and shown, not dropped. The
-- link to the board is ranking_identity.athlete_id. Nothing here writes prospects.board; the seed keeps every matched
-- athlete on the board whatever his production (scripts/prospects_seed.py, ranked_ids).
--
-- The app role reads every table here (SELECT only). Two switches, both Andrew's and independent of each other
-- (docs/PROSPECT_RANKINGS_TERMS.md):
--   ranking_sources.public_ok              a provider's own ranks on the public page. Off by default, and it can be
--                                          set only where permission_individual = 'granted' (a constraint).
--   ranking_publication.consensus_public   the ISAF consensus on the public page for a class. A class with no row
--                                          keeps the consensus public (the behaviour before this switch existed).
--
-- Provenance and permission are separate statuses on each provider: provenance_status says the ranks were really
-- read from the provider (unverified → located → spot_checked → reconciled; disputed); permission_individual and
-- permission_consensus say what its terms allow (unknown, requested, granted, restricted, denied). A confirmed
-- provenance is not a permission. The load fills the URL, analyst and status columns from the snapshot's manifest
-- only where they are still empty or at their default: a hand edit is never overwritten.

set client_min_messages = warning;
create schema if not exists prospects;

create table if not exists prospects.ranking_sources (
  source_id         text primary key,                  -- 'draftsharks', 'bigboard', 'fantasytrade', 'freegm', 'ultimatebigboard'
  source_name       text not null,                     -- the provider's own name, shown as is
  ranking_type      text not null,                     -- fantasy_rookie | nfl_draft
  formats           text[] not null,
  is_active         boolean not null default true,
  attribution_text  text,
  -- Andrew's (the load never writes these)
  source_url        text,                              -- the page the ranks were read from
  public_ok         boolean not null default false,    -- true once the provider's terms allow showing its ranks
  permission_note   text,                              -- what the terms say, where, checked when
  updated_at        timestamptz not null default now(),
  constraint ranking_sources_type check (ranking_type in ('fantasy_rookie', 'nfl_draft')),
  constraint ranking_sources_url  check (source_url is null or source_url ~ '^https://')
);

-- DY-12: where each provider's ranks were read, and what is established about them (added in place; idempotent)
alter table prospects.ranking_sources
  add column if not exists url_1qb                text,      -- the 1QB page, where the provider has one of its own
  add column if not exists url_superflex          text,      -- the Superflex page, where the provider has one of its own
  add column if not exists methodology_url        text,
  add column if not exists terms_url              text,
  add column if not exists analyst                text,      -- the named author, where the page names one
  add column if not exists provenance_status      text not null default 'unverified',
  add column if not exists provenance_note        text,
  add column if not exists provenance_checked_on  date,
  add column if not exists permission_individual  text not null default 'unknown',
  add column if not exists permission_consensus   text not null default 'unknown',
  add column if not exists permission_checked_on  date;
do $$ begin
  if not exists (select 1 from pg_constraint where conname = 'ranking_sources_urls') then
    alter table prospects.ranking_sources add constraint ranking_sources_urls check (
      (url_1qb is null or url_1qb ~ '^https://') and (url_superflex is null or url_superflex ~ '^https://')
      and (methodology_url is null or methodology_url ~ '^https://') and (terms_url is null or terms_url ~ '^https://'));
  end if;
  if not exists (select 1 from pg_constraint where conname = 'ranking_sources_provenance') then
    alter table prospects.ranking_sources add constraint ranking_sources_provenance check (
      provenance_status in ('unverified', 'located', 'spot_checked', 'reconciled', 'disputed'));
  end if;
  if not exists (select 1 from pg_constraint where conname = 'ranking_sources_permission') then
    alter table prospects.ranking_sources add constraint ranking_sources_permission check (
      permission_individual in ('unknown', 'requested', 'granted', 'restricted', 'denied')
      and permission_consensus in ('unknown', 'requested', 'granted', 'restricted', 'denied'));
  end if;
  -- a provider's own ranks go public only with its permission on record
  if not exists (select 1 from pg_constraint where conname = 'ranking_sources_public_needs_permission') then
    alter table prospects.ranking_sources add constraint ranking_sources_public_needs_permission check (
      not public_ok or permission_individual = 'granted');
  end if;
end $$;
comment on column prospects.ranking_sources.public_ok is
  'Andrew''s switch: this provider''s own ranks on the public page. Needs permission_individual = granted.';
comment on column prospects.ranking_sources.provenance_status is
  'Were the ranks really read from this provider? A confirmed provenance is not a permission to publish.';

-- DY-12: the public switch for the ISAF consensus, per class, independent of each provider's public_ok
create table if not exists prospects.ranking_publication (
  draft_year        int primary key,
  consensus_public  boolean not null default true,
  note              text,
  updated_by        text,
  updated_at        timestamptz not null default now()
);
comment on table prospects.ranking_publication is
  'Whether the ISAF consensus for a class is on the public page. No row: public (as before the switch). '
  'Independent of ranking_sources.public_ok, which governs each provider''s own ranks.';
create or replace function prospects.ranking_publication_touch() returns trigger language plpgsql as $$
begin
  new.updated_at := now();
  new.updated_by := coalesce(new.updated_by, current_user);
  return new;
end $$;
drop trigger if exists ranking_publication_touch on prospects.ranking_publication;
create trigger ranking_publication_touch before insert or update on prospects.ranking_publication
  for each row execute function prospects.ranking_publication_touch();

create table if not exists prospects.source_rankings (
  draft_year          int not null,
  player_key          text not null,                   -- normalised name | position ('jeremiahsmith|WR')
  source_id           text not null references prospects.ranking_sources (source_id),
  ranking_format      text not null,
  snapshot_date       date not null,
  overall_rank        int not null,                    -- as published, uncapped
  source_board_depth  int,                             -- how many the source ranked in that format at collection
  player_name         text not null,                   -- as the snapshot names him
  position            text not null,
  school              text,
  ingested_at         timestamptz not null default now(),
  primary key (draft_year, player_key, source_id, ranking_format, snapshot_date),
  constraint source_rankings_format check (ranking_format in ('1qb', 'superflex', 'nfl_draft')),
  constraint source_rankings_rank   check (overall_rank >= 1),
  constraint source_rankings_pos    check (position in ('QB', 'RB', 'WR', 'TE'))
);
create index if not exists source_rankings_latest on prospects.source_rankings (draft_year, snapshot_date desc);

create table if not exists prospects.consensus_rankings (
  draft_year              int not null,
  player_key              text not null,
  snapshot_date           date not null,
  ranking_format          text not null,
  methodology_version     text not null,
  consensus_rank          int,                         -- null: no applicable source ranks him in this format
  consensus_score         numeric(8, 4) not null,      -- the capped mean (the order's first key)
  source_count            int not null,                -- the sources that rank him
  available_source_count  int not null,                -- the sources that apply to the format
  best_source_rank        int,
  worst_source_rank       int,
  rank_standard_deviation numeric(8, 2),
  computed_at             timestamptz not null default now(),
  primary key (draft_year, player_key, ranking_format, snapshot_date, methodology_version),
  constraint consensus_format check (ranking_format in ('1qb', 'superflex')),
  constraint consensus_rank   check (consensus_rank is null or consensus_rank >= 1),
  constraint consensus_count  check (source_count between 0 and available_source_count)
);

create table if not exists prospects.ranking_identity (
  draft_year   int not null,
  player_key   text not null,
  player_name  text not null,
  position     text not null,
  school       text,
  athlete_id   text,                                   -- the ESPN athlete id (prospects.board's key); null: not decided
  status       text not null,
  note         text,
  decided_by   text,
  decided_at   timestamptz,
  updated_at   timestamptz not null default now(),
  primary key (draft_year, player_key),
  constraint ranking_identity_status check (status in ('auto', 'school_differs', 'ambiguous', 'unmatched', 'confirmed', 'rejected')),
  constraint ranking_identity_linked check (status not in ('auto', 'confirmed') or athlete_id is not null),
  constraint ranking_identity_id     check (athlete_id is null or athlete_id ~ '^[0-9]{1,12}$')
);
comment on table prospects.ranking_identity is
  'Which athlete a ranked name is. auto = name, position and school agree on one roster athlete. To decide one: set athlete_id and status = confirmed, or status = rejected. The load never overwrites confirmed or rejected.';

-- a hand decision is stamped (DataGrip's edit is enough)
create or replace function prospects.ranking_identity_touch() returns trigger language plpgsql as $$
begin
  new.updated_at := now();
  if new.status in ('confirmed', 'rejected') and new.status is distinct from old.status then
    new.decided_at := now();
    new.decided_by := coalesce(new.decided_by, current_user);
  end if;
  return new;
end $$;
drop trigger if exists ranking_identity_touch on prospects.ranking_identity;
create trigger ranking_identity_touch before update on prospects.ranking_identity
  for each row execute function prospects.ranking_identity_touch();

create table if not exists prospects.ranking_imports (
  id            bigserial primary key,
  draft_year    int not null,
  snapshot_date date not null,
  file          text not null,
  players       int not null,
  observations  int not null,                          -- source ranks inserted by this load (0 on a repeat)
  consensus     int not null,
  methodology   text not null,
  report        text,                                  -- the reconciliation report (Markdown)
  loaded_at     timestamptz not null default now()
);
-- DY-12: the file's checksum and its manifest (sources, collection, methodology, permitted use, validation)
alter table prospects.ranking_imports
  add column if not exists sha256    text,
  add column if not exists manifest  jsonb;

-- what is left to decide, best ranked first
create or replace view prospects.ranking_identity_todo as
select i.draft_year, i.player_key, i.player_name, i.position, i.school, i.status, i.note, i.athlete_id,
       sf.consensus_rank as rank_superflex, q.consensus_rank as rank_1qb
  from prospects.ranking_identity i
  left join lateral (select consensus_rank from prospects.consensus_rankings c
                      where c.draft_year = i.draft_year and c.player_key = i.player_key and c.ranking_format = 'superflex'
                      order by snapshot_date desc limit 1) sf on true
  left join lateral (select consensus_rank from prospects.consensus_rankings c
                      where c.draft_year = i.draft_year and c.player_key = i.player_key and c.ranking_format = '1qb'
                      order by snapshot_date desc limit 1) q on true
 where i.status in ('school_differs', 'ambiguous', 'unmatched')
 order by least(coalesce(sf.consensus_rank, 999), coalesce(q.consensus_rank, 999));

grant usage on schema prospects to league_lab_app;
grant select on prospects.ranking_sources, prospects.source_rankings, prospects.consensus_rankings,
                prospects.ranking_identity, prospects.ranking_publication to league_lab_app;
revoke insert, update, delete, truncate, references, trigger on prospects.ranking_sources, prospects.source_rankings,
       prospects.consensus_rankings, prospects.ranking_identity, prospects.ranking_imports,
       prospects.ranking_publication from league_lab_app;
