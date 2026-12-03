"""Download what a check needs: the homepage, the scripts and stylesheets it loads, and the source maps they name.

Passive and same-site only. Every request goes to the checked host (or its www/non-www twin), through the SSRF-safe
fetch of verification/net.py: a redirect to any other host is refused before a connection is made. Nothing is
crawled beyond files the page itself references, no paths are guessed, and no form or login is touched.
"""
import re
import time
from dataclasses import dataclass, field
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit

from verification import net

MAX_SCRIPTS = 20
MAX_STYLES = 5
MAX_MAPS = 3
HOME_BYTES = 2 * 1024 * 1024
SCRIPT_BYTES = 3 * 1024 * 1024
STYLE_BYTES = 1024 * 1024
TOTAL_BYTES = 10 * 1024 * 1024  # all downloaded script and stylesheet text together
DEADLINE_SECONDS = 20.0

CHUNK_REF = re.compile(
    r"""["'`]((?:\.{0,2}/)?(?:[\w.-]+/)*(?:assets|static|_next/static|_nuxt|_app/immutable|_astro|build|dist|js|chunks)"""
    r"""/[\w./-]+?\.m?js)["'`]"""
)
RELATIVE_CHUNK = re.compile(r"""["'`](\./[\w.-]+\.m?js)["'`]""")
SOURCE_MAP_REF = re.compile(r"//[#@] sourceMappingURL=(\S+)\s*$")


@dataclass
class Resource:
    """A downloaded script or stylesheet (or a failure to download it)."""

    url: str
    text: str = ""
    status: int = 0
    headers: object = None
    error: str = ""


@dataclass
class Collected:
    """Everything the analysers read. Bodies stay in memory for the duration of one check only."""

    host: str
    home: object = None
    home_error: str = ""
    scripts: list = field(default_factory=list)
    styles: list = field(default_factory=list)
    maps: list = field(default_factory=list)  # (url, status code or error code, content type)
    requests: int = 0
    timed_out: bool = False

    # The page HTML and every script and stylesheet body, to search for secrets.
    @property
    def sources(self):
        found = [(self.home.url, self.home.text)] if self.home is not None else []
        return found + [(r.url, r.text) for r in self.scripts + self.styles if r.text]


class _AssetFinder(HTMLParser):
    """Collect script and stylesheet URLs from <script src>, <link rel=stylesheet|modulepreload|preload>."""

    # Start with no URLs.
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.scripts = []
        self.styles = []

    # Remember asset references.
    def handle_starttag(self, tag, attrs):
        attrs = {key.lower(): (value or "") for key, value in attrs}
        if tag == "script" and attrs.get("src"):
            self.scripts.append(attrs["src"])
        elif tag == "link" and attrs.get("href"):
            rel = attrs.get("rel", "").lower()
            if "modulepreload" in rel or ("preload" in rel and attrs.get("as") == "script"):
                self.scripts.append(attrs["href"])
            elif "stylesheet" in rel:
                self.styles.append(attrs["href"])

    handle_startendtag = handle_starttag


# The hosts a check of `host` may talk to: the host itself and its www / non-www twin.
def allowed_hosts_for(host):
    twin = host[4:] if host.startswith("www.") else f"www.{host}"
    return frozenset({host, twin})


# Keep http(s) URLs whose host is exactly one of the allowed hosts, without fragments or duplicates.
def same_site(urls, allowed):
    kept = []
    for url in urls:
        parts = urlsplit(url)
        if parts.scheme not in ("http", "https") or (parts.hostname or "").lower().rstrip(".") not in allowed:
            continue
        clean = url.split("#")[0]
        if clean not in kept:
            kept.append(clean)
    return kept


# Script and stylesheet URLs the page references, as absolute same-site URLs.
def asset_urls(html, base_url, allowed):
    finder = _AssetFinder()
    try:
        finder.feed(html)
        finder.close()
    except Exception:  # noqa: BLE001  broken HTML: keep what was parsed
        pass
    return (same_site([urljoin(base_url, u) for u in finder.scripts], allowed),
            same_site([urljoin(base_url, u) for u in finder.styles], allowed))


# Further same-site JS files a bundle refers to (code-split chunks).
def chunk_urls(js_text, script_url, allowed):
    refs = [m.group(1) for m in CHUNK_REF.finditer(js_text)] + [m.group(1) for m in RELATIVE_CHUNK.finditer(js_text)]
    parts = urlsplit(script_url)
    origin = f"{parts.scheme}://{parts.netloc}/"
    return same_site([urljoin(script_url if ref.startswith(".") else origin, ref) for ref in refs], allowed)


class Collector:
    """Runs the downloads for one check, one request at a time, under a shared deadline."""

    # Prepare a collection for `host`; `fetch` is replaced by canned answers in tests.
    def __init__(self, host, *, fetch=None, deadline_seconds=DEADLINE_SECONDS):
        self.host = host
        self.allowed = allowed_hosts_for(host)
        self.deadline = time.monotonic() + deadline_seconds
        self._fetch = fetch or net.safe_fetch
        self.data = Collected(host=host)

    # Seconds left for the next request, capped; 0 once the deadline passed.
    def remaining(self, cap=net.TIMEOUT):
        return max(0.0, min(cap, self.deadline - time.monotonic()))

    # One request within the deadline, limited to the allowed hosts.
    def fetch(self, url, *, cap=net.TIMEOUT, **kwargs):
        timeout = self.remaining(cap)
        if timeout < 0.3:
            self.data.timed_out = True
            raise net.FetchError("timeout", "deadline")
        self.data.requests += 1
        return self._fetch(url, timeout=timeout, allowed_hosts=self.allowed, **kwargs)

    # Collect in order: the homepage, then scripts and stylesheets, then source maps.
    def run(self):
        try:
            self.data.home = self.fetch(f"https://{self.host}/", max_bytes=HOME_BYTES)
        except net.FetchError as exc:
            self.data.home_error = exc.code
            return self.data
        home = self.data.home
        kind = home.headers.get("content-type", "").lower()
        if "html" in kind or home.text.lstrip().startswith("<"):
            scripts, styles = asset_urls(home.text, home.url, self.allowed)
            self._scripts(scripts)
            self._styles(styles)
            self._maps()
        return self.data

    # Download the page's scripts and the chunks they import, within count and size limits.
    def _scripts(self, queue):
        seen = set()
        total = 0
        while queue and len(seen) < MAX_SCRIPTS and self.remaining() > 0.5 and total < TOTAL_BYTES:
            url = queue.pop(0)
            if url in seen:
                continue
            seen.add(url)
            resource = self._resource(url, SCRIPT_BYTES, cap=8.0)
            self.data.scripts.append(resource)
            total += len(resource.text)
            if resource.text:
                queue += [u for u in chunk_urls(resource.text, resource.url, self.allowed) if u not in seen]

    # Download the page's stylesheets (a leaked key can sit in a stylesheet too, though rarely).
    def _styles(self, urls):
        for url in urls[:MAX_STYLES]:
            if self.remaining() <= 0.5:
                self.data.timed_out = True
                break
            self.data.styles.append(self._resource(url, STYLE_BYTES, cap=6.0))

    # Download one script or stylesheet.
    def _resource(self, url, max_bytes, cap):
        try:
            result = self.fetch(url, max_bytes=max_bytes, cap=cap)
        except net.FetchError as exc:
            return Resource(url=url, error=exc.code)
        text = result.text if result.status_code == 200 else ""
        return Resource(url=result.url, text=text, status=result.status_code, headers=result.headers)

    # Whether the source maps named by the scripts can be downloaded (HEAD only, a few of them).
    def _maps(self):
        candidates = []
        for script in self.data.scripts:
            if not script.text:
                continue
            header = ""
            if script.headers is not None:
                header = script.headers.get("sourcemap") or script.headers.get("x-sourcemap") or ""
            match = SOURCE_MAP_REF.search(script.text[-600:])
            ref = header or (match.group(1) if match else "")
            if ref and not ref.startswith("data:"):
                candidates.append(urljoin(script.url, ref))
        for url in same_site(candidates, self.allowed)[:MAX_MAPS]:
            try:
                result = self.fetch(url, method="HEAD", cap=4.0)
                self.data.maps.append((url, result.status_code, result.headers.get("content-type", "")))
            except net.FetchError as exc:
                self.data.maps.append((url, exc.code, ""))
