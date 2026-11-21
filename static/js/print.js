// Кнопка «Save as PDF»: відкриває діалог друку браузера (там обирають «Зберегти як PDF»).
document.querySelectorAll("[data-print]").forEach((button) => {
  // Запускає системний діалог для натиснутої кнопки.
  button.addEventListener("click", () => window.print());
});
