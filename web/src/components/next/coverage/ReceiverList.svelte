<script lang="ts" module>
  export interface ReceiverItem {
    id: string;
    name: string;
    url: string | null;
    team: string | null;
    line: string; // "DEN vs BUF · Likely"
    badge: string | null; // where he sits on the active roster
    status: string | null; // Questionable …
  }
</script>

<script lang="ts">
  // UX-1, WR vs CB: the receivers to choose from — beside the matchup on a desktop, in a sheet on a phone. The same
  // filters in both, and they live in the address (lib/coverage.ts). It only asks; the panel holds the data.
  import type { BoardGame } from "../../../lib/api";
  import { teamLabel } from "../../../lib/theme";
  import Face from "../Face.svelte";
  import Icon from "../Icon.svelte";

  let {
    items,
    current,
    connected,
    mine,
    q = $bindable(),
    game,
    games,
    state: status,
    empty,
    pager,
    onmine,
    onq,
    ongame,
    onpage,
    onpick,
    onretry,
    testid = "wr-list",
  }: {
    items: ReceiverItem[];
    current: string | null;
    connected: boolean;
    mine: boolean;
    q: string;
    game: string;
    games: BoardGame[];
    state: "loading" | "error" | "ready";
    empty: string;
    pager: { from: number; to: number; total: number } | null;
    onmine: (on: boolean) => void;
    onq: () => void;
    ongame: (id: string) => void;
    onpage: (by: 1 | -1) => void;
    onpick: (id: string) => void;
    onretry: () => void;
    testid?: string;
  } = $props();
</script>

<div data-testid={testid}>
  <div class="grid gap-2 px-3 pb-3">
    {#if connected}
      <div class="nx-split" role="group" aria-label="Whose receivers">
        <button type="button" aria-pressed={!mine} onclick={() => onmine(false)} data-testid="scope-all">All WR</button>
        <button type="button" aria-pressed={mine} onclick={() => onmine(true)} data-testid="scope-mine">My WR</button>
      </div>
    {/if}
    <input type="search" class="ll-input min-h-11 w-full text-sm" placeholder="Search receivers" aria-label="Search receivers by name" maxlength="40" autocomplete="off" bind:value={q} oninput={onq} data-testid="wr-search" />
    <select class="ll-input min-h-11 w-full min-w-0 text-sm" aria-label="Game" value={game} onchange={(e) => ongame(e.currentTarget.value)} data-testid="wr-game">
      <option value="">All games</option>
      {#each games as g (g.game_id)}<option value={g.game_id}>{teamLabel(g.away)} at {teamLabel(g.home)}{g.state === "final" ? " · Final" : g.state === "started" ? " · Started" : ""}</option>{/each}
      {#if game && !games.some((g) => g.game_id === game)}<option value={game}>Selected game</option>{/if}
    </select>
  </div>
  {#if status === "error"}
    <div class="border-t border-line p-3 text-sm" role="alert">
      <p>The receiver list did not load.</p>
      <button type="button" class="nx-btn mt-2" onclick={onretry} data-testid="wr-list-retry">Try again</button>
    </div>
  {:else if status === "loading"}
    <div class="grid gap-px" role="status"><span class="sr-only">Loading receivers…</span>{#each [0, 1, 2, 3, 4] as i (i)}<div class="ll-skel h-14"></div>{/each}</div>
  {:else if !items.length}
    <p class="border-t border-line p-3 text-sm text-ink-2" role="status" data-testid="wr-empty">{empty}</p>
  {:else}
    <ul data-testid="wr-rows">
      {#each items as r (r.id)}
        <li>
          <button
            type="button"
            class="nx-row flex min-h-14 w-full items-center gap-2.5 border-t border-line py-2 pr-2 pl-3 text-left text-[13px] focus-visible:-outline-offset-3 {r.id === current ? 'on' : ''}"
            aria-current={r.id === current ? "true" : undefined}
            onclick={() => onpick(r.id)}
            data-testid="wr-row"
            data-gsis={r.id}
          >
            <Face url={r.url} name={r.name} size={38} />
            <span class="min-w-0 flex-1">
              <b class="block break-words {r.id === current ? 'text-accent' : ''}">{r.name}</b>
              <small class="mt-0.5 block text-[11px] leading-snug text-ink-3">{r.line}{#if r.status}&nbsp;· <span class="text-warn">{r.status}</span>{/if}</small>
              {#if r.badge}<small class="nx-cap mt-0.5 block !text-[11px] nx-sky" data-testid="wr-badge">{r.badge}</small>{/if}
            </span>
            <span class={r.id === current ? "text-accent" : "text-ink-3"}><Icon name="right" size={14} /></span>
          </button>
        </li>
      {/each}
    </ul>
    {#if pager && (pager.from > 1 || pager.to < pager.total)}
      <div class="flex items-center justify-between gap-2 border-t border-line p-2 text-xs text-ink-3">
        <button type="button" class="nx-btn px-2.5 disabled:opacity-40" disabled={pager.from <= 1} onclick={() => onpage(-1)} aria-label="Previous receivers" data-testid="wr-prev">Prev</button>
        <span role="status" data-testid="wr-count">{pager.from}–{pager.to} of {pager.total}</span>
        <button type="button" class="nx-btn px-2.5 disabled:opacity-40" disabled={pager.to >= pager.total} onclick={() => onpage(1)} aria-label="More receivers" data-testid="wr-next">Next</button>
      </div>
    {/if}
  {/if}
</div>
