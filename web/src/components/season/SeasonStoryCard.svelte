<script lang="ts">
  // ---- MS-1 (My Season): one story of the season, compact (My Week, the links under the lead) or large (the lead).
  // The tags first (what kind of claim: Hindsight · weeks · places), the headline, the caveat right under it (beside
  // the claim, never in a footnote), at most three figures, one action.
  import type { SeasonStory } from "../../lib/api";

  let {
    story,
    href,
    size = "compact",
    testid = "season-story",
  }: { story: SeasonStory; href: string | null; size?: "compact" | "lead"; testid?: string } = $props();
  const figures = $derived((story.figures ?? []).slice(0, 3));
  const lead = $derived(size === "lead");
  // a long figure ("+80.0 points: the bench outscored him") gets the full row on a phone
  const long = $derived(figures.some((f) => String(f.value).length > 16 || f.label.length > 18));
</script>

<article
  class="relative min-w-0 overflow-hidden rounded-lg border border-line bg-surface {lead ? 'p-inset ring-1 ring-accent/40' : 'p-4'}"
  style="box-shadow:var(--ll-shadow)"
  data-testid={testid}
  data-key={story.key}
>
  {#if story.tags?.length}
    <p class="ll-label leading-snug break-words" data-testid="story-tags">
      {#each story.tags as t, i (i)}{#if i > 0}<span aria-hidden="true">&nbsp;·&nbsp;</span>{/if}<span class={i === 0 && /hindsight|ceiling/i.test(t) ? "text-insight" : ""}>{t}</span>{/each}
    </p>
  {/if}
  <h2 class="mt-1 leading-tight font-bold break-words text-ink {lead ? 'text-2xl wide:text-3xl' : 'text-lg'}" data-testid="story-headline">{story.headline}</h2>
  {#if story.caveat}
    <p class="mt-1 flex items-start gap-1.5 text-sm leading-snug text-ink-2" data-testid="story-caveat">
      <span class="text-warn" aria-hidden="true">◆</span><span>{story.caveat}</span>
    </p>
  {/if}
  {#if figures.length}
    <dl class="mt-3 grid gap-2 {figures.length === 1 || long ? 'grid-cols-1' : figures.length === 2 ? 'grid-cols-2' : 'grid-cols-3'} {long && figures.length > 1 ? (figures.length === 2 ? 'sm:grid-cols-2' : 'sm:grid-cols-3') : ''}" data-testid="story-figures">
      {#each figures as f (f.label)}
        <div class="min-w-0 rounded-md bg-raised px-2.5 py-2">
          <dt class="ll-label leading-tight break-words">{f.label}</dt>
          <dd class="tabnum mt-0.5 leading-tight font-bold break-words text-ink {lead ? 'text-xl' : 'text-base'}">{f.value}</dd>
        </div>
      {/each}
    </dl>
  {/if}
  {#if href && story.action}
    <a class="mt-3 inline-flex min-h-11 items-center gap-1 font-semibold text-accent" {href} data-testid="story-action"
      >{story.action.label} <span aria-hidden="true">›</span></a
    >
  {/if}
</article>
