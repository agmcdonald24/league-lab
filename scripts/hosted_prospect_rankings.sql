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
-- The app role reads every table here (SELECT only). Whether a provider's individual ranks are shown publicly is the
-- API's setting LEAGUE_LAB_PROSPECT_SOURCES_PUBLIC, off until each provider's terms are checked
-- (docs/PROSPECT_RANKINGS_TERMS.md).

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
                prospects.ranking_identity to league_lab_app;
revoke insert, update, delete, truncate, references, trigger on prospects.ranking_sources, prospects.source_rankings,
       prospects.consensus_rankings, prospects.ranking_identity, prospects.ranking_imports from league_lab_app;
