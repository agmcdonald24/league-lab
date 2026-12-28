// UX-1 (docs/UX_OVERHAUL.md): the redesign's rollback flag. `?ui=next` turns the new shell and screens on for this
// browser, `?ui=classic` turns them off; the choice is remembered and the parameter leaves the address at once, so a
// shared link never carries it. NEXT_BY_DEFAULT is the rollout switch: true = everyone who has not chosen gets the
// redesign, false = nobody does (the rollback). Classic files are never edited in a way that changes the classic screens.
// main.ts imports this before the app, so the router reads an address that is already clean.
export const NEXT_BY_DEFAULT = true;
const KEY = "ll.ui2"; // "ll.ui" held the choices made before the redesign became the default (2026-12-28): not read any more
type Ui = "next" | "classic";
const isUi = (v: string | null): v is Ui => v === "next" || v === "classic";

function read(): boolean {
  if (typeof location === "undefined") return NEXT_BY_DEFAULT;
  let saved: string | null = null;
  try {
    saved = localStorage.getItem(KEY);
  } catch {
    // no storage: the address alone decides, for this visit
  }
  // eslint-disable-next-line svelte/prefer-svelte-reactivity -- read once at start
  const q = new URLSearchParams(location.search);
  const asked = q.get("ui");
  if (isUi(asked)) {
    saved = asked;
    try {
      localStorage.setItem(KEY, asked);
    } catch {
      // as above
    }
  }
  if (q.has("ui")) {
    q.delete("ui");
    const s = q.toString();
    history.replaceState(history.state, "", location.pathname + (s ? `?${s}` : "") + location.hash);
  }
  return isUi(saved) ? saved === "next" : NEXT_BY_DEFAULT;
}

export const ui = $state<{ next: boolean }>({ next: read() });

function paint(): void {
  if (typeof document === "undefined") return;
  if (ui.next) document.documentElement.dataset.ui = "next";
  else delete document.documentElement.dataset.ui;
}
paint();

export function setUi(v: Ui): void {
  try {
    localStorage.setItem(KEY, v);
  } catch {
    // no storage: this visit only
  }
  ui.next = v === "next";
  paint();
}
