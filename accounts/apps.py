"""Configuration of the accounts app; connects its signals."""
from django.apps import AppConfig


class AccountsConfig(AppConfig):
    """The accounts app: users, profiles, badges and settings."""
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'accounts'

    # Connect the account signals when Django starts.
    def ready(self):
        from . import signals  # noqa: F401
