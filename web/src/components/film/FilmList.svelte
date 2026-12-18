<script lang="ts">
  // ---- DY-8b: a compact list of uploads (the Film Room's results, "More of …"): the position, the player, his team at
  // game time, season · week / opponent, the type and the uploader. Rows are buttons; nothing is embedded in a list.
  import type { FilmItem } from "../../lib/api";
  import { itemKey, TYPE_WORDS, whenWords } from "../../lib/film";
  import PosBadge from "../PosBadge.svelte";

  let {
    items,
    selected = null,
    onselect,
    showPlayer = true,
    testid = "film-list",
    label = "Film",
  }: { items: FilmItem[]; selected?: string | null; onselect: (f: FilmItem) => void; showPlayer?: boolean; testid?: string; label?: string } = $props();
</script>

<ul class="divide-y divide-line overflow-hidden rounded-lg border border-line bg-surface" aria-label={label} data-testid={testid}>
  {#each items as f (itemKey(f))}
    {@const on = selected === itemKey(f)}
    <li>
      <button
        type="button"
        class="flex min-h-14 w-full items-start gap-2.5 px-3 py-2.5 text-left hover:bg-raised {on ? 'bg-accent-soft' : ''}"
        aria-pressed={on}
        data-key={itemKey(f)}
        data-testid="film-row"
        onclick={() => onselect(f)}
      >
        {#if showPlayer}<span class="mt-0.5 shrink-0"><PosBadge pos={f.player?.position} /></span>{/if}
        <span class="min-w-0 flex-1">
          {#if showPlayer}
            <span class="block truncate font-semibold text-ink">{on ? "▶ " : ""}{f.player?.name ?? "Unknown player"}{#if f.team ?? f.player?.team ?? f.player?.school}<span class="font-normal text-ink-3">{` · ${f.team ?? f.player?.team ?? f.player?.school}`}</span>{/if}</span
            >
          {:else}
            <span class="block truncate font-semibold text-ink">{on ? "▶ " : ""}{f.title ?? "Untitled upload"}</span>
          {/if}
          <span class="block text-sm text-ink-2">{whenWords(f)} · {TYPE_WORDS[f.section] ?? f.section}{f.embed ? "" : " · on YouTube only"}</span>
          <span class="block truncate text-xs text-ink-3">{f.channel ?? "Uploader not checked yet"} · YouTube{f.length ? ` · ${f.length}` : ""}</span>
        </span>
      </button>
    </li>
  {/each}
</ul>
