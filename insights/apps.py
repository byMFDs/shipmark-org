"""Конфігурація застосунку insights (owner insights)."""
from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


# Застосунок insights: лічильники переглядів і кліків для власника.
class InsightsConfig(AppConfig):
    """Owner insights: weekly counters of views and clicks, nothing about visitors."""
    default_auto_field = "django.db.models.BigAutoField"
    name = "insights"
    verbose_name = _("Insights")
