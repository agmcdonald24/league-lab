<script lang="ts">
  // ---- TR-1: the week's offenses, one row each per game (desktop; a phone has the picker): the opponent, the backs with
  // work, one short change. Your backs are named with where they sit on your roster.
  import type { TrRosterSlot, TrSlateRow } from "../../lib/api";
  import { kickoffWords } from "../../lib/rbwatch";
  import { teamLabel } from "../../lib/theme";
  import { isMine, rowKey, slateBacks, SLOT_WORDS, STATE_WORDS, TONE_CLASS } from "../../lib/trenches";

  let {
    rows,
    total,
    mine,
    currentKey,
    onpick,
  }: { rows: TrSlateRow[]; total: number; mine: ReadonlyMap<string, TrRosterSlot>; currentKey: string; onpick: (r: TrSlateRow) => void } = $props();

  // the selected row stays in the list's own view (the list scrolls, the page does not)
  let list = $state<HTMLElement | null>(null);
  $effect(() => {
    const el = list?.querySelector<HTMLElement>(`[data-key="${CSS.escape(currentKey)}"]`);
    if (!el || !list) return;
    const top = el.offsetTop - list.offsetTop;
    if (top < list.scrollTop || top + el.offsetHeight > list.scrollTop + list.clientHeight) list.scrollTop = top - 60;
  });
</script>

<div class="overflow-hidden rounded-lg border border-line bg-surface wide:sticky wide:top-3" style="box-shadow:var(--ll-shadow)">
  <p class="ll-label border-b border-line px-3 py-2.5" data-testid="trenches-count">{rows.length === total ? `${total} offenses` : `${rows.length} of ${total} offenses`}</p>
  <ul class="max-h-[calc(100vh-5rem)] divide-y divide-line overflow-y-auto" bind:this={list} data-testid="trenches-slate">
    {#each rows as r (rowKey(r))}
      {@const on = rowKey(r) === currentKey}
      <li>
        <button
          type="button"
          class="relative block w-full px-3 py-2.5 text-left focus-visible:outline-offset-[-3px] {on ? 'bg-accent-soft' : 'hover:bg-raised'}"
          aria-current={on ? "true" : undefined}
          onclick={() => onpick(r)}
          data-testid="trenches-row"
          data-key={rowKey(r)}
          data-offense={r.offense}
        >
          {#if on}<span class="absolute inset-y-0 left-0 w-1 bg-accent" aria-hidden="true"></span>{/if}
          <span class="flex items-baseline justify-between gap-2">
            <span class="font-bold text-ink">{teamLabel(r.offense)} <span class="font-normal text-ink-3">{r.is_home ? "vs" : "at"} {teamLabel(r.defense)}</span></span>
            <span class="text-xs whitespace-nowrap text-ink-3">{r.state ? STATE_WORDS[r.state] : kickoffWords(r.kickoff_at).replace(" ET", "")}</span>
          </span>
          <span class="mt-0.5 block text-sm leading-snug text-ink-2">
            {#each slateBacks(r, mine) as b, i (b.gsis_id)}{@const own = mine.get(b.gsis_id)}{i ? ", " : ""}{#if own}<strong class="text-ink" data-testid="trenches-own"><span aria-hidden="true">★&nbsp;</span>{b.player_name}</strong> <span class="text-xs">({SLOT_WORDS[own].toLowerCase()})</span>{:else}{b.player_name}{/if}{:else}<span class="text-ink-3">No back with carries yet</span>{/each}
            {#if isMine(r, mine) && !r.backs.some((b) => mine.has(b.gsis_id))}<span class="block text-xs font-semibold text-ink" data-testid="trenches-own-idle"><span aria-hidden="true">★&nbsp;</span>Your back here has no recent carry</span>{/if}
          </span>
          {#if r.fact}<span class="mt-0.5 block text-xs leading-snug {r.fact.tone === 'same' || r.fact.tone === 'unknown' ? '' : 'font-semibold'} {TONE_CLASS[r.fact.tone]}" data-testid="trenches-fact" data-tone={r.fact.tone}>{r.fact.words}</span>{/if}
        </button>
      </li>
    {/each}
  </ul>
</div>
