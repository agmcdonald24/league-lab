<script lang="ts">
  // The scatterplot on the page: the scene (lib/scatterScene.ts) as SVG at one unit per pixel, in the theme's colours.
  // A pointer or a tap finds the marks under it; more than one goes to the parent, which asks which. The picture is one
  // image for a screen reader: the table under the chart holds every value and every action.
  import { under, shapePath, type Scene } from "../../lib/scatterScene";
  import { sizedHeadshot } from "../../lib/headshot";

  let {
    scene, width, height, label, xLabel, yLabel, active, sizeWord, onhover, onpick, onbad,
  }: {
    scene: Scene;
    width: number;
    height: number;
    label: string;
    xLabel: string;
    yLabel: string;
    active: string | null;
    sizeWord: string;
    onhover: (id: string | null) => void;
    onpick: (ids: string[]) => void;
    onbad: (url: string) => void;
  } = $props(); // prettier-ignore

  const uid = $props.id();
  const b = $derived(scene.box);
  const lit = $derived(scene.marks.find((m) => m.id === active) ?? null);
  const at = (e: MouseEvent) => {
    const r = (e.currentTarget as SVGElement).getBoundingClientRect();
    return [((e.clientX - r.left) * width) / r.width, ((e.clientY - r.top) * height) / r.height] as const;
  };
  const move = (e: PointerEvent) => e.pointerType === "mouse" && onhover(under(scene, ...at(e), 7)[0]?.id ?? null);
  let touch = false;
  function tap(e: MouseEvent) {
    const [x, y] = at(e);
    const found = under(scene, x, y, touch ? 18 : 8);
    // a finger covers more than it means: only marks nearly as close as the nearest are in question, and a point right
    // under the pointer (a photo may cover another player's): more than one, and the reader chooses
    const near = found.filter((m) => Math.hypot(m.x - found[0].x, m.y - found[0].y) <= (touch ? 20 : 9) || Math.hypot(m.x - x, m.y - y) <= 6);
    onpick(near.map((m) => m.id));
  }
</script>

<!-- svelte-ignore a11y_click_events_have_key_events, a11y_no_noninteractive_element_interactions (the table below does the same from a keyboard) -->
<svg
  viewBox={`0 0 ${width} ${height}`}
  class="block w-full select-none {lit ? 'cursor-pointer' : ''}"
  style="height:{height}px;touch-action:manipulation"
  role="img"
  aria-label={label}
  onpointerdown={(e) => (touch = e.pointerType !== "mouse")}
  onpointermove={move}
  onpointerleave={() => onhover(null)}
  onclick={tap}
  data-testid="scatter-svg"
>
  <defs>
    <clipPath id={`${uid}-plot`}><rect x={b.left} y={b.top} width={b.right - b.left} height={b.bottom - b.top} /></clipPath>
    {#each scene.marks as m (m.id)}{#if m.face}<clipPath id={`${uid}-${m.id}`}><circle cx={m.face.x} cy={m.face.y} r={m.face.r} /></clipPath>{/if}{/each}
  </defs>
  {#each scene.xt as t (t.at)}
    <line x1={t.at} x2={t.at} y1={b.top} y2={b.bottom} class="stroke-grid" />
    <text x={t.at} y={b.bottom + 17} text-anchor="middle" class="tick">{t.text}</text>
  {/each}
  {#each scene.yt as t (t.at)}
    <line x1={b.left} x2={b.right} y1={t.at} y2={t.at} class="stroke-grid" />
    <text x={b.left - 7} y={t.at + 4} text-anchor="end" class="tick">{t.text}</text>
  {/each}
  <text x={(b.left + b.right) / 2} y={height - 9} text-anchor="middle" class="axis" data-testid="scatter-x-title">{xLabel} →</text>
  {#if scene.guide}
    <g data-testid="scatter-guides">
      <line x1={scene.guide.x} x2={scene.guide.x} y1={b.top} y2={b.bottom} class="guide" />
      <line x1={b.left} x2={b.right} y1={scene.guide.y} y2={scene.guide.y} class="guide" />
    </g>
  {/if}
  {#each scene.corners as c (c.text)}<text x={c.x} y={c.y} text-anchor={c.end ? "end" : "start"} class="tick">{c.text}</text>{/each}
  {#if scene.line}<line x1={scene.line[0]} y1={scene.line[1]} x2={scene.line[2]} y2={scene.line[3]} clip-path={`url(#${uid}-plot)`} class="fit" data-testid="scatter-line" />{/if}

  {#each scene.marks as m (m.id)}
    <g data-testid="scatter-mark" data-gsis={m.id} data-pin={m.pin >= 0 ? m.pin : undefined} data-thin={m.thin || undefined} data-x={m.x.toFixed(1)} data-y={m.y.toFixed(1)} style={m.pin >= 0 ? `--c:var(--pin-${m.pin})` : ""}>
      {#if m.mine}<circle cx={m.x} cy={m.y} r={(m.face && m.face.x === m.x && m.face.y === m.y ? m.face.r : m.r) + 4} class="mine" data-testid="scatter-mine" />{/if}
      {#if m.face && (m.face.x !== m.x || m.face.y !== m.y)}<line x1={m.x} y1={m.y} x2={m.face.x} y2={m.face.y} class="leader" />{/if}
      {#if m.text}
        <circle cx={m.x} cy={m.y} r={m.r} class="team {m.pin >= 0 ? 'pinned' : ''}" />
        <text x={m.x} y={m.y + 3.5} text-anchor="middle" class="abbr" style="font-size:{m.r < 13 ? 8.5 : 11}px">{m.text}</text>
      {:else if m.pin >= 0}<path d={shapePath(m.pin, m.x, m.y, m.r)} class="pin" />
      {:else}<circle cx={m.x} cy={m.y} r={m.r} class="dot {m.thin ? 'thin' : ''}" />{/if}
      {#if m.face}
        <circle cx={m.face.x} cy={m.face.y} r={m.face.r} class="photo" />
        <image
          href={sizedHeadshot(m.face.url, m.face.r * 2)}
          x={m.face.x - m.face.r * 1.4} y={m.face.y - m.face.r} width={m.face.r * 2.8} height={m.face.r * 2}
          preserveAspectRatio="xMidYMin slice" clip-path={`url(#${uid}-${m.id})`} data-url={m.face.url} onerror={(e) => onbad(e.currentTarget.getAttribute("data-url") ?? "")} data-testid="scatter-photo"
        />
        <circle cx={m.face.x} cy={m.face.y} r={m.face.r} class="rim {m.pin >= 0 ? 'pinned' : ''}" />
        {#if m.pin >= 0}<path d={shapePath(m.pin, m.face.x + m.face.r * 0.75, m.face.y + m.face.r * 0.75, 5)} class="pin" />{/if}
      {/if}
    </g>
  {/each}
  {#each scene.labels as l (l.id)}
    {#if l.from}<line x1={l.from[0]} y1={l.from[1]} x2={l.x} y2={l.y} class="leader" />{/if}
    <rect x={l.x - l.w / 2} y={l.y - l.h / 2} width={l.w} height={l.h} rx="4" class="fill-surface" opacity="0.88" />
    <text x={l.x} y={l.y + l.size * 0.35} text-anchor="middle" class="name" style="font-size:{l.size}px;font-weight:{l.pin >= 0 ? 700 : 500}" data-testid="scatter-label">{l.text}</text>
  {/each}
  {#if lit}
    {@const w = lit.name.length * 7.4 + 14}
    {@const x = Math.max(b.left + w / 2, Math.min(b.right - w / 2, lit.x))}
    {@const top = Math.min(lit.y - lit.r, lit.face ? lit.face.y - lit.face.r : Infinity)}
    {@const y = top - 20 < b.top ? Math.max(lit.y + lit.r, lit.face ? lit.face.y + lit.face.r : 0) + 18 : top - 18}
    <g data-testid="scatter-active" pointer-events="none">
      <circle cx={lit.x} cy={lit.y} r={lit.r + 5} class="ring" />
      <rect x={x - w / 2} y={y - 12} width={w} height="24" rx="5" class="tip" />
      <text {x} y={y + 5} text-anchor="middle" class="name" style="font-size:14px;font-weight:700">{lit.name}</text>
    </g>
  {/if}
</svg>
<p class="sr-only">{yLabel} is on the vertical axis.</p>
{#if scene.sizeKey.length}
  <p class="flex flex-wrap items-center gap-x-4 gap-y-1 px-1 text-xs text-ink-2" data-testid="scatter-size-key">
    <span>Circle area: {sizeWord}</span>
    {#each scene.sizeKey as k (k.n)}
      <span class="inline-flex items-center gap-1.5"><svg width={k.r * 2 + 2} height={k.r * 2 + 2} aria-hidden="true"><circle cx={k.r + 1} cy={k.r + 1} r={k.r} class="dot" /></svg>{k.n}</span>
    {/each}
  </p>
{/if}

<style>
  .tick { fill: var(--ll-ink-3); font-size: 11.5px; font-variant-numeric: tabular-nums; }
  .axis { fill: var(--ll-ink); font-size: 13px; font-weight: 600; }
  .name { fill: var(--ll-ink); }
  .guide { stroke: var(--ll-ink-3); stroke-dasharray: 3 5; }
  .fit { stroke: var(--ll-warn); stroke-width: 1.6; stroke-dasharray: 9 5; }
  .dot { fill: color-mix(in srgb, var(--ll-ink-3) 65%, transparent); stroke: var(--ll-surface); stroke-width: 1; }
  .thin { fill: var(--ll-surface); stroke: var(--ll-ink-3); stroke-width: 1.4; stroke-dasharray: 2 1.5; }
  .pin { fill: var(--c); stroke: var(--ll-surface); stroke-width: 1.5; }
  .team { fill: var(--ll-raised); stroke: var(--ll-line-strong); }
  .team.pinned { stroke: var(--c); stroke-width: 3; }
  .abbr { fill: var(--ll-ink); font-weight: 700; }
  .photo { fill: var(--ll-raised); }
  .rim { fill: none; stroke: var(--ll-line-strong); stroke-width: 1.5; }
  .rim.pinned { stroke: var(--c); stroke-width: 3; }
  .leader { stroke: var(--ll-ink-3); }
  .mine { fill: none; stroke: var(--ll-accent); stroke-width: 2; }
  .ring { fill: none; stroke: var(--ll-ink); stroke-width: 2; }
  .tip { fill: var(--ll-surface); stroke: var(--ll-line-strong); }
</style>
