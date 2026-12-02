"""Site check models: one row per stored check of a published project's verified site."""
from django.conf import settings
from django.db import models
from django.utils import timezone


# One stored check of a project's live site.
class SiteCheck(models.Model):
    """One stored check of a project's live site.

    Holds only masked, language-neutral findings (codes and short technical evidence). A secret is never stored in
    full, and the downloaded page or scripts are never stored at all. Manual checks are always stored; a scheduled
    check is stored only when its findings differ from the previous one (otherwise `checked_at` of the previous row
    moves forward).
    """

    # Tell the owner's button from the daily command.
    class Trigger(models.TextChoices):
        MANUAL = "manual", "Manual"
        SCHEDULED = "scheduled", "Scheduled"

    # List the stages of a check; a row is created as RUNNING before the site is contacted.
    class Status(models.TextChoices):
        RUNNING = "running", "Running"
        DONE = "done", "Done"
        UNREACHABLE = "unreachable", "Unreachable"

    project = models.ForeignKey("projects.Project", on_delete=models.CASCADE, related_name="site_checks")
    triggered_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                     related_name="+")
    trigger = models.CharField(max_length=10, choices=Trigger.choices, default=Trigger.MANUAL)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.RUNNING)
    domain = models.CharField(max_length=253)  # the verified host that was checked, taken from the project
    created_at = models.DateTimeField(default=timezone.now)
    checked_at = models.DateTimeField(default=timezone.now)  # latest moment this result was confirmed
    error = models.CharField(max_length=40, blank=True)  # reason code when the site could not be reached
    findings = models.JSONField(default=list, blank=True)  # masked, language-neutral (scanner/findings.py)
    counts = models.JSONField(default=dict, blank=True)  # {severity: number}
    stack = models.CharField(max_length=120, blank=True)  # for example "Next.js on Vercel"
    files_checked = models.PositiveSmallIntegerField(default=0)
    duration_ms = models.PositiveIntegerField(default=0)
    notes = models.JSONField(default=list, blank=True)  # codes such as "timed_out"
    findings_hash = models.CharField(max_length=64, blank=True)  # to tell whether two checks found the same things

    # Describe the field order and indexes.
    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(fields=["project", "-created_at"], name="sitecheck_project_time"),
            models.Index(fields=["triggered_by", "created_at"], name="sitecheck_user_time"),
        ]

    # Return a readable name for the record.
    def __str__(self):
        return f"{self.domain} {self.created_at:%Y-%m-%d %H:%M} {self.status}"

    # The number of findings at any severity.
    @property
    def total(self):
        return len(self.findings)
