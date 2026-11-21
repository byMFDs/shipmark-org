"""Моделі пошти: налаштування людини, черга листів, журнал дайджестів, стан сповіщень про недоступність сайту."""
from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _


# Налаштування листів однієї людини: категорії, власна адреса з підтвердженням, позначка «недоставна».
class EmailPreferences(models.Model):
    """What one person wants to receive and where. A missing row means the defaults below.

    The address is the account email from GitHub, or `custom_email` once it is confirmed by a signed link. It is never
    shown publicly. `undeliverable_email` is the address a provider reported as a hard bounce or a complaint:
    nothing more goes to it, and choosing another address lifts the stop by itself."""
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="email_prefs")
    digest = models.BooleanField(_("Weekly digest"), default=False)
    project_alerts = models.BooleanField(_("Project status"), default=True)
    new_followers = models.BooleanField(_("New followers"), default=False)
    news = models.BooleanField(_("Shipmark news"), default=False)
    custom_email = models.EmailField(blank=True)
    custom_email_confirmed_at = models.DateTimeField(null=True, blank=True)
    undeliverable_email = models.EmailField(blank=True)
    undeliverable_reason = models.CharField(max_length=20, blank=True)
    undeliverable_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    # Назви в адмінці.
    class Meta:
        verbose_name = _("email preferences")
        verbose_name_plural = _("email preferences")

    # Підпис рядка.
    def __str__(self):
        return f"email preferences of {self.user_id}"


# Один лист у черзі: кому, що, якою мовою, стан відправки.
class EmailOutbox(models.Model):
    """A queued email. Events only add rows here; `send_email_queue` sends them with retries (no Celery)."""

    # Види листів.
    class Kind(models.TextChoices):
        DIGEST = "digest", _("Weekly digest")
        DOMAIN_LOST = "domain_lost", _("Domain no longer verified")
        SITE_DOWN = "site_down", _("Site is down")
        SITE_UP = "site_up", _("Site is back up")
        STEADY_EARNED = "steady_earned", _("Steady earned")
        STEADY_LOST = "steady_lost", _("Steady lost")
        FOLLOWERS = "followers", _("New followers")
        CONFIRM = "confirm_email", _("Confirm email address")
        BILLING_ACTIVATED = "billing_activated", _("Pro activated")
        BILLING_PAYMENT_FAILED = "billing_failed", _("Pro payment failed")
        BILLING_ENDED = "billing_ended", _("Pro ended")

    # Стани відправки.
    class Status(models.TextChoices):
        PENDING = "pending", _("Pending")
        SENDING = "sending", _("Sending")
        SENT = "sent", _("Sent")
        FAILED = "failed", _("Failed")
        CANCELLED = "cancelled", _("Cancelled")

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="queued_emails")
    project = models.ForeignKey("projects.Project", on_delete=models.CASCADE, null=True, blank=True,
                                related_name="queued_emails")
    to_email = models.EmailField()
    kind = models.CharField(max_length=20, choices=Kind.choices)
    language = models.CharField(max_length=10)
    subject = models.CharField(max_length=200)
    body_text = models.TextField()
    body_html = models.TextField()
    headers = models.JSONField(default=dict, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    attempts = models.PositiveSmallIntegerField(default=0)
    last_error = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    next_attempt_at = models.DateTimeField(default=timezone.now)
    sent_at = models.DateTimeField(null=True, blank=True)

    # Індекс для вибірки черги.
    class Meta:
        ordering = ("-created_at",)
        indexes = [
            models.Index(fields=["status", "next_attempt_at"], name="outbox_due"),
            models.Index(fields=["user", "kind", "created_at"], name="outbox_user_kind"),
        ]
        verbose_name = _("queued email")
        verbose_name_plural = _("email queue")

    # Підпис рядка.
    def __str__(self):
        return f"{self.kind} to {self.user_id} ({self.status})"


# Один дайджест на людину на ISO-тиждень (ідемпотентність команди).
class DigestLog(models.Model):
    """The weekly digest of one person for one ISO week: queued, or skipped because there was nothing to say."""

    # Результат для тижня.
    class Status(models.TextChoices):
        QUEUED = "queued", _("Queued")
        SKIPPED = "skipped", _("Nothing to say")

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="digest_logs")
    week_start = models.DateField()
    status = models.CharField(max_length=10, choices=Status.choices)
    created_at = models.DateTimeField(default=timezone.now)

    # Унікальна пара людина + тиждень.
    class Meta:
        ordering = ("-week_start", "-created_at")
        constraints = [models.UniqueConstraint(fields=["user", "week_start"], name="one_digest_per_week")]
        verbose_name = _("digest log entry")
        verbose_name_plural = _("digest log")

    # Підпис рядка.
    def __str__(self):
        return f"digest {self.week_start:%G-W%V} for {self.user_id}: {self.status}"


# Стан сповіщень про недоступність сайту проєкту: з якого часу лежить і чи вже писали.
class UptimeAlertState(models.Model):
    """Down since when, whether this outage was announced, and when the last "down" email went (24 h limit)."""
    project = models.OneToOneField("projects.Project", on_delete=models.CASCADE, related_name="uptime_alert")
    down_since = models.DateTimeField(null=True, blank=True)
    notified = models.BooleanField(default=False)
    last_down_email_at = models.DateTimeField(null=True, blank=True)

    # Підпис рядка.
    def __str__(self):
        return f"uptime alert state of project {self.project_id}"
