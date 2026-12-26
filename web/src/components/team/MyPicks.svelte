<script lang="ts">
  // ---- PR 3 (ISAF Mobile Navigation): My Picks — a dynasty team's future rookie picks (GET /api/team/picks;
  // api/league_lab_api/team_picks.py, the rule in src/league_lab/pick_ownership.py). Every pick it holds with its origin
  // ("2027 3rd · from Them GriDDy Njigba's"), every own pick someone else holds ("Own 2027 3rd → Taco Corp."), so a swap
  // that leaves the count unchanged still shows. Each pick opens its class board in the league's format, where each
  // prospect has a profile and film; the class's film is one tap away too. A pick's number only from a confirmed order.
  // Never on a redraft roster: `dynasty={false}` fetches nothing; with no hint, it draws only once the API says dynasty.
  import { teamPicksPath, type TeamPick, type TeamPicks } from "../../lib/api";
  import { withContext, type LinkContext } from "../../lib/md";
  import { Remote } from "../../lib/remote.svelte";
  import Card from "../Card.svelte";
  import ErrorCard from "../ErrorCard.svelte";

  let {
    league,
    team,
    onauth,
    dynasty = null,
    title = "My picks",
    ctx = null,
    onshown,
  }: {
    league: string;
    team: number | null;
    onauth: () => void;
    /** the page's own knowledge of the league type: false = draw and fetch nothing; null = ask the API */
    dynasty?: boolean | null;
    /** the card's title (Team: "<team>'s picks" on another manager's roster) */
    title?: string;
    /** ISAF build review §2: the screen's league and team, carried on the board links (Team keeps My Team on them) */
    ctx?: LinkContext | null;
    /** told whether the module is drawn (Team shows its "My picks" jump link only then) */
    onshown?: (shown: boolean) => void;
  } = $props();

  const r = new Remote<TeamPicks>();
  $effect(() => r.load(dynasty !== false && league && team !== null ? teamPicksPath(league, team) : null, onauth));
  const d = $derived(r.data);
  const show = $derived(dynasty !== false && team !== null && (d ? d.available : dynasty === true));
  $effect(() => onshown?.(show));
  const link = (href: string) => (ctx ? withContext(href, ctx) : href);

  const UNCERTAIN: Record<string, string> = {
    unread: "not confirmed: Sleeper's traded picks could not be read",
    outside_settings: "not in the league's draft settings",
    unknown_owner: "Sleeper names an owner this league does not have",
    conflict: "Sleeper lists this pick twice",
  };
  const seasons = $derived(d?.seasons ?? []);
  const owned = (s: number) => (d?.owned ?? []).filter((p) => p.season === s);
  const away = (s: number) => (d?.traded_away ?? []).filter((p) => p.season === s);
  const summary = (s: number) => d?.by_season?.find((x) => x.season === s) ?? null;
  const origin = (p: TeamPick) => (p.origin === "acquired" ? `from ${p.original_team ?? `roster ${p.original_roster_id}`}` : "own");
  const netWords = (n: number) => (n === 0 ? "even" : n > 0 ? `+${n}` : `${n}`);
</script>

{#if show}
  <Card {title} testid="my-picks">
    {#snippet action()}
      {#if d?.format_words}<span class="text-xs text-ink-3" data-testid="my-picks-format">{d.format_words} boards</span>{/if}
    {/snippet}
    {#if r.failure}
      <ErrorCard failure={r.failure} compact onretry={() => r.retry()} />
    {:else if !d}
      <div class="space-y-2" role="status" data-testid="my-picks-loading"><span class="sr-only">Loading…</span><div class="ll-skel h-6"></div><div class="ll-skel h-24"></div></div>
    {:else}
      {#if d.words}
        <p class="mb-3 rounded-md border border-line bg-page p-2 text-sm text-ink-2" data-testid="my-picks-unread">{d.words}</p>
      {/if}
      <div class="space-y-4">
        {#each seasons as s (s)}
          {@const sum = summary(s)}
          <section aria-labelledby="my-picks-{s}" data-testid="my-picks-season" data-season={s}>
            <header class="mb-1 flex flex-wrap items-baseline justify-between gap-x-3">
              <h3 id="my-picks-{s}" class="text-sm font-bold text-ink">{s}</h3>
              {#if sum}
                <span class="text-xs text-ink-3" data-testid="my-picks-summary"
                  >{sum.owned} pick{sum.owned === 1 ? "" : "s"}{sum.acquired ? ` · ${sum.acquired} acquired` : ""}{sum.traded_away ? ` · ${sum.traded_away} traded away` : ""} · net {netWords(sum.net)}</span
                >
              {/if}
            </header>
            <ul class="divide-y divide-line">
              {#each owned(s) as p (`${p.season}-${p.round}-${p.original_roster_id}`)}
                <li class="flex items-center gap-2 py-1" data-testid="my-pick" data-origin={p.origin} data-certain={p.certain ? undefined : "false"}>
                  <a
                    href={link(p.board_href)}
                    class="flex min-h-11 min-w-0 flex-1 items-center gap-2 rounded-sm focus-visible:outline-2 focus-visible:outline-accent"
                    title={`Open the ${p.season} class board (${d.format_words})`}
                    data-testid="my-pick-board"
                  >
                    <span class="tabnum shrink-0 text-sm font-semibold text-ink">{p.pick_label}</span>
                    <span class="min-w-0 truncate text-sm {p.origin === 'acquired' ? 'font-semibold text-accent' : 'text-ink-3'}" data-testid="my-pick-origin">· {origin(p)}</span>
                  </a>
                  {#if !p.certain}
                    <span class="shrink-0 rounded-sm border border-line px-1 text-xs text-ink-2" title={UNCERTAIN[p.uncertain_reason ?? ""] ?? "not confirmed"} data-testid="my-pick-uncertain"
                      >unconfirmed<span class="sr-only">: {UNCERTAIN[p.uncertain_reason ?? ""] ?? "not confirmed"}</span></span
                    >
                  {/if}
                  <a
                    href={link(p.film_href)}
                    class="inline-flex min-h-11 min-w-11 shrink-0 items-center justify-center rounded-sm text-sm text-accent hover:underline focus-visible:outline-2 focus-visible:outline-accent"
                    data-testid="my-pick-film">▶<span class="sr-only"> {p.season} class film</span></a
                  >
                </li>
              {/each}
              {#each away(s) as p (`away-${p.season}-${p.round}-${p.original_roster_id}`)}
                <li class="flex min-h-11 items-center gap-2 py-1 text-sm text-ink-3" data-testid="my-pick-away" data-certain={p.certain ? undefined : "false"}>
                  <span class="min-w-0 truncate"
                    >Own {p.pick_label} <span aria-hidden="true">→</span><span class="sr-only">traded to</span> <span class="text-ink-2">{p.owner_team ?? "an unknown team"}</span></span
                  >
                  {#if !p.certain}
                    <span class="shrink-0 rounded-sm border border-line px-1 text-xs text-ink-2" title={UNCERTAIN[p.uncertain_reason ?? ""] ?? "not confirmed"} data-testid="my-pick-uncertain">unconfirmed</span>
                  {/if}
                </li>
              {/each}
              {#if owned(s).length === 0 && away(s).length === 0}
                <li class="py-1 text-sm text-ink-3">No {s} picks.</li>
              {/if}
            </ul>
          </section>
        {/each}
      </div>
      <p class="mt-3 text-xs text-ink-3">
        A pick shows its number once the league sets the draft order; until then, its round. Each pick opens its class board in the league's format; ▶ is that class's film.
      </p>
    {/if}
  </Card>
{/if}
