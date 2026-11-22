// Toasts: showing, hiding automatically and closing.
// Toasts: short results of an action ("Published"). Django messages render as toasts too.
// Info toasts hide after 6 seconds (paused while hovered or focused). Errors stay until closed.
// Other modules can call showToast("Liked") after a fetch() request.

const HIDE_AFTER_MS = 6000;
const region = document.querySelector("[data-toasts]");
const template = document.querySelector("template[data-toast-template]");

// Fade a toast out and remove it.
function dismiss(toast) {
  toast.classList.add("is-leaving");
  toast.addEventListener("transitionend", () => toast.remove(), { once: true });
  setTimeout(() => toast.remove(), 400); // no transition with reduced motion
}

// Set up a toast: the close button and hiding after a while (errors stay).
function arm(toast) {
  toast.querySelector("[data-toast-close]")?.addEventListener("click", () => dismiss(toast));
  if (toast.classList.contains("toast--error")) return;

  let timer = setTimeout(() => dismiss(toast), HIDE_AFTER_MS);
  // Stop the hide timer while the pointer or focus is on the toast.
  const pause = () => clearTimeout(timer);
  // Start the hide timer again.
  const resume = () => {
    clearTimeout(timer);
    timer = setTimeout(() => dismiss(toast), HIDE_AFTER_MS);
  };
  toast.addEventListener("mouseenter", pause);
  toast.addEventListener("mouseleave", resume);
  toast.addEventListener("focusin", pause);
  toast.addEventListener("focusout", resume);
}

// Show a new toast with the given text.
export function showToast(text, { kind = "info" } = {}) {
  if (!region || !template) return;
  const toast = template.content.firstElementChild.cloneNode(true);
  toast.querySelector(".toast__text").textContent = text;
  if (kind === "error") {
    toast.classList.add("toast--error");
    toast.setAttribute("role", "alert");
  }
  region.append(toast);
  arm(toast);
}

region?.querySelectorAll("[data-toast]").forEach(arm);
