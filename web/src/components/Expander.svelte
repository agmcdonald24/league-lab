<script lang="ts" module>
  // Which expanders are open, per page (path + query): Back re-creates the page, and an expander that was open must
  // be open again, or the page is shorter and the scroll position cannot be restored. In memory only.
  // eslint-disable-next-line svelte/prefer-svelte-reactivity -- a plain lookup read once per mount, never observed
  const opened = new Map<string, boolean>();
</script>

<script lang="ts">
  // A disclosure row: the title, an optional caption in the secondary ink ("Week 15 and weekly totals", "Model v3 ·
  // 5 Oct") and a chevron that turns when it opens; the detail under it.
  import type { Snippet } from "svelte";

  // `initiallyOpen` (PR 1): open on arrival unless the reader has toggled it on this page (Team's Analysis from a link)
  let {
    title,
    caption,
    children,
    testid,
    initiallyOpen = false,
  }: { title: string; caption?: string | null; children: Snippet; testid?: string; initiallyOpen?: boolean } = $props();
  const key = $derived(`${location.pathname}${location.search}|${testid ?? title}`);
</script>

<details
  class="rounded-lg border border-line bg-surface"
  data-testid={testid}
  open={opened.get(key) ?? initiallyOpen}
  ontoggle={(e) => opened.set(key, e.currentTarget.open)}
>
  <summary class="flex min-h-12 cursor-pointer items-center gap-3 px-inset py-2.5 text-base font-semibold">
    <span class="min-w-0 flex-1">
      <span class="block">{title}</span>
      {#if caption}<span class="block text-sm font-normal text-ink-2" data-testid="expander-caption">{caption}</span>{/if}
    </span>
    <span class="chev shrink-0 text-ink-3" aria-hidden="true">›</span>
  </summary>
  <div class="px-inset pb-inset">{@render children()}</div>
</details>
