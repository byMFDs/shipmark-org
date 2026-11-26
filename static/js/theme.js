// Theme button: one click switches between light and dark at once and remembers the choice; tabs stay in sync.
// theme-init.js has already applied the theme before the first paint (saved choice, else the device setting).
// Until the person clicks, the page keeps following the device setting; after a click the choice is kept.

const KEY = "theme";
const root = document.documentElement;
const themeMetas = [...document.querySelectorAll('meta[name="theme-color"]')];
const deviceDark = window.matchMedia("(prefers-color-scheme: dark)");

// The saved choice ("light" or "dark"), or null when there is none or storage is blocked.
function savedChoice() {
  try {
    const value = localStorage.getItem(KEY);
    return value === "light" || value === "dark" ? value : null;
  } catch {
    return null; // storage blocked (private mode, strict settings)
  }
}

// Remember the choice for the next visits.
function save(theme) {
  try {
    localStorage.setItem(KEY, theme);
  } catch {
    // Storage blocked: the choice still applies until the page reloads.
  }
}

// The theme the device asks for.
function deviceTheme() {
  return deviceDark.matches ? "dark" : "light";
}

// Apply a theme to the page, the phone's toolbar colour and every theme button.
function apply(theme) {
  root.setAttribute("data-theme", theme);
  const paper = getComputedStyle(root).getPropertyValue("--paper").trim();
  themeMetas.forEach((meta) => { meta.content = paper; });
  document.querySelectorAll("[data-theme-toggle]").forEach((button) => {
    button.setAttribute("aria-pressed", String(theme === "dark"));
  });
  document.querySelectorAll("[data-theme-set]").forEach((button) => {
    button.setAttribute("aria-pressed", String(button.dataset.themeSet === theme));
  });
}

// Switch to a theme and remember it: the old colours fade into the new ones where view transitions exist and motion
// is welcome (motion.css "Theme change"), otherwise at once.
function choose(next) {
  save(next);
  const calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  if (!document.startViewTransition || calm) {
    apply(next);
    return;
  }
  root.classList.add("theme-switching");
  const transition = document.startViewTransition(() => apply(next));
  transition.finished.finally(() => root.classList.remove("theme-switching"));
}

// The header button flips the theme; the two buttons in Settings pick one.
document.addEventListener("click", (event) => {
  const pick = event.target.closest("[data-theme-set]");
  if (pick) {
    choose(pick.dataset.themeSet);
    return;
  }
  const button = event.target.closest("[data-theme-toggle]");
  if (!button) return;
  choose(root.getAttribute("data-theme") === "dark" ? "light" : "dark");
  button.classList.remove("is-turning");
  void button.offsetWidth; // restart the icon's turn
  button.classList.add("is-turning");
  button.addEventListener("animationend", () => button.classList.remove("is-turning"), { once: true });
});

// Another tab changed the theme.
window.addEventListener("storage", (event) => {
  if (event.key === KEY) apply(savedChoice() || deviceTheme());
});

// The device switched between light and dark: follow it until the person has chosen.
deviceDark.addEventListener("change", () => {
  if (!savedChoice()) apply(deviceTheme());
});

apply(savedChoice() || deviceTheme());
