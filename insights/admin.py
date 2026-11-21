"""Адмінка статистики: лише агреговані лічильники, тільки читання."""
from django.contrib import admin
from unfold.admin import ModelAdmin

from .models import InsightCounter


# Тижневі лічильники: перегляд без змін (даних про відвідувачів немає взагалі).
@admin.register(InsightCounter)
class InsightCounterAdmin(ModelAdmin):
    """Read-only list of weekly aggregates. There is nothing about visitors to show."""
    list_display = ("week_start", "kind", "owner", "project", "count")
    list_filter = ("kind",)
    date_hierarchy = "week_start"
    search_fields = ("owner__username", "project__name")
    list_select_related = ("owner", "project")
    ordering = ("-week_start", "kind")

    # Ніхто не додає лічильники вручну.
    def has_add_permission(self, request):
        return False

    # Ніхто не змінює лічильники вручну.
    def has_change_permission(self, request, obj=None):
        return False
