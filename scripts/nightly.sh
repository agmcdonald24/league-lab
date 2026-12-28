#!/usr/bin/env bash
# shellcheck disable=SC2016,SC2329  # steps run through run_step; the backticks are Markdown
# The nightly pipeline (plan B6 / I-01). One script for every machine: GitHub Actions runs it
# (.github/workflows/nightly.yml) against a throwaway Postgres, the Mac runs it through
# scripts/refresh.sh (launchd 08:00), and anyone can run it by hand.
# One writer (Wave H): only GitHub Actions publishes to the hosted copy. Anywhere else the night builds the
# local database and skips sync-hosted, unless LEAGUE_LAB_MAC_WRITES_HOSTED=1 (docs/HOSTING.md § 5).
#
#   migrate → restore state (a fresh database takes the backtests, the frozen projection record, the
#     drift history and last night's lineups from the hosted copy; the record also from the archive)
#   → replay the archive (data/raw: Sleeper, nflverse history, nflverse current season; --offline)
#   → live fetch (Sleeper, nflverse current season; conditional requests)
#   → dbt build → backtests (only when missing or made by another model version)
#   → project (projection v2, then the lineups solved on it) → Sleeper's projections (E1) → save the record
#   → projection + lineup marts → drift
#   → backup (NIGHTLY_BACKUP=1) → hosted sync (when LEAGUE_LAB_HOSTED_ADMIN_URL is set)
#
# Usage:  scripts/nightly.sh           the nightly run
#         scripts/nightly.sh --full    also re-check every historical NFL season live (monthly audit;
#                                      conditional requests, so unchanged files cost one round trip)
# Environment (anything not already set is read from .env, the way the app reads it):
#   NIGHTLY_SLEEPER_OFFLINE=1   no live Sleeper fetch: league data stays as archived (sandboxes
#                               without api.sleeper.app). The replay must then succeed.
#   NIGHTLY_BACKUP=1            pg_dump into backups/ after the build (refresh.sh sets it on the Mac)
#   NIGHTLY_BACKTESTS=1         recompute both backtests even when present (backtest-v2 takes minutes)
#   NIGHTLY_WEATHER_OFFLINE=1   no live Open-Meteo fetch (sandboxes without api.open-meteo.com)
#   NIGHTLY_DBT_EXCLUDE='<dbt selector>'   leave models out of the full dbt build; their tables stay as they are
#                               (a sandbox clone without the play-by-play tables: 'source:raw.nfl_pbp
#                               source:raw.nfl_pbp_participation stg_nflverse__pbp+1 stg_nflverse__pbp_participation+1
#                               bridge_play_participation+1 int_play_context_long+1')
#   LEAGUE_LAB_HOSTED_ADMIN_URL, LEAGUE_LAB_HOSTED_APP_PASSWORD   the hosted copy: restore-state reads it on every
#                               machine; sync-hosted publishes to it at the end on GitHub Actions only
#   LEAGUE_LAB_MAC_WRITES_HOSTED=1   this machine publishes too (the fallback while Actions is down; never both)
#
# Failure policy. A failed live fetch does not stop the run: the loaders keep the previous good
# data of a failed partition (here: the archive replayed a minute earlier), so the rest of the night
# still builds and publishes, and the run exits 1 at the end naming the step. Without an archive
# (first run, lost cache) there is no previous copy, so a failed live fetch stops the night.
# Anything after the ingest (dbt build, backtests, project, the projection marts, the sync) stops
# the run at once, so a half-built night never reaches the hosted copy; it keeps yesterday's.
# (Drift, the backup, and `project` when an earlier board exists are reported like a failed live
# fetch: the night publishes.)
# Exit codes: 0 every step ok · 1 a step failed (named on the last line) · 2 Postgres is not
# reachable · 3 another run holds the lock · 64 bad arguments.
# Everything is appended to logs/nightly.log (and printed).
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
[ -x /opt/homebrew/opt/postgresql@17/bin/psql ] && export PATH="/opt/homebrew/opt/postgresql@17/bin:$PATH"
export PATH="/opt/homebrew/bin:$HOME/.local/bin:$PATH"

FULL=0
for arg in "$@"; do
  case "$arg" in
    --full) FULL=1 ;;
    -h|--help) sed -n '3,44p' "$0"; exit 0 ;;
    *) echo "nightly.sh: unknown argument: $arg (see --help)" >&2; exit 64 ;;
  esac
done

mkdir -p logs .state
exec > >(tee -a logs/nightly.log) 2>&1
T_START=$(date +%s)
echo "=== $(date '+%F %T %Z') nightly start (code $(git rev-parse --short HEAD 2>/dev/null || echo '?'), host $(hostname -s 2>/dev/null || hostname)) ==="

# --- one writer (AGENTS.md rule 2) ---------------------------------------------------------------
# The same lock scripts/refresh.sh always took, now with the owner's pid so a lock left by a killed
# run is recognised as stale instead of blocking every later night.
LOCK="$ROOT/.state/refresh.lock"
if ! mkdir "$LOCK" 2>/dev/null; then
  holder="$(cat "$LOCK/pid" 2>/dev/null || true)"
  if [ -n "$holder" ] && ! kill -0 "$holder" 2>/dev/null; then
    echo "removing a stale lock left by pid $holder (no longer running)"
    rm -rf "$LOCK"
    mkdir "$LOCK"
  else
    echo "$(date '+%F %T') another refresh/nightly is running (lock: $LOCK, pid ${holder:-unknown}); exiting" >&2
    exit 3
  fi
fi
echo $$ > "$LOCK/pid"
FINISHED=0
CURRENT_STEP="setup"
on_exit() {
  local rc=$?
  rm -rf "$LOCK"
  if [ "$FINISHED" != 1 ] && [ "$rc" != 0 ]; then
    echo "=== $(date '+%F %T') nightly ABORTED (exit $rc) during: $CURRENT_STEP ==="
    [ "${GITHUB_ACTIONS:-}" = "true" ] && echo "::error title=nightly aborted::during $CURRENT_STEP (exit $rc); see logs/nightly.log"
  fi
  return 0
}
trap on_exit EXIT

# --- environment: .env the way the app loads it (python-dotenv; values with & ? spaces or quotes
# are safe), never overriding what the caller already exported (CI, NIGHTLY_*, one-off overrides) ---
if [ -f .env ]; then
  set -a
  eval "$(uv run python -c 'import os, shlex; from dotenv import dotenv_values; [print(f"{k}={shlex.quote(v)}") for k, v in dotenv_values(".env").items() if v is not None and k not in os.environ]')"
  set +a
fi

db_host="${LEAGUE_LAB_DB_HOST:-localhost}"; db_port="${LEAGUE_LAB_DB_PORT:-5432}"
for _ in $(seq 1 15); do pg_isready -q -h "$db_host" -p "$db_port" && break; sleep 2; done
if ! pg_isready -q -h "$db_host" -p "$db_port"; then
  echo "PostgreSQL is not accepting connections on $db_host:$db_port (Mac: brew services start postgresql@17)" >&2
  FINISHED=1; exit 2
fi

# season, archive location and the pipeline DSN from the code's own settings (one source of truth)
{ read -r SEASON; read -r RAW_DIR; read -r LOCAL_DSN; } < <(uv run python -c '
from league_lab.config import get_settings
from league_lab.ingest.nflverse import current_nfl_season
s = get_settings()
print(current_nfl_season()); print(s.raw_dir); print(s.pipeline_dsn())')
[ -n "${SEASON:-}" ] && [ -n "${LOCAL_DSN:-}" ] || { echo "could not read the settings (.env?)" >&2; exit 1; }
START="${LEAGUE_LAB_SEASONS_START:-2016}"
HISTORY="${START}-$((SEASON - 1))"
echo "season $SEASON (history $HISTORY), archive $RAW_DIR ($(du -sh "$RAW_DIR" 2>/dev/null | cut -f1 || echo 'absent')), database ${LEAGUE_LAB_DB_NAME:-league_lab}@$db_host:$db_port"

# --- step runner: named steps with timing lines and a summary ------------------------------------
STEP_NAMES=(); STEP_SECS=(); STEP_RESULTS=(); FAILED=()
fmt() { printf '%dm%02ds' $(($1 / 60)) $(($1 % 60)); }
in_ci() { [ "${GITHUB_ACTIONS:-}" = "true" ]; }

record() {  # record <name> <seconds> <result>
  STEP_NAMES+=("$1"); STEP_SECS+=("$2"); STEP_RESULTS+=("$3")
}

run_step() {  # run_step <name> <command...>: run it, print a timing line, return its exit code
  local name="$1"; shift
  local t0 rc=0 dt
  CURRENT_STEP="$name"
  t0=$(date +%s)
  in_ci && echo "::group::$name"
  echo "--- $(date '+%T') step $name: $*"
  "$@" || rc=$?
  dt=$(( $(date +%s) - t0 ))
  in_ci && echo "::endgroup::"
  if [ "$rc" = 0 ]; then
    echo "--- $(date '+%T') step $name: ok in $(fmt "$dt")"
  else
    echo "--- $(date '+%T') step $name: FAILED (exit $rc) after $(fmt "$dt")"
  fi
  LAST_SECS=$dt
  return "$rc"
}

summary() {
  local total=$(( $(date +%s) - T_START )) i line
  echo "=== nightly summary ($(date '+%F %T %Z'), total $(fmt "$total")) ==="
  for i in "${!STEP_NAMES[@]}"; do
    printf '  %-26s %7s  %s\n' "${STEP_NAMES[$i]}" "$(fmt "${STEP_SECS[$i]}")" "${STEP_RESULTS[$i]}"
  done
  if [ -n "${GITHUB_STEP_SUMMARY:-}" ]; then
    {
      echo "### Nightly: ${#FAILED[@]} failed step(s), total $(fmt "$total")"
      echo
      echo "| step | time | result |"
      echo "|---|---:|---|"
      for i in "${!STEP_NAMES[@]}"; do echo "| ${STEP_NAMES[$i]} | $(fmt "${STEP_SECS[$i]}") | ${STEP_RESULTS[$i]} |"; done
      while IFS= read -r line; do printf '\n`Done. %s`\n' "${line#*Done. }"; done < <(grep -h "Done. PASS=" logs/nightly.log 2>/dev/null | tail -2)
      while IFS= read -r line; do printf '\n`%s`\n' "$line"; done < <(grep -h "^verified: all" logs/sync.log 2>/dev/null | tail -1)
      # ---- IU-4 (Wave I-U): which way tonight's publication went (swap / refused then fallback / drop), from this run's part of the log
      while IFS= read -r line; do printf '\n`%s`\n' "$line"; done < <(awk '/=== .* sync start/ { n = NR } { l[NR] = $0 } END { for (i = n; i <= NR; i++) print l[i] }' logs/sync.log 2>/dev/null | grep -E "^(publication mode:|switched in|the swap stopped|the previous publication is|ERROR: +could not extend)")
      # ---- end IU-4
      # ---- IR-3 (Wave I-R): the post-publish check's lines, when it ran
      if [ -s logs/post_publish_check.txt ]; then echo; echo "**Post-publish check (the live site)**"; echo; echo '```'; cat logs/post_publish_check.txt; echo '```'; fi
      # ---- end IR-3
      # ---- IU-2 (Wave I-U): fr1.0's shadow, when it ran (who would move if the started week's unplayed games were re-projected)
      if [ -s logs/freeze_shadow.md ]; then echo; echo "<details><summary>Freeze shadow (fr1.0): the live week's games not kicked off</summary>"; echo; cat logs/freeze_shadow.md; echo; echo "</details>"; fi
      # ---- end IU-2
      # ---- IZ-1 (Wave I-Z): us against Sleeper on past weeks, one table (open, not folded: the PO reads it every morning)
      if [ -s logs/sleeper_h2h.md ]; then echo; cat logs/sleeper_h2h.md; fi
      # ---- end IZ-1
      # ---- IQ-4 (Wave I-Q): the list audit, whole (about 100 lines of markdown), when it ran
      if [ -s logs/list_audit.md ]; then echo; echo "<details><summary>List audit (the trust guard)</summary>"; echo; cat logs/list_audit.md; echo; echo "</details>"; fi
      # ---- end IQ-4
    } >> "$GITHUB_STEP_SUMMARY"
  fi
}

finish() {  # print the summary and exit: 1 if any step failed
  summary
  FINISHED=1
  if [ ${#FAILED[@]} -gt 0 ]; then
    echo "=== $(date '+%F %T') nightly FAILED: ${FAILED[*]} (see the step lines above; logs/nightly.log) ==="
    in_ci && echo "::error title=nightly failed::step(s) ${FAILED[*]} failed; open the step's log group or the nightly-logs artifact"
    exit 1
  fi
  echo "=== $(date '+%F %T') nightly done ==="
  exit 0
}

hard() {  # hard <name> <command...>: on failure stop the night here (nothing is published)
  local name="$1"
  if run_step "$@"; then record "$name" "$LAST_SECS" ok; return 0; fi
  record "$name" "$LAST_SECS" "FAILED: stopped here"
  FAILED+=("$name")
  finish
}

soft() {  # soft <name> <command...>: on failure keep going, fail the run at the end ($SOFT_WHY says why that is safe)
  local name="$1"
  if run_step "$@"; then record "$name" "$LAST_SECS" ok; return 0; fi
  record "$name" "$LAST_SECS" "FAILED: continued${SOFT_WHY:+ ($SOFT_WHY)}"
  FAILED+=("$name")
}

live() {  # live <replayed: 1|0> <name> <command...>: a live fetch. Soft when the archive replay ran
  # (a failed partition keeps the copy it loaded); hard when there was no archive, because then a
  # failed partition has no data at all and the build would fail on it or publish without it
  local replayed="$1"; shift
  if [ "$replayed" = 1 ]; then
    SOFT_WHY="failed partitions keep the copy the archive replay loaded" soft "$@"
    return 0
  fi
  local name="$1"
  if run_step "$@"; then record "$name" "$LAST_SECS" ok; return 0; fi
  record "$name" "$LAST_SECS" "FAILED: stopped here (no archive to fall back on: the failed partitions have no data)"
  FAILED+=("$name")
  finish
}

skip() {  # skip <name> <reason>
  echo "--- $(date '+%T') step $1: skipped ($2)"
  record "$1" 0 "skipped: $2"
}

q() { psql "$LOCAL_DSN" -v ON_ERROR_STOP=1 -Atqc "$1"; }

# dbt overwrites dbt/target/run_results.json on every invocation: keep each step's copy in logs/
dbt_step() {  # dbt_step <name> <dbt args...>
  local name="$1" rc=0; shift
  uv run league-lab dbt "$@" || rc=$?
  [ -f dbt/target/run_results.json ] && cp dbt/target/run_results.json "logs/run_results.$name.json"
  return "$rc"
}

# State the archive cannot rebuild: the two backtests behind the Rankings scoreboards (written by
# `league-lab backtest` and `backtest-v2`, the latter minutes of CPU), the DECISION RECORD (plan
# B5: `ops.projections`, each league-week's board frozen at its first kickoff, and the drift
# history `ops.projection_drift` scored on it; plan F1 / Wave H: the NFL-wide boards frozen the same way,
# `ops.projection_lines` / `ops.projection_ranges` / `ops.kd_lines` / `ops.kd_ranges`, which the product API
# prices every league from) and the lineups solved on it (`ops.lineups`,
# `ops.lineup_totals`, and the waiver moves `ops.waiver_moves`; re-solved by `project`, restored only so a soft `project` failure publishes
# last night's board WITH last night's lineups). A fresh database (every CI run) copies them back
# from the hosted copy, where the last sync put them (the sync publishes all of `ops`); the
# backtests are recomputed after the build only when neither place has them, when they come
# from another MODEL_VERSION, or on request (NIGHTLY_BACKTESTS=1). On the Mac every table is
# already in the database: nothing happens.
#
# The record is the one thing this pipeline cannot recompute, so it is handled harder than the
# rest: (1) "cannot reach the hosted copy" is NOT "empty" — the night stops, because refitting
# every played week blind and then publishing it would overwrite the record with refit values;
# (2) a failed copy stops the night too; (3) after `project`, the record is also written to the
# archive ($RAW_DIR/record/, so it rides the Actions cache): if the hosted copy is reachable but
# has lost it (a restore that died midway), the archive's copy is used instead.
# (4) Wave H, a record table the hosted copy does not HAVE (reachable, but the table was never published: the
# first night after a table joins RECORD_TABLES, or a hosted copy older than the table) is not "cannot read": it
# is said so and treated like an empty one — this database's rows are kept when it has rows, else the archive's
# copy, else the record starts tonight (`project` re-seeds the frozen QB–TE lines and the two house references'
# ranges from `ops.projections`; the other references' ranges and the K / DEF lines of frozen weeks come back
# as `refit`). Failing there instead would stop every night until someone published the table by hand.
#
# Not here: `raw.sleeper_projections` (plan E1, Sleeper's snapshots — the record's inputs). The hosted copy never
# holds raw, and its durable copy is already the archive: every snapshot is a file in data/raw/sleeper/projections
# (written once, atomically; in the Actions cache), and `replay-projections` rebuilds the table from them every
# night. A dump next to it would sit in the same cache and protect against nothing the files do not. The second
# copy is the Mac's own archive (its local nightly pulls the same snapshots).
STATE_TABLES="ops.backtest_results ops.projection_backtest ops.projection_importance ops.projections ops.projection_drift ops.lineups ops.lineup_totals ops.waiver_moves ops.waiver_upside ops.player_role_alerts ops.player_scenarios ops.feature_experiments ops.projection_lines ops.projection_ranges ops.kd_lines ops.kd_ranges"
RECORD_TABLES="ops.projections ops.projection_drift ops.projection_lines ops.projection_ranges ops.kd_lines ops.kd_ranges"   # each also in STATE_TABLES
RECORD_DIR="$RAW_DIR/record"   # one <schema>.<table>.sql.gz per record table
# ---- V-1 (Wave I-G): the decision record ops.lineup_record (the app's lineups as recommended before each week's first
# kickoff; src/league_lab/lineup.py V-1 block) is record state too: it cannot be recomputed after kickoff. `db migrate`
# creates it (lineup.DDL), so a fresh database restores into it; empty everywhere (the first night) = it starts tonight,
# the weeks already played are rebuilt once from the frozen ops.projections and labelled `reconstructed`.
STATE_TABLES="$STATE_TABLES ops.lineup_record"
RECORD_TABLES="$RECORD_TABLES ops.lineup_record"
# ---- end V-1
# ---- M6 (Wave I-H): the out-of-sample rows the cold-start prior is fitted on (`ops.calibration_oof`, the 3 newest
# completed seasons; `calibration.ensure_oof` rebuilds them once a season or after a model bump, ~2-5 CPU-min). State,
# not record: restored so the night does not refit them, and rebuilt when the hosted copy does not have them.
STATE_TABLES="$STATE_TABLES ops.calibration_oof"
# ---- end M6
# ---- IO-1 (Wave I-O): the context record (kept like the decision record) and its grade
STATE_TABLES="$STATE_TABLES ops.context_record ops.context_grade"
RECORD_TABLES="$RECORD_TABLES ops.context_record"
# ---- end IO-1
# ---- IU-5 (Wave I-U): the role record (rr1.0; kept like the context record)
STATE_TABLES="$STATE_TABLES ops.horizon_record"
RECORD_TABLES="$RECORD_TABLES ops.horizon_record"
# ---- end IU-5
# ---- IW-1 (Wave I-W): the starter record (sq1.1): the listing, S4's and S7's picks kept until kickoff, graded after the
# game; never rebuilt (a night lost loses that night's rewrite only), so record as well as state
STATE_TABLES="$STATE_TABLES ops.starter_record"
RECORD_TABLES="$RECORD_TABLES ops.starter_record"
# ---- end IW-1
# ---- TR-1: In the Trenches: each game's last build before kickoff and the dated status changes; never rebuilt
STATE_TABLES="$STATE_TABLES ops.trench_snapshots ops.trench_status_log"
RECORD_TABLES="$RECORD_TABLES ops.trench_snapshots ops.trench_status_log"
# ---- end TR-1
# ---- IV-1 (Wave I-V): fr1.1, the live week's overlays (LEAGUE_LAB_FREEZE=game): a game that kicked off keeps the last
# live number written before its kickoff until the week is over, so they are state (not record: no grade reads them).
# `db migrate` creates them; a copy that does not have them yet is "not published there"; empty with the switch unset.
STATE_TABLES="$STATE_TABLES ops.projection_live ops.projection_lines_live ops.projection_ranges_live ops.kd_lines_live ops.kd_ranges_live"
# ---- end IV-1
# ---- IZ-1 (Wave I-Z): Sleeper's past weeks (ops.sleeper_history, ops.sleeper_history_weeks: pulled once, ~6 MB), the live
# model's walk-forward rows (ops.h2h_ours: built once per MODEL_VERSION, ~4 MB, ~8-9 CPU-min) and the grade (ops.sleeper_h2h,
# rebuilt every night, < 0.2 MB). State, not record: restored so no week is asked twice and the model is not refit each
# night; when the hosted copy has none, `ingest sleeper-history` replays data/raw/sleeper/projections_history first.
STATE_TABLES="$STATE_TABLES ops.sleeper_history ops.sleeper_history_weeks ops.h2h_ours ops.sleeper_h2h"
STATE_TABLES="$STATE_TABLES ops.sleeper_h2h_gap"   # JB-1 (Wave J-B): gp1.0's slices; a failed h2h step keeps last night's
# ---- end IZ-1

is_record() { case " $RECORD_TABLES " in *" $1 "*) return 0;; esac; return 1; }

restore_state() {
  local t n h rc hosted_has="" hosted_err="" reachable=0
  if [ -n "${LEAGUE_LAB_HOSTED_ADMIN_URL:-}" ]; then
    # one round trip: which state tables the hosted copy has. A failure here is "cannot read the hosted copy";
    # a table missing from the answer is "not published there" (rule 4 above)
    if hosted_has="$(PGCONNECT_TIMEOUT="${PGCONNECT_TIMEOUT:-15}" psql "$LEAGUE_LAB_HOSTED_ADMIN_URL" -v ON_ERROR_STOP=1 -Atqc "select n.nspname || '.' || c.relname from pg_class c join pg_namespace n on n.oid = c.relnamespace where c.relkind in ('r', 'p') and n.nspname || '.' || c.relname = any(string_to_array('$STATE_TABLES', ' '))" 2>&1)"; then
      reachable=1
    else
      hosted_err="$(echo "$hosted_has" | head -1)"; hosted_has=""
    fi
  fi
  for t in $STATE_TABLES; do
    n="$(q "select count(*) from $t")" || return 1
    if [ "$n" != 0 ]; then
      if [ "$reachable" = 1 ] && is_record "$t" && ! grep -qxF "$t" <<< "$hosted_has"; then
        echo "$t: $n rows here, kept (the hosted copy does not have this table yet: the next sync publishes it)"
      else
        echo "$t: $n rows here, kept"
      fi
      continue
    fi
    if [ -z "${LEAGUE_LAB_HOSTED_ADMIN_URL:-}" ]; then
      echo "$t: empty, no hosted copy configured to restore from"
      is_record "$t" && { restore_record_from_archive "$t" || return 1; }
      continue
    fi
    if [ "$reachable" != 1 ]; then
      if is_record "$t"; then
        echo "$t: cannot read the hosted copy ($hosted_err)" >&2
        echo "$t: the decision record cannot be verified; refusing to refit every played week blind" >&2
        return 1
      fi
      echo "$t: cannot read the hosted copy ($hosted_err); the backtests step recomputes it"
      continue
    fi
    if ! grep -qxF "$t" <<< "$hosted_has"; then
      echo "$t: empty here and not on the hosted copy (never published there)"
      is_record "$t" && { restore_record_from_archive "$t" || return 1; }
      continue
    fi
    h="$(psql "$LEAGUE_LAB_HOSTED_ADMIN_URL" -Atqc "select count(*) from $t" 2>&1 | head -1)"; rc=${PIPESTATUS[0]}
    if [ "$rc" != 0 ]; then
      if is_record "$t"; then
        echo "$t: cannot read the hosted copy ($h)" >&2
        echo "$t: the decision record cannot be verified; refusing to refit every played week blind" >&2
        return 1
      fi
      echo "$t: cannot read the hosted copy ($h); the backtests step recomputes it"
      continue
    fi
    if [ "$h" = 0 ]; then
      echo "$t: empty here and on the hosted copy"
      is_record "$t" && { restore_record_from_archive "$t" || return 1; }
      continue
    fi
    if pg_dump "$LEAGUE_LAB_HOSTED_ADMIN_URL" --data-only --no-owner --no-privileges --table "$t" \
         | psql "$LOCAL_DSN" -v ON_ERROR_STOP=1 -q --single-transaction 2>&1 | grep -v '^ *set_config\|^ *setval\|^ *-*$\|^(1 row)$'; then :; fi
    n="$(q "select count(*) from $t")" || return 1
    if [ "$n" = "$h" ]; then
      echo "$t: restored $n rows from the hosted copy"
    elif is_record "$t"; then
      echo "$t: restore from the hosted copy failed ($n of $h rows); the decision record must not be refit blind" >&2
      return 1
    else
      echo "$t: restore from the hosted copy failed ($n of $h rows); the backtests step recomputes it"
    fi
  done
}

# the archive's copy of the record (written by save_record after every successful `project`)
restore_record_from_archive() {  # restore_record_from_archive <table>
  local t="$1" n f="$RECORD_DIR/$1.sql.gz"
  if [ ! -f "$f" ]; then
    echo "$t: no copy in the archive either ($f): first publication, or the record is gone"
    in_ci && echo "::warning title=decision record::$t is empty (or not published) on the hosted copy and not in the archive: tonight starts it again (played weeks become refit values, except what project re-seeds from ops.projections)"
    return 0
  fi
  echo "$t: taking the archive's copy ($(stat -c %y "$f" | cut -c1-19)) ..."
  if gunzip -c "$f" | psql "$LOCAL_DSN" -v ON_ERROR_STOP=1 -q --single-transaction >/dev/null 2>&1; then :; fi
  n="$(q "select count(*) from $t")" || return 1
  if [ "$n" = 0 ]; then
    echo "$t: the archive's copy did not restore" >&2
    return 1
  fi
  echo "$t: restored $n rows from the archive's copy"
}

save_record() {  # a copy of each record table next to the archive, so it rides the Actions cache
  local t f
  mkdir -p "$RECORD_DIR"
  for t in $RECORD_TABLES; do
    f="$RECORD_DIR/$t.sql.gz"
    if pg_dump "$LOCAL_DSN" --data-only --no-owner --no-privileges --table "$t" | gzip -1 > "$f.tmp"; then
      mv "$f.tmp" "$f"
      echo "$t: saved to $f ($(du -h "$f" | cut -f1))"
    else
      rm -f "$f.tmp"
      echo "$t: could not save to $f" >&2
      return 1
    fi
  done
}

backtests() {
  local n1 n2 mv
  n1="$(q 'select count(*) from ops.backtest_results')" || return 1
  if [ "$n1" = 0 ] || [ "${NIGHTLY_BACKTESTS:-}" = 1 ]; then
    echo "baseline backtest: ${n1} rows${NIGHTLY_BACKTESTS:+, NIGHTLY_BACKTESTS=1}: league-lab backtest (2023-2025, seconds)"
    uv run league-lab backtest || return 1
  else
    echo "baseline backtest: $n1 rows, kept"
  fi
  mv="$(uv run python -c 'from league_lab.projections import MODEL_VERSION; print(MODEL_VERSION)')" || return 1
  n2="$(q "select count(*) from ops.projection_backtest where model_version = '$mv'")" || return 1
  if [ "$n2" = 0 ] || [ "${NIGHTLY_BACKTESTS:-}" = 1 ]; then
    echo "projection v2 backtest: ${n2} rows for model $mv${NIGHTLY_BACKTESTS:+, NIGHTLY_BACKTESTS=1}: league-lab backtest-v2 (walk-forward 2021-2025, minutes)"
    uv run league-lab backtest-v2 || return 1
  else
    echo "projection v2 backtest: $n2 rows for model $mv, kept"
  fi
}

# `project` ends by scoring the board as last built, i.e. before tonight's refit (plan M-06). On a
# fresh database that board was empty, so nothing got scored: score the board just published.
# Where project's own pass wrote rows (the Mac, every night after the first) they are kept.
drift_if_unscored() {
  local n
  n="$(q 'select count(*) from ops.projection_drift where season = (select max(season) from analytics.mart_player_week_projections)')" || return 1
  if [ "$n" != 0 ]; then
    echo "ops.projection_drift: $n rows for the projected season, written by project: kept"
    return 0
  fi
  echo "no drift rows for the projected season (fresh database): league-lab drift on the board just built"
  uv run league-lab drift
}

# --- the night ----------------------------------------------------------------------------------
hard migrate uv run league-lab db migrate
hard restore-state restore_state

# 1. Replay the archive. On a fresh database this restores everything as of the last run; on a
#    loaded one every partition's checksum matches and is skipped.
SLEEPER_REPLAYED=1; NFLVERSE_REPLAYED=1
if [ "${NIGHTLY_SLEEPER_OFFLINE:-}" = 1 ]; then
  # the replay is the only Sleeper load tonight, so it must succeed
  hard replay-sleeper uv run league-lab ingest sleeper --offline
elif [ ! -f "$RAW_DIR/sleeper/state/nfl.json.gz" ]; then
  SLEEPER_REPLAYED=0
  skip replay-sleeper "no Sleeper archive yet (first run or cache miss); the live step loads the whole chain"
elif run_step replay-sleeper uv run league-lab ingest sleeper --offline; then
  record replay-sleeper "$LAST_SECS" ok
else
  record replay-sleeper "$LAST_SECS" "incomplete: the live Sleeper step reloads it"
fi

if [ "$FULL" = 1 ]; then
  skip replay-nflverse-history "--full: every historical season is re-checked live instead"
  hard fetch-nflverse-history uv run league-lab ingest nfl --seasons "$HISTORY"
elif [ ! -d "$RAW_DIR/nflverse" ]; then
  skip replay-nflverse-history "no nflverse archive yet (first run or cache miss)"
  hard fetch-nflverse-history uv run league-lab ingest nfl --seasons "$HISTORY"
elif run_step replay-nflverse-history uv run league-lab ingest nfl --offline --seasons "$HISTORY"; then
  record replay-nflverse-history "$LAST_SECS" ok
else
  # partitions without an archived file (a partial cache, a newly registered dataset): download
  # them; present ones answer 304 and are skipped. History must be complete before a build.
  record replay-nflverse-history "$LAST_SECS" "incomplete: fetched live below"
  hard fetch-nflverse-history uv run league-lab ingest nfl --seasons "$HISTORY"
fi

if [ ! -d "$RAW_DIR/nflverse" ]; then
  NFLVERSE_REPLAYED=0
  skip replay-nflverse-current "no archive for $SEASON yet; the live step loads it"
elif run_step replay-nflverse-current uv run league-lab ingest nfl --offline --seasons "$SEASON"; then
  record replay-nflverse-current "$LAST_SECS" ok
else
  record replay-nflverse-current "$LAST_SECS" "incomplete: the live nflverse step reloads it"
fi
# game-day weather (plan D3: Open-Meteo archive per stadium-season + forecasts for the next games).
# Soft both ways: the feature table falls back to the schedules' observed temp / wind, and the
# archived weather and earlier forecasts stay when a fetch fails.
if [ -d "$RAW_DIR/weather" ]; then
  SOFT_WHY="weather features fall back to the schedules' observed temp / wind" soft replay-weather uv run league-lab ingest weather --offline
else
  skip replay-weather "no weather archive yet; the live step loads it"
fi
# Sleeper's own projections (plan E1, "Our record"): every archived snapshot back into raw.sleeper_projections. Soft:
# the record is built from the snapshots that load, and a file that fails to load stays in the archive.
if [ -d "$RAW_DIR/sleeper/projections" ]; then
  SOFT_WHY="the record is built from the snapshots that loaded; the files stay in the archive" soft replay-projections uv run league-lab ingest sleeper-projections --offline
else
  skip replay-projections "no Sleeper projections archive yet; fetch-projections pulls the coming week"
fi

# 2. Live: what changed upstream since the archive was written.
if [ "${NIGHTLY_SLEEPER_OFFLINE:-}" = 1 ]; then
  skip fetch-sleeper "NIGHTLY_SLEEPER_OFFLINE=1: league data is the archive's (state fetched $(sed -n 's/.*"fetched_at": "\([^"]*\)".*/\1/p' "$RAW_DIR/sleeper/state/nfl.json.gz.meta.json" 2>/dev/null || echo '?'))"
else
  live "$SLEEPER_REPLAYED" fetch-sleeper uv run league-lab ingest sleeper
fi
live "$NFLVERSE_REPLAYED" fetch-nflverse-current uv run league-lab ingest nfl --seasons "$SEASON"
if [ "${NIGHTLY_WEATHER_OFFLINE:-}" = 1 ]; then
  skip fetch-weather "NIGHTLY_WEATHER_OFFLINE=1 (sandboxes without api.open-meteo.com)"
else
  SOFT_WHY="the archived weather and the earlier forecasts stay" soft fetch-weather uv run league-lab ingest weather --forecast
fi

# 3. Build, then the pieces that read the built marts.
DBT_EXCLUDE=()
[ -n "${NIGHTLY_DBT_EXCLUDE:-}" ] && read -r -a DBT_EXCLUDE <<< "--exclude $NIGHTLY_DBT_EXCLUDE"
hard dbt-build dbt_step dbt-build build ${DBT_EXCLUDE[@]+"${DBT_EXCLUDE[@]}"}
# ---- IR-3 (Wave I-R): a backtest of an earlier model on the copy is enough to publish tonight (the scoreboards keep it
# one more day); only a database with none at all, or NIGHTLY_BACKTESTS=1, makes it a stop. Before: a failing
# backtest-v2 on the first night of a new model version stopped the night three times running.
if [ -z "${NIGHTLY_BACKTESTS:-}" ] && [ "$(q 'select count(*) from ops.projection_backtest' 2>/dev/null || echo 0)" -gt 0 ]; then
  SOFT_WHY="the scoreboards keep the last model's backtest; the next night computes this model's" soft backtests backtests
else
  hard backtests backtests
fi
# ---- end IR-3
# ---- M6 (Wave I-H): the cold-start prior's fitting rows, before `project` reads them (a no-op on a night they are current:
# the newest 3 completed seasons of this MODEL_VERSION). Soft: without them `project` logs "stat lines unchanged" and
# the board is the model's own lines (v3.0's numbers), never a failed night.
SOFT_WHY="project leaves the cold starts' lines unblended (v3.0's numbers) until the rows exist" soft calibration-oof uv run python -c "import logging; logging.basicConfig(level=logging.INFO, format='%(message)s'); from league_lab.calibration import ensure_oof; ensure_oof()"
# ---- end M6
# projection v2. A failure is fatal only when there is no earlier board to fall back on (neither this
# database nor the hosted copy had projections: publishing would blank the Rankings pages); otherwise
# last night's projections stay (on a fresh database: the ones restore-state copied back).
if run_step project uv run league-lab project; then
  record project "$LAST_SECS" ok
elif [ "$(q 'select count(*) from ops.projections')" != 0 ]; then
  record project "$LAST_SECS" "FAILED: continued with the previous projections"
  FAILED+=(project)
else
  record project "$LAST_SECS" "FAILED: stopped here (no earlier projections)"
  FAILED+=(project)
  finish
fi
# ---- IU-2 (Wave I-U): fr1.0's shadow -- the house-league rows of the started week's games not kicked off that would move by
# 2 points or more if they were re-projected (LEAGUE_LAB_FREEZE=game), and why; `project` computed it (logs/freeze_shadow.json),
# this prints it and writes the run summary's part (logs/freeze_shadow.md). A report nothing reads: a failure is recorded,
# never added to FAILED (the night is not failed by it).
rm -f logs/freeze_shadow.md
if run_step freeze-shadow uv run league-lab freeze-shadow --md logs/freeze_shadow.md; then
  record freeze-shadow "$LAST_SECS" "ok: $(head -1 logs/freeze_shadow.md 2>/dev/null | sed 's/^fr1.0 shadow //' | cut -c1-160)"
else record freeze-shadow "$LAST_SECS" "FAILED (a report nothing reads: the night goes on)"; fi
# ---- end IU-2
# ---- V-1 (Wave I-G): `project` wrote the decision record (lineups() -> lineup.write_record, never fatal there);
# `league-lab validate` writes it again when that failed (same freeze rule: idempotent) and prints the grade. Soft:
# the weeks already kept are untouched, and a week not written tonight is rebuilt (labelled) the night after kickoff.
SOFT_WHY="the record's kept weeks are untouched; a week missed tonight is rebuilt from the frozen projections" soft validate uv run league-lab validate
# ---- end V-1
# ---- IL-3 (Wave I-L): grade the week's win probability and the ranges on the decision record (analytics.odds_grades,
# the whole season re-graded each night; /api/status odds_grades reads it). Soft: without it the hosted copy has no
# grade tonight (odds_grades: null) and the next night re-grades the season from the record.
SOFT_WHY="the hosted copy has no grade tonight (odds_grades: null); the next night re-grades the season" soft grade-odds uv run league-lab grade-odds
# ---- end IL-3
# ---- IO-1 (Wave I-O): the context record and its grade (league-lab context-record; idempotent): the week's signals
# (the corner call, the role trend, the game environment, "Worth a look") frozen before its first kickoff in
# ops.context_record, graded after the games in ops.context_grade (docs/METRICS.md § "The context record").
SOFT_WHY="the record's kept weeks are untouched; a week missed tonight is rebuilt from as-of inputs (labelled reconstructed)" soft context-record uv run league-lab context-record
# ---- end IO-1
# ---- IW-1 (Wave I-W): the starter record (league-lab starter-record; idempotent): every unplayed game's listing, S4's
# and S7's picks rewritten until kickoff, the games that are in graded against the dropback leader (docs/METRICS.md
# § "Who starts, decided by the data", sq1.1). About's line reads the table; mart_starter_check's tallies are the last
# full build's (one night behind).
SOFT_WHY="the record keeps last night's picks; tonight's kickoffs keep the pick from the last run before them" soft starter-record uv run league-lab starter-record
# ---- end IW-1
# ---- TR-1: In the Trenches (league-lab trenches-record; idempotent): the unplayed games' line, front and backs as they
# stand, rewritten until kickoff (docs/TRENCHES.md). The game-day refreshes (HOSTING.md § 5) run after the inactives.
SOFT_WHY="the games keep the last copy saved before; the view itself is computed at request time" soft trenches-record uv run league-lab trenches-record
# ---- end TR-1
# ---- UH-2: the game picture's current season (league-lab game-picture; ops.gx_team_week / gx_player_week), on tonight's
# injury report and rosters: the matchup evidence says who is missing from the defense a quarterback or pass catcher
# faces. Display only: no projection reads it. Under this run's lock like every step; before the sync publishes ops.
SOFT_WHY="the matchup evidence says nothing about missing defenders until the next run (this database's earlier rows stay)" soft game-picture uv run league-lab game-picture --season current
# ---- end UH-2
# plan E1: Sleeper's projections for the next week to kick off, one snapshot a night, so the record has the last one
# saved before the first kickoff (the moment this board freezes). Soft: a failed pull loses one night's snapshot.
if [ "${NIGHTLY_SLEEPER_OFFLINE:-}" = 1 ]; then
  skip fetch-projections "NIGHTLY_SLEEPER_OFFLINE=1 (no api.sleeper.com here)"
else
  SOFT_WHY="the week keeps its earlier snapshots; the record uses the last one saved before kickoff" soft fetch-projections uv run league-lab ingest sleeper-projections
fi
# ---- IZ-1 (Wave I-Z): Sleeper's line for every past week it still serves (2023-2025 weeks 1-18, this season's weeks with no
# snapshot saved before kickoff), once: weeks held are never asked again, a failed week is asked the next night (exit 0).
# Never the record's input (another table, another archive folder; dbt test assert_record_reads_no_history).
if [ "${NIGHTLY_SLEEPER_OFFLINE:-}" = 1 ]; then
  SOFT_WHY="the weeks held stay; the archive is replayed only" soft sleeper-history uv run league-lab ingest sleeper-history --offline
else
  SOFT_WHY="the weeks held stay; the missing ones are asked the next night" soft sleeper-history uv run league-lab ingest sleeper-history
fi
# ---- end IZ-1
soft save-record save_record
# the projection marts on tonight's projections (+ mart_projection_backtest+: dbt's view swap
# cascades to mart_projection_drift, which must be rebuilt or it never reaches the hosted copy)
# and the lineup mart on the lineups `project` solved last (plan B1)
hard projection-marts dbt_step projection-marts build --select mart_player_week_projections+ mart_projection_backtest+ mart_lineup_recommendation+ mart_projection_importance mart_player_role_alerts+ mart_waiver_upside mart_player_ros_projection mart_projection_record
soft drift drift_if_unscored
# ---- IZ-1 (Wave I-Z): us against Sleeper on past weeks (hh1.0; docs/METRICS.md): the live model's walk-forward rows when
# missing (once per model version), the grade (ops.sleeper_h2h, /api/record `history`, About's sentence) and the one table
# the run's summary shows (logs/sleeper_h2h.md). Soft: the hosted copy keeps last night's grade.
rm -f logs/sleeper_h2h.md
SOFT_WHY="the hosted copy keeps last night's grade" soft h2h uv run league-lab h2h --md logs/sleeper_h2h.md
# ---- end IZ-1
# ---- V-1 (Wave I-G): the decision record graded (the marts /api/record's `decisions` and the console's Record page read)
SOFT_WHY="the hosted copy keeps last night's grade; the record itself is saved" soft decision-marts dbt_step decision-marts build --select mart_decision_record mart_decision_calls
# ---- end V-1
# ---- IQ-4 (Wave I-Q): the trust guard — every list a visitor opens without a league is audited against what the
# players have scored, the starters and the bye teams (src/league_lab/audit.py; logs/list_audit.md; exit 0 always:
# never a stop). The report's head and counts go in the run's summary: the PO reads them every morning.
# ---- IR-1 (Wave I-R): nobody who cannot play is projected — the stored board against Sleeper's directory
# (dbt/tests/assert_nobody_who_cannot_play_is_projected, run as an error). Soft, on purpose (the PO): a name the gate
# missed must not keep tonight's numbers from the site — the screens hide players who cannot play at request time
# from the same definition — but the run ends red with the names, and the PO fixes the gate that day.
SOFT_WHY="the screens hide players who cannot play at request time; the stored board still carries a number for the names this check lists" soft availability-gate dbt_step availability-gate test --select assert_nobody_who_cannot_play_is_projected assert_waiver_adds_do_not_sit --vars '{availability_gate_severity: error}'
# ---- end IR-1
SOFT_WHY="the lists go out unaudited tonight" soft audit-lists uv run league-lab audit-lists
# ---- end IQ-4

# 4. Keep and publish.
if [ "${NIGHTLY_BACKUP:-}" = 1 ]; then
  soft backup ./scripts/backup.sh
else
  skip backup "NIGHTLY_BACKUP is not 1 (the CI database is thrown away; its durable state is the archive cache + the hosted copy)"
fi
# one writer (Wave H): GitHub Actions publishes; another machine only with LEAGUE_LAB_MAC_WRITES_HOSTED=1 (the
# fallback while Actions is down) or into a local simulation (LEAGUE_LAB_HOSTED_ALLOW_LOCAL=1; the sync checks the
# target is local). The sync script enforces the same rule.
if [ -z "${LEAGUE_LAB_HOSTED_ADMIN_URL:-}" ]; then
  skip sync-hosted "LEAGUE_LAB_HOSTED_ADMIN_URL is not set"
elif in_ci || [ "${LEAGUE_LAB_MAC_WRITES_HOSTED:-}" = 1 ] || [ "${LEAGUE_LAB_HOSTED_ALLOW_LOCAL:-}" = 1 ]; then
  hard sync-hosted ./scripts/sync_to_hosted.sh
  # ---- IO-2 (Wave I-O): one League outlook build per house league on the live API, so this week's power rankings and
  # odds are kept (outlook.snapshots) even if nobody opens League before the first kickoff — next week's arrows need
  # them. Two requests in the heavy bucket; a miss is only a week without arrows for that league.
  if in_ci; then
    for L in ${LEAGUE_LAB_SLEEPER_LEAGUE_ID//,/ }; do
      curl -fsS -m 90 -o /dev/null "https://isuckatfantasy.io/api/league/outlook?league=$L" \
        || echo "note: the outlook for league $L did not answer; its week is kept when someone opens League" >&2
    done
  fi
  # ---- end IO-2
  # ---- IR-3 (Wave I-R): the post-publish check on the live site (health, readiness, the rankings' top with nobody who
  # cannot play, a known trade whose numbers and words agree, the same trade from the other side). Informational: its
  # lines go in the run's summary and a failure never fails the night (the publication is already live; the PO reads
  # the summary every morning).
  if in_ci; then
    # PO (Wave I-T): the check waits (bounded: 150 s) until the live site names THIS publication, so it reads the new
    # numbers and not a cached answer about the old ones; without an id in the sync's log it runs as before.
    pub_id="$(grep -ao 'publication id: [^ ]*' logs/sync.log 2>/dev/null | tail -1 | cut -d' ' -f3 || true)"
    python3 scripts/post_deploy_check.py https://isuckatfantasy.io ${pub_id:+--expect-publication "$pub_id"} --wait 150 > logs/post_publish_check.txt 2>&1 \
      || echo "note: the post-publish check reported a failure (logs/post_publish_check.txt, in the run's summary)" >&2
    cat logs/post_publish_check.txt 2>/dev/null || true
  fi
  # ---- end IR-3
else
  skip sync-hosted "GitHub Actions is the one writer of the hosted copy (LEAGUE_LAB_MAC_WRITES_HOSTED=1 publishes from here)"
fi

finish
