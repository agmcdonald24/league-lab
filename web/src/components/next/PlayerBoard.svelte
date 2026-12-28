<script lang="ts">
  // UX-1 · Compare starts here: the position's players by points per game over the weeks chosen, one press to put a
  // player on the chart or take him off. The list is the Stats answer's own order and numbers.
  import type { StatsRow } from "../../lib/api";
  import { countWords } from "../../lib/combo";
  import { ACTUAL, MAX_PLAYERS, measure, norm, RESEARCH_POSITIONS, type ResearchPosition } from "../../lib/compareResearch";
  import { POSITION_WORDS } from "../../lib/next/compareNext";
  import { fmt, teamLabel } from "../../lib/theme";
  import Face from "./Face.svelte";
  import Icon from "./Icon.svelte";

  let {
    pool,
    ready,
    chosen,
    position,
    min,
    onposition,
    onpick,
  }: { pool: StatsRow[]; ready: boolean; chosen: string[]; position: ResearchPosition; min: number; onposition: (p: string) => void; onpick: (ids: string[]) => void } = $props();

  let query = $state("");
  const first = matchMedia("(min-width: 64rem)").matches ? 8 : 6; // a phone reaches the chart sooner
  let shown = $state(first);
  const eligible = $derived(
    pool.filter((p) => p.games >= min && measure(p, ACTUAL) !== null).sort((x, y) => measure(y, ACTUAL)! - measure(x, ACTUAL)! || x.gsis_id.localeCompare(y.gsis_id)),
  );
  // a search reads the whole position, also a player with fewer games than the minimum: his games stand beside him
  const found = $derived.by(() => {
    const q = norm(query);
    return q ? pool.filter((p) => norm(`${p.player_name} ${p.team ?? ""}`).includes(q)) : eligible;
  });
  const list = $derived(found.slice(0, shown));
  const full = $derived(chosen.length >= MAX_PLAYERS);
  const toggle = (g: string) => onpick(chosen.includes(g) ? chosen.filter((x) => x !== g) : full ? chosen : [...chosen, g]);
</script>

<section class="nx-panel" aria-label="Choose players" data-testid="player-board">
  <div class="flex items-center justify-between gap-3 border-b border-line px-4 py-3">
    <h2 class="nx-h3">{POSITION_WORDS[position]}</h2>
    <span class="nx-cap" role="status" data-testid="board-count">{chosen.length} / {MAX_PLAYERS} selected</span>
  </div>
  <div class="flex gap-2 border-b border-line p-3">
    <label class="sr-only" for="ll-research-find">Find a player by name or NFL team</label>
    <input id="ll-research-find" class="ll-input min-h-11 min-w-0 flex-1" type="search" autocomplete="off" placeholder="Find a player or NFL team" disabled={!ready} bind:value={query} oninput={() => (shown = first)} data-testid="research-find" />
    <label class="sr-only" for="ll-research-position">Position</label>
    <select id="ll-research-position" class="ll-input min-h-11 w-20" value={position} onchange={(e) => onposition(e.currentTarget.value)} data-testid="research-position">
      {#each RESEARCH_POSITIONS as p (p)}<option value={p}>{p === "ALL" ? "All" : p}</option>{/each}
    </select>
  </div>
  <span class="sr-only" role="status">{query ? countWords(found.length) : ""}</span>
  {#if !ready}
    <div class="ll-skel m-3 h-80"></div>
  {:else if !list.length}
    <p class="p-4 text-sm text-ink-2" data-testid="research-no-hit">{query ? `No one by that name played in these weeks${position === "ALL" ? "" : ` at ${position}`}.` : "No one has played enough games in these weeks. Lower the minimum or pick other weeks."}</p>
  {:else}
    <div class="nx-cap flex items-center gap-2 border-b border-line px-4 py-2" aria-hidden="true"><span class="flex-1">Player</span><span class="w-8 text-right">GP</span><span class="w-12 text-right">Avg</span><span class="w-6"></span></div>
    <ul>
      {#each list as p (p.gsis_id)}
        {@const picked = chosen.includes(p.gsis_id)}
        <li class="nx-row border-b border-line {picked ? 'on' : ''}">
          <button
            type="button"
            class="flex min-h-[60px] w-full items-center gap-2 px-4 py-2 text-left disabled:opacity-60"
            aria-pressed={picked}
            disabled={full && !picked}
            onclick={() => toggle(p.gsis_id)}
            data-testid="board-row"
            data-gsis={p.gsis_id}
          >
            <Face url={p.headshot_url} name={p.player_name} size={36} />
            <span class="ml-1 min-w-0 flex-1"
              ><span class="block text-[15px] leading-tight font-bold break-words">{p.player_name}</span><span class="block text-xs text-ink-3">{position === "ALL" ? `${p.position} · ` : ""}{teamLabel(p.team) ?? "FA"}</span></span
            >
            <span class="tabnum w-8 text-right text-sm text-ink-2"><span class="sr-only">games </span>{p.games}</span>
            <span class="tabnum w-12 text-right text-[15px] font-bold"><span class="sr-only">points per game </span>{fmt.pts(measure(p, ACTUAL))}</span>
            <span class="grid w-6 place-items-center {picked ? 'text-accent' : 'text-ink-3'}"><Icon name={picked ? "check" : "plus"} /></span>
          </button>
        </li>
      {/each}
    </ul>
    <div class="flex flex-wrap items-center justify-between gap-x-3 px-4 py-1.5 text-sm">
      {#if found.length > list.length}<button type="button" class="min-h-11 font-semibold hover:text-accent" onclick={() => (shown += 12)} data-testid="board-more">Show more ({found.length - list.length})</button>{:else}<span></span>{/if}
      {#if full}<span class="text-ink-3">Remove one to add another.</span>{/if}
    </div>
  {/if}
</section>
