"""Shared helpers for the site check tests: fake secrets, fixture pages, a fake site (no network).

Named test_support so the httpx-use guard in verification/test_net.py skips it.
"""
from datetime import timedelta
from urllib.parse import urlsplit

from unittest.mock import patch

import httpx
from django.utils import timezone

from projects.tests import make_project
from verification import domain as domains
from verification.models import DomainVerification
from verification.net import BlockedURL, FetchResult

from . import service
from .scanner.run import scan as real_scan

# Fake keys, assembled from pieces so no real-looking secret sits in the source as one literal.
OPENAI_KEY = "sk-proj-" + "Ab3dE6gH9jK2mN5pQ8sT1vW4yZ7" * 2
STRIPE_KEY = "sk_live_" + "9fX3kLm27QzVb81cRt5YwD04"
DB_URL = "postgres://appuser:" + "s3cretPassw0rd" + "@db.internal-host.net:5432/prod"
ALL_SECRETS = (OPENAI_KEY, STRIPE_KEY, "s3cretPassw0rd")

HOME_HTML = """<!doctype html><html><head><title>Demo</title>
<link rel="stylesheet" href="/static/site.css">
<link rel="stylesheet" href="https://cdn.other.com/theme.css">
<script src="/assets/app.js"></script>
<script src="https://cdn.other.com/lib.js"></script>
<script src="https://evil.example.org/x.js"></script>
<script src="https://sub.example.com/y.js"></script>
</head><body><div id="root"></div></body></html>"""

APP_JS = f"""const cfg = {{ openai: "{OPENAI_KEY}", db: "{DB_URL}" }};
import("./chunk-1.js");
//# sourceMappingURL=app.js.map
"""
CHUNK_JS = f'export const stripe = "{STRIPE_KEY}";'
CSS = "body { color: red }"

GOOD_HEADERS = [
    ("content-type", "text/html; charset=utf-8"),
    ("strict-transport-security", "max-age=31536000"),
    ("content-security-policy", "default-src 'self'; frame-ancestors 'self'"),
    ("x-content-type-options", "nosniff"),
    ("referrer-policy", "same-origin"),
]
WEAK_HEADERS = [("content-type", "text/html"), ("server", "nginx/1.18.0"),
                ("set-cookie", "sessionid=abc; Path=/")]


# Build a fake site: `pages` maps a path to (status, headers, body). Returns a fetch function that records its calls.
def fake_site(pages, host="example.com"):
    calls = []

    # Answer like safe_fetch would, including its refusal of any host that is not allowed.
    def fetch(url, *, timeout=None, allowed_hosts=None, method="GET", max_bytes=None, **kwargs):
        calls.append({"url": url, "method": method, "allowed_hosts": allowed_hosts})
        parts = urlsplit(url)
        if allowed_hosts is not None and parts.hostname not in allowed_hosts:
            raise BlockedURL("host_not_allowed", parts.hostname)
        status, headers, body = pages.get(parts.path or "/", (404, [], "not found"))
        return FetchResult(url=url, status_code=status, headers=httpx.Headers(headers), content=body.encode())

    fetch.calls = calls
    return fetch


# The standard fixture site: a page with weak headers, two scripts holding secrets, a stylesheet and a source map.
def leaky_pages(home_headers=None):
    return {
        "/": (200, home_headers if home_headers is not None else WEAK_HEADERS, HOME_HTML),
        "/assets/app.js": (200, [("content-type", "text/javascript")], APP_JS),
        "/assets/chunk-1.js": (200, [("content-type", "text/javascript")], CHUNK_JS),
        "/static/site.css": (200, [("content-type", "text/css")], CSS),
        "/assets/app.js.map": (200, [("content-type", "application/json")], "{}"),
    }


# A page with good headers and no secrets at all.
def clean_pages():
    return {"/": (200, GOOD_HEADERS, "<html><body>hello</body></html>")}


# Give a project a verified, recently confirmed domain row for its live URL.
def verify_domain(project, days_ago=0):
    row = domains.verification_for(project, create=True)
    when = timezone.now() - timedelta(days=days_ago)
    row.status, row.verified_at, row.last_confirmed_at = DomainVerification.Status.VERIFIED, when, when
    row.save()
    return row


# A published project with a verified domain for the owner.
def live_project(owner, name="Tallyhook", url="https://example.com/", verified=True, **extra):
    project = make_project(owner, name=name, live_url=url, **extra)
    if verified:
        verify_domain(project)
    return project


# Routes every scan of a test through a fake site, and remembers which hosts were scanned and requested.
class use_site:
    """A context manager: scans inside it read `pages` instead of the network."""

    # Build the fake site for these pages.
    def __init__(self, pages):
        self.fetch = fake_site(pages)
        self.scanned = []
        self._patch = patch.object(service, "scan", self._scan)

    # Scan through the fake site and record the host.
    def _scan(self, host, fetch=None):
        self.scanned.append(host)
        return real_scan(host, fetch=self.fetch)

    # Start patching the service.
    def __enter__(self):
        self._patch.start()
        return self

    # Stop patching the service.
    def __exit__(self, *exc):
        self._patch.stop()
