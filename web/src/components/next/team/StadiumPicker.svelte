<script lang="ts">
  // HF-1: the home stadium of one fantasy team. The photos are asked for only once this is open (the sheet mounts its
  // content then), the small ones, as they scroll in. Focus, Escape and Back are the sheet's.
  import { choices, matches, photoOf, teamsOf } from "../../../lib/venues";
  import { PLAIN } from "../../../lib/stadium.svelte";
  import Icon from "../Icon.svelte";
  import Scene from "../Scene.svelte";

  let { team, current, onpick }: { team: string; current: string | null; onpick: (id: string) => void } = $props();
  let q = $state("");
  const all = choices();
  const shown = $derived(all.filter((v) => matches(v, q.trim())));
  const credited = all.flatMap((v) => {
    const c = photoOf(v)?.credit;
    return c ? [{ v, c }] : [];
  });
</script>

<p class="text-ink-2">The backdrop for {team}. It changes nothing about players, games or projections.</p>
<label class="mt-3 block"><span class="sr-only">Find a stadium</span><input class="ll-input min-h-11 w-full" type="search" placeholder="City, stadium or team code" bind:value={q} data-testid="stadium-search" /></label>
<div class="grid grid-cols-2 gap-2.5 pt-3 sm:grid-cols-3" role="group" aria-label="Stadiums">
  {#if !q.trim()}
    <button type="button" class="tile plain" aria-pressed={current === null} onclick={() => onpick(PLAIN)} data-testid="stadium-plain"><span><b>Plain background</b><small>No photo</small></span>{#if current === null}<Icon name="check" size={20} />{/if}</button>
  {/if}
  {#each shown as v (v.id)}
    <button type="button" class="tile nx-scene-box" aria-pressed={current === v.id} onclick={() => onpick(v.id)} data-testid="stadium-tile" data-id={v.id}>
      <Scene venue={v} sizes="17rem" small />
      <span><b>{v.name}</b><small>{teamsOf(v)} · {v.place}</small></span>
      {#if current === v.id}<Icon name="check" size={20} />{/if}
    </button>
  {/each}
</div>
<p class="text-ink-2 {shown.length ? 'sr-only' : 'py-6'}" role="status" data-testid="stadium-none">{shown.length ? `${shown.length} stadiums` : "No stadiums found. Try a city or a team code."}</p>
{#if credited.length}
  <details class="mt-4 text-xs text-ink-3" data-testid="stadium-credits">
    <summary class="min-h-11 cursor-pointer py-3 font-bold">Photo credits</summary>
    <ul class="space-y-1.5 pb-2">
      {#each credited as { v, c } (v.id)}<li>{v.name}: <a class="ll-link" href={c.source} target="_blank" rel="noopener">{c.by}</a>, <a class="ll-link" href={c.licenseUrl} target="_blank" rel="noopener">{c.license}</a>. Cropped and resized.</li>{/each}
    </ul>
  </details>
{/if}

<style>
  .tile {
    position: relative;
    display: flex;
    aspect-ratio: 1.6;
    min-width: 0;
    align-items: flex-end;
    justify-content: space-between;
    gap: 0.5rem;
    border: 1px solid var(--ll-line-strong);
    border-radius: 6px;
    padding: 0.625rem;
    text-align: left;
    line-height: 1.2;
  }
  .tile::before {
    background: linear-gradient(0deg, #050d15f5, #07111bd9 38%, transparent 75%);
  }
  .tile > span {
    min-width: 0;
  }
  .tile b {
    display: block;
    font-size: 0.8125rem;
    overflow-wrap: break-word;
  }
  .tile small {
    display: block;
    margin-top: 0.1875rem;
    font-size: 0.6875rem;
    color: #ced8e2;
  }
  .plain {
    background: linear-gradient(110deg, #22303a, #10171f);
  }
  .tile:hover,
  .tile[aria-pressed="true"] {
    border-color: var(--ll-accent);
    box-shadow: inset 0 0 0 1px var(--ll-accent);
  }
  .tile[aria-pressed="true"] :global(svg) {
    color: var(--ll-accent);
  }
</style>
