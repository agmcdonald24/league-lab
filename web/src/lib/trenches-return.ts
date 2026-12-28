// ---- TR-1: an entry link into In the Trenches remembers the control that was tapped and where the page stood; the Back
// that lands on that same URL puts both back. Matchups is one path, so the router (which restores scroll between
// pages) leaves this to us; a control inside a closed disclosure or a drawer that is still loading is waited for.
import { panelReturned } from "./next/events";
interface Entry {
  href: string;
  y: number;
  id: string;
}
// one per link taken: Back can cross several (board → trenches → a player card → trenches again)
const stack: Entry[] = [];
const here = () => location.pathname + location.search;

export function rememberEntry(id: string): void {
  stack.push({ href: here(), y: window.scrollY, id });
  if (stack.length > 20) stack.shift();
}

function restore(e: Entry): void {
  const started = Date.now();
  const look = () => {
    if (here() !== e.href) return; // moved on meanwhile
    const el = document.querySelector<HTMLElement>(`[data-trenches-entry="${CSS.escape(e.id)}"]`);
    if (!el || el.closest("[hidden]")) {
      if (Date.now() - started < 4000) setTimeout(look, 50);
      return;
    }
    for (let d = el.closest("details"); d; d = d.parentElement?.closest("details") ?? null) d.open = true;
    window.scrollTo(0, e.y);
    // after the drawer (which takes focus on its title when it reopens)
    requestAnimationFrame(() =>
      requestAnimationFrame(() => {
        el.focus({ preventScroll: true });
        const panel = el.dataset.panel; // ---- UX-1: the redesign's links name their panel; the classic ones do not
        if (panel === "trenches" || panel === "coverage") panelReturned(panel);
        const r = el.getBoundingClientRect();
        if (r.top < 0 || r.bottom > window.innerHeight) el.scrollIntoView({ block: "center" });
      }),
    );
  };
  requestAnimationFrame(look);
}

if (typeof window !== "undefined") {
  window.addEventListener("popstate", () => {
    const i = stack.map((e) => e.href).lastIndexOf(here());
    if (i < 0) return;
    const [e] = stack.splice(i);
    restore(e);
  });
}
