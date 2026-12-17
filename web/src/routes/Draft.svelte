<script module lang="ts">
  // which row the open profile was picked from (the chart or the list): the way back returns there. Module state: the
  // screen is drawn again when the URL's parameters change, and the answer must outlive that.
  let fromRow: "chart" | "list" = "chart";
</script>

<script lang="ts">
  // ---- DY-1 (Iteration 39): the league's draft history and each manager's tendencies, from Sleeper on demand
  // (GET /api/draft-intel: api/league_lab_api/draft_intel.py; the rules in src/league_lab/draft_intel.py;
  // docs/DYNASTY.md § "Draft intelligence"). The answer first (how many drafts, how many managers have a clear
  // tendency), then the counts: each manager's early-round position mix, when they take their first QB and TE, their
  // profile in one line, the league's mix, and what to do with it. Nothing here is a projection: every number is a
  // count a manager can check against the draft board on Sleeper, and a draft with no pick at a position says so.
  // ---- the redesign (PDF p. 6): the mix and the timing share one row per manager (components/draft/DraftRows), you
  // first and picked by default; picking a row reads that manager's exact counts, years and rounds into the profile
  // card beside the chart, without losing the chart. Under 1024 px a switch shows one chart at a time.
  // ---- manager scouting (the December 2026 handoff): the lead of a profile is the observed action with its sample and
  // the league's rate for that same action, then the picks behind it (components/draft/Profile); a scope control reads
  // the same counts by manager (the Sleeper user: the default) or by franchise (the roster, across its managers);
  // "Between my picks" and the manager comparison are views on ?view= (components/draft/Between, Compare). The picked
  // manager, the scope, the chart and the view live in the URL; a league switch drops what belongs to the old league.
  import { tick, untrack } from "svelte";
  import { draftIntelPath, type DraftIntel, type DraftManager, type DraftPosition } from "../lib/api";
  import type { LeagueOption } from "../lib/leagues";
  import { Remote } from "../lib/remote.svelte";
  import { route, setParams } from "../lib/router.svelte";
  import { positionColor } from "../lib/theme";
  import Card from "../components/Card.svelte";
  import ErrorCard from "../components/ErrorCard.svelte";
  import ScreenHead from "../components/ScreenHead.svelte";
  import StatTile from "../components/StatTile.svelte";
  import Tabs from "../components/Tabs.svelte";
  import Between from "../components/draft/Between.svelte";
  import Compare from "../components/draft/Compare.svelte";
  import Donut from "../components/draft/Donut.svelte";
  import DraftRows from "../components/draft/DraftRows.svelte";
  import Profile from "../components/draft/Profile.svelte";

  let { league, team, onauth }: { options: LeagueOption[]; league: string; team: number | null; onauth: () => void } = $props();

  const q = $derived(route.current.params);
  const VIEWS = [
    { key: "profiles", label: "Profiles" },
    { key: "between", label: "Between my picks" },
    { key: "compare", label: "Compare managers" },
  ];
  const view = $derived(VIEWS.some((v) => v.key === q.get("view")) ? (q.get("view") as string) : "profiles");
  const scope = $derived<"manager" | "franchise">(q.get("scope") === "franchise" ? "franchise" : "manager");
  const chart = $derived<"mix" | "timing">(q.get("chart") === "timing" ? "timing" : "mix");
  // the scenario for "between my picks": only ever what the reader chose (never a default)
  const order = $derived(q.get("order") === "last" ? ("last" as const) : null);
  const slot = $derived(/^[1-9][0-9]?$/.test(q.get("slot") ?? "") && !order ? Number(q.get("slot")) : null);
  const gap = $derived(/^[0-9]+$/.test(q.get("gap") ?? "") ? Number(q.get("gap")) : null);

  const r = new Remote<DraftIntel>();
  let shownLeague: string | null = null; // the league of the answer on screen: only ITS answer may be kept while another loads
  $effect(() => {
    const path = draftIntelPath(league, team, { order, slot });
    // a scenario change in the same league keeps the screen (no flash); another league never keeps the old one's managers
    r.load(path, onauth, shownLeague === league);
    shownLeague = league;
  });
  // what belongs to one league (the picked manager, the gap, the scenario) does not follow the reader to another
  let lastLeague: string | null = null;
  $effect(() => {
    const l = league;
    if (lastLeague !== null && lastLeague !== l) untrack(() => setParams({ m: null, cm: null, gap: null, order: null, slot: null }));
    lastLeague = l;
  });
  const d = $derived(r.data);
  const ready = $derived(d !== null && d.available);

  const ORDER: DraftPosition[] = ["RB", "WR", "QB", "TE", "other"];
  const POS_WORD: Record<DraftPosition, string> = { RB: "RB", WR: "WR", QB: "QB", TE: "TE", other: "K / DEF" };
  const color = (p: DraftPosition) => (p === "other" ? "var(--ll-ink-3)" : positionColor(p));
  // the profiles of the scope: in the league now, you first; the managers who left are named under the table
  const all = $derived((scope === "franchise" ? d?.franchises : d?.managers) ?? []);
  const managers = $derived(all.filter((m) => m.in_league_now).sort((a, b) => Number(b.you) - Number(a.you) || a.team_name.localeCompare(b.team_name)));
  const gone = $derived((d?.managers ?? []).filter((m) => !m.in_league_now));
  const seasons = $derived(d?.seasons ?? []);
  const nDrafts = $derived(d?.included_drafts ?? seasons.length);
  const span = $derived(seasons.length > 1 ? `${seasons[0]}–${seasons[seasons.length - 1]}` : seasons.length === 1 ? String(seasons[0]) : "");
  // the timing axis ends at the last round of the drafts that are counted (a redraft keeps its real rounds; a dynasty
  // chain shows its rookie drafts' rounds, never the startup's), with a "None" column after it
  const rounds = $derived(d?.max_round ?? Math.max(1, ...(d?.drafts ?? []).filter((x) => x.counted).map((x) => x.rounds)));
  const excluded = $derived(d?.excluded_drafts ?? []);
  const KIND_WORD: Record<string, string> = { startup: "startup draft", rookie: "rookie draft", redraft: "draft", auction: "auction", unclassified: "unclassified draft" };
  const earlyTo = $derived(d?.early_rounds ?? 5);
  const earlyWords = $derived(d?.early_rounds_words ?? (earlyTo === 1 ? "round 1" : `rounds 1–${earlyTo}`)); // never "rounds 1–1"
  const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);
  const repeats = (m: DraftManager) => m.archetype.key !== "mix" && m.archetype.key !== "limited";
  const clear = $derived((d?.managers ?? []).filter((m) => m.in_league_now && repeats(m)).length);
  const nManagers = $derived((d?.managers ?? []).filter((m) => m.in_league_now).length);
  const kinds = $derived.by(() => {
    const ks = new Set((d?.drafts ?? []).filter((x) => x.counted).map((x) => x.kind));
    return [...ks].map((k) => KIND_WORD[k] ?? k);
  });
  const picksLine = $derived.by(() => {
    const ds = (d?.drafts ?? []).filter((x) => x.counted);
    if (!ds.length) return "";
    const same = ds.every((x) => x.rounds === ds[0].rounds && x.teams === ds[0].teams);
    return same && ds[0].teams ? `${ds[0].rounds} rounds × ${ds[0].teams} managers × ${ds.length} draft${ds.length === 1 ? "" : "s"}` : `${ds.length} draft${ds.length === 1 ? "" : "s"}, keepers left out`;
  });
  const chartRows = $derived(
    managers.map((m) => ({
      key: m.key,
      label: m.team_name,
      name: scope === "franchise" ? m.team_name : m.display_name,
      you: m.you,
      counts: m.early,
      total: m.early_total,
      qb: m.firsts_by_draft.map((f) => ({ season: f.season, round: f.qb_round })), // one per draft, never one per season
      te: m.firsts_by_draft.map((f) => ({ season: f.season, round: f.te_round })),
    })),
  );
  const leagueParts = $derived(ORDER.filter((p) => (d?.league_early?.[p] ?? 0) > 0).map((p) => ({ key: p, label: POS_WORD[p], value: d?.league_early?.[p] ?? 0, color: color(p) })));
  // ---- the picked profile: you by default (the selected team), else the first row; a tap on a row picks another
  const picked = $derived(q.get("m"));
  const sel = $derived<DraftManager | null>(managers.find((m) => m.key === picked) ?? managers.find((m) => m.you) ?? managers[0] ?? null);
  const selName = $derived(sel ? (sel.you ? "You" : scope === "franchise" ? sel.team_name : sel.display_name) : "");
  const rowName = (m: DraftManager) => (scope === "franchise" ? m.team_name : m.display_name);
  // the chip's color: the position the action is about, the accent for backs-and-receivers, the muted ink otherwise
  const styleColor = (m: DraftManager) =>
    ({ early_qb: positionColor("QB"), late_qb: positionColor("QB"), early_te: positionColor("TE"), late_te: positionColor("TE"), rb: positionColor("RB"), wr: positionColor("WR"), depth: "var(--ll-accent)", mix: "var(--ll-ink-3)", limited: "var(--ll-ink-3)" })[
      m.archetype.key
    ];
  const pct = (v: number | null) => (v === null ? "—" : `${Math.round(v * 100)}%`);

  // ---- under 1024 px the profile sits under the chart: picking a row brings it to the top of the screen (never behind
  // the bottom bar), and "Back to the row" returns to the row that was picked, with the keyboard focus on it
  const narrow = () => typeof window !== "undefined" && window.matchMedia("(max-width: 63.99rem)").matches;
  const shown = (sel: string) => document.querySelector<HTMLElement>(sel);
  async function pick(key: string, from: "chart" | "list" = "chart") {
    fromRow = from;
    setParams({ m: key });
    await tick();
    const el = shown('[data-testid="draft-profile-wrap"]');
    if (!el) return;
    const box = el.getBoundingClientRect();
    if (narrow() || box.top < 0 || box.top > window.innerHeight * 0.6) el.scrollIntoView({ block: "start" });
    if (narrow()) el.querySelector<HTMLElement>("[data-testid='profile-back']")?.focus({ preventScroll: true });
  }
  function backToRow() {
    const key = sel?.key ?? "";
    const row = shown(fromRow === "list" ? `[data-testid="profile-row"][data-key="${key}"] button` : `[data-testid="mix-row"][data-key="${key}"]`);
    row?.scrollIntoView({ block: "center" });
    row?.focus({ preventScroll: true });
  }
  async function pickCompare(uid: string) {
    setParams({ cm: uid });
    await tick();
    const el = shown('[data-testid="compare-detail"]');
    if (el && (narrow() || el.getBoundingClientRect().top > window.innerHeight * 0.6)) el.scrollIntoView({ block: "start" });
  }
  const chip = "inline-flex shrink-0 rounded-sm px-1.5 text-[11px] leading-[18px] font-bold tracking-wide text-ink uppercase";
</script>

<main class="space-y-4" data-testid="draft" data-league={d?.league_id ?? ""}>
  <ScreenHead eyebrow="Research / Draft intelligence" title={d?.league_name ? `${d.league_name}: draft intelligence` : "Draft intelligence"} testid="draft-head">
    {#snippet answer()}
      {#if ready && d}
        <span data-testid="draft-answer"
          >{d.basis === "rookie" ? `${nDrafts} rookie draft${nDrafts === 1 ? "" : "s"}` : `${nDrafts} ${kinds.length === 1 ? kinds[0] : "draft"}${nDrafts === 1 ? "" : "s"}`}{span ? ` (${span})` : ""}, {d.included_picks} picks{excluded.length
            ? ` counted of ${d.total_picks} across ${d.events} draft events; ${excluded.length} listed, not counted`
            : ""}. {clear} of {nManagers} managers
          {clear === 1 ? "repeats" : "repeat"} one action in most drafts; {d.returning?.n} of {d.returning?.of} drafted in every season shown. {cap(earlyWords)} {earlyTo === 1 ? "shows" : "show"} how managers build their teams: pick a row to see the picks
          behind it.</span
        >
      {:else if d && !d.available}
        <span data-testid="draft-answer">{d.words}</span>
      {:else}
        What each manager tends to do on draft day, from the league's own drafts on Sleeper.
      {/if}
    {/snippet}
  </ScreenHead>

  <Tabs items={VIEWS} current={view} onpick={(k) => setParams({ view: k === "profiles" ? null : k })} label="Draft view" testid="draft-view" />

  {#if view === "compare"}
    <Compare {league} {team} picked={q.get("cm")} onpick={pickCompare} {onauth} />
  {:else if r.failure}
    <ErrorCard failure={r.failure} onretry={() => r.load(draftIntelPath(league, team, { order, slot }), onauth)} />
  {:else if !d}
    <div class="space-y-3" aria-label="Loading" data-testid="loading"><div class="ll-skel h-20"></div><div class="ll-skel h-64"></div></div>
  {:else if view === "between"}
    {#if d.between}
      <Card title="Between my picks" testid="between-card">
        <Between b={d.between} {gap} busy={r.loading} ongap={(i) => setParams({ gap: String(i) })} onscenario={(s) => setParams({ order: s?.order ?? null, slot: s?.slot ? String(s.slot) : null, gap: null })} />
      </Card>
    {:else}
      <Card testid="between-unavailable"><p class="text-base text-ink-2">The picks between yours are unavailable: {d.words ?? "this league's drafts could not be read"}.</p></Card>
    {/if}
  {:else if !d.available}
    <Card testid="draft-unavailable">
      <p class="text-base text-ink-2">{d.words}</p>
      {#if d.reason === "no_draft"}<p class="mt-1 text-sm text-ink-3">Come back once the draft is done: the picks are read from Sleeper the same day.</p>{/if}
    </Card>
  {:else}
    <div class="grid grid-cols-2 gap-2 sm:grid-cols-4" data-testid="draft-tiles">
      <StatTile label={d.basis === "rookie" ? "Rookie drafts read" : "Historical drafts"} value={nDrafts} caption={excluded.length ? `of ${d.events} draft events · ${seasons.join(", ")}` : seasons.join(", ")} testid="tile-drafts" />
      <StatTile label={excluded.length ? "Picks counted" : "Total picks"} value={d.included_picks?.toLocaleString()} caption={excluded.length ? `${d.excluded_picks?.toLocaleString()} left out · ${d.early_picks?.toLocaleString()} early` : picksLine} testid="tile-picks" />
      <StatTile label="Returning managers" value="{d.returning?.n} / {d.returning?.of}" caption="drafted in every season shown" testid="tile-returning" />
      <StatTile label="Scoring" value={d.scoring_label ?? "—"} size="sm" caption={d.league_type === "dynasty" ? "dynasty league" : d.league_type === "keeper" ? "keeper league" : "redraft league"} testid="tile-scoring" />
    </div>

    <!-- whose picks a row counts: the manager's own (the default), or the franchise's whoever ran it -->
    <div class="flex flex-wrap items-center gap-x-3 gap-y-1" data-testid="draft-scope-row">
      <Tabs
        items={[
          { key: "manager", label: "By manager" },
          { key: "franchise", label: "By franchise" },
        ]}
        current={scope}
        onpick={(k) => setParams({ scope: k === "franchise" ? "franchise" : null, m: null })}
        size="sm"
        label="Whose picks"
        testid="draft-scope"
      />
      <p class="min-w-0 flex-1 basis-56 text-sm text-ink-3" data-testid="draft-scope-words">
        {scope === "franchise" ? (d.scopes?.words?.franchise ?? "Every pick the roster made, whoever managed it.") : (d.scopes?.words?.manager ?? "Only the picks this manager made himself.")}
      </p>
    </div>

    <div class="space-y-4 wide:grid wide:grid-cols-[minmax(0,1.7fr)_minmax(0,1fr)] wide:items-start wide:gap-gap wide:space-y-0">
      <!-- the chart: one row per manager across both charts; under 1024 px one chart at a time -->
      <Card testid="draft-mix">
        <div class="flex flex-wrap items-start justify-between gap-x-4 gap-y-2">
          <div>
            <h2 class="text-base font-bold text-ink">Early-round position mix <span class="hidden wide:inline">· First QB and TE by round</span></h2>
            <p class="text-sm text-ink-3" data-testid="draft-basis">
              {d.basis === "rookie" ? `Rookie-draft picks in ${earlyWords}${earlyTo === 1 ? "" : " (the first half of each rookie draft)"}` : `Picks in ${earlyWords}`}{span ? `, ${span}` : ""}. Keepers are not picks.{d.basis === "rookie"
                ? " The startup draft is listed below, not counted."
                : ""}
              {#if d.kept}{d.kept} keeper slot{d.kept === 1 ? "" : "s"} left out.{/if}
            </p>
          </div>
          <div class="wide:hidden">
            <Tabs
              items={[
                { key: "mix", label: "Position mix" },
                { key: "timing", label: "QB and TE timing" },
              ]}
              current={chart}
              onpick={(k) => setParams({ chart: k === "timing" ? "timing" : null })}
              size="sm"
              label="Chart"
              testid="draft-chart"
            />
          </div>
        </div>
        <div class="mt-3">
          {#if chartRows.length}
            <DraftRows rows={chartRows} order={ORDER} {rounds} early={earlyTo} selected={sel?.key ?? null} onselect={(k) => pick(k, "chart")} show={chart} />
          {:else}
            <p class="text-sm text-ink-2" data-testid="draft-rows-none">No manager in the league now has a counted pick.</p>
          {/if}
        </div>
        <p class="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-sm text-ink-2" data-testid="draft-league-line">
          <span class="font-semibold text-ink">League</span>
          {#each ORDER as p (p)}
            {#if (d.league_early?.[p] ?? 0) > 0}
              <span class="inline-flex items-center gap-1.5 tabular-nums"><span class="inline-block h-2.5 w-2.5 rounded-sm" style="background:{color(p)}"></span>{pct(d.league_mix?.[p] ?? null)} {POS_WORD[p]}</span>
            {/if}
          {/each}
        </p>
        {#if excluded.length}
          <p class="mt-1 text-xs text-ink-3" data-testid="draft-not-counted">
            Listed, not counted: {excluded
              .map(
                (x) =>
                  `${x.season} ${KIND_WORD[x.kind] ?? x.kind} (${x.why === "open" ? "not held yet" : x.why === "no_picks" ? "picks not served: missing data" : `${x.rounds} rounds, ${x.picks} picks`})${x.kind === "unclassified" && x.kind_reason ? `: ${x.kind_reason}` : ""}`,
              )
              .join("; ")}{excluded.some((x) => x.kind === "unclassified") ? "" : "."}
          </p>
        {/if}
      </Card>

      <div class="space-y-4">
        {#if sel}
          <!-- the picked profile: the observed action, its sample, the league's rate, the picks (you by default) -->
          <div class="scroll-mt-3" data-testid="draft-profile-wrap">
            <Card title={sel.you ? (scope === "franchise" ? "Your franchise's draft profile" : "Your draft profile") : `${selName}'s draft profile`} tone={sel.you ? "accent" : undefined} testid={sel.you ? "draft-you" : "draft-profile"}>
              <button
                type="button"
                class="mb-2 inline-flex min-h-9 items-center gap-1 rounded-md border border-line-strong bg-page px-3 text-sm font-semibold text-ink-2 hover:border-accent wide:hidden"
                onclick={backToRow}
                data-testid="profile-back"><span aria-hidden="true">↑</span> Back to {sel.you ? "your" : `${rowName(sel)}'s`} row</button
              >
              <div class="mb-2 flex flex-wrap items-center gap-2">
                <span class={chip} style="background:color-mix(in oklab, {styleColor(sel)} 24%, transparent)" data-testid="profile-style">{sel.archetype.label}</span>
                <span class="text-sm text-ink-3">{scope === "franchise" ? sel.display_name : sel.team_name}</span>
              </div>
              <Profile m={sel} {d} name={selName} />
            </Card>
          </div>
        {/if}
        <Card title="Who to watch" testid="draft-takeaways">
          <ul class="space-y-2.5">
            {#each d.takeaways ?? [] as t (t.key)}
              <li class="flex gap-2 text-sm">
                <span class="mt-0.5 inline-grid h-4 w-4 shrink-0 place-items-center rounded-full bg-accent-soft text-[11px] font-black text-accent" aria-hidden="true">✓</span>
                <span class="text-ink-2"><span class="font-semibold text-ink">{t.head}:</span> {t.words}</span>
              </li>
            {/each}
          </ul>
        </Card>
        <Card title="League early-round mix" testid="draft-league-mix">
          <Donut parts={leagueParts} head="All managers" sub="{d.early_picks ?? d.league_early_total} picks" />
          <p class="mt-3 text-xs text-ink-3">{cap(earlyWords)} of {d.basis === "rookie" ? "every rookie draft" : "every draft shown"}{d.kept ? `; ${d.kept} keeper slot${d.kept === 1 ? "" : "s"} left out` : ""}.</p>
        </Card>
      </div>
    </div>

    <div class="space-y-4 wide:grid wide:grid-cols-2 wide:items-start wide:gap-gap wide:space-y-0">
      <Card title={scope === "franchise" ? "Franchise profiles" : "Manager profiles"} testid="draft-profiles">
        <p class="mb-2 text-sm text-ink-3">The action each one repeats, with the drafts it was seen in. Tap a name to read the picks behind it.</p>
        <div class="divide-y divide-line">
          {#each managers as m (m.key)}
            <div class="py-2" data-testid="profile-row" data-you={m.you || undefined} data-key={m.key}>
              <div class="flex items-center justify-between gap-2">
                <button type="button" class="truncate text-left text-sm font-semibold hover:underline {m.you ? 'text-accent' : 'text-ink'}" title={m.team_name} onclick={() => pick(m.key, "list")} aria-pressed={sel?.key === m.key}
                  >{rowName(m)}{m.you ? " (you)" : ""}</button
                >
                <span class={chip} style="background:color-mix(in oklab, {styleColor(m)} 24%, transparent)" data-testid="style-chip">{m.archetype.label}</span>
              </div>
              <p class="mt-0.5 text-sm leading-snug text-ink-2" data-testid="row-headline">{m.headline.words} <span class="text-ink-3">· {m.tenure.words}</span></p>
            </div>
          {/each}
        </div>
        {#if gone.length}
          <p class="mt-2 text-xs text-ink-3" data-testid="draft-gone">No longer in the league: {gone.map((m) => `${m.display_name} (${m.seasons.join(", ")})`).join("; ")}.</p>
        {/if}
      </Card>
      <Card title="How to use this" testid="draft-howto">
        <ul class="grid gap-3 text-sm sm:grid-cols-3">
          <li>
            <div class="font-semibold text-ink">Anticipate runs</div>
            <div class="text-ink-2">Who tends to take a QB, TE or back before your pick comes round.</div>
          </li>
          <li>
            <div class="font-semibold text-ink">Find value</div>
            <div class="text-ink-2">The positions the league keeps waiting on are the ones you can take a round later.</div>
          </li>
          <li>
            <div class="font-semibold text-ink">Check yourself</div>
            <div class="text-ink-2">Your own pattern is readable too. If the league has it worked out, change it.</div>
          </li>
        </ul>
      </Card>
    </div>
  {/if}
</main>
