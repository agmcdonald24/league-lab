<script lang="ts">
  // ---- DY-8b: an NFL player's film, ONE section shared by the drawer (PlayerPane) and the full page (routes/Player):
  // GET /api/player/{gsis}/film?season=. It features the most recent game with film in the season, labelled "Week N vs
  // OPP"; the week picker lists only the weeks that have film (a week without film has no play control, and another
  // game is never put in its place); that game's line from our game rows sits apart, labelled ISAF data. A mapped
  // rookie links to his college film. Nothing here when the library has no film of him.
  import { navigate } from "../../lib/router.svelte";
  import { Unauthorized, playerFilmPath, type FilmItem, type PlayerFilm } from "../../lib/api";
  import { gameWords, getFilm, isAbort, peekFilm, TYPE_WORDS, validId } from "../../lib/film";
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
    testid = "player-film",
  }: { gsis: string; name: string; league: string | null; season: number; onauth: () => void; scoring?: string | null; testid?: string } = $props();

  let seasonPick = $state<number | null>(null);
  let data = $state<PlayerFilm | null>(null);
  let pick = $state<string | null>(null); // "w<week>" | "s" (the season's reels) | a video id
  let video = $state<string | null>(null);
  let start = $state(0);

  // a new player: a clean slate (the frame of the last one goes with it)
  $effect(() => {
    void gsis;
    seasonPick = null;
    pick = null;
    video = null;
    start = 0;
  });

  const shown = $derived(seasonPick ?? season);
  $effect(() => {
    const path = playerFilmPath(gsis, shown);
    const hit = peekFilm<PlayerFilm>(path);
    if (hit) {
      data = hit;
      return;
    }
    data = null;
    const ctl = new AbortController();
    getFilm<PlayerFilm>(path, ctl.signal)
      .then((d) => (data = d))
      .catch((e) => {
        if (isAbort(e)) return;
        if (e instanceof Unauthorized) onauth();
        data = null; // a failure draws nothing: film is extra, never in the way of the card
      });
    return () => ctl.abort();
  });

  const items = $derived((data?.available ? data.items : []).filter((f) => validId(f.video_id) && (f.season ?? shown) === shown));
  const games = $derived(items.filter((f) => f.scope === "game" && f.week != null));
  const reels = $derived(items.filter((f) => !(f.scope === "game" && f.week != null)));
  // the weeks with film, latest first (one entry per week; a week with two uploads lists both under it)
  const weeks = $derived([...new Set(games.map((f) => f.week as number))].sort((a, b) => b - a));
  const which = $derived(pick ?? (weeks.length ? `w${weeks[0]}` : reels.length ? "s" : null));
  const choices = $derived.by((): FilmItem[] => {
    if (!which) return [];
    if (which === "s") return reels;
    const w = Number(which.slice(1));
    return games.filter((f) => f.week === w);
  });
  const playing = $derived(choices.find((f) => f.video_id === video) ?? choices[0] ?? null);
  const seasons = $derived((data?.seasons ?? []).filter((s) => Number.isInteger(s)).sort((a, b) => b - a));
  const college = $derived(data?.college && /^\/prospects\/\d{4}\/[0-9A-Za-z]+(-[a-z0-9-]*)?$/.test(data.college.path) ? data.college : null);

  function chooseWeek(k: string) {
    pick = k;
    video = null;
    start = 0;
  }
  function chooseSeason(s: number) {
    seasonPick = s;
    pick = null;
    video = null;
    start = 0;
  }
  const label = (f: FilmItem) => (f.scope === "game" && f.week != null ? gameWords(f) : TYPE_WORDS[f.section]);
</script>

{#if data?.available && (items.length || seasons.length || college)}
  {#key gsis}
    <section class="rounded-lg border border-line bg-surface p-3" aria-labelledby={`${testid}-h`} data-testid={testid}>
      <div class="flex flex-wrap items-baseline justify-between gap-2">
        <h3 id={`${testid}-h`} class="text-lg font-bold text-ink">
          Film{#if playing}<span class="font-semibold text-ink-2" data-testid={`${testid}-label`}>{` · ${shown} ${label(playing)}`}</span>{/if}
        </h3>
        {#if college}
          <a class="ll-link text-sm" href={college.path} onclick={(e) => (e.preventDefault(), navigate(college.path))} data-testid={`${testid}-college`}
            >College film <span aria-hidden="true">›</span></a
          >
        {/if}
      </div>
      {#if seasons.length > 1 || (seasons.length && !seasons.includes(shown))}
        <div class="mt-2 flex flex-wrap gap-1.5" role="group" aria-label="Season" data-testid={`${testid}-seasons`}>
          {#each seasons as s (s)}
            <button
              type="button"
              class="min-h-9 rounded-md border px-2.5 text-sm {s === shown ? 'border-accent bg-accent-soft text-ink' : 'border-line text-ink-2 hover:bg-raised'}"
              aria-pressed={s === shown}
              onclick={() => chooseSeason(s)}>{s}</button
            >
          {/each}
        </div>
      {/if}
      {#if !playing}
        <p class="mt-2 text-sm text-ink-3" data-testid={`${testid}-none`}>No film of {name} in {shown} in our library.</p>
      {:else}
        {#if weeks.length + (reels.length ? 1 : 0) > 1}
          <label class="mt-2 flex items-center gap-2 text-sm text-ink-2">
            <span class="ll-label">Week with film</span>
            <select class="ll-input min-h-11 py-1.5 text-sm" value={which} onchange={(e) => chooseWeek(e.currentTarget.value)} data-testid={`${testid}-week`}>
              {#each weeks as w (w)}
                {@const f = games.find((g) => g.week === w)!}
                <option value={`w${w}`}>{gameWords(f)}</option>
              {/each}
              {#if reels.length}<option value="s">Season reels</option>{/if}
            </select>
          </label>
        {/if}
        <div class="mt-2">
          <FilmPlayer item={playing} {start} title={`${name}: ${playing.title ?? label(playing)} (YouTube)`} testid={`${testid}-frame`} linkTestid={`${testid}-linkonly`} />
          <FilmCredit item={playing} {start} prefix={testid} />
          <FilmMarkers item={playing} {start} onpick={(s) => (start = s)} testid={`${testid}-markers`} />
          {#if choices.length > 1}
            <div class="mt-2 flex flex-wrap gap-1.5" role="group" aria-label="Other uploads" data-testid={`${testid}-alts`}>
              {#each choices as f (f.video_id)}
                <button
                  type="button"
                  class="min-h-9 max-w-full truncate rounded-md border px-2.5 text-left text-sm {f === playing ? 'border-accent bg-accent-soft text-ink' : 'border-line text-ink-2 hover:bg-raised'}"
                  aria-pressed={f === playing}
                  onclick={() => ((video = f.video_id), (start = 0))}>{f.channel ?? "Upload"} · {TYPE_WORDS[f.section]}</button
                >
              {/each}
            </div>
          {/if}
          <FilmGameLine {gsis} {league} item={playing} {onauth} {scoring} testid={`${testid}-line`} />
        </div>
      {/if}
      <p class="mt-2 text-xs text-ink-3">
        Videos made and posted by others; they play from YouTube, which sets its own cookies once you press play. Which player and game a video shows is our
        call.
      </p>
    </section>
  {/key}
{/if}
