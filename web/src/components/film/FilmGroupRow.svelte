<script lang="ts">
  // ---- DY-8b round 3: one player-game in the Film Room's results (GET /api/film/groups): the position, the player, his
  // team at game time, the matchup and week, a short stat line from our data and the number of distinct uploads. A
  // button (nothing is embedded in a list); the selected row is marked plainly (▶, the accent band, aria-current).
  import type { FilmGroup } from "../../lib/api";
  import { teamLabel } from "../../lib/theme";
  import { groupWhen, materialLabel } from "../../lib/film";
  import PosBadge from "../PosBadge.svelte";

  let { group, on = false, onselect, showPlayer = true }: { group: FilmGroup; on?: boolean; onselect: (g: FilmGroup) => void; showPlayer?: boolean } = $props();

  const g = $derived(group);
  const team = $derived(teamLabel(g.team) ?? teamLabel(g.player?.team) ?? g.player?.school ?? null);
</script>

<button
  type="button"
  class="flex min-h-14 w-full items-start gap-2.5 border-l-4 px-3 py-2.5 text-left hover:bg-raised focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-accent {on
    ? 'border-accent bg-accent-soft'
    : 'border-transparent'}"
  aria-current={on ? "true" : undefined}
  aria-pressed={on}
  data-key={g.key}
  data-testid="film-row"
  onclick={() => onselect(g)}
>
  {#if showPlayer}<span class="mt-0.5 shrink-0"><PosBadge pos={g.player?.position} /></span>{/if}
  <span class="min-w-0 flex-1">
    {#if showPlayer}
      <span class="block truncate font-semibold text-ink" data-testid="film-row-name"
        >{on ? "▶ " : ""}{g.player?.name ?? "Unknown player"}{#if team}<span class="font-normal text-ink-3">{` · ${team}`}</span>{/if}</span
      >
      <span class="block text-sm text-ink-2" data-testid="film-row-when">{groupWhen(g)}</span>
    {:else}
      <span class="block truncate font-semibold text-ink" data-testid="film-row-when">{on ? "▶ " : ""}{groupWhen(g)}</span>
    {/if}
    {#if g.stat_line}<span class="block truncate text-xs text-ink-2" data-testid="film-row-line">{g.stat_line}</span>{/if}
    <span class="block truncate text-xs text-ink-3">{materialLabel(g.lead, g.kind)} · {g.lead.channel ?? "Uploader not checked yet"}</span>
  </span>
  <span class="ml-1 shrink-0 self-center rounded-full border border-line px-2 py-0.5 text-xs font-semibold whitespace-nowrap text-ink-2 tabnum" data-testid="film-row-count"
    >{g.videos} video{g.videos === 1 ? "" : "s"}</span
  >
</button>
