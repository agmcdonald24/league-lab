<script lang="ts">
  // ---- SEO-1: a public page the app has no screen of its own for ("/nfl…", "/research…", a rookie ranking per
  // format, any other "/dynasty/…" or "/prospects/…" page), in the frame like every research screen. The page is the
  // server's (api/league_lab_api/public: the same HTML crawlers and readers without JavaScript get): the one the
  // server rendered into this first load when the path matches (lib/ssr.ts), else `GET /api/public/page?path=`.
  // Same-site links in it are the app's (App.svelte's interceptLinks: no reload); a file (a dataset's .csv) loads.
  import "../next-pages.css"; // ---- UX-1: scoped to the new design
  import { APP_NAME } from "../lib/brand";
  import { ApiError, get } from "../lib/api";
  import { failureOf, type Failure } from "../lib/remote.svelte";
  import { restoreScroll } from "../lib/router.svelte";
  import { normPath, takeSsr, type PublicPageData } from "../lib/ssr";
  import ErrorCard from "../components/ErrorCard.svelte";
  import { setPageTitle } from "../lib/title.svelte"; // ISAF build review §2

  let { path }: { path: string } = $props();

  let page = $state<PublicPageData | null>(null);
  let pageState = $state<"loading" | "ok" | "missing" | "failed">("loading");
  let failure = $state<Failure | null>(null);
  let attempt = $state(0);
  // read again only when the path (or a Try again) changes, never on a query change under it (the drawer's ?pane=)
  let asked: { path: string; attempt: number } | null = null;
  $effect(() => {
    const p = normPath(path);
    const a = attempt;
    if (asked?.path === p && asked.attempt === a) return;
    asked = { path: p, attempt: a };
    const first = takeSsr(p);
    if (first) {
      page = first;
      pageState = "ok";
      return;
    }
    page = null;
    pageState = "loading";
    get<PublicPageData>(`/api/public/page?path=${encodeURIComponent(p)}`)
      .then((d) => {
        if (asked?.path !== p) return;
        page = d;
        pageState = "ok";
        restoreScroll();
      })
      .catch((e) => {
        if (asked?.path !== p) return;
        if (e instanceof ApiError && e.status === 404) pageState = "missing";
        else {
          failure = failureOf(e);
          pageState = "failed";
        }
      });
  });

  // the tab's title is the page's (the server's own words, "… | isuckatfantasy")
  $effect(() => setPageTitle(page?.title ?? (pageState === "missing" ? `Not found · ${APP_NAME}` : APP_NAME))); // ISAF review §2: lib/title

  const crumbs = $derived(page?.breadcrumbs ?? []);
  const eyebrow = $derived(crumbs.length > 2 ? crumbs.slice(1, -1).map((c) => c.name).join(" / ") : "Research");

  // a link to a file (a dataset's CSV, the sitemap) is not a screen: load it, never the app's router
  function files(e: MouseEvent) {
    if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    const a = (e.target as Element | null)?.closest?.("a");
    const href = a?.getAttribute("href");
    if (!href || !href.startsWith("/") || !/\.[a-z0-9]{2,5}(?:[?#].*)?$/i.test(href)) return;
    e.preventDefault();
    location.href = href;
  }
</script>

<main class="space-y-4 pb-6" data-testid="public-page">
  {#if pageState === "loading"}
    <div class="space-y-3" role="status" data-testid="loading"><span class="sr-only">Loading…</span><div class="ll-skel h-8 w-1/2"></div><div class="ll-skel h-40"></div></div>
  {:else if pageState === "missing"}
    <section class="space-y-2 rounded-lg border border-line bg-surface p-5" data-testid="public-missing">
      <h1 class="text-xl font-bold">No page at that address.</h1>
      <p class="text-ink-2">It may have moved. <a class="ll-link" href="/research">See the research</a> or <a class="ll-link" href="/nfl">the NFL stats</a>.</p>
    </section>
  {:else if pageState === "failed" || !page}
    <ErrorCard {failure} onretry={() => attempt++} />
  {:else}
    {#if crumbs.length > 1}
      <nav aria-label="Breadcrumb" data-testid="public-crumbs">
        <ol class="flex flex-wrap gap-x-1.5 gap-y-1 text-sm text-ink-3">
          {#each crumbs as c, i (`${c.path}#${i}`)}
            <li class="flex items-center gap-1.5">
              {#if i > 0}<span aria-hidden="true">›</span>{/if}
              {#if i < crumbs.length - 1}<a class="ll-name" href={c.path}>{c.name}</a>{:else}<span aria-current="page" class="text-ink-2">{c.name}</span>{/if}
            </li>
          {/each}
        </ol>
      </nav>
    {/if}
    <header class="space-y-1.5" data-testid="public-head">
      <p class="ll-context">{eyebrow}</p>
      <h1 class="ll-display text-2xl text-ink wide:text-3xl" data-testid="public-title">{page.h1}</h1>
      {#if page.updated}<p class="text-sm text-ink-3" data-testid="public-updated">Data as of <time datetime={page.updated}>{page.updated}</time>.</p>{/if}
    </header>
    <!-- svelte-ignore a11y_click_events_have_key_events, a11y_no_static_element_interactions (a delegate for the links inside; they keep their own keyboard behaviour) -->
    <div class="pub min-w-0 text-base leading-relaxed text-ink" onclick={files} data-testid="public-body">
      <!-- eslint-disable-next-line svelte/no-at-html-tags -- the body is HTML our own API built and escaped (api/league_lab_api/public/markup.py is its only writer), never user input -->
      {@html page.body}
    </div>
  {/if}
</main>

<style>
  /* the server's markup (markup.py) on the app's tokens: tables, the source line, the missing-value dash */
  .pub :global(h2) {
    margin: 1.5rem 0 0.5rem;
    font-size: 1.125rem;
    font-weight: 700;
    color: var(--ll-ink);
  }
  .pub :global(p) {
    margin: 0.5rem 0;
    max-width: 44rem;
  }
  .pub :global(ul) {
    max-width: 44rem;
    margin: 0.5rem 0;
    padding-left: 1.25rem;
    list-style: disc;
  }
  .pub :global(ol) {
    max-width: 44rem;
    margin: 0.5rem 0;
    padding-left: 1.25rem;
    list-style: decimal;
  }
  .pub :global(li) {
    margin: 0.25rem 0;
  }
  .pub :global(a:not([class])) {
    color: var(--ll-accent);
    text-decoration: underline;
    text-decoration-color: color-mix(in srgb, currentColor 30%, transparent);
    text-underline-offset: 2px;
  }
  .pub :global(.tw) {
    margin: 0.5rem 0 1rem;
    overflow-x: auto;
    border: 1px solid var(--ll-line);
    border-radius: 0.5rem;
    /* a shade at the right edge while there are more columns that way (the first layer rides with the content and covers
       it at the end) */
    background:
      linear-gradient(to left, var(--ll-surface) 30%, transparent) right / 2.5rem 100% no-repeat local,
      linear-gradient(to left, color-mix(in oklab, var(--ll-ink-3) 45%, transparent), transparent) right / 0.75rem 100% no-repeat scroll,
      var(--ll-surface);
    box-shadow: var(--ll-shadow);
  }
  /* the column that names the row stays in view */
  .pub :global(tbody th),
  .pub :global(.rh) {
    position: sticky;
    left: 0;
    z-index: 1;
    background: var(--ll-surface);
  }
  @media (max-width: 40rem) {
    .pub :global(tbody th),
    .pub :global(.rh) {
      max-width: 9rem;
      white-space: normal;
    }
  }
  .pub :global(table) {
    width: 100%;
    border-collapse: collapse;
    font-size: 0.875rem;
  }
  .pub :global(caption) {
    padding: 0.5rem 0.75rem;
    text-align: left;
    font-weight: 600;
    color: var(--ll-ink-2);
  }
  /* the caption is as wide as the table: its words stay on the screen */
  .pub :global(caption span) {
    position: sticky;
    left: 0.75rem;
    display: inline-block;
    max-width: calc(100vw - 4rem);
  }
  .pub :global(th),
  .pub :global(td) {
    padding: 0.5rem 0.75rem;
    border-bottom: 1px solid var(--ll-line);
    text-align: left;
    white-space: nowrap;
  }
  .pub :global(tbody tr:last-child > *) {
    border-bottom: 0;
  }
  .pub :global(thead th) {
    background: var(--ll-raised);
    font-size: 0.75rem;
    font-weight: 700;
    letter-spacing: 0.04em;
    text-transform: uppercase;
    white-space: normal;
    vertical-align: bottom;
    color: var(--ll-ink-3);
  }
  .pub :global(thead .rh) {
    background: var(--ll-raised);
  }
  .pub :global(tbody th) {
    font-weight: 600;
  }
  .pub :global(.num) {
    text-align: right;
    font-variant-numeric: tabular-nums;
  }
  .pub :global(.na) {
    color: var(--ll-ink-3);
  }
  .pub :global(.src),
  .pub :global(.meta) {
    font-size: 0.875rem;
    color: var(--ll-ink-3);
  }
  .pub :global(dl.facts) {
    display: grid;
    grid-template-columns: fit-content(55%) 1fr;
    gap: 0.25rem 1rem;
    margin: 0.5rem 0;
  }
  .pub :global(dt) {
    color: var(--ll-ink-3);
  }
  .pub :global(dd) {
    margin: 0;
  }
</style>
