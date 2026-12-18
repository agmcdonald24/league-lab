<script lang="ts">
  // ---- DY-8b: the game's line beside its film, from OUR game rows (GET /api/player/{gsis}/games, the game log's
  // request: cached, one call) — matched by game id, else by season and week; never from the video. Labelled as ISAF
  // data and set apart from the uploader's credit. No row for the game: said, never another game's line.
  import { researchPaths, type FilmItem, type GameRow, type Games } from "../../lib/api";
  import { pts1 } from "../../lib/card";
  import { Remote } from "../../lib/remote.svelte";

  let {
    gsis,
    league,
    item,
    onauth,
    scoring = null,
    testid = "film-line",
  }: { gsis: string; league: string | null; item: FilmItem; onauth: () => void; scoring?: string | null; testid?: string } = $props();

  const r = new Remote<Games>();
  $effect(() => r.load(league && item.season ? researchPaths.games(gsis, league, item.season) : null, onauth, true));

  const row = $derived.by((): GameRow | null => {
    const rows = r.data?.games ?? [];
    if (item.game_id) {
      const hit = rows.find((g) => g.game_id === item.game_id);
      if (hit) return hit;
      if (rows.some((g) => g.game_id)) return null; // the rows carry ids and none is this game: never a guess by week
    }
    if (item.week == null) return null;
    return rows.find((g) => g.season === item.season && g.week === item.week) ?? null;
  });
  const n = (v: number | null | undefined) => (v === null || v === undefined ? "—" : String(v));
  const parts = $derived.by(() => {
    const g = row;
    if (!g || g.played === false) return [];
    const out: string[] = [];
    if ((g.attempts ?? 0) > 0)
      out.push(`${n(g.passing_yards)} passing yards, ${n(g.passing_tds)} TD, ${n(g.passing_interceptions)} INT on ${n(g.attempts)} attempts`);
    if ((g.carries ?? 0) > 0) out.push(`${n(g.carries)} carries, ${n(g.rushing_yards)} rushing yards, ${n(g.rushing_tds)} TD`);
    if ((g.targets ?? 0) > 0 || (g.receptions ?? 0) > 0)
      out.push(`${n(g.receptions)} catches on ${n(g.targets)} targets, ${n(g.receiving_yards)} receiving yards, ${n(g.receiving_tds)} TD`);
    return out;
  });
</script>

{#if item.scope === "game" || item.week != null}
  <div class="mt-3 rounded-lg border border-line bg-raised p-3 text-sm leading-snug" data-testid={testid}>
    <p class="ll-label mb-1">ISAF data · {item.week != null ? `Week ${item.week}` : "this game"}{item.opponent ? ` vs ${item.opponent}` : ""}</p>
    {#if !league}
      <p class="text-ink-3">Open a league to see his line for this game.</p>
    {:else if !r.data && !r.error}
      <div class="ll-skel h-5" aria-label="Loading"></div>
    {:else if !row}
      <p class="text-ink-3" data-testid={`${testid}-none`}>No line for this game in our files.</p>
    {:else if row.played === false}
      <p class="text-ink-3">He did not play in this game.</p>
    {:else}
      {#if parts.length}<p class="text-ink-2">{parts.join(" · ")}</p>{/if}
      <p class="text-ink"><strong class="tabnum">{pts1(row.points)}</strong> points{scoring ? ` in ${scoring} scoring` : ""}</p>
    {/if}
    <p class="mt-1 text-xs text-ink-3">Our numbers from the play-by-play, not from the video.</p>
  </div>
{/if}
