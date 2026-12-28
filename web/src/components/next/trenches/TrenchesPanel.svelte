<script lang="ts">
  // UX-1: placeholder until its owner lands (docs/UX_OVERHAUL.md)
  let { league, team, week = $bindable(null) }: { league: string; team: number | null; onauth: () => void; week?: number | null } = $props();
</script>

<p class="ll-empty">{league} {team} {week}</p>
