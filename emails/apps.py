"""Конфігурація застосунку emails; підключає обробник вебхуків відмов і скарг."""
from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


# Застосунок emails: черга листів, налаштування сповіщень, дайджест.
class EmailsConfig(AppConfig):
    """Email notifications behind EMAIL_NOTIFICATIONS_ENABLED (the support notice does not depend on it)."""
    default_auto_field = "django.db.models.BigAutoField"
    name = "emails"
    verbose_name = _("Email")

    # Підключає сигнал anymail tracking (відмови, скарги).
    def ready(self):
        from . import signals  # noqa: F401
