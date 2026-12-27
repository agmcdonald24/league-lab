<script lang="ts">
  // ---- TR-1: every back with work behind this line, not only the lead: carries, red-zone carries and snaps with their
  // denominators. A tap opens his player card over the page. The together / apart split shows only with enough games.
  import type { TrBack, TrGame, TrRosterSlot } from "../../lib/api";
  import { openPlayer } from "../../lib/player-drawer.svelte";
  import { teamLabel } from "../../lib/theme";
  import { availClass, availTag, gamesWords, ofWords, pctWords, SLOT_WORDS, weekWords } from "../../lib/trenches";
  import Headshot from "../Headshot.svelte";

  let { d, mine }: { d: TrGame; mine: ReadonlyMap<string, TrRosterSlot> } = $props();
  const stats = (b: TrBack) => [
    { key: "carries", label: "Team rushes", n: b.carries, den: b.team_rushes },
    { key: "rz", label: "Red-zone rushes", n: b.rz_carries, den: b.team_rz_rushes },
    { key: "snaps", label: "Snaps", n: b.offense_snaps, den: b.team_snaps },
  ];
  const halves = $derived(
    d.splits?.status === "ready"
      ? ([{ label: "Both played", s: d.splits.together }, { label: "Only one played", s: d.splits.apart }] as const).flatMap((x) => (x.s ? [{ label: x.label, s: x.s }] : []))
      : [],
  );
</script>

<section class="space-y-2 rounded-lg border border-line bg-surface p-3 wide:p-4" style="box-shadow:var(--ll-shadow)" aria-labelledby="trenches-backs-h" data-testid="trenches-backs">
  <h4 id="trenches-backs-h" class="text-lg font-bold">{teamLabel(d.offense)} backfield</h4>
  {#if d.backs.length === 0}
    <p class="ll-empty text-sm">No back has a carry or a snap in the games covered.</p>
  {/if}
  <ul class="-mx-1 divide-y divide-line">
    {#each d.backs as b (b.gsis_id)}
      {@const own = mine.get(b.gsis_id)}
      <li>
        <button
          type="button"
          class="block w-full rounded-md px-1 py-2.5 text-left hover:bg-raised"
          onclick={(e) => openPlayer(b.gsis_id, { origin: "matchups", context: { name: b.player_name }, returnFocus: e.currentTarget })}
          data-testid="trenches-back"
          data-gsis={b.gsis_id}
          data-own={own ?? undefined}
        >
          <span class="flex items-center gap-3">
            <Headshot url={b.headshot_url} name="" team={d.offense} size={40} />
            <span class="min-w-0 flex-1">
              <span class="block font-semibold text-ink">{b.player_name}</span>
              <span class="flex flex-wrap items-center gap-x-2 text-xs text-ink-3">
                {#if own}<span class="rounded-sm bg-accent-soft px-1.5 py-0.5 font-bold text-accent" data-testid="trenches-back-own">★ {SLOT_WORDS[own]}</span>{/if}
                {#if availTag(b.availability)}<span class="font-semibold {availClass(b.availability)}">{b.availability?.words}</span>{/if}
                {#if b.games != null}<span>{b.games}{b.team_games != null ? ` of ${b.team_games}` : ""} games</span>{/if}
                {#if b.returning}<span class="font-semibold text-accent">Returning</span>{/if}
              </span>
            </span>
            <span class="text-lg text-ink-3" aria-hidden="true">›</span>
          </span>
          <span class="mt-2 grid grid-cols-3 gap-2">
            {#each stats(b) as s (s.key)}
              <span class="min-w-0" data-testid={`trenches-back-${s.key}`}>
                <span class="block text-xs text-ink-3">{s.label}</span>
                <span class="tabnum block leading-tight font-bold {s.n == null || !s.den ? 'text-sm text-ink-3' : ''}">{pctWords(s.n, s.den)}</span>
                {#if s.n != null && s.den != null}<span class="tabnum block text-xs text-ink-3">{ofWords(s.n, s.den)}</span>{/if}
              </span>
            {/each}
          </span>
          {#if b.note}<span class="mt-1.5 block text-xs leading-snug text-ink-2">{b.note}</span>{/if}
        </button>
      </li>
    {/each}
  </ul>
  {#if d.splits && d.splits.status !== "missing"}
    <div class="space-y-2 border-t border-line pt-3 text-sm" data-testid="trenches-splits" data-status={d.splits.status}>
      <h5 class="font-semibold">Together and apart</h5>
      {#if halves.length}
        <div class="grid grid-cols-1 gap-3 sm:grid-cols-2">
          {#each halves as h (h.label)}
            <div>
              <p class="text-xs text-ink-3">{h.label} · {gamesWords(h.s.games)}{h.s.weeks.length ? `, ${weekWords(h.s.weeks)}` : ""}</p>
              {#each h.s.rows as r (r.gsis_id)}<p class="flex justify-between gap-2"><span class="min-w-0">{r.player_name}</span><span class="tabnum shrink-0"><strong>{pctWords(r.carries, r.team_rushes)}</strong> <span class="text-xs text-ink-3">{ofWords(r.carries, r.team_rushes)}</span></span></p>{/each}
            </div>
          {/each}
        </div>
      {/if}
      {#if d.splits.words}<p class="text-ink-2">{d.splits.words}</p>{/if}
    </div>
  {/if}
</section>
