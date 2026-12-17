<script lang="ts">
  // The Recap's section links: real anchors to the sections' ids, on every width (a strip that scrolls sideways on a
  // phone and stays at the top of the screen). A tap moves to the section and writes its anchor into the URL without
  // a new history entry, so Back leaves the page and returning to it lands on the same section.
  import { RECAP_SECTIONS, type RecapSectionId } from "../../lib/recap";

  let { active, onjump }: { active: RecapSectionId | null; onjump: (id: RecapSectionId) => void } = $props();

  function go(e: MouseEvent, id: RecapSectionId) {
    if (e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return; // a new tab keeps the plain anchor
    e.preventDefault();
    e.stopPropagation();
    onjump(id);
  }
</script>

<nav class="sticky top-0 z-20 -mx-gutter border-b border-line bg-page/95 px-gutter backdrop-blur" aria-label="Recap sections" data-testid="recap-nav">
  <ul class="flex gap-1 overflow-x-auto py-1.5 [scrollbar-width:none]">
    {#each RECAP_SECTIONS as s (s.id)}
      <li class="shrink-0">
        <a
          href={`#${s.id}`}
          class="inline-flex min-h-9 items-center rounded-full px-3 text-sm font-semibold {active === s.id ? 'bg-accent-soft text-ink' : 'text-ink-2 hover:text-ink'}"
          aria-current={active === s.id ? "location" : undefined}
          data-testid={`recap-nav-${s.id}`}
          onclick={(e) => go(e, s.id)}>{s.label}</a
        >
      </li>
    {/each}
  </ul>
</nav>
