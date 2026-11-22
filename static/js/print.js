// The "Save as PDF" button: opens the browser's print dialog (where people choose "Save as PDF").
document.querySelectorAll("[data-print]").forEach((button) => {
  // Start the system dialog for the pressed button.
  button.addEventListener("click", () => window.print());
});
