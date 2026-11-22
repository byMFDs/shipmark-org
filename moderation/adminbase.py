"""Shared admin parts: every destructive step writes to the AuditLog.

Shared admin pieces: every destructive or moderating step writes an AuditLog entry."""
from unfold.admin import ModelAdmin

from . import audit


class AuditedModelAdmin(ModelAdmin):
    """An admin that writes deletions to the AuditLog.

    Logs deletes made in the admin. Subclasses log their own status changes."""

    # Write the deletion to the AuditLog, then delete.
    def delete_model(self, request, obj):
        audit.log("admin.deleted", obj, actor=request.user, model=obj._meta.label_lower)
        super().delete_model(request, obj)

    # Write every deletion to the AuditLog, then delete them all.
    def delete_queryset(self, request, queryset):
        for obj in queryset:
            audit.log("admin.deleted", obj, actor=request.user, model=obj._meta.label_lower)
        super().delete_queryset(request, queryset)


class ReadOnlyModelAdmin(ModelAdmin):
    """An admin for viewing facts that the system writes, nothing else.

    List and view only: for facts the system writes (checks, logs)."""

    # Nobody adds these records by hand.
    def has_add_permission(self, request):
        return False

    # Nobody changes these records by hand.
    def has_change_permission(self, request, obj=None):
        return False
