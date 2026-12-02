"""The SITE_CHECKS_ENABLED feature flag: while it is off the UI is hidden and every URL answers 404."""
from functools import wraps

from django.conf import settings
from django.http import Http404


# Whether the site check feature is switched on (environment variable SITE_CHECKS_ENABLED, off by default).
def enabled():
    return bool(getattr(settings, "SITE_CHECKS_ENABLED", False))


# Decorator: 404 for everyone (also anonymous visitors) while the feature is off. Put it outermost on every view.
def feature_required(view):
    # Refuse the request before any other check runs.
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not enabled():
            raise Http404
        return view(request, *args, **kwargs)
    return wrapper
