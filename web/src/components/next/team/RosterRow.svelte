<script lang="ts">
  // UX-1: one player. The row opens him (the preview on a desktop, his card on a phone); the link beside it goes straight
  // to his matchup. The button covers the row and the link sits over it, so neither is inside the other.
  import { gameWords, numberOf, panelOf, panelTarget, statusOf, type PlayerGame, type Row } from "../../../lib/next/team";
  import { withContext } from "../../../lib/md";
  import { waiversFor } from "../../../lib/week";
  import Face from "../Face.svelte";
  import Icon from "../Icon.svelte";
  import PanelLink from "../PanelLink.svelte";

  let {
    row,
    game,
    points,
    week,
    league,
    team,
    on,
    preview,
    onpick,
  }: { row: Row; game: PlayerGame | null; points?: Record<string, number>; week: number | null; league: string; team: number; on: boolean; preview: boolean; onpick: () => void } = $props();
  const p = $derived(row.p);
  const n = $derived(p ? numberOf(p, game, points) : null);
  const st = $derived(p ? statusOf(p) : null);
  const panel = $derived(p ? panelOf(p, game) : null);
  const where = $derived(p ? gameWords(p.team, game) : "");
  const can = $derived(!!p?.gsis_id);
  const said = $derived(p ? [p.player_name, row.slotFull, where, st?.word, n ? `${n.value.toFixed(1)} ${n.kind === "pts" ? "points" : "projected points"}` : null].filter(Boolean).join(", ") : "");
</script>

<li class="nx-row row {on ? 'on' : ''}" data-testid="roster-row" data-id={row.id} data-pos={p?.position ?? ""} data-slot={row.slot}>
  {#if p && can}<button type="button" class="absolute inset-0 focus-visible:-outline-offset-2" aria-label={said} aria-pressed={preview ? on : undefined} onclick={onpick} data-testid="row-open"></button>{/if}
  <span class="nx-num nx-sky text-lg" title={row.slotFull}>{row.slot}</span>
  {#if p}
    <Face url={p.headshot_url} name={p.player_name ?? ""} size={40} />
    <div class="min-w-0">
      <p class="line-clamp-3 leading-tight font-bold break-words">{p.player_name}</p>
      <p class="mt-0.5 text-xs leading-tight text-ink-3"><span class="whitespace-nowrap" data-testid="row-game">{where}</span>{#if st}&nbsp;· <b class={st.tone === "coral" ? "text-bad" : "text-warn"}>{st.word}</b>{/if}</p>
    </div>
    <p class="text-right" data-testid="row-number" data-kind={n?.kind ?? "none"}>
      <span class="nx-num text-[1.375rem]">{n ? n.value.toFixed(1) : "—"}</span>
      {#if n}<span class="block text-[11px] leading-tight {n.kind === 'pts' ? 'font-bold text-ink-2' : 'text-ink-3'}">{n.kind}</span>{/if}
    </p>
    {#if panel}
      <PanelLink id="roster:{p.gsis_id}:{panel}" {panel} target={panelTarget(p, game, week)} {league} {team} source="roster" class="go" label="{panel === 'trenches' ? 'In the Trenches' : 'WR vs CB'}: {p.player_name}" testid="row-panel"
        >{panel === "trenches" ? "Trenches" : "WR vs CB"}<Icon name="right" size={14} /></PanelLink
      >
    {:else if can}<span class="justify-self-end text-ink-3" aria-hidden="true"><Icon name="right" size={16} /></span>{/if}
  {:else}
    <p class="col-span-2 font-bold text-bad">Open slot</p>
    <a class="col-span-2 inline-flex min-h-11 items-center justify-self-end text-[13px] font-bold text-accent" href={withContext(waiversFor(row.slotFull), { league, team })}>Find a player</a>
  {/if}
</li>

<style>
  .row {
    display: grid;
    grid-template-columns: 2.125rem 2.5rem minmax(0, 1fr) 2.75rem 4.625rem;
    align-items: center;
    gap: 0.5rem;
    min-height: 4rem;
    padding: 0.25rem 0.625rem 0.25rem 0.75rem;
    border-top: 1px solid var(--ll-line);
  }
  .row > :global(:not(button, .go, a)) {
    position: relative;
    pointer-events: none;
  }
  .row > :global(:is(.go, a)) {
    position: relative;
    z-index: 1;
  }
  .row > :global(.go) {
    display: inline-flex;
    min-height: 2.75rem;
    align-items: center;
    justify-content: flex-end;
    gap: 0.25rem;
    justify-self: stretch;
    font-size: 0.75rem;
    font-weight: 700;
    white-space: nowrap;
    color: var(--ll-accent);
  }
  @container nx (max-width: 21.5rem) {
    .row {
      grid-template-columns: 1.875rem 2rem minmax(0, 1fr) 2.375rem 4.125rem;
      gap: 0.375rem;
      padding-inline: 0.5rem 0.375rem;
    }
    .row > :global(.nx-face) {
      width: 2rem !important;
      height: 2rem !important;
    }
    .row > :global(.go) {
      font-size: 0.6875rem;
    }
  }
  @container nx (min-width: 40rem) {
    .row {
      grid-template-columns: 3rem 2.5rem minmax(0, 1fr) 4rem 6.5rem;
      padding-inline: 1.125rem;
      gap: 0.875rem;
    }
    .row > :global(.go) {
      font-size: 0.8125rem;
    }
  }
</style>
