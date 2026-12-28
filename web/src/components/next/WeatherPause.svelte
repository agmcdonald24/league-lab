<script lang="ts">
  // HF-3: stops and starts the rain or snow. With reduced motion set nothing moves, so there is no button.
  import Icon from "./Icon.svelte";

  let { paused = $bindable(false) }: { paused?: boolean } = $props();
</script>

<button type="button" aria-label={paused ? "Play the weather" : "Pause the weather"} onclick={() => (paused = !paused)}><Icon name={paused ? "play" : "pause"} size={13} /></button>

<style>
  button {
    position: relative;
    display: grid;
    place-items: center;
    width: 2rem;
    min-height: 1.75rem;
    flex-shrink: 0;
    border-radius: 0.25rem;
    background: #07111beb;
    color: #fff;
    cursor: pointer;
  }
  /* a full-size target around a small button */
  button::after {
    content: "";
    position: absolute;
    inset: -0.5rem -0.375rem;
  }
  @media (prefers-reduced-motion: reduce) {
    button {
      display: none;
    }
  }
</style>
