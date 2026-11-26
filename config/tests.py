# Tests for settings, the user model, security headers, admin sign-in, prod settings and logs.
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from django.template.loader import render_to_string
from django.test import RequestFactory, SimpleTestCase, TestCase, override_settings

from config.context_processors import brand


class SettingsTests(SimpleTestCase):
    """Basic settings."""
    # Check that the settings and the brand load.
    def test_settings_load(self):
        self.assertEqual(settings.AUTH_USER_MODEL, "accounts.User")
        self.assertEqual(settings.ROOT_URLCONF, "config.urls")
        self.assertEqual(settings.LANGUAGE_CODE, "en")

    # Confirm the Django apps are registered.
    def test_all_local_apps_registered(self):
        for app in ("accounts", "projects", "verification", "social", "pages", "moderation"):
            self.assertIn(app, settings.INSTALLED_APPS)

    # Check the brand data in the context.
    def test_brand_context_processor(self):
        context = brand(RequestFactory().get("/"))
        self.assertEqual(context["brand"].SITE_NAME, "Shipmark")
        self.assertTrue(hasattr(context["brand"], "CONTACT_EMAIL"))


class UserModelTests(TestCase):
    """Our own user model."""
    # Confirm the basic fields of our User model.
    def test_custom_user_has_profile_fields(self):
        user = get_user_model().objects.create_user("taras", password="x" * 12)
        self.assertFalse(user.is_suspended)
        self.assertEqual(user.github_login, "")

    # Check that a non-empty GitHub name is unique.
    def test_github_login_unique_only_when_set(self):
        User = get_user_model()
        User.objects.create_user("a")
        User.objects.create_user("b")  # both empty: allowed
        User.objects.create_user("c", github_login="octocat")
        from django.db import IntegrityError, transaction

        with self.assertRaises(IntegrityError), transaction.atomic():
            User.objects.create_user("d", github_login="octocat")


# ---------- Security headers and production settings (task 19) ----------

import re
import sys

from django.core.cache import cache
from django.test import Client, override_settings
from django.urls import reverse

from accounts.models import User
from projects.models import Project


class SecurityHeadersTests(TestCase):
    """Security headers."""
    # Check the strict CSP of public pages.
    def test_pages_send_csp_without_unsafe_inline(self):
        for url in ("/", "/explore/", "/login/", "/legal/privacy/"):
            with self.subTest(url=url):
                response = self.client.get(url)
                policy = response["Content-Security-Policy"]
                self.assertIn("script-src 'self'", policy)
                self.assertIn("frame-ancestors 'none'", policy)
                self.assertNotIn("unsafe-inline", policy)
                self.assertNotIn("unsafe-eval", policy)
                self.assertIn("camera=()", response["Permissions-Policy"])
                self.assertEqual(response["X-Frame-Options"], "DENY")

    # Check there are no inline scripts, styles or handlers.
    def test_pages_have_no_inline_scripts_styles_or_handlers(self):
        ana = User.objects.create(username="ana")
        Project.objects.create(owner=ana, name="Tool", slug="tool", tagline="t", status=Project.Status.PUBLISHED)
        self.client.force_login(ana)
        for url in ("/", "/explore/", "/login/", "/legal/privacy/", "/u/ana/", "/u/ana/tool/", "/u/ana/tool/edit/",
                    "/settings/", "/new/", "/feed/"):
            with self.subTest(url=url):
                html = self.client.get(url, follow=True).content.decode()
                # A JSON-LD block (type="application/ld+json") is data: the browser never runs it, and the CSP
                # does not apply to it. Every other <script> must load a file.
                self.assertFalse(re.search(r'<script(?![^>]*\ssrc=)(?![^>]*type="application/ld\+json")', html),
                                 "inline <script>")
                self.assertNotIn("<style", html)
                self.assertFalse(re.search(r"\sstyle\s*=", html), "style attribute")
                self.assertFalse(re.search(r"\son[a-z]+\s*=", html, re.I), "inline event handler")
                self.assertNotIn("javascript:", html)

    # Limit the form and frame sources of the admin while keeping Unfold working.
    def test_admin_has_document_policy(self):
        response = self.client.get(reverse("admin:login"))
        policy = response["Content-Security-Policy"]
        self.assertIn("frame-ancestors 'none'", policy)
        self.assertIn("form-action 'self'", policy)
        self.assertNotIn("unsafe-inline", policy)

    # Check the separate, stricter SVG policy.
    def test_badge_keeps_its_own_stricter_csp(self):
        response = self.client.get("/badge/nobody.svg")
        self.assertIn("sandbox", response["Content-Security-Policy"])

    # Check that the account email is not in public HTML.
    def test_no_email_address_in_public_html(self):
        User.objects.create(username="ana", email="ana-private@example.com")
        for url in ("/u/ana/", "/explore/", "/"):
            self.assertNotIn("ana-private@example.com", self.client.get(url).content.decode())


class AdminLoginThrottleTests(TestCase):
    """Admin sign-in limit."""
    # Clear the cache before checking the sign-in limit.
    def setUp(self):
        cache.clear()

    # Confirm the refusal on the eleventh attempt for one name.
    def test_eleventh_attempt_in_the_window_is_refused(self):
        url = reverse("admin:login")
        for _attempt in range(10):
            self.assertNotEqual(self.client.post(url, {"username": "Boss", "password": "x"}).status_code, 429)
        self.assertEqual(self.client.post(url, {"username": "boss", "password": "x"}).status_code, 429)  # case ignored
        self.assertNotEqual(self.client.post(url, {"username": "other", "password": "x"}).status_code, 429)

    # Check that the sign-in limit counts only POST.
    def test_only_login_posts_are_counted(self):
        url = reverse("admin:login")
        for _attempt in range(15):
            self.assertEqual(self.client.get(url).status_code, 200)


PROD_SECRET = "tést-only-" + "abcdefghijklmnopqrstuvwxyz0123456789" * 2  # module level: other test classes borrow _manage


# A complete SMTP setup with placeholder values (nothing is sent by `check`).
SMTP_ENV = {"EMAIL_HOST": "smtp.example.com", "EMAIL_HOST_USER": "sender@example.com", "EMAIL_HOST_PASSWORD": "placeholder",
            "DEFAULT_FROM_EMAIL": "sender@example.com", "SUPPORT_INBOX_EMAIL": "inbox@example.com"}

# Synthetic storage credentials: settings/presigning tests never contact this host.
S3_ENV = {"AWS_STORAGE_BUCKET_NAME": "test-bucket", "AWS_S3_REGION_NAME": "test-region",
          "AWS_S3_ENDPOINT_URL": "https://objects.example.invalid", "AWS_ACCESS_KEY_ID": "test-only-access",
          "AWS_SECRET_ACCESS_KEY": "test-only-storage-secret"}


class ProductionSettingsTests(SimpleTestCase):
    """Prod settings and check --deploy."""
    # Run a management command with isolated production variables.
    def _manage(self, *args, **extra):
        from config.test_runner import run_isolated_python

        env = {"DJANGO_SETTINGS_MODULE": "config.settings.prod", "SECRET_KEY": PROD_SECRET,
               "BAN_HASH_KEY": "ban-only-" + "zyxwvutsrqponmlkjihgfedcba9876543210" * 2,
               "DATABASE_URL": "sqlite://:memory:", "ADMIN_URL": "staff-4f8k2/",
               "ALLOWED_HOSTS": "example.com", "LOG_DIR": str(settings.LOG_DIR), **S3_ENV, **extra}
        return run_isolated_python("import runpy; runpy.run_path('manage.py', run_name='__main__')", *args, **env)

    # Every cookie the site sets is HTTPS-only in production; session and language cookies are hidden from scripts.
    def test_cookies_are_secure_in_production(self):
        code = ("from django.conf import settings as s; print(s.SESSION_COOKIE_SECURE, s.CSRF_COOKIE_SECURE, "
                "s.LANGUAGE_COOKIE_SECURE, s.SESSION_COOKIE_HTTPONLY, s.LANGUAGE_COOKIE_HTTPONLY, "
                "s.LANGUAGE_COOKIE_SAMESITE, s.SECURE_SSL_REDIRECT, s.SECURE_PROXY_SSL_HEADER, s.X_FRAME_OPTIONS)")
        result = self._manage("shell", "-c", code, **SMTP_ENV)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("True True True True True Lax True ('HTTP_X_FORWARDED_PROTO', 'https') DENY", result.stdout)

    # Check there are no warnings with the full configuration.
    def test_check_deploy_has_no_warnings(self):
        result = self._manage("check", "--deploy", CLIENT_IP_HEADER="HTTP_X_FORWARDED_FOR", **SMTP_ENV)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("no issues", result.stdout + result.stderr)

    # Check the warning about the missing proxy address setting.
    def test_check_deploy_warns_when_the_client_ip_header_is_missing(self):
        result = self._manage("check", "--deploy", CLIENT_IP_HEADER="", **SMTP_ENV)
        self.assertEqual(result.returncode, 0, result.stderr)  # a warning: the site still starts, safely (REMOTE_ADDR)
        self.assertIn("config.W001", result.stdout + result.stderr)

    # Confirm the warning for incomplete SMTP.
    def test_production_without_smtp_warns_on_every_check(self):
        result = self._manage("check", **{key: "" for key in SMTP_ENV})
        self.assertEqual(result.returncode, 0, result.stderr)  # a warning, not an error: the site still starts
        self.assertIn("support.W001", result.stdout + result.stderr)

    # Refuse to start without a proper ban hash key.
    def test_production_refuses_to_start_without_a_proper_ban_hash_key(self):
        cases = {"missing": None, "empty": "", "too short": "short-key", "same as SECRET_KEY": PROD_SECRET}
        for label, value in cases.items():
            result = self._manage("check", BAN_HASH_KEY=value)
            self.assertNotEqual(result.returncode, 0, label)
            self.assertIn("BAN_HASH_KEY", result.stderr, label)
        ok = self._manage("shell", "-c", "from django.conf import settings as s; print(len(s.BAN_HASH_KEY))")
        self.assertEqual(ok.returncode, 0, ok.stderr)

    # Check that DEBUG is forced off in production.
    def test_debug_cannot_be_switched_on_in_production(self):
        result = self._manage("shell", "-c", "from django.conf import settings; print('DEBUG=%s' % settings.DEBUG)", DEBUG="true")
        self.assertIn("DEBUG=False", result.stdout)

    # Confirm a shared cache between web processes.
    def test_rate_limits_use_a_cache_shared_between_workers(self):
        result = self._manage("shell", "-c", "from django.conf import settings; print(settings.CACHES['default']['BACKEND'])")
        self.assertIn("DatabaseCache", result.stdout)


class JsonLoggingTests(SimpleTestCase):
    """JSON log to stdout."""
    # Check one JSON line where fields cannot be replaced through the address.
    def test_record_is_one_json_line_and_path_text_cannot_forge_fields(self):
        import json
        import logging

        from config.jsonlog import JsonFormatter

        evil = 'GET /x"}\n{"level": "CRITICAL", "message": "forged'
        record = logging.LogRecord("gunicorn.access", logging.INFO, "f.py", 1, "%s", (evil,), None)
        line = JsonFormatter().format(record)
        self.assertNotIn("\n", line)
        data = json.loads(line)
        self.assertEqual(data["level"], "INFO")
        self.assertEqual(data["message"], evil)

    # Confirm the exception in a structured log record.
    def test_exception_is_included(self):
        import json
        import logging
        import sys

        from config.jsonlog import JsonFormatter

        try:
            1 / 0
        except ZeroDivisionError:
            record = logging.LogRecord("app", logging.ERROR, "f.py", 1, "boom", (), sys.exc_info())
        data = json.loads(JsonFormatter().format(record))
        self.assertIn("ZeroDivisionError", data["exception"])

    # Confirm JSON to stdout and reuse of the database connection.
    def test_production_logs_json_to_stdout_and_keeps_db_connections_open(self):
        result = ProductionSettingsTests._manage(
            self, "shell", "-c",
            "import logging.config; from django.conf import settings as s; "
            "print(s.LOGGING['handlers']['stdout']['stream'], s.DATABASES['default']['CONN_MAX_AGE'], s.DATABASES['default']['CONN_HEALTH_CHECKS'])",
        )
        self.assertIn("ext://sys.stdout 60 True", result.stdout, result.stderr)

    # Check that fallback signing keys load from env.
    def test_secret_key_fallbacks_come_from_env(self):
        result = ProductionSettingsTests._manage(
            self, "shell", "-c", "from django.conf import settings as s; print(s.SECRET_KEY_FALLBACKS)",
            SECRET_KEY_FALLBACKS="old-one,older-one",
        )
        self.assertIn("['old-one', 'older-one']", result.stdout, result.stderr)


# ---------- Local development: one origin, no stale static files (redesign phase 1 fixes) ----------

class LocalhostRedirectTests(TestCase):
    """Redirecting 127.0.0.1 to localhost."""
    # Confirm the redirect middleware in dev.
    def test_middleware_is_on_in_dev_settings(self):
        self.assertEqual(settings.MIDDLEWARE[0], "config.middleware.LocalhostRedirectMiddleware")

    # Check the redirect from the IP keeps the path and parameters.
    @override_settings(DEBUG=True)
    def test_127_0_0_1_redirects_to_localhost_with_path_and_query(self):
        response = Client().get("/explore/?q=a%20b&sort=new", HTTP_HOST="127.0.0.1:8000")
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], "http://localhost:8000/explore/?q=a%20b&sort=new")

    # Confirm the local address of static files.
    @override_settings(DEBUG=True)
    def test_static_files_redirect_too(self):
        response = Client().get("/static/css/tokens.css", HTTP_HOST="127.0.0.1:8000")
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], "http://localhost:8000/static/css/tokens.css")

    # Check there is no redirect for localhost and similar domains.
    @override_settings(DEBUG=True)
    def test_localhost_and_lookalike_hosts_are_not_redirected(self):
        for host in ("localhost:8000", "127.0.0.10:8000", "127.0.0.1.evil.test"):
            response = Client().get("/static/css/tokens.css", HTTP_HOST=host)
            self.assertNotEqual(response.status_code, 302, host)

    # Check the redirect is off without DEBUG.
    def test_no_redirect_when_debug_is_off(self):
        response = Client().get("/", HTTP_HOST="127.0.0.1:8000")
        self.assertNotEqual(response.status_code, 302)

    # Confirm that the browser does not cache static files in dev.
    @override_settings(DEBUG=True)
    def test_static_files_are_not_cached_in_debug(self):
        response = Client().get("/static/css/tokens.css", HTTP_HOST="localhost:8000")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Cache-Control"], "no-cache")

    # Check there is no dev redirect and the cache switch-off in production.
    def test_production_settings_have_neither(self):
        result = ProductionSettingsTests._manage(
            self, "shell", "-c",
            "from django.conf import settings as s; "
            "print('LR' in str(s.MIDDLEWARE).replace('LocalhostRedirect', 'LR'), 'runserver_nostatic' in s.INSTALLED_APPS, "
            "hasattr(s, 'WHITENOISE_ADD_HEADERS_FUNCTION'))",
        )
        self.assertIn("False False False", result.stdout, result.stderr)


class ErrorPageTests(TestCase):
    """Error pages render without request context.

    The styled error pages render: 404 and 403 inside the site, 500, 400 and CSRF failure without any request context."""

    # Confirm the styled 404.
    def test_404_is_the_styled_page(self):
        with override_settings(DEBUG=False):
            response = self.client.get("/no-such-page/")
        self.assertEqual(response.status_code, 404)
        self.assertContains(response, "Page not found", status_code=404)
        self.assertContains(response, 'class="site-header', status_code=404)

    # Check that error pages are self-contained without context.
    def test_standalone_pages_need_no_context(self):
        for name in ("500", "400", "403_csrf"):
            html = render_to_string(f"{name}.html")
            self.assertIn("error-page", html, name)
            self.assertNotIn("<main id=", html, name)  # no site header, session or database needed

    # Check the 403 with the shared site shell.
    def test_403_renders_in_the_site(self):
        request = RequestFactory().get("/")
        request.user = AnonymousUser()
        html = render_to_string("403.html", request=request)
        self.assertIn("You cannot open this page", html)
