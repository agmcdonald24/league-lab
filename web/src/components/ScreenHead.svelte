<script lang="ts">
  // The top of a screen: the context line (where you are, in spaced capitals), the title in the display face, and
  // the answer in one or two lines — the screen's first job (WORDS.md: say what to do first). `aside` is the one
  // control that frames the whole screen (a week or window select): beside the title from 1024 px, under it before.
  import type { Snippet } from "svelte";
  import { placeLine } from "../lib/next/words"; // ---- UX-1: the bar already names the place
  import { ui } from "../lib/ui.svelte";
  import "../next-pages.css";

  let {
    eyebrow,
    title,
    answer,
    aside,
    children,
    testid = "screen-head",
  }: { eyebrow?: string; title: string; answer?: Snippet; aside?: Snippet; children?: Snippet; testid?: string } = $props();
  const context = $derived(ui.next ? placeLine(eyebrow) : eyebrow);
</script>

<header class="flex flex-col gap-2 wide:flex-row wide:items-end wide:justify-between wide:gap-gap" data-testid={testid}>
  <div class="min-w-0 space-y-1.5">
    {#if context}<p class="ll-context">{context}</p>{/if}
    <h1 class={ui.next ? "nx-h1 text-ink" : "ll-display text-2xl text-ink wide:text-3xl"}>{title}</h1>
    {#if answer}<div class="text-base leading-snug text-ink-2" data-testid="answer">{@render answer()}</div>{/if}
    {#if children}{@render children()}{/if}
  </div>
  {#if aside}<div class="shrink-0 wide:pb-0.5">{@render aside()}</div>{/if}
</header>
