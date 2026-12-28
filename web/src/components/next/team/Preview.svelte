<script lang="ts">
  // UX-1: the chosen player beside the roster (a desktop): who, three role numbers with their counts, one fact, and the
  // way into his matchup. A part whose answer is missing is left out or says so; it is never a zero.
  import { paths, researchPaths, trenchesGamePath, type Games, type PlayerCard, type TrGame, type TrSlate } from "../../../lib/api";
  import { backRole, gamesRole, gameWords, panelOf, panelTarget, versus, type PlayerGame, type Row } from "../../../lib/next/team";
  import { matchupOf } from "../../../lib/player-top";
  import { Remote } from "../../../lib/remote.svelte";
  import { splitName, teamKey, teamLabel } from "../../../lib/theme";
  import ErrorCard from "../../ErrorCard.svelte";
  import Icon from "../Icon.svelte";
  import PanelLink from "../PanelLink.svelte";
  import Portrait from "../Portrait.svelte";
  import Scene from "../Scene.svelte";
  import { gameDay } from "../../../lib/gameday";
  import { homeOf } from "../../../lib/venues";
  import Conditions from "../Conditions.svelte";

  let { row, game, slate, week, season, league, team, onauth, oncard }: { row: Row; game: PlayerGame | null; slate: TrSlate | null; week: number | null; season: number; league: string; team: number; onauth: () => void; oncard: () => void } = $props();
  const p = $derived(row.p!);
  const gsis = $derived(p.gsis_id);
  const tk = $derived(teamKey(p.team));
  const panel = $derived(panelOf(p, game));
  const pair = $derived(versus(p.team, game));

  const front = new Remote<TrGame>();
  const card = new Remote<PlayerCard>();
  const log = new Remote<Games>();
  const frontPath = $derived(panel === "trenches" && game?.game_id && tk ? trenchesGamePath(game.game_id, tk) : null);
  const back = $derived(frontPath ? (front.data?.backs.find((b) => b.gsis_id === gsis) ?? null) : null);
  const share = $derived(backRole(back));
  // a back whose game has no counts for him (or no game): his own last games, like everyone else
  const wantLog = $derived(!!gsis && ["QB", "RB", "WR", "TE"].includes(p.position ?? "") && (!frontPath || !!front.failure || (!!front.data && !share)));
  $effect(() => front.load(frontPath, onauth));
  $effect(() => card.load(gsis ? paths.player(gsis, league, team) : null, onauth));
  $effect(() => log.load(wantLog && gsis ? researchPaths.games(gsis, league, season) : null, onauth));
  const role = $derived(share ?? (wantLog && log.data ? gamesRole(p.position, log.data.games) : null));
  const roleFailed = $derived(wantLog ? log.failure : null);
  const waiting = $derived(!role && !roleFailed && (wantLog ? log.data === null : frontPath !== null && !front.data));

  const fact = $derived.by(() => {
    if (p.availability?.why) return p.availability.why;
    if (panel === "trenches") {
      const f = slate?.rows.find((r) => r.game_id === game?.game_id && teamKey(r.offense) === tk)?.fact;
      if (f) return f.words;
    }
    return card.data ? (matchupOf(card.data)?.words ?? null) : null;
  });
  const name = $derived(splitName(p.player_name ?? ""));
  // HF-1: his team's home field, never the fantasy team's; HF-3: this week's stadium, with its weather, once it is known
  const day = $derived(gameDay(game?.venue, season, game?.kickoff, homeOf(p.team, season)));
  const scene = $derived(day.venue);
  let paused = $state(false);
  let broken = $state<string | null>(null);
  const photo = $derived(p.headshot_url && broken !== p.headshot_url ? p.headshot_url : null);
</script>

<article class="nx-panel" data-testid="preview" data-gsis={gsis} aria-label={p.player_name}>
  <header class="hero" class:nx-scene-box={scene} class:field={scene} data-venue={scene?.id ?? "none"}>
    {#if scene}<Scene venue={scene} air={day.air} {paused} sizes="32rem" /><Portrait url={p.headshot_url} name={p.player_name ?? ""} />{/if}
    <div class="relative z-10 flex min-h-52 w-[58%] flex-col justify-between p-5">
      <div>
        <p class="nx-cap text-accent!">{[teamLabel(p.team) ?? "Free agent", p.position].filter(Boolean).join(" / ")}{week ? ` · Week ${week}` : ""}</p>
        <h2 class="nx-num name uppercase" data-testid="preview-name"><span class="block">{name[0]}</span><span class="block">{name[1]}</span></h2>
        {#if scene && game?.venue}<div class="mt-3"><Conditions {day} where={game.venue.name} bind:paused /></div>{/if}
      </div>
      <button type="button" class="-mb-2 inline-flex min-h-11 items-center gap-1.5 self-start hover:text-accent" onclick={oncard} data-testid="preview-card">Player card<Icon name="right" size={15} /></button>
    </div>
    {#if !scene}
    <span class="edge" aria-hidden="true"></span>
    <div class="photo" aria-hidden="true" data-photo={photo ? "yes" : "no"}>
      {#if photo}
        <img src={photo} alt="" referrerpolicy="no-referrer" decoding="async" onerror={() => (broken = p.headshot_url)} />
      {:else}<span class="nx-num">{(name[0][0] ?? "") + (name[1][0] ?? "")}</span>{/if}
    </div>
    {/if}
  </header>
  <div class="p-5">
    {#if role}
      <p class="nx-cap" data-testid="role-window">{role.window}</p>
      <dl class="mt-3 grid grid-cols-3">
        {#each role.metrics as m (m.label)}
          <div class="flex min-w-0 flex-col-reverse justify-end border-l border-line pr-2 pl-3 first:border-0 first:pl-0" data-testid="role-metric">
            <dt class="mt-1 text-xs leading-snug text-ink-3">{m.label}</dt>
            <dd class="nx-num text-[2rem]">{m.value}</dd>
          </div>
        {/each}
      </dl>
    {:else if waiting}
      <div class="ll-skel h-20" role="status"><span class="sr-only">Loading…</span></div>
    {:else if roleFailed}
      <ErrorCard failure={roleFailed} compact onretry={() => log.retry()} />
    {:else}
      <p class="text-ink-3" data-testid="role-none">{p.position === "DEF" || p.position === "K" ? gameWords(p.team, game) : "No games on record for him this season."}</p>
    {/if}
    {#if fact}<p class="mt-4 leading-relaxed text-ink-2" data-testid="preview-fact">{fact}</p>{/if}
    {#if panel}
      <PanelLink id="preview:{gsis}:{panel}" {panel} target={panelTarget(p, game, week)} {league} {team} source="preview" class="nx-go mt-5 w-full" testid="preview-panel"
        ><Icon name="matchups" size={17} />{panel === "trenches" ? "In the Trenches" : "WR vs CB"}{pair ? ` · ${pair}` : ""}<Icon name="right" size={15} /></PanelLink
      >
    {:else if game?.bye}<p class="mt-4 text-ink-3" data-testid="preview-bye">On a bye this week: no matchup to look at.</p>{/if}
  </div>
</article>

<style>
  .hero {
    position: relative;
    overflow: hidden;
    background: repeating-linear-gradient(115deg, #1a2731 0 7px, #1d2b36 7px 9px);
  }
  .field::before {
    background: linear-gradient(90deg, #07121bf7 0%, #07121bdb 34%, #07121b59 66%, #07121b1a), linear-gradient(0deg, #0c141cb3, transparent 55%);
  }
  .name {
    margin-top: 0.75rem;
    font-size: clamp(2.125rem, 3.4vw, 3.125rem);
    font-style: italic;
    overflow-wrap: break-word;
  }
  .edge,
  .photo {
    position: absolute;
    inset: 0 0 0 48%;
  }
  .edge {
    background: var(--ll-accent);
    clip-path: polygon(30% 0, 100% 0, 100% 100%, 0 100%);
  }
  .photo {
    display: grid;
    place-items: end center;
    background: linear-gradient(#e4ebf0, #bccad4);
    clip-path: polygon(34.5% 0, 100% 0, 100% 100%, 4.5% 100%);
    color: #24313c;
  }
  .photo img {
    height: 94%;
    width: 100%;
    object-fit: cover;
    object-position: 50% 0;
    transform: translateX(8%);
  }
  .photo span {
    align-self: center;
    font-size: 4rem;
  }
</style>
