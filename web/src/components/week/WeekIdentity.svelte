<script lang="ts">
  // ---- WK-A (brief § A.1 Identity): week and bracket as the eyebrow, the team name as the heading, then record,
  // standing and the compact format. The bracket wording is the API's (`context.label`: the confirmed bracket's round, or
  // the standings with the playoff field size when the bracket is unknown). Nothing shown for an unknown part.
  import type { WeekContext } from "../../lib/api";
  import type { Identity } from "../../lib/weekView";

  let { id, team, c = null, dim = false }: { id: Identity; team: string; c?: WeekContext | null; dim?: boolean } = $props();
  const TONE: Record<string, string> = { title: "text-accent", consolation: "text-ink-2", table: "text-ink-3", season: "text-ink-3" };
</script>

<section class="min-w-0 space-y-0.5" class:opacity-60={dim} data-testid="week-identity">
  <p class="ll-label {TONE[id.bracket ?? 'season']}" data-testid="week-eyebrow" data-bracket={id.bracket ?? ""}
    data-source={c?.source ?? ""} data-phase={c?.phase ?? ""} data-eliminated={String(!!c?.eliminated)} data-bracket-missing={String(!!c?.bracket_missing)}>{id.eyebrow}</p>
  <h1 class="ll-display text-2xl break-words text-ink wide:text-3xl" data-testid="team-name">{team}</h1>
  {#if id.record || id.standing || id.format}
    <p class="text-sm text-ink-2" data-testid="identity-line">
      {#if id.record || id.standing}<span data-testid="record-line">{[id.record, id.standing].filter(Boolean).join(" · ")}</span>{/if}{#if id.format}<span
          class="text-ink-3">{id.record || id.standing ? " · " : ""}{id.format}</span
        >{/if}
    </p>
  {/if}
</section>
