<script lang="ts">
  // ISAF player profiles, revision 2 (the build brief § 1; docs/PLAYER_CARD.md "Web (Pass B)"): ONE shared top for the
  // drawer's Overview and the full page — identity → film (the full embed, visible on the first render) → the roster
  // decision and its forecast → one usage comparison → follow-ups behind a tap. The drawer stacks it; the full page puts
  // the film beside the decision from 1024 px, the evidence and the follow-ups under them. Recommendation and render
  // stay apart: the decision never waits for the film (the frame keeps its place while it loads).
  import { tick } from "svelte";
  import type { PlayerCard } from "../../lib/api";
  import FilmLead from "../film/FilmLead.svelte";
  import Decision from "./Decision.svelte";
  import FollowUps from "./FollowUps.svelte";
  import PlayerTop from "./PlayerTop.svelte";
  import UsageEvidence from "./UsageEvidence.svelte";
  import MatchupAction from "../next/team/MatchupAction.svelte"; // ---- UX-1
  import { cardPanel } from "../../lib/next/team";
  import PlayerPoster from "../next/PlayerPoster.svelte"; // ---- HF-1
  import { ui } from "../../lib/ui.svelte";

  let {
    d,
    league,
    team = null,
    onauth,
    onlink,
    context = null,
    layout = "drawer",
    withFilm = true,
    prefix = "pane",
    testid = "pane-card",
  }: {
    d: PlayerCard;
    league: string | null;
    team?: number | null;
    onauth: () => void;
    onlink: (tab: "usage" | "gamelog") => void;
    context?: string | null;
    layout?: "drawer" | "page";
    withFilm?: boolean;
    prefix?: string;
    testid?: string;
  } = $props();

  let changesOpen = $state(false);
  $effect(() => {
    void d.gsis_id;
    void league;
    changesOpen = false;
  });
  async function review() {
    changesOpen = true;
    await tick();
    const el = document.getElementById(`${prefix}-followups-changes`);
    el?.scrollIntoView({ block: "nearest" });
    el?.querySelector("summary")?.focus({ preventScroll: true });
  }
  const film = $derived(withFilm && d.position !== "DEF");
  // ---- UX-1: the redesign's matchup action, straight under the film (then the follow-ups do not repeat it)
  const act = $derived(ui.next && cardPanel(d) !== null);
</script>

{#snippet poster()}<PlayerPoster url={d.headshot_url} name={d.player_name} team={d.team} season={d.season} />{/snippet}

{#if layout === "page"}
  <!-- the full page: identity across; from 1024 px the film on the left, the decision, the evidence and the follow-ups
       stacked beside it (a phone stacks them all in the drawer's order) -->
  <div class="space-y-3" data-testid={testid} data-gsis={d.gsis_id}>
    <PlayerTop {d} {context} testid={`${prefix}-top`} />
    <div class="grid grid-cols-1 gap-3 wide:grid-cols-[minmax(0,7fr)_minmax(0,5fr)] wide:items-start">
      {#if film}<div class="min-w-0"><FilmLead gsis={d.gsis_id} name={d.player_name} season={d.season} {onauth} testid={`${prefix}-lead`} none={ui.next ? poster : undefined} /></div>{/if}
      <div class="min-w-0 space-y-3 {film ? '' : 'wide:col-span-2'}">
        {#if act}<MatchupAction {d} {league} {team} />{/if}
        <Decision {d} {league} {team} onreview={review} />
        {#if d.evidence?.rows?.length}<div class="rounded-lg border border-line bg-surface px-3.5 pt-3 pb-1"><UsageEvidence e={d.evidence} {onlink} /></div>{/if}
        <FollowUps {d} noTrenches={act} {league} {team} {prefix} bind:changesOpen testid={`${prefix}-followups`} />
      </div>
    </div>
  </div>
{:else}
  <div class="space-y-3" data-testid={testid} data-gsis={d.gsis_id}>
    <PlayerTop {d} {context} testid={`${prefix}-top`} />
    {#if film}<FilmLead gsis={d.gsis_id} name={d.player_name} season={d.season} {onauth} testid={`${prefix}-lead`} none={ui.next ? poster : undefined} />{/if}
    {#if act}<MatchupAction {d} {league} {team} />{/if}
    <Decision {d} {league} {team} onreview={review} />
    {#if d.evidence?.rows?.length}<UsageEvidence e={d.evidence} {onlink} />{/if}
    <FollowUps {d} noTrenches={act} {league} {team} {prefix} bind:changesOpen testid={`${prefix}-followups`} />
  </div>
{/if}
