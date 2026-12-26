<script lang="ts">
  // CMP-1 · one number for two to four players, two marks each on one shared track that always holds 0: expected against
  // actual points, or the baseline weeks against the weeks chosen. The first mark is a square, the second a circle
  // (colour is never the only carrier); the values are printed beside the track. A missing value draws no mark.
  import { scaleOf, type ChartRow } from "../../lib/compareResearch";

  let { rows, heads }: { rows: ChartRow[]; heads: [string, string, string] } = $props();
  const pct = $derived(scaleOf(rows.flatMap((r) => [r.a, r.b])));
  const paired = $derived(heads[0] !== "");
  const zero = $derived(pct(0));
</script>

<div class="mb-1 flex flex-wrap gap-x-5 gap-y-1 text-sm text-ink-2" data-testid="research-legend">
  {#if paired}<span class="inline-flex items-center gap-2"><span class="h-3 w-3" style="background:var(--ll-series-1)" aria-hidden="true"></span>{heads[0]}</span>{/if}
  <span class="inline-flex items-center gap-2"><span class="h-3 w-3 rounded-full" style="background:var(--ll-div-hot)" aria-hidden="true"></span>{heads[1]}</span>
</div>
<ul class="divide-y divide-line" data-testid="research-chart">
  {#each rows as r (r.id)}
    <li class="ll-duo py-3.5" data-testid="research-chart-row" data-gsis={r.id}>
      <div class="ll-duo-name min-w-0">
        <div class="leading-tight font-semibold text-ink">{r.name}</div>
        <div class="text-xs text-ink-3" data-testid="research-chart-detail">{r.detail}</div>
      </div>
      <div class="ll-duo-track relative mx-2 h-5" aria-hidden="true">
        <span class="absolute inset-x-0 top-1/2 h-1 -translate-y-1/2 rounded-full bg-line"></span>
        {#if zero > 0}<span class="absolute inset-y-0 w-px bg-line-strong" style="left:{zero}%"></span>{/if}
        {#if r.a !== null && r.b !== null}<span
            class="absolute top-1/2 h-1 -translate-y-1/2 bg-ink-3"
            style="left:{Math.min(pct(r.a), pct(r.b))}%;width:{Math.abs(pct(r.b) - pct(r.a))}%"
          ></span>{/if}
        {#if r.a !== null}<span class="ll-mark" style="left:{pct(r.a)}%;background:var(--ll-series-1)" data-testid="research-mark-a"></span>{/if}
        {#if r.b !== null}<span class="ll-mark rounded-full" style="left:{pct(r.b)}%;background:var(--ll-div-hot)" data-testid="research-mark-b"></span>{/if}
      </div>
      <dl class="ll-duo-nums tabnum text-right">
        {#each heads as h, i (i)}
          {#if h}
            <div class="min-w-0">
              <dt class="text-xs leading-tight text-ink-3">{h}</dt>
              <dd class="text-lg leading-tight {i === 1 ? 'font-bold text-ink' : 'font-semibold text-ink-2'}" data-testid={`research-value-${["a", "b", "gap"][i]}`}>{r.text[i]}</dd>
            </div>
          {/if}
        {/each}
      </dl>
    </li>
  {/each}
</ul>

<style>
  /* a phone: the name and its numbers, the track under both; from 1024 px one line */
  .ll-duo {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    gap: 0.5rem;
  }
  .ll-duo-nums {
    display: grid;
    grid-auto-flow: column;
    grid-auto-columns: minmax(0, 1fr);
    gap: 0.5rem;
    align-items: end;
  }
  .ll-mark {
    position: absolute;
    top: 50%;
    width: 0.875rem;
    height: 0.875rem;
    transform: translate(-50%, -50%);
    box-shadow: 0 0 0 2px var(--ll-surface);
  }
  @media (min-width: 640px) {
    .ll-duo {
      grid-template-columns: minmax(9rem, 13rem) minmax(0, 1fr) minmax(0, 18rem);
      align-items: center;
      gap: 1rem;
    }
  }
</style>
