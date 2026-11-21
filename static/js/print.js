// Кнопка «Save as PDF»: відкриває діалог друку браузера (там обирають «Зберегти як PDF»).
document.querySelectorAll("[data-print]").forEach((button) => {
  button.addEventListener("click", () => window.print());
});
