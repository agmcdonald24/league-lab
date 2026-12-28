<script lang="ts">
  // UX-1: a face on the field, in a row or in a picker. His picture (lib/headshot.ts: the sized one, then the original),
  // else his initials: a missing picture still says who he is. `mark` is the letter on his ring ("Q", "D", "OUT", "NEW"),
  // `tone` the ring; the word for it belongs in the caller's text, so the mark is not read twice. The box keeps its size
  // while the picture loads. `size` is what the picture is asked for; `fluid` lets CSS size the circle.
  import { sizedHeadshot } from "../../lib/headshot";

  let {
    url = null,
    name,
    size = 46,
    fluid = false,
    tone = "none",
    mark = null,
    eager = false,
  }: { url?: string | null; name: string; size?: number; fluid?: boolean; tone?: "none" | "line" | "sky" | "lime" | "amber" | "coral"; mark?: string | null; eager?: boolean } = $props();

  const RING = { none: "transparent", line: "#abbcb9", sky: "var(--nx-sky)", lime: "var(--ll-accent)", amber: "var(--ll-warn)", coral: "var(--ll-bad)" };
  let step = $state(0); // 0 the sized picture, 1 the original, 2 the initials
  $effect.pre(() => {
    void url;
    step = 0;
  });
  const src = $derived(step === 0 ? sizedHeadshot(url, size) : step === 1 ? url : null);
  const initials = $derived(
    name
      .replace(/\s+(jr\.?|sr\.?|ii|iii|iv|v)$/i, "")
      .split(/\s+/)
      .filter(Boolean)
      .map((w) => w[0])
      .filter((_, i, a) => i === 0 || i === a.length - 1)
      .join("")
      .toUpperCase(),
  );
  // the picture can fail after its row has left the page (its error event still comes): then there is nothing to update
  function broke(e: Event) {
    if (!(e.currentTarget as HTMLImageElement | null)?.isConnected) return;
    step = step === 0 && src !== url ? 1 : 2;
  }
</script>

<span class="nx-face relative inline-block shrink-0 {fluid ? 'aspect-square w-full' : ''}" style={fluid ? "" : `width:${size}px;height:${size}px`} data-testid="face" data-photo={src ? "yes" : "no"}>
  <span
    class="grid h-full w-full place-items-center overflow-hidden rounded-full"
    style="background:#dbe3e9;box-shadow:0 0 0 {tone === 'none' ? 0 : 2}px {RING[tone]};color:#151e28"
  >
    {#if src}
      <img {src} alt="" width={size} height={size} loading={eager ? "eager" : "lazy"} decoding="async" referrerpolicy="no-referrer" class="h-full w-full object-cover object-top" onerror={broke} />
    {:else}
      <span class="nx-num" style="font-size:{Math.max(12, Math.round(size * 0.4))}px" aria-hidden="true">{initials}</span>
    {/if}
  </span>
  {#if mark}
    <span
      class="nx-num absolute -top-1 -right-1.5 grid h-[18px] min-w-[18px] place-items-center rounded-full px-1 text-[11px]"
      style="background:{RING[tone === 'none' ? 'line' : tone]};color:#1b1608"
      aria-hidden="true"
      data-testid="face-mark">{mark}</span
    >
  {/if}
</span>
