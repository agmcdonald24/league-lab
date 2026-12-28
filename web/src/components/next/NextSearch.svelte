<script lang="ts">
  // UX-1: one search for people and tools. A player opens his card over the screen you are on; a tool is a page. The
  // arrows walk one list, Enter takes the lit row, Escape and Back close it.
  import { get, paths, Unauthorized, type Hit } from "../../lib/api";
  import { comboMove, countWords } from "../../lib/combo";
  import { withContext } from "../../lib/md";
  import { entering } from "../../lib/next/events";
  import { findPlaces, type FindItem } from "../../lib/next/nav";
  import { openPane } from "../../lib/pane.svelte";
  import { isRef } from "../../lib/refleague";
  import { navigate, popOverlay } from "../../lib/router.svelte";
  import Icon from "./Icon.svelte";
  import Sheet from "./Sheet.svelte";

  let { open = $bindable(false), league, team, onauth }: { open?: boolean; league: string; team: number | null; onauth: () => void } = $props();

  let q = $state("");
  let hits = $state<Hit[]>([]);
  let searched = $state("");
  let failed = $state(false);
  let active = $state(0);
  let input = $state<HTMLInputElement | null>(null);
  let timer: ReturnType<typeof setTimeout> | undefined;
  const hasTeam = $derived(!isRef(league) && team !== null);
  const places = $derived(findPlaces(q, hasTeam, q.trim() ? 4 : 6));
  type Row = { kind: "player"; h: Hit } | { kind: "place"; f: FindItem };
  const rows = $derived<Row[]>([...hits.map((h): Row => ({ kind: "player", h })), ...places.map((f): Row => ({ kind: "place", f }))]);

  $effect(() => {
    if (!open) {
      q = "";
      hits = [];
      searched = "";
      active = 0;
      return;
    }
    requestAnimationFrame(() => input?.focus());
  });
  function onInput() {
    clearTimeout(timer);
    active = 0;
    failed = false;
    const text = q.trim();
    if (text.length < 2) {
      hits = [];
      searched = "";
      return;
    }
    const l = league;
    timer = setTimeout(() => {
      get<Hit[]>(paths.search(l, text))
        .then((h) => {
          if (q.trim() !== text || league !== l) return;
          hits = h.slice(0, 8);
          active = 0;
          searched = text;
        })
        .catch((e) => (e instanceof Unauthorized ? onauth() : q.trim() === text && (failed = true)));
    }, 150);
  }
  function keys(e: KeyboardEvent) {
    // a search field keeps the first Escape to clear itself: here one Escape leaves
    if (e.key === "Escape") {
      e.preventDefault();
      return popOverlay();
    }
    const to = comboMove(e, active, rows.length);
    if (to !== null) {
      e.preventDefault();
      active = to;
      document.getElementById(`nx-find-${to}`)?.scrollIntoView({ block: "nearest" });
    } else if (e.key === "Enter" && rows[active]) {
      e.preventDefault();
      take(rows[active]);
    }
  }
  const placeHref = (f: FindItem) => withContext(f.path, { league, team });
  function take(r: Row) {
    if (r.kind === "place") {
      if (/panel=(trenches|coverage)/.test(r.f.path)) entering(r.f.path.includes("trenches") ? "trenches" : "coverage", "search");
      navigate(placeHref(r.f)); // it takes the search's own history entry
      return;
    }
    // the search leaves history first, so the card's entry sits on the screen itself and Back closes just the card
    const h = r.h;
    window.addEventListener("popstate", () => openPane(h.gsis_id, { from: "search", context: { name: h.player_name } }), { once: true });
    popOverlay();
  }
</script>

<Sheet bind:open title="Search" testid="find">
  <div class="relative">
    <span class="pointer-events-none absolute top-1/2 left-3 -translate-y-1/2 text-ink-3"><Icon name="search" /></span>
    <input
      bind:this={input}
      type="search"
      class="ll-input min-h-12 w-full pl-10"
      placeholder="A player or a tool"
      autocomplete="off"
      enterkeyhint="go"
      maxlength="60"
      bind:value={q}
      oninput={onInput}
      onkeydown={keys}
      role="combobox"
      aria-label="Search players and tools"
      aria-autocomplete="list"
      aria-expanded={rows.length > 0}
      aria-controls="nx-find-list"
      aria-activedescendant={rows.length ? `nx-find-${active}` : undefined}
      data-testid="search"
    />
  </div>
  <span class="sr-only" role="status">{searched ? countWords(rows.length) : ""}</span>
  {#if failed}<p class="mt-3 text-sm text-ink-2" role="alert">Player search did not answer. Try again in a moment.</p>{/if}
  {#if searched && !rows.length}<p class="mt-3 text-sm text-ink-2" data-testid="find-none">Nothing found for “{searched}”. Try a last name, or a tool such as Compare.</p>{/if}
  <ul id="nx-find-list" role="listbox" aria-label="Results" class="mt-3 min-h-56" data-testid="search-results">
    {#each rows as r, i (r.kind === "player" ? `p:${r.h.gsis_id}` : `t:${r.f.path}`)}
      {#if r.kind === "place" && (i === 0 || rows[i - 1].kind === "player")}<li role="presentation" class="nx-cap pt-3 pb-1">Go to</li>{/if}
      {#if r.kind === "player" && i === 0}<li role="presentation" class="nx-cap pb-1">Players</li>{/if}
      <li role="presentation">
        <a
          id="nx-find-{i}"
          role="option"
          aria-selected={i === active}
          tabindex="-1"
          class="flex min-h-12 items-center justify-between gap-3 rounded-md px-3 py-2 hover:bg-raised {i === active ? 'bg-accent-soft' : ''}"
          href={r.kind === "player" ? withContext(`/player/${r.h.gsis_id}`, { league, team }) : placeHref(r.f)}
          onclick={(e) => {
            if (e.metaKey || e.ctrlKey || e.shiftKey) return;
            e.preventDefault();
            take(r);
          }}
          data-testid={r.kind === "player" ? "search-hit" : "search-place"}
        >
          {#if r.kind === "player"}<span class="text-base">{r.h.label}</span>
          {:else}<span><b>{r.f.label}</b><small class="block text-xs text-ink-3">{r.f.hint}</small></span>{/if}
          <Icon name="right" size={15} />
        </a>
      </li>
    {/each}
  </ul>
</Sheet>
