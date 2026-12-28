<script lang="ts">
  // UX-1: one sheet for a detail over the screen: from the foot of a phone, centred on a desktop. A native <dialog>, so
  // focus stays inside and Escape works; it holds one history entry (lib/router.svelte.ts pushOverlay), so Back closes it
  // and the screen under it never moves. Focus goes back to what opened it. A link inside replaces the entry.
  import { onDestroy, type Snippet } from "svelte";
  import { popOverlay, pushOverlay } from "../../lib/router.svelte";
  import Icon from "./Icon.svelte";

  let { open = $bindable(false), title, children, testid = "sheet" }: { open?: boolean; title: string; children: Snippet; testid?: string } = $props();
  const uid = $props.id();
  let dlg = $state<HTMLDialogElement | null>(null);
  let opener: HTMLElement | null = null;

  $effect(() => {
    if (!dlg) return;
    if (open && !dlg.open) {
      opener = document.activeElement as HTMLElement | null;
      dlg.showModal();
      pushOverlay(() => (open = false));
    } else if (!open && dlg.open) {
      dlg.close();
      popOverlay(); // the caller closed it: its history entry goes too (Back already took it otherwise)
      if (opener?.isConnected) opener.focus({ preventScroll: true });
      opener = null;
    }
  });
  onDestroy(() => dlg?.open && dlg.close());
  const close = () => popOverlay();
</script>

<dialog
  bind:this={dlg}
  class="nx-sheet m-0 mx-auto mt-auto max-h-[88dvh] w-full max-w-none overflow-y-auto overscroll-contain rounded-t-xl border border-line-strong bg-surface p-0 text-ink backdrop:bg-black/75 sm:m-auto sm:w-[28.75rem] sm:rounded-xl"
  aria-labelledby="{uid}-t"
  oncancel={(e) => {
    e.preventDefault();
    close();
  }}
  onclick={(e) => e.target === dlg && close()}
  data-testid={testid}
>
  {#if open}
    <div class="sticky top-0 z-10 flex items-center gap-2 border-b border-line bg-surface py-1.5 pr-1.5 pl-4">
      <h2 id="{uid}-t" class="nx-h3 min-w-0 flex-1 truncate">{title}</h2>
      <button type="button" class="grid h-11 w-11 shrink-0 place-items-center hover:text-accent" aria-label="Close" onclick={close} data-testid="{testid}-close"><Icon name="close" size={20} /></button>
    </div>
    <div class="p-4 pb-[calc(1rem+env(safe-area-inset-bottom))]">{@render children()}</div>
  {/if}
</dialog>
