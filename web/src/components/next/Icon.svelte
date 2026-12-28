<script lang="ts" module>
  // UX-1: the redesign's line icons (always beside a word or on a labelled button)
  const PATHS = {
    team: "M2 4h20v16H2zM2 9h20M8 9v11M8 14h14",
    matchups: "M4 2h16v20H4zM4 12h16M4 7h4M16 7h4M4 17h4M16 17h4",
    players: "M3 21v-2a7 6 0 0 1 14 0v2M14 7a4 4 0 1 1-8 0 4 4 0 1 1 8 0M17 4q6 3 0 6M18 14q4 1 4 6",
    moves: "M3 7h17l-5-5M21 17H4l5 5",
    trades: "M3 7h17l-5-5M21 17H4l5 5",
    league: "M6 3h12v6a6 6 0 0 1-12 0zM6 5H2q0 7 5 7M18 5h4q0 7-5 7M12 15v6M7 21h10",
    home: "M3 11l9-8 9 8M5 10v10h14V10",
    right: "M9 5l7 7-7 7",
    down: "M5 9l7 7 7-7",
    search: "M17 10a7 7 0 1 1-14 0 7 7 0 0 1 14 0M21 21l-6-6",
    close: "M5 5l14 14M19 5L5 19",
    swap: "M3 8h17l-4-4M21 16H4l4 4",
    play: "M7 4l13 8-13 8z",
    pause: "M8 4v16M16 4v16",
    more: "M5 12h.01M12 12h.01M19 12h.01",
    check: "M4 12l5 5L20 6",
    plus: "M12 4v16M4 12h16",
    pin: "M20 10c0 6-8 12-8 12S4 16 4 10a8 8 0 1 1 16 0ZM15 10a3 3 0 1 1-6 0 3 3 0 1 1 6 0Z",
    out: "M7 17L17 7M8 7h9v9",
  } as const;
  export type IconName = keyof typeof PATHS;
</script>

<script lang="ts">
  let { name, size = 18 }: { name: IconName; size?: number } = $props();
</script>

<svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width={name === "more" ? 3 : 2} stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" class="shrink-0"><path d={PATHS[name]} /></svg>
