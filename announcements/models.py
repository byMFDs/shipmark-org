"""Announcements written in the admin: a title, safe Markdown text, an optional picture and link, a time window.

Only one announcement is live at a time (the newest active one whose window covers now). Signed-in people get an
AnnouncementView row when they see it, so it never comes back; guests remember it in their browser.
"""
import uuid
from datetime import timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from projects.rendering import render_user_markdown

BODY_MAX = 2000


# Give an announcement picture a random file name (the uploaded name is never used).
def image_path(instance, filename):
    return f"announcements/{uuid.uuid4().hex}.webp"


# The default end of the window: one day after now.
def one_day_from_now():
    return timezone.now() + timedelta(days=1)


# Accept a site path ("/news/") or a full http(s) address; refuse everything else (javascript:, //host, data:).
def validate_link(value):
    if value.startswith("/") and not value.startswith("//") and "\\" not in value:
        return
    if value.startswith(("https://", "http://")) and " " not in value:
        return
    raise ValidationError(_("Use a path on this site, like /news/, or a full address that starts with https://."))


class AnnouncementQuerySet(models.QuerySet):
    """Queries for announcements."""

    # Announcements that are switched on and whose window covers the given moment.
    def live(self, now=None):
        now = now or timezone.now()
        return self.filter(is_active=True, starts_at__lte=now, ends_at__gt=now)


class Announcement(models.Model):
    """One message from the team, shown in a window when a page opens."""
    title = models.CharField(_("title"), max_length=120)
    body = models.TextField(
        _("text"), max_length=BODY_MAX, blank=True,
        help_text=_("Markdown: **bold**, *italic*, links and lists. HTML is not allowed and is removed."),
    )
    image = models.ImageField(
        _("image"), upload_to=image_path, blank=True, width_field="image_width", height_field="image_height",
        help_text=_("Optional. PNG, JPEG or WebP, up to 5 MB; shown above the title. About 1200 × 600 px works well."),
    )
    image_width = models.PositiveIntegerField(null=True, blank=True, editable=False)
    image_height = models.PositiveIntegerField(null=True, blank=True, editable=False)
    image_alt = models.CharField(
        _("image description"), max_length=160, blank=True,
        help_text=_("What the image shows, for people who cannot see it. Leave empty if it is only decoration."),
    )
    link_url = models.CharField(
        _("link address"), max_length=500, blank=True, validators=[validate_link],
        help_text=_("Optional. A path on this site (/news/) or a full https:// address."),
    )
    link_text = models.CharField(_("link button text"), max_length=60, blank=True,
                                 help_text=_("For example: Read the news. Empty: “Learn more”."))
    starts_at = models.DateTimeField(_("show from"), default=timezone.now)
    ends_at = models.DateTimeField(_("show until"), default=one_day_from_now,
                                   help_text=_("After this moment nobody sees it again."))
    is_active = models.BooleanField(_("active"), default=True,
                                    help_text=_("Turn off to hide it at once without deleting it."))
    guest_views = models.PositiveIntegerField(_("views by guests"), default=0, editable=False)
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)

    objects = AnnouncementQuerySet.as_manager()

    # Newest first; names in the admin; the index behind the "what is live now" query.
    class Meta:
        ordering = ["-created_at", "-pk"]
        verbose_name = _("announcement")
        verbose_name_plural = _("announcements")
        indexes = [models.Index(fields=["is_active", "starts_at", "ends_at"], name="announce_live_idx")]

    # Return the title.
    def __str__(self):
        return self.title

    # The end must come after the start.
    def clean(self):
        super().clean()
        if self.starts_at and self.ends_at and self.ends_at <= self.starts_at:
            raise ValidationError({"ends_at": _("The end must be later than the start.")})

    # The text as safe HTML (raw HTML is off in the parser and the result goes through the nh3 allowlist).
    @property
    def body_html(self):
        return render_user_markdown(self.body, max_length=BODY_MAX) if self.body else ""

    # Whether the announcement is on screen for people at the given moment.
    def is_live(self, now=None):
        now = now or timezone.now()
        return self.is_active and self.starts_at <= now < self.ends_at

    # Whether the link leaves this site.
    @property
    def link_is_external(self):
        return self.link_url.startswith(("https://", "http://"))


class AnnouncementView(models.Model):
    """A signed-in person saw an announcement (so it is never shown to them again)."""
    announcement = models.ForeignKey(Announcement, on_delete=models.CASCADE, related_name="views")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    seen_at = models.DateTimeField(auto_now_add=True)

    # One row per person and announcement.
    class Meta:
        constraints = [models.UniqueConstraint(fields=["announcement", "user"], name="announcement_seen_once")]
        verbose_name = _("announcement view")
        verbose_name_plural = _("announcement views")

    # Describe the row in the admin.
    def __str__(self):
        return f"{self.user_id} → {self.announcement_id}"
