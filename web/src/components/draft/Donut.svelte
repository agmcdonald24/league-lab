<script lang="ts">
  // DY-1 (Iteration 39): a share of a whole in a ring (the early picks by position), the two-line word in the middle,
  // the legend beside it with the share and the count — every number is in the legend, the ring is the picture.
  export interface DonutPart {
    key: string;
    label: string;
    value: number;
    color: string;
  }

  let { parts, head, sub, size = 136, testid = "donut" }: { parts: DonutPart[]; head: string; sub?: string; size?: number; testid?: string } = $props();

  const total = $derived(parts.reduce((a, p) => a + p.value, 0));
  const r = $derived(size / 2 - 12);
  const c = $derived(2 * Math.PI * r);
  const arcs = $derived.by(() => {
    let at = 0;
    return parts
      .filter((p) => p.value > 0)
      .map((p) => {
        const len = total ? (p.value / total) * c : 0;
        const a = { ...p, len, offset: at };
        at += len;
        return a;
      });
  });
  const pct = (v: number) => (total ? `${Math.round((v / total) * 100)}%` : "—");
</script>

<div class="flex items-center gap-4" data-testid={testid}>
  <svg width={size} height={size} viewBox="0 0 {size} {size}" role="img" aria-label="{head}: {parts.map((p) => `${p.label} ${pct(p.value)}`).join(', ')}" class="shrink-0">
    <circle cx={size / 2} cy={size / 2} {r} fill="none" stroke="var(--ll-sunken)" stroke-width="18" />
    {#each arcs as a (a.key)}
      <circle
        cx={size / 2}
        cy={size / 2}
        {r}
        fill="none"
        stroke={a.color}
        stroke-width="18"
        stroke-dasharray="{a.len} {c - a.len}"
        stroke-dashoffset={-a.offset}
        transform="rotate(-90 {size / 2} {size / 2})"
      >
        <title>{a.label}: {pct(a.value)} ({a.value})</title>
      </circle>
    {/each}
    <text x={size / 2} y={size / 2 - 2} text-anchor="middle" font-size="13" font-weight="700" fill="var(--ll-ink)">{head}</text>
    {#if sub}<text x={size / 2} y={size / 2 + 14} text-anchor="middle" font-size="11" fill="var(--ll-ink-3)">{sub}</text>{/if}
  </svg>
  <ul class="min-w-0 space-y-1.5 text-sm">
    {#each parts as p (p.key)}
      <li class="flex items-center justify-between gap-3">
        <span class="inline-flex min-w-0 items-center gap-2 text-ink-2"><span class="inline-block h-2.5 w-2.5 shrink-0 rounded-sm" style="background:{p.color}"></span>{p.label}</span>
        <span class="tabnum shrink-0 font-semibold text-ink">{pct(p.value)} <span class="font-normal text-ink-3">({p.value})</span></span>
      </li>
    {/each}
  </ul>
</div>
