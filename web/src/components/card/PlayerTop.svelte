<script lang="ts">
  // ISAF player profiles, revision 2 (the build brief § 1, row 1): the Overview's identity header, shared by the drawer
  // and the full page — headshot on his team's colour, the name (wraps, never truncated), position · team · opponent ·
  // kickoff with its time zone (or the game's state), a critical status chip beside the name, and — once, on the full
  // page only (the drawer's sticky head already says it) — league · scoring · week. The draft, school and bio live
  // under "Player details".
  import type { PlayerCard } from "../../lib/api";
  import { statusTone } from "../../lib/card";
  import { kickoffWords, opponentWords } from "../../lib/player-top";
  import { onColor, team as teamColors, teamLabel } from "../../lib/theme";
  import { ui } from "../../lib/ui.svelte";
  import { homeOf } from "../../lib/venues"; // ---- HF-1
  import { gameDay } from "../../lib/gameday"; // ---- HF-3
  import Headshot from "../Headshot.svelte";
  import Scene from "../next/Scene.svelte";
  import WeatherPause from "../next/WeatherPause.svelte";

  let { d, context = null, testid = "player-top" }: { d: PlayerCard; context?: string | null; testid?: string } = $props();

  const c = $derived(teamColors(d.team));
  const tone = $derived(statusTone(d.injury_status));
  // ---- HF-1: his NFL team's home field that season behind his name, in the redesign; without one, his team's colour as before
  // ---- HF-3: once the week's game is known, the stadium he plays in that week, with its weather and its light at kickoff
  const day = $derived(ui.next ? gameDay(d.game?.venue, d.season, d.game?.kickoff, homeOf(d.team, d.season)) : null);
  const field = $derived(day?.venue ?? null);
  const where = $derived(field && d.game?.venue ? [d.game.venue.name, day?.words].filter(Boolean).join(" · ") : null);
  let paused = $state(false);
  const meta = $derived(
    [d.position, d.position !== "DEF" ? (teamLabel(d.team) ?? "No NFL team") : null, opponentWords(d), kickoffWords(d)].filter((x): x is string => !!x),
  );
</script>

<header
  class="relative flex gap-3 overflow-hidden rounded-lg border border-line py-2.5 pr-3 pl-4 {field ? 'nx-scene-box field items-end' + (where ? ' told' : '') : 'items-center bg-surface'}"
  data-venue={field?.id ?? "none"}
  style={field ? undefined : `background:linear-gradient(100deg, color-mix(in oklab, ${c.primary} 34%, var(--ll-surface)) 0%, var(--ll-surface) 72%)`}
  data-testid={testid}
  data-team={teamLabel(d.team) ?? ""}
>
  {#if field && day}
    <Scene venue={field} air={day.air} {paused} sizes="(min-width: 64rem) 72rem, 100vw" />
    {#if day.falling}<div class="absolute top-2 right-2"><WeatherPause bind:paused /></div>{/if}
  {/if}
  <span class="absolute inset-y-0 left-0 w-1.5" style="background:{c.accent}" aria-hidden="true"></span>
  {#if d.position === "DEF" && !d.headshot_url}
    <!-- a team defense: its code where a face would be (the team badge's own pairing of colour and ink) -->
    <span
      class="grid h-14 w-14 shrink-0 place-items-center rounded-full text-lg font-black tracking-tight"
      style="color:{onColor(c.primary)};background:color-mix(in oklab, {c.primary} 80%, #000)"
      data-testid="card-unit-mark">{teamLabel(d.team)}</span
    >
  {:else}
    <span class="shrink-0" aria-hidden="true"><Headshot url={d.headshot_url ?? null} name={d.player_name} team={d.team} size={56} eager /></span>
  {/if}
  <div class="min-w-0 flex-1">
    {#if context}<p class="ll-label truncate" data-testid={`${testid}-context`}>{context}</p>{/if}
    <div class="flex flex-wrap items-center gap-x-2 gap-y-1">
      <h2 class="text-xl leading-tight font-bold tracking-tight break-words text-ink" data-testid="card-name">{d.player_name}</h2>
      {#if d.injury_status}
        <span
          class="inline-flex items-center rounded-sm px-1.5 py-0.5 text-xs font-bold {tone === 'bad' ? 'bg-bad-soft text-bad' : 'bg-warn-soft text-warn'}"
          data-testid="card-status">{d.injury_status}</span
        >
      {/if}
    </div>
    <p class="mt-0.5 text-sm leading-snug text-ink-2" data-testid={`${testid}-meta`}>{meta.join(" · ")}</p>
    {#if where}<p class="mt-0.5 text-xs leading-snug" data-testid="conditions" data-sky={day?.air.sky} data-light={day?.air.light}>{where}</p>{/if}
  </div>
</header>

<style>
  .field {
    min-height: 8.75rem;
    background: #07111b;
  }
  /* the field fills the part above the words; they sit at the foot, where the fade holds 4.5 to 1 on any picture */
  .field > :global(.nx-scene) {
    height: 80%;
  }
  .field::before {
    background: linear-gradient(0deg, #07111bfa 0%, #07111be0 4.25rem, #07111b59 6rem, #07111b1a 100%);
  }
  /* a line more of words (the place and its weather): the sky above them stays, and the fade reaches as far as they do */
  .told {
    min-height: 11rem;
    padding-top: 4rem;
  }
  .told::before {
    background: linear-gradient(0deg, #07111bfa 0%, #07111be6 calc(100% - 5rem), #07111b59 calc(100% - 2.75rem), #07111b0d 100%);
  }
  .field p {
    color: #e2eaf1;
  }
  @media (min-width: 64rem) {
    .field:has([data-testid$="-context"]) {
      min-height: 11rem;
    }
  }
</style>
