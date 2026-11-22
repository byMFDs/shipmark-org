"""Project admin: hide, unhide, restore, delete forever; tags and tools."""
from django.contrib import admin, messages
from django.contrib.admin.views.main import ORDER_VAR
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Count, Q
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from django.utils.translation import ngettext
from unfold.admin import ModelAdmin, TabularInline
from unfold.decorators import action
from unfold.views import ChangeList

from moderation import actions, audit, decisions
from moderation.models import OPEN_STATES
from moderation.adminbase import AuditedModelAdmin

from accounts.features import FEATURED_QUEUE, holders_expression
from billing import flags as billing_flags

from .models import BuildLogEntry, Project, Screenshot, Tag, Tool


# Filter projects by whether they have the editorial mark.
class FeaturedFilter(admin.SimpleListFilter):
    title = _("Featured")
    parameter_name = "featured"

    # Offer to show featured projects or the rest.
    def lookups(self, request, model_admin):
        return (("yes", _("Yes")), ("no", _("No")))

    # Apply the filter only for a known value.
    def queryset(self, request, queryset):
        if self.value() in ("yes", "no"):
            return queryset.filter(featured_at__isnull=self.value() == "no")
        return queryset


# Featured queue filter (only while Pro is on): owners with Pro. The team still makes the choice.
class ProOwnerFilter(admin.SimpleListFilter):
    title = _("owner has Pro")
    parameter_name = "pro_owner"

    # Yes / no.
    def lookups(self, request, model_admin):
        return (("yes", _("Yes")), ("no", _("No")))

    # Filter by the owner_pro annotation (present only while Pro is on).
    def queryset(self, request, queryset):
        if self.value() in ("yes", "no") and "owner_pro" in queryset.query.annotations:
            return queryset.filter(owner_pro=self.value() == "yes")
        return queryset


# Sort Featured candidates by Pro unless staff chose another sorting.
class ProjectChangeList(ChangeList):
    # Keep the normal sorting outside the candidate queue.
    def get_ordering(self, request, queryset):
        ordering = super().get_ordering(request, queryset)
        if (request.GET.get("featured") == "no" and not request.GET.get(ORDER_VAR)
                and "owner_pro" in queryset.query.annotations):
            return ["-owner_pro", *ordering]
        return ordering


# Show screenshots in the project editor.
class ScreenshotInline(TabularInline):
    """Project screenshots on its admin page."""
    model = Screenshot
    extra = 0
    fields = ("image", "order")


# Provide moderation and editorial picks for projects.
@admin.register(Project)
class ProjectAdmin(AuditedModelAdmin):
    """Projects in the admin with moderation actions."""
    list_display = ("name", "owner", "status", "featured_date", "launched_at", "likes", "open_reports", "created_at")
    list_filter = ("status", FeaturedFilter, "owner__is_suspended", "tags", "built_with", "created_at")
    search_fields = ("name", "slug", "tagline", "owner__username", "repo_full_name", "live_url")
    list_select_related = ("owner",)
    raw_id_fields = ("owner",)
    filter_horizontal = ("tags", "built_with")
    date_hierarchy = "created_at"
    actions = ["feature", "stop_featuring", "hide", "unhide", "restore", "purge"]
    inlines = [ScreenshotInline]
    readonly_fields = ("hallmark_summary", "created_at", "updated_at", "removed_reason", "removed_at", "removed_by")

    # Connect the sorting of the Featured queue.
    def get_changelist(self, request, **kwargs):
        return ProjectChangeList
    fieldsets = (
        (None, {"fields": ("owner", "name", "slug", "tagline", "status")}),
        (_("Removed by a moderator"), {"fields": ("removed_reason", "removed_at", "removed_by")}),
        (_("Content"), {"fields": ("description", "live_url", "repo_full_name", "tags", "built_with",
                                  "problem", "ai_usage", "hardest_part", "build_time", "build_time_unit")}),
        (_("Proof"), {"fields": ("hallmark_summary",)}),
        (_("Dates"), {"fields": ("launched_at", "created_at", "updated_at")}),
    )

    # Show the feature date with sorting.
    @admin.display(description=_("Featured"), ordering="featured_at")
    def featured_date(self, project):
        return project.featured_at

    # Allow featuring only for staff with the project change permission.
    def has_feature_permission(self, request):
        return request.user.is_active and request.user.is_staff and self.has_change_permission(request)

    # Save every real change together with an audit entry.
    def _set_featured(self, request, queryset, featured):
        if not self.has_feature_permission(request):
            raise PermissionDenied
        ids = list(queryset.values_list("pk", flat=True))
        now = timezone.now()
        with transaction.atomic():
            candidates = Project.objects.select_for_update(of=("self",)).select_related("owner").filter(
                pk__in=ids, featured_at__isnull=featured,
            ).order_by("pk")
            if featured:
                candidates = candidates.filter(status=Project.Status.PUBLISHED)
            for project in candidates:
                project.featured_at = now if featured else None
                project.save(update_fields=["featured_at"])
                audit.log("admin.project.featured" if featured else "admin.project.unfeatured", project,
                          actor=request.user)

    # Mark the selected published projects.
    @action(description=_("Feature"), permissions=["feature"])
    def feature(self, request, queryset):
        self._set_featured(request, queryset, True)

    # Remove the featured mark from the selected projects.
    @action(description=_("Stop featuring"), permissions=["feature"])
    def stop_featuring(self, request, queryset):
        self._set_featured(request, queryset, False)

    # Projects with screenshot and log entry counts (and the owner's Pro mark while Pro is on).
    def get_queryset(self, request):
        """Projects with screenshot and log entry counts."""
        queryset = super().get_queryset(request).annotate(
            _likes=Count("likes", distinct=True),
            _open_reports=Count("reports", filter=Q(reports__status__in=OPEN_STATES), distinct=True),
        )
        pro = holders_expression(FEATURED_QUEUE, "owner")
        return queryset.annotate(owner_pro=pro) if pro is not None else queryset

    # Pro column and filter in the Featured queue only while Pro is on (otherwise no trace).
    def get_list_display(self, request):
        display = list(super().get_list_display(request))
        if billing_flags.enabled():
            display.insert(display.index("featured_date") + 1, "owner_pro_mark")
        return display

    # List filters: plus "owner has Pro" while Pro is on.
    def get_list_filter(self, request):
        filters = list(super().get_list_filter(request))
        if billing_flags.enabled():
            filters.insert(filters.index(FeaturedFilter) + 1, ProOwnerFilter)
        return filters

    # The owner's Pro mark for the Featured queue (does not affect stamps or ranking).
    @admin.display(description=_("Pro"), boolean=True, ordering="-owner_pro")
    def owner_pro_mark(self, obj):
        return bool(getattr(obj, "owner_pro", False))

    # Show the number of likes.
    @admin.display(description=_("Likes"), ordering="_likes")
    def likes(self, obj):
        return obj._likes

    # Show the number of open reports.
    @admin.display(description=_("Open reports"), ordering="_open_reports")
    def open_reports(self, obj):
        return obj._open_reports

    # Show the current stamp state in the admin.
    @admin.display(description=_("Hallmarks (computed now)"))
    def hallmark_summary(self, obj):
        if not obj.pk:
            return "-"
        return ", ".join(f"{h.kind}: {'yes' if h.earned else 'no'}" for h in obj.hallmarks)

    # Save the project; a status change goes to the AuditLog.
    def save_model(self, request, obj, form, change):
        """Save the project; a status change goes to the AuditLog."""
        super().save_model(request, obj, form, change)
        if change and "status" in form.changed_data:
            old = form.initial.get("status")
            audit.log("moderation.project.status_changed", obj, actor=request.user,
                      previous_status=old, new_status=obj.status, via="form")

    # Admin action: hide the selected projects.
    @action(description=_("Hide selected projects"), permissions=["change"])
    def hide(self, request, queryset):
        """Admin action: hide the selected projects."""
        done = sum(actions.hide_project(p, request.user) for p in queryset.select_related("owner"))
        message = ngettext("Hid %(count)s project.",
                           "Hid %(count)s projects.", done)
        messages.success(request, message % {"count": done})

    # Admin action: unhide hidden projects.
    @action(description=_("Unhide selected projects"), permissions=["change"])
    def unhide(self, request, queryset):
        """Admin action: unhide hidden projects."""
        done = sum(actions.unhide_project(p, request.user) for p in queryset.select_related("owner"))
        message = ngettext("Made %(count)s project visible again.",
                           "Made %(count)s projects visible again.", done)
        messages.success(request, message % {"count": done})

    # Admin action: restore removed projects (superuser only).
    @action(description=_("Restore selected removed projects"), permissions=["superuser"])
    def restore(self, request, queryset):
        """Admin action: restore removed projects (superuser only)."""
        done = sum(decisions.restore_project(p, request.user) for p in queryset.select_related("owner"))
        message = ngettext("Restored %(count)s project.",
                           "Restored %(count)s projects.", done)
        messages.success(request, message % {"count": done})

    # Admin action: delete removed projects forever (superuser only).
    @action(description=_("Purge selected removed projects (deletes them for good)"), permissions=["superuser"])
    def purge(self, request, queryset):
        """Admin action: delete removed projects forever (superuser only)."""
        done = sum(decisions.purge_project(p, request.user) for p in queryset.select_related("owner"))
        message = ngettext("Deleted %(count)s removed project for good.",
                           "Deleted %(count)s removed projects for good.", done)
        messages.success(request, message % {"count": done})

    # Restoring and final deletion are for a superuser only.
    def has_superuser_permission(self, request):
        """Restoring and final deletion are for a superuser only.

        Restore and purge: superusers only (moderators never reach the admin's actions)."""
        return request.user.is_active and request.user.is_superuser


# Build log entries in the admin.
@admin.register(BuildLogEntry)
class BuildLogEntryAdmin(AuditedModelAdmin):
    """Build log entries in the admin."""
    list_display = ("project", "kind", "short_text", "created_at")
    list_filter = ("kind", "created_at")
    search_fields = ("text", "project__name", "project__owner__username")
    list_select_related = ("project", "project__owner")
    raw_id_fields = ("project",)

    # Shorten a log entry for the list.
    @admin.display(description=_("Text"))
    def short_text(self, obj):
        return obj.text[:80]


# Tags in the admin.
@admin.register(Tag)
class TagAdmin(ModelAdmin):
    """Tags in the admin."""
    list_display = ("name", "slug")
    search_fields = ("name", "slug")
    prepopulated_fields = {"slug": ("name",)}


# AI tools in the admin.
@admin.register(Tool)
class ToolAdmin(ModelAdmin):
    """AI tools in the admin."""
    list_display = ("name", "slug")
    search_fields = ("name", "slug")
    prepopulated_fields = {"slug": ("name",)}
