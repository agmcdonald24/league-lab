<script lang="ts">
  // ---- Owner request (film first on the card): the Overview LEADS with his film — the clip on screen (the selection,
  // else his latest game with film, else a season reel) right under his name. The same store and selection as the Film
  // tab (lib/film-selection.svelte.ts), the same one-frame rule (FilmPlayer). While his film is read the clip's place is
  // kept (a player-sized skeleton), so the card below does not jump when it arrives; a player without film (or whose film
  // did not load) has nothing here. A clip that cannot play here is still the player-sized YouTube tile.
  // ---- ISAF player profiles, revision 2 (the build brief § 1 "Keep film first on every entry"): the full, paused embed
  // and ONE credit line under it — the creator (linked to the channel) · "W11 · NYG · YouTube ↗" (the upload on YouTube).
  // No "Watch film" button under it (the Film tab is beside the Overview), no routine "unconfirmed" line, no repeated
  // title. Keyed on the player: another player is a new frame (the last one's video stops).
  import { channelHref, gameWords, TYPE_WORDS, watchHref } from "../../lib/film";
  import { clipFailed, current, hasFilm, nextSource, playbackOf, selectVideo, wantFilm, type CardFilmItem } from "../../lib/film-selection.svelte";
  import { clipGameWords } from "../../lib/player-top";
  import type { Snippet } from "svelte";
  import FilmPlayer from "./FilmPlayer.svelte";

  let {
    gsis,
    name,
    season,
    onauth,
    testid = "film-lead",
    none, // ---- HF-1: what stands in the same place when there is no film
  }: { gsis: string; name: string; season: number; onauth: () => void; testid?: string; none?: Snippet } = $props();

  $effect(() => wantFilm(gsis, season, onauth));

  const known = $derived(hasFilm(gsis));
  const now = $derived(known ? current() : null);
  const playing = $derived(now?.playing ?? null);
  const next = $derived(now ? nextSource(now) : null);
  const label = (f: CardFilmItem) => (f.scope === "game" && f.week != null ? gameWords(f) : TYPE_WORDS[f.section]);
  const channel = $derived(playing ? channelHref(playing) : null);
  const status = $derived(playing ? playbackOf(playing) : null);
  const playsHere = $derived(!!playing && playing.embed && status !== "restricted" && status !== "unavailable" && !clipFailed(playing.video_id));
  const what = $derived(playing ? ((playing.scope === "game" ? clipGameWords(playing) : null) ?? TYPE_WORDS[playing.section]) : null);
  const watch = $derived(playing && playsHere ? watchHref(playing.video_id, now?.start ?? 0) : null);
</script>

{#if known === null}
  <div class="ll-skel aspect-video min-h-[200px] w-full rounded-lg" role="status" data-testid={`${testid}-loading`}><span class="sr-only">Loading film…</span></div>
{:else if known && playing && now}
  {#key gsis}
    <section aria-label={`Film of ${name}`} data-testid={testid} data-gsis={gsis} data-video={playing.video_id}>
      <FilmPlayer
        item={playing}
        start={now.start}
        title={`${name}: ${playing.title ?? label(playing)} (YouTube)`}
        testid={`${testid}-frame`}
        linkTestid={`${testid}-linkonly`}
        {next}
        onnext={(f) => selectVideo(f.video_id)}
        quiet
      />
      <p class="mt-1.5 flex flex-wrap items-baseline justify-between gap-x-3 text-sm leading-snug" data-testid={`${testid}-now`}>
        {#if playing.channel}
          <span class="min-w-0 text-ink-2" data-testid={`${testid}-uploader`}>
            {#if channel}<a class="ll-link font-semibold" href={channel} rel="noopener" target="_blank"
                >{playing.channel}<span class="sr-only"> on YouTube (opens in a new tab)</span></a
              >{:else}<span class="font-semibold">{playing.channel}</span>{/if}
          </span>
        {/if}
        {#if watch}
          <a class="ll-link font-semibold whitespace-nowrap" href={watch} rel="noopener" target="_blank" data-testid={`${testid}-watch`}
            >{what ? `${what} · ` : ""}YouTube <span aria-hidden="true">↗</span><span class="sr-only"> (opens in a new tab)</span></a
          >
        {:else if what}
          <span class="whitespace-nowrap text-ink-3">{what}</span>
        {/if}
      </p>
    </section>
  {/key}
{:else if known === false}
  {@render none?.()}
{/if}
