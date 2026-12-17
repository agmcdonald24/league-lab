-- League Lab franchise snapshots (docs/DYNASTY.md § 10; src/league_lab/value_snapshots.py; the writer
-- scripts/franchise_snapshot.py; the reader api/league_lab_api/dynasty.py). Plain SQL, idempotent.
--
-- One table, franchise.snapshots: one row per league, valuation format and day on which something had moved — every
-- roster's balance sheet (player value, draft capital as a min–max range, coverage, ranks) and every asset's price
-- that day (owned players, unspent picks, the last two drafts' selections). The Dynasty screen's dated changes and
-- its two-date rebuild comparison read these rows and nothing else: the value file is rebuilt in place upstream and
-- rosters move, so a day that was not written down cannot be rebuilt later — and never is (a past price is not
-- reconstructed from a current one).
--
--   * `taken_on`      the day the snapshot was first written; `last_seen_on` the last night the recorder found the
--                     same content (same value file, same owners): an unchanged night moves this date, not a new row.
--   * `content_key`   a hash of everything but the day (value_snapshots.content_key).
--   * `scale`         the valuation scale the numbers are on (value_snapshots.SCALE); two snapshots are compared only
--                     when league, format and scale all match.
--   * `snapshot`      the whole snapshot as JSON (≤ 256 KB, checked here; a 12-team league ≈ 35 KB).
--
-- Size: one league writes at most one row a day and in practice one a week (the value file is rebuilt weekly) plus one
-- per day a roster moved: ≈ 150 rows × 35 KB ≈ 5 MB a league-year before TOAST compression. Rows older than three
-- years are pruned below.
--
-- The schema `franchise` is NOT one the sync replaces: scripts/sync_to_hosted.sh drops and restores analytics,
-- analytics_seeds and ops only — so the rows survive every nightly. ONE writer: the nightly's recorder, as the owner.
-- The read-only app role gets SELECT and nothing else.
--
-- Run it as the database owner:
--   hosted:  psql "$LEAGUE_LAB_HOSTED_ADMIN_URL" -v ON_ERROR_STOP=1 -q --single-transaction -f scripts/hosted_franchise.sql
--            (the sync's franchise block runs it every night, then scripts/franchise_snapshot.py)
--   local:   psql "$(uv run python -c 'from league_lab.config import get_settings; print(get_settings().pipeline_dsn())')" \
--                 -v ON_ERROR_STOP=1 -f scripts/hosted_franchise.sql

set client_min_messages = warning;    -- a re-run's "already exists, skipping" notices stay out of the nightly's log
create schema if not exists franchise;

create table if not exists franchise.snapshots (
  league_key    text not null,
  flavour       text not null,                  -- the valuation format: '1qb' | 'sf'
  taken_on      date not null,
  last_seen_on  date not null,
  scale         text not null,
  scrape_date   date,                           -- the value file's own date
  content_key   text not null,
  teams         int not null,
  snapshot      jsonb not null,
  recorded_at   timestamptz not null default now(),
  primary key (league_key, flavour, taken_on),
  constraint snapshots_league_key  check (league_key ~ '^[0-9]{1,24}$'),
  constraint snapshots_flavour     check (flavour in ('1qb', 'sf')),
  constraint snapshots_scale       check (scale ~ '^[a-z0-9._-]{1,48}$'),
  constraint snapshots_seen        check (last_seen_on >= taken_on),
  constraint snapshots_teams       check (teams between 1 and 64),
  constraint snapshots_object      check (jsonb_typeof(snapshot) = 'object'),
  constraint snapshots_size        check (octet_length(snapshot::text) <= 262144)
);

comment on table franchise.snapshots is
  'Dated franchise balance sheets and asset prices per league and valuation format (docs/DYNASTY.md § 10): the Dynasty screen''s dated changes read it. Written by scripts/franchise_snapshot.py only.';

do $$
begin
  if exists (select 1 from pg_roles where rolname = 'league_lab_app') then
    grant usage on schema franchise to league_lab_app;
    grant select on franchise.snapshots to league_lab_app;
    revoke insert, update, delete, truncate, references, trigger on franchise.snapshots from league_lab_app;
  end if;
end $$;

-- Retention: three years of dated changes.
delete from franchise.snapshots where last_seen_on < current_date - interval '3 years';
