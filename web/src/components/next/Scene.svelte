<script lang="ts">
  // HF-1: one stadium photo behind one header. The parent sets the size and the fade (class `nx-scene-box`), so nothing
  // moves while the picture loads or when it fails: the dark panel is simply what stays.
  // HF-3: over it, the light and the weather of the game (`air`); STILL draws nothing.
  import { animateAir, STILL, type Atmosphere } from "../../lib/atmosphere";
  import { photoOf, type Venue } from "../../lib/venues";

  let { venue, sizes, air = STILL, paused = false }: {
    venue: Venue; sizes: string; air?: Atmosphere; paused?: boolean;
  } = $props();
  let loaded = $state<string | null>(null);
  const photo = $derived(photoOf(venue));
  let broken = $state<string | null>(null);
</script>

{#if photo && broken !== photo.lg}
  <img
    class="nx-scene"
    {sizes}
    srcset="{photo.sm} 480w, {photo.lg} 1440w"
    src={photo.sm}
    alt=""
    style="object-position:{venue.x}% {venue.y}%"
    onload={() => (loaded = photo.lg)}
    onerror={() => (broken = photo.lg)}
    data-testid="scene"
    data-venue={venue.id}
  />
  {#if loaded === photo.lg && air !== STILL}
    <canvas class="nx-scene" aria-hidden="true" data-testid="scene-air" use:animateAir={{ id: venue.id, air, paused, continuous: air.sky === "Rain" || air.sky === "Snow" }}></canvas>
  {/if}
{/if}
