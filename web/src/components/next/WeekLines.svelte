<script lang="ts" module>
  import type { WeekCell } from "../../lib/compareResearch";
  export interface WeekLine {
    id: string;
    name: string;
    slot: number; // his colour and marker: kept while he is on the chart
    cells: WeekCell[];
    average: string; // over the whole window, as the table prints it
    sample: string; // "SEA · 5 games"
    href: string;
  }
</script>

<script lang="ts">
  // UX-1 · up to four players on one week axis. A week without a number is a gap in the line, and the table under the
  // chart says why (Bye, Out, —). The legend doubles as the readout: point at a week, tap it or use the arrow keys and
  // it shows that week's numbers.
  import { runsOf, ticksOf, LINE } from "../../lib/next/compareNext";
  import { shapePath } from "../../lib/scatterScene";
  import Icon from "./Icon.svelte";

  let {
    lines,
    benchmark = null,
    format,
    statName,
    onremove,
  }: {
    lines: WeekLine[];
    benchmark?: { label: string; values: (number | null)[]; average: string } | null;
    format: (v: number) => string;
    statName: string;
    onremove: (id: string) => void;
  } = $props();

  const H = 250;
  const PAD = { l: 42, r: 12, t: 12, b: 28 };
  let w = $state(560);
  let at = $state<number | null>(null);
  const weeks = $derived(lines[0]?.cells.map((c) => c.week) ?? []);
  const ticks = $derived(ticksOf([...lines.flatMap((l) => l.cells.map((c) => c.v)), ...(benchmark?.values ?? [])]));
  const lo = $derived(ticks[0]);
  const hi = $derived(ticks[ticks.length - 1]);
  const x = $derived((i: number) => PAD.l + 8 + (weeks.length < 2 ? (w - PAD.l - PAD.r) / 2 : (i * (w - PAD.l - PAD.r - 16)) / (weeks.length - 1)));
  const y = $derived((v: number) => PAD.t + (H - PAD.t - PAD.b) * (1 - (v - lo) / (hi - lo || 1)));
  const every = $derived(Math.max(1, Math.ceil(weeks.length / Math.max(2, Math.floor((w - PAD.l) / 38)))));
  const path = (vals: (number | null)[], run: number[]) => run.map((i, k) => `${k ? "L" : "M"}${x(i).toFixed(1)} ${y(vals[i]!).toFixed(1)}`).join("");
  const on = $derived(at !== null && at < weeks.length ? at : null);

  function point(e: PointerEvent & { currentTarget: HTMLElement }) {
    if (!weeks.length) return;
    const px = e.clientX - e.currentTarget.getBoundingClientRect().left;
    let best = 0;
    weeks.forEach((_, i) => {
      if (Math.abs(x(i) - px) < Math.abs(x(best) - px)) best = i;
    });
    at = best;
  }
  function key(e: KeyboardEvent) {
    const step = { ArrowLeft: -1, ArrowRight: 1 }[e.key];
    if (step) at = Math.max(0, Math.min(weeks.length - 1, on === null ? (step > 0 ? 0 : weeks.length - 1) : on + step));
    else if (e.key === "Home") at = 0;
    else if (e.key === "End") at = weeks.length - 1;
    else if (e.key === "Escape" && on !== null) at = null;
    else return;
    e.preventDefault();
  }
  const spoken = $derived(on === null ? "" : `Week ${weeks[on]}: ${lines.map((l) => `${l.name} ${l.cells[on].word}`).join(", ")}`);
</script>

<div data-testid="week-lines">
  <!-- svelte-ignore a11y_no_noninteractive_tabindex, a11y_no_noninteractive_element_interactions (arrow keys walk the weeks) -->
  <div
    class="relative w-full touch-pan-y rounded-sm"
    bind:clientWidth={w}
    role="group"
    tabindex="0"
    aria-label={`${statName} by week. Left and right arrows read each week; the table below has every value.`}
    onpointermove={point}
    onpointerdown={point}
    onpointerleave={(e) => e.pointerType === "mouse" && (at = null)}
    onkeydown={key}
    data-testid="week-lines-plot"
  >
    <svg width={w} height={H} class="block" aria-hidden="true">
      {#each ticks as t (t)}
        <line x1={PAD.l} x2={w - PAD.r} y1={y(t)} y2={y(t)} stroke={t === 0 ? "var(--ll-line-strong)" : "var(--ll-line)"} />
        <text x={PAD.l - 8} y={y(t) + 4} text-anchor="end" class="tick">{format(t).replace(/\.0+(?=%|$)/, "")}</text>
      {/each}
      {#each weeks as wk, i (wk)}
        {#if on !== null && every > 1 ? i === on || (i % every === 0 && Math.abs(i - on) >= every) : i % every === 0}<text x={x(i)} y={H - 8} text-anchor="middle" class="tick {i === on ? 'on' : ''}">W{wk}</text>{/if}
      {/each}
      {#if on !== null}<line x1={x(on)} x2={x(on)} y1={PAD.t} y2={H - PAD.b} stroke="var(--ll-ink-3)" />{/if}
      {#if benchmark}
        {#each runsOf(benchmark.values) as run (run[0])}<path d={path(benchmark.values, run)} fill="none" stroke="var(--ll-ink-3)" stroke-width="2" stroke-dasharray="3 5" />{/each}
      {/if}
      {#each lines as l (l.id)}
        {@const vals = l.cells.map((c) => c.v)}
        <g data-testid="week-line" data-gsis={l.id}>
          {#each runsOf(vals) as run (run[0])}<path d={path(vals, run)} fill="none" stroke={LINE[l.slot]} stroke-width="2" stroke-linejoin="round" data-testid="week-run" />{/each}
          {#each vals as v, i (i)}
            {#if v !== null}<path d={shapePath(l.slot, x(i), y(v), i === on ? 6.5 : 4.5)} fill={LINE[l.slot]} stroke="var(--ll-surface)" stroke-width="1.5" />{/if}
          {/each}
        </g>
      {/each}
    </svg>
  </div>
  <p class="sr-only" role="status">{spoken}</p>

  <div class="mt-1 flex items-baseline justify-between gap-3 border-b border-line pb-1.5 text-xs text-ink-3">
    <span class="font-bold">{on === null ? "Whole window" : `Week ${weeks[on]}`}</span><span class="pr-12">{statName}</span>
  </div>
  <ul data-testid="week-legend">
    {#each lines as l (l.id)}
      <li class="flex min-h-14 items-center gap-3 border-b border-line" data-testid="research-chip" data-gsis={l.id}>
        <svg width="26" height="16" class="shrink-0" aria-hidden="true"><path d="M0 8H26" stroke={LINE[l.slot]} stroke-width="2" /><path d={shapePath(l.slot, 13, 8, 5)} fill={LINE[l.slot]} /></svg>
        <span class="min-w-0 flex-1">
          <a class="ll-name block text-[15px] leading-tight font-bold break-words" href={l.href}>{l.name}</a>
          <span class="block text-xs text-ink-3">{l.sample}</span>
        </span>
        <span class="tabnum text-base font-bold">{on === null ? l.average : l.cells[on].word}</span>
        <button type="button" class="grid size-11 shrink-0 place-items-center rounded-md text-ink-3 hover:text-ink" aria-label={`Remove ${l.name}`} onclick={() => onremove(l.id)}><Icon name="close" /></button>
      </li>
    {/each}
    {#if benchmark}
      {@const v = on === null ? null : benchmark.values[on]}
      <li class="flex min-h-12 items-center gap-3 border-b border-line text-ink-2" data-testid="week-benchmark">
        <svg width="26" height="16" class="shrink-0" aria-hidden="true"><path d="M0 8H26" stroke="var(--ll-ink-3)" stroke-width="2" stroke-dasharray="3 5" /></svg>
        <span class="min-w-0 flex-1 text-sm">{benchmark.label}</span>
        <span class="tabnum mr-14 text-base font-bold">{on === null ? benchmark.average : v == null ? "—" : format(v)}</span>
      </li>
    {/if}
  </ul>

  <details class="mt-1" data-testid="week-values">
    <summary class="inline-flex min-h-11 cursor-pointer items-center gap-2 text-sm font-semibold">Weekly values<span class="chev" aria-hidden="true">›</span></summary>
    <!-- svelte-ignore a11y_no_noninteractive_tabindex (a keyboard scrolls the table sideways) -->
    <div class="overflow-x-auto" role="region" aria-label="Weekly values" tabindex="0">
      <table class="tabnum w-full text-sm">
        <thead
          ><tr class="border-b border-line text-ink-3"
            ><th scope="col" class="sticky left-0 bg-surface py-2 pr-3 text-left font-semibold">Player</th>{#each weeks as wk (wk)}<th scope="col" class="px-2 py-2 text-right font-semibold">W{wk}</th>{/each}</tr
          ></thead
        >
        <tbody>
          {#each lines as l (l.id)}
            <tr class="border-b border-line"
              ><th scope="row" class="sticky left-0 max-w-32 bg-surface py-2 pr-3 text-left font-semibold">{l.name}</th>{#each l.cells as c (c.week)}<td
                  class="px-2 py-2 text-right whitespace-nowrap {c.v === null ? 'text-ink-3' : ''}"
                  data-testid="week-value"
                  data-week={c.week}>{c.word}</td
                >{/each}</tr
            >
          {/each}
          {#if benchmark}
            <tr><th scope="row" class="sticky left-0 max-w-32 bg-surface py-2 pr-3 text-left font-normal text-ink-2">{benchmark.label}</th>{#each benchmark.values as v, i (i)}<td class="px-2 py-2 text-right text-ink-2">{v === null ? "—" : format(v)}</td>{/each}</tr>
          {/if}
        </tbody>
      </table>
    </div>
  </details>
</div>

<style>
  .tick {
    font-size: 12px;
    fill: var(--ll-ink-3);
    font-variant-numeric: tabular-nums;
  }
  .tick.on {
    fill: var(--ll-ink);
    font-weight: 700;
  }
</style>
