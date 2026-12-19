<script lang="ts">
  // ---- DY-8b round 3: the source picker — every upload of the selected player-game, in the API's order (priority,
  // playable first, coverage match, newest; the first is the default lead). Each option says who uploaded it, what it
  // is (highlights, an individual cutup, a season reel, analysis), how much it covers in neutral words when that is the
  // uploader's claim, its length and enough of its title to tell two uploads of one channel apart.
  import type { FilmGroup } from "../../lib/api";
  import { angleLabel, coverageLabel, linkOnly, materialLabel, snip, tagLabels } from "../../lib/film";

  let { group, current, onpick }: { group: FilmGroup; current: string; onpick: (videoId: string) => void } = $props();
</script>

{#if group.sources.length > 1}
  <div class="mt-3" data-testid="film-sources">
    <h3 class="ll-label mb-1.5" id="film-sources-h">{group.videos} uploads of this {group.kind === "game" || group.kind === "condensed" ? "game" : "player"} · pick one</h3>
    <ul class="divide-y divide-line overflow-hidden rounded-lg border border-line bg-surface" aria-labelledby="film-sources-h">
      {#each group.sources as s, i (s.video_id)}
        {@const on = s.video_id === current}
        {@const extra = [angleLabel(s), ...tagLabels(s)].filter(Boolean)}
        <li>
          <button
            type="button"
            class="flex w-full items-start gap-2 border-l-4 px-3 py-2 text-left hover:bg-raised {on ? 'border-accent bg-accent-soft' : 'border-transparent'}"
            aria-pressed={on}
            data-video={s.video_id}
            data-testid="film-source"
            onclick={() => onpick(s.video_id)}
          >
            <span class="min-w-0 flex-1">
              <span class="block truncate text-sm font-semibold text-ink"
                >{on ? "▶ " : ""}{s.channel ?? "Uploader not checked yet"}{#if i === 0}<span class="ml-1.5 rounded bg-sunken px-1.5 py-0.5 text-[11px] font-semibold text-ink-2" data-testid="film-source-lead">Lead</span>{/if}</span
              >
              <span class="block text-xs text-ink-2"
                >{materialLabel(s, group.kind)}{coverageLabel(s) ? ` · ${coverageLabel(s)}` : ""}{extra.length ? ` · ${extra.join(" · ")}` : ""}{s.length ? ` · ${s.length}` : ""}{linkOnly(s)
                  ? " · on YouTube only"
                  : ""}</span
              >
              {#if s.title}<span class="block truncate text-xs text-ink-3" title={s.title}>{snip(s.title)}</span>{/if}
            </span>
          </button>
        </li>
      {/each}
    </ul>
    {#if group.videos > group.sources.length}<p class="mt-1 text-xs text-ink-3">The {group.sources.length} best of {group.videos}.</p>{/if}
  </div>
{/if}
