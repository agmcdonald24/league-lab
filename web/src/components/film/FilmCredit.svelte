<script lang="ts">
  // ---- DY-8b: the credit under every placement (docs/FILM_ROOM.md): the uploader's own title, "Uploaded by <channel>
  // on YouTube" linked to the channel, and "Watch on YouTube ↗" (at the chapter's second when one is picked). Always
  // visible — before and after playback, on a phone — and never a claim that the uploader endorses us.
  import type { FilmItem } from "../../lib/api";
  import { channelHref, watchHref } from "../../lib/film";

  let { item, start = 0, prefix = "film" }: { item: FilmItem; start?: number; prefix?: string } = $props();

  const channel = $derived(channelHref(item));
  const watch = $derived(watchHref(item.video_id, start));
</script>

<div class="mt-1.5 space-y-0.5 text-sm leading-snug" data-testid={`${prefix}-now`}>
  {#if item.title}<p class="font-semibold text-ink" data-testid={`${prefix}-title`}>{item.title}</p>{/if}
  <p class="text-ink-3">
    {#if item.channel}
      <span data-testid={`${prefix}-uploader`}
        >Uploaded by {#if channel}<a class="ll-link" href={channel} rel="noopener" target="_blank">{item.channel}</a>{:else}<span class="text-ink-2">{item.channel}</span>{/if} on YouTube</span
      ><span aria-hidden="true">&nbsp;·&nbsp;</span>
    {/if}
    {#if watch}<a class="ll-link font-semibold whitespace-nowrap" href={watch} rel="noopener" target="_blank" data-testid={`${prefix}-watch`}
        >Watch on YouTube <span aria-hidden="true">↗</span><span class="sr-only"> (opens in a new tab)</span></a
      >{/if}
  </p>
</div>
