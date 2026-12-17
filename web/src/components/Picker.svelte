<script lang="ts" module>
  /** The league select's last option: the sign-in / league picker screen. */
  export const OTHER = "__leagues";
</script>

<script lang="ts">
  // The context controls: which league, which team. From 768 px the two selects sit in the bar as they always have.
  // Under 768 px (the ISAF brief: "collapse league/team into one context control") they are one button that names the
  // league and the team; a tap opens them in a sheet under the bar (positioned by the bar's own relative row, like the search results), a team pick or a tap outside closes it. The selects
  // keep their ids and test ids in both layouts: nothing else on the site tells the two apart.
  import type { Roster } from "../lib/api";
  import type { LeagueOption } from "../lib/leagues";

  let {
    leagues,
    league,
    rosters,
    team,
    onleague,
    onteam,
  }: {
    leagues: LeagueOption[];
    league: string | null;
    rosters: Roster[];
    team: number | null;
    onleague: (league: string) => void;
    onteam: (team: number | null) => void;
  } = $props();

  const sel = "ll-input min-w-0 flex-1 truncate py-1.5 pr-7 text-sm font-semibold";
  let open = $state(false);
  let root = $state<HTMLDivElement | null>(null);
  const leagueName = $derived(leagues.find((l) => l.league_id === league)?.name ?? "League");
  const teamName = $derived(rosters.find((r) => r.roster_id === team)?.team_name ?? null);
  function outside(e: MouseEvent) {
    if (open && root && !root.contains(e.target as Node)) open = false;
  }
</script>

<svelte:window onclick={outside} onkeydown={(e) => e.key === "Escape" && (open = false)} />

<div class="flex min-w-0 flex-1 gap-2" bind:this={root} data-testid="picker">
  <!-- the wrapper carries md:hidden: .ll-control's own display rule is unlayered and would beat the utility -->
  <div class="flex min-w-0 flex-1 md:hidden">
    <button
      type="button"
      class="ll-control min-w-0 flex-1 justify-between gap-1 px-3 text-sm"
      aria-haspopup="dialog"
      aria-expanded={open}
      aria-label="League and team"
      onclick={() => (open = !open)}
      data-testid="context-open"
    >
      <span class="min-w-0 truncate text-left"><span class="font-bold">{leagueName}</span>{#if teamName}<span class="font-normal text-ink-2"> · {teamName}</span>{/if}</span>
      <span class="shrink-0 text-xs text-ink-3" aria-hidden="true">▾</span>
    </button>
  </div>
  <div
    class="{open
      ? 'absolute top-full right-4 left-4 z-40 mt-1 flex flex-col gap-2 rounded-lg border border-line bg-surface p-3 shadow-lg'
      : 'hidden'} md:static md:mt-0 md:flex md:w-auto md:min-w-0 md:flex-1 md:flex-row md:gap-2 md:border-0 md:bg-transparent md:p-0 md:shadow-none"
    data-testid="context-sheet"
  >
    <label class="ll-label md:sr-only" for="ll-league">League</label>
    <select id="ll-league" class={sel} value={league ?? ""} onchange={(e) => onleague(e.currentTarget.value)} data-testid="pick-league">
      {#each leagues as l, ix (`${l.league_id}#${ix}`)}
        <option value={l.league_id}>{l.name}</option>
      {/each}
      <option value={OTHER}>Other leagues (Sleeper or MFL)…</option><!-- IE-0: both platforms -->
    </select>
    <label class="ll-label md:sr-only" for="ll-team">Team</label>
    <select
      id="ll-team"
      class={sel}
      value={team === null ? "" : String(team)}
      onchange={(e) => {
        onteam(e.currentTarget.value === "" ? null : Number(e.currentTarget.value));
        open = false;
      }}
      data-testid="pick-team"
    >
      <option value="">Pick your team</option>
      {#each rosters as r, ix (`${r.roster_id}#${ix}`)}
        <option value={String(r.roster_id)}>{r.team_name}{r.manager_name ? ` (${r.manager_name})` : ""}</option>
      {/each}
    </select>
  </div>
</div>
