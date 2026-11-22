"""Configuration of the pages app."""
from django.apps import AppConfig


class PagesConfig(AppConfig):
    """The pages app: landing, Discover, content pages, template tags."""
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'pages'
