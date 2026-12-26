-- League Lab prospect board (Iteration 39, DY-7; docs/DYNASTY.md § 4b, docs/HOSTING.md § "The prospect board"). Plain SQL,
-- idempotent.
--
-- One table, prospects.board: one row per draft class and college player — **our** board for the next NFL draft
-- class, seeded from college production (scripts/prospects_seed.py: cfbfastR-data's rosters and play-level stats,
-- CC BY 4.0) and ranked by hand. Two kinds of column:
--
--   * seed columns — the script's. Name, school, class year, position, height and weight, the season's counting stats,
--     the half-PPR points, the seed rank, and where the line comes from (stats_source: ESPN's box scores, or the
--     play-level file when his team's games have none; one source and one game window per row; unknown = null, never 0).
--     The script replaces them on every run (upsert on the key) and touches nothing else; a player who leaves the source
--     stays (his hand columns may hold work) with the seed he had.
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
  games         int,                              -- the games of the line below (stats_source); null = no line, never 0
  pass_cmp      int,
  pass_att      int,
  pass_yds      int,
  pass_td       int,
  pass_int      int,
  rush_att      int,
  rush_yds      int,
  rush_td       int,
  rec           int,
  rec_yds       int,
  rec_td        int,
  points        numeric(8, 2),                    -- that line's half-PPR points (league_lab.prospects.SCORING)
  ppg           numeric(6, 2),
  seed_rank     int,                              -- the box-score rows by points; null = no box-score season
  seed_pos_rank int,
  stats_source  text,                             -- 'box' (ESPN's box scores) | 'play' (the play-level file) | null
  team_games    int,                              -- his team's completed games, and how many of them have a box score
  box_games     int,
  play_line     jsonb,                            -- the play file's yards and games, for the college comparisons only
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
-- 2026-12-26: one source per season line, and unknown is null (an older table: the same shape). The seed that runs next
-- replaces every line; until it has, stats_source is null and the counts are the play file's.
alter table prospects.board add column if not exists stats_source text;
alter table prospects.board add column if not exists team_games int;
alter table prospects.board add column if not exists box_games int;
alter table prospects.board add column if not exists play_line jsonb;
alter table prospects.board drop constraint if exists board_stats_source;
alter table prospects.board add constraint board_stats_source check (stats_source is null or stats_source in ('box', 'play'));
do $$
declare c text;
begin
  foreach c in array array['games', 'pass_cmp', 'pass_att', 'pass_yds', 'pass_td', 'pass_int', 'rush_att', 'rush_yds',
                           'rush_td', 'rec', 'rec_yds', 'rec_td', 'points', 'seed_rank', 'seed_pos_rank'] loop
    execute format('alter table prospects.board alter column %I drop not null, alter column %I drop default', c, c);
  end loop;
end $$;
create index if not exists board_class_order on prospects.board (class_year, hidden, our_rank, seed_rank);
drop index if exists prospects.board_our_rank_once;   -- ranks may tie: a hand edit that swaps two rows must not fail half way

comment on table prospects.board is
  'Our board for the next NFL draft class (Iteration 39, DY-7): seed columns from college production (the script''s), hand columns ours (our_rank, tier, notes, hidden, fp_id, sleeper_id, highlight_url). The page reads it; the owner edits it.';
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
     or new.highlight_url is distinct from old.highlight_url then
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

-- ---- DY-11: college schedules, box lines and game-time rosters (docs/COLLEGE_FILM.md § 1) --------------------------
-- Written by scripts/college_games_load.py (the owner, every night, before the film scan) from sportsdataverse's
-- cfbfastR-cfb-data (CC BY 4.0): every game of every division (upcoming included), one box line per athlete and game
-- (passing, rushing and receiving categories combined; a category with no row is null, a 0 is a real zero), and the
-- school at game time for the athletes on the board. Upserted by ESPN id; a failed file never deletes a season's rows.
-- updated_at moves only when a row's content changes (the film scan retries its matches when the schedule moves).
create table if not exists prospects.college_game (
  game_id      text primary key,
  season       int not null,
  week         int,
  season_type  text not null,
  phase        text not null,
  kickoff_at   timestamptz,
  game_date    date,                              -- the America/New_York date of the kickoff (Jan 1 00:30Z → Dec 31)
  neutral      boolean not null default false,
  completed    boolean not null default false,
  status       text not null,                     -- 'final' | 'scheduled' | the source's word (postponed, canceled)
  home_id      text not null,
  home_school  text not null,
  away_id      text not null,
  away_school  text not null,
  home_points  int,
  away_points  int,
  round_words  text,                              -- 'CFP Quarterfinal · Cotton Bowl', 'Big Ten Championship'; else null
  updated_at   timestamptz not null default now(),
  constraint college_game_type  check (season_type in ('regular', 'postseason')),
  constraint college_game_phase check (phase in ('regular', 'post'))
);
create index if not exists college_game_home on prospects.college_game (season, home_id);
create index if not exists college_game_away on prospects.college_game (season, away_id);

create table if not exists prospects.college_player_game (
  game_id     text not null,
  athlete_id  text not null,                      -- the ESPN athlete id; never a name
  season      int not null,
  team_id     text,
  pass_cmp    int, pass_att int, pass_yds int, pass_td int, pass_int int,
  rush_att    int, rush_yds int, rush_td int, rush_long int,
  rec         int, rec_yds int, rec_td int, rec_long int,
  targets     int,                                -- not in the source: always null today
  updated_at  timestamptz not null default now(),
  primary key (game_id, athlete_id)
);
create index if not exists college_player_game_athlete on prospects.college_player_game (athlete_id, season);

create table if not exists prospects.college_roster_game (
  game_id     text not null,
  athlete_id  text not null,
  season      int not null,
  team_id     text not null,
  primary key (game_id, athlete_id)
);
create index if not exists college_roster_game_athlete on prospects.college_roster_game (athlete_id, season);

create table if not exists prospects.college_ingest (
  id      bigserial primary key,
  season  int not null,
  file    text not null,                          -- the URL (or the local path an environment variable named)
  rows    int not null default 0,
  ok      boolean not null,
  words   text,                                   -- '3831 games, 12 changed' | the failure
  ran_at  timestamptz not null default now()
);
create index if not exists college_ingest_season on prospects.college_ingest (season, ran_at desc);
delete from prospects.college_ingest where ran_at < now() - interval '90 days';

comment on table prospects.college_game is 'DY-11: every college game of a season (cfbfastR-cfb-data cfb_schedules, CC BY 4.0), upcoming included. ESPN ids as text.';
comment on table prospects.college_player_game is 'DY-11: one box line per athlete and game (passing, rushing, receiving combined). A category with no row is null, never 0.';
comment on table prospects.college_roster_game is 'DY-11: the school at game time (cfbfastR-cfb-data game_rosters) for athletes on prospects.board. Membership, never participation.';

-- The app's read: one row per (board class_year, athlete, season, game) of every team the athlete was on that season
-- (his main game-time roster team and the team of his box lines), his box line left-joined. status: completed with a box line → played;
-- completed without → no_stats (participation unknown — never a zero, never a DNP); not completed → upcoming. 'dnp'
-- needs a source that says so: none today (game_rosters' did_not_play is false on every row).
create or replace view prospects.game_log as
with ath as (
  select distinct class_year, athlete_id from prospects.board
), team_season as (
  -- his game-time roster team(s): the team(s) with the most roster games that season (a stray row — an athlete listed
  -- for a second team in one game, which the file has a few of — does not pull that team's schedule in) ...
  select athlete_id, season, team_id
    from (select athlete_id, season, team_id, count(*) as n, max(count(*)) over (partition by athlete_id, season) as m
            from prospects.college_roster_game group by athlete_id, season, team_id) r
   where n = m
  union
  -- ... and the team of every box line he has (the only source when no roster row exists)
  select athlete_id, season, team_id from prospects.college_player_game where team_id is not null
), sides as (
  -- each game once per side (an equality join: an "in (home_id, away_id)" join scans season × season)
  select game_id, season, home_id as team_id, true as is_home from prospects.college_game
  union all
  select game_id, season, away_id, false from prospects.college_game
), lines as (
  select distinct on (a.class_year, a.athlete_id, g.season, g.game_id)
         a.class_year, a.athlete_id, g.season, g.game_id, g.week, g.phase, g.round_words, g.kickoff_at, g.game_date,
         t.team_id, s.is_home, g.neutral, g.completed,
         g.home_id, g.home_school, g.away_id, g.away_school, g.home_points, g.away_points,
         p.game_id is not null as has_box,
         p.pass_cmp, p.pass_att, p.pass_yds, p.pass_td, p.pass_int, p.rush_att, p.rush_yds, p.rush_td, p.rush_long,
         p.rec, p.rec_yds, p.rec_td, p.rec_long, p.targets
    from ath a
    join team_season t on t.athlete_id = a.athlete_id
    join sides s on s.season = t.season and s.team_id = t.team_id
    join prospects.college_game g on g.game_id = s.game_id
    left join prospects.college_player_game p on p.game_id = g.game_id and p.athlete_id = a.athlete_id
   order by a.class_year, a.athlete_id, g.season, g.game_id, (p.team_id is not distinct from t.team_id) desc, t.team_id
)
select class_year, athlete_id, season, game_id, week, phase, round_words, kickoff_at, game_date,
       team_id,
       case when is_home then home_school else away_school end as school,
       case when is_home then away_id else home_id end as opponent_id,
       case when is_home then away_school else home_school end as opponent,
       case when neutral then 'neutral' when is_home then 'home' else 'away' end as home_away,
       case when is_home then home_points else away_points end as team_points,
       case when is_home then away_points else home_points end as opp_points,
       case when not completed or home_points is null or away_points is null then null
            when (case when is_home then home_points - away_points else away_points - home_points end) > 0 then 'W'
            when home_points = away_points then 'T' else 'L' end as result,
       completed,
       case when not completed then 'upcoming' when has_box then 'played' else 'no_stats' end as status,
       pass_cmp, pass_att, pass_yds, pass_td, pass_int, rush_att, rush_yds, rush_td, rush_long,
       rec, rec_yds, rec_td, rec_long, targets
  from lines;
comment on view prospects.game_log is 'DY-11: the prospect game log (docs/COLLEGE_FILM.md § 1). status played | no_stats | upcoming (| dnp: no source today). Stats null when no box line.';

grant select on prospects.game_log, prospects.college_ingest to league_lab_app;
revoke all on prospects.college_game, prospects.college_player_game, prospects.college_roster_game from league_lab_app;
revoke insert, update, delete, truncate, references, trigger on prospects.college_ingest from league_lab_app;
