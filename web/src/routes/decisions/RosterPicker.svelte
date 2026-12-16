<script lang="ts">
  // The roster picker (the December 2026 redesign, PDF p. 2): "Add to 'You give'" / "Add to 'You get'" — one team's
  // roster with a search field, position filters, each player's role and this week's projection, multi-select, then
  // "Add N players" commits and "Cancel" discards. A side panel from 1024 px, the full screen on a phone; a modal
  // <dialog>, so Escape cancels, focus stays inside and goes back to the button that opened it when it closes. Nothing is
  // written until the commit: the URL (and so the evaluation) changes once, not on every tick.
  import { tick } from "svelte";
  import type { TeamRosterRow } from "../../lib/api";
  import { f1, slotLabel } from "../../lib/decisions";
  import Headshot from "../../components/Headshot.svelte";
  import PosBadge from "../../components/PosBadge.svelte";
  import TeamBadge from "../../components/TeamBadge.svelte";

  let {
    side,
    open,
    rows,
    picked,
    teamName,
    week,
    onclose,
    oncommit,
  }: {
    side: "give" | "get";
    open: boolean;
    rows: TeamRosterRow[];
    picked: string[]; // the keys already in the package (ticked when the picker opens)
    teamName: string;
    week: number | null;
    onclose: () => void; // cancel: nothing changes
    oncommit: (keys: string[]) => void; // the new package for this side, the kept keys first in their order
  } = $props();

  let search = $state<HTMLInputElement | null>(null);
  let q = $state("");
  let pos = $state("ALL");
  let draft = $state<string[]>([]);

  // open: the dialog is rendered and shown with the package as it is (closed, it is not on the page at all, so one
  // dialog's buttons exist at a time); the opener restores focus when it goes
  function show(el: HTMLDialogElement) {
    draft = [...picked];
    q = "";
    pos = "ALL";
    el.showModal();
    tick().then(() => search?.focus());
    return () => {
      if (el.open) el.close();
    };
  }

  const positions = $derived.by(() => {
    const seen = new Set((rows.map((r) => r.position).filter(Boolean) as string[]).map((p) => p.toUpperCase()));
    return ["QB", "RB", "WR", "TE", "K", "DEF"].filter((p) => seen.has(p));
  });
  const shown = $derived(
    rows.filter((r) => (pos === "ALL" || (r.position ?? "").toUpperCase() === pos) && (!q.trim() || (r.player_name ?? "").toLowerCase().includes(q.trim().toLowerCase()))),
  );
  const adds = $derived(draft.filter((k) => !picked.includes(k)).length);
  const removes = $derived(picked.filter((k) => !draft.includes(k)).length);
  const commitLabel = $derived(
    adds && removes
      ? `Add ${adds}, remove ${removes}`
      : adds
        ? `Add ${adds} player${adds === 1 ? "" : "s"}`
        : removes
          ? `Remove ${removes} player${removes === 1 ? "" : "s"}`
          : "Done",
  );
  const gateOf = (r: TeamRosterRow) => (r as TeamRosterRow & { availability?: { why: string; sits: boolean } | null }).availability ?? null;

  function toggle(key: string) {
    draft = draft.includes(key) ? draft.filter((k) => k !== key) : [...draft, key];
  }
  function commit() {
    // the kept keys in the package's order, then the new ones in the roster's order
    const kept = picked.filter((k) => draft.includes(k));
    const added = rows.map((r) => r.sleeper_id ?? "").filter((k) => k && draft.includes(k) && !picked.includes(k));
    oncommit([...kept, ...added]);
  }
</script>

{#if open}
<dialog
  {@attach show}
  class="roster-picker m-0 flex max-h-none max-w-none flex-col bg-surface p-0 text-ink"
  aria-label={`Add to '${side === "give" ? "You give" : "You get"}'`}
  data-testid="roster-picker"
  data-side={side}
  oncancel={(e) => {
    e.preventDefault();
    onclose();
  }}
  onclose={() => {
    if (open) onclose();
  }}
>
  <header class="space-y-3 border-b border-line px-inset pt-[max(1rem,env(safe-area-inset-top))] pb-3">
    <div class="flex items-start justify-between gap-3">
      <div class="min-w-0">
        <h2 class="text-xl font-bold text-ink">Add to ‘{side === "give" ? "You give" : "You get"}’</h2>
        <p class="truncate text-sm text-ink-2">{teamName}</p>
      </div>
      <button type="button" class="ll-control min-h-10 px-3 text-sm" onclick={onclose} data-testid="picker-cancel">Cancel</button>
    </div>
    <label class="block">
      <span class="sr-only">Search this roster</span>
      <input bind:this={search} bind:value={q} class="ll-input w-full" type="search" placeholder="Search this roster" autocomplete="off" data-testid="picker-search" />
    </label>
    <div class="flex flex-wrap gap-2" role="group" aria-label="Position" data-testid="picker-positions">
      {#each ["ALL", ...positions] as p (p)}
        <button
          type="button"
          class="inline-flex min-h-9 items-center rounded-full border px-3 text-sm font-semibold {pos === p ? 'border-accent bg-accent-soft text-ink' : 'border-line-strong bg-page text-ink-2'}"
          aria-pressed={pos === p}
          onclick={() => (pos = p)}
          data-testid={`picker-pos-${p.toLowerCase()}`}>{p === "ALL" ? "All" : p}</button
        >
      {/each}
    </div>
  </header>

  <div class="min-h-0 flex-1 overflow-y-auto">
    <div class="flex items-center justify-between px-inset pt-3 pb-1">
      <span class="ll-label">Player</span>
      <span class="ll-label">{week ? `Wk ${week}` : "Proj."}</span>
    </div>
    {#if !rows.length}
      <div class="space-y-2 px-inset"><div class="ll-skel h-11"></div><div class="ll-skel h-11"></div><div class="ll-skel h-11"></div></div>
    {:else if !shown.length}
      <p class="px-inset py-4 text-sm text-ink-2" data-testid="picker-none">Nobody on this roster matches.</p>
    {:else}
      <ul class="divide-y divide-line" data-testid="picker-list">
        {#each shown as r (r.sleeper_id)}
          {@const key = r.sleeper_id ?? ""}
          {@const on = draft.includes(key)}
          <li>
            <label class="flex min-h-12 cursor-pointer items-center gap-3 px-inset py-1.5 {on ? 'bg-accent-soft' : 'hover:bg-raised'}" data-testid={`${side}-option`} data-id={key}>
              <input type="checkbox" class="h-5 w-5 shrink-0 accent-[var(--ll-accent)]" checked={on} onchange={() => toggle(key)} />
              <Headshot url={r.headshot_url} name={r.player_name ?? ""} team={r.team} size={32} />
              <span class="min-w-0 flex-1">
                <span class="block truncate text-base font-semibold" data-testid={`${side}-name`}>{r.player_name}</span>
                <span class="flex items-center gap-1.5 text-xs text-ink-3">
                  <PosBadge pos={r.position} />
                  {#if r.position !== "DEF"}<TeamBadge team={r.team} />{/if}
                  <span class="truncate">{r.role === "starter" ? slotLabel(r.slot) : r.role === "bench" ? "bench" : (r.reason ?? "out")}</span>
                </span>
                {#if gateOf(r)?.sits}<span class="block text-xs leading-snug text-ink-3" data-testid="trade-avail-reason">{gateOf(r)!.why}</span>{/if}
              </span>
              <span class="tabnum shrink-0 text-right text-base font-semibold">{r.role === "unplayable" ? "—" : f1(r.value)}</span>
            </label>
          </li>
        {/each}
      </ul>
    {/if}
  </div>

  <footer class="flex items-center justify-between gap-3 border-t border-line px-inset pt-3 pb-[max(0.75rem,env(safe-area-inset-bottom))]">
    <span class="text-sm text-ink-2" aria-live="polite" data-testid="picker-count">{draft.length} picked</span>
    <button type="button" class="ll-control primary" onclick={commit} data-testid="picker-commit">{commitLabel}</button>
  </footer>
</dialog>
{/if}

<style>
  /* the full screen on a phone; a panel on the right from 1024 px */
  .roster-picker {
    inset: 0;
    width: 100vw;
    height: 100dvh;
    border: 0;
  }
  .roster-picker[open] {
    display: flex;
  }
  .roster-picker::backdrop {
    background: rgb(0 0 0 / 0.55);
  }
  @media (min-width: 64rem) {
    .roster-picker {
      inset: 0 0 0 auto;
      width: min(30rem, 100vw);
      border-left: 1px solid var(--ll-line);
    }
  }
</style>
