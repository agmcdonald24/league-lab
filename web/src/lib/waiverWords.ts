// ISAF brief C2 / C3 (Waivers): the claims' window said as what it is — a fixed run of NFL weeks from the decision week
// (src/league_lab/waivers.py HORIZON = 4: the decision week and the next three), never the league's final — and the
// intro above the top claims in those words. Labels only: every number comes from GET /api/waivers as sent.
import type { WaiverCard } from "./api";
import { horizonOf } from "./feed";

/** "next 4 NFL weeks (15–18)" / "week 15" — the claims' window (`week` = the decision week, `last` = horizon_last_week). */
export function windowLabel(week: number, last: number): string {
  if (!(last > week)) return `week ${week}`;
  return `next ${last - week + 1} NFL weeks (${week}–${last})`;
}

/** The same, capitalised for a tile or a heading: "Next 4 NFL weeks (15–18)". */
export function windowTitle(week: number, last: number): string {
  const w = windowLabel(week, last);
  return w.charAt(0).toUpperCase() + w.slice(1);
}

/** A card's kicker without its number (the gain is in the card's tiles once): "Helps this week", "Covers a bye in week 7". */
export function kickerOf(c: WaiverCard, week: number): { key: string; label: string } {
  const h = horizonOf(c, week);
  const label = h.key === "now" ? "Helps this week" : h.label;
  return { key: h.key, label: c.guide ? `${label}: a rough guide` : label };
}

/** The intro above the top claims (lib/feed.ts topIntro's rule, the window said as NFL weeks, not the league's final). */
export function claimsIntro(cards: WaiverCard[], week: number, last: number): string {
  if (!cards.length) return "";
  const kd = cards.filter((c) => !!c.guide).length; // kickers and defenses are judged on this week, after
  if (kd === cards.length)
    return kd > 1 ? "This week's kicker and defense claims below: each counts this week only, a rough guide." : "This week's kicker or defense claim below: it counts this week only, a rough guide.";
  cards = cards.filter((c) => !c.guide);
  const hs = cards.map((c) => horizonOf(c, week));
  const n = cards.length;
  const head = n === 1 ? "The strongest claim" : `The ${n === 2 ? "two" : "three"} strongest claims`;
  const now = hs.filter((h) => h.key === "now").length;
  const bye = hs.filter((h) => h.key === "bye");
  const later = hs.filter((h) => h.key === "later");
  const stash = hs.filter((h) => h.key === "stash").length;
  const parts: string[] = [];
  if (now) parts.push(now === n ? (n === 1 ? "it helps this week" : "each helps this week") : `${now} help${now === 1 ? "s" : ""} this week`);
  if (bye.length) {
    const weeks = [...new Set(bye.map((h) => h.week))];
    parts.push(`${bye.length} cover${bye.length === 1 ? "s" : ""} a bye (week${weeks.length === 1 ? "" : "s"} ${weeks.join(", ")})`);
  }
  if (later.length) parts.push(`${later.length} help${later.length === 1 ? "s" : ""} later in the window`);
  if (stash) parts.push(`${stash} ${stash === 1 ? "is an upside stash" : "are upside stashes"}`);
  const tail = !kd ? "" : kd === 1 ? " After them, a kicker or defense for this week only: a rough guide." : " After them, kickers and defenses for this week only: a rough guide.";
  return `${head} below: ${parts.join(", ")}. Each card's total is its gain over ${last > week ? "the " : ""}${windowLabel(week, last)}.${tail}`;
}
