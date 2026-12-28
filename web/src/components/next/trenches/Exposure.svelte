<script lang="ts">
  // UX-1: how much of the front's recent work is missing, each group over its own snaps. Only confirmed absences are in
  // the number; questionable, doubtful and unresolved have their own lines. A switch per questionable man says what the
  // number would be without him: a scenario on this screen, never a report, a link or a projection.
  import type { TrGame, TrGroupKey } from "../../../lib/api";
  import { panelScenario } from "../../../lib/next/events";
  import { askable, bigPct, exposure, fieldNames, GROUP_WORDS } from "../../../lib/next/trenches";
  import { teamLabel } from "../../../lib/theme";
  import { gamesWords, ofWords, pct, pctWords, weekWords, type Scenario } from "../../../lib/trenches";

  let { d, scenario = $bindable() }: { d: TrGame; scenario: Scenario } = $props();
  const def = $derived(teamLabel(d.defense));
  const names = $derived(fieldNames(d.front.rotation));
  const on = $derived(Object.keys(scenario).length > 0);
  const and = (xs: string[]) => (xs.length < 2 ? (xs[0] ?? "") : `${xs.slice(0, -1).join(", ")} and ${xs[xs.length - 1]}`);
  function flick(id: string) {
    const { [id]: was, ...rest } = scenario;
    scenario = was ? rest : { ...rest, [id]: "out" };
    panelScenario("trenches", !was);
  }
  const span = $derived.by(() => {
    const g = [d.front.groups.interior, d.front.groups.edge].find((x) => x?.weeks.length);
    return g ? `, from ${gamesWords(g.games)} in ${weekWords(g.weeks)}` : "";
  });
  const OPEN = [
    { key: "questionable", label: "Questionable" },
    { key: "doubtful", label: "Doubtful" },
    { key: "unresolved", label: "Not confirmed" },
  ] as const;
</script>

{#snippet group(k: TrGroupKey)}
  {@const g = d.front.groups[k]}
  {@const w = exposure(d, k, scenario)}
  {@const asks = askable(d, k)}
  {@const sat = asks.filter((p) => scenario[p.gsis_id])}
  <div class="p-4" data-testid="exposure-{k}">
    <p class="nx-cap">{def} / {GROUP_WORDS[k]} defenders</p>
    {#if !w}
      <p class="mt-2 text-ink-2" data-testid="exposure-{k}-missing"><b class="text-ink">Unavailable.</b> {g?.reason ?? "These snaps are not known."}</p>
    {:else}
      <div aria-live="polite">
        <div class="mt-1.5 flex items-end justify-between gap-3">
          <h3 class="nx-h2">{sat.length ? `If ${and(sat.map((p) => names.get(p.gsis_id)!))} ${sat.length > 1 ? "sit" : "sits"}` : "Confirmed out"}</h3>
          <span class="nx-num text-4xl {sat.length ? 'text-warn' : w.now.out ? 'text-bad' : 'text-ink'}" data-testid="exposure-{k}-pct">{bigPct(w.now.out, w.now.den)}</span>
        </div>
        <span class="bar" aria-hidden="true">
          <i style="width:{pct(w.base.out, w.base.den)}%" class="out"></i><i style="width:{pct(w.now.out - w.base.out, w.base.den)}%" class="sat"></i><i style="width:{pct(w.now.questionable + w.now.doubtful + w.now.unresolved, w.base.den)}%" class="open"></i>
        </span>
        <p class="tabnum mt-1.5 text-xs text-ink-3" data-testid="exposure-{k}-of">{ofWords(w.now.out, w.now.den)} recent {k} snaps{#if g.games != null}, {g.games} team game{g.games === 1 ? "" : "s"}{/if}</p>
        {#if sat.length}
          <p class="mt-1.5 text-[13px]" data-testid="exposure-scenario"><b class="text-warn">Scenario, not a report.</b> Confirmed out is still {pctWords(w.base.out, w.base.den)}, {ofWords(w.base.out, w.base.den)}.</p>
        {/if}
      </div>
      {#each OPEN as o (o.key)}
        {#if w.now[o.key] > 0}
          <p class="tabnum mt-1.5 flex justify-between gap-3 text-[13px]" data-testid="exposure-{k}-{o.key}"><span class={o.key === "unresolved" ? "text-ink-2" : "text-warn"}>{o.label}, not counted above</span><span class="shrink-0"><b>{pctWords(w.now[o.key], w.now.den)}</b> <span class="text-ink-3">{ofWords(w.now[o.key], w.now.den)}</span></span></p>
        {/if}
      {/each}
      {#each asks as p (p.gsis_id)}
        <button type="button" role="switch" aria-checked={!!scenario[p.gsis_id]} class="switch" onclick={() => flick(p.gsis_id)} data-testid="scenario-switch" data-id={p.gsis_id}><i aria-hidden="true"></i><span>Assume {names.get(p.gsis_id)} sits <span class="tabnum text-ink-3">({p.snaps} snaps)</span></span></button>
      {/each}
    {/if}
  </div>
{/snippet}

<section class="nx-panel" aria-label={`${def} front: recent snaps now missing`} data-testid="exposure">
  {#if d.front.status === "missing"}
    <div class="p-4"><p class="nx-cap">{def} front</p><p class="mt-2 text-ink-2" data-testid="exposure-missing"><b class="text-ink">Unavailable.</b> {d.front.reason ?? "Snaps for this front are not known."}</p></div>
  {:else}
    {@render group("interior")}
    <div class="border-t border-line">{@render group("edge")}</div>
    <div class="flex items-center justify-between gap-3 border-t border-line px-4 py-2.5">
      <p class="text-xs text-ink-3">Snaps now missing{span}. It does not grade the defense or change a projection.</p>
      {#if on}<button type="button" class="nx-btn shrink-0" onclick={() => ((scenario = {}), panelScenario("trenches", false))} data-testid="scenario-reset">Reset</button>{/if}
    </div>
  {/if}
</section>

<style>
  .bar {
    display: flex;
    height: 10px;
    margin-top: 0.625rem;
    overflow: hidden;
    border-radius: 1px;
    background: #374653;
  }
  .out {
    background: var(--ll-bad);
  }
  .sat {
    background: var(--ll-warn);
  }
  .open {
    background: repeating-linear-gradient(135deg, var(--ll-warn) 0 2px, transparent 2px 6px);
  }
  .switch {
    display: flex;
    width: 100%;
    min-height: 44px;
    align-items: center;
    gap: 0.625rem;
    margin-top: 0.25rem;
    text-align: left;
    font-size: 0.8125rem;
  }
  .switch i {
    width: 36px;
    flex-shrink: 0;
    border-radius: 15px;
    padding: 3px;
    background: #4a5c6d;
  }
  .switch i::before {
    content: "";
    display: block;
    width: 15px;
    height: 15px;
    border-radius: 50%;
    background: #fff;
    transition: transform 0.15s;
  }
  .switch[aria-checked="true"] i {
    background: var(--ll-accent);
  }
  .switch[aria-checked="true"] i::before {
    background: #0b1319;
    transform: translateX(15px);
  }
  @media (prefers-reduced-motion: reduce) {
    .switch i::before {
      transition: none;
    }
  }
</style>
