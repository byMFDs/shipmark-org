"""Configuration of the projects app; connects its signals."""
from django.apps import AppConfig


class ProjectsConfig(AppConfig):
    """The projects app: projects, screenshots, build log, marks."""
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'projects'

    def ready(self):
        from . import signals  # noqa: F401
