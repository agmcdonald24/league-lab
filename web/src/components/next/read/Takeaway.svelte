<script lang="ts">
  // MR-1 (docs/MATCHUP_READS.md): the first thing under a matchup's header: one sentence, the evidence for it, one limit,
  // one next step. The words are lib/next/matchupRead.ts; this only draws them. His card loads apart from the matchup, so
  // it has its own wait and its own Try again, and `note` (the line, said beside it) never waits for it.
  import type { Snippet } from "svelte";
  import type { CardDecision } from "../../../lib/api";
  import { withContext } from "../../../lib/md";
  import { stepOf, type Phase, type Read } from "../../../lib/next/matchupRead";
  import type { Failure } from "../../../lib/remote.svelte";
  import Icon from "../Icon.svelte";

  let {
    read,
    decision = null,
    gsis,
    position,
    phase,
    league,
    team,
    failure = null,
    onretry,
    oncard,
    jumps = [],
    note,
  }: {
    read: Read | null; // null: his card is on its way, or did not load (`failure`)
    decision?: CardDecision | null;
    gsis: string | null;
    position: "RB" | "WR";
    phase: Phase;
    league: string;
    team: number | null;
    failure?: Failure | null;
    onretry: () => void;
    oncard: (from: HTMLElement) => void;
    jumps?: { label: string; to: string }[]; // the evidence below, by element id
    note?: Snippet;
  } = $props();
  const next = $derived(gsis && read ? stepOf(decision, gsis, position, phase) : null);

  /** To the evidence without touching the address: the matchup, the week and Back stay as they were. */
  function jump(to: string) {
    const el = document.getElementById(to);
    if (!el) return;
    el.scrollIntoView({ block: "start" });
    el.focus({ preventScroll: true });
  }
</script>

<section class="take" aria-label="What matters" data-testid="takeaway" data-phase={phase} aria-busy={!read && !failure}>
  {#if read}
    <p class="nx-cap text-accent!" data-testid="take-label">{read.label}</p>
    <h3 class="title" data-testid="take-title">{read.title}</h3>
    {#if read.body}<p class="mt-2 max-w-[72ch] text-sm leading-relaxed text-ink-2" data-testid="take-body">{read.body}</p>{/if}
    {#if read.limit}<p class="mt-1.5 max-w-[72ch] text-[13px] leading-snug text-ink-3" data-testid="take-limit">{read.limit}</p>{/if}
  {:else if failure}
    <div role="status" data-testid="take-error">
      <p class="text-sm"><b>His projection and usage did not load.</b> <span class="text-ink-2">{failure.words}</span></p>
      <button type="button" class="nx-btn mt-2.5" onclick={onretry} data-testid="take-retry">Try again</button>
    </div>
  {:else}
    <div role="status" data-testid="take-loading"><span class="sr-only">Loading his usage…</span><div class="ll-skel h-7 w-4/5"></div><div class="ll-skel mt-2.5 h-10"></div></div>
  {/if}
  {#if next?.none}<p class="mt-2.5 text-[13px] text-ink-2" data-testid="take-none">{next.none}</p>{/if}
  {#if gsis}
    <div class="mt-3.5 flex flex-wrap gap-2">
      {#if next?.step}<a class="nx-go" href={withContext(next.step.href, { league, team })} data-testid="take-step" data-kind={next.step.kind}>{next.step.label}<Icon name="right" size={14} /></a>{/if}
      <button type="button" class="nx-btn" onclick={(e) => oncard(e.currentTarget)} aria-haspopup="dialog" data-testid="take-card">Player card</button>
    </div>
  {/if}
  {@render note?.()}
  {#if jumps.length}
    <p class="jumps" data-testid="take-jumps"><span class="text-ink-3">See</span>{#each jumps as j (j.to)}<button type="button" onclick={() => jump(j.to)}>{j.label}</button>{/each}</p>
  {/if}
</section>

<style>
  .take {
    border-top: 1px solid var(--ll-line);
    padding: 0.875rem 1rem 0.375rem;
    background: linear-gradient(99deg, #1c2b38, var(--ll-surface));
  }
  .title {
    margin-top: 0.375rem;
    font-family: var(--nx-cond);
    font-size: 1.625rem;
    font-weight: 700;
    line-height: 1.1;
    text-wrap: balance;
  }
  .jumps {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    column-gap: 1rem;
    margin-top: 0.25rem;
    font-size: 0.8125rem;
  }
  .jumps button {
    min-height: 2.75rem;
    font-weight: 700;
    color: var(--nx-sky);
  }
  .jumps button:hover {
    text-decoration: underline;
    text-underline-offset: 3px;
  }
  @container nx (min-width: 44rem) {
    .take {
      padding: 1.25rem 1.25rem 0.5rem;
    }
    .title {
      font-size: 1.9375rem;
    }
  }
</style>
