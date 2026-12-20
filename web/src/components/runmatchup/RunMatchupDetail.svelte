<script lang="ts">
  // rm1.0 (Build B, Run matchup): the two-sided comparison — the offense's backs beside what the opposing defense
  // allowed, the league average as a marker, every rate with its sample (summed numerator / denominator), the coverage
  // of the contact data, why there is no call when there is none, and the conflicting facts of a Mixed call (never
  // averaged away). Stacked per metric on a phone (one track per metric: offense, defense, the league's marker), the
  // same tracks in a wider column on a desktop. Research only: nothing here moves a projection.
  import {
    RESEARCH_ONLY,
    RUN_LABEL,
    RUN_WINDOWS,
    rate,
    sample,
    thirdWords,
    windowLine,
    ybc,
    type PlayerRole,
    type RunMatchup,
    type RunMetric,
    type RunWindow,
  } from "../../lib/runMatchup";
  import { teamLabel } from "../../lib/theme";
  import Chips from "../Chips.svelte";
  import RunCallChip from "./RunCallChip.svelte";

  let {
    m,
    role = null,
    window = "last6",
    onwindow,
    receiving = null,
    head = true,
    testid = "run-detail",
  }: {
    m: RunMatchup;
    role?: PlayerRole | null;
    window?: RunWindow;
    onwindow?: (w: RunWindow) => void;
    receiving?: string | null;
    head?: boolean;
    testid?: string;
  } = $props();

  type Row = { key: string; label: string; o: RunMetric; d: RunMetric; l: RunMetric | null; fmt: (v: number | null | undefined) => string; friendlyHigh: boolean; note: string };
  const rows = $derived<Row[]>([
    { key: "ybc", label: "Space before contact", o: m.offense_unit.metrics.ybc, d: m.defense_unit.metrics.ybc, l: m.league.ybc, fmt: ybc, friendlyHigh: true, note: "yards before contact per carry (PFR)" },
    { key: "stuff", label: "Stopped at or behind the line", o: m.offense_unit.metrics.stuff, d: m.defense_unit.metrics.stuff, l: m.league.stuff, fmt: rate, friendlyHigh: false, note: "carries gaining 0 or fewer yards" },
    { key: "success", label: "Rushing success", o: m.offense_unit.metrics.success, d: m.defense_unit.metrics.success, l: m.league.success, fmt: rate, friendlyHigh: true, note: "carries with positive EPA" },
    { key: "short", label: "Short yardage", o: m.offense_unit.metrics.short_yardage, d: m.defense_unit.metrics.short_yardage, l: m.league.short_yardage, fmt: rate, friendlyHigh: true, note: "converted with 1–2 to go" },
    { key: "inside", label: "Stuffed inside", o: m.offense_unit.metrics.inside_stuff, d: m.defense_unit.metrics.inside_stuff, l: null, fmt: rate, friendlyHigh: false, note: "middle or guard gap (descriptive)" },
    { key: "outside", label: "Stuffed outside", o: m.offense_unit.metrics.outside_stuff, d: m.defense_unit.metrics.outside_stuff, l: null, fmt: rate, friendlyHigh: false, note: "tackle or end gap (descriptive)" },
  ]);
  // the track's scale: 0 to a little past the largest of the three values (a rate is a share, a yardage is yards)
  const span = (r: Row) => Math.max(r.o.value ?? 0, r.d.value ?? 0, r.l?.value ?? 0) * 1.25 || 1;
  const at = (v: number | null | undefined, r: Row) => (v === null || v === undefined ? null : Math.min(100, Math.max(0, (v / span(r)) * 100)));
  const off = $derived(teamLabel(m.offense) ?? m.offense);
  const def = $derived(teamLabel(m.defense) ?? m.defense);
  const cov = (c: number | null) => (c === null ? "no contact data" : `${(c * 100).toFixed(0)}% with contact data`);
  const fresh = (iso: string | null) =>
    iso ? new Date(iso).toLocaleString("en-US", { month: "short", day: "numeric", hour: "numeric", minute: "2-digit", timeZone: "America/New_York" }) + " ET" : "not loaded";
</script>

<div class="space-y-3 text-sm leading-snug" data-testid={testid} data-call={m.call ?? m.status}>
  {#if head}
    <div class="flex flex-wrap items-center gap-x-2 gap-y-1">
      <span class="ll-label">{RUN_LABEL}</span>
      <RunCallChip {m} testid={`${testid}-call`} />
      <span class="rounded border border-line px-1.5 py-0.5 text-[11px] font-semibold tracking-wide text-ink-3 uppercase" data-testid={`${testid}-research-only`}>{RESEARCH_ONLY}</span>
    </div>
  {/if}
  {#if onwindow}
    <Chips items={RUN_WINDOWS} current={window} label="Games counted" testid={`${testid}-window`} onpick={(k) => onwindow?.(k as RunWindow)} />
  {/if}
  {#if m.words}<p class="text-ink" data-testid={`${testid}-words`}>{m.words}</p>{/if}
  <p class="text-xs text-ink-3" data-testid={`${testid}-window-line`}>{windowLine(m)}</p>

  {#if m.reasons.length}
    <div class="rounded-md bg-sunken px-3 py-2" data-testid={`${testid}-reasons`}>
      <p class="font-semibold text-ink-2">{m.call ? "Data notes" : "No call this week"}</p>
      <ul class="mt-1 list-disc space-y-0.5 pl-5 text-ink-2">
        {#each m.reasons as r (r)}<li>{r}</li>{/each}
      </ul>
    </div>
  {/if}

  <ul class="space-y-2.5" data-testid={`${testid}-metrics`}>
    {#each rows as r (r.key)}
      <li class="rounded-md border border-line bg-surface px-3 py-2" data-testid={`${testid}-metric`} data-metric={r.key}>
        <div class="flex flex-wrap items-baseline justify-between gap-x-2">
          <span class="font-semibold">{r.label}</span>
          <span class="text-[11px] text-ink-3">{r.note}</span>
        </div>
        <!-- the track: offense (O) and defense (D) on one scale, the league's average as a line -->
        <div class="relative mt-2 h-5 rounded-full bg-sunken" aria-hidden="true">
          {#if r.l && at(r.l.value, r) !== null}<span class="absolute top-[-3px] bottom-[-3px] w-0.5 bg-ink-3" style="left:{at(r.l.value, r)}%" data-testid={`${testid}-league-marker`}></span>{/if}
          {#if at(r.o.value, r) !== null}<span class="absolute top-0.5 grid h-4 w-4 -translate-x-1/2 place-items-center rounded-full bg-accent text-[9px] font-bold text-on-accent" style="left:{at(r.o.value, r)}%">O</span>{/if}
          {#if at(r.d.value, r) !== null}<span class="absolute top-0.5 grid h-4 w-4 -translate-x-1/2 place-items-center rounded-full bg-ink-2 text-[9px] font-bold text-page" style="left:{at(r.d.value, r)}%">D</span>{/if}
        </div>
        <dl class="mt-1.5 grid grid-cols-3 gap-2 text-xs">
          <div><dt class="text-ink-3">{off} backs</dt><dd class="tabnum font-semibold text-ink" data-testid={`${testid}-off-${r.key}`}>{r.fmt(r.o.value)}</dd><dd class="tabnum text-ink-3">{sample(r.o)}</dd>{#if thirdWords(r.o.pct)}<dd class="text-ink-3">{thirdWords(r.o.pct)}</dd>{/if}</div>
          <div><dt class="text-ink-3">{def} defense</dt><dd class="tabnum font-semibold text-ink" data-testid={`${testid}-def-${r.key}`}>{r.fmt(r.d.value)}</dd><dd class="tabnum text-ink-3">{sample(r.d)}</dd>{#if thirdWords(r.d.pct)}<dd class="text-ink-3">{thirdWords(r.d.pct)}</dd>{/if}</div>
          <div><dt class="text-ink-3">League</dt><dd class="tabnum font-semibold text-ink-2">{r.l ? r.fmt(r.l.value) : "—"}</dd><dd class="tabnum text-ink-3">{r.l ? sample(r.l) : ""}</dd></div>
        </dl>
      </li>
    {/each}
  </ul>

  {#if m.conflicts.length}
    <div data-testid={`${testid}-conflicts`}>
      <p class="font-semibold text-ink-2">Why it is Mixed: the facts disagree</p>
      <ul class="mt-1 list-disc space-y-0.5 pl-5 text-ink-2">{#each m.conflicts as f (f)}<li>{f}</li>{/each}</ul>
    </div>
  {/if}

  {#if role}
    <div class="rounded-md bg-sunken px-3 py-2" data-testid={`${testid}-role`} data-thin={role.thin}>
      <p class="ll-label">Player role</p>
      <p class="mt-0.5 text-ink">{role.words}</p>
      {#if role.projected_carries !== null}<p class="text-xs text-ink-3">Projected carries this week: <span class="tabnum">{role.projected_carries.toFixed(1)}</span> (the projection's own line, unchanged).</p>{/if}
    </div>
  {/if}

  {#if receiving}<p class="text-ink-2" data-testid={`${testid}-receiving`}>{receiving}</p>{/if}

  <p class="text-xs text-ink-3" data-testid={`${testid}-samples`}>
    {off} offense: {m.offense_unit.games} games, {m.offense_unit.carries ?? "—"} eligible RB carries, {cov(m.offense_unit.coverage)}.
    {def} defense: {m.defense_unit.games} games, {m.defense_unit.carries ?? "—"} RB carries faced, {cov(m.defense_unit.coverage)}.
    Play-by-play loaded {fresh(m.source_dates.pbp_loaded_at)}; contact data (PFR) loaded {fresh(m.source_dates.pfr_loaded_at)}{m.source_dates.pfr_last_week ? ` through week ${m.source_dates.pfr_last_week}` : ""}.
  </p>
  <p class="text-xs text-ink-3" data-testid={`${testid}-honest`}>{m.not_ol_words} {m.rules.words} Not in the projection.</p>
</div>
