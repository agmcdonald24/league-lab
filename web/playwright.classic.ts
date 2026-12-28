// UX-1: the redesign is the default since 2026-12-28. The specs written for the classic screens keep testing those (they
// stay reachable by `?ui=classic` until UX-1c deletes them), so every config starts its browsers on the classic design;
// the `isaf-next-*` specs choose the new one themselves.
export const classicState = (baseURL: string) => ({
  cookies: [],
  origins: [{ origin: new URL(baseURL).origin, localStorage: [{ name: "ll.ui2", value: "classic" }] }],
});
