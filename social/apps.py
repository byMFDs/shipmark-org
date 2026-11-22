"""Configuration of the social app."""
from django.apps import AppConfig


class SocialConfig(AppConfig):
    """The social app: follows, likes, feed."""
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'social'
