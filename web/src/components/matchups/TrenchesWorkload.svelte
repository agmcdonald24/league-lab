<script lang="ts">
  // ---- TR-1: how much of the front's recent work is missing: the group's snaps split by who is out, in question or
  // available, from the counts. Confirmed and not confirmed stay apart. The what-if moves only the questionable
  // interior players, on this page only. Missing work, never a grade of the run defense.
  import type { TrGame, TrGroupKey } from "../../lib/api";
  import { teamLabel } from "../../lib/theme";
  import { assume, availClass, gamesWords, ofWords, pctWords, questionableIn, weekWords, workloadOf, type Assumed, type Scenario, type Workload } from "../../lib/trenches";

  let { d, scenario = $bindable() }: { d: TrGame; scenario: Scenario } = $props();
  const def = $derived(teamLabel(d.defense));

  const PARTS = [
    { key: "out", label: "Out", bar: "bg-bad", text: "text-bad" },
    { key: "doubtful", label: "Doubtful", bar: "bg-warn", text: "text-warn" },
    { key: "questionable", label: "Questionable", bar: "bg-warn opacity-70", text: "text-warn" },
    { key: "unresolved", label: "Not confirmed", bar: "bg-ink-3", text: "text-ink-2" },
    { key: "available", label: "Available", bar: "bg-line-strong opacity-50", text: "text-ink-2" },
  ] as const;
  const shown = (w: Workload) => PARTS.filter((p) => w[p.key] > 0 || p.key === "out");

  const asks = $derived(d.state ? [] : questionableIn(d.front.rotation, "interior")); // once it kicked off there is nothing to ask
  const OPTIONS: { key: Assumed | ""; label: string }[] = [
    { key: "", label: "As reported" },
    { key: "active", label: "Active" },
    { key: "out", label: "Out" },
  ];
  function set(ids: string[], a: Assumed | "") {
    const next = { ...scenario };
    for (const id of ids) {
      if (a) next[id] = a;
      else delete next[id];
    }
    scenario = next;
  }
  const groupValue = $derived.by(() => {
    const v = new Set(asks.map((p) => scenario[p.gsis_id] ?? ""));
    return v.size === 1 ? [...v][0] : null;
  });
  const players = (k: TrGroupKey) => d.front.rotation.filter((p) => p.group === k);
</script>

{#snippet choice(label: string, value: string | null, onset: (a: Assumed | "") => void, testid: string)}
  <div class="flex flex-wrap items-center justify-between gap-x-3 gap-y-1.5" role="group" aria-label={`What if: ${label}`} data-testid={testid}>
    <span class="min-w-0 text-sm font-semibold">{label}</span>
    <span class="flex gap-1.5">
      {#each OPTIONS as o (o.key)}<button type="button" class="ll-control px-2.5 text-xs" aria-pressed={value === o.key} onclick={() => onset(o.key)}>{o.label}</button>{/each}
    </span>
  </div>
{/snippet}

{#snippet group(k: TrGroupKey)}
  {@const g = d.front.groups[k]}
  {@const base = workloadOf(g)}
  {@const w = base && k === "interior" ? assume(base, d.front.rotation, scenario) : base}
  {@const name = k === "interior" ? "Interior" : "Edge"}
  <div class="space-y-2" data-testid={`trenches-group-${k}`}>
    <div class="flex items-baseline justify-between gap-2">
      <h5 class="font-semibold">{name}</h5>
      {#if w}<span class="text-xs text-ink-3">{gamesWords(g.games)}{g.weeks.length ? `, ${weekWords(g.weeks)}` : ""}</span>{/if}
    </div>
    {#if !w}
      <p class="rounded-md border border-dashed border-line-strong p-3 text-sm text-ink-2" data-testid={`trenches-group-${k}-missing`}>{g?.reason ?? "Unavailable: these snaps are not known."}</p>
    {:else}
      <div class="flex h-3 gap-px overflow-hidden rounded-full bg-sunken" aria-hidden="true">
        {#each PARTS as p (p.key)}{#if w[p.key] > 0}<span class="{p.bar} h-full" style="flex:{w[p.key]} 1 0%"></span>{/if}{/each}
      </div>
      <dl class="flex flex-wrap gap-x-5 gap-y-1.5">
        {#each shown(w) as p (p.key)}
          <div data-testid={`trenches-${k}-${p.key}`}>
            <dt class="text-xs text-ink-3">{p.label}</dt>
            <dd class="tabnum font-bold {w[p.key] > 0 ? p.text : 'text-ink'}">{pctWords(w[p.key], w.den)} <span class="text-xs font-normal text-ink-3">{ofWords(w[p.key], w.den)}</span></dd>
          </div>
        {/each}
      </dl>
      {#if players(k).length}
        <details class="text-sm">
          <summary class="flex min-h-11 items-center gap-2 font-semibold text-accent">Full {name.toLowerCase()} rotation ({players(k).length}) <span class="chev" aria-hidden="true">›</span></summary>
          <ul class="divide-y divide-line" data-testid={`trenches-rotation-${k}`}>
            {#each players(k) as p (p.gsis_id)}
              <li class="flex items-baseline justify-between gap-3 py-2">
                <span class="min-w-0"><span class="font-semibold">{p.player_name}</span>{#if p.listed}<span class="text-ink-3">{` ${p.listed}`}</span>{/if}<span class="block text-xs {availClass(p.availability)}">{p.availability.words}</span></span>
                <span class="tabnum shrink-0 text-right">{pctWords(p.snaps, p.group_snaps)}<span class="block text-xs text-ink-3">{ofWords(p.snaps, p.group_snaps)}</span></span>
              </li>
            {/each}
          </ul>
        </details>
      {/if}
    {/if}
  </div>
{/snippet}

<section class="space-y-4 rounded-lg border border-line bg-surface p-3 wide:p-4" style="box-shadow:var(--ll-shadow)" aria-labelledby="trenches-work-h" data-testid="trenches-workload">
  <div>
    <h4 id="trenches-work-h" class="text-lg font-bold">{def} front: whose snaps are missing</h4>
    <p class="text-sm leading-snug text-ink-2">Share of each group's recent snaps by this week's status. It measures missing work. The effect on the run defense is not known.</p>
  </div>
  {#if d.front.status === "missing"}
    <p class="ll-empty text-sm" data-testid="trenches-workload-missing">{d.front.reason ?? "Snaps for this front are not available."}</p>
  {:else}
    {@render group("interior")}
    {#if asks.length && workloadOf(d.front.groups.interior)}
      <div class="space-y-2.5 rounded-md border border-dashed border-line-strong p-3" data-testid="trenches-whatif">
        <p class="text-sm"><strong>What if?</strong> <span class="text-ink-2">Try the questionable players. This stays on your screen and is not in a shared link.</span></p>
        {#if asks.length > 1}{@render choice(asks.length === 2 ? "Both questionable" : `All ${asks.length} questionable`, groupValue, (a) => set(asks.map((p) => p.gsis_id), a), "trenches-whatif-all")}{/if}
        {#each asks as p (p.gsis_id)}{@render choice(p.player_name, scenario[p.gsis_id] ?? "", (a) => set([p.gsis_id], a), "trenches-whatif-one")}{/each}
      </div>
    {/if}
    <div class="border-t border-line pt-4">{@render group("edge")}</div>
    {#if d.front.coverage?.words}<p class="text-xs text-ink-3">{d.front.coverage.words}</p>{/if}
  {/if}
</section>
