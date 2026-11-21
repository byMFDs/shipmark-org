"""Наші middleware: id запиту, localhost, мова, умови, заголовки безпеки, захист входу в адмінку."""
import hashlib
import re
import secrets

from django.conf import settings
from django.http import HttpResponse, HttpResponseRedirect
from django.middleware.locale import LocaleMiddleware
from django.shortcuts import redirect
from django.urls import reverse
from django.utils import translation
from django.utils.translation.trans_real import parse_accept_lang_header
from django.utils.http import urlencode
from support.antispam import client_ip, ip_key

from .errorlog import current_request
from .languages import DOCUMENT_PATHS
from .ratelimit import is_limited


BADGE_PREFIX = "/badge/"


# Короткий випадковий id кожного запиту (заголовок X-Request-ID, журнал, сторінки помилок).
class RequestIdMiddleware:
    """Короткий випадковий id кожного запиту (заголовок X-Request-ID, журнал, сторінки помилок).

    A short random id per request: `request.request_id`, the X-Request-ID response header, the
    "Reference" on the 500/403/CSRF pages and the `request_id` of every error log line (config/errorlog.py).

    Always made here, never taken from the client: a visitor cannot plant an id in our logs.
    """

    # Запам’ятовує наступний обробник запиту.
    def __init__(self, get_response):
        self.get_response = get_response

    # Присвоює запиту ідентифікатор і повертає його в заголовку.
    def __call__(self, request):
        request.request_id = secrets.token_hex(4)
        token = current_request.set(request)
        try:
            response = self.get_response(request)
        finally:
            current_request.reset(token)
        response.headers["X-Request-ID"] = request.request_id
        return response


# У розробці перенаправляє 127.0.0.1 на localhost.
class LocalhostRedirectMiddleware:
    """У розробці перенаправляє 127.0.0.1 на localhost.

    Development only (listed in settings/dev.py): http://127.0.0.1:8000/x?y -> http://localhost:8000/x?y.

    A browser keeps its cache, localStorage (theme) and cookies (session, language) per origin, so the two
    addresses can show different things; and the GitHub OAuth app knows only the localhost callback.
    """

    HOST = re.compile(r"127\.0\.0\.1(:\d{1,5})?")

    # Запам’ятовує наступний обробник запиту.
    def __init__(self, get_response):
        self.get_response = get_response

    # Перенаправляє локальний GET на звичайну адресу розробки.
    def __call__(self, request):
        if settings.DEBUG:
            # Raw header, not get_host(): nothing here is trusted, it only has to match exactly.
            match = self.HOST.fullmatch(request.META.get("HTTP_HOST", ""))
            if match:
                port = match.group(1) or ""
                return HttpResponseRedirect(f"{request.scheme}://localhost{port}{request.get_full_path()}")
        return self.get_response(request)


# Мова: збережена в акаунті, потім cookie, потім браузер, потім англійська.
class UserLocaleMiddleware(LocaleMiddleware):
    """Мова: збережена в акаунті, потім cookie, потім браузер, потім англійська.

    Language order (internal project notes section 8): saved user preference, then language cookie,
    then the browser's Accept-Language, then English.

    Django's LocaleMiddleware already does the last three, in that order.
    We only put the signed-in user's saved preference in front.

    After the response the thread gets back the language it had before the request. Django's LocaleMiddleware leaves
    the request's language active, so code that ran later in the same thread (in tests: the next test, reading English
    outside a request) saw "uk" or "pt-br" depending on which test ran before it.
    """

    async_capable = False  # __call__ below restores the language after a sync request; the site runs on WSGI

    # Застосовує локаль і відкриває контекст налаштувань для запиту.
    def __call__(self, request):
        previous = translation.get_language()
        try:
            return super().__call__(request)
        finally:
            if previous:
                translation.activate(previous)
            else:
                translation.deactivate_all()

    # Вмикає мову запиту.
    def process_request(self, request):
        """Вмикає мову запиту; бейджі завжди англійською."""
        if request.path_info.startswith(BADGE_PREFIX):
            # Badges are English and identical for everyone. Not reading the user or the language
            # cookie keeps `Vary: Cookie` and `Vary: Accept-Language` off the response, so caches can share it.
            translation.activate("en")
            request.LANGUAGE_CODE = "en"
            return
        user = getattr(request, "user", None)
        saved = user.preferred_language if user is not None and user.is_authenticated else ""
        if saved in dict(settings.LANGUAGES):
            translation.activate(saved)
            request.LANGUAGE_CODE = translation.get_language()
            request.saved_language = saved
            return
        document = request.GET.get("lang") if request.method in ("GET", "HEAD") and request.path_info in DOCUMENT_PATHS else None
        cookie = request.COOKIES.get(settings.LANGUAGE_COOKIE_NAME, "")
        if document in dict(settings.LANGUAGES) and cookie not in dict(settings.LANGUAGES):
            translation.activate(document)
            request.LANGUAGE_CODE = translation.get_language()
            return
        super().process_request(request)
        if request.LANGUAGE_CODE == "ru" and cookie.lower().split("-")[0] != "ru":
            # Skip Russian in the browser list and retain the other languages in preference order.
            selected = settings.LANGUAGE_CODE
            for code, weight in parse_accept_lang_header(request.META.get("HTTP_ACCEPT_LANGUAGE", "")):
                if code == "*":
                    break
                if not weight or code.split("-")[0] == "ru":
                    continue
                try:
                    selected = translation.get_supported_language_variant(code)
                    break
                except LookupError:
                    continue
            translation.activate(selected)
            request.LANGUAGE_CODE = translation.get_language()

    # Тримає cookie мови рівним збереженій мові акаунта.
    def process_response(self, request, response):
        """Тримає cookie мови рівним збереженій мові акаунта."""
        if request.path_info.startswith(BADGE_PREFIX):
            return response
        response = super().process_response(request, response)
        # Keep the language cookie equal to the saved preference (also set at sign-in, see AccountAdapter.post_login),
        # so pages and messages stay in the same language after signing out. Written only when it differs.
        saved = getattr(request, "saved_language", "")
        if saved and request.COOKIES.get(settings.LANGUAGE_COOKIE_NAME) != saved:
            set_language_cookie(response, saved)
        return response


# Пише cookie мови так само, як Django.
def set_language_cookie(response, code):
    """Пише cookie мови так само, як Django.

    The same cookie Django's set_language view writes."""
    response.set_cookie(
        settings.LANGUAGE_COOKIE_NAME, code,
        max_age=settings.LANGUAGE_COOKIE_AGE, path=settings.LANGUAGE_COOKIE_PATH, domain=settings.LANGUAGE_COOKIE_DOMAIN,
        secure=settings.LANGUAGE_COOKIE_SECURE, httponly=settings.LANGUAGE_COOKIE_HTTPONLY,
        samesite=settings.LANGUAGE_COOKIE_SAMESITE,
    )


# Відправляє людей зі старою згодою на сторінку нових умов.
class TermsAcceptanceMiddleware:
    """Відправляє людей зі старою згодою на сторінку нових умов.

    Signed-in users who accepted an older Terms version are sent to the "accept the new Terms" page.

    Bump settings.TERMS_VERSION to ask everyone again. Users with no accepted version at all were not
    created by the signup step (e.g. `createsuperuser` staff) and are not asked.
    A few paths stay open so the user can still read the texts, sign out, export or delete the account.
    """

    OPEN_URL_NAMES = ("accounts:accept_terms", "accounts:export", "accounts:delete", "account_logout", "set_language",
                      "billing:settings", "billing:portal", "billing:cancel")
    OPEN_PREFIXES = ("/legal/", "/static/", "/media/", BADGE_PREFIX, "/accounts/", "/support/", "/billing/webhook/")

    # Запам’ятовує наступний обробник запиту.
    def __init__(self, get_response):
        self.get_response = get_response
        self._open_paths = None

    # Перевіряє версію прийнятих Умов перед показом сторінки.
    def __call__(self, request):
        # The path first: reading request.user touches the session and would add `Vary: Cookie` to badges.
        if self._is_open(request.path_info):
            return self.get_response(request)
        user = getattr(request, "user", None)
        if (
            user is not None and user.is_authenticated
            and user.terms_version_accepted
            and user.terms_version_accepted != settings.TERMS_VERSION
        ):
            url = reverse("accounts:accept_terms")
            if request.method in ("GET", "HEAD"):
                url += "?" + urlencode({"next": request.get_full_path()})
            return redirect(url)
        return self.get_response(request)

    # Адреси, відкриті без нової згоди.
    def _is_open(self, path):
        """Адреси, відкриті без нової згоди."""
        if self._open_paths is None:  # reversed on first use: URLconf is not loaded when middleware is built
            self._open_paths = {reverse(name) for name in self.OPEN_URL_NAMES}
        return (
            path in self._open_paths
            or path.startswith(self.OPEN_PREFIXES)
            or path.startswith("/" + settings.ADMIN_URL)
        )


# Додає Content-Security-Policy і Permissions-Policy.
class SecurityHeadersMiddleware:
    """Додає Content-Security-Policy і Permissions-Policy.

    Adds Content-Security-Policy and Permissions-Policy to every page.

    The site uses the full policy. The Unfold admin uses inline styles and Alpine expressions,
    so it gets the shared restrictions on document embeds, forms and base URLs. A policy set by the view wins.
    """

    ADMIN_CSP = "object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'"

    # Запам’ятовує наступний обробник запиту.
    def __init__(self, get_response):
        self.get_response = get_response

    # Встановлює політики браузера для відповіді сайту.
    def __call__(self, request):
        response = self.get_response(request)
        if request.path_info.startswith("/" + settings.ADMIN_URL):
            response.headers.setdefault("Content-Security-Policy", self.ADMIN_CSP)
        else:
            if settings.CONTENT_SECURITY_POLICY:
                response.headers.setdefault("Content-Security-Policy", settings.CONTENT_SECURITY_POLICY)
        response.headers.setdefault("Permissions-Policy", settings.PERMISSIONS_POLICY)
        return response


# Обмежує спроби входу в адмінку за обліковим записом і адресою клієнта.
class AdminLoginThrottleMiddleware:
    """Лімітує вхід за ім'ям та солоним хешем адреси від довіреного проксі."""

    LIMIT, WINDOW = 10, 15 * 60
    IP_LIMIT = 40

    # Запам’ятовує наступний обробник запиту.
    def __init__(self, get_response):
        self.get_response = get_response

    # Обмежує частоту повторних входів до адмінки.
    def __call__(self, request):
        if request.method == "POST" and request.path_info == f"/{settings.ADMIN_URL}login/":
            username = request.POST.get("username", "").strip().lower()
            key = hashlib.sha256(username.encode()).hexdigest()[:32]  # the cache never sees the name itself
            if (is_limited("admin_login_ip", ip_key(client_ip(request)), limit=self.IP_LIMIT, window=self.WINDOW)
                    or is_limited("admin_login", key, limit=self.LIMIT, window=self.WINDOW)):
                return HttpResponse("Too many sign-in attempts. Try again in a few minutes.", status=429,
                                    content_type="text/plain; charset=utf-8")
        return self.get_response(request)
