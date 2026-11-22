"""The Community switch: when off, every community route gives 404 and there is no link to it.

The community switch. Off: every community route is a 404 and nothing links to it.
Who decides: the admin's Site settings (pages.models.SiteSettings: On / Off), and while it says "Follow the
environment" (the default, also with no row at all) the COMMUNITY_ENABLED variable, as before.
Everything that asks "is the community on?" calls enabled(); nothing reads the setting directly
(pages/test_site_settings.py checks that)."""
from functools import wraps

from django.conf import settings
from django.http import Http404


def enabled():
    """Whether Community is on: the admin switch, and in "env" mode the COMMUNITY_ENABLED environment variable."""
    from pages.models import community_mode  # here: other apps import this module while the models still load

    mode = community_mode()
    if mode == "on":
        return True
    if mode == "off":
        return False
    return env_enabled()


def env_enabled():
    """What the COMMUNITY_ENABLED environment variable says (for "env" mode and the admin hint)."""
    return bool(getattr(settings, "COMMUNITY_ENABLED", False))


# Hide disabled community routes before redirects or view checks.
class CommunityAvailabilityMiddleware:
    prefixes = ("/community/", "/report/thread/", "/report/reply/", "/mod/act/thread/", "/mod/act/reply/")

    # Keep the next middleware or view to call for available routes.
    def __init__(self, get_response):
        self.get_response = get_response

    # Return 404 on every disabled community route, including write requests.
    def __call__(self, request):
        path = request.path_info.rstrip("/") + "/"
        if path.startswith(self.prefixes) and not enabled():
            raise Http404
        return self.get_response(request)


def community_view(view):
    """Decorator for every community view: 404 while the community is off.

    First decorator of every community view (also the report and /mod/ routes for threads and replies)."""
    # 404 instead of the view while the community is off.
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not enabled():
            raise Http404
        return view(request, *args, **kwargs)
    return wrapper
