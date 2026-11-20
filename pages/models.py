"""Налаштування сайту, які суперкористувач змінює в адмінці без деплою (зараз — перемикач Community).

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


# Початок запиту: від цієї миті прочитаний режим можна пам'ятати до кінця запиту.
@receiver(request_started)
def _request_started(**kwargs):
    _state.active = True
    forget()


# Кінець запиту: забуваємо режим, наступний запит прочитає його знову.
@receiver(request_finished)
def _request_finished(**kwargs):
    _state.active = False
    forget()


def forget():
    """Скидає запам'ятований режим (новий запит, збереження налаштувань)."""
    _state.__dict__.pop("community", None)


class SiteSettings(models.Model):
    """Один рядок налаштувань сайту (pk завжди 1)."""

    # Три режими перемикача Community.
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

    # Назва моделі в адмінці.
    class Meta:
        verbose_name = _("site settings")
        verbose_name_plural = _("site settings")

    # Назва рядка в адмінці й AuditLog.
    def __str__(self):
        return str(_("Site settings"))

    def save(self, *args, **kwargs):
        """Завжди один рядок (pk = 1); після збереження запам'ятований режим скидається."""
        self.pk = 1
        super().save(*args, **kwargs)
        forget()


def community_mode():
    """Режим Community з бази: "env", "on" або "off" (без рядка — "env").

    One query per HTTP request at most; outside a request every call reads the database."""
    mode = getattr(_state, "community", None)
    if mode is None:
        mode = SiteSettings.objects.filter(pk=1).values_list("community", flat=True).first() or SiteSettings.Community.ENV
        if getattr(_state, "active", False):
            _state.community = mode
    return mode
