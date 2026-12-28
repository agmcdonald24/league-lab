<script lang="ts">
  // MX-3 (docs/PLAY_EVIDENCE.md): one list for every play log on the site. A row is one play: when it was, the
  // play-by-play's own text, who was credited (a sack nobody was credited with says so), the named target and what the
  // chart recorded. "Credited" is the play-by-play's word: nothing here says who was covering or whose sack it was,
  // beyond the chart's own flag. Eight plays, then the rest on request.
  import type { PxEvent } from "../../lib/api";
  import { chartedWords, clockWords, creditsOf, downWords, eventKey, FAULT_WORDS, gameWords, NOBODY, outcomeWords } from "../../lib/playEvidence";

  let {
    events,
    about,
    mark = null,
    empty = "No credited play in these games.",
    testid = "play-log",
  }: {
    events: PxEvent[] | null | undefined;
    about: "offense" | "defense"; // whose log it is: the opponent shown is the other side
    mark?: string | null; // the words on a play with `vs_defense`
    empty?: string;
    testid?: string;
  } = $props();
  const FIRST = 8;
  let all = $state(false);
  const list = $derived(events ?? []);
  const shown = $derived(all ? list : list.slice(0, FIRST));
</script>

{#if list.length}
  <ol class="grid" data-testid={testid}>
    {#each shown as e (eventKey(e))}
      {@const credits = creditsOf(e)}
      {@const charted = chartedWords(e)}
      {@const outcome = outcomeWords(e)}
      <li class="border-t border-line py-2.5 first:border-t-0" data-testid="play" data-kind={e.kind} data-vs={e.vs_defense ? "yes" : undefined}>
        <p class="flex flex-wrap items-baseline gap-x-2 text-xs text-ink-3">
          <b class="text-ink-2">{gameWords(e, about)}</b>
          {#if clockWords(e)}<span>{clockWords(e)}</span>{/if}
          {#if downWords(e)}<span>{downWords(e)}</span>{/if}
          {#if mark && e.vs_defense}<b class="rounded-sm border border-line-strong px-1.5 text-ink" data-testid="play-vs">{mark}</b>{/if}
        </p>
        {#if e.text}<p class="mt-1 text-[13px] leading-snug break-words">{e.text}</p>{/if}
        <p class="mt-1 text-[13px] leading-snug" data-testid="play-credit">
          {#if credits.every((c) => c.name === null)}
            <span class="text-ink-2">{NOBODY}</span>
          {:else}
            <span class="text-ink-3">Credited:</span>
            {#each credits as c, i (c.key)}{i ? ", " : " "}{#if c.name}<b>{c.name}</b> <span class="text-ink-2">({c.roles})</span>{:else}<span class="text-ink-2">{NOBODY.toLowerCase()} ({c.roles})</span>{/if}{/each}
          {/if}
        </p>
        {#if e.target?.name || outcome || charted || e.qb_fault}
          <p class="mt-0.5 text-xs leading-snug text-ink-3">
            {#if e.target?.name}<span data-testid="play-target">Thrown to {e.target.name}{e.target.position ? ` (${e.target.position})` : ""}. </span>{/if}
            {#if outcome}<span>{outcome}. </span>{/if}
            {#if charted}<span data-testid="play-charted">Charted: {charted}. </span>{/if}
            {#if e.qb_fault}<span data-testid="play-fault" data-fault={e.qb_fault}>Whose sack: {FAULT_WORDS[e.qb_fault]}.</span>{/if}
          </p>
        {/if}
      </li>
    {/each}
  </ol>
  {#if list.length > FIRST && !all}
    <button type="button" class="nx-btn mt-1 w-full" onclick={() => (all = true)} data-testid="play-all">Show all {list.length}</button>
  {/if}
{:else}
  <p class="py-2 text-[13px] text-ink-2" data-testid="{testid}-empty">{empty}</p>
{/if}
