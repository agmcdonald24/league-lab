<script lang="ts">
  // ---- DY-8b: THE player (docs/FILM_ROOM.md § Display rules): one native youtube-nocookie frame, keyed on the video and
  // its start so a change of video or chapter is a new frame — changing a frame's src adds a history entry, and Back
  // would step the video, not the page (the DY-8 fix). No autoplay, no overlay, no script on the frame. A video that may
  // not be embedded (or an id that fails the check) is a link card: the credit under it carries the watch link.
  import type { FilmItem } from "../../lib/api";
  import { embedSrc } from "../../lib/film";

  let {
    item,
    start = 0,
    title,
    testid = "film-frame",
    linkTestid = "film-linkonly",
  }: { item: FilmItem; start?: number; title: string; testid?: string; linkTestid?: string } = $props();

  const src = $derived(item.embed ? embedSrc(item.video_id, start) : null);
</script>

{#if src}
  <div class="aspect-video min-h-[200px] w-full min-w-[200px] overflow-hidden rounded-lg bg-black" data-testid={testid}>
    {#key src}
      <iframe
        class="h-full w-full"
        {src}
        {title}
        loading="lazy"
        allow="accelerometer; encrypted-media; gyroscope; picture-in-picture; web-share"
        referrerpolicy="strict-origin-when-cross-origin"
        allowfullscreen
      ></iframe>
    {/key}
  </div>
{:else}
  <p class="rounded-lg border border-line bg-sunken p-3 text-sm text-ink-2" data-testid={linkTestid}>
    This one plays on YouTube only: the uploader has not allowed it to play on other sites, or we have not checked yet. Use the link below.
  </p>
{/if}
