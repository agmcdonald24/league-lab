<script lang="ts">
  // MR-1: the offensive line under the takeaway. The same five: one quiet line. A change: who is out, who moved and who is
  // in, with the five spots drawn and the changed ones marked in words as well as colour. Never better or worse.
  import type { LineRead } from "../../../lib/next/matchupRead";
  import { surname } from "../../../lib/trenches";

  let { line }: { line: LineRead } = $props();
  const TAG = { new: "New", returning: "Back", moved: "Moved" } as const;
</script>

<div class="mt-3 border-t border-line pt-2.5" data-testid="line-note" data-kind={line.kind}>
  <p class="text-[13px] leading-snug text-ink-2"><b class={line.kind === "changed" ? "text-warn" : "text-ink"}>{line.title}</b>{line.body ? ` ${line.body}` : ""}</p>
  {#if line.men.length}
    <ol class="five" aria-label="The projected five" data-testid="line-five">
      {#each line.men as p (p.gsis_id)}
        <li class:changed={p.change} data-slot={p.slot} data-change={p.change}>
          <span class="spot">{p.slot}</span><span class="name">{surname(p.player_name)}</span>{#if p.change}<span class="tag">{TAG[p.change]}</span>{/if}
        </li>
      {/each}
    </ol>
  {/if}
</div>

<style>
  .five {
    display: grid;
    grid-template-columns: repeat(5, minmax(0, 1fr));
    gap: 4px;
    margin-top: 0.625rem;
    border-radius: 6px;
    background: var(--nx-field);
    padding: 0.625rem 0.25rem;
    text-align: center;
    font-size: 0.6875rem;
    line-height: 1.2;
  }
  .five li {
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 4px;
    min-width: 0;
  }
  .spot {
    display: grid;
    place-items: center;
    width: 2rem;
    height: 2rem;
    border: 1px solid #699bc3;
    border-radius: 50%;
    background: #164365;
    font-weight: 700;
  }
  .name {
    max-width: 100%;
    overflow-wrap: anywhere;
  }
  .changed .spot {
    border-color: var(--ll-warn);
    background: #4b3a22;
  }
  .changed .spot,
  .tag {
    color: var(--ll-warn);
  }
  .tag {
    font-weight: 700;
  }
</style>
