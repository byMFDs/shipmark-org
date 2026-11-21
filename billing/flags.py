"""The single answer to "is Shipmark Pro on": the flag, the provider and its settings.

Nothing else reads BILLING_ENABLED or BILLING_PROVIDER (a test checks). Off means: every billing route is a 404, no
link or word about Pro is shown, `can_use` gives nobody a Pro feature and no provider module is imported.
The pretend provider `fake` works only with DEBUG on, so it can never take a real visitor through a fake checkout.
"""
from django.conf import settings

PROVIDERS = ("stripe", "paddle", "fake")


# Provider name from the settings, or "" if it is unknown or fake without DEBUG.
def provider_name():
    name = (settings.BILLING_PROVIDER or "").strip().lower()
    if name not in PROVIDERS:
        return ""
    if name == "fake" and not settings.DEBUG:
        return ""
    return name


# Whether subscriptions are on for the site: the flag and a known provider.
def enabled():
    return bool(settings.BILLING_ENABLED) and bool(provider_name())
