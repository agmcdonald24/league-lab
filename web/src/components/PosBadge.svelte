<script lang="ts">
  // A position tag: the abbreviation in the position's color on its tinted wash (RB green, WR blue, QB orange,
  // TE purple, K cyan, DEF gray — docs/DESIGN.md). The letters carry the meaning; the color only repeats it.
  import { POSITIONS } from "../lib/theme";

  let { pos, size = "sm" }: { pos: string | null | undefined; size?: "sm" | "md" } = $props();
  const key = $derived.by(() => {
    const p = pos?.toUpperCase() ?? "";
    return ((POSITIONS as readonly string[]).includes(p) ? p : "DEF").toLowerCase();
  });
</script>

{#if pos}
  <span
    class="inline-flex items-center justify-center rounded-sm font-bold tracking-wide tabular-nums {size === 'md'
      ? 'min-w-10 px-2 py-0.5 text-sm'
      : 'min-w-8 px-1.5 text-[11px] leading-5'}"
    style="color:var(--ll-pos-{key});background:var(--ll-pos-{key}-bg)"
    data-testid="pos-badge">{pos}</span
  >
{/if}
