// Where the keyboard's focus goes when the app moves the reader (never a scroll: the router owns that).

/** Smooth only when the reader has not asked for less motion (a JS `behavior` ignores the stylesheet's rule). */
export function scrollBehavior(): ScrollBehavior {
  return typeof matchMedia === "function" && matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth";
}

function take(el: HTMLElement | null): boolean {
  if (!el) return false;
  if (!el.hasAttribute("tabindex")) el.setAttribute("tabindex", "-1");
  el.focus({ preventScroll: true });
  return document.activeElement === el;
}

/** "Skip to content": the screen's <main>, on screen. */
export function focusMain(): void {
  const main = document.querySelector<HTMLElement>("main");
  if (take(main)) main!.scrollIntoView({ block: "start" });
}

/** After a change of screen: focus on its heading, but only when the focus was lost with the old screen (it fell to
 *  <body>). A tab of the bar or a filter chip that is still on screen keeps it. A lazy screen is waited for (3 s).
 *  Returns the cancel (the next change of screen). */
export function focusNewScreen(): () => void {
  let tries = 0;
  const timer = setInterval(() => {
    const at = document.activeElement;
    if ((at && at !== document.body) || ++tries > 60) return clearInterval(timer);
    if (take(document.querySelector<HTMLElement>("main h1"))) clearInterval(timer);
  }, 50);
  return () => clearInterval(timer);
}
