<script lang="ts">
  // UX-1: placeholder until its owner lands (docs/UX_OVERHAUL.md)
  import type { NextPageProps } from "../../lib/next/pages";
  import MyWeek from "../MyWeek.svelte";
  let p: NextPageProps = $props();
</script>

<MyWeek {...p} />
