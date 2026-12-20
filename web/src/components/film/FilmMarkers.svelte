<script lang="ts">
  // ---- DY-8b: an upload's chapters. A tap starts the same player at that second (a new keyed frame: still one frame
  // on the screen); a video that may not be embedded links each chapter out to YouTube at its second instead.
  import type { FilmItem } from "../../lib/api";
  import { markerAt, watchHref } from "../../lib/film";

  let { item, start = 0, onpick, testid = "film-markers" }: { item: FilmItem; start?: number; onpick: (s: number) => void; testid?: string } = $props();

  const marks = $derived((item.markers ?? []).filter((m) => Number.isFinite(m.start_s) && m.start_s >= 0));
</script>

{#if marks.length}
  <div class="mt-2" data-testid={testid}>
    <p class="ll-label mb-1">Chapters</p>
    <div class="flex flex-wrap gap-1.5">
      {#each marks as m (m.start_s)}
        {#if item.embed}
          <button
            type="button"
            class="min-h-9 rounded-md border px-2.5 py-1 text-sm hover:bg-raised {start === m.start_s ? 'border-accent bg-accent-soft text-ink' : 'border-line text-ink-2'}"
            aria-pressed={start === m.start_s}
            onclick={() => onpick(m.start_s)}><span class="tabnum">{markerAt(m)}</span> {m.label}</button
          >
        {:else}
          <a
            class="inline-flex min-h-9 items-center rounded-md border border-line px-2.5 py-1 text-sm text-ink-2 hover:bg-raised"
            href={watchHref(item.video_id, m.start_s)}
            rel="noopener"
            target="_blank"><span class="tabnum">{markerAt(m)}</span>&nbsp;{m.label}<span aria-hidden="true">&nbsp;↗</span></a
          >
        {/if}
      {/each}
    </div>
  </div>
{/if}
