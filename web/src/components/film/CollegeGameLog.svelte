<script lang="ts">
  // ---- DY-11: a prospect's college game log (docs/COLLEGE_FILM.md § 4), shared by the prospect page and the College
  // Film Room. The full schedule, chronological, with "With film (N)"; a row says the date (Neutral, the postseason
  // round), the opponent (vs / at), the result or the status in words (Upcoming · No stat line · DNP), the position's
  // line from the API's box row (never a zero for a missing row), a visible Watch action or "—", a mark when the game has
  // several uploads, and the lead's credit under it. No player here: Watch hands the row up (one player on the screen).
  // Team broadcasts are never a row's Watch: they sit apart under "Condensed games".
  // Narrow phones (< 360 px): the numbers drop under the opponent; the Watch action keeps its own column on screen.
  import type { CollegeLog, CollegeLogRow, FilmRoomItem } from "../../lib/api";
  import { cell, clipWords, dateWords, extraWords, LINE_LABEL, lineKeys, lineWords, opponentWords, resultWords, STATUS_WORDS } from "../../lib/college-log";
  import { channelHref, watchHref } from "../../lib/film";

  let {
    log,
    filter,
    selected = null,
    name,
    hrefFor,
    onfilter,
    onwatch,
  }: {
    log: CollegeLog;
    filter: "all" | "film";
    selected?: string | null;
    name: string;
    hrefFor: (r: CollegeLogRow, f: FilmRoomItem, condensed?: boolean) => string;
    onfilter: (f: "all" | "film") => void;
    onwatch: (r: CollegeLogRow, f: FilmRoomItem, condensed: boolean, e: MouseEvent) => void;
  } = $props();

  const keys = $derived(lineKeys(log));
  const filmed = $derived(log.rows.filter((r) => !!r.film?.lead));
  const shown = $derived(filter === "film" ? filmed : log.rows);
  const condensedRows = $derived(log.rows.filter((r) => (r.film?.condensed ?? []).length > 0));
  const withStats = $derived(log.counts?.games_with_stats ?? log.rows.filter((r) => r.status === "played").length);
  const season = $derived(log.season);
  const others = $derived((log.other_film ?? []).filter((f) => !!watchHref(f.video_id)));

  function click(e: MouseEvent, r: CollegeLogRow, f: FilmRoomItem, condensed = false) {
    if (e.metaKey || e.ctrlKey || e.shiftKey || e.button !== 0) return;
    e.preventDefault();
    onwatch(r, f, condensed, e);
  }
</script>

<section aria-labelledby="cl-log-h" data-testid="cl-log" class="min-w-0">
  <div class="mb-3 flex flex-wrap items-end justify-between gap-x-3 gap-y-2">
    <div class="min-w-0">
      <h2 id="cl-log-h" tabindex="-1" class="text-xl font-bold text-ink outline-none" data-testid="cl-log-title">{season ?? ""} game log</h2>
      <p class="text-sm text-ink-3" data-testid="cl-log-sub">
        {#if log.film_available === false}
          Film is not available right now; the schedule and stats are.
        {:else}
          Film for {filmed.length} of {withStats} game{withStats === 1 ? "" : "s"} with stats
        {/if}
      </p>
    </div>
    <div class="cl-pills flex gap-1 rounded-md border border-line bg-surface p-1" role="group" aria-label="Which games">
      <button type="button" class="cl-pill" aria-pressed={filter === "all"} onclick={() => onfilter("all")} data-testid="cl-filter-all">Schedule</button>
      <button type="button" class="cl-pill" aria-pressed={filter === "film"} onclick={() => onfilter("film")} data-testid="cl-filter-film">With film ({filmed.length})</button>
    </div>
  </div>

  {#if log.stats_available === false}
    <p class="mb-2 text-sm text-ink-2" data-testid="cl-stats-unavailable">The box scores are not available right now: the schedule and film are shown without numbers.</p>
  {/if}

  {#if !shown.length}
    <p class="ll-empty" data-testid="cl-empty">{filter === "film" ? `No game of ${season ?? "this season"} has player film yet.` : "No games in this season's schedule."}</p>
  {:else}
    <ul class="overflow-hidden rounded-lg border border-line bg-surface" aria-label={`${season ?? ""} games of ${name}`} data-testid="cl-rows">
      <li class="cl-grid cl-cols ll-label" aria-hidden="true">
        <span>Opponent</span>
        <span class="cl-nums" style={`--n:${keys.length}`}>{#each keys as k (k)}<span>{LINE_LABEL[k]}</span>{/each}</span>
        <span class="text-right">Film</span>
      </li>
      {#each shown as r (r.game_id)}
        {@const lead = r.film?.lead ?? null}
        {@const words = STATUS_WORDS[r.status]}
        {@const res = resultWords(r)}
        {@const extra = r.stats ? extraWords(r.stats, log.extra) : null}
        {@const n = Math.max(r.film?.player_videos ?? 0, r.film?.sources?.length ?? 0)}
        <li
          class="cl-grid cl-line border-t border-line {lead ? 'cl-has' : ''} {selected === r.game_id ? 'cl-on' : ''}"
          data-testid="cl-row"
          data-game={r.game_id}
          data-status={r.status}
          data-film={lead ? "1" : "0"}
          aria-current={selected === r.game_id ? "true" : undefined}
        >
          <div class="cl-match min-w-0">
            <p class="ll-label cl-date" data-testid="cl-date">
              {[dateWords(r.date), r.home_away === "neutral" ? "Neutral" : null].filter(Boolean).join(" · ") || "Date to be set"}
            </p>
            <p class="font-semibold break-words text-ink" data-testid="cl-opp">{opponentWords(r)}</p>
            {#if res || (words && r.status === "upcoming")}
              <p class="text-xs text-ink-3" data-testid="cl-result">{res ?? words}</p>
            {/if}
            {#if r.round}<p class="text-xs font-semibold text-ink-2" data-testid="cl-round">{r.round}</p>{/if}
            {#if r.status === "played" && r.stats}<p class="cl-narrow tabnum text-sm text-ink-2" aria-hidden="true">{lineWords(r.stats, keys) ?? "—"}</p>{/if}
            {#if extra}<p class="text-xs text-ink-3" data-testid="cl-extra">{extra}</p>{/if}
          </div>
          {#if r.status === "played" && r.stats}
            <div class="cl-nums tabnum" style={`--n:${keys.length}`} data-testid="cl-line" aria-label={lineWords(r.stats, keys) ?? undefined}>
              {#each keys as k, i (k)}<span class={i === 1 ? "font-semibold text-ink" : "text-ink-2"} aria-hidden="true">{cell(r.stats, k)}</span>{/each}
            </div>
          {:else}
            <div class="cl-nums-words text-sm text-ink-3" data-testid="cl-status">{words ?? (r.status === "played" ? "No stat line" : "—")}</div>
          {/if}
          <div class="cl-action">
            {#if lead}
              <a
                class="cl-watch"
                href={hrefFor(r, lead)}
                onclick={(e) => click(e, r, lead)}
                aria-label={`Watch ${name} ${opponentWords(r)}${r.date ? `, ${dateWords(r.date)}` : ""}`}
                data-testid="cl-watch"><span aria-hidden="true">▶</span> Watch</a
              >
              {#if n > 1}<span class="mt-0.5 block text-right text-[11px] font-semibold text-ink-3" data-testid="cl-multi">{n} videos</span>{/if}
            {:else}
              <span class="cl-none text-ink-3" aria-label="No player film for this game" data-testid="cl-nofilm">—</span>
            {/if}
          </div>
          {#if lead}
            {@const ch = channelHref(lead)}
            {@const out = watchHref(lead.video_id)}
            <p class="cl-credit text-xs text-ink-3" data-testid="cl-credit">
              {clipWords(lead)}{#if lead.channel}&nbsp;· {#if ch}<a class="ll-link" href={ch} rel="noopener" target="_blank">{lead.channel}</a>{:else}{lead.channel}{/if}{/if}{#if out}&nbsp;· <a
                  class="ll-link"
                  href={out}
                  rel="noopener"
                  target="_blank">YouTube<span aria-hidden="true"> ↗</span><span class="sr-only"> (opens in a new tab)</span></a
                >{/if}
            </p>
          {/if}
        </li>
      {/each}
    </ul>
  {/if}

  {#if condensedRows.length}
    <div class="mt-4" data-testid="cl-condensed">
      <h3 class="ll-label mb-1">Condensed game</h3>
      <p class="mb-1.5 text-xs text-ink-3">Whole-team broadcasts, not {name}'s own film.</p>
      <ul class="divide-y divide-line rounded-lg border border-line bg-surface">
        {#each condensedRows as r (r.game_id)}
          {@const f = r.film.condensed[0]}
          <li class="flex items-center justify-between gap-2 px-3 py-2 text-sm">
            <span class="min-w-0"><span class="font-semibold text-ink">{opponentWords(r)}</span> <span class="text-ink-3">{dateWords(r.date)}{f.channel ? ` · ${f.channel}` : ""}{f.length ? ` · ${f.length}` : ""}</span></span>
            <a class="cl-watch shrink-0" href={hrefFor(r, f, true)} onclick={(e) => click(e, r, f, true)} data-testid="cl-condensed-watch"
              ><span aria-hidden="true">▶</span> Condensed game</a
            >
          </li>
        {/each}
      </ul>
    </div>
  {/if}

  {#if others.length}
    <div class="mt-4" data-testid="cl-other-film">
      <h3 class="ll-label mb-1">Other film of {season ?? "this season"}</h3>
      <ul class="divide-y divide-line rounded-lg border border-line bg-surface">
        {#each others as f (f.video_id)}
          {@const ch = channelHref(f)}
          <li class="px-3 py-2 text-sm">
            <a class="ll-link" href={watchHref(f.video_id)} rel="noopener" target="_blank">{f.title ?? "Untitled upload"}<span aria-hidden="true"> ↗</span></a>
            <span class="block text-xs text-ink-3"
              >{f.clip_kind === "partial_season" ? "Part of the season" : "Game not identified"}{#if f.channel}&nbsp;· Uploaded by {#if ch}<a class="ll-link" href={ch} rel="noopener" target="_blank"
                    >{f.channel}</a
                  >{:else}{f.channel}{/if}{/if}{f.length ? ` · ${f.length}` : ""}</span
            >
          </li>
        {/each}
      </ul>
    </div>
  {/if}

  <p class="mt-2 text-xs text-ink-3">
    A dash means no player video is linked to that game. “No stat line” means the box score has no row for him: whether he played is not known.
    {#if log.totals?.source}Stats: {#if log.totals.source.url}<a class="ll-link" href={log.totals.source.url} rel="noopener" target="_blank">{log.totals.source.name}</a>{:else}{log.totals.source.name}{/if}{log.totals.source.licence ? ` (${log.totals.source.licence})` : ""}.{/if}
    Coverage words are the uploaders'.
  </p>
</section>

<style>
  .cl-pill {
    min-height: 2.75rem;
    padding: 0 0.75rem;
    border-radius: 0.45rem;
    font-size: 0.875rem;
    font-weight: 700;
    color: var(--ll-ink-2);
    white-space: nowrap;
  }
  .cl-pill[aria-pressed="true"] {
    background: var(--ll-accent);
    color: var(--ll-on-accent);
  }
  .cl-grid {
    display: grid;
    grid-template-columns: minmax(0, 1fr) minmax(6rem, 34%) 5.75rem;
    align-items: center;
    column-gap: 0.5rem;
    padding: 0.7rem 0.9rem;
  }
  .cl-cols {
    padding-block: 0.55rem;
    font-size: 0.6875rem;
  }
  .cl-nums {
    display: grid;
    grid-template-columns: repeat(var(--n, 3), minmax(0, 1fr));
    text-align: center;
  }
  .cl-nums-words {
    text-align: center;
  }
  .cl-has {
    background: color-mix(in srgb, var(--ll-accent) 7%, var(--ll-surface));
    box-shadow: inset 3px 0 var(--ll-accent);
  }
  .cl-on {
    background: var(--ll-accent-soft);
    box-shadow: inset 5px 0 var(--ll-accent);
  }
  .cl-action {
    text-align: right;
  }
  .cl-none {
    display: inline-block;
    padding-right: 1rem;
  }
  .cl-watch {
    display: inline-flex;
    min-height: 2.75rem;
    align-items: center;
    justify-content: center;
    gap: 0.35rem;
    padding: 0 0.75rem;
    border-radius: 0.5rem;
    border: 1px solid var(--ll-accent);
    background: var(--ll-accent-soft);
    color: var(--ll-ink);
    font-size: 0.875rem;
    font-weight: 700;
    white-space: nowrap;
    text-decoration: none;
  }
  .cl-watch:hover {
    background: var(--ll-accent);
    color: var(--ll-on-accent);
  }
  .cl-credit {
    grid-column: 1 / -1;
    margin-top: 0.25rem;
  }
  .cl-date {
    font-size: 0.6875rem;
  }
  .cl-narrow {
    display: none;
  }
  @media (max-width: 519px) {
    .cl-grid {
      grid-template-columns: minmax(0, 1fr) minmax(5.5rem, 30%) 5.25rem;
      padding-inline: 0.7rem;
      column-gap: 0.25rem;
    }
  }
  /* a narrow phone: the numbers under the opponent, the action keeps its column */
  @media (max-width: 359px) {
    .cl-grid {
      grid-template-columns: minmax(0, 1fr) 5.25rem;
      padding-inline: 0.6rem;
    }
    .cl-cols > :nth-child(2) {
      display: none;
    }
    .cl-line > .cl-nums {
      display: none;
    }
    .cl-narrow {
      display: block;
    }
    .cl-line > .cl-nums-words {
      grid-column: 1;
      grid-row: 2;
      text-align: left;
      margin-top: 0.25rem;
    }
    .cl-line > .cl-action {
      grid-column: 2;
      grid-row: 1 / span 2;
    }
    .cl-watch {
      padding-inline: 0.5rem;
    }
  }
</style>
