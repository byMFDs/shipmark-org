// Menus built on details: Escape, a tap outside the menu and following a link close it; Tab does not leave the open
// phone menu; "/" opens search.
// Every menu (the phone menu, the account menu, "Find people", "Moderate") is a <details> element, so it already opens
// and closes without JS. This adds the expected behaviours:
// - Escape closes it (focus goes back to its button), and so does a tap or click outside;
// - choosing a link inside closes it, and a page restored by the Back button never shows it still open;
// - while the phone menu is open, Tab and Shift+Tab cycle inside it (button, links, controls) instead of wandering
//   into the page hidden behind it.

const menus = [...document.querySelectorAll("details[data-menu]")];

// Close the menu; return focus to its button if needed.
function close(menu, returnFocus) {
  if (!menu.open) return;
  menu.open = false;
  if (returnFocus) menu.querySelector("summary").focus();
}

// Close an open menu with the Escape key.
document.addEventListener("keydown", (event) => {
  if (event.key !== "Escape") return;
  menus.forEach((menu) => close(menu, menu.contains(document.activeElement)));
});

// Close the menu after a click outside it.
document.addEventListener("click", (event) => {
  menus.forEach((menu) => {
    if (!menu.contains(event.target)) close(menu, false);
  });
});

// Following a link from the menu closes it (visible when the link leads to this same page or back from the cache).
menus.forEach((menu) => {
  menu.addEventListener("click", (event) => {
    const link = event.target.closest("a[href]");
    if (link && menu.contains(link) && !link.closest("summary")) close(menu, false);
  });
});

// A page restored with the "Back" button does not show the menu open.
window.addEventListener("pageshow", (event) => {
  if (event.persisted) menus.forEach((menu) => close(menu, false));
});

// Every menu element the Tab key can reach (visible ones only).
function focusables(menu) {
  const selector = "summary, a[href], button:not([disabled]), input:not([disabled]):not([type=hidden]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex='-1'])";
  return [...menu.querySelectorAll(selector)].filter((el) => el.getClientRects().length);
}

// Focus trap: while the phone menu is open, Tab goes round inside it.
document.addEventListener("keydown", (event) => {
  if (event.key !== "Tab") return;
  const menu = document.querySelector("details.site-menu[data-menu][open]");
  if (!menu || !menu.querySelector("summary").getClientRects().length) return;
  const items = focusables(menu);
  if (!items.length) return;
  const first = items[0];
  const last = items[items.length - 1];
  if (!menu.contains(document.activeElement)) {
    event.preventDefault();
    first.focus();
  } else if (event.shiftKey && document.activeElement === first) {
    event.preventDefault();
    last.focus();
  } else if (!event.shiftKey && document.activeElement === last) {
    event.preventDefault();
    first.focus();
  }
});

// "/" jumps to search (Polish-3 3b), unless the person is typing somewhere or holds a modifier key.
// On Discover it focuses the page's own search field; elsewhere it opens "Find people" in the header
// (the icon from 80em, the field inside the menu below that). Without JS nothing changes.
// Whether an element is visible on the page right now.
function isVisible(element) {
  return Boolean(element && element.getClientRects().length);
}

// Open search with the "/" key outside input fields.
document.addEventListener("keydown", (event) => {
  if (event.key !== "/" || event.ctrlKey || event.metaKey || event.altKey || event.defaultPrevented) return;
  const target = event.target;
  if (target.closest?.("input, textarea, select, [contenteditable]:not([contenteditable='false'])")) return;

  let field = [document.getElementById("people-q"), document.getElementById("explore-q")].find(isVisible);
  if (!field) {
    const bar = document.querySelector("details.site-search");
    if (isVisible(bar?.querySelector("summary"))) {
      bar.open = true;
      field = bar.querySelector("input[type=search]");
    } else {
      const menu = document.querySelector("details.site-menu");
      if (menu) {
        menu.open = true;
        field = menu.querySelector(".site-search input[type=search]");
      }
    }
  }
  if (!field) return;
  event.preventDefault();
  field.focus();
});
