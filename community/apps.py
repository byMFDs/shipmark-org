"""Configuration of the community app; connects its signals."""
from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class CommunityConfig(AppConfig):
    """The community app: a forum with boards, threads, replies and votes."""
    default_auto_field = "django.db.models.BigAutoField"
    name = "community"
    verbose_name = _("Community")

    # Connect the community signals when Django starts.
    def ready(self):
        from . import signals  # noqa: F401
