<script lang="ts">
  // ---- DY-8b: an NFL player's film, ONE section shared by the drawer (its Film tab) and the full page (routes/Player).
  // ---- DY-8b round 3 (the Film Room implementation brief § 1): the film and the selection live in
  // lib/film-selection.svelte.ts (read once per player and season, indexed by `games[game_id]`; kept across tab
  // switches; cleared on a new player or season). It features the latest game with film, labelled "Week N vs OPP"; the
  // game picker lists only games with film (another game is never put in a missing one's place); the source picker
  // lists the game's uploads in source order (Curtain Call leads; the manager's pick sticks); a clip YouTube will not
  // play here becomes a link card with the next source offered; the box score (ISAF data) sits beside the clip on a
  // wide panel and under it — above the other games — on a phone. "All film" (ISAF build review §2: navigation, named
  // apart from playback) opens the Film Room on his
  // stable id with this game and upload selected. A link to an upload that is gone is said, with the game's other
  // sources offered. An empty state when the library has none of him (the Film tab is there for every skill player).
  import { navigate } from "../../lib/router.svelte";
  import { TYPE_WORDS, gameWords } from "../../lib/film";
  import {
    current,
    dismissMissing,
    filmGames,
    filmRoomHref,
    filmState,
    pickSeason,
    playbackOf,
    reelItems,
    sel,
    selectGame,
    selectVideo,
    setStart,
    nextSource,
    wantFilm,
    type CardFilmItem,
  } from "../../lib/film-selection.svelte";
  import FilmCredit from "./FilmCredit.svelte";
  import FilmGameLine from "./FilmGameLine.svelte";
  import FilmMarkers from "./FilmMarkers.svelte";
  import FilmPlayer from "./FilmPlayer.svelte";

  let {
    gsis,
    name,
    league,
    season,
    onauth,
    scoring = null,
    team = null,
    player = true,
    onplayer,
    testid = "player-film",
  }: {
    gsis: string;
    name: string;
    league: string | null;
    season: number;
    onauth: () => void;
    scoring?: string | null;
    team?: number | null;
    /** ISAF r2: false on the full page, whose film plays in the Overview's lead at the top (one frame): this section is
     * then the catalogue — the games, the sources, the chapters and the box score — and it drives that player */
    player?: boolean;
    onplayer?: () => void;
    testid?: string;
  } = $props();

  $effect(() => wantFilm(gsis, season, onauth));

  const mine = $derived(filmState.gsis === gsis);
  const data = $derived(mine ? filmState.data : null);
  const shown = $derived((mine ? filmState.season : null) ?? season);
  const games = $derived(mine ? filmGames() : []);
  const reels = $derived(mine ? reelItems() : []);
  const now = $derived(mine ? current() : { game: null, sources: [] as CardFilmItem[], playing: null, start: 0 });
  const playing = $derived(now.playing);
  const seasons = $derived((data?.seasons ?? []).filter((s) => Number.isInteger(s)).sort((a, b) => b - a));
  const college = $derived(data?.college && /^\/prospects\/\d{4}\/[0-9A-Za-z]+(-[a-z0-9-]*)?$/.test(data.college.path) ? data.college : null);
  const allHref = $derived(mine ? filmRoomHref(gsis, { league, team }) : "/film");
  const next = $derived(nextSource(now));
  const label = (f: CardFilmItem) => (f.scope === "game" && f.week != null ? gameWords(f) : TYPE_WORDS[f.section]);
  const gameLabel = (f: CardFilmItem, n: number) => `${gameWords(f)}${n > 1 ? ` · ${n} videos` : ""}`;
  const sourceWords = (f: CardFilmItem) =>
    [f.channel ?? "Uploader not checked yet", f.coverage_words?.replace(/, as the uploader describes it$/, "") ?? TYPE_WORDS[f.section], f.length].filter(Boolean).join(" · ");
  const missingWords = $derived(
    sel.missing
      ? !sel.missingGame && now.sources.length && now.game !== "s"
        ? `The upload you followed is no longer in our library for this game. ${now.sources.length === 1 ? "Its other source is" : "Its other sources are"} below.`
        : "The upload you followed is no longer in our library, and we have no other film of that game."
      : null,
  );
</script>

{#snippet seasonsRow()}
  {#if seasons.length > 1 || (seasons.length && !seasons.includes(shown))}
    <div class="mt-2 flex flex-wrap gap-1.5" role="group" aria-label="Season" data-testid={`${testid}-seasons`}>
      {#each seasons as s (s)}
        <button
          type="button"
          class="min-h-11 rounded-md border px-2.5 text-sm {s === shown ? 'border-accent bg-accent-soft text-ink' : 'border-line text-ink-2 hover:bg-raised'}"
          aria-pressed={s === shown}
          onclick={() => pickSeason(s)}>{s}</button
        >
      {/each}
    </div>
  {/if}
{/snippet}

{#snippet links()}
  {#if (data?.available && (games.length || reels.length)) || college}
    <div class="mt-1 flex flex-wrap gap-x-3 text-sm">
      {#if data?.available && (games.length || reels.length)}
        <a
          class="ll-link inline-flex min-h-11 items-center font-semibold"
          href={allHref}
          onclick={(e) => (e.preventDefault(), navigate(allHref))}
          aria-label={`All film: ${name} in the Film Room`}
          data-testid={`${testid}-all`}>All film&nbsp;<span aria-hidden="true">›</span></a
        >
      {/if}
      {#if college}
        <a class="ll-link inline-flex min-h-11 items-center" href={college.path} onclick={(e) => (e.preventDefault(), navigate(college.path))} data-testid={`${testid}-college`}
          >College film&nbsp;<span aria-hidden="true">›</span></a
        >
      {/if}
    </div>
  {/if}
{/snippet}

{#key gsis}
  <!-- owner request (film first): the clip leads — the heading names the game, then the clip (or the player-sized
       YouTube tile), its credit and chapters; the season and game pickers, the box score, the sources and the links
       follow -->
  <section class="@container rounded-lg border border-line bg-surface p-3" aria-labelledby={`${testid}-h`} data-testid={testid} data-gsis={gsis} id={`${testid}-section`}>
    <h3 id={`${testid}-h`} class="text-lg font-bold text-ink">
      Film{#if playing}<span class="font-semibold text-ink-2" data-testid={`${testid}-label`}>{` · ${shown} ${label(playing)}`}</span>{/if}
    </h3>
    {#if missingWords}
      <div class="mt-2 flex items-start gap-2 rounded-md border border-warn bg-warn-soft p-2.5 text-sm text-ink" role="status" data-testid={`${testid}-missing`}>
        <p class="flex-1">{missingWords}</p>
        <button type="button" class="min-h-9 shrink-0 rounded-md px-2 text-sm font-semibold text-accent" onclick={dismissMissing}>OK</button>
      </div>
    {/if}
    {#if !mine || filmState.loading}
      <div class="ll-skel mt-2 {player ? 'aspect-video min-h-[200px]' : 'h-11'} w-full @2xl:w-3/5" role="status" data-testid={`${testid}-loading`}><span class="sr-only">Loading film…</span></div>
      {@render seasonsRow()}
    {:else if !playing}
      <p class="mt-2 text-sm text-ink-3" data-testid={`${testid}-none`}>
        {filmState.failed ? "Film did not load. Try again in a minute." : `No film of ${name} in ${shown} in our library yet. New uploads are matched every night.`}
      </p>
      {@render seasonsRow()}
      {@render links()}
    {:else}
      <div class="mt-2 grid grid-cols-1 gap-3 @2xl:grid-cols-[minmax(0,3fr)_minmax(0,2fr)] @2xl:items-start">
        <div class="min-w-0">
          {#if player}
            <FilmPlayer
              item={playing}
              start={now.start}
              title={`${name}: ${playing.title ?? label(playing)} (YouTube)`}
              testid={`${testid}-frame`}
              linkTestid={`${testid}-linkonly`}
              {next}
              onnext={(f) => selectVideo(f.video_id)}
            />
          {:else}
            <p class="text-sm text-ink-2" data-testid={`${testid}-plays-above`}>
              It plays in the player at the top of the page.
              {#if onplayer}<button type="button" class="ll-link ml-1 inline-flex min-h-11 items-center font-semibold" onclick={onplayer} data-testid={`${testid}-to-player`}
                  >Go to the player&nbsp;<span aria-hidden="true">↑</span></button
                >{/if}
            </p>
          {/if}
          <FilmCredit item={playing} start={now.start} prefix={testid} />
          <FilmMarkers item={playing} start={now.start} onpick={setStart} testid={`${testid}-markers`} />
          {@render seasonsRow()}
          {#if games.length + (reels.length ? 1 : 0) > 1}
            <label class="mt-2 block text-sm text-ink-2">
              <span class="ll-label">Game with film</span>
              <select
                class="ll-input mt-1 block min-h-11 w-full py-1.5 text-sm"
                value={now.game ?? ""}
                onchange={(e) => selectGame(e.currentTarget.value)}
                data-testid={`${testid}-week`}
              >
                {#each games as g (g.game)}
                  <option value={g.game}>{gameLabel(g.lead, g.count)}</option>
                {/each}
                {#if reels.length}<option value="s">Season reels</option>{/if}
              </select>
            </label>
          {/if}
        </div>
        <div class="min-w-0">
          <FilmGameLine {gsis} {league} item={playing} {onauth} {scoring} testid={`${testid}-line`} />
        </div>
      </div>
      {#if now.sources.length > 1}
        <div class="mt-3" role="group" aria-label={`Sources for ${label(playing)}`} data-testid={`${testid}-sources`}>
          <p class="ll-label mb-1">{now.sources.length} sources</p>
          <div class="flex flex-col gap-1.5">
            {#each now.sources as f (f.video_id)}
              {@const on = f === playing}
              <button
                type="button"
                class="flex min-h-11 w-full min-w-0 flex-col items-start rounded-md border px-2.5 py-1.5 text-left text-sm {on ? 'border-accent bg-accent-soft text-ink' : 'border-line text-ink-2 hover:bg-raised'}"
                aria-pressed={on}
                data-video={f.video_id}
                data-testid={`${testid}-source`}
                onclick={() => selectVideo(f.video_id)}
              >
                <span class="block w-full truncate font-semibold">{on ? "▶ " : ""}{sourceWords(f)}{playbackOf(f) === "restricted" || !f.embed ? " · on YouTube only" : ""}</span>
                {#if f.title}<span class="block w-full truncate text-xs text-ink-3">{f.title}</span>{/if}
              </button>
            {/each}
          </div>
        </div>
      {/if}
      {@render links()}
    {/if}
    <p class="mt-2 text-xs text-ink-3">
      Videos made and posted by others; they play from YouTube, which sets its own cookies once you press play. Which player and game a video shows is our
      call.
    </p>
  </section>
{/key}
