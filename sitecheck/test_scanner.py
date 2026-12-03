"""The scanner on fixture pages: findings, masking and which files are fetched. No network, no database."""
import json

from django.test import SimpleTestCase

from .test_support import (ALL_SECRETS, DB_URL, OPENAI_KEY, STRIPE_KEY, clean_pages, fake_site, leaky_pages)
from .present import describe
from .scanner import collect
from .scanner.run import Unreachable, scan
from .scanner.secrets import find_secrets, mask


# Masking never shows more than the first 4 and last 4 characters.
class MaskTests(SimpleTestCase):
    """Masking never shows more than the first 4 and last 4 characters."""

    # A long key keeps 4 characters at each end and hides the middle.
    def test_long_value_shows_four_and_four(self):
        masked = mask(OPENAI_KEY)
        self.assertEqual(masked, f"{OPENAI_KEY[:4]}…{OPENAI_KEY[-4:]}")
        self.assertNotIn(OPENAI_KEY[10:30], masked)

    # A short value shows only two characters.
    def test_short_value_shows_two(self):
        self.assertEqual(mask("abcdef123456"), "ab…")

    # A connection string loses its password and the rest of its path.
    def test_database_url_never_shows_the_password(self):
        self.assertNotIn("s3cretPassw0rd", mask(DB_URL))

    # A private key shows the marker line and nothing of the body.
    def test_private_key_body_is_hidden(self):
        self.assertEqual(mask("-----BEGIN RSA PRIVATE KEY-----"), "BEGIN RSA PRIVATE KEY")

    # A found secret carries only the masked form and a hash fingerprint.
    def test_hits_hold_no_full_secret(self):
        hits = find_secrets(f'a = "{OPENAI_KEY}"; b = "{STRIPE_KEY}"; c = "{DB_URL}"', "https://example.com/a.js")
        self.assertEqual({h.key_type.slug for h in hits}, {"openai", "stripe-live", "database-url"})
        blob = json.dumps([(h.masked, h.fingerprint, h.location) for h in hits])
        for secret in ALL_SECRETS:
            self.assertNotIn(secret, blob)

    # Documentation placeholders are not reported.
    def test_placeholder_database_url_is_ignored(self):
        self.assertEqual(find_secrets("postgres://user:password@localhost/db", "x"), [])


# What a check finds on the fixture site.
class ScanTests(SimpleTestCase):
    """What a check finds on the fixture site."""

    # The leaky site yields secret findings from the script, a chunk, and the database string.
    def test_finds_secrets_in_scripts_and_chunks(self):
        result = scan("example.com", fetch=fake_site(leaky_pages()))
        slugs = {f["fingerprint"].split(":")[0] for f in result.findings if f["check"] == "exposed-api-keys"}
        self.assertEqual(slugs, {"openai", "database-url", "stripe-live"})
        self.assertEqual(result.counts["critical"], 3)
        self.assertEqual(result.findings[0]["severity"], "critical")  # most severe first

    # Weak headers, cookies and the public source map are reported as the right checks.
    def test_reports_headers_cookies_and_source_maps(self):
        result = scan("example.com", fetch=fake_site(leaky_pages()))
        codes = {f["code"] for f in result.findings}
        self.assertTrue({"hsts-missing", "csp-missing", "clickjacking", "security-headers", "cookie-flags",
                         "server-version", "source-maps"} <= codes)

    # A clean site has no findings.
    def test_clean_site_has_no_findings(self):
        result = scan("example.com", fetch=fake_site(clean_pages()))
        self.assertEqual(result.findings, [])
        self.assertEqual(sum(result.counts.values()), 0)

    # Debug pages and development servers are recognised on the homepage.
    def test_debug_page_and_dev_server(self):
        html = "<html>Traceback (most recent call last) ... <script src='/@vite/client'></script></html>"
        result = scan("example.com", fetch=fake_site({"/": (200, [("content-type", "text/html")], html)}))
        self.assertTrue({"debug-page", "dev-server"} <= {f["code"] for f in result.findings})

    # A site that cannot be fetched raises Unreachable with a reason code.
    def test_unreachable_site(self):
        with self.assertRaises(Unreachable) as caught:
            scan("example.com", fetch=self._failing_fetch)
        self.assertEqual(caught.exception.code, "timeout")

    # A fetch that always times out.
    @staticmethod
    def _failing_fetch(url, **kwargs):
        from verification.net import FetchError
        raise FetchError("timeout")

    # Findings render in plain words, with a fix prompt that names the host and holds only masked evidence.
    def test_description_has_title_meaning_and_masked_prompt(self):
        result = scan("example.com", fetch=fake_site(leaky_pages()))
        finding = next(f for f in result.findings if f["fingerprint"].startswith("openai:"))
        shown = describe(finding, "example.com", result.stack)
        self.assertEqual(shown["title"], "OpenAI API key in public code")
        self.assertIn("example.com", shown["prompt"])
        self.assertIn(f"{OPENAI_KEY[:4]}…{OPENAI_KEY[-4:]}", shown["prompt"])
        for secret in ALL_SECRETS:
            self.assertNotIn(secret, shown["prompt"] + shown["meaning"] + " ".join(shown["evidence"]))


# Which files a check downloads: only the page's own files on the checked host.
class CollectTests(SimpleTestCase):
    """Which files a check downloads: only the page's own files on the checked host."""

    # Third-party hosts, other domains and sibling subdomains are never requested.
    def test_only_the_checked_host_is_requested(self):
        fetch = fake_site(leaky_pages())
        scan("example.com", fetch=fetch)
        hosts = {call["url"].split("/")[2] for call in fetch.calls}
        self.assertEqual(hosts, {"example.com"})

    # Every request carries the allowed host list, so redirects are held to it by safe_fetch.
    def test_every_request_is_limited_to_the_allowed_hosts(self):
        fetch = fake_site(leaky_pages())
        scan("example.com", fetch=fetch)
        self.assertTrue(fetch.calls)
        for call in fetch.calls:
            self.assertEqual(call["allowed_hosts"], frozenset({"example.com", "www.example.com"}))

    # Only the page, its scripts and stylesheets, the chunk a script imports and its source map are requested.
    def test_no_guessed_paths(self):
        fetch = fake_site(leaky_pages())
        scan("example.com", fetch=fetch)
        paths = sorted({call["url"].split("example.com")[1] for call in fetch.calls})
        self.assertEqual(paths, ["/", "/assets/app.js", "/assets/app.js.map", "/assets/chunk-1.js",
                                 "/static/site.css"])
        self.assertTrue(all(call["method"] in ("GET", "HEAD") for call in fetch.calls))

    # The www twin of the verified host is allowed, and nothing else.
    def test_allowed_hosts(self):
        self.assertEqual(collect.allowed_hosts_for("example.com"), {"example.com", "www.example.com"})
        self.assertEqual(collect.allowed_hosts_for("www.example.com"), {"example.com", "www.example.com"})
        self.assertEqual(collect.same_site(["https://a.example.com/x.js", "ftp://example.com/x.js",
                                            "https://example.com/y.js#top"], {"example.com"}),
                         ["https://example.com/y.js"])

    # Script and request counts are capped.
    def test_script_count_is_capped(self):
        scripts = "".join(f'<script src="/s{i}.js"></script>' for i in range(60))
        pages = {"/": (200, [("content-type", "text/html")], f"<html>{scripts}</html>")}
        pages.update({f"/s{i}.js": (200, [], "1") for i in range(60)})
        fetch = fake_site(pages)
        scan("example.com", fetch=fetch)
        self.assertLessEqual(len(fetch.calls), 1 + collect.MAX_SCRIPTS)


# Every shown word has a translation, and no language breaks a finding text.
class PresentTests(SimpleTestCase):
    """Every shown word has a translation, and no language breaks a finding text."""

    # Every name the scanner can store is in the translated names table.
    def test_every_scanner_name_can_be_translated(self):
        from .present import NAMES
        from .scanner.analyse import DEBUG_SIGNS, DEV_SERVER_SIGNS
        from .scanner.secrets import GEMINI, KEY_TYPES, SUPABASE_SERVICE

        names = {k.name for k in KEY_TYPES} | {GEMINI.name, SUPABASE_SERVICE.name}
        names |= {sign[0] for sign in DEBUG_SIGNS} | {sign[0] for sign in DEV_SERVER_SIGNS}
        self.assertEqual(names - set(NAMES), set())

    # Each finding code renders in every language without losing a placeholder, and names the host.
    def test_every_code_renders_in_every_language(self):
        from django.conf import settings
        from django.utils import translation

        from .present import MESSAGES

        for lang, _name in settings.LANGUAGES:
            with translation.override(lang):
                for code in MESSAGES:
                    finding = {"check": "c", "code": code, "severity": "low", "params": {"name": "Django debug page"},
                               "evidence": ["x"], "fingerprint": "f"}
                    shown = describe(finding, "example.com", "Django / Heroku")
                    with self.subTest(lang=lang, code=code):
                        self.assertNotIn("%(", shown["title"] + shown["prompt"])
                        self.assertIn("example.com", shown["prompt"])
                        self.assertIn("Django / Heroku", shown["prompt"])
                        self.assertTrue(shown["title"] and shown["meaning"])

    # An unknown code from another version still renders, so a page never fails.
    def test_unknown_code_renders(self):
        shown = describe({"check": "c", "code": "from-the-future", "severity": "low", "evidence": []}, "example.com")
        self.assertEqual(shown["title"], "from-the-future")
