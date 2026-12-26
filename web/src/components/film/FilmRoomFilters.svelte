<script lang="ts">
  // ---- DY-8b round 3: the Film Room's search and filters (docs/FILM_ROOM.md § "Round 3 contract"). A player selector
  // that resolves to the canonical id (gsis, or CLASS:ATHLETE; a name never filters: two players of one name stay two
  // choices, each with his team or school and position), a broader text search labelled for what it reads (titles,
  // uploaders, opponents), the week (NFL) or opponent (college) up front, the rest behind "Filters" on a phone, and the
  // active filters as chips that each clear one. Every change goes up as URL updates (`onfilter`); nothing is kept here
  // that the URL does not hold.
  import { get, paths, prospectsPath, Unauthorized, type FilmGroup, type FilmGroupFacets, type FilmLevel, type FilmPlayerRef, type Hit, type Prospects } from "../../lib/api";
  import { teamLabel } from "../../lib/theme";
  import { coverageName, facetOptions, getFilm, isAbort, playerKey } from "../../lib/film";
  import { REF_DEFAULT } from "../../lib/refleague";

  export interface FilterValues {
    season: number | null;
    week: number | null; // the week asked (explicit or automatic)
    auto: boolean; // the week was the automatic default
    widened: boolean; // an automatic week widened to the whole season by a player / text search
    position: string | null;
    type: string | null;
    channel: string | null;
    opponent: string | null;
    school: string | null;
    classYear: number | null;
    coverage: string | null;
    phase: string | null;
    q: string;
    player: string | null;
    playerName: string | null;
  }

  let {
    level,
    values,
    facets,
    league,
    groups,
    allWeeks = null,
    onfilter,
    onplayer,
    onauth,
  }: {
    level: FilmLevel;
    values: FilterValues;
    facets: FilmGroupFacets | null;
    league: string | null;
    groups: FilmGroup[];
    allWeeks?: number | null; // PR 1: the same filters' games and reels over every week (the answer's or a cached one)
    onfilter: (updates: Record<string, string | null>) => void;
    onplayer: (id: string | null, name: string | null) => void;
    onauth: () => void;
  } = $props();

  const v = $derived(values);
  const F = $derived(facets ?? { seasons: [], weeks: [], positions: [], channels: [] });
  const opponents = $derived(facetOptions(F.opponents));
  const schools = $derived(facetOptions(F.schools));
  const classes = $derived(facetOptions(F.class_years));
  const coverages = $derived(facetOptions(F.coverages).map((o) => ({ ...o, label: o.label === o.value ? (coverageName(o.value) ?? o.label) : o.label })));

  // ---- the broad text search: typing waits a moment, then rewrites the URL in place
  let qText = $state("");
  let qTimer: ReturnType<typeof setTimeout> | undefined;
  $effect(() => {
    const now = v.q;
    if (document.activeElement?.getAttribute("data-testid") !== "film-q") qText = now;
  });
  function typedQ() {
    clearTimeout(qTimer);
    qTimer = setTimeout(() => onfilter({ q: qText.trim() || null }), 300);
  }

  // ---- the player selector: suggestions from the groups on screen, the API's facet (when it sends one), the app's
  // player search (NFL) or the prospect board (college). Each suggestion is one canonical id.
  interface Opt {
    id: string;
    name: string;
    position: string | null;
    where: string | null;
  }
  let pText = $state("");
  let open = $state(false);
  let active = $state(0);
  let remote = $state<Opt[]>([]);
  let board = $state<Opt[]>([]);
  let boardFor = $state<string | null>(null);
  const norm = (s: string) => s.normalize("NFKD").replace(/[\u0300-\u036f]/g, "").toLowerCase().replace(/[^a-z0-9 ]+/g, "").trim();
  const fromRef = (p: FilmPlayerRef): Opt | null => {
    const id = playerKey(p);
    return id ? { id, name: p.name, position: p.position, where: teamLabel(p.team) ?? p.school ?? null } : null;
  };
  const local = $derived.by((): Opt[] => {
    const out: Opt[] = [];
    for (const p of F.players ?? []) {
      const o = fromRef(p);
      if (o) out.push(o);
    }
    for (const g of groups) {
      const o = fromRef(g.player);
      if (o) out.push({ ...o, where: teamLabel(g.player.team) ?? g.player.school ?? teamLabel(g.team) });
    }
    return out;
  });
  const opts = $derived.by((): Opt[] => {
    const t = norm(pText);
    if (t.length < 2) return [];
    // eslint-disable-next-line svelte/prefer-svelte-reactivity -- a scratch set inside a derivation, never observed
    const seen = new Set<string>();
    const out: Opt[] = [];
    for (const o of [...local, ...remote, ...board]) {
      if (seen.has(o.id) || !norm(o.name).includes(t)) continue;
      seen.add(o.id);
      out.push(o);
      if (out.length >= 8) break;
    }
    return out;
  });
  // the last row of the list: the text as a broad search instead
  const rows = $derived(pText.trim().length >= 2 ? opts.length + 1 : 0);
  let pTimer: ReturnType<typeof setTimeout> | undefined;
  let boardCtl: AbortController | null = null;
  function typedP() {
    open = true;
    active = 0;
    const text = pText.trim();
    clearTimeout(pTimer);
    if (text.length < 2) {
      remote = [];
      return;
    }
    if (level === "nfl") {
      pTimer = setTimeout(() => {
        get<Hit[]>(paths.search(league ?? REF_DEFAULT, text))
          .then((h) => {
            if (pText.trim() !== text) return;
            remote = h
              .filter((x) => /^[0-9A-Za-z-]{4,20}$/.test(x.gsis_id))
              .map((x) => ({ id: x.gsis_id, name: x.player_name, position: x.position ?? null, where: teamLabel(x.nfl_team) ?? null }));
          })
          .catch((e) => e instanceof Unauthorized && onauth());
      }, 200);
    } else {
      // college: the board of the class asked (else the newest), read once
      const want = v.classYear != null ? String(v.classYear) : "latest";
      if (boardFor === want) return;
      boardFor = want;
      boardCtl?.abort();
      const ctl = (boardCtl = new AbortController());
      getFilm<Prospects>(prospectsPath(v.classYear), ctl.signal)
        .then((d) => {
          const cy = d.class_year;
          board = cy
            ? (d.rows ?? [])
                .filter((x) => x.athlete_id && /^[0-9A-Za-z]{1,20}$/.test(x.athlete_id))
                .map((x) => ({ id: `${cy}:${x.athlete_id}`, name: x.name, position: x.position ?? null, where: [x.school, String(cy)].filter(Boolean).join(" · ") }))
            : [];
        })
        .catch((e) => {
          if (!isAbort(e)) boardFor = null;
        });
    }
  }
  function choose(o: Opt) {
    open = false;
    pText = "";
    remote = [];
    onplayer(o.id, o.name);
  }
  function asText() {
    const t = pText.trim();
    open = false;
    pText = "";
    if (t) onfilter({ q: t, player: null });
  }
  function key(e: KeyboardEvent) {
    if (e.key === "ArrowDown" && rows) {
      e.preventDefault();
      open = true;
      active = (active + 1) % rows;
    } else if (e.key === "ArrowUp" && rows) {
      e.preventDefault();
      active = (active - 1 + rows) % rows;
    } else if (e.key === "Enter") {
      e.preventDefault();
      if (!rows) return;
      if (active < opts.length) choose(opts[active]);
      else asText();
    } else if (e.key === "Escape") open = false;
  }

  // ---- the rest of the filters: open on a phone behind "Filters"; always shown from 801 px
  let more = $state(false);
  const secondaryN = $derived(
    [v.season !== null && level === "college", v.position, v.type, v.channel, v.school, v.classYear !== null, v.coverage, v.phase, v.q, level === "nfl" && v.season !== null && !v.auto].filter(
      Boolean,
    ).length,
  );

  // ---- the active filters, each a chip that clears it
  const chips = $derived.by((): { key: string; label: string; clear: Record<string, string | null> }[] => {
    const out: { key: string; label: string; clear: Record<string, string | null> }[] = [];
    if (v.player) out.push({ key: "player", label: v.playerName ?? "This player", clear: { player: null } });
    if (v.q) out.push({ key: "q", label: `“${v.q}” in titles, uploaders, opponents`, clear: { q: null } });
    if (level === "nfl" && v.week !== null && !v.widened)
      out.push({ key: "week", label: v.auto ? `Week ${v.week} · latest with film` : `Week ${v.week}`, clear: { week: "all", auto: null } });
    if (v.season !== null) out.push({ key: "season", label: level === "college" ? `${v.season} season` : String(v.season), clear: { season: null, ...(level === "nfl" ? { week: "all", auto: null } : {}) } });
    if (v.classYear !== null) out.push({ key: "class_year", label: `${v.classYear} class`, clear: { class_year: null } });
    if (v.opponent) out.push({ key: "opponent", label: `vs ${teamLabel(v.opponent)}`, clear: { opponent: null } });
    if (v.school) out.push({ key: "school", label: v.school, clear: { school: null } });
    if (v.position) out.push({ key: "position", label: v.position, clear: { position: null } });
    if (v.coverage) out.push({ key: "coverage", label: coverageName(v.coverage) ?? v.coverage, clear: { coverage: null } });
    if (v.phase) out.push({ key: "phase", label: PHASES.find((p) => p.key === v.phase)?.label ?? v.phase, clear: { phase: null } });
    if (v.type) out.push({ key: "type", label: TYPES.find((p) => p.key === v.type)?.label ?? v.type, clear: { type: null } });
    if (v.channel) out.push({ key: "channel", label: F.channels.find((c) => c.channel_id === v.channel)?.channel ?? "This uploader", clear: { channel: null } });
    return out;
  });
  const PHASES = [
    { key: "regular", label: "Regular season" },
    { key: "post", label: "Postseason" },
    { key: "pre", label: "Preseason" },
  ];
  const TYPES = [
    { key: "highlights", label: "Highlights" },
    { key: "game", label: "Game film" },
    { key: "season", label: "Season reels" },
  ];
  const sel = "ll-input min-h-11 py-1.5 text-sm";
</script>

<form class="space-y-2" role="search" aria-label="Search and filter film" data-testid="film-filters" onsubmit={(e) => e.preventDefault()}>
  <div class="flex flex-wrap items-end gap-2">
    <!-- the player: one canonical id -->
    <div class="relative flex min-w-0 flex-1 basis-56 flex-col gap-1">
      <label class="ll-label" for="film-player-input">Player</label>
      {#if v.player}
        <div class="flex min-h-11 items-center gap-2 rounded-md border border-accent bg-accent-soft px-3 text-sm" data-testid="film-player-chip">
          <span class="min-w-0 flex-1 truncate font-semibold text-ink">{v.playerName ?? "This player"}</span>
          <button type="button" class="text-ink-2 hover:text-ink" aria-label={`Clear player ${v.playerName ?? ""}`} onclick={() => onplayer(null, null)} data-testid="film-player-clear">✕</button>
        </div>
      {:else}
        <input
          id="film-player-input"
          class={sel}
          type="search"
          placeholder={level === "nfl" ? "Find an NFL player" : "Find a prospect"}
          autocomplete="off"
          role="combobox"
          aria-autocomplete="list"
          aria-expanded={open && rows > 0}
          aria-controls="film-player-opts"
          aria-activedescendant={open && rows ? `film-player-opt-${active}` : undefined}
          bind:value={pText}
          oninput={typedP}
          onkeydown={key}
          onblur={() => setTimeout(() => (open = false), 150)}
          data-testid="film-player-input"
        />
        {#if open && rows}
          <ul id="film-player-opts" role="listbox" class="absolute top-full right-0 left-0 z-30 mt-1 max-h-80 overflow-auto rounded-md border border-line bg-surface shadow-lg" data-testid="film-player-opts">
            {#each opts as o, i (o.id)}
              <li
                id={`film-player-opt-${i}`}
                role="option"
                aria-selected={i === active}
                class="cursor-pointer px-3 py-2 text-sm {i === active ? 'bg-accent-soft' : 'hover:bg-raised'}"
                data-id={o.id}
                data-testid="film-player-opt"
                onmousedown={(e) => {
                  e.preventDefault();
                  choose(o);
                }}
              >
                <span class="font-semibold text-ink">{o.name}</span>
                <span class="text-ink-3">{[o.position, o.where].filter(Boolean).join(" · ")}</span>
              </li>
            {/each}
            <li
              id={`film-player-opt-${opts.length}`}
              role="option"
              aria-selected={active === opts.length}
              class="cursor-pointer border-t border-line px-3 py-2 text-sm text-ink-2 {active === opts.length ? 'bg-accent-soft' : 'hover:bg-raised'}"
              data-testid="film-player-astext"
              onmousedown={(e) => {
                e.preventDefault();
                asText();
              }}
            >
              Search titles, uploaders, opponents for “{pText.trim()}”
            </li>
          </ul>
        {/if}
      {/if}
    </div>

    {#if level === "nfl"}
      <label class="flex flex-col gap-1">
        <span class="ll-label">Week</span>
        <select
          class={sel}
          value={v.week === null || v.widened ? "all" : String(v.week)}
          onchange={(e) => onfilter({ week: e.currentTarget.value, auto: null })}
          data-testid="film-week"
        >
          <option value="all">All weeks</option>
          {#each F.weeks as w (w)}<option value={String(w)}>Week {w}{v.auto && v.week === w && !v.widened ? " (latest)" : ""}</option>{/each}
          {#if v.week !== null && !F.weeks.includes(v.week)}<option value={String(v.week)}>Week {v.week}</option>{/if}
        </select>
      </label>
      {#if v.week !== null && !v.widened}
        <button type="button" class="ll-control min-h-11 text-sm" onclick={() => onfilter({ week: "all", auto: null })} data-testid="film-all-weeks"
          >All weeks{#if allWeeks !== null && allWeeks !== undefined}<span class="tabnum" data-testid="film-all-weeks-count"> · {allWeeks}</span>{/if}</button
        >
      {/if}
    {:else}
      <label class="flex min-w-0 flex-col gap-1">
        <span class="ll-label">Opponent</span>
        <select class="{sel} max-w-52" value={v.opponent ?? ""} onchange={(e) => onfilter({ opponent: e.currentTarget.value || null })} data-testid="film-opponent">
          <option value="">Any opponent</option>
          {#each opponents as o (o.value)}<option value={o.value}>{o.label}</option>{/each}
          {#if v.opponent && !opponents.some((o) => o.value === v.opponent)}<option value={v.opponent}>{teamLabel(v.opponent)}</option>{/if}
        </select>
      </label>
    {/if}

    <!-- a phone only (a wrapper: .ll-control sets its own display) -->
    <span class="min-[801px]:hidden">
      <button
        type="button"
        class="ll-control min-h-11 text-sm"
        aria-expanded={more}
        aria-controls="film-more-filters"
        onclick={() => (more = !more)}
        data-testid="film-filters-toggle">Filters{secondaryN ? ` (${secondaryN})` : ""}</button
      >
    </span>
  </div>

  <div id="film-more-filters" class="flex-wrap items-end gap-2 {more ? 'flex' : 'hidden'} min-[801px]:flex" data-testid="film-more-filters">
    <label class="flex min-w-0 flex-1 basis-56 flex-col gap-1">
      <span class="ll-label">Search titles, uploaders, opponents</span>
      <input class={sel} type="search" placeholder="e.g. every target, Chargers" autocomplete="off" bind:value={qText} oninput={typedQ} data-testid="film-q" />
    </label>
    {#if level === "college"}
      <label class="flex flex-col gap-1">
        <span class="ll-label">Draft class</span>
        <select class={sel} value={v.classYear === null ? "" : String(v.classYear)} onchange={(e) => onfilter({ class_year: e.currentTarget.value || null })} data-testid="film-class">
          <option value="">Every class</option>
          {#each classes as o (o.value)}<option value={o.value}>{o.label}</option>{/each}
          {#if v.classYear !== null && !classes.some((o) => o.value === String(v.classYear))}<option value={String(v.classYear)}>{v.classYear}</option>{/if}
        </select>
      </label>
    {/if}
    <label class="flex flex-col gap-1">
      <span class="ll-label">{level === "college" ? "Performance season" : "Season"}</span>
      <select
        class={sel}
        value={v.season === null ? "" : String(v.season)}
        onchange={(e) => onfilter({ season: e.currentTarget.value || null, ...(level === "nfl" ? { week: "all", auto: null } : {}) })}
        data-testid="film-season"
      >
        <option value="">All seasons</option>
        {#each F.seasons as s (s)}<option value={String(s)}>{s}</option>{/each}
        {#if v.season !== null && !F.seasons.includes(v.season)}<option value={String(v.season)}>{v.season}</option>{/if}
      </select>
    </label>
    {#if level === "nfl"}
      <label class="flex flex-col gap-1">
        <span class="ll-label">Phase</span>
        <select class={sel} value={v.phase ?? ""} onchange={(e) => onfilter({ phase: e.currentTarget.value || null })} data-testid="film-phase">
          <option value="">Every phase</option>
          {#each PHASES as p (p.key)}<option value={p.key}>{p.label}</option>{/each}
        </select>
      </label>
    {:else}
      <label class="flex min-w-0 flex-col gap-1">
        <span class="ll-label">School</span>
        <select class="{sel} max-w-52" value={v.school ?? ""} onchange={(e) => onfilter({ school: e.currentTarget.value || null })} data-testid="film-school">
          <option value="">Every school</option>
          {#each schools as o (o.value)}<option value={o.value}>{o.label}</option>{/each}
          {#if v.school && !schools.some((o) => o.value === v.school)}<option value={v.school}>{v.school}</option>{/if}
        </select>
      </label>
    {/if}
    <label class="flex flex-col gap-1">
      <span class="ll-label">Position</span>
      <select class={sel} value={v.position ?? ""} onchange={(e) => onfilter({ position: e.currentTarget.value || null })} data-testid="film-position">
        <option value="">All</option>
        {#each F.positions as p (p)}<option value={p}>{p}</option>{/each}
        {#if v.position && !F.positions.includes(v.position)}<option value={v.position}>{v.position}</option>{/if}
      </select>
    </label>
    <label class="flex flex-col gap-1">
      <span class="ll-label">Coverage</span>
      <select class="{sel} max-w-52" value={v.coverage ?? ""} onchange={(e) => onfilter({ coverage: e.currentTarget.value || null })} data-testid="film-coverage">
        <option value="">Any coverage</option>
        {#each coverages as o (o.value)}<option value={o.value}>{o.label}</option>{/each}
        {#if v.coverage && !coverages.some((o) => o.value === v.coverage)}<option value={v.coverage}>{coverageName(v.coverage)}</option>{/if}
      </select>
    </label>
    <label class="flex flex-col gap-1">
      <span class="ll-label">Type</span>
      <select class={sel} value={v.type ?? ""} onchange={(e) => onfilter({ type: e.currentTarget.value || null })} data-testid="film-type">
        <option value="">All types</option>
        {#each TYPES as t (t.key)}<option value={t.key}>{t.label}</option>{/each}
      </select>
    </label>
    {#if F.channels.length || v.channel}
      <label class="flex min-w-0 flex-col gap-1">
        <span class="ll-label">Uploader</span>
        <select class="{sel} max-w-60" value={v.channel ?? ""} onchange={(e) => onfilter({ channel: e.currentTarget.value || null })} data-testid="film-channel">
          <option value="">Every uploader</option>
          {#each F.channels as c (c.channel_id)}<option value={c.channel_id}>{c.channel}</option>{/each}
          {#if v.channel && !F.channels.some((c) => c.channel_id === v.channel)}<option value={v.channel}>This uploader</option>{/if}
        </select>
      </label>
    {/if}
  </div>

  {#if chips.length}
    <ul class="flex flex-wrap gap-1.5" aria-label="Active filters" data-testid="film-chips">
      {#each chips as c (c.key)}
        <li>
          <button
            type="button"
            class="inline-flex min-h-9 items-center gap-1.5 rounded-full border border-accent bg-accent-soft px-3 text-sm font-semibold text-ink"
            aria-label={`Remove filter: ${c.label}`}
            onclick={() => (c.key === "player" ? onplayer(null, null) : onfilter(c.clear))}
            data-testid={`film-chip-${c.key}`}>{c.label} <span aria-hidden="true">✕</span></button
          >
        </li>
      {/each}
    </ul>
  {/if}
</form>
