// Apply the theme before the first paint and mark that JS is working.
// Runs before the first paint, so the page never flashes the wrong theme: the saved choice if there is one,
// otherwise the device setting (the first visit). A separate file (not inline) so the CSP can forbid inline scripts.
(function () {
  var root = document.documentElement;
  root.classList.add("js");
  var theme = null;
  try {
    theme = localStorage.getItem("theme");
  } catch (e) {}
  if (theme !== "light" && theme !== "dark") {
    theme = window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  }
  root.setAttribute("data-theme", theme);
})();
