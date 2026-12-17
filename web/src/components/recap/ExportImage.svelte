<script lang="ts">
  // A section's standalone image: Preview, then Download a PNG. The picture is the league view drawn from the
  // recap's data (lib/recapImage.ts): no navigation, no account, no "you". A long section comes as several images
  // ("1 of 3"), every row on one of them. A section with nothing to draw offers no image and says why.
  // Download only: the PNG is made in the page (canvas → blob) and handed to the browser's own download. Nothing is
  // posted, shared or sent anywhere, and there is no share control here.
  import type { ImageSection } from "../../lib/recapImage";
  import { drawImage, imageFileName, layoutImage, pageHeight, pngBlob, type ImageLayout } from "../../lib/recapImage";

  let { section, season }: { section: ImageSection; season: number | null | undefined } = $props();
  let open = $state(false);
  let page = $state(0);
  let busy = $state(false);
  let failed = $state(false);
  let saved = $state(0); // images saved since the preview opened
  let dialog = $state<HTMLDialogElement>();
  let canvas = $state<HTMLCanvasElement>();
  let opener = $state<HTMLButtonElement>();
  const layout = $derived<ImageLayout | null>(open && !section.empty ? layoutImage(section) : null);
  const pages = $derived(layout?.pages.length ?? 0);

  $effect(() => {
    if (open && dialog && !dialog.open) dialog.showModal();
  });
  $effect(() => {
    if (layout && canvas) drawImage(canvas, layout, Math.min(page, pages - 1));
  });
  function show(): void {
    page = 0;
    saved = 0;
    failed = false;
    open = true;
  }
  function close(): void {
    open = false;
    opener?.focus();
  }
  async function save(i: number): Promise<void> {
    if (!layout) return;
    const url = URL.createObjectURL(await pngBlob(layout, i));
    const a = document.createElement("a");
    a.href = url;
    a.download = imageFileName(layout, season, i);
    document.body.append(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 2000);
    saved += 1;
  }
  async function download(all: boolean): Promise<void> {
    if (!layout || busy) return;
    busy = true;
    failed = false;
    try {
      if (all) for (let i = 0; i < pages; i += 1) await save(i);
      else await save(page);
    } catch {
      failed = true;
    } finally {
      busy = false;
    }
  }
  const BTN = "inline-flex min-h-11 items-center rounded-full border px-4 text-sm font-semibold";
</script>

{#if section.empty}
  <span class="text-xs text-ink-3" data-testid="export-none" data-section={section.id}>No image: {section.empty}.</span>
{:else}
  <button
    type="button"
    class="inline-flex min-h-9 shrink-0 items-center rounded-full border border-line-strong px-3 text-sm font-semibold text-ink-2 hover:border-accent hover:text-ink"
    onclick={show}
    bind:this={opener}
    aria-haspopup="dialog"
    data-testid="export-open"
    data-section={section.id}>Image</button
  >
{/if}

{#if open && layout}
  <dialog
    bind:this={dialog}
    class="m-auto w-[min(100vw-1rem,40rem)] max-w-none rounded-lg border border-line bg-surface p-0 text-ink backdrop:bg-black/60"
    aria-labelledby={`export-h-${section.id}`}
    onclose={close}
    oncancel={close}
    data-testid="export-dialog"
    data-section={section.id}
    data-pages={pages}
    data-rows={layout.rows}
    data-page-rows={layout.pages.map((p) => p.length).join(",")}
    data-wrapped={layout.wrapped}
    data-clipped={layout.clipped}
  >
    <div class="flex max-h-[calc(100dvh-1rem)] flex-col">
      <header class="flex items-start justify-between gap-3 border-b border-line px-4 py-3">
        <div class="min-w-0">
          <h3 id={`export-h-${section.id}`} class="ll-display text-lg text-ink">{section.title}: image</h3>
          <p class="text-xs text-ink-3" data-testid="export-words">The league view: no account, no notes, no “you”, no navigation. {pages > 1 ? `Every row is on one of the ${pages} images.` : "Every row is on it."}</p>
        </div>
        <button type="button" class="inline-flex min-h-11 min-w-11 shrink-0 items-center justify-center rounded-full border border-line-strong font-semibold text-ink-2 hover:border-accent" onclick={() => dialog?.close()} aria-label="Close the preview" data-testid="export-close">✕</button>
      </header>
      <div class="min-h-0 flex-1 overflow-auto bg-sunken p-3">
        <canvas bind:this={canvas} class="mx-auto block h-auto w-full max-w-[540px] rounded border border-line" aria-label={`${section.title} of ${section.league}, image ${page + 1} of ${pages}: ${layout.pages[page]?.length ?? 0} rows`} data-testid="export-canvas" data-page={page} data-height={pageHeight(layout, page)}
        ></canvas>
      </div>
      <footer class="flex flex-wrap items-center gap-2 border-t border-line px-4 py-3">
        {#if pages > 1}
          <div class="flex items-center gap-1.5" data-testid="export-pager">
            <button type="button" class="{BTN} border-line-strong text-ink-2 disabled:opacity-40" onclick={() => (page -= 1)} disabled={page === 0} aria-label="Previous image" data-testid="export-prev">‹</button>
            <span class="tabnum text-sm font-semibold text-ink-2" aria-live="polite" data-testid="export-page">{page + 1} of {pages}</span>
            <button type="button" class="{BTN} border-line-strong text-ink-2 disabled:opacity-40" onclick={() => (page += 1)} disabled={page >= pages - 1} aria-label="Next image" data-testid="export-next">›</button>
          </div>
        {/if}
        <button type="button" class="{BTN} border-accent bg-accent text-white disabled:opacity-60" onclick={() => download(false)} disabled={busy} data-testid="export-download">{pages > 1 ? `Download image ${page + 1}` : "Download PNG"}</button>
        {#if pages > 1}<button type="button" class="{BTN} border-line-strong text-ink-2 hover:border-accent disabled:opacity-60" onclick={() => download(true)} disabled={busy} data-testid="export-download-all">Download all {pages}</button>{/if}
        <p class="basis-full text-xs text-ink-3" data-testid="export-note" aria-live="polite">
          {failed ? "The image could not be made on this device." : saved ? `${saved === 1 ? "Saved 1 image" : `Saved ${saved} images`} to this device. ` : ""}Download saves a PNG to this device. It posts nothing to the league and sends nothing anywhere.
        </p>
      </footer>
    </div>
  </dialog>
{/if}
