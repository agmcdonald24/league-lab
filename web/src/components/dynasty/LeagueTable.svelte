<script lang="ts">
  // Every roster of the league on one valuation date and format: player value (always ranked), draft capital and the
  // combined total as ranges where a slot is not confirmed, and the combined rank only when every roster's picks are
  // priced (else the reason, in words). Never a midpoint, never an unpriced pick as 0.
  import type { FranchiseSheet } from "../../lib/api";
  import Card from "../Card.svelte";
  import { fmt, range, rankWords } from "./fmt";

  let { sheet, mine, formatWords }: { sheet: FranchiseSheet; mine: number | null; formatWords: string } = $props();

  const max = $derived(Math.max(1, ...sheet.rosters.map((x) => x.total.value_max)));
  const combined = $derived(sheet.combined_rank);
</script>

<Card title="League by franchise value" testid="dynasty-rosters">
  <p class="mb-2 text-sm text-ink-3" data-testid="dynasty-rank-words">
    Player value in {formatWords}, ranked for every roster.
    {#if combined?.available}{combined.words}{:else if combined}<span data-testid="dynasty-combined-off">No combined rank: {combined.words}</span>{/if}
  </p>
  <div class="space-y-2">
    {#each sheet.rosters as t (t.roster_id)}
      {@const you = mine === t.roster_id}
      <div class="grid grid-cols-[1.5rem_1fr_auto] items-start gap-x-2" data-testid="dyn-roster" data-you={you || undefined}>
        <span class="tabnum text-sm font-bold text-ink-3" title="Player-only rank">{t.players.rank}</span>
        <span class="min-w-0">
          <span class="block truncate text-sm {you ? 'font-bold text-accent' : 'font-semibold text-ink'}">{t.team_name}{you ? " (you)" : ""}</span>
          <span class="relative block h-1.5 overflow-hidden rounded-sm bg-sunken" aria-hidden="true">
            <span class="absolute inset-y-0 left-0 rounded-sm opacity-40" style="width:{(t.total.value_max / max) * 100}%;background:{you ? 'var(--ll-accent)' : 'var(--ll-ink-3)'}"></span>
            <span class="absolute inset-y-0 left-0 rounded-sm" style="width:{(t.players.value / max) * 100}%;background:{you ? 'var(--ll-accent)' : 'var(--ll-ink-3)'}"></span>
          </span>
          <span class="block text-xs text-ink-3">
            {t.players.n_valued} of {t.players.n_players} players priced
            {#if t.picks.available}· picks {range(t.picks.value_min, t.picks.value_max, t.picks.n ? "unpriced" : "none")}{#if t.picks.unpriced}
                ({t.picks.unpriced} unpriced){/if}{/if}
            {#if t.combined_rank}· combined rank {rankWords(t.combined_rank)}{/if}
          </span>
        </span>
        <span class="text-right">
          <span class="tabnum block text-sm font-bold text-ink" data-testid="dyn-roster-players">{fmt(t.players.value)}</span>
          {#if t.total.includes_picks && (t.picks.n ?? 0) > 0}<span class="tabnum block text-xs text-ink-3" data-testid="dyn-roster-total">{range(t.total.value_min, t.total.value_max)} with picks</span>{/if}
        </span>
      </div>
    {/each}
  </div>
  <p class="mt-3 text-xs text-ink-3">The number is the player-only rank and the dark bar player value; the light bar reaches the top of the range with picks.</p>
</Card>
