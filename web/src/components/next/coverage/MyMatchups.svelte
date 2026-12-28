<script lang="ts">
  // UX-1: My players — the manager's backs and receivers this week, each a shortcut into the one view that is about him:
  // In the Trenches for a back, WR vs CB for a receiver. The roster is the Team page's own answer; the games and the
  // facts are the public ones, joined by gsis id, so a fact that is missing is simply not said.
  import { boardIdsPath, decisionPaths, trenchesPath, type BoardRow, type MatchupBoard, type Team, type TeamRosterRow, type TrSlate } from "../../../lib/api";
  import { CALL_LABEL, callOf, namedOf, noCallTag, rankWords } from "../../../lib/coverage";
  import { openPane } from "../../../lib/pane.svelte";
  import { surname } from "../../../lib/personName";
  import { kickoffWords } from "../../../lib/rbwatch";
  import { Remote } from "../../../lib/remote.svelte";
  import { teamLabel } from "../../../lib/theme";
  import { STATE_WORDS } from "../../../lib/trenches";
  import ErrorCard from "../../ErrorCard.svelte";
  import Face from "../Face.svelte";
  import Icon from "../Icon.svelte";
  import PanelLink from "../PanelLink.svelte";

  // eslint-disable-next-line no-useless-assignment -- the page's heading reads `week` (bind:week)
  let { league, team, onauth, week = $bindable(null) }: { league: string; team: number | null; onauth: () => void; week?: number | null } = $props();

  const roster = new Remote<Team>();
  $effect.pre(() => roster.load(team === null ? null : decisionPaths.team(league, team), onauth));
  const slate = new Remote<TrSlate>();
  $effect.pre(() => slate.load(trenchesPath(null), onauth));
  const players = $derived((roster.data?.roster ?? []).filter((p) => p.gsis_id && p.role !== "empty"));
  const wrIds = $derived(players.filter((p) => p.position === "WR").map((p) => p.gsis_id!));
  const board = new Remote<MatchupBoard>();
  $effect.pre(() => board.load(wrIds.length ? boardIdsPath(league, wrIds) : null, onauth));

  const now = $derived(roster.data?.week ?? slate.data?.week ?? null);
  $effect(() => {
    if (now !== null) week = now;
  });
  // the slate of another week (the roster can be a day ahead of it) says nothing about this one
  const games = $derived(slate.data && (now === null || slate.data.week === now) ? slate.data.games : []);
  const gameOf = (t: string | null) => games.find((g) => teamLabel(g.home) === teamLabel(t) || teamLabel(g.away) === teamLabel(t)) ?? null;

  const BENCH: Record<string, string> = { "IR slot": "IR", "taxi squad": "Taxi" };
  const starts = (p: TeamRosterRow) => (p.submitted != null ? p.submitted : p.role === "starter");
  const slotOf = (p: TeamRosterRow) => (starts(p) ? (p.submitted_slot ?? p.slot ?? "Starter").replace(/_/g, " ") : (BENCH[p.reason ?? ""] ?? "Bench"));

  function wrFact(r: BoardRow | undefined): string | null {
    if (!r) return null;
    const kind = callOf(r);
    const n = r.cb_detail?.n_ranked;
    const who = namedOf(r).map((c) => `${surname(c.name)} (${rankWords(c.rank, n)})`);
    if (kind === "likely") return `Likely ${who[0]}`;
    if (kind === "either") return `${who[0]} or ${who[1]}`;
    return kind === "none" ? `${CALL_LABEL.none}: ${noCallTag(r).toLowerCase()}` : CALL_LABEL.unclear;
  }
  const rows = $derived(
    players
      .filter((p) => p.position === "RB" || p.position === "FB" || p.position === "WR")
      .map((p) => {
        const g = gameOf(p.team);
        const home = g ? teamLabel(g.home) === teamLabel(p.team) : false;
        const wr = p.position === "WR";
        const t = slate.data?.rows.find((r) => r.game_id === g?.game_id && r.offense === (home ? g!.home : g!.away));
        const av = (p as { availability?: { sits?: boolean; status?: string | null } | null }).availability;
        const out = av?.sits ? (av.status ?? "Out") : null;
        return {
          p,
          g,
          wr,
          starts: starts(p),
          offense: g ? (home ? g.home : g.away) : null,
          bye: !!p.team && games.length > 0 && !g,
          game: g ? `${teamLabel(p.team)} ${home ? "vs" : "at"} ${teamLabel(home ? g.away : g.home)} · ${g.state ? STATE_WORDS[g.state] : kickoffWords(g.kickoff_at)}` : null,
          status: out ?? (p.report_status && p.report_status !== "Active" ? p.report_status : null),
          fact: !g ? null : wr ? wrFact(board.data?.rows.find((r) => r.gsis_id === p.gsis_id)) : (t?.fact?.words ?? null),
        };
      })
      .sort((a, b) => Number(b.starts) - Number(a.starts)),
  );
  const groups = $derived([
    { key: "rb", title: "Running backs", to: "In the Trenches", rows: rows.filter((r) => !r.wr) },
    { key: "wr", title: "Wide receivers", to: "WR vs CB", rows: rows.filter((r) => r.wr) },
  ]);
  const settled = $derived(!!slate.data || !!slate.error);
</script>

<div data-testid="my-matchups">
  {#if roster.failure && !roster.data}
    <ErrorCard failure={roster.failure} onretry={() => roster.retry()} />
  {:else if !roster.data || !settled}
    <div class="grid gap-4 md:grid-cols-2" role="status"><span class="sr-only">Loading your players…</span>{#each [0, 1] as i (i)}<div class="ll-skel h-80"></div>{/each}</div>
  {:else if !rows.length}
    <p class="ll-empty" data-testid="mine-empty">No running backs or wide receivers are on this roster.</p>
  {:else}
    {#if slate.error}<p class="nx-callout mb-3" role="alert">This week’s games did not load, so opponents are missing. <button type="button" class="ll-link min-h-11 font-bold" onclick={() => slate.retry()}>Try again</button></p>{/if}
    <div class="cols">
      {#each groups as g (g.key)}
        <section class="nx-panel" aria-labelledby="mine-{g.key}" data-testid="mine-{g.key}">
          <div class="flex items-baseline justify-between gap-3 px-3 py-3.5 sm:px-4"><h2 id="mine-{g.key}" class="nx-h2">{g.title}</h2><span class="nx-cap">{g.to}</span></div>
          {#if !g.rows.length}<p class="border-t border-line px-3 py-4 text-sm text-ink-2 sm:px-4">None on this roster.</p>{/if}
          <ul>
            {#each g.rows as r (r.p.gsis_id)}
              {#snippet face()}
                <Face url={r.p.headshot_url} name={r.p.player_name ?? ""} size={44} />
                <span class="min-w-0 flex-1">
                  <b class="block break-words">{r.p.player_name}</b>
                  <small class="mt-0.5 block text-xs leading-snug text-ink-3">{r.bye ? `${teamLabel(r.p.team)} · Bye this week` : (r.game ?? (r.p.team ? `${teamLabel(r.p.team)} · Game not known` : "No team"))}{#if r.status}&nbsp;· <b class="text-warn">{r.status}</b>{/if}</small>
                  {#if r.fact}<small class="mt-0.5 block text-xs leading-snug text-ink-2" data-testid="mine-fact">{r.fact}</small>{/if}
                </span>
                <span class="nx-cap shrink-0 {r.starts ? 'text-ink' : ''}">{slotOf(r.p)}</span>
              {/snippet}
              <li class="border-t border-line" data-testid="mine-row" data-gsis={r.p.gsis_id} data-bye={r.bye || undefined}>
                {#if r.g}
                  <PanelLink
                    id="mine:{r.p.gsis_id}"
                    panel={r.wr ? "coverage" : "trenches"}
                    target={r.wr ? { wr: r.p.gsis_id } : { offense: r.offense, game_id: r.g.game_id, week: slate.data?.week, back: r.p.gsis_id }}
                    {league}
                    {team}
                    source="mine"
                    class="nx-row flex min-h-16 items-center gap-3 px-3 py-2.5 focus-visible:-outline-offset-3 sm:px-4"
                    label="{r.p.player_name}: {g.to}, {r.game}"
                    testid="mine-link">{@render face()}<span class="text-accent"><Icon name="right" size={15} /></span></PanelLink
                  >
                {:else}
                  <button type="button" class="nx-row flex min-h-16 w-full items-center gap-3 px-3 py-2.5 text-left focus-visible:-outline-offset-3 sm:px-4" onclick={() => openPane(r.p.gsis_id!, { from: "list", context: { name: r.p.player_name } })} aria-label="{r.p.player_name}: open his card" data-testid="mine-card">{@render face()}<span class="w-[15px]"></span></button>
                {/if}
              </li>
            {/each}
          </ul>
        </section>
      {/each}
    </div>
  {/if}
</div>

<style>
  .cols {
    display: grid;
    gap: 12px;
    align-items: start;
  }
  @container nx (min-width: 44rem) {
    .cols {
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 16px;
    }
  }
</style>
