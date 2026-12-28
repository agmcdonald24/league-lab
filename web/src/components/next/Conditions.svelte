<script lang="ts">
  // HF-3: the game's weather in words, on its own dark ground so any photo can be behind it, and its Pause.
  import type { GameDay } from "../../lib/gameday";
  import WeatherPause from "./WeatherPause.svelte";

  let { day, where = null, paused = $bindable(false) }: { day: GameDay; where?: string | null; paused?: boolean } = $props();
</script>

{#if day.words || where}
  <div class="conditions" data-testid="conditions" data-sky={day.air.sky} data-light={day.air.light}>
    <p>{[where, day.words].filter(Boolean).join(" · ")}</p>
    {#if day.falling}<WeatherPause bind:paused />{/if}
  </div>
{/if}

<style>
  .conditions {
    display: flex;
    width: fit-content;
    max-width: 100%;
    align-items: center;
    border-radius: 0.25rem;
    background: #07111beb;
    color: #fff;
    font-size: 0.75rem;
    line-height: 1.3;
  }
  p {
    padding: 0.3125rem 0.5rem;
  }
</style>
