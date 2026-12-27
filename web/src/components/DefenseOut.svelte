<script lang="ts">
  // ---- UH-2: one line for a quarterback's or pass catcher's matchup: who the defense is missing, what happened in games
  // like it with the sample, and that it is history. Neutral ink on purpose: it moves no projection, tone or call.
  import type { DefenseOut } from "../lib/api";

  let { out }: { out: DefenseOut } = $props();
</script>

<p class="text-sm leading-snug text-ink-2" data-testid="defense-out" data-situation={out.effect.situation} data-count={out.starters_out}>
  <strong class="text-ink">{out.who_words}</strong>
  {out.history_words}
  <span class="text-ink-3">{out.treatment_words}</span>
</p>
