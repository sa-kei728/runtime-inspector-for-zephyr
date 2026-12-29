const GAP = 8; // px between the edge of the window and the menu

/**
 * Tell the style sheet how much of the header leaves the window while the page scrolls, and how much stays. On a narrow
 * screen, the menu has a line of its own, and only this line stays. Its height depends on the language and the fonts.
 */
export function followMenu(header: HTMLElement): (() => void) | undefined {
  if (typeof ResizeObserver === "undefined") return;
  const measure = () => {
    const [title, menu] = [header.querySelector("h1")!, header.querySelector("nav")!];
    const isBelow = menu.offsetTop >= title.offsetTop + title.offsetHeight;
    const above = isBelow ? menu.offsetTop - GAP : 0;
    const { style } = document.documentElement;
    style.setProperty("--above-menu", `${above}px`);
    style.setProperty("--menu-height", `${header.offsetHeight - above}px`);
  };
  const observer = new ResizeObserver(measure);
  observer.observe(header);
  return () => observer.disconnect();
}
