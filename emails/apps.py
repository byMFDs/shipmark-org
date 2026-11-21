"""Configuration of the emails app; connects the bounce and complaint webhook handler."""
from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


# The emails app: email queue, notification settings, digest.
class EmailsConfig(AppConfig):
    """Email notifications behind EMAIL_NOTIFICATIONS_ENABLED (the support notice does not depend on it)."""
    default_auto_field = "django.db.models.BigAutoField"
    name = "emails"
    verbose_name = _("Email")

    # Connect the anymail tracking signal (bounces, complaints).
    def ready(self):
        from . import signals  # noqa: F401
