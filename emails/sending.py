"""Sending the email queue with retries (the send_email_queue command, Heroku Scheduler).

Each due row is claimed (PENDING -> SENDING in one UPDATE), so two runs never send the same email. Before sending,
the person is checked again (blocked, deleted, unsubscribed meanwhile, address now undeliverable): then the row is
cancelled. A failure waits 5, 10, 20, 40 minutes; after MAX_ATTEMPTS it stays FAILED for the admin to retry.
The error kept is the exception's class name and a short message, never the email body.
"""
import logging
from datetime import timedelta

from django.conf import settings
from django.core.mail import EmailMultiAlternatives, get_connection
from django.db.models import Q
from django.utils import timezone

from . import prefs as mail_prefs
from .models import DigestLog, EmailOutbox

logger = logging.getLogger(__name__)

Status = EmailOutbox.Status
MAX_ATTEMPTS = 5
FIRST_RETRY = timedelta(minutes=5)
# How long finished emails (sent, failed, cancelled) and the digest log are kept (Privacy says the same).
KEEP_EMAILS = timedelta(days=90)
KEEP_DIGEST_LOG = timedelta(days=365)
# A row left in SENDING this long (the process died mid-send) goes back to the queue.
STUCK_AFTER = timedelta(minutes=30)


# Delay before the next attempt: 5, 10, 20, 40 minutes.
def retry_delay(attempts):
    return FIRST_RETRY * (2 ** max(0, attempts - 1))


# Whether this email may still be sent (the person may have unsubscribed or been blocked after queueing).
def still_wanted(row):
    if not mail_prefs.kind_enabled(row.kind):
        return False
    category = mail_prefs.CATEGORY.get(row.kind)
    if category is None:  # transactional (address confirmation): only blocked people are skipped
        return not mail_prefs.blocked(row.user)
    current = mail_prefs.recipient(row.user, category)
    return bool(current) and current.lower() == row.to_email.lower()


# Build EmailMultiAlternatives from a queue row.
def build_message(row, connection):
    message = EmailMultiAlternatives(subject=row.subject, body=row.body_text, from_email=settings.DEFAULT_FROM_EMAIL,
                                     to=[row.to_email], headers=row.headers or {}, connection=connection)
    message.attach_alternative(row.body_html, "text/html")
    return message


# Send up to `limit` emails that are due; return the counters.
def send_due(limit=200, now=None):
    """Send due emails. Returns {"sent", "failed", "retry", "cancelled"}."""
    now = now or timezone.now()
    counts = {"sent": 0, "failed": 0, "retry": 0, "cancelled": 0}
    EmailOutbox.objects.filter(status=Status.SENDING, next_attempt_at__lt=now - STUCK_AFTER).update(status=Status.PENDING)
    due = list(EmailOutbox.objects.filter(status=Status.PENDING, next_attempt_at__lte=now)
               .select_related("user").order_by("created_at", "pk")[:limit])
    if not due:
        return counts
    connection = get_connection(fail_silently=False)
    try:
        connection.open()
    except Exception as error:  # noqa: BLE001 - the provider is down: every row waits for the next run
        logger.error("email connection failed: %s", type(error).__name__)
        return counts
    try:
        for row in due:
            if not EmailOutbox.objects.filter(pk=row.pk, status=Status.PENDING).update(status=Status.SENDING,
                                                                                    next_attempt_at=now):
                continue  # another run took it
            counts[_send_one(row, connection, now)] += 1
    finally:
        connection.close()
    return counts


# Send one email and record the result.
def _send_one(row, connection, now):
    if not still_wanted(row):
        EmailOutbox.objects.filter(pk=row.pk).update(status=Status.CANCELLED)
        return "cancelled"
    try:
        build_message(row, connection).send(fail_silently=False)
    except Exception as error:  # noqa: BLE001 - one bad address must not stop the queue
        attempts = row.attempts + 1
        final = attempts >= MAX_ATTEMPTS
        EmailOutbox.objects.filter(pk=row.pk).update(
            status=Status.FAILED if final else Status.PENDING, attempts=attempts,
            last_error=f"{type(error).__name__}: {str(error)[:150]}",
            next_attempt_at=now + retry_delay(attempts),
        )
        logger.warning("email %s (%s) failed, attempt %s: %s", row.pk, row.kind, attempts, type(error).__name__)
        return "failed" if final else "retry"
    EmailOutbox.objects.filter(pk=row.pk).update(status=Status.SENT, sent_at=timezone.now(),
                                                 attempts=row.attempts + 1, last_error="")
    return "sent"


# Put failed emails back in the queue (the admin's "Retry sending" action).
def retry(queryset):
    return queryset.filter(Q(status=Status.FAILED) | Q(status=Status.CANCELLED)).update(
        status=Status.PENDING, attempts=0, last_error="", next_attempt_at=timezone.now())


# Delete finished emails older than 90 days and digest log rows older than a year; return the count.
def prune(now=None):
    now = now or timezone.now()
    done = (Status.SENT, Status.FAILED, Status.CANCELLED)
    emails, _ = EmailOutbox.objects.filter(status__in=done, created_at__lt=now - KEEP_EMAILS).delete()
    logs, _ = DigestLog.objects.filter(created_at__lt=now - KEEP_DIGEST_LOG).delete()
    return emails + logs
