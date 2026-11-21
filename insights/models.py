"""Aggregated counters: event kind, profile or project, week, count. Nothing about visitors.

Only aggregated counters live in the database (owner insights): which event, whose profile
or which project, which ISO week (stored as the date of its Monday, UTC) and how many. No IP address, user agent,
cookie, visitor id or hash is ever stored here; one-visit-a-day deduplication lives in the cache only
(insights/track.py).
"""
from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils.translation import gettext_lazy as _


# One row = how many times an event happened to a profile or project in an ISO week.
class InsightCounter(models.Model):
    """How many times one event happened to one profile or project in one ISO week."""

    # The event kinds we count.
    class Kind(models.TextChoices):
        PROFILE_VIEW = "profile_view", _("Profile views")
        PROJECT_VIEW = "project_view", _("Project views")
        LIVE_CLICK = "live_click", _("Visit live clicks")
        CONTACT_CLICK = "contact_click", _("Contact clicks")

    kind = models.CharField(max_length=16, choices=Kind.choices)
    # The profile, or the owner of the project (so one query gives everything a person may see).
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="insight_counters")
    project = models.ForeignKey("projects.Project", on_delete=models.CASCADE, null=True, blank=True,
                                related_name="insight_counters")
    # Monday 00:00 UTC of the ISO week (date.isocalendar()); iso_year/iso_week below read it back.
    week_start = models.DateField()
    count = models.PositiveIntegerField(default=0)

    # One row per event, object and week (separately for profiles and projects, because NULL is not unique).
    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["kind", "owner", "week_start"], condition=Q(project__isnull=True),
                                    name="unique_profile_insight_week"),
            models.UniqueConstraint(fields=["kind", "project", "week_start"], condition=Q(project__isnull=False),
                                    name="unique_project_insight_week"),
        ]
        indexes = [
            models.Index(fields=["owner", "week_start"], name="insight_owner_week"),
            models.Index(fields=["week_start"], name="insight_retention_week"),
        ]
        verbose_name = _("insight counter")
        verbose_name_plural = _("insight counters")

    # ISO year of the week.
    @property
    def iso_year(self):
        return self.week_start.isocalendar().year

    # ISO week number.
    @property
    def iso_week(self):
        return self.week_start.isocalendar().week

    # Row label in the admin.
    def __str__(self):
        return f"{self.kind} {self.week_start:%G-W%V}: {self.count}"
