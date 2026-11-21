"""Variables for every template: the brand (`brand.<NAME>` from config/branding.py)."""
from types import SimpleNamespace

from django.conf import settings

from config import branding
from config.languages import document_alternates

# Built once: only the UPPERCASE names of branding.py become `brand.<NAME>` in templates.
_BRAND = SimpleNamespace(**{name: getattr(branding, name) for name in dir(branding) if name.isupper()})


# Add the brand and the email flag to every template.
def brand(request):
    """Add `brand` (name, domain, tagline, logos) to the context of every template.

    Also `email_notifications_enabled` (read on every request, so the flag never sticks): templates show anything
    about email settings only when it is on."""
    return {"brand": _BRAND, "document_languages": document_alternates(request.path_info), "email_notifications_enabled": settings.EMAIL_NOTIFICATIONS_ENABLED}
