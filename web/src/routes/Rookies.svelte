<script lang="ts">
  // ---- DY-5: this year's NFL rookies for the league that is open (GET /api/rookies; api/league_lab_api/rookies.py;
  // the rules src/league_lab/rookie_board.py; docs/DYNASTY.md § "Rookie rankings").
  // The list is FantasyPros's rookie expert consensus as DynastyProcess publishes it: ONE list for every league (the
  // source has no superflex or scoring-specific rookie list), so the order never changes with the league. What changes
  // is what the league can do with a rookie:
  //   redraft          opens on the confirmed free agents; a row says what a claim would do to the lineup, from the
  //                    waiver engine's own answer (GET /api/waivers), and links to Waivers with him selected
  //   dynasty / keeper opens on your rookies and the free ones worth a stash; a row says where he was taken in this
  //                    league's own rookie draft, who has him, his roster slot and today's market value
  //   no league        the list alone, and one invitation to open a league
  // Every part that depends on something outside the list (ownership, the draft, the lineups, the waiver engine, a
  // value history) says "unavailable" with its reason when it cannot be read; none of them is ever shown as zero.
  // Next year's class (the college prospects) is the Prospects screen: the two are never mixed in one table.
  import { decisionPaths, rookiesPath, type Rookie, type Rookies, type Waivers } from "../lib/api";
  import { slotLabel } from "../lib/decisions";
  import type { LeagueOption } from "../lib/leagues";
  import { openPane } from "../lib/pane.svelte";
  import { isRef } from "../lib/refleague";
  import { Remote } from "../lib/remote.svelte";
  import { route, setParams } from "../lib/router.svelte";
  import { positionColor, teamLabel } from "../lib/theme";
  import Card from "../components/Card.svelte";
  import Chips from "../components/Chips.svelte";
  import ErrorCard from "../components/ErrorCard.svelte";
  import ScreenHead from "../components/ScreenHead.svelte";

  let { league, team, onauth }: { options: LeagueOption[]; league: string; team: number | null; onauth: () => void } = $props();

  const POSITIONS = [
    { key: "ALL", label: "All" },
    { key: "QB", label: "QB" },
    { key: "RB", label: "RB" },
    { key: "WR", label: "WR" },
    { key: "TE", label: "TE" },
  ];
  type Who = "all" | "stash" | "free" | "mine" | "rostered" | "unmatched";
  const WHO: Who[] = ["all", "stash", "free", "mine", "rostered", "unmatched"];
  const param = (k: string) => route.current.params.get(k);
  const pos = $derived(POSITIONS.some((p) => p.key === param("position")) ? (param("position") as string) : "ALL");
  const showAll = $derived(param("all") === "1");
  const q = $derived((param("q") ?? "").trim().toLowerCase());
  // the class is explicit: once the screen has loaded, the URL names it, and the API is asked for that class by year
  const classParam = $derived(/^\d{4}$/.test(param("class") ?? "") ? Number(param("class")) : null);
  const noLeague = $derived(isRef(league));

  const r = new Remote<Rookies>();
  const path = $derived(rookiesPath(league, noLeague ? null : team, classParam));
  $effect(() => r.load(path, onauth, true));
  // ownership is one league's: an answer for another league (a slow one, after a switch) is never shown
  const d = $derived(r.data && r.data.league_id === league && (classParam === null || r.data.class_year === classParam || !r.data.available) ? r.data : null);
  const ready = $derived(d !== null && d.available);
  $effect(() => {
    if (ready && d?.class_year && classParam === null) setParams({ class: String(d.class_year) });
  });

  const format = $derived(d?.league_format ?? null);
  const dynasty = $derived(format === "dynasty" || format === "keeper");
  const redraft = $derived(format === "redraft");
  const you = $derived(d?.you ?? null);
  // the default view follows the league: redraft → who can be claimed; dynasty → mine and the free stashes; else the list
  const whoDefault: Who = $derived(!d?.ownership ? "all" : redraft ? "free" : you ? "stash" : "free");
  const who: Who = $derived(d?.ownership && WHO.includes(param("who") as Who) && (you || !["mine", "stash"].includes(param("who") ?? "")) ? (param("who") as Who) : whoDefault);
  const pick = (k: Who) => setParams({ who: k, all: null });

  // ONE predicate: the label the API put on the row (rookie_board.availability). The filters and the counts both read it.
  const passes = (x: Rookie, k: Who) =>
    k === "all" ? true : k === "free" ? x.availability === "free" : k === "unmatched" ? x.availability === "identity_unresolved" : k === "rostered" ? x.availability === "rostered" : k === "mine" ? x.yours === true : x.yours === true || x.availability === "free";
  const inPos = $derived((d?.rows ?? []).filter((x) => pos === "ALL" || x.position === pos));
  // a search looks through the whole class: whatever the filter, a rookie can be found by name
  const found = $derived(q ? (d?.rows ?? []).filter((x) => x.name.toLowerCase().includes(q) || (x.team ?? "").toLowerCase() === q) : null);
  const rows = $derived(found ?? (who === "stash" ? [...inPos.filter((x) => x.yours), ...inPos.filter((x) => !x.yours && x.availability === "free")] : inPos.filter((x) => passes(x, who))));
  const count = (list: Rookie[], k: Rookie["availability"]) => list.filter((x) => x.availability === k).length;
  const tally = $derived({
    free: count(inPos, "free"),
    rostered: count(inPos, "rostered"),
    unmatched: count(inPos, "identity_unresolved"),
    unread: count(inPos, "data_unavailable"),
    mine: inPos.filter((x) => x.yours).length,
    total: inPos.length,
  });
  const LIMIT = 40;
  const shown = $derived(showAll || found ? rows : rows.slice(0, LIMIT));
  // in the "mine + available" view the two groups are headed; the first free row carries the second heading
  const firstFree = $derived(who === "stash" && !found ? (shown.find((x) => !x.yours)?.fp_id ?? null) : null);

  // ---- redraft: what a claim would do, from the waiver engine's own answer for this team (never recomputed here)
  const w = new Remote<Waivers>();
  const wantWaivers = $derived(ready && redraft && team !== null && !noLeague);
  $effect(() => w.load(wantWaivers && team !== null ? decisionPaths.waivers(league, team) : null, onauth));
  const wd = $derived(w.data && w.data.league_id === league && w.data.roster_id === team ? w.data : null);
  const moveFor = (x: Rookie) => (wd && x.sleeper_id ? (wd.moves.find((m) => m.add.sleeper_id === x.sleeper_id && m.is_best_drop !== false) ?? wd.moves.find((m) => m.add.sleeper_id === x.sleeper_id) ?? null) : null);
  const faFor = (x: Rookie) => (wd && x.sleeper_id ? (wd.free_agents.find((f) => f.sleeper_id === x.sleeper_id) ?? null) : null);
  const waiversHref = (x: Rookie) => `/waivers?league=${encodeURIComponent(league)}${team !== null ? `&team=${team}` : ""}&add=${encodeURIComponent(x.sleeper_id ?? "")}`;
  const pct = (v: number | null | undefined) => (v == null ? null : `${Math.round(v * 100)}%`);
  const signed = (v: number) => `${v > 0 ? "+" : ""}${v.toFixed(1)}`;

  let expanded = $state<string | null>(null);
  const fmtEcr = (v: number | null) => (v === null ? "—" : Number.isInteger(v) ? String(v) : v.toFixed(1));
  const range = (x: Rookie) => (x.best !== null && x.worst !== null ? `${x.best}–${x.worst}` : "not published");
  const num = (v: number) => v.toLocaleString("en-US");
  const SLOT_WORDS = { starter: "in the lineup", bench: "on the bench", taxi: "on the taxi squad", reserve: "on injured reserve" } as const;
  const ownerWords = (x: Rookie) => (x.yours ? "yours" : x.availability === "rostered" ? (x.rostered_by_team ?? "rostered") : (x.availability_words ?? ""));
  // the one line under a row: what this league can do with him next (the same rookie reads differently per league)
  const nextLine = (x: Rookie): string => {
    if (!d?.ownership) return "";
    if (x.availability === "identity_unresolved" || x.availability === "data_unavailable") return x.availability_words ?? "";
    if (redraft) {
      if (x.yours) return `Yours${x.roster_slot ? `, ${SLOT_WORDS[x.roster_slot]}` : ""}`;
      if (x.availability === "rostered") return `Rostered by ${x.rostered_by_team ?? "another team"}`;
      const m = moveFor(x);
      if (m) return m.weekly_gain > 0 ? `Free agent · a claim adds ${signed(m.weekly_gain)} this week` : m.horizon_gain > 0 ? `Free agent · a claim adds ${signed(m.horizon_gain)} over the coming weeks, nothing this week` : "Free agent · a claim would not change your lineup";
      return "Free agent · compare in Waivers";
    }
    const slot = x.roster_slot ? `, ${SLOT_WORDS[x.roster_slot]}` : "";
    if (x.yours) return `Yours${slot}${x.stage_label ? ` · ${x.stage_label}` : ""}`;
    if (x.availability === "rostered") return `${x.rostered_by_team ?? "Rostered"}${slot}`;
    return dynasty ? "Free agent · a stash costs a roster spot" : "Free agent";
  };
  const open = (x: Rookie) => {
    if (x.gsis_id) openPane(x.gsis_id);
  };
  const leagueQs = $derived(`league=${encodeURIComponent(league)}${team !== null && !noLeague ? `&team=${team}` : ""}`);
  const nextClass = $derived(d?.class_year ? d.class_year + 1 : null);
  const whoWords: Record<Who, string> = { all: "the full board", stash: "your rookies, then the free agents", free: "confirmed free agents", mine: "your rookies", rostered: "rostered rookies", unmatched: "rookies not matched to a Sleeper player" };
</script>

<main class="space-y-4" data-testid="rookies">
  <ScreenHead eyebrow="Research / Rookies" title={d?.class_title ?? "NFL rookies"} testid="rookies-head">
    {#if ready && d}
      <p class="ll-context" data-testid="rookies-meta">
        {d.stage === "pre_draft" ? "Before the NFL draft" : "After the NFL draft"} · {d.source.name}, from FantasyPros · {d.source.date_words ?? "date unknown"}{d.archived ? " · the kept copy: the source has moved on to the next class" : ""}
      </p>
    {/if}
    {#snippet answer()}
      {#if ready && d}
        <span data-testid="rookies-answer">
          {d.n_rookies} rookies in the experts' consensus order.
          {#if noLeague}
            The same list for every league.
          {:else if !d.ownership || d.ownership_readable === false}
            {d.ownership_unreadable_words ?? "This league's rosters are not readable"}, so who has each rookie is unknown.
          {:else if redraft}
            {d.counts?.free ?? "—"} are confirmed free agents in {d.league_name}: the ones you could claim this week.
          {:else}
            In {d.league_name}{you ? ` you have ${you.n}` : ""}{you ? ";" : ","} {d.counts?.free ?? "—"} are confirmed free agents you could stash.
          {/if}
        </span>
      {:else if d && !d.available}
        <span data-testid="rookies-answer">{d.words}</span>
      {:else}
        This year's NFL rookies in the experts' consensus order, and what your league can do with each.
      {/if}
    {/snippet}
  </ScreenHead>

  {#if r.failure && !d}
    <ErrorCard failure={r.failure} onretry={() => r.retry()} />
  {:else if d && !d.available}
    <Card testid="rookies-unavailable">
      <p class="text-base text-ink-2">{d.words}</p>
      {#if d.reason === "class_not_available" && d.classes}
        <p class="mt-2 text-sm text-ink-2" data-testid="rookies-other-classes">
          {#each [...new Set([d.classes.on_feed, ...d.classes.archived].filter((y): y is number => y != null))] as y (y)}
            <a class="ll-link mr-3" href={`/rookies?${leagueQs}&class=${y}`}>{y} NFL rookies</a>
          {/each}
          {#if d.class_year}<a class="ll-link" href={`/prospects?${leagueQs}&class=${d.class_year}`}>{d.class_year} college prospects</a>{/if}
        </p>
      {:else}
        <p class="mt-1 text-sm text-ink-3">The board is read from {d.source.name} once a day; the last copy is used when the read fails. None has been read yet.</p>
      {/if}
    </Card>
  {:else if !ready}
    <div class="space-y-3" aria-label="Loading" data-testid="loading"><div class="ll-skel h-20"></div><div class="ll-skel h-64"></div></div>
  {:else if d}
    <!-- two classes, two screens: this year's NFL rookies here, next year's college prospects on their own screen -->
    <nav class="flex flex-wrap gap-2 text-sm" aria-label="Class" data-testid="rookies-classes">
      <span class="rounded-full bg-accent px-3 py-1 font-semibold text-on-accent" aria-current="page" data-testid="class-current">{d.class_year} NFL rookies</span>
      {#if nextClass}<a class="rounded-full border border-line px-3 py-1 font-semibold text-ink-2" href={`/prospects?${leagueQs}&class=${nextClass}`} data-testid="class-next">{nextClass} college prospects →</a>{/if}
    </nav>

    {#if d.board}
      <p class="text-sm text-ink-2" data-testid="rookies-board">
        <span class="font-semibold text-ink">{d.board.common_source ? "One common list." : "This league's list."}</span>
        {d.board.words}
        {#if !noLeague}<span data-testid="rookies-scoring">Your league: {d.board.league_scoring_label}. The order below is the same in every format.</span>{/if}
      </p>
    {/if}

    {#if noLeague}
      <!-- no league open: the research is the same; one invitation, nothing else changes -->
      <p class="rounded-lg border border-line bg-surface p-inset text-sm text-ink-2" data-testid="rookies-invite">
        This is the same for every league. <a class="ll-link" href="/leagues" data-testid="invite-open">Open your league</a> to see who is a free agent there and which rookies are yours.
      </p>
    {/if}

    <div class="space-y-4 wide:grid wide:grid-cols-[1.7fr_1fr] wide:items-start wide:gap-4 wide:space-y-0">
      <Card title={found ? "Search" : who === "all" ? "The full board" : who === "stash" ? "Your rookies and the available stashes" : who === "free" ? "Available" : who === "mine" ? "Your rookies" : who === "rostered" ? "Rostered" : "Not matched"} testid="rookies-list">
        <div class="mb-3 flex flex-wrap items-end gap-x-6 gap-y-2">
          <label class="min-w-0 grow sm:max-w-xs">
            <span class="ll-label mb-1 block">Find a rookie</span>
            <input type="search" class="ll-input min-h-11 w-full rounded-md border border-line-strong bg-page px-3 text-base text-ink" placeholder="Name, or NFL team (DEN)" value={param("q") ?? ""} oninput={(e) => setParams({ q: e.currentTarget.value || null })} data-testid="rookies-search" />
          </label>
          <div>
            <div class="ll-label mb-1">Position</div>
            <Chips items={POSITIONS} current={pos} label="Position" testid="rookies-pos" onpick={(k) => setParams({ position: k === "ALL" ? null : k, all: null })} />
          </div>
        </div>

        {#if d.ownership}
          <!-- the counts ARE the filters: each reads the row's one label, and the four parts always sum to the class -->
          <div class="mb-2" data-testid="rookies-counts" data-free={tally.free} data-rostered={tally.rostered} data-unmatched={tally.unmatched} data-unread={tally.unread} data-mine={you ? tally.mine : undefined} data-total={tally.total}>
            <div class="ll-label mb-1">In {d.ownership_league?.league_name ?? d.league_name}{pos === "ALL" ? "" : `, ${pos}`}</div>
            <div class="flex flex-wrap gap-1.5">
              {#snippet chip(k: Who, n: number | null, label: string)}
                <button type="button" class="rounded-full border px-2.5 py-1 text-sm {who === k && !found ? 'border-accent bg-accent font-semibold text-on-accent' : 'border-line text-ink-2'}" aria-pressed={who === k && !found} data-testid={`rookies-who-${k}`} onclick={() => pick(k)}>
                  {#if n !== null}<span class="tabnum font-bold">{n}</span>{/if}
                  {label}
                </button>
              {/snippet}
              {#if you && dynasty}{@render chip("stash", null, "Mine + available")}{/if}
              {#if you}{@render chip("mine", tally.mine, tally.mine === 1 ? "your rookie" : "your rookies")}{/if}
              {@render chip("free", tally.free, "available")}
              {@render chip("rostered", tally.rostered, "rostered")}
              {#if tally.unmatched}{@render chip("unmatched", tally.unmatched, "not matched")}{/if}
              {@render chip("all", tally.total, "full board")}
            </div>
            <p class="mt-1.5 text-xs text-ink-3">
              {tally.free} available + {tally.rostered} rostered + {tally.unmatched} not matched{tally.unread ? ` + ${tally.unread} unreadable` : ""} = {tally.total}.
              {#if tally.unmatched}Nobody checked a roster for an unmatched rookie, so he is never counted as available.{/if}
              {#if d.ownership_readable === false}{d.ownership_unreadable_words}: ownership is unknown, not empty.{/if}
            </p>
          </div>
        {/if}

        <p class="mb-2 text-sm text-ink-3" data-testid="rookies-showing">
          {#if found}
            {found.length} of all {d.n_rookies} rookies match "{param("q")}" (a search looks through the full board, whatever the filter).
          {:else}
            Showing {whoWords[who]}{pos === "ALL" ? "" : ` at ${pos}`}: {rows.length}. The # is each rookie's place on the full board, so a filtered list skips numbers.
          {/if}
        </p>

        <div class="divide-y divide-line">
          <!-- both numeric columns are named at every width -->
          <div class="grid grid-cols-[2rem_1fr_3.75rem_1.75rem] gap-2 pb-1.5 sm:grid-cols-[2rem_1fr_3.75rem_4.5rem_1.75rem]" data-testid="rookies-colhead">
            <span class="ll-label" title={d.board?.rank_words.row}>#</span><span class="ll-label">Rookie</span><span class="ll-label text-right" title={d.board?.rank_words.avg}>Avg rank</span><span class="ll-label hidden text-right sm:block" title={d.board?.rank_words.range}>Range</span><span></span>
          </div>
          {#each shown as x (x.fp_id)}
            {@const isOpen = expanded === x.fp_id}
            {#if who === "stash" && !found && x.yours && x.fp_id === shown[0]?.fp_id}
              <div class="ll-label py-1.5" data-testid="rk-group">Your rookies ({tally.mine})</div>
            {/if}
            {#if firstFree === x.fp_id}
              <div class="ll-label py-1.5" data-testid="rk-group">Available stashes ({tally.free}): free agents, in board order</div>
            {/if}
            <div class="py-1.5" data-testid="rk-row" data-you={x.yours || undefined} data-availability={x.availability ?? undefined} data-name={x.name}>
              <div class="grid grid-cols-[2rem_1fr_3.75rem_1.75rem] items-center gap-x-2 sm:grid-cols-[2rem_1fr_3.75rem_4.5rem_1.75rem]">
                <span class="tabnum text-sm font-bold text-ink-3">{x.rank}</span>
                <svelte:element this={x.gsis_id ? "button" : "span"} type={x.gsis_id ? "button" : undefined} class="min-w-0 text-left" onclick={x.gsis_id ? () => open(x) : undefined} title={x.gsis_id ? "Open his card" : undefined} role={x.gsis_id ? undefined : "presentation"}>
                  <span class="block truncate text-sm font-semibold {x.yours ? 'text-accent' : 'text-ink'}">{x.name}</span>
                  <span class="block truncate text-xs text-ink-3"><span class="font-bold" style="color:{positionColor(x.position)}">{x.position}{x.pos_rank}</span> · {teamLabel(x.team) ?? "no team yet"}</span>
                </svelte:element>
                <span class="tabnum text-right text-sm font-bold text-ink">{fmtEcr(x.ecr)}</span>
                <span class="tabnum hidden text-right text-sm text-ink-2 sm:block">{x.best !== null && x.worst !== null ? range(x) : "—"}</span>
                <button type="button" class="justify-self-end rounded p-1 text-ink-3" aria-expanded={isOpen} aria-label={`${isOpen ? "Hide" : "Show"} details for ${x.name}`} data-testid="rk-expand" onclick={() => (expanded = isOpen ? null : x.fp_id)}>{isOpen ? "▾" : "▸"}</button>
              </div>
              {#if d.ownership}
                <p class="ml-10 truncate text-xs {x.yours ? 'font-semibold text-accent' : 'text-ink-3'}" data-testid="rk-next">{nextLine(x)}</p>
              {/if}
              {#if isOpen}
                <div class="ml-10 mt-1.5 space-y-1.5 rounded-lg bg-page p-2 text-sm text-ink-2" data-testid="rk-detail">
                  <p data-testid="rk-range">
                    <span class="font-semibold text-ink">Experts' range:</span>
                    {#if x.best !== null && x.worst !== null}best {x.best}, worst {x.worst}{x.sd !== null ? ` (standard deviation ${x.sd.toFixed(1)})` : ""}. Average {fmtEcr(x.ecr)}, row {x.rank} of {d.n_rookies}.{:else}not published for him.{/if}
                  </p>
                  {#if d.ownership}
                    <p data-testid="rk-owner"><span class="font-semibold text-ink">In {d.ownership_league?.league_name ?? d.league_name}:</span> {ownerWords(x)}{x.roster_slot ? `, ${SLOT_WORDS[x.roster_slot]}` : ""}.{x.availability_reason ? ` ${x.availability_reason}` : ""}</p>
                  {/if}
                  {#if d.ownership && redraft}
                    {@const slots = d.eligible_slots?.[x.position as "QB" | "RB" | "WR" | "TE"] ?? null}
                    <p data-testid="rk-slots"><span class="font-semibold text-ink">Lineup spots he can fill here:</span> {slots ? (slots.length ? slots.map(slotLabel).join(", ") : "none in this league's lineup") : "unavailable (the league's lineup spots were not read)"}.</p>
                    {#if x.availability === "free"}
                      {@const m = moveFor(x)}
                      {@const fa = faFor(x)}
                      {#if team === null}
                        <p data-testid="rk-claim" data-available="false"><span class="font-semibold text-ink">What a claim would do:</span> unavailable until you pick your team.</p>
                      {:else if w.failure}
                        <p data-testid="rk-claim" data-available="false">
                          <span class="font-semibold text-ink">What a claim would do:</span> unavailable, the waiver engine did not answer ({w.failure.words})
                          <button type="button" class="ll-link" data-testid="rk-claim-retry" onclick={() => w.retry()}>Try again</button>
                        </p>
                      {:else if !wd}
                        <p data-testid="rk-claim" data-available="pending"><span class="font-semibold text-ink">What a claim would do:</span> asking the waiver engine…</p>
                      {:else}
                        <p data-testid="rk-opportunity" data-available={fa ? "true" : "false"}>
                          <span class="font-semibold text-ink">Recent opportunity:</span>
                          {#if fa}
                            {pct(fa.snap_pct_l3) ?? "snaps unavailable"}{pct(fa.snap_pct_l3) ? " of snaps" : ""}, {pct(fa.target_share_l3) ?? "target share unavailable"}{pct(fa.target_share_l3) ? " of targets" : ""} over his last three games{fa.games_played != null ? ` (${fa.games_played} played)` : ""}.
                          {:else}
                            unavailable: he is not among the {wd.free_agents.length} free agents the waiver engine returned.
                          {/if}
                        </p>
                        {#if m}
                          <p data-testid="rk-claim" data-available="true">
                            <span class="font-semibold text-ink">What a claim would do (week {wd.week ?? "—"}):</span>
                            {#if m.lineup_before !== null && m.lineup_after !== null}your lineup goes from {m.lineup_before.toFixed(1)} to {m.lineup_after.toFixed(1)} ({signed(m.weekly_gain)}){:else}{signed(m.weekly_gain)} this week{/if}; {signed(m.horizon_gain)} over the engine's horizon.
                            Starter displaced: {m.displaced ? `${m.displaced.player_name}${m.displaced.slot ? ` (${slotLabel(m.displaced.slot)})` : ""}` : "none"}.
                            The drop: {m.drop ? `${m.drop.player_name} (${m.drop.position})` : m.open_roster_spots ? "none needed, you have an open spot" : "none found"}.
                          </p>
                        {:else}
                          <p data-testid="rk-claim" data-available="false">
                            <span class="font-semibold text-ink">What a claim would do:</span> unavailable here. The waiver engine returned its best {wd.moves.length} of {wd.total_moves} moves and he is not in them; that is not the same as no gain.
                          </p>
                        {/if}
                      {/if}
                      {#if x.sleeper_id}<a class="ll-link font-semibold" href={waiversHref(x)} data-testid="rk-waivers">Compare in Waivers →</a>{/if}
                    {/if}
                  {:else if d.ownership}
                    <p data-testid="rk-selection" data-available={d.selections?.available ? "true" : "false"}>
                      <span class="font-semibold text-ink">Taken in this league:</span>
                      {#if !d.selections?.available}
                        unavailable. {d.selections?.words ?? "This league's rookie draft was not read."}
                      {:else if x.original_selection}
                        pick {x.original_selection.label} of the {x.original_selection.season} draft{x.original_selection.team ? `, by ${x.original_selection.team}` : ""}{x.original_selection.is_keeper ? " (a keeper)" : ""}.
                      {:else}
                        not picked in the {d.selections.season} draft.
                      {/if}
                    </p>
                    {#if x.availability === "rostered"}
                      <p data-testid="rk-stage" data-available={x.usage ? "true" : "false"}>
                        <span class="font-semibold text-ink">Role in this league:</span>
                        {#if x.usage}
                          started {x.usage.starts} of the {x.usage.weeks_rostered} scored weeks he was rostered ({x.usage.started_points.toFixed(1)} points while started){x.stage_label ? `: ${x.stage_label}` : ". Too few weeks to call him a contributor or a development player"}.
                        {:else}
                          unavailable. {d.lineups?.words ?? "This league's lineups were not read."} No contributor or development label is given without them.
                        {/if}
                      </p>
                    {/if}
                  {/if}
                  {#if d.ownership && !redraft}
                    <p data-testid="rk-value" data-available={x.value !== null ? "true" : "false"}>
                      <span class="font-semibold text-ink">Market value:</span>
                      {#if !d.market?.available}
                        unavailable. {d.market?.words ?? ""}
                      {:else if x.value !== null}
                        {num(x.value)} ({d.market.source}, {d.market.flavour_words}, {d.market.date_words ?? "date unknown"}).
                      {:else}
                        not priced by {d.market.source}.
                      {/if}
                      <span data-testid="rk-movement" data-available={d.market?.movement.available ? "true" : "false"}>{d.market?.movement.words ?? ""}</span>
                    </p>
                  {/if}
                  {#if x.gsis_id}
                    <button type="button" class="ll-link font-semibold" onclick={() => open(x)} data-testid="rk-card">Open his card</button>
                  {:else}
                    <p class="text-xs text-ink-3">No card yet: the id table does not know him.</p>
                  {/if}
                </div>
              {/if}
            </div>
          {/each}
        </div>
        {#if rows.length > shown.length}
          <button type="button" class="mt-3 text-sm font-semibold text-accent" data-testid="rookies-more" onclick={() => setParams({ all: "1" })}>Show all {rows.length}</button>
        {:else if !rows.length}
          <p class="ll-empty" data-testid="rookies-empty">
            {found ? "No rookie in this class matches." : who === "mine" ? "None of this class is on your roster." : who === "free" || who === "stash" ? (tally.unread ? "This league's rosters could not be read, so nobody is confirmed free." : "No confirmed free agent here.") : "No rookie matches."}
          </p>
        {/if}
      </Card>

      <div class="space-y-4">
        {#if d.ownership && !noLeague}
          <Card title={redraft ? "In a redraft league" : "In a dynasty league"} testid="rookies-format">
            {#if redraft}
              <ul class="space-y-2 text-sm text-ink-2">
                <li><span class="font-semibold text-ink">Only this season counts.</span> The screen opens on the rookies you could claim today. Open a row for what the claim would do to your lineup, then compare him in Waivers.</li>
                <li><span class="font-semibold text-ink">The rank is a dynasty rank.</span> The experts order rookies for their whole careers, so a high rank is not a promise of points this week. The waiver engine's numbers are the ones priced for your lineup.</li>
                <li data-testid="rookies-waiver-state">
                  <span class="font-semibold text-ink">Lineup numbers:</span>
                  {#if team === null}unavailable until you pick your team.{:else if w.failure}unavailable, the waiver engine did not answer. <button type="button" class="ll-link" onclick={() => w.retry()}>Try again</button>{:else if !wd}loading…{:else}from the waiver engine for week {wd.week ?? "—"} (its best {wd.moves.length} of {wd.total_moves} moves).{/if}
                </li>
              </ul>
            {:else}
              <ul class="space-y-2 text-sm text-ink-2">
                <li><span class="font-semibold text-ink">Yours first, then the stashes.</span> The screen opens on your rookies and the free agents still on the board. The full board is one tap away.</li>
                <li data-testid="rookies-selections-state"><span class="font-semibold text-ink">Where each was taken:</span> {d.selections?.available ? `from this league's ${d.selections.season} rookie draft (${d.selections.n} of this class picked).` : `unavailable. ${d.selections?.words ?? ""}`}</li>
                <li data-testid="rookies-lineups-state"><span class="font-semibold text-ink">Contributor or development:</span> {d.lineups?.available ? (d.lineups.rule_words ?? "") : `unavailable. ${d.lineups?.words ?? ""}`}</li>
                <li data-testid="rookies-movement-state"><span class="font-semibold text-ink">Market movement:</span> {d.market?.available ? d.market.movement.words : `unavailable. ${d.market?.words ?? ""}`}</li>
                <li data-testid="rookies-labels-state"><span class="font-semibold text-ink">Hold, watch or trade:</span> {d.action_labels?.words ?? "not offered."}</li>
              </ul>
            {/if}
          </Card>
        {/if}
        <details class="rounded-xl border border-line bg-surface p-inset" data-testid="rookies-howto" open={!d.ownership || undefined}>
          <summary class="cursor-pointer text-sm font-semibold text-ink">How to read the numbers</summary>
          <ul class="mt-2 space-y-2 text-sm text-ink-2">
            {#if d.board}
              <li data-testid="howto-row"><span class="font-semibold text-ink">#.</span> {d.board.rank_words.row}</li>
              <li data-testid="howto-avg"><span class="font-semibold text-ink">Avg rank.</span> {d.board.rank_words.avg}</li>
              <li data-testid="howto-range"><span class="font-semibold text-ink">Range.</span> {d.board.rank_words.range}</li>
            {/if}
            <li><span class="font-semibold text-ink">Whose numbers.</span> {d.source.name} ({d.source.url}) publishes FantasyPros's rookie expert consensus weekly: {d.board?.page ?? "its rookies page"}. None of it is our projection.</li>
            <li><span class="font-semibold text-ink">The class.</span> {d.class_title}: {d.stage_words}. When the source moves on to the next class, this one stays here under its year{d.classes?.archived.length ? ` (kept: ${d.classes.archived.join(", ")})` : ""}.</li>
            {#if d.unmapped}<li><span class="font-semibold text-ink">Not matched.</span> {d.unmapped} of these rookies are not in the id table yet: listed by name, with no card and no ownership check.</li>{/if}
          </ul>
        </details>
      </div>
    </div>
  {/if}
</main>
