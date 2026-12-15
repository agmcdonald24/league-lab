<script lang="ts">
  // DY-1 (Iteration 39): when each manager took their first quarterback and first tight end, one dot per draft
  // (the round on the x axis, a row per manager; the dots of several seasons at one round sit a little apart). A
  // draft with no pick at the position is a hollow mark in the "none" column — unknown is not zero, and never is a
  // fact worth showing. Inline SVG at the measured width (the chart kit's way), colors from the position tokens.
  import { positionColor } from "../../lib/theme";

  export interface TimingRow {
    key: string;
    label: string;
    you: boolean;
    qb: { season: number; round: number | null }[];
    te: { season: number; round: number | null }[];
  }

  let { rows, rounds, testid = "timing-dots" }: { rows: TimingRow[]; rounds: number; testid?: string } = $props();

  let width = $state(340);
  const ROW = 26;
  const M = { l: 92, r: 12, t: 6, b: 24 };
  const cols = $derived(Math.max(1, rounds) + 1); // + the "none" column
  const plotW = $derived(Math.max(60, width - M.l - M.r));
  const step = $derived(plotW / cols);
  const x = (round: number | null) => M.l + ((round === null ? cols : round) - 0.5) * step;
  const y = (i: number) => M.t + i * ROW + ROW / 2;
  const height = $derived(M.t + rows.length * ROW + M.b);
  const every = $derived(step < 22 ? 2 : 1); // narrow: label every other round
  const QB = positionColor("QB");
  const TE = positionColor("TE");
  const R = 5;
  // the seasons' dots at one round fan out vertically so three seasons at R4 are three marks, not one
  const jitter = (idx: number, n: number) => (n <= 1 ? 0 : (idx - (n - 1) / 2) * 5);
  const short = (s: string) => (s.length > 13 ? s.slice(0, 12) + "…" : s);
</script>

<div class="min-w-0" bind:clientWidth={width} data-testid={testid}>
  <div class="mb-1.5 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-ink-2" aria-hidden="true">
    <span class="inline-flex items-center gap-1.5"><span class="inline-block h-2.5 w-2.5 rounded-full" style="background:{QB}"></span>First QB</span>
    <span class="inline-flex items-center gap-1.5"><span class="inline-block h-2.5 w-2.5 rounded-full" style="background:{TE}"></span>First TE</span>
    <span class="inline-flex items-center gap-1.5"><span class="inline-block h-2.5 w-2.5 rounded-full border-2 border-ink-3"></span>none that draft</span>
  </div>
  <svg {width} {height} viewBox="0 0 {width} {height}" role="img" aria-label="First quarterback and first tight end by round, one dot per draft, a row per manager">
    {#each Array.from({ length: cols }, (_, i) => i + 1) as c (c)}
      <line x1={M.l + (c - 0.5) * step} x2={M.l + (c - 0.5) * step} y1={M.t} y2={height - M.b} stroke="var(--ll-grid)" stroke-width="1" />
      {#if c > rounds || ((c - 1) % every === 0 && (c < rounds || step >= 36))}
        <text x={M.l + (c - 0.5) * step} y={height - 7} text-anchor="middle" font-size="11" fill="var(--ll-ink-3)">{c > rounds ? "none" : c}</text>
      {/if}
    {/each}
    {#each rows as r, i (r.key)}
      <text x={M.l - 8} y={y(i) + 4} text-anchor="end" font-size="12" font-weight={r.you ? 700 : 500} fill={r.you ? "var(--ll-accent)" : "var(--ll-ink-2)"}>
        <title>{r.label}</title>{short(r.label)}{r.you ? " ★" : ""}
      </text>
      <line x1={M.l} x2={width - M.r} y1={y(i) + ROW / 2} y2={y(i) + ROW / 2} stroke="var(--ll-grid)" stroke-width="1" />
      {#each r.qb as d, j (`${d.season}-qb`)}
        <circle cx={x(d.round)} cy={y(i) + jitter(j, r.qb.length) - 3} r={R} fill={d.round === null ? "none" : QB} stroke={d.round === null ? QB : "var(--ll-surface)"} stroke-width={d.round === null ? 2 : 1.5} data-testid="dot-qb">
          <title>{r.label}, {d.season}: {d.round === null ? "no quarterback drafted" : `first quarterback in round ${d.round}`}</title>
        </circle>
      {/each}
      {#each r.te as d, j (`${d.season}-te`)}
        <circle cx={x(d.round)} cy={y(i) + jitter(j, r.te.length) + 3} r={R} fill={d.round === null ? "none" : TE} stroke={d.round === null ? TE : "var(--ll-surface)"} stroke-width={d.round === null ? 2 : 1.5} data-testid="dot-te">
          <title>{r.label}, {d.season}: {d.round === null ? "no tight end drafted" : `first tight end in round ${d.round}`}</title>
        </circle>
      {/each}
    {/each}
  </svg>
  <div class="mt-0.5 text-center text-xs text-ink-3">Draft round</div>
</div>
