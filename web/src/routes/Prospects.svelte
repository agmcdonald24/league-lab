<script lang="ts">
  // ---- DY-7 (Iteration 39), reworked for the December 2026 audit: the Prospect Explorer — the next NFL draft class's
  // college production, with our evaluation on top once anything is published (GET /api/prospects;
  // api/league_lab_api/prospects.py; the table scripts/hosted_prospects.sql, the seed scripts/prospects_seed.py;
  // docs/DYNASTY.md § 4b). The same answer for every visitor: no league is read.
  // * The class year and the production season stay in the head. Nothing published → "Prospect Explorer", sorted by
  //   college points, and no "ranked by us" filter (a filter that can only answer "nothing" is not shown).
  // * Something published → the evaluated first ("N evaluated", by tier), then the production pool under its own
  //   heading: an unreviewed player keeps his production rank and is never "rank N+1".
  // * A row says which rank is which: "WR2" is his place among the class's receivers, "#51 overall" his place in the
  //   whole class, both by the season's points; the number on the left is only his place in this view.
  // * The scoring basis (standardized half-PPR, whatever the league on screen scores) and the caveats that matter sit
  //   beside the sort; the formula and the sources are folded. The list grows a page at a time.
  // * The watchlist is this device's, one per class (localStorage): the account watchlist holds NFL players only.
  import { dynastyCapitalPath, prospectsPath, type DynastyCapital, type Prospect, type Prospects } from "../lib/api";
  import type { LeagueOption } from "../lib/leagues";
  import { isRef } from "../lib/refleague";
  import { Remote } from "../lib/remote.svelte";
  import { route, setParams } from "../lib/router.svelte";
  import { positionColor } from "../lib/theme";
  import Card from "../components/Card.svelte";
  import Headshot from "../components/Headshot.svelte";
  import Chips from "../components/Chips.svelte";
  import ErrorCard from "../components/ErrorCard.svelte";
  import ScreenHead from "../components/ScreenHead.svelte";
  import StatTile from "../components/StatTile.svelte";

  let { league, team, onauth }: { options: LeagueOption[]; league: string; team: number | null; onauth: () => void } = $props();
  // ---- the capital I own (GET /api/dynasty/capital: the viewer's unspent picks from the league's pick inventory). The
  // prospect list itself stays the same for every league; an answer is used only when it is for the league on screen.
  const cap = new Remote<DynastyCapital & { league_id?: string }>();
  const capPath = $derived(!isRef(league) && team !== null ? dynastyCapitalPath(league, team) : null);
  $effect(() => cap.load(capPath, onauth));
  const capital = $derived(capPath !== null && cap.data?.available ? cap.data : null);

  const param = (k: string) => route.current.params.get(k);
  const oneOf = <T extends string>(k: string, keys: readonly T[], fallback: T): T => (keys.includes(param(k) as T) ? (param(k) as T) : fallback);
  const POSITIONS = [
    { key: "ALL", label: "All" },
    { key: "QB", label: "QB" },
    { key: "RB", label: "RB" },
    { key: "WR", label: "WR" },
    { key: "TE", label: "TE" },
  ];
  const SORTS = [
    { key: "points", label: "College points" },
    { key: "ppg", label: "Per game" },
    { key: "pos", label: "Within position" },
  ];
  const GAMES = [
    { key: "0", label: "Any" },
    { key: "6", label: "6+" },
    { key: "10", label: "10+" },
  ];
  const PPG = [
    { key: "0", label: "Any" },
    { key: "10", label: "10+" },
    { key: "15", label: "15+" },
    { key: "20", label: "20+" },
  ];
  const ELIGIBLE = [
    { key: "all", label: "Everyone" },
    { key: "yes", label: "Juniors and seniors" },
    { key: "so", label: "Sophomores" },
  ];
  const pos = $derived(oneOf("position", ["ALL", "QB", "RB", "WR", "TE"] as const, "ALL"));
  const level = $derived(oneOf("level", ["all", "FBS", "FCS", "other"] as const, "all"));
  const sort = $derived(oneOf("sort", ["points", "ppg", "pos"] as const, "points"));
  const minGames = $derived(Number(oneOf("games", ["0", "6", "10"] as const, "0")));
  const minPpg = $derived(Number(oneOf("ppg", ["0", "10", "15", "20"] as const, "0")));
  const eligible = $derived(oneOf("eligible", ["all", "yes", "so"] as const, "all"));
  const declared = $derived(oneOf("declared", ["all", "declared", "returning"] as const, "all"));
  const school = $derived(param("school") ?? "");
  const q = $derived((param("q") ?? "").trim());
  const onlyWatch = $derived(param("watch") === "1");
  const onlyEvaluated = $derived(param("who") === "evaluated");
  const classParam = $derived.by(() => {
    const c = Number(param("class"));
    return Number.isInteger(c) && c >= 2020 && c <= 2100 ? c : null;
  });

  const r = new Remote<Prospects>();
  $effect(() => r.load(prospectsPath(classParam), onauth));
  const d = $derived(r.data);
  const ready = $derived(d !== null && d.available);
  const published = $derived(!!d?.grades_published);

  // ---- the watchlist: this device's, one list per class (the account watchlist reads NFL players' cards only)
  const watchKey = (cy: number) => `ll.prospects.watch.${cy}`;
  let watched = $state<string[]>([]);
  let watchLoadedFor = $state<number | null>(null);
  $effect(() => {
    const cy = d?.class_year ?? null;
    if (cy === null || cy === watchLoadedFor) return;
    let ids: string[] = [];
    try {
      const raw = JSON.parse(localStorage.getItem(watchKey(cy)) ?? "[]") as unknown;
      if (Array.isArray(raw)) ids = raw.filter((x): x is string => typeof x === "string");
    } catch {
      ids = [];
    }
    watched = ids;
    watchLoadedFor = cy;
  });
  const isWatched = (x: Prospect) => watched.includes(x.athlete_id);
  const toggleWatch = (x: Prospect) => {
    const cy = d?.class_year;
    if (!cy) return;
    watched = isWatched(x) ? watched.filter((id) => id !== x.athlete_id) : [...watched, x.athlete_id];
    try {
      localStorage.setItem(watchKey(cy), JSON.stringify(watched));
    } catch {
      // a private window: the list lasts as long as the page
    }
  };

  const schools = $derived([...new Set((d?.rows ?? []).map((x) => x.school))].sort((a, b) => a.localeCompare(b)));
  const levels = $derived([
    { key: "all", label: "Every level" },
    { key: "FBS", label: "FBS" },
    { key: "FCS", label: "FCS" },
    ...(d?.by_level?.other ? [{ key: "other", label: "Other divisions" }] : []),
  ]);
  const needle = $derived(q.toLowerCase());
  const matches = (x: Prospect) =>
    (pos === "ALL" || x.position === pos) &&
    (level === "all" || x.level === level) &&
    (school === "" || x.school === school) &&
    x.games >= minGames &&
    (minPpg === 0 || (x.ppg !== null && x.ppg >= minPpg)) &&
    (eligible === "all" || (eligible === "yes" ? x.eligible === "yes" : x.eligible === "if redshirted")) &&
    (declared === "all" || x.declaration === declared) &&
    (!onlyWatch || isWatched(x)) &&
    (!onlyEvaluated || x.evaluated) &&
    (needle === "" || x.name.toLowerCase().includes(needle) || x.school.toLowerCase().includes(needle));
  const by = (x: Prospect) => (sort === "ppg" ? (x.ppg ?? -1) : sort === "pos" ? (x.points_pos_pctile ?? -1) : (x.points ?? -1));
  const filtered = $derived((d?.rows ?? []).filter(matches));
  // two lists, never one ranking: the evaluated in the API's order (tier, then the order within it); the pool by the sort
  const evaluated = $derived(filtered.filter((x) => x.evaluated));
  const pool = $derived(
    filtered.filter((x) => !x.evaluated).sort((a, b) => by(b) - by(a) || (b.points ?? 0) - (a.points ?? 0) || (a.seed_rank ?? 0) - (b.seed_rank ?? 0)),
  );
  const filtersOn = $derived(pos !== "ALL" || level !== "all" || school !== "" || minGames > 0 || minPpg > 0 || eligible !== "all" || declared !== "all" || onlyWatch || onlyEvaluated || needle !== "");
  const moreOn = $derived(school !== "" || minGames > 0 || minPpg > 0 || eligible !== "all" || declared !== "all");
  const clear = () => setParams({ position: null, level: null, school: null, games: null, ppg: null, eligible: null, declared: null, watch: null, who: null, q: null, n: null });

  // ---- a page at a time: the pool is some 2,000 rows; ?n= is how many are on screen (Back restores it)
  const PAGE = 40;
  const shownN = $derived.by(() => {
    const n = Number(param("n"));
    return Number.isInteger(n) && n > PAGE ? n : PAGE;
  });
  const shown = $derived(pool.slice(0, shownN));
  const pick = (updates: Record<string, string | null>) => setParams({ ...updates, n: null });

  const fmt = (v: number | null) => (v === null ? "—" : v.toLocaleString(undefined, { maximumFractionDigits: 1 }));
  const yearWords = (x: Prospect) => `${x.year_word ?? ""}${x.eligible === "if redshirted" ? " · eligible only if redshirted" : ""}`;
  const ahead = (x: Prospect) => (x.points_pos_pctile === null ? null : `ahead of ${x.points_pos_pctile}% of the ${x.pos_n} ${x.position}s by points`);
  const tdNote = $derived(d?.stat_notes?.rec_td ?? d?.stat_notes?.pass_td ?? null);
  const sortWords = $derived(sort === "ppg" ? "points per game" : sort === "pos" ? "production within the position" : "college points");
  const tierGroups = $derived.by(() => {
    const out: { tier: string | null; rows: Prospect[] }[] = [];
    for (const x of evaluated) {
      const last = out[out.length - 1];
      if (last && last.tier === x.tier) last.rows.push(x);
      else out.push({ tier: x.tier, rows: [x] });
    }
    return out;
  });
  const tierLabel = (t: string | null) => (t === null ? "No tier" : /^\d+$/.test(t) ? `Tier ${t}` : t.charAt(0).toUpperCase() + t.slice(1));

  // a tap on a name opens the prospect (?player=<athlete id>: linkable, Back closes it): his line, our evaluation when
  // published, the season's numbers, his ESPN page, and his highlight tape when a YouTube link is on his row — embedded
  // from youtube-nocookie.com (the CSP's frame-src), loaded only once the sheet is open. Escape and × close it.
  const openId = $derived(param("player"));
  const open = $derived(openId ? ((d?.rows ?? []).find((x) => x.athlete_id === openId) ?? null) : null);
  let sheet: HTMLDialogElement | undefined = $state();
  let opener: HTMLElement | null = null;
  $effect(() => {
    if (!sheet) return;
    if (open && !sheet.open) sheet.showModal();
    else if (!open && sheet.open) sheet.close();
  });
  const show = (x: Prospect, e: Event) => {
    opener = e.currentTarget as HTMLElement;
    setParams({ player: x.athlete_id });
  };
  const hide = () => {
    if (openId) setParams({ player: null });
    opener?.focus();
    opener = null;
  };
  const espn = (x: Prospect) => `https://www.espn.com/college-football/player/_/id/${encodeURIComponent(x.athlete_id)}`;
  const STAT_ROWS: { key: keyof Prospect; label: string; when: (x: Prospect) => boolean; note?: "rec_td" | "pass_td" | "games" }[] = [
    { key: "games", label: "Games", when: () => true, note: "games" },
    { key: "pass_cmp", label: "Completions", when: (x) => x.pass_att > 0 },
    { key: "pass_att", label: "Attempts", when: (x) => x.pass_att > 0 },
    { key: "pass_yds", label: "Passing yards", when: (x) => x.pass_att > 0 },
    { key: "pass_td", label: "Passing TD", when: (x) => x.pass_att > 0, note: "pass_td" },
    { key: "pass_int", label: "Interceptions", when: (x) => x.pass_att > 0 },
    { key: "rush_att", label: "Carries", when: (x) => x.rush_att > 0 },
    { key: "rush_yds", label: "Rushing yards", when: (x) => x.rush_att > 0 },
    { key: "rush_td", label: "Rushing TD", when: (x) => x.rush_att > 0 },
    { key: "rec", label: "Catches", when: (x) => x.rec > 0 },
    { key: "rec_yds", label: "Receiving yards", when: (x) => x.rec > 0 },
    { key: "rec_td", label: "Receiving TD", when: (x) => x.rec > 0, note: "rec_td" },
  ];
  // a touchdown count the seed undercounts is "at least N", beside the number itself
  const floorOf = (k: keyof Prospect) => (k === "rec_td" || k === "pass_td") && !!d?.stat_notes?.[k];
</script>

{#snippet row(x: Prospect, i: number | null)}
  <div class="grid grid-cols-[1.5rem_1fr_auto] gap-x-2 gap-y-0.5 py-2 sm:grid-cols-[2.25rem_1fr_minmax(0,1.3fr)_4.25rem_5rem_3rem] sm:items-start" data-testid="pr-row" data-id={x.athlete_id} data-evaluated={x.evaluated || undefined} data-tape={x.youtube_id ? "1" : undefined} data-overall={x.seed_rank ?? undefined} data-pos-rank={x.seed_pos_rank ?? undefined}>
    <span class="tabnum pt-0.5 text-xs text-ink-3" title="his place in this view" data-testid="pr-view-n">{i === null ? "" : i + 1}</span>
    <span class="min-w-0">
      <button type="button" class="block max-w-full truncate text-left text-sm font-semibold text-ink hover:text-accent focus-visible:text-accent" aria-haspopup="dialog" data-testid="pr-open" onclick={(e) => show(x, e)}
        >{x.name}{#if x.youtube_id}<span class="ml-1.5 text-[11px] font-semibold text-accent" data-testid="pr-tape" title="a highlight tape">▶ tape</span>{/if}</button
      >
      <!-- which rank is which: his place among the class's players at his position, then in the whole class -->
      <span class="block text-xs text-ink-3" data-testid="pr-ranks"
        ><span class="font-bold" style="color:{positionColor(x.position)}" title="his place among the class's {x.position}s, by points">{x.position}{x.seed_pos_rank ?? ""}</span> · <span title="his place in the whole class, by points">#{x.seed_rank ?? "—"} overall</span> · {x.school}{x.level ? ` (${x.level})` : ""} · {yearWords(x)}{x.declaration ? ` · ${x.declaration}` : ""}</span
      >
      {#if ahead(x)}<span class="block text-xs text-ink-3" data-testid="pr-within">{ahead(x)}</span>{/if}
      {#if x.evaluated && (x.reason || x.risk)}
        <span class="mt-0.5 block text-xs text-ink-2" data-testid="pr-reason">{#if x.reason}{x.reason}{/if}{#if x.risk}<span class="text-ink-3">{x.reason ? " " : ""}Risk: {x.risk}</span>{/if}</span>
      {/if}
    </span>
    <span class="col-start-2 min-w-0 text-xs text-ink-2 sm:col-start-auto sm:text-sm">{x.line}</span>
    <span class="col-start-2 text-xs text-ink-2 sm:col-start-auto sm:pt-0.5 sm:text-right sm:text-sm"><span class="tabnum font-bold text-ink">{fmt(x.points)}</span><span class="sm:hidden"> points · <span class="tabnum">{fmt(x.ppg)}</span> per game</span></span>
    <span class="tabnum hidden pt-0.5 text-right text-sm text-ink-2 sm:block">{fmt(x.ppg)}</span>
    <button
      type="button"
      class="col-start-3 row-span-2 row-start-1 grid h-9 w-9 place-items-center justify-self-end rounded-md text-lg leading-none sm:col-start-auto sm:row-span-1 sm:row-start-auto {isWatched(x) ? 'text-accent' : 'text-ink-3 hover:text-ink'}"
      aria-pressed={isWatched(x)}
      aria-label={isWatched(x) ? `Remove ${x.name} from your ${d?.class_year} watchlist` : `Add ${x.name} to your ${d?.class_year} watchlist`}
      data-testid="pr-watch"
      onclick={() => toggleWatch(x)}>{isWatched(x) ? "★" : "☆"}</button
    >
  </div>
{/snippet}

<main class="space-y-4" data-testid="prospects">
  <ScreenHead eyebrow="Research · Prospects" title={published ? "Prospect Board" : "Prospect Explorer"} testid="prospects-head">
    {#if ready && d}
      <!-- the class year and the production season: always on screen, whatever is filtered -->
      <p class="text-base font-semibold text-ink" data-testid="prospects-meta">{d.class_year} prospects · {d.season} college production</p>
    {/if}
    {#snippet answer()}
      {#if ready && d}
        <span data-testid="prospects-answer"
          >{#if published}{d.n_evaluated} evaluated{d.evaluated_words ? ` (last reviewed ${d.evaluated_words})` : ""}. The other {(d.total ?? 0) - (d.n_evaluated ?? 0)} are the production pool: sorted by college points, not ranked by us.{:else}Sorted by college points. ISAF grades coming soon.{/if}</span
        >
      {:else if d && !d.available}
        <span data-testid="prospects-answer">{d.words}</span>
      {:else}
        The next draft class's college production.
      {/if}
    {/snippet}
  </ScreenHead>

  {#if r.failure}
    <ErrorCard failure={r.failure} onretry={() => r.load(prospectsPath(classParam), onauth)} />
  {:else if d && !d.available}
    <Card testid="prospects-unavailable">
      <p class="text-base text-ink-2">{d.words}</p>
      <p class="mt-1 text-sm text-ink-3">
        {#if d.reason === "empty"}The seed is written by the nightly from {d.source.name}'s college rosters and play data; the first run fills the class.{:else}The explorer reads a table the nightly keeps; until it is there, nothing is shown rather than an empty list.{/if}
      </p>
    </Card>
  {:else if !ready}
    <div class="space-y-3" aria-label="Loading" data-testid="loading"><div class="ll-skel h-20"></div><div class="ll-skel h-64"></div></div>
  {:else if d}
    <!-- no "ranked by us" tile while nothing is published: the search has its place -->
    <div class="grid grid-cols-2 gap-2 {published ? 'sm:grid-cols-4' : 'sm:grid-cols-[1fr_1fr_2fr]'}" data-testid="prospects-tiles">
      <StatTile label="In the pool" value={d.total ?? 0} caption={d.by_position ? `${d.by_position.QB} QB · ${d.by_position.RB} RB · ${d.by_position.WR} WR · ${d.by_position.TE} TE` : ""} testid="tile-pool" />
      <StatTile label="Production as of" value={d.seeded_words ?? "—"} size="sm" caption={`${d.season} season · ${d.by_level?.FBS ?? 0} FBS · ${d.by_level?.FCS ?? 0} FCS`} testid="tile-seeded" />
      {#if published}
        <StatTile label="Evaluated" value={d.n_evaluated ?? 0} caption={d.evaluated_words ? `last reviewed ${d.evaluated_words}` : ""} testid="tile-evaluated" />
      {/if}
      <label class="col-span-2 flex flex-col justify-center rounded-lg border border-line bg-surface p-inset {published ? 'sm:col-span-1' : 'sm:col-span-1'}" data-testid="prospects-search-tile">
        <span class="ll-label mb-1">Find a player or a school</span>
        <input
          type="search"
          class="ll-input min-h-11 w-full rounded-md border border-line-strong bg-page px-3 text-base text-ink"
          placeholder="Name or school"
          value={q}
          autocomplete="off"
          data-testid="prospects-search"
          oninput={(e) => pick({ q: e.currentTarget.value || null })}
        />
      </label>
    </div>

    {#if isRef(league)}
      <!-- no league open: the research is the same; one invitation, nothing else changes -->
      <p class="rounded-lg border border-line bg-surface p-inset text-sm text-ink-2" data-testid="prospects-invite">
        This is the same for every league. <a class="ll-link" href="/leagues" data-testid="invite-open">Open your league</a> to see the rookie picks you own beside it.
      </p>
    {:else if capital}
      {@const mine = capital.picks.filter((p) => p.season === d.class_year)}
      <p class="rounded-lg border border-line bg-surface p-inset text-sm text-ink-2" data-testid="prospects-capital" data-available="true">
        <span class="font-semibold text-ink">Your {d.class_year} picks: {mine.length ? mine.length : "none"}.</span>
        {#if mine.length}
          {mine.map((p) => (p.slot !== null ? p.label : `${p.label}${p.traded ? "" : ", your own"}`)).join(" · ")}.
          {capital.next_draft?.season === d.class_year && capital.next_draft.order !== "confirmed" ? "The draft order is not set yet, so no slot is shown." : ""}
        {:else}
          You hold no unspent pick in the {d.class_year} draft{capital.league_type === "redraft" ? " (a redraft league holds no future picks)" : ""}.
        {/if}
        {capital.ownership_words}
        <a class="ll-link" href={`/dynasty?league=${encodeURIComponent(league)}&team=${team}&view=picks`} data-testid="prospects-capital-link">Pick inventory</a>
      </p>
    {:else if d.capital && !d.capital.available}
      <!-- the hook for "prospects for the capital I own": unavailable, with the reason, until a pick inventory exists -->
      <p class="rounded-lg border border-line bg-surface p-inset text-sm text-ink-2" data-testid="prospects-capital" data-available="false">
        <span class="font-semibold text-ink">Your {d.class_year} picks: unavailable.</span>
        {d.capital.words} <a class="ll-link" href={`/dynasty?league=${encodeURIComponent(league)}`}>The Dynasty tab</a> prices each pick today.
      </p>
    {/if}

    <Card title={published ? "The class" : "The pool"} testid="prospects-list">
      <div class="mb-3 flex flex-wrap items-end gap-x-6 gap-y-2">
        <div>
          <div class="ll-label mb-1">Position</div>
          <Chips items={POSITIONS} current={pos} label="Position" testid="prospects-pos" onpick={(k) => pick({ position: k === "ALL" ? null : k })} />
        </div>
        <div>
          <div class="ll-label mb-1">Level</div>
          <Chips items={levels} current={level} label="Level" testid="prospects-level" onpick={(k) => pick({ level: k === "all" ? null : k })} />
        </div>
        <div>
          <div class="ll-label mb-1">Show</div>
          <div class="flex flex-wrap gap-1.5" role="group" aria-label="Show">
            <button type="button" class="inline-flex min-h-9 items-center rounded-full border px-3.5 text-sm font-semibold {onlyWatch ? 'border-accent bg-accent-soft text-ink' : 'border-line-strong bg-page text-ink-2 hover:border-accent hover:text-ink'}" aria-pressed={onlyWatch} data-testid="prospects-watch-filter" onclick={() => pick({ watch: onlyWatch ? null : "1" })}
              >★ My {d.class_year} watchlist ({watched.length})</button
            >
            {#if published}
              <!-- only once something is published: a filter that can only answer "nothing" is not offered -->
              <button type="button" class="inline-flex min-h-9 items-center rounded-full border px-3.5 text-sm font-semibold {onlyEvaluated ? 'border-accent bg-accent-soft text-ink' : 'border-line-strong bg-page text-ink-2 hover:border-accent hover:text-ink'}" aria-pressed={onlyEvaluated} data-testid="prospects-who-evaluated" onclick={() => pick({ who: onlyEvaluated ? null : "evaluated" })}
                >Evaluated ({d.n_evaluated})</button
              >
            {/if}
          </div>
        </div>
      </div>
      <details class="mb-3 rounded-md border border-line" open={moreOn} data-testid="prospects-more-filters">
        <summary class="flex min-h-11 cursor-pointer items-center px-3 text-sm font-semibold text-ink-2">More filters: school, games, per game, class{moreOn ? " (on)" : ""}</summary>
        <div class="flex flex-wrap items-end gap-x-6 gap-y-2 px-3 pb-3">
          <label class="block">
            <span class="ll-label mb-1 block">School</span>
            <select class="ll-control min-h-9 max-w-[14rem] rounded-md border border-line-strong bg-page px-2 text-sm text-ink" value={school} data-testid="prospects-school" onchange={(e) => pick({ school: e.currentTarget.value || null })}>
              <option value="">Every school</option>
              {#each schools as s (s)}<option value={s}>{s}</option>{/each}
            </select>
          </label>
          <div>
            <div class="ll-label mb-1">Games played</div>
            <Chips items={GAMES} current={String(minGames)} label="Games played" testid="prospects-games" onpick={(k) => pick({ games: k === "0" ? null : k })} />
          </div>
          <div>
            <div class="ll-label mb-1">Points per game</div>
            <Chips items={PPG} current={String(minPpg)} label="Points per game" testid="prospects-ppg" onpick={(k) => pick({ ppg: k === "0" ? null : k })} />
          </div>
          <div>
            <div class="ll-label mb-1">Class (eligibility)</div>
            <Chips items={ELIGIBLE} current={eligible} label="Class" testid="prospects-eligible" onpick={(k) => pick({ eligible: k === "all" ? null : k })} />
          </div>
          {#if d.has_declarations}
            <div>
              <div class="ll-label mb-1">Declaration</div>
              <Chips
                items={[
                  { key: "all", label: "Any" },
                  { key: "declared", label: "Declared" },
                  { key: "returning", label: "Returning" },
                ]}
                current={declared}
                label="Declaration"
                testid="prospects-declared"
                onpick={(k) => pick({ declared: k === "all" ? null : k })}
              />
            </div>
          {/if}
          <p class="basis-full text-xs text-ink-3" data-testid="prospects-eligibility-note">
            Eligibility is his class year on the roster file: juniors and seniors can declare, a sophomore only if he redshirted (the file does not say).
            {d.has_declarations ? "A declaration is shown only where we have recorded one." : "Nobody's declaration is in the data yet, so there is no declared filter."}
          </p>
        </div>
      </details>

      <!-- the sort, and beside it what the points are and what limits them -->
      <div class="mb-2 flex flex-wrap items-end gap-x-6 gap-y-2" data-testid="prospects-sortbar">
        <div>
          <div class="ll-label mb-1">Sort {published ? "the pool" : ""} by</div>
          <Chips items={SORTS} current={sort} label="Sort" testid="prospects-sort" onpick={(k) => pick({ sort: k === "points" ? null : k })} />
        </div>
        <p class="min-w-[16rem] flex-1 text-xs text-ink-3" data-testid="prospects-basis">
          <span class="font-semibold text-ink-2">Points are standardized half-PPR college points</span>: one basis for every league, not your league's scoring.
          {#if sort === "points"}Across positions this order favors quarterbacks: use a position chip or "Within position" to compare like with like.{:else if sort === "ppg"}Games are the games with a carry, a catch or a pass of his, so per game can run high for a part-time player.{:else}Within position: the share of the class's players at his position he out-produced, by points.{/if}
          {#if tdNote}<span class="font-semibold text-ink-2" data-testid="prospects-td-note"> Touchdown passes are {tdNote}; a count reads "at least".</span>{/if}
        </p>
      </div>
      <p class="mb-2 text-sm text-ink-2" data-testid="prospects-count" data-shown={evaluated.length + shown.length} data-matching={filtered.length}>
        {filtered.length} of {d.total} prospects{filtersOn ? " match" : ""}{#if filtersOn} · <button type="button" class="font-semibold text-accent" data-testid="prospects-clear" onclick={clear}>Clear filters</button>{/if}
      </p>

      {#if published && evaluated.length}
        <section class="mb-4" data-testid="prospects-evaluated" aria-label="Evaluated">
          <h3 class="text-base font-bold text-ink">{evaluated.length} evaluated <span class="text-sm font-normal text-ink-3">· by tier{d.evaluated_words ? ` · last reviewed ${d.evaluated_words}` : ""}</span></h3>
          {#each tierGroups as g (g.tier)}
            <h4 class="ll-label mt-3 mb-1" data-testid="pr-tier-head">{tierLabel(g.tier)}</h4>
            <div class="divide-y divide-line">
              {#each g.rows as x (x.athlete_id)}{@render row(x, null)}{/each}
            </div>
          {/each}
        </section>
      {/if}

      {#if !onlyEvaluated}
        <section data-testid="prospects-pool" aria-label="Production pool">
          {#if published}
            <h3 class="text-base font-bold text-ink">Production pool <span class="text-sm font-normal text-ink-3">· {pool.length} not evaluated, sorted by {sortWords}: a place here is production, not a grade</span></h3>
          {/if}
          <div class="divide-y divide-line">
            <div class="hidden grid-cols-[2.25rem_1fr_minmax(0,1.3fr)_4.25rem_5rem_3rem] gap-2 pb-1.5 sm:grid">
              <span class="ll-label" title="his place in this view">View</span><span class="ll-label">Prospect · position rank · class rank</span><span class="ll-label">The {d.season} season</span><span class="ll-label text-right">Points</span><span class="ll-label text-right">Per game</span><span class="ll-label text-right">Watch</span>
            </div>
            {#each shown as x, i (x.athlete_id)}{@render row(x, i)}{/each}
          </div>
          {#if pool.length > shown.length}
            <button type="button" class="mt-3 inline-flex min-h-11 items-center rounded-md border border-line-strong px-4 text-sm font-semibold text-accent" data-testid="prospects-more" onclick={() => setParams({ n: String(shownN + PAGE) })}
              >Show {Math.min(PAGE, pool.length - shown.length)} more ({shown.length} of {pool.length} shown)</button
            >
          {/if}
        </section>
      {/if}
      {#if !filtered.length}
        <p class="ll-empty" data-testid="prospects-empty">
          {#if onlyWatch && !watched.length}Your {d.class_year} watchlist is empty: tap ☆ on a prospect to keep him here. It is saved on this device, for this class.{:else}No prospect matches these filters.{/if}
          <button type="button" class="ml-1 font-semibold text-accent" onclick={clear}>Clear filters</button>
        </p>
      {/if}
      <p class="mt-3 text-xs text-ink-3">Tap a name for his season's numbers{published ? ", our evaluation" : ""} and his highlight tape where there is one. ☆ keeps him on your {d.class_year} watchlist, saved on this device.</p>
    </Card>

    <!-- the formula and the sources: folded; what matters for reading the numbers is beside the sort, above -->
    <details class="rounded-lg border border-line bg-surface" data-testid="prospects-howto">
      <summary class="flex min-h-12 cursor-pointer items-center px-inset text-base font-semibold" data-testid="prospects-howto-toggle">How this is made: the formula, the sources, what was checked</summary>
      <div class="space-y-3 px-inset pb-inset text-sm text-ink-2">
        <p>{d.method_words}</p>
        <p><span class="font-semibold text-ink">The formula.</span> {d.scoring_words}. {d.basis_words}</p>
        <ul class="space-y-2">
          {#each d.caveats ?? [] as c (c)}
            <li class="flex gap-2"><span class="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-ink-3" aria-hidden="true"></span><span>{c}</span></li>
          {/each}
        </ul>
        {#if d.validation}
          <p data-testid="prospects-validation"><span class="font-semibold text-ink">What was checked.</span> The {d.validation.season} seed's touchdowns, catches and yards were compared on {d.validation.date} with {d.validation.against}. Games only one source has could not be compared.</p>
        {/if}
        <p>
          <span class="font-semibold text-ink">Three datasets, three dates.</span> Production is the {d.season} season as of {d.seeded_words ?? "an unknown date"}. Our evaluations are {published ? `as of ${d.evaluated_words ?? "an unknown date"}` : "not published yet"}. The outside consensus for this class opens on the Rookies tab between late January and early February.
        </p>
        <p>
          <span class="font-semibold text-ink">Whose numbers.</span>
          {d.source.attribution} (<a class="ll-link" href={d.source.url} rel="noopener" target="_blank">{d.source.name}</a>). Every division is in.
        </p>
      </div>
    </details>
  {/if}
</main>

<!-- the prospect sheet: a modal dialog; ?player= in the URL; Escape, × and a tap outside close it -->
<dialog
  bind:this={sheet}
  class="m-auto max-h-[92dvh] w-[min(100vw-1rem,40rem)] overflow-y-auto overscroll-contain rounded-xl border border-line bg-page p-0 text-ink shadow-xl backdrop:bg-black/60"
  data-testid="pr-sheet"
  aria-labelledby="pr-sheet-title"
  oncancel={(e) => {
    e.preventDefault();
    hide();
  }}
  onclose={hide}
  onclick={(e) => {
    if (e.target === sheet) hide();
  }}
>
  {#if open}
    <div class="p-4 sm:p-5">
      <div class="flex items-start gap-3">
        <Headshot url={open.headshot_url} name={open.name} size={56} eager />
        <div class="min-w-0 flex-1">
          <h2 id="pr-sheet-title" class="text-lg leading-tight font-bold text-ink" data-testid="pr-sheet-name">
            {open.name}{#if open.evaluated && open.tier}<span class="ml-2 align-middle rounded-sm bg-sunken px-1.5 text-[11px] font-semibold text-ink-2">{tierLabel(open.tier)}</span>{/if}
          </h2>
          <p class="mt-0.5 text-sm text-ink-2">
            <span class="font-bold" style="color:{positionColor(open.position)}">{open.position}{open.seed_pos_rank ?? ""}</span> · #{open.seed_rank ?? "—"} overall · {open.school}{open.level ? ` (${open.level})` : ""} · {yearWords(open)}{open.height_words ? ` · ${open.height_words}` : ""}{open.weight_lb ? `, ${open.weight_lb} lb` : ""}
          </p>
          <p class="mt-0.5 text-xs text-ink-3" data-testid="pr-sheet-status">
            {open.evaluated ? `Evaluated by ISAF${open.reviewed_on ? ` on ${open.reviewed_on}` : ""}` : "Not evaluated by ISAF yet"} · {fmt(open.points)} points, {fmt(open.ppg)} per game ({d?.season} college production){open.declaration ? ` · ${open.declaration}` : ""}
          </p>
        </div>
        <button type="button" class="-mt-1 -mr-2 grid h-11 w-11 shrink-0 place-items-center rounded-md text-xl leading-none text-ink-2 hover:bg-raised hover:text-ink" aria-label="Close" data-testid="pr-sheet-close" onclick={hide}>×</button>
      </div>
      <button type="button" class="mt-3 inline-flex min-h-11 items-center rounded-md border border-line-strong px-3 text-sm font-semibold {isWatched(open) ? 'text-accent' : 'text-ink-2'}" aria-pressed={isWatched(open)} data-testid="pr-sheet-watch" onclick={() => open && toggleWatch(open)}
        >{isWatched(open) ? "★ On" : "☆ Add to"} your {d?.class_year} watchlist</button
      >
      {#if open.evaluated && (open.reason || open.risk || open.notes)}
        <div class="mt-3 space-y-1 text-sm text-ink-2" data-testid="pr-sheet-notes">
          {#if open.reason}<p><span class="font-semibold text-ink">Why.</span> {open.reason}</p>{/if}
          {#if open.risk}<p><span class="font-semibold text-ink">Risk.</span> {open.risk}</p>{/if}
          {#if open.notes}<p>{open.notes}</p>{/if}
        </div>
      {/if}
      {#if open.youtube_id}
        <div class="mt-3 aspect-video w-full overflow-hidden rounded-lg bg-black" data-testid="pr-sheet-tape">
          <iframe
            class="h-full w-full"
            src={`https://www.youtube-nocookie.com/embed/${open.youtube_id}`}
            title={`${open.name}: highlight tape`}
            loading="lazy"
            allow="accelerometer; encrypted-media; gyroscope; picture-in-picture; web-share"
            referrerpolicy="strict-origin-when-cross-origin"
            allowfullscreen
          ></iframe>
        </div>
        <p class="mt-1 text-xs text-ink-3">The tape is a YouTube video someone else made and posted; it plays from YouTube, which sets its own cookies once you press play.</p>
      {:else}
        <p class="mt-3 text-sm text-ink-3" data-testid="pr-sheet-no-tape">No highlight tape yet.</p>
      {/if}
      <h3 class="ll-label mt-4 mb-1">The {open.season} season</h3>
      <p class="text-sm text-ink-2">{open.line}</p>
      <dl class="mt-2 grid grid-cols-2 gap-x-4 gap-y-1 text-sm sm:grid-cols-3" data-testid="pr-sheet-stats">
        {#each STAT_ROWS.filter((r) => r.when(open)) as r (r.key)}
          <div class="flex justify-between gap-2 border-b border-line py-0.5"><dt class="text-ink-3">{r.label}</dt><dd class="tabnum font-semibold text-ink" data-stat={r.key}>{floorOf(r.key) ? "at least " : ""}{fmt(open[r.key] as number)}</dd></div>
        {/each}
      </dl>
      {#if tdNote && (open.rec > 0 || open.pass_att > 0)}
        <p class="mt-2 text-xs text-ink-2" data-testid="pr-sheet-td-note">Touchdown passes are {tdNote}.</p>
      {/if}
      <p class="mt-1 text-xs text-ink-3">{d?.stat_notes?.games ? `Games: ${d.stat_notes.games}.` : ""} {ahead(open) ? `Within his position he is ${ahead(open)}.` : ""}</p>
      <p class="mt-3 text-xs text-ink-3">
        <a class="ll-link" href={espn(open)} rel="noopener" target="_blank">His ESPN page</a> · the picture and the numbers are ESPN's and cfbfastR-data's
      </p>
    </div>
  {/if}
</dialog>
