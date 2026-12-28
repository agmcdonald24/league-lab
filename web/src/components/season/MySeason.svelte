<script lang="ts" module>
  // the league + team the last My Season was opened for in this tab: a change of either clears the scenario
  const last = { owner: null as string | null };
</script>

<script lang="ts">
  // ---- MS-1 (My Season, Release 1; docs/MY_SEASON.md): what changed your season? GET /api/recap/mine (loaded only in
  // this view), the head (record, finish, format), the lead story, at most three links to the other stories (story=),
  // the story's panel (the lineup replay, the rookie class, lineup depth), All weeks, How this works, Share.
  import { untrack } from "svelte";
  import { mySeasonPath, type MySeason, type MySeasonReady, type SeasonStoryKey } from "../../lib/api";
  import { APP_NAME } from "../../lib/brand";
  import { Remote } from "../../lib/remote.svelte";
  import { route } from "../../lib/router.svelte";
  import { ui } from "../../lib/ui.svelte"; // ---- UX-1
  import ErrorCard from "../ErrorCard.svelte";
  import ScreenHead from "../ScreenHead.svelte";
  import AllWeeks from "./AllWeeks.svelte";
  import DepthChain from "./DepthChain.svelte";
  import LineupReplay from "./LineupReplay.svelte";
  import RookieClass from "./RookieClass.svelte";
  import SeasonStoryCard from "./SeasonStoryCard.svelte";
  import { cutWord, ordinal, POSTSEASON_WORD, pts, rec, storyHref } from "./format";
  import { clearScenario, Scenario, swapKey } from "./scenario.svelte";

  let { league, team, onauth, leagueName = null }: { league: string; team: number; onauth: () => void; leagueName?: string | null } = $props();

  // a different league or team than the last My Season in this tab: the old scenario does not apply
  const owner = untrack(() => `${league}|${team}`);
  if (last.owner !== null && last.owner !== owner) clearScenario();
  last.owner = owner;

  const r = new Remote<MySeason>();
  $effect(() => r.load(mySeasonPath(league, team), onauth));
  const d = $derived(r.data && r.data.available ? (r.data as MySeasonReady) : null);
  const off = $derived(r.data && !r.data.available ? r.data : null);

  let scenario = $state<Scenario | null>(null);
  $effect(() => {
    const x = d;
    if (!x) {
      scenario = null;
      return;
    }
    const s = untrack(() => new Scenario(x, league, team, onauth));
    scenario = s;
    return () => s.dispose();
  });
  // the replay follows the scenario in the URL (the cached answer at once, else a debounced POST)
  $effect(() => {
    const s = scenario;
    if (!s) return;
    void swapKey(s.swaps);
    untrack(() => s.run());
  });

  const KEYS: SeasonStoryKey[] = ["lineup", "rookies", "depth"];
  const storyOk = (k: SeasonStoryKey, x: MySeasonReady) => (k === "lineup" ? true : x[k]?.available === true);
  const story = $derived.by((): SeasonStoryKey => {
    const raw = route.current.params.get("story") as SeasonStoryKey | null;
    if (d && raw && KEYS.includes(raw) && storyOk(raw, d)) return raw;
    return d?.lead?.key ?? "lineup";
  });
  const more = $derived((d?.more ?? []).slice(0, 3));
  const TITLE: Record<SeasonStoryKey, string> = { lineup: "Lineup replay", rookies: "Rookie class", depth: "Lineup depth" };
  const name = $derived(d?.league_name ?? leagueName ?? "");

  // ---- share: the plain-language summary (season, format, actual vs the hypothetical, the assumptions; no ids, no
  // manager names), previewed, then the phone's share sheet or the clipboard (League.svelte's pattern)
  let sharing = $state(false);
  let shared = $state<"idle" | "copied" | "manual">("idle");
  const shareText = $derived.by(() => {
    if (!d) return "";
    const t = d.team;
    const lines = [`My ${d.season} season (${d.format.label}): ${rec(t)}, ${ordinal(t.standing)}${t.made_playoffs ? ", made the playoffs" : ""}.`];
    const res = scenario?.result;
    const swaps = scenario?.swaps ?? [];
    if (story === "lineup" && res && swaps.length && res.weeks.length) {
      const changes = res.weeks.flatMap((w) => w.changes.map((c) => `${c.in.name} in for ${c.out.name} (week ${w.week})`));
      lines.push(`In hindsight, with ${changes.join(" and ")}: ${rec(res.replay)}, ${ordinal(res.replay.standing)} — ${cutWord(res.replay)}.`);
      lines.push(`${swaps.length > 1 ? "Assuming both swaps were available" : "Assuming the swap was available"}; actual scores, every other lineup as it was.`);
    } else {
      const s = story === d.lead?.key ? d.lead : (d.more.find((m) => m.key === story) ?? d.lead);
      if (s) {
        lines.push(s.headline + ".");
        if (s.caveat) lines.push(`${s.caveat}.`);
      }
    }
    lines.push(`— ${APP_NAME}`);
    return lines.join("\n");
  });
  async function share() {
    const text = shareText;
    if (typeof navigator.share === "function" && matchMedia("(pointer: coarse)").matches) {
      try {
        await navigator.share({ title: "My season", text });
        return;
      } catch (e) {
        if ((e as DOMException)?.name === "AbortError") return;
      }
    }
    await copy();
  }
  async function copy() {
    try {
      await navigator.clipboard.writeText(shareText);
      shared = "copied";
      setTimeout(() => (shared = "idle"), 2500);
    } catch {
      shared = "manual";
    }
  }
</script>

<div class="space-y-4" data-testid="my-season">
  {#if ui.next && !d}<ScreenHead title="My season" />{/if}<!-- UX-1 -->
  {#if r.failure}
    <ErrorCard failure={r.failure} onretry={() => r.retry()} />
  {:else if off}
    <div class="ll-empty" data-testid="my-season-unavailable">
      <p>{off.words ?? (off.reason === "provider" ? "My Season reads Sleeper leagues only for now." : off.reason === "no_team" ? "Pick your team above to see your season." : "Your season is not available yet.")}</p>
    </div>
  {:else if !d}
    <div class="space-y-3" role="status" data-testid="my-season-loading"><span class="sr-only">Loading…</span><div class="ll-skel h-16"></div><div class="ll-skel h-48"></div></div>
  {:else}
    {@const t = d.team}
    <ScreenHead eyebrow="Recap · My season{name ? ` · ${name}` : ''}" title={t.team_name} testid="my-season-head">
      {#snippet answer()}
        <span class="block" data-testid="my-season-record"
          ><span class="tabnum font-bold text-ink">{rec(t)}</span> · {ordinal(t.standing)} of {d.format.teams} · <span class="tabnum">{pts(t.points_for)}</span> points{(t.postseason_words ?? POSTSEASON_WORD[t.postseason])
            ? ` · ${t.postseason_words ?? POSTSEASON_WORD[t.postseason]}`
            : ""}</span
        >
        <span class="mt-0.5 block text-sm text-ink-3" data-testid="my-season-format">{d.season} · {d.format.label}</span>
      {/snippet}
    </ScreenHead>

    {#if d.lead}
      <SeasonStoryCard story={d.lead} href={story === d.lead.key ? null : storyHref(league, team, d.lead.key)} size="lead" testid="season-lead" />
    {:else}
      <p class="ll-empty" data-testid="season-no-lead">Nothing stood out this season — the weeks are below.</p>
    {/if}

    {#if more.length}
      <nav aria-label="More from your season" data-testid="season-more">
        <ul class="grid gap-2 sm:grid-cols-3">
          {#if d.lead && story !== d.lead.key}
            <li>
              <a class="flex min-h-11 items-center justify-between gap-2 rounded-md border border-line-strong bg-page px-3 py-2 text-sm font-semibold hover:border-accent" href={storyHref(league, team, d.lead.key)} data-testid="season-more-link" data-key={d.lead.key}
                ><span class="min-w-0">‹ {TITLE[d.lead.key]}</span></a
              >
            </li>
          {/if}
          {#each more as m (m.key)}
            <li>
              <a
                class="flex min-h-11 items-center justify-between gap-2 rounded-md border px-3 py-2 text-sm hover:border-accent {story === m.key ? 'border-accent bg-accent-soft' : 'border-line-strong bg-page'}"
                href={storyHref(league, team, m.key)}
                aria-current={story === m.key ? "page" : undefined}
                data-testid="season-more-link"
                data-key={m.key}
                ><span class="min-w-0"><span class="ll-label block">{TITLE[m.key]}</span><span class="block leading-snug font-semibold text-ink">{m.headline}</span></span><span class="text-accent" aria-hidden="true">›</span></a
              >
            </li>
          {/each}
        </ul>
      </nav>
    {/if}

    <section class="rounded-lg border border-line bg-surface p-inset" style="box-shadow:var(--ll-shadow)" data-testid="season-panel" data-story={story}>
      <h2 class="mb-3 text-xl leading-tight font-bold">{TITLE[story]}</h2>
      {#key story}
        {#if story === "lineup" && scenario}
          <LineupReplay data={d} {scenario} {league} {team} />
        {:else if story === "rookies"}
          <RookieClass rookies={d.rookies} {league} {team} />
        {:else if story === "depth"}
          <DepthChain depth={d.depth} {league} {team} />
        {/if}
      {/key}
    </section>

    <AllWeeks data={d} {scenario} />

    <details class="rounded-lg border border-line bg-surface" data-testid="season-how">
      <summary class="flex min-h-12 cursor-pointer items-center gap-2 px-inset py-3 font-bold"><span class="chev" aria-hidden="true">›</span>How this works</summary>
      <div class="space-y-2 border-t border-line px-inset py-3 text-sm leading-snug text-ink-2">
        <p><span class="font-semibold text-ink">Hindsight.</span> Every replay uses the scores that actually happened. Pregame comparison unavailable: it needs forecasts saved before kickoff.</p>
        <p>Baseline: weeks {d.baseline.weeks[0] ?? "—"}–{d.baseline.through_week} of the regular season, final scores only (revision <span class="tabnum">{d.baseline.revision.slice(0, 10)}</span>).</p>
        <p>Seeds: {d.baseline.tiebreak}. Only your lineup changes; every other team's lineup and score stays as it was.</p>
        <p>Coverage: {d.baseline.coverage.weeks_with_lineups} week{d.baseline.coverage.weeks_with_lineups === 1 ? "" : "s"} with lineups{d.baseline.coverage.weeks_missing.length ? `; missing weeks ${d.baseline.coverage.weeks_missing.join(", ")}` : ""}.</p>
        {#if d.baseline.assumptions.length}
          <ul class="list-disc space-y-0.5 pl-5" data-testid="season-assumptions">
            {#each d.baseline.assumptions as a (a)}<li>{a}</li>{/each}
          </ul>
        {/if}
        <p>A swap is assumed available: Sleeper keeps no history of game locks, so we cannot check the player was not already locked.</p>
      </div>
    </details>

    <div class="space-y-2" data-testid="season-share">
      {#if !sharing}
        <button type="button" class="ll-control text-sm" onclick={() => (sharing = true)} data-testid="share-open">Share this season <span aria-hidden="true">›</span></button>
      {:else}
        <div class="space-y-2 rounded-lg border border-line bg-surface p-inset">
          <p class="ll-label">What you will share</p>
          <p class="text-sm leading-snug whitespace-pre-line text-ink-2" data-testid="share-preview">{shareText}</p>
          <div class="flex flex-wrap gap-2">
            <button type="button" class="ll-control primary text-sm" onclick={share} data-testid="share-go">Share</button>
            <button type="button" class="ll-control text-sm" onclick={copy} data-testid="share-copy">{shared === "copied" ? "Copied" : "Copy"}</button>
            <button type="button" class="ll-control text-sm" onclick={() => (sharing = false)}>Close</button>
          </div>
          {#if shared === "manual"}
            <textarea class="ll-input w-full text-sm" rows="4" readonly value={shareText} onfocus={(e) => e.currentTarget.select()} data-testid="share-manual"></textarea>
          {/if}
          <span class="sr-only" aria-live="polite">{shared === "copied" ? "Copied" : ""}</span>
        </div>
      {/if}
    </div>
  {/if}
</div>
