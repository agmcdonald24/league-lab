<script lang="ts">
  // HF-1: a player in front of his home field. The NFL's portraits are transparent and stand on the photo; any other picture
  // gets a frame on purpose; no picture (or a broken one) is his initials.
  import { cutout } from "../../lib/headshot";
  import { splitName } from "../../lib/theme";

  let { url, name }: { url: string | null | undefined; name: string } = $props();
  let broken = $state<string | null>(null);
  const cut = $derived(cutout(url, 640));
  const src = $derived(url && broken !== url ? (cut ?? url) : null);
  const n = $derived(splitName(name));
</script>

<div class="portrait" class:framed={!!src && !cut} aria-hidden="true" data-testid="portrait" data-kind={!src ? "initials" : cut ? "cutout" : "framed"}>
  {#if src}<img {src} alt="" referrerpolicy="no-referrer" decoding="async" onerror={() => (broken = url ?? null)} />
  {:else}<span class="nx-num">{(n[0][0] ?? "") + (n[1][0] ?? "")}</span>{/if}
</div>

<style>
  .portrait {
    position: absolute;
    inset: 4% 0 0 auto;
    width: 58%;
    display: grid;
    place-items: end center;
    pointer-events: none;
  }
  img {
    width: 100%;
    height: 100%;
    min-height: 0;
    object-fit: contain;
    object-position: 50% 100%;
  }
  .framed img {
    width: auto;
    height: 74%;
    aspect-ratio: 4 / 5;
    margin-bottom: 8%;
    object-fit: cover;
    object-position: 50% 0;
    border: 3px solid #e4ebf0;
    border-radius: 6px;
  }
  span {
    align-self: center;
    font-size: 4.5rem;
    color: #fff;
    text-shadow: 0 2px 14px #000;
  }
</style>
