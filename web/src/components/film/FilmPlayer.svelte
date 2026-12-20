<script lang="ts">
  // ---- DY-8b: THE player (docs/FILM_ROOM.md § Display rules): one native youtube-nocookie frame, keyed on the video and
  // its start so a change of video or chapter is a new frame — changing a frame's src adds a history entry, and Back
  // would step the video, not the page (the DY-8 fix). No autoplay, no overlay, no script on the frame. A video that may
  // not be embedded (or an id that fails the check) is a link card: the credit under it carries the watch link.
  // ---- DY-8b round 3 (§ 5 playback): the frame asks for the player's events (`enablejsapi=1&origin=<ours>`, no
  // external script: the CSP's frame-src stays youtube-nocookie and script-src is unchanged) and listens to postMessage
  // from the youtube-nocookie origin and THIS frame only. onError 100 (removed) / 101 / 150 (the uploader does not allow
  // other sites): the clip turns into a link card here, for this tab only — never reported to the server — and the
  // game's next source is offered. The item's `playback` words are said under it. One frame on screen: when another
  // player mounted later (the drawer over a page), this one steps aside.
  import { onMount } from "svelte";
  import type { FilmItem, FilmItemR3Fields } from "../../lib/api";
  import { embedSrc, watchHref } from "../../lib/film";
  import { claimFrame, clipFailed, markFailed, ownsFrame, playbackOf, releaseFrame } from "../../lib/film-selection.svelte";

  type Item = FilmItem & FilmItemR3Fields;
  let {
    item,
    start = 0,
    title,
    testid = "film-frame",
    linkTestid = "film-linkonly",
    next = null,
    onnext,
    quiet = false,
  }: { item: Item; start?: number; title: string; testid?: string; linkTestid?: string; next?: Item | null; onnext?: (f: Item) => void; quiet?: boolean } = $props();
  // ISAF player profiles (revision 2): `quiet` — the Overview's lead drops the routine "not yet confirmed" playback line
  // (an actual failure is still said in place, with the link card and the next source)

  const YT = "https://www.youtube-nocookie.com";
  const DURABLE = [100, 101, 150];

  let me = 0;
  let mounted = $state(false);
  onMount(() => {
    me = claimFrame();
    mounted = true;
    return () => releaseFrame(me);
  });
  const mine = $derived(mounted && ownsFrame(me));

  const status = $derived(playbackOf(item));
  const failed = $derived(clipFailed(item.video_id));
  const embeddable = $derived(item.embed && status !== "restricted" && status !== "unavailable" && !failed);
  const src = $derived.by(() => {
    const base = embeddable ? embedSrc(item.video_id, start) : null;
    if (!base || typeof location === "undefined") return base;
    return `${base}${base.includes("?") ? "&" : "?"}enablejsapi=1&origin=${encodeURIComponent(location.origin)}`;
  });

  let frameEl = $state<HTMLIFrameElement | null>(null);

  // ---- a clip that cannot play here still looks like a player: its thumbnail in the player's box, one big target that
  // opens the upload on YouTube (new tab). The thumbnail is YouTube's own still (CSP img-src allows https); an id that
  // fails the check has no link and stays the plain card.
  const watch = $derived(watchHref(item.video_id, start));
  const thumb = $derived(watch ? `https://i.ytimg.com/vi/${item.video_id}/hqdefault.jpg` : null);
  let thumbBroken = $state(false);
  $effect(() => {
    void item.video_id;
    thumbBroken = false;
  });

  // the player's events: say we listen once the frame has loaded, then read only its own messages
  function onload() {
    const w = frameEl?.contentWindow;
    if (!w) return;
    try {
      w.postMessage(JSON.stringify({ event: "listening", id: item.video_id, channel: "widget" }), YT);
      w.postMessage(JSON.stringify({ event: "command", func: "addEventListener", args: ["onError"], id: item.video_id, channel: "widget" }), YT);
    } catch {
      // a frame that failed to load: nothing to listen to
    }
  }

  $effect(() => {
    const vid = item.video_id;
    const onMessage = (e: MessageEvent) => {
      if (e.origin !== YT || !frameEl || e.source !== frameEl.contentWindow) return;
      let d: { event?: string; info?: unknown } | null;
      try {
        d = typeof e.data === "string" ? JSON.parse(e.data) : e.data;
      } catch {
        return;
      }
      if (d?.event !== "onError") return;
      const code = Number(d.info);
      if (DURABLE.includes(code)) markFailed(vid); // this tab only; a network or referrer error (2, 5) stays a frame
    };
    window.addEventListener("message", onMessage);
    return () => window.removeEventListener("message", onMessage);
  });

  const STATUS_WORDS: Record<string, string> = {
    confirmed: "Plays here.",
    untested: "Not yet confirmed to play on this site: if it does not start, use Watch on YouTube below.",
  };
</script>

{#if src && mine}
  <div class="aspect-video min-h-[200px] w-full min-w-[200px] overflow-hidden rounded-lg bg-black" data-testid={testid} data-playback={status}>
    {#key src}
      <iframe
        bind:this={frameEl}
        class="h-full w-full"
        {src}
        {title}
        loading="lazy"
        allow="accelerometer; encrypted-media; gyroscope; picture-in-picture; web-share"
        referrerpolicy="strict-origin-when-cross-origin"
        allowfullscreen
        {onload}
      ></iframe>
    {/key}
  </div>
  {#if STATUS_WORDS[status] && !quiet}<p class="mt-1 text-xs text-ink-3" data-testid={`${testid}-status`} data-status={status}>{STATUS_WORDS[status]}</p>{/if}
{:else if src}
  <p class="rounded-lg border border-line bg-sunken p-3 text-sm text-ink-2" data-testid={`${testid}-elsewhere`}>This video is open in the other film panel.</p>
{:else}
  <div class="text-sm text-ink-2" data-testid={linkTestid} data-status={failed ? "failed" : status}>
    {#if watch && status !== "unavailable"}
      <a
        href={watch}
        target="_blank"
        rel="noopener"
        class="group relative mb-2 block aspect-video min-h-[200px] w-full min-w-[200px] overflow-hidden rounded-lg bg-black focus-visible:outline-2 focus-visible:outline-offset-2"
        aria-label={`Watch on YouTube: ${title}`}
        data-testid={`${linkTestid}-tile`}
      >
        {#if thumb && !thumbBroken}
          <img src={thumb} alt="" loading="lazy" referrerpolicy="no-referrer" class="h-full w-full object-cover opacity-80 transition-opacity group-hover:opacity-100" onerror={() => (thumbBroken = true)} />
        {/if}
        <span class="absolute inset-0 flex flex-col items-center justify-center gap-2">
          <span class="flex h-16 w-16 items-center justify-center rounded-full bg-[#ff0000] shadow-lg transition-transform group-hover:scale-110" aria-hidden="true">
            <svg viewBox="0 0 24 24" class="ml-1 h-8 w-8 fill-white"><path d="M8 5v14l11-7z" /></svg>
          </span>
          <span class="rounded bg-black/70 px-2 py-1 text-sm font-semibold text-white">Watch on YouTube ↗</span>
        </span>
      </a>
    {/if}
    <div class="rounded-lg border border-line bg-sunken p-3">
    {#if failed}
      <p>YouTube would not play this one here. Tap the player to watch it on YouTube.</p>
    {:else if status === "unavailable"}
      <p>This upload is no longer available on YouTube.</p>
    {:else}
      <p>This one plays on YouTube only: the uploader has not allowed it to play on other sites. Tap the player to watch it there.</p>
    {/if}
    {#if next && onnext}
      <button
        type="button"
        class="mt-2 inline-flex min-h-11 items-center rounded-md border border-line-strong px-3 text-sm font-semibold text-ink hover:bg-raised"
        onclick={() => onnext(next)}
        data-testid={`${linkTestid}-next`}>Try another source: {next.channel ?? "another upload"}</button
      >
    {/if}
  </div>
  </div>
{/if}
