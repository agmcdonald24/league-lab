<script lang="ts">
  // HF-1: the card's 16:9 media place when he has no film to show: his portrait on his team's home field that season. No play
  // button, no clip of someone else, and no claim about why there is no film. Without a photo the place closes, as before.
  import { homeOf, photoOf } from "../../lib/venues";
  import Icon from "./Icon.svelte";
  import Portrait from "./Portrait.svelte";
  import Scene from "./Scene.svelte";

  let { url, name, team, season }: { url: string | null | undefined; name: string; team: string | null; season: number } = $props();
  const venue = $derived(homeOf(team, season));
</script>

{#if venue && photoOf(venue)}
  <div class="nx-scene-box poster" data-testid="player-poster" data-venue={venue.id}>
    <Scene {venue} sizes="(min-width: 64rem) 46rem, 100vw" />
    <Portrait {url} {name} />
    <p><Icon name="pin" size={14} />Home field: {venue.name}</p>
  </div>
{/if}

<style>
  .poster {
    aspect-ratio: 16 / 9;
    min-height: 200px;
    width: 100%;
    border-radius: 0.5rem;
  }
  .poster::before {
    background: linear-gradient(0deg, #07111bd9, #07111b4d 45%, #07111b1a);
  }
  p {
    position: absolute;
    bottom: 0.625rem;
    left: 0.625rem;
    display: flex;
    max-width: calc(100% - 1.25rem);
    align-items: center;
    gap: 0.375rem;
    border-radius: 4px;
    background: #07111be0;
    padding: 0.25rem 0.5rem;
    font-size: 0.75rem;
    color: #fff;
  }
</style>
