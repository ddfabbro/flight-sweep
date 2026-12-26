export const windowHint =
  "A shorter search window and a longer minimum trip leave fewer date pairs to check, so results usually arrive sooner.";
export const lengthHint =
  "Increase the minimum trip length or narrow the search window to check fewer date pairs and get results faster.";
export const limitHint =
  "A lower PTO limit can speed up the search. FlightSweep skips dates over the limit before requesting fares.";
export const priceHint =
  "A price limit can speed up the search. FlightSweep skips the return lookup for outbound flights that already cost more.";

export function speedTip(node, text) {
  if (!text) return;
  const tip = document.createElement("div");
  tip.className = "tipText speedTip";
  tip.setAttribute("role", "tooltip");
  tip.popover = "manual";
  tip.textContent = text;
  node.after(tip);
  const events = new AbortController();
  const options = { signal: events.signal };
  function hide() {
    if (tip.matches(":popover-open")) tip.hidePopover();
  }
  function show() {
    if (node.getAttribute("aria-expanded") === "true" || document.querySelector("dialog[open]"))
      return;
    const rect = node.getBoundingClientRect();
    tip.showPopover();
    const x = rect.left + (rect.width - tip.offsetWidth) / 2;
    tip.style.left = Math.max(8, Math.min(innerWidth - tip.offsetWidth - 8, x)) + "px";
    tip.style.top =
      (rect.top >= tip.offsetHeight + 16 ? rect.top - tip.offsetHeight - 8 : rect.bottom + 8) +
      "px";
  }
  node.addEventListener("mouseenter", show, options);
  node.addEventListener(
    "focus",
    () => {
      if (node.matches(":focus-visible")) show();
    },
    options,
  );
  for (const type of ["mouseleave", "blur", "click"]) node.addEventListener(type, hide, options);
  window.addEventListener(
    "keydown",
    (e) => {
      if (e.key === "Escape") hide();
    },
    options,
  );
  window.addEventListener("resize", hide, options);
  window.addEventListener("scroll", hide, options);
  return {
    destroy() {
      events.abort();
      tip.remove();
    },
  };
}
