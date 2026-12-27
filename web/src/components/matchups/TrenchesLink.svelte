<script lang="ts">
  // ---- TR-1: a link into In the Trenches from a back's row, story or card. Back returns to this very link (scroll and
  // focus: lib/trenches-return.ts); on Matchups the board's own filters stay in the URL.
  import { navigate, route } from "../../lib/router.svelte";
  import { trenchesHref, type TrenchTarget } from "../../lib/trenches";
  import { rememberEntry } from "../../lib/trenches-return";

  let {
    id,
    target,
    league,
    team,
    label = "In the Trenches: this week's line and front",
    testid = "trenches-link",
  }: { id: string; target: TrenchTarget; league: string | null; team: number | null; label?: string; testid?: string } = $props();

  const href = $derived(trenchesHref(target, { league, team }, route.current.name === "matchups" ? route.current.params : null));
  function go(e: MouseEvent) {
    if (e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    e.preventDefault();
    rememberEntry(id);
    navigate(href);
  }
</script>

<a class="ll-link inline-flex min-h-11 items-center text-sm font-semibold" {href} onclick={go} data-trenches-entry={id} data-testid={testid}>{label}&nbsp;<span aria-hidden="true">›</span></a>
