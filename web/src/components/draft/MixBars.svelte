<script lang="ts">
  // DY-1 (Iteration 39): one stacked bar per manager — their early-round picks by position (counts, not shares: the
  // number is printed in each segment wide enough to hold it, and every count is in the row's label for a reader).
  // Position colors are the app's tokens (lib/theme positionColor); "other" (K, DEF, IDP) is the muted ink.
  import type { DraftPosition } from "../../lib/api";
  import { positionColor } from "../../lib/theme";

  export interface MixRow {
    key: string;
    label: string;
    you: boolean;
    counts: Record<DraftPosition, number>;
    total: number;
  }

  let { rows, order = ["RB", "WR", "QB", "TE", "other"], testid = "mix-bars" }: { rows: MixRow[]; order?: DraftPosition[]; testid?: string } = $props();

  const color = (p: DraftPosition) => (p === "other" ? "var(--ll-ink-3)" : positionColor(p));
  const words = (r: MixRow) =>
    order
      .filter((p) => r.counts[p])
      .map((p) => `${r.counts[p]} ${p === "other" ? "K or DEF" : p}`)
      .join(", ");
</script>

<div class="space-y-2" data-testid={testid}>
  {#each rows as r (r.key)}
    <div class="grid grid-cols-[6.5rem_1fr] items-center gap-2 sm:grid-cols-[8.5rem_1fr]" data-testid="mix-row" data-you={r.you || undefined}>
      <span class="truncate text-sm {r.you ? 'font-bold text-accent' : 'text-ink-2'}" title={r.label}>{r.label}{r.you ? " (you)" : ""}</span>
      <div class="flex h-[22px] overflow-hidden rounded-sm bg-sunken" role="img" aria-label="{r.label}: {words(r) || 'no early picks'}">
        {#each order as p (p)}
          {@const n = r.counts[p] ?? 0}
          {@const pct = r.total ? (n / r.total) * 100 : 0}
          {#if n > 0}
            <span
              class="flex items-center justify-center text-[11px] leading-none font-bold text-white"
              style="width:{pct}%;background:{color(p)};text-shadow:0 0 2px rgba(0,0,0,.45)"
              title="{n} {p === 'other' ? 'K or DEF' : p}"
              aria-hidden="true">{pct >= 11 ? n : ""}</span
            >
          {/if}
        {/each}
      </div>
    </div>
  {/each}
</div>
