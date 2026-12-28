<script lang="ts">
  // MX-3: two things about a receiver's matchup that the play-by-play can show without saying who covers whom: how this
  // defense has done against deep throws (team numbers, beside the league), and the receiver's own targets on which a
  // defender was credited with a breakup or an interception. One request of its own, asked when this is near the screen.
  import { coverageEvidencePath, type CoverageEvidence, type PxDeepNumbers } from "../../../lib/api";
  import { count, DASH, dec1, ofCount, pct1, QUIET, signed1, throughWords, usable } from "../../../lib/playEvidence";
  import { surname } from "../../../lib/personName";
  import { Remote } from "../../../lib/remote.svelte";
  import { whenSeen } from "../../../lib/seen";
  import { teamLabel } from "../../../lib/theme";
  import { gamesWords, weekWords } from "../../../lib/trenches";
  import PlayLog from "../PlayLog.svelte";
  import Limit from "./Limit.svelte";

  let { receiver, name, defense, season = null, week = null, onauth }: { receiver: string; name: string | null; defense: string; season?: number | null; week?: number | null; onauth: () => void } = $props();
  let seen = $state(false);
  const ev = new Remote<CoverageEvidence>();
  $effect.pre(() => ev.load(seen ? coverageEvidencePath({ season, week, defense, receiver }) : null, onauth, true));
  // an answer kept on screen while the next receiver's loads is never shown as his
  const d = $derived(ev.data && ev.data.defense === defense ? ev.data : null);
  const def = $derived(teamLabel(defense) ?? defense);
  const deep = $derived(usable(d?.deep));
  const rec = $derived(d?.receiver && d.receiver.gsis_id === receiver ? usable(d.receiver) : null);
  const who = $derived(surname(name ?? "") || "this receiver");
  const through = $derived(d ? throughWords(d.through, d.charted_through) : []);

  type Row = { key: string; label: string; gloss?: string; big: (x: PxDeepNumbers) => string; small: (x: PxDeepNumbers, games: number | null) => string };
  const ROWS: Row[] = [
    { key: "rate", label: "Thrown deep", big: (x) => pct1(x.deep_rate_pct), small: (x) => (x.deep_targets == null ? "" : `${ofCount(x.deep_targets, x.air_known)} targets`) },
    { key: "caught", label: "Deep throws caught", big: (x) => pct1(x.deep_completion_pct), small: (x) => ofCount(x.deep_completions, x.deep_targets) },
    { key: "cpoe", label: "Completion over expected", gloss: "Percentage points above or below how often throws like these are usually caught", big: (x) => signed1(x.deep_cpoe), small: (x) => (x.deep_cpoe_n == null ? "" : `${count(x.deep_cpoe_n)} throws`) },
    { key: "explosive", label: "Catches of 20+ yards a game", big: (x) => dec1(x.explosive_per_game), small: (x, g) => (x.explosive_completions == null ? "" : `${count(x.explosive_completions)}${g != null ? ` in ${gamesWords(g)}` : " in all"}`) },
  ]; // prettier-ignore
  const rows = $derived(deep ? ROWS.filter((r) => r.key !== "cpoe" || deep.deep_cpoe != null || deep.league?.deep_cpoe != null) : []);
</script>

<div class="grid min-w-0 gap-3 @min-[44rem]/nx:gap-4" {@attach whenSeen(() => (seen = true))} data-testid="receiver-evidence" data-ready={d ? "yes" : ev.error ? "failed" : "no"}>
  {#if d}
    {#if d.notice}<p class="nx-callout" role="status" data-testid="px-notice">{d.notice}</p>{/if}
    <section class="nx-panel p-3 sm:p-4" aria-labelledby="px-deep-h" data-testid="px-deep" data-status={deep?.status ?? "missing"}>
      <h2 id="px-deep-h" class="nx-h2">Deep ball against this defense</h2>
      {#if deep}
        <p class="mt-1 text-xs text-ink-3">Every pass thrown at {def}, whoever the receiver: {[gamesWords(deep.games), weekWords(deep.weeks)].filter(Boolean).join(", ")}.{through.length ? ` ${through.join(". ")}.` : ""}</p>
        {#if deep.words}<p class="mt-2 text-[13px] leading-snug" data-testid="px-words">{deep.words}</p>{/if}
        <table class="mt-2 w-full table-fixed" data-testid="px-deep-table">
          <thead>
            <tr class="text-xs text-ink-3"><th scope="col" class="w-[44%] py-1.5 text-left font-bold"><span class="sr-only">Number</span></th><th scope="col" class="py-1.5 pl-2 text-right font-bold">vs {def}</th><th scope="col" class="py-1.5 pl-2 text-right font-bold">League</th></tr>
          </thead>
          <tbody class="tabnum">
            {#each rows as r (r.key)}
              <tr class="border-t border-line align-top" data-testid="px-deep-{r.key}">
                <th scope="row" class="py-2.5 text-left text-[13px] font-bold">{r.label}{#if r.gloss}<small class="mt-0.5 block text-[11px] leading-snug font-normal text-ink-3">{r.gloss}</small>{/if}</th>
                <td class="py-2 pl-2 text-right"><span class="nx-num text-xl">{r.big(deep)}</span><span class="mt-0.5 block text-[11px] text-ink-3">{r.small(deep, deep.games)}</span></td>
                <td class="py-2 pl-2 text-right">{#if deep.league}<span class="nx-num text-xl text-ink-2">{r.big(deep.league)}</span><span class="mt-0.5 block text-[11px] text-ink-3">{r.small(deep.league, null)}</span>{:else}<span class="text-ink-3">{DASH}</span>{/if}</td>
              </tr>
            {/each}
          </tbody>
        </table>
        {#if deep.by_direction?.length}
          <table class="mt-3 w-full text-[13px]" data-testid="px-deep-directions">
            <thead>
              <tr class="text-xs text-ink-3"><th scope="col" class="py-1.5 text-left font-bold">Where it went</th><th scope="col" class="py-1.5 pl-2 text-right font-bold">Deep throws</th><th scope="col" class="py-1.5 pl-2 text-right font-bold">Caught</th><th scope="col" class="py-1.5 pl-2 text-right font-bold">20+ yd catches</th></tr>
            </thead>
            <tbody class="tabnum">
              {#each deep.by_direction as x (x.key)}
                <tr class="border-t border-line"><th scope="row" class="py-1.5 text-left font-normal">{x.label}</th><td class="py-1.5 pl-2 text-right">{count(x.deep_targets)}</td><td class="py-1.5 pl-2 text-right">{count(x.deep_completions)}</td><td class="py-1.5 pl-2 text-right">{count(x.explosive_completions)}</td></tr>
              {/each}
            </tbody>
          </table>
          <p class="mt-1 text-xs text-ink-3">Left and right are the offense’s. The last column counts every catch of 20 or more yards, however far the ball was thrown.</p>
        {/if}
        <Limit sent={deep.limit} kind="deep" />
      {:else}
        <p class="mt-2 text-ink-2" data-testid="px-quiet">{QUIET}</p>
      {/if}
    </section>

    <section class="nx-panel p-3 sm:p-4" aria-labelledby="px-hand-h" data-testid="px-disrupted" data-status={rec?.status ?? "missing"}>
      <h2 id="px-hand-h" class="nx-h2">Targets a defender got a hand on</h2>
      {#if rec}
        <p class="mt-2 text-[13px] leading-snug" data-testid="px-disrupted-count"><b class="nx-num text-xl">{ofCount(rec.disrupted, rec.targets)}</b> targets to {who} this season{d.week != null ? ` before week ${d.week}` : ""} had a defender credited with a breakup or an interception.</p>
        <PlayLog events={rec.events} about="offense" mark={`Against ${def}`} empty="No target of his has a credited defender in these games." testid="px-disrupted-log" />
        <Limit sent={rec.limit} kind="disrupted" />
      {:else}
        <p class="mt-2 text-ink-2" data-testid="px-quiet">{QUIET}</p>
      {/if}
    </section>

    {#if d.definitions?.length || d.sources?.length}
      <details class="nx-panel px-3 sm:px-4" data-testid="px-about">
        <summary class="flex min-h-12 items-center gap-2 text-sm font-bold"><span class="chev" aria-hidden="true">›</span>What these numbers mean, and where they come from</summary>
        <dl class="space-y-2.5 pb-3 text-[13px] leading-snug">
          {#each d.definitions ?? [] as x (x.term)}<div><dt class="font-bold">{x.term}</dt><dd class="text-ink-2">{x.words}</dd></div>{/each}
        </dl>
        <ul class="space-y-2 border-t border-line py-3 text-[13px] leading-snug">
          {#each d.sources ?? [] as s (s.key)}<li><b>{s.label}</b>{#if s.provider}<span class="text-ink-2">{`, ${s.provider}`}</span>{/if}{#if s.note}<span class="block text-xs text-ink-3">{s.note}</span>{/if}</li>{/each}
        </ul>
        <p class="border-t border-line py-3 text-xs text-ink-3">Research only: nothing here changes a projection, a start or sit call, or a rank.</p>
      </details>
    {/if}
  {:else if ev.error}
    <section class="nx-panel p-3 sm:p-4" aria-labelledby="px-deep-none-h" data-testid="px-unavailable">
      <h2 id="px-deep-none-h" class="nx-h2">Deep ball against this defense</h2>
      <p class="mt-2 text-ink-2" data-testid="px-quiet">{QUIET}</p>
    </section>
  {:else}
    <div class="nx-panel" role="status" data-testid="px-loading"><span class="sr-only">Loading the deep ball and the disrupted targets…</span><div class="ll-skel h-24 rounded-none"></div></div>
  {/if}
</div>
