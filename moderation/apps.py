"""Configuration of the moderation app."""
from django.apps import AppConfig


class ModerationConfig(AppConfig):
    """The moderation app: reports, sanctions, notices, the log."""
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'moderation'
