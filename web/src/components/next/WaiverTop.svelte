<script lang="ts">
  // UX-1 · Waivers' answer: the player to add and the drop, or one "Hold your roster" with its reason; beside it when the
  // claim can be made and with what. Said once: nothing under it repeats the verdict. ISAF never writes to a roster.
  import type { ChangedLine, WaiverCard, Waivers } from "../../lib/api";
  import type { LinkContext } from "../../lib/md";
  import { f1, s1 } from "../../lib/decisions";
  import { providerShort } from "../../lib/providers";
  import { kickerOf, windowLabel } from "../../lib/waiverWords";
  import ClaimCard from "../../routes/decisions/ClaimCard.svelte";
  import ScreenHead from "../ScreenHead.svelte";

  let {
    data,
    ctx,
    hold,
    focus,
    closest,
    scoring,
    claimWith,
    rivals,
    newsOf,
  }: {
    data: Waivers;
    ctx: LinkContext;
    hold: Waivers["no_worthwhile_move"] | null;
    focus: WaiverCard | null; // the claim a link asked for (?add=)
    closest: string;
    scoring: string;
    claimWith: string;
    rivals: string[];
    newsOf: (c: WaiverCard) => ChangedLine[] | null;
  } = $props();

  const wk = $derived(data.week ?? 0);
  const last = $derived(data.horizon_last_week ?? wk);
  const top3 = $derived(data.top3 ?? []);
  const lead = $derived(focus ?? top3[0] ?? null);
  const rest = $derived(top3.filter((c) => c !== lead));
  const kick = $derived(lead ? kickerOf(lead, wk) : null);
  const span = $derived(last > wk ? `this week or over the ${windowLabel(wk, last)}` : "this week, the last one your league plays");
  const pts = (v: number) => (Math.abs(v) < 0.05 ? "0.0" : s1(v)); // never "+0.0" or "−0.0"
  const dl = $derived(data.deadline ?? null);
  const where = $derived(providerShort(data.league_id));
</script>

<ScreenHead eyebrow={`Waivers · week ${wk} · ${data.team_name ?? "your team"}`} title="Waivers" />

{#snippet facts()}
    <dl class="{lead ? 'divide-y divide-line' : 'divide-y divide-line sm:grid sm:grid-cols-[repeat(auto-fit,minmax(12rem,1fr))] sm:gap-x-6 sm:divide-y-0'} px-4 text-sm leading-snug" data-testid="waiver-timing">
      {#if dl?.words}
        <div class="py-3">
          <dt class="nx-cap">{dl.runs_words ? "Claims process" : "Claims"}</dt>
          <dd class="mt-1 font-semibold first-letter:uppercase" data-testid="waiver-deadline">
            {#if dl.runs_words}{#if dl.runs_at}<time datetime={dl.runs_at}>{dl.runs_words}</time>{:else}{dl.runs_words}{/if}{#if dl.kind_words}<span class="block font-normal text-ink-3">{dl.kind_words}</span>{/if}{:else}{dl.words}{/if}
          </dd>
        </div>
      {/if}
      {#if claimWith}
        <div class="py-3"><dt class="nx-cap">You claim with</dt><dd class="mt-1 font-semibold first-letter:uppercase" data-testid="waiver-eligibility">{claimWith}</dd></div>
      {/if}
      <div class="py-3">
        <dt class="nx-cap">Your week {wk} lineup</dt>
        <dd class="mt-1 font-semibold first-letter:uppercase" data-testid="waiver-lineup"><span class="tabnum">{f1(data.lineup_value)}</span> projected<span class="block font-normal text-ink-3">{scoring}{closest}</span></dd>
      </div>
    </dl>
    <details class="border-t border-line text-sm" data-testid="waiver-rules">
      <summary class="flex min-h-12 cursor-pointer items-center justify-between px-4 font-semibold">Locks and dropped players<span class="chev text-ink-3" aria-hidden="true">›</span></summary>
      <div class="space-y-2 px-4 pb-4 leading-snug text-ink-2">
        {#if dl?.lock}<p data-testid="waiver-lock">A player locks at his own kickoff. The next game starts <time datetime={dl.lock.kickoff}>{dl.lock.words}</time>.</p>{:else}<p>A player locks at his own kickoff.</p>{/if}
        {#if dl?.platform === "sleeper" && dl.clear_days}<p data-testid="waiver-clear">A dropped player is on waivers for {dl.clear_days} day{dl.clear_days === 1 ? "" : "s"} before anyone can add him.</p>{/if}
        <p>Claims are made in {where}. This page never changes your roster.</p>
      </div>
    </details>
{/snippet}

<div class="grid grid-cols-1 gap-4 {lead ? 'wide:grid-cols-[minmax(0,1.75fr)_minmax(17rem,1fr)] wide:items-start' : ''}" data-testid="waiver-lead">
  {#if lead}
    <div class="min-w-0"><ClaimCard card={lead} {ctx} lead focus={!!focus} testid={focus ? "claim-focused" : "top-move"} news={newsOf(lead)} kicker={focus ? null : (kick?.label ?? null)} kickerKey={kick?.key} kickerTestid="top-move-horizon" week={wk} {last} /></div>
    <section class="nx-panel wide:row-span-2">
      <h2 class="nx-h3 border-b border-line px-4 py-3">Before you claim</h2>
      {@render facts()}
    </section>
    {#if rest.length}
      <div class="min-w-0 space-y-3">
        <section class="nx-panel" data-testid="top3">
          <h2 class="nx-h3 border-b border-line px-4 py-3">{focus ? "The best claims" : rest.length === 1 ? "The other claim" : "Other claims"}</h2>
          <ul class="divide-y divide-line">
            {#each rest as c, i (`${c.move.add.sleeper_id}|${i}`)}<li><ClaimCard card={c} {ctx} compact testid="top-move" week={wk} {last} /></li>{/each}
          </ul>
        </section>
        {#each rivals as r, i (i)}<p class="text-sm font-semibold" data-testid="top-compete">{r}</p>{/each}
        {#if data.not_additive}<p class="text-sm text-ink-2" data-testid="not-additive">{data.not_additive}</p>{/if}
      </div>
    {/if}
  {:else}
    <section class="nx-panel" data-testid="waiver-hold">
      <div class="border-b border-line p-4">
        <h2 class="nx-h2">Hold your roster</h2>
        <p class="mt-2 text-base leading-snug text-ink-2" data-testid="waiver-answer">
          {#if hold?.add}
            The best claim is {hold.add}{hold.drop ? ` for ${hold.drop}` : ""}: <span class="tabnum">{pts(hold.best_net_week)}</span> this week and <span class="tabnum">{pts(hold.best_net_horizon)}</span> over {last > wk ? "the " : ""}{windowLabel(wk, last)} once the drop is counted. That is not worth the roster spot.
          {:else}
            No free agent improves your starters {span}.
          {/if}
        </p>
      </div>
      {@render facts()}
    </section>
  {/if}
</div>
