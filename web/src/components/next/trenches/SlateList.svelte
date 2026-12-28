<script lang="ts">
  // UX-1: every run game of the week, two per game, with its week, search and filters: the list beside a wide report, and
  // the sheet on a phone. A filter only narrows the list; the report on screen stays until another one is picked.
  import type { TrSlate, TrSlateRow } from "../../../lib/api";
  import { featured, TONE, whenWords } from "../../../lib/next/trenches";
  import { teamLabel } from "../../../lib/theme";
  import { isMine, rowKey, SLOT_WORDS, type MineMap, type TrFilters } from "../../../lib/trenches";
  import Face from "../Face.svelte";
  import Icon from "../Icon.svelte";

  let {
    slate,
    weeks,
    week,
    rows,
    filters = $bindable(),
    mine,
    currentKey,
    hasTeam,
    rosterError,
    loading = false,
    error = null,
    sheet = false,
    onweek,
    onpick,
    onroster,
    onretry,
  }: {
    slate: TrSlate | null;
    weeks: number[];
    week: number | null;
    rows: TrSlateRow[]; // what the filters keep
    filters: TrFilters;
    mine: MineMap;
    currentKey: string | null;
    hasTeam: boolean;
    rosterError: boolean;
    loading?: boolean;
    error?: string | null;
    sheet?: boolean;
    onweek: (w: number) => void;
    onpick: (r: TrSlateRow) => void;
    onroster: () => void;
    onretry: () => void;
  } = $props();

  const total = $derived(slate?.rows.length ?? 0);
  const on = $derived(!!filters.q.trim() || filters.mine || filters.changes);
  const reset = () => (filters = { q: "", mine: false, changes: false });

  // the chosen row stays in the list's own view (the list scrolls, the page does not)
  let list = $state<HTMLElement | null>(null);
  $effect(() => {
    const el = currentKey ? list?.querySelector<HTMLElement>(`[data-key="${CSS.escape(currentKey)}"]`) : null;
    if (!el || !list || sheet) return;
    const top = el.offsetTop - list.offsetTop;
    if (top < list.scrollTop || top + el.offsetHeight > list.scrollTop + list.clientHeight) list.scrollTop = Math.max(0, top - 72);
  });
</script>

<div class={sheet ? "" : "nx-panel"} data-testid={sheet ? "slate-sheet-body" : "slate-list"}>
  <div class="space-y-2 {sheet ? 'pb-3' : 'border-b border-line p-3'}">
    <div class="flex items-center justify-between gap-2">
      <label class="min-w-0 flex-1">
        <span class="sr-only">Week</span>
        <select class="ll-input min-h-11 w-full text-sm font-bold" value={week === null ? "" : String(week)} onchange={(e) => onweek(Number(e.currentTarget.value))} disabled={!weeks.length} data-testid="slate-week">
          {#each weeks as w (w)}<option value={String(w)}>Week {w}{w === slate?.current_week ? " (now)" : ""}</option>{/each}
        </select>
      </label>
      <p class="nx-cap shrink-0" role="status" data-testid="slate-count">{on ? `${rows.length} of ${total}` : total ? `${total} run games` : ""}</p>
    </div>
    <label class="relative block">
      <span class="sr-only">Search a team or a running back</span>
      <span class="pointer-events-none absolute inset-y-0 left-3 grid place-items-center text-ink-3"><Icon name="search" size={16} /></span>
      <input type="search" class="ll-input min-h-11 w-full text-sm" style="padding-left:2.25rem" placeholder="Team or back" maxlength="40" autocomplete="off" bind:value={() => filters.q, (q) => (filters = { ...filters, q })} data-testid="slate-search" />
    </label>
    <div class="flex gap-1.5">
      {#if hasTeam}<button type="button" class="chip" aria-pressed={filters.mine} disabled={rosterError} onclick={() => (filters = { ...filters, mine: !filters.mine })} data-testid="slate-mine">Mine</button>{/if}
      <button type="button" class="chip" aria-pressed={filters.changes} onclick={() => (filters = { ...filters, changes: !filters.changes })} data-testid="slate-changed">Changed</button>
      {#if on}<button type="button" class="nx-sky ml-auto min-h-11 px-1 text-[13px] font-bold" onclick={reset} data-testid="slate-reset">Reset</button>{/if}
    </div>
    {#if hasTeam && rosterError}
      <p class="text-xs text-ink-2" data-testid="slate-roster-error">Your roster did not load, so your backs are not marked. <button type="button" class="nx-sky min-h-11 font-bold" onclick={onroster}>Try again</button></p>
    {/if}
  </div>

  {#if error}
    <div class="space-y-3 p-3 text-sm" role="alert"><p>{error}</p><button type="button" class="nx-btn" onclick={onretry}>Try again</button></div>
  {:else if loading}
    <div class="space-y-2 p-3" role="status"><span class="sr-only">Loading the week…</span>{#each [0, 1, 2, 3, 4] as i (i)}<div class="ll-skel h-14"></div>{/each}</div>
  {:else if slate && (slate.status !== "ready" || !total)}
    <p class="p-3 text-sm text-ink-2">{slate.notice ?? `No games in week ${slate.week}.`}</p>
  {:else if !rows.length}
    <p class="p-3 text-sm text-ink-2" data-testid="slate-none">{filters.mine && !mine.size ? "Your roster has no running back." : `No run game in week ${slate?.week ?? week} fits these filters.`}</p>
  {:else}
    <ul class={sheet ? "-mx-4 border-t border-line" : "max-h-[min(44rem,calc(100dvh-13rem))] overflow-y-auto overscroll-contain"} bind:this={list} data-testid="slate-rows">
      {#each rows as r (rowKey(r))}
        {@const chosen = rowKey(r) === currentKey}
        {@const b = featured(r.backs, mine)}
        {@const own = b ? mine.get(b.gsis_id) : undefined}
        <li>
          <button type="button" class="nx-row flex w-full items-start gap-2.5 border-b border-line py-2.5 pr-2.5 text-left focus-visible:-outline-offset-3 {sheet ? 'pl-4' : 'pl-3'}" class:on={chosen} aria-current={chosen ? "true" : undefined} onclick={() => onpick(r)} data-testid="slate-row" data-key={rowKey(r)} data-offense={r.offense}>
            <Face url={b?.headshot_url} name={b?.player_name ?? r.offense} size={38} tone={own ? "lime" : "none"} />
            <span class="min-w-0 flex-1">
              <span class="flex items-baseline justify-between gap-1.5">
                <span class="font-bold whitespace-nowrap {chosen ? 'text-accent' : 'text-ink'}">{teamLabel(r.offense)} {r.is_home ? "vs" : "at"} {teamLabel(r.defense)}</span>
                <span class="text-[11px] whitespace-nowrap text-ink-3">{whenWords(r)}</span>
              </span>
              <span class="block truncate text-xs text-ink-2">{b?.player_name ?? "No back with carries yet"}{#if own}<span class="text-accent">{` · ${SLOT_WORDS[own].replace("Your ", "your ")}`}</span>{/if}</span>
              {#if !own && isMine(r, mine)}<span class="block text-[11px] text-accent" data-testid="slate-idle">Your back here has no recent work</span>{/if}
              {#if r.has_change && r.fact}<span class="mt-0.5 line-clamp-2 text-[11px] leading-snug {TONE[r.fact.tone]}" data-testid="slate-fact">{r.fact.words}</span>{/if}
            </span>
          </button>
        </li>
      {/each}
    </ul>
  {/if}
</div>

<style>
  .chip {
    min-height: 44px;
    padding: 0 0.875rem;
    border: 1px solid var(--ll-line-strong);
    border-radius: 6px;
    font-size: 13px;
    font-weight: 700;
    color: var(--ll-ink-2);
  }
  .chip[aria-pressed="true"] {
    border-color: var(--ll-accent);
    background: var(--ll-accent-soft);
    color: var(--ll-accent);
  }
  .chip:disabled {
    opacity: 0.5;
  }
</style>
