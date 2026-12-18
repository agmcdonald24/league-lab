-- League Lab / isuckatfantasy — the public pages' publication record (SEO-1; docs/SEO.md § "Publication and IndexNow").
-- Plain SQL, idempotent.
--
-- Three tables in schema `publish`:
--
--   * publish.pages        one row per canonical public path ever published: the content hash of what a reader sees
--                          (public.page.Page.content_hash), when it first appeared, when its content last changed
--                          (the sitemap's <lastmod>), when the nightly last saw it, and when it left (retired_at).
--   * publish.runs         one row per run of scripts/publish_pages.py: counts and the IndexNow outcome.
--   * publish.indexnow_log one row per IndexNow request (a batch of ≤ 10,000 URLs, each attempt).
--
-- The writer is the nightly (GitHub Actions, the one writer of the hosted copy: AGENTS.md rule 2), as the database
-- owner: `scripts/publish_pages.py --apply-sql` runs this file, then the diff. The server reads publish.pages
-- (public/publish.py: lastmods()) with the read-only app role, which gets SELECT and nothing else.
--
-- The schema `publish` is NOT one the sync replaces: scripts/sync_to_hosted.sh drops and restores analytics,
-- analytics_seeds and ops only (and their _prev / _bad twins), so the record survives every nightly.
--
-- Run it as the database owner:
--   hosted:  the nightly does it (LEAGUE_LAB_HOSTED_ADMIN_URL, the Neon owner role)
--   local:   psql "$(uv run python -c 'from league_lab.config import get_settings; print(get_settings().pipeline_dsn())')" \
--                 -v ON_ERROR_STOP=1 -f scripts/hosted_publish.sql

set client_min_messages = warning;    -- a re-run's "already exists, skipping" notices stay out of the nightly's log
create schema if not exists publish;

create table if not exists publish.pages (
  path             text primary key,                -- the canonical path ("/dynasty/rankings/superflex"), never a query
  family           text not null,                   -- registry family: dynasty | prospects | nfl | research | ...
  content_hash     text not null,                   -- sha256 of the page as a reader sees it (Page.content_hash)
  title            text,
  indexable        boolean not null default true,   -- false: rendered noindex, recorded, never submitted as new
  first_published  timestamptz not null,
  last_modified    timestamptz not null,            -- the last time content_hash changed (or the page came back)
  last_seen        timestamptz not null,            -- the last run that found the page
  retired_at       timestamptz,                     -- null = live; set when a run no longer finds the page
  constraint pages_path check (path ~ '^/' and path !~ '[?#]' and length(path) <= 512)
);
create index if not exists pages_live on publish.pages (retired_at, path);

create table if not exists publish.runs (
  id               bigserial primary key,
  started_at       timestamptz not null,
  finished_at      timestamptz,
  mode             text not null,                   -- the IndexNow mode: off | dry | on
  pages_seen       int not null default 0,
  added            int not null default 0,          -- new paths, and retired paths that came back
  changed          int not null default 0,
  retired          int not null default 0,
  unchanged        int not null default 0,
  indexnow_status  text,                            -- off | dry | ok | partial | failed | nothing
  notes            jsonb not null default '{}'::jsonb,
  constraint runs_mode check (mode in ('off', 'dry', 'on'))
);
create index if not exists runs_started on publish.runs (started_at desc);

create table if not exists publish.indexnow_log (
  id               bigserial primary key,
  run_id           bigint references publish.runs (id) on delete cascade,
  at               timestamptz not null default now(),
  url_count        int not null,
  http_status      int,                             -- null: no answer (a network error)
  attempt          int not null default 1,
  response_excerpt text                             -- the first 500 characters of the answer or the error
);
create index if not exists indexnow_log_run on publish.indexnow_log (run_id);

comment on table publish.pages is
  'SEO-1: every canonical public path the nightly has published, its content hash and dates (sitemap lastmod). Written by scripts/publish_pages.py as the owner; read by the API.';
comment on table publish.runs is 'SEO-1: one row per scripts/publish_pages.py run (counts and the IndexNow outcome).';
comment on table publish.indexnow_log is 'SEO-1: one row per IndexNow request attempt.';

-- retention: the newest 400 runs (a year and more of nightlies) and their log rows; pages are kept (a retired row
-- says when a URL went away, which the next submission of the same path needs)
delete from publish.runs r
 using (select id, row_number() over (order by started_at desc) as k from publish.runs) old
 where r.id = old.id and old.k > 400;

grant usage on schema publish to league_lab_app;
grant select on publish.pages, publish.runs, publish.indexnow_log to league_lab_app;
revoke insert, update, delete, truncate, references, trigger on publish.pages, publish.runs, publish.indexnow_log
  from league_lab_app;
