<script lang="ts">
  import type { LineupRow } from "../lib/api";
  import { withContext, type LinkContext } from "../lib/md";
  import { shortName } from "../lib/names.svelte";
  import { paneLink, type PaneOptions } from "../lib/pane.svelte";
  import { AVAILABILITY_CHIPS } from "../lib/shapes";
  import { NO_PROJECTION, NO_PROJECTION_TITLE } from "../lib/card"; // ---- IG-1
  import { slotShort } from "../lib/week"; // the phone's short slot word (Superflex → SF)
  import Headshot from "./Headshot.svelte";
  import TeamBadge from "./TeamBadge.svelte";

  // IB-1 (Wave I-B): `pane` — a tap on a name opens the research pane (lib/pane.svelte.ts) with these options
  let {
    rows,
    full = false,
    ctx,
    testid,
    pane,
    margins = false,
    total = null,
  }: { rows: LineupRow[]; full?: boolean; ctx: LinkContext; testid: string; pane?: (r: LineupRow) => PaneOptions; margins?: boolean; total?: number | null } = $props();
  // ---- IX-4: the recommended lineup's marks — who is in this slot in the provider now, and a starter to check first
  type Marked = LineupRow & { now_words?: string | null; check_words?: string | null };
  const nowWords = (r: LineupRow) => (r as Marked).now_words ?? "";
  const checkWords = (r: LineupRow) => (r as Marked).check_words ?? "";
  // ---- end IX-4
  // ---- IF-4 (the decision-quality review's table): the margin column only where a row has one, and each margin names
  // its comparator ("4.63 over Lloyd"; "no eligible reserve" when the slot would be empty — the margin is then his whole
  // projection, not a gap to a player); `margins` shows it on the starters' table
  const showMargin = $derived((full || margins) && rows.some((r) => r.margin !== null && r.margin !== undefined));
  const vsWords = (r: LineupRow) => r.margin_words ?? "";
  // ---- end IF-4
  // injury / lock / empty-slot flags: under the name (IA-1; was a column only when some row had one)
  // ---- IU-3: one rounding on every screen — a projection and a margin to one decimal, as Rankings, Waivers, Team and the card print them
  const num = (v: number | null) => (v === null || v === undefined ? "—" : v.toFixed(1));
  // I0-A: the availability overlay's reason for an OUT / DOUBTFUL / IR chip ("Out (ankle) · ESPN, Oct 2 2:35 PM ET")
  const reason = (r: LineupRow) => (r as LineupRow & { reason?: string | null }).reason ?? "";
  const sitsNow = (r: LineupRow) => (r as LineupRow & { sits?: boolean }).sits === true; // ---- IS-2
  // IA-1: "J. Jefferson" in a narrow table (unique initials within this list; a defense keeps its name), the whole name above
  const names = $derived(rows.map((r) => r.player_name));
  // ---- IC-2 (Wave I-C): a team unit (MyFantasyLeague's team QB / kicker) has no face: its team's badge instead
  const UNIT_POSITIONS = new Set(["TMQB", "TMPK"]);
  const isUnit = (r: LineupRow) => UNIT_POSITIONS.has(r.position ?? "");
  // ---- end IC-2
  // the redesign: the slot in its player's position colour (the tokens of docs/DESIGN.md); an empty slot muted
  const POS = new Set(["qb", "rb", "wr", "te", "k", "def"]);
  function posColor(r: LineupRow): string {
    const p = (r.position ?? "").toLowerCase();
    return r.player_name ? `var(--ll-pos-${POS.has(p) ? p : "def"})` : "var(--ll-ink-3)";
  }
</script>

<!-- the columns follow the table's own width (a container query), not the window's: with the player card open beside a
     two-column screen the table is as narrow as a phone while the window is still wide -->
<div class="@container">
<table class="w-full table-fixed border-collapse text-base" data-testid={testid}>
  <thead>
    <tr class="ll-label border-b border-line text-left">
      <th class="w-[4.25rem] py-1.5 pr-1 font-medium @md:w-[4.75rem]">Slot</th>
      <th class="py-1.5 pr-1 font-medium">Player</th>
      <th class="w-[3.25rem] py-1.5 text-right font-medium">Proj</th>
      {#if showMargin}<th class="hidden w-[7.5rem] py-1.5 text-right font-medium @md:table-cell" title="What your lineup loses without him, and who would come in">Margin</th>{/if}
    </tr>
  </thead>
  <tbody>
    {#each rows as r, i (i)}
      <tr class="border-b border-line align-middle last:border-0">
        <td class="py-1.5 pr-1 text-sm font-bold whitespace-nowrap" style="color:{posColor(r)}" title={r.slot}
          ><span class="@md:hidden" aria-hidden={slotShort(r.slot) !== r.slot}>{slotShort(r.slot)}</span>{#if slotShort(r.slot) !== r.slot}<span class="sr-only @md:not-sr-only">{r.slot}</span>{:else}<span class="hidden @md:inline">{r.slot}</span>{/if}</td
        >
        <td class="py-1.5 pr-1 leading-snug">
          <div class="flex min-w-0 items-center gap-2">
            {#if r.player_name && isUnit(r)}<span class="inline-flex w-8 shrink-0 justify-center" data-testid="unit-badge"
                ><TeamBadge team={r.team ?? null} /></span
              >{:else if r.player_name}<Headshot url={r.headshot_url ?? null} team={r.team ?? null} size={32} />{/if}
            <div class="min-w-0 break-words">
              {#if r.gsis_id && r.player_name}
                <a
                  class="ll-link"
                  href={withContext(`/player/${r.gsis_id}`, ctx)}
                  aria-label={r.player_name}
                  data-testid="lineup-name"
                  {@attach paneLink(pane ? r.gsis_id : null, pane?.(r))}
                  ><span class="@md:hidden" data-testid="short-name">{shortName(r.player_name, r.position, names)}</span><span class="hidden @md:inline"
                    >{r.player_name}</span
                  ></a
                >
              {:else}
                {r.player_name ?? "—"}
              {/if}
              <!-- IA-1: the flag (OUT / IR chip, locked, an injury tag) under the name: the name keeps the row's width on a phone -->
              {#if r.flag}<div class="text-xs leading-snug text-warn" data-testid="lineup-flag"
                  >{#if AVAILABILITY_CHIPS.has(r.flag)}<span
                      class="inline-block rounded border border-current px-1 py-px text-[0.7rem] font-bold tracking-wide"
                      title={reason(r)}
                      data-testid="avail-chip">{r.flag}</span
                    >{:else}{r.flag}{/if}</div
                >{/if}
              <!-- ---- IG-1: no projection row: the words under the name (a dash in the Proj column; never 0.00) -->
              {#if r.no_projection && !(r.flag ?? "").includes(NO_PROJECTION)}<div class="text-xs leading-snug text-ink-3" data-testid="no-projection">{NO_PROJECTION}</div>{/if}
              {#if showMargin && r.margin !== null}<div class="tabnum text-xs text-ink-3 @md:hidden" data-testid="margin-line"
                  >{#if vsWords(r).startsWith("no eligible")}no eligible reserve{:else}margin {r.margin.toFixed(1)}{vsWords(r) ? ` ${vsWords(r)}` : ""}{/if}</div
                >{/if}
              <!-- ---- IX-4: the row differs from the provider's lineup (words, not colour alone); a starter to check first -->
              {#if nowWords(r)}<div class="text-xs leading-snug font-semibold text-warn" data-testid="lineup-now">≠ {nowWords(r)}</div>{/if}
              {#if checkWords(r)}<div class="text-xs leading-snug font-semibold text-ink-2" data-testid="lineup-check">? {checkWords(r)}</div>{/if}
              <!-- IS-2: a player who sits this week shows why beside his 0 in every table, not only the full list -->
              {#if (full || sitsNow(r)) && reason(r)}<div class="text-xs leading-snug text-ink-3" data-testid="avail-reason">{reason(r)}</div>{/if}
            </div>
          </div>
        </td>
        <td class="tabnum py-1.5 text-right font-semibold" title={r.no_projection ? NO_PROJECTION_TITLE : undefined} data-testid="lineup-proj"
          >{num(r.value)}{#if r.no_projection}<span class="sr-only"> ({NO_PROJECTION})</span>{/if}</td
        ><!-- IG-1: the title says why there is no number -->
        {#if showMargin}<td class="tabnum hidden py-1.5 text-right text-ink-2 @md:table-cell" data-testid="margin-cell"
            >{#if r.margin !== null && vsWords(r).startsWith("no eligible")}<span class="text-xs text-ink-3">no eligible reserve</span>{:else if r.margin !== null}{r.margin.toFixed(
                1,
              )}{#if vsWords(r)}<span class="block text-xs text-ink-3">{vsWords(r)}</span>{/if}{/if}</td
          >{/if}
      </tr>
    {/each}
  </tbody>
  {#if total !== null && total !== undefined}<!-- ---- IX-4: the table's own total -->
    <tfoot>
      <tr class="border-t border-line-strong">
        <td class="py-1.5 pr-1 text-sm font-semibold text-ink-3" colspan="2" data-testid="lineup-total-label">Projected total</td>
        <td class="tabnum py-1.5 text-right font-bold" data-testid="lineup-total">{total.toFixed(1)}</td>
        {#if showMargin}<td class="hidden @md:table-cell"></td>{/if}
      </tr>
    </tfoot>
  {/if}
</table>
</div>
