<script lang="ts">
  // ---- DY-8b round 3: the Film Room's list — one row per player-game (FilmGroupRow), the results and "Other games of …".
  // The groups come grouped and paged by the API (GET /api/film/groups); the browser never collapses raw uploads.
  import type { FilmGroup } from "../../lib/api";
  import FilmGroupRow from "./FilmGroupRow.svelte";

  let {
    groups,
    selected = null,
    onselect,
    showPlayer = true,
    testid = "film-list",
    label = "Film",
  }: { groups: FilmGroup[]; selected?: string | null; onselect: (g: FilmGroup) => void; showPlayer?: boolean; testid?: string; label?: string } = $props();
</script>

<ul class="divide-y divide-line overflow-hidden rounded-lg border border-line bg-surface" aria-label={label} data-testid={testid}>
  {#each groups as g (g.key)}
    <li><FilmGroupRow group={g} on={selected === g.key} {onselect} {showPlayer} /></li>
  {/each}
</ul>
