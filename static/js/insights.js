// Маячок перегляду для приватної статистики власника: один POST, коли сторінку справді побачили.
// Not sent while the page is prerendered (it waits for prerenderingchange) or open in a background tab (it waits until
// the tab is shown). The hidden form carries the CSRF token; the server counts at most once a day per visitor and
// keeps no IP, user agent or id (insights/track.py). Without JS nothing is counted: views are a JS beacon on purpose
// (crawlers that do not run scripts are left out), clicks are counted by the server redirects.
const form = document.querySelector("form[data-insight-beacon]");

// Надсилає маячок один раз; помилки мережі ігноруються (статистика не важливіша за сторінку).
function send() {
  const body = new FormData(form);
  fetch(form.action, {
    method: "POST",
    body,
    credentials: "same-origin",
    keepalive: true,
    headers: { "X-CSRFToken": body.get("csrfmiddlewaretoken") || "" },
  }).catch(() => {});
}

// Чекає, доки вкладку покажуть людині, і тоді надсилає.
function whenVisible() {
  if (document.visibilityState === "visible") {
    send();
    return;
  }
  // Знімає слухач після першого фактичного показу вкладки.
  const onShow = () => {
    if (document.visibilityState === "visible") {
      document.removeEventListener("visibilitychange", onShow);
      send();
    }
  };
  document.addEventListener("visibilitychange", onShow);
}

if (form) {
  if (document.prerendering) {
    document.addEventListener("prerenderingchange", whenVisible, { once: true });
  } else {
    whenVisible();
  }
}
