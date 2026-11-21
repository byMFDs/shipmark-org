// Прокручує горизонтальну навігацію налаштувань на телефоні так, щоб активний розділ було видно.
// Only the nav's own scroll position changes (never the page); without JS the row still scrolls by hand.
const nav = document.querySelector(".settings-nav");
const current = nav && nav.querySelector("[aria-current='page']");

// Ставить активний пункт приблизно в центр смуги, якщо він за її краєм.
function revealCurrent() {
  if (!current || nav.scrollWidth <= nav.clientWidth) return;
  const offset = current.getBoundingClientRect().left - nav.getBoundingClientRect().left + nav.scrollLeft;
  const left = offset - (nav.clientWidth - current.offsetWidth) / 2;
  nav.scrollLeft = Math.max(0, left);
}

revealCurrent();
