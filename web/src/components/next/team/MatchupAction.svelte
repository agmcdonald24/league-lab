<script lang="ts">
  // UX-1: on a player's card, under his film: a back's front or a receiver's corners. Back returns to this card.
  import type { PlayerCard } from "../../../lib/api";
  import { cardPanel } from "../../../lib/next/team";
  import { teamKey, teamLabel } from "../../../lib/theme";
  import Icon from "../Icon.svelte";
  import PanelLink from "../PanelLink.svelte";

  let { d, league, team }: { d: PlayerCard; league: string | null; team: number | null } = $props();
  const panel = $derived(cardPanel(d));
  const target = $derived(panel === "trenches" ? { offense: teamKey(d.team), week: d.game?.week ?? null, back: d.gsis_id } : { wr: d.gsis_id });
</script>

{#if panel}
  <PanelLink id="card:{d.gsis_id}:{panel}" {panel} {target} {league} {team} source="card" class="nx-go w-full" testid="card-panel"
    ><Icon name="matchups" size={17} />{panel === "trenches" ? "In the Trenches" : "WR vs CB"} · {teamLabel(d.team)} vs {teamLabel(d.game?.opponent)}<Icon name="right" size={15} /></PanelLink
  >
{/if}
