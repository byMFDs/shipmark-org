"""Адмінка пошти: черга листів (фільтри, повторна відправка), журнал дайджестів, налаштування людей (лише читання),
кнопка «Send test email» на адресу адміністратора. Кожна дія — в AuditLog."""
import logging

from django.conf import settings
from django.contrib import admin, messages
from django.core.mail import EmailMultiAlternatives
from django.shortcuts import redirect
from django.template.response import TemplateResponse
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from django.utils.translation import ngettext
from unfold.admin import ModelAdmin
from unfold.decorators import action

from config import branding
from moderation import audit

from .models import DigestLog, EmailOutbox, EmailPreferences
from .sending import retry

logger = logging.getLogger(__name__)


# Лише читання: спільна основа для журналу й налаштувань.
class ReadOnlyAdmin(ModelAdmin):
    """Nothing here is added or edited by hand."""

    # Не додаємо вручну.
    def has_add_permission(self, request):
        return False

    # Не змінюємо вручну.
    def has_change_permission(self, request, obj=None):
        return False


# Черга листів: стан, вид, спроби; повторна відправка й тестовий лист.
@admin.register(EmailOutbox)
class EmailOutboxAdmin(ReadOnlyAdmin):
    """The queue. Retry puts failed or cancelled emails back; "Send test email" goes to your own admin address."""
    list_display = ("created_at", "kind", "status", "user", "to_email", "language", "attempts", "sent_at")
    list_filter = ("status", "kind", "language")
    search_fields = ("user__username", "to_email", "subject")
    list_select_related = ("user",)
    date_hierarchy = "created_at"
    readonly_fields = ("created_at", "user", "project", "to_email", "kind", "language", "subject", "status", "attempts",
                       "last_error", "next_attempt_at", "sent_at", "headers", "body_text")
    exclude = ("body_html",)
    actions = ["retry_sending"]
    actions_list = ["send_test_email"]

    # Повертає в чергу листи з помилкою або скасовані.
    @action(description=_("Retry sending"), permissions=["view"])
    def retry_sending(self, request, queryset):
        rows = list(queryset.filter(status__in=[EmailOutbox.Status.FAILED, EmailOutbox.Status.CANCELLED]))
        count = retry(queryset)
        for row in rows:
            audit.log("admin.email.retry", row, actor=request.user, kind=row.kind)
        self.message_user(request, ngettext("%(n)s email is back in the queue.", "%(n)s emails are back in the queue.",
                                            count) % {"n": count})

    # Сторінка з кнопкою (GET) і відправка (POST) тестового листа на адресу адміністратора.
    @action(description=_("Send test email"), url_path="send-test-email", permissions=["view"])
    def send_test_email(self, request):
        to = request.user.email
        changelist = reverse("admin:emails_emailoutbox_changelist")
        if request.method != "POST":
            return TemplateResponse(request, "admin/emails/send_test.html", {
                **self.admin_site.each_context(request), "title": _("Send test email"), "to": to,
                "backend": settings.EMAIL_BACKEND, "from_email": settings.DEFAULT_FROM_EMAIL,
            })
        if not to:
            messages.error(request, _("Your admin account has no email address. Add one to your user first."))
            return redirect(changelist)
        stamp = timezone.now().strftime("%Y-%m-%d %H:%M:%S UTC")
        message = EmailMultiAlternatives(
            subject=f"[{branding.SITE_NAME}] Test email",
            body=f"This is a test from the admin ({stamp}). If you can read it, {branding.SITE_NAME} can send email.",
            from_email=settings.DEFAULT_FROM_EMAIL, to=[to])
        try:
            message.send(fail_silently=False)
        except Exception as error:  # noqa: BLE001 - shown to the admin, never a crash
            logger.warning("admin test email failed: %s", type(error).__name__)
            messages.error(request, _("Not sent: %(error)s") % {"error": f"{type(error).__name__}: {str(error)[:200]}"})
        else:
            messages.success(request, _("Test email handed to the mail provider for %(to)s.") % {"to": to})
        audit.log("admin.email.test", request.user, actor=request.user, backend=settings.EMAIL_BACKEND.rsplit(".", 2)[-2])
        return redirect(changelist)


# Журнал дайджестів: хто й за який тиждень (поставлено в чергу чи «нічого сказати»).
@admin.register(DigestLog)
class DigestLogAdmin(ReadOnlyAdmin):
    list_display = ("week_start", "user", "status", "created_at")
    list_filter = ("status", "week_start")
    search_fields = ("user__username",)
    list_select_related = ("user",)


# Налаштування листів людей: лише перегляд (змінює тільки сама людина).
@admin.register(EmailPreferences)
class EmailPreferencesAdmin(ReadOnlyAdmin):
    list_display = ("user", "digest", "project_alerts", "new_followers", "news", "undeliverable_reason", "updated_at")
    list_filter = ("digest", "project_alerts", "new_followers", "news", "undeliverable_reason")
    search_fields = ("user__username",)
    list_select_related = ("user",)
