// UX-1: what a screen's context line still has to say under the redesign's bar. The bar names the destination and lights
// the screen, so "Research / Trends" says nothing twice; what is left of a line ("week 16", "2026 · 14 weeks played") stays.
const NAMED = /^(research|trades?|league|waivers|about|dfs|recap|my season|compare|matchups|rankings|trends|rookies|dynasty|prospects|draft intelligence|film room|team film|watchlist|receivers|calculator)$/i;
export function placeLine(eyebrow: string | null | undefined): string | null {
  const left = (eyebrow ?? "")
    .split(/\s[/·]\s/)
    .map((s) => s.trim())
    .filter((s) => s && !NAMED.test(s));
  return left.length ? left.join(" · ") : null;
}
