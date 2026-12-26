<script lang="ts">
  // ---- IN-2 (Wave I-N): the trade calculator without a league (/trade-calc?league=ref:…&give=&get=). Two sides, any
  // player added by search (six a side; picks are not in scope), priced in the scoring the picker holds. The answer
  // first: the gap in words with its uncertainty and how much of it is one player; then each side's value and the range
  // of its season points; per player his value, position rank and weekly outlook; the roster-spot effect of an uneven
  // trade (stated, not added in); what a league would add. The package is the URL (a copied link opens the same trade).
  // GET /api/trade-calc/free (api/league_lab_api/freetrade.py).
  import { ApiError, freeTradePath, get, paths, Unauthorized, type FreeTrade, type FreeTradePlayer, type FreeTradeSide, type Hit } from "../../lib/api";
  import { MediaQuery } from "svelte/reactivity";
  import { comboMove, countWords } from "../../lib/combo";
  import { openPane } from "../../lib/pane.svelte";
  import { route, setParams } from "../../lib/router.svelte";
  import { CALC_FOOT, refAssumes, refLabel } from "../../lib/refleague";
  import { fmt } from "../../lib/theme";
  import Card from "../Card.svelte";
  import Expander from "../Expander.svelte";
  import PosBadge from "../PosBadge.svelte";
  import ScreenHead from "../ScreenHead.svelte";
  import TeamBadge from "../TeamBadge.svelte";
  import ProvenanceLine from "../provenance/ProvenanceLine.svelte"; // ---- IR-4

  let { league, onauth }: { league: string; onauth: () => void } = $props();

  const MAX = 6;
  const ID = /^00-\d{7}$/;
  const params = $derived(route.current.params);
  const sideIds = (v: string | null) => [...new Set((v ?? "").split(",").map((x) => x.trim()).filter((x) => ID.test(x)))].slice(0, MAX);
  const give = $derived(sideIds(params.get("give")));
  const getIds = $derived(sideIds(params.get("get")));

  let answer = $state<FreeTrade | null>(null);
  let error = $state<string | null>(null);
  let loading = $state(false);
  // names of players added in this visit, before the answer names them
  const names = $state<Record<string, { name: string; pos: string | null; team: string | null }>>({});

  $effect(() => {
    const l = league;
    const g = give;
    const t = getIds;
    error = null;
    if (!g.length && !t.length) {
      answer = null;
      return;
    }
    const path = freeTradePath(l, g, t);
    loading = true;
    get<FreeTrade>(path)
      .then((a) => {
        if (league !== l || path !== freeTradePath(league, give, getIds)) return;
        answer = a;
      })
      .catch((e) => {
        if (e instanceof Unauthorized) onauth();
        else error = e instanceof ApiError && e.status === 400 ? e.message : e instanceof Error ? e.message : String(e);
      })
      .finally(() => (loading = false));
  });

  function setSide(side: "give" | "get", ids: string[]) {
    setParams({ [side]: ids.length ? ids.join(",") : null });
  }
  function add(side: "give" | "get", h: Hit) {
    const cur = side === "give" ? give : getIds;
    const other = side === "give" ? getIds : give;
    if (cur.includes(h.gsis_id) || cur.length >= MAX) return;
    names[h.gsis_id] = { name: h.player_name, pos: h.position, team: h.nfl_team };
    if (other.includes(h.gsis_id)) setParams({ [side === "give" ? "get" : "give"]: other.filter((x) => x !== h.gsis_id).join(",") || null, [side]: [...cur, h.gsis_id].join(",") });
    else setSide(side, [...cur, h.gsis_id]);
  }
  function remove(side: "give" | "get", id: string) {
    setSide(side, (side === "give" ? give : getIds).filter((x) => x !== id));
  }
  function swap() {
    setParams({ give: getIds.length ? getIds.join(",") : null, get: give.length ? give.join(",") : null });
  }

  // the search per side: two letters → /api/search on this scoring (a 150 ms pause)
  let q = $state<{ give: string; get: string }>({ give: "", get: "" });
  let asked = $state<{ give: string; get: string }>({ give: "", get: "" }); // the search the hits answer
  let hits = $state<{ give: Hit[]; get: Hit[] }>({ give: [], get: [] });
  const timers: Record<string, ReturnType<typeof setTimeout> | undefined> = {};
  function onSearch(side: "give" | "get") {
    clearTimeout(timers[side]);
    const text = q[side].trim();
    if (text.length < 2) {
      hits[side] = [];
      return;
    }
    const l = league;
    timers[side] = setTimeout(() => {
      get<Hit[]>(paths.search(l, text))
        .then((h) => {
          if (q[side].trim() !== text) return;
          hits[side] = h.filter((x) => ID.test(x.gsis_id)).slice(0, 8);
          active[side] = 0;
          asked[side] = text;
        })
        .catch((e) => e instanceof Unauthorized && onauth());
    }, 150);
  }
  let active = $state<{ give: number; get: number }>({ give: 0, get: 0 }); // the hit the arrows are on
  function searchKeys(e: KeyboardEvent, side: "give" | "get") {
    const to = comboMove(e, active[side], hits[side].length);
    if (to !== null) {
      e.preventDefault();
      active[side] = to;
      document.getElementById(`ft-${side}-opt-${to}`)?.scrollIntoView({ block: "nearest" });
    } else if (e.key === "Enter" && hits[side][active[side]]) pickHit(side, hits[side][active[side]]);
    else if (e.key === "Escape") hits[side] = [];
  }
  // under 1024 px the two sides come first (the fields stay in reach while the trade is built), the verdict under them
  const wide = new MediaQuery("min-width: 64rem");
  function pickHit(side: "give" | "get", h: Hit) {
    add(side, h);
    q[side] = "";
    hits[side] = [];
  }

  const rowOf = (side: FreeTradeSide | undefined, id: string) => side?.players.find((p) => p.gsis_id === id) ?? null;
  const v0 = (v: number | null | undefined) => (v === null || v === undefined ? "—" : fmt.whole(v));
  const tone = $derived(answer?.verdict.even ? "even" : answer?.verdict.lean === "get" ? "good" : answer?.verdict.lean === "give" ? "bad" : "none");
  const maxV = $derived(Math.max(1, answer?.give.value ?? 0, answer?.get.value ?? 0));
  const shown = $derived(answer);
  const both = $derived(!!shown?.give.players.length && !!shown.get.players.length); // an empty side is not worth 0: nothing to compare yet
  // ---- IZ-2 (Wave I-Z): the five questions without a league — what applies here (who cannot play, no projection, how
  // sure the numbers are), and what a league would add (both lineups, the cut, the claim beside the trade)
  const flags = $derived(
    shown
      ? [...shown.give.players, ...shown.get.players].flatMap((p) =>
          p.no_projection ? [`${p.player_name}: no projection${p.why ? ` (${p.why})` : ""}`] : p.outlook?.out ? [`${p.player_name}: ${p.outlook.out}${p.outlook.why ? ` (${p.outlook.why})` : ""}`] : [],
        )
      : [],
  );
</script>

{#snippet player(side: "give" | "get", id: string, p: FreeTradePlayer | null)}
  {@const n = names[id]}
  <li class="flex min-h-14 items-center gap-2.5 px-3 py-2" data-testid={`ft-${side}-row`} data-id={id}>
    <span class="min-w-0 flex-1">
      <span class="block truncate text-base font-semibold">
        <a
          class="ll-name"
          href={`/player/${id}?league=${encodeURIComponent(league)}`}
          onclick={(e) => {
            if (e.metaKey || e.ctrlKey || e.shiftKey || e.button !== 0) return;
            e.preventDefault();
            openPane(id, { from: "search", context: { name: p?.player_name ?? n?.name ?? id } });
          }}
          data-testid={`ft-${side}-name`}>{p?.player_name ?? n?.name ?? id}</a
        >
      </span>
      <span class="flex flex-wrap items-center gap-x-1.5 gap-y-0.5 text-xs text-ink-3">
        <PosBadge pos={p?.position ?? n?.pos} />
        {#if (p?.position ?? n?.pos) !== "DEF"}<TeamBadge team={p?.team ?? n?.team} />{/if}
        {#if p && !p.no_projection}
          <span>{p.position}{p.value_rank_pos} by value</span>
          {#if p.outlook}
            <span>·</span>
            {#if p.outlook.bye}<span>bye in week {p.outlook.week}</span>
            {:else if p.outlook.out}<span class="text-warn" data-testid="ft-outlook-out" title={p.outlook.why ?? ""}>week {p.outlook.week}: out — {p.outlook.why ?? p.outlook.out}</span><!-- ---- IR-1 -->
            {:else if p.outlook.points !== null}<span data-testid="ft-outlook"
                >week {p.outlook.week}: {fmt.pts(p.outlook.points)}{#if p.outlook.p10 !== null && p.outlook.p90 !== null}&nbsp;({fmt.whole(p.outlook.p10)}–{fmt.whole(p.outlook.p90)}){/if}</span
              >{/if}
            {#if p.outlook.per_game !== null}<span>· {fmt.pts(p.outlook.per_game)} per game over the season left</span>{/if}
          {/if}
        {:else if p?.out}
          <!-- ---- IR-1 (Wave I-R): out indefinitely: no value, the reason with its source and time -->
          <span class="text-warn" data-testid="ft-out">{p.why}</span>
        {:else if p?.no_projection}
          <span class="text-warn">no projection: unknown, not zero</span>
        {/if}
      </span>
    </span>
    <span class="shrink-0 text-right">
      <span class="block text-lg font-bold tabnum" title="Season points above the best free player at his position">{p ? v0(p.value) : "…"}</span>
      {#if p && p.ros_points !== null && p.ros_points !== undefined}<span class="block text-xs text-ink-3 tabnum">{fmt.whole(p.ros_points)} pts</span>{/if}
    </span>
    <button type="button" class="grid h-10 w-10 shrink-0 place-items-center rounded-md text-ink-3 hover:bg-raised hover:text-ink" aria-label={`Remove ${p?.player_name ?? n?.name ?? id}`} onclick={() => remove(side, id)} data-testid={`ft-${side}-remove`}
      >×</button
    >
  </li>
{/snippet}

{#snippet sideCard(side: "give" | "get", ids: string[], title: string)}
  {@const s = side === "give" ? shown?.give : shown?.get}
  <Card {title} pad={false} testid={`ft-side-${side}`}>
    <div class="-mt-1 px-3 pb-2">
      <label class="sr-only" for={`ft-q-${side}`}>Add a player to “{title}”</label>
      <input
        id={`ft-q-${side}`}
        class="ll-input w-full py-1.5 text-sm"
        type="search"
        placeholder={ids.length >= MAX ? `Six players is the most a side takes` : "Add a player: type a name"}
        autocomplete="off"
        disabled={ids.length >= MAX}
        bind:value={q[side]}
        oninput={() => onSearch(side)}
        onkeydown={(e) => searchKeys(e, side)}
        role="combobox"
        aria-autocomplete="list"
        aria-expanded={hits[side].length > 0}
        aria-controls={`ft-${side}-opts`}
        aria-activedescendant={hits[side].length ? `ft-${side}-opt-${active[side]}` : undefined}
        data-testid={`ft-search-${side}`}
      />
      <span class="sr-only" role="status">{asked[side] && asked[side] === q[side].trim() ? countWords(hits[side].length) : ""}</span>
      {#if hits[side].length}
        <ul id={`ft-${side}-opts`} role="listbox" aria-label="Players" class="mt-1 max-h-72 overflow-y-auto rounded-md border border-line" data-testid={`ft-hits-${side}`}>
          {#each hits[side] as h, i (h.gsis_id)}
            <li role="presentation">
              <button type="button" id={`ft-${side}-opt-${i}`} role="option" aria-selected={i === active[side]} tabindex="-1" class="block min-h-11 w-full px-3 py-2 text-left text-base hover:bg-raised {i === active[side] ? 'bg-accent-soft' : ''}" onclick={() => pickHit(side, h)} data-testid={`ft-hit-${side}`}>{h.label}</button>
            </li>
          {/each}
        </ul>
      {/if}
    </div>
    {#if ids.length}
      <ul class="divide-y divide-line border-t border-line">
        {#each ids as id (id)}{@render player(side, id, rowOf(s, id))}{/each}
      </ul>
      {#if s}
        <p class="border-t border-line px-3 py-2 text-sm text-ink-2" data-testid={`ft-total-${side}`}>
          Value <strong class="text-ink tabnum">{v0(s.value)}</strong>
          {#if s.ros_points !== null}· {fmt.whole(s.ros_points)} season points{#if s.low !== null && s.high !== null}, likely {fmt.whole(s.low)}–{fmt.whole(s.high)}{/if}{/if}
        </p>
      {/if}
    {:else}
      <p class="border-t border-line px-3 py-3 text-sm text-ink-3">No player yet.</p>
    {/if}
  </Card>
{/snippet}

{#snippet sides()}
  <div class="grid grid-cols-1 gap-3 wide:grid-cols-2">
    {@render sideCard("give", give, "You give")}
    {@render sideCard("get", getIds, "You get")}
  </div>
  {#if give.length || getIds.length}
    <div class="flex justify-center"><button type="button" class="min-h-10 rounded-md border border-line px-4 text-sm font-semibold" onclick={swap} data-testid="ft-swap">Swap sides</button></div>
  {/if}
{/snippet}

<main class="space-y-4" data-testid="free-trade">
  <ScreenHead eyebrow="Trades" title="Trade calculator">
    {#snippet answer()}
      Any two sides, in {refLabel(league)}: what each side is worth over the rest of the regular season, and whether the gap is bigger than the
      uncertainty.
    {/snippet}
  </ScreenHead>

  {#if !wide.current}{@render sides()}{/if}

  <Card tone={shown && tone !== "none" ? "accent" : "plain"} testid="ft-verdict">
    {#if error}
      <p class="text-bad" data-testid="ft-error">{error}</p>
    {:else if !shown}
      <p class="text-base text-ink-2" data-testid="ft-empty">Add a player to each side to compare them. Values are {refAssumes(league).replace(/^Value in/, "for")}.</p>
    {:else}
      <p class="text-lg leading-snug font-bold {tone === 'good' ? 'text-good' : tone === 'bad' ? 'text-bad' : ''}" data-testid="ft-words" aria-live="polite">
        {shown.verdict.words}{#if loading}<span class="sr-only"> (updating)</span>{/if}
      </p>
      {#if shown.verdict.one_player}<p class="mt-1 text-sm text-ink-2" data-testid="ft-one">{shown.verdict.one_player.words}</p>{/if}
      {#if both && shown.give.value !== null && shown.get.value !== null}
        <div class="mt-3 grid grid-cols-1 gap-2 sm:grid-cols-2" data-testid="ft-bars">
          {#each [{ k: "You give", s: shown.give }, { k: "You get", s: shown.get }] as x (x.k)}
            <div>
              <div class="flex items-baseline justify-between text-sm"><span class="ll-label text-ink-3">{x.k}</span><span class="font-bold tabnum">{v0(x.s.value)}</span></div>
              <div class="mt-1 h-2 rounded-full bg-sunken"><div class="h-2 rounded-full bg-accent" style={`width:${Math.round((100 * (x.s.value ?? 0)) / maxV)}%`}></div></div>
            </div>
          {/each}
        </div>
      {/if}
      {#if shown.roster_spots}<p class="mt-3 text-sm text-ink-2" data-testid="ft-spots">{shown.roster_spots.words}</p>{/if}
      <!-- ---- DY-4: the dynasty market's price of each side (DynastyProcess, from FantasyPros), beside the verdict, never in it -->
      {#if both && shown.dynasty && shown.dynasty.give !== null}<p class="mt-3 text-sm text-ink-2" data-testid="ft-dynasty"><span class="font-semibold text-ink">Dynasty value</span> ({shown.dynasty.flavour_words}, not part of the verdict): {shown.dynasty.words}</p>{/if}
    {/if}
    <p class="mt-3 text-sm text-ink-3" data-testid="ft-assumes">{refAssumes(league)}. <a class="ll-link" href="/leagues" data-testid="ft-open">{CALC_FOOT}</a></p>
    <!-- ---- IQ-4: what we know about the rest of season (the values are rest-of-season points) -->
    {#if shown?.ros_grade}<p class="mt-2 text-sm text-ink-3" data-testid="ft-ros-grade">{shown.ros_grade.words}{shown.ros_grade.kd_words ? ` ${shown.ros_grade.kd_words}` : ""}</p>{/if}
    <!-- ---- end IQ-4 -->
    <div class="mt-2"><ProvenanceLine p={shown?.provenance} caveats={shown?.caveats} testid="ft-provenance" /></div><!-- ---- IR-4 -->
  </Card>

  {#if shown}
    <!-- ---- IZ-2: the five questions of a trade, in the league calculator's order: what applies without a league -->
    <Card testid="ft-five">
      <h2 class="ll-label mb-2">A trade's five questions, without a league</h2>
      <ol class="space-y-2 text-base leading-snug">
        <li data-testid="ft-five-1"><span class="font-semibold">1 · What changes in your starters.</span> <span class="text-ink-2">A league would add whose starting slot each player takes, whom he moves out, and the points it changes week by week.</span></li>
        <li data-testid="ft-five-2"><span class="font-semibold">2 · What the other team gets.</span> <span class="text-ink-2">A league would add the same for their lineup, and the reasons they might say no.</span></li>
        <li data-testid="ft-five-3"><span class="font-semibold">3 · What it costs beyond the players named.</span> <span class="text-ink-2">A league would add who you would have to cut, and the bench depth and bye cover you lose.</span></li>
        <li data-testid="ft-five-4"><span class="font-semibold">4 · Could you get there another way.</span> <span class="text-ink-2">A league would add the best waiver claim, side by side with keeping your roster and with this trade, on one basis.</span></li>
        <li data-testid="ft-five-5"><span class="font-semibold">5 · What could change the answer.</span> <span class="text-ink-2">{flags.length ? `${flags.join("; ")}.` : "Nobody in this trade is out or without a projection."} How sure each position's numbers are is the line under the verdict.</span></li>
      </ol>
      <p class="mt-2 text-sm text-ink-3">The values here are season value: points over the rest of the regular season, in {refLabel(league)}. Lineup points and whether an offer is plausible need the two rosters. <a class="ll-link" href="/leagues" data-testid="ft-five-open">Open your league</a></p>
    </Card>
  {/if}

  {#if wide.current}{@render sides()}{/if}

  {#if shown}
    <Expander title="How this is priced" testid="ft-how">
      <div class="space-y-2 text-sm text-ink-2">
        <p data-testid="ft-pricing">{shown.pricing.words}</p>
        {#if shown.value_words}<p>{shown.value_words}</p>{/if}
        <p>
          The likely range is the middle 80% of the season points each side could score (each player's weeks read as independent): “about even” means the
          gap's range holds zero, or the two sides are within 10 points or 10%. A value is this season only: no draft picks, no keeper costs, no seasons after
          this one.
        </p>
      </div>
    </Expander>
  {/if}
</main>
