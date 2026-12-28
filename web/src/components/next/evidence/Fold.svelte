<script lang="ts">
  // MX-3: a collapsed part of a section. What is inside is only built once it has been opened (a real answer carries up
  // to a hundred plays), and stays built after that. It is the page's own state: no address, no history entry.
  import type { Snippet } from "svelte";
  let { summary, children, testid, class: cls = "mt-2" }: { summary: Snippet; children: Snippet; testid: string; class?: string } = $props();
  let opened = $state(false);
</script>

<details class={cls} ontoggle={(e) => e.currentTarget.open && (opened = true)} data-testid={testid}>
  <summary class="flex min-h-11 items-center gap-2 text-sm font-bold"><span class="chev" aria-hidden="true">›</span>{@render summary()}</summary>
  {#if opened}{@render children()}{/if}
</details>
