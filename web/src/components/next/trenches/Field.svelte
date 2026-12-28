<script lang="ts">
  // UX-1: who blocks and who defends, by face: the front in its two groups, the line of scrimmage, the projected five from
  // left tackle to right tackle, the back. Groups are where a man is listed, never whom he blocks; four defenders stay
  // four; a line whose spots are not certain is a loose group of last game's snap leaders. A tap says more about him.
  import type { TrBack, TrGame, TrGroupKey } from "../../../lib/api";
  import { backFraction, fieldNames, GROUP_WORDS, lineRow, markOf, type Mark } from "../../../lib/next/trenches";
  import { teamLabel } from "../../../lib/theme";
  import type { Scenario } from "../../../lib/trenches";
  import Face from "../Face.svelte";

  let { d, back, scenario, onman }: { d: TrGame; back: TrBack | null; scenario: Scenario; onman: (id: string, el: HTMLElement) => void } = $props();

  const def = $derived(teamLabel(d.defense));
  const off = $derived(teamLabel(d.offense));
  const front = $derived((["interior", "edge"] as TrGroupKey[]).map((k) => ({ k, men: d.front.spots.filter((s) => s.group === k) })).filter((g) => g.men.length));
  const n = $derived(d.front.spots.length);
  const line = $derived(lineRow(d));
  const names = $derived(fieldNames([...d.front.spots, ...line.men]));
  const LINE_WORDS = { projected: "projected line", leaders: "recent snap leaders", names: "projected linemen, spots not certain", none: "" } as const;
</script>

{#snippet man(p: { gsis_id: string; player_name: string; headshot_url: string | null }, pos: string | null, said: string, m: Mark | null, ring: "sky" | "line")}
  <button type="button" class="man" onclick={(e) => onman(p.gsis_id, e.currentTarget)} aria-label={`${p.player_name}, ${said}${m ? `, ${m.words}` : ""}`} aria-haspopup="dialog" data-testid="field-man" data-id={p.gsis_id} data-mark={m?.text}>
    <span class="face"><Face url={p.headshot_url} name={p.player_name} size={60} fluid tone={m?.tone ?? ring} mark={m?.text} eager /></span>
    <b class:out={m?.text === "OUT"}>{names.get(p.gsis_id)}</b>
    {#if pos}<small>{pos}</small>{/if}
  </button>
{/snippet}

<div class="pitch" data-testid="field">
  {#if front.length}
    <div class="flex justify-center" style="--n:{Math.max(5, n)}" data-testid="field-front" data-count={n}>
      {#each front as g (g.k)}
        <div role="group" aria-label={`${def} ${g.k} defenders`} style="width:calc(100% / var(--n) * {g.men.length})" class="min-w-0">
          <p class="nx-cap cap"><span>{g.k === front[0].k ? `${def} ` : ""}{GROUP_WORDS[g.k]}</span></p>
          <div class="row">
            {#each g.men as p (p.gsis_id)}{@render man(p, p.listed ?? (g.k === "edge" ? "EDGE" : "INT"), `${def} ${g.k}${p.listed ? `, listed ${p.listed}` : ""}`, markOf(p.availability, null, scenario[p.gsis_id] ?? null), "sky")}{/each}
          </div>
        </div>
      {/each}
    </div>
  {:else}
    <p class="none" data-testid="field-front-missing">{d.front.reason ?? `${def}'s front is not available for this game.`}</p>
  {/if}

  <p class="scrim">LINE OF SCRIMMAGE</p>

  {#if line.men.length}
    <div role="group" aria-label={`${off} ${LINE_WORDS[line.kind]}`} data-testid="field-line" data-kind={line.kind} class={line.kind === "projected" ? "" : "loose"}>
      {#if line.kind !== "projected"}<p class="nx-cap cap"><span>{line.kind === "leaders" ? "Recent snap leaders" : "Projected linemen, spots not certain"}</span></p>{/if}
      <div class="row">
        {#each line.men as p (p.gsis_id)}{@render man(p, p.slot, p.slot ? `projected at ${p.slot}` : `${off} offensive line, spot not certain`, markOf(p.availability, p.change), "line")}{/each}
      </div>
    </div>
    {#if line.kind !== "projected" && d.line.reason}<p class="mt-2 text-center text-xs text-[#c1d7d0]">{d.line.reason}</p>{/if}
  {:else}
    <p class="none" data-testid="field-line-missing">{d.line.reason ?? `${off}'s line is not available for this game.`}</p>
  {/if}

  {#if back}
    {@const m = markOf(back.availability)}
    <button type="button" class="back" onclick={(e) => onman(back.gsis_id, e.currentTarget)} aria-label={`${back.player_name}, running back, ${backFraction(back)}${m ? `, ${m.words}` : ""}`} aria-haspopup="dialog" data-testid="field-back" data-id={back.gsis_id}>
      <Face url={back.headshot_url} name={back.player_name} size={44} tone={m && m.tone !== "line" ? m.tone : "lime"} mark={m?.text} eager />
      <span class="min-w-0"><b class="block truncate text-sm">{back.player_name}</b><small>RB · {backFraction(back)}</small></span>
    </button>
  {:else}
    <p class="none">No back has a carry or a snap in the games covered.</p>
  {/if}
</div>

<style>
  .pitch {
    position: relative;
    isolation: isolate;
    background: var(--nx-field);
    padding: 0.75rem 0.75rem 0.625rem;
    color: #f3f6f9;
  }
  /* the hash marks */
  .pitch::before,
  .pitch::after {
    content: "";
    position: absolute;
    inset-block: 0;
    left: 2px;
    z-index: -1;
    width: 7px;
    background: repeating-linear-gradient(0deg, #fff3 0, #fff3 2px, transparent 2px, transparent 18px);
  }
  .pitch::after {
    left: auto;
    right: 2px;
  }
  .cap {
    display: flex;
    align-items: center;
    gap: 0.5rem;
    margin: 0 0.25rem 0.625rem;
    font-size: 0.75rem;
    color: #c1d7d0;
    white-space: nowrap;
  }
  .cap::before,
  .cap::after {
    content: "";
    flex: 1;
    min-width: 0;
    border-top: 1px solid #ffffff38;
  }
  .row {
    display: flex;
    justify-content: center;
  }
  .man {
    display: flex;
    flex: 1 1 0;
    min-width: 0;
    max-width: 8rem;
    flex-direction: column;
    align-items: center;
    padding: 0.25rem 0 0.375rem;
    text-align: center;
    border-radius: 6px;
  }
  .man:hover,
  .back:hover {
    background: #ffffff12;
  }
  .face {
    width: clamp(2.375rem, 11.6cqw, 3.75rem);
  }
  .man b {
    margin-top: 0.375rem;
    max-width: 100%;
    font: 700 clamp(0.75rem, 3.4cqw, 0.9375rem) / 1.1 var(--nx-cond);
    letter-spacing: 0.005em;
    overflow-wrap: anywhere;
  }
  .man b.out {
    text-decoration: line-through;
    text-decoration-color: var(--ll-bad);
  }
  small {
    margin-top: 0.125rem;
    font-size: 0.6875rem;
    line-height: 1.2;
    color: #bbd2cc;
  }
  .scrim {
    display: flex;
    align-items: center;
    gap: 0.625rem;
    margin: 0.375rem 0;
    font-size: 0.625rem;
    font-weight: 700;
    letter-spacing: 0.12em;
    color: #a6c5ba;
  }
  .scrim::before,
  .scrim::after {
    content: "";
    flex: 1;
    border-top: 2px dashed #ffffff44;
  }
  .loose {
    border: 1px dashed #ffffff55;
    border-radius: 8px;
    padding: 0.5rem 0.25rem 0.125rem;
  }
  .none {
    margin: 0.5rem 0.25rem;
    border: 1px dashed #ffffff55;
    border-radius: 8px;
    padding: 0.75rem;
    text-align: center;
    font-size: 0.8125rem;
    color: #d6e4df;
  }
  .back {
    display: flex;
    align-items: center;
    gap: 0.625rem;
    margin: 0.25rem auto 0;
    max-width: 100%;
    min-height: 52px;
    padding: 0.25rem 0.625rem;
    border-radius: 6px;
    text-align: left;
  }
</style>
