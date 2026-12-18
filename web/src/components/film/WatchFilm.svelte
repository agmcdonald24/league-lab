<script lang="ts">
  // ---- DY-8b round 3 (the brief § 1.2): the card's first-screen film action — "Watch film · Week 12 vs KC" by the
  // player's identity, above the projection and availability. One tap opens the film (the drawer's Film tab; the full
  // page's film section). The game named is the one selected, else his latest game with film; reels only → "season
  // reels". Nothing while his film loads or when there is none (the Film tab says so).
  import { gameWords } from "../../lib/film";
  import { current, filmGames, filmState, reelItems, wantFilm } from "../../lib/film-selection.svelte";

  let {
    gsis,
    season,
    onauth,
    onwatch,
    testid = "watch-film",
  }: { gsis: string; season: number; onauth: () => void; onwatch: () => void; testid?: string } = $props();

  $effect(() => wantFilm(gsis, season, onauth));

  const words = $derived.by(() => {
    if (filmState.gsis !== gsis || !filmState.data?.available) return null;
    const now = current();
    if (now.game && now.game !== "s" && now.playing) return gameWords(now.playing);
    const g = filmGames()[0];
    if (g) return gameWords(g.lead);
    return reelItems().length ? "Season reels" : null;
  });
</script>

{#if words}
  <button
    type="button"
    class="inline-flex min-h-11 w-full items-center gap-2 rounded-md border border-accent bg-accent-soft px-3.5 text-left text-sm font-semibold text-ink hover:bg-accent hover:text-on-accent"
    onclick={onwatch}
    data-testid={testid}
    ><span aria-hidden="true" class="text-accent">▶</span><span class="min-w-0 flex-1 truncate">Watch film · {words}</span><span aria-hidden="true">›</span></button
  >
{/if}
