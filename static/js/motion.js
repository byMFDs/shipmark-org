// Анімації: пауза циклів поза екраном і у фоні, поява при прокрутці, лічба чисел.
// Ambient motion helpers (styles in css/motion.css).
// - [data-loop]: loops inside run only while the block is on screen (.is-inview).
// - [data-reveal]: children fade in once when the block scrolls into view (.is-revealed).
// - html.is-paused while the tab is hidden, so nothing animates in the background.
// Without this script nothing loops and nothing is hidden.

const root = document.documentElement;
// Додає кільце до кнопок зі знаком GitHub.
document.querySelectorAll('.btn:has(svg path[d^="M6.766 11.328"])').forEach((el) => el.classList.add("btn--halo"));
const primary = document.querySelector(".btn--halo-idle.btn--primary") || document.querySelector("#main .btn--primary");
if (primary) {
  primary.setAttribute("data-loop", "");
  const sweep = document.createElement("span");
  sweep.className = "motion-shimmer";
  sweep.setAttribute("aria-hidden", "true");
  primary.append(sweep);
}
const loops = document.querySelectorAll(".btn[data-loop]");
// Запускає одну появу секції та її внутрішніх елементів.
const sections = [...document.querySelectorAll("#main section")];
const reveals = [...sections, ...[...document.querySelectorAll("[data-reveal]")].filter((el) =>
  !sections.some((section) => section.contains(el)))];
reveals.forEach((el) => {
  el.classList.add("motion-reveal");
  const children = el.children.length === 1 && el.firstElementChild.classList.contains("container")
    ? el.firstElementChild.children : el.children;
  [...children].forEach((child, i) => {
    if (sections.includes(child)) return;
    child.classList.add("motion-child");
    child.style.setProperty("--reveal-at", `${i * 70}ms`);
  });
});

root.classList.toggle("is-paused", document.hidden);
// Ставить рух на паузу, коли вкладку сховано.
document.addEventListener("visibilitychange", () => {
  root.classList.toggle("is-paused", document.hidden);
});

if (!("IntersectionObserver" in window)) {
  // No observer: leave the shimmer static.
  reveals.forEach((el) => el.classList.add("is-revealed"));
} else {
  // Ставить цикли на паузу поза видимою ділянкою.
  const loopObserver = new IntersectionObserver((entries) => {
    entries.forEach((entry) => entry.target.classList.toggle("is-inview", entry.isIntersecting));
  }, { threshold: 0.1 });
  loops.forEach((el) => loopObserver.observe(el));

  // Показує секцію один раз при першій появі.
  const revealObserver = new IntersectionObserver((entries, observer) => {
    entries.forEach((entry) => {
      if (!entry.isIntersecting) return;
      entry.target.classList.add("is-revealed");
      observer.unobserve(entry.target);
    });
  }, { rootMargin: "0px 0px -10% 0px" });
  reveals.forEach((el) => revealObserver.observe(el));
}

// Count-up: [data-count] numbers (profile stats) count from 0 to the number already in the HTML, once, when
// they come into view. Skipped with reduced motion and for numbers that are not plain integers ("1,204").
const counters = document.querySelectorAll("[data-count]");
const calm = window.matchMedia("(prefers-reduced-motion: reduce)");

// Анімує підсумкове число профілю один раз.
function countUp(el) {
  const target = Number.parseInt(el.textContent.trim(), 10);
  if (!Number.isInteger(target) || target <= 0 || String(target) !== el.textContent.trim()) return;
  const start = performance.now();
  const duration = 700;
  // Плавно оновлює число лише доки його не змінила інша дія.
  const step = (now) => {
    const t = calm.matches ? 1 : Math.min(1, (now - start) / duration);
    const eased = 1 - (1 - t) ** 3;
    // A script elsewhere (follow button) may have changed the number meanwhile: then stop and leave it.
    if (el.dataset.countAt !== undefined && el.textContent !== el.dataset.countAt) return;
    el.textContent = el.dataset.countAt = String(Math.round(target * eased));
    if (t < 1) requestAnimationFrame(step);
    else delete el.dataset.countAt;
  };
  requestAnimationFrame(step);
}

if (!calm.matches && counters.length && "IntersectionObserver" in window) {
  // Запускає лічбу, коли число з’явилося в межах екрана.
  const countObserver = new IntersectionObserver((entries, observer) => {
    entries.forEach((entry) => {
      if (!entry.isIntersecting) return;
      observer.unobserve(entry.target);
      countUp(entry.target);
    });
  }, { threshold: 0.6 });
  counters.forEach((el) => countObserver.observe(el));
}

// Удар штампа: кожен зароблений штамп «вибивається» один раз, коли вперше з'являється на екрані.
// Earned hallmark stamps (.stamp.is-earned) are struck once when they first come into view: html.motion-stamps hides
// the ones still waiting (motion.css), .is-stamped plays the strike. Stamps in one row follow each other 60 ms apart.
// Reduced motion or no IntersectionObserver: nothing is hidden, nothing plays.
const stamps = [...document.querySelectorAll(".stamp.is-earned")];
if (stamps.length && !calm.matches && "IntersectionObserver" in window) {
  stamps.forEach((stamp) => {
    const row = stamp.parentElement ? [...stamp.parentElement.querySelectorAll(":scope > .stamp.is-earned")] : [];
    stamp.style.setProperty("--stamp-at", `${Math.max(0, row.indexOf(stamp)) * 60}ms`);
  });
  // Вибиває зароблений штамп при першому показі.
  const stampObserver = new IntersectionObserver((entries, observer) => {
    entries.forEach((entry) => {
      if (!entry.isIntersecting) return;
      entry.target.classList.add("is-stamped");
      observer.unobserve(entry.target);
    });
  }, { threshold: 0.4 });
  stamps.forEach((stamp) => stampObserver.observe(stamp));
  root.classList.add("motion-stamps");
}

// Direction is presentation-only: never intercept links, submit forms, or fetch anything.
try {
  const direction = sessionStorage.getItem("motion-direction");
  sessionStorage.removeItem("motion-direction");
  if (direction) {
    root.classList.toggle("motion-back", direction === "back");
    root.classList.add("motion-arrival");
  }
} catch (e) {}
// Запам’ятовує напрямок переходу для анімації вкладок.
document.addEventListener("click", (event) => {
  if (event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
  const link = event.target.closest("a[href]");
  if (!link || link.target || link.hasAttribute("download")) return;
  const destination = new URL(link.href, location.href);
  if (destination.origin !== location.origin || (destination.pathname === location.pathname && destination.search === location.search)) return;
  const nav = link.closest("nav");
  const links = nav ? [...nav.querySelectorAll("a[href]")] : [];
  const current = links.findIndex((item) => item.getAttribute("aria-current") === "page");
  const next = links.indexOf(link);
  try { sessionStorage.setItem("motion-direction", current >= 0 && next < current ? "back" : "forward"); } catch (e) {}
});

// Позначає запис запуску при першій появі у видимій частині журналу.
const timelineObserver = "IntersectionObserver" in window ? new IntersectionObserver((entries, observer) => {
    entries.forEach((entry) => {
      if (!entry.isIntersecting) return;
      entry.target.classList.add("motion-node-seen");
      observer.unobserve(entry.target);
    });
  }, { threshold: 0.5 }) : null;
// Підключає спостереження за ще не показаними записами запуску.
function observeTimeline(scope) {
  if (!timelineObserver) return;
  scope.querySelectorAll(".log-entry--launch:not(.motion-node-seen)").forEach((node) => timelineObserver.observe(node));
}
observeTimeline(document);
const timeline = document.querySelector(".build-log .log");
if (timeline) new MutationObserver(() => observeTimeline(timeline)).observe(timeline, { childList: true });
