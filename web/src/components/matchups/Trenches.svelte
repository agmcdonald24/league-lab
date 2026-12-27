<script lang="ts">
  // ---- TR-1 (docs/TRENCHES.md): In the Trenches, the running backs' second view: do the last few games still describe
  // the players who will block and defend this run game? The slate on the left (a picker on a phone), one offense in one
  // game on the right. The football is the public answer, the same for every manager; the roster overlay is asked apart
  // and only adds badges. Everything shown is in the URL (`tw tg offense tq tmine tchg`) except the what-if. A game, a
  // week or an offense is a step Back undoes; typing rewrites the entry in place.
  import { trenchesMinePath, trenchesPath, type TrMine, type TrRosterSlot, type TrSlate, type TrSlateRow } from "../../lib/api";
  import { kickoffWords } from "../../lib/rbwatch";
  import { isRef } from "../../lib/refleague";
  import { Remote } from "../../lib/remote.svelte";
  import { navigate, route, setParams } from "../../lib/router.svelte";
  import { teamLabel } from "../../lib/theme";
  import { askedRow, conflicts, defaultRow, isMine, otherSide, pairWords, passes, rowKey, STATE_WORDS, type TrFilters } from "../../lib/trenches";
  import TrenchesGame from "./TrenchesGame.svelte";
  import TrenchesSlate from "./TrenchesSlate.svelte";

  let { league, team, onauth }: { league: string; team: number | null; onauth: () => void } = $props();

  const params = $derived(route.current.params);
  const week = $derived(/^\d{1,2}$/.test(params.get("tw") ?? "") ? params.get("tw") : null);
  const tg = $derived(params.get("tg"));
  const offense = $derived(params.get("offense")?.toUpperCase() ?? null);

  // the football: before the DOM moves ($effect.pre), so a week that changed never shows the old one for a frame
  const slate = new Remote<TrSlate>();
  $effect.pre(() => slate.load(trenchesPath(week), onauth));
  const rows = $derived(slate.data?.rows ?? []);
  let weeks = $state<number[]>([]); // the picker keeps its weeks while another week loads
  $effect(() => {
    if (slate.data?.weeks?.length) weeks = slate.data.weeks;
  });
  const shownWeek = $derived(week ? Number(week) : (slate.data?.week ?? null));

  // the roster overlay: its own request, cleared the moment the league or the team changes
  const hasTeam = $derived(!isRef(league) && team !== null);
  const roster = new Remote<TrMine>();
  let late = $state(false); // the roster took too long: the first offense no longer waits for it
  $effect.pre(() => {
    roster.load(hasTeam ? trenchesMinePath(league, team!) : null, onauth);
    late = false;
    const t = setTimeout(() => (late = !settled), 2500);
    return () => clearTimeout(t);
  });
  const mine = $derived(new Map<string, TrRosterSlot>((hasTeam ? (roster.data?.players ?? []) : []).map((p) => [p.gsis_id, p.slot])));
  const settled = $derived(!hasTeam || !!roster.data || !!roster.error);

  // the filters
  let q = $derived(params.get("tq") ?? "");
  let timer: ReturnType<typeof setTimeout> | undefined;
  function onq() {
    clearTimeout(timer);
    timer = setTimeout(() => setParams({ tq: q.trim() || null }), 250);
  }
  $effect(() => () => clearTimeout(timer));
  const wantsMine = $derived(params.get("tmine") === "1");
  const filters = $derived<TrFilters>({ q, mine: wantsMine && hasTeam && !roster.error, changes: params.get("tchg") === "1" });
  const waitingMine = $derived(filters.mine && !roster.data);
  const matches = $derived(waitingMine ? [] : rows.filter((r) => passes(r, filters, mine)));
  const anyFilter = $derived(!!q.trim() || filters.mine || filters.changes);

  // the offense on screen: the one asked for while the filters keep it, else the default among those they do
  const asked = $derived(askedRow(rows, tg, offense));
  const current = $derived.by((): TrSlateRow | null => {
    if (asked.row && matches.includes(asked.row)) return asked.row;
    if (!asked.row && !settled && !late) return null; // a moment for the roster, so the first offense does not jump
    return defaultRow(matches, late ? new Map() : mine);
  });
  const waiting = $derived(!!slate.data && !current && (waitingMine || (!asked.row && !settled && !late)));

  /** A step in history: Back undoes it. The search typed a moment ago goes with it. */
  function push(updates: Record<string, string | null>) {
    clearTimeout(timer);
    // eslint-disable-next-line svelte/prefer-svelte-reactivity -- a scratch copy of the query string
    const qs = new URLSearchParams(location.search);
    for (const [k, v] of Object.entries({ tq: q.trim() || null, ...updates })) {
      if (v) qs.set(k, v);
      else qs.delete(k);
    }
    const href = `${location.pathname}?${qs.toString()}`;
    if (href !== location.pathname + location.search) navigate(href, { keepScroll: true });
  }
  const target = (r: TrSlateRow) => ({ tw: shownWeek != null ? String(shownWeek) : null, tg: r.game_id, offense: r.offense });

  let detail = $state<HTMLElement | null>(null);
  function pick(r: TrSlateRow) {
    push(target(r));
    // the list stays put beside it: bring the top of the game back when it had scrolled away
    if (detail && detail.getBoundingClientRect().top < 0) detail.scrollIntoView({ block: "start" });
  }

  let cleared = $state<{ key: string; href: string; words: string } | null>(null);
  const LABEL: Record<keyof TrFilters, string> = { q: "Search", mine: "My backs", changes: "Changes only" };
  function flip(r: TrSlateRow) {
    const other = otherSide(rows, r);
    if (!other) return;
    const off = conflicts(other, filters, mine);
    push({
      ...target(other),
      ...(off.includes("q") ? { tq: null } : {}),
      ...(off.includes("mine") ? { tmine: null } : {}),
      ...(off.includes("changes") ? { tchg: null } : {}),
    });
    cleared = off.length
      ? { key: rowKey(other), href: location.href, words: `${off.map((k) => LABEL[k]).join(" and ")} cleared to show the ${teamLabel(other.offense)} run game. Back brings ${off.length > 1 ? "them" : "it"} back.` }
      : null;
  }
  const notice = $derived(cleared && current && cleared.key === rowKey(current) && route.current && cleared.href === location.href ? cleared.words : null);

  const clearFilters = () => push({ tq: null, tmine: null, tchg: null });
  const reset = () => push({ tw: null, tg: null, offense: null, tq: null, tmine: null, tchg: null });
  const dirty = $derived(!!week || !!tg || !!offense || !!q.trim() || wantsMine || params.get("tchg") === "1");

  const optionWords = (r: TrSlateRow) => {
    const own = r.backs.filter((b) => mine.has(b.gsis_id)).map((b) => b.player_name);
    return `${pairWords(r)}${own.length ? ` · ★ ${own.join(", ")}` : ""} · ${r.state ? STATE_WORDS[r.state] : kickoffWords(r.kickoff_at)}`;
  };
  const isCurrentWeek = $derived(!!slate.data && slate.data.week === slate.data.current_week);
</script>

<section class="space-y-3" data-testid="trenches" aria-labelledby="trenches-h">
  <div class="space-y-3 rounded-lg border border-line bg-surface p-3 wide:p-4" style="box-shadow:var(--ll-shadow)">
    <div class="flex items-center justify-between gap-3">
      <h2 id="trenches-h" class="min-w-0 flex-1 text-xl font-bold tracking-tight">In the Trenches</h2>
      <label class="flex items-center gap-2 text-sm font-semibold">
        <span class="sr-only">Week</span>
        <select class="ll-input min-h-11 text-sm" value={shownWeek != null ? String(shownWeek) : ""} onchange={(e) => push({ tw: e.currentTarget.value, tg: null })} disabled={!weeks.length && shownWeek === null} data-testid="trenches-week">
          {#if shownWeek !== null && !weeks.includes(shownWeek)}<option value={String(shownWeek)}>Week {shownWeek}</option>{/if}
          {#each weeks as w (w)}<option value={String(w)}>Week {w}{w === slate.data?.current_week ? " · now" : ""}</option>{/each}
        </select>
      </label>
    </div>
    <div class="flex flex-wrap items-center gap-2">
      <label class="min-w-0 flex-1 basis-full sm:basis-56">
        <span class="sr-only">Search a team or a running back</span>
        <input type="search" class="ll-input min-h-11 w-full text-sm" placeholder="Team or running back" maxlength="40" autocomplete="off" bind:value={q} oninput={onq} data-testid="trenches-search" />
      </label>
      {#if hasTeam}
        <button type="button" class="ll-control px-3 text-sm" aria-pressed={wantsMine && !roster.error} disabled={!!roster.error} onclick={() => push({ tmine: wantsMine ? null : "1" })} data-testid="trenches-mine">My backs</button>
      {/if}
      <button type="button" class="ll-control px-3 text-sm" aria-pressed={filters.changes} onclick={() => push({ tchg: filters.changes ? null : "1" })} data-testid="trenches-changes">Changes only</button>
      <button type="button" class="ll-control px-3 text-sm" disabled={!dirty} onclick={reset} data-testid="trenches-reset">Reset</button>
    </div>
    {#if hasTeam && roster.error}
      <p class="flex flex-wrap items-center gap-x-3 text-sm text-ink-2" data-testid="trenches-mine-error">
        <span>Your roster did not load, so your backs are not marked.</span>
        <button type="button" class="min-h-11 font-semibold text-accent underline underline-offset-2" onclick={() => roster.retry()}>Try again</button>
      </p>
    {/if}
  </div>

  {#if slate.error && !slate.data}
    <div class="ll-error space-y-3" role="alert" data-testid="trenches-error">
      <p>{slate.error}</p>
      <div class="flex flex-wrap gap-2">
        <button type="button" class="ll-control" onclick={() => slate.retry()} data-testid="trenches-retry">Try again</button>
        {#if week}<button type="button" class="ll-control" onclick={reset}>Go to this week</button>{/if}
      </div>
    </div>
  {:else if !slate.data}
    {@render skeleton("Loading the week…")}
  {:else if slate.data.status !== "ready" || rows.length === 0}
    <div class="ll-empty space-y-3" role="status" data-testid="trenches-notice" data-status={slate.data.status}>
      <p>{slate.data.notice ?? (slate.data.status === "missing" ? "The line and front data for this week is not available." : `No games in week ${slate.data.week}.`)}</p>
      {#if !isCurrentWeek}<button type="button" class="ll-control" onclick={reset}>Go to this week</button>{/if}
    </div>
  {:else if waiting}
    {@render skeleton("Checking your roster…")}
  {:else if !current}
    <div class="ll-empty space-y-3" role="status" data-testid="trenches-empty">
      <p>
        {#if filters.mine && mine.size === 0}Your roster is empty, so there are no backs to show.
        {:else if filters.mine && !rows.some((r) => isMine(r, mine))}None of the backs on your roster has a game in week {slate.data.week}.
        {:else if filters.changes && !filters.mine && !q.trim()}No line or front changes are known for week {slate.data.week}.
        {:else}No offense in week {slate.data.week} fits these filters.{/if}
      </p>
      <button type="button" class="ll-control" onclick={clearFilters} data-testid="trenches-clear">Clear filters</button>
    </div>
  {:else}
    {#if asked.missing}
      <p class="ll-warning text-sm" role="status" data-testid="trenches-no-game">{asked.missing} {offense ? "has no game in" : "is not in"} week {slate.data.week}. Showing {pairWords(current)}.</p>
    {/if}
    <div class="grid grid-cols-1 gap-3 wide:grid-cols-[15.5rem_minmax(0,1fr)] wide:items-start">
      <!-- a phone: one labeled picker for the whole slate -->
      <label class="block wide:hidden">
        <span class="ll-label mb-1 block">Offense and game <span class="tabnum">({matches.length}{anyFilter ? ` of ${rows.length}` : ""})</span></span>
        <select
          class="ll-input min-h-12 w-full text-base font-semibold"
          value={rowKey(current)}
          onchange={(e) => {
            const r = matches.find((x) => rowKey(x) === e.currentTarget.value);
            if (r) pick(r);
          }}
          data-testid="trenches-picker"
        >
          {#each matches as r (rowKey(r))}<option value={rowKey(r)}>{optionWords(r)}</option>{/each}
        </select>
      </label>
      <div class="hidden wide:block">
        <TrenchesSlate rows={matches} total={rows.length} {mine} currentKey={rowKey(current)} onpick={pick} />
      </div>
      <div class="min-w-0 scroll-mt-3" bind:this={detail}>
        {#if notice}<p class="mb-3 rounded-md border border-line bg-raised px-3 py-2 text-sm text-ink-2" role="status" data-testid="trenches-cleared">{notice}</p>{/if}
        {#key rowKey(current)}
          <TrenchesGame row={current} {mine} {onauth} slateSnapshot={slate.data.snapshot_id} onflip={() => current && flip(current)} canFlip={!!otherSide(rows, current)} onstale={() => slate.retry()} />
        {/key}
      </div>
    </div>
    {#if slate.data.words}<p class="text-xs leading-snug text-ink-3" data-testid="trenches-words">{slate.data.words}</p>{/if}
  {/if}
</section>

{#snippet skeleton(words: string)}
  <div class="grid grid-cols-1 gap-3 wide:grid-cols-[15.5rem_minmax(0,1fr)]" role="status" data-testid="trenches-loading">
    <span class="sr-only">{words}</span>
    <div class="hidden space-y-2 wide:block">{#each [0, 1, 2, 3, 4, 5] as i (i)}<div class="ll-skel h-20"></div>{/each}</div>
    <div class="space-y-3"><div class="ll-skel h-12 wide:hidden"></div><div class="ll-skel h-32"></div><div class="ll-skel h-64"></div></div>
  </div>
{/snippet}
