<script lang="ts">
  // HF-1: one stadium photo behind one header. The parent sets the size and the fade (class `nx-scene-box`), so nothing
  // moves while the picture loads or when it fails: the dark panel is simply what stays.
  import { photoOf, type Venue } from "../../lib/venues";

  let { venue, sizes }: { venue: Venue; sizes: string } = $props();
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
    onerror={() => (broken = photo.lg)}
    data-testid="scene"
    data-venue={venue.id}
  />
{/if}
