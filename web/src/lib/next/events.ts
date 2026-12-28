// UX-1: the redesign's counts. A page view of /matchups cannot tell two panels apart, so opening one, its first report,
// a flip, a what-if and the way back are events. Kinds and milliseconds only: never a name, a league or what was typed
// (lib/analytics.ts adds the screen's own context, as for every event).
import { track } from "../analytics";

export type Panel = "trenches" | "coverage";
export type PanelSource = "nav" | "tab" | "roster" | "preview" | "card" | "search" | "mine" | "link" | "other";
let from: { panel: Panel; source: PanelSource; at: number } | null = null;

/** A link to a panel was taken: where from. The panel reads it once it is on screen. */
export function entering(panel: Panel, source: PanelSource): void {
  from = { panel, source, at: performance.now() };
}
/** The panel is on screen; returns the call for its first complete report. */
export function panelOpened(panel: Panel): () => void {
  const mine = from?.panel === panel ? from : null;
  from = null;
  const at = mine?.at ?? performance.now();
  track("panel_open", { panel, entry: mine?.source ?? "other", ui: "next" });
  let done = false;
  return () => {
    if (done) return;
    done = true;
    track("panel_report", { panel, ms: Math.round(performance.now() - at), ui: "next" });
  };
}
export const panelFlipped = (panel: Panel) => track("panel_flip", { panel, ui: "next" });
export const panelScenario = (panel: Panel, on: boolean) => track("panel_scenario", { panel, on: on ? 1 : 0, ui: "next" });
export const panelReturned = (panel: Panel) => track("panel_return", { panel, ui: "next" });
