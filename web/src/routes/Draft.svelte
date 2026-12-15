<script lang="ts">
  // ---- DY-1 (Iteration 39): the league's draft history and each manager's tendencies, from Sleeper on demand
  // (GET /api/draft-intel: api/league_lab_api/draft_intel.py; the rules in src/league_lab/draft_intel.py;
  // docs/DYNASTY.md § "Draft intelligence"). The answer first (how many drafts, how many managers have a clear
  // tendency), then the counts: each manager's early-round position mix, when they take their first QB and TE, their
  // profile in one line, the league's mix, and what to do with it. Nothing here is a projection: every number is a
  // count a manager can check against the draft board on Sleeper, and a draft with no pick at a position says so.
  import { draftIntelPath, type DraftIntel, type DraftManager, type DraftPosition } from "../lib/api";
  import type { LeagueOption } from "../lib/leagues";
  import { Remote } from "../lib/remote.svelte";
  import { positionColor } from "../lib/theme";
  import Card from "../components/Card.svelte";
  import ErrorCard from "../components/ErrorCard.svelte";
  import ScreenHead from "../components/ScreenHead.svelte";
  import StatTile from "../components/StatTile.svelte";
  import Donut from "../components/draft/Donut.svelte";
  import MixBars from "../components/draft/MixBars.svelte";
  import TimingDots from "../components/draft/TimingDots.svelte";

  let { league, team, onauth }: { options: LeagueOption[]; league: string; team: number | null; onauth: () => void } = $props();

  const r = new Remote<DraftIntel>();
  $effect(() => r.load(draftIntelPath(league, team), onauth));
  const d = $derived(r.data);
  const ready = $derived(d !== null && d.available);

  const ORDER: DraftPosition[] = ["RB", "WR", "QB", "TE", "other"];
  const POS_WORD: Record<DraftPosition, string> = { RB: "RB", WR: "WR", QB: "QB", TE: "TE", other: "K / DEF" };
  const color = (p: DraftPosition) => (p === "other" ? "var(--ll-ink-3)" : positionColor(p));
  // the managers in the league now, you first; the ones who left are named under the table, not in the charts
  const managers = $derived((d?.managers ?? []).filter((m) => m.in_league_now).sort((a, b) => Number(b.you) - Number(a.you) || a.team_name.localeCompare(b.team_name)));
  const gone = $derived((d?.managers ?? []).filter((m) => !m.in_league_now));
  const seasons = $derived(d?.seasons ?? []);
  const span = $derived(seasons.length > 1 ? `${seasons[0]}–${seasons[seasons.length - 1]}` : seasons.length === 1 ? String(seasons[0]) : "");
  const rounds = $derived(Math.max(1, ...(d?.drafts ?? []).map((x) => x.rounds)));
  const earlyTo = $derived(d?.early_rounds ?? 5);
  const clear = $derived(managers.filter((m) => m.archetype.key !== "flexible").length);
  const kinds = $derived.by(() => {
    const ks = new Set((d?.drafts ?? []).map((x) => x.kind));
    const word: Record<string, string> = { startup: "startup draft", rookie: "rookie draft", redraft: "draft", auction: "auction" };
    return [...ks].map((k) => word[k] ?? k);
  });
  const picksLine = $derived.by(() => {
    const ds = d?.drafts ?? [];
    if (!ds.length) return "";
    const same = ds.every((x) => x.rounds === ds[0].rounds && x.teams === ds[0].teams);
    return same && ds[0].teams ? `${ds[0].rounds} rounds × ${ds[0].teams} managers × ${ds.length} draft${ds.length === 1 ? "" : "s"}` : `${ds.length} draft${ds.length === 1 ? "" : "s"}, keepers left out`;
  });
  const mixRows = $derived(managers.map((m) => ({ key: m.user_id, label: m.team_name, you: m.you, counts: m.early, total: m.early_total })));
  const timingRows = $derived(
    managers.map((m) => ({
      key: m.user_id,
      label: m.display_name,
      you: m.you,
      qb: m.seasons.map((s) => ({ season: s, round: m.first_qb_round[String(s)] ?? null })),
      te: m.seasons.map((s) => ({ season: s, round: m.first_te_round[String(s)] ?? null })),
    })),
  );
  const leagueParts = $derived(ORDER.filter((p) => (d?.league_early?.[p] ?? 0) > 0).map((p) => ({ key: p, label: POS_WORD[p], value: d?.league_early?.[p] ?? 0, color: color(p) })));
  const you = $derived(d?.you ?? null);
  const youParts = $derived(you ? ORDER.filter((p) => you.early[p] > 0).map((p) => ({ key: p, label: POS_WORD[p], value: you.early[p], color: color(p) })) : []);
  // the style chip's color: the position the style is about, the accent for depth, the muted ink for flexible
  const styleColor = (m: DraftManager) =>
    ({ early_qb: positionColor("QB"), late_qb: positionColor("QB"), early_te: positionColor("TE"), late_te: positionColor("TE"), rb: positionColor("RB"), wr: positionColor("WR"), depth: "var(--ll-accent)", flexible: "var(--ll-ink-3)" })[
      m.archetype.key
    ];
  const roundWords = (by: Record<string, number | null>, ss: number[]) => ss.map((s) => `${s}: ${by[String(s)] == null ? "none" : `R${by[String(s)]}`}`).join(" · ");
</script>

<main class="space-y-4" data-testid="draft">
  <ScreenHead eyebrow="Research · Draft" title={d?.league_name ? `${d.league_name}: draft tendencies` : "Draft tendencies"} testid="draft-head">
    {#snippet answer()}
      {#if ready && d}
        <span data-testid="draft-answer"
          >{d.basis === "rookie" ? `${d.counted_drafts} rookie draft${d.counted_drafts === 1 ? "" : "s"}` : `${seasons.length} ${kinds.length === 1 ? kinds[0] : "draft"}${seasons.length === 1 ? "" : "s"}`}{span ? ` (${span})` : ""}, {d.total_picks} picks{d.basis === "rookie" ? " in all; the startup draft is listed, not counted" : ""}. {clear} of {managers.length} managers
          {clear === 1 ? "has" : "have"} a clear tendency; {d.returning?.n} of {d.returning?.of} drafted in every season shown. Use it to see who takes a QB or TE before you and where
          value waits.</span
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
      <StatTile label={d.basis === "rookie" ? "Rookie drafts read" : "Drafts read"} value={d.counted_drafts ?? seasons.length} caption={seasons.join(", ")} testid="tile-drafts" />
      <StatTile label="Picks" value={d.total_picks?.toLocaleString()} caption={picksLine} testid="tile-picks" />
      <StatTile label="Returning managers" value="{d.returning?.n} / {d.returning?.of}" caption="drafted in every season shown" testid="tile-returning" />
      <StatTile label="Scoring" value={d.scoring_label ?? "—"} size="sm" caption={d.league_type === "dynasty" ? "dynasty league" : d.league_type === "keeper" ? "keeper league" : "redraft league"} testid="tile-scoring" />
    </div>

    <div class="space-y-4 wide:grid wide:grid-cols-[1.05fr_1.25fr_0.9fr] wide:items-start wide:gap-4 wide:space-y-0">
      <!-- column 1: the mix bars and the profiles -->
      <div class="space-y-4">
        <Card title="Early-round position mix" testid="draft-mix">
          <p class="mb-3 text-sm text-ink-3" data-testid="draft-basis">
            {d.basis === "rookie" ? `Rookie-draft picks in rounds 1–${earlyTo} (the first half of each rookie draft)` : `Picks in rounds 1–${earlyTo}`}{span ? `, ${span}` : ""}. Keepers are not picks.{d.basis === "rookie" ? " The startup draft is listed below, not counted." : ""}
          </p>
          <MixBars rows={mixRows} order={ORDER} />
          <div class="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-xs text-ink-2">
            {#each ORDER as p (p)}
              {#if (d.league_early?.[p] ?? 0) > 0}
                <span class="inline-flex items-center gap-1.5"><span class="inline-block h-2.5 w-2.5 rounded-sm" style="background:{color(p)}"></span>{POS_WORD[p]} ({Math.round((d.league_mix?.[p] ?? 0) * 100)}%)</span>
              {/if}
            {/each}
          </div>
        </Card>
        <Card title="Manager profiles" testid="draft-profiles">
          <p class="mb-2 text-sm text-ink-3">One style each, from the counts above and their QB and TE timing.</p>
          <div class="divide-y divide-line">
            {#each managers as m (m.user_id)}
              <div class="py-2" data-testid="profile-row" data-you={m.you || undefined}>
                <div class="flex items-center justify-between gap-2">
                  <span class="truncate text-sm font-semibold {m.you ? 'text-accent' : 'text-ink'}" title={m.team_name}>{m.display_name}{m.you ? " (you)" : ""}</span>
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
      </div>

      <!-- column 2: the timing, your tendencies, how to use this -->
      <div class="space-y-4">
        <Card title="QB and TE draft timing" testid="draft-timing">
          <p class="mb-2 text-sm text-ink-3">The round of each manager's first {d.basis === "rookie" ? "rookie " : ""}quarterback and first {d.basis === "rookie" ? "rookie " : ""}tight end, one dot per draft ({seasons.join(" / ")}).</p>
          <TimingDots rows={timingRows} {rounds} />
        </Card>
        {#if you}
          <Card title="Your drafting tendencies" tone="accent" testid="draft-you">
            <!-- the donut and its legend on one row, the facts under it as short labelled lines (never a run-on paragraph) -->
            <Donut parts={youParts} head="Your R1–{earlyTo}" sub="{you.early_total} picks" />
            <dl class="mt-3 grid grid-cols-[6.5rem_1fr] gap-x-3 gap-y-1.5 text-sm">
              <dt class="ll-label self-center">Style</dt>
              <dd class="text-ink-2"><span class="font-semibold text-ink">{you.archetype.label}.</span> {you.tendency}</dd>
              <dt class="ll-label self-center">First QB</dt>
              <dd class="tabnum text-ink-2">{roundWords(you.first_qb_round, you.seasons)}</dd>
              <dt class="ll-label self-center">First TE</dt>
              <dd class="tabnum text-ink-2">{roundWords(you.first_te_round, you.seasons)}</dd>
              <dt class="ll-label self-start pt-0.5">Drafted twice</dt>
              <dd class="text-ink-2">
                {#if you.repeat_picks.length}
                  <ul class="space-y-0.5">
                    {#each you.repeat_picks as p (p.player_name)}
                      <li>{p.player_name} <span class="text-ink-3">({p.seasons.join(", ")})</span></li>
                    {/each}
                  </ul>
                {:else if you.drafts > 1}
                  No player drafted twice.
                {:else}
                  One draft read.
                {/if}
              </dd>
            </dl>
          </Card>
        {/if}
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

      <!-- column 3: the takeaways and the league's mix -->
      <div class="space-y-4">
        <Card title="Key takeaways" testid="draft-takeaways">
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
          <Donut parts={leagueParts} head="All managers" sub="{d.league_early_total} picks" />
          <p class="mt-3 text-xs text-ink-3">Rounds 1–{earlyTo} of {d.basis === "rookie" ? "every rookie draft" : "every draft shown"}{d.kept ? `; ${d.kept} keeper slot${d.kept === 1 ? "" : "s"} left out` : ""}.</p>
          {#if (d.drafts ?? []).some((x) => !x.counted)}
            <p class="mt-1 text-xs text-ink-3" data-testid="draft-not-counted">Listed, not counted: {(d.drafts ?? []).filter((x) => !x.counted).map((x) => `${x.season} ${x.kind} draft (${x.rounds} rounds)`).join("; ")}.</p>
          {/if}
        </Card>
      </div>
    </div>
  {/if}
</main>
