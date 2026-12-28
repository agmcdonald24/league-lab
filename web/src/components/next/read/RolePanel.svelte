<script lang="ts">
  // MR-1: his role, his earlier games beside his latest, per game he played. The rows, the split and the one flagged row are
  // the player card's (`evidence`). A row the feed does not have is left out, never 0.
  import type { CardEvidence } from "../../../lib/api";
  import { evidenceHeads, evidenceValue } from "../../../lib/player-top";

  let { id, name, usage, state, absent = null }: { id: string; name: string; usage: CardEvidence | null; state: "loading" | "failed" | "ready"; absent?: string | null } = $props();
  const heads = $derived(usage ? evidenceHeads(usage) : null);
</script>

<section class="nx-panel p-4" aria-labelledby={id} data-testid="role-panel" data-state={state}>
  <p class="nx-cap nx-sky">Player role · per game played</p>
  <h3 {id} tabindex="-1" class="nx-h3 mt-1.5 scroll-mt-20 focus-visible:outline-offset-3">{name}, lately</h3>
  {#if usage && heads}
    <table class="mt-2 w-full">
      <thead>
        <tr class="text-xs text-ink-3"><th scope="col" class="py-1.5 text-left font-bold">Usage</th><th scope="col" class="py-1.5 pl-2 text-right font-bold">{heads.earlier}</th><th scope="col" class="py-1.5 pl-2 text-right font-bold">{heads.recent}</th></tr>
      </thead>
      <tbody class="tabnum">
        {#each [...usage.rows, ...(usage.beyond ? [usage.beyond] : [])] as r (r.metric)}
          <tr class="border-t border-line {r.flag ? 'nx-sky' : ''}" data-testid="role-row" data-metric={r.metric} data-flag={r.flag}>
            <th scope="row" class="py-2 text-left text-[13px] font-bold">{r.label}{#if r.flag}<span class="ml-1.5 text-[11px] font-normal">Changed</span>{/if}</th>
            <td class="py-2 pl-2 text-right">{evidenceValue(r, r.earlier)}</td>
            <td class="py-2 pl-2 text-right font-bold">{evidenceValue(r, r.recent)}</td>
          </tr>
        {/each}
      </tbody>
    </table>
    <p class="mt-1.5 text-xs leading-snug text-ink-3">Games he played this season, through week {usage.through_week}. Games he missed are not counted.{usage.rows.some((r) => r.metric === "red_zone_touches") ? " Red zone: inside the opponent’s 20, carries and targets." : ""}</p>
  {:else if state === "loading"}
    <div class="ll-skel mt-3 h-28" role="status"><span class="sr-only">Loading his usage…</span></div>
  {:else}
    <p class="mt-2 text-sm text-ink-2" data-testid="role-none">{state === "failed" ? "Unavailable: his usage did not load." : (absent ?? "Not enough games this season to compare.")}</p>
  {/if}
</section>
