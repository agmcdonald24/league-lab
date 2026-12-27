<script lang="ts">
  // ---- TR-1: one offense in one game: the takeaway first, then the field, the front's workload, the backs, the line
  // game by game, the run game, the sources. The what-if lives here and nowhere else: this component is keyed by game
  // and offense, so leaving the matchup drops it, and it never reaches the URL.
  import { trenchesGamePath, type TrGame, type TrReport, type TrRosterSlot, type TrSlateRow } from "../../lib/api";
  import { kickoffWords } from "../../lib/rbwatch";
  import { Remote } from "../../lib/remote.svelte";
  import { teamLabel } from "../../lib/theme";
  import { reportMissing, stamp, STATE_WORDS, TONE_CLASS, type Scenario } from "../../lib/trenches";
  import Expander from "../Expander.svelte";
  import TrenchesBacks from "./TrenchesBacks.svelte";
  import TrenchesField from "./TrenchesField.svelte";
  import TrenchesHistory from "./TrenchesHistory.svelte";
  import TrenchesRun from "./TrenchesRun.svelte";
  import TrenchesWorkload from "./TrenchesWorkload.svelte";

  let {
    row,
    mine,
    onauth,
    slateSnapshot,
    onflip,
    canFlip,
    onstale,
  }: {
    row: TrSlateRow;
    mine: ReadonlyMap<string, TrRosterSlot>;
    onauth: () => void;
    slateSnapshot: string | null;
    onflip: () => void;
    canFlip: boolean;
    onstale: () => void;
  } = $props();

  const g = new Remote<TrGame>();
  $effect.pre(() => g.load(trenchesGamePath(row.game_id, row.offense), onauth, true));
  const d = $derived(g.data);
  const off = $derived(teamLabel(row.offense));
  const def = $derived(teamLabel(row.defense));
  let scenario = $state<Scenario>({});
  const whatIf = $derived(Object.keys(scenario).length > 0);
  const newer = $derived(!!d?.snapshot_id && !!slateSnapshot && d.snapshot_id !== slateSnapshot);

  const BASIS = { live: null, pregame_snapshot: "As it stood before kickoff", retrospective: "Rebuilt after the game" } as const;
  const reports = $derived<{ team: string | null; r: TrReport | null }[]>(d ? [{ team: off, r: d.reports.offense }, { team: def, r: d.reports.defense }] : []);
</script>

<article class="space-y-3" data-testid="trenches-game" data-offense={row.offense} data-game={row.game_id} aria-labelledby="trenches-game-h">
  <div class="overflow-hidden rounded-lg border border-line bg-surface" style="box-shadow:var(--ll-shadow)">
    <div class="space-y-3 p-3 wide:p-4">
      <div class="flex items-start justify-between gap-3">
        <div class="min-w-0">
          <p class="text-xs font-semibold text-ink-3">{row.state ? STATE_WORDS[row.state] + " · " : ""}{kickoffWords(row.kickoff_at) || "Kickoff not set"}</p>
          <h3 id="trenches-game-h" class="text-xl leading-tight font-bold tracking-tight" data-testid="trenches-title">{off} run game <span class="font-normal text-ink-2">{row.is_home ? "vs" : "at"} {def}</span></h3>
        </div>
        {#if canFlip}
          <button type="button" class="ll-control shrink-0 px-3 text-sm" onclick={onflip} aria-label={`Flip to the ${def} run game`} data-testid="trenches-flip"><span aria-hidden="true">⇄</span> {def} <span class="hidden sm:inline">run game</span></button>
        {/if}
      </div>

      {#if d}
        <div class="space-y-1.5 border-l-3 border-accent pl-3 text-base leading-snug" data-testid="trenches-takeaway">
          {#each d.takeaway as t, i (i)}<p data-tone={t.tone} class={t.tone === "out" || t.tone === "q" ? `font-semibold ${TONE_CLASS[t.tone]}` : t.tone === "unknown" ? "text-ink-2" : "text-ink"}>{t.words}</p>{:else}<p class="text-ink-2">There is not enough data for a summary of this matchup.</p>{/each}
        </div>
        <div class="space-y-1 text-xs leading-snug text-ink-3" data-testid="trenches-status">
          {#each reports as x (x.team)}
            <p class={reportMissing(x.r) ? "font-semibold text-warn" : ""} data-report={x.r?.status ?? "none"}>{x.team} report: {x.r?.words ?? "not available"}{#if x.r?.fetched_at}&nbsp;<span class="font-normal text-ink-3">(read {stamp(x.r.fetched_at)})</span>{/if}</p>
          {/each}
          <p>{#if BASIS[d.basis]}<strong class="text-ink-2" data-testid="trenches-basis">{BASIS[d.basis]}{d.basis === "pregame_snapshot" && d.saved_at ? `, saved ${stamp(d.saved_at)}` : ""}.</strong>&nbsp;{/if}{#if d.basis_words}{d.basis_words}&nbsp;{/if}{#if d.updated_at}Updated {stamp(d.updated_at)}.{/if}</p>
          {#if newer}<p data-testid="trenches-newer">This matchup and the list were read at different times. <button type="button" class="min-h-11 font-semibold text-accent underline underline-offset-2" onclick={() => (onstale(), g.retry())}>Refresh both</button></p>{/if}
        </div>
      {/if}
    </div>

    {#if d}
      <TrenchesField {d} {scenario} />
    {/if}
  </div>

  {#if g.error && !d}
    <div class="ll-error space-y-3" role="alert" data-testid="trenches-game-error">
      <p>{g.error}</p>
      <button type="button" class="ll-control" onclick={() => g.retry()} data-testid="trenches-game-retry">Try again</button>
    </div>
  {:else if !d}
    <div class="space-y-3" role="status" data-testid="trenches-game-loading">
      <span class="sr-only">Loading {off} against {def}…</span>
      <div class="ll-skel h-20"></div>
      <div class="ll-skel h-64"></div>
      <div class="ll-skel h-40"></div>
    </div>
  {:else}
    {#if whatIf}
      <div class="ll-warning flex flex-wrap items-center justify-between gap-x-4 gap-y-2 text-sm" role="status" data-testid="trenches-scenario">
        <span><strong>What-if, not a report.</strong> Only the interior workload and the marks on the field change, on this page only.</span>
        <button type="button" class="ll-control px-3 text-sm" onclick={() => (scenario = {})} data-testid="trenches-scenario-clear">Back to the report</button>
      </div>
    {/if}
    <div class="grid grid-cols-1 gap-3 min-[1280px]:grid-cols-2 min-[1280px]:items-start">
      <TrenchesWorkload {d} bind:scenario />
      <div class="space-y-3">
        <TrenchesBacks {d} {mine} />
        <TrenchesRun {d} />
      </div>
    </div>
    <TrenchesHistory {d} changes={row.changes} />
    <Expander title="Definitions and sources" caption={`Method ${d.method}`} testid="trenches-sources">
      <div class="space-y-4 text-sm leading-snug">
        {#if d.definitions.length}
          <dl class="space-y-2">
            {#each d.definitions as x (x.term)}<div><dt class="font-semibold text-ink">{x.term}</dt><dd class="text-ink-2">{x.words}</dd></div>{/each}
          </dl>
        {/if}
        <ul class="space-y-2 border-t border-line pt-3">
          {#each d.sources as s (s.key)}
            <li>
              <span class="font-semibold text-ink">{s.label}</span>{#if s.provider}<span class="text-ink-2">{` · ${s.provider}`}</span>{/if}
              <span class={s.stale ? "font-semibold text-warn" : "text-ink-3"}>{s.fetched_at ? ` · read ${stamp(s.fetched_at)}` : " · not read yet"}{s.stale ? " · out of date" : ""}</span>
              {#if s.note}<span class="block text-ink-3">{s.note}</span>{/if}
            </li>
          {/each}
        </ul>
        <p class="text-ink-3">Research only. Nothing here changes a projection, a start or sit call, or a rank.</p>
      </div>
    </Expander>
  {/if}
</article>
