<script lang="ts">
  // ---- DY-7 (Iteration 39): our prospect board — the next NFL draft class, seeded from college production and ranked by
  // hand (GET /api/prospects; api/league_lab_api/prospects.py; the table scripts/hosted_prospects.sql, the seed
  // scripts/prospects_seed.py; docs/DYNASTY.md § 4b). The same board for every visitor: no league is read. Our ranks come
  // first (ties kept, broken by the seed); a player we have not ranked sits below them in seed order, labelled as such.
  // The seed is production, not talent — the screen says so, with the caveats the source carries.
  import {
    prospectFilmPath,
    prospectsPath,
    type FilmItem,
    type Prospect,
    type ProspectFilm,
    type Prospects,
    type RankFormat,
    type RankingSource,
  } from "../lib/api";
  import type { LeagueOption } from "../lib/leagues";
  import { Remote } from "../lib/remote.svelte";
  import { route, setParams } from "../lib/router.svelte";
  import { positionColor } from "../lib/theme";
  import Card from "../components/Card.svelte";
  import Headshot from "../components/Headshot.svelte";
  import Chips from "../components/Chips.svelte";
  import ErrorCard from "../components/ErrorCard.svelte";
  import ScreenHead from "../components/ScreenHead.svelte";
  import StatTile from "../components/StatTile.svelte";

  let { options, league, onauth }: { options: LeagueOption[]; league: string; team: number | null; onauth: () => void } = $props();

  const POSITIONS = [
    { key: "ALL", label: "All" },
    { key: "QB", label: "QB" },
    { key: "RB", label: "RB" },
    { key: "WR", label: "WR" },
    { key: "TE", label: "TE" },
  ];
  const LEVELS = [
    { key: "all", label: "Every level" },
    { key: "FBS", label: "FBS" },
    { key: "FCS", label: "FCS" },
  ];
  const WHO = [
    { key: "all", label: "Everyone" },
    { key: "ranked", label: "Ranked by us" },
  ];
  const pos = $derived(POSITIONS.some((p) => p.key === route.current.params.get("position")) ? (route.current.params.get("position") as string) : "ALL");
  const level = $derived(LEVELS.some((l) => l.key === route.current.params.get("level")) ? (route.current.params.get("level") as string) : "all");
  const who = $derived(route.current.params.get("who") === "ranked" ? "ranked" : "all");
  const showAll = $derived(route.current.params.get("all") === "1");
  const classParam = $derived.by(() => {
    const c = Number(route.current.params.get("class"));
    return Number.isInteger(c) && c >= 2020 && c <= 2100 ? c : null;
  });

  const r = new Remote<Prospects>();
  $effect(() => r.load(prospectsPath(classParam), onauth));
  const d = $derived(r.data);
  const ready = $derived(d !== null && d.available);
  // ---- DY-9: the outside rookie rankings. Loaded (d.rankings.available): the board opens on the ISAF consensus, top 50, in
  // the league's format (Superflex when the league says nothing); `by` re-orders every prospect by one ranking, missing
  // ranks last; the scope cuts on that ranking's overall number, so a position filter keeps the overall rank. A
  // provider appears only for the formats it publishes and only once its terms were checked (`shown`). Not loaded:
  // the board as before (our ranks, then the seed).
  const rk = $derived(d?.rankings?.available ? d.rankings : null);
  const leagueFormat = $derived.by((): RankFormat => {
    const label = options.find((o) => o.league_id === league)?.scoring_label ?? null;
    if (label === null) return "superflex";
    return /superflex|\b2QB\b/i.test(label) ? "superflex" : "1qb";
  });
  const rf = $derived.by((): RankFormat => {
    const f = route.current.params.get("format");
    return f === "1qb" || f === "superflex" ? f : leagueFormat;
  });
  const FORMATS = [
    { key: "superflex", label: "Superflex" },
    { key: "1qb", label: "1QB" },
  ];
  type By = { key: string; label: string; kind: "consensus" | "source" | "nfl" | "our" | "seed"; source?: RankingSource };
  const BYS = $derived.by((): By[] => {
    const out: By[] = [];
    if (rk) out.push({ key: "consensus", label: "ISAF Consensus", kind: "consensus" });
    for (const s of rk?.sources ?? []) {
      if (!s.shown) continue;
      if (s.kind === "nfl_draft") out.push({ key: s.source_id, label: `${s.name} — NFL Draft`, kind: "nfl", source: s });
      else if (s.formats.includes(rf)) out.push({ key: s.source_id, label: s.name, kind: "source", source: s });
    }
    out.push({ key: "our", label: "Our board", kind: "our" }, { key: "seed", label: "Production (seed)", kind: "seed" });
    return out;
  });
  const by = $derived(BYS.find((b) => b.key === route.current.params.get("by")) ?? BYS[0]);
  const SCOPES = [
    { key: "25", label: "Top 25" },
    { key: "50", label: "Top 50" },
    { key: "ranked", label: "All ranked" },
    { key: "all", label: "All prospects" },
  ];
  const scope = $derived.by(() => {
    const s = route.current.params.get("show");
    return SCOPES.some((x) => x.key === s) ? (s as string) : rk ? "50" : "all";
  });
  const rankOf = (x: Prospect, b: By = by): number | null => {
    if (b.kind === "consensus") return x.rk?.[rf]?.rank ?? null;
    if (b.kind === "source") return x.rk?.src?.[b.key]?.[rf] ?? null;
    if (b.kind === "nfl") return x.rk?.nfl ?? null;
    if (b.kind === "our") return x.on_board === false ? null : x.rank;
    return x.seed_rank;
  };
  const byRank = (a: Prospect, b: Prospect) => {
    const ra = rankOf(a);
    const rb = rankOf(b);
    if (ra !== rb) return ra === null ? 1 : rb === null ? -1 : ra - rb;
    const ca = a.rk?.[rf]?.rank ?? null;
    const cb = b.rk?.[rf]?.rank ?? null;
    if (ca !== cb) return ca === null ? 1 : cb === null ? -1 : ca - cb;
    return a.name.localeCompare(b.name);
  };
  const ordered = $derived(rk ? [...(d?.rows ?? [])].sort(byRank) : (d?.rows ?? []));
  const rows = $derived(
    ordered.filter((x) => {
      if (!(pos === "ALL" || x.position === pos) || !(level === "all" || x.level === level) || !(who === "all" || x.ranked)) return false;
      if (!rk || scope === "all") return true;
      const n = rankOf(x);
      return n !== null && (scope === "ranked" || n <= Number(scope));
    }),
  );
  const LIMIT = 60;
  const shown = $derived(showAll || (rk && (scope === "25" || scope === "50")) ? rows : rows.slice(0, LIMIT));
  const cols = $derived((rk?.sources ?? []).filter((s) => s.shown && s.kind === "fantasy_rookie" && s.formats.includes(rf)));
  const nflShown = $derived((rk?.sources ?? []).some((s) => s.shown && s.kind === "nfl_draft"));
  const fmtWord = (f: RankFormat) => (f === "1qb" ? "1QB" : "Superflex");
  const view = $derived(rk && route.current.params.get("view") === "compare" ? "compare" : "list");
  const VIEWS = [
    { key: "list", label: "Board" },
    { key: "compare", label: "Compare rankings" },
  ];
  // the comparison table's own sort (a column header; missing ranks last both ways)
  let sortKey = $state<string>("consensus");
  let sortDir = $state<1 | -1>(1);
  const cellOf = (x: Prospect, key: string): number | null =>
    key === "consensus" ? (x.rk?.[rf]?.rank ?? null) : key === "nfl" ? (x.rk?.nfl ?? null) : key === "coverage" ? (x.rk?.[rf]?.n ?? null) : (x.rk?.src?.[key]?.[rf] ?? null);
  const compared = $derived(
    [...rows].sort((a, b) => {
      const va = cellOf(a, sortKey);
      const vb = cellOf(b, sortKey);
      if (va === vb) return byRank(a, b);
      if (va === null) return 1;
      if (vb === null) return -1;
      return (va - vb) * sortDir * (sortKey === "coverage" ? -1 : 1);
    }),
  );
  const sortBy = (key: string) => {
    if (sortKey === key) sortDir = sortDir === 1 ? -1 : 1;
    else {
      sortKey = key;
      sortDir = 1;
    }
  };
  const ariaSort = (key: string) => (sortKey === key ? (sortDir === 1 ? "ascending" : "descending") : "none");
  // ---- end DY-9
  const fmt = (v: number | null) => (v === null ? "—" : v.toLocaleString(undefined, { maximumFractionDigits: 1 }));
  const whoWords = (x: Prospect) => `${x.year_word ?? ""}${x.eligible === "if redshirted" ? " · eligible if redshirted" : ""}`;
  const fbs = $derived(d?.by_level?.FBS ?? 0);

  // a tap on a row opens the prospect (?player=<athlete id>: linkable, Back closes it): his line, our note, the season's
  // numbers, his ESPN page, and his highlight tape when a YouTube link is on his row — embedded from
  // youtube-nocookie.com (the CSP's frame-src), loaded only once the sheet is open. Escape and × close it.
  const openId = $derived(route.current.params.get("player"));
  const open = $derived(openId ? ((d?.rows ?? []).find((x) => (x.id ?? x.athlete_id) === openId) ?? null) : null);
  let sheet: HTMLDialogElement | undefined = $state();
  let opener: HTMLElement | null = null;
  $effect(() => {
    if (!sheet) return;
    if (open && !sheet.open) sheet.showModal();
    else if (!open && sheet.open) sheet.close();
  });
  const show = (x: Prospect, e: Event) => {
    opener = e.currentTarget as HTMLElement;
    setParams({ player: x.id ?? x.athlete_id });
  };
  const hide = () => {
    if (openId) setParams({ player: null });
    opener?.focus();
    opener = null;
  };
  // ---- DY-8: the film library. A row with a hand-picked tape or approved film says so; his sheet asks for the list only
  // when the library has some (no YouTube call, ever: the API reads Postgres). The hand-picked tape leads, then the
  // approved film without a repeated id, under Highlights and Game film when there is more than one. One player at a
  // time: picking a video or a jump point swaps the src; closing the sheet unmounts it.
  const hasFilm = (x: Prospect) => !!x.youtube_id || (x.film ?? 0) > 0;
  const fr = new Remote<ProspectFilm>();
  $effect(() => fr.load(open?.athlete_id && d?.class_year && (open.film ?? 0) > 0 ? prospectFilmPath(d.class_year, open.athlete_id) : null, onauth));
  const pinOnly = (x: Prospect): FilmItem[] =>
    x.youtube_id
      ? [
          {
            video_id: x.youtube_id, kind: "pin", section: "highlights", title: null, channel: null, channel_url: null, published: null,
            length: null, season: null, phase: null, opponent: null, scope: null, coverage: null, coverage_words: null, verified: false,
            embed: true, watch_url: `https://www.youtube.com/watch?v=${x.youtube_id}`, markers: [],
          },
        ]
      : [];
  const films = $derived(
    open ? (fr.data?.available && fr.data.athlete_id === open.athlete_id && fr.data.items.length ? fr.data.items : pinOnly(open)) : [],
  );
  let pick = $state<string | null>(null);
  let start = $state(0);
  $effect(() => {
    void openId;
    pick = null;
    start = 0;
  });
  const playing = $derived(films.find((f) => f.video_id === pick) ?? films[0] ?? null);
  const SECTIONS: [FilmItem["section"], string][] = [
    ["highlights", "Highlights"],
    ["game", "Game film"],
  ];
  const filmWords = (f: FilmItem) =>
    [f.season, f.phase === "post" ? "postseason" : null, f.opponent ? `vs ${f.opponent}` : null, f.coverage_words, f.length]
      .filter((v) => v !== null && v !== "")
      .join(" · ");
  const choose = (f: FilmItem, at = 0) => {
    pick = f.video_id;
    start = at;
  };
  const espn = (x: Prospect) => `https://www.espn.com/college-football/player/_/id/${encodeURIComponent(x.athlete_id ?? "")}`;
  const STAT_ROWS: { key: keyof Prospect; label: string; when: (x: Prospect) => boolean }[] = [
    { key: "games", label: "Games", when: () => true },
    { key: "pass_cmp", label: "Completions", when: (x) => x.pass_att > 0 },
    { key: "pass_att", label: "Attempts", when: (x) => x.pass_att > 0 },
    { key: "pass_yds", label: "Passing yards", when: (x) => x.pass_att > 0 },
    { key: "pass_td", label: "Passing TD", when: (x) => x.pass_att > 0 },
    { key: "pass_int", label: "Interceptions", when: (x) => x.pass_att > 0 },
    { key: "rush_att", label: "Carries", when: (x) => x.rush_att > 0 },
    { key: "rush_yds", label: "Rushing yards", when: (x) => x.rush_att > 0 },
    { key: "rush_td", label: "Rushing TD", when: (x) => x.rush_att > 0 },
    { key: "rec", label: "Catches", when: (x) => x.rec > 0 },
    { key: "rec_yds", label: "Receiving yards", when: (x) => x.rec > 0 },
    { key: "rec_td", label: "Receiving TD", when: (x) => x.rec > 0 },
  ];
</script>

<main class="space-y-4" data-testid="prospects">
  <ScreenHead eyebrow="Research · Prospects" title={d?.class_year ? `The ${d.class_year} class: our board` : "Our prospect board"} testid="prospects-head">
    {#snippet answer()}
      {#if ready && d}
        <span data-testid="prospects-answer"
          >{d.n_ranked
            ? `${d.n_ranked} of ${d.total} prospects ranked by us${d.ranked_words ? ` (last change ${d.ranked_words})` : ""}; the rest sit below them in seed order.`
            : `None of the ${d.total} prospects is ranked by us yet: the board is in seed order.`}
          The seed is the {d.season} college season's production, from {d.source.name} on {d.seeded_words ?? "an unknown date"}, not a talent grade.{rk
            ? ` The ISAF consensus of outside rookie rankings (collected ${rk.snapshot_words}) is shown first; our own ranks stay separate, under Our board.`
            : " This is our board, not a consensus: there is none for this class yet."}</span
        >
      {:else if d && !d.available}
        <span data-testid="prospects-answer">{d.words}</span>
      {:else}
        The next draft class, seeded from college production and ranked by hand.
      {/if}
    {/snippet}
  </ScreenHead>

  {#if r.failure}
    <ErrorCard failure={r.failure} onretry={() => r.load(prospectsPath(classParam), onauth)} />
  {:else if d && !d.available}
    <Card testid="prospects-unavailable">
      <p class="text-base text-ink-2">{d.words}</p>
      <p class="mt-1 text-sm text-ink-3">
        {#if d.reason === "empty"}The seed is written by the nightly from {d.source.name}'s college rosters and play data; the first run fills the board.{:else}The board is a table the nightly keeps; until it is there, nothing is shown rather than an empty list.{/if}
      </p>
    </Card>
  {:else if !ready}
    <div class="space-y-3" aria-label="Loading" data-testid="loading"><div class="ll-skel h-20"></div><div class="ll-skel h-64"></div></div>
  {:else if d}
    <div class="grid grid-cols-2 gap-2 sm:grid-cols-4" data-testid="prospects-tiles">
      <StatTile label="Class" value={d.class_year ?? "—"} caption="before the NFL draft" testid="tile-class" />
      <StatTile
        label="On the board"
        value={d.total ?? 0}
        caption={d.by_position ? `${d.by_position.QB} QB · ${d.by_position.RB} RB · ${d.by_position.WR} WR · ${d.by_position.TE} TE` : ""}
        testid="tile-board"
      />
      <StatTile label="Ranked by us" value={d.n_ranked ?? 0} caption={d.ranked_words ? `last change ${d.ranked_words}` : "none yet: seed order"} testid="tile-ranked" />
      <StatTile label="Seeded" value={d.seeded_words ?? "—"} size="sm" caption={`from the ${d.season} season · ${fbs} FBS`} testid="tile-seeded" />
    </div>

    <div class="space-y-4 wide:grid wide:grid-cols-[1.6fr_1fr] wide:items-start wide:gap-4 wide:space-y-0">
      <Card title="The board" testid="prospects-list">
        <div class="mb-3 flex flex-wrap items-end gap-x-6 gap-y-2">
          {#if rk}
            <div>
              <div class="ll-label mb-1">League format</div>
              <Chips items={FORMATS} current={rf} label="League format" testid="prospects-format" onpick={(k) => setParams({ format: k, all: null })} />
            </div>
            <div>
              <label class="ll-label mb-1 block" for="prospects-by">Ranking</label>
              <select
                id="prospects-by"
                class="h-9 rounded-md border border-line bg-page px-2 text-sm text-ink"
                data-testid="prospects-by"
                value={by.key}
                onchange={(e) => setParams({ by: (e.currentTarget as HTMLSelectElement).value, all: null })}
              >
                {#each BYS as b (b.key)}<option value={b.key}>{b.label}</option>{/each}
              </select>
            </div>
            <div>
              <div class="ll-label mb-1">Show</div>
              <Chips items={SCOPES} current={scope} label="Show" testid="prospects-show" onpick={(k) => setParams({ show: k === "50" ? null : k, all: null })} />
            </div>
            <div>
              <div class="ll-label mb-1">View</div>
              <Chips items={VIEWS} current={view} label="View" testid="prospects-view" onpick={(k) => setParams({ view: k === "list" ? null : k })} />
            </div>
          {/if}
          <div>
            <div class="ll-label mb-1">Position</div>
            <Chips items={POSITIONS} current={pos} label="Position" testid="prospects-pos" onpick={(k) => setParams({ position: k === "ALL" ? null : k, all: null })} />
          </div>
          <div>
            <div class="ll-label mb-1">Level</div>
            <Chips items={LEVELS} current={level} label="Level" testid="prospects-level" onpick={(k) => setParams({ level: k === "all" ? null : k, all: null })} />
          </div>
          <div>
            <div class="ll-label mb-1">Who</div>
            <Chips items={WHO} current={who} label="Who" testid="prospects-who" onpick={(k) => setParams({ who: k === "all" ? null : k, all: null })} />
          </div>
        </div>
        {#if rk}
          <p class="mb-2 text-sm text-ink-3" data-testid="prospects-rank-words">
            The number is the {by.label} rank{by.kind === "consensus" || by.kind === "source" ? ` in ${fmtWord(rf)}` : ""}, overall (a position filter keeps it); "—" means that ranking does not have him, which is not the same as last. Collected {rk.snapshot_words}: projected rookie rankings, not ADP. Points are the season's {d.scoring_words}.
          </p>
        {:else}
          <p class="mb-2 text-sm text-ink-3">
            A number in the accent color is our rank; a grey one is the seed's place (production order), where we have not ranked yet. Points are the season's {d.scoring_words}.
          </p>
        {/if}
        {#if view === "compare"}
          <div class="-mx-1 overflow-x-auto" data-testid="prospects-compare">
            <table class="w-full min-w-[36rem] text-sm">
              <thead>
                <tr class="border-b border-line text-left">
                  <th class="ll-label py-1.5 pr-2">Prospect</th>
                  <th class="ll-label py-1.5 pr-2">Pos</th>
                  <th class="ll-label py-1.5 pr-2">College</th>
                  {#each [{ key: "consensus", label: "ISAF" }, ...cols.map((c) => ({ key: c.source_id, label: c.name })), ...(nflShown ? [{ key: "nfl", label: "NFL Draft" }] : []), { key: "coverage", label: "Sources" }] as c (c.key)}
                    <th class="ll-label py-1.5 pr-2 text-right" aria-sort={ariaSort(c.key)}>
                      <button type="button" class="font-semibold hover:text-ink" data-testid={`compare-sort-${c.key}`} onclick={() => sortBy(c.key)}
                        >{c.label}{sortKey === c.key ? (sortDir === 1 ? " ↑" : " ↓") : ""}</button
                      >
                    </th>
                  {/each}
                </tr>
              </thead>
              <tbody class="divide-y divide-line">
                {#each compared.slice(0, showAll ? undefined : 200) as x (x.id ?? x.athlete_id)}
                  {@const c = x.rk?.[rf]}
                  <tr data-testid="compare-row">
                    <td class="py-1.5 pr-2">
                      <button type="button" class="text-left font-semibold text-ink hover:underline" aria-haspopup="dialog" onclick={(e) => show(x, e)}>{x.name}</button>
                      {#if x.on_board === false}<span class="ml-1 text-[11px] text-ink-3">not on our board</span>{/if}
                    </td>
                    <td class="py-1.5 pr-2 font-bold" style="color:{positionColor(x.position)}">{x.position}</td>
                    <td class="py-1.5 pr-2 text-ink-2">{x.school ?? "—"}</td>
                    <td class="tabnum py-1.5 pr-2 text-right font-bold text-accent">{c?.rank ?? "—"}</td>
                    {#each cols as s (s.source_id)}<td class="tabnum py-1.5 pr-2 text-right">{x.rk?.src?.[s.source_id]?.[rf] ?? "—"}</td>{/each}
                    {#if nflShown}<td class="tabnum py-1.5 pr-2 text-right">{x.rk?.nfl ?? "—"}</td>{/if}
                    <td class="tabnum py-1.5 pr-2 text-right text-ink-3">{c?.n ?? 0} of {c?.of ?? (rf === "1qb" ? 3 : 4)}</td>
                  </tr>
                {/each}
              </tbody>
            </table>
            {#if !cols.length}
              <p class="mt-2 text-xs text-ink-3" data-testid="compare-no-sources">
                The providers' own ranks are not shown yet: we show them once we have checked each provider's terms. The ISAF consensus is built from all of them.
              </p>
            {/if}
          </div>
        {:else}
        <div class="divide-y divide-line">
          <div class="hidden grid-cols-[2.5rem_1fr_minmax(0,1.4fr)_4.5rem_4rem] gap-2 pb-1.5 sm:grid">
            <span class="ll-label">#</span><span class="ll-label">Prospect</span><span class="ll-label">The season</span><span class="ll-label text-right">Points</span><span class="ll-label text-right">Per game</span>
          </div>
          {#each shown as x (x.id ?? x.athlete_id)}
            <button
              type="button"
              class="grid w-full grid-cols-[2.5rem_1fr_4.5rem] gap-x-2 gap-y-0.5 py-2 text-left hover:bg-sunken/60 focus-visible:bg-sunken/60 focus-visible:outline-none sm:grid-cols-[2.5rem_1fr_minmax(0,1.4fr)_4.5rem_4rem] sm:items-start"
              data-testid="pr-row"
              data-ranked={x.ranked || undefined}
              data-tape={hasFilm(x) ? "1" : undefined}
              aria-haspopup="dialog"
              onclick={(e) => show(x, e)}
            >
              {#if rk}
                <span class="tabnum pt-0.5 text-sm font-bold {rankOf(x) === null ? 'text-ink-3' : 'text-accent'}" title={by.label} data-testid="pr-rank">{rankOf(x) ?? "—"}</span>
              {:else}
                <span class="tabnum pt-0.5 text-sm font-bold {x.ranked ? 'text-accent' : 'text-ink-3'}" title={x.ranked ? "our rank" : "seed order"}>{x.ranked ? x.our_rank : x.seed_rank}</span>
              {/if}
              <span class="min-w-0">
                <span class="block truncate text-sm font-semibold text-ink"
                  >{x.name}{#if x.tier}<span class="ml-1.5 rounded-sm bg-sunken px-1.5 text-[11px] font-semibold text-ink-2" data-testid="pr-tier">tier {x.tier}</span>{/if}{#if hasFilm(x)}<span class="ml-1.5 text-[11px] font-semibold text-accent" data-testid="pr-tape" title="film to watch">▶ tape</span>{/if}</span
                >
                <span class="block text-xs text-ink-3"
                  ><span class="font-bold" style="color:{positionColor(x.position)}">{x.position}{!rk || by.kind === "our" ? (x.pos_rank ?? "") : ""}</span> · {x.school}{x.level ? ` (${x.level})` : ""} · {whoWords(x)}{x.height_words ? ` · ${x.height_words}` : ""}{x.weight_lb ? `, ${x.weight_lb} lb` : ""}</span
                >
                {#if x.notes}<span class="mt-0.5 block text-xs text-ink-2 sm:hidden" data-testid="pr-notes">{x.notes}</span>{/if}
              </span>
              <span class="col-span-3 min-w-0 text-xs text-ink-2 sm:col-span-1 sm:text-sm">
                <span class="block">{x.line}</span>
                {#if x.notes}<span class="mt-0.5 hidden text-xs text-ink-3 sm:block" data-testid="pr-notes-wide">{x.notes}</span>{/if}
              </span>
              <span class="tabnum pt-0.5 text-right text-sm font-bold text-ink">{fmt(x.points)}</span>
              <span class="tabnum hidden pt-0.5 text-right text-sm text-ink-2 sm:block">{fmt(x.ppg)}</span>
            </button>
          {/each}
        </div>
        {/if}
        {#if rows.length > shown.length}
          <button type="button" class="mt-3 text-sm font-semibold text-accent" data-testid="prospects-more" onclick={() => setParams({ all: "1" })}>Show all {rows.length}</button>
        {:else if !rows.length}
          <p class="ll-empty">No prospect matches.</p>
        {/if}
        <p class="mt-3 text-xs text-ink-3">Tap a prospect for his season's numbers, our note and his film where we have some (▶ tape).</p>
      </Card>

      <div class="space-y-4">
        <Card title="How this board was made" testid="prospects-howto">
          <p class="text-sm text-ink-2">{d.method_words}</p>
          <ul class="mt-3 space-y-2 text-sm text-ink-2">
            {#each d.caveats ?? [] as c (c)}
              <li class="flex gap-2"><span class="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-ink-3" aria-hidden="true"></span><span>{c}</span></li>
            {/each}
          </ul>
        </Card>
        {#if rk}
          <Card title="Ranking sources & methodology" testid="prospects-sources">
            <p class="text-sm text-ink-2">{rk.disclosure}</p>
            <h3 class="ll-label mt-3 mb-1">Who is in {fmtWord(rf)}</h3>
            <ul class="space-y-1 text-sm text-ink-2" data-testid="prospects-source-list">
              {#each rk.sources ?? [] as x (x.source_id)}
                <li>
                  {#if x.url}<a class="ll-link" href={x.url} rel="noopener" target="_blank">{x.name}</a>{:else}<span class="font-semibold text-ink">{x.name}</span>{/if}
                  <span class="text-ink-3">
                    — {x.kind === "nfl_draft" ? "NFL draft prospect rank, shown beside the consensus, never in it" : x.in_consensus.includes(rf) ? `in the ${fmtWord(rf)} consensus` : `not in ${fmtWord(rf)} (it publishes ${x.formats.map((f) => (f === "1qb" ? "1QB" : "Superflex")).join(" and ")} only)`}{x.shown ? "" : "; its own ranks are not shown until we have checked its terms"}
                  </span>
                </li>
              {/each}
            </ul>
            <h3 class="ll-label mt-3 mb-1">How the consensus is built</h3>
            <ul class="space-y-1.5 text-sm text-ink-2">
              {#each rk.method_words ?? [] as w (w)}<li>{w}</li>{/each}
            </ul>
            <p class="mt-3 text-xs text-ink-3" data-testid="prospects-snapshot">
              Collected {rk.snapshot_words} (methodology {rk.methodology}): {rk.ranked?.superflex ?? 0} ranked in Superflex, {rk.ranked?.["1qb"] ?? 0} in 1QB{rk.off_board ? `; ${rk.off_board} of them are not on our board yet` : ""}. A dash means a source does not rank him.
            </p>
          </Card>
        {/if}
        <Card title="What it is for" testid="prospects-why">
          <ul class="space-y-2 text-sm text-ink-2">
            <li><span class="font-semibold text-ink">Next year's rookie picks.</span> The Dynasty tab prices each {d.class_year} pick today; this board is who we think is worth one. Until the NFL draft nobody has a team, and the consensus board on the Rookies tab opens between late January and early February.</li>
            <li><span class="font-semibold text-ink">Our ranks are opinions.</span> A tier and a note say why; a prospect without one has not been looked at yet, and his place is the seed's.{rk ? " The ISAF consensus is other people's rankings; ours never feed it, and it never fills ours." : " When the consensus appears we will show both, side by side."}</li>
            <li>
              <span class="font-semibold text-ink">Whose numbers.</span>
              {d.source.attribution} (<a class="ll-link" href={d.source.url} rel="noopener" target="_blank">{d.source.name}</a>). Every division is in; the level filter keeps it to the FBS.
            </li>
          </ul>
        </Card>
      </div>
    </div>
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
            {open.name}{#if open.tier}<span class="ml-2 align-middle rounded-sm bg-sunken px-1.5 text-[11px] font-semibold text-ink-2">tier {open.tier}</span>{/if}
          </h2>
          <p class="mt-0.5 text-sm text-ink-2">
            <span class="font-bold" style="color:{positionColor(open.position)}">{open.position}{open.on_board === false ? "" : (open.pos_rank ?? "")}</span> · {open.school}{open.level ? ` (${open.level})` : ""} · {whoWords(open)}{open.height_words ? ` · ${open.height_words}` : ""}{open.weight_lb ? `, ${open.weight_lb} lb` : ""}
          </p>
          {#if open.on_board === false}
            <p class="mt-0.5 text-xs text-ink-3" data-testid="pr-sheet-offboard">Not on our board: ranked by outside sources, with no college line in the season's files.</p>
          {:else}
            <p class="mt-0.5 text-xs text-ink-3">{open.ranked ? `Our rank ${open.our_rank}` : "Not ranked by us yet"} · seed {open.seed_rank} · {open.points === null ? "—" : fmt(open.points)} points, {fmt(open.ppg)} per game</p>
          {/if}
        </div>
        <button type="button" class="-mt-1 -mr-2 grid h-11 w-11 shrink-0 place-items-center rounded-md text-xl leading-none text-ink-2 hover:bg-raised hover:text-ink" aria-label="Close" data-testid="pr-sheet-close" onclick={hide}>×</button>
      </div>
      {#if open.notes}<p class="mt-3 text-sm text-ink-2" data-testid="pr-sheet-notes">{open.notes}</p>{/if}
      {#if rk && open.rk}
        {@const q1 = open.rk["1qb"]}
        {@const sf = open.rk.superflex}
        <section class="mt-3 rounded-lg border border-line p-3" data-testid="pr-sheet-ranks" aria-label="Outside rankings">
          <dl class="grid grid-cols-3 gap-2 text-center">
            <div><dt class="ll-label">ISAF Superflex</dt><dd class="tabnum text-lg font-bold text-ink">{sf?.rank ?? "Unranked"}</dd></div>
            <div><dt class="ll-label">ISAF 1QB</dt><dd class="tabnum text-lg font-bold text-ink">{q1?.rank ?? "Unranked"}</dd></div>
            <div><dt class="ll-label">NFL Draft</dt><dd class="tabnum text-lg font-bold text-ink">{nflShown ? (open.rk.nfl ?? "—") : "—"}</dd></div>
          </dl>
          <p class="mt-2 text-xs text-ink-3">
            Ranked by {sf?.n ?? 0} of {sf?.of ?? 4} Superflex and {q1?.n ?? 0} of {q1?.of ?? 3} 1QB sources{#if open.rk[rf]?.best != null}; in {fmtWord(rf)} the sources range from {open.rk[rf]?.best} to {open.rk[rf]?.worst}{open.rk[rf]?.sd != null ? ` (spread ${open.rk[rf]?.sd})` : ""}{/if}. Collected {rk.snapshot_words}.
          </p>
          {#if Object.keys(open.rk.src).length}
            <ul class="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-ink-2" data-testid="pr-sheet-sources">
              {#each (rk.sources ?? []).filter((x) => x.shown && open?.rk?.src[x.source_id]) as x (x.source_id)}
                <li>
                  {x.name}:
                  <span class="tabnum">{Object.entries(open.rk.src[x.source_id] ?? {})
                    .map(([f, v]) => `${f === "1qb" ? "1QB" : "SF"} ${v}`)
                    .join(" · ")}</span>
                </li>
              {/each}
            </ul>
          {/if}
        </section>
      {/if}
      {#if playing}
        <section class="mt-3" data-testid="pr-film" aria-label="Film">
          {#if playing.embed}
            <div class="aspect-video w-full overflow-hidden rounded-lg bg-black" data-testid="pr-sheet-tape">
              <iframe
                class="h-full w-full"
                src={`https://www.youtube-nocookie.com/embed/${playing.video_id}${start ? `?start=${start}` : ""}`}
                title={`${open.name}: ${playing.title ?? "highlight tape"}`}
                loading="lazy"
                allow="accelerometer; encrypted-media; gyroscope; picture-in-picture; web-share"
                referrerpolicy="strict-origin-when-cross-origin"
                allowfullscreen
              ></iframe>
            </div>
          {:else}
            <p class="rounded-lg border border-line bg-sunken p-3 text-sm text-ink-2" data-testid="pr-film-linkonly">
              This one plays on YouTube only.
            </p>
          {/if}
          <p class="mt-1 text-xs text-ink-3" data-testid="pr-film-now">
            {#if playing.title}<span class="text-ink-2">{playing.title}</span>{#if playing.channel}&nbsp;by {#if playing.channel_url}<a class="ll-link" href={playing.channel_url} rel="noopener" target="_blank">{playing.channel}</a>{:else}{playing.channel}{/if}{/if}<span aria-hidden="true">&nbsp;· </span>{/if}<a
              class="ll-link font-semibold"
              href={`${playing.watch_url}${start ? `&t=${start}s` : ""}`}
              rel="noopener"
              target="_blank"
              data-testid="pr-film-watch">Watch on YouTube</a
            >
          </p>
          {#if playing.markers.length}
            <div class="mt-2 flex flex-wrap gap-1.5" data-testid="pr-film-markers">
              {#each playing.markers as m (m.start_s)}
                <button
                  type="button"
                  class="rounded-md border border-line px-2 py-1 text-xs text-ink-2 hover:bg-raised {start === m.start_s ? 'border-accent text-ink' : ''}"
                  aria-pressed={start === m.start_s}
                  onclick={() => choose(playing, m.start_s)}><span class="tabnum">{m.at}</span> {m.label}</button
                >
              {/each}
            </div>
          {/if}
          {#if films.length > 1}
            {#each SECTIONS as [sec, label] (sec)}
              {@const list = films.filter((f) => f.section === sec)}
              {#if list.length}
                <h3 class="ll-label mt-3 mb-1">{label}</h3>
                <ul class="divide-y divide-line" data-testid={`pr-film-${sec}`}>
                  {#each list as f (f.video_id)}
                    <li>
                      <button
                        type="button"
                        class="w-full py-1.5 text-left hover:bg-sunken/60 {f.video_id === playing.video_id ? 'font-semibold' : ''}"
                        aria-pressed={f.video_id === playing.video_id}
                        data-testid="pr-film-item"
                        onclick={() => choose(f)}
                      >
                        <span class="block text-sm text-ink">{f.video_id === playing.video_id ? "▶ " : ""}{f.title ?? "Our pick of his tape"}</span>
                        <span class="block text-xs text-ink-3">{filmWords(f) || (f.kind === "pin" ? "picked by us" : "")}{f.channel ? ` · ${f.channel}` : ""}{f.embed ? "" : " · on YouTube only"}</span>
                      </button>
                    </li>
                  {/each}
                </ul>
              {/if}
            {/each}
          {/if}
          <p class="mt-2 text-xs text-ink-3">
            The film is YouTube videos other people made and posted; they play from YouTube, which sets its own cookies once you press play. Which player
            and game a video shows is our call; how much of the game it covers is the uploader's word unless it says otherwise.
          </p>
        </section>
      {/if}
      {#if open.on_board !== false}
      <h3 class="ll-label mt-4 mb-1">The {open.season} season</h3>
      <p class="text-sm text-ink-2">{open.line}</p>
      <dl class="mt-2 grid grid-cols-2 gap-x-4 gap-y-1 text-sm sm:grid-cols-3" data-testid="pr-sheet-stats">
        {#each STAT_ROWS.filter((r) => r.when(open)) as r (r.key)}
          <div class="flex justify-between gap-2 border-b border-line py-0.5"><dt class="text-ink-3">{r.label}</dt><dd class="tabnum font-semibold text-ink">{fmt(open[r.key] as number)}</dd></div>
        {/each}
      </dl>
      <p class="mt-3 text-xs text-ink-3">
        <a class="ll-link" href={espn(open)} rel="noopener" target="_blank">His ESPN page</a> · the picture and the numbers are ESPN's and cfbfastR-data's{open.updated ? ` · our note last changed ${open.updated}` : ""}
      </p>
      {/if}
    </div>
  {/if}
</dialog>
