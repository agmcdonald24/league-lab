<script lang="ts">
  // MX-3: the limit that ships with every output (docs/PLAY_EVIDENCE.md), in the site's small print.
  import { limitOf, type LIMITS } from "../../../lib/playEvidence";
  let { sent, kind }: { sent: string | null | undefined; kind: keyof typeof LIMITS } = $props();
</script>

<p class="mt-2 text-xs leading-relaxed text-ink-3" data-testid="px-limit" data-limit={kind}>{limitOf(sent, kind)}</p>
