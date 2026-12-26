# Design — the web app's system (Wave G, G3)

The look Andrew asked for (2026-10-02, five Madden screenshots): **the player card is the unit** (headshot, a big
headline number, position and team as badges, one line of context); **dark first** with a light mode from the
system; **dense panels with a strong type hierarchy** (small uppercase labels, big numbers); **list on the left, detail
on the right** at desktop width, stacked on a phone; **bars and meters** for comparisons; **team colors as accents**.
What we do not copy: game chrome ("Press X", currencies, OVR ratings we do not have, fake badges, background art,
condensed display fonts that must be downloaded). The words stay plain (`docs/WORDS.md`).

Files: `web/src/app.css` (tokens), `web/src/lib/theme.ts` (team accents, position colors, chart roles, number
formats), `web/src/lib/chart.ts` (the chart kit's arithmetic), `web/src/components/*` (the pieces below).

## Tokens (`app.css`)

**The December 2026 redesign (the ISAF brief: `isaf-theme.css`, the twelve-page design review).** The dark set is
the brief's palette, name for name; the light set keeps the earlier light values with the same roles. Every color is a
CSS variable `--ll-*` set for light (`:root`) and dark (`@media (prefers-color-scheme: dark)`), exposed to Tailwind
through `@theme inline`, so components write `bg-surface text-ink-2 border-line` and never a raw color.

| Role (the brief's name) | Tailwind | Dark | Light | Use |
|---|---|---|---|---|
| page (canvas) | `bg-page` | `#0b1017` | `#f2f4f7` | behind everything; a control's fill |
| surface (panel) | `bg-surface` | `#141b26` | `#ffffff` | a card / panel |
| raised | `bg-raised` | `#1a2331` | `#f3f5f8` | a tile inside a panel, a chip, hover |
| sunken (shell) | `bg-sunken` | `#10161f` | `#e9edf2` | a bar's track |
| line (rule) / line-strong (control-edge) | `border-line` / `border-line-strong` | `#303b4a` / `#68798f` | `#d6dce5` / `#9aa6b8` | hairlines / a control's edge |
| ink / ink-2 / ink-3 (text / body / secondary) | `text-ink` … | `#f6f8fc` / `#d6dfeb` / `#abb9cd` | `#0b1017` / `#39455a` / `#5c6579` | text: primary / body / labels, axes (ink-3 ≥ 4.5:1 on every surface, both modes: e2e `ie2` "contrast") |
| accent (action) · on-accent (action-ink) · accent-soft (selected) | `bg-accent text-on-accent`, `text-accent`, `bg-accent-soft` | `#3dde78` · `#07140d` · `#122d26` | `#15803d` · `#ffffff` · `#e3f5ea` | solid green: **the current section and the strongest action only**; the tinted surface inside a green outline: a selected filter, sub-tab or window |
| good / insight / warn / bad (gain / takeaway / risk / loss) | `text-good` `text-insight` `text-warn` `text-bad`, `bg-warn-soft` `bg-bad-soft` | `#3dde78` / `#a0ef55` / `#ffc168` / `#ff8b82`; washes `#31271b` / `#3a2224` | `#15803d` / `#4d7c0f` / `#8a4b00` / `#b42318`; `#fff1dc` / `#fde8e6` | deltas and states, always with a sign or an icon. Amber = risk or timing (a closed deadline, a lock), coral = a loss or an error, lime = a takeaway's check |
| focus | `outline-focus` | `#9bd4ff` | `#1d4ed8` | the 3 px ring on everything that takes focus (`:focus-visible`, offset 3 px) |
| series-1 · hot / due | `--ll-series-1`, `--ll-div-hot` / `--ll-div-due` | `#3295ff`, `#ff9c37` / `#3295ff` | `#2a78d6`, `#eb6834` / `#2a78d6` | a chart's main series; over- vs under-performing |
| sequential | `seqFill(t)` | `#141b26` → `#86b6ef` | `#f3f7fd` → `#184f95` | heatmaps |
| grid / axis | `--ll-grid` / `--ll-axis` | `#222c3a` / `#303b4a` | `#e3e6ec` / `#c3c8d2` | hairline, solid, never dashed |
| positions | `--ll-pos-<p>` / `--ll-pos-<p>-bg` | RB `#1ad365` · WR `#62b1ff` (charts `#3295ff`) · QB `#ff9c37` · TE `#c286fa` · K `#71d8e5` · DEF `#bec9da`; washes `#103728` `#142f51` `#3b291c` `#322340` `#183139` `#313b4c` | the dark steps of the same hues on pale washes | the position tag (`PosBadge`): **the abbreviation in the position's color on its wash** — the letters carry the meaning |

**Type**: Helvetica Neue for text and figures, Avenir Next (heavy) for display, both local stacks with system fallbacks
(`--font-sans`, `--font-display`; nothing is downloaded). `.ll-display` = a screen's title (800, −0.03 em; 28 px on a
phone, 36 / 42 from 1024 px); `text-xl` 22 / 28 at 700 = a section title; `text-base` 16 / 24 body; `text-sm` 14 / 20;
`.ll-label` 12 / 16 at 700, spaced 0.085 em, uppercase, ink-3 = a label; `.ll-context` the same in the action green = a
screen's context line ("TRADES · CALCULATOR"); `text-num` 40 = a panel's headline number; `text-hero` 48 = the one number
a screen leads with. Big numbers use proportional figures; columns of numbers use `.tabnum`.

**Spacing**: the 12-column grid's content maximum is 1504 px (`max-w-content`), gutters `px-gutter` (16 → 40 px), gaps
`gap-gap` (16 → 20 px), a panel pads `p-inset` (16 → 24 px); lists are 48–56 px rows; every control is 44 px tall.
**Radii**: `rounded-sm` 6 (chips, tags), `rounded-md` 9 (controls, inputs), `rounded-lg` 12 (panels).
**Breakpoints**: phone first at 390 px; `sm` 640 px (more table columns); `wide` **1024 px** (was 900: editor + result,
list + detail side by side; the tabs move into the top bar). Nothing scrolls sideways at 320, 390, 768 or 1024.
**Controls** (`.ll-control`): 44 px, the control edge on the canvas, hover lights the edge green; `aria-pressed` /
`aria-current` = the tinted surface inside the green outline; `.primary` = solid green (one per screen). `.ll-warning`
= the amber notice (a closed deadline). `Tabs`, `Chips`, the sub-tabs and `WindowControl` follow the same hierarchy.

**Team accents** (`theme.ts`): `TEAMS[abbr] = { name, primary, accent }` for all 32 teams in nflverse codes (`LA` = the
Rams; `LAR`, `JAC`, `WSH`, `OAK`, `SD`, `STL` map over). `primary` fills the team badge (`onColor(primary)` picks white
or ink); `accent` is the team color that reads on both surfaces (the card's top stripe and glow, the headshot's halo, a
team bar). A free agent is neutral gray. `teamLabel("LA")` → `LAR`.

## Components (`web/src/components/`)

```svelte
<script lang="ts">
  import Card from "../components/Card.svelte";
  import PlayerCard from "../components/PlayerCard.svelte";
  import PlayerRow from "../components/PlayerRow.svelte";
  import StatTile from "../components/StatTile.svelte";
  import Bar from "../components/Bar.svelte";
  import Meter from "../components/Meter.svelte";
  import Table from "../components/Table.svelte";
  import ListDetail from "../components/ListDetail.svelte";
  import Tabs from "../components/Tabs.svelte";
  import ScreenHead from "../components/ScreenHead.svelte";
  import { fmt, team } from "../lib/theme";
</script>
```

- **TopBar** — rendered ONCE by `App.svelte` for every league screen and the player's page (pages do not render it):
  the four tabs by task, the search field, the league / team picker, the overflow menu (⋯) and the second row of the
  tab's screens — see **§ Navigation**. The sections live in `TopBar.svelte`'s module (`SECTIONS`, `sectionOf`). The
  page content sits in `App.svelte`'s container (`max-w-6xl`, `px-4`, room for the bottom bar): a page starts with its
  `<main>`, no side padding of its own.
- **PlayerPane** — the research pane (mounted ONCE by `App.svelte`; a screen calls `openPane` / `paneLink` from
  `lib/pane.svelte.ts`) — see **§ Pane**.
- **ScreenHead** — the top of a screen, the answer first:
  `<ScreenHead eyebrow="Research · Trends" title="Who is due, who is running hot">{#snippet answer()}…{/snippet}</ScreenHead>`
- **Card** — the panel: `<Card title="Usage" accent={team(p.team).accent} testid="usage">…</Card>`; `tone="raised" | "accent"`,
  `pad={false}` for a list inside, an `action` snippet on the title's right.
- **PlayerRow** — one player in a list: `<PlayerRow player={p} href={withContext(`/player/${p.gsis_id}`, ctx)} context="WR4 · yours"
  value={fmt.pts(p.proj)} valueLabel="proj" yours={p.rostered_by_roster_id === team} />`; `rank`, `selected`,
  `onselect` (list + detail: a tap on the row picks him for the detail pane; a tap on the name opens his card), a `trailing`
  snippet (a bar instead of the number). `player` = `{ gsis_id, player_name, position, team, headshot_url }` — the
  contract's player fields.
- **PlayerCard** — the unit: `<PlayerCard player={p} number={fmt.pts(p.proj)} numberLabel="Week 5" line="7.1 targets per game · 26% share"
  context="Shake & Bake" href={…} />`; `compact` for a grid; an `extra` snippet for bars under the line.
- **Headshot** — `<Headshot url={p.headshot_url} team={p.team} size={40} />`: lazy, the team's color behind, a silhouette
  when null or broken. **PosBadge** `<PosBadge pos="WR" />`, **TeamBadge** `<TeamBadge team="DET" />`.
- **StatTile** — `<StatTile label="Points per game" value="14.2" delta={+2.1} caption="vs his expected" />`; `upIsGood={false}`
  flips the delta's color; `size="sm" | "md" | "lg"`; a grid of them: `grid grid-cols-2 gap-2 sm:grid-cols-4`.
- **Bar** — a comparison bar (label · value · bar): `<Bar label="Target share" value={0.26} max={0.35} display="26%" mark={0.2}
  markLabel="top-12 average" />`; with `min < 0` the bar grows either way from a middle zero (over / under):
  `<Bar value={gap} min={-6} max={6} color="var(--ll-div-hot)" negColor="var(--ll-div-due)" />`.
- **Meter** — a share of a whole, same-hue track: `<Meter label="Snaps" value={0.82} />`.
- **Table** — sortable, never sideways on a phone: `columns: { key, label, align?, sortable?, phone?: false, width? }[]`
  (`phone: false` → shown from 640 px), rows through a `cell(row, key, i)` snippet, `sort` / `dir` / `onsort`,
  `highlight(row)` (yours).
- **ListDetail** — `<ListDetail>{#snippet list()}…{/snippet}{#snippet detail()}…{/snippet}</ListDetail>`: two columns from
  900 px (the detail sticky), stacked on a phone (`detailFirst` puts the detail on top).
- **Tabs** — a segmented row: links (`href`, shareable, one history entry) or buttons (`onpick`); `fill` shares the row.
- **Chips** — a row of filter chips: `<Chips label="Position" testid="pos" current={pos} onpick={(p) => setParams({ position: p })} items={…} />`
  (put filters in the URL with `setParams`: shareable, no Back step).
- **Coming** — a screen on its way: `<Coming title="Waivers" what="…" />` (the Decisions tabs until G4's screens land).
- **GameLog** — the player card's chart card (fetches `/api/player/{gsis}/games`, 2026 / 2025, the answer above the chart):
  `<GameLog gsis={id} {league} season={2026} {onauth} leagueName="…" />`.

**Loading a screen's data**: `const r = new Remote<T>(); $effect(() => r.load(path, onauth));` (`lib/remote.svelte.ts`):
the cached answer at once (Back renders synchronously), the error in plain words, `keep` holds the old answer while a
new one loads (no skeleton flash). **For G4's screens**: render inside `App.svelte`'s container (no `TopBar` of your
own); wire a route by replacing its `<Coming …>` line in `App.svelte` with a lazy import like the research screens'
(`LAZY` map); start with `ScreenHead` + the answer; use `PlayerCard` / `PlayerRow` / `Bar` for the free agents and the
trade sides.
- Wave F pieces restyled on the tokens: **Section** (the player card's sections), **Metrics** (now StatTiles),
  **Expander**, **LineupTable**, **Md**, **Picker**, **Login**.

- **Wave I-A (IA-1) patterns.** *Short names*: `shortName(name, position, others)` (`lib/names.svelte.ts`) — "J. Jefferson"
  under 640 px, the first name grown only when two in the same list would read the same ("Jam." / "Jav. Williams"), a
  defense and a first name in initials ("D.J.") never shortened; the whole name stays in the link's `aria-label`.
  *LineupTable*: a 32 px headshot on every row (the table-row size: a 40 px `PlayerRow` headshot leaves no room for the
  name at 375 px); the flag (OUT chip, locked, injury tag) and, in the full list, the margin go under the name on a phone,
  so the name keeps the width. *Section title* (a section that is not a `Card`): `<h2 class="text-lg font-bold
  leading-tight">` with an optional one-line `text-sm text-ink-3` caption under it (My Week's "Your lineup", Matchups'
  "The cornerbacks your receivers face"). *Decision card*: the call (bold) · the reason (body size, `text-ink-2`,
  `data-testid="card-why"`) · the small print (`text-sm text-ink-3`: the odds, the numbers, the ranges, the matchups).
  *A list row's numbers* (Trends): one header row of `ll-label`s over the list and a 5-column strip under each
  `PlayerRow`, indented to the name (`pl-16`), the season value under the last-3 value on a phone.

- **Wave I-B (IB-3) patterns.** *Tone chip* (Matchups): the signal of a matchup is a word — Favorable / Neutral /
  Difficult — in the state color (good / ink-3 / bad) on its 22 % wash, ▲ / ▼ before it (color never alone); the rank
  sits under it in 11 px `text-ink-3` ("#3 toughest vs RB"; a cornerback call's certainty — likely / unclear / no call —
  takes that place). *Tone heatmap*: `Heatmap … tones` fills a cell with its tone's wash (30 %), prints ▲ / ▼ with the
  number, and the legend names the three tones. *View toggle* (Season): `Tabs fill size="sm"` under the screen head
  ("Value to my lineup" · "Who scores the most"), in the URL (`?view=points`; the default left out). *Decision card*
  (My Week): the status chip first (Roster alert — IN-5, was Change needed — on `bg-warn-soft`, Already set on `bg-accent-soft`, Close call on
  `bg-raised`; the card's left rule turns warn on a change), the slot label and the strength word on the same row, the
  call in one line (both names whole), the reason (last names), a "Compare these players" button, and the odds, ranges
  and numbers behind a "Why?" `<details>`.

- **Wave I-B (IB-2) patterns.** *Claim card* (`routes/decisions/ClaimCard.svelte`, Waivers): the free agent (48 px
  headshot, name, position + team, "drop X" in the context line), the lineup gain as the number with its span under it
  (`ll-label`: "weeks 4–7", or "week 5" in Bye coverage), then ONE reason (body size: a fact — the role, the bye, the
  slot), then the claim's cost (`text-sm text-ink-3`). A drop who starts for you this week or next adds a `bg-warn-soft`
  box: "X starts for you this week." + the best claim that keeps him, or the line that none does — never one without
  the other. `compact` = a list row (no frame) for a view's list. *Views behind chips*: a screen with several lists
  shows ONE at a time — `Chips` under the lead cards, the view in the URL (`?view=`, rewritten in place; the default
  leaves the URL), one answer carrying every view so a chip switches without a request (Waivers: Help now · Bye
  coverage · Stashes · All available). The chip row must start within two phone screens (≤ 2 × 812 px at 375 px).
  *Verdict bar* (the trade calculator): once the decision (the dial's row) scrolls off screen, a bar is pinned to the
  top (`position: fixed`, `max-w-6xl` like the page, rounded at the bottom, `shadow-lg`): the package in last names,
  the dial's label (state color + word) and score, "You +3.4"; open on desktop (the four tiles and the verdict), a tap
  opens it on a phone (`aria-expanded`). Not `sticky`: `html, body { overflow-x: hidden }` makes `body` the sticky
  container, so `position: sticky` never sticks on these pages (ListDetail's `wide:sticky` detail included) — use
  fixed, or change the clip to `overflow-x: clip` (a design-system decision, not taken here). *Why? / Lineups*: the
  explanation and the before / after lineups behind two `Expander`s, collapsed: a screen leads with the decision.

## Charts (one kit: `lib/chart.ts` + inline SVG)

Hand-rolled (`linear`, `niceTicks`, `linePath`, `areaPath`; ~1 KB, no library, nothing to load before the first screen),
drawn at the container's measured width, so a chart is sharp at 390 px and at 1300 px, and every color is a token so
light and dark come for free. The rules (the dataviz references):

- **The form follows the job**: a single number is a StatTile, not a chart; a comparison is a Bar; a trend is a line;
  over / under a baseline is a diverging bar; a team × position grid is a heatmap.
- **LineChart** (`points: { week, label?, actual, expected? }[]`): points by week in series 1 (2 px line, a 10 % wash, 8 px
  dots with a 2 px surface ring), expected points in the muted ink, dashed (a model's line, not a score); a legend for
  the two, the last value labelled, hairline solid grid, tap / hover a week to read it, "Show as a table" under it.
  A bye or a missed game breaks the line (unknown is not zero).
- **Heatmap** (`rows`, `cols`, `cell(row, col) → { v, display?, title? }`, `marked["row|col"] = "who"`): one hue, more =
  stronger, each column on its own scale; the number printed in the cell (ink chosen by the fill); your starters'
  cells carry an accent ring and a dot; a scale legend under it.
- **Bar** / **Meter** as above (≤ 8 px thick, square at the baseline, rounded at the data end); **Sparkline** for a
  tile's last games (muted ink, the last point in series 1).
- **Two marks on one track** (Compare · Research, `components/research/CompareChart.svelte`): a blue square, then an
  orange circle (shape as well as colour), the track always holding 0, the values printed beside it; no mark for a
  missing value.
- **Players by week** (Compare · Research, `components/research/CompareTimeline.svelte`): up to four lines in
  `--ll-player-1…4` (checked as a set for colour-blind readers on both surfaces), each with its own shape (circle,
  diamond, triangle, square) that stays his when another player leaves; the group is a dashed line in ink. The names under
  the plot are the legend and hold the picked week's numbers. A missing week breaks the line; the week in play is hollow.
- **Paired bars** (Compare): the first player in series 1 (blue), the second in the diverging warm (orange), a legend
  above, the better number bold. Not team colors: two teams can share a color, or read as good / bad (green vs red).
- **Over / under** (Trends): one diverging bar per player from a middle zero, warm (orange) = running hot, cool (blue) =
  due; the signed number beside it.
- **Dial** (IA-2, `routes/decisions/Dial.svelte`: the trade calculator's "their interest"): a half-circle gauge in four
  equal bands (No deal · Maybe · Likely · Hard to say no) in the state tokens (bad / warn / good) at a 22 % wash, the
  band the needle sits in at full strength; a needle in ink that swings (CSS transition, 450 ms) to the score 0–100 on
  every change, never redrawn; under it the label in words (colored, never color alone), "72 / 100 · by our numbers
  over weeks 4–7", and the second number small: "You · weeks 4–7 +3.4". One dial per screen, for one question (how
  much would the other side want it); a share of a whole stays a Meter, a comparison a Bar.
- **Window control** (IA-2, `routes/decisions/WindowControl.svelte`): which weeks a decision is priced over — This week ·
  Next 4 · Rest of season · Playoffs — four equal cells in one row (a label wraps inside its cell at 375 px; the row
  never scrolls), the picked one in accent, and one line under it that says why those weeks ("Weeks 4–7: the next four
  weeks: far enough to matter, near enough to trust."). In the URL (`?window=`), the default (next 4) left out.

- **Range bar in a table cell** (Rest of season, IA-3): the floor–ceiling span on a 0…list-max track (`bg-sunken`, ≤ 8 px),
  the span in series 1 at 45 %, the projection a 3 px tick in series 1; the numbers printed under it ("150–219"). From
  640 px; a phone reads the range in the expanded row.
- **Tap-to-expand row** (Rest of season, IA-3): a `›` button (32 px, `aria-expanded`) at a row's end opens one full-width
  row under it on `bg-raised`: StatTile-like tiles of the pieces, the facts line, "Why this number" (label in accent, the
  chain sentence bold, one line a piece). The expand row spans exactly the columns showing at this width (a larger
  `colspan` adds phantom columns to a fixed-layout table and squeezes the name). Sortable headers are buttons with
  `aria-sort` and a ▲ / ▼ in accent; the default sort is marked too.
- Never: two y-axes, a number on every point, a 9th color, dashed gridlines, a pie for close values, color as the only
  carrier of a value (each value is printed somewhere: a label, the readout, the table).

## Navigation (Wave I-B, IB-1)

Four tabs by task — what the user came to do, not how we compute it:

| Tab (`tab-<key>`) | Second row (`sub-<route>`) | Paths |
|---|---|---|
| **My Team** (`myteam`) | This week · Season · Team · League | `/` · `/ros` · `/team` · `/league` |
| **Waivers** (`waivers`) | — (one screen; its views are chips inside it) | `/waivers` |
| **Trades** (`trades`) | Partners · Calculator | `/trades` · `/trade-calc` |
| **Players** (`players`) | Trends · Matchups · Receivers · Compare · Players | `/trends` · `/matchups` · `/receivers` · `/compare` · `/players` |

- **Paths never move** (bookmarks, shared links, Wave F's `/record`): only the grouping and the labels change. A tab
  opens its first screen; the second row shows the tab's screens, the one on screen marked (`aria-current="page"`).
- **Phone**: the four tabs are the bottom bar (icon + label, thumb reach); the second row sits under the top bar and
  scrolls inside itself when it does not fit (the page never scrolls sideways). The top row: the league / team picker,
  the magnifier (the search field opens over the row, with Cancel), the overflow menu (⋯). The wordmark shows from
  640 px (on a phone My Team is the way home and the picker needs the width).
- **900 px+**: the tabs sit in the top bar; **1280 px+** the search field is always open (`data-testid="search"`).
- **The search field** (every league screen and the player's page): two letters → `/api/search` → a hit opens the
  research pane (`from: "search"`), Enter picks the first hit.
- **About the numbers** (and the record) is not a tab: the overflow menu's first item (`menu-about`, marked when on
  screen) and a link at the foot of every My Team screen (`foot-about`).
- **The player's page** renders in the same frame (top bar, tabs, search): the tab you came from stays lit, its
  second row is not shown (none of its screens is on screen). "‹ Back" goes where you came from; opened from a link
  (nothing behind it in the app) it says "‹ My week" and goes there.

## Pane (Wave I-B, IB-1)

The research pane is how a player opens from anywhere a name is a means, not the destination: a lineup row, a waiver
candidate, a trade list row, a search hit, a research list. His full page stays one tap away ("Full page").

- **Layout**: from 900 px a panel beside the screen (`25rem`, sticky, the screen narrows and stays usable — another
  name swaps the player in place); on a phone a **sheet** from the bottom (`88dvh` at most, a grab handle, the name +
  × in a sticky head, the screen dimmed behind it; a tap on the dim, ×, Escape or Back closes it). The design
  system's sheet is this one.
- **Contents**: the player card unit (`PlayerCard`, this week's projection), the **actions**, the card's sections in
  the full page's order (`lib/card.ts`: Projection, Value, Availability, Usage, Signals) with the Metrics tiles two to
  a row, his game log. Nothing per-screen inside the pane.
- **Actions by where it was opened from** (`from`): `lineup` → **Compare with my starter** (a bench player: the
  weakest starter he could replace) or **Compare with my best bench option** (a starter: the best bench player who
  fits his slot) → `/compare?a=&b=`; `waiver` → **Evaluate add / drop** → `/waivers?add=<sleeper id>[&drop=]`;
  `trade` → **Add to trade** → `/trade-calc` with him ticked (added to the package when the calculator is open with
  the same partner); always **Full page**. An action whose context is missing is not shown (never a dead button).
- **API** (`lib/pane.svelte.ts`): `openPane(gsis, { from, context })`, `closePane()`, and `paneLink(gsis, opts)` — an
  attachment for a name link (`{@attach paneLink(id, { from: "waiver", context: { add, drop } })}`): a plain tap opens
  the pane, Cmd / Ctrl / middle click still opens the page. `PlayerRow` / `PlayerCard` / `LineupTable` take a `pane`
  prop that does this for their name link.
- **URL and history**: `?pane=<gsis>&from=<from>` on the screen's own path. The first pane is a new history entry
  (Back closes it; the screen does not scroll), a swap replaces it, "Full page" replaces it with the player's page
  (Back from there lands on the screen, not on the pane). The context lives in memory: after a reload only "Full page"
  is offered.
- `html, body` use `overflow-x: clip` (with `hidden` as the fallback): `hidden` on both made `<body>` a scroll box and
  no sticky element (the pane, ListDetail's detail) stuck to the screen.

## Rules (what the references mean for us)

1. **The answer first**: a screen opens with `ScreenHead` and its answer sentence, then the player cards / list, then
   the digging (tables, expanders, "How to read this").
2. **The player card is the unit**: wherever one player is the subject, use `PlayerCard`; in a list, `PlayerRow`. A
   picture, his position and team as badges, one number that matters on this screen, one line of context.
3. **Dense, not cramped**: small uppercase labels over big numbers; hairlines, not boxes in boxes; 56 px rows.
4. **Dark first**: designed on the dark surfaces; the light mode is the same tokens' light values (the system decides).
5. **Team color is an accent, never a fill behind text** (except the team badge, with `onColor`).
6. **No horizontal tables on a phone**: `Table` hides `phone: false` columns under 640 px; otherwise rows or cards. The
   one exception is the Stats table (§ "The Stats table"): a data table a manager reads across, it scrolls sideways
   inside its own box with the name column and the header rows held still — the page itself never does.
7. **No decoration that slows the first screen**: no web fonts, no background images, headshots lazy below the fold.
8. **Same numbers everywhere**: format with `fmt` (`pts`, `signed`, `pct`, `whole`), "—" for unknown.

## The drawer (Wave I-I, II-2)

The fifth review (§ 3, "Use one shared player viewer everywhere") made IB-1's pane **the** player viewer: every player
name on a league screen opens it — Players, Waivers, Receivers, Team and Season rows, trade players, matchup references,
My Week, search hits, and a name inside a sentence (a name inside the drawer swaps the drawer). The screen under it keeps
its search, filters, sort, page, selected rows and scroll. The player's page stays one tap away (**Full player page**).

- **Layout**: from 900 px a panel beside the screen (`25rem`, sticky; the list stays usable and another name swaps the
  player in place); **on a phone a full-height sheet** (the whole screen, the safe areas respected; × / Escape / Back
  close it). The head keeps the player's name and **the active league and its scoring** ("League of Scrubs scoring ·
  week 4"), the **Expand** control (⤢) and ×.
- **Sections** (tabs, the ARIA pattern: arrows, Home / End): **Overview** — the card unit (this week's projection), the
  one-line reason ("8.1 targets → … → 12.7 points this week"), the actions, then the projection's tiles (projection,
  typical range, low- / high-end), where he stands (availability + the news line), his lineup value and his role; the
  week-by-week ledger, the stat line and the schedule behind expanders. **Usage** — the usage tiles. **Game log** — the
  points-by-week chart. **News** — his status, then every news item (sourced, dated, linked out; "League news" when the
  item is not about him). The section chosen sticks while players are swapped; a new open starts where you left it.
- **Expand**: a modal `<dialog>` (focus inside, the page inert behind it) with every section open in two columns —
  Escape or "Back to the panel" collapses it to the drawer (focus back on Expand); × closes both.
- **Actions**: IB-1's by where it was opened from (`lineup` → Compare with my starter / my best bench option, `waiver` →
  **Evaluate add / drop**, `trade` → Add to trade), then **Add to compare** and **Full player page**. Add to compare is a
  pair: the first player waits ("Parker Washington is waiting to be compared…", the screen stays), the second's button
  reads "Compare with Parker Washington" and opens Compare with both (league and team kept).
- **Focus and history**: the drawer takes focus (its title) when a player opens; closing it — ×, Escape, Back — returns
  focus to the name that opened it, without scrolling the screen. The first open is one history entry: **browser Back
  closes the drawer before it leaves the screen**; a swap adds none; Full player page replaces it (Back from the page
  lands on the screen without the drawer). URL: `?pane=<key>&from=<from>` (IB-1's keys). **What the screen writes to
  the URL while the drawer is open stays when it closes** (II-6, Wave I-J: a search typed just before the tap — its
  250 ms debounce lands on the drawer's entry —, a filter or sort changed beside the drawer from 900 px): the Back that
  closes it rewrites the entry it lands on to the screen as it is now, minus `pane` / `from` (`screenUnderDrawer`, the
  router's pop hook), before the screen renders it — still one history entry per screen.
- **API** (`lib/player-drawer.svelte.ts`): nothing to do for a plain `<a href="/player/<key>…">` (the router's link hook
  catches the tap; Cmd / Ctrl / middle click still opens the page; `data-full-page` keeps a link a page link);
  `{@attach playerLink(key, { from, context })}` (or `PlayerRow` / `PlayerCard` / `LineupTable`'s `pane` prop) to give
  the actions their context; `openPlayer(key, opts)` for a row tap; `closePlayer()`; `onPlayerOpen(fn)` (ids only).
  IB-1's `lib/pane.svelte.ts` names keep working and delegate here.
- **Loading**: the card is cached by player + league + team + data version (`/api/status` `updated_at`, five minutes at
  most: injuries and news move during the day); a slower, older answer never replaces a newer pick (a request token);
  his name shows while the card loads.

## The Stats table (Wave I-M, IM-2)

Players · Stats is a full table (Andrew: "a full table of that shown instead of … you have to click into them"):
`components/stats/StatsTable.svelte` + `components/stats/columns.ts`, not the shared `Table` (which never scrolls
sideways). Use it for any screen whose job is reading many numbers across many players.

- **Two views one tap apart** (`Tabs size="sm"` above the table): **Key stats** (the preset's columns) and **Full
  table** (every column the position has and the app has: the answer's `full` list, or derived — every catalogue column
  whose positions include the position and whose `available` is true). `?view=key|full` (a tap writes it); without it,
  the view last picked on this device (`accountPrefs.statsTable()`), else Full table from 900 px and Key stats on a
  phone. Saved views keep `view`, `hide` (groups off) and `off` (columns unticked in the Full table).
- **Groups**: each column's group (the answer's `group`, else `GROUPS` in `columns.ts`, else by its id, else "Other")
  orders the Full table (a position's own stats first: `ORDER` per preset; the catalogue's order inside a group). A
  second header row spans each group (`<colgroup>` + `<th scope="colgroup">`); a group's name never widens its columns
  (clipped, sticky inside its cell, a short form for a one- or two-column group). Group chips above the table hide /
  show a group (✓ / +, `aria-pressed`).
- **Built for width**: a real `<table>`; the name column is a row header (`<th scope="row">`: checkbox, headshot from
  640 px, the name — "J. Jefferson" on a phone by CSS, the link's text and name stay whole —, position and team
  badges), sticky left at **120 px on a phone** and 224 px from 640 px; the header rows sticky on top (the column row
  under the group row); the box scrolls both ways (75 vh), `scroll-padding` keeps a focused cell clear of the sticky
  column and header; numbers right-aligned, tabular figures; the sorted column washed in accent at 7 % with ▲ / ▼ in
  accent and `aria-sort`; group boundaries a strong hairline; rows: hover = raised, a tap highlights the row (series-1
  wash and a 3 px left rule), yours = the accent wash (opaque: a sticky cell must hide what slides under it).
- **Unknown and small**: a dash and a small-sample number (`SMALL`) read greyed (ink-3) with the reason / the sample in
  the cell's title and in a note on a tap (`stats-tip`).
- **Many rows**: up to 100 rows render as they are; past that ("Show all") only the rows near the box's visible part are
  in the page (8 rows of overscan each side), spacer rows keep the height, the column widths are measured once and fixed
  (`table-layout: fixed`: no column jumps while scrolling), and the table states its size (`aria-rowcount`,
  `aria-rowindex`). Why: every sticky name cell is a layer the browser re-places on each scroll frame — 450 of them took
  a frame from 17 ms to 80 ms on the test box (docs/STATUS.md § "IM-2" § Timings).
- **A phone**: "Swipe for more →" over the table's right edge until the first sideways scroll.


## The player card (Wave I-P, IP-4)

Andrew, more than once: "player pictures and real charts", "Madden Ultimate Team / Madden franchise screens — dark,
data-dense panels, player cards". The player page (`/player/<gsis>`) and the drawer's Overview are **the card**. The
"OVR ratings we do not have" above still stands: the card's ratings are **percentiles of numbers he put up**, each with
its sample, and the panel says "Not a projection" in its first line.

**Files**: `components/card/CardHead.svelte` (the head), `RangeBar.svelte` (the projection's range), `Ratings.svelte`,
`WeekChart.svelte` (the chart kit's week chart), `PointsChart.svelte`, `RoleChart.svelte`; `lib/card.ts` (`headRange`,
`nextGame`, `headValue`, `statusTone`: the head reads the card's own numbers, it computes none); `lib/chart.ts`
(`bandPath`, `bands`); the API in `api/league_lab_api/ratings.py`.

- **The head — a card, not a header.** Three zones in one bordered panel (`rounded-xl`, the card shadow): (1) **the
  photo on his team's field** — a gradient of the team's `primary` into a darker step of itself, the `accent` as a glow
  under the picture and as the card's 6 px left edge; no text sits on the team colour (rule 5); the picture is
  `Headshot` at 104 px (84 in the drawer) — when the outside host fails (always, in the sandbox), the silhouette on the
  team field reads as a card without a photo, not a broken image; (2) **who he is** — first name small, LAST NAME in
  `font-black` 30–36 px uppercase, position and team badges, the status chip (Out / IR / Doubtful on `bad-soft`,
  anything else on `warn-soft`, the injury's own word), "Game started", this week's game ("Week 4 at PHI", the
  kickoff, the opponent's rank vs his position) and the header line (depth chart, whose team); (3) **the one number** —
  this week's projection at `text-hero` (48 px; 64 px from 1280 px), "Week 4 projection" over it, "<scoring> points · a
  forecast, not a guarantee" under it, his value in a raised box beside it (browsing: the reference key's value, "WR1 ·
  +140 over a free WR"; with a league: his rank and points per game in its scoring; a tap opens the value's sentence),
  and the **range bar**: low-end to high-end as the track's band (team accent at 34 %), the typical range solid, the
  projection a 3 px ink tick, the three numbers printed under it. Phone and drawer: the photo and the name side by
  side, the number zone under them across the card; from 1280 px the three zones in one row (12 rem · the rest · 27 rem).
- **Ratings** (`GET /api/player/{gsis}/ratings`): one row per rating — the label (wraps, never truncated), an 8 px bar
  on a sunken track, the 0–99 number in `font-extrabold`, the raw value (`ink-3`, tabular). Tier colour on the number
  and the bar: 80+ `good`, 60–79 `series-1`, 40–59 `ink-3`, under 40 `warn` (never `bad`: a low percentile is a
  description, not an alarm); the number is always printed, so colour never carries it alone. A row is a button: a tap
  opens "12th of 71 receivers · 20+ targets", the catalogue's definition and the percentile in words. Under a sample:
  a dash and the reason on the row; a player outside the ranked group altogether gets one line for the panel (the same
  reason for every row) and every raw number still shown. The overall: a 56 px square in its tier colour, "average of
  8" under it ("no average yet" under three ratings). "What these are" holds the rule. K and DEF: no panel.
- **WeekChart** (`components/card/WeekChart.svelte`): one categorical week axis (`bands`), bars (rounded data end, 6–28
  px wide), a band (`bandPath`, 16 % fill) and lines (2 px; a point with no bar under it is hollow: a week he did not
  play or this week, not played yet). The plot is a `role="slider"` (focusable; ← → Home End move the week;
  `aria-valuetext` is the week's sentence); a tap or hover picks the week; **the line under the chart** says the
  picked week's numbers (the last played week by default, so it is never empty); "Show the numbers" is the table.
  The y axis reaches at least `floor` (10 points, 50 % share) and always the largest value.
- **Points against the projection**: his points (series 1 bars) against the projection made before each game (an
  `ink-2` line) and its low-end to high-end range (an `ink-3` band); the answer above it in counts ("Above his
  projection in 1 of 2 games, inside its range in 2 of 2") — a description, never a verdict; the notes under it say
  which weeks are the board shown before kickoff and which were rebuilt after kickoff (2026 weeks 1–3). A kicker, a
  defense, or a scoring whose past boards are not kept: "Points by week", the bars alone.
- **His role by week**: target share (series 1), carry share (the RB hue), snap share (the warm hue), toggled with pill
  buttons (`aria-pressed`); the default set by position (RB: all three; QB: carry and snap; WR / TE: target and snap); a
  series with no numbers for him is not offered.
- **Expected against actual**: the existing `GameLog` (`LineChart`), unchanged.
- **The page**: the head; then the ratings (5 / 12, 4 / 12 from 1280 px) beside the points chart (the rest); then the
  sections as CSS columns (two from 900 px, three from 1280 px; `break-inside: avoid`): Projection (with "Why this
  number"), Availability (with the news line), the role chart, the game log, then Role, Value, Usage, Signals, Schedule
  — every section `lib/card.ts` builds, open (the e2e read them all). The section tiles two to a row in a column. Phone:
  one column in that order.
- **The drawer**: Overview = the head (compact), the one-line reason, the actions, the ratings, the points chart, then
  the sections as before; Usage / Game log / News tabs unchanged.

## The trade screens (the December 2026 redesign)

One screen, one question: **what does this deal do to both starting lineups?** The editor (left, 5 of 12 columns from
1024 px; first on a phone) is `Card "Your trade"`: the partner select, "You give" / "You get" as chips (position tag,
name, team, ×) with "+ Add player", the fit line from the answer (✓ "Both rosters fit. No drops needed." or the cuts
and locks in amber), "Changes here never update Sleeper." The result (right, 7 columns) is one live region
(`aria-live="polite"`, a held minimum height, so the editor never moves when the answer lands — measured 0 px): the
placeholder names the missing side; then "PROJECTED STARTER POINTS · WEEKS N–M", the verdict, the four tiles (you /
them × this week / the window, signed, before → after under each), the dial, the best claim beside the trade's margin
over it, the basis and the "kept apart" lines, the recommendation, provenance. The evidence sits behind three
disclosures (`Expander` with a caption): **Who changes slots?** (the package, questions 1–2 of the five, both lineups),
**Depth, risk and market value** (questions 3–5, the roster-only explanation), **How this was calculated** (the
market, dynasty and rest-of-season bars, ranks, roster size, the week-by-week table; the caption names the model
version and the data's publish date), then "How to read this".

**The roster picker** (`routes/decisions/RosterPicker.svelte`): a modal `<dialog>` per side — the full screen on a
phone, a 30 rem panel on the right from 1024 px — with "Search this roster", position chips, the role and this
week's projection per row, multi-select; **Cancel discards, "Add N players" commits** (one URL change, so one
evaluation), Escape cancels, focus returns to the button that opened it. The checkboxes keep the old test ids
(`give-option` / `get-option` + `data-id`); e2e drives them through `pickPlayers()` in `e2e/fixtures.ts`.

**The deadline**: the team hub and the trade card carry the league's `rules` (`trade_deadline`, `league_type`,
`platform`; `api decisions.league_rules`). `lib/decisions.tradeDeadline()` compares it with the week in play (an
answer recorded before the rules were sent still says it in `card.legal.notes`, read as the fallback; MFL's deadline
is not read, so never "passed" there). Passed: the amber notice "Trade deadline passed in Week N. You can still test a
deal here." with "SIMULATION ONLY" on both trade routes (Partners: "…explore team fit."), the Try buttons read "Test
…", and the recommendation carries "Simulation only: the deadline has passed…" under it. The verdict bar (IB-2) now
appears only once the result has scrolled up past the top of the screen (a scroll listener, not an observer: a jump
from below the screen to above it crosses no threshold), so on a phone it never covers the top bar before the result
has been seen.

## My Week, Waivers and League (the redesign's second slice)

**My Week** (PDF p. 3; `routes/MyWeek.svelte`): the context line names the week and the league; the title is the team
in the display face; the record line under it. The matchup is one panel (`matchup`, one per game of a double header):
your total on the left ("Best lineup projection" before kickoff, "So far + still to play" during, "Final score"
after), the chance in the middle as the headline with a bar at its percent (the answer's `win.percent`), the sentence
and its basis under the bar, the opponent's name and total on the right; without both totals the three lines as they
were. The decisions are one card (`week-actions`) titled by their count ("Three changes to review"; none: "Your lineup
is set") with the provider's name on the right where its lineup is known; a `change` is the amber-tinted card with the
kind as a capitals pill, a close call or a review line a row under a rule. "Recommended lineup" carries its total in
the header ("116.6 pts"; the table's foot no longer repeats it) and the slot in its player's position colour
(`LineupTable`: `--ll-pos-*`; an empty slot muted). Nothing new is computed: the numbers are the answer's.

**Waivers** (PDF p. 4; `routes/decisions/ClaimCard.svelte`): a full card opens with the rank as the context line
("01 / CLAIM"; the focused claim: "The claim you asked about"), the player (name, position tag, team, "projects N"),
then **two tiles**: the lead number as before (`claim-gain`: this week's starter gain when the API sends a lead, else
the window's) and the other horizon beside it (`claim-gain-2`: "weeks N–M in total" under a this-week lead; "this
week" beside a window's gain when it differs), each "starter pts". Under them, before any claim is made, **who loses a
start and who leaves the roster** (p. 4's note): "Starts over" from `move.displaced` (his projection → the add's), or
"Starts in: an empty slot"; "Suggested drop" from `move.drop` (or "none: an open roster spot"). A rule, then the
sentence (`claim-lead`, the cumulative total), the reason, the cost, the news, the keep-alternative notice. A list row
(`compact`, the views) keeps the old shape. The three strongest moves are two across from 1024 px, three from 1440.

**League** (PDF p. 7; `routes/League.svelte`): **standings are the default**; the rest sits in labelled views, one at
a time, on `?view=` (rewritten in place, as Waivers' views): Standings · Power rankings · Matchups · Season insights
(luck, the bench's hindsight, the weekly scoring rank) · Activity (the latest moves) · Draft. The head keeps the luck
sentence as the answer and adds "N teams · the scoring"; "Share rankings ›" sits in the aside (the link opens the
power view, which is what the share line promises). Beside the standings, **Your season**: the standing, the points
rank (counted from the standings' points for) and the schedule luck (amber below zero, green above; "7 wins vs. 7.7
expected from all-play"), and, once the week's odds are in, **Week N / Projected points** for your game with "Review
lineup ›". The outlook (power rankings + the rest of the season) is asked only when its view is open, so the other
views' odds no longer wait for it. The e2e specs that read a view open it (`?view=` or the `league-views-*` tab).

## The public home, Stats and Draft (the redesign's third slice)

**The public home** (PDF p. 9; `routes/Home.svelte`): the context line is the site's mark and name with the week
("isuckatfantasy / Week 15", the week from whichever board answers first; the scoring until one does); the title is
the question anyone can answer — "Who should you start this week?" — in the display face; one sentence (our own
projections, priced in Half PPR; compare here, or open your league); "Open your league" (solid) beside "Browse
players"; the providers and "Explore without creating an account" and the beta line as fine print under the actions
from 1024 px and **after the list on a phone**, so the list follows the actions (the fine print sits after the list in
the document; from 1024 px the list spans both rows of the right column). "Top projections" has the week and scoring
as its context line, the position tabs, column labels from 640 px ("Player · range" / "Projected"), the number in
`text-2xl` with "pts" and "All rankings ›" in the note. "Explore this week" says what to do: Compare players, Check
matchups, Test a trade, Research a player, Price a DFS slate (five cards: two across, three from 640 px, five from
1024). The matchups, the record and the blog are unchanged below.

**Stats** (PDF p. 5; `routes/Players.svelte`): the context line names the area and the league ("Research / League of
Scrubs"); the title is "Player stats"; from 640 px a second context line carries the season, the scoring, the window
and the player count (a phone's first screen is the answer and the table, as IX-3 round 2 measured). **One labelled
menu** ("View": a native `<select>`, `stats-table-view`) holds the position's named views, By week and the Full
table, in place of the row of tabs; a pick writes `view=` as before and the per-position memory is unchanged. "Export
CSV" is the link's word. The **comparison bar** (`stats-compare`, shown once a player is ticked) leads with the count
and the names, "Clear" and the solid "Compare players ›" at its end, the side-by-side table under it. The specs that
drove the tabs select the option (`selectOption`, `toHaveValue`).

**Draft** (PDF p. 6; `routes/Draft.svelte`, `components/draft/DraftRows.svelte`): the title is "{league}: draft
intelligence"; the tiles are Historical drafts · Total picks · Returning managers · Scoring. The early-round mix and
the first-QB / first-TE timing are **one row per manager across both charts** (`DraftRows`: the name, the stacked
bar of counts, the round axis with one dot per draft, QB above TE, a hollow mark in the "—" column for a draft with
no pick at the position, a stacked round's count on its top dot); you are first and picked by default; **a row is a
button** whose pick reads that manager's exact counts, years and rounds into the profile card beside the chart
("Your draft profile" / "Manager 5's draft profile": the style chip, the tendency, "You took 6 running backs in 15
early picks" with your share against the league's as two bars, First QB / First TE by year, **Repeat picks** with the
exact count "×2"). Under 1024 px a switch shows one chart at a time (`draft-chart`: Position mix · QB and TE timing);
both stay in the document. The league's share line sits under the chart; "Who to watch" is the API's takeaways; the
league's donut, the manager profiles (a name picks the profile too) and "How to use this" follow. `MixBars` and
`TimingDots` are deleted (DraftRows replaces both). Nothing new is counted: every figure is the answer's.

## Setup and the phone's context control (the redesign's sixth slice)

**League setup** (`routes/Leagues.svelte`): the head is the back link, the context line "isuckatfantasy / Setup"
with the mark, the title "Open your league" and the one introduction. The step strip (`setup-steps`) is small
spaced caps: the current step a solid green pill (`aria-current="step"`), the done steps a green tick, the rest
muted. The platform choice is four cards (selected: accent border on the soft green; the rest: strong border, page
background). Each flow keeps its one field; its Find button is the primary control (`username-go`, `mfl-go`,
`espn-go`; Yahoo's link lookup is secondary next to the primary Connect). A lookup that failed because the platform
did not answer, was busy or could not be reached gets a **Try again** (`setup-retry`) under the fix line; a wrong
name, link or id keeps the fix line alone. Once a league is found, the card says the format, then — before the
team choice — one amber line (`card-estimate-note`) when the scoring is custom and part of it is estimated or not
priced ("Custom MFL scoring: 4 pieces of it are estimated in the projections. The read-back under the teams says
which."); the full read-back (`scoring-status`, collapsed) stays under the teams as before. The team options are
44-px rows with the strong border; the pre-selected one (a team link, a saved pick) carries the accent border, the
soft green, bold and a 2-px ring. The no-match card for an MFL name search is a raised card. Nothing else moved:
the saved leagues, the "Not you?" link, the guest strip, the private-league box, the four flows and their ids.

**The context control** (`components/Picker.svelte`): from 768 px the league and team selects sit in the bar as they
always have. Under 768 px they are one button (`context-open`: the league bold, " · " the team, a caret;
`aria-haspopup="dialog"`, `aria-expanded`) and a sheet under the bar (`context-sheet`, positioned by the bar's own
relative row, like the search results) with the two labelled selects. A team pick, a tap outside or Escape closes
it. The selects keep their ids and test ids in both layouts, so a spec opens the control first when it is visible
(`openContext` in `e2e/fixtures.spec.ts`). The wordmark now shows on phones (the mark; the name from 1280 px), so
the phone bar is mark · context control · search · menu, the brief's p. 2. The `md:hidden` is on a wrapper: the
`.ll-control` rule is unlayered and would beat the utility on the button itself.

## About, the blog, Account and Watchlist (the redesign's fifth slice)

**About** (`routes/About.svelte`): the context line "About / {league}"; under the model sentence one line says the
model's version and date, what it was graded on and this season's window (`about-meta`, every piece from
`GET /api/about`; a piece the answer lacks is left out). Then, first, **How the model is doing** as one compact table
(`grades-table`: position, order, average miss, inside the range, weeks; each cell this season then the backtest;
the rows keep `grade-card` and the cells `grade-order` / `grade-miss` / `grade-range`), its key, and **What is
graded, and what is not** (`#checked`: the six position cards, the windows, the useful-decision grade, "Not graded
yet"). The training windows, what it predicts, the ranges, what it does not know and what was tried follow under
"How the projections are made", then what it leans on, **What changed and when** (`#versions`) and the Sleeper
comparison (`#record`). The deep links from the home's Beta line and the cards' provenance keep their ids. The
limitations are plain lists, readable at 320 px; the grades table scrolls inside itself on a narrow phone.

**Blog** (`routes/Blog.svelte`): the list's head is the context line "isuckatfantasy / Blog", the title and the one
introduction; each item is dateline (date · read time, `blog-item-date`), headline, the excerpt clamped to two lines
on a phone and three from 640 px (`blog-item-summary`), the topic tags wrapping under it (`blog-item-tags`) and the
cover thumbnail. The sidebar no longer repeats the introduction: **Follow** (the RSS feed, `blog-rss`) and **The
tools**. **An article**: the back link and the context line on one row, the title in the display face, the dateline
on its own line (`post-meta`: by whom, when, how long), then the actions; the body keeps its 44 rem measure, the
player links open the drawer, the tags are a list (`post-tags`). Opening a player and closing the drawer now leaves
the reading position where it was: the post was read again on every URL change (a plain prop reads straight
through to the route, so `?pane=` reran the effect, the skeleton collapsed the page and the browser dropped the
scroll to the top); the effect now reads the post only when the slug or a retry changes.

**Account** (`routes/Account.svelte`): the back link, the context line "isuckatfantasy / Account" with the mark, the
title. Signed out with passkeys on, two cards: **Already have an account?** with the one solid action, "Sign in with
a passkey" (`account-returning`), and **New here?** with "Create an account with a passkey" as an outlined control
and the passkey sentence (`account-create`); under them **Comes with you / Stays on this device** (`account-sync`:
the leagues and teams, the default league, the saved Stats views, the watchlist and a Yahoo or ESPN connection come
with the account; the league and team open, the platform last picked, the Stats table layout and the Compare list
stay in the browser; leagues picked without an account stay until saved). The email form follows as "Or use your
email"; nothing is required. The device guidance (passkeys elsewhere, a browser without them), the cancelled-sheet
message ("Nothing changed: the passkey sheet was closed or timed out.") and the error line are as they were. The back
link honours `?back=` when it is an in-app path (the watchlist sends it), else My Week or the setup.

**Watchlist** (`routes/Watchlist.svelte`): the context line "Watchlist / {league}". Signed out, the answer line stays
and a **Why sign in** card says why there is nowhere else to keep it, with one solid CTA, "Sign in with a passkey"
(or "Sign in" where the server has no passkeys), that goes to `/account?back=/watchlist…` (`watchlist-why`,
`watchlist-signin-cta`). Signed in, each row leads with the position, the NFL team and the **status** (coral tag for
Out, IR, Doubtful or Suspended; amber for a doubt; plain for none), then the name, then this week's points and where
he is in the league (free agent in green, yours in ink). Empty (`watchlist-empty-card`) and failed (`watchlist-failed`
with Try again, `watchlist-retry`) are cards of their own, apart from signed out. The brief's "changed status" and
"next kickoff" wait on the answer: `GET /api/account/watchlist` sends today's status and no kickoff.

**Left out**: DFS, dropped from the redesign at Andrew's word (2026-12-16); the setup screen's restyle and the phone's
one-control league + team picker.

## Dynasty, Rookies and DFS (the redesign's fourth slice)

**Dynasty** (`routes/Dynasty.svelte`): the context line "Research / Dynasty"; under the answer a second context line
names the format, the source and its date ("one quarterback · DynastyProcess · 11 Dec 2026", `dynasty-meta`). Player
values, roster totals and pick prices are **three views** on `?view=` (`dynasty-views`: Player values · Roster
totals, where the league has rosters · Pick prices), one at a time, "How to read this" beside whichever is open. The
flavour and position chips stay on the player values; "Show all" and the pick list are unchanged. Market values and
weekly points never share a view. (The brief's "mark the view as market research in redraft" waits on the answer
saying the league's type; `/api/dynasty` does not today.)

**Rookies** (`routes/Rookies.svelte`): the context line names the class, the stage, the source and its date
(`rookies-meta`); the Who chips are Everyone · **Available** · **My rookies** (with a team) as quick filters; the
empty states say which filter emptied the list ("None of this class is on your roster." / "Every rookie here is on a
roster.", `rookies-empty`). The board, the spread and the methodology are unchanged.

**DFS** (`routes/Dfs.svelte`): the context line "DFS / DraftKings / Week 15"; without a slate the salary file is an
**explicit optional step** ("Optional step · Add the contest's salary file", `dfs-file-step`) above the file box, and
the projections stand on their own beside it. Nothing about the file, its validation or the value tables changed.

**Every research screen's context line** uses the slash form of the mockups ("Research / Rankings", "Research /
Compare", "Research / Draft intelligence"). Compare keeps its layout: the brief's kickoff beside the edge waits on
`/api/compare` carrying a kickoff time, which it does not today.

## The player card's Overview, revision 2 (ISAF player profiles, 2026-12-20; docs/PLAYER_CARD.md)

Supersedes the IP-4 head (`CardHead.svelte`, deleted) and DY-8b's "Watch film" under the lead (`WatchFilm.svelte`,
deleted). **One shared top** (`components/card/OverviewTop.svelte`) in the drawer's Overview and on the full page, in
this order: **identity** (`PlayerTop`: headshot on the team colour, the name wrapping, "WR · JAX · at HOU · Sun 1:00 PM
ET" or the game's state, the injury chip by the name; league · scoring · week once on the full page — the drawer's
sticky head already says it) → **film** (`FilmLead`: the paused youtube-nocookie embed, 16:9, ≥ 200 px, its place kept
while it loads, nothing at all without film; ONE credit line under it — the creator linked to the channel · "W11 · NYG ·
YouTube ↗"; no routine "not yet confirmed" line, `FilmPlayer quiet`) → **the decision** (`Decision`: "ISAF pick" with the
submitted slot apart on the right, "Sleeper · Bench"; the headline; one reason; projected · middle 50 % (a tap explains
it, p25–p75) · season PPG, or "Pregame proj." and season PPG once locked; ONE solid-green action; locked: the latest
sourced game update instead) → **the evidence** (`UsageEvidence`: "Usage per game" · "Through Week N", an aligned table
Earlier N / Wks a–b, right-aligned tabular numbers, the one flagged value in the accent, one takeaway, "See targets by
game ›" to Usage) → **follow-ups** (`FollowUps`, `<details>` rows with a green +: the action's lineup changes, the
replacement chain labelled "Hypothetical · projections only", the same-slot comparison (one more decimal when rounding
would hide the margin), "Matchup · Houston", "Dynasty · WR18" in dynasty leagues only, "Player details" (bio, depth
chart)). Helpers in `lib/player-top.ts` format only.

- **Fallbacks**: no `decision` → the roster words reworded ("ISAF's projected lineup has him at WR2 this week …"),
  a neutral "Week 15 outlook" headline, "Lineup unavailable", no action — never "Starts for you"; no `forecast` → the
  card's projection, Projection tiles' range and Value tile's points per game; no `evidence` → no block; no league
  (reference scoring) → "<scoring> · reference", the Role headline, no ownership.
- **Drawer**: the top, then Availability with the news line, the actions (compare / watch / full page), then the
  remaining sections (Role moves to the Usage tab when the evidence leads; the Value section's lineup sentence leaves
  when a decision is present; the projection's "Next: … ranks #N of 32" line leaves everywhere — it is the Matchup
  follow-up). Tabs Overview · Film · Usage · Game log · News unchanged; the expanded view's top has no film (its Film
  section has the one frame).
- **Full page**: identity across; from 1024 px the film (7/12) beside the decision, evidence and follow-ups (5/12);
  then ratings + points, **Usage** full width (role chart, the Usage and Role sections, splits), the **game log** full
  width, the **Film** catalogue (`PlayerFilm player={false}`: games, sources, chapters, box score — it drives the one
  frame at the top; "Go to the player ↑"), then the remaining sections as columns. The why sentence is gone ("How we
  calculated this" stays).
