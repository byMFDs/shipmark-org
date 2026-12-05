"""Load shared settings from Config Vars or use isolated defaults for local tests."""
import os
import sys
import tempfile
from datetime import timedelta
from pathlib import Path

import environ

BASE_DIR = Path(__file__).resolve().parent.parent.parent

TESTING = sys.argv[1:2] == ["test"]
env = environ.Env()
if TESTING and os.environ.get("DJANGO_SETTINGS_MODULE") == "config.settings.dev":
    # Use safe defaults even when local flags or service credentials are set.
    env.ENVIRON = {"DATABASE_URL": os.environ["DATABASE_URL"]} if "DATABASE_URL" in os.environ else {}
else:
    # Real environment variables take priority over the local file.
    environ.Env.read_env(BASE_DIR / ".env")

# Enable a feature only for one of the documented affirmative values.
def env_flag(name):
    return env.str(name, default="").strip().lower() in {"true", "1", "yes"}


# Empty here on purpose: dev.py supplies an insecure key, prod.py requires a real one.
SECRET_KEY = env.str("SECRET_KEY", default="")
DEBUG = env.bool("DEBUG", default=False)
ALLOWED_HOSTS = env.list("ALLOWED_HOSTS", default=[])
CSRF_TRUSTED_ORIGINS = env.list("CSRF_TRUSTED_ORIGINS", default=[])
# The public address of the site, used for everything shared outside it (embed snippets, Open Graph, canonical
# links, data export): config/site.py. Scheme + host, no trailing slash. dev.py and prod.py set the defaults.
SITE_URL = env.str("SITE_URL", default="").rstrip("/")

INSTALLED_APPS = [
    # Admin theme. Must come before django.contrib.admin so its templates win.
    "unfold",
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # sitemap.xml (pages/sitemaps.py). Needs no database table and not the "sites" app: URLs come from SITE_URL.
    "django.contrib.sitemaps",
    # GitHub sign-in (django-allauth). No "sites" app: the host comes from the request.
    "allauth",
    "allauth.account",
    "allauth.socialaccount",
    "allauth.socialaccount.providers.github",
    # Local apps
    "accounts",
    "projects",
    "verification",
    "social",
    "pages",
    "moderation",
    "news",
    # Always installed (its tables exist either way); COMMUNITY_ENABLED below decides whether anyone can reach it.
    "community",
    "support",
    # Owner insights (aggregated weekly counters) and email notifications (upgrade part 6).
    "insights",
    "emails",
    # Shipmark Pro subscriptions (upgrade part 7). Always installed; BILLING_ENABLED decides whether any of it shows.
    "billing",
    # Announcements from the team: one window, shown once per person (announcements/).
    "announcements",
    # Site check: scan a published project's verified site (SITE_CHECKS_ENABLED below decides whether it shows).
    "sitecheck",
]

MIDDLEWARE = [
    # First: every response gets an X-Request-ID, and every error log line carries the same id.
    "config.middleware.RequestIdMiddleware",
    "django.middleware.security.SecurityMiddleware",
    # Before sessions and CSRF: a flood of admin login attempts is refused early.
    "config.middleware.AdminLoginThrottleMiddleware",
    "config.middleware.SecurityHeadersMiddleware",
    # X-Robots-Tag: noindex for private pages, the admin and every error response.
    "config.robots.RobotsHeaderMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    # Needs request.user, so it sits after auth. Safe because URLs have no language prefix.
    "config.middleware.UserLocaleMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    # Return a localized 404 for disabled features before redirects or view checks.
    "billing.middleware.BillingAvailabilityMiddleware",
    "community.flags.CommunityAvailabilityMiddleware",
    # Asks for the new Terms after TERMS_VERSION is bumped. Needs request.user.
    "config.middleware.TermsAcceptanceMiddleware",
    # A ban ends the session and shows the ban page (expiry checked here, per request). Needs request.user.
    "moderation.middleware.BanMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "allauth.account.middleware.AccountMiddleware",
]

# Admin address, from env. Leading "/" is dropped, a trailing "/" is added. prod.py refuses "admin/".
ADMIN_URL = env.str("ADMIN_URL", default="admin/").strip().lstrip("/") or "admin/"
if ADMIN_URL and not ADMIN_URL.endswith("/"):
    ADMIN_URL += "/"

# --- Browser security headers (HSTS and secure cookies are in prod.py) ---
X_FRAME_OPTIONS = "DENY"
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
SECURE_REFERRER_POLICY = "same-origin"
SECURE_CONTENT_TYPE_NOSNIFF = True
# Templates have no inline scripts, styles or event handlers, so nothing needs 'unsafe-inline'.
# GitHub avatars are not shown (internal project notes: no remote images). If uploads move to a CDN, add its host to img-src.
CONTENT_SECURITY_POLICY = "; ".join([
    "default-src 'self'",
    "script-src 'self'",
    "style-src 'self'",
    "img-src 'self' data:",
    "font-src 'self'",
    "connect-src 'self'",
    "object-src 'none'",
    "base-uri 'self'",
    "frame-ancestors 'none'",
])
PERMISSIONS_POLICY = "camera=(), microphone=(), geolocation=(), payment=(), usb=()"

ROOT_URLCONF = "config.urls"
# Error pages (config/errors.py; handler400/403/404/500 are set in config/urls.py). Never Django's debug pages
# when DEBUG is off.
CSRF_FAILURE_VIEW = "config.errors.csrf_failure"

# Error log files (config/errorlog.py): errors.jsonl and notfound.jsonl, 5 MB x 5 each. Read with
# `python manage.py show_errors`. Tests write to a temporary folder, never to the project.
_test_directory = tempfile.TemporaryDirectory(prefix="shipmark-tests-") if TESTING else None
_test_root = Path(_test_directory.name) if _test_directory else None
LOG_DIR = _test_root / "logs" if TESTING else Path(env.str("LOG_DIR", default=str(BASE_DIR / "logs")))
from config.jsonlog import logging_config  # noqa: E402

# Development: only the files (Django's own console output stays as it is). prod.py adds JSON on stdout.
LOGGING = logging_config("WARNING", log_dir=LOG_DIR, stdout=False)
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "config.context_processors.brand",
                "moderation.context_processors.account",
                "billing.context_processors.billing",
            ],
        },
    },
]

# SQLite by default (dev). prod.py makes DATABASE_URL required (PostgreSQL).
DATABASES = {"default": env.db("DATABASE_URL", default=f"sqlite:///{BASE_DIR / 'db.sqlite3'}")}

AUTH_USER_MODEL = "accounts.User"

# ModelBackend stays for the admin (staff accounts made with createsuperuser).
# Everyone else signs in with GitHub only.
AUTHENTICATION_BACKENDS = [
    "django.contrib.auth.backends.ModelBackend",
    "allauth.account.auth_backends.AuthenticationBackend",
]

LOGIN_URL = "account_login"
LOGIN_REDIRECT_URL = "pages:landing"
LOGOUT_REDIRECT_URL = "pages:landing"

# Bump when the Terms change (use the date of the change). Saved on the user at signup
# (terms_version_accepted). After a bump every signed-in user is asked to accept again on their next visit
# (config.middleware.TermsAcceptanceMiddleware). Also update the date at the top of content/*/terms.md.
TERMS_VERSION = "2026-11-21"

# Moderation (/mod/). Moderators (moderator badge) stay within these limits; superusers have none and are the
# only ones who issue permanent sanctions, revoke, restore and purge. Every action needs a reason the user sees.
MODERATION_MAX_MUTE = timedelta(days=7)
MODERATION_MAX_BAN = timedelta(days=14)
MODERATION_ACTIONS_PER_HOUR = 30  # per moderator

# Community (/community/): threads, replies, images, upvotes. Off: every community route is a 404, no link is
# shown and no community code runs (data export and account deletion still cover rows that already exist).
# Off by default. Leave it off in production until moderators are ready (docs/COMMUNITY_PLAN.md).
# The admin's Site settings can override it (On / Off) without a deploy; only community.flags.enabled() decides.
COMMUNITY_ENABLED = env_flag("COMMUNITY_ENABLED")

# "<n> verified projects" in the header (pages/stats.py): published projects with at least one earned hallmark.
# Shown only once there are at least PUBLIC_VERIFIED_COUNT_MIN of them, so a young site shows nothing rather than a
# small number. Off in the test run (the extra queries every 5 minutes would make the exact query-count tests of
# other pages depend on the cache); the counter's own tests switch it on.
PUBLIC_VERIFIED_COUNT_MIN = env.int("PUBLIC_VERIFIED_COUNT_MIN", default=9)
PUBLIC_HEADER_STAT_ENABLED = not TESTING

# Who runs the site, as Privacy and Terms name it (content/*/privacy.md, terms.md: {{ legal_operator_name }} and
# {{ legal_contact_email }}, filled by pages/content.py). No personal name appears anywhere else on the site.
LEGAL_OPERATOR_NAME = env.str("LEGAL_OPERATOR_NAME", default="") or "Shipmark"
LEGAL_CONTACT_EMAIL = env.str("LEGAL_CONTACT_EMAIL", default="")  # empty: branding.CONTACT_EMAIL (pages/content.py)

# Secret for the ban-evasion hash of a GitHub id (moderation/bans.py). Its own key, not SECRET_KEY, so rotating
# SECRET_KEY cannot free banned people. Production requires it (prod.py); dev.py fills in an insecure default.
# Never rotate it while a ban is active: the hashes cannot be recomputed (the GitHub ids are not stored).
BAN_HASH_KEY = env.str("BAN_HASH_KEY", default="")

# --- django-allauth: GitHub is the only login method ---
GITHUB_CLIENT_ID = env.str("GITHUB_CLIENT_ID", default="")
GITHUB_CLIENT_SECRET = env.str("GITHUB_CLIENT_SECRET", default="")
GITHUB_OAUTH_CONFIGURED = bool(GITHUB_CLIENT_ID and GITHUB_CLIENT_SECRET)
# Optional server token for the repo check (public data only, no scopes). Raises GitHub's API
# limit from 60/hour per server IP to 5000/hour. We do not store users' own tokens.
GITHUB_API_TOKEN = env.str("GITHUB_API_TOKEN", default="")

# ---------- Proof rules (verification/) ----------
# Repo owner: when the oldest commit is this many days older than the repository on GitHub, the
# history was most likely made elsewhere and pushed (an import, or a copy). It is not refused, it
# waits for a manual review. Working locally for a while before the first push is common, hence
# the wide margin. Commit dates are written by the author, so this only catches careless copies.
TRUST_IMPORTED_HISTORY_DAYS = 90

# Repo owner is checked again (repo id, owner id, visibility, facts) when the last check is this old.
# reverify_repos runs daily from cron, so the work is spread over the week.
TRUST_REVERIFY_REPOS_DAYS = 7
# GitHub computes contributor statistics in the background (202). Ask again after this many hours.
TRUST_STATS_RETRY_HOURS = 20

# Live: bare addresses of hosting services where each user gets a subdomain. Nobody "controls"
# github.io itself, so it is refused with a clear message (yourname.github.io is fine).
# Compared without "www.". A Public Suffix List would be complete, but it is a new dependency.
TRUST_SHARED_HOST_APEXES = frozenset({
    "github.io", "githubusercontent.com", "gitlab.io", "vercel.app", "now.sh", "netlify.app", "netlify.com",
    "pages.dev", "workers.dev", "herokuapp.com", "onrender.com", "fly.dev", "railway.app", "glitch.me",
    "replit.app", "repl.co", "web.app", "firebaseapp.com", "azurewebsites.net", "appspot.com",
    "surge.sh", "deno.dev", "bitbucket.io", "codeberg.page", "neocities.org", "blogspot.com",
    "wordpress.com", "framer.website", "webflow.io", "carrd.co", "lovable.app", "bolt.new",
})

SOCIALACCOUNT_PROVIDERS = {
    "github": {
        # Only these two scopes. Never "repo" (internal project notes section 6).
        "SCOPE": ["read:user", "user:email"],
        "APPS": (
            [{"client_id": GITHUB_CLIENT_ID, "secret": GITHUB_CLIENT_SECRET}]
            if GITHUB_OAUTH_CONFIGURED
            else []
        ),
    },
}
SOCIALACCOUNT_ADAPTER = "accounts.adapters.SocialAccountAdapter"
ACCOUNT_ADAPTER = "accounts.adapters.AccountAdapter"
SOCIALACCOUNT_FORMS = {"signup": "accounts.forms.SignupConfirmForm"}
SOCIALACCOUNT_AUTO_SIGNUP = False  # always show the "confirm username + accept Terms" step
SOCIALACCOUNT_QUERY_EMAIL = True  # ask GitHub for the email list (private, never shown)
SOCIALACCOUNT_EMAIL_AUTHENTICATION = False  # never log in to an old account just by matching email
SOCIALACCOUNT_STORE_TOKENS = False  # we do not keep GitHub access tokens
SOCIALACCOUNT_LOGIN_ON_GET = False  # starting OAuth needs a POST (CSRF-protected)
# "email" is listed only because allauth's social form requires it; our form removes the field.
ACCOUNT_SIGNUP_FIELDS = ["username*", "email"]
ACCOUNT_EMAIL_VERIFICATION = "none"  # GitHub already verified it
ACCOUNT_USERNAME_MIN_LENGTH = 3

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# i18n: English is the source language. Russian requires an explicit choice (see internal project notes section 8).
LANGUAGE_CODE = "en"
LANGUAGES = [
    ("en", "English"),
    ("uk", "Українська"),
    ("pl", "Polski"),
    ("de", "Deutsch"),
    ("es", "Español"),
    ("fr", "Français"),
    ("pt-br", "Português (Brasil)"),
    ("ru", "Русский"),
]
LOCALE_PATHS = [BASE_DIR / "locale"]
LANGUAGE_COOKIE_AGE = 60 * 60 * 24 * 365
# Only the server reads the language cookie (no script does), so scripts cannot see it; it is not sent cross-site.
LANGUAGE_COOKIE_HTTPONLY = True
LANGUAGE_COOKIE_SAMESITE = "Lax"
CONTENT_DIR = BASE_DIR / "content"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True
# Our own English date format ("26 Nov 2026"); other languages keep Django's locale formats.
FORMAT_MODULE_PATH = ["config.formats"]

STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = None if TESTING else BASE_DIR / "staticfiles"
MEDIA_URL = "media/"
MEDIA_ROOT = _test_root / "media" if TESTING else BASE_DIR / "media"

# Support attachments: a PRIVATE folder, never under MEDIA_ROOT and never served by URL (support/storage.py).
# Staff download them through an authenticated view. To use a private S3 prefix instead, change only
# STORAGES["support"] (docs/DEPLOY_NOTES.md).
SUPPORT_ROOT = (_test_root / "support" if TESTING
                else Path(env.str("SUPPORT_ROOT", default=str(BASE_DIR / "private" / "support"))))
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    "support": {"BACKEND": "support.storage.PrivateStorage"},
}

# Email. One backend for everything: the support notice (support/notify.py) and, when EMAIL_NOTIFICATIONS_ENABLED is
# on, the emails to members (emails/: queued in EmailOutbox, sent by `send_email_queue`).
# EMAIL_PROVIDER picks the backend: resend | brevo | postmark | sendgrid (django-anymail, API key in EMAIL_API_KEY),
# smtp (EMAIL_HOST etc. below) or console (prints in the terminal). Empty: EMAIL_BACKEND as before (dev: console;
# prod.py: SMTP). docs/DEPLOY_NOTES.md, "Email".
EMAIL_PROVIDERS = {
    "resend": "anymail.backends.resend.EmailBackend",
    "brevo": "anymail.backends.brevo.EmailBackend",
    "postmark": "anymail.backends.postmark.EmailBackend",
    "sendgrid": "anymail.backends.sendgrid.EmailBackend",
    "smtp": "django.core.mail.backends.smtp.EmailBackend",
    "console": "django.core.mail.backends.console.EmailBackend",
}
EMAIL_PROVIDER = env.str("EMAIL_PROVIDER", default="").strip().lower()
if EMAIL_PROVIDER and EMAIL_PROVIDER not in EMAIL_PROVIDERS:
    from django.core.exceptions import ImproperlyConfigured

    raise ImproperlyConfigured(f"EMAIL_PROVIDER must be one of {', '.join(EMAIL_PROVIDERS)} (got {EMAIL_PROVIDER!r}).")
EMAIL_BACKEND = (EMAIL_PROVIDERS[EMAIL_PROVIDER] if EMAIL_PROVIDER
                 else env.str("EMAIL_BACKEND", default="django.core.mail.backends.console.EmailBackend"))
# The provider's API key (never printed). Anymail reads it under the provider's own name.
EMAIL_API_KEY = env.str("EMAIL_API_KEY", default="")
ANYMAIL = {
    "RESEND_API_KEY": EMAIL_API_KEY,
    "BREVO_API_KEY": EMAIL_API_KEY,
    "POSTMARK_SERVER_TOKEN": EMAIL_API_KEY,
    "SENDGRID_API_KEY": EMAIL_API_KEY,
}
# Bounce and complaint webhooks (anymail tracking) at /email/webhooks/<provider>/tracking/, protected by HTTP basic
# auth with this "user:password". Empty: the webhook routes do not exist (404).
ANYMAIL_WEBHOOK_SECRET = env.str("ANYMAIL_WEBHOOK_SECRET", default="")
if ANYMAIL_WEBHOOK_SECRET:
    ANYMAIL["WEBHOOK_SECRET"] = ANYMAIL_WEBHOOK_SECRET
RESEND_WEBHOOK_SIGNING_SECRET = env.str("RESEND_WEBHOOK_SIGNING_SECRET", default="")
SENDGRID_TRACKING_WEBHOOK_VERIFICATION_KEY = env.str("SENDGRID_TRACKING_WEBHOOK_VERIFICATION_KEY", default="")
if SENDGRID_TRACKING_WEBHOOK_VERIFICATION_KEY:
    ANYMAIL["SENDGRID_TRACKING_WEBHOOK_VERIFICATION_KEY"] = SENDGRID_TRACKING_WEBHOOK_VERIFICATION_KEY
# Emails to members: project alerts, new followers, the weekly digest. Off: no email to anyone but the support inbox,
# no email settings on the site, nothing is queued (the support notice does not depend on this flag).
EMAIL_NOTIFICATIONS_ENABLED = env.bool("EMAIL_NOTIFICATIONS_ENABLED", default=False)
EMAIL_HOST = env.str("EMAIL_HOST", default="localhost")
EMAIL_PORT = env.int("EMAIL_PORT", default=587)
EMAIL_HOST_USER = env.str("EMAIL_HOST_USER", default="")
EMAIL_HOST_PASSWORD = env.str("EMAIL_HOST_PASSWORD", default="")
EMAIL_USE_TLS = env.bool("EMAIL_USE_TLS", default=True)
EMAIL_TIMEOUT = 10
DEFAULT_FROM_EMAIL = env.str("DEFAULT_FROM_EMAIL", default="") or EMAIL_HOST_USER or "webmaster@localhost"
SERVER_EMAIL = DEFAULT_FROM_EMAIL
# Where new support messages are announced. Empty: no email, messages wait in the admin inbox.
SUPPORT_INBOX_EMAIL = env.str("SUPPORT_INBOX_EMAIL", default="")
# The request header that holds the visitor's address as the reverse proxy sets it (support/antispam.client_ip).
# Heroku: HTTP_X_FORWARDED_FOR (the router APPENDS the real address, so the rightmost entry is trusted and anything
# the client put on the left is ignored). nginx with `proxy_set_header X-Real-IP $remote_addr;`: HTTP_X_REAL_IP.
# Empty: REMOTE_ADDR only (safe when nothing is in front of the app; behind a proxy every visitor would share one
# rate limit, so production warns, config.W001). Used only for salted, cache-only hashes of rate limits; never stored.
CLIENT_IP_HEADER = env.str("CLIENT_IP_HEADER", default="")
# How many proxies of our own append to X-Forwarded-For (Heroku router: 1). The client is that many entries from the
# right. Raise it only when another proxy you control (not Cloudflare in DNS-only mode) sits in front of Heroku.
TRUSTED_PROXY_COUNT = max(1, env.int("TRUSTED_PROXY_COUNT", default=1))

# ---------- Shipmark Pro (billing/, upgrade part 7) ----------
# Off: no route answers (404), no link, word or price about Pro anywhere on the site, provider code is never imported
# and nothing talks to a payment provider. Only billing.flags.enabled() reads these (a test checks).
BILLING_ENABLED = env_flag("BILLING_ENABLED")
# Buying is closed until this is switched on explicitly (every environment, dev included): while it is off, every Buy /
# Get Pro / See Pro button and the checkout address lead to "Subscriptions are coming soon".
BILLING_CHECKOUT_OPEN = env_flag("BILLING_CHECKOUT_OPEN")
# Site check (sitecheck/): a passive scan of a published project's verified live site. Off by default: while off the
# project page shows nothing and every site-check URL answers 404. See docs/SITE_CHECKS.md.
SITE_CHECKS_ENABLED = env.bool("SITE_CHECKS_ENABLED", default=False)
# stripe | paddle (production) or fake (local only: DEBUG must be on; a pretend checkout on this site, no keys).
BILLING_PROVIDER = env.str("BILLING_PROVIDER", default="stripe").strip().lower()
# The currency new prices are created in when a plan does not name one (ISO 4217, lowercase as Stripe expects).
BILLING_CURRENCY = env.str("BILLING_CURRENCY", default="usd").strip().lower()
# Secrets: only from the environment, never logged or shown.
STRIPE_SECRET_KEY = env.str("STRIPE_SECRET_KEY", default="")
STRIPE_WEBHOOK_SECRET = env.str("STRIPE_WEBHOOK_SECRET", default="")
STRIPE_AUTOMATIC_TAX = env.bool("STRIPE_AUTOMATIC_TAX", default=False)
PADDLE_API_KEY = env.str("PADDLE_API_KEY", default="")
PADDLE_WEBHOOK_SECRET = env.str("PADDLE_WEBHOOK_SECRET", default="")
PADDLE_ENVIRONMENT = env.str("PADDLE_ENVIRONMENT", default="sandbox").strip().lower()  # sandbox | production
PADDLE_CHECKOUT_URL = env.str("PADDLE_CHECKOUT_URL", default="").strip()
# Days of Pro after a failed payment while the provider retries the card (past_due).
BILLING_GRACE_DAYS = max(0, env.int("BILLING_GRACE_DAYS", default=7))
# Every Pro tool (insights history, 10 pins, accents, portfolio PDF, badge styles) free for every signed-in person.
# On unless set to false/0/no. Read only by accounts.features.pro_features_open(); the Pro mark still needs a purchase.
PRO_FEATURES_FOR_ALL = env.str("PRO_FEATURES_FOR_ALL", default="true").strip().lower() not in {"false", "0", "no", "off"}
# Refund rules shown in Terms when billing is on. Empty: content/<lang>/_refund-policy.md (edit that file instead).
LEGAL_REFUND_POLICY_TEXT = env.str("LEGAL_REFUND_POLICY_TEXT", default="")

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# --- Admin look (django-unfold). Name and logo from branding.py; colours mirror tokens.css (admin-palette.css). ---
from config import branding  # noqa: E402
from django.templatetags.static import static  # noqa: E402
from django.urls import reverse_lazy  # noqa: E402
from django.utils.translation import gettext_lazy as _  # noqa: E402

UNFOLD = {
    "SITE_TITLE": branding.SITE_NAME,
    "SITE_HEADER": branding.SITE_NAME,
    "SITE_SUBHEADER": _("Admin"),
    "SITE_URL": "/",
    "SITE_ICON": {
        "light": lambda request: static(branding.LOGO_MARK),
        "dark": lambda request: static(branding.LOGO_MARK_DARK),
    },
    "SITE_LOGO": {
        "light": lambda request: static(branding.LOGO),
        "dark": lambda request: static(branding.LOGO_DARK),
    },
    "SITE_FAVICONS": [{"rel": "icon", "sizes": "32x32", "type": "image/png", "href": lambda request: static("brand/favicon.png")}],
    "SHOW_HISTORY": True,
    "SHOW_VIEW_ON_SITE": True,
    "BORDER_RADIUS": "8px",  # fields and buttons, as on the site (tokens.css --radius-field); cards get 14px in admin-palette.css
    # Palette-only admin styles (light and graphite dark, the site's tokens); no behaviour or template changes.
    # Load the shared action colours before applying the admin styles.
    "STYLES": [lambda request: static("css/tokens.css"), lambda request: static("css/admin-palette.css")],
    "COLORS": {
        # One scale for both themes, light to dark: the site's paper, hairline and muted tones, then the graphite
        # levels of the dark theme (900 surface, 950 page). admin-palette.css maps the roles on top of it.
        "base": {
            "50": "#F5F5F3",
            "100": "#EDEDEB",
            "200": "#E2E2DE",
            "300": "#A6A6A8",
            "400": "#76767A",
            "500": "#56565A",
            "600": "#3A3A3C",
            "700": "#3B3B3B",
            "800": "#2A2A2A",
            "900": "#1F1F1F",
            "950": "#121212",
        },
        # Lime is the only action colour (with ink text, admin-palette.css); neutral ink for the deeper steps.
        "primary": {
            "50": "#B6FF3B",
            "100": "#B6FF3B",
            "200": "#B6FF3B",
            "300": "#B6FF3B",
            "400": "#B6FF3B",
            "500": "#3A3A3C",
            "600": "#3A3A3C",
            "700": "#141414",
            "800": "#141414",
            "900": "#141414",
            "950": "#141414",
        },
    },
    "DASHBOARD_CALLBACK": "moderation.dashboard.dashboard_callback",
    "SIDEBAR": {
        "show_search": True,
        "show_all_applications": False,
        "navigation": [
            {
                "title": _("Users"),
                "items": [
                    {"title": _("Users"), "icon": "person", "link": reverse_lazy("admin:accounts_user_changelist")},
                    {"title": _("Badges"), "icon": "verified", "link": reverse_lazy("admin:accounts_userbadge_changelist")},
                ],
            },
            {
                "title": _("Projects"),
                "items": [
                    {"title": _("Projects"), "icon": "deployed_code", "link": reverse_lazy("admin:projects_project_changelist")},
                    {"title": _("Build log"), "icon": "history_edu", "link": reverse_lazy("admin:projects_buildlogentry_changelist")},
                    {"title": _("Tags"), "icon": "sell", "link": reverse_lazy("admin:projects_tag_changelist")},
                    {"title": _("Tools"), "icon": "build", "link": reverse_lazy("admin:projects_tool_changelist")},
                ],
            },
            {
                "title": _("Verification"),
                "items": [
                    {"title": _("Review queue"), "icon": "fact_check", "link": reverse_lazy("admin:verification_reporeview_changelist"),
                     "badge": "verification.review.review_queue_badge"},
                    {"title": _("Repositories"), "icon": "code", "link": reverse_lazy("admin:verification_repolink_changelist")},
                    {"title": _("Domains"), "icon": "dns", "link": reverse_lazy("admin:verification_domainverification_changelist")},
                    {"title": _("Uptime checks"), "icon": "monitor_heart", "link": reverse_lazy("admin:verification_uptimecheck_changelist")},
                    {"title": _("Blocked repos and domains"), "icon": "block", "link": reverse_lazy("admin:verification_block_changelist")},
                ],
            },
            {
                "title": _("Moderation"),
                "items": [
                    {"title": _("Reports"), "icon": "flag", "link": reverse_lazy("admin:moderation_report_changelist"),
                     "badge": "moderation.dashboard.open_reports_badge"},
                    {"title": _("Sanctions"), "icon": "gavel", "link": reverse_lazy("admin:moderation_sanction_changelist")},
                    {"title": _("Removed projects"), "icon": "delete_sweep",
                     "link": reverse_lazy("admin:projects_project_changelist", query={"status__exact": "removed"})},
                    {"title": _("Notices"), "icon": "notifications", "link": reverse_lazy("admin:moderation_notice_changelist")},
                    {"title": _("Follows"), "icon": "group_add", "link": reverse_lazy("admin:social_follow_changelist")},
                    {"title": _("Likes"), "icon": "favorite", "link": reverse_lazy("admin:social_like_changelist")},
                ],
            },
            {
                "title": _("Community"),
                "items": [
                    {"title": _("Boards"), "icon": "forum", "link": reverse_lazy("admin:community_board_changelist")},
                    {"title": _("Threads"), "icon": "chat", "link": reverse_lazy("admin:community_thread_changelist")},
                    {"title": _("Replies"), "icon": "reply", "link": reverse_lazy("admin:community_reply_changelist")},
                    {"title": _("Images"), "icon": "image", "link": reverse_lazy("admin:community_communityimage_changelist")},
                ],
            },
            {
                # Local development only, superusers only (community/testdata_tools.py): hidden everywhere else.
                "title": _("Test data"),
                "items": [
                    {"title": _("Test users"), "icon": "science", "link": reverse_lazy("admin:community_testaccount_changelist"),
                     "permission": "community.testdata_tools.sidebar_permission"},
                    {"title": _("Test threads"), "icon": "chat", "link": reverse_lazy("admin:community_testthread_changelist"),
                     "permission": "community.testdata_tools.sidebar_permission"},
                    {"title": _("Test replies"), "icon": "reply", "link": reverse_lazy("admin:community_testreply_changelist"),
                     "permission": "community.testdata_tools.sidebar_permission"},
                ],
            },
            {
                "title": _("Support"),
                "items": [
                    {"title": _("Inbox"), "icon": "mail", "link": reverse_lazy("admin:support_supportmessage_changelist"),
                     "badge": "support.admin.unread_badge", "permission": "support.admin.can_view_inbox"},
                ],
            },
            {
                "title": _("News"),
                "items": [
                    {"title": _("News posts"), "icon": "campaign", "link": reverse_lazy("admin:news_newspost_changelist")},
                    {"title": _("Announcements"), "icon": "notifications_active",
                     "link": reverse_lazy("admin:announcements_announcement_changelist")},
                ],
            },
            {
                # Email queue, digest log and people's email settings (read only); owner insights as aggregates only.
                "title": _("Email & insights"),
                "items": [
                    {"title": _("Email queue"), "icon": "outgoing_mail", "link": reverse_lazy("admin:emails_emailoutbox_changelist")},
                    {"title": _("Digest log"), "icon": "event_note", "link": reverse_lazy("admin:emails_digestlog_changelist")},
                    {"title": _("Email settings"), "icon": "mark_email_read", "link": reverse_lazy("admin:emails_emailpreferences_changelist")},
                    {"title": _("Insight counters"), "icon": "query_stats", "link": reverse_lazy("admin:insights_insightcounter_changelist")},
                ],
            },
            {
                # Shipmark Pro (billing/admin.py): superusers only while billing is enabled.
                "title": _("Billing"),
                "items": [
                    {"title": _("Plans"), "icon": "sell", "link": reverse_lazy("admin:billing_plan_changelist"),
                     "permission": "billing.admin.sidebar_permission"},
                    {"title": _("Subscriptions"), "icon": "card_membership",
                     "link": reverse_lazy("admin:billing_subscription_changelist"),
                     "permission": "billing.admin.sidebar_permission"},
                    {"title": _("Billing events"), "icon": "webhook",
                     "link": reverse_lazy("admin:billing_billingevent_changelist"),
                     "permission": "billing.admin.sidebar_permission"},
                    {"title": _("Webhook health"), "icon": "monitor_heart",
                     "link": reverse_lazy("admin:billing_billingevent_webhook_health"),
                     "permission": "billing.admin.sidebar_permission"},
                ],
            },
            {
                # Superusers only (pages/admin.py): switches that change the site without a deploy (Community today).
                "title": _("Site"),
                "items": [
                    {"title": _("Site settings"), "icon": "tune", "link": reverse_lazy("admin:pages_sitesettings_changelist"),
                     "permission": "pages.admin.superuser_only"},
                ],
            },
            {
                "title": _("Audit log"),
                "items": [
                    {"title": _("Audit log"), "icon": "receipt_long", "link": reverse_lazy("admin:moderation_auditlog_changelist")},
                ],
            },
        ],
    },
}

# Explicit opt-in for superuser-only synthetic data administration, including production.
TEST_DATA_ADMIN_ENABLED = env.bool("TEST_DATA_ADMIN_ENABLED", default=False)

# Our test runner reports failures as text, so `manage.py test --parallel` never stops on an unpicklable traceback.
TEST_RUNNER = "config.test_runner.ShipmarkTestRunner"
