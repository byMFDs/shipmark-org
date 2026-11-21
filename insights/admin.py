"""Insights admin: aggregated counters only, read-only."""
from django.contrib import admin
from unfold.admin import ModelAdmin

from .models import InsightCounter


# Weekly counters: view without changes (there is no visitor data at all).
@admin.register(InsightCounter)
class InsightCounterAdmin(ModelAdmin):
    """Read-only list of weekly aggregates. There is nothing about visitors to show."""
    list_display = ("week_start", "kind", "owner", "project", "count")
    list_filter = ("kind",)
    date_hierarchy = "week_start"
    search_fields = ("owner__username", "project__name")
    list_select_related = ("owner", "project")
    ordering = ("-week_start", "kind")

    # Nobody adds counters by hand.
    def has_add_permission(self, request):
        return False

    # Nobody changes counters by hand.
    def has_change_permission(self, request, obj=None):
        return False
