// MX-3: tell a section once that it is on screen (or about to be), so its own request waits until then and the first
// paint of the screen above it is not slowed. Without IntersectionObserver the section counts as seen at once.
export function whenSeen(done: () => void, margin = "400px"): (el: Element) => () => void {
  return (el) => {
    if (typeof IntersectionObserver === "undefined") {
      done();
      return () => {};
    }
    const io = new IntersectionObserver(
      (entries) => {
        if (!entries.some((e) => e.isIntersecting)) return;
        io.disconnect();
        done();
      },
      { rootMargin: margin },
    );
    io.observe(el);
    return () => io.disconnect();
  };
}
