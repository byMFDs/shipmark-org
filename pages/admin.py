"""Site settings admin: one row, superuser only, every switch change goes to the AuditLog."""
from django import forms
from django.contrib import admin
from django.http import HttpResponseRedirect
from django.urls import reverse
from django.utils.translation import gettext
from django.utils.translation import gettext_lazy as _
from unfold.admin import ModelAdmin

from community import flags
from moderation import audit

from .models import SiteSettings


class SiteSettingsForm(forms.ModelForm):
    """Settings form: Community as three radio buttons instead of a list, so every option is visible at once."""

    # Model and field widget: radio buttons.
    class Meta:
        model = SiteSettings
        fields = ("community",)
        widgets = {"community": forms.RadioSelect}
        help_texts = {
            "community": _("To control Community with the COMMUNITY_ENABLED Config Var, leave Follow the environment selected."),
        }


@admin.register(SiteSettings)
class SiteSettingsAdmin(ModelAdmin):
    """The Community switch (and future settings) without changing code or deploying.

    Superusers only: switching a whole section of the site on or off is not a moderator's or a staff member's
    decision. The page always opens the one row (or the form that creates it); there is no list and no delete:
    "Follow the environment" is the way back."""
    form = SiteSettingsForm
    fields = ("community", "community_now", "updated_at", "updated_by")
    readonly_fields = ("community_now", "updated_at", "updated_by")

    # Whether the person may see and change the settings (active superuser only).
    def _superuser(self, request):
        return request.user.is_active and request.user.is_superuser

    # The sidebar item and the admin home entry: superuser only.
    def has_module_permission(self, request):
        return self._superuser(request)

    # Viewing: superuser only.
    def has_view_permission(self, request, obj=None):
        return self._superuser(request)

    # Changing: superuser only.
    def has_change_permission(self, request, obj=None):
        return self._superuser(request)

    def has_add_permission(self, request):
        """Only the first (single) row can be added."""
        return self._superuser(request) and not SiteSettings.objects.exists()

    # The row never needs deleting: going back to env is the "Follow the environment" choice.
    def has_delete_permission(self, request, obj=None):
        return False

    @admin.display(description=_("Community right now"))
    def community_now(self, obj):
        """What is in force now: on or off, and what the environment variable says."""
        state = gettext("On") if flags.enabled() else gettext("Off")
        env = gettext("on") if flags.env_enabled() else gettext("off")
        return gettext("%(state)s (COMMUNITY_ENABLED in the environment: %(env)s)") % {"state": state, "env": env}

    def changelist_view(self, request, extra_context=None):
        """Open the single row (or the create form) right away, without a one-item list."""
        if not self._superuser(request):
            return super().changelist_view(request, extra_context)
        row = SiteSettings.objects.first()
        if row is None:
            return HttpResponseRedirect(reverse("admin:pages_sitesettings_add"))
        return HttpResponseRedirect(reverse("admin:pages_sitesettings_change", args=[row.pk]))

    def save_model(self, request, obj, form, change):
        """Save who changed it and write the switch change to the AuditLog (old and new value)."""
        previous = form.initial.get("community", SiteSettings.Community.ENV) if change else SiteSettings.Community.ENV
        obj.updated_by = request.user
        super().save_model(request, obj, form, change)
        if previous != obj.community:
            audit.log("admin.site_settings.community", obj, actor=request.user, previous=previous, new=obj.community,
                      enabled=flags.enabled())


def superuser_only(request):
    """Show the sidebar item to a superuser only (UNFOLD SIDEBAR "permission")."""
    return request.user.is_active and request.user.is_superuser
