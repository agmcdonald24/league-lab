<script lang="ts">
  // ---- IP-2 (Wave I-P): "Who should I start?" — for two to four players, the chance each scores the most this week
  // (GET /api/rankings/start: each player's range as the week's odds draw it, one copula for players of one game), the
  // call in words (under 55 in 100 a coin flip, 55–65 a lean, 65+ clear: the D6 scale) and how sure such a call is.
  // Quiet when the answer cannot be had (an old server, a fixture without it): the screen under it stands alone.
  import { startPath, type StartAnswer } from "../../lib/api";
  import { Remote } from "../../lib/remote.svelte";
  import { fmt, teamLabel } from "../../lib/theme";
  import Headshot from "../Headshot.svelte";
  import { callHeadline, inOrder } from "../../lib/compareCall"; // ---- ISAF B (Compare): one compact call, one order

  let {
    league,
    ids,
    onauth,
    testid = "start-answer",
    oncalled,
  }: { league: string; ids: string[]; onauth: () => void; testid?: string; oncalled?: (called: boolean) => void } = $props();

  const s = new Remote<StartAnswer>();
  const path = $derived(ids.length >= 2 ? startPath(league, ids) : null);
  $effect(() => s.load(path, onauth, true));
  const d = $derived(s.data);
  const colors = ["var(--ll-series-1)", "var(--ll-div-hot)", "var(--ll-accent)", "var(--ll-ink-3)"]; // Compare's first two, then two more
  // ---- ISAF B: the players in the screen's order (a, b, c, d), each wearing the colour of its place in that order —
  // the same order and colours as Compare's cards, tables and bars (the server lists the likeliest first)
  const shown = $derived(d ? inOrder(d.players, ids) : []);
  const colorOf = (g: string) => colors[ids.indexOf(g)] ?? colors[0];
  const head = $derived(d?.answer ? callHeadline(d.answer, d.players) : null);
  // the page's own sentence of the two projections stands in only while there is no call here
  $effect(() => oncalled?.(ids.length >= 2 && !s.error && !!d?.answer && !d.notice));
  const nameOf = (g: string) => d?.players.find((p) => p.gsis_id === g)?.player_name ?? g;
  const tally = (n: number) => ["", "", "two", "three", "four"][n] ?? String(n);
</script>

{#if ids.length >= 2 && !s.error}
  <section class="space-y-3 rounded-lg border border-line bg-surface p-4" style="box-shadow:var(--ll-shadow)" data-testid={testid} aria-live="polite">
    <h2 class="text-lg leading-tight font-extrabold">Who should I start?</h2>
    {#if !d}
      <div class="ll-skel h-16" role="status" data-testid={`${testid}-loading`}><span class="sr-only">Loading…</span></div>
    {:else if d.notice || !d.answer}
      <p class="text-ink-2" data-testid={`${testid}-notice`}>{d.notice ?? "Pick at least two players with a game this week."}</p>
      {#each d.missing as m (m.gsis_id)}<p class="text-sm text-ink-3">{nameOf(m.gsis_id)}: {m.why}.</p>{/each}
    {:else}
      {#if head?.tossUp}
        <p class="text-lg leading-tight font-extrabold text-ink" data-testid={`${testid}-call`}>{head.text}</p>
        <p class="text-sm leading-snug text-ink-2" data-testid={`${testid}-words`} data-verdict={d.answer.verdict}>{d.answer.words}</p>
      {:else}
        <p class="text-base leading-snug font-semibold text-ink wide:text-lg" data-testid={`${testid}-words`} data-verdict={d.answer.verdict}>{d.answer.words}</p>
      {/if}
      {#if d.started_note}<p class="text-sm leading-snug font-semibold text-warn" data-testid={`${testid}-started`}>{d.started_note}</p>{/if}
      <!-- ---- IR-1 (Wave I-R): a picked player who cannot play: "He is out", his status, its source and time — no chance -->
      {#if d.out?.length}
        <ul class="space-y-2" data-testid={`${testid}-out`}>
          {#each d.out as o (o.key)}
            <li class="grid grid-cols-[auto_minmax(0,1fr)_auto] items-center gap-x-2.5" data-testid={`${testid}-out-player`} data-gsis={o.gsis_id}>
              <Headshot url={o.headshot_url ?? null} name={o.player_name ?? undefined} team={o.team} size={32} />
              <span class="min-w-0">
                <span class="block truncate font-semibold">{o.player_name}</span>
                <span class="block text-xs leading-snug text-ink-3">{o.why ?? o.words}</span>
              </span>
              <span class="rounded-sm bg-raised px-1.5 py-0.5 text-[11px] font-bold tracking-wide whitespace-nowrap text-warn ring-1 ring-line-strong ring-inset">{o.status ?? "No number"}</span>
            </li>
          {/each}
        </ul>
      {/if}
      <!-- ---- end IR-1 -->
      <ul class="space-y-2 wide:max-w-2xl" data-testid={`${testid}-players`}>
        {#each shown as p, i (`${p.gsis_id}#${i}`)}
          <li class="grid grid-cols-[auto_minmax(0,1fr)_auto] items-center gap-x-2.5" data-testid={`${testid}-player`} data-gsis={p.gsis_id}>
            <Headshot url={p.headshot_url} name={p.player_name} team={p.team} size={32} />
            <span class="min-w-0">
              <span class="flex min-w-0 items-center gap-1.5"
                ><span class="h-2.5 w-2.5 shrink-0 rounded-full" style="background:{colorOf(p.gsis_id)}" aria-hidden="true" data-testid={`${testid}-dot`}></span><span class="truncate font-semibold">{p.player_name}</span></span
              >
              <span class="block truncate text-xs text-ink-3">{p.position} · {p.is_home === false ? "at" : "vs"} {teamLabel(p.opponent) ?? "—"} · {fmt.pts(p.proj_points)} pts projected</span>
              {#if p.starter_corrected}<span class="block text-xs leading-snug text-ink-2" data-testid={`${testid}-corrected`}>{p.starter_corrected.words}</span>{/if}<!-- ---- IQ-2 -->
              {#if p.pct_best != null}
                <span class="mt-1 block h-2 rounded-sm bg-sunken" aria-hidden="true">
                  <span class="block h-full rounded-sm" style="width:{Math.max(2, p.pct_best)}%;background:{colorOf(p.gsis_id)}"></span>
                </span>
              {/if}
            </span>
            {#if p.pct_best != null}
              <span class="tabnum text-right whitespace-nowrap" data-testid={`${testid}-pct`}><span class="text-lg font-extrabold">{p.pct_best}</span><span class="text-xs text-ink-3">&nbsp;in 100</span></span>
            {:else}
              <span class="text-right text-xs font-semibold whitespace-nowrap text-ink-3" data-testid={`${testid}-nocall`}>{p.starter_unclear ? "Starter unclear" : d.answer.verdict === "out" ? "Start him" : "no call"}</span>
            {/if}
          </li>
        {/each}
      </ul>
      {#if d.answer.verdict === "out"}
        <p class="text-xs leading-snug text-ink-3" data-testid={`${testid}-out-why`}>A player who cannot play, or whose status rarely plays, gets no chance and no call: there is nothing to compare.</p>
      {:else if d.answer.verdict === "no call"}
        <p class="text-xs leading-snug text-ink-3" data-testid={`${testid}-nocall-why`}>
          No chances are given: a projection may be on the wrong quarterback. Take him out to compare the others.
        </p>
      {:else}
        <p class="text-xs leading-snug text-ink-3" data-testid={`${testid}-unit`}>
          {d.players.length === 2 ? "Chances: how often each outscores the other" : `Chances: how often each scores the most of the ${tally(d.players.length)}`} this week, in {d.scoring} scoring.
        </p>
      {/if}
      <!-- ---- ISAF B: how sure such a call is (the calibration) and what the chances assume, on demand -->
      <details class="text-sm" data-testid={`${testid}-how`}>
        <summary class="inline-flex min-h-11 cursor-pointer items-center gap-1 font-semibold text-ink-2"
          ><span class="chev" aria-hidden="true">›</span>How sure this is and how it's calculated</summary
        >
        <div class="space-y-2 pt-1">
          <p class="text-sm leading-snug text-ink-2" data-testid={`${testid}-floor`}>{d.floor}</p>
          {#if d.multi_note}<p class="text-xs leading-snug text-ink-3" data-testid={`${testid}-multi`}>{d.multi_note}</p>{/if}
          <p class="text-xs leading-snug text-ink-3" data-testid={`${testid}-assumes`}>{d.assumes}</p>
        </div>
      </details>
    {/if}
  </section>
{/if}
