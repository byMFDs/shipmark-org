"""Configuration of the announcements app."""
from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class AnnouncementsConfig(AppConfig):
    """The announcements app: one message from the team in a window, shown once per person."""
    default_auto_field = "django.db.models.BigAutoField"
    name = "announcements"
    verbose_name = _("Announcements")

    # Connect the signal that deletes a picture with its announcement.
    def ready(self):
        from . import signals  # noqa: F401
