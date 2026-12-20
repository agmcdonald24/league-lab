<script lang="ts">
  // rm1.0 (Build B): the Run matchup's call as a chip — "Room to run" / "Tough on the ground" / "Mixed" in the state
  // colours (a glyph so colour never carries it alone), or "Not enough data" / "Unavailable" in the quiet ink. Never the
  // matchup tone's words: the tone is "Fantasy points allowed to RBs", a different read.
  import { TONE_COLOR, toneWash } from "../../lib/research";
  import { callTone, callWords, type RunMatchup } from "../../lib/runMatchup";

  let { m, testid = "run-call", size = "md" }: { m: RunMatchup | null | undefined; testid?: string; size?: "md" | "sm" } = $props();
  const tone = $derived(callTone(m));
  const GLYPH: Record<string, string> = { favorable: "▲", difficult: "▼", neutral: "◆" };
</script>

<span
  class="inline-block rounded-sm px-2 py-0.5 font-bold whitespace-nowrap {size === 'sm' ? 'text-xs' : 'text-sm'}"
  style="background:{toneWash(tone)};color:{tone ? TONE_COLOR[tone] : 'var(--ll-ink-3)'}"
  data-testid={testid}
  data-call={m?.call ?? m?.status ?? "none"}
>
  {#if tone}<span aria-hidden="true">{GLYPH[tone]} </span>{/if}{callWords(m)}
</span>
