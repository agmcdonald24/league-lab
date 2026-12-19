<script lang="ts">
  // ISAF nav (PR 1): the Research chooser — every research tool in three groups (Watch · Players · Dynasty & draft),
  // with three quick links by the league's format at the head. A phone: a labelled sheet over the page (full height,
  // scrolls vertically); from 1024 px: a grouped dropdown under the bar. The page under it stays until a tool is
  // picked; Back (the overlay's own history entry, lib/router.svelte.ts) or Escape closes it and gives focus back to
  // the button that opened it; picking a tool navigates once (it takes the overlay's entry: Back goes to the page
  // under the chooser).
  import { untrack } from "svelte";
  import { navigate, popOverlay, pushOverlay } from "../../lib/router.svelte";
  import { GROUPS, type Tool, type ToolKey } from "../../lib/nav";

  let {
    open = $bindable(false),
    tools,
    quick,
    current,
    href,
    opener,
  }: {
    open?: boolean;
    tools: Tool[];
    quick: ToolKey[];
    current: ToolKey | null;
    href: (path: string) => string;
    opener: HTMLElement | null; // focus goes back here on close
  } = $props();

  let panel = $state<HTMLElement | null>(null);
  let returnTo: HTMLElement | null = null;

  // open: its own history entry (Back closes it) and focus inside; closed by any means: focus back to the opener
  $effect(() => {
    if (!open) return;
    untrack(() => {
      returnTo = opener ?? (document.activeElement as HTMLElement | null);
      pushOverlay(() => {
        open = false;
        requestAnimationFrame(() => returnTo?.focus()); // Back: focus where it was
      });
    });
    requestAnimationFrame(() => panel?.querySelector<HTMLElement>("[data-autofocus]")?.focus());
  });

  function close(restore = true) {
    popOverlay(); // the overlay's entry goes (its close callback sets open = false)
    open = false;
    if (restore) requestAnimationFrame(() => returnTo?.focus());
  }

  function pick(e: MouseEvent, t: Tool) {
    if (e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return; // a new tab: the browser's
    e.preventDefault();
    open = false;
    navigate(href(t.path)); // takes the overlay's entry (one navigation)
  }

  // focus stays in the sheet while it is open (Tab from the last link goes to the first)
  function trap(e: KeyboardEvent) {
    if (e.key === "Escape") {
      e.preventDefault();
      e.stopPropagation();
      close();
      return;
    }
    if (e.key !== "Tab" || !panel) return;
    const f = [...panel.querySelectorAll<HTMLElement>("a[href], button:not([disabled])")];
    if (!f.length) return;
    const first = f[0];
    const last = f[f.length - 1];
    if (e.shiftKey && document.activeElement === first) {
      e.preventDefault();
      last.focus();
    } else if (!e.shiftKey && document.activeElement === last) {
      e.preventDefault();
      first.focus();
    }
  }

  const byKey = $derived(new Map(tools.map((t) => [t.key, t])));
  const quickTools = $derived(quick.map((k) => byKey.get(k)).filter((t): t is Tool => !!t));
</script>

<svelte:window
  onkeydown={(e) => {
    if (open && e.key === "Escape") close();
  }}
/>

{#if open}
  <!-- the scrim: a phone's sheet covers the page; on a desktop a click outside the dropdown closes it -->
  <button
    type="button"
    class="fixed inset-0 z-40 cursor-default bg-black/40 wide:bg-transparent"
    aria-hidden="true"
    tabindex="-1"
    onclick={() => close()}
    data-testid="tools-scrim"
  ></button>
  <div
    bind:this={panel}
    role="dialog"
    aria-modal="true"
    aria-labelledby="ll-tools-title"
    tabindex="-1"
    onkeydown={trap}
    class="fixed inset-x-0 top-0 bottom-0 z-50 flex flex-col overflow-hidden bg-surface pt-[env(safe-area-inset-top)] pb-[env(safe-area-inset-bottom)] wide:absolute wide:inset-x-auto wide:top-full wide:bottom-auto wide:left-1/2 wide:mt-1 wide:max-h-[80vh] wide:w-[44rem] wide:max-w-[calc(100vw-2rem)] wide:-translate-x-1/2 wide:rounded-lg wide:border wide:border-line wide:p-0 wide:shadow-lg"
    data-testid="tools"
  >
    <div class="flex shrink-0 items-center justify-between gap-2 border-b border-line px-gutter py-2 wide:px-4">
      <h2 id="ll-tools-title" class="text-lg font-bold">Research tools</h2>
      <button
        type="button"
        class="grid h-11 w-11 place-items-center rounded-md text-ink-2 hover:bg-raised hover:text-ink focus-visible:outline-3 focus-visible:outline-offset-2 focus-visible:outline-focus"
        aria-label="Close research tools"
        onclick={() => close()}
        data-autofocus
        data-testid="tools-close"
      >
        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18" /></svg>
      </button>
    </div>
    <div class="min-h-0 flex-1 overflow-y-auto overscroll-contain px-gutter py-3 wide:px-4">
      {#if quickTools.length}
        <section aria-labelledby="ll-tools-quick" class="mb-4" data-testid="tools-quick">
          <h3 id="ll-tools-quick" class="ll-label mb-1.5">Quick links</h3>
          <div class="flex flex-wrap gap-2">
            {#each quickTools as t (t.key)}
              <a
                href={href(t.path)}
                class="inline-flex min-h-11 items-center rounded-md border px-3.5 text-sm font-semibold focus-visible:outline-3 focus-visible:outline-offset-2 focus-visible:outline-focus {current === t.key
                  ? 'border-accent bg-accent-soft text-ink'
                  : 'border-line-strong bg-page text-ink-2 hover:border-accent hover:text-ink'}"
                onclick={(e) => pick(e, t)}
                data-testid={`quick-${t.key}`}>{t.label}</a
              >
            {/each}
          </div>
        </section>
      {/if}
      <div class="grid gap-4 wide:grid-cols-3">
        {#each GROUPS as g (g.key)}
          {@const items = tools.filter((t) => t.group === g.key)}
          {#if items.length}
            <section aria-labelledby={`ll-tools-${g.key}`} data-testid={`tools-group-${g.key}`}>
              <h3 id={`ll-tools-${g.key}`} class="ll-label mb-1">{g.label}</h3>
              <ul class="divide-y divide-line rounded-md border border-line">
                {#each items as t (t.key)}
                  <li>
                    <a
                      href={href(t.path)}
                      class="flex min-h-11 items-center justify-between gap-2 px-3 py-2.5 text-base hover:bg-raised focus-visible:outline-3 focus-visible:-outline-offset-3 focus-visible:outline-focus {current === t.key
                        ? 'font-semibold text-accent'
                        : ''}"
                      aria-current={current === t.key ? "page" : undefined}
                      onclick={(e) => pick(e, t)}
                      data-testid={`tool-${t.key}`}
                    >
                      <span>{t.label}</span>
                      {#if current === t.key}<span class="text-xs font-semibold text-ink-3">Open now</span>{/if}
                    </a>
                  </li>
                {/each}
              </ul>
            </section>
          {/if}
        {/each}
      </div>
    </div>
  </div>
{/if}
