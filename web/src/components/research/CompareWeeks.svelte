<script lang="ts">
  // CMP-1 · one number week by week, a panel per player on one shared scale. A week with no number draws no bar and says
  // why (Bye, Out) or "—"; a real 0 prints 0.
  import { scaleOf, type WeekCell } from "../../lib/compareResearch";

  let { players }: { players: { id: string; name: string; cells: WeekCell[] }[] } = $props();
  const pct = $derived(scaleOf(players.flatMap((p) => p.cells.map((c) => c.v))));
</script>

<div class="grid grid-cols-1 gap-3 sm:grid-cols-2" data-testid="research-weeks">
  {#each players as p (p.id)}
    <div class="rounded-md bg-raised p-3" data-testid="research-weeks-player" data-gsis={p.id}>
      <h3 class="mb-2 font-semibold text-ink">{p.name}</h3>
      <dl class="tabnum space-y-1 text-sm">
        {#each p.cells as c (c.week)}
          <div class="grid grid-cols-[2.5rem_minmax(0,1fr)_3.75rem] items-center gap-2" data-testid="research-week" data-week={c.week}>
            <dt class="text-ink-3"><abbr class="no-underline" title={`Week ${c.week}`}>W{c.week}</abbr></dt>
            <dd class="contents">
              <span class="relative h-3" aria-hidden="true">
                {#if c.v !== null && c.v !== 0}<span
                    class="absolute inset-y-0 rounded-sm"
                    style="left:{Math.min(pct(0), pct(c.v))}%;width:{Math.abs(pct(c.v) - pct(0))}%;background:var(--ll-series-1)"
                    data-testid="research-week-bar"
                  ></span>{/if}
              </span>
              <span class="text-right {c.v === null ? 'text-ink-3' : 'font-semibold text-ink'}">{c.word}</span>
            </dd>
          </div>
        {/each}
      </dl>
    </div>
  {/each}
</div>
