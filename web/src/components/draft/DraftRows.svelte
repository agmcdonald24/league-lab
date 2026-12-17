<script lang="ts">
  // The redesign (PDF p. 6): one row per manager, the same row in both charts — the early-round position mix as a
  // stacked bar of counts, and the round of the first quarterback and first tight end as one dot per draft on a
  // shared round axis — so a reader follows one manager across both. A row is a button: the picked manager's exact
  // counts, years and rounds are read out in the profile card beside the chart. Under 1024 px one chart shows at a
  // time (`show`); both stay in the document. Unknown is not zero: a draft with no pick at the position is a hollow
  // mark in its own "none" column. Position colors are the app's tokens (lib/theme positionColor).
  import type { DraftPosition } from "../../lib/api";
  import { positionColor } from "../../lib/theme";

  export interface DraftRow {
    key: string;
    label: string; // the team's name (the mix) — the manager's name is in `name`
    name: string;
    you: boolean;
    counts: Record<DraftPosition, number>;
    total: number;
    qb: { season: number; round: number | null }[];
    te: { season: number; round: number | null }[];
  }

  let {
    rows,
    order = ["RB", "WR", "QB", "TE", "other"],
    rounds,
    early = Math.min(rounds, 5),
    selected,
    onselect,
    show = "mix",
    testid = "draft-rows",
  }: {
    rows: DraftRow[];
    order?: DraftPosition[];
    rounds: number; // the timing axis: the last round of the drafts counted (the "None" column comes after it)
    early?: number; // the early rounds the mix counts (the answer's early_rounds)
    selected: string | null;
    onselect: (key: string) => void;
    show?: "mix" | "timing"; // under 1024 px: the one chart shown (from 1024 px both are, whatever this says)
    testid?: string;
  } = $props();

  const color = (p: DraftPosition) => (p === "other" ? "var(--ll-ink-3)" : positionColor(p));
  const posWord = (p: DraftPosition) => (p === "other" ? "K or DEF" : p);
  const words = (r: DraftRow) =>
    order
      .filter((p) => r.counts[p])
      .map((p) => `${r.counts[p]} ${posWord(p)}`)
      .join(", ");
  const QB = positionColor("QB");
  const TE = positionColor("TE");
  const cols = $derived(Math.max(1, rounds) + 1); // + the "none" column
  const x = (round: number | null) => (((round === null ? cols : round) - 0.5) / cols) * 100;
  // the dots of several drafts at one round stack, and the top one carries their count (the profile card has the years)
  const sameRound = (ds: { round: number | null }[], d: { round: number | null }) => ds.filter((o) => o.round === d.round).length;
  const timingWords = (r: DraftRow) =>
    `first quarterback ${r.qb.map((d) => `${d.season}: ${d.round === null ? "none" : `round ${d.round}`}`).join(", ")}; first tight end ${r.te.map((d) => `${d.season}: ${d.round === null ? "none" : `round ${d.round}`}`).join(", ")}`;
</script>

<div class="ll-dwrap min-w-0" data-testid={testid} data-show={show}>
  <!-- the header row: what the mix counts, the round axis -->
  <div class="ll-drow grid items-end gap-x-3 pb-1 text-ink-3" aria-hidden="true">
    <span></span>
    <span class="ll-label ll-dmix" data-testid="mix-head">{early === 1 ? "Round 1" : `Rounds 1–${early}`} picks</span>
    <span class="ll-dtiming relative block h-4">
      {#each Array.from({ length: cols }, (_, i) => i + 1) as c (c)}
        <span class="absolute top-0 -translate-x-1/2 text-[11px] leading-4 tabular-nums" style="left:{x(c > rounds ? null : c)}%" title={c > rounds ? "None: no pick at the position that draft" : `round ${c}`} data-testid={c > rounds ? "axis-none" : "axis-round"}
          >{c > rounds ? (rounds <= 8 ? "None" : "—") : c}</span
        >
      {/each}
    </span>
  </div>
  <div class="divide-y divide-line border-y border-line">
    {#each rows as r (r.key)}
      <button
        type="button"
        class="ll-drow grid w-full items-center gap-x-3 py-1 text-left transition-colors hover:bg-raised/60 {selected === r.key ? 'bg-accent-soft' : ''}"
        aria-pressed={selected === r.key}
        aria-label="{r.name}{r.you ? ' (you)' : ''}: {words(r) ? `${words(r)} in ${r.total} pick${r.total === 1 ? '' : 's'} of ${early === 1 ? 'round 1' : `rounds 1 to ${early}`}` : 'no early picks'}; {timingWords(r)}"
        onclick={() => onselect(r.key)}
        data-testid="mix-row"
        data-you={r.you || undefined}
        data-key={r.key}
      >
        <span class="block truncate pl-1 text-sm {r.you ? 'font-bold text-accent' : 'font-semibold text-ink-2'}" title={r.label}>{r.name}{r.you ? " (you)" : ""}</span>
        <!-- the mix: a stacked bar of counts, the number in each segment wide enough to hold it -->
        <span class="ll-dmix flex h-[22px] overflow-hidden rounded-sm bg-sunken" aria-hidden="true">
          {#each order as p (p)}
            {@const n = r.counts[p] ?? 0}
            {@const pct = r.total ? (n / r.total) * 100 : 0}
            {#if n > 0}
              <span
                class="flex items-center justify-center text-[11px] leading-none font-bold text-white"
                style="width:{pct}%;background:{color(p)};text-shadow:0 0 2px rgba(0,0,0,.45)"
                title="{n} {posWord(p)}">{pct >= 11 ? n : ""}</span
              >
            {/if}
          {/each}
        </span>
        <!-- the timing: the round axis behind, one dot per draft (QB above, TE below) -->
        <span class="ll-dtiming ll-daxis relative block h-8" style="--cols:{cols}" aria-hidden="true">
          {#each r.qb as d, j (`${d.season}-qb`)}
            {@const n = sameRound(r.qb, d)}
            <span
              class="absolute top-[5px] grid h-3.5 w-3.5 -translate-x-1/2 place-items-center rounded-full text-[9px] leading-none font-bold text-white"
              style="left:{x(d.round)}%;{d.round === null ? `background:transparent;border:2px solid ${QB}` : `background:${QB};border:1.5px solid var(--ll-surface)`}"
              title="{r.name}, {d.season}: {d.round === null ? 'no quarterback drafted' : `first quarterback in round ${d.round}`}"
              data-testid="dot-qb">{n > 1 && j === r.qb.length - 1 ? n : ""}</span
            >
          {/each}
          {#each r.te as d, j (`${d.season}-te`)}
            {@const n = sameRound(r.te, d)}
            <span
              class="absolute top-[17px] grid h-3.5 w-3.5 -translate-x-1/2 place-items-center rounded-full text-[9px] leading-none font-bold text-white"
              style="left:{x(d.round)}%;{d.round === null ? `background:transparent;border:2px solid ${TE}` : `background:${TE};border:1.5px solid var(--ll-surface)`}"
              title="{r.name}, {d.season}: {d.round === null ? 'no tight end drafted' : `first tight end in round ${d.round}`}"
              data-testid="dot-te">{n > 1 && j === r.te.length - 1 ? n : ""}</span
            >
          {/each}
        </span>
      </button>
    {/each}
  </div>
  <div class="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-ink-2" aria-hidden="true">
    <span class="ll-dmix flex flex-wrap gap-x-4 gap-y-1">
      {#each order as p (p)}
        <span class="inline-flex items-center gap-1.5"><span class="inline-block h-2.5 w-2.5 rounded-sm" style="background:{color(p)}"></span>{posWord(p)}</span>
      {/each}
    </span>
    <span class="ll-dtiming flex flex-wrap gap-x-4 gap-y-1">
      <span class="inline-flex items-center gap-1.5"><span class="inline-block h-2.5 w-2.5 rounded-full" style="background:{QB}"></span>First QB</span>
      <span class="inline-flex items-center gap-1.5"><span class="inline-block h-2.5 w-2.5 rounded-full" style="background:{TE}"></span>First TE</span>
      <span class="inline-flex items-center gap-1.5"><span class="inline-block h-2.5 w-2.5 rounded-full border-2 border-ink-3"></span>none that draft</span>
      <span class="inline-flex items-center gap-1.5"><span class="grid h-3.5 w-3.5 place-items-center rounded-full bg-ink-3 text-[9px] font-bold text-white">2</span>= the same round twice</span>
    </span>
  </div>
</div>

<style>
  /* under 1024 px: the name and the one chart `show` names; from 1024 px the name, the mix and the timing on one row */
  .ll-drow {
    grid-template-columns: 7rem minmax(0, 1fr);
  }
  @media (max-width: 63.99rem) {
    .ll-dwrap[data-show="timing"] .ll-dmix,
    .ll-dwrap[data-show="mix"] .ll-dtiming {
      display: none;
    }
  }
  @media (min-width: 40rem) {
    .ll-drow {
      grid-template-columns: 9rem minmax(0, 1fr);
    }
  }
  @media (min-width: 64rem) {
    .ll-drow {
      grid-template-columns: 9rem minmax(0, 1fr) minmax(0, 1.15fr);
    }
  }
  /* the round axis: one hairline per column, drawn by the cell itself */
  .ll-daxis {
    background-image: linear-gradient(to right, var(--ll-grid) 1px, transparent 1px);
    background-size: calc(100% / var(--cols)) 100%;
    background-position: calc(100% / var(--cols) / 2) 0;
  }
</style>
