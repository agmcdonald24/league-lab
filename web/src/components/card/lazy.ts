// IP-4: one import() promise for the card's panels (panels.ts), shared by the player page and the drawer.
let loaded: Promise<typeof import("./panels")> | null = null;
export const panels = () => (loaded ??= import("./panels"));
// the backfield split (running backs only): its own chunk, asked for when a back's Usage shows
let split: Promise<typeof import("./BackfieldSplit.svelte")> | null = null;
export const backfieldSplit = () => (split ??= import("./BackfieldSplit.svelte"));
