<script lang="ts">
  // HF-1: the header of one offense in one game, for In the Trenches and WR vs CB. The place is the game's own (the API
  // resolves it by game id), so a flip changes the words and not the photo. No photo of that place (abroad, or not cleared):
  // the plain dark header with the same line. Place unknown: no line.
  import type { Snippet } from "svelte";
  import type { GameVenue } from "../../lib/api";
  import { gameDay } from "../../lib/gameday";
  import Conditions from "./Conditions.svelte";
  import Icon from "./Icon.svelte";
  import Scene from "./Scene.svelte";

  // MR-1: `stat` is the projection, under the action on the right
  let { place, season, kickoff, title, action, stat }: { place: GameVenue | null | undefined; season: number; kickoff: string | null | undefined; title: Snippet; action?: Snippet; stat?: Snippet } = $props();
  const day = $derived(gameDay(place, season, kickoff)); // HF-3: its weather and its light at kickoff
  const shown = $derived(day.venue);
  let paused = $state(false);
</script>

<div class="head" class:nx-scene-box={shown} class:field={shown} data-testid="game-head" data-photo={shown?.id ?? "none"}>
  {#if shown}<Scene venue={shown} air={day.air} {paused} sizes="(min-width: 64rem) 44rem, 100vw" />{/if}
  <div class="min-w-0">
    {@render title()}
    {#if place}<p class="where" data-testid="game-venue"><Icon name="pin" size={13} /><span>{place.name}<span class="town">, {place.place}</span></span></p>{/if}
    {#if day.words}<div class="mt-2"><Conditions {day} bind:paused /></div>{/if}
  </div>
  <div class="right">{@render action?.()}{@render stat?.()}</div>
</div>

<style>
  .head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 0.75rem;
    padding: 0.75rem;
  }
  .right {
    display: flex;
    flex: none;
    flex-direction: column;
    align-items: flex-end;
    justify-content: space-between;
    gap: 0.625rem;
  }
  .where {
    display: flex;
    align-items: center;
    gap: 0.3125rem;
    margin-top: 0.375rem;
    font-size: 0.75rem;
    line-height: 1.25;
    color: var(--ll-ink-2);
  }
  .field {
    min-height: 6.25rem;
  }
  .field::before {
    background: linear-gradient(95deg, #07131efa, #07131ed9 55%, #07131ecc 100%);
  }
  .field :global(:is(.nx-cap, h2 span, .range, .when)),
  .field .where {
    color: #e2eaf1;
  }
  .field :global(.nx-btn) {
    border-color: #ffffff80;
    background: #07111bd9;
  }
  .field :global(.nx-btn:hover:not(:disabled)) {
    background: #1c2731;
  }
  @container nx (max-width: 24rem) {
    .town {
      display: none;
    }
  }
  @container nx (min-width: 44rem) {
    .head {
      padding: 1rem;
    }
    .field {
      min-height: 8.125rem;
    }
    .field::before {
      background: linear-gradient(95deg, #07131efa 20%, #07131ebf 45%, #07131eb3 62%, #07131eeb 88%);
    }
  }
</style>
