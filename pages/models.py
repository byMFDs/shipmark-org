"""Site settings that a superuser changes in the admin without a deploy (for now, the Community switch).

Site settings changed in the admin, without a deploy. One row (pk 1). Today it holds one switch: whether the
community is on. "Follow the environment" (the default, and what happens while the row does not exist) keeps the
COMMUNITY_ENABLED variable in charge, so an empty database behaves exactly as before.

The mode is read from the database at most once per HTTP request (a primary-key lookup on a one-row table). Inside a
request the value is remembered until the request ends; outside a request (commands, tests calling flags.enabled()
directly) nothing is remembered, so a value can never leak from one request or test into another. Every worker sees a
change on its next request: there is no timed cache to wait for.
"""
import threading

from django.conf import settings
from django.core.signals import request_finished, request_started
from django.db import models
from django.dispatch import receiver
from django.utils.translation import gettext_lazy as _

_state = threading.local()


# Start of a request: from now on the read mode may be remembered until the request ends.
@receiver(request_started)
def _request_started(**kwargs):
    _state.active = True
    forget()


# End of a request: forget the mode; the next request reads it again.
@receiver(request_finished)
def _request_finished(**kwargs):
    _state.active = False
    forget()


def forget():
    """Reset the remembered mode (a new request, saved settings)."""
    _state.__dict__.pop("community", None)


class SiteSettings(models.Model):
    """The single row of site settings (pk is always 1)."""

    # The three modes of the Community switch.
    class Community(models.TextChoices):
        ENV = "env", _("Follow the environment (COMMUNITY_ENABLED)")
        ON = "on", _("On: open for everyone")
        OFF = "off", _("Off: every community page is a 404")

    community = models.CharField(
        _("Community"), max_length=3, choices=Community.choices, default=Community.ENV,
        help_text=_("Off hides every community page and link. Existing threads and replies stay in the database, "
                    "and data export and account deletion still cover them."),
    )
    updated_at = models.DateTimeField(_("updated"), auto_now=True)
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="+", editable=False, verbose_name=_("updated by"))

    # Model name in the admin.
    class Meta:
        verbose_name = _("site settings")
        verbose_name_plural = _("site settings")

    # Row name in the admin and the AuditLog.
    def __str__(self):
        return str(_("Site settings"))

    def save(self, *args, **kwargs):
        """Always one row (pk = 1); after saving, the remembered mode is reset."""
        self.pk = 1
        super().save(*args, **kwargs)
        forget()


def community_mode():
    """The Community mode from the database: "env", "on" or "off" (no row means "env").

    One query per HTTP request at most; outside a request every call reads the database."""
    mode = getattr(_state, "community", None)
    if mode is None:
        mode = SiteSettings.objects.filter(pk=1).values_list("community", flat=True).first() or SiteSettings.Community.ENV
        if getattr(_state, "active", False):
            _state.community = mode
    return mode
