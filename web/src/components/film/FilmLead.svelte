<script lang="ts">
  // ---- Owner request (film first on the card): the drawer's Overview LEADS with his film — the clip on screen (the
  // selection, else his latest game with film, else a season reel) right under the name, with its credit, then
  // "Watch film · Week N vs OPP ›", which opens the Film tab (the other games, every source, the box score). The same
  // store and selection as the Film tab (lib/film-selection.svelte.ts), the same one-frame rule (FilmPlayer). While his
  // film is read the clip's place is kept (a player-sized skeleton), so the card below does not jump when it arrives; a
  // player without film (or whose film did not load) has nothing here. A clip that cannot play here is still the
  // player-sized YouTube tile.
  import { gameWords, TYPE_WORDS } from "../../lib/film";
  import { current, hasFilm, nextSource, selectVideo, wantFilm, type CardFilmItem } from "../../lib/film-selection.svelte";
  import FilmCredit from "./FilmCredit.svelte";
  import FilmPlayer from "./FilmPlayer.svelte";
  import WatchFilm from "./WatchFilm.svelte";

  let {
    gsis,
    name,
    season,
    onauth,
    onmore,
    testid = "film-lead",
    watchTestid = "watch-film",
  }: { gsis: string; name: string; season: number; onauth: () => void; onmore: () => void; testid?: string; watchTestid?: string } = $props();

  $effect(() => wantFilm(gsis, season, onauth));

  const known = $derived(hasFilm(gsis));
  const now = $derived(known ? current() : null);
  const playing = $derived(now?.playing ?? null);
  const next = $derived(now ? nextSource(now) : null);
  const label = (f: CardFilmItem) => (f.scope === "game" && f.week != null ? gameWords(f) : TYPE_WORDS[f.section]);
</script>

{#if known === null}
  <div class="ll-skel aspect-video min-h-[200px] w-full rounded-lg" aria-label="Loading film" data-testid={`${testid}-loading`}></div>
{:else if known && playing && now}
  <section aria-label={`Film of ${name}`} data-testid={testid} data-gsis={gsis} data-video={playing.video_id}>
    <FilmPlayer
      item={playing}
      start={now.start}
      title={`${name}: ${playing.title ?? label(playing)} (YouTube)`}
      testid={`${testid}-frame`}
      linkTestid={`${testid}-linkonly`}
      {next}
      onnext={(f) => selectVideo(f.video_id)}
    />
    <FilmCredit item={playing} start={now.start} prefix={testid} />
    <div class="mt-2"><WatchFilm {gsis} {season} {onauth} onwatch={onmore} testid={watchTestid} /></div>
  </section>
{/if}
