<script lang="ts">
  // MR-1: the corners he may see and how good they are, kept apart from how sure anyone is about who covers him. Two
  // corners keep two ranks (never one blended grade); a missing rank is "Unranked", never the league average.
  import type { AllowedRead, CoverRead } from "../../../lib/next/matchupRead";
  import { sideWords } from "../../../lib/coverage";
  import Allowed from "./Allowed.svelte";

  let { id, cover, team, call, words, allowed, oncorner }: { id: string; cover: CoverRead; team: string; call: string; words: string; allowed: AllowedRead | null; oncorner: (i: number) => void } = $props();
</script>

<section class="nx-panel p-4" aria-labelledby={id} data-testid="cover-panel">
  <p class="nx-cap nx-sky">Coverage · {team}</p>
  <h3 {id} tabindex="-1" class="title mt-1.5 scroll-mt-20 focus-visible:outline-offset-3">{cover.title}</h3>
  {#if cover.corners.length}
    <ul class="mt-2 grid gap-x-3 {cover.corners.length === 2 ? 'grid-cols-2' : ''}">
      {#each cover.corners as c, i (i)}
        <li class="min-w-0">
          <button type="button" class="w-full py-1 text-left hover:underline" onclick={() => oncorner(i)} aria-haspopup="dialog" data-testid="cover-corner">
            <span class="block text-[13px] leading-snug font-bold break-words">{c.name}</span>
            <span class="nx-num block text-2xl {c.rank === null ? 'text-ink-3' : ''}">{c.rank === null ? "Unranked" : c.of ? `${c.rank} of ${c.of}` : `No. ${c.rank}`}</span>
            <span class="block text-xs text-ink-3">{sideWords(c.side)}{c.rank === null ? ", too few snaps" : ""}</span>
          </button>
        </li>
      {/each}
    </ul>
    {#if cover.corners.some((c) => c.rank !== null)}<p class="mt-1 text-xs text-ink-3">1 is the toughest to throw on, of the corners with enough snaps to rank.</p>{/if}
  {/if}
  <p class="mt-2 text-[13px] leading-snug text-ink-2" aria-live="polite" data-testid="call"><b class="nx-sky">{call}</b> · {words}</p>
  <Allowed a={allowed} extra="Who plays corner is extra context and adds or takes off nothing." />
</section>

<style>
  .title {
    font-family: var(--nx-cond);
    font-size: 1.3125rem;
    font-weight: 700;
    line-height: 1.12;
  }
</style>
