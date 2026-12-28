<script lang="ts">
  // UX-1, WR vs CB: who is across from him. One likely corner, two with equal weight, or the reason there is none: an
  // empty side is never drawn as an unnamed opponent. The corner stays sky blue whatever his rank.
  import type { BoardCorner, BoardRow } from "../../../lib/api";
  import { callOf, namedOf, noCallTag, sideWords } from "../../../lib/coverage";
  import { teamLabel } from "../../../lib/theme";
  import Face from "../Face.svelte";

  let { row, onplayer, oncorner }: { row: BoardRow; onplayer: () => void; oncorner: (i: number) => void } = $props();
  const kind = $derived(callOf(row));
  const shown = $derived<BoardCorner[]>(kind === "likely" ? namedOf(row).slice(0, 1) : kind === "either" ? namedOf(row).slice(0, 2) : []);
  const opp = $derived(teamLabel(row.opponent));
</script>

<div class="duel" data-testid="pairing" data-call={kind}>
  <button type="button" class="who" onclick={onplayer} aria-label="{row.player_name}: open his card" data-testid="pairing-wr">
    <span class="face"><Face url={row.headshot_url} name={row.player_name} size={76} fluid tone="lime" eager /></span>
    <span class="min-w-0"><span class="nx-cap !text-accent">{teamLabel(row.team)} · WR</span><b class="nx-num name">{row.player_name}</b></span>
  </button>
  <span class="versus" aria-hidden="true">VS</span>
  {#if shown.length}
    <div class="min-w-0 {shown.length === 2 ? 'duo' : ''}">
      {#each shown as c, i (i)}
        <button type="button" class="who" onclick={() => oncorner(i)} aria-label="{c.name}, {opp} {c.side ?? 'corner'}: his rank" data-testid="pairing-cb">
          <span class="face"><Face url={c.headshot_url} name={c.name ?? ""} size={shown.length === 2 ? 44 : 76} fluid tone="sky" eager /></span>
          <span class="min-w-0"><span class="nx-cap nx-sky">{opp} · {sideWords(c.side)}</span><b class="nx-num name">{c.name}</b></span>
        </button>
      {/each}
    </div>
  {:else}
    <div class="px-2 text-center" data-testid="pairing-none">
      <p class="nx-num name">{kind === "unclear" ? "Coverage unclear" : "No corner named"}</p>
      <p class="mt-1.5 text-xs text-ink-2">{kind === "unclear" ? (namedOf(row).length ? "One candidate listed" : "No clear candidate") : noCallTag(row)}</p>
    </div>
  {/if}
</div>

<style>
  .duel {
    position: relative;
    display: grid;
    grid-template-columns: minmax(0, 1fr) 28px minmax(0, 1fr);
    align-items: center;
    padding: 18px 6px;
    background: linear-gradient(115deg, #203438 0%, #183234 49.6%, #41535d 49.7%, #41535d 50.3%, #1b2a3c 50.4%, #152132 100%);
  }
  .duel::before,
  .duel::after {
    content: "";
    position: absolute;
    inset: 5px 0 auto;
    height: 6px;
    background: repeating-linear-gradient(90deg, transparent 0 17px, #ffffff30 17px 19px);
  }
  .duel::after {
    inset: auto 0 5px;
  }
  .versus {
    display: grid;
    place-items: center;
    width: 28px;
    height: 28px;
    border-radius: 50%;
    background: #e3e9ef;
    color: #151d26;
    font: italic 700 17px var(--nx-cond);
  }
  .who {
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 9px;
    width: 100%;
    min-width: 0;
    min-height: 138px;
    padding: 4px;
    border-radius: 6px;
    text-align: center;
  }
  .who:hover .name {
    text-decoration: underline;
    text-underline-offset: 3px;
  }
  .face {
    width: 72px;
    flex: none;
  }
  .name {
    display: block;
    margin-top: 4px;
    font-size: 20px;
    text-transform: uppercase;
    overflow-wrap: anywhere;
    text-wrap: balance;
  }
  .duo .who {
    flex-direction: row;
    gap: 7px;
    min-height: 76px;
    text-align: left;
  }
  .duo .who + .who {
    border-top: 1px solid #415268;
    border-radius: 0 0 6px 6px;
  }
  .duo .face {
    width: 38px;
  }
  .duo .name {
    font-size: 18px;
  }
  @container nx (min-width: 40rem) {
    .duel {
      grid-template-columns: minmax(0, 1fr) 36px minmax(0, 1fr);
      padding: 22px 10px;
    }
    .versus {
      width: 36px;
      height: 36px;
      font-size: 22px;
    }
    .face {
      width: 88px;
    }
    .name {
      font-size: 23px;
    }
    .duo .face {
      width: 48px;
    }
    .duo .name {
      font-size: 21px;
    }
  }
</style>
