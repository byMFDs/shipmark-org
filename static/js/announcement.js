// The announcement window: opens once when the page loads (never later), closes with the X, "Got it", Esc or a click
// on the dimmed page. Signed-in people are remembered on the server; guests in this browser (local storage).
// The window is a native modal <dialog>, so the page behind it is inert; Tab also cycles inside the window.

const dialog = document.getElementById("announcement");
const STORAGE_KEY = "announcements-seen";
const KEEP = 20; // remember the last 20 announcement ids, plenty for one at a time
const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)");

// Read the ids this browser has already shown (empty when storage is blocked).
function seenIds() {
  try {
    return JSON.parse(localStorage.getItem(STORAGE_KEY) || "[]").map(String);
  } catch {
    return [];
  }
}

// Remember that this browser showed the announcement.
function remember(id) {
  try {
    const ids = seenIds().filter((value) => value !== id);
    ids.push(id);
    localStorage.setItem(STORAGE_KEY, JSON.stringify(ids.slice(-KEEP)));
  } catch {
    // storage blocked (private mode): the server-side record still covers signed-in people
  }
}

// Tell the server the window was shown (a row for a signed-in person, a counter for a guest).
function report() {
  const token = dialog.querySelector("input[name=csrfmiddlewaretoken]")?.value || "";
  fetch(dialog.dataset.seenUrl, {
    method: "POST",
    headers: { "X-CSRFToken": token },
    credentials: "same-origin",
    keepalive: true,
  }).catch(() => {});
}

// Elements inside the window that can take keyboard focus.
function focusables() {
  return [...dialog.querySelectorAll("a[href], button:not([disabled]), [tabindex]:not([tabindex='-1'])")]
    .filter((element) => element.offsetParent !== null);
}

// Play the closing animation, then close the dialog (focus returns to where it was).
function close() {
  if (!dialog.open || dialog.classList.contains("is-closing")) return;
  dialog.classList.remove("is-open");
  dialog.classList.add("is-closing");
  // Finish closing once the panel has faded out.
  const finish = () => {
    dialog.classList.remove("is-closing");
    if (dialog.open) dialog.close();
  };
  if (reduceMotion.matches) {
    finish();
    return;
  }
  dialog.querySelector(".announce__panel").addEventListener("transitionend", finish, { once: true });
  setTimeout(finish, 400); // safety net if no transition runs
}

// Open the window with the scale and fade animation and record the view.
function open() {
  const id = dialog.dataset.announcement;
  if (!dialog.hasAttribute("data-signed-in") && seenIds().includes(id)) {
    dialog.remove();
    return;
  }
  dialog.showModal();
  remember(id);
  report();
  requestAnimationFrame(() => requestAnimationFrame(() => dialog.classList.add("is-open")));
  dialog.querySelector(".announce__panel")?.focus({ preventScroll: true }); // Tab goes on to the close button
}

if (dialog && typeof dialog.showModal === "function") {
  dialog.querySelectorAll("[data-announce-close]").forEach((element) => element.addEventListener("click", close));
  // Esc: animate instead of the instant native close.
  dialog.addEventListener("cancel", (event) => {
    event.preventDefault();
    close();
  });
  // A click on the dialog box itself (outside the panel) closes it, as on the scrim.
  dialog.addEventListener("click", (event) => {
    if (event.target === dialog) close();
  });
  // Keep Tab and Shift+Tab inside the window.
  dialog.addEventListener("keydown", (event) => {
    if (event.key !== "Tab") return;
    const items = focusables();
    if (!items.length) return;
    const first = items[0];
    const last = items[items.length - 1];
    if (event.shiftKey && document.activeElement === first) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && document.activeElement === last) {
      event.preventDefault();
      first.focus();
    }
  });
  // Only on page load: a tab opened in the background waits until it is first shown.
  if (document.visibilityState === "visible") {
    open();
  } else {
    document.addEventListener("visibilitychange", open, { once: true });
  }
}
