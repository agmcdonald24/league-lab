<script lang="ts">
  // ---- IL-5 (Wave I-L): the watchlist — the players the signed-in person saved with Watch on any player's card.
  // Each row is the player as his card has him in the league on screen (GET /api/account/watchlist?league=&team=):
  // his name, position and NFL team, his status today (the injury report after the availability overlay), this week's
  // projected points in this league's scoring, and where he is in this league (free agent / rostered by whom / yours).
  // A name opens the drawer (II-2's link hook); Remove takes him off. Signed out: one line to sign in (not a wall);
  // accounts off on the server: one line.
  import { account, AccountError, GateClosed, loadStatus, methodsOf } from "../lib/account.svelte";
  import type { LeagueOption } from "../lib/leagues";
  import { withContext } from "../lib/md";
  import { fmt } from "../lib/theme";
  import { loadWatchlist, unwatch, type WatchAnswer, type WatchRow } from "../lib/watchlist.svelte";
  import PosBadge from "../components/PosBadge.svelte";
  import ScreenHead from "../components/ScreenHead.svelte";

  let { options, league, team, onauth }: { options: LeagueOption[]; league: string; team: number | null; onauth: () => void } = $props();

  let data = $state<WatchAnswer | null>(null);
  let failed = $state<string | null>(null);
  let busy = $state<string | null>(null);
  let ready = $state(false);

  const name = $derived(options.find((o) => o.league_id === league)?.name ?? data?.league_name ?? "this league");
  const signedIn = $derived(!!(account.status?.enabled && account.status.signed_in));
  // the rows the account still holds (a Remove here, or Watch / Watching in the drawer, changes account.me at once)
  const kept = $derived(new Set((account.me?.watchlist ?? []).map((w) => w.player_key)));
  const rows = $derived((data?.players ?? []).filter((p) => kept.has(p.player_key)));
  const ctx = $derived({ league, team });
  // ISAF slice 5: signed out, one passkey CTA that comes back here (Account honours ?back= for an in-app path)
  const passkeyOn = $derived(methodsOf(account.status).includes("passkey"));
  const accountHref = $derived(`/account?back=${encodeURIComponent(withContext("/watchlist", ctx))}`);

  // read again when the league or team changes, or when a player was added (Watch in the drawer, on this screen); a
  // removal needs no read (`rows` follows the account at once)
  let askedFor = "";
  $effect(() => {
    const lt = `${league}|${team ?? ""}`;
    const keys = (account.me?.watchlist ?? []).map((w) => w.player_key);
    void loadStatus().then(async (s) => {
      ready = true;
      if (!s.enabled || !s.signed_in || !account.me) return;
      const missing = keys.some((k) => !data?.players.some((p) => p.player_key === k));
      if (lt === askedFor && !missing) return;
      askedFor = lt;
      failed = null;
      try {
        data = await loadWatchlist(league, team);
      } catch (e) {
        if (e instanceof GateClosed) onauth();
        else failed = e instanceof AccountError ? e.message : "Could not read your watchlist. Try again in a minute.";
      }
    });
  });

  async function retry() {
    failed = null;
    askedFor = `${league}|${team ?? ""}`;
    try {
      data = await loadWatchlist(league, team);
    } catch (e) {
      if (e instanceof GateClosed) onauth();
      else failed = e instanceof AccountError ? e.message : "Could not read your watchlist. Try again in a minute.";
    }
  }

  async function remove(p: WatchRow) {
    busy = p.player_key;
    try {
      await unwatch(p.player_key, "watchlist");
    } catch {
      failed = "Not removed: try again in a minute.";
    } finally {
      busy = null;
    }
  }

  const statusWords = (p: WatchRow) => p.status ?? "No injury designation";
  // the status tag: coral for a player who is out (Out, IR, Doubtful, Suspended), amber for a doubt, plain for none
  const statusTone = (s: string | null) =>
    s === null ? "text-ink-3" : /out|\bir\b|doubtful|suspend/i.test(s) ? "rounded-sm bg-bad-soft px-1.5 text-bad" : "rounded-sm bg-warn-soft px-1.5 text-warn";
  const projWords = (p: WatchRow) => (p.proj_points === null ? "not projected this week" : `${fmt.pts(p.proj_points)} projected`);
</script>

<main class="space-y-4" data-testid="watchlist">
  <!-- ISAF slice 5 (the brief's Watchlist row): signed out, why sign-in is needed and one passkey CTA that comes back
       here; signed in, the status first, then this week's points and where he is in the league. Signed out, empty and
       a failed read are three different states (the answer line, and a card for each below). -->
  <ScreenHead eyebrow={`Watchlist / ${name}`} title="Watchlist">
    {#snippet answer()}
      {#if !ready}
        Loading…
      {:else if !account.status?.enabled}
        <span data-testid="watchlist-off">A watchlist comes with an account, and accounts are not on for this server yet.</span>
      {:else if !signedIn}
        <span data-testid="watchlist-signin"
          >Sign in to keep a watchlist on any device: <a class="ll-link font-semibold" href="/account" data-testid="watchlist-signin-link">sign in or make an account</a>, then tap
          ☆ Watch on any player's card.</span
        >
      {:else if data && rows.length}
        <span data-testid="watchlist-stamp"
          >{rows.length === 1 ? "1 player" : `${rows.length} players`}{data.count > data.shown ? ` (the first ${data.shown} of ${data.count})` : ""} · projected points in {data.league_name ??
            name} scoring{data.week ? `, week ${data.week}` : ""}. Tap a name for his card.</span
        >
      {:else if data}
        <span data-testid="watchlist-empty">No players on your watchlist yet. Open any player's card and tap ☆ Watch.</span>
      {:else if !failed}
        Reading your watchlist…
      {/if}
    {/snippet}
  </ScreenHead>

  {#if ready && account.status?.enabled && !signedIn}
    <section class="space-y-3 rounded-lg border border-line bg-surface p-4" style="box-shadow:var(--ll-shadow)" data-testid="watchlist-why">
      <p class="ll-label">Why sign in</p>
      <p class="text-base leading-snug text-ink-2">
        A watchlist is kept on your account, not on this device, so it follows you to any phone or computer and the players' status, points and
        availability are read for the league you have open. Without an account there is nowhere to keep it.
      </p>
      <a class="ll-control primary inline-flex min-h-11 items-center justify-center px-4 font-bold" href={accountHref} data-testid="watchlist-signin-cta"
        >{passkeyOn ? "Sign in with a passkey" : "Sign in"}</a
      >
      <p class="text-sm text-ink-3">You come back here when you are signed in. Everything else on the site works without an account.</p>
    </section>
  {/if}

  {#if failed}
    <section class="flex flex-wrap items-center gap-3 rounded-lg border border-bad bg-bad-soft p-3" role="alert" data-testid="watchlist-failed">
      <p class="min-w-0 flex-1 text-base text-bad" data-testid="watchlist-error">{failed}</p>
      {#if signedIn}<button type="button" class="ll-control min-h-11 px-4 font-semibold" onclick={retry} data-testid="watchlist-retry">Try again</button>{/if}
    </section>
  {/if}

  {#if signedIn && !data && !failed}
    <div class="space-y-2" role="status" data-testid="watchlist-loading"><span class="sr-only">Loading…</span><div class="ll-skel h-16"></div><div class="ll-skel h-16"></div></div>
  {/if}

  {#if signedIn && data && !rows.length && !failed}
    <section class="rounded-lg border border-line bg-raised p-4 text-base leading-snug text-ink-2" data-testid="watchlist-empty-card">
      Open any player's card and tap <strong class="text-ink">☆ Watch</strong>. He shows up here with his status, this week's points in {data.league_name ?? name} scoring and
      whether he is free in the league.
    </section>
  {/if}

  {#if signedIn && rows.length}
    <ul class="grid gap-2 wide:grid-cols-2" data-testid="watchlist-rows">
      {#each rows as p, ix (`${p.player_key}#${ix}`)}
        <li
          class="flex items-start gap-3 rounded-lg border border-line bg-surface p-3"
          style="box-shadow:var(--ll-shadow)"
          data-testid="watchlist-row"
          data-player={p.player_key}
          data-owner={p.owner?.kind ?? "unread"}
        >
          <div class="min-w-0 flex-1 space-y-1">
            {#if p.read}
              <div class="flex flex-wrap items-center gap-x-2 gap-y-1 text-sm">
                <PosBadge pos={p.position} />
                <span class="text-ink-2">{p.team ?? "no NFL team"}</span>
                <span class="font-semibold {statusTone(p.status)}" data-testid="watchlist-status">{statusWords(p)}</span>
              </div>
              <a class="ll-name block text-lg leading-snug font-bold break-words" href={withContext(`/player/${encodeURIComponent(p.player_key)}`, ctx)} data-testid="watchlist-name"
                >{p.player_name}</a
              >
              <div class="flex flex-wrap items-baseline gap-x-2 text-sm leading-snug text-ink-2">
                <span class="font-semibold text-ink tabular-nums" data-testid="watchlist-proj">{projWords(p)}</span>{#if p.proj_points !== null && p.week}<span class="text-ink-3">week {p.week}</span>{/if}
                <span class={p.owner?.kind === "free_agent" ? "font-semibold text-accent" : p.owner?.kind === "yours" ? "font-semibold text-ink" : ""} data-testid="watchlist-owner">{p.owner?.words ?? ""}</span>
              </div>
            {:else}
              <div class="font-mono text-sm text-ink-2">{p.player_key}</div>
              <div class="text-sm text-ink-3" data-testid="watchlist-unread">Not read: {p.words ?? "try again in a minute"}.</div>
            {/if}
          </div>
          <button
            type="button"
            class="ll-control inline-flex min-h-11 shrink-0 items-center px-3 text-sm font-semibold"
            disabled={busy === p.player_key}
            aria-label={`Remove ${p.player_name ?? p.player_key} from your watchlist`}
            onclick={() => remove(p)}
            data-testid="watchlist-remove">Remove</button
          >
        </li>
      {/each}
    </ul>
  {/if}
</main>
