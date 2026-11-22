// Scroll the horizontal settings navigation on a phone so the active section is visible.
// Only the nav's own scroll position changes (never the page); without JS the row still scrolls by hand.
const nav = document.querySelector(".settings-nav");
const current = nav && nav.querySelector("[aria-current='page']");

// Put the active item roughly in the middle of the strip if it is past its edge.
function revealCurrent() {
  if (!current || nav.scrollWidth <= nav.clientWidth) return;
  const offset = current.getBoundingClientRect().left - nav.getBoundingClientRect().left + nav.scrollLeft;
  const left = offset - (nav.clientWidth - current.offsetWidth) / 2;
  nav.scrollLeft = Math.max(0, left);
}

revealCurrent();
