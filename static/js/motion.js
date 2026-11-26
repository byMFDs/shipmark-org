// Animations: pause loops off screen and in the background, reveal on scroll, count numbers.
// Ambient motion helpers (styles in css/motion.css).
// - [data-loop]: loops inside run only while the block is on screen (.is-inview).
// - [data-reveal]: children fade in once when the block scrolls into view (.is-revealed).
// - html.is-paused while the tab is hidden, so nothing animates in the background.
// Without this script nothing loops and nothing is hidden.

const root = document.documentElement;
// Add the ring to buttons with the GitHub mark.
document.querySelectorAll('.btn:has(svg path[d^="M6.766 11.328"])').forEach((el) => el.classList.add("btn--halo"));
const loops = document.querySelectorAll(".btn[data-loop]");
// Run one reveal of a section and its inner items.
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
// Pause motion while the tab is hidden.
document.addEventListener("visibilitychange", () => {
  root.classList.toggle("is-paused", document.hidden);
});

if (!("IntersectionObserver" in window)) {
  // No observer: leave the shimmer static.
  reveals.forEach((el) => el.classList.add("is-revealed"));
} else {
  // Pause loops outside the visible area.
  const loopObserver = new IntersectionObserver((entries) => {
    entries.forEach((entry) => entry.target.classList.toggle("is-inview", entry.isIntersecting));
  }, { threshold: 0.1 });
  loops.forEach((el) => loopObserver.observe(el));

  // Show a section once, when it first appears.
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

// Animate a profile total once.
function countUp(el) {
  const target = Number.parseInt(el.textContent.trim(), 10);
  if (!Number.isInteger(target) || target <= 0 || String(target) !== el.textContent.trim()) return;
  const start = performance.now();
  const duration = 700;
  // Smoothly update the number only until another action changes it.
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
  // Start the count when the number appears on screen.
  const countObserver = new IntersectionObserver((entries, observer) => {
    entries.forEach((entry) => {
      if (!entry.isIntersecting) return;
      observer.unobserve(entry.target);
      countUp(entry.target);
    });
  }, { threshold: 0.6 });
  counters.forEach((el) => countObserver.observe(el));
}

// Stamp strike: on the project page each earned badge is "struck" once, when it first appears on screen.
// Earned badges in the Proof panel (.project__hallmarks .stamp.is-earned) are struck once when they come into view: html.motion-stamps hides
// the ones still waiting (motion.css), .is-stamped plays the strike. Stamps in one row follow each other 60 ms apart.
// Reduced motion or no IntersectionObserver: nothing is hidden, nothing plays.
const stamps = [...document.querySelectorAll(".project__hallmarks .stamp.is-earned")];
if (stamps.length && !calm.matches && "IntersectionObserver" in window) {
  stamps.forEach((stamp) => {
    const row = stamp.parentElement ? [...stamp.parentElement.querySelectorAll(":scope > .stamp.is-earned")] : [];
    stamp.style.setProperty("--stamp-at", `${Math.max(0, row.indexOf(stamp)) * 60}ms`);
  });
  // Strike an earned stamp when it is first shown.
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

// Mark a launch entry when it first appears in the visible part of the log.
const timelineObserver = "IntersectionObserver" in window ? new IntersectionObserver((entries, observer) => {
    entries.forEach((entry) => {
      if (!entry.isIntersecting) return;
      entry.target.classList.add("motion-node-seen");
      observer.unobserve(entry.target);
    });
  }, { threshold: 0.5 }) : null;
// Start watching launch entries that have not been shown yet.
function observeTimeline(scope) {
  if (!timelineObserver) return;
  scope.querySelectorAll(".log-entry--launch:not(.motion-node-seen)").forEach((node) => timelineObserver.observe(node));
}
observeTimeline(document);
const timeline = document.querySelector(".build-log .log");
if (timeline) new MutationObserver(() => observeTimeline(timeline)).observe(timeline, { childList: true });
