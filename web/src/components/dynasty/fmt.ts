// The Dynasty screen's number words (docs/DYNASTY.md § 9): a range stays a range, an unpriced asset is said, never 0.
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

export const fmt = (v: number | null | undefined): string => (v == null ? "—" : v.toLocaleString());

/** "4,172–17,324", or the one number when both ends agree; "Unpriced" when there is no price at all. */
export function range(lo: number | null | undefined, hi: number | null | undefined, none = "Unpriced"): string {
  if (lo == null || hi == null) return none;
  return lo === hi ? fmt(lo) : `${fmt(lo)}–${fmt(hi)}`;
}

export const rankWords = (r: { min: number | null; max: number | null } | null | undefined): string | null =>
  !r || r.min == null || r.max == null ? null : r.min === r.max ? String(r.min) : `${r.min}–${r.max}`;

export const pct = (share: number | null | undefined): string => (share == null ? "—" : `${Math.round(share * 100)}%`);

export const signed = (v: number | null | undefined): string => (v == null ? "—" : `${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v).toLocaleString()}`);

/** "2026-12-11" → "11 Dec 2026" (the API's own date words, for a date it sends as ISO). */
export function dateWords(iso: string | null | undefined): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso ?? "");
  return m ? `${Number(m[3])} ${MONTHS[Number(m[2]) - 1]} ${m[1]}` : "date unknown";
}

export const FORMAT_LABEL: Record<string, string> = { "1qb": "One QB", sf: "Superflex" };
