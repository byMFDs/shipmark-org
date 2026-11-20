"""Перемикач Community: вимкнено — кожен маршрут спільноти дає 404 і жодного посилання на неї.

The community switch. Off: every community route is a 404 and nothing links to it.
Who decides: the admin's Site settings (pages.models.SiteSettings: On / Off), and while it says "Follow the
environment" (the default, also with no row at all) the COMMUNITY_ENABLED variable, as before.
Everything that asks "is the community on?" calls enabled(); nothing reads the setting directly
(pages/test_site_settings.py checks that)."""
from functools import wraps

from django.conf import settings
from django.http import Http404


def enabled():
    """Чи увімкнено Community: перемикач в адмінці, а в режимі «env» — змінна оточення COMMUNITY_ENABLED."""
    from pages.models import community_mode  # here: other apps import this module while the models still load

    mode = community_mode()
    if mode == "on":
        return True
    if mode == "off":
        return False
    return env_enabled()


def env_enabled():
    """Що каже змінна оточення COMMUNITY_ENABLED (для режиму «env» і підказки в адмінці)."""
    return bool(getattr(settings, "COMMUNITY_ENABLED", False))


def community_view(view):
    """Декоратор кожного view спільноти: 404, коли спільноту вимкнено.

    First decorator of every community view (also the report and /mod/ routes for threads and replies)."""
    # 404 замість view, поки спільноту вимкнено.
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not enabled():
            raise Http404
        return view(request, *args, **kwargs)
    return wrapper
