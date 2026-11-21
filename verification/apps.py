"""Configuration of the verification app."""
from django.apps import AppConfig


class VerificationConfig(AppConfig):
    """The verification app: repositories, domains, uptime, safe_fetch."""
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'verification'
