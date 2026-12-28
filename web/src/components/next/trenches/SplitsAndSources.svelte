<script lang="ts">
  // UX-1: the two backs' games together and apart (only with enough of both), and the method's words with each source's time.
  import type { TrGame } from "../../../lib/api";
  import { localStamp } from "../../../lib/next/trenches";
  import { gamesWords, ofWords, pctWords, weekWords } from "../../../lib/trenches";

  let { d, show }: { d: TrGame; show: "splits" | "sources" } = $props();
  const halves = $derived(
    d.splits?.status === "ready" ? ([{ label: "Both played", s: d.splits.together }, { label: "Only one played", s: d.splits.apart }] as const).flatMap((x) => (x.s ? [{ label: x.label, s: x.s }] : [])) : [],
  );
</script>

{#if show === "splits"}
  {#if halves.length}
    <section class="nx-panel p-4" aria-labelledby="nx-splits-h" data-testid="splits">
      <h3 id="nx-splits-h" class="nx-h2">Together and apart</h3>
      <p class="mt-1 text-xs text-ink-3">Share of team carries, this season.</p>
      {#each halves as h (h.label)}
        <p class="mt-3 text-[13px]"><b>{h.label}</b> <span class="text-ink-3">{gamesWords(h.s.games)}{h.s.weeks.length ? `, ${weekWords(h.s.weeks)}` : ""}</span></p>
        {#each h.s.rows as r (r.gsis_id)}<p class="tabnum mt-1 flex justify-between gap-2"><span class="min-w-0">{r.player_name}</span><span class="shrink-0"><b>{pctWords(r.carries, r.team_rushes)}</b> <span class="text-xs text-ink-3">{ofWords(r.carries, r.team_rushes)}</span></span></p>{/each}
      {/each}
      <p class="mt-3 text-xs text-ink-3">The second group pools every game with just one of them, whichever he was.</p>
    </section>
  {/if}
{:else}
  <div class="space-y-4 leading-snug" data-testid="sources">
    <ul class="space-y-2.5">
      {#each d.sources as s (s.key)}
        <li>
          <b>{s.label}</b>{#if s.provider}<span class="text-ink-2">{`, ${s.provider}`}</span>{/if}
          <span class="block text-xs {s.stale ? 'text-warn' : 'text-ink-3'}">{s.fetched_at ? `Read ${localStamp(s.fetched_at)}` : "Not read"}{s.stale ? ". Out of date" : ""}.{s.note ? ` ${s.note}` : ""}</span>
        </li>
      {/each}
    </ul>
    {#if d.front.coverage?.words}<p class="text-xs text-ink-3">{d.front.coverage.words}</p>{/if}
    <dl class="space-y-2.5 border-t border-line pt-4">
      {#each d.definitions as x (x.term)}<div><dt class="font-bold">{x.term}</dt><dd class="text-ink-2">{x.words}</dd></div>{/each}
    </dl>
    <p class="border-t border-line pt-3 text-xs text-ink-3">Method {d.method}{d.updated_at ? `, updated ${localStamp(d.updated_at)}` : ""}. Research only: nothing here changes a projection, a start or sit call, or a rank.</p>
  </div>
{/if}
