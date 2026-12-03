"""App configuration for the site check."""
from django.apps import AppConfig


# Register the site check app.
class SiteCheckConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "sitecheck"
