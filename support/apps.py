"""Configuration of the support app; connects checks and signals."""
from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class SupportConfig(AppConfig):
    """The support app: the support form and the admin inbox."""
    default_auto_field = "django.db.models.BigAutoField"
    name = "support"
    verbose_name = _("Support")

    # Connect the support checks and signals when Django starts.
    def ready(self):
        from . import checks, signals  # noqa: F401
