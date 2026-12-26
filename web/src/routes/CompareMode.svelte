<script lang="ts">
  // CMP-1 · /compare holds two questions about the same players: Research (what they did, and with what work: history)
  // and Start / sit (this week: routes/Compare.svelte, unchanged). `mode` in the URL decides; a link with a player and
  // no mode is an older start / sit link and still opens there. The switch carries every choice across.
  import type { LeagueOption } from "../lib/leagues";
  import { modeHref, modeOf, type Mode } from "../lib/compareResearch";
  import { route } from "../lib/router.svelte";
  import Tabs from "../components/Tabs.svelte";
  import CompareResearch from "../components/research/CompareResearch.svelte";
  import Compare from "./Compare.svelte";

  let props: { options: LeagueOption[]; league: string; team: number | null; onauth: () => void } = $props();
  const params = $derived(route.current.params);
  const mode = $derived(modeOf(params));
  const href = (m: Mode) => modeHref(params, m, props.league, props.team);
</script>

<div class="space-y-4">
  <Tabs
    size="sm"
    label="What to compare"
    testid="compare-mode"
    current={mode}
    items={[
      { key: "research", label: "Research", href: href("research") },
      { key: "start", label: "Who should I start?", href: href("start") },
    ]}
  />
  {#if mode === "research"}<CompareResearch {...props} />{:else}<Compare {...props} />{/if}
</div>
