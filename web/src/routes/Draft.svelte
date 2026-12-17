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
  import { draftIntelPath, type DraftIntel, type DraftManager, type DraftPosition } from "../lib/api";
  import type { LeagueOption } from "../lib/leagues";
  import { Remote } from "../lib/remote.svelte";
  import { positionColor } from "../lib/theme";
  import Card from "../components/Card.svelte";
  import ErrorCard from "../components/ErrorCard.svelte";
  import ScreenHead from "../components/ScreenHead.svelte";
  import StatTile from "../components/StatTile.svelte";
  import Tabs from "../components/Tabs.svelte";
  import Donut from "../components/draft/Donut.svelte";
  import DraftRows from "../components/draft/DraftRows.svelte";

  let { league, team, onauth }: { options: LeagueOption[]; league: string; team: number | null; onauth: () => void } = $props();

  const r = new Remote<DraftIntel>();
  $effect(() => r.load(draftIntelPath(league, team), onauth));
  const d = $derived(r.data);
  const ready = $derived(d !== null && d.available);

  const ORDER: DraftPosition[] = ["RB", "WR", "QB", "TE", "other"];
  const POS_WORD: Record<DraftPosition, string> = { RB: "RB", WR: "WR", QB: "QB", TE: "TE", other: "K / DEF" };
  const POS_PLURAL: Record<DraftPosition, string> = { RB: "running backs", WR: "receivers", QB: "quarterbacks", TE: "tight ends", other: "kickers or defenses" };
  const color = (p: DraftPosition) => (p === "other" ? "var(--ll-ink-3)" : positionColor(p));
  // the managers in the league now, you first; the ones who left are named under the table, not in the charts
  const managers = $derived((d?.managers ?? []).filter((m) => m.in_league_now).sort((a, b) => Number(b.you) - Number(a.you) || a.team_name.localeCompare(b.team_name)));
  const gone = $derived((d?.managers ?? []).filter((m) => !m.in_league_now));
  const seasons = $derived(d?.seasons ?? []);
  const span = $derived(seasons.length > 1 ? `${seasons[0]}–${seasons[seasons.length - 1]}` : seasons.length === 1 ? String(seasons[0]) : "");
  // the timing axis ends at the last round of the drafts that are counted (a redraft keeps its real rounds; a dynasty
  // chain shows its rookie drafts' rounds, never the startup's), with a "None" column after it
  const rounds = $derived(d?.max_round ?? Math.max(1, ...(d?.drafts ?? []).filter((x) => x.counted).map((x) => x.rounds)));
  const excluded = $derived(d?.excluded_drafts ?? []);
  const KIND_WORD: Record<string, string> = { startup: "startup draft", rookie: "rookie draft", redraft: "draft", auction: "auction", unclassified: "unclassified draft" };
  const earlyTo = $derived(d?.early_rounds ?? 5);
  const clear = $derived(managers.filter((m) => m.archetype.key !== "flexible").length);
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
      key: m.user_id,
      label: m.team_name,
      name: m.display_name,
      you: m.you,
      counts: m.early,
      total: m.early_total,
      qb: m.seasons.map((s) => ({ season: s, round: m.first_qb_round[String(s)] ?? null })),
      te: m.seasons.map((s) => ({ season: s, round: m.first_te_round[String(s)] ?? null })),
    })),
  );
  const leagueParts = $derived(ORDER.filter((p) => (d?.league_early?.[p] ?? 0) > 0).map((p) => ({ key: p, label: POS_WORD[p], value: d?.league_early?.[p] ?? 0, color: color(p) })));
  // ---- the picked manager: you by default (the selected team), else the first row; a tap on a row picks another
  let picked = $state<string | null>(null);
  let chart = $state<"mix" | "timing">("mix");
  const sel = $derived<DraftManager | null>(managers.find((m) => m.user_id === picked) ?? managers.find((m) => m.you) ?? managers[0] ?? null);
  const selName = $derived(sel ? (sel.you ? "You" : sel.display_name) : "");
  // the position the picked manager leans on most in the early rounds, against the league's share of it
  const lean = $derived.by(() => {
    if (!sel || !sel.early_total) return null;
    const p = ORDER.reduce((best, q) => (sel.early[q] > sel.early[best] ? q : best), ORDER[0]);
    const mine = sel.early[p] / sel.early_total;
    const league = d?.league_mix?.[p] ?? null;
    return { p, n: sel.early[p], mine, league };
  });
  // the style chip's color: the position the style is about, the accent for depth, the muted ink for flexible
  const styleColor = (m: DraftManager) =>
    ({ early_qb: positionColor("QB"), late_qb: positionColor("QB"), early_te: positionColor("TE"), late_te: positionColor("TE"), rb: positionColor("RB"), wr: positionColor("WR"), depth: "var(--ll-accent)", flexible: "var(--ll-ink-3)" })[
      m.archetype.key
    ];
  const pct = (v: number | null) => (v === null ? "—" : `${Math.round(v * 100)}%`);
</script>

<main class="space-y-4" data-testid="draft">
  <ScreenHead eyebrow="Research / Draft intelligence" title={d?.league_name ? `${d.league_name}: draft intelligence` : "Draft intelligence"} testid="draft-head">
    {#snippet answer()}
      {#if ready && d}
        <span data-testid="draft-answer"
          >{d.basis === "rookie" ? `${d.included_drafts} rookie draft${d.included_drafts === 1 ? "" : "s"}` : `${d.included_drafts} ${kinds.length === 1 ? kinds[0] : "draft"}${d.included_drafts === 1 ? "" : "s"}`}{span ? ` (${span})` : ""}, {d.included_picks} picks{excluded.length
            ? ` counted of ${d.total_picks} across ${d.events} draft events; ${excluded.length} listed, not counted`
            : ""}. {clear} of {managers.length} managers
          {clear === 1 ? "has" : "have"} a clear tendency; {d.returning?.n} of {d.returning?.of} drafted in every season shown. Rounds 1–{earlyTo} show how managers build their teams: pick a row to see the picks behind
          it.</span
        >
      {:else if d && !d.available}
        <span data-testid="draft-answer">{d.words}</span>
      {:else}
        What each manager tends to do on draft day, from the league's own drafts on Sleeper.
      {/if}
    {/snippet}
  </ScreenHead>

  {#if r.failure}
    <ErrorCard failure={r.failure} onretry={() => r.load(draftIntelPath(league, team), onauth)} />
  {:else if d && !d.available}
    <Card testid="draft-unavailable">
      <p class="text-base text-ink-2">{d.words}</p>
      {#if d.reason === "no_draft"}<p class="mt-1 text-sm text-ink-3">Come back once the draft is done: the picks are read from Sleeper the same day.</p>{/if}
    </Card>
  {:else if !ready}
    <div class="space-y-3" aria-label="Loading" data-testid="loading"><div class="ll-skel h-20"></div><div class="ll-skel h-64"></div></div>
  {:else if d}
    <div class="grid grid-cols-2 gap-2 sm:grid-cols-4" data-testid="draft-tiles">
      <StatTile label={d.basis === "rookie" ? "Rookie drafts read" : "Historical drafts"} value={d.included_drafts ?? seasons.length} caption={excluded.length ? `of ${d.events} draft events · ${seasons.join(", ")}` : seasons.join(", ")} testid="tile-drafts" />
      <StatTile label={excluded.length ? "Picks counted" : "Total picks"} value={d.included_picks?.toLocaleString()} caption={excluded.length ? `${d.excluded_picks?.toLocaleString()} left out · ${d.early_picks?.toLocaleString()} early` : picksLine} testid="tile-picks" />
      <StatTile label="Returning managers" value="{d.returning?.n} / {d.returning?.of}" caption="drafted in every season shown" testid="tile-returning" />
      <StatTile label="Scoring" value={d.scoring_label ?? "—"} size="sm" caption={d.league_type === "dynasty" ? "dynasty league" : d.league_type === "keeper" ? "keeper league" : "redraft league"} testid="tile-scoring" />
    </div>

    <div class="space-y-4 wide:grid wide:grid-cols-[minmax(0,1.7fr)_minmax(0,1fr)] wide:items-start wide:gap-gap wide:space-y-0">
      <!-- the chart: one row per manager across both charts; under 1024 px one chart at a time -->
      <Card testid="draft-mix">
        <div class="flex flex-wrap items-start justify-between gap-x-4 gap-y-2">
          <div>
            <h2 class="text-base font-bold text-ink">Early-round position mix <span class="hidden wide:inline">· First QB and TE by round</span></h2>
            <p class="text-sm text-ink-3" data-testid="draft-basis">
              {d.basis === "rookie" ? `Rookie-draft picks in rounds 1–${earlyTo} (the first half of each rookie draft)` : `Picks in rounds 1–${earlyTo}`}{span ? `, ${span}` : ""}. Keepers are not picks.{d.basis === "rookie" ? " The startup draft is listed below, not counted." : ""}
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
              onpick={(k) => (chart = k as typeof chart)}
              size="sm"
              label="Chart"
              testid="draft-chart"
            />
          </div>
        </div>
        <div class="mt-3">
          <DraftRows rows={chartRows} order={ORDER} {rounds} early={earlyTo} selected={sel?.user_id ?? null} onselect={(k) => (picked = k)} show={chart} />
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
            Listed, not counted: {excluded.map((x) => `${x.season} ${KIND_WORD[x.kind] ?? x.kind} (${x.rounds} rounds, ${x.picks} picks)${x.kind === "unclassified" && x.kind_reason ? `: ${x.kind_reason}` : ""}`).join("; ")}{excluded.some((x) => x.kind === "unclassified") ? "" : "."}
          </p>
        {/if}
      </Card>

      <div class="space-y-4">
        {#if sel}
          <!-- the picked manager's profile: exact counts, years and rounds (you by default) -->
          <Card title={sel.you ? "Your draft profile" : `${sel.display_name}'s draft profile`} tone={sel.you ? "accent" : undefined} testid={sel.you ? "draft-you" : "draft-profile"}>
            <div class="flex flex-wrap items-center gap-2">
              <span class="inline-flex shrink-0 rounded-sm px-1.5 text-[11px] leading-[18px] font-bold tracking-wide text-ink uppercase" style="background:color-mix(in oklab, {styleColor(sel)} 24%, transparent)" data-testid="profile-style"
                >{sel.archetype.label}</span
              >
              <span class="text-sm text-ink-3">{sel.team_name}{sel.drafts < seasons.length ? ` · ${sel.drafts} of ${seasons.length} drafts` : ""}</span>
            </div>
            <p class="mt-2 text-base leading-snug text-ink-2" data-testid="profile-tendency">{sel.tendency}</p>
            {#if lean}
              <p class="mt-3 text-sm text-ink-2" data-testid="profile-lean">
                {selName} took <strong class="text-ink">{lean.n} {POS_PLURAL[lean.p]}</strong> in {sel.early_total} early pick{sel.early_total === 1 ? "" : "s"}.
              </p>
              <div class="mt-2 grid grid-cols-[4rem_minmax(0,1fr)_3rem] items-center gap-x-2 gap-y-1 text-sm">
                <span class="text-ink-2">{selName}</span>
                <span class="block h-3 overflow-hidden rounded-sm bg-sunken"><span class="block h-full rounded-sm" style="width:{Math.round(lean.mine * 100)}%;background:{color(lean.p)}"></span></span>
                <span class="tabnum text-right font-semibold text-ink">{pct(lean.mine)}</span>
                <span class="text-ink-2">League</span>
                <span class="block h-3 overflow-hidden rounded-sm bg-sunken"><span class="block h-full rounded-sm bg-ink-3" style="width:{Math.round((lean.league ?? 0) * 100)}%"></span></span>
                <span class="tabnum text-right font-semibold text-ink">{pct(lean.league)}</span>
              </div>
            {/if}
            <dl class="mt-3 grid grid-cols-[6.5rem_1fr] gap-x-3 gap-y-1.5 text-sm">
              <dt class="ll-label self-center">First QB</dt>
              <dd class="tabnum text-ink-2" data-testid="profile-first-qb">
                {#each sel.seasons as s, i (s)}{i ? " / " : ""}<span title="{s}: {sel.first_qb_round[String(s)] == null ? 'no quarterback drafted' : `first quarterback in round ${sel.first_qb_round[String(s)]}`}"
                    ><span class="text-ink-3">{s}</span> {sel.first_qb_round[String(s)] == null ? "none" : `R${sel.first_qb_round[String(s)]}`}</span
                  >{/each}
              </dd>
              <dt class="ll-label self-center">First TE</dt>
              <dd class="tabnum text-ink-2" data-testid="profile-first-te">
                {#each sel.seasons as s, i (s)}{i ? " / " : ""}<span title="{s}: {sel.first_te_round[String(s)] == null ? 'no tight end drafted' : `first tight end in round ${sel.first_te_round[String(s)]}`}"
                    ><span class="text-ink-3">{s}</span> {sel.first_te_round[String(s)] == null ? "none" : `R${sel.first_te_round[String(s)]}`}</span
                  >{/each}
              </dd>
              <dt class="ll-label self-start pt-0.5">Repeat picks</dt>
              <dd class="text-ink-2" data-testid="profile-repeats">
                {#if sel.repeat_picks.length}
                  <ul class="space-y-0.5">
                    {#each sel.repeat_picks as p (p.player_name)}
                      <li>{p.player_name} <span class="text-ink-3">({p.seasons.join(", ")})</span> <span class="tabnum font-semibold text-ink">×{p.seasons.length}</span></li>
                    {/each}
                  </ul>
                {:else if sel.drafts > 1}
                  No player drafted twice.
                {:else}
                  One draft read.
                {/if}
              </dd>
            </dl>
          </Card>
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
          <p class="mt-3 text-xs text-ink-3">Rounds 1–{earlyTo} of {d.basis === "rookie" ? "every rookie draft" : "every draft shown"}{d.kept ? `; ${d.kept} keeper slot${d.kept === 1 ? "" : "s"} left out` : ""}.</p>
        </Card>
      </div>
    </div>

    <div class="space-y-4 wide:grid wide:grid-cols-2 wide:items-start wide:gap-gap wide:space-y-0">
      <Card title="Manager profiles" testid="draft-profiles">
        <p class="mb-2 text-sm text-ink-3">One style each, from the counts above and their QB and TE timing. Tap a name to read the profile.</p>
        <div class="divide-y divide-line">
          {#each managers as m (m.user_id)}
            <div class="py-2" data-testid="profile-row" data-you={m.you || undefined}>
              <div class="flex items-center justify-between gap-2">
                <button type="button" class="truncate text-left text-sm font-semibold hover:underline {m.you ? 'text-accent' : 'text-ink'}" title={m.team_name} onclick={() => (picked = m.user_id)} aria-pressed={sel?.user_id === m.user_id}
                  >{m.display_name}{m.you ? " (you)" : ""}</button
                >
                <span class="inline-flex shrink-0 rounded-sm px-1.5 text-[11px] leading-[18px] font-bold tracking-wide text-ink uppercase" style="background:color-mix(in oklab, {styleColor(m)} 24%, transparent)" data-testid="style-chip"
                  >{m.archetype.label}</span
                >
              </div>
              <p class="mt-0.5 text-sm leading-snug text-ink-2">{m.tendency}{m.drafts < seasons.length ? ` (${m.drafts} of ${seasons.length} drafts)` : ""}</p>
            </div>
          {/each}
        </div>
        {#if gone.length}
          <p class="mt-2 text-xs text-ink-3">No longer in the league: {gone.map((m) => `${m.display_name} (${m.seasons.join(", ")})`).join("; ")}.</p>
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
