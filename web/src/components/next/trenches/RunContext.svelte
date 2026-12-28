<script lang="ts">
  // UX-1: both run games over each team's own last six, beside the league, with the runs behind each rate.
  import type { TrGame, TrRunSide } from "../../../lib/api";
  import { teamLabel } from "../../../lib/theme";
  import { ofWords, weekWords } from "../../../lib/trenches";
  import { bigPct } from "../../../lib/next/trenches";

  let { d }: { d: TrGame } = $props();
  const sides = $derived<{ key: string; label: string; s: TrRunSide | null }[]>([
    { key: "offense", label: `${teamLabel(d.offense)} runs`, s: d.run.offense },
    { key: "defense", label: `vs ${teamLabel(d.defense)}`, s: d.run.defense },
    { key: "league", label: "League", s: d.run.league },
  ]);
  const RATES = [
    { key: "success", label: "Successful", of: (s: TrRunSide | null) => [s?.success_n, s?.epa_known] as const },
    { key: "stuff", label: "Stopped", of: (s: TrRunSide | null) => [s?.stuff_n, s?.yards_known] as const },
  ];
</script>

<section class="nx-panel p-4" aria-labelledby="nx-run-h" data-testid="run-context">
  <h3 id="nx-run-h" class="nx-h2">Run game</h3>
  {#if d.run.status === "missing"}
    <p class="mt-2 text-ink-2">Rushing numbers for these teams are not available yet.</p>
  {:else}
    <table class="mt-2 w-full table-fixed">
      <thead>
        <tr class="text-xs text-ink-3"><th scope="col" class="w-[28%]"><span class="sr-only">Rate</span></th>{#each sides as x (x.key)}<th scope="col" class="py-1.5 text-right font-bold">{x.label}</th>{/each}</tr>
      </thead>
      <tbody class="tabnum">
        {#each RATES as r (r.key)}
          <tr class="border-t border-line align-top">
            <th scope="row" class="py-2.5 text-left text-[13px] font-bold">{r.label}</th>
            {#each sides as x (x.key)}{@const [n, den] = r.of(x.s)}<td class="py-2 text-right" data-side={x.key} data-rate={r.key}>{#if n == null || !den}<span class="text-xs text-ink-3">Unavailable</span>{:else}<span class="nx-num text-xl {x.key === 'league' ? 'text-ink-2' : ''}">{bigPct(n, den)}</span><span class="mt-0.5 block text-[11px] text-ink-3">{ofWords(n, den)}</span>{/if}</td>{/each}
          </tr>
        {/each}
      </tbody>
    </table>
    <p class="mt-1.5 text-xs leading-snug text-ink-3">{#each sides.slice(0, 2) as x (x.key)}{#if x.s?.weeks?.length}{`${x.label}: ${x.s.attempts ?? "unknown"} attempts, ${weekWords(x.s.weeks)}. `}{/if}{/each}{d.run.definition ?? ""}</p>
  {/if}
</section>
