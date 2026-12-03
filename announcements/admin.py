"""Announcements in the admin: write, schedule, preview, and see how many people saw each one."""
from django import forms
from django.contrib import admin
from django.core.files.uploadedfile import UploadedFile
from django.db.models import Count
from django.utils import timezone
from django.utils.html import format_html
from django.utils.translation import gettext_lazy as _

from moderation import audit
from moderation.adminbase import AuditedModelAdmin
from projects.images import clean_image

from .models import Announcement

PREVIEW_STYLE = (
    "max-width:28rem;border:1px solid rgba(127,127,127,.35);border-radius:14px;overflow:hidden;"
    "font:15px/1.5 system-ui,sans-serif"
)


class AnnouncementForm(forms.ModelForm):
    """The admin form: a new picture is checked and re-encoded to WebP like every other upload."""

    # Fields of the form (all editable model fields).
    class Meta:
        model = Announcement
        fields = ("title", "body", "image", "image_alt", "link_url", "link_text", "starts_at", "ends_at", "is_active")

    # Re-encode an uploaded picture (drops metadata, scales it down to 1600 px); keep a stored one as it is.
    def clean_image(self):
        image = self.cleaned_data.get("image")
        if isinstance(image, UploadedFile):
            return clean_image(image)
        return image

    # A button text without an address would lead nowhere.
    def clean(self):
        data = super().clean()
        if data.get("link_text") and not data.get("link_url"):
            self.add_error("link_url", _("Add the address the button should open, or clear the button text."))
        return data


@admin.register(Announcement)
class AnnouncementAdmin(AuditedModelAdmin):
    """Announcements: only one is shown at a time (the newest live one); each person sees it once."""

    form = AnnouncementForm
    list_display = ("title", "status", "starts_at", "ends_at", "views_total", "created_at")
    list_filter = ("is_active",)
    search_fields = ("title", "body")
    date_hierarchy = "starts_at"
    readonly_fields = ("preview", "views_total", "created_at")
    fieldsets = (
        (None, {"fields": ("title", "body", "image", "image_alt", "link_url", "link_text")}),
        (_("When"), {"fields": ("starts_at", "ends_at", "is_active"),
                     "description": _("Shown once to each person while active and between these times. If several "
                                      "are live, only the newest one is shown.")}),
        (_("Preview and views"), {"fields": ("preview", "views_total", "created_at")}),
    )

    # Count the views of signed-in people in the same query as the list.
    def get_queryset(self, request):
        return super().get_queryset(request).annotate(member_views=Count("views", distinct=True))

    # Live, scheduled, ended or off, as one word.
    @admin.display(description=_("Status"))
    def status(self, obj):
        now = timezone.now()
        if not obj.is_active:
            return _("Off")
        if obj.ends_at <= now:
            return _("Ended")
        if obj.starts_at > now:
            return _("Scheduled")
        return _("Live")

    # How many people saw it: signed-in people (one each) plus guest windows.
    @admin.display(description=_("Views"), ordering="member_views")
    def views_total(self, obj):
        members = getattr(obj, "member_views", None)
        if members is None:
            members = obj.views.count() if obj.pk else 0
        return members + obj.guest_views

    # A plain preview of the window (the text is the same sanitized HTML the site shows).
    @admin.display(description=_("Preview"))
    def preview(self, obj):
        if not obj.pk:
            return _("Save to see the preview.")
        image = format_html('<img src="{}" alt="" style="display:block;width:100%;height:auto">', obj.image.url) \
            if obj.image else ""
        button = format_html('<p style="margin:12px 0 0"><span style="display:inline-block;padding:8px 14px;'
                             'border-radius:10px;background:#2B3DAE;color:#fff">{}</span></p>',
                             obj.link_text or _("Learn more")) if obj.link_url else ""
        return format_html('<div style="{}">{}<div style="padding:16px 20px"><strong style="font-size:18px">{}</strong>'
                           '<div class="prose">{}</div>{}</div></div>',
                           PREVIEW_STYLE, image, obj.title, _safe(obj.body_html), button)

    # Write every create and change to the AuditLog.
    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        audit.log("announcement.updated" if change else "announcement.created", obj, actor=request.user,
                  fields=sorted(form.changed_data))


# Mark sanitized announcement HTML as safe for the preview (it went through nh3 in body_html).
def _safe(html):
    from django.utils.safestring import mark_safe

    return mark_safe(html)  # noqa: S308 - nh3-cleaned by projects.rendering.render_user_markdown
