"""SSRF and host limits on real safe_fetch: DNS and HTTP are mocked, nothing leaves the machine."""
import httpx
from django.test import SimpleTestCase

from verification.net import BlockedURL, safe_fetch
from verification.test_net import PRIVATE, PUBLIC_IP, FakeNet

from .scanner.run import Unreachable, scan

HTML = "<html><body>hello</body></html>"


# Answer every request with a page, except where a redirect is wanted.
def pages(redirects=None):
    redirects = redirects or {}

    # The simulated server.
    def handler(request):
        host, path = request.headers["host"], request.url.path
        if (host, path) in redirects:
            return httpx.Response(302, headers={"location": redirects[(host, path)]})
        return httpx.Response(200, headers={"content-type": "text/html"}, text=HTML)

    return handler


# The allowed_hosts option of safe_fetch refuses other hosts before connecting.
class AllowedHostsTests(SimpleTestCase):
    """The allowed_hosts option of safe_fetch refuses other hosts before connecting."""

    # A request to a host that is not allowed never connects.
    def test_first_host_must_be_allowed(self):
        with FakeNet(dns={"other.example": [PUBLIC_IP]}) as fake:
            with self.assertRaises(BlockedURL) as caught:
                safe_fetch("https://other.example/", allowed_hosts=frozenset({"example.com"}))
        self.assertEqual(caught.exception.code, "host_not_allowed")
        self.assertEqual(fake.requests, [])

    # A redirect to another host is refused before any connection to it is made.
    def test_redirect_to_another_host_is_refused(self):
        handler = pages({("example.com", "/"): "https://evil.example/steal"})
        with FakeNet(dns={"evil.example": [PUBLIC_IP]}, handler=handler) as fake:
            with self.assertRaises(BlockedURL) as caught:
                safe_fetch("https://example.com/", allowed_hosts=frozenset({"example.com", "www.example.com"}))
        self.assertEqual(caught.exception.code, "host_not_allowed")
        self.assertEqual([r.headers["host"] for r in fake.requests], ["example.com"])  # evil.example never contacted

    # The www twin is allowed, so a normal apex to www redirect works.
    def test_www_twin_is_allowed(self):
        handler = pages({("example.com", "/"): "https://www.example.com/"})
        with FakeNet(dns={"www.example.com": [PUBLIC_IP]}, handler=handler):
            result = safe_fetch("https://example.com/", allowed_hosts=frozenset({"example.com", "www.example.com"}))
        self.assertEqual(result.status_code, 200)

    # Without the option, behaviour is unchanged (other callers of safe_fetch are not affected).
    def test_default_is_unchanged(self):
        with FakeNet(dns={"other.example": [PUBLIC_IP]}):
            self.assertEqual(safe_fetch("https://other.example/").status_code, 200)


# A site check can never be pointed at an internal address, by DNS, by name or by redirect.
class SiteCheckSsrfTests(SimpleTestCase):
    """A site check can never be pointed at an internal address, by DNS, by name or by redirect."""

    # A host whose DNS answers a private address is not contacted.
    def test_private_dns_answers_are_blocked(self):
        for ip in PRIVATE:
            with self.subTest(ip=ip), FakeNet(dns={"sneaky.example": [ip]}) as fake:
                with self.assertRaises(Unreachable) as caught:
                    scan("sneaky.example")
                self.assertEqual(caught.exception.code, "private_ip")
                self.assertEqual(fake.requests, [])

    # localhost and local names are blocked by name.
    def test_localhost_names_are_blocked(self):
        for host in ("localhost", "app.localhost", "printer.local", "db.internal", "metadata.internal"):
            with self.subTest(host=host), FakeNet() as fake:
                with self.assertRaises(Unreachable) as caught:
                    scan(host)
                self.assertEqual(caught.exception.code, "private_ip")
                self.assertEqual(fake.requests, [])

    # An IP literal as the host is blocked when private.
    def test_ip_literals_are_blocked(self):
        for host in ("127.0.0.1", "10.0.0.5", "169.254.169.254"):
            with self.subTest(host=host), FakeNet() as fake:
                with self.assertRaises(Unreachable):
                    scan(host)
                self.assertEqual(fake.requests, [])

    # A redirect to a private address or to the cloud metadata address is refused and never followed.
    def test_redirect_to_private_address_is_blocked(self):
        for target in ("http://169.254.169.254/latest/meta-data/", "http://127.0.0.1:8000/admin", "http://10.1.2.3/",
                       "https://localhost/"):
            with self.subTest(target=target):
                handler = pages({("example.com", "/"): target})
                with FakeNet(handler=handler) as fake:
                    with self.assertRaises(Unreachable) as caught:
                        scan("example.com")
                self.assertIn(caught.exception.code, ("host_not_allowed", "port"))  # refused either way
                self.assertEqual(len(fake.requests), 1)  # only the first hop was made

    # A redirect to the www twin whose DNS was changed to a private address is blocked by the address check.
    def test_allowed_twin_resolving_privately_is_blocked(self):
        handler = pages({("example.com", "/"): "https://www.example.com/"})
        with FakeNet(dns={"www.example.com": ["10.0.0.9"]}, handler=handler) as fake:
            with self.assertRaises(Unreachable) as caught:
                scan("example.com")
        self.assertEqual(caught.exception.code, "private_ip")
        self.assertEqual(len(fake.requests), 1)

    # A redirect to a different public domain is refused: the scanner never leaves the verified host.
    def test_redirect_to_another_public_domain_is_refused(self):
        handler = pages({("example.com", "/"): "https://evil.example/"})
        with FakeNet(dns={"evil.example": [PUBLIC_IP]}, handler=handler) as fake:
            with self.assertRaises(Unreachable) as caught:
                scan("example.com")
        self.assertEqual(caught.exception.code, "host_not_allowed")
        self.assertNotIn("evil.example", [r.headers["host"] for r in fake.requests])

    # A page on the real host that links to a script on a private IP or another site makes no request there.
    def test_scripts_on_other_hosts_are_not_requested(self):
        html = ('<script src="http://127.0.0.1/a.js"></script><script src="https://evil.example/b.js"></script>'
                '<script src="/ok.js"></script>')

        # Serve the page and one script.
        def handler(request):
            body = html if request.url.path == "/" else "var x = 1;"
            return httpx.Response(200, headers={"content-type": "text/html"}, text=body)

        with FakeNet(dns={"evil.example": [PUBLIC_IP]}, handler=handler) as fake:
            scan("example.com")
        self.assertEqual({r.headers["host"] for r in fake.requests}, {"example.com"})
