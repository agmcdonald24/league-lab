<script lang="ts" module>
  /** The league select's last option: the sign-in / league picker screen. */
  export const OTHER = "__leagues";
</script>

<script lang="ts">
  // ISAF nav (PR 1): the league switcher — one compact two-line button at every width (the league's name, then its
  // format: "12 teams · superflex dynasty · full PPR …"). Open, it shows the whole context: the league (a select),
  // My team (a select: the pick is remembered per league on this device, as before), the selected team's full name and
  // manager, and the league's scoring and rules in full. Changing My team is said apart from looking at another
  // manager's roster (League → the standings → a team). The selects keep their ids and test ids (pick-league,
  // pick-team); the button keeps context-open.
  import type { LeagueRules, Roster } from "../../lib/api";
  import type { LeagueOption } from "../../lib/leagues";
  import { leagueLine } from "../../lib/leagues";

  let {
    leagues,
    league,
    rosters,
    team,
    rules = null,
    dynasty = false,
    leagueHref,
    onleague,
    onteam,
    onopen,
  }: {
    leagues: LeagueOption[];
    league: string | null;
    rosters: Roster[];
    team: number | null;
    rules?: LeagueRules | null;
    dynasty?: boolean;
    leagueHref: string; // the standings (another manager's roster is opened from there)
    onleague: (league: string) => boolean; // true: nothing left to choose here (its team is known), so the sheet closes
    onteam: (team: number | null) => void;
    onopen?: () => void; // the bar reads the league's rules for the open sheet
  } = $props();

  const sel = "ll-input min-w-0 w-full truncate py-2 pr-7 text-base font-semibold";
  let open = $state(false);
  let root = $state<HTMLDivElement | null>(null);
  let button = $state<HTMLButtonElement | null>(null);
  const opt = $derived(leagues.find((l) => l.league_id === league) ?? null);
  const leagueName = $derived(opt?.name ?? "League");
  const format = $derived(opt ? leagueLine(opt) : "");
  const mine = $derived(rosters.find((r) => r.roster_id === team) ?? null);
  const teamName = $derived(mine?.team_name ?? opt?.team_name ?? null);
  const formatLine = $derived(format || (dynasty ? "Dynasty" : ""));
  // the league's type: its rules when read, else its scoring line's word, else said as not known (never guessed)
  const kind = $derived.by(() => {
    const t = rules?.league_type ?? (dynasty ? "dynasty" : (/\b(redraft|keeper)\b/i.exec(opt?.scoring_label ?? "")?.[1] ?? null));
    return t ? t[0].toUpperCase() + t.slice(1).toLowerCase() : "Not known";
  });

  // pointerdown, not click: iOS Safari sends no click for a tap on plain page content, so the sheet stayed open
  function outside(e: PointerEvent) {
    if (open && root && !root.contains(e.target as Node)) open = false;
  }
  function onKey(e: KeyboardEvent) {
    if (e.key === "Escape" && open) {
      open = false;
      button?.focus();
    }
  }
</script>

<svelte:window onpointerdown={outside} onkeydown={onKey} />

<!-- under 768 px the sheet hangs from the bar's row (TopBar: relative), the screen's width, and scrolls away with it -->
<div class="flex min-w-0 flex-1 md:relative" bind:this={root} data-testid="picker">
  <button
    type="button"
    bind:this={button}
    class="flex min-h-11 w-full min-w-0 items-center justify-between gap-1 rounded-md border border-line-strong bg-page px-2.5 py-1 text-left hover:border-accent focus-visible:outline-3 focus-visible:outline-offset-2 focus-visible:outline-focus"
    aria-haspopup="dialog"
    aria-expanded={open}
    aria-controls="ll-context-sheet"
    aria-label="League and team: {leagueName}{teamName ? `, ${teamName}` : ''}"
    onclick={() => {
      open = !open;
      if (open) onopen?.();
    }}
    data-testid="context-open"
  >
    <span class="flex min-w-0 flex-col leading-tight">
      <span class="truncate text-sm font-bold" data-testid="context-league">{leagueName}</span>
      {#if formatLine}<span class="truncate text-xs text-ink-3" data-testid="context-format">{formatLine}</span>{/if}
    </span>
    <span class="shrink-0 text-xs text-ink-3" aria-hidden="true">▾</span>
  </button>
  <div
    id="ll-context-sheet"
    class="{open
      ? 'flex'
      : 'hidden'} absolute top-full right-2 left-2 z-40 max-h-[calc(100vh-8rem)] flex-col gap-3 overflow-y-auto rounded-lg border border-line bg-surface p-3 shadow-lg md:right-0 md:left-auto md:mt-1 md:w-[26rem]"
    role="dialog"
    aria-label="League and team"
    data-testid="context-sheet"
  >
    <div class="flex flex-col gap-1">
      <label class="ll-label" for="ll-league">League</label>
      <select id="ll-league" class={sel} value={league ?? ""} onchange={(e) => {
          if (onleague(e.currentTarget.value)) open = false;
        }} data-testid="pick-league">
        {#each leagues as l, ix (`${l.league_id}#${ix}`)}
          <option value={l.league_id}>{l.name}</option>
        {/each}
        <option value={OTHER}>Other leagues (Sleeper or MFL)…</option><!-- IE-0: both platforms -->
      </select>
    </div>
    <div class="flex flex-col gap-1">
      <label class="ll-label" for="ll-team">My team</label>
      <select
        id="ll-team"
        class={sel}
        value={team === null ? "" : String(team)}
        onchange={(e) => {
          onteam(e.currentTarget.value === "" ? null : Number(e.currentTarget.value));
          open = false;
        }}
        aria-describedby="ll-team-help"
        data-testid="pick-team"
      >
        <option value="">Pick your team</option>
        {#each rosters as r, ix (`${r.roster_id}#${ix}`)}
          <option value={String(r.roster_id)}>{r.team_name}{r.manager_name ? ` (${r.manager_name})` : ""}</option>
        {/each}
      </select>
      <p id="ll-team-help" class="text-xs text-ink-3">
        My team is remembered for this league on this device. To look at another manager's roster without changing it, open their team from
        <a class="ll-link" href={leagueHref} onclick={() => (open = false)} data-testid="context-other-rosters">League</a>.
      </p>
    </div>
    <dl class="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 border-t border-line pt-2 text-sm" data-testid="context-rules">
      {#if teamName}
        <dt class="text-ink-3">Team</dt>
        <dd class="min-w-0 font-semibold break-words" data-testid="context-team-full">{teamName}{mine?.manager_name ? ` · ${mine.manager_name}` : ""}</dd>
      {/if}
      <dt class="text-ink-3">League</dt>
      <dd class="min-w-0 break-words">{leagueName}</dd>
      {#if opt?.scoring_label}
        <dt class="text-ink-3">Rules</dt>
        <dd class="min-w-0 break-words" data-testid="context-scoring">{opt.scoring_label}</dd>
      {/if}
      {#if opt?.total_rosters}
        <dt class="text-ink-3">Teams</dt>
        <dd>{opt.total_rosters}</dd>
      {/if}
      <dt class="text-ink-3">Format</dt>
      <dd data-testid="context-type">{kind}</dd>
      {#if rules && rules.trade_deadline !== null && rules.platform !== "mfl"}
        <dt class="text-ink-3">Trades</dt>
        <dd>Deadline after Week {rules.trade_deadline}</dd>
      {/if}
    </dl>
  </div>
</div>
