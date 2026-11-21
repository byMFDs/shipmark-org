"""Адмінка проєктів: приховати, повернути, відновити, видалити назавжди; теги й інструменти."""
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


# Фільтрує проєкти за наявністю редакційної позначки.
class FeaturedFilter(admin.SimpleListFilter):
    title = _("Featured")
    parameter_name = "featured"

    # Пропонує показати відібрані або решту проєктів.
    def lookups(self, request, model_admin):
        return (("yes", _("Yes")), ("no", _("No")))

    # Застосовує фільтр лише для відомого значення.
    def queryset(self, request, queryset):
        if self.value() in ("yes", "no"):
            return queryset.filter(featured_at__isnull=self.value() == "no")
        return queryset


# Фільтр черги Featured (лише коли Pro увімкнено): власники з Pro. Вибір усе одно робить команда.
class ProOwnerFilter(admin.SimpleListFilter):
    title = _("owner has Pro")
    parameter_name = "pro_owner"

    # Так / ні.
    def lookups(self, request, model_admin):
        return (("yes", _("Yes")), ("no", _("No")))

    # Фільтрує за анотацією owner_pro (є лише з увімкненим Pro).
    def queryset(self, request, queryset):
        if self.value() in ("yes", "no") and "owner_pro" in queryset.query.annotations:
            return queryset.filter(owner_pro=self.value() == "yes")
        return queryset


# Сортує кандидатів Featured за Pro, якщо персонал не обрав інше сортування.
class ProjectChangeList(ChangeList):
    # Зберігає звичайне сортування поза чергою кандидатів.
    def get_ordering(self, request, queryset):
        ordering = super().get_ordering(request, queryset)
        if (request.GET.get("featured") == "no" and not request.GET.get(ORDER_VAR)
                and "owner_pro" in queryset.query.annotations):
            return ["-owner_pro", *ordering]
        return ordering


# Показує скриншоти в редакторі проєкту.
class ScreenshotInline(TabularInline):
    """Скриншоти проєкту на його сторінці в адмінці."""
    model = Screenshot
    extra = 0
    fields = ("image", "order")


# Надає модерацію та редакційний відбір проєктів.
@admin.register(Project)
class ProjectAdmin(AuditedModelAdmin):
    """Проєкти в адмінці з діями модерації."""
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

    # Підключає сортування черги Featured.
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

    # Показує дату відбору з можливістю сортування.
    @admin.display(description=_("Featured"), ordering="featured_at")
    def featured_date(self, project):
        return project.featured_at

    # Дозволяє відбір лише персоналу з правом редагування проєктів.
    def has_feature_permission(self, request):
        return request.user.is_active and request.user.is_staff and self.has_change_permission(request)

    # Зберігає кожну фактичну зміну разом із записом аудиту.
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

    # Позначає вибрані опубліковані проєкти.
    @action(description=_("Feature"), permissions=["feature"])
    def feature(self, request, queryset):
        self._set_featured(request, queryset, True)

    # Знімає позначку відбору з вибраних проєктів.
    @action(description=_("Stop featuring"), permissions=["feature"])
    def stop_featuring(self, request, queryset):
        self._set_featured(request, queryset, False)

    # Проєкти з кількістю скриншотів і записів журналу (і позначкою Pro власника, коли Pro увімкнено).
    def get_queryset(self, request):
        """Проєкти з кількістю скриншотів і записів журналу."""
        queryset = super().get_queryset(request).annotate(
            _likes=Count("likes", distinct=True),
            _open_reports=Count("reports", filter=Q(reports__status__in=OPEN_STATES), distinct=True),
        )
        pro = holders_expression(FEATURED_QUEUE, "owner")
        return queryset.annotate(owner_pro=pro) if pro is not None else queryset

    # Колонка й фільтр Pro у черзі Featured — лише з увімкненим Pro (інакше жодного сліду).
    def get_list_display(self, request):
        display = list(super().get_list_display(request))
        if billing_flags.enabled():
            display.insert(display.index("featured_date") + 1, "owner_pro_mark")
        return display

    # Фільтри списку: + «owner has Pro» з увімкненим Pro.
    def get_list_filter(self, request):
        filters = list(super().get_list_filter(request))
        if billing_flags.enabled():
            filters.insert(filters.index(FeaturedFilter) + 1, ProOwnerFilter)
        return filters

    # Позначка Pro власника для черги Featured (не впливає на штампи й ранжування).
    @admin.display(description=_("Pro"), boolean=True, ordering="-owner_pro")
    def owner_pro_mark(self, obj):
        return bool(getattr(obj, "owner_pro", False))

    # Показує кількість вподобань.
    @admin.display(description=_("Likes"), ordering="_likes")
    def likes(self, obj):
        return obj._likes

    # Показує кількість відкритих скарг.
    @admin.display(description=_("Open reports"), ordering="_open_reports")
    def open_reports(self, obj):
        return obj._open_reports

    # Показує поточний стан штампів в адмінці.
    @admin.display(description=_("Hallmarks (computed now)"))
    def hallmark_summary(self, obj):
        if not obj.pk:
            return "-"
        return ", ".join(f"{h.kind}: {'yes' if h.earned else 'no'}" for h in obj.hallmarks)

    # Зберігає проєкт; зміна статусу йде в AuditLog.
    def save_model(self, request, obj, form, change):
        """Зберігає проєкт; зміна статусу йде в AuditLog."""
        super().save_model(request, obj, form, change)
        if change and "status" in form.changed_data:
            old = form.initial.get("status")
            audit.log("moderation.project.status_changed", obj, actor=request.user,
                      previous_status=old, new_status=obj.status, via="form")

    # Дія адмінки: приховати вибрані проєкти.
    @action(description=_("Hide selected projects"), permissions=["change"])
    def hide(self, request, queryset):
        """Дія адмінки: приховати вибрані проєкти."""
        done = sum(actions.hide_project(p, request.user) for p in queryset.select_related("owner"))
        message = ngettext("Hid %(count)s project.",
                           "Hid %(count)s projects.", done)
        messages.success(request, message % {"count": done})

    # Дія адмінки: повернути приховані проєкти.
    @action(description=_("Unhide selected projects"), permissions=["change"])
    def unhide(self, request, queryset):
        """Дія адмінки: повернути приховані проєкти."""
        done = sum(actions.unhide_project(p, request.user) for p in queryset.select_related("owner"))
        message = ngettext("Made %(count)s project visible again.",
                           "Made %(count)s projects visible again.", done)
        messages.success(request, message % {"count": done})

    # Дія адмінки: відновити прибрані проєкти (лише суперкористувач).
    @action(description=_("Restore selected removed projects"), permissions=["superuser"])
    def restore(self, request, queryset):
        """Дія адмінки: відновити прибрані проєкти (лише суперкористувач)."""
        done = sum(decisions.restore_project(p, request.user) for p in queryset.select_related("owner"))
        message = ngettext("Restored %(count)s project.",
                           "Restored %(count)s projects.", done)
        messages.success(request, message % {"count": done})

    # Дія адмінки: видалити прибрані проєкти назавжди (лише суперкористувач).
    @action(description=_("Purge selected removed projects (deletes them for good)"), permissions=["superuser"])
    def purge(self, request, queryset):
        """Дія адмінки: видалити прибрані проєкти назавжди (лише суперкористувач)."""
        done = sum(decisions.purge_project(p, request.user) for p in queryset.select_related("owner"))
        message = ngettext("Deleted %(count)s removed project for good.",
                           "Deleted %(count)s removed projects for good.", done)
        messages.success(request, message % {"count": done})

    # Відновлення й остаточне видалення лише для суперкористувача.
    def has_superuser_permission(self, request):
        """Відновлення й остаточне видалення лише для суперкористувача.

        Restore and purge: superusers only (moderators never reach the admin's actions)."""
        return request.user.is_active and request.user.is_superuser


# Записи журналу збірки в адмінці.
@admin.register(BuildLogEntry)
class BuildLogEntryAdmin(AuditedModelAdmin):
    """Записи журналу збірки в адмінці."""
    list_display = ("project", "kind", "short_text", "created_at")
    list_filter = ("kind", "created_at")
    search_fields = ("text", "project__name", "project__owner__username")
    list_select_related = ("project", "project__owner")
    raw_id_fields = ("project",)

    # Скорочує запис журналу для списку.
    @admin.display(description=_("Text"))
    def short_text(self, obj):
        return obj.text[:80]


# Теги в адмінці.
@admin.register(Tag)
class TagAdmin(ModelAdmin):
    """Теги в адмінці."""
    list_display = ("name", "slug")
    search_fields = ("name", "slug")
    prepopulated_fields = {"slug": ("name",)}


# AI-інструменти в адмінці.
@admin.register(Tool)
class ToolAdmin(ModelAdmin):
    """AI-інструменти в адмінці."""
    list_display = ("name", "slug")
    search_fields = ("name", "slug")
    prepopulated_fields = {"slug": ("name",)}
