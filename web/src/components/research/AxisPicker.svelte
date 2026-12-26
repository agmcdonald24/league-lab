<script lang="ts">
  // One axis of the scatterplot: a button with the stat's name that opens a searchable list, grouped, each stat with
  // its definition one tap away. A modal <dialog>: Escape closes it, focus stays inside and goes back to the button.
  import { norm, type Metric } from "../../lib/compareResearch";
  import { AXIS_GROUPS, axisGroup, type Missing } from "../../lib/scatter";

  let { axis, value, axes, missing, past, onpick, onpast }: { axis: "X" | "Y"; value: string; axes: Map<string, Metric>; missing: Missing[]; past: number; onpick: (key: string) => void; onpast: (key: string) => void } = $props(); // prettier-ignore
  let open = $state(false);
  let query = $state("");
  const title = $derived(axis === "X" ? "Horizontal (X)" : "Vertical (Y)");
  const groups = $derived.by(() => {
    const q = norm(query);
    const all = [...axes.values()].filter((c) => !q || norm(`${c.label} ${c.short} ${axisGroup(c)}`).includes(q));
    return AXIS_GROUPS.map((name) => ({ name, items: all.filter((c) => axisGroup(c) === name) })).filter((g) => g.items.length);
  });
  const gone = $derived(missing.filter((c) => !norm(query) || norm(c.label).includes(norm(query))));
  // close() first, state after (onclose): a dialog removed while open does not give the focus back to its button
  let box = $state<HTMLDialogElement>();
  const show = (el: HTMLDialogElement) => {
    query = "";
    el.showModal();
    return () => el.open && el.close();
  };
</script>

<div class="min-w-0">
  <span class="text-sm font-semibold text-ink-2" id={`ll-axis-${axis}`}>{title}</span>
  <button
    type="button"
    class="ll-input mt-1 flex min-h-11 w-full items-center gap-2 text-left"
    aria-haspopup="dialog"
    aria-labelledby={`ll-axis-${axis} ll-axis-${axis}-v`}
    onclick={() => (open = true)}
    data-testid={`scatter-${axis.toLowerCase()}`}
    data-metric={value}
    ><span class="min-w-0 flex-1 truncate" id={`ll-axis-${axis}-v`}>{axes.get(value)?.label ?? value}</span><span aria-hidden="true" class="text-ink-3">▾</span></button
  >
</div>

{#if open}
  <dialog
    bind:this={box}
    {@attach show}
    class="ll-sheet bg-surface text-ink"
    aria-label={`Choose the ${title.toLowerCase()} stat`}
    onclose={() => (open = false)}
    onclick={(e) => e.target === e.currentTarget && box?.close()}
    data-testid="scatter-axis-list"
  >
    <div class="flex items-center gap-2 border-b border-line p-3">
      <input class="ll-input min-h-11 min-w-0 flex-1" type="search" autocomplete="off" placeholder="Find a stat" aria-label="Find a stat" bind:value={query} data-testid="scatter-axis-find" />
      <button type="button" class="ll-control text-sm" onclick={() => box?.close()}>Close</button>
    </div>
    <div class="min-h-0 flex-1 overflow-y-auto overscroll-contain p-3">
      {#each groups as g (g.name)}
        <h3 class="ll-label mt-3 first:mt-0">{g.name}</h3>
        <ul>
          {#each g.items as c (c.key)}
            <li class="flex items-start gap-1 border-b border-line last:border-0">
              <button
                type="button"
                class="min-h-11 min-w-0 flex-1 py-2 text-left {c.key === value ? 'font-bold text-accent' : 'hover:text-accent'}"
                aria-current={c.key === value ? "true" : undefined}
                onclick={() => { box?.close(); onpick(c.key); }}
                data-testid="scatter-axis-option"
                data-metric={c.key}>{c.label}</button
              >
              <details class="max-w-[60%] text-sm text-ink-2">
                <summary class="flex min-h-11 items-center justify-end px-2 text-ink-3" aria-label={`What ${c.label} means`}>What is it?</summary>
                <p class="pb-2">{c.definition} Source: {c.source}.</p>
              </details>
            </li>
          {/each}
        </ul>
      {:else}
        {#if !gone.length}<p class="text-sm text-ink-2">No stat by that name for this position and these weeks.</p>{/if}
      {/each}
      {#if gone.length}
        <h3 class="ll-label mt-5">Not in these weeks</h3>
        <ul data-testid="scatter-axis-missing">
          {#each gone as c (c.id)}
            <li class="border-b border-line py-2 text-sm last:border-0">
              <p class="font-semibold text-ink-2">{c.label}</p>
              {#if c.later}
                <p class="text-ink-3">Published after the season ends.</p>
                <button type="button" class="ll-link min-h-11 font-semibold" onclick={() => { box?.close(); onpast(c.id); }} data-testid="scatter-axis-past">Plot it for {past}</button>
              {:else}<p class="text-ink-3">{c.reason}</p>{/if}
            </li>
          {/each}
        </ul>
      {/if}
    </div>
  </dialog>
{/if}
