<script lang="ts">
  // ---- DY-8b: the game's line beside its film — OUR numbers, never the video's; labelled as ISAF data and set apart
  // from the uploader's credit. No line for the game: said, never another game's line.
  // ---- DY-8b round 3 (the brief § 4): a compact box score, "This game / Season average", from
  // GET /api/player/{gsis}/film/line?game_id=&league= (the marts; the league's scoring in both columns, the season average
  // over his completed appearances with this game included, the sample said). Null = unavailable → "—"; 0 → "0".
  // Joined by the actual game id only: an upload that is not one game has no box score.
  import { Unauthorized, filmLinePath, type FilmItem, type FilmLine, type FilmLineMetric } from "../../lib/api";
  import { teamLabel } from "../../lib/theme";
  import { pts1 } from "../../lib/card";
  import { getFilm, isAbort } from "../../lib/film";
  import { isGameId } from "../../lib/film-selection.svelte";

  let {
    gsis,
    league,
    item,
    onauth,
    scoring = null,
    testid = "film-line",
  }: { gsis: string; league: string | null; item: FilmItem; onauth: () => void; scoring?: string | null; testid?: string } = $props();

  let line = $state<FilmLine | null>(null);
  let status = $state<"idle" | "loading" | "none" | "ok">("idle");

  const game = $derived(isGameId(item.game_id) ? item.game_id : null);

  $effect(() => {
    const g = game;
    const l = league;
    const id = gsis;
    line = null;
    if (!g || !l) {
      status = "idle";
      return;
    }
    status = "loading";
    const ctl = new AbortController();
    getFilm<FilmLine>(filmLinePath(id, g, l), ctl.signal)
      .then((d) => {
        line = d;
        status = d && d.game_id === g && d.metrics?.length ? "ok" : "none";
      })
      .catch((e) => {
        if (isAbort(e)) return;
        if (e instanceof Unauthorized) onauth();
        status = "none";
      });
    return () => ctl.abort();
  });

  const isShare = (m: FilmLineMetric) => /share|_pct$/.test(m.key);
  const isPoints = (m: FilmLineMetric) => /points/.test(m.key);
  function cell(m: FilmLineMetric, v: number | null, avg: boolean): string {
    if (v === null || v === undefined || !Number.isFinite(v)) return "—";
    if (isShare(m)) return `${Math.round(100 * v)}%`;
    if (isPoints(m)) return pts1(v);
    return avg ? (Math.round(v * 10) / 10).toFixed(1) : String(Math.round(v * 10) / 10);
  }
  const head = $derived(
    `ISAF data · ${item.week != null ? `${item.phase === "post" ? "Postseason " : ""}Week ${item.week}` : "this game"}${item.opponent ? ` vs ${teamLabel(item.opponent)}` : ""}`,
  );
  // the API leaves out an average over fewer games than the points beside it (Compare's rule); say which games
  const short = $derived.by(() => {
    const n = (k: string) => line?.metrics.find((m) => m.key === k)?.n;
    const [e, p] = [n("expected_points"), n("fantasy_points")];
    return e !== undefined && p !== undefined && e < p ? { n: e, of: p } : null;
  });
  const scoringWords = $derived(line?.scoring?.name ?? scoring);
</script>

{#if game || item.scope === "game"}
  <div class="mt-3 rounded-lg border border-line bg-raised p-3 text-sm leading-snug" data-testid={testid} aria-label="Box score: ISAF data">
    <p class="ll-label mb-1">{head}</p>
    {#if !league}
      <p class="text-ink-3">Open a league to see his line for this game.</p>
    {:else if !game}
      <p class="text-ink-3" data-testid={`${testid}-none`}>No line for this upload: it is not tied to one game in our files.</p>
    {:else if status === "loading"}
      <div class="ll-skel h-5" role="status"><span class="sr-only">Loading…</span></div>
    {:else if status !== "ok" || !line}
      <p class="text-ink-3" data-testid={`${testid}-none`}>No line for this game in our files.</p>
    {:else}
      <table class="tabnum w-full text-sm" data-testid={`${testid}-table`}>
        <thead>
          <tr class="text-left text-xs text-ink-3">
            <th scope="col" class="py-1 font-semibold"><span class="sr-only">Stat</span></th>
            <th scope="col" class="py-1 text-right font-semibold">This game</th>
            <th scope="col" class="py-1 text-right font-semibold">Season average</th>
          </tr>
        </thead>
        <tbody>
          {#each line.metrics as m (m.key)}
            <tr class="border-t border-line" data-testid={`${testid}-row`} data-key={m.key}>
              <th scope="row" class="py-1 text-left font-normal text-ink-2">{m.label}</th>
              <td class="py-1 text-right font-semibold text-ink" data-testid={`${testid}-game`}>{cell(m, m.game, false)}</td>
              <td class="py-1 text-right text-ink-2" data-testid={`${testid}-avg`}>{cell(m, m.season_avg, true)}</td>
            </tr>
          {/each}
        </tbody>
      </table>
      <p class="mt-1 text-xs text-ink-3" data-testid={`${testid}-sample`}>
        Season average over {line.sample_n ?? "—"} game{line.sample_n === 1 ? "" : "s"} (this one included){line.season ? `, ${line.season}${line.phase === "post" ? " postseason" : ""}` : ""}{scoringWords
          ? `; points in ${scoringWords} scoring`
          : ""}.{#if short}
          Expected points are known for {short.n} of the {short.of}, so their average is left out.{/if} — means unavailable.
      </p>
    {/if}
    <p class="mt-1 text-xs text-ink-3">Our numbers from the play-by-play, not from the video.</p>
  </div>
{/if}
