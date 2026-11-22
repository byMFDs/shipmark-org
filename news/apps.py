"""Configuration of the news app."""
from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class NewsConfig(AppConfig):
    """The news app: official news from the system account."""
    default_auto_field = "django.db.models.BigAutoField"
    name = "news"
    verbose_name = _("News")
