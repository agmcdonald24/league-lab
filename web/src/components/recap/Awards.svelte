<script lang="ts">
  // The awards. Each one opens on a tap (a native disclosure: keyboard and screen reader for free) to the rows it
  // was decided on, with what it measures and its unit — an award for activity says activity.
  import type { RecapSuperlative } from "../../lib/api";

  let { items, isYou }: { items: RecapSuperlative[]; isYou: (rid: number | null | undefined) => boolean } = $props();
  const fmt = (v: number, unit: string) => (unit === "adds" || unit === "trades" ? String(Math.round(v)) : unit === "value" ? `${v > 0 ? "+" : ""}${Math.round(v).toLocaleString()}` : v.toFixed(1));
</script>

<ul class="grid grid-cols-2 items-start gap-2 wide:grid-cols-4">
  {#each items as s (s.key)}
    <li data-testid="superlative" data-award={s.key} data-you={isYou(s.roster_id) || undefined}>
      <details class="rounded-md bg-sunken">
        <summary class="min-h-11 cursor-pointer list-none px-2.5 py-1.5 [&::-webkit-details-marker]:hidden" data-testid="superlative-summary">
          <div class="ll-label flex items-start justify-between gap-1"><span>{s.title}</span><span class="text-accent normal-case tracking-normal" data-testid="superlative-more">Numbers</span></div>
          <div class="text-sm font-semibold break-words {isYou(s.roster_id) ? 'text-accent' : 'text-ink'}">{s.team_name}{isYou(s.roster_id) ? " (you)" : ""}</div>
          <div class="text-xs text-ink-2">{s.why}</div>
        </summary>
        <div class="border-t border-line px-2.5 py-1.5 text-xs text-ink-2" data-testid="superlative-rows">
          <p class="mb-1 text-ink-3">Measured by {s.metric} ({s.unit}).</p>
          <ol class="space-y-0.5 tabnum">
            {#each s.rows as r, i (i)}
              <li class="flex justify-between gap-2 {isYou(r.roster_id) ? 'font-semibold text-accent' : ''}">
                <span class="min-w-0 break-words">{i + 1}. {r.team_name}{r.label ? ` · ${r.label}` : ""}</span><span class="shrink-0">{fmt(r.value, s.unit)}</span>
              </li>
            {/each}
          </ol>
        </div>
      </details>
    </li>
  {/each}
</ul>
