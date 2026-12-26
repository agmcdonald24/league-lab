<script lang="ts">
  // CMP-2 · the week-by-week chart: a line per player and the group's dashed line on one scale. Tap, hover or use the
  // arrow keys to read everyone at the same week: the names under the plot are the legend and hold that week's numbers.
  // Each player has a colour and a shape. A week without a number breaks the line; the week in play has hollow marks.
  // A mouse previews a week and leaves it; a tap, a click or a key keeps it.
  import { markPath, plotOf, type Line } from "../../lib/compareGroup";

  let { lines, pct, size, inPlay, label, week, onweek }: { lines: Line[]; pct: boolean; size: number; inPlay: number | null; label: string; week: number | null; onweek: (week: number | null, keep: boolean) => void } = $props();
  let width = $state(340);
  const height = $derived(width < 560 ? 230 : 320);
  const M = $derived({ l: pct ? 40 : 32, r: 8, t: 12, b: 26 });
  const plot = $derived(plotOf(lines, pct, { w: width, h: height, ...M }));
  const at = $derived(Math.max(0, plot.weeks.indexOf(week ?? -1)));
  const every = $derived(Math.max(1, Math.ceil((plot.weeks.length * 30) / (width - M.l - M.r))));
  const color = (l: Line) => (l.ref ? "var(--ll-ink-2)" : `var(--ll-player-${l.slot + 1})`);
  const said = $derived(`Week ${plot.weeks[at]}${plot.weeks[at] === inPlay ? ", not complete" : ""}: ${lines.map((l) => `${l.name} ${l.cells[at]?.word}${l.ref ? ` from ${l.cells[at]?.n} of ${size}` : ""}`).join(", ")}`);

  function onmove(e: PointerEvent) {
    const px = e.clientX - (e.currentTarget as SVGElement).getBoundingClientRect().left;
    const near = plot.weeks.reduce((best, _, i) => (Math.abs(plot.x(i) - px) < Math.abs(plot.x(best) - px) ? i : best), 0);
    const keep = e.type === "pointerdown" || e.pointerType !== "mouse";
    if (keep || plot.weeks[near] !== week) onweek(plot.weeks[near], keep);
  }
  function onkey(e: KeyboardEvent) {
    const end = plot.weeks.length - 1;
    const to = { ArrowRight: at + 1, ArrowUp: at + 1, ArrowLeft: at - 1, ArrowDown: at - 1, Home: 0, End: end }[e.key];
    if (to === undefined) return;
    e.preventDefault();
    onweek(plot.weeks[Math.max(0, Math.min(end, to))], true);
  }
</script>

<figure class="min-w-0" data-testid="research-weeks">
  <div
    bind:clientWidth={width}
    class="w-full rounded-md"
    role="slider"
    tabindex="0"
    aria-label={`${label}: the week shown. Arrow keys move between weeks.`}
    aria-valuemin={plot.weeks[0]}
    aria-valuemax={plot.weeks[plot.weeks.length - 1]}
    aria-valuenow={plot.weeks[at]}
    aria-valuetext={said}
    onkeydown={onkey}
    data-testid="research-weeks-plot"
  >
    <svg {width} {height} aria-hidden="true" class="block cursor-crosshair touch-pan-y" onpointermove={onmove} onpointerdown={onmove} onpointerleave={() => onweek(null, false)}>
      <rect x={plot.x(at) - 13} y={M.t - 8} width="26" height={height - M.t - 14} rx="6" fill="var(--ll-raised)" />
      {#each plot.ticks as t (t)}
        <line x1={M.l} x2={width - M.r} y1={plot.y(t)} y2={plot.y(t)} stroke={t === 0 ? "var(--ll-line-strong)" : "var(--ll-grid)"} />
        <text x={M.l - 6} y={plot.y(t)} dy="0.32em" text-anchor="end" class="tabnum fill-ink-3 text-[11px]">{t}{pct ? "%" : ""}</text>
      {/each}
      <line x1={plot.x(at)} x2={plot.x(at)} y1={M.t} y2={height - M.b} stroke="var(--ll-line-strong)" />
      {#each plot.weeks as w, i (w)}
        {#if i === at || (i % every === 0 && Math.abs(i - at) >= every)}
          <text x={plot.x(i)} y={height - 8} text-anchor="middle" class="tabnum text-[11px] {i === at ? 'fill-ink font-bold' : 'fill-ink-3'}">W{w}</text>
        {/if}
      {/each}
      {#each [...lines].reverse() as l (l.id)}
        <g data-testid="research-line" data-line={l.id}>
          <path d={plot.path(l)} fill="none" stroke={color(l)} stroke-width={l.ref ? 2 : 2.5} stroke-dasharray={l.ref ? "6 5" : undefined} stroke-linejoin="round" stroke-linecap="round" />
          {#each plot.points(l) as p, i (p.week)}
            {#if p.y !== null}
              {@const hollow = p.week === inPlay}
              <path
                d={markPath(l.ref ? 0 : l.slot, p.x, p.y, l.ref ? 2.5 : i === at ? 6 : 4.5)}
                fill={hollow ? "var(--ll-surface)" : color(l)}
                stroke={hollow ? color(l) : "var(--ll-surface)"}
                stroke-width="2"
                paint-order="stroke"
                data-testid="research-week-mark"
              />
            {/if}
          {/each}
        </g>
      {/each}
    </svg>
  </div>
  <figcaption class="mt-1 rounded-md bg-raised px-3 py-2.5">
    <p class="text-sm font-semibold text-ink-2" data-testid="research-week-shown">Week {plot.weeks[at]}{plot.weeks[at] === inPlay ? " · not complete" : ""}</p>
    <ul class="mt-1.5 grid grid-cols-2 gap-x-4 gap-y-2 sm:flex sm:flex-wrap sm:gap-x-8" data-testid="research-readout">
      {#each lines as l (l.id)}
        {@const c = l.cells[at]}
        <li class="min-w-0" data-line={l.id}>
          <div class="flex items-center gap-1.5 text-sm leading-tight text-ink-2">
            <svg width="18" height="14" class="shrink-0" aria-hidden="true">
              {#if l.ref}<line x1="0" x2="18" y1="7" y2="7" stroke={color(l)} stroke-width="2" stroke-dasharray="5 3" />{:else}<path d={markPath(l.slot, 8, 7, 4.5)} fill={color(l)} />{/if}
            </svg>
            <span class="min-w-0">{l.name}</span>
          </div>
          <div class="tabnum pl-6 text-lg leading-tight font-bold {c?.v == null ? 'text-ink-3' : 'text-ink'}">
            {c?.word}{#if l.ref}<span class="ml-1.5 text-xs font-normal text-ink-3">{c?.n} of {size}</span>{/if}
          </div>
        </li>
      {/each}
    </ul>
  </figcaption>
</figure>
