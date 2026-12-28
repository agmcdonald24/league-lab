<script lang="ts">
  // MR-1: what the defense has allowed to his position, its sample, and whether the projection already counts it.
  import type { AllowedRead } from "../../../lib/next/matchupRead";
  let { a, extra }: { a: AllowedRead | null; extra: string } = $props(); // extra: what is NOT in the projection
</script>

{#if a}
  <div class="mt-3 border-t border-line pt-3" data-testid="allowed">
    <p><span class="nx-num block text-2xl">{a.rank}</span><span class="mt-0.5 block text-xs leading-snug text-ink-2">{a.words}{#if a.sample}<span class="block text-ink-3">{a.sample}</span>{/if}</span></p>
    {#if a.changed}<p class="mt-1.5 text-xs leading-snug text-warn" data-testid="allowed-changed">Its regular corners have changed, so this rank is a weaker guide.</p>{/if}
    <p class="mt-1.5 text-xs leading-snug text-ink-3">{a.modeled ? `Points allowed are already in the projection. ${extra}` : extra}</p>
  </div>
{/if}
