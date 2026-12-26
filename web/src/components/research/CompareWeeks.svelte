<script lang="ts">
  // CMP-2 · the chart's numbers as a table: a row per player (and the group), a column per week, the week picked on the
  // chart lit. Tap a week to move the chart. A week with no number says why (Bye, Out) or "—"; a real 0 prints 0.
  import type { Line } from "../../lib/compareGroup";

  let { lines, size, week, inPlay, label, onweek }: { lines: Line[]; size: number; week: number | null; inPlay: number | null; label: string; onweek: (week: number) => void } = $props();
  const weeks = $derived(lines[0]?.cells.map((c) => c.week) ?? []);
</script>

<!-- svelte-ignore a11y_no_noninteractive_tabindex (a keyboard scrolls the table sideways) -->
<div class="overflow-x-auto pb-2" role="region" aria-label={label} tabindex="0" data-testid="research-weeks-table">
  <table class="tabnum w-full text-sm">
    <thead>
      <tr class="border-b border-line-strong">
        <th scope="col" class="sticky left-0 z-10 min-w-32 bg-surface py-1 pr-2 pl-inset text-left font-semibold text-ink-3">Week</th>
        {#each weeks as w (w)}
          <th scope="col" class="p-0 text-right font-semibold {w === week ? 'bg-raised text-ink' : 'text-ink-3'}"
            ><button type="button" class="min-h-11 w-full min-w-14 px-2 text-right" aria-pressed={w === week} aria-label={`Show week ${w}${w === inPlay ? ", not complete" : ""}`} onclick={() => onweek(w)}>{w}{w === inPlay ? "*" : ""}</button></th
          >
        {/each}
      </tr>
    </thead>
    <tbody>
      {#each lines as l (l.id)}
        <tr class="border-b border-line" data-testid={l.ref ? "research-weeks-group" : "research-weeks-player"} data-gsis={l.id}>
          <th scope="row" class="sticky left-0 z-10 bg-surface py-2 pr-2 pl-inset text-left font-normal text-ink">{l.name}</th>
          {#each l.cells as c (c.week)}
            <td class="px-2 py-2 text-right {c.week === week ? 'bg-raised' : ''} {c.v === null ? 'text-ink-3' : 'text-ink'}" data-testid="research-week" data-week={c.week}
              >{c.word}{#if l.ref}<span class="block text-xs text-ink-3">{c.n}/{size}</span>{/if}</td
            >
          {/each}
        </tr>
      {/each}
    </tbody>
  </table>
  {#if inPlay && weeks.includes(inPlay)}<p class="px-inset pt-2 text-xs text-ink-3">* Not complete.</p>{/if}
</div>
