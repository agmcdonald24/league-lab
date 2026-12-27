<script lang="ts">
  // ---- TR-1: the line slot by slot over its last games, then this week's projection. A game whose slots are not certain
  // lists its five as names across the rows. What changed since the last game stays apart from the week 1 comparison.
  // The table scrolls inside its own box with the slot column held; the page never scrolls sideways.
  import type { TrFact, TrGame } from "../../lib/api";
  import { teamLabel } from "../../lib/theme";
  import { lineColumns, SLOTS, surname, TONE_CLASS, type LineCell } from "../../lib/trenches";

  let { d, changes }: { d: TrGame; changes: TrFact[] } = $props();
  const cols = $derived(lineColumns(d.line));
  const past = $derived(cols.filter((c) => c.week !== null));
  const anySlots = $derived(cols.some((c) => c.slots));
  const off = $derived(teamLabel(d.offense));
  // a phone shows part of the table: start at the latest games and this week's projection
  let box = $state<HTMLElement | null>(null);
  $effect(() => {
    if (box && cols.length) box.scrollLeft = box.scrollWidth;
  });
  const MARK = { new: "New", moved: "Moved" } as const;
</script>

{#snippet cell(x: LineCell | null)}
  {#if x}
    <span class="block leading-tight font-semibold {x.mark ? 'text-accent' : 'text-ink'}" title={x.player_name}>{surname(x.player_name)}</span>
    <span class="tabnum block text-[11px] leading-tight text-ink-3">{#if x.mark}<strong class="text-accent">{MARK[x.mark]}</strong>{x.snaps != null ? " · " : ""}{/if}{x.snaps != null ? x.snaps : ""}</span>
  {:else}<span class="text-ink-3">Unknown</span>{/if}
{/snippet}

<section class="space-y-3 rounded-lg border border-line bg-surface p-3 wide:p-4" style="box-shadow:var(--ll-shadow)" aria-labelledby="trenches-history-h" data-testid="trenches-history">
  <div>
    <h4 id="trenches-history-h" class="text-lg font-bold">{off} line, game by game</h4>
    <p class="text-sm leading-snug text-ink-2">The five linemen with the most snaps in {past.length === 1 ? "the last game" : past.length ? `each of the last ${past.length} games` : "each game"}, then this week's projection.</p>
  </div>
  {#if d.line.status === "missing" && !past.length}
    <p class="ll-empty text-sm" data-testid="trenches-history-missing">{d.line.reason ?? "The line's history is not available."}</p>
  {:else if !past.length}
    <p class="ll-empty text-sm" data-testid="trenches-history-missing">No completed game yet this season to compare with.</p>
  {/if}
  {#if cols.length}
    <!-- svelte-ignore a11y_no_noninteractive_tabindex (a scrolling region the keyboard can reach) -->
    <div class="overflow-x-auto rounded-md border border-line focus-visible:outline-offset-[-3px]" tabindex="0" role="region" aria-label={`${off} line by game`} bind:this={box} data-testid="trenches-table">
      <table class="w-full min-w-max border-separate border-spacing-0 text-left text-sm">
        <thead>
          <tr>
            <th scope="col" class="sticky left-0 z-10 border-r border-b border-line bg-surface px-2.5 py-2 text-xs font-semibold text-ink-3">{anySlots ? "Slot" : "Line"}</th>
            {#each cols as c (c.key)}<th scope="col" class="border-b border-line px-2.5 py-2 text-xs font-semibold {c.week === null ? 'bg-accent-soft text-ink' : 'text-ink-3'}">{c.week === null ? "Projected" : `Wk ${c.week}`}<span class="block font-normal">{c.week === null ? `Wk ${d.week}` : teamLabel(c.opponent)}</span></th>{/each}
          </tr>
        </thead>
        <tbody>
          {#each SLOTS as slot, i (slot)}
            <tr>
              <th scope="row" class="sticky left-0 z-10 border-r border-line bg-surface px-2.5 py-1.5 text-xs font-extrabold text-ink {i ? 'border-t' : ''}">{anySlots ? slot : i + 1}</th>
              {#each cols as c (c.key)}
                {#if c.slots}
                  <td class="border-line px-2.5 py-1.5 align-top {i ? 'border-t' : ''} {c.week === null ? 'bg-accent-soft' : ''}">{@render cell(c.slots[slot])}</td>
                {:else if !anySlots}
                  <td class="border-line px-2.5 py-1.5 align-top {i ? 'border-t' : ''} {c.week === null ? 'bg-accent-soft' : ''}">{@render cell(c.names[i] ?? null)}</td>
                {:else if i === 0}
                  <td rowspan={SLOTS.length} class="border-l border-line px-2.5 py-1.5 align-top {c.week === null ? 'bg-accent-soft' : 'bg-raised'}">
                    <span class="mb-1 block text-[11px] text-ink-3">Slots not certain</span>
                    <span class="block space-y-1.5">{#each c.names as n (n.gsis_id)}<span class="block">{@render cell(n)}</span>{:else}<span class="text-ink-3">Unavailable</span>{/each}</span>
                  </td>
                {/if}
              {/each}
            </tr>
          {/each}
        </tbody>
      </table>
    </div>
    <p class="text-xs text-ink-3">The small number is his offensive snaps.{!anySlots ? " The slots are not certain, so each column is a list of names, not positions." : ""}</p>
  {/if}
  <div class="grid grid-cols-1 gap-3 text-sm leading-snug sm:grid-cols-2">
    <div data-testid="trenches-since-last">
      <h5 class="font-semibold">Since the last game</h5>
      {#if d.line.continuity}<p class="text-ink-2">{d.line.continuity.words}</p>{/if}
      {#each changes as c (c.key)}<p class="font-semibold {TONE_CLASS[c.tone]}">{c.words}</p>{:else}<p class="text-ink-2">No change is known in either unit.</p>{/each}
    </div>
    <div data-testid="trenches-since-opening">
      <h5 class="font-semibold">Since the first game</h5>
      <p class="text-ink-2">{d.line.opening?.words ?? "No earlier game to compare with."}</p>
    </div>
  </div>
</section>
